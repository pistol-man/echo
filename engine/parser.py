"""Incremental intent parser: words so far -> filter hypothesis.

The parser is re-run over the whole prefix on every word (requests are < 30 words, so this costs
microseconds) and returns an *IntentState*: for each slot the last value said, where it was
said, whether it is still "pending" (the phrase may grow into something else, e.g. "under two"
-> "under two thousand", "extra" -> "extra large"), and markers the commit policy needs
(self-repairs, unresolved repairs, negations).

Every slot follows "last mention wins", which is what makes mid-request corrections
("black, no wait, white"; "size M, oops, XS") work without special casing. Repair markers are
still tracked because they tell the policy *when* a slot is unstable.
"""
import re
from dataclasses import dataclass, field

from . import lexicon as L

SLOTS = ("category", "colour", "size", "brand", "max_price")


def _norm_phrase(p):
    return tuple(p.lower().replace("-", " ").split())


@dataclass
class Token:
    text: str          # normalised token
    word: int          # index of the word it came from (0-based)
    raw: str           # the original token text (case kept), for "M" vs "m"
    boundary: bool     # the source word ended with , . ? ! ; :


@dataclass
class Mention:
    slot: str
    value: object      # str, int, or frozenset (ambiguous category)
    start: int         # token span
    end: int
    word: int          # word index where the mention completed
    negated: bool = False


@dataclass
class IntentState:
    filters: dict = field(default_factory=dict)        # slot -> value (str / int / frozenset)
    excluded: dict = field(default_factory=dict)       # slot -> set of values ruled out
    min_price: int = None
    mentions: list = field(default_factory=list)
    pending: set = field(default_factory=set)          # slots whose last phrase may still change
    repairs: list = field(default_factory=list)        # token index of each repair marker
    unresolved_repair: bool = False                    # a repair marker with no new value yet
    last_change_word: int = -1                         # word index of the last filter change
    n_words: int = 0
    unknown_words: list = field(default_factory=list)  # content words we could not place
    token_words: list = field(default_factory=list)    # token index -> word index (for UI highlights)
    profile_applied: dict = field(default_factory=dict)  # app only: defaults taken from the profile

    def exact(self):
        """Slots with one definite value (what can go straight into a search filter)."""
        return {k: v for k, v in self.filters.items()
                if k != "max_price" and isinstance(v, str)}

    def as_report(self):
        out = {k: None for k in SLOTS}
        for k, v in self.filters.items():
            out[k] = sorted(v)[0] if isinstance(v, frozenset) and len(v) == 1 else (
                None if isinstance(v, frozenset) else v)
        return out


class IntentParser:
    def __init__(self, catalogue_rows):
        cats = {p["category"].lower() for p in catalogue_rows}
        cols = {p["colour"].lower() for p in catalogue_rows}
        self.brands = {p["brand"].lower(): p["brand"] for p in catalogue_rows}
        self.sizes = {p["size"] for p in catalogue_rows if p["size"]}
        self.sizeless = {c for c in cats
                         if not any(p["size"] for p in catalogue_rows if p["category"].lower() == c)}
        self.footwear = {"running shoes", "sneakers", "sandals"}

        # phrase table: token tuple -> (slot, value)
        self.phrases = {}
        for cat in cats:
            self.phrases[_norm_phrase(cat)] = ("category", cat)
        for cat, forms in L.CATEGORY_PHRASES.items():
            if cat in cats:
                for f in forms:
                    self.phrases[_norm_phrase(f)] = ("category", cat)
        for w, s in L.CATEGORY_SETS.items():
            self.phrases[_norm_phrase(w)] = ("category", frozenset(s & cats))
        for col in cols:
            self.phrases[_norm_phrase(col)] = ("colour", col)
        for col, forms in L.COLOUR_PHRASES.items():
            if col in cols:
                for f in forms:
                    self.phrases[_norm_phrase(f)] = ("colour", col)
        for b_low, b in self.brands.items():
            self.phrases[_norm_phrase(b_low)] = ("brand", b)
            parts = _norm_phrase(b_low)
            if len(parts) > 1:                       # "Kesar Loom": "kesar" alone is distinctive
                self.phrases.setdefault(parts[:1], ("brand", b))
        for w, s in L.SIZE_WORDS.items():
            self.phrases[_norm_phrase(w)] = ("size", s)
        self.max_len = max(len(k) for k in self.phrases)
        # prefixes of longer phrases, and the values those longer phrases lead to
        self.prefix_values = {}
        for k, v in self.phrases.items():
            for i in range(1, len(k)):
                self.prefix_values.setdefault(k[:i], set()).add(v)

        self.repairs = sorted({_norm_phrase(m) for m in L.REPAIR_MARKERS}, key=len, reverse=True)
        self.price_before = sorted({_norm_phrase(m) for m in L.PRICE_BEFORE}, key=len, reverse=True)
        self.price_after = sorted({_norm_phrase(m) for m in L.PRICE_AFTER}, key=len, reverse=True)
        self.size_before = {m for m in L.SIZE_BEFORE}
        self.size_after = {m for m in L.SIZE_AFTER}
        known = set()
        for k in self.phrases:
            known.update(k)
        for group in (L.REPAIR_MARKERS, L.PRICE_BEFORE, L.PRICE_AFTER, L.LATE_MARKERS):
            for m in group:
                known.update(_norm_phrase(m))
        known.update(L.UNITS, L.SCALES, L.FRACTIONS, L.SIZE_BEFORE, L.SIZE_AFTER, L.NEGATORS)
        self.known = known

    # -- tokenising ------------------------------------------------------------------------
    @staticmethod
    def tokenize(words):
        toks = []
        for wi, w in enumerate(words):
            if any("\u0900" <= ch <= "\u097f" for ch in w):          # Devanagari from hi-IN STT
                core = w.strip(",.?!;:।")
                tail = w[len(w.rstrip(",.?!;:।")):].replace("।", ".")
                w = L.DEVANAGARI_WORDS.get(core, core.translate(L.DEVANAGARI_DIGITS)) + tail
            boundary = bool(re.search(r"[,.?!;:]$", w))
            s = w.replace("₹", " ₹ ").replace("/-", " ")
            s = re.sub(r"(?<=\d),(?=\d)", "", s)                  # 1,500 -> 1500
            for part in s.split():
                raw = part.strip(",.?!;:\"'()[]")
                if not raw and part.strip() == "₹":
                    raw = "₹"
                if not raw:
                    continue
                if re.fullmatch(r"[a-zA-Z]+-[a-zA-Z]+", raw) and raw.lower() not in ("x-small",):
                    pieces = raw.split("-")
                else:
                    pieces = [raw]
                for pc in pieces:
                    m = re.fullmatch(r"(\d+(?:\.\d+)?)([kK])", pc)
                    if m:                                         # 1.5k -> 1.5 k
                        toks.append(Token(m.group(1), wi, m.group(1), False))
                        toks.append(Token("k", wi, "k", False))
                        continue
                    m = re.fullmatch(r"(\d+)(xl)", pc.lower())    # 2xl
                    if m:
                        toks.append(Token(pc.lower(), wi, pc, False))
                        continue
                    toks.append(Token(pc.lower(), wi, pc, False))
            if toks and toks[-1].word == wi:
                toks[-1].boundary = boundary
        return toks

    # -- numbers ---------------------------------------------------------------------------
    def _numbers(self, toks):
        """Find number spans -> [(start, end, value, wordy, has_scale)], end exclusive.

        Handles digits ("1500", "1.5 k"), English words ("forty five hundred",
        "one thousand five hundred") and Hindi ("saadhe teen hazaar" = 3500, "pandrah sau" = 1500,
        "dedh hazaar" = 1500).
        """
        def is_digit(t):
            return re.fullmatch(r"\d+(?:\.\d+)?", t) is not None

        def kind(t):
            if is_digit(t):
                return "digit"
            if t in L.FRACTIONS:
                return "frac"
            if t in L.UNITS:
                return "unit"
            if t in L.SCALES:
                return "scale"
            return None

        spans, i, n = [], 0, len(toks)
        while i < n:
            k0 = kind(toks[i].text)
            if k0 is None or k0 == "scale":
                i += 1
                continue
            total, cur, frac = 0.0, 0.0, 0.0
            wordy, has_scale, prev = False, False, None
            j = i
            while j < n:
                if j > i and toks[j - 1].boundary:              # a pause ends the number
                    break
                t = toks[j].text
                k = kind(t)
                if k is None and t == "and" and prev == "scale" and j + 1 < n and kind(toks[j + 1].text) == "unit":
                    j += 1
                    continue
                if k == "digit":
                    if prev is not None:
                        break
                    cur = float(t)
                elif k == "frac":
                    if prev is not None:
                        break
                    frac, wordy = L.FRACTIONS[t], True
                elif k == "unit":
                    u = L.UNITS[t]
                    if prev in (None, "frac", "scale"):
                        cur += u
                    elif prev == "unit" and cur >= 20 and cur % 10 == 0 and u < 10:
                        cur += u                                   # "forty five"
                    else:
                        break
                    wordy = True
                elif k == "scale":
                    if prev is None:
                        break
                    base = cur + frac if (cur or frac) else 1
                    if L.SCALES[t] == 100:
                        cur = base * 100
                    else:
                        total += base * L.SCALES[t]
                        cur = 0
                    frac, has_scale = 0.0, True
                    wordy = wordy or t != "k"
                else:
                    break
                prev = k
                j += 1
            if j == i:
                i += 1
                continue
            value = int(round(total + cur + frac))
            single_weak = j == i + 1 and toks[i].text in L.WEAK_NUMBER_WORDS
            if single_weak:
                prev_t = toks[i - 1].text if i else ""
                next_t = toks[j].text if j < n else ""
                if not (prev_t in self.size_before or next_t in self.size_after):
                    i += 1
                    continue
            spans.append((i, j, value, wordy, has_scale))
            i = j
        return spans

    def _cue_before(self, toks, start, table, window=4):
        """Return the cue phrase ending within `window` tokens before `start`, if any."""
        filler = {"of", "is", "rs", "rs.", "₹", "inr", "around", "only", "about", "just", "me", "my"}
        for back in range(0, window):
            end = start - back
            if end <= 0:
                break
            for cue in table:
                k = len(cue)
                if end - k >= 0 and tuple(t.text for t in toks[end - k:end]) == cue:
                    return cue
            if toks[end - 1].text not in filler:
                break
        return None

    def _cue_after(self, toks, end, table):
        for cue in table:
            k = len(cue)
            if tuple(t.text for t in toks[end:end + k]) == cue:
                return cue
        return None

    # -- main ------------------------------------------------------------------------------
    def parse(self, words):
        toks = self.tokenize(words)
        st = IntentState(n_words=len(words))
        st.token_words = [t.word for t in toks]
        n = len(toks)
        used = [False] * n
        mentions = []

        # 1. repair markers
        for i in range(n):
            for m in self.repairs:
                if tuple(t.text for t in toks[i:i + len(m)]) == m:
                    # "no" / "not" are only repairs when followed by a pause ("no, change that")
                    st.repairs.append(i)
                    break
        # "no," with a pause is a repair; "no" alone is not in the table
        for i in range(n):
            if toks[i].text in ("no", "nope") and toks[i].boundary:
                st.repairs.append(i)
        st.repairs.sort()

        # 2. numbers -> price / size
        for (s, e, v, wordy, seen_scale) in self._numbers(toks):
            at_end = e == n
            last = toks[e - 1]
            pb = self._cue_before(toks, s, self.price_before)
            pa = self._cue_after(toks, e, self.price_after)
            sb = s > 0 and toks[s - 1].text in self.size_before
            sb = sb or (s > 1 and toks[s - 2].text in ("size", "uk") and toks[s - 1].text in ("uk", "us", "eu", "waist"))
            sa = e < n and toks[e].text in self.size_after
            sv = str(v)
            if (sb or sa) and sv in self.sizes and not (pb and s > 0 and not sb and not sa):
                pending = at_end and wordy and not last.boundary and not sb
                mentions.append(Mention("size", sv, s, e, last.word))
                if pending:
                    st.pending.add("size")
            elif pb or pa or v >= 100 or seen_scale:
                if v < 50 and not seen_scale and not pa:
                    # "under 2" -> probably "under 2 thousand": wait for the scale word
                    if at_end:
                        st.pending.add("max_price")
                    continue
                if pb and pb[0] in ("above", "over", "more"):
                    st.min_price = v
                    continue
                approx = pb and pb[-1] in ("around", "about", "approx")
                val = int(v * 1.15) if approx else v
                mentions.append(Mention("max_price", val, s, e, last.word))
                if at_end and (wordy or v < 100) and not last.boundary:
                    st.pending.add("max_price")      # "forty five" may still become "forty five hundred"
            elif sv in self.sizes and v < 50:
                mentions.append(Mention("size", sv, s, e, last.word))
                if at_end and not last.boundary:
                    st.pending.add("size")
            for k in range(s, e):
                used[k] = True
            for k in range(e, min(n, e + 1)):
                if toks[k].text in ("k",):
                    used[k] = True

        # 3. phrases (longest match first), skipping tokens already used by numbers
        i = 0
        while i < n:
            if used[i]:
                i += 1
                continue
            hit = None
            for k in range(min(self.max_len, n - i), 0, -1):
                key = tuple(t.text for t in toks[i:i + k])
                if any(used[i:i + k]):
                    continue
                if key in self.phrases:
                    hit = (k, self.phrases[key])
                    break
            if hit is None:
                # a dangling prefix at the very end ("extra", "t", "running") -> slot pending
                tail = tuple(t.text for t in toks[i:n])
                if tail in self.prefix_values and not toks[n - 1].boundary:
                    for slot, _ in self.prefix_values[tail]:
                        st.pending.add(slot)
                i += 1
                continue
            k, (slot, value) = hit
            span_toks = toks[i:i + k]
            if slot == "size" and k == 1 and span_toks[0].text in L.WEAK_SIZE_TOKENS:
                t = span_toks[0]
                prev = toks[i - 1].text if i else ""
                nxt = toks[i + 1].text if i + 1 < n else ""
                letter = len(t.text) == 1
                cue = prev in ("size", "in", "a", "uk") or nxt in ("size", "sized")
                if letter and not (t.raw.isupper() or cue):
                    i += 1
                    continue
                if t.text == "s" and t.raw == "s" and prev in ("it", "that", "let", "what"):
                    i += 1
                    continue
            # the phrase may still grow into a different value ("rose" -> "rose gold")
            key = tuple(t.text for t in span_toks)
            if i + k == n and not span_toks[-1].boundary and key in self.prefix_values:
                if any(v != (slot, value) for v in self.prefix_values[key]):
                    st.pending.add(slot)
            neg = i > 0 and toks[i - 1].text in ("not", "except", "without", "avoid") and \
                not (i > 1 and toks[i - 2].text in ("if",))
            mentions.append(Mention(slot, value, i, i + k, span_toks[-1].word, negated=neg))
            for x in range(i, i + k):
                used[x] = True
            i += k

        # 4. fold mentions in order: last mention wins, negations exclude
        mentions.sort(key=lambda m: (m.end, m.start))
        last_change = -1
        for m in mentions:
            if m.negated:
                st.excluded.setdefault(m.slot, set()).add(m.value)
                if st.filters.get(m.slot) == m.value:
                    del st.filters[m.slot]
                continue
            if st.filters.get(m.slot) != m.value:
                last_change = max(last_change, m.word)
            st.filters[m.slot] = m.value
        st.mentions = mentions
        st.last_change_word = last_change

        # a size on a category that has no sizes (e.g. "large backpack") is not a filter
        cat = st.filters.get("category")
        if "size" in st.filters and isinstance(cat, str) and cat in self.sizeless:
            del st.filters["size"]
        # a footwear-only size ("size 9") without a category narrows nothing more: keep it

        # 5. repair resolution: a repair is resolved once some value is mentioned after it
        if st.repairs:
            r = st.repairs[-1]
            st.unresolved_repair = not any(m.start > r for m in mentions)

        # 6. content words we did not understand (for confidence)
        for k, t in enumerate(toks):
            if not used[k] and t.text.isalpha() and len(t.text) > 2 and t.text not in self.known \
                    and t.text not in _STOP:
                st.unknown_words.append(t.text)
        return st


_STOP = set("""a an the i i'm i'd me my mine we our you your u ur he she they them it it's its this that
these those is are was were be been am do does did have has had can could would should will shall may
might must want wanted need needed like looking look find show get give send buy order something
some any for from with in on at to of and or but if then please pls plz thanks thank hey hi hello
yo okay ok also just only really very too so much more less than up within under below about around
one ones pair kind type sort brand colour color size price budget rupees rs inr for my dad mom brother
sister wife husband friend son daughter gift office gym wedding party week weekend today tomorrow
nothing flashy simple plain nice good cool new latest best cheap cheaper that's there here what which
where when how bhaiya bhai yaar mujhe mere liye kya aapke paas hai milega chahiye dikhao na ka ki ke
se tak wala wali waala aur haan um uh hmm oh oops ah well sure make change thing has have been""".split())

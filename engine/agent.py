"""Anticipatory shopping agent (Techfest 2026-27 AgentX, Challenge 1).

Plugs into the starter kit's evaluate.py:

    python ps1-anticipatory-commerce/evaluate.py --agent engine/agent.py

Pipeline per word (all standard library, ~0.1 ms/word):

  1. PARSE    IntentParser re-reads the prefix -> open "intent" (slot values, pending phrases,
              self-repair markers). Last mention wins, so corrections are absorbed for free.
  2. PREFETCH A cardinality estimator (per-category attribute statistics learnt from the
              catalogue, like a database query planner) decides when the stated filters are
              narrow enough that one counted search returns the *complete* candidate pool.
              Later narrowing is done on that cached pool, so most requests need one search.
  3. GATE     A unique candidate is only *committed* when it is stable: the shopper has moved on
              to filler ("for my brother", "please", "chahiye") rather than to more filter words
              or a self-repair opener ("no", "sorry", "I mean", "nahi"). This is an adaptive
              READ/WRITE policy in the spirit of simultaneous translation, tuned so that the
              expected cost of a wrong commit (-1.0) is never worth the earliness gained.
  4. VERIFY   finish() re-parses the full request and checks the committed product against
              every final filter (late constraints, corrections) before answering; it searches
              again only if that check fails.
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.parser import IntentParser, SLOTS  # noqa: E402
from engine import lexicon as L  # noqa: E402

CATALOGUE = ROOT / "ps1-anticipatory-commerce" / "catalogue.csv"
HAZARD_TABLE = HERE / "hazard_table.json"   # learnt offline by scripts/train_hazard.py
# Off by default: the table is learnt from synthetic requests, and on dev.jsonl (the real
# generator) its riskiest "safe" buckets caused wrong commits. Kept as a switchable experiment.
USE_HAZARD = False

FETCH_K = 60            # page size of a prefetch; fewer results than this = the complete pool
FLUENT_WORDS = 2        # consistent words, without a pause, that also make a candidate stable
MAX_SEARCHES = 4        # tunable cap on searches per request (stretch goal)
REPAIR_OPENERS = {"no", "nope", "nahi", "nahin", "wait", "sorry", "oops", "actually", "rather",
                  "make", "change", "scratch", "i", "matlab", "mera", "or", "correction",
                  "instead", "hmm", "um", "umm", "uh", "er", "erm", "not", "on", "but", "hold",
                  "switch", "let", "lemme", "ya", "yaa", "na", "galti"}


def load_rows(path=CATALOGUE):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["price"] = int(r["price"])
    return rows


class CardinalityModel:
    """Estimate how many products match a filter set without searching.

    Per-category attribute frequencies + an independence assumption, the same trick a SQL
    planner uses. Learnt once from catalogue.csv; never used to *answer*, only to decide when a
    search is worth spending.
    """

    def __init__(self, rows):
        self.n = len(rows)
        self.by_cat = {}
        self.global_p = {}
        for slot in ("colour", "size", "brand"):
            vals = [r[slot].lower() for r in rows]
            self.global_p[slot] = {v: vals.count(v) / self.n for v in set(vals)}
        cats = {r["category"] for r in rows}
        for c in cats:
            sub = [r for r in rows if r["category"] == c]
            stats = {"n": len(sub), "prices": sorted(r["price"] for r in sub)}
            for slot in ("colour", "size", "brand"):
                vals = [r[slot].lower() for r in sub]
                stats[slot] = {v: vals.count(v) / len(sub) for v in set(vals)}
            self.by_cat[c] = stats

    def estimate(self, filters):
        cat = filters.get("category")
        cats = [cat] if isinstance(cat, str) else (list(cat) if cat else list(self.by_cat))
        total = 0.0
        for c in cats:
            s = self.by_cat.get(c)
            if not s:
                continue
            est = s["n"]
            for slot in ("colour", "size", "brand"):
                v = filters.get(slot)
                if isinstance(v, str):
                    est *= s[slot].get(v.lower(), 0.0)
            mp = filters.get("max_price")
            if mp:
                est *= sum(1 for p in s["prices"] if p <= mp) / s["n"]
            total += est
        return total


class Agent:
    def __init__(self, tools, max_searches=MAX_SEARCHES, rows=None, use_hazard=USE_HAZARD):
        self.tools = tools
        rows = rows or load_rows()
        self.parser = IntentParser(rows)
        self.card = CardinalityModel(rows)
        self.max_searches = max_searches
        self.filter_tokens = self._filter_vocabulary()
        self.safe_buckets = set()
        self.profile = None   # app only, e.g. {"apparel": "M", "footwear": "9", "waist": "32"}
        if use_hazard and HAZARD_TABLE.exists():
            import json
            table = json.loads(HAZARD_TABLE.read_text())
            self.safe_buckets = {k for k, v in table["buckets"].items() if v.get("commit")}

    def _filter_vocabulary(self):
        """Tokens that mean the shopper is still specifying the product (keep listening)."""
        vocab = set()
        for key in self.parser.phrases:
            vocab.update(key)
        for group in (L.PRICE_BEFORE, L.PRICE_AFTER, L.LATE_MARKERS):
            for m in group:
                vocab.update(m.lower().split())
        vocab.update(L.UNITS, L.SCALES, L.FRACTIONS, L.SIZE_BEFORE, L.SIZE_AFTER,
                     L.CATEGORY_PREFIXES, L.SIZE_PREFIXES)
        vocab.update({"in", "by", "from", "brand", "colour", "color", "size", "and", "with",
                      "only", "of", "the", "a", "an", "uk", "price", "costing", "cost",
                      "between", "ka", "ki", "ke", "wala", "wali", "waala", "se", "kam",
                      "andar", "tak", "one", "more", "thing", "make", "sure", "it's", "its",
                      "should", "be", "has", "to", "must", "colour", "shade"})
        vocab.discard("for")
        return vocab

    # -- lifecycle ---------------------------------------------------------------------------
    def start(self, request_id):
        self.gate_reason = ""
        self.words = []
        self.pool = None              # products from the last prefetch
        self.pool_filters = None      # the exact filters that prefetch used
        self.pool_complete = False
        self.searches = 0
        self.committed = None
        self.candidate = None         # current unique candidate (product dict)
        self.state = None

    def observe(self, word):
        self.words.append(word)
        st = self._apply_profile(self.parser.parse(self.words))
        self.state = st
        self._maybe_prefetch(st)
        cands = self._candidates(st)
        unique = cands[0] if cands is not None and len(cands) == 1 else None

        tok = word.lower().strip(",.?!;:\"'")
        if unique is not None and (self.candidate is None or unique["product_id"] != self.candidate["product_id"]):
            self.candidate, self.since = unique, len(self.words)
        elif unique is None:
            self.candidate = None

        conf = self._confidence(cands, st, tok)
        out = {"filters": st.as_report(), "confidence": round(conf, 3)}
        if self.profile and self.committed and (self.candidate is None or self.candidate["product_id"] != self.committed):
            self.committed = None          # app mode: the shopper overrode a profile default, re-show
        if self.candidate and not self.committed and self._stable(st, tok):
            self.committed = self.candidate["product_id"]
            out["commit"] = self.committed
        return out

    def finish(self):
        st = self._apply_profile(self.parser.parse(self.words))
        cands = self._candidates(st)
        if (cands is None or not cands) and st.profile_applied:
            del st.filters["size"]                      # a saved size never outranks what was said
            st.profile_applied = {}
            cands = self._candidates(st)
        if cands is None or not cands:
            cands = self._search_final(st)
        if self.committed and any(p["product_id"] == self.committed for p in cands) and len(cands) == 1:
            return self.committed
        if len(cands) == 1:
            return cands[0]["product_id"]
        if cands:
            return self._rank(cands)[0]["product_id"]
        return self.committed

    def _apply_profile(self, st):
        """App-only personalisation: if the shopper did not say a size, use their saved one.

        A spoken size always wins (it is in st.filters already). Off for the benchmark, whose gold
        filters never contain sizes the shopper did not say.
        """
        cat = st.filters.get("category")
        if not self.profile or "size" in st.filters or not isinstance(cat, str) or cat in self.parser.sizeless:
            return st
        group = "footwear" if cat in self.parser.footwear else ("waist" if cat == "jeans" else "apparel")
        size = self.profile.get(group)
        if size and str(size) in self.parser.sizes:
            st.filters["size"] = str(size)
            st.profile_applied = {"size": str(size), "group": group}
        return st

    # -- searching ---------------------------------------------------------------------------
    def _search(self, filters, k):
        self.searches += 1
        return self.tools.search(query="", filters=filters, k=k)

    def _covered(self, st):
        if not (self.pool_complete and self.pool_filters is not None):
            return False
        exact = st.exact()
        return all(exact.get(k) == v for k, v in self.pool_filters.items())

    def _maybe_prefetch(self, st):
        if self._covered(st) or self.searches >= self.max_searches - 1:
            return
        exact = {k: v for k, v in st.exact().items() if k not in st.pending}
        if not exact:
            return
        if self.card.estimate(dict(exact, max_price=None)) > FETCH_K * 0.8:
            return
        res = self._search(exact, FETCH_K)
        self.pool, self.pool_filters, self.pool_complete = res, dict(exact), len(res) < FETCH_K

    def _search_final(self, st):
        """Final check against the full request; relax filters only if nothing matches."""
        f = dict(st.exact())
        if st.filters.get("max_price"):
            f["max_price"] = st.filters["max_price"]
        if st.min_price:
            f["min_price"] = st.min_price
        for drop in (None, "min_price", "max_price", "size", "colour", "brand", "category"):
            f.pop(drop, None)
            res = self._search(f, FETCH_K)
            res = [p for p in res if self._matches(p, st, soft=True)] or res
            if res:
                return res
        return []

    def _matches(self, p, st, soft=False):
        for k, v in st.filters.items():
            if k == "max_price":
                if p["price"] > v and not soft:
                    return False
            elif isinstance(v, frozenset):
                if p[k].lower() not in v:
                    return False
            elif not soft and p[k].lower() != str(v).lower():
                return False
        for k, vs in st.excluded.items():
            if k != "max_price" and p[k].lower() in {str(x).lower() for x in vs}:
                return False
        if st.min_price and p["price"] < st.min_price and not soft:
            return False
        return True

    def _candidates(self, st):
        """Products consistent with the intent, from the cached pool; None if not known yet."""
        if not self._covered(st):
            return None
        return [p for p in self.pool if self._matches(p, st)]

    def _rank(self, cands):
        words = {w.lower().strip(",.?!") for w in self.words}
        return sorted(cands, key=lambda p: (-len(words & set(p["title"].lower().replace(",", "").split())),
                                            p["price"]))

    # -- policy ------------------------------------------------------------------------------
    def _stable(self, st, tok):
        """READ/WRITE gate: is the unique candidate safe to show now?

        Commit when, after the candidate became unique, the shopper either
          (a) moves on to filler ("for my brother", "please", "chahiye"), or
          (b) keeps talking fluently for 2+ words, with no pause (punctuation) and no
              self-repair opener, and the word just heard completes another constraint the
              candidate already satisfies. Repairs cluster right at prosodic boundaries, or
          (c) a self-repair has already happened and been resolved (one per request is the norm), or
          (d) the learnt hazard table says moments like this one are safe (off by default).
        Never while a phrase is still growing ("under two ...") or a repair is unresolved.
        Every decision leaves a human-readable `gate_reason` (shown live in the Echo UI).
        """
        def say(ok, reason):
            self.gate_reason = reason
            return ok

        if st.pending:
            return say(False, "a phrase is still growing (e.g. 'under two…'), not guessing yet")
        if st.unresolved_repair:
            return say(False, "heard a correction, waiting for the new value")
        if tok in REPAIR_OPENERS:
            return say(False, f"'{tok}' often starts a correction, holding")
        if st.repairs:
            return say(True, "the correction is resolved, and shoppers rarely correct twice")
        if len(self.words) <= self.since:
            if self.risk_key(st, tok) in self.safe_buckets:
                return say(True, "the learnt risk table says this moment is safe")
            return say(False, "just became unique, waiting one word to see if you correct it")
        if self._is_filler(tok):
            return say(True, f"you moved on ('{tok}'), so the product is settled")
        since = self.words[self.since:]
        if any(w[-1] in ",.?!;:" for w in self.words[self.since - 1:]):
            return say(False, "you paused, and corrections usually come right after a pause")
        if any(w.lower().strip(",.?!;:") in REPAIR_OPENERS for w in since):
            return say(False, "a correction may be starting, holding")
        idx = len(self.words) - 1
        confirms = any(m.word == idx and not m.negated and m.slot in st.filters for m in st.mentions)
        if len(since) >= FLUENT_WORDS and confirms:
            return say(True, "you kept adding details that all fit this product, with no hesitation")
        if self.risk_key(st, tok) in self.safe_buckets:
            return say(True, "the learnt risk table says this moment is safe")
        return say(False, "one match, waiting for a sign you've finished")

    def risk_key(self, st, tok):
        """Bucket the current moment for the learnt hazard table (same code offline and online).

        k        words heard since the candidate became unique (0..3+)
        pause    punctuation (a spoken pause) since just before the candidate formed
        complete every slot a request normally carries has been stated
        word     what the word just heard was: completes a value / filter cue / filler
        """
        idx = len(self.words) - 1
        k = min(idx + 1 - self.since, 3)
        pause = any(w[-1] in ",.?!;:" for w in self.words[max(0, self.since - 1):])
        f = st.filters
        cat = f.get("category")
        sized = isinstance(cat, str) and cat not in self.parser.sizeless
        complete = all(x in f for x in ("category", "colour", "brand", "max_price")) and \
            (("size" in f) or not sized)
        if any(m.word == idx and not m.negated for m in st.mentions):
            word = "value"
        elif self._is_filler(tok):
            word = "filler"
        else:
            word = "cue"
        return f"k{k}|p{int(pause)}|c{int(complete)}|{word}"

    def _is_filler(self, tok):
        """A word that is neither a filter nor a repair opener: the shopper has moved on."""
        if not tok or tok in REPAIR_OPENERS:
            return False
        if any(ch.isdigit() for ch in tok) or tok.startswith("₹"):
            return False
        parts = tok.replace("-", " ").split()
        return not any(p in self.filter_tokens for p in parts)

    def _confidence(self, cands, st, tok):
        """A calibrated-ish probability that the current best guess is the final product."""
        if not cands:
            return 0.0
        base = 1.0 / len(cands)
        if st.pending or st.unresolved_repair:
            base *= 0.5
        if len(cands) == 1 and self._is_filler(tok):
            base = min(1.0, base * 0.97 + 0.03)
        elif len(cands) == 1:
            base *= 0.85
        return base

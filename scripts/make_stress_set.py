"""Generate a synthetic stress set in dev.jsonl format, with wording the dev set does not use.

    python scripts/make_stress_set.py --n 600 --out data/stress.jsonl
    python ps1-anticipatory-commerce/evaluate.py --agent engine/agent.py --data data/stress.jsonl

Targets are drawn from the catalogue so that the stated filters pick out exactly one product.
Covers: unseen synonyms, number words (English + Hindi), slot orders, self-repairs at the
value or at the end, late constraints, negation-free fillers, and Hinglish frames.
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ps1-anticipatory-commerce"))
from search import load_catalogue, search  # noqa: E402

CAT_FORMS = {
    "running shoes": ["running shoes", "jogging shoes", "sports shoes", "trainers", "runners"],
    "sneakers": ["sneakers", "casual shoes", "canvas shoes", "kicks"],
    "sandals": ["sandals", "slides", "flip flops", "chappals", "sliders", "floaters"],
    "t-shirts": ["t-shirt", "tee", "tshirt", "tee shirt", "round neck tee"],
    "shirts": ["shirt", "formal shirt", "button-down"],
    "jeans": ["jeans", "denims", "denim jeans"],
    "dresses": ["dress", "frock", "maxi dress"],
    "kurtas": ["kurta", "kurti"],
    "hoodies": ["hoodie", "hooded sweatshirt", "sweatshirt", "pullover"],
    "jackets": ["jacket", "bomber jacket", "windcheater"],
    "track pants": ["track pants", "joggers", "sweatpants", "trackpants", "lowers"],
    "backpacks": ["backpack", "rucksack", "laptop bag", "school bag"],
    "caps": ["cap", "baseball cap"],
    "headphones": ["headphones", "earphones", "headset", "earbuds"],
    "watches": ["watch", "wristwatch", "wrist watch"],
    "wallets": ["wallet", "billfold", "card holder"],
}
COL_FORMS = {"black": ["black", "jet black", "kaala"], "white": ["white", "off white", "safed"],
             "navy": ["navy", "navy blue", "dark blue"], "blue": ["blue", "sky blue", "neela"],
             "red": ["red", "laal", "crimson"], "green": ["green", "bottle green", "hara"],
             "olive": ["olive", "olive green", "army green"], "grey": ["grey", "gray", "charcoal"],
             "beige": ["beige", "cream", "khaki"], "brown": ["brown", "chocolate brown", "bhura"],
             "maroon": ["maroon", "burgundy", "wine"], "yellow": ["yellow", "mustard", "peela"],
             "pink": ["pink", "gulabi", "baby pink"], "gold": ["gold", "golden"],
             "silver": ["silver", "chrome"], "tan": ["tan", "camel"]}
SIZE_FORMS = {"XS": ["XS", "extra small", "size XS"], "S": ["small", "size S", "S size"],
              "M": ["medium", "size M", "M size"], "L": ["large", "size L", "L size"],
              "XL": ["XL", "extra large", "size XL"], "XXL": ["XXL", "double XL", "2XL", "size XXL"]}
NUM_EN = {6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten", 11: "eleven"}
NUM_HI = {6: "chhe", 7: "saat", 8: "aath", 9: "nau", 10: "das", 11: "gyarah"}


def say_size(s, hinglish):
    if s in SIZE_FORMS:
        return random.choice(SIZE_FORMS[s])
    v = int(s)
    if v >= 28:
        return random.choice([f"waist {v}", f"size {v}", f"{v} waist"])
    if hinglish and random.random() < .5:
        return f"{NUM_HI[v]} number"
    return random.choice([f"size {v}", f"UK {v}", f"size {NUM_EN[v]}", f"size {v} UK"])


def say_price(v, hinglish):
    th, hu = divmod(v, 1000)
    words_en = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven",
                8: "eight", 9: "nine"}
    forms = [f"under {v}", f"below Rs. {v}", f"less than ₹{v}", f"within {v:,}",
             f"max {v} rupees", f"not more than {v}", f"up to {v / 1000:g}k", f"budget {v}"]
    if hu == 0 and th in words_en:
        forms += [f"under {words_en[th]} thousand", f"budget of {th}k"]
    if hu == 500 and th in words_en:
        forms += [f"below {words_en[th]} thousand five hundred"]
    if hinglish:
        forms = [f"{v} tak", f"{v} se kam", f"{v} ke andar"]
        if hu == 500 and 0 < th < 10:
            forms += [f"saadhe {['', 'ek', 'do', 'teen', 'chaar', 'paanch', 'chhe', 'saat', 'aath', 'nau'][th]} hazaar tak"]
        if hu == 0 and 0 < th < 10:
            forms += [f"{['', 'ek', 'do', 'teen', 'chaar', 'paanch', 'chhe', 'saat', 'aath', 'nau'][th]} hazaar se kam"]
    return random.choice(forms)


def make(rows, n, seed):
    random.seed(seed)
    out = []
    by_title = {}
    for p in rows:
        by_title.setdefault(p["title"], []).append(p)
    attempts = 0
    while len(out) < n and attempts < n * 50:
        attempts += 1
        p = random.choice(rows)
        hinglish = random.random() < 0.12
        f = {"category": p["category"], "colour": p["colour"], "size": p["size"] or None,
             "brand": p["brand"], "max_price": None}
        # optionally drop brand or size, optionally add a price, keep only if unique
        if random.random() < 0.15:
            f["brand"] = None
        if f["size"] and random.random() < 0.1:
            f["size"] = None
        if random.random() < 0.8:
            f["max_price"] = int(round(p["price"] * random.uniform(1.0, 1.35) / 100.0) * 100) + 100
        q = {k: v for k, v in f.items() if v}
        hits = search("", q, k=5)
        if len(hits) != 1 or hits[0]["product_id"] != p["product_id"]:
            continue
        parts = []
        if f["colour"]:
            parts.append(("colour", random.choice(COL_FORMS[f["colour"]])))
        if f["brand"]:
            parts.append(("brand", random.choice([f["brand"], f"from {f['brand']}", f"by {f['brand']}", f"{f['brand']} brand"])))
        parts.append(("category", random.choice(CAT_FORMS[f["category"]])))
        if f["size"]:
            parts.append(("size", say_size(f["size"], hinglish)))
        if f["max_price"]:
            parts.append(("max_price", say_price(f["max_price"], hinglish)))
        head = [x for x in parts if x[0] in ("colour", "brand", "category")]
        tail = [x for x in parts if x[0] not in ("colour", "brand", "category")]
        random.shuffle(head)
        random.shuffle(tail)
        parts = head + tail if random.random() < .7 else random.sample(parts, len(parts))
        tags = []
        # late constraint: move one slot after a "finished" sounding break
        late = None
        if random.random() < 0.15 and len(parts) > 2:
            late = parts.pop(random.randrange(len(parts)))
            tags.append("late_constraint")
        # correction: say a wrong value first, then repair it (immediately or at the end)
        corr = None
        if random.random() < 0.2:
            slot = random.choice([x[0] for x in parts if x[0] in ("colour", "size", "brand")] or ["colour"])
            corr = slot
            tags.append("correction")
        opener = random.choice(["", "", "hey, can you get me", "I want", "show me", "I'm after",
                                "looking for", "need", "could you find"]) if not hinglish else \
            random.choice(["mujhe", "bhaiya, dikhao", "mere liye", "kya aapke paas"])
        text_parts = [opener] if opener else []
        repair_tail = None
        for slot, phrase in parts:
            if corr == slot:
                wrong = None
                if slot == "colour":
                    wrong = random.choice([c for c in COL_FORMS if c != f["colour"]])
                elif slot == "brand":
                    wrong = random.choice([b for b in {r["brand"] for r in rows} if b != f["brand"]])
                elif slot == "size":
                    pool = ["XS", "S", "M", "L", "XL", "XXL"] if f["size"] in SIZE_FORMS else [x for x in ("6", "7", "8", "9", "10", "11") if x != f["size"]]
                    wrong = random.choice([x for x in pool if x != f["size"]])
                wrong_phrase = say_size(wrong, False) if slot == "size" else wrong
                if random.random() < 0.6:
                    marker = random.choice(["no wait,", "sorry,", "oops,", "I mean", "make that",
                                            "actually,", "or rather", "nahi,", "matlab"])
                    text_parts += [wrong_phrase + ",", marker, phrase]
                else:
                    text_parts.append(wrong_phrase)
                    repair_tail = random.choice(["sorry, I meant", "wait, I meant", "no, change that to",
                                                 "actually, make it"]) + " " + phrase
            else:
                text_parts.append(phrase)
        if late:
            text_parts[-1] += "."
            text_parts += [random.choice(["oh, and", "also,", "one more thing,", "and make sure it's"]), late[1]]
        if repair_tail:
            text_parts[-1] += "."
            text_parts.append(repair_tail)
        if hinglish:
            text_parts.append(random.choice(["chahiye", "milega?", "dikhao na", "hai kya?"]))
            tags.append("code_mixed")
        elif random.random() < 0.5:
            text_parts.append(random.choice(["please", "for my sister", "for a trip", "thanks",
                                             "if it's in stock", "for daily use", "asap"]))
        text = " ".join(text_parts)
        words = text.split()
        out.append({"id": f"stress-{len(out) + 1:04d}", "text": text, "words": words,
                    "filters": f, "target": p["product_id"], "earliest": len(words), "tags": sorted(set(tags))})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(ROOT / "data" / "stress.jsonl"))
    a = ap.parse_args()
    reqs = make(load_catalogue(), a.n, a.seed)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in reqs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(reqs)} requests to {a.out}")

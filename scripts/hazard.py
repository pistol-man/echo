"""Dev analysis: when does the candidate set first become one product, and is it right?"""
import json, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ps1-anticipatory-commerce"))
from search import load_catalogue
from engine.parser import IntentParser
cat = load_catalogue(); p = IntentParser(cat)

def cands(st):
    out = []
    for r in cat:
        ok = True
        for k, v in st.filters.items():
            if k == "max_price":
                ok &= r["price"] <= v
            elif isinstance(v, frozenset):
                ok &= r[k].lower() in v
            else:
                ok &= r[k].lower() == str(v).lower()
        out += [r] if ok else []
    return out

reqs = [json.loads(l) for l in open(ROOT / "ps1-anticipatory-commerce" / "dev.jsonl")]
rows = []
for r in reqs:
    n = len(r["words"]); hist = []
    for t in range(1, n + 1):
        st = p.parse(r["words"][:t])
        c = cands(st)
        hist.append((t, len(c), c[0]["product_id"] if len(c) == 1 else None, bool(st.pending), st.unresolved_repair, st.last_change_word))
    rows.append((r, hist))
# policy: commit at first t where singleton held for >= k words and not pending
for k in range(0, 5):
    wrong = right = 0; early = 0
    for r, hist in rows:
        n = len(r["words"]); run = 0; prev = None
        for (t, nc, pid, pend, unres, lc) in hist:
            if pid and pid == prev: run += 1
            else: run = 1 if pid else 0
            prev = pid
            if pid and run > k and not pend and not unres:
                if pid == r["target"]: right += 1; early += (n - t) / n
                else: wrong += 1; print("  WRONG k=%d" % k, r["id"], r["tags"], "@", t, r["text"]) if k == 1 else None
                break
    print(f"k={k} right={right} wrong={wrong} earliness={early/len(rows):.3f} est_score={(0.4*300 + 0.6*early - 1.4*wrong)/3:.1f}")

print("\n--- words after the singleton point (k=0) ---")
nxt = collections.defaultdict(collections.Counter)
for r, hist in rows:
    for (t, nc, pid, pend, unres, lc) in hist:
        if pid and not pend and not unres:
            w = r["words"][t].lower().strip(",.?!") if t < len(r["words"]) else "<END>"
            nxt["right" if pid == r["target"] else "WRONG"][w] += 1
            break
for k, c in nxt.items(): print(k, c.most_common(60))

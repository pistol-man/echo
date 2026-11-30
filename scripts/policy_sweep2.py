"""Dev tool: test 'already-corrected' and '1 clean word' gate variants on dev + stress sets."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ps1-anticipatory-commerce"))
import evaluate
from engine import agent as A

def variant(after_repair, one_clean):
    class V(A.Agent):
        def observe(self, word):
            out = super().observe(word)
            if "commit" in out or self.committed or not self.candidate:
                return out
            st = self.state; tok = word.lower().strip(",.?!;:\"'")
            if st.pending or st.unresolved_repair or tok in A.REPAIR_OPENERS:
                return out
            ok = False
            if after_repair and st.repairs and not st.unresolved_repair:
                ok = True                                    # a correction already happened and resolved
            if one_clean and len(self.words) > self.since:
                since = self.words[self.since:]
                clean = not any(w.lower().strip(",.?!;:") in A.REPAIR_OPENERS for w in since) and \
                    not any(w[-1] in ",.?!;:" for w in self.words[self.since - 1:])
                ok = ok or clean
            if ok:
                self.committed = self.candidate["product_id"]; out["commit"] = self.committed
            return out
    return V

sets = {"dev": ROOT / "ps1-anticipatory-commerce/dev.jsonl", "stress": ROOT / "data/stress.jsonl", "stress2": ROOT / "data/stress2.jsonl"}
for name, cls in [("current", A.Agent), ("+after_repair", variant(True, False)), ("+one_clean", variant(False, True)), ("+both", variant(True, True))]:
    row = []
    for sname, path in sets.items():
        reqs = [json.loads(l) for l in open(path)]
        s = evaluate.summarise(evaluate.run(cls, reqs)[0])
        row.append(f"{sname} {s['score']:.1f}/w{s['wrong_commits']}")
    print(f"{name:15}", "  ".join(row))

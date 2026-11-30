"""Dev tool: compare commit-gate variants (filler-only vs. also committing on consistent filter words)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ps1-anticipatory-commerce"))
import evaluate
from engine import agent as A

def variant(min_gap, allow_boundary):
    class V(A.Agent):
        def observe(self, word):
            out = super().observe(word)
            if "commit" in out or self.committed or not self.candidate:
                return out
            st = self.state
            tok = word.lower().strip(",.?!;:\"'")
            since = self.words[self.since:]          # words after the candidate formed
            if (len(since) >= min_gap and not st.pending and not st.unresolved_repair
                    and tok not in A.REPAIR_OPENERS
                    and not any(w.lower().strip(",.?!") in A.REPAIR_OPENERS for w in since)
                    and (allow_boundary or not any(w[-1] in ",.?!" for w in self.words[self.since - 1:]))):
                self.committed = self.candidate["product_id"]; out["commit"] = self.committed
            return out
    return V

reqs = [json.loads(l) for l in open(ROOT / "ps1-anticipatory-commerce" / "dev.jsonl")]
for name, cls in [("filler-only", A.Agent)] + [(f"gap>={g} boundary={b}", variant(g, b)) for g in (1, 2, 3) for b in (False, True)]:
    res, _ = evaluate.run(cls, reqs); s = evaluate.summarise(res)
    print(f"{name:24} score {s['score']:.1f}  wrong {s['wrong_commits']}  early {s['early_share']:.3f}")

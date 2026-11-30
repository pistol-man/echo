"""Dev tool: compare the parser's filters at the last word with the gold filters in dev.jsonl."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ps1-anticipatory-commerce"))
from search import load_catalogue
from engine.parser import IntentParser

p = IntentParser(load_catalogue())
reqs = [json.loads(l) for l in open(ROOT / "ps1-anticipatory-commerce" / "dev.jsonl")]
bad = 0
for r in reqs:
    st = p.parse(r["words"])
    got = st.as_report()
    gold = {k: r["filters"].get(k) for k in got}
    diff = {k: (got[k], gold[k]) for k in got if str(got[k]).lower() != str(gold[k]).lower()}
    if diff:
        bad += 1
        if "-q" not in sys.argv:
            print(r["id"], r["tags"], "|", r["text"], "|", diff, "| unk", st.unknown_words)
print(f"{len(reqs) - bad}/{len(reqs)} exact")

"""Learn when an early commit is safe: a hazard table over prefix states.

    python scripts/train_hazard.py                    # trains on data/train_synth.jsonl only

For every word at which the agent holds exactly one candidate, we record the state bucket
(Agent.risk_key) and whether the candidate later turned out wrong (a self-repair changed it).
A bucket is marked safe when the upper confidence bound of its failure rate is below the
break-even risk implied by the scoring weights:

    commit pays  +0.6 * e      (e = share of the request still to come)
    a wrong one  -1.0          (and loses the earliness)
    => safe if  UCB(P(wrong))  <  0.6*e / (1 + 0.6*e)  /  MARGIN

dev.jsonl is never used here; it is kept for validation.
"""
import json, math, sys, collections
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ps1-anticipatory-commerce"))
import evaluate
from engine.agent import Agent, HAZARD_TABLE

MIN_N = 60          # buckets with less evidence are never trusted
Z = 2.33            # one-sided 99% Wilson upper bound
MARGIN = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0   # extra safety factor on break-even


def wilson_upper(fails, n, z=Z):
    if n == 0:
        return 1.0
    p = fails / n
    den = 1 + z * z / n
    centre = p + z * z / (2 * n)
    rad = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre + rad) / den


def main():
    reqs = [json.loads(l) for l in open(ROOT / "data" / "train_synth.jsonl")]
    tools = evaluate.Tools()
    agent = Agent(tools, use_hazard=False)
    stats = collections.defaultdict(lambda: [0, 0, 0.0])          # n, fails, sum of e
    for r in reqs:
        agent.start(r["id"])
        n = len(r["words"])
        for t, w in enumerate(r["words"], 1):
            agent.observe(w)
            st = agent.state
            tok = w.lower().strip(",.?!;:\"'")
            if not agent.candidate or st.pending or st.unresolved_repair or st.repairs:
                continue
            if tok in {"no", "nope", "nahi", "wait", "sorry", "oops"}:
                continue
            key = agent.risk_key(st, tok)
            b = stats[key]
            b[0] += 1
            b[1] += agent.candidate["product_id"] != r["target"]
            b[2] += (n - t) / n
    buckets = {}
    for key, (cnt, fails, esum) in sorted(stats.items()):
        e = esum / cnt
        g = 0.6 * e
        threshold = g / (1 + g) / MARGIN
        ucb = wilson_upper(fails, cnt)
        safe = cnt >= MIN_N and ucb < threshold
        buckets[key] = {"n": cnt, "fails": fails, "rate": round(fails / cnt, 4), "ucb": round(ucb, 4),
                        "mean_remaining": round(e, 3), "threshold": round(threshold, 4), "commit": safe}
        print(f"{key:24} n={cnt:6} fails={fails:5} rate={fails/cnt:.4f} ucb={ucb:.4f} thr={threshold:.4f} {'SAFE' if safe else ''}")
    HAZARD_TABLE.write_text(json.dumps({"trained_on": "data/train_synth.jsonl", "min_n": MIN_N, "z": Z,
                                        "margin": MARGIN, "buckets": buckets}, indent=1))
    print("wrote", HAZARD_TABLE)


if __name__ == "__main__":
    main()

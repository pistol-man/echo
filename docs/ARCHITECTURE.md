# Architecture note (1 page)

```
 words ──► IntentParser ──► IntentState ──► Prefetch? ──► candidate pool ──► Stability gate ──► commit
 (STT /     (re-reads the    (slots, pending,  (cardinality     (cached results of   (filler / fluent      (show
  typing)    whole prefix)    repairs, negs)    model ≤ 48?)      ONE counted search)  consistent; no pause, product)
                                                                                       no repair opener)
 finish() ──► re-parse full request ──► committed product still satisfies every filter? ──► answer
                                       └─ no ──► search with final filters (relax only if empty)
```

| Module | File | Notes |
|---|---|---|
| Lexicon | `engine/lexicon.py` | Synonyms, spoken sizes, English and Hindi numbers, repair, price and size cues. Canonical values come from `catalogue.csv`. |
| Parser | `engine/parser.py` | Longest-match phrase table, number-span grammar (`forty five hundred`, `saadhe teen hazaar`, `1.5k`). Price or size is decided from the cues around a number. *Pending* marks phrases that may still grow. Negation ("not black") becomes an exclusion. Last mention per slot wins. |
| Agent | `engine/agent.py` | `CardinalityModel` (per-category attribute frequencies), prefetch, the `_stable` commit gate, and `finish()` verification. Implements the kit's `Agent` interface. |
| API | `backend/app.py` | FastAPI WebSocket `/ws/anticipate`: per-word updates (filters, confidence, highlights, candidates, commit). STT revisions trigger a replay. `/api/orders` refuses unless `confirmed: true`. |
| Voice product | `frontend/components/EchoVoice.tsx`, `lib/voice.ts` | `/`: a conversational loop (listen → show the product early → speak → "buy it" → confirm → order), refinement by voice, and a spending-limit guardrail. TTS is OpenRouter Kokoro-82M through `backend/tts.py`, with the browser voice as fallback. |
| Lab UI | `frontend/components/AnticipatoryShop.tsx` | Web Speech API interim results (en-IN / hi-IN), type-as-you-go, dev-set replay, slot-coloured transcript, repair strike-through, candidate funnel, confirm-to-buy. |

## Key design decisions
1. **Show ≠ buy.** The benchmark's *commit* is "show the shopper this product". In the app, buying is a separate, explicit confirmation (AP2's intent mandate vs cart mandate). The agent never spends money on a guess.
2. **Why the gate, not a confidence threshold alone.** If the parse is right and no correction follows, a unique candidate under the filters heard so far *must* be the target, because later constraints only narrow. The only failure mode is a self-repair *after* uniqueness. Dev analysis showed that the word after a correct unique match is usually filler ("for", "if", "please", "chahiye"). The word after a wrong one is a repair opener ("no", "sorry", "wait", "I"). So the gate waits for evidence that the shopper has moved on.
3. **Expected-utility check.** A wrong commit costs 1.0; earliness pays at most 0.6 × share-remaining (about 0.1 on average). Committing is worth it only when P(repair follows) is below about 10%. Committing at the very first unique word had a 7% wrong rate, which is too risky. The gate brings it to 0 on dev and on both stress sets.
4. **Searches.** The first search is free and each extra one costs 0.02, while one word of earliness is worth about 0.04. So the agent prefetches as soon as the estimated pool fits in one page (≤ 48 of 60). It searches again only when a correction moves the request outside the cached pool. `MAX_SEARCHES` sets the per-request limit.
5. **One repair per request.** Once a self-repair has been heard and resolved, a unique candidate is committed at once, because shoppers rarely correct themselves twice. This was worth +0.7 points with no new wrong commits on dev or either stress set. A variant that committed after one clean word *did* add wrong commits, so it was rejected.
6. **Honest search accounting.** The catalogue is read at start-up only to build vocabularies and the cardinality model. Every product the agent answers with came from a counted `tools.search`.

## Numbers
dev.jsonl: score 45.4 (baseline 20.0), accuracy 1.000, 0 wrong commits, 1.06 searches/request, 0.11 ms/word.
Stress set (600 unseen-wording requests): 44.4, accuracy 1.000, 0 wrong commits.

## Experiment: a learnt hazard table (kept, but off)
`scripts/train_hazard.py` buckets every unique-candidate moment by four features:
- words since the candidate became unique;
- a spoken pause (punctuation);
- whether the request is complete;
- the type of the word just heard.

It learns each bucket's failure rate from 5,000 synthetic requests, and marks a bucket safe when the 99% Wilson upper bound is below the break-even risk 0.6e/(1+0.6e). On the synthetic distribution it looked clean: committing on the very word that makes a complete request unique had a 0.86% failure rate. On `dev.jsonl` the same rule caused **6 wrong commits**, because the real generator places end-of-request corrections after complete-sounding requests more often than our replica does. We therefore ship `USE_HAZARD = False`. The hand-built gate scores 45.4 with 0 wrong commits; the riskiest learnt variant scored 45.6 with 4 wrong commits. Lesson: a risk model calibrated on synthetic data can't certify near-zero error on another generator, so calibration must come from that generator's own data.

## Limits and next steps
- Repairs with no marker after a long fluent stretch are still possible, and the gate is tuned against them.
- A learned hazard model (logistic, trained on synthetic repairs) could replace the hand-set gate once more data exists.
- Vocabulary growth: words the parser cannot place are tracked (`IntentState.unknown_words`), and can be promoted to the lexicon offline.

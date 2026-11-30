# Echo: an anticipatory shopping agent that is never early and wrong
*Techfest 2026-27 AgentX · Challenge 1: Anticipatory Commerce*

**Problem.** Shopping assistants wait for the shopper to finish. Anticipating is easy; knowing when a guess is safe to show is hard, because shoppers self-correct ("black, no wait, white") and add constraints late.

**What we built.** Echo reads a request one word at a time and keeps an *open intent* (revisable filters) separate from a *closed commit* (one product shown). Buying is a third, explicit step that only the shopper can take, mirroring the intent/cart mandate split in Google's AP2 payments protocol.

1. **Incremental intent parser.** It turns each prefix into category, colour, size, brand and budget. It handles synonyms, spoken sizes ("double XL"), English and Hindi number words ("saadhe teen hazaar" = 3,500) and Hinglish. "Last mention wins" absorbs corrections. Phrases still growing ("under two…") are marked pending, never guessed.
2. **Speculative prefetch.** A query-planner-style cardinality model learnt from the catalogue decides when one counted search returns the complete candidate pool. Later words narrow that pool locally, for 1.06 searches per request.
3. **Stability-gated commit.** A unique candidate is shown only once the shopper moves on to filler ("for my brother", "chahiye"), or keeps adding consistent constraints with no pause and no repair opener ("sorry", "I mean", "nahi"). Late constraints only narrow, so self-repair is the one real risk, and this adaptive read/write policy, borrowed from simultaneous translation, targets it.
4. **Verification.** The final answer is re-checked against every filter in the full request, and a saved size never outranks what the shopper said.

**Results** (official `evaluate.py`, dev.jsonl):
- **Score 45.4** vs baseline 20.0.
- **Accuracy 1.000** vs baseline 0.527.
- **0 wrong commits**.
- 1.06 searches per request vs baseline 1.53.
- 0.11 ms per word.

Every tag (corrections, late constraints, Hinglish) is perfect. On a 600-request stress set with wording not found in dev, Echo scores 44.4, again with 1.000 accuracy and zero wrong commits.

**Innovation.**
- Commit timing is risk-controlled selective prediction: a wrong commit costs 1.0 and earliness pays at most 0.6, so the agent commits only on evidence of stability.
- Commit (show) and purchase (buy) are separate steps, so the agent never spends money on a guess.
- A **voice-first product**: live speech-to-text feeds the engine word by word, the product appears mid-sentence, an open-source neural voice (Kokoro-82M) answers, and "buy it" then "yes" places the order.

**Cost and scale.** The engine is pure-Python standard library: about 0.1 ms of CPU per word and about one catalogue search per request, so one vCPU serves thousands of requests per second. Browser speech-to-text is free, and the open-source Kokoro-82M voice costs about ₹0.005 per spoken reply.

**Impact.** The right product appears while the shopper is still talking, without the trust cost of a wrong guess, which matters most for voice and Hinglish-speaking shoppers.

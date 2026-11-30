# State of the art we drew on, and how each idea maps to Echo

This was compiled from a web survey on 2026-11-30. Sources are listed so you can check them; re-verify any figure before quoting it on stage.

| Idea (who) | What it does | Where it lives in Echo |
|---|---|---|
| Wait-k and adaptive READ/WRITE policies in simultaneous translation; DaP ("write when more input would not change the output") | Decide per token whether to wait or emit | `Agent._stable`: commit only when more words are unlikely to change the product |
| Incremental units with add/revoke/commit (incremental dialogue processing survey, 2025) | Hypotheses stay revocable until committed | Open `IntentState` (revisable) vs closed commit |
| End-of-turn models (LiveKit turn detector, Deepgram Flux `EagerEndOfTurn` / `TurnResumed`) | An eager threshold starts work; a resume cancels it | The prefetch search fires on a loose threshold; the commit needs stability |
| Streaming STT `stability` vs `confidence` (Google STT v2) | A partial word may still be revised | Pending phrases are never guessed; transcript revisions trigger a replay |
| Instacart Intent Engine (2025): LLM slot filling with taxonomy guardrails and cached head queries | Constrained, cached query understanding | Catalogue-derived vocabularies and a lexicon of synonyms; unknown words are tracked for offline promotion |
| AmazonQAC (EMNLP 2024): predict the full intent from a prefix | Semantic, not just lexical, completion | Filters predicted from the prefix; candidates narrowed before the request ends |
| Conformal abstention / risk control (DeepMind 2024; CRC, ICLR 2024) | Answer only when P(wrong) ≤ α | Expected-utility commit rule, calibrated on dev and held-out stress sets |
| "Teaching BERT to Wait" (NAACL 2022): streaming disfluency detection | Wait about one token around repairs | Repair openers and pauses block commits; "last mention wins" applies the repair |
| Google AP2 (intent vs cart mandate), OpenAI/Stripe ACP, Visa/Mastercard agent tokens, Shopify UCP | Separate discovery from an authorised purchase | Commit = show; buying needs an explicit confirmation (`/api/orders` requires `confirmed: true`) |
| Flipkart Hinglish query understanding (about 21% of queries are code-mixed) | Normalise code-mixed text before parsing | Hindi colours, numbers (`saadhe teen hazaar`), cues (`se kam`, `tak`, `ke andar`), repairs (`nahi`, `matlab`) |
| Speculative / streaming RAG | Retrieve from a partial utterance; cancel unused threads | Prefetch the candidate pool once, then filter locally; re-search only when a correction leaves the pool |

## Sources
- TransLLaMA (EMNLP 2024 Findings): https://aclanthology.org/2024.findings-emnlp.27.pdf
- Simultaneous MT with LLMs: https://arxiv.org/abs/2310.14853
- Incremental processing survey: https://arxiv.org/html/2501.00953v2
- LiveKit turn detection: https://livekit.com/blog/using-a-transformer-to-improve-end-of-turn-detection
- Deepgram Flux eager end-of-turn: https://developers.deepgram.com/docs/flux/voice-agent-eager-eot
- Google STT streaming results: https://docs.cloud.google.com/speech-to-text/docs/reference/rest/v2/StreamingRecognitionResult
- AmazonQAC: https://arxiv.org/html/2411.04129v1
- Instacart Intent Engine: https://tech.instacart.com/building-the-intent-engine-how-instacart-is-revamping-query-understanding-with-llms-3ac8051ae7ac
- Conformal Risk Control: https://arxiv.org/abs/2208.02814
- Conformal abstention: https://arxiv.org/html/2405.01563
- Streaming disfluency detection: https://arxiv.org/abs/2205.00620
- Google AP2: https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol
- Agentic Commerce Protocol: https://github.com/agentic-commerce-protocol/agentic-commerce-protocol
- Visa Trusted Agent Protocol: https://developer.visa.com/capabilities/trusted-agent-protocol
- Shopify UCP: https://shopify.engineering/UCP
- Rezolve brainpowa: https://rezolve.com/brainpowa/
- Flipkart code-mixed queries: https://arxiv.org/abs/2208.03713

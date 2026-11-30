# Echo: anticipatory commerce

A shopping agent that finds the right product **before the shopper finishes the request**, and never shows a wrong one. Built for Techfest 2026-27 AgentX, Challenge 1 (problem statement: [`docs/AgentX-problem-statement.pdf`](docs/AgentX-problem-statement.pdf)).

| dev.jsonl (official `evaluate.py`) | Baseline | **Echo** |
|---|---|---|
| Score | 20.0 | **45.4** |
| Accuracy | 0.527 | **1.000** |
| Wrong commits | 0 | **0** |
| Searches / request | 1.53 | **1.06** |
| Latency | — | 0.11 ms/word |

**Maximum possible on dev is 49.8**: 100% accuracy, zero wrong commits, one search, and every product committed at the earliest word that pins it down for good (oracle earliness 16.3%). Echo reaches 45.4, about 91% of that, without a single wrong commit.

Every tag (correction, late_constraint, code_mixed, plain) scores 1.000 accuracy with 0 wrong commits. A 600-request stress set with unseen wording ([`data/stress.jsonl`](data/stress.jsonl)) scores **44.4**, again with 1.000 accuracy and 0 wrong commits.

**Stretch goals, all three:**
- **Hindi–English requests** — Roman script and Devanagari both parse.
- **A voice-first product** at `/`: live speech-to-text, a spoken reply in a neural voice, and "buy it" then "yes" to order.
- **A tunable search cap per request** — `MAX_SEARCHES`, also adjustable on the `/lab` page.

- **Abstract:** [`ABSTRACT.md`](ABSTRACT.md) (under 500 words).
- **Architecture note:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
- **State of the art we adapted:** [`docs/RESEARCH.md`](docs/RESEARCH.md).
- **3-minute video script:** [`docs/PITCH.md`](docs/PITCH.md).

## Repository layout
```
engine/                      the agent (Python standard library only)
  lexicon.py                 synonyms, spoken sizes, English and Hindi numbers, repair and price cues
  parser.py                  incremental intent parser: words so far -> filters, pending, repairs
  agent.py                   Agent for evaluate.py: cardinality prefetch, stability gate, verification
backend/                     FastAPI: WebSocket /ws/anticipate, products, mock orders, neural voice proxy
frontend/                    Next.js UI: speak (browser STT), type-as-you-go, replay dev requests, buy flow
ps1-anticipatory-commerce/   the official starter kit, unmodified (catalogue, search, dev set, evaluator)
results/                     submission outputs on dev.jsonl (--log) and on the stress set
scripts/                     dev tools: parser check, policy sweeps, stress-set generator, hazard-table trainer
legacy/                      the earlier VoiceCart/Echo code this project was rebuilt from (not used)
```

## Run it in VS Code (recommended)
1. Open the `TreeHacks2026` folder in VS Code (**File → Open Folder…**).
2. **First time only:** press `Cmd+Shift+P` → **Tasks: Run Task** → **Echo: first-time setup**. This creates the Python venv and runs `npm install`.
3. Press `Cmd+Shift+P` → **Tasks: Run Task** → **Echo: run app**. The backend (port 8000) and frontend (port 3000) start in two terminal panels.
4. Open **http://localhost:3000** in Chrome or Edge and allow the microphone.
5. To score the agent: **Tasks: Run Task** → **Echo: score on dev.jsonl**.

Optional keys go in `backend/.env` (copy `backend/.env.example`); restart the backend task afterwards.

## 1. Score the agent (no install, no keys)
Requires Python 3.9 or later.
```bash
cd ps1-anticipatory-commerce
python3 evaluate.py --agent ../engine/agent.py --log ../results/dev_results.jsonl
python3 evaluate.py --agent ../engine/agent.py --data ../data/stress.jsonl
```

## 2. Run the live demo
**Backend** (Python 3.10 or later):
```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # optional: add OPENROUTER_API_KEY for the neural voice
.venv/bin/uvicorn app:app --port 8000
```

**Frontend** (Node 18 or later), in a second terminal:
```bash
cd frontend
npm install
cp example.env.local .env.local  # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:3000 in **Chrome or Edge** (they provide live speech-to-text).

**`/` — Echo, the voice-first product.**
- Tap *Start talking* and shop by voice in English or Hinglish (EN / हिं toggle).
- The product card appears while you are still talking, with a chime.
- Echo then reads the product out, and you can say "buy it" and then "yes", or refine with "in black instead".
- Sample buttons replay a request word by word without a mic, for demos.
- **Echo's reasoning panel** (toggle: *Reasoning*) is a live, plain-English trace of every decision: slots heard, corrections, searches, narrowing, *why it is holding*, *why it showed the product*, and the final verification.
- **Saved sizes** (the *My sizes* chip) are applied when you don't say a size, so "black Pacevo running shoes" shows your UK 9 three words before you finish. This happens in the app only: the benchmark agent never invents filters.

**`/lab` — under the hood, for the technical presentation.**
- Replays dev-set requests word by word, or lets you speak or type.
- Shows slot highlighting, corrections struck through, the candidate funnel, commit confidence and the search-cap control.

## Environment variables
| Variable | Where | Required? | Purpose |
|---|---|---|---|
| `OPENROUTER_API_KEY` | `backend/.env` | Optional | Neural voice through OpenRouter: `hexgrad/kokoro-82m` (open weights, Apache-2.0). Without it, the browser voice is used. |
| `ECHO_TTS_VOICE` / `ECHO_TTS_VOICE_HI` | `backend/.env` | Optional | Kokoro voices; defaults are `af_heart` (English) and `hf_alpha` (Hindi). |
| `CORS_ORIGINS` | `backend/.env` | Optional | Defaults to `http://localhost:3000`. |
| `NEXT_PUBLIC_API_URL` | `frontend/.env.local` | Optional | Defaults to `http://localhost:8000`. |

The benchmark and the demo both run with **no API keys at all**. Payments are mocked; no real payment is taken.

## How it works (short)
1. **Parse.** The prefix is re-parsed on every word. Last mention wins, so "black, no wait, white" resolves to white. Phrases that may still grow ("under two…") are marked pending and never guessed.
2. **Prefetch.** A per-category cardinality model decides when one counted search returns the whole candidate pool. Later words filter that pool locally.
3. **Gate.** A unique candidate is committed (shown) only when it is stable. That means one of three things:
   - the shopper moves on to filler;
   - the shopper keeps adding consistent constraints fluently, with no pause and no repair opener ("sorry", "I mean", "nahi");
   - the shopper has already corrected themselves once and the correction is resolved.
4. **Verify.** `finish()` re-checks the committed product against every filter in the full request.
5. **Buy.** This is a separate, explicit confirmation by the shopper. Commit means *show*, never *purchase*.

"""Anticipatory Commerce API: the engine behind a live, word-by-word shopping UI.

    cd backend && uvicorn app:app --reload --port 8000

WebSocket /ws/anticipate
    client -> {"type": "start"}                     new request
    client -> {"type": "words", "words": [...]}     the full transcript so far (STT interim
                                                   results may revise earlier words; we replay)
    client -> {"type": "finish"}                    the shopper stopped talking
    server -> {"type": "update", ...}               per word: filters, confidence, candidates,
                                                   commit, highlights, searches, latency
    server -> {"type": "final", ...}                verified final product + earliness

REST
    GET  /api/products?category=&colour=&brand=&size=&max_price=&q=&k=   browse the catalogue
    GET  /api/products/{product_id}
    GET  /api/demo-requests?tag=&n=                  sample requests from dev.jsonl for replay
    POST /api/orders {"product_id", "quantity", "confirmed": true}   place an order (mock)

"Commit" vs "purchase": the engine's commit is the shopper *seeing* the product (an intent
mandate). A purchase is a separate, explicit confirmation by the shopper (a cart mandate,
as in Google's AP2). The agent never buys on its own.
"""
import json
import random
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "ps1-anticipatory-commerce"
for p in (str(ROOT), str(KIT)):
    if p not in sys.path:
        sys.path.insert(0, p)

load_dotenv(Path(__file__).with_name(".env"), override=True)

from search import search as kit_search, load_catalogue  # noqa: E402
from engine.agent import Agent  # noqa: E402

import tts  # noqa: E402
from fastapi.responses import Response  # noqa: E402
import os  # noqa: E402

ROWS = load_catalogue()
BY_ID = {p["product_id"]: p for p in ROWS}
VOCAB = {f: sorted({p[f] for p in ROWS if p[f]}) for f in ("category", "colour", "size", "brand")}
DEV = [json.loads(line) for line in open(KIT / "dev.jsonl", encoding="utf-8") if line.strip()]
ORDERS = {}

app = FastAPI(title="Anticipatory Commerce API", version="1.0.0")
_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"],
                   allow_headers=["Content-Type"])


class CountingTools:
    """Same contract as evaluate.Tools: every search is counted."""

    def __init__(self):
        self.searches = 0

    def search(self, query="", filters=None, k=10):
        self.searches += 1
        return kit_search(query, filters, k)

    def record_search(self, n=1):
        self.searches += n


def card(p):
    return {k: p[k] for k in ("product_id", "title", "brand", "category", "colour", "size", "price",
                              "description")}


class Session:
    """One shopper request, fed word by word into the engine."""

    def __init__(self):
        self.tools = CountingTools()
        self.agent = Agent(self.tools, rows=ROWS)
        self.reset()

    def reset(self):
        self.tools.searches = 0
        self.agent.start(uuid.uuid4().hex[:8])
        self.words = []
        self.commit_word = None
        self.events = []
        self.prev = {"filters": {}, "count": None, "searches": 0, "repairs": 0, "pending": set(),
                     "gate": "", "committed": None, "profile": None}

    def feed(self, words):
        """Accept the full transcript; replay from scratch if earlier words were revised."""
        words = [w for w in words if w.strip()]
        if words[:len(self.words)] != self.words:
            self.reset()
        out = []
        for w in words[len(self.words):]:
            t0 = time.perf_counter()
            res = self.agent.observe(w) or {}
            ms = (time.perf_counter() - t0) * 1000
            self.words.append(w)
            if res.get("commit") and self.commit_word is None:
                self.commit_word = len(self.words)
            out.append(self._update(w, res, ms))
        return out

    def _update(self, word, res, ms):
        a, st = self.agent, self.agent.state
        cands = a._candidates(st)
        highlights = []
        for m in st.mentions:
            start_word = st.token_words[m.start] if m.start < len(st.token_words) else m.word
            highlights.append({"from": start_word, "to": m.word, "slot": m.slot,
                               "value": sorted(m.value) if isinstance(m.value, frozenset) else m.value,
                               "negated": m.negated})
        repair_words = sorted({st.token_words[i] for i in st.repairs if i < len(st.token_words)})
        est = a.card.estimate({k: v for k, v in st.filters.items()})
        reasoning = self._explain(word, st, cands, res)
        return {
            "reasoning": reasoning,
            "gate_reason": a.gate_reason if a.candidate else None,
            "profile_applied": st.profile_applied or None,
            "type": "update",
            "word": word,
            "index": len(self.words) - 1,
            "filters": res.get("filters") or st.as_report(),
            "category_options": sorted(st.filters["category"]) if isinstance(st.filters.get("category"), frozenset) else None,
            "confidence": res.get("confidence", 0.0),
            "pending": sorted(st.pending),
            "repairs": repair_words,
            "unresolved_repair": st.unresolved_repair,
            "highlights": highlights,
            "candidate_count": len(cands) if cands is not None else None,
            "estimated_count": round(est, 1),
            "candidates": [card(p) for p in (a._rank(cands)[:8] if cands else [])],
            "commit": card(BY_ID[res["commit"]]) if res.get("commit") else None,
            "committed_id": a.committed,
            "searches": self.tools.searches,
            "latency_ms": round(ms, 3),
        }

    def _explain(self, word, st, cands, res):
        """Plain-English trace of what changed on this word (shown live as 'Echo's reasoning')."""
        a, p, out = self.agent, self.prev, []
        words = self.words
        nice = {"category": "category", "colour": "colour", "size": "size", "brand": "brand", "max_price": "budget"}

        def fmt(k, v):
            if isinstance(v, frozenset):
                return " or ".join(sorted(v))
            return f"≤ ₹{v:,}" if k == "max_price" else str(v)

        latest = {}
        for m in st.mentions:
            if not m.negated:
                latest[m.slot] = m
        for k, v in st.filters.items():
            old = p["filters"].get(k)
            if old == v or (k == "size" and st.profile_applied and k not in latest):
                continue
            m = latest.get(k)
            heard = " ".join(words[st.token_words[m.start]:m.word + 1]) if m and m.start < len(st.token_words) else word
            if old is None:
                out.append({"kind": "slot", "text": f"Heard “{heard.strip(',.')}”, so {nice[k]} = {fmt(k, v)}"})
            else:
                out.append({"kind": "repair", "text": f"Correction: {nice[k]} {fmt(k, old)} → {fmt(k, v)}"})
        for k in st.excluded:
            if k not in p.get("excluded", {}):
                out.append({"kind": "slot", "text": f"Excluding {nice.get(k, k)}: {', '.join(map(str, st.excluded[k]))}"})
        if len(st.repairs) > p["repairs"]:
            out.append({"kind": "repair", "text": f"“{word.strip(',.')}” sounds like a correction, so the next value will replace the old one"})
        for k in sorted(st.pending - p["pending"]):
            out.append({"kind": "wait", "text": f"The {nice[k]} phrase may still continue, so I'm not guessing it yet"})
        if st.profile_applied and not p["profile"]:
            out.append({"kind": "profile", "text": f"You didn't say a size, so I'm using your saved {st.profile_applied['group']} size {st.profile_applied['size']}"})
        if self.tools.searches > p["searches"]:
            n = len(a.pool) if a.pool is not None else 0
            more = "+" if not a.pool_complete else ""
            out.append({"kind": "search", "text": f"Searched the catalogue (search #{self.tools.searches}): {n}{more} products match {', '.join(f'{k}={v}' for k, v in (a.pool_filters or {}).items())}"})
        count = len(cands) if cands is not None else None
        if count is not None and count != p["count"]:
            if count == 1:
                out.append({"kind": "match", "text": f"Only one product fits now: {cands[0]['title']}"})
            elif count == 0:
                out.append({"kind": "wait", "text": "Nothing fits these constraints, so I'll re-check at the end"})
            else:
                out.append({"kind": "narrow", "text": f"Narrowed to {count} products"})
        if res.get("commit"):
            out.append({"kind": "commit", "text": f"Showing it now, because {a.gate_reason}"})
        elif a.candidate and not a.committed and a.gate_reason and a.gate_reason != p["gate"]:
            out.append({"kind": "hold", "text": f"Holding: {a.gate_reason}"})
        self.prev = {"filters": dict(st.filters), "count": count, "searches": self.tools.searches,
                     "repairs": len(st.repairs), "pending": set(st.pending), "excluded": dict(st.excluded),
                     "gate": a.gate_reason if a.candidate else "", "committed": a.committed,
                     "profile": st.profile_applied or None}
        return out

    def finish(self):
        a = self.agent
        st = a._apply_profile(a.parser.parse(self.words)) if self.words else None
        final_id = a.finish() if self.words else None
        n = len(self.words)
        early = (n - self.commit_word) if (self.commit_word and a.committed == final_id) else 0
        return {
            "type": "final",
            "product": card(BY_ID[final_id]) if final_id in BY_ID else None,
            "filters": st.as_report() if st else None,
            "committed_id": a.committed,
            "commit_word": self.commit_word,
            "words": n,
            "early_words": early,
            "earliness": round(early / n, 3) if n else 0.0,
            "searches": self.tools.searches,
            "profile_applied": (st.profile_applied or None) if st else None,
            "reasoning": [{"kind": "verify", "text": (
                f"Checked the product against everything you said: still the right one. "
                f"{self.tools.searches} search{'es' if self.tools.searches != 1 else ''} in total.")
                if final_id and final_id == a.committed else
                f"Final check against your full request picked this product. {self.tools.searches} search{'es' if self.tools.searches != 1 else ''} in total."}],
        }


@app.get("/health")
def health():
    return {"status": "ok", "products": len(ROWS),
            "neural_tts": tts.available(), "tts_model": tts.MODEL if tts.available() else None}


class SpeakIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=400)
    lang: str = "en"


@app.post("/api/tts")
def speak(req: SpeakIn):
    """Neural voice via OpenRouter (Kokoro-82M). 204 = no key / failed: the browser voice is used."""
    audio, mime = tts.synthesize(req.text, req.lang)
    if audio is None:
        return Response(status_code=204)
    return Response(content=audio, media_type=mime, headers={"Cache-Control": "no-store"})


@app.get("/api/products")
def products(category: str = None, colour: str = None, brand: str = None, size: str = None,
             max_price: int = None, q: str = "", k: int = 24):
    f = {"category": category, "colour": colour, "brand": brand, "size": size, "max_price": max_price}
    try:
        hits = kit_search(q, {key: v for key, v in f.items() if v}, k=max(1, min(k, 100)))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"products": [card(p) for p in hits], "vocab": VOCAB}


@app.get("/api/products/{product_id}")
def product(product_id: str):
    if product_id not in BY_ID:
        raise HTTPException(404, "unknown product")
    return card(BY_ID[product_id])


@app.get("/api/demo-requests")
def demo_requests(tag: str = None, n: int = 12, seed: int = None):
    pool = [r for r in DEV if (tag is None or (tag == "plain" and not r["tags"]) or tag in r["tags"])]
    rnd = random.Random(seed)
    picks = rnd.sample(pool, min(n, len(pool)))
    return {"requests": [{"id": r["id"], "text": r["text"], "words": r["words"], "tags": r["tags"],
                          "target": r["target"]} for r in picks]}


class OrderIn(BaseModel):
    product_id: str
    quantity: int = Field(1, ge=1, le=10)
    confirmed: bool = False


@app.post("/api/orders")
def place_order(order: OrderIn):
    if not order.confirmed:
        raise HTTPException(400, "the shopper must confirm the purchase explicitly")
    p = BY_ID.get(order.product_id)
    if p is None:
        raise HTTPException(404, "unknown product")
    oid = "ORD-" + uuid.uuid4().hex[:8].upper()
    ORDERS[oid] = {"order_id": oid, "product": card(p), "quantity": order.quantity,
                   "total": p["price"] * order.quantity, "status": "confirmed",
                   "payment": "mock (no real payment is taken)"}
    return ORDERS[oid]


@app.websocket("/ws/anticipate")
async def anticipate(ws: WebSocket):
    await ws.accept()
    session = Session()
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "start":
                cap = msg.get("max_searches")
                if isinstance(cap, int) and 1 <= cap <= 10:
                    session.agent.max_searches = cap
                prof = msg.get("profile")
                session.agent.profile = {k: str(v)[:4] for k, v in prof.items() if k in ("apparel", "footwear", "waist") and v} \
                    if isinstance(prof, dict) else None
                session.reset()
                await ws.send_json({"type": "started"})
            elif kind == "words":
                words = [str(w)[:40] for w in (msg.get("words") or [])][:80]
                for upd in session.feed(words):
                    await ws.send_json(upd)
            elif kind == "finish":
                await ws.send_json(session.finish())
            else:
                await ws.send_json({"type": "error", "error": "unknown message type"})
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=int(os.getenv("PORT", 8000)), reload=True)

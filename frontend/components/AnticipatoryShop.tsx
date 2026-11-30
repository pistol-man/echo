"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Check, Keyboard, Loader2, Mic, MicOff, Play, RotateCcw, ShoppingBag, Sparkles, X, Zap } from "lucide-react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = API.replace(/^http/, "ws") + "/ws/anticipate";

type Product = {
  product_id: string; title: string; brand: string; category: string; colour: string;
  size: string; price: number; description: string;
};
type Highlight = { from: number; to: number; slot: string; value: string | number | string[]; negated: boolean };
type Update = {
  type: "update"; word: string; index: number;
  filters: Record<string, string | number | null>; category_options: string[] | null;
  confidence: number; pending: string[]; repairs: number[]; unresolved_repair: boolean;
  highlights: Highlight[]; candidate_count: number | null; estimated_count: number;
  candidates: Product[]; commit: Product | null; committed_id: string | null;
  searches: number; latency_ms: number;
};
type Final = {
  type: "final"; product: Product | null; committed_id: string | null; commit_word: number | null;
  words: number; early_words: number; earliness: number; searches: number;
};
type DemoReq = { id: string; text: string; words: string[]; tags: string[] };
type Mode = "voice" | "type" | "replay";

const SLOTS: { key: string; label: string; cls: string }[] = [
  { key: "category", label: "Category", cls: "bg-violet-100 text-violet-800 ring-violet-300" },
  { key: "colour", label: "Colour", cls: "bg-rose-100 text-rose-800 ring-rose-300" },
  { key: "size", label: "Size", cls: "bg-sky-100 text-sky-800 ring-sky-300" },
  { key: "brand", label: "Brand", cls: "bg-emerald-100 text-emerald-800 ring-emerald-300" },
  { key: "max_price", label: "Budget", cls: "bg-amber-100 text-amber-800 ring-amber-300" },
];
const slotCls = (s: string) => SLOTS.find((x) => x.key === s)?.cls ?? "bg-stone-100";
const inr = (n: number) => "₹" + n.toLocaleString("en-IN");
const BUY = /\b(buy|order|purchase|checkout|le lo|khareed|kharid)\b/i;
const NEGATED = /\b(don'?t|dont|do not|not|never|mat|nahi|nahin|cancel|skip|leave|forget|stop|nope|no)\b/i;
const YES = /\b(yes|yeah|confirm|haan|ha|ok|okay|sure|done|place)\b/i;
const NO = /\b(no|cancel|nahi|stop)\b/i;

function speak(text: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "en-IN";
  u.rate = 1.05;
  window.speechSynthesis.speak(u);
}

function getRecognizer(lang: string): any {
  const w = window as any;
  const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
  if (!Ctor) return null;
  const rec = new Ctor();
  rec.lang = lang;
  rec.continuous = true;
  rec.interimResults = true;
  return rec;
}

export function AnticipatoryShop() {
  const [mode, setMode] = useState<Mode>("replay");
  const [connected, setConnected] = useState(false);
  const [words, setWords] = useState<string[]>([]);
  const [updates, setUpdates] = useState<Update[]>([]);
  const [commit, setCommit] = useState<{ product: Product; index: number } | null>(null);
  const [final, setFinal] = useState<Final | null>(null);
  const [typed, setTyped] = useState("");
  const [listening, setListening] = useState(false);
  const [lang, setLang] = useState("en-IN");
  const [demos, setDemos] = useState<DemoReq[]>([]);
  const [tag, setTag] = useState<string>("correction");
  const [speed, setSpeed] = useState(380);
  const [playing, setPlaying] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<Product | null>(null);
  const [order, setOrder] = useState<any>(null);
  const [voiceNote, setVoiceNote] = useState<string>("");
  const [maxSearches, setMaxSearches] = useState(4);
  const maxSearchesRef = useRef(4);

  const ws = useRef<WebSocket | null>(null);
  const rec = useRef<any>(null);
  const silence = useRef<ReturnType<typeof setTimeout> | null>(null);
  const replayTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sent = useRef<string[]>([]);
  const finished = useRef(false);

  // ---- websocket ---------------------------------------------------------------------------
  useEffect(() => {
    let alive = true;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      const sock = new WebSocket(WS_URL);
      ws.current = sock;
      sock.onopen = () => setConnected(true);
      sock.onclose = () => {
        setConnected(false);
        if (alive) retry = setTimeout(connect, 1500);
      };
      sock.onmessage = (ev) => {
        const msg = JSON.parse(ev.data);
        if (msg.type === "update") {
          const u = msg as Update;
          setUpdates((prev) => {
            const next = prev.slice(0, u.index);
            next[u.index] = u;
            return next;
          });
          if (u.commit) {
            setCommit({ product: u.commit, index: u.index });
            speak(`Found it. ${u.commit.title}, ${u.commit.price} rupees.`);
          }
        } else if (msg.type === "final") {
          setFinal(msg as Final);
        }
      };
    };
    connect();
    return () => {
      alive = false;
      clearTimeout(retry);
      ws.current?.close();
    };
  }, []);

  const send = (obj: object) => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify(obj));
  };

  const reset = useCallback(() => {
    setWords([]); setUpdates([]); setCommit(null); setFinal(null); setOrder(null);
    setConfirming(null); setVoiceNote("");
    sent.current = []; finished.current = false;
    send({ type: "start", max_searches: maxSearchesRef.current });
  }, []);

  const pushWords = useCallback((ws_: string[]) => {
    if (finished.current) return;
    const same = ws_.length === sent.current.length && ws_.every((w, i) => w === sent.current[i]);
    if (same) return;
    sent.current = ws_;
    setWords(ws_);
    send({ type: "words", words: ws_ });
  }, []);

  const finish = useCallback(() => {
    if (finished.current || sent.current.length === 0) return;
    finished.current = true;
    send({ type: "finish" });
  }, []);

  // ---- voice -------------------------------------------------------------------------------
  const stopVoice = useCallback(() => {
    if (silence.current) clearTimeout(silence.current);
    try { rec.current?.stop(); } catch {}
    rec.current = null;
    setListening(false);
  }, []);

  const startVoice = useCallback(() => {
    const r = getRecognizer(lang);
    if (!r) {
      setVoiceNote("This browser has no speech recognition. Use Chrome or Edge, or switch to Type.");
      return;
    }
    reset();
    r.onresult = (e: any) => {
      let text = "";
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript + " ";
      const ws_ = text.trim().split(/\s+/).filter(Boolean);
      pushWords(ws_);
      if (silence.current) clearTimeout(silence.current);
      silence.current = setTimeout(() => { finish(); stopVoice(); }, 1600);
    };
    r.onerror = (e: any) => setVoiceNote(`Mic error: ${e.error}`);
    r.onend = () => setListening(false);
    rec.current = r;
    r.start();
    setListening(true);
    setVoiceNote("Listening… speak your request naturally. Pause to finish.");
  }, [lang, reset, pushWords, finish, stopVoice]);

  // Short voice command after a result: "buy it" -> confirm dialog -> "yes" -> order.
  const listenCommand = useCallback((onText: (t: string) => void) => {
    const r = getRecognizer(lang);
    if (!r) return;
    r.continuous = false;
    r.interimResults = false;
    r.onresult = (e: any) => onText(e.results[0][0].transcript as string);
    r.onend = () => setListening(false);
    rec.current = r;
    r.start();
    setListening(true);
  }, [lang]);

  // ---- typing ------------------------------------------------------------------------------
  const onType = (v: string) => {
    if (finished.current) reset();
    setTyped(v);
    const parts = v.split(/\s+/).filter(Boolean);
    const complete = /\s$/.test(v) ? parts : parts.slice(0, -1);   // a word counts once you hit space
    pushWords(complete);
  };
  const onTypeSubmit = () => {
    pushWords(typed.trim().split(/\s+/).filter(Boolean));
    finish();
  };

  // ---- replay ------------------------------------------------------------------------------
  const loadDemos = useCallback(async (t: string) => {
    try {
      const q = t === "all" ? "" : `tag=${t}&`;
      const r = await fetch(`${API}/api/demo-requests?${q}n=10`);
      setDemos((await r.json()).requests);
    } catch { setDemos([]); }
  }, []);
  useEffect(() => { loadDemos(tag); }, [tag, loadDemos]);

  const play = (d: DemoReq) => {
    if (replayTimer.current) clearTimeout(replayTimer.current);
    reset();
    setPlaying(d.id);
    let i = 0;
    const step = () => {
      i += 1;
      pushWords(d.words.slice(0, i));
      if (i < d.words.length) replayTimer.current = setTimeout(step, speed);
      else replayTimer.current = setTimeout(() => { finish(); setPlaying(null); }, speed);
    };
    replayTimer.current = setTimeout(step, 250);
  };

  // ---- purchase (explicit, separate from commit) -------------------------------------------
  const placeOrder = async (p: Product) => {
    const r = await fetch(`${API}/api/orders`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_id: p.product_id, quantity: 1, confirmed: true }),
    });
    const o = await r.json();
    setOrder(o); setConfirming(null);
    speak(`Order placed. ${o.order_id.split("-")[1]}.`);
  };
  const askBuy = (p: Product) => {
    setConfirming(p);
    speak(`Buy ${p.title} for ${p.price} rupees? Say yes to confirm.`);
    if (mode === "voice") setTimeout(() => listenCommand((t) => {
      if (YES.test(t)) placeOrder(p);
      else if (NO.test(t)) setConfirming(null);
    }), 2600);
  };
  useEffect(() => {
    if (mode !== "voice" || !final?.product || order) return;
    const p = final.product;
    const t = setTimeout(() => listenCommand((txt) => { if (BUY.test(txt) && !NEGATED.test(txt)) askBuy(p); }), 2500);
    return () => clearTimeout(t);
  }, [final]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { stopVoice(); if (replayTimer.current) clearTimeout(replayTimer.current); }, [mode, stopVoice]);

  // ---- derived -----------------------------------------------------------------------------
  const latest = updates[updates.length - 1];
  const wordTags = useMemo(() => {
    const tags: Record<number, { slot: string; superseded: boolean; negated: boolean }> = {};
    if (!latest) return tags;
    latest.highlights.forEach((h, i) => {
      const later = latest.highlights.slice(i + 1).some((o) => o.slot === h.slot && !o.negated);
      for (let w = h.from; w <= h.to; w++) tags[w] = { slot: h.slot, superseded: later, negated: h.negated };
    });
    return tags;
  }, [latest]);

  const shown = final?.product ?? commit?.product ?? null;
  const earlyPct = final && final.words ? Math.round(final.earliness * 100) : null;

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 md:py-10">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-stone-900 text-white"><Zap size={20} /></div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">Echo Lab</h1>
            <p className="text-sm text-stone-500">Under the hood: the engine, word by word.</p>
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <label className="mr-3 flex items-center gap-2 text-stone-500" title="Tunable limit on searches per request (stretch goal)">
            search cap
            <select value={maxSearches} onChange={(e) => { const v = +e.target.value; setMaxSearches(v); maxSearchesRef.current = v; reset(); }}
              className="rounded-md border border-stone-200 px-1.5 py-1">
              {[1, 2, 3, 4, 6, 8].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          <span className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-500" : "bg-red-400"}`} />
          <span className="text-stone-500">{connected ? "engine connected" : "connecting to engine…"}</span>
        </div>
      </header>

      {/* mode switch */}
      <div className="mt-6 inline-flex rounded-xl bg-stone-200/70 p-1 text-sm">
        {([["replay", "Replay dev requests", Play], ["voice", "Speak", Mic], ["type", "Type", Keyboard]] as const).map(([m, label, Icon]) => (
          <button key={m} onClick={() => { setMode(m); reset(); setTyped(""); }}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 transition ${mode === m ? "bg-white shadow-sm" : "text-stone-600 hover:text-stone-900"}`}>
            <Icon size={14} /> {label}
          </button>
        ))}
      </div>

      {/* input panel */}
      <section className="mt-4 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
        {mode === "voice" && (
          <div className="flex flex-wrap items-center gap-3">
            <button onClick={listening ? () => { finish(); stopVoice(); } : startVoice}
              className={`flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-medium text-white transition ${listening ? "bg-red-500 hover:bg-red-600" : "bg-stone-900 hover:bg-stone-700"}`}>
              {listening ? <MicOff size={16} /> : <Mic size={16} />} {listening ? "Stop" : "Start talking"}
            </button>
            <select value={lang} onChange={(e) => setLang(e.target.value)} className="rounded-lg border border-stone-200 px-2 py-2 text-sm">
              <option value="en-IN">English (India)</option>
              <option value="hi-IN">Hindi / Hinglish</option>
              <option value="en-US">English (US)</option>
            </select>
            <span className="text-sm text-stone-500">{voiceNote || "Try: “black Pacevo running shoes size nine, no wait, size ten, under four thousand”"}</span>
          </div>
        )}
        {mode === "type" && (
          <div className="flex gap-2">
            <input value={typed} onChange={(e) => onType(e.target.value)} onKeyDown={(e) => e.key === "Enter" && onTypeSubmit()}
              placeholder="Type a request; each word is sent when you press space. Enter to finish."
              className="flex-1 rounded-xl border border-stone-200 px-4 py-2.5 text-sm outline-none focus:border-stone-400" />
            <button onClick={onTypeSubmit} className="rounded-xl bg-stone-900 px-4 text-sm text-white">Done</button>
          </div>
        )}
        {mode === "replay" && (
          <div>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              {["correction", "late_constraint", "code_mixed", "plain", "all"].map((t) => (
                <button key={t} onClick={() => setTag(t)}
                  className={`rounded-full px-3 py-1 ring-1 ${tag === t ? "bg-stone-900 text-white ring-stone-900" : "ring-stone-200 hover:ring-stone-400"}`}>
                  {t.replace("_", " ")}
                </button>
              ))}
              <button onClick={() => loadDemos(tag)} className="ml-1 text-stone-500 hover:text-stone-900" title="Shuffle"><RotateCcw size={14} /></button>
              <label className="ml-auto flex items-center gap-2 text-stone-500">
                {speed} ms/word
                <input type="range" min={120} max={900} step={20} value={speed} onChange={(e) => setSpeed(+e.target.value)} />
              </label>
            </div>
            <div className="mt-3 grid gap-1.5 md:grid-cols-2">
              {demos.map((d) => (
                <button key={d.id} onClick={() => play(d)}
                  className={`group flex items-start gap-2 rounded-lg px-3 py-2 text-left text-sm ring-1 transition ${playing === d.id ? "bg-stone-900 text-white ring-stone-900" : "ring-stone-200 hover:bg-stone-50"}`}>
                  <Play size={13} className="mt-0.5 shrink-0 opacity-60" />
                  <span className="line-clamp-2">{d.text}</span>
                </button>
              ))}
              {!demos.length && <p className="text-sm text-stone-500">Start the backend to load requests from dev.jsonl.</p>}
            </div>
          </div>
        )}
      </section>

      {/* live transcript */}
      <section className="mt-4 rounded-2xl border border-stone-200 bg-white p-5 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-medium uppercase tracking-wider text-stone-500">What the agent has heard</h2>
          {latest && <span className="font-mono text-xs text-stone-400">{latest.latency_ms.toFixed(2)} ms/word · {latest.searches} search{latest.searches === 1 ? "" : "es"}</span>}
        </div>
        <div className="mt-3 flex min-h-[3rem] flex-wrap gap-x-1.5 gap-y-2 text-lg leading-relaxed">
          {words.length === 0 && <span className="text-stone-400">Words appear here one at a time…</span>}
          {words.map((w, i) => {
            const t = wordTags[i];
            const isRepair = latest?.repairs.includes(i);
            const isCommit = commit?.index === i;
            return (
              <motion.span key={i + w} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
                className={`relative rounded-md px-1 ${t ? `${slotCls(t.slot)} ring-1` : ""} ${t?.superseded || t?.negated ? "line-through opacity-50" : ""} ${isRepair ? "bg-orange-100 text-orange-700 underline decoration-wavy" : ""}`}>
                {w}
                {isCommit && <span className="absolute -top-3 left-1/2 -translate-x-1/2 whitespace-nowrap rounded bg-stone-900 px-1 text-[10px] text-white">shown here</span>}
              </motion.span>
            );
          })}
        </div>

        {/* filters */}
        <div className="mt-5 grid grid-cols-2 gap-2 md:grid-cols-5">
          {SLOTS.map((s) => {
            const v = latest?.filters?.[s.key];
            const pending = latest?.pending.includes(s.key);
            const opts = s.key === "category" && !v ? latest?.category_options : null;
            return (
              <div key={s.key} className={`rounded-xl px-3 py-2 ring-1 ${v ? s.cls : "ring-stone-200"}`}>
                <div className="text-[11px] uppercase tracking-wide opacity-70">{s.label}</div>
                <div className="truncate font-medium">
                  {v != null ? (s.key === "max_price" ? `≤ ${inr(+v)}` : String(v)) : opts ? opts.join(" / ") : <span className="text-stone-300">·</span>}
                  {pending && <span className="ml-1 animate-pulse text-xs opacity-70">…</span>}
                </div>
              </div>
            );
          })}
        </div>

        {/* funnel + confidence */}
        <div className="mt-4 flex flex-wrap items-center gap-4 text-sm text-stone-600">
          <span className="font-mono">1,074 products</span>
          <span>→</span>
          <span className="font-mono">~{latest ? Math.max(1, Math.round(latest.estimated_count)) : "?"} estimated</span>
          <span>→</span>
          <span className={`font-mono ${latest?.candidate_count === 1 ? "font-semibold text-emerald-700" : ""}`}>
            {latest?.candidate_count != null ? `${latest.candidate_count} candidate${latest.candidate_count === 1 ? "" : "s"}` : "not searched yet"}
          </span>
          <div className="ml-auto flex items-center gap-2">
            <span className="text-xs uppercase tracking-wide text-stone-400">commit confidence</span>
            <div className="h-2 w-32 overflow-hidden rounded-full bg-stone-200">
              <motion.div className="h-full bg-emerald-500" initial={{ width: 0 }} animate={{ width: `${Math.round((latest?.confidence ?? 0) * 100)}%` }} />
            </div>
            <span className="w-10 font-mono text-xs">{Math.round((latest?.confidence ?? 0) * 100)}%</span>
          </div>
        </div>
        {latest?.unresolved_repair && <p className="mt-2 text-sm text-orange-600">Heard a correction: holding until the new value arrives.</p>}
      </section>

      {/* result */}
      <AnimatePresence>
        {shown && (
          <motion.section initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
            className="mt-4 grid gap-4 rounded-2xl border-2 border-emerald-500 bg-white p-5 shadow-sm md:grid-cols-[1fr_auto]">
            <div>
              <div className="flex items-center gap-2 text-sm text-emerald-700">
                <Sparkles size={16} />
                {final ? (earlyPct ? `Found ${final.early_words} word${final.early_words === 1 ? "" : "s"} before you finished (${earlyPct}% early), verified against your full request` : "Verified against your full request")
                  : `Found at word ${commit!.index + 1}: still listening and checking`}
              </div>
              <h3 className="mt-1 text-2xl font-semibold">{shown.title}</h3>
              <p className="text-stone-500">{shown.description}</p>
              <div className="mt-2 flex flex-wrap gap-2 text-sm">
                <span className="rounded-full bg-stone-100 px-2 py-0.5">{shown.brand}</span>
                <span className="rounded-full bg-stone-100 px-2 py-0.5">{shown.category}</span>
                <span className="rounded-full bg-stone-100 px-2 py-0.5">{shown.colour}</span>
                {shown.size && <span className="rounded-full bg-stone-100 px-2 py-0.5">size {shown.size}</span>}
                <span className="font-mono text-stone-400">{shown.product_id}</span>
              </div>
            </div>
            <div className="flex flex-col items-end justify-between gap-3">
              <div className="text-3xl font-semibold">{inr(shown.price)}</div>
              {order ? (
                <div className="flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2 text-sm text-emerald-800"><Check size={16} /> {order.order_id} · {inr(order.total)} (mock payment)</div>
              ) : (
                <button disabled={!final} onClick={() => askBuy(shown)}
                  className="flex items-center gap-2 rounded-xl bg-stone-900 px-5 py-2.5 text-white transition hover:bg-stone-700 disabled:opacity-40">
                  <ShoppingBag size={16} /> {final ? "Buy now" : "Listening…"}
                </button>
              )}
              {final && !order && mode === "voice" && <span className="text-xs text-stone-500">or say &ldquo;buy it&rdquo;</span>}
            </div>
          </motion.section>
        )}
      </AnimatePresence>

      {/* candidates */}
      {latest && latest.candidates.length > 1 && !final && (
        <section className="mt-4">
          <h2 className="text-xs font-medium uppercase tracking-wider text-stone-500">Still in the running ({latest.candidate_count})</h2>
          <div className="mt-2 grid grid-cols-2 gap-2 md:grid-cols-4">
            {latest.candidates.map((p) => (
              <motion.div layout key={p.product_id} className="rounded-xl border border-stone-200 bg-white p-3 text-sm">
                <div className="font-medium leading-snug">{p.title}</div>
                <div className="mt-1 flex justify-between text-stone-500"><span>size {p.size || "—"}</span><span>{inr(p.price)}</span></div>
              </motion.div>
            ))}
          </div>
        </section>
      )}

      {/* confirm dialog: the purchase is always the shopper's explicit decision */}
      <AnimatePresence>
        {confirming && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4">
            <motion.div initial={{ scale: 0.95 }} animate={{ scale: 1 }} className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
              <div className="flex items-start justify-between">
                <h3 className="text-lg font-semibold">Confirm purchase</h3>
                <button onClick={() => setConfirming(null)}><X size={18} /></button>
              </div>
              <p className="mt-2 text-stone-600">{confirming.title}, size {confirming.size || "—"}</p>
              <p className="mt-1 text-2xl font-semibold">{inr(confirming.price)}</p>
              <p className="mt-2 text-xs text-stone-500">Demo checkout. No real payment is taken.{mode === "voice" && " Say “yes” to confirm."}</p>
              <div className="mt-5 flex gap-2">
                <button onClick={() => placeOrder(confirming)} className="flex-1 rounded-xl bg-stone-900 py-2.5 text-white">Place order</button>
                <button onClick={() => setConfirming(null)} className="rounded-xl px-4 ring-1 ring-stone-200">Cancel</button>
              </div>
              {listening && <p className="mt-3 flex items-center gap-2 text-xs text-stone-500"><Loader2 size={12} className="animate-spin" /> listening for yes / no</p>}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      <footer className="mt-10 text-center text-xs text-stone-400">
        A commit means the product is <em>shown</em>. Buying always needs your explicit confirmation.
      </footer>
    </div>
  );
}

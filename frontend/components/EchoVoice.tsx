"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Backpack, Brain, Check, CircleDot, Eye, Footprints, HardHat, Headphones, Hourglass, Mic, MicOff,
  PencilLine, Search, ShieldCheck, Shirt, ShoppingBag, Sparkles, Undo2, User, Volume2, Wallet, Watch, X,
} from "lucide-react";
import { Orb } from "@/components/Orb";
import { API, makeRecognizer, micLevel, sayPrice, speak, stopSpeaking } from "@/lib/voice";

const WS_URL = API.replace(/^http/, "ws") + "/ws/anticipate";
const SPEND_LIMIT = 5000; // agent spending guardrail (demo)

type Product = {
  product_id: string; title: string; brand: string; category: string; colour: string;
  size: string; price: number; description: string;
};
type Update = {
  index: number; word: string; filters: Record<string, string | number | null>;
  candidate_count: number | null; commit: Product | null; repairs: number[];
  highlights: { from: number; to: number; slot: string; negated: boolean }[]; searches: number;
  reasoning: Reason[]; gate_reason: string | null; confidence: number;
  profile_applied: { size: string; group: string } | null;
};
type Reason = { kind: string; text: string; word?: string; index?: number };
type Final = {
  product: Product | null; words: number; early_words: number; earliness: number; searches: number;
  reasoning?: Reason[]; profile_applied?: { size: string; group: string } | null;
};
type Profile = { on: boolean; apparel: string; footwear: string; waist: string };
const DEFAULT_PROFILE: Profile = { on: true, apparel: "M", footwear: "9", waist: "32" };
const REASON_STYLE: Record<string, { icon: any; cls: string }> = {
  slot: { icon: CircleDot, cls: "text-stone-700" },
  repair: { icon: Undo2, cls: "text-orange-600" },
  wait: { icon: Hourglass, cls: "text-stone-500" },
  hold: { icon: Hourglass, cls: "text-amber-600" },
  profile: { icon: User, cls: "text-violet-600" },
  search: { icon: Search, cls: "text-sky-600" },
  narrow: { icon: CircleDot, cls: "text-stone-500" },
  match: { icon: Eye, cls: "text-emerald-600" },
  commit: { icon: Sparkles, cls: "text-emerald-700 font-medium" },
  verify: { icon: ShieldCheck, cls: "text-emerald-700" },
};
type Phase = "idle" | "listening" | "thinking" | "speaking" | "awaiting" | "checkout" | "ordered";

const COLOURS: Record<string, string> = {
  black: "#1c1917", white: "#e7e5e4", navy: "#1e3a8a", blue: "#3b82f6", red: "#dc2626",
  green: "#16a34a", olive: "#6b7a2a", grey: "#9ca3af", beige: "#d6c7a1", brown: "#7c4a2d",
  maroon: "#7f1d1d", yellow: "#facc15", pink: "#f472b6", gold: "#d4a017", silver: "#c0c0c0", tan: "#c19a6b",
};
const ICONS: Record<string, any> = {
  "running shoes": Footprints, sneakers: Footprints, sandals: Footprints, watches: Watch,
  headphones: Headphones, backpacks: Backpack, wallets: Wallet, caps: HardHat,
};
const SLOT_UNDERLINE: Record<string, string> = {
  category: "decoration-violet-400", colour: "decoration-rose-400", size: "decoration-sky-400",
  brand: "decoration-emerald-400", max_price: "decoration-amber-400",
};
const SAMPLES = [
  "I want black Pacevo running shoes for my morning runs",
  "show me maroon size M, oops, XS Tanaro kurta max 1500 for a wedding",
  "mujhe kaala Urbanyx jacket saadhe teen hazaar tak, M size chahiye",
  "I need size 7 Strydo slides in navy, within Rs. 1500, no, change that to Urbanyx for the gym",
  "get me grey Packwise rucksack less than 1000 need it this week",
];
const BUY = /\b(buy|order|purchase|checkout|book|le lo|lelo|khareed|kharid|get it)\b/i;
const YES = /\b(yes|yeah|yep|confirm|haan|han|ha|ok|okay|sure|go ahead|place|do it|theek)\b/i;
const NO = /\b(no|nope|cancel|nahi|nahin|stop|nothing|that's all|bas)\b/i;
const NEGATED = /\b(don'?t|dont|do not|not|never|mat|nahi|nahin|cancel|skip|leave|forget|stop|nope|no)\b/i;
const inr = (n: number) => "₹" + n.toLocaleString("en-IN");

function ProductArt({ p, size = "lg" }: { p: Product; size?: "lg" | "sm" }) {
  const Icon = ICONS[p.category] || Shirt;
  const c = COLOURS[p.colour] || "#a8a29e";
  const light = ["white", "beige", "yellow", "silver", "gold", "tan", "grey", "pink"].includes(p.colour);
  return (
    <div className={`relative grid place-items-center overflow-hidden rounded-2xl ${size === "lg" ? "h-48 w-full md:h-full md:min-h-[220px]" : "h-16 w-16"}`}
      style={{ background: `radial-gradient(circle at 30% 25%, ${c}55, ${c}22 55%, #fafaf9)` }}>
      <Icon size={size === "lg" ? 96 : 30} strokeWidth={1.1} style={{ color: light ? "#44403c" : c }} />
    </div>
  );
}

export function EchoVoice() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [lang, setLang] = useState<"en-IN" | "hi-IN">("en-IN");
  const [words, setWords] = useState<string[]>([]);
  const [latest, setLatest] = useState<Update | null>(null);
  const [early, setEarly] = useState<{ product: Product; index: number } | null>(null);
  const [final, setFinal] = useState<Final | null>(null);
  const [caption, setCaption] = useState("");
  const [level, setLevel] = useState(0);
  const [orders, setOrders] = useState<any[]>([]);
  const [order, setOrder] = useState<any>(null);
  const [connected, setConnected] = useState(false);
  const [note, setNote] = useState("");
  const [trace, setTrace] = useState<Reason[]>([]);
  const [showWhy, setShowWhy] = useState(true);
  const [profile, setProfile] = useState<Profile>(DEFAULT_PROFILE);
  const [editProfile, setEditProfile] = useState(false);
  const profileRef = useRef<Profile>(DEFAULT_PROFILE);
  useEffect(() => {
    try { const p = JSON.parse(localStorage.getItem("echo-profile") || "null"); if (p) { setProfile(p); profileRef.current = p; } } catch {}
  }, []);
  const saveProfile = (p: Profile) => { setProfile(p); profileRef.current = p; localStorage.setItem("echo-profile", JSON.stringify(p)); };

  const ws = useRef<WebSocket | null>(null);
  const rec = useRef<any>(null);
  const stopMic = useRef<() => void>(() => {});
  const silence = useRef<ReturnType<typeof setTimeout> | null>(null);
  const finalResolve = useRef<((f: Final) => void) | null>(null);
  const reqWords = useRef<string[]>([]);
  const finalRef = useRef<Final | null>(null);
  const phaseRef = useRef<Phase>("idle");
  const langRef = useRef(lang);
  const setP = (p: Phase) => { phaseRef.current = p; setPhase(p); };
  useEffect(() => { langRef.current = lang; }, [lang]);

  // ---- engine connection ---------------------------------------------------------------------
  useEffect(() => {
    let alive = true;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      const s = new WebSocket(WS_URL);
      ws.current = s;
      s.onopen = () => setConnected(true);
      s.onclose = () => { setConnected(false); if (alive) retry = setTimeout(connect, 1500); };
      s.onmessage = (ev) => {
        const m = JSON.parse(ev.data);
        if (m.type === "update") {
          setLatest(m);
          if (m.reasoning?.length) setTrace((t) => [...t, ...m.reasoning.map((r: Reason) => ({ ...r, word: m.word, index: m.index }))]);
          if (m.commit) {
            setEarly({ product: m.commit, index: m.index });
            chime();
          }
        } else if (m.type === "final") {
          if (m.reasoning?.length) setTrace((t) => [...t, ...m.reasoning]);
          finalRef.current = m;
          setFinal(m);
          finalResolve.current?.(m);
          finalResolve.current = null;
        }
      };
    };
    connect();
    return () => { alive = false; clearTimeout(retry); ws.current?.close(); };
  }, []);
  const send = (o: object) => ws.current?.readyState === WebSocket.OPEN && ws.current.send(JSON.stringify(o));

  const newRequest = (prefix: string[] = []) => {
    const pr = profileRef.current;
    send({ type: "start", profile: pr.on ? { apparel: pr.apparel, footwear: pr.footwear, waist: pr.waist } : null });
    setTrace([]);
    reqWords.current = prefix;
    setWords(prefix); setLatest(null); setEarly(null); setFinal(null); finalRef.current = null;
    if (prefix.length) send({ type: "words", words: prefix });
  };
  const push = (w: string[]) => {
    const same = w.length === reqWords.current.length && w.every((x, i) => x === reqWords.current[i]);
    if (same) return;
    reqWords.current = w; setWords(w);
    send({ type: "words", words: w });
  };
  const finishRequest = () => new Promise<Final>((resolve) => {
    finalResolve.current = resolve;
    send({ type: "finish" });
  });

  // ---- speech in -------------------------------------------------------------------------------
  const stopListening = () => {
    if (silence.current) clearTimeout(silence.current);
    try { rec.current?.stop(); } catch {}
    rec.current = null;
    stopMic.current(); stopMic.current = () => {};
    setLevel(0);
  };

  /** Listen for a request. Every interim word goes straight to the engine. */
  const listenRequest = useCallback(async (prefix: string[] = []) => {
    stopSpeaking(); stopListening();
    const r = makeRecognizer(langRef.current, true);
    if (!r) { setNote("Voice needs Chrome or Edge. Try a sample below instead."); return; }
    newRequest(prefix);
    setOrder(null); setCaption(""); setNote("");
    setP("listening");
    stopMic.current = await micLevel(setLevel);
    // Live STT gives no punctuation, so mark spoken pauses ourselves: a gap of more than 450 ms
    // before the next word puts a comma on the previous word (the engine's pause signal).
    const pauses = new Set<number>();
    let lastCount = 0;
    let lastAt = performance.now();
    r.onresult = (e: any) => {
      let text = "";
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript + " ";
      const heard = text.trim().split(/\s+/).filter(Boolean);
      const now = performance.now();
      if (heard.length > lastCount) {
        if (lastCount > 0 && now - lastAt > 450) pauses.add(lastCount - 1);
        lastCount = heard.length;
        lastAt = now;
      }
      const marked = heard.map((w, i) => (pauses.has(i) && !/[,.?!;:]$/.test(w) ? w + "," : w));
      push([...prefix, ...marked]);
      if (silence.current) clearTimeout(silence.current);
      silence.current = setTimeout(() => { stopListening(); respond(); }, 1400);
    };
    r.onerror = (e: any) => { if (e.error !== "no-speech" && e.error !== "aborted") setNote(`Mic: ${e.error}`); };
    rec.current = r;
    r.start();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  /** Listen for a short command: "buy it", "yes", "no", or a refinement ("in black instead"). */
  const listenCommand = () => {
    stopListening();
    const r = makeRecognizer(langRef.current, false);
    if (!r) { setP(phaseRef.current === "checkout" ? "checkout" : "awaiting"); return; }
    let heard = "";
    r.onresult = (e: any) => {
      heard = Array.from(e.results).map((x: any) => x[0].transcript).join(" ");
      setCaption(heard);
    };
    r.onend = () => { rec.current = null; setLevel(0); if (heard.trim()) handleCommand(heard.trim()); };
    rec.current = r;
    micLevel(setLevel).then((s) => (stopMic.current = s));
    r.start();
  };

  // ---- conversation ----------------------------------------------------------------------------
  const say = async (text: string, next?: () => void) => {
    setCaption(text);
    setP(phaseRef.current === "checkout" ? "checkout" : "speaking");
    await speak(text, langRef.current === "hi-IN" ? "hi" : "en");
    if (next) next();
  };

  const respond = async () => {
    setP("thinking");
    const f = await finishRequest();
    const p = f.product;
    if (!p) {
      setP("awaiting");
      return say("I couldn't pin that down. Could you say it another way?", () => listenRequest());
    }
    const head = f.early_words > 0 ? `I had it ready ${f.early_words} word${f.early_words > 1 ? "s" : ""} before you finished. ` : "";
    setP("awaiting");
    await say(`${head}${p.title}, size ${p.size || "free"}, for ${sayPrice(p.price)}. Should I order it?`);
    phaseRef.current = "awaiting"; setPhase("awaiting");
    listenCommand();
  };

  const handleCommand = async (text: string) => {
    const p = finalRef.current?.product;
    const negated = NEGATED.test(text);
    if (phaseRef.current === "checkout" && p) {
      if (NO.test(text) || negated) { setP("awaiting"); return say("Okay, I've cancelled it."); }
      if (YES.test(text) || BUY.test(text)) return placeOrder(p);
      return say("Say yes to place the order, or no to cancel.", listenCommand);
    }
    if (p && negated && (BUY.test(text) || YES.test(text))) {
      setP("idle");
      return say("Okay, I won't order it. Tap the mic whenever you need me.");
    }
    if (NO.test(text) && text.split(/\s+/).length <= 3) { setP("idle"); return say("Alright. Tap the mic whenever you need me."); }
    if (p && !negated && (BUY.test(text) || YES.test(text))) return openCheckout(p);
    // anything else refines the last request: "actually in black", "size ten instead"
    const refined = [...reqWords.current, ...text.split(/\s+/).filter(Boolean)];
    newRequest(refined);
    setP("thinking");
    respond();
  };

  const openCheckout = async (p: Product) => {
    setP("checkout");
    const within = p.price <= SPEND_LIMIT;
    await say(within
      ? `Paying ${sayPrice(p.price)} with your saved UPI, delivering to home. Shall I place the order?`
      : `That's above your ${sayPrice(SPEND_LIMIT)} agent limit, so you'll need to confirm on screen.`);
    if (within) listenCommand();
  };

  const placeOrder = async (p: Product) => {
    const r = await fetch(`${API}/api/orders`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_id: p.product_id, quantity: 1, confirmed: true }),
    });
    const o = await r.json();
    setOrder(o); setOrders((x) => [...x, o]); setP("ordered");
    say(`Done. Order ${o.order_id.replace("ORD-", "").split("").join(" ")} is placed. Anything else?`, listenCommand);
  };

  /** Demo without a mic: stream a sample request word by word, exactly as speech would. */
  const playSample = (text: string) => {
    stopSpeaking(); stopListening();
    newRequest([]); setOrder(null); setCaption(""); setP("listening");
    const ws_ = text.split(/\s+/);
    let i = 0;
    const tick = () => {
      i += 1;
      push(ws_.slice(0, i));
      if (i < ws_.length) setTimeout(tick, 330);
      else setTimeout(respond, 500);
    };
    setTimeout(tick, 300);
  };

  const product = final?.product ?? early?.product ?? null;
  const tagFor = (i: number) => {
    if (!latest) return null;
    const hs = latest.highlights;
    const k = hs.findIndex((h) => i >= h.from && i <= h.to);
    if (k < 0) return null;
    const superseded = hs.slice(k + 1).some((o) => o.slot === hs[k].slot && !o.negated) || hs[k].negated;
    return { slot: hs[k].slot, superseded };
  };
  const talking = phase === "listening";
  const status = (() => {
    if (phase === "listening") {
      if (early) return "Found it. Keep talking, I'm double-checking.";
      if (latest?.candidate_count === 1) return "Got a match. Making sure you're done…";
      if (latest?.candidate_count != null) return latest.candidate_count === 0 ? "Hmm, nothing matches that yet…" : `Narrowing down… ${latest.candidate_count} options`;
      return words.length ? "Listening…" : "Go ahead, I'm listening";
    }
    if (phase === "thinking") return "Checking against everything you said…";
    return caption;
  })();

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <nav className="flex items-center justify-between px-6 py-5 md:px-14">
        <div className="flex items-center gap-2 text-lg font-medium tracking-tight">echo</div>
        <div className="flex items-center gap-5 text-sm text-stone-500">
          <div className="flex rounded-full bg-stone-100 p-0.5 text-xs">
            {(["en-IN", "hi-IN"] as const).map((l) => (
              <button key={l} onClick={() => setLang(l)} className={`rounded-full px-2.5 py-1 ${lang === l ? "bg-white text-stone-900 shadow-sm" : ""}`}>
                {l === "en-IN" ? "EN" : "हिं"}
              </button>
            ))}
          </div>
          <div className="relative">
            <button onClick={() => setEditProfile((v) => !v)}
              className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-xs ring-1 ${profile.on ? "bg-violet-50 text-violet-700 ring-violet-200" : "ring-stone-200"}`}>
              <User size={12} /> {profile.on ? `My sizes: ${profile.apparel} · UK ${profile.footwear} · W${profile.waist}` : "Sizes off"}
            </button>
            {editProfile && (
              <div className="absolute right-0 top-9 z-40 w-64 rounded-2xl border border-stone-200 bg-white p-4 text-xs text-stone-600 shadow-xl">
                <p className="mb-3 font-medium text-stone-900">Your saved sizes</p>
                {([["apparel", "Tops & apparel", ["XS", "S", "M", "L", "XL", "XXL"]], ["footwear", "Shoes (UK)", ["6", "7", "8", "9", "10", "11"]], ["waist", "Jeans waist", ["28", "30", "32", "34", "36"]]] as const).map(([k, label, opts]) => (
                  <label key={k} className="mb-2 flex items-center justify-between">
                    {label}
                    <select value={(profile as any)[k]} onChange={(e) => saveProfile({ ...profile, [k]: e.target.value })} className="rounded-md border border-stone-200 px-1.5 py-1">
                      {opts.map((o) => <option key={o}>{o}</option>)}
                    </select>
                  </label>
                ))}
                <label className="mt-3 flex items-center justify-between border-t border-stone-100 pt-3">
                  Apply when I don&apos;t say a size
                  <input type="checkbox" checked={profile.on} onChange={(e) => saveProfile({ ...profile, on: e.target.checked })} />
                </label>
              </div>
            )}
          </div>
          <button onClick={() => setShowWhy((v) => !v)} className={`flex items-center gap-1 ${showWhy ? "text-stone-900" : ""}`} title="Show Echo's live reasoning">
            <Brain size={15} /> Reasoning
          </button>
          <Link href="/lab" className="hover:text-stone-900">How it works</Link>
          <div className="relative">
            <ShoppingBag size={20} />
            {orders.length > 0 && <span className="absolute -right-1.5 -top-1 grid h-4 w-4 place-items-center rounded-full bg-black text-[9px] text-white">{orders.length}</span>}
          </div>
          <span className={`h-2 w-2 rounded-full ${connected ? "bg-emerald-500" : "bg-red-400"}`} title={connected ? "engine connected" : "engine offline"} />
        </div>
      </nav>

      <main className={`mx-auto flex w-full ${showWhy ? "max-w-6xl" : "max-w-4xl"} flex-1 flex-col items-center px-6 pb-16`}>
        {/* idle hero */}
        {phase === "idle" && !product && (
          <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="mt-10 flex flex-col items-center text-center">
            <h1 className="text-4xl font-light tracking-tight md:text-5xl">Just say it.</h1>
            <p className="mt-3 max-w-md text-stone-500">Echo finds the right product <em>before you finish talking</em>, and only shows it when it&apos;s sure.</p>
            <div className="py-12"><Orb size="large" isAnimated /></div>
            <button onClick={() => listenRequest()} className="flex items-center gap-2 rounded-full bg-black px-8 py-3.5 text-white transition hover:bg-stone-800">
              <Mic size={18} /> Start talking
            </button>
            {note && <p className="mt-3 text-sm text-orange-600">{note}</p>}
            <div className="mt-10 w-full max-w-2xl">
              <p className="mb-3 text-xs uppercase tracking-widest text-stone-400">or watch it on a sample request</p>
              <div className="grid gap-2 md:grid-cols-2">
                {SAMPLES.map((s) => (
                  <button key={s} onClick={() => playSample(s)} className="rounded-xl border border-stone-200 px-4 py-3 text-left text-sm text-stone-600 transition hover:border-stone-400 hover:text-stone-900">
                    “{s}”
                  </button>
                ))}
              </div>
            </div>
          </motion.div>
        )}

        {/* conversation */}
        {(phase !== "idle" || product) && (
          <div className={`mt-6 grid w-full gap-8 ${showWhy ? "lg:grid-cols-[1fr_340px]" : ""}`}>
          <div className="flex w-full flex-col items-center">
            <button onClick={() => (talking ? (stopListening(), respond()) : listenRequest())} className="relative" title={talking ? "Done" : "Talk"}>
              <Orb size="large" isAnimated isSpeaking={talking || phase === "speaking"} volumeLevel={talking ? level : 0} />
              <span className={`absolute -bottom-2 left-1/2 grid h-9 w-9 -translate-x-1/2 place-items-center rounded-full text-white shadow ${talking ? "bg-red-500" : "bg-black"}`}>
                {talking ? <MicOff size={16} /> : <Mic size={16} />}
              </span>
            </button>

            {/* live transcript */}
            <div className="mt-10 min-h-[3.5rem] max-w-3xl text-center text-2xl font-light leading-relaxed md:text-3xl">
              {words.length === 0 && phase === "listening" && <span className="text-stone-300">Say what you&apos;re looking for…</span>}
              {words.map((w, i) => {
                const t = tagFor(i);
                const repair = latest?.repairs.includes(i);
                return (
                  <motion.span key={i + w} initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                    className={`mr-2 inline-block ${t ? `text-stone-900 underline decoration-2 underline-offset-8 ${SLOT_UNDERLINE[t.slot]}` : "text-stone-400"} ${t?.superseded ? "line-through decoration-stone-400 opacity-40" : ""} ${repair ? "text-orange-500" : ""}`}>
                    {w}
                  </motion.span>
                );
              })}
            </div>
            <div className="mt-4 flex h-6 items-center gap-2 text-sm text-stone-500">
              {phase === "speaking" || (phase === "awaiting" && caption) || phase === "checkout" || phase === "ordered" ? <Volume2 size={14} /> : null}
              <span>{status}</span>
            </div>

            {/* the product, possibly while the shopper is still talking */}
            <AnimatePresence>
              {product && (
                <motion.div key={product.product_id} initial={{ opacity: 0, y: 24, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }}
                  className="mt-8 grid w-full gap-5 rounded-3xl border border-stone-100 bg-white p-4 shadow-[0_8px_40px_rgba(0,0,0,0.06)] md:grid-cols-[260px_1fr]">
                  <ProductArt p={product} />
                  <div className="flex flex-col p-2">
                    <div className="flex items-center gap-1.5 text-xs font-medium text-emerald-700">
                      <Sparkles size={14} />
                      {final
                        ? final.early_words > 0 ? `Ready ${final.early_words} word${final.early_words > 1 ? "s" : ""} before you finished · verified` : "Verified against your full request"
                        : "Found while you were still talking"}
                    </div>
                    <p className="mt-2 text-xs uppercase tracking-widest text-stone-400">{product.brand}</p>
                    <h2 className="text-2xl font-medium leading-tight">{product.title}</h2>
                    <p className="mt-1 text-sm text-stone-500">{product.description}</p>
                    <div className="mt-3 flex flex-wrap gap-1.5 text-xs">
                      {[product.category, product.colour].map((x) => (
                        <span key={x} className="rounded-full bg-stone-100 px-2.5 py-1 text-stone-600">{x}</span>
                      ))}
                      {product.size && ((final?.profile_applied ?? latest?.profile_applied)
                        ? <span className="flex items-center gap-1 rounded-full bg-violet-50 px-2.5 py-1 text-violet-700"><User size={11} /> size {product.size} · from your profile</span>
                        : <span className="rounded-full bg-stone-100 px-2.5 py-1 text-stone-600">size {product.size}</span>)}
                    </div>
                    <div className="mt-auto flex items-end justify-between pt-5">
                      <span className="text-3xl font-semibold">{inr(product.price)}</span>
                      {order ? (
                        <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 px-4 py-2 text-sm text-emerald-700"><Check size={16} /> Ordered</span>
                      ) : (
                        <button disabled={!final} onClick={() => openCheckout(product)}
                          className="rounded-full bg-black px-6 py-2.5 text-sm text-white transition hover:bg-stone-800 disabled:opacity-30">
                          {final ? "Buy now" : "Listening…"}
                        </button>
                      )}
                    </div>
                    {final && !order && <p className="mt-2 text-right text-xs text-stone-400">or just say &ldquo;buy it&rdquo;, or refine: &ldquo;in black instead&rdquo;</p>}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {phase === "listening" && !product && latest?.candidate_count != null && latest.candidate_count > 0 && (
              <div className="mt-6 flex gap-1">
                {Array.from({ length: Math.min(latest.candidate_count, 24) }).map((_, i) => (
                  <motion.span key={i} layout className="h-2 w-2 rounded-full bg-stone-300" />
                ))}
              </div>
            )}

            {phase !== "listening" && (
              <button onClick={() => { stopSpeaking(); stopListening(); setP("idle"); setFinal(null); setEarly(null); setWords([]); setLatest(null); setTrace([]); }}
                className="mt-8 text-sm text-stone-400 hover:text-stone-700">Start over</button>
            )}
          </div>
          {showWhy && <ReasoningPanel trace={trace} latest={latest} final={final} early={early} words={words.length} />}
          </div>
        )}
      </main>

      {/* checkout sheet: the purchase is always the shopper's decision */}
      <AnimatePresence>
        {phase === "checkout" && product && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-50 grid place-items-center bg-black/50 p-4 backdrop-blur-sm">
            <motion.div initial={{ y: 30 }} animate={{ y: 0 }} className="w-full max-w-sm overflow-hidden rounded-3xl bg-white shadow-2xl">
              <div className="p-6">
                <div className="mb-5 flex items-center justify-between">
                  <h3 className="text-sm font-medium uppercase tracking-wider">Checkout</h3>
                  <button onClick={() => { stopListening(); setP("awaiting"); }} className="text-stone-400 hover:text-stone-700"><X size={18} /></button>
                </div>
                <div className="flex items-center gap-4 border-b border-stone-100 pb-5">
                  <ProductArt p={product} size="sm" />
                  <div className="min-w-0">
                    <p className="truncate font-medium">{product.title}</p>
                    <p className="text-sm text-stone-500">size {product.size || "—"} · qty 1</p>
                  </div>
                </div>
                <dl className="space-y-2.5 py-5 text-sm">
                  <div className="flex justify-between"><dt className="text-stone-500">Deliver to</dt><dd>Home · Powai, Mumbai</dd></div>
                  <div className="flex justify-between"><dt className="text-stone-500">Pay with</dt><dd>UPI · demo</dd></div>
                  <div className="flex justify-between"><dt className="text-stone-500">Total</dt><dd className="text-lg font-semibold">{inr(product.price)}</dd></div>
                </dl>
                <div className={`mb-5 flex items-center gap-2 rounded-xl px-3 py-2 text-xs ${product.price <= SPEND_LIMIT ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>
                  <ShieldCheck size={14} /> {product.price <= SPEND_LIMIT ? `Within your ${inr(SPEND_LIMIT)} agent spending limit` : `Above your ${inr(SPEND_LIMIT)} agent limit: tap to approve`}
                </div>
                <button onClick={() => placeOrder(product)} className="w-full rounded-full bg-black py-3 text-white hover:bg-stone-800">Place order</button>
                <p className="mt-3 text-center text-xs text-stone-400">or say &ldquo;yes&rdquo; · demo checkout, no real payment</p>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function chime() {
  if (typeof window !== "undefined" && new URLSearchParams(window.location.search).has("quiet")) return;
  try {
    const ctx = new AudioContext();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.0001, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.08, ctx.currentTime + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.35);
    o.connect(g); g.connect(ctx.destination);
    o.start(); o.stop(ctx.currentTime + 0.4);
  } catch {}
}

function ReasoningPanel({ trace, latest, final, early, words }: {
  trace: Reason[]; latest: Update | null; final: Final | null; early: { index: number } | null; words: number;
}) {
  const end = useRef<HTMLDivElement | null>(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [trace.length]);
  const decision = final ? "VERIFIED" : early ? "SHOWN" : latest?.candidate_count === 1 ? "HOLDING" : "LISTENING";
  const decisionCls = { VERIFIED: "bg-emerald-600", SHOWN: "bg-emerald-500", HOLDING: "bg-amber-500", LISTENING: "bg-stone-400" }[decision];
  const conf = Math.round((latest?.confidence ?? 0) * 100);
  return (
    <aside className="h-fit rounded-3xl border border-stone-200 bg-stone-50/60 p-5 lg:sticky lg:top-6">
      <div className="flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-widest text-stone-500"><Brain size={14} /> Echo&apos;s reasoning</h3>
        <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold tracking-wider text-white ${decisionCls}`}>{decision}</span>
      </div>
      <div className="mt-4 grid grid-cols-3 gap-2 text-center">
        <Stat label="matches" value={latest?.candidate_count != null ? String(latest.candidate_count) : "—"} />
        <Stat label="searches" value={String(final?.searches ?? latest?.searches ?? 0)} />
        <Stat label="confidence" value={`${conf}%`} />
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-stone-200">
        <motion.div className="h-full bg-emerald-500" initial={{ width: 0 }} animate={{ width: `${conf}%` }} />
      </div>
      {latest?.gate_reason && !final && (
        <p className="mt-3 rounded-xl bg-white px-3 py-2 text-xs text-stone-600 ring-1 ring-stone-200">
          <span className="font-medium text-stone-900">{early ? "Shown because " : "Why not yet: "}</span>{latest.gate_reason}
        </p>
      )}
      {final && final.words > 0 && (
        <p className="mt-3 rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
          Shown at word {final.words - final.early_words} of {final.words}: {Math.round(final.earliness * 100)}% before you finished, verified, 0 wrong guesses.
        </p>
      )}
      <ol className="mt-4 max-h-[46vh] space-y-2 overflow-y-auto pr-1 text-[13px] leading-snug">
        {trace.length === 0 && <li className="text-stone-400">Start talking. Every decision Echo makes will appear here, word by word.</li>}
        {trace.map((r, i) => {
          const st = REASON_STYLE[r.kind] || REASON_STYLE.slot;
          const Icon = st.icon;
          return (
            <motion.li key={i} initial={{ opacity: 0, x: 8 }} animate={{ opacity: 1, x: 0 }} className={`flex gap-2 ${st.cls}`}>
              <Icon size={14} className="mt-0.5 shrink-0" />
              <span>
                {r.index != null && <span className="mr-1 font-mono text-[10px] text-stone-400">w{r.index + 1}</span>}
                {r.text}
              </span>
            </motion.li>
          );
        })}
        <div ref={end} />
      </ol>
      <p className="mt-4 flex items-center gap-1.5 border-t border-stone-200 pt-3 text-[11px] text-stone-400">
        <PencilLine size={11} /> Rules-based and deterministic: about 0.1 ms per word, with no LLM in the loop.
      </p>
    </aside>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-white py-2 ring-1 ring-stone-200">
      <div className="font-mono text-lg">{value}</div>
      <div className="text-[10px] uppercase tracking-wider text-stone-400">{label}</div>
    </div>
  );
}

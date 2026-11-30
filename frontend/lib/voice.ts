"use client";

export const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

let current: HTMLAudioElement | null = null;

/** Speak `text`. Uses the backend's neural voice (OpenRouter Kokoro-82M) when configured,
 *  otherwise the browser's built-in voice. Resolves when speech ends. */
export async function speak(text: string, lang: "en" | "hi" = "en"): Promise<void> {
  stopSpeaking();
  try {
    const r = await fetch(`${API}/api/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, lang }),
    });
    if (r.status === 200) {
      const url = URL.createObjectURL(await r.blob());
      await new Promise<void>((resolve) => {
        const a = new Audio(url);
        current = a;
        a.onended = a.onerror = () => { URL.revokeObjectURL(url); resolve(); };
        a.play().catch(() => resolve());
      });
      return;
    }
  } catch { /* fall through to the browser voice */ }
  await browserSpeak(text, lang);
}

function browserSpeak(text: string, lang: "en" | "hi"): Promise<void> {
  return new Promise((resolve) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = lang === "hi" ? "hi-IN" : "en-IN";
    const voices = window.speechSynthesis.getVoices();
    const v = voices.find((x) => x.lang === u.lang) || voices.find((x) => x.lang.startsWith("en"));
    if (v) u.voice = v;
    u.rate = 1.04;
    u.onend = u.onerror = () => resolve();
    window.speechSynthesis.speak(u);
  });
}

export function stopSpeaking() {
  if (current) { current.pause(); current = null; }
  if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
}

export function makeRecognizer(lang: string, continuous = true): any {
  if (typeof window === "undefined") return null;
  const w = window as any;
  const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
  if (!Ctor) return null;
  const r = new Ctor();
  r.lang = lang;
  r.continuous = continuous;
  r.interimResults = true;
  return r;
}

/** Microphone loudness 0..1, for the orb. Returns a stop function. */
export async function micLevel(onLevel: (v: number) => void): Promise<() => void> {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const ctx = new AudioContext();
    const src = ctx.createMediaStreamSource(stream);
    const an = ctx.createAnalyser();
    an.fftSize = 512;
    src.connect(an);
    const buf = new Uint8Array(an.frequencyBinCount);
    let raf = 0;
    const tick = () => {
      an.getByteTimeDomainData(buf);
      let sum = 0;
      for (const x of buf) sum += ((x - 128) / 128) ** 2;
      onLevel(Math.min(1, Math.sqrt(sum / buf.length) * 4));
      raf = requestAnimationFrame(tick);
    };
    tick();
    return () => { cancelAnimationFrame(raf); stream.getTracks().forEach((t) => t.stop()); ctx.close(); };
  } catch {
    return () => {};
  }
}

/** Prices are spoken as "1,099 rupees", which TTS voices read naturally. */
export const sayPrice = (n: number) => `${n.toLocaleString("en-IN")} rupees`;

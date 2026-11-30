"""Text-to-speech through OpenRouter's OpenAI-compatible /audio/speech endpoint.

Default model: hexgrad/kokoro-82m, open weights (Apache-2.0), ~$1 per million characters.
It has English (af_heart) and Indian (hf_alpha, hf_beta, hm_omega, hm_psi) voices.
The API key stays on the server; with no key, /api/tts returns 204 and the browser voice is used.
"""
import json
import os
import urllib.error
import urllib.request

URL = "https://openrouter.ai/api/v1/audio/speech"
MODEL = os.getenv("ECHO_TTS_MODEL", "hexgrad/kokoro-82m")
VOICE_EN = os.getenv("ECHO_TTS_VOICE", "af_heart")
VOICE_HI = os.getenv("ECHO_TTS_VOICE_HI", "hf_alpha")


def available():
    return bool(os.getenv("OPENROUTER_API_KEY"))


_cache = {}


def synthesize(text, lang="en"):
    """Return (audio_bytes, mime) or (None, None). Cached per (text, lang); retried once."""
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        return None, None
    if (text, lang) in _cache:
        return _cache[(text, lang)]
    for _ in range(2):
        out = _synthesize(text, lang, key)
        if out[0] is not None:
            if len(_cache) > 200:
                _cache.clear()
            _cache[(text, lang)] = out
            return out
    return None, None


def _synthesize(text, lang, key):
    voice = VOICE_HI if lang.startswith("hi") else VOICE_EN
    for fmt, mime in (("mp3", "audio/mpeg"), ("wav", "audio/wav")):
        payload = {"model": MODEL, "input": text, "response_format": fmt}
        if voice and voice.lower() != "none":      # some models (e.g. Fish Audio) list no voices
            payload["voice"] = voice
        body = json.dumps(payload).encode()
        req = urllib.request.Request(URL, data=body, method="POST", headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json",
            "X-Title": "Echo"})
        try:
            with urllib.request.urlopen(req, timeout=int(os.getenv("ECHO_TTS_TIMEOUT", "25"))) as r:
                data = r.read()
                if data and not r.headers.get("Content-Type", "").startswith("application/json"):
                    return data, mime
        except urllib.error.HTTPError as e:
            body_err = e.read().decode(errors="replace")[:200]
            print(f"[tts] {MODEL} {fmt}: HTTP {e.code} {body_err}")
        except Exception as e:  # network trouble must never break the shopping flow
            print(f"[tts] {type(e).__name__}: {e}")
            return None, None
    return None, None

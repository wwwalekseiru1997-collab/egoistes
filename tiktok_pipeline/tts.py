"""Озвучка через Google AI Studio (Gemini TTS) с кэшем и бережным отношением к бесплатным лимитам."""
import os
import re
import time
import wave

import numpy as np

SR = 24000
MODELS = ["gemini-2.5-flash-preview-tts"]   # можно дописать запасные модели через запятую в TTS_MODELS
MIN_GAP = 22.0                               # секунд между запросами (бесплатный тариф ~3 запроса в минуту)
_last_call = [0.0]


def _prompt(style, text):
    return (
        "# AUDIO PROFILE\nЭнергичный ведущий образовательного TikTok о трейдинге.\n\n"
        "## DIRECTOR'S NOTES\n" + style + "\n"
        "Теги в квадратных скобках — это указания по эмоции и паузам, их не нужно произносить вслух.\n\n"
        "## TRANSCRIPT\n" + text
    )


def _write_wav(path, pcm):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)


def read_wav(path):
    with wave.open(path, "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def synth_chunk(text, voice, style, out_wav):
    """Один запрос = один абзац (45–60 секунд речи). Готовый абзац повторно не запрашивается."""
    if os.path.exists(out_wav):
        return out_wav
    import base64
    import json
    import urllib.error
    import urllib.request

    key = os.environ["GEMINI_API_KEY"]
    models = [m for m in os.environ.get("TTS_MODELS", "").split(",") if m] or MODELS
    body = json.dumps({
        "contents": [{"parts": [{"text": _prompt(style, text)}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
        },
    }).encode("utf-8")

    def call(model):
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{e.code} {e.read().decode('utf-8', 'ignore')[:600]}") from None
        return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])

    last_err = None
    for model in models:
        for attempt in range(6):
            wait = MIN_GAP - (time.time() - _last_call[0])
            if wait > 0:
                time.sleep(wait)
            _last_call[0] = time.time()
            try:
                pcm = call(model)
                if len(pcm) < SR:            # меньше полсекунды — считаем сбоем
                    raise RuntimeError("пустой звук")
                _write_wav(out_wav, pcm)
                print(f"   озвучено ({model}, {voice}): {len(pcm) / 2 / SR:.1f} c", flush=True)
                return out_wav
            except Exception as ex:  # noqa: BLE001
                last_err = ex
                msg = str(ex)
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    if "PerDay" in msg or "per day" in msg.lower():
                        print(f"   дневной лимит модели {model} исчерпан", flush=True)
                        break                # пробуем следующую модель
                    m = re.search(r"retry in ([\d.]+)s|retryDelay\W+(\d+)", msg)
                    delay = float(next((g for g in (m.groups() if m else []) if g), 40)) + 3
                    print(f"   лимит запросов, жду {delay:.0f} c", flush=True)
                    time.sleep(delay)
                else:
                    print(f"   сбой озвучки ({msg[:120]}), повтор", flush=True)
                    time.sleep(8 * (attempt + 1))
    raise RuntimeError(f"Озвучка не удалась: {last_err}")


def _trim(x, thr=0.012, pad=0.06):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx) == 0:
        return x
    a = max(0, idx[0] - int(pad * SR))
    b = min(len(x), idx[-1] + int(pad * SR))
    return x[a:b]


def join_chunks(paths, out_wav, gap=0.32):
    """Бесшовная склейка абзацев: обрезаем тишину по краям, ставим короткую паузу-вдох."""
    parts = []
    for p in paths:
        x = _trim(read_wav(p))
        fade = int(0.01 * SR)
        x[:fade] *= np.linspace(0, 1, fade)
        x[-fade:] *= np.linspace(1, 0, fade)
        parts += [x, np.zeros(int(gap * SR), dtype=np.float32)]
    full = np.concatenate([np.zeros(int(0.15 * SR), dtype=np.float32)] + parts)
    full = full / max(1e-6, np.max(np.abs(full))) * 0.92
    _write_wav(out_wav, (full * 32767).astype(np.int16).tobytes())
    return len(full) / SR

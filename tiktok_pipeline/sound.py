"""Фоновый бит и звуковые эффекты — всё синтезируется программно, без чужих записей."""
import subprocess
import wave

import numpy as np

SR = 48000


def scene_key(b):
    sc = b.get("scene", {})
    return ("chart", sc["chart"]) if "chart" in sc else ("card", str(sc.get("card", {}).get("big")))


def arrow_at(beats, i):
    """Доля сцены, на которой появляется стрелка (None — стрелки нет или она осталась с прошлой сцены)."""
    sc = beats[i].get("scene", {})
    if "arrow" not in sc:
        return None
    if i > 0:
        p = beats[i - 1].get("scene", {})
        if p.get("chart") == sc.get("chart") and p.get("arrow", {}).get("i") == sc["arrow"]["i"]:
            return None
    return sc["arrow"].get("at", 0.5)


def plan(beats, starts):
    ev = []
    for i, b in enumerate(beats):
        t = starts[i]
        end = starts[i + 1] if i + 1 < len(starts) else t + 4
        if i > 0 and scene_key(b) != scene_key(beats[i - 1]):
            ev.append((max(0, t - 0.08), "whoosh"))
        ev.append((t + 0.1, "pop"))
        a = arrow_at(beats, i)
        if a is not None:
            ev.append((t + a * (end - t), "ding"))
    return sorted(ev)


# ---------- синтез ----------
def _env(n, a=0.005, d=None):
    t = np.arange(n) / SR
    d = d or (n / SR / 4)
    return np.minimum(1, t / a) * np.exp(-t / d)


def sfx_pop():
    n = int(0.11 * SR)
    t = np.arange(n) / SR
    f = 620 * np.exp(-t * 14) + 240
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.002, 0.03) * 0.55


def sfx_ding():
    n = int(1.2 * SR)
    t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t / d)
            for f, a, d in ((1318.5, 1, .35), (1975.5, .5, .25), (2637, .35, .18), (3951, .12, .1)))
    return x * np.minimum(1, t / 0.003) * 0.45


def sfx_whoosh():
    n = int(0.42 * SR)
    rng = np.random.default_rng(3)
    noise = rng.standard_normal(n)
    t = np.arange(n) / n
    cut = 0.02 + 0.3 * np.sin(np.pi * t) ** 2          # плавающий фильтр
    y, lp, lp2 = np.zeros(n), 0.0, 0.0
    for i in range(n):
        lp += cut[i] * (noise[i] - lp)
        lp2 += 0.02 * (lp - lp2)
        y[i] = lp - lp2
    return y * np.sin(np.pi * t) ** 2 * 0.5


def _note(freq, dur, kind):
    n = int(dur * SR)
    t = np.arange(n) / SR
    if kind == "pad":
        x = sum(np.sin(2 * np.pi * freq * d * t) for d in (0.997, 1.0, 1.004)) / 3
        x += 0.25 * np.sin(2 * np.pi * freq * 2 * t)
        return x * np.minimum(1, t / 0.25) * np.minimum(1, (dur - t) / 0.3)
    x = np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * freq * 2 * t) + 0.15 * np.sin(2 * np.pi * freq * 3 * t)
    return x * _env(n, 0.004, 0.16)


def music(total):
    """Лёгкий позитивный бит: 104 удара в минуту, мажорная прогрессия, мягкая бочка и хэт."""
    bpm = 104
    beat = 60 / bpm
    bar = beat * 4
    loop = np.zeros(int(bar * 4 * SR) + SR)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    chords = [(53, 57, 60, 64), (55, 59, 62, 67), (57, 60, 64, 67), (52, 55, 60, 64)]   # F  G  Am  C/E
    rng = np.random.default_rng(1)

    def add(x, t, g=1.0):
        a = int(t * SR)
        loop[a:a + len(x)] += x[:len(loop) - a] * g

    for b, ch in enumerate(chords):
        t0 = b * bar
        for m in ch:
            add(_note(hz(m), bar * 1.02, "pad"), t0, 0.10)
        add(_note(hz(ch[0] - 12), bar * 0.9, "pad"), t0, 0.16)
        arp = [ch[0] + 12, ch[2] + 12, ch[1] + 12, ch[3] + 12, ch[2] + 12, ch[3] + 12, ch[1] + 12, ch[2] + 12]
        for k, m in enumerate(arp):
            add(_note(hz(m), 0.45, "pluck"), t0 + k * beat / 2, 0.11)
        for k in range(4):
            n = int(0.22 * SR)
            tt = np.arange(n) / SR
            kick = np.sin(2 * np.pi * np.cumsum(45 + 90 * np.exp(-tt * 28)) / SR) * np.exp(-tt / 0.07)
            if k in (0, 2):
                add(kick, t0 + k * beat, 0.55)
            hat = rng.standard_normal(int(0.04 * SR))
            hat = np.diff(hat, prepend=0) * np.exp(-np.arange(len(hat)) / (0.008 * SR))
            add(hat, t0 + k * beat + beat / 2, 0.10)
            if k in (1, 3):
                cl = rng.standard_normal(int(0.09 * SR))
                cl = np.diff(cl, prepend=0) * np.exp(-np.arange(len(cl)) / (0.02 * SR))
                add(cl, t0 + k * beat, 0.09)
    L = int(bar * 4 * SR)
    body = loop[:L].copy()
    body[:len(loop) - L] += loop[L:]                    # хвосты заворачиваем в начало — бесшовная петля
    n = int(total * SR)
    out = np.tile(body, n // L + 1)[:n]
    fade = int(1.2 * SR)
    out[:fade] *= np.linspace(0, 1, fade)
    out[-fade:] *= np.linspace(1, 0, fade)
    return out


def _rms(x):
    act = x[np.abs(x) > 0.02]
    return float(np.sqrt(np.mean(act ** 2))) if len(act) else 1e-6


def mix(voice_wav, beats, starts, total, out_wav, music_db=-22.0):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", voice_wav, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    v = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    n = int(total * SR)
    voice = np.zeros(n)
    voice[:min(n, len(v))] = v[:n]
    voice *= 0.14 / _rms(voice)                          # ровная громкость голоса
    m = music(total)
    m *= _rms(voice) * 10 ** (music_db / 20) / _rms(m)   # бит на 22 дБ тише голоса
    fx = np.zeros(n)
    bank = {"pop": sfx_pop(), "ding": sfx_ding(), "whoosh": sfx_whoosh()}
    gain = {"pop": 0.10, "ding": 0.16, "whoosh": 0.16}
    for t, k in plan(beats, starts):
        a = int(t * SR)
        x = bank[k]
        fx[a:a + len(x)] += x[:max(0, n - a)] * gain[k]
    y = voice + m + fx
    y = np.tanh(y * 1.6) / np.tanh(1.6) * 0.9 if np.max(np.abs(y)) > 0.9 else y
    st = (np.stack([y, y], axis=1) * 32767).astype(np.int16)
    with wave.open(out_wav, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(st.tobytes())

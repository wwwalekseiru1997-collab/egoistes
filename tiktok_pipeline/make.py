#!/usr/bin/env python3
"""Сборка роликов: озвучка -> таймкоды слов -> звук -> анимация -> готовый mp4.

Запуск:  GEMINI_API_KEY=... python3 tiktok_pipeline/make.py 1 2
Этапы можно ограничить:  --stage tts | align | all
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import align as AL  # noqa: E402
import tts as TTS  # noqa: E402

CACHE = os.path.join(HERE, "cache")
OUT = os.path.join(ROOT, "output_videos")
PKG = os.path.join(HERE, "packages")


def load(vid):
    return json.load(open(os.path.join(HERE, "scenarios", f"video_{vid:02d}.json"), encoding="utf-8"))


def chunks_of(sc):
    """Абзацы для озвучки: новый абзац начинается на сцене с пометкой br."""
    out = []
    for b in sc["beats"]:
        if b.get("br") or not out:
            out.append([])
        out[-1].append(b["say"])
    return [" ".join(c) for c in out]


def voice(sc):
    vid = sc["id"]
    paths, sig = [], []
    for i, text in enumerate(chunks_of(sc)):
        key = hashlib.md5((sc["voice"] + "|" + sc["style"] + "|" + text).encode()).hexdigest()[:10]
        sig.append(key)
        p = os.path.join(CACHE, f"v{vid:02d}_{key}.wav")   # изменился текст абзаца — переозвучится только он
        print(f" абзац {i + 1}: {len(AL.tokens_of(text))} слов", flush=True)
        TTS.synth_chunk(text, sc["voice"], sc["style"], p)
        paths.append(p)
    tag = hashlib.md5("".join(sig).encode()).hexdigest()[:8]
    wav = os.path.join(CACHE, f"v{vid:02d}_voice_{tag}.wav")
    dur = TTS.join_chunks(paths, wav)
    return wav, dur, tag


def envelope(wav, fps=60):
    """Громкость голоса по кадрам — по ней герой открывает рот."""
    import numpy as np
    x = TTS.read_wav(wav)
    hop = TTS.SR // fps
    n = len(x) // hop
    e = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    e = e / (np.percentile(e, 92) + 1e-6)
    return np.clip((e - 0.12) * 1.3, 0, 1).tolist()


def tc(t):
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def package(sc, starts, total):
    """Продакшн-пакет ролика в виде текстового файла с настоящими таймкодами."""
    os.makedirs(PKG, exist_ok=True)
    import sound as SND
    vid = sc["id"]
    L = [f"# Ролик №{vid}. {sc['strategy']}", "",
         f"**Заголовок:** {sc['headline']}  ", f"**Длительность:** {tc(total)}  ",
         f"**Готовое видео:** `output_videos/tiktok_{vid:02d}.mp4`", "",
         "## 1. Блок для Google AI Studio", "", f"**Голос:** `{sc['voice']}`", "",
         "**Style instructions:**", "", "```", sc["style"], "```", "",
         "**Текст озвучки (копировать целиком):**", ""]
    parts = chunks_of(sc)
    long = total > 210
    if long:
        half = (len(parts) + 1) // 2
        groups = [("Часть А", parts[:half]), ("Часть Б", parts[half:])]
    else:
        groups = [("", parts)]
    for name, ps in groups:
        if name:
            L += [f"**{name}**", ""]
        L += ["```", "\n\n".join(ps), "```", ""]
    L += ["## 2. Монтажный лист", "",
          "| Таймкод | Фраза из озвучки | Визуал на экране | Крупные титры | SFX и музыка |",
          "|---|---|---|---|---|"]
    sfx = SND.plan(sc["beats"], starts)
    for i, b in enumerate(sc["beats"]):
        end = starts[i + 1] if i + 1 < len(starts) else total
        names = {"whoosh": "вжух (смена сцены)", "pop": "мягкий «поп» (титр)", "ding": "звон (точка входа)",
                 "tick": "тиканье таймера"}
        s = ", ".join(dict.fromkeys(names[k] for t, k in sfx if starts[i] - 0.01 <= t < end)) or "—"
        if i == 0:
            s += "; старт фонового бита"
        L.append(f"| {tc(starts[i])}–{tc(end)} | {AL.clean(b['say'])} | {b['visual']} | "
                 f"{b['title'].replace('*', '')}" + (f" · облачко «{b['hero']['bubble']}»" if b.get('hero', {}).get('bubble') else "") + f" | {s} |")
    L += ["", "## 3. Описание для TikTok", "", sc["description"], "", " ".join(sc["hashtags"]), ""]
    path = os.path.join(PKG, f"rolik_{vid:02d}.md")
    open(path, "w", encoding="utf-8").write("\n".join(L))
    return path


def build(vid, stage, preview=None):
    sc = load(vid)
    os.makedirs(CACHE, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    print(f"=== Ролик {vid}: {sc['strategy']}", flush=True)
    wav, dur, tag = voice(sc)
    print(f" голос: {dur:.1f} c", flush=True)
    if stage == "tts":
        return
    heard = AL.transcribe(wav, os.path.join(CACHE, f"v{vid:02d}_words_{tag}.json"))
    total = dur + 0.6
    starts, words, ratio = AL.align(sc["beats"], heard, dur)
    print(f" совпадение текста и звука: {ratio * 100:.0f}%", flush=True)
    if stage == "align":
        print(" ".join(h["w"] for h in heard))
        return
    import render as R
    import sound as SND
    mix = os.path.join(CACHE, f"v{vid:02d}_mix.wav")
    SND.mix(wav, sc["beats"], starts, total, mix)
    out = os.path.join(OUT, f"tiktok_{vid:02d}.mp4")
    R.render(sc, starts, words, total, mix, out, env=envelope(wav), preview=preview)
    if preview:
        return
    print(" пакет:", package(sc, starts, total))
    print(" готово:", out, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+", type=int)
    ap.add_argument("--stage", default="all")
    ap.add_argument("--preview", default="", help="секунды через запятую: сохранить кадры вместо видео")
    a = ap.parse_args()
    for v in a.ids:
        build(v, a.stage, [float(x) for x in a.preview.split(",") if x] or None)

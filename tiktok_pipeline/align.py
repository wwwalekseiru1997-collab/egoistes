"""Пословные таймкоды: faster-whisper слушает готовый звук, а текст субтитров берётся из сценария."""
import difflib
import json
import os
import re

# Как произнесено -> как писать на экране
DISPLAY = {
    ("диджитал", "опционы"): "Digital Options",
    ("диджитал", "опцион"): "Digital Option",
    ("диджитал", "опционов"): "Digital Options",
    ("прайс", "экшен"): "Price Action",
    ("боллинджер", "бэндс"): "Bollinger Bands",
    ("евродоллар",): "EUR/USD",
    ("фунтдоллар",): "GBP/USD",
    ("долларйена",): "USD/JPY",
    ("доллариена",): "USD/JPY",
    ("эмодин",): "M1",
    ("эмпять",): "M5",
    ("эрэсай",): "RSI",
    ("ема",): "EMA",
}

TAG = re.compile(r"\[[a-zA-Z ]+\]")


def norm(w):
    return re.sub(r"[^0-9a-zа-я]", "", w.lower().replace("ё", "е"))


def clean(say):
    return re.sub(r"\s+", " ", TAG.sub(" ", say)).strip()


def tokens_of(say):
    """Слова сценария (без тегов); знаки без букв приклеиваются к предыдущему слову."""
    out = []
    for raw in clean(say).split(" "):
        if norm(raw):
            out.append(raw)
        elif out and raw not in ("—", "-", "–"):
            out[-1] += raw
    return out


def transcribe(wav, cache):
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8"))
    from faster_whisper import WhisperModel

    model = WhisperModel(os.environ.get("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
    import subprocess
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    segs, _ = model.transcribe(np.frombuffer(raw, dtype=np.float32), language="ru", word_timestamps=True, beam_size=5,
                               condition_on_previous_text=False)
    words = [{"w": w.word.strip(), "t0": float(w.start), "t1": float(w.end)} for s in segs for w in s.words]
    json.dump(words, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    return words


def align(beats, heard, total):
    """Возвращает (времена начала сцен, слова для субтитров, доля совпавших слов)."""
    script = []                                   # (слово, номер сцены)
    for bi, b in enumerate(beats):
        script += [(t, bi) for t in tokens_of(b["say"])]
    a = [norm(t) for t, _ in script]
    hw = [h for h in heard if norm(h["w"])]
    bn = [norm(h["w"]) for h in hw]
    times = [None] * len(a)
    sm = difflib.SequenceMatcher(None, a, bn, autojunk=False)
    matched = 0
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            times[blk.a + k] = (hw[blk.b + k]["t0"], hw[blk.b + k]["t1"])
            matched += 1
    # несовпавшие слова распределяем между соседними опорными по длине слова
    i = 0
    while i < len(a):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(a) and times[j] is None:
            j += 1
        t_from = times[i - 1][1] if i > 0 else 0.0
        t_to = times[j][0] if j < len(a) else total
        t_to = max(t_to, t_from + 0.05 * (j - i))
        weights = [max(2, len(a[k])) for k in range(i, j)]
        acc, s = t_from, sum(weights)
        for k in range(i, j):
            d = (t_to - t_from) * weights[k - i] / s
            times[k] = (acc, acc + d)
            acc += d
        i = j
    # времена сцен
    starts, seen = [], set()
    for k, (_, bi) in enumerate(script):
        if bi not in seen:
            seen.add(bi)
            starts.append(max(0.0, times[k][0] - 0.12))
    starts[0] = 0.0
    # слова для экрана
    words, k = [], 0
    while k < len(a):
        hit = None
        for key, disp in DISPLAY.items():
            if tuple(a[k:k + len(key)]) == key:
                hit = (len(key), disp)
                break
        if hit:
            n, disp = hit
            tail = re.search(r"[.,!?…:;]+$", script[k + n - 1][0])
            text = disp + (tail.group(0) if tail else "")
        else:
            n, text = 1, script[k][0]
        text = text.strip("«»\"")
        text = text.replace("«", "").replace("»", "")
        words.append({"text": text, "t0": times[k][0], "t1": times[k + n - 1][1], "beat": script[k][1]})
        k += n
    for x, y in zip(words, words[1:]):            # без наложений
        x["t1"] = min(max(x["t1"], x["t0"] + 0.08), y["t0"]) if y["t0"] > x["t0"] else x["t0"] + 0.05
    return starts, words, matched / max(1, len(a))


def phrases(words, max_words=4, max_chars=24):
    """Группы слов для одного экрана субтитров."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        chars = sum(len(x["text"]) for x in cur) + len(cur) - 1
        end = w["text"][-1] in ".!?…:"
        comma = w["text"][-1] in ",;" and len(cur) >= 2
        gap = nxt is not None and nxt["t0"] - w["t1"] > 0.45
        too_long = nxt is not None and (len(cur) >= max_words or chars + 1 + len(nxt["text"]) > max_chars)
        if nxt is None or end or comma or gap or too_long or nxt["beat"] != w["beat"]:
            out.append(cur)
            cur = []
    res = []
    for i, p in enumerate(out):
        t1 = p[-1]["t1"]
        if i + 1 < len(out):
            t1 = out[i + 1][0]["t0"] if out[i + 1][0]["t0"] - t1 < 0.7 else t1 + 0.25
        res.append({"words": p, "t0": p[0]["t0"] - 0.04, "t1": t1})
    return res

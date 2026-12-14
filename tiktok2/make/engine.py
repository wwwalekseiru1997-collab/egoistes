#!/usr/bin/env python3
"""Сборка вертикальных роликов для ТикТока: озвучка + график + текст + баннер.

Всё бесплатное: голос Piper, картинка Pillow, сборка ffmpeg.
"""
import math
import os
import re
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 25, 24000

BG = (11, 10, 8)
PANEL = (22, 20, 16)
LINE = (58, 50, 36)
GOLD = (216, 181, 106)
GOLD2 = (241, 223, 174)
TEXT = (239, 233, 220)
MUTED = (154, 145, 127)
GREEN = (38, 166, 118)
RED = (205, 62, 86)
TEAL = (86, 196, 200)

FD = "/usr/share/fonts/truetype/dejavu/"


def font(size, kind="b"):
    name = {"b": "DejaVuSans-Bold.ttf", "r": "DejaVuSans.ttf", "s": "DejaVuSerif-Bold.ttf"}[kind]
    return ImageFont.truetype(FD + name, size)


# ---------- текст ----------

PAIR = re.compile(r"\{([^|}]*)\|([^}]*)\}")


def disp(s):
    return PAIR.sub(r"\1", s)


SPEAK = {"RSI": "эр-эс-ай", "SMA": "простая средняя", "EMA": "экспоненциальная средняя", "MACD": "мак-ди",
         "OTC": "оу ти си", "CALL": "колл", "PUT": "пут", "М15": "эм пятнадцать", "М5": "эм пять", "М1": "эм один",
         "Н1": "час", "Exoption": "Эксопшен"}


def say(s):
    s = PAIR.sub(r"\2", s)
    for k, val in SPEAK.items():
        s = s.replace(k, val)
    return s


def sentences(s):
    return [x.strip() for x in re.split(r"(?<=[.!?…])\s+", s.strip()) if x.strip()]


def wrap(text, fnt, maxw):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if fnt.getlength(t) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


# ---------- звук ----------

EDGE_VOICE = os.environ.get("EDGE_VOICE", "ru-RU-DmitryNeural")
CACHE = os.environ.get("TTS_CACHE", "/tmp/claude-0/s/438720990248/scratchpad/tts_cache")


def tts_segment(text, voice=None):
    """Озвучивает кусок текста бесплатным голосом Microsoft Edge одним запросом.

    Возвращает (звук, [(начало, конец) каждой фразы в секундах]). Результат лежит в кэше.
    """
    import asyncio
    import hashlib
    import json
    import time
    import edge_tts
    voice = voice or EDGE_VOICE
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, hashlib.sha1(f"{voice}|{text}".encode()).hexdigest())
    if not (os.path.exists(path + ".json") and os.path.getsize(path + ".mp3") > 1000):
        os.environ.setdefault("SSL_CERT_FILE", "/root/.ccr/ca-bundle.crt")
        proxy = os.environ.get("HTTPS_PROXY")
        tmp = f"{path}.{os.getpid()}.tmp"

        async def fetch(rate):
            bounds = []
            with open(tmp, "wb") as f:
                async for ch in edge_tts.Communicate(text, voice, rate=rate, proxy=proxy).stream():
                    if ch["type"] == "audio":
                        f.write(ch["data"])
                    elif ch["type"] == "SentenceBoundary":
                        bounds.append((ch["offset"] / 1e7, (ch["offset"] + ch["duration"]) / 1e7))
            return bounds

        # сервис иногда обрывает запрос; повтор с чуть другой скоростью обычно проходит
        for attempt in range(60):
            try:
                bounds = asyncio.run(asyncio.wait_for(fetch(("+0%", "+1%", "-1%", "+2%")[attempt % 4]), 30))
                if os.path.getsize(tmp) > 1000:
                    os.replace(tmp, path + ".mp3")
                    with open(path + ".json", "w") as f:
                        json.dump(bounds, f)
                    break
            except Exception:
                pass
            time.sleep(1 + min(attempt, 10))
        else:
            raise RuntimeError("не удалось озвучить: " + text)
    with open(path + ".json") as f:
        bounds = json.load(f)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path + ".mp3", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy(), bounds


def music(dur):
    """Тихий фон из четырёх аккордов, чтобы голос не звучал в пустоте."""
    chords = [(110.0, 164.8, 220.0, 261.6), (87.3, 130.8, 220.0, 261.6),
              (130.8, 196.0, 261.6, 329.6), (98.0, 146.8, 246.9, 293.7)]
    step = 4.8
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.zeros(n, dtype=np.float32)
    for i in range(int(dur / step) + 2):
        st = i * step
        env = np.clip((t - st + 1.2) / 1.2, 0, 1) * np.clip((st + step + 1.2 - t) / 1.2, 0, 1)
        env = env ** 2
        for f in chords[i % 4]:
            out += (env * (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * f * 2.003 * t))).astype(np.float32)
    out *= (1 + 0.15 * np.sin(2 * np.pi * 0.11 * t)).astype(np.float32)
    return out / np.max(np.abs(out)) * 0.045


# ---------- раскадровка ----------

AD_SAY = ("Отработать это без риска можно на демо-счёте Эксопшен. Десять тысяч виртуальных долларов, "
          "регистрация по почте. Адрес на экране. И помни, что торговля — это всегда риск. Начинай с демо-счёта.")


INTRO_SAY = "Это обучающий разбор, а не финансовый совет. Любая торговля связана с риском."
OUTRO_SAY = ("Сохрани этот ролик, чтобы вернуться к нему перед торговлей. И подпишись: новые разборы выходят "
             "каждый день, утром и вечером.")


def build_timeline(v):
    """Озвучивает ролик и возвращает (звук, список кусков с точным временем)."""
    long = v.get("long")
    segs = [dict(kind="hook", text=v["hook"] + (" " + INTRO_SAY if long else ""))]
    for i, sc in enumerate(v["scenes"]):
        segs.append(dict(kind="scene", idx=i, sc=sc, text=sc["say"]))
    if long:
        segs.append(dict(kind="outro", text=OUTRO_SAY))
    segs.append(dict(kind="cta", text=v["cta"]))
    segs.append(dict(kind="ad", text=AD_SAY))
    audio, t = [np.zeros(int(0.3 * SR), dtype=np.float32)], 0.3
    for sg in segs:
        sg["start"] = t
        sents = sentences(sg["text"])
        a, bounds = tts_segment(" ".join(say(x) for x in sents))
        a = a / (np.max(np.abs(a)) + 1e-6) * 0.85
        if len(bounds) != len(sents):  # сервис разбил фразы иначе — делим время по длине текста
            total, acc, bounds = sum(len(x) for x in sents), 0, []
            for x in sents:
                bounds.append((acc / total * len(a) / SR, (acc + len(x)) / total * len(a) / SR))
                acc += len(x)
        sg["sents"] = [(disp(x), t + b0, t + b1) for x, (b0, b1) in zip(sents, bounds)]
        tail = np.zeros(int((1.8 if sg["kind"] == "ad" else 0.45) * SR), dtype=np.float32)
        audio += [a, tail]
        t += (len(a) + len(tail)) / SR
        sg["end"] = t
    voice = np.concatenate(audio)
    n = int(0.28 * SR)
    x = np.arange(n) / SR
    sweep = np.sin(2 * np.pi * (260 * x + 1500 * x * x)) * np.hanning(n) * 0.07
    hiss = np.random.default_rng(7).standard_normal(n).astype(np.float32) * np.hanning(n) * 0.025
    for sg in segs[1:]:
        i0 = max(0, int((sg["start"] - 0.3) * SR))
        voice[i0:i0 + n] += (sweep + hiss)[: len(voice[i0:i0 + n])].astype(np.float32)
    return voice + music(len(voice) / SR + 0.1)[: len(voice)], segs


# ---------- график ----------

class Chart:
    P = 0.6  # секунд на свечу
    VIS = 34

    def __init__(self, seed, dur):
        rng = np.random.default_rng(seed)
        n = int(dur / self.P) + 120
        x = np.arange(n)
        trend = 6 * np.sin(x / 23 + rng.uniform(0, 6)) + 3 * np.sin(x / 9 + rng.uniform(0, 6))
        noise = np.zeros(n)
        for i in range(1, n):
            noise[i] = 0.9 * noise[i - 1] + rng.normal(0, 1.1)
        c = 100 + trend + noise
        o = np.concatenate([[c[0]], c[:-1]])
        self.o, self.c = o, c
        self.h = np.maximum(o, c) + np.abs(rng.normal(0, 0.55, n))
        self.l = np.minimum(o, c) - np.abs(rng.normal(0, 0.55, n))
        self.lo = self.hi = None

    def state(self, t):
        k = int(t / self.P) + 80
        f = (t / self.P) % 1
        o, c, h, l = self.o[: k + 1].copy(), self.c[: k + 1].copy(), self.h[: k + 1].copy(), self.l[: k + 1].copy()
        wob = math.sin(f * math.pi * 3) * (1 - f) * (h[k] - l[k]) * 0.5
        c[k] = o[k] + (self.c[k] - o[k]) * f + wob
        h[k] = max(o[k], c[k], o[k] + (self.h[k] - o[k]) * min(1, f * 1.5))
        l[k] = min(o[k], c[k], o[k] + (self.l[k] - o[k]) * min(1, f * 1.5))
        return k, f, o, c, h, l

    @staticmethod
    def ema(a, n):
        out, k = np.empty_like(a), 2 / (n + 1)
        out[0] = a[0]
        for i in range(1, len(a)):
            out[i] = a[i] * k + out[i - 1] * (1 - k)
        return out

    def draw(self, im, box, t, viz):
        x0, y0, x1, y1 = box
        d = ImageDraw.Draw(im)
        d.rounded_rectangle(box, 28, fill=PANEL, outline=LINE, width=2)
        k, f, o, c, h, l = self.state(t)
        sub = viz in ("rsi", "macd")
        px0, px1 = x0 + 24, x1 - 130
        py0, py1 = y0 + 62, (y1 - 190 if sub else y1 - 28)
        if viz == "callput":
            py1 = y1 - 120
        a = k - self.VIS + 1
        lo, hi = l[a:].min(), h[a:].max()
        pad = (hi - lo) * 0.12 + 0.3
        lo, hi = lo - pad, hi + pad
        if self.lo is None:
            self.lo, self.hi = lo, hi
        self.lo += (lo - self.lo) * 0.2
        self.hi += (hi - self.hi) * 0.2
        lo, hi = self.lo, self.hi
        cw = (px1 - px0) / (self.VIS + 1.5)

        def X(i):
            return px0 + (i - a - f + 1) * cw + cw / 2

        def Y(p):
            return min(max(py1 - (p - lo) / (hi - lo) * (py1 - py0), py0 - 8), py1 + 8)

        for g in range(5):
            gy = py0 + (py1 - py0) * g / 4
            d.line([(px0, gy), (px1, gy)], fill=(36, 32, 25), width=1)
        fs = font(22, "r")
        d.text((x0 + 26, y0 + 20), "EUR/USD · OTC", font=font(26), fill=MUTED)
        for i in range(a - 1, k + 1):
            if i < 0:
                continue
            xc = X(i)
            if xc < px0 + cw / 2 - 1:
                continue
            col = GREEN if c[i] >= o[i] else RED
            d.line([(xc, Y(h[i])), (xc, Y(l[i]))], fill=col, width=3)
            top, bot = sorted((Y(o[i]), Y(c[i])))
            d.rectangle([xc - cw * 0.34, top, xc + cw * 0.34, max(bot, top + 2)], fill=col)
        idx = np.arange(a, k + 1)
        xs = [X(i) for i in idx]

        def poly(vals, col, width=4):
            pts = [(x, min(max(Y(val), py0 - 20), py1 + 20)) for x, val in zip(xs, vals) if x >= px0]
            if len(pts) > 1:
                d.line(pts, fill=col, width=width, joint="curve")

        def legend(items):
            lx = x0 + 300
            for name, col in items:
                d.line([(lx, y0 + 36), (lx + 34, y0 + 36)], fill=col, width=5)
                d.text((lx + 42, y0 + 22), name, font=fs, fill=TEXT)
                lx += 60 + fs.getlength(name)

        if viz == "ma":
            sma = np.convolve(c, np.ones(10) / 10, "valid")[-len(idx):]
            poly(sma, GOLD)
            poly(self.ema(c, 5)[-len(idx):], TEAL)
            legend([("SMA 10", GOLD), ("EMA 5", TEAL)])
        elif viz == "boll":
            win = np.lib.stride_tricks.sliding_window_view(c, 20)[-len(idx):]
            m, s = win.mean(1), win.std(1)
            poly(m, GOLD, 3)
            poly(m + 2 * s, TEAL)
            poly(m - 2 * s, TEAL)
            legend([("Bollinger 20", TEAL)])
        elif viz == "levels":
            top, bot = h[a: k - 5].max(), l[a: k - 5].min()
            for p, name, col in ((top, "сопротивление", RED), (bot, "поддержка", GREEN)):
                yy = Y(p)
                for xx in range(int(px0), int(px1), 26):
                    d.line([(xx, yy), (xx + 14, yy)], fill=col, width=3)
                d.text((px1 - fs.getlength(name) - 8, yy - 30 if col == RED else yy + 6), name, font=fs, fill=col)
        if sub:
            sy0, sy1 = py1 + 34, y1 - 24
            d.line([(px0, sy0 - 14), (px1, sy0 - 14)], fill=LINE, width=2)
            if viz == "rsi":
                dl = np.diff(c)
                up, dn = self.ema(np.maximum(dl, 0), 14), self.ema(np.maximum(-dl, 0), 14)
                rsi = (100 - 100 / (1 + up / (dn + 1e-9)))[-len(idx):]
                for lv, col in ((70, RED), (30, GREEN)):
                    yy = sy1 - lv / 100 * (sy1 - sy0)
                    d.line([(px0, yy), (px1, yy)], fill=col, width=2)
                    d.text((px1 + 10, yy - 13), str(lv), font=fs, fill=col)
                pts = [(x, sy1 - r / 100 * (sy1 - sy0)) for x, r in zip(xs, rsi) if x >= px0]
                d.line(pts, fill=GOLD, width=4, joint="curve")
                d.text((px0 + 6, sy0 - 8), "RSI 14", font=fs, fill=MUTED)
            else:
                macd = self.ema(c, 12) - self.ema(c, 26)
                hist = (macd - self.ema(macd, 9))[-len(idx):]
                m = np.abs(hist).max() + 1e-9
                mid = (sy0 + sy1) / 2
                d.line([(px0, mid), (px1, mid)], fill=LINE, width=2)
                for x, v in zip(xs, hist):
                    if x >= px0 + cw / 2:
                        yy = mid - v / m * (sy1 - sy0) / 2
                        d.rectangle([x - cw * 0.3, min(mid, yy), x + cw * 0.3, max(mid, yy)], fill=GREEN if v >= 0 else RED)
                d.text((px0 + 6, sy0 - 8), "MACD", font=fs, fill=MUTED)
        if viz == "callput":
            bw = (x1 - x0 - 72) / 2
            for j, (name, col) in enumerate((("▲ CALL · выше", GREEN), ("▼ PUT · ниже", RED))):
                bx = x0 + 24 + j * (bw + 24)
                d.rounded_rectangle([bx, y1 - 98, bx + bw, y1 - 24], 18, fill=col)
                fb = font(32)
                d.text((bx + (bw - fb.getlength(name)) / 2, y1 - 80), name, font=fb, fill=(255, 255, 255))
        yy = Y(c[k])
        for xx in range(int(px0), int(px1), 18):
            d.line([(xx, yy), (xx + 8, yy)], fill=GOLD2, width=2)
        d.rounded_rectangle([px1 + 6, yy - 20, x1 - 12, yy + 20], 8, fill=GOLD)
        d.text((px1 + 14, yy - 14), f"{c[k] / 92.4:.4f}", font=fs, fill=BG)


# ---------- слои ----------

def logo(d, x, y, s):
    d.rounded_rectangle([x, y, x + s, y + s], s // 5, fill=(8, 7, 5), outline=GOLD2, width=max(3, s // 28))
    f = font(int(s * 0.66), "s")
    w = f.getlength("E")
    d.text((x + (s - w) / 2, y + s * 0.09), "E", font=f, fill=GOLD)


def spaced(d, xy, text, fnt, fill, gap):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=fnt, fill=fill)
        x += fnt.getlength(ch) + gap
    return x


def base_layer(title, label):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for y in range(0, H, 4):
        g = int(10 * math.exp(-((y - 500) / 700) ** 2))
        d.rectangle([0, y, W, y + 4], fill=(BG[0] + g, BG[1] + g, BG[2] + g // 2))
    # баннер платформы
    d.rounded_rectangle([40, 150, W - 40, 306], 30, fill=(28, 24, 16), outline=GOLD, width=3)
    logo(d, 64, 174, 108)
    spaced(d, (196, 172), "EXOPTION", font(44, "s"), GOLD2, 6)
    d.text((196, 228), "Демо-счёт $10,000 бесплатно", font=font(29), fill=TEXT)
    d.text((196, 268), "Реклама. Торговля связана с риском потери средств", font=font(19, "r"), fill=MUTED)
    f = font(27)
    bw = f.getlength("exoption-trade.com") + 36
    d.rounded_rectangle([W - 64 - bw, 172, W - 64, 222], 25, fill=GOLD)
    d.text((W - 64 - bw + 18, 180), "exoption-trade.com", font=f, fill=BG)
    # название ролика
    ft = font(30)
    t = title if ft.getlength(title) < 760 else wrap(title, ft, 740)[0] + "…"
    d.text((60, 338), t, font=ft, fill=MUTED)
    fl = font(26)
    lw = fl.getlength(label) + 32
    d.rounded_rectangle([W - 60 - lw, 332, W - 60, 380], 24, outline=GOLD, width=2)
    d.text((W - 60 - lw + 16, 340), label, font=fl, fill=GOLD)
    d.rounded_rectangle([60, 404, W - 60, 412], 4, fill=(40, 35, 26))
    return im


CARD = (60, 985, 945, 1405)
SUBY = 1425


def card_layer(tag, head, pts, shown, big=False):
    w, h = CARD[2] - CARD[0], CARD[3] - CARD[1]
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 28, fill=(26, 23, 17), outline=LINE, width=2)
    d.rounded_rectangle([0, 28, 7, h - 28], 3, fill=GOLD)
    y = 26
    if tag:
        ft = font(26)
        tw = ft.getlength(tag) + 36
        d.rounded_rectangle([34, y, 34 + tw, y + 46], 23, fill=GOLD)
        d.text((52, y + 7), tag, font=ft, fill=BG)
        y += 62
    size = 66 if big else 50
    fh = font(size, "s")
    lines = wrap(head, fh, w - 80)
    while len(lines) > (4 if big else 2) and size > 36:
        size -= 4
        fh = font(size, "s")
        lines = wrap(head, fh, w - 80)
    for ln in lines:
        d.text((36, y), ln, font=fh, fill=GOLD2)
        y += int(size * 1.22)
    y += 12
    fp = font(35)
    for i, p in enumerate(pts[:shown]):
        d.ellipse([40, y + 14, 56, y + 30], fill=GOLD)
        for ln in wrap(p, fp, w - 120):
            d.text((74, y), ln, font=fp, fill=TEXT)
            y += 44
        y += 10
    return im


CARD_MASK = Image.new("L", (CARD[2] - CARD[0], CARD[3] - CARD[1]), 0)
ImageDraw.Draw(CARD_MASK).rounded_rectangle([0, 0, CARD_MASK.width - 1, CARD_MASK.height - 1], 28, fill=255)


def sub_layer(text, wi=-1):
    f = font(41)
    lines = wrap(text, f, 860)
    if len(lines) > 4:
        f = font(34)
        lines = wrap(text, f, 860)
    lh = int(f.size * 1.3)
    h = lh * len(lines) + 24
    im = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(im)
    y, k, sp = 10, 0, f.getlength(" ")
    for ln in lines:
        x = 60
        for w in ln.split():
            ww = f.getlength(w)
            if k == wi:
                d.rounded_rectangle([x - 8, y - 2, x + ww + 8, y + f.size + 10], 10, fill=GOLD)
                d.text((x, y), w, font=f, fill=BG)
            else:
                d.text((x, y), w, font=f, fill=(255, 255, 255) if k < wi or wi < 0 else (200, 194, 180))
            x += ww + sp
            k += 1
        y += lh
    return im


def word_at(text, t0, t1, t):
    ws = text.split()
    wt = [len(w) + 1.5 + (2.5 if w[-1] in ".,!?:;—…" else 0) for w in ws]
    pos = min(max((t - t0) / max(0.05, t1 - t0), 0), 0.999) * sum(wt)
    acc = 0
    for i, x in enumerate(wt):
        acc += x
        if pos < acc:
            return i
    return len(ws) - 1


def ad_layer():
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for r in range(520, 0, -8):
        g = int(26 * (1 - r / 520))
        d.ellipse([W / 2 - r, 560 - r, W / 2 + r, 560 + r], fill=(BG[0] + g, BG[1] + int(g * 0.8), BG[2] + g // 3))
    logo(d, W // 2 - 110, 330, 220)
    f = font(84, "s")
    tw = sum(f.getlength(ch) + 12 for ch in "EXOPTION") - 12
    spaced(d, ((W - tw) / 2, 590), "EXOPTION", f, GOLD2, 12)

    def center(text, y, fnt, fill):
        d.text(((W - fnt.getlength(text)) / 2, y), text, font=fnt, fill=fill)

    center("Потренируйся без риска", 730, font(50), TEXT)
    d.rounded_rectangle([110, 830, W - 110, 1090], 36, fill=(28, 24, 16), outline=GOLD, width=3)
    center("ДЕМО-СЧЁТ", 858, font(36), MUTED)
    center("$10,000", 908, font(130, "s"), GOLD)
    center("Пополнение от $30  ·  Вывод от $100", 1130, font(36), TEXT)
    center("Регистрация по email  ·  OTC-пары 24/7", 1184, font(32, "r"), MUTED)
    f = font(52)
    bw = f.getlength("exoption-trade.com") + 90
    d.rounded_rectangle([(W - bw) / 2, 1270, (W + bw) / 2, 1380], 55, fill=GOLD)
    center("exoption-trade.com", 1292, f, BG)
    fr = font(27, "r")
    y = 1430
    for ln in wrap("Реклама. Торговля бинарными опционами связана с риском: вы можете потерять всю сумму "
                   "сделки. Прошлые результаты не гарантируют будущих. Начните с демо-счёта.", fr, 820):
        center(ln, y, fr, MUTED)
        y += 38
    return im


# ---------- сборка ----------

def render(v, out, label="Разбор", frames_at=None):
    audio, segs = build_timeline(v)
    dur = len(audio) / SR
    base = base_layer(v["title"], label)
    chart = Chart(v.get("seed", v["id"] * 7 + 3), dur)
    ad = ad_layer()
    cache = {}

    def layer(key, fn):
        if key not in cache:
            cache[key] = fn()
        return cache[key]

    nsc = len(v["scenes"])

    def frame(t):
        sg = next((s for s in segs if t < s["end"]), segs[-1])
        im = base.copy()
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([60, 404, 60 + (W - 120) * min(1, t / (segs[-1]["start"])), 412], 4, fill=GOLD)
        si = max([i for i, s in enumerate(sg["sents"]) if t >= s[1] - 0.05] or [0])
        ns = len(sg["sents"])
        viz = "chart"
        if sg["kind"] == "hook":
            card = layer("hook", lambda: card_layer(label + " · " + v.get("len", "2 минуты"), v["title"],
                                                     [sc["h"] for sc in v["scenes"][:2]], 2, big=True))
        elif sg["kind"] == "outro":
            card = layer("outro", lambda: card_layer("НЕ ПОТЕРЯЙ", "Сохрани ролик и подпишись",
                                                      ["Новые разборы каждый день", "Утром и вечером"], 2))
        elif sg["kind"] == "cta":
            card = layer("cta", lambda: card_layer("ВОПРОС К ТЕБЕ", v.get("cta_head", "Напиши в комментариях"),
                                                    [disp(v["cta"])], 1))
        else:
            sc = sg.get("sc") or v["scenes"][-1]
            viz = sc.get("viz", "chart")
            pts = sc.get("pts", [])
            shown = min(len(pts), 1 + si * len(pts) // max(1, ns)) if pts else 0
            idx = sg.get("idx", nsc - 1)
            tag = sc.get("tag") or f"{idx + 1} из {nsc}"
            card = layer(("sc", idx, shown), lambda: card_layer(tag, sc["h"], pts, shown))
        chart.draw(im, (60, 440, W - 60, 960), t, viz)
        ta = (t - sg["start"]) / 0.35
        if 0 <= ta < 1 and sg["kind"] != "ad" and sg is not segs[0]:
            e = 1 - (1 - ta) ** 3
            im.paste(card, (CARD[0], CARD[1] + int((1 - e) * 70)), CARD_MASK.point(lambda p: int(p * e)))
        else:
            im.paste(card, CARD[:2], CARD_MASK)
        if sg["sents"]:
            text, s0, s1 = sg["sents"][si]
            wi = word_at(text, s0, s1, t)
            im.paste(layer(("sub", text, wi), lambda: sub_layer(text, wi)), (0, SUBY))
        if sg["kind"] == "ad":
            a = min(1, (t - sg["start"]) / 0.4)
            im = ad if a >= 1 else Image.blend(im, ad, a)
        return im

    if frames_at:
        for t in frames_at:
            tt = t if t >= 0 else dur + t
            frame(tt).save(f"{out}_{int(tt):03d}.png")
        return dur
    wav = out + ".wav"
    with wave.open(wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-shortest", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(dur * FPS)):
        p.stdin.write(frame(i / FPS).tobytes())
    p.stdin.close()
    p.wait()
    os.remove(wav)
    return dur

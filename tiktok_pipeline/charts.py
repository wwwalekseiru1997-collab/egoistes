"""Генерация свечных графиков для роликов (цены в пунктах относительно base)."""
import math
import random


def ema(values, period):
    k = 2.0 / (period + 1)
    out, e = [], values[0]
    for v in values:
        e = v * k + e * (1 - k)
        out.append(e)
    return out


class Chart:
    def __init__(self, candles, marks, base, pip):
        self.c = candles            # список dict o,h,l,c
        self.marks = marks
        self.base, self.pip = base, pip
        closes = [x["c"] for x in candles]
        self.ema = {20: ema(closes, 20), 50: ema(closes, 50)}

    def idx(self, v):
        """Число или ссылка на метку: '@pin+1.5'."""
        if isinstance(v, (int, float)):
            return float(v)
        s = v.strip()
        assert s.startswith("@"), s
        s = s[1:]
        for sign in "+-":
            if sign in s:
                name, off = s.split(sign, 1)
                return self.marks[name] + float(sign + off)
        return float(self.marks[s])

    def price(self, p):
        return self.base + p * self.pip


def _manual(spec):
    rng = random.Random(spec.get("seed", 1))
    pts = sorted(spec["points"])
    n = pts[-1][0] + 1
    closes = [0.0] * n
    fixed = {p[0] for p in pts}
    for (i0, p0), (i1, p1) in zip(pts, pts[1:]):
        for i in range(i0, i1 + 1):
            t = (i - i0) / max(1, i1 - i0)
            closes[i] = p0 + (p1 - p0) * t
    for i in range(n):
        if i not in fixed:
            closes[i] += rng.gauss(0, spec.get("noise", 1.3))
    cs, prev = [], closes[0] - (closes[1] - closes[0])
    setv = {int(k): v for k, v in spec.get("set", {}).items()}
    for i in range(n):
        o, c = prev, closes[i]
        s = setv.get(i, {})
        o, c = s.get("o", o), s.get("c", c)
        if abs(c - o) < 0.5:
            c = o + (0.7 if rng.random() > 0.5 else -0.7)
        h = max(o, c) + abs(rng.gauss(0, 1.0)) + 0.3
        l = min(o, c) - abs(rng.gauss(0, 1.0)) - 0.3
        h, l = s.get("h", h), s.get("l", l)
        cs.append({"o": o, "h": max(h, o, c), "l": min(l, o, c), "c": c})
        prev = c
    return cs, dict(spec.get("marks", {}))


def _trend(spec):
    """Фазы: ['run', n, шаг], ['pull', 'ema20'|'ema50', имя_метки], ['flat', n, амплитуда].
    Строится как восходящий тренд; для dir='down' зеркалится."""
    rng = random.Random(spec.get("seed", 1))
    noise = spec.get("noise", 1.1)
    cs, marks = [], {}
    price = 0.0
    e = {20: 0.0, 50: 0.0}

    def push(o, h, l, c):
        nonlocal price
        cs.append({"o": o, "h": max(h, o, c), "l": min(l, o, c), "c": c})
        price = c
        for p in (20, 50):
            k = 2.0 / (p + 1)
            e[p] = c * k + e[p] * (1 - k)

    def free(step, nz=None):
        nz = noise if nz is None else nz
        o = price
        c = o + step + rng.gauss(0, nz)
        if abs(c - o) < 0.4:
            c = o + 0.6 * (1 if step >= 0 else -1)
        push(o, max(o, c) + abs(rng.gauss(0, 0.7)) + 0.2, min(o, c) - abs(rng.gauss(0, 0.7)) - 0.2, c)

    for ph in spec["phases"]:
        kind = ph[0]
        if kind == "run":
            for _ in range(ph[1]):
                free(ph[2])
        elif kind == "flat":
            base = price
            for k in range(ph[1]):
                target = base + ph[2] * math.sin(k * 1.1)
                free(target - price, 0.6)
        elif kind == "pull":
            p = 20 if ph[1] == "ema20" else 50
            guard = 0
            while price > e[p] + 2.2 and guard < 14:
                o = price
                c = max(e[p] + 1.2, o - abs(rng.gauss(2.0, 0.6)) - 0.6)
                push(o, o + abs(rng.gauss(0, 0.5)) + 0.2, c - abs(rng.gauss(0, 0.4)) - 0.2, c)
                guard += 1
            o = price                      # свеча касания: хвост до линии, закрытие по тренду
            c = o + 2.4
            marks[ph[2]] = len(cs)
            push(o, c + 0.5, e[p] - 0.7, c)
        else:
            raise ValueError(kind)
    if spec.get("dir") == "down":
        cs = [{"o": -x["o"], "h": -x["l"], "l": -x["h"], "c": -x["c"]} for x in cs]
    return cs, marks


def build(spec):
    cs, marks = (_manual if spec["type"] == "manual" else _trend)(spec)
    return Chart(cs, marks, spec.get("base", 1.0), spec.get("pip", 0.0001))

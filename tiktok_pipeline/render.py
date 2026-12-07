"""Анимация: живые свечи, уровни, скользящие, стрелки, таймер экспирации, титры и караоке-субтитры."""
import math
import os
import subprocess

import skia

import align as AL
import charts as CH
import sound as SND
from hero import Hero, CX as HCX

W, H, FPS = 1080, 1920, 60
PX0, PX1, PY0, PY1 = 36, 1044, 420, 1020          # панель графика
AXIS = 104                                        # ширина шкалы цен справа
HERE = os.path.dirname(os.path.abspath(__file__))

GREEN, RED, LIME, YELLOW, BLUE = "#22D38A", "#FF4D67", "#C8FF2E", "#FFD23F", "#4DA3FF"
WHITE, GRAY, PANEL, INK = "#FFFFFF", "#8C97AD", "#0E1524", "#0A0E1A"

_tf = {}
_fonts = {}


def font(size, bold=True):
    key = (round(size, 1), bold)
    if key not in _fonts:
        name = "Montserrat-ExtraBold.ttf" if bold else "Montserrat-SemiBold.ttf"
        if name not in _tf:
            _tf[name] = skia.Typeface.MakeFromFile(os.path.join(HERE, "fonts", name))
        f = skia.Font(_tf[name], size)
        f.setSubpixel(True)
        f.setEdging(skia.Font.Edging.kAntiAlias)
        _fonts[key] = f
    return _fonts[key]


def col(hx, a=1.0):
    hx = hx.lstrip("#")
    return skia.Color(int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), int(255 * max(0.0, min(1.0, a))))


def P(hx, a=1.0, stroke=None, blur=None, dash=None, cap_round=True):
    p = skia.Paint(AntiAlias=True, Color=col(hx, a))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeJoin(skia.Paint.kRound_Join)
        if cap_round:
            p.setStrokeCap(skia.Paint.kRound_Cap)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    if dash:
        p.setPathEffect(skia.DashPathEffect.Make(list(dash), 0))
    return p


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def back(x):
    x = clamp(x)
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def text(cv, s, x, y, f, hx, a=1.0, align="l", stroke=None):
    w = f.measureText(s)
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    if stroke:
        cv.drawString(s, x, y, f, P(stroke[0], a, stroke=stroke[1]))
    cv.drawString(s, x, y, f, P(hx, a))
    return w


def chip(cv, s, x, y, f, fg, bg, a=1.0, align="l", pad=18, border=None):
    """Плашка с текстом; y — центр по вертикали. Возвращает ширину."""
    w = f.measureText(s) + pad * 2
    h = f.getSize() * 1.7
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    r = skia.Rect.MakeXYWH(x, y - h / 2, w, h)
    cv.drawRoundRect(r, h / 2, h / 2, P(bg, a))
    if border:
        cv.drawRoundRect(r, h / 2, h / 2, P(border, a, stroke=3))
    cv.drawString(s, x + pad, y + f.getSize() * 0.35, f, P(fg, a))
    return w


def wrap(words, f, maxw):
    lines, cur, cw = [], [], 0
    sp = f.measureText(" ")
    for w in words:
        ww = f.measureText(w[0])
        if cur and cw + sp + ww > maxw:
            lines.append(cur)
            cur, cw = [], 0
        cw += (sp if cur else 0) + ww
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def partial(c, f):
    """Свеча «в процессе»: цена проходит путь открытие -> хвост -> хвост -> закрытие."""
    pts = [c["o"], c["l"], c["h"], c["c"]] if c["c"] >= c["o"] else [c["o"], c["h"], c["l"], c["c"]]
    seg = [abs(b - a) + 1e-6 for a, b in zip(pts, pts[1:])]
    d = clamp(f) * sum(seg)
    cur, hi, lo = pts[0], pts[0], pts[0]
    for (a, b), s in zip(zip(pts, pts[1:]), seg):
        if d >= s:
            cur, d = b, d - s
        else:
            cur, d = a + (b - a) * d / s, 0
        hi, lo = max(hi, cur), min(lo, cur)
        if d <= 0:
            break
    return {"o": c["o"], "h": hi, "l": lo, "c": cur}


class Renderer:
    def __init__(self, sc, starts, words, total, env=None):
        self.hero = Hero(env or [])
        self.sc, self.total = sc, total
        self.beats = sc["beats"]
        self.starts = starts
        self.ends = starts[1:] + [total]
        self.charts = {k: CH.build(v) for k, v in sc.get("charts", {}).items()}
        self.pair = sc.get("pair", "EUR/USD")
        self.tf = sc.get("timeframe", "M1")
        self.phr = AL.phrases(words)
        self.pi = 0
        self.yr = None
        self.ykey = None
        self.bg = self._background()
        self._prepare()
        self._titles = {}
        self._subs = {}

    # ---------- подготовка ----------
    def _background(self):
        s = skia.Surface(W, H)
        c = s.getCanvas()
        p = skia.Paint()
        p.setShader(skia.GradientShader.MakeLinear([skia.Point(0, 0), skia.Point(0, H)],
                                                   [col("#0B1020"), col("#0A0D18"), col("#0E1226")]))
        c.drawPaint(p)
        for (x, y, r, hx, a) in ((860, 520, 700, "#1FD18A", .13), (160, 1250, 760, "#3B6BFF", .13),
                                 (540, 1750, 620, "#7A3BFF", .10)):
            g = skia.Paint(AntiAlias=True)
            g.setShader(skia.GradientShader.MakeRadial(skia.Point(x, y), r, [col(hx, a), col(hx, 0)]))
            c.drawCircle(x, y, r, g)
        dot = P("#FFFFFF", 0.035)
        for yy in range(40, H, 60):
            for xx in range(30, W, 60):
                c.drawCircle(xx, yy, 1.6, dot)
        return s.makeImageSnapshot()

    def _prepare(self):
        self.S = []
        prev = None
        for i, b in enumerate(self.beats):
            sc = b.get("scene", {})
            st = {"key": SND.scene_key(b), "sc": sc, "new": prev is None or prev["key"] != SND.scene_key(b)}
            if "chart" in sc:
                ch = self.charts[sc["chart"]]
                same = prev is not None and prev["key"] == st["key"]
                view = [ch.idx(sc["view"][0]), ch.idx(sc["view"][1])]
                n1 = ch.idx(sc["n"]) if "n" in sc else view[1]
                st.update(ch=ch, v1=view, v0=prev["v1"] if same else view, n1=n1,
                          n0=ch.idx(sc["n0"]) if "n0" in sc else (prev["n1"] if same else n1))
                psc = prev["sc"] if same else {}

                def kept(name, ident):
                    return name in psc and ident(psc[name]) == ident(sc[name])
                if "box" in sc:
                    st["box_at"] = 0 if kept("box", lambda x: x["i"]) else sc["box"].get("at", 0.15)
                if "arrow" in sc:
                    a = SND.arrow_at(self.beats, i)
                    st["arrow_at"] = 0 if a is None else a
                if "timer" in sc:
                    st["timer_at"] = 0 if kept("timer", lambda x: x["i"]) else sc["timer"].get("at", 0.0)
                st["old_levels"] = {l["p"] for l in psc.get("levels", [])}
                st["old_dots"] = "dots" in psc
            self.S.append(st)
            prev = st

    # ---------- кадр ----------
    def frame(self, cv, t):
        bi = 0
        while bi + 1 < len(self.starts) and t >= self.starts[bi + 1]:
            bi += 1
        st, b = self.S[bi], self.beats[bi]
        t0, t1 = self.starts[bi], self.ends[bi]
        tl = t - t0
        u = clamp(tl / max(0.2, t1 - t0))
        cv.drawImage(self.bg, 0, 0)
        self._header(cv, t)
        self._title(cv, bi, tl)
        # панель
        rect = skia.Rect.MakeLTRB(PX0, PY0, PX1, PY1)
        bez = skia.Rect.MakeLTRB(PX0 - 14, PY0 - 14, PX1 + 14, PY1 + 14)
        cv.drawRoundRect(bez, 46, 46, P("#000000", 0.45, blur=26))
        cv.drawRoundRect(bez, 46, 46, P("#232B42"))
        cv.drawRoundRect(bez, 46, 46, P("#FFFFFF", 0.12, stroke=2))
        cv.drawRoundRect(rect, 36, 36, P(PANEL))
        cv.drawRoundRect(rect, 36, 36, P("#FFFFFF", 0.09, stroke=2))
        cv.save()
        cv.clipRRect(skia.RRect.MakeRectXY(rect, 36, 36), True)
        fade = clamp(tl / 0.28) if st["new"] else 1.0
        if fade < 1:
            cv.saveLayerAlpha(rect, int(255 * ease(fade)))
            cv.translate((1 - ease(fade)) * 40, 0)
        if "ch" in st:
            self._chart(cv, st, u, tl, t)
        else:
            self._card(cv, st["sc"].get("card", {}), u, tl)
        if fade < 1:
            cv.restore()
        cv.restore()
        text(cv, "Обучающий материал · не инвестиционная рекомендация", PX1 - 6, PY1 + 46,
             font(19, False), GRAY, 0.6, "r")
        self.hero.step(int(t * FPS), b.get("hero", {}), tl)
        bub = self.hero.draw(cv, t)
        if bub:
            self._bubble(cv, *bub)
        self._subtitles(cv, t)

    def _bubble(self, cv, txt, s, a):
        f = font(46)
        w, h = f.measureText(txt) + 64, 104
        x = min(HCX + 170, W - 30 - w)
        y = 1070
        cv.save()
        cv.translate(x, y + h)
        cv.scale(s, s)
        cv.translate(-x, -(y + h))
        tail = skia.Path()
        tail.moveTo(x + 30, y + h - 14)
        tail.lineTo(x - 22, y + h + 40)
        tail.lineTo(x + 84, y + h - 14)
        tail.close()
        r = skia.Rect.MakeXYWH(x, y, w, h)
        cv.drawRoundRect(r, 40, 40, P("#000000", 0.4 * a, blur=14))
        cv.drawPath(tail, P(WHITE, a))
        cv.drawPath(tail, P(INK, a, stroke=7))
        cv.drawRoundRect(r, 40, 40, P(INK, a, stroke=14))
        cv.drawRoundRect(r, 40, 40, P(WHITE, a))
        cv.drawPath(tail, P(WHITE, a))
        text(cv, txt, x + 32, y + 68, f, INK, a)
        cv.restore()

    def _header(self, cv, t):
        f = font(28)
        n = self.sc["id"]
        w = chip(cv, f"СТРАТЕГИЯ {n} из 10", 48, 172, f, INK, LIME)
        text(cv, "Digital Options", 48 + w + 20, 182, font(28, False), GRAY)
        cv.drawRoundRect(skia.Rect.MakeXYWH(48, 204, W - 96, 8), 4, 4, P("#FFFFFF", 0.10))
        cv.drawRoundRect(skia.Rect.MakeXYWH(48, 204, (W - 96) * clamp(t / self.total), 8), 4, 4, P(LIME))

    def _title(self, cv, bi, tl):
        raw = self.beats[bi].get("title", "")
        if not raw:
            return
        if bi not in self._titles:
            words, acc = [], False
            for part in raw.split("*"):
                words += [(w, acc) for w in part.split()]
                acc = not acc
            for size in (74, 68, 62, 56, 50):
                f = font(size)
                lines = wrap(words, f, 980)
                if len(lines) <= 2:
                    break
            self._titles[bi] = (f, lines)
        f, lines = self._titles[bi]
        a = clamp(tl / 0.18)
        s = 0.9 + 0.1 * back(tl / 0.3)
        lh = f.getSize() * 1.18
        cv.save()
        cv.translate(W / 2, 314)
        cv.scale(s, s)
        y = -lh * len(lines) / 2 + f.getSize() * 0.86
        sp = f.measureText(" ")
        for ln in lines:
            lw = sum(f.measureText(w) for w, _ in ln) + sp * (len(ln) - 1)
            x = -lw / 2
            for w, acc in ln:
                cv.drawString(w, x, y + 4, f, P("#000000", 0.5 * a, blur=6))
                cv.drawString(w, x, y, f, P(LIME if acc else WHITE, a))
                x += f.measureText(w) + sp
            y += lh
        cv.restore()

    # ---------- график ----------
    def _chart(self, cv, st, u, tl, t):
        ch, sc = st["ch"], st["sc"]
        C = ch.c
        e = ease(u / 0.45)
        v0 = st["v0"][0] + (st["v1"][0] - st["v0"][0]) * e
        v1 = st["v0"][1] + (st["v1"][1] - st["v0"][1]) * e
        nf = sc.get("n_from", 0.0)
        n = st["n0"] + (st["n1"] - st["n0"]) * clamp((u - nf) / max(0.05, 0.94 - nf))
        n = min(n, len(C))
        x0, x1, y0, y1 = PX0 + 14, PX1 - AXIS, PY0 + 86, PY1 - 46
        cw = (x1 - x0) / (v1 - v0)
        X = lambda i: x0 + (i - v0) * cw                      # левая граница свечи i
        # диапазон цен (сглаженный)
        hi_n = max(n, st["n1"])
        vals = []
        for i in range(max(0, int(v0)), min(len(C), int(math.ceil(min(v1, hi_n))))):
            vals += [C[i]["h"], C[i]["l"]]
        vals += [l["p"] for l in sc.get("levels", [])]
        if sc.get("ema"):
            for p in (20, 50):
                vals += ch.ema[p][max(0, int(v0)):min(len(C), int(math.ceil(min(v1, hi_n))))]
        lo, hi = min(vals), max(vals)
        pad = (hi - lo) * 0.16 + 0.5
        tgt = (lo - pad * 1.25, hi + pad)
        if self.ykey != st["key"] or self.yr is None:
            self.yr, self.ykey = tgt, st["key"]
        else:
            k = 1 - math.exp(-7.0 / FPS)
            self.yr = (self.yr[0] + (tgt[0] - self.yr[0]) * k, self.yr[1] + (tgt[1] - self.yr[1]) * k)
        ylo, yhi = self.yr
        Y = lambda p: y1 - (p - ylo) / (yhi - ylo) * (y1 - y0)

        # сетка и шкала
        step = next(s for s in (2, 5, 10, 20, 50, 100) if (yhi - ylo) / s <= 7)
        g = math.ceil(ylo / step) * step
        fa = font(20, False)
        while g < yhi:
            yy = Y(g)
            if y0 - 30 < yy < y1 + 30:
                cv.drawLine(x0, yy, x1, yy, P("#FFFFFF", 0.055, stroke=1.5))
                text(cv, f"{ch.price(g):.4f}", PX1 - 14, yy + 7, fa, GRAY, 0.75, "r")
            g += step
        cv.save()
        cv.clipRect(skia.Rect.MakeLTRB(x0 - 6, PY0, x1 + 4, PY1))

        if "zone" in sc:
            z = sc["zone"]
            a = ease(tl / 0.5)
            r = skia.Rect.MakeLTRB(x0, Y(z["p1"]), x1, Y(z["p0"]))
            cv.drawRect(r, P(YELLOW, 0.10 * a))
            for yy in (r.top(), r.bottom()):
                cv.drawLine(x0, yy, x1, yy, P(YELLOW, 0.5 * a, stroke=2, dash=(10, 10)))

        for l in sc.get("levels", []):
            hx = GREEN if l.get("kind") == "sup" else RED
            pr = 1.0 if l["p"] in st["old_levels"] else ease(tl / 0.6)
            yy = Y(l["p"])
            xe = x0 + (x1 - x0) * pr
            cv.drawLine(x0, yy, xe, yy, P(hx, 0.35, stroke=14, blur=9))
            cv.drawLine(x0, yy, xe, yy, P(hx, 0.95, stroke=4, dash=(18, 12)))

        # свечи
        i_from, i_to = max(0, int(v0) - 1), min(len(C), int(math.ceil(v1)) + 1)
        last = None
        for i in range(i_from, i_to):
            if i >= n:
                break
            c = C[i] if i + 1 <= n else partial(C[i], n - i)
            last = (i, c)
            hx = GREEN if c["c"] >= c["o"] else RED
            xc = X(i) + cw / 2
            bw = cw * 0.64
            cv.drawLine(xc, Y(c["h"]), xc, Y(c["l"]), P(hx, 1, stroke=max(2.5, cw * 0.07), cap_round=False))
            top, bot = Y(max(c["o"], c["c"])), Y(min(c["o"], c["c"]))
            if bot - top < 3:
                bot = top + 3
            rr = min(6, bw * 0.12)
            cv.drawRoundRect(skia.Rect.MakeLTRB(xc - bw / 2, top, xc + bw / 2, bot), rr, rr, P(hx))

        if sc.get("ema"):
            for p, hx in ((50, BLUE), (20, YELLOW)):
                path, started = skia.Path(), False
                for i in range(i_from, i_to):
                    if i >= n:
                        break
                    px, py = X(i) + cw / 2, Y(ch.ema[p][i])
                    if i + 1 > n:                                   # формирующаяся свеча
                        prevv = ch.ema[p][i - 1] if i else ch.ema[p][i]
                        py = Y(prevv + (ch.ema[p][i] - prevv) * (n - i))
                    path.moveTo(px, py) if not started else path.lineTo(px, py)
                    started = True
                if started:
                    cv.drawPath(path, P(hx, 0.3, stroke=12, blur=7))
                    cv.drawPath(path, P(hx, 1, stroke=5))

        for k, d in enumerate(sc.get("dots", [])):
            i = int(ch.idx(d["i"]))
            if i + 1 > n:
                continue
            ap = 1.0 if st["old_dots"] else clamp((n - (i + 1)) / 1.2 + 0.2)
            py = Y(C[i]["l"] if d["side"] == "low" else C[i]["h"])
            px = X(i) + cw / 2
            pulse = 1 + 0.12 * math.sin(t * 7 + k)
            r = max(22, cw * 0.55) * (0.6 + 0.4 * back(ap)) * pulse
            cv.drawCircle(px, py, r, P(LIME, 0.25 * ap, stroke=12, blur=8))
            cv.drawCircle(px, py, r, P(LIME, ap, stroke=5))

        if "timer" in sc:
            self._timer_chart(cv, st, sc["timer"], n, X, Y, cw, u)
        cv.restore()

        # подписи уровней
        for l in sc.get("levels", []):
            hx = GREEN if l.get("kind") == "sup" else RED
            a = 1.0 if l["p"] in st["old_levels"] else ease((tl - 0.25) / 0.4)
            yy = Y(l["p"])
            dy = 34 if l.get("kind") == "sup" else -34
            chip(cv, l["label"], x0 + 12, yy + dy, font(25), INK, hx, a, pad=14)
        if "zone" in sc:
            z = sc["zone"]
            chip(cv, z["label"], (x0 + x1) / 2, Y((z["p0"] + z["p1"]) / 2), font(32), INK, YELLOW,
                 ease((tl - 0.3) / 0.4), "c")

        if "box" in sc:
            bx = sc["box"]
            a = clamp((u - st["box_at"]) * (self.ends[self.S.index(st)] - self.starts[self.S.index(st)]) / 0.3) \
                if st["box_at"] > 0 else 1.0
            if a > 0:
                i, j = int(ch.idx(bx["i"])), int(ch.idx(bx.get("j", bx["i"])))
                hh = max(C[k]["h"] for k in range(i, j + 1))
                ll = max(min(C[k]["l"] for k in range(i, j + 1)), ylo)
                g = 10 + (1 - back(a)) * 30
                r = skia.Rect.MakeLTRB(X(i) + cw * 0.08 - g, Y(hh) - 12 - g, X(j + 1) - cw * 0.08 + g, Y(ll) + 12 + g)
                pulse = 0.5 + 0.5 * math.sin(t * 6)
                cv.drawRoundRect(r, 14, 14, P(LIME, (0.25 + 0.2 * pulse) * a, stroke=14, blur=9))
                cv.drawRoundRect(r, 14, 14, P(LIME, a, stroke=4.5))
                fb = font(30)
                lw = fb.measureText(bx["label"]) + 36
                cx = clamp(r.centerX(), x0 + lw / 2 + 6, x1 - lw / 2 - 6)
                chip(cv, bx["label"], cx, r.top() - 38, fb, INK, LIME, a, "c")

        if "arrow" in sc:
            ar = sc["arrow"]
            dur = self.ends[self.S.index(st)] - self.starts[self.S.index(st)]
            a = clamp((u - st["arrow_at"]) * dur / 0.35) if st["arrow_at"] > 0 else 1.0
            if a > 0:
                i = int(ch.idx(ar["i"]))
                up = ar["dir"] == "up"
                hx = GREEN if up else RED
                px = X(i) + cw / 2
                sgn = 1 if up else -1
                bob = 8 * math.sin(t * 5)
                tip = Y(C[i]["o"]) + sgn * (46 + bob + (1 - back(a)) * 60)
                hw, hl, sw, sl = 44, 50, 18, 62
                path = skia.Path()
                path.moveTo(px, tip)
                path.lineTo(px - hw, tip + sgn * hl)
                path.lineTo(px - sw, tip + sgn * hl)
                path.lineTo(px - sw, tip + sgn * (hl + sl))
                path.lineTo(px + sw, tip + sgn * (hl + sl))
                path.lineTo(px + sw, tip + sgn * hl)
                path.lineTo(px + hw, tip + sgn * hl)
                path.close()
                cv.drawPath(path, P(hx, 0.55 * a, blur=16))
                cv.drawPath(path, P(hx, a))
                cv.drawPath(path, P(WHITE, 0.9 * a, stroke=3))
                chip(cv, "ВВЕРХ" if up else "ВНИЗ", px, tip + sgn * (hl + sl + 34), font(28), WHITE, hx, a, "c", pad=16)

        # текущая цена
        if last:
            i, c = last
            hx = GREEN if c["c"] >= c["o"] else RED
            yy = clamp(Y(c["c"]), y0 - 20, y1 + 20)
            cv.drawLine(X(i) + cw, yy, x1, yy, P(hx, 0.7, stroke=2, dash=(6, 8)))
            r = skia.Rect.MakeLTRB(x1 + 4, yy - 17, PX1 - 8, yy + 17)
            cv.drawRoundRect(r, 8, 8, P(hx))
            text(cv, f"{ch.price(c['c']):.4f}", PX1 - 14, yy + 7, font(20), INK, 1, "r")

        # шапка панели
        blink = 0.55 + 0.45 * math.sin(t * 4)
        cv.drawCircle(PX0 + 40, PY0 + 46, 8, P(GREEN, blink))
        w = text(cv, self.pair, PX0 + 60, PY0 + 58, font(32), WHITE)
        text(cv, "· " + self.tf, PX0 + 72 + w, PY0 + 58, font(30, False), GRAY)

        if "timer" in sc:
            self._timer_ring(cv, st, sc["timer"], n, u, x1, y0, y1)

    def _timer_chart(self, cv, st, tm, n, X, Y, cw, u):
        ch = st["ch"]
        i, N = int(ch.idx(tm["i"])), tm["n"]
        a = ease((u - st["timer_at"]) / 0.08) if st["timer_at"] > 0 else 1.0
        if a <= 0:
            return
        entry = ch.c[i]["o"]
        xs, xe, ye = X(i), X(i + N), Y(entry)
        if n > i:
            k = min(len(ch.c) - 1, int(n))
            c = ch.c[k] if k + 1 <= n else partial(ch.c[k], n - k)
            cur = ch.c[i + N - 1]["c"] if n >= i + N else c["c"]
            good = (cur > entry) == (tm["dir"] == "up")
            xn = min(xe, X(min(n, i + N)))
            cv.drawRect(skia.Rect.MakeLTRB(xs, min(ye, Y(cur)), xn, max(ye, Y(cur))),
                        P(GREEN if good else RED, 0.16 * a))
        cv.drawLine(xs, ye, xe, ye, P(WHITE, 0.9 * a, stroke=3, dash=(12, 10)))
        cv.drawLine(xe, PY0 + 90, xe, PY1 - 40, P(LIME, 0.9 * a, stroke=3, dash=(12, 10)))
        cv.drawCircle(xs, ye, 9, P(WHITE, a))

    def _timer_ring(self, cv, st, tm, n, u, x1, y0, y1):
        ch = st["ch"]
        i, N = int(ch.idx(tm["i"])), tm["n"]
        a = ease((u - st["timer_at"]) / 0.08) if st["timer_at"] > 0 else 1.0
        if a <= 0:
            return
        p = clamp((n - i) / N)
        up = tm["dir"] == "up"
        R = 84
        cx, cy = x1 - R - 26, (y1 - R - 4) if up else (y0 + R + 46)
        cv.drawCircle(cx, cy, R + 18, P("#060A14", 0.88 * a))
        cv.drawCircle(cx, cy, R, P("#FFFFFF", 0.14 * a, stroke=13))
        oval = skia.Rect.MakeLTRB(cx - R, cy - R, cx + R, cy + R)
        if p < 1:
            cv.drawArc(oval, -90, 360 * (1 - p), False, P(LIME, 0.4 * a, stroke=20, blur=8))
            cv.drawArc(oval, -90, 360 * (1 - p), False, P(LIME, a, stroke=13))
            left = int(math.ceil(N * 60 * (1 - p)))
            text(cv, f"{left // 60}:{left % 60:02d}", cx, cy + 18, font(52), WHITE, a, "c")
        else:
            cv.drawCircle(cx, cy, R, P(LIME, a, stroke=13))
            path = skia.Path()
            path.moveTo(cx - 34, cy + 2)
            path.lineTo(cx - 10, cy + 28)
            path.lineTo(cx + 38, cy - 26)
            cv.drawPath(path, P(LIME, a, stroke=15))
        chip(cv, "ЭКСПИРАЦИЯ", cx, cy - R - 44 if up else cy + R + 46, font(22), INK, LIME, a, "c", pad=14)

    # ---------- карточки ----------
    def _card(self, cv, cd, u, tl):
        cx = (PX0 + PX1) / 2
        items, chips = cd.get("items", []), cd.get("chips", [])
        big, sub = cd.get("big"), cd.get("sub")
        fb = None
        if big:
            size = 170
            while font(size).measureText(big) > 880 and size > 60:
                size -= 6
            fb = font(size)
        hs = []
        if big:
            hs.append(fb.getSize() * 0.95)
        if sub:
            hs.append(64)
        if chips:
            hs.append(92 * len(chips))
        if items:
            hs.append(88 * len(items) + 16)
        y = (PY0 + PY1) / 2 - sum(hs) / 2
        if big:
            s = 0.85 + 0.15 * back(tl / 0.35)
            cv.save()
            cv.translate(cx, y + fb.getSize() * 0.78)
            cv.scale(s, s)
            text(cv, big, 0, 6, fb, LIME, 0.5, "c")
            cv.drawString(big, -fb.measureText(big) / 2, 0, fb, P(LIME, 0.5, blur=22))
            text(cv, big, 0, 0, fb, WHITE, 1, "c")
            cv.restore()
            y += fb.getSize() * 0.95
        if sub:
            text(cv, sub, cx, y + 42, font(40, False), GRAY, ease((tl - 0.1) / 0.3), "c")
            y += 64
        for k, c in enumerate(chips):
            a = ease((tl - 0.3 - 0.25 * k) / 0.3)
            chip(cv, c, cx, y + 50 + (1 - a) * 20, font(36), WHITE, "#182238", a, "c", pad=30, border=LIME)
            y += 92
        if items:
            y += 16
            fi = font(40, False)
            wmax = max(fi.measureText(s) for s in items) + 84
            xl = cx - wmax / 2
            fr = cd.get("from", 0.05)
            for k, s in enumerate(items):
                a = ease((u - fr - k * (0.86 - fr) / len(items)) / 0.06)
                yy = y + 44 + 88 * k
                ox = (1 - a) * 40
                hx = LIME if cd.get("icon", "check") == "check" else YELLOW
                cv.drawCircle(xl + 28 + ox, yy, 28, P(hx, a))
                if cd.get("icon", "check") == "check":
                    path = skia.Path()
                    path.moveTo(xl + 15 + ox, yy + 1)
                    path.lineTo(xl + 25 + ox, yy + 11)
                    path.lineTo(xl + 42 + ox, yy - 10)
                    cv.drawPath(path, P(INK, a, stroke=6))
                else:
                    cv.drawRoundRect(skia.Rect.MakeXYWH(xl + 17 + ox, yy - 12, 8, 24), 2, 2, P(INK, a))
                    cv.drawRoundRect(skia.Rect.MakeXYWH(xl + 31 + ox, yy - 12, 8, 24), 2, 2, P(INK, a))
                text(cv, s, xl + 78 + ox, yy + 14, fi, WHITE, a)

    # ---------- субтитры ----------
    def _subtitles(self, cv, t):
        while self.pi + 1 < len(self.phr) and t >= self.phr[self.pi + 1]["t0"]:
            self.pi += 1
        ph = self.phr[self.pi]
        if not (ph["t0"] <= t <= ph["t1"]):
            return
        if self.pi not in self._subs:
            ws = [w["text"] for w in ph["words"]]
            for size in (84, 76, 68, 60, 52, 46):
                f = font(size)
                sp = f.getSize() * 0.30
                wd = [f.measureText(w) for w in ws]
                if sum(wd) + sp * (len(ws) - 1) <= 950:
                    lines = [list(range(len(ws)))]
                    break
                best = None
                for cut in range(1, len(ws)):
                    a = sum(wd[:cut]) + sp * (cut - 1)
                    b = sum(wd[cut:]) + sp * (len(ws) - cut - 1)
                    if max(a, b) <= 950 and (best is None or max(a, b) < best[0]):
                        best = (max(a, b), cut)
                if best:
                    lines = [list(range(best[1])), list(range(best[1], len(ws)))]
                    break
            else:
                lines = [list(range(len(ws)))]
            pos, lh = {}, f.getSize() * 1.2
            y = 1560 - lh * (len(lines) - 1) / 2
            for ln in lines:
                lw = sum(wd[k] for k in ln) + sp * (len(ln) - 1)
                x = W / 2 - lw / 2
                for k in ln:
                    pos[k] = (x, y, wd[k])
                    x += wd[k] + sp
                y += lh
            self._subs[self.pi] = (f, pos)
        f, pos = self._subs[self.pi]
        pop = 0.92 + 0.08 * back((t - ph["t0"]) / 0.12)
        cv.save()
        cv.translate(W / 2, 1560)
        cv.scale(pop, pop)
        cv.translate(-W / 2, -1560)
        act = None
        for k, w in enumerate(ph["words"]):
            if t >= w["t0"]:
                act = k
        for layer in (0, 1):
            for k, w in enumerate(ph["words"]):
                x, y, ww = pos[k]
                on = k == act
                s = 1 + 0.05 * back((t - w["t0"]) / 0.12) if on else 1.0
                cv.save()
                cv.translate(x + ww / 2, y - f.getSize() * 0.3)
                cv.scale(s, s)
                dx, dy = -ww / 2, f.getSize() * 0.3
                if layer == 0:
                    cv.drawString(w["text"], dx, dy + 5, f, P("#000000", 0.55, stroke=18, blur=5))
                    cv.drawString(w["text"], dx, dy, f, P("#05070D", 1, stroke=13))
                else:
                    if on:
                        cv.drawString(w["text"], dx, dy, f, P(LIME, 0.55, blur=12))
                    cv.drawString(w["text"], dx, dy, f, P(LIME if on else WHITE))
                cv.restore()
        cv.restore()


def render(sc, starts, words, total, audio, out, env=None, preview=None):
    """preview=[t, ...] — сохранить отдельные кадры в PNG вместо видео (для проверки)."""
    R = Renderer(sc, starts, words, total, env)
    surf = skia.Surface(W, H)
    cv = surf.getCanvas()
    if preview:
        want = sorted(preview)
        for f in range(int(total * FPS)):
            t = f / FPS
            R.frame(cv, t)
            if want and t >= want[0]:
                surf.makeImageSnapshot().save(out.replace(".mp4", f"_{want.pop(0):06.2f}.png"), skia.kPNG)
            if not want:
                break
        return
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-i", audio, "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nfr = int(total * FPS)
    for f in range(nfr):
        R.frame(cv, f / FPS)
        ff.stdin.write(surf.toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
        if f % 1200 == 0:
            print(f"   кадры: {f}/{nfr}", flush=True)
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError("ffmpeg завершился с ошибкой")

"""Мультяшный герой: парень в худи. Говорит под голос, моргает, меняет эмоции и жесты."""
import math

import skia

FPS = 60
CX, SH_Y, HEAD_Y = 430, 1420, 1215          # центр героя, линия плеч, центр головы
SKIN, SKIN_D, HAIR, HOOD, HOOD_D, LINE = "#F4C7A1", "#E0A57E", "#1A1B2B", "#7C4DFF", "#5B33D6", "#0B0D18"

FACES = {   # бровь: подъём, наклон; глаза; улыбка; минимальное открытие рта; взгляд; наклон головы
    "smile":   dict(br=4, ba=0, eye=1.0, sm=0.9, mo=0.0, px=0, py=0, tilt=0),
    "calm":    dict(br=0, ba=0, eye=0.9, sm=0.6, mo=0.0, px=0, py=0, tilt=-2),
    "shock":   dict(br=24, ba=6, eye=1.4, sm=-0.3, mo=0.75, px=6, py=-10, tilt=0),
    "wow":     dict(br=18, ba=0, eye=1.25, sm=1.0, mo=0.4, px=6, py=-8, tilt=3),
    "think":   dict(br=10, ba=10, eye=0.95, sm=0.1, mo=0.0, px=10, py=-12, tilt=7),
    "smirk":   dict(br=8, ba=-8, eye=0.85, sm=0.7, mo=0.0, px=0, py=0, tilt=-5),
    "serious": dict(br=-4, ba=-12, eye=0.95, sm=-0.1, mo=0.0, px=0, py=0, tilt=0),
    "look":    dict(br=8, ba=0, eye=1.05, sm=0.6, mo=0.0, px=9, py=-13, tilt=4),
}
POSES = {   # куда тянутся кисти (лx, лy, пx, пy) относительно центра героя + вид правой кисти
    "idle":     (-300, 1830, 300, 1830, "fist"),
    "point":    (-300, 1830, 330, 1100, "point"),
    "think":    (-300, 1830, 78, 1362, "fist"),
    "facepalm": (-300, 1830, 12, 1196, "palm"),
    "stop":     (-300, 1830, 330, 1270, "palm"),
    "thumb":    (-300, 1830, 320, 1260, "thumb"),
    "cheer":    (-310, 1120, 320, 1100, "fist"),
    "press":    (-300, 1830, 300, 1330, "point"),
}


def _c(hx, a=1.0):
    hx = hx.lstrip("#")
    return skia.Color(int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), int(255 * max(0.0, min(1.0, a))))


def _p(hx, a=1.0, stroke=None, blur=None):
    p = skia.Paint(AntiAlias=True, Color=_c(hx, a))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeJoin(skia.Paint.kRound_Join)
        p.setStrokeCap(skia.Paint.kRound_Cap)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def _both(cv, path, fill, lw=7):
    cv.drawPath(path, _p(fill))
    cv.drawPath(path, _p(LINE, 1, stroke=lw))


class Hero:
    def __init__(self, envelope):
        self.env = envelope                 # громкость голоса по кадрам, 0..1
        self.s = dict(FACES["smile"])
        self.h = list(POSES["idle"][:4])
        self.hand = "fist"
        self.mouth = 0.0
        self.bubble = (None, 0.0)

    def step(self, f, spec, tl):
        face = FACES[spec.get("face", "smile")]
        pose = POSES[spec.get("pose", "idle")]
        k = 1 - math.exp(-11.0 / FPS)
        for key, v in face.items():
            self.s[key] += (v - self.s[key]) * k
        kp = 1 - math.exp(-9.0 / FPS)
        for i in range(4):
            self.h[i] += (pose[i] - self.h[i]) * kp
        self.hand = pose[4]
        e = self.env[min(f, len(self.env) - 1)] if len(self.env) else 0.0
        self.mouth += (e - self.mouth) * (0.55 if e > self.mouth else 0.3)
        self.bubble = (spec.get("bubble"), tl)

    # ---------- рисование ----------
    def _arm(self, cv, sx, sy, hx, hy, side):
        L = 200.0
        dx, dy = hx - sx, hy - sy
        d = max(1.0, math.hypot(dx, dy))
        if d > 2 * L - 4:
            dx, dy = dx / d * (2 * L - 4), dy / d * (2 * L - 4)
            d = 2 * L - 4
            hx, hy = sx + dx, sy + dy
        hgt = math.sqrt(max(0.0, L * L - d * d / 4))
        mx, my = sx + dx / 2, sy + dy / 2
        nx, ny = -dy / d * side, dx / d * side
        if nx * side < 0:                      # локоть всегда смотрит наружу от тела
            nx, ny = -nx, -ny
        ex, ey = mx + nx * hgt, my + ny * hgt
        path = skia.Path()
        path.moveTo(sx, sy)
        path.lineTo(ex, ey)
        path.lineTo(hx, hy)
        cv.drawPath(path, _p(LINE, 1, stroke=104))
        cv.drawPath(path, _p(HOOD, 1, stroke=90))
        return hx, hy, math.atan2(hy - ey, hx - ex)

    def _hand(self, cv, x, y, kind):
        def finger(ax, ay, bx, by, w=30):
            cv.drawLine(ax, ay, bx, by, _p(LINE, 1, stroke=w + 12))
            cv.drawLine(ax, ay, bx, by, _p(SKIN, 1, stroke=w))
        if kind == "point":
            finger(x + 6, y - 20, x + 14, y - 100)
        elif kind == "thumb":
            finger(x - 8, y - 20, x - 14, y - 92, 32)
        elif kind == "palm":
            for k in (-33, -11, 11, 33):
                finger(x + k, y - 20, x + k * 1.25, y - 84, 20)
        r = 56 if kind == "palm" else 50
        cv.drawCircle(x, y, r, _p(SKIN))
        cv.drawCircle(x, y, r, _p(LINE, 1, stroke=7))
        if kind in ("fist", "thumb", "point"):
            for k in (-18, 4, 26):
                cv.drawLine(x + k, y - 6, x + k, y + 20, _p(SKIN_D, 1, stroke=5))

    def draw(self, cv, t):
        s = self.s
        e = self.mouth
        bob = -5 * e + 3 * math.sin(t * 1.7)
        cv.drawOval(skia.Rect.MakeXYWH(CX - 330, 1100, 660, 900), _p("#7C4DFF", 0.16, blur=70))
        # туловище
        b = skia.Path()
        yb = SH_Y + 3 * math.sin(t * 1.7)
        b.moveTo(CX - 300, 1940)
        b.lineTo(CX - 300, yb + 130)
        b.quadTo(CX - 296, yb + 8, CX - 170, yb - 12)
        b.lineTo(CX + 170, yb - 12)
        b.quadTo(CX + 296, yb + 8, CX + 300, yb + 130)
        b.lineTo(CX + 300, 1940)
        b.close()
        _both(cv, b, HOOD)
        hood = skia.Path()                                   # капюшон за шеей
        hood.moveTo(CX - 150, yb + 6)
        hood.quadTo(CX, yb - 96, CX + 150, yb + 6)
        hood.quadTo(CX, yb + 96, CX - 150, yb + 6)
        _both(cv, hood, HOOD_D)
        cv.drawRoundRect(skia.Rect.MakeXYWH(CX - 56, HEAD_Y + 96, 112, 120), 30, 30, _p(SKIN_D))
        cv.drawRoundRect(skia.Rect.MakeXYWH(CX - 56, HEAD_Y + 96, 112, 120), 30, 30, _p(LINE, 1, stroke=7))
        for sgn in (-1, 1):                                  # шнурки
            cv.drawLine(CX + sgn * 52, yb + 62, CX + sgn * 58, yb + 190, _p("#FFFFFF", 0.95, stroke=9))
            cv.drawCircle(CX + sgn * 58, yb + 196, 9, _p("#C8FF2E"))
        # голова
        cv.save()
        cv.translate(CX, HEAD_Y + 130)
        cv.rotate(s["tilt"] + 1.6 * math.sin(t * 1.3) + 2.5 * e * math.sin(t * 8.5))
        cv.translate(-CX, -(HEAD_Y + 130) + bob)
        hy = HEAD_Y
        for sgn in (-1, 1):
            cv.drawCircle(CX + sgn * 132, hy + 14, 30, _p(SKIN))
            cv.drawCircle(CX + sgn * 132, hy + 14, 30, _p(LINE, 1, stroke=7))
        head = skia.Path()
        head.addRoundRect(skia.Rect.MakeLTRB(CX - 132, hy - 150, CX + 132, hy + 146), 122, 128)
        _both(cv, head, SKIN)
        for sgn in (-1, 1):
            cv.drawCircle(CX + sgn * 88, hy + 62, 26, _p("#FF7A7A", 0.22, blur=8))
        hair = skia.Path()                                    # смелая чёлка
        hair.moveTo(CX - 140, hy - 20)
        hair.cubicTo(CX - 172, hy - 190, CX - 40, hy - 214, CX + 10, hy - 186)
        hair.cubicTo(CX + 70, hy - 236, CX + 184, hy - 176, CX + 140, hy - 16)
        hair.cubicTo(CX + 132, hy - 78, CX + 112, hy - 104, CX + 86, hy - 112)
        hair.cubicTo(CX + 20, hy - 82, CX - 60, hy - 86, CX - 100, hy - 108)
        hair.cubicTo(CX - 124, hy - 86, CX - 134, hy - 56, CX - 140, hy - 20)
        hair.close()
        _both(cv, hair, HAIR)
        # глаза
        blink = 1.0
        ph = (t % 3.7)
        if ph < 0.13:
            blink = abs(ph - 0.065) / 0.065
        eo = s["eye"] * blink
        for sgn in (-1, 1):
            ex, ey = CX + sgn * 54, hy + 6
            ry = max(3.0, 36 * eo)
            eye = skia.Rect.MakeLTRB(ex - 32, ey - ry, ex + 32, ey + ry)
            cv.drawOval(eye, _p("#FFFFFF"))
            cv.drawOval(eye, _p(LINE, 1, stroke=6))
            if eo > 0.3:
                cv.save()
                cv.clipRect(eye)
                cv.drawCircle(ex + s["px"], ey + s["py"], 17, _p("#2B1B12"))
                cv.drawCircle(ex + s["px"] + 6, ey + s["py"] - 6, 5.5, _p("#FFFFFF"))
                cv.restore()
            cv.save()                                          # брови
            cv.translate(ex, ey - 56 - s["br"])
            cv.rotate(-sgn * s["ba"])
            cv.drawLine(-32, 0, 32, 0, _p(HAIR, 1, stroke=15))
            cv.restore()
        cv.drawArc(skia.Rect.MakeXYWH(CX - 16, hy + 26, 32, 30), 20, 140, False, _p(SKIN_D, 1, stroke=7))
        # рот
        o = max(s["mo"], min(1.0, e * 1.25))
        sm = s["sm"]
        ym, hw = hy + 86, 44 + 10 * max(0, sm) - 14 * s["mo"]
        m = skia.Path()
        if o < 0.1:
            m.moveTo(CX - hw, ym - 10 * sm)
            m.quadTo(CX, ym + 24 * sm, CX + hw, ym - 10 * sm)
            cv.drawPath(m, _p(LINE, 1, stroke=9))
        else:
            hgt = 12 + 50 * o
            m.moveTo(CX - hw, ym - 8 * sm)
            m.quadTo(CX, ym + 4 - 10 * s["mo"] * 3, CX + hw, ym - 8 * sm)
            m.quadTo(CX + hw * 0.7, ym + hgt * 1.5, CX, ym + hgt * 1.5)
            m.quadTo(CX - hw * 0.7, ym + hgt * 1.5, CX - hw, ym - 8 * sm)
            m.close()
            cv.drawPath(m, _p("#5A1226"))
            cv.save()
            cv.clipPath(m, True)
            cv.drawRect(skia.Rect.MakeLTRB(CX - hw, ym - 14, CX + hw, ym + 9), _p("#FFFFFF"))
            cv.drawOval(skia.Rect.MakeXYWH(CX - 26, ym + hgt * 0.95, 52, 44), _p("#FF6B81"))
            cv.restore()
            cv.drawPath(m, _p(LINE, 1, stroke=7))
        cv.restore()
        # руки
        for sgn, hx, hy2, kind in ((-1, self.h[0], self.h[1], "fist"), (1, self.h[2], self.h[3], self.hand)):
            sx, sy = CX + sgn * 228, yb + 78
            wob = 6 * math.sin(t * 6 + sgn) if hy2 < 1500 else 0
            x, y, _ = self._arm(cv, sx, sy, CX + hx, hy2 + wob, sgn)
            self._hand(cv, x, y, kind)
        # реплика-облачко
        txt, tl = self.bubble
        if txt:
            a = max(0.0, min(1.0, tl / 0.18))
            sc = 0.6 + 0.4 * (1 + 2.7 * (a - 1) ** 3 + 1.7 * (a - 1) ** 2)
            return txt, sc, a
        return None

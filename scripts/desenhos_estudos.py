"""Uma cena por ficha. O número é o da ficha em assets/estudos.json."""

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from desenhar_estudos import (
    AMBER, Art, BLUE, BROWN, GREEN, GREY, H, ORANGE, PALE, PURPLE, RED, ROSE, TEAL, W, XX, YY, curve, mix, noise, tone,
)

CARDS = {}


def card(*numbers):
    def keep(fn):
        for n in numbers:
            CARDS[n] = (lambda: fn()) if len(numbers) == 1 else (lambda n=n: fn(n))
        return fn
    return keep


def stage(y=540):
    a = Art()
    a.floor(y)
    return a


def strip(action, times, yaw=90, chibi=0.35, size=440, foot=530, gap=None, **k):
    a = stage(foot - 8)
    gap = gap or W / len(times)
    spots = [a.man(action, t, W / 2 + (n - (len(times) - 1) / 2) * gap, foot, size, yaw, chibi, **k) for n, t in enumerate(times)]
    return a, spots


# ---------------------------------------------------------------- luz e cor
@card(1)
def _():
    a = stage(470)
    a.ball(300, 300, 185, color=(196, 196, 200))
    for n, v in enumerate((232, 176, 112, 58)):
        a.rect(620, 105 + n * 100, 1010, 195 + n * 100, (v, v, v + 2), 8)
    for (x, y), n in zip([(215, 215), (300, 320), (390, 390), (420, 484)], range(4)):
        a.line([(x, y), (620, 150 + n * 100)], AMBER, 3)
        a.dot(x, y, 9)
    return a


@card(33)
def _():
    a = Art()
    a.gradient((92, 96, 104), (60, 63, 70))
    a.d.polygon([(330, 500), (560, 470), (1010, 560), (690, 590)], (34, 36, 42))
    a.box(330, 210, 560, 500, (196, 160, 120), 6, bevel=30)
    a.ball(860, 430, 95, color=(170, 178, 190))
    a.arrow((120, 80), (270, 180))
    a.dot(105, 68, 26)
    return a


@card(34)
def _():
    a = stage(430)
    a.ball(270, 330, 150, color=(196, 150, 120), ground=False)
    a.mark(270, 90, False)
    a.ball(820, 330, 150, color=(196, 150, 120))
    a.shadow(820, 484, 80, 10, 255, 5)
    a.mark(820, 90, True)
    return a


@card(35)
def _():
    a = stage(470)
    for x, warm in ((290, True), (830, False)):
        light, dark = ((255, 214, 150), (70, 74, 128)) if warm else ((176, 212, 255), (124, 76, 62))
        u, v = (XX - x) / 175, (YY - 295) / 175
        q = u * u + v * v
        z = np.sqrt(np.clip(1 - q, 0, 1))
        s = np.clip((-0.55 * u - 0.62 * v + 0.56 * z), 0, 1)[..., None]
        a.shadow(x + 50, 470, 180, 34, 170, 14)
        arr = np.array(a.im, float)
        out = np.array(dark) * (1 - s) + np.array(light) * s
        arr = np.where((q < 1)[..., None], out, arr)
        a.im = Image.fromarray(arr.astype(np.uint8))
        a.dot(x - 215, 80, 32, light)
    return a


@card(36)
def _():
    a = Art()
    a.gradient((54, 58, 66), (44, 47, 54))
    a.d.rectangle((0, 440, 560, H), (84, 150, 78))
    a.d.rectangle((560, 440, W, H), (206, 128, 70))
    for x, c in ((290, (84, 170, 78)), (830, (230, 130, 60))):
        a.ball(x, 300, 160, color=(206, 204, 200))
        u, v = (XX - x) / 160, (YY - 300) / 160
        q = u * u + v * v
        k = (np.clip(v * 1.2 + u * 0.25 - 0.35, 0, 1) * (q < 0.985) * 0.75)[..., None]
        arr = np.array(a.im, float)
        a.im = Image.fromarray((arr * (1 - k) + np.array(c) * k).astype(np.uint8))
    return a


@card(37)
def _():
    a = Art()
    a.gradient((250, 190, 110), (150, 78, 74))
    a.glow(620, 220, 420, (255, 236, 180), 0.9)
    a.floor(520, (58, 34, 44))
    a.man("Idle_Torch_Loop", 0, 556, 540, 510, 45, 0.45, tint=(255, 232, 176))
    a.man("Idle_Torch_Loop", 0, 564, 543, 508, 45, 0.45, tint=(52, 34, 52))
    return a


@card(38)
def _():
    a = Art()
    a.land(((14, 20, 44), (44, 62, 98)), (50, 66, 100), (14, 20, 34), (880, 120, 40, (226, 232, 246)), trees=True)
    a.house(330, 520, 250, (74, 78, 104), (54, 44, 74))
    a.glow(330, 450, 240, (255, 176, 80), 0.75)
    a.man("Walk_Loop", 0, 640, 548, 210, 90, 0.4)
    return a


@card(39)
def _():
    a = Art()
    for r, c in enumerate(((198, 92, 78), (92, 154, 108), (86, 128, 196), (214, 170, 96))):
        for n, k in enumerate((-1, -0.55, 0, 0.45, 0.9)):
            a.rect(120 + n * 180, 60 + r * 125, 290 + n * 180, 165 + r * 125, tone(c, k), 10)
    return a


@card(40)
def _():
    a = Art()
    r = np.random.default_rng(2)
    for y in range(6):
        for x in range(11):
            c = mix((70, 84, 98), (96, 108, 116), r.random())
            a.dot(85 + x * 95, 62 + y * 95, 32, RED if (x, y) == (7, 2) else c)
    a.ring(85 + 7 * 95, 62 + 190, 48, AMBER, 6)
    return a


@card(41)
def _():
    a = Art()
    a.land(((176, 190, 200), (222, 224, 220)), (202, 210, 212), (34, 56, 58), None, 6, seed=11)
    return a


@card(42)
def _():
    a = Art((16, 18, 26))
    a.floor(500, (26, 28, 38))
    a.glow(560, 260, 420, (70, 190, 220), 0.8)
    a.shape([(560, 90), (640, 230), (600, 420), (520, 420), (480, 230)], (90, 214, 236), False, bevel=60)
    a.shape([(560, 140), (596, 240), (560, 380), (524, 240)], (226, 252, 255), False, line=0, bevel=90)
    a.box(420, 420, 700, 520, (84, 92, 116), 10, bevel=24)
    a.glow(560, 430, 200, (80, 200, 230), 0.4)
    return a


@card(177)
def _():
    from savepoint.animacao import boneco
    a = Art()
    im0 = None
    for n, (light, bg, c) in enumerate((((0, -1, .3), (86, 106, 122), (226, 222, 210)), ((-1, 0, .25), (58, 44, 52), (238, 190, 140)), ((0, 1, .3), (26, 22, 34), (170, 206, 120)), ((0, -.3, -1), (150, 104, 82), (255, 226, 170)))):
        x = n * 280
        a.rect(x, 0, x + 276, H, bg)
        a.ball(x + 138, 300, 104, color=c, light=light, ground=False, amb=0.05)
        v = np.array(light[:2]) * 175
        if n < 3:
            a.arrow((x + 138 + v[0] * .72, 300 + v[1] * 1.15), (x + 138 + v[0] * .62 , 300 + v[1] * .8), AMBER, 6)
        else:
            a.ring(x + 138, 300, 108, (255, 238, 196), 8)
    return a


@card(178)
def _():
    a = stage(480)
    for x, c in ((210, (244, 204, 178)), (560, (198, 138, 100)), (910, (112, 70, 54))):
        a.ball(x, 300, 145, "pele", c)
    return a


# ---------------------------------------------------------------- personagens
@card(2)
def _():
    a = Art((226, 222, 210))
    ink = (34, 34, 42)
    a.man("Sword_Idle", 0, 230, 550, 500, 60, 0.0, tint=ink)
    a.shape([(296, 300), (322, 312), (452, 60), (432, 50)], ink, False, line=0, steps=(0, 0, 0, 0))
    a.man("Spell_Simple_Idle_Loop", 0, 570, 550, 420, 70, 1.0, tint=ink)
    a.d.polygon([(500, 220), (570, 60), (650, 215)], ink)
    a.man("Punch_Enter", 0, 900, 550, 520, 70, 0.6, tint=ink)
    a.d.ellipse((770, 180, 900, 330), ink)
    return a


@card(53, 54, 163)
def _(n):
    a = stage(530)
    for x, yaw in ((210, 0), (560, 90 if n != 163 else 45), (910, 180 if n != 163 else 135)):
        a.man("Idle_Loop", 0, x, 535, 480, yaw, 0.55)
    for y in (108, 250, 372, 520):
        a.line([(60, y), (1060, y)], (*AMBER, 130), 3, dash=14)
    return a


def head(a, x, y, s, skin=(240, 200, 172), hair=(92, 62, 52), eyes=1.0, mouth=0, look=0.0, brow=0, cut=True):
    """Cabeça esquemática de frente para diagramas de rosto."""
    if cut:
        a.shape([(x - s * .62, y - s * .1), (x - s * .5, y - s * .62), (x, y - s * .84), (x + s * .5, y - s * .62), (x + s * .62, y - s * .1), (x + s * .5, y + s * .42), (x - s * .5, y + s * .42)], hair, bevel=s * .4)
    a.shape([(x - s * .5, y - s * .2), (x - s * .36, y - s * .58), (x, y - s * .66), (x + s * .36, y - s * .58), (x + s * .5, y - s * .2), (x + s * .42, y + s * .26), (x + s * .12, y + s * .56), (x - s * .12, y + s * .56), (x - s * .42, y + s * .26)], skin, bevel=s * .5, line=5)
    d = a.d
    for k in (-1, 1):
        ex, ey = x + k * s * .24, y + s * .06
        h = s * .15 * eyes
        if eyes > .15:
            d.ellipse((ex - s * .12, ey - h, ex + s * .12, ey + h), (250, 250, 248))
            d.ellipse((ex - s * .075 + look * s * .05, ey - h * .95, ex + s * .075 + look * s * .05, ey + h * .95), (62, 104, 150))
            d.ellipse((ex - s * .03 + look * s * .05, ey - h * .4, ex + s * .03 + look * s * .05, ey + h * .5), (20, 24, 36))
            d.ellipse((ex - s * .06, ey - h * .7, ex - s * .015, ey - h * .25), (255, 255, 255))
        yy = ey - h
        a.line([(ex - s * .14, yy + s * .035), (ex, yy - s * .01), (ex + s * .14, yy + s * .035)], (40, 28, 34), max(3, int(s * .035)), True)
        b = ey - s * .26
        a.line([(ex - k * s * .12, b + brow * s * .07), (ex + k * s * .13, b - brow * s * .05)], tone(hair, -.4), max(3, int(s * .03)))
    a.line([(x - s * .02, y + s * .24), (x + s * .02, y + s * .25)], tone(skin, -.4), max(2, int(s * .02)))
    m = y + s * .38
    if mouth == 2:
        d.ellipse((x - s * .08, m - s * .05, x + s * .08, m + s * .09), (120, 44, 50))
    else:
        a.line([(x - s * .11, m - mouth * s * .035), (x, m + mouth * s * .03), (x + s * .11, m - mouth * s * .035)], (128, 60, 58), max(3, int(s * .025)), True)


def hairdo(a, x, y, s, color=ROSE, level=3):
    a.shape([(x - s * .58, y + s * .1), (x - s * .6, y - s * .45), (x, y - s * .9), (x + s * .6, y - s * .45), (x + s * .58, y + s * .1), (x + s * .3, y - s * .3), (x, y - s * .38), (x - s * .3, y - s * .3)], color, bevel=s * .35, steps=(0, 0, 0, 0) if level == 1 else (-.75, -.3, 0, .42))
    if level > 1:
        for dx, l, w in ((-.52, .55, .13), (-.3, .28, .11), (-.08, .2, .09), (.16, .34, .12), (.4, .22, .1), (.55, .6, .12)):
            top = (x + dx * s * .5, y - s * .72)
            a.shape([top, (x + (dx - w) * s, y - s * .35), (x + (dx + .02) * s, y + (l - .28) * s), (x + (dx + w) * s, y - s * .35)], color, bevel=s * .12, line=4)
    if level > 2:
        for dx in (-.62, .64):
            a.line([(x + dx * s * .7, y - s * .5), (x + dx * s * 1.1, y - s * .2), (x + dx * s * .98, y + s * .1)], tone(color, -.4), 4, True)


@card(55)
def _():
    a = Art()
    for n, x in enumerate((200, 560, 920)):
        head(a, x, 330, 270, hair=tone(ROSE, -.5), cut=n == 2)
        if n == 0:
            a.ring(x, 235, 150, AMBER, 4)
        hairdo(a, x, 310, 290, ROSE, n + 1) if n else a.line([(x - 165, 300), (x - 140, 130), (x, 60), (x + 140, 130), (x + 165, 300)], AMBER, 5, True)
    return a


@card(60, 21)
def _(n):
    a = Art()
    sets = [(1, 1, 0), (.55, -1, -1), (1.25, 2, 0), (.1, 1, 0)]
    if n == 60:
        head(a, 300, 320, 420, hair=(70, 60, 92))
        small = a.im.crop((60, 0, 540, H))
        for k, x, y in ((130, 680, 120), (64, 860, 150), (32, 960, 166)):
            t = small.resize((k * 48 // 60, k)).resize((k * 48 // 60 * 2, k * 2), Image.Resampling.NEAREST)
            a.im.paste(t, (x - 40, y))
        a.arrow((640, 480), (980, 480))
        return a
    for (e, m, b), x in zip(sets, (150, 423, 697, 970)):
        head(a, x, 320, 220, eyes=e, mouth=m, brow=b, hair=(70, 60, 92))
    return a


@card(56, 180)
def _(n):
    a = Art()
    c = (112, 128, 176)
    if n == 56:
        a.shape([(300, 90), (820, 90), (900, 540), (220, 540)], c, False, bevel=60)
        for (x, y), ends in {(340, 105): [(300, 500), (390, 520), (480, 470)], (780, 105): [(820, 500), (730, 520), (640, 470)]}.items():
            for ex, ey in ends:
                a.shape([(x - 5, y), (x + 5, y), (ex + 26, ey), (ex - 14, ey)], tone(c, -.4), False, line=0, steps=(0, 0, 0, .2), bevel=20)
        for x in (340, 780):
            a.ring(x, 105, 22)
        return a
    for k in range(3):
        x = 40 + k * 360
        a.box(x, 60, x + 320, 540, c, 14, bevel=26)
    dark = tone(c, -.5)
    for t in range(5):
        a.line([(60, 80), (120 + t * 60, 510)], dark, 9, True)
    for t in range(4):
        y = 170 + t * 90
        a.line([(425, y - 70), (560, y + 30), (695, y - 70)], dark, 9, True)
    for t in range(6):
        y = 120 + t * 68
        a.line([(800, y), (930, y + 38), (1060, y)] if t % 2 else [(800, y + 38), (930, y), (1060, y + 38)], dark, 9)
    return a


@card(57, 138)
def _(n):
    a = stage(540)
    for k, x in enumerate((210, 560, 910)):
        t = k / 3
        w = math.sin(t * 6.28) * 26
        cape = [(x - 6, 215), (x - 60, 260 + w * .3), (x - 118, 340 + w), (x - 168 - k * 6, 430 - w), (x - 120, 470 + w), (x - 50, 420), (x + 6, 330)]
        a.shape(cape, (176, 66, 72), bevel=36)
        a.man("Jog_Fwd_Loop", t, x, 545, 430, 90, 0.4)
        a.line([(x - 6, 215), (x - 62, 275 + w * .3), (x - 118, 360 + w), (x - 160, 445 - w)], AMBER, 4, True, 12)
    return a


@card(58)
def _():
    a = stage(540)
    for x, plate in ((300, False), (800, True)):
        p = a.man("Sword_Idle", 0, x, 545, 520, 35, 0.35, sides=not plate)
        if plate:
            m = (168, 182, 204)
            for k in ("Cotovelo E", "Cotovelo D", "Joelho E", "Joelho D"):
                a.ell(*p[k], 28, 28, m, gloss=.02, bevel=26)
            px, py = p["Peito"]
            a.shape([(px - 78, py + 8), (px + 78, py + 8), (px + 62, py + 100), (px, py + 128), (px - 62, py + 100)], m, bevel=40, gloss=.02)
            for s in (-1, 1):
                a.ell(px + s * 86, py + 14, 44, 36, m, gloss=.02, bevel=32)
        else:
            for k in p:
                a.ring(*p[k], 15, AMBER, 5)
    return a


@card(59)
def _():
    a = stage(540)
    for x, yaw, s in ((210, 0, 1), (560, 90, 0), (910, 180, -1)):
        p = a.man("Idle_Loop", 0, x, 545, 500, yaw, 0.45)
        hx, hy = p["Quadril"]
        if s:
            a.ell(hx + s * 62, hy + 20, 36, 40, (176, 118, 66), bevel=24)
            a.line([(hx - s * 60, hy - 130), (hx + s * 58, hy)], (120, 76, 44), 12)
        else:
            a.ell(hx + 4, hy + 20, 24, 40, (176, 118, 66), bevel=24)
    return a


@card(61)
def _():
    a = stage(540)
    for n, (x, c, ch) in enumerate(((150, (170, 92, 78), .9), (423, (86, 130, 104), .25), (697, (92, 104, 160), .6), (970, (184, 146, 82), 0.0))):
        p = a.man(("Idle_Loop", "Idle_Talking_Loop", "Idle_Torch_Loop", "Crouch_Idle_Loop")[n], 0, x, 545, 470, 35, ch, sides=False)
        hx, hy = p["Cabeça"]
        if n == 0:
            a.shape([(hx - 95, hy + 30), (hx, hy - 60), (hx + 95, hy + 30)], c, bevel=30)
        elif n == 1:
            a.box(hx - 42, hy - 70, hx + 42, hy + 8, c, 8)
            a.box(hx - 72, hy, hx + 72, hy + 18, c, 8, bevel=10)
        elif n == 2:
            a.shape([(hx - 78, hy + 90), (hx - 66, hy - 14), (hx, hy - 40), (hx + 40, hy - 16), (hx - 10, hy + 20), (hx - 34, hy + 110)], c, bevel=30)
        else:
            a.ell(hx, hy + 6, 58, 24, c, bevel=20)
    return a


@card(62)
def _():
    a = stage(580)
    names = (("Cabeça", 150), ("Mão E", 423), ("Quadril", 697))
    p = a.man("Idle_Loop", 0, 930, 560, 520, 30, .5)
    c = ((226, 170, 150), (96, 150, 200), (190, 150, 90))
    a.ell(190, 170, 92, 104, c[0])
    a.box(120, 310, 262, 500, c[1], 30)
    a.tube([(360, 170), (380, 270), (360, 370)], 34, 24, c[1])
    a.tube([(480, 170), (470, 270), (500, 370)], 34, 24, c[1])
    a.tube([(600, 200), (606, 330), (600, 480)], 42, 28, c[2])
    a.tube([(710, 200), (704, 330), (712, 480)], 42, 28, c[2])
    a.arrow((770, 330), (815, 330))
    return a


# ---------------------------------------------------------------- anatomia
@card(7)
def _():
    a = stage(540)
    p = a.man("Idle_Loop", 0, 330, 545, 500, 0, .2)
    x = p["Quadril"][0]
    a.line([(x, 60), (x, 545)], AMBER, 5, dash=14)
    p = a.man("Sword_Idle", 0, 790, 545, 500, 60, .2)
    x = p["Quadril"][0]
    a.line([(x, 60), (x, 545)], AMBER, 5, dash=14)
    f = [p["Pé E"], p["Pé D"]]
    a.line([(min(q[0] for q in f) - 40, 552), (max(q[0] for q in f) + 60, 552)], AMBER, 10)
    return a


@card(43, 50)
def _(n):
    a = Art()
    for x, yaw in (((210, 0), (560, 45), (910, 90)) if n == 43 else ((330, 0), (790, 90))):
        w = 180 if n == 43 else 270
        b = Art()
        b.close("Idle_Loop", 0, "Rosto", 1000, yaw, .3, 560, 300)
        a.im.paste(b.im.crop((560 - w, 0, 560 + w, H)), (x - w, 0))
    for y in (180, 300, 400):
        a.line([(40, y), (1080, y)], AMBER, 3, dash=12)
    return a


@card(44, 45, 46, 47, 48, 49, 52, 173)
def _(n):
    a = Art()
    look = {
        44: ("Punch_Cross", (.0, .35), "Mão D", 1900, 70), 45: ("Sword_Idle", (0, .5), "Mão D", 1700, 60),
        46: ("Spell_Simple_Shoot", (0, .55), "Peito", 1050, 40), 47: ("Punch_Cross", (0, .4), "Peito", 900, 20),
        48: ("Crouch_Fwd_Loop", (0, .5), "Joelho D", 1150, 90), 49: ("Walk_Loop", (0, .15), "Pé E", 1700, 90),
        52: ("Sprint_Loop", (.1, .6), "Quadril", 560, 90), 173: ("PickUp_Table", (.2, .6), "Mão D", 1250, 70),
    }[n]
    act, times, part, size, yaw = look
    for x, t in zip((290, 830), times):
        b = Art()
        b.close(act, t, part, size, yaw, .2, 560, 310)
        a.im.paste(b.im.crop((282, 0, 838, H)), (x - 278, 0))
    a.rect(554, 0, 564, H, (18, 19, 22))
    if n == 45:
        for x in (290, 830):
            a.line([(x - 30, 560), (x + 60, 40)], (206, 214, 226), 22)
    for x in (290, 830):
        if n in (46, 47):
            a.line([(x - 170, 260 if n == 47 else 300), (x + 170, 300 if n == 47 else 260)], AMBER, 6)
        elif n in (48,):
            a.ring(x, 310, 70)
        elif n == 49:
            a.line([(x - 220, 372), (x + 220, 372)], AMBER, 6)
        elif n == 52:
            a.line([(x - 60, 560), (x + 50, 60)], AMBER, 6, dash=16)
        elif n == 173:
            a.ring(x, 310, 90)
    return a


@card(51)
def _():
    a = stage(540)
    for x, c, s in ((190, 1.0, 330), (500, .55, 440), (850, 0.0, 545)):
        a.man("Idle_Loop", 0, x, 545, s, 25, c)
        k = {1.0: 3, .55: 4, 0.0: 7}[c]
        top = 545 - s * 1.15 * .9 * .92 * {1.0: .8, .55: .9, 0.0: .96}[c]
        for j in range(k + 1):
            y = top + (545 - top) * j / k
            a.line([(x + 100, y), (x + 128, y)], AMBER, 5)
        a.line([(x + 114, top), (x + 114, 545)], AMBER, 4)
    return a


@card(179)
def _():
    a = Art()
    head(a, 560, 330, 420, hair=(86, 74, 116))
    for y in (290, 356, 566):
        a.line([(230, y), (890, y)], AMBER, 3, dash=12)
    for x in (409, 510, 610, 711):
        a.line([(x, 220), (x, 440)], BLUE, 3, dash=10)
    return a


# ---------------------------------------------------------------- criaturas
def eye(a, x, y, r, iris=(250, 200, 70), slit=True):
    a.dot(x, y, r, iris)
    d = a.d
    d.ellipse((x - r * (.3 if slit else .5), y - r * .85, x + r * (.3 if slit else .5), y + r * .85), (24, 20, 28))
    d.ellipse((x - r * .55, y - r * .6, x - r * .15, y - r * .2), (255, 255, 255))


def wing(a, x, y, s, k, up, color, feathers=False):
    j = [(x, y), (x + k * s * .42, y - up * s * .52), (x + k * s * .8, y - up * s * .78 + s * .06), (x + k * s * 1.12, y - up * s * .5 + s * .1)]
    if feathers:
        for n in range(8):
            t = n / 7
            q = curve(j, n=20)
            p = q[int(t * (len(q) - 1))]
            ln = s * (.26 + .32 * t)
            ang = math.radians(100 - 62 * t) if k > 0 else math.radians(80 + 62 * t)
            e = (p[0] + ln * math.cos(ang), p[1] + ln * math.sin(ang))
            a.tube([p, e], s * .055, s * .02, color)
    else:
        for n in range(3):
            tip = [(x + k * s * .5, y + s * .3), (x + k * s * .86, y + s * .2), (x + k * s * 1.16, y - s * .02)]
            a.shape([j[1], j[min(3, n + 1)], tip[n], ((tip[max(0, n - 1)][0] + tip[n][0]) / 2, tip[n][1] - s * .12), tip[max(0, n - 1)] if n else (x, y + s * .16), (x, y)], tone(color, -.15 * n), False, bevel=50, line=4)
            a.tube([j[1], tip[n]], s * .022, s * .01, color)
    a.tube(j, s * .055, s * .022, tone(color, .1))


@card(9)
def _():
    a = Art((44, 62, 84))
    for x, up in ((290, 1.0), (830, -.25)):
        for k in (-1, 1):
            wing(a, x, 300, 215, k, up, (206, 190, 160), True)
        a.ell(x, 320, 40, 74, (178, 150, 118))
        a.ell(x, 236, 32, 32, (206, 190, 160))
        for k in (-1, 1):
            for q in [(x + k * 90, 300 - up * 112)]:
                a.dot(*q, 11)
    return a


def beast(a, x, y, s, color, legs, tail=1, low=0, ears=True):
    for n, (k, sw) in enumerate(legs):
        c = tone(color, -.35) if n < 2 else color
        px = x + k * s
        a.tube([(px, y - s * .32 + low), (px + sw * s * .5 - s * .04, y - s * .14 + low * .5), (px + sw * s, y)], s * .075, s * .04, c)
        a.ell(px + sw * s + s * .03, y - 2, s * .06, s * .03, c, bevel=8, line=4)
        if n == 1:
            a.tube([(x - s * .42, y - s * .46 + low), (x - s * .66, y - s * .5 * tail), (x - s * .84, y - s * .36 * tail)], s * .05, s * .075, color)
            a.shape([(x - s * .46, y - s * .5 + low), (x - s * .1, y - s * .52 + low), (x + s * .34, y - s * .6 + low), (x + s * .42, y - s * .34 + low), (x, y - s * .26 + low), (x - s * .42, y - s * .3 + low)], color, bevel=s * .14)
    hx, hy = x + s * .56, y - s * .66 + low * 1.4
    a.tube([(x + s * .34, y - s * .5 + low), (hx, hy)], s * .13, s * .11, color)
    if ears:
        for d in (-.06, .06):
            a.shape([(hx + (d - .05) * s, hy - s * .07), (hx + d * s, hy - s * .24), (hx + (d + .05) * s, hy - s * .07)], color, False, bevel=10, line=4)
    a.shape([(hx - s * .11, hy - s * .1), (hx + s * .07, hy - s * .1), (hx + s * .27, hy + s * .03), (hx + s * .25, hy + s * .09), (hx, hy + s * .12), (hx - s * .12, hy + s * .05)], color, bevel=s * .07)
    a.dot(hx + s * .26, hy + s * .03, s * .025, (26, 22, 28))
    eye(a, hx + s * .07, hy - s * .015, s * .028)


@card(63)
def _():
    a = stage(530)
    c = (128, 138, 156)
    beast(a, 290, 530, 310, c, [(-.32, .13), (.24, -.13), (-.36, -.13), (.3, .13)])
    beast(a, 830, 530, 310, c, [(-.32, -.13), (.24, .13), (-.36, .13), (.3, -.13)])
    return a


@card(64)
def _():
    a = Art()
    a.gradient((40, 52, 50), (30, 38, 38))
    a.floor(520, (36, 52, 44))
    beast(a, 520, 522, 620, (196, 140, 78), [(-.32, .1), (.24, .02), (-.36, -.05), (.32, .16)], .9, 90)
    for x in range(20, W, 38):
        a.line([(x, 600), (x + 10, 548), (x + (x % 5) * 6, 505 + x % 17)], (74, 118, 78), 7, True)
    return a


@card(65)
def _():
    a = stage(510)
    c = (112, 200, 130)
    for x, y, w, h in ((180, 510, 130, 62), (440, 380, 72, 118), (690, 300, 90, 90), (950, 510, 138, 58)):
        a.shape([(x - w, y), (x - w * .92, y - h * .8), (x - w * .4, y - h * 1.6), (x + w * .4, y - h * 1.6), (x + w * .92, y - h * .8), (x + w, y), (x, y + 6)], c, bevel=70, gloss=.012)
        for k in (-1, 1):
            a.dot(x + k * w * .28, y - h * .85, 11, (24, 50, 36))
    a.line([(180, 340), (440, 130), (690, 90), (950, 330)], AMBER, 4, True, 14)
    return a


@card(66)
def _():
    a = stage(540)
    q = [(110, 470), (230, 350), (360, 460), (500, 480), (600, 340), (730, 280), (810, 180)]
    a.tube(q, 20, 52, (96, 150, 92))
    c = curve(q, n=9)
    for i in range(3, len(c) - 5, 4):
        r = 8 + 18 * i / len(c)
        a.ell(*c[i], r, r * .7, (204, 180, 88), bevel=12, line=3)
    a.shape([(760, 190), (800, 110), (900, 110), (990, 160), (985, 195), (880, 222)], (96, 150, 92), bevel=40)
    eye(a, 868, 146, 16)
    a.line([(985, 180), (1040, 184), (1066, 168)], RED, 6)
    a.line([(1040, 184), (1066, 200)], RED, 6)
    return a


@card(67)
def _():
    a = stage(530)
    c = (120, 86, 150)
    for k, x in ((0, 430), (1, 560), (2, 690)):
        for s in (-1, 1):
            f = k % 2 == (s > 0)
            e = (x + s * 40 + (k - 1) * 150, 522 if s > 0 else 500)
            a.tube([(x, 360), ((x + e[0]) / 2 + (k - 1) * 50, 270 + (s > 0) * 24), e], 15, 8, AMBER if f else tone(c, -.2))
    a.ell(360, 330, 150, 100, c)
    a.ell(570, 340, 96, 78, tone(c, .1))
    a.ell(730, 330, 74, 66, c)
    eye(a, 770, 316, 18, RED, False)
    for s in (0, 34):
        a.line([(764 + s, 270), (820 + s, 200), (900 + s, 210)], tone(c, .2), 8, True)
    return a


@card(68)
def _():
    a = Art((58, 48, 62))
    c = (168, 72, 66)
    wing(a, 560, 330, 420, -1, .75, c)
    wing(a, 580, 330, 420, 1, .75, c)
    a.tube([(420, 560), (520, 480), (560, 360), (620, 240), (700, 190)], 26, 48, c)
    a.shape([(660, 190), (690, 130), (780, 130), (880, 180), (872, 216), (760, 236), (690, 236)], c, bevel=40)
    for d in (0, 44):
        a.shape([(690 + d, 140), (650 + d, 70), (724 + d, 128)], PALE, False, bevel=12)
    eye(a, 766, 164, 15)
    return a


@card(69)
def _():
    a = stage(530)
    m = (124, 140, 160)
    for x, d in ((290, 0), (830, 26)):
        for s in (-1, 1):
            lift = 0 if s < 0 else 34 * (d == 0)
            a.box(x + s * 72 - 38, 400 + d, x + s * 72 + 38, 490 - lift + d * .3, tone(m, -.3), 10, bevel=18)
            a.box(x + s * 78 - 56, 484 - lift, x + s * 78 + 56, 530 - lift, m, 10, bevel=18)
            a.box(x + s * 160 - 34, 210 + d, x + s * 160 + 34, 370 + d * 1.5, tone(m, -.15), 16, bevel=20)
            a.ell(x + s * 150, 200 + d, 50, 44, (206, 140, 62), bevel=30)
        a.box(x - 128, 160 + d, x + 128, 410 + d, m, 36, bevel=40, gloss=.01)
        a.box(x - 56, 88 + d * 1.4, x + 56, 160 + d * 1.2, tone(m, .1), 14, bevel=20)
        a.rect(x - 38, 112 + d * 1.4, x + 38, 130 + d * 1.4, AMBER, 6)
    for x in (700, 960):
        for r, q in ((26, 0), (18, 34), (12, 58)):
            a.ell(x + (q if x > 800 else -q), 520 - q * .4, r, r * .8, (150, 144, 134), bevel=16, line=0)
    return a


def ghost(a, x, y, s, alpha, face=True):
    layer = Art()
    layer.shape([(x - s * .5, y + s * .5), (x - s * .46, y - s * .3), (x, y - s * .8), (x + s * .46, y - s * .3), (x + s * .56, y + s * .56), (x + s * .3, y + s * .4), (x + s * .12, y + s * .72), (x - s * .1, y + s * .42), (x - s * .3, y + s * .7)], (178, 214, 236), bevel=s * .3)
    m = Image.new("L", (W, H))
    ImageDraw.Draw(m).rectangle((0, 0, W, H), fill=alpha)
    diff = Image.fromarray((np.abs(np.array(layer.im, int) - np.array([30, 32, 36])).sum(-1) > 8).astype(np.uint8) * 255)
    fade = np.clip((y + s * .75 - YY) / (s * 1.1), 0, 1) * alpha
    a.im.paste(layer.im, (0, 0), Image.fromarray((np.array(diff) / 255 * fade).astype(np.uint8)))
    if face:
        for k in (-1, 1):
            a.d.ellipse((x + k * s * .18 - s * .07, y - s * .34, x + k * s * .18 + s * .07, y - s * .12), (30, 40, 66))


@card(70)
def _():
    a = Art()
    a.gradient((26, 32, 50), (40, 46, 66))
    for x in range(40, W, 180):
        a.box(x, 180, x + 90, 560, (56, 62, 84), 40, bevel=20)
    a.glow(560, 280, 330, (90, 140, 190), .5)
    ghost(a, 560, 320, 300, 235)
    return a


@card(71)
def _():
    a = Art((222, 218, 206))
    ink = (38, 36, 46)
    flat = dict(line=0, steps=(0, 0, 0, 0))
    a.shape([(60, 520), (80, 380), (190, 300), (300, 380), (320, 520)], ink, **flat)
    a.man("Punch_Enter", 0, 530, 525, 440, 60, 0.1, tint=ink)
    for k in (-1, 1):
        a.d.polygon([(530 + k * 20, 130), (530 + k * 100, 40), (530 + k * 50, 160)], ink)
    pts = []
    for i in range(18):
        r = 175 if i % 2 else 95
        pts.append((880 + r * math.cos(i * math.pi / 9), 340 + r * math.sin(i * math.pi / 9)))
    a.d.polygon(pts, ink)
    a.dot(880, 340, 26, RED)
    a.line([(40, 524), (1080, 524)], ink, 5)
    return a


@card(72, 186)
def _(n):
    a = Art((28, 24, 32))
    c = (92, 82, 116)
    if n == 72:
        a.floor(540, (40, 36, 46))
        a.man("Sword_Idle", 0, 130, 545, 150, 90, .5)
        for x, hot in ((430, False), (850, True)):
            if hot:
                a.glow(x, 300, 330, (240, 90, 60), .8)
                for k in (-1, 1):
                    wing(a, x, 300, 230, k, .8, (150, 50, 50))
            a.shape([(x - 150, 540), (x - 170, 330), (x - 90, 190), (x + 90, 190), (x + 170, 330), (x + 150, 540)], (150, 66, 60) if hot else c, bevel=70)
            for k in (-1, 1):
                a.shape([(x + k * 40, 200), (x + k * 120, 90 - 30 * hot), (x + k * 80, 220)], PALE, False, bevel=14)
                a.dot(x + k * 44, 290, 17, AMBER if hot else (150, 170, 200))
        return a
    a.glow(560, 250, 420, (90, 110, 130), .5)
    a.shape([(400, 600), (410, 300), (470, 130), (560, 80), (650, 130), (710, 300), (720, 600)], (190, 188, 178), bevel=80)
    for k in (-1, 1):
        a.d.ellipse((560 + k * 62 - 34, 210, 560 + k * 62 + 34, 290), (18, 16, 22))
        a.dot(560 + k * 62, 254, 8, PALE)
    a.d.polygon(curve([(470, 360), (560, 340), (650, 360), (630, 520), (560, 566), (490, 520)], True), (26, 14, 20))
    for i in range(7):
        for y, s in ((356, 1), (540, -1)):
            a.d.polygon([(484 + i * 24, y), (508 + i * 24, y), (496 + i * 24, y + s * 34)], PALE)
    return a


# ---------------------------------------------------------------- cenários
@card(3)
def _():
    a = Art()
    a.land()
    return a


@card(81)
def _():
    a = Art()
    a.land(((74, 120, 180), (226, 214, 200)), (146, 166, 196), (44, 58, 72), (250, 130, 40, (255, 240, 210)), 4, False, 20)
    for x, y, s in ((330, 520, 1.1), (760, 560, 1.5), (560, 540, .8)):
        a.d.polygon([(x - 260 * s, y), (x, y - 330 * s), (x + 280 * s, y)], (74, 88, 112))
        a.d.polygon([(x, y - 330 * s), (x + 280 * s, y), (x + 60 * s, y), (x - 30 * s, y - 160 * s)], (46, 56, 78))
        a.d.polygon([(x - 66 * s, y - 246 * s), (x, y - 330 * s), (x + 72 * s, y - 246 * s), (x + 36 * s, y - 262 * s), (x + 4 * s, y - 224 * s), (x - 30 * s, y - 262 * s)], (236, 240, 246))
    a.floor(560, (40, 62, 58))
    return a


@card(10)
def _():
    a = Art()
    a.gradient((120, 156, 190), (214, 218, 210), (0, 0, W, 300))
    a.d.rectangle((0, 300, W, H), (122, 134, 110))
    v = (560, 300)
    for x, c in ((0, (196, 168, 130)), (W, (170, 140, 112))):
        a.d.polygon([(x, 0), (560 + (x - 560) * .2, 240), (560 + (x - 560) * .2, 330), (x, 560)], c)
    for p in ((0, 0), (0, 560), (W, 0), (W, 560), (300, H), (820, H)):
        a.line([v, p], AMBER, 3)
    a.line([(0, 300), (W, 300)], BLUE, 4)
    for x, f, s in ((400, 560, 330), (690, 440, 180), (610, 372, 92)):
        a.man("Walk_Loop", 0, x, f, s, 30, .2)
    return a


@card(73)
def _():
    a = Art()
    a.gradient((112, 158, 190), (206, 220, 206))
    a.floor(510, (98, 138, 84))
    a.shadow(470, 520, 260, 26, 120)
    a.tree(440, 520, 500)
    for n, (y, r) in enumerate(((150, 70), (300, 70), (450, 70))):
        a.leaf(890, y, r, (86, 142, 84), 3) if n == 2 else a.put(a.mask(lambda d, y=y, r=r: d.ellipse((890 - r, y - r * .85, 890 + r, y + r * .85), 255)), (86, 142, 84), steps=((0,) * 4, (-.3, -.3, 0, 0))[n])
    return a


@card(74)
def _():
    a = Art()
    a.gradient((150, 186, 170), (98, 140, 104))
    a.d.polygon([(500, 270), (620, 270), (840, H), (260, H)], (198, 178, 128))
    a.glow(560, 260, 300, (255, 236, 170), .6)
    for x, y, s in ((90, 330, 210), (330, 320, 190), (800, 325, 200), (1020, 330, 220), (180, 470, 330), (950, 470, 330)):
        a.tree(x, y, s, mix((70, 124, 88), (120, 164, 130), (470 - y) / 220))
    a.man("Walk_Loop", 0, 555, 520, 180, 180, .4)
    return a


@card(75)
def _():
    a = Art()
    a.gradient((126, 166, 196), (218, 222, 208))
    a.floor(500, (104, 140, 86))
    x = 210
    a.shape([(x - 110, 350), (x + 110, 350), (x + 105, 500), (x - 105, 500)], (200, 200, 200), False, bevel=10)
    a.shape([(x - 145, 365), (x - 80, 240), (x + 80, 240), (x + 145, 365)], (160, 160, 160), False, bevel=20)
    a.arrow((375, 390), (440, 390))
    a.shadow(780, 512, 260, 22, 130)
    a.box(860, 90, 905, 200, (150, 110, 96), 2, bevel=10)
    a.house(760, 510, 480)
    a.man("Idle_Loop", 0, 560, 530, 165, 30, .4)
    return a


@card(76)
def _():
    a = Art()
    a.gradient((126, 166, 196), (218, 222, 208))
    a.d.rectangle((0, 330, W, H), (112, 146, 92))
    a.d.polygon([(0, 470), (W, 430), (W, 500), (0, 560)], (200, 176, 130))
    for x, y, s, r in ((140, 400, 210, (176, 86, 66)), (400, 380, 250, (92, 112, 150)), (690, 370, 220, (188, 132, 66)), (950, 390, 260, (150, 76, 86)), (300, 590, 230, (110, 128, 84)), (820, 590, 250, (176, 86, 66))):
        a.house(x, y, s, roof=r)
    return a


@card(77)
def _():
    a = Art()
    a.gradient((132, 106, 92), (112, 88, 78))
    a.d.rectangle((0, 0, W, 34), (74, 56, 52))
    a.d.rectangle((0, 420, W, 440), (84, 62, 54))
    a.d.rectangle((0, 440, W, H), (150, 108, 74))
    for x in range(0, W, 140):
        a.line([(x, 440), (x * 1.3 - 168, H)], (120, 84, 60), 3)
    a.box(440, 90, 690, 300, (92, 66, 52), 8)
    a.gradient((250, 196, 120), (236, 140, 96), (462, 112, 668, 278))
    a.line([(565, 110), (565, 280)], (92, 66, 52), 10)
    a.d.ellipse((300, 480, 840, 590), (168, 74, 70))
    a.d.ellipse((340, 494, 800, 576), (212, 160, 96))
    a.box(80, 250, 320, 500, (134, 88, 58), 8, bevel=20)
    for y in (290, 370):
        for k in range(6):
            a.box(104 + k * 34, y, 130 + k * 34, y + 62, ((172, 78, 70), (88, 128, 120), (204, 164, 90))[k % 3], 2, bevel=8, line=3)
    a.box(800, 380, 1040, 520, (156, 76, 72), 40, bevel=40)
    a.ell(960, 170, 60, 44, (250, 210, 130))
    a.glow(960, 190, 330, (255, 190, 100), .6)
    return a


@card(78)
def _():
    a = Art()
    a.land(((120, 150, 170), (214, 214, 200)), (164, 178, 180), (92, 118, 88), None, 3, False, 8)
    s = (172, 166, 152)
    for x, top in ((230, 160), (470, 160), (720, 330), (930, 250)):
        a.box(x - 62, 500, x + 62, 540, s, 6, bevel=14)
        for y in range(490, top, -62):
            a.box(x - 42 + (y % 5), y - 56, x + 42 + (y % 4), y + 4, s, 8, bevel=16)
        a.shape([(x - 44, top + 6), (x - 20, top - 22), (x + 8, top - 4), (x + 40, top - 30 + top % 20), (x + 42, top + 14)], s, False, bevel=12)
    a.box(170, 96, 530, 146, s, 6, bevel=18)
    for x, y in ((250, 150), (450, 148), (730, 334), (900, 500), (300, 500)):
        for k in range(4):
            a.leaf(x + k * 22, y + 6 + (k % 2) * 12, 18, (92, 136, 76), k)
    a.line([(480, 200), (460, 260), (492, 310), (470, 380)], tone(s, -.8), 5)
    return a


@card(79)
def _():
    a = Art((18, 18, 26))
    a.glow(700, 300, 430, (110, 160, 170), .9)
    a.d.polygon(curve([(420, 600), (470, 330), (600, 190), (760, 180), (900, 300), (960, 600)], True), (150, 190, 190))
    a.glow(690, 320, 260, (220, 240, 220), .7)
    for k, c in ((1, (52, 56, 72)), (0, (24, 24, 34))):
        for x in range(-30, W + 60, 80):
            h = 90 + (x * 37 % 130) + k * 60 - abs(x - 690) * .06 * k
            a.d.polygon([(x - 60, -5), (x + 60, -5), (x + 8, h), (x - 8, h)], c)
            if abs(x - 690) > 190 + 40 * k:
                a.d.polygon([(x - 66, H), (x + 66, H), (x + 6, H - h * .8), (x - 6, H - h * .8)], c)
    a.man("Idle_Torch_Loop", 0, 640, 585, 170, 60, .3, tint=(22, 22, 32))
    return a


@card(80, 102, 87)
def _(n):
    a = Art()
    deep, mid, lite = (40, 98, 130), (62, 138, 160), (176, 226, 224)
    a.im.paste(deep, (0, 0, W, H))
    if n == 80:
        a.d.polygon(curve([(0, 0), (520, 0), (430, 180), (560, 380), (440, 620), (0, 620)], True), (166, 140, 96))
        a.d.polygon(curve([(-60, -40), (470, -40), (380, 180), (506, 380), (390, 660), (-60, 660)], True), (208, 184, 132))
        a.d.polygon(curve([(-90, -40), (330, -40), (250, 180), (350, 380), (250, 660), (-90, 660)], True), (104, 146, 84))
        lo = 560
    else:
        lo = 0
    pts = np.random.default_rng(4).random((70, 2)) * [W + 200, 2.2 * H] - [100, 60]
    persp = 0.35 + 0.65 * YY / H if n == 102 else np.ones_like(YY)
    X, Y = (XX - 560) / persp + 560, YY / persp if n == 102 else YY
    d = np.sort(np.stack([np.hypot(X - x, (Y - y) * 1.5) for x, y in pts]), 0)
    edge = (d[1] - d[0]) < 16
    area = XX > lo + 60 * np.sin(YY / 90)
    arr = np.array(a.im)
    arr[((d[1] - d[0]) < 46) & area] = mid
    arr[edge & area] = lite
    a.im = Image.fromarray(arr)
    if n == 87:
        for x in (373, 747):
            a.rect(x - 3, 0, x + 3, H, (24, 26, 30))
    if n == 102:
        a.gradient((226, 206, 180), (180, 206, 214), (0, 0, W, 90))
        a.glow(560, 90, 300, (255, 226, 170), .7)
    return a


@card(82)
def _():
    a = Art()
    a.gradient((38, 26, 70), (196, 84, 120))
    r = np.random.default_rng(5)
    for t, c in enumerate(((112, 60, 116), (66, 42, 92), (26, 22, 48))):
        for x in range(-20, W, 74 + t * 26):
            h = r.integers(150, 330) + 60 * (2 - t) - 40
            a.d.rectangle((x, H - h, x + 62 + t * 26, H), c)
            if t:
                for yy in range(H - h + 18, H, 26):
                    for xx in range(x + 8, x + 54 + t * 20, 18):
                        if r.random() < .36:
                            a.d.rectangle((xx, yy, xx + 8, yy + 11), ((250, 204, 110), (90, 224, 230))[r.integers(0, 2)])
    for y, x in ((210, 300), (150, 740)):
        a.line([(x, y), (x + 150, y - 12)], (255, 180, 210), 4)
        a.ell(x + 170, y - 12, 32, 12, (60, 70, 110), bevel=10)
    return a


@card(174)
def _():
    a = Art()
    a.gradient((126, 160, 190), (220, 220, 206))
    a.floor(540, (108, 140, 90))
    s = (178, 170, 158)
    for k in range(4):
        y = 540 - k * 112
        a.box(420 + k * 6, y - 106, 640 - k * 6, y, s, 2, bevel=14)
        a.box(505, y - 82, 555, y - 24, (74, 66, 76), 22, bevel=10, line=4)
        a.line([(690, y), (690, y - 106)], AMBER, 5)
        a.line([(676, y), (704, y)], AMBER, 5)
    a.shape([(396, 100), (530, 4), (664, 100)], (152, 78, 70), False, bevel=26)
    a.man("Idle_Loop", 0, 300, 545, 104, 30, .2)
    for k in range(7):
        a.box(800 + k * 40, 520 - k * 30, 1100, 550 - k * 30, s, 0, bevel=10, line=3)
    return a


SKIES = [
    (((60, 124, 196), (190, 220, 232)), (150, 180, 200), (54, 92, 66), (200, 110, 40, (255, 250, 226))),
    (((66, 72, 128), (250, 168, 96)), (190, 128, 120), (58, 42, 62), (560, 285, 54, (255, 232, 170))),
    (((34, 36, 84), (156, 96, 132)), (96, 78, 124), (34, 30, 56), None),
    (((10, 16, 38), (36, 54, 92)), (40, 56, 90), (12, 18, 32), (820, 110, 34, (232, 236, 248))),
]


@card(175)
def _():
    out = Art()
    for n, s in enumerate(SKIES):
        a = Art()
        a.land(*s, layers=4, seed=6)
        out.im.paste(a.im.crop((420, 0, 696, H)), (n * 281, 0))
    return out


@card(176, 151)
def _(n):
    a = Art()
    if n == 176:
        a.land(((150, 168, 190), (214, 220, 228)), (190, 202, 216), (72, 92, 112), None, 5, True, 9)
        a.house(300, 560, 300, roof=(232, 238, 248))
        a.d.polygon(curve([(-40, 560), (300, 530), (700, 570), (1160, 540), (1160, 640), (-40, 640)], True), (232, 238, 248))
        r = np.random.default_rng(3)
        for _ in range(170):
            a.dot(r.integers(0, W), r.integers(0, H), r.choice([3, 5, 8]), (255, 255, 255))
        return a
    a.land(((52, 62, 78), (104, 116, 128)), (90, 102, 114), (26, 36, 42), None, 5, True, 9)
    r = np.random.default_rng(3)
    for k, c in ((1, (130, 146, 160, 130)), (2, (170, 188, 200, 170)), (3.4, (222, 234, 240, 220))):
        for _ in range(int(170 / k)):
            x, y = r.integers(0, W + 100), r.integers(-40, H)
            a.d.line([(x, y), (x - 9 * k, y + 32 * k)], c, int(1 + k))
    for x in range(40, W, 90):
        a.d.ellipse((x - 26, 570 + x % 17, x + 26, 582 + x % 17), outline=(200, 216, 226), width=3)
    return a


# ---------------------------------------------------------------- composição
def scene(seed=3):
    a = Art()
    a.land(seed=seed)
    return a


@card(11)
def _():
    s = scene()
    s.man("Idle_Torch_Loop", 0, 380, 585, 340, 60, .3, tint=(20, 26, 34))
    a = Art()
    for x, w in ((60, 620), (740, 220), (1000, 70)):
        h = int(w * H / W)
        a.im.paste(s.im.resize((w, h), Image.Resampling.LANCZOS), (x, 130))
        a.rect(x - 3, 127, x + w + 3, 133 + h, None, 0, GREY, 3)
    return a


@card(23)
def _():
    a = scene()
    a.line([(40, 560), (300, 470), (520, 480), (700, 330), (790, 215)], AMBER, 7, True)
    a.arrow((760, 260), (782, 226), AMBER, 7)
    a.ring(800, 190, 92, AMBER, 6)
    return a


@card(24, 91)
def _(n):
    a = Art()
    a.gradient((86, 122, 160), (190, 206, 206))
    a.ridge(4, 420, 60, (120, 150, 164))
    a.d.rectangle((0, 520, W, H), (52, 74, 66))
    c = (112, 148, 88)
    for x, y, r in ((60, 440, 330), (460, 350, 690), (800, 250, 1060)):
        a.box(x, y, r, y + 60, (142, 104, 72), 8, bevel=16)
        a.box(x - 6, y - 8, r + 6, y + 18, c, 8, bevel=10)
    if n == 24:
        a.man("Jog_Fwd_Loop", .3, 180, 436, 200, 90, .5)
        a.arrow((250, 330), (980, 130), AMBER, 7)
        return a
    q = [(300, 420), (390, 230), (520, 330)]
    a.line(q, AMBER, 5, True, 14)
    for act, t, (x, y) in (("Jump_Start", .6, (290, 436)), ("Jump_Loop", .2, (400, 330)), ("Jump_Land", .4, (540, 346))):
        a.man(act, t, x, y, 170, 90, .5)
    return a


@card(25)
def _():
    a = Art()
    c = (134, 150, 168)
    for x, w in ((90, 60), (220, 60), (350, 60)):
        a.box(x, 220, x + 100, 500, c, 4, bevel=16)
    a.mark(270, 110, False)
    a.box(640, 130, 830, 500, c, 4, bevel=22)
    a.box(845, 300, 925, 500, tone(c, -.2), 4, bevel=16)
    a.box(1020, 430, 1060, 500, AMBER, 4, bevel=10)
    a.mark(840, 80, True)
    a.line([(40, 503), (1080, 503)], GREY, 5)
    return a


@card(26)
def _():
    a = Art()
    for n, y in enumerate((170, 300, 440)):
        x = n * 376
        b = Art()
        b.gradient((94, 136, 180), (210, 220, 216), (0, 0, W, y))
        b.d.rectangle((0, y, W, H), (96, 128, 88))
        b.man("Idle_Loop", 0, 180, 545, 380, 20, .3, pitch=(35, 6, -12)[n])
        b.line([(0, y), (W, y)], AMBER, 6)
        a.im.paste(b.im.crop((0, 0, 368, H)), (x, 0))
    return a


@card(27)
def _():
    a = Art()
    a.line([(150, 440), (970, 440)], PALE, 12)
    a.d.polygon([(500, 520), (460, 450), (540, 450)], AMBER)
    a.ell(330, 320, 112, 112, (170, 100, 84))
    for x, y, r in ((760, 402, 32), (840, 392, 42), (920, 408, 26)):
        a.ell(x, y, r, r, TEAL)
    return a


@card(28)
def _():
    a = scene()
    ink = (16, 20, 26)
    m = a.mask(lambda d: (d.rectangle((0, 0, W, H), 255), d.polygon(curve([(170, 330), (260, 130), (520, 60), (800, 70), (970, 190), (960, 420), (760, 530), (380, 530)], True), 0)))
    a.im.paste(ink, (0, 0), Image.fromarray(m))
    r = np.random.default_rng(6)
    for t in np.linspace(0, 6.28, 46):
        x, y = 565 + 410 * math.cos(t), 298 + 245 * math.sin(t)
        a.leaf(x, y, r.integers(18, 40), (24, 34, 36), int(t * 9)) if False else a.dot(x, y, r.integers(12, 34), ink)
    a.man("Walk_Loop", 0, 600, 500, 170, 90, .3, tint=(24, 32, 40))
    return a


@card(29)
def _():
    a = Art()
    a.gradient((190, 204, 206), (214, 214, 200))
    for x, y, r, c in ((760, 250, 170, (150, 172, 178)), (520, 320, 190, (104, 138, 146)), (270, 420, 220, (54, 86, 98))):
        a.put(a.mask(lambda d: d.ellipse((x - r, y - r, x + r, y + r), 255)), c, line=0, bevel=120)
    return a


@card(30)
def _():
    a = Art()
    for n, x in enumerate((90, 190, 290, 390, 490, 780, 880, 980)):
        a.box(x, 180, x + 56, 460, AMBER if n == 5 else (110, 124, 142), 6, bevel=14)
    a.line([(560, 500), (760, 500)], AMBER, 5)
    a.line([(560, 484), (560, 516)], AMBER, 5)
    a.line([(760, 484), (760, 516)], AMBER, 5)
    return a


@card(31, 171)
def _(n):
    a = scene(9)
    a.man("Walk_Loop", 0, 560, 545, 260, 90, .5)
    d = a.d
    a.rect(40, 34, 330, 66, (20, 22, 28), 8)
    a.rect(44, 38, 250, 62, RED, 6)
    a.rect(40, 76, 260, 98, (20, 22, 28), 8)
    a.rect(44, 80, 200, 94, BLUE, 5)
    for k in range(5):
        a.rect(390 + k * 70, 520, 452 + k * 70, 582, (20, 22, 28, 220), 8, AMBER if k == 1 else GREY, 4)
    a.dot(1010, 100, 66, (20, 22, 28))
    a.dot(1010, 100, 56, (84, 124, 96))
    a.dot(1018, 96, 8)
    if n == 31:
        a.rect(300, 120, 820, 500, None, 12, AMBER, 5)
    else:
        for x, y, r in ((186, 66, 170), (565, 550, 190), (1010, 100, 84)):
            d.ellipse((x - r, y - min(r, 72), x + r, y + min(r, 72)), outline=AMBER, width=5)
    return a


def iso(a, x, y, s, h, c, line=4):
    top = [(x, y - s / 2 - h), (x + s, y - h), (x, y + s / 2 - h), (x - s, y - h)]
    e = tone(c, -1.1)
    a.d.polygon([top[3], top[2], (x, y + s / 2), (x - s, y)], tone(c, -.25), e)
    a.d.polygon([top[2], top[1], (x + s, y), (x, y + s / 2)], tone(c, -.62), e)
    a.d.polygon(top, tone(c, .15), e)
    a.d.line(top + [top[0]], e, line)


@card(32, 88)
def _(n):
    a = Art()
    if n == 88:
        iso(a, 330, 380, 210, 170, (120, 164, 96), 5)
        for k in range(8):
            a.rect(640 + k * 48, 420 - k * 24, 688 + k * 48, 444 - k * 24, AMBER)
        a.line([(640, 470), (1024, 278)], GREY, 3)
        return a
    grass, dirt, stone = (112, 156, 92), (182, 146, 98), (150, 152, 160)
    for s in range(9):
        for i in range(5):
            j = s - i
            if 0 <= j < 5:
                x, y = 560 + (i - j) * 104, 190 + s * 52
                c, h = (dirt, 26) if i == 2 else (grass, 34)
                if (i, j) in ((0, 0), (4, 0), (4, 1)):
                    c, h = stone, 120
                iso(a, x, y, 104, h, c, 3)
    a.man("Walk_Loop", 0, 560, 370, 150, 60, .6, 25)
    return a


# ---------------------------------------------------------------- desenho
@card(13)
def _():
    a = stage(540)
    p = a.man("Sprint_Loop", .1, 290, 545, 480, 90, .25)
    a.line([(p["Cabeça"][0] + 10, p["Cabeça"][1] - 40), p["Peito"], p["Quadril"], p["Joelho E"], p["Pé E"]], AMBER, 9, True)
    p = a.man("Sword_Attack", .5, 800, 545, 480, 70, .25)
    a.line([(p["Cabeça"][0] + 10, p["Cabeça"][1] - 40), p["Peito"], p["Quadril"], p["Joelho D"], p["Pé D"]], AMBER, 9, True)
    return a


@card(14)
def _():
    a = Art()
    a.shape([(180, 110), (330, 110), (300, 500), (215, 500)], (196, 168, 146), False, bevel=70)
    for k in range(5):
        y = 150 + k * 80
        w = 72 - k * 8
        a.d.arc((257 - w, y - 18, 257 + w, y + 18), 0, 180, AMBER, 6)
    q = [(600, 480), (700, 330), (820, 260), (960, 110)]
    a.tube(q, 92, 44, (196, 168, 146))
    c = curve(q, n=5)
    for i in range(1, len(c) - 1, 2):
        dx, dy = np.subtract(c[i + 1], c[i - 1])
        t = math.degrees(math.atan2(dy, dx)) + 90
        r = 88 - 44 * i / len(c)
        e = Image.new("RGBA", (260, 260))
        ImageDraw.Draw(e).arc((130 - r, 130 - r * .32, 130 + r, 130 + r * .32), 0, 180, (*AMBER, 255), 6)
        e = e.rotate(-t)
        a.im.paste(e, (int(c[i][0] - 130), int(c[i][1] - 130)), e)
    return a


@card(15)
def _():
    a = stage(560)
    a.man("Punch_Cross", .4, 290, 550, 470, 90, .2)
    a.man("Punch_Cross", .4, 820, 610, 640, 12, .2, 18)
    a.arrow((500, 300), (570, 300))
    return a


@card(16)
def _():
    a = stage(545)
    p = a.man("Idle_Talking_Loop", 0, 560, 548, 520, 35, .3)
    for y, tilt in ((p["Rosto"][1], -8), (p["Peito"][1] + 14, 10), (p["Quadril"][1], -12)):
        a.line([(400, y + tilt), (720, y - tilt)], AMBER, 6)
    x = p["Quadril"][0]
    a.line([(p["Cabeça"][0], 40), p["Peito"], (x, p["Quadril"][1]), (x + 4, 545)], BLUE, 6, True)
    return a


@card(17)
def _():
    a = Art()
    a.im.paste((226, 222, 210), (560, 0, W, H))
    a.man("Sword_Attack", .5, 280, 545, 480, 60, .3, tint=(226, 222, 210))
    a.im.paste(ImageOps.invert(Image.new("RGB", (1, 1))), (0, 0, 1, 1))
    a.man("Sword_Attack", .5, 840, 545, 480, 60, .3, tint=AMBER)
    return a


@card(18)
def _():
    a = Art((226, 222, 210))
    ink = (34, 32, 40)
    q = curve([(560, 100), (720, 170), (760, 330), (660, 470), (480, 490), (360, 380), (370, 200)], True, 30)
    for i, (x, y) in enumerate(q):
        a.dot(x, y, 3 + 13 * max(0, (y - 120) / 380) ** 1.5 + 3 * (x > 560), ink)
    for k, w in enumerate((3, 7, 13, 21)):
        a.line([(860, 160 + k * 90), (1030, 130 + k * 90)], ink, w)
    a.line([(90, 160), (240, 130)], ink, 4)
    return a


@card(19)
def _():
    a = Art()
    for x, dx, ok in ((290, 0, False), (830, -58, True)):
        a.ell(x - 80, 330, 115, 115, TEAL)
        a.ell(x + 150 + dx, 330, 115, 115, (204, 130, 84))
        a.mark(x, 90, ok)
    a.ring(327 - 2, 330, 40)
    return a


@card(20)
def _():
    a = Art()
    bad = [(80, 440), (150, 330), (190, 360), (250, 220), (310, 250), (380, 150), (480, 190)]
    a.line(bad, RED, 9)
    a.line([(640, 440), (740, 240), (860, 240), (1040, 170)], GREEN, 10, True)
    for p, q in (((640, 440), (690, 250)), ((1040, 170), (930, 260))):
        a.line([p, q], GREY, 3)
        a.dot(*q, 10, PALE)
    a.mark(280, 520, False)
    a.mark(840, 520, True)
    return a


@card(22)
def _():
    a = Art((226, 222, 210))
    ink = (44, 40, 46)
    r = np.random.default_rng(3)

    def grow(x, y, ang, ln, w):
        if ln < 16:
            for _ in range(3):
                q = ang + r.uniform(-1, 1)
                a.d.ellipse((x + 12 * math.cos(q) - 7, y + 12 * math.sin(q) - 5, x + 12 * math.cos(q) + 7, y + 12 * math.sin(q) + 5), (112, 142, 92))
            return
        e = (x + ln * math.cos(ang), y + ln * math.sin(ang))
        m = ((x + e[0]) / 2 + r.uniform(-8, 8), (y + e[1]) / 2 + r.uniform(-8, 8))
        a.line([(x, y), m, e], ink, max(2, int(w)), True)
        for s in (-1, 1):
            grow(*e, ang + s * r.uniform(.25, .6), ln * r.uniform(.68, .82), w * .66)

    grow(560, 590, -1.57, 140, 26)
    return a


@card(181)
def _():
    a = Art()
    c = (170, 112, 64)
    a.shape([(120, 210), (440, 210), (460, 450), (280, 500), (100, 450)], c, line=0, steps=(0, 0, 0, 0))
    a.mark(280, 90, False)
    x = 560
    a.line([(700, 240), (740, 70), (940, 70), (980, 240)], tone(c, -.7), 20, True)
    a.shape([(680, 210), (1000, 210), (1020, 450), (840, 500), (660, 450)], c, bevel=40)
    a.shape([(670, 210), (1010, 210), (980, 340), (840, 372), (700, 340)], tone(c, .12), bevel=30)
    a.box(812, 330, 868, 400, (220, 180, 90), 8, bevel=14, gloss=.02)
    for t in np.linspace(0, 1, 13):
        a.line([(700 + 280 * t, 322 - 6 + 30 * math.sin(t * 3.14)), (712 + 280 * t, 322 - 6 + 30 * math.sin(t * 3.14))], (240, 214, 160), 4)
    a.mark(840, 560, True)
    return a


# ---------------------------------------------------------------- materiais
@card(8)
def _():
    a = stage(480)
    a.ball(210, 300, 150, "metal", (190, 200, 214))
    a.ball(560, 300, 150, "couro", (164, 98, 56))
    a.ball(910, 300, 150, "pano", (92, 112, 168))
    return a


@card(93, 94, 95, 96, 97, 98, 99, 100)
def _(n):
    mat, c1, c2 = {
        93: ("metal", (196, 206, 220), (150, 170, 200)), 94: ("ferrugem", (140, 144, 152), (112, 110, 116)),
        95: ("madeira", (196, 138, 84), (134, 88, 60)), 96: ("pedra", (150, 150, 156), (164, 142, 116)),
        97: ("couro", (166, 96, 54), (92, 60, 50)), 98: ("cetim", (188, 66, 92), (90, 110, 190)),
        99: ("pelo", (206, 156, 96), (150, 156, 170)), 100: ("vidro", (90, 190, 170), (230, 150, 80)),
    }[n]
    a = stage(480)
    if n == 100:
        for k in range(14):
            a.d.rectangle((k * 80, 0, k * 80 + 40, 480), (46, 50, 58))
    a.ball(360, 285, 200, mat, c1)
    a.ball(810, 345, 138, mat, c2)
    return a


def gem(a, x, y, s, c):
    o = [(x + s * math.cos(t), y + s * .95 * math.sin(t)) for t in np.linspace(-math.pi / 2, 1.5 * math.pi, 9)[:-1]]
    i = [(x + (p[0] - x) * .52, y + (p[1] - y) * .52) for p in o]
    ks = (.7, .1, -.4, -.9, -.7, -.3, .25, .95)
    e = tone(c, -1.2)
    a.d.polygon(o, e)
    for k in range(8):
        a.d.polygon([o[k], o[(k + 1) % 8], i[(k + 1) % 8], i[k]], tone(c, ks[k]))
    a.d.polygon(i, tone(c, .3))
    a.d.polygon([i[7], i[0], i[1], (x, y)], tone(c, .9))
    a.d.line(o + [o[0], o[1]], e, 7, joint="curve")


@card(101)
def _():
    a = Art()
    a.floor(500)
    for x, y, w, h, t, c in ((430, 520, 60, 270, -24, PURPLE), (690, 520, 64, 290, 22, PURPLE), (560, 530, 90, 430, 0, PURPLE), (330, 530, 40, 150, -38, PURPLE), (800, 530, 44, 160, 34, PURPLE)):
        q = math.radians(t)
        f = lambda px, py: (x + px * math.cos(q) - py * math.sin(q), y + px * math.sin(q) + py * math.cos(q))
        e = tone(c, -1.2)
        L, M, R = -w, -w * .15, w
        a.d.polygon([f(L, 0), f(L, -h * .74), f(M, -h * .66), f(M, 0)], tone(c, .55), e)
        a.d.polygon([f(M, 0), f(M, -h * .66), f(R, -h * .74), f(R, 0)], tone(c, -.35), e)
        a.d.polygon([f(L, -h * .74), f(-w * .05, -h), f(M, -h * .66)], tone(c, .95), e)
        a.d.polygon([f(M, -h * .66), f(-w * .05, -h), f(R, -h * .74)], tone(c, -.02), e)
        a.d.line([f(L, 0), f(L, -h * .74), f(-w * .05, -h), f(R, -h * .74), f(R, 0)], e, 7, joint="curve")
    a.glow(560, 380, 380, (150, 110, 220), .35)
    return a


@card(187)
def _():
    a = stage(480)
    for k in range(6):
        x, y = 90 + k * 46, 170 + k * 52
        if k % 2:
            a.ell(x, y, 16, 34, (226, 176, 72), bevel=12)
        else:
            a.put(a.mask(lambda d: (d.ellipse((x - 40, y - 28, x + 40, y + 28), 255), d.ellipse((x - 20, y - 11, x + 20, y + 11), 0))), (226, 176, 72), bevel=10)
    a.ball(590, 310, 150, "ouro", (236, 186, 76))
    gem(a, 930, 310, 140, (206, 60, 84))
    return a


# ---------------------------------------------------------------- objetos
def sword(a, x, y, s, t=0, blade=(196, 206, 222), grip=(120, 74, 50)):
    q = math.radians(t)
    f = lambda px, py: (x + (px * math.cos(q) - py * math.sin(q)) * s, y + (px * math.sin(q) + py * math.cos(q)) * s)
    a.tube([f(0, .1), f(0, .34)], s * .035, s * .035, grip)
    a.ell(*f(0, .39), s * .055, s * .055, (222, 176, 84), bevel=14)
    e = tone(blade, -1.1)
    a.d.polygon([f(-.085, .05), f(-.085, -.7), f(0, -.92), f(.085, -.7), f(.085, .05)], e)
    a.d.polygon([f(-.065, .04), f(-.065, -.7), f(0, -.87), f(0, .04)], tone(blade, .7))
    a.d.polygon([f(.065, .04), f(.065, -.7), f(0, -.87), f(0, .04)], tone(blade, -.35))
    a.d.polygon([f(-.018, .04), f(-.018, -.62), f(.018, -.62), f(.018, .04)], tone(blade, -.05))
    a.tube([f(-.2, .04), f(0, .075), f(.2, .04)], s * .036, s * .036, (222, 176, 84))


def axe(a, x, y, s, t=0):
    q = math.radians(t)
    f = lambda px, py: (x + (px * math.cos(q) - py * math.sin(q)) * s, y + (px * math.sin(q) + py * math.cos(q)) * s)
    a.tube([f(0, .5), f(.02, 0), f(0, -.5)], s * .038, s * .032, BROWN)
    a.shape([f(-.03, -.44), f(.2, -.56), f(.4, -.6), f(.47, -.34), f(.4, -.06), f(.2, -.16), f(-.03, -.24)], (170, 182, 200), bevel=30, gloss=.01)
    a.line([f(.4, -.6), f(.47, -.34), f(.4, -.06)], (240, 244, 250), 9, True)


@card(103)
def _():
    a = Art()
    sword(a, 300, 420, 420, 0)
    sword(a, 720, 410, 460, 48)
    return a


@card(104)
def _():
    a = stage(545)
    axe(a, 270, 310, 430, 8)
    a.ring(365, 170, 100)
    p = a.man("Sword_Idle", 0, 780, 548, 500, 60, .4)
    x, y = p["Mão D"]
    axe(a, x + 10, y - 60, 330, 24)
    return a


@card(105)
def _():
    a = Art()
    p = [(-1, -.8), (0, -1), (1, -.8), (.94, .1), (.55, .72), (0, 1.1), (-.55, .72), (-.94, .1)]
    f = lambda s, dx=560, dy=290: [(dx + x * s, dy + y * s) for x, y in p]
    a.shape(f(235), (206, 164, 84), bevel=40)
    a.shape(f(196), (70, 96, 160), bevel=70)
    m = a.mask(lambda d: d.polygon(curve(f(196), True), 255))
    m[(XX < 560) | (YY < 280)] = 0
    m2 = a.mask(lambda d: d.polygon(curve(f(196), True), 255))
    m2[(XX > 560) | (YY > 280)] = 0
    for q in (m, m2):
        a.put(q, (190, 66, 66), line=0, bevel=70)
    pts = [(560 + (96 if i % 2 == 0 else 40) * math.sin(i * math.pi / 5), 290 - (96 if i % 2 == 0 else 40) * math.cos(i * math.pi / 5)) for i in range(10)]
    a.shape(pts, (236, 196, 100), False, bevel=26)
    return a


def flask(a, x, y, s, c, round_=True):
    glass = (150, 180, 196)
    a.shadow(x + s * .1, y + s * .62, s * .5, s * .08, 130, 9)
    body = [(x - s * .14, y - s * .34), (x - s * .5, y + s * .1), (x - s * .36, y + s * .56), (x + s * .36, y + s * .56), (x + s * .5, y + s * .1), (x + s * .14, y - s * .34)] if round_ else [(x - s * .16, y - s * .34), (x - s * .3, y - s * .2), (x - s * .3, y + s * .56), (x + s * .3, y + s * .56), (x + s * .3, y - s * .2), (x + s * .16, y - s * .34)]
    a.shape(body, glass, round_, steps=(-.7, -.6, -.5, -.3), bevel=20)
    m = a.mask(lambda d: d.polygon([(int(p[0]), int(p[1])) for p in (curve(body, True) if round_ else body)], 255))
    m[YY < y + s * .06] = 0
    import cv2
    a.put(cv2.erode(m, np.ones((13, 13), np.uint8)), c, line=0, bevel=s * .4)
    w = s * (.45 if round_ else .27)
    a.d.ellipse((x - w, y, x + w, y + s * .14), tone(c, .5))
    a.box(x - s * .13, y - s * .62, x + s * .13, y - s * .32, glass, 6, steps=(-.7, -.5, -.3, .1), bevel=12)
    a.box(x - s * .11, y - s * .74, x + s * .11, y - s * .56, BROWN, 6, bevel=12)
    a.line([(x - s * .3, y + s * .06), (x - s * .34, y + s * .24)], (250, 252, 255), max(5, int(s * .05)))
    for dx, dy, r in ((.1, .3, .04), (.18, .2, .025)):
        a.ring(x + dx * s, y + dy * s, r * s, tone(c, .8), 4)


@card(106)
def _():
    a = stage(500)
    flask(a, 230, 330, 270, RED)
    flask(a, 570, 320, 290, BLUE, False)
    flask(a, 900, 350, 220, GREEN)
    return a


@card(107)
def _():
    a = stage(500)
    a.glow(560, 260, 340, (255, 200, 90), .7)
    a.shape([(330, 230), (370, 90), (750, 90), (790, 230)], tone(BROWN, -.3), False, bevel=30)
    for x, y, r in ((430, 260, 34), (500, 236, 38), (580, 232, 40), (660, 246, 36), (610, 270, 34), (520, 276, 34)):
        a.ell(x, y, r, r * .7, (240, 190, 80), bevel=16)
    gem(a, 700, 254, 36, (90, 200, 180))
    a.box(320, 280, 800, 510, BROWN, 14, bevel=40)
    for x in (380, 700):
        a.box(x, 276, x + 44, 514, (206, 160, 76), 4, bevel=12)
    a.box(310, 270, 810, 312, (206, 160, 76), 8, bevel=14)
    a.box(524, 296, 596, 384, (222, 180, 92), 10, bevel=18)
    a.dot(560, 334, 10, (40, 26, 20))
    a.line([(560, 336), (560, 360)], (40, 26, 20), 9)
    return a


@card(108)
def _():
    a = Art()
    for x, c, k in ((220, (222, 178, 84), 0), (560, (170, 184, 204), 1), (900, (190, 104, 76), 2)):
        a.box(x - 16, 230, x + 16, 520, c, 8, bevel=14)
        for y, w in (((470, 70), (420, 50)), ((480, 64),), ((490, 50), (450, 76), (410, 50)))[k]:
            a.box(x + 6, y - 14, x + w, y + 14, c, 4, bevel=10)
        ring = lambda d, k=k: (d.ellipse((x - 84, 70, x + 84, 238), 255), d.ellipse((x - 44, 110, x + 44, 198), 0)) if k == 0 else (d.polygon([(x, 50), (x + 96, 150), (x, 250), (x - 96, 150)], 255), d.polygon([(x, 104), (x + 46, 150), (x, 196), (x - 46, 150)], 0)) if k == 1 else (d.ellipse((x - 92, 90, x + 4, 186), 255), d.ellipse((x - 4, 90, x + 92, 186), 255), d.ellipse((x - 48, 150, x + 48, 246), 255), d.ellipse((x - 62, 120, x - 26, 156), 0), d.ellipse((x + 26, 120, x + 62, 156), 0), d.ellipse((x - 18, 182, x + 18, 218), 0))
        a.put(a.mask(ring), c, bevel=22)
    return a


@card(109)
def _():
    a = Art()
    a.floor(510)
    a.glow(560, 270, 380, (120, 110, 230), .6)
    a.shape([(170, 460), (560, 520), (950, 460), (930, 280), (560, 330), (190, 280)], (92, 58, 96), False, bevel=30)
    a.shape([(200, 440), (220, 260), (400, 240), (556, 310), (556, 500), (400, 440)], (236, 222, 190), bevel=30)
    a.shape([(920, 440), (900, 260), (720, 240), (564, 310), (564, 500), (720, 440)], (236, 222, 190), bevel=30)
    for k in range(4):
        a.line([(260, 300 + k * 34), (390, 288 + k * 34), (510, 330 + k * 36)], (150, 126, 110), 5, True)
    a.ring(740, 350, 54, PURPLE, 6)
    a.d.polygon([(740, 300), (782, 376), (698, 376)], outline=PURPLE, width=5)
    for k in range(9):
        x = 380 + k * 45
        a.dot(x, 200 - 70 * math.sin(k), 5 + k % 3 * 3, (206, 196, 255))
    return a


@card(110)
def _():
    a = stage(500)
    a.shape([(420, 500), (380, 380), (460, 250), (540, 200), (620, 250), (700, 380), (660, 500)], (170, 122, 78), bevel=80)
    a.shape([(470, 200), (450, 120), (520, 150), (550, 100), (590, 150), (640, 120), (610, 200)], (170, 122, 78), bevel=30)
    a.tube([(480, 210), (540, 224), (606, 208)], 11, 11, (206, 70, 60))
    for ex in (430, 490, 600, 660):
        a.line([(540, 226), ((540 + ex) / 2, 290), (ex, 400)], tone(BROWN, -.4), 6, True)
    for x, y, r in ((760, 480, 46), (840, 492, 42), (790, 430, 44), (320, 490, 40), (250, 500, 34)):
        a.ell(x, y + 8, r, r * .5, (176, 116, 44), bevel=14)
        a.ell(x, y, r, r * .5, (242, 192, 78), bevel=14)
    return a


@card(111)
def _():
    a = Art()
    st = (170, 182, 200)
    for x, t in ((190, 0),):
        a.box(x - 16, 200, x + 16, 530, BROWN, 10, bevel=14)
        a.box(x - 100, 110, x + 100, 210, st, 14, bevel=26)
    a.box(454, 250, 486, 530, st, 10, bevel=14)
    a.put(a.mask(lambda d: (d.ellipse((390, 80, 550, 240), 255), d.polygon([(436, 60), (504, 60), (496, 160), (444, 160)], 0))), st, bevel=26)
    a.shape([(690, 100), (760, 100), (760, 330), (725, 360), (690, 330)], st, False, bevel=20)
    a.box(700, 340, 750, 530, (190, 80, 60), 16, bevel=20)
    a.shape([(880, 250), (1050, 90), (1070, 120), (920, 290)], st, False, bevel=14)
    a.tube([(900, 270), (850, 360), (880, 470), (960, 500)], 26, 22, BROWN)
    return a


@card(112)
def _():
    a = Art()
    for n, x in enumerate((60, 420, 780)):
        a.rect(x, 140, x + 280, 420, (44, 47, 54), 26, GREY, 4)
    for x, y in ((140, 330), (200, 300), (170, 260)):
        a.tube([(x - 60, y + 20), (x + 90, y - 30)], 24, 24, BROWN)
        a.ell(x + 92, y - 31, 16, 24, (222, 180, 130), bevel=10, line=3)
    a.shape([(470, 370), (490, 250), (560, 200), (640, 230), (668, 360), (580, 392)], (140, 146, 160), False, bevel=50)
    a.shape([(560, 340), (590, 270), (650, 300), (650, 370)], (160, 166, 178), False, bevel=26)
    gem(a, 920, 280, 96, TEAL)
    return a


# ---------------------------------------------------------------- pixel art
def grid_line(pts):
    return [(int(x), int(y)) for x, y in pts]


def cells(a, pts, x, y, k, c):
    for i, j in pts:
        a.d.rectangle((x + i * k, y + j * k, x + i * k + k - 2, y + j * k + k - 2), c)


def runs(lens, step=1):
    out, x = [], 0
    for y, n in enumerate(lens):
        out += [(x + i, y) for i in range(n)]
        x += n
    return out


@card(5)
def _():
    a = Art()
    good = [2, 2, 2, 2, 2, 2]
    cells(a, runs([4, 3, 2, 1, 1, 1]) + [(12, 6), (12, 7), (13, 8), (13, 9), (13, 10)], 640, 120, 30, AMBER)
    cells(a, runs([4, 1, 3, 1, 1, 3]) + [(13, 6), (12, 7), (13, 8), (13, 9), (12, 10)], 70, 120, 30, GREY)
    a.mark(150, 500, False)
    a.mark(720, 500, True)
    return a


@card(123)
def _():
    a = Art()
    cells(a, [(i, j) for i, j in zip(range(14), (9, 8, 8, 6, 6, 5, 3, 4, 2, 2, 1, 1, 0, 0))] + [(3, 7), (6, 4), (9, 3)], 80, 110, 32, RED)
    cells(a, [(i, 9 - i * 9 // 14 - 0) for i in range(14)], 620, 110, 32, GREEN)
    a.mark(290, 510, False)
    a.mark(840, 510, True)
    return a


BALL = ["....AAAA....", "..AAAAAAAA..", ".AAAAAAAAAA.", ".AAAAAAAAAA.", "AAAAAAAAAAAA", "AAAAAAAAAAAA", "AAAAAAAAAAAA", "AAAAAAAAAAAA", ".AAAAAAAAAA.", ".AAAAAAAAAA.", "..AAAAAAAA..", "....AAAA...."]


def orb(kind):
    n = 24
    out = []
    r = np.random.default_rng(4)
    for j in range(n):
        row = ""
        for i in range(n):
            u, v = (i - 11.5) / 12, (j - 11.5) / 12
            q = u * u + v * v
            if q > 1:
                row += "."
                continue
            s = -.55 * u - .62 * v + .56 * math.sqrt(1 - q)
            if kind == "ruido":
                s += r.uniform(-.35, .35)
            if kind == "pontos":
                s += .13 if (i + j) % 2 else -.13
            if kind == "almofada":
                s = .95 - q * 1.05
            row += "abcd"[sum(s > t for t in (.12, .42, .76))]
        out.append(row)
    return out


def shades(c):
    return {k: tone(c, t) for k, t in zip("abcd", (-.85, -.4, 0, .6))}


@card(124)
def _():
    a = Art()
    a.pixels(orb("ruido"), shades((110, 160, 210)), 90, 110, 17)
    a.pixels(orb("limpo"), shades((110, 160, 210)), 630, 110, 17)
    a.mark(294, 70, False)
    a.mark(834, 70, True)
    return a


@card(127)
def _():
    a = Art()
    a.pixels(orb("pontos"), shades((206, 140, 90)), 90, 100, 17)
    rows = ["".join("b" if x < 6 or (x < 12 and (x + y) % 2) else "c" for x in range(18)) for y in range(14)]
    a.pixels(rows, shades((206, 140, 90)), 620, 100, 24)
    return a


@card(125)
def _():
    a = Art()
    u, v = np.meshgrid(np.linspace(-1, 1, 24), np.linspace(-1, 1, 24))
    q = u * u + v * v
    s = np.clip(-.55 * u - .62 * v + .56 * np.sqrt(np.clip(1 - q, 0, 1)), 0, 1)
    for j in range(24):
        for i in range(24):
            if q[j, i] < 1.02:
                a.d.rectangle((90 + i * 15, 60 + j * 15, 104 + i * 15, 74 + j * 15), tuple(int(c * (.25 + .8 * s[j, i])) for c in (200, 110 + 30 * u[j, i], 90 + 60 * v[j, i])))
    a.pixels(orb("limpo"), shades((200, 104, 90)), 660, 60, 15)
    r = np.random.default_rng(1)
    for k in range(24):
        a.rect(60 + k % 12 * 36, 470 + k // 12 * 36, 92 + k % 12 * 36, 502 + k // 12 * 36, tuple(int(c * (.3 + k / 34)) for c in (220, 120, 100)))
    for k, c in enumerate(shades((200, 104, 90)).values()):
        a.rect(690 + k * 80, 480, 762 + k * 80, 536, c, 6)
    return a


@card(126)
def _():
    a = Art()
    base = [4, 3, 3, 2, 2, 1, 1]
    for x0, aa in ((70, False), (620, True)):
        x = 0
        for y, n in enumerate(base):
            for i in range(n):
                a.d.rectangle((x0 + (x + i) * 26, 110 + y * 52, x0 + (x + i) * 26 + 25, 110 + y * 52 + 400 - y * 52), (78, 130, 170))
            if aa and n > 1:
                a.d.rectangle((x0 + (x + n) * 26, 110 + y * 52, x0 + (x + n) * 26 + 25, 110 + y * 52 + 51), mix((78, 130, 170), (30, 32, 36), .5))
            x += n
    a.ring(700, 150, 74)
    return a


@card(128)
def _():
    a = Art((198, 190, 168))
    c = shades((190, 84, 74))
    body = orb("limpo")
    for x, sel in ((90, False), (620, True)):
        ink = (20, 18, 26)
        for j in range(24):
            for i in range(24):
                if body[j][i] == ".":
                    near = [(i + p, j + q) for p, q in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= i + p < 24 and 0 <= j + q < 24 and body[j + q][i + p] != "."]
                    if near:
                        col = ink if not sel else c["a"] if i + j > 20 else c["c"]
                        a.d.rectangle((x + i * 17, 100 + j * 17, x + i * 17 + 16, 116 + j * 17), col)
        a.pixels(body, c, x, 100, 17)
    return a


@card(129)
def _():
    a = Art()
    fake = Art()
    fake.pixels(orb("limpo"), shades((150, 120, 200)), 90, 90, 17)
    a.im.paste(fake.im.filter(ImageFilter.GaussianBlur(7)))
    a.pixels(orb("limpo"), shades((150, 120, 200)), 630, 90, 17)
    for k in range(25):
        a.d.line([(630 + k * 17, 90), (630 + k * 17, 498)], (255, 255, 255, 60))
        a.d.line([(630, 90 + k * 17), (1038, 90 + k * 17)], (255, 255, 255, 60))
    a.arrow((520, 300), (590, 300))
    return a


@card(130)
def _():
    a = Art()
    for n in range(4):
        x = 60 + n * 262
        for j in range(8):
            for i in range(8):
                edge = i in (0, 7) or j in (0, 7)
                t = max(0, 1 - abs(i - 1.5 - n * 1.4)) if not edge else 0
                a.d.rectangle((x + i * 27, 190 + j * 27, x + i * 27 + 25, 215 + j * 27), (46, 82, 110) if edge else mix((78, 130, 170), (220, 240, 250), t))
    return a


@card(131)
def _():
    a = Art()
    c = shades((110, 170, 120))
    for n in range(3):
        x = 50 + n * 360
        a.pixels(orb("limpo"), c, x, 140, 12)
        if n == 1:
            for i, j in ((7, 15), (15, 9), (17, 17)):
                a.d.rectangle((x + i * 12, 140 + j * 12, x + i * 12 + 11, 151 + j * 12), (250, 250, 240))
                a.ring(x + i * 12 + 6, 146 + j * 12, 24, RED, 4)
    return a


@card(132)
def _():
    a = Art()
    for x, dark in ((0, True), (560, False)):
        b = Art()
        b.land(*(((40, 50, 66), (62, 74, 86)), (54, 66, 78), (30, 40, 48), None) if dark else SKIES[0], layers=4, seed=4)
        b.man("Idle_Loop", 0, 280, 560, 420, 30, .5, tint=None if not dark else (52, 60, 72))
        a.im.paste(b.im.crop((0, 0, 556, H)), (x, 0))
    a.mark(60, 60, False)
    a.mark(620, 60, True)
    return a


@card(189)
def _():
    a = Art()
    b = Art()
    b.man("Idle_Loop", 0, 560, 545, 500, 30, .7)
    crop = b.im.crop((400, 30, 720, 570))
    for x, k in ((40, 16), (400, 32), (760, 64)):
        w = k
        s = crop.resize((w, int(w * 540 / 320)), Image.Resampling.BOX).resize((320, 540), Image.Resampling.NEAREST)
        a.im.paste(s, (x, 30))
    return a


# ---------------------------------------------------------------- tiles
def turf(seed, base=(98, 146, 84), n=16, tufts=9):
    r = np.random.default_rng(seed)
    g = [["b"] * n for _ in range(n)]
    for _ in range(tufts):
        i, j = r.integers(0, n, 2)
        for di, dj, c in ((0, 0, "c"), (1, -1, "c"), (2, 0, "c"), (1, 1, "a")):
            g[(j + dj) % n][(i + di) % n] = c
    return ["".join(x) for x in g]


def turfpal(c=(98, 146, 84)):
    return {"a": tone(c, -.3), "b": c, "c": tone(c, .28)}


@card(83, 85)
def _(n):
    a = Art()
    for j in range(3):
        for i in range(6):
            a.pixels(turf(5 if n == 83 else (i * 7 + j * 3) % 4 + 5, tufts=9 if n == 83 else 3 + (i * 5 + j) % 9), turfpal(), i * 192 - 16, j * 192 + 12, 12)
    if n == 83:
        a.rect(368, 204, 560, 396, None, 0, AMBER, 6)
    elif n == 85:
        for x, y, c in ((230, 180, PALE), (760, 330, (240, 200, 90)), (980, 120, PALE), (420, 470, ROSE)):
            for dx, dy in ((0, -1), (0, 1), (1, 0), (-1, 0)):
                a.d.rectangle((x + dx * 12, y + dy * 12, x + dx * 12 + 11, y + dy * 12 + 11), c)
            a.d.rectangle((x, y, x + 11, y + 11), AMBER)
    return a


def ground(a, solid, x0, y0, t, k=8):
    """Terreno por vizinhos: borda, canto de fora e canto de dentro."""
    H_, W_ = len(solid), len(solid[0])
    at = lambda i, j: 0 <= i < W_ and 0 <= j < H_ and solid[j][i] == "#"
    g, d = (108, 158, 88), (170, 128, 84)
    s = t // k
    for j in range(H_):
        for i in range(W_):
            x, y = x0 + i * t, y0 + j * t
            if not at(i, j):
                continue
            for q in range(k):
                for p in range(k):
                    e = min([p if not at(i - 1, j) else 9, k - 1 - p if not at(i + 1, j) else 9, q if not at(i, j - 1) else 9, k - 1 - q if not at(i, j + 1) else 9])
                    for di, dj, cp, cq in ((-1, -1, p, q), (1, -1, k - 1 - p, q), (-1, 1, p, k - 1 - q), (1, 1, k - 1 - p, k - 1 - q)):
                        if at(i + di, j) and at(i, j + dj) and not at(i + di, j + dj):
                            e = min(e, max(cp, cq))
                    corner = (p in (0, k - 1) and q in (0, k - 1)) and sum((not at(i + (1 if p else -1), j), not at(i, j + (1 if q else -1)))) == 2
                    if corner:
                        continue
                    c = tone(g, .3) if e == 0 else g if e == 1 else tone(g, -.4) if e == 2 else tone(d, -.12 * ((p * 3 + q * 5 + i + j) % 7 == 0))
                    a.d.rectangle((x + p * s, y + q * s, x + p * s + s - 1, y + q * s + s - 1), c)


@card(84, 92, 86)
def _(n):
    a = Art((52, 74, 92) if n != 86 else (98, 146, 84))
    m = {84: ["#######", "#######", "##..###", "##..###", "#######"], 92: ["#.###..#", "..#.#.##", ".####.#.", "#..#..##", "##.####."], 86: ["#.......", "##...###", ".#####.#", "...#...."]}[n]
    t = {84: 112, 92: 112, 86: 136}[n]
    if n == 86:
        for j in range(4):
            for i in range(6):
                a.pixels(turf(i + j * 3), turfpal(), i * 192, j * 192, 12)
    ground(a, m, (W - len(m[0]) * t) // 2, (H - len(m) * t) // 2, t)
    if n == 84:
        x, y = (W - 7 * t) // 2, (H - 5 * t) // 2
        for i, j in ((2, 2), (4, 2), (2, 4), (4, 4)):
            a.ring(x + i * t, y + j * t, 40)
    return a


@card(89)
def _():
    a = Art()
    a.gradient((112, 152, 98), (98, 140, 88))
    a.man("Idle_Loop", 0, 330, 400, 230, 20, .5)
    a.tree(420, 480, 380)
    a.tree(800, 420, 380)
    a.man("Idle_Loop", 0, 700, 530, 230, 20, .5)
    for x, y in ((420, 480), (800, 420), (330, 400), (700, 530)):
        a.dot(x, y, 12)
        a.line([(x - 70, y), (x + 70, y)], AMBER, 4)
    return a


@card(90)
def _():
    a = Art()
    cs = ((190, 204, 214), (140, 164, 178), (84, 116, 124), (36, 58, 62))
    for n, c in enumerate(cs):
        b = Art((26, 28, 32) if n else (112, 154, 190))
        b.ridge(20 + n, 330, 110, c, 4 + n, trees=n * 40)
        im = b.im.resize((760, 407))
        q = Image.new("RGB", im.size, (26, 28, 32))
        x, y = 30 + n * 100, 20 + n * 56
        a.im.paste(im, (x, y))
        a.rect(x, y, x + 760, y + 407, None, 0, PALE, 3)
    for n in range(4):
        a.arrow((820 + n * 100 - n * 0, 60 + n * 56), (850 + n * 100 + n * 18 - 0, 60 + n * 56), AMBER, 5) if n < 3 else None
    return a


# ---------------------------------------------------------------- interface
def slot(a, x, y, s, line=GREY, fill=(24, 26, 31), rad=14):
    a.rect(x, y, x + s, y + s, fill, rad, line, 5)


@card(6, 117, 122, 121)
def _(n):
    a = Art()
    if n == 121:
        for k, (c, m) in enumerate(((GREY, 0), (GREEN, 1), (BLUE, 2), (PURPLE, 3), (AMBER, 4))):
            x = 50 + k * 208
            slot(a, x, 190, 190, c, mix((24, 26, 31), c, .1 + .05 * k))
            gem(a, x + 95, 285, 44 + k * 3, c)
            for j in range(m):
                a.dot(x + 95 + (j - (m - 1) / 2) * 30, 420, 9, c)
            if k > 2:
                for cx, cy in ((x, 190), (x + 190, 190), (x, 380), (x + 190, 380)):
                    a.d.polygon([(cx, cy - 18), (cx + 18, cy), (cx, cy + 18), (cx - 18, cy)], c)
        return a
    if n == 122:
        for k in range(4):
            x = 60 + k * 258
            slot(a, x, 180, 226, AMBER if k == 0 else GREY, rad=30)
            cx, cy = x + 113, 293
            if k == 0:
                sword(a, cx - 30, cy + 34, 130, 40)
            elif k == 1:
                flame(a, cx, cy + 74, 120)
            elif k == 2:
                a.shape([(cx - 60, cy - 60), (cx, cy - 76), (cx + 60, cy - 60), (cx + 52, cy + 20), (cx, cy + 78), (cx - 52, cy + 20)], BLUE, bevel=30)
            else:
                for q in (0, 1):
                    a.put(a.mask(lambda d: d.rounded_rectangle((cx - (70, 24)[q], cy - (24, 70)[q], cx + (70, 24)[q], cy + (24, 70)[q]), 12, 255)), GREEN, line=5 if not q else 0, bevel=20)
        return a
    cols, rows, s = (4, 2, 220) if n == 6 else (7, 4, 122)
    x0, y0 = (W - cols * (s + 14)) // 2, (H - rows * (s + 14)) // 2
    for j in range(rows):
        for i in range(cols):
            x, y = x0 + i * (s + 14), y0 + j * (s + 14)
            k = i + j * cols
            slot(a, x, y, s, AMBER if n == 117 and k == 9 else (62, 66, 75))
            cx, cy = x + s / 2, y + s / 2
            q = s / 220
            t = k if n == 6 else {0: 0, 1: 1, 2: 2, 7: 3, 8: 5, 9: 4, 10: 6, 14: 7}.get(k, 9)
            if t == 0: sword(a, cx - 34 * q, cy + 36 * q, 150 * q, 42)
            elif t == 1: flask(a, cx, cy + 16 * q, 118 * q, RED)
            elif t == 2: gem(a, cx, cy, 66 * q, TEAL)
            elif t == 3: axe(a, cx - 24 * q, cy, 160 * q, 14)
            elif t == 4: a.ell(cx, cy, 64 * q, 64 * q, (240, 190, 80), bevel=24 * q); a.ring(cx, cy, 44 * q, tone(AMBER, -.4), max(3, int(6 * q)))
            elif t == 5: a.shape([(cx - 56 * q, cy - 58 * q), (cx, cy - 74 * q), (cx + 56 * q, cy - 58 * q), (cx + 48 * q, cy + 20 * q), (cx, cy + 74 * q), (cx - 48 * q, cy + 20 * q)], BLUE, bevel=30 * q)
            elif t == 6: a.box(cx - 52 * q, cy - 66 * q, cx + 52 * q, cy + 66 * q, PURPLE, 8, bevel=20 * q); a.ring(cx, cy, 24 * q, PALE, max(3, int(6 * q)))
            elif t == 7: flask(a, cx, cy + 16 * q, 118 * q, GREEN, False)
    return a


@card(113)
def _():
    a = Art()
    for y, v, g in ((90, 1, 0), (240, .5, .2), (390, .12, 0)):
        a.rect(150, y, 970, y + 90, (18, 19, 23), 20, PALE, 6)
        a.rect(164, y + 14, 164 + 792 * (v + g), y + 76, (236, 214, 190), 10)
        a.rect(164, y + 14, 164 + 792 * v, y + 76, RED, 10)
        a.rect(170, y + 20, 158 + 792 * v, y + 36, tone(RED, .5), 8)
        for k in range(1, 10):
            a.line([(164 + k * 79, y + 14), (164 + k * 79, y + 76)], (18, 19, 23), 4)
    return a


@card(114)
def _():
    a = Art()
    a.rect(120, 130, 1000, 470, (22, 24, 29), 30, AMBER, 7)
    a.rect(150, 160, 430, 440, (70, 96, 124), 20)
    b = Art((70, 96, 124))
    head(b, 560, 340, 270, hair=(120, 66, 60))
    a.im.paste(b.im.crop((424, 170, 696, 442)), (154, 164))
    a.rect(150, 160, 430, 440, None, 20, PALE, 6)
    for y, v, c in ((200, .8, RED), (280, .55, BLUE), (360, .35, GREEN)):
        a.rect(480, y, 960, y + 46, (12, 13, 16), 12)
        a.rect(486, y + 6, 486 + 468 * v, y + 40, c, 8)
    return a


@card(115)
def _():
    a = Art()
    for k, (x, y) in enumerate(((90, 90), (610, 90), (90, 340), (610, 340))):
        c = AMBER if k < 3 else (88, 90, 96)
        d = 14 if k == 2 else 0
        a.rect(x, y + 20, x + 420, y + 160, tone(c, -.75), 24)
        a.rect(x, y + d, x + 420, y + 136 + d, tone(c, -.15) if k == 2 else c, 24)
        if k in (0, 1):
            a.rect(x + 14, y + 10, x + 406, y + 24, tone(c, .6), 8)
        if k == 1:
            a.rect(x - 12, y - 12, x + 432, y + 172, None, 32, PALE, 7)
        s = (36, 26, 8) if k < 3 else (130, 132, 138)
        a.d.polygon([(x + 185, y + 38 + d), (x + 185, y + 100 + d), (x + 245, y + 69 + d)], s)
    return a


@card(116)
def _():
    a = Art()
    def panel(x, y, r, b):
        a.rect(x, y, r, b, (58, 46, 44), 26, (214, 170, 92), 12)
        for cx, cy in ((x, y), (r, y), (x, b), (r, b)):
            a.d.polygon([(cx, cy - 30), (cx + 30, cy), (cx, cy + 30), (cx - 30, cy)], (240, 204, 120), (90, 60, 30))
    panel(90, 180, 330, 420)
    for k in (170, 250):
        a.line([(k, 130), (k, 470)], BLUE, 4)
        a.line([(40, k + 90), (380, k + 90)], BLUE, 4)
    panel(520, 110, 1040, 500)
    a.arrow((410, 300), (460, 300))
    return a


@card(118)
def _():
    a = Art()
    g = noise(31, 5, 4)
    arr = np.zeros((H, W, 3), np.uint8)
    for lo, c in ((0, (62, 118, 150)), (.46, (206, 186, 134)), (.5, (108, 152, 90)), (.62, (78, 120, 82)), (.7, (140, 140, 146))):
        arr[g > lo] = c
    r = np.hypot(XX - 560, YY - 300)
    arr[r > 245] = (30, 32, 36)
    a.im = Image.fromarray(arr)
    a.ring(560, 300, 252, (214, 170, 92), 14)
    a.d.polygon([(560, 268), (584, 324), (560, 310), (536, 324)], PALE, (20, 20, 26))
    for x, y in ((450, 190), (690, 380), (650, 180)):
        a.dot(x, y, 13, RED if x == 690 else AMBER)
    return a


@card(119)
def _():
    from PIL import ImageFont
    a = scene(5)
    a.rect(70, 330, 1050, 560, (24, 24, 30, 240), 22, (214, 170, 92), 7)
    a.rect(110, 296, 360, 356, (214, 170, 92), 12)
    f = lambda s, b=False: ImageFont.truetype("segoeuib.ttf" if b else "segoeui.ttf", s)
    a.d.text((136, 300), "Guardião", (30, 22, 10), f(38, True))
    a.d.text((120, 386), "Só passa quem trouxer a maçã de ouro.", PALE, f(44))
    a.d.text((120, 454), "Você já ouviu essa canção?", PALE, f(44))
    a.d.polygon([(980, 500), (1012, 500), (996, 524)], AMBER)
    return a


@card(120)
def _():
    a = Art()
    for k, v in enumerate((0, .35, .75, 1)):
        x = 60 + k * 258
        slot(a, x, 185, 226, AMBER if v == 1 else GREY, rad=26)
        flame(a, x + 113, 380, 140)
        if v < 1:
            m = Image.new("RGBA", (216, 216))
            ImageDraw.Draw(m).pieslice((-60, -60, 276, 276), -90 + 360 * v, 270, (10, 11, 14, 190))
            a.im.paste(m, (x + 5, 190), m)
        else:
            a.glow(x + 113, 298, 170, AMBER, .35)
    return a


@card(190)
def _():
    a = scene(6)
    wood, gold = (92, 62, 48), (214, 170, 92)
    a.box(60, 60, 470, 540, wood, 22, bevel=20)
    a.rect(60, 60, 470, 540, None, 22, gold, 8)
    for k in range(4):
        y = 100 + k * 106
        a.box(96, y, 434, y + 80, AMBER if k == 0 else (130, 90, 64), 16, bevel=16)
        a.rect(190, y + 32, 380, y + 46, (50, 32, 20) if k == 0 else PALE, 6)
        a.dot(144, y + 39, 18, (50, 32, 20) if k == 0 else gold)
    a.man("Sword_Idle", 0, 800, 570, 470, 40, .5)
    return a


@card(191)
def _():
    from PIL import ImageFont
    a = Art()
    a.gradient((40, 50, 78), (96, 74, 104))
    f = ImageFont.truetype("seguibl.ttf", 150)
    a.shape([(150, 210), (300, 130), (560, 104), (820, 130), (970, 210), (990, 400), (820, 470), (560, 492), (300, 470), (130, 400)], (70, 44, 82), bevel=30)
    for off, c in ((10, (46, 24, 44)), (0, AMBER)):
        a.d.text((560, 290 + off), "AURORA", c, f, anchor="mm", stroke_width=10 if off else 0, stroke_fill=c)
    sword(a, 560, 160, 180, 0)
    return a


# ---------------------------------------------------------------- animação
@card(4)
def _():
    return strip("Sword_Attack", (0, .28, .48, .85), 75)[0]


@card(133)
def _():
    a, p = strip("Walk_Loop", (0, .13, .25, .38), 90, .45, 440)
    a.line([(30, 526), (1090, 526)], AMBER, 5)
    return a


@card(134)
def _():
    a, p = strip("Sprint_Loop", (0, .14, .3, .5), 90, .35, 420, 520)
    a.line([(30, 520), (1090, 520)], AMBER, 5)
    return a


@card(135)
def _():
    a = stage(530)
    for act, t, x, y in (("Jump_Start", .3, 130, 535), ("Jump_Start", .95, 340, 470), ("Jump_Loop", .3, 560, 370), ("Jump_Land", .05, 780, 480), ("Jump_Land", .3, 990, 535)):
        a.man(act, t, x, y, 330, 90, .4)
    a.line([(130, 250), (340, 160), (560, 60), (780, 170), (990, 290)], AMBER, 4, True, 14)
    return a


@card(136)
def _():
    a, p = strip("Sword_Attack", (.2, .42, .5, .8), 70, .35, 400, 480)
    for k, w in enumerate((250, 50, 50, 300)):
        a.rect(140 + k * 280 - w * .4, 530, 140 + k * 280 + w * .4, 560, AMBER if w > 100 else BLUE, 8)
    return a


@card(137)
def _():
    a = stage(540)
    a.man("Idle_Loop", 0, 300, 548, 500, 30, .5)
    p = a.man("Idle_Loop", .5, 800, 548, 508, 30, .5)
    a.arrow((560, 330), (560, 220), AMBER, 8)
    a.arrow((560, 380), (560, 480), AMBER, 8)
    return a


@card(139)
def _():
    a = Art()
    for k, e in enumerate((1.0, .5, .08, .5, 1.0)):
        x = 122 + k * 219
        b = Art((240, 200, 172))
        head(b, 560, 300, 640, eyes=e, cut=False)
        im = b.im.crop((290, 180, 560, 460)).resize((200, 207))
        a.im.paste(im, (x - 100, 170))
        a.rect(x - 100, 170, x + 100, 377, None, 0, GREY, 4)
        a.rect(x - (70 if k == 2 else 30), 420, x + (70 if k == 2 else 30), 440, AMBER, 6)
    return a


@card(140)
def _():
    a = Art()
    a.ring(560, 310, 205, (62, 66, 75), 6)
    for k in range(6):
        t = -math.pi / 2 + k * math.pi / 3
        a.man("Walk_Loop", k / 6, 560 + 330 * math.cos(t), 372 + 188 * math.sin(t), 190, 90, .5)
    a.arrow((620, 250), (640, 275), AMBER, 8)
    a.d.arc((470, 220, 650, 400), 60, 330, AMBER, 9)
    return a


@card(141)
def _():
    a = Art()
    for y, xs, c in ((190, np.linspace(100, 1020, 9), RED), (410, 100 + 920 * (0.5 - 0.5 * np.cos(np.linspace(0, math.pi, 9))), GREEN)):
        a.line([(100, y + 70), (1020, y + 70)], (62, 66, 75), 4)
        for x in xs:
            a.ell(x, y, 40, 40, c, bevel=30)
    return a


@card(142)
def _():
    a, p = strip("Hit_Chest", (0, .2, .45, .9), 80, .4, 430)
    x, y = p[1]["Peito"]
    for k in range(10):
        q = k * .628
        a.line([(x + 40 + 34 * math.cos(q), y + 40 + 34 * math.sin(q)), (x + 40 + 80 * math.cos(q), y + 40 + 80 * math.sin(q))], AMBER, 7)
    return a


@card(182)
def _():
    a = Art()
    for k, w in enumerate((60, 20, -60, -20)):
        x = 150 + k * 270
        q = [(x, 90), (x + w * .6, 200), (x + w * (1 if k % 2 == 0 else -1), 320), (x - w * .8 if k % 2 else x + w * 1.5, 480)]
        a.tube(q, 26, 6, ROSE)
        a.dot(x, 90, 18)
    a.line([(60, 90), (1060, 90)], (62, 66, 75), 4)
    return a


@card(183)
def _():
    a = stage(530)
    for k, t in enumerate(np.linspace(0, .95, 5)):
        x = 130 + k * 215
        key = k % 2 == 0
        a.man("Sword_Attack", t, x, 535, 340, 75, .35, tint=None if key else (74, 80, 92))
        a.dot(x, 90, 24 if key else 13, AMBER if key else GREY)
    a.line([(130, 90), (990, 90)], (*GREY, 120), 3)
    return a


@card(184)
def _():
    a = stage(530)
    a.man("Walk_Loop", 0, 250, 535, 440, 90, .4, alpha=110)
    a.man("Walk_Loop", 0, 340, 535, 440, 90, .4)
    a.arrow((190, 565), (330, 565), RED, 7)
    a.mark(300, 60, False)
    a.man("Walk_Loop", 0, 830, 535, 440, 90, .4)
    a.dot(888, 527, 13, GREEN)
    a.mark(830, 60, True)
    return a


@card(185)
def _():
    a = Art((98, 146, 84))
    for i in range(6):
        for j in range(4):
            a.pixels(turf(i * 3 + j, tufts=4), turfpal(), i * 192, j * 192, 12)
    for k, yaw in enumerate((0, 45, 90, 135, 180)):
        x = 130 + k * 215
        a.shadow(x, 420, 60, 18, 120, 8)
        a.man("Walk_Loop", 0, x, 400, 330, yaw, .9, 42)
    return a


# ---------------------------------------------------------------- efeitos
def flame(a, x, y, s, lean=0, seed=0):
    r = np.random.default_rng(seed)
    for k, c in ((1, (222, 84, 48)), (.72, (246, 150, 54)), (.42, (255, 226, 140))):
        w, h = s * .42 * k, s * 1.15 * k
        a.d.polygon(curve([(x - w * .5, y), (x - w, y - h * .28), (x - w * .55 + lean * .3, y - h * .58), (x - w * .3 + lean * .5, y - h * .5), (x + lean, y - h), (x + w * .35 + lean * .5, y - h * .55), (x + w * .75 + lean * .3, y - h * .62), (x + w, y - h * .25), (x + w * .5, y)], True), c)


@card(12)
def _():
    a = Art((20, 20, 26))
    for k, x in enumerate((130, 380, 660, 960)):
        if k == 0:
            a.dot(x, 300, 30, (255, 252, 236))
        elif k == 1:
            pts = [(x + (150 if i % 2 else 66) * math.cos(i * .3927), 300 + (150 if i % 2 else 66) * math.sin(i * .3927)) for i in range(16)]
            a.d.polygon(pts, AMBER)
            a.dot(x, 300, 60, (255, 250, 226))
        elif k == 2:
            for i in range(9):
                q = i * .698
                a.ell(x + 86 * math.cos(q), 300 + 86 * math.sin(q), 52, 52, (236, 128, 60), bevel=40, line=0)
            a.dot(x, 300, 56, (20, 20, 26))
        else:
            for i in range(9):
                q = i * .698 + .3
                a.ell(x + 116 * math.cos(q), 290 + 110 * math.sin(q), 14 + i * 3, 12 + i * 3, (124, 118, 122), bevel=30, line=0)
    return a


@card(143)
def _():
    a = Art((24, 22, 28))
    for k in range(4):
        x = 150 + k * 272
        a.glow(x, 380, 190, (230, 110, 50), .5)
        flame(a, x, 530, 330, (-34, 26, 40, -20)[k])
        a.dot(x + (-20, 30, 50, 10)[k], (150, 120, 96, 70)[k], (0, 16, 12, 7)[k], (246, 150, 54))
    return a


@card(144, 150)
def _(n):
    a = stage(530)
    if n == 150:
        a.man("Jog_Fwd_Loop", .3, 850, 535, 420, 90, .4)
        for x, y, r in ((700, 505, 40), (640, 490, 34), (590, 470, 26), (545, 452, 16), (660, 520, 26)):
            a.ell(x, y, r * 1.3, r, (184, 166, 138), bevel=34, line=0)
        a.arrow((470, 500), (330, 480), AMBER, 6)
        return a
    for k in range(5):
        x, s = 110 + k * 225, (30, 56, 78, 70, 40)[k]
        y = 500 - k * 72
        for i in range(1 + min(k, 3)):
            q = i * 2.1 + k
            f = 0 if k < 2 else s * .55
            a.ell(x + f * math.cos(q), y + f * math.sin(q), s * (.9 - .1 * k), s * (.86 - .1 * k), mix((186, 180, 178), (92, 94, 102), k / 5), bevel=60, line=0)
    return a


@card(145)
def _():
    a = Art((22, 22, 28))
    r = np.random.default_rng(8)
    a.glow(300, 420, 300, (240, 140, 60), .7)
    for _ in range(44):
        q, v = r.uniform(-1.35, .1), r.uniform(200, 760)
        pts = [(300 + v * math.cos(q) * t, 420 + v * math.sin(q) * t + 420 * t * t) for t in (r.uniform(.25, .8),)]
        t = r.uniform(.2, .8)
        f = lambda t: (300 + v * math.cos(q) * t, 420 + v * math.sin(q) * t + 380 * t * t)
        a.line([f(t), f(t + .07)], mix((255, 246, 210), (230, 90, 50), t), int(9 - 7 * t))
    a.dot(300, 420, 26, (255, 250, 230))
    return a


def bolt(a, p, q, seed, w=9):
    r = np.random.default_rng(seed)
    n = 9
    pts = [(p[0] + (q[0] - p[0]) * k / n + (r.uniform(-46, 46) if 0 < k < n else 0), p[1] + (q[1] - p[1]) * k / n + (r.uniform(-26, 26) if 0 < k < n else 0)) for k in range(n + 1)]
    a.line(pts, (92, 140, 246), w * 2 + 6)
    a.line(pts, (246, 250, 255), w)
    return pts


@card(146)
def _():
    a = Art((20, 22, 38))
    a.glow(560, 300, 460, (80, 110, 230), .6)
    pts = bolt(a, (520, 20), (600, 540), 3, 12)
    bolt(a, pts[3], (300, 380), 5, 5)
    bolt(a, pts[5], (860, 480), 6, 5)
    a.d.ellipse((480, 526, 720, 566), (190, 212, 255))
    return a


@card(147)
def _():
    a = Art()
    a.gradient((88, 120, 130), (56, 90, 104))
    a.d.rectangle((350, 0, 770, 470), (86, 160, 190))
    for x in range(360, 770, 22):
        a.line([(x, 0), (x + (x * 7 % 9) - 4, 460)], ((170, 214, 226), (120, 184, 206), (220, 240, 244))[x // 22 % 3], 8)
    for x, c in ((180, (92, 88, 92)), (930, (92, 88, 92))):
        a.shape([(x - 190, -20), (x + 170, -20), (x + 160, 300), (x + 190, 470), (x - 190, 490)], c, bevel=60)
    a.d.rectangle((0, 470, W, H), (62, 128, 160))
    r = np.random.default_rng(3)
    for _ in range(26):
        a.ell(r.integers(330, 800), r.integers(440, 510), r.integers(22, 48), r.integers(16, 34), (226, 240, 244), bevel=30, line=0)
    return a


@card(148)
def _():
    a = stage(540)
    p = a.man("Sword_Attack", .5, 470, 545, 500, 80, .35)
    hx, hy = p["Mão D"]
    m = a.mask(lambda d: (d.pieslice((470 - 370, 280 - 330, 470 + 370, 280 + 330), -110, 30, 255), d.pieslice((470 - 330, 300 - 270, 470 + 250, 300 + 300), -120, 40, 0)))
    a.im.paste((250, 226, 170), (0, 0), Image.fromarray(m))
    sword(a, hx + 40, hy + 6, 220, 100)
    return a


@card(149)
def _():
    a = Art((24, 22, 36))
    a.glow(560, 400, 460, (110, 90, 230), .7)
    for r, w in ((400, 8), (340, 4), (190, 6)):
        a.d.ellipse((560 - r, 420 - r * .34, 560 + r, 420 + r * .34), outline=(190, 170, 255), width=w)
    pts = [(560 + 340 * math.cos(k * 2.0944 - .5), 420 + 116 * math.sin(k * 2.0944 - .5)) for k in range(3)]
    a.line(pts + [pts[0]], (190, 170, 255), 5)
    for k in range(12):
        x = 560 + 370 * math.cos(k * .5236)
        y = 420 + 126 * math.sin(k * .5236)
        a.line([(x, y), (x, y - 50 - k * 17 % 60)], (226, 216, 255), 6)
    a.man("Spell_Simple_Idle_Loop", 0, 560, 440, 330, 40, .5)
    return a


@card(152)
def _():
    a = Art((22, 26, 34))
    a.floor(540, (32, 38, 48))
    a.glow(560, 320, 360, (70, 190, 200), .8)
    a.man("Idle_Loop", 0, 560, 545, 420, 30, .5, sides=False)
    a.d.ellipse((330, 60, 790, 560), (110, 220, 230, 44), (170, 244, 246), 7)
    a.d.arc((360, 90, 760, 530), 190, 265, (240, 255, 255), 12)
    return a


@card(188)
def _():
    a = stage(530)
    c = (188, 120, 84)
    pot = lambda x: [(x - 60, 230), (x + 60, 230), (x + 50, 280), (x + 120, 400), (x + 70, 526), (x - 70, 526), (x - 120, 400), (x - 50, 280)]
    a.shape(pot(180), c, bevel=60)
    a.shape(pot(520), c, bevel=60)
    a.line([(480, 260), (530, 330), (490, 390), (560, 450), (520, 520)], tone(c, -1), 7)
    a.line([(530, 330), (600, 350)], tone(c, -1), 6)
    r = np.random.default_rng(2)
    for k in range(13):
        q = -k * .26
        x, y = 890 + 190 * math.cos(q) * r.uniform(.4, 1), 440 + 250 * math.sin(q) * r.uniform(.5, 1)
        s = r.uniform(18, 46)
        a.shape([(x + s * math.cos(t), y + s * math.sin(t) * .8) for t in np.sort(r.uniform(0, 6.28, 4))], c, False, bevel=16)
    a.shape([(830, 526), (850, 440), (960, 470), (970, 526)], c, False, bevel=30)
    return a


# ---------------------------------------------------------------- estilos
def subject():
    a = Art()
    a.gradient((118, 170, 206), (232, 224, 190))
    a.dot(850, 150, 62, (255, 236, 170))
    a.d.polygon([(0, 420), (300, 330), (620, 400), (900, 340), (1120, 400), (1120, 600), (0, 600)], (120, 164, 140))
    a.d.polygon([(0, 500), (400, 440), (1120, 520), (1120, 600), (0, 600)], (84, 130, 88))
    a.tree(330, 520, 420)
    a.house(780, 530, 300)
    return a


@card(153, 154, 155, 156, 157, 158, 159, 160, 161, 166)
def _(n):
    import cv2
    a = subject()
    src = np.array(a.im)
    grey = np.array(a.im.convert("L")).astype(np.float32)
    paper = noise(2, 120, 2)
    if n in (153, 166):
        wash = cv2.bilateralFilter(src, 0, 60, 14)
        k = noise(8, 7, 4)[..., None]
        out = wash * .62 + 255 * .38
        out = out + (255 - out) * (np.clip(k - .42, 0, 1) * 1.5)
        e = cv2.GaussianBlur(cv2.Canny(cv2.GaussianBlur(src, (0, 0), 3), 40, 90), (0, 0), 2)[..., None] / 255
        out = out * (1 - e * .4) * (.93 + .08 * paper[..., None])
        fade = np.clip(np.minimum.reduce([XX, W - XX, YY, H - YY]) / 60 + (noise(5, 14, 3) - .5) * 3, 0, 1)[..., None]
        out = out * fade + 246 * (1 - fade)
    elif n in (154, 159):
        out = src.copy()
        r = np.random.default_rng(1)
        size = 26 if n == 154 else 40
        base = src.copy()
        im = Image.fromarray(cv2.GaussianBlur(src, (0, 0), 9))
        d = ImageDraw.Draw(im)
        for s, cnt in ((size, 1800), (size // 2, 5200), (size // 4, 9000)):
            for _ in range(cnt):
                x, y = int(r.integers(0, W)), int(r.integers(0, H))
                c = tuple(int(v) for v in np.clip(base[y, x] + r.integers(-10, 11), 0, 255))
                q = r.uniform(-.7, .3) if n == 159 else r.uniform(-.2, .2)
                d.line([(x - s * math.cos(q), y - s * math.sin(q)), (x + s * math.cos(q), y + s * math.sin(q))], c, max(2, s // 2))
        out = np.array(im)
    elif n == 155:
        out = src
    elif n == 156:
        b = Art()
        b.im.paste((150, 200, 214), (0, 0, W, H))
        b.dot(850, 170, 90, (255, 214, 120))
        b.d.polygon([(0, 440), (300, 330), (640, 440), (900, 350), (1120, 420), (1120, 600), (0, 600)], (112, 172, 150))
        b.d.rectangle((0, 510, W, H), (66, 128, 110))
        b.d.rectangle((310, 330, 344, 520), (120, 84, 72))
        b.dot(327, 260, 130, (60, 142, 108))
        b.d.pieslice((197, 130, 457, 390), -90, 90, (48, 120, 94))
        b.d.rectangle((670, 380, 900, 530), (246, 232, 206))
        b.d.polygon([(640, 390), (785, 250), (930, 390)], (222, 96, 78))
        b.d.rectangle((760, 440, 810, 530), (120, 84, 72))
        return b
    elif n in (157, 160):
        t = grey / 255
        if n == 157:
            lines = (np.sin((YY + 10 * np.sin(XX / 60)) * .62) * .5 + .5)
            lines2 = (np.sin((XX * .7 + YY * .7) * .55) * .5 + .5)
            ink = (lines > t * 1.15) | ((t < .45) & (lines2 > t * 1.7))
        else:
            ink = (t < .34) | ((t < .5) & (np.sin((XX + YY) * .45) > .2))
        edge = cv2.dilate(cv2.Canny(cv2.GaussianBlur(src, (0, 0), 1.4), 50, 110), np.ones((4, 4)))
        ink |= edge > 0
        out = np.where(ink[..., None], (36, 32, 36), (238, 230, 212))
    elif n == 158:
        u = XX + 34 * np.sin(YY / 78)
        v = YY + 24 * np.sin(XX / 105)
        out = cv2.remap(src, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        hsv = cv2.cvtColor(out, cv2.COLOR_RGB2HSV).astype(int)
        hsv[..., 1] = np.clip(hsv[..., 1] * 1.5, 0, 255)
        out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)
    elif n == 161:
        b = Art((206, 218, 214))
        def cut(pts, c):
            m = b.mask(lambda d: d.polygon(pts, 255))
            sh = Image.fromarray(m).filter(ImageFilter.GaussianBlur(7))
            b.im.paste(tuple(int(v * .45) for v in c), (7, 10), sh.point(lambda v: v * 6 // 10))
            tex = np.array(c) * (.92 + .14 * paper[..., None])
            b.im.paste(Image.fromarray(tex.clip(0, 255).astype(np.uint8)), (0, 0), Image.fromarray(m))
        circ = lambda x, y, r, k=14: [(x + r * math.cos(i * 6.283 / k), y + r * math.sin(i * 6.283 / k)) for i in range(k)]
        cut(circ(850, 160, 84), (240, 196, 104))
        cut([(0, 420), (260, 310), (600, 420), (900, 330), (1120, 410), (1120, 600), (0, 600)], (132, 164, 150))
        cut([(312, 520), (320, 300), (346, 300), (356, 520)], (130, 90, 70))
        cut(circ(330, 250, 126, 11), (92, 138, 96))
        cut(circ(270, 310, 76, 9), (112, 156, 104))
        cut([(660, 380), (900, 376), (906, 540), (656, 536)], (236, 218, 186))
        cut([(630, 392), (780, 244), (936, 386)], (196, 92, 76))
        cut([(0, 510), (500, 486), (1120, 516), (1120, 600), (0, 600)], (84, 122, 90))
        return b
    a.im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
    if n == 166:
        b = subject()
        a.im.paste(b.im.crop((0, 0, 556, H)), (0, 0))
        a.rect(554, 0, 566, H, (24, 26, 30))
    return a


@card(162)
def _():
    a = Art()
    a.rect(50, 40, 470, 560, (40, 43, 49), 18)
    a.man("Idle_Loop", 0, 250, 545, 470, 30, .6)
    for k, c in enumerate(((198, 92, 78), (92, 154, 108), (86, 128, 196), (214, 170, 96))):
        for j, t in enumerate((-.8, -.3, 0, .5)):
            a.rect(520 + j * 68, 50 + k * 70, 582 + j * 68, 112 + k * 70, tone(c, t), 8)
    a.ball(940, 185, 110, color=(196, 180, 164))
    a.arrow((830, 60), (868, 100), AMBER, 6)
    for k, w in enumerate((3, 7, 13)):
        a.line([(530, 390 + k * 50), (780, 380 + k * 50)], PALE, w)
    a.pixels(orb("limpo"), shades((110, 160, 210)), 850, 350, 8)
    return a


# ---------------------------------------------------------------- produção
@card(164)
def _():
    a = stage(545)
    p = a.man("Sword_Idle", 0, 280, 548, 500, 50, .4)
    b = Art()
    b.man("Sword_Idle", 0, 280, 548, 500, 50, .4)
    for (k, r), x, y in ((("Rosto", 60), 720, 160), (("Mão D", 46), 960, 160), (("Pé E", 52), 720, 430), (("Quadril", 54), 960, 430)):
        cx, cy = p[k]
        im = b.im.crop((int(cx - r), int(cy - r), int(cx + r), int(cy + r))).resize((210, 210), Image.Resampling.LANCZOS)
        a.im.paste(im, (x - 105, y - 105))
        a.rect(x - 105, y - 105, x + 105, y + 105, None, 0, AMBER, 5)
        a.rect(cx - r, cy - r, cx + r, cy + r, None, 0, AMBER, 4)
    return a


@card(165)
def _():
    a = Art()
    for k, c in enumerate(((198, 80, 72), (84, 134, 196), (96, 160, 104), (206, 160, 76))):
        x = 60 + k * 258
        slot(a, x, 180, 226, AMBER if k == 1 else (62, 66, 75))
        flask(a, x + 113, 310, 150, c)
    return a


@card(167)
def _():
    a = Art()
    for k in range(3):
        x = k * 376
        if k == 0:
            for j in range(20):
                for i in range(13):
                    a.d.rectangle((x + i * 30, j * 30, x + i * 30 + 29, j * 30 + 29), (150, 150, 154) if (i + j) % 2 else (110, 110, 114))
        else:
            a.rect(x, 0, x + 368, H, (240, 238, 232) if k == 1 else (22, 22, 28))
        flask(a, x + 184, 310, 270, PURPLE)
    a.rect(368, 0, 376, H, (30, 32, 36))
    a.rect(744, 0, 752, H, (30, 32, 36))
    return a


@card(168)
def _():
    a = Art()
    for k, t in enumerate((0, .3, .6)):
        x = 200 + k * 360
        a.rect(x - 160, 40, x + 160, 560, (40, 43, 49), 0, (70, 75, 86), 4)
        a.man("Jog_Fwd_Loop", t, x, 510, 400, 90, .4)
        a.line([(x - 30, 512), (x + 30, 512)], AMBER, 6)
        a.line([(x, 482), (x, 542)], AMBER, 6)
        a.dot(x, 512, 10)
    return a


@card(169)
def _():
    a = Art()
    for k in range(8):
        x, y = 40 + k % 4 * 262, 26 + k // 4 * 278
        a.rect(x, y, x + 252, y + 268, (40, 43, 49), 0, (70, 75, 86), 3)
        a.man("Walk_Loop", k / 8, x + 126, y + 250, 238, 90, .5)
        a.line([(x + 12, y + 250), (x + 240, y + 250)], (*AMBER, 160), 3)
    return a


@card(170)
def _():
    a = Art()
    b = Art()
    flask(b, 280, 320, 330, (168, 130, 150))
    flask(b, 840, 320, 330, (206, 60, 96))
    a.im = b.im
    a.arrow((500, 330), (610, 330), AMBER, 8)
    for k in range(4):
        a.rect(110 + k * 90, 540, 190 + k * 90, 580, tone((168, 130, 150), -.6 + k * .4), 6)
        a.rect(670 + k * 90, 540, 750 + k * 90, 580, tone((206, 60, 96), -.6 + k * .4), 6)
    return a


@card(172)
def _():
    a = Art()
    a.shape([(250, 170), (470, 170), (520, 220), (870, 220), (870, 540), (250, 540)], (206, 160, 84), False, bevel=20)
    for k, (x, y) in enumerate(((330, 90), (520, 60), (710, 90))):
        a.rect(x, y, x + 150, y + 180, PALE, 8)
        if k == 0: gem(a, x + 75, y + 74, 46, TEAL)
        elif k == 1: flask(a, x + 75, y + 84, 84, RED)
        else: sword(a, x + 50, y + 104, 110, 40)
    a.shape([(210, 290), (900, 290), (860, 550), (250, 550)], (232, 186, 104), False, bevel=20)
    a.mark(556, 420, True)
    return a


@card(192)
def _():
    a = stage(545)
    a.rect(50, 50, 380, 530, (40, 43, 49), 16)
    a.man("Idle_Loop", 0, 215, 520, 400, 25, .6, sides=False)
    a.rect(420, 50, 700, 530, (40, 43, 49), 16)
    a.man("Sprint_Loop", .1, 560, 500, 350, 90, .4)
    a.line([(386, 290), (414, 290)], PALE, 8)
    a.line([(400, 276), (400, 304)], PALE, 8)
    a.arrow((716, 290), (750, 290), AMBER, 8)
    a.rect(790, 50, 1080, 530, (56, 48, 34), 16, AMBER, 5)
    a.man("Sprint_Loop", .1, 935, 505, 370, 90, .6, sides=False)
    return a


# ---------------------------------------------------------------- pixel art por letras
KID = [
    "......kkkkkk......",
    "....kkGGgggdkk....",
    "...kGGggggggddk...",
    "..kGGgggggggdddk..",
    "..kGggggggggdddk..",
    ".kkkkkkkkkkkkkkkk.",
    ".kddddddddddddddk.",
    "..kkhSSSSSSSShkk..",
    "...khSSSSSSSShk...",
    "...kSSkSSSSkSSk...",
    "...kSSkSSSSkSsk...",
    "...kSpSSSSSSpsk...",
    "....kSSSkkSSsk....",
    ".....kksssskk.....",
    "....kYYyyyyook....",
    "...kYYyyyyyyook...",
    "...kYkyyyyyykok...",
    "...kSkyyyyyyksk...",
    "...kkkbbbbbbkkk...",
    ".....kBBkkBbk.....",
    ".....kBBkkBbk.....",
    "....kLLlkkLllk....",
    "....kkkkkkkkkk....",
]
KIDPAL = {
    "k": (38, 28, 48), "G": (150, 214, 130), "g": (96, 170, 96), "d": (58, 118, 88), "h": (120, 74, 50),
    "S": (250, 214, 184), "s": (222, 164, 138), "p": (240, 150, 140), "Y": (255, 226, 130), "y": (242, 184, 75),
    "o": (196, 124, 58), "b": (120, 74, 50), "B": (96, 110, 170), "L": (170, 110, 70), "l": (126, 78, 54),
}


@card(193)
def _():
    from PIL import ImageFont

    a = Art()
    font = ImageFont.load_default(20)
    for j, row in enumerate(KID):
        for i, ch in enumerate(row):
            a.d.text((90 + i * 22, 58 + j * 21), ch, KIDPAL.get(ch, (78, 82, 90)) if ch != "k" else PALE, font)
    a.arrow((520, 300), (600, 300), AMBER, 10)
    a.pixels(KID, KIDPAL, 660, 58, 21)
    return a


@card(194)
def _():
    a = Art()
    fill = {c: BLUE for c in KIDPAL}
    flat = dict(KIDPAL, G=KIDPAL["g"], d=KIDPAL["g"], s=KIDPAL["S"], p=KIDPAL["S"], Y=KIDPAL["y"], o=KIDPAL["y"], L=KIDPAL["l"])
    for k, pal in enumerate((fill, flat, KIDPAL)):
        a.pixels(KID, pal, 50 + k * 362, 104, 17)
        if k: a.arrow((k * 362 - 2, 300), (k * 362 + 46, 300), AMBER, 8)
    a.line([(203, 70), (203, 540)], AMBER, 4, dash=12)
    return a


@card(195)
def _():
    a = stage(540)
    for k, yaw in enumerate((0, 90, 180)):
        a.man("Idle_Loop", 0, 210 + k * 350, 545, 490, yaw, .6)
    for y in (152, 236, 365, 540):
        a.line([(40, y), (1080, y)], AMBER, 3, dash=12)
    return a


@card(196)
def _():
    a = stage(500)
    for k in range(6):
        a.man("Walk_Loop", k / 6, 105 + k * 182, 505, 330, 90, .6)
    a.line([(20, 500), (1100, 500)], AMBER, 5)
    return a

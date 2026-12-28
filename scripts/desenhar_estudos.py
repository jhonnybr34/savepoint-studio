"""Desenha as ilustrações dos estudos universais em assets/estudos.

Cada imagem demonstra a técnica da ficha. As poses vêm do boneco 3D (CC0).
Uso: python scripts/desenhar_estudos.py [números]
"""

import colorsys
import math
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from savepoint.animacao import boneco  # noqa: E402

W, H = 1120, 600
BG = (30, 32, 36)
AMBER, BLUE, ORANGE = (242, 184, 75), (96, 170, 240), (248, 150, 86)
GREEN, RED, PALE, GREY = (126, 200, 140), (226, 104, 92), (236, 232, 222), (120, 125, 134)
TEAL, ROSE, PURPLE, BROWN = (84, 164, 160), (222, 128, 150), (142, 112, 196), (148, 98, 62)
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def tone(c, k):
    """k<0 escurece para o frio, k>0 clareia para o quente."""
    h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in c[:3]))
    if k < 0:
        t = -k
        h = h + (0.68 - h if 0.18 < h < 0.98 else -0.06 if h < 0.18 else 0) * 0.16 * t
        r = colorsys.hsv_to_rgb(h % 1, min(1, s * (1 + 0.25 * t)), v * (1 - 0.66 * t))
        return tuple(round(x * 255) for x in r)
    return mix(c, (255, 246, 214), 0.62 * k)


def curve(pts, closed=False, n=14):
    p = [np.array(q, float) for q in pts]
    m = len(p)
    out = []
    for i in range(m if closed else m - 1):
        get = (lambda k: p[k % m]) if closed else (lambda k: p[min(max(k, 0), m - 1)])
        a, b, c, d = get(i - 1), get(i), get(i + 1), get(i + 2)
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    if not closed:
        out.append(p[-1])
    return [tuple(q) for q in out]


def noise(seed, cells=6, octaves=4, w=W, h=H):
    r = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    amp = total = 1.0
    out *= 0
    total = 0
    for o in range(octaves):
        k = cells * 2**o
        g = r.random((max(2, k * h // w + 2), k + 2)).astype(np.float32)
        out += amp * cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)
        total += amp
        amp *= 0.5
    return out / total


class Art:
    def __init__(self, bg=BG):
        self.im = Image.new("RGB", (W, H), bg)
        self.r = np.random.default_rng(7)

    @property
    def d(self):
        return ImageDraw.Draw(self.im, "RGBA")

    def gradient(self, a, b, box=(0, 0, W, H)):
        x, y, r, s = box
        t = np.linspace(0, 1, s - y)[:, None, None]
        arr = np.array(a) * (1 - t) + np.array(b) * t
        self.im.paste(Image.fromarray(np.repeat(arr, r - x, 1).astype(np.uint8)), (x, y))

    def mask(self, fn):
        m = Image.new("L", (W, H))
        fn(ImageDraw.Draw(m))
        return np.array(m)

    def put(self, mask, color, bevel=46, line=5, steps=(-0.75, -0.3, 0, 0.42), light=(-0.55, -0.72, 0.5), gloss=0, soft=False):
        """Volume com tons de borda nítida e contorno na cor da própria peça."""
        m = (mask > 127).astype(np.uint8)
        if not m.any():
            return
        if line:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (line * 2 + 1,) * 2)
            self.im.paste(tone(color, -1.15), (0, 0), Image.fromarray(cv2.dilate(m, k) * 255))
        dist = cv2.distanceTransform(m, cv2.DIST_L2, 5)
        q = np.clip(dist / bevel, 0, 1)
        h = np.sqrt(np.clip(1 - (1 - q) ** 2, 0, 1)) * bevel
        h = cv2.GaussianBlur(h, (0, 0), max(2, bevel / 9))
        gy, gx = np.gradient(h)
        n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        lit = n @ (np.array(light) / np.linalg.norm(light))
        flat = light[2] / np.linalg.norm(light)
        if soft:
            t = np.clip((lit - flat) / (1 - flat) * 0.6, 0, 1) + np.clip((lit - flat) / (flat + 0.5), -1, 0)
            keys = np.linspace(-1, 1, 21)
            table = np.array([tone(color, k * 0.8) for k in keys], float)
            idx = np.clip((t + 1) * 10, 0, 19.99)
            lo = idx.astype(int)
            col = table[lo] + (table[lo + 1] - table[lo]) * (idx - lo)[..., None]
        else:
            cuts = [flat - 0.62, flat - 0.24, flat + 0.24]
            level = sum((lit > c).astype(int) for c in cuts)
            col = np.array([tone(color, k) for k in steps], float)[level]
        if gloss:
            col[lit > 1 - gloss] = (255, 252, 240)
        arr = np.array(self.im)
        arr[m > 0] = col[m > 0]
        self.im = Image.fromarray(arr.astype(np.uint8))

    def shape(self, pts, color, smooth=True, **k):
        q = curve(pts, True) if smooth else pts
        self.put(self.mask(lambda d: d.polygon([tuple(p) for p in q], 255)), color, **k)

    def ell(self, x, y, a, b, color, **k):
        self.put(self.mask(lambda d: d.ellipse((x - a, y - b, x + a, y + b), 255)), color, **k)

    def box(self, x, y, r, b, color, rad=0, **k):
        self.put(self.mask(lambda d: d.rounded_rectangle((x, y, r, b), rad, 255)), color, **k)

    def tube(self, pts, a, b, color, **k):
        q = curve(pts, n=26)

        def draw(d):
            for i, (x, y) in enumerate(q):
                r = a + (b - a) * i / len(q)
                d.ellipse((x - r, y - r, x + r, y + r), 255)

        k.setdefault("bevel", max(a, b))
        self.put(self.mask(draw), color, **k)

    def line(self, pts, color=AMBER, width=6, smooth=False, dash=0):
        q = curve(pts) if smooth else pts
        d = self.d
        if dash:
            dense = curve(q, n=30)
            step = 0
            last = dense[0]
            for p in dense[1:]:
                step += math.dist(last, p)
                if step % (dash * 2) < dash:
                    d.line([last, p], color, width)
                last = p
            return
        d.line([tuple(p) for p in q], color, width, joint="curve")
        for p in (q[0], q[-1]):
            d.ellipse((p[0] - width / 2, p[1] - width / 2, p[0] + width / 2, p[1] + width / 2), color)

    def arrow(self, a, b, color=AMBER, width=6):
        self.line([a, b], color, width)
        t = math.atan2(b[1] - a[1], b[0] - a[0])
        s = width * 3.4
        self.d.polygon([(b[0] + s * 0.7 * math.cos(t), b[1] + s * 0.7 * math.sin(t))]
                       + [(b[0] + s * math.cos(t + q), b[1] + s * math.sin(t + q)) for q in (2.4, -2.4)], color)

    def ring(self, x, y, r, color=AMBER, width=6):
        self.d.ellipse((x - r, y - r, x + r, y + r), outline=color, width=width)

    def dot(self, x, y, r, color=AMBER):
        self.d.ellipse((x - r, y - r, x + r, y + r), color)

    def rect(self, x, y, r, b, color, rad=0, line=None, width=4):
        self.d.rounded_rectangle((x, y, r, b), rad, color, line, width)

    def mark(self, x, y, ok):
        self.dot(x, y, 25, GREEN if ok else RED)
        d = self.d
        if ok:
            d.line([(x - 11, y + 1), (x - 3, y + 10), (x + 12, y - 9)], (20, 30, 24), 7, joint="curve")
        else:
            d.line([(x - 9, y - 9), (x + 9, y + 9)], (40, 16, 14), 7)
            d.line([(x + 9, y - 9), (x - 9, y + 9)], (40, 16, 14), 7)

    def glow(self, x, y, r, color, power=1.0):
        t = np.clip(1 - np.hypot(XX - x, YY - y) / r, 0, 1) ** 2 * power
        arr = np.array(self.im, float)
        self.im = Image.fromarray((255 - (255 - arr) * (1 - t[..., None] * np.array(color) / 255)).clip(0, 255).astype(np.uint8))

    def shadow(self, x, y, a, b, alpha=120, blur=14):
        m = Image.new("L", (W, H))
        ImageDraw.Draw(m).ellipse((x - a, y - b, x + a, y + b), fill=alpha)
        self.im.paste((8, 9, 12), (0, 0), m.filter(ImageFilter.GaussianBlur(blur)))

    def floor(self, y=520, color=(42, 45, 51)):
        self.d.rectangle((0, y, W, H), color)

    def pixels(self, rows, pal, x, y, k, grid=False):
        d = self.d
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch in pal:
                    d.rectangle((x + i * k, y + j * k, x + i * k + k - 1, y + j * k + k - 1), pal[ch])
        if grid:
            for i in range(len(rows[0]) + 1):
                d.line([(x + i * k, y), (x + i * k, y + len(rows) * k)], (255, 255, 255, 26))
            for j in range(len(rows) + 1):
                d.line([(x, y + j * k), (x + len(rows[0]) * k, y + j * k)], (255, 255, 255, 26))

    # --- boneco -----------------------------------------------------------
    def man(self, action="Idle_Loop", at=0.0, x=560, foot=540, size=560, yaw=90, chibi=0.35, pitch=6, tint=None, sides=True, alpha=255, box=None):
        poses, _ = boneco.sample(action, 16)
        pose = poses[min(15, int(at * 16))]
        px = int(size * 1.15)
        im = boneco.draw(pose, boneco.Camera(yaw, pitch, px), chibi, sides, False, 2, outline=tint is None)
        if tint is not None:
            flat = Image.new("RGBA", im.size, (*tint, 255))
            flat.putalpha(im.getchannel("A"))
            im = flat
        if alpha < 255:
            im.putalpha(im.getchannel("A").point(lambda v: v * alpha // 255))
        if box:
            im = im.crop(box)
        self.im.paste(im, (int(x - px / 2), int(foot - px * 0.9)), im)
        cam = boneco.Camera(yaw, pitch, px)
        spots = boneco.handles(pose, chibi)
        flat, _ = cam.project(list(spots.values()))
        return {k: (x - px / 2 + p[0], foot - px * 0.9 + p[1]) for k, p in zip(spots, flat)}

    def close(self, action, at, part, size, yaw=60, chibi=0.35, x=560, y=310, **k):
        """Aproxima uma parte do corpo."""
        ghost = Art()
        p = ghost.man(action, at, 0, 0, size, yaw, chibi, **k)[part]
        self.man(action, at, x - p[0], y - p[1], size, yaw, chibi, **k)

    # --- materiais --------------------------------------------------------
    def ball(self, x, y, r, mat="mate", color=(180, 180, 184), light=(-0.55, -0.62, 0.56), ground=True, amb=0.16):
        u, v = (XX - x) / r, (YY - y) / r
        q = u * u + v * v
        m = q < 1
        z = np.sqrt(np.clip(1 - q, 0, 1))
        n = np.stack([u, v, z], -1)
        L = np.array(light) / np.linalg.norm(light)
        dif = np.clip(n @ L, 0, 1)
        half = L + [0, 0, 1]
        half /= np.linalg.norm(half)
        spec = np.clip(n @ half, 0, 1)
        c = np.array(color, float)
        bounce = np.clip(v, 0, 1) * (1 - dif) * 0.22
        if ground:
            self.shadow(x + r * 0.35, y + r * 0.98, r * 1.05, r * 0.2, 170, 16)
        base = c[None, None] * np.ones((H, W, 1))
        k = dif * 0.95 + amb + bounce
        hi = np.zeros((H, W))
        if mat in ("metal", "ouro"):
            ry = 2 * z * v
            env = np.interp(ry, [-1, -0.35, -0.06, 0.02, 0.3, 1], [1.05, 0.75, 1.15, 0.14, 0.42, 0.7])
            k = env * 0.9 + dif * 0.25
            hi = spec**60
        elif mat == "cetim":
            k = 0.2 + dif * 0.55 + 0.55 * np.clip(np.sin((u * 1.4 + v * 0.8 + noise(3, 3, 2) * 1.6) * 7), 0, 1) ** 3 * (0.3 + dif)
        elif mat == "couro":
            g = noise(5, 60, 2)
            k = k * (0.78 + 0.42 * g) + spec**9 * 0.25
        elif mat == "pano":
            weave = 0.93 + 0.07 * np.sign(np.sin(XX * 0.7) * np.sin(YY * 0.7))
            k = (dif * 0.8 + 0.2 + bounce) * weave
        elif mat == "madeira":
            rings = np.sin((u * 1.2 + noise(9, 3, 3) * 2.4) * 16)
            k = k * (0.86 + 0.14 * rings)
        elif mat == "pedra":
            g = noise(12, 9, 4)
            gy, gx = np.gradient(cv2.GaussianBlur(np.round(g * 9) / 9, (0, 0), 1.4))
            k = k * (0.9 + 0.2 * g) - (gx + gy) * 5 * (0.4 + dif)
        elif mat == "ferrugem":
            g = noise(21, 7, 5)
            rust = (g > 0.5)[..., None]
            base = np.where(rust, np.array([168, 86, 44]) * (0.75 + 0.5 * noise(4, 50, 2))[..., None], base)
            hi = spec**50 * (g < 0.5)
        elif mat == "pelo":
            ang = np.arctan2(v, u)
            strand = np.sin(ang * 70 + q * 9 + noise(8, 20, 2) * 12)
            k = k * (0.84 + 0.2 * strand)
        elif mat == "vidro":
            back = np.array(self.im, float)
            sx = np.clip(x - u * r * 0.8, 0, W - 1).astype(np.float32)
            sy = np.clip(y - v * r * 0.8, 0, H - 1).astype(np.float32)
            base = cv2.remap(back, sx, sy, cv2.INTER_LINEAR) * 0.55 + c * 0.5
            k = 0.55 + 0.75 * q**3 + 0.35 * np.clip(v + u, 0, 1)
            hi = (spec > 0.985) * 1.0 + 0.5 * (np.abs(q - 0.8) < 0.03) * (u + v > 0.7)
        elif mat == "pele":
            k = np.clip(dif * 1.1, 0, 1) * 0.8 + 0.3
            edge = np.exp(-((dif - 0.12) ** 2) / 0.012)
            base = base + edge[..., None] * np.array([46, -14, -22])
            hi = spec**24 * 0.25
        elif mat == "plastico":
            hi = spec**40
        out = base * k[..., None]
        if mat == "ouro":
            out = np.where((k < 0.45)[..., None], base * [0.5, 0.3, 0.16] * (k[..., None] + 0.6), out)
        out = out + (255 - out) * np.clip(hi, 0, 1)[..., None]
        a = np.clip((1 - np.sqrt(q)) * r, 0, 1)[..., None] * m[..., None]
        arr = np.array(self.im, float)
        self.im = Image.fromarray((arr * (1 - a) + out.clip(0, 255) * a).astype(np.uint8))

    # --- paisagem ---------------------------------------------------------
    def ridge(self, seed, base, amp, color, rough=5, box=None, trees=0):
        line = noise(seed, rough, 5, W, 40)[5]
        line = (line - line.mean()) * amp * 3
        pts = [(x, base + line[x]) for x in range(0, W, 4)] + [(W, base), (W, H), (0, H)]
        self.d.polygon(pts, color)
        if trees:
            r = np.random.default_rng(seed)
            for x in range(0, W, max(10, int(trees * 0.55))):
                x += int(r.integers(0, 12))
                if x < W:
                    h = trees * r.uniform(0.7, 1.3)
                    y = base + line[x] + 6
                    self.d.polygon([(x - h * 0.24, y), (x, y - h), (x + h * 0.24, y)], color)

    def land(self, sky=((58, 110, 170), (214, 224, 214)), far=(150, 176, 190), near=(32, 58, 50), sun=(800, 190, 54, (255, 244, 208)), layers=5, trees=True, seed=3):
        self.gradient(*sky)
        if sun:
            self.glow(sun[0], sun[1], sun[2] * 5, sun[3], 0.6)
            self.dot(*sun[:3], sun[3])
        for n in range(layers):
            t = n / (layers - 1)
            self.ridge(seed + n, 270 + 230 * t, 95 * (1 - 0.6 * t), mix(far, near, t), 4 + n, trees=(t * 74 if trees and t > 0.3 else 0))

    def tree(self, x, y, s, leaf=(86, 142, 84), trunk=BROWN):
        self.tube([(x, y), (x - s * 0.04, y - s * 0.3), (x + s * 0.03, y - s * 0.6)], s * 0.075, s * 0.045, trunk)
        self.tube([(x, y - s * 0.4), (x + s * 0.16, y - s * 0.6)], s * 0.035, s * 0.02, trunk)
        for k, (dx, dy, r) in enumerate([(-0.24, -0.62, 0.2), (0.25, -0.64, 0.19), (-0.1, -0.85, 0.2), (0.14, -0.86, 0.18), (0, -0.68, 0.24)]):
            self.leaf(x + dx * s, y + dy * s, r * s, leaf, k)

    def leaf(self, x, y, r, color, seed=1):
        g = np.random.default_rng(seed)
        pts = [(x + r * g.uniform(0.86, 1.12) * math.cos(a), y + r * 0.86 * g.uniform(0.86, 1.12) * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)[:-1]]
        self.shape(pts, color, bevel=r * 0.9)

    def house(self, x, y, s, wall=(222, 200, 164), roof=(176, 86, 66), door=True):
        self.shape([(x - s * 0.42, y - s * 0.5), (x + s * 0.42, y - s * 0.5), (x + s * 0.4, y), (x - s * 0.4, y)], wall, False, bevel=s * 0.05)
        self.shape([(x - s * 0.55, y - s * 0.44), (x - s * 0.3, y - s * 0.92), (x + s * 0.3, y - s * 0.92), (x + s * 0.55, y - s * 0.44)], roof, False, bevel=s * 0.12)
        for j in range(1, 4):
            yy = y - s * (0.92 - j * 0.12)
            w = s * (0.3 + j * 0.0625)
            self.line([(x - w, yy), (x + w, yy)], tone(roof, -0.45), max(2, int(s * 0.012)))
        if door:
            self.box(x - s * 0.09, y - s * 0.3, x + s * 0.09, y, (112, 72, 50), int(s * 0.08), bevel=s * 0.05, line=4)
            for dx in (-0.27, 0.27):
                self.box(x + s * (dx - 0.07), y - s * 0.34, x + s * (dx + 0.07), y - s * 0.18, (246, 206, 120), 4, bevel=6, line=4)

    def save(self, n):
        out = ROOT / "assets" / "estudos" / f"{n:03d}.jpg"
        out.parent.mkdir(exist_ok=True)
        self.im.resize((W // 2, H // 2), Image.Resampling.LANCZOS).save(out, quality=90, optimize=True)


if __name__ == "__main__":
    from desenhos_estudos import CARDS

    wanted = [int(a) for a in sys.argv[1:]] or sorted(CARDS)
    for n in wanted:
        cv2.setRNGSeed(n)
        a = CARDS[n]()
        a.save(n)
    print(len(wanted), "ilustrações")

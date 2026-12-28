"""Regiões persistentes por quadro e camada. Blocos são calculados sob demanda."""

from dataclasses import dataclass, asdict, replace
import base64
import hashlib
import json
import re
import string
import secrets
from PIL import Image, ImageChops


@dataclass(frozen=True)
class Part:
    id: str
    parent: str
    name: str
    layer: int
    box: tuple
    bits: str = ""
    locked: bool = False

    def mask(self, rect):
        x, y, r, b = self.box
        l, t, w, h = rect
        out = Image.new("L", (w - l, h - t))
        area = (max(l, x), max(t, y), min(r, w), min(b, h))
        a, c, d, e = area
        if d <= a or e <= c:
            return out
        if self.bits:
            src = Image.frombytes("1", (r - x, b - y), base64.b64decode(self.bits, validate=True))
            out.paste(src.crop((a - x, c - y, d - x, e - y)), (a - l, c - t))
        else:
            out.paste(255, (a - l, c - t, d - l, e - t))
        return out


def region(size, rect):
    x, y, r, b = rect
    if not all(type(n) is int for n in rect) or not (
        0 <= x < r <= size[0] and 0 <= y < b <= size[1]
    ):
        raise ValueError("Área fora da imagem.")
    return tuple(rect)


def find(parts, key):
    if not key:
        return None
    for p in parts:
        if p.id == key:
            return p
    raise ValueError("Parte inexistente neste quadro.")


def add(frame, layer, name, box, mask=None, parent=""):
    name = name.strip()
    if not 1 <= len(name) <= 80:
        raise ValueError("Nome da parte deve ter de 1 a 80 caracteres.")
    if any(
        p.layer == layer and p.parent == parent and p.name.casefold() == name.casefold()
        for p in frame.parts
    ):
        raise ValueError("Já existe uma parte com esse nome neste grupo.")
    size = frame.layers[layer].size
    box = region(size, box)
    clip = mask.crop(box).convert("L") if mask is not None else None
    up = find(frame.parts, parent)
    if up:
        if layer != up.layer:
            raise ValueError("Selecione um grupo da camada atual.")
        m = up.mask(box)
        clip = ImageChops.darker(m, clip) if clip is not None else m
    bits = ""
    if clip is not None:
        clip = clip.point(lambda x: 255 if x >= 128 else 0)
        bounds = clip.getbbox()
        if not bounds:
            raise ValueError("A seleção não cruza a parte escolhida.")
        x, y = box[:2]
        box = tuple(v + (x if i % 2 == 0 else y) for i, v in enumerate(bounds))
        clip = clip.crop(bounds)
        if clip.getextrema()[0] != 255:
            bits = base64.b64encode(clip.convert("1").tobytes()).decode()
    p = Part(secrets.token_hex(8), parent, name, layer, box, bits)
    frame.parts += (p,)
    return p


def load_parts(raw, doc):
    groups = json.loads(raw)
    if type(groups) != list or len(groups) != len(doc.frames):
        raise ValueError("Quadros incompatíveis.")
    for frame, rows in zip(doc.frames, groups):
        seen = {}
        for row in rows:
            p = Part(**row)
            x, y, r, b = region(doc.size, p.box)
            if not (
                type(p.layer) is int
                and 0 <= p.layer < len(doc.names)
                and type(p.locked) is bool
                and re.fullmatch("[a-f0-9]{16}", p.id)
                and p.id not in seen
                and type(p.name) is str
                and 0 < len(p.name) <= 80
                and type(p.bits) is str
                and (p.parent == "" or p.parent in seen and seen[p.parent].layer == p.layer)
            ):
                raise ValueError("Hierarquia de partes inválida.")
            if p.bits and len(base64.b64decode(p.bits, validate=True)) != ((r - x + 7) // 8) * (
                b - y
            ):
                raise ValueError("Máscara incompatível.")
            p = replace(p, box=tuple(p.box))
            seen[p.id] = p
        frame.parts = tuple(seen.values())


def pack_parts(doc):
    return json.dumps(
        [[asdict(p) for p in f.parts] for f in doc.frames], ensure_ascii=False
    ).encode()


def layers_changed(frames, rename):
    for f in frames:
        f.parts = tuple(
            replace(p, layer=rename(p.layer)) for p in f.parts if rename(p.layer) is not None
        )


def resize_parts(f, old, size, offset=None):
    original = f.parts
    f.parts = ()
    ids = {"": ""}
    for p in original:
        if p.parent not in ids:
            continue
        m = p.mask((0, 0, *old))
        if offset is None:
            m = m.resize(size, Image.Resampling.NEAREST)
        else:
            out = Image.new("L", size)
            out.paste(m, offset)
            m = out
        if m.getbbox():
            node = add(f, p.layer, p.name, m.getbbox(), m, ids[p.parent])
            ids[p.id] = node.id
            f.parts = f.parts[:-1] + (replace(node, locked=p.locked),)


def allowed(parts, layer, key, rect):
    node = find(parts, key)
    if node and node.layer != layer:
        raise ValueError("Parte de outra camada.")
    out = Image.new("L", (rect[2] - rect[0], rect[3] - rect[1]), 255)
    while node:
        out = ImageChops.darker(out, node.mask(rect))
        node = find(parts, node.parent)
    for p in parts:
        if p.locked and (layer is None or layer == p.layer):
            out = ImageChops.subtract(out, p.mask(rect))
    return out


def tile(box, side, col, row):
    if side <= 0 or min(col, row) < 0:
        raise ValueError("Bloco inválido.")
    x, y, r, b = box
    l, t = x + side * col, y + side * row
    if l >= r or t >= b:
        raise ValueError("Bloco fora da parte.")
    return l, t, min(l + side, r), min(t + side, b)


SYMBOLS = string.ascii_uppercase + string.ascii_lowercase + string.digits


def symbol(n):
    result = ""
    while True:
        n, i = divmod(n, len(SYMBOLS))
        result = SYMBOLS[i] + result
        if not n:
            return result
        n -= 1


def grid(im, rect, mask, shared=None):
    crop = im.crop(region(im.size, rect)).convert("RGBA")
    pixels = crop.tobytes()
    tag = hashlib.sha256(str(rect).encode() + pixels + mask.tobytes()).hexdigest()
    colors = dict(shared or {})
    symbols = {v: k for k, v in colors.items()}
    valid = mask.tobytes()
    for i, ok in enumerate(valid):
        if ok and pixels[4 * i + 3]:
            v = pixels[i * 4 : i * 4 + 4]
            if v not in symbols:
                k = symbol(len(colors))
                colors[k] = v
                symbols[v] = k
    sep = " " if len(colors) > len(SYMBOLS) else ""
    lines = []
    for j in range(0, len(valid), crop.width):
        lines.append(
            sep.join(
                "#"
                if not valid[i]
                else "."
                if not pixels[i * 4 + 3]
                else symbols[pixels[i * 4 : i * 4 + 4]]
                for i in range(j, j + crop.width)
            )
        )
    return dict(
        separador=sep,
        versao=tag,
        area=rect,
        paleta={k: "#" + v.hex().upper() for k, v in colors.items()},
        linhas=lines,
    )


def color(s):
    if not re.fullmatch(r"#[a-fA-F0-9]{6}(?:[a-fA-F0-9]{2})?", s):
        raise ValueError("Use #RRGGBB ou #RRGGBBAA.")
    return bytes.fromhex(s[1:] + ("ff" if len(s) == 7 else ""))


def apply(im, base, lines, palette, mask):
    x, y, r, b = base["area"]
    from itertools import chain

    expanded = bool(base.get("separador"))
    cells = [s.split() for s in lines] if expanded else lines
    originals = [s.split() for s in base["linhas"]] if expanded else base["linhas"]
    if len(cells) != b - y or any(len(s) != r - x for s in cells):
        raise ValueError(f"A grade precisa ter {b - y} linhas de {r - x} símbolos.")
    if not all((len(k) == 1 or expanded) and re.fullmatch("[A-Za-z0-9]+", k) for k in palette):
        raise ValueError("Use letras ou números como símbolos.")
    colors = {k: color(v) for k, v in palette.items()}
    colors["."] = bytes(4)
    old = im.crop((x, y, r, b)).convert("RGBA")
    data = bytearray(old.tobytes())
    count = 0
    for i, (s, o, ok) in enumerate(
        zip(chain.from_iterable(cells), chain.from_iterable(originals), mask.tobytes())
    ):
        if not ok:
            if s != "#":
                raise ValueError("A célula # está protegida.")
            continue
        if s not in colors:
            raise ValueError(f"Símbolo inválido {s!r} na linha {i // old.width + 1}.")
        if s == o and o == ".":
            continue
        if data[i * 4 : i * 4 + 4] != colors[s]:
            data[i * 4 : i * 4 + 4] = colors[s]
            count += 1
    out = im.copy()
    out.paste(Image.frombytes("RGBA", old.size, bytes(data)), (x, y))
    return out, count


def palette_for(doc, layer):
    colors = {}
    for f in doc.frames:
        for rgba in f.layers[layer].getcolors(len(SYMBOLS) + 1) or []:
            v = bytes(rgba[1])
            if v[-1] and v not in colors.values() and len(colors) < len(SYMBOLS):
                colors[SYMBOLS[len(colors)]] = v
    return colors

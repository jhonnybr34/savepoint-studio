"""Operações locais de pintura, inspeção e animação. Imagens em RGBA reto."""

from dataclasses import dataclass
import io
import json
import struct
import zipfile
import zlib
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageChops, ImageEnhance, ImageOps

MAX_PIXELS = 24_000_000
MAX_LAYERS = 32
MAX_FRAMES = 128


def encode(im):
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def decode(raw):
    with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as im:
        if im.width * im.height > MAX_PIXELS:
            raise ValueError("Imagem maior que 24 megapixels.")
        return ImageOps.exif_transpose(im).convert("RGBA")


def grid(count, ratio=1.0):
    """Colunas e linhas da folha. Evita célula vazia e imagem comprida demais."""

    def cost(cols):
        rows = math.ceil(count / cols)
        return abs(math.log(ratio * cols / rows)) + cols * rows - count

    cols = min(range(count, 0, -1), key=lambda c: round(cost(c), 6))
    return cols, math.ceil(count / cols)


def cells(size, cols, rows, total, margin, gap, vertical):
    width, height = size
    w = width - 2 * margin - (cols - 1) * gap
    h = height - 2 * margin - (rows - 1) * gap
    # Imagens geradas raramente dividem certo. A sobra, menor que uma coluna, fica de fora.
    if w < cols or h < rows or not 1 <= total <= rows * cols:
        raise ValueError("Confira margens, intervalos e quantidade de quadros.")
    w, h = w // cols, h // rows
    for n in range(total):
        col, row = (n // rows, n % rows) if vertical else (n % cols, n // cols)
        x, y = margin + col * (w + gap), margin + row * (h + gap)
        yield (x, y, x + w, y + h)


def blank(size):
    return Image.new("RGBA", size)


def check_size(size, frames=1, layers=1):
    if not (
        1 <= frames <= MAX_FRAMES
        and 1 <= layers <= MAX_LAYERS
        and all(isinstance(x, int) and 0 < x <= 8192 for x in size)
        and size[0] * size[1] * frames * layers <= MAX_PIXELS
    ):
        raise ValueError(
            "Limite de 8.192 px por eixo, 128 quadros, 32 camadas e 24 megapixels somados. Reduza a tela ou a quantidade."
        )


@dataclass
class Frame:
    layers: list
    ms: int = 100
    parts: tuple = ()


class Piece:
    def __init__(self, image):
        check_size(image.size)
        self.size = image.size
        self.names = ["Base"]
        self.visible = [True]
        self.locked = [False]
        self.opacity = [100]
        self.prep=None
        self.board_name = "Prancheta 1"
        self.boards = []
        self.frames = [Frame([image.convert("RGBA")])]

    def clone(self):
        # As alterações no editor substituem a camada por outra imagem.
        copied = object.__new__(Piece)
        copied.opacity = self.opacity[:]
        copied.locked = self.locked[:]
        copied.prep=self.prep
        copied.board_name = self.board_name
        copied.boards = self.boards[:]
        copied.size = self.size
        copied.names = self.names[:]
        copied.visible = self.visible[:]
        copied.frames = [Frame(frame.layers[:], frame.ms, frame.parts) for frame in self.frames]
        return copied

    def rendered_layer(self, index, n):
        im = self.frames[index].layers[n]
        pct = self.opacity[n]
        if pct == 100:
            return im
        result = im.copy()
        result.putalpha(im.getchannel("A").point(lambda v: round(v * pct / 100)))
        return result

    def render(self, index=0):
        dest = blank(self.size)
        for n, v in enumerate(self.visible):
            if v and self.opacity[n]:
                dest.alpha_composite(self.rendered_layer(index, n))
        return dest

    def add_layer(self, name, im=None, index=0):
        check_size(self.size, len(self.frames), len(self.names) + 1)
        if im is not None and im.size != self.size:
            raise ValueError("Use uma camada do mesmo tamanho que a tela.")
        self.names.append(name[:80] or "Camada")
        self.visible.append(True)
        self.locked.append(False)
        self.opacity.append(100)
        for k, f in enumerate(self.frames):
            f.layers.append(im if k == index and im is not None else blank(self.size))

    def add_frame(self, index, duplicate=True):
        check_size(self.size, len(self.frames) + 1, len(self.names))
        old = self.frames[index]
        self.frames.insert(
            index + 1,
            Frame(
                old.layers[:] if duplicate else [blank(self.size) for _ in self.names],
                old.ms,
                old.parts if duplicate else (),
            ),
        )

    def cut(self, cols, rows, count, ms):
        w, h = self.size
        if w % cols or h % rows or not 0 < count <= rows * cols:
            raise ValueError("A grade deve dividir a imagem exatamente e comportar todos os quadros.")
        w, h = w // cols, h // rows
        check_size((w, h), count, len(self.names))
        if len(self.frames) != 1:
            raise ValueError("Abra uma folha com um único quadro para recortar.")
        frames = []
        for i in range(count):
            x, y = (i % cols) * w, (i // cols) * h
            frames.append(Frame([im.crop((x, y, x + w, y + h)) for im in self.frames[0].layers], ms))
        self.frames, self.size = frames, (w, h)

    def sheet(self, cols=0):
        w, h = self.size
        n = len(self.frames)
        cols = min(n, cols or max(1, min(n, 8192 // w)))
        rows = math.ceil(n / cols)
        if max(w * cols, h * rows) > 16384 or w * h * cols * rows > MAX_PIXELS * 2:
            raise ValueError("Ajuste o número de colunas para caber em 16.384 px por eixo.")
        im = blank((cols * w, rows * h))
        frames = []
        for i, f in enumerate(self.frames):
            x, y = (i % cols) * w, (i // cols) * h
            im.paste(self.render(i), (x, y))
            frames.append(
                dict(
                    filename=f"quadro_{i:03d}",
                    frame=dict(x=x, y=y, w=w, h=h),
                    duration=f.ms,
                    rotated=False,
                    trimmed=False,
                    sourceSize=dict(w=w, h=h),
                    spriteSourceSize=dict(x=0, y=0, w=w, h=h),
                )
            )
        return im, dict(
            frames=frames,
            meta=dict(app="Save Point Studio", size=dict(w=im.width, h=im.height), scale="1"),
        )

    def animation(self, path, mode):
        images = [self.render(i) for i in range(len(self.frames))]
        if mode == "GIF":
            # A mesma paleta para todo o ciclo, com um índice reservado à transparência.
            atlas, _ = self.sheet()
            pal = atlas.convert("RGB").quantize(255)
            colors = pal.getpalette()[: 255 * 3]
            colors += colors[:3] * ((768 - len(colors)) // 3)
            pal.putpalette(colors)

            def indexed(frame):
                im = frame.convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE)
                im = im.point(list(range(255)) + [0])
                im.putpalette(colors)
                im.paste(
                    255,
                    mask=frame.getchannel("A").point(lambda v: 255 if v < 128 else 0),
                )
                return im

            images = list(map(indexed, images))
        args = (
            dict(transparency=255, disposal=2, optimize=False) if mode == "GIF" else dict(disposal=0, blend=0)
        )
        images[0].save(
            path,
            format=mode,
            save_all=True,
            append_images=images[1:],
            loop=0,
            duration=[f.ms for f in self.frames],
            **args,
        )

    def ase(self, tags=(), foot=None):
        # ASE RGBA 32 bits. Cels completos comprimidos, um por camada e por quadro.
        def pack(fmt, *args):
            return struct.pack("<" + fmt, *args)

        def chunk(tag, data):
            return pack("IH", len(data) + 6, tag) + data

        w, h = self.size
        data = bytearray()
        for i, f in enumerate(self.frames):
            buf = bytearray()
            count = 0
            if not i:
                for name, show, pct in zip(self.names, self.visible, self.opacity):
                    b = name.encode("utf8")
                    buf += chunk(
                        0x2004,
                        pack("6HB3xH", int(show) | 2, 0, 0, 0, 0, 0, round(pct * 255 / 100), len(b)) + b,
                    )
                    count += 1
                text = lambda s: pack("H", len(s.encode("utf8"))) + s.encode("utf8")
                if tags:
                    # Cada animação vira uma marca com nome. O pé vai como pivô de uma fatia.
                    buf += chunk(
                        0x2018,
                        pack("H8x", len(tags))
                        + b"".join(pack("HHBH6x3Bx", a, b, 0, 0, 242, 184, 75) + text(name) for name, a, b in tags),
                    )
                    count += 1
                if foot:
                    buf += chunk(0x2022, pack("III", 1, 2, 0) + text("pe") + pack("IiiIIii", 0, 0, 0, w, h, *foot))
                    count += 1
            for j, layer in enumerate(f.layers):
                cel = pack("HhhBHh5xHH", j, 0, 0, 255, 2, 0, w, h) + zlib.compress(layer.tobytes())
                buf += chunk(0x2005, cel)
                count += 1
            data += pack("IHHH2xI", len(buf) + 16, 0xF1FA, count, f.ms, count) + buf
        head = pack(
            "I5HIH8xB3xHBBhhHH",
            len(data) + 128,
            0xA5E0,
            len(self.frames),
            w,
            h,
            32,
            1,
            self.frames[0].ms,
            0,
            0,
            1,
            1,
            0,
            0,
            16,
            16,
        )
        return head.ljust(128, b"\0") + data

    def pack(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as archive:
            meta = dict(
                board=self.board_name,
                extra=len(self.boards),
                locked=self.locked,
                opacity=self.opacity,
                size=self.size,
                names=self.names,
                visible=self.visible,
                times=[f.ms for f in self.frames],
            )
            if (
                len(self.boards) > 15
                or any(d.boards for d in self.boards)
                or sum(d.cost() for d in [self, *self.boards]) > 48_000_000
            ):
                raise ValueError("Limite de 16 pranchetas ou 48 megapixels no documento.")
            for n, board in enumerate(self.boards):
                archive.writestr(f"board{n}.zip", board.pack())
            if self.prep and self.prep["native"]==list(self.size):
                archive.writestr("prep.json",json.dumps(self.prep))
            if any(f.parts for f in self.frames):
                from savepoint.atelie.partes import pack_parts
                archive.writestr("parts.json",pack_parts(self))
            archive.writestr("piece.json", json.dumps(meta))
            for i, f in enumerate(self.frames):
                for j, layer in enumerate(f.layers):
                    archive.writestr(f"{i}_{j}.png", encode(layer))
        return b.getvalue()

    def cost(self):
        return self.size[0] * self.size[1] * len(self.frames) * len(self.names)

    @classmethod
    def unpack(cls, raw, nested=False, budget=48_000_000):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if (
                len(z.infolist()) > 4114
                or sum(x.file_size for x in z.infolist()) > 128 * 1024**2
                or z.getinfo("piece.json").file_size > 64000
            ):
                raise ValueError("Composição grande demais.")
            meta = json.loads(z.read("piece.json"))
            w, h = meta["size"]
            names, vis, times = meta["names"], meta["visible"], meta["times"]
            if not all(type(x) is list for x in (names, vis, times)):
                raise ValueError("Estrutura de camadas inválida.")
            check_size((w, h), len(times), len(names))
            if (
                not all(type(s) is str and 0 < len(s) <= 80 for s in names)
                or len(vis) != len(names)
                or not all(type(x) is bool for x in vis)
                or not all(type(t) is int and 10 <= t <= 60000 for t in times)
            ):
                raise ValueError("Tempos ou camadas inválidos.")
            doc = cls(blank((w, h)))
            doc.names, doc.visible, doc.frames = names, vis, []
            doc.opacity = meta.get("opacity", [100] * len(names))
            if (
                type(doc.opacity) != list
                or len(doc.opacity) != len(names)
                or any(type(v) != int or not 0 <= v <= 100 for v in doc.opacity)
            ):
                raise ValueError("Opacidade inválida.")
            doc.locked = meta.get("locked", [False] * len(names))
            doc.board_name = meta.get("board", "Prancheta 1")
            count = meta.get("extra", 0)
            if (
                not isinstance(doc.locked, list)
                or len(doc.locked) != len(names)
                or any(type(x) != bool for x in doc.locked)
                or type(count) != int
                or not 0 <= count <= 15
                or (nested and count)
                or not isinstance(doc.board_name, str)
                or not 1 <= len(doc.board_name) <= 80
            ):
                raise ValueError("Dados de prancheta inválidos.")
            budget -= w * h * len(names) * len(times)
            if budget < 0:
                raise ValueError("Documento muito grande.")
            for n in range(count):
                part = cls.unpack(z.read(f"board{n}.zip"), True, budget)
                doc.boards.append(part)
                budget -= part.cost()
            for i, t in enumerate(times):
                layers = []
                for j in range(len(names)):
                    raw = z.read(f"{i}_{j}.png")
                    with Image.open(io.BytesIO(raw), formats=["PNG"]) as src:
                        if src.size != (w, h) or getattr(src, "n_frames", 1) != 1:
                            raise ValueError("Tamanho do quadro inválido.")
                        layer = src.convert("RGBA")
                        layer.info.clear()
                        layers.append(layer)
                doc.frames.append(Frame(layers, t))
            if "prep.json" in z.namelist():
                from savepoint.ia.preparo import validate
                if z.getinfo("prep.json").file_size>64000:raise ValueError("Mapa inválido.")
                doc.prep=validate(json.loads(z.read("prep.json")),doc.size)
            if "parts.json" in z.namelist():
                from savepoint.atelie.partes import load_parts
                if z.getinfo("parts.json").file_size>16*1024**2:raise ValueError("Partes demais.")
                load_parts(z.read("parts.json"),doc)
            return doc


def masks(im):
    a = np.asarray(im.getchannel("A"))
    solid = a >= 128
    border = np.pad(solid, 1)
    count = np.zeros_like(a)
    for y in range(3):
        for x in range(3):
            if x != 1 or y != 1:
                count += border[y : y + im.height, x : x + im.width]
    return solid & (count == 0), (a == 0) & (count == 8)


def inspect_image(im):
    a = np.asarray(im.getchannel("A"))
    box = im.getbbox()
    dots, gaps = masks(im)
    return {
        "largura": im.width,
        "altura": im.height,
        "visíveis": int((a > 0).sum()),
        "semitransparentes": int(((a > 0) & (a < 255)).sum()),
        "pontos isolados": int(dots.sum()),
        "furos de 1 px": int(gaps.sum()),
        "toca a borda": bool(box and (0 in box[:2] or box[2] == im.width or box[3] == im.height)),
    }


def compare(a, b):
    if a.size != b.size:
        raise ValueError("As versões devem ter as mesmas dimensões para a comparação exata.")
    # RGB de pixels totalmente transparentes não altera o resultado visível.
    delta = ImageChops.difference(a.convert("RGBa"), b.convert("RGBa"))
    return Image.fromarray(np.max(np.asarray(delta), axis=2))


def replace_region(im, other, rect):
    x, y, r, b = rect
    if not (0 <= x < r <= im.width and 0 <= y < b <= im.height):
        raise ValueError("Região inválida.")
    out = im.copy()
    if other.size == im.size:
        other = other.crop(rect)
    elif other.size != (r - x, b - y):
        other = other.resize((r - x, b - y), Image.Resampling.LANCZOS)
    out.paste(other, (x, y))
    return out


FILTERS = [
    "Limpar pixels isolados",
    "Fechar furos de 1 px",
    "Remover fundo contíguo",
    "Trocar cor parecida",
    "Reduzir paleta",
    "Ajustar à paleta",
    "Opacidade binária",
    "Brilho",
    "Contraste",
    "Saturação",
    "Tons de cinza",
    "Contorno interno",
    "Deslocar tile ½",
    "Inverter horizontal",
    "Inverter vertical",
    "Limpar seleção",
]


def filtered(src, mode, rect=None, value=20, color="#FFEBA0", sample=None, palette=None):
    box = rect or (0, 0, *src.size)
    area = src.crop(box)
    alpha = area.getchannel("A")
    if mode in FILTERS[:2]:
        dots, gaps = masks(src)
        out = np.array(src)
        if mode == FILTERS[0]:
            out[dots] = 0
        else:
            ys, xs = np.where(gaps)
            out[ys, xs] = out[ys - 1, xs]
        return replace_region(src, Image.fromarray(out), box)
    if mode in FILTERS[2:4]:
        rgb = np.array(area)
        sample = sample or area.getpixel((0, 0))
        target = np.array(sample[:3], dtype=np.int16)
        dist = np.max(np.abs(rgb[:, :, :3].astype(np.int16) - target), axis=2)
        near = dist <= value
        if mode == FILTERS[2]:
            # Conecta as quatro bordas por uma moldura de uma célula.
            mask = Image.fromarray(np.pad(near.astype(np.uint8), 1, constant_values=1)).copy()
            ImageDraw.floodfill(mask, (0, 0), 2)
            rgb[np.asarray(mask)[1:-1, 1:-1] == 2] = 0
        else:
            rgb[near, :3] = Image.new("RGB", (1, 1), color).getpixel((0, 0))
        area = Image.fromarray(rgb)
    elif mode in FILTERS[4:6]:
        args = {"colors": max(2, min(int(value), 256))}
        if mode == FILTERS[5]:
            if not palette:
                raise ValueError("Escolha uma paleta de referência.")
            pal = Image.new("P", (1, 1))
            colors = [Image.new("RGB", (1, 1), c).getpixel((0, 0)) for c in palette]
            pal.putpalette(bytes(k for j in range(256) for k in colors[j % len(colors)]))
            args = {"palette": pal}
        area = area.convert("RGB").quantize(dither=Image.Dither.NONE, **args).convert("RGBA")
        area.putalpha(alpha)
    elif mode == FILTERS[6]:
        area.putalpha(alpha.point(lambda x: 255 if x >= value else 0))
    elif mode in FILTERS[7:10]:
        cls = [ImageEnhance.Brightness, ImageEnhance.Contrast, ImageEnhance.Color][FILTERS.index(mode) - 7]
        area = cls(area).enhance(value / 100)
        area.putalpha(alpha)
    elif mode == FILTERS[10]:
        area = ImageOps.grayscale(area).convert("RGBA")
        area.putalpha(alpha)
    elif mode == FILTERS[11]:
        a = np.asarray(src.getchannel("A")) > 0
        pad = np.pad(a, 1)
        line = a & ~(pad[1:-1, 2:] & pad[1:-1, :-2] & pad[:-2, 1:-1] & pad[2:, 1:-1])
        area.paste(color, (0, 0, *area.size), Image.fromarray(line).crop(box))
        area.putalpha(alpha)
    elif mode == FILTERS[12]:
        area = ImageChops.offset(area, area.width // 2, area.height // 2)
    elif mode == FILTERS[13]:
        area = ImageOps.mirror(area)
    elif mode == FILTERS[14]:
        area = ImageOps.flip(area)
    elif mode == FILTERS[15]:
        area = blank(area.size)
    else:
        raise ValueError("Operação inválida.")
    out = src.copy()
    out.paste(area, box[:2])
    return out


def read_sequence(paths):
    """Agrupa imagens em quadros de mesmo tamanho, retendo os tempos do GIF e do APNG."""
    result = []
    w = h = 0
    for p in paths:
        with Image.open(p, formats=["PNG", "GIF", "WEBP", "JPEG"]) as stream:
            w, h = max(w, stream.width), max(h, stream.height)
            start = 1 if stream.info.get("default_image", False) else 0
            total = stream.n_frames if getattr(stream, "is_animated", False) else 1
            check_size((w, h), len(result) + total - start)
            for index in range(start, total):
                stream.seek(index)
                im = ImageOps.exif_transpose(stream).convert("RGBA")
                w, h = max(w, im.width), max(h, im.height)
                check_size((w, h), len(result) + 1)
                im.info.clear()
                ms = int(round(float(stream.info.get("duration", 100) or 100)))
                result.append((im, min(60000, max(10, ms))))
    if not result:
        raise ValueError("Nenhum quadro encontrado.")
    doc = Piece(blank((w, h)))
    doc.frames = []
    for img, ms in result:
        canvas = blank((w, h))
        canvas.paste(img, ((w - img.width) // 2, h - img.height))
        doc.frames.append(Frame([canvas], ms))
    return doc


def sequence_qa(doc):
    seen = []
    previous = None
    for i, frame in enumerate(doc.frames):
        im = doc.render(i)
        bbox = im.getbbox()
        reasons = []
        if bbox is None:
            reasons.append("vazio")
        elif 0 in bbox[:2] or bbox[2] == im.width or bbox[3] == im.height:
            reasons.append("encosta na borda")
        if previous is not None and not compare(im, previous).getbbox():
            reasons.append("idêntico ao anterior")
        if len(doc.frames) > 2 and i == len(doc.frames) - 1 and not compare(im, doc.render()).getbbox():
            reasons.append("repete o primeiro")
        seen.append(
            f"Quadro {i + 1}   •   {frame.ms} ms   •   "
            + (", ".join(reasons) if reasons else "sem alertas básicos")
        )
        previous = im
    return "\n".join(seen)


def crop_empty(piece):
    boxes = [layer.getbbox() for f in piece.frames for layer in f.layers if layer.getbbox()]
    if not boxes:
        raise ValueError("A composição está vazia.")
    bounds = (
        min(x[0] for x in boxes),
        min(x[1] for x in boxes),
        max(x[2] for x in boxes),
        max(x[3] for x in boxes),
    )
    for frame in piece.frames:
        frame.layers = [layer.crop(bounds) for layer in frame.layers]
    from savepoint.atelie.partes import resize_parts
    for frame in piece.frames:
        resize_parts(frame,piece.size,frame.layers[0].size,(-bounds[0],-bounds[1]))
    piece.size = piece.frames[0].layers[0].size


def heal(im, rect, lasso=None, radius=4):
    """Reconstrói somente RGB a partir dos vizinhos, sem modificar o canal alfa."""
    import cv2

    if not rect:
        raise ValueError("Marque a região da mancha antes de aplicar o reparo.")
    mask = Image.new("L", im.size, 0)
    mask.paste(255, rect)
    if lasso is not None:
        mask = ImageChops.multiply(mask, lasso)
    if mask.getextrema() != (0, 255):
        raise ValueError("Marque uma área menor para sobrar material de amostra.")
    arr = np.asarray(im.convert("RGB"))
    region = np.asarray(mask)
    # Um entorno plano deve continuar com exatamente a mesma cor, inclusive em pixel art.
    ring = cv2.dilate(region, np.ones((3, 3), np.uint8)) > region
    nearby = arr[ring]
    if len(nearby) and (nearby == nearby[0]).all():
        patched = np.empty_like(arr)
        patched[:] = nearby[0]
    else:
        patched = cv2.inpaint(arr, region, float(radius), cv2.INPAINT_TELEA)
    repaired = Image.fromarray(patched)
    repaired.putalpha(im.getchannel("A"))
    return Image.composite(repaired, im, mask)


def scan_problem(im):
    """Destaca candidatos a correção sem removê-los."""
    dots, gaps = masks(im)
    highlight = blank(im.size)
    d = ImageDraw.Draw(highlight)
    r = max(2, min(im.size) // 120)
    for pixels, color in [(dots, "#ff8158"), (gaps, "#51f7ff")]:
        ys, xs = np.where(pixels)
        for x, y in zip(xs[:3500], ys[:3500]):
            d.ellipse((x - r, y - r, x + r, y + r), outline=color, width=max(1, r // 3))
    return Image.alpha_composite(im, highlight)


def from_aseprite(file):
    """Importa a composição visível e conserva camadas simples se a aparência for a mesma."""
    import os, subprocess, tempfile, shutil

    # Impede que um aseprite.exe deixado na pasta atual seja executado no lugar do verdadeiro.
    os.environ.setdefault("NoDefaultCurrentDirectoryInExePath", "1")
    candidates = (
        os.environ.get("ASEPRITE"),
        r"C:\Program Files\Aseprite\Aseprite.exe",
        r"C:\Aseprite\aseprite.exe",
        shutil.which("aseprite"),
    )
    exe = next((x for x in candidates if x and Path(x).is_file()), None)
    if not exe:
        raise ValueError("Ler este arquivo exige o Aseprite instalado. Sem ele, exporte os quadros em PNG ou GIF e abra aqui.")
    path = Path(file).resolve(strict=True)
    if path.suffix.lower() not in (".ase", ".aseprite"):
        raise ValueError("Escolha um documento Aseprite.")

    def render(split=False):
        with tempfile.TemporaryDirectory() as tmp:
            stem = Path(tmp)
            image, metadata = stem / "quadros.png", stem / "dados.json"
            args = [exe, "-b"]
            if split:
                args += ["--split-layers", "--filename-format", "{layer}.{frame}"]
            cmd = args + [
                str(path),
                "--sheet",
                str(image),
                "--data",
                str(metadata),
                "--format",
                "json-array",
                "--sheet-type",
                "rows",
                "--list-layers",
            ]
            p = subprocess.run(
                cmd,
                timeout=75,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if p.returncode or not image.is_file() or not metadata.is_file():
                raise ValueError(
                    "O Aseprite não exportou os quadros. Confira as camadas visíveis e o arquivo."
                )
            j = json.loads(metadata.read_text("utf-8-sig"))
            entries = j["frames"]
            first = entries[0]["frame"]
            size = first["w"], first["h"]
            count = len(j["meta"].get("layers", [])) if split else 1
            n = len(entries) // max(count, 1)
            check_size(size, n, count)
            if n * count != len(entries):
                raise ValueError("Mapa de camadas incompatível.")
            with Image.open(image) as im:
                if im.width * im.height > MAX_PIXELS * 2:
                    raise ValueError("Atlas muito grande.")
                atlas = im.convert("RGBA")
            doc = Piece(blank(size))
            doc.names = [l["name"][:80] or "Camada" for l in j["meta"]["layers"]] if split else ["Composição"]
            doc.visible = [True] * count
            doc.locked = [False] * count
            doc.opacity = [100] * count
            doc.frames = []
            for i in range(n):
                layers = []
                for j in range(count):
                    entry = entries[i + j * n]
                    q = entry["frame"]
                    x, y = q["x"], q["y"]
                    if (q["w"], q["h"]) != size:
                        raise ValueError("Células inconsistentes.")
                    layers.append(atlas.crop((x, y, x + q["w"], y + q["h"])))
                doc.frames.append(Frame(layers, min(60000, max(10, entries[i]["duration"]))))
            return doc

    flat = render()
    try:
        layers = render(True)
        if len(layers.frames) == len(flat.frames) and all(
            not compare(layers.render(k), flat.render(k)).getbbox() for k in range(len(flat.frames))
        ):
            return layers
    except (ValueError, KeyError, IndexError, subprocess.TimeoutExpired):
        pass
    return flat

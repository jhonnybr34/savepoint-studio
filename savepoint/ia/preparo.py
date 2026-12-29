"""Análise local da composição. Os cálculos em baixa resolução não substituem os pixels originais."""

import numpy as np
import cv2
from PIL import Image, ImageChops
from savepoint.atelie.arte import Piece, check_size
from savepoint.atelie import partes

def rgb_count(im):
    pix = np.asarray(im)
    mask = pix[:, :, 3] > 0
    if not mask.any():
        raise ValueError("A arte está totalmente transparente.")
    return len(np.unique(np.ascontiguousarray(pix[:, :, :3][mask]).view("V3")))


def project(im, size):
    return im.copy() if im.size == tuple(size) else im.resize(tuple(size), Image.Resampling.LANCZOS)


def error(im, new):
    # Compare cor sobre fundos claros e escuros e dê peso à cobertura, não ao espaço vazio.
    scores = []
    for bg in (32, 224):

        def matte(pic):
            canvas = Image.new("RGB", pic.size, (bg,) * 3)
            canvas.paste(pic, mask=pic.getchannel("A"))
            return canvas

        diff = ImageChops.difference(matte(im), matte(new))
        hist = diff.histogram()
        scores.append(sum((j % 256) * v for j, v in enumerate(hist)) / 3)
    h = im.getchannel("A").histogram()
    area = sum(i * v / 255 for i, v in enumerate(h))
    return round(max(scores) / max(area, 1), 2)


def sizes(im):
    sample = im
    if max(im.size) > 1600:
        sample = project(im, [max(1, round(v * 1600 / max(im.size))) for v in im.size])
    result = [(im.size, 0.0)]
    for d in (2, 4, 8, 16, 32, 64):
        size = tuple(max(1, round(v / d)) for v in im.size)
        if min(size) < 16 or max(size) < 80:
            break
        if max(size) >= max(sample.size):
            continue
        approx = project(project(sample, size), sample.size)
        result.append((size, error(sample, approx)))
    return result


def indexed(im, palette):
    pal = Image.new("P", (1, 1))
    pal.putpalette(bytes.fromhex(palette))
    rgb = im.convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE).convert("RGBA")
    rgb.putalpha(im.getchannel("A"))
    return rgb


def simplify(im, n):
    a = np.asarray(im)
    pixels = a[:, :, :3][a[:, :, 3] >= 16]
    if len(pixels) == 0:
        pixels = a[:, :, :3][a[:, :, 3] > 0]
    if not len(pixels):
        raise ValueError("Sem pixels visíveis neste tamanho.")
    if not n or len(np.unique(pixels.copy().view("V3"))) <= n and rgb_count(im) <= n:
        return im.copy(), None
    data = pixels[:: max(1, len(pixels) // 180000)]
    # Reserve amostras de matizes pequenos, sem confundir variações de alfa com novas cores.
    hsv = cv2.cvtColor(data.reshape(-1, 1, 3), cv2.COLOR_RGB2HSV).reshape(-1, 3)
    bins = hsv[:, 0] // 15
    accents = []
    for b in range(12):
        group = data[(bins == b) & (hsv[:, 1] > 72) & (hsv[:, 2] > 75)]
        if len(group) >= max(3, len(data) // 2000) and len(group) < len(data) * 0.04:
            accents.append(
                np.repeat(group, max(1, round(len(data) / max(n, 32) / len(group))), axis=0)
            )
    if accents:
        data = np.vstack([data, *accents])
    sample = Image.fromarray(data.reshape(1, -1, 3))
    quant = sample.quantize(n, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    palette = bytes(quant.getpalette()[: 3 * n]).hex()
    return indexed(im, palette), palette


def choose(im, size=None, n=None):
    table = sizes(im)
    count = rgb_count(im)
    # Pixel art pequena ou já indexada fica na grade nativa.
    if not size:
        size = (
            im.size
            if count <= 256 or max(im.size) <= 128
            else [s for s, err in table if err <= 6.0][-1]
        )
    check_size(size)
    if size[0] > im.width or size[1] > im.height:
        raise ValueError("Escolha uma escala menor ou igual à original.")
    src = project(im, size)
    for cap in [n] if n is not None else ([0] if count <= 256 else [32, 64, 128, 256, 0]):
        reduced, palette = simplify(src, cap)
        loss = error(src, reduced)
        if n is not None or loss <= 5.0:
            break
    return reduced, dict(
        size=list(size),
        palette=palette,
        colors=rgb_count(reduced),
        original=count,
        loss=loss,
        scales=table,
        total=error(im, project(reduced, im.size)),
    )


def map_image(im, recipe):
    m = project(im, recipe["size"])
    return indexed(m, recipe["palette"]) if recipe["palette"] else m


JOINTS = {
    0: "Nariz",
    11: "Ombro E",
    12: "Ombro D",
    13: "Cotovelo E",
    14: "Cotovelo D",
    15: "Pulso E",
    16: "Pulso D",
    23: "Quadril E",
    24: "Quadril D",
    25: "Joelho E",
    26: "Joelho D",
    27: "Tornozelo E",
    28: "Tornozelo D",
}
def regions(im):
    """Separa o que a transparência já separa: cada pedaço solto vira uma região."""
    w, h = im.size
    ratio = min(1, 640 / max(w, h))
    size = max(1, round(w * ratio)), max(1, round(h * ratio))
    alpha = np.asarray(im.getchannel("A").resize(size))
    valid = alpha > 24
    if not valid.any():
        valid = alpha > 0
    ids = np.zeros(valid.shape, np.uint8)
    zones = ["Outras áreas"]
    num, components, stats, _ = cv2.connectedComponentsWithStats(valid.astype("uint8"))
    for j in sorted(range(1, num), key=lambda i: -stats[i, 4])[:24]:
        if stats[j, 4] > valid.sum() * 0.002:
            ids[components == j] = len(zones)
            zones.append(f"Componente {len(zones)}")
    return ids, zones


def structure(im, info):
    doc = Piece(im)
    frame = doc.frames[0]
    alpha = im.getchannel("A").point(lambda a: 255 if a else 0)
    root = partes.add(frame, 0, "Figura", alpha.getbbox(), alpha)
    ids, zones = regions(im)
    for k, name in enumerate(zones):
        if not (ids == k).any():
            continue
        mask = Image.fromarray((ids == k).astype("uint8") * 255).resize(
            im.size, Image.Resampling.NEAREST
        )
        mask = ImageChops.darker(mask, alpha)
        if mask.getbbox():
            partes.add(frame, 0, name, mask.getbbox(), mask, root.id)
    doc.prep = dict(
        info,
        points={},
        pose_score=0,
        native=list(im.size),
    )
    return doc


def prepare(im, size=None, n=None):
    helper, info = choose(im, size, n)
    return structure(im, info), helper


def validate(info, size):
    if not isinstance(info, dict) or info.get("native") != list(size):
        raise ValueError("Preparação incompatível com a tela.")
    dims = info["size"]
    if len(dims) != 2 or any(type(v) != int or v < 1 or v > s for v, s in zip(dims, size)):
        raise ValueError("Mapa inválido.")
    palette = info.get("palette")
    if palette is not None and (
        not isinstance(palette, str)
        or not 6 <= len(palette) <= 1536
        or len(palette) % 6
        or len(bytes.fromhex(palette)) * 2 != len(palette)
    ):
        raise ValueError("Paleta inválida.")
    for i, pt in info["points"].items():
        if (
            i not in [str(k) for k in range(33)]
            or len(pt) != 2
            or any(type(v) != int or not 0 <= v < n for v, n in zip(pt, size))
        ):
            raise ValueError("Articulação inválida.")
    return info


def discrete(im):
    aux = im.copy()
    aux.putalpha(im.getchannel("A").point(lambda a: 255 if a >= 32 else 0))
    return aux


def map_block(doc, regions, a):
    info = doc.prep
    if not info:
        raise ValueError("Prepare a arte primeiro.")
    raw = doc.render()
    small = discrete(map_image(raw, info))
    key = a["parte"]
    node = partes.find(regions, key)
    box = node.box if node else (0, 0, *doc.size)
    sx, sy = small.width / raw.width, small.height / raw.height
    scaled = (
        int(box[0] * sx),
        int(box[1] * sy),
        int(np.ceil(box[2] * sx)),
        int(np.ceil(box[3] * sy)),
    )
    rect = partes.tile(scaled, a["lado"], a["coluna"], a["linha"])
    mask = partes.allowed(regions, node.layer if node else None, key, (0, 0, *raw.size))
    for part in regions:
        if part.locked:
            mask = ImageChops.subtract(mask, part.mask((0, 0, *raw.size)))
    if any(l and v for l, v in zip(doc.locked, doc.visible)):
        mask.paste(0, (0, 0, *mask.size))
    valid = mask.resize(small.size, Image.Resampling.NEAREST).crop(rect)
    result = partes.grid(small, rect, valid)
    result.update(
        nativo=raw.size,
        mapa=small.size,
        alfa="Apenas na grade auxiliar, alfa abaixo de 32 aparece como ponto. O original mantém transparência integral.",
    )
    return raw, small, mask, valid, result


def paint_map(raw, small, mask, valid, rect, changes):
    seen = set()
    src = np.asarray(raw)
    dst = np.array(raw)
    protect = np.asarray(mask)
    for i, j, c in changes:
        if (
            type(i) != int
            or type(j) != int
            or not (0 <= i < valid.width and 0 <= j < valid.height and valid.getpixel((i, j)))
            or (i, j) in seen
        ):
            raise ValueError("Célula inválida, protegida ou repetida.")
        seen.add((i, j))
        x, y = i + rect[0], j + rect[1]
        l, r = x * raw.width // small.width, (x + 1) * raw.width // small.width
        u, b = y * raw.height // small.height, (y + 1) * raw.height // small.height
        rgba = partes.color(c)
        if rgba[3] != 255:
            raise ValueError("Use RGB opaco. A edição do mapa mantém o alfa nativo.")
        delta = np.array(list(rgba[:3]), np.int16) - np.array(small.getpixel((x, y))[:3], np.int16)
        target = dst[u:b, l:r, :3]
        editable = (protect[u:b, l:r] > 0) & (src[u:b, l:r, 3] > 0)
        target[editable] = np.clip(target[editable].astype(np.int16) + delta, 0, 255)
    count = int(np.any(dst != src, axis=2).sum())
    if not count:
        raise ValueError("Sem mudança visível.")
    return Image.fromarray(dst), count


def save(lib, scope, title, doc, notes=""):
    info = doc.prep
    n = len(doc.frames[0].parts) - 1
    text = f"Preparação local • {n} regiões sugeridas. Mapa {info['size'][0]} × {info['size'][1]} • {info['colors']} cores RGB. Confira as máscaras antes de aprovar."
    return lib.save_piece(
        scope,
        dict(
            title=title[:130] + " • preparada",
            category="Arte",
            notes=((notes + "\n\n") if notes else "")[:15750] + text,
            state="Em revisão",
        ),
        doc,
    )

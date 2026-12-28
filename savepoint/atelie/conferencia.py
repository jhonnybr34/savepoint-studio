"""Conferência da arte antes da revisão. Só avisa: não muda a imagem nem decide pelo artista."""

import cv2
import numpy as np
from PIL import Image, ImageDraw

from savepoint.atelie.arte import blank, compare

SMALL = 256
FEW = 96
# Parte de cima e de baixo de cada região, em fração da altura do personagem.
REGIONS = {"Rosto e cabelo": (0.0, 0.42), "Tronco e mãos": (0.3, 0.68), "Pernas e pés": (0.6, 1.0)}


def box(im):
    return im.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox()


def regions(images, hero, name):
    """Uma tira com a mesma região de todos os quadros, na mesma altura, e a arte aprovada no fim."""
    low, high = REGIONS[name]
    cells = []
    for im in [*images, *([hero] if hero is not None else [])]:
        area = box(im)
        if area is None:
            continue
        tall = area[3] - area[1]
        part = im.crop((area[0], area[1] + round(low * tall), area[2], area[1] + max(round(low * tall) + 1, round(high * tall))))
        inner = part.getbbox()
        cells.append(part.crop((inner[0], 0, inner[2], part.height)) if inner else part)
    if not cells:
        raise ValueError("A animação está vazia.")
    height = min(700, max(c.height for c in cells))
    # Pixel art pequena amplia sem borrar.
    cells = [
        c.resize((max(1, round(c.width * height / c.height)), height), Image.Resampling.NEAREST if c.height < 120 else Image.Resampling.LANCZOS)
        for c in cells
    ]
    gap = max(4, height // 24)
    width, cols = max(c.width for c in cells) + gap, len(cells) if len(cells) < 6 else -(-len(cells) // 2)
    rows = -(-len(cells) // cols)
    page = blank((width * cols + gap, (height + gap) * rows + gap))
    for n, c in enumerate(cells):
        x, y = gap + n % cols * width, gap + n // cols * (height + gap)
        if hero is not None and n == len(cells) - 1:
            ImageDraw.Draw(page).rectangle((x - gap // 2, y - gap // 2, x + c.width + gap // 2, y + height + gap // 2), outline="#F2B84B", width=max(2, gap // 5))
        page.alpha_composite(c, (x, y))
    return page


def shades(im):
    """Cores visíveis e quantos pixels cada uma ocupa."""
    a = np.asarray(im)
    seen, count = np.unique(a[a[..., 3] > 0][:, :3], axis=0, return_counts=True)
    return {tuple(int(v) for v in c): int(n) for c, n in zip(seen, count)}


def crumbs(im):
    """Pedaços de até 4 pixels separados do resto do desenho."""
    solid = (np.asarray(im.getchannel("A")) > 0).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(solid, connectivity=8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    # Sem um corpo grande, os pontos podem ser o próprio desenho: faísca, chuva, poeira.
    if n < 3 or areas.max() < 0.6 * areas.sum():
        return []
    return [tuple(int(v) for v in stats[i, :2]) for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] <= 4]


def listed(numbers):
    s = [str(n) for n in numbers]
    return ("quadro " if len(s) == 1 else "quadros ") + (", ".join(s[:-1]) + " e " + s[-1] if len(s) > 1 else s[0])


def review(doc, still=None):
    """Lista de avisos em texto simples. Lista vazia quer dizer que nada chamou atenção."""
    images = [doc.render(i) for i in range(len(doc.frames))]
    many = len(images) > 1
    # Poeira quase invisível na borda não conta como desenho.
    boxes = [im.getchannel("A").point(lambda v: 255 if v >= 128 else 0).getbbox() for im in images]
    out = []
    where = lambda bad: " (" + listed(bad) + ")" if many else ""
    empty = [i for i, b in enumerate(boxes, 1) if b is None]
    if empty:
        return ["Imagem vazia" + where(empty)]
    w, h = doc.size
    clear = [im.getchannel("A").getextrema()[0] < 128 for im in images]
    # Cenário e textura ocupam a tela toda e podem encostar na borda.
    cut = [i for i, b in enumerate(boxes, 1) if clear[i - 1] and (0 in b[:2] or b[2] == w or b[3] == h)]
    if cut:
        out.append("O desenho encosta na borda e pode estar cortado" + where(cut))
    colors = [shades(im) for im in images] if max(w, h) <= SMALL else []
    pixel = bool(colors) and len(set().union(*colors)) <= FEW
    if pixel:
        loose = {i: crumbs(im) for i, im in enumerate(images, 1)}
        bad = [i for i, dots in loose.items() if dots]
        if bad:
            x, y = loose[bad[0]][0]
            out.append(f"Pixel solto, perto da coluna {x + 1}, linha {y + 1}" + where(bad))
        soft = [i for i, im in enumerate(images, 1) if ((a := np.asarray(im.getchannel("A"))) % 255).any() and a.any()]
        if soft:
            out.append("Pixels meio transparentes, que borram a borda" + where(soft))
        if many:
            odd = [
                i for i, c in enumerate(colors, 1)
                if any(n <= 3 and not any(k in o for j, o in enumerate(colors, 1) if j != i) for k, n in c.items())
            ]
            if odd:
                out.append("Cor que só aparece em até 3 pixels e some nos outros quadros" + where(odd))
    if many:
        same = [i for i in range(2, len(images) + 1) if not compare(images[i - 1], images[i - 2]).getbbox()]
        if same:
            out.append("Quadro igual ao anterior" + where(same))
        if len(images) > 2 and not compare(images[-1], images[0]).getbbox():
            out.append("O último quadro repete o primeiro e dá uma travada na repetição")
        floor = [b[3] for b in boxes]
        tall = [b[3] - b[1] for b in boxes]
        if (gap := max(floor) - min(floor)) > max(2, h * 0.015):
            out.append(f"O ponto mais baixo muda {gap} pixels. Se ele não pula, o pé está saindo do chão")
        if (gap := max(tall) - min(tall)) > max(2, max(tall) * 0.1):
            out.append(f"A altura do desenho muda {gap} pixels entre os quadros. Confira se ele não cresceu nem encolheu")
        if len(images) > 3:
            arrays = [np.asarray(im.convert("RGBa")).astype(int) for im in images]
            step = [np.abs(a - b).sum() for a, b in zip(arrays, arrays[1:] + arrays[:1])]
            if step[-1] > 2.2 * np.median(step[:-1]) > 0:
                out.append("Do último quadro para o primeiro a mudança é grande e pode dar um pulo")
    if still is not None:
        base = still.render()
        box = base.getbbox()
        if box and (still.size == doc.size or max(*still.size, *doc.size) <= SMALL):
            a, b = box[3] - box[1], sorted(b[3] - b[1] for b in boxes)[len(boxes) // 2]
            if abs(a - b) > max(2, a * 0.08):
                out.append(f"O personagem tem {b} pixels de altura aqui e {a} na pose parada")
        if box and pixel and max(still.size) <= SMALL:
            base = shades(base)
            new = {k for c in colors for k in c} - set(base)
            if len(base) <= FEW and new:
                out.append(f"{len(new)} cor(es) que a pose parada não tem: " + ", ".join("#%02X%02X%02X" % k for k in sorted(new)[:4]))
    return out


def standing(lib, key):
    """Pose parada aprovada do mesmo personagem, de preferência na mesma direção."""
    row = lib.member(key)
    if row is None or row[1] == "Parado":
        return None
    scope = lib.db.execute("SELECT scope FROM cards WHERE id=?", (key,)).fetchone()[0]
    same = (row[0], "Parado", *row[2:])
    return next(
        (m["card"] for m in lib.members(scope)
         if m["state"] == "Aprovado" and (m["name"], m["action"], m["facing"], m["look"]) == same),
        None,
    )


def card(lib, key):
    """Avisos de uma ficha, guardados enquanto o programa está aberto."""
    still = standing(lib, key)
    saved = lib.__dict__.setdefault("checked", {})
    if (key, still) not in saved:
        saved[key, still] = review(lib.piece(key), lib.piece(still) if still else None)
    return saved[key, still]

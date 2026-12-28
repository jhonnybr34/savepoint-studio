"""Corrigir só o que o artista marcou.

Cada marca vira um recorte ampliado. A IA redesenha os recortes e o programa encaixa de volta apenas o miolo da marca,
com borda suave. Fora das marcas, nenhum pixel da arte muda.
"""

import json
import math

import cv2
import numpy as np
from PIL import Image, ImageDraw

from savepoint.atelie.arte import Frame, Piece, blank, decode, encode

MOST = 9
KEYS = ((0, 255, 0), (255, 0, 255), (0, 0, 255))  # Cor lisa no lugar do vazio, porque gerador erra transparência.


def cell(count):
    return 1024 if count == 1 else 512


def clean_marks(doc, marks):
    """Confere as marcas: quadro, retângulo em pixels da arte e o que corrigir."""
    if not 1 <= len(marks) <= MOST:
        raise ValueError(f"Marque de 1 a {MOST} erros por pedido.")
    out = []
    w, h = doc.size
    for m in marks:
        x, y, r, b = (round(v) for v in m["box"])
        x, y, r, b = max(0, x), max(0, y), min(w, r), min(h, b)
        if not 0 <= m["frame"] < len(doc.frames) or r - x < 2 or b - y < 2:
            raise ValueError("Uma das marcas ficou fora da arte.")
        note = " ".join(str(m["note"]).split())[:300]
        if not note:
            raise ValueError("Escreva o que corrigir em cada marca.")
        out.append(dict(frame=m["frame"], box=[x, y, r, b], note=note))
    return out


def window(size, area):
    """Quadrado em volta da marca, com sobra para a IA ver a vizinhança."""
    x, y, r, b = area
    side = max(2.2 * max(r - x, b - y), 0.16 * max(size), 24)
    side = round(min(side, max(size)) / 2) * 2
    left, top = round((x + r) / 2 - side / 2), round((y + b) / 2 - side / 2)
    return left, top, left + side, top + side


def flat_key(images):
    """A cor lisa mais distante das cores da arte."""
    seen = [np.asarray(im)[np.asarray(im)[..., 3] > 128][:, :3].astype(int) for im in images]
    seen = np.concatenate(seen) if seen else np.zeros((0, 3), int)
    if not len(seen):
        return KEYS[0]
    return max(KEYS, key=lambda k: np.percentile(np.abs(seen - k).sum(1), 1))


def cells(count):
    cols = math.ceil(math.sqrt(count))
    k = cell(count)
    return (cols * k, math.ceil(count / cols) * k), [(n % cols * k, n // cols * k) for n in range(count)]


def crisp(doc):
    """Pixel art pequena, que precisa voltar com as mesmas cores e sem borrar."""
    return max(doc.size) <= 256 and all(len(doc.render(i).getcolors(65536) or range(999)) <= 256 for i in range(len(doc.frames)))


def boards(doc, marks):
    """Folha de recortes limpa, a mesma folha com os círculos, e a cor lisa do fundo."""
    k = cell(len(marks))
    size, spots = cells(len(marks))
    crops = [doc.render(m["frame"]).crop(window(doc.size, m["box"])) for m in marks]
    key = flat_key(crops)
    way = Image.Resampling.NEAREST if crisp(doc) else Image.Resampling.LANCZOS
    page = Image.new("RGBA", size, (*key, 255))
    for im, at in zip(crops, spots):
        big = im.convert("RGBa").resize((k, k), way).convert("RGBA")
        page.alpha_composite(big, at)
    guide = page.copy()
    d = ImageDraw.Draw(guide)
    for n, (m, (ax, ay)) in enumerate(zip(marks, spots), 1):
        left, top, right, _ = window(doc.size, m["box"])
        s = k / (right - left)
        x, y, r, b = m["box"]
        oval = (ax + (x - left) * s, ay + (y - top) * s, ax + (r - left) * s, ay + (b - top) * s)
        d.ellipse(oval, outline="#FF2020", width=max(3, k // 128))
        d.text((ax + 12, ay + 8), str(n), fill="#FF2020", stroke_width=3, stroke_fill="white", font_size=k // 12)
    return page, guide, key


def shape(size, area):
    """Miolo da marca, de 0 a 1, com a borda suave para dentro."""
    x, y, r, b = area
    mask = Image.new("L", (size[0] * 4, size[1] * 4))
    ImageDraw.Draw(mask).ellipse((x * 4, y * 4, r * 4 - 1, b * 4 - 1), fill=255)
    m = np.asarray(mask.resize(size, Image.Resampling.BOX)).astype(np.float32) / 255
    soft = max(1.0, 0.1 * min(r - x, b - y))
    inside = cv2.distanceTransform((m > 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    return np.clip(inside / soft, 0, 1)


def coverage(rgb, key):
    """Quanto de cada pixel é desenho e quanto é a cor lisa do fundo, comparando com o desenho cheio mais perto."""
    solid = np.linalg.norm(rgb - key, axis=2) > 155
    solid = cv2.erode(solid.astype(np.uint8), np.ones((3, 3), np.uint8), borderValue=1)
    if not solid.any():
        return np.zeros(rgb.shape[:2], np.float32)
    _, label = cv2.distanceTransformWithLabels(1 - solid, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    table = np.zeros((label.max() + 1, 3), np.float32)
    table[label[solid > 0]] = rgb[solid > 0]
    way = table[label] - key
    share = ((rgb - key) * way).sum(2) / np.maximum((way * way).sum(2), 1)
    # Quase nada é ruído do gerador e quase tudo é desenho cheio.
    return np.where(solid > 0, 1, np.clip((share - 0.06) / 0.88, 0, 1)).astype(np.float32)


def settle(old, new, hole):
    """Acerta o recorte novo com o antigo olhando só fora da marca. Devolve também a diferença que sobrou."""
    a, b = old.astype(np.float32), new.astype(np.float32)
    out = (hole <= 0).astype(np.uint8)
    warp = np.eye(2, 3, dtype=np.float32)
    gray = [cv2.GaussianBlur(cv2.cvtColor(v.astype(np.uint8), cv2.COLOR_RGB2GRAY), (0, 0), 2) for v in (a, b)]
    try:
        stop = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-4)
        _, warp = cv2.findTransformECC(gray[0], gray[1], warp, cv2.MOTION_TRANSLATION, stop, out, 5)
    except cv2.error:
        pass
    if np.abs(warp[:, 2]).max() > 0.08 * a.shape[0]:
        warp = np.eye(2, 3, dtype=np.float32)
    size = (a.shape[1], a.shape[0])
    b = cv2.warpAffine(b, warp, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    # A cor da vizinhança imediata manda: é onde a emenda apareceria.
    reach = max(3, a.shape[0] // 12) | 1
    ring = (cv2.dilate((hole > 0).astype(np.uint8), np.ones((reach, reach), np.uint8)) > 0) & (hole <= 0)
    if ring.sum() > 20:
        b += np.clip(np.median((a - b)[ring], axis=0), -16, 16)
    outside = hole <= 0
    gap = float(np.abs(a - b)[outside].mean()) if outside.any() else 0.0
    return np.clip(b, 0, 255), gap


def patched(doc, marks, key, raw):
    """Arte corrigida a partir da folha de recortes que a IA devolveu."""
    size, spots = cells(len(marks))
    k = cell(len(marks))
    got = decode(raw)
    if abs(got.width / got.height - size[0] / size[1]) > 0.04:
        raise ValueError(f"A folha de recortes precisa voltar na mesma proporção: {size[0]} × {size[1]} pixels.")
    page = Image.new("RGBA", got.size, (*key, 255))
    page.alpha_composite(got)
    page = page.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    sharp = crisp(doc)
    before, _, _ = boards(doc, marks)
    images = [doc.render(i) for i in range(len(doc.frames))]
    colors = np.unique(np.concatenate([np.asarray(im).reshape(-1, 4) for im in images]), axis=0) if sharp else None
    for n, (m, (ax, ay)) in enumerate(zip(marks, spots), 1):
        area = window(doc.size, m["box"])
        side = area[2] - area[0]
        hole = shape(doc.size, m["box"])
        hole = np.asarray(Image.fromarray(hole).crop(area))
        old = np.asarray(before.crop((ax, ay, ax + k, ay + k)).convert("RGB"))
        new = np.asarray(page.crop((ax, ay, ax + k, ay + k)))
        new, gap = settle(old, new, cv2.resize(hole, (k, k), interpolation=cv2.INTER_LINEAR))
        if gap > 42:
            raise ValueError(
                f"O recorte {n} voltou com outro desenho em volta da marca. Edite a folha recebida e mude só o que está no círculo."
            )
        # O que voltou igual fica com os pixels originais, sem passar por ampliação e redução.
        moved = cv2.resize(np.abs(new - old).max(2), (side, side), interpolation=cv2.INTER_AREA)
        moved = cv2.dilate((moved > 14).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
        hole = hole * (moved if sharp else cv2.GaussianBlur(moved, (3, 3), 0))
        new = cv2.resize(new, (side, side), interpolation=cv2.INTER_AREA)
        im = images[m["frame"]]
        was = np.asarray(im.crop(area)).astype(np.float32)
        alpha = np.full((side, side), 255, np.float32)
        if (was[..., 3][hole > 0] < 250).any():
            # A marca pega a borda do desenho: a cor lisa volta a ser vazio, sem deixar franja.
            cover = coverage(new, np.float32(key))
            new = np.clip((new - (1 - cover[..., None]) * key) / np.maximum(cover[..., None], 0.05), 0, 255)
            alpha = cover * 255
        if sharp:
            tint = np.dstack([new, np.where(alpha >= 128, 255, 0)]).reshape(-1, 1, 4)
            solid = colors[colors[:, 3] > 0].astype(np.float32)
            near = np.concatenate([np.abs(p[..., :3] - solid[None, :, :3]).sum(2).argmin(1) for p in np.array_split(tint, 1 + len(tint) // 4096)])
            full = np.where(tint[:, 0, 3:] > 0, solid[near], 0).reshape(side, side, 4)
            out = np.where(hole[..., None] > 0, full, was)
        else:
            t = hole[..., None]
            a = was[..., 3:] * (1 - t) + alpha[..., None] * t
            rgb = was[..., :3] * was[..., 3:] * (1 - t) + new * alpha[..., None] * t
            out = np.dstack([rgb / np.maximum(a, 1), a])
            out = np.where(t > 0, out, was)
        part = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGBA")
        left, top = max(0, area[0]), max(0, area[1])
        inner = part.crop((left - area[0], top - area[1], min(area[2], im.width) - area[0], min(area[3], im.height) - area[1]))
        im.paste(inner, (left, top))
    fixed = Piece(images[0])
    fixed.frames = [Frame([im], f.ms) for im, f in zip(images, doc.frames)]
    return fixed


def order(title, doc, marks, hero):
    many = len(doc.frames) > 1
    size, _ = cells(len(marks))
    n = 1 if hero else 0
    lines = [
        f"CORRIGIR PARTES\nA arte {title} já está boa. Conserte só os defeitos marcados e não redesenhe o resto.",
        "Imagens, na ordem em que chegam",
    ]
    if hero:
        lines.append("Imagem 1: arte aprovada do personagem. Ela diz como cada detalhe deve ser.")
    lines += [
        f"Imagem {n + 1}: folha de recortes ampliados. É esta imagem que você edita e devolve.",
        f"Imagem {n + 2}: a mesma folha com um círculo vermelho e um número em cada defeito. Serve só para achar o lugar.",
        f"Imagem {n + 3}: " + ("todos os quadros da animação" if many else "a arte inteira") + ", para comparar com as partes que saíram certas.",
        "",
        "O que corrigir",
    ]
    lines += [
        f"Recorte {i}" + (f" (quadro {m['frame'] + 1})" if many else "") + f": {m['note']}" for i, m in enumerate(marks, 1)
    ]
    lines += [
        "",
        "Regras",
        f"- Devolva a folha de recortes inteira, {size[0]} × {size[1]} pixels, com os recortes nos mesmos lugares.",
        "- Mude só o que está dentro do círculo. Mesma pose, mesmo enquadramento, mesma linha, mesma luz e mesmas cores em volta.",
        "- O detalhe novo acompanha a dobra e a inclinação do corpo naquele quadro, com a mesma espessura e a mesma sombra dos vizinhos.",
        "- Enfeite fica preso ao mesmo lado do corpo da arte aprovada. O que está na frente da coxa continua na frente: com a "
        "perna em pé, olha para onde o personagem olha; com a coxa levantada, vai para a parte de CIMA dela, perto do contorno "
        "de cima, e aparece mais fino por estar de lado.",
        "- Não desenhe círculo, número nem texto. A cor lisa do fundo continua lisa e igual.",
    ]
    return "\n".join(lines)


def ask(lib, scope, item, marks, hero=None):
    """Cria o pedido de correção e guarda as folhas dele."""
    from savepoint.ia.direcao import enqueue, guide_sheet

    doc = lib.piece(item["id"])
    marks = clean_marks(doc, marks)
    page, guide, key = boards(doc, marks)
    whole, _ = guide_sheet(doc)
    title = item["title"][:120] + " • corrigida"
    code = enqueue(lib, scope, title, order(item["title"], doc, marks, hero), [hero["id"]] if hero else [])
    with lib.db:
        lib.db.execute(
            "INSERT INTO fixes VALUES (?,?,?,?,?,?)",
            (code, item["id"], json.dumps(dict(marks=marks, key=key), ensure_ascii=False), encode(page), encode(guide), encode(whole)),
        )
    return code


def waiting(lib, code):
    return lib.db.execute("SELECT * FROM fixes WHERE request=?", (code,)).fetchone()


def result(lib, row, raw):
    data = json.loads(row["marks"])
    return patched(lib.piece(row["source"]), data["marks"], tuple(data["key"]), raw), data["marks"]


def proof(lib, row, raw):
    """Antes em cima e depois embaixo, já encaixado na arte, para a IA conferir o próprio trabalho."""
    doc, marks = result(lib, row, raw)
    old = lib.piece(row["source"])
    k = 360
    out = Image.new("RGB", (k * len(marks), 2 * k + 8), "#3A3A3E")
    for n, m in enumerate(marks):
        for r, d in enumerate((old, doc)):
            im = d.render(m["frame"]).crop(window(d.size, m["box"])).resize((k, k), Image.Resampling.LANCZOS)
            out.paste(im, (n * k, r * (k + 8)), im)
    return out


def finish(lib, req, row, raw):
    """Guarda a versão corrigida em outra ficha, no mesmo lugar do personagem. Roda dentro da gravação da entrega."""
    doc, marks = result(lib, row, raw)
    source = row["source"]
    was = lib.db.execute("SELECT * FROM cards WHERE id=?", (source,)).fetchone()
    said = "\n".join(f"Quadro {m['frame'] + 1}: {m['note']}" for m in marks)
    notes = (f"Correção da ficha {source}\n{said}\n\n" + (was["notes"] or ""))[:12000]
    key = lib._store_piece(req["project"], dict(title=req["title"], category=was["category"], notes=notes, state="Em revisão"), doc)
    # O pedido original acompanha a ficha nova. Assim ela ainda pode ser refeita ou passada a limpo.
    lib.db.execute("INSERT INTO origins SELECT ?,title,prompt,refs,sheet FROM origins WHERE card=?", (key, source))
    lib.db.execute("INSERT INTO hits SELECT ?,frames FROM hits WHERE card=?", (key, source))
    if member := lib.member(source):
        lib._join(key, member)
    if piece := lib.kit_piece(source):
        lib._put_piece(key, piece)
    if not lib.db.execute("DELETE FROM requests WHERE id=?", (req["id"],)).rowcount:
        raise ValueError("Pedido já entregue.")
    return key

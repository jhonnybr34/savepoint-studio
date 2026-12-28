"""Folha única do personagem, para qualquer engine: PNG, JSON, Aseprite e recurso do Godot."""

import json
import math
import re
from pathlib import Path

import numpy as np

from savepoint.atelie.arte import Frame, MAX_PIXELS, Piece, blank
from savepoint.biblioteca.memoria import FACINGS, search_key

LOOPS = ("Parado", "Andar", "Correr")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", search_key(s)).strip("_") or "arte"


def chosen(members, drafts=False):
    """Uma ficha por ação e direção: a aprovada mais nova. O teste aceita também as que estão em revisão."""
    best = {}
    for state in ("Aprovado", "Em revisão") if drafts else ("Aprovado",):
        for m in members:
            if m["state"] == state:
                best.setdefault((m["action"], m["facing"]), m)
    actions = list(dict.fromkeys(["Parado", "Andar", "Correr", *sorted(a for a, _ in best)]))
    return [best[a, f] for a in actions for f in FACINGS if (a, f) in best]


def solid(im):
    return np.asarray(im.getchannel("A")) >= 8


def measure(images):
    """Ponto do pé: chão no pixel mais baixo da sequência, centro no meio do peso do desenho."""
    masks = [solid(im) for im in images]
    if not any(m.any() for m in masks):
        raise ValueError("Uma das animações está vazia.")
    whole = np.any(masks, axis=0)
    rows, cols = np.flatnonzero(whole.any(1)), np.flatnonzero(whole.any(0))
    x = int(np.median(np.concatenate([np.nonzero(m)[1] for m in masks])))
    return x, int(rows[-1]) + 1, (int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1)


def fresh(folder, name):
    out, n = Path(folder) / name, 1
    while out.exists():
        n += 1
        out = Path(folder) / f"{name}_{n}"
    return out


def icon_sheet(lib, cards, name, folder):
    """Ícones escolhidos numa folha só, em células iguais, e também um arquivo para cada."""
    images = [(c["title"], lib.piece(c["id"]).render(0)) for c in cards]
    if not images:
        raise ValueError("Marque pelo menos um ícone.")
    side = max(max(im.size) for _, im in images)
    cols = math.ceil(math.sqrt(len(images)))
    rows = math.ceil(len(images) / cols)
    if side * cols > 16384 or side * side * cols * rows > MAX_PIXELS * 2:
        raise ValueError("A folha ficaria grande demais. Marque menos ícones ou ajuste os pixels antes.")
    sheet, listed, used = blank((side * cols, side * rows)), [], set()
    pieces = {}
    for n, (title, im) in enumerate(images):
        label = base = slug(title)
        k = 1
        while label in used:
            k += 1
            label = f"{base}_{k}"
        used.add(label)
        cell = blank((side, side))
        cell.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
        x, y = n % cols * side, n // cols * side
        sheet.paste(cell, (x, y))
        pieces[label] = cell
        listed.append(
            dict(filename=label, frame=dict(x=x, y=y, w=side, h=side), rotated=False, trimmed=False,
                 spriteSourceSize=dict(x=0, y=0, w=side, h=side), sourceSize=dict(w=side, h=side), duration=100)
        )
    file = slug(name)
    out = fresh(folder, file)
    (out / "separados").mkdir(parents=True)
    sheet.save(out / (file + ".png"))
    for label, cell in pieces.items():
        cell.save(out / "separados" / (label + ".png"))
    meta = dict(app="Save Point Studio", image=file + ".png", format="RGBA8888", size=dict(w=sheet.width, h=sheet.height), scale="1")
    (out / (file + ".json")).write_text(json.dumps(dict(frames=listed, meta=meta), indent=2, ensure_ascii=False), "utf8", newline="\n")
    return out, side, len(listed)


class Pack:
    """Todas as animações no mesmo tamanho de célula, com o pé sempre no mesmo lugar."""

    def __init__(self, lib, name, members, drafts=False):
        self.name = name
        self.anims = []
        for m in chosen(members, drafts):
            doc = lib.piece(m["card"])
            images = [doc.render(i) for i in range(len(doc.frames))]
            self.anims.append(
                dict(
                    name=slug(m["action"] + " " + m["facing"]), action=m["action"], facing=m["facing"], card=m["card"],
                    images=images, times=[f.ms for f in doc.frames], foot=measure(images),
                    loop=m["action"] in LOOPS,
                    hits=[n for n in lib.hits(m["card"]) if n < len(images)],
                )
            )
        if not self.anims:
            raise ValueError("Aprove pelo menos uma ficha deste personagem para exportar.")
        if len({a["name"] for a in self.anims}) < len(self.anims):
            raise ValueError("Há duas ações com nomes quase iguais. Mude o nome de uma delas.")
        # 1 pixel de folga impede que a engine puxe a cor da célula ao lado.
        left = max(x - b[0] for x, y, b in (a["foot"] for a in self.anims)) + 1
        right = max(b[2] - x for x, y, b in (a["foot"] for a in self.anims)) + 1
        top = max(y - b[1] for x, y, b in (a["foot"] for a in self.anims)) + 1
        self.cell = left + right, top + 1
        self.pivot = left, top
        self.cols = max(len(a["images"]) for a in self.anims)
        w, h = self.cell[0] * self.cols, self.cell[1] * len(self.anims)
        if max(w, h) > 16384 or w * h > MAX_PIXELS * 2:
            raise ValueError("A folha ficaria grande demais. Ajuste os pixels das animações antes de exportar.")

    def heights(self):
        """Altura do personagem em cada animação, para avisar quando as escalas não combinam."""
        return {a["name"]: a["foot"][2][3] - a["foot"][2][1] for a in self.anims}

    def frames(self):
        for a in self.anims:
            x, y, _ = a["foot"]
            for im in a["images"]:
                cell = blank(self.cell)
                cell.paste(im, (self.pivot[0] - x, self.pivot[1] - y))
                yield cell

    def sheet(self):
        cw, ch = self.cell
        sheet = blank((cw * self.cols, ch * len(self.anims)))
        cells, listed, tags = self.frames(), [], []
        for row, a in enumerate(self.anims):
            tags.append({"name": a["name"], "from": len(listed), "to": len(listed) + len(a["images"]) - 1, "direction": "forward", "repetir": a["loop"]})
            if a["hits"]:
                # O nome data é o campo livre que o Aseprite e os importadores já leem.
                tags[-1].update(golpe=a["hits"], data="golpe=" + ",".join(map(str, a["hits"])))
            for col, ms in enumerate(a["times"]):
                box = dict(x=col * cw, y=row * ch, w=cw, h=ch)
                sheet.paste(next(cells), (box["x"], box["y"]))
                listed.append(
                    dict(
                        filename=f"{a['name']}_{col}", frame=box, rotated=False, trimmed=False,
                        spriteSourceSize=dict(x=0, y=0, w=cw, h=ch), sourceSize=dict(w=cw, h=ch), duration=ms,
                    )
                )
        px, py = self.pivot
        meta = dict(
            app="Save Point Studio", image=slug(self.name) + ".png", format="RGBA8888",
            size=dict(w=sheet.width, h=sheet.height), scale="1", frameTags=tags,
            slices=[dict(name="pe", color="#0000ffff", keys=[dict(frame=0, bounds=dict(x=0, y=0, w=cw, h=ch), pivot=dict(x=px, y=py))])],
        )
        return sheet, dict(frames=listed, meta=meta)

    def ase(self):
        images = list(self.frames())
        times = [ms for a in self.anims for ms in a["times"]]
        doc = Piece(images[0])
        doc.names = [self.name]
        doc.frames = [Frame([im], ms) for im, ms in zip(images, times)]
        return doc.ase([(t["name"], t["from"], t["to"]) for t in self.sheet()[1]["meta"]["frameTags"]], self.pivot)

    def godot(self):
        cw, ch = self.cell
        parts = [
            '[gd_resource type="SpriteFrames" format=3]',
            f'[ext_resource type="Texture2D" path="{slug(self.name)}.png" id="1"]',
        ]
        anims = []
        for row, a in enumerate(self.anims):
            shown = []
            for col, ms in enumerate(a["times"]):
                key = f"f{row}_{col}"
                parts.append(
                    f'[sub_resource type="AtlasTexture" id="{key}"]\natlas = ExtResource("1")\n'
                    f"region = Rect2({col * cw}, {row * ch}, {cw}, {ch})"
                )
                shown.append('{"duration": %.4f, "texture": SubResource("%s")}' % (ms / a["times"][0], key))
            anims.append(
                '{"frames": [%s], "loop": %s, "name": &"%s", "speed": %.4f}'
                % (", ".join(shown), str(a["loop"]).lower(), a["name"], 1000 / a["times"][0])
            )
        parts.append("[resource]\nanimations = [" + ",\n".join(anims) + "]")
        return "\n\n".join(parts) + "\n"

    def guide(self):
        cw, ch = self.cell
        px, py = self.pivot
        file = slug(self.name)
        rows = "\n".join(
            f"Linha {n}: {a['name']}, {len(a['images'])} quadro(s), {'/'.join(map(str, dict.fromkeys(a['times'])))} ms" + (", repete" if a["loop"] else ", toca uma vez")
            + (", golpe no quadro " + " e ".join(str(n + 1) for n in a["hits"]) if a["hits"] else "")
            for n, a in enumerate(self.anims, 1)
        )
        hit = (
            "O golpe acerta nos quadros marcados em golpe no .json, contando do zero. Use esse quadro para tirar vida do inimigo.\n"
            if any(a["hits"] for a in self.anims) else ""
        )
        return f"""{self.name}

Cada linha da folha é uma animação. Todas as células têm {cw} x {ch} pixels.
O pé fica em X {px}, Y {py}, contando do canto de cima à esquerda da célula.

{rows}

QUALQUER ENGINE
Use {file}.png e corte em células de {cw} x {ch}. O {file}.json traz nome, posição e tempo de cada quadro, no formato do Aseprite.
Desligue o filtro da textura para a pixel art não borrar.
{hit}
GODOT 4
Copie {file}.png e {file}.tres para a mesma pasta do projeto. Num AnimatedSprite2D, arraste o .tres para Sprite Frames.
Desligue Centered e use Offset X {-px}, Y {-py}. Em Texture, Filter, escolha Nearest.

UNITY
Com o pacote 2D Aseprite Importer, arraste {file}.aseprite para o projeto: cada animação já vem separada pelo nome.
Sem o pacote, use o PNG: Sprite Mode Multiple, Filter Mode Point, Compression None. No Sprite Editor, corte por Cell Size {cw} x {ch}, com Pivot Custom X {px / cw:.4f}, Y {1 - py / ch:.4f}.
"""

    def save(self, folder):
        """Grava numa pasta nova. Nada que já existe é trocado."""
        file = slug(self.name)
        out = fresh(folder, file)
        sheet, data = self.sheet()
        texts = {".json": json.dumps(data, indent=2, ensure_ascii=False), ".tres": self.godot()}
        packed, guide = self.ase(), self.guide()
        out.mkdir()
        sheet.save(out / (file + ".png"))
        for ext, body in texts.items():
            (out / (file + ext)).write_text(body, "utf8", newline="\n")
        (out / (file + ".aseprite")).write_bytes(packed)
        (out / "LEIA-ME.txt").write_text(guide, "utf-8-sig")
        return out

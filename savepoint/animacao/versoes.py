"""Versões do mesmo personagem: outra cor sem IA ou outra roupa, cabelo e rosto por pedido."""

import copy
import json
import re

import cv2
import numpy as np
from PIL import Image

from PySide6.QtCore import QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

from savepoint.atelie.arte import Frame, Piece
from savepoint.atelie.letras import apart
from savepoint.widgets import btn, fit, line, qimage, run_job, text, warn

OPPOSITE = {
    "Direita": "Esquerda", "Frente direita": "Frente esquerda", "Costas direita": "Costas esquerda",
}
OPPOSITE |= {b: a for a, b in OPPOSITE.items()}

CHANGES = {
    "Cores": "Troca as cores aqui mesmo, sem IA, em todas as artes aprovadas de uma vez.",
    "Cabelo ou pelo": "Ex. cabelo curto e cacheado, no mesmo tom.",
    "Roupa": "Ex. casaco de inverno com pele na gola, calça grossa.",
    "Calçado": "Ex. botas altas de couro com fivela.",
    "Chapéu ou acessório": "Ex. chapéu de palha de aba larga.",
    "Rosto": "Ex. focinho mais largo, cicatriz no olho direito.",
    "Expressão": "Ex. bravo, dentes aparecendo e sobrancelha baixa.",
    "Marcas e manchas": "Ex. manchas pretas nas costas e nas patas.",
    "Outra mudança": "Descreva só o que muda. O resto continua igual.",
}


def mirrored(doc):
    out = Piece(doc.render(0))
    out.frames = [Frame([doc.render(i).transpose(Image.Transpose.FLIP_LEFT_RIGHT)], f.ms) for i, f in enumerate(doc.frames)]
    return out


def lab(colors):
    c = np.asarray(colors, np.float32).reshape(1, -1, 3) / 255
    return cv2.cvtColor(c, cv2.COLOR_RGB2LAB)[0]


def rgb(values):
    c = cv2.cvtColor(np.asarray(values, np.float32).reshape(1, -1, 3), cv2.COLOR_LAB2RGB)[0]
    return np.clip(np.round(c * 255), 0, 255).astype(np.uint8)


class Dye:
    """Partes do personagem por cor e altura. A mesma troca vale para todos os quadros de todas as artes.

    Cabelo e calça podem usar o mesmo roxo: a altura no corpo separa os dois.
    """

    def __init__(self, docs, recipe=None, names=None, body=True):
        self.docs = docs
        self.body = body
        self.named = bool(names) and all(names)
        self.frames = [[np.asarray(d.render(i)) for i in range(len(d.frames))] for d in docs]
        if not any((f[..., 3] > 0).any() for group in self.frames for f in group):
            raise ValueError("As artes estão vazias.")
        # Altura do corpo em cada arte, medida do chão para cima. A primeira arte dá a escala das outras.
        self.tall = []
        for group in self.frames:
            high = float(np.median([np.ptp(np.flatnonzero((f[..., 3] > 0).any(1))) + 1 for f in group if f[..., 3].any()] or [1]))
            first = recipe["alto"] if recipe and "alto" in recipe else self.tall[0] if self.tall else high
            self.tall.append(first if 0.75 < high / first < 1.35 else high)
        self.new = {}
        self.picked = {}
        if self.named:
            self.name_parts(names, recipe)
            return
        if recipe:
            self.colors = np.array([tuple(bytes.fromhex(c)) for c in recipe["tons"]], np.uint8)
            self.count = np.ones(len(self.colors), int)
            self.lab = lab(self.colors)
            self.parts = [dict(tones=q["t"], low=q["b"], high=q["a"], size=1) for q in recipe["partes"]]
            for n, q in enumerate(recipe["partes"]):
                self.new.update({(n, i): tuple(bytes.fromhex(v)) for i, v in zip(q["t"], q["n"])})
            return
        seen = np.concatenate([f[f[..., 3] > 0][:, :3] for group in self.frames for f in group])
        every, count = np.unique(seen, axis=0, return_counts=True)
        if len(every) <= 48:
            self.colors, self.count = every, count
        else:
            # Arte pintada tem milhares de tons. Uma amostra pequena serve para agrupar.
            small = Image.fromarray(np.repeat(every, np.minimum(count, 40), axis=0)[None]).quantize(40).convert("RGB")
            self.colors, self.count = np.unique(np.asarray(small)[0], axis=0, return_counts=True)
        self.lab = lab(self.colors)
        self.parts = self.split(self.group())

    def name_parts(self, names, recipe):
        """Usa as partes que vieram com o desenho. Aqui nada é adivinhado."""
        code = lambda c: tuple(bytes.fromhex(c))
        self.count_of = {}
        for group in self.frames:
            for f in group:
                every, count = np.unique(f[f[..., 3] > 0][:, :3], axis=0, return_counts=True)
                for c, n in zip(every, count):
                    c = tuple(int(v) for v in c)
                    self.count_of[c] = self.count_of.get(c, 0) + int(n)
        tones = sorted(self.count_of)
        self.colors = np.array(tones, np.uint8)
        self.count = np.array([self.count_of[c] for c in tones])
        self.lab = lab(self.colors)
        at = {c: i for i, c in enumerate(tones)}
        labels = list(dict.fromkeys(n for doc in names for n in doc))
        self.table = np.full((len(self.docs), len(tones)), -1)
        self.parts = []
        for n, label in enumerate(labels):
            mine = set()
            for d, doc in enumerate(names):
                for c in doc.get(label, ()):
                    if (i := at.get(code(c))) is not None:
                        self.table[d, i] = n
                        mine.add(i)
            tones_ = sorted(mine, key=lambda i: self.lab[i, 0])
            self.parts.append(dict(name=label, tones=tones_, low=-9.0, high=9.0, size=float(self.count[tones_].sum())))
        for n, q in enumerate(self.parts):
            saved = recipe["nomes"].get(q["name"]) if recipe else None
            if not saved:
                continue
            old = [code(c) for c in saved]
            fresh = [code(c) for c in saved.values()]
            known, goal = lab(old), lab(fresh)
            for i in q["tones"]:
                k = int(((known - self.lab[i]) ** 2).sum(1).argmin())
                if tuple(int(v) for v in self.colors[i]) == old[k]:
                    self.new[n, i] = fresh[k]
                else:
                    # Tom novo da mesma parte: acompanha o vizinho mais parecido.
                    moved = goal[k].copy()
                    moved[0] = np.clip(moved[0] + self.lab[i, 0] - known[k, 0], 0, 100)
                    self.new[n, i] = tuple(int(v) for v in rgb([moved])[0])

    def names_after(self, doc, names):
        """Partes da arte nova. Tons que ficaram iguais entre partes são separados por um ponto de cor."""
        used, out = set(), {}
        code = lambda c: tuple(bytes.fromhex(c))
        at = {tuple(int(v) for v in c): i for i, c in enumerate(self.colors)}
        order = [(n, q["name"], c) for n, q in enumerate(self.parts) for c in names[doc].get(q["name"], ())]
        for n, label, c in order:
            i = at.get(code(c))
            if i is None:
                continue
            color = apart(self.new.get((n, i), code(c)), used)
            used.add(color)
            if color != code(c):
                self.new[n, i] = color
            out.setdefault(label, []).append("%02X%02X%02X" % color)
        return out

    def group(self):
        """Junta tons do mesmo material pela matiz. Cinza, preto e branco formam famílias próprias."""
        l, a, b = self.lab.T
        chroma, hue = np.hypot(a, b), np.degrees(np.arctan2(b, a)) % 360
        left = [int(i) for i in np.argsort(-self.count)]
        gray = [i for i in left if chroma[i] < 9 or l[i] < 14]
        left = [i for i in left if i not in gray]
        out = []
        while left:
            seed = left[0]
            near = [i for i in left if abs((hue[i] - hue[seed] + 180) % 360 - 180) <= 15 and abs(chroma[i] - chroma[seed]) < 30]
            out.append(near)
            left = [i for i in left if i not in near]
        # O contorno quase preto fica separado do pelo ou do metal claro.
        out += [g for g in ([i for i in gray if l[i] >= 25], [i for i in gray if l[i] < 25]) if g]
        return [sorted(g, key=lambda i: l[i]) for g in out]

    def small(self, side=420):
        """Cópia leve só do primeiro quadro, para a tela responder na hora em arte grande."""
        frame = self.frames[0][0]
        x0, y0, x1, y1 = Image.fromarray(frame).getbbox() or (0, 0, frame.shape[1], frame.shape[0])
        im = Image.fromarray(frame).crop((x0, y0, x1, y1))
        part = min(1, side / max(im.size))
        if part < 1:
            im = im.resize((max(1, round(im.width * part)), max(1, round(im.height * part))), Image.Resampling.NEAREST)
        out = copy.copy(self)
        out.frames, out.tall = [[np.asarray(im)]], [self.tall[0] * part]
        out.seen = out.where(0, out.frames[0][0])
        return out

    def where(self, doc, frame):
        """Tom mais próximo e altura no corpo de cada pixel visível."""
        if hasattr(self, "seen"):
            return self.seen
        mask = frame[..., 3] > 0
        every, back = np.unique(frame[mask][:, :3], axis=0, return_inverse=True)
        mine = lab(every)
        near = np.empty(len(every), int)
        far = np.empty(len(every))
        for at in range(0, len(every), 4096):
            d = ((mine[at : at + 4096, None] - self.lab[None]) ** 2).sum(2)
            near[at : at + 4096], far[at : at + 4096] = d.argmin(1), d.min(1)
        rows = np.flatnonzero(mask.any(1))
        floor = rows[-1] + 1 if len(rows) else 0
        height = (floor - np.nonzero(mask)[0] - 0.5) / self.tall[doc]
        return mask, every, mine, near, far, back.reshape(-1), height

    def split(self, families):
        """Corta a família onde ela some por uma faixa do corpo: cabelo em cima, calça embaixo."""
        steps = 50
        rows = np.zeros((len(self.colors), steps))
        for doc, group in enumerate(self.frames):
            for f in group[:8]:
                if f[..., 3].any():
                    _, _, _, near, _, back, height = self.where(doc, f)
                    np.add.at(rows, (near[back], np.clip(height * steps, 0, steps - 1).astype(int)), 1)
        out = []
        for tones in families:
            line_ = rows[tones].sum(0)
            busy = line_ > max(line_.max() * 0.08, 0)
            cuts, last = [], None
            for y in np.flatnonzero(busy):
                if last is not None and y - last > 4:
                    cuts.append((last + y + 1) / 2 / steps)
                last = y
            # Só personagem tem cabelo em cima e calça embaixo. Num relógio, o dourado é uma parte só.
            edges = [-9.0, *(cuts if self.body else ()), 9.0]
            for low, high in zip(edges, edges[1:]):
                size = line_[[low <= (y + 0.5) / steps < high for y in range(steps)]].sum()
                out.append(dict(tones=list(tones), low=round(low, 3), high=round(high, 3), size=float(size)))
        return sorted(out, key=lambda q: -q["size"])

    def places(self, near, back, height, doc=0):
        """Número da parte de cada pixel visível, ou -1."""
        tone = near[back]
        if self.named:
            return self.table[doc][tone]
        out = np.full(len(tone), -1)
        for n, q in enumerate(self.parts):
            out[np.isin(tone, q["tones"]) & (height >= q["low"]) & (height < q["high"])] = n
        return out

    def map(self, doc=0, n=0):
        """Parte e tom em cada pixel de um quadro, para o clique no desenho."""
        frame = self.frames[doc][n]
        mask, _, _, near, _, back, height = self.where(doc, frame)
        part, tone = np.full(mask.shape, -1), np.full(mask.shape, -1)
        part[mask], tone[mask] = self.places(near, back, height, doc), near[back]
        return part, tone

    def paint(self, n, color, light=0, only=None):
        """Leva os tons para a cor nova e mantém a diferença entre luz e sombra."""
        target = lab([color])[0]
        tones = self.parts[n]["tones"]
        if only is None:
            self.picked[n] = tuple(color), light
        part = self.lab[tones]
        middle = np.average(part[:, 0], weights=self.count[tones])
        # O contorno só ganha um tom da cor. Se clareasse, o desenho perderia o recorte.
        goal = (middle if middle < 20 and len(tones) > 1 and only is None else target[0]) + light
        for i, (l, _, _) in zip(tones, part):
            if only is not None and i != only:
                continue
            value = float(np.clip(goal + (0 if only is not None else (l - middle) * 0.9), 3, 98))
            # Perto do preto e do branco a cor some, como na luz de verdade.
            keep = min(1, value / 30, (100 - value) / 18)
            self.new[n, i] = tuple(int(v) for v in rgb([[value, target[1] * keep, target[2] * keep]])[0])

    def recipe(self):
        """Troca feita aqui, para repetir igual numa animação que chegar depois."""
        code = lambda c: "%02X%02X%02X" % tuple(int(v) for v in c)
        if self.named:
            return dict(nomes={
                q["name"]: {code(self.colors[i]): code(self.new[n, i]) for i in q["tones"] if (n, i) in self.new}
                for n, q in enumerate(self.parts) if any((n, i) in self.new for i in q["tones"])
            })
        used = []
        for n, q in enumerate(self.parts):
            tones = [i for i in q["tones"] if (n, i) in self.new]
            if tones:
                used.append(dict(t=tones, b=q["low"], a=q["high"], n=[code(self.new[n, i]) for i in tones]))
        return dict(alto=self.tall[0], tons=[code(c) for c in self.colors], partes=used)

    def reset(self, n):
        self.picked.pop(n, None)
        for i in self.parts[n]["tones"]:
            self.new.pop((n, i), None)

    def shown(self, n):
        """Tom do meio da parte, já com a troca."""
        tones = self.parts[n]["tones"]
        i = max(tones, key=lambda i: self.count[i])
        return self.new.get((n, i), tuple(int(v) for v in self.colors[i]))

    def apply(self, doc=0, n=0):
        frame = self.frames[doc][n]
        if not self.new or not frame[..., 3].any():
            return Image.fromarray(frame)
        mask, every, mine, near, far, back, height = self.where(doc, frame)
        part = self.places(near, back, height, doc)
        made = frame[mask][:, :3].copy()
        for (p, i), color in self.new.items():
            # Cor que não existia na escolha, como um brilho novo no golpe, continua igual.
            pick = (part == p) & (near[back] == i) & (far[back] < 260)
            if not pick.any():
                continue
            goal = lab([color])[0]
            which, again = np.unique(back[pick], return_inverse=True)
            moved = np.tile(goal, (len(which), 1))
            moved[:, 0] = np.clip(goal[0] + mine[which, 0] - self.lab[i, 0], 0, 100)
            tint = rgb(moved)
            tint[(every[which] == self.colors[i]).all(1)] = color
            made[pick] = tint[again.reshape(-1)]
        out = frame.copy()
        out[mask, :3] = made
        return Image.fromarray(out)

    def lit(self, n, made=None, part=None):
        """Desenho apagado com a parte acesa, para reconhecer sem ler."""
        im = np.asarray(made or self.apply()).copy()
        part = self.map()[0] if part is None else part
        off = part != n
        gray = im[..., :3].mean(2, keepdims=True)
        im[off, :3] = (gray * 0.25 + 34).repeat(3, 2).astype(np.uint8)[off]
        im[off, 3] = (im[off, 3] * 0.55).astype(np.uint8)
        return Image.fromarray(im)

    def result(self):
        out = []
        for d, doc in enumerate(self.docs):
            images = [self.apply(d, n) for n in range(len(doc.frames))]
            piece = Piece(images[0])
            piece.frames = [Frame([im], f.ms) for im, f in zip(images, doc.frames)]
            out.append(piece)
        return out


READY = {
    "Vermelho": "#B83A3A", "Rosa": "#E58BB0", "Laranja": "#D9793A", "Dourado": "#D9A53A", "Verde": "#4B9A54",
    "Verde-água": "#3FA39B", "Azul": "#3F6FC4", "Azul claro": "#7FB4E6", "Roxo": "#7D55B8", "Marrom": "#7A4E34",
    "Preto": "#2C2C34", "Cinza": "#7E828C", "Branco": "#E4E6EC",
}


class Picture(QWidget):
    """O desenho grande. Clicar numa parte escolhe essa parte."""

    def __init__(self, chosen):
        super().__init__()
        self.setMinimumSize(340, 430)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chosen, self.image, self.box = chosen, None, None

    def show_image(self, im):
        self.image = im
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#17181b"))
        if self.image is None:
            return
        pic = fit(qimage(self.image), self.width() - 20, self.height() - 20)
        self.box = QRect((self.width() - pic.width()) // 2, (self.height() - pic.height()) // 2, pic.width(), pic.height())
        p.drawImage(self.box.topLeft(), pic)

    def mousePressEvent(self, event):
        if self.box and self.box.contains(at := event.position().toPoint()):
            self.chosen(
                (at.x() - self.box.x()) * self.image.width // self.box.width(),
                (at.y() - self.box.y()) * self.image.height // self.box.height(),
            )


class DyeDialog(QDialog):
    """Clique numa parte do desenho e escolha a cor. O resultado aparece na hora."""

    def __init__(self, parent, docs, look, names=None, single=None):
        super().__init__(parent)
        self.names = names
        self.dye = Dye(docs, names=names, body=not single)
        self.mini = self.dye.small()
        self.part, self.tone = 0, None
        self.places, self.tones = self.mini.map()
        self.past = []
        self.setWindowTitle(f"Mudar cores • {look}" if single else f"Cores da versão {look}")
        self.resize(960, 640)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(18)
        left = QVBoxLayout()
        self.view = Picture(self.click)
        left.addWidget(self.view, 1)
        self.before = QPushButton("Segure para ver como era")
        self.before.pressed.connect(lambda: self.view.show_image(Image.fromarray(self.mini.frames[0][0])))
        self.before.released.connect(self.refresh)
        left.addWidget(self.before)
        lay.addLayout(left, 4)
        side = QVBoxLayout()
        side.setSpacing(10)
        side.addWidget(text("1. O que vai mudar?" if self.dye.named else "1. Clique no desenho, na parte que vai mudar", "section"))
        total = sum(q["size"] for q in self.dye.parts)
        self.list = QListWidget()
        self.zoomed = text("")
        self.zoomed.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.dye.named:
            self.shown = [n for n, q in enumerate(self.dye.parts) if q["tones"]]
            self.list.setIconSize(QSize(26, 26))
            for n in self.shown:
                self.list.addItem(QListWidgetItem(self.dye.parts[n]["name"]))
            self.list.currentRowChanged.connect(lambda r: self.choose(self.shown[r]) if r >= 0 else None)
            side.addWidget(self.list, 1)
        else:
            # Sem partes com nome, mostra exatamente o que vai mudar e avisa do limite.
            self.shown = []
            self.list.hide()
            self.zoomed.setMinimumHeight(190)
            side.addWidget(self.zoomed, 1)
            painted = len(docs) and len(np.unique(self.dye.frames[0][0].reshape(-1, 4), axis=0)) > 97
            side.addWidget(
                text(
                    "Só a parte acesa muda. "
                    + (
                        ("Esta arte foi pintada: tons parecidos de outras partes podem mudar junto. Se acontecer, "
                        + (
                            "peça a mudança à IA, com esta imagem marcada."
                            if single else "peça a versão para a IA, em Nova versão, marcando o que muda."
                        ))
                        if painted else
                        "Esta arte não veio com as partes separadas. Se pegar demais, marque Mudar só o tom."
                    ),
                    "muted", True,
                )
            )
        side.addWidget(text("2. Escolha a cor nova", "section"))
        grid = QGridLayout()
        grid.setSpacing(6)
        for k, (name, color) in enumerate(READY.items()):
            b = QPushButton()
            b.setFixedSize(40, 34)
            b.setToolTip(name)
            b.setAccessibleName(name)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"background:{color};border:1px solid #4a4d54;border-radius:8px;padding:0")
            b.clicked.connect(lambda _=False, c=color: self.use(c))
            grid.addWidget(b, k // 7, k % 7)
        other = btn("+", self.pick, "", "Outra cor")
        other.setFixedSize(40, 34)
        grid.addWidget(other, len(READY) // 7, len(READY) % 7)
        grid.setColumnStretch(7, 1)
        side.addLayout(grid)
        self.light = QSlider(Qt.Orientation.Horizontal)
        self.light.setRange(-35, 35)
        self.light.valueChanged.connect(self.shade)
        side.addLayout(line(text("Mais escuro", "muted"), self.light, text("Mais claro", "muted")))
        self.only = QCheckBox("Mudar só o tom em que eu clicar")
        self.only.setToolTip("Para um detalhe, como a cor dos olhos")
        side.addWidget(self.only)
        self.undo = btn("Desfazer", self.back)
        self.same = btn("Esta parte como era", self.restore)
        self.save = btn("Criar arte nova" if single else "Criar versão", self.accept, "primary")
        side.addWidget(text(
            f"Cria uma ficha nova, {single}. A original não muda." if single
            else f"Cria {len(docs)} arte(s) nova(s), já aprovada(s). As originais não mudam.", "muted", True,
        ))
        side.addLayout(line(self.undo, self.same, None, btn("Cancelar", self.reject), self.save))
        lay.addLayout(side, 5)
        if self.dye.named:
            self.list.setCurrentRow(0)
        self.refresh()

    def click(self, x, y):
        part = int(self.places[y, x])
        if part >= 0:
            self.tone = int(self.tones[y, x])
            if part in self.shown:
                self.list.blockSignals(True)
                self.list.setCurrentRow(self.shown.index(part))
                self.list.blockSignals(False)
            self.choose(part)

    def choose(self, part):
        if part != self.part:
            self.part = part
        if self.tone not in self.dye.parts[part]["tones"]:
            self.tone = None
        self.light.blockSignals(True)
        self.light.setValue(self.dye.picked.get(part, (None, 0))[1])
        self.light.blockSignals(False)
        # Acende a parte por um instante, para confirmar o que foi escolhido.
        self.view.show_image(self.mini.lit(part, None, self.places))
        QTimer.singleShot(450, self, self.refresh)

    def remember(self):
        self.past.append((dict(self.dye.new), dict(self.dye.picked)))

    def use(self, color):
        q = QColor(color)
        self.remember()
        if self.only.isChecked():
            if self.tone is None:
                self.past.pop()
                return warn(self, "Clique primeiro no tom, em cima do desenho.")
            self.dye.paint(self.part, (q.red(), q.green(), q.blue()), 0, self.tone)
        else:
            self.dye.paint(self.part, (q.red(), q.green(), q.blue()), self.light.value())
        self.refresh()

    def pick(self):
        color = QColorDialog.getColor(QColor(*self.dye.shown(self.part)), self, "Cor nova")
        if color.isValid():
            self.use(color.name())

    def shade(self, value):
        """O claro e o escuro valem também para a cor original da parte."""
        color = self.dye.picked.get(self.part, (None, 0))[0]
        if color is None:
            tones = self.dye.parts[self.part]["tones"]
            color = tuple(int(v) for v in self.dye.colors[max(tones, key=lambda i: self.dye.count[i])])
        if not self.light.isSliderDown() or not self.past or self.past[-1][1].get(self.part) == self.dye.picked.get(self.part):
            self.remember()
        self.dye.paint(self.part, color, value)
        self.refresh()

    def back(self):
        if self.past:
            self.dye.new, self.dye.picked = self.past.pop()
            self.light.blockSignals(True)
            self.light.setValue(self.dye.picked.get(self.part, (None, 0))[1])
            self.light.blockSignals(False)
            self.refresh()

    def restore(self):
        self.remember()
        self.dye.reset(self.part)
        self.light.blockSignals(True)
        self.light.setValue(0)
        self.light.blockSignals(False)
        self.refresh()

    def refresh(self):
        self.mini.new = self.dye.new
        made = self.mini.apply()
        self.view.show_image(made)
        self.view.setToolTip("Clique na parte que vai mudar")
        for row, n in enumerate(self.shown):
            chip = QPixmap(26, 26)
            chip.fill(QColor(*self.dye.shown(n)))
            self.list.item(row).setIcon(QIcon(chip))
        if not self.dye.named:
            self.zoomed.setPixmap(QPixmap.fromImage(fit(qimage(self.mini.lit(self.part, made, self.places)), 380, 230)))
        self.undo.setEnabled(bool(self.past))
        self.same.setEnabled(any((self.part, i) in self.dye.new for i in self.dye.parts[self.part]["tones"]))
        self.save.setEnabled(bool(self.dye.new))


def recolor_card(window, item):
    """Troca as cores de qualquer arte: ícone, item, objeto ou peça de interface. Cria outra ficha."""
    lib = window.lib
    names = lib.parts(item["id"])
    ready = item["state"] == "Aprovado"
    d = DyeDialog(window, [lib.piece(item["id"])], item["title"][:60], [names], "já aprovada" if ready else "em revisão")
    if not d.exec():
        return None
    after = d.dye.names_after(0, [names]) if d.dye.named else None
    doc = run_job(window, "Pintando a arte…", d.dye.result)[0]
    key = lib.save_piece(
        item["scope"],
        dict(
            title=item["title"][:140] + " • outra cor", category=item["category"], state="Aprovado" if ready else "Em revisão",
            notes=f"Cores trocadas a partir da ficha {item['id']}.",
        ),
        doc,
    )
    if after:
        lib.save_parts(key, after)
    window.load(window.scope, key)
    return key


def recipe_of(change):
    """Lê a troca de cores guardada na versão: de qual versão saiu e que parte mudou para qual cor."""
    if not change.startswith("{"):
        return None
    try:
        data = json.loads(change)
        cores = data["cores"]
        hexed = lambda rows: all(re.fullmatch("[0-9A-F]{6}", v) for v in rows)
        if type(data["base"]) is str and "nomes" in cores:
            fine = all(k and hexed(k) and hexed(k.values()) for k in cores["nomes"].values())
            return data if cores["nomes"] and fine else None
        if type(data["base"]) is not str or not cores["tons"] or not hexed(cores["tons"]) or not 0 < cores["alto"] < 1e5:
            return None
        for q in cores["partes"]:
            if not hexed(q["n"]) or len(q["n"]) != len(q["t"]) or not all(type(i) is int and 0 <= i < len(cores["tons"]) for i in q["t"]):
                return None
            float(q["a"]), float(q["b"])
        return data
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


class NewLook(QDialog):
    """Nome da versão e o que muda nela."""

    def __init__(self, parent, name, taken):
        super().__init__(parent)
        self.taken = {t.casefold() for t in taken}
        self.setWindowTitle("Nova versão de " + name)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setPlaceholderText("Nome da versão. Ex. Inverno")
        self.kinds = QListWidget()
        self.kinds.setFixedHeight(218)
        for k in CHANGES:
            it = QListWidgetItem(k)
            it.setCheckState(Qt.CheckState.Unchecked)
            self.kinds.addItem(it)
        self.tip = text("", "muted", True)
        self.how = QPlainTextEdit()
        self.how.setMaximumHeight(90)
        self.how.setPlaceholderText("Como fica? Descreva só o que muda.")
        for w in (text("Nome", "section"), self.name, text("O que muda", "section"), self.kinds, self.tip, self.how):
            lay.addWidget(w)
        lay.addLayout(line(None, btn("Cancelar", self.reject), btn("Continuar", self.finish, "primary")))
        self.kinds.itemChanged.connect(self.explain)
        self.explain()

    def chosen(self):
        return [
            self.kinds.item(i).text() for i in range(self.kinds.count())
            if self.kinds.item(i).checkState() == Qt.CheckState.Checked
        ]

    def only_colors(self):
        return self.chosen() == ["Cores"]

    def explain(self, *_):
        on = self.chosen()
        self.tip.setText(
            CHANGES["Cores"] if on == ["Cores"] else CHANGES[next(k for k in on if k != "Cores")] if on else "Marque uma ou mais."
        )
        self.how.setVisible(not self.only_colors())

    def finish(self):
        name = self.name.text().strip()
        if not name:
            return warn(self, "Dê um nome para a versão.")
        if name.casefold() in self.taken or name.casefold() == "normal":
            return warn(self, "Já existe uma versão com esse nome.")
        if not self.chosen():
            return warn(self, "Marque o que muda nesta versão.")
        if not self.only_colors() and not self.how.toPlainText().strip():
            return warn(self, "Descreva como fica.")
        self.accept()

    def change(self):
        """Texto que vai no pedido: só o que o artista escreveu."""
        if self.only_colors():
            return ""
        return (", ".join(k.lower() for k in self.chosen()) + ": " + self.how.toPlainText().strip())[:600]


class Hits(QDialog):
    """O artista marca em quais quadros o golpe acerta. Nenhum também é resposta."""

    def __init__(self, parent, doc, marked, title):
        super().__init__(parent)
        self.setWindowTitle("Momento do golpe")
        self.resize(640, 330)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.addWidget(text(title, "section"))
        lay.addWidget(text("Marque o quadro em que o golpe acerta. Pode ser mais de um, ou nenhum se a ação não acerta ninguém.", "muted", True))
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.ViewMode.IconMode)
        self.list.setIconSize(QSize(104, 104))
        self.list.setMovement(QListWidget.Movement.Static)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        for i in range(len(doc.frames)):
            it = QListWidgetItem(QPixmap.fromImage(fit(qimage(doc.render(i)), 104, 104)), f"Quadro {i + 1}")
            it.setCheckState(Qt.CheckState.Checked if i in marked else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        lay.addWidget(self.list, 1)
        lay.addLayout(line(None, btn("Cancelar", self.reject), btn("Salvar", self.accept, "primary")))

    def marked(self):
        return [i for i in range(self.list.count()) if self.list.item(i).checkState() == Qt.CheckState.Checked]

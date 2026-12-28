"""Grades de desenho. As coordenadas usam pixels da arte, nunca da janela."""

import math
from dataclasses import dataclass, asdict
import json
from PySide6.QtCore import Qt, QLineF, QPointF
from PySide6.QtGui import QPen, QColor, QPainter
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget, QColorDialog, QCheckBox, QFormLayout
from savepoint.widgets import spin, btn, line, text, combo

TYPES = [
    "Retangular • tiles",
    "Pixel • adaptativa",
    "Isométrica • 2:1",
    "Isométrica • 30°",
    "Regra dos terços",
]
MARK = ["Pontos", "Linhas", "Tracejado", "Cruzes"]


@dataclass
class Grid:
    kind: int = 0
    mark: int = 0
    x: int = 16
    y: int = 16
    ox: int = 0
    oy: int = 0
    group: int = 4
    color: str = "#f2b84b"
    strength: int = 68

    @classmethod
    def read(cls, settings):
        try:
            raw = json.loads(settings.value("grade4", "{}"))
            g = cls(**raw)
            if (
                not all(type(n) == int for n in [g.kind, g.mark, g.x, g.y, g.ox, g.oy, g.group, g.strength])
                or not 0 <= g.kind < len(TYPES)
                or not 0 <= g.mark < len(MARK)
                or not 1 <= min(g.x, g.y) <= max(g.x, g.y) <= 2048
                or not 1 <= g.group <= 32
                or not 1 <= g.strength <= 100
                or max(abs(g.ox), abs(g.oy)) > 8192
                or not QColor(g.color).isValid()
            ):
                raise ValueError
            return g
        except (TypeError, ValueError, AttributeError):
            return cls()

    def pitch(self):
        if self.kind == 1:
            return 1, 1
        if self.kind in (2, 3):
            return self.x, self.x * (0.5 if self.kind == 2 else 1 / math.sqrt(3))
        return self.x, self.y

    def spacing(self, z):
        x, y = self.pitch()
        every = 1
        while min(x, y) * z * every < (10 if self.mark in (0, 3) else 5):
            every *= 2
        return x * every, y * every, every

    def snap(self, x, y, size):
        if self.kind == 4:
            result = [round(3 * v / s) * s / 3 for v, s in zip((x, y), size)]
        else:
            dx, dy = self.pitch()
            x -= self.ox
            y -= self.oy

            def candidate(offset):
                return (dx * (round(x / dx - offset) + offset), dy * (round(y / dy - offset) + offset))

            options = [candidate(0)]
            if self.kind in (2, 3):
                options.append(candidate(0.5))
            a, b = min(options, key=lambda t: (t[0] - x) ** 2 + (t[1] - y) ** 2)
            result = a + self.ox, b + self.oy
        return tuple(min(s - 1, max(0, round(v))) for v, s in zip(result, size))

    def draw(self, p, bounds, z, size):
        p.save()
        l, r, t, b = bounds.left(), bounds.right() + 1, bounds.top(), bounds.bottom() + 1
        p.setClipRect(bounds)
        iso = self.kind in (2, 3)
        marks = self.mark in (0, 3)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, iso or marks)
        dx, dy, every = self.spacing(z)
        dx *= z
        dy *= z
        ox, oy = self.ox * z, self.oy * z

        def pen(main=False):
            c = QColor(self.color)
            c.setAlphaF(self.strength / 100 * (1 if main or self.group == 1 or self.kind == 4 else 0.59))
            result = QPen(c, (3 if main else 2) if self.mark == 0 else (1.25 if main else 1))
            if self.mark == 0:
                result.setCapStyle(Qt.PenCapStyle.RoundCap)
            if self.mark == 2:
                result.setStyle(Qt.PenStyle.DashLine)
            return result

        def draw_marks(points, main):
            if not points:
                return
            p.setPen(pen(main))
            if self.mark == 0:
                p.drawPoints(points)
            else:
                segs = []
                for a in points:
                    x, y = a.x(), a.y()
                    segs.extend([QLineF(x - 2, y, x + 2, y), QLineF(x, y - 2, x, y + 2)])
                p.drawLines(segs)

        if self.kind == 4:
            xs = [size[0] * z * i / 3 for i in (1, 2)]
            ys = [size[1] * z * i / 3 for i in (1, 2)]
            if marks:
                draw_marks([QPointF(x, y) for x in xs for y in ys], True)
            else:
                p.setPen(pen())
                for x in xs:
                    p.drawLine(QLineF(x, t, x, b))
                for y in ys:
                    p.drawLine(QLineF(l, y, r, y))
        elif marks:
            points = [[], []]
            for off in [0, 0.5] if iso else [0]:
                for i in range(math.floor((l - ox) / dx) - 1, math.ceil((r - ox) / dx) + 1):
                    for j in range(math.floor((t - oy) / dy) - 1, math.ceil((b - oy) / dy) + 1):
                        big = not off and i * every % self.group == 0 and j * every % self.group == 0
                        points[int(big)].append(QPointF(ox + (i + off) * dx, oy + (j + off) * dy))
            for i, pts in enumerate(points):
                draw_marks(pts, i)
        elif iso:
            for slope in [dy / dx, -dy / dx]:
                lo = (t - oy - max((l - ox) * slope, (r - ox) * slope)) / dy
                hi = (b - oy - min((l - ox) * slope, (r - ox) * slope)) / dy
                for n in range(math.floor(lo), math.ceil(hi) + 1):
                    c = oy + n * dy
                    p.setPen(pen(n * every % self.group == 0))
                    p.drawLine(QLineF(l, c + slope * (l - ox), r, c + slope * (r - ox)))
        else:
            for vert, lo, hi, start, delta in [(True, l, r, ox, dx), (False, t, b, oy, dy)]:
                for n in range(math.floor((lo - start) / delta), math.ceil((hi - start) / delta) + 1):
                    v = round(start + delta * n)
                    p.setPen(pen(n * every % self.group == 0))
                    p.drawLine(QLineF(v, t, v, b) if vert else QLineF(l, v, r, v))
        p.restore()


class Sample(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(100)
        self.grid = Grid()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1d1d20"))
        g = self.grid
        g.draw(
            p,
            self.rect(),
            1 if g.kind == 4 else 9 if g.kind == 1 else 24 / g.x,
            (self.width(), self.height()),
        )
        p.end()


def configure(e):
    original = e.pattern
    old = e.grid.isChecked()
    old_snap = e.snap.isChecked()
    d = QDialog(e)
    d.setWindowTitle("Grade e encaixe")
    d.setMinimumWidth(406)
    lay = QVBoxLayout(d)
    sample = Sample()
    lay.addWidget(sample)
    f = QFormLayout()
    lay.addLayout(f)
    kind, mark = combo(TYPES), combo(MARK)
    kind.setCurrentIndex(original.kind)
    mark.setCurrentIndex(original.mark)
    x = spin(original.x, 1, 2048)
    y = spin(original.y, 1, 2048)
    ox = spin(original.ox, -8192, 8192)
    oy = spin(original.oy, -8192, 8192)
    group = spin(original.group, 1, 32)
    strength = spin(original.strength, 1, 100)
    strength.setSuffix(" %")
    snap = QCheckBox("Encaixar formas, seleção, régua e movimento")
    snap.setChecked(old_snap)
    color = [original.color]

    def choose_color():
        c = QColorDialog.getColor(QColor(color[0]), d, "Cor da grade")
        if c.isValid():
            color[0] = c.name()
            refresh()

    pick = btn("", choose_color)
    f.addRow("Tipo", kind)
    f.addRow("Traço", mark)
    f.addRow("Célula em px", line(text("L"), x, text("A"), y))
    f.addRow("Origem em px", line(text("X"), ox, text("Y"), oy))
    f.addRow("Destacar a cada", group)
    f.addRow("Cor e opacidade", line(pick, strength))
    lay.addWidget(snap)
    note = text("", "muted", True)
    note.setFixedWidth(386)
    lay.addWidget(note)

    def refresh(*_):
        k = kind.currentIndex()
        x.setEnabled(k in (0, 2, 3))
        y.setEnabled(k == 0)
        if k in (2, 3):
            y.setValue(round(x.value() * (0.5 if k == 2 else 1 / math.sqrt(3))))
        if k == 1:
            x.setValue(1)
            y.setValue(1)
        for control in (ox, oy, group):
            control.setEnabled(k != 4)
        pick.setText(color[0].upper())
        pick.setStyleSheet(
            "background:"
            + color[0]
            + ";color:"
            + ("#18181b" if QColor(color[0]).lightness() > 135 else "white")
        )
        g = Grid(
            k,
            mark.currentIndex(),
            x.value(),
            y.value(),
            ox.value(),
            oy.value(),
            group.value(),
            color[0],
            strength.value(),
        )
        e.pattern = sample.grid = g
        sample.update()
        e.snap.setChecked(snap.isChecked())
        e.grid.setChecked(True)
        e.grid_label()
        note.setText(
            [
                "Use larguras e alturas diferentes para tiles e folhas de sprites.",
                "As linhas se agrupam ao afastar. Aproxime para editar pixel a pixel.",
                "Losangos com largura igual ao dobro da altura, úteis para jogos.",
                "A altura é calculada a partir do ângulo de 30 graus.",
                "Distribua os pontos de interesse nas quatro interseções.",
            ][k]
        )

    def preset(k):
        mark.setCurrentIndex([0, 1, 1, 1, 2][k])
        strength.setValue([68, 34, 55, 55, 72][k])
        if k in (2, 3):
            x.setValue(64)
        if k == 0:
            x.setValue(16)
            y.setValue(16)
        refresh()

    kind.currentIndexChanged.connect(preset)
    mark.currentIndexChanged.connect(refresh)
    snap.toggled.connect(refresh)
    for w in (x, y, ox, oy, group, strength):
        w.valueChanged.connect(refresh)
    lay.addLayout(line(None, btn("Cancelar", d.reject), btn("Aplicar grade", d.accept, "primary")))
    refresh()
    if d.exec():
        e.config.setValue("grade4", json.dumps(asdict(e.pattern)))
    else:
        e.pattern = original
        e.grid.setChecked(old)
        e.snap.setChecked(old_snap)
        e.grid_label()
    d.deleteLater()

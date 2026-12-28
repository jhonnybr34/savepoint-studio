"""Revisar movimento: vizinhos por baixo, folhear, caminho de uma parte e regiões ampliadas ao lado da arte aprovada.

Só mostra. Nada aqui altera a animação.
"""

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import QPointF, QTimer, Signal
from PySide6.QtGui import QPixmap, QShortcut
from PySide6.QtWidgets import QCheckBox, QDialog, QTabWidget, QVBoxLayout, QWidget

from savepoint.animacao import limpo
from savepoint.atelie.arte import blank, decode
from savepoint.atelie.conferencia import REGIONS, regions
from savepoint.previa import Canvas
from savepoint.widgets import btn, combo, line, qimage, text

BEFORE, AFTER = (70, 150, 255), (255, 150, 50)


def ghost(im, color, strength=0.5):
    """Silhueta colorida e meio transparente de um quadro vizinho."""
    out = Image.new("RGBA", im.size, color)
    # Um pouco do desenho continua visível, para reconhecer mão, pé e rosto.
    out = Image.blend(out, im, 0.35)
    out.putalpha(im.getchannel("A").point(lambda v: round(v * strength)))
    return out


def onion(images, index, loop=True):
    """Quadro atual por cima, anterior em azul e próximo em laranja."""
    n, page = len(images), blank(images[0].size)
    for k, color in ((index - 1, BEFORE), (index + 1, AFTER)):
        if loop or 0 <= k < n:
            page.alpha_composite(ghost(images[k % n], color))
    page.alpha_composite(images[index])
    return page


def stray(points, tall, loop=True):
    """Quadro em que o ponto sai da curva feita pelos vizinhos, ou None. points é {quadro: (x, y)}."""
    n = len(points)
    if n < 5 or sorted(points) != list(range(n)):
        return None
    p = np.array([points[i] for i in range(n)], float)
    inner = range(n) if loop else range(1, n - 1)
    off = {i: float(np.linalg.norm(p[i] - (p[i - 1] + p[(i + 1) % n]) / 2)) for i in inner}
    worst = max(off, key=off.get)
    usual = float(np.median(list(off.values())))
    return worst if off[worst] > max(2.2 * usual, 0.04 * tall) else None


def draw_path(im, points, index, loop=True):
    """Liga os pontos marcados na ordem dos quadros. O do quadro atual fica maior."""
    out = im.copy()
    d = ImageDraw.Draw(out)
    w = max(1, round(max(im.size) / 260))
    keys = sorted(points)
    route = [points[k] for k in keys]
    if len(route) > 1:
        d.line(route + (route[:1] if loop and len(route) > 2 else []), fill="#FFE14A", width=w)
    for k in keys:
        x, y = points[k]
        r = w * (4 if k == index else 2.2)
        d.ellipse((x - r, y - r, x + r, y + r), fill="#FF4D6D" if k == index else "#FFE14A", outline="#201820", width=max(1, w // 2))
    return out


class Sheet(Canvas):
    """Tela com zoom que também avisa onde o artista clicou, em pixels da imagem."""

    picked = Signal(float, float)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self.start = event.position()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if (event.position() - self.start).manhattanLength() < 4 and not self.image.isNull():
            k = self.zoom
            corner = QPointF(
                (self.width() - self.image.width() * k) / 2 + self.shift.x(),
                (self.height() - self.image.height() * k) / 2 + self.shift.y(),
            )
            at = (event.position() - corner) / k
            if 0 <= at.x() < self.image.width() and 0 <= at.y() < self.image.height():
                self.picked.emit(at.x(), at.y())

    def mouseDoubleClickEvent(self, event):
        # Dois cliques seguidos marcam dois quadros. O zoom fica nos botões.
        self.mousePressEvent(event)


class ReviewDialog(QDialog):
    def __init__(self, window, item):
        super().__init__(window)
        lib = window.lib
        doc = lib.piece(item["id"])
        self.images = [doc.render(i) for i in range(len(doc.frames))]
        self.loop = limpo.action_of(lib, item) in limpo.STEADY
        self.index, self.points, self.other = 0, {}, False
        self.setWindowTitle("Revisar movimento   /   " + item["title"])
        room = self.screen().availableGeometry()
        self.resize(min(1180, room.width() - 40), min(800, room.height() - 60))

        self.view = Sheet()
        self.view.picked.connect(self.mark)
        self.position = text("")
        self.near = QCheckBox("Ver vizinhos")
        self.near.setChecked(True)
        self.near.setToolTip("Azul é o quadro anterior e laranja é o próximo")
        self.near.toggled.connect(self.refresh)
        self.flip = btn("Folhear", self.toggle, "primary", "Troca rápido entre este quadro e o próximo. Salto e tranco aparecem na hora.")
        self.tracing = QCheckBox("Marcar caminho")
        self.tracing.setToolTip("Clique na mesma parte em cada quadro: mão, pé, nariz ou ponta da arma")
        self.tracing.toggled.connect(self.refresh)
        self.note = text("", "muted", True)
        moving = QWidget()
        lay = QVBoxLayout(moving)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.note)
        lay.addLayout(
            line(
                btn("Anterior", lambda: self.step(-1), tip="Seta para a esquerda"),
                btn("Próximo", lambda: self.step(1), tip="Seta para a direita"),
                self.position, self.flip, self.near, self.tracing, btn("Limpar caminho", self.clear), None, *self.view.controls(),
            )
        )

        self.options = limpo.heroes(lib, window.scope, item) if window.scope > 0 else []
        self.lib = lib
        self.region = combo(REGIONS)
        self.region.currentIndexChanged.connect(self.compare)
        self.hero = combo([c["title"][:60] for c in self.options] or ["Nenhuma arte aprovada"])
        self.hero.currentIndexChanged.connect(self.compare)
        self.parts = Canvas()
        close = QWidget()
        lay = QVBoxLayout(close)
        lay.addWidget(self.parts, 1)
        lay.addWidget(
            text("A mesma região em todos os quadros. A última, com moldura, é a arte aprovada. Procure enfeite que some, "
                 "rosto que muda e bota diferente.", "muted", True)
        )
        lay.addLayout(line(self.region, text("Comparar com"), self.hero, None, *self.parts.controls()))

        self.tabs = QTabWidget()
        self.tabs.addTab(moving, "Movimento")
        self.tabs.addTab(close, "De perto")
        if window.scope > 0:
            self.tabs.setCornerWidget(btn("Marcar erros", lambda: self.errors(window, item), "primary", "Circule o defeito e mande corrigir só ele"))
        self.tabs.currentChanged.connect(lambda n: self.compare() if n else self.refresh())
        lay = QVBoxLayout(self)
        lay.addWidget(self.tabs)
        for key, delta in (("Left", -1), ("Right", 1)):
            QShortcut(key, self, lambda d=delta: self.step(d))
        self.timer = QTimer(self)
        self.timer.setInterval(260)
        self.timer.timeout.connect(self.swap)
        self.finished.connect(self.timer.stop)
        self.refresh()

    def errors(self, window, item):
        from savepoint.atelie.painel_erros import open_errors

        self.accept()
        open_errors(window, item, self.index)

    def step(self, delta):
        self.stop()
        self.index = (self.index + delta) % len(self.images)
        self.refresh()

    def toggle(self):
        if self.timer.isActive():
            self.stop()
            return self.refresh()
        self.flip.setText("Parar")
        self.timer.start()
        self.swap()

    def stop(self):
        self.timer.stop()
        self.other = False
        self.flip.setText("Folhear")

    def swap(self):
        self.other = not self.other
        self.refresh()

    def clear(self):
        self.points = {}
        self.refresh()

    def mark(self, x, y):
        if self.tracing.isChecked() and not self.timer.isActive():
            self.points[self.index] = (x, y)
            self.index = (self.index + 1) % len(self.images)
            self.refresh()

    def refresh(self, *_):
        n = len(self.images)
        index = (self.index + self.other) % n
        im = onion(self.images, index, self.loop) if self.near.isChecked() and not self.timer.isActive() else self.images[index]
        if self.points:
            im = draw_path(im, self.points, index, self.loop)
        self.view.set_image(QPixmap.fromImage(qimage(im)))
        self.position.setText(f"  Quadro {index + 1} de {n}  ")
        tall = max((b[3] - b[1] for b in map(limpo.box, self.images) if b), default=1)
        odd = stray(self.points, tall, self.loop)
        if odd is not None:
            say = f"O quadro {odd + 1} sai da curva dos outros. Veja se é de propósito, como num golpe."
        elif self.tracing.isChecked() and len(self.points) < n:
            say = f"Clique na mesma parte do corpo. Marcados: {len(self.points)} de {n}. O programa passa para o próximo sozinho."
        elif self.points:
            say = "Caminho pronto. O bom é uma curva suave, sem bico. Pontos afastados são rápidos e pontos juntos são lentos."
        elif self.near.isChecked():
            say = "Azul é o quadro anterior e laranja é o próximo. Se o pé de apoio ou a cabeça pula de lugar, aparece aqui."
        else:
            say = "Use Folhear para ver o salto entre dois quadros."
        self.note.setText(say)

    def compare(self, *_):
        self.stop()
        card = self.options[self.hero.currentIndex()] if self.options else None
        hero = decode(self.lib.original(card["id"])) if card else None
        self.parts.set_image(QPixmap.fromImage(qimage(regions(self.images, hero, self.region.currentText()))))


def open_review(window, item):
    ReviewDialog(window, item).exec()

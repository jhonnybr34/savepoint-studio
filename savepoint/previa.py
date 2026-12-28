"""Reprodução das animações nas prévias da biblioteca, sem abrir o ateliê."""

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget
from savepoint.widgets import btn, line, qimage, text


def load(lib, key, limit=None):
    """Retorna pares de imagem e tempo. Uma arte parada retorna lista vazia."""
    doc = lib.piece(key)
    if len(doc.frames) < 2:
        return []
    frames = []
    for n, frame in enumerate(doc.frames):
        im = doc.render(n)
        if limit:
            im.thumbnail((limit, limit))
        frames.append((QPixmap.fromImage(qimage(im)), frame.ms))
    return frames


class Player(QTimer):
    """Troca os quadros respeitando o tempo de cada um."""

    def __init__(self, parent, frames, show):
        super().__init__(parent)
        self.frames, self.show = frames, show
        self.index = 0
        self.setSingleShot(True)
        self.setTimerType(Qt.TimerType.PreciseTimer)
        self.timeout.connect(self.advance)

    def play(self):
        self.goto(self.index)
        self.start(self.frames[self.index][1])

    def advance(self):
        self.goto(self.index + 1)
        self.start(self.frames[self.index][1])

    def goto(self, index):
        self.index = index % len(self.frames)
        self.show(self.frames[self.index][0])


class Canvas(QWidget):
    """Imagem com zoom pela roda e movimento ao arrastar. Ampliada, nunca borra."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.image = QPixmap()
        self.scale = None  # Vazio acompanha o tamanho da janela.
        self.shift = QPointF()
        self.last = None
        self.caption = None
        self.setMinimumSize(200, 160)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set_image(self, image):
        self.image = image
        self.refresh()

    def fitted(self):
        if self.image.isNull():
            return 1
        s = min(self.width() / self.image.width(), self.height() / self.image.height())
        return min(32, int(s)) if s >= 1 else s

    @property
    def zoom(self):
        return self.scale or self.fitted()

    def refresh(self):
        if self.caption:
            size = f"{self.image.width()} × {self.image.height()}"
            self.caption.setText(f"  {size}  •  {round(self.zoom * 100)}%")
        self.update()

    def fit(self):
        self.scale, self.shift = None, QPointF()
        self.refresh()

    def actual(self):
        self.scale, self.shift = 1, QPointF()
        self.refresh()

    def step(self, direction, at=None):
        """Acima de 100% usa só números inteiros, para todo pixel ter o mesmo tamanho."""
        old = self.zoom
        if direction > 0:
            new = old * 1.25 if old < 0.8 else max(1, int(max(old + 1, old * 1.25)) if old >= 1 else 1)
        else:
            new = old / 1.25 if old <= 1 else max(1, int(min(old - 1, old / 1.25)))
        new = max(0.05, min(64, new))
        if at is not None:
            center = QPointF(self.width() / 2, self.height() / 2)
            self.shift = at - center - (at - center - self.shift) * (new / old)
        self.scale = new
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()

    def wheelEvent(self, event):
        if event.angleDelta().y():
            self.step(event.angleDelta().y(), event.position())

    def mousePressEvent(self, event):
        self.last = event.position()

    def mouseMoveEvent(self, event):
        if self.last is not None:
            self.shift += event.position() - self.last
            self.last = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        self.last = None

    def mouseDoubleClickEvent(self, event):
        self.fit() if self.scale else self.actual()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#161619"))
        k = self.zoom
        w, h = self.image.width() * k, self.image.height() * k
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, k < 1)
        x = round((self.width() - w) / 2 + self.shift.x())
        y = round((self.height() - h) / 2 + self.shift.y())
        p.drawPixmap(QRectF(x, y, w, h), self.image, QRectF(self.image.rect()))
        p.end()

    def controls(self):
        """Botões de zoom prontos para colocar embaixo da imagem."""
        self.caption = text("")
        return [
            btn("−", lambda: self.step(-1), tip="Afastar"),
            btn("+", lambda: self.step(1), tip="Aproximar"),
            btn("Ajustar", self.fit, tip="Caber na janela"),
            btn("100%", self.actual, tip="Tamanho real"),
            self.caption,
        ]


class ImageView(QDialog):
    """Imagem parada, aberta grande e com zoom."""

    def __init__(self, parent, title, image):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(min(parent.width(), 1100), min(parent.height(), 740))
        self.canvas = Canvas()
        lay = QVBoxLayout(self)
        lay.addWidget(self.canvas, 1)
        lay.addLayout(line(None, *self.canvas.controls(), None))
        self.canvas.set_image(image)


class MotionView(QDialog):
    """Animação ampliada, com pausa e passagem de um quadro por vez."""

    def __init__(self, parent, title, frames):
        super().__init__(parent)
        self.setWindowTitle(title + "  •  animação")
        self.resize(min(parent.width(), 1100), min(parent.height(), 740))
        self.canvas = Canvas()
        self.toggle = btn("Pausar", self.switch, "primary", "Espaço")
        self.position = text("")
        lay = QVBoxLayout(self)
        lay.addWidget(self.canvas, 1)
        lay.addLayout(
            line(
                None,
                btn("Anterior", lambda: self.step(-1), tip="Seta para a esquerda"),
                self.toggle,
                btn("Próximo", lambda: self.step(1), tip="Seta para a direita"),
                self.position,
                None,
                *self.canvas.controls(),
            )
        )
        for key, fn in (("Space", self.switch), ("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1))):
            QShortcut(key, self, fn)
        self.player = Player(self, frames, self.display)
        self.finished.connect(self.player.stop)
        self.player.play()

    def display(self, image):
        self.canvas.set_image(image)
        self.position.setText(f"  Quadro {self.player.index + 1} de {len(self.player.frames)}")

    def switch(self):
        if self.player.isActive():
            self.player.stop()
        else:
            self.player.play()
        self.toggle.setText("Pausar" if self.player.isActive() else "Tocar")

    def step(self, delta):
        self.player.stop()
        self.toggle.setText("Tocar")
        self.player.goto(self.player.index + delta)

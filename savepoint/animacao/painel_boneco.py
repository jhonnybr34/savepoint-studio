"""Tela do boneco 3D: escolher ação, girar, ajustar as poses e entregar as guias."""

from dataclasses import replace
from pathlib import Path
import tempfile

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from savepoint.animacao import boneco
from savepoint.animacao.poses import gallery
from savepoint.atelie.arte import Frame, Piece
from savepoint.ia.direcao import GUIDE as CATEGORY, guide_sheet, sheet_order
from savepoint.widgets import btn, line, qimage, spin, text, warn

VIEWS = {"Frente": 0, "3/4": 45, "Lado": 90, "3/4 costas": 135, "Costas": 180}
GUIDE = 640


class Stage(QWidget):
    """Arrastar o fundo gira. Arrastar um ponto move a parte do corpo."""

    started = Signal()
    changed = Signal()
    turned = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.pose = None
        self.camera = boneco.Camera()
        self.chibi = 0.0
        self.sides = True
        self.controls = True
        self.active = self.hover = None
        self.last = None
        self.cache = None
        self.drawn = {}
        self.setMinimumSize(420, 420)
        self.setMouseTracking(True)

    def lens(self):
        return replace(self.camera, size=max(64, min(self.width(), self.height())))

    def origin(self):
        size = self.lens().size
        return QPointF((self.width() - size) / 2, (self.height() - size) / 2)

    def refresh(self):
        self.cache = None
        self.update()

    def resizeEvent(self, event):
        # Os pontos seguem o tamanho novo, então o desenho guardado também precisa ser refeito.
        self.cache = None
        super().resizeEvent(event)

    def points(self):
        spots = boneco.handles(self.pose, self.chibi)
        flat, _ = self.lens().project(list(spots.values()))
        base = self.origin()
        return {k: base + QPointF(*p) for k, p in zip(spots, flat)}

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor("#18181b"))
            if self.pose is None:
                return
            if self.cache is None:
                quality = 1 if self.last is not None else 2
                look = self.lens(), self.chibi, self.sides
                # Tocando em repetição, cada quadro é desenhado só na primeira volta.
                key = self.pose.r.tobytes(), self.pose.t.tobytes(), look, quality
                self.cache = self.drawn.get(key)
                if self.cache is None:
                    im = boneco.draw(self.pose, *look, quality=quality, outline=True)
                    self.cache = QPixmap.fromImage(qimage(im))
                    if len(self.drawn) >= 40:
                        self.drawn.clear()
                    self.drawn[key] = self.cache
            p.drawPixmap(self.origin(), self.cache)
            if self.controls:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                for name, at in self.points().items():
                    on = name in (self.hover, self.active)
                    p.setPen(QPen(QColor("#f2b84b" if on else "#f2f6fb"), 2))
                    p.setBrush(QColor(20, 32, 48, 190))
                    p.drawEllipse(at, 8 if on else 5.5, 8 if on else 5.5)
        finally:
            p.end()

    def hit(self, at):
        if not self.controls or self.pose is None:
            return None
        gaps = {k: (v - at).manhattanLength() for k, v in self.points().items()}
        name = min(gaps, key=gaps.get)
        return name if gaps[name] < 18 else None

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.pose is None:
            return
        self.active = self.hit(e.position())
        self.last = e.position()
        if self.active:
            self.started.emit()

    def mouseMoveEvent(self, e):
        at = e.position()
        if self.last is None:
            name = self.hit(at)
            if name != self.hover:
                self.hover = name
                self.setToolTip(name or "Arraste para girar")
                self.update()
            return
        step = at - self.last
        self.last = at
        if self.active:
            spot = boneco.handles(self.pose, self.chibi)[self.active]
            flat, _ = self.lens().project(spot)
            aim = at - self.origin()
            target = spot + self.lens().move(aim.x() - flat[0], aim.y() - flat[1])
            self.pose = boneco.drag(self.pose, self.active, target, self.chibi)
        else:
            yaw = (self.camera.yaw + step.x() * 0.6 + 180) % 360 - 180
            pitch = max(-30, min(80, self.camera.pitch + step.y() * 0.4))
            self.camera = replace(self.camera, yaw=yaw, pitch=pitch)
        self.refresh()

    def mouseReleaseEvent(self, e):
        if self.last is None:
            return
        moved, self.active, self.last = self.active, None, None
        self.refresh()
        (self.changed if moved else self.turned).emit()

    def wheelEvent(self, e):
        zoom = self.camera.zoom * (1.1 if e.angleDelta().y() > 0 else 1 / 1.1)
        self.camera = replace(self.camera, zoom=max(0.4, min(2.0, zoom)))
        self.refresh()
        self.turned.emit()


class PuppetDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.setWindowTitle("Save Point Studio   /   Boneco 3D")
        self.resize(1180, min(860, self.screen().availableGeometry().height() - 50))
        self.action = "Walk_Loop"
        self.poses, self.ms, self.undo = [], 100, []
        self.saved = None
        self.asked = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.stage = Stage(self)
        self.stage.started.connect(self.remember)
        self.stage.changed.connect(self.edited)
        self.stage.turned.connect(self.thumbs)

        self.actions = QListWidget()
        self.actions.setFixedWidth(215)
        for key, name in boneco.NAMES.items():
            it = QListWidgetItem(name)
            it.setData(Qt.ItemDataRole.UserRole, key)
            self.actions.addItem(it)
        self.actions.currentItemChanged.connect(
            lambda it, _: self.load(it.data(Qt.ItemDataRole.UserRole)) if it else None
        )
        self.count = spin(8, 1, 16)
        self.count.setToolTip("Quantos desenhos a ação vai ter")
        self.count.valueChanged.connect(lambda _: self.load(self.action))
        self.delay = spin(100, 20, 2000)
        self.delay.setSuffix(" ms")
        self.delay.valueChanged.connect(self.retime)
        self.shape = QSlider(Qt.Orientation.Horizontal)
        self.shape.setRange(0, 100)
        self.shape.setFixedWidth(150)
        self.shape.setToolTip("Tamanho da cabeça e do corpo: de adulto realista até cabeçudo")
        self.shape.valueChanged.connect(self.reshape)
        self.sides = QCheckBox("Cores por lado")
        self.sides.setChecked(True)
        self.sides.setToolTip("Azul é o lado esquerdo do boneco e laranja é o direito")
        self.sides.toggled.connect(self.recolor)
        self.dots = QCheckBox("Pontos")
        self.dots.setChecked(True)
        self.dots.setToolTip("Mostra os pontos que você arrasta para mudar a pose")
        self.dots.toggled.connect(self.toggle_dots)
        self.play = btn("▶ Tocar", self.toggle)

        left = QVBoxLayout()
        left.addWidget(text("Ações", "headline"))
        left.addWidget(self.actions, 1)
        left.addLayout(line(text("Desenhos"), self.count))
        right = QVBoxLayout()
        right.addLayout(
            line(
                text("Ver de", "muted"), *(btn(n, lambda y=y: self.look(y)) for n, y in VIEWS.items()),
                None, text("Realista", "muted"), self.shape, text("Cabeçudo", "muted"), self.sides, self.dots,
            )
        )
        right.addWidget(self.stage, 1)
        right.addLayout(
            line(
                text("Arraste o fundo para girar e os pontos para mudar a pose.", "muted"), None,
                btn("Desfazer", self.back), btn("Restaurar ação", lambda: self.load(self.action)),
                self.delay, self.play,
            )
        )
        top = line()
        top.addLayout(left)
        top.addLayout(right, 1)
        self.strip = gallery(84, True)
        self.strip.setFixedHeight(142)
        self.strip.currentRowChanged.connect(self.show_pose)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addLayout(top, 1)
        lay.addWidget(self.strip)
        lay.addLayout(
            line(
                btn("Exportar PNGs…", self.export), None,
                btn("Fechar", self.reject),
                btn("Só guardar a guia", self.save),
                btn("Pedir a animação", self.ask, "primary"),
            )
        )
        QShortcut(QKeySequence.StandardKey.Undo, self, activated=self.back)
        self.actions.setCurrentRow(0)

    @property
    def row(self):
        return max(0, self.strip.currentRow())

    def load(self, action):
        self.stop()
        self.action = action
        self.poses, self.ms = boneco.sample(action, self.count.value())
        self.undo.clear()
        self.delay.blockSignals(True)
        self.delay.setValue(self.ms)
        self.delay.blockSignals(False)
        self.fill()

    def picture(self, pose, size, ground=False, outline=False):
        lens = replace(self.stage.camera, size=size)
        return boneco.draw(pose, lens, self.stage.chibi, self.stage.sides, ground, outline=outline)

    def fill(self, row=0):
        self.strip.blockSignals(True)
        self.strip.clear()
        for n in range(len(self.poses)):
            self.strip.addItem(QListWidgetItem(f"{n + 1}"))
        self.strip.setCurrentRow(min(row, len(self.poses) - 1))
        self.strip.blockSignals(False)
        self.thumbs()
        self.show_pose(self.row)

    def thumbs(self):
        for n, pose in enumerate(self.poses):
            self.strip.item(n).setIcon(QIcon(QPixmap.fromImage(qimage(self.picture(pose, 168)))))

    def show_pose(self, n):
        if 0 <= n < len(self.poses):
            self.stage.pose = self.poses[n]
            self.stage.refresh()

    def remember(self):
        self.stop()
        self.undo.append((self.row, self.poses[self.row]))
        del self.undo[:-60]

    def edited(self):
        self.poses[self.row] = self.stage.pose
        self.thumbs()

    def back(self):
        if self.undo:
            self.stop()
            row, pose = self.undo.pop()
            self.poses[row] = pose
            self.strip.setCurrentRow(row)
            self.show_pose(row)
            self.thumbs()

    def look(self, yaw):
        self.stage.camera = replace(self.stage.camera, yaw=yaw, pitch=6)
        self.stage.refresh()
        self.thumbs()

    def reshape(self, value):
        self.stage.chibi = value / 100
        self.stage.refresh()
        self.thumbs()

    def recolor(self, on):
        self.stage.sides = on
        self.stage.refresh()
        self.thumbs()

    def toggle_dots(self, on):
        self.stage.controls = on
        self.stage.update()

    def retime(self, value):
        self.ms = value
        self.timer.setInterval(value)

    def toggle(self):
        if self.timer.isActive():
            return self.stop()
        self.timer.start(self.ms)
        self.play.setText("■ Parar")

    def stop(self):
        self.timer.stop()
        self.play.setText("▶ Tocar")

    def advance(self):
        self.strip.setCurrentRow((self.row + 1) % len(self.poses))

    def reject(self):
        self.stop()
        super().reject()

    def document(self):
        images = [self.picture(p, GUIDE, outline=True) for p in self.poses]
        doc = Piece(images[0])
        doc.frames = [Frame([im], self.ms) for im in images]
        return doc

    def notes(self):
        name = boneco.NAMES[self.action]
        return (
            f"Guia de pose do boneco 3D • {name} • {len(self.poses)} desenhos de {self.ms} ms.\n"
            "Use só a pose, a posição dos pés e as proporções gerais. O personagem, a roupa e o "
            "estilo vêm da arte aprovada. Azul é o lado esquerdo do corpo e laranja é o direito. "
            "Faça um desenho por guia, na mesma ordem, com o mesmo tamanho e o mesmo chão.\n\n"
            + "\n".join(self.steps())
        )

    def save(self):
        self.stop()
        scope = self.window_.scope
        if scope < 0:
            return warn(self, "Abra um projeto ou a sua biblioteca antes de guardar a guia.")
        self.saved = self.window_.lib.save_piece(
            scope,
            dict(
                title="Guia • " + boneco.NAMES[self.action],
                category=CATEGORY,
                state="Referência",
                notes=self.notes(),
            ),
            self.document(),
        )
        self.accept()

    def ask(self):
        if self.window_.scope <= 0:
            return warn(self, "Abra o projeto do personagem antes de pedir.")
        self.asked = True
        self.save()

    def export(self):
        self.stop()
        base = QFileDialog.getExistingDirectory(self, "Destino das guias")
        if not base:
            return
        try:
            folder = Path(tempfile.mkdtemp(prefix="Guia-", dir=base))
            self.write(folder)
        except OSError as e:
            return warn(self, e)
        QMessageBox.information(self, "Guias guardadas", str(folder))

    def order(self):
        doc = self.document()
        name = boneco.NAMES[self.action]
        return sheet_order(len(self.poses), name, guide_sheet(doc)[1], self.steps())

    def steps(self):
        return boneco.describe(self.poses, self.stage.camera, self.stage.chibi, self.action)

    def write(self, folder):
        doc = self.document()
        for n in range(len(doc.frames)):
            doc.render(n).save(folder / f"guia-{n + 1:02}.png")
        guide_sheet(doc)[0].save(folder / "folha.png")
        (folder / "pedido.txt").write_text(self.order(), "utf8")


def open_puppet(window):
    d = PuppetDialog(window)
    focus = window.key
    if d.exec() and d.saved:
        window.load(window.scope, d.saved)
        if d.asked:
            window.create_art(guide=(d.saved, focus))

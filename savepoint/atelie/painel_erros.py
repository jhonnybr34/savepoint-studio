"""Marcar erros: o artista circula o defeito, escreve o que é e manda corrigir só aquele pedaço."""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from savepoint.atelie import remendo
from savepoint.ia import outra
from savepoint.previa import Canvas
from savepoint.voz import voice
from savepoint.widgets import btn, combo, confirm, line, qimage, text, warn


class MarkCanvas(Canvas):
    """Arrastar com o botão esquerdo circula. Botão direito ou do meio move a vista."""

    drawn = Signal(object)

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.marks, self.start, self.end = [], None, None

    def corner(self):
        k = self.zoom
        return QPointF(
            round((self.width() - self.image.width() * k) / 2 + self.shift.x()),
            round((self.height() - self.image.height() * k) / 2 + self.shift.y()),
        )

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.image.isNull():
            self.start = self.end = event.position()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.end = event.position()
            self.update()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return super().mouseReleaseEvent(event)
        a, b = ((p - self.corner()) / self.zoom for p in (self.start, event.position()))
        self.start = self.end = None
        area = [min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y())]
        least = 0.03 * max(self.image.width(), self.image.height())
        if area[2] - area[0] < least and area[3] - area[1] < least:
            # Um clique só também vale: vira um círculo pequeno em volta do ponto.
            x, y, r = a.x(), a.y(), least * 1.3
            area = [x - r, y - r, x + r, y + r]
        w, h = self.image.width(), self.image.height()
        area = [max(0, area[0]), max(0, area[1]), min(w, area[2]), min(h, area[3])]
        if area[2] - area[0] >= 2 and area[3] - area[1] >= 2:
            self.drawn.emit(area)
        self.update()

    def mouseDoubleClickEvent(self, event):
        self.mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k, c = self.zoom, self.corner()
        ovals = [(QRectF(c.x() + x * k, c.y() + y * k, (r - x) * k, (b - y) * k), str(n)) for n, (x, y, r, b) in self.marks]
        if self.start is not None:
            ovals.append((QRectF(self.start, self.end).normalized(), ""))
        for oval, name in ovals:
            for color, width in (("#FFFFFF", 4), ("#FF3344", 2)):
                p.setPen(QPen(QColor(color), width))
                p.drawEllipse(oval)
            if name:
                tag = QRectF(oval.right() - 4, oval.top() - 16, 20, 20)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#FF3344"))
                p.drawEllipse(tag)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QColor("white"))
                p.drawText(tag, Qt.AlignmentFlag.AlignCenter, name)
        p.end()


class ErrorsDialog(QDialog):
    def __init__(self, window, item, frame=0):
        super().__init__(window)
        from savepoint.animacao import limpo

        self.window_, self.lib, self.scope, self.item = window, window.lib, window.scope, item
        self.doc = self.lib.piece(item["id"])
        self.images = [self.doc.render(i) for i in range(len(self.doc.frames))]
        self.index, self.marks, self.code = min(frame, len(self.images) - 1), [], None
        self.setWindowTitle("Marcar erros   /   " + item["title"])
        room = self.screen().availableGeometry()
        self.resize(min(1180, room.width() - 40), min(760, room.height() - 60))
        self.view = MarkCanvas()
        self.view.drawn.connect(self.add)
        self.position = text("")
        self.steps = [btn("Anterior", lambda: self.step(-1)), btn("Próximo", lambda: self.step(1))]
        left = QVBoxLayout()
        left.addWidget(text("Circule cada erro, ou o lugar exato onde falta um detalhe. A roda aproxima e o botão direito arrasta a vista.", "muted", True))
        left.addWidget(self.view, 1)
        left.addLayout(line(*self.steps, self.position, None, *self.view.controls()))
        for w in [*self.steps, self.position]:
            w.setVisible(len(self.images) > 1)

        side = QWidget()
        side.setObjectName("clear")
        side.setFixedWidth(330)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(8, 0, 0, 0)
        lay.addWidget(text("O que está errado", "section"))
        self.empty = text("Nada marcado ainda. Arraste o mouse em volta do primeiro erro.", "muted", True)
        lay.addWidget(self.empty)
        host = QWidget()
        host.setObjectName("clear")
        self.rows = QVBoxLayout(host)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(host)
        lay.addWidget(area, 1)
        self.heroes = limpo.heroes(self.lib, self.scope, item)
        self.heroes = [c for c in self.heroes if c["id"] != item["id"]]
        self.hero = combo([c["title"][:40] for c in self.heroes] + ["Nenhuma"])
        self.hero.setToolTip("A arte aprovada mostra à IA como o detalhe deve ser")
        lay.addWidget(text("Seguir a arte aprovada"))
        lay.addWidget(self.hero)
        self.who = combo([])
        for app, name in {
            "codex": "GPT • redesenha o pedaço", "claude": "Claude • conserta nos pixels",
            "outra": "Outra IA • automático, já ligada ao Studio", "chat": "Outra IA • manual, copiar e trazer",
        }.items():
            self.who.addItem(name, app)
        self.who.setCurrentIndex(max(0, self.who.findData(outra.choice(self.lib, "imagem"))))
        self.who.setToolTip("IA de imagem desenha o que falta. IA de código, como o Claude, copia, apaga e emenda detalhe pequeno.")
        lay.addWidget(text("Quem corrige"))
        lay.addWidget(self.who)
        lay.addWidget(text("Só o miolo dos círculos muda. A arte de agora continua guardada e a corrigida chega em Para revisar.", "muted", True))
        self.send = btn("Pedir correção", self.request, "primary")
        lay.addWidget(self.send)
        lay = QHBoxLayout(self)
        lay.addLayout(left, 1)
        lay.addWidget(side)
        for key, delta in (("PgUp", -1), ("PgDown", 1)):
            QShortcut(key, self, lambda d=delta: self.step(d))
        self.refresh()

    def step(self, delta):
        self.index = (self.index + delta) % len(self.images)
        self.refresh()

    def add(self, area):
        if len(self.marks) >= remendo.MOST:
            return warn(self, f"São até {remendo.MOST} erros por pedido. Mande estes e marque o resto depois.")
        field = voice(QLineEdit())
        field.setMaxLength(300)
        field.setPlaceholderText("Ex. falta o losango dourado aqui")
        row = QWidget()
        mark = dict(frame=self.index, box=area, field=field, row=row, name=text(""))
        lay = QVBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 6)
        lay.addLayout(
            line(mark["name"], None, btn("Ver", lambda: self.show_mark(mark)), btn("Tirar", lambda: self.drop(mark)))
        )
        lay.addWidget(field)
        self.marks.append(mark)
        self.rows.insertWidget(self.rows.count() - 1, row)
        self.refresh()
        field.setFocus()

    def show_mark(self, mark):
        self.index = mark["frame"]
        self.refresh()

    def drop(self, mark):
        self.marks.remove(mark)
        mark["row"].hide()
        mark["row"].deleteLater()
        self.refresh()

    def refresh(self):
        self.view.marks = [(n, m["box"]) for n, m in enumerate(self.marks, 1) if m["frame"] == self.index]
        self.view.set_image(QPixmap.fromImage(qimage(self.images[self.index])))
        self.position.setText(f"  Quadro {self.index + 1} de {len(self.images)}  ")
        for n, m in enumerate(self.marks, 1):
            m["name"].setText(f"{n} • quadro {m['frame'] + 1}" if len(self.images) > 1 else str(n))
        self.empty.setVisible(not self.marks)
        self.send.setEnabled(bool(self.marks))

    def request(self):
        from savepoint.ia.criacao import hand_over
        from savepoint.ia.direcao import grant, shared

        lost = next((m for m in self.marks if not m["field"].text().strip()), None)
        if lost:
            self.show_mark(lost)
            lost["field"].setFocus()
            return warn(self, "Escreva o que está errado em cada marca.")
        if not shared(self.lib, self.scope):
            if not confirm(self, "Liberar este projeto para a sua IA?", "As IAs conectadas poderão ler este projeto: direção, fichas aprovadas e pedidos."):
                return
            grant(self.lib, self.scope, True)
        n = self.hero.currentIndex()
        marks = [dict(frame=m["frame"], box=m["box"], note=m["field"].text()) for m in self.marks]
        self.code = remendo.ask(self.lib, self.scope, self.item, marks, self.heroes[n] if n < len(self.heroes) else None)
        hand_over(self, self.lib, [self.code], self.who.currentData())
        self.accept()

    def reject(self):
        if any(m["field"].text().strip() for m in self.marks) and not confirm(self, "Descartar marcas", "Fechar sem mandar corrigir?"):
            return
        super().reject()


def open_errors(window, item, frame=0):
    ErrorsDialog(window, item, frame).exec()
    window.reload()

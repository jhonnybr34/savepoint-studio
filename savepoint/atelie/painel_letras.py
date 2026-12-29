"""Tela da pixel art por letras: converter uma arte, colar a resposta da IA ou escrever à mão."""

from functools import partial

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QPlainTextEdit, QTabBar, QVBoxLayout, QWidget,
)

from savepoint.atelie import letras
from savepoint.icones import icon
from savepoint.previa import Canvas
from savepoint.widgets import btn, combo, confirm, line, qimage, run_job, spin, text, warn

# Exemplo próprio, para a tela nunca abrir vazia: uma poção de 12 por 14.
SAMPLE = {
    "paleta": {"A": "#2A1B2E", "B": "#8C5A3C", "C": "#C9DDE6", "D": "#7B2D5B", "E": "#C2477F", "F": "#F39BB5"},
    "ms": 200,
    "quadros": [[
        "....AAAA....", "....ABBA....", "...AAAAAA...", "....ACCA....", "....ACCA....", "...ACCCCA...",
        "..ACCCCCCA..", ".AFEEEEEEDA.", ".AFFEEEEEDA.", ".AFEEEEEEDA.", ".AEEEFEEDDA.", ".AEEEEEDDDA.",
        "..ADDDDDDA..", "...AAAAAA...",
    ]],
}


DETAIL = [
    ("Ícone simples", 32, 16),
    ("Jogo antigo", 64, 24),
    ("Personagem", 128, 32),
    ("Personagem detalhado", 160, 40),
    ("Máximo", 224, 48),
]


def choose_art(parent, lib, scope):
    """Lista de artes com miniatura. Devolve a ficha escolhida."""
    rows = [it for it in lib.items(scope) if it["thumb"]]
    if not rows:
        warn(parent, "Este lugar ainda não tem imagens. Adicione uma arte primeiro.")
        return None
    d = QDialog(parent)
    d.setWindowTitle("Qual arte vai virar letras?")
    d.resize(520, 480)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(18, 16, 18, 16)
    view = QListWidget()
    view.setIconSize(QSize(56, 56))
    for it in rows:
        item = QListWidgetItem(it["title"] + "   ·   " + it["state"])
        pic = QPixmap()
        pic.loadFromData(it["thumb"])
        item.setIcon(QIcon(pic))
        view.addItem(item)
    view.setCurrentRow(0)
    view.itemDoubleClicked.connect(lambda _: d.accept())
    lay.addWidget(view)
    lay.addLayout(line(None, btn("Cancelar", d.reject), btn("Usar esta", d.accept, "primary")))
    return rows[view.currentRow()] if d.exec() and view.currentRow() >= 0 else None


class LettersDialog(QDialog):
    def __init__(self, parent, lib, scope, item=None):
        super().__init__(parent)
        self.lib, self.scope = lib, scope
        self.key = None
        self.source = self.source_item = None
        self.index = 0
        self.touched = False
        self.data = {**SAMPLE, "paleta": dict(SAMPLE["paleta"]), "quadros": [list(SAMPLE["quadros"][0])]}
        self.doc = None
        self.setWindowTitle("Pixel art por letras")
        self.resize(1160, 780)
        self.setMinimumSize(900, 620)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        root.addWidget(
            text(
                "Cada letra é uma cor e ocupa um pixel. O ponto fica vazio. Mude uma letra e o pixel muda ao lado.",
                "muted", True,
            )
        )
        art = btn("Passar uma arte para letras…", self.pick, "primary")
        art.setIcon(icon("imagem", "#241a08"))
        ask = btn("Pedir para a IA escrever…", self.ask)
        ask.setIcon(icon("criar"))
        paste = btn("Colar resposta da IA", self.paste)
        paste.setIcon(icon("copiar"))
        root.addLayout(line(art, ask, paste, None, btn("Copiar letras", self.copy)))

        # Só aparece depois de escolher uma arte.
        self.options = QWidget()
        self.options.setObjectName("clear")
        row = QHBoxLayout(self.options)
        row.setContentsMargins(0, 0, 0, 0)
        self.detail = combo([name for name, _, _ in DETAIL])
        self.detail.setCurrentIndex(3)
        self.detail.setToolTip("Mais pixels guardam rosto, óculos e enfeites. Menos pixels deixam mais simples.")
        self.height_ = spin(DETAIL[3][1], 8, letras.SIDE)
        self.height_.setSuffix(" px")
        self.colors = spin(DETAIL[3][2], 2, letras.MAX_COLORS)
        self.detail.currentIndexChanged.connect(self.preset)
        self.border = QCheckBox("Contorno")
        self.border.setToolTip("Uma linha escura a mais por fora. Deixe desligado se a arte já tem contorno.")
        self.locked = QCheckBox("Travar o corpo")
        self.locked.setToolTip("Rosto, braços e roupa ficam iguais em todos os quadros. Só as pernas mudam.\nServe para roupa curta. Casaco e capa compridos ficam cortados na emenda.")
        self.body = spin(60, 10, 90)
        self.body.setSuffix(" %")
        self.body.setToolTip("Quanto da figura, de cima para baixo, fica igual em todos os quadros.\nSe sobrar uma mão ou um pedaço de roupa solto, aumente. Se a perna travar, diminua.")
        self.locked.toggled.connect(self.body.setEnabled)
        self.body.setEnabled(False)
        for w in (self.detail, text("Altura"), self.height_, text("Cores"), self.colors, self.border, self.locked, self.body):
            row.addWidget(w)
        row.addStretch()
        row.addWidget(btn("Converter de novo", self.convert))
        self.options.hide()
        root.addWidget(self.options)

        both = QHBoxLayout()
        both.setSpacing(18)
        root.addLayout(both, 1)
        left, right = QVBoxLayout(), QVBoxLayout()
        both.addLayout(left, 1)
        both.addLayout(right, 1)
        self.frames = QTabBar()
        self.frames.setExpanding(False)
        self.frames.setDrawBase(False)
        self.frames.currentChanged.connect(self.goto)
        self.drop = btn("Apagar", self.remove_frame, "quiet", "Apagar este quadro")
        tabs = line(self.frames, btn("Duplicar", self.add_frame, "quiet", "Copiar este quadro para mudar só o que se move"), self.drop)
        tabs.setStretch(0, 1)
        left.addLayout(tabs)
        self.rows = QPlainTextEdit()
        self.rows.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFont("Consolas")
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.rows.setFont(font)
        self.rows.setStyleSheet("font-family:Consolas,monospace;font-size:12px")
        self.rows.textChanged.connect(self.typed)
        left.addWidget(self.rows, 1)
        self.palette_box = QWidget()
        self.palette_box.setObjectName("clear")
        self.swatches = QGridLayout(self.palette_box)
        self.swatches.setContentsMargins(0, 0, 0, 0)
        self.swatches.setSpacing(4)
        left.addWidget(text("Cores • clique para trocar em todo o desenho", "sub"))
        left.addWidget(self.palette_box)
        self.canvas = Canvas()
        self.caption = self.canvas.caption = text("", "sub")
        right.addWidget(self.canvas, 1)
        self.play = btn("Parar", self.toggle)
        self.speed = spin(200, 10, 60000)
        self.speed.setSuffix(" ms")
        self.speed.setToolTip("Tempo de cada quadro. 200 ms dá 5 trocas por segundo, bom para andar.")
        self.speed.valueChanged.connect(self.set_speed)
        self.motion = QWidget()
        self.motion.setObjectName("clear")
        controls = QHBoxLayout(self.motion)
        controls.setContentsMargins(0, 0, 0, 0)
        for w in (self.play, text("Cada quadro"), self.speed):
            controls.addWidget(w)
        right.addLayout(line(self.caption, None, self.motion))
        self.note = text("", "muted", True)
        self.note.setMinimumHeight(38)
        right.addWidget(self.note)
        self.name = QLineEdit("Poção de exemplo")
        self.name.setMaxLength(150)
        self.keep = btn("Guardar em Para revisar" if scope > 0 else "Guardar na biblioteca", self.save, "primary")
        root.addLayout(line(text("Nome"), self.name, btn("Fechar", self.reject), self.keep))
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.finished.connect(self.timer.stop)
        self.show_data()
        self.note.setText("Este é um exemplo. Comece por uma arte pronta: é o que dá o melhor resultado em personagens.")
        if item:
            QTimer.singleShot(0, partial(self.start, item))

    # Estado

    def show_data(self, index=0):
        """Redesenha tudo a partir das letras guardadas."""
        self.index = min(index, len(self.data["quadros"]) - 1)
        self.frames.blockSignals(True)
        while self.frames.count():
            self.frames.removeTab(0)
        for n in range(len(self.data["quadros"])):
            self.frames.addTab(f" {n + 1} ")
        self.frames.setCurrentIndex(self.index)
        self.frames.blockSignals(False)
        self.speed.blockSignals(True)
        self.speed.setValue(self.data["ms"])
        self.speed.blockSignals(False)
        many = len(self.data["quadros"]) > 1
        self.motion.setVisible(many)
        self.drop.setEnabled(many)
        self.show_rows()
        self.show_palette()
        self.refresh()
        self.timer.stop()
        if many:
            self.timer.start(self.data["ms"])
        self.play.setText("Parar" if many else "Tocar")

    def show_rows(self):
        self.rows.blockSignals(True)
        self.rows.setPlainText("\n".join(self.data["quadros"][self.index]))
        self.rows.blockSignals(False)

    def show_palette(self):
        while self.swatches.count():
            w = self.swatches.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        for n, (key, color) in enumerate(self.data["paleta"].items()):
            c = QColor(color[:7])
            b = btn(key, partial(self.recolor, key), tip=f"{key} = {color[:7]}")
            b.setFixedSize(34, 28)
            ink = "#18181b" if c.lightness() > 130 else "#ffffff"
            b.setStyleSheet(f"background:{c.name()};color:{ink};padding:0;border:1px solid #50555e")
            self.swatches.addWidget(b, n // 13, n % 13)
        self.swatches.setColumnStretch(13, 1)

    def refresh(self):
        """Lê as letras e atualiza a imagem. O erro diz a linha, sem janela na frente."""
        try:
            self.doc, _ = letras.parse(self.data)
        except ValueError as e:
            self.doc = None
            self.note.setText(str(e))
            self.keep.setEnabled(False)
            return False
        self.keep.setEnabled(True)
        self.note.setText("")
        self.draw(self.index)
        return True

    def draw(self, index):
        if self.doc:
            self.canvas.set_image(QPixmap.fromImage(qimage(self.doc.render(index % len(self.doc.frames)))))

    def typed(self):
        self.touched = True
        self.data["quadros"][self.index] = [s.rstrip() for s in self.rows.toPlainText().strip("\n").split("\n")]
        self.refresh()

    # Quadros

    def goto(self, index):
        if index >= 0:
            self.index = index
            self.show_rows()
            self.draw(index)

    def add_frame(self):
        if len(self.data["quadros"]) >= 32:
            return warn(self, "O limite é de 32 quadros.")
        self.data["quadros"].insert(self.index + 1, list(self.data["quadros"][self.index]))
        self.touched = True
        self.show_data(self.index + 1)

    def remove_frame(self):
        if len(self.data["quadros"]) > 1:
            self.data["quadros"].pop(self.index)
            self.touched = True
            self.show_data(max(0, self.index - 1))

    def tick(self):
        self.beat = (getattr(self, "beat", 0) + 1) % len(self.data["quadros"])
        self.draw(self.beat)

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
            self.draw(self.index)
        else:
            self.timer.start(self.data["ms"])
        self.play.setText("Parar" if self.timer.isActive() else "Tocar")

    def set_speed(self, value):
        self.data["ms"] = value
        if self.timer.isActive():
            self.timer.start(value)

    def recolor(self, key):
        c = QColorDialog.getColor(QColor(self.data["paleta"][key][:7]), self, f"Nova cor para {key}")
        if c.isValid():
            self.data["paleta"][key] = c.name().upper()
            self.touched = True
            self.show_palette()
            self.refresh()

    # Entradas

    def replace(self):
        return not self.touched or confirm(self, "Trocar o desenho?", "As letras que você mudou aqui serão substituídas.")

    def preset(self, n):
        self.height_.setValue(DETAIL[n][1])
        self.colors.setValue(DETAIL[n][2])
        self.convert()

    def pick(self):
        item = choose_art(self, self.lib, self.scope)
        if item:
            self.start(item)

    def start(self, item):
        doc = self.lib.piece(item["id"])
        if len(doc.frames) > 32:
            return warn(self, "Use uma animação de até 32 quadros.")
        if not self.replace():
            return
        self.source, self.source_item = doc, item
        self.touched = False
        many = len(doc.frames) > 1
        for w in (self.locked, self.body):
            w.setVisible(many)
        self.locked.setChecked(False)
        self.options.show()
        self.name.setText(item["title"][:130] + " • letras")
        self.convert()

    def convert(self):
        if not self.source or not self.replace():
            return
        images = [self.source.render(i) for i in range(len(self.source.frames))]
        body = self.body.value() if self.locked.isChecked() and len(images) > 1 else 0
        job = partial(
            letras.convert, images, self.height_.value(), self.colors.value(), self.border.isChecked(), body,
            self.source.frames[0].ms,
        )
        try:
            self.data = run_job(self, "Passando a arte para letras…", job)
        except ValueError as e:
            return warn(self, e)
        self.touched = False
        self.show_data()
        if len(images) > 2:
            self.note.setText("Dica: jogos antigos usavam só dois quadros para andar. Apague os que não ajudam.")

    def paste(self):
        said = QApplication.clipboard().text()
        if self.scope > 0 and '"' in said:
            from savepoint.ia import outra

            code = outra.match(self, self.lib, self.scope, True)
            if code is None:
                return
            if code:
                try:
                    self.key = outra.bring(self.lib, code, letters=said)
                except ValueError as e:
                    return warn(self, e)
                return self.accept()
        self.load_text(said)

    def load_text(self, value):
        try:
            data = letras.clean(value)
            doc, palette = letras.parse(data)
        except ValueError as e:
            return warn(self, e)
        if self.replace():
            frames = data.get("quadros") or [data["linhas"]]
            self.data = dict(paleta=palette, ms=doc.frames[0].ms, quadros=[list(f) for f in frames])
            self.touched = False
            self.options.hide()
            self.source = self.source_item = None
            self.name.setText("Pixel art por letras")
            self.show_data()

    def ask(self):
        """Abre o pedido de arte já no modo de letras."""
        from savepoint.ia.criacao import Creation

        d = Creation(self, self.scope, self.source_item["id"] if self.source_item else None)
        d.way.setCurrentIndex(1)
        d.exec()
        d.deleteLater()

    def copy(self):
        if self.doc:
            QApplication.clipboard().setText(letras.dump(self.data))
            self.note.setText("Letras copiadas. Dá para colar em outro assistente ou no código do jogo.")

    def save(self):
        if not self.refresh():
            return
        w, h = self.doc.size
        origin = f"Origem {self.source_item['id']} • " if self.source_item else ""
        self.key = self.lib.save_piece(
            self.scope,
            dict(
                title=self.name.text().strip() or "Pixel art por letras",
                category="Animação" if len(self.doc.frames) > 1 else "Arte",
                state="Em revisão",
                notes=f"{origin}feita por letras • {w}×{h} • {len(self.data['paleta'])} cores",
            ),
            self.doc,
        )
        self.accept()


def open_letters(window, item=None):
    scope = max(window.scope, 0)
    d = LettersDialog(window, window.lib, scope, item)
    if d.exec() and d.key:
        window.load(scope, d.key)
    else:
        window.reload()
    d.deleteLater()

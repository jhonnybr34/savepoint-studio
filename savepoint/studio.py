import sys
import time
from savepoint.widgets import run_job, warn, confirm, fit, safe, thumb, Empty
from savepoint.ia import visao
from PySide6.QtWidgets import QProxyStyle, QTextBrowser, QMenu, QInputDialog, QTabBar, QCheckBox
from PySide6.QtGui import QDesktopServices, QShortcut
from PySide6.QtCore import QUrl
from shiboken6 import isValid
from pathlib import Path
from savepoint import resources, previa
from savepoint.icones import DARK, INK, icon, pixmap
from functools import partial

from PySide6.QtCore import Qt, QSize, QRectF, QPointF, Signal, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QPainter,
    QPixmap,
    QPolygonF,
    QFontMetrics,
)
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QLineEdit,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QScrollArea,
    QDialog,
    QComboBox,
    QFileDialog,
    QMessageBox,
    QSizePolicy,
    QPlainTextEdit,
)
from savepoint.versao import VERSION
from savepoint.biblioteca.memoria import Library, ESTUDOS, PESSOAL, ESTADOS, search_key, MAX_IMAGE

C = Qt.AlignmentFlag.AlignCenter
MINT = "#f2b84b"
PALETTES = [
    "#B8ECDC #54A28A #2A5F61",
    "#C5BAFF #8F7CDF #5D52A1",
    "#FFDC99 #CA8554 #854B4F",
]


def label(text="", role="", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(role)
    w.setWordWrap(wrap)
    return w


def button(text, fn, role="", image=""):
    w = QPushButton(text)
    if image:
        w.setIcon(icon(image, DARK if role == "primary" else INK))
        w.setIconSize(QSize(18, 18))
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    w.setObjectName(role)
    w.clicked.connect(lambda checked=False: fn())
    return w


def box(parent=None, horizontal=False, margins=(0, 0, 0, 0), space=10):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(*margins)
    layout.setSpacing(space)
    return layout


def pix(raw):
    p = QPixmap()
    if raw:
        p.loadFromData(raw)
    return p


def drawmark(size=48):
    p = QPixmap(size, size)
    p.fill(Qt.GlobalColor.transparent)
    a = QPainter(p)
    a.setRenderHint(QPainter.RenderHint.Antialiasing)
    a.scale(size / 48, size / 48)
    a.setPen(Qt.PenStyle.NoPen)
    a.setBrush(QColor(MINT))
    a.drawRoundedRect(QRectF(1, 1, 46, 46), 12, 12)
    a.setBrush(QColor("#1c1c1f"))
    a.drawPolygon(
        QPolygonF(
            [
                QPointF(x, y)
                for x, y in [(14, 10), (34, 10), (34, 36), (24, 29), (14, 36)]
            ]
        )
    )
    a.setBrush(QColor(MINT))
    a.drawEllipse(QPointF(24, 19), 4, 4)
    a.end()
    return p


class Art(QWidget):
    """Amostra da imagem ou dos tons da ficha."""

    def __init__(self, item, large=False):
        super().__init__()
        self.item = item
        self.large = large
        study = item["scope"] == ESTUDOS
        self.image = (
            QPixmap(str(resources.ART / f"{item['art']:03d}.jpg"))
            if study
            else pix(item["thumb"])
        )
        self.setFixedHeight((150 if study else 210) if large else 142)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if item["thumb"]
            else Qt.CursorShape.ArrowCursor
        )
        self.player = None

    def animate(self, lib):
        """Toca a ficha quando ela tem mais de um quadro."""
        if self.player is None and self.item.get("layered"):
            try:
                frames = previa.load(lib, self.item["id"], 640)
            except Exception:
                return False  # A miniatura continua disponível.
            if frames:
                self.player = previa.Player(self, frames, self.display)
        if self.player:
            self.player.play()
        return bool(self.player)

    def rest(self):
        if self.player:
            self.player.stop()
            self.player.goto(0)

    def display(self, image):
        self.image = image
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if not self.image.isNull():
            p.fillRect(self.rect(), QColor("#141517"))
            im = fit(self.image, w, h)
            p.drawPixmap((w - im.width()) // 2, (h - im.height()) // 2, im)
        else:
            # Notas e pedidos: um símbolo e o começo do texto.
            waiting = self.item.get("purpose") == "Pedido"
            p.fillRect(self.rect(), QColor("#1b1d20"))
            p.drawPixmap(14, 14, pixmap("relogio" if waiting else "nota", MINT, 20))
            p.setPen(QColor("#c9cbd0"))
            p.setFont(QFont("Segoe UI", 9))
            snippet = "Esperando a IA entregar." if waiting else " ".join(self.item["notes"].split())[:150]
            p.drawText(
                self.rect().adjusted(14, 42, -12, -8),
                Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft,
                snippet,
            )
        p.end()


BADGES = {
    "Aprovado": ("Aprovada", "ok"),
    "Em revisão": ("Para revisar", "wait"),
    "Recusado": ("Recusada", "bad"),
    "Aguardando agente": ("Aguardando", "wait"),
}


def badge(state):
    name, role = BADGES.get(state, (state, "badge"))
    return label(name, role)


class Tile(QFrame):
    selected = Signal(int)

    def __init__(self, item, current, lib=None):
        super().__init__()
        self.key = item["id"]
        self.lib = lib
        self.setObjectName("active" if current else "card")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(214)
        lay = box(self, margins=(8, 8, 8, 8), space=5)
        art = self.art = Art(item)
        art.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        lay.addWidget(art)
        name = label("", "title")
        name.setMinimumWidth(0)
        name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        name.setText(item["title"])
        lay.addWidget(name)
        foot = box(horizontal=True, space=6)
        if item["state"] in BADGES:
            foot.addWidget(badge(item["state"]))
        count = len(item.get("topics") or ())
        self.caption = label(
            item["category"] + (f"  •  {count} tópico" + "s" * (count > 1) if count else ""), "sub"
        )
        self.caption.setMinimumWidth(0)
        self.caption.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        foot.addWidget(self.caption, 1)
        lay.addLayout(foot)
        self.setToolTip(safe(item["title"] + "\n" + item["category"]))

    def enterEvent(self, event):
        if self.lib:
            self.art.animate(self.lib)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.art.rest()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.key)


class Form(QDialog):
    def __init__(self, parent, title, data, project=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(500, 430)
        lay = box(self, margins=(24, 22, 24, 22), space=8)
        self.purpose = None
        if data.get("thumb"):
            preview = label()
            preview.setAlignment(C)
            preview.setPixmap(
                fit(pix(data["thumb"]), 210, 110)
            )
            lay.addWidget(preview)
            self.purpose = QComboBox()
            self.purpose.addItems(["Arte", "Referência"])
            self.purpose.setCurrentText(data.get("purpose", "Referência"))
            lay.addWidget(label("Para que serve", "section"))
            lay.addWidget(self.purpose)
            lay.addWidget(
                label(
                    "Arte vai para o jogo. Referência só serve de exemplo. A sua IA vê apenas as aprovadas.",
                    "muted",
                    True,
                )
            )
            self.resize(520, 595)
        self.title = QLineEdit(data.get("title", ""))
        self.title.setMaxLength(100 if project else 160)
        lay.addWidget(label("Nome do projeto" if project else "Título", "section"))
        lay.addWidget(self.title)
        if not project:
            self.cat = QLineEdit(data.get("category", "Geral"))
            self.cat.setMaxLength(90)
            self.state = QComboBox()
            self.state.addItems(ESTADOS)
            self.state.setCurrentText(data.get("state", ESTADOS[0]))
            if self.purpose:
                self.state.currentTextChanged.connect(
                    lambda v: (
                        self.purpose.setCurrentText("Referência")
                        if v == "Referência"
                        else None
                    )
                )
                self.purpose.currentTextChanged.connect(
                    lambda v: (
                        self.state.setCurrentText("Em revisão")
                        if v == "Arte" and self.state.currentText() == "Referência"
                        else None
                    )
                )
            lay.addWidget(label("Categoria e situação", "section"))
            line = box(horizontal=True)
            line.addWidget(self.cat, 1)
            line.addWidget(self.state)
            lay.addLayout(line)
        lay.addWidget(
            label("Estilo do jogo • pode deixar para depois" if project else "Notas", "section")
        )
        self.notes = QPlainTextEdit()
        self.notes.setPlainText(data.get("notes", ""))
        self.notes.setPlaceholderText(
            "Ex. pixel art, contorno escuro, cores quentes, clima de vila à noite. Vai junto em todos os pedidos."
            if project
            else "O que manter? O que corrigir?"
        )
        lay.addWidget(self.notes, 1)
        line = box(horizontal=True)
        line.addStretch()
        line.addWidget(button("Cancelar", self.reject))
        line.addWidget(button("Criar projeto" if title == "Novo projeto" else "Salvar", self.accept, "primary"))
        lay.addLayout(line)
        self.title.setFocus()
        self.title.selectAll()
        self.project = project

    def accept(self):
        if not self.title.text().strip() or (
            not self.project and not self.cat.text().strip()
        ):
            QMessageBox.warning(
                self, "Campo obrigatório", "Preencha os campos de identificação."
            )
            return
        if len(self.notes.toPlainText()) > (8000 if self.project else 16000):
            QMessageBox.warning(
                self, "Texto longo", "Encurte as notas ou divida o estudo."
            )
            return
        super().accept()

    def data(self):
        return dict(
            **({"purpose": self.purpose.currentText()} if self.purpose else {}),
            title=self.title.text(),
            category=self.cat.text(),
            notes=self.notes.toPlainText(),
            state=self.state.currentText(),
        )


class Studio(QMainWindow):
    def __init__(self, lib):
        super().__init__()
        self.lib = lib
        self.scope = ESTUDOS
        self.narrow = False
        self.key = self.similar = None
        self.scores = {}
        self.page_size = 24
        self.shown = self.page_size
        self.compact = False
        self.items = []
        self.folders = {}
        self.person = None
        self.cols = 0
        self.setWindowTitle("Save Point Studio   ·   Biblioteca de arte")
        self.resize(1350, 835)
        self.setMinimumSize(1010, 620)
        root = QWidget()
        self.setCentralWidget(root)
        main = box(root, True, space=0)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(221)
        rail.setStyleSheet(
            "QFrame#rail QPushButton {padding:7px 9px;}"
        )
        main.addWidget(rail)
        left = box(rail, margins=(14, 14, 14, 10), space=5)
        brand = box(horizontal=True)
        logo = label()
        logo.setPixmap(drawmark(30))
        brand.addWidget(logo)
        brand.addWidget(label("Save Point Studio", "brand"), 1)
        left.addLayout(brand)
        left.addSpacing(6)
        left.addWidget(button("Buscar em tudo…", self.search_all, "", "buscar"))
        left.addSpacing(10)
        left.addWidget(label("Projetos", "sub"))
        area = QScrollArea()
        area.setWidgetResizable(True)
        content = QWidget()
        self.projects_layout = box(content, space=5)
        area.setWidget(content)
        left.addWidget(area, 1)
        row = box(horizontal=True, space=4)
        row.addWidget(
            self.menu(
                "Novo", ("Projeto…", self.new_project, "projeto"), ("Kit de interface…", self.new_kit, "grade"),
                role="quiet", image="mais",
            ),
            1,
        )
        row.addWidget(button("Importar", self.import_project, "quiet", "importar"), 1)
        left.addLayout(row)
        left.addSpacing(10)
        left.addWidget(label("Bibliotecas", "sub"))
        self.nav = box(space=4)
        left.addLayout(self.nav)
        left.addSpacing(10)
        links = box(horizontal=True, space=4)
        links.addWidget(button("Conexões", self.settings, "quiet", "conexao"))
        links.addWidget(button("Ajuda", self.help, "quiet", "ajuda"))
        left.addLayout(links)
        self.fresh = button("", self.new_version, "quiet", "importar")
        self.fresh.hide()
        left.addWidget(self.fresh)
        left.addWidget(label("Versão " + VERSION, "sub"))
        center = QWidget()
        main.addWidget(center, 1)
        body = box(center, margins=(22, 18, 18, 10), space=9)
        self.heading = label("", "heading")
        self.heading.setMinimumWidth(0)
        self.heading.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        body.addWidget(self.heading)
        self.description = label("", "muted", True)
        self.description.setMaximumHeight(46)
        body.addWidget(self.description)
        self.tools = box(horizontal=True, space=6)
        body.addLayout(self.tools)
        self.sections = QTabBar()
        self.sections.setExpanding(False)
        self.sections.setUsesScrollButtons(True)
        self.sections.setElideMode(Qt.TextElideMode.ElideNone)
        self.sections.setDrawBase(False)
        self.sections.currentChanged.connect(self.switch_section)
        self.sections.tabBarClicked.connect(
            lambda n: self.open_person(None) if self.person and n == self.sections.currentIndex() else None
        )
        body.addWidget(self.sections)
        find = box(horizontal=True, space=7)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Buscar por título, categoria ou notas…")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self.filter)
        find.addWidget(self.query, 1)
        self.status = QComboBox()
        self.status.addItems(["Tudo", *ESTADOS])
        self.status.currentIndexChanged.connect(self.filter)
        find.addWidget(self.status)
        self.bycat = QComboBox()
        self.bycat.setMaximumWidth(132)
        self.bycat.currentIndexChanged.connect(self.filter)
        find.addWidget(self.bycat)
        self.counter = label("", "muted")
        find.addWidget(self.counter)
        body.addLayout(find)
        self.trail = QWidget()
        row = box(self.trail, True, space=8)
        row.addWidget(button("← Todos os personagens", lambda: self.open_person(None)))
        self.who = label("", "section")
        row.addWidget(self.who, 1)
        poses = button("Poses e direções", lambda: self.cast(self.person), "", "pessoa")
        poses.setToolTip("O que já está pronto neste personagem e o que falta")
        row.addWidget(poses)
        self.trail.hide()
        body.addWidget(self.trail)
        self.scroller = QScrollArea()
        self.scroller.setWidgetResizable(True)
        self.scroller.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroller.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        grid_host = QWidget()
        self.grid = QGridLayout(grid_host)
        self.grid.setSpacing(12)
        self.grid.setContentsMargins(0, 0, 5, 0)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroller.setWidget(grid_host)
        body.addWidget(self.scroller, 1)
        self.hint = label("", "sub")
        bottom = box(horizontal=True, space=4)
        self.hint.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        bottom.addWidget(self.hint, 1)
        self.progress = label("", "sub")
        bottom.addWidget(self.progress)
        self.scroller.verticalScrollBar().valueChanged.connect(self.near_end)
        body.addLayout(bottom)
        right = QFrame()
        right.setObjectName("rail")
        right.setFixedWidth(305)
        main.addWidget(right)
        self.side = box(right, margins=(18, 22, 18, 14), space=10)
        self.resizeTimer = QTimer(self, singleShot=True, interval=70)
        self.resizeTimer.timeout.connect(self.reflow)
        self.load(ESTUDOS)
        self.scroller.setFocus()
        self.setAcceptDrops(True)
        self.shortcut = QShortcut("Ctrl+N", self, activated=self.start_editor)
        self.shortcut2 = QShortcut("F5", self, activated=self.reload)
        self.pasteShortcut = QShortcut("Ctrl+V", self, activated=self.paste_art)
        self.poll = QTimer(self, interval=3500)
        self.poll.timeout.connect(self.other_updates)
        self.poll.start()

    @staticmethod
    def menu(text, *entries, role="", image=""):
        """Botão com lista. None desenha uma divisão e uma lista no lugar da ação abre outro menu."""
        b = button(text, lambda: None, role, image)
        options = QMenu(b)
        from savepoint.dicas import Card

        def fill(menu, rows):
            for entry in rows:
                if entry is None:
                    menu.addSeparator()
                    continue
                name, fn, *extra = entry
                if isinstance(fn, list):
                    fill(menu.addMenu(name), fn)
                    continue
                action = menu.addAction(name, lambda fn=fn: fn())
                if extra:
                    action.setIcon(icon(extra[0]))
            Card(menu)

        fill(options, entries)
        b.setMenu(options)
        return b

    def toolbar(self):
        """Ações na ordem do trabalho: criar, animar, trazer e exportar."""
        from savepoint.animacao.animacao import show_motion
        from savepoint.animacao.montagem import open_video
        from savepoint.animacao.poses import PoseDialog, prepare_images

        self.clear(self.tools)
        add = self.tools.addWidget
        kit = self.scope > 0 and self.lib.kit(self.scope)
        ask = button("Pedir arte", self.create_art, "primary", "criar")
        ask.setToolTip("Descreva, e a IA que você escolher desenha")
        add(ask)
        if self.scope == ESTUDOS:
            self.tools.addStretch()
            return
        # Em janela estreita, o kit usa o lugar de Animar.
        if not (kit and self.narrow):
            add(
                self.menu(
                    "Animar",
                    *([("Personagens…", self.cast, "pessoa")] if self.scope > 0 and (self.narrow or kit) else []),
                    ("Boneco 3D de poses…", self.puppet, "andar"),
                    ("Abrir quadros, GIF ou Aseprite…", self.new_animation, "quadros"),
                    ("Dividir folha de sprites…", lambda: self.new_animation(True), "grade"),
                    ("Montar a partir de vídeo…", lambda: open_video(self), "video"),
                    None,
                    ("Outros jeitos", [
                        ("Planejar por texto…", lambda: show_motion(self), "nota"),
                        ("Preparar imagens aprovadas…", lambda: prepare_images(self), "imagem"),
                        ("Guias 2D antigas…", lambda: PoseDialog(self).exec(), "relogio"),
                    ]),
                    image="andar",
                )
            )
        if kit:
            b = button("Kit" if self.narrow else "Kit de interface", self.kit, "", "grade")
            b.setToolTip("Peças do kit, o que falta e a exportação para o jogo")
            add(b)
        elif self.scope > 0 and not self.narrow:
            cast = button("Personagens", self.cast, "", "pessoa")
            cast.setToolTip("Poses e direções de cada personagem, o que falta e a exportação para o jogo")
            add(cast)
        bring = [
            ("Imagens…", self.images, "imagem"),
            ("Nota…", self.note, "nota"),
        ]
        more = [("Buscar imagem por descrição…", self.semantic, "buscar")]
        if self.scope == PESSOAL:
            bring.append(("Estudos em texto…", self.markdown, "livro"))
            more.append(("Tutoriais pessoais…", self.catalog, "video"))
        else:
            more += [
                ("Estilo do projeto…", partial(self.new_project, self.scope), "lapis"),
                ("Agentes e pedidos…", self.agents, "conexao"),
                ("Ficha do jogo…", self.game, "tocar"),
                ("Folha de ícones para o jogo…", self.icons, "grade"),
                ("Exportar projeto…", self.export, "enviar"),
                None,
                ("Excluir projeto…", self.delete_project, "lixo"),
            ]
        add(self.menu("Adicionar", *bring, image="mais"))
        add(
            self.menu(
                "Desenhar",
                ("Tela em branco…", self.start_editor, "lapis"),
                ("Pixel art por letras…", self.letters, "letras"),
                image="lapis",
            )
        )
        self.tools.addStretch()
        rest = self.menu("" if self.narrow else "Mais opções", *more, role="quiet", image="opcoes")
        rest.setToolTip("Mais opções")
        rest.setAccessibleName("Mais opções")
        if self.narrow:
            # Sem espaço para tudo, o texto vale mais que o desenho.
            for n in range(self.tools.count()):
                if b := self.tools.itemAt(n).widget():
                    b.setIcon(QIcon())
        add(rest)

    def letters(self, item=None):
        from savepoint.atelie.painel_letras import open_letters

        open_letters(self, item)

    def cast(self, name=None):
        from savepoint.animacao.elenco import open_cast

        open_cast(self, name)

    def kit(self):
        from savepoint.atelie.kit import open_kit

        open_kit(self)

    def new_kit(self):
        from savepoint.atelie.kit import new_kit

        new_kit(self)

    def recolor(self, item):
        from savepoint.animacao.versoes import recolor_card

        recolor_card(self, item)

    def game(self):
        from savepoint.animacao.jogo import edit_game

        edit_game(self, self.lib, self.scope)

    def icons(self):
        from savepoint.animacao.elenco import open_icons

        open_icons(self)

    def assign(self, item):
        from savepoint.animacao.elenco import assign

        name = assign(self, item)
        if name:
            self.cast(name)

    def puppet(self):
        from savepoint.animacao.painel_boneco import open_puppet

        open_puppet(self)

    def mark_errors(self, item):
        from savepoint.atelie.painel_erros import open_errors

        open_errors(self, item)

    def review_motion(self, item):
        from savepoint.animacao.revisar import open_review

        open_review(self, item)

    def clean(self, item):
        from savepoint.animacao.painel_limpo import open_clean

        open_clean(self, item)

    def paste_art(self):
        from savepoint.widgets import clipboard_image
        from savepoint.atelie.arte import encode

        if self.query.hasFocus() and not QApplication.clipboard().mimeData().hasImage():
            self.query.paste()
            return
        im = clipboard_image()
        if im is not None:
            self.review_images([("Imagem colada", encode(im))])

    def new_animation(self, sheet=False):
        from savepoint.atelie.arte import read_sequence, from_aseprite
        import re

        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Escolha um documento ou quadros em ordem numérica",
            "",
            "Quadros (*.ase *.aseprite *.png *.jpg *.jpeg *.gif *.webp *.apng)",
        )
        if not files:
            return
        files.sort(
            key=lambda v: [
                int(n) if n.isdigit() else n.casefold() for n in re.split(r"(\d+)", v)
            ]
        )
        if any(Path(p).suffix.lower() in (".ase", ".aseprite") for p in files):
            if len(files) > 1:
                return warn(self, "Selecione um documento Aseprite por vez.")
            doc = run_job(
                self,
                "Lendo as camadas visíveis no Aseprite…",
                lambda: from_aseprite(files[0]),
            )
            if doc.names == ["Composição"]:
                QMessageBox.information(
                    self,
                    "Aseprite",
                    "O desenho usa composição especial. A aparência foi preservada em uma camada por quadro.",
                )
        else:
            doc = read_sequence(files)
        self.animate_doc(doc, Path(files[0]).stem, sheet)

    def animate_doc(self, doc, title, sheet=False):
        from savepoint.atelie.editor import Editor

        scope = max(self.scope, 0)
        d = Editor(self, scope, doc, title)
        d.show_time(True)
        if sheet:
            QTimer.singleShot(0, d.split_sheet)
        elif len(doc.frames) > 1:
            QTimer.singleShot(0, d.toggle)
        d.setWindowState(d.windowState() | Qt.WindowState.WindowMaximized)
        d.exec()
        if d.key:
            self.load(scope, d.key)
        else:
            self.reload()
        d.deleteLater()

    def catalog(self):
        from savepoint.biblioteca import catalogo

        catalogo.show(self)

    def start_editor(self, it=None, timeline=False):
        from savepoint.atelie.editor import Editor, new_piece

        scope = max(0, self.scope)
        if it:
            piece, title = self.lib.piece(it["id"]), it["title"]
        else:
            new = new_piece(self)
            if not new:
                return
            piece, title = new
        d = Editor(self, scope, piece, title, it)
        if timeline:
            d.show_time(True)
        d.setWindowState(d.windowState() | Qt.WindowState.WindowMaximized)
        d.exec()
        if d.key:
            self.load(scope, d.key)
        d.deleteLater()

    def create_art(self, study=None, guide=None):
        from savepoint.ia.criacao import Creation

        scope = max(self.scope, 0)
        if self.scope == ESTUDOS and self.lib.projects():
            projects = [(0, "Minha biblioteca")] + [
                (p["id"], p["name"] + "  ·  " + str(p["id"]))
                for p in self.lib.projects()
            ]
            target, ok = QInputDialog.getItem(
                self,
                "Criar com IA",
                "Destino da arte",
                [r[1] for r in projects],
                0,
                False,
            )
            if not ok:
                return
            scope = next(i for i, n in projects if n == target)
        # Nada vem marcado: só vale como referência o que o artista marcar.
        d = Creation(self, scope)
        if study:
            d.explicit = [study]
            d.pick.setText("1 estudo")
        if guide:
            d.animate(*guide)
        before = {it["code"] for it in self.pending}
        d.exec()
        if d.key:
            self.load(scope, d.key)
        elif scope > 0 and any(
            r[0] not in before
            for r in self.lib.db.execute(
                "SELECT id FROM requests WHERE project=?", (scope,)
            )
        ):
            self.load(scope)
            self.go("Em criação")
        else:
            self.reload()
        d.deleteLater()

    def links(self, it):
        import re

        urls = {name: url for name, url in it.get("sources") or []}
        urls.update((u, u) for u in re.findall(r"https://[^\s\)\]>]+", it["notes"]))
        result, ok = QInputDialog.getItem(
            self, "Fontes", "Escolha o tutorial para abrir no navegador", list(urls), 0, False
        )
        if ok and QUrl(urls[result]).scheme() == "https":
            QDesktopServices.openUrl(QUrl(urls[result]))

    def agents(self):
        from savepoint.ia.criacao import access_dialog

        access_dialog(self)
        self.reload()

    def delete_project(self):
        name = self.lib.project(self.scope)["name"]
        if confirm(
            self,
            "Excluir projeto?",
            f"{name} some deste computador, com todas as artes e pedidos dele. Não tem volta. Se quiser guardar, exporte antes. Excluir agora?",
        ):
            self.lib.delete_project(self.scope)
            self.load(ESTUDOS)

    def reload(self):
        scope = self.scope
        if scope > 0 and not any(p["id"] == scope for p in self.lib.projects()):
            scope = ESTUDOS
        self.load(scope)

    def closeEvent(self, event):
        self.poll.stop()
        super().closeEvent(event)

    def other_updates(self):
        if QApplication.activeModalWidget() or self.scope < 0:
            return
        current = self.lib.db.execute("PRAGMA data_version").fetchone()[0]
        if current != self.db_version:
            self.db_version = current
            if self.scope > 0 and not any(
                p["id"] == self.scope for p in self.lib.projects()
            ):
                self.reload()
                return
            # O índice visual também é atualizado em outra conexão.
            if [i["id"] for i in self.lib.items(self.scope)] != [
                i["id"] for i in self.items
            ] or (
                self.scope > 0
                and {
                    r[0]
                    for r in self.lib.db.execute(
                        "SELECT id FROM requests WHERE project=?", (self.scope,)
                    )
                }
                != {i["code"] for i in self.pending}
            ):
                was_pending = self.section() == "Em criação"
                self.reload()
                if was_pending and not self.pending:
                    self.go("Em revisão")

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        files = [
            Path(x.toLocalFile()) for x in event.mimeData().urls() if x.isLocalFile()
        ]
        if len(files) == 1 and files[0].suffix.lower() in (
            ".mp4",
            ".mov",
            ".webm",
            ".mkv",
        ):
            from savepoint.animacao.montagem import Montage

            d = Montage(self)
            d.add_clip(files[0])
            if d.exec():
                self.animate_doc(d.cache, files[0].stem)
            d.deleteLater()
        elif len(files) == 1 and files[0].suffix.lower() == ".sps":
            self.load(self.lib.restore(files[0]))
        elif files:
            if self.scope == ESTUDOS:
                self.load(PESSOAL)
            self.import_images(files)
        event.acceptProposedAction()

    def search_all(self):
        from PySide6.QtWidgets import QListWidget, QListWidgetItem
        from savepoint.ia.direcao import rank_cards

        d = QDialog(self)
        d.setWindowTitle("Buscar em tudo")
        d.resize(720, 560)
        layout = box(d, margins=(18, 18, 18, 18))
        q = QLineEdit()
        q.setPlaceholderText("Nome, assunto ou técnica. Dois cliques abrem.")
        q.setClearButtonEnabled(True)
        layout.addWidget(q)
        where = QComboBox()
        where.addItem("Todas as bibliotecas e projetos", None)
        where.addItem("Estudos universais", -1)
        where.addItem("Minha biblioteca", 0)
        for project in self.lib.projects():
            where.addItem(project["name"], project["id"])
        kind = QComboBox()
        kind.addItems(
            ["Todos os tipos", "Imagens", "Estudos", "Notas", "Tutoriais pessoais"]
        )
        from savepoint.widgets import line

        layout.addLayout(line(where, kind))
        rows = QListWidget()
        rows.setIconSize(QSize(34, 34))
        layout.addWidget(rows)
        Empty(rows, "Escreva acima. Os resultados aparecem enquanto você digita.")
        delay = QTimer(d, singleShot=True, interval=180)

        def search():
            delay.stop()
            rows.clear()
            if not q.text().strip():
                return
            for scope, name in [(-1, "Estudos universais"), (0, "Minha biblioteca")] + [
                (p["id"], p["name"]) for p in self.lib.projects()
            ]:
                if where.currentData() is not None and where.currentData() != scope:
                    continue
                options = [
                    item
                    for item in self.lib.items(scope)
                    if kind.currentIndex() == 0
                    or (kind.currentIndex() == 1 and item["thumb"])
                    or (
                        kind.currentIndex() == 2
                        and (scope == -1 or item.get("purpose") == "Estudo")
                    )
                    or (kind.currentIndex() == 3 and item.get("purpose") == "Nota")
                ]
                for item in rank_cards(options, q.text(), 40):
                    row = QListWidgetItem(
                        f"{name}   /   {item['category']}   •   {item['title']}"
                    )
                    row.setData(Qt.ItemDataRole.UserRole, (scope, item["id"]))
                    if item["thumb"]:
                        row.setIcon(thumb(pix(item["thumb"])))
                    rows.addItem(row)
            if where.currentData() in (None, 0) and kind.currentIndex() in (0, 4):
                from savepoint.biblioteca.catalogo import coverage

                for entry in coverage(self.lib.items(0)):
                    if all(
                        w in search_key(" ".join(entry.values()))
                        for w in search_key(q.text()).split()
                    ):
                        row = QListWidgetItem(
                            f"{entry['source']}   /   {entry['status']}   •   {entry['title']}"
                        )
                        row.setData(
                            Qt.ItemDataRole.UserRole, ("tutorial", entry["title"])
                        )
                        rows.addItem(row)
            if rows.count():
                rows.setCurrentRow(0)
            else:
                empty = QListWidgetItem(
                    "Nada com esse nome. Tente outra palavra ou procure pela imagem."
                )
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                rows.addItem(empty)

        delay.timeout.connect(search)
        q.textChanged.connect(lambda *_: delay.start())
        q.returnPressed.connect(search)
        where.currentIndexChanged.connect(search)
        kind.currentIndexChanged.connect(search)
        rows.itemDoubleClicked.connect(lambda *_: d.accept())

        def visual_search():
            prompt = q.text().strip()
            if not prompt:
                return warn(d, "Descreva a imagem que deseja encontrar.")
            if not visao.ready() and not self.get_clip():
                return
            scopes = {
                0: "Minha biblioteca",
                **{p["id"]: p["name"] for p in self.lib.projects()},
            }
            cards = [
                i
                for scope in scopes
                if where.currentData() in (None, scope)
                for i in self.lib.items(scope)
                if i["thumb"]
            ]
            if not cards:
                return warn(d, "Nenhuma imagem no destino escolhido.")
            scores = run_job(
                d,
                "Comparando imagens locais…",
                lambda: visao.rank(self.lib.root, cards, prompt),
            )
            rows.clear()
            for it in sorted(cards, key=lambda i: -scores[i["id"]])[:100]:
                row = QListWidgetItem(
                    thumb(pix(it["thumb"])),
                    f"{scopes[it['scope']]}   /   {it['title']}   •   semelhança visual",
                )
                row.setData(Qt.ItemDataRole.UserRole, (it["scope"], it["id"]))
                rows.addItem(row)
            rows.setCurrentRow(0)

        looks = button("Procurar pelo que aparece na imagem", visual_search)
        looks.setToolTip("Acha a arte pelo desenho, mesmo com outro nome. Roda neste computador.")
        go = button("Abrir", d.accept, "primary")
        # Enter no campo busca. Sem isto, o Qt aciona o primeiro botão da janela.
        for b in (looks, go):
            b.setAutoDefault(False)
        layout.addLayout(line(looks, None, go))
        search()
        if (
            d.exec()
            and rows.currentItem()
            and rows.currentItem().data(Qt.ItemDataRole.UserRole)
        ):
            scope, key = rows.currentItem().data(Qt.ItemDataRole.UserRole)
            if scope == "tutorial":
                from savepoint.biblioteca.catalogo import show

                show(self, key)
            else:
                self.load(scope, key)

    def near_end(self, value):
        """Lista contínua: as próximas fichas entram antes de a rolagem acabar."""
        if value > self.scroller.verticalScrollBar().maximum() - 500:
            self.show_more()

    def show_more(self):
        start = self.shown
        if start >= len(self.visible_cards):
            return
        self.shown = min(len(self.visible_cards), start + self.page_size)
        self.add_tiles(start)

    def add_tiles(self, start):
        for n, item in enumerate(self.visible_cards[start : self.shown], start):
            tile = Tile(item, item["id"] == self.key, self.lib)
            tile.selected.connect(self.choose)
            self.grid.addWidget(tile, n // self.cols, n % self.cols)
        total = len(self.visible_cards)
        self.progress.setText(f"Mostrando {self.shown} de {total} • role para ver mais" if self.shown < total else "")
        # Numa janela alta pode não haver rolagem ainda.
        if self.shown < total:
            QTimer.singleShot(0, lambda: self.near_end(self.scroller.verticalScrollBar().value()))

    def get_clip(self):
        if not confirm(
            self,
            "Busca de conteúdo",
            "Para achar imagens pela descrição, o Studio baixa uma vez um arquivo de 156 MB, do site Hugging Face. Suas imagens não são enviadas.",
        ):
            return False
        return run_job(
            self, "Instalando e verificando os arquivos do modelo…", visao.install
        )

    def semantic(self, item=None):
        if not any(i["thumb"] for i in self.items):
            return warn(self, "Adicione ao menos uma imagem para buscar por conteúdo.")
        if not visao.ready() and not self.get_clip():
            return
        prompt = None
        if not item:
            prompt, ok = QInputDialog.getText(
                self,
                "Buscar por conteúdo",
                "Assunto em português ou inglês",
                text=self.query.text(),
            )
            if not ok or not prompt.strip():
                return
        thumb = item["thumb"] if item else None
        scores = run_job(
            self,
            "Comparando as referências no computador…",
            lambda: visao.rank(self.lib.root, self.items, prompt, thumb),
        )
        self.query.clear()
        self.status.setCurrentIndex(0)
        self.db_version = self.lib.db.execute("PRAGMA data_version").fetchone()[0]
        self.scores = scores
        self.key = None
        self.similar = None
        self.filter()

    def help(self):
        from savepoint.tutorial import open_tutorial

        open_tutorial(self)

    def manual(self, parent=None):
        d = QDialog(parent or self)
        d.resize(740, 590)
        d.setWindowTitle("Ajuda do Studio")
        layout = box(d, margins=(20, 20, 20, 20))
        guide = QPlainTextEdit()
        guide.setReadOnly(True)
        guide.setPlainText(resources.HELP.read_text("utf8"))
        query = QLineEdit()
        query.setPlaceholderText("Buscar na ajuda • Enter para avançar")

        def find():
            if not guide.find(query.text()):
                from PySide6.QtGui import QTextCursor

                guide.moveCursor(QTextCursor.MoveOperation.Start)
                guide.find(query.text())

        query.returnPressed.connect(find)
        layout.addWidget(query)
        layout.addWidget(guide, 1)
        layout.addWidget(button("Fechar", d.accept))
        d.exec()

    def settings(self):
        """Cada bloco diz para que serve antes do botão."""
        from savepoint import atualizar
        from savepoint.ia import outra

        d = QDialog(self)
        d.setWindowTitle("Conexões")
        d.setMinimumWidth(620)
        lay = box(d, margins=(22, 20, 22, 18), space=8)
        info = label("", "muted", True)

        def block(title, why, *buttons):
            lay.addWidget(label(title, "section"))
            lay.addWidget(label(why, "muted", True))
            row = box(horizontal=True, space=6)
            for b in buttons:
                row.addWidget(b)
            row.addStretch()
            lay.addLayout(row)
            lay.addSpacing(10)

        def share():
            QApplication.clipboard().setText(resources.agent_guide(False))
            info.setText("Guia para enviar copiado. Ele não leva seu nome de usuário nem suas pastas.")

        def install():
            if self.get_clip():
                find.setText("Verificar busca")
                info.setText("Busca por descrição pronta.")

        block(
            "Ligar a sua IA",
            "Ligada, ela lê o pedido e devolve a arte aqui sozinha. É uma vez só. Dá para usar sem ligar, no jeito manual.",
            button("Ver como ligar", lambda: outra.connect(d, self.lib), "primary", "conexao"),
            button("Copiar guia para outra pessoa", share, "", "enviar"),
        )
        if self.scope > 0:
            block(
                "O que os assistentes podem ver",
                "Só projetos que você liberou, e neles só o estilo, os pedidos e as fichas aprovadas.",
                button("Agentes e pedidos", lambda: (d.accept(), self.agents())),
            )
        find = button("Verificar busca" if visao.ready() else "Instalar busca (156 MB)", install)
        block(
            "Buscar imagem pela descrição",
            "Opcional. Ache uma arte escrevendo “espada azul”, mesmo que o nome da ficha seja outro. "
            "O download é feito uma vez e suas imagens não saem do computador.",
            find,
        )
        settings = atualizar.Settings(self.lib.root)
        auto = QCheckBox("Procurar sozinho uma vez por dia")
        auto.setChecked(settings.read()["auto"])
        auto.toggled.connect(lambda on: settings.write(auto=on))
        block(
            "Atualização",
            "Quando sai uma versão nova, o Studio baixa e troca ao fechar. Se você editar os arquivos do programa, ele para de se atualizar.",
            button("Procurar agora", lambda: (info.setText("Procurando…"), self.look_for_version(lambda s: isValid(info) and info.setText(s)))),
            auto,
        )
        block(
            "Seus dados",
            "As artes e projetos ficam só neste computador. Copie esta pasta para fazer uma cópia de segurança.",
            button(
                "Abrir pasta de dados",
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.lib.root))),
                "", "projeto",
            ),
        )
        lay.addWidget(info)
        row = box(horizontal=True)
        row.addWidget(label("Save Point Studio " + VERSION, "sub"))
        row.addStretch()
        row.addWidget(button("Fechar", d.accept))
        lay.addLayout(row)
        # Texto com quebra de linha só informa a altura certa depois de saber a largura.
        d.ensurePolished()
        d.resize(640, lay.heightForWidth(640) + 24)
        d.setMinimumHeight(min(d.height(), 700))
        d.exec()

    def look_for_version(self, told=None):
        """Procura em segundo plano. Sem internet, tenta de novo no outro dia sem avisar."""
        from savepoint import atualizar
        from savepoint.widgets import Work

        if getattr(self, "job", None) and self.job.isRunning():
            return
        self.job = job = Work(self)
        job.fn, job.error, job.result = lambda: atualizar.look(atualizar.home()), None, None
        settings = atualizar.Settings(self.lib.root)

        def done():
            if job.error:
                if told:
                    told("Não deu para atualizar agora. Confira a internet e se a pasta do programa pode ser alterada.")
                return
            settings.write(last=time.time())
            state, version = job.result
            self.show_version(state, version)
            if told:
                told(atualizar.SAID[state].format(version))

        job.finished.connect(done)
        job.start()

    def show_version(self, state, version):
        self.version_state = state
        self.fresh.setVisible(state in ("pronta", "editado"))
        self.fresh.setText(f"Atualizar para {version}" if state == "pronta" else f"Saiu a {version}")
        self.fresh.setToolTip("Reinicia o Studio já na versão nova" if state == "pronta" else "Ver como receber")

    def new_version(self):
        from savepoint import atualizar

        version = self.fresh.text().split()[-1]
        if self.version_state == "editado":
            if confirm(self, "Versão nova", atualizar.SAID["editado"].format(version) + "\n\nAbrir a página para baixar?"):
                QDesktopServices.openUrl(QUrl(atualizar.page()))
            return
        if not self.mark.alone():
            return warn(self, "Há outra janela do Studio aberta. Feche a outra e tente de novo.")
        if confirm(self, "Atualizar agora?", f"O Studio fecha e abre de novo na versão {version}. Suas artes não mudam."):
            self.restart = True
            self.close()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "resizeTimer"):
            self.resizeTimer.start()

    def reflow(self):
        if self.compact != (self.height() < 720):
            self.compact = not self.compact
            self.inspector()
        if self.narrow != (self.width() < 1240):
            self.narrow = not self.narrow
            self.toolbar()
        if self.cols != self.columns():
            self.paint_cards()

    def columns(self):
        return max(1, self.scroller.viewport().width() // 200)

    @staticmethod
    def clear(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
            elif item.layout():
                Studio.clear(item.layout())

    def navigation(self):
        self.clear(self.nav)
        self.clear(self.projects_layout)
        rows = [(ESTUDOS, "Estudos universais"), (PESSOAL, "Minha biblioteca")]
        rows.extend((p["id"], p["name"]) for p in self.lib.projects())
        for k, name in rows:
            b = button(
                name, partial(self.load, k), "selected" if k == self.scope else "nav"
            )
            b.setToolTip(safe(name))
            image = "livro" if k == ESTUDOS else "pessoa" if k == PESSOAL else "projeto"
            b.setIcon(icon(image, MINT if k == self.scope else "#a9acb3"))
            b.setIconSize(QSize(18, 18))
            b.setText(
                QFontMetrics(b.font()).elidedText(
                    name, Qt.TextElideMode.ElideRight, 140
                )
            )
            (self.nav if k <= 0 else self.projects_layout).addWidget(b)
        self.projects_layout.addStretch()

    def load(self, scope, focus=None):
        old = self.section() if self.scope == scope else ""
        if self.scope != scope:
            self.person = None
        self.scope, self.key, self.similar = scope, focus, None
        self.scores = {}
        self.shown = self.page_size
        self.db_version = self.lib.db.execute("PRAGMA data_version").fetchone()[0]
        self.navigation()
        self.clear(self.tools)
        self.items = self.lib.items(scope)
        self.pending = []
        if scope > 0:
            self.pending = [
                dict(
                    id=-i - 1,
                    code=r["id"],
                    scope=scope,
                    title=r["title"],
                    category="Pedido",
                    notes=r["prompt"],
                    state="Aguardando agente",
                    thumb=None,
                    palette="",
                    signature=None,
                    purpose="Pedido",
                )
                for i, r in enumerate(
                    self.lib.db.execute(
                        "SELECT id,title,prompt FROM requests WHERE project=? ORDER BY created DESC",
                        (scope,),
                    )
                )
            ]
        self.folders = {}
        if scope > 0:
            from savepoint.animacao.elenco import folders

            self.folders = folders(self.lib, scope, self.items)
        if self.person not in self.folders:
            self.person = None
        self.sections.blockSignals(True)
        while self.sections.count():
            self.sections.removeTab(0)
        selected = next((self.group(it) for it in self.items if it["id"] == focus), old)
        if old == "Personagens" and any(it["id"] == focus for it in self.folders.get(self.person, ())):
            selected = old
        groups = (
            ["Minhas artes", "Referências", "Estudos", "Notas", "Tudo"]
            if scope == 0
            else [
                "Tudo",
                "Personagens",
                "Referências",
                "Em criação",
                "Em revisão",
                "Aprovadas",
                "Recusadas",
                "Notas",
                "Estudos",
            ]
        )
        if scope == 0 and not selected:
            selected = next(
                (g for g in groups if any(self.group(it) == g for it in self.items)),
                "Minhas artes",
            )
        for name in groups:
            count = (
                len(self.items)
                if name == "Tudo"
                else len(self.pending)
                if name == "Em criação"
                else len(self.folders)
                if name == "Personagens"
                else sum(self.group(it) == name for it in self.items)
            )
            shown = {"Em criação": "Aguardando IA", "Em revisão": "Para revisar"}
            index = self.sections.addTab(f"{shown.get(name, name)}  {count}")
            self.sections.setTabData(index, name)
            always = ("Tudo", "Minhas artes", "Em revisão", "Aprovadas", "Referências")
            if scope > 0 and not self.lib.kit(scope):
                always += ("Personagens",)
            self.sections.setTabVisible(index, bool(count or name == selected or name in always))
            if name == selected:
                self.sections.setCurrentIndex(index)
        self.sections.setVisible(scope >= 0)
        self.sections.blockSignals(False)
        if scope == ESTUDOS:
            head, desc = (
                "Estudos universais",
                "Técnicas de arte 2D. O Studio escolhe as que combinam com cada pedido e manda junto.",
            )
        elif scope == PESSOAL:
            head, desc = (
                "Minha biblioteca",
                "Somente neste perfil do Windows. Estas fichas ficam fora dos projetos exportados.",
            )
        else:
            row = self.lib.project(scope)
            head, desc = (
                row["name"],
                row["style"] or "Escreva o estilo deste projeto em Mais opções. Ele acompanha todos os pedidos.",
            )
        self.heading.setText(head)
        self.heading.setToolTip(safe(head))
        self.description.setText(desc.splitlines()[0])
        self.description.setToolTip(safe(desc))
        self.status.setVisible(scope == PESSOAL)
        self.status.setMaximumWidth(125)
        self.bycat.blockSignals(True)
        self.bycat.clear()
        self.bycat.addItem("Categorias")
        self.bycat.addItems(sorted({r["category"] for r in self.items}, key=search_key))
        self.bycat.setVisible(self.bycat.count() > 2)
        self.bycat.blockSignals(False)
        self.query.setToolTip("Busque também sem acentos. Use F5 para atualizar.")
        self.query.setPlaceholderText(
            "Filtrar estudos…" if scope == ESTUDOS else "Buscar fichas…"
        )
        self.toolbar()
        for w in (self.query, self.status):
            w.blockSignals(True)
        self.query.clear()
        self.status.setCurrentIndex(0)
        for w in (self.query, self.status):
            w.blockSignals(False)
        self.filter()
        if focus and self.key == focus:
            place = next((n for n, v in enumerate(self.visible_cards) if v["id"] == focus), 0)
            if place >= self.shown:
                self.shown = min(len(self.visible_cards), (place // self.page_size + 1) * self.page_size)
                self.paint_cards()

    def group(self, it):
        use = it.get("purpose")
        if use in ("Nota", "Estudo", "Referência"):
            return {"Nota": "Notas", "Estudo": "Estudos", "Referência": "Referências"}[
                use
            ]
        if self.scope == 0:
            return "Minhas artes"
        return {"Aprovado": "Aprovadas", "Recusado": "Recusadas"}.get(
            it["state"], "Em revisão"
        )

    def section(self):
        return self.sections.tabData(self.sections.currentIndex()) or ""

    def go(self, name):
        """Abre a aba pelo nome. A posição muda conforme o projeto."""
        for n in range(self.sections.count()):
            if self.sections.tabData(n) == name:
                self.sections.setCurrentIndex(n)

    def open_person(self, name):
        self.person, self.key = name, None
        self.scores, self.similar = {}, None
        self.query.blockSignals(True)
        self.query.clear()
        self.query.blockSignals(False)
        self.bycat.setCurrentIndex(0)
        self.filter()

    def shelf(self):
        """Um cartão por personagem, com a melhor arte dele na capa."""
        out = []
        for n, (name, cards) in enumerate(self.folders.items(), 1):
            if not cards:
                continue
            cover = next((i for i in cards if i["state"] == "Aprovado"), cards[0])
            waiting = sum(self.group(i) == "Em revisão" for i in cards)
            count = f"{len(cards)} ficha" + "s" * (len(cards) > 1) + (f"  •  {waiting} para revisar" if waiting else "")
            out.append(dict(
                id=-1000000 - n, scope=self.scope, title=name, category=count, notes="", state="", palette="",
                signature=None, purpose="Personagem", thumb=cover["thumb"],
            ))
        return out

    def switch_section(self, *args):
        self.person = None
        self.scores = {}
        self.similar = None
        self.bycat.setCurrentIndex(0)
        self.status.setCurrentIndex(0)
        self.filter()

    def filter(self, *unused):
        self.shown = self.page_size
        words = search_key(self.query.text()).split()
        people = self.section() == "Personagens"
        shelf = people and not self.person and not self.scores and not self.similar
        self.trail.setVisible(bool(people and self.person))
        self.who.setText(self.person or "")
        self.visible_cards = [
            i
            for i in (
                self.pending if self.section() == "Em criação"
                else self.shelf() if shelf
                else self.folders[self.person] if people and self.person
                else [i for cards in self.folders.values() for i in cards] if people
                else self.items
            )
            if (
                self.scope < 0
                or people
                or self.section() in ("Tudo", "Em criação")
                or self.group(i) == self.section()
            )
            and (
                shelf
                or not self.bycat.currentIndex()
                or self.bycat.currentText() == i["category"]
            )
            and (
                not self.status.currentIndex()
                or self.status.currentText() == i["state"]
            )
            and all(
                w in search_key(" ".join(i[f] for f in ("category", "title", "notes")))
                for w in words
            )
        ]
        if self.scores:
            self.visible_cards = [
                i for i in self.visible_cards if i["id"] in self.scores
            ]
            self.visible_cards.sort(key=lambda r: -self.scores[r["id"]])
        elif self.similar:
            self.visible_cards = [i for i in self.visible_cards if i["signature"]]
            self.visible_cards.sort(
                key=lambda i: sum(
                    abs(x - y) for x, y in zip(i["signature"], self.similar)
                )
            )
        if self.key not in {i["id"] for i in self.visible_cards}:
            self.key = self.visible_cards[0]["id"] if self.visible_cards and not shelf else None
        kind = "personagem" if shelf else "ficha"
        many = {"personagem": "personagens", "ficha": "fichas"}[kind]
        self.counter.setText(f"{len(self.visible_cards)} {kind if len(self.visible_cards) == 1 else many}")
        self.hint.setText(
            "Semelhança por assunto"
            if self.scores
            else "Por cor e composição"
            if self.similar
            else "Imagens e notas deste projeto vão no pacote."
            if self.scope > 0
            else "Biblioteca local"
        )
        self.scroller.verticalScrollBar().setValue(0)
        self.paint_cards()
        self.inspector()

    def paint_cards(self):
        self.clear(self.grid)
        for j in range(self.cols):
            self.grid.setColumnStretch(j, 0)
        self.cols = self.columns()
        for j in range(self.cols):
            self.grid.setColumnStretch(j, 1)
        self.shown = min(max(self.shown, self.page_size), len(self.visible_cards))
        self.add_tiles(0)
        if not self.visible_cards:
            if self.section() == "Personagens" and not self.folders:
                self.grid.addWidget(label("Nenhum personagem ainda", "headline"), 0, 0, 1, self.cols)
                tip = "Junte as artes de cada um e elas aparecem aqui, separadas por nome."
                self.grid.addWidget(button(f"Montar um personagem\n{tip}", self.cast, "step", "pessoa"), 1, 0, 1, self.cols)
                return
            if self.items or self.scope <= 0:
                self.grid.addWidget(label("Nenhuma ficha com estes filtros.", "muted", True), 0, 0, 1, self.cols)
                return
            self.grid.addWidget(label("Comece por aqui", "headline"), 0, 0, 1, self.cols)
            steps = [
                ("Trazer a arte do personagem", "Uma imagem aprovada mantém tudo igual depois.", self.images, "imagem"),
                ("Pedir arte", "Você descreve, o Studio escreve o pedido e a sua IA desenha.", self.create_art, "criar"),
                ("Pixel art por letras", "Cada letra vira um pixel. Bom para ícones e para reduzir uma arte pronta.", self.letters, "letras"),
                ("Animar com o boneco 3D", "Escolha a ação e a IA desenha os quadros.", self.puppet, "andar"),
            ]
            for n, (name, tip, fn, image) in enumerate(steps, 1):
                self.grid.addWidget(button(f"{name}\n{tip}", fn, "step", image), n, 0, 1, self.cols)

    def choose(self, k):
        folder = next((i for i in self.visible_cards if i["id"] == k and i["purpose"] == "Personagem"), None)
        if folder:
            # Depois do clique: abrir a pasta apaga o cartão clicado.
            QTimer.singleShot(0, lambda: self.open_person(folder["title"]))
            return
        self.key = k
        for i in range(self.grid.count()):
            tile = self.grid.itemAt(i).widget()
            if not isinstance(tile, Tile):
                continue
            tile.setObjectName("active" if tile.key == k else "card")
            tile.style().unpolish(tile)
            tile.style().polish(tile)
            tile.update()
        self.inspector()

    def inspector(self):
        self.clear(self.side)
        add = self.side.addWidget
        it = next((i for i in self.visible_cards if i["id"] == self.key), None)
        if self.similar or self.scores:
            add(button("Limpar busca visual", self.reset_sort))
        if not it:
            shelf = self.section() == "Personagens" and not self.person and self.folders
            say = "Clique num personagem para ver as artes dele." if shelf else "Selecione uma ficha para ver seus detalhes."
            add(label(say, "muted", True))
            self.side.addStretch()
            return
        art = Art(it, True)
        if self.height() < 720:
            art.setFixedHeight(110)
        if it["thumb"]:
            art.mousePressEvent = lambda e: self.zoom(it)
            art.setToolTip("Clique para ampliar")
        add(art)
        if it.get("layered"):
            art.setToolTip(
                "Animação. Clique para ampliar."
                if art.animate(self.lib)
                else "Composição editável. Clique para ampliar."
            )
        if it["palette"]:
            row = box(horizontal=True, space=4)
            for color in it["palette"].split():
                swatch = button("", lambda s=color: QApplication.clipboard().setText(s))
                swatch.setFixedHeight(19)
                swatch.setStyleSheet(
                    "background:" + color + ";border:0;border-radius:4px;padding:0"
                )
                swatch.setToolTip("Copiar " + color)
                row.addWidget(swatch)
            self.side.addLayout(row)
        row = box(horizontal=True, space=7)
        if it["state"] in BADGES:
            row.addWidget(badge(it["state"]))
        row.addWidget(label(it["category"], "sub"), 1)
        self.side.addLayout(row)
        title = label(it["title"], "headline", True)
        title.setToolTip(safe(it["title"]))
        title.setMaximumHeight(66)
        add(title)
        if it.get("topics"):
            notes = self.lesson(it)
        else:
            notes = QPlainTextEdit()
            notes.setPlainText(
                it["notes"] or "Sem notas. Use Editar para registrar sua decisão."
            )
        notes.setReadOnly(True)
        notes.setObjectName("reader")
        notes.setMinimumHeight(40)
        self.side.addWidget(notes, 1)
        if it.get("purpose") == "Pedido":
            from savepoint.ia.criacao import hand_over

            from savepoint.ia.outra import by_hand

            def carry():
                key = by_hand(self, self.lib, it["code"])
                if key:
                    self.load(self.scope, key)

            add(button("Mandar de novo", lambda: hand_over(self, self.lib, [it["code"]]), "primary", "enviar"))
            fetch = button("Trazer a arte pronta", carry, "", "importar")
            fetch.setToolTip("Para quando a IA não está ligada ao Studio: copie o texto, leve as imagens e traga o resultado")
            add(fetch)
            add(button("Gerenciar pedidos", self.agents))
            return
        if it["thumb"]:
            from savepoint.animacao.animacao import show_motion
            from savepoint.atelie.pixels import open_snap

            review = self.scope > 0 and self.group(it) == "Em revisão"
            moving = it["category"] == "Animação"
            hero = self.scope > 0 and it["state"] == "Aprovado" and not moving and it["purpose"] == "Arte" and not self.lib.kit(self.scope)
            if review:
                self.side.addWidget(self.warnings(it))
                row = box(horizontal=True, space=6)
                row.addWidget(button("Aprovar", partial(self.decide, it, "Aprovado"), "primary", "aprovar"))
                row.addWidget(button("Recusar", partial(self.decide, it, "Recusado"), "", "recusar"))
                self.side.addLayout(row)
            has = lambda table: self.lib.db.execute(f"SELECT 1 FROM {table} WHERE card=?", (it["id"],)).fetchone()
            tools = []
            if self.scope > 0:
                tools.append(("Marcar erros", self.mark_errors, "lapis",
                              "Circule o defeito e a IA corrige só aquele pedaço. O resto da arte não muda"))
            if moving:
                tools.append(("Revisar", self.review_motion, "quadros",
                              "Vê os quadros vizinhos, folheia, marca o caminho da mão ou do pé e amplia cada região"))
            if self.scope > 0 and has("origins"):
                tools.append(("Refazer tudo", self.redo, "refazer", "Manda o mesmo pedido numa conversa nova, com o erro apontado"))
            if moving and self.scope > 0 and it["state"] != "Recusado" and not has("origin_letters"):
                tools.append(("Passar a limpo", self.clean, "andar",
                              "Redesenha cada quadro em tamanho cheio, com o acabamento da arte aprovada, e arruma chão e tempo"))
            for n in range(0, len(tools), 2):
                row = box(horizontal=True, space=6)
                for name, method, icon, tip in tools[n : n + 2]:
                    b = button(name, partial(method, it), "", icon)
                    b.setToolTip(tip)
                    row.addWidget(b)
                self.side.addLayout(row)
            if hero:
                add(button("Animar no boneco 3D", self.puppet, "primary", "andar"))
            row = box(horizontal=True, space=6)
            row.addWidget(
                button(
                    "Editar arte",
                    partial(self.start_editor, it, moving),
                    "" if review or hero else "primary",
                    "lapis",
                )
            )
            save = button("Salvar", partial(self.save_image, it), "", "salvar")
            save.setToolTip("PNG para imagem parada e GIF para animação")
            row.addWidget(save)
            self.side.addLayout(row)
        elif self.scope == ESTUDOS or it.get("purpose") == "Estudo":
            if it.get("sources") or "https://" in it["notes"]:
                add(button("Abrir tutorial original", partial(self.links, it), "", "livro"))
            add(button("Usar em um pedido", partial(self.create_art, it), "primary", "criar"))
        elif "https://" in it["notes"]:
            add(button("Ver fontes", partial(self.links, it)))
        if self.scope == ESTUDOS:
            add(button("Copiar para…", partial(self.copy_card, it), "", "copiar"))
            return
        extra = []
        if it["thumb"]:
            from savepoint.ia.painel_preparo import open_prepare

            extra = [("Passar para letras…", partial(self.letters, it), "letras"), ("Linha do tempo…", partial(self.start_editor, it, True), "quadros")]
            if self.scope > 0 and it["state"] == "Aprovado":
                extra.append(("Planejar animação por texto…", lambda: show_motion(self, it), "nota"))
            if self.scope > 0 and it["purpose"] == "Arte":
                extra.append(("Pôr num personagem…", partial(self.assign, it), "pessoa"))
            extra += [
                None,
                ("Achar cores parecidas", partial(self.visual, it), "buscar"),
                ("Achar arte parecida", partial(self.semantic, it), "buscar"),
                ("Detectar juntas (experimental)…", partial(open_prepare, self, it), "pessoa"),
                None,
            ]
        row = box(horizontal=True, space=4)
        if it["thumb"]:
            snap = button("Ajustar pixels", partial(open_snap, self, it), "", "pixels")
            snap.setToolTip("Deixa a arte com pixels do mesmo tamanho e poucas cores")
            row.addWidget(snap, 1)
            dye = button("Mudar cores", partial(self.recolor, it), "", "cores")
            dye.setToolTip("Troca a cor de uma parte e cria outra ficha. Não usa IA.")
            row.addWidget(dye, 1)
            self.side.addLayout(row)
            row = box(horizontal=True, space=4)
            extra.insert(0, ("Nome, estado e notas…", partial(self.edit, it), "nota"))
        else:
            row.addWidget(button("Editar ficha", partial(self.edit, it), "", "nota"), 1)
        row.addWidget(
            self.menu(
                "Mais",
                *extra,
                ("Copiar para…", partial(self.copy_card, it), "copiar"),
                ("Excluir…", partial(self.remove, it), "lixo"),
                image="opcoes",
            ),
            1,
        )
        self.side.addLayout(row)

    def warnings(self, item):
        """Conferência automática da arte que espera aprovação."""
        from savepoint.atelie import conferencia

        try:
            found = conferencia.card(self.lib, item["id"])
        except Exception:
            # Uma ficha estranha não pode impedir o artista de ver e decidir.
            return label("Não consegui conferir esta arte.", "muted", True)
        if not found:
            return label("Conferência: nada chamou atenção.", "muted", True)
        text = "Vale conferir:\n" + "\n".join("• " + s for s in found[:3])
        if len(found) > 3:
            text += f"\n• e mais {len(found) - 3}"
        note = label(text, "", True)
        note.setToolTip(safe("\n".join(found) + "\n\nÉ só um aviso. Pode ser de propósito."))
        return note

    def lesson(self, study):
        """Tópicos do estudo, cada um com a ilustração e os links. Os que têm a palavra buscada vêm primeiro."""
        from html import escape

        page = QTextBrowser()
        page.setOpenLinks(False)
        page.anchorClicked.connect(
            lambda url: QDesktopServices.openUrl(url) if url.scheme() == "https" else None
        )
        words = search_key(self.query.text()).split()
        topics = study["topics"]
        if words:
            topics = sorted(
                topics, key=lambda t: not all(w in search_key(t["title"] + " " + t["notes"]) for w in words)
            )
        parts, shown = [], {study["art"]}
        for t in topics:
            parts.append(f"<h3 style='margin-bottom:4px'>{escape(t['title'])}</h3>")
            if t["art"] not in shown:
                shown.add(t["art"])
                path = QUrl.fromLocalFile(str(resources.ART / f"{t['art']:03d}.jpg")).toString()
                parts.append(f"<p style='margin:0'><img src='{escape(path, True)}' width='210'></p>")
            parts.append(f"<p style='margin-top:4px'>{escape(t['notes'])}</p>")
            if t["sources"]:
                parts.append(
                    "<p style='margin-top:0;font-size:8pt'>"
                    + "<br>".join(
                        f"<a style='color:{MINT}' href='{escape(url, True)}'>{escape(name)}</a>" for name, url in t["sources"]
                    )
                    + "</p>"
                )
        page.setHtml("".join(parts))
        return page

    def redo(self, item):
        from savepoint.ia.criacao import redo

        redo(self, item)

    def save_image(self, item):
        """Salva a imagem da ficha. As muito pequenas podem sair ampliadas, sem borrar."""
        import io
        import re

        from PIL import Image
        from savepoint.atelie.pixels import enlarge
        from savepoint.widgets import save_path

        name = re.sub(r'[<>:"/\\|?*]', "-", item["title"])
        doc = self.lib.piece(item["id"])
        if len(doc.frames) > 1:
            path = save_path(self, "Salvar GIF", name, "gif")
            if path:
                run_job(self, "Salvando a animação…", lambda: doc.animation(path, "GIF"))
            return
        im = Image.open(io.BytesIO(self.lib.original(item["id"]))).convert("RGBA")
        times = 1500 // max(im.size)
        if max(im.size) <= 512 and confirm(
            self,
            "Imagem pequena",
            f"Esta imagem tem {im.width} × {im.height}. Salvar ampliada para "
            f"{im.width * times} × {im.height * times}, com os pixels nítidos?",
        ):
            im = enlarge(im, times)
        path = save_path(self, "Salvar PNG", name, "png")
        if path:
            im.save(path)

    def decide(self, item, state):
        data = {k: item[k] for k in ("title", "category", "notes")}
        self.lib.edit(item["id"], dict(data, state=state))
        # Na aba de revisão, segue para a próxima arte. Em Tudo, mantém a atual.
        self.load(self.scope)
        if any(i["id"] == item["id"] for i in self.visible_cards):
            self.choose(item["id"])

    def zoom(self, item):
        frames = previa.load(self.lib, item["id"]) if item.get("layered") else []
        if frames:
            previa.MotionView(self, item["title"], frames).exec()
            return
        previa.ImageView(self, item["title"], pix(self.lib.original(item["id"]))).exec()

    def visual(self, item):
        self.scores = {}
        self.similar = item["signature"]
        self.filter()
        if len(self.visible_cards) < 2:
            self.hint.setText("Adicione outra imagem nesta área para comparar cores.")

    def reset_sort(self):
        self.similar = None
        self.scores = {}
        self.filter()

    def new_project(self, key=None):
        data = {}
        if key:
            r = self.lib.project(key)
            data = dict(title=r["name"], notes=r["style"])
        d = Form(self, "Estilo do projeto" if key else "Novo projeto", data, True)
        if d.exec():
            self.load(self.lib.create(d.title.text(), d.notes.toPlainText(), key))

    def note(self):
        d = Form(self, "Nova nota", {})
        if d.exec():
            self.load(self.scope, self.lib.add(self.scope, d.data()))

    def edit(self, item):
        d = Form(self, "Editar ficha", item)
        if d.exec():
            self.lib.edit(item["id"], d.data())
            self.load(self.scope, item["id"])

    def remove(self, item):
        if (
            QMessageBox.question(
                self,
                "Excluir ficha",
                "Excluir esta ficha e a cópia local da imagem? O arquivo original será mantido.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        ):
            self.lib.remove(item["id"])
            self.load(self.scope)

    def copy_card(self, item):
        d = QDialog(self)
        d.setWindowTitle("Copiar ficha")
        d.resize(380, 190)
        lay = box(d, margins=(20, 20, 20, 20))
        lay.addWidget(
            label(
                "A cópia inclui as notas. Se for para um projeto, elas serão compartilhadas na exportação.",
                "muted",
                True,
            )
        )
        cb = QComboBox()
        if self.scope != PESSOAL:
            cb.addItem("Minha biblioteca", PESSOAL)
        for p in self.lib.projects():
            if p["id"] != self.scope:
                cb.addItem(p["name"], p["id"])
        if not cb.count():
            QMessageBox.information(
                self, "Copiar ficha", "Crie primeiro um projeto de destino."
            )
            return
        lay.addWidget(cb)
        lay.addWidget(button("Criar cópia", d.accept, "primary"))
        if d.exec():
            data = dict(item)
            if data["state"] == "Estudo":
                data["state"] = "Referência"
            scope = cb.currentData()
            if item.get("layered"):
                key = self.lib.save_piece(scope, data, self.lib.piece(item["id"]))
            else:
                key = self.lib.add(
                    scope,
                    data,
                    self.lib.original(item["id"]) if item["thumb"] else None,
                )
            self.load(scope, key)

    def images(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Adicionar referências", "", "Imagens (*.png *.jpg *.jpeg *.webp)"
        )
        self.import_images(files)

    def import_images(self, files):
        if not files:
            return
        errors = []
        batch = []
        for f in files:
            p = Path(f)
            try:
                if p.stat().st_size > MAX_IMAGE:
                    raise ValueError("Arquivo maior que 32 MB")
                batch.append((p.stem[:160], p))
            except Exception as exc:
                errors.append(f"{p.name}: {exc}")
        if batch:
            self.review_images(batch)
        if errors:
            QMessageBox.warning(self, "Imagens não importadas", "\n".join(errors[:6]))

    def review_images(self, batch, art=False):
        from savepoint.biblioteca.memoria import prepare

        scope = max(self.scope, 0)
        if scope and len(batch) == 1:
            from savepoint.ia import outra

            code = outra.match(self, self.lib, scope)
            if code is None:
                return
            if code:
                source = batch[0][1]
                try:
                    key = outra.bring(self.lib, code, source.read_bytes() if isinstance(source, Path) else source)
                except ValueError as e:
                    return warn(self, e)
                return self.load(scope, key)
        dest = "Minha biblioteca" if scope == 0 else self.lib.project(scope)["name"]
        choices = []
        common = None
        for i, (name, source) in enumerate(batch):
            if common:
                choices.append(dict(common, title=name))
                continue
            raw = source.read_bytes() if isinstance(source, Path) else source
            d = Form(
                self,
                f"Importar {i + 1}/{len(batch)}   •   {dest}",
                dict(
                    title=name,
                    category="Arte",
                    thumb=prepare(raw)[1],
                    purpose="Arte" if art else "Referência",
                    state="Em revisão" if art else "Referência",
                ),
            )
            apply = QCheckBox(
                "Aplicar uso, categoria, situação e notas às próximas imagens"
            )
            if i < len(batch) - 1:
                d.layout().insertWidget(d.layout().count() - 1, apply)
            if not d.exec():
                return
            choices.append(d.data())
            if apply.isChecked():
                common = choices[-1]
        with self.lib.db:
            for data, (_, source) in zip(choices, batch):
                key = self.lib._insert(
                    scope,
                    data,
                    source.read_bytes() if isinstance(source, Path) else source,
                )
        self.load(scope, key)

    def markdown(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Importar textos para a memória pessoal", "", "Estudos (*.md *.txt)"
        )
        if not files:
            return
        from savepoint.biblioteca.importar_estudos import sections

        known = {
            s
            for it in self.lib.items(0)
            if it.get("purpose") == "Estudo"
            for s in sections(it["notes"])
        }
        for f in files:
            p = Path(f)
            content = p.read_text("utf-8-sig").strip()
            for n, part in enumerate(sections(content), 1):
                if part in known:
                    continue
                known.add(part)
                name = (
                    p.stem[:75]
                    + " · "
                    + (
                        part.splitlines()[0].strip("# ")
                        if part.startswith("#")
                        else str(n)
                    )
                )[:160]
                self.lib.add(
                    PESSOAL,
                    dict(
                        title=name,
                        category="Estudos",
                        notes=part,
                        state="Referência",
                    ),
                )
        self.load(PESSOAL)
        self.sections.setCurrentIndex(2)

    def export(self):
        from savepoint.widgets import form, combo, save_path

        choice = combo(
            [
                "Projeto inteiro, para continuar editando",
                "Só as artes aprovadas",
            ]
        )
        counts = sum(i["state"] == "Aprovado" and bool(i["thumb"]) for i in self.items)
        note = label("", "muted", True)

        def describe(i):
            if i == 0:
                note.setText(
                    f"Vai o projeto inteiro: {len(self.items)} fichas, com camadas, quadros, notas e o estilo. Quem receber pode continuar editando. A sua biblioteca pessoal não vai."
                )
            else:
                note.setText(
                    f"Vão só {counts} artes aprovadas, como imagem pronta e com o nome delas. Sem camadas, notas nem estilo."
                )

        describe(0)
        choice.currentIndexChanged.connect(describe)
        if not form(self, "Compartilhar projeto", [("O que vai", choice), (None, note)]):
            return
        path = save_path(
            self,
            "Exportar projeto",
            "Artes aprovadas" if choice.currentIndex() else "Projeto",
            "sps",
        )
        if path:
            self.lib.export(self.scope, path, bool(choice.currentIndex()))
            QMessageBox.information(
                self, "Projeto exportado", "Pacote pronto para compartilhar."
            )

    def import_project(self):
        name, _ = QFileDialog.getOpenFileName(
            self, "Abrir uma cópia local", "", "Save Point Studio (*.sps)"
        )
        if name:
            self.load(self.lib.restore(name))


class Look(QProxyStyle):
    """Fusion sem tingir de azul a miniatura selecionada."""

    def generatedIconPixmap(self, mode, pixmap, option):
        if mode == QIcon.Mode.Selected:
            return pixmap
        return super().generatedIconPixmap(mode, pixmap, option)


def application():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle(Look("Fusion"))
    from PySide6.QtCore import QTranslator, QLibraryInfo

    if not hasattr(app, "ptbr"):
        app.ptbr = QTranslator(app)
        if app.ptbr.load(
            "qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        ):
            app.installTranslator(app.ptbr)
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(QIcon(drawmark(128)))
    app.setStyleSheet(resources.theme())
    return app


if __name__ == "__main__":
    app = application()
    if "--verificar" in sys.argv:
        from savepoint import diagnostico
        import json
        import traceback
        from savepoint.biblioteca.memoria import folder

        folder().mkdir(exist_ok=True, parents=True)
        try:
            results = diagnostico.run(app, Studio)
        except Exception:
            results = {"erro": traceback.format_exc()}
        (folder() / "diagnostico.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), "utf8"
        )
        sys.exit(int("erro" in results or not all(results.values())))

    def problem(t, v, tb):
        warn(
            QApplication.activeModalWidget(),
            f"Não foi possível concluir a operação.\n{v}",
        )

    sys.excepthook = problem
    from savepoint import atualizar

    place = atualizar.home()
    if place:
        atualizar.tidy(place)
    main = Studio(Library())
    mark = main.mark = atualizar.Alone(main.lib.root)
    recent = main.lib.db.execute(
        "SELECT scope FROM cards WHERE scope>0 ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if recent:
        main.load(recent[0])
    main.showMaximized()
    from savepoint.dicas import watch
    from savepoint.guia import welcome

    QTimer.singleShot(300, main, lambda: (welcome(main), watch(main)))
    if place and (waiting := atualizar.ready(place)):
        main.show_version("pronta", waiting["version"])
    if place and atualizar.Settings(main.lib.root).due():
        QTimer.singleShot(6000, main, main.look_for_version)
    code = app.exec()
    # Fechou no meio do download: ele recomeça na próxima vez.
    atualizar.stop = True
    busy = bool(getattr(main, "job", None)) and not main.job.wait(4000)
    if place and not busy and mark.alone():
        atualizar.apply(place)
    mark.close()
    if getattr(main, "restart", False):
        from PySide6.QtCore import QProcess

        QProcess.startDetached(sys.executable, [], str(place))
    if busy:
        import os

        os._exit(code)
    sys.exit(code)

"""Ferramentas, menus e navegação do ateliê."""

import math
from functools import partial
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from PySide6.QtCore import QPoint, Qt, QEvent, QSize, QTimer, QSettings
from PySide6.QtGui import QIcon, QPixmap, QPainter, QKeySequence, QColor
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QFrame,
    QVBoxLayout,
    QGridLayout,
    QMenuBar,
    QLineEdit,
    QAbstractSpinBox,
    QComboBox,
    QSizePolicy,
    QScrollArea,
    QTabBar,
    QDialog,
    QCheckBox,
    QInputDialog,
    QFileDialog,
    QListWidget,
)
from savepoint.atelie.arte import Piece, blank, decode, filtered, check_size
from savepoint.widgets import btn, text, line, spin, combo, confirm, warn, qimage

# Traçados vetoriais de 24 unidades para os botões de ferramenta.
PATHS = {
    "Mover": "M12 2V22M2 12H22M8 6L12 2L16 6M8 18L12 22L16 18M6 8L2 12L6 16M18 8L22 12L18 16",
    "Transformar": "M3 3h5v5H3zM16 3h5v5h-5zM3 16h5v5H3zM16 16h5v5h-5zM8 5h8M8 19h8M5 8v8M19 8v8",
    "Seleção": "M3 8V4H7M10 4h4M17 4h4v4M21 11v2M21 16v4h-4M14 20h-4M7 20H3v-4M3 13v-2",
    "Laço": "M6 16C-2 13 3 3 13 3S25 16 12 17Q6 18 6 15T10 14Q14 18 6 22",
    "Lápis": "M3 21l1-6L17 2l5 5L9 20zM14 5l5 5M4 15l5 5",
    "Pincel": "M10 13Q12 8 21 2Q18 12 13 15ZM11 14C4 12 8 18 2 20Q12 23 13 16Z",
    "Borracha": "M10 20H7L2 15L15 2L22 9L11 20H22M7 10l7 7",
    "Balde": "M3 12L12 3L20 11L11 20Z M5 3l7 7M4 12H18M20 15q-4 6 0 6t0-6",
    "Conta-gotas": "M3 21L5 15L15 5L19 9L9 19ZM12 5l7 7M15 6L19 2Q23 2 22 6L18 9",
    "Linha": "M4 20L20 4M3 18v3h3M18 3h3v3",
    "Retângulo": "M3 5H21V19H3Z",
    "Elipse": "M2 12a10 8 0 1 0 20 0a10 8 0 1 0 -20 0",
    "Mão": "M6 12V6a2 2 0 0 1 4 0v4V4a2 2 0 0 1 4 0v6V6a2 2 0 0 1 4 0v6V9a1.7 1.7 0 0 1 3.4 0v6Q21 22 14 22H11Q8 22 6 19L2 13Q1 9 6 12L8 14",
    "Zoom": "M17 10A7 7 0 1 1 3 10A7 7 0 1 1 17 10M15 15L22 22M7 10H13M10 7V13",
    "Bloquear": "M5 10H19V21H5ZM8 10V6a4 4 0 1 1 8 0v4M12 14v3",
    "Duplicar": "M9 9H21V21H9ZM5 15H3V3H15V5",
    "Excluir": "M3 6H21M9 6V3H15V6M6 6L7 21H17L18 6M10 10V17M14 10V17",
    "Importar": "M3 10V4H13M3 13V21H21V13M5 19L10 13L14 17L16 15L21 20M19 3V11M15 7H23",
    "Nova": "M12 4V20M4 12H20",
    "Subir": "M5 15L12 8L19 15",
    "Descer": "M5 9L12 16L19 9",
    "Desfazer": "M3 10L9 4M3 10L9 16M3 10H14Q22 10 20 20",
    "Refazer": "M21 10L15 4M21 10L15 16M21 10H10Q2 10 4 20",
}
KEYS = dict(
    zip(
        list(PATHS)[:14],
        ["V", "T", "M", "L", "P", "B", "E", "G", "I", "U", "R", "O", "H", "Z"],
    )
)


PATHS["Régua"] = "M2 16L16 2L22 8L8 22ZM6 12L9 15M9 9L11 11M12 6L15 9"
PATHS["Carimbo"] = "M9 3h6v3q-2 4-1 7h5v5H5v-5h5q1-3-1-7ZM4 21h16"
PATHS["Encaixe"] = "M3 4H9V14A3 3 0 0 0 15 14V4H21V14A9 9 0 0 1 3 14ZM3 9H9M15 9H21"
KEYS["Régua"] = "K"
KEYS["Carimbo"] = "S"


def glyph(name):
    icon = QIcon()
    for state, col in [(QIcon.State.Off, "#dcdad5"), (QIcon.State.On, "#241a08")]:
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" stroke="{col}" fill="none" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round"/></svg>'
        pm = QPixmap(48, 48)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        QSvgRenderer(svg.encode()).render(p)
        p.end()
        icon.addPixmap(pm, QIcon.Mode.Normal, state)
    return icon


def iconbtn(name, fn, tip, size=33):
    b = btn("", fn, "glyph", tip)
    b.setAccessibleName(tip)
    b.setIcon(glyph(name))
    b.setIconSize(QSize(19, 19))
    b.setFixedSize(size, size)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return b


def selected(doc, region, mask):
    if mask is not None:
        return mask
    m = Image.new("L", doc.size)
    m.paste(255, region or (0, 0, *doc.size))
    return m


def doubled(a):
    """Dobra a pixel art mantendo a diagonal inteira, sem inventar cor (Scale2x)."""
    v = a.view(np.uint32)[..., 0]
    p = np.pad(v, 1, mode="edge")
    up, down, left, right = p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]
    out = np.repeat(np.repeat(v, 2, 0), 2, 1)
    free = (up != down) & (left != right)
    for (y, x), one, two in (((0, 0), up, left), ((0, 1), up, right), ((1, 0), down, left), ((1, 1), down, right)):
        out[y::2, x::2] = np.where(free & (one == two), one, v)
    return np.ascontiguousarray(out)[..., None].view(np.uint8)


def spun(patch, size, angle, smooth):
    """Muda o tamanho e gira numa conta só, a partir de uma cópia ampliada, para não borrar duas vezes."""
    import cv2

    w, h = patch.size
    c, s = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
    # Meia linha a mais ou a menos deslocaria o recorte, então a sobra tem a mesma paridade do tamanho.
    wide, tall = math.ceil(size[0] * c + size[1] * s) + 2, math.ceil(size[1] * c + size[0] * s) + 2
    wide, tall = wide + (wide - w) % 2, tall + (tall - h) % 2
    if wide * tall > 24_000_000:
        raise ValueError("Reduza a escala antes de girar.")
    a = np.asarray(patch.convert("RGBa") if smooth else patch)
    times = 1
    if not smooth:
        a = np.where(a[..., 3:] > 0, a, 0).astype(np.uint8)
        while times < 8 and a.size * 4 <= 64_000_000:
            a, times = doubled(np.ascontiguousarray(a)), times * 2
    # Cada pixel da saída é a média de vários pontos na arte suave, e um ponto só na pixel art.
    extra = (4 if wide * tall < 1_500_000 else 2 if wide * tall < 6_000_000 else 1) if smooth else 1
    kx, ky = size[0] / w / times * extra, size[1] / h / times * extra
    r = math.radians(angle)
    m = np.array([[math.cos(r) * kx, -math.sin(r) * ky, 0], [math.sin(r) * kx, math.cos(r) * ky, 0]])
    middle = np.array([a.shape[1] / 2 - 0.5, a.shape[0] / 2 - 0.5])
    m[:, 2] = np.array([wide * extra / 2 - 0.5, tall * extra / 2 - 0.5]) - m[:, :2] @ middle
    out = cv2.warpAffine(a, m, (wide * extra, tall * extra), flags=cv2.INTER_CUBIC if smooth else cv2.INTER_NEAREST)
    if not smooth:
        return Image.fromarray(out, "RGBA")
    if extra > 1:
        out = cv2.resize(out, (wide, tall), interpolation=cv2.INTER_AREA)
    out[..., :3] = np.minimum(out[..., :3], out[..., 3:])
    return Image.fromarray(out, "RGBa").convert("RGBA")


def transform(src, box, mask, dx, dy, scale=1, angle=0, smooth=False, flip=False):
    out = blank(src.size)
    if box:
        m = selected(src, box, mask)
        out = Image.composite(out, src, m)
        patch = Image.composite(src, blank(src.size), m).crop(box)
    else:
        box = src.getbbox()
        if not box:
            return src.copy()
        patch = src.crop(box)
    w, h = patch.size
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    check_size(size)
    if flip:
        patch = patch.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if angle % 90:
        patch = spun(patch, size, angle, smooth)
        angle = 0
    elif size != (w, h):
        patch = patch.resize(size, Image.Resampling.LANCZOS if smooth else Image.Resampling.NEAREST)
    if angle:
        # Só voltas de 90°, que não mexem em nenhum pixel.
        a = math.radians(angle)
        c, s = abs(math.cos(a)), abs(math.sin(a))
        if (size[0] * c + size[1] * s) * (size[1] * c + size[0] * s) > 24_000_000:
            raise ValueError("Reduza a escala antes de girar.")
        patch = patch.rotate(
            -angle,
            Image.Resampling.BICUBIC if smooth else Image.Resampling.NEAREST,
            expand=True,
        )
    out.alpha_composite(
        patch,
        (box[0] + dx + (w - patch.width) // 2, box[1] + dy + (h - patch.height) // 2),
    )
    return out


class ColorSurface(QWidget):
    """Saturação e luminosidade com faixa de matizes."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.hue = editor.color.hsvHue()
        self.moving_hue = False
        self.setFixedHeight(108)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip("Escolha o tom na faixa e arraste no quadrado para ajustar saturação e luminosidade.")

    def paintEvent(self, event):
        from PySide6.QtGui import QPainter, QLinearGradient, QPen, QColor

        p = QPainter(self)
        w = self.width() - 1
        c = self.editor.color
        if c.hsvHue() >= 0:
            self.hue = c.hsvHue()
        gradient = QLinearGradient(0, 0, w, 0)
        gradient.setColorAt(0, QColor("white"))
        gradient.setColorAt(1, QColor.fromHsv(self.hue, 255, 255))
        p.fillRect(0, 0, w + 1, 86, gradient)
        shade = QLinearGradient(0, 0, 0, 85)
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 255))
        p.fillRect(0, 0, w + 1, 86, shade)
        hue = QLinearGradient(0, 0, w, 0)
        for n in range(7):
            hue.setColorAt(n / 6, QColor.fromHsv(n * 60 % 360, 255, 255))
        p.fillRect(0, 92, w + 1, 15, hue)
        for col, width in [("#111111", 4), ("white", 2)]:
            p.setPen(QPen(QColor(col), width))
            p.drawEllipse(
                round(w * c.hsvSaturationF()) - 5,
                round(85 * (1 - c.valueF())) - 5,
                10,
                10,
            )
            p.drawRect(round(w * self.hue / 359) - 2, 93, 4, 12)
        p.end()

    def mousePressEvent(self, event):
        self.moving_hue = event.position().y() >= 89
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        from PySide6.QtGui import QColor

        x = max(0, min(1, event.position().x() / max(1, self.width() - 1)))
        v = 1 - max(0, min(1, event.position().y() / 85))
        if self.moving_hue:
            self.hue = round(x * 359)
            x = self.editor.color.hsvSaturationF()
            v = self.editor.color.valueF()
        self.editor.apply_color(QColor.fromHsv(self.hue, round(x * 255), round(v * 255)))
        self.update()


from savepoint.atelie.mesa import Workspace, Desk, Inspector


class Bench(Workspace):
    def controls(self, main, middle, export):
        self.pan = None
        self.space = False
        self.fit_mode = True
        self.doc = self.doc.clone()
        self.pages = [self.doc, *self.doc.boards]
        self.doc.boards = []
        self.sessions = {}
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.TextElideMode.ElideNone)
        self.tabs.setMinimumWidth(90)
        self.tabs.setToolTip("Clique duas vezes para renomear. A primeira prancheta é a capa da ficha.")
        self.tabs.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        for d in self.pages:
            self.tabs.addTab(d.board_name.replace("&", "&&"))
        self.tabs.currentChanged.connect(self.switch_board)
        self.tabs.tabBarDoubleClicked.connect(self.rename_board)
        self.panel_button = btn("Painéis", self.panels)
        self.anim_button = btn("Animação", self.show_time)
        self.anim_button.setCheckable(True)
        self.name.setMinimumWidth(60)
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.name.setToolTip("Nome do documento")
        self.back = iconbtn("Desfazer", self.undo, "Desfazer  Ctrl+Z")
        self.forward = iconbtn("Refazer", self.redo, "Refazer  Ctrl+Y")
        row = line(
            btn("‹ Biblioteca", self.reject),
            self.name,
            self.back,
            self.forward,
            self.anim_button,
            self.panel_button,
            export,
            btn("Salvar versão", self.save, "primary"),
        )
        row.setStretch(1, 1)
        main.addLayout(row)
        self.tool = combo(list(KEYS))
        self.tool.setCurrentText("Lápis")
        self.tool_name = text("Lápis", "section")
        self.tool_name.setMinimumWidth(85)
        self.width_spin = spin(1, 1, 300)
        self.width_spin.setSuffix(" px")
        self.opacity = spin(100, 1, 100)
        self.opacity.setSuffix("%")
        self.smooth = spin(0, 0, 95)
        self.smooth.setSuffix("%")
        self.smooth.setToolTip("Estabilizador do traço • 0 mantém a posição exata do mouse")
        self.filled = QCheckBox("Preencher")
        self.filled.setChecked(True)
        self.pick = btn("Cor", self.set_color)
        self.pick.setToolTip("Escolher tinta")
        self.color_update()
        self.grid = QCheckBox("Grade")
        self.grid.setToolTip("Grade adaptativa • Ctrl+G")
        self.bg = combo(["Xadrez", "Claro", "Escuro", "Verde"])
        self.bg.setToolTip("Fundo de visualização • não aparece na exportação")
        self.tolerance = spin(0, 0, 255)
        self.tol_label = text("Tolerância", "sub")
        self.options = [
            text("Tamanho", "sub"),
            self.width_spin,
            text("Tinta • opacidade", "sub"),
            self.opacity,
            text("Estabilizar", "sub"),
            self.smooth,
            self.filled,
        ]
        self.action_hint = btn("Transformar…", self.transform_dialog)
        self.clear_btn = btn("Desmarcar", self.clear_rect)
        self.turn = spin(0, -180, 180)
        self.turn.setSuffix("°")
        self.turn.setKeyboardTracking(False)
        self.turn.setToolTip("Gira o recorte ou o que o carimbo copia. No recorte, também dá para arrastar perto do canto")
        self.turn.valueChanged.connect(self.turn_changed)
        self.turn_label = text("Girar", "sub")
        items = [
            self.tool_name, self.pick, *self.options, self.turn_label, self.turn,
            self.tol_label, self.tolerance, self.action_hint, self.clear_btn,
        ]
        row = line(*items, None)
        # Altura fixa: trocar de ferramenta não pode empurrar a arte.
        row.addStrut(max(w.sizeHint().height() for w in items))
        main.addLayout(row)
        main.addLayout(middle, 1)
        rail = QFrame()
        rail.setObjectName("tools")
        tools = QGridLayout(rail)
        tools.setContentsMargins(5, 6, 5, 6)
        tools.setSpacing(4)
        self.buttons = {}
        for n, (name, seq) in enumerate(KEYS.items()):
            b = iconbtn(name, partial(self.choose_tool, name), f"{name}   ({seq})", 35)
            b.setCheckable(True)
            tools.addWidget(b, n // 2, n % 2)
            self.buttons[name] = b
        self.snap = iconbtn("Encaixe", self.toggle_snap, "Encaixar na grade • ajuste em Exibir", 35)
        self.snap.setCheckable(True)

        tools.addWidget(self.snap, 8, 0)
        tools.setRowStretch(9, 1)
        middle.addWidget(rail)
        center = QVBoxLayout()
        center.setSpacing(3)
        self.setup_files()
        center.addLayout(line(self.files, iconbtn("Nova", self.new_document, "Novo documento   Ctrl+N", 28)))
        self.board_label = text("", "muted")
        self.boards_row = line(
            btn("+ Prancheta", self.new_board),
            iconbtn("Excluir", self.remove_board, "Excluir prancheta ativa", 27),
            btn("Renomear", lambda: self.rename_board(self.tabs.currentIndex())),
            self.board_label,
            None,
        )
        center.addLayout(self.boards_row)
        middle.addLayout(center, 1)
        self.view = QScrollArea()
        self.view.setObjectName("board")
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stage = Desk(self)
        self.stage.setStyleSheet("background:#121215;")
        self.view.setWidget(self.stage)
        self.canvas.setParent(self.stage)
        self.canvas.show()
        center.addWidget(self.view, 1)
        self.grid.toggled.connect(self.grid_label)
        self.bg.currentIndexChanged.connect(lambda _: self.stage.update())
        self.bg.currentIndexChanged.connect(lambda _: self.canvas.update())
        self.tool.currentTextChanged.connect(self.update_tool)
        self.panel = QScrollArea()
        self.panel.setMinimumWidth(265)
        self.panel.setWidgetResizable(True)
        self.panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QFrame()
        host.setObjectName("tools")
        self.panel.setWidget(host)
        middle.addWidget(self.panel)
        side = QVBoxLayout(host)
        side.setContentsMargins(10, 10, 10, 10)
        side.addWidget(text("COR   /   PALETAS", "eyebrow"))
        self.surface = ColorSurface(self)
        side.addWidget(self.surface)
        self.side = side
        self.wheel = combo(["Roda livre", "Ctrl + roda", "Alt + roda"])
        self.wheel.setToolTip("Atalho para ampliar e reduzir")
        self.config = QSettings("Save Point Studio", "Atelie")
        from savepoint.atelie.grades import Grid

        self.pattern = Grid.read(self.config)
        self.wheel.setCurrentText(str(self.config.value("zoom", "Roda livre")))
        self.wheel.currentTextChanged.connect(lambda s: self.config.setValue("zoom", s))
        self.shortcuts = []
        self.tools_rail = rail

    def finish_ui(self, main):
        self.side.addWidget(text("CAMADAS", "eyebrow"))
        self.stack = QListWidget()
        self.stack.setMinimumHeight(105)
        self.stack.setIconSize(QSize(36, 36))
        self.stack.currentRowChanged.connect(self.select_layer)
        self.stack.itemChanged.connect(self.show_layer)
        self.stack.itemDoubleClicked.connect(self.rename)
        self.setup_alpha()
        self.side.addWidget(self.stack, 1)
        self.lockbtn = iconbtn("Bloquear", self.lock, "Bloquear ou desbloquear os pixels da camada", 28)
        self.lockbtn.setCheckable(True)
        self.side.addLayout(
            line(
                iconbtn("Nova", self.new_layer, "Nova camada vazia", 28),
                iconbtn("Importar", self.place, "Importar imagem em nova camada", 28),
                iconbtn("Duplicar", self.duplicate, "Duplicar camada", 28),
                self.lockbtn,
                iconbtn("Subir", partial(self.shift, 1), "Subir camada", 28),
                iconbtn("Descer", partial(self.shift, -1), "Descer camada", 28),
                iconbtn("Excluir", self.drop_layer, "Excluir camada", 28),
            )
        )
        self.side.addWidget(text("RECORTE E REPARO", "eyebrow"))
        self.side.addWidget(
            btn(
                "Remover fundo por cor…",
                partial(self.open_filter, 2),
                tip="Para fundo uniforme ligado às bordas",
            )
        )
        self.side.addWidget(
            btn("Recortar seleção…", self.cut_colors, tip="Tira a cor em volta do detalhe marcado, da borda para o meio, e deixa ele solto")
        )
        self.side.addWidget(
            btn("Recortar assunto com IA…", self.cutout, tip="Para um personagem ou objeto inteiro. Para detalhe pequeno, use Recortar seleção")
        )
        self.side.addWidget(btn("Inspecionar pontos e furos", self.review))
        self.side.addWidget(btn("Reparar seleção…", self.repair))
        # A largura das fontes pode variar entre plataformas e escalas.
        self.panel.setFixedWidth(max(305, self.panel.widget().minimumSizeHint().width() + 12))
        self.time_panel = QWidget()
        tl = QVBoxLayout(self.time_panel)
        tl.setContentsMargins(0, 2, 0, 2)
        tl.addLayout(
            line(
                self.play,
                self.position,
                self.ms,
                btn("Todos", self.all_times),
                self.onion,
                None,
                btn("+ Quadro", partial(self.insert_frame, False)),
                btn("Duplicar", partial(self.insert_frame, True)),
                iconbtn("Subir", partial(self.move_frame, -1), "Quadro anterior", 27),
                iconbtn("Descer", partial(self.move_frame, 1), "Quadro seguinte", 27),
                iconbtn("Excluir", self.drop_frame, "Excluir quadro", 27),
            )
        )
        tl.addWidget(self.strip)
        main.addWidget(self.time_panel)
        self.show_time(len(self.doc.frames) > 1)
        self.info = text("Espaço + arraste para navegar. Botão direito coleta cor.", "muted")
        self.info.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.coords = text("0 , 0 px", "sub")
        self.zoom_label = text("100%", "section")
        self.zoom_label.setMinimumWidth(51)
        self.statusrow = line(
            btn("−", lambda: self.zoom(0.8)),
            self.zoom_label,
            btn("+", lambda: self.zoom(1.25)),
            btn("Ajustar", self.fit),
            btn("1:1", lambda: self.set_scale(1)),
            self.wheel,
            self.grid,
            btn("Grade…", self.set_snap, tip="Tipo, estilo, cor, opacidade e encaixe"),
            self.bg,
            self.coords,
            self.info,
        )
        self.statusrow.setStretch(10, 1)
        main.addLayout(self.statusrow)
        self.menus(main)
        self.update_tool("Lápis")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        QApplication.instance().installEventFilter(self)

    def hideEvent(self, event):
        QApplication.instance().removeEventFilter(self)
        super().hideEvent(event)

    def menus(self, main):
        bar = QMenuBar(self)
        bar.setNativeMenuBar(False)
        main.setMenuBar(bar)

        def add(m, label, fn, key=None):
            act = m.addAction(label)
            act.triggered.connect(lambda checked=False: fn())
            if key:
                act.setShortcut(QKeySequence(key))
            return act

        m = bar.addMenu("Arquivo")
        add(m, "Novo documento…", self.new_document, "Ctrl+N")
        add(m, "Abrir imagem…", partial(self.new_document, True), "Ctrl+O")
        add(m, "Nova prancheta…", self.new_board, "Ctrl+Shift+N")
        add(
            m,
            "Renomear prancheta…",
            lambda: self.rename_board(self.tabs.currentIndex()),
        )
        add(m, "Excluir prancheta…", self.remove_board)
        m.addSeparator()
        add(m, "Salvar versão na biblioteca", self.save, "Ctrl+S")
        self.export_menu.setTitle("Exportar prancheta atual")
        m.addMenu(self.export_menu)
        from savepoint.integracoes.externo import open_copy,bring_back
        add(m,"Abrir cópia em editor externo…",lambda:open_copy(self))
        add(m,"Trazer cópia como camada…",lambda:bring_back(self))
        add(m, "Voltar à biblioteca", self.reject, "Ctrl+W")
        m = bar.addMenu("Editar")
        add(m, "Desfazer", self.undo, "Ctrl+Z")
        add(m, "Refazer", self.redo, "Ctrl+Y")
        add(m, "Copiar imagem ou seleção", self.copy_pixels, "Ctrl+C")
        add(m, "Colar como camada", self.paste_layer, "Ctrl+V")
        add(m, "Transformar camada ou seleção…", self.transform_dialog, "Ctrl+T")
        add(m, "Reparar área…", self.repair)
        m = bar.addMenu("Imagem")
        add(m, "Redimensionar prancheta…", self.resize_doc, "Ctrl+Alt+I")
        add(m, "Aparar transparência", self.trim)
        add(m, "Repetição de tile", self.tile_preview)
        add(m, "Comparar imagens", self.comparison)

        add(m, "Detectar pontos e furos", self.review)
        m = bar.addMenu("Camada")
        from savepoint.atelie.painel_partes import show_parts
        add(m, "Partes e blocos…", lambda:show_parts(self),"Ctrl+Alt+G")
        add(m, "Nova camada", self.new_layer, "Ctrl+Alt+N")
        add(m, "Importar imagem…", self.place, "Ctrl+Shift+O")
        add(m, "Duplicar camada", self.duplicate, "Ctrl+J")
        add(m, "Renomear…", lambda: self.rename(self.stack.currentItem()), "F2")
        add(m, "Bloquear ou desbloquear pixels", self.lock)
        add(m, "Excluir camada", self.drop_layer)
        m = bar.addMenu("Seleção")
        add(m, "Selecionar tudo", self.select_all, "Ctrl+A")
        add(m, "Desmarcar", self.clear_rect, "Ctrl+D")
        add(m, "Apagar na camada ativa…", partial(self.open_filter, 15), "Delete")
        m = bar.addMenu("Filtros")
        for title, ids in [
            ("Luz e cor", [7, 8, 9, 10, 3, 4, 5]),
            ("Pixel art e transparência", [0, 1, 6, 11]),
            ("Geometria", [12, 13, 14]),
            ("Detalhe", [16, 17]),
        ]:
            sub = m.addMenu(title)
            for i in ids:
                add(sub, self.filter.itemText(i) + "…", partial(self.open_filter, i))

        m = bar.addMenu("Exibir")
        add(m, "Ajustar à janela", self.fit, "Ctrl+0")
        add(m, "Tamanho real", lambda: self.set_scale(1), "Ctrl+1")
        add(m, "Aumentar zoom", lambda: self.zoom(1.25), "Ctrl++")
        add(m, "Diminuir zoom", lambda: self.zoom(0.8), "Ctrl+-")
        add(m, "Mostrar ou ocultar painel lateral", self.panels, "F4")
        grid_action = add(m, "Mostrar grade", self.grid.toggle, "Ctrl+G")
        grid_action.setCheckable(True)
        self.grid.toggled.connect(grid_action.setChecked)
        add(m, "Configurar grade e encaixe…", self.set_snap, "Ctrl+Shift+G")
        m = bar.addMenu("Animação")
        from savepoint.atelie.revisao import review
        add(m, "Comparar quadro e pedir correção…", lambda:review(self))
        add(m, "Mostrar ou ocultar linha do tempo", self.show_time, "F6")
        add(m, "Dividir folha de sprites…", self.split_sheet)
        add(m, "Verificar duração e falhas nos quadros…", self.diagnose)
        add(m, "Duplicar quadro", partial(self.insert_frame, True))
        from savepoint.animacao.intervalos import insert_middle
        add(m,"Criar intermediário até o próximo quadro…",lambda:insert_middle(self))
        add(m, "Reproduzir ou pausar", self.toggle)
        m = bar.addMenu("Ajuda")
        add(m, "Ferramentas e atalhos", self.help_keys, "F1")
        self.bar = bar

    def help_keys(self):
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.information(
            self,
            "Atalhos do ateliê",
            "   •   ".join(f"{k}  {v}" for k, v in KEYS.items())
            + "\n\nEspaço + arraste ou botão do meio move a vista. Escolha o modo da roda na barra inferior. Shift restringe linhas e formas. Botão direito coleta cor.\n\nNo carimbo (S), o botão direito marca de onde copiar. Pode ser de outro quadro.\n\nCtrl+T transforma a camada ou a seleção. Ctrl+D desmarca. F4 alterna painéis. F6 alterna animação.\n\nCtrl+N abre uma aba. Ctrl+Shift+N adiciona uma prancheta ao lado. Clique nela para editar. Ctrl+G alterna a grade. Ctrl+Shift+G configura tipo e encaixe. K mede distâncias. Salvar versão guarda o documento ativo. Exportar usa a prancheta ativa.",
        )

    def select_all(self):
        self.clear_rect()
        self.region = (0, 0, *self.doc.size)
        self.canvas.update()

    def copy_pixels(self):
        if self.name.hasSelectedText() and self.name.hasFocus():
            return self.name.copy()
        im = self.active()
        if self.mask is not None:
            im = Image.composite(im, blank(im.size), self.mask)
        QApplication.clipboard().setImage(qimage(im.crop(self.region) if self.region else im))
        self.notify("Pixels copiados da camada ativa")

    def panels(self):
        self.panel.setVisible(self.panel.isHidden())
        self.panel_button.setText("Painéis" if not self.panel.isHidden() else "Mostrar painel")

    def show_time(self, show=None):
        if show is None:
            show = self.time_panel.isHidden()
        if not show:
            self.stop()
        self.anim_button.setChecked(show)
        self.time_panel.setVisible(show)

    def choose_tool(self, name):
        self.setFocus()
        self.tool.setCurrentText(name)
        self.update_tool(name)
        if name == "Transformar":
            self.transform_dialog()

    def update_tool(self, name):
        self.tool_name.setText(name)
        for t, b in self.buttons.items():
            b.setChecked(t == name)
        shape = name in ("Retângulo", "Elipse")
        if name == "Carimbo" and self.width_spin.value() < 4 and max(self.doc.size) > 64:
            self.width_spin.setValue(max(6, max(self.doc.size) // 25))
        draw = name in ("Lápis", "Pincel", "Borracha", "Carimbo")
        for w in self.options[:2]:
            w.setVisible(draw or shape or name == "Linha")
        for w in self.options[2:4]:
            w.setVisible(name in ("Lápis", "Pincel", "Linha", "Balde") or shape)
        for w in self.options[4:6]:
            w.setVisible(draw)
        self.filled.setVisible(shape)
        self.turn.setVisible(name in ("Carimbo", "Mover", "Transformar"))
        self.turn_label.setVisible(self.turn.isVisibleTo(self))
        piece = self.canvas.floating if name in ("Mover", "Transformar") else None
        self.show_angle(piece[1].angle if piece else 0)
        self.tol_label.setVisible(name == "Balde")
        self.tolerance.setVisible(name == "Balde")
        self.canvas.measure = None
        self.action_hint.setVisible(name in ("Mover", "Transformar"))
        self.clear_btn.setVisible(name in ("Seleção", "Laço", "Mover", "Transformar"))
        self.cursor_update()
        self.canvas.update()
        self.notify(
            {
                "Régua": "Arraste para medir distância e ângulo sem pintar.",
                "Mover": "Arraste para mover. Puxe o canto para o tamanho. Do lado de fora do canto, gira. Ctrl+D solta.",
                "Pincel": "Pincel redondo • aumente a estabilização para suavizar o gesto.",
                "Carimbo": "Botão direito marca de onde copiar, em qualquer quadro. Depois pinte: sai com a mesma sombra e textura.",
                "Zoom": "Clique para ampliar. Alt + clique reduz.",
                "Mão": "Arraste para mover a vista.",
                "Laço": "Contorne a área que deseja editar. Ctrl+D desmarca.",
                "Linha": "Shift restringe a direção a passos de 45°.",
            }.get(name, "Espaço + arraste navega. Botão direito coleta cor.")
        )

    def show_angle(self, angle):
        self.turn.blockSignals(True)
        self.turn.setValue(round(angle))
        self.turn.blockSignals(False)

    def turn_changed(self, angle):
        if self.tool.currentText() == "Carimbo":
            return self.canvas.restamp()
        piece = self.canvas.piece()
        if piece is None or self.canvas.drag or not self.writable():
            return
        from dataclasses import replace

        self.remember()
        piece = replace(piece, angle=angle)
        self.frame().layers[self.layer] = piece.draw()
        self.clear_rect()
        self.canvas.keep(piece)
        self.refresh()

    def cursor_update(self):
        c = Qt.CursorShape
        self.canvas.setCursor(
            c.ClosedHandCursor
            if self.pan
            else c.OpenHandCursor
            if self.space or self.tool.currentText() == "Mão"
            else c.SizeAllCursor
            if self.tool.currentText() in ("Mover", "Transformar")
            else c.CrossCursor
        )

    def eventFilter(self, obj, event):
        typ = event.type()
        E = QEvent.Type
        if typ not in (
            E.KeyPress,
            E.KeyRelease,
            E.Wheel,
            E.MouseButtonPress,
            E.MouseButtonRelease,
            E.MouseMove,
            E.Resize,
            E.WindowDeactivate,
        ):
            return False
        if not self.isVisible() or not isinstance(obj, QWidget) or obj.window() != self:
            return False
        if typ == E.WindowDeactivate:
            self.space = False
            self.pan = None
            self.cursor_update()
            return False
        vp = self.view.viewport()
        if typ == E.Resize:
            if obj == vp:
                QTimer.singleShot(0, self.recenter)
            return False
        if typ in (E.KeyPress, E.KeyRelease):
            if event.key() == Qt.Key.Key_Space and typ == E.KeyRelease and not event.isAutoRepeat():
                self.space = False
                self.cursor_update()
                return False
            if typ == E.KeyRelease or isinstance(obj, (QLineEdit, QAbstractSpinBox)):
                return False
            if self.canvas.drag:
                return True
            if event.modifiers() == Qt.KeyboardModifier.NoModifier:
                if event.key() == Qt.Key.Key_Space:
                    self.space = True
                    self.cursor_update()
                    return True
                for name, key in KEYS.items():
                    if event.key() == ord(key):
                        if not event.isAutoRepeat():
                            self.choose_tool(name)
                        return True
                if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Minus, Qt.Key.Key_Equal):
                    self.zoom(0.8 if event.key() == Qt.Key.Key_Minus else 1.25)
                    return True
            return False
        if obj not in (self.canvas, vp, self.stage):
            return False
        p = event.globalPosition().toPoint()
        local = vp.mapFromGlobal(p)
        mod = Qt.KeyboardModifier
        if typ == E.Wheel:
            if self.canvas.drag:
                return True
            required = [None, mod.ControlModifier, mod.AltModifier][self.wheel.currentIndex()]
            if required and not event.modifiers() & required:
                self.view.verticalScrollBar().setValue(
                    self.view.verticalScrollBar().value() - event.angleDelta().y()
                )
            else:
                self.zoom(1.25 ** max(-4, min(4, event.angleDelta().y() / 120)), local)
            return True
        if typ == E.MouseButtonPress:
            self.setFocus()
            if event.button() == Qt.MouseButton.MiddleButton or (
                event.button() == Qt.MouseButton.LeftButton
                and (self.space or self.tool.currentText() == "Mão")
            ):
                self.fit_mode = False
                self.pan = (
                    p,
                    self.view.horizontalScrollBar().value(),
                    self.view.verticalScrollBar().value(),
                )
                self.cursor_update()
                return True
            if self.tool.currentText() == "Zoom":
                self.zoom(
                    0.8
                    if event.modifiers() & mod.AltModifier or event.button() == Qt.MouseButton.RightButton
                    else 1.25,
                    local,
                )
                return True
        if self.pan:
            start, x, y = self.pan
            self.view.horizontalScrollBar().setValue(x + start.x() - p.x())
            self.view.verticalScrollBar().setValue(y + start.y() - p.y())
            if typ == E.MouseButtonRelease:
                self.pan = None
                self.cursor_update()
            return True
        return False

    def recenter(self):
        if self.isVisible():
            if self.fit_mode:
                self.fit()
            else:
                self.set_scale(self.scale, keep=True)

    def set_scale(self, z, anchor=None, keep=False):
        vp = self.view.viewport()
        still = self.canvas.mapTo(vp, QPoint(0, 0))
        old = self.scale
        self.fit_mode = False
        if anchor is not None:
            pos = self.canvas.mapFrom(vp, anchor)
        self.scale = max(0.001, min(64, z, 40000 / max(self.doc.size)))
        self.stage.arrange()
        for i, bar in enumerate((self.view.horizontalScrollBar(), self.view.verticalScrollBar())):
            if keep:
                bar.setValue((self.canvas.x() - still.x(), self.canvas.y() - still.y())[i])
            elif anchor is None:
                bar.setValue(bar.maximum() // 2)
            else:
                n = (pos.x(), pos.y())[i]
                bar.setValue(
                    (self.canvas.x(), self.canvas.y())[i]
                    + round(n * self.scale / old)
                    - (anchor.x(), anchor.y())[i]
                )
        self.grid_label()
        self.zoom_label.setText(f"{self.scale * 100:.0f}%")
        self.canvas.update()

    def zoom(self, ratio, anchor=None):
        if anchor is None:
            anchor = self.view.viewport().rect().center()
        self.set_scale(self.scale * ratio, anchor)

    def fit(self):
        vp = self.view.viewport()
        self.stage.gap = max(7, min(32, int(vp.width() * 0.42 / max(1, len(self.pages) - 1))))
        self.set_scale(
            min(
                max(60, vp.width() - 40 - self.stage.gap * (len(self.pages) - 1))
                / sum(d.size[0] for d in self.pages),
                max(45, vp.height() - 66) / max(d.size[1] for d in self.pages),
                32,
            )
        )
        self.fit_mode = True

    def writable(self):
        if not self.doc.visible[self.layer] or self.doc.locked[self.layer]:
            self.notify("Exiba e desbloqueie a camada para editar.")
            return False
        return True

    def lock(self):
        self.remember()
        self.doc.locked[self.layer] = not self.doc.locked[self.layer]
        self.rebuild()

    def duplicate(self):
        idx = self.layer
        self.remember()
        self.doc.add_layer(self.doc.names[idx][:71] + " • cópia")
        self.doc.opacity[-1] = self.doc.opacity[idx]
        from dataclasses import replace
        import secrets
        for fr in self.doc.frames:
            fr.layers[-1] = fr.layers[idx].copy()
            ids={p.id:secrets.token_hex(8) for p in fr.parts if p.layer==idx}
            fr.parts+=tuple(replace(p,id=ids[p.id],parent=ids.get(p.parent,""),layer=len(fr.layers)-1) for p in fr.parts if p.layer==idx)
        self.layer = len(self.doc.names) - 1
        self.rebuild()

    def new_document(self, open_file=False):
        from savepoint.atelie.editor import new_piece

        if open_file:
            path, _ = QFileDialog.getOpenFileName(
                self, "Abrir imagem", "", "Imagem (*.png *.webp *.jpeg *.jpg)"
            )
            if not path:
                return
            d, title = Piece(decode(Path(path).read_bytes())), Path(path).stem
        else:
            result = new_piece(self)
            if not result:
                return
            d, title = result
        self.add_file(d, title)

    def new_board(self):
        from savepoint.atelie.editor import new_piece

        if len(self.pages) >= 16:
            return warn(self, "Limite de 16 pranchetas.")
        result = new_piece(self, True)
        if result:
            self.add_board(*result)

    def add_board(self, doc, title):
        if sum(p.cost() for p in self.pages) + doc.cost() > 48_000_000:
            raise ValueError("Documento acima de 48 megapixels.")
        doc.board_name = title.strip()[:80] or f"Prancheta {len(self.pages) + 1}"
        self.pages.append(doc)
        self.tabs.addTab(doc.board_name.replace("&", "&&"))
        self.tabs.setCurrentIndex(len(self.pages) - 1)
        self.fit()
        self.dirty = True

    def rename_board(self, i):
        if i < 0:
            return
        title, ok = QInputDialog.getText(self, "Prancheta", "Nome", text=self.pages[i].board_name)
        if ok and title.strip():
            self.pages[i].board_name = title.strip()[:80]
            self.tabs.setTabText(i, self.pages[i].board_name.replace("&", "&&"))
            self.stage.update()
            self.dirty = True

    def remove_board(self):
        if len(self.pages) < 2:
            return warn(self, "O documento precisa de uma prancheta.")
        i = self.tabs.currentIndex()
        if not confirm(
            self,
            "Excluir prancheta",
            "Excluir a prancheta atual? Essa operação não pode ser desfeita.",
        ):
            return
        self.tabs.setCurrentIndex(i - 1 if i else 1)
        self.tabs.blockSignals(True)
        self.tabs.removeTab(i)
        self.tabs.blockSignals(False)
        self.sessions.pop(self.pages.pop(i), None)
        self.stage.images.clear()
        self.fit()
        self.dirty = True

    def switch_board(self, i):
        if i < 0:
            return
        self.stop()
        self.sessions[self.doc] = (
            self.index,
            self.layer,
            self.undo_stack,
            self.redo_stack,
            self.base,
        )
        self.stage.images.clear()
        self.doc = self.pages[i]
        self.index, self.layer, self.undo_stack, self.redo_stack, self.base = self.sessions.pop(
            self.doc, (0, len(self.doc.names) - 1, [], [], self.doc.render())
        )
        self.clear_rect()
        self.rebuild()
        self.show_time(len(self.doc.frames) > 1)
        if self.fit_mode:
            self.fit()
        else:
            self.stage.arrange()

    def bundle(self):
        root = self.pages[0].clone()
        root.boards = self.pages[1:]
        return root

    def preview(self, title, fields, calculate, geometry=False, cut=False):
        self.stop()
        if not self.writable():
            return
        dlg = QDialog(self)
        dlg.setAttribute(
            Qt.WidgetAttribute.WA_DontShowOnScreen, self.testAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        )
        dlg.setWindowTitle(title)
        layout = QVBoxLayout(dlg)
        target = (
            ("Seleção" if self.region else "Camada")
            + "   •   "
            + self.doc.names[self.layer]
            + f"   /   Quadro {self.index + 1}"
        )
        layout.addWidget(text(target, "eyebrow"))
        pic = Inspector()
        dlg.resize(640, 530)
        layout.addWidget(pic, 1)
        layout.addLayout(pic.controls())
        check = QCheckBox("Ver original")
        solo = QCheckBox("Isolar camada")
        solo.setChecked(bool(cut))
        label_mode = QCheckBox("Realçar alterações")
        layout.addLayout(line(check, solo, label_mode, None))

        label = text("", "muted", True)
        label.setMinimumWidth(430)
        timer = QTimer(dlg)
        timer.setSingleShot(True)
        ok = btn("Aplicar", dlg.accept, "primary")

        def update():
            try:
                result = calculate()
                dlg.result_image = result
                tmp = self.doc.clone()
                if not check.isChecked():
                    tmp.frames[self.index].layers[self.layer] = result
                from PIL import ImageChops

                src = self.active()
                compare_to = tmp.frames[self.index].layers[self.layer]
                im = compare_to if solo.isChecked() else tmp.render(self.index)
                diff = ImageChops.difference(src, result)
                bounds = diff.getbbox(alpha_only=False)
                if label_mode.isChecked() and not check.isChecked():
                    from functools import reduce

                    mask = reduce(ImageChops.lighter, diff.split()).point(lambda x: 200 if x else 0)
                    im = Image.composite(Image.new("RGBA", im.size, "#ff7451"), im, mask)
                pic.put(im)
                hint = (
                    "Áreas fora da prancheta serão cortadas ao aplicar."
                    if geometry
                    else "Aumente até sumir a cor em volta. Se comer o desenho, diminua."
                    if cut == "solto"
                    else "Confira o contorno. Aplicar cria outra camada e oculta a original."
                    if cut
                    else self.filter_tip.text()
                )
                if not bounds:
                    hint = "Nenhum pixel mudou nesta camada. " + hint
                elif not solo.isChecked() and not check.isChecked() and len(tmp.names) > 1:
                    hint += " Se não enxergar a mudança, use Isolar camada."
                label.setText(hint)
                ok.setEnabled(not check.isChecked() and bool(bounds))
            except Exception as err:
                label.setText(str(err))
                ok.setEnabled(False)

        timer.timeout.connect(update)

        def later(*_):
            ok.setEnabled(False)
            timer.start(90)

        for name, w in fields:
            if isinstance(w, QAbstractSpinBox):
                from PySide6.QtWidgets import QSlider

                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(w.minimum(), w.maximum())
                slider.setValue(w.value())
                slider.valueChanged.connect(w.setValue)
                w.valueChanged.connect(slider.setValue)
                w.setKeyboardTracking(False)
                w.setMinimumWidth(98)
                w.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.PlusMinus)
                layout.addLayout(line(text(name), slider, w))
            else:
                layout.addLayout(line(text(name), w))
            sig = (
                w.toggled
                if isinstance(w, QCheckBox)
                else w.currentIndexChanged
                if isinstance(w, QComboBox)
                else w.valueChanged
            )
            sig.connect(later)
        check.toggled.connect(update)
        solo.toggled.connect(update)
        label_mode.toggled.connect(update)
        layout.addWidget(label)
        layout.addLayout(line(None, btn("Cancelar", dlg.reject), ok))
        update()
        done = bool(dlg.exec() and ok.isEnabled())
        if done:
            if cut == "solto":
                self.loose_cutout(dlg.result_image)
                return dlg.deleteLater()
            if cut:
                self.insert_cutout(dlg.result_image)
            else:
                self.remember()
                self.frame().layers[self.layer] = dlg.result_image
            if geometry:
                self.clear_rect()
            self.refresh()
            self.notify(title + "   •   Ctrl+Z desfaz")
        timer.stop()
        dlg.deleteLater()
        return done

    def transform_dialog(self):
        if not self.writable():
            return
        piece = self.canvas.piece()
        if piece is None:
            return self.notify("A camada selecionada está vazia.")
        from dataclasses import replace

        # Os limites acompanham a arte. Com faixa enorme, um toque no controle joga o recorte para fora.
        w, h = self.doc.size
        x, y = spin(piece.x, min(-w, piece.x), max(w, piece.x)), spin(piece.y, min(-h, piece.y), max(h, piece.y))
        percent = max(1, round(piece.scale * 100))
        size = spin(percent, min(10, percent), max(400, percent))
        angle = spin(piece.angle, -180, 180)
        alg = combo(["Pixels inteiros • pixel art", "Suave • arte pintada"])
        alg.setCurrentIndex(int(piece.smooth))
        flip = QCheckBox("Espelhar na horizontal")
        flip.setChecked(piece.flip)

        def now():
            return replace(
                piece, x=x.value(), y=y.value(), angle=angle.value(), smooth=bool(alg.currentIndex()), flip=flip.isChecked(),
                scale=piece.scale if size.value() == percent else size.value() / 100,
            )

        if self.preview(
            "Transformar",
            [
                ("Deslocamento X (px)", x),
                ("Deslocamento Y (px)", y),
                ("Escala proporcional (%)", size),
                ("Rotação (°)", angle),
                ("Acabamento", alg),
                ("", flip),
            ],
            lambda: now().draw(),
            True,
        ):
            # Continua solto e guardando o recorte original: abrir de novo não gira em cima do já girado.
            self.canvas.keep(now())
            self.canvas.update()

    def open_filter(self, i):
        self.filter.setCurrentIndex(i)
        self.apply_filter()

    def apply_filter(self):
        i = self.filter.currentIndex()
        if i == 3 and not self.sample:
            return warn(
                self,
                "Colete a cor original com o botão direito e escolha a nova tinta.",
            )
        value = spin(self.amount.value(), self.amount.minimum(), self.amount.maximum())
        sample = QColor(self.sample).getRgb() if i == 3 else None

        def calculate():
            src = self.active()
            if i < 16:
                out = filtered(
                    src,
                    self.filter.currentText(),
                    self.region,
                    value.value(),
                    self.color.name(),
                    sample,
                    self.palettes[self.palette.currentIndex()],
                )
            else:
                fx = (
                    ImageFilter.GaussianBlur(value.value() / 10)
                    if i == 16
                    else ImageFilter.UnsharpMask(2, value.value(), 2)
                )
                out = src.filter(fx)
                if i == 17:
                    out.putalpha(src.getchannel("A"))
                if self.region:
                    out = Image.composite(out, src, selected(self.doc, self.region, self.mask))
            if self.mask is not None:
                out = Image.composite(out, src, self.mask)
            return out

        names = {
            2: "Tolerância",
            3: "Tolerância",
            4: "Máximo de cores",
            6: "Limiar de transparência",
            16: "Raio em décimos de pixel",
        }
        if i in (7, 8, 9, 17):
            value.setSuffix(" %")
        self.preview(
            self.filter.currentText(),
            [(names.get(i, self.filter.currentText()), value)] if self.has_amount else [],
            calculate,
        )

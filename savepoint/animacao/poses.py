"""Guias articulados de referência e preparação local de poses aprovadas."""

import json
from pathlib import Path
import tempfile
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QWidget,
    QFileDialog,
    QCheckBox,
    QListWidget,
    QAbstractItemView,
    QApplication,
    QPlainTextEdit,
)
from PySide6.QtGui import QPainter, QColor, QPixmap
from PySide6.QtCore import Qt, QPointF, QTimer
from PIL import Image
from savepoint.atelie.arte import decode
from savepoint.widgets import Empty, thumb as thumb_icon, confirm, btn, combo, line, safe, text, warn, spin

from PySide6.QtWidgets import (
    QHBoxLayout,
    QGridLayout,
    QListWidgetItem,
    QListView,
    QMessageBox,
    QSizePolicy,
)
from PySide6.QtCore import QSize, Signal, QBuffer, QIODevice
from PySide6.QtGui import QIcon, QShortcut, QKeySequence
from savepoint.animacao.gestos import GROUPS
from savepoint.animacao.modelo_pose import PROPS, JOINTS, render, picture, read_pose, DARK
from dataclasses import replace


class Guide(QWidget):
    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.pose = GROUPS["Andar"][0]
        self.drag = None
        self.hover = -1
        self.controls = True
        self.setMinimumSize(295, 215)
        self.setMouseTracking(True)

    def space(self):
        k = min(self.width(), self.height()) / 480
        return k, (self.width() - 480 * k) / 2, (self.height() - 480 * k) / 2

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.fillRect(self.rect(), QColor(DARK))
            k, x, y = self.space()
            p.translate(x, y)
            p.scale(k, k)
            render(p, self.pose, self.controls, self.hover, self.controls)
        finally:
            p.end()

    def location(self, e):
        k, x, y = self.space()
        return (e.position() - QPointF(x, y)) / k

    def hit(self, e):
        if not self.controls:
            return -1
        pos = self.location(e)
        points = self.pose.points[: 11 if self.pose.prop == "Sem objeto" else 12]
        dist, i = min(((pos - QPointF(*v)).manhattanLength(), i) for i, v in enumerate(points))
        return i if dist < 24 else -1

    def mousePressEvent(self, e):
        i = self.hit(e)
        if i >= 0 and e.button() == Qt.MouseButton.LeftButton:
            self.drag = i
            self.changed.emit()

    def mouseMoveEvent(self, e):
        if self.drag is not None:
            pos = self.location(e)
            points = list(self.pose.points)
            points[self.drag] = tuple(min(468, max(12, round(v))) for v in (pos.x(), pos.y()))
            self.pose = replace(self.pose, points=tuple(points))
        else:
            self.hover = self.hit(e)
            self.setToolTip(JOINTS[self.hover] if self.hover >= 0 else "")
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self.hover >= 0 else Qt.CursorShape.ArrowCursor
            )
        self.update()

    def mouseReleaseEvent(self, e):
        self.drag = None


def gallery(size, horizontal=False):
    view = QListWidget()
    view.setViewMode(QListView.ViewMode.IconMode)
    view.setMovement(QListView.Movement.Static)
    view.setResizeMode(QListView.ResizeMode.Adjust)
    view.setIconSize(QSize(size, size))
    view.setGridSize(QSize(size + 28, size + 32))
    view.setWrapping(not horizontal)
    view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.setStyleSheet(
        "QListWidget{background:#1b1d20;border:0;border-radius:8px;padding:3px} QListWidget::item{background:#282a2f;color:#eeece7;border:1px solid #3a3e45;border-radius:7px;margin:3px;font-size:12px} QListWidget::item:hover{background:#383c43;} QListWidget::item:selected{background:#443b2a;border:1px solid #f2b84b;color:#ffe0a6;}"
    )
    return view


def tile(pose, label):
    item = QListWidgetItem(QIcon(picture(pose, 240)), label)
    item.setToolTip(safe(pose.name))
    return item


class PoseDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Guias 2D antigas")
        self.setStyleSheet(
            "QWidget#gallerySide {background:transparent} QDialog > QPushButton {padding:7px 10px}"
        )
        self.resize(1090, min(820, self.screen().availableGeometry().height() - 55))
        self.saved = []
        self.undo = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.next_pose)
        self.board = Guide(self)
        self.board.changed.connect(self.remember)
        self.group = "Andar"
        self.buttons = {}
        l = QVBoxLayout(self)
        l.setContentsMargins(16, 14, 16, 14)
        top = QHBoxLayout()
        top.setSpacing(16)
        l.addLayout(top, 1)
        side = QWidget()
        side.setObjectName("gallerySide")
        side.setFixedWidth(300)
        left = QVBoxLayout(side)
        left.setContentsMargins(0, 0, 0, 0)
        top.addWidget(side)
        left.addWidget(text("Biblioteca de poses", "headline"))
        choices = QGridLayout()
        choices.setSpacing(4)
        for i, key in enumerate(GROUPS):
            button = btn(key, lambda k=key: self.browse(k))
            button.setCheckable(True)
            button.setStyleSheet(
                "QPushButton{padding:6px 2px;font-size:12px} QPushButton:checked{background:#f2b84b;color:#241a08;border-color:#f2b84b;font-weight:bold}"
            )
            self.buttons[key] = button
            choices.addWidget(button, i // 3, i % 3)
        left.addLayout(choices)
        self.count = text("", "eyebrow")
        left.addWidget(self.count)
        self.library = gallery(107)
        self.library.itemClicked.connect(lambda it: self.choose(self.library.row(it)))
        self.library.currentRowChanged.connect(lambda i: self.choose(i) if i >= 0 else None)
        left.addWidget(self.library, 1)
        self.use = btn("Usar sequência inteira", self.whole)
        left.addWidget(self.use)
        right = QVBoxLayout()
        top.addLayout(right, 1)
        self.title = text("", "headline")
        self.title.setMinimumWidth(122)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.props = combo(PROPS)
        self.props.currentTextChanged.connect(self.prop)
        right.addLayout(
            line(self.title, None, text("Objeto"), self.props, btn("Espelhar", self.flip))
        )
        self.dots = QCheckBox("Articulações")
        self.dots.setChecked(True)
        self.dots.toggled.connect(self.handles)
        right.addLayout(
            line(
                self.dots,
                btn("Estudos", self.studies),
                None,
                btn("Desfazer", self.back),
                btn("Restaurar", self.reset),
            )
        )
        QShortcut(QKeySequence.StandardKey.Undo, self, activated=self.back)
        right.addWidget(self.board, 1)
        near = text("●  Lado próximo")
        near.setStyleSheet("color:#ffb680")
        far = text("●  Lado distante")
        far.setStyleSheet("color:#8cb4ff")
        right.addLayout(line(near, far, None, text("Arraste os pontos para ajustar", "muted")))
        self.overwrite = btn(
            "Substituir", self.replace, tip="Substituir o quadro selecionado pela pose atual"
        )
        right.addLayout(
            line(
                btn("Salvar PNG", self.single),
                btn("Usar como referência", self.reference),
                None,
                self.overwrite,
                btn("+ Adicionar", self.add_pose, "primary"),
            )
        )
        self.caption = text("", "eyebrow")
        self.delay = spin(160, 40, 2000)
        self.delay.setSuffix(" ms")
        self.delay.valueChanged.connect(self.retime)
        self.delay.setToolTip("Duração desta pose em milissegundos")
        self.play = btn("▶ Reproduzir", self.toggle)
        l.addLayout(
            line(
                self.caption,
                None,
                btn("←", lambda: self.move(-1), tip="Mover para antes"),
                btn("→", lambda: self.move(1), tip="Mover para depois"),
                btn("Remover", self.remove),
                self.delay,
                self.play,
            )
        )
        self.listing = gallery(62, True)
        self.listing.setFixedHeight(116)
        self.listing.currentRowChanged.connect(self.recall)
        self.listing.itemClicked.connect(lambda it: self.recall(self.listing.row(it)))
        self.empty = text(
            "Escolha uma pose e clique em + Adicionar ou carregue uma sequência completa.",
            "muted",
            True,
        )
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setStyleSheet(
            "background:#1b1d20;border:1px dashed #5b606a;border-radius:8px;padding:14px"
        )
        l.addWidget(self.listing)
        l.addWidget(self.empty)
        l.addLayout(
            line(
                btn("Abrir sequência", self.load),
                None,
                btn("Exportar sequência • PNG + JSON", self.export),
            )
        )
        self.browse(self.group)
        self.refresh()

    def studies(self):
        from savepoint.biblioteca.memoria import search_key
        import re

        self.stop()
        lib = getattr(self.parent(), "lib", None)
        if not lib:
            return
        action = self.group
        main = {
            "Andar": "Caminhada lateral",
            "Correr": "Corrida e voo",
            "Pular": "Salto e aterrissagem",
            "Repouso": "Espera e respiração",
            "Defender": "Apoios e equilíbrio",
            "Esquivar": "Inclinação e peso",
            "Magia": "Poses que contam a ação",
        }.get(action, "Golpe com peso")
        titles = [main, "Pé no chão", "Linha de ação", "Apoios e equilíbrio"]
        if action in ("Andar", "Correr", "Pular", "Chutar"):
            titles.extend(["Joelho dobrado", "Ciclo sem tranco"])
        if action == "Arremessar":
            titles = ["Poses que contam a ação", "Ombro elevado", "Pegada e soltura", *titles[1:]]
        if action in ("Espada", "Lança", "Magia"):
            titles.extend(["Mão segurando ferramenta", "Ombro elevado"])
        notes = {g["title"]: g["notes"] for g in lib.topics}
        chunks = [f"{t}\n{notes[t]}" for t in dict.fromkeys(titles) if t in notes]
        terms = {
            "Andar": ["andar", "caminhada"],
            "Correr": ["correr", "corrida"],
            "Pular": ["pular", "salto"],
            "Repouso": ["parado", "respiracao"],
            "Magia": ["magia", "conjurar"],
            "Defender": ["defesa", "defender"],
            "Esquivar": ["esquiva"],
            "Arremessar": ["arremesso", "lancar"],
        }.get(action, ["atacar", "golpe", "ataque", search_key(action)])
        personal = []
        for item in lib.items(0):
            if item["purpose"] != "Estudo" or item["state"] == "Recusado":
                continue
            for part in re.split(r"(?m)(?=^#{2,4} )", item["notes"]):
                if not part.strip():
                    continue
                heading = search_key(
                    part.splitlines()[0] if part.startswith("#") else item["title"]
                )
                if set(terms) & set(re.findall("[a-z]+", heading)):
                    personal.append(item["title"] + "\n" + part.strip())
        d = QDialog(self)
        d.setWindowTitle("Estudos para conferir • " + action)
        d.resize(610, 510)
        l = QVBoxLayout(d)
        l.addWidget(text("Conferência manual   /   " + action, "headline"))
        l.addWidget(
            text(
                "Sugestões locais. Os textos não alteram as poses e não acompanham os PNGs.",
                "muted",
                True,
            )
        )
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setPlainText(
            "ESTUDOS UNIVERSAIS\n\n"
            + "\n\n".join(chunks)
            + "\n\nMINHA BIBLIOTECA\n\n"
            + ("\n\n".join(personal) or "Nenhuma seção com essa ação no título.")
        )
        l.addWidget(view)
        l.addWidget(btn("Voltar às poses", d.accept))
        d.exec()

    def retime(self, value):
        self.stop()
        before = self.board.pose
        self.board.pose = replace(before, ms=value)
        i = self.listing.currentRow()
        if i >= 0 and self.saved[i] == before:
            self.saved[i] = self.board.pose

    def handles(self, *unused):
        self.board.controls = self.dots.isChecked() and not self.timer.isActive()
        self.board.update()

    def set_pose(self, pose, original=True):
        if original:
            self.original = pose
            self.undo.clear()
        self.board.pose = pose
        self.delay.blockSignals(True)
        self.delay.setValue(pose.ms)
        self.delay.blockSignals(False)
        self.title.setText(pose.name)
        self.title.setToolTip(safe(pose.name))
        self.props.blockSignals(True)
        self.props.setCurrentText(pose.prop)
        self.props.blockSignals(False)
        self.board.update()

    def remember(self):
        self.stop()
        self.undo = self.undo[-29:] + [self.board.pose]

    def back(self):
        if self.undo:
            self.set_pose(self.undo.pop(), False)

    def reset(self):
        self.remember()
        self.set_pose(self.original, False)

    def prop(self, value):
        self.remember()
        self.set_pose(replace(self.board.pose, prop=value), False)

    def flip(self):
        self.remember()
        self.set_pose(self.board.pose.mirror(), False)

    def browse(self, key):
        self.stop()
        self.group = key
        for name, b in self.buttons.items():
            b.setChecked(name == key)
        poses = GROUPS[key]
        self.library.clear()
        for pose in poses:
            self.library.addItem(tile(pose, pose.name))
        self.count.setText(f"{key}: {len(poses)} fases")
        self.use.setText(f"Usar sequência inteira  •  {len(poses)} poses")
        self.library.setCurrentRow(0)
        self.choose(0)

    def choose(self, i):
        self.stop()
        self.set_pose(GROUPS[self.group][i])

    def preset(self, key):
        for group, poses in GROUPS.items():
            for i, p in enumerate(poses):
                if p.name == key:
                    self.browse(group)
                    self.library.setCurrentRow(i)
                    self.choose(i)
                    return

    def whole(self):
        self.stop()
        poses = GROUPS[self.group]
        if len(poses) + len(self.saved) > 24:
            return warn(
                self, "Máximo de 24 poses. Remova algumas antes de adicionar esta sequência."
            )
        start = len(self.saved)
        self.saved.extend([p.mirror() for p in poses] if self.board.pose.direction == -1 else poses)
        self.refresh(start)

    def refresh(self, i=0):
        self.listing.blockSignals(True)
        self.listing.clear()
        for n, pose in enumerate(self.saved):
            self.listing.addItem(tile(pose, f"{n + 1:02}"))
        self.listing.setCurrentRow(i)
        self.listing.blockSignals(False)
        self.caption.setText(f"Sequência: {len(self.saved)} de 24")
        self.empty.setVisible(not self.saved)
        self.listing.setVisible(bool(self.saved))
        self.overwrite.setEnabled(bool(self.saved))
        self.play.setEnabled(len(self.saved) > 1)
        self.recall(i)

    def add_pose(self):
        self.stop()
        if len(self.saved) >= 24:
            return warn(self, "Máximo de 24 poses.")
        self.saved.append(self.board.pose)
        self.refresh(len(self.saved) - 1)

    def replace(self):
        self.stop()
        i = self.listing.currentRow()
        if i >= 0:
            self.saved[i] = self.board.pose
            self.refresh(i)

    def move(self, delta):
        self.stop()
        i = self.listing.currentRow()
        if i >= 0 and 0 <= i + delta < len(self.saved):
            self.saved.insert(i + delta, self.saved.pop(i))
            self.refresh(i + delta)

    def remove(self):
        self.stop()
        i = self.listing.currentRow()
        if i >= 0:
            self.saved.pop(i)
            self.refresh(min(i, len(self.saved) - 1))

    def recall(self, i):
        if 0 <= i < len(self.saved):
            pose = self.saved[i]
            items = GROUPS[self.group]
            self.library.blockSignals(True)
            self.library.setCurrentRow(items.index(pose) if pose in items else -1)
            self.library.blockSignals(False)
            self.set_pose(pose)

    def stop(self):
        self.timer.stop()
        self.play.setText("▶ Reproduzir")
        self.handles()

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        elif len(self.saved) > 1:
            self.listing.setCurrentRow(0)
            self.recall(0)
            self.play.setText("Ⅱ Pausar")
            self.timer.start(self.delay.value())
            self.handles()

    def next_pose(self):
        if self.saved:
            self.listing.setCurrentRow((1 + self.listing.currentRow()) % len(self.saved))
            if self.timer.isActive():
                self.timer.setInterval(self.delay.value())

    def single(self):
        self.stop()
        path = QFileDialog.getSaveFileName(self, "Salvar guia atual", "guia.png", "PNG (*.png)")[0]
        if path and (
            Path(path).suffix.lower() != ".png" or not picture(self.board.pose).save(path, "PNG")
        ):
            warn(self, "Escolha um destino PNG válido.")

    def reference(self):
        self.stop()
        parent = self.parent()
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if not picture(self.board.pose).save(buf, "PNG"):
            return warn(self, "Não foi possível preparar a referência.")
        parent.review_images([("Pose • " + self.board.pose.name, bytes(buf.data()))])

    def load(self):
        self.stop()
        name = QFileDialog.getOpenFileName(self, "Abrir guias", "", "Guias (*.json)")[0]
        if not name:
            return
        try:
            if Path(name).stat().st_size > 50000:
                raise ValueError
            data = json.loads(Path(name).read_text("utf8"))
            if (
                not 1 <= len(data["poses"]) <= 24
                or type(data["ms"]) is not int
                or not 40 <= data["ms"] <= 2000
                or type(data["arma"]) is not bool
            ):
                raise ValueError
            details = data.get("detalhes", [{} for _ in data["poses"]])
            poses = [
                replace(
                    read_pose(
                        pts,
                        d.get("nome", f"Pose {i + 1}"),
                        d.get("objeto", "Eixo" if data["arma"] else "Sem objeto"),
                        d.get("direcao", 1),
                    ),
                    ms=d.get("ms", data["ms"]),
                )
                for i, (pts, d) in enumerate(zip(data["poses"], details, strict=True))
            ]
            if any(type(p.ms) is not int or not 40 <= p.ms <= 2000 for p in poses):
                raise ValueError
        except Exception:
            return warn(self, "Arquivo de guias inválido.")
        if self.saved and not confirm(self, "Abrir guias", "Substituir a sequência atual?"):
            return
        self.saved = poses
        self.refresh()

    def export(self):
        self.stop()
        if not self.saved:
            return warn(self, "Adicione uma pose ou use Salvar PNG para guardar o guia atual.")
        base = QFileDialog.getExistingDirectory(self, "Destino da sequência")
        if not base:
            return
        try:
            folder = Path(tempfile.mkdtemp(prefix="Guias-", dir=base))
            data = dict(
                poses=[p.points for p in self.saved],
                arma=any(p.prop != "Sem objeto" for p in self.saved),
                ms=self.delay.value(),
                detalhes=[
                    dict(nome=p.name, objeto=p.prop, direcao=p.direction, ms=p.ms)
                    for p in self.saved
                ],
            )
            (folder / "poses.json").write_text(json.dumps(data, ensure_ascii=False), "utf8")
            for n, pose in enumerate(self.saved):
                if not picture(pose).save(str(folder / f"guia-{n + 1:02}.png")):
                    raise OSError("Falha ao gravar guia.")
            QMessageBox.information(self, "Guias guardados", str(folder))
        except Exception as e:
            warn(self, e)


def prepare_images(parent):
    scope = parent.scope
    approved = [it for it in parent.lib.items(scope) if it["state"] == "Aprovado" and it["thumb"]]
    if len(approved) < 2:
        return warn(parent, "Abra uma biblioteca ou projeto com pelo menos duas imagens aprovadas.")
    d = QDialog(parent)
    d.resize(800,min(805,d.screen().availableGeometry().height()-65))
    d.setWindowTitle("Preparar poses")
    l = QVBoxLayout(d)
    l.addWidget(
        text(
            "Dê dois cliques nas poses aprovadas, na ordem desejada. Repita a primeira para fechar um ciclo.",
            "muted",
            True,
        )
    )
    items = QListWidget()
    from PySide6.QtWidgets import QListWidgetItem
    from PySide6.QtGui import QIcon

    for it in approved:
        pm = QPixmap()
        pm.loadFromData(it["thumb"])
        items.addItem(QListWidgetItem(thumb_icon(pm), it["title"]))
    order = QListWidget()
    order.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
    from savepoint.animacao.celulas_pose import cell,choose
    from savepoint.widgets import qimage
    crop_role=int(Qt.ItemDataRole.UserRole)+1
    items.setIconSize(QSize(58,48))
    order.setIconSize(QSize(58,48))
    def insert(it,force=False):
        if not it:return warn(d,"Selecione a imagem na lista de aprovadas.")
        if order.count()>=12:return warn(d,"Use até doze poses.")
        source=approved[it.data(Qt.ItemDataRole.UserRole)]
        im=decode(parent.lib.original(source["id"]))
        choice=choose(d,im,force)
        if choice is None:return
        item=it.clone()
        item.setData(crop_role,list(choice))
        if choice[0]*choice[1]>1:
            thumb=cell(im,*choice)
            thumb.thumbnail((96,96))
            item.setIcon(QIcon(QPixmap.fromImage(qimage(thumb))))
            item.setText(f"{it.text()} • quadro {choice[2]+1}")
        order.addItem(item)
    items.itemDoubleClicked.connect(insert)
    for i in range(items.count()):
        items.item(i).setData(Qt.ItemDataRole.UserRole, i)
    l.addWidget(items)
    l.addLayout(line(text("Sequência: arraste para mudar a ordem", "eyebrow"),None,btn("Adicionar",lambda:insert(items.currentItem())),btn("Escolher na folha…",lambda:insert(items.currentItem(),True))))
    l.addWidget(order)
    Empty(order, "Dê dois cliques numa arte acima para colocar aqui.")
    bg = combo(["Verde", "Azul"])
    size = combo(["1920 × 1080", "1280 × 720"])
    match_height=QCheckBox("Igualar alturas")
    match_height.setToolTip("Reduz as poses maiores à altura da menor. Desative para saltos e agachamentos.")
    l.addLayout(line(btn("Remover", lambda: order.takeItem(order.currentRow())),match_height, None, bg, size))
    from savepoint.animacao.transicao import describe, save_text, details
    from PySide6.QtWidgets import QLineEdit, QComboBox
    action = QLineEdit()
    action.setPlaceholderText("Ação opcional • deixe em branco para usar os pedidos das fichas")
    l.addWidget(action)
    segment = QComboBox()
    prompt = QPlainTextEdit()
    prompt.setMinimumHeight(145)
    prompt.setPlaceholderText("Adicione duas imagens para ver a descrição do movimento.")
    hint = text("", "muted", True)
    edits = {}
    def cards():
        return [dict(approved[order.item(j).data(Qt.ItemDataRole.UserRole)],title=order.item(j).text()) for j in range(order.count())]
    def key(j):
        return (tuple((c["id"],c["title"]) for c in cards()), j, bg.currentText(), action.text().strip())
    def show_segment(*args):
        j=segment.currentIndex()
        images=cards()
        prompt.blockSignals(True)
        prompt.setEnabled(j>=0)
        if j>=0:
            prompt.setPlainText(edits.get(key(j),describe(images,j,bg.currentText(),action.text())))
            if key(j) in edits: source="Texto editado para este trecho"
            elif action.text().strip(): source="Ação informada por você"
            elif any(details(c)[0] for c in images): source="Descrição local baseada nas fichas. Confira as fases."
            else: source="Só há títulos. Escreva a ação acima para detalhar o movimento."
            hint.setText(source+" • Sem análise visual automática.")
        else:
            prompt.clear()
            hint.setText("Escolha início e fim na lista acima.")
        prompt.blockSignals(False)
    def rebuild(*args):
        j=max(0,segment.currentIndex())
        segment.blockSignals(True)
        segment.clear()
        images=cards()
        for n,(a,b) in enumerate(zip(images,images[1:])):
            segment.addItem(f"{n+1:02}  {a['title'][:28]}  →  {n+2:02}  {b['title'][:28]}")
        segment.setCurrentIndex(min(j,segment.count()-1))
        segment.blockSignals(False)
        show_segment()
    def reset_text():
        k=key(segment.currentIndex())
        if k in edits and confirm(d,"Restaurar descrição","Substituir a edição deste trecho?"):
            edits.pop(k)
            show_segment()
    def edited():
        edits[key(segment.currentIndex())]=prompt.toPlainText()
        hint.setText("Edição manual salva para este trecho, ordem, ação e fundo.")
    prompt.textChanged.connect(edited)
    segment.currentIndexChanged.connect(show_segment)
    action.textChanged.connect(show_segment)
    bg.currentIndexChanged.connect(show_segment)
    for signal in (order.model().rowsInserted,order.model().rowsRemoved,order.model().rowsMoved,order.model().dataChanged):
        signal.connect(rebuild)
    l.addLayout(line(segment,btn("Restaurar descrição",reset_text)))
    l.addWidget(hint)
    l.addWidget(prompt,1)
    rebuild()
    def done():
        if not 2<=order.count()<=12:return warn(d,"Use entre duas e doze poses.")
        if any(not edits.get(key(j),"ok").strip() for j in range(order.count()-1)):
            return warn(d,"Preencha a descrição de cada trecho ou restaure a sugestão.")
        d.accept()
    l.addLayout(
        line(
            btn("Copiar texto", lambda: QApplication.clipboard().setText(prompt.toPlainText())),
            None,
            btn("Exportar poses", done, "primary"),
        )
    )
    if not d.exec():
        return
    if not 2 <= order.count() <= 12:
        return warn(parent, "Use entre duas e doze poses.")
    base = QFileDialog.getExistingDirectory(parent, "Destino dos PNGs")
    if not base:
        return

    def raw(i):
        it = approved[order.item(i).data(Qt.ItemDataRole.UserRole)]
        return cell(decode(parent.lib.original(it["id"])),*order.item(i).data(crop_role))

    try:
        from PIL import ImageChops

        boxes = []
        for i in range(order.count()):
            image = raw(i)
            boxes.append(image.getbbox())
            r, g, b, a = image.split()
            channel, other = (g, b) if bg.currentIndex() == 0 else (b, g)
            diff = ImageChops.subtract(channel, ImageChops.lighter(r, other))
            if ImageChops.multiply(diff, a).getextrema()[1] > 20:
                if not confirm(
                    parent,
                    "Risco de recorte",
                    "A cor de fundo também aparece na arte. O recorte pode apagar detalhes. Continuar mesmo assim?",
                ):
                    return
                break
        if len(boxes) < order.count():
            boxes.extend(raw(i).getbbox() for i in range(len(boxes), order.count()))
        if not all(boxes):
            return warn(parent, "Há uma pose vazia.")
        w, h = [(1920, 1080), (1280, 720)][size.currentIndex()]
        ratio = min(
            1,
            (w - 64) / max(r - x for x, y, r, b in boxes),
            (h - 64) / max(b - y for x, y, r, b in boxes),
        )
        folder = Path(tempfile.mkdtemp(prefix="Poses-", dir=base))
        color = ["#00ff00", "#0000ff"][bg.currentIndex()]
        for i, box in enumerate(boxes):
            im = raw(i).crop(box)
            scale=min(ratio,min(b-y for x,y,r,b in boxes)/im.height) if match_height.isChecked() else ratio
            im = im.resize(
                tuple(max(1, round(v * scale)) for v in im.size), Image.Resampling.NEAREST
            )
            canvas = Image.new("RGB", (w, h), color)
            canvas.paste(im, ((w - im.width) // 2, h - 32 - im.height), im)
            canvas.save(folder / f"pose-{i + 1:02}.png")
        save_text(folder,[edits.get(key(j),describe(cards(),j,bg.currentText(),action.text())) for j in range(order.count()-1)])
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.information(parent, "Confira o chão e o fundo", str(folder))
    except Exception as e:
        warn(parent, e)

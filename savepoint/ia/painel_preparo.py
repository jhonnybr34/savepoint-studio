"""Comparação de paletas, revisão dos pontos e preparação sem alterar a ficha original."""

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QCheckBox,
    QListWidget,
    QListWidgetItem,
    QSizePolicy,
)
from PySide6.QtGui import QPixmap, QPainter, QColor, QPen
from PySide6.QtCore import Qt, QPointF, QRectF
from savepoint.widgets import btn, combo, line, safe, text, run_job, warn, confirm, qimage
from savepoint.atelie.arte import decode
from PIL import Image
from savepoint.ia import preparo as prep


class View(QWidget):
    def __init__(self, host, interactive=False):
        super().__init__(host)
        self.host = host
        self.interactive = interactive
        self.setMinimumSize(195, 175)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.drag = None
        self.pm = None
        self.setMouseTracking(True)

    def display(self, im):
        self.pm = QPixmap.fromImage(qimage(im))
        self.update()

    def transform(self):
        w, h = self.host.im.size
        k = min(self.width() / w, self.height() / h)
        return k, (self.width() - w * k) / 2, (self.height() - h * k) / 2

    def pos(self, i):
        k, l, t = self.transform()
        x, y = self.host.points[i]
        return QPointF(l + x * k, t + y * k)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#18181b"))
        if not self.pm:
            return
        k, l, t = self.transform()
        w, h = self.host.im.size
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.pm.width() > w * k)
        p.drawPixmap(QRectF(l, t, w * k, h * k), self.pm, QRectF(self.pm.rect()))
        if not self.interactive or not self.host.joints.isChecked():
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#f2b84b"), 2))
        for i, j in prep.BONES:
            if i in self.host.points and j in self.host.points:
                p.drawLine(self.pos(i), self.pos(j))
        p.setPen(QPen(QColor("#242427"), 1.5))
        p.setBrush(QColor("#ffcc79"))
        for i in prep.JOINTS:
            if i in self.host.points:
                p.drawEllipse(self.pos(i), 5.0, 5.0)

    def hit(self, e):
        if not self.interactive or not self.host.joints.isChecked():
            return None
        candidates = [
            ((e.position() - self.pos(i)).manhattanLength(), i)
            for i in prep.JOINTS
            if i in self.host.points
        ]
        return min(candidates)[1] if candidates and min(candidates)[0] < 14 else None

    def mousePressEvent(self, e):
        self.drag = self.hit(e)

    def mouseMoveEvent(self, e):
        if self.drag is None:
            hit = self.hit(e)
            self.setToolTip(prep.JOINTS.get(hit, ""))
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if hit is not None else Qt.CursorShape.ArrowCursor
            )
            return
        k, l, t = self.transform()
        coords = ((e.position().x() - l) / k, (e.position().y() - t) / k)
        origin = self.host.points[self.drag]
        self.host.points[self.drag] = tuple(
            max(0, min(s - 1, round(v))) for v, s in zip(coords, self.host.im.size)
        )
        links = {0: range(1, 11), 15: (17, 19, 21), 16: (18, 20, 22), 27: (29, 31), 28: (30, 32)}
        for i in links.get(self.drag, ()):
            if i in self.host.points:
                self.host.points[i] = tuple(
                    max(0, min(n - 1, v + y - x))
                    for n, v, x, y in zip(
                        self.host.im.size, self.host.points[i], origin, self.host.points[self.drag]
                    )
                )
        self.update()

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None
            self.host.resegment()


class Review(QDialog):
    def __init__(self, parent, im, data):
        super().__init__(parent)
        self.im = im
        self.doc, self.helper, self.labels = data
        self.info = self.doc.prep
        self.points = {int(i): tuple(p) for i, p in self.info["points"].items()}
        self.setWindowTitle("Preparar para animação • revisão local")
        self.resize(
            min(1180, self.screen().availableGeometry().width() - 55),
            min(760, self.screen().availableGeometry().height() - 70),
        )
        layout = QVBoxLayout(self)
        self.scale = combo(
            [f"{s[0]} × {s[1]}  • erro {loss:.1f}" for s, loss in self.info["scales"]]
        )
        self.scale.setCurrentIndex(
            [tuple(s) for s, _ in self.info["scales"]].index(tuple(self.info["size"]))
        )
        self.options = [0, 16, 32, 64, 128, 256]
        self.palette = combo(["Tons originais"] + [str(n) + " tons" for n in self.options[1:]])
        self.palette.setCurrentIndex(self.options.index(len(self.info["palette"] or "") // 6))
        self.joints = QCheckBox("Articulações")
        self.joints.setChecked(bool(self.points))
        self.joints.setEnabled(bool(self.points))
        layout.addLayout(
            line(
                text("Mapa auxiliar"),
                self.scale,
                self.palette,
                self.joints,
                btn("Recalcular", self.recalculate),
            )
        )
        self.metrics = text("", "eyebrow", True)
        layout.addWidget(self.metrics)
        views = QHBoxLayout()
        self.original = View(self, True)
        self.preview = View(self)
        for label, v in (
            ("01   /   ORIGINAL • arraste os pontos", self.original),
            ("02   /   MAPA • apenas para análise", self.preview),
        ):
            pane = QVBoxLayout()
            pane.addWidget(text(label, "eyebrow"))
            pane.addWidget(v, 1)
            views.addLayout(pane, 3)
        right = QVBoxLayout()
        right.addWidget(text("03   /   REGIÕES", "eyebrow"))
        self.parts = QListWidget()
        self.parts.setMaximumWidth(238)
        self.parts.currentRowChanged.connect(self.highlight)
        right.addWidget(self.parts)
        views.addLayout(right, 1)
        layout.addLayout(views, 1)
        self.status = text("", "muted", True)
        layout.addWidget(self.status)
        layout.addWidget(
            text(
                "Erro médio de cor de 0 a 255 sobre fundos claro e escuro. Quanto menor, mais próximo do original. A comparação de escalas usa os tons originais. O mapa não substitui a arte.",
                "muted",
                True,
            )
        )
        self.extra = QCheckBox("Salvar também uma cópia reduzida para desenho")
        self.submit = btn("Salvar preparação em revisão", self.accept, "primary")
        layout.addLayout(line(self.extra, None, btn("Cancelar", self.reject), self.submit))
        for c in (self.scale, self.palette):
            c.currentIndexChanged.connect(self.stale)
        self.joints.toggled.connect(lambda *_: self.original.update())
        self.refresh()

    def stale(self, *args):
        self.submit.setEnabled(False)
        self.metrics.setText("Recalcule para comparar e salvar os novos ajustes.")

    def recalculate(self):
        s = self.info["scales"][self.scale.currentIndex()][0]
        n = self.options[self.palette.currentIndex()]
        try:
            self.helper, fields = run_job(
                self, "Conferindo cores e tamanho…", lambda: prep.choose(self.im, s, n)
            )
            self.info.update(fields)
            self.submit.setEnabled(True)
            self.refresh()
        except ValueError as ex:
            warn(self, ex)

    def resegment(self):
        self.doc = prep.structure(
            self.im, self.info, self.points, self.labels, self.info["pose_score"]
        )
        self.info = self.doc.prep
        self.refresh()
        if not self.submit.isEnabled():
            self.stale()

    def highlight(self, i):
        if i <= 0:
            self.original.display(self.im)
            return
        r = self.doc.frames[0].parts[i]
        mask = r.mask((0, 0, *self.im.size))
        highlight = Image.blend(self.im, Image.new("RGBA", self.im.size, "#f2b84b"), 0.45)
        self.original.display(Image.composite(highlight, self.im, mask))

    def refresh(self):
        m = self.info
        self.metrics.setText(
            f"{m['original']:,} → {m['colors']:,} tons RGB    •    {self.im.width} × {self.im.height} → {self.helper.width} × {self.helper.height}    •    erro total {m['total']:.2f} / 255".replace(
                ",", "."
            )
        )
        self.preview.display(self.helper)
        self.parts.clear()
        for region in self.doc.frames[0].parts:
            item = QListWidgetItem(region.name)
            item.setToolTip(safe(region.name))
            self.parts.addItem(item)
        self.parts.setCurrentRow(0)
        self.status.setText(
            (
                "Confira as regiões sugeridas. Clique nos nomes para vê-las em verde. Ajuste os pontos dourados se necessário. E/D referem-se ao personagem."
                if self.points
                else "Sem esqueleto confiável. Confira as regiões sugeridas ou use o laço no ateliê."
            )
            + " A preparação usa uma cópia do quadro visível."
        )


def open_prepare(parent, item):
    from savepoint.animacao.celulas_pose import choose, cell

    im = decode(parent.lib.original(item["id"]))
    selected = choose(parent, im)
    if not selected:
        return
    if selected[:2] != (1, 1):
        im = cell(im, *selected)
    use_models = prep.ready()
    if not use_models and confirm(
        parent,
        "Modelos locais",
        "Baixar os modelos de pose e vestuário (34 MB) do OpenCV e Hugging Face? Suas imagens ficam no computador. Cancelar usa somente áreas separadas por transparência.",
    ):
        try:
            run_job(parent, "Instalando modelos verificados…", prep.install)
            use_models = True
        except Exception as ex:
            warn(parent, str(ex) + " • Continuando sem modelos.")
    try:
        data = run_job(
            parent,
            "Comparando resoluções e localizando partes…",
            lambda: prep.prepare(im, use_models),
        )
    except Exception as ex:
        if not use_models or not confirm(
            parent, "Preparação incompleta", str(ex) + " • Continuar sem os modelos?"
        ):
            return
        data = run_job(parent, "Analisando cores…", lambda: prep.prepare(im, False))
    panel = Review(parent, im, data)
    if panel.exec():
        key = prep.save(parent.lib, parent.scope, item["title"], panel.doc, item.get("notes", ""))
        if panel.extra.isChecked():
            from savepoint.atelie.arte import encode

            parent.lib.add(
                parent.scope,
                dict(
                    title=item["title"][:130] + " • reduzida",
                    category="Arte",
                    state="Em revisão",
                    notes="Cópia auxiliar para desenho.",
                ),
                encode(panel.helper),
            )
        parent.load(parent.scope, key)
    panel.deleteLater()

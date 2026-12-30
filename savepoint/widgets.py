"""Componentes compartilhados pelos espaços de edição e criação."""

import math
from pathlib import Path
import sys
from PySide6.QtCore import QEvent, Qt, QThread, QTimer
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QSpinBox,
    QFormLayout,
    QPushButton,
    QComboBox,
    QLabel,
    QMessageBox,
    QFileDialog,
    QProgressBar,
    QSizePolicy,
)

from savepoint import registro


def text(s, style="", wrap=False):
    lab = QLabel()
    lab.setTextFormat(Qt.TextFormat.PlainText)
    lab.setText(s)
    lab.setObjectName(style)
    lab.setWordWrap(wrap)
    return lab


class Short(QLabel):
    """Uma linha que termina em reticências quando não cabe, em vez de cortar a letra no meio."""

    def __init__(self, s="", style=""):
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName(style)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(s)

    def paintEvent(self, event):
        whole = self.text()
        room = self.contentsRect()
        if self.fontMetrics().horizontalAdvance(whole) <= room.width():
            return super().paintEvent(event)
        p = QPainter(self)
        p.setPen(self.palette().color(self.foregroundRole()))
        said = self.fontMetrics().elidedText(whole, Qt.TextElideMode.ElideRight, room.width())
        p.drawText(room, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, said)
        p.end()


def safe(s):
    """Dica de tela sem interpretar HTML. Um projeto importado não pode fazer o programa abrir arquivos."""
    import html

    return "<qt>" + html.escape(str(s)).replace("\n", "<br>") + "</qt>" if "<" in str(s) else str(s)


def btn(title, method, style="", tip=""):
    b = QPushButton(title)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setObjectName(style)
    b.setToolTip(safe(tip or title))
    b.clicked.connect(lambda checked=False: method())
    b.setAutoDefault(False)
    return b


def line(*items):
    l = QHBoxLayout()
    l.setSpacing(6)
    for x in items:
        if x is None:
            l.addStretch()
        else:
            l.addWidget(x)
    return l


class NumberBox(QSpinBox):
    """Campo de número. Segurar a setinha continua mudando o valor, cada vez mais rápido.

    A repetição do Qt para quando o campo perde o foco, e há telas que levam o foco para o desenho a cada mudança.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.way = self.count = 0
        self.held = QTimer(self)
        self.held.timeout.connect(self.again)

    def arrow(self, point):
        from PySide6.QtWidgets import QStyle, QStyleOptionSpinBox

        opt = QStyleOptionSpinBox()
        self.initStyleOption(opt)
        hit = self.style().hitTestComplexControl(QStyle.ComplexControl.CC_SpinBox, opt, point, self)
        return {QStyle.SubControl.SC_SpinBoxUp: 1, QStyle.SubControl.SC_SpinBoxDown: -1}.get(hit, 0)

    def mousePressEvent(self, event):
        way = self.arrow(event.position().toPoint()) if event.button() == Qt.MouseButton.LeftButton else 0
        if way:
            # Antes do passo: ele pode abrir uma janela e soltar o botão no meio.
            self.way, self.count = way, 0
            self.held.start(380)
        super().mousePressEvent(event)

    def again(self):
        top = QApplication.activeModalWidget()
        if not self.way or not self.isEnabled() or not self.isVisible() or (top and top is not self.window()):
            return self.let_go()
        self.count += 1
        self.held.start(50)
        jump = 1 if self.count < 20 else 2 if self.count < 40 else 5 if self.count < 70 else 10
        self.stepBy(self.way * min(jump, max(1, (self.maximum() - self.minimum()) // 100)))

    def let_go(self):
        self.way = 0
        self.held.stop()

    def timerEvent(self, event):
        # Com a setinha presa, quem repete é o relógio daqui.
        if not self.way:
            super().timerEvent(event)

    def mouseReleaseEvent(self, event):
        self.let_go()
        super().mouseReleaseEvent(event)

    def hideEvent(self, event):
        self.let_go()
        super().hideEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.buttonSymbols() == self.ButtonSymbols.NoButtons:
            return
        from PySide6.QtWidgets import QStyleOptionSpinBox, QStyle
        from PySide6.QtGui import QPainter, QColor, QPen

        opt = QStyleOptionSpinBox()
        self.initStyleOption(opt)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#e1edfa"), 1.5))
        for sub, sign in [(QStyle.SubControl.SC_SpinBoxUp, -1), (QStyle.SubControl.SC_SpinBoxDown, 1)]:
            center = self.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, opt, sub, self).center()
            x, y = center.x(), center.y()
            if self.buttonSymbols() == self.ButtonSymbols.PlusMinus:
                p.drawLine(x - 3, y, x + 3, y)
                if sign < 0:
                    p.drawLine(x, y - 3, x, y + 3)
                continue
            for dx in [-3, 3]:
                p.drawLine(x + dx, y - sign, x, y + sign * 2)
        p.end()


def spin(value, low=1, high=8192):
    b = NumberBox()
    b.setRange(low, high)
    b.setValue(value)
    return b


def combo(values):
    m = QComboBox()
    m.addItems(values)
    return m


# O botão diz o que vai acontecer.
DOES = {
    "Pôr num personagem": "Pôr no personagem", "Folha de ícones": "Exportar folha", "Nova prancheta": "Criar prancheta",
    "Novo documento": "Abrir tela", "Novo kit de interface": "Criar kit", "Refazer tudo": "Mandar de novo",
    "Compartilhar projeto": "Escolher onde salvar", "Abrir em outro programa": "Abrir", "Salvar conjunto de referências": "Salvar grupo",
    "OpenAI • uma solicitação": "Gerar", "De qual pedido é esta arte?": "Continuar",
}


def form(parent, title, fields):
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(400)
    lay = QFormLayout(d)
    lay.setContentsMargins(22, 22, 22, 22)
    lay.setSpacing(12)
    for name, w in fields:
        if name:
            lay.addRow(name, w)
        else:
            lay.addRow(w)
    lay.addRow(line(None, btn("Cancelar", d.reject), btn(DOES.get(title, "Salvar"), d.accept, "primary")))
    # Texto com quebra de linha só diz a altura certa depois da largura. Sem isto, os botões subiam em cima da lista.
    d.ensurePolished()
    wide = max(400, lay.sizeHint().width())
    high = max(lay.sizeHint().height(), lay.totalHeightForWidth(wide))
    d.resize(wide, min(high, d.screen().availableGeometry().height() - 60))
    return d.exec()


def qimage(im):
    raw = im.convert("RGBA").tobytes()
    return QImage(raw, im.width, im.height, 4 * im.width, QImage.Format.Format_RGBA8888).copy()


def fit(image, width, height):
    """Encaixa a imagem na área. Ampliada, a pixel art continua nítida."""
    if image.isNull() or width < 1 or height < 1:
        return image
    ratio = Qt.AspectRatioMode.IgnoreAspectRatio
    fast = Qt.TransformationMode.FastTransformation
    smooth = Qt.TransformationMode.SmoothTransformation
    scale = min(width / image.width(), height / image.height())
    w, h = max(1, round(image.width() * scale)), max(1, round(image.height() * scale))
    if scale <= 1:
        return image.scaled(w, h, ratio, smooth)
    if scale >= 3:
        k = int(scale)
        return image.scaled(image.width() * k, image.height() * k, ratio, fast)
    # Entre 1 e 3, o arredondamento desperdiçaria espaço. Amplia nítido e reduz.
    k = 2 * math.ceil(scale)
    large = image.scaled(image.width() * k, image.height() * k, ratio, fast)
    return large.scaled(w, h, ratio, smooth)


def thumb(image, side=96):
    """Miniatura num quadrado transparente. Larguras diferentes deixavam os nomes da lista desalinhados."""
    image = QPixmap(image)
    image.setDevicePixelRatio(1)
    p = QPixmap(side, side)
    p.fill(Qt.GlobalColor.transparent)
    if image.isNull():
        return QIcon(p)
    smooth = max(image.width(), image.height()) > side
    small = image.scaled(
        side, side, Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation if smooth else Qt.TransformationMode.FastTransformation,
    )
    painter = QPainter(p)
    painter.drawPixmap((side - small.width()) // 2, (side - small.height()) // 2, small)
    painter.end()
    return QIcon(p)


class Empty(QLabel):
    """Diz o que fazer dentro de uma lista vazia e some quando entra o primeiro item."""

    def __init__(self, view, message):
        super().__init__(message, view.viewport())
        self.view = view
        self.setObjectName("muted")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        view.viewport().installEventFilter(self)
        for change in (view.model().rowsInserted, view.model().rowsRemoved, view.model().modelReset):
            change.connect(self.fit)
        self.fit()

    def fit(self, *_):
        self.setGeometry(self.view.viewport().rect().adjusted(12, 4, -12, -4))
        self.setVisible(not self.view.count())

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Resize:
            self.fit()
        return False


def warn(parent, s):
    failed = s if isinstance(s, Exception) else sys.exc_info()[1]
    registro.note("aviso na tela", "" if failed is s else s, failed)
    message = QMessageBox(parent)
    message.setTextFormat(Qt.TextFormat.PlainText)
    message.setWindowTitle("Save Point Studio")
    message.setIcon(QMessageBox.Icon.Warning)
    message.setText(str(s)[:1200])
    message.exec()


def confirm(parent, title, s):
    msg = QMessageBox(parent)
    msg.setWindowTitle(title)
    msg.setTextFormat(Qt.TextFormat.PlainText)
    msg.setText(s)
    msg.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    yes = msg.addButton("Continuar", QMessageBox.ButtonRole.AcceptRole)
    msg.exec()
    return msg.clickedButton() == yes


def save_path(parent, title, name, ext):
    s, _ = QFileDialog.getSaveFileName(parent, title, name + "." + ext, f"{ext.upper()} (*.{ext})")
    if not s:
        return None
    p = Path(s)
    if not s.lower().endswith("." + ext):
        p = Path(s + "." + ext)
        if p.exists() and not confirm(parent, "Substituir arquivo?", p.name):
            return None
    return p


class Work(QThread):
    def run(self):
        try:
            self.result = self.fn()
        except Exception as e:
            registro.note("erro numa tarefa", error=e)
            self.error = str(e) or type(e).__name__


class Wait(QDialog):
    def reject(self):
        pass

    def closeEvent(self, e):
        e.ignore()


def run_job(parent, description, fn):
    d = Wait(parent)
    d.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
    d.setWindowTitle("Save Point Studio")
    d.setMinimumWidth(390)
    l = QVBoxLayout(d)
    l.addWidget(text(description, "section", True))
    bar = QProgressBar()
    bar.setRange(0, 0)
    l.addWidget(bar)
    task = Work()
    task.error = None
    task.fn = fn
    task.finished.connect(d.accept)
    task.start()
    d.exec()
    task.wait()
    if task.error:
        raise ValueError(task.error)
    return task.result


def clipboard_image():
    from PIL import Image

    q = QApplication.clipboard().image()
    if q.isNull():
        return None
    if q.width() * q.height() > 24_000_000:
        raise ValueError("A imagem excede 24 megapixels.")
    rgba = q.convertToFormat(QImage.Format.Format_RGBA8888)
    return Image.frombytes("RGBA", (rgba.width(), rgba.height()), rgba.constBits().tobytes())

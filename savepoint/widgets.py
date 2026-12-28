"""Componentes compartilhados pelos espaços de edição e criação."""

import math
from pathlib import Path
from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QImage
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
)


def text(s, style="", wrap=False):
    lab = QLabel()
    lab.setTextFormat(Qt.TextFormat.PlainText)
    lab.setText(s)
    lab.setObjectName(style)
    lab.setWordWrap(wrap)
    return lab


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
    lay.addRow(line(None, btn("Cancelar", d.reject), btn("Confirmar", d.accept, "primary")))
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


def warn(parent, s):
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

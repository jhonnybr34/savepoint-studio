"""Prévia de recorte para folhas de células regulares."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap, QColor
from PySide6.QtWidgets import QLabel, QDialog, QVBoxLayout
from savepoint.widgets import btn, combo, spin, text, line, warn, qimage
from savepoint.atelie.arte import Frame, cells, check_size


def split(editor):
    editor.stop()
    doc = editor.doc
    if any(doc.locked) or len(doc.frames) != 1:
        return warn(editor, "Abra uma folha estática de um quadro e desbloqueie as camadas.")
    d = QDialog(editor)
    d.setWindowTitle("Dividir folha de sprites")
    layout = QVBoxLayout(d)
    square = doc.size[0] < 1.9 * doc.size[1]  # Quatro quadros em grade ou em tira.
    cols, rows, count, ms, margin, gap = (
        spin(2 if square else 4, 1, 128),
        spin(2 if square else 1, 1, 128),
        spin(4, 1, 128),
        spin(100, 10, 60000),
        spin(0, 0, 4096),
        spin(0, 0, 4096),
    )
    order = combo(["Por linha", "Por coluna"])
    layout.addLayout(
        line(text("Colunas"), cols, text("Linhas"), rows, text("Quadros"), count, order)
    )
    layout.addLayout(line(text("Margem"), margin, text("Intervalo"), gap, text("Duração (ms)"), ms))
    preview = QLabel()
    preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(preview)
    img = doc.render()
    img.thumbnail((620, 315))
    base = QPixmap.fromImage(qimage(img))
    note = text("")
    layout.addWidget(note)
    accept = btn("Dividir", d.accept, "primary")
    layout.addLayout(line(None, btn("Cancelar", d.reject), accept))

    def regions():
        return list(
            cells(
                doc.size,
                cols.value(),
                rows.value(),
                count.value(),
                margin.value(),
                gap.value(),
                order.currentIndex(),
            )
        )

    def update(*unused):
        pix = base.copy()
        try:
            boxes = regions()
            x, y, r, b = boxes[0]
            check_size((r - x, b - y), len(boxes), len(doc.names))
            note.setText(f"{len(boxes)} quadros de {r - x} × {b - y} px")
            painter = QPainter(pix)
            painter.setPen(QColor("#f2b84b"))
            sx, sy = pix.width() / doc.size[0], pix.height() / doc.size[1]
            for n, (x, y, r, b) in enumerate(boxes):
                painter.drawRect(
                    int(x * sx),
                    int(y * sy),
                    max(1, int((r - x) * sx) - 1),
                    max(1, int((b - y) * sy) - 1),
                )
                if (b - y) * sy > 20 and (r - x) * sx > 28:
                    painter.drawText(int(x * sx) + 4, int(y * sy) + 16, str(n + 1))
            painter.end()
            accept.setEnabled(True)
        except ValueError as exc:
            note.setText(str(exc))
            accept.setEnabled(False)
        preview.setPixmap(pix)

    for w in (cols, rows, count, margin, gap):
        w.valueChanged.connect(update)
    order.currentIndexChanged.connect(update)
    update()
    if d.exec():
        frames = [
            Frame([im.crop(box) for im in doc.frames[0].layers], ms.value()) for box in regions()
        ]
        editor.remember()
        doc.frames = frames
        doc.size = frames[0].layers[0].size
        editor.index = 0
        editor.show_time(True)
        editor.clear_rect()
        editor.rebuild()
        editor.fit()

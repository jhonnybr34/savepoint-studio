"""Detecção conservadora de células por faixas transparentes."""

import numpy as np
from PySide6.QtWidgets import QDialog, QVBoxLayout, QListWidget, QListWidgetItem, QListView
from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon, QPixmap
from savepoint.widgets import spin, line, btn, text, qimage


def grid(im):
    mask = np.asarray(im.getchannel("A")) > 32

    def bands(axis):
        counts = mask.sum(axis=axis)
        spans = np.flatnonzero(np.diff(np.pad((counts > 2).astype(int), 1))).reshape(-1, 2)
        pieces = []
        for a, b in spans:
            if pieces and a - pieces[-1][1] < max(3, len(counts) * 0.025):
                pieces[-1][1] = b
            else:
                pieces.append([a, b])
        pieces = [(a, b) for a, b in pieces if b - a >= len(counts) * 0.075]
        if not 2 <= len(pieces) <= 10:
            return 1
        n = len(pieces)
        if any(
            not (j * len(counts) / n <= a and b <= (j + 1) * len(counts) / n)
            for j, (a, b) in enumerate(pieces)
        ):
            return 1
        if min(b - a for a, b in pieces) < 0.55 * max(b - a for a, b in pieces):
            return 1
        return n

    return bands(0), bands(1)


def cell(im, x, y, index):
    w, h = im.size
    i, j = index % x, index // x
    return im.crop((i * w // x, j * h // y, (i + 1) * w // x, (j + 1) * h // y))


def choose(parent, im, force=False):
    x, y = grid(im)
    if x * y == 1 and not force:
        return (1, 1, 0)
    d = QDialog(parent)
    d.setWindowTitle("Escolher uma pose da folha")
    d.resize(610, 450)
    l = QVBoxLayout(d)
    l.addWidget(
        text(
            "Confira a divisão e selecione a pose para este quadro. O original será preservado.",
            "muted",
            True,
        )
    )
    cols, rows = spin(x, 1, 12), spin(y, 1, 12)
    l.addLayout(line(text("Colunas"), cols, text("Linhas"), rows))
    gallery = QListWidget()
    gallery.setViewMode(QListView.ViewMode.IconMode)
    gallery.setMovement(QListView.Movement.Static)
    gallery.setResizeMode(QListView.ResizeMode.Adjust)
    gallery.setIconSize(QSize(124, 120))
    gallery.setGridSize(QSize(138, 150))
    l.addWidget(gallery)

    def update(*args):
        gallery.clear()
        for i in range(cols.value() * rows.value()):
            part = cell(im, cols.value(), rows.value(), i)
            if not part.width or not part.height:
                continue
            part.thumbnail((124, 120))
            gallery.addItem(QListWidgetItem(QIcon(QPixmap.fromImage(qimage(part))), str(i + 1)))
        gallery.setCurrentRow(0)

    cols.setMaximum(min(im.width, 12))
    rows.setMaximum(min(im.height, 12))
    cols.valueChanged.connect(update)
    rows.valueChanged.connect(update)
    update()
    gallery.itemDoubleClicked.connect(lambda *_: d.accept())
    l.addLayout(
        line(btn("Cancelar", d.reject), None, btn("Usar pose selecionada", d.accept, "primary"))
    )
    if d.exec() and gallery.currentRow() >= 0:
        return cols.value(), rows.value(), gallery.currentRow()

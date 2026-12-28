"""Ajuste de arte gerada a uma grade de pixels real, com o Sprite Fusion Pixel Snapper (MIT)."""

from functools import partial
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QVBoxLayout

from savepoint.atelie.arte import Frame, Piece
from savepoint.resources import ROOT
from savepoint.widgets import btn, combo, fit, line, qimage, run_job, spin, text, warn

TOOL = ROOT / "assets" / "ferramentas" / "pixel-snapper.exe"
# Com menos pixels que isso no lado maior, os olhos e a boca do Astro sumiram nos testes.
DETAIL = 240
# Pixel art de verdade ficou entre 4 e 14. As animações lisas do GPT, perto de 28.
LOSS = 20
COLORS = ["16 cores", "32 cores", "48 cores", "64 cores", "96 cores", "128 cores"]


def solid(im):
    """Troca a transparência parcial por cheia ou vazia. Sem isso as cores se multiplicam."""
    im = im.convert("RGBA")
    mask = im.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
    out = Image.new("RGBA", im.size)
    out.paste(im.convert("RGB"), (0, 0), mask)
    return out


def run_tool(im, folder, colors=48, pixel=None):
    if not TOOL.is_file():
        raise ValueError("O ajustador de pixels não acompanha esta instalação.")
    source, target = Path(folder) / "entrada.png", Path(folder) / "saida.png"
    target.unlink(missing_ok=True)
    im.save(source)
    args = [str(TOOL), str(source), str(target), str(colors)]
    if pixel:
        args += ["--pixel-size", f"{pixel:g}"]
    try:
        done = subprocess.run(
            args,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=90,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as e:
        raise ValueError("O ajuste passou de 90 segundos e foi interrompido.") from e
    if done.returncode or not target.is_file():
        raise ValueError("O ajuste não terminou. " + done.stderr.decode("utf8", "replace")[-300:])
    with Image.open(target) as out:
        return solid(out)


def on_grid(im, size, palette):
    """Cada célula recebe a cor mais comum dela. A grade é igual em todos os quadros."""
    data = np.asarray(im)
    h, w = data.shape[:2]
    flat = data[:, :, :3].reshape(-1, 3).astype(np.int32)
    colors, back = np.unique(flat, axis=0, return_inverse=True)
    near = np.empty(len(colors), np.int64)
    for i in range(0, len(colors), 4096):
        part = colors[i : i + 4096, None] - palette[None]
        near[i : i + 4096] = (part * part).sum(2).argmin(1)
    index = np.where(data[:, :, 3].ravel() > 0, near[back.ravel()] + 1, 0)
    rows = np.minimum(np.arange(h) * size[1] // h, size[1] - 1)
    cols = np.minimum(np.arange(w) * size[0] // w, size[0] - 1)
    cell = (rows[:, None] * size[0] + cols[None]).ravel()
    n = len(palette) + 1
    votes = np.bincount(cell * n + index, minlength=size[0] * size[1] * n)
    best = votes.reshape(-1, n).argmax(1)
    table = np.zeros((n, 4), np.uint8)
    table[1:, :3], table[1:, 3] = palette, 255
    return Image.fromarray(table[best].reshape(size[1], size[0], 4), "RGBA")


def snap(images, colors=48, pixel=None):
    """Ajusta um ou mais quadros. Numa animação, todos usam a mesma paleta e a mesma grade."""
    images = [solid(im) for im in images]
    if any(im.size != images[0].size for im in images):
        raise ValueError("Os quadros precisam ter o mesmo tamanho.")
    if not any(im.getbbox() for im in images):
        raise ValueError("A imagem está vazia.")
    w, h = images[0].size
    with tempfile.TemporaryDirectory(prefix="sps-pixels-") as folder:
        first = run_tool(next(im for im in images if im.getbbox()), folder, colors, pixel)
        if len(images) == 1 and not pixel:
            found = (w / first.width + h / first.height) / 2
            # Arte pintada não tem grade. Sem este limite, um quadro sozinho perdia o rosto.
            if loss(images, [first]) <= LOSS or gentle(images, found) >= found:
                return [first], found
        found = max(2, round((w / first.width + h / first.height) / 2))
        # A folha reúne as cores de todos os quadros antes de escolher a paleta.
        side = math.ceil(math.sqrt(len(images)))
        sheet = Image.new("RGBA", (w * side, h * math.ceil(len(images) / side)))
        for n, im in enumerate(images):
            sheet.paste(im, (w * (n % side), h * (n // side)))
        sheet.thumbnail((2400, 2400), Image.Resampling.NEAREST)
        used = run_tool(sheet, folder, colors, 2).getcolors(1 << 24)
    palette = np.array(sorted({c[:3] for _, c in used if c[3]}), np.int32)

    def cells(p):
        size = max(1, round(w / p)), max(1, round(h / p))
        return [on_grid(im, size, palette) for im in images]

    if pixel:
        return cells(pixel), pixel
    out = cells(found)
    if loss(images, out) > LOSS:
        safe = gentle(images, found)
        if safe < found:
            return cells(safe), safe
    return out, found


def enlarge(im, times):
    """Amplia por número inteiro: cada pixel vira um bloco nítido, sem cor nova."""
    return im.resize((im.width * times, im.height * times), Image.Resampling.NEAREST)


def loss(before, after):
    """Diferença média de cor. Baixa quando a arte já seguia aquela grade."""
    total = []
    for a, b in zip(before, after):
        x = np.asarray(a).astype(int)
        y = np.asarray(b.resize(a.size, Image.Resampling.NEAREST)).astype(int)
        mask = x[:, :, 3] > 0
        if mask.any():
            total.append(np.abs(x - y)[mask][:, :3].mean())
    return float(np.mean(total))


def gentle(images, pixel):
    """Limita o pixel automático da animação para o personagem não perder o rosto."""
    boxes = [b for b in (im.getbbox() for im in images) if b]
    tall = max(max(b[2] - b[0], b[3] - b[1]) for b in boxes)
    return max(2, min(pixel, tall // DETAIL))


def count(im):
    return sum(1 for _, c in im.getcolors(1 << 24) if c[3])


class SnapDialog(QDialog):
    """Compara antes e depois. A arte original nunca é alterada."""

    def __init__(self, parent, lib, item):
        super().__init__(parent)
        self.lib, self.item = lib, item
        self.doc = lib.piece(item["id"])
        self.before = [self.doc.render(i) for i in range(len(self.doc.frames))]
        self.after = None
        self.saved = None
        self.index = 0
        self.setWindowTitle("Ajustar pixels   /   " + item["title"])
        self.resize(1120, 720)
        self.colors = combo(COLORS)
        self.colors.setCurrentIndex(2)
        self.auto = QCheckBox("Automático")
        self.auto.setChecked(True)
        self.pixel = spin(5, 2, 64)
        self.pixel.setSuffix(" px")
        self.pixel.setToolTip(
            "Menor guarda mais detalhe. Maior deixa mais quadriculado.\n"
            "Mudar o número desliga o Automático. Depois clique em Ajustar."
        )
        self.auto.setToolTip("O programa mede o tamanho do pixel na própria arte")
        self.pixel.valueChanged.connect(lambda _: self.auto.setChecked(False))
        self.size_ = combo(["Grande, para ver e enviar", "Pequena, tamanho de jogo"])
        self.size_.setToolTip("O desenho é o mesmo. A grande repete cada pixel sem borrar.")
        self.size_.currentIndexChanged.connect(lambda _: self.show_images())
        self.views, self.labels = [], []
        columns = []
        for title in ("Antes", "Depois"):
            pic = QLabel()
            pic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pic.setMinimumSize(420, 420)
            pic.setStyleSheet("background:#656568;border-radius:8px")
            tag = text(title, "eyebrow")
            col = QVBoxLayout()
            col.addWidget(tag)
            col.addWidget(pic, 1)
            columns.append(col)
            self.views.append(pic)
            self.labels.append(tag)
        both = line()
        for col in columns:
            both.addLayout(col, 1)
        self.step = btn("Próximo quadro", self.next)
        self.step.setVisible(len(self.before) > 1)
        self.play = btn("▶ Tocar", self.toggle)
        self.play.setVisible(len(self.before) > 1)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.advance)
        self.finished.connect(self.timer.stop)
        self.keep = btn("Guardar como nova ficha", self.save, "primary")
        self.keep.setEnabled(False)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.addWidget(
            text(
                "Deixa a arte do GPT com pixels do mesmo tamanho e poucas cores.",
                "muted",
                True,
            )
        )
        lay.addLayout(
            line(
                text("Paleta"), self.colors, text("Tamanho do pixel"), self.pixel, self.auto, None,
                btn("Ajustar", self.apply, "primary"),
            )
        )
        lay.addLayout(both, 1)
        lay.addLayout(
            line(
                self.play, self.step, None, text("Guardar"), self.size_,
                btn("Fechar", self.reject), self.keep,
            )
        )
        self.show_images()

    @property
    def times(self):
        """Quantas vezes ampliar para voltar perto do tamanho original."""
        if self.size_.currentIndex() or not self.after:
            return 1
        a, b = self.before[0], self.after[0]
        return max(1, round((a.width / b.width + a.height / b.height) / 2))

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
        else:
            self.timer.start(self.doc.frames[self.index].ms)
        self.play.setText("■ Parar" if self.timer.isActive() else "▶ Tocar")

    def advance(self):
        self.next()
        self.timer.start(self.doc.frames[self.index].ms)

    def next(self):
        self.index = (self.index + 1) % len(self.before)
        self.show_images()

    def show_images(self):
        for n, group in enumerate((self.before, self.after)):
            if not group:
                self.views[n].setText("Clique em Ajustar para comparar.")
                continue
            im = group[self.index]
            box = im.getbbox() or (0, 0, *im.size)
            pic = QPixmap.fromImage(qimage(im.crop(box) if len(group) == 1 else im))
            self.views[n].setPixmap(fit(pic, self.views[n].width(), self.views[n].height()))
            k = self.times if n else 1
            self.labels[n].setText(
                f"{('Antes', 'Depois')[n]}  •  {im.width * k} × {im.height * k}"
                f"  •  {count(im)} cores"
            )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.show_images()

    def apply(self):
        colors = int(self.colors.currentText().split()[0])
        size = None if self.auto.isChecked() else self.pixel.value()
        try:
            self.after, found = run_job(
                self, "Ajustando os pixels…", partial(snap, self.before, colors, size)
            )
        except ValueError as e:
            return warn(self, e)
        self.pixel.blockSignals(True)
        self.pixel.setValue(round(found))
        self.pixel.blockSignals(False)
        self.keep.setEnabled(True)
        self.show_images()

    def save(self):
        w, h = self.after[0].size
        images = [enlarge(im, self.times) for im in self.after]
        doc = Piece(images[0])
        doc.frames = [Frame([im], f.ms) for im, f in zip(images, self.doc.frames)]
        self.saved = self.lib.save_piece(
            self.item["scope"],
            dict(
                title=self.item["title"][:140] + " • pixels ajustados",
                category=self.item["category"],
                state="Em revisão",
                notes=f"Origem {self.item['id']} • grade {w}×{h} • ampliada {self.times}x • {self.colors.currentText()}",
            ),
            doc,
        )
        self.accept()


def open_snap(window, item):
    try:
        d = SnapDialog(window, window.lib, item)
    except ValueError as e:
        return warn(window, e)
    if d.exec() and d.saved:
        window.load(item["scope"], d.saved)

"""Seleção não destrutiva antes de abrir o ateliê."""

import json
from pathlib import Path
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QListView,
    QAbstractItemView,
    QHBoxLayout,
    QCheckBox,
)
from savepoint.widgets import Empty, btn, text, line, spin, combo, qimage, warn, run_job, confirm
from savepoint.animacao.video import scan, assemble, recipe, load_recipe


def pix(im):
    return QPixmap.fromImage(qimage(im))


def strip(size):
    w = QListWidget()
    w.setViewMode(QListView.ViewMode.IconMode)
    w.setMovement(QListView.Movement.Static)
    w.setResizeMode(QListView.ResizeMode.Adjust)
    w.setIconSize(size)
    w.setGridSize(QSize(size.width() + 26, size.height() + 34))
    w.setSpacing(4)
    return w


class Montage(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Montar a partir de vídeo")
        self.resize(1160, 780)
        self.clips = []
        self.seq = []
        self.cache = None
        self.dirty = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        layout = QVBoxLayout(self)
        self.source = combo([])
        self.source.setMinimumWidth(146)
        self.source.setMaximumWidth(200)
        self.info = text("")
        self.bg = combo(["Manter fundo", "Remover verde", "Remover azul"])
        self.bg.currentIndexChanged.connect(self.change_bg)
        layout.addLayout(
            line(btn("+ Vídeo", self.open_clip, "primary"), self.source, self.info, None, btn("Sugerir cortes", self.suggest), self.bg)
        )
        top = QHBoxLayout()
        layout.addLayout(top, 3)
        l = QVBoxLayout()
        top.addLayout(l, 3)
        self.mark = QCheckBox("Marcar com ≈ os quadros quase iguais")
        self.mark.setChecked(True)
        self.mark.toggled.connect(self.show_source)
        l.addLayout(line(text("Quadros do vídeo", "eyebrow"), None, self.mark))
        self.raw = strip(QSize(112, 70))
        self.raw.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.raw.itemDoubleClicked.connect(lambda it: self.append_rows([self.raw.row(it)]))
        self.raw.currentRowChanged.connect(self.view_raw)
        l.addWidget(self.raw)
        Empty(self.raw, "Clique em + Vídeo e escolha um arquivo do seu computador. Os quadros dele aparecem aqui.")
        l.addLayout(
            line(
                btn("Adicionar selecionados ↓", self.append_selected),
                btn("Trocar quadro", self.swap),
                None,
                text("Ctrl ou Shift para vários", "muted"),
            )
        )
        r = QVBoxLayout()
        top.addLayout(r, 2)
        self.caption = text("Prévia", "eyebrow")
        r.addWidget(self.caption)
        self.screen = text("Selecione um quadro")
        self.screen.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.screen.setMinimumSize(240, 140)
        self.screen.setStyleSheet("background:#424245;border-radius:8px")
        self.screen.setScaledContents(False)
        from PySide6.QtWidgets import QSizePolicy

        self.screen.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        r.addWidget(self.screen, 1)
        self.play = btn("▶ Reproduzir", self.toggle)
        r.addLayout(
            line(
                self.play,
                btn("Ver recorte", self.preview),
                btn("1:1", self.inspect, tip="Ver quadro em tamanho real"),
            )
        )
        self.total = text("", "eyebrow")
        self.ms = spin(80, 10, 60000)
        self.ms.setSuffix(" ms")
        self.ms.valueChanged.connect(self.retime)
        layout.addLayout(
            line(
                self.total,
                None,
                text("Duração"),
                self.ms,
                btn("A todos", self.all_times),
                btn("←", lambda: self.move(-1), tip="Mover para antes"),
                btn("→", lambda: self.move(1), tip="Mover para depois"),
                btn("Remover", self.remove),
            )
        )
        self.timeline = strip(QSize(106, 64))
        self.timeline.currentRowChanged.connect(self.selected)
        self.timeline.setMinimumHeight(112)
        layout.addWidget(self.timeline, 2)
        Empty(self.timeline, "Sua sequência fica aqui. Dê dois cliques num quadro do vídeo para colocar.")
        layout.addLayout(
            line(
                btn("Abrir seleção salva", self.read),
                btn("Salvar seleção", self.save),
                btn("Exportar PNGs", self.export_png),
                None,
                btn("Abrir no ateliê →", self.finish, "primary"),
            )
        )
        self.source.currentIndexChanged.connect(self.show_source)
        self.refresh()

    def open_clip(self):
        path = QFileDialog.getOpenFileName(
            self, "Adicionar vídeo local", "", "Vídeo (*.mp4 *.mov *.webm *.mkv)"
        )[0]
        if path:
            self.add_clip(path)

    def add_clip(self, path):
        self.stop()
        try:
            clip = run_job(self, "Lendo miniaturas no computador…", lambda: scan(path))
            if self.clips and clip.size != self.clips[0].size:
                return warn(self, "Escolha um clipe com a mesma resolução do primeiro.")
            if len(self.clips) >= 8:
                return warn(self, "Limite de oito clipes por montagem.")
            self.clips.append(clip)
            self.source.addItem(f"{len(self.clips)} · {clip.path.name[:25]}")
            self.source.setCurrentIndex(len(self.clips) - 1)
        except Exception as e:
            warn(self, e)

    def show_source(self, *args):
        self.stop()
        self.raw.clear()
        if not self.clips:
            return
        c = self.clips[self.source.currentIndex()]
        self.info.setText(
            f"{c.size[0]} × {c.size[1]}   ·   {len(c.thumbs)} quadros   ·   {c.fps:g} fps"
        )
        for n, im in enumerate(c.thumbs):
            flag = self.mark.isChecked() and n in c.still
            item = QListWidgetItem(QIcon(pix(im)), f"{n:03}" + ("  ≈" if flag else ""))
            item.setToolTip(
                "Pouca mudança em relação ao anterior" if flag else "Duplo clique para adicionar"
            )
            self.raw.addItem(item)
        self.raw.setCurrentRow(0)

    def display(self, im, title):
        self.caption.setText(title)
        self.screen.setPixmap(
            pix(im).scaled(
                self.screen.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def view_raw(self, n):
        if n >= 0:
            self.stop()
            self.display(
                self.clips[self.source.currentIndex()].thumbs[n],
                f"ORIGINAL   /   {n:03}   ·   miniatura",
            )

    def stop(self):
        self.timer.stop()
        self.play.setText("▶ Reproduzir")

    def change_bg(self, *args):
        self.invalidate()
        self.refresh(self.timeline.currentRow())

    def invalidate(self, *args):
        self.stop()
        self.cache = None
        self.dirty = True

    def suggest(self):
        from savepoint.animacao.video import suggest
        if self.seq and not confirm(self, "Sugerir cortes", "Substituir a seleção atual por quadros com mudanças visuais?"):
            return
        try:
            self.seq = suggest(self.clips, self.ms.value())
            self.invalidate()
            self.refresh()
        except ValueError as err:
            warn(self, str(err))

    def append_selected(self):
        self.append_rows(sorted(i.row() for i in self.raw.selectedIndexes()))

    def append_rows(self, rows):
        if len(self.seq) + len(rows) > 128:
            return warn(self, "O ateliê aceita até 128 quadros. Escolha um trecho menor.")
        c = self.source.currentIndex()
        if rows:
            self.seq.extend((c, n, self.ms.value()) for n in rows)
            self.invalidate()
            self.refresh(len(self.seq) - 1)

    def swap(self):
        i = self.timeline.currentRow()
        n = self.raw.currentRow()
        if i >= 0 and n >= 0:
            self.seq[i] = (self.source.currentIndex(), n, self.seq[i][2])
            self.invalidate()
            self.refresh(i)

    def move(self, delta):
        i = self.timeline.currentRow()
        j = i + delta
        if i >= 0 and 0 <= j < len(self.seq):
            self.seq.insert(j, self.seq.pop(i))
            self.invalidate()
            self.refresh(j)

    def remove(self):
        i = self.timeline.currentRow()
        if i >= 0:
            self.seq.pop(i)
            self.invalidate()
            self.refresh(min(i, len(self.seq) - 1))

    def update_total(self):
        self.total.setText(
            f"Sua sequência: {len(self.seq)} quadros, {sum(x[2] for x in self.seq) / 1000:.2f} s"
        )

    def refresh(self, i=0):
        self.timeline.blockSignals(True)
        self.timeline.clear()
        for c, n, t in self.seq:
            self.timeline.addItem(
                QListWidgetItem(QIcon(pix(self.clips[c].thumbs[n])), f"{c + 1}·{n:03}   {t} ms")
            )
        self.update_total()
        self.timeline.blockSignals(False)
        self.timeline.setCurrentRow(i)

    def selected(self, i):
        if not 0 <= i < len(self.seq):
            return
        self.stop()
        c, n, t = self.seq[i]
        self.ms.blockSignals(True)
        self.ms.setValue(t)
        self.ms.blockSignals(False)
        self.display(
            self.cache.render(i) if self.cache else self.clips[c].thumbs[n],
            f"MONTAGEM   /   {i + 1}   ·   origem {c + 1} / {n:03}",
        )

    def retime(self, t):
        i = self.timeline.currentRow()
        if i >= 0:
            c, n, _ = self.seq[i]
            self.seq[i] = (c, n, t)
            if self.cache:
                self.cache.frames[i].ms = t
            self.dirty = True
            self.timeline.item(i).setText(f"{c + 1}·{n:03}   {t} ms")
            self.update_total()

    def all_times(self):
        self.seq = [(c, n, self.ms.value()) for c, n, _ in self.seq]
        self.invalidate()
        self.refresh()

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        elif self.seq:
            self.play.setText("Ⅱ Pausar")
            self.index = 0
            self.advance()

    def advance(self):
        i = self.index
        c, n, t = self.seq[i]
        self.display(
            self.cache.render(i) if self.cache else self.clips[c].thumbs[n],
            f"{'RECORTE' if self.cache else 'MINIATURAS'}   /   {i + 1} de {len(self.seq)}",
        )
        self.index = (i + 1) % len(self.seq)
        self.timer.start(t)

    def preview(self):
        self.stop()
        if not self.seq:
            return warn(self, "Adicione quadros à montagem primeiro.")
        if not self.cache:
            mode = self.bg.currentIndex()
            try:
                self.cache = run_job(
                    self,
                    "Preparando quadros em resolução original…",
                    lambda: assemble(self.clips, self.seq, mode),
                )
            except Exception as e:
                return warn(self, e)
        for i in range(len(self.seq)):
            self.timeline.item(i).setIcon(
                QIcon(
                    pix(self.cache.render(i)).scaled(
                        106,
                        64,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            )
        self.selected(self.timeline.currentRow())
        return True

    def inspect(self):
        from PySide6.QtWidgets import QScrollArea

        if not self.preview():
            return
        d = QDialog(self)
        d.setWindowTitle("Recorte   /   Tamanho real")
        layout = QVBoxLayout(d)
        v = QScrollArea()
        lab = text("")
        lab.setStyleSheet("background:#48484b")
        v.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.setWidget(lab)
        layout.addWidget(v)
        d.resize(960, 650)
        n = spin(self.timeline.currentRow() + 1, 1, len(self.seq))

        def change(i):
            lab.setPixmap(pix(self.cache.render(i - 1)))
            lab.adjustSize()

        n.valueChanged.connect(change)
        change(n.value())
        layout.addLayout(
            line(
                text("Quadro"),
                n,
                btn("Anterior", n.stepDown),
                btn("Próximo", n.stepUp),
                None,
                btn("Selecionar", d.accept, "primary"),
            )
        )
        if d.exec():
            self.timeline.setCurrentRow(n.value() - 1)

    def export_png(self):
        import tempfile
        from PySide6.QtWidgets import QMessageBox

        if not self.preview():
            return
        dest = QFileDialog.getExistingDirectory(self, "Salvar PNGs em nova pasta")
        if not dest:
            return
        folder = Path(tempfile.mkdtemp(prefix="Montagem-", dir=dest))
        data = recipe(self.clips, self.seq, self.bg.currentIndex())
        doc = self.cache

        def write():
            for i in range(len(doc.frames)):
                doc.render(i).save(folder / f"{i + 1:03}.png")
            import math

            n = len(doc.frames)
            w, h = doc.size
            cols = max(math.ceil(n / (16384 // h)), min(math.ceil(math.sqrt(n)), 16384 // w))
            sheet, meta = doc.sheet(cols)
            sheet.save(folder / "spritesheet.png")
            data.update(largura=doc.size[0], altura=doc.size[1], colunas=sheet.width // doc.size[0])
            (folder / "quadros.json").write_text(json.dumps(data, indent=2), "utf8")
            (folder / "spritesheet.json").write_text(json.dumps(meta, indent=2), "utf8")

        run_job(self, "Gravando PNGs e tempos…", write)
        self.dirty = False
        QMessageBox.information(self, "Montagem exportada", str(folder))

    def finish(self):
        if self.preview():
            self.accept()

    def read(self):
        if not self.clips:
            return warn(self, "Abra primeiro o vídeo correspondente.")
        path = QFileDialog.getOpenFileName(
            self, "Escolha a seleção de quadros", "", "Seleção (*.json)"
        )[0]
        if not path or (
            self.dirty
            and self.seq
            and not confirm(self, "Trocar seleção", "Descartar a montagem atual?")
        ):
            return
        try:
            seq, mode = load_recipe(path, self.clips)
            self.invalidate()
            self.seq = seq
            self.bg.setCurrentIndex(mode)
            self.refresh()
            self.dirty = False
        except Exception as e:
            warn(self, e)

    def save(self):
        if not self.seq:
            return warn(self, "Escolha os quadros primeiro.")
        path = QFileDialog.getSaveFileName(
            self, "Salvar seleção sem incluir os vídeos", "selecao.json", "JSON (*.json)"
        )[0]
        if path:
            try:
                if Path(path).suffix.lower() != ".json":
                    return warn(self, "Salve como .json")
                Path(path).write_text(
                    json.dumps(recipe(self.clips, self.seq, self.bg.currentIndex()), indent=2),
                    encoding="utf8",
                )
                self.dirty = False
            except Exception as e:
                warn(self, e)

    def reject(self):
        self.stop()
        if (
            self.dirty
            and self.seq
            and not confirm(self, "Fechar montagem", "Descartar esta seleção sem salvar?")
        ):
            return
        super().reject()


def open_video(parent):
    d = Montage(parent)
    if d.exec():
        parent.animate_doc(d.cache, d.clips[0].path.stem)
    d.deleteLater()

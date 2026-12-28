"""Área de trabalho, documentos e inspeção de pixels."""

from PySide6.QtCore import Qt, QRect, QTimer
from PySide6.QtGui import QPainter, QPen, QColor, QPixmap, QBrush
from PySide6.QtWidgets import (
    QWidget,
    QTabBar,
    QMessageBox,
    QDialog,
    QVBoxLayout,
    QGraphicsView,
    QGraphicsScene,
    QSizePolicy,
    QSlider,
)
from PIL import Image
from savepoint.widgets import qimage, text, btn, line, spin
from savepoint.atelie.arte import masks, scan_problem


class Desk(QWidget):
    gap = 32

    def __init__(self, e):
        super().__init__()
        self.e = e
        self.rects = []
        self.images = {}

    def arrange(self):
        e = self.e
        vp = e.view.viewport()
        x = vp.width()
        h = max(1, round(max(p.size[1] for p in e.pages) * e.scale))
        self.rects = []
        for page in e.pages:
            w = max(1, round(page.size[0] * e.scale))
            self.rects.append(QRect(x, vp.height(), w, max(1, round(page.size[1] * e.scale))))
            x += w + self.gap
        self.setFixedSize(x - self.gap + vp.width(), 2 * vp.height() + h)
        e.canvas.setGeometry(self.rects[e.pages.index(e.doc)])
        e.board_label.setText(
            f"{e.pages.index(e.doc) + 1}/{len(e.pages)}  •  {e.doc.size[0]} × {e.doc.size[1]} px"
        )
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            for i, rect in enumerate(self.rects):
                if rect.adjusted(0, -24, 0, 0).contains(event.position().toPoint()):
                    self.e.tabs.setCurrentIndex(i)
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        e = self.e
        p = QPainter(self)
        p.fillRect(event.rect(), QColor("#131316"))
        for i, (page, rect) in enumerate(zip(e.pages, self.rects)):
            if not event.rect().intersects(rect.adjusted(-3, -25, 3, 3)):
                continue
            current = page is e.doc
            if not current:
                if page not in self.images:
                    idx = e.sessions[page][0] if page in e.sessions else 0
                    thumb = page.render(idx)
                    thumb.thumbnail((1600, 1600))
                    self.images[page] = qimage(thumb)
                bg = e.bg.currentIndex()
                if bg:
                    p.fillRect(rect, QColor(["", "#f4f4f4", "#151518", "#658971"][bg]))
                else:
                    p.fillRect(rect, QBrush(e.canvas.checker))
                p.drawImage(rect, self.images[page])
            p.setPen(QPen(QColor("#f2b84b" if current else "#798798"), 2 if current else 1))
            p.drawRect(rect.adjusted(-1, -1, 1, 1))
            p.drawText(
                QRect(rect.x(), rect.y() - 25, max(8, rect.width() + 12), 22),
                Qt.AlignmentFlag.AlignVCenter,
                p.fontMetrics().elidedText(page.board_name, Qt.TextElideMode.ElideRight, rect.width() + 10),
            )
        p.end()


class Inspector(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.item = self.scene_.addPixmap(QPixmap())
        self.setDragMode(self.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(self.ViewportAnchor.AnchorUnderMouse)
        self.setMinimumSize(380, 175)
        self.setStyleSheet("background:#303033;border:1px solid #47474a")
        self.setToolTip("Roda para ampliar • arraste para navegar")
        self.first = True

    def put(self, im):
        pm = QPixmap.fromImage(qimage(im))
        self.item.setPixmap(pm)
        self.setSceneRect(self.item.boundingRect())
        if self.first:
            self.first = False
            self.fit()
            QTimer.singleShot(0, self.fit)

    def fit(self):
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom(self, k):
        if 0.005 < self.transform().m11() * k <= 96:
            self.scale(k, k)

    def wheelEvent(self, e):
        self.zoom(1.25 if e.angleDelta().y() > 0 else 0.8)
        e.accept()

    def controls(self):
        return line(
            btn("−", lambda: self.zoom(0.8)),
            btn("+", lambda: self.zoom(1.25)),
            btn("Ajustar", self.fit),
            btn("1:1", self.resetTransform),
            None,
            text("Roda amplia • arraste para mover", "muted"),
        )


def safe_cutout(src, region, mask, segment):
    from PIL import ImageChops

    box = region or (0, 0, *src.size)
    roi = src.crop(box)
    if mask is not None:
        roi.putalpha(ImageChops.multiply(roi.getchannel("A"), mask.crop(box)))
    tight = roi.getbbox()
    if not tight:
        raise ValueError("A área está vazia.")
    im = roi.crop(tight)
    rgb = Image.new("RGBA", im.size, "#eeeeee")
    rgb.alpha_composite(im)
    cut = segment(rgb)
    old = im.getchannel("A")
    alpha = ImageChops.multiply(old, cut.getchannel("A"))
    mass = lambda a: sum(i * count for i, count in enumerate(a.histogram()))
    if mass(alpha) < mass(old) * 0.035 or alpha.getextrema()[1] < 65:
        raise ValueError("A IA eliminaria quase toda a imagem.")
    im.putalpha(alpha)
    out = src.copy()
    out.paste(im, (tight[0] + box[0], tight[1] + box[1]))
    if mask is not None:
        out = Image.composite(out, src, mask)
    return out


class Workspace:
    def setup_files(self):
        self.files = QTabBar()
        self.files.setDrawBase(False)
        self.files.setExpanding(False)
        self.files.setTabsClosable(True)
        self.files.setUsesScrollButtons(True)
        self.files.setMinimumWidth(74)
        self.files.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.files.addTab(self.name.text().replace("&", "&&"))
        self.documents = [None]
        self.active_file = 0
        self.last_saved = None
        self.files.currentChanged.connect(self.change_file)
        self.files.tabCloseRequested.connect(self.close_file)
        self.name.textChanged.connect(self.update_filename)
        self.tabs.hide()

    def update_filename(self):
        self.files.setTabText(self.active_file, (self.name.text() or "Sem título").replace("&", "&&"))

    def stash(self):
        self.documents[self.active_file] = dict(
            title=self.name.text(),
            pages=self.pages,
            sessions=self.sessions,
            doc=self.doc,
            index=self.index,
            layer=self.layer,
            undo_stack=self.undo_stack,
            redo_stack=self.redo_stack,
            base=self.base,
            source=self.source,
            key=self.key,
            dirty=self.dirty,
            region=self.region,
            mask=self.mask,
            lasso=self.lasso,
        )

    def add_file(self, d, title):
        self.documents.append(
            dict(
                title=title,
                pages=[d],
                sessions={},
                doc=d,
                index=0,
                layer=len(d.names) - 1,
                undo_stack=[],
                redo_stack=[],
                base=d.render(),
                source=None,
                key=None,
                dirty=True,
                region=None,
                mask=None,
                lasso=[],
            )
        )
        self.files.addTab(title.replace("&", "&&"))
        self.files.setCurrentIndex(len(self.documents) - 1)

    def change_file(self, i):
        if i < 0 or i == self.active_file:
            return
        self.stop()
        self.stash()
        self.active_file = i
        state = self.documents[i]
        self.documents[i] = None
        for name, value in state.items():
            if name != "title":
                setattr(self, name, value)
        self.name.setText(state["title"])
        self.setWindowTitle("Ateliê   •   " + state["title"])
        self.tabs.blockSignals(True)
        while self.tabs.count():
            self.tabs.removeTab(0)
        for board in self.pages:
            self.tabs.addTab(board.board_name)
        self.tabs.setCurrentIndex(self.pages.index(self.doc))
        self.tabs.blockSignals(False)
        self.stage.images.clear()
        self.choose_tool("Lápis")
        self.rebuild()
        self.show_time(len(self.doc.frames) > 1)
        self.fit()

    def confirm_file(self):
        self.stop()
        if not self.dirty:
            return True
        buttons = QMessageBox.StandardButton
        result = QMessageBox.question(
            self,
            "Fechar documento",
            f"Salvar as alterações de “{self.name.text()}”?",
            buttons.Save | buttons.Discard | buttons.Cancel,
            buttons.Save,
        )
        if result == buttons.Cancel:
            return False
        if result == buttons.Save:
            self.save()
        return True

    def close_file(self, i):
        if len(self.documents) == 1:
            return self.reject()
        self.files.setCurrentIndex(i)
        if not self.confirm_file():
            return
        self.files.setCurrentIndex(i - 1 if i else 1)
        self.files.blockSignals(True)
        self.files.removeTab(i)
        self.files.blockSignals(False)
        self.documents.pop(i)
        self.active_file = self.files.currentIndex()

    def close_all(self):
        for i in range(len(self.documents)):
            self.files.setCurrentIndex(i)
            if not self.confirm_file():
                return
        self.key = self.last_saved
        QDialog.reject(self)

    def grid_label(self):
        from savepoint.atelie.grades import TYPES

        if not self.grid.isChecked():
            self.snap.setChecked(False)
        step, height, every = self.pattern.spacing(self.scale)
        mode = TYPES[self.pattern.kind]
        name = (
            "Terços"
            if self.pattern.kind == 4
            else f"{step:g} px"
            if step == height
            else f"{step:g}×{height:.0f}"
        )
        self.grid.setText(name if self.grid.isChecked() else "Grade")
        self.grid.setToolTip(
            mode
            + " • Apenas visual. "
            + (f"Mostrando uma a cada {every} linhas." if every > 1 and self.pattern.kind != 4 else "")
        )
        self.canvas.update()

    def toggle_snap(self):
        if self.snap.isChecked():
            self.grid.setChecked(True)
            self.notify("Encaixe ativo • formas, seleção, régua e movimento.")
        else:
            self.notify("Encaixe desativado")
        self.grid_label()

    def set_snap(self):
        from savepoint.atelie.grades import configure

        configure(self)

    def read_palettes(self):
        import json

        self.palfile = self.lib.root / "paletas.json"
        self.saved_colors = {}
        try:
            data = json.loads(self.palfile.read_text("utf8"))
            for name, colors in data.items():
                if (
                    isinstance(name, str)
                    and isinstance(colors, list)
                    and 1 <= len(colors) <= 8
                    and all(isinstance(c, str) and QColor(c).isValid() for c in colors)
                ):
                    self.saved_colors[name] = [QColor(c).name() for c in colors]
        except (OSError, ValueError, AttributeError):
            pass
        for name, colors in self.saved_colors.items():
            self.palette.addItem("Minha • " + name, name)
            self.palettes.append(colors)

    def edit_palette(self):
        import json
        from PySide6.QtWidgets import QColorDialog, QLineEdit, QHBoxLayout
        from savepoint.widgets import confirm, warn

        colors = list(self.palettes[self.palette.currentIndex()][:8])
        dlg = QDialog(self)
        dlg.setWindowTitle("Paleta pessoal")
        layout = QVBoxLayout(dlg)
        name = QLineEdit(self.palette.currentData() or "")
        name.setPlaceholderText("Nome da paleta")
        name.setMaxLength(50)
        layout.addWidget(name)
        layout.addWidget(text("Clique numa cor para trocá-la. Salve até oito cores neste perfil."))
        row = QHBoxLayout()
        layout.addLayout(row)

        def change(i):
            c = QColorDialog.getColor(QColor(colors[i]), dlg, "Cor da paleta")
            if c.isValid():
                colors[i] = c.name()
                paint()

        def paint():
            while row.count():
                row.takeAt(0).widget().deleteLater()
            for i, c in enumerate(colors):
                b = btn("", lambda n=i: change(n), tip=c)
                b.setStyleSheet("background:" + c + ";height:28px")
                row.addWidget(b)

        def add():
            if len(colors) < 8:
                colors.append(self.color.name())
                paint()

        def remove():
            if len(colors) > 1:
                colors.pop()
                paint()

        paint()
        layout.addLayout(
            line(
                btn("+ Tinta atual", add),
                btn("Retirar última", remove),
                None,
                btn("Cancelar", dlg.reject),
                btn("Salvar", dlg.accept, "primary"),
            )
        )
        if not dlg.exec():
            return
        title = name.text().strip()
        if not title:
            return warn(self, "Dê um nome à paleta.")
        if title in self.saved_colors and not confirm(
            self, "Atualizar paleta", "Substituir as cores de " + title + "?"
        ):
            return
        self.saved_colors[title] = colors
        tmp = self.palfile.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.saved_colors), "utf8")
        tmp.replace(self.palfile)
        i = self.palette.findData(title)
        if i < 0:
            self.palette.addItem("Minha • " + title, title)
            self.palettes.append(colors)
            i = self.palette.count() - 1
        self.palettes[i] = colors
        self.palette.setCurrentIndex(i)
        self.palette_change()

    def setup_alpha(self):
        self.alpha = spin(100, 0, 100)
        self.alpha.setSuffix("%")
        self.alpha.setKeyboardTracking(False)
        self.fade = QSlider(Qt.Orientation.Horizontal)
        self.fade.setRange(0, 100)
        self.fade.setMinimumWidth(62)
        self.fade.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.alpha.valueChanged.connect(self.change_alpha)
        self.fade.valueChanged.connect(self.change_alpha)
        self.fade.sliderPressed.connect(lambda: setattr(self, "fading", False))
        self.alpha_label = text("Opacidade da camada", "muted")
        self.side.addLayout(line(self.alpha_label, self.fade, self.alpha))

    def sync_alpha(self):
        self.alpha.setToolTip("Opacidade da camada " + self.doc.names[self.layer] + " em todos os quadros")
        self.fade.setToolTip(self.alpha.toolTip())
        for w in (self.alpha, self.fade):
            w.blockSignals(True)
            w.setValue(self.doc.opacity[self.layer])
            w.setEnabled(not self.doc.locked[self.layer])
            w.blockSignals(False)

    def change_alpha(self, pct):
        if self.doc.locked[self.layer]:
            return self.sync_alpha()
        if pct == self.doc.opacity[self.layer]:
            return
        if not self.fade.isSliderDown() or not getattr(self, "fading", False):
            self.remember()
            self.fading = True
        self.doc.opacity[self.layer] = pct
        self.sync_alpha()
        self.refresh()

    def inspect_layer(self):
        import numpy as np

        self.stop()
        src = self.active()
        dots, holes = masks(src)
        nd, nh = int(dots.sum()), int(holes.sum())
        dlg = QDialog(self)
        dlg.setWindowTitle("Inspecionar camada • " + self.doc.names[self.layer])
        dlg.resize(760, 560)
        layout = QVBoxLayout(dlg)
        layout.addWidget(text(f"Laranja • {nd} pontos isolados      Azul • {nh} furos de 1 px", "section"))
        layout.addWidget(
            text(
                "Inspeção da camada antes da opacidade. Confira brilhos e detalhes intencionais.",
                "muted",
                True,
            )
        )
        view = Inspector()
        layout.addWidget(view, 1)
        view.put(scan_problem(src))
        layout.addLayout(view.controls())
        locations = []
        for flags in (dots, holes):
            for y, x in zip(*np.where(flags)):
                locations.append((int(x), int(y)))
                if len(locations) >= 3500:
                    break
            if len(locations) >= 3500:
                break
        state = [-1]
        counter = text("", "muted")

        def go(delta):
            state[0] = (state[0] + delta) % len(locations)
            x, y = locations[state[0]]
            view.resetTransform()
            view.scale(14, 14)
            view.centerOn(x + 0.5, y + 0.5)
            counter.setText(f"{state[0] + 1} de {len(locations)}   •   {x}, {y}")

        if locations:

            def select():
                if state[0] < 0:
                    go(1)
                x, y = locations[state[0]]
                self.clear_rect()
                self.region = (x, y, x + 1, y + 1)
                self.set_scale(16)
                self.view.ensureVisible(self.canvas.x() + 16 * x, self.canvas.y() + 16 * y, 110, 110)
                self.notify("1 pixel selecionado • Ctrl+D desmarca")
                dlg.accept()

            layout.addLayout(
                line(
                    btn("Anterior", lambda: go(-1)),
                    btn("Próximo", lambda: go(1)),
                    counter,
                    None,
                    btn("Selecionar pixel", select, "primary"),
                )
            )
        else:
            layout.addWidget(text("Nenhum ponto isolado ou furo detectado nesta camada."))
        layout.addWidget(btn("Fechar", dlg.reject))
        dlg.exec()
        dlg.deleteLater()

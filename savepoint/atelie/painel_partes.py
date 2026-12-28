"""Edição de blocos em uma cópia da camada ativa."""

from dataclasses import replace
from PIL import ImageChops, Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QPlainTextEdit,
    QInputDialog,
    QCheckBox,
    QApplication,
    QSizePolicy,
)
from PySide6.QtGui import QFontDatabase, QPixmap
from savepoint.widgets import btn, text, line, spin, confirm, warn, qimage
from savepoint.atelie import partes as core


def show_parts(e):
    e.stop()
    if not e.writable():
        return
    d = Parts(e)
    if d.exec() and d.changed:
        e.remember()
        e.frame().layers[e.layer] = d.image
        e.frame().parts = d.working.parts
        e.rebuild()
        e.notify("Partes atualizadas. Ctrl+Z desfaz a sessão. Ctrl+S salva a versão.")
    d.deleteLater()


class Parts(QDialog):
    def __init__(self, e):
        super().__init__(e)
        self.setWindowTitle(
            "Partes e blocos • " + e.doc.names[e.layer] + f" • quadro {e.index + 1}"
        )
        self.resize(1050, min(750, self.screen().availableGeometry().height() - 60))
        self.e = e
        self.image = e.active()
        self.working = replace(e.frame())
        self.changed = False
        self.history = []
        self.shared = core.palette_for(e.doc, e.layer)
        self.node = None
        self.pending = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.preview)
        main = QVBoxLayout(self)
        body = QHBoxLayout()
        main.addLayout(body, 1)
        left = QVBoxLayout()
        body.addLayout(left, 2)
        left.addWidget(text("01   /   PARTES DA CAMADA", "eyebrow"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(self.pick)
        left.addWidget(self.tree, 2)
        left.addWidget(btn("+ Parte da seleção", self.create, "primary"))
        left.addLayout(line(btn("Proteger / liberar", self.lock), btn("Excluir", self.remove)))
        left.addWidget(
            text(
                "Selecione uma área com o retângulo ou laço no ateliê. Escolha a parte pai aqui antes de adicionar. A proteção vale para a grade.",
                "muted",
                True,
            )
        )
        self.overview = text("")
        self.overview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.overview.setMinimumHeight(115)
        left.addWidget(self.overview, 1)
        right = QVBoxLayout()
        body.addLayout(right, 5)
        self.side = spin(32, 1, max(self.image.size))
        self.col = spin(1)
        self.row = spin(1)
        for control in (self.side, self.col, self.row):
            control.valueChanged.connect(self.navigate)
        right.addLayout(
            line(text("Bloco em px"), self.side, text("Coluna"), self.col, text("Linha"), self.row)
        )
        self.use_map = QCheckBox(
            "Agrupar tons pela paleta preparada • mantém alfa e pixels sem edição"
        )
        self.has_map = bool(
            e.doc.prep and e.doc.prep.get("palette") and e.index == 0 and e.layer == 0
        )
        self.use_map.setVisible(self.has_map)
        self.use_map.setChecked(self.has_map)
        self.use_map.toggled.connect(self.change_map)
        right.addWidget(self.use_map)
        self.title = text("", "eyebrow")
        right.addWidget(self.title)
        self.views = []
        previews = QHBoxLayout()
        for caption in ("Original", "Proposta", "Diferenças"):
            lay = QVBoxLayout()
            lab = text("")
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lab.setMinimumSize(104, 105)
            lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            lab.setStyleSheet("background:#18181b")
            lay.addWidget(text(caption, "muted"))
            lay.addWidget(lab, 1)
            previews.addLayout(lay)
            self.views.append(lab)
        right.addLayout(previews, 2)
        right.addWidget(
            text(
                "Grade   •   . transparente    # protegido    espaços para códigos longos    |    Paleta RGBA",
                "muted",
                True,
            )
        )
        self.lines = QPlainTextEdit()
        self.colors = QPlainTextEdit()
        self.colors.setMaximumWidth(200)
        for f in (self.lines, self.colors):
            f.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
            f.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
            f.textChanged.connect(self.modified)
        right.addLayout(line(self.lines, self.colors), 3)
        self.info = text("", "muted", True)
        right.addWidget(self.info)
        right.addLayout(
            line(
                btn(
                    "Copiar grade",
                    lambda: QApplication.clipboard().setText(self.lines.toPlainText()),
                ),
                btn("Descartar texto", self.reset),
                btn("Desfazer bloco", self.undo_block),
                btn("Aplicar bloco", self.apply_block),
            )
        )
        main.addLayout(
            line(
                text("As mudanças só entram no desenho ao concluir.", "muted"),
                None,
                btn("Cancelar", self.reject),
                btn("Concluir", self.finish, "primary"),
            )
        )
        self.populate("*" if self.e.region else "")
        QTimer.singleShot(0, self.preview)

    def populate(self, key):
        self.tree.blockSignals(True)
        self.tree.clear()
        nodes = {"": QTreeWidgetItem(self.tree, ["Camada inteira"])}
        if self.e.region:
            nodes["*"] = QTreeWidgetItem(self.tree, ["Seleção atual"])
        for p in self.working.parts:
            if p.layer == self.e.layer:
                nodes[p.id] = QTreeWidgetItem(
                    nodes[p.parent], [p.name + ("  • protegida" if p.locked else "")]
                )
        for k, n in nodes.items():
            n.setData(0, Qt.ItemDataRole.UserRole, k)
        self.tree.expandAll()
        self.tree.setCurrentItem(nodes[key])
        self.tree.blockSignals(False)
        self.activate(key)

    def activate(self, key):
        self.key = key
        self.node = core.find(self.working.parts, key if key != "*" else "")
        self.bounds = (
            self.node.box
            if self.node
            else self.e.region
            if key == "*"
            else (0, 0, *self.image.size)
        )
        self.navigate(reset=True)

    def pick(self, item, *args):
        if item is None:
            return
        if self.pending and not self.apply_block():
            self.tree.blockSignals(True)
            self.tree.setCurrentItem(self.previous)
            self.tree.blockSignals(False)
            return
        key = item.data(0, Qt.ItemDataRole.UserRole)
        if key != self.key:
            self.activate(key)

    def create(self):
        if self.pending and not self.apply_block():
            return
        name, ok = QInputDialog.getText(self, "Nova parte", "Nome da região")
        if not ok:
            return
        try:
            p = core.add(
                self.working,
                self.e.layer,
                name,
                self.e.region or self.bounds,
                self.e.mask,
                self.node.id if self.node else "",
            )
            self.changed = True
            self.populate(p.id)
        except ValueError as ex:
            warn(self, ex)

    def lock(self):
        if not self.node:
            return warn(self, "Escolha uma parte.")
        if self.pending and not self.apply_block():
            return
        self.working.parts = tuple(
            replace(p, locked=not p.locked) if p == self.node else p for p in self.working.parts
        )
        self.changed = True
        self.populate(self.key)

    def remove(self):
        if not self.node:
            return
        if self.pending and not self.apply_block():
            return
        if not confirm(
            self,
            "Excluir parte",
            "Remover a região e suas subdivisões? Os pixels serão preservados.",
        ):
            return
        removed = {self.key}
        for p in self.working.parts:
            if p.parent in removed:
                removed.add(p.id)
        self.working.parts = tuple(p for p in self.working.parts if p.id not in removed)
        self.changed = True
        self.populate(self.node.parent)

    def navigate(self, *args, reset=False):
        if self.pending and not self.apply_block():
            for c, v in zip((self.side, self.col, self.row), self.position):
                c.blockSignals(True)
                c.setValue(v)
                c.blockSignals(False)
            return
        self.previous = self.tree.currentItem()
        x, y, r, b = self.bounds
        side = self.side.value()
        for c, length in ((self.col, r - x), (self.row, b - y)):
            c.blockSignals(True)
            c.setMaximum((length + side - 1) // side)
            if reset:
                c.setValue(1)
            c.blockSignals(False)
        self.position = side, self.col.value(), self.row.value()
        self.rect = core.tile(self.bounds, side, self.col.value() - 1, self.row.value() - 1)
        self.mask = core.allowed(
            self.working.parts, self.e.layer, self.node.id if self.node else "", self.rect
        )
        if self.key == "*" and self.e.mask is not None:
            self.mask = ImageChops.darker(self.mask, self.e.mask.crop(self.rect).convert("L"))
        self.title.setText(
            f"{r - x} × {b - y} px   /   {self.col.maximum()} × {self.row.maximum()} blocos   /   origem {self.rect[:2]}"
        )
        self.reset()

    def change_map(self, enabled):
        if self.pending and not self.apply_block():
            self.use_map.blockSignals(True)
            self.use_map.setChecked(not enabled)
            self.use_map.blockSignals(False)
            return
        self.reset()

    def reset(self):
        self.reduced = None
        if self.use_map.isChecked():
            from savepoint.ia.preparo import indexed, discrete

            self.reduced = discrete(indexed(self.image.crop(self.rect), self.e.doc.prep["palette"]))
            self.base = core.grid(self.reduced, (0, 0, *self.reduced.size), self.mask)
        else:
            self.base = core.grid(self.image, self.rect, self.mask, self.shared)
        self.lines.setPlainText("\n".join(self.base["linhas"]))
        self.colors.setPlainText("\n".join(f"{k} {v}" for k, v in self.base["paleta"].items()))
        self.pending = False
        self.preview()

    def modified(self):
        self.pending = True
        self.timer.start(170)

    def draw(self, lab, im):
        pm = QPixmap.fromImage(qimage(im))
        lab.setPixmap(
            pm.scaled(
                lab.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
        )

    def preview(self):
        try:
            palette = {}
            for row in self.colors.toPlainText().splitlines():
                if not row.strip():
                    continue
                k, v = row.split()
                if k in palette:
                    raise ValueError("Símbolo repetido.")
                palette[k] = v
            old = self.image.crop(self.rect)
            if self.reduced is None:
                out, n = core.apply(
                    self.image, self.base, self.lines.toPlainText().splitlines(), palette, self.mask
                )
            else:
                import numpy as np

                proposal, _ = core.apply(
                    self.reduced,
                    self.base,
                    self.lines.toPlainText().splitlines(),
                    palette,
                    self.mask,
                )
                if proposal.getchannel("A").tobytes() != self.reduced.getchannel("A").tobytes():
                    raise ValueError("Desmarque Agrupar tons para editar a transparência.")
                delta = np.int16(proposal)[:, :, :3] - np.int16(self.reduced)[:, :, :3]
                patch = np.array(old)
                changed = np.any(delta != 0, axis=2) & (patch[:, :, 3] > 0)
                patch[changed, :3] = np.clip(patch[changed, :3] + delta[changed], 0, 255)
                n = int(np.any(patch != np.asarray(old), axis=2).sum())
                out = self.image.copy()
                out.paste(Image.fromarray(patch), self.rect)
            new = out.crop(self.rect)
            diff = ImageChops.difference(old, new)
            delta = Image.new("L", old.size)
            for channel in diff.split():
                delta = ImageChops.lighter(delta, channel)
            self.draw(self.views[0], old)
            self.draw(self.views[1], new)
            self.draw(self.views[2], delta.point(lambda v: 255 if v else 0))
            from PIL import ImageDraw

            tmp = self.image.copy()
            tmp.thumbnail((235, 140))
            sx, sy = tmp.width / self.image.width, tmp.height / self.image.height
            ImageDraw.Draw(tmp).rectangle(
                tuple(v * (sx if j % 2 == 0 else sy) for j, v in enumerate(self.rect)),
                outline="#f2b84b",
                width=2,
            )
            self.draw(self.overview, tmp)
            self.info.setText(
                f"{n} pixels alterados neste bloco. A paleta editada afeta só este bloco."
            )
            return out, n
        except ValueError as ex:
            self.info.setText("Confira a grade e a paleta • " + str(ex))
            return None

    def apply_block(self):
        result = self.preview()
        if result is None:
            return False
        new, n = result
        if n:
            import numpy as np

            before = np.asarray(self.image.crop(self.rect)).reshape(-1, 4)
            after = np.asarray(new.crop(self.rect)).reshape(-1, 4)
            idx = np.flatnonzero(np.any(before != after, axis=1))
            self.history.append((self.rect, idx.astype("uint32"), before[idx]))
            self.image = new
        self.changed |= bool(n)
        self.reset()
        return True

    def undo_block(self):
        if self.pending:
            self.reset()
            return
        if not self.history:
            return
        import numpy as np

        rect, indices, old = self.history[-1]
        mask = core.allowed(self.working.parts, self.e.layer, "", rect)
        if not np.asarray(mask).ravel()[indices].all():
            return warn(self, "Libere a região protegida para desfazer este bloco.")
        self.history.pop()
        patch = np.array(self.image.crop(rect))
        patch.reshape(-1, 4)[indices] = old
        out = self.image.copy()
        out.paste(Image.fromarray(patch), rect)
        self.image = out
        self.reset()
        self.info.setText(
            f"Bloco desfeito na posição {rect[:2]} • {len(indices)} pixels restaurados."
        )

    def finish(self):
        if self.pending and not self.apply_block():
            return
        self.accept()

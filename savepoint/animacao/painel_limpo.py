"""Tela de Passar a limpo: rascunho, quadro novo e arte aprovada lado a lado."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QCheckBox, QDialog, QListWidgetItem, QVBoxLayout

from savepoint.animacao import limpo
from savepoint.animacao.poses import gallery
from savepoint.atelie.arte import blank, decode
from savepoint.ia.direcao import other
from savepoint.previa import Canvas, MotionView
from savepoint.widgets import btn, combo, confirm, line, qimage, spin, text, warn


def picture(im):
    return QPixmap.fromImage(qimage(im))


class CleanDialog(QDialog):
    def __init__(self, window, item):
        super().__init__(window)
        self.window_, self.lib, self.scope, self.item = window, window.lib, window.scope, item
        self.doc = self.lib.piece(item["id"])
        self.images = [self.doc.render(i) for i in range(len(self.doc.frames))]
        self.action = limpo.action_of(self.lib, item)
        self.loop = self.action in limpo.STEADY
        self.saved = None
        self.setWindowTitle("Passar a limpo   /   " + item["title"])
        room = self.screen().availableGeometry()
        self.resize(min(1240, room.width() - 40), min(820, room.height() - 60))
        self.options = limpo.heroes(self.lib, self.scope, item)
        self.hero = combo([c["title"][:60] for c in self.options])
        self.hero.setToolTip("Dela saem rosto, cores, traço e detalhe")
        self.hero.currentIndexChanged.connect(lambda _: self.show_slot())
        self.views, columns = [], line()
        for title in ("Rascunho • só a pose", "Quadro novo", "Arte aprovada • acabamento"):
            view, tag, col = Canvas(), text(title, "eyebrow"), QVBoxLayout()
            col.addWidget(tag)
            col.addWidget(view, 1)
            columns.addLayout(col, 1)
            self.views.append(view)
        self.strip = gallery(92, True)
        self.strip.setFixedHeight(150)
        self.strip.currentRowChanged.connect(lambda _: self.show_slot())
        self.status = text("", "muted", True)
        self.one = btn("Pedir este quadro ao GPT", lambda: self.ask([self.slot]), "primary")
        self.rest = btn("Pedir os outros quadros", self.ask_rest)
        self.floor = QCheckBox("Pés na mesma linha")
        self.floor.setChecked(self.action in limpo.FIRM)
        self.floor.setToolTip("Desligue em pulo e corrida, quando os pés saem do chão")
        self.steady = QCheckBox("Cabeça firme")
        self.steady.setChecked(self.action in limpo.STEADY)
        self.steady.setToolTip("A cabeça não escorrega para os lados. Desligue em golpe e queda.")
        self.colors = QCheckBox("Cor sem piscar")
        self.colors.setChecked(True)
        self.colors.setToolTip("Aproxima a cor média dos quadros entre si")
        self.rhythm = combo(limpo.RHYTHMS)
        self.rhythm.setToolTip("Golpe segura o preparo e o impacto. Respiração segura as pontas. Dano põe um clarão rápido no impacto.")
        if self.action in ("Socar", "Espada", "Lança", "Chutar"):
            self.rhythm.setCurrentIndex(1)
        elif (found := other(item["title"])) and found[0] == "Dano":
            self.rhythm.setCurrentIndex(3)
        elif self.action == "Repouso":
            self.rhythm.setCurrentIndex(2)
        self.ms = spin(100, 20, 2000)
        self.ms.setSuffix(" ms")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.addWidget(
            text(
                "A folha do GPT vira rascunho da pose. Cada quadro é desenhado de novo sozinho, em tamanho cheio, com o "
                "acabamento da arte aprovada. Comece por um, aprove e só depois peça os outros.",
                "muted", True,
            )
        )
        lay.addLayout(columns, 1)
        told = line(self.status, btn("Atualizar", self.fill, tip="Procura os quadros que chegaram"))
        told.setStretch(0, 1)
        lay.addLayout(told)
        lay.addWidget(self.strip)
        lay.addLayout(line(text("Acabamento de"), self.hero, None, self.rest, self.one))
        lay.addLayout(
            line(
                self.floor, self.steady, self.colors, text("Ritmo"), self.rhythm, self.ms, None,
                btn("Ver montada", self.preview), btn("Guardar animação", self.save),
            )
        )
        self.fill()

    @property
    def slot(self):
        return max(0, self.strip.currentRow())

    def fill(self):
        self.ready = limpo.progress(self.lib, self.item["id"])
        row = self.slot
        self.strip.blockSignals(True)
        self.strip.clear()
        for slot in limpo.slots(len(self.images), self.loop):
            have = self.ready.get(slot, {})
            state = {"Aprovado": "pronto", None: "pedido" if have.get("waiting") else "opcional" if slot % 2 else "rascunho"}.get(
                have.get("state"), "revisar"
            )
            entry = QListWidgetItem(limpo.slot_name(slot, len(self.images)).replace("Quadro ", "").replace("Entre ", "").replace(" e ", "–") + " • " + state)
            entry.setToolTip(limpo.slot_name(slot, len(self.images)))
            entry.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            im = self.fresh(slot) or (None if slot % 2 else self.images[slot // 2])
            small = im.copy() if im is not None else blank((184, 184))
            small.thumbnail((184, 184))
            entry.setIcon(QIcon(picture(small)))
            self.strip.addItem(entry)
        self.strip.setCurrentRow(row)
        self.strip.blockSignals(False)
        total = len(self.images) + sum(1 for s, v in self.ready.items() if s % 2 and v["card"])
        self.ms.setValue(limpo.suggested(self.lib, self.item, self.doc, total))
        self.show_slot()

    def fresh(self, slot):
        key = self.ready.get(slot, {}).get("card")
        return decode(self.lib.original(key)) if key else None

    def show_slot(self):
        slot, count = self.slot, len(self.images)
        pair = [self.images[slot // 2]] + ([self.images[(slot // 2 + 1) % count]] if slot % 2 else [])
        new = self.fresh(slot)
        hero = self.options[self.hero.currentIndex()] if self.options else None
        approved = decode(self.lib.original(hero["id"])) if hero else None
        for view, im in zip(self.views, (limpo.pose_image(pair), new, approved)):
            view.set_image(picture(im.crop(limpo.box(im) or (0, 0, *im.size))) if im is not None else QPixmap())
        have = self.ready.get(slot, {})
        tall = lambda im: (lambda b: b[3] - b[1] if b else 0)(limpo.box(im))
        said = [f"{limpo.slot_name(slot, count)}: rascunho com {tall(pair[0])} pixels de altura"]
        if new is not None:
            said.append(f"novo com {tall(new)}")
        if approved is not None:
            said.append(f"arte aprovada com {tall(approved)}")
        note = ", ".join(said) + "."
        if have.get("waiting"):
            note += " O pedido está aberto. Quando a arte chegar, clique em Atualizar."
        elif slot % 2:
            note += " Desenho do meio: deixa o movimento mais suave. Peça depois dos quadros principais."
        self.status.setText(note)
        self.one.setEnabled(bool(hero) and not have.get("waiting"))
        self.one.setText("Pedir de novo ao GPT" if have.get("card") else "Pedir este desenho ao GPT" if slot % 2 else "Pedir este quadro ao GPT")
        good = any(v["state"] == "Aprovado" for v in self.ready.values())
        self.rest.setEnabled(bool(hero) and good and bool(self.missing()))
        self.rest.setToolTip("" if good else "Aprove um quadro primeiro. Ele vira modelo dos outros.")
        if not hero:
            self.status.setText("Aprove uma arte parada deste personagem no projeto. É dela que sai o acabamento.")

    def missing(self):
        return [
            s for s in range(0, 2 * len(self.images), 2)
            if not self.ready.get(s, {}).get("card") and not self.ready.get(s, {}).get("waiting")
        ]

    def ask_rest(self):
        self.ask(self.missing())

    def ask(self, slots):
        from savepoint.ia.criacao import hand_over
        from savepoint.ia.direcao import grant, shared

        linked = shared(self.lib, self.scope)
        details = f"São {len(slots)} pedido(s), uma imagem cada. O GPT recebe a arte aprovada e o rascunho da pose."
        if not linked:
            details += "\n\nEste projeto passa a ficar disponível aos agentes conectados. Você pode desligar em Agentes e pedidos."
        if not confirm(self, "Mandar ao GPT?", details):
            return
        if not linked:
            grant(self.lib, self.scope, True)
        hero = self.options[self.hero.currentIndex()]
        codes = [limpo.ask(self.lib, self.scope, self.item, s, hero, self.images) for s in slots]
        self.fill()
        hand_over(self, self.lib, codes)

    def result(self):
        """Animação montada com o que já existe. Sem quadro novo, arruma só o rascunho."""
        args = self.floor.isChecked(), self.steady.isChecked(), self.colors.isChecked()
        base, kind = self.ms.value(), self.rhythm.currentText()
        ready, middles = limpo.gather(self.lib, self.item, self.images)
        return limpo.assembled(limpo.build(self.images, ready, middles, *args), base, kind)

    def preview(self):
        try:
            doc = self.result()
        except ValueError as e:
            return warn(self, e)
        frames = [(picture(doc.render(i)), f.ms) for i, f in enumerate(doc.frames)]
        MotionView(self, self.item["title"], frames).exec()

    def save(self):
        done = [s for s, v in self.ready.items() if v["card"]]
        lack = [s for s in range(0, 2 * len(self.images), 2) if s not in done]
        if done and lack and not confirm(
            self, "Ainda faltam quadros",
            "Os que faltam entram com o rascunho, e a diferença de acabamento vai aparecer. Guardar assim mesmo?",
        ):
            return
        try:
            doc = self.result()
        except ValueError as e:
            return warn(self, e)
        data = dict(
            title=self.item["title"][:135] + (" • a limpo" if done else " • alinhada"),
            category="Animação", state="Em revisão",
            notes=f"Montada em Passar a limpo a partir de {self.item['title']}. "
            f"{len(done)} desenho(s) novo(s), {len(doc.frames)} quadros.",
        )
        with self.lib.db:
            self.saved = self.lib._store_piece(self.scope, data, doc)
            member = self.lib.member(self.item["id"])
            if member:
                self.lib._join(self.saved, member)
        self.accept()


def open_clean(window, item):
    d = CleanDialog(window, item)
    d.exec()
    window.load(window.scope, d.saved or item["id"])

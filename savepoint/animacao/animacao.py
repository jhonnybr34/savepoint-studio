"""Direção de animação por texto, com aprovação local antes da geração."""

import re
import json
from dataclasses import replace
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QTabWidget,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QCheckBox,
    QPlainTextEdit,
    QApplication,
    QMessageBox,
    QFileDialog,
    QInputDialog,
    QComboBox,
    QSizePolicy,
)
from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QPixmap, QIcon
from savepoint.widgets import btn, line, text, combo, confirm, warn, run_job, spin, fit
from savepoint.biblioteca.memoria import search_key
from savepoint.animacao.gestos import GROUPS
from savepoint.animacao.poses import Guide, gallery, tile
from savepoint.animacao.modelo_pose import picture
from savepoint.ia.direcao import motion, grant, shared
from savepoint.atelie.arte import decode
from savepoint.animacao import sequencia as seq


def pix(raw):
    pm = QPixmap()
    pm.loadFromData(raw)
    return pm


def show_motion(parent, item=None):
    if parent.scope <= 0:
        options = parent.lib.projects()
        if not options:
            return warn(parent, "Crie um projeto e adicione uma imagem aprovada para começar.")
        names = [f"{r['name']}   ·   {r['id']}" for r in options]
        name, ok = QInputDialog.getItem(parent, "Animação", "Projeto de destino", names, 0, False)
        if not ok:
            return
        parent.load(options[names.index(name)]["id"])
        item = None
    d = Director(parent, item)
    d.exec()
    parent.reload()
    if d.video:
        parent.animate_doc(d.video, "Montagem")
    d.deleteLater()


class Director(QDialog):
    def __init__(self, parent, item=None):
        super().__init__(parent)
        self.lib = parent.lib
        self.scope = parent.scope
        self.focus = item["id"] if item else None
        self.video = None
        self.data = None
        self.running = False
        self.clock = QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.timeout.connect(self.advance)
        self.setWindowTitle("Direção de animação   /   " + self.lib.project(self.scope)["name"])
        self.resize(1100, min(810, self.screen().availableGeometry().height() - 55))
        root = QVBoxLayout(self)
        self.tabs = QTabWidget()
        root.addWidget(self.tabs)
        self.tabs.setStyleSheet(
            "QTabBar::tab{background:#2c2c2f;color:#cad5e7;padding:10px 20px} QTabBar::tab:selected{color:#f2b84b;border-bottom:2px solid #f2b84b} QTabWidget::pane{border:0}"
        )
        from PySide6.QtWidgets import QWidget

        draft = QWidget()
        review = QWidget()
        self.tabs.addTab(draft, "01   Planejar movimento")
        self.tabs.addTab(review, "02   Pedidos e quadros")
        self.tabs.currentChanged.connect(lambda *_: self.stop())
        layout = QVBoxLayout(draft)
        self.goal = QLineEdit()
        self.goal.setMaxLength(2000)
        self.goal.setPlaceholderText(
            "Descreva a ação. Ex.: personagem arremessando um objeto para a direita"
        )
        self.goal.returnPressed.connect(self.plan)
        layout.addLayout(line(self.goal, btn("Montar movimento", self.plan, "primary")))
        self.action = combo(["Detectar ação", *GROUPS])
        self.direction = combo(["Detectar direção", "Direita", "Esquerda"])
        self.mode = combo(["Fases principais", "Início e fim", "Todas as fases"])
        self.personal = QCheckBox("Consultar notas pessoais")
        layout.addLayout(line(self.action, self.direction, self.mode, self.personal))
        middle = QHBoxLayout()
        layout.addLayout(middle, 1)
        left = QVBoxLayout()
        middle.addLayout(left, 4)
        left.addWidget(text("REFERÊNCIAS APROVADAS   /   ATÉ 3", "eyebrow"))
        self.refs = QListWidget()
        self.refs.setIconSize(QSize(62, 48))
        self.refs.setMinimumHeight(90)
        left.addWidget(self.refs, 1)
        self.cards = [
            c for c in self.lib.items(self.scope) if c["thumb"] and c["state"] == "Aprovado"
        ]
        self.auto = QCheckBox("Sugerir pelo nome • primeira imagem define a identidade")
        self.auto.setChecked(True)
        left.addWidget(self.auto)
        self.fill_refs([self.focus])
        self.refs.itemChanged.connect(lambda *_: self.auto.setChecked(False))
        left.addWidget(text("ESTUDOS QUE IRÃO NO PEDIDO   /   EDITÁVEL", "eyebrow"))
        self.notes = QPlainTextEdit()
        self.notes.setPlaceholderText("Revise os trechos antes de aprovar.")
        left.addWidget(self.notes, 1)
        right = QVBoxLayout()
        middle.addLayout(right, 6)
        self.name = text("Escolha o movimento pelo texto", "section")
        self.name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.play = btn("▶ Prévia", self.toggle)
        self.ms = spin(100, 40, 2000)
        self.ms.setSuffix(" ms")
        self.ms.valueChanged.connect(self.time_changed)
        right.addLayout(line(self.name, self.ms, self.play))
        self.board = Guide(self)
        self.board.setMinimumSize(260, 215)
        self.board.setVisible(False)
        self.board.changed.connect(self.stop)
        self.hint = text(
            "O Studio monta a sequência completa. Marque embaixo só as fases que precisam de desenho.",
            "muted",
            True,
        )
        right.addWidget(self.hint)
        right.addWidget(self.board, 1)
        self.placeholder = text("Prévia local   •   Sem consumo de créditos", "muted", True)
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.placeholder.setStyleSheet("background:#18181b;border-radius:9px;padding:12px")
        right.addWidget(self.placeholder, 1)
        self.reuse = combo(["Gerar desenho para esta fase"])
        self.reuse.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        for c in self.cards:
            self.reuse.addItem(QIcon(pix(c["thumb"])), "Usar • " + c["title"], c["id"])
        self.reuse.currentIndexChanged.connect(self.use_card)
        self.reuse.setEnabled(False)
        right.addLayout(line(self.reuse, btn("Restaurar fase", self.reset)))
        self.strip = gallery(86, True)
        self.strip.setFixedHeight(144)
        self.strip.currentRowChanged.connect(self.select)
        self.strip.itemChanged.connect(lambda *_: self.summary())
        layout.addWidget(self.strip)
        self.index = -1
        self.loop = QCheckBox("Fechar ciclo")
        self.info = text("Nenhum pedido enviado", "muted")
        self.info.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.accept_plan = btn("Aprovar e salvar plano →", self.save, "primary")
        self.accept_plan.setEnabled(False)
        layout.addLayout(line(self.info, self.loop, self.accept_plan))
        self.mode.currentIndexChanged.connect(self.choose_keys)
        for obj in [self.action, self.direction]:
            obj.currentIndexChanged.connect(self.stale)
        self.goal.textChanged.connect(self.stale)
        self.personal.toggled.connect(self.stale)
        self.review_setup(review)
        self.poll = QTimer(self)
        self.poll.timeout.connect(self.sync)
        self.poll.start(1500)

    def stale(self, *unused):
        self.stop()
        self.accept_plan.setEnabled(False)
        self.info.setText("Clique em Montar movimento para atualizar.")

    def fill_refs(self, ids):
        self.refs.blockSignals(True)
        self.refs.clear()
        for c in sorted(self.cards, key=lambda c: ids.index(c["id"]) if c["id"] in ids else 999):
            row = QListWidgetItem(QIcon(pix(c["thumb"])), c["title"])
            row.setData(Qt.ItemDataRole.UserRole, c["id"])
            row.setCheckState(Qt.CheckState.Checked if c["id"] in ids else Qt.CheckState.Unchecked)
            self.refs.addItem(row)
        self.refs.blockSignals(False)

    def ids(self):
        return [
            self.refs.item(i).data(Qt.ItemDataRole.UserRole)
            for i in range(self.refs.count())
            if self.refs.item(i).checkState() == Qt.CheckState.Checked
        ]

    def plan(self):
        self.stop()
        req = self.goal.text().strip()
        if not req:
            return warn(self, "Descreva o movimento primeiro.")
        if self.auto.isChecked():
            refs = seq.references(self.lib, self.scope, req, self.focus)
            self.fill_refs([c["id"] for c in refs])
        act = self.action.currentText() if self.action.currentIndex() else motion(req)
        if not act:
            return warn(
                self, "Não reconheci uma das 12 ações. Escolha uma na lista e monte de novo."
            )
        left = self.direction.currentIndex() == 2 or (
            not self.direction.currentIndex() and "esquerd" in search_key(req)
        )
        self.data = seq.plan_data(
            self.lib, self.scope, req, act, self.ids(), left, self.personal.isChecked()
        )
        self.notes.setPlainText(self.data["studies"])
        self.original = self.data["poses"][:]
        self.uses = {}
        self.index = -1
        self.strip.clear()
        self.loop.setChecked(self.data["loop"])
        self.board.show()
        self.placeholder.hide()
        self.reuse.setEnabled(True)
        self.strip.blockSignals(True)
        for i, p in enumerate(self.original):
            it = tile(p, f"{i + 1} · {p.ms} ms")
            it.setCheckState(Qt.CheckState.Unchecked)
            self.strip.addItem(it)
        self.strip.blockSignals(False)
        self.choose_keys()
        self.strip.setCurrentRow(0)
        self.accept_plan.setEnabled(True)
        self.hint.setText(
            f"{act} • {'Esquerda' if left else 'Direita'}   /   Arraste os pontos. Marque as fases a desenhar."
        )
        if not self.ids():
            self.info.setText("Marque a identidade na lista de imagens aprovadas.")

    def choose_keys(self, *args):
        if not self.data:
            return
        keys = seq.indices(self.data["action"], self.mode.currentIndex(), self.strip.count())
        for i in range(self.strip.count()):
            self.strip.item(i).setCheckState(
                Qt.CheckState.Checked if i in keys else Qt.CheckState.Unchecked
            )
        self.summary()

    def keys(self):
        return [
            i
            for i in range(self.strip.count())
            if self.strip.item(i).checkState() == Qt.CheckState.Checked
        ]

    def summary(self):
        if not self.data:
            return
        keys = self.keys()
        pending = sum(i not in self.uses for i in keys)
        self.info.setText(
            f"{len(self.data['poses'])} poses   •   {len(keys)} escolhidas   •   {pending} desenhos novos"
        )

    def use_card(self, *args):
        if self.index < 0:
            return
        self.stop()
        if self.reuse.currentData():
            self.uses[self.index] = self.reuse.currentData()
            self.strip.item(self.index).setCheckState(Qt.CheckState.Checked)
        else:
            self.uses.pop(self.index, None)
        self.summary()

    def flush(self):
        if self.index >= 0 and self.data:
            p = self.board.pose
            if p != self.data["poses"][self.index]:
                self.data["poses"][self.index] = p
                item = self.strip.item(self.index)
                item.setIcon(QIcon(picture(p, 240)))
                item.setText(f"{self.index + 1} · {p.ms} ms")

    def time_changed(self, t):
        if self.index >= 0:
            self.stop()
            self.board.pose = replace(self.board.pose, ms=t)
            self.flush()

    def reset(self):
        if self.index >= 0:
            self.stop()
            self.board.pose = self.original[self.index]
            self.flush()
            self.select(self.index)

    def select(self, i):
        self.flush()
        self.index = i
        if i < 0:
            return
        pose = self.data["poses"][i]
        self.board.pose = pose
        self.board.update()
        self.name.setText(f"{i + 1:02}   {pose.name}")
        self.ms.blockSignals(True)
        self.ms.setValue(pose.ms)
        self.ms.blockSignals(False)
        self.reuse.blockSignals(True)
        self.reuse.setCurrentIndex(max(0, self.reuse.findData(self.uses.get(i))))
        self.reuse.blockSignals(False)

    def stop(self):
        self.running = False
        self.clock.stop()
        self.play.setText("▶ Prévia")
        self.board.controls = True
        self.board.update()

    def toggle(self):
        if self.running:
            return self.stop()
        if not self.data:
            return
        self.flush()
        self.running = True
        self.board.controls = False
        self.play.setText("Ⅱ Pausar")
        self.strip.setCurrentRow(0)
        self.board.update()
        self.clock.start(self.board.pose.ms)

    def advance(self):
        i = self.index + 1
        if i >= self.strip.count() and not self.loop.isChecked():
            return self.stop()
        self.strip.setCurrentRow(i % self.strip.count())
        self.clock.start(self.board.pose.ms)

    def save(self):
        self.stop()
        self.flush()
        keys = self.keys()
        if len(keys) < 2:
            return warn(self, "Escolha pelo menos duas fases.")
        if not 1 <= len(self.ids()) <= 3:
            return warn(self, "Marque de uma a três referências aprovadas.")
        if len(self.notes.toPlainText()) > 6000:
            return warn(self, "Reduza os estudos a 6.000 caracteres.")
        self.data.update(
            keys=keys, refs=self.ids(), studies=self.notes.toPlainText(), loop=self.loop.isChecked()
        )
        key = seq.create(
            self.lib, self.scope, self.data, {i: k for i, k in self.uses.items() if i in keys}
        )
        self.plans_reload(key)
        self.tabs.setCurrentIndex(1)
        self.accept_plan.setEnabled(False)
        self.info.setText("Plano salvo. Monte novamente para criar outra versão.")

    def review_setup(self, page):
        l = QVBoxLayout(page)
        self.plans = combo([])
        self.plans.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.plans.setMinimumContentsLength(25)
        self.plans.currentIndexChanged.connect(self.refresh)
        l.addLayout(
            line(
                text("PLANO LOCAL", "eyebrow"),
                self.plans,
                btn("Atualizar", lambda: self.plans_reload(self.plans.currentData())),
                btn("Excluir plano", self.drop),
            )
        )
        self.state = text("", "muted", True)
        l.addWidget(self.state)
        self.frames = gallery(108, True)
        self.frames.setFixedHeight(163)
        self.frames.currentRowChanged.connect(self.detail)
        l.addWidget(self.frames)
        labels = QHBoxLayout()
        pictures = QHBoxLayout()
        self.views = []
        for label in ["Identidade", "Pose escolhida", "Resultado"]:
            labels.addWidget(text(label, "section"), 1)
            lab = text("—")
            lab.setMinimumSize(120, 120)
            lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
            lab.setStyleSheet("background:#18181b;border-radius:8px")
            lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pictures.addWidget(lab, 1)
            self.views.append(lab)
        l.addLayout(labels)
        l.addLayout(pictures, 1)
        self.detail_text = text("", "muted", True)
        l.addWidget(self.detail_text)
        l.addLayout(
            line(
                btn("Ver descrição", self.show_prompt),
                btn("Usar aprovada", self.pick_card),
                None,
                btn("Recusar", lambda: self.decide("Recusado")),
                btn("Aprovar quadro", lambda: self.decide("Aprovado"), "primary"),
            )
        )
        self.provider = combo(["Agente MCP • copiar instrução", "OpenAI • API de imagens"])
        self.send = btn("Criar pedidos", self.issue, "primary")
        self.provider.currentIndexChanged.connect(
            lambda i: self.send.setText("Gerar pela API" if i else "Criar pedidos")
        )
        l.addLayout(line(self.provider, self.send, btn("Copiar pendentes", self.copy_pending)))
        l.addLayout(
            line(
                btn("Exportar fases + sequência", self.export),
                btn("Abrir no ateliê", self.open_keys),
                btn("Importar vídeos e sugerir cortes", self.movies),
            )
        )
        self.interpolation = combo(["Pixel • cores originais", "Suave • mistura local"])
        self.guided = QCheckBox("Usar guias")
        self.guided.setChecked(True)
        self.on_approval = QCheckBox("Ao aprovar a última fase")
        self.build_button = btn("Montar intermediários", self.build_local, "primary")
        l.addLayout(line(self.interpolation, self.guided, self.on_approval, self.build_button))
        self.rows = []
        self.version = 0
        self.plans_reload()

    def plans_reload(self, focus=None):
        self.plans.blockSignals(True)
        self.plans.clear()
        for r in self.lib.db.execute(
            "SELECT id,payload FROM sequences WHERE project=? ORDER BY id DESC", (self.scope,)
        ):
            d = json.loads(r["payload"])
            self.plans.addItem(f"#{r[0]}   {d['action']}   •   {d['goal'][:80]}", r[0])
        if focus:
            self.plans.setCurrentIndex(self.plans.findData(focus))
        self.plans.blockSignals(False)
        self.refresh()

    def sync(self):
        if (
            self.tabs.currentIndex() == 1
            and self.lib.db.execute("PRAGMA data_version").fetchone()[0] != self.version
        ):
            self.plans_reload(self.plans.currentData())

    def refresh(self, *args):
        self.version = self.lib.db.execute("PRAGMA data_version").fetchone()[0]
        key = self.plans.currentData()
        i = max(0, self.frames.currentRow())
        self.frames.clear()
        self.rows = []
        self.send.setEnabled(False)
        self.build_button.setEnabled(False)
        if not key:
            self.state.setText("Monte e aprove um plano na primeira aba.")
            for lab in self.views:
                lab.setText("—")
            self.detail_text.clear()
            return
        self.record = seq.read(self.lib, self.scope, key)
        self.rows = seq.status(self.lib, self.scope, key)
        pending = 0
        for r in self.rows:
            phase = r["phase"]
            pose = self.record["poses"][phase]
            state = r["state"] or ("No MCP" if r["request"] else "A gerar")
            if state in ("Recusado", "A gerar"):
                pending += 1
            pm = pix(r["thumb"]) if r["thumb"] else picture(pose, 200)
            self.frames.addItem(QListWidgetItem(QIcon(pm), f"{phase + 1} · {state}"))
        self.send.setEnabled(bool(pending))
        self.build_button.setEnabled(
            bool(self.rows) and all(r["state"] == "Aprovado" for r in self.rows)
        )
        self.state.setText(
            f"{pending} para gerar   •   {sum(bool(r['request']) for r in self.rows)} no MCP   •   {sum(r['state'] == 'Aprovado' for r in self.rows)} aprovados de {len(self.rows)}. O MCP aguarda a instrução no agente."
        )
        self.frames.setCurrentRow(min(i, len(self.rows) - 1))

    def current(self):
        i = self.frames.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def detail(self, *args):
        row = self.current()
        if row is None:
            return
        phase = row["phase"]
        pose = self.record["poses"][phase]
        identity = self.lib.db.execute(
            "SELECT thumb FROM cards WHERE id=? AND scope=? AND state='Aprovado'",
            (self.record["refs"][0], self.scope),
        ).fetchone()
        for lab, pm in zip(
            self.views,
            [
                pix(identity[0]) if identity else None,
                picture(pose, 420),
                pix(row["thumb"]) if row["thumb"] else None,
            ],
        ):
            if pm:
                lab.setPixmap(
                    fit(pm, lab.width(), lab.height())
                )
            else:
                lab.setText("Sem imagem")
        self.detail_text.setText(
            f"{pose.name}   •   {pose.ms} ms   •   "
            + (row["title"] or row["request"] or "Aguardando geração ou arte aprovada")
        )

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "rows"):
            QTimer.singleShot(0, self.detail)

    def show_prompt(self):
        row = self.current()
        if row is None:
            return
        d = QDialog(self)
        d.setWindowTitle("Descrição e referências da fase")
        d.resize(650, 520)
        l = QVBoxLayout(d)
        v = QPlainTextEdit()
        v.setReadOnly(True)
        v.setPlainText(seq.briefing(self.lib, self.scope, self.record, row["phase"]))
        l.addWidget(v)
        l.addWidget(btn("Voltar", d.accept))
        d.exec()

    def pick_card(self):
        row = self.current()
        if row is None:
            return
        approved = [
            it for it in self.lib.items(self.scope) if it["thumb"] and it["state"] == "Aprovado"
        ]
        if not approved:
            return warn(self, "Nenhuma imagem aprovada neste projeto.")
        labels = [f"{c['title']}   #{c['id']}" for c in approved]
        name, ok = QInputDialog.getItem(
            self, "Reutilizar arte", "Imagem para esta fase", labels, 0, False
        )
        if ok:
            seq.attach(
                self.lib,
                self.scope,
                self.plans.currentData(),
                row["phase"],
                approved[labels.index(name)]["id"],
            )
            self.refresh()

    def decide(self, state):
        r = self.current()
        if r is None or r["state"] != "Em revisão":
            return warn(self, "Selecione um quadro em revisão.")
        if (
            state == "Aprovado"
            and shared(self.lib, self.scope)
            and not confirm(
                self, "Aprovar imagem", "Agentes vinculados poderão consultar esta ficha. Aprovar?"
            )
        ):
            return
        with self.lib.db:
            self.lib.db.execute(
                "UPDATE cards SET state=? WHERE scope=? AND id=? AND state='Em revisão'",
                (state, self.scope, r["card"]),
            )
        self.refresh()
        if self.on_approval.isChecked() and self.build_button.isEnabled():
            self.build_local()

    def build_local(self):
        from savepoint.ia.agentes_arte import finish

        key = self.plans.currentData()
        if not key:
            return
        self.poll.stop()
        try:
            card, report = finish(
                self.lib,
                self.scope,
                key,
                self.interpolation.currentIndex() == 0,
                self.guided.isChecked(),
                lambda f: run_job(self, "Calculando trajetórias e conferindo diferenças…", f),
            )
            if confirm(
                self,
                "Animação local • em revisão",
                f"Ficha {card} • divergência indica diferenças entre as duas estimativas, não uma nota de qualidade. Confira os apoios e áreas ocultas.\n{report}\nAbrir no ateliê?",
            ):
                self.video = self.lib.piece(card)
                self.accept()
        except ValueError as exc:
            warn(self, exc)
        finally:
            self.poll.start(1500)

    def copy_pending(self):
        from savepoint.ia.criacao import hand_over

        codes = [r["request"] for r in self.rows if r["request"]]
        if not codes:
            return warn(self, "Nenhum pedido pendente.")
        hand_over(self, self.lib, codes)

    def issue(self):
        key = self.plans.currentData()
        if not key:
            return
        tasks = list(seq.jobs(self.lib, self.scope, key))
        if not tasks:
            return self.refresh()
        refs = [seq.approved(self.lib, self.scope, k) for k in self.record["refs"]]
        detail = (
            f"{len(tasks)} desenhos. Cada pedido inclui a descrição, estudos revisados, seu guia e estas imagens: "
            + ", ".join(r["title"] for r in refs)
        )
        if not self.provider.currentIndex():
            if not confirm(
                self,
                "Disponibilizar pedidos por MCP?",
                detail
                + "\nAgentes vinculados podem consultar a direção, fichas aprovadas e pedidos. O projeto será vinculado.",
            ):
                return
            if not shared(self.lib, self.scope):
                grant(self.lib, self.scope, True)
            seq.queue(self.lib, self.scope, key)
            self.refresh()
            self.copy_pending()
            return
        from savepoint.ia.gerador import generate
        from savepoint.ia.criacao import credentials

        cred = credentials(self)
        if not cred or not confirm(
            self,
            "Confirmar lote pago na OpenAI",
            detail + f"\nModelo {cred[1]}. Cada imagem pode gerar cobrança. Enviar o lote?",
        ):
            return
        token, model = cred
        for n, (i, title, prompt, guide) in enumerate(tasks, 1):
            if n > 1 and QApplication.instance().closingDown():
                break
            images = [seq.approved(self.lib, self.scope, k)["png"] for k in self.record["refs"]] + [
                guide
            ]
            try:
                im = run_job(
                    self,
                    f"Gerando {n} de {len(tasks)} • {title}",
                    lambda: generate(
                        prompt, token, model, images, size="1024x1024", transparent=True
                    ),
                )
                seq.save_output(self.lib, self.scope, key, i, title, prompt, im)
            except Exception as e:
                warn(self, f"Lote interrompido. Os quadros já recebidos continuam em revisão. {e}")
                break
            self.refresh()

    def drop(self):
        key = self.plans.currentData()
        if key and confirm(
            self,
            "Remover plano",
            "Cancelar pedidos pendentes e excluir o plano? As artes já recebidas permanecem no projeto.",
        ):
            with self.lib.db:
                self.lib.db.execute(
                    "DELETE FROM sequences WHERE id=? AND project=?", (key, self.scope)
                )
            self.plans_reload()

    def export(self):
        if not self.rows:
            return
        dest = QFileDialog.getExistingDirectory(self, "Criar pasta de quadros aprovados")
        if dest:
            path = seq.export_pairs(self.lib, self.scope, self.plans.currentData(), dest)
            QMessageBox.information(self, "Quadros originais e ordem dos clipes", str(path))

    def open_keys(self):
        from savepoint.atelie.arte import Piece, Frame, check_size

        if not self.rows:
            return
        imgs = []
        for r in self.rows:
            im = decode(seq.approved(self.lib, self.scope, r["card"])["png"])
            check_size(im.size, len(self.rows))
            if imgs and im.size != imgs[0].size:
                return warn(self, "Use imagens com o mesmo tamanho para manter o registro.")
            imgs.append(im)
        doc = Piece(imgs[0])
        doc.frames = []
        for j, r in enumerate(self.rows):
            end = self.rows[j + 1]["phase"] if j + 1 < len(self.rows) else len(self.record["poses"])
            doc.frames.append(
                Frame([imgs[j]], sum(p.ms for p in self.record["poses"][r["phase"] : end]))
            )
        self.video = doc
        self.accept()

    def movies(self):
        from savepoint.animacao.montagem import Montage

        paths = QFileDialog.getOpenFileNames(
            self,
            "Escolha até oito clipes numerados em ordem",
            "",
            "Vídeo (*.mp4 *.mov *.mkv *.webm)",
        )[0]
        if not paths:
            return
        if len(paths) > 8:
            return warn(self, "Escolha até oito clipes por montagem.")
        d = Montage(self)
        for path in sorted(
            paths,
            key=lambda s: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", s)],
        ):
            d.add_clip(path)
        if not d.clips:
            return
        d.suggest()
        if d.exec():
            self.video = d.cache
            self.accept()
        d.deleteLater()

"""Página do personagem: poses e direções juntas, o que falta e a exportação para o jogo."""

import json
import re
import unicodedata
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QGridLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QCheckBox, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from savepoint.animacao.exportar import LOOPS, chosen
from savepoint.animacao.jogo import KINDS
from savepoint.animacao.versoes import OPPOSITE, Dye, DyeDialog, Hits, NewLook, mirrored, recipe_of
from savepoint.atelie.conferencia import shades
from savepoint.biblioteca.memoria import FACINGS
from savepoint.widgets import btn, combo, confirm, form, line, run_job, safe, text, warn

ACTIONS = ["Parado", "Andar", "Correr", "Atacar", "Pular", "Levar dano", "Morrer"]
BASIC = ["Parado", "Andar", "Atacar"]
WAYS = {
    "Um lado só": ("Direita",),
    "Dois lados": ("Direita", "Esquerda"),
    "4 direções": FACINGS[:4],
    "8 direções": FACINGS,
}
DOING = {
    "Parado": "em pose parada, de pé", "Andar": "andando", "Correr": "correndo", "Atacar": "atacando",
    "Pular": "pulando", "Levar dano": "levando dano", "Morrer": "caindo sem forças",
}
SEEN = {
    "Frente": "em vista de frente", "Costas": "em vista de costas",
    "Direita": "de lado, olhando para a direita", "Esquerda": "de lado, olhando para a esquerda",
    "Frente direita": "de frente, na diagonal para a direita", "Frente esquerda": "de frente, na diagonal para a esquerda",
    "Costas direita": "de costas, na diagonal para a direita", "Costas esquerda": "de costas, na diagonal para a esquerda",
}


def order(name, action, facing):
    """Começo da descrição. O artista completa antes de mandar."""
    return f"{name} {DOING.get(action, 'fazendo a ação ' + action.lower())}, {SEEN[facing]}."


def best(members):
    """Ficha que representa cada ação e direção: a aprovada mais nova ou, sem ela, a última em revisão."""
    out = {}
    for m in members:
        spot = m["action"], m["facing"]
        if m["state"] == "Recusado":
            continue
        if spot not in out or (m["state"] == "Aprovado" and out[spot]["state"] != "Aprovado"):
            out[spot] = m
    return out


def folders(lib, scope, items):
    """{personagem: fichas dele}, na ordem ação, direção e mais nova.

    Entra o que foi posto no personagem e a arte cujo título começa com o nome dele, como "Nome • correr".
    Ficha da categoria Personagem já abre a pasta dela.
    """
    first = lambda i: re.split(r" [•·] ", i["title"])[0].strip()
    own = {m["card"]: m for m in lib.members(scope)}
    names = {}
    for m in own.values():
        names.setdefault(m["name"].casefold(), m["name"])
    for i in items:
        if i["category"] == "Personagem" and i["thumb"] and i["id"] not in own and first(i):
            names.setdefault(first(i).casefold(), first(i))
    out = {n: [] for n in sorted(names.values(), key=str.casefold)}
    for i in items:
        name = own[i["id"]]["name"] if i["id"] in own else first(i)
        if i["thumb"] and name.casefold() in names:
            out[names[name.casefold()]].append(i)
    place = lambda row, v: row.index(v) if v in row else len(row)
    for cards in out.values():
        cards.sort(key=lambda i: (
            (place(ACTIONS, own[i["id"]]["action"]), place(FACINGS, own[i["id"]]["facing"]), -i["id"])
            if i["id"] in own else (99, 0, -i["id"])
        ))
    return out


def references(members, look, action, facing):
    """Até três artes aprovadas que servem de base, da mais importante para a menos."""
    good = [m for m in members if m["state"] == "Aprovado"]

    def still(which):
        rows = [m for m in good if m["look"] == which and m["action"] == "Parado"]
        return min(rows, key=lambda m: (m["facing"] != facing, m["facing"] != "Frente"), default=None)

    def find(which, *actions):
        return next((m for a in actions for m in good if (m["look"], m["facing"], m["action"]) == (which, facing, a)), None)

    others = list(dict.fromkeys(m["action"] for m in good))
    if look == "Normal":
        first = still("Normal")
        # Sem a pose parada nesta direção, outra ação mostra como ele é deste lado.
        picks = [first, None if first and first["facing"] == facing else find("Normal", *others)]
    else:
        # A própria versão manda na aparência. A normal mostra a mesma cena sem a mudança.
        picks = [still(look), find("Normal", action, *others) or still("Normal")]
    out = []
    for m in picks:
        if m and m not in out:
            out.append(m)
    return out


HINTS = {
    "Andar": ("andar", "andando", "caminha", "walk"), "Correr": ("corre", "corrida", "run"),
    "Atacar": ("ataca", "ataque", "golpe", "attack"), "Pular": ("pula", "pulo", "salto", "jump"),
    "Levar dano": ("dano", "hurt"), "Morrer": ("morre", "morte", "death"),
}
SIDES = {
    "Costas": ("costas", "back"), "Esquerda": ("esquerda", "left"), "Direita": ("direita", "right"),
}


def guess(item):
    """Ação e direção mais prováveis pelo título. O artista confere antes de confirmar."""
    plain = unicodedata.normalize("NFD", item["title"].casefold())
    words = "".join(c if c.isalnum() else " " for c in plain if not unicodedata.combining(c)).split()

    def find(table, default):
        return next((k for k, starts in table.items() if any(w.startswith(starts) for w in words)), default)

    return find(HINTS, "Andar" if item["category"] == "Animação" else "Parado"), find(SIDES, "Frente")


class Gather(QDialog):
    """Escolhe várias fichas do mesmo personagem de uma vez."""

    def __init__(self, parent, rows, name):
        super().__init__(parent)
        self.setWindowTitle("Pôr fichas prontas")
        self.resize(780, 600)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        self.name = QLineEdit(name)
        self.name.setMaxLength(80)
        self.name.setPlaceholderText("Nome do personagem")
        lay.addWidget(self.name)
        lay.addWidget(text("Marque as fichas deste personagem e confira o que cada uma mostra.", "muted", True))
        host = QWidget()
        host.setObjectName("clear")
        grid = QGridLayout(host)
        grid.setColumnStretch(1, 1)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.rows = []
        for n, item in enumerate(rows):
            pic = QPixmap()
            pic.loadFromData(item["thumb"])
            face = text("")
            face.setFixedSize(56, 56)
            face.setPixmap(pic.scaled(56, 56, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            box = QCheckBox(item["title"][:44])
            box.setToolTip(f"{item['title']} · {item['state']}")
            action, facing = combo(ACTIONS), combo(FACINGS)
            action.setEditable(True)
            for w, value in zip((action, facing), guess(item)):
                w.setCurrentText(value)
                w.setEnabled(False)
                box.toggled.connect(w.setEnabled)
            box.toggled.connect(self.check)
            for col, w in enumerate((face, box, action, facing)):
                grid.addWidget(w, n, col)
            self.rows.append((item["id"], box, action, facing))
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(host)
        lay.addWidget(area, 1)
        self.go = btn("Pôr no personagem", self.accept, "primary")
        lay.addLayout(line(None, btn("Cancelar", self.reject), self.go))
        self.name.textChanged.connect(self.check)
        self.check()

    def check(self, *_):
        self.go.setEnabled(bool(self.name.text().strip()) and bool(self.chosen()))

    def chosen(self):
        return [(k, a.currentText().strip() or "Parado", f.currentText()) for k, box, a, f in self.rows if box.isChecked()]


def assign(window, item):
    """Diz de qual personagem é a ficha, o que ele faz e para onde olha."""
    lib, scope = window.lib, window.scope
    row = lib.member(item["id"])
    names = sorted({m["name"] for m in lib.members(scope)}, key=str.casefold)
    looks = list(dict.fromkeys(["Normal", *(m["look"] for m in lib.members(scope))]))
    name, action, facing, look = combo(names), combo(ACTIONS), combo(FACINGS), combo(looks)
    for w in (name, action, look):
        w.setEditable(True)
    name.setMinimumWidth(230)
    name.lineEdit().setPlaceholderText("Nome do personagem")
    name.setCurrentText(row[0] if row else item["title"].split(" • ")[0][:80])
    action.setCurrentText(row[1] if row else "Andar" if item["category"] == "Animação" else "Parado")
    facing.setCurrentText(row[2] if row else "Frente")
    look.setCurrentText(row[3] if row else "Normal")
    if not form(window, "Pôr num personagem", [("Personagem", name), ("O que ele faz", action), ("Para onde olha", facing), ("Versão", look)]):
        return False
    # O mesmo nome com outra maiúscula continua sendo o mesmo personagem.
    typed = name.currentText().strip()
    typed = next((n for n in names if n.casefold() == typed.casefold()), typed)
    act = action.currentText().strip()
    act = next((a for a in ACTIONS if a.casefold() == act.casefold()), act)
    kind = look.currentText().strip() or "Normal"
    kind = next((k for k in looks if k.casefold() == kind.casefold()), kind)
    lib.join(item["id"], (typed, act, facing.currentText(), kind))
    return typed


class Cast(QDialog):
    def __init__(self, window, name=None):
        super().__init__(window)
        self.window_, self.lib, self.scope = window, window.lib, window.scope
        self.focus = None
        self.extra = {}
        self.setWindowTitle("Personagens")
        self.resize(1060, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        self.who = combo([])
        self.who.setMinimumWidth(230)
        self.way = combo(list(WAYS))
        self.way.setToolTip("Quantas direções o seu jogo usa")
        self.look = combo(["Normal"])
        self.look.setMinimumWidth(150)
        self.look.setToolTip("A mesma personagem com outra cor, roupa, cabelo ou rosto")
        self.fresh = btn("Nova versão", self.new_look)
        lay.addLayout(line(self.who, btn("Novo personagem", self.new), btn("Pôr fichas prontas", self.gather), self.look, self.fresh, None, text("O jogo usa", "muted"), self.way))
        self.note = text("", "muted", True)
        lay.addWidget(self.note)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        lay.addWidget(self.area, 1)
        self.more = btn("Outra ação", self.another)
        self.ready = btn("Exportar para o jogo", self.export, "primary", "Uma folha com tudo, para qualquer engine")
        self.play = btn("Testar no jogo", self.trial, "", "Anda com ele numa prévia do seu jogo")
        lay.addLayout(line(self.more, btn("Ficha do jogo", self.game), None, btn("Fechar", self.reject), self.play, self.ready))
        self.names = sorted({m["name"] for m in self.lib.members(self.scope)}, key=str.casefold)
        if name and name not in self.names:
            # Pasta aberta só pelo título: o personagem começa vazio e o artista põe as fichas.
            self.names.append(name)
        self.who.addItems(self.names)
        if name in self.names:
            self.who.setCurrentText(name)
        self.who.currentIndexChanged.connect(self.pick)
        self.look.currentIndexChanged.connect(self.show_grid)
        self.way.currentIndexChanged.connect(self.show_grid)
        self.pick()

    def every(self):
        """Fichas do personagem em todas as versões."""
        return [m for m in self.lib.members(self.scope) if m["name"] == self.who.currentText()]

    def mine(self):
        return [m for m in self.every() if m["look"] == self.look.currentText()]

    def label(self):
        look = self.look.currentText()
        return self.who.currentText() + ("" if look == "Normal" else " " + look)

    def pick(self, *_):
        """Começa pelo menor número de direções que mostra tudo o que já existe."""
        looks = list(self.lib.looks(self.scope, self.who.currentText())) if self.who.currentText() else ["Normal"]
        self.look.blockSignals(True)
        self.look.clear()
        self.look.addItems(looks)
        self.look.blockSignals(False)
        used = {m["facing"] for m in self.every()}
        fits = next(n for n, (_, f) in enumerate(WAYS.items()) if used <= set(f))
        if game := self.lib.game(self.scope):
            fits = max(fits, list(WAYS).index(game["ways"])) if game["ways"] in WAYS else fits
        self.way.blockSignals(True)
        self.way.setCurrentIndex(fits)
        self.way.blockSignals(False)
        self.show_grid()

    def show_grid(self, *_):
        name = self.who.currentText()
        for w in (self.way, self.more, self.ready, self.play, self.look, self.fresh):
            w.setEnabled(bool(name))
        host = QWidget()
        host.setObjectName("clear")
        grid = QGridLayout(host)
        grid.setSpacing(8)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.cells = {}
        if not name:
            self.note.setText(
                "Aqui ficam juntas a pose parada, as ações e as direções de cada personagem. Já tem as artes? Clique "
                "em Pôr fichas prontas. Vai começar do zero? Clique em Novo personagem."
            )
            self.area.setWidget(host)
            return
        members = self.mine()
        found = best(members)
        facings = list(WAYS[self.way.currentText()])
        # Direção usada por alguma ficha nunca some da tela.
        facings += [f for f in FACINGS if f not in facings and any(k[1] == f for k in found)]
        actions = list(dict.fromkeys(BASIC + [m["action"] for m in reversed(self.every())] + self.extra.get(name, [])))
        for col, f in enumerate(facings, 1):
            grid.addWidget(text(f, "section"), 0, col, Qt.AlignmentFlag.AlignCenter)
        for row, a in enumerate(actions, 1):
            grid.addWidget(text(a, "section"), row, 0)
            for col, f in enumerate(facings, 1):
                cell = self.cell(a, f, found.get((a, f)))
                self.cells[a, f] = cell
                grid.addWidget(cell, row, col)
        self.area.setWidget(host)
        total = len(actions) * len(facings)
        have = sum((a, f) in found for a in actions for f in facings)
        waiting = sum(m["state"] != "Aprovado" for m in found.values())
        self.note.setText(
            f"{have} de {total} prontas ou em revisão."
            + (f" {waiting} para revisar." if waiting else "")
            + " Clique num espaço vazio para pedir ou para usar uma ficha que você já tem."
        )
        self.ready.setEnabled(any(m["state"] == "Aprovado" for m in found.values()))
        self.play.setEnabled(bool(found))

    def cell(self, action, facing, member):
        b = QToolButton()
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFixedSize(112, 124)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        if member:
            pic = QPixmap()
            pic.loadFromData(member["thumb"])
            small = max(pic.width(), pic.height()) <= 200
            pic = pic.scaled(
                96, 88, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation if small else Qt.TransformationMode.SmoothTransformation,
            )
            b.setIcon(QIcon(pic))
            b.setIconSize(QSize(96, 88))
            b.setText(("Aprovado" if member["state"] == "Aprovado" else "Para revisar") + (" • golpe" if self.lib.hits(member["card"]) else ""))
            b.setToolTip(safe(member["title"]))
            b.clicked.connect(lambda: self.filled(b, member))
        else:
            b.setText("+ Falta")
            b.setToolTip(f"{action}, {facing.lower()}")
            b.clicked.connect(lambda: self.empty(b, action, facing))
        return b

    def pop(self, b, *entries):
        menu = QMenu(b)
        for name, fn in entries:
            menu.addAction(name, fn)
        menu.exec(b.mapToGlobal(b.rect().bottomLeft()))

    def filled(self, b, member):
        # Parado, andar e correr não acertam ninguém: a opção nem aparece.
        strike = member["action"] not in LOOPS and len(self.lib.piece(member["card"]).frames) > 1
        self.pop(
            b,
            ("Abrir a ficha", partial(self.open, member["card"])),
            *([("Marcar o golpe…", partial(self.strike, member))] if strike else []),
            ("Pedir outra versão…", partial(self.ask, member["action"], member["facing"])),
            ("Tirar do personagem", partial(self.leave, member["card"])),
        )

    def empty(self, b, action, facing):
        found = best(self.mine())
        side = OPPOSITE.get(facing)
        twin = found.get((action, side))
        source = self.dyed_from(action, facing)
        self.pop(
            b,
            *([(f"Espelhar a de {side.lower()}", partial(self.mirror, twin, facing))] if twin else []),
            *([("Pintar com as cores desta versão", partial(self.repaint, source))] if source else []),
            ("Pedir esta arte…", partial(self.ask, action, facing)),
            ("Usar uma ficha pronta…", partial(self.use, action, facing)),
        )

    def keep(self, doc, action, facing, look, note, hits=(), state="Em revisão"):
        """Sempre cria uma ficha nova. A arte de origem nunca muda."""
        name = self.who.currentText()
        shown = name + ("" if look == "Normal" else " " + look)
        key = self.lib.save_piece(
            self.scope,
            dict(
                title=f"{shown} • {action.lower()} • {facing.lower()}"[:150],
                category="Animação" if len(doc.frames) > 1 else "Arte", notes=note, state=state,
            ),
            doc,
        )
        self.lib.join(key, (name, action, facing, look))
        self.lib.save_hits(key, list(hits))
        return key

    def mirror(self, twin, facing):
        doc = mirrored(self.lib.piece(twin["card"]))
        key = self.keep(
            doc, twin["action"], facing, twin["look"],
            f"Espelhada da ficha {twin['card']}. Confira o que troca de lado: arma na mão, cicatriz, bolsa, letra e luz.",
            self.lib.hits(twin["card"]),
        )
        if parts := self.lib.parts(twin["card"]):
            self.lib.save_parts(key, parts)
        self.show_grid()
        self.note.setText("Espelhada e em revisão. Confira o que troca de lado: arma na mão, cicatriz, bolsa, letra e luz.")

    def strike(self, member):
        d = Hits(self, self.lib.piece(member["card"]), self.lib.hits(member["card"]), member["title"])
        if d.exec():
            self.lib.save_hits(member["card"], d.marked())
            self.show_grid()

    def new_look(self):
        name = self.who.currentText()
        d = NewLook(self, name, [self.look.itemText(i) for i in range(self.look.count())])
        if not d.exec():
            return
        look = d.name.text().strip()
        if d.only_colors():
            if not self.recolor(look):
                return
        else:
            self.lib.save_look(self.scope, name, look, d.change())
        self.pick()
        self.look.setCurrentText(look)

    def recolor(self, look):
        """Copia as artes aprovadas da versão aberta com outras cores e guarda a receita.

        A cópia já nasce aprovada: a origem era aprovada e o artista escolheu as cores vendo o resultado.
        """
        base = self.look.currentText()
        rows = chosen(self.mine())
        if not rows:
            warn(self, "Aprove pelo menos uma arte desta versão antes de trocar as cores.")
            return False
        names = [self.lib.parts(m["card"]) for m in rows]
        d = DyeDialog(self, [self.lib.piece(m["card"]) for m in rows], look, names)
        if not d.exec():
            return False
        after = [d.dye.names_after(n, names) if d.dye.named else None for n in range(len(rows))]
        docs = run_job(self, "Pintando todas as artes…", d.dye.result)
        self.lib.save_look(
            self.scope, self.who.currentText(), look, json.dumps(dict(base=base, cores=d.dye.recipe()), separators=(",", ":"))
        )
        for m, doc, parts in zip(rows, docs, after):
            key = self.keep(doc, m["action"], m["facing"], look, f"Cores trocadas a partir da ficha {m['card']}.", self.lib.hits(m["card"]), "Aprovado")
            if parts:
                self.lib.save_parts(key, parts)
        return True

    def dyed_from(self, action, facing):
        """Arte da versão de origem que ainda não recebeu as cores desta."""
        recipe = recipe_of(self.lib.looks(self.scope, self.who.currentText()).get(self.look.currentText(), ""))
        if not recipe:
            return None
        return next(
            (m for m in chosen([m for m in self.every() if m["look"] == recipe["base"]]) if (m["action"], m["facing"]) == (action, facing)),
            None,
        )

    def repaint(self, source):
        look = self.look.currentText()
        recipe = recipe_of(self.lib.looks(self.scope, self.who.currentText())[look])
        names = self.lib.parts(source["card"])
        if "nomes" in recipe["cores"] and not names:
            return warn(self, "Esta arte não veio com as partes separadas. Use Nova versão para trocar as cores dela.")
        dye = Dye([self.lib.piece(source["card"])], recipe["cores"], [names] if "nomes" in recipe["cores"] else None)
        parts = dye.names_after(0, [names]) if dye.named else None
        key = self.keep(
            dye.result()[0], source["action"], source["facing"], look,
            f"Cores trocadas a partir da ficha {source['card']}.", self.lib.hits(source["card"]),
        )
        if parts:
            self.lib.save_parts(key, parts)
        self.show_grid()

    def game(self):
        from savepoint.animacao.jogo import edit_game

        if edit_game(self, self.lib, self.scope):
            self.pick() if self.who.currentText() else None

    def trial(self):
        from savepoint.animacao.exportar import Pack
        from savepoint.animacao.jogo import Trial, edit_game

        if not self.lib.game(self.scope) and not edit_game(self, self.lib, self.scope):
            return
        try:
            pack = Pack(self.lib, self.label(), self.mine(), True)
        except ValueError as e:
            return warn(self, e)
        others = []
        rows = self.lib.members(self.scope)
        for name in [n for n in self.names if n != self.who.currentText()][:4]:
            try:
                others.append(Pack(self.lib, name, [m for m in rows if m["name"] == name and m["look"] == "Normal"], True))
            except ValueError:
                continue
        d = Trial(self, self.lib, self.scope, pack, others)
        d.exec()
        d.deleteLater()

    def open(self, key):
        self.focus = key
        self.accept()

    def leave(self, key):
        self.lib.join(key, None)
        self.show_grid()

    def new(self):
        name, ok = QInputDialog.getText(self, "Novo personagem", "Nome do personagem", QLineEdit.EchoMode.Normal)
        name = name.strip()[:80]
        if not ok or not name:
            return
        same = next((n for n in self.names if n.casefold() == name.casefold()), None)
        if same is None:
            self.names.append(name)
            self.who.addItem(name)
        self.who.setCurrentText(same or name)

    def gather(self):
        taken = {m["card"] for m in self.lib.members(self.scope)}
        rows = [
            i for i in self.lib.items(self.scope)
            if i["thumb"] and i["state"] in ("Aprovado", "Em revisão") and i["purpose"] == "Arte" and i["id"] not in taken
        ]
        if not rows:
            return warn(self, "Não há fichas livres neste projeto.")
        d = Gather(self, rows, self.who.currentText())
        if not d.exec():
            return
        typed = d.name.text().strip()
        name = next((n for n in self.names if n.casefold() == typed.casefold()), typed)
        look = self.look.currentText() if name == self.who.currentText() else "Normal"
        for key, action, facing in d.chosen():
            action = next((a for a in ACTIONS if a.casefold() == action.casefold()), action[:40])
            self.lib.join(key, (name, action, facing, look or "Normal"))
        if name not in self.names:
            self.names.append(name)
            self.who.addItem(name)
        self.who.setCurrentText(name)
        self.pick()

    def another(self):
        action, ok = QInputDialog.getItem(self, "Outra ação", "O que ele faz", ACTIONS, 2, True)
        action = action.strip()[:40]
        if ok and action:
            self.extra.setdefault(self.who.currentText(), []).append(action)
            self.show_grid()

    def request(self, action, facing):
        """Janela do pedido já preenchida. As artes aprovadas que servem de base entram marcadas e podem ser desmarcadas."""
        from savepoint.ia.criacao import Creation

        name, look = self.who.currentText(), self.look.currentText()
        rows = references(self.every(), look, action, facing)
        d = Creation(self.window_, self.scope)
        for m in rows:
            i = next(i for i, r in enumerate(d.rows) if r["id"] == m["card"])
            d.refs.item(i).setCheckState(Qt.CheckState.Checked)
        d.raise_checked()
        for n, m in enumerate(rows):
            d.roles[m["card"]] = "Referência" if n else "Personagem"
        d.show_roles()
        d.member = name, action, facing, look
        d.name.setText(f"{self.label()} • {action.lower()} • {facing.lower()}"[:145])
        d.kind.setCurrentText("Personagem")
        doc = self.lib.piece(rows[0]["card"]) if rows else None
        size = doc.size if doc else None
        # A arte em letras continua em letras, no mesmo tamanho.
        if size and max(size) <= 128:
            if d.grid_size.findText("%d × %d" % size) < 0:
                d.grid_size.addItem("%d × %d" % size)
            d.way.setCurrentIndex(1)
            d.grid_size.setCurrentText("%d × %d" % size)
            if action != "Parado":
                d.grid_frames.setCurrentText("8 quadros" if action in ("Andar", "Correr") else "6 quadros")
            tones = len(shades(doc.render()))
            d.grid_colors.setCurrentText(
                next((t for i in range(d.grid_colors.count()) if int((t := d.grid_colors.itemText(i)).split()[0]) >= tones), "32 cores")
            )
        goal = order(name, action, facing)
        if look != "Normal":
            change = self.lib.looks(self.scope, name).get(look, "")
            goal += f" Versão {look}" + (
                f". Muda só isto: {change.rstrip('.')}. O resto continua igual à imagem de referência."
                if change and not recipe_of(change) else ", igual à imagem de referência."
            )
        if game := self.lib.game(self.scope):
            goal += " " + KINDS[game["kind"]][4] if game["kind"] in KINDS else ""
        d.goal.setPlainText(goal)
        return d

    def ask(self, action, facing):
        d = self.request(action, facing)
        d.exec()
        d.deleteLater()
        self.show_grid()

    def use(self, action, facing):
        rows = [i for i in self.lib.items(self.scope) if i["thumb"] and i["state"] in ("Aprovado", "Em revisão") and i["purpose"] == "Arte"]
        if not rows:
            return warn(self, "Este projeto ainda não tem arte para usar.")
        view = QListWidget()
        view.setIconSize(QSize(56, 56))
        view.setMinimumSize(420, 380)
        for r in rows:
            pic = QPixmap()
            pic.loadFromData(r["thumb"])
            view.addItem(QListWidgetItem(QIcon(pic), r["title"] + "   ·   " + r["state"]))
        view.setCurrentRow(0)
        if form(self, f"{action}, {facing.lower()}", [(None, view)]) and view.currentRow() >= 0:
            self.lib.join(rows[view.currentRow()]["id"], (self.who.currentText(), action, facing, self.look.currentText()))
            self.show_grid()

    def export(self):
        from savepoint.animacao.exportar import Pack

        try:
            pack = Pack(self.lib, self.label(), self.mine())
        except ValueError as e:
            return warn(self, e)
        tall = pack.heights()
        if max(tall.values()) > 1.6 * min(tall.values()) and not confirm(
            self,
            "Tamanhos diferentes",
            f"O personagem vai de {min(tall.values())} a {max(tall.values())} pixels de altura entre as animações. "
            "No jogo ele vai parecer crescer e encolher. Exportar assim mesmo?",
        ):
            return
        folder = QFileDialog.getExistingDirectory(self, "Onde salvar a pasta do personagem")
        if not folder:
            return
        out = run_job(self, "Salvando a folha…", lambda: pack.save(folder))
        QMessageBox.information(
            self,
            "Pronto para o jogo",
            f"{len(pack.anims)} animação(ões) em {out}\n\nO LEIA-ME explica como usar no Godot, na Unity e em outras engines.",
        )


def open_icons(window):
    """O artista marca os ícones. Nada é escolhido por conta própria além de já vir marcado o que é pequeno e parado."""
    from savepoint.animacao.exportar import icon_sheet

    lib = window.lib
    cast = {m["card"] for m in lib.members(window.scope)}
    rows = [
        i for i in lib.items(window.scope)
        if i["thumb"] and i["state"] == "Aprovado" and i["purpose"] == "Arte" and i["id"] not in cast
        and i["category"] not in ("Animação", "Folha de quadros")
    ]
    if not rows:
        return warn(window, "Aprove pelo menos um ícone neste projeto. Personagens e animações saem pela tela Personagens.")
    view = QListWidget()
    view.setIconSize(QSize(52, 52))
    view.setMinimumSize(440, 380)
    for r in rows:
        pic = QPixmap()
        pic.loadFromData(r["thumb"])
        it = QListWidgetItem(QIcon(pic), r["title"])
        it.setCheckState(Qt.CheckState.Checked if max(pic.width(), pic.height()) <= 128 else Qt.CheckState.Unchecked)
        view.addItem(it)
    name = QLineEdit("Ícones")
    name.setMaxLength(60)
    note = text("Marque o que entra. Cada um ocupa uma célula do mesmo tamanho e também sai num arquivo separado.", "muted", True)
    if not form(window, "Folha de ícones", [("Nome", name), (None, note), (None, view)]):
        return
    picked = [r for n, r in enumerate(rows) if view.item(n).checkState() == Qt.CheckState.Checked]
    folder = QFileDialog.getExistingDirectory(window, "Onde salvar a pasta dos ícones") if picked else ""
    if not picked:
        return warn(window, "Marque pelo menos um ícone.")
    if not folder:
        return
    try:
        out, side, total = icon_sheet(lib, picked, name.text() or "Ícones", folder)
    except ValueError as e:
        return warn(window, e)
    QMessageBox.information(window, "Folha pronta", f"{total} ícone(s), em células de {side} × {side} pixels.\n\n{out}")


def open_cast(window, name=None):
    d = Cast(window, name)
    d.exec()
    window.reload()
    if d.focus:
        window.load(window.scope, d.focus)
    d.deleteLater()

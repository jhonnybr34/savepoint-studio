"""Kit de interface: um projeto com um estilo só, em que cada peça é pedida separada."""

import json
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QGridLayout, QInputDialog, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPlainTextEdit, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from savepoint.widgets import btn, combo, form, line, safe, text, warn

# Nome da peça: tamanho em pixels na arte em letras e o que ela é.
PIECES = {
    "Painéis": {
        "Painel": ((48, 48), "Painel quadrado com moldura e o meio liso. Os quatro cantos são iguais e as laterais são retas, para poder esticar."),
        "Janela com título": ((96, 64), "Janela larga com moldura, meio liso e uma faixa vazia em cima, onde vai o título."),
        "Caixa de fala": ((96, 48), "Caixa larga e baixa para conversa, com moldura e o meio liso."),
    },
    "Botões": {
        "Botão": ((64, 24), "Botão largo e vazio, em relevo, no estado normal."),
        "Botão com o mouse em cima": ((64, 24), "O mesmo botão, um pouco mais claro, como quando o mouse passa em cima."),
        "Botão apertado": ((64, 24), "O mesmo botão, afundado e mais escuro, como quando é apertado."),
        "Botão desligado": ((64, 24), "O mesmo botão, apagado e sem brilho, como quando não pode ser usado."),
        "Botão redondo": ((32, 32), "Botão redondo e vazio, em relevo."),
    },
    "Barras": {
        "Barra vazia": ((96, 16), "Moldura de barra comprida, com o meio vazio e escuro. Serve para vida, energia ou volume do som."),
        "Enchimento da barra": ((96, 16), "Só o preenchimento colorido que vai dentro da barra vazia, reto e sem moldura."),
        "Puxador do som": ((16, 16), "Puxador pequeno que desliza pela barra de volume."),
        "Caixa de marcar": ((16, 16), "Caixinha quadrada vazia de ligar e desligar."),
        "Caixa marcada": ((16, 16), "A mesma caixinha, com a marca de ligado."),
    },
    "Itens": {
        "Espaço de item": ((32, 32), "Espaço quadrado vazio do inventário, com moldura fina e fundo escuro."),
        "Espaço escolhido": ((32, 32), "O mesmo espaço do inventário, com a moldura em destaque, como item escolhido."),
    },
    "Símbolos": {
        "Som ligado": ((16, 16), "Símbolo de alto-falante com ondas."),
        "Som desligado": ((16, 16), "Símbolo de alto-falante cortado."),
        "Engrenagem": ((16, 16), "Símbolo de engrenagem para as opções."),
        "Fechar": ((16, 16), "Símbolo de X para fechar."),
        "Seta": ((16, 16), "Seta apontando para a direita."),
        "Ponteiro do mouse": ((24, 24), "Ponteiro do mouse, com a ponta no alto à esquerda."),
    },
}
# Estados e partes que precisam ser iguais a outra peça.
SAME = {
    "Botão com o mouse em cima": "Botão", "Botão apertado": "Botão", "Botão desligado": "Botão",
    "Enchimento da barra": "Barra vazia", "Puxador do som": "Barra vazia", "Caixa marcada": "Caixa de marcar",
    "Espaço escolhido": "Espaço de item", "Som desligado": "Som ligado",
}
STYLES = {
    "Do meu jeito": "",
    "Madeira": "Madeira escura com veios simples, cantos reforçados em ferro e detalhes dourados.",
    "Pedra": "Pedra cinza talhada, cantos lascados e runas discretas.",
    "Pergaminho": "Papel antigo cor de creme, borda gasta e moldura marrom fina.",
    "Metal": "Placas de metal escuro com rebites e bordas claras.",
    "Futurista": "Vidro escuro, linhas finas em azul-claro e cantos cortados.",
    "Fofo": "Cantos bem redondos, cores pastel claras e contorno grosso.",
    "Simples": "Formas chapadas, duas ou três cores e contorno fino, sem textura.",
}
WAYS = {"letras": "Pixel art por letras", "gpt": "Pintada pelo GPT"}


def known():
    return {name: rest for group in PIECES.values() for name, rest in group.items()}


def current(rows):
    """Ficha que representa cada peça: a aprovada mais nova ou, sem ela, a última em revisão."""
    out = {}
    for m in rows:
        if m["state"] != "Recusado" and (
            m["piece"] not in out or (m["state"] == "Aprovado" and out[m["piece"]]["state"] != "Aprovado")
        ):
            out[m["piece"]] = m
    return out


def models(rows, name):
    """Peças aprovadas que mostram o estilo: a peça irmã e a primeira aprovada do kit."""
    good = {k: m for k, m in current(rows).items() if m["state"] == "Aprovado"}
    first = good.get("Painel") or min(good.values(), key=lambda m: m["card"], default=None)
    out = []
    for m in (good.get(SAME.get(name)), first):
        if m and m["piece"] != name and m not in out:
            out.append(m)
    return out


def new_kit(window):
    """Pergunta nome, estilo e jeito de fazer. O estilo acompanha todos os pedidos do kit."""
    lib = window.lib
    name = QLineEdit()
    name.setMaxLength(100)
    name.setPlaceholderText("Ex. Interface da vila")
    ready = combo(list(STYLES))
    others = {p["name"]: p["style"] for p in lib.projects() if p["style"].strip()}
    ready.addItems(["Igual ao projeto: " + n for n in others])
    style = QPlainTextEdit()
    style.setPlaceholderText("Material, cores, contorno, cantos e clima. Ex. madeira clara, folhas nos cantos, tons quentes.")
    style.setFixedHeight(96)

    def fill(value):
        style.setPlainText(STYLES[value] if value in STYLES else others[value.removeprefix("Igual ao projeto: ")])

    ready.currentTextChanged.connect(fill)
    way = combo(list(WAYS.values()))
    if not form(
        window, "Novo kit de interface",
        [("Nome", name), ("Começar por", ready), (None, text("Estilo de todas as peças", "section")), (None, style), ("Como fazer", way)],
    ):
        return None
    if not name.text().strip() or not style.toPlainText().strip():
        warn(window, "Dê um nome ao kit e descreva o estilo.")
        return None
    key = lib.create(name.text(), style.toPlainText())
    lib.save_kit(key, dict(way=list(WAYS)[way.currentIndex()], extra=[]))
    window.load(key)
    open_kit(window)
    return key


def save_pack(lib, scope, folder):
    """Cada peça aprovada no tamanho dela, mais uma folha com as posições."""
    from savepoint.animacao.exportar import fresh, slug
    from savepoint.atelie.arte import blank

    rows = [m for m in current(lib.kit_pieces(scope)).values() if m["state"] == "Aprovado"]
    if not rows:
        raise ValueError("Aprove pelo menos uma peça antes de exportar.")
    images, used = [], set()
    for m in rows:
        base = label = slug(m["piece"])
        n = 1
        while label in used:
            n += 1
            label = f"{base}_{n}"
        used.add(label)
        images.append((label, lib.piece(m["card"]).render(0)))
    # Prateleiras por altura. Dois pixels de folga evitam que uma peça vaze na outra.
    images.sort(key=lambda r: (-r[1].height, -r[1].width))
    wide = max(max(im.width for _, im in images), int(sum(im.width * im.height for _, im in images) ** 0.5 * 1.3)) + 4
    x = y = 2
    tall, spots = 0, []
    for label, im in images:
        if x + im.width + 2 > wide and x > 2:
            x, y, tall = 2, y + tall + 2, 0
        spots.append((label, im, x, y))
        x, tall = x + im.width + 2, max(tall, im.height)
    size = wide, y + tall + 2
    if max(size) > 16384:
        raise ValueError("As peças são grandes demais para uma folha. Ajuste os pixels antes.")
    name = slug(lib.project(scope)["name"])
    out = fresh(folder, name)
    (out / "separadas").mkdir(parents=True)
    sheet, frames = blank(size), []
    for label, im, x, y in spots:
        sheet.paste(im, (x, y))
        im.save(out / "separadas" / (label + ".png"))
        frames.append(
            dict(filename=label, frame=dict(x=x, y=y, w=im.width, h=im.height), rotated=False, trimmed=False,
                 spriteSourceSize=dict(x=0, y=0, w=im.width, h=im.height), sourceSize=dict(w=im.width, h=im.height), duration=100)
        )
    sheet.save(out / (name + ".png"))
    meta = dict(app="Save Point Studio", image=name + ".png", format="RGBA8888", size=dict(w=size[0], h=size[1]), scale="1")
    (out / (name + ".json")).write_text(json.dumps(dict(frames=frames, meta=meta), indent=2, ensure_ascii=False), "utf8", newline="\n")
    (out / "LEIA-ME.txt").write_text(
        "Cada peça está na pasta separadas, no tamanho original. A folha junta todas e o JSON diz onde cada uma fica.\n\n"
        "Painel, janela e botão podem esticar sem deformar os cantos:\n"
        "Godot: use NinePatchRect ou StyleBoxTexture e marque as margens da moldura.\n"
        "Unity: no Sprite Editor, ajuste Border e use Image com o tipo Sliced.\n\n"
        "Em pixel art, desligue a suavização: filtro Nearest no Godot e Point na Unity.\n",
        "utf8", newline="\n",
    )
    return out, len(images)


class Kit(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window_, self.lib, self.scope = window, window.lib, window.scope
        self.focus = None
        self.setWindowTitle("Kit de interface • " + self.lib.project(self.scope)["name"])
        self.resize(980, 720)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        self.note = text("", "muted", True)
        lay.addWidget(self.note)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        lay.addWidget(self.area, 1)
        lay.addLayout(
            line(
                btn("Outra peça", self.another), btn("Mudar o estilo", self.style_), None, btn("Fechar", self.reject),
                btn("Exportar o kit", self.export, "primary", "Peças separadas e uma folha, para qualquer engine"),
            )
        )
        self.show_grid()

    def show_grid(self):
        kit = self.lib.kit(self.scope)
        rows = self.lib.kit_pieces(self.scope)
        found = current(rows)
        every = known()
        # Peça criada pelo artista fica no fim e nunca some da tela.
        extra = list(dict.fromkeys([*kit["extra"], *(k for k in found if k not in every)]))
        groups = {g: list(names) for g, names in PIECES.items()} | ({"Suas peças": extra} if extra else {})
        good = sum(m["state"] == "Aprovado" for m in found.values())
        if not found:
            tip = "Comece pelo Painel. Depois de aprovado, ele vira o modelo de estilo das outras peças."
        elif not good:
            tip = "Aprove a primeira peça antes de pedir as outras. Ela vira o modelo de estilo."
        else:
            tip = f"{good} aprovada(s). Cada pedido leva o estilo do kit e uma peça aprovada como modelo. Peça só o que o seu jogo usa."
        self.note.setText(tip)
        host = QWidget()
        host.setObjectName("clear")
        grid = QGridLayout(host)
        grid.setSpacing(8)
        grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.cells = {}
        row = 0
        for group, names in groups.items():
            grid.addWidget(text(group, "section"), row, 0, 1, 6)
            row += 1
            for n, name in enumerate(names):
                self.cells[name] = self.cell(name, found.get(name))
                grid.addWidget(self.cells[name], row + n // 6, n % 6)
            row += (len(names) + 5) // 6
        place = self.area.verticalScrollBar().value()
        self.area.setWidget(host)
        self.area.verticalScrollBar().setValue(place)

    def cell(self, name, card):
        b = QToolButton()
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFixedSize(142, 112)
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        shown = b.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 128)
        if card:
            pic = QPixmap()
            pic.loadFromData(card["thumb"])
            small = max(pic.width(), pic.height()) <= 128
            pic = pic.scaled(
                120, 60, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation if small else Qt.TransformationMode.SmoothTransformation,
            )
            b.setIcon(QIcon(pic))
            b.setIconSize(QSize(120, 60))
            b.setText(shown + "\n" + ("Aprovada" if card["state"] == "Aprovado" else "Para revisar"))
            b.clicked.connect(lambda: self.filled(b, name, card))
        else:
            b.setText(shown + "\n+ Pedir")
            b.clicked.connect(lambda: self.empty(b, name))
        b.setToolTip(safe(name + (". " + known()[name][1] if name in known() else "")))
        return b

    def pop(self, b, *entries):
        menu = QMenu(b)
        for name, fn in entries:
            menu.addAction(name, fn)
        menu.exec(b.mapToGlobal(b.rect().bottomLeft()))

    def filled(self, b, name, card):
        self.pop(
            b,
            ("Abrir a ficha", partial(self.open, card["card"])),
            ("Pedir de novo…", partial(self.ask, name)),
            ("Tirar do kit", partial(self.leave, card["card"])),
        )

    def empty(self, b, name):
        gone = name in self.lib.kit(self.scope)["extra"]
        self.pop(
            b,
            ("Pedir esta peça…", partial(self.ask, name)),
            ("Usar uma ficha pronta…", partial(self.use, name)),
            *([("Tirar da lista", partial(self.forget, name))] if gone else []),
        )

    def request(self, name):
        """Pedido já preenchido, com o estilo do kit e as peças aprovadas que servem de modelo."""
        from savepoint.ia.criacao import Creation

        rows = models(self.lib.kit_pieces(self.scope), name)
        d = Creation(self.window_, self.scope)
        for m in rows:
            i = next(i for i, r in enumerate(d.rows) if r["id"] == m["card"])
            d.refs.item(i).setCheckState(Qt.CheckState.Checked)
        d.raise_checked()
        for m in rows:
            d.roles[m["card"]] = "Mesmo conjunto"
        d.show_roles()
        d.piece = name
        d.name.setText(name)
        d.kind.setCurrentText("Interface / HUD")
        size, what = known().get(name, ((32, 32), name + "."))
        if self.lib.kit(self.scope)["way"] == "letras":
            d.way.setCurrentIndex(1)
            twin = next((m for m in rows if m["piece"] == SAME.get(name)), None)
            # Os estados de um botão precisam ter o mesmo tamanho para trocar no jogo sem pular.
            if twin and known()[SAME[name]][0] == size:
                size = self.lib.piece(twin["card"]).size
            shown = "%d × %d" % size
            if d.grid_size.findText(shown) < 0:
                d.grid_size.addItem(shown)
            d.grid_size.setCurrentText(shown)
        goal = f"{name} de interface de jogo. {what} Sem nenhum texto escrito."
        if rows:
            goal += " Faz parte do mesmo kit da imagem marcada: mesmo material, cores, contorno, cantos e luz."
        if SAME.get(name) in [m["piece"] for m in rows]:
            goal += f" Combina com a peça {SAME[name]}, na mesma escala."
        d.goal.setPlainText(goal)
        return d

    def ask(self, name):
        d = self.request(name)
        d.exec()
        d.deleteLater()
        self.show_grid()

    def use(self, name):
        rows = [
            i for i in self.lib.items(self.scope)
            if i["thumb"] and i["state"] in ("Aprovado", "Em revisão") and i["purpose"] == "Arte" and i["category"] != "Animação"
        ]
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
        if form(self, name, [(None, view)]) and view.currentRow() >= 0:
            self.lib.put_piece(rows[view.currentRow()]["id"], name)
            self.show_grid()

    def open(self, key):
        self.focus = key
        self.accept()

    def leave(self, key):
        self.lib.put_piece(key, None)
        self.show_grid()

    def another(self):
        name, ok = QInputDialog.getText(self, "Outra peça", "Nome da peça", QLineEdit.EchoMode.Normal)
        name = " ".join(name.split())[:60]
        if not ok or not name:
            return
        kit = self.lib.kit(self.scope)
        if name.casefold() not in {n.casefold() for n in [*known(), *kit["extra"]]}:
            self.lib.save_kit(self.scope, dict(kit, extra=[*kit["extra"], name]))
        self.show_grid()

    def forget(self, name):
        kit = self.lib.kit(self.scope)
        self.lib.save_kit(self.scope, dict(kit, extra=[n for n in kit["extra"] if n != name]))
        self.show_grid()

    def style_(self):
        row, kit = self.lib.project(self.scope), self.lib.kit(self.scope)
        style = QPlainTextEdit(row["style"])
        style.setFixedHeight(130)
        way = combo(list(WAYS.values()))
        way.setCurrentIndex(list(WAYS).index(kit["way"]))
        note = text("Vale para os próximos pedidos. As peças prontas não mudam.", "muted", True)
        if form(self, "Estilo do kit", [(None, style), ("Como fazer", way), (None, note)]):
            if not style.toPlainText().strip():
                return warn(self, "Descreva o estilo do kit.")
            self.lib.create(row["name"], style.toPlainText(), self.scope)
            self.lib.save_kit(self.scope, dict(kit, way=list(WAYS)[way.currentIndex()]))

    def export(self):
        if not any(m["state"] == "Aprovado" for m in self.lib.kit_pieces(self.scope)):
            return warn(self, "Aprove pelo menos uma peça antes de exportar.")
        folder = QFileDialog.getExistingDirectory(self, "Onde salvar a pasta do kit")
        if not folder:
            return
        try:
            out, total = save_pack(self.lib, self.scope, folder)
        except ValueError as e:
            return warn(self, e)
        QMessageBox.information(self, "Kit pronto", f"{total} peça(s) exportada(s).\n\n{out}")


def open_kit(window):
    d = Kit(window)
    d.exec()
    window.reload()
    if d.focus:
        window.load(window.scope, d.focus)
    d.deleteLater()

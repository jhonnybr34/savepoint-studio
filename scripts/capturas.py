"""Refaz as imagens do README com uma biblioteca temporária. Não abre nem lê a biblioteca de quem roda."""

import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtCore import Qt

from savepoint import studio
from savepoint.animacao.painel_boneco import PuppetDialog
from savepoint.atelie import letras
from savepoint.atelie.editor import Editor
from savepoint.atelie.painel_erros import ErrorsDialog
from savepoint.atelie.painel_letras import LettersDialog
from savepoint.biblioteca.memoria import Library
from savepoint.ia.criacao import Creation

OUT = ROOT / "docs" / "imagens"
OUT.mkdir(exist_ok=True)
app = studio.application()


def shot(widget, name, size):
    widget.resize(*size)
    widget.show()
    for _ in range(4):
        app.processEvents()
    widget.grab().save(str(OUT / f"{name}.png"))


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    lib = Library(Path(folder))
    p = lib.create("Bosque", "Pixel art, contorno escuro, luz de cima à esquerda.")
    keys = {}
    for name, title, kind in (
        ("pocao", "Poção de vida", "Objeto"),
        ("cogumelo-parado", "Cogumelo • parado", "Personagem"),
        ("cogumelo-andando", "Cogumelo • andar", "Animação"),
    ):
        doc = letras.parse((ROOT / "exemplos" / f"{name}.json").read_text("utf8"))[0]
        keys[name] = lib.save_piece(p, dict(title=title, category=kind, notes="", state="Aprovado"), doc)
    cards = {c["id"]: c for c in lib.items(p)}
    walk = cards[keys["cogumelo-andando"]]
    ui = studio.Studio(lib)
    ui.load(p, walk["id"])
    shot(ui, "painel", (1366, 768))

    d = PuppetDialog(ui)
    d.actions.setCurrentRow(next(i for i in range(d.actions.count()) if d.actions.item(i).text() == "Correr leve"))
    d.count.setValue(4)
    d.look(90)
    shot(d, "boneco", (1180, 800))
    d.document().animation(str(OUT / "guia-correr.gif"), "GIF")
    d.close()

    d = Creation(ui, p)
    d.name.setText("Cogumelo • dormindo")
    d.goal.setPlainText("O mesmo cogumelo dormindo, sentado no chão, de olhos fechados.")
    d.refs.item(1).setCheckState(Qt.CheckState.Checked)
    d.write.click()
    shot(d, "pedido", (1100, 760))
    d.close()

    d = LettersDialog(ui, lib, p, cards[keys["cogumelo-parado"]])
    shot(d, "letras", (1160, 780))
    d.close()

    d = ErrorsDialog(ui, walk, 1)
    d.add([3, 2, 10, 8])
    d.marks[-1]["field"].setText("esta pinta saiu grande demais")
    shot(d, "marcar-erros", (1180, 700))
    # Fechar com marcas pendentes abre uma pergunta.
    d.hide()

    e = Editor(ui, p, lib.piece(walk["id"]), "Cogumelo • andar")
    shot(e, "editor", (1250, 760))
    e.dirty = False
    e.hide()
    ui.hide()
    lib.db.close()

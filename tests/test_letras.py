"""Pixel art por letras: conversão, trava do corpo, tela, pedido e MCP."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt

from savepoint import ponte, studio
from savepoint.atelie import letras
from savepoint.atelie.arte import Frame, Piece
from savepoint.atelie.painel_letras import LettersDialog
from savepoint.biblioteca.memoria import Library
from savepoint.ia.criacao import Creation
from savepoint.ia.direcao import grant


def walker():
    """Figura simples de lado. O corpo treme de propósito e as pernas trocam."""
    frames = []
    for n, (step, shake) in enumerate(((60, 0), (10, 6), (-50, -5), (8, 4))):
        im = Image.new("RGBA", (420, 640))
        d = ImageDraw.Draw(im)
        d.ellipse((140 + shake, 40, 280 + shake, 180), fill="#f2b0c0", outline="#201018", width=12)
        d.rectangle((160 + shake, 180, 260 + shake, 380), fill="#404a70", outline="#201018", width=12)
        d.rectangle((200 + shake, 250, 214 + shake, 264), fill="#e0b040")
        d.line((210, 380, 210 + step, 600), fill="#201018", width=34)
        d.line((210, 380, 210 - step, 600), fill="#50382a", width=30)
        d.rectangle((10 + n, 10, 12 + n, 12), fill="red")
        frames.append(im)
    return frames


class Letters(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name))
        self.addCleanup(self.lib.db.close)
        self.project = self.lib.create("Jogo", "Fantasia")
        doc = Piece(walker()[0])
        doc.frames = [Frame([im], 150) for im in walker()]
        self.card = self.lib.save_piece(
            self.project, dict(title="Andar", category="Animação", notes="", state="Aprovado"), doc
        )

    def test_round_trip(self):
        data = letras.convert(walker(), 80, 12)
        doc, palette = letras.parse("Claro!\n```json\n" + letras.dump(data) + "\n```\nPronto.")
        self.assertEqual(letras.write([f.layers[0] for f in doc.frames])["quadros"], data["quadros"])
        self.assertEqual(palette, data["paleta"])
        self.assertLessEqual(len(palette), 12)
        self.assertLessEqual(doc.size[1], 80)

    def test_small_accent_survives_and_dust_goes(self):
        small = letras.shrink(walker(), 128, 12)
        used = {c for _, c in small[0].getcolors() if c[3]}
        self.assertTrue(any(r > 180 and 120 < g < 210 and b < 110 for r, g, b, _ in used), used)
        self.assertFalse(any(r > 200 and g < 60 and b < 60 for r, g, b, _ in used))

    def test_locked_body_is_identical_and_feet_share_the_ground(self):
        images = letras.lock(letras.shrink(walker(), 128, 12, True), 70)
        heads = set()
        for im in images:
            head = im.crop((0, 0, im.width, 62))
            heads.add(head.crop(head.getbbox()[:2] + (head.getbbox()[2], head.getbbox()[1] + 40)).tobytes())
            self.assertEqual(im.getbbox()[3], images[0].getbbox()[3])
            self.assertGreater(im.getbbox()[1], -1)
        self.assertEqual(len(heads), 1)
        legs = {im.crop((0, 90, *im.size)).tobytes() for im in images}
        self.assertGreater(len(legs), 2)

    def test_screen(self):
        app = studio.application()
        w = studio.Studio(self.lib)
        w.load(self.project)
        d = LettersDialog(w, self.lib, self.project)
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        self.assertTrue(d.keep.isEnabled())
        d.start(self.lib.items(self.project)[0])
        self.assertEqual(d.frames.count(), 4)
        self.assertTrue(d.timer.isActive())
        d.frames.setCurrentIndex(3)
        d.remove_frame()
        d.add_frame()
        self.assertEqual(d.frames.count(), 4)
        rows = d.rows.toPlainText()
        d.rows.setPlainText(rows + "\nxx")
        self.assertFalse(d.keep.isEnabled())
        self.assertIn("linhas", d.note.text())
        d.rows.setPlainText(rows)
        self.assertTrue(d.keep.isEnabled())
        d.save()
        saved = self.lib.piece(d.key)
        self.assertEqual((len(saved.frames), saved.frames[0].ms), (4, 150))
        self.assertEqual(self.lib.items(self.project)[0]["state"], "Em revisão")
        w.close()
        app.processEvents()

    def test_request_explains_and_opens_claude(self):
        studio.application()
        w = studio.Studio(self.lib)
        w.load(self.project)
        d = Creation(w, self.project)
        self.assertIn("Pixel art por letras", [d.way.itemText(i) for i in range(d.way.count())])
        d.way.setCurrentIndex(1)
        self.assertIn("cada letra", d.way_note.text())
        d.goal.setPlainText("Espada de gelo & cabo #1")
        d.grid_frames.setCurrentIndex(1)
        d.prepare()
        for part in ("32 × 32", "entregar_grade", "Sem referência", "Espada de gelo"):
            self.assertIn(part, d.description())
        links = []
        with mock.patch("savepoint.ia.criacao.has_codex", return_value=True), mock.patch(
            "savepoint.ia.criacao.confirm", return_value=True
        ), mock.patch("savepoint.ia.criacao.QMessageBox.information"), mock.patch(
            "savepoint.ia.criacao.QDesktopServices.openUrl", side_effect=lambda u: links.append(u.toEncoded().data().decode()) or True
        ):
            d.send()
        self.assertTrue(links[0].startswith("claude://code/new?q="))
        self.assertEqual(links[0].count("&"), 0)
        self.assertNotIn("#", links[0])
        code, prompt = self.lib.db.execute("SELECT id,prompt FROM requests").fetchone()
        self.assertIn(code, links[0])
        self.assertLess(len(links[0]), 1500)
        self.assertNotIn("Espada", links[0])
        self.assertIn("Espada de gelo", prompt)
        d.way.setCurrentIndex(0)
        self.assertEqual(d.provider.count(), 3)
        w.close()

    def test_request_without_reference_locks_cards(self):
        """Sem imagem marcada, a conversa não abre as fichas aprovadas até entregar."""
        from savepoint.ia.direcao import enqueue, retry

        grant(self.lib, self.project, True)

        def call(name, **args):
            r = ponte.handle(self.lib, dict(id=1, method="tools/call", params=dict(name=name, arguments=args)))["result"]
            return r.get("isError", False), r["content"]

        see = dict(projeto=self.project, ficha=self.card)
        self.assertFalse(call("ver_referencia", **see)[0])
        code = enqueue(self.lib, self.project, "Cavaleiro", "texto do pedido", [], letters="claude")
        bad, parts = call("consultar_pedido", pedido=code)
        self.assertEqual((bad, len(parts)), (False, 1))
        self.assertIn("entregar_grade", parts[0]["text"])
        self.assertNotIn("entrega_png", parts[0]["text"])
        self.assertTrue(call("ver_referencia", **see)[0])
        self.assertTrue(call("converter_em_letras", **see, altura=32, cores=8, corpo=0)[0])
        self.assertEqual(json.loads(call("direcao_do_projeto", projeto=self.project, assunto="astro")[1][0]["text"])["aprovadas"], [])
        self.assertTrue(call("entregar_grade", pedido=code, grade='{"paleta":{},"linhas":["A"]}')[0])
        self.assertEqual(len(self.lib.db.execute("SELECT id FROM requests").fetchall()), 1)
        bad, parts = call("entregar_grade", pedido=code, grade='{"paleta":{"A":"#FF0000"},"quadros":[["A."],[".A"]]}', conferido="sim")
        self.assertFalse(bad)
        made = json.loads(parts[0]["text"])["ficha"]
        self.assertEqual(len(self.lib.piece(made).frames), 2)
        self.assertEqual(self.lib.items(self.project)[0]["title"], "Cavaleiro")
        self.assertFalse(call("ver_referencia", **see)[0])
        self.assertTrue(call("entregar_grade", pedido=code, grade="{}")[0])
        # Refazer continua em letras, no mesmo aplicativo.
        again = retry(self.lib, self.project, made, "perna fina")
        self.assertIn("entregar_grade", call("consultar_pedido", pedido=again)[1][0]["text"])
        # Com a ficha marcada, ela vem junto e continua liberada.
        chosen = enqueue(self.lib, self.project, "x", "texto", [self.card], letters="claude")
        self.assertEqual(len(call("consultar_pedido", pedido=chosen)[1]), 2)
        self.assertFalse(call("ver_referencia", **see)[0])
        painted = enqueue(self.lib, self.project, "x", "texto", [])
        self.assertTrue(call("entregar_grade", pedido=painted, grade='{"paleta":{"A":"#FF0000"},"linhas":["A"]}')[0])

    def test_walk_brings_the_still_pose(self):
        """No personagem animado, a pose parada chega como ficha separada."""
        from savepoint.ia.direcao import deliver_grid, enqueue

        grant(self.lib, self.project, True)
        text = letras.request("Cavaleiro andando", (2, 2), 4, 2, project=self.project, figure=True)
        self.assertIn('"parado"', text)
        self.assertNotIn('"parado"', letras.request("Chama", (2, 2), 4, 2, project=self.project))
        self.assertNotIn('"parado"', letras.request("Cavaleiro", (2, 2), 4, project=self.project, figure=True))
        code = enqueue(self.lib, self.project, "Cavaleiro", text, [], letters="claude")
        walk = dict(paleta={"A": "#FF0000"}, partes={"Roupa": "A"}, quadros=[["A.", "A."], [".A", ".A"]])
        before = len(self.lib.items(self.project))
        for bad in (walk, dict(walk, parado=["A"]), dict(walk, parado=["AZ", "AA"])):
            with self.assertRaises(ValueError):
                deliver_grid(self.lib, code, json.dumps(bad))
        self.assertEqual(len(self.lib.items(self.project)), before)
        key, still = deliver_grid(self.lib, code, json.dumps(dict(walk, parado=["AA", "AA"])))
        self.assertEqual((len(self.lib.piece(key).frames), len(self.lib.piece(still).frames)), (2, 1))
        names = {i["id"]: (i["title"], i["state"]) for i in self.lib.items(self.project)}
        self.assertEqual(names[still], ("Cavaleiro • parado", "Em revisão"))

    def test_mcp(self):
        grant(self.lib, self.project, True)

        def call(name, **args):
            r = ponte.handle(self.lib, dict(id=1, method="tools/call", params=dict(name=name, arguments=args)))["result"]
            return r.get("isError"), json.loads(r["content"][0]["text"])

        bad, grid = call("converter_em_letras", projeto=self.project, ficha=self.card, altura=96, cores=12, corpo=60)
        self.assertFalse(bad)
        self.assertEqual(len(grid["quadros"]), 4)
        bad, made = call("animar_por_grade", projeto=self.project, titulo="Andar em letras", grade=json.dumps(grid))
        self.assertFalse(bad)
        self.assertEqual(len(self.lib.piece(made["ficha"]).frames), 4)
        self.assertEqual(self.lib.items(self.project)[0]["state"], "Em revisão")
        self.assertTrue(call("animar_por_grade", projeto=self.project, titulo="x", grade='{"paleta":{"A":"#000000"},"linhas":["A"]}')[0])


if __name__ == "__main__":
    unittest.main()

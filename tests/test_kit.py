import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from savepoint import guia, studio, tutorial
from savepoint.animacao.versoes import recolor_card
from savepoint.atelie import kit
from savepoint.atelie.arte import Piece, blank
from savepoint.biblioteca.memoria import Library
from savepoint.ia.criacao import Creation
from savepoint.ia.direcao import deliver_grid, enqueue, grant, retry


def plate(size=(48, 48), color="#7A4E34"):
    im = blank(size)
    im.paste("#201820", (1, 1, size[0] - 1, size[1] - 1))
    im.paste(color, (3, 3, size[0] - 3, size[1] - 3))
    return im


class Base(unittest.TestCase):
    def setUp(self):
        self.app = studio.application()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = Library(self.root / "a")
        self.addCleanup(self.lib.db.close)

    def window(self, scope=0):
        w = studio.Studio(self.lib)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.poll.stop)
        w.load(scope)
        return w

    def put(self, scope, title, im, state="Aprovado"):
        return self.lib.save_piece(scope, dict(title=title, category="Arte", notes="", state=state), Piece(im))


class Kits(Base):
    def setUp(self):
        super().setUp()
        self.p = self.lib.create("Interface da vila", "Madeira clara com cantos de ferro.")
        self.lib.save_kit(self.p, dict(way="letras", extra=["Mapa"]))

    def test_new_kit(self):
        w = self.window()

        def fill(parent, title, fields):
            widgets = [f for _, f in fields]
            widgets[0].setText("Menu")
            widgets[1].setCurrentText("Igual ao projeto: Interface da vila")
            self.assertEqual(widgets[3].toPlainText(), "Madeira clara com cantos de ferro.")
            widgets[1].setCurrentText("Pedra")
            return 1

        with mock.patch("savepoint.atelie.kit.form", fill), mock.patch("savepoint.atelie.kit.Kit.exec"):
            key = kit.new_kit(w)
        self.assertEqual(self.lib.kit(key), dict(way="letras", extra=[]))
        self.assertEqual(self.lib.project(key)["style"], kit.STYLES["Pedra"])
        self.assertEqual(w.scope, key)
        self.assertIsNone(self.lib.kit(self.lib.create("Jogo", "")))

    def test_request_uses_style_and_model(self):
        w = self.window(self.p)
        d = kit.Kit(w)
        self.assertIn("Mapa", d.cells)
        first = d.request("Painel")
        self.assertEqual(first.selected(), [])
        self.assertEqual(first.grid_size.currentText(), "48 × 48")
        panel = self.put(self.p, "Painel", plate())
        self.lib.put_piece(panel, "Painel")
        button = self.put(self.p, "Botão", plate((60, 22)))
        self.lib.put_piece(button, "Botão")
        # Peça que ainda não foi aprovada não vira modelo.
        self.lib.put_piece(self.put(self.p, "Seta", plate((16, 16)), "Em revisão"), "Seta")
        q = d.request("Botão apertado")
        self.assertEqual({(r["id"], r["role"]) for r in q.selected()}, {(button, "Mesmo conjunto"), (panel, "Mesmo conjunto")})
        self.assertEqual(q.grid_size.currentText(), "60 × 22")
        text = q.write_letters()
        self.assertIn("Madeira clara com cantos de ferro.", text)
        self.assertIn("função Mesmo conjunto", text)
        self.assertNotIn("Personagem\n", text)
        self.assertLess(len(text), 12000)
        self.assertEqual(q.piece, "Botão apertado")
        d.show_grid()
        self.assertIn("Aprovada", d.cells["Painel"].text())
        self.assertIn("Para revisar", d.cells["Seta"].text())

    def test_delivery_lands_in_the_kit(self):
        grant(self.lib, self.p, True)
        code = enqueue(self.lib, self.p, "Fechar", "um X", [], letters="claude", piece="Fechar")
        grid = json.dumps(dict(paleta={"A": "#FF0000"}, linhas=["....", ".AA.", "...."]))
        key, _ = deliver_grid(self.lib, code, grid)
        self.assertEqual(self.lib.kit_piece(key), "Fechar")
        again, _ = deliver_grid(self.lib, retry(self.lib, self.p, key, "mais fino"), grid)
        self.assertEqual(self.lib.kit_piece(again), "Fechar")
        self.assertEqual(self.lib.db.execute("SELECT count(*) FROM request_kits").fetchone()[0], 0)

    def test_export_and_backup(self):
        with self.assertRaises(ValueError):
            kit.save_pack(self.lib, self.p, self.root)
        sizes = {"Painel": (48, 48), "Botão": (64, 24), "Mapa": (30, 50)}
        for name, size in sizes.items():
            self.lib.put_piece(self.put(self.p, name, plate(size)), name)
        self.lib.put_piece(self.put(self.p, "Seta", plate(), "Em revisão"), "Seta")
        out, total = kit.save_pack(self.lib, self.p, self.root)
        self.assertEqual(total, 3)
        self.assertEqual(sorted(f.name for f in (out / "separadas").iterdir()), ["botao.png", "mapa.png", "painel.png"])
        data = json.loads(next(out.glob("*.json")).read_text("utf8"))
        with Image.open(next(out.glob("*.png"))) as im:
            sheet = im.convert("RGBA")
        used = set()
        for f in data["frames"]:
            r = f["frame"]
            spot = {(x, y) for x in range(r["x"], r["x"] + r["w"]) for y in range(r["y"], r["y"] + r["h"])}
            self.assertFalse(used & spot)
            used |= spot
            with Image.open(out / "separadas" / (f["filename"] + ".png")) as im:
                self.assertEqual(sheet.crop((r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])).tobytes(), im.convert("RGBA").tobytes())
        path = self.root / "k.sps"
        self.lib.export(self.p, path)
        other = Library(self.root / "b")
        self.addCleanup(other.db.close)
        copy = other.restore(path)
        self.assertEqual(other.kit(copy), self.lib.kit(self.p))
        self.assertEqual({m["piece"] for m in other.kit_pieces(copy)}, {"Painel", "Botão", "Mapa", "Seta"})
        self.lib.delete_project(self.p)
        self.assertEqual(self.lib.db.execute("SELECT count(*) FROM kit_pieces").fetchone()[0], 0)
        self.assertIsNone(self.lib.kit(self.p))


class Colors(Base):
    def test_any_art(self):
        """Um relógio dourado vira verde, inteiro, e o original fica igual."""
        p = self.lib.create("Jogo", "")
        im = blank((32, 40))
        for box in ((8, 2, 24, 6), (8, 32, 24, 38)):
            im.paste("#D9A53A", box)
        im.paste("#E4E6EC", (8, 6, 24, 32))
        key = self.put(p, "Relógio", im)
        was = self.lib.piece(key).render().tobytes()
        w = self.window(p)

        def paint(d):
            y, x = next((y, x) for y in range(36) for x in range(16) if d.mini.frames[0][0][y, x].tolist() == [0xD9, 0xA5, 0x3A, 255])
            d.click(x, y)
            d.use("#4B9A54")
            return 1

        item = next(i for i in self.lib.items(p) if i["id"] == key)
        with mock.patch("savepoint.animacao.versoes.DyeDialog.exec", paint):
            made = recolor_card(w, item)
        self.assertNotEqual(made, key)
        self.assertEqual(self.lib.piece(key).render().tobytes(), was)
        out = self.lib.piece(made).render()
        for spot in ((10, 4), (10, 35)):
            r, g, b, _ = out.getpixel(spot)
            self.assertGreater(g, r + 20)
        self.assertEqual(out.getpixel((10, 20)), (0xE4, 0xE6, 0xEC, 255))
        self.assertEqual(next(i["state"] for i in self.lib.items(p) if i["id"] == made), "Aprovado")
        self.assertEqual(w.key, made)


class Guide(Base):
    def test_topics_lead_somewhere(self):
        w = self.window()
        d = tutorial.Tutorial(w)
        self.assertEqual(d.go, "new_project")
        for n, (name, (_, steps, label, go, needs)) in enumerate(tutorial.TOPICS.items()):
            d.list.setCurrentRow(n)
            self.assertEqual(bool(label), bool(go), name)
            if go:
                self.assertTrue(callable(getattr(w, go)), name)
            if n:
                self.assertEqual(d.act.isEnabled(), not needs, name)

    def test_opens_alone_only_once(self):
        w = self.window()
        self.assertTrue(guia.welcome(w))
        w.guide.stop()
        self.assertIsNone(w.guide)
        self.assertFalse(guia.welcome(w))

    def test_follows_the_person(self):
        """O guia avança quando a janela certa abre e nunca segura o mouse."""
        w = self.window()
        w.resize(1366, 768)
        w.show()
        g = guia.start(w)
        title = lambda: g.bubble.title.text()
        self.assertTrue(g.shade.testAttribute(studio.Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        g.next()
        self.assertEqual(title(), "Crie um projeto")
        form = studio.Form(w, "Novo projeto", {}, True)
        form.setModal(True)
        form.show()
        g.tick()
        self.assertIs(g.bubble.parentWidget(), form)
        # Desistiu de criar: volta ao mesmo passo, porque ainda não há projeto.
        form.reject()
        g.tick()
        self.assertEqual(title(), "Crie um projeto")
        form.show()
        g.tick()
        w.load(self.lib.create("Jogo", "Cores quentes"))
        form.accept = form.reject
        form.accept()
        g.tick()
        self.assertEqual(title(), "Ligue a sua IA")
        g.next()
        self.assertEqual(title(), "Peça uma arte")
        ask = Creation(w, w.scope)
        ask.setModal(True)
        ask.show()
        g.tick()
        self.assertEqual(title(), "Escolha o jeito")
        for _ in range(4):
            g.next()
        self.assertEqual(title(), "Monte o pedido")
        ask.goal.setPlainText("Uma poção azul.")
        ask.prepare()
        g.tick()
        self.assertEqual(title(), "Mande quando quiser")
        g.next()
        self.assertEqual(title(), "Pode fechar")
        ask.reject()
        ask.deleteLater()
        self.app.processEvents()
        g.tick()
        self.assertEqual(title(), "Onde a arte chega")
        while w.guide:
            box = g.bubble.geometry()
            self.assertTrue(w.rect().contains(box), title())
            self.assertIsNotNone(g.shade.spot, title())
            self.assertFalse(box.intersects(g.shade.spot), title())
            g.next()
        self.assertEqual(guia.seen(self.lib), {"Primeiros passos"})
        w.hide()

    def test_one_tour_for_each_topic(self):
        """Ajuda e guia têm os mesmos assuntos, e cada um pode ser refeito."""
        self.assertEqual(list(guia.TOURS), list(tutorial.TOPICS))
        w = self.window()
        w.show()
        d = tutorial.Tutorial(w)
        d.list.setCurrentRow(2)
        self.assertEqual(d.tour.text(), "Mostrar na tela")
        d.follow()
        self.app.processEvents()
        self.assertEqual((w.guide.topic, w.guide.bubble.title.text()), ("Ateliê", "Abra o ateliê"))
        g = guia.start(w, "Personagens")
        self.assertEqual(g.bubble.title.text(), "Abra um projeto")
        w.load(self.lib.create("Jogo", ""))
        g.tick()
        self.assertEqual(g.bubble.title.text(), "Abra Personagens")
        g.next()
        self.assertEqual(g.bubble.title.text(), "É isso")
        g.next()
        again = tutorial.Tutorial(w)
        again.list.setCurrentRow(list(tutorial.TOPICS).index("Personagens"))
        self.assertEqual(again.tour.text(), "Refazer na tela")
        w.hide()

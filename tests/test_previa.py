import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget
from savepoint import previa, studio
from savepoint.atelie.arte import Frame, Piece
from savepoint.biblioteca.memoria import Library
from savepoint.widgets import fit, qimage


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.app = studio.QApplication.instance() or studio.QApplication([])
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.lib = Library(Path(t.name))
        self.addCleanup(self.lib.db.close)
        self.project = self.lib.create("Teste")
        self.info = dict(title="Passo", category="Animação", notes="", state="Em revisão")

    def moving(self):
        doc = Piece(Image.new("RGBA", (40, 30), "red"))
        doc.frames = [Frame([Image.new("RGBA", (40, 30), c)], ms) for c, ms in (("red", 30), ("blue", 60))]
        return self.lib.save_piece(self.project, self.info, doc)

    def item(self, key):
        return next(i for i in self.lib.items(self.project) if i["id"] == key)

    def test_plays_and_rests(self):
        art = studio.Art(self.item(self.moving()), True)
        self.assertTrue(art.animate(self.lib))
        color = lambda: art.image.toImage().pixelColor(5, 5).name()
        self.assertEqual("#ff0000", color())
        self.assertEqual(30, art.player.interval())
        art.player.advance()
        self.assertEqual(("#0000ff", 60), (color(), art.player.interval()))
        seen = set()
        for _ in range(30):
            QTest.qWait(10)
            seen.add(color())
        self.assertEqual({"#ff0000", "#0000ff"}, seen)
        art.rest()
        self.assertFalse(art.player.isActive())
        self.assertEqual("#ff0000", color())

    def test_still_art(self):
        key = self.lib.save_piece(self.project, self.info, Piece(Image.new("RGBA", (9, 9), "red")))
        self.assertFalse(studio.Art(self.item(key)).animate(self.lib))
        raw = io.BytesIO()
        Image.new("RGBA", (9, 9), "red").save(raw, "PNG")
        plain = self.lib.add(self.project, self.info, raw.getvalue())
        self.assertFalse(studio.Art(self.item(plain)).animate(self.lib))

    def test_sharp(self):
        """Ampliar não pode criar cor que a arte não tem."""
        im = Image.new("RGBA", (32, 32), "red")
        im.paste("blue", (16, 0, 32, 32))
        pic = QPixmap.fromImage(qimage(im))
        big = fit(pic, 269, 184).toImage()
        self.assertEqual((big.width(), big.height()), (160, 160))
        colors = {big.pixelColor(x, 80).name() for x in range(160)}
        self.assertEqual(colors, {"#ff0000", "#0000ff"})
        self.assertEqual(fit(pic, 16, 40).size().width(), 16)
        self.assertEqual(fit(pic, 48, 48).size().width(), 48)

    def test_zoom(self):
        parent = QWidget()
        parent.resize(900, 700)
        pic = QPixmap.fromImage(qimage(Image.new("RGBA", (32, 32), "red")))
        view = previa.ImageView(parent, "Ícone", pic)
        view.show()
        c = view.canvas
        self.assertGreaterEqual(c.zoom, 10)
        self.assertEqual(c.zoom, int(c.zoom))
        for _ in range(60):
            c.step(-1)
        self.assertLess(c.zoom, 0.2)
        seen = []
        for _ in range(60):
            c.step(1)
            seen.append(c.zoom)
        self.assertEqual(seen[-1], 64)
        self.assertTrue(all(z < 1 or z == int(z) for z in seen))
        self.assertIn(1, seen)
        c.actual()
        self.assertIn("100%", c.caption.text())
        view.close()

    def test_enlarged_controls(self):
        parent = QWidget()
        view = previa.MotionView(parent, "Passo", previa.load(self.lib, self.moving()))
        self.assertTrue(view.player.isActive())
        view.switch()
        self.assertEqual((False, "Tocar"), (view.player.isActive(), view.toggle.text()))
        view.step(-1)
        self.assertEqual("  Quadro 2 de 2", view.position.text())
        view.switch()
        self.assertTrue(view.player.isActive())
        view.done(0)
        self.assertFalse(view.player.isActive())


if __name__ == "__main__":
    unittest.main()

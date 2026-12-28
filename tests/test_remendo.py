import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from savepoint import ponte, studio
from savepoint.atelie import painel_erros, remendo
from savepoint.atelie.arte import Frame, Piece, blank, decode, encode
from savepoint.atelie.editor import Editor
from savepoint.biblioteca.memoria import Library
from savepoint.ia import criacao, direcao


def art(shift=0, size=400):
    """Corpo com textura, para a emenda ter o que acertar."""
    im = blank((size, size))
    d = ImageDraw.Draw(im)
    k = size / 400
    d.rounded_rectangle((100 * k + shift, 40 * k, 300 * k + shift, 380 * k), 40 * k, fill="#5A3A48", outline="#20141C", width=max(1, round(5 * k)))
    for y in range(60, 370, 30):
        d.line((120 * k + shift, y * k, 280 * k + shift, (y + 12) * k), fill="#6E4A58", width=max(1, round(3 * k)))
    return im


def look(doc):
    """Desenho e tempo de cada quadro. O arquivo guardado muda com a hora."""
    return [(doc.render(i).tobytes(), f.ms) for i, f in enumerate(doc.frames)]


class Mend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.lib = Library(Path(self.temp.name) / "perfil")
        self.p = self.lib.create("Jogo")
        self.hero = self.lib.save_piece(self.p, dict(title="Astro • arte", category="Arte", notes="", state="Aprovado"), Piece(art()))
        doc = Piece(art())
        doc.frames = [Frame([art(x)], 90 + x) for x in (0, 10, 20)]
        self.doc = doc
        self.key = self.lib.save_piece(self.p, dict(title="Astro • correr", category="Animação", notes="", state="Em revisão"), doc)
        direcao.grant(self.lib, self.p, True)
        self.item = next(c for c in self.lib.items(self.p) if c["id"] == self.key)

    def tearDown(self):
        self.lib.db.close()
        self.temp.cleanup()

    def painted(self, page, spots, k, move=0, tint=0):
        """Resposta de um gerador: quadrado dourado no meio de cada recorte, com desvio de lugar e de cor."""
        out = page.convert("RGB")
        d = ImageDraw.Draw(out)
        for x, y in spots:
            c = k / 2
            d.rectangle((x + c - k / 12, y + c - k / 12, x + c + k / 12, y + c + k / 12), fill="#F0C060")
        a = np.roll(np.asarray(out).astype(int), move, axis=1) + tint
        return encode(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA"))

    def test_only_the_mark_changes(self):
        marks = [dict(frame=1, box=[180, 180, 240, 240], note="falta o losango"), dict(frame=2, box=[190, 100, 230, 140], note="falta outro")]
        page, guide, key = remendo.boards(self.doc, marks)
        size, spots = remendo.cells(2)
        self.assertEqual(page.size, size)
        self.assertNotEqual(page.tobytes(), guide.tobytes())
        new = remendo.patched(self.doc, marks, key, self.painted(page, spots, 512, 6, 8))
        self.assertEqual([f.ms for f in new.frames], [90, 100, 110])
        self.assertEqual(new.render(0).tobytes(), self.doc.render(0).tobytes())
        for m in marks:
            a, b = (np.asarray(d.render(m["frame"])).astype(int) for d in (self.doc, new))
            x, y, r, w = m["box"]
            diff = np.abs(a - b).sum(2)
            inside = diff[y:w, x:r].copy()
            diff[y:w, x:r] = 0
            self.assertEqual(diff.max(), 0)
            self.assertGreater(inside.max(), 100)
            c = b[(y + w) // 2, (x + r) // 2]
            self.assertLess(np.abs(c[:3] - (240, 192, 96)).max(), 14)
        # Só devolver a folha igual não pode mudar quase nada.
        same = remendo.patched(self.doc, marks, key, encode(page))
        gap = np.abs(np.asarray(same.render(1)).astype(int) - np.asarray(self.doc.render(1)).astype(int))
        self.assertLess(gap.max(), 40)
        self.assertLess(gap[180:240, 180:240].mean(), 2)
        with self.assertRaises(ValueError):
            remendo.patched(self.doc, marks, key, encode(Image.new("RGBA", (300, 900), "red")))
        with self.assertRaises(ValueError):
            remendo.patched(self.doc, marks, key, encode(Image.effect_noise(size, 200).convert("RGBA")))

    def test_edge_keeps_transparency(self):
        marks = [dict(frame=0, box=[280, 180, 340, 240], note="falta um pedaço da mão")]
        page, _, key = remendo.boards(self.doc, marks)
        out = page.convert("RGB")
        ImageDraw.Draw(out).ellipse((480, 440, 620, 580), fill="#D09070")
        new = np.asarray(remendo.patched(self.doc, marks, key, encode(out.convert("RGBA"))).render(0)).astype(int)
        self.assertEqual(new[210, 316, 3], 255)
        self.assertEqual(new[210, 336, 3], 0)
        edge = new[180:240, 300:340]
        seen = edge[edge[..., 3] > 60][:, :3]
        self.assertGreater(np.abs(seen - key).sum(1).min(), 120)

    def test_small_pixel_art_keeps_palette(self):
        doc = Piece(art(size=64))
        self.assertTrue(remendo.crisp(doc))
        marks = [dict(frame=0, box=[24, 24, 40, 40], note="tirar a linha")]
        page, _, key = remendo.boards(doc, marks)
        out = page.copy()
        ImageDraw.Draw(out).rectangle((440, 440, 580, 580), fill="#6C4C5A")
        new = remendo.patched(doc, marks, key, encode(out))
        old = {c for _, c in doc.render().getcolors(4096)}
        self.assertLessEqual({c for _, c in new.render().getcolors(4096)}, old)

    def test_cycle(self):
        hero = next(c for c in self.lib.items(self.p) if c["id"] == self.hero)
        with self.assertRaises(ValueError):
            remendo.ask(self.lib, self.p, self.item, [dict(frame=1, box=[180, 180, 240, 240], note=" ")], hero)
        code = remendo.ask(self.lib, self.p, self.item, [dict(frame=1, box=[180, 180, 240, 240], note="falta o losango")], hero)
        parts = ponte.invoke(self.lib, "consultar_pedido", dict(pedido=code))
        info = json.loads(parts[0]["text"])
        self.assertEqual(len(parts), 5)
        self.assertIn("Recorte 1 (quadro 2): falta o losango", info["briefing"])
        self.assertIn("parte de CIMA", info["briefing"])
        self.assertTrue(Path(info["recortes_png"]).is_file())
        page = Image.open(info["recortes_png"]).convert("RGBA")
        Path(info["entrega_png"]).write_bytes(self.painted(page, [(0, 0)], 1024))
        self.assertIn("Falta conferir", ponte.invoke(self.lib, "entregar_arte", dict(pedido=code))[0]["text"])
        page.close()
        key = json.loads(ponte.invoke(self.lib, "entregar_arte", dict(pedido=code, conferido="sim"))[0]["text"])["ficha"]
        made = next(c for c in self.lib.items(self.p) if c["id"] == key)
        self.assertEqual((made["state"], made["category"]), ("Em revisão", "Animação"))
        self.assertEqual(look(self.lib.piece(self.key)), look(self.doc))
        self.assertFalse(Path(info["recortes_png"]).exists())
        self.assertFalse(self.lib.db.execute("SELECT 1 FROM fixes").fetchall())
        # Excluir a arte encerra o pedido que ainda dependia dela.
        code = remendo.ask(self.lib, self.p, made, [dict(frame=0, box=[180, 180, 240, 240], note="x")])
        self.lib.remove(key)
        with self.assertRaises(ValueError):
            direcao.request_info(self.lib, code)

    def test_panel(self):
        ui = studio.Studio(self.lib)
        ui.load(self.p, self.key)
        d = painel_erros.ErrorsDialog(ui, self.item, 1)
        d.show()
        self.app.processEvents()
        self.assertFalse(d.send.isEnabled())
        v = d.view
        k, c = v.zoom, v.corner()
        spot = lambda x, y: QPoint(round(c.x() + x * k), round(c.y() + y * k))
        QTest.mousePress(v, Qt.MouseButton.LeftButton, pos=spot(180, 180))
        QTest.mouseMove(v, spot(240, 240))
        QTest.mouseRelease(v, Qt.MouseButton.LeftButton, pos=spot(240, 240))
        self.assertLess(np.abs(np.array(d.marks[0]["box"]) - (180, 180, 240, 240)).max(), 4)
        d.step(1)
        QTest.mouseClick(v, Qt.MouseButton.LeftButton, pos=spot(200, 200))
        self.assertEqual([m["frame"] for m in d.marks], [1, 2])
        d.drop(d.marks[1])
        with patch.object(painel_erros, "warn") as said:
            d.request()
        self.assertTrue(said.called)
        d.marks[0]["field"].setText("falta o losango")
        with patch.object(criacao, "open_chat", return_value=True) as chat, patch.object(criacao.QMessageBox, "information"):
            d.request()
        self.assertIn("consultar_pedido", chat.call_args[0][0])
        self.assertEqual(chat.call_args[0][1], "codex")
        self.assertTrue(remendo.waiting(self.lib, d.code))
        ui.close()

    def test_view_stays_and_stamp(self):
        ui = studio.Studio(self.lib)
        doc = Piece(art())
        doc.frames = [Frame([art()], 100), Frame([art()], 100)]
        ImageDraw.Draw(doc.frames[0].layers[0]).rectangle((150, 145, 180, 155), fill="#F0C060")
        e = Editor(ui, self.p, doc, "Teste")
        e.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        e.resize(900, 700)
        e.show()
        QTest.qWait(60)
        e.set_scale(6)
        e.view.horizontalScrollBar().setValue(1500)
        e.view.verticalScrollBar().setValue(1300)
        where = lambda: e.canvas.mapTo(e, QPoint(0, 0))
        first = where()
        for name in list(e.buttons):
            if name != "Transformar":
                e.choose_tool(name)
                QTest.qWait(5)
                self.assertEqual(where(), first, name)
        e.resize(900, 640)
        QTest.qWait(30)
        self.assertEqual(where(), first)
        # O carimbo leva o detalhe de um quadro para outro, girado.
        e.set_scale(1)
        e.choose_tool("Carimbo")
        e.width_spin.setValue(50)
        QTest.mouseClick(e.canvas, Qt.MouseButton.RightButton, pos=QPoint(165, 150))
        e.strip.setCurrentRow(1)
        e.turn.setValue(90)
        before = np.asarray(e.active()).copy()
        QTest.mouseClick(e.canvas, Qt.MouseButton.LeftButton, pos=QPoint(230, 250))
        after = np.asarray(e.active()).astype(int)
        self.assertLess(np.abs(after[262, 230, :3] - (240, 192, 96)).max(), 12)
        self.assertGreater(np.abs(after[250, 243, :3] - (240, 192, 96)).max(), 40)
        self.assertEqual(np.abs(after[:200] - before[:200]).max(), 0)
        e.undo()
        self.assertEqual(np.asarray(e.active()).tobytes(), before.tobytes())
        e.dirty = False
        e.close()
        ui.close()

    def test_turn_and_cut(self):
        ui = studio.Studio(self.lib)
        base = art()
        ImageDraw.Draw(base).polygon([(200, 175), (215, 200), (200, 225), (185, 200)], outline="#F0C060", width=5)
        doc = Piece(base)
        doc.frames = [Frame([base], 100), Frame([art()], 100)]
        e = Editor(ui, self.p, doc, "Teste")
        e.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        e.resize(1200, 900)
        e.show()
        QTest.qWait(60)
        e.set_scale(1)
        e.region = (175, 165, 226, 236)
        from savepoint.atelie import recorte

        for level in (recorte.guess(e.active(), e.region), 25):
            cut = np.asarray(recorte.cut_out(e.active(), e.region, None, level))
            self.assertGreater(cut[200, 187, 3], 0)
            self.assertEqual((cut[200, 200, 3], cut[170, 178, 3], cut[300, 200, 3]), (0, 0, 0))
        full = np.asarray(recorte.cut_out(e.active(), e.region, None, 25, False))
        self.assertGreater(full[200, 200, 3], 0)
        was = e.active().tobytes()
        e.loose_cutout(recorte.cut_out(e.active(), e.region, None, 25))
        self.assertEqual(e.frame().layers[0].tobytes(), was)
        # Do lado de fora do canto, arrastar gira. Girar de volta devolve o desenho exato.
        box = e.active().getbbox()
        start = e.active().tobytes()
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        self.assertIsNone(e.canvas.piece().grip(cx, cy, 1))
        a = QPoint(box[2] + 12, box[1] - 12)
        dx, dy = a.x() - cx, a.y() - cy
        b = QPoint(round(cx - dy), round(cy + dx))
        QTest.mousePress(e.canvas, Qt.MouseButton.LeftButton, pos=a)
        QTest.mouseMove(e.canvas, b)
        QTest.mouseRelease(e.canvas, Qt.MouseButton.LeftButton, pos=b)
        self.assertAlmostEqual(e.turn.value(), 90, delta=2)
        now = e.active().getbbox()
        self.assertAlmostEqual(now[2] - now[0], box[3] - box[1], delta=3)
        self.assertAlmostEqual((now[0] + now[2]) / 2, cx, delta=2)
        e.turn.setValue(0)
        self.assertEqual(e.active().tobytes(), start)
        e.turn.setValue(30)
        # Mover e puxar o canto continuam valendo com o recorte girado.
        self.drag(e, QPoint(round(cx), round(cy)), QPoint(round(cx) + 20, round(cy) + 10))
        self.assertEqual(e.turn.value(), 30)
        self.assertAlmostEqual(e.canvas.piece().center()[0], cx + 20, delta=1)
        x, y = e.canvas.piece().corners()[2]
        fixed = e.canvas.piece().corners()[0]
        mid = e.canvas.piece().center()
        self.drag(e, QPoint(round(x), round(y)), QPoint(round(2 * x - mid[0]), round(2 * y - mid[1])))
        self.assertAlmostEqual(e.canvas.piece().scale, 1.5, delta=0.06)
        self.assertLess(np.abs(np.array(e.canvas.piece().corners()[0]) - fixed).max(), 2)
        e.undo()
        e.undo()
        e.clear_rect()
        # Copiar e colar em outro quadro cai no meio da tela.
        e.region = e.active().getbbox()
        e.copy_pixels()
        e.strip.setCurrentRow(1)
        e.paste_layer()
        self.assertIsNotNone(e.frame().layers[-1].getbbox())
        self.assertIsNone(e.doc.frames[0].layers[-1].getbbox())
        e.dirty = False
        e.close()
        ui.close()

    def test_turn_quality(self):
        from savepoint.atelie.bancada import transform

        im = blank((120, 120))
        ImageDraw.Draw(im).rectangle((40, 50, 80, 70), fill="#F0C060", outline="#201018", width=3)
        colors = {c for _, c in im.getcolors()}
        hard = transform(im, im.getbbox(), None, 0, 0, 1, 33)
        self.assertLessEqual({c for _, c in hard.getcolors()}, colors)
        for smooth in (False, True):
            for angle in (1, 33, 90, 135, -68):
                out = transform(im, im.getbbox(), None, 0, 0, 1, angle, smooth)
                a, b = (np.asarray(v.getchannel("A")).astype(float) for v in (im, out))
                self.assertAlmostEqual(b.sum() / a.sum(), 1, delta=0.05)
                yy, xx = np.mgrid[:120, :120]
                self.assertAlmostEqual((xx * b).sum() / b.sum(), 60, delta=0.6)
                self.assertAlmostEqual((yy * b).sum() / b.sum(), 60, delta=0.6)
        # A janela do Ctrl+T parte sempre do recorte original.
        ui = studio.Studio(self.lib)
        e = Editor(ui, self.p, Piece(im), "Teste")
        first = e.active()
        for turn in (40, 75):
            def fill(title, fields, calculate, *_):
                boxes = dict(fields)
                self.assertLessEqual(boxes["Deslocamento X (px)"].maximum(), 120)
                boxes["Rotação (°)"].setValue(turn)
                e.remember()
                e.frame().layers[e.layer] = calculate()
                e.clear_rect()
                return True
            with patch.object(e, "preview", fill):
                e.transform_dialog()
        self.assertEqual(e.active().tobytes(), transform(first, first.getbbox(), None, 0, 0, 1, 75).tobytes())
        self.assertEqual(e.turn.value(), 75)
        e.dirty = False
        e.close()
        ui.close()

    def drag(self, e, a, b):
        QTest.mousePress(e.canvas, Qt.MouseButton.LeftButton, pos=a)
        QTest.mouseMove(e.canvas, b)
        QTest.mouseRelease(e.canvas, Qt.MouseButton.LeftButton, pos=b)


if __name__ == "__main__":
    unittest.main()

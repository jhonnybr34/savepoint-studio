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
from savepoint import studio
from savepoint.animacao import boneco, intervalos, painel_boneco
from savepoint.atelie import pixels
from savepoint.atelie.arte import Frame, Piece
from savepoint.biblioteca.memoria import Library


class Puppet(unittest.TestCase):
    def lengths(self, pose, chibi=0.0):
        _, pos = boneco.skeleton(pose, chibi)
        i = boneco.model().index
        return [
            np.linalg.norm(pos[i[a]] - pos[i[b]])
            for c in boneco.CHAINS.values()
            for a, b in zip(c, c[1:])
        ]

    def test_roles_keep_props_out(self):
        from savepoint.ia import criacao, direcao

        def card(k, title, category="Personagem", state="Aprovado"):
            return dict(id=k, title=title, category=category, state=state, notes="", palette="")

        self.assertEqual(direcao.role_of(card(1, "Astro")), "Personagem")
        self.assertEqual(direcao.role_of(card(2, "Guia", direcao.GUIDE)), "Pose")
        self.assertEqual(direcao.role_of(card(3, "Estilo da vila")), "Estilo")
        self.assertEqual(direcao.role_of(card(4, "Astro 2"), ("Personagem",)), "Referência")
        cards = [dict(card(1, "Astro"), role="Personagem"), dict(card(3, "Café"), role="Estilo")]
        said = direcao.describe_refs(cards)
        self.assertIn("Imagem 1", said)
        self.assertIn("Imagem 2", said)
        self.assertIn("mãos", said)
        link = criacao.agent_link(["abc"], Path("C:/pasta com espaço"))
        self.assertTrue(link.startswith("codex://new?prompt="))
        self.assertNotIn(" ", link)
        self.assertIn("path=C%3A", link)

    def test_retry_sends_the_mistake(self):
        from savepoint.ia import direcao

        with TemporaryDirectory() as root:
            lib = Library(root)
            scope = lib.create("Teste")
            direcao.grant(lib, scope, True)
            data = dict(title="Astro", category="Personagem", notes="", state="Aprovado")
            ref = lib.save_piece(scope, data, Piece(Image.new("RGBA", (32, 32), "red")))
            code = direcao.enqueue(lib, scope, "Andar", "Pedido original", [ref])
            target = direcao.intake(lib, code)
            Image.new("RGBA", (64, 64), "blue").save(target)
            made = direcao.deliver(lib, code)
            again = direcao.retry(lib, scope, made, "A perna não trocou.")
            text = direcao.request_info(lib, again)["prompt"]
            self.assertIn("Pedido original", text)
            self.assertIn("A perna não trocou.", text)
            lib.db.close()

    def test_small_window_keeps_one_toolbar(self):
        app = studio.application()
        with TemporaryDirectory() as root:
            lib = Library(root)
            w = studio.Studio(lib)
            w.resize(1440, 900)
            w.load(lib.create("Teste"))
            before = w.tools.count()
            w.resize(1100, 700)
            w.reflow()
            app.processEvents()
            self.assertTrue(w.narrow)
            # Na janela estreita, Personagens vai para dentro de Animar.
            self.assertEqual(w.tools.count(), before - 1)
            w.close()
            lib.db.close()

    def test_every_study_has_art(self):
        from savepoint import resources
        from savepoint.icones import SHAPES, pixmap

        studio.application()

        self.assertEqual(len(list(resources.ART.glob("*.jpg"))), 196)
        for name in SHAPES:
            self.assertGreater(np.ptp([pixmap(name).toImage().pixelColor(x, y).alpha() for x in range(36) for y in range(36)]), 0, name)
        self.assertIn("consultar_pedido", resources.agent_guide())
        self.assertNotIn("@assets", resources.theme())

    def test_actions(self):
        self.assertEqual(set(boneco.NAMES), set(boneco.model().actions))
        for action in boneco.NAMES:
            poses, ms = boneco.sample(action, 3)
            self.assertTrue(poses and 40 <= ms <= 2000)
            self.assertTrue(all(np.isfinite(boneco.vertices(p)).all() for p in poses))

    def test_joints(self):
        pose = boneco.sample("Walk_Loop", 4)[0][1]
        for chibi in (0.0, 1.0):
            size = self.lengths(pose, chibi)
            for name, spot in boneco.handles(pose, chibi).items():
                for step in ((0.3, 0.4, 0.2), (-3, 2, -4), (0, -5, 0)):
                    new = boneco.drag(pose, name, spot + np.array(step), chibi)
                    np.testing.assert_allclose(self.lengths(new, chibi), size, atol=1e-6)
                    np.testing.assert_allclose(
                        new.r @ new.r.transpose(0, 2, 1), np.eye(3)[None].repeat(53, 0), atol=1e-6
                    )

    def test_reach_and_limits(self):
        pose = boneco.sample("Idle_Loop", 2)[0][0]
        spot = boneco.handles(pose)["Mão E"] + np.array([0.05, 0.15, 0.1])
        np.testing.assert_allclose(
            boneco.handles(boneco.drag(pose, "Mão E", spot))["Mão E"], spot, atol=0.01
        )
        m = boneco.model()
        head = m.index["DEF-head"]
        back = boneco.drag(pose, "Cabeça", boneco.handles(pose)["Cabeça"] + np.array([0, -1, -3]))
        angle, _ = boneco.angle_axis(m.r[head].T @ back.r[head])
        self.assertLessEqual(np.degrees(angle), 50.1)
        feet = boneco.handles(pose)
        low = boneco.handles(
            boneco.drag(pose, "Quadril", feet["Quadril"] + np.array([0, -0.3, 0]))
        )
        np.testing.assert_allclose(low["Pé E"], feet["Pé E"], atol=0.01)
        self.assertLess(low["Quadril"][1], feet["Quadril"][1] - 0.25)

    def test_turns(self):
        pose = boneco.sample("Sword_Attack", 6)[0][2]
        shots = [np.asarray(boneco.draw(pose, boneco.Camera(y, 6, 160))) for y in (0, 90, 180)]
        self.assertTrue(all((a != b).any() for a, b in zip(shots, shots[1:])))
        self.assertEqual(shots[0][0, 0, 3], 0)


class Screens(unittest.TestCase):
    def setUp(self):
        self.app = studio.QApplication.instance() or studio.QApplication([])
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.folder = Path(t.name)
        self.lib = Library(self.folder)
        self.addCleanup(self.lib.db.close)
        self.scope = self.lib.create("Teste")
        self.ui = studio.Studio(self.lib)
        self.addCleanup(self.ui.close)
        self.ui.load(self.scope)

    def test_puppet_flow(self):
        d = painel_boneco.PuppetDialog(self.ui)
        d.show()
        self.assertEqual(len(d.poses), 8)
        before = d.poses[0]
        at = d.stage.points()["Mão D"].toPoint()
        QTest.mousePress(d.stage, Qt.MouseButton.LeftButton, pos=at)
        QTest.mouseMove(d.stage, at + QPoint(25, -30))
        QTest.mouseRelease(d.stage, Qt.MouseButton.LeftButton, pos=at + QPoint(25, -30))
        self.assertIsNot(d.poses[0], before)
        d.back()
        self.assertIs(d.poses[0], before)
        yaw = d.stage.camera.yaw
        QTest.mousePress(d.stage, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
        QTest.mouseMove(d.stage, QPoint(60, 4))
        QTest.mouseRelease(d.stage, Qt.MouseButton.LeftButton, pos=QPoint(60, 4))
        self.assertNotEqual(d.stage.camera.yaw, yaw)
        d.count.setValue(4)
        d.write(self.folder)
        self.assertEqual(len(list(self.folder.glob("guia-*.png"))), 4)
        with Image.open(self.folder / "folha.png") as sheet:
            self.assertLess(sheet.width, sheet.height)  # Sem margem sobrando dos lados.
        self.assertIn("2 colunas por 2 linhas", (self.folder / "pedido.txt").read_text("utf8"))
        d.save()
        self.assertEqual(len(self.lib.piece(d.saved).frames), 4)
        self.assertEqual(self.lib.items(self.scope)[0]["state"], "Referência")

    def art(self, shift=0):
        """Pixel art de 20 × 20 ampliada 8 vezes, com ruído de cor e borda parcial."""
        small = Image.new("RGBA", (20, 20))
        ImageDraw.Draw(small).rectangle((4, 4, 14, 16), "#a03040", "#201020")
        ImageDraw.Draw(small).rectangle((7 + shift, 7, 9 + shift, 9), "#40d0b0")
        data = np.asarray(small.resize((160, 160), 0)).astype(int)
        noise = np.random.default_rng(3).integers(-5, 6, data.shape)
        noise[:, :, 3] = 0
        data = (data + noise).clip(0, 255)
        data[:, :, 3] = np.where(data[:, :, 3] > 0, 252, 0)
        return Image.fromarray(data.astype(np.uint8), "RGBA")

    def test_snap(self):
        out, pixel = pixels.snap([self.art()], 16, 8)
        self.assertEqual((len(out), pixel), (1, 8))
        self.assertLessEqual(pixels.count(out[0]), 16)
        self.assertLess(out[0].width, 24)
        self.assertEqual(set(np.unique(np.asarray(out[0])[:, :, 3])), {0, 255})
        two, _ = pixels.snap([self.art(), self.art(2)], 16, 8)
        a, b = (np.asarray(i) for i in two)
        self.assertEqual(two[0].size, (20, 20))
        self.assertTrue((a[12:] == b[12:]).all())
        self.assertTrue((a[7:10] != b[7:10]).any())
        even, _ = pixels.snap([self.art()], 16, 4)
        self.assertEqual(even[0].size, (40, 40))
        # Pixel art de verdade mantém a própria grade, sem cair no limite das artes lisas.
        rng = np.random.default_rng(5)
        tones = np.array([[30, 20, 40], [160, 60, 70], [220, 170, 90], [70, 120, 170]], np.uint8)
        real = [
            Image.fromarray(tones[rng.integers(0, 4, (40, 40))], "RGB").resize((320, 320), 0)
            for _ in range(2)
        ]
        kept, size = pixels.snap(real, 16)
        # A ferramenta pode medir metade do pixel real. A imagem sai igual.
        self.assertTrue(size > 2 and 8 % size == 0, size)
        self.assertLess(pixels.loss([pixels.solid(i) for i in real], kept), 5)
        with patch.object(pixels, "LOSS", 0):
            calm, size = pixels.snap([self.art(), self.art(2)], 16)
        self.assertEqual((size, calm[0].size), (2, (80, 80)))
        with self.assertRaises(ValueError):
            pixels.snap([Image.new("RGBA", (30, 30))])

    def test_snap_flow(self):
        doc = Piece(self.art())
        doc.frames = [Frame([self.art(k)], ms) for k, ms in ((0, 70), (2, 130))]
        info = dict(title="Item", category="Arte", notes="", state="Aprovado")
        key = self.lib.save_piece(self.scope, info, doc)
        original = self.lib.original(key)
        item = next(i for i in self.lib.items(self.scope) if i["id"] == key)
        d = pixels.SnapDialog(self.ui, self.lib, item)
        d.apply()
        d.toggle()
        d.advance()
        self.assertTrue(d.timer.isActive() and d.index == 1)
        d.toggle()
        self.assertTrue(d.auto.isChecked())
        found = d.pixel.value()
        d.pixel.stepUp()
        self.assertFalse(d.auto.isChecked())
        d.apply()
        self.assertEqual(d.pixel.value(), found + 1)
        d.save()
        self.assertEqual([f.ms for f in self.lib.piece(d.saved).frames], [70, 130])
        self.assertEqual(self.lib.original(key), original)
        small, big = d.after[0], self.lib.piece(d.saved).render(0)
        self.assertGreater(d.times, 1)
        self.assertEqual(big.size, (small.width * d.times, small.height * d.times))
        self.assertEqual(big.resize(small.size, 0).tobytes(), small.tobytes())
        self.assertEqual(pixels.count(big), pixels.count(small))
        d.size_.setCurrentIndex(1)
        d.save()
        self.assertEqual(self.lib.piece(d.saved).size, small.size)

    def test_save_image(self):
        info = dict(title="Item: 1", category="Arte", notes="", state="Aprovado")
        key = self.lib.save_piece(self.scope, info, Piece(Image.new("RGBA", (50, 30), "red")))
        item = next(i for i in self.lib.items(self.scope) if i["id"] == key)
        out = self.folder / "saida.png"
        for answer, size in ((True, (1500, 900)), (False, (50, 30))):
            with patch.object(studio, "confirm", return_value=answer):
                with patch("savepoint.widgets.save_path", return_value=out) as ask:
                    self.ui.save_image(item)
            self.assertEqual(ask.call_args.args[2], "Item- 1")
            with Image.open(out) as im:
                self.assertEqual(im.size, size)
        doc = Piece(self.art())
        doc.frames = [Frame([self.art(k)], 100) for k in (0, 2)]
        key = self.lib.save_piece(self.scope, info, doc)
        item = next(i for i in self.lib.items(self.scope) if i["id"] == key)
        gif = self.folder / "saida.gif"
        with patch("savepoint.widgets.save_path", return_value=gif):
            self.ui.save_image(item)
        with Image.open(gif) as im:
            self.assertEqual((im.n_frames, im.size), (2, (160, 160)))

    def test_sheet_request(self):
        import base64
        import io
        import json
        from savepoint import ponte
        from savepoint.ia import criacao, direcao

        p = self.lib.create("Folha")
        data = dict(title="Herói • arte", category="Personagem", notes="Capa verde", state="Aprovado")
        hero = self.lib.save_piece(p, data, Piece(Image.new("RGBA", (40, 60), "red")))
        self.ui.load(p)
        d = painel_boneco.PuppetDialog(self.ui)
        d.count.setValue(4)
        d.ask()
        self.ui.load(p, d.saved)
        c = criacao.Creation(self.ui, p)
        c.animate(d.saved, hero)
        self.assertEqual({r["id"] for r in c.selected()}, {hero, d.saved})
        text = c.description()
        self.assertIn("2 colunas por 2 linhas", text)
        self.assertIn("Capa verde", text)
        info = c.sheet()
        self.assertEqual(info["frames"], 4)
        direcao.grant(self.lib, p, True)
        code = direcao.enqueue(self.lib, p, "Andar", text, [hero, d.saved], [d.saved], info)
        parts = ponte.invoke(self.lib, "consultar_pedido", dict(pedido=code))
        with Image.open(io.BytesIO(base64.b64decode(parts[2]["data"]))) as im:
            self.assertGreater(im.height, 900)
        self.assertIn("Quadro 4: ", text)
        self.assertIn("As pernas trocam", text)
        self.assertIn("PERSONAGEM", text)
        # A imagem devolvida tem medida quebrada, como costuma vir do gerador.
        back = Image.new("RGBA", (201, 101))
        for n, color in enumerate(("red", "blue", "lime", "white")):
            back.paste(color, (n % 2 * 100 + 30, n // 2 * 50 + 10, n % 2 * 100 + 60, n // 2 * 50 + 40))
        back.save(direcao.intake(self.lib, code))
        views = ponte.invoke(self.lib, "entregar_arte", dict(pedido=code))
        self.assertEqual([v["type"] for v in views], ["text"] + ["image"] * 3)
        self.assertTrue(self.lib.db.execute("SELECT 1 FROM requests WHERE id=?", (code,)).fetchone())
        reply = ponte.invoke(self.lib, "entregar_arte", dict(pedido=code, conferido="sim"))
        doc = self.lib.piece(json.loads(reply[0]["text"])["ficha"])
        self.assertEqual((len(doc.frames), doc.size), (4, (100, 50)))
        self.assertEqual(doc.render(2).getpixel((45, 25)), (0, 255, 0, 255))
        sheets = [i for i in self.lib.items(p) if i["category"] == "Folha de quadros"]
        with Image.open(io.BytesIO(self.lib.original(sheets[0]["id"]))) as kept:
            self.assertEqual(kept.size, (201, 101))
        self.assertFalse(self.lib.db.execute("SELECT 1 FROM request_sheets").fetchall())

    def test_reference_limit(self):
        from savepoint.ia import criacao

        p = self.lib.create("Limite")
        for n in range(4):
            data = dict(title=str(n), category="Arte", notes="", state="Aprovado")
            self.lib.save_piece(p, data, Piece(Image.new("RGBA", (9, 9), "red")))
        c = criacao.Creation(self.ui, p)
        for n in range(4):
            c.refs.item(n).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(len(c.selected()), 3)

    def test_uneven_sheet(self):
        from savepoint.atelie.folha import cells

        boxes = list(cells((1543, 1019), 2, 2, 4, 0, 0, False))
        self.assertEqual(boxes[0], (0, 0, 771, 509))
        self.assertEqual({(r - x, b - y) for x, y, r, b in boxes}, {(771, 509)})
        with self.assertRaises(ValueError):
            list(cells((10, 10), 2, 2, 5, 0, 0, False))

    def test_broken_middle(self):
        from savepoint.atelie.editor import Editor

        doc = Piece(self.art())
        doc.add_frame(0)
        e = Editor(self.ui, self.scope, doc, "Teste")
        with patch.object(intervalos, "between", return_value=(self.art(), 60)):
            with patch("savepoint.widgets.warn") as warned:
                intervalos.insert_middle(e)
        warned.assert_called_once()
        self.assertEqual(len(e.doc.frames), 2)


if __name__ == "__main__":
    unittest.main()

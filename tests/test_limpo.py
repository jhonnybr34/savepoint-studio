import base64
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
from savepoint import ponte, studio
from savepoint.animacao import boneco, limpo, painel_limpo, revisar
from savepoint.atelie import pixels
from savepoint.atelie.arte import Frame, Piece, encode
from savepoint.biblioteca.memoria import Library
from savepoint.ia import criacao, direcao


def figure(size=(200, 200), k=1.0, at=(0, 0), legs=20, color="#8A3040"):
    """Boneco com cabeça, tronco e pernas abertas, em qualquer escala e lugar."""
    im = Image.new("RGBA", size)
    d = ImageDraw.Draw(im)
    p = lambda *v: [at[i % 2] + c * k for i, c in enumerate(v)]
    d.ellipse(p(70, 20, 120, 70), fill="#E0B090")
    d.rectangle(p(80, 70, 110, 120), fill=color)
    d.polygon(p(82, 120, 96, 120, 90 - legs, 180, 78 - legs, 180), fill="#203050")
    d.polygon(p(94, 120, 108, 120, 112 + legs, 180, 100 + legs, 180), fill="#304060")
    return im


def look(doc):
    """Desenho e tempo de cada quadro. O arquivo guardado muda com a hora."""
    return [(doc.render(i).tobytes(), f.ms) for i, f in enumerate(doc.frames)]


class Clean(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.lib = Library(Path(self.temp.name) / "perfil")
        self.p = self.lib.create("Jogo")
        self.hero = self.lib.save_piece(
            self.p, dict(title="Astro • arte", category="Personagem", notes="Óculos dourados", state="Aprovado"), Piece(figure((400, 400), 2))
        )
        frames = [figure(at=(0, y), legs=n) for y, n in ((0, 25), (0, 3), (9, 25), (9, 3))]
        doc = Piece(frames[0])
        doc.frames = [Frame([im], 333) for im in frames]
        self.key = self.lib.save_piece(self.p, dict(title="Astro • andar", category="Animação", notes="", state="Em revisão"), doc)
        direcao.grant(self.lib, self.p, True)
        self.images = frames

    def tearDown(self):
        self.lib.db.close()
        self.temp.cleanup()

    def item(self, key=None):
        return next(c for c in self.lib.items(self.p) if c["id"] == (key or self.key))

    def deliver(self, code, im):
        im.save(direcao.intake(self.lib, code))
        first = ponte.invoke(self.lib, "entregar_arte", dict(pedido=code))
        self.assertIn("Falta conferir", first[0]["text"])
        self.assertEqual(first[1]["type"], "image")
        return json.loads(ponte.invoke(self.lib, "entregar_arte", dict(pedido=code, conferido="sim"))[0]["text"])["ficha"]

    def test_fit_and_floor(self):
        big = figure((700, 640), 2.7, (90, 40), 25)
        scale, x, y, score = limpo.place(big, limpo.mask(self.images[0]))
        self.assertAlmostEqual(scale, 1 / 2.7, delta=0.01)
        self.assertAlmostEqual(x, -90 / 2.7, delta=2)
        self.assertGreater(score, 0.93)
        floor, _ = limpo.drift(self.images)
        self.assertGreater(floor, 0.05)
        out = limpo.build(self.images, {0: big})
        self.assertEqual(len({im.size for im in out}), 1)
        self.assertLess(limpo.drift(out)[0], 0.01)
        # O quadro novo mantém o tamanho em que foi desenhado e o rascunho acompanha.
        tall = [limpo.box(im)[3] - limpo.box(im)[1] for im in out]
        self.assertAlmostEqual(tall[0], 160 * 2.7, delta=8)
        self.assertLess(max(tall) - min(tall), 14)

    def test_time(self):
        self.assertEqual(boneco.sample("Walk_Loop", 8)[1], 112)
        self.assertEqual(limpo.suggested(self.lib, self.item(), self.lib.piece(self.key), 8), 110)
        times = limpo.rhythm([figure(at=(x, 0)) for x in (0, 3, 60, 63, 60)], 100, "Golpe com peso")
        self.assertEqual(times, [70, 160, 220, 70, 70])
        self.assertEqual(limpo.rhythm(self.images, 90, "Igual em todos"), [90] * 4)

    def test_request_cycle(self):
        hero = limpo.heroes(self.lib, self.p, self.item())[0]
        self.assertEqual(hero["id"], self.hero)
        code = limpo.ask(self.lib, self.p, self.item(), 0, hero, self.images)
        with self.assertRaises(ValueError):
            limpo.ask(self.lib, self.p, self.item(), 0, hero, self.images)
        parts = ponte.invoke(self.lib, "consultar_pedido", dict(pedido=code))
        info = json.loads(parts[0]["text"])
        self.assertIn("Dela vem SÓ a pose", info["briefing"])
        self.assertIn("Óculos dourados", info["briefing"])
        self.assertIn("A imagem 2 é o rascunho", info["briefing"])
        self.assertEqual(len(parts), 3)
        with Image.open(io.BytesIO(base64.b64decode(parts[2]["data"]))) as im:
            self.assertEqual(max(im.size), limpo.POSE)
        first = self.deliver(code, figure((600, 600), 3, legs=25))
        self.assertEqual(limpo.progress(self.lib, self.key)[0], dict(card=first, state="Em revisão", waiting=False))
        # Recusar libera o lugar. Refazer com correção volta para o mesmo quadro.
        again = direcao.retry(self.lib, self.p, first, "Mão torta")
        self.assertTrue(limpo.progress(self.lib, self.key)[0]["waiting"])
        self.assertEqual(len(ponte.invoke(self.lib, "consultar_pedido", dict(pedido=again))), 3)
        self.lib.edit(first, dict(title="x", category="Arte", notes="", state="Recusado"))
        second = self.deliver(again, figure((600, 600), 3, legs=25))
        self.lib.edit(second, dict(title="Quadro 1", category="Arte", notes="", state="Aprovado"))
        self.assertEqual(limpo.progress(self.lib, self.key)[0]["card"], second)
        # O aprovado vira modelo do próximo, e o do meio recebe as duas poses.
        code = limpo.ask(self.lib, self.p, self.item(), 1, hero, self.images)
        parts = ponte.invoke(self.lib, "consultar_pedido", dict(pedido=code))
        self.assertEqual(len(parts), 4)
        text = json.loads(parts[0]["text"])["briefing"]
        self.assertIn("A imagem 3 é um rascunho com duas poses", text)
        self.assertIn("mais BAIXO", text)
        self.assertLess(len(text), 12000)
        self.deliver(code, figure((600, 600), 3, legs=14))
        ready, middles = limpo.gather(self.lib, self.item(), self.images)
        self.assertEqual((list(ready), list(middles)), ([0], [0]))
        self.assertEqual(len(limpo.build(self.images, ready, middles)), 5)
        # Cancelar o pedido ou apagar a animação não deixa sobra.
        limpo.ask(self.lib, self.p, self.item(), 2, hero, self.images)
        with self.lib.db:
            self.lib.db.execute("DELETE FROM requests")
        self.assertNotIn(2, limpo.progress(self.lib, self.key))
        limpo.ask(self.lib, self.p, self.item(), 2, hero, self.images)
        with self.lib.db:
            self.lib.db.execute("DELETE FROM cards WHERE id=?", (self.key,))
        self.assertFalse(self.lib.db.execute("SELECT 1 FROM clean_frames UNION SELECT 1 FROM requests").fetchall())
        self.assertTrue(self.lib.original(second))

    def test_background(self):
        page = Image.new("RGBA", (300, 300), "white")
        page.alpha_composite(figure((300, 300), 1.4))
        im = limpo.cleared(encode(page))
        self.assertEqual(im.getpixel((2, 2))[3], 0)
        rng = np.random.default_rng(1)
        noisy = Image.fromarray(rng.integers(0, 255, (80, 80, 3), np.uint8), "RGB")
        with self.assertRaises(ValueError):
            limpo.cleared(encode(noisy.convert("RGBA")))

    def test_window(self):
        ui = studio.Studio(self.lib)
        ui.load(self.p, self.key)
        d = painel_limpo.CleanDialog(ui, self.item())
        self.assertEqual(d.strip.count(), 8)
        self.assertTrue(d.floor.isChecked() and d.steady.isChecked())
        self.assertFalse(d.rest.isEnabled())
        self.assertEqual(d.ms.value(), 225)
        with patch.object(painel_limpo, "confirm", return_value=True), patch.object(criacao, "hand_over") as sent:
            d.ask([0])
        code = sent.call_args[0][2][0]
        self.assertFalse(d.one.isEnabled())
        new = self.deliver(code, figure((600, 600), 3, legs=25))
        self.lib.edit(new, dict(title="Quadro 1", category="Arte", notes="", state="Aprovado"))
        d.fill()
        self.assertTrue(d.rest.isEnabled())
        self.assertEqual(d.missing(), [2, 4, 6])
        before = look(self.lib.piece(self.key))
        with patch.object(painel_limpo, "confirm", return_value=True):
            d.save()
        made = self.item(d.saved)
        self.assertEqual((made["state"], made["title"]), ("Em revisão", "Astro • andar • a limpo"))
        self.assertEqual(self.lib.piece(d.saved).frames[0].ms, 225)
        self.assertEqual(look(self.lib.piece(self.key)), before)
        ui.close()

    def test_single_painted_image_keeps_size(self):
        rng = np.random.default_rng(2)
        smooth = Image.fromarray(rng.integers(0, 255, (30, 30, 3), np.uint8), "RGB").resize((600, 600), Image.Resampling.BICUBIC)
        with patch.object(pixels, "run_tool", side_effect=lambda im, folder, colors, pixel=None: pixels.solid(im.resize((100, 100)) if not pixel else im.quantize(48).convert("RGBA"))), \
             patch.object(pixels, "LOSS", 1):
            out, pixel = pixels.snap([smooth.convert("RGBA")])
        self.assertEqual((pixel, out[0].size), (2, (300, 300)))

    def test_every_action_has_the_right_study(self):
        for name in boneco.NAMES.values():
            lists = direcao.groups(self.lib.topics, name, "Pose de animação")
            self.assertTrue(direcao.other(name) or direcao.motion(name), name)
            self.assertIn(lists[0][0]["category"], ("Animação", "Anatomia", "Efeitos"), name)
        first = lambda s: [t["title"] for t in direcao.groups(self.lib.topics, s, "Pose de animação")[0]]
        self.assertIn("Impacto recebido", first("Levar golpe no peito"))
        self.assertNotIn("Mão fechada", first("Levar golpe no peito"))
        self.assertIn("Tiro e projétil", first("Pistola • atirar"))
        self.assertIn("Rastro de lâmina", first("Golpe de espada"))
        self.assertIn("Efeito que segue a ação", first("Soco cruzado"))
        for titles in (o[2] for o in direcao.OTHERS):
            self.assertLessEqual(set(titles), {t["title"] for t in self.lib.topics})

    def test_beats(self):
        lines = lambda a, n: boneco.describe(boneco.sample(a, n)[0], boneco.Camera(yaw=90), 0, a)
        sword = lines("Sword_Attack", 6)
        self.assertEqual([i + 1 for i, s in enumerate(sword) if "desenhe o rastro da arma" in s], [3])
        self.assertIn("preparo", sword[1])
        self.assertIn("sem rastro", sword[3])
        self.assertIn("impacto, a pose mais forte", lines("Hit_Chest", 6)[0])
        walk = " ".join(lines("Walk_Loop", 8))
        self.assertIn("flutuam para cima", walk)
        self.assertIn("atrasados", walk)
        self.assertNotIn("rastro", walk)

    def test_flash(self):
        images = [figure(at=(x, 0)) for x in (40, 20, 5, 0)]
        doc = limpo.assembled(images, 100, "Dano com clarão")
        self.assertEqual([f.ms for f in doc.frames], [50, 160, 120, 120, 120])
        self.assertGreater(np.asarray(doc.render(0))[90, 135, :3].min(), 180)
        self.assertEqual(doc.render(1).tobytes(), images[0].tobytes())

    def test_review(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest

        ring = {i: (100 + 40 * np.cos(i * np.pi / 4), 100 + 40 * np.sin(i * np.pi / 4)) for i in range(8)}
        self.assertIsNone(revisar.stray(ring, 160))
        self.assertEqual(revisar.stray({**ring, 3: (150, 180)}, 160), 3)
        page = np.asarray(revisar.onion(self.images, 1))
        self.assertEqual(page[40, 95, 3], 255)
        self.assertTrue(((page[..., 3] > 0) & (page[..., 3] < 255)).any())
        ui = studio.Studio(self.lib)
        ui.load(self.p, self.key)
        before = look(self.lib.piece(self.key))
        d = revisar.ReviewDialog(ui, self.item())
        d.show()
        self.app.processEvents()
        d.tracing.setChecked(True)
        for _ in range(4):
            QTest.mouseClick(d.view, Qt.MouseButton.LeftButton, pos=QPoint(d.view.width() // 2, d.view.height() // 2))
        self.assertEqual(len(d.points), 4)
        self.assertAlmostEqual(d.points[0][0], 100, delta=2)
        self.assertEqual(d.index, 0)
        d.toggle()
        self.assertTrue(d.timer.isActive())
        d.step(1)
        self.assertFalse(d.timer.isActive())
        d.tabs.setCurrentIndex(1)
        self.assertFalse(d.parts.image.isNull())
        d.close()
        self.assertEqual(look(self.lib.piece(self.key)), before)
        ui.close()


if __name__ == "__main__":
    unittest.main()

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import json
import unittest
from pathlib import Path
from PIL import Image
import cv2
import numpy as np
from savepoint.atelie.arte import Piece, encode
from savepoint.biblioteca.memoria import Library
from savepoint.ia import direcao
from savepoint.animacao import video


class Animation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
        self.lib = Library(self.path / "perfil1")
        self.id = self.lib.create("Teste")
        self.raw = encode(Image.new("RGB", (12, 12), "red"))
        self.data = dict(title="Arma", category="Itens", notes="", state="Referência")

    def tearDown(self):
        self.lib.db.close()
        self.temp.cleanup()

    def clip(self):
        path = self.path / "ação.mp4"
        v = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 24, (160, 120))
        self.assertTrue(v.isOpened())
        for i in (0, 0, 2, 3):
            a = np.zeros((120, 160, 3), np.uint8)
            a[:, :, 1] = 255
            a[60:100, 50 + i * 12 : 80 + i * 12] = (0, 0, 255)
            v.write(a)
        v.release()
        return video.scan(path)

    def test_select(self):
        clip = self.clip()
        self.assertEqual(len(clip.thumbs), 4)
        self.assertIn(1, clip.still)
        clips = [clip, clip]
        seq = [(1, 3, 180), (0, 0, 40), (0, 2, 90)]
        path = self.path / "s.json"
        path.write_text(json.dumps(video.recipe(clips, seq, 1)), "utf8")
        self.assertEqual(video.load_recipe(path, clips), (seq, 1))
        with self.assertRaises(ValueError):
            video.load_recipe(path, [clip])
        with self.assertRaises(ValueError):
            video.validate(clips, [(0, -1, 10)])
        doc = video.assemble(clips, seq)
        saved = Piece.unpack(doc.pack())
        self.assertEqual([f.ms for f in saved.frames], [180, 40, 90])
        self.assertEqual(saved.render().getpixel((0, 0))[3], 0)
        self.assertGreater(saved.render(0).getbbox()[0], saved.render(1).getbbox()[0])
        self.assertEqual(video.assemble([clip], [(0, 1, 80)], 0).size, clip.size)

    def test_one_request(self):
        k = self.lib.add(self.id, self.data, self.raw)
        direcao.grant(self.lib, self.id, True)
        with self.assertRaises(ValueError):
            direcao.enqueue(self.lib, self.id, "teste", "texto", [k])
        code = direcao.enqueue(self.lib, self.id, "teste", "texto", [k], [k])
        req = direcao.request_info(self.lib, code)
        self.assertIsNotNone(direcao.request_image(self.lib, req, k)["png"])
        with self.assertRaises(ValueError):
            direcao.approved_card(self.lib, self.id, k)
        direcao.deliver(self.lib, code, self.raw)
        with self.assertRaises(ValueError):
            direcao.request_image(self.lib, req, k)
        self.assertFalse(self.lib.db.execute("SELECT * FROM request_images").fetchall())

    def test_purpose(self):
        k = self.lib.add(self.id, self.data, self.raw)
        self.lib.edit(k, dict(self.data, state="Aprovado"))
        self.assertEqual(self.lib.items(self.id)[0]["purpose"], "Referência")
        self.lib.add(0, dict(self.data, title="Privado"))
        path = self.path / "teste.sps"
        self.lib.export(self.id, path)
        b = Library(self.path / "perfil2")
        try:
            items = b.items(b.restore(path))
            self.assertEqual(
                [(it["title"], it["state"], it["purpose"]) for it in items],
                [("Arma", "Aprovado", "Referência")],
            )
            self.assertFalse(b.items(0))
        finally:
            b.db.close()

    def test_action(self):
        self.lib.add(
            0,
            dict(
                self.data,
                category="Estudos",
                title="Movimento",
                notes="## Correr\n" + "passada " * 100 + "fim do trecho\n## Itens\nerrado",
            ),
        )
        s = direcao.brief(self.lib, self.id, "personagem correndo", "Personagem", personal=True)
        self.assertIn("Corrida e voo", s)
        self.assertIn("fim do trecho", s)
        self.assertNotIn("errado", s)
        self.assertNotIn("Moldura natural", s)

    def test_sheet(self):
        from savepoint.atelie.folha import cells

        self.assertEqual(
            list(cells((23, 23), 2, 2, 3, 1, 1, True)),
            [(1, 1, 11, 11), (1, 12, 11, 22), (12, 1, 22, 11)],
        )
        # A sobra de um pixel fica de fora.
        self.assertEqual(
            list(cells((23, 24), 2, 2, 3, 1, 1, True)), list(cells((23, 23), 2, 2, 3, 1, 1, True))
        )

    def test_tutorial(self):
        from savepoint.biblioteca.catalogo import coverage

        link = "https://tips.clip-studio.com/pt-br/articles/1234"
        rows = [dict(title="Clip Studio", notes="- 1234 Teste")]
        self.assertEqual(coverage(rows)[0]["status"], "Só link")
        rows.append(
            dict(
                id=7,
                title="Teste",
                purpose="Estudo",
                notes="Revisado pelo artista\n" + link + "\nLuz",
            )
        )
        self.assertEqual(coverage(rows)[0]["status"], "Revisado")

    def test_ui(self):
        from savepoint import studio
        from savepoint.animacao.poses import PoseDialog
        from savepoint.animacao.montagem import Montage

        app = studio.application()
        w = studio.Studio(self.lib)
        k = self.lib.add(self.id, self.data, self.raw)
        direcao.grant(self.lib, self.id, True)
        direcao.enqueue(self.lib, self.id, "fila", "texto", [])
        w.load(self.id, k)
        w.show()
        self.assertEqual(w.section(), "Referências")
        w.sections.setCurrentIndex(2)
        app.processEvents()
        self.assertEqual(w.visible_cards[0]["title"], "fila")
        d = Montage(w)
        d.show()
        d.add_clip(self.clip().path)
        d.append_rows([0, 3])
        d.move(-1)
        d.ms.setValue(180)
        self.assertEqual(d.seq[0], (0, 3, 180))
        self.assertTrue(d.preview())
        d.toggle()
        d.stop()
        d.remove()
        self.assertIsNone(d.cache)
        d.dirty = False
        d.close()
        g = PoseDialog(w)
        g.show()
        g.add_pose()
        g.preset("Impacto")
        g.add_pose()
        g.next_pose()
        self.assertNotEqual(*g.saved)
        g.board.grab()
        g.close()
        w.close()
        app.processEvents()

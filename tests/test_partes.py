import unittest, json, tempfile
from dataclasses import replace
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt
from savepoint.atelie.arte import Piece, encode
from savepoint.atelie import partes
from savepoint import ponte
from savepoint import studio
from savepoint.ia import direcao
from savepoint.atelie.editor import Editor
from savepoint.biblioteca.memoria import Library
from savepoint.atelie.painel_partes import Parts
from savepoint.animacao.intervalos import between


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.lib = Library(self.root)
        self.addCleanup(self.lib.db.close)
        self.p = self.lib.create("Teste")
        self.meta = dict(title="Lia", category="Arte", state="Aprovado", notes="")
        self.im = Image.new("RGBA", (64, 64))
        self.im.paste("red", (5, 5, 45, 45))
        self.doc = Piece(self.im)
        self.frame = self.doc.frames[0]
        self.head = partes.add(self.frame, 0, "Cabeça", (4, 4, 54, 54))
        mask = Image.new("L", self.im.size, 255)
        mask.putpixel((10, 10), 0)
        self.eye = partes.add(self.frame, 0, "Olhos", (7, 7, 42, 28), mask, self.head.id)
        self.card = self.lib.save_piece(self.p, self.meta, self.doc)
        direcao.grant(self.lib, self.p, True)

    def call(self, name, **kw):
        return json.loads(ponte.invoke(self.lib, name, dict(projeto=self.p, **kw))[0]["text"])

    def test_palette(self):
        im = Image.frombytes(
            "RGBA", (128, 128), b"".join(bytes((i // 256, i % 256, 23, 180)) for i in range(16384))
        )
        mask = Image.new("L", im.size, 255)
        g = partes.grid(im, (0, 0, *im.size), mask)
        self.assertEqual(len(g["paleta"]), 16384)
        result, count = partes.apply(im, g, g["linhas"], g["paleta"], mask)
        self.assertEqual((result.tobytes(), count), (im.tobytes(), 0))
        self.assertNotIn("?", str(g))

    def test_mask(self):
        doc = self.lib.piece(self.card)
        frame = doc.frames[0]
        self.assertEqual(frame.parts, self.frame.parts)
        m = partes.allowed(frame.parts, 0, self.eye.id, (0, 0, 64, 64))
        self.assertEqual(m.getpixel((10, 10)), 0)
        self.assertEqual(m.getpixel((11, 10)), 255)
        frame.parts = (frame.parts[0], replace(frame.parts[1], locked=True))
        self.assertEqual(partes.allowed(frame.parts, 0, "", (0, 0, 64, 64)).getpixel((11, 10)), 0)
        doc.add_frame(0)
        self.assertEqual(doc.frames[1].parts, frame.parts)
        self.assertEqual(doc.clone().frames[0].parts, frame.parts)

    def test_mcp(self):
        base = dict(ficha=self.card, parte=self.eye.id, lado=32, coluna=0, linha=0)
        g = self.call("ler_bloco", **base)
        self.assertEqual(g["linhas"][3][3], "#")
        for x, y, tag in [(3, 3, g["versao"]), (1, 1, "changed"), (32, 0, g["versao"])]:
            with self.assertRaises(ValueError):
                self.call(
                    "propor_bloco", **base, versao=tag, mudancas=json.dumps([[x, y, "#00FF00"]])
                )
        info = self.call("propor_bloco", **base, versao=g["versao"], mudancas='[[0,0,"#00FF00"]]')
        self.assertEqual(self.lib.piece(info["ficha"]).render().getpixel((7, 7)), (0, 255, 0, 255))
        self.assertEqual(self.lib.piece(self.card).render().tobytes(), self.im.tobytes())
        self.assertEqual(len(self.call("listar_partes", ficha=self.card)["partes"]), 2)
        direcao.grant(self.lib, self.p, False)
        with self.assertRaises(ValueError):
            self.call("ler_bloco", **base)

    def test_text(self):
        response = self.call(
            "criar_por_grade",
            titulo="Flor",
            grade=json.dumps(dict(paleta={"A": "#aa116688"}, linhas=["A.", ".A"])),
        )
        self.assertEqual(
            self.lib.piece(response["ficha"]).frames[0].layers[0].getpixel((0, 0)),
            (170, 17, 102, 136),
        )

    def test_panel(self):
        w = studio.Studio(self.lib)
        ed = Editor(w, self.p, self.doc, "Teste")
        ed.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d = Parts(ed)
        d.tree.setCurrentItem(d.tree.topLevelItem(0).child(0).child(0))
        d.lines.setPlainText("." + d.lines.toPlainText()[1:])
        d.col.setValue(2)
        self.assertEqual(d.image.getpixel((7, 7))[3], 0)
        self.assertEqual(d.rect, (39, 7, 42, 28))
        d.lines.setPlainText("." + d.lines.toPlainText()[1:])
        d.apply_block()
        d.undo_block()
        self.assertEqual(d.image.getpixel((39, 7))[3], 255)
        d.lines.setPlainText("." + d.lines.toPlainText()[1:])
        d.finish()
        self.assertEqual(d.image.getpixel((39, 7))[3], 0)
        self.assertEqual(ed.active().getpixel((39, 7))[3], 255)
        w.deleteLater()

    def test_motion(self):
        other = Image.new("RGBA", self.im.size)
        other.paste("red", (15, 5, 55, 45))
        im, error = between(self.im, other)
        self.assertEqual(im.getbbox(), (10, 5, 50, 45))
        self.assertEqual(error, 0)
        self.assertEqual(between(self.im, self.im)[0].tobytes(), self.im.tobytes())

    def test_queue(self):
        args = dict(ficha=self.card, descricao="Lia andando", chave="a")
        plan = self.call("planejar_animacao", **args)
        self.assertEqual(self.call("planejar_animacao", **args), plan)
        self.assertEqual(len(plan["fases"]), 4)
        self.assertRaises(
            ValueError, self.call, "montar_animacao", plano=plan["plano"], modo="pixel"
        )
        r1 = self.call("reservar_pedido", executor="a")
        self.assertEqual(r1, self.call("reservar_pedido", executor="a"))
        self.assertNotEqual(r1, self.call("reservar_pedido", executor="b"))
        for r in plan["fases"]:
            card = direcao.deliver(self.lib, r["pedido"], encode(self.im))
            self.lib.edit(card, self.meta)
        run = dict(plano=plan["plano"], modo="pixel")
        record = self.call("montar_animacao", **run)
        self.assertEqual(self.call("montar_animacao", **run)["ficha"], record["ficha"])
        doc = self.lib.piece(record["ficha"])
        self.assertEqual(len(doc.frames), 8)
        for f in doc.frames[::2]:
            self.assertEqual(f.layers[0].tobytes(), self.im.tobytes())

    def test_profiles(self):
        other = Library(self.root / "outro")
        self.addCleanup(other.db.close)
        self.assertFalse(other.projects())
        self.assertRaises(
            ValueError, ponte.invoke, other, "listar_partes", dict(projeto=self.p, ficha=self.card)
        )

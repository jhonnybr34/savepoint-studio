from tempfile import TemporaryDirectory
import json, unittest
from PIL import Image
import numpy as np
from savepoint.ia import preparo as prep
from savepoint import studio
from savepoint.ia import direcao
from savepoint import ponte
from savepoint.atelie.arte import Piece, encode
from savepoint.biblioteca.memoria import Library
from savepoint.atelie.painel_partes import Parts
from savepoint.atelie.editor import Editor


class Prepare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library(tmp.name)
        self.addCleanup(self.lib.db.close)
        self.p = self.lib.create("Teste")
        direcao.grant(self.lib, self.p, True)
        yy, xx = np.mgrid[:64, :96]
        self.im = Image.fromarray(np.dstack([xx + 90, yy + 80, xx + yy, 100 + yy]).astype("uint8"))
        self.doc, self.small = prep.prepare(self.im, (48, 32), 32)

    def test_native(self):
        copy = Piece.unpack(self.doc.pack())
        self.assertEqual(copy.frames[0].layers[0].tobytes(), self.im.tobytes())
        self.assertEqual(prep.map_image(self.im, copy.prep).tobytes(), self.small.tobytes())
        self.assertLessEqual(prep.rgb_count(self.small), 32)
        self.assertEqual(
            self.small.getchannel("A").tobytes(),
            prep.project(self.im, self.small.size).getchannel("A").tobytes(),
        )
        self.assertEqual(self.doc.prep["size"], [48, 32])
        self.assertRaises(ValueError, prep.validate, dict(copy.prep, size=[50000, 1]), self.im.size)

    def test_pixel(self):
        im = Image.new("RGBA", (64, 64), "red")
        guide, info = prep.choose(im)
        self.assertEqual((guide.size, guide.tobytes()), (im.size, im.tobytes()))
        self.assertIsNone(info["palette"])
        self.assertRaises(ValueError, prep.choose, Image.new("RGBA", (64, 64)))

    def test_mcp(self):
        card = prep.save(self.lib, self.p, "A", self.doc)

        def call(name, **args):
            return json.loads(
                ponte.invoke(
                    self.lib,
                    name,
                    dict(projeto=self.p, ficha=card, parte="", lado=16, coluna=0, linha=0, **args),
                )[0]["text"]
            )

        self.assertRaises(ValueError, call, "ler_mapa")
        with self.lib.db:
            self.lib.db.execute("UPDATE cards SET state='Aprovado' WHERE id=?", (card,))
        m = call("ler_mapa")
        self.assertEqual(m["mapa"], [48, 32])
        self.assertLessEqual(len(m["paleta"]), 32)
        self.assertRaises(
            ValueError, call, "propor_mapa", versao="velha", mudancas='[[2,3,"#FFFFFF"]]'
        )
        out = call("propor_mapa", versao=m["versao"], mudancas='[[2,3,"#FFFFFF"]]')
        a = np.asarray(self.lib.piece(out["ficha"]).render())
        b = np.asarray(self.im)
        self.assertTrue(np.array_equal(a[:, :, 3], b[:, :, 3]))
        self.assertEqual(
            np.argwhere(np.any(a != b, axis=2)).tolist(), [[6, 4], [6, 5], [7, 4], [7, 5]]
        )
        direcao.grant(self.lib, self.p, False)
        self.assertRaises(ValueError, call, "ler_mapa")

    def test_panel(self):
        w = studio.Studio(self.lib)
        ed = Editor(w, self.p, self.doc, "A")
        d = Parts(ed)
        self.assertTrue(d.use_map.isChecked())
        self.assertLessEqual(len(d.base["paleta"]), 32)
        out, n = d.preview()
        self.assertEqual(n, 0)
        self.assertEqual(out.tobytes(), self.im.tobytes())
        d.use_map.setChecked(False)
        self.assertGreater(len(d.base["paleta"]), 32)
        d.reject()
        w.deleteLater()

    def test_mcp_keeps_hidden_rgb(self):
        im = self.im.copy()
        im.putpixel((0, 0), (46, 183, 17, 0))
        key = self.lib.add(
            self.p, dict(title="Teste", notes="", state="Aprovado", category="Arte"), encode(im)
        )
        r = ponte.invoke(self.lib, "preparar_arte", dict(projeto=self.p, ficha=key))
        k = json.loads(r[0]["text"])["ficha"]
        self.assertEqual(self.lib.piece(k).frames[0].layers[0].tobytes(), im.tobytes())

    def test_studies_come_back_whole(self):
        """Um estudo exportado volta como uma ficha só, e não picado por título."""
        from pathlib import Path

        from savepoint.biblioteca.importar_estudos import import_files

        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "luz.md"
            f.write_text("# Luz\n\n" + "\n\n".join(f"## Parte {i}\n" + "texto " * 40 for i in range(9)), "utf8")
            self.assertEqual(import_files([f], self.lib), 1)
            self.assertEqual(import_files([f], self.lib), 0)
            f.write_text(f.read_text("utf8") + "\n\n## Longa\n" + "linha comprida\n" * 900, "utf8")
            import_files([f], self.lib)
        card = self.lib.items(0)[0]
        self.assertEqual((card["title"].split(" · ")[0], card["purpose"]), ("Luz", "Estudo"))

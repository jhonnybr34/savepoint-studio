from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import subprocess
import sys
import unittest
import zipfile
from unittest.mock import patch

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtGui import QColor
import numpy as np
from savepoint import studio
from savepoint.ia import visao
from savepoint.atelie import editor
from savepoint.ia import gerador
from savepoint.ia import criacao
from savepoint import ponte
from savepoint.biblioteca import catalogo
from savepoint.atelie.arte import (
    Piece,
    encode,
    decode,
    inspect_image,
    compare,
    replace_region,
    filtered,
    check_size,
    FILTERS,
    blank,
    read_sequence,
    sequence_qa,
    crop_empty,
)
from savepoint.ia.direcao import brief, rank_cards, enqueue, shared, grant, intake, deliver
from savepoint.biblioteca.memoria import Library, PESSOAL


def note(title="Peça", state="Aprovado", notes=""):
    return dict(title=title, category="Cenário", notes=notes, state=state)


def sample():
    doc = Piece(Image.new("RGBA", (25, 20), "#112233"))
    above = blank(doc.size)
    ImageDraw.Draw(above).rectangle((3, 4, 8, 10), fill="#bc084f")
    doc.add_layer("Céu", above)
    doc.add_frame(0, False)
    doc.frames[1].layers[0] = Image.new("RGBA", doc.size, "#fe2310")
    doc.frames[1].ms = 140
    return doc


class Local(unittest.TestCase):
    def setUp(self):
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.lib = Library(self.root)
        self.addCleanup(self.lib.db.close)
        self.project = self.lib.create("Jardim", "Aquarela com luz lateral")

    def test_named_references(self):
        a = self.lib
        p = self.project
        left = a.save_piece(p, note("Vista lateral"), sample())
        right = a.add(p, note("Vista frontal"), encode(sample().render()))
        a.save_set(p, "Janelas", "Arco ogival", [right, left])
        other = a.create("Outro")
        for key in [
            a.add(other, note(), encode(sample().render())),
            a.add(p, note(state="Em revisão"), encode(sample().render())),
            a.add(p, note()),
        ]:
            with self.assertRaises(ValueError):
                a.save_set(p, "Janelas", "Troca inválida", [key])
        self.assertEqual(a.sets(other), [])
        self.assertEqual(a.sets(p)[0]["refs"], [right, left])
        a.edit(right, note("Vista frontal", "Recusado"))
        self.assertEqual(a.sets(p)[0]["refs"], [left])
        a.remove(left)
        self.assertEqual(a.sets(p), [])
        a.remove(right)
        self.assertFalse(a.db.execute("SELECT * FROM reference_sets").fetchall())

    def test_set_transfer(self):
        a, p = self.lib, self.project
        refs = [
            a.add(p, note("Sul"), encode(sample().render())),
            a.save_piece(p, note("Norte"), sample()),
        ]
        a.save_set(p, "Jardim", "Fundo sépia", refs)
        file = self.root / "copia.sps"
        a.export(p, file)
        b = Library(self.root / "usuario")
        self.addCleanup(b.db.close)
        b.add(0, note("Privado"))
        new = b.restore(file)
        group = b.sets(new)[0]
        self.assertNotEqual(group["refs"], refs)
        self.assertEqual(group["rules"], "Fundo sépia")
        self.assertEqual(group["refs"], [r["id"] for r in reversed(b.items(new))])
        a.export(p, file, True)
        with zipfile.ZipFile(file) as archive:
            self.assertNotIn("sets", json.loads(archive.read("project.json")))
        self.assertEqual(b.sets(b.restore(file)), [])
        b.delete_project(new)
        self.assertFalse(b.db.execute("SELECT * FROM reference_sets").fetchall())

    def test_studies(self):
        guides = self.lib.topics
        self.assertEqual(len(guides), len(set(i["title"] for i in guides)))
        self.assertGreaterEqual(len({i["category"] for i in guides}), 16)
        for topic, target in (
            ("árvore", "Árvore"),
            ("Machado", "Machado"),
            ("caminhada lateral", "Caminhada"),
            ("telhado", "telhado"),
        ):
            self.assertIn(target, rank_cards(guides, topic)[0]["title"])
        for g in guides:
            self.assertTrue(len(g["notes"]) > 70)
            self.assertTrue(all(QColor(c).isValid() for c in g["palette"].split()))

    def test_catalog(self):
        rows = catalogo.index(
            [
                note("saint11", notes="| Walk.gif | Passada |"),
                note("Clip Studio", notes="- 4001 Desenho"),
                note("Pixelblog", notes="[Arte](https://www.slynyrd.com/blog/one)"),
            ]
        )
        self.assertEqual(3, len(rows))
        self.assertTrue(all(i["link"].startswith("https://") for i in rows))

    def test_scope(self):
        self.lib.add(PESSOAL, note("Árvore", notes="árvore privada"))
        self.lib.add(self.project, note("Árvore", notes="folha azul"))
        self.lib.add(self.project, note("Árvore", "Recusado", "folha magenta"))
        other = self.lib.create("Outro")
        self.lib.add(other, note("Árvore", notes="outra referência"))
        s = brief(self.lib, self.project, "Árvore", "Cenário")
        self.assertNotIn("folha azul", s)
        self.assertIn("Aquarela com luz lateral", s)
        for missing in ["privada", "magenta", "outra referência"]:
            self.assertNotIn(missing, s)
        self.assertIn(
            "privada", brief(self.lib, self.project, "Árvore", "Cenário", personal=True)
        )

    def test_archive(self):
        doc = sample()
        doc.visible[1] = False
        self.lib.save_piece(self.project, note(), doc)
        z = self.root / "demo.sps"
        grant(self.lib, self.project, True)
        self.lib.export(self.project, z)
        other = Library(self.root / "elsewhere")
        self.addCleanup(other.db.close)
        target = other.restore(z)
        self.assertFalse(shared(other, target))
        item = other.items(target)[0]
        restored = other.piece(item["id"])
        self.assertEqual(restored.names, doc.names)
        self.assertEqual(restored.visible, doc.visible)
        self.assertEqual(restored.frames[1].ms, 140)
        self.assertEqual(
            restored.frames[0].layers[1].tobytes(), doc.frames[0].layers[1].tobytes()
        )
        other.delete_project(target)
        self.assertEqual(
            other.db.execute("SELECT count(*) FROM pieces").fetchone()[0], 0
        )

    def test_flat_sharing(self):
        doc = sample()
        doc.names[1] = "oculto"
        doc.visible[1] = False
        self.lib.save_piece(self.project, note(notes="privado"), doc)
        self.lib.add(self.project, note("somente texto"))
        self.lib.add(self.project, note("recusado", "Recusado"), encode(doc.render()))
        bundle = self.root / "visible.sps"
        self.lib.export(self.project, bundle, approved_only=True)
        target = self.lib.restore(bundle)
        self.assertFalse(self.lib.project(target)["style"])
        rows = self.lib.items(target)
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["notes"])
        result = self.lib.piece(rows[0]["id"])
        self.assertEqual(result.names, ["Base"])
        self.assertEqual(len(result.frames), 2)
        self.assertIsNone(compare(result.sheet()[0], doc.sheet()[0]).getbbox())

    def test_classic_archive(self):
        z = self.root / "old.sps"
        with zipfile.ZipFile(z, "w") as out:
            out.writestr(
                "project.json",
                json.dumps(
                    dict(
                        name="Antigo",
                        style="Livre",
                        version=1,
                        cards=[dict(note(), image=False)],
                    )
                ),
            )
        self.assertEqual(self.lib.items(self.lib.restore(z))[0]["title"], "Peça")

    def test_all_local_edits(self):
        im = sample().render()
        box = (3, 3, 19, 11)
        for op in FILTERS:
            with self.subTest(op=op):
                out = filtered(im, op, box, 24, palette=["red", "green"])
                out.paste(im.crop(box), box[:2])
                self.assertEqual(out.tobytes(), im.tobytes())
        self.assertEqual(
            replace_region(im, Image.new("RGBA", im.size, "green"), box).getpixel(
                (1, 2)
            ),
            im.getpixel((1, 2)),
        )

    def test_alpha(self):
        im = blank((20, 20))
        d = ImageDraw.Draw(im)
        d.rectangle((5, 5, 10, 10), fill="#bbffcc")
        im.putpixel((6, 6), (0, 0, 0, 0))
        im.putpixel((1, 1), (125, 81, 74, 255))
        stats = inspect_image(im)
        self.assertEqual((stats["pontos isolados"], stats["furos de 1 px"]), (1, 1))
        result = filtered(filtered(im, FILTERS[0]), FILTERS[1])
        self.assertIsNone(compare(im, im).getbbox())
        self.assertEqual(result.getpixel((1, 1))[3], 0)
        self.assertEqual(result.getpixel((6, 6))[3], 255)

    def test_background(self):
        im = Image.new("RGBA", (11, 11), "white")
        ImageDraw.Draw(im).rectangle((2, 2, 8, 8), outline="black")
        result = filtered(im, FILTERS[2])
        self.assertEqual(0, result.getpixel((1, 1))[3])
        self.assertEqual(255, result.getpixel((4, 4))[3])

    def test_sheet_and_readback(self):
        doc = sample()
        sheet, meta = doc.sheet(2)
        self.assertEqual(meta["frames"][1]["duration"], 140)
        flat = Piece(sheet)
        flat.cut(2, 1, 2, 120)
        for i in range(2):
            self.assertIsNone(compare(doc.render(i), flat.render(i)).getbbox())
        for mode, ext in [("GIF", "gif"), ("PNG", "apng")]:
            path = self.root / ("teste." + ext)
            doc.animation(path, mode)
            read = read_sequence([path])
            self.assertEqual([100, 140], [f.ms for f in read.frames])
            if mode == "PNG":
                self.assertIsNone(compare(doc.render(1), read.render(1)).getbbox())
        self.assertIn("Quadro 2", sequence_qa(doc))

    def test_trim_and_size(self):
        p = Piece(blank((12, 12)))
        p.add_frame(0, False)
        p.frames[1].layers[0].putpixel((8, 8), (255, 12, 55, 200))
        p.frames[0].layers[0].putpixel((2, 2), (255, 12, 55, 200))
        crop_empty(p)
        self.assertEqual(p.size, (7, 7))
        with self.assertRaises(ValueError):
            check_size((4096, 4096), 4)

    def test_mcp_isolation(self):
        self.lib.add(0, note("Privado"))
        item = self.lib.add(self.project, note(), encode(sample().render()))
        rejected = self.lib.add(self.project, note("X", "Recusado"))
        self.assertEqual(ponte.invoke(self.lib, "listar_projetos", {})[0]["text"], "[]")
        with self.assertRaises(ValueError):
            enqueue(self.lib, self.project, "X", "texto", [])
        grant(self.lib, self.project, True)
        with self.assertRaises(ValueError):
            enqueue(self.lib, self.project, "X", "texto", [rejected])
        code = enqueue(self.lib, self.project, "X", "texto", [item])
        rows = ponte.invoke(self.lib, "consultar_pedido", dict(pedido=code))
        self.assertEqual(rows[1]["type"], "image")
        inp = intake(self.lib, code)
        inp.write_bytes(b"bad")
        with self.assertRaises(OSError):
            deliver(self.lib, code)
        inp.write_bytes(encode(sample().render()))
        result = ponte.invoke(self.lib, "entregar_arte", dict(pedido=code, conferido="sim"))
        self.assertIn("Em revisão", result[0]["text"])
        with self.assertRaises(ValueError):
            deliver(self.lib, code)
        code2 = enqueue(self.lib, self.project, "X", "novo", [])
        grant(self.lib, self.project, False)
        with self.assertRaises(ValueError):
            intake(self.lib, code2)
        self.assertFalse(shared(self.lib, self.project))

    def test_agent_proposal(self):
        im = blank((32, 32))
        im.putpixel((10, 9), (251, 1, 5, 255))
        im.putpixel((27, 27), (255, 251, 210, 255))
        key = self.lib.add(self.project, note(), encode(im))
        grant(self.lib, self.project, True)
        tool = lambda name, **params: json.loads(
            ponte.invoke(self.lib, name, dict(projeto=self.project, **params))[0][
                "text"
            ]
        )
        self.assertEqual(2, tool("analisar_quadro", ficha=key)["pontos isolados"])
        result = tool(
            "propor_correcao",
            ficha=key,
            operacao="limpar_pontos",
            x=0,
            y=0,
            largura=17,
            altura=15,
        )
        out = decode(self.lib.original(result["ficha"]))
        self.assertEqual(out.getpixel((10, 9))[3], 0)
        self.assertEqual(out.getpixel((27, 27))[3], 255)
        self.assertEqual(decode(self.lib.original(key)).getpixel((10, 9))[3], 255)
        with self.assertRaises(ValueError):
            tool("comparar_fichas", primeira=key, segunda=result["ficha"])

    def test_mcp_process(self):
        env = dict(os.environ, LOCALAPPDATA=str(self.root))
        msgs = [
            dict(
                jsonrpc="2.0",
                id=1,
                method="initialize",
                params={"protocolVersion": "2025-11-25"},
            ),
            dict(jsonrpc="2.0", method="notifications/initialized"),
            dict(jsonrpc="2.0", id=2, method="tools/list"),
            dict(
                jsonrpc="2.0",
                id=3,
                method="tools/call",
                params=dict(name="buscar_estudos", arguments={"assunto": "asas"}),
            ),
        ]
        args = [sys.executable, "-m", "savepoint.ponte"]
        data = subprocess.run(
            args,
            env=env,
            input="".join(json.dumps(m) + "\n" for m in msgs).encode(),
            capture_output=True,
            timeout=15,
            check=True,
        )
        rows = [json.loads(line) for line in data.stdout.splitlines()]
        self.assertEqual(len(rows), 3)
        self.assertEqual(len(rows[1]["result"]["tools"]), 23)
        self.assertIn("asas", rows[2]["result"]["content"][0]["text"])

    def test_external_request_simulation(self):
        doc = sample()
        raw, mask = gerador.masked_input(doc.render(), (5, 6, 10, 15))
        self.assertEqual(0, decode(mask).getpixel((9, 6))[3])
        self.assertEqual(255, decode(mask).getpixel((10, 6))[3])
        import base64

        with patch("savepoint.ia.gerador.http.client.HTTPSConnection") as mocked:
            client = mocked.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(
                {"data": [{"b64_json": base64.b64encode(raw).decode()}]}
            ).encode()
            result = gerador.generate("Teste", "key", "modelo")
            self.assertEqual(result.size, doc.size)
            self.assertEqual(client.request.call_args.args[1], "/v1/images/generations")
            gerador.generate("Corrija", "key", "modelo", [raw], mask)
            self.assertIn(b'name="mask"', client.request.call_args.args[2])
            response.status = 429
            with self.assertRaises(ValueError):
                gerador.generate("Teste", "key", "modelo")
            self.assertEqual(client.request.call_count, 3)

    @unittest.skipUnless(visao.ready(), "Modelo local opcional")
    def test_clip(self):
        im = encode(sample().render())
        self.lib.add(self.project, note(), im)
        self.lib.add(self.project, note(), encode(Image.new("RGBA", (25, 20), "green")))
        arr = self.lib.items(self.project)
        scores = visao.rank(self.root, arr, reference=arr[0]["thumb"])
        self.assertEqual(arr[0]["id"], max(scores, key=scores.get))
        self.assertAlmostEqual(scores[arr[0]["id"]], 1.0, places=4)
        self.assertEqual(len(visao.rank(self.root, arr, prompt="espada")), 2)
        self.lib.delete_project(self.project)
        self.assertEqual(
            self.lib.db.execute("SELECT count(*) FROM clip_vectors").fetchone()[0], 0
        )

    def test_patch(self):
        from savepoint.atelie.arte import heal

        im = Image.new("RGBA", (25, 25), "#77CCBB")
        im.putpixel((12, 12), (1, 2, 3, 128))
        out = heal(im, (10, 10, 15, 15))
        self.assertGreater(out.getpixel((12, 12))[0], 90)
        self.assertEqual(out.getpixel((12, 12))[3], 128)
        self.assertEqual(compare(out, im).getbbox(), (12, 12, 13, 13))

    @unittest.skipUnless(
        visao.location("u2netp.onnx").exists(), "Recorte opcional ausente"
    )
    def test_cutout(self):
        im = Image.new("RGBA", (192, 192), "white")
        ImageDraw.Draw(im).ellipse((22, 22, 170, 170), fill="#e35c76")
        result = visao.cutout(im)
        self.assertLess(result.getpixel((1, 1))[3], 20)
        self.assertGreater(result.getpixel((96, 96))[3], 220)

    @unittest.skipUnless(Path("C:/Aseprite/aseprite.exe").is_file(), "Aseprite ausente")
    def test_aseprite_export(self):
        doc = sample()
        path = self.root / "teste.aseprite"
        path.write_bytes(doc.ase())
        subprocess.run(
            [
                "C:/Aseprite/aseprite.exe",
                "-b",
                str(path),
                "--sheet",
                str(self.root / "frames.png"),
                "--data",
                str(self.root / "meta.json"),
                "--format",
                "json-array",
                "--sheet-type",
                "horizontal",
                "--list-layers",
            ],
            timeout=30,
            check=True,
            capture_output=True,
        )
        meta = json.loads((self.root / "meta.json").read_text("utf8"))
        self.assertEqual([i["duration"] for i in meta["frames"]], [100, 140])
        self.assertEqual(len(meta["meta"]["layers"]), 2)
        self.assertIsNone(
            compare(
                doc.sheet()[0], decode((self.root / "frames.png").read_bytes())
            ).getbbox()
        )
        from savepoint.atelie.arte import from_aseprite

        back = from_aseprite(path)
        self.assertEqual(back.names, doc.names)
        self.assertIsNone(compare(back.sheet()[0], doc.sheet()[0]).getbbox())


class EditorFlow(unittest.TestCase):
    setUp = Local.setUp

    def test_editor_flow(self):
        app = studio.application()
        w = studio.Studio(self.lib)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        w.show_more()
        self.assertGreaterEqual(w.shown, 48)
        w.bycat.setCurrentText("Materiais")
        self.assertTrue(all(r["category"] == "Materiais" for r in w.visible_cards))
        w.load(self.project)
        d = editor.Editor(w, self.project, Piece(blank((32, 32))), "Teste")
        d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        d.show()
        QTest.qWait(60)
        d.set_scale(10)
        d.tool.setCurrentText("Retângulo")

        def stroke(points):
            QTest.mousePress(
                d.canvas, Qt.MouseButton.LeftButton, pos=QPoint(*points[0])
            )
            for p in points[1:]:
                QTest.mouseMove(d.canvas, QPoint(*p), delay=2)
            QTest.mouseRelease(
                d.canvas, Qt.MouseButton.LeftButton, pos=QPoint(*points[-1])
            )

        stroke([(20, 20), (110, 110)])
        self.assertIsNotNone(d.active().getbbox())
        d.undo()
        self.assertIsNone(d.active().getbbox())
        d.redo()
        d.tool.setCurrentText("Laço")
        stroke([(10, 10), (250, 10), (250, 240)])
        old = np.asarray(d.active()).copy()
        mask = np.asarray(d.mask) > 0
        with patch(
            "savepoint.ia.criacao.repair_area", return_value=Image.new("RGBA", d.doc.size, "red")
        ):
            d.repair()
        self.assertTrue(np.array_equal(old[~mask], np.asarray(d.active())[~mask]))
        self.assertTrue(
            np.array_equal(np.asarray(d.active())[mask][0], [255, 0, 0, 255])
        )
        d.new_layer()
        d.insert_frame(True)
        d.ms.setValue(280)
        d.set_duration()
        d.save()
        k = d.key
        self.assertEqual(self.lib.piece(k).frames[1].ms, 280)
        d.drop_layer()
        d.save()
        self.assertNotEqual(k, d.key)
        self.assertEqual(len(self.lib.piece(k).names), 2)
        d.close()
        w.close()
        app.processEvents()

    def test_group_gui(self):
        app = studio.application()
        a, p = self.lib, self.project
        w = studio.Studio(a)
        ref = a.save_piece(p, note("Fachada"), sample())
        other = a.add(
            p,
            note("Casa minimalista", notes="Note que o telhado deve ser pink"),
            encode(sample().render()),
        )
        a.save_set(p, "Vila", "Telhado de ardósia", [ref])
        d = criacao.Creation(w, p, other)
        d.groups.setCurrentIndex(1)
        self.assertEqual([i["id"] for i in d.selected()], [ref])
        d.goal.setPlainText("Casa de madeira")
        d.prepare()
        self.assertIn("Telhado de ardósia", d.description())
        self.assertNotIn("pink", d.description())
        self.assertEqual(d.inputs(), d.prepared)
        d.groups.setCurrentIndex(0)
        self.assertNotEqual(d.inputs(), d.prepared)
        self.assertEqual(d.selected(), [])
        d.close()
        w.close()
        app.processEvents()

    def test_brief_gui(self):
        app = studio.application()
        w = studio.Studio(self.lib)
        d = criacao.Creation(w, self.project)
        d.goal.setPlainText("Casa de madeira no campo")
        d.prepare()
        self.assertIn("Aquarela", d.description())
        self.assertIn("telhado", d.description())
        d.note()
        self.assertIsNotNone(d.key)
        w.close()
        app.processEvents()

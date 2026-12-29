import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from savepoint import ponte, studio
from savepoint.animacao import elenco, exportar
from savepoint.atelie import conferencia
from savepoint.atelie.arte import Frame, Piece, blank
from savepoint.biblioteca.memoria import Library
from savepoint.ia.direcao import enqueue, grant, retry


def body(size=(32, 40), foot=36, dx=0, color="#3060A0"):
    im = blank(size)
    im.paste(color, (12 + dx, 8, 20 + dx, foot))
    im.paste("#201820", (12, foot - 2, 20, foot))
    return im


def piece(*images, ms=120):
    doc = Piece(images[0])
    doc.frames = [Frame([im], ms) for im in images]
    return doc


class Check(unittest.TestCase):
    def test_clean_art_has_no_warning(self):
        still = piece(body())
        self.assertEqual(conferencia.review(still), [])
        self.assertEqual(conferencia.review(piece(body(), body(dx=1), body(dx=2), body(dx=1)), still), [])

    def test_each_problem(self):
        def found(doc, still=None):
            return " / ".join(conferencia.review(doc, still))

        dot = body()
        dot.putpixel((2, 3), (48, 96, 160, 255))
        self.assertIn("Pixel solto, perto da coluna 3, linha 4", found(piece(dot)))
        self.assertIn("encosta na borda", found(piece(body(foot=40))))
        self.assertIn("vazia (quadro 2)", found(piece(body(), blank((32, 40)))))
        self.assertIn("igual ao anterior (quadro 2)", found(piece(body(), body(), body(dx=1))))
        self.assertIn("repete o primeiro", found(piece(body(), body(dx=1), body())))
        self.assertIn("ponto mais baixo muda 4", found(piece(body(), body(foot=32), body(dx=1))))
        soft = body()
        soft.putpixel((12, 8), (48, 96, 160, 90))
        self.assertIn("meio transparentes", found(piece(soft)))
        odd = body(dx=1)
        odd.putpixel((14, 12), (255, 0, 255, 255))
        self.assertIn("Cor que só aparece", found(piece(body(), odd)))
        self.assertIn("#FF00FF", found(piece(body(), odd), piece(body())))
        self.assertIn("na pose parada", found(piece(body(foot=30)), piece(body())))

    def test_scene_and_sparks_are_not_errors(self):
        self.assertEqual(conferencia.review(piece(Image.new("RGBA", (40, 40), "#305030"))), [])
        spark = blank((32, 32))
        for x in (5, 12, 20):
            spark.putpixel((x, x), (255, 220, 90, 255))
        self.assertEqual(conferencia.review(piece(spark)), [])


class Cast(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = Library(self.root / "a")
        self.addCleanup(self.lib.db.close)
        self.p = self.lib.create("Jogo", "")

    def put(self, title, doc, member=None, state="Aprovado"):
        key = self.lib.save_piece(
            self.p, dict(title=title, category="Animação" if len(doc.frames) > 1 else "Arte", notes="", state=state), doc
        )
        if member:
            self.lib.join(key, member)
        return key

    def hero(self):
        self.still = self.put("Astro • parado", piece(body()), ("Astro", "Parado", "Direita"))
        self.walk = self.put(
            "Astro • andar", piece(*(body((48, 44), 40, d) for d in (0, 1, 2, 1))), ("Astro", "Andar", "Direita")
        )

    def test_folder_per_character(self):
        app = studio.application()
        self.hero()
        run = self.put("Astro • correr", piece(body(), body(dx=1)), state="Em revisão")
        self.put("Astronauta", piece(body()))
        loose = self.put("Lia", piece(body(color="#A03060")))
        self.lib.edit(loose, dict(title="Lia", category="Personagem", notes="", state="Aprovado"))
        w = studio.Studio(self.lib)
        self.addCleanup(w.close)
        w.load(self.p)
        w.go("Personagens")
        self.assertEqual([i["title"] for i in w.visible_cards], ["Astro", "Lia"])
        self.assertIn("3 fichas  •  1 para revisar", w.visible_cards[0]["category"])
        self.assertIsNone(w.key)
        w.choose(w.visible_cards[0]["id"])
        app.processEvents()
        self.assertEqual([i["id"] for i in w.visible_cards], [self.still, self.walk, run])
        self.assertFalse(w.trail.isHidden())
        # Aprovar dentro da pasta não sai dela.
        w.choose(run)
        w.decide(next(i for i in w.items if i["id"] == run), "Aprovado")
        self.assertEqual((w.section(), w.person, w.key), ("Personagens", "Astro", run))
        w.query.setText("andar")
        self.assertEqual([i["id"] for i in w.visible_cards], [self.walk])
        w.open_person(None)
        self.assertEqual((w.query.text(), len(w.visible_cards)), ("", 2))
        w.load(self.lib.create("Vazio", ""))
        self.assertIsNone(w.person)
        w.go("Personagens")
        self.assertTrue(w.trail.isHidden())

    def test_holding_the_arrow(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QStyle, QStyleOptionSpinBox
        from savepoint.animacao import jogo

        studio.application()
        self.hero()
        self.lib.save_game(self.p, dict(kind="Isométrico", width=640, height=360, tall=64, ways="8 direções"))
        d = jogo.Trial(None, self.lib, self.p, exportar.Pack(self.lib, "Astro", self.lib.members(self.p), True))
        self.addCleanup(d.deleteLater)
        d.show()
        d.fitted.setChecked(True)
        box, left = d.tall, Qt.MouseButton.LeftButton
        opt = QStyleOptionSpinBox()
        box.initStyleOption(opt)
        spot = lambda sub: box.style().subControlRect(QStyle.ComplexControl.CC_SpinBox, opt, sub, box).center()
        up, down = spot(QStyle.SubControl.SC_SpinBoxUp), spot(QStyle.SubControl.SC_SpinBoxDown)
        start = box.value()
        QTest.mouseClick(box, left, pos=up)
        QTest.qWait(500)
        self.assertEqual(box.value(), start + 1)
        QTest.mousePress(box, left, pos=down)
        QTest.qWait(1200)
        QTest.mouseRelease(box, left, pos=down)
        stopped = box.value()
        self.assertLess(stopped, start - 3)
        QTest.qWait(300)
        self.assertEqual(box.value(), stopped)
        d.timer.stop()
        d.close()

    def test_members_follow_the_card_and_the_package(self):
        self.hero()
        with self.assertRaises(ValueError):
            self.lib.join(self.still, ("Astro", "Parado", "Lugar nenhum"))
        path = self.root / "x.sps"
        self.lib.export(self.p, path)
        other = Library(self.root / "b")
        self.addCleanup(other.db.close)
        copy = other.restore(path)
        self.assertEqual(
            [(m["name"], m["action"], m["facing"]) for m in other.members(copy)],
            [("Astro", "Andar", "Direita"), ("Astro", "Parado", "Direita")],
        )
        self.lib.export(self.p, path, True)
        self.assertEqual(other.members(other.restore(path)), [])
        self.lib.remove(self.walk)
        self.lib.join(self.still, None)
        self.assertEqual(self.lib.members(self.p), [])

    def test_delivery_enters_the_character_and_is_checked(self):
        grant(self.lib, self.p, True)

        def call(**args):
            r = ponte.handle(self.lib, dict(id=1, method="tools/call", params=dict(name="entregar_grade", arguments=args)))["result"]
            return r.get("isError", False), r["content"][0]["text"]

        code = enqueue(self.lib, self.p, "Astro • andar", "texto", [], letters="claude", member=("Astro", "Andar", "Frente"))
        rows = lambda x: ["......", *["." * x + "AA" + "." * (4 - x)] * 4, "......"]
        grid = dict(paleta={"A": "#FF0000"}, quadros=[rows(1), rows(1)], parado=rows(2))
        bad, said = call(pedido=code, grade=json.dumps(grid))
        self.assertTrue(bad)
        self.assertIn("igual ao anterior", said)
        self.assertEqual(self.lib.items(self.p), [])
        self.assertTrue(call(pedido=code, grade=json.dumps(grid), outro="sim")[0])
        bad, said = call(pedido=code, grade=json.dumps(grid), conferido="sim")
        self.assertFalse(bad)
        self.assertEqual({(m["action"], m["facing"]) for m in self.lib.members(self.p)}, {("Andar", "Frente"), ("Parado", "Frente")})
        # Refazer continua no mesmo personagem.
        again = retry(self.lib, self.p, json.loads(said)["ficha"], "perna")
        self.assertEqual(self.lib.db.execute("SELECT action FROM request_members WHERE request=?", (again,)).fetchone()[0], "Andar")

    def test_export(self):
        self.hero()
        self.put("Teste", piece(body()), ("Astro", "Atacar", "Direita"), "Em revisão")
        pack = exportar.Pack(self.lib, "Astro", self.lib.members(self.p))
        self.assertEqual([a["name"] for a in pack.anims], ["parado_direita", "andar_direita"])
        out = pack.save(self.root)
        self.assertEqual(pack.save(self.root).name, "astro_2")
        self.assertEqual(
            sorted(f.name for f in out.iterdir()), ["LEIA-ME.txt", "astro.aseprite", "astro.json", "astro.png", "astro.tres"]
        )
        data = json.loads((out / "astro.json").read_text("utf8"))
        self.assertEqual([(t["name"], t["from"], t["to"]) for t in data["meta"]["frameTags"]], [("parado_direita", 0, 0), ("andar_direita", 1, 4)])
        pivot = data["meta"]["slices"][0]["keys"][0]["pivot"]
        sheet = Image.open(out / "astro.png")
        self.assertEqual(sheet.size, (data["meta"]["size"]["w"], data["meta"]["size"]["h"]))
        for f in data["frames"]:
            b = f["frame"]
            cell = sheet.crop((b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]))
            box = cell.getbbox()
            # O pé fica na mesma linha em todas as células, com folga em volta.
            self.assertEqual(box[3], pivot["y"])
            self.assertTrue(box[0] >= 1 and box[1] >= 1 and box[2] < b["w"] and box[3] < b["h"])
        raw = (out / "astro.aseprite").read_bytes()
        self.assertEqual((struct.unpack("<I", raw[:4])[0], struct.unpack("<H", raw[6:8])[0]), (len(raw), 5))
        self.assertIn(b"andar_direita", raw)
        with self.assertRaises(ValueError):
            exportar.Pack(self.lib, "Astro", [m for m in self.lib.members(self.p) if m["state"] != "Aprovado"])

    def test_page(self):
        app = studio.application()
        self.hero()
        w = studio.Studio(self.lib)
        w.load(self.p)
        d = elenco.Cast(w)
        self.assertEqual((d.who.currentText(), d.way.currentText()), ("Astro", "Um lado só"))
        self.assertEqual(d.cells["Parado", "Direita"].text(), "Aprovado")
        self.assertEqual(d.cells["Atacar", "Direita"].text(), "+ Falta")
        d.way.setCurrentText("8 direções")
        self.assertEqual(len(d.cells), 24)
        ask = d.request("Atacar", "Costas")
        self.assertEqual([i["id"] for i in ask.selected()], [self.still])
        self.assertEqual(ask.member, ("Astro", "Atacar", "Costas", "Normal"))
        self.assertIn("de costas", ask.goal.toPlainText())
        self.assertTrue(ask.letters)
        self.assertEqual(ask.grid_size.currentText(), "32 × 40")
        ask.close()
        with mock.patch("savepoint.animacao.elenco.QFileDialog.getExistingDirectory", return_value=str(self.root)), mock.patch(
            "savepoint.animacao.elenco.QMessageBox.information"
        ) as told:
            d.export()
        self.assertTrue(told.called and (self.root / "astro" / "astro.png").exists())
        d.close()
        w.close()
        app.processEvents()

    def page(self):
        self.app = studio.application()
        w = studio.Studio(self.lib)
        w.load(self.p)
        self.addCleanup(self.app.processEvents)
        self.addCleanup(w.close)
        d = elenco.Cast(w)
        self.addCleanup(d.close)
        return w, d

    def test_mirror(self):
        self.hero()
        self.lib.save_hits(self.walk, [2])
        _, d = self.page()
        d.way.setCurrentText("Dois lados")
        twin = elenco.best(d.mine())["Andar", "Direita"]
        d.mirror(twin, "Esquerda")
        made = elenco.best(d.mine())["Andar", "Esquerda"]
        self.assertEqual(made["state"], "Em revisão")
        self.assertEqual(self.lib.hits(made["card"]), [2])
        a, b = self.lib.piece(self.walk), self.lib.piece(made["card"])
        self.assertEqual(b.render(1).tobytes(), a.render(1).transpose(Image.Transpose.FLIP_LEFT_RIGHT).tobytes())
        self.assertEqual(b.frames[0].ms, 120)

    def test_colors_keep_shape_and_repeat(self):
        self.hero()
        _, d = self.page()

        def dyed(dialog):
            y, x = next((y, x) for y in range(28) for x in range(8) if dialog.mini.frames[0][0][y, x].tolist() == [0x30, 0x60, 0xA0, 255])
            dialog.click(x, y)
            dialog.use("#3F6FC4")
            dialog.use("#B83A3A")
            dialog.back()
            dialog.back()
            self.assertFalse(dialog.save.isEnabled())
            dialog.use("#B83A3A")
            return 1

        table = "SELECT id,title,state,png FROM cards WHERE id IN (?,?) ORDER BY id"
        was = [tuple(r) for r in self.lib.db.execute(table, (self.still, self.walk))]
        packed = self.lib.piece(self.walk).pack()
        with mock.patch("savepoint.animacao.versoes.DyeDialog.exec", dyed):
            self.assertTrue(d.recolor("Rubra"))
        # As aprovadas ficam exatamente como estavam. A versão é feita de fichas novas.
        self.assertEqual(was, [tuple(r) for r in self.lib.db.execute(table, (self.still, self.walk))])
        self.assertEqual(self.lib.piece(self.walk).render(2).tobytes(), Piece.unpack(packed).render(2).tobytes())
        self.assertEqual({m["state"] for m in self.lib.members(self.p) if m["look"] == "Rubra"}, {"Aprovado"})
        rows = [m for m in self.lib.members(self.p) if m["look"] == "Rubra"]
        self.assertEqual({m["action"] for m in rows}, {"Parado", "Andar"})
        old, new = self.lib.piece(self.walk).render(1), self.lib.piece(next(m["card"] for m in rows if m["action"] == "Andar")).render(1)
        self.assertEqual(old.getchannel("A").tobytes(), new.getchannel("A").tobytes())
        r, g, b, _ = new.getpixel((16, 20))
        self.assertGreater(r, b + 60)
        self.assertEqual(old.getpixel((16, 20)), (0x30, 0x60, 0xA0, 255))
        # Uma ação que chega depois recebe exatamente a mesma cor.
        self.put("Golpe", piece(body(), body(dx=3)), ("Astro", "Atacar", "Direita"))
        d.pick()
        d.look.setCurrentText("Rubra")
        d.repaint(d.dyed_from("Atacar", "Direita"))
        late = elenco.best(d.mine())["Atacar", "Direita"]
        self.assertEqual(self.lib.piece(late["card"]).render(0).getpixel((16, 20)), (r, g, b, 255))

    def test_painted_art_can_change_color(self):
        import numpy as np

        from savepoint.animacao.versoes import Dye

        ramp = np.zeros((60, 60, 4), np.uint8)
        ramp[5:55, 5:55] = [[(40 + x * 3, 60 + y, 150, 255) for x in range(50)] for y in range(50)]
        dye = Dye([Piece(Image.fromarray(ramp))])
        for n in range(len(dye.parts)):
            dye.paint(n, (60, 150, 80))
        out = np.asarray(dye.result()[0].render())
        self.assertTrue((out[..., 3] == ramp[..., 3]).all())
        self.assertGreater(out[30, 30, 1], out[30, 30, 2])
        self.assertGreater(len(np.unique(out[..., :3].reshape(-1, 3), axis=0)), 200)

    def test_same_color_in_hair_and_trousers(self):
        """O mesmo roxo em cima e embaixo vira duas partes."""
        from savepoint.animacao.versoes import Dye

        im = blank((20, 60))
        im.paste("#6F5A99", (5, 4, 15, 18))
        im.paste("#C8A070", (5, 18, 15, 38))
        im.paste("#6F5A99", (5, 38, 15, 56))
        dye = Dye([piece(im)])
        parts, _ = dye.map()
        self.assertNotEqual(parts[8, 8], parts[50, 8])
        dye.paint(int(parts[8, 8]), (184, 58, 58))
        out = dye.apply()
        self.assertEqual(out.getpixel((8, 50)), (0x6F, 0x5A, 0x99, 255))
        self.assertGreater(out.getpixel((8, 8))[0], 150)
        # Uma cor que não existia na escolha continua como veio.
        im.putpixel((8, 8), (0, 255, 120, 255))
        late = Dye([piece(im)], json.loads(json.dumps(dye.recipe())))
        self.assertEqual(late.apply().getpixel((8, 8)), (0, 255, 120, 255))
        self.assertEqual(late.apply().getpixel((9, 9)), out.getpixel((9, 9)))

    def test_gather(self):
        """Várias fichas entram no personagem de uma vez, com ação e direção sugeridas pelo título."""
        from savepoint.animacao.elenco import guess

        self.assertEqual(guess(dict(title="Vigia correndo • Direita", category="Animação")), ("Correr", "Direita"))
        self.assertEqual(guess(dict(title="Vigia", category="Arte")), ("Parado", "Frente"))
        a = self.put("Vigia parado", piece(body()), None)
        b = self.put("Vigia andando esquerda", piece(body(), body()), None)
        _, d = self.page()

        def pick(dialog):
            self.assertFalse(dialog.go.isEnabled())
            self.assertNotIn(taken, [r[0] for r in dialog.rows])
            dialog.name.setText("Vigia")
            for key, box, _, _ in dialog.rows:
                box.setChecked(key in (a, b))
            self.assertTrue(dialog.go.isEnabled())
            return 1

        taken = self.put("Vigia já usado", piece(body()), ("Outro", "Parado", "Frente"))
        with mock.patch("savepoint.animacao.elenco.Gather.exec", pick):
            d.gather()
        self.assertEqual(d.who.currentText(), "Vigia")
        self.assertEqual(self.lib.member(a), ("Vigia", "Parado", "Frente", "Normal"))
        self.assertEqual(self.lib.member(b), ("Vigia", "Andar", "Esquerda", "Normal"))

    def test_named_parts(self):
        """A IA diz o nome das partes. Mesmo com cor igual, cada parte muda sozinha."""
        from savepoint.atelie import letras
        from savepoint.ia.direcao import deliver_grid

        grant(self.lib, self.p, True)
        text = letras.request("Astro andando", (4, 5), 4, 2, project=self.p, figure=True)
        self.assertIn('"partes":{…}', text)
        self.assertNotIn('"partes"', letras.request("Poção", (4, 4), 4, project=self.p))
        code = enqueue(self.lib, self.p, "Astro", text, [], letters="claude", member=("Astro", "Andar", "Direita"))
        # Cabelo e calça têm exatamente a mesma cor.
        walk = dict(
            paleta={"A": "#6F5A99", "B": "#C8A070", "C": "#6F5A99"},
            quadros=[["....", ".AA.", ".BB.", ".CC.", "...."], ["....", ".AA.", ".BB.", "CC..", "...."]],
            parado=["....", ".AA.", ".BB.", ".CC.", "...."],
        )
        good = {"Cabelo": "A", "Pele": "B", "Calça": "C"}
        for bad in (None, {"Cabelo": "AB"}, {"Cabelo": "AZ", "Pele": "B", "Calça": "C"}, {"Cabelo": "A", "Pele": "BA", "Calça": "C"}, {"Cabelo": 3}):
            with self.assertRaises(ValueError):
                deliver_grid(self.lib, code, json.dumps(dict(walk, **({"partes": bad} if bad else {}))))
        key, still = deliver_grid(self.lib, code, json.dumps(dict(walk, partes=good)))
        self.assertEqual(list(self.lib.parts(key)), ["Cabelo", "Pele", "Calça"])
        self.assertEqual(self.lib.parts(key), self.lib.parts(still))
        for k in (key, still):
            self.lib.db.execute("UPDATE cards SET state='Aprovado' WHERE id=?", (k,))
        self.lib.db.commit()
        _, d = self.page()

        def dyed(dialog):
            self.assertEqual([dialog.list.item(i).text() for i in range(3)], ["Cabelo", "Pele", "Calça"])
            dialog.list.setCurrentRow(0)
            dialog.use("#B83A3A")
            # Pinta a pele da mesma cor: as partes continuam separadas na arte nova.
            dialog.list.setCurrentRow(1)
            dialog.use("#B83A3A")
            return 1

        with mock.patch("savepoint.animacao.versoes.DyeDialog.exec", dyed):
            self.assertTrue(d.recolor("Rubra"))
        made = next(m["card"] for m in self.lib.members(self.p) if m["look"] == "Rubra" and m["action"] == "Andar")
        frame = self.lib.piece(made).render(1)
        self.assertGreater(frame.getpixel((1, 1))[0], frame.getpixel((1, 1))[2] + 60)
        self.assertLess(max(abs(a - b) for a, b in zip(frame.getpixel((0, 3)), (0x6F, 0x5A, 0x99, 255))), 4)
        parts = self.lib.parts(made)
        self.assertEqual(len({c for rows in parts.values() for c in rows}), 3)
        self.assertEqual("%02X%02X%02X" % frame.getpixel((1, 1))[:3], parts["Cabelo"][0])
        # Animação que chega depois recebe a mesma receita, pelo nome da parte.
        d.pick()
        d.look.setCurrentText("Rubra")
        d.repaint(next(m for m in self.lib.members(self.p) if m["card"] == key))
        late = next(m["card"] for m in self.lib.members(self.p) if m["look"] == "Rubra" and m["state"] == "Em revisão")
        self.assertEqual(self.lib.piece(late).render(1).tobytes(), frame.tobytes())
        path = self.root / "z.sps"
        self.lib.export(self.p, path)
        other = Library(self.root / "d")
        self.addCleanup(other.db.close)
        copy = other.restore(path)
        self.assertEqual({tuple(other.parts(m["card"])) for m in other.members(copy)}, {("Cabelo", "Pele", "Calça")})

    def test_version_request(self):
        self.hero()
        self.lib.save_look(self.p, "Astro", "Inverno", "roupa: casaco com pele na gola")
        with self.assertRaises(ValueError):
            self.lib.save_look(self.p, "Astro", "normal")
        _, d = self.page()
        d.look.setCurrentText("Inverno")
        self.assertEqual(d.cells["Andar", "Direita"].text(), "+ Falta")
        ask = d.request("Andar", "Direita")
        self.assertEqual([i["id"] for i in ask.selected()], [self.walk])
        self.assertEqual(ask.member, ("Astro", "Andar", "Direita", "Inverno"))
        self.assertIn("Muda só isto: roupa: casaco com pele na gola.", ask.goal.toPlainText())
        ask.close()
        grant(self.lib, self.p, True)
        code = enqueue(self.lib, self.p, "x", "texto", [], letters="claude", member=ask.member)
        rows = lambda x: ["......", *["." * x + "AA" + "." * (4 - x)] * 4, "......"]
        r = ponte.handle(self.lib, dict(id=1, method="tools/call", params=dict(name="entregar_grade", arguments=dict(
            pedido=code, conferido="sim", grade=json.dumps(dict(paleta={"A": "#FF0000"}, quadros=[rows(1), rows(2)], parado=rows(2)))))))
        self.assertFalse(r["result"].get("isError", False))
        made = [m for m in self.lib.members(self.p) if m["look"] == "Inverno"]
        self.assertEqual({m["action"] for m in made}, {"Andar", "Parado"})
        # A versão normal não se mistura com a de inverno.
        d.look.setCurrentText("Normal")
        self.assertEqual({m["card"] for m in d.mine()}, {self.still, self.walk})

    def test_side_reference_joins_the_front(self):
        front = self.put("F", piece(body()), ("Astro", "Parado", "Frente"))
        side = self.put("L", piece(body(), body(dx=1)), ("Astro", "Andar", "Direita"))
        rows = self.lib.members(self.p)
        self.assertEqual([m["card"] for m in elenco.references(rows, "Normal", "Parado", "Direita")], [front, side])
        self.assertEqual([m["card"] for m in elenco.references(rows, "Normal", "Atacar", "Frente")], [front])
        self.assertEqual([m["card"] for m in elenco.references(rows, "Azul", "Andar", "Direita")], [side])

    def test_hits_and_package(self):
        self.hero()
        blow = self.put("Golpe", piece(body(), body(dx=1), body(dx=4)), ("Astro", "Atacar", "Direita"))
        self.lib.save_hits(blow, [2, 2])
        for bad in ([-1], ["x"], "2", [999]):
            with self.assertRaises(ValueError):
                self.lib.save_hits(blow, bad)
        self.lib.save_look(self.p, "Astro", "Inverno", "roupa")
        self.lib.save_game(self.p, dict(kind="Isométrico", width=640, height=360, tall=64, ways="8 direções"))
        pack = exportar.Pack(self.lib, "Astro", self.lib.members(self.p))
        tags = {t["name"]: t for t in pack.sheet()[1]["meta"]["frameTags"]}
        self.assertEqual((tags["atacar_direita"]["golpe"], tags["atacar_direita"]["data"]), ([2], "golpe=2"))
        self.assertNotIn("golpe", tags["andar_direita"])
        self.assertIn("golpe no quadro 3", pack.guide())
        path = self.root / "y.sps"
        self.lib.export(self.p, path)
        other = Library(self.root / "c")
        self.addCleanup(other.db.close)
        copy = other.restore(path)
        self.assertEqual(other.game(copy)["kind"], "Isométrico")
        self.assertEqual(list(other.looks(copy, "Astro")), ["Normal", "Inverno"])
        self.assertEqual(other.hits(next(m["card"] for m in other.members(copy) if m["action"] == "Atacar")), [2])
        self.lib.export(self.p, path, True)
        clean = other.restore(path)
        self.assertEqual((other.game(clean), other.members(clean)), (None, []))

    def test_game_runs_in_every_kind(self):
        from PySide6.QtCore import Qt

        from savepoint.animacao import jogo

        self.hero()
        self.put("Golpe", piece(body(), body(dx=1), body(dx=4)), ("Astro", "Atacar", "Direita"))
        app = studio.application()
        for name, (w, h, tall, ways, _) in jogo.KINDS.items():
            with self.subTest(name):
                self.lib.save_game(self.p, dict(kind=name, width=w, height=h, tall=tall, ways=ways))
                pack = exportar.Pack(self.lib, "Astro", self.lib.members(self.p), True)
                d = jogo.Trial(None, self.lib, self.p, pack, [pack])
                d.timer.stop()
                d.set_floor(1)
                s = d.screen.scene
                before = d.screen.frame()
                for _ in range(20):
                    s.step(0.03, (1, 0))
                self.assertGreater(s.hero.x, 5)
                self.assertEqual((s.hero.action, s.hero.facing), ("Andar", "Direita"))
                self.assertNotEqual(before, d.screen.frame())
                s.step(0.03, (0, 0), hit=True)
                self.assertEqual(s.hero.action, "Atacar")
                for _ in range(30):
                    s.step(0.03, (0, 0))
                if not s.auto:
                    self.assertEqual(s.hero.action, "Parado")
                if name.startswith("Plataforma"):
                    s.step(0.03, (0, 0), jump=True)
                    s.step(0.03)
                    self.assertGreater(s.hero.up, 0)
                    for _ in range(90):
                        s.step(0.03)
                    self.assertEqual(s.hero.up, 0)
                    d.screen.keys = {Qt.Key.Key_A}
                    self.assertEqual(d.screen.move_(), (-1, 0))
                    s.step(0.03, (-1, 0))
                    self.assertIn("Falta andar, esquerda", s.missing())
                d.crowd.setValue(5)
                self.assertEqual(len(d.screen.scene.crowd), 5)
                d.horde.setCurrentIndex(d.horde.count() - 1)
                d.fitted.setChecked(True)
                d.tall.setValue(20)
                self.assertLessEqual(abs(d.screen.scene.hero.body.tall - 20), 4)
                d.save()
                self.assertEqual(self.lib.game(self.p)["tall"], 20)
                d.tick()
                d.close()
        app.processEvents()

    def test_icon_sheet(self):
        cards = [self.put(t, piece(body((n, 40), 36))) for t, n in (("Poção", 32), ("Poção", 32), ("Chave", 24))]
        rows = [i for i in self.lib.items(self.p) if i["id"] in cards]
        out, side, total = exportar.icon_sheet(self.lib, rows, "Meus ícones", self.root)
        self.assertEqual((side, total, out.name), (40, 3, "meus_icones"))
        self.assertEqual(sorted(f.name for f in (out / "separados").iterdir()), ["chave.png", "pocao.png", "pocao_2.png"])
        data = json.loads((out / "meus_icones.json").read_text("utf8"))
        sheet = Image.open(out / "meus_icones.png")
        for f in data["frames"]:
            b = f["frame"]
            self.assertTrue(sheet.crop((b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"])).getbbox())

    def test_nothing_comes_marked(self):
        """Pedir arte com uma ficha selecionada não marca essa ficha como referência."""
        app = studio.application()
        self.hero()
        w = studio.Studio(self.lib)
        w.load(self.p, self.walk)
        seen = []
        with mock.patch("savepoint.ia.criacao.Creation.exec", lambda d: seen.append(d.selected())):
            w.create_art()
        self.assertEqual(seen, [[]])
        w.close()
        app.processEvents()

    def test_review_shows_warnings(self):
        app = studio.application()
        key = self.put("Novo", piece(body(foot=40)), state="Em revisão")
        w = studio.Studio(self.lib)
        w.load(self.p, key)
        item = next(i for i in w.items if i["id"] == key)
        self.assertIn("encosta na borda", w.warnings(item).text())
        w.close()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()

import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile
from PIL import Image, PngImagePlugin
from savepoint.biblioteca.memoria import Library, PESSOAL, ESTUDOS
from savepoint import studio


def data(name):
    return dict(title=name, category="Cenários", notes="Luz frontal", state="Aprovado")


def png(color):
    b = io.BytesIO()
    meta = PngImagePlugin.PngInfo()
    meta.add_text("author", "DADO-PRIVADO")
    Image.new("RGBA", (20, 20), color).save(b, "PNG", pnginfo=meta)
    return b.getvalue()


class StudioTest(unittest.TestCase):
    def setUp(self):
        t = TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.a = Library(self.root / "A")
        self.b = Library(self.root / "B")
        self.addCleanup(self.a.db.close)
        self.addCleanup(self.b.db.close)
        self.path = self.root / "projeto.sps"

    def test_universal(self):
        self.assertGreaterEqual(len(self.a.topics), 390)
        self.assertEqual(self.a.items(ESTUDOS), self.b.items(ESTUDOS))
        self.assertEqual([], self.b.items(PESSOAL))
        with self.assertRaises(ValueError):
            self.a.add(ESTUDOS, data("x"))

    def test_private_and_portable(self):
        one = self.a.create("Jardim", "Pintura")
        two = self.a.create("OUTRO-PROJETO")
        self.a.add(PESSOAL, data("DADO-PRIVADO"), png("red"))
        self.a.add(two, data("OUTRO-PROJETO"), png("green"))
        self.a.add(one, data("Luz"), png("blue"))
        self.a.add(one, data("Detalhes"))
        self.a.export(one, self.path)
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(set(z.namelist()), {"project.json", "images/0.png"})
            contents = b"".join(z.read(x) for x in z.namelist())
            self.assertNotIn(b"DADO-PRIVADO", contents)
            self.assertNotIn(b"OUTRO-PROJETO", contents)
        key = self.b.restore(self.path)
        self.assertEqual(self.b.project(key)["style"], "Pintura")
        items = self.b.items(key)
        self.assertEqual([x["title"] for x in items], ["Detalhes", "Luz"])
        self.assertEqual(items[1]["palette"], "#0000FF")
        self.assertEqual(self.b.items(PESSOAL), [])
        self.assertEqual(self.b.project(self.b.restore(self.path))["name"], "Jardim (2)")
        with self.assertRaises(ValueError):
            self.a.export(PESSOAL, self.path)

    def test_rollback(self):
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr(
                "project.json",
                json.dumps(
                    dict(
                        version=1,
                        name="x",
                        style="",
                        cards=[dict(data("Ok"), image=False), dict(data("Erro"), image=True)],
                    )
                ),
            )
            z.writestr("images/1.png", b"invalid")
            z.writestr("../escape", b"no")
        with self.assertRaises(OSError):
            self.b.restore(self.path)
        self.assertFalse((self.root / "escape").exists())
        self.assertEqual([], self.b.projects())
        self.assertEqual(0, self.b.db.execute("SELECT count(*) FROM cards").fetchone()[0])

    def test_persist(self):
        a = self.a.add(PESSOAL, data("teste"))
        self.a.edit(a, data("editado"))
        new = Library(self.a.root)
        try:
            self.assertEqual(new.items(PESSOAL)[0]["title"], "editado")
            new.remove(a)
            self.assertFalse(self.a.items(PESSOAL))
        finally:
            new.db.close()

    def test_interface(self):
        app = studio.application()
        w = studio.Studio(self.a)
        w.setAttribute(studio.Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        app.processEvents()
        w.query.setText("anatomia")
        self.assertGreaterEqual(len(w.visible_cards), 6)
        page = w.lesson(next(g for g in self.a.guides if g["title"] == "Roupa e tecido")).toPlainText()
        self.assertIn("Babado, renda e prega", page)
        self.assertIn("Clip Studio", page)
        for c in ("red", "crimson", "blue"):
            self.a.add(PESSOAL, data(c), png(c))
        w.load(PESSOAL)
        w.visual(w.items[-1])
        self.assertEqual([i["title"] for i in w.visible_cards], ["red", "crimson", "blue"])
        w.reset_sort()
        w.query.setText("cenarios")
        self.assertEqual(len(w.visible_cards), 3)
        w.status.setCurrentText("Recusado")
        self.assertEqual(len(w.visible_cards), 0)
        w.load(self.a.create("Tela", "Aquarela"))
        w.resize(1024, 640)
        w.reflow()
        app.processEvents()
        self.assertEqual(w.heading.text(), "Tela")
        self.assertEqual(w.visible_cards, [])
        w.close()

    def test_studies(self):
        from savepoint.ia import direcao

        guides = self.a.guides
        self.assertEqual(len({g["title"] for g in guides}), len(guides))
        self.assertEqual(sorted(-g["id"] for g in guides), list(range(1, len(guides) + 1)))
        self.assertEqual(sum(len(g["topics"]) for g in guides), len(self.a.topics))
        self.assertTrue(all(len(g["notes"]) <= 16000 for g in guides))
        for action, titles in direcao.GUIDANCE.items():
            found = direcao.motion_guides(self.a.topics, action)
            self.assertEqual([g["title"] for g in found], titles)
        brief = direcao.brief(self.a, 0, "herói andando", "Pose de animação")
        self.assertIn("patina", brief)

    def test_review(self):
        app = studio.application()
        w = studio.Studio(self.a)
        self.addCleanup(w.close)
        project = self.a.create("Revisão")
        info = dict(category="Arte", notes="nota", state="Em revisão", purpose="Arte")
        first, second = (
            self.a.add(project, dict(info, title=t), png("red")) for t in ("um", "dois")
        )
        w.load(project, first)
        self.assertEqual(w.section(), "Em revisão")
        shown = {
            w.sections.tabData(i): w.sections.isTabVisible(i) for i in range(w.sections.count())
        }
        self.assertTrue(shown["Aprovadas"])
        self.assertFalse(shown["Recusadas"] or shown["Notas"])
        item = next(i for i in w.items if i["id"] == first)
        w.decide(item, "Aprovado")
        self.assertEqual((w.section(), w.key), ("Em revisão", second))
        state = {i["id"]: i for i in self.a.items(project)}
        self.assertEqual((state[first]["state"], state[first]["purpose"]), ("Aprovado", "Arte"))
        self.assertEqual(state[first]["notes"], "nota")
        self.assertEqual(state[second]["state"], "Em revisão")
        app.processEvents()


if __name__ == "__main__":
    unittest.main()

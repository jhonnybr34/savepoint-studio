"""Atualização automática: baixa só o que mudou, confere, troca e desfaz. E as explicações de cada tela."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile

from PySide6.QtWidgets import QApplication, QMenu, QPushButton

from savepoint import atualizar as up, dicas, guia, studio
from savepoint.biblioteca.memoria import Library
from savepoint.ia.criacao import Creation
from savepoint.versao import VERSION

BASE = {"_internal/qt.dll": b"qt" * 900}
OLD = {"Save Point Studio.exe": b"velho", "_internal/assets/a.json": b"1", "_internal/assets/sai.txt": b"x"}
NEW = {"Save Point Studio.exe": b"novo programa", "_internal/assets/a.json": b"1", "_internal/assets/entra.txt": b"oi"}


def release(folder, version, *groups):
    folder.mkdir()
    packages = []
    for n, group in enumerate(groups):
        path = folder / f"p{n}-{version}.zip"
        rows = {}
        with zipfile.ZipFile(path, "w") as z:
            for name, raw in group.items():
                z.writestr(name, raw)
                rows[name] = dict(sha256=up.sha256(raw).hexdigest(), size=len(raw))
        packages.append(dict(name=path.name, sha256=up.digest(path), size=path.stat().st_size, files=rows))
    data = dict(version=version, notes="", packages=packages)
    (folder / up.MANIFEST).write_text(json.dumps(data), "utf8")
    return data


class Update(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.app = self.tmp / "app"
        data = release(self.tmp / "r1", "1.0.0", BASE, OLD)
        for name, raw in (BASE | OLD).items():
            (self.app / name).parent.mkdir(parents=True, exist_ok=True)
            (self.app / name).write_bytes(raw)
        (self.app / up.MANIFEST).write_text(json.dumps(data), "utf8")
        release(self.tmp / "r2", "1.0.1", BASE, NEW)
        self.asked = []

    def get(self, url, limit, target=None):
        self.asked.append(url)
        raw = (self.tmp / "r2" / url.rsplit("/", 1)[1]).read_bytes()
        return target.write_bytes(raw) if target else raw

    def test_only_what_changed(self):
        self.assertEqual(up.look(self.app, self.get), ("pronta", "1.0.1"))
        # As bibliotecas não mudaram, então o pacote grande não é baixado.
        self.assertEqual([u.rsplit("/", 1)[1] for u in self.asked], [up.MANIFEST, "p1-1.0.1.zip"])
        self.assertEqual((self.app / "Save Point Studio.exe").read_bytes(), b"velho")
        self.assertTrue(up.apply(self.app))
        for name, raw in (BASE | NEW).items():
            self.assertEqual((self.app / name).read_bytes(), raw)
        self.assertFalse((self.app / "_internal/assets/sai.txt").exists())
        self.assertEqual(up.look(self.app, self.get), ("em-dia", None))
        up.tidy(self.app)
        self.assertFalse((self.app / up.STAGE).exists())
        self.assertFalse(up.apply(self.app))

    def test_edited_program_stays(self):
        (self.app / "_internal/assets/a.json").write_bytes(b"2")
        self.assertEqual(up.look(self.app, self.get), ("editado", "1.0.1"))
        self.assertFalse((self.app / up.STAGE).exists())
        # Editou depois de baixar: também não troca.
        (self.app / "_internal/assets/a.json").write_bytes(b"1")
        up.look(self.app, self.get)
        (self.app / "Save Point Studio.exe").write_bytes(b"meu")
        self.assertFalse(up.apply(self.app))
        self.assertEqual((self.app / "Save Point Studio.exe").read_bytes(), b"meu")

    def test_failure_undoes_everything(self):
        up.look(self.app, self.get)
        real = os.rename

        def broken(a, b):
            if Path(b) == self.app / "_internal/assets/entra.txt":
                raise PermissionError("em uso")
            real(a, b)

        with mock.patch.object(up.os, "rename", broken):
            self.assertFalse(up.apply(self.app))
        self.assertEqual(up.edited(self.app, up.installed(self.app)), [])
        # O que foi baixado continua lá para a próxima vez.
        self.assertTrue(up.apply(self.app))

    def test_wrong_package_is_refused(self):
        path = next((self.tmp / "r2").glob("p1*"))
        raw = bytearray(path.read_bytes())
        raw[40] ^= 1
        path.write_bytes(raw)
        with self.assertRaises(ValueError):
            up.look(self.app, self.get)
        self.assertIsNone(up.ready(self.app))
        self.assertFalse(up.apply(self.app))
        up.tidy(self.app)
        self.assertEqual(up.edited(self.app, up.installed(self.app)), [])

    def test_paths_and_addresses(self):
        for bad in ("../a", "/a", "C:/a", "a\\b", "a/../b", "a//b", "a.", "", up.MANIFEST, up.STAGE + "/x"):
            with self.assertRaises(ValueError, msg=bad):
                up.safe_path(bad)
        for bad in ("http://github.com/a", "https://github.com.evil.com/a", "https://evilgithubusercontent.com/a", "file:///c"):
            with self.assertRaises(ValueError, msg=bad):
                up.fetch(bad, 10)
        self.assertTrue(up.trusted("https://release-assets.githubusercontent.com/a"))
        self.assertEqual(up.look(None), ("codigo", None))
        (self.app / up.MANIFEST).unlink()
        self.assertEqual(up.look(self.app, self.get), ("propria", None))

    def test_two_open_windows(self):
        mark = up.Alone(self.tmp)
        self.addCleanup(mark.close)
        self.assertTrue(mark.alone())
        with open(mark.folder / "999999.txt", "w"):
            self.assertEqual(mark.alone(), os.name != "nt")
        self.assertTrue(mark.alone())

    def test_once_a_day(self):
        s = up.Settings(self.tmp)
        self.assertTrue(s.due())
        s.write(last=up.time.time())
        self.assertFalse(s.due())
        s.write(last=0, auto=False)
        self.assertFalse(s.due())


class Tips(unittest.TestCase):
    def setUp(self):
        self.app = studio.application()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name) / "a")
        self.addCleanup(self.lib.db.close)
        self.w = studio.Studio(self.lib)
        self.addCleanup(self.w.deleteLater)
        self.addCleanup(self.w.poll.stop)
        self.w.show()
        self.addCleanup(self.w.hide)
        self.watch = dicas.watch(self.w)
        self.watch.timer.stop()
        self.addCleanup(QApplication.instance().removeEventFilter, self.watch)

    def finish(self):
        name = self.watch.tip.topic
        for _ in range(20):
            if not self.watch.tip:
                return name
            self.watch.tip.next()
        self.fail(name)

    def test_each_screen_once(self):
        self.w.load(self.lib.create("Jogo", ""))
        self.watch.tick()
        self.assertEqual(self.finish(), "Projeto")
        self.watch.tick()
        self.assertIsNone(self.watch.tip)
        d = Creation(self.w, self.w.scope)
        self.addCleanup(d.deleteLater)
        d.setModal(True)
        d.show()
        self.watch.tick()
        self.assertEqual(self.watch.tip.topic, "Pedido de arte")
        self.assertIs(self.watch.tip.bubble.parentWidget(), d)
        self.watch.tip.leave()
        self.watch.tick()
        self.assertIsNone(self.watch.tip)
        # F1 explica de novo a tela aberta.
        self.assertTrue(self.watch.explain())
        self.assertEqual(self.watch.tip.topic, "Pedido de arte")
        d.hide()
        self.watch.tip.tick()
        self.assertIsNone(self.watch.tip)

    def test_turning_off(self):
        self.w.load(self.lib.create("Jogo", ""))
        self.watch.turn(False)
        self.watch.tick()
        self.assertIsNone(self.watch.tip)
        self.watch.turn(True)
        self.watch.tick()
        self.assertIsNotNone(self.watch.tip)
        self.watch.tip.leave()

    def test_waits_for_the_first_guide(self):
        guia.start(self.w)
        self.watch.tick()
        self.assertIsNone(self.watch.tip)
        self.w.guide.stop()

    def test_every_menu_option_is_explained(self):
        self.w.load(self.lib.create("Jogo", ""))
        self.app.processEvents()
        names = {
            a.text() for b in self.w.findChildren(QPushButton) if b.menu()
            for m in [b.menu(), *b.menu().findChildren(QMenu)] for a in m.actions() if a.text()
        }
        self.assertIn("Boneco 3D de poses…", names)
        self.assertEqual(names - set(dicas.MENUS), set())

    def test_search_while_typing_and_highlight(self):
        d = Creation(self.w, self.w.scope)
        self.addCleanup(d.deleteLater)
        self.assertEqual((d.write.objectName(), d.go.objectName()), ("primary", ""))
        d.goal.setPlainText("Uma poção azul.")
        d.prepare()
        self.assertEqual((d.write.objectName(), d.go.objectName()), ("", "primary"))

    def test_new_version_button(self):
        self.w.show_version("em-dia", None)
        self.assertTrue(self.w.fresh.isHidden())
        self.w.show_version("pronta", "9.9.9")
        self.assertFalse(self.w.fresh.isHidden())
        self.assertIn("9.9.9", self.w.fresh.text())
        self.assertRegex(VERSION, r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()

"""Uma pasta de dados só para o Studio e para a ligação, e o clique nos estudos."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from savepoint import ponte, studio
from savepoint.biblioteca.memoria import Library
from savepoint.biblioteca.pasta import NAME, OPEN_FIRST, apart, blank, reunite

ROOT = Path(__file__).resolve().parents[1]


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def split(self, app="IA_1", project=False):
        place = self.base / "Packages" / app / "LocalCache" / "Local" / NAME
        lib = Library(place)
        if project:
            lib.create("Jogo", "")
        lib.db.close()
        return place

    def talk(self, *messages):
        run = subprocess.run(
            [sys.executable, "-m", "savepoint.ponte"], cwd=ROOT, capture_output=True, timeout=90,
            input="".join(json.dumps(m) + "\n" for m in messages).encode(),
            env=os.environ | {"LOCALAPPDATA": str(self.base), "PYTHONUTF8": "1"},
        )
        return [json.loads(line) for line in run.stdout.splitlines()]

    ASK = [
        dict(jsonrpc="2.0", id=1, method="initialize", params=dict(clientInfo=dict(name="claude-code"))),
        dict(jsonrpc="2.0", id=2, method="tools/call", params=dict(name="listar_projetos", arguments={})),
    ]

    def test_empty_copy_leaves_but_is_kept(self):
        place = self.split()
        self.assertEqual(reunite(self.base), [])
        self.assertFalse(place.exists())
        self.assertTrue(any((p / "memoria.sqlite3").exists() for p in place.parent.iterdir()))
        self.assertEqual(apart(self.base), [])

    def test_copy_with_work_or_damage_is_never_moved(self):
        full, broken = self.split("IA_1", True), self.split("IA_2")
        (broken / "memoria.sqlite3").write_bytes(b"estragado" * 200)
        self.assertFalse(blank(broken))
        self.assertEqual(set(reunite(self.base)), {full, broken})
        self.assertTrue(full.exists() and broken.exists())

    def test_bridge_never_creates_the_folder(self):
        first, second = self.talk(*self.ASK)
        self.assertEqual(first["result"]["serverInfo"]["name"], "save-point-studio")
        self.assertTrue(second["result"]["isError"])
        self.assertIn(OPEN_FIRST, json.loads(second["result"]["content"][0]["text"]))
        self.assertFalse((self.base / NAME).exists())

    def test_bridge_reads_the_studio_folder(self):
        Library(self.base / NAME).db.close()
        self.split()
        self.assertNotIn("isError", self.talk(*self.ASK)[1]["result"])
        self.assertEqual(apart(self.base), [])


class Studies(unittest.TestCase):
    def test_every_study_opens_with_a_click(self):
        studio.application()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            lib = Library(Path(temp) / "a")
            window = studio.Studio(lib)
            window.load(studio.ESTUDOS)
            keys = [i["id"] for i in window.visible_cards]
            self.assertGreater(len(keys), 50)
            for key in keys:
                window.choose(key)
                self.assertEqual(window.key, key)
            window.close()
            lib.db.close()


if __name__ == "__main__":
    unittest.main()

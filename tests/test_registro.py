"""O registro anota sozinho, não vaza a pasta pessoal e nunca derruba o programa."""

from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from savepoint import registro, studio
from savepoint.biblioteca.memoria import Library
from savepoint.widgets import run_job, warn

ROOT = Path(__file__).resolve().parents[1]


class Log(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(setattr, threading, "excepthook", threading.excepthook)
        self.addCleanup(registro.stop)

    def said(self):
        return (self.root / registro.NAME).read_text("utf8")

    def test_silent_before_start(self):
        registro.note("erro", "x")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_error_has_the_line_and_no_home(self):
        registro.start(self.root, "Studio")
        try:
            {}["purpose"]
        except KeyError as e:
            registro.note("erro", str(Path.home() / "arte.png"), e)
        self.assertIn("test_registro.py", self.said())
        self.assertIn("KeyError: 'purpose'", self.said())
        self.assertNotIn(str(Path.home()), self.said())

    def test_background_job_and_thread(self):
        studio.application()
        registro.start(self.root, "Studio")
        with self.assertRaises(ValueError):
            run_job(None, "Teste", lambda: 1 / 0)
        t = threading.Thread(target=lambda: [][1])
        t.start()
        t.join()
        self.assertIn("ZeroDivisionError", self.said())
        self.assertIn("IndexError", self.said())

    def test_warning_on_screen(self):
        studio.application()
        registro.start(self.root, "Studio")
        with mock.patch("savepoint.widgets.QMessageBox.exec"):
            warn(None, "Pasta não encontrada")
        self.assertIn("Pasta não encontrada", self.said())

    def test_crash_shows_up_next_time(self):
        code = (
            "import sys,faulthandler; from savepoint import registro; registro.start(sys.argv[1],'Studio');"
            "from savepoint.atualizar import Alone; a=Alone(sys.argv[1]); faulthandler._sigsegv()"
        )
        run = subprocess.run([sys.executable, "-c", code, str(self.root)], cwd=ROOT, timeout=60)
        self.assertNotEqual(run.returncode, 0)
        registro.start(self.root, "Studio")
        self.assertEqual(registro.unfinished(self.root), 1)
        self.assertIn("travamento na vez anterior", self.said())
        self.assertIn("não fechou normalmente", self.said())

    def test_file_stays_small_and_failure_is_quiet(self):
        registro.start(self.root, "Studio")
        for _ in range(420):
            registro.note("erro", "a" * 1400)
        self.assertLess((self.root / registro.NAME).stat().st_size, registro.MOST + 5000)
        registro.state["root"] = self.root / "nao" / "existe"
        registro.note("erro", "x")
        registro.state["root"] = self.root


if __name__ == "__main__":
    unittest.main()

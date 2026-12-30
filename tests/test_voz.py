"""O microfone fica no canto, não cobre o texto e chama o Windows com o cursor no campo certo."""

import unittest
from unittest import mock

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget

from savepoint import studio, voz


class Voice(unittest.TestCase):
    def setUp(self):
        self.app = studio.application()
        self.w = QWidget()
        lay = QVBoxLayout(self.w)
        self.big, self.small = voz.voice(QPlainTextEdit()), voz.voice(QLineEdit())
        lay.addWidget(self.big)
        lay.addWidget(self.small)
        self.w.resize(400, 200)
        self.w.show()
        self.w.activateWindow()
        QTest.qWait(50)
        self.addCleanup(self.w.close)

    def test_button_stays_beside_the_text(self):
        for size in ((400, 200), (700, 400), (300, 170)):
            self.w.resize(*size)
            QTest.qWait(20)
            self.assertFalse(self.big.mic.geometry().intersects(self.big.viewport().geometry()))
            self.assertTrue(self.big.rect().contains(self.big.mic.geometry()))

    def test_right_field_gets_the_words(self):
        with mock.patch.object(voz, "press") as press:
            self.small.setFocus()
            self.big.mic.click()
            QTest.qWait(220)
            self.assertTrue(self.big.hasFocus())
            self.small.mic.trigger()
            QTest.qWait(220)
            self.assertTrue(self.small.hasFocus())
            self.assertEqual(press.call_count, 2)

    def test_failure_tells_the_shortcut(self):
        with mock.patch.object(voz, "press", side_effect=OSError("não")), mock.patch("savepoint.widgets.warn") as warn:
            voz.talk(self.big)
            QTest.qWait(220)
        self.assertIn("Windows + H", warn.call_args.args[1])

    def test_no_key_is_left_pressed(self):
        import ctypes

        with mock.patch.object(ctypes, "windll") as dll:
            voz.press()
        calls = [(c.args[0], c.args[2]) for c in dll.user32.keybd_event.call_args_list]
        self.assertEqual(calls, [(voz.WIN, 0), (voz.H, 0), (voz.H, voz.UP), (voz.WIN, voz.UP)])


if __name__ == "__main__":
    unittest.main()

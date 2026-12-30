"""Defeitos de tela que já apareceram: cartão repetido, botão em cima da lista e letra cortada."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QLineEdit, QListWidget, QMenu, QPushButton

from savepoint import dicas, studio, widgets
from savepoint.biblioteca.memoria import Library


class Telas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def menu(self, at):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            lib = Library(Path(folder) / "a")
            window = studio.Studio(lib)
            window.resize(1300, 720)
            window.show()
            window.load(lib.create("Jogo", ""))
            outer = next(m for m in window.findChildren(QMenu) if any(a.text() == "Outros jeitos" for a in m.actions()))
            yield outer
            outer.popup(at)
            QTest.qWait(30)
            sub = next(a for a in outer.actions() if a.menu())
            inner = sub.menu()
            inner.popup(outer.geometry().topRight() + QPoint(2, outer.actionGeometry(sub).top()))
            QTest.qWait(30)
            yield inner
            inner.close()
            outer.close()
            window.close()
            lib.db.close()

    def cards(self):
        return [c for c in QApplication.topLevelWidgets() if isinstance(c, dicas.Card) and c.isVisible()]

    def test_lista_de_dentro_tem_um_cartao_so(self):
        for at in (QPoint(20, 60), QPoint(330, 60)):
            steps = self.menu(at)
            outer, inner = next(steps), next(steps)
            for action in inner.actions():
                # O Qt avisa as duas listas quando o mouse passa numa opção de dentro.
                outer.hovered.emit(action)
                inner.hovered.emit(action)
                shown = self.cards()
                self.assertEqual(len(shown), 1, action.text())
                self.assertIs(shown[0].menu, inner)
                self.assertLess(shown[0].height(), 170)
                self.assertFalse(shown[0].geometry().intersects(inner.geometry()))
                self.assertFalse(shown[0].geometry().intersects(outer.geometry()))
            next(steps, None)

    def test_cartao_volta_a_ficar_pequeno(self):
        steps = self.menu(QPoint(20, 60))
        outer = next(steps)
        next(steps)
        card = outer.findChild(dicas.Card)
        card.show_text(card.lines(outer.actions()))
        tall = card.height()
        card.show_text(card.lines(outer.actions()[:1]), outer.actions()[0])
        self.assertLess(card.height(), tall / 2)
        next(steps, None)

    def test_botoes_nao_sobem_em_cima_da_lista(self):
        seen, real = [], QDialog.exec

        def look(d):
            d.show()
            QTest.qWait(30)
            view = d.findChild(QListWidget)
            low = view.mapTo(d, QPoint(0, view.height())).y()
            seen.extend(b.mapTo(d, QPoint(0, 0)).y() - low for b in d.findChildren(QPushButton))
            return 0

        QDialog.exec = look
        try:
            view = QListWidget()
            view.setMinimumSize(440, 380)
            note = widgets.text("Marque o que entra. Cada um ocupa uma célula do mesmo tamanho e também sai num arquivo separado.", "muted", True)
            widgets.form(None, "Folha de ícones", [("Nome", QLineEdit()), (None, note), (None, view)])
        finally:
            QDialog.exec = real
        self.assertEqual(len(seen), 2)
        self.assertTrue(all(gap >= 0 for gap in seen), seen)

    def test_titulo_comprido_termina_em_reticencias(self):
        long = widgets.Short("Personagem ferido • versão para revisar com nome comprido", "title")
        long.resize(120, 22)
        plain = QLabel(long.text())
        plain.setObjectName("title")
        plain.resize(120, 22)
        self.assertEqual(long.minimumWidth(), 0)
        self.assertNotEqual(long.grab().toImage(), plain.grab().toImage())


if __name__ == "__main__":
    unittest.main()

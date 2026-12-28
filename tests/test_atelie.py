from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from unittest.mock import patch
from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog
from savepoint.atelie.arte import Piece, blank
from savepoint.atelie.editor import Editor
from savepoint.biblioteca.memoria import Library
from savepoint.atelie.bancada import transform
from savepoint import studio

L = Qt.MouseButton.LeftButton


class Atelie(unittest.TestCase):
    def setUp(self):
        self.app = studio.application()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.lib = Library(Path(temp.name))
        self.addCleanup(self.lib.db.close)
        self.w = studio.Studio(self.lib)
        self.key = self.lib.create("Laboratório")
        self.d = Editor(self.w, self.key, Piece(blank((500, 500))), "Teste")
        self.d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.d.resize(800, 560)
        self.d.show()
        QTest.qWait(50)
        self.d.set_scale(1)

    def tearDown(self):
        self.d.dirty = False
        self.d.close()
        self.w.close()
        self.app.processEvents()

    def drag(self, a, b):
        c = self.d.canvas
        QTest.mousePress(c, L, pos=a)
        QTest.mouseMove(c, b, delay=3)
        QTest.mouseRelease(c, L, pos=b)

    def test_zoom(self):
        d = self.d
        vp = d.view.viewport()
        p = QPoint(120, 130)
        for i, mod in enumerate(
            [
                Qt.KeyboardModifier.NoModifier,
                Qt.KeyboardModifier.ControlModifier,
                Qt.KeyboardModifier.AltModifier,
            ]
        ):
            d.wheel.blockSignals(True)
            d.wheel.setCurrentIndex(i)
            d.wheel.blockSignals(False)
            before = d.canvas.mapFrom(vp, p) / d.scale
            scale = d.scale
            QApplication.sendEvent(
                vp,
                QWheelEvent(
                    p,
                    vp.mapToGlobal(p),
                    QPoint(),
                    QPoint(0, 120),
                    Qt.MouseButton.NoButton,
                    mod,
                    Qt.ScrollPhase.ScrollUpdate,
                    False,
                ),
            )
            self.assertGreater(d.scale, scale)
            after = d.canvas.mapFrom(vp, p) / d.scale
            self.assertLessEqual((after - before).manhattanLength(), 2)

    def test_pan(self):
        d = self.d
        QTest.keyPress(d, Qt.Key.Key_Space)
        old = d.stage.pos()
        self.drag(QPoint(150, 180), QPoint(181, 200))
        QTest.keyRelease(d, Qt.Key.Key_Space)
        self.assertNotEqual(old, d.stage.pos())
        self.assertIsNone(d.active().getbbox())
        self.assertFalse(d.space)
        self.assertIsNone(d.pan)

    def test_layout_and_keys(self):
        d = self.d
        self.assertEqual(len(d.buttons), 16)
        self.assertTrue(d.time_panel.isHidden())
        d.show_time(True)
        for size in [(800, 560), (1366, 768), (1920, 1080)]:
            d.resize(*size)
            QTest.qWait(45)
            self.assertLessEqual(d.width(), size[0])
            self.assertLessEqual(d.panel.widget().width(), d.panel.viewport().width())
            self.assertTrue(all(b.isVisible() and not b.icon().isNull() for b in d.buttons.values()))
        QTest.keyClick(d, Qt.Key.Key_B)
        self.assertEqual(d.tool.currentText(), "Pincel")
        d.smooth.setValue(60)
        self.drag(QPoint(30, 50), QPoint(140, 180))
        self.assertIsNotNone(d.active().getbbox())
        d.undo()
        self.assertIsNone(d.active().getbbox())

    def test_handle(self):
        d = self.d
        d.import_layer(Image.new("RGBA", (100, 100), "blue"), "Teste")
        self.drag(QPoint(300, 300), QPoint(350, 350))
        self.assertEqual(d.active().getbbox(), (200, 200, 350, 350))
        d.undo()
        self.assertEqual(d.active().getbbox(), (200, 200, 300, 300))
        self.drag(QPoint(250, 250), QPoint(260, 265))
        self.assertEqual(d.active().getbbox(), (210, 215, 310, 315))

    def test_pencil_grid(self):
        d = self.d
        self.assertEqual(d.tool.currentText(), "Lápis")
        self.assertTrue(d.buttons["Lápis"].isChecked())
        self.drag(QPoint(100, 100), QPoint(150, 100))
        self.assertTrue(d.active().getbbox())
        before = d.canvas.grab().toImage()
        d.grid.setChecked(True)
        self.assertNotEqual(before, d.canvas.grab().toImage())
        from savepoint.atelie.grades import Grid

        d.pattern = Grid(kind=1, mark=1)
        d.set_scale(7)
        self.assertEqual(d.grid.text(), "1 px")
        d.pattern = Grid()
        d.set_scale(1)
        d.snap.click()
        d.choose_tool("Régua")
        self.drag(QPoint(97, 97), QPoint(130, 161))
        self.assertEqual(d.canvas.measure, ((96, 96), (128, 160)))
        self.assertEqual(len(d.undo_stack), 1)

    def test_documents(self):
        d = self.d
        d.save()
        first = d.key
        d.add_file(Piece(blank((50, 60))), "Outro")
        try:
            self.assertEqual(d.files.count(), 2)
            d.add_board(Piece(blank((75, 80))), "Segunda")
            self.assertFalse(d.stage.rects[0].intersects(d.stage.rects[1]))
            QTest.mouseClick(d.stage, L, pos=d.stage.rects[0].center())
            self.assertEqual(d.doc.size, (50, 60))
            d.save()
            self.assertNotEqual(first, d.key)
            d.files.setCurrentIndex(0)
            self.assertEqual(d.key, first)
            self.assertEqual(len(d.pages), 1)
            d.close_file(1)
            self.assertEqual(len(d.documents), 1)
        finally:
            for state in d.documents:
                if state:
                    state["dirty"] = False

    def test_layer_alpha(self):
        d = self.d
        d.import_layer(Image.new("RGBA", (500, 500), "red"), "Teste")
        d.alpha.setValue(50)
        self.assertEqual(d.doc.render().getpixel((20, 20))[3], 128)
        self.assertEqual(d.active().getpixel((20, 20))[3], 255)
        self.assertEqual(d.opacity.value(), 100)
        d.duplicate()
        d.shift(-1)
        d.drop_layer()
        self.assertEqual(d.doc.opacity, [100, 50])
        d.save()
        self.assertEqual(self.lib.piece(d.key).opacity, [100, 50])
        self.assertEqual(d.layer, 0)
        self.assertEqual(d.alpha.value(), 100)
        d.stack.setCurrentRow(0)
        self.assertEqual(d.alpha.value(), 50)
        d.alpha.setValue(0)
        self.assertIsNone(d.doc.render().getbbox())
        d.undo()
        self.assertEqual(d.alpha.value(), 50)

    def test_grid_modes(self):
        from savepoint.atelie.grades import Grid

        d = self.d
        d.grid.setChecked(False)
        original = d.canvas.grab().toImage()
        d.grid.setChecked(True)
        for k in range(5):
            for m in range(4):
                d.pattern = Grid(kind=k, mark=m, ox=-2, oy=1)
                self.assertNotEqual(original, d.canvas.grab().toImage())
        self.assertEqual(Grid(kind=2, x=32).snap(15, 7, (100, 100)), (16, 8))
        self.assertEqual(Grid(kind=4).snap(29, 59, (90, 90)), (30, 60))
        self.assertIsNone(d.active().getbbox())

    def test_controls(self):
        from PySide6.QtWidgets import QComboBox

        d = self.d
        previous = d.pattern

        def close(dialog):
            for opt in dialog.findChildren(QComboBox):
                if opt.count() == 5:
                    opt.setCurrentIndex(2)
            return 0

        with patch.object(QDialog, "exec", close):
            d.set_snap()
        self.assertEqual(previous, d.pattern)
        self.assertFalse(d.grid.isChecked())
        d.choose_tool("Pincel")
        self.drag(QPoint(10, 20), QPoint(11, 20))
        d.filter.setCurrentIndex(7)
        with patch.object(QDialog, "exec", lambda dialog: 0):
            d.apply_filter()
        with patch.object(QDialog, "exec", lambda dialog: 0):
            d.review()

    def test_cutout_safety(self):
        from savepoint.atelie.mesa import safe_cutout

        d = self.d
        original = Image.new("RGBA", (500, 500), "red")
        d.import_layer(original, "Teste")
        d.new_layer()
        d.stack.setCurrentRow(1)
        with self.assertRaises(ValueError):
            safe_cutout(original, None, None, lambda im: blank(im.size))

        def half(im):
            result = im.copy()
            result.paste((0, 0, 0, 0), (0, 0, 100, 100))
            return result

        result = safe_cutout(original, (50, 50, 400, 400), None, half)
        self.assertEqual(result.getpixel((1, 1)), original.getpixel((1, 1)))
        self.assertEqual(result.getpixel((55, 55))[3], 0)
        d.insert_cutout(result)
        self.assertFalse(d.doc.visible[1])
        self.assertEqual(d.layer, 2)
        self.assertEqual(d.frame().layers[1].tobytes(), original.tobytes())
        d.undo()
        self.assertTrue(d.doc.visible[1])
        self.assertEqual(len(d.doc.names), 3)

    def test_filter_settings(self):
        d = self.d
        d.filter.setCurrentIndex(7)
        d.amount.setValue(300)
        self.assertEqual(d.amount.value(), 300)
        d.filter.setCurrentIndex(4)
        self.assertEqual(d.amount.maximum(), 256)
        self.assertFalse(d.filter.isVisible())

    def test_board(self):
        d = self.d
        d.import_layer(Image.new("RGBA", (25, 25), "red"), "Selo")
        self.assertEqual(d.tool.currentText(), "Mover")
        d.lock()
        old = d.active().tobytes()
        self.drag(QPoint(250, 250), QPoint(280, 280))
        self.assertEqual(old, d.active().tobytes())
        d.add_board(Piece(blank((60, 60))), "Segunda")
        d.new_layer()
        d.undo()
        d.redo()
        d.insert_frame(True)
        d.tabs.setCurrentIndex(0)
        self.assertEqual(d.doc.locked, [False, True])
        d.save()
        doc = self.lib.piece(d.key)
        self.assertEqual(doc.locked, [False, True])
        self.assertEqual(doc.boards[0].board_name, "Segunda")
        self.assertEqual(len(doc.boards[0].frames), 2)
        self.assertEqual(len(doc.boards[0].names), 2)
        self.assertEqual(doc.render().tobytes(), old)
        file = self.lib.root / "doc.sps"
        self.lib.export(self.key, file)
        copy = self.lib.restore(file)
        self.assertEqual(self.lib.piece(self.lib.items(copy)[0]["id"]).boards[0].size, (60, 60))
        d.tabs.setCurrentIndex(1)
        with patch("savepoint.atelie.bancada.confirm", return_value=True):
            d.remove_board()
        self.assertEqual(d.doc.size, (500, 500))

    def test_transform(self):
        pic = blank((32, 32))
        pic.putpixel((1, 1), (255, 0, 0, 255))
        ImageDraw.Draw(pic).rectangle((10, 10, 13, 15), fill="blue")
        result = transform(pic, (10, 10, 14, 16), None, 4, 4, 2, 90)
        self.assertEqual(pic.getpixel((1, 1)), result.getpixel((1, 1)))
        self.assertEqual(result.getpixel((17, 18)), (0, 0, 255, 255))
        self.assertEqual(result.getpixel((10, 10)), (0, 0, 0, 0))
        self.assertIsNone(transform(pic, None, None, -100, -100).getbbox())

    def test_filter(self):
        d = self.d
        d.import_layer(Image.new("RGBA", (500, 500), "red"), "Filtro")
        d.region = (0, 0, 50, 50)

        def modal(accept):
            dialog = QApplication.activeModalWidget()
            if isinstance(dialog, QDialog):
                (dialog.accept if accept else dialog.reject)()

        QTimer.singleShot(25, lambda: modal(False))
        d.open_filter(10)
        self.assertEqual(d.active().getpixel((4, 4)), (255, 0, 0, 255))
        QTimer.singleShot(25, lambda: modal(True))
        d.open_filter(10)
        self.assertEqual(len(set(d.active().getpixel((4, 4))[:3])), 1)
        self.assertEqual(d.active().getpixel((70, 70)), (255, 0, 0, 255))
        d.undo()
        self.assertEqual(d.active().getpixel((4, 4)), (255, 0, 0, 255))

    def test_layers(self):
        d = self.d
        d.duplicate()
        d.lock()
        d.shift(-1)
        self.assertEqual(d.doc.locked, [True, False])
        d.stack.currentItem().setCheckState(Qt.CheckState.Unchecked)
        self.assertFalse(d.doc.visible[0])
        d.undo()
        self.assertTrue(d.doc.visible[0])
        d.lock()
        d.drop_layer()
        self.assertEqual(len(d.doc.names), 1)

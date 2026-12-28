import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import tempfile
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from PySide6.QtWidgets import QFileDialog, QMessageBox
from PySide6.QtGui import QImage
from savepoint.animacao.gestos import GROUPS
from savepoint.animacao.poses import PoseDialog
from savepoint.animacao.modelo_pose import picture
from savepoint import studio


class Poses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def test_presets(self):
        self.assertEqual(len(GROUPS), 12)
        self.assertEqual(sum(map(len, GROUPS.values())), 63)
        for poses in GROUPS.values():
            for pose in poses:
                self.assertEqual(pose, pose.mirror().mirror())
                self.assertEqual(len(pose.points), 12)
                self.assertTrue(all(0 <= v <= 480 for pt in pose.points for v in pt))
                self.assertFalse(picture(pose, 120).isNull())

    def test_support(self):
        for i, p in enumerate(GROUPS["Andar"]):
            x, y = p.points[8 if i < 4 else 10]
            self.assertEqual((x, y), (306 - 40 * (i % 4), 421))
        self.assertTrue(any(max(p.points[8][1], p.points[10][1]) < 421 for p in GROUPS["Correr"]))
        landing = GROUPS["Pular"][-3:]
        self.assertEqual(len({(p.points[8], p.points[10]) for p in landing}), 1)
        self.assertGreater(landing[1].points[2][1], landing[0].points[2][1])
        for p in GROUPS["Repouso"]:
            self.assertEqual(p.points[8], GROUPS["Repouso"][0].points[8])
        self.assertEqual(len(GROUPS["Espada"]), 6)
        self.assertEqual(len(GROUPS["Lança"]), 6)

    def test_gallery(self):
        d = PoseDialog(None)
        d.browse("Andar")
        d.flip()
        d.whole()
        self.assertEqual(len(d.saved), 8)
        self.assertTrue(all(p.direction == -1 for p in d.saved))
        d.listing.setCurrentRow(2)
        d.flip()
        d.back()
        self.assertEqual(d.board.pose, d.saved[2])
        d.browse("Magia")
        d.replace()
        self.assertEqual(d.saved[2].prop, "Magia")
        d.move(1)
        self.assertEqual(d.saved[3].prop, "Magia")
        d.remove()
        self.assertEqual(len(d.saved), 7)
        d.toggle()
        self.assertTrue(d.timer.isActive())
        d.next_pose()
        d.stop()
        d.close()

    def test_export_and_old_guides(self):
        d = PoseDialog(None)
        d.browse("Lança")
        d.whole()
        d.flip()
        d.replace()
        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(QFileDialog, "getExistingDirectory", return_value=td),
                patch.object(QMessageBox, "information"),
            ):
                d.export()
            path = next(Path(td).glob("*/poses.json"))
            self.assertEqual(len(list(path.parent.glob("*.png"))), 6)
            self.assertEqual(QImage(str(path.parent / "guia-01.png")).width(), 960)
            other = PoseDialog(None)
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
                other.load()
                self.assertEqual(d.saved, other.saved)
                data = json.loads(path.read_text("utf8"))
                data.pop("detalhes")
                path.write_text(json.dumps(data), "utf8")
                legacy = PoseDialog(None)
                legacy.load()
                self.assertEqual(legacy.saved[0].prop, "Eixo")
                legacy.close()
            other.close()
        d.close()

import base64
import json
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PIL import Image
from PySide6.QtCore import Qt
from savepoint.atelie.arte import encode
from savepoint.biblioteca.memoria import Library
from savepoint.animacao.animacao import Director
from savepoint.ia import direcao
from savepoint.animacao import sequencia
from savepoint import ponte
from savepoint import studio
from savepoint.animacao import transicao
from savepoint.animacao import video
from savepoint.animacao import celulas_pose as folha
from savepoint.animacao.gestos import GROUPS


class Motion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = studio.application()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lib = Library(tmp.name)
        self.addCleanup(self.lib.db.close)
        self.p = self.lib.create("Teste")
        self.raw = encode(Image.new("RGBA", (50, 60), "red"))
        self.a = self.add("Ari faces")
        self.b = self.add("Ari andando")
        self.add("Outra")
        self.data = sequencia.plan_data(
            self.lib, self.p, "Ari arremessa uma pedra", None, [self.a, self.b]
        )

    def add(self, name):
        return self.lib.add(
            self.p, dict(title=name, category="Arte", notes="", state="Aprovado"), self.raw
        )

    def test_studies_by_need(self):
        import json
        from urllib.parse import urlparse

        from savepoint import resources
        from savepoint.ia import direcao

        data = json.loads((resources.ROOT / "assets/estudos.json").read_text(encoding="utf8"))
        items = [
            dict(title=t["titulo"], category=s["categoria"], notes=t["texto"], state="Aprovado")
            for s in data for t in s["topicos"]
        ]
        self.assertEqual(len({i["title"] for i in items}), len(items))
        titles = {i["title"] for i in items}
        for needs in direcao.NEEDS.values():
            self.assertLessEqual({t for _, t in needs if t}, titles)
        for _, names in direcao.STYLES.values():
            self.assertLessEqual(set(names), titles)
        for names in direcao.GUIDANCE.values():
            self.assertLessEqual(set(names), titles)
        got = direcao.useful(items, "cavaleira chibi com espada andando de lado", "Personagem", look="Pixel art")
        names = [g["title"] for g in got]
        self.assertGreater(len(names), 8)
        self.assertEqual(len(set(names)), len(names))
        for wanted in ("Caminhada lateral", "Contorno na grade", "Chibi: escolher a altura", "Silhueta e identidade", "Espada em perspectiva"):
            self.assertIn(wanted, names)
        self.assertLessEqual(sum(len(g["notes"]) for g in got), direcao.SHARE)
        self.assertEqual(direcao.useful(items, "espada", "Objeto", room=0), [])
        knight = [g["title"] for g in direcao.useful(items, "Cavaleiro/Paladino de frente andando", "Personagem", look="Pixel art")]
        self.assertEqual(knight[:3], ["Cavaleiro e paladino", "Armadura articulada", "Metal que reflete o ambiente"])
        self.assertIn("Andar de frente e de costas", knight)
        self.assertNotIn("Caminhada lateral", knight)
        exact = direcao.define("Cavaleiro/Paladino de frente andando", "Personagem")
        for wanted in ("Vista: de frente", "andando", "Objetos: nenhum", "arma", "escudo", "capa"):
            self.assertIn(wanted, exact)
        self.assertNotIn("Escudo heráldico", knight)
        self.assertNotIn("Capa ao vento", knight)
        armed = direcao.define("cavaleiro de lado com espada, sem escudo", "Personagem", 6)
        self.assertIn("só os citados", armed)
        self.assertIn("escudo", armed)
        self.assertNotIn("acrescente arma", armed)
        self.assertIn("parado", armed)
        for kind in ("Ilustração 2D", "Cenário", "Objeto", "Interface / HUD", "Ícone", "Tiles e mapas", "Efeito", "Textura"):
            told = direcao.define("castelo ao pôr do sol", kind)
            self.assertNotIn("Mãos vazias", told)
            self.assertNotIn("parado", told)
        self.assertIn("tela inteira", direcao.define("floresta", "Cenário"))
        self.assertNotIn("fundo vazio", direcao.define("floresta", "Cenário"))
        self.assertIn("sem emenda", direcao.define("grama", "Tiles e mapas"))
        self.assertNotIn("Mãos", direcao.define("lobo correndo", "Criatura"))
        for _, names in direcao.SUBJECTS:
            self.assertLessEqual(set(names), titles)
        floor = [g["title"] for g in direcao.useful(items, "chão de pedra com grama", "Tiles e mapas")]
        self.assertNotIn("Pé no chão", floor)
        self.assertIsNone(direcao.acting("cavaleiro com espada"))
        self.assertEqual(direcao.acting("cavaleiro golpeando com a espada"), "Espada")
        self.assertIn("a da descrição", direcao.define("bruxa sentada lendo", "Personagem"))
        for _, names in direcao.THEMES:
            self.assertLessEqual(set(names), titles)
        still = [g["title"] for g in direcao.useful(items, "aventureira parada de frente", "Personagem")]
        self.assertNotIn("Água parada", still)
        for study in data:
            for topic in study["topicos"]:
                self.assertTrue((resources.ART / f"{topic['arte']:03d}.jpg").exists(), topic["titulo"])
                for _, url in topic["fontes"]:
                    self.assertEqual(urlparse(url).scheme, "https")
        # Um estudo inteiro no pedido entra só com os tópicos que cabem, primeiro o que combina.
        whole = next(g for g in self.lib.guides if g["title"] == "Roupa e tecido")
        picked = direcao.unfold([whole], "saia com babado", 900)
        self.assertEqual(picked[0]["title"], "Babado, renda e prega")
        self.assertLessEqual(sum(len(t["notes"]) for t in picked), 900)
        prompt = direcao.brief(self.lib, self.p, "saia com babado", "Personagem", explicit=[whole])
        self.assertIn("• Babado, renda e prega", prompt)
        self.assertNotIn("## ", prompt)

    def test_motion(self):
        for obj in (
            "arremessando uma pedra",
            "lançando uma bola",
            "arremessar uma espada",
            "arremessar uma poção",
            "lança um objeto",
            "lançar algo",
        ):
            self.assertEqual(direcao.motion("Ari " + obj), "Arremessar", obj)
            prompt = direcao.brief(self.lib, self.p, "Ari " + obj, "Personagem")
            self.assertIn("Pegada e soltura", prompt)
            self.assertNotIn("Livro mágico", prompt)
        self.assertEqual(direcao.motion("atacar com espada"), "Espada")
        self.assertEqual(direcao.motion("lançamento de lança"), "Lança")
        for action in GROUPS:
            self.assertGreaterEqual(len(direcao.motion_guides(self.lib.topics, action)), 3)

    def test_image_studies(self):
        from savepoint.ia.criacao import Creation

        w = studio.Studio(self.lib)
        w.load(self.p)
        d = Creation(w, self.p)
        d.kind.setCurrentText("Personagem")
        d.goal.setPlainText("Ari arremessando um objeto")
        with (
            patch("savepoint.ia.criacao.warn", side_effect=AssertionError),
            patch("savepoint.ia.criacao.confirm", return_value=False),
        ):
            d.send()
            self.assertIn("Pegada e soltura", d.description())
            self.assertEqual(self.lib.db.execute("SELECT count(*) FROM requests").fetchone()[0], 0)
            d.goal.setPlainText("Ari de perfil")
            d.kind.setCurrentText("Pose de animação")
            d.sequence.setText("preparar | arremessar | recuperar")
            d.prepare()
            self.assertIn("Ombro elevado", d.description())
        d.close()
        w.deleteLater()

    def test_panel(self):
        from PySide6.QtWidgets import QDialog, QListWidget, QPlainTextEdit, QComboBox
        from pathlib import Path
        from savepoint.animacao.poses import prepare_images

        w = studio.Studio(self.lib)
        w.load(self.p)
        with self.lib.db:
            self.lib.db.execute(
                "UPDATE cards SET notes=? WHERE id=?",
                ("Pedido de arte 2D\nArremessar uma flor\n\nUso pretendido\nPersonagem", self.a),
            )

        def interact(d):
            source, order = d.findChildren(QListWidget)
            for i in (1, 2, 0):
                source.itemDoubleClicked.emit(source.item(i))
            self.assertEqual(order.count(), 3)
            field = d.findChild(QPlainTextEdit)
            self.assertIn("flor", field.toPlainText())
            field.setPlainText("Primeiro trecho revisado")
            segment = d.findChildren(QComboBox)[-1]
            segment.setCurrentIndex(1)
            self.assertIn("flor", field.toPlainText())
            segment.setCurrentIndex(0)
            self.assertEqual(field.toPlainText(), "Primeiro trecho revisado")
            return 1

        with (
            TemporaryDirectory() as t,
            patch.object(QDialog, "exec", interact),
            patch("savepoint.animacao.poses.QFileDialog.getExistingDirectory", return_value=t),
            patch("savepoint.animacao.poses.QMessageBox.information"),
            patch("savepoint.animacao.poses.warn", side_effect=AssertionError),
        ):
            prepare_images(w)
            combined = next(Path(t).glob("Poses-*/acao.txt")).read_text("utf8")
            self.assertIn("Primeiro trecho revisado", combined)
            self.assertIn("flor", combined)
        w.deleteLater()

    def test_agent(self):
        lib, p = self.lib, self.p
        plan = sequencia.create(lib, p, self.data, {0: self.a})
        with self.assertRaises(ValueError):
            sequencia.read(lib, lib.create("Outro"), plan)
        with self.assertRaises(ValueError):
            sequencia.queue(lib, p, plan)
        direcao.grant(lib, p, True)
        codes = sequencia.queue(lib, p, plan)
        self.assertEqual(len(codes), 3)
        self.assertFalse(sequencia.queue(lib, p, plan))
        for i, code in zip([1, 3, 4], codes):
            parts = ponte.invoke(lib, "consultar_pedido", {"pedido": code})
            self.assertEqual(len(parts), 4)
            self.assertIn("Pegada e soltura", parts[0]["text"])
            self.assertEqual(
                base64.b64decode(parts[-1]["data"]), sequencia.guide_bytes(self.data["poses"][i])
            )
            direcao.deliver(lib, code, self.raw)
        self.assertFalse(list(sequencia.jobs(lib, p, plan)))
        with lib.db:
            lib.db.execute("UPDATE cards SET state='Recusado' WHERE state='Em revisão'")
        sequencia.attach(lib, p, plan, 1, self.a)
        self.assertEqual(len(list(sequencia.jobs(lib, p, plan))), 2)
        with lib.db:
            lib.db.execute("UPDATE cards SET state='Aprovado'")
        path = sequencia.export_pairs(lib, p, plan, lib.root)
        self.assertEqual(len(list(path.glob("trecho-*.txt"))), 3)
        self.assertIn("pedra", (path / "acao.txt").read_text("utf8"))
        self.assertEqual(len(json.loads((path / "sequencia.json").read_text("utf8"))["clipes"]), 3)

    def test_ui(self):
        w = studio.Studio(self.lib)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.load(self.p)
        d = Director(w)
        d.goal.setText("Ari arremessa uma pedra")
        with (
            patch("savepoint.animacao.animacao.warn", side_effect=AssertionError),
            patch("savepoint.animacao.animacao.confirm", return_value=True),
            patch("savepoint.ia.criacao.credentials", return_value=("teste", "modelo")),
            patch("savepoint.ia.gerador.generate", return_value=Image.new("RGBA", (50, 60), "blue")) as gen,
            patch("savepoint.animacao.animacao.run_job", side_effect=lambda a, b, f: f()),
        ):
            d.plan()
            self.assertEqual(d.ids(), [self.a, self.b])
            d.save()
            d.provider.setCurrentIndex(1)
            d.issue()
            self.assertEqual(gen.call_count, 4)
            for i in range(4):
                d.frames.setCurrentRow(i)
                d.decide("Aprovado")
            d.open_keys()
            self.assertEqual(len(d.video.frames), 4)
        d.close()
        w.deleteLater()

    def test_transition(self):
        cards = [
            dict(title="Ari andando", notes=""),
            dict(
                title="Ari",
                notes="Pedido abc\nPedido de arte 2D\nArremessando poção\n\nUso pretendido\nPersonagem\nPose desta imagem: Mão aberta\nPreserve",
            ),
        ]
        t = transicao.describe(cards, 0, "Verde")
        for word in ("Arremessando poção", "Mão aberta", "pulso", "verde"):
            self.assertIn(word, t)
        self.assertNotIn("Pedido abc", t)
        self.assertIn("joelho", transicao.describe(cards, 0, override="chutar"))

    def test_sheet_and_cuts(self):
        im = Image.new("RGBA", (100, 100))
        for i in (5, 55):
            for j in (5, 55):
                im.paste("red", (i, j, i + 40, j + 40))
        self.assertEqual(folha.grid(im), (2, 2))
        self.assertEqual(folha.cell(im, 2, 2, 3).size, (50, 50))
        clip = video.Clip(
            None,
            (1280, 720),
            30,
            [Image.new("RGB", (10, 10), x) for x in ("red", "red", "blue")],
            {1},
            "",
        )
        self.assertEqual(video.suggest([clip]), [(0, 0, 80), (0, 2, 80)])

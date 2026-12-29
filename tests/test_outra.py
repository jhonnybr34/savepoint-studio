"""Qualquer IA: escolha lembrada, caminho sem ligação e fundo magenta."""

import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest import mock

from PIL import Image
from PySide6.QtWidgets import QApplication

from savepoint import studio
from savepoint.animacao import boneco
from savepoint.atelie import remendo
from savepoint.atelie.arte import decode, encode
from savepoint.biblioteca.memoria import Library
from savepoint.ia import criacao, outra
from savepoint.ia.direcao import enqueue, grant, handed, intake


def picture(size=(40, 40), back=(0, 0, 0, 0), color=(90, 60, 200, 255)):
    im = Image.new("RGBA", size, back)
    im.paste(color, (10, 6, 30, 36))
    return im


class Any(unittest.TestCase):
    def setUp(self):
        self.app = studio.application()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.lib = Library(Path(folder.name) / "a")
        self.addCleanup(self.lib.db.close)
        self.p = self.lib.create("Jogo", "Cores quentes")
        grant(self.lib, self.p, True)
        self.hero = self.lib.add(self.p, dict(title="Astro", category="Personagem", notes="", state="Aprovado"), encode(picture()))

    def ask(self, **extra):
        return enqueue(self.lib, self.p, "Astro • andar", "Descrição da arte.", [self.hero], **extra)

    def test_choice_is_remembered(self):
        self.assertEqual((outra.choice(self.lib, "imagem"), outra.choice(self.lib, "letras")), ("codex", "claude"))
        w = studio.Studio(self.lib)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.poll.stop)
        w.load(self.p)
        d = criacao.Creation(w, self.p)
        self.addCleanup(d.deleteLater)
        d.provider.setCurrentIndex(d.provider.findData("outra"))
        # Sem ligar nada, o jeito manual já funciona. Por isso vem primeiro.
        d.mode.setCurrentIndex(1)
        self.assertEqual((d.app, d.mode_box.isHidden(), d.guide.isHidden()), ("chat", False, True))
        d.mode.setCurrentIndex(0)
        self.assertEqual((d.app, d.guide.isHidden()), ("outra", False))
        self.assertIn("Falta ligar", d.help.text())
        d.provider.setCurrentIndex(d.provider.findData("codex"))
        with mock.patch.object(outra, "linked", return_value=False):
            d.provider_changed()
            self.assertEqual((d.guide.isHidden(), "Falta ligar: GPT" in d.help.text()), (False, True))
        with mock.patch.object(outra, "linked", return_value=True):
            d.provider_changed()
            self.assertTrue(d.guide.isHidden())
        d.mode.setCurrentIndex(1)
        d.way.setCurrentIndex(1)
        self.assertEqual(d.app, "claude")
        d.way.setCurrentIndex(0)
        self.assertEqual(d.app, "chat")
        (self.lib.root / "ia.json").write_text("[1", "utf8")
        self.assertEqual(outra.choice(self.lib, "imagem"), "codex")

    def test_hand_over_follows_the_choice(self):
        code = self.ask()
        with mock.patch.object(criacao, "open_chat") as opened, mock.patch.object(criacao.QMessageBox, "information"), \
                mock.patch.object(outra, "by_hand") as hand, mock.patch.object(outra, "ready", side_effect=lambda p, l, a: a):
            criacao.hand_over(None, self.lib, [code])
            self.assertEqual(opened.call_args.args[1], "codex")
            outra.remember(self.lib, "imagem", "outra")
            criacao.hand_over(None, self.lib, [code])
            self.assertEqual(opened.call_count, 1)
            self.assertIn(code, QApplication.clipboard().text())
            outra.remember(self.lib, "imagem", "codex", True)
            criacao.hand_over(None, self.lib, [code])
            hand.assert_called_once()

    def test_link_with_one_click(self):
        """Só entra a linha do Studio. O resto da configuração da pessoa continua igual."""
        home = Path(self.lib.root) / "casa"
        (home / ".codex").mkdir(parents=True)
        server = home / "pasta com ç" / "savepoint-mcp.exe"
        server.parent.mkdir()
        server.write_bytes(b"x")
        with self.assertRaises(ValueError):
            outra.link("claude", server, home)
        toml, js = home / ".codex" / "config.toml", home / ".claude.json"
        toml.write_text('# meu\nmodel = "x"\n\n[mcp_servers.outro]\ncommand = "a.exe"', "utf8")
        js.write_text(json.dumps(dict(tema="escuro", mcpServers=dict(outro=dict(command="a")))), "utf8")
        for app in ("codex", "claude"):
            self.assertFalse(outra.linked(self.lib, app, home))
            outra.link(app, server, home)
            self.assertTrue(outra.linked(self.lib, app, home))
            self.assertEqual(outra.entry(app, home), str(server))
        self.assertTrue(toml.read_text("utf8").startswith('# meu\nmodel = "x"\n\n[mcp_servers.outro]\ncommand = "a.exe"\n'))
        data = json.loads(js.read_text("utf8"))
        self.assertEqual((data["tema"], list(data["mcpServers"])), ("escuro", ["outro", "save-point-studio"]))
        self.assertNotIn("save-point", (home / ".claude.json.antes-do-studio").read_text("utf8"))
        # Quem roda pelo código, sem executável, também liga.
        other = home / "codigo"
        (other / ".codex").mkdir(parents=True)
        outra.link("codex", server, other, ["-m", "savepoint.ponte"], {"PYTHONPATH": str(home)})
        row = tomllib.loads((other / ".codex" / "config.toml").read_text("utf8"))["mcp_servers"]["save-point-studio"]
        self.assertEqual((row["args"], row["env"]), (["-m", "savepoint.ponte"], {"PYTHONPATH": str(home)}))
        # Mudou o programa de pasta: a tela pede para ligar de novo, e o botão conserta.
        moved = home / "nova" / "savepoint-mcp.exe"
        moved.parent.mkdir()
        server.rename(moved)
        for app in ("codex", "claude"):
            self.assertFalse(outra.linked(self.lib, app, home))
            outra.link(app, moved, home)
            self.assertEqual(outra.entry(app, home), str(moved))
        self.assertEqual(toml.read_text("utf8").count("save-point-studio"), 1)
        # Arquivo quebrado não é tocado.
        for app, path in (("codex", toml), ("claude", js)):
            path.write_text("[[[quebrado", "utf8")
            with self.assertRaises(ValueError):
                outra.link(app, moved, home)
            self.assertEqual(path.read_text("utf8"), "[[[quebrado")

    def test_bridge_remembers_who_connected(self):
        from savepoint import ponte

        self.assertFalse(outra.linked(self.lib, "outra"))
        ponte.handle(self.lib, dict(id=1, method="initialize", params=dict(clientInfo=dict(name="qualquer-ia"))))
        self.assertTrue(outra.linked(self.lib, "outra"))
        self.assertNotIn("codex", outra.load(self.lib.root / "ligadas.json"))
        ponte.handle(self.lib, dict(id=1, method="initialize", params=dict(clientInfo=None)))

    def test_chat_without_any_connection(self):
        code = self.ask()
        text, place = outra.pack(self.lib, code)
        self.assertIn("Descrição da arte.", text)
        self.assertIn("#FF00FF", text)
        self.assertEqual([f.name for f in place.iterdir()], ["1.png"])
        key = outra.bring(self.lib, code, encode(picture()))
        card = next(i for i in self.lib.items(self.p) if i["id"] == key)
        self.assertEqual(card["state"], "Em revisão")
        self.assertFalse(place.exists())
        with self.assertRaises(ValueError):
            outra.bring(self.lib, code, encode(picture()))

    def test_chat_sheet_becomes_animation(self):
        poses, ms = boneco.sample("Walk_Loop", 4)
        guide = boneco.save_guide(self.lib, self.p, "Andar", poses, ms) if hasattr(boneco, "save_guide") else None
        if guide is None:
            code = self.ask()
            self.lib.db.execute("INSERT INTO request_sheets(request,card,frames,ms) VALUES (?,?,4,100)", (code, self.hero))
            sheet = Image.new("RGBA", (80, 80))
            for n in range(4):
                sheet.paste(picture(), (n % 2 * 40, n // 2 * 40))
            key = outra.bring(self.lib, code, encode(sheet))
            self.assertEqual(len(self.lib.piece(key).frames), 4)

    def test_added_art_closes_the_request(self):
        """Trazer pelo Adicionar também resolve o pedido, em vez de deixar ele parado."""
        w = studio.Studio(self.lib)
        self.addCleanup(w.deleteLater)
        self.addCleanup(w.poll.stop)
        w.load(self.p)
        code = self.ask(member=("Astro", "Andar", "Direita"))
        with mock.patch.object(outra, "match", return_value=code):
            w.review_images([("qualquer", encode(picture()))])
        self.assertEqual(outra.waiting(self.lib, self.p), [])
        self.assertIn(("Astro", "Andar"), [(m["name"], m["action"]) for m in self.lib.members(self.p)])
        with mock.patch("savepoint.widgets.form", side_effect=AssertionError):
            self.assertEqual(outra.match(None, self.lib, self.p), "")
        code = self.ask()
        with mock.patch("savepoint.widgets.form", return_value=1):
            self.assertEqual(outra.match(None, self.lib, self.p), code)
        with mock.patch("savepoint.widgets.form", return_value=0):
            self.assertIsNone(outra.match(None, self.lib, self.p))
        self.assertEqual(outra.waiting(self.lib, self.p, True), [])

    def test_letters_from_a_chat(self):
        code = self.ask(letters="chat")
        self.assertNotIn("#FF00FF", outra.pack(self.lib, code)[0])
        key = outra.bring(self.lib, code, letters=json.dumps(dict(paleta={"A": "#ff0000"}, linhas=["A.", ".A"])))
        self.assertEqual(self.lib.piece(key).size, (2, 2))

    def test_magenta_background(self):
        soft = picture(back=(255, 0, 255, 255)).resize((160, 160), Image.LANCZOS)
        out = decode(outra.unkey(encode(soft)))
        self.assertEqual(out.getpixel((2, 2))[3], 0)
        self.assertEqual(out.getpixel((80, 80)), (90, 60, 200, 255))
        pinks = [p for p in out.getdata() if p[3] > 30 and min(p[0], p[2]) - p[1] > 160]
        self.assertEqual(pinks, [])
        # Fundo branco, fundo já transparente e roupa rosa não mudam.
        for im in (picture(back=(255, 255, 255, 255)), picture(), picture(color=(255, 0, 255, 255))):
            raw = encode(im)
            self.assertIs(outra.unkey(raw), raw)
        code = self.ask()
        intake(self.lib, code).write_bytes(encode(soft))
        self.assertEqual(decode(handed(self.lib, code)).getpixel((0, 0))[3], 0)
        self.assertIsNone(remendo.waiting(self.lib, code))


if __name__ == "__main__":
    unittest.main()

"""Ataques contra o Studio: pacotes hostis, MCP com lixo, vazamento entre projetos e conexões escondidas."""

import io
import json
from pathlib import Path
import random
import re
import socket
import tempfile
import time
import unittest
from unittest import mock
import zipfile

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget

from savepoint import ponte, resources, studio
from savepoint.atelie import letras
from savepoint.atelie.arte import Piece, encode
from savepoint.biblioteca.memoria import Library
from savepoint.ia.direcao import enqueue, grant

RED = encode(Image.new("RGBA", (8, 8), "red"))


def card(title="Arte", state="Aprovado", notes=""):
    return dict(title=title, category="Arte", notes=notes, state=state)


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.lib = Library(self.root / "a")
        self.addCleanup(self.lib.db.close)

    def rows(self):
        return [self.lib.db.execute("SELECT count(*) FROM " + t).fetchone()[0] for t in ("projects", "cards", "pieces")]


class Bundles(Base):
    def bundle(self, meta, files=()):
        path = self.root / "ataque.sps"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("project.json", json.dumps(meta))
            for name, raw in files:
                z.writestr(name, raw)
        return path

    def refused(self, meta, files=()):
        before = self.rows()
        with self.assertRaises(Exception):
            self.lib.restore(self.bundle(meta, files))
        self.assertEqual(self.rows(), before, "sobrou lixo de um pacote recusado")

    def test_names_never_leave_the_library(self):
        meta = dict(version=2, name="../../fora", style="", cards=[dict(card(), image=True)])
        self.lib.restore(self.bundle(meta, [("images/0.png", RED), ("../../fora.txt", b"x"), ("C:/fora.txt", b"x")]))
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["a", "ataque.sps"])
        self.assertFalse(list(self.root.rglob("fora*")))

    def test_broken_values(self):
        good = dict(version=2, name="x", style="", cards=[])
        for change in (
            dict(version=99), dict(name="x" * 101), dict(name=5), dict(style=None), dict(cards={}),
            dict(cards=[None]), dict(cards=["x"]), dict(cards=[dict(card(state="Admin"), image=False)]),
            dict(cards=[dict(card(), image=True)]), dict(sets=5), dict(sets=[dict(name="a", rules="", refs=[7])]),
        ):
            with self.subTest(change=change):
                self.refused({**good, **change})

    def test_false_image(self):
        meta = dict(version=2, name="x", style="", cards=[dict(card(), image=True)])
        for raw in (b"MZ" + b"\0" * 400, b"<svg onload='x'/>", b"GIF89a" + b"\0" * 40):
            self.refused(meta, [("images/0.png", raw)])

    def test_image_bomb_stops_early(self):
        bomb = encode(Image.new("RGBA", (4800, 4800)))
        self.assertLess(len(bomb), 200_000)
        meta = dict(version=2, name="x", style="", cards=[dict(card(), image=True)] * 3)
        with mock.patch("savepoint.biblioteca.memoria.MAX_IMPORT", 30_000_000):
            start = time.monotonic()
            self.refused(meta, [(f"images/{i}.png", bomb) for i in range(3)])
            self.assertLess(time.monotonic() - start, 30)
        header = bytearray(encode(Image.new("RGBA", (9, 9))))
        header[16:24] = (60000).to_bytes(4, "big") * 2
        self.refused(dict(meta, cards=meta["cards"][:1]), [("images/0.png", bytes(header))])

    def test_sql_text_stays_text(self):
        evil = "'); DROP TABLE cards;--"
        key = self.lib.create(evil, evil)
        self.lib.add(key, card(evil, notes=evil), RED)
        self.lib.save_set(key, evil, evil, [self.lib.items(key)[0]["id"]])
        self.assertEqual(self.lib.items(key)[0]["title"], evil)
        self.assertEqual(self.lib.sets(key)[0]["name"], evil)

    def test_html_is_never_interpreted(self):
        """Uma dica com <img src=//servidor> faria o Windows entregar a senha cifrada da rede."""
        app = studio.application()
        evil = '<img src="file://servidor/x.png">'
        key = self.lib.create(evil, evil)
        self.lib.add(key, card(evil, notes=evil), RED)
        w = studio.Studio(self.lib)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.load(key)
        w.show()
        app.processEvents()
        for x in w.findChildren(QWidget):
            self.assertNotIn("<img", x.toolTip(), type(x).__name__)
        for x in w.findChildren(QLabel):
            if "<" in x.text():
                self.assertEqual(x.textFormat(), Qt.TextFormat.PlainText)
        w.close()


class Server(Base):
    def call(self, name, **args):
        msg = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=args))
        return ponte.handle(self.lib, msg)["result"]

    def test_unshared_project_is_invisible(self):
        open_, closed = self.lib.create("aberto"), self.lib.create("SEGREDO-P", "SEGREDO-E")
        secret = self.lib.add(closed, card("SEGREDO-T", notes="SEGREDO-N"), RED)
        personal = self.lib.add(0, card("SEGREDO-Q", notes="SEGREDO-M"), RED)
        draft = self.lib.add(open_, card("SEGREDO-R", "Em revisão", "SEGREDO-S"), RED)
        mine = self.lib.add(open_, card("ok"), RED)
        grant(self.lib, open_, True)
        good = dict(assunto="x", titulo="t", descricao="d", chave="k", parte="", versao="v", mudancas="[]",
                    grade='{"paleta":{"A":"#FF0000"},"linhas":["A"],"quadros":[["A"],["A"]]}', operacao="limpar_pontos",
                    modo="pixel", executor="x", pedido="0" * 12, conferido="sim")
        for t in ponte.TOOLS:
            for project in (closed, open_, 0, -1, 9999):
                for key in (secret, personal, draft):
                    args = {}
                    for k, v in t["inputSchema"]["properties"].items():
                        args[k] = good[k] if v["type"] == "string" else {
                            "projeto": project, "ficha": key, "primeira": mine, "segunda": key, "lado": 8,
                            "altura": 8, "cores": 4, "largura": 1,
                        }.get(k, 0)
                    self.assertNotIn("SEGREDO", json.dumps(self.call(t["name"], **args)), (t["name"], project, key))
                    if project != open_:
                        self.assertFalse(self.lib.items(closed)[1:], t["name"])

    def test_revoked_request_closes(self):
        p = self.lib.create("a")
        grant(self.lib, p, True)
        code = enqueue(self.lib, p, "t", "texto", [])
        grant(self.lib, p, False)
        self.assertTrue(self.call("consultar_pedido", pedido=code)["isError"])
        self.assertTrue(self.call("entregar_arte", pedido="../../x")["isError"])

    def test_garbage(self):
        """Quatro mil chamadas tortas: nenhuma derruba o servidor nem mostra o caminho do código."""
        p = self.lib.create("a")
        self.lib.add(p, card(), RED)
        grant(self.lib, p, True)
        before = self.lib.items(p)[-1]
        rnd = random.Random(7)
        junk = ["", "'", "../..", "\0", "💥" * 50, "A" * 5000, "{}", "[]", '{"paleta":{},"linhas":[]}', "null", "[[1,2,3]]",
                '{"paleta":{"A":"#FF0000"},"linhas":["' + "A" * 9000 + '"]}', '{"paleta":{"A":1},"quadros":[[1]]}',
                -1, 0, 1, 2, 8, 2**31, 2**70, -(2**70), None, True, 1.5, [], {}]
        for _ in range(4000):
            t = rnd.choice(ponte.TOOLS)
            if t["name"] in ("preparar_arte", "montar_animacao"):
                continue
            args = {k: rnd.choice(junk) for k in t["inputSchema"]["properties"] if rnd.random() > 0.05}
            if "projeto" in args and rnd.random() > 0.3:
                args["projeto"] = p
            out = json.dumps(self.call(t["name"], **args), ensure_ascii=False)
            self.assertNotIn("Traceback", out)
            self.assertNotIn(".py", out)
        self.assertEqual(self.lib.items(p)[-1], before, "a arte original mudou")
        for msg in ({"id": 1}, {"id": 1, "method": 5}, {"id": 1, "method": "tools/call"}):
            try:
                ponte.handle(self.lib, msg)
            except Exception:
                pass  # O laço principal responde "Solicitação inválida" e segue.

    def test_letters_limits(self):
        for bad in ("", "oi", "{", '{"a":' * 5000, '{"paleta":{"A":"#FF0000"},"linhas":["AB"]}',
                    '{"paleta":{"AA":"#FF0000"},"linhas":["A"]}', '{"paleta":{"A":"url(x)"},"linhas":["A"]}',
                    '{"paleta":{"A":"#FF0000"},"linhas":["A","AA"]}', '{"paleta":{"A":"#FF0000"},"linhas":[".."]}',
                    '{"paleta":{"A":"#FF0000"},"ms":-5,"linhas":["A"]}', "x" * 2_000_000):
            with self.subTest(bad=bad[:40]), self.assertRaises(ValueError):
                letras.parse(bad)


class Privacy(Base):
    def test_export_has_only_the_project(self):
        a, b = self.lib.create("Um", "estilo um"), self.lib.create("SEGREDO-B", "SEGREDO-B")
        self.lib.add(a, card("dentro"), RED)
        self.lib.save_piece(a, card("camadas"), Piece(Image.new("RGBA", (8, 8), "blue")))
        self.lib.add(b, card("SEGREDO-B", notes="SEGREDO-B"), RED)
        self.lib.add(0, card("SEGREDO-0", notes="SEGREDO-0"), RED)
        path = self.root / "x.sps"
        for approved in (False, True):
            self.lib.export(a, path, approved)

            def scan(raw):
                self.assertNotIn(b"SEGREDO", raw)
                self.assertNotIn(str(Path.home()).encode(), raw)
                if raw[:2] == b"PK":
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        for n in z.namelist():
                            scan(z.read(n))

            scan(path.read_bytes())

    def test_photo_location_is_removed(self):
        im = Image.new("RGB", (9, 9), "red")
        info = im.getexif()
        info[270] = "SEGREDO-GPS"
        raw = io.BytesIO()
        im.save(raw, "JPEG", exif=info)
        self.assertIn(b"SEGREDO", raw.getvalue())
        key = self.lib.add(0, card(), raw.getvalue())
        self.assertNotIn(b"SEGREDO", self.lib.original(key))

    def test_no_hidden_connection(self):
        """Abrir, navegar e fechar não pode falar com a internet nem abrir porta."""
        app = studio.application()
        with mock.patch.object(socket.socket, "connect", side_effect=AssertionError("conexão")), mock.patch.object(
            socket.socket, "bind", side_effect=AssertionError("porta")
        ):
            w = studio.Studio(self.lib)
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            w.show()
            w.load(self.lib.create("x"))
            app.processEvents()
            w.close()

    def test_guide_to_share_has_no_path(self):
        text = resources.agent_guide(False)
        self.assertIn("CAMINHO", text)
        self.assertNotIn(Path.home().name.casefold(), text.casefold())

    def test_repository_has_no_secret_or_user_path(self):
        root = resources.ROOT
        keys = re.compile(rb"sk-[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{24,}|-----BEGIN [A-Z ]*PRIVATE KEY")
        user = re.compile(rb"(?i)[\\/]Users[\\/]" + re.escape(Path.home().name.encode()) + rb"[\\/]")
        for folder in ("savepoint", "assets", "docs", "scripts", "tests"):
            for p in (root / folder).rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts:
                    raw = p.read_bytes()
                    self.assertIsNone(keys.search(raw), p)
                    self.assertIsNone(user.search(raw), p)


if __name__ == "__main__":
    unittest.main()

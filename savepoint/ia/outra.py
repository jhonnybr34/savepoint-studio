"""Qualquer IA serve: a escolha da pessoa e o caminho para quem não ligou nenhuma ao Studio."""

import io
import json
from pathlib import Path
import shutil
import tomllib

import cv2
import numpy as np
from PIL import Image

from savepoint.ia.direcao import deliver, deliver_grid, request_image, request_info, request_letters, request_sheet, sheet_image

# Quem recebe o pedido. A primeira de cada lista é a que saiu melhor nos testes.
# Outra IA tem dois jeitos: outra (automático, ligada ao Studio) e chat (manual, copiar e colar).
PAINT = {
    "codex": "GPT, pelo Codex • melhor nos testes",
    "outra": "Outra IA",
    "chat": "Outra IA",
    "api": "API da OpenAI • cobrada por imagem",
}
WRITE = {
    "claude": "Claude • melhor nos testes",
    "codex": "GPT, pelo Codex",
    "outra": "Outra IA",
    "chat": "Outra IA",
}
MODES = {
    "auto": "Automático: a IA lê o pedido e devolve a arte",
    "manual": "Manual: você copia o texto e traz a arte",
}
NAME = "save-point-studio"
NAMES = {"codex": "GPT", "claude": "Claude", "outra": "sua IA"}
# Nome que cada programa diz ao se ligar, para saber quem já conversou com o Studio.
CALLED = {"codex": ("codex", "openai", "chatgpt"), "claude": ("claude",)}
KEY = (255, 0, 255)
CLEAR = (
    "Fundo: se o seu gerador não faz transparência de verdade, use um fundo liso, todo na cor magenta #FF00FF. "
    "Não desenhe xadrez. O Studio tira o magenta."
)


def load(path):
    try:
        data = json.loads(path.read_text("utf8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def who(lib, kind):
    """IA preferida para imagem ou letras neste computador, e se é no jeito manual."""
    options = PAINT if kind == "imagem" else WRITE
    data = load(lib.root / "ia.json")
    app = data.get(kind)
    app = app if app in options and app != "chat" else next(iter(options))
    return app, app != "api" and bool(data.get(kind + "-manual", app == "outra"))


def choice(lib, kind):
    app, manual = who(lib, kind)
    return "chat" if manual else app


def remember(lib, kind, app, manual=False):
    path = lib.root / "ia.json"
    path.write_text(json.dumps(load(path) | {kind: app, kind + "-manual": manual}), "utf8")


def met(lib, name):
    """A ligação anota quem se apresentou, para a tela saber que deu certo."""
    name = str(name or "").lower()[:60]
    app = next((a for a, words in CALLED.items() if any(w in name for w in words)), "outra")
    path = lib.root / "ligadas.json"
    if name and app not in load(path):
        path.write_text(json.dumps(load(path) | {app: True}), "utf8")


def config(app, home=None):
    """Arquivo em que o GPT (Codex) ou o Claude guarda as ligações."""
    home = home or Path.home()
    return home / ".codex" / "config.toml" if app == "codex" else home / ".claude.json"


def entry(app, home=None):
    """Programa registrado para o Studio na configuração da IA, ou None."""
    path = config(app, home)
    try:
        if app == "codex":
            rows = tomllib.loads(path.read_text("utf-8-sig")).get("mcp_servers")
        else:
            rows = json.loads(path.read_text("utf-8-sig")).get("mcpServers")
        return str(rows[NAME].get("command") or "")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def linked(lib, app, home=None):
    """Se esta IA já está ligada neste computador."""
    if app != "outra":
        command = entry(app, home)
        if command is not None:
            # A pasta do programa mudou de lugar: a ligação antiga não abre mais.
            return not Path(command).is_absolute() or Path(command).exists()
        if app == "codex" and config(app, home).exists():
            return False
    return app in load(lib.root / "ligadas.json")


def installed(app, home=None):
    """O programa já foi aberto alguma vez neste computador."""
    path = config(app, home)
    return path.parent.exists() if app == "codex" else path.exists()


def link(app, server, home=None, args=(), env=None):
    """Acrescenta só a entrada do Studio, guarda uma cópia do arquivo e não toca no resto."""
    path, server = config(app, home), Path(server)
    if not server.exists():
        raise ValueError("Não achei o programa da ligação. Baixe o Studio de novo.")
    if not installed(app, home):
        raise ValueError("Não achei esse aplicativo neste computador. Instale, abra uma vez e tente de novo.")
    before = path.read_bytes() if path.exists() else b""
    try:
        said = before.decode("utf-8-sig")
        if app == "codex":
            data = tomllib.loads(said)
            if NAME in (data.get("mcp_servers") or {}):
                if list(data["mcp_servers"][NAME].get("args") or []) != list(args):
                    raise ValueError
                old = json.dumps(entry(app, home), ensure_ascii=False)
                raw = entry(app, home)
                spot = next((q for q in (old, "'" + raw + "'") if said.count(q) == 1), None)
                if spot is None:
                    raise ValueError
                new = said.replace(spot, json.dumps(str(server), ensure_ascii=False))
            else:
                more = f"args = {json.dumps(list(args))}\n" if args else ""
                if env:
                    more += f"\n[mcp_servers.{NAME}.env]\n" + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n" for k, v in env.items())
                end = "\r\n" if "\r\n" in said else "\n"
                new = said + ("" if not said or said.endswith("\n") else end) + end + f"[mcp_servers.{NAME}]{end}command = {json.dumps(str(server), ensure_ascii=False)}{end}" + more.replace("\n", end)
            good = tomllib.loads(new)["mcp_servers"].pop(NAME)["command"] == str(server)
        else:
            data = json.loads(said)
            data.setdefault("mcpServers", {})[NAME] = dict(type="stdio", command=str(server), args=list(args)) | (dict(env=env) if env else {})
            new = json.dumps(data, ensure_ascii=False, indent=2)
            good = True
    except (ValueError, KeyError, TypeError, AttributeError):
        good = False
    if not good:
        raise ValueError("A configuração dessa IA está num formato que não reconheci, então não mexi nela. Use Copiar o guia.")
    if before:
        path.with_name(path.name + ".antes-do-studio").write_bytes(before)
    fresh = path.with_name(path.name + ".studio")
    fresh.write_bytes(new.encode("utf8"))
    # A própria IA pode ter salvo no meio do caminho: aí vale o arquivo dela.
    if (path.read_bytes() if path.exists() else b"") != before:
        fresh.unlink()
        raise ValueError("A IA salvou a configuração neste instante. Tente de novo.")
    fresh.replace(path)


def guide_for(app):
    """Texto que a pessoa só cola e envia: diz o que fazer e traz o guia junto."""
    from savepoint import resources

    part = {"codex": " Você é o Codex: use a parte do Codex.", "claude": " Você é o Claude: use a parte do Claude Code."}.get(app, "")
    return (
        "Ligue o Save Point Studio a você neste computador, seguindo o guia abaixo." + part
        + " Mostre o que vai mudar antes de mudar. No fim, diga se preciso abrir uma conversa nova.\n\n"
        + resources.agent_guide()
    )


def connect(parent, lib):
    """Ligar a sua IA: situação e passos de cada uma, e o jeito manual para quem não quer ligar nada."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialog, QVBoxLayout

    from savepoint import resources
    from savepoint.widgets import btn, line, text

    d = QDialog(parent)
    d.setWindowTitle("Ligar a sua IA")
    d.setFixedWidth(580)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(22, 20, 22, 18)
    lay.setSpacing(7)
    lay.addWidget(text("Ligue uma vez e pronto: a IA lê o pedido no Studio e devolve a arte aqui sozinha.", "muted", True))
    lay.addSpacing(8)
    d.state, d.copy, d.go = {}, {}, {}
    d.said = text("", "", True)

    def take(app):
        QApplication.clipboard().setText(guide_for(app))
        d.said.setText("Guia copiado. Cole numa conversa nova da sua IA e envie: ela mesma faz a ligação.")

    def join(app):
        try:
            command, args, env = resources.server()
            link(app, command, None, args, env)
            name = "Codex" if app == "codex" else "Claude"
            d.said.setText(f"Pronto. Feche e abra o {name} para valer. Guardei uma cópia da configuração dele ao lado do arquivo.")
        except (OSError, ValueError) as e:
            d.said.setText(str(e) if isinstance(e, ValueError) else "O Windows não deixou gravar. Use Copiar o guia.")
        look()

    rows = [
        ("codex", "GPT • o melhor nos testes para imagem", "Funciona pelo aplicativo Codex, da OpenAI, com a sua conta do ChatGPT. O site do ChatGPT não se liga: nele, use o manual."),
        ("claude", "Claude • o melhor nos testes para letras e código", "Funciona pelo Claude Code, no aplicativo do Claude ou no terminal. Ele não gera imagem: use para pixel art por letras."),
        ("outra", "Outra IA", "Serve qualquer programa de IA que aceite MCP. Cole o guia no chat dele e envie: ele mesmo se liga ao Studio."),
    ]
    for app, title, why in rows:
        d.state[app] = text("", "muted")
        lay.addLayout(line(text(title, "section"), None, d.state[app]))
        lay.addWidget(text(why, "muted", True))
        d.copy[app] = btn("Copiar o guia", lambda *_, a=app: take(a))
        d.copy[app].setToolTip("A IA lê o guia e faz a ligação por você")
        if app != "outra":
            d.go[app] = btn("Ligar o " + NAMES[app], lambda *_, a=app: join(a), "primary")
        lay.addLayout(line(*[b for b in (d.go.get(app), d.copy[app]) if b], None))
        lay.addSpacing(8)
    lay.addWidget(text("Sem ligar nada", "section"))
    lay.addWidget(text("Na hora de pedir, escolha Manual em Quem vai fazer. O Studio copia o texto, você cola em qualquer chat e traz a arte pronta.", "muted", True))
    lay.addSpacing(4)
    lay.addWidget(d.said)
    lay.addLayout(line(None, btn("Fechar", d.accept)))

    def look():
        for app, state in d.state.items():
            on = linked(lib, app)
            have = app == "outra" or installed(app)
            state.setText("✓ Ligada" if on and app == "outra" else "✓ Ligado" if on else "" if app == "outra" else "Ainda não ligado" if have else "Não achei neste computador")
            state.setStyleSheet("color:#8fd3b2" if on else "")
            if app in d.go:
                d.go[app].setVisible(have and not on)
            d.copy[app].setVisible(not on)

    d.timer = QTimer(d, interval=2000)
    d.timer.timeout.connect(look)
    d.timer.start()
    look()
    d.exec()
    d.deleteLater()


def ready(parent, lib, app):
    """Antes de mandar: sem ligação, explica e deixa escolher. Devolve a IA, chat para o manual, ou None."""
    from PySide6.QtWidgets import QMessageBox

    while not linked(lib, app):
        box = QMessageBox(parent)
        box.setWindowTitle("Falta ligar a IA")
        box.setText(
            ("O " if app != "outra" else "A ") + NAMES[app] + " ainda não está ligad" + ("a" if app == "outra" else "o") + " ao Studio neste computador."
            "\n\nLigando uma vez, a arte volta sozinha. Sem ligar, você copia o texto e traz a arte. O pedido já está guardado."
        )
        link = box.addButton("Ligar agora", QMessageBox.ButtonRole.AcceptRole)
        manual = box.addButton("Fazer no manual", QMessageBox.ButtonRole.ActionRole)
        sure = box.addButton("Já liguei, mandar", QMessageBox.ButtonRole.ActionRole)
        later = box.addButton("Depois", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(link)
        box.exec()
        said = box.clickedButton()
        if said is link:
            connect(parent, lib)
        elif said is sure:
            return app
        else:
            return "chat" if said is manual else None
    return app


def unkey(raw):
    """Tira o fundo magenta combinado no pedido. Imagem com outro fundo volta igual, byte por byte."""
    from savepoint.atelie.arte import decode, encode

    im = decode(raw)
    px = np.asarray(im).astype(np.int16)
    if px[..., 3].min() < 255:
        return raw
    edge = np.concatenate([px[0], px[-1], px[:, 0], px[:, -1]])[:, :3]
    if (np.abs(edge - KEY).max(1) < 70).mean() < 0.9:
        return raw
    rgb = px[..., :3]
    # O quanto cada pixel puxa para o magenta. A borda misturada vira meio transparente e perde o rosa.
    pull = np.clip(np.minimum(rgb[..., 0], rgb[..., 2]) - rgb[..., 1], 0, 255)
    solid = np.abs(rgb - KEY).max(2) < 70
    near = cv2.dilate(solid.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    cover = np.where(solid, 0.0, np.where(near & (pull > 40), 1 - pull / 255, 1.0))
    safe = np.maximum(cover, 0.05)[..., None]
    own = np.where(cover[..., None] < 1, (rgb - (1 - cover[..., None]) * np.array(KEY)) / safe, rgb)
    out = np.dstack([np.clip(own, 0, 255), cover * 255]).round().astype(np.uint8)
    out[out[..., 3] == 0] = 0
    return encode(Image.fromarray(out, "RGBA"))


def pictures(lib, code):
    """Imagens do pedido, na ordem em que o texto fala delas."""
    from savepoint.atelie import remendo

    req = request_info(lib, code)
    sheet = request_sheet(lib, code)
    out = [
        sheet_image(lib, key) if sheet and key == sheet["card"] else request_image(lib, req, key)["png"]
        for key in json.loads(req["refs"])
    ]
    for sql in (
        "SELECT guide FROM sequence_frames JOIN sequences ON plan=sequences.id WHERE request=?",
        "SELECT pose FROM clean_frames WHERE request=?",
    ):
        row = lib.db.execute(sql, (code,)).fetchone()
        if row and row[0]:
            out.append(row[0])
    if fix := remendo.waiting(lib, code):
        out += [fix[k] for k in ("board", "guide", "whole")]
    return out


def folder(lib, code):
    return lib.root / "Entrada" / (code + "-imagens")


def pack(lib, code):
    """Texto para colar e pasta com as imagens numeradas, para um chat que não enxerga o Studio."""
    images = pictures(lib, code)
    place = folder(lib, code)
    shutil.rmtree(place, ignore_errors=True)
    if images:
        place.mkdir(parents=True)
        for n, raw in enumerate(images, 1):
            with Image.open(io.BytesIO(raw)) as im:
                im.save(place / f"{n}.png")
    text = request_info(lib, code)["prompt"]
    if images:
        text += f"\n\nAs {len(images)} imagens anexadas estão nesta ordem: 1.png a {len(images)}.png." if len(images) > 1 else "\n\nA imagem anexada é a do pedido."
    if not request_letters(lib, code):
        text += "\n\n" + CLEAR + " Devolva uma imagem só."
    return text, place if images else None


def bring(lib, code, raw=None, letters=None):
    """Recebe a arte de um chat e encerra o pedido, do mesmo jeito que a entrega pela ligação."""
    if letters is not None:
        key = deliver_grid(lib, code, letters)[0]
    else:
        from savepoint.atelie import remendo

        key = deliver(lib, code, raw if remendo.waiting(lib, code) else unkey(raw))
    shutil.rmtree(folder(lib, code), ignore_errors=True)
    return key


def waiting(lib, scope, letters=False):
    """Pedidos abertos deste projeto que ainda esperam a arte, do mais novo para o mais velho."""
    rows = lib.db.execute("SELECT id,title FROM requests WHERE project=? ORDER BY created DESC,rowid DESC", (scope,)).fetchall()
    return [(r["id"], r["title"]) for r in rows if bool(request_letters(lib, r["id"])) == letters]


def match(parent, lib, scope, letters=False):
    """Arte chegando com pedido aberto: pergunta de qual ela é. Devolve o código, vazio para arte nova ou None se desistiu."""
    from savepoint.widgets import combo, form, text

    rows = waiting(lib, scope, letters)
    if not rows:
        return ""
    pick = combo([title for _, title in rows] + ["Nenhum, é uma arte nova"])
    why = "Há pedido esperando a arte neste projeto. Ligando os dois, o pedido se resolve e a arte já entra no lugar certo."
    if not form(parent, "De qual pedido é esta arte?", [(None, text(why, "muted", True)), ("Pedido", pick)]):
        return None
    return rows[pick.currentIndex()][0] if pick.currentIndex() < len(rows) else ""


def by_hand(parent, lib, code):
    """Três passos: copiar o texto, levar as imagens e trazer a arte. Devolve a ficha criada ou None."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QVBoxLayout

    from savepoint.biblioteca.memoria import MAX_IMAGE
    from savepoint.widgets import btn, line, text, warn

    said, place = pack(lib, code)
    letters = request_letters(lib, code)
    d = QDialog(parent)
    d.setWindowTitle("Levar para outra IA")
    d.setMinimumWidth(500)
    d.key = None
    lay = QVBoxLayout(d)
    lay.setContentsMargins(22, 20, 22, 18)
    lay.setSpacing(10)
    copy = lambda: QApplication.clipboard().setText(said)

    def finish(**data):
        try:
            d.key = bring(lib, code, **data)
        except Exception as e:
            return warn(d, e)
        d.accept()

    def file():
        name = QFileDialog.getOpenFileName(d, "Escolha a imagem que a IA fez", "", "Imagem (*.png *.webp *.jpg *.jpeg)")[0]
        if name and Path(name).stat().st_size > MAX_IMAGE:
            return warn(d, "O limite é 32 MB.")
        if name:
            finish(raw=Path(name).read_bytes())

    steps = [("Cole o texto no chat", "Ele já está copiado. Serve qualquer IA.", btn("Copiar de novo", copy))]
    if place:
        steps.append(("Anexe as imagens", "Leve todas, na ordem dos números.", btn("Abrir a pasta", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(place))))))
    steps.append(
        ("Copie a resposta e volte aqui", "A IA responde com letras. Copie tudo.", btn("Colar a resposta", lambda: finish(letters=QApplication.clipboard().text()), "primary"))
        if letters
        else ("Baixe a imagem e traga", "O Studio separa os quadros e põe em Para revisar.", btn("Trazer a imagem", file, "primary"))
    )
    for n, (title, why, b) in enumerate(steps, 1):
        lay.addWidget(text(f"{n}. {title}", "section"))
        lay.addWidget(text(why, "muted", True))
        lay.addLayout(line(b, None))
        lay.addSpacing(6)
    lay.addWidget(text("Pode fechar e voltar depois: o pedido fica em Aguardando IA.", "muted", True))
    lay.addLayout(line(None, btn("Fechar", d.reject)))
    copy()
    d.exec()
    d.deleteLater()
    return d.key

"""Registro de erros só neste computador. Guarda o que falhou e onde, sem pedidos, artes nem nome de usuário."""

import faulthandler
from pathlib import Path
import platform
import sys
import threading
import time
import traceback

from savepoint.versao import VERSION

NAME, CRASH = "registro.txt", "travamento.txt"
MOST = 400_000
state = {"root": None, "who": "", "crash": None}
lock = threading.Lock()


def clean(s):
    """O artista pode mandar este arquivo para alguém: a pasta pessoal não vai junto."""
    home = str(Path.home())
    for way in (home, home.replace("\\", "/"), home.replace("\\", "\\\\")):
        s = s.replace(way, "~")
    return s


def path(root=None):
    return Path(root or state["root"]) / NAME


def note(kind, said="", error=None):
    """Anota sem nunca atrapalhar o programa. Antes de start, não grava nada."""
    if state["root"] is None:
        return
    try:
        body = str(said)[:1500]
        if error is not None:
            if isinstance(error, ValueError) and type(error) is ValueError:
                # Aviso previsto pelo programa: basta a frase.
                body = (body + "\n" if body else "") + str(error)[:1500]
            else:
                body = (body + "\n" if body else "") + "".join(traceback.format_exception(error))[-6000:].rstrip()
        text = f"[{time.strftime('%d/%m/%Y %H:%M:%S')}] {state['who']} {VERSION} • {kind}\n"
        text += "".join("    " + line + "\n" for line in clean(body).splitlines())
        with lock:
            file = path()
            if file.exists() and file.stat().st_size > MOST:
                tail = file.read_bytes()[-MOST // 2 :].decode("utf8", "ignore")
                file.write_text(tail[tail.find("\n[") + 1 :], "utf8")
            with file.open("a", encoding="utf8") as out:
                out.write(text)
    except Exception:
        pass


def start(root, who):
    """Liga o registro. O travamento da vez anterior entra agora, porque na hora não dava para escrever aqui."""
    state.update(root=Path(root), who=who)
    try:
        if who == "Studio":
            old = Path(root) / CRASH
            if old.exists() and old.stat().st_size:
                note("travamento na vez anterior", old.read_text("utf8", "replace")[-6000:])
            state["crash"] = old.open("w", encoding="utf8")
            faulthandler.enable(state["crash"])
    except OSError as e:
        note("não deu para vigiar travamentos", error=e)
    threading.excepthook = lambda a: note("erro em segundo plano", error=a.exc_value)
    note("aberto", f"Windows {platform.version()} • {'programa pronto' if getattr(sys, 'frozen', False) else 'pelo código'}")


def stop():
    note("fechado")
    if state["crash"]:
        faulthandler.disable()
        state["crash"].close()
    state.update(root=None, crash=None)


def unfinished(root):
    """Marcas de janelas que sumiram sem fechar: o programa caiu, travou ou foi encerrado à força."""
    count = 0
    for mark in (Path(root) / "abertos").glob("*.txt"):
        try:
            mark.unlink()
            count += 1
        except OSError:
            pass  # Ainda está aberta.
    if count:
        note("a vez anterior não fechou normalmente", "O programa caiu, travou ou foi encerrado à força.")
    return count


def show(root):
    """Abre a pasta com o arquivo já marcado, pronto para enviar."""
    import subprocess

    file = path(root)
    if not file.exists():
        file.write_text("Nenhum erro anotado até agora.\n", "utf8")
    subprocess.Popen(f'explorer /select,"{file}"')

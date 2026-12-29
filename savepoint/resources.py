"""Arquivos comuns ao código-fonte e aos executáveis do PyInstaller."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent.parent
STYLE = ROOT / "assets" / "tema.qss"
STUDIES = ROOT / "assets" / "estudos.json"
ART = ROOT / "assets" / "estudos"
AGENT = ROOT / "docs" / "GUIA-PARA-IA.md"
HELP = ROOT / "docs" / "LEIA-ME.txt"


def server():
    """Como uma IA abre a ligação: o executável pronto ou, para quem roda pelo código, o Python daqui."""
    exe = Path(sys.executable).with_name("savepoint-mcp.exe")
    if exe.exists():
        return str(exe), [], {}
    return sys.executable, ["-m", "savepoint.ponte"], {"PYTHONPATH": str(ROOT)}


def agent_guide(here=True):
    """Guia com o caminho real do servidor. Sem ele, serve para mandar a outra pessoa."""
    text = AGENT.read_text("utf8")
    command, args, env = server()
    if here and not args:
        text = text.replace("C:\\\\CAMINHO\\\\savepoint-mcp.exe", command.replace("\\", "\\\\"))
        text = text.replace("C:\\CAMINHO\\savepoint-mcp.exe", command)
        text = text.replace("Troque `CAMINHO` pela pasta real. ", "")
    elif here:
        entry = json.dumps(dict(command=command, args=args, env=env), ensure_ascii=False)
        text = "Este Studio roda pelo código, sem executável. No lugar do savepoint-mcp.exe, use esta entrada:\n" + entry + "\n\n" + text
    return text


def theme():
    return STYLE.read_text("utf8").replace("@assets", (ROOT / "assets").as_posix())

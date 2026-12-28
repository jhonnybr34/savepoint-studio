"""Arquivos comuns ao código-fonte e aos executáveis do PyInstaller."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
STYLE = ROOT / "assets" / "tema.qss"
STUDIES = ROOT / "assets" / "estudos.json"
ART = ROOT / "assets" / "estudos"
AGENT = ROOT / "docs" / "GUIA-PARA-IA.md"
HELP = ROOT / "docs" / "LEIA-ME.txt"


def agent_guide(here=True):
    """Guia com o caminho real do servidor. Sem ele, serve para mandar a outra pessoa."""
    text = AGENT.read_text("utf8")
    server = Path(sys.executable).with_name("savepoint-mcp.exe")
    if here and server.exists():
        text = text.replace("C:\\\\CAMINHO\\\\savepoint-mcp.exe", str(server).replace("\\", "\\\\"))
        text = text.replace("C:\\CAMINHO\\savepoint-mcp.exe", str(server))
        text = text.replace("Troque `CAMINHO` pela pasta real. ", "")
    return text


def theme():
    return STYLE.read_text("utf8").replace("@assets", (ROOT / "assets").as_posix())

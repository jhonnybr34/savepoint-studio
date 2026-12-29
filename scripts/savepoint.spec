"""Empacota os dois pontos de entrada com os mesmos recursos do código-fonte."""
from pathlib import Path
import sys

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)

root = Path(SPECPATH).resolve().parent
assets = root / "assets"
sys.path.insert(0, str(root))
from savepoint.versao import VERSION
data = [
    (str(assets / "estudos.json"), "assets"),
    (str(assets / "tema.qss"), "assets"),
    (str(assets / "seta.svg"), "assets"),
    (str(assets / "marca.svg"), "assets"),
    (str(assets / "estudos"), "assets/estudos"),
    (str(root / "docs" / "GUIA-PARA-IA.md"), "docs"),
    (str(root / "docs" / "LEIA-ME.txt"), "docs"),
    (str(assets / "boneco"), "assets/boneco"),
    (str(assets / "ferramentas"), "assets/ferramentas"),
]
options = dict(pathex=[str(root)], hiddenimports=[], noarchive=False,
               excludes=["tkinter", "matplotlib", "scipy", "torch", "IPython", "pytest", "onnxruntime"])
a = Analysis([str(root / "savepoint" / "studio.py")],
             binaries=[], datas=data, **options)
server = Analysis([str(root / "savepoint" / "ponte.py")], binaries=[], datas=[], **options)


def about(name, text):
    """Nome e descrição que o Windows mostra nas propriedades e ao passar o mouse."""
    numbers = tuple(int(n) for n in VERSION.split(".")) + (0,)
    words = dict(FileDescription=text, FileVersion=VERSION, ProductName="Save Point Studio", ProductVersion=VERSION,
                 InternalName=name, OriginalFilename=name + ".exe")
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([StringTable("041604B0", [StringStruct(k, v) for k, v in words.items()])]),
              VarFileInfo([VarStruct("Translation", [0x0416, 1200])])])


gui = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True,
          name="Save Point Studio", strip=False, upx=False, console=False,
          icon=[str(assets / "app.ico")], version=about("Save Point Studio", "Save Point Studio"))
cli = EXE(PYZ(server.pure), server.scripts, [], exclude_binaries=True,
          name="savepoint-mcp", strip=False, upx=False, console=True,
          icon=[str(assets / "ligacao.ico")], version=about("savepoint-mcp", "Ligação com a IA. Não precisa abrir"))
coll = COLLECT(gui, cli, a.binaries, a.datas, server.binaries, server.datas,
               strip=False, upx=False, name="Save Point Studio")

"""Empacota os dois pontos de entrada com os mesmos recursos do código-fonte."""
from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs

root = Path(SPECPATH).resolve().parent
assets = root / "assets"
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
               excludes=["tkinter", "matplotlib", "scipy", "torch", "IPython", "pytest"])
a = Analysis([str(root / "savepoint" / "studio.py")],
             binaries=collect_dynamic_libs("onnxruntime"), datas=data, **options)
server = Analysis([str(root / "savepoint" / "ponte.py")], binaries=[], datas=[], **options)
icon = [str(assets / "app.ico")]
gui = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True,
          name="Save Point Studio", strip=False, upx=False, console=False, icon=icon)
cli = EXE(PYZ(server.pure), server.scripts, [], exclude_binaries=True,
          name="savepoint-mcp", strip=False, upx=False, console=True, icon=icon)
coll = COLLECT(gui, cli, a.binaries, a.datas, server.binaries, server.datas,
               strip=False, upx=False, name="Save Point Studio")

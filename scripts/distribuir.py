"""Prepara o ZIP da compilação local já verificada, sem consultar o perfil de arte."""

from hashlib import sha256
import json
import os
from pathlib import Path
from importlib.metadata import distribution
import shutil
import sys
import zipfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path(os.environ.get("SPS_DIST", ROOT / "dist")) / "Save Point Studio"
OUTPUT = ROOT / "releases" / "1.0.0" / "Save Point Studio 1.0.0 - Windows.zip"


def data(package, pattern):
    pkg = distribution(package)
    return [
        Path(pkg.locate_file(p))
        for p in pkg.files
        if str(p).lower().endswith(pattern.casefold())
    ]


def notices():
    target = PROJECT / "licenses"
    target.mkdir(exist_ok=True)
    for name in ("LGPL-3.0-only", "GPL-3.0-only"):
        txt = name + ".txt"
        old = ROOT / "dist" / "Save Point Studio" / "licenses" / txt
        if old.is_file():
            shutil.copy2(old, target / txt)
        elif not (target / txt).exists():
            url = (
                "https://raw.githubusercontent.com/spdx/license-list-data/main/text/"
                + txt
            )
            with urllib.request.urlopen(url, timeout=20) as req:
                (target / txt).write_bytes(req.read())
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    for package, suffix, out in [
        ("opencv-python-headless", "cv2/license.txt", "OpenCV.txt"),
        (
            "opencv-python-headless",
            "cv2/license-3rd-party.txt",
            "OpenCV-thirdparty.txt",
        ),
        ("Pillow", "/licenses/license", "Pillow.txt"),
        ("onnxruntime", "onnxruntime/license", "onnxruntime.txt"),
        (
            "onnxruntime",
            "onnxruntime/thirdpartynotices.txt",
            "onnxruntime-thirdparty.txt",
        ),
        ("numpy", ".dist-info/licenses/license.txt", "NumPy.txt"),
        ("flatbuffers", ".dist-info/licenses/license", "flatbuffers.txt"),
        ("protobuf", ".dist-info/license", "protobuf.txt"),
    ]:
        entries = data(package, suffix)
        if not entries:
            raise RuntimeError("Falta o aviso de " + package)
        shutil.copy2(entries[0], target / out)


def pack():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    (ROOT / "build").mkdir(exist_ok=True)
    for name in ("Save Point Studio.exe", "savepoint-mcp.exe"):
        if not (PROJECT / name).is_file():
            raise FileNotFoundError(name)
    notices()
    shutil.copy2(ROOT / "docs" / "LEIA-ME.txt", PROJECT / "LEIA-ME.txt")
    shutil.copy2(ROOT / "docs" / "GUIA-PARA-IA.md", PROJECT / "GUIA-PARA-IA.md")
    files = sorted(p for p in PROJECT.rglob("*") if p.is_file())
    for p in files:
        if p.is_symlink() or not p.resolve().is_relative_to(PROJECT.resolve()):
            raise ValueError(p)
        if p.suffix.lower() in (
            ".sqlite3",
            ".sqlite",
            ".db",
            ".sps",
            ".onnx",
            ".env",
            ".log",
            ".psd",
            ".af",
            ".aseprite",
        ):
            raise ValueError("Arquivo privado ou modelo fora do pacote: " + p.name)
    tmp = ROOT / "build" / "release.zip"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for file in files:
            z.write(file, file.relative_to(PROJECT.parent))
    with zipfile.ZipFile(tmp) as z:
        if z.testzip() is not None:
            raise ValueError("Arquivo corrompido.")
        guides = json.loads(z.read(PROJECT.name + "/_internal/assets/estudos.json"))
        if len(guides) < 82:
            raise ValueError("Versão da biblioteca diferente da prevista.")
    tmp.replace(OUTPUT)
    print(len(files), "arquivos,", OUTPUT.stat().st_size, "bytes.")
    print("SHA256", sha256(OUTPUT.read_bytes()).hexdigest())


if __name__ == "__main__":
    pack()

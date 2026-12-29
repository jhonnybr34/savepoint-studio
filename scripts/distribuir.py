"""Prepara os arquivos do lançamento a partir da compilação já verificada, sem consultar o perfil de arte.

Saem quatro arquivos em releases/VERSÃO, e todos vão juntos no lançamento do GitHub:
o ZIP para quem baixa pela primeira vez, versao.json e os dois pacotes da atualização automática.
O pacote base tem as bibliotecas, que quase nunca mudam. O pacote programa é pequeno e muda sempre.
"""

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
sys.path.insert(0, str(ROOT))
from savepoint.atualizar import MANIFEST, check, digest  # noqa: E402
from savepoint.versao import VERSION  # noqa: E402

FOLDER = ROOT / "releases" / VERSION
OUTPUT = FOLDER / f"savepoint-studio-{VERSION}-windows.zip"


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


def is_base(name):
    return name.startswith("_internal/") and not name.startswith(("_internal/assets/", "_internal/docs/", "_internal/base_library"))


def updates(files, notes):
    """Dois pacotes e a lista de todos os arquivos, com SHA-256."""
    rows = {p.relative_to(PROJECT).as_posix(): dict(sha256=digest(p), size=p.stat().st_size) for p in files}
    packages = []
    for kind in ("base", "programa"):
        part = {n: e for n, e in sorted(rows.items()) if is_base(n) == (kind == "base")}
        tag = sha256(json.dumps(part).encode()).hexdigest()[:10]
        path = FOLDER / f"{kind}-{tag}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for name in part:
                z.write(PROJECT / name, name)
        packages.append(dict(name=path.name, sha256=digest(path), size=path.stat().st_size, files=part))
    data = check(dict(version=VERSION, notes=notes, packages=packages))
    (FOLDER / MANIFEST).write_text(json.dumps(data, ensure_ascii=False), "utf8")
    shutil.copy2(FOLDER / MANIFEST, PROJECT / MANIFEST)


def news():
    """Novidades desta versão, do CHANGELOG."""
    text = (ROOT / "CHANGELOG.md").read_text("utf8")
    return text.split(f"## {VERSION}", 1)[1].split("\n## ", 1)[0].strip()


def pack():
    shutil.rmtree(FOLDER, ignore_errors=True)
    (PROJECT / MANIFEST).unlink(missing_ok=True)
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
    updates(files, news())
    files.append(PROJECT / MANIFEST)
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
    print(len(files), "arquivos.")
    for path in sorted(FOLDER.iterdir()):
        print(path.name, path.stat().st_size, "bytes, SHA256", digest(path))


if __name__ == "__main__":
    pack()

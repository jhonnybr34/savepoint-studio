"""Atualização do programa pronto (.exe) pelos lançamentos do GitHub.

Cada lançamento traz versao.json, com o SHA-256 de todos os arquivos. O Studio baixa só o pacote que mudou, confere
arquivo por arquivo e troca quando a pessoa fecha o programa. Se alguém editou os arquivos instalados, nada é trocado.
As artes ficam em outra pasta e nunca entram aqui.
"""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
import urllib.request
from urllib.parse import urlsplit
import zipfile

from savepoint.versao import REPO, VERSION

MANIFEST = "versao.json"
STAGE = ".atualizacao"
DAY = 20 * 3600
MOST = 1_500_000_000
stop = False  # Fica ligado quando o programa está fechando, para largar o download.
HOSTS = ("github.com", ".githubusercontent.com")


def home():
    """Pasta do programa pronto, ou None quando ele roda pelo código."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None


def number(version):
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", str(version)):
        raise ValueError("Versão inválida.")
    return tuple(int(n) for n in version.split("."))


def digest(path):
    h = sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def safe_path(name):
    """Só caminhos relativos simples. Um pacote adulterado não pode escrever fora da pasta do programa."""
    parts = str(name).split("/")
    if (
        not name or len(name) > 240 or re.search(r'[\\:*?"<>|\x00-\x1f]', name) or parts[0] == STAGE or name == MANIFEST
        or any(p in ("", ".", "..") or p != p.strip() or p.endswith(".") for p in parts)
    ):
        raise ValueError("Caminho inválido na atualização.")
    return name


def check(data):
    """Confere o formato do arquivo de versão antes de usar qualquer valor dele."""
    number(data["version"])
    seen, total = set(), 0
    for pack in data["packages"]:
        if not re.fullmatch(r"[a-z0-9.-]{1,80}\.zip", pack["name"]):
            raise ValueError("Pacote inválido.")
        for entry in [pack, *pack["files"].values()]:
            if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) or not 0 <= int(entry["size"]) <= MOST:
                raise ValueError("Arquivo inválido na atualização.")
        for name, entry in pack["files"].items():
            if safe_path(name).casefold() in seen:
                raise ValueError("Arquivo repetido na atualização.")
            seen.add(name.casefold())
            total += entry["size"]
    if not seen or len(seen) > 20_000 or total > MOST:
        raise ValueError("Atualização vazia ou grande demais.")
    data["notes"] = str(data.get("notes", ""))[:1500]
    return data


def files(data):
    return {name: entry for pack in data["packages"] for name, entry in pack["files"].items()}


def installed(root):
    path = root / MANIFEST
    return check(json.loads(path.read_text("utf8"))) if path.is_file() else None


def edited(root, data):
    """Arquivos do programa que mudaram ou sumiram desde a instalação."""
    out = []
    for name, entry in files(data).items():
        path = root / name
        if not path.is_file() or path.stat().st_size != entry["size"] or digest(path) != entry["sha256"]:
            out.append(name)
    return out


def trusted(url):
    at = urlsplit(url)
    return at.scheme == "https" and any(at.hostname == h or (h[0] == "." and (at.hostname or "").endswith(h)) for h in HOSTS)


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not trusted(newurl):
            raise ValueError("O endereço da atualização mudou para um lugar desconhecido.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit, target=None):
    """Baixa do GitHub por HTTPS, sem mandar nenhum dado da pessoa."""
    if not trusted(url):
        raise ValueError("Endereço de atualização desconhecido.")
    ask = urllib.request.Request(url, headers={"User-Agent": "SavePointStudio"})
    got, out = 0, open(target, "wb") if target else None
    parts = []
    try:
        with urllib.request.build_opener(Redirect).open(ask, timeout=30) as page:
            while block := page.read(1 << 18):
                if stop:
                    raise InterruptedError("O Studio está fechando.")
                got += len(block)
                if got > limit:
                    raise ValueError("O arquivo baixado é maior que o previsto.")
                out.write(block) if out else parts.append(block)
    finally:
        if out:
            out.close()
    return None if target else b"".join(parts)


def newest(get=fetch):
    return check(json.loads(get(f"https://github.com/{REPO}/releases/latest/download/{MANIFEST}", 8_000_000)))


def prepare(root, now, new, get=fetch):
    """Baixa os pacotes que mudaram e deixa os arquivos novos conferidos numa pasta de espera."""
    stage = root / STAGE
    shutil.rmtree(stage, ignore_errors=True)
    have = files(now)
    fresh = stage / "novo"
    fresh.mkdir(parents=True)
    for pack in new["packages"]:
        want = {n: e for n, e in pack["files"].items() if have.get(n, {}).get("sha256") != e["sha256"]}
        if not want:
            continue
        zipped = stage / pack["name"]
        get(f"https://github.com/{REPO}/releases/download/v{new['version']}/{pack['name']}", int(pack["size"]), zipped)
        if digest(zipped) != pack["sha256"]:
            raise ValueError("O pacote baixado veio diferente do publicado. Nada foi trocado.")
        with zipfile.ZipFile(zipped) as z:
            for name, entry in want.items():
                if z.getinfo(name).file_size != entry["size"]:
                    raise ValueError("Um arquivo da atualização veio diferente do publicado.")
                target = fresh / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(name) as a, open(target, "wb") as b:
                    shutil.copyfileobj(a, b, 1 << 20)
                if digest(target) != entry["sha256"]:
                    raise ValueError("Um arquivo da atualização veio diferente do publicado.")
        zipped.unlink()
    # Só existe quando tudo acima deu certo.
    (stage / "pronto.json").write_text(json.dumps(new), "utf8")


def ready(root):
    path = root / STAGE / "pronto.json"
    try:
        new = check(json.loads(path.read_text("utf8")))
        now = installed(root)
        return new if now and number(new["version"]) > number(now["version"]) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def tidy(root):
    """Apaga sobras da troca anterior. O que ainda está em uso sai na próxima vez."""
    if (root / STAGE).exists() and ready(root) is None:
        shutil.rmtree(root / STAGE, ignore_errors=True)


def apply(root):
    """Troca os arquivos por renomeação, que o Windows aceita mesmo com o programa aberto. Se algo falhar, desfaz tudo."""
    new = ready(root)
    if new is None:
        return False
    now = installed(root)
    stage, old = root / STAGE, root / STAGE / f"velho-{time.time_ns()}"
    after, before = files(new), files(now)
    if edited(root, now):
        shutil.rmtree(stage, ignore_errors=True)
        return False
    swap = [n for n, e in after.items() if before.get(n, {}).get("sha256") != e["sha256"]]
    for name in swap:
        path = stage / "novo" / name
        if not path.is_file() or digest(path) != after[name]["sha256"]:
            shutil.rmtree(stage, ignore_errors=True)
            return False
    done = []

    def move(a, b):
        b.parent.mkdir(parents=True, exist_ok=True)
        os.rename(a, b)
        done.append((a, b))

    try:
        for name in [n for n in before if n not in after] + swap:
            if (root / name).exists():
                move(root / name, old / name)
        for name in swap:
            move(stage / "novo" / name, root / name)
        part = stage / MANIFEST
        part.write_text(json.dumps(new, ensure_ascii=False), "utf8")
        os.replace(part, root / MANIFEST)
    except OSError:
        for a, b in reversed(done):
            os.rename(b, a)
        return False
    (stage / "pronto.json").unlink(missing_ok=True)
    return True


class Alone:
    """Uma marca por Studio aberto. A troca espera até sobrar só um."""

    def __init__(self, folder):
        self.folder = Path(folder) / "abertos"
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path = self.folder / f"{os.getpid()}.txt"
        self.file = open(self.path, "w")

    def alone(self):
        others = 0
        for path in self.folder.glob("*.txt"):
            if path == self.path:
                continue
            try:
                path.unlink()
            except OSError:
                # O Windows não deixa apagar a marca de um programa que ainda está aberto.
                others += 1
        return others == 0

    def close(self):
        self.file.close()
        self.path.unlink(missing_ok=True)


class Settings:
    def __init__(self, folder):
        self.path = Path(folder) / "atualizacao.json"

    def read(self):
        try:
            data = json.loads(self.path.read_text("utf8"))
            return dict(auto=bool(data.get("auto", True)), last=float(data.get("last", 0)))
        except (OSError, ValueError, TypeError, AttributeError):
            return dict(auto=True, last=0.0)

    def write(self, **new):
        self.path.write_text(json.dumps(self.read() | new), "utf8")

    def due(self):
        data = self.read()
        return data["auto"] and not 0 <= time.time() - data["last"] < DAY


def look(root, get=fetch):
    """Procura e deixa pronto. Devolve a situação e a versão nova, se houver."""
    if root is None:
        return "codigo", None
    now = installed(root)
    if now is None:
        return "propria", None
    new = newest(get)
    if number(new["version"]) <= number(now["version"]):
        return "em-dia", None
    if edited(root, now):
        return "editado", new["version"]
    waiting = ready(root)
    if not waiting or waiting["version"] != new["version"]:
        prepare(root, now, new, get)
    return "pronta", new["version"]


SAID = {
    "codigo": "Você usa pelo código. Para atualizar, rode git pull na pasta do projeto.",
    "propria": "Este programa foi montado neste computador e não recebe atualização. Para receber, baixe o pronto na página.",
    "em-dia": f"Você já está na versão mais nova, a {VERSION}.",
    "editado": "Saiu a versão {}, mas os arquivos deste programa foram mudados. Assim ele não se atualiza. Para voltar a receber, baixe o programa de novo. Suas artes continuam.",
    "pronta": "A versão {} está pronta. Ela entra quando você fechar o Studio.",
}


def page():
    return f"https://github.com/{REPO}/releases/latest"

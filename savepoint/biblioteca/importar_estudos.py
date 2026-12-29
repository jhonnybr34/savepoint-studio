"""Importa textos locais aprovados pelo usuário sem incorporá-los à distribuição."""

import argparse
from pathlib import Path
import re

from savepoint.biblioteca.memoria import Library, PESSOAL


def sections(text):
    current = ""
    for part in re.split(r"(?m)(?=^#{2,4} )", text.strip()):
        if current.strip():
            yield current.strip()
            current = ""
        current += part
        while len(current) > 14000:
            end = current.rfind("\n", 0, 14000)
            if end < 1000:
                end = 14000
            yield current[:end].strip()
            current = current[end:].lstrip()
    if current.strip():
        yield current.strip()


def chunks(text, limit=12000):
    """Junta as seções até encher uma ficha. Um texto curto vira uma ficha só."""
    out = []
    for part in sections(text):
        if out and len(out[-1]) + len(part) + 2 <= limit:
            out[-1] += "\n\n" + part
        else:
            out.append(part)
    return out


def import_files(files, library):
    seen = {i["notes"] for i in library.items(PESSOAL)}
    count = 0
    for f in files:
        text = f.read_text("utf-8-sig")
        first = next((s.lstrip("# ").strip() for s in text.splitlines() if s.startswith("# ")), f.stem)
        parts = chunks(text)
        for index, notes in enumerate(parts, 1):
            if notes in seen:
                continue
            title = first[:135] + (f" · {index}/{len(parts)}" if len(parts) > 1 else "")
            library.add(PESSOAL, dict(title=title, category="Estudos de arte", notes=notes, state="Referência"))
            seen.add(notes)
            count += 1
    return count


def import_texts(root, library):
    return import_files(sorted(root.glob("*.md")), library)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pasta", type=Path)
    args = parser.parse_args()
    if not args.pasta.is_dir():
        parser.error("Selecione uma pasta de estudos.")
    db = Library()
    print(import_texts(args.pasta, db), "fichas adicionadas à memória pessoal.")
    db.db.close()

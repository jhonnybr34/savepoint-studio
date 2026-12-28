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


def import_texts(root, library):
    seen = {(i["title"], i["notes"]) for i in library.items(PESSOAL)}
    count = 0
    for f in sorted(root.glob("*.md")):
        text = f.read_text("utf-8-sig")
        if not text.strip():
            continue
        first = next((s.lstrip("# ").strip() for s in text.splitlines() if s.startswith("# ")), f.stem)
        parts = list(sections(text))
        for index, notes in enumerate(parts, 1):
            title = first[:135] + (f" · {index}/{len(parts)}" if len(parts) > 1 else "")
            if (title, notes) in seen:
                continue
            library.add(
                PESSOAL, dict(title=title, category="Estudos de arte", notes=notes, state="Referência")
            )
            seen.add((title, notes))
            count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pasta", type=Path)
    args = parser.parse_args()
    if not args.pasta.is_dir():
        parser.error("Selecione uma pasta de estudos.")
    db = Library()
    print(import_texts(args.pasta, db), "fichas adicionadas à memória pessoal.")
    db.db.close()

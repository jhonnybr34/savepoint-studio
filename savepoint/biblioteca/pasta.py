"""Uma pasta de dados só. O Windows guarda à parte o que alguns aplicativos de IA criam, e a ligação lia essa cópia."""

import os
from pathlib import Path
import sqlite3
import time

NAME = "Save Point Studio"
OPEN_FIRST = "Abra o Save Point Studio uma vez neste computador e tente de novo. A ligação lê os dados que ele cria."


def apart(base=None):
    """Cópias que o Windows separou para outro aplicativo."""
    base = Path(base or os.environ.get("LOCALAPPDATA", Path.home()))
    try:
        return [p for p in base.glob(f"Packages/*/LocalCache/Local/{NAME}") if p.is_dir()]
    except OSError:
        return []


def blank(folder):
    """Sem projeto e sem ficha. Na dúvida, diz que tem coisa dentro."""
    path = Path(folder) / "memoria.sqlite3"
    if not path.exists():
        return True
    db = None
    try:
        db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
        return not any(db.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in ("projects", "cards"))
    except sqlite3.Error:
        return False
    finally:
        if db:
            db.close()


def reunite(base=None):
    """Tira da frente as cópias vazias, sem apagar. Devolve as que continuam atrapalhando."""
    left = []
    for p in apart(base):
        if blank(p):
            try:
                p.rename(p.with_name(f"{NAME} separado {time.time_ns()}"))
                continue
            except OSError:
                pass  # Uma conversa aberta ainda está usando.
        left.append(p)
    return left

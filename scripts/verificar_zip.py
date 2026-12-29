"""Testa a distribuição como recebida por outro usuário do Windows."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
import zipfile

from distribuir import OUTPUT, PROJECT


def test_package(root):
    with zipfile.ZipFile(OUTPUT) as bundle:
        bundle.extractall(root)
    app = root / PROJECT.name
    exe = app / "Save Point Studio.exe"
    profile = root / "perfil"
    data = profile / "Save Point Studio"
    db_path = data / "memoria.sqlite3"
    settings = dict(
        env=dict(os.environ, LOCALAPPDATA=str(profile), QT_QPA_PLATFORM="offscreen"),
        cwd=app,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    process = subprocess.Popen([exe], **settings)
    try:
        start = time.monotonic()
        while not db_path.exists() and time.monotonic() - start < 20:
            if process.poll() is not None:
                raise RuntimeError("A aplicação fechou antes de criar o perfil.")
            time.sleep(0.25)
        time.sleep(3)
        assert db_path.is_file() and process.poll() is None
        db = sqlite3.connect(db_path)
        try:
            for table in ("cards", "projects", "access", "requests", "clip_vectors"):
                assert not db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone(), (
                    table
                )
        finally:
            db.close()
        print("Perfil novo sem fichas, projetos, vetores, pedidos ou vínculos.")
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)

    result = subprocess.run([exe, "--verificar"], timeout=45, **settings)
    checks = json.loads((data / "diagnostico.json").read_text("utf8"))
    print(checks)
    assert result.returncode == 0 and checks["guias"] >= 82
    commands = [
        dict(
            jsonrpc="2.0",
            id=1,
            method="initialize",
            params=dict(protocolVersion="2025-11-25"),
        ),
        dict(jsonrpc="2.0", method="notifications/initialized"),
        dict(jsonrpc="2.0", id=2, method="tools/list"),
        dict(
            jsonrpc="2.0",
            id=3,
            method="tools/call",
            params=dict(name="listar_projetos", arguments={}),
        ),
    ]
    proc = subprocess.run(
        [app / "savepoint-mcp.exe"],
        input="".join(json.dumps(cmd) + "\n" for cmd in commands).encode(),
        capture_output=True,
        check=True,
        timeout=25,
        **settings,
    )
    replies = {r["id"]: r["result"] for r in map(json.loads, proc.stdout.splitlines())}
    from savepoint.ponte import TOOLS

    assert [t["name"] for t in replies[2]["tools"]] == [t["name"] for t in TOOLS]
    projects = json.loads(replies[3]["content"][0]["text"])
    print(f"MCP com {len(TOOLS)} ferramentas. Projetos disponíveis no novo perfil", projects)
    assert not projects


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_package(Path(tmp) / "Estúdio de teste")

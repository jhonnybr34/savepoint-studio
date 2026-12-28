"""Escreve os exemplos em letras. Cada letra é uma cor e cada caractere é um pixel; o ponto é vazio."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

from savepoint.atelie import letras

POTION = dict(
    paleta=dict(K="#1B1424", G="#A9D8E6", W="#FFFFFF", R="#D8324F", D="#93203F", P="#F4687A", C="#B5793F", B="#7A4A28"),
    linhas=[
        "......KKKK......",
        ".....KCCBBK.....",
        ".....KCCBBK.....",
        ".....KKKKKK.....",
        "......KWGK......",
        "......KWGK......",
        ".....KKGGKK.....",
        "....KWGGGGGK....",
        "...KWGGGGGGGK...",
        "...KPPPPRRRRK...",
        "..KPWPRRRRRRDK..",
        "..KPWRRRRRRDDK..",
        "..KPRRRPRRRDDK..",
        "...KRRRRRRDDK...",
        "....KDDDDDDK....",
        ".....KKKKKK.....",
    ],
)

COLORS = dict(K="#241420", P="#F2705C", R="#D8413F", D="#96283B", W="#FFF1DC", C="#F3DCB4", T="#CFA77C", B="#7A4A28")
HAT = [
    "......KKKKKKKK......",
    "....KKPPRRRRRRKK....",
    "...KPPWWRRRRRRRDK...",
    "..KPPWWWWRRRWWRRDK..",
    "..KPRWWWWRRWWWWRDK..",
    ".KPRRRWWRRRWWWWRDDK.",
    ".KRRRRRRRRRRWWRRDDK.",
    ".KRRWWRRRRRRRRRRDDK.",
    ".KDRWWRRRRRRRRDDDDK.",
    "..KKDDDDDDDDDDDDKK..",
    "....KKTTTTTTTTKK....",
]
FACE = [
    "....KCCCCCCCCCTK....",
    "....KCKCCCCKCCTK....",
    "....KCKCCCCKCCTK....",
    "....KPCCKKCCPCTK....",
    "....KCCCCCCCCTTK....",
    ".....KTTTTTTTTK.....",
]
EMPTY = "...................."
STAND = [EMPTY, *HAT, *FACE, ".....KBBKKKKBBK.....", ".....KKKK..KKKK....."]
# No contato o corpo desce um pixel e as bochechas alargam.
LAND = [
    EMPTY, EMPTY, *HAT,
    "....KCCCCCCCCCTK....",
    "...KCCKCCCCKCCCTK...",
    "...KCPKCKKCKPCCTK...",
    "...KCCCCCCCCCTTTK...",
    "....KTTTTTTTTTTK....",
    ".....KBBKKKKBBK.....",
    ".....KKKK..KKKK.....",
]
LEFT_UP = [*HAT, *FACE, ".....KBBKKKKBBK.....", "......KK...KBBK.....", "...........KKKK....."]
RIGHT_UP = [*HAT, *FACE, ".....KBBKKKKBBK.....", ".....KBBK...KK......", ".....KKKK..........."]
MUSHROOM = dict(paleta=COLORS, ms=130, quadros=[LAND, LEFT_UP, LAND, RIGHT_UP])
IDLE = dict(paleta=COLORS, linhas=STAND)


def save(name, data):
    doc, _ = letras.parse(data)
    lines = data.get("quadros") or [data["linhas"]]
    # Uma linha da grade por linha do arquivo: assim dá para ver o desenho no próprio texto.
    rows = ["[\n    " + ",\n    ".join(json.dumps(s) for s in f) + "\n  ]" for f in lines]
    head = '{\n  "paleta": ' + json.dumps(data["paleta"]) + ",\n"
    body = f'  "ms": {data["ms"]},\n  "quadros": [{", ".join(rows)}]\n}}\n' if "quadros" in data else f'  "linhas": {rows[0]}\n}}\n'
    (HERE / f"{name}.json").write_text(head + body, "utf8", newline="\n")
    assert letras.parse(head + body)[0].size == doc.size
    big = [doc.render(i).resize((doc.size[0] * 12, doc.size[1] * 12), 0) for i in range(len(doc.frames))]
    if len(big) > 1:
        big[0].save(HERE / f"{name}.gif", save_all=True, append_images=big[1:], duration=data["ms"], loop=0, disposal=2)
    else:
        big[0].save(HERE / f"{name}.png")
    return doc


if __name__ == "__main__":
    for name, data in (("pocao", POTION), ("cogumelo-parado", IDLE), ("cogumelo-andando", MUSHROOM)):
        save(name, data)

"""Ferramentas MCP restritas a projetos compartilhados, sem acesso a caminhos ou código."""

import json
from PIL import Image
from savepoint.atelie.arte import encode, Piece
from savepoint.ia.direcao import approved_card, shared
from savepoint.biblioteca.memoria import field, search_key
from savepoint.atelie import partes
from savepoint.animacao import sequencia as seq
from savepoint.animacao.intervalos import assemble, sources


def register(tool):
    ref = dict(projeto="integer", ficha="integer")
    block = dict(**ref, parte="string", lado="integer", coluna="integer", linha="integer")
    tool(
        "preparar_arte",
        "Cria uma ficha em revisão com mapa, regiões e pontos estimados localmente. Exige modelos instalados e uma única pose.",
        **ref,
    )
    tool(
        "ler_mapa",
        "Lê bloco simplificado de uma arte preparada e aprovada, com pontos em escala original. Use parte vazia para a figura inteira. Índices começam em zero.",
        **block,
    )
    tool(
        "propor_mapa",
        'Propõe correção usando versão e coordenadas locais de ler_mapa. Formato JSON [[x,y,"#RRGGBB"]]. Preserva o alfa e a máscara do original.',
        **block,
        versao="string",
        mudancas="string",
    )
    tool(
        "listar_partes",
        "Regiões nomeadas do primeiro quadro aprovado, sem camadas ocultas. Coordenadas em pixels.",
        **ref,
    )
    tool(
        "ler_bloco",
        "Parte por ID ou vazio para a imagem. Coluna e linha começam em zero. Lado recomendado 32. # protegido, separador indica códigos longos, ponto transparente. Retorna a grade e prévia.",
        **block,
    )
    tool(
        "propor_bloco",
        'Use a versão de ler_bloco. Mudanças em JSON [[x,y,"#RRGGBBAA"],...] relativas ao bloco. Cria cópia estática em revisão. Não altera o original.',
        **block,
        versao="string",
        mudancas="string",
    )
    tool(
        "criar_por_grade",
        'Cria proposta de pixel art em revisão. Grade JSON com paleta {"A":"#FF0000"} e linhas ["A.",".A"]. Ponto transparente.',
        projeto="integer",
        titulo="string",
        grade="string",
    )
    tool(
        "converter_em_letras",
        "Passa uma arte aprovada para letras: poucas cores e altura escolhida, com a mesma paleta em todos os quadros. Personagem com detalhe pede altura 128 a 160 e 32 a 40 cores; ícone, 32 e 16. corpo é a porcentagem de cima que fica igual em todos os quadros, 0 no normal; 60 só se o rosto tremer e a roupa for curta. Só leitura.",
        **ref,
        altura="integer",
        cores="integer",
        corpo="integer",
    )
    tool(
        "animar_por_grade",
        'Cria animação de pixel art em revisão. Grade JSON com paleta {"A":"#FF0000"}, ms e quadros [["A.",".A"],[".A","A."]], todos do mesmo tamanho. Ponto transparente.',
        projeto="integer",
        titulo="string",
        grade="string",
    )
    tool(
        "planejar_animacao",
        "Cria ou retoma plano e pedidos MCP de poses. Informe ficha aprovada de identidade e uma chave única por trabalho. Sem envio externo automático.",
        **ref,
        descricao="string",
        chave="string",
    )
    tool(
        "estado_animacao",
        "Consulta fases, pedidos e entregas de um plano. Não aprova imagens.",
        projeto="integer",
        plano="integer",
    )
    tool(
        "reservar_pedido",
        "Reserva o próximo pedido de pose por 15 minutos. Use o mesmo identificador do executor para retomar.",
        projeto="integer",
        executor="string",
    )
    tool(
        "montar_animacao",
        "Gera intermediários locais após aprovação dos quadros. Salva animação em revisão. Modo pixel ou suave.",
        projeto="integer",
        plano="integer",
        modo="string",
    )


def context(lib, a):
    p = a["projeto"]
    row = approved_card(lib, p, a["ficha"])
    if not row["png"]:
        raise ValueError("Escolha uma imagem.")
    doc = lib.piece(row["id"])
    regions = tuple(r for r in doc.frames[0].parts if doc.visible[r.layer] and doc.opacity[r.layer])
    return row, doc, regions


def block_info(doc, regions, a):
    im = doc.render()
    node = partes.find(regions, a["parte"])
    rect = partes.tile(node.box if node else (0, 0, *im.size), a["lado"], a["coluna"], a["linha"])
    mask = partes.allowed(regions, node.layer if node else None, a["parte"], rect)
    from PIL import ImageChops

    for r in regions:
        if r.locked:
            mask = ImageChops.subtract(mask, r.mask(rect))
    if any(l and v for l, v in zip(doc.locked, doc.visible)):
        mask.paste(0, (0, 0, *mask.size))
    return im, rect, mask


def proposal(lib, p, title, im, notes, regions=(), recipe=None):
    from dataclasses import replace

    doc = Piece(im)
    doc.prep = recipe
    doc.frames[0].parts = tuple(replace(r, layer=0) for r in regions)
    return lib.save_piece(
        p, dict(title=title[:160], category="Arte", state="Em revisão", notes=notes), doc
    )


def state(lib, p, key):
    seq.read(lib, p, key)
    return dict(
        plano=key,
        fases=[
            dict(
                fase=r["phase"] + 1,
                estado=r["state"] or ("Pendente" if r["request"] else "A gerar"),
                pedido=r["request"],
                ficha=r["card"] if r["state"] == "Aprovado" else None,
            )
            for r in seq.status(lib, p, key)
        ],
    )


def dispatch(lib, name, a, content, photo):
    p = a["projeto"]
    if not shared(lib, p):
        raise ValueError("Projeto não vinculado.")
    if name in ("preparar_arte", "ler_mapa", "propor_mapa"):
        from savepoint.ia import preparo as prep

        row, doc, regions = context(lib, a)
        if name == "preparar_arte":
            from savepoint.animacao.celulas_pose import grid

            if not prep.ready():
                raise ValueError("Instale os modelos no painel de preparação.")
            if len(doc.frames) != 1 or grid(doc.render()) != (1, 1):
                raise ValueError("Selecione uma pose individual no painel.")
            from savepoint.atelie.arte import decode
            structured, _, _ = prep.prepare(decode(row["png"]))
            key = prep.save(lib, p, row["title"], structured, row["notes"])
            return [
                content(
                    dict(
                        ficha=key,
                        estado="Em revisão",
                        cores=structured.prep["colors"],
                        mapa=structured.prep["size"],
                    )
                )
            ]
        raw, small, mask, valid, block = prep.map_block(doc, regions, a)
        block["versao"] = str(row["id"]) + "-mapa-" + block["versao"]
        block["articulacoes"] = {
            prep.JOINTS[int(k)]: xy for k, xy in doc.prep["points"].items() if int(k) in prep.JOINTS
        }
        if name == "ler_mapa":
            thumb = small.crop(block["area"])
            thumb.thumbnail((512, 512))
            return [content(block), photo(dict(png=encode(thumb)))]
        if block["versao"] != a["versao"]:
            raise ValueError("Releia o mapa desta ficha.")
        out, count = prep.paint_map(
            raw, small, mask, valid, block["area"], json.loads(a["mudancas"])
        )
        key = proposal(
            lib,
            p,
            row["title"][:130] + " • proposta",
            out,
            f"Origem {row['id']} • mapa • {count} pixels alterados",
            regions,
            doc.prep,
        )
        return [content(dict(ficha=key, estado="Em revisão", pixels=count))]
    if name == "converter_em_letras":
        from savepoint.atelie import letras

        row, doc, _ = context(lib, a)
        if not (8 <= a["altura"] <= letras.SIDE and 2 <= a["cores"] <= letras.MAX_COLORS and 0 <= a["corpo"] <= 90):
            raise ValueError("Use altura de 8 a 256, de 2 a 62 cores e corpo de 0 a 90.")
        if len(doc.frames) > 16:
            raise ValueError("Converta até 16 quadros por vez.")
        images = [doc.render(i) for i in range(len(doc.frames))]
        return [content(letras.convert(images, a["altura"], a["cores"], a["altura"] < 48, a["corpo"], doc.frames[0].ms))]
    if name == "animar_por_grade":
        from savepoint.atelie import letras

        doc, _ = letras.parse(a["grade"])
        if len(doc.frames) < 2:
            raise ValueError("Mande pelo menos dois quadros. Para um só, use criar_por_grade.")
        key = lib.save_piece(
            p,
            dict(
                title=field(a["titulo"], 160),
                category="Animação",
                state="Em revisão",
                notes=f"Criada por letras • {doc.size[0]}×{doc.size[1]} • {len(doc.frames)} quadros",
            ),
            doc,
        )
        return [content(dict(ficha=key, estado="Em revisão", quadros=len(doc.frames)))]
    if name == "criar_por_grade":
        from savepoint.atelie.arte import check_size

        data = json.loads(a["grade"])
        rows = data["linhas"]
        if not isinstance(rows, list) or not rows or not all(type(s) == str for s in rows):
            raise ValueError("Linhas inválidas.")
        sep = data.get("separador", "")
        size = (len(rows[0].split()) if sep else len(rows[0]), len(rows))
        check_size(size)
        im = Image.new("RGBA", size)
        m = Image.new("L", size, 255)
        result, n = partes.apply(
            im,
            dict(
                area=(0, 0, *size),
                separador=sep,
                linhas=[(" " if sep else "").join("." * size[0])] * size[1],
            ),
            rows,
            data["paleta"],
            m,
        )
        if not n:
            raise ValueError("Grade vazia.")
        key = proposal(lib, p, field(a["titulo"], 160), result, "Criada por grade de caracteres")
        return [content(dict(ficha=key, estado="Em revisão"))]
    if name in ("listar_partes", "ler_bloco", "propor_bloco"):
        row, doc, regions = context(lib, a)
        if name == "listar_partes":
            return [
                content(
                    dict(
                        tamanho=doc.size,
                        partes=[
                            dict(id=r.id, pai=r.parent, nome=r.name, area=r.box, protegida=r.locked)
                            for r in regions
                        ],
                    )
                )
            ]
        im, rect, m = block_info(doc, regions, a)
        data = partes.grid(im, rect, m)
        data["versao"] = str(row["id"]) + "-" + data["versao"]
        if name == "ler_bloco":
            cut = im.crop(rect)
            cut.thumbnail((512, 512))
            raw = encode(cut)
            return [content(data), photo(dict(png=raw, thumb=raw))]
        if data["versao"] != a["versao"]:
            raise ValueError("O bloco mudou. Releia antes de propor.")
        changes = json.loads(a["mudancas"])
        seen = set()
        for x, y, c in changes:
            if (
                type(x) != int
                or type(y) != int
                or not (0 <= x < m.width and 0 <= y < m.height and m.getpixel((x, y)))
                or (x, y) in seen
            ):
                raise ValueError("Pixel protegido, repetido ou fora da região.")
            seen.add((x, y))
            im.putpixel((rect[0] + x, rect[1] + y), tuple(partes.color(c)))
        if not seen:
            raise ValueError("Nenhuma mudança.")
        key = proposal(
            lib,
            p,
            row["title"][:132] + " • bloco",
            im,
            f"Origem {row['id']} • área {rect} • {len(seen)} células",
            regions,
            doc.prep,
        )
        return [content(dict(ficha=key, estado="Em revisão", celulas=len(seen)))]
    if name == "reservar_pedido":
        owner = field(a["executor"], 100)
        with lib.db:
            lib.db.execute("DELETE FROM reservations WHERE until_at<=CURRENT_TIMESTAMP")
            row = lib.db.execute(
                """SELECT r.id FROM requests r JOIN sequence_frames f ON f.request=r.id
                LEFT JOIN reservations v ON r.id=v.request WHERE r.project=? AND (v.owner=? OR v.owner IS NULL)
                ORDER BY v.owner IS NULL,r.created,r.id LIMIT 1""",
                (p, owner),
            ).fetchone()
            if row:
                lib.db.execute(
                    "INSERT OR REPLACE INTO reservations VALUES(?,?,datetime('now','+15 minutes'))",
                    (row[0], owner),
                )
        return [content(dict(pedido=row[0] if row else None))]
    if name == "planejar_animacao":
        card = approved_card(lib, p, a["ficha"])
        token = field(a["chave"], 120)
        goal = field(a["descricao"], 2000)
        data = seq.plan_data(lib, p, goal, None, [card["id"]], "esquerd" in search_key(goal))
        key = seq.create(lib, p, data, {}, token)
        original = seq.read(lib, p, key)
        if original["goal"] != goal or original["refs"] != data["refs"]:
            raise ValueError("Chave já usada em outro trabalho.")
        seq.queue(lib, p, key)
        return [content(state(lib, p, key))]
    key = a["plano"]
    if name == "estado_animacao":
        return [content(state(lib, p, key))]
    if name == "montar_animacao":
        if a["modo"] not in ("pixel", "suave"):
            raise ValueError("Modo inválido.")
        saved, report = finish(lib, p, key, a["modo"] == "pixel")
        status = lib.db.execute(
            "SELECT state FROM cards WHERE id=? AND scope=?", (saved, p)
        ).fetchone()[0]
        return [content(dict(ficha=saved, estado=status, diagnostico=report))]
    raise ValueError("Ferramenta indisponível.")


def finish(lib, p, key, pixel=True, guided=True, run=lambda f: f()):
    data, raw = sources(lib, p, key)

    def signature():
        return json.dumps(
            [pixel, guided, [(r["phase"], r["card"], r["state"]) for r in seq.status(lib, p, key)]]
        )

    sig = signature()

    def existing():
        return lib.db.execute(
            "SELECT c.id,c.notes FROM animation_results r JOIN cards c ON r.card=c.id WHERE r.plan=? AND r.signature=? AND c.scope=? AND c.state!='Recusado'",
            (key, sig, p),
        ).fetchone()

    prior = existing()
    if prior:
        return prior[0], prior[1]
    doc, report = run(lambda: assemble(data, raw, guided, pixel))
    with lib.db:
        lib.db.execute("BEGIN IMMEDIATE")
        if sig != signature():
            raise ValueError("As fases mudaram. Atualize o plano.")
        prior = existing()
        if prior:
            return prior[0], prior[1]
        card = lib._store_piece(
            p,
            dict(
                title=data["goal"][:120] + " • animação",
                category="Animação",
                state="Em revisão",
                notes=report,
            ),
            doc,
        )
        lib.db.execute("INSERT OR REPLACE INTO animation_results VALUES(?,?,?)", (key, sig, card))
    return card, report

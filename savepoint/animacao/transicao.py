"""Descrições locais de movimento entre duas fichas. Nenhuma chamada de rede."""

import re
from savepoint.ia.direcao import motion

GESTURE = {
    "Andar": "Transfira o peso entre os pés. Trave o pé de apoio no chão enquanto o outro passa à frente.",
    "Correr": "Comprima a perna de apoio, dê impulso e alterne os braços em oposição às pernas. Mostre o intervalo de voo sem deslizar.",
    "Pular": "Mantenha o centro do corpo numa curva contínua. Desacelere no alto e absorva o contato flexionando os joelhos.",
    "Socar": "O quadril conduz o ombro e o punho acelera na linha do golpe. Preserve a guarda da outra mão.",
    "Chutar": "Equilibre o peso na perna de apoio e conduza a extensão do golpe pelo joelho, sem torcer o pé fixo.",
    "Espada": "Mantenha a empunhadura firme e o comprimento da lâmina constante. A ponta descreve um arco guiado pelo tronco.",
    "Arremessar": "Transfira o peso para a frente. O quadril conduz o ombro, depois o cotovelo e por último o pulso. O objeto acompanha a mão até a soltura e segue um arco próprio depois dela. A mão aberta acompanha o impulso. Sem duplicar o objeto ou repetir o lançamento.",
    "Lança": "Alinhe a haste com a direção do impulso. O braço acelera depois da passada e a haste mantém o comprimento durante a soltura.",
    "Magia": "Conduza o gesto pelos braços até as pontas dos dedos. Mantenha qualquer efeito já presente alinhado às mãos.",
    "Defender": "Firme a base, proteja o tronco e absorva o impacto com flexão curta, mantendo os apoios.",
    "Esquivar": "Desloque primeiro o peso, depois a cabeça e o tronco, mantendo o equilíbrio sobre a base.",
    "Repouso": "Use respiração sutil, com pequeno atraso dos ombros e da roupa. Mantenha os pés fixos.",
}


def details(card):
    raw = card.get("notes", "").strip()

    def block(pattern):
        m = re.search(pattern, raw, re.M | re.S)
        return " ".join(m.group(1).split())[:700] if m else ""

    goal = block(r"^Pedido do artista: (.*?)\nAção:") or block(
        r"^Pedido de arte 2D\n(.*?)(?:\n\nUso pretendido\n|\Z)"
    )
    phase = block(r"^Pose desta imagem: ([^\n]+)") or block(
        r"^Ação: [^\n]*?Fase \d+ de \d+: ([^\n]+)"
    )
    if not goal and raw and not raw.startswith(("Pedido ", "Crie um único quadro")):
        goal = " ".join(raw.split())[:340]
    return goal, phase


def describe(cards, i, bg="", override="", action=None, route="", duration=None):
    first, last = cards[i : i + 2]
    entries = [details(c) for c in cards]
    goals = list(dict.fromkeys(g for g, p in entries if g))
    start, end = entries[i], entries[i + 1]
    pair = [g for g, p in (start, end) if g]
    context = override.strip() or " / ".join(dict.fromkeys(pair or goals[:1]))
    titles = " ".join(c["title"] for c in (first, last))
    act = action or motion(context) or motion(titles)

    def label(c, p):
        return c["title"] + (" — " + p.rstrip(".") if p else "")

    lines = [f"Início • {label(first, start[1])}", f"Fim • {label(last, end[1])}"]
    if context:
        lines.append(f"Ação pedida • {context}")
    if route:
        lines.append("Percurso • " + route)
    if duration:
        lines.append(f"Tempo planejado • {duration} ms")
    lines.append(
        "Anime apenas o intervalo entre essas duas poses, na ordem indicada. Respeite a posição inicial e termine exatamente na pose final."
    )
    if act == "Arremessar" and len(cards) > 2:
        lines.append(
            "Siga a transferência de peso do tronco ao braço e ao pulso. Respeite a fase indicada. Antes da soltura o objeto fica na mão, depois segue seu próprio arco. Um único lançamento na sequência inteira."
        )
    elif act:
        lines.append(GESTURE[act])
    else:
        lines.append(
            "Ligue as posições por trajetórias suaves, com aceleração e desaceleração naturais, sem saltos de posição."
        )
    lines.append(
        "Preserve identidade, silhueta, escala, roupa, acessórios, paleta e traço. Câmera fixa, sem cortes, texto ou desfoque. Não acrescente elementos."
    )
    if bg:
        lines.append(f"Mantenha o fundo {bg.lower()} sólido e uniforme, sem sombras ou gradientes.")
    return "\n".join(lines)


def save_text(folder, texts):
    combined = []
    for i, t in enumerate(texts, 1):
        (folder / f"trecho-{i:02}.txt").write_text(t, "utf8")
        combined.append((f"Trecho {i:02} → {i + 1:02}\n" if len(texts) > 1 else "") + t)
    (folder / "acao.txt").write_text("\n\n".join(combined), "utf8")

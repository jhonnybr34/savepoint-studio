"""Guia para quem nunca abriu o Studio. Cada assunto tem passos curtos e um botão que leva até lá."""

from functools import partial

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QListWidget, QScrollArea, QVBoxLayout, QWidget

from savepoint import guia
from savepoint.widgets import btn, line, text


def progress(lib):
    """O que a pessoa já fez, para marcar os primeiros passos."""
    one = lambda sql: lib.db.execute(sql).fetchone() is not None
    return [
        one("SELECT 1 FROM projects"),
        one("SELECT 1 FROM access") or one("SELECT 1 FROM origins"),
        one("SELECT 1 FROM requests") or one("SELECT 1 FROM origins"),
        one("SELECT 1 FROM cards WHERE scope>0 AND state='Aprovado' AND png IS NOT NULL"),
    ]


# Assunto: explicação, passos, texto do botão, ação na janela e se precisa de um projeto aberto.
TOPICS = {
    "Primeiros passos": (
        "O Studio guarda suas artes, escreve o pedido para a IA e prepara tudo para o jogo. Quem desenha é a IA que "
        "você já usa. Quem aprova é você.",
        [
            "Crie um projeto e escreva o estilo dele: cores, traço e clima. Ele acompanha todos os pedidos.",
            "Ligue a sua IA em Conexões → Ver como ligar. Clique em Ligar no GPT ou no Claude. Para outra IA, copie o guia e cole no chat dela. Sem ligar, use Manual na hora de pedir.",
            "Peça a primeira arte. Descreva só o que você quer ver.",
            "A arte chega em Para revisar. Aprove, use Marcar erros para consertar um detalhe, ou Refazer tudo.",
        ],
        "Criar um projeto", "new_project", False,
    ),
    "Pedir uma arte": (
        "Há dois jeitos de fazer. Arte pintada serve para arte com muito detalhe. Pixel art por letras serve para "
        "ícone, item e personagem pequeno.",
        [
            "Clique em Pedir arte e escolha o jeito.",
            "Dê um nome, escolha o tipo e descreva. O que você não escrever fica de fora.",
            "Marque até três imagens se quiser que ela siga alguma. Sem marcar nada, a arte nasce do zero.",
            "Clique em Escrever o pedido e leia o texto.",
            "Escolha quem vai fazer e mande. No Automático a IA precisa estar ligada. No Manual você copia o texto e traz a arte.",
        ],
        "Pedir uma arte", "create_art", True,
    ),
    "Ateliê": (
        "A mesa de desenho, para criar ou corrigir uma arte à mão.",
        [
            "Clique em Desenhar → Tela em branco, ou em Editar arte numa ficha pronta.",
            "Escolha a ferramenta à esquerda e a cor à direita.",
            "Separe contorno, cor e luz em camadas.",
            "Falta um detalhe? Marque o que está certo em outro quadro, use Recortar seleção, copie e cole. Do lado de fora do canto, gira.",
            "O carimbo copia com sombra e textura: botão direito marca de onde, e aí é só pintar.",
            "Clique em Salvar versão. A arte anterior continua guardada.",
        ],
        "", "", False,
    ),
    "Animação com o boneco 3D": (
        "O boneco mostra à IA a posição do corpo em cada quadro. A arte sai no movimento certo.",
        [
            "Clique em Animar → Boneco 3D de poses e escolha a ação.",
            "Escolha quatro ou seis desenhos e toque para ver.",
            "Arraste os pontos se quiser mudar a pose.",
            "Clique em Pedir a animação, marque o seu personagem e mande.",
            "A animação chega em Para revisar, separada em quadros.",
            "Use Revisar para achar o quadro errado: vizinhos por baixo, folhear, caminho da mão e cada região de perto.",
            "Use Marcar erros: circule o defeito, escreva o que é e a IA corrige só aquele pedaço.",
            "Use Passar a limpo: cada quadro é redesenhado sozinho, com o acabamento da arte aprovada.",
        ],
        "Abrir o boneco", "puppet", True,
    ),
    "Personagens": (
        "A tela Personagens junta a pose parada, as ações e as direções, e mostra o que falta.",
        [
            "Abra Personagens e crie um. Se já tem as artes, use Pôr fichas prontas.",
            "Clique no espaço vazio de Parado e peça a arte. Aprove antes de seguir.",
            "Clique nos outros espaços: Andar, Atacar ou outra ação. A pose aprovada vai junto como modelo.",
            "Para o outro lado, use Espelhar. Não gasta pedido.",
            "Nova versão faz a mesma personagem com outra roupa, cabelo ou cor.",
        ],
        "Abrir Personagens", "cast", True,
    ),
    "Trocar cores": (
        "Troque a cor de personagem, ícone, item ou peça de interface sem usar IA. A arte original não muda.",
        [
            "Selecione a arte e clique em Mudar cores.",
            "Clique na parte que vai mudar. Ela fica acesa. Se a arte tem partes com nome, escolha na lista.",
            "Escolha a cor nova e ajuste mais claro ou mais escuro.",
            "Segure o botão embaixo do desenho para ver como era e crie a arte nova.",
            "Arte pintada com muito detalhe pode misturar partes. Nesse caso, peça a mudança à IA.",
        ],
        "", "", False,
    ),
    "Kit de interface": (
        "Botão, painel, barra e espaço de item no mesmo estilo, num projeto só para isso.",
        [
            "Clique em Novo → Kit de interface e descreva o estilo uma vez.",
            "Peça o Painel e aprove. Ele vira o modelo das outras peças.",
            "Peça as outras uma por uma, só as que o seu jogo usa.",
            "Exporte. Sai uma pasta com cada peça e uma folha com todas.",
        ],
        "Criar um kit", "new_kit", False,
    ),
    "Testar no jogo": (
        "Uma prévia para ver tamanho e movimento antes de levar para a engine.",
        [
            "Em Personagens, clique em Testar no jogo.",
            "Ande com as setas ou WASD. J ou X ataca e Espaço pula na plataforma.",
            "No painel ao lado, mude o tipo de jogo, a tela, o tamanho, a velocidade e o chão.",
            "Outros personagens do projeto aparecem na lista. Marque quem fica ao lado ou faça uma multidão.",
        ],
        "Abrir Personagens", "cast", True,
    ),
    "Levar para o jogo": (
        "Tudo sai em arquivos comuns, para Godot, Unity ou outra engine.",
        [
            "Personagem: em Personagens, clique em Exportar para o jogo.",
            "Ícones: em Mais opções, use Folha de ícones para o jogo.",
            "Interface: no kit, clique em Exportar o kit.",
            "Uma arte só: selecione a ficha e clique em Salvar.",
            "Leia o LEIA-ME que vai na pasta. Ele diz onde clicar em cada engine.",
        ],
        "", "", False,
    ),
}


class Tutorial(QDialog):
    def __init__(self, window, topic="Primeiros passos"):
        super().__init__(window)
        self.window_ = window
        self.go = None
        self.setWindowTitle("Como usar o Studio")
        self.resize(880, 580)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 18, 18, 18)
        lay.setSpacing(18)
        self.list = QListWidget()
        self.list.setFixedWidth(232)
        for name in TOPICS:
            self.list.addItem(name + ("   ✓" if name in guia.seen(window.lib) else ""))
        lay.addWidget(self.list)
        side = QVBoxLayout()
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        side.addWidget(self.area, 1)
        self.act = btn("", self.start, "primary")
        self.tour = btn("Mostrar na tela", self.follow, "", "Aponta cada botão e espera você usar")
        watch = getattr(window, "watch", None)
        if watch:
            auto = QCheckBox("Explicar cada tela na primeira vez")
            auto.setChecked(watch.on)
            auto.toggled.connect(watch.turn)
            again = btn("Explicar tudo de novo", lambda: (watch.again(), auto.setChecked(True), again.setText("Pronto")), "quiet")
            side.addLayout(line(auto, None, text("F1 explica a tela aberta", "muted"), again))
        side.addLayout(line(self.tour, btn("Ajuda completa", lambda: window.manual(self)), None, btn("Fechar", self.reject), self.act))
        lay.addLayout(side, 1)
        self.list.currentRowChanged.connect(lambda n: self.show_topic(list(TOPICS)[n]))
        self.list.setCurrentRow(list(TOPICS).index(topic))

    def show_topic(self, name):
        self.topic = name
        self.tour.setText("Refazer na tela" if name in guia.seen(self.window_.lib) else "Mostrar na tela")
        why, steps, label, _, needs = TOPICS[name]
        done = progress(self.window_.lib) if name == "Primeiros passos" else [False] * len(steps)
        host = QWidget()
        host.setObjectName("clear")
        lay = QVBoxLayout(host)
        lay.setSpacing(14)
        lay.addWidget(text(name, "headline"))
        lay.addWidget(text(why, "muted", True))
        for n, (step, ok) in enumerate(zip(steps, done), 1):
            row = QHBoxLayout()
            row.setSpacing(12)
            mark = text("✓" if ok else str(n), "section")
            mark.setFixedWidth(22)
            row.addWidget(mark)
            row.addWidget(text(step, "muted" if ok else "", True), 1)
            lay.addLayout(row)
        if name == "Primeiros passos":
            # O botão leva sempre ao primeiro passo que falta.
            self.go, label = next(
                ((fn, title) for (fn, title), ok in zip(
                    (("new_project", "Criar um projeto"), ("settings", "Ligar a IA"), ("create_art", "Pedir uma arte")), done
                ) if not ok),
                (None, ""),
            )
            needs = self.go == "create_art"
        else:
            self.go = TOPICS[name][3] or None
        blocked = needs and self.window_.scope <= 0
        if blocked:
            lay.addWidget(text("Abra um projeto à esquerda para fazer isto.", "muted", True))
        lay.addStretch()
        self.area.setWidget(host)
        self.act.setText(label)
        self.act.setVisible(bool(self.go))
        self.act.setEnabled(not blocked)

    def follow(self):
        guide = partial(guia.start, self.window_, self.topic)
        self.reject()
        # Só depois que esta janela fechar, para o balão aparecer na principal.
        QTimer.singleShot(0, self.window_, guide)

    def start(self):
        self.accept()


def open_tutorial(window, topic="Primeiros passos"):
    d = Tutorial(window, topic)
    go = d.exec() and d.go
    d.deleteLater()
    if go:
        getattr(window, go)()


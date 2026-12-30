"""Explicações de cada tela. Aparecem sozinhas na primeira vez que a tela abre e voltam com F1."""

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLabel, QMenu, QPushButton

from savepoint.guia import MAIN, Guide, field

SEEN = "dicas-vistas"
OFF = "desligado"


def exact(*names):
    """Botão visível com um destes textos, sem confundir Animar com Animar no boneco 3D."""
    def find(win):
        found = [b for b in win.findChildren(QPushButton) if b.isVisible()]
        return next((b for s in names for b in found if b.text() == s), None)

    return find


def confirming(win):
    """Botão que conclui uma janela de campos."""
    box = win.findChild(QDialogButtonBox)
    return box or next((b for b in win.findChildren(QPushButton) if b.isVisible() and b.objectName() == "primary"), None)


def whole(win):
    return win


def tip(target, title, why):
    return dict(where="", target=target, title=title, why=why, opens=None, done=None, needs_project=False)


def cls(name):
    return lambda w, main: type(w).__name__ == name


def named(*starts):
    return lambda w, main: w is not main and w.windowTitle().startswith(starts)


def home(test):
    return lambda w, main: w is main and test(main)


def picked(main):
    return next((i for i in main.visible_cards if i["id"] == main.key), None) or {}


def reviewing(main):
    it = picked(main)
    return main.scope > 0 and bool(it.get("thumb")) and main.group(it) == "Em revisão"


side = lambda w: w.side.parentWidget()

# Nome da tela: quando ela vale e o que explicar. As mais específicas vêm antes.
SCREENS = {
    # Tela principal
    "Estudos universais": (home(lambda m: m.scope == -1 and bool(m.lib.projects())), [
        tip(field("scroller"), "Estudos de arte", "Aqui ficam técnicas de desenho e animação. O Studio escolhe as certas para cada pedido e manda junto. Você não precisa fazer nada."),
        tip(side, "Leia e use", "Clique num estudo para ler. Usar em um pedido obriga a IA a seguir aquele estudo."),
    ]),
    "Minha biblioteca": (home(lambda m: m.scope == 0), [
        tip(field("scroller"), "Só sua", "Guarde aqui referências e notas que servem para todos os jogos. Elas não vão junto quando você exporta um projeto."),
    ]),
    "Projeto do kit": (home(lambda m: m.scope > 0 and bool(m.lib.kit(m.scope))), [
        tip(exact("Kit de interface", "Kit"), "Projeto de interface", "Este projeto guarda as peças da interface. Clique aqui para ver o que falta e pedir cada uma."),
        tip(field("sections"), "Onde as peças chegam", "A peça nova aparece em Para revisar. Aprove o Painel primeiro: ele vira o modelo das outras."),
    ]),
    "Projeto": (home(lambda m: m.scope > 0), [
        tip(field("heading"), "Este é o seu projeto", "Tudo que você fizer para este jogo fica aqui: personagens, animações, ícones e notas."),
        tip(exact("Pedir arte"), "Pedir arte", "Você descreve, o Studio escreve o pedido e a sua IA desenha."),
        tip(exact("Animar"), "Animar", "Faz a arte se mexer. Abra o menu e pare o mouse em cada opção para saber o que ela faz."),
        tip(exact("Personagens"), "Personagens", "Junta as poses e as direções de cada personagem e mostra o que falta."),
        tip(exact("Adicionar"), "Já tem arte pronta?", "Traga a imagem por aqui, ou arraste o arquivo para a janela."),
        tip(exact("Desenhar"), "Desenhar à mão", "Abre o ateliê em branco ou o desenho por letras."),
        tip(field("sections"), "Tudo separado", "Arte nova chega em Para revisar. Aprovadas guarda o que você aceitou, e Personagens separa por nome."),
        tip(exact("Conexões"), "Ligue a sua IA", "Quem desenha é a IA que você já usa. É só uma vez, e fica em Conexões."),
    ]),
    "Pedido esperando": (home(lambda m: m.scope > 0 and picked(m).get("purpose") == "Pedido"), [
        tip(exact("Mandar de novo"), "Pedido aberto", "Ele espera a arte. Se a sua IA está ligada ao Studio, ela entrega e o pedido se resolve sozinho."),
        tip(exact("Trazer a arte pronta"), "Fez em outra IA?", "Traga a arte por aqui. O pedido se resolve e os quadros são separados."),
    ]),
    "Arte para revisar": (home(reviewing), [
        tip(exact("Aprovar"), "Chegou arte nova", "Gostou? Aprove. Só arte aprovada serve de modelo para os próximos pedidos."),
        tip(exact("Marcar erros"), "Um detalhe errado?", "Circule o defeito e escreva o que é. A IA conserta só aquele pedaço."),
        tip(exact("Refazer tudo"), "Saiu tudo errado?", "Manda o mesmo pedido de novo, com o que você apontar."),
    ]),
    "Animação escolhida": (home(lambda m: m.scope > 0 and picked(m).get("category") == "Animação"), [
        tip(exact("Revisar"), "Ache o quadro errado", "Mostra os quadros vizinhos juntos e o caminho da mão ou do pé."),
        tip(exact("Passar a limpo"), "Mais qualidade", "Cada quadro é redesenhado sozinho, em tamanho cheio, com o acabamento da arte aprovada."),
        tip(exact("Editar arte"), "Tempo e retoques", "Abre os quadros no ateliê. Lá você muda a velocidade e corrige à mão."),
        tip(exact("Salvar"), "Leve o arquivo", "Salva a animação em GIF."),
    ]),
    "Aba Personagens": (home(lambda m: m.scope > 0 and m.section() == "Personagens" and bool(m.folders) and not m.person), [
        tip(field("scroller"), "Uma pasta por personagem", "Clique em um para ver só as artes dele. Arte com o nome dele no começo do título entra sozinha."),
    ]),
    # Projeto e fichas
    "Novo projeto": (named("Novo projeto"), [
        tip(field("title"), "O que é um projeto", "É a pasta de um jogo. Dê o nome do jogo aqui."),
        tip(field("notes"), "Estilo do jogo", "Conte cores, traço e clima. Exemplo: pixel art, contorno escuro, cores quentes. Vai junto em todos os pedidos, e dá para mudar depois."),
        tip(exact("Criar projeto"), "Crie", "O projeto abre em seguida, e eu mostro o que tem nele."),
    ]),
    "Estilo do projeto": (named("Estilo do projeto"), [
        tip(field("notes"), "Estilo do jogo", "O que estiver aqui vai junto em todos os pedidos deste projeto."),
    ]),
    "Nova nota": (named("Nova nota"), [
        tip(field("notes"), "Uma nota", "Guarde ideias, regras do jogo ou links. Ela fica no projeto, ao lado das artes."),
    ]),
    "Dados da ficha": (named("Editar ficha"), [
        tip(field("title"), "Nome", "Comece pelo nome do personagem, como “Lia • correr”. Assim ela entra na pasta dele."),
        tip(field("state"), "Situação", "Aprovado serve de modelo para os pedidos. Em revisão ainda espera você decidir."),
    ]),
    "Copiar ficha": (named("Copiar ficha"), [
        tip(whole, "Copiar para outro lugar", "Escolha o projeto de destino. A ficha daqui continua igual."),
    ]),
    "Compartilhar projeto": (named("Compartilhar projeto"), [
        tip(whole, "Levar o projeto", "Vira um arquivo só, para guardar ou mandar para alguém. Do outro lado, use Importar."),
    ]),
    "Buscar em tudo": (named("Buscar em"), [
        tip(whole, "Busca geral", "Escreva e os resultados aparecem na hora, de todos os projetos e estudos. Dois cliques abrem a ficha."),
    ]),
    # Pedidos
    "Pedido por letras": (lambda w, main: type(w).__name__ == "Creation" and w.letters, [
        tip(field("way"), "Pixel art por letras", "A IA escreve o desenho em texto: cada letra é um pixel de uma cor. Sai pixel art de verdade, sem borrão."),
        tip(field("grid_box"), "Tamanho, cores e quadros", "Item fica bom em 32 × 32. Personagem pede mais. Comece com 1 quadro parado e só depois peça o andar."),
        tip(field("provider"), "Quem escreve", "Nos testes, o Claude foi melhor aqui. Qualquer outra IA de texto também serve."),
    ]),
    "Pedido de arte": (cls("Creation"), [
        tip(field("way"), "Como a arte vai ser feita", "Pintada serve para personagem e cenário com detalhe. Por letras serve para ícone, item e pixel art pequena."),
        tip(field("goal"), "Descreva o que quer ver", "Diga a vista, a ação e o que não pode mudar. O que você não escrever fica de fora."),
        tip(field("refs"), "Imagens de apoio", "Marque até três se quiser que a IA siga alguma. Sem marcar nada, ela cria do zero."),
        tip(field("write"), "Passo 1: monte o texto", "O Studio junta a sua descrição com os estudos que combinam. Nada é enviado ainda."),
        tip(field("go"), "Passo 2: mande", "Escolha a IA acima. Nos testes, o GPT foi melhor em imagem e o Claude em letras. Automático precisa ligar a IA uma vez. Manual não precisa: você copia e traz."),
    ]),
    "Levar para outra IA": (named("Levar para outra IA"), [
        tip(whole, "Leve e traga", "Siga os passos na ordem. Ao trazer a arte, o pedido se resolve sozinho e ela entra em Para revisar."),
    ]),
    "De qual pedido": (named("De qual pedido"), [
        tip(whole, "Um pedido estava esperando", "Escolha o pedido desta arte. Assim ele sai da espera e os quadros são separados."),
    ]),
    "Ligar a sua IA": (named("Ligar a sua IA"), [
        tip(whole, "Uma vez só", "Clique em Ligar na IA que você tem. Para outra, copie o guia e cole no chat dela. Sem ligar nada, use Manual na hora de pedir."),
    ]),
    "Agentes e pedidos": (named("Agentes e pedidos"), [
        tip(whole, "O que a IA pode ver", "Aqui você libera ou bloqueia este projeto para a sua IA e cancela pedidos que ficaram parados."),
    ]),
    "Conexões": (named("Conexões"), [
        tip(exact("Ver como ligar"), "Ligue a sua IA", "Mostra quem já está ligado e liga o GPT ou o Claude com um clique."),
        tip(exact("Abrir pasta de dados"), "Suas artes", "Tudo fica só neste computador, nesta pasta."),
    ]),
    # Animação
    "Boneco 3D": (cls("PuppetDialog"), [
        tip(field("actions"), "O que é o boneco", "Ele mostra à IA a posição do corpo em cada quadro. Escolha aqui o que o personagem vai fazer."),
        tip(field("count"), "Quantos desenhos", "Quatro ou seis bastam para a maioria. Mais desenhos deixam suave, mas dão mais chance de erro."),
        tip(field("stage"), "Vista e pose", "Arraste o fundo para girar. Arraste um ponto para mexer no braço, na perna ou na cabeça."),
        tip(field("play"), "Veja antes", "Toque para ver o movimento. O número ao lado é o tempo de cada desenho: menor é mais rápido."),
        tip(exact("Pedir a animação"), "Peça a animação", "O pedido já sai com a guia e o seu personagem marcados."),
    ]),
    "Passar a limpo": (cls("CleanDialog"), [
        tip(field("strip"), "Um quadro por vez", "A animação pronta vira rascunho. Escolha aqui o quadro que vai ser redesenhado."),
        tip(field("one"), "Peça o primeiro", "Ele sai em tamanho cheio, com o acabamento da arte aprovada. Aprove antes de pedir os outros."),
        tip(field("rhythm"), "Ritmo", "Golpe segura o preparo e o impacto. Respiração segura as pontas. O número é o tempo de cada quadro."),
        tip(exact("Guardar animação"), "Guarde", "Cria uma animação nova, com chão e cabeça alinhados. A antiga não muda."),
    ]),
    "Revisar movimento": (cls("ReviewDialog"), [
        tip(field("view"), "Vizinhos por baixo", "O quadro anterior e o próximo aparecem fraquinhos. Se algo pula de lugar, você vê aqui."),
        tip(field("flip"), "Folhear", "Troca rápido entre os quadros, como num caderno."),
        tip(field("tracing"), "Marcar caminho", "Marque e clique na mão ou no pé em cada quadro. O Studio avisa qual fugiu da curva."),
        tip(exact("Marcar erros"), "Achou o erro?", "Vá direto marcar o defeito neste quadro."),
    ]),
    "Marcar erros": (cls("ErrorsDialog"), [
        tip(field("view"), "Circule o defeito", "Arraste em volta do erro. Pode marcar vários, em quadros diferentes."),
        tip(field("empty"), "Diga o que é", "Cada círculo ganha um campo aqui. Escreva curto, como “falta o losango dourado”."),
        tip(field("who"), "Quem corrige", "IA de imagem redesenha o pedaço. IA de código conserta mexendo nos pixels."),
        tip(field("send"), "Peça a correção", "Só o que está dentro dos círculos muda. A arte de agora continua guardada."),
    ]),
    "Montagem de vídeo": (cls("Montage"), [
        tip(exact("+ Vídeo"), "Comece pelo vídeo", "Abra um vídeo do seu computador. O Studio mostra todos os quadros dele."),
        tip(field("raw"), "Escolha os quadros", "Dois cliques num quadro mandam ele para a sua sequência, embaixo."),
        tip(field("timeline"), "Sua sequência", "Aqui você muda a ordem e o tempo de cada quadro."),
        tip(exact("Abrir no ateliê →"), "Continue no ateliê", "Lá você corrige e salva a animação no projeto."),
    ]),
    "Guias 2D": (cls("PoseDialog"), [
        tip(field("library"), "Poses prontas", "É o jeito antigo, com um boneco chapado. O Boneco 3D costuma dar resultado melhor."),
        tip(field("listing"), "Monte a sequência", "As poses que você adicionar entram aqui, na ordem."),
    ]),
    "Planejar por texto": (cls("Director"), [
        tip(field("goal"), "Descreva o movimento", "Escreva a ação e clique em Montar movimento. O Studio divide em fases."),
        tip(field("strip"), "Fases do movimento", "Cada fase vira um desenho. Clique numa para ajustar a pose ou usar uma arte pronta."),
        tip(field("accept_plan"), "Aprove o plano", "Só depois disso os pedidos são criados."),
    ]),
    "Preparar poses": (named("Preparar poses"), [
        tip(whole, "Poses para vídeo", "Dê dois cliques nas artes, na ordem do movimento. O Studio exporta as imagens e o texto para usar num gerador de vídeo."),
    ]),
    "Dividir folha": (named("Dividir folha"), [
        tip(whole, "Separar os quadros", "Diga quantas colunas e linhas a folha tem. As linhas amarelas precisam cair entre os desenhos."),
    ]),
    "Escolher na folha": (named("Escolher uma pose"), [
        tip(whole, "Qual quadro usar", "Esta imagem tem vários desenhos. Diga colunas e linhas e escolha um."),
    ]),
    # Personagens e jogo
    "Personagens": (cls("Cast"), [
        tip(exact("Novo personagem"), "Um personagem por vez", "Crie com o nome dele, ou use Pôr fichas prontas para juntar artes que você já tem."),
        tip(field("area"), "O que já tem e o que falta", "Cada linha é uma ação e cada coluna, uma direção. Clique em + Falta para pedir, espelhar ou usar uma arte pronta."),
        tip(field("fresh"), "Outra roupa ou cor", "Nova versão faz a mesma personagem diferente, sem mexer na original."),
        tip(field("play"), "Teste", "Anda com ele numa prévia, do tamanho que vai ter no jogo."),
        tip(field("ready"), "Leve para o jogo", "Cria uma pasta para Godot, Unity ou outra engine, com um LEIA-ME."),
    ]),
    "Pôr fichas prontas": (cls("Gather"), [
        tip(whole, "Junte as artes dele", "Marque as fichas deste personagem e diga o que cada uma faz e para onde olha."),
    ]),
    "Pôr num personagem": (named("Pôr num personagem"), [
        tip(whole, "De quem é esta arte", "Escolha o personagem ou escreva um nome novo. Diga a ação e a direção, e ela entra na tabela dele."),
    ]),
    "Nova versão": (cls("NewLook"), [
        tip(field("kinds"), "O que muda", "Escolha se é cor, roupa, cabelo ou outra coisa. Mudar só a cor não gasta pedido de IA."),
    ]),
    "Momento do golpe": (cls("Hits"), [
        tip(field("list"), "Quando acerta", "Marque o quadro em que o golpe encosta. Essa informação vai para o jogo."),
    ]),
    "Testar no jogo": (cls("Trial"), [
        tip(field("screen"), "Ande com ele", "Clique na cena e use as setas ou WASD. J ou X ataca. Espaço pula na plataforma."),
        tip(field("kind"), "Tipo de jogo", "Muda a câmera e a cena. Embaixo ficam tela, tamanho, velocidade e multidão."),
        tip(field("store"), "Gostou das medidas?", "Guarde, e os próximos pedidos já saem com esse tipo, tela e altura."),
    ]),
    "Ficha do jogo": (named("Ficha do jogo"), [
        tip(whole, "Conte como é o jogo", "Escolha o tipo e as medidas aparecem sozinhas. O Studio usa isso nos testes e nos pedidos."),
    ]),
    "Folha de ícones": (named("Folha de ícones"), [
        tip(whole, "Todos os ícones juntos", "Marque os que entram. Sai uma imagem com todos e um arquivo para cada um."),
    ]),
    # Ateliê, letras, pixels e cores
    "Ateliê": (cls("Editor"), [
        tip(field("tools_rail"), "Ferramentas", "Lápis, borracha, balde, seleção e formas. Pare o mouse em cima para ver o nome e o atalho."),
        tip(field("view"), "Tela", "Ctrl e a roda do mouse aproximam. Espaço e arrastar movem. O botão direito pega uma cor do desenho."),
        tip(field("surface"), "Cor", "Arraste aqui para escolher a cor. A faixa embaixo muda o tom."),
        tip(field("stack"), "Camadas", "Separe contorno, cor e luz. Assim você corrige uma sem estragar a outra."),
        tip(field("anim_button"), "Animação", "Mostra os quadros embaixo, com o tempo de cada um. Todos põe o mesmo tempo em todos."),
        tip(exact("Exportar"), "Exportar", "Salva em PNG, GIF ou Aseprite, ou abre em outro programa de desenho."),
        tip(exact("Salvar versão"), "Salve", "Cria uma ficha nova e mantém a anterior."),
    ]),
    "Nova tela": (named("Novo documento"), [
        tip(whole, "Tamanho da tela", "Escolha um tamanho pronto na lista ou escreva o seu. Fundo transparente é o certo para jogo."),
    ]),
    "Outro programa": (named("Abrir em outro programa"), [
        tip(whole, "Use o seu programa", "Escolha uma vez o Photoshop, o Krita ou outro. Salve no mesmo arquivo e traga de volta em Arquivo."),
    ]),
    "Partes do desenho": (cls("Parts"), [
        tip(field("tree"), "Dê nome às partes", "Selecione um pedaço no desenho e crie uma parte. Isso ajuda a trocar cor sem misturar."),
    ]),
    "Escolher arte para letras": (named("Qual arte vai virar letras"), [
        tip(whole, "Escolha a arte", "Ela vira pixel art em letras. A original não muda."),
    ]),
    "Letras": (cls("LettersDialog"), [
        tip(exact("Passar uma arte para letras…"), "Comece por aqui", "Uma arte pronta vira pixel art. É o que dá o melhor resultado em personagem."),
        tip(field("rows"), "Cada letra é um pixel", "Troque uma letra e o desenho ao lado muda na hora. O ponto fica vazio."),
        tip(field("palette_box"), "Cores", "Clique numa cor para trocar em todo o desenho."),
        tip(field("keep"), "Guarde", "Vai para o projeto como ficha nova."),
    ]),
    "Ajustar pixels": (cls("SnapDialog"), [
        tip(whole, "Pixels do mesmo tamanho", "Arruma arte de IA que parece pixel art, mas tem quadradinhos tortos. Em arte pintada, tira detalhe."),
        tip(field("pixel"), "Tamanho do pixel", "Deixe em Automático. Se ficar grosseiro, diminua. Se ficar borrado, aumente."),
        tip(field("keep"), "Guarde", "Cria uma ficha nova. Compare com a original antes de aprovar."),
    ]),
    "Mudar cores": (cls("DyeDialog"), [
        tip(field("view"), "Clique na parte", "A parte que você clicar fica acesa. Só ela muda de cor."),
        tip(field("light"), "Escolha a cor", "Clique numa cor acima. Aqui você deixa mais clara ou mais escura."),
        tip(field("before"), "Compare", "Segure para ver como era."),
        tip(field("save"), "Crie", "Sai uma ficha nova. Não usa IA e a original não muda."),
    ]),
    "Novo kit": (named("Novo kit de interface"), [
        tip(whole, "Botões e painéis iguais", "O kit faz as peças da interface no mesmo estilo. Escolha um começo pronto ou descreva o seu."),
    ]),
    "Kit": (cls("Kit"), [
        tip(lambda w: w.cells["Painel"], "Comece pelo painel", "Peça e aprove esta peça primeiro. Ela vira o modelo de estilo das outras."),
        tip(field("area"), "Uma peça por vez", "Clique só nas que o seu jogo usa."),
        tip(exact("Exportar o kit"), "Leve para o jogo", "Sai uma pasta com cada peça e uma folha com todas."),
    ]),
    "Tutoriais pessoais": (named("Tutoriais pessoais"), [
        tip(whole, "Lista de aulas", "É um índice de tutoriais da internet. Abrir fonte leva ao site do autor."),
    ]),
}
# Na tela principal, o que é mais específico fala depois do geral.
AFTER = {"Pedido esperando": "Projeto", "Arte para revisar": "Projeto", "Animação escolhida": "Projeto", "Aba Personagens": "Projeto"}

# O que faz cada opção dos menus.
MENUS = {
    "Boneco 3D de poses…": "O caminho principal. Escolha a ação e a IA desenha seu personagem naquele movimento.",
    "Abrir quadros, GIF ou Aseprite…": "Você já tem os desenhos separados e quer juntar numa animação.",
    "Dividir folha de sprites…": "Uma imagem só com vários quadros. O Studio separa cada um.",
    "Montar a partir de vídeo…": "Escolhe os melhores quadros de um vídeo e monta a animação.",
    "Personagens…": "Poses e direções de cada personagem, e o que falta.",
    "Outros jeitos": "Caminhos mais antigos ou para casos específicos.",
    "Planejar por texto…": "Descreva o movimento e revise fase por fase antes de pedir.",
    "Preparar imagens aprovadas…": "Põe suas poses em ordem para usar num gerador de vídeo.",
    "Guias 2D antigas…": "O boneco chapado das primeiras versões.",
    "Imagens…": "Traz arte ou referência do seu computador.",
    "Nota…": "Guarda uma ideia ou regra em texto.",
    "Estudos em texto…": "Importa seus resumos de aulas.",
    "Tela em branco…": "Abre o ateliê para desenhar à mão.",
    "Pixel art por letras…": "Cada letra vira um pixel. Bom para ícones e para reduzir uma arte pronta.",
    "Projeto…": "Uma pasta para um jogo, com as artes e o estilo dele.",
    "Kit de interface…": "Botões, painéis e barras no mesmo estilo.",
    "Tutoriais pessoais…": "Sua lista de aulas da internet.",
    "Estilo do projeto…": "Cores, traço e clima que vão em todos os pedidos.",
    "Agentes e pedidos…": "O que a sua IA pode ver e os pedidos parados.",
    "Ficha do jogo…": "Tipo de jogo, tamanho da tela e altura do personagem.",
    "Folha de ícones para o jogo…": "Junta os ícones aprovados numa imagem para a engine.",
    "Exportar projeto…": "Guarda o projeto num arquivo só, para copiar ou mandar.",
    "Excluir projeto…": "Apaga o projeto e as artes dele. Não tem volta.",
    "Nome, estado e notas…": "Muda o nome, a situação e as anotações desta ficha.",
    "Passar para letras…": "Transforma esta arte em pixel art, letra por letra.",
    "Linha do tempo…": "Abre no ateliê já com os quadros embaixo.",
    "Planejar animação por texto…": "Descreva o movimento e revise fase por fase.",
    "Pôr num personagem…": "Diz de quem é a arte, o que ele faz e para onde olha.",
    "Achar cores parecidas": "Ordena as fichas pelas cores mais próximas desta.",
    "Copiar para…": "Põe uma cópia em outro projeto.",
    "Excluir…": "Apaga esta ficha. Não tem volta.",
}


class Card(QLabel):
    """Cartão ao lado do menu. Mostra todas as opções na primeira vez e depois só a que está sob o mouse."""

    def __init__(self, menu):
        super().__init__(menu, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint)
        self.menu = menu
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setTextFormat(Qt.TextFormat.RichText)
        self.setWordWrap(True)
        self.setFixedWidth(330)
        self.setStyleSheet("background:#2f3138;color:#eeece7;border:2px solid #f2b84b;padding:12px;font-size:13px;")
        self.first_now = False
        menu.aboutToShow.connect(lambda: QTimer.singleShot(0, self.open))
        menu.aboutToHide.connect(self.hide)
        menu.hovered.connect(self.point)

    def lines(self, actions):
        return "".join(
            f"<p style='margin:0 0 8px 0'><b style='color:#ffd589'>{a.text().rstrip('…')}</b><br>{MENUS[a.text()]}</p>"
            for a in actions if a.text() in MENUS
        )

    def open(self):
        watch, name = Watch.last, "menu:" + self.menu.actions()[0].text()
        if watch is None or not watch.on:
            return
        if name in watch.seen() and not self.first_now:
            return
        if self.menu.isVisible():
            self.first_now = True
            watch.mark(name)
            self.show_text(self.lines(self.menu.actions()))

    def point(self, action):
        if action not in self.menu.actions():
            # O Qt repete aqui o aviso da lista de dentro, que já tem o próprio cartão.
            return self.hide()
        self.first_now = False
        if action.menu():
            # A outra lista abre neste lugar, com o próprio cartão.
            return self.hide()
        self.show_text(self.lines([action]), action)

    def show_text(self, said, action=None):
        if not said or not self.menu.isVisible():
            return self.hide()
        self.setText(said)
        # A altura mínima anterior entra na conta do Qt: sem zerar, o cartão cresce e nunca volta.
        self.setMinimumHeight(0)
        self.setFixedHeight(self.heightForWidth(self.width()))
        room = self.menu.screen().availableGeometry()
        box = self.menu.geometry()
        x = box.right() + 8
        if x + self.width() > room.right():
            # Numa lista de dentro, pula também a de fora, para não cobrir as opções dela.
            opened = [m.geometry().left() for m in QApplication.topLevelWidgets() if isinstance(m, QMenu) and m.isVisible()]
            x = min([box.left(), *opened]) - self.width() - 8
        y = box.top() + (self.menu.actionGeometry(action).top() if action else 0)
        if x < room.left():
            # Sem espaço dos dois lados, fica embaixo da lista, ou em cima dela.
            x = min(box.left(), room.right() - self.width())
            y = box.bottom() + 8
            if y + self.height() > room.bottom():
                y = box.top() - self.height() - 8
        self.move(QPoint(max(room.left(), x), max(room.top(), min(y, room.bottom() - self.height()))))
        self.show()


class Tip(Guide):
    """Explicação de uma tela só. Fechar a tela ou sair conta como visto."""

    def __init__(self, watch, key, win):
        self.watch, self.win = watch, win
        super().__init__(watch.window_, key, SCREENS[key][1])

    def place(self, name):
        from shiboken6 import isValid

        return self.win if isValid(self.win) and self.win.isVisible() else None

    def after(self):
        return len(self.steps)

    def draw(self, *args):
        super().draw(*args)
        self.bubble.quit.setText("Já sei")

    def tick(self):
        win = self.place("")
        if win is not None and self.n < len(self.steps):
            target = self.steps[self.n]["target"](win)
            if target is None or not target.isVisible():
                # Nesta situação o botão não existe. Passa para o próximo.
                return self.go(self.n + 1)
        super().tick()

    def back(self):
        for n in range(self.n - 1, -1, -1):
            target = self.steps[n]["target"](self.win)
            if target is not None and target.isVisible():
                return self.go(n)

    def finish(self):
        self.watch.mark(self.topic)

    def leave(self):
        self.finish()
        self.stop()

    def stop(self):
        super().stop()
        if self.watch.tip is self:
            self.watch.tip = None


class Watch(QObject):
    """Percebe a tela que abriu e explica uma vez. F1 explica de novo."""

    last = None

    def __init__(self, window):
        super().__init__(window)
        self.window_, self.tip = window, None
        window.watch = self
        Watch.last = self
        self.timer = QTimer(self, interval=350)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        QApplication.instance().installEventFilter(self)

    @property
    def path(self):
        return self.window_.lib.root / SEEN

    def seen(self):
        return set(self.path.read_text("utf8").splitlines()) if self.path.exists() else set()

    def mark(self, *names):
        self.path.write_text("\n".join(sorted(self.seen() | set(names))), "utf8")

    @property
    def on(self):
        return OFF not in self.seen()

    def turn(self, on):
        rows = self.seen() - {OFF} if on else self.seen() | {OFF}
        self.path.write_text("\n".join(sorted(rows)), "utf8")
        if not on and self.tip:
            self.tip.stop()

    def again(self):
        """Esquece o que já foi visto e volta a explicar tudo."""
        self.path.write_text("", "utf8")

    def screens(self, win):
        return [k for k, (test, _) in SCREENS.items() if test(win, self.window_)]

    def current(self):
        """Janela em que a pessoa está, ou None quando há um menu ou um aviso aberto."""
        if QApplication.activePopupWidget():
            return None
        return QApplication.activeModalWidget() or (self.window_ if self.window_.isVisible() else None)

    def tick(self):
        guide = getattr(self.window_, "guide", None)
        if self.tip or not self.on or (guide and guide.bubble is not None):
            return
        win = self.current()
        if win is None:
            return
        seen = self.seen()
        for key in self.screens(win):
            if key not in seen and AFTER.get(key, key) in seen | {key}:
                self.tip = Tip(self, key, win)
                return

    def explain(self):
        """F1: a explicação mais específica da tela em que a pessoa está."""
        win = self.current()
        found = self.screens(win) if win else []
        if not found:
            return False
        for old in (self.tip, getattr(self.window_, "guide", None)):
            if old:
                old.stop()
        special = [k for k in found if k in AFTER and k not in self.seen()]
        self.tip = Tip(self, (special or found)[0], win)
        return True

    def covered(self, win):
        """Tela que um guia de Ajuda já explicou não se explica outra vez."""
        if win is not self.window_:
            self.mark(*(k for k in self.screens(win) if k not in self.seen()))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_F1 and not event.isAutoRepeat():
            return self.explain()
        return False


def watch(window):
    return getattr(window, "watch", None) or Watch(window)

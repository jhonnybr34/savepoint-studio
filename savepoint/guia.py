"""Guia na tela: aponta o próximo botão, espera a pessoa usar e segue. Nunca impede de clicar em outro lugar."""

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QPushButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from savepoint.widgets import btn, line, text

MAIN = "Studio"
SEEN = "guia-visto"


def named(*starts):
    """Botão visível que começa com um destes textos, na ordem dada."""
    def find(win):
        found = [b for b in win.findChildren(QPushButton) if b.isVisible()]
        return next((b for s in starts for b in found if b.text().startswith(s)), None)

    return find


def field(name):
    return lambda win: getattr(win, name, None)


def step(where, target, title, why, opens=None, done=None, needs_project=False):
    return dict(where=where, target=target, title=title, why=why, opens=opens, done=done, needs_project=needs_project)


def end(why):
    return step(MAIN, named("Ajuda"), "É isso", why + " Para refazer este ou ver outro assunto, clique em Ajuda.")


ORDER = [
    step(MAIN, named("Pedir arte"), "Peça uma arte", "Clique aqui para abrir o pedido.", opens="Creation"),
    step("Creation", field("way"), "Escolha o jeito",
         "Pintada serve para arte com muito detalhe. Pixel art por letras serve para ícone, item e personagem pequeno."),
    step("Creation", field("name"), "Dê um nome", "É o nome da ficha que vai aparecer no projeto.",
         done=lambda w: len(w.name.text().strip()) > 2 and not w.name.hasFocus()),
    step("Creation", field("goal"), "Descreva o que quer ver",
         "Escreva só o que deve aparecer. O que você não escrever fica de fora."),
    step("Creation", field("refs"), "Imagens de apoio",
         "Marque até três se quiser que a IA siga alguma. Sem marcar nada, ela cria do zero."),
    step("Creation", field("write"), "Monte o pedido",
         "Clique aqui. O Studio junta sua descrição com os estudos que combinam.",
         done=lambda w: bool(w.prompt.toPlainText().strip())),
    step("Creation", field("go"), "Mande quando quiser",
         "Leia o texto e clique aqui. Em cima dele você escolhe a IA. Se só está olhando, feche a janela: nada é enviado."),
    step(MAIN, field("sections"), "Onde a arte chega",
         "A arte pronta aparece em Para revisar. Aprovadas guarda o que você aceitou, e Personagens separa por nome."),
    step(MAIN, lambda w: w.side.parentWidget(), "Detalhes da arte",
         "Clique numa arte e use este lado: aprovar, marcar erros, refazer, mudar cores, ajustar pixels e salvar."),
]
CAST = step(MAIN, named("Personagens", "Animar"), "Abra Personagens",
            "Aqui ficam as poses e direções de cada personagem. Em janela pequena, está dentro de Animar.",
            opens="Cast", needs_project=True)

# Um guia por assunto, com os mesmos nomes que aparecem em Ajuda.
TOURS = {
    "Primeiros passos": [
        step(MAIN, None, "Vamos fazer juntos?",
             "Vou apontar cada lugar e esperar você. Dá para clicar no que quiser no meio do caminho e sair quando quiser."),
        step(MAIN, named("Conexões"), "Primeiro, ligue a sua IA",
             "Quem desenha é a IA que você já usa. Ligada, ela devolve a arte aqui sozinha. Clique em Conexões.", opens="Conexões"),
        step("Conexões", named("Ver como ligar"), "Veja os passos",
             "Clique aqui. Mostra o que fazer no GPT, no Claude e em outra IA.", opens="Ligar a sua IA"),
        step("Ligar a sua IA", named("Ligar o", "Copiar o guia"), "Ligue com um clique",
             "Clique em Ligar na IA que você tem. Aqui aparece Ligado. Para outra IA, copie o guia e cole no chat dela. "
             "Não quer ligar? Use Manual na hora de pedir. Feche as duas janelas para seguir."),
        step(MAIN, named("Novo"), "Crie um projeto",
             "Clique em Novo e escolha Projeto. Cada jogo fica no seu, com as artes separadas.", opens="Novo projeto"),
        step("Novo projeto", field("notes"), "Nome e estilo",
             "Dê um nome e escreva aqui o estilo do jogo: cores, traço e clima. Ele vai junto em todos os pedidos. Depois clique em Salvar."),
        end("Daqui em diante, cada tela se explica na primeira vez que você abrir. Aperte F1 para ver de novo."),
    ],
    "Pedir uma arte": [*ORDER, end("O pedido some da lista quando a arte chega.")],
    "Ateliê": [
        step(MAIN, named("Desenhar"), "Abra o ateliê",
             "Clique em Desenhar e em Tela em branco, e escolha o tamanho. Para mexer numa arte pronta, use Editar arte.", opens="Editor"),
        step("Editor", field("tools_rail"), "Ferramentas",
             "Lápis, borracha, balde, seleção e formas. Pare o mouse em cima para ver o nome e o atalho."),
        step("Editor", field("view"), "Tela",
             "Desenhe aqui. A roda do mouse aproxima, Espaço e arrastar movem, e o botão direito copia uma cor do desenho."),
        step("Editor", field("surface"), "Cor", "Arraste aqui para escolher a cor. A faixa muda o tom."),
        step("Editor", field("stack"), "Camadas",
             "Separe contorno, cor e luz em camadas. Assim você corrige uma sem estragar a outra."),
        step("Editor", field("anim_button"), "Animar aqui", "Mostra os quadros embaixo, para animar à mão."),
        step("Editor", named("Salvar versão"), "Salve",
             "Guarda uma ficha nova e mantém a anterior. Depois volte pela Biblioteca."),
        end("Ctrl+Z desfaz dentro do ateliê."),
    ],
    "Animação com o boneco 3D": [
        step(MAIN, named("Animar"), "Abra o boneco",
             "Clique em Animar e em Boneco 3D de poses. Ele mostra à IA a posição do corpo em cada quadro.",
             opens="PuppetDialog", needs_project=True),
        step("PuppetDialog", field("actions"), "Escolha a ação", "Andar, correr, atacar e outras já vêm prontas."),
        step("PuppetDialog", field("count"), "Quantos desenhos",
             "Menos desenhos dá menos chance de erro. Quatro ou seis bastam para a maioria das ações."),
        step("PuppetDialog", field("stage"), "Ajuste a pose",
             "Arraste o fundo para girar e os pontos para mover braços e pernas."),
        step("PuppetDialog", field("play"), "Veja o movimento", "Toque antes de pedir. Se estranhar aqui, vai estranhar na arte."),
        step("PuppetDialog", named("Pedir a animação"), "Peça a animação",
             "Clique aqui, marque o seu personagem aprovado e mande. Se só está olhando, feche a janela."),
        step(MAIN, field("sections"), "Onde a animação chega",
             "Ela aparece em Para revisar, já separada em quadros. Se algum detalhe sair errado, use Marcar erros."),
        end("Depois, Revisar mostra qual quadro está errado, e Passar a limpo redesenha cada quadro com o acabamento da arte aprovada e acerta chão e tempo."),
    ],
    "Personagens": [
        CAST,
        step("Cast", named("Pôr fichas prontas"), "Monte o personagem",
             "Junte artes que você já tem, ou clique em Novo personagem para começar do zero."),
        step("Cast", field("area"), "Veja o que falta",
             "Cada linha é uma ação e cada coluna, uma direção. Clique num espaço vazio para pedir, espelhar ou usar uma arte pronta."),
        step("Cast", field("fresh"), "Outras versões",
             "A mesma personagem com outra roupa, cabelo, rosto ou cor. As originais não mudam."),
        end("Comece sempre pela pose parada."),
    ],
    "Trocar cores": [
        step(MAIN, named("Mudar cores"), "Abra as cores",
             "Clique numa arte e depois em Mudar cores, no painel da direita. Não usa IA.", opens="DyeDialog"),
        step("DyeDialog", field("view"), "Escolha a parte", "Clique no desenho, na parte que vai mudar. Ela fica acesa."),
        step("DyeDialog", field("light"), "Escolha a cor", "Clique numa cor acima e ajuste aqui mais claro ou mais escuro."),
        step("DyeDialog", field("before"), "Compare", "Segure este botão para ver como era."),
        step("DyeDialog", field("save"), "Crie a arte nova", "Sai uma ficha nova. A original continua igual."),
        end("Arte pintada com muito detalhe pode misturar partes. Nesse caso, peça a mudança à IA."),
    ],
    "Kit de interface": [
        step(MAIN, named("Novo"), "Crie o kit",
             "Clique em Novo e em Kit de interface. Dê um nome e descreva o estilo uma vez só.", opens="Kit"),
        step("Kit", lambda w: w.cells["Painel"], "Comece pelo painel",
             "Peça e aprove esta peça primeiro. Ela vira o modelo de estilo das outras."),
        step("Kit", field("area"), "Uma peça por vez", "Clique nas que o seu jogo usa. Outra peça acrescenta o que não está na lista."),
        step("Kit", named("Exportar o kit"), "Leve para o jogo", "Sai uma pasta com cada peça e uma folha com todas."),
        end("Para voltar ao kit, abra o projeto dele e clique em Kit de interface."),
    ],
    "Testar no jogo": [
        CAST,
        step("Cast", field("play"), "Abra o teste", "Clique em Testar no jogo. Precisa de pelo menos uma arte no personagem.", opens="Trial"),
        step("Trial", field("screen"), "Ande com ele", "Setas ou WASD andam. J ou X ataca. Espaço pula na plataforma."),
        step("Trial", field("kind"), "Mude a cena", "Troque o tipo de jogo. Embaixo ficam tela, tamanho, velocidade e multidão."),
        step("Trial", field("store"), "Guarde as medidas", "Salva o tipo, a tela e a altura para os próximos pedidos."),
        end("É uma prévia, não uma engine."),
    ],
    "Levar para o jogo": [
        CAST,
        step("Cast", field("ready"), "Exporte o personagem",
             "Cria uma pasta com todas as ações numa folha e um LEIA-ME para Godot, Unity e outras."),
        step(MAIN, lambda w: next((b for b in w.findChildren(QPushButton) if b.isVisible() and b.toolTip() == "Mais opções"), None),
             "Exporte os ícones", "Em Mais opções, use Folha de ícones para o jogo e marque os que quer."),
        step(MAIN, named("Salvar"), "Uma arte só", "Clique numa arte e em Salvar: PNG parado ou GIF animado."),
        end("O LEIA-ME da pasta diz onde clicar em cada engine."),
    ],
}


class Shade(QWidget):
    """Escurece de leve e contorna o lugar certo. O mouse passa direto."""

    def __init__(self, win):
        super().__init__(win)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.spot = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QPainterPath()
        area.addRect(QRectF(self.rect()))
        if self.spot:
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self.spot), 10, 10)
            area = area.subtracted(hole)
        p.fillPath(area, QColor(8, 9, 11, 95))
        if self.spot:
            p.setPen(QPen(QColor("#f2b84b"), 3))
            p.drawRoundedRect(QRectF(self.spot), 10, 10)


class Bubble(QFrame):
    def __init__(self, win, guide):
        super().__init__(win)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(8)
        self.count = text("", "muted")
        self.title = text("", "headline", True)
        self.why = text("", "", True)
        self.quit = btn("Sair do guia", guide.leave)
        self.back = btn("Voltar", guide.back)
        self.next = btn("Próximo", guide.next, "primary")
        for b in (self.quit, self.back, self.next):
            # Enter dentro de uma janela não pode acionar o guia sem querer.
            b.setAutoDefault(False)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for w in (self.count, self.title, self.why):
            lay.addWidget(w)
        lay.addLayout(line(self.quit, None, self.back, self.next))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#2f3138"))
        p.setPen(QPen(QColor("#f2b84b"), 2))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)

    def place(self, spot, low=False):
        """Do lado do alvo que tiver espaço, sem cobrir o que está sendo mostrado."""
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()))
        win = self.parentWidget()
        room = win.rect().adjusted(10, 10, -10, -10)
        w, h = self.width(), self.height()
        if spot is None:
            return self.put(QPoint(room.center().x() - w // 2, room.center().y() - h // 2 if low is False else room.bottom() - h))
        x = min(max(spot.left(), room.left()), room.right() - w)
        y = min(max(spot.top(), room.top()), room.bottom() - h)
        for at in (
            QPoint(x, spot.bottom() + 12), QPoint(spot.right() + 12, y), QPoint(spot.left() - w - 12, y), QPoint(x, spot.top() - h - 12),
        ):
            if room.contains(QRect(at, self.size())):
                return self.put(at)
        # Alvo grande ou janela pequena: o balão fica do lado de fora, se couber na tela.
        # Algumas janelas têm um campo chamado screen, por isso a chamada pela classe.
        screen = QWidget.screen(win).availableGeometry()
        origin = win.mapToGlobal(QPoint(0, 0))
        for at in (QPoint(win.width() + 12, y), QPoint(-w - 12, y), QPoint(x, win.height() + 12), QPoint(x, -h - 44)):
            if screen.contains(QRect(origin + at, self.size())):
                return self.put(at, True)
        self.put(QPoint(room.right() - w, room.bottom() - h))

    def put(self, at, outside=False):
        if self.isWindow() != outside:
            win = self.parentWidget()
            self.setParent(win, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint if outside else Qt.WindowType.Widget)
        self.move(self.parentWidget().mapToGlobal(at) if outside else at)
        self.show()


class Guide(QObject):
    def __init__(self, window, topic, steps=None):
        super().__init__(window)
        self.window_, self.topic, self.steps = window, topic, steps or TOURS[topic]
        self.n = 0
        self.shade = self.bubble = None
        self.shown = None
        self.timer = QTimer(self, interval=150)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.tick()

    def place(self, name):
        """Janela em que o passo acontece, se estiver aberta."""
        if name == MAIN:
            return self.window_
        for w in reversed(QApplication.topLevelWidgets()):
            if w.isVisible() and (type(w).__name__ == name or w.windowTitle() == name):
                return w
        return None

    def go(self, n):
        self.n = n
        self.shown = None
        if n >= len(self.steps):
            self.finish()
            return self.stop()
        self.tick()

    def next(self):
        """Pular um passo que abre uma janela pula também o que há dentro dela."""
        n = self.n + 1
        if self.steps[self.n]["opens"] and self.place(self.steps[self.n]["opens"]) is None:
            n = self.after()
        self.go(n)

    def finish(self):
        mark(self.window_.lib, self.topic)

    def leave(self):
        self.stop()

    def back(self):
        n = self.n - 1
        while n > 0 and self.place(self.steps[n]["where"]) is None:
            n -= 1
        self.go(max(0, n))

    def after(self):
        """Próximo passo na janela principal."""
        return next((i for i in range(self.n + 1, len(self.steps)) if self.steps[i]["where"] == MAIN), len(self.steps))

    def tick(self):
        s = self.steps[self.n]
        win = self.place(s["where"])
        if win is None:
            # Fechou a janela: o guia segue. Sem projeto criado, volta a esse passo.
            missing = s["where"] == "Novo projeto" and not self.window_.lib.projects()
            return self.go(self.n - 1 if missing else self.after())
        if s["opens"] and self.place(s["opens"]):
            return self.go(self.n + 1)
        if s["done"] and s["done"](win):
            return self.go(self.n + 1)
        if s["needs_project"] and self.window_.scope <= 0:
            return self.draw(win, win.projects_layout.parentWidget(), "Abra um projeto", "Clique num projeto aqui, ou crie um em Novo.", True)
        modal = QApplication.activeModalWidget()
        if modal is not None and modal is not win:
            # Outra janela está por cima. Só fala nela se fizer parte do guia.
            known = {type(modal).__name__, modal.windowTitle()} & {q["where"] for q in self.steps}
            if not known:
                return self.clear()
            return self.draw(modal, None, "Pode fechar", "Quando terminar aqui, feche esta janela. O guia continua na tela principal.", False)
        target = s["target"](win) if s["target"] else None
        self.draw(win, target, s["title"], s["why"], True)

    def draw(self, win, target, title, why, moves):
        if self.bubble is None or not isValid(self.bubble) or self.bubble.parentWidget() is not win:
            self.clear()
            self.shade, self.bubble = Shade(win), Bubble(win, self)
            self.shown = None
            if type(self) is Guide and (watch := getattr(self.window_, "watch", None)):
                watch.covered(win)
        spot = None
        if target is not None and target.isVisible():
            spot = QRect(target.mapTo(win, QPoint(0, 0)), target.size()).adjusted(-5, -5, 5, 5) & win.rect().adjusted(2, 2, -2, -2)
        state = (title, spot, win.rect().size(), win.pos())
        if state == self.shown:
            return
        self.shown = state
        b = self.bubble
        last = self.n == len(self.steps) - 1
        b.count.setText(f"{self.n + 1} de {len(self.steps)}")
        b.count.setVisible(len(self.steps) > 1)
        b.title.setText(title)
        b.why.setText(why)
        b.back.setVisible(moves and self.n > 0)
        b.next.setVisible(moves)
        b.next.setText("Começar" if not self.steps[self.n]["target"] else "Entendi" if last else "Pular" if self.steps[self.n]["opens"] else "Próximo")
        b.quit.setText("Agora não" if not self.steps[self.n]["target"] else "Sair do guia")
        b.quit.setVisible(not last)
        self.shade.setGeometry(win.rect())
        self.shade.spot = spot
        # Sem o alvo na tela, nada escurece: a pessoa precisa achar a arte antes.
        self.shade.setVisible(bool(spot) or not (moves and self.steps[self.n]["target"]))
        self.shade.raise_()
        b.place(spot, bool(moves and self.steps[self.n]["target"]))
        b.raise_()
        self.shade.update()

    def clear(self):
        for w in (self.shade, self.bubble):
            if w is not None and isValid(w):
                w.hide()
                w.deleteLater()
        self.shade = self.bubble = self.shown = None

    def stop(self):
        self.timer.stop()
        self.clear()
        if getattr(self.window_, "guide", None) is self:
            self.window_.guide = None


def seen(lib):
    """Guias já terminados neste perfil."""
    flag = lib.root / SEEN
    return set(flag.read_text("utf8").splitlines()) & set(TOURS) if flag.exists() else set()


def mark(lib, topic):
    (lib.root / SEEN).write_text("\n".join(sorted(seen(lib) | {topic})), "utf8")


def start(window, topic="Primeiros passos"):
    """Começa o assunto do início. Um guia já aberto é trocado."""
    if getattr(window, "guide", None):
        window.guide.stop()
    window.guide = Guide(window, topic)
    return window.guide


def welcome(window):
    """Aparece sozinho só uma vez neste perfil."""
    flag = window.lib.root / SEEN
    if flag.exists():
        return False
    flag.touch()
    start(window)
    return True

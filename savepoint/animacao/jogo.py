"""Ficha do jogo e um teste simples do personagem andando nela. É uma prévia, não uma engine."""

import math
import random

from PySide6.QtCore import QElapsedTimer, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QCheckBox, QColorDialog, QDialog, QHBoxLayout, QScrollArea, QSlider, QVBoxLayout, QWidget

from savepoint.atelie.arte import decode
from savepoint.widgets import btn, combo, fit as shrink_to, form, line, qimage, spin, text

# Tipo de jogo → largura e altura da tela, altura do personagem, direções e a frase que entra no pedido.
KINDS = {
    "Plataforma, visto de lado": (480, 270, 48, "Dois lados", "Jogo de plataforma, câmera de lado."),
    "Visto de cima": (480, 270, 32, "4 direções", "Jogo visto de cima, câmera inclinada."),
    "Muitos inimigos na tela": (640, 360, 32, "Dois lados", "Jogo visto de cima, câmera inclinada, com muitos personagens na tela."),
    "Isométrico": (640, 360, 64, "8 direções", "Jogo isométrico, câmera em diagonal vista de cima."),
    "Faixa na tela, anda sozinho": (480, 96, 48, "Um lado só", "Jogo numa faixa baixa, câmera de lado."),
    "HD-2D, personagem 2D em cenário 3D": (640, 360, 48, "4 direções", "Personagem 2D em cenário 3D, câmera inclinada."),
}
LEFT_RIGHT = ("Plataforma, visto de lado", "Faixa na tela, anda sozinho")
ANGLES = {
    "Direita": 0, "Frente direita": 45, "Frente": 90, "Frente esquerda": 135,
    "Esquerda": 180, "Costas esquerda": 225, "Costas": 270, "Costas direita": 315,
}


def edit_game(parent, lib, scope):
    """Preenche a ficha uma vez por projeto. Devolve os dados ou None."""
    data = lib.game(scope)
    kind = combo(list(KINDS))
    from savepoint.animacao.elenco import WAYS

    ways = combo(list(WAYS))
    w, h, tall = spin(480, 64, 3840), spin(270, 48, 2160), spin(48, 8, 1024)

    def fill(name):
        a, b, c, d, _ = KINDS[name]
        for box, v in ((w, a), (h, b), (tall, c)):
            box.setValue(v)
        ways.setCurrentText(d)

    kind.currentTextChanged.connect(fill)
    fill(kind.currentText())
    if data:
        kind.setCurrentText(data["kind"])
        ways.setCurrentText(data["ways"])
        for box, k in ((w, "width"), (h, "height"), (tall, "tall")):
            box.setValue(data[k])
    note = text("Serve para testar o personagem e para começar os pedidos. Pode mudar quando quiser.", "muted", True)
    if not form(
        parent, "Ficha do jogo",
        [(None, note), ("Tipo de jogo", kind), ("Largura da tela", w), ("Altura da tela", h),
         ("Altura do personagem", tall), ("Direções", ways)],
    ):
        return None
    lib.save_game(
        scope, dict(kind=kind.currentText(), width=w.value(), height=h.value(), tall=tall.value(), ways=ways.currentText())
    )
    return lib.game(scope)


class Body:
    """Animações de um personagem prontas para desenhar, com o pé como ponto de apoio."""

    def __init__(self, pack, scale=1.0):
        self.scale = scale
        self.anims = {}
        frames = pack.frames()
        for a in pack.anims:
            shots = [QPixmap.fromImage(qimage(next(frames))) for _ in a["images"]]
            if scale != 1:
                shots = [
                    p.scaled(
                        max(1, round(p.width() * scale)), max(1, round(p.height() * scale)),
                        Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation,
                    )
                    for p in shots
                ]
            self.anims[a["action"], a["facing"]] = dict(a, shots=shots)
        self.pivot = round(pack.pivot[0] * scale), round(pack.pivot[1] * scale)
        still = self.anims[self.pick("Parado", "Frente")]
        self.tall = round((still["foot"][2][3] - still["foot"][2][1]) * scale)

    def pick(self, action, facing):
        """A arte pedida ou a mais próxima que existe: primeiro a ação, depois a direção."""
        def far(key):
            d = abs(ANGLES[key[1]] - ANGLES[facing]) % 360
            return (key[0] != action, key[0] != "Parado", min(d, 360 - d))

        return min(self.anims, key=far)

    def has(self, action):
        return any(a == action for a, _ in self.anims)


class Actor:
    def __init__(self, body, x=0.0, y=0.0, facing="Frente"):
        self.body, self.x, self.y, self.facing = body, x, y, facing
        self.action, self.clock, self.up, self.fall = "Parado", 0.0, 0.0, 0.0

    def play(self, action):
        if action != self.action:
            self.action, self.clock = action, 0.0

    def shot(self):
        """Quadro atual, chave usada e se é o quadro do golpe."""
        key = self.body.pick(self.action, self.facing)
        a = self.body.anims[key]
        total = sum(a["times"])
        t = self.clock * 1000
        t = t % total if key[0] != self.action or a["loop"] or self.action == "Pular" else min(t, total - 1)
        for i, ms in enumerate(a["times"]):
            if t < ms:
                break
            t -= ms
        return a["shots"][i], key, i in a["hits"]

    def done(self):
        a = self.body.anims[self.body.pick(self.action, self.facing)]
        return self.clock * 1000 >= sum(a["times"])


class Scene:
    """Regras do teste, sem janela. A câmera segue o personagem."""

    def __init__(self, game, body, others=(), crowd=0, horde=(), pace=1.0):
        self.game, self.kind = game, game["kind"]
        self.flat = self.kind in LEFT_RIGHT
        self.auto = self.kind.startswith("Faixa")
        self.w, self.h = game["width"], game["height"]
        self.hero = Actor(body, facing="Direita" if self.flat else "Frente")
        self.speed = max(24, body.tall * 1.3)
        self.pace = pace
        self.sky, self.earth = None, None
        self.others = []
        step = max(24, body.tall)
        for n, other in enumerate(others):
            side = 1 if n % 2 == 0 else -1
            self.others.append(Actor(other, side * step * (n // 2 + 1), 0 if self.flat else -step * 0.3, self.hero.facing))
        dice = random.Random(7)
        self.crowd = []
        horde = list(horde) or [body]
        for n in range(crowd):
            t, r = dice.uniform(0, math.tau), dice.uniform(0.35, 0.6) * self.w
            self.crowd.append(Actor(horde[n % len(horde)], math.cos(t) * r, 0 if self.flat else math.sin(t) * r * 0.6))
        self.wait = 0.0

    def face(self, actor, dx, dy):
        if self.flat:
            actor.facing = "Direita" if dx > 0 else "Esquerda"
            return
        turn = math.degrees(math.atan2(dy, dx)) % 360
        actor.facing = min(ANGLES, key=lambda f: min(abs(ANGLES[f] - turn), 360 - abs(ANGLES[f] - turn)))

    def step(self, dt, move=(0, 0), hit=False, jump=False):
        dt = min(dt, 0.1) * self.pace
        hero = self.hero
        for a in (hero, *self.others, *self.crowd):
            a.clock += dt
        dx, dy = move
        if self.flat:
            dy = 0
        if self.auto:
            dx, dy = 1, 0
            self.wait += dt
            if self.wait > 4:
                self.wait, hit = 0.0, True
        busy = hero.action == "Atacar" and not hero.done()
        if hit and not busy and hero.body.has("Atacar"):
            hero.play("Atacar")
            hero.clock, busy = 0.0, True
        if jump and self.kind.startswith("Plataforma") and hero.up <= 0:
            hero.fall = math.sqrt(2 * 9 * hero.body.tall * hero.body.tall * 1.1)
            hero.up = 0.01
        if hero.up > 0:
            hero.up += hero.fall * dt
            hero.fall -= 9 * hero.body.tall * dt
            if hero.up <= 0:
                hero.up = hero.fall = 0.0
        if dx or dy:
            size = math.hypot(dx, dy)
            if not busy:
                self.face(hero, dx, dy)
            if not busy or hero.up > 0:
                hero.x += dx / size * self.speed * dt
                hero.y += dy / size * self.speed * dt * (0.5 if self.kind == "Isométrico" else 1)
        if not busy:
            hero.play("Pular" if hero.up > 0 and hero.body.has("Pular") else "Andar" if dx or dy else "Parado")
        if self.kind.startswith("HD-2D"):
            hero.y = max(-self.h * 0.35, min(self.h * 0.3, hero.y))
        for c in self.crowd:
            gx, gy = hero.x - c.x, hero.y - c.y
            far = math.hypot(gx, gy)
            if far > hero.body.tall * 0.9:
                c.play("Andar")
                self.face(c, gx, gy)
                c.x += gx / far * self.speed * 0.45 * dt
                c.y += gy / far * self.speed * 0.45 * dt
            else:
                c.play("Parado")

    def missing(self):
        """Diz quando o teste mostra outra arte no lugar da que falta."""
        action, facing = self.hero.action, self.hero.facing
        key = self.hero.body.pick(action, facing)
        if key == (action, facing):
            return ""
        return f"Falta {action.lower()}, {facing.lower()}. Mostrando {key[0].lower()}, {key[1].lower()}."

    def draw(self, p, floor=None):
        w, h = self.w, self.h
        hero = self.hero
        hd = self.kind.startswith("HD-2D")
        ground = round(h * (0.9 if self.auto else 0.8)) if self.flat else round(h * 0.62)
        cam = hero.x, 0 if self.flat or hd else hero.y
        p.fillRect(0, 0, w, h, QColor(self.sky or "#5b7f9e") if self.flat or hd else QColor(self.earth or "#4a6a4c"))
        ox, oy = round(cam[0]), round(cam[1])
        if self.flat:
            tile = floor or ground_tile(self.earth or "#6d5640")
            p.drawTiledPixmap(QRect(0, ground, w, h - ground), tile, QPoint(ox % tile.width(), 0))
        elif hd:
            top = round(h * 0.3)
            p.fillRect(0, top, w, h - top, QColor(self.earth or "#4a6a4c"))
            p.setPen(QColor(self.earth or "#4a6a4c").lighter(116))
            for n in range(-24, 25):
                x = w / 2 + n * 48 - ox % 48
                p.drawLine(round(w / 2 + (x - w / 2) * 0.55), top, round(w / 2 + (x - w / 2) * 1.6), h)
            for n in range(1, 9):
                y = round(top + (h - top) * (n / 8) ** 1.7)
                p.drawLine(0, y, w, y)
        elif self.kind == "Isométrico" and floor is not None and diamond(floor):
            for a, b in ((0, 0), (floor.width() // 2, floor.height() // 2)):
                p.drawTiledPixmap(QRect(0, 0, w, h), floor, QPoint((ox + a) % floor.width(), (oy + b) % floor.height()))
        elif self.kind == "Isométrico":
            tile = floor or ground_tile(self.earth or "#4a6a4c")
            p.save()
            p.translate(w / 2 - ox, ground - oy)
            p.scale(1, 0.5)
            p.rotate(45)
            back, _ = p.transform().inverted()
            area = back.mapRect(QRect(0, 0, w, h)).adjusted(-2, -2, 2, 2)
            p.drawTiledPixmap(area, tile, QPoint(area.x() % tile.width(), area.y() % tile.height()))
            p.restore()
        else:
            tile = floor or ground_tile(self.earth or "#4a6a4c")
            p.drawTiledPixmap(
                QRect(0, 0, w, h), tile, QPoint((ox - w // 2) % tile.width(), (oy - ground) % tile.height())
            )
        struck = False
        for a in sorted((*self.others, *self.crowd, hero), key=lambda a: (a.y, a is hero)):
            shot, _, hit = a.shot()
            x, y = w / 2 + a.x - cam[0], ground + a.y - cam[1]
            px, py = a.body.pivot
            size = 1 + a.y / h * 0.8 if hd else 1
            wide = a.body.tall * 0.42 * size
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 70))
            p.drawEllipse(round(x - wide / 2), round(y - wide / 7), round(wide), max(2, round(wide / 3.5)))
            box = QRect(round(x - px * size), round(y - py * size - a.up), round(shot.width() * size), round(shot.height() * size))
            p.drawPixmap(box, shot)
            struck |= hit and a is hero and a.action == "Atacar"
        if struck:
            p.setPen(QColor("#ffe0a6"))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(0, 0, w - 1, h - 1)


def checker(a, b, side=16):
    pic = QPixmap(side * 2, side * 2)
    pic.fill(QColor(a))
    p = QPainter(pic)
    p.fillRect(0, 0, side, side, QColor(b))
    p.fillRect(side, side, side, side, QColor(b))
    p.end()
    return pic


def ground_tile(color):
    return checker(color, QColor(color).lighter(109).name())


def diamond(pic):
    im = pic.toImage()
    return im.pixelColor(0, 0).alpha() < 128 and im.pixelColor(im.width() - 1, 0).alpha() < 128


class Screen(QWidget):
    """Tela do jogo ampliada em passos inteiros, para o pixel continuar quadrado."""

    def __init__(self):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(480, 270)
        self.scene = self.floor = None
        self.keys = set()

    def keyPressEvent(self, event):
        if not event.isAutoRepeat():
            self.keys.add(event.key())
        if event.key() == Qt.Key.Key_Escape:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if not event.isAutoRepeat():
            self.keys.discard(event.key())

    def focusOutEvent(self, event):
        self.keys.clear()
        super().focusOutEvent(event)

    def mousePressEvent(self, event):
        self.setFocus()

    def move_(self):
        k, K = self.keys, Qt.Key
        on = lambda *names: any(n in k for n in names)
        return (
            on(K.Key_Right, K.Key_D) - on(K.Key_Left, K.Key_A),
            on(K.Key_Down, K.Key_S) - on(K.Key_Up, K.Key_W),
        )

    def frame(self):
        im = QImage(self.scene.w, self.scene.h, QImage.Format.Format_RGB32)
        p = QPainter(im)
        self.scene.draw(p, self.floor)
        p.end()
        return im

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#0f1012"))
        if not self.scene:
            return
        fit = min(self.width() / self.scene.w, self.height() / self.scene.h)
        scale = math.floor(fit) if fit >= 1 else fit
        if 1 < fit < 2:
            # Entre 1 e 2, ampliar em passo inteiro deixaria a tela pequena demais.
            pic = shrink_to(self.frame(), self.width(), self.height())
            return p.drawImage((self.width() - pic.width()) // 2, (self.height() - pic.height()) // 2, pic)
        w, h = round(self.scene.w * scale), round(self.scene.h * scale)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, fit < 1)
        p.drawImage(QRect((self.width() - w) // 2, (self.height() - h) // 2, w, h), self.frame())


class Trial(QDialog):
    """Prévia do jogo com um painel ao lado. Tudo muda na hora, sem fechar nada."""

    def __init__(self, parent, lib, scope, pack, others=()):
        super().__init__(parent)
        self.lib, self.scope, self.pack, self.packs = lib, scope, pack, list(others)
        self.game = dict(lib.game(scope))
        self.colors = {}
        self.setWindowTitle("Testar no jogo • " + pack.name)
        self.resize(1180, 760)
        self.screen = Screen()
        self.info = text("", "muted", True)
        self.miss = text("", "", True)
        left = QVBoxLayout()
        left.setSpacing(9)
        left.addWidget(self.screen, 1)
        left.addWidget(self.info)
        left.addWidget(self.miss)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(16)
        lay.addLayout(left, 1)
        host = QWidget()
        host.setObjectName("clear")
        side = QVBoxLayout(host)
        side.setContentsMargins(0, 0, 8, 0)
        side.setSpacing(8)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFixedWidth(300)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(host)

        side.addWidget(text("Jogo", "section"))
        self.kind = combo(list(KINDS))
        self.kind.setMinimumContentsLength(18)
        self.kind.setSizeAdjustPolicy(self.kind.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.wide, self.high = spin(self.game["width"], 64, 3840), spin(self.game["height"], 48, 2160)
        side.addWidget(self.kind)
        side.addLayout(line(text("Tela", "muted"), None, self.wide, text("×", "muted"), self.high))

        side.addWidget(text("Personagem", "section"))
        self.fitted = QCheckBox("Mudar o tamanho dele aqui")
        self.fitted.setToolTip("Serve para achar o tamanho certo. A ficha não muda.")
        self.fitted.setChecked(max(pack.heights().values()) > 256)
        self.tall = spin(self.game["tall"], 8, 1024)
        side.addWidget(self.fitted)
        side.addLayout(line(text("Altura em pixels", "muted"), None, self.tall))
        self.pace = QSlider(Qt.Orientation.Horizontal)
        self.pace.setRange(25, 250)
        self.pace.setValue(100)
        self.rate = text("", "muted")
        side.addLayout(line(text("Velocidade", "muted"), None, self.rate))
        side.addWidget(self.pace)

        side.addWidget(text("Quem mais aparece", "section"))
        self.crowd = spin(14 if self.game["kind"].startswith("Muitos") else 0, 0, 80)
        self.crowd.setToolTip("Quantos andam atrás dele")
        side.addLayout(line(text("Multidão", "muted"), None, self.crowd))
        self.horde = combo(["Cópias dele", *(p.name for p in self.packs), *(["Todos misturados"] if self.packs else [])])
        side.addLayout(line(text("Feita de", "muted"), None, self.horde))
        self.team = []
        if self.packs:
            side.addWidget(text("Parados ao lado, para comparar", "muted", True))
        for p in self.packs:
            box = QCheckBox(p.name)
            box.setChecked(len(self.team) < 4)
            self.team.append(box)
            side.addWidget(box)

        side.addWidget(text("Cenário", "section"))
        self.tiles = [i for i in lib.items(scope) if i["thumb"] and i["state"] != "Recusado" and i["purpose"] != "Nota"]
        self.floor = combo(["Chão liso", *(i["title"][:50] for i in self.tiles)])
        self.floor.setMinimumContentsLength(18)
        self.floor.setSizeAdjustPolicy(self.floor.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.floor.setToolTip("Escolha uma peça de chão do projeto. Ela aparece repetida e a emenda fica visível.")
        side.addWidget(self.floor)
        side.addLayout(line(btn("Cor do chão", lambda: self.tint("earth")), btn("Cor do céu", lambda: self.tint("sky")), None))
        side.addStretch()
        right = QVBoxLayout()
        right.addWidget(area, 1)
        self.store = btn("Guardar na Ficha do jogo", self.save, "", "Tipo, tela e altura passam a valer para o projeto")
        right.addWidget(self.store)
        right.addWidget(btn("Fechar", self.accept))
        lay.addLayout(right)

        self.kind.setCurrentText(self.game["kind"])
        self.kind.currentTextChanged.connect(self.change_kind)
        self.floor.currentIndexChanged.connect(self.set_floor)
        for w in (self.wide, self.high, self.tall, self.crowd):
            w.setKeyboardTracking(False)
            w.valueChanged.connect(self.start)
        self.horde.currentIndexChanged.connect(self.start)
        self.pace.valueChanged.connect(self.set_pace)
        for w in (*self.team, self.fitted):
            w.toggled.connect(self.start)
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self, interval=16)
        self.timer.timeout.connect(self.tick)
        self.start()
        self.timer.start()
        self.screen.setFocus()

    def change_kind(self, name):
        w, h, tall, _, _ = KINDS[name]
        for box, v in ((self.wide, w), (self.high, h), (self.tall, tall)):
            box.blockSignals(True)
            box.setValue(v)
            box.blockSignals(False)
        self.start()

    def body(self, pack):
        tall = max(self.pack.heights().values())
        # Todos encolhem na mesma medida, para a comparação continuar valendo.
        return Body(pack, self.tall.value() / tall if self.fitted.isChecked() else 1.0)

    def start(self, *_):
        self.game.update(kind=self.kind.currentText(), width=self.wide.value(), height=self.high.value(), tall=self.tall.value())
        g = self.game
        hero = self.body(self.pack)
        n = self.horde.currentIndex()
        made = {}

        def once(k):
            if k not in made:
                made[k] = self.body(self.packs[k])
            return made[k]

        team = [once(k) for k, box in enumerate(self.team) if box.isChecked()]
        horde = [hero] if n == 0 else [once(n - 1)] if n <= len(self.packs) else [hero, *(once(k) for k in range(len(self.packs)))]
        s = self.screen.scene = Scene(g, hero, team, self.crowd.value(), horde, self.pace.value() / 100)
        s.sky, s.earth = self.colors.get("sky"), self.colors.get("earth")
        self.tall.setEnabled(self.fitted.isChecked())
        self.rate.setText(f"{self.pace.value()}%")
        how = "Setas ou WASD andam. J ou X ataca." + (" Espaço pula." if g["kind"].startswith("Plataforma") else "")
        if s.auto:
            how = "Ele anda sozinho e ataca de vez em quando."
        self.info.setText(f"{how} Ele tem {hero.tall} pixels, {round(100 * hero.tall / g['height'])}% da altura da tela.")
        self.screen.setFocus()

    def set_pace(self, value):
        self.screen.scene.pace = value / 100
        self.rate.setText(f"{value}%")

    def set_floor(self, n):
        self.screen.floor = QPixmap.fromImage(qimage(decode(self.lib.original(self.tiles[n - 1]["id"])))) if n > 0 else None
        self.screen.setFocus()

    def tint(self, which):
        color = QColorDialog.getColor(QColor(self.colors.get(which) or "#4a6a4c"), self, "Cor do chão" if which == "earth" else "Cor do céu")
        if color.isValid():
            self.colors[which] = color.name()
            setattr(self.screen.scene, which, color.name())
            self.screen.setFocus()

    def save(self):
        self.lib.save_game(self.scope, self.game)
        self.store.setText("Guardado")
        QTimer.singleShot(1500, self, lambda: self.store.setText("Guardar na Ficha do jogo"))
        self.screen.setFocus()

    def tick(self):
        dt = self.clock.restart() / 1000
        k, K = self.screen.keys, Qt.Key
        self.screen.scene.step(dt, self.screen.move_(), K.Key_J in k or K.Key_X in k, K.Key_Space in k)
        self.miss.setText(self.screen.scene.missing())
        self.screen.update()

    def done(self, code):
        self.timer.stop()
        super().done(code)

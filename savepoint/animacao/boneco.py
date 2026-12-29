"""Boneco 3D articulado: esqueleto, limites das juntas e desenho sem placa de vídeo.

Malha e animações CC0 de Quaternius. Veja assets/boneco/LICENCA.txt.
"""

from dataclasses import dataclass
from functools import lru_cache
import math

import cv2
import numpy as np
from PIL import Image

from savepoint.resources import ROOT

FPS = 24
NAMES = {
    "Walk_Loop": "Andar",
    "Walk_Formal_Loop": "Andar formal",
    "Jog_Fwd_Loop": "Correr leve",
    "Sprint_Loop": "Correr rápido",
    "Idle_Loop": "Parado",
    "Idle_Talking_Loop": "Conversando",
    "Idle_Torch_Loop": "Segurando tocha",
    "Sword_Idle": "Guarda com espada",
    "Sword_Attack": "Golpe de espada",
    "Punch_Enter": "Guarda de luta",
    "Punch_Jab": "Soco rápido",
    "Punch_Cross": "Soco cruzado",
    "Spell_Simple_Enter": "Magia • preparar",
    "Spell_Simple_Idle_Loop": "Magia • segurar",
    "Spell_Simple_Shoot": "Magia • lançar",
    "Spell_Simple_Exit": "Magia • terminar",
    "Hit_Chest": "Levar golpe no peito",
    "Hit_Head": "Levar golpe na cabeça",
    "Death01": "Cair",
    "Roll": "Rolar",
    "Jump_Start": "Pulo • começo",
    "Jump_Loop": "Pulo • no ar",
    "Jump_Land": "Pulo • pousar",
    "Crouch_Idle_Loop": "Agachado",
    "Crouch_Fwd_Loop": "Andar agachado",
    "PickUp_Table": "Pegar na mesa",
    "Interact": "Mexer em algo",
    "Fixing_Kneeling": "Consertar ajoelhado",
    "Push_Loop": "Empurrar",
    "Sitting_Enter": "Sentar",
    "Sitting_Idle_Loop": "Sentado",
    "Sitting_Talking_Loop": "Sentado conversando",
    "Sitting_Exit": "Levantar",
    "Dance_Loop": "Dançar",
    "Swim_Fwd_Loop": "Nadar",
    "Swim_Idle_Loop": "Boiar",
    "Driving_Loop": "Dirigir",
    "Pistol_Idle_Loop": "Pistola • parado",
    "Pistol_Aim_Neutral": "Pistola • mirar",
    "Pistol_Aim_Up": "Pistola • mirar para cima",
    "Pistol_Aim_Down": "Pistola • mirar para baixo",
    "Pistol_Shoot": "Pistola • atirar",
    "Pistol_Reload": "Pistola • recarregar",
    "A_TPose": "Braços abertos",
}
HANDLES = [
    "Cabeça", "Rosto", "Peito", "Quadril",
    "Mão E", "Cotovelo E", "Mão D", "Cotovelo D",
    "Pé E", "Joelho E", "Pé D", "Joelho D",
]
CHAINS = {
    "Mão E": ("DEF-upper_arm.L", "DEF-forearm.L", "DEF-hand.L"),
    "Mão D": ("DEF-upper_arm.R", "DEF-forearm.R", "DEF-hand.R"),
    "Pé E": ("DEF-thigh.L", "DEF-shin.L", "DEF-foot.L"),
    "Pé D": ("DEF-thigh.R", "DEF-shin.R", "DEF-foot.R"),
}
MIDDLE = {"Cotovelo E": "Mão E", "Cotovelo D": "Mão D", "Joelho E": "Pé E", "Joelho D": "Pé D"}


def matrix(q):
    """Quatérnios (..., xyzw) para matrizes de rotação."""
    q = np.asarray(q, np.float64)
    x, y, z, w = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    return np.stack(
        [
            np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
            np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
            np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1),
        ],
        -2,
    )


def rotation(axis, angle):
    n = np.linalg.norm(axis)
    if n < 1e-9:
        return np.eye(3)
    x, y, z = axis / n
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * k @ k


def arc(a, b):
    """Menor rotação que leva a direção a até b."""
    a, b = a / max(np.linalg.norm(a), 1e-9), b / max(np.linalg.norm(b), 1e-9)
    axis = np.cross(a, b)
    if np.linalg.norm(axis) < 1e-7 and a @ b < 0:
        axis = np.cross(a, [1, 0, 0] if abs(a[0]) < 0.9 else [0, 1, 0])
    return rotation(axis, math.atan2(np.linalg.norm(np.cross(a, b)), a @ b))


def angle_axis(r):
    angle = math.acos(max(-1, min(1, (np.trace(r) - 1) / 2)))
    axis = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]])
    return angle, axis


class Model:
    @staticmethod
    def side_of(names):
        return np.array([1 if n.endswith(".R") else 0 for n in names])

    def __init__(self):
        with np.load(ROOT / "assets" / "boneco" / "boneco.npz") as d:
            self.__dict__.update({k: d[k] for k in d.files})
        self.index = {str(n): i for i, n in enumerate(self.nomes)}
        self.pais = [int(p) for p in self.pais]
        self.r = matrix(self.r)
        self.actions = {str(n): i for i, n in enumerate(self.acoes)}
        self.home = np.concatenate([self.pos, np.ones((len(self.pos), 1))], 1)
        main = self.jnt[np.arange(len(self.jnt)), self.wgt.argmax(1)][self.tri[:, 0]]
        names = [str(n) for n in self.nomes]
        limb = [("arm" in n or "hand" in n or "f_" in n or "thumb" in n
                 or any(w in n for w in ("thigh", "shin", "foot", "toe"))) for n in names]
        kind = np.array([0 if not l else 1 if any(w in n for w in ("thigh", "shin", "foot", "toe")) else 2
                         for n, l in zip(names, limb)])
        head = np.array(["head" in n for n in names])
        # Cabeça, tronco e cada membro, para separar o que se cruza na imagem.
        parts = np.where(head, 1, np.where(kind > 0, kind * 2 + self.side_of(names), 0))
        # Quanto cada vértice pertence a cada parte. Misturado por pixel, a divisão do ombro sai lisa.
        self.share = np.zeros((len(self.pos), 6))
        for k in range(4):
            np.add.at(self.share, (np.arange(len(self.pos)), parts[self.jnt[:, k]]), self.wgt[:, k])
        # Cada braço e cada perna é uma peça solta da malha. O ombro e o quadril são divididos por ela, e não pelo osso.
        _, spot = np.unique(np.round(self.pos, 5), axis=0, return_inverse=True)
        links = spot.ravel()[self.tri]
        shell = np.arange(links.max() + 1)
        while True:
            low = shell.copy()
            np.minimum.at(low, links.ravel(), np.repeat(shell[links].min(1), 3))
            if (low == shell).all():
                break
            shell = low
        shell = shell[spot.ravel()]
        for piece in np.unique(shell):
            mine = shell == piece
            total = self.share[mine].sum(0)
            if total[:2].sum() > total[2:].sum():
                self.share[mine, 2:] = 0
            else:
                self.share[mine] = np.eye(6)[total.argmax()]
        self.part = self.share.argmax(1)[self.tri[:, 0]]
        self.side = np.where(self.part > 1, 1 + self.part % 2, 0)
        # Vértices repetidos no mesmo lugar dividem a mesma luz. As juntas escuras continuam com borda própria.
        ink = np.zeros(len(self.pos))
        ink[self.tri.ravel()] = np.repeat(self.mat, 3)
        _, self.weld = np.unique(np.column_stack([np.round(self.pos, 5), ink]), axis=0, return_inverse=True)
        self.weld = self.weld.ravel()
        # O rosto fica marcado para mostrar a direção do olhar. Altura e frente são medidas na pose de descanso.
        normal = self.normals(self.pos)
        mine = main == self.index["DEF-head"]
        height = self.pos[np.unique(self.tri[mine])][:, 1]
        level = (self.pos[:, 1] - height.min()) / (height.max() - height.min())
        self.head = mine
        self.sight = np.column_stack([level, normal[:, 2]])

    def normals(self, points):
        """Direção da superfície em cada vértice, pela média das faces vizinhas. É o que deixa a malha lisa."""
        a, b, c = (points[self.tri[:, i]] for i in range(3))
        face = np.cross(b - a, c - a)
        total = np.zeros((self.weld.max() + 1, 3))
        spot = self.weld[self.tri]
        for k in range(3):
            for axis in range(3):
                total[:, axis] += np.bincount(spot[:, k], face[:, axis], len(total))
        total /= np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-12)
        return total[self.weld]


@lru_cache(maxsize=1)
def model():
    return Model()


@dataclass
class Pose:
    r: np.ndarray  # rotações locais (juntas, 3, 3)
    t: np.ndarray  # posição da raiz e do quadril

    def copy(self):
        return Pose(self.r.copy(), self.t.copy())


# Duração de uma volta inteira, em ms. O movimento gravado é lento demais com poucos desenhos.
CYCLE = {"Walk_Loop": 900, "Walk_Formal_Loop": 1000, "Jog_Fwd_Loop": 640, "Sprint_Loop": 520, "Sword_Attack": 600}


def sample(action, count):
    """Divide a ação em poses de tempo igual. Devolve as poses e a duração de cada uma."""
    m = model()
    i = m.actions[action]
    rot, mov = getattr(m, f"r{i}"), getattr(m, f"t{i}")
    last = len(rot) - 1
    loop = action.endswith("_Loop")
    marks = np.linspace(0, last, count, endpoint=not loop) if last else np.zeros(1)
    poses = [Pose(matrix(rot[round(k)]), mov[round(k)].astype(np.float64)) for k in marks]
    ms = max(40, min(2000, round(CYCLE.get(action, last / FPS * 1000) / len(poses)))) if last else 200
    return poses, ms


def proportions(chibi):
    """Escala visual de cada osso. 0 é adulto realista e 1 é cabeçudo."""
    m = model()
    scale = np.ones((len(m.nomes), 3))
    for name, i in m.index.items():
        if name == "DEF-head":
            scale[i] = 1 + 1.35 * chibi, 1 + 0.95 * chibi, 1 + 1.35 * chibi
        elif any(w in name for w in ("thigh", "shin", "upper_arm", "forearm")):
            scale[i] = 1 + 0.3 * chibi, 1 - 0.46 * chibi, 1 + 0.3 * chibi
        elif "spine" in name or "hips" in name:
            scale[i] = 1 + 0.12 * chibi, 1 - 0.34 * chibi, 1 + 0.12 * chibi
        elif "neck" in name:
            scale[i] = 1, 1 - 0.55 * chibi, 1
    return scale


@lru_cache(maxsize=32)
def body(chibi):
    m = model()
    scale = proportions(chibi)
    offset = m.t.astype(np.float64).copy()
    for i, p in enumerate(m.pais):
        if p > 0:
            offset[i] *= scale[p]

    def height(off):
        g = np.zeros((len(off), 3))
        rot = [None] * len(off)
        for i, p in enumerate(m.pais):
            rot[i] = m.r[i] if p < 0 else rot[p] @ m.r[i]
            g[i] = off[i] if p < 0 else g[p] + rot[p] @ off[i]
        foot = m.index["DEF-toe.L"]
        return g[1, 1] - g[foot, 1]

    return scale, offset, height(offset) / height(m.t.astype(np.float64))


def skeleton(pose, chibi=0.0):
    """Rotações e posições globais das juntas."""
    m = model()
    _, offset, lift = body(chibi)
    offset = offset.copy()
    offset[0] = pose.t[0]
    offset[1] = pose.t[1] * lift
    rot = np.zeros((len(offset), 3, 3))
    pos = np.zeros((len(offset), 3))
    for i, p in enumerate(m.pais):
        if p < 0:
            rot[i], pos[i] = pose.r[i], offset[i]
        else:
            rot[i] = rot[p] @ pose.r[i]
            pos[i] = pos[p] + rot[p] @ offset[i]
    return rot, pos


def vertices(pose, chibi=0.0):
    m = model()
    scale = body(chibi)[0]
    rot, pos = skeleton(pose, chibi)
    skin = np.zeros((len(rot), 3, 4))
    skin[:, :, :3] = rot * scale[:, None, :]
    skin[:, :, 3] = pos
    skin = skin @ m.inv
    out = np.zeros((len(m.pos), 3))
    for k in range(4):
        out += m.wgt[:, k, None] * np.einsum("nij,nj->ni", skin[m.jnt[:, k]], m.home)
    return out


def view(yaw, pitch):
    """Câmera sem perspectiva. Yaw 0 olha a frente do boneco."""
    return rotation(np.array([1.0, 0, 0]), math.radians(pitch)) @ rotation(
        np.array([0, 1.0, 0]), math.radians(yaw)
    )


@dataclass(frozen=True)
class Camera:
    yaw: float = 90
    pitch: float = 6
    size: int = 480
    zoom: float = 1.0

    @property
    def matrix(self):
        return view(self.yaw, self.pitch)

    @property
    def scale(self):
        return self.size / 2.25 * self.zoom

    def project(self, points):
        q = np.asarray(points) @ self.matrix.T
        x = q[..., 0] * self.scale + self.size / 2
        y = self.size * 0.9 - q[..., 1] * self.scale
        return np.stack([x, y], -1), q[..., 2]

    def move(self, dx, dy):
        """Converte deslocamento na tela em deslocamento no espaço."""
        return self.matrix.T @ np.array([dx / self.scale, -dy / self.scale, 0])


BODY = np.array([[176, 190, 208], [96, 176, 255], [255, 158, 92]], np.float64)
JOINT = np.array([[84, 98, 120], [38, 92, 158], [160, 82, 36]], np.float64)
LIGHT = np.array([-0.42, 0.62, 0.66])


def draw(pose, camera, chibi=0.0, sides=True, ground=True, quality=2, outline=False):
    """Imagem RGBA do boneco com fundo transparente.

    Com contorno, cada membro ganha uma linha escura e o lado de longe escurece de leve.
    """
    m = model()
    big = Camera(camera.yaw, camera.pitch, camera.size * quality, camera.zoom)
    canvas = np.zeros((big.size, big.size, 4), np.uint8)
    if ground:
        for k in np.linspace(-0.9, 0.9, 7):
            for a, b in (((k, 0, -0.9), (k, 0, 0.9)), ((-0.9, 0, k), (0.9, 0, k))):
                p, _ = big.project(np.array([a, b]))
                cv2.line(canvas, *(tuple(int(v) for v in q) for q in p), (92, 110, 132, 255), quality)
    v = vertices(pose, chibi)
    flat, depth = big.project(v)
    pts = flat[m.tri]
    e1, e2 = pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0]
    seen = np.nonzero(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0] < 0)[0]
    seen = seen[np.argsort(depth[m.tri[seen]].mean(1), kind="stable")]
    # Primeiro marca qual triângulo aparece em cada pixel. Depois a luz é calculada por pixel, e não por triângulo.
    # Cada peça é marcada sozinha. Onde duas se atravessam, como coxa e quadril, fica a mais próxima naquele pixel.
    area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    area[np.abs(area) < 1e-9] = 1e-9
    turn = np.column_stack([e2[:, 1], -e2[:, 0], -e1[:, 1], e1[:, 0]]) / area[:, None]
    high = depth[m.tri]
    group = np.maximum(m.part[seen], 1)
    layers = []
    for piece in np.unique(group):
        mine = seen[group == piece]
        marks = np.zeros((big.size, big.size), np.int32)
        for k, corners in zip((mine + 1).tolist(), np.round(pts[mine] * 16).astype(np.int32)):
            cv2.fillConvexPoly(marks, corners, k, cv2.LINE_8, 4)
        found = np.flatnonzero(marks)
        tri = marks.ravel()[found] - 1
        y, x = np.divmod(found, big.size)
        # Peso de cada canto do triângulo naquele pixel.
        dx, dy = x - pts[tri, 0, 0], y - pts[tri, 0, 1]
        w1 = dx * turn[tri, 0] + dy * turn[tri, 1]
        w2 = dx * turn[tri, 2] + dy * turn[tri, 3]
        near = high[tri, 0] + (high[tri, 1] - high[tri, 0]) * w1 + (high[tri, 2] - high[tri, 0]) * w2
        layers.append((found, tri, w1, w2, near.clip(high[tri].min(1), high[tri].max(1))))
    found, tri, w1, w2, near = (np.concatenate(k) for k in zip(*layers))
    if len(found):
        front = np.full(big.size * big.size, -np.inf)
        np.maximum.at(front, found, near)
        top = near >= front[found]
        found, tri, w1, w2 = found[top], tri[top], w1[top], w2[top]
        y, x = np.divmod(found, big.size)
        w1, w2 = np.clip(w1, 0, 1).astype(np.float32)[:, None], np.clip(w2, 0, 1).astype(np.float32)[:, None]
        spots = [m.tri[tri, k] for k in range(3)]

        def mix(values):
            q0, q1, q2 = (values.astype(np.float32).take(k, 0) for k in spots)
            return q0 + (q1 - q0) * w1 + (q2 - q0) * w2

        n = mix(m.normals(v) @ big.matrix.T)
        size = np.sqrt(np.maximum(np.einsum("ij,ij->i", n, n), 1e-12))
        shade = 0.5 + 0.6 * np.clip(n @ (LIGHT / np.linalg.norm(LIGHT)).astype(np.float32) / size, 0, 1)
        part = mix(m.share).argmax(1)
        side = np.where(part > 1, 1 + part % 2, 0) if sides else np.zeros(len(part), int)
        color = np.where((m.mat[tri] == 0)[:, None], BODY[side], JOINT[side])
        level, front = mix(m.sight).T
        color[m.head[tri] & (front > 0.45) & (level > 0.42) & (level < 0.62)] = 40, 52, 74
        if outline and sides:
            mean = {k: depth[m.tri[m.side == k]].mean() for k in (1, 2)}
            far = min(mean, key=mean.get)
            if abs(mean[1] - mean[2]) > 0.05:
                color[side == far] *= 0.88
        canvas[y, x, :3] = (color * shade[:, None]).clip(0, 255)
        canvas[y, x, 3] = 255
        if outline:
            ids = np.zeros((big.size, big.size), np.uint8)
            ids[y, x] = part + 1
            edge = cv2.morphologyEx(ids, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
            thick = max(2, round(big.size / 260))
            edge = cv2.dilate(edge.astype(np.uint8), np.ones((thick, thick), np.uint8)) > 0
            canvas[edge] = (22, 26, 36, 255)
    im = Image.fromarray(canvas, "RGBA")
    if quality > 1:
        im = im.resize((camera.size, camera.size), Image.Resampling.BOX)
    return im


STRIKES = {"Sword_Attack": "da arma", "Punch_Jab": "do punho", "Punch_Cross": "do punho"}
HURT = {"Hit_Chest", "Hit_Head"}
BOBS = {"Walk_Loop", "Walk_Formal_Loop", "Jog_Fwd_Loop", "Sprint_Loop", "Crouch_Fwd_Loop", "Jump_Start", "Jump_Loop", "Jump_Land", "Death01"}


def beats(action, poses, chibi=0.0):
    """O que os estudos mandam em cada quadro: preparo, rastro, impacto e pano atrasado. {quadro: texto}"""
    n, out = len(poses), {}
    if n < 3:
        return out
    places = [handles(p, chibi) for p in poses]
    if action in STRIKES:
        steps = [max(np.linalg.norm(b[k] - a[k]) for k in ("Mão E", "Mão D")) for a, b in zip(places, places[1:])]
        # A volta também pode ser rápida. O golpe é o primeiro trecho perto da velocidade máxima.
        hit = next(i for i, s in enumerate(steps) if s >= 0.85 * max(steps)) + 1
        what = STRIKES[action]
        out[hit - 1] = "preparo, com o corpo puxado para o lado contrário do golpe"
        out[hit] = (
            f"golpe, o quadro mais rápido; desenhe o rastro {what} como uma forma cheia e curva, do lugar onde ela estava no "
            "quadro anterior até aqui, atrás do gesto e nunca por cima do rosto"
        )
        if hit + 1 < n:
            out[hit + 1] = "o golpe passa um pouco do ponto; sem rastro; cabelo e pano ainda vão para a frente"
    elif action in HURT:
        # O fim é a volta ao parado. O impacto é o quadro mais longe dele, quase sempre o primeiro.
        far = [np.linalg.norm(p["Cabeça"] - places[-1]["Cabeça"]) for p in places]
        top = int(np.argmax(far))
        out[top] = "impacto, a pose mais forte de todas: exagere a curva do corpo, olhos apertados, cabelo e pano ainda no lugar de antes"
        if top + 1 < n:
            out[top + 1] = "o corpo começa a voltar devagar; cabelo e pano só agora são jogados para o lado do impacto"
    elif action in BOBS:
        loop = action.endswith("_Loop")
        high = [p["Quadril"][1] for p in places]
        size = max(high) - min(high)
        for i in range(0 if loop else 1, n):
            step = high[i] - high[i - 1]
            if size > 1e-3 and abs(step) > 0.25 * size:
                out[i] = (
                    "o corpo está descendo, então cabelo, capa e barra da roupa ainda flutuam para cima" if step < 0
                    else "o corpo está subindo, então cabelo, capa e barra da roupa ficam para baixo, atrasados"
                )
    return out


def describe(poses, camera, chibi=0.0, action=None):
    """Uma linha por quadro com o que cada perna e cada braço faz.

    Geradores de imagem confundem as pernas quando só olham a guia.
    """
    i = model().index
    names = {"E": "azul", "D": "laranja"}
    places = [handles(p, chibi) for p in poses]
    floor = {k: min(h["Pé " + k][1] for h in places) for k in names}
    def join(v):
        v = [str(x) for x in v]
        return v[0] if len(v) == 1 else ", ".join(v[:-1]) + " e " + v[-1]

    out, lead, notes = [], {"E": [], "D": []}, beats(action, poses, chibi)
    for n, (pose, h) in enumerate(zip(poses, places), 1):
        rot, pos = skeleton(pose, chibi)
        ahead = rot[i["DEF-hips"]][:, 2] * [1, 0, 1]
        ahead /= max(np.linalg.norm(ahead), 1e-9)
        size = np.linalg.norm(pos[i["DEF-thigh.L"]] - pos[i["DEF-foot.L"]])
        reach_ = {k: (h["Pé " + k] - h["Quadril"]) @ ahead / size for k in names}
        gap = reach_["E"] - reach_["D"]
        front = None if abs(gap) < 0.22 else "E" if gap > 0 else "D"
        words = []
        for k, color in names.items():
            lift = (h["Pé " + k][1] - floor[k]) / size
            place = "ao lado da outra" if front is None else "à frente" if k == front else "atrás"
            words.append(f"perna {color} {place}, {'pé no ar' if lift > 0.13 else 'pé no chão'}")
        for k, color in names.items():
            swing = (h["Mão " + k] - h["Peito"]) @ ahead / size
            place = "à frente do corpo" if swing > 0.2 else "atrás do corpo" if swing < -0.2 else "junto do corpo"
            words.append(f"braço {color} {place}")
        if front:
            lead[front].append(n)
        if n - 1 in notes:
            words.append(notes[n - 1])
        out.append(f"Quadro {n}: " + "; ".join(words) + ".")
    if lead["E"] and lead["D"]:
        say = {k: join(v) for k, v in lead.items()}
        out.append(
            f"Quem está à frente: azul no quadro {say['E']}, laranja no quadro {say['D']}. "
            "As pernas trocam de lugar. Repetir a mesma perna à frente em todos é o erro mais comum."
        )
    depth = {k: np.mean([camera.project(h["Pé " + k])[1] for h in places]) for k in names}
    if abs(depth["E"] - depth["D"]) > 0.05:
        near = max(depth, key=depth.get)
        far = "D" if near == "E" else "E"
        out.append(
            f"O lado {names[near]} está perto de quem olha e passa por cima. O lado {names[far]} está longe, "
            "fica por trás. No personagem, os dois lados têm a mesma cor."
        )
    return out


def handles(pose, chibi=0.0):
    """Pontos que o artista pode arrastar, em coordenadas do espaço."""
    m = model()
    rot, pos = skeleton(pose, chibi)
    i = m.index
    head = i["DEF-head"]
    wide, size, _ = proportions(chibi)[head]
    up = rot[head][:, 1]
    ahead = rot[head][:, 2]
    out = {
        "Cabeça": pos[head] + up * 0.23 * size,
        "Rosto": pos[head] + up * 0.1 * size + ahead * 0.13 * wide,
        "Peito": pos[i["DEF-neck"]],
        "Quadril": pos[i["DEF-hips"]],
    }
    for name, (_, mid, end) in CHAINS.items():
        out[name] = pos[i[end]]
        out[next(k for k, v in MIDDLE.items() if v == name)] = pos[i[mid]]
    return {k: out[k] for k in HANDLES}


def turn(pose, joint, delta, chibi, limit=None):
    """Gira a junta no espaço e respeita o quanto ela pode se afastar do repouso."""
    m = model()
    rot, _ = skeleton(pose, chibi)
    p = m.pais[joint]
    local = rot[p].T @ delta @ rot[joint]
    if limit:
        angle, axis = angle_axis(m.r[joint].T @ local)
        if angle > math.radians(limit):
            local = m.r[joint] @ rotation(axis, math.radians(limit))
    u, _, vt = np.linalg.svd(local)
    pose.r[joint] = u @ vt


def reach(pose, chain, target, chibi, keep=True):
    """Leva mão ou pé ao alvo dobrando cotovelo ou joelho, sem esticar o osso."""
    m = model()
    a, b, c = (m.index[n] for n in chain)
    rot, pos = skeleton(pose, chibi)
    end = rot[c].copy()
    l1, l2 = np.linalg.norm(pos[b] - pos[a]), np.linalg.norm(pos[c] - pos[b])
    to = target - pos[a]
    dist = np.linalg.norm(to)
    if dist < 1e-6:
        return
    to = to / dist
    dist = min(max(dist, abs(l1 - l2) + 0.12 * min(l1, l2)), (l1 + l2) * 0.998)
    axis = pos[c] - pos[a]
    axis /= max(np.linalg.norm(axis), 1e-9)
    bend = pos[b] - pos[a]
    bend = bend - axis * (bend @ axis)
    if np.linalg.norm(bend) < 0.03 * l1:
        leg = "thigh" in chain[0]
        bend = rot[m.index["DEF-hips" if leg else "DEF-spine.003"]][:, 2] * (1 if leg else -1)
    # A dobra acompanha o membro e continua do mesmo lado.
    bend = arc(axis, to) @ bend
    bend = bend - to * (bend @ to)
    bend /= max(np.linalg.norm(bend), 1e-9)
    along = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    out = math.sqrt(max(0, l1 * l1 - along * along))
    elbow = pos[a] + to * along + bend * out
    turn(pose, a, arc(pos[b] - pos[a], elbow - pos[a]), chibi)
    _, pos = skeleton(pose, chibi)
    turn(pose, b, arc(pos[c] - pos[b], pos[a] + to * dist - pos[b]), chibi)
    if keep:
        rot, _ = skeleton(pose, chibi)
        turn(pose, c, end @ rot[c].T, chibi)


def drag(pose, handle, target, chibi=0.0):
    """Nova pose com a alça levada na direção do alvo. A original não muda."""
    pose = pose.copy()
    m = model()
    i = m.index
    rot, pos = skeleton(pose, chibi)
    now = handles(pose, chibi)[handle]
    if handle in CHAINS:
        reach(pose, CHAINS[handle], target, chibi, handle.startswith("Pé"))
    elif handle in MIDDLE:
        a, b, c = (i[n] for n in CHAINS[MIDDLE[handle]])
        axis = pos[c] - pos[a]
        axis /= max(np.linalg.norm(axis), 1e-9)
        old, new = (v - axis * (v @ axis) for v in (pos[b] - pos[a], target - pos[a]))
        if min(np.linalg.norm(old), np.linalg.norm(new)) < 0.015:
            turn(pose, a, arc(pos[b] - pos[a], target - pos[a]), chibi)
        else:
            angle = math.atan2(np.cross(old, new) @ axis, old @ new)
            turn(pose, a, rotation(axis, angle), chibi)
    elif handle in ("Cabeça", "Rosto"):
        pivot = i["DEF-head"]
        turn(pose, pivot, arc(now - pos[pivot], target - pos[pivot]), chibi, 50)
    elif handle == "Peito":
        for name in ("DEF-spine.001", "DEF-spine.002"):
            _, pos = skeleton(pose, chibi)
            now = handles(pose, chibi)[handle]
            pivot = i[name]
            delta = arc(now - pos[pivot], target - pos[pivot])
            angle, axis = angle_axis(delta)
            share = 0.5 if name == "DEF-spine.001" else 1
            turn(pose, pivot, rotation(axis, angle * share), chibi, 32)
    elif handle == "Quadril":
        feet = {n: pos[i[CHAINS[n][2]]].copy() for n in ("Pé E", "Pé D")}
        lift = body(chibi)[2]
        move = target - now
        pose.t[1] += rot[0].T @ move / lift
        for n, place in feet.items():
            reach(pose, CHAINS[n], place, chibi)
    return pose

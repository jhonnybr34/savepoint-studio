"""Renderização vetorial do manequim, compartilhada pela galeria e pela exportação."""

import math
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import (
    QPainter,
    QPen,
    QColor,
    QPixmap,
    QPolygonF,
    QLinearGradient,
    QRadialGradient,
)
from savepoint.animacao.gestos import Pose

MINT = "#88f0c4"
FRONT = "#f1a16d"
BACK = "#719deb"
IVORY = "#cfdbea"
DARK = "#101721"
PROPS = ["Sem objeto", "Bola", "Lança", "Espada", "Magia", "Eixo"]
JOINTS = [
    "Cabeça",
    "Ombros",
    "Quadril",
    "Cotovelo próximo",
    "Mão próxima",
    "Cotovelo distante",
    "Mão distante",
    "Joelho próximo",
    "Pé próximo",
    "Joelho distante",
    "Pé distante",
    "Objeto",
]


def render(p, pose, controls=False, hover=-1, grid=False):
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    q = [QPointF(*v) for v in pose.points]
    face = pose.direction

    def line(a, b, color, width=1):
        p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(a, b)

    def fill(color):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color) if isinstance(color, str) else color)

    def ball(pt, r, color, ry=None):
        g = QRadialGradient(pt + QPointF(-r * 0.28, -r * 0.44), r * 1.55)
        g.setColorAt(0, QColor(color).lighter(125))
        g.setColorAt(0.55, QColor(color))
        g.setColorAt(1, QColor(color).darker(165))
        fill(g)
        p.drawEllipse(pt, r, ry or r)

    def part(a, b, r, s, color):
        v = b - a
        angle = math.degrees(math.atan2(v.y(), v.x()))
        length = math.hypot(v.x(), v.y())
        p.save()
        p.translate(a)
        p.rotate(angle)
        g = QLinearGradient(0, -r, 0, r)
        for k, f in [(0, 128), (0.32, 95), (0.65, 110), (1, 165)]:
            g.setColorAt(k, QColor(color).darker(f))
        fill(g)
        p.drawPolygon(
            QPolygonF([QPointF(0, -r), QPointF(length, -s), QPointF(length, s), QPointF(0, r)])
        )
        p.drawEllipse(QPointF(), r, r)
        p.drawEllipse(QPointF(length, 0), s, s)
        p.restore()

    if grid:
        for i in range(0, 481, 40):
            line(QPointF(i, 0), QPointF(i, 480), "#1b2736")
            line(QPointF(0, i), QPointF(480, i), "#1b2736")
    line(QPointF(8, 435), QPointF(472, 435), "#536176", 1.7)

    def limb(start, i, color, leg):
        end = q[i + 1]
        part(start, q[i], 19 if leg else 15, 13 if leg else 10, color)
        ball(q[i], 14 if leg else 11, QColor(color).darker(135))
        part(q[i], end, 12 if leg else 10, 9 if leg else 8, color)
        if leg:
            part(end + QPointF(0, 3), end + QPointF(face * 24, 7), 11, 7, color)
        else:
            ball(end, 12, color, 13)

    shoulder = max(-19, min(19, (q[3].x() - q[5].x()) * 0.23))
    near = q[1] + QPointF(shoulder, 4)
    far = q[1] - QPointF(shoulder, -4)
    limb(far, 5, BACK, False)
    limb(q[2] + QPointF(face * 11, 0), 9, BACK, True)
    ball(q[2], 33, "#849ab5", 25)
    delta = q[2] - q[1]
    part(q[1] + delta * 0.46, q[2] - delta * 0.16, 23, 20, "#8098b3")
    part(q[1] + delta * 0.15, q[1] + delta * 0.52, 35, 24, IVORY)
    part(q[1], q[0], 13, 15, "#a0b6ce")
    limb(q[2] - QPointF(face * 11, 0), 7, FRONT, True)
    head = q[0]
    ball(head, 34, IVORY, 39)
    # Linha central do rosto e visor indicam a direção.
    part(head + QPointF(face * 11, 0), head + QPointF(face * 30, 0), 8, 6, "#394e69")
    line(head + QPointF(face * 19, -1), head + QPointF(face * 29, -1), MINT, 3)
    ball(head + QPointF(-face * 17, 2), 8, "#899eb8")
    limb(near, 3, FRONT, False)
    tip = q[11]
    hand = q[4]
    if pose.prop in ("Espada", "Lança", "Eixo"):
        v = tip - hand
        length = max(1, math.hypot(v.x(), v.y()))
        u = v / length
        perp = QPointF(-u.y(), u.x())
        line(hand - u * (min(length, 126) if pose.prop == "Lança" else 23), tip, MINT, 7)
        if pose.prop == "Espada":
            line(hand + u * 17 - perp * 22, hand + u * 17 + perp * 22, MINT, 7)
            fill("#c7fdec")
            p.drawPolygon(QPolygonF([hand + u * 22 - perp * 9, hand + u * 22 + perp * 9, tip]))
        if pose.prop == "Lança":
            fill("#bcffe2")
            p.drawPolygon(QPolygonF([tip, tip - u * 32 + perp * 10, tip - u * 32 - perp * 10]))
    elif pose.prop in ("Bola", "Magia"):
        ball(tip, 15, MINT)
        if pose.prop == "Magia":
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(MINT), 2))
            p.drawEllipse(tip, 24, 24)
            p.drawEllipse(tip, 30, 30)
    if controls:
        for i, pt in enumerate(q[: 11 if pose.prop == "Sem objeto" else 12]):
            p.setPen(QPen(QColor(MINT if i == hover else "#e1ebf9"), 2))
            p.setBrush(QColor("#1b2a40"))
            p.drawEllipse(pt, 9 if i == hover else 5, 9 if i == hover else 5)


def picture(pose, size=960):
    pix = QPixmap(size, size)
    pix.fill(QColor(DARK))
    p = QPainter(pix)
    try:
        p.scale(size / 480, size / 480)
        render(p, pose)
    finally:
        p.end()
    return pix


def read_pose(points, name, prop, direction):
    if (
        not isinstance(name, str)
        or len(name) > 90
        or prop not in PROPS
        or direction not in (-1, 1)
        or not isinstance(points, list)
        or len(points) != 12
        or not all(
            isinstance(pt, list)
            and len(pt) == 2
            and all(type(v) is int and 0 <= v <= 480 for v in pt)
            for pt in points
        )
    ):
        raise ValueError
    return Pose(name, tuple(map(tuple, points)), prop, direction)

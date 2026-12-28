"""Ateliê raster e linha do tempo. O documento original é somente leitura."""

import json
import math
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from functools import partial
from PIL import Image, ImageDraw, ImageOps
from PySide6.QtCore import QPointF, Qt, QTimer, QRectF, QSize
from PySide6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap, QIcon, QPainterPath, QPolygonF
from PySide6.QtWidgets import (
    QSizePolicy,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QListWidget,
    QListWidgetItem,
    QCheckBox,
    QInputDialog,
    QColorDialog,
    QLineEdit,
    QFileDialog,
    QMenu,
    QPlainTextEdit,
    QMessageBox,
    QApplication,
)
from savepoint.integracoes import affinity

from savepoint.atelie.arte import (
    Piece,
    FILTERS,
    compare,
    inspect_image,
    decode,
    blank,
    replace_region,
    check_size,
)
from savepoint.widgets import (
    btn,
    safe,
    text,
    combo,
    spin,
    line,
    form,
    qimage,
    run_job,
    warn,
    confirm,
    save_path,
)


TOOLS = [
    "Lápis",
    "Borracha",
    "Conta-gotas",
    "Balde",
    "Linha",
    "Retângulo",
    "Elipse",
    "Seleção",
    "Mover",
    "Laço",
]
BACKGROUND = ["Quadriculado", "Claro", "Escuro", "Verde"]


def turn_arrow(p, x, y, way, bright=False, reach=20):
    """Seta fina de duas pontas em volta de um canto: gira para um lado ou para o outro. way é a direção, em graus."""
    point = lambda deg, r: QPointF(x + r * math.cos(math.radians(deg)), y + r * math.sin(math.radians(deg)))
    half = 38
    line = QPainterPath(point(way - half, reach))
    for n in range(1, 13):
        line.lineTo(point(way - half + 2 * half * n / 12, reach))
    heads = QPainterPath()
    for side in (-1, 1):
        edge = way + side * half
        heads.addPolygon(QPolygonF([point(edge + side * 21, reach + 0.6), point(edge - side * 2, reach - 4.6), point(edge - side * 2, reach + 4.6)]))
        heads.closeSubpath()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    dark, light = QColor(16, 16, 18, 190), QColor("#ffffff" if bright else "#f2b84b")
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(dark, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(line)
    p.drawPath(heads)
    p.setPen(QPen(light, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawPath(line)
    p.fillPath(heads, light)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)


@lru_cache(maxsize=24)
def turn_cursor(way):
    pm = QPixmap(48, 48)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    turn_arrow(p, 24 - 13 * math.cos(math.radians(way)), 24 - 13 * math.sin(math.radians(way)), way, True, 16)
    p.end()
    return QCursor(pm, 24, 24)


@dataclass(frozen=True)
class Held:
    """Recorte solto. Guarda o desenho de partida e quanto ele andou, cresceu e girou."""

    src: Image.Image
    region: tuple | None
    mask: Image.Image | None
    box: tuple
    x: int = 0
    y: int = 0
    scale: float = 1
    angle: int = 0
    smooth: bool = False
    flip: bool = False
    first: object = None  # Como estava quando o mouse apertou.

    def size(self):
        w, h = self.box[2] - self.box[0], self.box[3] - self.box[1]
        return max(1, round(w * self.scale)), max(1, round(h * self.scale))

    def wide(self):
        return min(self.size())

    def center(self):
        if self.angle:
            return (self.box[0] + self.box[2]) / 2 + self.x, (self.box[1] + self.box[3]) / 2 + self.y
        w, h = self.size()
        left = self.box[0] + self.x + (self.box[2] - self.box[0] - w) // 2
        top = self.box[1] + self.y + (self.box[3] - self.box[1] - h) // 2
        return left + w / 2, top + h / 2

    def corners(self):
        (cx, cy), (w, h) = self.center(), self.size()
        a = math.radians(self.angle)
        c, s = math.cos(a), math.sin(a)
        return [(cx + u * w / 2 * c - v * h / 2 * s, cy + u * w / 2 * s + v * h / 2 * c) for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    def outward(self, n):
        return self.angle + (-135, -45, 45, 135)[n]

    def grip(self, x, y, zoom):
        """None move, ("puxar", canto) muda o tamanho e ("girar", None) gira."""
        if self.wide() * zoom <= 22:
            return None
        spots = self.corners()
        far = [max(abs(x - a), abs(y - b)) * zoom for a, b in spots]
        n = far.index(min(far))
        if far[n] <= 6:
            return "puxar", n
        cx, cy = self.center()
        a = math.radians(-self.angle)
        u, v = (x - cx) * math.cos(a) - (y - cy) * math.sin(a), (x - cx) * math.sin(a) + (y - cy) * math.cos(a)
        w, h = self.size()
        outside = abs(u) > w / 2 or abs(v) > h / 2
        return ("girar", None) if outside and far[n] <= 34 else None

    def dragged(self, grip, start, now, room):
        """Resultado do arrasto inteiro, contado desde onde o recorte estava ao apertar."""
        first = self.first or self
        dx, dy = now[0] - start[0], now[1] - start[1]
        if not grip:
            return replace(first, x=first.x + dx, y=first.y + dy, first=first)
        spots = first.corners()
        (px, py), (ax, ay) = spots[grip[1]], spots[(grip[1] + 2) % 4]
        u, v = px - ax, py - ay
        grow = 1 + (u * dx + v * dy) / (u * u + v * v)
        most = min(room[0] / max(1, abs(u)), room[1] / max(1, abs(v)))
        grow = max(1 / max(first.size()), min(grow, max(1, most)))
        out = replace(first, scale=first.scale * grow, first=first)
        w, h = out.size()
        bw, bh = self.box[2] - self.box[0], self.box[3] - self.box[1]
        if first.angle:
            cx, cy = ax + u * grow / 2, ay + v * grow / 2
            return replace(out, x=round(cx - (self.box[0] + self.box[2]) / 2), y=round(cy - (self.box[1] + self.box[3]) / 2))
        # Sem giro, o canto oposto fica cravado no mesmo pixel.
        left, top = round(ax) - (w if u < 0 else 0), round(ay) - (h if v < 0 else 0)
        return replace(out, x=left - self.box[0] - (bw - w) // 2, y=top - self.box[1] - (bh - h) // 2)

    def turned(self, start, now, snap):
        first = self.first or self
        cx, cy = first.center()
        way = math.atan2(now[1] - cy, now[0] - cx) - math.atan2(start[1] - cy, start[0] - cx)
        angle = first.angle + math.degrees(way)
        angle = round(angle / 15) * 15 if snap else round(angle)
        return replace(first, angle=(angle + 180) % 360 - 180, first=first)

    def draw(self):
        return transform(self.src, self.region or self.box, self.mask, self.x, self.y, self.scale, self.angle, self.smooth, self.flip)


class Canvas(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.e = editor
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self.drag = None
        self.hover = None
        self.measure = None
        self.img = None
        self.source = None  # Carimbo: camada copiada e ponto de origem.
        self.offset = None  # Distância entre a origem e onde se pinta.
        self.stamp = None
        self.ghost = self.ghost_img = None
        self.floating = self.held = self.grip = None
        self.press_at = self.at = None
        self.checker = QPixmap(26, 26)
        self.checker.fill(QColor("#525255"))
        p = QPainter(self.checker)
        for i in (0, 13):
            p.fillRect(i, i, 13, 13, QColor("#444447"))
        p.end()

    def paintEvent(self, event):
        if self.img is None:
            return
        p = QPainter(self)
        p.setClipRect(event.rect())
        bg = self.e.bg.currentIndex()
        if bg == 0:
            p.drawTiledPixmap(self.rect(), self.checker)
        else:
            p.fillRect(self.rect(), QColor(["", "#f4f4f4", "#151518", "#658971"][bg]))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.e.scale < 1)
        p.drawImage(self.rect(), self.img)
        z = self.e.scale
        if self.e.grid.isChecked() and not self.e.playing:
            self.e.pattern.draw(p, event.rect(), z, self.e.doc.size)
        if self.measure and self.e.tool.currentText() == "Régua":
            (x, y), (a, b) = self.measure
            for color, width in [("#09090c", 4), ("#ffdc73", 2)]:
                p.setPen(QPen(QColor(color), width))
                p.drawLine(
                    round((x + 0.5) * z), round((y + 0.5) * z), round((a + 0.5) * z), round((b + 0.5) * z)
                )
        if self.e.region and not self.e.playing:
            x, y, r, b = self.e.region
            rect = QRectF(x * z + 0.5, y * z + 0.5, (r - x) * z - 1, (b - y) * z - 1)
            p.setPen(QPen(QColor("#242427"), 2))
            p.drawRect(rect)
            p.setPen(QPen(QColor("#f7f396"), 2, Qt.PenStyle.DashLine))
            p.drawRect(rect)
        if self.e.lasso and not self.e.playing:
            p.setPen(QPen(QColor("#ffdb78"), 2))
            prev = self.e.lasso[-1]
            for point in self.e.lasso:
                p.drawLine(
                    round((prev[0] + 0.5) * z),
                    round((prev[1] + 0.5) * z),
                    round((point[0] + 0.5) * z),
                    round((point[1] + 0.5) * z),
                )
                prev = point
        name = self.e.tool.currentText()
        if name in ("Mover", "Transformar") and not self.e.playing and (piece := self.piece()):
            dots = [QPointF(x * z, y * z) for x, y in piece.corners()]
            p.setPen(QPen(QColor("#f2b84b"), 1, Qt.PenStyle.DashLine))
            p.drawPolygon(QPolygonF(dots))
            if piece.wide() * z > 22:
                for v in dots:
                    p.fillRect(round(v.x()) - 4, round(v.y()) - 4, 8, 8, QColor("#f2b84b"))
                # Setas do lado de fora dos cantos: ali se pega para girar.
                active = self.near_corner(piece) if self.drag != "Mover" else None
                for n, v in enumerate(dots):
                    turn_arrow(p, v.x(), v.y(), piece.outward(n), n == active)
        if name == "Carimbo" and self.source and self.hover is not None and not self.drag and not self.e.space:
            # Prévia do que vai ser copiado, dentro do círculo.
            if self.source[0].size == self.e.doc.size:
                at = (int(self.hover.x() / z), int(self.hover.y() / z))
                if self.stamp is None:
                    go = (at[0] - self.source[1][0], at[1] - self.source[1][1])
                    if self.ghost != (go, self.e.turn.value(), id(self.source)):
                        self.ghost, self.ghost_img = (go, self.e.turn.value(), id(self.source)), qimage(self.stamped(go))
                    shown = self.ghost_img
                else:
                    if self.ghost != id(self.stamp):
                        self.ghost, self.ghost_img = id(self.stamp), qimage(self.stamp)
                    shown = self.ghost_img
                reach = max(1, z * self.e.width_spin.value() / 2)
                path = QPainterPath()
                path.addEllipse(self.hover, reach, reach)
                p.save()
                p.setClipPath(path, Qt.ClipOperation.IntersectClip)
                p.setOpacity(0.8)
                p.drawImage(self.rect(), shown)
                p.restore()
        if name in ("Lápis", "Pincel", "Borracha", "Carimbo") and self.hover is not None and not self.e.space:
            radius = max(1, z * self.e.width_spin.value() / 2)
            for pen, width in [("#161619", 3), ("#fbfbfb", 1)]:
                p.setPen(QPen(QColor(pen), width))
                p.drawEllipse(self.hover, radius, radius)
        p.end()

    def piece(self):
        """O que Mover e Girar seguram: o recorte de agora, a seleção ou a camada inteira."""
        e = self.e
        if self.drag == "Mover" and self.held:
            return self.held
        if self.floating and self.floating[0] is e.active():
            return self.floating[1]
        box = e.region or e.active().getbbox()
        return Held(e.active(), e.region, e.mask, box, smooth=max(e.doc.size) > 256) if box else None

    def near_corner(self, piece):
        """Canto em que o mouse está pronto para girar, ou None."""
        if self.at is None or self.hover is None or piece.grip(*self.at, self.e.scale) != ("girar", None):
            return None
        return min(range(4), key=lambda n: math.dist(piece.corners()[n], self.at))

    def keep(self, held):
        """O recorte continua solto depois de largar o mouse. Girar de novo parte do original, sem perder nitidez."""
        self.floating = (self.e.active(), held)
        self.e.show_angle(held.angle)

    def mark_source(self, pt):
        """Marca de onde o carimbo copia. Vale para todos os quadros e camadas do mesmo tamanho."""
        self.source = (self.e.active().copy(), pt)
        self.offset = self.stamp = None
        self.e.notify(f"Origem marcada no quadro {self.e.index + 1}. Agora pinte onde quiser, até em outro quadro.")

    def restamp(self):
        self.offset = self.stamp = None
        self.update()

    def stamped(self, offset):
        """A origem inteira, girada e levada para o lugar da pintura."""
        import cv2
        import numpy as np

        im, (x, y) = self.source
        angle = self.e.turn.value()
        if not angle:
            out = blank(im.size)
            out.paste(im, offset)
            return out
        m = cv2.getRotationMatrix2D((x, y), -angle, 1)
        m[:, 2] += offset
        a = cv2.warpAffine(np.asarray(im.convert("RGBa")), m, im.size, flags=cv2.INTER_CUBIC)
        a[..., :3] = np.minimum(a[..., :3], a[..., 3:])
        return Image.fromarray(a, "RGBa").convert("RGBA")

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def xy(self, event):
        w, h = self.e.doc.size
        if self.e.snap.isChecked() and self.e.tool.currentText() in (
            "Linha",
            "Retângulo",
            "Elipse",
            "Seleção",
            "Mover",
            "Transformar",
            "Régua",
        ):
            return self.e.pattern.snap(
                event.position().x() / self.e.scale, event.position().y() / self.e.scale, (w, h)
            )
        return tuple(
            min(n - 1, max(0, int(v / self.e.scale)))
            for v, n in zip((event.position().x(), event.position().y()), (w, h))
        )

    def mousePressEvent(self, event):
        e = self.e
        if e.playing:
            return
        pt = self.xy(event)
        tool = e.tool.currentText()
        if tool == "Carimbo" and event.button() == Qt.MouseButton.RightButton:
            return self.mark_source(pt)
        if tool == "Carimbo" and event.button() == Qt.MouseButton.LeftButton:
            if self.source is None or self.source[0].size != e.doc.size:
                return e.notify("Primeiro clique com o botão direito em cima do que você quer copiar.")
            if self.stamp is None:
                self.offset = (pt[0] - self.source[1][0], pt[1] - self.source[1][1])
                self.stamp = self.stamped(self.offset)
        if tool == "Conta-gotas" or event.button() == Qt.MouseButton.RightButton:
            e.color = QColor(*e.doc.render(e.index).getpixel(pt)[:3])
            e.sample = e.color.name()
            e.color_update()
            e.info.setText(f"Cor coletada   {e.sample}   •   Escolha uma nova cor para substituir.")
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if tool == "Régua":
            self.drag = tool
            self.start = pt
            self.apply(pt)
            return
        if tool not in ("Seleção", "Laço") and not e.writable():
            return
        self.drag = "Mover" if tool == "Transformar" else tool
        self.press_at = (event.position().x() / e.scale, event.position().y() / e.scale)
        self.at = None
        if self.drag == "Mover":
            self.held = self.piece()
            self.grip = self.held and self.held.grip(event.position().x() / e.scale, event.position().y() / e.scale, e.scale)
            if self.held is None:
                self.drag = None
                return e.notify("A camada está vazia. Escolha a camada do recorte.")
        self.trail = pt
        self.start = self.prev = pt
        if tool in ("Seleção", "Laço"):
            e.clear_rect()
        else:
            self.src = e.active()
            self.work = blank(e.doc.size) if tool == "Pincel" else self.src.copy()
            self.brush = Image.new("L", e.doc.size)
        self.apply(pt)

    def apply(self, pt, final=False):
        e = self.e
        tool = self.drag
        if tool == "Régua":
            import math

            dx, dy = pt[0] - self.start[0], pt[1] - self.start[1]
            self.measure = (self.start, pt)
            self.e.notify(
                f"{math.hypot(dx, dy):.1f} px   •   {math.degrees(math.atan2(-dy, dx)):.1f}°   •   Δx {dx}   Δy {dy}"
            )
            self.update()
            return
        if tool == "Laço":
            if not e.lasso or e.lasso[-1] != pt:
                e.lasso.append(pt)
            self.update()
            return
        if tool == "Seleção":
            x, y = self.start
            u, v = pt
            e.region = min(x, u), min(y, v), max(x, u) + 1, max(y, v) + 1
            self.update()
            return
        color = (*e.color.getRgb()[:3], round(255 * e.opacity.value() / 100))
        size = e.width_spin.value()
        if tool == "Mover":
            snap = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
            if self.grip != ("girar", None):
                self.held = self.held.dragged(self.grip, self.start, pt, e.doc.size)
            elif self.at:
                self.held = self.held.turned(self.press_at, self.at, snap)
                e.notify(f"Girando {self.held.angle}°   •   Shift gira de 15 em 15")
            self.work = self.held.draw()
            e.frame().layers[e.layer] = self.work
            e.refresh()
            return
        elif tool in ("Lápis", "Borracha", "Pincel"):
            factor = e.smooth.value() / 100
            self.trail = tuple(a * factor + b * (1 - factor) for a, b in zip(self.trail, pt))
            if not final:
                pt = tuple(round(v) for v in self.trail)
            d = ImageDraw.Draw(self.work)
            ink = (0, 0, 0, 0) if tool == "Borracha" else color
            d.line((self.prev, pt), fill=ink, width=size)
            if size > 1:
                x, y = pt
                d.ellipse(
                    (
                        x - size // 2,
                        y - size // 2,
                        x + (size - 1) // 2,
                        y + (size - 1) // 2,
                    ),
                    fill=ink,
                )
            self.prev = pt
        elif tool == "Carimbo":
            factor = e.smooth.value() / 100
            self.trail = tuple(a * factor + b * (1 - factor) for a, b in zip(self.trail, pt))
            if not final:
                pt = tuple(round(v) for v in self.trail)
            d = ImageDraw.Draw(self.brush)
            d.line((self.prev, pt), fill=color[3], width=size)
            if size > 1:
                x, y = pt
                d.ellipse((x - size // 2, y - size // 2, x + (size - 1) // 2, y + (size - 1) // 2), fill=color[3])
            self.prev = pt
            # Mistura com a transparência já multiplicada, para a borda não escurecer.
            brush = self.brush
            if max(e.doc.size) > 256 and size > 4:
                from PIL import ImageFilter

                # Arte pintada pede emenda suave. Pixel art pequena fica com borda dura.
                brush = brush.filter(ImageFilter.GaussianBlur(size / 14))
            self.work = Image.composite(self.stamp.convert("RGBa"), self.src.convert("RGBa"), brush).convert("RGBA")
            self.work.paste(self.src, mask=brush.point(lambda v: 0 if v else 255))
        elif tool == "Balde":
            if e.region:
                x, y, r, b = e.region
                if x <= pt[0] < r and y <= pt[1] < b:
                    patch = self.work.crop(e.region)
                    ImageDraw.floodfill(patch, (pt[0] - x, pt[1] - y), color, thresh=e.tolerance.value())
                    self.work.paste(patch, (x, y))
            else:
                ImageDraw.floodfill(self.work, pt, color, thresh=e.tolerance.value())
        else:
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                import math

                x, y = self.start
                dx, dy = pt[0] - x, pt[1] - y
                if tool == "Linha":
                    a = round(math.atan2(dy, dx) * 4 / math.pi) * math.pi / 4
                    length = math.hypot(dx, dy)
                    pt = (
                        x + round(length * math.cos(a)),
                        y + round(length * math.sin(a)),
                    )
                else:
                    n = max(abs(dx), abs(dy))
                    pt = x + (n if dx >= 0 else -n), y + (n if dy >= 0 else -n)
            self.work = self.src.copy()
            d = ImageDraw.Draw(self.work)
            if tool == "Linha":
                d.line((self.start, pt), fill=color, width=size)
            else:
                x, y = self.start
                u, v = pt
                painter = d.rectangle if tool == "Retângulo" else d.ellipse
                painter(
                    (min(x, u), min(y, v), max(x, u), max(y, v)),
                    fill=color if e.filled.isChecked() else None,
                    outline=color,
                    width=size,
                )
        painted = Image.alpha_composite(self.src, self.work) if tool == "Pincel" else self.work
        out = replace_region(self.src, painted, e.region) if e.region else painted
        if e.mask is not None:
            out = Image.composite(out, self.src, e.mask)
        e.frame().layers[e.layer] = out
        e.refresh()

    def mouseMoveEvent(self, event):
        pt = self.xy(event)
        self.hover = event.position()
        self.at = (event.position().x() / self.e.scale, event.position().y() / self.e.scale)
        if not self.drag and self.e.tool.currentText() in ("Mover", "Transformar") and not self.e.space and not self.e.pan:
            piece = self.piece()
            grip = piece and piece.grip(*self.at, self.e.scale)
            near = self.near_corner(piece) if piece else None
            self.setCursor(turn_cursor(round(piece.outward(near) / 15) * 15) if near is not None else Qt.CursorShape.SizeFDiagCursor if grip else Qt.CursorShape.SizeAllCursor)
        self.update()
        self.e.coords.setText(f"{pt[0]} , {pt[1]} px")
        if self.drag and self.drag != "Balde":
            self.apply(pt)

    def mouseReleaseEvent(self, event):
        if not self.drag:
            return
        e = self.e
        self.at = (event.position().x() / e.scale, event.position().y() / e.scale)
        if self.drag != "Balde":
            self.apply(self.xy(event), True)
        if self.drag == "Régua":
            self.drag = None
            return
        if self.drag == "Laço":
            if len(e.lasso) > 2:
                e.mask = Image.new("L", e.doc.size)
                ImageDraw.Draw(e.mask).polygon(e.lasso, 255)
                e.region = e.mask.getbbox()
                e.notify("Laço ativo. A pintura e os ajustes respeitam a forma desenhada.")
            else:
                e.clear_rect()
            self.update()
        elif self.drag != "Seleção":
            final = e.active()
            e.frame().layers[e.layer] = self.src
            e.remember()
            e.frame().layers[e.layer] = final
            e.refresh()
            self.src = self.work = None
        else:
            x, y, r, b = e.region
            e.info.setText(
                f"Seleção de {r - x} × {b - y} px   •   A pintura e os ajustes respeitam a área marcada."
            )
        if self.drag == "Mover":
            held = replace(self.held, first=None)
            e.clear_rect()
            self.held = None
            self.keep(held)
            a = [c for v in held.corners() for c in v]
            if min(a) < 0 or max(a[::2]) > e.doc.size[0] or max(a[1::2]) > e.doc.size[1]:
                e.notify("Pixels fora da prancheta foram cortados. Ctrl+Z desfaz.")
        paint = self.drag not in ("Laço", "Seleção")
        self.drag = None
        if paint:
            e.refresh()


from savepoint.atelie.bancada import Bench, transform


class Editor(Bench, QDialog):
    def __init__(self, parent, scope, doc, title, source=None):
        super().__init__(parent)
        self.lib = parent.lib
        self.scope = scope
        self.doc = doc
        self.key = None
        self.source = source
        self.base = doc.render()
        self.index = 0
        self.layer = len(doc.names) - 1
        self.scale = 1
        self.region = None
        self.lasso = []
        self.mask = None
        self.undo_stack = []
        self.redo_stack = []
        self.dirty = not source
        self.playing = False
        self.sample = None
        self.color = QColor("#90E9C3")
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.advance)
        self.setObjectName("atelier")
        self.setWindowTitle("Ateliê   •   Save Point Studio")
        self.setMinimumSize(760, 510)
        self.resize(1310, 830)
        main = QVBoxLayout(self)
        main.setSpacing(5)
        main.setContentsMargins(8, 5, 8, 6)
        self.name = QLineEdit(title)
        self.name.setMaxLength(146)
        export = btn("Exportar", lambda: None)
        self.export_menu = QMenu(export)
        export.setMenu(self.export_menu)
        for name, fun in [
            ("PNG do quadro atual", self.png),
            ("Folha PNG + JSON", self.sheet),
            ("Animação GIF", partial(self.animate, "GIF")),
            ("Animação APNG", partial(self.animate, "PNG")),
            ("Aseprite com camadas", self.ase),
            ("Enviar quadro para o Affinity", self.send_affinity),
        ]:
            self.export_menu.addAction(name, fun)
        self.canvas = Canvas(self)
        self.controls(main, QHBoxLayout(), export)
        side = self.side
        self.filter = combo(FILTERS + ["Desfoque gaussiano", "Nitidez"])
        self.filter.currentIndexChanged.connect(self.filter_hint)
        self.filter_tip = text("", "muted", True)
        self.filter_tip.setFixedWidth(224)
        self.amount = spin(18, 0, 255)

        self.palette = combo(["Ficha de origem"])
        self.palette.setMinimumContentsLength(12)
        self.palette.setSizeAdjustPolicy(self.palette.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.palettes = []
        colors = (source or {}).get("palette", "")
        if not colors:
            self.palette.setItemText(0, "Cores básicas")
            colors = "#171820 #F8F9FC #FA997D #FFD87C #90E9C3 #8AA9FF #B6A0EF"
        self.palettes.append(colors.split())
        for item in self.lib.items(self.scope):
            if item["palette"]:
                self.palette.addItem("Ficha • " + item["title"][:24])
                self.palettes.append(item["palette"].split())
        for item in self.lib.guides[:12]:
            self.palette.addItem("Estudo • " + item["category"])
            self.palettes.append(item["palette"].split())
        self.read_palettes()
        self.palette.currentIndexChanged.connect(self.palette_change)
        self.palette.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.palette.setToolTip("Amostras para pintar. Trocar de paleta não recolore a imagem.")
        side.addLayout(line(self.palette, btn("Editar…", self.edit_palette)))
        side.addWidget(text("Amostras para pintar • clique para escolher", "muted", True))
        self.swatches = line()
        side.addLayout(self.swatches)
        self.palette_change()
        self.filter_hint()
        self.play = btn("▶ Reproduzir", self.toggle)
        self.position = text("", "section")
        self.ms = spin(100, 10, 60000)
        self.ms.setSuffix(" ms")
        self.ms.editingFinished.connect(self.set_duration)
        self.onion = QCheckBox("Quadro anterior")
        self.onion.toggled.connect(self.refresh)
        self.strip = QListWidget()
        self.strip.setFlow(QListWidget.Flow.LeftToRight)
        self.strip.setWrapping(False)
        self.strip.setFixedHeight(77)
        self.strip.setIconSize(QSize(40, 40))
        self.strip.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.strip.currentRowChanged.connect(self.select_frame)
        self.finish_ui(main)
        self.rebuild()
        QTimer.singleShot(0, self.fit)

    def frame(self):
        return self.doc.frames[self.index]

    def active(self):
        return self.frame().layers[self.layer]

    def clear_rect(self):
        self.canvas.measure = None
        self.canvas.floating = None
        self.show_angle(0)
        self.region = None
        self.lasso = []
        self.mask = None
        self.info.setText("Ajustes em toda a camada atual.")
        self.canvas.update()

    def notify(self, msg):
        self.info.setText(msg)
        self.info.setToolTip(safe(msg))

    def palette_change(self, *args):
        while self.swatches.count():
            self.swatches.takeAt(0).widget().deleteLater()
        for s in self.palettes[self.palette.currentIndex()]:
            b = btn("", partial(self.apply_color, QColor(s)), tip=s)
            b.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            b.setFixedHeight(21)
            b.setStyleSheet("background:" + s + ";border:0;border-radius:4px;padding:0")
            self.swatches.addWidget(b)

    def color_update(self):
        if hasattr(self, "surface"):
            self.surface.update()
        self.pick.setText(self.color.name().upper())
        fg = "#091622" if self.color.lightness() > 125 else "white"
        self.pick.setStyleSheet("background:" + self.color.name() + ";color:" + fg + ";")

    def apply_color(self, color):
        if color.isValid():
            self.color = color
            self.color_update()

    def set_color(self):
        self.apply_color(QColorDialog.getColor(self.color, self, "Cor da tinta"))

    def filter_hint(self, *args):
        n = self.filter.currentIndex()
        self.has_amount = 2 <= n <= 4 or 6 <= n <= 9 or n >= 16
        self.amount.setRange(2 if n == 4 else 0, 256 if n == 4 else 400 if n in (7, 8, 9, 17) else 255)
        self.amount.setValue(16 if n == 4 else 128 if n == 6 else 110 if 7 <= n <= 9 else 16)
        self.filter_tip.setText(
            [
                "Apaga pixels sem vizinhos sólidos. Confira estrelas e reflexos.",
                "Copia a cor vizinha para vazios cercados por 8 pixels sólidos.",
                "Remove a cor do canto ligada às bordas da área. Ajuste a tolerância.",
                "Colete a origem com o botão direito, escolha a cor final e a tolerância.",
                "Limita a quantidade de cores distintas. Uma paleta menor simplifica degradês e sombras.",
                "Usa as amostras da paleta escolhida no painel direito. Mantém a transparência.",
                "Corte de alfa entre 0 e 255. Pode serrilhar o contorno.",
                "Brilho em %. 100 mantém o original.",
                "Contraste em %. 100 mantém o original.",
                "Saturação em %. 100 mantém o original.",
                "Mantém a transparência original.",
                "Aplica a cor atual à borda interna da forma.",
                "Leva as emendas do tile para o centro.",
                "Espelha da esquerda para a direita.",
                "Espelha de cima para baixo.",
                "Sem seleção, esvazia a camada ativa.",
                "Raio em décimos de pixel. Suaviza também o canal alfa.",
                "Intensidade da nitidez em %. Preserva a transparência.",
            ][n]
        )

    def remember(self):
        if self.playing:
            self.stop()
        self.undo_stack.append((self.doc.clone(), self.index, self.layer))
        self.undo_stack = self.undo_stack[
            -max(2, min(32, 40_000_000 // (self.doc.size[0] * self.doc.size[1]))) :
        ]
        self.redo_stack.clear()
        self.dirty = True
        self.back.setEnabled(True)
        self.forward.setEnabled(False)

    def history(self, src, dst):
        if not src or self.canvas.drag:
            return
        self.stop()
        dst.append((self.doc.clone(), self.index, self.layer))
        size = self.doc.size
        label = self.doc.board_name
        self.doc, self.index, self.layer = src.pop()
        self.doc.board_name = label
        self.pages[self.tabs.currentIndex()] = self.doc
        self.dirty = True
        self.clear_rect()
        self.rebuild()
        if self.doc.size != size:
            self.fit()

    def undo(self):
        self.history(self.undo_stack, self.redo_stack)

    def redo(self):
        self.history(self.redo_stack, self.undo_stack)

    def rebuild(self):
        self.stop()
        self.stack.blockSignals(True)
        self.stack.clear()
        for n in reversed(range(len(self.doc.names))):
            it = QListWidgetItem(self.doc.names[n])
            it.setCheckState(Qt.CheckState.Checked if self.doc.visible[n] else Qt.CheckState.Unchecked)
            self.thumb(it, self.frame().layers[n])
            it.setToolTip("Visibilidade pela caixa • duplo clique renomeia")
            if self.doc.locked[n]:
                it.setText("🔒  " + it.text())
            self.stack.addItem(it)
        self.stack.setCurrentRow(len(self.doc.names) - 1 - self.layer)
        self.stack.blockSignals(False)
        self.lockbtn.setChecked(self.doc.locked[self.layer])
        self.sync_alpha()
        self.strip.blockSignals(True)
        self.strip.clear()
        for i, frame in enumerate(self.doc.frames):
            it = QListWidgetItem(str(i + 1))
            it.setToolTip(f"{frame.ms} ms")
            self.thumb(it, self.doc.render(i))
            self.strip.addItem(it)
        self.strip.setCurrentRow(self.index)
        self.strip.blockSignals(False)
        self.refresh()
        self.back.setEnabled(bool(self.undo_stack))
        self.forward.setEnabled(bool(self.redo_stack))

    @staticmethod
    def thumb(it, im):
        im = im.copy()
        im.thumbnail((48, 48))
        it.setIcon(QIcon(QPixmap.fromImage(qimage(im))))

    def refresh(self, *args):
        img = self.doc.render(self.index)
        if not self.playing and self.strip.currentItem() and not self.canvas.drag:
            self.thumb(self.strip.currentItem(), img)
            self.stack.blockSignals(True)
            for row in range(self.stack.count()):
                self.thumb(self.stack.item(row), self.frame().layers[-row - 1])
            self.stack.blockSignals(False)
        self.ms.setValue(self.frame().ms)
        if self.onion.isChecked() and not self.playing and len(self.doc.frames) > 1:
            prev = self.doc.render((self.index - 1) % len(self.doc.frames))
            prev.putalpha(prev.getchannel("A").point(lambda x: round(x * 0.32)))
            img = Image.alpha_composite(prev, img)
        self.canvas.img = qimage(img)
        self.canvas.update()
        self.position.setText(f"{self.index + 1} / {len(self.doc.frames)}")

    def select_layer(self, row):
        if row >= 0:
            self.layer = len(self.doc.names) - 1 - row
            self.lockbtn.setChecked(self.doc.locked[self.layer])
            self.sync_alpha()
            self.canvas.update()

    def show_layer(self, it):
        n = len(self.doc.names) - 1 - self.stack.row(it)
        self.remember()
        self.doc.visible[n] = it.checkState() == Qt.CheckState.Checked
        self.rebuild()

    def rename(self, it):
        name, ok = QInputDialog.getText(self, "Camada", "Nome", text=self.doc.names[self.layer])
        if ok and name.strip():
            self.remember()
            self.doc.names[self.layer] = name.strip()[:80]
            self.rebuild()

    def new_layer(self):
        self.remember()
        self.doc.add_layer(f"Camada {len(self.doc.names) + 1}")
        self.layer = len(self.doc.names) - 1
        self.rebuild()

    def paste_layer(self):
        from savepoint.widgets import clipboard_image

        if self.name.hasFocus() and not QApplication.clipboard().mimeData().hasImage():
            self.name.paste()
            return
        im = clipboard_image()
        if im is not None:
            self.import_layer(im, "Imagem colada")

    def place(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Importar camada", "", "Imagem (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            im = decode(Path(path).read_bytes())
            self.import_layer(im, Path(path).stem)

    def import_layer(self, im, name):
        im.thumbnail(self.doc.size, Image.Resampling.LANCZOS)
        full = blank(self.doc.size)
        spot = (full.width // 2, full.height // 2)
        if im.width < full.width or im.height < full.height:
            # Cola no meio do que está na tela, para não ter que procurar.
            vp = self.view.viewport()
            at = self.canvas.mapFrom(vp, vp.rect().center())
            seen = (at.x() / self.scale, at.y() / self.scale)
            # Com a arte centralizada, o meio exato vale mais que o arredondamento da tela.
            spot = [c if abs(v - c) <= 2 else v for v, c in zip(seen, spot)]
        spot = [min(n - v + v // 2, max(v // 2, round(c))) for n, v, c in zip(full.size, im.size, spot)]
        full.paste(im, (spot[0] - im.width // 2, spot[1] - im.height // 2))
        self.remember()
        self.doc.add_layer(name, full, self.index)
        self.layer = len(self.doc.names) - 1
        self.rebuild()

        self.clear_rect()
        self.choose_tool("Mover")

    def shift(self, step):
        i = self.layer
        k = i + step
        if 0 <= k < len(self.doc.names):
            self.remember()
            for arr in [self.doc.names, self.doc.visible, self.doc.locked, self.doc.opacity] + [
                f.layers for f in self.doc.frames
            ]:
                arr[i], arr[k] = arr[k], arr[i]
            from savepoint.atelie.partes import layers_changed
            layers_changed(self.doc.frames,lambda n:k if n==i else i if n==k else n)
            self.layer = k
            self.rebuild()

    def drop_layer(self):
        if self.doc.locked[self.layer]:
            return self.notify("Desbloqueie a camada antes de excluir.")
        if len(self.doc.names) > 1:
            self.remember()
            for arr in [self.doc.names, self.doc.visible, self.doc.locked, self.doc.opacity] + [
                f.layers for f in self.doc.frames
            ]:
                arr.pop(self.layer)
            from savepoint.atelie.partes import layers_changed
            layers_changed(self.doc.frames,lambda n:None if n==self.layer else n-int(n>self.layer))
            self.layer = max(0, self.layer - 1)
            self.rebuild()

    def select_frame(self, i):
        if i < 0:
            return
        self.index = i
        self.refresh()

    def set_duration(self):
        if self.frame().ms != self.ms.value():
            self.remember()
            self.frame().ms = self.ms.value()
            self.strip.currentItem().setToolTip(f"{self.frame().ms} ms")

    def all_times(self):
        self.remember()
        for f in self.doc.frames:
            f.ms = self.ms.value()
        self.rebuild()

    def insert_frame(self, duplicate):
        self.remember()
        self.doc.add_frame(self.index, duplicate)
        self.show_time(True)
        self.index += 1
        self.rebuild()

    def move_frame(self, d):
        i = self.index + d
        if 0 <= i < len(self.doc.frames):
            self.remember()
            self.doc.frames.insert(i, self.doc.frames.pop(self.index))
            self.index = i
            self.rebuild()

    def drop_frame(self):
        if any(self.doc.locked):
            return self.notify("Desbloqueie as camadas para excluir o quadro.")
        if len(self.doc.frames) > 1:
            self.remember()
            self.doc.frames.pop(self.index)
            self.index = min(self.index, len(self.doc.frames) - 1)
            self.rebuild()

    def toggle(self):
        if self.playing:
            self.stop()
        elif len(self.doc.frames) > 1:
            self.playing = True
            self.play.setText("Ⅱ Pausar")
            self.refresh()
            self.timer.start(self.frame().ms)
        else:
            self.notify("Duplique ou adicione outro quadro para animar.")

    def stop(self):
        self.timer.stop()
        if self.playing:
            self.playing = False
            self.play.setText("▶ Reproduzir")
            self.refresh()

    def advance(self):
        if self.playing:
            self.strip.setCurrentRow((self.index + 1) % len(self.doc.frames))
            self.timer.start(self.frame().ms)

    def split_sheet(self):
        from savepoint.atelie.folha import split
        split(self)

    def resize_doc(self):
        if any(self.doc.locked):
            return self.notify("Desbloqueie as camadas antes de redimensionar.")
        w, h = map(spin, self.doc.size)
        method = combo(["Pixels inteiros", "Suave", "Só tela, centralizar"])
        if form(
            self,
            "Tamanho de todos os quadros",
            [("Largura", w), ("Altura", h), ("Método", method)],
        ):
            size = (w.value(), h.value())
            check_size(size, len(self.doc.frames), len(self.doc.names))
            self.remember()
            for f in self.doc.frames:
                for i, src in enumerate(f.layers):
                    if method.currentIndex() == 2:
                        out = blank(size)
                        out.paste(
                            src,
                            ((size[0] - src.width) // 2, (size[1] - src.height) // 2),
                        )
                    else:
                        out = src.resize(
                            size,
                            Image.Resampling.LANCZOS if method.currentIndex() else Image.Resampling.NEAREST,
                        )
                    f.layers[i] = out
            from savepoint.atelie.partes import resize_parts
            for f in self.doc.frames:
                resize_parts(f,self.doc.size,size,tuple((a-b)//2 for a,b in zip(size,self.doc.size)) if method.currentIndex()==2 else None)
            self.doc.size = size
            self.clear_rect()
            self.rebuild()
            self.fit()

    def cutout(self):
        if not self.writable():
            return
        from savepoint.ia import visao

        self.stop()
        if not self.doc.visible[self.layer]:
            return warn(self, "Selecione uma camada visível.")
        if not visao.location("u2netp.onnx").is_file():
            if not confirm(
                self,
                "Recorte inteligente",
                "Baixar U²-Net pequeno (4,6 MB) do repositório rembg? A sua imagem continua neste computador.",
            ):
                return
            run_job(self, "Instalando o modelo local…", lambda: visao.install(cut=True))
        from savepoint.atelie.mesa import safe_cutout

        src = self.active()
        try:
            check_size(self.doc.size, len(self.doc.frames), len(self.doc.names) + 1)
            cut = run_job(
                self,
                "Detectando o assunto no computador…",
                lambda: safe_cutout(src, self.region, self.mask, visao.cutout),
            )
        except ValueError as exc:
            return warn(
                self,
                str(exc)
                + " A camada original foi mantida. Para um fundo uniforme, experimente Remover fundo por cor.",
            )
        self.preview("Recorte com IA", [], lambda: cut, cut=True)

    def cut_colors(self):
        """Recorta o detalhe da seleção tirando a cor em volta, da borda para o meio."""
        if not self.writable():
            return
        if not self.region:
            self.choose_tool("Seleção")
            return self.notify("Passe um retângulo ou o laço em volta do detalhe e clique de novo em Recortar seleção.")
        from savepoint.atelie.recorte import cut_out, guess

        src, region, mask = self.active(), self.region, self.mask
        reach = spin(guess(src, region, mask), 0, 120)
        middle = QCheckBox("Esvaziar também o miolo")
        middle.setChecked(True)
        middle.setToolTip("Tira a mesma cor de dentro do desenho, como o tecido no meio de um losango")
        self.preview(
            "Recortar seleção", [("Quanto tirar", reach), ("", middle)],
            lambda: cut_out(src, region, mask, reach.value(), middle.isChecked()), cut="solto",
        )

    def loose_cutout(self, result):
        """O recorte vira uma camada solta e o desenho de origem continua como estava."""
        self.remember()
        self.doc.add_layer("Recorte", result, self.index)
        self.layer = len(self.doc.names) - 1
        self.rebuild()
        self.clear_rect()
        self.region = result.getbbox()
        self.choose_tool("Mover")
        self.notify("Recorte solto em outra camada. Arraste para mover, ou Ctrl+C e cole em outro quadro.")

    def insert_cutout(self, result):
        n = self.layer
        self.duplicate()
        self.frame().layers[-1] = result
        self.doc.names[-1] = self.doc.names[n][:68] + " • recorte"
        self.doc.visible[n] = False
        while self.layer > n + 1:
            for a in [self.doc.names, self.doc.locked, self.doc.visible, self.doc.opacity] + [
                f.layers for f in self.doc.frames
            ]:
                a.insert(n + 1, a.pop())
            self.layer = n + 1
        self.rebuild()

    def review(self):
        self.inspect_layer()

    def tile_preview(self):
        d = QDialog(self)
        d.setWindowTitle("Repetição 3 × 3   •   inspecione as emendas")
        src = self.doc.render(self.index)
        src.thumbnail((270, 205))
        rep = blank((src.width * 3, src.height * 3))
        for x in range(3):
            for y in range(3):
                rep.paste(src, (x * src.width, y * src.height))
        label = text("")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setPixmap(QPixmap.fromImage(qimage(rep)).scaled(810, 615, Qt.AspectRatioMode.KeepAspectRatio))
        layout = QVBoxLayout(d)
        layout.addWidget(label)
        layout.addWidget(btn("Voltar ao ateliê", d.accept))
        d.exec()

    def trim(self):
        if any(self.doc.locked):
            return self.notify("Desbloqueie as camadas antes de aparar.")
        from savepoint.atelie.arte import crop_empty

        self.remember()
        crop_empty(self.doc)
        self.clear_rect()
        self.rebuild()
        self.fit()

    def diagnose(self):
        self.stop()
        im = self.doc.render(self.index)
        stats = inspect_image(im)
        report = [f"{s.capitalize()}   {v}" for s, v in stats.items()]
        if self.base.size == im.size:
            delta = compare(im, self.base)
            report.append(f"Pixels alterados desde a abertura   {sum(delta.histogram()[1:]):,}")
        if len(self.doc.frames) > 2:
            import numpy as np

            a = np.asarray(self.doc.render(self.index - 1).convert("RGBa"))
            b = np.asarray(im.convert("RGBa"))
            c = np.asarray(self.doc.render((self.index + 1) % len(self.doc.frames)).convert("RGBa"))
            blink = ((a == c).all(axis=2) & (a != b).any(axis=2)).sum()
            report.append(f"Mudanças que se revertem entre vizinhos   {blink}")
        report += [
            "",
            "Os números localizam possíveis problemas. Olhos, partículas, movimentos e bordas suaves podem ser intencionais.",
        ]
        from savepoint.atelie.arte import sequence_qa

        report.append("\nDuração total   " + str(sum(f.ms for f in self.doc.frames)) + " ms")
        report.append(sequence_qa(self.doc))
        d = QDialog(self)
        d.setWindowTitle("Inspeção   •   Quadro " + str(self.index + 1))
        d.resize(520, 540)
        lay = QVBoxLayout(d)
        field = QPlainTextEdit()
        field.setReadOnly(True)
        field.setPlainText(
            "Confira o tempo e possíveis falhas da animação. Quadros repetidos podem ser pausas intencionais.\n\n"
            + "\n".join(report)
        )
        lay.addWidget(field)
        lay.addWidget(btn("Voltar ao ateliê", d.accept))
        d.exec()

    def comparison(self):
        self.stop()
        dialog = QDialog(self)
        dialog.setWindowTitle("Comparar imagens")
        dialog.resize(940, 560)
        layout = QVBoxLayout(dialog)
        options = combo(["Original ao abrir"])
        options.addItem("Quadro anterior")
        others = [item for item in self.lib.items(self.scope) if item["thumb"]]
        for card in others:
            options.addItem(card["title"])
        layout.addWidget(options)
        row = line()
        layout.addLayout(row, 1)
        labels = []
        for s in ("Referência", "Atual", "Diferenças ampliadas"):
            stack = QVBoxLayout()
            stack.addWidget(text(s, "section"))
            holder = text("")
            holder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            holder.setMinimumSize(250, 300)
            holder.setStyleSheet("background:#444447;border-radius:10px")
            stack.addWidget(holder, 1)
            labels.append(holder)
            row.addLayout(stack)
        report = text("", "muted", True)
        layout.addWidget(report)
        current = self.doc.render(self.index)

        def show(a):
            if a == 0:
                before = self.base
            elif a == 1:
                before = self.doc.render(self.index - 1)
            else:
                before = decode(self.lib.original(others[a - 2]["id"]))
            if before.size == current.size:
                delta = compare(before, current)
                changed = sum(delta.histogram()[1:])
                report.setText(
                    f"{changed:,} pixels visíveis diferentes em {current.width} × {current.height}. Tons quentes indicam mudança."
                )
                highlight = ImageOps.colorize(delta.point(lambda x: min(255, x * 6)), "#212124", "#ff9866")
            else:
                report.setText(
                    "Resoluções diferentes. A visualização está ajustada e a contagem de diferenças foi desativada."
                )
                highlight = blank((1, 1))
            for lab, img in zip(labels, [before, current, highlight]):
                lab.setPixmap(
                    QPixmap.fromImage(qimage(img)).scaled(
                        280,
                        385,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                        if img.width > 300
                        else Qt.TransformationMode.FastTransformation,
                    )
                )

        options.currentIndexChanged.connect(show)
        show(0)
        dialog.exec()

    def png(self):
        path = save_path(self, "Exportar quadro", "arte", "png")
        if path:
            self.doc.render(self.index).save(path, "PNG")

    def sheet(self):
        cols, ok = QInputDialog.getInt(
            self,
            "Folha de sprites",
            "Colunas",
            min(8, len(self.doc.frames)),
            1,
            len(self.doc.frames),
        )
        if not ok:
            return
        path = save_path(self, "Folha e metadados", "folha", "png")
        if path:
            other = path.with_suffix(".json")
            if other.exists() and not confirm(self, "Substituir metadados?", other.name):
                return
            im, meta = self.doc.sheet(cols)
            meta["meta"]["image"] = path.name
            im.save(path, "PNG")
            other.write_text(json.dumps(meta, indent=2, ensure_ascii=False), "utf8")
            self.notify("Folha e JSON exportados.")

    def animate(self, fmt):
        if len(self.doc.frames) < 2:
            return warn(self, "São necessários pelo menos dois quadros.")
        ext = "gif" if fmt == "GIF" else "apng"
        path = save_path(self, "Exportar sequência", "movimento", ext)
        if path:
            self.doc.animation(path, fmt)
            self.notify("Animação exportada em " + ext.upper() + ".")

    def ase(self):
        path = save_path(self, "Salvar com camadas e quadros", "arte", "aseprite")
        if path:
            path.write_bytes(self.doc.ase())
            self.notify("Arquivo editável do Aseprite exportado.")

    def send_affinity(self):
        self.stop()
        layers = [
            (n, self.doc.rendered_layer(self.index, i))
            for i, n in enumerate(self.doc.names)
            if self.doc.visible[i]
        ]
        if not layers:
            return warn(self, "Ative pelo menos uma camada.")
        run_job(
            self,
            "Enviando as camadas visíveis a um documento novo…",
            lambda: affinity.send(layers, self.doc.size),
        )
        QMessageBox.information(
            self,
            "Documento criado",
            "Confira o quadro no Affinity e salve o novo documento com Ctrl+S.",
        )

    def repair(self):
        if not self.writable():
            return
        self.stop()
        if not self.region:
            self.choose_tool("Seleção")
            return self.notify("Arraste um retângulo sobre o defeito e clique novamente em Reparar seleção.")
        from savepoint.ia.criacao import repair_area

        original = self.active()
        if not self.doc.visible[self.layer]:
            return warn(self, "Escolha uma camada visível.")
        result = repair_area(self, original, self.region, self.mask)
        if result is not None:
            self.remember()
            self.frame().layers[self.layer] = (
                Image.composite(result, original, self.mask) if self.mask is not None else result
            )
            self.refresh()
            self.notify("A região foi substituída. Compare a versão antes de salvar.")

    def save(self):
        self.stop()
        title = self.name.text().strip() or "Arte"
        data = dict(
            title=title,
            category=(self.source or {}).get("category", "Arte"),
            notes=(self.source or {}).get("notes", ""),
            state="Em revisão",
        )
        if self.key or self.source:
            base = title[:138]
            existing = {i["title"] for i in self.lib.items(self.scope)}
            n = 2
            while title in existing:
                title = f"{base} · v{n}"
                n += 1
            data["title"] = title
        self.key = self.lib.save_piece(self.scope, data, self.bundle())
        self.last_saved = self.key
        self.dirty = False
        self.notify("Versão salva   •   " + title)
        self.setWindowTitle(f"{title}   •   Versão salva")
        self.name.setToolTip(safe(title))

    def reject(self):
        self.close_all()


def new_piece(parent, board=False):
    width = spin(512)
    height = spin(512)
    presets = combo(
        [
            "Ilustração 512 × 512",
            "Ícone 64 × 64",
            "Sprite 128 × 128",
            "Cenário 1280 × 720",
            "HUD 1920 × 1080",
            "Retrato 768 × 1024",
        ]
    )
    background = combo(["Transparente", "Papel claro", "Cinza neutro", "Azul escuro"])
    title = QLineEdit(f"Prancheta {len(parent.pages) + 1}" if board else "Arte sem título")

    def change(i):
        w, h = [
            (512, 512),
            (64, 64),
            (128, 128),
            (1280, 720),
            (1920, 1080),
            (768, 1024),
        ][i]
        width.setValue(w)
        height.setValue(h)

    presets.currentIndexChanged.connect(change)
    if form(
        parent,
        "Nova prancheta" if board else "Novo documento",
        [
            ("Título", title),
            ("Predefinição", presets),
            ("Largura", width),
            ("Altura", height),
            ("Fundo", background),
        ],
    ):
        size = width.value(), height.value()
        check_size(size)
        bg = background.currentIndex()
        piece = Piece(Image.new("RGBA", size, [(0, 0, 0, 0), "#F7F2E5", "#8A9094", "#171D29"][bg]))
        if bg and width.value() * height.value() <= 12_000_000:
            piece.add_layer("Desenho")
        return piece, title.text()

"""Leitura local de clipes. Os índices são baseados em zero, como no arquivo de seleção."""

import json
from pathlib import Path
import hashlib
from dataclasses import dataclass
import cv2
import numpy as np
from PIL import Image
from savepoint.atelie.arte import Frame, Piece, check_size, MAX_FRAMES


@dataclass
class Clip:
    path: Path
    size: tuple
    fps: float
    thumbs: list
    still: set
    digest: str


def frames(path):
    capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        if not capture.isOpened():
            raise ValueError("Não consegui abrir este vídeo. Use um MP4 local em H.264.")
        w, h, fps = (capture.get(i) for i in (3, 4, 5))
        if not (0 < w <= 4096 and 0 < h <= 4096 and w * h <= 9000000 and 0 < fps <= 300):
            raise ValueError("Use um vídeo de até 4K com taxa de quadros válida.")
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            yield fps, frame
    finally:
        capture.release()


def scan(path):
    path = Path(path)
    thumbs, still = [], set()
    previous = None
    for i, (fps, bgr) in enumerate(frames(path)):
        if i >= 1800:
            raise ValueError("Divida o vídeo em clipes de até 1.800 quadros.")
        h, w = bgr.shape[:2]
        ratio = min(160 / w, 100 / h)
        thumb = cv2.resize(
            bgr, (max(1, round(w * ratio)), max(1, round(h * ratio))), interpolation=cv2.INTER_AREA
        )
        if (
            previous is not None
            and previous.shape == thumb.shape
            and cv2.absdiff(previous, thumb).mean() < 0.65
        ):
            still.add(i)
        previous = thumb
        thumbs.append(Image.fromarray(thumb[:, :, ::-1]))
    if not thumbs:
        raise ValueError("Nenhum quadro legível.")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return Clip(path, (w, h), fps, thumbs, still, digest)


def suggest(clips, ms=80):
    """Amostre a distância visual acumulada sem alterar os originais."""
    if not clips:
        raise ValueError("Abra um vídeo primeiro.")
    w, h = clips[0].size
    limit = min(MAX_FRAMES, 24_000_000 // (w * h))
    if limit < len(clips):
        raise ValueError("Use menos clipes por montagem para caber no ateliê.")
    selected = []
    last = None
    for k, clip in enumerate(clips):
        budget = min(20, (limit - len(selected)) // (len(clips) - k))
        ids, distance = [0], [0.]
        prev = np.asarray(clip.thumbs[0])
        for i, thumb in enumerate(clip.thumbs[1:], 1):
            cur = np.asarray(thumb)
            delta = float(cv2.absdiff(cur, prev).mean())
            if delta >= .65:
                ids.append(i)
                distance.append(distance[-1] + delta)
                prev = cur
        points = np.linspace(0, distance[-1], min(budget, len(ids)))
        for j in np.unique(np.searchsorted(distance, points)):
            i = ids[j]
            cur = np.asarray(clip.thumbs[i])
            if last is not None and cv2.absdiff(cur, last).mean() < .65:
                continue
            selected.append((k, i, ms))
            last = cur
    validate(clips, selected)
    return selected


def key_color(rgb, channel=1):
    # Verde ou azul. Estima o fundo pelo canto superior esquerdo.
    a = rgb.astype(np.float64)
    bg = np.median(a[:60, :60].reshape(-1, 3), axis=0)
    i, j = [n for n in range(3) if n != channel]
    strength = bg[channel] - max(bg[i], bg[j])
    if strength <= 20:
        raise ValueError(
            "O canto superior esquerdo não tem a cor de fundo escolhida. Troque a cor ou mantenha o fundo."
        )
    other = np.maximum(a[:, :, i], a[:, :, j])
    alpha = 1 - np.clip((a[:, :, channel] - other - 12) / (strength * 0.75 - 12), 0, 1)
    alpha[alpha < 0.4] = 0
    alpha[alpha > 0.85] = 1
    neighbors = cv2.boxFilter(
        (alpha > 0).astype(np.uint8), -1, (3, 3), normalize=False, borderType=cv2.BORDER_CONSTANT
    )
    alpha[neighbors < 4] = 0
    color = (a - (1 - alpha[:, :, None]) * bg) / np.maximum(alpha[:, :, None], 0.01)
    color[:, :, channel] = np.minimum(
        color[:, :, channel], np.maximum(color[:, :, i], color[:, :, j])
    )
    color[alpha == 0] = 0
    return Image.fromarray(np.dstack([color.clip(0, 255), alpha * 255]).round().astype(np.uint8))


def validate(clips, seq):
    if not 1 <= len(seq) <= MAX_FRAMES:
        raise ValueError("Escolha de 1 a 128 quadros.")
    for c, n, ms in seq:
        if not (
            all(type(x) is int for x in (c, n, ms))
            and 0 <= c < len(clips)
            and 0 <= n < len(clips[c].thumbs)
            and 10 <= ms <= 60000
        ):
            raise ValueError("Clipe, quadro ou duração inválidos.")
    if any(c.size != clips[0].size for c in clips):
        raise ValueError("Use clipes com as mesmas dimensões.")


def recipe(clips, seq, mode):
    validate(clips, seq)
    return dict(
        fontes=[c.digest for c in clips],
        fundo=mode,
        quadros=[dict(clipe=c, quadro_do_video=n, ms=ms) for c, n, ms in seq],
    )


def load_recipe(path, clips):
    path = Path(path)
    if path.stat().st_size > 1000000:
        raise ValueError("Seleção muito grande.")
    data = json.loads(path.read_text("utf-8-sig"))
    if "fontes" in data and data["fontes"] != [c.digest for c in clips]:
        raise ValueError("Abra os mesmos vídeos na ordem original.")
    seq = [(q.get("clipe", 0), q["quadro_do_video"], q["ms"]) for q in data["quadros"]]
    validate(clips, seq)
    mode = data.get("fundo", 1)
    if mode not in (0, 1, 2):
        raise ValueError("Fundo inválido.")
    return seq, mode


def assemble(clips, seq, mode=1):
    validate(clips, seq)
    w, h = clips[0].size
    if w * h * len(seq) > 65000000:
        raise ValueError(
            "Reduza o número de quadros. Limite de 65 milhões de pixels antes do recorte."
        )
    images = {}
    boxes = []
    for c, clip in enumerate(clips):
        needed = {n for k, n, _ in seq if k == c}
        if not needed:
            continue
        with clip.path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != clip.digest:
                raise ValueError("O vídeo mudou. Abra o clipe novamente.")
        for n, (_, bgr) in enumerate(frames(clip.path)):
            if n not in needed:
                continue
            rgb = bgr[:, :, ::-1]
            im = key_color(rgb, mode) if mode else Image.fromarray(rgb).convert("RGBA")
            if im.size != (w, h):
                raise ValueError("Dimensões variáveis no vídeo.")
            images[c, n] = im
            box = im.getbbox()
            if box:
                boxes.append(box)
            needed.remove(n)
            if not needed:
                break
        if needed:
            raise ValueError("Vídeo incompleto.")
    if not boxes:
        raise ValueError("O recorte ficou vazio. Confira o fundo.")
    x, y, r, b = zip(*boxes)
    rect = (max(0, min(x) - 8), max(0, min(y) - 8), min(w, max(r) + 8), min(h, max(b) + 8))
    check_size((rect[2] - rect[0], rect[3] - rect[1]), len(seq))
    doc = Piece(images[seq[0][:2]].crop(rect))
    doc.frames = [Frame([images[c, n].crop(rect)], ms) for c, n, ms in seq]
    return doc

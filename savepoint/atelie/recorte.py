"""Recorte de um detalhe pela cor que está em volta dele, da borda da seleção para o meio."""

import cv2
import numpy as np
from PIL import Image

from savepoint.atelie.arte import blank


def measure(src, region, mask):
    """Distância de cada pixel até as cores da borda da seleção. Devolve também a área que vale."""
    im = np.asarray(src.crop(region))
    valid = im[..., 3] > 0
    inside = np.asarray(mask.crop(region)) > 127 if mask is not None else np.ones(valid.shape, bool)
    # Borda da área marcada, inclusive no laço.
    core = cv2.erode(np.pad(inside, 1).astype(np.uint8), np.ones((3, 3), np.uint8))[1:-1, 1:-1] > 0
    ring = inside & ~core
    lab = cv2.cvtColor(im[..., :3].astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    seen = lab[ring & valid]
    if not len(seen):
        return np.zeros(valid.shape, np.float32), inside & valid, ring
    count = min(5, len(seen))
    cv2.setRNGSeed(7)
    stop = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER, 30, 0.2)
    _, name, middle = cv2.kmeans(seen, count, None, stop, 3, cv2.KMEANS_PP_CENTERS)
    # Uma ponta do desenho pode tocar a borda. Cor rara ali não conta como fundo.
    share = np.bincount(name.ravel(), minlength=count) / len(seen)
    middle = middle[share >= min(0.08, share.max())]
    far = np.linalg.norm(lab[:, :, None] - middle[None, None], axis=3).min(2)
    return far, inside & valid, ring


def guess(src, region, mask=None):
    """Ponto de partida do controle: abaixo do corte que separa fundo e desenho, para o contorno escuro ficar."""
    far, valid, _ = measure(src, region, mask)
    if not valid.any():
        return 12
    level, _ = cv2.threshold(np.clip(far[valid] * 2, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    return int(np.clip(level * 0.22, 4, 40))


def cut_out(src, region, mask, reach, middle=True):
    """Só o detalhe, numa imagem do tamanho da arte. A origem não muda."""
    far, valid, ring = measure(src, region, mask)
    same = (far <= reach) | ~valid
    if not middle:
        _, label = cv2.connectedComponents(same.astype(np.uint8), connectivity=4)
        same &= np.isin(label, np.unique(label[(ring | ~valid) & same]))
    body = (valid & ~same).astype(np.uint8)
    # Farelo de poucos pixels, longe do desenho, sai junto com o fundo.
    n, label, stats, _ = cv2.connectedComponentsWithStats(body, connectivity=8)
    if n < 2:
        raise ValueError("Não sobrou desenho. Diminua Quanto tirar.")
    area = stats[:, cv2.CC_STAT_AREA].copy()
    area[0] = 0
    body = area[label] >= max(2, 0.04 * area.max())
    im = np.asarray(src.crop(region)).copy()
    im[..., 3] = np.where(body, im[..., 3], 0)
    im[im[..., 3] == 0] = 0
    out = blank(src.size)
    out.paste(Image.fromarray(im, "RGBA"), region[:2])
    return out

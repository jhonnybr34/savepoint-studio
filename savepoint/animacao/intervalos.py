"""Propostas locais de intermediários. Não inventa superfícies ausentes."""

import cv2
import numpy as np
from PIL import Image
from savepoint.atelie.arte import Piece, Frame, check_size, inspect_image, sequence_qa, decode


def guide_offset(poses, t, w, h):
    """Desvio da pose intermediária em relação à trajetória linear das juntas."""
    a, m, b = [np.array(p.points[:11], np.float32) for p in poses]
    delta = (m - ((1 - t) * a + t * b)) * [w / 480, h / 480]
    y, x = np.mgrid[:h, :w].astype(np.float32)
    result = np.zeros((h, w, 2), np.float32)
    weights = np.full((h, w), 0.1, np.float32)
    for (px, py), d in zip(m, delta):
        v = np.exp(-((x / w - px / 480) ** 2 + (y / h - py / 480) ** 2) / 0.012)
        weights += v
        result += v[:, :, None] * d
    return result / weights[:, :, None]


def between(first, last, t=0.5, poses=None, pixel=True, anchors=None):
    if first.size != last.size or not 0 < t < 1:
        raise ValueError("Use duas imagens do mesmo tamanho e uma posição interna.")
    w, h = first.size
    check_size((w, h), 3)
    a, b = [np.asarray(im.convert("RGBA")) for im in (first, last)]
    boxes = [im.getbbox() for im in (first, last)]
    if not all(boxes):
        raise ValueError("Quadro vazio.")

    def center(box):
        return np.array([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2], np.float32)

    shift = center(boxes[1]) - center(boxes[0])
    scale = min(1.0, 640 / max(w, h))
    W, H = max(16, round(w * scale)), max(16, round(h * scale))
    ratio = np.array([W / w, H / h], np.float32)

    def gray(im):
        arr = cv2.resize(im, (W, H), interpolation=cv2.INTER_AREA)
        return (
            (cv2.cvtColor(arr, cv2.COLOR_RGBA2GRAY).astype(np.float32) * 0.72 + 68)
            * arr[:, :, 3]
            / 255
        ).astype("uint8")

    ga, gb = gray(a), gray(b)
    y, x = np.mgrid[:H, :W].astype(np.float32)
    xy = np.dstack((x, y))

    def flow(src, dst, offset):
        aligned = cv2.remap(dst, xy + offset * ratio, None, cv2.INTER_LINEAR)
        f = cv2.calcOpticalFlowFarneback(src, aligned, None, 0.5, 4, 17, 4, 5, 1.2, 0)
        return f + offset * ratio

    ab, ba = flow(ga, gb, shift), flow(gb, ga, -shift)
    if anchors:
        # Controle local opcional, apenas com correspondências presentes nas duas artes.
        first_points, last_points = anchors
        for f, p, q in ((ab, first_points, last_points), (ba, last_points, first_points)):
            residual = np.zeros_like(f)
            weight = np.ones((H, W), np.float32) * 0.3
            for k in sorted(set(p) & set(q)):
                if int(k) not in (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28):
                    continue
                px, py = np.array(p[k]) * ratio
                correction = (np.array(q[k]) - p[k]) * ratio - f[
                    min(H - 1, int(py)), min(W - 1, int(px))
                ]
                if np.linalg.norm(correction) > 0.32 * max(W, H):
                    continue
                influence = np.exp(
                    -((x - px) ** 2 + (y - py) ** 2) / max(1, (0.095 * max(W, H)) ** 2)
                )
                residual += influence[:, :, None] * correction
                weight += influence
            f += residual / weight[:, :, None]
    target = xy
    if poses:
        target = xy - guide_offset(poses, t, W, H)

    def inverse(f, u):
        q = target
        for _ in range(3):
            q = target - u * cv2.remap(
                f, q, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
            )
        return (q - xy) / ratio

    fa, fb = inverse(ab, t), inverse(ba, 1 - t)
    out = np.empty_like(a)
    uncertain = 0
    visible = 0
    # Faixas de processamento mantêm a memória de trabalho proporcional à largura.
    for start in range(0, h, 128):
        end = min(h, start + 128)
        yy, xx = np.mgrid[start:end, :w].astype(np.float32)
        coord = np.dstack((xx, yy))
        small = (coord + 0.5) * ratio - 0.5

        def sample(src, f):
            pos = coord + cv2.remap(
                f, small, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
            )
            if pixel:
                return cv2.remap(src, pos, None, cv2.INTER_NEAREST)
            return cv2.remap(src, pos, None, cv2.INTER_LINEAR)

        aa, bb = sample(a, fa), sample(b, fb)
        diff = np.max(cv2.absdiff(aa, bb), axis=2)
        valid = (aa[:, :, 3] > 0) | (bb[:, :, 3] > 0)
        uncertain += int(((diff > 64) & valid).sum())
        visible += int(valid.sum())
        if pixel:
            value = aa if t <= 0.5 else bb
        else:
            value = cv2.addWeighted(aa, 1 - t, bb, t, 0)
            conflict = diff > 64
            value[conflict] = (aa if t <= 0.5 else bb)[conflict]
        out[start:end] = value
    result = Image.fromarray(out)
    return result, round(100 * uncertain / max(1, visible), 1)


def sources(lib, scope, key):
    from savepoint.animacao import sequencia as seq

    data = seq.read(lib, scope, key)
    rows = seq.status(lib, scope, key)
    if not rows or any(r["state"] != "Aprovado" for r in rows):
        raise ValueError("Aprove todos os desenhos principais primeiro.")
    data["anchors"] = {}
    for r in rows:
        if lib.db.execute("SELECT 1 FROM pieces WHERE card=?", (r["card"],)).fetchone():
            recipe = lib.piece(r["card"]).prep
            if recipe and recipe["native"] == list(
                decode(seq.approved(lib, scope, r["card"])["png"]).size
            ):
                data["anchors"][r["phase"]] = recipe["points"]
    return data, {r["phase"]: seq.approved(lib, scope, r["card"])["png"] for r in rows}


def assemble(data, raw, guided=True, pixel=True):
    poses = data["poses"]
    keys = sorted(raw)
    if len(keys) < 2:
        raise ValueError("Escolha pelo menos duas fases.")
    imgs = {}
    for i in keys:
        im = decode(raw[i])
        check_size(im.size, len(poses))
        if imgs and im.size != imgs[keys[0]].size:
            raise ValueError("Iguale as dimensões dos quadros principais.")
        imgs[i] = im
    doc = Piece(imgs[keys[0]])
    doc.frames = []
    log = []
    n = len(poses)
    for i, p in enumerate(poses):
        if i in imgs:
            im = imgs[i]
        else:
            start = max(
                (j for j in keys if j < i), default=keys[-1] - n if data["loop"] else keys[0]
            )
            end = min((j for j in keys if j > i), default=n + keys[0] if data["loop"] else keys[-1])
            if not start < i < end:
                im = imgs[min(keys, key=lambda j: abs(j - i))]
                log.append(f"Fase {i + 1} mantida por falta de extremo")
            else:
                times = [poses[j % n].ms for j in range(start, end)]
                t = sum(times[: i - start]) / sum(times)
                refs = (poses[start % n], p, poses[end % n]) if guided else None
                points = data.get("anchors", {})
                anchors = (
                    (points[start % n], points[end % n])
                    if guided and start % n in points and end % n in points
                    else None
                )
                im, error = between(imgs[start % n], imgs[end % n], t, refs, pixel, anchors)
                stats = inspect_image(im)
                log.append(
                    f"Fase {i + 1} • divergência {error}% • {stats['pontos isolados']} isolados • {stats['furos de 1 px']} furos"
                )
        doc.frames.append(Frame([im], p.ms))
    return doc, "\n".join(log) + "\n" + sequence_qa(doc)


# Acima disso, nos testes com arte real, o cabelo e os objetos se despedaçaram.
MAX_GAP = 25


def insert_middle(editor):
    from savepoint.widgets import warn, confirm, run_job

    editor.stop()
    doc = editor.doc
    i = editor.index
    if len(doc.frames) < 2 or any(doc.locked):
        return warn(editor, "Use dois ou mais quadros e desbloqueie as camadas.")
    a, b = doc.frames[i], doc.frames[(i + 1) % len(doc.frames)]
    if a.ms < 20:
        return warn(editor, "Use ao menos 20 ms para dividir o tempo do quadro.")
    check_size(doc.size, len(doc.frames) + 1, len(doc.names))

    def compute():
        results = []
        errors = []
        for first, last in zip(a.layers, b.layers):
            if not first.getbbox() or not last.getbbox():
                results.append(first.copy())
                if first.getbbox() != last.getbbox():
                    errors.append(100)
            else:
                im, error = between(first, last)
                results.append(im)
                errors.append(error)
        return results, max(errors, default=0)

    frames, err = run_job(editor, "Calculando quadro intermediário…", compute)
    if err > MAX_GAP:
        return warn(
            editor,
            f"As duas poses são diferentes demais ({err}% de divergência) e o quadro sairia "
            "quebrado. Desenhe essa pose: use Animar → Boneco 3D de poses como guia.",
        )
    if not confirm(
        editor,
        "Inserir proposta local",
        f"Entre {i + 1} e {(i + 1) % len(doc.frames) + 1} • divergência máxima {err}%. O tempo será dividido. Confira a pose e use Ctrl+Z para desfazer.",
    ):
        return
    editor.remember()
    doc.frames.insert(i + 1, Frame(frames, a.ms - a.ms // 2))
    a.ms //= 2
    editor.index = i + 1
    editor.show_time(True)
    editor.rebuild()

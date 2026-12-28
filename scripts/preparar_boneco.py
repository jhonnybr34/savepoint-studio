"""Converte o GLB da Universal Animation Library (Quaternius, CC0) no recurso do boneco 3D.

Uso: python scripts/preparar_boneco.py AnimationLibrary_Godot_Standard.glb
"""

import json
from pathlib import Path
import struct
import sys

import numpy as np

FPS = 24
TYPES = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def main(source):
    raw = Path(source).read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    doc = json.loads(raw[20 : 20 + n])
    blob = raw[28 + n :]

    def read(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        kind, k = np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        step = v.get("byteStride", kind.itemsize * k)
        rows = np.ndarray((a["count"], k), kind, blob, start, (step, kind.itemsize)).copy()
        return rows

    nodes = doc["nodes"]
    skin = doc["skins"][0]
    joints = skin["joints"]
    parent = {c: i for i, node in enumerate(nodes) for c in node.get("children", [])}
    order = {j: k for k, j in enumerate(joints)}
    parents = [order.get(parent.get(j), -1) for j in joints]
    assert all(p < k for k, p in enumerate(parents))
    rest_t = np.array([nodes[j].get("translation", [0, 0, 0]) for j in joints], np.float32)
    rest_r = np.array([nodes[j].get("rotation", [0, 0, 0, 1]) for j in joints], np.float32)
    pos, tri, jnt, wgt, mat = [], [], [], [], []
    base = 0
    for m, p in enumerate(doc["meshes"][0]["primitives"]):
        at = p["attributes"]
        v = read(at["POSITION"])
        w = read(at["WEIGHTS_0"]).astype(np.float32)
        t = read(p["indices"]).reshape(-1, 3).astype(np.int64) + base
        pos.append(v)
        jnt.append(read(at["JOINTS_0"]).astype(np.uint8))
        wgt.append(w / w.sum(1, keepdims=True))
        tri.append(t)
        mat.append(np.full(len(t), m, np.uint8))
        base += len(v)
    out = dict(
        nomes=np.array([nodes[j]["name"] for j in joints]),
        pais=np.array(parents, np.int16),
        t=rest_t,
        r=rest_r,
        inv=read(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1),
        pos=np.concatenate(pos),
        tri=np.concatenate(tri).astype(np.uint16),
        jnt=np.concatenate(jnt),
        wgt=np.concatenate(wgt).astype(np.float16),
        mat=np.concatenate(mat),
    )
    names = []
    for a in doc["animations"]:
        if a["name"].endswith("_RM"):
            continue
        end = max(float(read(s["input"]).max()) for s in a["samplers"])
        times = np.arange(0, max(1, round(end * FPS)) + 1) / FPS
        rot = np.repeat(rest_r[None], len(times), 0)
        mov = np.repeat(rest_t[None], len(times), 0)
        for c in a["channels"]:
            k = order.get(c["target"]["node"])
            if k is None or c["target"]["path"] == "scale":
                continue
            s = a["samplers"][c["sampler"]]
            x, y = read(s["input"])[:, 0], read(s["output"]).astype(np.float64)
            if c["target"]["path"] == "rotation":
                for i in range(1, len(y)):
                    if y[i] @ y[i - 1] < 0:
                        y[i] *= -1
            got = np.stack([np.interp(times, x, y[:, i]) for i in range(y.shape[1])], 1)
            if c["target"]["path"] == "rotation":
                rot[:, k] = got / np.linalg.norm(got, axis=1, keepdims=True)
            else:
                mov[:, k] = got
        i = len(names)
        names.append(a["name"])
        out[f"r{i}"], out[f"t{i}"] = rot.astype(np.float16), mov[:, :2].astype(np.float32)
        print(a["name"], len(times), "mov fora do quadril", float(abs(mov[:, 2:] - rest_t[2:]).max()))
    out["acoes"] = np.array(names)
    target = Path(__file__).resolve().parents[1] / "assets" / "boneco" / "boneco.npz"
    np.savez_compressed(target, **out)
    print(target.stat().st_size, len(out["pos"]), len(out["tri"]), out["pos"].min(0), out["pos"].max(0))


if __name__ == "__main__":
    main(sys.argv[1])

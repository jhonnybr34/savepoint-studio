"""Busca local por conteúdo com CLIP quantizado, sem upload das referências."""

from functools import lru_cache
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request

import numpy as np
from PIL import Image, ImageOps
from savepoint.biblioteca.memoria import folder, search_key

BASE = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/"
FILES = {
    "tokenizer.json": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
    "onnx/vision_model_quantized.onnx": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
    "onnx/text_model_quantized.onnx": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
}


def location(f):
    return folder() / "modelos" / "clip-b32-q8" / Path(f).name


def ready():
    return all(location(f).is_file() for f in FILES)


CUT_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
CUT_HASH = "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8"


def install(cut=False):
    files = {"u2netp.onnx": CUT_HASH} if cut else FILES
    for f, digest in files.items():
        p = location(f)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and sha256(p.read_bytes()).hexdigest() == digest:
            continue
        url = CUT_URL if cut else BASE + f
        with tempfile.NamedTemporaryFile(delete=False, dir=p.parent) as tmp:
            path = Path(tmp.name)
        try:
            check = sha256()
            with urllib.request.urlopen(url, timeout=90) as response, path.open("wb") as out:
                while chunk := response.read(1024 * 1024):
                    check.update(chunk)
                    out.write(chunk)
                    if out.tell() > 100_000_000:
                        raise ValueError("Arquivo de modelo acima do tamanho esperado.")
            if check.hexdigest() != digest:
                raise ValueError("O modelo baixado não passou na verificação SHA-256.")
            os.replace(path, p)
        finally:
            path.unlink(missing_ok=True)
    return True


# O modelo entende melhor inglês. Este pequeno vocabulário cobre termos de arte
# frequentes em português. Termos em inglês são aceitos como estão.
WORDS = dict(
    x.split(":")
    for x in """
arvore:tree arvores:trees copa:foliage planta:plant flor:flower flores:flowers grama:grass floresta:forest bosque:forest folha:leaf mato:grass tronco:trunk galho:branch
pedra:rock montanha:mountain mapa:map estrada:road caminho:path floresta:forest ceu:sky estrela:star sol:sun lua:moon nuvem:cloud chuva:rain neve:snow fogo:fire agua:water
lago:lake mar:sea rio:river praia:beach deserto:desert caverna:cave ruina:ruins noite:night dia:day luz:light escuro:dark claro:bright
casa:house castelo:castle loja:shop vila:village cidade:city predio:building torre:tower porta:door janela:window telhado:roof ponte:bridge madeira:wood metal:metal
mulher:woman homem:man pessoa:person personagem:character guerreira:warrior guerreiro:warrior heroi:hero arqueiro:archer cavaleiro:knight robo:robot automato:automaton
mago:wizard maga:witch dragao:dragon lobo:wolf inseto:insect aranha:spider cachorro:dog gato:cat passaro:bird ave:bird cavalo:horse monstro:monster criatura:creature
rosto:face olhos:eyes olho:eye retrato:portrait mao:hand cabelo:hair corpo:body armadura:armor roupa:clothes vestido:dress bota:boot capa:cape asas:wings
espada:sword machado:axe arma:weapon escudo:shield arco:bow flecha:arrow elmo:helmet capacete:helmet frasco:bottle pocao:potion livro:book tesouro:treasure
bau:chest moeda:coin coracao:heart chave:key icone:icon inventario:inventory botao:button menu:menu interface:interface jogo:game cenario:environment
pintura:painting desenho:drawing aquarela:watercolor vetor:vector magica:magic magia:magic raio:lightning cristal:crystal fantasia:fantasy paisagem:landscape
vermelho:red vermelha:red azul:blue amarelo:yellow amarela:yellow verde:green dourado:gold dourada:gold branco:white branca:white preto:black preta:black roxo:purple
rosa:pink cinza:gray correndo:running andando:walking ataque:attack parado:standing voando:flying cima:above lateral:side frente:front costas:back
""".split()
)


@lru_cache(maxsize=1)
def tokenizer():
    model = json.loads(location("tokenizer.json").read_text("utf8"))["model"]
    return model["vocab"], {tuple(pair.split()): i for i, pair in enumerate(model["merges"])}


def tokens(s):
    vocab, ranks = tokenizer()
    words = re.findall("[a-z]+|[0-9]", search_key(s))
    out = [vocab["<|startoftext|>"]]
    for word in words:
        if word in {
            "de",
            "a",
            "as",
            "o",
            "os",
            "do",
            "da",
            "das",
            "dos",
            "em",
            "no",
            "na",
            "e",
            "uma",
            "um",
            "com",
            "para",
        }:
            continue
        chars = list(WORDS.get(word, word))
        chars[-1] += "</w>"
        while len(chars) > 1:
            pair = min(zip(chars, chars[1:]), key=lambda x: ranks.get(x, 10**8))
            if pair not in ranks:
                break
            seq = []
            i = 0
            while i < len(chars):
                if tuple(chars[i : i + 2]) == pair:
                    seq.append("".join(pair))
                    i += 2
                else:
                    seq.append(chars[i])
                    i += 1
            chars = seq
        out.extend(vocab[c] for c in chars)
    if len(out) < 2:
        raise ValueError("Digite um assunto, por exemplo, árvore ou castelo.")
    return np.asarray([out[:76] + [vocab["<|endoftext|>"]]], dtype=np.int64)


@lru_cache(maxsize=2)
def session(encoder):
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.log_severity_level = 3
    return ort.InferenceSession(
        str(location("onnx/" + encoder + "_model_quantized.onnx")),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )


def unit(x):
    return (x[0] / max(1e-8, np.linalg.norm(x[0]))).astype(np.float32)


def embed_text(prompt):
    t = tokens(prompt)
    inp = {"input_ids": t, "attention_mask": np.ones_like(t)}
    model = session("text")
    return unit(model.run(["text_embeds"], {i.name: inp[i.name] for i in model.get_inputs()})[0])


def embed_image(raw):
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    bg = Image.new("RGB", im.size, (128, 128, 128))
    bg.paste(im, mask=im.getchannel("A"))
    a = (
        np.array(
            ImageOps.pad(bg, (224, 224), method=Image.Resampling.BICUBIC, color=(128, 128, 128)),
            dtype=np.float32,
        )
        / 255
    )
    a = (a - [0.48145466, 0.4578275, 0.40821073]) / [0.26862954, 0.26130258, 0.27577711]
    x = np.ascontiguousarray(a.transpose(2, 0, 1)[None], dtype=np.float32)
    return unit(session("vision").run(["image_embeds"], {"pixel_values": x})[0])


def rank(root, items, prompt=None, reference=None):
    # Cache no perfil, fora do pacote de compartilhamento. Remoção via trigger.
    import sqlite3

    db = sqlite3.connect(Path(root) / "memoria.sqlite3", timeout=8)
    try:
        query = embed_text(prompt) if prompt else embed_image(reference)
        scores = {}
        for item in items:
            if not item["thumb"]:
                continue
            i = item["id"]
            row = db.execute("SELECT vector FROM clip_vectors WHERE card=?", (i,)).fetchone()
            if row:
                vec = np.frombuffer(row[0], dtype=np.float32)
            else:
                vec = embed_image(item["thumb"])
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO clip_vectors(card,vector) SELECT id,? FROM cards WHERE id=?",
                        (vec.tobytes(), i),
                    )
            scores[i] = float(vec @ query)
        return scores
    finally:
        db.close()


@lru_cache(maxsize=1)
def segmenter():
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 3
    opts.log_severity_level = 3
    return ort.InferenceSession(
        str(location("u2netp.onnx")), sess_options=opts, providers=["CPUExecutionProvider"]
    )


def cutout(image):
    model = segmenter()
    sample = image.convert("RGB").resize((320, 320), Image.Resampling.LANCZOS)
    x = np.asarray(sample, dtype=np.float32)
    x = (x / max(float(x.max()), 1.0) - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    tensor = np.ascontiguousarray(x.transpose(2, 0, 1)[None], dtype=np.float32)
    out = model.run(None, {model.get_inputs()[0].name: tensor})[0][0, 0]
    if float(out.max() - out.min()) < 1e-5:
        raise ValueError("O modelo não encontrou um objeto definido.")
    out = (out - out.min()) / (out.max() - out.min())
    matte = Image.fromarray(np.uint8(np.round(out * 255))).resize(image.size, Image.Resampling.LANCZOS)
    from PIL import ImageChops

    result = image.copy()
    result.putalpha(ImageChops.multiply(matte, image.getchannel("A")))
    return result


if __name__ == "__main__":
    print(install())
    print(install(cut=True))

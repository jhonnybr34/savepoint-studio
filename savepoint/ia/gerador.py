"""Uma solicitação explícita por clique. Sem repetição, histórico de chaves ou fila em nuvem."""

import base64
import json
import os
import secrets
import http.client
from PIL import Image, ImageDraw
from savepoint.atelie.arte import encode, decode

DEFAULT_MODEL = os.environ.get("SAVEPOINT_IMAGE_MODEL", "gpt-image-2.6-flare")


def request_data(fields, images, mask=None):
    if not images:
        return "/v1/images/generations", "application/json", json.dumps(fields).encode()
    boundary = "----sps" + secrets.token_hex(16)
    body = bytearray()

    def add(name, data, file=""):
        body.extend(("--" + boundary + '\r\nContent-Disposition: form-data; name="' + name + '"').encode())
        if file:
            body.extend(('; filename="' + file + '"\r\nContent-Type: image/png').encode())
        body.extend(b"\r\n\r\n" + data + b"\r\n")

    for k, v in fields.items():
        add(k, str(v).encode("utf-8"))
    for n, data in enumerate(images):
        add("image[]" if len(images) > 1 else "image", data, f"imagem{n}.png")
    if mask:
        add("mask", mask, "mascara.png")
    body.extend(("--" + boundary + "--\r\n").encode())
    return "/v1/images/edits", "multipart/form-data; boundary=" + boundary, bytes(body)


def generate(prompt, token, model, images=(), mask=None, size="auto", transparent=False):
    if not token.strip():
        raise ValueError("Chave da API não informada. Use a ponte com o Codex ou o Affinity.")
    if not model.strip():
        raise ValueError("Informe o modelo de imagem.")
    fields = {"model": model.strip(), "prompt": prompt, "size": size, "n": 1, "output_format": "png"}
    if transparent:
        fields["background"] = "transparent"
    endpoint, content_type, body = request_data(fields, images, mask)
    client = http.client.HTTPSConnection("api.openai.com", timeout=300)
    try:
        client.request(
            "POST", endpoint, body, {"Content-Type": content_type, "Authorization": "Bearer " + token.strip()}
        )
        resp = client.getresponse()
        raw = resp.read(64 * 1024**2)
        if resp.status != 200:
            msg = {
                400: "Confira modelo, tamanho e formato do pedido.",
                401: "A chave não foi aceita.",
                403: "Acesso restrito ao modelo.",
                429: "Limite ou saldo da API atingido.",
            }
            raise ValueError(
                f"API de imagens • HTTP {resp.status}. "
                + msg.get(resp.status, "Serviço indisponível.")
                + " Nenhuma nova tentativa automática."
            )
        payload = json.loads(raw)
        return decode(base64.b64decode(payload["data"][0]["b64_json"], validate=True))
    except (TimeoutError, OSError) as e:
        raise ValueError(
            "Sem resposta confirmada da API. Verifique o histórico do serviço antes de reenviar."
        ) from e
    finally:
        client.close()


def masked_input(src, rect, selection=None):
    x, y, r, b = rect
    mask = Image.new("RGBA", src.size, "white")
    ImageDraw.Draw(mask).rectangle((x, y, r - 1, b - 1), fill=(0, 0, 0, 0))
    if selection is not None:
        mask.putalpha(selection.point(lambda x: 255 - x))
    return encode(src), encode(mask)

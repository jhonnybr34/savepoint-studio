"""Ponte local para o MCP de desktop do Affinity. Só cria documentos."""

import base64
import http.client
import json
from contextlib import contextmanager


@contextmanager
def connection(timeout=20):
    c = http.client.HTTPConnection("::1", 6767, timeout=timeout)
    try:
        c.request("GET", "/sse", headers={"Accept": "text/event-stream"})
        s = c.getresponse()
        if s.status != 200:
            raise ValueError("MCP do Affinity indisponível.")

        def receive():
            while True:
                line = s.readline()
                if not line:
                    raise ConnectionError("O Affinity encerrou a conexão.")
                if line.startswith(b"data:"):
                    return line[5:].decode("utf8").strip()

        path = receive()
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Endpoint do MCP inválido.")
        seq = 0

        def rpc(method, params, note=False):
            nonlocal seq
            seq += 1
            body = {"jsonrpc": "2.0", "method": method, "params": params}
            if not note:
                body["id"] = seq
            sender = http.client.HTTPConnection("::1", 6767, timeout=timeout)
            try:
                sender.request("POST", path, json.dumps(body).encode(), {"Content-Type": "application/json"})
                reply = sender.getresponse()
                if reply.status not in (200, 202, 204):
                    raise ConnectionError(f"Affinity HTTP {reply.status}")
            finally:
                sender.close()
            if not note:
                while True:
                    result = json.loads(receive())
                    if isinstance(result, dict) and result.get("id") == seq:
                        if "error" in result:
                            raise ValueError(str(result["error"])[:500])
                        return result["result"]

        rpc(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "Save Point Studio", "version": "1.0.0"},
            },
        )
        rpc("notifications/initialized", {}, True)
        yield rpc
    except OSError as exc:
        raise ConnectionError(
            "Abra o Affinity e ative o servidor MCP local na porta 6767. " + str(exc)
        ) from exc
    finally:
        c.close()


def call(rpc, name, **args):
    r = rpc("tools/call", {"name": name, "arguments": args})
    text = "\n".join(b.get("text", "") for b in r.get("content", []))
    if r.get("isError"):
        raise ValueError(text[:600])
    return text


def probe():
    with connection(5) as rpc:
        return "execute_script" in {x["name"] for x in rpc("tools/list", {})["tools"]}


JS = r"""
const {Document,NewDocumentOptions}=require('/document.js');
const {UnitType}=require('/units.js'),{PixelBuffer,RasterFormat}=require('/rasterobject.js');
const {RasterNodeDefinition}=require('/nodes.js'),{AddChildNodesCommandBuilder}=require('/commands.js');
const o=NewDocumentOptions.createDefault();
o.units=UnitType.Pixel;o.dpi=96;o.width=cfg.w;o.height=cfg.h;
o.isTransparentBackground=true;o.rasterFormat=RasterFormat.RGBA8;
const doc=Document.create(o);
const chars='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/', lut=new Uint8Array(128);
for(let i=0;i<64;i++) lut[chars.charCodeAt(i)]=i;
const b=AddChildNodesCommandBuilder.create();
for (const [name,src] of cfg.layers){
 const p=PixelBuffer.create(cfg.w,cfg.h,RasterFormat.RGBA8);
 const a=new Uint8Array(p.buffer);
 let j=0;
 for(let i=0;i<src.length;i+=4){
  const v=lut[src.charCodeAt(i)]<<18|lut[src.charCodeAt(i+1)]<<12|lut[src.charCodeAt(i+2)]<<6|lut[src.charCodeAt(i+3)];
  a[j++]=v>>16;if(j<a.length)a[j++]=v>>8&255;if(j<a.length)a[j++]=v&255;
 }
 const m=RasterNodeDefinition.create(RasterFormat.RGBA8);
 m.bitmap=p.createCompatibleBitmap(true);m.userDescription=name;b.addNode(m);
}
if(cfg.layers.length) doc.executeCommand(b.createCommand(false));
if(cfg.prompt) console.log("AI_RESULT "+String(doc.generateImage(cfg.prompt)));
console.log("SPS_OK "+doc.sessionUuid+" "+[...doc.currentSpread.children].length);
"""


def send(layers, size, prompt="", test=False):
    w, h = size
    if w * h * max(1, len(layers)) > 10_000_000:
        raise ValueError("Envie até 10 megapixels somando as camadas ou use a imagem composta.")
    if any(im.size != size for _, im in layers):
        raise ValueError("Todas as camadas precisam da mesma tela.")
    cfg = dict(
        w=w,
        h=h,
        prompt=prompt,
        layers=[[name, base64.b64encode(im.convert("RGBA").tobytes()).decode()] for name, im in layers],
    )
    script = "const cfg=" + json.dumps(cfg) + ";" + JS
    if test:
        script += "doc.close();"
    with connection(240 if prompt else 65) as rpc:
        call(rpc, "read_sdk_documentation_topic", filename="preamble")
        result = call(rpc, "execute_script", script=script)
    if "SPS_OK " not in result or "NOT_ALLOWED" in result or "AI_RESULT false" in result:
        raise ValueError("O Affinity não confirmou a operação. " + result[:420])
    return result[:420]


def receive_active(desktop):
    """Exporta apenas a página atual. O SDK limita o acesso a arquivos ao desktop."""
    from pathlib import Path
    import secrets

    temp = Path(desktop) / ("sps-retorno-" + secrets.token_hex(16) + ".png")
    if not temp.parent.is_dir() or temp.exists():
        raise ValueError("Área de trabalho indisponível para a transferência.")
    script = (
        """
const {Document,FileExportOptions,FileExportArea}=require('/document.js');
const doc=Document.current;
if(!doc) throw Error("Abra o documento a importar.");
doc.export("""
        + json.dumps(str(temp))
        + """,FileExportOptions.createWithPresetName('PNG'),FileExportArea.createForCurrentSpread());
console.log("SPS_EXPORT");
"""
    )
    try:
        with connection(80) as rpc:
            call(rpc, "read_sdk_documentation_topic", filename="preamble")
            result = call(rpc, "execute_script", script=script)
        if "SPS_EXPORT" not in result or not temp.is_file():
            raise ValueError("A exportação do Affinity não foi concluída. " + result[:300])
        if temp.stat().st_size > 32 * 1024**2:
            raise ValueError("O PNG excede o limite de 32 MB.")
        return temp.read_bytes()
    finally:
        temp.unlink(missing_ok=True)

"""Exercita a aplicação distribuída contra bibliotecas descartáveis."""

from tempfile import TemporaryDirectory
from pathlib import Path

from PySide6.QtCore import Qt
from PIL import Image

from savepoint.atelie import arte
from savepoint.ia import visao
from savepoint.atelie import editor
from savepoint.ia import criacao
from savepoint.biblioteca.memoria import Library
from savepoint.ia.direcao import grant, enqueue, deliver


def run(app, window):
    results = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        a = Library(root / "a")
        b = Library(root / "b")
        try:
            import cv2
            import numpy as np
            from savepoint.animacao import video
            path=root/"amostra.mp4"
            writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),24,(128,96))
            for n in range(3):
                pixels=np.full((96,128,3),(0,255,0),np.uint8)
                pixels[60:80,30+n*10:50+n*10]=(0,0,255)
                writer.write(pixels)
            writer.release()
            clip=video.scan(path)
            cut=video.assemble([clip],[(0,0,90),(0,2,160)])
            results["video"]=len(clip.thumbs)==3 and cut.render().getpixel((0,0))[3]==0 and cut.frames[1].ms==160
            ui = window(a)
            ui.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            ui.show()
            app.processEvents()
            ui.reflow()
            results["guias"] = len(ui.visible_cards)
            results["interface"] = not ui.grab().isNull()
            scope = a.create("Teste", "Linha clara")
            ui.load(scope)
            msg = criacao.Creation(ui, scope)
            msg.goal.setPlainText("Castelo e telhado")
            msg.prepare()
            results["direcao"] = "Linha clara" in msg.description()
            msg.close()
            image = Image.new("RGBA", (90, 64), "#235852")
            image.paste("#e8a191", (12, 10, 80, 48))
            art = arte.Piece(image)
            d = editor.Editor(ui, scope, art, "Teste")
            d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            d.show()
            app.processEvents()
            d.new_layer()
            d.insert_frame(True)
            d.set_duration()
            results["lapis"] = d.tool.currentText() == "Lápis"
            d.grid.setChecked(True)
            results["grade"] = not d.canvas.grab().isNull()
            d.alpha.setValue(62)
            d.lock()
            d.add_board(arte.Piece(arte.blank((30, 30))), "Vista")
            d.tabs.setCurrentIndex(0)
            d.save()
            results["editor"] = not d.grab().isNull()
            d.close()
            grant(a, scope, True)
            code = enqueue(a, scope, "arte", "teste", [])
            deliver(a, code, arte.encode(image))
            a.export(scope, root / "tmp.sps")
            project = b.restore(root / "tmp.sps")
            saved = b.items(project)
            results["pacote"] = len(saved) == 2 and len(b.piece(saved[1]["id"]).frames) == 2
            doc = b.piece(saved[1]["id"])
            results["pranchetas"] = (
                doc.boards[0].size == (30, 30)
                and doc.opacity[-1] == 62
                and doc.locked[-1]
                and len(d.buttons) == 16
            )
            results["reparo"] = arte.heal(image, (16, 13, 18, 19)).size == image.size
            from savepoint.animacao import painel_boneco
            from savepoint.atelie import pixels
            puppet = painel_boneco.PuppetDialog(ui)
            results["boneco"] = (
                len(puppet.poses) == 8 and puppet.document().render().getbbox() is not None
            )
            puppet.close()
            small, _ = pixels.snap([image], 16, 2)
            results["pixels"] = small[0].width < image.width and pixels.count(small[0]) <= 16
            if visao.ready():
                results["clip"] = len(visao.rank(b.root, saved, prompt="montanha")) == 2
            if visao.location("u2netp.onnx").is_file():
                results["recorte"] = visao.cutout(image).size == image.size
            ui.close()
            app.processEvents()
        finally:
            a.db.close()
            b.db.close()
    return results

"""Comparação visual com uma referência aprovada no mesmo escopo."""

from PySide6.QtWidgets import QDialog, QVBoxLayout, QPlainTextEdit
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from savepoint.voz import voice
from savepoint.widgets import line, text, btn, warn, confirm, qimage, combo
from savepoint.atelie.arte import encode, decode
from savepoint.ia.direcao import enqueue, shared, grant
from savepoint.ia.criacao import hand_over


def review(editor):
    editor.stop()
    lib = editor.lib
    scope = editor.scope
    approved = [i for i in lib.items(scope) if i["thumb"] and i["state"] == "Aprovado"]
    if not approved:
        return warn(editor, "Aprove uma imagem nesta biblioteca ou projeto para comparar.")
    d = QDialog(editor)
    d.setWindowTitle("Revisar quadro   /   Comparar com imagem aprovada")
    layout = QVBoxLayout(d)
    pick = combo([f"{i['title'][:64]}  ·  {i['id']}" for i in approved])
    layout.addLayout(
        line(text(f"Quadro {editor.index + 1}", "eyebrow"), None, text("Imagem aprovada"), pick)
    )
    left, right = text(""), text("")
    for item in [left, right]:
        item.setAlignment(Qt.AlignmentFlag.AlignCenter)
        item.setFixedSize(385, 335)
        item.setStyleSheet("background:#424245")
    layout.addLayout(line(left, right))

    def show(target, im):
        target.setPixmap(
            QPixmap.fromImage(qimage(im)).scaled(
                target.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
        )

    current = editor.doc.render(editor.index)
    show(left, current)

    def update(*args):
        show(right, decode(lib.original(approved[pick.currentIndex()]["id"])))

    pick.currentIndexChanged.connect(update)
    update()
    note = voice(QPlainTextEdit())
    note.setMaximumHeight(75)
    note.setPlaceholderText(
        "O que deve ser corrigido? Exemplo: manter uma única lâmina no machado."
    )
    layout.addWidget(note)

    def replace():
        doc = editor.doc
        if len(doc.names) != 1 or doc.locked[0] or doc.opacity[0] != 100 or not doc.visible[0]:
            return warn(
                d,
                "Para substituir o quadro, use uma única camada visível, desbloqueada e com 100% de opacidade.",
            )
        im = decode(lib.original(approved[pick.currentIndex()]["id"]))
        if im.size != current.size:
            return warn(d, "As dimensões precisam ser iguais. Ajuste uma cópia no ateliê primeiro.")
        if confirm(
            d, "Substituir quadro", "Trocar o quadro inteiro pela imagem da direita? Ctrl+Z desfaz."
        ):
            editor.remember()
            doc.frames[editor.index].layers[0] = im
            editor.refresh()
            d.accept()

    def request():
        from savepoint.biblioteca.memoria import field

        if scope <= 0:
            return warn(d, "Salve a animação em um projeto para pedir correções.")
        defect = note.toPlainText().strip()
        if not defect or len(defect) > 3000:
            return warn(d, "Descreva o ajuste em até 3.000 caracteres.")
        ref = approved[pick.currentIndex()]
        title = field(f"Correção • {editor.name.text()[:90]} • quadro {editor.index + 1}", 150)
        prompt = f"Imagem 1: quadro a corrigir. Imagem 2: referência aprovada. Corrija apenas o defeito descrito. Mantenha a pose, fundo transparente e registro de {current.width} × {current.height} pixels. Ajuste solicitado: {defect}"
        if not shared(lib, scope):
            if not confirm(
                d,
                "Liberar este projeto para a sua IA?",
                "As IAs que você ligou poderão ler o estilo, as fichas aprovadas e os pedidos deste projeto.",
            ):
                return
            grant(lib, scope, True)
        if not confirm(
            d,
            "Criar pedido",
            "O Studio guarda uma cópia do quadro e manda as duas imagens com o texto. O pedido fica aberto até a IA entregar ou você cancelar.",
        ):
            return
        key = lib.add(
            scope,
            dict(title=title + " • origem", category="Quadro", notes="", state="Em revisão"),
            encode(current),
        )
        try:
            code = enqueue(lib, scope, title, prompt, [key, ref["id"]], [key])
        except Exception:
            lib.remove(key)
            raise
        hand_over(d, lib, [code])
        d.accept()

    layout.addLayout(
        line(
            btn("Fechar", d.reject),
            None,
            btn("Usar imagem da direita", replace),
            btn("Pedir correção", request, "primary"),
        )
    )
    d.exec()

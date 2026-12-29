"""Abrir uma cópia de um quadro em um editor escolhido localmente."""

from pathlib import Path
import tempfile
from PySide6.QtCore import QSettings, QProcess
from PySide6.QtWidgets import QFileDialog, QCheckBox
from savepoint.widgets import btn, text, form, warn, confirm


def open_copy(editor):
    settings = QSettings(str(editor.lib.root / "editores.ini"), QSettings.Format.IniFormat)
    scope = str(editor.scope)
    chosen = [settings.value(scope, settings.value("padrao", ""))]
    label = text(chosen[0] or "Selecione um programa instalado.", "muted", True)

    def choose():
        path = QFileDialog.getOpenFileName(
            editor, "Escolha o programa de desenho", "", "Aplicativo (*.exe)"
        )[0]
        if path:
            chosen[0] = path
            label.setText(path)

    specific = QCheckBox("Usar apenas neste projeto")
    specific.setChecked(settings.contains(scope))
    specific.setEnabled(editor.scope > 0)
    if not form(
        editor,
        "Abrir em outro programa",
        [
            (
                "",
                text(
                    "Serve para Photoshop, Krita, Affinity, Clip Studio e outros. Abre uma cópia do quadro em PNG, sem as camadas. Salve nesse mesmo PNG para trazer de volta.",
                    "muted",
                    True,
                ),
            ),
            ("", label),
            ("", btn("Escolher aplicativo…", choose)),
            ("", specific),
        ],
    ):
        return
    exe = Path(chosen[0])
    if exe.suffix.lower() != ".exe" or not exe.is_absolute() or not exe.is_file():
        return warn(editor, "Escolha um editor instalado.")
    if not confirm(editor, "Abrir cópia neste programa?", str(exe)):
        return
    settings.setValue(scope if specific.isChecked() else "padrao", str(exe))
    if not specific.isChecked():
        settings.remove(scope)
    folder = editor.lib.root / "Edicao"
    folder.mkdir(exist_ok=True)
    path = Path(tempfile.mkdtemp(dir=folder)) / "quadro.png"
    editor.doc.render(editor.index).save(path)
    ok, _ = QProcess.startDetached(str(exe), [str(path)], str(exe.parent))
    if ok:
        editor.external_copy = path
        editor.notify("Salve no editor e use Arquivo → Trazer de volta como camada.")
    else:
        warn(editor, "O aplicativo não abriu. A cópia ficou em " + str(path))


def bring_back(editor):
    from savepoint.atelie.arte import decode

    path = getattr(editor, "external_copy", None)
    if not path or not path.is_file():
        return editor.place()
    if not confirm(
        editor, "Importar como nova camada?", "Confira se salvou as alterações em " + str(path)
    ):
        return
    if path.stat().st_size > 32 * 1024 * 1024:
        return warn(editor, "PNG maior que 32 MB.")
    image = decode(path.read_bytes())
    if image.size != editor.doc.size:
        return warn(editor, "O tamanho mudou. Importe por Camada para ajustar.")
    editor.import_layer(image, "Retorno do editor")

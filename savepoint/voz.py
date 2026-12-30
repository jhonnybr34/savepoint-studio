"""Botão de falar em vez de digitar. Usa a digitação por voz do Windows: sem modelo local, sem conta e sem chave."""

import sys

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtWidgets import QLineEdit, QToolButton

from savepoint import registro
from savepoint.icones import icon

TIP = (
    "Falar em vez de digitar. O Windows escreve o que você diz, e você corrige depois.\n"
    "Precisa de microfone e internet: quem ouve é o serviço de voz da Microsoft.\n"
    "Na engrenagem do Windows dá para ligar a pontuação automática."
)
WIN, H, UP = 0x5B, 0x48, 2


def press():
    """Aperta Windows + H, o atalho do próprio Windows para digitar por voz."""
    import ctypes

    send = ctypes.windll.user32.keybd_event
    for key, way in ((WIN, 0), (H, 0), (H, UP), (WIN, UP)):
        send(key, 0, way, 0)


def talk(field):
    """Deixa o cursor no campo certo antes de chamar o Windows, porque o texto entra onde o cursor está."""
    from savepoint.widgets import warn

    field.window().activateWindow()
    field.setFocus(Qt.FocusReason.OtherFocusReason)

    def go():
        if not field.hasFocus():
            return
        try:
            press()
        except Exception as e:
            registro.note("digitação por voz", error=e)
            warn(field.window(), "Não consegui abrir a digitação por voz. Clique no texto e aperte Windows + H.")

    QTimer.singleShot(120, field, go)


class Corner(QObject):
    """Segura o botão no canto de baixo do campo, sem cobrir o texto."""

    def __init__(self, field, button):
        super().__init__(field)
        self.field, self.button = field, button
        field.viewport().installEventFilter(self)
        self.place()

    def place(self):
        area = self.field.viewport().geometry()
        self.button.move(area.right() + 5, area.bottom() - self.button.height())

    def eventFilter(self, thing, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.place()
        return False


def voice(field):
    """Põe o microfone num campo de texto e devolve o próprio campo."""
    if sys.platform != "win32":
        return field
    if isinstance(field, QLineEdit):
        act = field.addAction(icon("microfone"), QLineEdit.ActionPosition.TrailingPosition)
        act.setToolTip(TIP)
        act.triggered.connect(lambda: talk(field))
        field.mic = act
        return field
    b = QToolButton(field)
    b.setObjectName("mic")
    b.setIcon(icon("microfone"))
    b.setIconSize(QSize(18, 18))
    b.setFixedSize(30, 30)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(TIP)
    b.setAccessibleName("Falar em vez de digitar")
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.clicked.connect(lambda: talk(field))
    field.setViewportMargins(0, 0, 36, 0)
    field.mic = b
    field.corner = Corner(field, b)
    return field

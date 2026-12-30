"""Ícones de linha do Studio. Traço único de 24 por 24, desenhados para o programa."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

INK = "#e9e7e2"
DARK = "#241a08"
ACCENT = "#f2b84b"

SHAPES = {
    "microfone": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6"/>',
    "criar": '<path d="M11 3l1.9 5.1L18 10l-5.1 1.9L11 17l-1.9-5.1L4 10l5.1-1.9z"/><path d="M18.5 15v5M16 17.5h5"/>',
    "andar": '<circle cx="13" cy="4.2" r="1.9"/><path d="M12.6 8.5l-1 5.3 3.2 3 1 4.7M11.6 13.8l-2 3.7-3.4 3M12.6 8.5L9 10.2l-1.3 3.3M12.6 8.5l2.6 3 3 .8"/>',
    "mais": '<path d="M12 5v14M5 12h14"/>',
    "imagem": '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l4.8-4.2 3.4 2.7 3.6-3.7 4.4 4.3"/>',
    "lapis": '<path d="M4 20l1-4.4L16.2 4.4a1.6 1.6 0 012.3 0l1.1 1.1a1.6 1.6 0 010 2.3L8.4 19z"/><path d="M14.3 6.3l3.4 3.4"/>',
    "nota": '<path d="M6 3.5h8l4.5 4.5v12.5H6z"/><path d="M14 3.5V8h4.5M9 12.5h6M9 16h4"/>',
    "video": '<rect x="3.5" y="5" width="17" height="14" rx="2"/><path d="M10 9.2v5.6l4.8-2.8z"/>',
    "quadros": '<rect x="3.5" y="7" width="7" height="10" rx="1.2"/><rect x="13.5" y="7" width="7" height="10" rx="1.2"/><path d="M5 4h14M5 20h14"/>',
    "grade": '<rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M12 4v16M4 12h16"/>',
    "pixels": '<path d="M4 20v-5h5v-5h5V5h6"/><path d="M4 20h16V5" opacity=".45"/>',
    "letras": '<rect x="3.5" y="3.5" width="17" height="17" rx="2"/><path d="M8 16.5l4-9.5 4 9.5M9.4 13.2h5.2"/>',
    "salvar": '<path d="M12 4v11M7.5 11l4.5 4.5 4.5-4.5M4.5 19.5h15"/>',
    "enviar": '<path d="M12 16V5M7.5 9L12 4.5 16.5 9M4.5 19.5h15"/>',
    "buscar": '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/>',
    "livro": '<path d="M12 6.5C9.8 4.9 7 4.4 3.5 4.7v13.6c3.5-.3 6.3.2 8.5 1.8 2.2-1.6 5-2.1 8.5-1.8V4.7C17 4.4 14.2 4.9 12 6.5z"/><path d="M12 6.5v13.6"/>',
    "pessoa": '<circle cx="12" cy="8" r="3.7"/><path d="M4.5 20c.7-4 3.6-6 7.5-6s6.8 2 7.5 6"/>',
    "projeto": '<path d="M3.5 6.5a1.5 1.5 0 011.5-1.5h4.5l2 2.5H19a1.5 1.5 0 011.5 1.5v8.5a1.5 1.5 0 01-1.5 1.5H5a1.5 1.5 0 01-1.5-1.5z"/>',
    "aprovar": '<path d="M4.5 12.5l5 5L19.5 7"/>',
    "recusar": '<path d="M6 6l12 12M18 6L6 18"/>',
    "refazer": '<path d="M19.5 12a7.5 7.5 0 11-2.3-5.4"/><path d="M19.5 3.5v4.3h-4.3"/>',
    "conexao": '<path d="M9 3.5V8M15 3.5V8M6.5 8h11v3.5a5.5 5.5 0 01-11 0zM12 17v3.5"/>',
    "ajuda": '<circle cx="12" cy="12" r="8.5"/><path d="M9.7 9.5a2.4 2.4 0 114 1.9c-1 .8-1.7 1.2-1.7 2.4"/><path d="M12 16.7v.1"/>',
    "opcoes": '<path d="M5.5 12h.01M12 12h.01M18.5 12h.01" stroke-width="2.8"/>',
    "relogio": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5.2l3.3 2"/>',
    "importar": '<path d="M12 4v9M8.5 9.7L12 13.2l3.5-3.5M4.5 14v4.5a1.5 1.5 0 001.5 1.5h12a1.5 1.5 0 001.5-1.5V14"/>',
    "lixo": '<path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/>',
    "copiar": '<rect x="8.5" y="8.5" width="11" height="11" rx="1.5"/><path d="M15.5 8.5V6A1.5 1.5 0 0014 4.5H6A1.5 1.5 0 004.5 6v8A1.5 1.5 0 006 15.5h2.5"/>',
    "cores": '<path d="M12 3.5c3.5 4.2 5.5 7.1 5.5 10a5.5 5.5 0 01-11 0c0-2.9 2-5.8 5.5-10z"/><path d="M9.3 14a2.8 2.8 0 002.4 2.7"/>',
    "tocar": '<path d="M7.5 5v14l11-7z"/>',
}


@lru_cache(maxsize=256)
def pixmap(name, color=INK, size=18):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
        f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{SHAPES[name]}</svg>'
    )
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, size * 2, size * 2))
    p.end()
    pm.setDevicePixelRatio(2)
    return pm


def icon(name, color=INK, size=18):
    out = QIcon(pixmap(name, color, size))
    out.addPixmap(pixmap(name, "#6d7077", size), QIcon.Mode.Disabled)
    return out

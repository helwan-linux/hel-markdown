"""Self-drawn toolbar icons (no dependency on the system icon theme)."""
from PyQt5.QtCore import QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

ICON_SIZE = QSize(40, 22)


def text_icon(label, color="#2b2f36", bold=False, italic=False, strike=False, size=ICON_SIZE):
    scale = 2
    pm = QPixmap(size.width() * scale, size.height() * scale)
    pm.setDevicePixelRatio(scale)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.TextAntialiasing, True)
    f = QFont()
    f.setPixelSize(13 if len(label) <= 3 else 11)
    f.setBold(bold)
    f.setItalic(italic)
    f.setStrikeOut(strike)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QRectF(0, 0, size.width(), size.height()), Qt.AlignCenter, label)
    p.end()
    return QIcon(pm)

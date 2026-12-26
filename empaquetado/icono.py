"""Dibuja el icono del programa. Uso: python icono.py carpeta_de_salida"""
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

app = QGuiApplication([])
imagen = QImage(256, 256, QImage.Format.Format_ARGB32)
imagen.fill(Qt.GlobalColor.transparent)
p = QPainter(imagen)
p.setRenderHint(QPainter.RenderHint.Antialiasing)
p.setPen(Qt.PenStyle.NoPen)
p.setBrush(QColor("#14315c"))
p.drawRoundedRect(QRectF(8, 8, 240, 240), 44, 44)
p.setPen(QColor("white"))
letra = QFont("Carlito", 1, QFont.Weight.Bold)
letra.setPixelSize(108)
p.setFont(letra)
p.drawText(imagen.rect(), Qt.AlignmentFlag.AlignCenter, "DMM")
p.end()
assert imagen.save(os.path.join(sys.argv[1], "icono.ico"))
imagen.save(os.path.join(sys.argv[1], "icono.png"))

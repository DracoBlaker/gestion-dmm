"""Convierte «logo.png», el logotipo del programa, en el ícono de Windows. Uso: python icono.py carpeta_de_salida"""
import os
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QGuiApplication, QImage

app = QGuiApplication([])
imagen = QImage(str(Path(__file__).with_name("logo.png")))
assert imagen.save(os.path.join(sys.argv[1], "icono.ico"))
imagen.save(os.path.join(sys.argv[1], "icono.png"))

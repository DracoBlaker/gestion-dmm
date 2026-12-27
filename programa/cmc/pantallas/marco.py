"""El marco de las ventanas: su barra toma el color del tema y cada una dice en grande para qué es.

Se aplica solo a todas, así una ventana nueva no tiene que hacer nada especial: basta con su «setWindowTitle».
"""

import ctypes
import sys

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLabel, QMessageBox, QVBoxLayout

from cmc.pantallas.estilo import ASPECTO

# Partes de la ventana que Windows 11 deja pintar. En Windows 10 no hacen nada.
ORILLA, BARRA, LETRAS = 34, 35, 36
PULIR, MOSTRAR, CRECER, PRESIONAR = QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.Resize, QEvent.Type.MouseButtonPress
ATRAS, ADELANTE = Qt.MouseButton.BackButton, Qt.MouseButton.ForwardButton


class _Vestidor(QObject):
    def eventFilter(self, pieza, evento) -> bool:
        clase = evento.type()  # pasa por aquí todo lo que ocurre en el programa: se descarta lo antes posible
        if clase == PULIR and isinstance(pieza, QDialog):
            poner_titulo(pieza)
        elif clase == MOSTRAR and pieza.isWidgetType() and pieza.isWindow():
            pintar(pieza)
        elif clase == CRECER and isinstance(pieza, QDialog) and not evento.spontaneous():
            centrar(pieza, evento.oldSize())
        elif clase == PRESIONAR and evento.button() in (ATRAS, ADELANTE) and pieza.isWidgetType():
            ventana = pieza.window()
            if hasattr(ventana, "con_el_raton") and not QApplication.activeModalWidget():
                ventana.con_el_raton(evento.button() == ATRAS, pieza)
                return True
        return False


def instalar(app: QApplication) -> None:
    app.vestidor = _Vestidor(app)
    app.installEventFilter(app.vestidor)


def poner_titulo(ventana: QDialog) -> None:
    """El nombre de la ventana, en grande y arriba. Una que ya lo dice a su manera lleva la propiedad «conTitulo»."""
    columna = ventana.layout()
    if isinstance(ventana, (QMessageBox, QFileDialog)) or ventana.property("conTitulo") or not isinstance(columna, QVBoxLayout):
        return
    ventana.setProperty("conTitulo", True)
    titulo = QLabel(ventana.windowTitle(), objectName="tituloDeVentana")
    titulo.setWordWrap(True)
    titulo.setIndent(0)
    ventana.windowTitleChanged.connect(titulo.setText)
    columna.insertWidget(0, titulo)


def centrar(ventana: QDialog, antes) -> None:
    """Una ventana que cambia de tamaño por lo que muestra crece hacia todos lados, no solo hacia abajo y a la derecha.

    Cuando es la persona quien la estira, Qt avisa de otra manera y no se llega aquí.
    """
    if not ventana.isVisible() or not ventana.isWindow() or not antes.isValid():
        return
    cabe, marco = ventana.screen().availableGeometry(), ventana.frameGeometry()
    x = marco.x() - (ventana.width() - antes.width()) // 2
    y = marco.y() - (ventana.height() - antes.height()) // 2
    ventana.move(max(cabe.left(), min(x, cabe.right() - marco.width())), max(cabe.top(), min(y, cabe.bottom() - marco.height())))


def pintar(ventana) -> None:
    """La barra de arriba, del color de lo que tiene debajo: deja de verse como una franja blanca."""
    if sys.platform != "win32" or not ventana.windowTitle():  # sin nombre: un menú o un globo
        return
    fondo = ASPECTO.color("fondo")
    # En una ventana con su título en grande, el de la barra sobra: se pinta del mismo color del fondo.
    letras = fondo if ventana.property("conTitulo") else ASPECTO.color("suave")
    for parte, color in ((BARRA, fondo), (LETRAS, letras), (ORILLA, ASPECTO.color("linea"))):
        c = QColor(color)
        numero = ctypes.c_uint32(c.red() | c.green() << 8 | c.blue() << 16)
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(ventana.winId())), parte, ctypes.byref(numero), 4)
        except (OSError, AttributeError):
            return


def repintar() -> None:
    """Cambió el tema."""
    for ventana in QApplication.topLevelWidgets():
        if ventana.isVisible():
            pintar(ventana)

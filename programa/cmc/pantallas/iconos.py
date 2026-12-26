"""Los íconos: dibujos de una sola tinta que toman el color del tema.

Los archivos están en la carpeta «iconos» (son de Lucide, de uso libre; ver LICENCIA.txt).
"""

from functools import lru_cache

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from cmc.pantallas.estilo import AQUI, ASPECTO

TAMANO = 18
# Con qué dibujo empieza cada botón, según su primera palabra. Así se ven igual en todas las pantallas.
POR_PALABRA = {
    "Crear": "agregar", "Agregar": "agregar", "Adjuntar": "agregar", "Registrar": "registrar", "Inscribir": "inscribir", "Guardar": "guardar",
    "Imprimir": "imprimir", "Editar": "editar", "Quitar": "quitar", "Borrar": "quitar", "Anular": "anular", "Reactivar": "reactivar",
    "Abrir": "abrir", "Exportar": "excel", "Teléfonos": "telefono", "Duplicar": "duplicar", "Marcar": "marcar", "Unir": "unir",
    "Buscar": "buscar", "Pegar": "pegar", "Copiar": "copiar", "Preparar": "varita", "Ver": "vista", "Vista": "vista", "Traer": "reactivar",
}


@lru_cache(maxsize=400)
def dibujo(nombre: str, color: str, lado: int, punto: str = "", espacio: int = 0) -> QPixmap:
    """El dibujo en ese color, con «espacio» a su derecha. Con «punto» lleva además un punto de ese otro color en la esquina."""
    escala = 2  # el doble de puntos, para que se vea nítido en pantallas con aumento
    mapa = QPixmap(str(AQUI / "iconos" / f"{nombre}.png")).scaled(
        QSize(lado, lado) * escala, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    pintor = QPainter(mapa)
    pintor.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    pintor.fillRect(mapa.rect(), QColor(color))
    if punto:
        pintor.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(QColor(punto))
        mide = mapa.width() * .45
        pintor.drawEllipse(QRectF(mapa.width() - mide, 0, mide, mide))
    pintor.end()
    if espacio:
        ancho = QPixmap(mapa.width() + espacio * escala, mapa.height())
        ancho.fill(Qt.GlobalColor.transparent)
        pintor = QPainter(ancho)
        pintor.drawPixmap(0, 0, mapa)
        pintor.end()
        mapa = ancho
    mapa.setDevicePixelRatio(escala)
    return mapa


def poner_icono(boton: QPushButton, nombre: str, tono: str = "tinta", elegido: str = "", punto: bool = False) -> None:
    """«tono» es un color del tema; «elegido», el que toma cuando el botón está marcado."""
    boton.setProperty("icono", (nombre, tono, elegido, punto))
    lado = ASPECTO.medida(TAMANO)
    aviso = ASPECTO.color("aviso_borde") if punto else ""
    espacio = 0 if boton.objectName() == "redondo" else 14 if tono.startswith("menu") else 5  # entre el dibujo y su palabra
    icono = QIcon(dibujo(nombre, ASPECTO.color(tono), lado, aviso, espacio))
    icono.addPixmap(dibujo(nombre, ASPECTO.color("apagado"), lado, "", espacio), QIcon.Mode.Disabled)
    if elegido:
        for modo in (QIcon.Mode.Normal, QIcon.Mode.Active):
            icono.addPixmap(dibujo(nombre, ASPECTO.color(elegido), lado, aviso, espacio), modo, QIcon.State.On)
    boton.setIcon(icono)
    boton.setIconSize(QSize(lado + espacio, lado))


TONOS = {"principal": "sobre_accion", "peligro": "rojo", "": "suave"}


def vestir(pieza: QWidget) -> None:
    """Pone su ícono a los botones de esa parte de la pantalla que tienen uno."""
    for boton in pieza.findChildren(QPushButton):
        palabra = boton.text().split(" ", 1)[0].rstrip("…")
        if boton.objectName() in TONOS and palabra in POR_PALABRA and not boton.property("icono"):
            poner_icono(boton, POR_PALABRA[palabra], TONOS[boton.objectName()])


def repintar() -> None:
    """Cambió el tema o el tamaño de la letra: los íconos toman el color nuevo."""
    for pieza in QApplication.allWidgets():
        if isinstance(pieza, QPushButton) and (como := pieza.property("icono")):
            poner_icono(pieza, *como)

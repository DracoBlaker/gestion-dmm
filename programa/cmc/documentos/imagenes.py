"""Prepara las fotos para ponerlas en un documento. El original nunca se modifica."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

PUNTOS_POR_PULGADA = 200  # suficiente para imprimir sin que el Word pese demasiado


@dataclass(frozen=True)
class Imagen:
    contenido: bytes      # JPEG ya reducido
    ancho: float          # pulgadas
    alto: float


def preparar(archivo: Path, ancho_maximo: float, alto_maximo: float) -> Imagen:
    lector = QImageReader(str(archivo))
    lector.setAutoTransform(True)  # respeta el giro con que se tomó la foto
    foto = lector.read()
    if foto.isNull():
        raise ValueError(f"No se pudo leer la foto {Path(archivo).name}.")
    foto = foto.scaled(
        int(ancho_maximo * PUNTOS_POR_PULGADA), int(alto_maximo * PUNTOS_POR_PULGADA),
        Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
    )
    # El JPEG no admite transparencia: se pone un fondo blanco.
    fondo = QImage(foto.size(), QImage.Format.Format_RGB32)
    fondo.fill(Qt.GlobalColor.white)
    pintor = QPainter(fondo)
    pintor.drawImage(0, 0, foto)
    pintor.end()
    memoria = QBuffer()
    memoria.open(QIODevice.OpenModeFlag.WriteOnly)
    fondo.save(memoria, "JPG", 85)
    return Imagen(bytes(memoria.data()), foto.width() / PUNTOS_POR_PULGADA, foto.height() / PUNTOS_POR_PULGADA)


def ver(archivo: Path, lado: int, pagina: int = 0) -> QImage:
    """La imagen o la página de un PDF, reducida para verla en pantalla. Vacía si no se puede leer."""
    if archivo.suffix.lower() == ".pdf":
        return _pagina_de_pdf(archivo, lado, pagina)
    lector = QImageReader(str(archivo))
    lector.setAutoTransform(True)
    mide = lector.size()
    if mide.isValid() and max(mide.width(), mide.height()) > lado:
        lector.setScaledSize(mide.scaled(QSize(lado, lado), Qt.AspectRatioMode.KeepAspectRatio))
    return lector.read()


def paginas_de(archivo: Path) -> int:
    """Cuántas hojas tiene. Una foto es siempre una."""
    if archivo.suffix.lower() != ".pdf":
        return 1
    import pypdfium2

    try:
        with pypdfium2.PdfDocument(archivo) as documento:
            return len(documento)
    except (pypdfium2.PdfiumError, OSError):
        return 0


def _pagina_de_pdf(archivo: Path, lado: int, pagina: int) -> QImage:
    import pypdfium2

    try:
        with pypdfium2.PdfDocument(archivo) as documento:
            hoja = documento[pagina]
            mapa = hoja.render(scale=lado / max(hoja.get_size()), rev_byteorder=True, force_bitmap_format=4)
            return QImage(mapa.buffer, mapa.width, mapa.height, mapa.stride, QImage.Format.Format_RGBX8888).copy()
    except (pypdfium2.PdfiumError, OSError, IndexError):
        return QImage()

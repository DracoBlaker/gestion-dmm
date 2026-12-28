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


def preparar(archivo: Path, ancho_maximo: float, alto_maximo: float, pagina: int = 0) -> Imagen:
    """Una foto, o una página de un PDF, reducida para que quepa en esas pulgadas."""
    return _como_jpg(_leer(archivo, max(ancho_maximo, alto_maximo), pagina), archivo, ancho_maximo, alto_maximo)


def preparar_hojas(archivo: Path, ancho_maximo: float, alto_maximo: float, alto_si_es_vertical: float | None = None) -> list[Imagen]:
    """Una foto o todas las páginas de un PDF, sin sus orillas blancas. Las hojas verticales pueden tener otro alto."""
    hojas = []
    for n in range(max(1, paginas_de(archivo))):
        # Se lee con más detalle del que se imprime, porque al quitarle las orillas la planilla se agranda.
        hoja = sin_orillas(_leer(archivo, max(ancho_maximo, alto_maximo) * 1.6, n))
        alto = alto_si_es_vertical if alto_si_es_vertical and hoja.height() > hoja.width() else alto_maximo
        hojas.append(_como_jpg(hoja, archivo, ancho_maximo, alto))
    return hojas


def sin_orillas(hoja: QImage) -> QImage:
    """Quita el papel en blanco que rodea lo escrito. Si no hay orillas claras, por ejemplo en una foto, la deja igual."""
    if hoja.isNull():
        return hoja
    fondo = QImage(hoja.size(), QImage.Format.Format_RGB32)     # lo transparente se toma como papel
    fondo.fill(Qt.GlobalColor.white)
    pintor = QPainter(fondo)
    pintor.drawImage(0, 0, hoja)
    pintor.end()
    chica = fondo.scaled(800, 800, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    gris = chica.convertToFormat(QImage.Format.Format_Grayscale8)
    ancho, alto, paso = gris.width(), gris.height(), gris.bytesPerLine()
    # 1 donde hay tinta y 0 donde hay papel. Un punto suelto, como el polvo del escáner, no cuenta.
    puntos = bytes(gris.constBits()).translate(bytes(1 if n < 205 else 0 for n in range(256)))
    filas = [y for y in range(alto) if puntos[y * paso:y * paso + ancho].count(1) > 3]
    columnas = [x for x in range(ancho) if puntos[x::paso].count(1) > 3]
    if not filas or not columnas:
        return hoja
    borde, escala = 8, hoja.width() / ancho
    x, y = max(0, columnas[0] - borde), max(0, filas[0] - borde)
    hasta_x, hasta_y = min(ancho, columnas[-1] + 1 + borde), min(alto, filas[-1] + 1 + borde)
    if (hasta_x - x) * (hasta_y - y) < ancho * alto * .08:      # quedaría casi nada: mejor la hoja completa
        return hoja
    return hoja.copy(int(x * escala), int(y * escala), int((hasta_x - x) * escala), int((hasta_y - y) * escala))


def _leer(archivo: Path, pulgadas: float, pagina: int) -> QImage:
    if archivo.suffix.lower() == ".pdf":
        return _pagina_de_pdf(archivo, int(pulgadas * PUNTOS_POR_PULGADA), pagina)
    lector = QImageReader(str(archivo))
    lector.setAutoTransform(True)  # respeta el giro con que se tomó la foto
    return lector.read()


def _como_jpg(foto: QImage, archivo: Path, ancho_maximo: float, alto_maximo: float) -> Imagen:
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

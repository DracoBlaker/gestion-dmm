"""El logotipo de la oficina, que se ve en el menú y en Inicio. Se elige en Ajustes."""

from pathlib import Path

from PySide6.QtGui import QPixmap

from cmc import rutas
from cmc.datos import archivos, consultas
from cmc.documentos.imagenes import ver

CLAVE = "logotipo"


def leer(base) -> QPixmap | None:
    """None si no se ha elegido o si el archivo ya no está."""
    ruta = consultas.leer_configuracion(base, CLAVE)
    imagen = ver(rutas.carpeta_de_datos() / ruta, 400) if ruta else None
    return QPixmap.fromImage(imagen) if imagen and not imagen.isNull() else None


def elegir(base, original: Path) -> bool:
    """Lo copia al sistema. False si ese archivo no es una imagen."""
    if original.suffix.lower() == ".pdf" or ver(original, 60).isNull():
        return False
    consultas.guardar_configuracion(base, CLAVE, archivos.agregar(base, original).ruta)
    return True


def quitar(base) -> None:
    consultas.guardar_configuracion(base, CLAVE, "")

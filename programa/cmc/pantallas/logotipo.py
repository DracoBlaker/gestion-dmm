"""El logotipo de la oficina, que se ve en el menú y en Inicio. Se elige en Ajustes."""

from pathlib import Path

from PySide6.QtGui import QPixmap

from cmc import rutas
from cmc.datos import archivos, consultas
from cmc.documentos.imagenes import ver
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.temas import TEMAS

CLAVE = "logotipo"
IMAGENES = Path(__file__).parents[2] / "imagenes"
# Lo que se guarda y su nombre. Sin nada guardado, el emblema de la Municipalidad, sin su texto. Cualquier otro valor es una imagen propia.
MUNICIPAL, COMPLETO, NINGUNO = "", "completo", "ninguno"
OPCIONES = {MUNICIPAL: "Emblema de la Municipalidad de Esquipulas", COMPLETO: "Emblema con el nombre de la Municipalidad", NINGUNO: "Solo el del programa"}


def elegido(base) -> str:
    return consultas.leer_configuracion(base, CLAVE)


def leer(base) -> QPixmap | None:
    """El que se ve en Inicio. None si se eligió no poner ninguno o si el archivo ya no está."""
    cual = elegido(base)
    if cual == COMPLETO:  # sus letras son azules: sobre un fondo oscuro van en blanco
        return _abrir(IMAGENES / ("municipalidad_blanco.png" if TEMAS[ASPECTO.tema].oscuro else "municipalidad.png"))
    if cual == MUNICIPAL:
        return _abrir(IMAGENES / "municipalidad_emblema.png")
    return None if cual == NINGUNO else _abrir(rutas.carpeta_de_datos() / cual)


def para_el_menu(base) -> QPixmap | None:
    """En el menú solo cabe algo cuadrado: del municipal va el emblema."""
    return _abrir(IMAGENES / "municipalidad_emblema.png") if elegido(base) in (MUNICIPAL, COMPLETO) else leer(base)


def _abrir(archivo: Path) -> QPixmap | None:
    imagen = ver(archivo, 400)
    return None if imagen.isNull() else QPixmap.fromImage(imagen)


def poner(base, cual: str) -> None:
    consultas.guardar_configuracion(base, CLAVE, cual)


def elegir(base, original: Path) -> bool:
    """Copia al sistema una imagen propia y la usa. False si ese archivo no es una imagen."""
    if original.suffix.lower() == ".pdf" or ver(original, 60).isNull():
        return False
    poner(base, archivos.agregar(base, original).ruta)
    return True

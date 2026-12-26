"""Guarda fotos y escaneos dentro de la carpeta de datos.

El nombre del archivo es la huella de su contenido. Si la misma foto se agrega dos
veces, se guarda una sola. Así el informe la encuentra aunque el original se mueva.
"""

import hashlib
import shutil
from pathlib import Path

from cmc import rutas
from cmc.datos.base import BaseDeDatos, ahora
from cmc.datos.consultas import ImagenGuardada


def huella_de(archivo: Path) -> str:
    with open(archivo, "rb") as abierto:
        return hashlib.file_digest(abierto, "sha256").hexdigest()


def agregar(base: BaseDeDatos, original: Path) -> ImagenGuardada:
    """Copia el archivo al sistema. El original no se toca."""
    huella = huella_de(original)
    destino = rutas.carpeta_de_archivos() / huella[:2] / f"{huella}{original.suffix.lower()}"
    guardado = base.fila("SELECT nombre, ruta FROM archivo WHERE huella = ?", (huella,))
    if guardado:
        destino = rutas.carpeta_de_datos() / guardado["ruta"]
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        provisional = destino.with_name(destino.name + ".parcial")
        shutil.copyfile(original, provisional)
        provisional.replace(destino)
    ruta = destino.relative_to(rutas.carpeta_de_datos()).as_posix()
    if not guardado:
        base.ejecutar("INSERT INTO archivo VALUES (?, ?, ?, ?)", (huella, original.name, ruta, ahora()))
    return ImagenGuardada(huella, original.name, ruta)


def ubicacion(imagen: ImagenGuardada) -> Path:
    return rutas.carpeta_de_datos() / imagen.ruta

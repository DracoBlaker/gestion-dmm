"""Dónde se guarda cada cosa en el equipo.

El programa y los datos viven en carpetas distintas. Así, instalar una versión
nueva cambia el programa y nunca toca los datos.
"""

import hashlib
import os
import sys
from pathlib import Path

CARPETA, CARPETA_ANTERIOR = "Gestión DMM", "Sistema CMC"  # hasta la 0.7.0 se llamaba como la segunda
# Huellas de las plantillas de versiones anteriores, tal como venían. Si están así, se actualizan.
PLANTILLAS_ANTERIORES = {
    "c1b120a8ec519ad6268f087474d5922d79ddb52fde6deef175dd9ba910461a99",  # informe.docx de la 0.10.0 a la 0.14.0, con los textos del CMC fijos
    "a5a2d61b54cebf2d02511418de4fe9740af2e305afb8fd2f18d156eefafec98e",  # informe.docx de la 0.9.0, con la supervisión de otra oficina
    "6a8e55a3b7e91c4544c3f8c47587796d81a07de36dc7816d64adf7da1027d24e",  # informe.docx hasta la 0.8.0, sin actividades
}


def carpeta_del_programa() -> Path:
    """Carpeta donde están el código y las plantillas originales."""
    return Path(__file__).resolve().parent.parent


def carpeta_de_datos() -> Path:
    """Carpeta con la base, los documentos y los registros.

    En Windows es %LOCALAPPDATA%\\Gestión DMM\\Datos. Esa carpeta es privada de la
    cuenta de Windows y OneDrive no la sincroniza, lo que podría dañar la base.
    La variable CMC_DATOS permite usar otra carpeta en las pruebas.
    """
    if os.environ.get("CMC_DATOS"):
        return Path(os.environ["CMC_DATOS"])
    if sys.platform == "win32":
        return _carpeta_en(Path(os.environ["LOCALAPPDATA"])) / "Datos"
    return Path.home() / ".local" / "share" / "sistema-cmc"


def _carpeta_en(lugar: Path) -> Path:
    """La carpeta del sistema. Si la anterior no se pudo cambiar de nombre, se sigue usando esa."""
    nueva, anterior = lugar / CARPETA, lugar / CARPETA_ANTERIOR
    return anterior if (anterior / "Datos").is_dir() and not (nueva / "Datos").is_dir() else nueva


def cambiar_nombre_de_carpeta(lugar: Path | None = None) -> None:
    """Pasa los datos de «Sistema CMC» a «Gestión DMM», una sola vez.

    No copia ni borra nada: solo cambia el nombre de la carpeta. Si un documento abierto lo
    impide, los datos quedan donde estaban y se intenta de nuevo la próxima vez.
    """
    if lugar is None:
        if os.environ.get("CMC_DATOS") or sys.platform != "win32":
            return
        lugar = Path(os.environ["LOCALAPPDATA"])
    if _carpeta_en(lugar).name == CARPETA_ANTERIOR:
        try:
            (lugar / CARPETA_ANTERIOR).rename(lugar / CARPETA)
        except OSError:
            pass


def archivo_de_base() -> Path:
    return carpeta_de_datos() / "cmc.db"


def archivo_de_errores() -> Path:
    return carpeta_de_datos() / "registros" / "errores.txt"


def carpeta_de_documentos() -> Path:
    return carpeta_de_datos() / "documentos"


def carpeta_de_exportados() -> Path:
    """Listas, teléfonos y demás archivos que se sacan del sistema: Documentos\\Gestión DMM\\Exportados."""
    return _en_documentos("Exportados")


def carpeta_de_trabajo() -> Path:
    """Donde la persona pone sus propios archivos: Documentos\\Gestión DMM\\Documentos de trabajo."""
    return _en_documentos("Documentos de trabajo")


def _en_documentos(nombre: str) -> Path:
    if os.environ.get("CMC_DATOS"):  # en las pruebas, junto a los datos
        return carpeta_de_datos().parent / nombre
    from PySide6.QtCore import QStandardPaths

    documentos = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return Path(documentos) / CARPETA / nombre


def carpeta_de_plantillas() -> Path:
    """Plantillas que usa el programa. Se pueden sustituir sin tocar el código."""
    return carpeta_de_datos() / "plantillas"


def carpeta_de_archivos() -> Path:
    """Fotos y escaneos, cada uno guardado una sola vez."""
    return carpeta_de_datos() / "archivos"


def carpeta_de_respaldos() -> Path:
    """Respaldos automáticos. Están fuera de los datos, para que un daño no alcance a los dos."""
    return carpeta_de_datos().parent / "Respaldos"


def candado() -> Path:
    """Está junto a la carpeta de datos y no adentro, para poder cambiarla al restaurar."""
    datos = carpeta_de_datos()
    datos.parent.mkdir(parents=True, exist_ok=True)
    return datos.with_name(f"{datos.name}.en-uso")


def archivo_de_equipo() -> Path:
    """Código de este equipo. Está fuera de los datos, para notar si se trajeron de otro."""
    datos = carpeta_de_datos()
    return datos.with_name(f"{datos.name}.equipo")


def preparar_carpetas() -> None:
    """Crea las carpetas que falten y copia las plantillas la primera vez."""
    for carpeta in (carpeta_de_documentos(), carpeta_de_archivos(), carpeta_de_plantillas(), archivo_de_errores().parent):
        carpeta.mkdir(parents=True, exist_ok=True)
    for original in (carpeta_del_programa() / "plantillas").iterdir():
        destino = carpeta_de_plantillas() / original.name
        # Nunca se pisa una plantilla que la persona haya cambiado; solo la que venía con otra versión.
        if not destino.exists() or hashlib.sha256(destino.read_bytes()).hexdigest() in PLANTILLAS_ANTERIORES:
            destino.write_bytes(original.read_bytes())


def esta_en_onedrive(carpeta: Path) -> bool:
    """Indica si una carpeta está dentro de OneDrive."""
    return any("onedrive" in parte.lower() for parte in carpeta.parts)

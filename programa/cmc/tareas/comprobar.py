"""Revisa si el equipo tiene lo necesario. El resultado se puede copiar y enviar."""

import platform
import shutil
import sys
from dataclasses import dataclass

from cmc import VERSION, rutas
from cmc.datos.base import BaseDeDatos
from cmc.documentos import pdf


@dataclass(frozen=True)
class Punto:
    nombre: str
    bien: bool
    detalle: str


def comprobar_equipo(base: BaseDeDatos) -> list[Punto]:
    datos = rutas.carpeta_de_datos()
    libre = shutil.disk_usage(datos).free / 1024**3
    plantillas = [a.name for a in rutas.carpeta_de_plantillas().iterdir()]
    faltan = [p for p in ("planilla.xlsx", "planilla_actividad.xlsx", "informe.docx") if p not in plantillas]
    en_onedrive = rutas.esta_en_onedrive(datos)
    return [
        Punto("Versión del sistema", True, VERSION),
        Punto("Windows", True, _sistema()),
        _abre_con("Excel", ".xlsx"),
        _abre_con("Word", ".docx"),
        _pdf(),
        Punto("Base de datos", base.esta_sana(), "En buen estado" if base.esta_sana() else "Está dañada. Restaure el respaldo más reciente"),
        Punto("Plantillas", not faltan, "Completas" if not faltan else "No se encuentra: " + ", ".join(faltan)),
        Punto("Espacio libre", libre > 2, f"{libre:.0f} GB"),
        Punto("Carpeta fuera de OneDrive", not en_onedrive,
              "Sí" if not en_onedrive else "La carpeta de datos está dentro de OneDrive y la base podría dañarse"),
    ]


def _sistema() -> str:
    if sys.platform != "win32":
        return platform.platform(terse=True)
    # Windows 11 se presenta como «10»; se distingue por su número de compilación.
    compilacion = sys.getwindowsversion().build
    return f"Windows {11 if compilacion >= 22000 else 10}, compilación {compilacion}"


def _abre_con(clase: str, terminacion: str) -> Punto:
    """El programa con el que este equipo abre esos archivos, sea de Microsoft o de otra empresa."""
    nombre = f"Archivos de {clase}"
    if sys.platform != "win32":
        return Punto(nombre, True, "Solo se revisa en Windows")
    archivo, programa = _asociado(terminacion, 2), _asociado(terminacion, 4)
    if not programa or "openwith" in archivo.lower():  # «OpenWith» es la ventana que pregunta con qué abrirlo
        return Punto(nombre, False, f"Ningún programa los abre. Instale Microsoft {clase} o LibreOffice, que es gratuito")
    return Punto(nombre, True, f"Se abren con {programa}")


def _asociado(terminacion: str, dato: int) -> str:
    """Lo que Windows tiene anotado para esa clase de archivo: 2 es la ruta del programa y 4, su nombre."""
    import ctypes

    espacio, largo = ctypes.create_unicode_buffer(1024), ctypes.c_ulong(1024)
    falla = ctypes.windll.shlwapi.AssocQueryStringW(0, dato, terminacion, "open", espacio, ctypes.byref(largo))
    return "" if falla else espacio.value


def _pdf() -> Punto:
    """Para imprimir y crear PDF, el sistema le pide el trabajo a Office o a LibreOffice."""
    nombre = "Crear PDF e imprimir"
    office = [p for p in ("Word", "Excel") if pdf.hay_office(p)]
    if len(office) == 2:
        return Punto(nombre, True, "Con Microsoft Office")
    if pdf.libreoffice():
        return Punto(nombre, True, "Con LibreOffice" + (f" y Microsoft {office[0]}" if office else ""))
    return Punto(nombre, False, "No se encontró Office ni LibreOffice. Los documentos se crean igual; para imprimirlos, "
                                "ábralos con el programa que tenga el equipo")

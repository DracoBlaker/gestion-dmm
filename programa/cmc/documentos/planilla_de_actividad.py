"""Llena la planilla de asistencia de una actividad desde su plantilla de Excel.

Es la hoja que usa la muni en eventos y talleres: 15 líneas, con marcas para la edad, el sexo
y la etnia. Si hay más personas se agregan hojas iguales, con el mismo encabezado y la
numeración seguida.
"""

from dataclasses import dataclass
from pathlib import Path

from cmc.documentos.paquete import Paquete
from cmc.documentos.planilla import X, Estilos, Hoja, copiar_hoja, dejar_solo_la_hoja, nombre_de_hoja, numerar

PRIMERA_FILA, LINEAS = 7, 15
# Columna que se marca con una X.
SEXO = {"F": "I", "M": "J"}  # en la planilla, «M» es mujer y «H» es hombre
ETNIA = {"Ladino": "K", "No indígena": "K", "Maya": "L", "Garífuna": "M", "Xinca": "N"}
OTRA_ETNIA = "O"


@dataclass(frozen=True)
class Asistente:
    nombre: str
    documento: str
    nacionalidad: str
    edad: int | None
    sexo: str | None
    etnia: str
    comunidad_linguistica: int | None


@dataclass(frozen=True)
class DatosDeActividad:
    actividad: str
    grupo_meta: str
    responsables: str
    fecha: str
    asistentes: list[Asistente]
    lineas: int      # cuántas se necesitan; se completan hojas enteras
    hoja: str        # nombre de la pestaña


def columna_de_edad(edad: int) -> str:
    return "E" if edad <= 12 else "F" if edad <= 30 else "G" if edad <= 60 else "H"


def llenar_planilla_de_actividad(plantilla: Path, destino: Path, *fechas: DatosDeActividad) -> int:
    """Crea el Excel con las hojas de una o varias fechas y devuelve cuántas tiene."""
    paquete = Paquete(plantilla)
    modelo = dejar_solo_la_hoja(paquete, "Planilla")
    usados: set[str] = set()
    hojas = []  # (parte, datos, número de hoja, total de hojas de esa fecha)
    # Primero se hacen todas las copias, mientras la hoja de la plantilla está limpia.
    for posicion, datos in enumerate(fechas):
        total = max(1, -(-max(datos.lineas, len(datos.asistentes)) // LINEAS))
        nombre = nombre_de_hoja(datos.hoja, usados)
        for numero in range(total):
            pestana = nombre if not numero else f"{nombre} ({numero + 1})"
            if hojas:
                parte = copiar_hoja(paquete, modelo, f"{posicion}x{numero}", pestana, con_dibujo=True)
            else:
                parte = modelo
                libro = paquete.leer("xl/workbook.xml")
                libro.find(f"{{{X}}}sheets")[0].set("name", pestana)
                paquete.escribir("xl/workbook.xml", libro)
            hojas.append((parte, datos, numero, total))
    for parte, datos, numero, total in hojas:
        _llenar(paquete, parte, datos, numero, total)
    paquete.guardar(destino)
    return len(hojas)


def _llenar(paquete: Paquete, parte: str, datos: DatosDeActividad, numero: int, total: int) -> None:
    raiz, estilos = paquete.leer(parte), Estilos(paquete)
    hoja = Hoja(raiz, estilos)
    # Cada dato va después de su título, sobre la misma línea.
    for celda, titulo, valor in (("A2", "Actividad:", datos.actividad), ("A3", "Grupo meta:", datos.grupo_meta),
                                 ("A4", "Responsables:", datos.responsables), ("P4", "Fecha:", datos.fecha)):
        hoja.poner(celda, f"{titulo} {valor}".strip(), "ajustado")
    for posicion in range(LINEAS):
        fila, orden = PRIMERA_FILA + posicion, numero * LINEAS + posicion
        hoja.poner(f"A{fila}", orden + 1)
        if orden >= len(datos.asistentes):
            continue
        quien = datos.asistentes[orden]
        hoja.poner(f"B{fila}", quien.nombre, "ajustado")
        hoja.poner(f"C{fila}", quien.documento, "ajustado")
        hoja.poner(f"D{fila}", quien.nacionalidad, "ajustado")
        marcas = [columna_de_edad(quien.edad) if quien.edad is not None else None, SEXO.get(quien.sexo),
                  ETNIA.get(quien.etnia, OTRA_ETNIA) if quien.etnia else None]
        for columna in filter(None, marcas):
            hoja.poner(f"{columna}{fila}", "X", "centrado")
        hoja.poner(f"P{fila}", quien.comunidad_linguistica, "centrado")
    numerar(raiz, "", numero + 1, total)
    paquete.escribir(parte, raiz)
    estilos.guardar()

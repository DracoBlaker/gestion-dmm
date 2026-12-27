"""Requisitos de un programa: edades, datos que debe tener la ficha y valores habituales."""

import json
from dataclasses import asdict, dataclass, fields
from datetime import date
from enum import Enum

from cmc.reglas.calendario import MESES

# Datos que un programa puede pedir. No impiden inscribir: se marca lo que falta.
DATOS = {
    "documento": "Documento de identidad", "nacimiento": "Fecha de nacimiento", "telefono": "Teléfono",
    "contacto": "Encargado u otro contacto", "municipio": "Municipio donde vive",
}


@dataclass(frozen=True)
class Parametros:
    edad_minima: int | None = None
    edad_maxima: int | None = None
    # El margen lo decide cada programa. Computación usa 14 años, marzo y noviembre: quien los
    # cumple hasta marzo entra sin aviso; de abril a octubre entra, pero queda marcado; desde
    # noviembre ya no se puede asignar.
    mes_sin_aviso: int = 1
    mes_limite: int = 13              # 13 = todo el año
    datos: tuple[str, ...] = ()
    cupo: int | None = None           # vacío = sin límite
    cupo_minimo: int | None = None    # personas para poder abrir un grupo
    lugar: str = ""
    requisitos: str = ""              # otros, escritos con palabras
    ficha: str = "sencilla"           # o «detallada»: cuántos datos muestra la ficha de una persona
    curso_por_grado: bool = False     # si se dice qué curso corresponde (TAC, Inicial o Intermedio) según lo que estudia

    def como_texto(self) -> str:
        return json.dumps({c: v for c, v in asdict(self).items() if v not in (None, "", (), False)}, ensure_ascii=False)

    @staticmethod
    def de_texto(texto: str | None) -> "Parametros":
        guardados = json.loads(texto or "{}")
        conocidos = {f.name for f in fields(Parametros)}  # uno más nuevo no debe impedir abrir
        return Parametros(**{c: tuple(v) if c == "datos" else v for c, v in guardados.items() if c in conocidos})


class Edad(Enum):
    BIEN = "bien"
    AVISO = "aviso"      # se puede inscribir, pero queda marcada
    NO = "no"            # no se puede asignar


def revisar_edad(p: Parametros, nacimiento: date | None, anio: int) -> tuple[Edad, str]:
    """Si la persona puede estar en el programa ese año y la razón, para mostrarla."""
    if p.edad_minima is None and p.edad_maxima is None:
        return Edad.BIEN, ""
    if nacimiento is None:
        return Edad.AVISO, "Falta la fecha de nacimiento"
    if p.edad_minima is not None:
        cumple = (nacimiento.year + p.edad_minima, nacimiento.month)
        detalle = f"Cumple {p.edad_minima} años en {MESES[nacimiento.month - 1]} de {cumple[0]}"
        if cumple >= (anio, p.mes_limite):
            return Edad.NO, detalle
        if cumple > (anio, p.mes_sin_aviso):
            return Edad.AVISO, detalle
    if p.edad_maxima is not None and anio - nacimiento.year - 1 > p.edad_maxima:
        return Edad.AVISO, f"Tiene más de {p.edad_maxima} años"
    return Edad.BIEN, ""


def explicar_edades(p: Parametros) -> str:
    """La regla con palabras, para comprobar que se escribió lo que se quería."""
    partes = []
    if p.edad_minima is not None:
        partes.append(f"Quien cumple {p.edad_minima} años hasta {MESES[p.mes_sin_aviso - 1]} del año del curso se inscribe "
                      "sin advertencia.")
        if p.mes_limite == 13:
            partes.append("Quien los cumple después, en ese mismo año, se puede inscribir y queda señalado. "
                          "Quien los cumple al año siguiente no se puede inscribir.")
        else:
            limite = MESES[p.mes_limite - 1]
            partes.append(f"Quien los cumple después, pero antes de {limite}, se puede inscribir y queda señalado. "
                          f"Quien los cumple en {limite} o más tarde no se puede inscribir.")
    if p.edad_maxima is not None:
        partes.append(f"Quien tiene más de {p.edad_maxima} años se puede inscribir y queda señalado.")
    return " ".join(partes) or "Sin límites de edad: se admite a cualquier persona."


def datos_que_faltan(p: Parametros, hay: dict[str, bool]) -> list[str]:
    return [DATOS[clave] for clave in p.datos if clave in DATOS and not hay.get(clave)]

"""Los feriados de Guatemala, calculados para cualquier año. Solo se proponen: nada impide trabajar en ellos.

Son los del artículo 127 del Código de Trabajo y los de los empleados públicos. El del 30 de junio pasa a un lunes
(Decreto 19-2018); los del 1 de mayo y el 20 de octubre ya no, por una sentencia de la Corte de Constitucionalidad.
"""

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Feriado:
    clave: str
    dia: date
    nombre: str


# Clave: mes, día y nombre. Los que cambian de fecha cada año se calculan abajo.
FIJOS = {
    "anio_nuevo": (1, 1, "Año Nuevo"),
    "esquipulas": (1, 15, "Feria de Esquipulas, Cristo Negro"),
    "trabajo": (5, 1, "Día del Trabajo"),
    "madre": (5, 10, "Día de la Madre (solo para madres trabajadoras)"),
    "independencia": (9, 15, "Día de la Independencia"),
    "revolucion": (10, 20, "Día de la Revolución"),
    "santos": (11, 1, "Día de Todos los Santos"),
    "nochebuena": (12, 24, "Nochebuena (medio día)"),
    "navidad": (12, 25, "Navidad"),
    "fin_de_anio": (12, 31, "Fin de año (medio día)"),
}
SANTOS = {"miercoles_santo": (-4, "Miércoles Santo (medio día)"), "jueves_santo": (-3, "Jueves Santo"),
          "viernes_santo": (-2, "Viernes Santo"), "sabado_santo": (-1, "Sábado Santo")}
NOMBRES = {clave: nombre for clave, (_, _, nombre) in FIJOS.items()} | {c: n for c, (_, n) in SANTOS.items()} | {"ejercito": "Día del Ejército"}


def de(anio: int) -> list[Feriado]:
    """Todos los de ese año, por fecha."""
    pascua = domingo_de_pascua(anio)
    lista = [Feriado(clave, date(anio, mes, dia), nombre) for clave, (mes, dia, nombre) in FIJOS.items()]
    lista += [Feriado(clave, pascua + timedelta(days=dias), nombre) for clave, (dias, nombre) in SANTOS.items()]
    original = date(anio, 6, 30)
    gozado = al_lunes(original)
    lista.append(Feriado("ejercito", gozado, NOMBRES["ejercito"] + ("" if gozado == original else " (se traslada del 30 de junio)")))
    return sorted(lista, key=lambda f: f.dia)


def al_lunes(dia: date) -> date:
    """De martes o miércoles pasa al lunes anterior; de jueves a domingo, al lunes siguiente."""
    n = dia.weekday()
    return dia - timedelta(days=n) if n < 3 else dia + timedelta(days=7 - n)


def domingo_de_pascua(anio: int) -> date:
    """Con el cálculo del calendario gregoriano (Meeus, Jones y Butcher)."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    j = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * j) // 451
    suma = h + j - 7 * m + 114
    return date(anio, suma // 31, suma % 31 + 1)

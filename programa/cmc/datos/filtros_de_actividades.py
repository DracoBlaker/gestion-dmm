"""Los filtros de la lista de actividades. Se juntan como los de personas: ver «filtros.py».

Aquí las opciones salen de las mismas actividades de la lista, así solo se ofrece lo que hay.
"""

from cmc.datos.actividades import EnLista
from cmc.datos.consultas import para_ordenar
from cmc.datos.filtros import ClaseDeFiltro
from cmc.reglas.calendario import MESES

SIN_DATO = ""


def _de_cada_una(valores, sin_dato: str):
    """Lo que tienen las actividades en ese dato, en orden alfabético, y al final las que no lo tienen."""
    def opciones(todas: list[EnLista]) -> list:
        hay = sorted({v for a in todas for v in valores(a)}, key=para_ordenar)
        return [(v, v) for v in hay] + ([(sin_dato, SIN_DATO)] if any(not valores(a) for a in todas) else [])

    return opciones


def _tiene(valores):
    return lambda a, elegido, _hoy: elegido in valores(a) if elegido else not valores(a)


def _anios(todas) -> list:
    return [(str(n), n) for n in sorted({anio for a in todas for anio, _ in a.meses}, reverse=True)]


def _meses(todas) -> list:
    return [(MESES[n - 1].capitalize(), n) for n in sorted({mes for a in todas for _, mes in a.meses})]


# «True» y «False» son de antes de que hubiera planificadas: así sirven los filtros que ya estaban guardados.
ESTADOS = (("Completas", True), ("Incompletas", False), ("Planificadas", "planificada"), ("Por confirmar", "por confirmar"))


def _del_estado(a: EnLista, elegido, _hoy) -> bool:
    if a.planificada:
        return a.estado.lower() == elegido
    return elegido == (not a.faltan)


FILTROS = {
    "anio": ClaseDeFiltro("Año", _anios, lambda a, v, _: any(anio == v for anio, _ in a.meses), siempre=True),
    "mes": ClaseDeFiltro("Mes", _meses, lambda a, v, _: any(mes == v for _, mes in a.meses), siempre=True),
    "lugar": ClaseDeFiltro("Lugar", _de_cada_una(lambda a: a.sitios, "Sin lugar"), _tiene(lambda a: a.sitios), siempre=True),
    "publico": ClaseDeFiltro("Tipo de público", _de_cada_una(lambda a: a.publicos, "Sin desglose"), _tiene(lambda a: a.publicos), siempre=True),
    "etiqueta": ClaseDeFiltro("Etiqueta", _de_cada_una(lambda a: a.etiquetas, "Sin etiqueta"), _tiene(lambda a: a.etiquetas), siempre=True),
    "tipo": ClaseDeFiltro("Tipo de actividad", _de_cada_una(lambda a: (a.tipo,) if a.tipo else (), "Sin tipo"),
                          _tiene(lambda a: (a.tipo,) if a.tipo else ())),
    "estado": ClaseDeFiltro("Estado", lambda _: list(ESTADOS), _del_estado, siempre=True),
    "programa": ClaseDeFiltro("Proyecto u oficina", _de_cada_una(lambda a: (a.programa,) if a.programa else (), "Sin proyecto"),
                              _tiene(lambda a: (a.programa,) if a.programa else ()), siempre=True),
}


def aplicar(todas: list[EnLista], elegidos: dict[str, list]) -> list[EnLista]:
    """Dentro de un filtro basta con cumplir una opción; si hay varios filtros, se cumplen todos.

    Con año y mes elegidos, debe ser ese mes de ese año, y no uno de cada uno.
    """
    anios, meses = elegidos.get("anio"), elegidos.get("mes")
    return [a for a in todas
            if all(any(FILTROS[c].cumple(a, v, None) for v in valores) for c, valores in elegidos.items() if valores)
            and (not (anios and meses) or any(anio in anios and mes in meses for anio, mes in a.meses))]

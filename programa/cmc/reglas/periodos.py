"""Períodos de trabajo: un mes, un bimestre, un trimestre… o cualquier rango de fechas."""

from dataclasses import dataclass
from datetime import date, timedelta

from cmc.reglas.calendario import MESES, primer_dia, ultimo_dia

# Cuántos meses tiene cada uno. «fechas» es un rango que se elige día por día.
TIPOS = {"mes": 1, "bimestre": 2, "trimestre": 3, "cuatrimestre": 4, "semestre": 6, "año": 12}
SEMANA, FECHAS = "semana", "fechas"
ORDINALES = ("Primer", "Segundo", "Tercer", "Cuarto", "Quinto", "Sexto")


@dataclass(frozen=True)
class Periodo:
    desde: date
    hasta: date

    @property
    def nombre(self) -> str:
        """«enero de 2027», «enero a marzo de 2027», «2027» o «del 05/01/2027 al 20/01/2027»."""
        d, h = self.desde, self.hasta
        if d != primer_dia(d.year, d.month) or h != ultimo_dia(h.year, h.month):
            return f"{d:%d/%m/%Y}" if d == h else f"del {d:%d/%m/%Y} al {h:%d/%m/%Y}"
        if (d.month, h.month) == (1, 12) and d.year == h.year:
            return f"año {d.year}"
        if (d.year, d.month) == (h.year, h.month):
            return f"{MESES[d.month - 1]} de {d.year}"
        if d.year == h.year:
            return f"{MESES[d.month - 1]} a {MESES[h.month - 1]} de {d.year}"
        return f"{MESES[d.month - 1]} de {d.year} a {MESES[h.month - 1]} de {h.year}"

    @property
    def meses(self) -> list[tuple[int, int]]:
        """Año y mes de todos los que toca."""
        primero, ultimo = (x.year * 12 + x.month - 1 for x in (self.desde, self.hasta))
        return [(n // 12, n % 12 + 1) for n in range(primero, ultimo + 1)]

    @property
    def es_un_mes(self) -> bool:
        return len(self.meses) == 1 and self == del_mes(*self.meses[0])

    def tiene(self, dia: date) -> bool:
        return self.desde <= dia <= self.hasta


def del_mes(anio: int, mes: int) -> Periodo:
    return Periodo(primer_dia(anio, mes), ultimo_dia(anio, mes))


def del_anio(tipo: str, anio: int) -> list[tuple[str, Periodo]]:
    """Todos los de ese tipo en un año, con el nombre con que se eligen."""
    largo = TIPOS[tipo]
    lista = []
    for numero in range(12 // largo):
        uno = Periodo(primer_dia(anio, numero * largo + 1), ultimo_dia(anio, (numero + 1) * largo))
        meses = [MESES[m - 1] for _, m in uno.meses]
        lista.append((meses[0].capitalize() if largo == 1 else "Todo el año" if largo == 12
                      else f"{ORDINALES[numero]} {tipo} ({meses[0]} {'y' if largo == 2 else 'a'} {meses[-1]})", uno))
    return lista


def que_contiene(tipo: str, dia: date) -> int:
    """Cuál de los del año es, contando desde cero."""
    return (dia.month - 1) // TIPOS[tipo]


def semana_de(dia: date) -> Periodo:
    lunes = dia - timedelta(days=dia.weekday())
    return Periodo(lunes, lunes + timedelta(days=6))

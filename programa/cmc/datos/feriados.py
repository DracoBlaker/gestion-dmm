"""Los días especiales que se proponen en los calendarios: los feriados nacionales y los que agrega la oficina."""

from dataclasses import dataclass
from datetime import date, timedelta

from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.datos.consultas import guardar_configuracion, leer_configuracion
from cmc.reglas import feriados as reglas

OCULTOS = "feriados.ocultos"   # claves de los nacionales que no se quieren ver


@dataclass(frozen=True)
class DiaEspecial:
    id: str
    nombre: str
    dia: date
    hasta: date
    cada_anio: bool


def ocultos(base: BaseDeDatos) -> set[str]:
    return set(leer_configuracion(base, OCULTOS).split())


def ocultar(base: BaseDeDatos, claves: set[str]) -> None:
    guardar_configuracion(base, OCULTOS, " ".join(sorted(claves)))


def propios(base: BaseDeDatos) -> list[DiaEspecial]:
    return [DiaEspecial(f["id"], f["nombre"], date.fromisoformat(f["fecha"]), date.fromisoformat(f["hasta"] or f["fecha"]), bool(f["cada_anio"]))
            for f in base.filas("SELECT * FROM dia_especial WHERE anulado_en IS NULL ORDER BY fecha, nombre")]


def guardar(base: BaseDeDatos, dia_id: str | None, nombre: str, dia: date, hasta: date | None, cada_anio: bool) -> str:
    nombre = " ".join(nombre.split())
    if not nombre:
        raise ValueError("Escriba el nombre del día, por ejemplo: Feria del municipio.")
    if hasta and hasta < dia:
        raise ValueError("El último día debe ser posterior al primero.")
    datos = {"nombre": nombre, "fecha": dia.isoformat(), "hasta": hasta.isoformat() if hasta and hasta != dia else None, "cada_anio": int(cada_anio)}
    with base.transaccion():
        if dia_id:
            base.modificar("dia_especial", dia_id, datos, accion="corregir", lote=nuevo_id())
            return dia_id
        return base.insertar("dia_especial", **datos)


def quitar(base: BaseDeDatos, dia_id: str) -> None:
    with base.transaccion():
        base.modificar("dia_especial", dia_id, {"anulado_en": ahora(), "anulado_motivo": "Se quitó"}, accion="quitar", lote=nuevo_id())


def entre(base: BaseDeDatos, desde: date, hasta: date) -> dict[date, str]:
    """El nombre de cada día especial de ese rango. Si hay dos en un mismo día, van juntos."""
    sin, hallados = ocultos(base), {}

    def agregar(dia: date, nombre: str) -> None:
        if desde <= dia <= hasta:
            hallados.setdefault(dia, []).append(nombre)

    anios = range(desde.year, hasta.year + 1)
    for anio in anios:
        for f in reglas.de(anio):
            if f.clave not in sin:
                agregar(f.dia, f.nombre)
    for uno in propios(base):
        for corrido in (range(desde.year - uno.dia.year - 1, hasta.year - uno.dia.year + 1) if uno.cada_anio else (0,)):
            dia, ultimo = _otro_anio(uno.dia, corrido), _otro_anio(uno.hasta, corrido)
            while corrido >= 0 and dia <= ultimo:
                agregar(dia, uno.nombre)
                dia += timedelta(days=1)
    return {dia: ", ".join(dict.fromkeys(nombres)) for dia, nombres in sorted(hallados.items())}


def _otro_anio(dia: date, corrido: int) -> date:
    try:
        return dia.replace(year=dia.year + corrido)
    except ValueError:   # 29 de febrero
        return date(dia.year + corrido, 2, 28)

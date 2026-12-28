"""Actividades que se estaban escribiendo. Si se va la luz, lo escrito se puede recuperar al abrir el sistema."""

import json
from dataclasses import asdict, dataclass
from datetime import date, time

from cmc.datos.actividades import Actividad, Adjunto, Fecha, Publico
from cmc.datos.base import BaseDeDatos, ahora
from cmc.datos.consultas import ImagenGuardada

_CLAVE = "borrador actividad "
ABIERTOS: set[str] = set()   # los que se están escribiendo ahora mismo: de esos no hay nada que recuperar


@dataclass(frozen=True)
class Borrador:
    id: str
    actividad: Actividad
    momento: str


def anotar(base: BaseDeDatos, borrador_id: str, a: Actividad) -> None:
    contenido = json.dumps({"momento": ahora(), "actividad": asdict(a)}, default=str, ensure_ascii=False)
    base.ejecutar("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES (?, ?)", (_CLAVE + borrador_id, contenido))


def descartar(base: BaseDeDatos, borrador_id: str) -> None:
    base.ejecutar("DELETE FROM configuracion WHERE clave = ?", (_CLAVE + borrador_id,))


def por_recuperar(base: BaseDeDatos) -> list[Borrador]:
    """Los que quedaron de una vez anterior, del más reciente al más antiguo."""
    hallados = []
    for f in base.filas("SELECT clave, valor FROM configuracion WHERE clave LIKE ?", (_CLAVE + "%",)):
        try:
            guardado = json.loads(f["valor"])
            hallados.append(Borrador(f["clave"].removeprefix(_CLAVE), _armar(guardado["actividad"]), guardado["momento"]))
        except (ValueError, KeyError, TypeError):
            continue  # de otra versión: no se puede leer y no debe impedir que el sistema abra
    return sorted((b for b in hallados if b.id not in ABIERTOS), key=lambda b: b.momento, reverse=True)


def _armar(d: dict) -> Actividad:
    dia = lambda v: date.fromisoformat(v) if v else None    # noqa: E731
    hora = lambda v: time.fromisoformat(v) if v else None   # noqa: E731
    return Actividad(**d | {
        "no_consta": tuple(d["no_consta"]), "etiquetas": tuple(d.get("etiquetas", ())),
        "fechas": [Fecha(**f | {"dia": dia(f["dia"]), "hasta": dia(f["hasta"]), "inicio": hora(f["inicio"]), "fin": hora(f["fin"])}) for f in d["fechas"]],
        "publicos": [Publico(**p) for p in d["publicos"]],
        "adjuntos": [Adjunto(**x | {"imagen": ImagenGuardada(**x["imagen"])}) for x in d["adjuntos"]]})

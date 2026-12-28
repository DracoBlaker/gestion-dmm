"""Programas: cada uno agrupa las herramientas, los grupos y los documentos de un proyecto."""

from contextlib import contextmanager
from dataclasses import dataclass

from cmc.datos import oficinas as oficinas_
from cmc.datos.base import BaseDeDatos, nuevo_id
from cmc.reglas.catalogos import HERRAMIENTAS, con_lo_necesario
from cmc.reglas.requisitos import Parametros


@dataclass(frozen=True)
class Programa:
    id: str
    nombre: str
    descripcion: str
    oficina: str
    herramientas: tuple[str, ...]
    parametros: Parametros
    en_este_equipo: bool
    oficina_id: str | None = None
    informe_id: str | None = None   # en qué informe mensual va

    @property
    def paginas(self) -> tuple[str, ...]:
        """Las herramientas que se abren desde el menú; las otras son partes de ellas."""
        return tuple(h for h in self.herramientas if HERRAMIENTAS[h].tiene_pagina)

    def usa(self, herramienta: str) -> bool:
        return herramienta in self.herramientas


def todos(base: BaseDeDatos) -> list[Programa]:
    filas = base.filas(
        """SELECT p.*, o.nombre AS oficina,
                  EXISTS (SELECT 1 FROM programa_visible x WHERE x.programa_id = p.id AND x.instalacion = ?) AS se_ve
           FROM programa p LEFT JOIN oficina o ON o.id = p.oficina_id
           WHERE p.anulado_en IS NULL ORDER BY p.creado_en, p.rowid""", (base.instalacion(),))
    return [Programa(f["id"], f["nombre"], f["descripcion"] or "", f["oficina"] or "",
                     con_lo_necesario([h for h in f["herramientas"].split(",") if h in HERRAMIENTAS]),
                     Parametros.de_texto(f["parametros"]), bool(f["se_ve"]), f["oficina_id"], f["informe_id"])
            for f in filas]


def de_este_equipo(base: BaseDeDatos) -> list[Programa]:
    return [p for p in todos(base) if p.en_este_equipo]


def a_la_vista(base: BaseDeDatos) -> list[Programa]:
    """Los de este equipo que son de la oficina en uso, o todos si se ven todas."""
    oficina = oficinas_.en_uso(base)
    return [p for p in de_este_equipo(base) if oficina is None or p.oficina_id == oficina.id]


def leer(base: BaseDeDatos, programa_id: str | None = None) -> Programa:
    """Un programa; si no se indica cuál, el que se está usando."""
    buscado = programa_id or base.programa_id
    return next(p for p in todos(base) if p.id == buscado)


@contextmanager
def usando(base: BaseDeDatos, programa_id: str):
    """Trabaja un momento con otro programa y regresa al que se estaba usando."""
    antes = base.programa_id, base.informe_id
    base.programa_id, base.informe_id = programa_id, None
    try:
        yield
    finally:
        base.programa_id, base.informe_id = antes


def oficinas(base: BaseDeDatos) -> list[str]:
    return oficinas_.sugeridas(base)


def guardar(base: BaseDeDatos, programa_id: str | None, nombre: str, descripcion: str, oficina: str,
            herramientas, parametros: Parametros = Parametros(), informe_id: str | None = None, propio: bool = False) -> str:
    """Crea o cambia un programa. Quitarle una herramienta no borra lo que se hizo con ella.

    «informe_id» es el informe en que va. Vacío, con la herramienta «informe», conserva el suyo o le crea uno propio;
    con «propio», deja el que comparte y pasa a tener el suyo.
    """
    nombre, oficina = " ".join(nombre.split()), " ".join(oficina.split())
    otro = base.fila("SELECT id FROM programa WHERE nombre = ? AND id IS NOT ?", (nombre, programa_id))
    if otro:
        raise ValueError(f"Ya hay un proyecto que se llama «{nombre}».")
    completas = con_lo_necesario(herramientas)
    with base.transaccion():
        oficina_id = oficinas_.con_nombre(base, oficina)
        datos = {
            "nombre": nombre, "descripcion": descripcion.strip() or None, "oficina_id": oficina_id,
            "herramientas": ",".join(completas), "parametros": parametros.como_texto(),
        }
        if "informe" not in completas:
            datos["informe_id"] = None
        elif informe_id:
            datos["informe_id"] = informe_id
        elif propio or not programa_id or not base.fila("SELECT informe_id FROM programa WHERE id = ?", (programa_id,))["informe_id"]:
            datos["informe_id"] = _informe_propio(base, programa_id, nombre, oficina_id)
        if programa_id:
            base.modificar("programa", programa_id, datos, accion="corregir", lote=nuevo_id())
            return programa_id
        nuevo = base.insertar("programa", **datos)
        mostrar_en_este_equipo(base, nuevo, True)  # quien lo crea quiere verlo
        return nuevo


def desde_actividad(base: BaseDeDatos, actividad_id: str) -> str:
    """Una actividad que creció: crea el proyecto con su nombre, y ella queda como la primera de ese proyecto."""
    a = base.fila("""SELECT a.*, o.nombre AS oficina FROM actividad a LEFT JOIN oficina o ON o.id = a.oficina_id WHERE a.id = ?""", (actividad_id,))
    with base.transaccion():
        informe = a["informe_id"] or (base.fila("SELECT id FROM informe WHERE oficina_id = ? AND anulado_en IS NULL ORDER BY creado_en, rowid", (a["oficina_id"],)) or [None])[0]
        nuevo = guardar(base, None, a["titulo"], a["descripcion"] or "", a["oficina"], ("actividades", "informe", "fotos", "firmadas"), informe_id=informe)
        base.modificar("actividad", actividad_id, {"programa_id": nuevo, "oficina_id": None, "informe_id": None, "clase": "actividad"}, accion="corregir", lote=nuevo_id())
    return nuevo


def _informe_propio(base: BaseDeDatos, programa_id: str | None, nombre: str, oficina_id: str) -> str:
    """El que ya tuvo o el que se llama igual; si no hay, uno nuevo."""
    fila = base.fila("SELECT id, anulado_en FROM informe WHERE id = ? OR nombre = ? ORDER BY id = ? DESC", (programa_id, nombre, programa_id))
    if fila is None:
        return base.insertar("informe", nombre=nombre, oficina_id=oficina_id)
    if fila["anulado_en"]:
        base.modificar("informe", fila["id"], {"anulado_en": None, "anulado_motivo": None}, accion="reactivar", lote=nuevo_id())
    return fila["id"]


def mostrar_en_este_equipo(base: BaseDeDatos, programa_id: str, si: bool) -> None:
    lugar = (base.instalacion(), programa_id)
    if si:
        base.ejecutar("INSERT OR IGNORE INTO programa_visible VALUES (?, ?)", lugar)
    else:
        base.ejecutar("DELETE FROM programa_visible WHERE instalacion = ? AND programa_id = ?", lugar)

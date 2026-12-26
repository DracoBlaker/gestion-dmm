"""Programas: cada uno agrupa las herramientas, los grupos y los documentos de un proyecto."""

from contextlib import contextmanager
from dataclasses import dataclass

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
                     Parametros.de_texto(f["parametros"]), bool(f["se_ve"]))
            for f in filas]


def de_este_equipo(base: BaseDeDatos) -> list[Programa]:
    return [p for p in todos(base) if p.en_este_equipo]


def leer(base: BaseDeDatos, programa_id: str | None = None) -> Programa:
    """Un programa; si no se indica cuál, el que se está usando."""
    buscado = programa_id or base.programa_id
    return next(p for p in todos(base) if p.id == buscado)


@contextmanager
def usando(base: BaseDeDatos, programa_id: str):
    """Trabaja un momento con otro programa y regresa al que se estaba usando."""
    antes, base.programa_id = base.programa_id, programa_id
    try:
        yield
    finally:
        base.programa_id = antes


def oficinas(base: BaseDeDatos) -> list[str]:
    return [f["nombre"] for f in base.filas("SELECT nombre FROM oficina WHERE anulado_en IS NULL ORDER BY rowid")]


def guardar(base: BaseDeDatos, programa_id: str | None, nombre: str, descripcion: str, oficina: str,
            herramientas, parametros: Parametros = Parametros()) -> str:
    """Crea o cambia un programa. Quitarle una herramienta no borra lo que se hizo con ella."""
    nombre, oficina = " ".join(nombre.split()), " ".join(oficina.split())
    otro = base.fila("SELECT id FROM programa WHERE nombre = ? AND id IS NOT ?", (nombre, programa_id))
    if otro:
        raise ValueError(f"Ya hay un proyecto que se llama «{nombre}».")
    with base.transaccion():
        fila = base.fila("SELECT id FROM oficina WHERE nombre = ?", (oficina,))
        datos = {
            "nombre": nombre, "descripcion": descripcion.strip() or None,
            "oficina_id": fila["id"] if fila else base.insertar("oficina", nombre=oficina, nombre_corto=oficina),
            "herramientas": ",".join(con_lo_necesario(herramientas)), "parametros": parametros.como_texto(),
        }
        if programa_id:
            base.modificar("programa", programa_id, datos, accion="corregir", lote=nuevo_id())
            return programa_id
        nuevo = base.insertar("programa", **datos)
        mostrar_en_este_equipo(base, nuevo, True)  # quien lo crea quiere verlo
        return nuevo


def mostrar_en_este_equipo(base: BaseDeDatos, programa_id: str, si: bool) -> None:
    lugar = (base.instalacion(), programa_id)
    if si:
        base.ejecutar("INSERT OR IGNORE INTO programa_visible VALUES (?, ?)", lugar)
    else:
        base.ejecutar("DELETE FROM programa_visible WHERE instalacion = ? AND programa_id = ?", lugar)

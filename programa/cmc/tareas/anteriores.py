"""Registros de años anteriores en el historial de un proyecto: agregarlos, contarlos y corregir uno.

Llegan desde «Importar personas». De esos años no se conocen los horarios: el grupo queda como texto.
"""

from dataclasses import dataclass
from datetime import date

from cmc.datos.base import BaseDeDatos, nuevo_id

ESTADOS = ("graduado", "finalizado", "retirado")


@dataclass
class Registro:
    """Una persona en un curso de un año."""
    anio: int
    curso: str
    recibido: str
    estado: str
    nota: float | None = None
    grupo: str = ""
    grado: str = ""
    establecimiento: str = ""
    inicio: date | None = None
    fin: date | None = None
    por_revisar: str = ""


# --- Agregar ---


def ya_esta(base: BaseDeDatos, programa_id: str, persona_id: str, r: Registro) -> bool:
    return bool(base.fila(
        """SELECT 1 FROM inscripcion i JOIN periodo p ON p.id = i.periodo_id JOIN curso o ON o.id = i.curso_oficial_id
           WHERE i.persona_id = ? AND p.anio = ? AND o.programa_id = ? AND o.nombre = ? AND i.origen IS NOT NULL AND i.anulado_en IS NULL""",
        (persona_id, r.anio, programa_id, r.curso)))


def agregar(base: BaseDeDatos, programa_id: str, persona_id: str, r: Registro, archivo: str) -> None:
    periodo = base.fila("SELECT id FROM periodo WHERE anio = ? AND anulado_en IS NULL ORDER BY rowid", (r.anio,))
    periodo_id = periodo["id"] if periodo else base.insertar(
        "periodo", nombre=f"Ciclo {r.anio}", anio=r.anio, inicio=f"{r.anio}-01-01", fin=f"{r.anio}-12-31")
    nuevo = base.insertar(
        "inscripcion", persona_id=persona_id, periodo_id=periodo_id, curso_oficial_id=_curso(base, programa_id, r.curso),
        curso_cursado_id=_curso(base, programa_id, r.recibido), fecha=(r.inicio or date(r.anio, 1, 1)).isoformat(), estado=r.estado,
        nota=r.nota, grupo_anterior=r.grupo or None,
        grado=r.grado or None, establecimiento=r.establecimiento or None, origen=archivo, por_revisar=r.por_revisar or None)
    base.anotar_cambio("inscripcion", nuevo, "", None, None, accion="traer", lote=nuevo_id(), persona_id=persona_id,
                       motivo=f"{r.anio}: {r.curso}, {r.estado}")


def _curso(base, programa_id: str, nombre: str) -> str:
    fila = base.fila("SELECT id FROM curso WHERE programa_id = ? AND nombre = ?", (programa_id, nombre))
    return fila["id"] if fila else base.insertar("curso", programa_id=programa_id, nombre=nombre)


# --- Consultar y corregir ---


def cursos(base: BaseDeDatos, inscripcion_id: str) -> list[str]:
    """Los del proyecto de ese registro, para elegir al corregirlo."""
    return [f["nombre"] for f in base.filas(
        """SELECT nombre FROM curso WHERE anulado_en IS NULL AND programa_id = (
               SELECT c.programa_id FROM inscripcion i JOIN curso c ON c.id = i.curso_oficial_id WHERE i.id = ?) ORDER BY nombre""", (inscripcion_id,))]


def corregir(base: BaseDeDatos, inscripcion_id: str, oficial: str, recibido: str, estado: str, nota: float | None, por_revisar: str) -> None:
    """Cambia un registro anterior. Cada dato que cambia queda en el historial de la persona."""
    fila = base.fila("""SELECT i.persona_id, c.programa_id FROM inscripcion i JOIN curso c ON c.id = i.curso_oficial_id WHERE i.id = ?""",
                     (inscripcion_id,))
    with base.transaccion():
        base.modificar("inscripcion", inscripcion_id, {
            "curso_oficial_id": _curso(base, fila["programa_id"], oficial), "curso_cursado_id": _curso(base, fila["programa_id"], recibido),
            "estado": estado, "nota": nota, "por_revisar": por_revisar.strip() or None},
            accion="corregir registro", lote=nuevo_id(), persona_id=fila["persona_id"], motivo=f"{oficial}, {estado}")


def resumen(base: BaseDeDatos, programa_id: str) -> list[tuple]:
    """Año, curso oficial, personas, graduados, finalizados, retirados y por revisar."""
    return [tuple(f) for f in base.filas(
        """SELECT p.anio, o.nombre, COUNT(DISTINCT i.persona_id), SUM(i.estado = 'graduado'), SUM(i.estado = 'finalizado'),
                  SUM(i.estado = 'retirado'), SUM(i.por_revisar IS NOT NULL)
           FROM inscripcion i JOIN periodo p ON p.id = i.periodo_id JOIN curso o ON o.id = i.curso_oficial_id
           JOIN persona pe ON pe.id = i.persona_id AND pe.anulado_en IS NULL
           WHERE i.origen IS NOT NULL AND i.anulado_en IS NULL AND o.programa_id = ?
           GROUP BY p.anio, o.nombre ORDER BY p.anio DESC, o.nombre""", (programa_id,))]

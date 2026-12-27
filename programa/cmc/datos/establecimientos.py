"""Establecimientos educativos ya conocidos y a cuáles se les envían notas."""

from cmc.datos.base import BaseDeDatos, nuevo_id


def para_elegir(base: BaseDeDatos) -> list[str]:
    """Primero los que reciben notas y después los demás, del más usado al menos usado."""
    return [f["nombre"] for f in base.filas(
        """SELECT nombre, MAX(recibe) AS recibe, SUM(veces) AS veces FROM (
               SELECT nombre, recibe_notas AS recibe, 0 AS veces FROM establecimiento WHERE anulado_en IS NULL
               UNION ALL SELECT establecimiento, 0, COUNT(*) FROM persona
               WHERE trim(coalesce(establecimiento, '')) <> '' AND anulado_en IS NULL GROUP BY establecimiento)
           GROUP BY nombre ORDER BY recibe DESC, veces DESC, nombre""")]


def recibe_notas(base: BaseDeDatos, nombre: str) -> bool:
    fila = base.fila("SELECT recibe_notas FROM establecimiento WHERE nombre = ? AND anulado_en IS NULL", (_limpio(nombre),))
    return bool(fila and fila["recibe_notas"])


def anotar(base: BaseDeDatos, nombre: str, recibe: bool) -> None:
    """Lo recuerda para la próxima ficha. No hace nada si ya está igual."""
    nombre = _limpio(nombre)
    if not nombre:
        return
    actual = base.fila("SELECT id, recibe_notas, anulado_en FROM establecimiento WHERE nombre = ?", (nombre,))
    if actual is None:
        with base.transaccion():
            base.insertar("establecimiento", nombre=nombre, recibe_notas=int(recibe))
    elif bool(actual["recibe_notas"]) != recibe or actual["anulado_en"]:
        with base.transaccion():
            base.modificar("establecimiento", actual["id"], {"recibe_notas": int(recibe), "anulado_en": None},
                           accion="cambiar establecimiento", lote=nuevo_id())


def _limpio(nombre: str) -> str:
    return " ".join(nombre.split())

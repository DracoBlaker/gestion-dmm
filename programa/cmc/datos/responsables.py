"""Nombres de quienes usan el sistema. Se eligen de una lista, sin contraseña."""

from difflib import SequenceMatcher

from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.reglas.personas import sin_tildes


def todos(base: BaseDeDatos) -> list[tuple[str, str]]:
    return [(f["id"], f["nombre"]) for f in
            base.filas("SELECT id, nombre FROM responsable WHERE anulado_en IS NULL ORDER BY nombre")]


def parecido(base: BaseDeDatos, nombre: str, sin_contar: str | None = None) -> tuple[str, str] | None:
    """El nombre ya guardado que parece ser el mismo escrito con un error de tecla."""
    escrito = sin_tildes(nombre)
    casos = [(SequenceMatcher(None, escrito, sin_tildes(otro)).ratio(), id_, otro)
             for id_, otro in todos(base) if id_ != sin_contar]
    mejor = max(casos, default=None)
    return (mejor[1], mejor[2]) if mejor and mejor[0] >= 0.8 else None


def agregar(base: BaseDeDatos, nombre: str) -> str:
    """Devuelve el nombre si ya estaba. Si se había quitado de la lista, lo vuelve a poner."""
    nombre = " ".join(nombre.split())
    ya = base.fila("SELECT id, anulado_en, unida_a FROM responsable WHERE nombre = ?", (nombre,))
    with base.transaccion():
        if not ya:
            return base.insertar("responsable", nombre=nombre)
        if ya["anulado_en"]:
            base.modificar("responsable", ya["id"], {"anulado_en": None, "anulado_motivo": None, "unida_a": None},
                           accion="reactivar", lote=nuevo_id())
        return ya["id"]


def corregir(base: BaseDeDatos, responsable_id: str, nombre: str) -> None:
    nombre = " ".join(nombre.split())
    if base.fila("SELECT 1 FROM responsable WHERE nombre = ? AND id <> ?", (nombre, responsable_id)):
        raise ValueError(f"El nombre «{nombre}» ya está registrado. Si es la misma persona, use «Unir con otro nombre».")
    with base.transaccion():
        base.modificar("responsable", responsable_id, {"nombre": nombre}, accion="corregir", lote=nuevo_id())


def quitar(base: BaseDeDatos, responsable_id: str, correcto: str | None = None) -> str:
    """Quita un nombre de la lista. Con «correcto», el historial muestra ese otro nombre. Devuelve el lote, por si se deshace."""
    lote = nuevo_id()
    with base.transaccion():
        if correcto:  # los que ya apuntaban al que se quita pasan al correcto
            for f in base.filas("SELECT id FROM responsable WHERE unida_a = ?", (responsable_id,)):
                base.modificar("responsable", f["id"], {"unida_a": correcto}, accion="unir", lote=lote)
        base.modificar("responsable", responsable_id,
                       {"unida_a": correcto, "anulado_en": ahora(),
                        "anulado_motivo": "Nombre repetido" if correcto else "Ya no usa el sistema"},
                       accion="unir" if correcto else "anular", lote=lote)
    return lote

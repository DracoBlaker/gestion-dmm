"""Etiquetas de personas, actividades, proyectos y documentos.

Una etiqueta es una palabra que se pone para agrupar y buscar. Es la misma en todas partes: si se le cambia el nombre,
cambia en todo lo que la tiene.
"""

from collections import Counter
from dataclasses import dataclass

from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.datos.consultas import para_ordenar
from cmc.reglas import etiquetas as reglas


@dataclass(frozen=True)
class Etiqueta:
    nombre: str
    clase: str = ""
    color: str = "gris"
    id: str = ""         # vacío: es una propuesta que todavía nadie usa
    usos: int = 0

    @property
    def tono(self) -> str:
        return reglas.COLORES.get(self.color, "")


def todas(base: BaseDeDatos) -> list[Etiqueta]:
    usos = Counter(f[0] for f in base.filas("SELECT etiqueta_id FROM etiqueta_puesta"))
    return sorted((Etiqueta(f["nombre"], f["clase"] or "", f["color"], f["id"], usos[f["id"]])
                   for f in base.filas("SELECT * FROM etiqueta WHERE anulado_en IS NULL")), key=lambda e: (e.clase or "zz", para_ordenar(e.nombre)))


def para_elegir(base: BaseDeDatos, tabla: str) -> list[Etiqueta]:
    """Las que ya existen y las que se proponen, de las que sirven para eso."""
    hay = todas(base)
    nombres = {reglas.igual(e.nombre) for e in hay}
    propuestas = [Etiqueta(n, clase, reglas.COLOR_DE_CLASE[clase]) for clase, varias in reglas.SUGERIDAS.items() for n in varias
                  if reglas.igual(n) not in nombres]
    return [e for e in (*hay, *propuestas) if reglas.sirve_para(e.clase, tabla)]


def puestas(base: BaseDeDatos, tabla: str) -> dict[str, tuple[str, ...]]:
    """Por registro, los nombres de sus etiquetas."""
    juntas: dict[str, list[str]] = {}
    for f in base.filas("""SELECT p.registro_id, e.nombre FROM etiqueta_puesta p JOIN etiqueta e ON e.id = p.etiqueta_id
                           WHERE p.tabla = ? AND e.anulado_en IS NULL""", (tabla,)):
        juntas.setdefault(f[0], []).append(f[1])
    return {registro: tuple(sorted(nombres, key=para_ordenar)) for registro, nombres in juntas.items()}


def de(base: BaseDeDatos, tabla: str, registro_id: str) -> tuple[str, ...]:
    return tuple(sorted((f[0] for f in base.filas(
        """SELECT e.nombre FROM etiqueta_puesta p JOIN etiqueta e ON e.id = p.etiqueta_id
           WHERE p.tabla = ? AND p.registro_id = ? AND e.anulado_en IS NULL""", (tabla, registro_id))), key=para_ordenar))


def poner(base: BaseDeDatos, tabla: str, registro_id: str, nombres) -> bool:
    """Deja solo esas etiquetas. Una que no existe se crea. Devuelve si cambió algo, y lo anota en el historial."""
    antes, nuevas = de(base, tabla, registro_id), {reglas.igual(n): n for n in nombres}
    if {reglas.igual(n) for n in antes} == set(nuevas):
        return False
    with base.transaccion():
        ids = {_con_nombre(base, n, tabla) for n in nuevas.values()}
        for f in base.filas("SELECT id, etiqueta_id FROM etiqueta_puesta WHERE tabla = ? AND registro_id = ?", (tabla, registro_id)):
            if f["etiqueta_id"] in ids:
                ids.discard(f["etiqueta_id"])
            else:
                base.ejecutar("DELETE FROM etiqueta_puesta WHERE id = ?", (f["id"],))
        for etiqueta_id in sorted(ids):
            base.insertar("etiqueta_puesta", etiqueta_id=etiqueta_id, tabla=tabla, registro_id=registro_id)
        if tabla != "documento_trabajo":  # los documentos tienen su propia historia
            base.anotar_cambio(tabla, registro_id, "etiquetas", ", ".join(antes) or None, ", ".join(de(base, tabla, registro_id)) or None,
                               accion="etiquetar", lote=nuevo_id(), persona_id=registro_id if tabla == "persona" else None)
    return True


def cambiar_varias(base: BaseDeDatos, tabla: str, ids, agregar=(), quitar=()) -> int:
    """A cada registro le agrega unas y le quita otras, sin tocar las demás. Devuelve cuántos cambiaron."""
    fuera = {reglas.igual(n) for n in quitar}
    with base.transaccion():
        return sum(poner(base, tabla, i, [*(n for n in de(base, tabla, i) if reglas.igual(n) not in fuera), *agregar]) for i in ids)


def _con_nombre(base: BaseDeDatos, nombre: str, tabla: str) -> str:
    """La que se llama así, sin importar tildes ni mayúsculas. Si no hay, la crea."""
    nombre = reglas.limpiar(nombre)
    for f in base.filas("SELECT id, nombre, anulado_en FROM etiqueta ORDER BY anulado_en IS NOT NULL"):
        if reglas.igual(f["nombre"]) == reglas.igual(nombre):
            if f["anulado_en"]:
                base.modificar("etiqueta", f["id"], {"anulado_en": None, "anulado_motivo": None}, accion="reactivar", lote=nuevo_id())
            return f["id"]
    propuesta = next((e for e in para_elegir(base, tabla) if reglas.igual(e.nombre) == reglas.igual(nombre)), Etiqueta(nombre))
    return base.insertar("etiqueta", nombre=nombre, clase=propuesta.clase or None, color=propuesta.color)


def guardar(base: BaseDeDatos, etiqueta_id: str | None, nombre: str, clase: str, color: str) -> str:
    """Crea o cambia una. Si ya hay otra con ese nombre, da ValueError."""
    nombre = reglas.limpiar(nombre)
    if any(reglas.igual(e.nombre) == reglas.igual(nombre) and e.id != etiqueta_id for e in todas(base)):
        raise ValueError(f"Ya hay una etiqueta «{nombre}». Para dejar una sola, use «Unir con otra».")
    datos = {"nombre": nombre, "clase": " ".join(clase.split()) or None, "color": color}
    with base.transaccion():
        if etiqueta_id:
            base.modificar("etiqueta", etiqueta_id, datos, accion="corregir", lote=nuevo_id())
            return etiqueta_id
        anterior = next((f["id"] for f in base.filas("SELECT id, nombre FROM etiqueta WHERE anulado_en IS NOT NULL")
                         if reglas.igual(f["nombre"]) == reglas.igual(nombre)), None)
        if anterior:
            base.modificar("etiqueta", anterior, {**datos, "anulado_en": None, "anulado_motivo": None}, accion="reactivar", lote=nuevo_id())
            return anterior
        return base.insertar("etiqueta", **datos)


def unir(base: BaseDeDatos, sobra_id: str, queda_id: str) -> None:
    """Todo lo que tenía la primera pasa a tener la segunda."""
    with base.transaccion():
        for f in base.filas("SELECT id, tabla, registro_id FROM etiqueta_puesta WHERE etiqueta_id = ?", (sobra_id,)):
            if base.fila("SELECT 1 FROM etiqueta_puesta WHERE etiqueta_id = ? AND tabla = ? AND registro_id = ?", (queda_id, f["tabla"], f["registro_id"])):
                base.ejecutar("DELETE FROM etiqueta_puesta WHERE id = ?", (f["id"],))
            else:
                base.ejecutar("UPDATE etiqueta_puesta SET etiqueta_id = ?, modificado_en = ? WHERE id = ?", (queda_id, ahora(), f["id"]))
        quitar(base, sobra_id, "Se unió con otra")


def quitar(base: BaseDeDatos, etiqueta_id: str, motivo: str = "Se quitó") -> None:
    """Deja de verse en todas partes. Si se crea otra vez con ese nombre, regresa a donde estaba."""
    base.modificar("etiqueta", etiqueta_id, {"anulado_en": ahora(), "anulado_motivo": motivo}, accion="anular", lote=nuevo_id(), motivo=motivo)

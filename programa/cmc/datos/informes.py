"""Informes mensuales: uno por SNIP. Cada proyecto y cada actividad indica en cuál va."""

from dataclasses import dataclass

from cmc.datos import oficinas, programas
from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.datos.consultas import guardar_configuracion, informe_en_uso
from cmc.reglas.catalogos import con_lo_necesario, las_que_dependen
from cmc.reglas.textos_del_informe import propuestos


@dataclass(frozen=True)
class Informe:
    id: str
    nombre: str
    oficina: str
    oficina_id: str | None
    snip: str = ""

    @property
    def con_snip(self) -> str:
        return f"{self.nombre} (SNIP {self.snip})" if self.snip else self.nombre


# El informe en que va una actividad suelta, si no se eligió otro: el primero de su oficina.
DE_LA_ACTIVIDAD = """coalesce(a.informe_id, CASE WHEN a.programa_id IS NOT NULL THEN (SELECT p.informe_id FROM programa p WHERE p.id = a.programa_id)
    ELSE (SELECT i.id FROM informe i WHERE i.oficina_id = a.oficina_id AND i.anulado_en IS NULL ORDER BY i.creado_en, i.rowid LIMIT 1) END)"""


def todos(base: BaseDeDatos, oficina_id: str | None = None) -> list[Informe]:
    """Con «oficina_id», solo los de esa oficina."""
    escritos = {f["clave"].split(" ", 1)[1]: f["valor"] for f in base.filas("SELECT clave, valor FROM configuracion WHERE clave LIKE 'proyecto.snip %'")}
    return [Informe(f["id"], f["nombre"], f["oficina"] or "", f["oficina_id"], escritos.get(f["id"]) or propuestos(f["nombre"]).get("proyecto.snip", ""))
            for f in base.filas(
        """SELECT i.*, o.nombre AS oficina FROM informe i LEFT JOIN oficina o ON o.id = i.oficina_id
           WHERE i.anulado_en IS NULL AND (? IS NULL OR i.oficina_id = ?) ORDER BY i.creado_en, i.rowid""", (oficina_id, oficina_id))]


def a_la_vista(base: BaseDeDatos) -> list[Informe]:
    """Los de la oficina en uso y los de los proyectos que se ven en este equipo."""
    oficina = oficinas.en_uso(base)
    if oficina is None:
        return todos(base)
    de_proyectos = {p.informe_id for p in programas.a_la_vista(base)}
    return [i for i in todos(base) if i.oficina_id == oficina.id or i.id in de_proyectos]


def leer(base: BaseDeDatos, informe_id: str | None = None) -> Informe | None:
    """Uno; si no se indica cuál, el que está en uso."""
    buscado = informe_id or informe_en_uso(base)
    return next((i for i in todos(base) if i.id == buscado), None)


def sus_programas(base: BaseDeDatos, informe_id: str | None = None) -> list[programas.Programa]:
    buscado = informe_id or informe_en_uso(base)
    return [p for p in programas.todos(base) if buscado and p.informe_id == buscado]


def guardar(base: BaseDeDatos, informe_id: str | None, nombre: str, oficina: str, snip: str = "") -> str:
    """Crea o cambia un informe."""
    nombre = " ".join(nombre.split())
    if base.fila("SELECT 1 FROM informe WHERE nombre = ? AND id IS NOT ?", (nombre, informe_id)):
        raise ValueError(f"Ya hay un informe que se llama «{nombre}».")
    with base.transaccion():
        datos = {"nombre": nombre, "oficina_id": oficinas.con_nombre(base, oficina)}
        if informe_id:
            base.modificar("informe", informe_id, datos, accion="corregir", lote=nuevo_id())
        else:
            informe_id = base.insertar("informe", **datos)
        if snip.strip():   # es el mismo dato que se escribe en el informe
            guardar_configuracion(base, f"proyecto.snip {informe_id}", " ".join(snip.split()))
        return informe_id


def poner_programas(base: BaseDeDatos, informe_id: str, elegidos: set[str]) -> None:
    """Los proyectos que van en ese informe. El que se quita queda sin informe; el que estaba en otro pasa a este."""
    lote = nuevo_id()
    with base.transaccion():
        for p in programas.todos(base):
            suyo, va = p.informe_id == informe_id, p.id in elegidos
            if suyo == va:
                continue
            herramientas = con_lo_necesario({*p.herramientas, "informe"} if va else [h for h in p.herramientas if h not in ("informe", *las_que_dependen("informe"))])
            base.modificar("programa", p.id, {"informe_id": informe_id if va else None, "herramientas": ",".join(herramientas)}, accion="corregir", lote=lote)


def anular(base: BaseDeDatos, informe_id: str) -> None:
    """Deja de aparecer. Lo que se escribió y los documentos creados se conservan."""
    if suyos := sus_programas(base, informe_id):
        raise ValueError(f"En este informe van: {', '.join(p.nombre for p in suyos)}. Elija antes otro informe para esos proyectos.")
    with base.transaccion():
        base.modificar("informe", informe_id, {"anulado_en": ahora(), "anulado_motivo": "Ya no se entrega"}, accion="anular", lote=nuevo_id())


def reactivar(base: BaseDeDatos, informe_id: str) -> None:
    with base.transaccion():
        base.modificar("informe", informe_id, {"anulado_en": None, "anulado_motivo": None}, accion="reactivar", lote=nuevo_id())

"""Oficinas: de quién es cada proyecto, actividad e informe, y cuál se está viendo en este equipo."""

from dataclasses import dataclass

from cmc.datos import consultas
from cmc.datos.base import BaseDeDatos, nuevo_id
from cmc.reglas.oficinas import DE_QUE_OFICINA, DIRECCION, OFICINAS

EN_USO, REVISADAS = "oficina en uso", "oficinas revisadas"


@dataclass(frozen=True)
class Oficina:
    id: str
    nombre: str
    es_direccion: bool


def con_algo(base: BaseDeDatos) -> list[Oficina]:
    """Las que tienen proyectos, actividades, informes o personal, en el orden del plan anual."""
    filas = base.filas("""SELECT o.* FROM oficina o WHERE o.anulado_en IS NULL AND (
        EXISTS (SELECT 1 FROM programa x WHERE x.oficina_id = o.id AND x.anulado_en IS NULL)
        OR EXISTS (SELECT 1 FROM actividad x WHERE x.oficina_id = o.id AND x.anulado_en IS NULL)
        OR EXISTS (SELECT 1 FROM informe x WHERE x.oficina_id = o.id AND x.anulado_en IS NULL)
        OR EXISTS (SELECT 1 FROM responsable x WHERE x.oficina_id = o.id AND x.anulado_en IS NULL)) ORDER BY o.rowid""")
    lugar = {nombre: n for n, nombre in enumerate(OFICINAS)}
    return sorted((Oficina(f["id"], f["nombre"], bool(f["es_direccion"])) for f in filas), key=lambda o: lugar.get(o.nombre, len(lugar)))


def sugeridas(base: BaseDeDatos) -> list[str]:
    """Para elegir: las que ya se usan y las del plan anual."""
    return list(dict.fromkeys([*(o.nombre for o in con_algo(base)), *OFICINAS]))


def con_nombre(base: BaseDeDatos, nombre: str) -> str:
    """Su identificador. Si todavía no existe, la crea."""
    nombre = " ".join(nombre.split())
    fila = base.fila("SELECT id FROM oficina WHERE nombre = ?", (nombre,))
    return fila["id"] if fila else base.insertar("oficina", nombre=nombre, nombre_corto=nombre, es_direccion=int(nombre == DIRECCION))


# --- La que se ve en este equipo ---


def en_uso(base: BaseDeDatos) -> Oficina | None:
    """None: se ven todas. La Dirección también ve todas."""
    guardada = consultas.leer_configuracion(base, EN_USO)
    return next((o for o in con_algo(base) if o.id == guardada and not o.es_direccion), None)


def usar(base: BaseDeDatos, oficina_id: str | None) -> None:
    consultas.guardar_configuracion(base, EN_USO, oficina_id or "")


def de_responsable(base: BaseDeDatos, responsable_id: str | None) -> str | None:
    fila = base.fila("SELECT oficina_id FROM responsable WHERE id = ?", (responsable_id,))
    return fila["oficina_id"] if fila else None


def poner_a_responsable(base: BaseDeDatos, responsable_id: str, nombre: str) -> None:
    """Con el nombre vacío, ve lo de todas las oficinas."""
    with base.transaccion():
        base.modificar("responsable", responsable_id, {"oficina_id": con_nombre(base, nombre) if nombre.strip() else None},
                       accion="corregir", lote=nuevo_id())


# --- Organizar por primera vez ---


def por_organizar(base: BaseDeDatos) -> list[tuple[str, str, str]]:
    """Identificador, nombre y oficina propuesta de cada proyecto que no está en una de las oficinas del plan anual.

    Vacío si alguien ya lo revisó.
    """
    if consultas.leer_configuracion(base, REVISADAS):
        return []
    filas = base.filas("""SELECT p.id, p.nombre, o.nombre AS oficina FROM programa p LEFT JOIN oficina o ON o.id = p.oficina_id
                          WHERE p.anulado_en IS NULL ORDER BY p.creado_en, p.rowid""")
    return [(f["id"], f["nombre"], DE_QUE_OFICINA.get(f["nombre"], f["oficina"] or "")) for f in filas if f["oficina"] not in OFICINAS]


def organizar(base: BaseDeDatos, elegidas: dict[str, str]) -> str:
    """«elegidas» es la oficina de cada proyecto. El informe propio de un proyecto lo acompaña. Devuelve el lote."""
    lote = nuevo_id()
    with base.transaccion():
        for programa_id, nombre in elegidas.items():
            oficina_id = con_nombre(base, nombre)
            base.modificar("programa", programa_id, {"oficina_id": oficina_id}, accion="corregir", lote=lote)
            if base.fila("SELECT 1 FROM informe WHERE id = ?", (programa_id,)):
                base.modificar("informe", programa_id, {"oficina_id": oficina_id}, accion="corregir", lote=lote)
        consultas.guardar_configuracion(base, REVISADAS, "sí")
    return lote


def dejar_como_estan(base: BaseDeDatos) -> None:
    consultas.guardar_configuracion(base, REVISADAS, "sí")

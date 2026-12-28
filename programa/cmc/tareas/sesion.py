"""En qué equipo, en qué programa y con qué persona responsable se trabaja mientras el sistema está abierto."""

from cmc import rutas
from cmc.datos import consultas, oficinas, programas
from cmc.datos.base import BaseDeDatos


def reconocer_equipo(base: BaseDeDatos) -> bool:
    """Compara el código de este equipo con el que traen los datos.

    El código se guarda también fuera de los datos. Si no coinciden, los datos vienen de
    otro equipo: se les pone el de este y, como aquí nadie ha elegido programas, todos
    quedan ocultos. Devuelve True en ese caso.
    """
    archivo = rutas.archivo_de_equipo()
    codigo = archivo.read_text(encoding="utf-8").strip() if archivo.exists() else ""
    if not codigo:
        archivo.write_text(base.instalacion(), encoding="utf-8")
        return False
    if codigo == base.instalacion():
        return False
    consultas.guardar_configuracion(base, "instalacion", codigo)
    return True


def elegir_programa(base: BaseDeDatos) -> None:
    """Toma el último que se usó en este equipo o, si no hay, el primero. Puede no haber ninguno."""
    disponibles = [p.id for p in programas.a_la_vista(base)]
    ultimo = consultas.leer_configuracion(base, "programa")
    base.programa_id = ultimo if ultimo in disponibles else next(iter(disponibles), None)


def poner_programa(base: BaseDeDatos, programa_id: str | None) -> None:
    base.programa_id = programa_id
    if programa_id:
        consultas.guardar_configuracion(base, "programa", programa_id)


def poner_responsable(base: BaseDeDatos, responsable_id: str) -> None:
    base.responsable_id = responsable_id
    consultas.guardar_configuracion(base, "responsable", responsable_id)
    if suya := oficinas.de_responsable(base, responsable_id):   # se empieza viendo lo de su oficina
        oficinas.usar(base, suya)

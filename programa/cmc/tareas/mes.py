"""Cómo va el mes de un proyecto y la preparación de todos sus documentos en un solo paso."""

from dataclasses import dataclass, field

from cmc import rutas
from cmc.datos import actividades, archivos, consultas, programas
from cmc.datos.base import BaseDeDatos
from cmc.documentos.informe import campos_de
from cmc.reglas import calendario
from cmc.tareas import emitir


@dataclass(frozen=True)
class EstadoDelMes:
    con_clases: list[consultas.Grupo] = field(default_factory=list)
    sin_planilla: list[consultas.Grupo] = field(default_factory=list)
    informe_creado: bool = False
    incompletas: list[actividades.EnLista] = field(default_factory=list)   # de cualquier mes


def estado(base: BaseDeDatos, programa: programas.Programa, anio: int, mes: int) -> EstadoDelMes:
    with programas.usando(base, programa.id):
        con_clases = [g for g in consultas.grupos(base, anio) if calendario.dias_de_clase(anio, mes, g.dia_semana, g.inicio, g.fin)
                      ] if programa.usa("planilla") else []
        creadas = {codigo for d in consultas.documentos_del_mes(base, "planilla", anio, mes) for codigo in emitir.grupos_de(d.referencia)}
        return EstadoDelMes(
            con_clases, [g for g in con_clases if g.codigo not in creadas], bool(consultas.documentos_del_mes(base, "informe", anio, mes)),
            [a for a in actividades.todas(base, programa.id) if a.faltan] if programa.usa("actividades") else [])


def textos_del_informe(base: BaseDeDatos, anio: int, mes: int) -> dict[str, str]:
    """Lo escrito en el mes y, donde no hay nada, lo que el sistema propone."""
    return emitir.valores_sugeridos(base, anio, mes) | consultas.leer_borrador(base, anio, mes)


def vacios_del_informe(base: BaseDeDatos, anio: int, mes: int) -> list[str]:
    """Los datos propios del informe que nadie ha escrito."""
    escritos = textos_del_informe(base, anio, mes)
    return [c.descripcion for c in campos_de(rutas.carpeta_de_plantillas() / "informe.docx")
            if c.clase in ("dato", "narrativa") and not escritos.get(c.etiqueta, "").strip()]


def crear_informe(base: BaseDeDatos, anio: int, mes: int) -> emitir.Emitido:
    """El informe con lo que ya está guardado de ese mes, sin pasar por su pantalla."""
    programa = programas.leer(base)
    fotos, planillas = (
        [archivos.ubicacion(i) for i in consultas.imagenes_del_informe(base, anio, mes, clase)] if programa.usa(parte) else []
        for clase, parte in (("foto", "fotos"), ("planilla", "firmadas")))
    return emitir.emitir_informe(base, anio, mes, textos_del_informe(base, anio, mes), fotos, planillas)


def crear_planillas(base: BaseDeDatos, grupos: list, anio: int, mes: int, juntas: bool) -> tuple[list[emitir.Emitido], list[str]]:
    """Las planillas creadas y, de las que no se pudieron, la explicación."""
    elabora, revisa = (consultas.leer_configuracion(base, f"planilla_{quien} {base.programa_id}") for quien in ("elabora", "revisa"))
    creadas, fallas = [], []
    for tanda in [grupos] if juntas and grupos else [[g] for g in grupos]:
        try:
            creadas.append(emitir.emitir_planilla(base, tanda, anio, mes, elabora, revisa))
        except (ValueError, emitir.ErrorDePlantilla, OSError) as error:
            fallas.append(f"•  {', '.join(g.codigo for g in tanda)}: {error}")
    return creadas, fallas


def mes_anterior_escrito(base: BaseDeDatos, anio: int, mes: int) -> tuple[int, int] | None:
    """El último mes antes de ese en que se escribió algo del informe."""
    fila = base.fila("""SELECT anio, mes FROM borrador_informe WHERE programa_id = ? AND anio * 12 + mes < ? AND campo <> ?
                        ORDER BY anio DESC, mes DESC""", (base.programa_id, anio * 12 + mes, emitir.FUERA))
    return (fila["anio"], fila["mes"]) if fila else None

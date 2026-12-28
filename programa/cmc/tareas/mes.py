"""Cómo va el mes de un proyecto y la preparación de todos sus documentos en un solo paso."""

from dataclasses import dataclass, field
from datetime import date, time

from cmc import rutas
from cmc.datos import actividades, archivos, asistencia, consultas, informes, programas
from cmc.datos.base import BaseDeDatos
from cmc.documentos.informe import Campo, campos_de
from cmc.reglas import calendario
from cmc.reglas.actividades import DATOS
from cmc.reglas.periodos import Periodo
from cmc.tareas import emitir


@dataclass(frozen=True)
class EstadoDelMes:
    con_clases: list[consultas.Grupo] = field(default_factory=list)
    sin_planilla: list[consultas.Grupo] = field(default_factory=list)
    informe_creado: bool = False
    incompletas: list[actividades.EnLista] = field(default_factory=list)     # de cualquier mes
    por_confirmar: list[actividades.EnLista] = field(default_factory=list)   # planificadas cuya fecha ya pasó


@dataclass(frozen=True)
class Paso:
    """Un dato que falta y el lugar donde se escribe."""
    donde: str               # «Actividad «Taller de costura»» o «Informe de febrero de 2027»
    dato: str
    clave: str               # la etiqueta del informe o la clave del dato mínimo de la actividad
    actividad_id: str = ""
    mes: tuple[int, int] = ()


@dataclass(frozen=True)
class DeHoy:
    dicho: str
    programa_id: str
    actividad_id: str = ""   # vacío si es una clase


def estado(base: BaseDeDatos, programa: programas.Programa, anio: int, mes: int) -> EstadoDelMes:
    with programas.usando(base, programa.id):
        con_clases = [g for g in consultas.grupos(base, anio) if calendario.dias_de_clase(anio, mes, g.dia_semana, g.inicio, g.fin)
                      ] if programa.usa("planilla") else []
        creadas = {codigo for d in consultas.documentos_del_mes(base, "planilla", anio, mes) for codigo in emitir.grupos_de(d.referencia)}
        todas = actividades.todas(base, programa.id) if programa.usa("actividades") else []
        return EstadoDelMes(
            con_clases, [g for g in con_clases if g.codigo not in creadas], bool(consultas.documentos_del_mes(base, "informe", anio, mes)),
            [a for a in todas if a.faltan], [a for a in todas if a.estado == "Por confirmar"])


def hoy(base: BaseDeDatos, visibles: list[programas.Programa], dia: date) -> list[DeHoy]:
    """Las clases y las actividades de ese día, en orden de hora. Las actividades sin hora van al final."""
    hallado = []
    for programa in visibles:
        if programa.usa("grupos"):
            with programas.usando(base, programa.id):
                hallado += [(g.hora_inicio, DeHoy(f"Sesión del grupo {g.codigo}, de {calendario.hora_en_texto(g.hora_inicio)} a "
                                                  f"{calendario.hora_en_texto(g.hora_fin)}", programa.id)) for g in consultas.grupos(base, dia.year)
                            if any(not s.suspendida for s in asistencia.sesiones(base, g, dia, dia))]
        if programa.usa("actividades"):
            hallado += [(time.max, DeHoy(f"{'Planificado' if a.planificada else 'Actividad'}: {a.titulo}" + (f", en {a.lugares}" if a.lugares else ""),
                                         programa.id, a.id))
                        for a in actividades.todas(base, programa.id) if any(desde <= dia <= hasta for desde, hasta in a.dias)]
    return [uno for _, uno in sorted(hallado, key=lambda par: par[0])]


def por_completar(base: BaseDeDatos, programa: programas.Programa, anio: int, mes: int, del_mes: bool) -> list[Paso]:
    """Todo lo que falta, dato por dato. Con «del_mes», solo lo del informe de ese mes; sin él, las actividades de cualquier fecha."""
    como_va = estado(base, programa, anio, mes)
    with programas.usando(base, programa.id):
        del_informe = _campos_vacios(base, anio, mes) if del_mes and programa.usa("informe") else []
    pasos = [Paso(f"Informe de {calendario.MESES[mes - 1]} de {anio}", c.descripcion, c.etiqueta, mes=(anio, mes)) for c in del_informe]
    de_ese_mes = lambda a: a.desde and (a.desde.year, a.desde.month) <= (anio, mes) <= (a.hasta.year, a.hasta.month)  # noqa: E731
    for a in como_va.por_confirmar:
        if not del_mes or de_ese_mes(a):
            pasos.append(Paso(f"Actividad «{a.titulo}»", "ya pasó su fecha. Indique si se realizó, o cambie la fecha", "estado", a.id))
    for a in como_va.incompletas:
        if not del_mes or de_ese_mes(a):
            pasos += [Paso(f"Actividad «{a.titulo}»", DATOS[clave], clave, a.id) for clave in a.faltan]
    return pasos


def textos_del_informe(base: BaseDeDatos, anio: int, mes: int) -> dict[str, str]:
    """Lo escrito en el mes y, donde no hay nada, lo que el sistema propone."""
    return emitir.valores_sugeridos(base, anio, mes) | consultas.leer_borrador(base, anio, mes)


def vacios_del_informe(base: BaseDeDatos, anio: int, mes: int) -> list[str]:
    """Los datos propios del informe que nadie ha escrito."""
    return [c.descripcion for c in _campos_vacios(base, anio, mes)]


def _campos_vacios(base: BaseDeDatos, anio: int, mes: int) -> list[Campo]:
    escritos = textos_del_informe(base, anio, mes)
    return [c for c in campos_de(rutas.carpeta_de_plantillas() / "informe.docx")
            if c.clase in ("proyecto", "dato", "narrativa") and not escritos.get(c.etiqueta, "").strip()]


def crear_informe(base: BaseDeDatos, anio: int, mes: int) -> emitir.Emitido:
    """El informe con lo que ya está guardado de ese mes, sin pasar por su pantalla."""
    suyos = informes.sus_programas(base)
    fotos, planillas = (
        [archivos.ubicacion(i) for i in consultas.imagenes_del_informe(base, anio, mes, clase)] if any(p.usa(parte) for p in suyos) else []
        for clase, parte in (("foto", "fotos"), ("planilla", "firmadas")))
    return emitir.emitir_informe(base, anio, mes, textos_del_informe(base, anio, mes), fotos, planillas)


def textos_del_periodo(base: BaseDeDatos, periodo: Periodo) -> dict[str, str]:
    """Lo escrito en los informes de sus meses, reunido. De los datos cortos vale el último; la redacción lleva la de cada mes."""
    escritos = {mes: consultas.leer_borrador(base, *mes) for mes in periodo.meses}
    juntos = emitir.valores_sugeridos(base, periodo.hasta.year, periodo.hasta.month, periodo)
    for etiqueta in dict.fromkeys(e for borrador in escritos.values() for e in borrador):
        por_mes = {mes: b[etiqueta].strip() for mes, b in escritos.items() if b.get(etiqueta, "").strip()}
        if etiqueta == emitir.FUERA:
            juntos[etiqueta] = " ".join(sorted({c for codigos in por_mes.values() for c in codigos.split()}))
        elif etiqueta in ("dato.dias_clase", "dato.horarios"):
            continue   # se calculan con todo el período
        elif etiqueta.startswith("narrativa.") and len(set(por_mes.values())) > 1:
            juntos[etiqueta] = "\n".join(f"{calendario.MESES[mes - 1].capitalize()} de {anio}: {dicho}" for (anio, mes), dicho in por_mes.items())
        elif por_mes:
            juntos[etiqueta] = list(por_mes.values())[-1]
    return juntos


def crear_informe_de_periodo(base: BaseDeDatos, periodo: Periodo) -> emitir.Emitido:
    """Reúne lo de sus meses: actividades, cantidades, textos, fotos y planillas firmadas."""
    suyos, imagenes = informes.sus_programas(base), {}
    for clase, parte in (("foto", "fotos"), ("planilla", "firmadas")):
        todas = [i for mes in periodo.meses for i in consultas.imagenes_del_informe(base, *mes, clase)] if any(p.usa(parte) for p in suyos) else []
        imagenes[clase] = [archivos.ubicacion(i) for i in {i.huella: i for i in todas}.values()]
    return emitir.emitir_informe(base, periodo.hasta.year, periodo.hasta.month, textos_del_periodo(base, periodo), imagenes["foto"], imagenes["planilla"], periodo)


def crear_planillas(base: BaseDeDatos, grupos: list, anio: int, mes: int, juntas: bool) -> tuple[list[emitir.Emitido], list[str]]:
    """Las planillas creadas y, de las que no se pudieron, la explicación."""
    creadas, fallas = [], []
    for tanda in [grupos] if juntas and grupos else [[g] for g in grupos]:
        try:
            creadas.append(emitir.emitir_planilla(base, tanda, anio, mes, *emitir.firmas_de_la_planilla(base)))
        except (ValueError, emitir.ErrorDePlantilla, OSError) as error:
            fallas.append(f"•  {', '.join(g.codigo for g in tanda)}: {error}")
    return creadas, fallas


def mes_anterior_escrito(base: BaseDeDatos, anio: int, mes: int) -> tuple[int, int] | None:
    """El último mes antes de ese en que se escribió algo del informe."""
    fila = base.fila("""SELECT anio, mes FROM borrador_informe WHERE informe_id = ? AND anio * 12 + mes < ? AND campo <> ?
                        ORDER BY anio DESC, mes DESC""", (consultas.informe_en_uso(base), anio * 12 + mes, emitir.FUERA))
    return (fila["anio"], fila["mes"]) if fila else None

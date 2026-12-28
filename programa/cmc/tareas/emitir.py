"""Tareas que producen un documento: la planilla de un grupo y el informe del mes.

Cada vez que se genera, se guarda una versión nueva y la anterior queda intacta.
"""

import re
from dataclasses import dataclass, replace
from pathlib import Path

from cmc import rutas
from cmc.datos import actividades, archivos, asistencia, consultas, informes, programas
from cmc.datos.base import BaseDeDatos
from cmc.documentos.informe import PUESTOS, ActividadDelInforme, admite_actividades, llenar_informe
from cmc.documentos.paquete import ErrorDePlantilla
from cmc.documentos.planilla import PUESTO_ELABORA, PUESTO_REVISA, DatosDePlanilla, LineaDePlanilla, llenar_planilla
from cmc.documentos.planilla_de_actividad import Asistente, DatosDeActividad, llenar_planilla_de_actividad
from cmc.reglas import calendario, textos_del_informe
from cmc.reglas.actividades import HOJAS, lo_que_pide
from cmc.reglas.periodos import Periodo, del_mes


@dataclass(frozen=True)
class Emitido:
    archivo: Path
    version: int
    aviso: str


FIRMAS = (("planilla_elabora", ""), ("planilla_revisa", ""), ("planilla_elabora_puesto", PUESTO_ELABORA), ("planilla_revisa_puesto", PUESTO_REVISA))


def grupos_de(referencia: str) -> list[str]:
    """Los grupos que lleva una planilla: «L1, M1 2027-02» es de L1 y de M1."""
    return referencia.rsplit(" ", 1)[0].split(", ")


def referencia_de_informe(periodo: Periodo) -> str:
    """«2027-02» si es de un mes; si no, sus dos fechas."""
    return f"{periodo.desde:%Y-%m}" if periodo.es_un_mes else f"{periodo.desde} a {periodo.hasta}"


def emitir_planilla(base: BaseDeDatos, grupos: consultas.Grupo | list[consultas.Grupo], anio: int, mes: int,
                    elaborado_por: str = "", revisado_por: str = "", puesto_elabora: str = PUESTO_ELABORA,
                    puesto_revisa: str = PUESTO_REVISA, con_asistencia: bool = True) -> Emitido:
    """La planilla de un grupo o, con una lista, un solo archivo con la de todos.

    Con «con_asistencia», lleva la X de lo que ya se registró. Lo demás queda en blanco, para completarlo a mano.
    """
    grupos = grupos if isinstance(grupos, list) else [grupos]
    datos = [_datos_de_planilla(base, g, anio, mes, (elaborado_por, revisado_por, puesto_elabora, puesto_revisa), con_asistencia) for g in grupos]
    referencia = f"{', '.join(g.codigo for g in grupos)} {anio}-{mes:02d}"
    hojas = 0

    def crear(destino):
        nonlocal hojas
        hojas = llenar_planilla(rutas.carpeta_de_plantillas() / "planilla.xlsx", destino, *datos)

    # Con muchos grupos, el nombre del archivo sería demasiado largo.
    corto = referencia if len(referencia) <= 60 else f"de {len(grupos)} grupos {anio}-{mes:02d}"
    archivo, version = _guardar_version(base, "planilla", referencia, "Planilla", ".xlsx", anio, crear, corto)
    personas = sum(len(d.lineas) for d in datos)
    aviso = (f"{f'{len(grupos)} grupos, ' if len(grupos) > 1 else ''}{personas} {'persona' if personas == 1 else 'personas'} "
             f"en {hojas} {'hoja' if hojas == 1 else 'hojas'}.")
    if hojas > len(grupos):
        aviso += " El encabezado de la primera hoja de cada grupo cuenta a todas sus personas."
    if equis := sum(len(linea.semanas) for d in datos for linea in d.lineas):
        aviso += f" Lleva {equis} {'asistencia registrada' if equis == 1 else 'asistencias registradas'}."
    if no_cupieron := sum(d.no_cupieron for d in datos):
        aviso += f" La planilla solo tiene cinco semanas: {no_cupieron} {'sesión' if no_cupieron == 1 else 'sesiones'} más no se pudieron copiar."
    return Emitido(archivo, version, aviso)


def firmas_de_la_planilla(base: BaseDeDatos) -> list[str]:
    """Lo último que se escribió en este proyecto: quien elabora, quien revisa y sus puestos."""
    return [consultas.leer_configuracion(base, f"{clave} {base.programa_id}", si_falta) for clave, si_falta in FIRMAS]


def recordar_firmas(base: BaseDeDatos, firmas: list[str]) -> None:
    for (clave, _), escrito in zip(FIRMAS, firmas):
        consultas.guardar_configuracion(base, f"{clave} {base.programa_id}", escrito)


def _datos_de_planilla(base, grupo: consultas.Grupo, anio: int, mes: int, firmas: tuple, con_asistencia: bool) -> DatosDePlanilla:
    """«firmas»: quien elabora, quien revisa y el puesto de cada uno."""
    fechas = calendario.dias_de_clase(anio, mes, grupo.dia_semana, grupo.inicio, grupo.fin)
    if not fechas:
        raise ValueError(f"El grupo {grupo.codigo} no tiene sesiones en {calendario.MESES[mes - 1]} de {anio}.")
    fin_de_mes = calendario.ultimo_dia(anio, mes)
    asistio, no_cupieron = asistencia.para_la_planilla(base, grupo, calendario.primer_dia(anio, mes), fin_de_mes) if con_asistencia else ({}, 0)
    alumnos = consultas.alumnos_del_grupo(base, grupo.id, calendario.primer_dia(anio, mes), fin_de_mes)
    semanas, dias, horas = duracion(grupo, fechas)

    return DatosDePlanilla(
        curso=grupo.nombre_curso, nivel=grupo.nivel, lugar=grupo.lugar,
        dia=calendario.DIAS[grupo.dia_semana].capitalize(),
        # La planilla ya tiene sus casillas AM y PM; aquí va solo la hora.
        horario=" a ".join(f"{h.hour % 12 or 12}:{h.minute:02d}" for h in (grupo.hora_inicio, grupo.hora_fin)),
        mes=calendario.MESES[mes - 1].capitalize(), anio=anio,
        es_de_manana=grupo.hora_inicio.hour < 12,
        es_de_tarde=(grupo.hora_fin.hour, grupo.hora_fin.minute) > (12, 0),
        semanas=semanas, dias=dias, horas=f"{horas:g} horas" if horas else "",
        municipio=grupo.municipio, departamento=grupo.departamento, responsable=grupo.responsable,
        grupo=grupo.codigo,
        hombres=grupo.hombres, mujeres=grupo.mujeres,
        elaborado_por=firmas[0], revisado_por=firmas[1], puesto_elabora=firmas[2], puesto_revisa=firmas[3],
        lineas=[
            LineaDePlanilla(
                a.nombre_completo, calendario.edad(a.nacimiento, fin_de_mes) if a.nacimiento else None,
                a.sexo, a.comunidad_linguistica, a.nacionalidad, a.etnia, tuple(sorted(asistio.get(a.id, ()))),
            )
            for a in alumnos
        ],
        no_cupieron=no_cupieron,
    )


def emitir_planilla_de_actividad(base: BaseDeDatos, a: actividades.Actividad, fechas: list[actividades.Fecha],
                                 con_nombres: bool, lineas: int = 15, grupo_meta: str = "",
                                 responsables: str = "") -> Emitido:
    """Un archivo con una planilla por fecha: con los nombres de su lista o vacía, para llenarla a mano."""
    if not fechas:
        raise ValueError("La actividad no tiene ninguna fecha.")
    datos = [DatosDeActividad(a.titulo, grupo_meta, responsables, _fecha_corta(f), _asistentes(base, a, f) if con_nombres else [],
                              lineas, f"{f.dia:%d-%m-%Y}") for f in fechas]
    hojas = 0

    def crear(destino):
        nonlocal hojas
        hojas = llenar_planilla_de_actividad(rutas.carpeta_de_plantillas() / "planilla_actividad.xlsx", destino, *datos)

    archivo, version = _guardar_version(base, "actividad", a.codigo, "Planilla", ".xlsx", fechas[0].dia.year, crear,
                                        f"{a.titulo[:50].strip()} ({a.codigo})")
    nombres = f" y {sum(len(d.asistentes) for d in datos)} nombres" if con_nombres else " para llenar a mano"
    return Emitido(archivo, version, f"Tiene {hojas} {'hoja' if hojas == 1 else 'hojas'}{nombres}.")


def _fecha_corta(f: actividades.Fecha) -> str:
    return f"{f.dia:%d/%m/%Y}" + (f" al {f.hasta:%d/%m/%Y}" if f.hasta else "")


def _asistentes(base, a: actividades.Actividad, f: actividades.Fecha) -> list[Asistente]:
    return [Asistente(p["nombre"], p["documento"], p["nacionalidad"] or "",
                      calendario.edad(p["nacimiento"], f.dia) if p["nacimiento"] else None,
                      p["sexo"], p["etnia"] or "", p["comunidad_linguistica"])
            for p in actividades.datos_de_personas(base, actividades.para_la_planilla(base, a, f))]


def duracion(grupo: consultas.Grupo, fechas_del_mes: list) -> tuple:
    """Semanas, días y horas del encabezado: las del mes, las de todo el curso o las escritas."""
    if grupo.duracion == "escrita":
        return grupo.semanas, grupo.dias, grupo.horas
    fechas = fechas_del_mes if grupo.duracion == "mes" else calendario.clases_entre(
        grupo.dia_semana, grupo.inicio, grupo.fin)
    # Hay una clase por semana: las semanas y los días son los mismos.
    return len(fechas), len(fechas), calendario.minutos_entre(grupo.hora_inicio, grupo.hora_fin) * len(fechas) / 60


def lo_ocurrido(base: BaseDeDatos, periodo: Periodo) -> asistencia.Ocurrido:
    """Los grupos y las personas de todos los proyectos del informe."""
    return asistencia.ocurrido(base, informes.sus_programas(base), periodo.desde, periodo.hasta)


def valores_calculados(base: BaseDeDatos, anio: int, mes: int, periodo: Periodo | None = None) -> dict[str, str]:
    """Datos del informe que salen de los registros. Con «periodo», de esas fechas en lugar del mes."""
    periodo = periodo or del_mes(anio, mes)
    fecha = _fecha_del_informe(periodo)
    if not any(p.usa("grupos") for p in informes.sus_programas(base)):
        return fecha  # sin grupos no hay de dónde contar: las cifras se escriben a mano en el Word
    hubo = lo_ocurrido(base, periodo)
    return fecha | {"calc.grupos_mes": str(len(hubo.grupos)), "calc.beneficiados_mes": str(hubo.personas)}


def _fecha_del_informe(periodo: Periodo) -> dict[str, str]:
    """Lo que va donde la plantilla dice el mes y el año: «enero a marzo» y «2027»."""
    nombre, anio = periodo.nombre, f" de {periodo.hasta.year}"
    return {"calc.mes_informe": nombre.removesuffix(anio) if nombre.endswith(anio) and nombre.count(" de ") == 1 else nombre, "calc.anio_informe": str(periodo.hasta.year)}


def valores_sugeridos(base: BaseDeDatos, anio: int, mes: int, periodo: Periodo | None = None) -> dict[str, str]:
    """Textos que el sistema propone y la persona puede cambiar."""
    activos = lo_ocurrido(base, periodo or del_mes(anio, mes)).grupos
    dias = [calendario.DIAS[d] for d in sorted({g.dia_semana for g in activos})]
    horarios = [
        f"{calendario.hora_en_texto(i)} a {calendario.hora_en_texto(f)}"
        for i, f in sorted({(g.hora_inicio, g.hora_fin) for g in activos})
    ]
    informe = informes.leer(base)
    puestos = {clave: consultas.leer_configuracion(base, f"{clave} {informe.id}", si_falta) for clave, si_falta in PUESTOS.items()}
    del_proyecto = textos_del_informe.propuestos(informe.nombre)
    escritos = {f["clave"].split(" ", 1)[0]: f["valor"] for f in base.filas(
        "SELECT clave, valor FROM configuracion WHERE clave LIKE 'proyecto.%' AND clave LIKE ?", (f"% {informe.id}",))}
    return puestos | del_proyecto | escritos | {"dato.dias_clase": calendario.unir_en_frase(dias), "dato.horarios": calendario.unir_en_frase(horarios)}


def recordar_lo_del_proyecto(base: BaseDeDatos, escritos: dict[str, str]) -> None:
    """Los puestos y los textos del proyecto se proponen en los meses siguientes."""
    for clave, escrito in escritos.items():
        if (clave in PUESTOS or clave.startswith("proyecto.")) and escrito.strip():
            consultas.guardar_configuracion(base, f"{clave} {consultas.informe_en_uso(base)}", escrito.strip())


FUERA = "actividades.fuera"  # en el borrador del mes: códigos de las actividades que no se incluyen


def actividades_del_informe(base: BaseDeDatos, periodo: Periodo, escritos: dict[str, str]) -> list[ActividadDelInforme]:
    fuera = escritos.get(FUERA, "").split()
    return [_para_el_informe(d) for d in actividades.del_informe(base, consultas.informe_en_uso(base), periodo) if d.actividad.codigo not in fuera]


def _para_el_informe(d: actividades.DelMes) -> ActividadDelInforme:
    a = d.actividad
    medios = (["fotografías"] if d.fotos else []) + [f"{HOJAS[h].lower()} firmada" if h != "otro" else "otros documentos" for h in d.hojas]
    valores = {
        "descripcion": a.titulo.rstrip(" .") + (f". {a.descripcion}" if a.descripcion else ""),
        "fecha": calendario.unir_en_frase([_fecha_corta(f) + (f" ({f.observaciones[0].lower()}{f.observaciones[1:]})" if f.observaciones else "")
                                           for f in d.fechas]),
        "lugar": calendario.unir_en_frase(list(dict.fromkeys(f.lugar for f in d.fechas if f.lugar))),
        "beneficiados": "" if d.personas is None else (
            ("aproximadamente " if a.estimada and a.forma == "cantidad" else "")
            + f"{d.personas} {'persona' if d.personas == 1 else 'personas'}"),
        "medios": calendario.unir_en_frase(medios).capitalize(),
    }
    for clave, dato in (("lugar", "lugar"), ("beneficiados", "personas"), ("medios", "comprobante")):
        if not valores[clave] and dato in a.no_consta:
            valores[clave] = "No consta"
        elif not valores[clave] and dato not in lo_que_pide(a.tipo):
            valores[clave] = "No aplica"
    return ActividadDelInforme(valores, [archivos.ubicacion(f) for f in d.fotos],
                                [(HOJAS[x.clase], archivos.ubicacion(x.imagen)) for x in d.firmadas])


def emitir_informe(base: BaseDeDatos, anio: int, mes: int, escritos: dict[str, str],
                   fotos: list[Path], planillas: list[Path], periodo: Periodo | None = None) -> Emitido:
    """El informe de un mes o, con «periodo», el de esas fechas."""
    # Lo calculado va al final: nadie puede cambiarlo por accidente.
    valores = escritos | valores_calculados(base, anio, mes, periodo)
    if periodo is None:   # lo de un período se reunió de sus meses: no hay nada nuevo que recordar
        recordar_lo_del_proyecto(base, escritos)
    periodo = periodo or del_mes(anio, mes)
    plantilla = rutas.carpeta_de_plantillas() / "informe.docx"
    incluidas = actividades_del_informe(base, periodo, escritos)
    faltan = []

    def crear(destino):
        faltan.extend(llenar_informe(plantilla, destino, valores, fotos, planillas, incluidas, consultas.color_de_los_espacios(base)))

    archivo, version = _guardar_version(base, "informe", referencia_de_informe(periodo), "Informe", ".docx", periodo.hasta.year, crear)
    propios = [e for e in faltan if not e.startswith("externo.")]
    aviso = (f"Quedaron {len(propios)} campos suyos y {len(faltan) - len(propios)} de otras oficinas "
             "sin llenar. En el Word los suyos aparecen entre corchetes y los ajenos en blanco, resaltados." if faltan else "Todos los campos están llenos.")
    if incluidas:
        cuantas = "1 actividad" if len(incluidas) == 1 else f"{len(incluidas)} actividades"
        aviso = (f"Incluye {cuantas}. {aviso}" if admite_actividades(plantilla) else
                 f"{aviso} No se incluyó {cuantas}: la plantilla del informe que se usa en este equipo no tiene espacio para actividades.")
    return Emitido(archivo, version, aviso)


def _guardar_version(base, tipo, referencia, titulo, extension, anio, crear, corto="") -> tuple[Path, int]:
    """Crea el archivo con «crear» y lo anota en la base como una versión nueva."""
    version = consultas.siguiente_version(base, tipo, referencia)
    propia = "Actividades" if tipo == "actividad" else _carpeta_de(informes.leer(base).nombre if tipo == "informe" else programas.leer(base).nombre)
    carpeta = rutas.carpeta_de_documentos() / propia / str(anio)
    nombre = re.sub(r'[<>:"/\\|?*]', "-", f"{titulo} {corto or referencia}")
    archivo = carpeta / f"{nombre} v{version}{extension}"
    while archivo.exists():  # por si quedó un archivo con ese nombre que la base no conoce
        version += 1
        archivo = carpeta / f"{nombre} v{version}{extension}"
    crear(archivo)
    huella = archivos.huella_de(archivo)
    relativa = archivo.relative_to(rutas.carpeta_de_datos()).as_posix()
    consultas.registrar_documento(base, tipo, referencia, version, relativa, huella)
    return archivo, version


def _carpeta_de(nombre: str) -> str:
    """Cada proyecto y cada informe tienen su carpeta, para que no se mezclen los documentos."""
    return re.sub(r'[<>:"/\\|?*]', "-", nombre).strip(" .")


# --- Documentos ya creados ----------------------------------------------------------


@dataclass(frozen=True)
class Existente:
    """Un documento creado antes y cómo está hoy su archivo."""

    archivo: Path
    referencia: str
    version: int
    creado_en: str
    falta: bool
    editado: bool     # alguien lo cambió en Word o Excel después de crearlo
    es_pdf: bool = False


def documentos_del_mes(base: BaseDeDatos, tipo: str, anio: int, mes: int) -> list[Existente]:
    return _con_sus_pdf(base, tipo, f"%{anio}-{mes:02d}", consultas.documentos_del_mes(base, tipo, anio, mes))


def informes_de_periodo(base: BaseDeDatos) -> list[Existente]:
    """Los del informe en uso que no son de un solo mes."""
    return _con_sus_pdf(base, "informe", "% a %", consultas.informes_de_periodo(base))


def documentos_de_actividad(base: BaseDeDatos, codigo: str) -> list[Existente]:
    return _con_sus_pdf(base, "actividad", codigo, consultas.documentos_de_actividad(base, codigo))


def anotar_pdf(base: BaseDeDatos, tipo: str, referencia: str, archivo: Path) -> None:
    """Para que el PDF aparezca en la lista de documentos."""
    consultas.registrar_pdf(base, tipo, referencia, archivo.relative_to(rutas.carpeta_de_datos()).as_posix(),
                            archivos.huella_de(archivo))


def _con_sus_pdf(base, tipo: str, referencia: str, documentos: list) -> list[Existente]:
    """Los documentos y los PDF, del más nuevo al más antiguo. Un PDF que ya no está no se muestra: se crea otra vez."""
    pdf = [replace(d, es_pdf=True, editado=False)
           for d in _como_estan(consultas.pdf_creados(base, tipo, referencia)) if not d.falta]
    return sorted(pdf + _como_estan(documentos), key=lambda d: d.creado_en, reverse=True)


def _como_estan(documentos: list[consultas.DocumentoEmitido]) -> list[Existente]:
    lista = []
    for d in documentos:
        archivo = rutas.carpeta_de_datos() / d.archivo
        existe = archivo.is_file()
        try:
            editado = existe and archivos.huella_de(archivo) != d.huella
        except OSError:  # está abierto en Office en este momento
            editado = True
        lista.append(Existente(archivo, d.referencia, d.version, d.creado_en, not existe, editado))
    return lista

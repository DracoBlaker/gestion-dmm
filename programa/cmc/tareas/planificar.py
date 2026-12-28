"""La planificación de una semana, un mes u otro período: qué hay cada día, dónde, a qué hora y con qué."""

from dataclasses import dataclass, field
from datetime import date, time, timedelta
from pathlib import Path

from cmc.datos import actividades, asistencia, consultas, feriados, oficinas, programas
from cmc.datos.base import BaseDeDatos
from cmc.documentos.planificacion import Encabezado, Renglon, escribir_planificacion
from cmc.reglas import calendario
from cmc.reglas.periodos import Periodo

# Lo que va arriba del documento. Se escribe una vez y se recuerda para cada oficina.
DATOS = {"institucion": "Institución", "direccion": "Dirección", "oficina": "Oficina", "encargado": "Persona encargada"}


@dataclass(frozen=True)
class Opciones:
    """Qué se incluye además de lo que está en planificación."""

    realizadas: bool = True
    sesiones: bool = True
    feriados: bool = True
    dias_vacios: bool = True     # en la semanal, de lunes a viernes aunque no haya nada


@dataclass
class _DelDia:
    dia: date
    cosas: list[tuple] = field(default_factory=list)   # hora para ordenar y su renglón


def renglones(base: BaseDeDatos, periodo: Periodo, programa_id: str | None, que: Opciones) -> list[Renglon]:
    """Uno por actividad, sesión o feriado, por fecha y hora. Con «programa_id», solo lo de ese proyecto; si no, lo de la oficina en uso."""
    por_dia = {periodo.desde + timedelta(days=n): _DelDia(periodo.desde + timedelta(days=n)) for n in range((periodo.hasta - periodo.desde).days + 1)}
    if que.feriados:
        for dia, nombre in feriados.entre(base, periodo.desde, periodo.hasta).items():
            por_dia[dia].cosas.append((time.min, Renglon(dia, nombre, asueto=True)))
    for a in _las_actividades(base, programa_id):
        if a.planificada or que.realizadas:
            _agregar_actividad(base, por_dia, actividades.leer(base, a.id), periodo)
    if que.sesiones:
        for p in _los_proyectos(base, programa_id):
            _agregar_sesiones(base, por_dia, p, periodo, "" if programa_id else f" de {p.nombre}")
    semanal = (periodo.hasta - periodo.desde).days < 7
    lista = []
    for uno in por_dia.values():
        lista += [renglon for _, renglon in sorted(uno.cosas, key=lambda c: c[0])]
        if not uno.cosas and que.dias_vacios and semanal and uno.dia.weekday() < 5:
            lista.append(Renglon(uno.dia, ""))
    return lista


def _las_actividades(base, programa_id: str | None) -> list[actividades.EnLista]:
    oficina = None if programa_id else oficinas.en_uso(base)
    return [a for a in actividades.todas(base, programa_id) if oficina is None or a.oficina_id == oficina.id]


def _los_proyectos(base, programa_id: str | None) -> list[programas.Programa]:
    oficina = oficinas.en_uso(base)
    return [p for p in programas.a_la_vista(base) if p.usa("grupos") and (p.id == programa_id if programa_id else oficina is None or p.oficina == oficina.nombre)]


def _agregar_actividad(base, por_dia: dict, a: actividades.Actividad, periodo: Periodo) -> None:
    """Un período de varios días aparece una vez, en su primer día dentro de la planificación, con hasta cuándo dura."""
    for f in a.fechas:
        desde, hasta = max(f.dia, periodo.desde), min(f.hasta or f.dia, periodo.hasta)
        if desde > hasta:
            continue
        titulo = a.titulo + (f" (hasta el {f.hasta:%d/%m/%Y})" if f.hasta else "")
        por_dia[desde].cosas.append((f.inicio or time.max, Renglon(desde, titulo, f.lugar or a.lugar, _horario(f.inicio, f.fin), a.recursos, a.vehiculo)))


def _agregar_sesiones(base, por_dia: dict, p: programas.Programa, periodo: Periodo, de_cual: str) -> None:
    grupos = {g.id: g for anio in range(periodo.desde.year, periodo.hasta.year + 1) for g in consultas.grupos(base, anio, p.id)}
    for g in grupos.values():
        for s in asistencia.sesiones(base, g, periodo.desde, periodo.hasta):
            if not s.suspendida:
                por_dia[s.fecha].cosas.append((g.hora_inicio, Renglon(
                    s.fecha, f"Sesión del grupo {g.codigo}{de_cual}" + (f": {s.tema}" if s.tema else ""), g.lugar, _horario(g.hora_inicio, g.hora_fin))))


def _horario(inicio: time | None, fin: time | None) -> str:
    if not inicio:
        return ""
    return calendario.hora_en_texto(inicio) + (f" a {calendario.hora_en_texto(fin)}" if fin else "")


# --- El encabezado y el documento ---


def _clave(base, programa_id: str | None) -> str:
    oficina = oficinas.en_uso(base)
    return f"planificacion {programa_id or (oficina.id if oficina else 'todas')}"


def encabezado(base: BaseDeDatos, programa_id: str | None) -> dict[str, str]:
    """Lo último que se escribió o, la primera vez, lo que ya se sabe."""
    oficina = programas.leer(base, programa_id).oficina if programa_id else getattr(oficinas.en_uso(base), "nombre", "")
    direccion = next((o.nombre for o in oficinas.con_algo(base) if o.es_direccion), "")
    propuestos = {"institucion": "", "direccion": direccion if direccion != oficina else "", "oficina": oficina, "encargado": ""}
    return {d: consultas.leer_configuracion(base, f"{_clave(base, programa_id)} {d}",
                                            consultas.leer_configuracion(base, f"planificacion {d}", propuesto) if d in ("institucion", "direccion") else propuesto)
            for d, propuesto in propuestos.items()}


def recordar(base: BaseDeDatos, programa_id: str | None, datos: dict[str, str]) -> None:
    for d, escrito in datos.items():
        consultas.guardar_configuracion(base, f"{_clave(base, programa_id)} {d}", escrito)
        if d in ("institucion", "direccion"):   # son los mismos para todas las oficinas
            consultas.guardar_configuracion(base, f"planificacion {d}", escrito)


def crear_documento(destino: Path, datos: dict[str, str], periodo: Periodo, lista: list[Renglon]) -> None:
    escribir_planificacion(destino, Encabezado(**datos), periodo, lista)

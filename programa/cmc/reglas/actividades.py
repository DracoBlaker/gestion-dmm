"""Reglas de una actividad: cuántas personas se reportan y qué datos le faltan."""

import secrets
from dataclasses import dataclass
from datetime import date

FORMAS = {"cantidad": "Solo cantidad", "lista": "Lista de asistentes", "grupos": "Grupos que participaron"}
HOJAS = {"asistencia": "Planilla de asistencia", "alimentacion": "Planilla de alimentación", "otro": "Otro documento"}
CLASES = {"actividad": "Una actividad", "proyecto": "Un proyecto por iniciar"}   # qué es lo que se planifica
PUBLICOS = ("Mixto", "Estudiantes", "Maestros", "Padres de familia", "Vecinos", "Niñas y niños", "Jóvenes", "Personas adultas",
            "Personas mayores", "Personal municipal")
FRECUENCIAS = ("Todos los días", "De lunes a viernes", "Una vez por semana", "Dos veces por semana", "Cada quince días", "Una vez al mes")
# Lo que piden los informes. El nombre siempre es obligatorio y por eso no está aquí.
DATOS = {"descripcion": "la descripción", "fecha": "la fecha", "lugar": "el lugar",
         "personas": "la cantidad de personas", "comprobante": "una foto o una planilla firmada",
         "alimentacion": "la planilla de alimentación firmada"}  # esta, solo si se indicó que aplica



@dataclass(frozen=True)
class Tipo:
    """Lo que propone un tipo de actividad. Todo se puede cambiar después."""

    que: str                          # se lee al crearla
    partes: tuple[str, ...] = ("Personas", "Fotos", "Planillas firmadas")   # las que se ven desde el principio
    forma: str = "cantidad"           # de FORMAS
    alimentacion: bool = False
    pide: tuple[str, ...] = tuple(DATOS)


SIN_TIPO = Tipo("")
TIPOS = {
    "Charla, taller o capacitación": Tipo("Con la lista de quienes asistieron, su planilla y fotos", forma="lista"),
    "Entrega o jornada": Tipo("Cantidad de personas y fotos", ("Personas", "Fotos")),
    "Clausura, inauguración o celebración": Tipo("Cantidad de personas, alimentación y fotos", alimentacion=True),
    "Reunión": Tipo("Quiénes asistieron y fotos", ("Personas", "Fotos"), "lista"),
    "Visita o supervisión": Tipo("Cantidad de personas y fotos", ("Personas", "Fotos")),
    "Apoyo a otra oficina": Tipo("Cantidad de personas y fotos", ("Personas", "Fotos")),
    "Trabajo administrativo": Tipo("Solo la fecha y lo que se hizo", (), pide=("descripcion", "fecha")),
}

OBLIGATORIOS = ("descripcion", "personas")   # sin ellos no se guarda una actividad ya realizada, salvo que no consten


def codigo_nuevo() -> str:
    """Cuatro signos, sin los que se confunden al leerlos (0 y O, 1 e I)."""
    return "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(4))


def cantidad_escrita(total: int | None, por_fecha: list[int | None], desglose: list[int] = ()) -> int | None:
    """El total escrito; si no hay, la suma de las fechas y, si tampoco, la de los tipos de público."""
    if total is not None:
        return total
    escritas = [p for p in por_fecha if p is not None]
    return sum(escritas) if escritas else sum(desglose) if desglose else None


def cantidad_reportada(forma: str, escrita: int | None, en_la_lista: int, reporta: str) -> int | None:
    """La cantidad que va en los informes. «en_la_lista» son personas distintas, no asistencias."""
    if forma == "cantidad" or (forma == "lista" and reporta == "escrita" and escrita is not None):
        return escrita
    return en_la_lista or (escrita if forma == "lista" else None)


def lo_que_pide(tipo: str) -> tuple[str, ...]:
    """Claves de DATOS que necesita una actividad de ese tipo. Uno escrito por la oficina, o ninguno, las pide todas."""
    return TIPOS.get(tipo, SIN_TIPO).pide


def datos_que_faltan(hay: dict[str, bool], no_consta=(), tipo: str = "") -> list[str]:
    """Claves de DATOS que faltan y que nadie ha marcado como «No consta»."""
    return [clave for clave in lo_que_pide(tipo) if not hay.get(clave) and clave not in no_consta]


def falta_por_mes(fechas: list[tuple[date, int | None]]) -> bool:
    """Si hay fechas de varios meses y alguna no dice cuántas personas llegaron: su informe mensual quedaría sin ese dato."""
    return len({(dia.year, dia.month) for dia, _ in fechas}) > 1 and any(personas is None for _, personas in fechas)


def estado(anulada: bool, planificada: bool, hasta: date | None, incompleta: bool, hoy: date) -> str:
    """La palabra que se ve en las listas y en el calendario."""
    if anulada:
        return "Anulada"
    if planificada:
        return "Por confirmar" if hasta and hasta < hoy else "Planificada"
    return "Incompleta" if incompleta else "Completa"


def revisar_desglose(filas: list[tuple], total: int | None) -> str:
    """Advierte si el desglose no suma lo mismo que el total, sea por más o por menos."""
    suma = sum(n or 0 for fila in filas for n in fila)
    if not filas or total is None or suma == total:
        return ""
    cuanto = f"{suma - total} más" if suma > total else f"{total - suma} menos"
    return f"Los tipos de público suman {suma} y el total es {total}: hay {cuanto}. Los dos números deben coincidir."

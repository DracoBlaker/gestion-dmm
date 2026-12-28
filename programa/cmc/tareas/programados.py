"""Respaldos que se hacen solos cada cierto tiempo y avisos para guardar uno a mano.

Lo programado vale para este equipo. Los tiempos se cuentan con el sistema abierto: si a la hora
que tocaba estaba cerrado, se hace al abrirlo.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cmc.datos.base import BaseDeDatos
from cmc.datos.consultas import guardar_configuracion, leer_configuracion
from cmc.tareas import respaldo

HORAS = {"Solo al cerrarlo": 0, "Cada hora": 1, "Cada 2 horas": 2, "Cada 4 horas": 4}
DIAS = {"Nunca": 0, "Cada día": 1, "Cada semana": 7, "Cada 2 semanas": 14, "Cada mes": 30}
AVISOS = {nombre: dias for nombre, dias in DIAS.items() if dias != 1}
# Dónde se guarda un respaldo a mano y cada cuántos días se avisa mientras nadie lo cambie.
# Siguen la regla 3-2-1, la más usada para guardar información: tres copias (los datos, la de este equipo y otra),
# en dos medios distintos y una de ellas fuera del lugar de trabajo.
LUGARES = {"usb": ("una memoria USB", 7), "carpeta": ("una carpeta de este equipo", 0), "nube": ("la nube personal", 30)}
HORAS_RECOMENDADAS = 4
COPIAS_QUE_QUEDAN = 10
_COPIA = re.compile(r"Copia automática DMM \d{4}-\d\d-\d\d \d\d\.\d\d" + re.escape(respaldo.EXTENSION))


@dataclass(frozen=True)
class Plan:
    horas: int = HORAS_RECOMENDADAS  # cada cuántas horas se respalda en este equipo; 0 = solo al cerrar
    dias: int = 0            # cada cuántos días se copia todo a «carpeta»; 0 = nunca
    carpeta: str = ""
    avisos: tuple[tuple[str, int], ...] = tuple((lugar, dias) for lugar, (_, dias) in LUGARES.items())


def leer(base: BaseDeDatos) -> Plan:
    def numero(clave: str, si_falta: int) -> int:
        escrito = leer_configuracion(base, clave)
        return int(escrito) if escrito.isdigit() else si_falta

    return Plan(numero("respaldo cada horas", HORAS_RECOMENDADAS), numero("copia cada dias", 0), leer_configuracion(base, "copia carpeta"),
                tuple((lugar, numero(f"aviso {lugar}", dias)) for lugar, (_, dias) in LUGARES.items()))


def recomendado(plan: Plan) -> Plan:
    """Lo recomendado, sin quitar la copia automática si ya se había programado una."""
    return Plan(HORAS_RECOMENDADAS, plan.dias, plan.carpeta)


def es_lo_recomendado(plan: Plan) -> bool:
    """También si se respalda más seguido de lo recomendado."""
    minimos = dict(recomendado(plan).avisos)
    return 0 < plan.horas <= HORAS_RECOMENDADAS and all(0 < dias <= minimos[lugar] for lugar, dias in plan.avisos if minimos[lugar])


def guardar(base: BaseDeDatos, plan: Plan) -> None:
    guardar_configuracion(base, "respaldo cada horas", str(plan.horas))
    guardar_configuracion(base, "copia cada dias", str(plan.dias))
    guardar_configuracion(base, "copia carpeta", plan.carpeta)
    guardar_configuracion(base, "copia fallo", "")  # con otra carpeta se intenta de nuevo
    for lugar, dias in plan.avisos:
        guardar_configuracion(base, f"aviso {lugar}", str(dias))


# --- Los que se hacen solos ---


def toca_en_este_equipo(base: BaseDeDatos, ahora: datetime, abierto_desde: datetime) -> bool:
    plan = leer(base)
    ultimos = respaldo.automaticos()
    ultimo = max(abierto_desde, datetime.strptime(ultimos[0].stem, "%Y-%m-%d %H.%M.%S")) if ultimos else abierto_desde
    return bool(plan.horas) and (ahora - ultimo).total_seconds() >= plan.horas * 3600


def toca_la_copia(base: BaseDeDatos, ahora: datetime) -> bool:
    plan = leer(base)
    if not plan.dias or not plan.carpeta:
        return False
    ultima = leer_configuracion(base, "copia ultima")
    return not ultima or (ahora.date() - datetime.fromisoformat(ultima).date()).days >= plan.dias


def copiar(base: BaseDeDatos, ahora: datetime) -> Path:
    """Guarda un respaldo completo en la carpeta elegida y conserva solo los más recientes que se hicieron así."""
    carpeta = Path(leer(base).carpeta)
    try:
        if not carpeta.is_dir():
            raise respaldo.ErrorDeRespaldo("No se encuentra la carpeta. Si es de una memoria o un disco, conéctelo.")
        destino = carpeta / f"Copia automática DMM {ahora:%Y-%m-%d %H.%M}{respaldo.EXTENSION}"
        respaldo.respaldar_externo(base, destino, lugar="")
    except respaldo.ErrorDeRespaldo as error:
        guardar_configuracion(base, "copia fallo", str(error))
        raise
    guardar_configuracion(base, "copia ultima", f"{ahora:%Y-%m-%dT%H:%M:%S}")
    guardar_configuracion(base, "copia fallo", "")
    for vieja in sorted((a for a in carpeta.iterdir() if _COPIA.fullmatch(a.name)), reverse=True)[COPIAS_QUE_QUEDAN:]:
        vieja.unlink(missing_ok=True)
    return destino


# --- Avisos ---


def avisos(base: BaseDeDatos, ahora: datetime) -> list[tuple[str, str]]:
    """Lugar y frase de cada respaldo a mano que ya toca, y la copia automática que no se pudo hacer (con lugar vacío)."""
    plan, hallados = leer(base), []
    if plan.dias and (fallo := leer_configuracion(base, "copia fallo")):
        hallados.append(("", f"La copia automática en «{plan.carpeta}» no se pudo guardar. {fallo}"))
    for lugar, cada in plan.avisos:
        pasaron = respaldo.dias_sin_respaldo_externo(base, ahora, lugar)
        if cada and (pasaron is None or pasaron >= cada):
            donde = LUGARES[lugar][0]
            hallados.append((lugar, f"Todavía no se ha guardado un respaldo en {donde}." if pasaron is None
                             else f"El último respaldo en {donde} se hizo hace {pasaron} días. Toca guardar otro."))
    return hallados

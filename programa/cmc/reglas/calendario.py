"""Cálculos de fechas: días de clase, horas y edades, y lectura de lo que se escribe."""

import re
import unicodedata
from datetime import date, datetime, time, timedelta

MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def primer_dia(anio: int, mes: int) -> date:
    return date(anio, mes, 1)


def ultimo_dia(anio: int, mes: int) -> date:
    siguiente = date(anio + (mes == 12), mes % 12 + 1, 1)
    return siguiente - timedelta(days=1)


def dias_de_clase(anio: int, mes: int, dia_semana: int, inicio: date, fin: date) -> list[date]:
    """Fechas del mes que caen en el día del grupo y dentro del período.

    dia_semana: 0 es lunes y 6 es domingo.
    """
    return clases_entre(dia_semana, max(primer_dia(anio, mes), inicio), min(ultimo_dia(anio, mes), fin))


def clases_entre(dia_semana: int, desde: date, hasta: date) -> list[date]:
    """Una clase por semana, en el día del grupo."""
    dia = desde + timedelta(days=(dia_semana - desde.weekday()) % 7)
    fechas = []
    while dia <= hasta:
        fechas.append(dia)
        dia += timedelta(days=7)
    return fechas


def minutos_entre(inicio: time, fin: time) -> int:
    return (fin.hour * 60 + fin.minute) - (inicio.hour * 60 + inicio.minute)


def edad(nacimiento: date, en_fecha: date) -> int:
    """Años cumplidos en una fecha dada. No usa «hoy», para que un documento viejo no cambie."""
    cumplio = (en_fecha.month, en_fecha.day) >= (nacimiento.month, nacimiento.day)
    return en_fecha.year - nacimiento.year - (not cumplio)


def anio_de_trabajo() -> int:
    """El año en curso. Los primeros datos del sistema son de 2027."""
    return max(2027, date.today().year)


def mes_en_curso() -> tuple[int, int]:
    """Año y mes con los que abren la planilla, el informe y el tablero de Inicio."""
    return date.today().year, date.today().month


def horario_del_grupo(grupo) -> str:
    """Por ejemplo «lunes de 8:00 a. m. a 10:00 a. m., Inicial»."""
    nivel = f", {grupo.nivel}" if grupo.nivel != "Único" else ""
    return f"{DIAS[grupo.dia_semana]} de {horario_en_texto(grupo)}{nivel}"


def horario_en_texto(grupo) -> str:
    """Por ejemplo «8:00 a. m. a 10:00 a. m.»."""
    return f"{hora_en_texto(grupo.hora_inicio)} a {hora_en_texto(grupo.hora_fin)}"


def hora_en_texto(hora: time) -> str:
    """Escribe 13:00 como «1:00 p. m.»."""
    return f"{hora.hour % 12 or 12}:{hora.minute:02d} {'a. m.' if hora.hour < 12 else 'p. m.'}"


def unir_en_frase(partes: list[str]) -> str:
    """Une una lista como se habla: «lunes, martes y viernes»."""
    if len(partes) < 2:
        return "".join(partes)
    return ", ".join(partes[:-1]) + " y " + partes[-1]


# --- Entender lo que se escribe ------------------------------------------------------------


def entender_fecha(escrita: str, hoy: date, puede_ser_futura: bool = False) -> date | None:
    """Convierte «1/1/26», «01012026», «5-mar-2010» o «5 de marzo de 2010» en una fecha.

    Vacío da None. Si no se entiende o no existe, da ValueError. Un año de dos cifras
    es de este siglo, salvo que la fecha quede en el futuro y no deba.
    """
    texto = "".join(c for c in unicodedata.normalize("NFD", escrita.lower()) if not unicodedata.combining(c))
    if not texto.strip():
        return None
    cifras = texto.strip()
    if re.fullmatch(r"\d{6}|\d{8}", cifras):  # todo junto
        partes = [cifras[:2], cifras[2:4], cifras[4:]]
    else:
        partes = [p for p in re.split(r"[\s/.,\-]+", texto) if p and p not in ("de", "del")]
    if len(partes) != 3:
        raise ValueError("Escriba el día, el mes y el año, por ejemplo: 05/12/2013.")
    dia, mes, anio = partes
    if not mes.isdigit():
        meses = [n for n, nombre in enumerate(MESES, 1) if len(mes) >= 3 and nombre.startswith(mes)]
        if not meses:
            raise ValueError(f"No se reconoce el mes «{mes}».")
        mes = str(meses[0])
    if len(dia) == 4:  # al revés, como 2010-03-05
        dia, anio = anio, dia
    if not (dia.isdigit() and anio.isdigit()) or len(anio) not in (2, 4):
        raise ValueError("Escriba el año con dos o cuatro cifras.")
    if len(anio) == 4:
        return date(int(anio), int(mes), int(dia))
    try:
        cercana = date(2000 + int(anio), int(mes), int(dia))
    except ValueError:  # 29 de febrero que solo existe en el otro siglo
        return date(1900 + int(anio), int(mes), int(dia))
    return cercana if puede_ser_futura or cercana <= hoy else date(1900 + int(anio), int(mes), int(dia))


def entender_hora(escrita: str) -> time | None:
    """Convierte «8», «8:30 am», «1 pm» o «14:00» en una hora. Da None si no se entiende."""
    junta = re.sub(r"[\s.]", "", escrita.lower())
    partes = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?(am|pm|a|p)?(?:m)?", junta)
    if not partes:
        return None
    hora, minuto, mitad = int(partes[1]), int(partes[2] or 0), (partes[3] or "")[:1]
    if mitad and not 1 <= hora <= 12:
        return None
    if mitad:
        hora = hora % 12 + (12 if mitad == "p" else 0)
    return time(hora, minuto) if hora < 24 and minuto < 60 else None


def fecha_de(texto: str) -> date | None:
    """Entiende el número de una fecha de Excel, «5/3/2010» y «2010-03-05». Da ValueError si no es ninguna."""
    if not texto:
        return None
    if re.fullmatch(r"\d{4,5}(\.\d+)?", texto):
        return date(1899, 12, 30) + timedelta(days=int(float(texto)))
    for forma in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto.split(" ")[0], forma).date()
        except ValueError:
            pass
    raise ValueError(f"La fecha «{texto}» no se entiende")

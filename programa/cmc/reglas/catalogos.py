"""Listas fijas de la ficha y de la planilla, y las herramientas de los programas."""

from dataclasses import dataclass

# El número es el que lleva impreso la planilla de asistencia.
COMUNIDADES_LINGUISTICAS = {
    1: "Achí", 2: "Akateko", 3: "Awakateko", 4: "Chuj", 5: "Ch’orti’", 6: "Itza’", 7: "Ixil", 8: "Kaqchikel",
    9: "K’iche’", 10: "Mam", 11: "Mopán", 12: "Popti’", 13: "Poqomam", 14: "Poqomchi’", 15: "Q’anjob’al",
    16: "Q’eqchi’", 17: "Sakapulteko", 18: "Sipakapense", 19: "Tektiteko", 20: "Tz’utujil", 21: "Uspanteko",
    22: "Chalchiteko", 23: "Xinca", 24: "Garífuna", 25: "Castellano",
}
ETNIAS = ("No indígena", "Maya", "Garífuna", "Xinca", "Ladino", "Extranjero")
# Las respuestas que ya se usan en las inscripciones de Computación.
AREAS = ("Urbana", "Rural", "Otra")
LATERALIDADES = ("Diestro(a)", "Zurdo(a)", "Ambidiestro(a)", "Otra")
ENCARGADOS = ("El mismo estudiante", "Padre o madre", "Encargado", "Otro")
ESTADOS_CIVILES = ("Soltero(a)", "Casado(a)", "Unido(a)", "Divorciado(a)", "Viudo(a)", "Otro")
ESCOLARIDADES = (
    "Ninguna", "Primaria", "Primaria incompleta", "Ciclo básico", "Ciclo básico incompleto", "Diversificado", "Diversificado incompleto",
    "Estudios superiores", "Estudios superiores incompletos",
)
NINGUNA = "Ninguna"
DISCAPACIDADES = (  # se pueden marcar varias
    NINGUNA, "Visual", "Auditiva", "Física o motora", "Intelectual", "Mental", "Múltiple", "Gente de talla pequeña",
    "Trastornos del espectro autista", "NEE no asociada con discapacidad (con documentación)",
    "NEE no asociada con discapacidad (sin documentación)",
)
CANTIDADES = [("Sin dato", None), *((str(n), n) for n in range(16))]  # hijos y personas dependientes
SITUACIONES_LABORALES = (
    "No tiene trabajo", "Empleado(a) del gobierno", "Empleador privado", "Empleador doméstico(a)", "Jornalero o peón",
    "Con negocio propio", "Trabaja por cuenta propia (agrícola)", "Trabaja por cuenta propia (no agrícola)",
    "Trabajador familiar (sin pago)", "Le gustaría emprender", "Otro",
)
NACIONALIDADES = ("Guatemalteca", "Hondureña", "Salvadoreña", "Nicaragüense")

# Textos comunes que se ofrecen en el informe. Cada persona puede guardar además los suyos.
FRASES_DEL_INFORME = {
    "narrativa.obs_cursos": (
        "Sin observaciones.",
        "Los cursos se impartieron según el horario de cada grupo.",
        "No se impartieron clases en los días de asueto oficial.",
    ),
    "narrativa.dificultades": (
        "No se presentaron dificultades durante el período.",
        "Inasistencia de algunos estudiantes.",
        "Interrupciones del servicio de energía eléctrica.",
        "Fallas en el servicio de internet.",
        "Equipos de cómputo en reparación.",
    ),
    "narrativa.proximo_acciones": (
        "Continuar con las clases según el horario de cada grupo.",
        "Realizar las evaluaciones del bimestre.",
        "Dar seguimiento a los estudiantes con inasistencias.",
        "Dar mantenimiento a los equipos de cómputo.",
    ),
}


# --- Herramientas de un programa ----------------------------------------------------------


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    para_que: str
    necesita: str = ""        # clave de otra herramienta sin la que no funciona
    tiene_pagina: bool = False  # si aparece en el menú; las demás son partes de otra


HERRAMIENTAS = {
    "resumen": Herramienta("Resumen", "Cantidad de personas, grupos y lugares libres", "grupos", True),
    "grupos": Herramienta("Grupos", "Horarios del proyecto y personas inscritas", tiene_pagina=True),
    "niveles": Herramienta("Niveles", "Para cursos que se dividen en niveles, como Inicial e Intermedio", "grupos"),
    "cupos": Herramienta("Cupos", "Máximo de personas por grupo, con una advertencia al superarlo", "grupos"),
    "edades": Herramienta("Control de edades", "Señala a quien no cumple la edad del proyecto", "grupos"),
    "asistencia": Herramienta("Asistencia", "Registro de quién asistió a cada sesión. Se copia en la planilla", "grupos", True),
    "planilla": Herramienta("Planilla mensual", "Hoja de asistencia en Excel para imprimir y firmar", "grupos", True),
    "actividades": Herramienta("Actividades", "Eventos, talleres y jornadas, con sus fechas, personas, fotos y planillas", tiene_pagina=True),
    "informe": Herramienta("Informe mensual", "Documento de Word con las actividades del mes", tiene_pagina=True),
    "fotos": Herramienta("Fotos en el informe", "Fotos de cada actividad, junto a sus datos", "informe"),
    "firmadas": Herramienta("Planillas firmadas en el informe", "Hojas escaneadas, al final del documento", "informe"),
}
# Puntos de partida al crear un programa. Cualquier otra combinación es «Personalizado».
MODELOS = {
    "Curso sencillo": ("grupos", "asistencia", "planilla"),
    "Curso con requisitos de ingreso": ("resumen", "grupos", "cupos", "edades", "asistencia", "planilla"),
    "Varias actividades con un mismo fin": ("actividades", "informe", "fotos"),
    "Todas las herramientas": tuple(HERRAMIENTAS),
}


# Los que se ofrecen en la ventana «Crear», con lo que son y su punto de partida.
MODELOS_AL_CREAR = {
    "Curso o programa con grupos": ("Grupos, inscripción, asistencia y planilla mensual", "Curso sencillo"),
    "Varias actividades con un mismo fin": ("Un título, una descripción y sus actividades", "Varias actividades con un mismo fin"),
}


def con_lo_necesario(claves) -> tuple[str, ...]:
    """Agrega las herramientas sin las que esas no funcionan, en el orden del catálogo."""
    completas = set(claves)
    for clave in claves:
        while clave := HERRAMIENTAS[clave].necesita:
            completas.add(clave)
    return tuple(h for h in HERRAMIENTAS if h in completas)


def las_que_dependen(clave: str) -> tuple[str, ...]:
    """Las que dejarían de funcionar si se quita esa."""
    return tuple(h for h in HERRAMIENTAS if h != clave and clave in con_lo_necesario((h,)))

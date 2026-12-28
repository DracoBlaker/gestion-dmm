"""Cómo se clasifican los documentos: los tipos, el que se propone por el nombre y el nombre que se propone.

Los tipos salen de los apartados que las oficinas ya usan en papel. Son pocos a propósito, y no hay uno de «varios».
"""

import re
from datetime import date
from pathlib import PurePosixPath

from cmc.reglas.personas import sin_tildes

TIPOS = {
    "Informes y estadísticas": "Mensuales, de clausura, bitácoras y cuadros",
    "Planificación": "Semanal, mensual, cronogramas, POA y perfiles",
    "Planillas firmadas": "De asistencia y de alimentación",
    "Solicitudes y correspondencia": "Compras, cartas, permisos e invitaciones",
    "Fotografías": "De las actividades",
    "Listados y notas": "De personas, promedios y contactos",
    "Documentos de personas": "Fichas, DPI, constancias y expedientes",
    "Diplomas y certificados": "Entregados y oficiales",
    "Material de trabajo": "Clases, guías, ejercicios y presentaciones",
    "Convenios y reglamentos": "Normas, acuerdos y circulares",
    "Inventario": "Equipo, herramientas e insumos",
    "Formatos y diseño": "Plantillas en blanco, logotipos y fondos",
}
# Palabras que suelen estar en el nombre. Se busca en este orden y gana la primera que aparezca.
PISTAS = (
    ("Formatos y diseño", ("formato", "plantilla", "logo", "logotipo", "fondo", "baner", "banner", "membrete")),
    ("Solicitudes y correspondencia", ("solicitud", "compra", "compras", "carta", "oficio", "permiso", "invitacion", "requerimiento", "correlativo", "nota de")),
    ("Planificación", ("planificacion", "cronograma", "poa", "perfil", "calendario", "agenda", "plan")),
    ("Inventario", ("inventario", "insumos", "herramientas")),
    ("Convenios y reglamentos", ("convenio", "adenda", "reglamento", "acuerdo", "circular", "ley", "decreto")),
    ("Diplomas y certificados", ("diploma", "diplomas", "certificado", "certificados", "reconocimiento")),
    ("Planillas firmadas", ("planilla", "planillas", "asistencia", "alimentacion")),
    ("Informes y estadísticas", ("informe", "informes", "estadistica", "estadisticas", "bitacora")),
    ("Listados y notas", ("listado", "lista", "notas", "promedios", "alumnos", "contactos", "inscritos")),
    ("Documentos de personas", ("dpi", "ficha", "constancia", "expediente", "curriculum", "cv", "antecedentes", "partida")),
    ("Material de trabajo", ("clase", "guia", "ejercicio", "ejercicios", "examen", "evaluacion", "taller", "presentacion", "manual", "tarea")),
)
FOTOS = (".jpg", ".jpeg", ".heic")
PROGRAMAS = (".exe", ".msi", ".bat", ".cmd", ".iso", ".apk", ".dll")
DE_PAGINA_WEB = (".js", ".css", ".html", ".htm", ".mhtml", ".svg", ".php", ".ico")


def proponer_tipo(nombre: str) -> str:
    """El tipo que sugiere el nombre del archivo. Vacío si no dice nada."""
    archivo = PurePosixPath(nombre)
    palabras = set(re.findall(r"[a-z]+", sin_tildes(archivo.stem)))
    for tipo, pistas in PISTAS:
        if any(p in palabras for p in pistas):
            return tipo
    return "Fotografías" if archivo.suffix.lower() in FOTOS else ""


def por_que_revisar(nombre: str, tamano: int) -> str:
    """Por qué convendría no traer ese archivo. Vacío si no hay motivo a la vista."""
    extension = PurePosixPath(nombre).suffix.lower()
    if nombre.startswith(("~$", "~WRL", "_$")) or extension in (".tmp", ".crdownload", ".part"):
        return "Temporal: lo dejó otro programa"
    if not tamano:
        return "Está vacío"
    if extension in PROGRAMAS:
        return "Es un programa, no un documento"
    if extension in DE_PAGINA_WEB:
        return "Es parte de una página web guardada"
    return ""


def proponer_nombre(dia: date, tipo: str, de_que: str, extension: str) -> str:
    """Fecha, tipo y actividad. La fecha va primero, y con el año adelante, para que se ordenen solos."""
    cuerpo = ", ".join(filter(None, (tipo, de_que)))
    limpio = " ".join(re.sub(r'[<>:"/\\|?*]', " ", cuerpo).split()).rstrip(" .")
    return f"{dia:%Y-%m-%d} {limpio}"[:120].rstrip(" .,") + extension

"""Filtrar y ordenar listas de personas. Lo usan la pantalla «Personas» y la de inscribir.

Cada filtro tiene un nombre, las opciones que ofrece y una regla que dice si una persona
cumple una opción. Dentro de un mismo filtro basta con cumplir una de las elegidas; si hay
varios filtros, se deben cumplir todos. Para agregar uno nuevo solo hay que escribirlo en FILTROS.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from cmc.datos.base import BaseDeDatos
from cmc.datos.consultas import para_ordenar
from cmc.datos.etiquetas import puestas
from cmc.datos.personas import PersonaEnLista, fecha_corta, valores_usados
from cmc.reglas.calendario import edad
from cmc.reglas.catalogos import COMUNIDADES_LINGUISTICAS

SIN_DATO = ""


@dataclass(frozen=True)
class ClaseDeFiltro:
    nombre: str
    opciones: Callable      # recibe la base y devuelve [(nombre, valor)]
    cumple: Callable        # recibe la persona, el valor elegido y la fecha de hoy
    siempre: bool = False   # a la vista; los demás están en «Más filtros»


def _fijas(*pares):
    return lambda _base: list(pares)


def _usados(campo: str):
    """Lo que ya se escribió en ese dato, en orden alfabético, y al final «Sin dato»."""
    return lambda base: [*((v, v) for v in sorted(valores_usados(base, campo), key=para_ordenar)), ("Sin dato", SIN_DATO)]


def _comunidades(base) -> list:
    usadas = {int(v) for v in valores_usados(base, "comunidad_linguistica")}
    return [*((nombre, n) for n, nombre in COMUNIDADES_LINGUISTICAS.items() if n in usadas), ("Sin dato", SIN_DATO)]


def _en_grupo(p: PersonaEnLista, cual: tuple[str, str], _hoy) -> bool:
    """«cual» es ("programa", id), ("grupo", id) o ("actividad", id). También encuentra a quien ya no sigue ahí."""
    clase, elegido = cual
    if clase == "actividad":
        return elegido in p.actividades
    return any(elegido == (programa if clase == "programa" else grupo) for programa, grupo, _ in p.pasos)


def etiquetas_para_filtrar(base, tabla: str) -> list:
    usadas = sorted({n for nombres in puestas(base, tabla).values() for n in nombres}, key=para_ordenar)
    return [*((n, n) for n in usadas), ("Sin etiqueta", SIN_DATO)] if usadas else []


SITUACIONES = {
    "con": lambda p: any(sigue for *_, sigue in p.pasos),
    "sin": lambda p: not any(sigue for *_, sigue in p.pasos),
    "varios": lambda p: p.en_varios,
    "antes": lambda p: bool(p.pasos) and not any(sigue for *_, sigue in p.pasos),
}
FALTANTES = {
    "nacimiento": lambda p: not p.nacimiento, "documento": lambda p: not p.documento,
    "telefono": lambda p: not p.con_telefono, "contacto": lambda p: not p.con_contacto,
    "municipio": lambda p: not p.municipio,
}


def _en_edad(p: PersonaEnLista, rango: tuple[int, int] | str, hoy: date) -> bool:
    if not p.nacimiento or not rango:
        return not p.nacimiento and not rango
    return rango[0] <= edad(p.nacimiento, hoy) <= rango[1]


def _registrada_hace(p: PersonaEnLista, dias: int, hoy: date) -> bool:
    return datetime.fromisoformat(p.registrada).astimezone().date() >= hoy - timedelta(days=dias)


FILTROS = {
    "proyecto": ClaseDeFiltro("Proyecto o actividad", lambda base: proyectos_para_filtrar(base), _en_grupo, siempre=True),
    "grupo": ClaseDeFiltro("Grupo", lambda base: grupos_para_filtrar(base), _en_grupo, siempre=True),
    "situacion": ClaseDeFiltro("Inscripción", _fijas(
        ("En algún grupo", "con"), ("Sin grupo", "sin"), ("En más de un grupo", "varios"),
        ("Estuvo antes y ya no", "antes")), lambda p, v, _: SITUACIONES[v](p), siempre=True),
    "edad": ClaseDeFiltro("Edad", _fijas(
        ("Menos de 14", (0, 13)), ("De 14 a 17", (14, 17)), ("De 18 a 29", (18, 29)), ("De 30 a 59", (30, 59)),
        ("60 o más", (60, 200)), ("Sin dato", SIN_DATO)), _en_edad, siempre=True),
    "sexo": ClaseDeFiltro("Sexo", _fijas(("Hombres", "M"), ("Mujeres", "F"), ("Sin dato", SIN_DATO)),
                          lambda p, v, _: (p.sexo or SIN_DATO) == v, siempre=True),
    "municipio": ClaseDeFiltro("Municipio", _usados("municipio"), lambda p, v, _: p.municipio == v, siempre=True),
    "etiqueta": ClaseDeFiltro("Etiqueta", lambda base: etiquetas_para_filtrar(base, "persona"),
                              lambda p, v, _: v in p.etiquetas if v else not p.etiquetas, siempre=True),
    "falta": ClaseDeFiltro("Datos que faltan", _fijas(
        ("Fecha de nacimiento", "nacimiento"), ("Documento", "documento"), ("Teléfono", "telefono"),
        ("Encargado u otro contacto", "contacto"), ("Municipio", "municipio")),
        lambda p, v, _: FALTANTES[v](p)),
    "anteriores": ClaseDeFiltro("Años anteriores", _fijas(
        ("Con algo por revisar", "revisar"), ("Se graduó", "graduado"), ("Finalizó sin diploma", "finalizado"), ("Se retiró", "retirado")),
        lambda p, v, _: any(duda if v == "revisar" else estado == v for estado, duda in p.anteriores)),
    "registrada": ClaseDeFiltro("Fecha de registro", _fijas(
        ("Hoy", 0), ("Últimos 7 días", 7), ("Últimos 30 días", 30), ("Último año", 365)), _registrada_hace),
    "departamento": ClaseDeFiltro("Departamento", _usados("departamento"), lambda p, v, _: p.departamento == v),
    "nacionalidad": ClaseDeFiltro("Nacionalidad", _usados("nacionalidad"), lambda p, v, _: p.nacionalidad == v),
    "etnia": ClaseDeFiltro("Etnia", _usados("etnia"), lambda p, v, _: p.etnia == v),
    "comunidad": ClaseDeFiltro("Comunidad lingüística", _comunidades,
                               lambda p, v, _: (p.comunidad or SIN_DATO) == v),
    "whatsapp": ClaseDeFiltro("Grupo de WhatsApp", _fijas(("Está en el grupo", True), ("No está en el grupo", False)),
                              lambda p, v, _: p.en_whatsapp == v),
}


def _antes_las_nuevas(momento: str):
    """Para ordenar del momento más nuevo al más antiguo; lo que no tiene momento va al final."""
    return tuple(-ord(letra) for letra in momento) or (0,)


ORDENES = {
    "nombre": "Nombre", "registradas": "Registradas más recientemente", "inscritas": "Inscritas más recientemente",
    "menor": "De menor a mayor edad", "mayor": "De mayor a menor edad", "grupo": "Grupo actual",
    "lugar": "Municipio y dirección (vecinos juntos)", "telefono": "Mismo teléfono (familias juntas)",
}


def aplicar(personas: list[PersonaEnLista], elegidos: dict[str, list], orden: str, hoy: date) -> list[PersonaEnLista]:
    """«elegidos» tiene las opciones marcadas de cada filtro, por ejemplo {"sexo": ["F"]}."""
    lista = [p for p in personas if all(
        any(FILTROS[clave].cumple(p, valor, hoy) for valor in valores) for clave, valores in elegidos.items() if valores)]
    por_nombre = lambda p: para_ordenar(p.nombre)  # noqa: E731
    sin_fecha = date.max
    claves = {
        "nombre": por_nombre,
        "inscritas": lambda p: _antes_las_nuevas(p.inscrita),
        "registradas": lambda p: _antes_las_nuevas(p.registrada),
        "menor": lambda p: (p.nacimiento is None, -(p.nacimiento or sin_fecha).toordinal()),
        "mayor": lambda p: p.nacimiento or sin_fecha,
        "grupo": lambda p: (not p.grupos, p.grupos),
        "lugar": lambda p: (not p.municipio, para_ordenar(p.municipio), not p.direccion, para_ordenar(p.direccion)),
    }
    if orden == "telefono":
        veces = Counter(t for p in lista for t in set(p.telefonos))
        # Quien comparte teléfono va primero, junto a los suyos.
        claves["telefono"] = lambda p: min(((veces[t] == 1, t) for t in p.telefonos), default=(True, "~"))
    lista.sort(key=por_nombre)
    return sorted(lista, key=claves[orden])  # los empates quedan por nombre


def grupos_para_filtrar(base: BaseDeDatos) -> list[tuple[str, tuple[str, str]]]:
    """Los grupos de los proyectos que se ven en este equipo, también los de años anteriores."""
    return [(f"{f['nombre']}: {f['codigo']} ({f['anio']})", ("grupo", f["id"])) for f in base.filas(
        """SELECT pr.nombre, g.id, g.codigo, p.anio FROM programa pr
           JOIN programa_visible v ON v.programa_id = pr.id AND v.instalacion = ?
           JOIN grupo g ON g.programa_id = pr.id AND g.anulado_en IS NULL JOIN periodo p ON p.id = g.periodo_id
           WHERE pr.anulado_en IS NULL ORDER BY pr.creado_en, pr.rowid, p.anio DESC, g.dia_semana, g.hora_inicio""",
            (base.instalacion(),))]


def proyectos_para_filtrar(base: BaseDeDatos) -> list[tuple[str, tuple[str, str]]]:
    """Los proyectos que se ven en este equipo y las actividades que tienen personas anotadas, de la más reciente a la más antigua."""
    proyectos = base.filas(
        """SELECT pr.id, pr.nombre FROM programa pr JOIN programa_visible v ON v.programa_id = pr.id AND v.instalacion = ?
           WHERE pr.anulado_en IS NULL ORDER BY pr.creado_en, pr.rowid""", (base.instalacion(),))
    actividades = base.filas(
        """SELECT a.id, a.titulo, min(f.fecha) AS dia FROM actividad a
           LEFT JOIN actividad_fecha f ON f.actividad_id = a.id AND f.anulado_en IS NULL
           WHERE a.anulado_en IS NULL AND EXISTS (SELECT 1 FROM actividad_asistente x WHERE x.actividad_id = a.id AND x.anulado_en IS NULL)
           GROUP BY a.id ORDER BY dia DESC""")
    return [*((f"Proyecto: {f['nombre']}", ("programa", f["id"])) for f in proyectos),
            *((f"{f['titulo']} ({fecha_corta(f['dia'])})" if f["dia"] else f["titulo"], ("actividad", f["id"])) for f in actividades)]

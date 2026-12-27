"""Revisión de los datos de una persona y búsqueda de registros repetidos.

Aquí no se lee ni se guarda nada. Se reciben datos y se responde qué está mal,
qué conviene confirmar y a quién se parece.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher
from enum import Enum
from functools import lru_cache

from cmc.reglas.calendario import edad

# Tipos de documento que lleva una persona. El CUI es el número del DPI y también
# el que aparece en la partida de nacimiento.
CUI, EXTRANJERO, MINEDUC = "CUI", "Extranjero", "MINEDUC"
NOMBRE_DEL_DOCUMENTO = {
    CUI: "DPI o CUI", EXTRANJERO: "Pasaporte o documento extranjero", MINEDUC: "Código personal del MINEDUC",
}


@dataclass(frozen=True)
class DatosPersona:
    nombres: str = ""
    apellidos: str = ""
    nacimiento: date | None = None
    documentos: dict[str, str] = field(default_factory=dict)  # tipo → número
    telefono: str = ""
    encargado_telefono: str = ""
    correo: str = ""


_ENLACES = {"de", "del", "la", "las", "los", "y"}


def resumen_de_cursos(registros: list, externos: list) -> str:
    """Los cursos aprobados, aquí o en otro centro, y los que llevó más de una vez. Vacío si no hay nada que decir."""
    aprobados = [f"{r['cursado']} ({r['periodo']})" for r in registros if r["estado"] == "graduado"]
    aprobados += [f"{c.curso} ({', '.join(filter(None, (c.centro, str(c.anio or ''))))})" for c in externos]
    veces: dict[str, list[str]] = {}
    for r in registros:
        veces.setdefault(f"{r['cursado']}, {r['programa']}", []).append(r["periodo"])
    repetidos = [f"{curso}: {len(cuando)} veces ({', '.join(sorted(cuando))})" for curso, cuando in veces.items() if len(cuando) > 1]
    return "\n".join(f"{titulo}: {'; '.join(lista)}." for titulo, lista in (("Cursos aprobados", aprobados), ("Cursos que llevó más de una vez", repetidos)) if lista)


def en_partes(nombre: str) -> list[str]:
    """Cada nombre o apellido por separado. «de León» cuenta como uno solo."""
    partes, enlace = [], ""
    for palabra in nombre.split():
        if palabra.lower() in _ENLACES:
            enlace += palabra + " "
        else:
            partes.append(enlace + palabra)
            enlace = ""
    return partes + [enlace.strip()] if enlace else partes


# --- Revisión de lo escrito ---------------------------------------------------------


@dataclass
class Revision:
    errores: list[str] = field(default_factory=list)  # impiden guardar
    avisos: list[str] = field(default_factory=list)   # raros pero posibles: se confirma


def revisar(datos: DatosPersona, hoy: date) -> Revision:
    r = Revision()
    for nombre, valor in (("los nombres", datos.nombres), ("los apellidos", datos.apellidos)):
        if not valor.strip():
            r.errores.append(f"Faltan {nombre}.")
        elif re.search(r"\d", valor):
            r.avisos.append(f"Hay números escritos en {nombre}: «{valor}».")
    if datos.nacimiento is None:
        r.avisos.append("No se escribió la fecha de nacimiento.")
    elif datos.nacimiento > hoy:
        r.errores.append("La fecha de nacimiento es posterior a la fecha de hoy.")
    else:
        anios = (hoy - datos.nacimiento).days // 365.25
        if anios > 110:
            r.errores.append("Según la fecha de nacimiento, tendría más de 110 años.")
        elif anios < 6 or anios > 90:
            r.avisos.append(f"Según la fecha de nacimiento, tiene {anios:.0f} años.")
    cui = limpiar_documento(datos.documentos.get(CUI, ""))
    if cui and not cui_correcto(cui):
        r.avisos.append("El número de DPI o CUI no es válido. Revise si falta o sobra una cifra, o si hay dos en distinto "
                        "orden. Si el documento es de otro país, escríbalo en el campo de documento extranjero.")
    if not cui and not datos.documentos.get(EXTRANJERO):
        r.avisos.append("No se escribió ningún documento de identidad.")
    for nombre, valor in (("teléfono", datos.telefono), ("teléfono del encargado u otro contacto", datos.encargado_telefono)):
        cifras = re.sub(r"\D", "", valor)
        if valor and len(cifras.removeprefix("502") if len(cifras) == 11 else cifras) != 8:
            r.avisos.append(f"El {nombre} no tiene 8 cifras: «{valor}».")
    if datos.correo and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", datos.correo):
        r.avisos.append(f"El correo no parece completo: «{datos.correo}».")
    return r


def es_mayor_de_edad(nacimiento: date, hoy: date) -> bool:
    return edad(nacimiento, hoy) >= 18


def nombres_del_contacto(nacimiento: date | None, hoy: date) -> tuple[str, str, str]:
    """Cómo se llama el segundo contacto: título, teléfono y explicación.

    Mientras es menor de edad es su encargado. Al cumplir 18 pasa a ser, solo, un contacto
    de respaldo; el dato guardado es el mismo.
    """
    if nacimiento is None:
        return ("Encargado u otro contacto", "Teléfono del encargado u otro contacto",
                "Los menores de edad necesitan un encargado. Escriba la fecha de nacimiento para saber si es el caso.")
    if es_mayor_de_edad(nacimiento, hoy):
        return ("Otro contacto o de emergencia", "Teléfono del otro contacto",
                "La persona es mayor de edad. Escriba a quién llamar si no responde o en caso de emergencia.")
    return ("Encargado", "Teléfono del encargado",
            "La persona es menor de edad. Al cumplir 18 años, este dato pasará a ser su otro contacto.")


def limpiar_documento(numero: str) -> str:
    """Quita espacios y guiones para comparar. Los ceros del comienzo se conservan."""
    return re.sub(r"[^0-9A-Z]", "", numero.upper())


def cui_correcto(cui: str) -> bool:
    """Comprueba el dígito verificador (el noveno) y el departamento de un CUI de 13 cifras."""
    if not re.fullmatch(r"\d{13}", cui):
        return False
    suma = sum(int(cifra) * peso for cifra, peso in zip(cui[:8], range(2, 10)))
    return suma % 11 == int(cui[8]) and 1 <= int(cui[9:11]) <= 22 and int(cui[11:]) >= 1


# --- Personas parecidas ---------------------------------------------------------------


class Coincidencia(Enum):
    """Los cinco casos del diseño, del más seguro al más débil."""

    MISMA = "Tiene el mismo documento y datos compatibles: es la misma persona"
    DOCUMENTO_AJENO = "Tiene el mismo documento, pero otro nombre u otra fecha de nacimiento"
    CODIGO_AJENO = "Tiene el mismo código del MINEDUC, pero otro documento"
    POSIBLE = "Tiene el mismo nombre y la misma fecha de nacimiento"
    NOMBRE = "Tiene un nombre parecido"

    @property
    def impide_guardar(self) -> bool:
        return self in (Coincidencia.MISMA, Coincidencia.DOCUMENTO_AJENO, Coincidencia.CODIGO_AJENO)


def comparar(a: DatosPersona, b: DatosPersona) -> Coincidencia | None:
    doc_a = {t: limpiar_documento(n) for t, n in a.documentos.items() if n}
    doc_b = {t: limpiar_documento(n) for t, n in b.documentos.items() if n}
    iguales = {t for t in doc_a if doc_a[t] and doc_a[t] == doc_b.get(t)}
    distintos = {t for t in (CUI, EXTRANJERO) if t in doc_a and t in doc_b and doc_a[t] != doc_b[t]}
    nombre = nombres_parecidos(f"{a.nombres} {a.apellidos}", f"{b.nombres} {b.apellidos}")
    fechas_chocan = bool(a.nacimiento and b.nacimiento and a.nacimiento != b.nacimiento)

    if iguales & {CUI, EXTRANJERO}:
        return Coincidencia.MISMA if nombre and not fechas_chocan else Coincidencia.DOCUMENTO_AJENO
    if MINEDUC in iguales:
        if distintos or not nombre or fechas_chocan:
            return Coincidencia.CODIGO_AJENO
        return Coincidencia.MISMA
    if nombre and a.nacimiento and a.nacimiento == b.nacimiento:
        return Coincidencia.POSIBLE
    return Coincidencia.NOMBRE if nombre else None


class Indice:
    """Personas ordenadas por sus palabras y sus documentos, para no comparar a cada una con todas las demás."""

    def __init__(self):
        self.datos: dict[str, DatosPersona] = {}
        self._por: dict[str, set[str]] = {}

    def agregar(self, clave: str, datos: DatosPersona) -> None:
        self.datos[clave] = datos
        for senal in self._senales(datos):
            self._por.setdefault(senal, set()).add(clave)

    def buscar(self, datos: DatosPersona) -> list[tuple[str, "Coincidencia"]]:
        """Quienes podrían ser la misma, primero los casos más seguros."""
        claves = sorted(set().union(*(self._por.get(s, ()) for s in self._senales(datos))))
        halladas = [(clave, caso) for clave in claves if (caso := comparar(datos, self.datos[clave]))]
        return sorted(halladas, key=lambda h: list(Coincidencia).index(h[1]))

    @staticmethod
    def _senales(datos: DatosPersona) -> set[str]:
        return {*_palabras(f"{datos.nombres} {datos.apellidos}"), *(f"#{limpiar_documento(n)}" for n in datos.documentos.values() if n)}


def sin_tildes(texto: str) -> str:
    """Para buscar y comparar: minúsculas, sin tildes y sin espacios de más."""
    separado = unicodedata.normalize("NFD", texto.lower())
    return " ".join("".join(c for c in separado if not unicodedata.combining(c)).split())


def nombres_parecidos(uno: str, otro: str) -> bool:
    """Tolera tildes, orden, una letra distinta y que falte uno de los nombres."""
    a, b = _palabras(uno), _palabras(otro)
    corto, largo = sorted((a, b), key=len)
    if len(corto) < 2 or not set(corto) & set(largo):
        return False
    libres = list(largo)
    encontradas = 0
    for palabra in corto:
        mejor = max(libres, key=lambda otra: _parecido(palabra, otra), default=None)
        if mejor and _parecido(palabra, mejor) >= 0.8:
            libres.remove(mejor)
            encontradas += 1
    # Con solo dos palabras en común hay demasiadas casualidades.
    return encontradas == len(corto) and (len(corto) >= 3 or len(largo) == 2)


@lru_cache(maxsize=50_000)
def _parecido(una: str, otra: str) -> float:
    """De 0 a 1. Se recuerda, porque los mismos nombres y apellidos se comparan una y otra vez."""
    return 1.0 if una == otra else SequenceMatcher(None, una, otra).ratio()


def _palabras(nombre: str) -> list[str]:
    return [p for p in re.findall(r"[a-z]+", sin_tildes(nombre)) if p not in ("de", "del", "la", "las", "los", "y")]

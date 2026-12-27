"""Registrar a varias personas de una vez desde un Excel: una lista sencilla o la planilla de asistencia de una actividad.

El archivo solo se lee. Primero se muestra qué se entendió; se guarda después, con lo que se haya corregido.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from cmc.datos import personas
from cmc.datos.base import BaseDeDatos
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.documentos.leer_hoja import fecha_de, leer_hojas
from cmc.reglas import catalogos
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC, Coincidencia, DatosPersona, cui_correcto, limpiar_documento, sin_tildes

# Columna de la lista, el dato de la ficha y qué se escribe en ella.
COLUMNAS = (
    ("Apellidos", "apellidos", "Obligatorio"),
    ("Nombres", "nombres", "Obligatorio"),
    ("DPI o CUI", "documento", "Si no lo tiene, déjelo vacío. También sirve un documento de otro país"),
    ("Código MINEDUC", "MINEDUC", "Solo estudiantes que lo tengan"),
    ("Fecha de nacimiento", "nacimiento", "Día/mes/año, por ejemplo 5/3/2010"),
    ("Sexo", "sexo", "F o M; también Mujer u Hombre"),
    ("Etnia", "etnia", ", ".join(catalogos.ETNIAS)),
    ("Comunidad lingüística", "comunidad_linguistica", "Su nombre o su número en la planilla"),
    ("Nacionalidad", "nacionalidad", "Por ejemplo Guatemalteca"),
    ("Teléfono", "telefono", "El de la persona"),
    ("Municipio", "municipio", "Donde vive"),
)
# Otras formas en que suelen venir los títulos.
TITULOS = {sin_tildes(titulo): dato for titulo, dato, _ in COLUMNAS} | {
    "nombre": "completo", "nombre completo": "completo", "nombres y apellidos": "completo", "apellidos y nombres": "completo", "dpi": "documento", "cui": "documento",
    "identificacion": "documento", "documento": "documento", "nacimiento": "nacimiento", "comunidad": "comunidad_linguistica", "apellido": "apellidos",
    "codigo personal": "MINEDUC", "codigo": "MINEDUC", "genero": "sexo", "celular": "telefono", "pueblo": "etnia",
}
# En la planilla de la actividad estos datos se marcan con una X. «M» es mujer y «H» es hombre.
MARCAS = {"m": ("sexo", "F"), "h": ("sexo", "M"), "ladino": ("etnia", "Ladino"), "maya": ("etnia", "Maya"),
          "garifuna": ("etnia", "Garífuna"), "xinca": ("etnia", "Xinca")}
SEXOS = {"f": "F", "femenino": "F", "mujer": "F", "m": "M", "masculino": "M", "hombre": "M", "h": "M"}
_ENLACES = {"de", "del", "la", "las", "los", "y"}


@dataclass
class Fila:
    """Una persona del archivo y qué se hará con ella."""
    lugar: str                          # hoja y fila, para encontrarla en el archivo
    datos: dict
    documentos: dict[str, str]
    avisos: list[str] = field(default_factory=list)
    parecidas: list[personas.Parecida] = field(default_factory=list)
    ficha: str | None = None            # su ficha; vacío: una nueva; None: falta decidir

    @property
    def impide_nueva(self) -> bool:
        """Un documento no puede quedar en dos fichas."""
        return any(p.caso.impide_guardar for p in self.parecidas)


def crear_lista_vacia(destino: Path) -> None:
    escribir_hoja(destino, [
        ("Personas", "Una fila por persona. Al terminar, guarde el archivo y tráigalo desde el sistema.", [t for t, *_ in COLUMNAS], []),
        ("Qué va en cada columna", "No cambie los títulos de la hoja «Personas».", ["Columna", "Qué se escribe"], [(t, q) for t, _, q in COLUMNAS]),
    ])


# --- Leer ---


def leer(base: BaseDeDatos, archivo: Path, apellidos_primero: bool = False) -> list[Fila]:
    """Las personas del archivo, ya comparadas con las registradas. «apellidos_primero» se usa si el nombre viene en una sola columna."""
    filas, con_titulos = [], False
    for nombre, hoja in leer_hojas(archivo).items():
        if (inicio := next((n for n, f in enumerate(hoja) if _es_encabezado(f)), None)) is None:
            continue
        con_titulos = True
        titulos = [TITULOS.get(sin_tildes(t)) for t in hoja[inicio]]
        # En la planilla, debajo de «Sexo» y «Etnia» hay otra línea con lo que se marca.
        abajo = [sin_tildes(t) for t in hoja[inicio + 1]] if inicio + 1 < len(hoja) else []
        marcas = {n: MARCAS.get(t) for n, t in enumerate(abajo)} if {"m", "h", "ladino"} <= set(abajo) else {}
        for numero, celdas in enumerate(hoja[inicio + (2 if marcas else 1):], inicio + (3 if marcas else 2)):
            d = {dato: " ".join(celdas[n].split()) for n, dato in enumerate(titulos) if dato and n < len(celdas) and celdas[n] and n not in _marcadas(marcas)}
            if not (d.get("completo") or d.get("nombres") or d.get("apellidos")):
                continue
            for n in _marcadas(marcas):
                if n < len(celdas) and celdas[n]:
                    d[marcas[n][0]] = marcas[n][1]
            filas.append(_entender(f"{nombre}, fila {numero}", d, apellidos_primero))
    if not con_titulos:
        raise ValueError("No se encontraron los títulos de las columnas. El archivo debe tener una fila con «Nombre», o con «Nombres» y "
                         "«Apellidos». Use «Crear lista para llenar…» para ver cómo debe estar.")
    if not filas:
        raise ValueError("El archivo no tiene a ninguna persona escrita.")
    filas = _sin_repetir(filas)
    for fila in filas:
        comparar(base, fila)
    return filas


def _es_encabezado(celdas: list[str]) -> bool:
    datos = {TITULOS.get(sin_tildes(t)) for t in celdas}
    return "completo" in datos or {"nombres", "apellidos"} <= datos


def _marcadas(marcas: dict) -> list[int]:
    return [n for n, m in marcas.items() if m]


def _entender(lugar: str, d: dict[str, str], apellidos_primero: bool) -> Fila:
    if "completo" in d:
        d["nombres"], d["apellidos"] = separar_nombre(d.pop("completo"), apellidos_primero)
    fila = Fila(lugar, {c: d.get(c, "") for c in ("nombres", "apellidos")}, {})
    if numero := d.get("documento"):
        poner_documento(fila, numero)
    if d.get("MINEDUC"):
        fila.documentos[MINEDUC] = d["MINEDUC"]
    for dato in ("etnia", "nacionalidad", "telefono", "municipio"):
        if d.get(dato):
            fila.datos[dato] = d[dato]
    if d.get("sexo"):
        fila.datos["sexo"] = SEXOS.get(sin_tildes(d["sexo"]))
        if not fila.datos["sexo"]:
            fila.avisos.append(f"El sexo «{d['sexo']}» no se entiende")
    if d.get("comunidad_linguistica"):
        fila.datos["comunidad_linguistica"] = _comunidad(d["comunidad_linguistica"])
        if not fila.datos["comunidad_linguistica"]:
            fila.avisos.append(f"La comunidad «{d['comunidad_linguistica']}» no está en el catálogo")
    try:
        dia = fecha_de(d.get("nacimiento", ""))
        fila.datos["nacimiento"] = dia.isoformat() if dia else None
    except ValueError as error:
        fila.avisos.append(str(error))
    return fila


def poner_documento(fila: Fila, numero: str) -> None:
    """Decide si es un DPI o de otro país. Un DPI mal copiado se guarda, pero se avisa."""
    limpio = limpiar_documento(numero)
    fila.documentos.pop(CUI, None), fila.documentos.pop(EXTRANJERO, None)
    fila.avisos = [a for a in fila.avisos if "DPI" not in a]
    if limpio:
        es_dpi = limpio.isdigit() and 12 <= len(limpio) <= 14
        fila.documentos[CUI if es_dpi else EXTRANJERO] = numero
        if es_dpi and not cui_correcto(limpio):
            fila.avisos.append("Revise el DPI: un número no coincide")


def _comunidad(escrita: str) -> int | None:
    if escrita.isdigit():
        return int(escrita) if int(escrita) in catalogos.COMUNIDADES_LINGUISTICAS else None
    letras = lambda t: re.sub(r"[^a-z]", "", sin_tildes(t))  # noqa: E731
    return next((n for n, c in catalogos.COMUNIDADES_LINGUISTICAS.items() if letras(c) == letras(escrita)), None)


def separar_nombre(completo: str, apellidos_primero: bool = False) -> tuple[str, str]:
    """Nombres y apellidos. Con coma no hay duda; sin ella, los apellidos son las dos últimas palabras (o las dos primeras)."""
    if "," in completo:
        apellidos, nombres = completo.split(",", 1)
        return nombres.strip(), apellidos.strip()
    partes: list[str] = []  # «de León» cuenta como una sola
    enlace = ""
    for palabra in completo.split():
        if palabra.lower() in _ENLACES:
            enlace += palabra + " "
        else:
            partes.append(enlace + palabra)
            enlace = ""
    cuantos = 1 if len(partes) == 2 else 2
    if len(partes) < 2:
        return completo, ""
    if apellidos_primero:
        return " ".join(partes[cuantos:]), " ".join(partes[:cuantos])
    return " ".join(partes[:-cuantos]), " ".join(partes[-cuantos:])


def _palabras(nombres: str, apellidos: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", sin_tildes(f"{nombres} {apellidos}")))


def _sin_repetir(filas: list[Fila]) -> list[Fila]:
    """En una planilla de varias fechas la misma persona aparece varias veces: queda una, con los datos de todas."""
    unicas: list[Fila] = []
    for fila in filas:
        igual = next((u for u in unicas if _palabras(u.datos["nombres"], u.datos["apellidos"]) == _palabras(fila.datos["nombres"], fila.datos["apellidos"])
                      and all(limpiar_documento(u.documentos.get(t, n)) == limpiar_documento(n) for t, n in fila.documentos.items())
                      and (u.datos.get("nacimiento") or fila.datos.get("nacimiento")) == (fila.datos.get("nacimiento") or u.datos.get("nacimiento"))), None)
        if igual:
            igual.datos |= {c: v for c, v in fila.datos.items() if v and not igual.datos.get(c)}
            igual.documentos = fila.documentos | igual.documentos
        else:
            unicas.append(fila)
    return unicas


def comparar(base: BaseDeDatos, fila: Fila) -> None:
    """Busca su ficha y propone qué hacer. Con el mismo documento, o el nombre completo igual y una sola ficha, propone esa."""
    dia = fila.datos.get("nacimiento")
    datos = DatosPersona(fila.datos["nombres"], fila.datos["apellidos"], fecha_de(dia or ""), fila.documentos)
    fila.parecidas = personas.parecidas(base, datos)[:5]
    seguras = [p for p in fila.parecidas if p.caso == Coincidencia.MISMA] or [
        p for p in fila.parecidas if p.caso in (Coincidencia.POSIBLE, Coincidencia.NOMBRE) and (not dia or p.nacimiento in (None, datos.nacimiento))
        and _palabras(p.nombre, "") == _palabras(datos.nombres, datos.apellidos) and not _otro_documento(base, p.id, fila.documentos)]
    fila.ficha = "" if not fila.parecidas else seguras[0].id if len(seguras) == 1 else None


def _otro_documento(base, persona_id: str, documentos: dict[str, str]) -> bool:
    suyos = personas.leer(base, persona_id)["documentos"]
    return any(t in suyos and limpiar_documento(suyos[t]) != limpiar_documento(n) for t, n in documentos.items())


# --- Guardar ---


def guardar(base: BaseDeDatos, filas: list[Fila]) -> tuple[list[str], int]:
    """Todo o nada. Devuelve las fichas, en el orden del archivo, y cuántas son nuevas.

    A quien ya tenía ficha solo se le agrega lo que le falte; lo escrito no se cambia.
    """
    ids, nuevas = [], 0
    with base.transaccion():
        for fila in filas:
            if fila.ficha:
                personas.completar(base, fila.ficha, fila.datos, fila.documentos, "Desde un Excel")
                suya = fila.ficha
            else:
                suya = personas.guardar(base, None, fila.datos, fila.documentos)
                nuevas += 1
            if suya not in ids:
                ids.append(suya)
    return ids, nuevas

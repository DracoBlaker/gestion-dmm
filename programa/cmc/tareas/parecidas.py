"""Encontrar fichas que podrían ser de la misma persona y unir dos o más en una sola."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from itertools import combinations

from cmc.datos import personas
from cmc.datos.base import BaseDeDatos, ahora
from cmc.reglas.personas import Coincidencia, DatosPersona, comparar, limpiar_documento, sin_tildes


MAXIMO_JUNTAS = 5


@dataclass(frozen=True)
class Grupo:
    """Fichas que se parecen entre sí, con la razón más fuerte."""
    ids: tuple[str, ...]
    nombres: tuple[str, ...]
    caso: Coincidencia


def buscar(base: BaseDeDatos) -> list[Grupo]:
    """Todos los grupos de fichas parecidas en uso, primero los más seguros."""
    documentos: dict[str, dict[str, str]] = defaultdict(dict)
    for f in base.filas("SELECT persona_id, tipo, numero FROM documento_persona WHERE anulado_en IS NULL"):
        documentos[f["persona_id"]][f["tipo"]] = f["numero"]
    fichas = {f["id"]: DatosPersona(f["nombres"], f["apellidos"], date.fromisoformat(f["nacimiento"]) if f["nacimiento"] else None, documentos.get(f["id"], {}))
              for f in base.filas("SELECT id, nombres, apellidos, nacimiento FROM persona WHERE anulado_en IS NULL")}
    distintas = {(f["una"], f["otra"]) for f in base.filas("SELECT una, otra FROM no_es_la_misma")}
    pares = {}
    for par in _candidatos(fichas) - distintas:
        una, otra = fichas[par[0]], fichas[par[1]]
        caso = comparar(una, otra)
        if caso and (caso != Coincidencia.NOMBRE or _pudo_ser_un_error(una.nacimiento, otra.nacimiento)):
            pares[par] = caso
    grupos = []
    for ids in _reunir(pares):
        # Muchas juntas no se pueden revisar en una ventana: van de dos en dos.
        grupos += [ids] if len(ids) <= MAXIMO_JUNTAS else [list(par) for par in pares if set(par) <= set(ids)]
    return sorted((_grupo(ids, fichas, pares) for ids in grupos), key=lambda g: (list(Coincidencia).index(g.caso), sin_tildes(g.nombres[0])))


def _pudo_ser_un_error(una: date | None, otra: date | None) -> bool:
    """Con un nombre parecido, dos fechas muy distintas son de dos personas. Si cambia solo el día, el mes o el año, pudo copiarse mal."""
    if una is None or otra is None:
        return True
    iguales = (una.day == otra.day) + (una.month == otra.month) + (una.year == otra.year)
    return iguales >= 2 or (una.day, una.month, una.year) == (otra.month, otra.day, otra.year)


def _candidatos(fichas: dict[str, DatosPersona]) -> set[tuple[str, str]]:
    """Solo se comparan las que comparten un documento o dos palabras del nombre. Compararlas todas tardaría mucho."""
    por_dato = defaultdict(set)
    for persona_id, f in fichas.items():
        for tipo, numero in f.documentos.items():
            if limpio := limpiar_documento(numero):
                por_dato[tipo, limpio].add(persona_id)
        palabras = sorted(set(sin_tildes(f"{f.nombres} {f.apellidos}").split()) - {"de", "del", "la", "las", "los", "y"})
        for dos in combinations(palabras, 2):
            por_dato[dos].add(persona_id)
    return {tuple(sorted(par)) for ids in por_dato.values() if len(ids) > 1 for par in combinations(ids, 2)}


def _reunir(pares) -> list[list[str]]:
    """Si A se parece a B y B a C, las tres se revisan juntas."""
    vecinos = defaultdict(set)
    for una, otra in pares:
        vecinos[una].add(otra)
        vecinos[otra].add(una)
    grupos, vistas = [], set()
    for inicio in vecinos:
        if inicio in vistas:
            continue
        grupo, por_ver = [], [inicio]
        while por_ver:
            actual = por_ver.pop()
            if actual not in vistas:
                vistas.add(actual)
                grupo.append(actual)
                por_ver += vecinos[actual]
        grupos.append(grupo)
    return grupos


def _grupo(ids: list[str], fichas, pares) -> Grupo:
    ids = sorted(ids, key=lambda i: sin_tildes(f"{fichas[i].apellidos} {fichas[i].nombres}"))
    casos = [pares[p] for p in (tuple(sorted(dos)) for dos in combinations(ids, 2)) if p in pares]
    return Grupo(tuple(ids), tuple(f"{fichas[i].apellidos}, {fichas[i].nombres}" for i in ids), min(casos, key=list(Coincidencia).index))


def son_distintas(base: BaseDeDatos, ids) -> None:
    """No se vuelven a proponer juntas."""
    with base.transaccion():
        for una, otra in (sorted(par) for par in combinations(ids, 2)):
            base.ejecutar("INSERT OR IGNORE INTO no_es_la_misma VALUES (?, ?, ?)", (una, otra, ahora()))


def olvidar(base: BaseDeDatos, ids) -> None:
    """Deshace «son_distintas»."""
    with base.transaccion():
        for una, otra in (sorted(par) for par in combinations(ids, 2)):
            base.ejecutar("DELETE FROM no_es_la_misma WHERE una = ? AND otra = ?", (una, otra))


def cual_queda(base: BaseDeDatos, ids) -> str:
    """La que tiene más participaciones y, si empatan, la más antigua. Las demás se anulan y apuntan a ella."""
    return min(ids, key=lambda i: (
        -base.fila("SELECT COUNT(*) FROM inscripcion WHERE persona_id = ? AND anulado_en IS NULL", (i,))[0],
        base.fila("SELECT creado_en FROM persona WHERE id = ?", (i,))[0]))


def unir(base: BaseDeDatos, ids, datos: dict, documentos: dict[str, str]) -> str:
    """Une todas en una, con los datos ya revisados. Todo o nada. Devuelve cuál quedó."""
    queda = cual_queda(base, ids)
    with base.transaccion():
        for repetida in (i for i in ids if i != queda):
            personas.unir(base, queda, repetida, datos, documentos)
        if quitados := {t: "" for t in personas.leer(base, queda)["documentos"] if not documentos.get(t)}:
            personas.guardar(base, queda, {}, quitados, "Se quitó al unir fichas")
    return queda


def separar(base: BaseDeDatos, ids, queda: str) -> None:
    """Deshace la unión, de la última a la primera."""
    with base.transaccion():
        for repetida in reversed([i for i in ids if i != queda]):
            personas.reactivar(base, repetida)

"""Ortografía en español, sin internet. Usa el mismo tipo de diccionario que LibreOffice.

Hay dos maneras de revisar:
  - TEXTO, para lo que se redacta: marca las palabras que no están en el diccionario.
  - NOMBRES, para nombres de personas y lugares: un nombre puede escribirse de muchas formas,
    así que solo marca una tilde que suele llevar y la falta de mayúscula inicial.

Una palabra marcada se puede dejar así: ya no se marca donde está escrita, pero se vuelve a marcar
si alguien la escribe de nuevo. También se puede agregar al diccionario, y no se marca más.
"""

import itertools
import re
import time
from threading import Lock, Timer

from cmc import rutas
from cmc.datos.base import BaseDeDatos
from cmc.datos.consultas import guardar_configuracion, leer_configuracion
from cmc.reglas import catalogos, lugares
from cmc.reglas.nombres import CON_TILDE, UNIONES
from cmc.reglas.personas import sin_tildes

TEXTO, NOMBRES = "texto", "nombres"

PALABRA = re.compile(r"[^\W\d_]+")
SEGUNDOS_PARA_SUGERIR = 1.5
_DEJADAS, _AGREGADAS = "palabras_propias", "palabras_del_diccionario"
# «garcia»: «García»
_TILDES = {sin_tildes(nombre): nombre for nombre in CON_TILDE}
# Municipios, nacionalidades y otros nombres que el sistema ya conoce.
_CONOCIDAS = {p.lower() for frase in (
    *lugares.MUNICIPIOS, *(m for lista in lugares.MUNICIPIOS.values() for m in lista), *catalogos.NACIONALIDADES,
    *catalogos.ETNIAS, *catalogos.COMUNIDADES_LINGUISTICAS.values()) for p in PALABRA.findall(frase)}


class Corrector:
    """Se carga aparte, para no hacer esperar a la ventana. Mientras tanto, todo está bien."""

    def __init__(self, base: BaseDeDatos):
        self._base, self._diccionario = base, None
        self._vistas: dict[str, bool] = {}
        self._dejadas = set(leer_configuracion(base, _DEJADAS).split())
        self._agregadas = set(leer_configuracion(base, _AGREGADAS).split())
        # Leer el diccionario ocupa el equipo un par de segundos: primero se deja aparecer la ventana.
        self._carga = Timer(0 if _leido else ESPERA, self._cargar)
        self._carga.daemon = True
        self._carga.start()

    def _cargar(self) -> None:
        from spylls.hunspell import Dictionary

        global _leido
        with _TURNO:
            if _leido is None:
                _leido = Dictionary.from_files(str(rutas.carpeta_del_programa() / "diccionario" / "es_GT"))
        self._diccionario = _leido

    @property
    def listo(self) -> bool:
        return self._diccionario is not None

    def esperar(self) -> None:
        self._carga.join()

    def errores(self, texto: str, manera: str = TEXTO, escritas=frozenset()) -> list[tuple[int, int]]:
        """Dónde empieza y cuánto mide cada palabra que conviene revisar.

        «escritas» son las que se acaban de escribir: se revisan aunque antes se hayan dejado así.
        """
        if manera == TEXTO and not self.listo:
            return []
        return [(p.start(), len(p[0])) for p in PALABRA.finditer(texto)
                if not self._aceptada(p[0].lower(), escritas)
                and (self._nombre_corregido(p[0]) if manera == NOMBRES else not self._bien(p[0], texto[:p.start()]))]

    def _aceptada(self, palabra: str, escritas) -> bool:
        return palabra in self._agregadas or (palabra in self._dejadas and palabra not in escritas)

    def _nombre_corregido(self, palabra: str) -> str:
        """Cómo suele escribirse ese nombre, o vacío si ya está bien."""
        if len(palabra) < 2 or palabra.isupper() or palabra in UNIONES:
            return ""
        usual = _TILDES.get(sin_tildes(palabra), "") if palabra.lower() == sin_tildes(palabra) else ""
        usual = usual or palabra[0].upper() + palabra[1:]
        return usual if usual != palabra else ""

    def _bien(self, palabra: str, antes: str) -> bool:
        if len(palabra) < 2 or palabra.isupper():
            return True  # letras sueltas y siglas
        # Una mayúscula en medio de la frase es un nombre propio: solo se revisa su tilde.
        if palabra[0].isupper() and antes.strip() and antes.rstrip()[-1] not in ".:;!?¡¿«\"-":
            return not self._nombre_corregido(palabra)
        if palabra not in self._vistas:
            self._vistas[palabra] = palabra.lower() in _CONOCIDAS or self._diccionario.lookup(palabra)
        return self._vistas[palabra]

    def sugerir(self, palabra: str, manera: str = TEXTO) -> list[str]:
        """Hasta cinco, sin tardar más de lo que se espera con gusto."""
        nombre = self._nombre_corregido(palabra)
        if manera == NOMBRES:
            return [nombre] if nombre else []
        halladas = [nombre] if nombre and palabra[0].isupper() else []
        limite = time.monotonic() + SEGUNDOS_PARA_SUGERIR
        for sugerida in itertools.islice(self._diccionario.suggest(palabra), 5):
            if " " not in sugerida and "-" not in sugerida and sugerida not in halladas:
                halladas.append(sugerida)
            if time.monotonic() > limite:
                break
        return halladas[:5]

    def dejar(self, palabra: str) -> None:
        """No la marca donde ya está escrita. Si se escribe otra vez, vuelve a marcarla."""
        self._dejadas.add(palabra.lower())
        guardar_configuracion(self._base, _DEJADAS, " ".join(sorted(self._dejadas)))

    def agregar(self, palabra: str) -> None:
        """La agrega al diccionario: no se marca nunca más."""
        self._agregadas.add(palabra.lower())
        guardar_configuracion(self._base, _AGREGADAS, " ".join(sorted(self._agregadas)))


def palabra_en(texto: str, lugar: int) -> str:
    """La palabra que está en ese lugar, en minúsculas, o vacío."""
    return next((p[0].lower() for p in PALABRA.finditer(texto) if p.start() <= lugar <= p.end()), "")


_actual: Corrector | None = None
ESPERA = 1.0   # segundos
_leido, _TURNO = None, Lock()   # el diccionario tarda en leerse y no cambia: se lee una sola vez


def corrector(base: BaseDeDatos | None = None) -> Corrector | None:
    """Uno solo para toda la ventana. Al restaurar un respaldo se hace otro.

    Sin «base» devuelve el que ya está en uso, o None si todavía no hay.
    """
    global _actual
    if base is not None and (_actual is None or _actual._base is not base):
        _actual = Corrector(base)
    return _actual

"""El orden en que SIREEX muestra a los estudiantes, para pasar las notas sin buscarlos uno por uno.

Se dedujo de 14 cuadros del MINEDUC, de 2024 a 2026:
  1. Primer apellido. 2. Segundo apellido. 3. Nombres.
  Se comparan en mayúsculas, por el código de cada letra. No es el orden del español: una letra
  con tilde va después de la Z («LOPEZ», «LUNA», «LÓPEZ»).
  Quien no tiene segundo apellido va después de todos los que comparten el primero.
  El apellido de casada no cuenta.
"""

import unicodedata

PARTICULAS = {"DE", "DEL", "LA", "LAS", "LOS"}


def clave(nombres: str, apellidos: str) -> tuple:
    """Para ordenar con sorted(). «apellidos» va sin el de casada."""
    primero, segundo = separar_apellidos(apellidos)
    return primero, segundo == "", segundo, _limpiar(nombres)


def separar_apellidos(apellidos: str) -> tuple[str, str]:
    """«De la Cruz Díaz» es («DE LA CRUZ», «DÍAZ»): esas palabras van con la que sigue."""
    palabras = _limpiar(apellidos).split()
    fin = 0
    while fin < len(palabras) - 1 and palabras[fin] in PARTICULAS:
        fin += 1
    fin += 1
    if fin < len(palabras) - 1 and palabras[fin] == "Y":  # «Sánchez y Sánchez»
        fin += 1
    return " ".join(palabras[:fin]), " ".join(palabras[fin:])


def _limpiar(texto: str) -> str:
    # NFC: «Ó» debe ser una sola letra y no una «O» con la tilde aparte.
    return " ".join(unicodedata.normalize("NFC", texto or "").upper().split())

"""Teléfonos: cómo se leen y cómo se escriben para el teléfono o para Google."""

import re
import secrets
from datetime import date

GUATEMALA = "502"
# Código de país: nombre y cuántas cifras tiene un número sin su código. Guatemala va primero: es la de siempre.
REGIONES = {"502": ("Guatemala", 8), "503": ("El Salvador", 8), "504": ("Honduras", 8), "52": ("México", 10), "501": ("Belice", 7),
            "505": ("Nicaragua", 8), "506": ("Costa Rica", 8), "507": ("Panamá", 8), "1": ("Estados Unidos o Canadá", 10), "34": ("España", 9)}


def para_llamar(escrito: str, region: str = GUATEMALA) -> str:
    """El primer número que haya, con su código de país: «5555 1234 / 2222 3333» da «+50255551234». Vacío si no hay ninguno completo.

    «region» es el código que se agrega a los que no lo traen.
    """
    largo = REGIONES[region][1]
    for hallado in re.finditer(r"\+?\d(?:[\s().-]{0,2}\d)*", escrito or ""):
        cifras = re.sub(r"\D", "", hallado.group())
        if hallado.group().startswith("+"):
            if 10 <= len(cifras) <= 15:
                return f"+{cifras}"
            continue
        if len(cifras) == largo * 2:
            cifras = cifras[:largo]  # dos números separados solo por un espacio
        if len(cifras) == largo:
            return f"+{region}{cifras}"
        if 10 <= len(cifras) <= 15:
            return f"+{cifras}"
    return ""


def iniciales(nombre: str) -> str:
    """«Centro de Computación» da «CC»; un nombre de una sola palabra, sus primeras cuatro letras."""
    palabras = [p for p in re.findall(r"\w+", nombre) if len(p) > 3 or p.isupper()]
    if len(palabras) > 1:
        return "".join(p[0] for p in palabras).upper()
    return (palabras[0] if palabras else nombre.strip())[:4].upper() if nombre.strip() else ""


def codigo_de_lista(hoy: date) -> str:
    """Para nombrar los contactos de una vez y saber después qué lista era: «27A-K7P», con el año, el mes en letra y tres signos."""
    return f"{hoy:%y}{'ABCDEFGHIJKL'[hoy.month - 1]}-" + "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(3))

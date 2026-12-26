"""Teléfonos: cómo se leen y cómo se escriben para el teléfono o para Google."""

import re

GUATEMALA = "502"


def para_llamar(escrito: str) -> str:
    """El primer número que haya, con su código de país: «5555 1234 / 2222 3333» da «+50255551234». Vacío si no hay ninguno completo."""
    for hallado in re.finditer(r"\+?\d(?:[\s().-]{0,2}\d)*", escrito or ""):
        cifras = re.sub(r"\D", "", hallado.group())
        if len(cifras) == 16 and not hallado.group().startswith("+"):
            cifras = cifras[:8]  # dos números separados solo por un espacio
        if len(cifras) == 8:
            return f"+{GUATEMALA}{cifras}"
        if 10 <= len(cifras) <= 15:
            return f"+{cifras}"
    return ""

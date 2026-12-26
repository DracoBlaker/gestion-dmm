"""Cómo se comparan los datos de una tabla al ordenarla: las fechas como fechas y los números como números."""

import re

from cmc.reglas.calendario import DIAS, entender_hora

_FECHA = re.compile(r"(?:desde )?(\d{2})/(\d{2})(?:/(\d{4}))?(?: (\d{2}:\d{2}))?")
_HORA = re.compile(r"\d{1,2}:\d{2} [ap]\. m\.")
_NUMERO = re.compile(r"\d[\d,]*(?= |$)")


def clave_de_orden(escrito: str) -> tuple | None:
    """Lo que se compara en lugar del texto. None si no hay nada escrito."""
    escrito = escrito.strip()
    if not escrito:
        return None
    if f := _FECHA.match(escrito):
        return 0, f[3] or "", f[2], f[1], f[4] or ""
    if h := _HORA.match(escrito):
        return 1, entender_hora(h[0]).isoformat()
    if n := _NUMERO.match(escrito):
        return 2, int(n[0].replace(",", ""))
    if escrito.split(",")[0].lower() in DIAS:
        return 3, DIAS.index(escrito.split(",")[0].lower()), escrito
    return 4, _para_ordenar(escrito)


def _para_ordenar(texto: str) -> list:
    """Sin tildes ni mayúsculas, con la ñ después de la n, y con «L2» antes de «L10»."""
    llano = texto.lower().translate(str.maketrans("áéíóúü", "aeiouu")).replace("ñ", "n~")
    return [(1, int(p), "") if p.isdigit() else (0, 0, p) for p in re.split(r"(\d+)", llano) if p]

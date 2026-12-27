"""Lee las hojas de un archivo de Excel, sin instalar nada más. Solo lee: el archivo no cambia."""

import re
from datetime import date, datetime, timedelta
from pathlib import Path

from cmc.documentos.paquete import R, RELACIONES, ErrorDePlantilla, Paquete

_X = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def leer_hojas(archivo: Path) -> dict[str, list[list[str]]]:
    """Cada hoja con sus filas. Todo sale como texto, tal como está guardado; una fecha de Excel sale como número."""
    try:
        paquete = Paquete(archivo)
        libro = paquete.leer("xl/workbook.xml")
        lugares = {r.get("Id"): r.get("Target") for r in paquete.leer("xl/_rels/workbook.xml.rels").iter(f"{{{RELACIONES}}}Relationship")}
    except ErrorDePlantilla as error:
        raise ValueError("No se pudo leer el archivo. Debe ser un Excel (.xlsx) y no estar dañado ni protegido con contraseña.") from error
    comunes = []
    if "xl/sharedStrings.xml" in paquete.partes:
        comunes = [_junto(uno) for uno in paquete.leer("xl/sharedStrings.xml").iter(f"{_X}si")]
    hojas = {}
    for hoja in libro.iter(f"{_X}sheet"):
        lugar = lugares[hoja.get(f"{{{R}}}id")].lstrip("/")
        hojas[hoja.get("name")] = _filas(paquete.leer(lugar if lugar.startswith("xl/") else f"xl/{lugar}"), comunes)
    return hojas


def _junto(pieza) -> str:
    """El texto de una celda, aunque tenga partes con distinta letra. Lo que va en «rPh» es pronunciación."""
    return "".join(t.text or "" for t in pieza.iter(f"{_X}t") if t.getparent().tag != f"{_X}rPh")


def _filas(raiz, comunes: list[str]) -> list[list[str]]:
    filas: list[list[str]] = []
    for fila in raiz.iter(f"{_X}row"):
        numero = int(fila.get("r") or len(filas) + 1)
        while len(filas) < numero:  # las filas vacías no están en el archivo
            filas.append([])
        for celda in fila.iter(f"{_X}c"):
            lugar = _columna(celda.get("r")) if celda.get("r") else len(filas[-1])
            filas[-1] += [""] * (lugar + 1 - len(filas[-1]))
            filas[-1][lugar] = _valor(celda, comunes)
    return filas


def _valor(celda, comunes: list[str]) -> str:
    clase, valor = celda.get("t"), celda.findtext(f"{_X}v") or ""
    if clase == "inlineStr":
        return _junto(celda).strip()
    if clase == "s":
        return comunes[int(valor)].strip()
    if clase in (None, "n") and re.fullmatch(r"-?\d+\.0+", valor):
        return valor.split(".")[0]
    return "" if clase == "e" else valor.strip()


def _columna(lugar: str) -> int:
    """A1 es 0 y AA1 es 26."""
    numero = 0
    for letra in re.match(r"[A-Z]+", lugar).group():
        numero = numero * 26 + ord(letra) - 64
    return numero - 1


def fecha_de(texto: str) -> date | None:
    """Entiende el número de una fecha de Excel, «5/3/2010» y «2010-03-05». Da ValueError si no es ninguna."""
    if not texto:
        return None
    if re.fullmatch(r"\d{4,5}(\.\d+)?", texto):
        return date(1899, 12, 30) + timedelta(days=int(float(texto)))
    for forma in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto.split(" ")[0], forma).date()
        except ValueError:
            pass
    raise ValueError(f"La fecha «{texto}» no se entiende")

"""Escribe una lista en un archivo de Excel nuevo, sin plantilla y sin instalar nada más.

Un .xlsx es un .zip con archivos XML. Aquí se escriben solo los que Excel y LibreOffice necesitan.
"""

import re
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_HOJA = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_TIPO = "application/vnd.openxmlformats-officedocument.spreadsheetml"
# Estilos: 0 normal, 1 título, 2 encabezado con fondo, 3 dato con borde.
_ESTILOS = f"""{_XML}<styleSheet xmlns="{_HOJA}"><fonts count="3"><font><sz val="11"/><name val="Calibri"/></font>
<font><b/><sz val="14"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>
<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFE8ECF2"/></patternFill></fill></fills>
<borders count="2"><border/><border><left style="thin"><color rgb="FFB8C0CC"/></left><right style="thin"><color rgb="FFB8C0CC"/></right>
<top style="thin"><color rgb="FFB8C0CC"/></top><bottom style="thin"><color rgb="FFB8C0CC"/></bottom></border></borders>
<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="4"><xf/><xf fontId="1" applyFont="1"/>
<xf fontId="2" fillId="2" borderId="1" applyFont="1" applyFill="1" applyBorder="1"/>
<xf borderId="1" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>"""


def escribir_hoja(destino: Path, secciones: list[tuple]) -> None:
    """Cada sección es (título, detalle, columnas, filas) y va en su propia hoja."""
    nombres = _nombres_de_hoja([titulo for titulo, *_ in secciones])
    provisional = destino.with_name(destino.name + ".parcial")
    numeros = range(1, len(secciones) + 1)
    with ZipFile(provisional, "w", ZIP_DEFLATED) as archivo:
        archivo.writestr("[Content_Types].xml", _XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         f'<Override PartName="/xl/workbook.xml" ContentType="{_TIPO}.sheet.main+xml"/>'
                         f'<Override PartName="/xl/styles.xml" ContentType="{_TIPO}.styles+xml"/>'
                         + "".join(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="{_TIPO}.worksheet+xml"/>' for n in numeros)
                         + "</Types>")
        archivo.writestr("_rels/.rels", _relaciones([("officeDocument", "xl/workbook.xml")]))
        archivo.writestr("xl/_rels/workbook.xml.rels", _relaciones(
            [*(("worksheet", f"worksheets/sheet{n}.xml") for n in numeros), ("styles", "styles.xml")]))
        archivo.writestr("xl/workbook.xml", f'{_XML}<workbook xmlns="{_HOJA}" xmlns:r="{_REL}"><sheets>' + "".join(
            f'<sheet name={quoteattr(nombre)} sheetId="{n}" r:id="r{n}"/>' for n, nombre in enumerate(nombres, 1)) + "</sheets></workbook>")
        archivo.writestr("xl/styles.xml", _ESTILOS)
        for n, seccion in enumerate(secciones, 1):
            archivo.writestr(f"xl/worksheets/sheet{n}.xml", _hoja(*seccion))
    provisional.replace(destino)


def _relaciones(partes) -> str:
    return (_XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(f'<Relationship Id="r{n}" Type="{_REL}/{clase}" Target="{lugar}"/>' for n, (clase, lugar) in enumerate(partes, 1))
            + "</Relationships>")


def _hoja(titulo: str, detalle: str, columnas, filas) -> str:
    """Todo va como texto: así un teléfono o un DPI no pierde ceros ni se redondea."""
    renglones = [(1, [titulo]), (0, [detalle]), (0, []), (2, columnas), *((3, f) for f in filas)]
    anchos = "".join(f'<col min="{n}" max="{n}" width="{ancho}" customWidth="1"/>' for n, ancho in enumerate(
        (min(45, max(10, 3 + max(len(str(v)) for v in (nombre, *(f[n] for f in filas))))) for n, nombre in enumerate(columnas)), 1))
    cuerpo = "".join(
        f'<row r="{fila}">' + "".join(f'<c r="{_letra(n)}{fila}" s="{estilo}" t="inlineStr"><is><t xml:space="preserve">{_limpio(v)}</t></is></c>'
                                      for n, v in enumerate(valores)) + "</row>"
        for fila, (estilo, valores) in enumerate(renglones, 1))
    ultima = f"{_letra(len(columnas) - 1)}{4 + len(filas)}"
    return (f'{_XML}<worksheet xmlns="{_HOJA}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="4" topLeftCell="A5" activePane="bottomLeft" '
            f'state="frozen"/></sheetView></sheetViews><cols>{anchos}</cols><sheetData>{cuerpo}</sheetData>'
            f'<autoFilter ref="A4:{ultima}"/></worksheet>')


def _limpio(valor) -> str:
    return escape(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(valor)))


def _letra(columna: int) -> str:
    """0 es A y 26 es AA."""
    letras = ""
    columna += 1
    while columna:
        columna, resto = divmod(columna - 1, 26)
        letras = chr(65 + resto) + letras
    return letras


def _nombres_de_hoja(titulos: list[str]) -> list[str]:
    """Excel admite hasta 31 letras, sin algunos signos y sin repetir."""
    nombres: list[str] = []
    for titulo in titulos:
        limpio = nombre = re.sub(r"[\[\]:*?/\\']", " ", titulo).strip()[:31] or "Lista"
        n = 2
        while nombre.lower() in (x.lower() for x in nombres):
            nombre = f"{limpio[:27]} ({n})"
            n += 1
        nombres.append(nombre)
    return nombres

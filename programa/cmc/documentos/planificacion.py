"""Escribe en Word la planificación de un período, con el mismo orden que ya usan las oficinas.

No necesita plantilla: un .docx es un .zip con archivos XML y aquí se escriben solo los necesarios.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from cmc.reglas.calendario import DIAS, MESES, unir_en_frase
from cmc.reglas.periodos import Periodo

_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PAQUETE = "http://schemas.openxmlformats.org/package/2006"
_TIPO = "application/vnd.openxmlformats-officedocument.wordprocessingml"
# Carta horizontal con márgenes de 1.8 cm, en veinteavos de punto. Las columnas suman el ancho que queda.
ANCHO, ALTO, MARGEN = 15840, 12240, 1020
COLUMNAS = {"Fecha": 2350, "Actividad": 4600, "Lugar": 2400, "Hora": 2250, "Recursos": 2200}
VEHICULO = "Necesita vehículo"


@dataclass(frozen=True)
class Encabezado:
    institucion: str = ""
    direccion: str = ""
    oficina: str = ""
    encargado: str = ""


@dataclass(frozen=True)
class Renglon:
    dia: date
    actividad: str
    lugar: str = ""
    hora: str = ""
    recursos: str = ""
    vehiculo: bool = False
    asueto: bool = False

    @property
    def fecha(self) -> str:
        return f"{DIAS[self.dia.weekday()].capitalize()} {self.dia:%d/%m/%Y}"


def titulo_de(periodo: Periodo) -> str:
    """«Planificación semanal», «mensual» o solo «Planificación»."""
    dias = (periodo.hasta - periodo.desde).days + 1
    return "Planificación semanal" if dias <= 7 else "Planificación mensual" if periodo.es_un_mes else "Planificación"


def columnas_y_filas(lista: list[Renglon]) -> tuple[list[str], list[tuple]]:
    """La columna del vehículo aparece solo si alguna actividad lo necesita. De un mismo día, la fecha se escribe una vez."""
    con_vehiculo, filas, anterior = any(r.vehiculo for r in lista), [], None
    for r in lista:
        filas.append(("" if r.dia == anterior else r.fecha, r.actividad, r.lugar, r.hora, r.recursos, *(["Sí" if r.vehiculo else ""] if con_vehiculo else [])))
        anterior = r.dia
    return [*COLUMNAS, *([VEHICULO] if con_vehiculo else [])], filas


def escribir_planificacion(destino: Path, arriba: Encabezado, periodo: Periodo, lista: list[Renglon]) -> None:
    provisional = destino.with_name(destino.name + ".parcial")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(provisional, "w", ZIP_DEFLATED) as archivo:
        archivo.writestr("[Content_Types].xml", f'{_XML}<Types xmlns="{_PAQUETE}/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         f'<Override PartName="/word/document.xml" ContentType="{_TIPO}.document.main+xml"/>'
                         f'<Override PartName="/word/styles.xml" ContentType="{_TIPO}.styles+xml"/></Types>')
        archivo.writestr("_rels/.rels", f'{_XML}<Relationships xmlns="{_PAQUETE}/relationships">'
                         f'<Relationship Id="r1" Type="{_REL}/officeDocument" Target="word/document.xml"/></Relationships>')
        archivo.writestr("word/_rels/document.xml.rels", f'{_XML}<Relationships xmlns="{_PAQUETE}/relationships">'
                         f'<Relationship Id="r1" Type="{_REL}/styles" Target="styles.xml"/></Relationships>')
        archivo.writestr("word/styles.xml", f'{_XML}<w:styles xmlns:w="{_W}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" '
                         'w:cs="Calibri"/><w:sz w:val="21"/><w:lang w:val="es-GT"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0"/></w:pPr>'
                         '</w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
        archivo.writestr("word/document.xml", f'{_XML}<w:document xmlns:w="{_W}"><w:body>{_cuerpo(arriba, periodo, lista)}'
                         f'<w:sectPr><w:pgSz w:w="{ANCHO}" w:h="{ALTO}" w:orient="landscape"/><w:pgMar w:top="{MARGEN}" w:right="{MARGEN}" w:bottom="{MARGEN}" '
                         f'w:left="{MARGEN}" w:header="500" w:footer="500" w:gutter="0"/></w:sectPr></w:body></w:document>')
    provisional.replace(destino)


def _cuerpo(arriba: Encabezado, periodo: Periodo, lista: list[Renglon]) -> str:
    partes = [_parrafo(dicho.upper(), negrita=True, centro=True, tamano=24) for dicho in (arriba.institucion, arriba.direccion, arriba.oficina) if dicho]
    partes.append(_parrafo(titulo_de(periodo), negrita=True, centro=True, tamano=28, despues=160))
    meses = unir_en_frase([MESES[m - 1].capitalize() for _, m in periodo.meses])
    for rotulo, dicho in (("Persona encargada", arriba.encargado), ("Mes" if len(periodo.meses) == 1 else "Meses", f"{meses} de {periodo.hasta.year}"),
                          ("Semana" if titulo_de(periodo).endswith("semanal") else "Fechas", f"del {periodo.desde:%d/%m/%Y} al {periodo.hasta:%d/%m/%Y}")):
        if dicho:
            partes.append(f'<w:p>{_tramo(f"{rotulo}: ", True)}{_tramo(dicho)}</w:p>')
    partes.append(_parrafo("", tamano=12))
    return "".join(partes) + _tabla(lista) + _parrafo("")


def _tabla(lista: list[Renglon]) -> str:
    columnas, filas = columnas_y_filas(lista)
    anchos = list(COLUMNAS.values())
    if len(columnas) > len(anchos):
        anchos = [2350, 3800, 2200, 2250, 1900, 1300]
    borde = "".join(f'<w:{lado} w:val="single" w:sz="4" w:space="0" w:color="808080"/>' for lado in ("top", "left", "bottom", "right", "insideH", "insideV"))
    piezas = [f'<w:tbl><w:tblPr><w:tblW w:w="{sum(anchos)}" w:type="dxa"/><w:tblBorders>{borde}</w:tblBorders><w:tblLayout w:type="fixed"/>'
              '<w:tblCellMar><w:top w:w="50" w:type="dxa"/><w:left w:w="100" w:type="dxa"/><w:bottom w:w="50" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar>'
              f'</w:tblPr><w:tblGrid>{"".join(f"""<w:gridCol w:w="{a}"/>""" for a in anchos)}</w:tblGrid>']
    piezas.append('<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>' + "".join(_celda(c, a, negrita=True, fondo="E8ECF2") for c, a in zip(columnas, anchos)) + "</w:tr>")
    for renglon, fila in zip(lista, filas):
        piezas.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(
            _celda(dicho, a, negrita=n == 0, fondo="FDF0E6" if renglon.asueto else "") for n, (dicho, a) in enumerate(zip(fila, anchos))) + "</w:tr>")
    return "".join(piezas) + "</w:tbl>"


def _celda(dicho: str, ancho: int, negrita: bool = False, fondo: str = "") -> str:
    sombra = f'<w:shd w:val="clear" w:color="auto" w:fill="{fondo}"/>' if fondo else ""
    return f'<w:tc><w:tcPr><w:tcW w:w="{ancho}" w:type="dxa"/>{sombra}</w:tcPr><w:p>{_tramo(dicho, negrita)}</w:p></w:tc>'


def _parrafo(dicho: str, negrita: bool = False, centro: bool = False, tamano: int = 0, despues: int = 0) -> str:
    formato = (f'<w:spacing w:after="{despues}"/>' if despues else "") + ('<w:jc w:val="center"/>' if centro else "")
    return f"<w:p>{f'<w:pPr>{formato}</w:pPr>' if formato else ''}{_tramo(dicho, negrita, tamano)}</w:p>"


def _tramo(dicho: str, negrita: bool = False, tamano: int = 0) -> str:
    formato = ("<w:b/>" if negrita else "") + (f'<w:sz w:val="{tamano}"/>' if tamano else "")
    limpio = "".join(c for c in dicho if c >= " " or c in "\t\n")   # Word no abre un archivo con otros signos de control
    return f"<w:r>{f'<w:rPr>{formato}</w:rPr>' if formato else ''}<w:t xml:space=\"preserve\">{escape(limpio)}</w:t></w:r>"

"""Imprimir: muestra cómo quedará y lo envía a la impresora que se elija.

Sirve para documentos en PDF y para las listas que se ven en pantalla.
"""

import html
from datetime import date
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QTextDocument
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrinterInfo, QPrintPreviewWidget
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QPushButton, QVBoxLayout

from cmc.pantallas.piezas import avisar, texto

PUNTOS_AL_VER, PUNTOS_AL_IMPRIMIR = 110, 300  # por pulgada: en pantalla basta con menos


class DialogoImprimir(QDialog):
    """«pintar» recibe la impresora y si es solo para verlo, y dibuja todas las páginas."""

    def __init__(self, padre, titulo: str, pintar, horizontal: bool = False, volver: str = "Cancelar"):
        super().__init__(padre)
        self.setWindowTitle(f"Imprimir: {titulo}")
        pantalla = self.screen().availableGeometry()
        self.resize(min(1100, pantalla.width() - 60), min(880, pantalla.height() - 60))
        self._pintar = pintar
        self.impresora = QPrinter(QPrinter.PrinterMode.HighResolution)
        self.impresora.setDocName(titulo)
        self.impresora.setPageSize(QPageSize(QPageSize.PageSizeId.Letter))
        if horizontal:
            self.impresora.setPageOrientation(QPageLayout.Orientation.Landscape)
        columna = QVBoxLayout(self)
        fila = QHBoxLayout()
        imprimir, cancelar = QPushButton("Imprimir…", objectName="principal"), QPushButton(volver)
        self._cuantas = texto("", "ayuda")
        fila.addWidget(imprimir)
        fila.addWidget(cancelar)
        menos, mas, completa = QPushButton("−"), QPushButton("+"), QPushButton("Hoja completa")
        menos.setToolTip("Ver más pequeño")
        mas.setToolTip("Ver más grande")
        for boton in (menos, mas, completa):
            fila.addWidget(boton)
        fila.addWidget(self._cuantas, 1)
        columna.addLayout(fila)
        self.vista = QPrintPreviewWidget(self.impresora)
        self.vista.paintRequested.connect(lambda impresora: self._pintar(impresora, True))
        self.vista.previewChanged.connect(self._contar)
        self.vista.fitInView()
        menos.clicked.connect(lambda: self.vista.zoomOut())
        mas.clicked.connect(lambda: self.vista.zoomIn())
        completa.clicked.connect(self.vista.fitInView)
        columna.addWidget(self.vista, 1)
        imprimir.clicked.connect(self._al_imprimir)
        cancelar.clicked.connect(self.reject)

    def _contar(self) -> None:
        hojas = self.vista.pageCount()
        self._cuantas.setText(f"{hojas} {'página' if hojas == 1 else 'páginas'}. La impresora y las copias se eligen en "
                              "el paso siguiente.")

    def _al_imprimir(self) -> None:
        opciones = QPrintDialog(self.impresora, self)
        opciones.setWindowTitle("Elegir impresora")
        if not opciones.exec():
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._pintar(self.impresora, False)
        finally:
            QApplication.restoreOverrideCursor()
        self.accept()


def _abrir(padre, titulo: str, pintar, horizontal: bool = False, volver: str = "Cancelar") -> bool:
    if not QPrinterInfo.availablePrinterNames():
        avisar(padre, "Imprimir", "No se encontró ninguna impresora en este equipo.",
               "Agregue una en la configuración de Windows, en «Impresoras y escáneres», y repita la acción.")
        return False
    return bool(DialogoImprimir(padre, titulo, pintar, horizontal, volver).exec())


# --- Documentos ---


def imprimir_pdf(padre, titulo: str, archivos: list[Path]) -> bool:
    """Devuelve si se envió a la impresora."""
    import pypdfium2

    abiertos = []
    try:
        abiertos.extend(pypdfium2.PdfDocument(a) for a in archivos)
        paginas = [pagina for uno in abiertos for pagina in uno]
        ancho, alto = paginas[0].get_size()
        return _abrir(padre, titulo, lambda i, ver: pintar_paginas(i, paginas, ver), ancho > alto)
    except pypdfium2.PdfiumError as error:
        avisar(padre, "Imprimir", "No se pudo leer el documento.", str(error))
        return False
    finally:
        for uno in abiertos:
            uno.close()


def pintar_paginas(impresora: QPrinter, paginas: list, para_ver: bool) -> None:
    pintor = QPainter()
    impresora.setFullPage(True)  # el documento ya trae sus propios márgenes
    for numero, pagina in enumerate(paginas):
        ancho, alto = pagina.get_size()  # en puntos de 1/72 de pulgada
        impresora.setPageSize(QPageSize(QSizeF(min(ancho, alto), max(ancho, alto)), QPageSize.Unit.Point))
        impresora.setPageOrientation(QPageLayout.Orientation.Landscape if ancho > alto else QPageLayout.Orientation.Portrait)
        if numero:
            impresora.newPage()
        elif not pintor.begin(impresora):
            return
        # Con muchas páginas a la vista, menos puntos para no ocupar demasiada memoria.
        puntos = PUNTOS_AL_IMPRIMIR if not para_ver else PUNTOS_AL_VER if len(paginas) <= 30 else 72
        mapa = pagina.render(scale=puntos / 72, rev_byteorder=True, force_bitmap_format=4)  # 4: cuatro bytes por punto
        imagen = QImage(mapa.buffer, mapa.width, mapa.height, mapa.stride, QImage.Format.Format_RGBX8888)
        hoja = QRectF(impresora.paperRect(QPrinter.Unit.DevicePixel))
        hoja.moveTo(0, 0)
        medida = QSizeF(ancho, alto).scaled(hoja.size(), Qt.AspectRatioMode.KeepAspectRatio)
        lugar = QRectF((hoja.width() - medida.width()) / 2, (hoja.height() - medida.height()) / 2,
                       medida.width(), medida.height())
        pintor.drawImage(lugar, imagen.copy())
    pintor.end()


# --- Listas ---

SIEMPRE = {"Firma"}  # columnas que se imprimen aunque estén vacías


def imprimir_lista(padre, titulo: str, detalle: str, columnas, filas) -> bool:
    """Imprime una tabla. Las columnas que están vacías en todas las filas no se incluyen."""
    secciones = [(titulo, detalle, columnas, filas)]
    return imprimir_secciones(padre, titulo, secciones, "vertical" if formato_para(secciones) == "vertical" else "horizontal")


def imprimir_secciones(padre, titulo: str, secciones: list[tuple], formato: str = "", volver: str = "Cancelar") -> bool:
    """Cada sección es (título, detalle, columnas, filas) y empieza en una hoja nueva."""
    formato = formato or formato_para(secciones)
    documento = documento_de_secciones(secciones, formato)
    return _abrir(padre, titulo, lambda impresora, _: pintar_lista(impresora, documento), formato == "horizontal", volver)


def secciones_en_pdf(destino: Path, titulo: str, secciones: list[tuple], formato: str = "") -> bool:
    """Lo mismo que se imprimiría, en un PDF. Devuelve si se pudo escribir."""
    formato = formato or formato_para(secciones)
    try:
        with open(destino, "ab"):  # Qt no avisa si el archivo está abierto en otro programa
            pass
    except OSError:
        return False
    impresora = QPrinter(QPrinter.PrinterMode.HighResolution)
    impresora.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    impresora.setOutputFileName(str(destino))
    impresora.setDocName(titulo)
    impresora.setPageSize(QPageSize(QPageSize.PageSizeId.Letter))
    if formato == "horizontal":
        impresora.setPageOrientation(QPageLayout.Orientation.Landscape)
    pintar_lista(impresora, documento_de_secciones(secciones, formato))
    return destino.stat().st_size > 0


def formato_para(secciones: list[tuple]) -> str:
    """Según lo que ocupan los datos: hoja vertical, horizontal o una ficha por persona."""
    ancho = max((_ancho(columnas, filas) for _, _, columnas, filas in secciones), default=0)
    return "vertical" if ancho <= 105 else "horizontal" if ancho <= 170 else "fichas"


def _ancho(columnas, filas) -> int:
    """Letras que ocupa un renglón. Un dato muy largo se parte en varios renglones, por eso cuenta hasta 28."""
    return sum(min(28, max(len(nombre), *(len(str(fila[n])) for fila in filas), 0)) + 3
               for n, nombre in _en_uso(columnas, filas))


def _en_uso(columnas, filas) -> list[tuple[int, str]]:
    usadas = [(n, nombre) for n, nombre in enumerate(columnas) if nombre in SIEMPRE or any(fila[n] for fila in filas)]
    return usadas or [(0, columnas[0])]


def documento_de_lista(titulo: str, detalle: str, columnas, filas) -> QTextDocument:
    return documento_de_secciones([(titulo, detalle, columnas, filas)])


def documento_de_secciones(secciones: list[tuple], formato: str = "vertical") -> QTextDocument:
    partes = []
    for posicion, (titulo, detalle, columnas, filas) in enumerate(secciones):
        salto = " style='page-break-before:always'" if posicion else ""
        partes.append(
            f"<h2{salto}>{html.escape(titulo)}</h2>"
            f"<p>{html.escape(detalle)}{' ' if detalle else ''}Impreso el {date.today():%d/%m/%Y}.</p>"
            + (_en_fichas if formato == "fichas" else _en_tabla)(columnas, filas))
    ancho = max((_ancho(columnas, filas) for _, _, columnas, filas in secciones), default=0)
    letra = 8 if formato != "fichas" and ancho > (150 if formato == "horizontal" else 105) else 9
    documento = QTextDocument()
    documento.setHtml(f"<div style='font-family:\"Segoe UI\",Carlito,sans-serif; font-size:{letra}pt'>{''.join(partes)}</div>")
    return documento


def _en_tabla(columnas, filas) -> str:
    usadas = _en_uso(columnas, filas)
    alto = 8 if any(nombre in SIEMPRE for _, nombre in usadas) else 4  # más espacio si se va a firmar
    encabezado = "".join(f"<th align='left' bgcolor='#e8ecf2'{' width=24%' if nombre in SIEMPRE else ''}>{html.escape(nombre)}</th>"
                         for _, nombre in usadas)
    cuerpo = "".join(
        f"<tr><td align='right'>{numero}</td>" + "".join(f"<td>{html.escape(str(fila[n]))}</td>" for n, _ in usadas) + "</tr>"
        for numero, fila in enumerate(filas, 1))
    return (f"<table width='100%' border='1' cellspacing='0' cellpadding='{alto}' style='border-collapse:collapse; border-color:#b8c0cc'>"
            f"<thead><tr><th width='5%' align='right' bgcolor='#e8ecf2'>N.º</th>{encabezado}</tr></thead>{cuerpo}</table>")


def _en_fichas(columnas, filas) -> str:
    """Un recuadro por persona: su nombre y, debajo, sus datos en dos columnas."""
    fichas = []
    for numero, fila in enumerate(filas, 1):
        datos = [f"<td width='50%'><b>{html.escape(nombre)}:</b> {html.escape(str(fila[n]))}</td>"
                 for n, nombre in enumerate(columnas) if n and (fila[n] or nombre in SIEMPRE)]
        renglones = "".join(f"<tr>{''.join(datos[n:n + 2])}</tr>" for n in range(0, len(datos), 2))
        fichas.append(
            "<table width='100%' border='1' cellspacing='0' cellpadding='4' "
            "style='border-collapse:collapse; border-color:#b8c0cc; page-break-inside:avoid'>"
            f"<tr><td colspan='2' bgcolor='#e8ecf2'><b>{numero}. {html.escape(str(fila[0]))}</b></td></tr>{renglones}</table><p></p>")
    return "".join(fichas)


def pintar_lista(impresora: QPrinter, documento: QTextDocument) -> None:
    impresora.setFullPage(False)
    impresora.setPageMargins(QMarginsF(5, 5, 5, 5), QPageLayout.Unit.Millimeter)
    documento.print_(impresora)  # agrega el número de página abajo a la derecha

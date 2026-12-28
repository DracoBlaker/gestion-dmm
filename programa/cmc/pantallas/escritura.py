"""Campos para escribir: texto que se puede arrastrar, fechas y redacción con ortografía."""

from datetime import date

from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtGui import (
    QAction, QColor, QInputMethodEvent, QSyntaxHighlighter, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from cmc.pantallas.desplazar import ceder_rueda
from cmc.pantallas.estilo import ASPECTO
from cmc.reglas.calendario import edad, entender_fecha
from cmc.tareas.ortografia import TEXTO, corrector, palabra_en


def _subrayado() -> QTextCharFormat:
    forma = QTextCharFormat()
    forma.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
    forma.setUnderlineColor(QColor(ASPECTO.color("rojo")))
    return forma


def _agregar_correcciones(menu, renglon: str, lugar: int, manera: str, escritas: set, cambiar, repasar) -> None:
    """Pone al principio del menú las correcciones de la palabra que está en ese lugar, si está marcada."""
    revisor = corrector()
    falta = next(((i, n) for i, n in revisor.errores(renglon, manera, escritas) if i <= lugar <= i + n), None)
    if not falta:
        return
    inicio, largo = falta
    palabra = renglon[inicio:inicio + largo]
    primera = menu.actions()[0] if menu.actions() else None
    sugeridas = revisor.sugerir(palabra, manera)
    for sugerida in sugeridas:
        accion = QAction(f"Cambiar por «{sugerida}»", menu)
        accion.triggered.connect(lambda _=False, s=sugerida: cambiar(inicio, largo, s))
        menu.insertAction(primera, accion)
    if not sugeridas:
        menu.insertAction(primera, QAction("No hay sugerencias para esta palabra", menu, enabled=False))

    def aceptar(guardar) -> None:
        guardar(palabra)
        escritas.discard(palabra.lower())
        repasar()

    for nombre, guardar in ((f"Dejar «{palabra}» así", revisor.dejar), (f"Agregar «{palabra}» al diccionario", revisor.agregar)):
        accion = QAction(nombre, menu)
        accion.triggered.connect(lambda _=False, g=guardar: aceptar(g))
        menu.insertAction(primera, accion)
    menu.insertSeparator(primera)


class Campo(QLineEdit):
    """Campo de una línea. El texto elegido se puede arrastrar a otro campo.

    Con «revisa» en TEXTO o en NOMBRES, subraya lo que conviene revisar y ofrece la corrección
    con el botón derecho.
    """

    def __init__(self, contenido: str = "", padre=None, revisa: str = "", **opciones):
        super().__init__(contenido, padre, **opciones)
        self.setDragEnabled(True)
        self._elegido = (0, "")  # dónde empieza y qué dice lo elegido
        self.revisa, self.marcadas = revisa, []
        self._escritas: set[str] = set()  # palabras que la persona acaba de escribir en este campo
        self._componiendo = False  # hay una tilde o letra a medio escribir
        self._espera = QTimer(self, singleShot=True, interval=250)
        self._espera.timeout.connect(self.subrayar)
        if revisa:
            self.textEdited.connect(self._anotar_escrita)
            self.textChanged.connect(self._espera.start)
            self.editingFinished.connect(self._espera.start)
            self._espera.start()

    def _anotar_escrita(self, contenido: str) -> None:
        self._escritas.add(palabra_en(contenido, self.cursorPosition()))

    def subrayar(self) -> None:
        revisor = corrector()
        if not self.revisa or not revisor or self._componiendo:
            return
        if self.revisa == TEXTO and not revisor.listo:
            self._espera.start()  # el diccionario todavía se está cargando
            return
        lugar = self.cursorPosition()
        # La palabra que se está escribiendo no se marca hasta terminarla.
        self.marcadas = [(i, n) for i, n in revisor.errores(self.text(), self.revisa, self._escritas)
                         if not (self.hasFocus() and i + n == lugar)]
        # QLineEdit no tiene formato propio; este es el medio que Qt ofrece para subrayar una parte.
        clase = QInputMethodEvent.AttributeType.TextFormat
        QCoreApplication.sendEvent(self, QInputMethodEvent("", [
            QInputMethodEvent.Attribute(clase, i - lugar, n, _subrayado()) for i, n in self.marcadas]))

    def inputMethodEvent(self, evento) -> None:
        self._componiendo = bool(evento.preeditString())
        super().inputMethodEvent(evento)

    def contextMenuEvent(self, evento) -> None:
        self.menu_en(self.cursorPositionAt(evento.pos())).exec(evento.globalPos())

    def menu_en(self, lugar: int):
        menu = self.createStandardContextMenu()
        if self.revisa and corrector() and not self.isReadOnly():
            _agregar_correcciones(menu, self.text(), lugar, self.revisa, self._escritas, self._cambiar, self.subrayar)
        return menu

    def _cambiar(self, inicio: int, largo: int, por: str) -> None:
        self.setSelection(inicio, largo)
        self.insert(por)
        self.subrayar()

    def mousePressEvent(self, evento) -> None:
        # Al arrastrar, Qt puede quitar la selección antes de soltar: se anota desde el clic.
        self._elegido = (self.selectionStart(), self.selectedText())
        super().mousePressEvent(evento)

    def quitar_arrastrado(self, traido: str) -> None:
        inicio, elegido = self._elegido
        if traido and elegido == traido and self.text()[inicio:inicio + len(traido)] == traido:
            self.setSelection(inicio, len(traido))
            self.insert("")          # borra lo elegido y se puede deshacer con Ctrl+Z
            self.editingFinished.emit()

    def dropEvent(self, evento) -> None:
        origen, traido = evento.source(), evento.mimeData().text()
        super().dropEvent(evento)
        _quitar_de(origen, self, traido)


def _quitar_de(origen, destino, traido: str) -> None:
    """Al soltarlo en otro campo se mueve: ya no queda en el campo equivocado."""
    if isinstance(origen, Campo) and origen is not destino and not origen.isReadOnly():
        origen.quitar_arrastrado(traido)


class Fecha(Campo):
    """Acepta 1/1/26, 010126 o «1 de enero de 2026» y lo deja como 01/01/2026 al salir del campo."""

    def __init__(self, puede_ser_futura: bool = False, con_edad: bool = False):
        super().__init__(placeholderText="día/mes/año, por ejemplo 5/3/10")
        self._futura, self._con_edad = puede_ser_futura, con_edad
        self.ayuda = QLabel(objectName="ayuda")
        self.textChanged.connect(self._sugerir)
        self.editingFinished.connect(self.ordenar)
        self._sugerir()

    def valor(self) -> date | None:
        """La fecha escrita. Da ValueError si no se entiende."""
        return entender_fecha(self.text(), date.today(), self._futura)

    def poner(self, dia: date | None) -> None:
        self.setText(f"{dia:%d/%m/%Y}" if dia else "")

    def ordenar(self) -> None:
        """Cambia lo escrito por la fecha completa."""
        try:
            dia = self.valor()
        except ValueError:
            return
        if dia and self.text() != f"{dia:%d/%m/%Y}":
            self.poner(dia)

    def _sugerir(self) -> None:
        aviso = ""
        try:
            dia = self.valor()
            if dia:
                aviso = "" if self.text() == f"{dia:%d/%m/%Y}" else f"Se guardará como {dia:%d/%m/%Y}. "
                if self._con_edad and dia <= date.today():
                    aviso += f"Tiene {edad(dia, date.today())} años."
        except ValueError:
            if len(self.text()) >= 6:
                aviso = "La fecha no es válida. Escriba el día, el mes y el año."
        self.ayuda.setText(aviso)
        self.ayuda.setVisible(bool(aviso))

    def con_ayuda(self) -> QWidget:
        """El campo con su sugerencia debajo, listo para poner en un formulario."""
        marco = QWidget()
        columna = QVBoxLayout(marco)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(2)
        if self._futura:   # una fecha de nacimiento es más rápida escrita que buscada mes por mes
            from cmc.pantallas.elegir_fechas import desplegar_calendario
            from cmc.pantallas.iconos import poner_icono

            fila = QHBoxLayout()
            fila.setSpacing(6)
            boton = QPushButton(objectName="redondo", autoDefault=False)
            poner_icono(boton, "calendario", "suave")
            boton.setToolTip("Elegir la fecha en un calendario")
            boton.setAccessibleName("Elegir la fecha en un calendario")
            boton.clicked.connect(lambda: desplegar_calendario(boton, self._entendida(), self.poner))
            fila.addWidget(self, 1)
            fila.addWidget(boton)
            columna.addLayout(fila)
        else:
            columna.addWidget(self)
        columna.addWidget(self.ayuda)
        return marco

    def _entendida(self) -> date | None:
        try:
            return self.valor()
        except ValueError:
            return None


ALTO_MAXIMO = 420   # de un texto largo; lo que no cabe se recorre adentro


class Redaccion(QPlainTextEdit):
    """Texto de varias líneas. Subraya las faltas de ortografía y ofrece correcciones."""

    def __init__(self, base, alto: int = 96):
        super().__init__()
        self._alto = alto
        self.setFixedHeight(alto)
        self.document().documentLayout().documentSizeChanged.connect(self._crecer)
        self.setTabChangesFocus(True)
        self._corrector = corrector(base)
        self._escritas: set[str] = set()
        self._marcas = _Marcas(self.document(), self._corrector, self._escritas)
        self._espera = QTimer(self, interval=150)
        self._espera.timeout.connect(self._al_estar_listo)
        if not self._corrector.listo:
            self._espera.start()
        ceder_rueda(self)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._crecer()

    def _crecer(self, *_) -> None:
        """Se alarga con lo escrito, para verlo completo sin moverse dentro del cuadro. Muy largo, ya no crece."""
        renglones = self.document().documentLayout().documentSize().height()   # en este control se mide en renglones
        justo = round(renglones * self.fontMetrics().lineSpacing() + 2 * self.document().documentMargin()) + 2 * self.frameWidth() + 10
        alto = max(self._alto, min(justo, ALTO_MAXIMO))
        if alto != self.height():
            self.setFixedHeight(alto)

    def keyPressEvent(self, evento) -> None:
        super().keyPressEvent(evento)
        cursor = self.textCursor()
        if evento.text() and cursor.block().isValid():
            escrita = palabra_en(cursor.block().text(), cursor.positionInBlock())
            if escrita and escrita not in self._escritas:
                self._escritas.add(escrita)
                self._marcas.rehighlightBlock(cursor.block())

    def _al_estar_listo(self) -> None:
        if self._corrector.listo:
            self._espera.stop()
            self._marcas.rehighlight()

    def dropEvent(self, evento) -> None:
        origen, traido = evento.source(), evento.mimeData().text()
        super().dropEvent(evento)
        _quitar_de(origen, self, traido)

    def contextMenuEvent(self, evento) -> None:
        self.menu_en(self.cursorForPosition(evento.pos())).exec(evento.globalPos())

    def menu_en(self, cursor: QTextCursor):
        """El menú del botón derecho, con las correcciones de esa palabra primero."""
        menu = self.createStandardContextMenu()
        renglon, lugar = cursor.block(), cursor.positionInBlock()
        _agregar_correcciones(
            menu, renglon.text(), lugar, TEXTO, self._escritas,
            lambda inicio, largo, por: self._cambiar(renglon.position() + inicio, largo, por), self._marcas.rehighlight)
        return menu

    def _cambiar(self, inicio: int, largo: int, por: str) -> None:
        cursor = self.textCursor()
        cursor.setPosition(inicio)
        cursor.setPosition(inicio + largo, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(por)


class _Marcas(QSyntaxHighlighter):
    def __init__(self, documento, corrector_, escritas: set):
        super().__init__(documento)
        self._corrector, self._escritas = corrector_, escritas
        self._forma = _subrayado()

    def highlightBlock(self, renglon: str) -> None:
        for inicio, largo in self._corrector.errores(renglon, TEXTO, self._escritas):
            self.setFormat(inicio, largo, self._forma)

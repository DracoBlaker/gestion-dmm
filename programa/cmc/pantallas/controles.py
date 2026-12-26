"""Controles propios: listas para elegir, opciones a la vista y tablas."""

from datetime import time

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QCompleter, QHBoxLayout, QHeaderView, QLayout, QLineEdit,
    QListView, QMenu, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QWidget,
)

from cmc.pantallas.desplazar import ceder_rueda
from cmc.pantallas.escritura import Campo
from cmc.reglas.calendario import entender_hora, hora_en_texto


class Lista(QComboBox):
    """Lista desplegable. La rueda del ratón no la cambia: así nadie cambia un dato al desplazarse."""

    def __init__(self, pares=(), padre=None):
        super().__init__(padre)
        vista = QListView(objectName="desplegado")
        self.setView(vista)
        self.setMaxVisibleItems(12)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for nombre, valor in pares:
            self.addItem(nombre, valor)

    def wheelEvent(self, evento) -> None:
        evento.ignore()  # la rueda sigue moviendo la página


class ListaEscribible(Lista):
    """Se puede elegir de la lista o escribir algo que no está en ella."""

    def __init__(self, valores=(), padre=None, revisa: str = ""):
        super().__init__(padre=padre)
        self.setEditable(True)
        self.setLineEdit(Campo(revisa=revisa))
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.poner_valores(valores)

    def poner_valores(self, valores) -> None:
        """Cambia lo que se ofrece sin tocar lo que ya está escrito."""
        escrito = self.currentText()
        self.blockSignals(True)
        self.clear()
        self.addItems(list(dict.fromkeys(valores)))
        self.setCurrentIndex(self.findText(escrito))
        self.setEditText(escrito)
        self.blockSignals(False)
        completador = QCompleter(self.model(), self)
        completador.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completador.setFilterMode(Qt.MatchFlag.MatchContains)
        completador.popup().setObjectName("desplegado")
        self.setCompleter(completador)


class Hora(ListaEscribible):
    """Hora con a. m. y p. m. Se elige cada media hora o se escribe: «8», «8:15 am», «14:00»."""

    def __init__(self, hora: time):
        super().__init__([hora_en_texto(time(h, m)) for h in range(6, 22) for m in (0, 30)])
        self.poner(hora)
        self.lineEdit().editingFinished.connect(self._ordenar)

    def valor(self) -> time | None:
        """None si no se entiende."""
        return entender_hora(self.currentText())

    def poner(self, hora: time) -> None:
        self.setEditText(hora_en_texto(hora))

    def _ordenar(self) -> None:
        if hora := self.valor():
            self.poner(hora)


class Numero(QSpinBox):
    def __init__(self, minimo: int, maximo: int, valor: int):
        super().__init__(minimum=minimo, maximum=maximo, value=valor)
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.setMaximumWidth(110)

    def wheelEvent(self, evento) -> None:
        evento.ignore()


class Opciones(QWidget):
    """Pocas opciones, todas a la vista: se elige con un clic y sin abrir una lista."""

    cambio = Signal()

    def __init__(self, pares):
        super().__init__()
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        self._grupo, self._valores = QButtonGroup(self), []
        for numero, (nombre, valor) in enumerate(pares):
            boton = QPushButton(nombre, objectName="opcion", checkable=True)
            self._grupo.addButton(boton, numero)
            self._valores.append(valor)
            fila.addWidget(boton)
        fila.addStretch()
        self._grupo.button(0).setChecked(True)
        self._grupo.idToggled.connect(lambda _, puesto: puesto and self.cambio.emit())

    def valor(self):
        return self._valores[self._grupo.checkedId()]

    def poner(self, valor) -> None:
        self._grupo.button(self._valores.index(valor) if valor in self._valores else 0).setChecked(True)


class EnRenglones(QLayout):
    """Pone las piezas una junto a otra y pasa al renglón siguiente cuando ya no caben."""

    def __init__(self, espacio: int = 8):
        super().__init__()
        self._piezas, self._espacio = [], espacio
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, pieza) -> None:
        self._piezas.append(pieza)

    def count(self) -> int:
        return len(self._piezas)

    def itemAt(self, numero):
        return self._piezas[numero] if 0 <= numero < len(self._piezas) else None

    def takeAt(self, numero):
        return self._piezas.pop(numero) if 0 <= numero < len(self._piezas) else None

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, ancho: int) -> int:
        return self._acomodar(QRect(0, 0, ancho, 0), mover=False)

    def setGeometry(self, lugar: QRect) -> None:
        super().setGeometry(lugar)
        self._acomodar(lugar, mover=True)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        grande = QSize()
        for pieza in self._piezas:
            grande = grande.expandedTo(pieza.sizeHint() if not pieza.isEmpty() else QSize())
        return grande

    def _acomodar(self, lugar: QRect, mover: bool) -> int:
        x, y, alto = lugar.x(), lugar.y(), 0
        for pieza in self._piezas:
            if pieza.isEmpty():  # las que no se ven no ocupan lugar
                continue
            mide = pieza.sizeHint()
            if x > lugar.x() and x + mide.width() > lugar.right() + 1:
                x, y, alto = lugar.x(), y + alto + self._espacio, 0
            if mover:
                pieza.setGeometry(QRect(QPoint(x, y), mide))
            x, alto = x + mide.width() + self._espacio, max(alto, mide.height())
        return y + alto - lugar.y()


def leer_control(control: QWidget):
    """Lo que hay en un control de la ficha, sea del tipo que sea."""
    if isinstance(control, Opciones):
        return control.valor()
    if isinstance(control, ListaEscribible):
        return control.currentText()
    if isinstance(control, QComboBox):
        return control.currentData()
    return control.toPlainText() if isinstance(control, QPlainTextEdit) else control.text()


def poner_en_control(control: QWidget, valor) -> None:
    if isinstance(control, Opciones):
        control.poner(valor)
    elif isinstance(control, ListaEscribible):
        control.setCurrentIndex(control.findText(valor or ""))
        control.setEditText(valor or "")
        control.lineEdit().setCursorPosition(0)
    elif isinstance(control, QComboBox):
        control.setCurrentIndex(max(0, control.findData(valor)))
    elif isinstance(control, QPlainTextEdit):
        control.setPlainText(valor or "")
    else:
        control.setText(valor or "")


def sugerir(campo: QLineEdit, valores) -> None:
    """Ofrece lo ya usado mientras se escribe, para no guardar lo mismo de dos maneras."""
    completador = QCompleter(list(dict.fromkeys(valores)), campo)
    completador.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    completador.setFilterMode(Qt.MatchFlag.MatchContains)
    completador.popup().setObjectName("desplegado")
    campo.setCompleter(completador)


# --- Tablas -----------------------------------------------------------------------------


def tabla(columnas, anchas=(), varias: bool = False) -> QTableWidget:
    """Tabla de solo lectura con el mismo aspecto en todo el sistema.

    «anchas» son las columnas que se reparten el espacio; sin ellas, todas miden igual.
    Con «varias» se pueden elegir muchas filas: arrastrando el ratón, con Shift o con Ctrl.
    """
    nueva = QTableWidget(0, len(columnas))
    _preparar(nueva, columnas, anchas)
    if varias:
        nueva.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    return nueva


def _preparar(nueva: QTableWidget, columnas, anchas) -> None:
    nueva.setHorizontalHeaderLabels(columnas)
    encabezado = nueva.horizontalHeader()
    encabezado.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    encabezado.setMinimumSectionSize(60)
    for numero, nombre in enumerate(columnas):
        encabezado.setSectionResizeMode(numero, QHeaderView.ResizeMode.Stretch if not anchas or nombre in anchas
                                        else QHeaderView.ResizeMode.Interactive)
    encabezado.setHighlightSections(False)
    nueva.verticalHeader().hide()
    nueva.verticalHeader().setDefaultSectionSize(34)
    nueva.setAlternatingRowColors(True)
    nueva.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    nueva.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    nueva.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    nueva.setTabKeyNavigation(False)
    nueva.setWordWrap(False)
    ceder_rueda(nueva)


def llenar(una: QTableWidget, filas) -> None:
    """Pone todas las filas de una vez y ajusta las columnas solo al final.

    Ajustarlas con cada dato hacía esperar más de un segundo con 200 personas.
    """
    filas = list(filas)
    una.setUpdatesEnabled(False)
    una.setRowCount(0)
    una.setRowCount(len(filas))
    for numero, valores in enumerate(filas):
        for columna, valor in enumerate(valores):
            elemento = QTableWidgetItem(valor)
            elemento.setToolTip(valor)
            una.setItem(numero, columna, elemento)
    for columna in range(una.columnCount()):
        if una.horizontalHeader().sectionResizeMode(columna) == QHeaderView.ResizeMode.Interactive:
            una.resizeColumnToContents(columna)
            una.setColumnWidth(columna, min(una.columnWidth(columna) + 12, 260))
    una.setUpdatesEnabled(True)


FONDO_AVISO, FONDO_NO, FONDO_VARIOS = "#fff4d6", "#fdeceb", "#e3eefb"


def resaltar(una: QTableWidget, fila: int, color: str) -> None:
    """Pinta una fila. La razón va siempre escrita en una columna: el color solo ayuda."""
    for columna in range(una.columnCount()):
        if una.item(fila, columna):
            una.item(fila, columna).setBackground(QBrush(QColor(color)))


ANCHO_DE_CASILLA = 40  # la casilla y un poco más, para acertar sin apuntar con cuidado


class TablaMarcable(QTableWidget):
    """Tabla con una casilla en cada fila. La marcan un clic en la casilla o un doble clic en la fila.

    Un clic en el resto de la fila no marca nada: sirve para mover la lista con la rueda.
    Para marcar varias se arrastra el ratón sobre ellas, o se marca la primera y luego se toca
    la última con Shift. Todas quedan como la primera: si esa se desmarca, se desmarcan.
    Con el teclado: flechas para moverse, barra espaciadora para marcar y Ctrl+A para todas.
    Lo marcado se recuerda por su clave, aunque se filtre o se cambie el orden.
    """

    cambio = Signal()

    def __init__(self, columnas, anchas=(), con_elegida: bool = False):
        """Con «con_elegida», además de las marcadas hay una fila elegida, y el doble clic no marca: la abre."""
        super().__init__(0, len(columnas))
        _preparar(self, columnas, anchas)
        self._con_elegida = con_elegida
        if not con_elegida:
            self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.marcadas: set[str] = set()
        self._claves: list[str] = []
        self._bloqueadas: set[str] = set()
        # Mientras se marca un tramo: de qué fila sale, si se marca o se desmarca, y cómo estaba todo antes.
        self._desde, self._si, self._antes = None, True, set()
        self._arrastrando, self._hasta = False, None
        self._presionada = None  # fila donde bajó el botón sin marcar; se marca si de ahí se arrastra
        # Si el ratón sale por arriba o por abajo, la lista avanza sola.
        self._avance = QTimer(self, interval=60)
        self._avance.timeout.connect(self._avanzar)

    def poner(self, claves: list[str], filas, bloqueadas=()) -> None:
        """«bloqueadas» son las que se ven pero no se pueden marcar."""
        self._claves, self._bloqueadas = list(claves), set(bloqueadas)
        self._desde, self._arrastrando = None, False
        self._avance.stop()
        llenar(self, filas)
        for fila, clave in enumerate(self._claves):
            casilla = self.item(fila, 0)
            if clave in self._bloqueadas:
                for columna in range(self.columnCount()):
                    self.item(fila, columna).setFlags(Qt.ItemFlag.NoItemFlags)
                continue
            casilla.setFlags(Qt.ItemFlag.ItemIsEnabled | (Qt.ItemFlag.ItemIsSelectable if self._con_elegida else Qt.ItemFlag.NoItemFlags))
            casilla.setCheckState(Qt.CheckState.Checked if clave in self.marcadas else Qt.CheckState.Unchecked)

    def marcar(self, claves, si: bool = True) -> None:
        claves = set(claves) - self._bloqueadas
        self._dejar_marcadas(self.marcadas | claves if si else self.marcadas - claves)

    def _dejar_marcadas(self, nuevas: set[str]) -> None:
        cambian = nuevas ^ self.marcadas
        self.marcadas = nuevas
        for fila, clave in enumerate(self._claves):
            if clave in cambian:
                self.item(fila, 0).setCheckState(
                    Qt.CheckState.Checked if clave in nuevas else Qt.CheckState.Unchecked)
        self.cambio.emit()

    def marcar_visibles(self) -> None:
        """Marca todas las que se ven o, si ya lo estaban, las desmarca."""
        libres = set(self._claves) - self._bloqueadas
        self.marcar(libres, not libres <= self.marcadas)

    def invertir(self) -> None:
        """Marca las que no lo están y desmarca las demás, entre las que se ven."""
        self._dejar_marcadas(self.marcadas ^ (set(self._claves) - self._bloqueadas))

    # --- Con el ratón ---

    def mousePressEvent(self, evento) -> None:
        estaba = self.currentRow()
        super().mousePressEvent(evento)
        lugar = evento.position().toPoint()
        fila = self.rowAt(lugar.y())
        self._presionada = None
        if evento.button() != Qt.MouseButton.LeftButton or fila < 0:
            return
        if (self._con_elegida and self._desde is None and estaba >= 0
                and evento.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self._empezar_en(estaba)  # con Shift se marca desde la fila que estaba elegida
        if evento.modifiers() & Qt.KeyboardModifier.ShiftModifier and self._desde is not None:
            self._marcar_tramo(fila)
        elif self._en_la_casilla(lugar.x()):
            self._empezar_en(fila)
        else:
            self._presionada = fila
            return
        self._arrastrando = True

    def _en_la_casilla(self, x: int) -> bool:
        return 0 <= x - self.columnViewportPosition(0) <= ANCHO_DE_CASILLA

    def mouseDoubleClickEvent(self, evento) -> None:
        fila = self.rowAt(evento.position().toPoint().y())
        if self._con_elegida and not self._en_la_casilla(evento.position().toPoint().x()):
            super().mouseDoubleClickEvent(evento)
        elif evento.button() == Qt.MouseButton.LeftButton and fila >= 0:
            self._empezar_en(fila)

    def mouseMoveEvent(self, evento) -> None:
        y = evento.position().toPoint().y()
        if self._presionada is not None and self.rowAt(y) != self._presionada:
            self._empezar_en(self._presionada)  # ya pasó a otra fila: está arrastrando
            self._presionada, self._arrastrando = None, True
        if not self._arrastrando:
            return
        self._seguir_a(y)
        fuera = not 0 <= y < self.viewport().height()
        if fuera and not self._avance.isActive():
            self._avance.start()
        elif not fuera:
            self._avance.stop()

    def mouseReleaseEvent(self, evento) -> None:
        self._arrastrando, self._presionada = False, None
        self._avance.stop()
        super().mouseReleaseEvent(evento)

    def _seguir_a(self, y: int) -> None:
        """Marca hasta la fila que está a esa altura, o hasta la última si no hay más."""
        fila = self.rowAt(max(0, min(y, self.viewport().height() - 1)))
        fila = len(self._claves) - 1 if fila < 0 else fila
        if fila != self._hasta:
            self._marcar_tramo(fila)

    def _avanzar(self) -> None:
        y = self.viewport().mapFromGlobal(QCursor.pos()).y()
        barra = self.verticalScrollBar()
        barra.setValue(barra.value() + (-1 if y < 0 else 1))
        self._seguir_a(y)

    # --- Con el teclado ---

    def keyPressEvent(self, evento) -> None:
        if evento.key() == Qt.Key.Key_Space and self.currentRow() >= 0:
            self._empezar_en(self.currentRow())
        elif evento.matches(QKeySequence.StandardKey.SelectAll):
            self.marcar_visibles()
        else:
            super().keyPressEvent(evento)
            if (evento.modifiers() & Qt.KeyboardModifier.ShiftModifier and self._desde is not None
                    and evento.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)):
                self._marcar_tramo(self.currentRow())

    # --- El tramo ---

    def _empezar_en(self, fila: int) -> None:
        clave = self._claves[fila]
        if clave in self._bloqueadas:  # desde ella también se puede arrastrar: marca las siguientes
            self._si = True
        else:
            self._si = clave not in self.marcadas
        self._desde, self._antes = fila, set(self.marcadas)
        self._marcar_tramo(fila)

    def _marcar_tramo(self, hasta: int) -> None:
        """Deja iguales todas las filas entre la primera y esta. Las demás vuelven a como estaban."""
        self._hasta = hasta
        primera, ultima = sorted((self._desde, hasta))
        tramo = set(self._claves[primera:ultima + 1]) - self._bloqueadas
        self._dejar_marcadas(self._antes | tramo if self._si else self._antes - tramo)


def boton_para_marcar(una: TablaMarcable) -> QPushButton:
    """Botón con menú: marcar todas, ninguna o invertir lo marcado."""
    boton = QPushButton("Marcar  ▾")
    menu = QMenu(boton)
    menu.addAction("Todas", lambda: una.marcar(una._claves))
    menu.addAction("Ninguna", lambda: una.marcar(una._claves, False))
    menu.addAction("Invertir lo marcado", una.invertir)
    boton.clicked.connect(lambda: menu.popup(boton.mapToGlobal(boton.rect().bottomLeft())))
    boton.opciones = menu
    return boton


def con_menu(una: QTableWidget, opciones) -> None:
    """Agrega el menú del botón derecho. «opciones» da, para la fila elegida, pares (texto, qué hacer).

    Con None en lugar de un par se pone una línea. Con None en lugar de la acción, la opción se ve apagada.
    """
    def mostrar(lugar) -> None:
        fila = una.rowAt(lugar.y())
        if fila >= 0:
            menu_de_fila(una, opciones, fila).popup(una.viewport().mapToGlobal(lugar))

    una.opciones = opciones
    una.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    una.customContextMenuRequested.connect(mostrar)


def menu_de_fila(una: QTableWidget, opciones, fila: int) -> QMenu:
    if isinstance(una, TablaMarcable):
        una.setCurrentCell(fila, 0)
    elif fila not in elegidas(una):  # si está entre las elegidas, el menú es para todas ellas
        una.selectRow(fila)
    menu = QMenu(una)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    for opcion in opciones(fila):
        if opcion is None:
            menu.addSeparator()
            continue
        nombre, hacer = opcion
        accion = menu.addAction(nombre)
        accion.setEnabled(hacer is not None)
        if hacer:  # primero se cierra el menú; después se abre lo que haga falta
            accion.triggered.connect(lambda _=False, h=hacer: despues(h))
    return menu


def alto_de_tabla(una: QTableWidget, filas: int) -> int:
    return una.horizontalHeader().sizeHint().height() + 12 + una.verticalHeader().defaultSectionSize() * filas


def elegidas(una: QTableWidget) -> list[int]:
    return sorted(i.row() for i in una.selectionModel().selectedRows())


def elegir_filas(una: QTableWidget, filas) -> None:
    """Deja elegidas esas filas y ninguna otra."""
    una.clearSelection()
    modelo, seleccion = una.model(), una.selectionModel()
    clase = seleccion.SelectionFlag
    for fila in filas:
        lugar = modelo.index(fila, 0)
        if not seleccion.hasSelection():
            una.setCurrentCell(fila, 0)  # la primera queda como punto de partida para Shift
        seleccion.select(lugar, clase.Select | clase.Rows)


def poner_visible(pieza: QWidget, si: bool) -> None:
    """Muestra u oculta. Una pieza que todavía no está en su página no se muestra: se abriría como otra ventana."""
    if not si:
        pieza.hide()
    elif pieza.parentWidget():
        pieza.show()


def despues(hacer, espera: int = 0) -> None:
    """Deja que la pantalla responda primero y luego hace el trabajo."""
    QTimer.singleShot(espera, hacer)

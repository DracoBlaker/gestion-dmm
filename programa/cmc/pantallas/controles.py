"""Controles propios: listas para elegir, opciones a la vista y tablas."""

from datetime import time
from time import monotonic

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QKeySequence, QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QCompleter, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLayout, QLineEdit,
    QListView, QMenu, QPlainTextEdit, QPushButton, QRadioButton, QSpinBox, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas.desplazar import ceder_rueda
from cmc.pantallas.escritura import Campo
from cmc.pantallas.estilo import ASPECTO
from cmc.reglas import lugares
from cmc.reglas.calendario import entender_hora, hora_en_texto
from cmc.reglas.orden import clave_de_orden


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
    """Pocas opciones, todas a la vista, de las que se elige una. Con «en_lista» van una debajo de otra."""

    cambio = Signal()

    def __init__(self, pares, en_lista: bool = False):
        super().__init__()
        fila = QVBoxLayout(self) if en_lista else QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(4 if en_lista else 8)
        self._grupo, self._valores = QButtonGroup(self), []
        for numero, (nombre, valor) in enumerate(pares):
            boton = QRadioButton(nombre, objectName="enLista" if en_lista else "opcion")
            self._grupo.addButton(boton, numero)
            self._valores.append(valor)
            fila.addWidget(boton)
        if not en_lista:
            fila.addStretch()
        self._grupo.button(0).setChecked(True)
        self._grupo.idToggled.connect(lambda _, puesto: puesto and self.cambio.emit())

    def valor(self):
        return self._valores[self._grupo.checkedId()]

    def poner(self, valor) -> None:
        self._grupo.button(self._valores.index(valor) if valor in self._valores else 0).setChecked(True)


class Casillas(QWidget):
    """Varias opciones a la vista de las que se pueden marcar varias, y un lugar para escribir otra.

    El dato se guarda en un solo texto: «Visual; Auditiva».
    """

    SEPARA = "; "

    def __init__(self, opciones, ninguna: str = ""):
        """«ninguna» es la opción que no se puede juntar con las demás."""
        super().__init__()
        self._ninguna = ninguna
        renglones = EnRenglones(12)
        self.setLayout(renglones)
        self._casillas = {opcion: QCheckBox(opcion) for opcion in opciones}
        for casilla in self._casillas.values():
            renglones.addWidget(casilla)
            casilla.clicked.connect(lambda _=False, una=casilla: self._al_marcar(una))
        self.otra = Campo(placeholderText="Otra: escríbala aquí")
        self.otra.setMinimumWidth(260)
        self.otra.textEdited.connect(lambda dicho: dicho.strip() and self._quitar_ninguna())
        renglones.addWidget(self.otra)

    def _al_marcar(self, una: QCheckBox) -> None:
        if una.text() != self._ninguna:
            self._quitar_ninguna()
        elif una.isChecked():
            for otra in self._casillas.values():
                otra.setChecked(otra is una)
            self.otra.clear()

    def _quitar_ninguna(self) -> None:
        if self._ninguna:
            self._casillas[self._ninguna].setChecked(False)

    def valor(self) -> str:
        return self.SEPARA.join([*(n for n, c in self._casillas.items() if c.isChecked()), *filter(None, [" ".join(self.otra.text().split())])])

    def poner(self, valor: str | None) -> None:
        dichas = [d.strip() for d in (valor or "").split(";") if d.strip()]
        for nombre, casilla in self._casillas.items():
            casilla.setChecked(nombre in dichas)
        self.otra.setText(self.SEPARA.join(d for d in dichas if d not in self._casillas))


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
        x, y, alto, renglon = lugar.x(), lugar.y(), 0, []

        def colocar() -> None:
            for pieza, x, mide in renglon if mover else ():  # las bajas, al centro de las altas
                pieza.setGeometry(QRect(QPoint(x, y + (alto - mide.height()) // 2), mide))
            renglon.clear()

        for pieza in self._piezas:
            if pieza.isEmpty():  # las que no se ven no ocupan lugar
                continue
            mide = pieza.sizeHint()
            if x > lugar.x() and x + mide.width() > lugar.right() + 1:
                colocar()
                x, y, alto = lugar.x(), y + alto + self._espacio, 0
            renglon.append((pieza, x, mide))
            x, alto = x + mide.width() + self._espacio, max(alto, mide.height())
        colocar()
        return y + alto - lugar.y()


class Columnas(QWidget):
    """Un formulario que usa el ancho que tiene: en una ventana angosta va en una columna y, en una ancha, los datos van lado a lado.

    Así un dato corto no se estira de un extremo al otro. Lo que se agrega con «entero» siempre ocupa todo el renglón.
    """

    ANCHO = 500   # lo que necesita cada columna

    def __init__(self, maximo: int = 3):
        super().__init__()
        self._maximo, self._cuantas = maximo, 0
        self._partes: list[tuple] = []     # rótulo, control y si ocupa el renglón
        self._ocultas: set[int] = set()
        self._cuadro = QGridLayout(self)
        self._cuadro.setContentsMargins(0, 0, 0, 0)
        self._cuadro.setHorizontalSpacing(16)
        self._cuadro.setVerticalSpacing(10)

    def agregar(self, rotulo, control: QWidget | None = None, entero: bool = False) -> None:
        """Igual que en un formulario común: rótulo y control, o solo una pieza que ocupa el renglón."""
        if control is None:
            rotulo, control, entero = None, rotulo, True
        if isinstance(rotulo, str):
            rotulo = QLabel(rotulo, wordWrap=True)
        for pieza in (rotulo, control):
            if pieza is not None:
                pieza.setParent(self)
        if rotulo is not None and rotulo.buddy() is None:
            rotulo.setBuddy(control)
        self._partes.append((rotulo, control, entero))
        self._cuantas = 0
        self._acomodar()

    def mostrar(self, cual, si: bool) -> None:
        """«cual» es el control o su número de orden. Lo que se oculta no deja un hueco."""
        numero = cual if isinstance(cual, int) else next(n for n, (_, control, _) in enumerate(self._partes) if control is cual)
        if si == (numero not in self._ocultas):
            return
        self._ocultas ^= {numero}
        for pieza in self._partes[numero][:2]:
            if pieza is not None:
                poner_visible(pieza, si)
        self._cuantas = 0
        self._acomodar()

    def se_ve(self, control: QWidget) -> bool:
        return next(n for n, (_, uno, _) in enumerate(self._partes) if uno is control) not in self._ocultas

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._acomodar()

    def minimumSizeHint(self) -> QSize:
        """Con dos columnas también se puede angostar la ventana: al hacerlo pasa a una."""
        return QSize(min(super().minimumSizeHint().width(), self.ANCHO - 60), super().minimumSizeHint().height())

    def _acomodar(self) -> None:
        cuantas = max(1, min(self._maximo, self.width() // self.ANCHO))
        if cuantas == self._cuantas:
            return
        self._cuantas = cuantas
        while self._cuadro.count():
            self._cuadro.takeAt(0)
        fila = columna = 0
        for numero, (rotulo, control, entero) in enumerate(self._partes):
            if numero not in self._ocultas:
                if entero and columna:
                    fila, columna = fila + 1, 0
                desde = columna * 2
                if rotulo is not None:
                    self._cuadro.addWidget(rotulo, fila, desde, Qt.AlignmentFlag.AlignTop if control.sizeHint().height() > 60 else Qt.AlignmentFlag.AlignVCenter)
                    desde += 1
                self._cuadro.addWidget(control, fila, desde, 1, -1 if entero else 1)
                columna = 0 if entero else (columna + 1) % cuantas
                fila += columna == 0
        for n in range(self._maximo):
            self._cuadro.setColumnStretch(n * 2, 0)
            self._cuadro.setColumnStretch(n * 2 + 1, 1 if n < cuantas else 0)
        self.updateGeometry()


def leer_control(control: QWidget):
    """Lo que hay en un control de la ficha, sea del tipo que sea."""
    if isinstance(control, (Opciones, Casillas)):
        return control.valor()
    if isinstance(control, QCheckBox):
        return control.isChecked()
    if isinstance(control, ListaEscribible):
        return control.currentText()
    if isinstance(control, QComboBox):
        return control.currentData()
    return control.toPlainText() if isinstance(control, QPlainTextEdit) else control.text()


def poner_en_control(control: QWidget, valor) -> None:
    if isinstance(control, (Opciones, Casillas)):
        control.poner(valor)
    elif isinstance(control, QCheckBox):
        control.setChecked(bool(valor))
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


def enlazar_lugares(departamento: ListaEscribible, municipio: ListaEscribible, usados=lambda: ()) -> None:
    """Los municipios que se ofrecen son los del departamento y, al elegir un municipio, su departamento se llena solo.

    Se usa igual en todos los lugares donde se pide un municipio. «usados» da los que ya se escribieron y no son de Guatemala.
    """
    puesto = [""]  # el departamento que llenó el programa: ese sí se puede cambiar si cambia el municipio

    def segun_departamento(nombre: str) -> None:
        municipio.poner_valores([*([] if nombre in lugares.MUNICIPIOS else usados()), *lugares.municipios_de(nombre)])

    def segun_municipio(nombre: str) -> None:
        posibles, actual = lugares.departamentos_con(nombre), departamento.currentText().strip()
        if len(posibles) == 1 and actual in ("", puesto[0]) and actual != posibles[0]:
            puesto[0] = posibles[0]
            poner_en_control(departamento, posibles[0])

    departamento.currentTextChanged.connect(segun_departamento)
    municipio.currentTextChanged.connect(segun_municipio)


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
    dar_aspecto(nueva, columnas)
    nueva.columnas = _Columnas(nueva, columnas, anchas)


def dar_aspecto(nueva: QTableWidget, columnas) -> None:
    nueva.setHorizontalHeaderLabels(columnas)
    encabezado = nueva.horizontalHeader()
    encabezado.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    encabezado.setMinimumSectionSize(60)
    nueva.etiquetas, nueva.orden = set(), None
    nueva.setItemDelegate(Pintor(nueva))
    encabezado.setHighlightSections(False)
    nueva.verticalHeader().hide()
    nueva.verticalHeader().setMinimumSectionSize(20)
    nueva.verticalHeader().setDefaultSectionSize(ASPECTO.alto_de_renglon)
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
    una.columnas.medir()
    una.setUpdatesEnabled(True)


# Tonos del tema con que se resalta una fila.
FONDO_AVISO, FONDO_NO, FONDO_VARIOS, FONDO_ANULADA = "r_aviso", "r_no", "r_varios", "r_anulada"
TONO, LLENO = Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 2


def resaltar(una: QTableWidget, fila: int, tono: str) -> None:
    """Pinta una fila. La razón va siempre escrita en una columna: el color solo ayuda."""
    for columna in range(una.columnCount()):
        if una.item(fila, columna):
            una.item(fila, columna).setData(TONO, tono)


# --- Etiquetas de estado y barras ---

# Con qué empieza un estado, y sus tonos de fondo y de letra. El primero que coincide es el que vale.
ESTADOS = (
    ("Creada", "r_completa", "l_completa"), ("Creado", "r_completa", "l_completa"), ("Completa", "r_completa", "l_completa"), ("Sin cambios", "r_completa", "l_completa"),
    ("Sin crear", "r_aviso", "l_aviso"), ("Incompleta", "r_aviso", "l_aviso"), ("Sin copiar", "r_aviso", "l_aviso"), ("Sin clasificar", "r_aviso", "l_aviso"),
    ("Planificada", "r_planificada", "l_planificada"), ("Por confirmar", "r_no", "l_no"),
    ("No se encuentra", "r_no", "l_no"), ("Anulada", "r_no", "l_no"),
    ("En proceso de eliminación", "r_anulada", "l_anulada"), ("Se editó", "r_planificada", "l_planificada"), ("Nombres copiados", "r_completa", "l_completa"),
)


def etiquetar(una: QTableWidget, *nombres: str) -> None:
    """Esas columnas muestran un estado: se ve como una etiqueta de color, siempre con su palabra."""
    una.etiquetas = {n for n in range(una.columnCount()) if una.horizontalHeaderItem(n).text() in nombres}


def poner_barras(una: QTableWidget, columna: int, cuentas) -> None:
    """Esas celdas se ven como barras que se llenan. Lo escrito aparece al pasar el ratón o al hacer clic en la fila.

    «cuentas» lleva, en cada fila, cuántos hay y de cuántos, o None si no tiene límite.
    """
    una.setMouseTracking(True)
    for fila, cuenta in enumerate(cuentas):
        if cuenta:
            una.item(fila, columna).setData(LLENO, cuenta[0] / cuenta[1])
    una.columnas.medir()  # las barras piden más ancho que los números


class Pintor(QStyledItemDelegate):
    """Dibuja las celdas: el fondo de una fila resaltada, las etiquetas de estado y las barras."""

    def __init__(self, una: QTableWidget):
        super().__init__(una)
        self._una = una

    def sizeHint(self, opcion, lugar) -> QSize:
        mide = super().sizeHint(opcion, lugar)
        return QSize(max(mide.width() + 18, 130 if lugar.data(LLENO) is not None else 0), mide.height()) if self._es_especial(lugar) else mide

    def _es_especial(self, lugar) -> bool:
        return lugar.data(LLENO) is not None or (lugar.column() in self._una.etiquetas and bool(lugar.data()))

    def paint(self, pintor: QPainter, opcion, lugar) -> None:
        elegida = bool(opcion.state & QStyle.StateFlag.State_Selected)
        if (tono := lugar.data(TONO)) and not elegida:
            pintor.fillRect(opcion.rect, QColor(ASPECTO.color(tono)))
            if tono[2:] in ASPECTO.propios:   # con un color que eligió la persona, la letra se aclara o se oscurece para que se lea
                opcion.palette.setColor(QPalette.ColorRole.Text, QColor(ASPECTO.color(f"l_{tono[2:]}")))
        if not self._es_especial(lugar):
            super().paint(pintor, opcion, lugar)
            return
        celda = QStyleOptionViewItem(opcion)
        self.initStyleOption(celda, lugar)
        celda.text = ""
        self._una.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, celda, pintor, self._una)
        pintor.save()
        pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setFont(opcion.font)
        if lugar.data(LLENO) is not None:
            encima = elegida or bool(opcion.state & QStyle.StateFlag.State_MouseOver)
            self._barra(pintor, opcion.rect, lugar.data(LLENO), lugar.data() if encima else "")
        else:
            self._etiqueta(pintor, opcion, lugar.data())
        pintor.restore()

    def _etiqueta(self, pintor, opcion, dicho: str) -> None:
        fondo, letra = next(((f, t) for comienzo, f, t in ESTADOS if dicho.startswith(comienzo)), ("cabecera", "suave"))
        alto = min(opcion.rect.height() - 6, opcion.fontMetrics.height() + 6)
        cabe = opcion.rect.width() - 28
        dicho = opcion.fontMetrics.elidedText(dicho, Qt.TextElideMode.ElideRight, cabe)
        marco = QRectF(opcion.rect.x() + 6, opcion.rect.center().y() - alto / 2 + 1, opcion.fontMetrics.horizontalAdvance(dicho) + 18, alto)
        pintor.setBrush(QColor(ASPECTO.color(fondo)))
        pintor.drawRoundedRect(marco, alto / 2, alto / 2)
        pintor.setPen(QColor(ASPECTO.color(letra)))
        pintor.drawText(marco, Qt.AlignmentFlag.AlignCenter, dicho)

    @staticmethod
    def _barra(pintor, celda, lleno: float, escrito: str) -> None:
        marco = QRectF(celda.adjusted(8, 0, -10, 0))
        alto = min(celda.height() - 8, 22 if not escrito else celda.height() - 6)
        marco = QRectF(marco.x(), celda.center().y() - alto / 2 + 1, marco.width(), alto)
        # El color dice si queda lugar: normal, completo o pasado de su límite.
        fondo, relleno = ("elegido", "accion") if lleno < 1 else ("verde_claro", "verde") if lleno == 1 else ("aviso", "aviso_borde")
        pintor.setBrush(QColor(ASPECTO.color("papel" if escrito else fondo)))
        pintor.setPen(QColor(ASPECTO.color("borde" if escrito else fondo)))
        pintor.drawRoundedRect(marco, 5, 5)
        pintor.setPen(Qt.PenStyle.NoPen)
        pintor.setBrush(QColor(ASPECTO.color(fondo if escrito else relleno)))  # detrás de las letras va el tono claro
        if lleno > 0:
            pintor.drawRoundedRect(QRectF(marco.x(), marco.y(), max(8, marco.width() * min(lleno, 1)), alto), 5, 5)
        if escrito:
            pintor.setPen(QColor(ASPECTO.color("tinta")))
            pintor.drawText(marco, Qt.AlignmentFlag.AlignCenter, escrito)


# --- Ancho de las columnas ---


class _Columnas(QObject):
    """Reparte el ancho de la tabla. Si alguien ensancha una columna con el ratón, lo recuerda para la próxima vez."""

    def __init__(self, una: QTableWidget, nombres, anchas):
        super().__init__(una)
        self._una, self._nombres = una, list(nombres)
        self._anchas = {n for n, nombre in enumerate(nombres) if not anchas or nombre in anchas}
        self._clave = "columnas " + " | ".join(nombres)
        self._propias: dict[str, int] = PREFERENCIAS.leer(self._clave, {})
        self.minimos: dict[int, int] = {}   # el menor ancho de una columna larga, si no es el usual
        self._ajustando = False
        encabezado = una.horizontalHeader()
        encabezado.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        encabezado.sectionResized.connect(self._al_cambiar)
        encabezado.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        encabezado.customContextMenuRequested.connect(self._menu)
        una.viewport().installEventFilter(self)

    def eventFilter(self, _pieza, evento) -> bool:
        if evento.type() == QEvent.Type.Resize:
            self.repartir()
        return False

    def medir(self) -> None:
        """Cada columna corta toma el ancho de lo que tiene; después se reparte lo que sobra."""
        self._ajustando = True
        for n in range(len(self._nombres)):
            if n not in self._anchas and self._nombres[n] not in self._propias:
                self._una.resizeColumnToContents(n)
                self._una.setColumnWidth(n, min(self._una.columnWidth(n) + 12, 260))
        self._ajustando = False
        self.repartir()

    def repartir(self) -> None:
        if self._ajustando:
            return
        self._ajustando = True
        visibles = [n for n in range(len(self._nombres)) if not self._una.isColumnHidden(n)]
        for n in visibles:
            if ancho := self._propias.get(self._nombres[n]):
                self._una.setColumnWidth(n, ancho)
        libres = [n for n in visibles if n in self._anchas and self._nombres[n] not in self._propias]
        sobra = self._una.viewport().width() - sum(self._una.columnWidth(n) for n in visibles if n not in libres)
        if not libres and visibles and sobra > 0:  # que no quede un hueco a la derecha
            self._una.setColumnWidth(visibles[-1], self._una.columnWidth(visibles[-1]) + sobra)
        for posicion, n in enumerate(libres):
            ancho = max(self.minimos.get(n, 110), sobra // (len(libres) - posicion))
            self._una.setColumnWidth(n, ancho)
            sobra -= ancho
        self._ajustando = False
        if filas := self._una.property("filasALaVista"):
            self._una.setFixedHeight(alto_de_tabla(self._una, filas))

    def _al_cambiar(self, columna: int, _antes: int, ancho: int) -> None:
        if self._ajustando or not QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            return
        self.recordar(columna, ancho)

    def recordar(self, columna: int, ancho: int) -> None:
        self._propias[self._nombres[columna]] = ancho
        PREFERENCIAS.guardar(self._clave, self._propias)
        self.repartir()

    def restablecer(self) -> None:
        self._propias = {}
        PREFERENCIAS.guardar(self._clave, {})
        self.medir()

    def _menu(self, lugar) -> None:
        menu = QMenu(self._una)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.addAction("Volver al ancho original de las columnas", self.restablecer).setEnabled(bool(self._propias))
        menu.popup(self._una.horizontalHeader().mapToGlobal(lugar))


def reajustar_tablas() -> None:
    """Cambió el tamaño de la letra o el alto de los renglones."""
    for una in QApplication.allWidgets():
        if isinstance(una, QTableWidget) and hasattr(una, "columnas"):
            una.verticalHeader().setDefaultSectionSize(ASPECTO.alto_de_renglon)
            una.columnas.medir()


# --- Ordenar con un clic ---


def ordenable(una: QTableWidget, al_cambiar) -> None:
    """Un clic en un encabezado ordena por esa columna; otro, al revés; y otro vuelve al orden de siempre."""
    def al_tocar(columna: int) -> None:
        antes, al_reves = una.orden or (None, False)
        una.orden = (columna, False) if columna != antes else (columna, True) if not al_reves else None
        encabezado.setSortIndicatorShown(una.orden is not None)
        if una.orden:
            encabezado.setSortIndicator(columna, Qt.SortOrder.DescendingOrder if una.orden[1] else Qt.SortOrder.AscendingOrder)
        al_cambiar()

    encabezado = una.horizontalHeader()
    encabezado.setSectionsClickable(True)
    encabezado.sectionClicked.connect(al_tocar)
    for n in range(una.columnCount()):
        una.horizontalHeaderItem(n).setToolTip("Haga clic para ordenar por esta columna.\nArrastre su borde para cambiar el ancho.")


def quitar_orden(una: QTableWidget) -> None:
    """Vuelve al orden de siempre, porque se eligió otro fuera de la tabla."""
    una.orden = None
    una.horizontalHeader().setSortIndicatorShown(False)


def en_orden(una: QTableWidget, cosas: list, fila_de) -> list:
    """Las mismas cosas en el orden que se eligió en la tabla. «fila_de» da lo que se escribe de cada una."""
    if not una.orden:
        return list(cosas)
    columna, al_reves = una.orden
    claves = [(clave_de_orden(fila_de(c)[columna]), c) for c in cosas]
    con_dato = sorted((par for par in claves if par[0] is not None), key=lambda par: par[0], reverse=al_reves)
    return [c for _, c in con_dato] + [c for clave, c in claves if clave is None]  # lo vacío, siempre al final


ANCHO_DE_CASILLA = 40  # la casilla y un poco más, para acertar sin apuntar con cuidado


class TablaMarcable(QTableWidget):
    """Tabla con una casilla en cada fila. La marca un clic en la casilla.

    El doble clic en la fila la abre; en las listas donde no hay nada que abrir, la marca.

    Un clic en el resto de la fila no marca nada: sirve para mover la lista con la rueda.
    Para marcar varias se arrastra el ratón sobre ellas, o se marca la primera y luego se toca
    la última con Shift. Todas quedan como la primera: si esa se desmarca, se desmarcan.
    Con el teclado: flechas para moverse, barra espaciadora para marcar y Ctrl+A para todas.
    Lo marcado se recuerda por su clave, aunque se filtre o se cambie el orden.
    """

    cambio = Signal()

    def __init__(self, columnas, anchas=(), con_elegida: bool = False, se_abre: bool = False):
        """Con «con_elegida», además de las marcadas hay una fila elegida. Con cualquiera de las dos, el doble clic avisa con «cellDoubleClicked»."""
        super().__init__(0, len(columnas))
        _preparar(self, columnas, anchas)
        self._con_elegida, self._se_abre = con_elegida, se_abre or con_elegida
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
        if self._se_abre and not self._en_la_casilla(evento.position().toPoint().x()):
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
    boton.clicked.connect(lambda: abrir_bajo(boton, menu))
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
    """Lo que mide con esas filas a la vista. Si las columnas no caben a lo ancho, deja lugar para su barra."""
    una.setProperty("filasALaVista", filas)
    anchas = sum(una.columnWidth(n) for n in range(una.columnCount()) if not una.isColumnHidden(n)) > una.viewport().width() + 2
    return una.horizontalHeader().sizeHint().height() + 12 + una.verticalHeader().defaultSectionSize() * filas + (16 if anchas else 0)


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


class AlCerrarse(QObject):
    """Anota en el botón cuándo se cerró lo que había desplegado, si fue por un clic en él mismo."""

    def __init__(self, boton: QPushButton, desplegado: QWidget):
        super().__init__(desplegado)
        self._boton = boton
        desplegado.installEventFilter(self)

    def eventFilter(self, _desplegado, evento) -> bool:
        if evento.type() == QEvent.Type.Hide and self._boton.rect().contains(self._boton.mapFromGlobal(QCursor.pos())):
            self._boton.setProperty("cerrado", monotonic())
        return False


def se_acaba_de_cerrar(boton: QPushButton) -> bool:
    """El primer clic sobre el botón cierra lo desplegado y llega también al botón: sin esto, se abriría otra vez."""
    return monotonic() - (boton.property("cerrado") or 0) < 0.6


def abrir_bajo(boton: QPushButton, menu: QMenu) -> None:
    """Despliega el menú debajo del botón. Con otro clic en el botón, se cierra."""
    if se_acaba_de_cerrar(boton):
        boton.setProperty("cerrado", 0)
        if menu.testAttribute(Qt.WidgetAttribute.WA_DeleteOnClose):
            menu.deleteLater()
        return
    if not menu.property("vigilado"):
        menu.setProperty("vigilado", True)
        AlCerrarse(boton, menu)
    menu.popup(boton.mapToGlobal(boton.rect().bottomLeft() + QPoint(0, 2)))


def poner_visible(pieza: QWidget, si: bool) -> None:
    """Muestra u oculta. Una pieza que todavía no está en su página no se muestra: se abriría como otra ventana."""
    if not si:
        pieza.hide()
    elif pieza.parentWidget():
        pieza.show()


def despues(hacer, espera: int = 0) -> None:
    """Deja que la pantalla responda primero y luego hace el trabajo."""
    QTimer.singleShot(espera, hacer)

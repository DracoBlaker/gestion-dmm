"""El menú de la izquierda. De normal solo muestra los dibujos; al poner el ratón encima se abre con los nombres.

Al abrirse desplaza la pantalla, sin taparla. Con el botón de fijar se queda siempre abierto.
"""

from PySide6.QtCore import QEasingCurve, QEvent, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from cmc import ENTREGA, NOMBRE, VERSION
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas.controles import poner_visible
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.iconos import poner_icono

ANCHO, ANGOSTO = 252, 52
LOGO = 32
ESPERA = 280      # milésimas de segundo con el ratón encima antes de abrirse: si solo pasa de largo, no se mueve nada


class Menu(QWidget):
    cambio = Signal()          # ocupa otro ancho
    buscar = Signal()
    se_mueve = Signal(int)     # va por este ancho mientras se abre o se cierra
    DURACION = 170             # milésimas de segundo; con 0, sin movimiento

    def __init__(self, padre):
        super().__init__(padre, objectName="menu")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.fijo = PREFERENCIAS.leer("menu fijo", False)
        self.abierto = self.fijo
        self._rotulos: list[tuple[QLabel, str]] = []
        self.dentro = QWidget(self, objectName="menuInterior")  # mide siempre lo mismo; angosto, solo se ve su orilla
        columna = QVBoxLayout(self.dentro)
        columna.setContentsMargins(9, 14, 8, 12)
        columna.setSpacing(4)
        arriba = QHBoxLayout()
        self._logo = QLabel()
        self._logo.setFixedSize(LOGO + 4, LOGO + 4)
        self._logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._fijar = QPushButton(objectName="redondo")
        self._fijar.clicked.connect(self._al_fijar)
        arriba.addWidget(self._logo)
        arriba.addSpacing(4)
        arriba.addWidget(QLabel(NOMBRE, objectName="marca"), 1)
        arriba.addWidget(self._fijar)
        columna.addLayout(arriba)
        self.boton_buscar = self.boton("Buscar…", "buscar")
        self.boton_buscar.setToolTip("Buscar en todo el sistema")
        self.boton_buscar.clicked.connect(self.buscar)
        self.paralelo = QPushButton(objectName="redondo")
        poner_icono(self.paralelo, "paralelo", "menu_texto")
        self.paralelo.setToolTip("Pantallas en paralelo: ver dos o tres a la vez, o abrir una en otra ventana")
        fila = QHBoxLayout()
        self.deshacer, self.rehacer = QPushButton(objectName="redondo"), QPushButton(objectName="redondo")
        for boton, icono in ((self.deshacer, "deshacer"), (self.rehacer, "rehacer")):
            poner_icono(boton, icono, "menu_texto")
        self.poner_acciones("", "")
        fila.setSpacing(0)
        fila.addWidget(self.boton_buscar, 1)
        for boton in (self.deshacer, self.rehacer, self.paralelo):
            fila.addWidget(boton)
        columna.addLayout(fila)
        self.oficina = self.boton("", "oficina")
        self.oficina.setToolTip("Elegir de qué oficina se ven los proyectos, las actividades y los informes")
        self.oficina.hide()
        columna.addWidget(self.oficina)
        self.zona = QScrollArea()
        self.zona.setWidgetResizable(True)
        self.zona.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        columna.addWidget(self.zona, 1)
        self.quien = self.boton("", "usuario")
        self.quien.setToolTip("Elegir a otra persona, sin cerrar el sistema")
        columna.addWidget(self.quien)
        self._version = QLabel(objectName="ayudaMenu")
        self._version.setMinimumHeight(ASPECTO.medida(36))
        columna.addWidget(self._version)
        self._orilla = QWidget(self, objectName="orilla")
        self._reloj = QTimer(self, singleShot=True)
        self._reloj.timeout.connect(self._al_vencer)
        self._paso = QVariantAnimation(self)
        self._paso.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._paso.valueChanged.connect(self._mover)
        self._paso.finished.connect(self._terminar_de_mover)
        padre.installEventFilter(self)
        self.poner_logo(None)
        self.reajustar()

    # --- Lo que lleva ---

    @staticmethod
    def boton(nombre: str, icono: str, **opciones) -> QPushButton:
        uno = QPushButton(nombre, **opciones)
        poner_icono(uno, icono, "menu_texto", "menu_elegido_texto")
        return uno

    def rotulo(self, nombre: str) -> QLabel:
        """Un separador. Con el menú angosto queda solo su línea."""
        uno = QLabel(nombre, objectName="grupo")
        uno.setMinimumHeight(uno.sizeHint().height())
        self._rotulos.append((uno, nombre))
        uno.setText(nombre if self.abierto else "")
        return uno

    def poner_contenido(self, interior: QWidget, rotulos: list) -> None:
        self._rotulos = rotulos
        anterior = self.zona.takeWidget()
        if anterior:  # puede ser el del botón que se acaba de tocar: se borra después
            anterior.deleteLater()
        self.zona.setWidget(interior)

    def poner_logo(self, imagen: QPixmap | None) -> None:
        if imagen is None or imagen.isNull():
            self._logo.setPixmap(QApplication.windowIcon().pixmap(LOGO, LOGO))
        else:
            puntos = self.devicePixelRatioF()
            chica = imagen.scaled(QSize(LOGO + 4, LOGO + 4) * puntos, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            chica.setDevicePixelRatio(puntos)
            self._logo.setPixmap(chica)

    def poner_oficina(self, nombre: str, si: bool) -> None:
        """El nombre se corta si no cabe; completo, está en su explicación."""
        cabe = self.oficina.fontMetrics().elidedText(nombre, Qt.TextElideMode.ElideRight, self.ancho - ASPECTO.medida(86))
        self.oficina.setText(f"{cabe}  ▾".replace("&", "&&"))
        self.oficina.setToolTip(f"{nombre}. Aquí se elige de qué oficina se ven los proyectos, las actividades y los informes")
        poner_visible(self.oficina, si)

    def poner_acciones(self, deshacer: str, rehacer: str) -> None:
        """Lo que se puede deshacer y rehacer, por el aviso que dio al hacerse."""
        for boton, que, nombre, teclas in ((self.deshacer, "Deshacer", deshacer, "Ctrl+Z"), (self.rehacer, "Rehacer", rehacer, "Ctrl+Y")):
            boton.setEnabled(bool(nombre))
            boton.setToolTip((f"{que}: {nombre}" if nombre else f"No hay nada que {que.lower()}") + f"  ({teclas})")
            boton.setAccessibleName(que)

    # --- Abrir y cerrar ---

    @property
    def ocupa(self) -> int:
        """El ancho que se le quita a la pantalla."""
        return self.ancho if self.abierto else ANGOSTO

    @property
    def ancho(self) -> int:
        return ASPECTO.medida(ANCHO)

    def reajustar(self) -> None:
        alto = self.parentWidget().height()
        self.setGeometry(0, 0, self.ocupa, alto)
        self.dentro.setGeometry(0, 0, self.ancho, alto)
        self._orilla.setGeometry(self.width() - 1, 0, 1, alto)
        for uno, nombre in self._rotulos:
            uno.setText(nombre if self.abierto else "")
        self._version.setText(f"{ENTREGA}\nVersión {VERSION}" if self.abierto else "")
        self._fijar.setVisible(self.abierto)
        poner_icono(self._fijar, "soltar" if self.fijo else "fijar", "menu_texto")
        self._fijar.setToolTip("Dejar solo los dibujos y abrir el menú al poner el ratón encima" if self.fijo else "Dejar el menú siempre abierto")
        self.raise_()

    def abrir(self, si: bool) -> None:
        si = si or self.fijo
        if si != self.abierto:
            antes = self.width()
            self.abierto = si
            if not self.DURACION or not self.isVisible():
                self.reajustar()
                self.cambio.emit()
                return
            # La pantalla se desliza entera y toma su nuevo ancho una sola vez: al final si el menú se abre, al principio si se cierra.
            if si:
                self.reajustar()
            else:
                self.cambio.emit()
            self._mover(antes)
            self._paso.stop()
            self._paso.setDuration(self.DURACION)
            self._paso.setStartValue(antes)
            self._paso.setEndValue(self.ocupa)
            self._paso.start()

    def _mover(self, ancho: int) -> None:
        self.setGeometry(0, 0, ancho, self.height())
        self._orilla.setGeometry(ancho - 1, 0, 1, self.height())
        self.se_mueve.emit(ancho)

    def _terminar_de_mover(self) -> None:
        self.reajustar()
        self.cambio.emit()

    def _al_fijar(self) -> None:
        self.fijo = not self.fijo
        PREFERENCIAS.guardar("menu fijo", self.fijo)
        self.reajustar()
        self.cambio.emit()

    def enterEvent(self, evento) -> None:
        self._reloj.start(ESPERA)
        super().enterEvent(evento)

    def leaveEvent(self, evento) -> None:
        self._reloj.start(300)
        super().leaveEvent(evento)

    def _al_vencer(self) -> None:
        if QApplication.activePopupWidget():  # hay un menú del botón derecho abierto
            self._reloj.start(300)
        else:
            self.abrir(self.underMouse())

    def mousePressEvent(self, evento) -> None:
        self.abrir(True)  # en una pantalla táctil no hay ratón que poner encima

    def eventFilter(self, _padre, evento) -> bool:
        if evento.type() == QEvent.Type.Resize:
            self.reajustar()
        return False

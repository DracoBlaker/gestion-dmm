"""Opciones grandes, cada una con su nombre y una línea que la explica."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QGridLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from cmc.pantallas.piezas import texto

POR_RENGLON = 3


class _Tarjetita(QPushButton):
    doble = Signal()

    def __init__(self, nombre: str, que: str):
        super().__init__(objectName="tarjetita", checkable=True)
        self.setAccessibleName(f"{nombre}. {que}")
        columna = QVBoxLayout(self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        columna.setContentsMargins(12, 9, 12, 9)
        columna.setSpacing(2)
        for pieza in (texto(nombre, "nombreDeOpcion"), texto(que, "ayuda")):
            pieza.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            columna.addWidget(pieza)
        columna.addStretch()
        self.setMinimumHeight(76)

    def sizeHint(self) -> QSize:
        """Un botón se mide por su texto, y este lo lleva en dos renglones aparte."""
        ancho = max(self.width(), 200)
        return QSize(200, max(76, self.layout().heightForWidth(ancho)))

    minimumSizeHint = sizeHint

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self.updateGeometry()

    def mouseDoubleClickEvent(self, evento) -> None:
        super().mouseDoubleClickEvent(evento)
        self.doble.emit()


class Tarjetitas(QWidget):
    elegida = Signal(str)
    confirmada = Signal()   # con doble clic: elegir y continuar

    def __init__(self, opciones: dict[str, str]):
        super().__init__()
        cuadro = QGridLayout(self)
        cuadro.setContentsMargins(0, 0, 0, 0)
        cuadro.setSpacing(8)
        self.botones: dict[str, _Tarjetita] = {}
        for n, (nombre, que) in enumerate(opciones.items()):
            una = self.botones[nombre] = _Tarjetita(nombre, que)
            una.clicked.connect(lambda _=False, x=nombre: self._al_tocar(x))
            una.doble.connect(lambda x=nombre: (self._al_tocar(x), self.confirmada.emit()))
            cuadro.addWidget(una, n // POR_RENGLON, n % POR_RENGLON)
        for n in range(POR_RENGLON):
            cuadro.setColumnStretch(n, 1)

    def _al_tocar(self, nombre: str) -> None:
        self.elegir(nombre)
        self.elegida.emit(nombre)

    def elegir(self, nombre: str) -> None:
        """Vacío: ninguna."""
        for otro, boton in self.botones.items():
            boton.setChecked(otro == nombre)

    def valor(self) -> str:
        return next((nombre for nombre, boton in self.botones.items() if boton.isChecked()), "")

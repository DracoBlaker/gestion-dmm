"""Vista previa: un documento tal como quedará impreso, sin abrir Word ni Excel."""

from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from cmc.documentos.imagenes import paginas_de, ver
from cmc.pantallas.imprimir import imprimir_pdf
from cmc.pantallas.piezas import texto

PASO, MENOR, MAYOR = 1.25, 0.5, 5.0   # cuánto cambia cada vez, y entre qué límites: 1 es la hoja completa
ORILLA = 36                           # puntos que quedan libres alrededor de la hoja


class VistaPrevia(QDialog):
    """Al abrirse muestra completa la primera hoja. Con «+» y «−», o Ctrl y la rueda, se acerca y se aleja."""

    def __init__(self, padre, titulo: str, archivo: Path):
        super().__init__(padre)
        self.setWindowTitle(f"Vista previa de «{titulo}»")
        pantalla = self.screen().availableGeometry()
        self.resize(min(1180, pantalla.width() - 60), min(900, pantalla.height() - 60))
        self._archivo, self._zoom, self._faltan = archivo, 1.0, []
        columna = QVBoxLayout(self)
        fila = QHBoxLayout()
        cerrar, imprimir = QPushButton("← Volver"), QPushButton("Imprimir…", objectName="principal")
        self.menos, self.mas, self.completa = QPushButton("−"), QPushButton("+"), QPushButton("Hoja completa")
        self.menos.setToolTip("Ver más pequeño")
        self.mas.setToolTip("Ver más grande")
        self._cuanto = texto("", "ayuda")
        self._cuanto.setWordWrap(False)
        hojas = paginas_de(archivo)
        cuantas = texto(f"{hojas} {'página' if hojas == 1 else 'páginas'}. Es solo para verlo: para cambiarlo, use «Abrir para editar».", "ayuda")
        for pieza in (cerrar, imprimir, self.menos, self._cuanto, self.mas, self.completa):
            fila.addWidget(pieza)
        fila.addWidget(cuantas, 1)
        columna.addLayout(fila)
        self.zona, interior = QScrollArea(), QWidget(objectName="interior")
        self.zona.setWidgetResizable(True)
        self.zona.setWidget(interior)
        dentro = QVBoxLayout(interior)
        dentro.setSpacing(14)
        self.hojas = [QLabel(objectName="hoja") for _ in range(hojas)]
        for hoja in self.hojas:
            dentro.addWidget(hoja, alignment=Qt.AlignmentFlag.AlignHCenter)
        dentro.addStretch()
        columna.addWidget(self.zona, 1)
        cerrar.clicked.connect(self.reject)
        imprimir.clicked.connect(lambda: imprimir_pdf(self, titulo, [archivo]) and self.accept())
        self.menos.clicked.connect(lambda: self.acercar(1 / PASO))
        self.mas.clicked.connect(lambda: self.acercar(PASO))
        self.completa.clicked.connect(lambda: self.acercar(1 / self._zoom))
        self.zona.viewport().installEventFilter(self)
        muestra = ver(archivo, 100)
        self._proporcion = (muestra.width(), muestra.height()) if not muestra.isNull() else (85, 110)
        self._reloj = QTimer(self, interval=0)  # una página a la vez, para que la ventana responda desde el principio
        self._reloj.timeout.connect(self._dibujar_una)
        self.acercar(1)

    @property
    def lado(self) -> int:
        """El lado más largo de cada hoja, en puntos de pantalla. Con zoom 1 cabe la primera hoja entera."""
        ancho, alto = self._proporcion
        libre = self.zona.viewport().size()
        cabe = min((libre.width() - ORILLA) / ancho, (libre.height() - ORILLA) / alto)
        return max(200, round(max(ancho, alto) * cabe * self._zoom))

    def acercar(self, veces: float) -> None:
        self._zoom = min(MAYOR, max(MENOR, self._zoom * veces))
        self.menos.setEnabled(self._zoom > MENOR)
        self.mas.setEnabled(self._zoom < MAYOR)
        self.completa.setEnabled(abs(self._zoom - 1) > .01)
        self._cuanto.setText(f"{self._zoom * 100:.0f} %")
        self._faltan = list(range(len(self.hojas)))
        self._reloj.start()

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._faltan = list(range(len(self.hojas)))  # al cambiar la ventana, la hoja se ajusta con ella
        self._reloj.start(60)

    def eventFilter(self, _pieza, evento) -> bool:
        if evento.type() == QEvent.Type.Wheel and evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.acercar(PASO if evento.angleDelta().y() > 0 else 1 / PASO)
            return True
        return False

    def _dibujar_una(self) -> None:
        self._reloj.setInterval(0)
        if not self._faltan:
            self._reloj.stop()
            return
        pagina, puntos = self._faltan.pop(0), self.devicePixelRatioF()
        mapa = QPixmap.fromImage(ver(self._archivo, round(self.lado * puntos), pagina))
        mapa.setDevicePixelRatio(puntos)
        self.hojas[pagina].setPixmap(mapa)
        self.hojas[pagina].setFixedSize(mapa.deviceIndependentSize().toSize())

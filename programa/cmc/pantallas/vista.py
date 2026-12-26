"""Vista previa: un documento tal como quedará impreso, sin abrir Word ni Excel."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from cmc.documentos.imagenes import paginas_de, ver
from cmc.pantallas.imprimir import imprimir_pdf
from cmc.pantallas.piezas import texto

TAMANOS = (600, 850, 1100, 1500, 2000)  # lado más largo de cada página, en puntos de pantalla


class VistaPrevia(QDialog):
    def __init__(self, padre, titulo: str, archivo: Path):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.resize(940, 780)
        self._archivo, self._tamano, self._faltan = archivo, 2, []
        columna = QVBoxLayout(self)
        fila = QHBoxLayout()
        cerrar, imprimir = QPushButton("← Volver"), QPushButton("Imprimir…", objectName="principal")
        self.menos, self.mas = QPushButton("−"), QPushButton("+")
        self.menos.setToolTip("Ver más pequeño")
        self.mas.setToolTip("Ver más grande")
        hojas = paginas_de(archivo)
        cuantas = texto(f"{hojas} {'página' if hojas == 1 else 'páginas'}. Es solo para verlo: para cambiarlo, use «Abrir para editar».", "ayuda")
        for pieza in (cerrar, imprimir, self.menos, self.mas):
            fila.addWidget(pieza)
        fila.addWidget(cuantas, 1)
        columna.addLayout(fila)
        zona, interior = QScrollArea(), QWidget(objectName="interior")
        zona.setWidgetResizable(True)
        zona.setWidget(interior)
        dentro = QVBoxLayout(interior)
        dentro.setSpacing(14)
        self.hojas = [QLabel(objectName="hoja") for _ in range(hojas)]
        for hoja in self.hojas:
            dentro.addWidget(hoja, alignment=Qt.AlignmentFlag.AlignHCenter)
        dentro.addStretch()
        columna.addWidget(zona, 1)
        cerrar.clicked.connect(self.reject)
        imprimir.clicked.connect(lambda: imprimir_pdf(self, titulo, [archivo]) and self.accept())
        self.menos.clicked.connect(lambda: self._cambiar(-1))
        self.mas.clicked.connect(lambda: self._cambiar(1))
        self._reloj = QTimer(self, interval=0)  # una página a la vez, para que la ventana responda desde el principio
        self._reloj.timeout.connect(self._dibujar_una)
        self._cambiar(0)

    def _cambiar(self, paso: int) -> None:
        self._tamano += paso
        self.menos.setEnabled(self._tamano > 0)
        self.mas.setEnabled(self._tamano < len(TAMANOS) - 1)
        self._faltan = list(range(len(self.hojas)))
        self._reloj.start()

    def _dibujar_una(self) -> None:
        if not self._faltan:
            self._reloj.stop()
            return
        pagina, puntos = self._faltan.pop(0), self.devicePixelRatioF()
        mapa = QPixmap.fromImage(ver(self._archivo, round(TAMANOS[self._tamano] * puntos), pagina))
        mapa.setDevicePixelRatio(puntos)
        self.hojas[pagina].setPixmap(mapa)
        self.hojas[pagina].setFixedSize(mapa.deviceIndependentSize().toSize())

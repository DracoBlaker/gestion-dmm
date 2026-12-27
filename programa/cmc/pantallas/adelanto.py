"""Junto a la lista de actividades: lo que tiene la que está elegida, con sus fotos y sus planillas, sin abrirla."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from cmc.datos import actividades, archivos
from cmc.documentos.imagenes import ver
from cmc.pantallas.controles import EnRenglones, poner_visible
from cmc.pantallas.piezas import abrir, etiqueta, texto
from cmc.pantallas.calendario import TONOS
from cmc.reglas.actividades import HOJAS

LADO = 118


class _Miniaturas(QListWidget):
    """Las fotos o las planillas, en pequeño. Un doble clic abre el archivo."""

    _guardadas: dict[str, QIcon] = {}

    def __init__(self):
        super().__init__(objectName="miniaturas")
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(LADO, LADO * 3 // 4))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setGridSize(QSize(LADO + 10, LADO * 3 // 4 + 26))
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.itemDoubleClicked.connect(lambda uno: abrir(uno.data(Qt.ItemDataRole.UserRole)))

    def poner(self, adjuntos: list) -> None:
        self.clear()
        for x in adjuntos:
            ruta = archivos.ubicacion(x.imagen)
            if x.imagen.huella not in self._guardadas:
                self._guardadas[x.imagen.huella] = QIcon(QPixmap.fromImage(ver(ruta, LADO * 2)))
            uno = QListWidgetItem(self._guardadas[x.imagen.huella], x.imagen.nombre if x.clase == "foto" else HOJAS[x.clase])
            uno.setToolTip(f"{x.imagen.nombre}\nDoble clic para verla en grande")
            uno.setData(Qt.ItemDataRole.UserRole, ruta)
            self.addItem(uno)
        renglones = -(-len(adjuntos) // 2)
        self.setFixedHeight(min(renglones, 2) * self.gridSize().height() + 8)
        poner_visible(self, bool(adjuntos))


class Adelanto(QFrame):
    editar = Signal(str)   # abrir la actividad en esa parte; vacío, desde el principio

    def __init__(self, base):
        super().__init__(objectName="tarjeta")
        self._base = base
        self.setMinimumWidth(292)
        self.setMaximumWidth(330)
        columna = QVBoxLayout(self)
        columna.setContentsMargins(14, 12, 14, 14)
        columna.setSpacing(8)
        columna.addWidget(texto("Lo que tiene la actividad elegida", "ayuda"))
        self.titulo, self._estado, self._datos = texto("", "seccion"), etiqueta(""), texto("")
        columna.addWidget(self.titulo)
        columna.addWidget(self._estado, alignment=Qt.AlignmentFlag.AlignLeft)
        columna.addWidget(self._datos)
        self.fotos, self.planillas = _Miniaturas(), _Miniaturas()
        self.sobre_fotos, self.sobre_planillas = texto(""), texto("")
        for rotulo, lista in ((self.sobre_fotos, self.fotos), (self.sobre_planillas, self.planillas)):
            columna.addWidget(rotulo)
            columna.addWidget(lista)
        fila = EnRenglones()
        self._agregar, self._adjuntar = QPushButton("Agregar fotos"), QPushButton("Adjuntar planillas")
        self._agregar.clicked.connect(lambda: self.editar.emit("Fotos"))
        self._adjuntar.clicked.connect(lambda: self.editar.emit("Planillas firmadas"))
        for boton in (self._agregar, self._adjuntar):
            fila.addWidget(boton)
        columna.addLayout(fila)
        columna.addStretch()

    def poner(self, una) -> None:
        """«una» es la de la lista, o None si no hay ninguna."""
        poner_visible(self, una is not None)
        if una is None:
            return
        a = actividades.leer(self._base, una.id)
        fotos, hojas = [x for x in a.adjuntos if x.clase == "foto"], [x for x in a.adjuntos if x.clase != "foto"]
        self.titulo.setText(una.titulo)
        self._estado.setText(una.estado)
        self._estado.setProperty("tono", TONOS[una.estado])
        self._estado.style().unpolish(self._estado)
        self._estado.style().polish(self._estado)
        fechas = "Sin fecha" if not una.desde else f"{una.desde:%d/%m/%Y}" + (f" al {una.hasta:%d/%m/%Y}" if una.hasta != una.desde else "")
        gente = "" if una.personas is None else f"{una.personas} {'persona' if una.personas == 1 else 'personas'}"
        self._datos.setText("\n".join(filter(None, (fechas, una.lugares, gente))))
        self.sobre_fotos.setText(f"Fotos: {len(fotos)}" if fotos else "Todavía no tiene fotos.")
        self.sobre_planillas.setText(f"Planillas firmadas: {len(hojas)}" if hojas else "Todavía no tiene planillas firmadas.")
        self.fotos.poner(fotos)
        self.planillas.poner(hojas)
        ya_se_hizo = not una.planificada
        for pieza in (self.sobre_fotos, self.sobre_planillas, self._agregar, self._adjuntar):
            poner_visible(pieza, ya_se_hizo)
        for boton in (self._agregar, self._adjuntar):
            boton.setEnabled(not una.anulada)

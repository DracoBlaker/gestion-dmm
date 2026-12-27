"""El calendario de un mes con sus actividades, hechas y planificadas. Se usa en «Resumen» y en «Actividades»."""

import calendar
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from cmc.pantallas.controles import abrir_bajo, despues
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.iconos import poner_icono
from cmc.pantallas.piezas import etiqueta, texto
from cmc.reglas import calendario
from cmc.reglas.calendario import DIAS, MESES

A_LA_VISTA = 3   # actividades que caben en un día; las demás salen con «y 2 más»
TONOS = {"Completa": "verde", "Incompleta": "aviso_tinta", "Planificada": "plan", "Por confirmar": "rojo", "Anulada": ""}


class _Evento(QPushButton):
    """El nombre de una actividad, recortado a lo que mide el día."""

    def __init__(self, a):
        super().__init__(objectName="evento")
        self._titulo = a.titulo
        self.setProperty("tono", TONOS[a.estado])
        self.setToolTip(f"{a.titulo}\n{a.estado}" + (f"\n{a.lugares}" if a.lugares else ""))
        self.setAccessibleName(f"{a.titulo}, {a.estado}")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self.setText(self.fontMetrics().elidedText(self._titulo, Qt.TextElideMode.ElideRight, self.width() - 14).replace("&", "&&"))


class _Dia(QFrame):
    """El cuadro de un día. Con doble clic en cualquier parte libre se planifica algo para esa fecha."""

    doble = Signal()

    def __init__(self):
        super().__init__(objectName="dia")

    def mouseDoubleClickEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            despues(lambda: self.doble.emit())  # la página puede cambiar y borrar este cuadro: primero termina el clic


class Calendario(QWidget):
    elegida = Signal(str)       # abrir esa actividad
    planificar = Signal(object)  # crear una para ese día

    def __init__(self):
        super().__init__()
        self._anio, self._mes = calendario.mes_en_curso()
        self._todas = []
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(10)
        arriba = QHBoxLayout()
        antes, despues_, hoy = QPushButton(objectName="redondo"), QPushButton(objectName="redondo"), QPushButton("Este mes")
        for boton, icono, paso, dicho in ((antes, "flecha_izq", -1, "Mes anterior"), (despues_, "flecha_der", 1, "Mes siguiente")):
            poner_icono(boton, icono)
            boton.setToolTip(dicho)
            boton.setAccessibleName(dicho)
            boton.clicked.connect(lambda _=False, p=paso: self._mover(p))
        hoy.clicked.connect(lambda: self.ir_al_mes(*calendario.mes_en_curso()))
        self._nombre = texto("", "seccion")
        self._nombre.setWordWrap(False)
        self._nombre.setMinimumWidth(ASPECTO.medida(170))
        self._nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for pieza in (antes, self._nombre, despues_, hoy):
            arriba.addWidget(pieza)
        arriba.addStretch()
        for nombre in ("Completa", "Incompleta", "Planificada", "Por confirmar"):
            arriba.addWidget(etiqueta(nombre, TONOS[nombre]), alignment=Qt.AlignmentFlag.AlignVCenter)
        columna.addLayout(arriba)
        self._cuadro = QGridLayout()
        self._cuadro.setSpacing(4)
        for n, dia in enumerate(DIAS):
            rotulo = QLabel(dia.capitalize(), objectName="ayuda")
            rotulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._cuadro.addWidget(rotulo, 0, n)
            self._cuadro.setColumnStretch(n, 1)
        columna.addLayout(self._cuadro)
        columna.addWidget(texto("Haga clic en una actividad para abrirla. Para planificar algo, haga doble clic en el día.", "ayuda"))
        self._dias: list[QFrame] = []

    # --- Qué se ve ---

    def poner(self, actividades: list) -> None:
        """Las de cualquier mes: aquí se eligen las del que está a la vista."""
        self._todas = actividades
        self._dibujar()

    def ir_al_mes(self, anio: int, mes: int) -> None:
        self._anio, self._mes = anio, mes
        self._dibujar()

    def _mover(self, paso: int) -> None:
        n = self._anio * 12 + self._mes - 1 + paso
        self.ir_al_mes(n // 12, n % 12 + 1)

    def del_dia(self, dia: date) -> list:
        return [a for a in self._todas if any(desde <= dia <= hasta for desde, hasta in a.dias)]

    def _dibujar(self) -> None:
        self._nombre.setText(f"{MESES[self._mes - 1].capitalize()} de {self._anio}")
        for uno in self._dias:
            uno.hide()
            uno.deleteLater()
        self._dias = []
        primero = date(self._anio, self._mes, 1)
        semanas = -(-(primero.weekday() + calendar.monthrange(self._anio, self._mes)[1]) // 7)
        dia = primero - timedelta(days=primero.weekday())
        for n in range(semanas * 7):
            uno = self._un_dia(dia)
            self._dias.append(uno)
            self._cuadro.addWidget(uno, n // 7 + 1, n % 7)
            dia += timedelta(days=1)

    def _un_dia(self, dia: date) -> QFrame:
        cuadro = _Dia()
        cuadro.doble.connect(lambda: self.planificar.emit(dia))
        cuadro.setToolTip(f"Doble clic para planificar algo el {dia:%d/%m/%Y}")
        cuadro.setProperty("fuera", dia.month != self._mes)
        cuadro.setProperty("hoy", dia == date.today())
        cuadro.setMinimumHeight(ASPECTO.medida(96))
        columna = QVBoxLayout(cuadro)
        columna.setContentsMargins(3, 2, 3, 3)
        columna.setSpacing(2)
        numero = QPushButton(str(dia.day), objectName="numeroDeDia")
        numero.setToolTip(f"Planificar algo para el {dia:%d/%m/%Y}")
        numero.clicked.connect(lambda: self.planificar.emit(dia))
        columna.addWidget(numero, alignment=Qt.AlignmentFlag.AlignLeft)
        suyas = self.del_dia(dia)
        a_la_vista = A_LA_VISTA if len(suyas) <= A_LA_VISTA else A_LA_VISTA - 1
        for a in suyas[:a_la_vista]:
            uno = _Evento(a)
            uno.clicked.connect(lambda _=False, i=a.id: self.elegida.emit(i))
            columna.addWidget(uno)
        if demas := suyas[a_la_vista:]:
            mas = QPushButton(f"y {len(demas)} más  ▾", objectName="evento")
            mas.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            mas.clicked.connect(lambda: self._ver_las_demas(mas, demas))
            columna.addWidget(mas)
        columna.addStretch()
        return cuadro

    def _ver_las_demas(self, boton: QPushButton, demas: list) -> None:
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for a in demas:
            menu.addAction(a.titulo.replace("&", "&&")).triggered.connect(lambda _=False, i=a.id: despues(lambda: self.elegida.emit(i)))
        abrir_bajo(boton, menu)

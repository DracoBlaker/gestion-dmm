"""El calendario de un mes con sus actividades, hechas y planificadas. Se usa en «Resumen» y en «Actividades»."""

import calendar
from datetime import date, timedelta

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from cmc.pantallas.controles import EnRenglones, abrir_bajo, despues, poner_visible
from cmc.pantallas.elegir_fechas import especiales_del_mes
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
    tocado = Signal(object)     # las teclas que se tenían presionadas
    arrastrado = Signal(object)  # el punto de la pantalla por donde va el ratón

    def __init__(self, dia: date):
        super().__init__(objectName="dia")
        self.dia = dia

    def mousePressEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            self.tocado.emit(evento.modifiers())

    def mouseMoveEvent(self, evento) -> None:
        if evento.buttons() & Qt.MouseButton.LeftButton:
            self.arrastrado.emit(evento.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            despues(lambda: self.doble.emit())  # la página puede cambiar y borrar este cuadro: primero termina el clic


def _tramo(uno: date, otro: date) -> set[date]:
    return {min(uno, otro) + timedelta(days=n) for n in range(abs((otro - uno).days) + 1)}


def _repintar(cuadro: QFrame, propiedad: str, valor: bool) -> None:
    if cuadro.property(propiedad) != valor:
        cuadro.setProperty(propiedad, valor)
        for pieza in (cuadro, *cuadro.findChildren(QLabel)):
            pieza.style().unpolish(pieza)
            pieza.style().polish(pieza)


class Calendario(QWidget):
    elegida = Signal(str)       # abrir esa actividad
    planificar = Signal(object, str)  # crear algo para esos días: la lista de fechas y su clase, de «reglas/actividades.py»
    dias_especiales = Signal()        # ver o cambiar los feriados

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
            rotulo = QPushButton(dia.capitalize(), objectName="diaDeLaSemana")
            rotulo.setToolTip(f"Elegir todos los {dia if n < 5 else dia + 's'} de este mes")
            rotulo.clicked.connect(lambda _=False, d=n: self._elegir_columna(d))
            self._cuadro.addWidget(rotulo, 0, n)
            self._cuadro.setColumnStretch(n, 1)
        columna.addLayout(self._cuadro)
        columna.addWidget(self._crear_barra())
        abajo = QHBoxLayout()
        abajo.addWidget(texto("Haga clic en una actividad para abrirla y doble clic en un día para planificar algo. Para elegir varios días, arrastre el ratón sobre "
                              "ellos o use Ctrl o Shift. En los feriados también se puede planificar.", "ayuda"), 1)
        especiales = QPushButton("Feriados y días especiales…", objectName="enlace")
        especiales.clicked.connect(self.dias_especiales)
        abajo.addWidget(especiales, alignment=Qt.AlignmentFlag.AlignTop)
        columna.addLayout(abajo)
        self._dias: list[_Dia] = []
        self.elegidos: set[date] = set()
        self._desde: date | None = None   # de dónde sale un tramo
        self._antes: set[date] = set()    # lo que ya estaba elegido cuando empezó

    # --- Elegir días ---

    def _crear_barra(self) -> QFrame:
        """Aparece con uno o más días elegidos."""
        self.barra = QFrame(objectName="destacado")
        dentro = EnRenglones()
        dentro.setContentsMargins(12, 8, 12, 8)
        self.barra.setLayout(dentro)
        self._cuantos = texto("", "seccion")
        self._cuantos.setWordWrap(False)
        self.actividad, self.proyecto, quitar = QPushButton("Planificar una actividad", objectName="principal"), QPushButton("Planificar un proyecto"), QPushButton("Quitar la selección", objectName="enlace")
        self.actividad.setToolTip("Una sola actividad que se hará en todas esas fechas")
        self.proyecto.setToolTip("Un proyecto por iniciar. Si los días van seguidos, se toman como un solo período")
        self.actividad.clicked.connect(lambda: self._planificar_elegidos("actividad"))
        self.proyecto.clicked.connect(lambda: self._planificar_elegidos("proyecto"))
        quitar.clicked.connect(lambda: self.elegir(set()))
        for pieza in (self._cuantos, self.actividad, self.proyecto, quitar):
            dentro.addWidget(pieza)
        self.barra.hide()
        return self.barra

    def _planificar_elegidos(self, clase: str) -> None:
        dias = sorted(self.elegidos)
        self.elegir(set())
        self.planificar.emit(dias, clase)

    def elegir(self, dias: set[date]) -> None:
        self.elegidos = set(dias)
        for cuadro in self._dias:
            _repintar(cuadro, "elegido", cuadro.dia in self.elegidos)
        cuantos = len(self.elegidos)
        self._cuantos.setText(f"1 día elegido: {min(self.elegidos):%d/%m/%Y}" if cuantos == 1 else f"{cuantos} días elegidos")
        self._cuantos.setToolTip(", ".join(f"{d:%d/%m/%Y}" for d in sorted(self.elegidos)))
        poner_visible(self.barra, bool(cuantos))

    def _al_tocar(self, dia: date, teclas) -> None:
        """Un clic elige ese día; con Ctrl se suma o se quita y con Shift se eligen todos hasta él."""
        if teclas & Qt.KeyboardModifier.ShiftModifier and self._desde:
            self.elegir(self._antes | _tramo(self._desde, dia))
        elif teclas & Qt.KeyboardModifier.ControlModifier:
            self._desde, self._antes = dia, self.elegidos ^ {dia}
            self.elegir(self._antes)
        else:
            solo = self.elegidos == {dia}
            self._desde, self._antes = dia, set()
            self.elegir(set() if solo else {dia})

    def _al_arrastrar(self, lugar) -> None:
        encima = next((c for c in self._dias if c.rect().contains(c.mapFromGlobal(lugar))), None)
        if encima and self._desde and (encima.dia != self._desde or self.elegidos):
            self.elegir(self._antes | _tramo(self._desde, encima.dia))

    def _elegir_columna(self, cual: int) -> None:
        suyos = set(calendario.clases_entre(cual, calendario.primer_dia(self._anio, self._mes), calendario.ultimo_dia(self._anio, self._mes)))
        self.elegir(self.elegidos - suyos if suyos <= self.elegidos else self.elegidos | suyos)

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
        self._especiales = especiales_del_mes(self._anio, self._mes)
        primero = date(self._anio, self._mes, 1)
        semanas = -(-(primero.weekday() + calendar.monthrange(self._anio, self._mes)[1]) // 7)
        dia = primero - timedelta(days=primero.weekday())
        for n in range(semanas * 7):
            uno = self._un_dia(dia)
            self._dias.append(uno)
            self._cuadro.addWidget(uno, n // 7 + 1, n % 7)
            dia += timedelta(days=1)

    def _un_dia(self, dia: date) -> QFrame:
        cuadro = _Dia(dia)
        cuadro.doble.connect(lambda: (self.elegir(set()), self.planificar.emit([dia], "actividad")))
        cuadro.tocado.connect(lambda teclas: self._al_tocar(dia, teclas))
        cuadro.arrastrado.connect(self._al_arrastrar)
        cuadro.setProperty("feriado", dia in self._especiales)
        cuadro.setProperty("elegido", dia in self.elegidos)
        cuadro.setToolTip(f"Doble clic para planificar algo el {dia:%d/%m/%Y}")
        cuadro.setProperty("fuera", dia.month != self._mes)
        cuadro.setProperty("hoy", dia == date.today())
        cuadro.setMinimumHeight(ASPECTO.medida(96))
        columna = QVBoxLayout(cuadro)
        columna.setContentsMargins(3, 2, 3, 3)
        columna.setSpacing(2)
        numero = QPushButton(str(dia.day), objectName="numeroDeDia")
        numero.setToolTip(f"Planificar algo para el {dia:%d/%m/%Y}")
        numero.clicked.connect(lambda: self.planificar.emit([dia], "actividad"))
        columna.addWidget(numero, alignment=Qt.AlignmentFlag.AlignLeft)
        if dia in self._especiales:
            nombre = QLabel(self._especiales[dia], objectName="nombreDelFeriado", wordWrap=True)
            nombre.setToolTip(f"{self._especiales[dia]}. También se puede planificar en este día")
            nombre.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            nombre.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            columna.addWidget(nombre)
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

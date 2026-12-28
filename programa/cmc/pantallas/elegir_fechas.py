"""Elegir fechas en un calendario: una, varias o un período. Los feriados se señalan, pero se pueden elegir."""

import calendar
from datetime import date, timedelta

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QMenu, QPushButton, QVBoxLayout, QWidget

from cmc.datos import feriados
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas.controles import Lista, despues, poner_visible
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.iconos import poner_icono
from cmc.pantallas.piezas import texto
from cmc.reglas import calendario, periodos
from cmc.reglas.calendario import DIAS, MESES


def especiales_del_mes(anio: int, mes: int) -> dict[date, str]:
    """Los de los días que se ven en el cuadro de ese mes, con las orillas de los meses vecinos."""
    if PREFERENCIAS.base is None:
        return {}
    margen = timedelta(days=7)
    return feriados.entre(PREFERENCIAS.base, calendario.primer_dia(anio, mes) - margen, calendario.ultimo_dia(anio, mes) + margen)


class CalendarioChico(QWidget):
    """Un mes con sus días como botones. Con «varias», cada clic pone o quita un día; con Shift se eligen todos los de en medio."""

    cambio = Signal()
    elegida = Signal(object)   # solo si se elige una

    def __init__(self, elegidas=(), varias: bool = True):
        super().__init__()
        self.varias, self.fechas = varias, set(elegidas)
        primera = min(self.fechas) if self.fechas else date.today()
        self._anio, self._mes, self._desde = primera.year, primera.month, None
        self._botones: dict[date, QPushButton] = {}
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(6)
        arriba = QHBoxLayout()
        self._nombre = texto("", "seccion")
        self._nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for icono, paso, dicho in (("flecha_izq", -1, "Mes anterior"), ("flecha_der", 1, "Mes siguiente")):
            boton = QPushButton(objectName="redondo", autoDefault=False)
            poner_icono(boton, icono)
            boton.setToolTip(dicho)
            boton.setAccessibleName(dicho)
            boton.clicked.connect(lambda _=False, p=paso: self.mover(p))
            arriba.addWidget(boton)
            if paso < 0:
                arriba.addWidget(self._nombre, 1)
        columna.addLayout(arriba)
        self._cuadro = QGridLayout()
        self._cuadro.setSpacing(2)
        for n, dia in enumerate(DIAS):
            titulo = QPushButton(dia[:3].capitalize(), objectName="diaDeLaSemana", autoDefault=False)
            titulo.setEnabled(varias)
            titulo.setToolTip(f"Elegir todos los {dia if n < 5 else dia + 's'} de este mes")
            titulo.clicked.connect(lambda _=False, d=n: self.elegir_dia_de_la_semana(d))
            self._cuadro.addWidget(titulo, 0, n)
        columna.addLayout(self._cuadro)
        self._feriados = texto("", "ayuda")
        columna.addWidget(self._feriados)
        self._dibujar()

    def mover(self, paso: int) -> None:
        n = self._anio * 12 + self._mes - 1 + paso
        self.ir_a(n // 12, n % 12 + 1)

    def ir_a(self, anio: int, mes: int) -> None:
        self._anio, self._mes = anio, mes
        self._dibujar()

    def poner(self, fechas) -> None:
        self.fechas = set(fechas)
        self._marcar()

    def _dibujar(self) -> None:
        self._nombre.setText(f"{MESES[self._mes - 1].capitalize()} de {self._anio}")
        for boton in self._botones.values():
            boton.hide()
            boton.deleteLater()
        self._botones = {}
        primero, especiales = date(self._anio, self._mes, 1), especiales_del_mes(self._anio, self._mes)
        semanas = -(-(primero.weekday() + calendar.monthrange(self._anio, self._mes)[1]) // 7)
        for n in range(semanas * 7):
            dia = primero + timedelta(days=n - primero.weekday())
            boton = QPushButton(str(dia.day), objectName="diaChico", checkable=True, autoDefault=False)
            boton.setProperty("fuera", dia.month != self._mes)
            boton.setProperty("hoy", dia == date.today())
            boton.setProperty("feriado", dia in especiales)
            boton.setToolTip(f"{DIAS[dia.weekday()].capitalize()} {dia:%d/%m/%Y}" + (f"\n{especiales[dia]}" if dia in especiales else ""))
            boton.setAccessibleName(boton.toolTip())
            boton.clicked.connect(lambda _=False, d=dia: self._al_tocar(d))
            self._cuadro.addWidget(boton, n // 7 + 1, n % 7)
            self._botones[dia] = boton
        del_mes = [f"{dia.day}, {nombre}" for dia, nombre in especiales.items() if dia.month == self._mes]
        self._feriados.setText(f"Feriados: {'; '.join(del_mes)}. Se pueden elegir igual." if del_mes else "")
        poner_visible(self._feriados, bool(del_mes))
        self._marcar()

    def _marcar(self) -> None:
        for dia, boton in self._botones.items():
            boton.setChecked(dia in self.fechas)

    def _al_tocar(self, dia: date) -> None:
        if not self.varias:
            self.fechas = {dia}
            self._marcar()
            self.elegida.emit(dia)
            return
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier and self._desde:
            self.elegir_tramo(self._desde, dia)
        else:
            self.fechas ^= {dia}
            self._desde = dia
            self._avisar()

    def elegir_tramo(self, uno: date, otro: date) -> None:
        self.fechas |= {min(uno, otro) + timedelta(days=n) for n in range(abs((otro - uno).days) + 1)}
        self._avisar()

    def elegir_dia_de_la_semana(self, cual: int) -> None:
        """Todos los de este mes o, si ya estaban, ninguno."""
        suyos = set(calendario.clases_entre(cual, calendario.primer_dia(self._anio, self._mes), calendario.ultimo_dia(self._anio, self._mes)))
        self.fechas = self.fechas - suyos if suyos <= self.fechas else self.fechas | suyos
        self._avisar()

    def _avisar(self) -> None:
        self._marcar()
        self.cambio.emit()


def desplegar_calendario(boton: QPushButton, actual: date | None, hacer) -> None:
    """Abre un calendario debajo del botón para elegir una fecha."""
    globo = QFrame(boton, Qt.WindowType.Popup, objectName="globo")
    globo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dentro = QVBoxLayout(globo)
    dentro.setContentsMargins(12, 10, 12, 10)
    chico = CalendarioChico([actual] if actual else [], varias=False)
    dentro.addWidget(chico)
    chico.elegida.connect(lambda dia: (globo.close(), despues(lambda: hacer(dia))))
    globo.adjustSize()
    pantalla = boton.screen().availableGeometry()
    lugar = boton.mapToGlobal(boton.rect().bottomLeft() + QPoint(0, 2))
    lugar.setX(max(pantalla.left(), min(lugar.x(), pantalla.right() - globo.width())))
    if lugar.y() + globo.height() > pantalla.bottom():
        lugar.setY(boton.mapToGlobal(QPoint(0, 0)).y() - globo.height() - 2)
    globo.move(lugar)
    globo.show()


def menu_de_periodos(boton: QPushButton, anio: int, hacer) -> QMenu:
    """Bimestres, trimestres… de un año. «hacer» recibe el período elegido."""
    menu = QMenu(boton)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    for tipo in periodos.TIPOS:
        todos = periodos.del_anio(tipo, anio)
        donde = menu.addMenu(tipo.capitalize()) if len(todos) > 1 else menu
        for nombre, uno in todos:
            donde.addAction(f"{nombre} de {anio}" if len(todos) == 1 else nombre).triggered.connect(lambda _=False, p=uno: despues(lambda: hacer(p)))
    return menu


class SelectorDePeriodo(QWidget):
    """Mes, bimestre, trimestre, cuatrimestre, semestre, año o dos fechas. Empieza en el mes en curso."""

    cambio = Signal()
    NOMBRES = {periodos.SEMANA: "Semana", periodos.FECHAS: "Entre dos fechas"} | {t: t.capitalize() for t in periodos.TIPOS}

    def __init__(self, tipos=(*periodos.TIPOS, periodos.FECHAS), tipo: str = "mes"):
        from cmc.pantallas.escritura import Fecha   # «escritura» usa este archivo para el botón del calendario

        super().__init__()
        self._armado = False
        hoy = date.today()
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(8)
        self.tipo = Lista([(self.NOMBRES[t], t) for t in tipos])
        self.tipo.setAccessibleName("Período")
        self.tipo.setCurrentIndex(tipos.index(tipo))
        self.cual, self.anio = Lista(), Lista([(str(a), a) for a in range(2025, hoy.year + 4)])
        self.anio.setCurrentIndex(self.anio.findData(hoy.year))
        este = periodos.del_mes(hoy.year, hoy.month)
        self.desde, self.hasta = Fecha(puede_ser_futura=True), Fecha(puede_ser_futura=True)
        self._desde, self._a, self._hasta = self.desde.con_ayuda(), texto("al"), self.hasta.con_ayuda()
        self._a.setWordWrap(False)
        self.dicho = texto("", "ayuda")
        self.dicho.setWordWrap(False)
        for pieza in (self.tipo, self.cual, self.anio, self._desde, self._a, self._hasta, self.dicho):
            fila.addWidget(pieza)
        fila.addStretch()
        self.cual.setSizeAdjustPolicy(Lista.SizeAdjustPolicy.AdjustToContents)   # «Febrero» y «Primer cuatrimestre» no miden lo mismo
        for campo, dia in ((self.desde, este.desde), (self.hasta, este.hasta)):
            campo.setMinimumWidth(ASPECTO.medida(130))
            campo.poner(dia)
        self._ultimo = este
        self.tipo.currentIndexChanged.connect(self._segun_tipo)
        for lista in (self.cual, self.anio):
            lista.currentIndexChanged.connect(self._al_cambiar)
        for campo in (self.desde, self.hasta):
            campo.textChanged.connect(self._al_cambiar)
        self._armado = True
        self._segun_tipo()

    def _segun_tipo(self) -> None:
        """Al cambiar de tipo se queda en la misma época: de marzo pasa al trimestre que tiene marzo."""
        tipo, antes, self._armado = self.tipo.currentData(), self._ultimo, False
        por_meses = tipo in periodos.TIPOS
        poner_visible(self.cual, por_meses and tipo != "año")
        poner_visible(self.anio, por_meses)
        poner_visible(self._desde, not por_meses)
        for pieza in (self._a, self._hasta):
            poner_visible(pieza, tipo == periodos.FECHAS)
        self.cual.clear()
        if por_meses:
            for nombre, _ in periodos.del_anio(tipo, 2027):
                self.cual.addItem(nombre)
            self.cual.setCurrentIndex(periodos.que_contiene(tipo, antes.desde))
            self.anio.setCurrentIndex(max(0, self.anio.findData(antes.desde.year)))
        elif tipo == periodos.SEMANA:
            self.desde.poner(date.today() if antes.tiene(date.today()) else antes.desde)
        else:
            self.desde.poner(antes.desde)
            self.hasta.poner(antes.hasta)
        self._armado = True
        self._al_cambiar()

    def _al_cambiar(self, *_) -> None:
        if not self._armado:
            return
        nuevo = self._leer()
        fechas = self.tipo.currentData() in (periodos.SEMANA, periodos.FECHAS)
        self.dicho.setText("" if not fechas else "Revise las fechas" if nuevo is None else nuevo.nombre if self.tipo.currentData() == periodos.SEMANA else "")
        poner_visible(self.dicho, bool(self.dicho.text()))
        if nuevo and nuevo != self._ultimo:
            self._ultimo = nuevo
            self.cambio.emit()

    def _leer(self) -> periodos.Periodo | None:
        tipo = self.tipo.currentData()
        if tipo in periodos.TIPOS:
            return periodos.del_anio(tipo, self.anio.currentData())[max(0, self.cual.currentIndex())][1]
        try:
            desde, hasta = self.desde.valor(), self.hasta.valor()
        except ValueError:
            return None
        if tipo == periodos.SEMANA:
            return periodos.semana_de(desde) if desde else None
        return periodos.Periodo(desde, hasta) if desde and hasta and desde <= hasta else None

    @property
    def periodo(self) -> periodos.Periodo:
        """El último que se entendió: mientras se escribe una fecha, no cambia."""
        return self._ultimo

    def es_valido(self) -> bool:
        return self._leer() is not None

    def poner(self, tipo: str, dia: date) -> None:
        """El de ese tipo que contiene ese día."""
        self._ultimo = periodos.Periodo(dia, dia)
        self.tipo.setCurrentIndex(self.tipo.findData(tipo))
        self._segun_tipo()

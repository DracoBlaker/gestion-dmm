"""Ventana de feriados y días especiales: cuáles se señalan en los calendarios. Ninguno impide trabajar ese día."""

from datetime import date

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton

from cmc.datos import feriados
from cmc.pantallas.controles import Lista, TablaMarcable, alto_de_tabla, con_menu, elegidas, llenar, poner_visible, tabla
from cmc.pantallas.escritura import Campo, Fecha
from cmc.pantallas.piezas import DialogoCorto, recordatorio, texto
from cmc.reglas import feriados as reglas
from cmc.reglas.calendario import DIAS
from cmc.tareas.ortografia import TEXTO


class DialogoFeriados(DialogoCorto):
    def __init__(self, padre, base):
        super().__init__(padre, "Feriados y días especiales", "Guardar", 680)
        self._base = base
        self.columna.addWidget(texto("Los días marcados se señalan en los calendarios, para tomarlos en cuenta. No impiden nada: en ellos también se pueden planificar "
                                     "actividades y registrar sesiones."))
        arriba = QHBoxLayout()
        arriba.addWidget(texto("Feriados nacionales", "seccion"), 1)
        hoy = date.today().year
        self.anio = Lista([(str(a), a) for a in range(hoy - 1, hoy + 4)])
        self.anio.setCurrentIndex(1)
        arriba.addWidget(self.anio)
        self.columna.addLayout(arriba)
        self.nacionales = TablaMarcable(["Feriado", "Fecha de ese año"], anchas=("Feriado",))
        self.nacionales.marcadas = set(reglas.NOMBRES) - feriados.ocultos(base)
        self.columna.addWidget(self.nacionales)
        self.columna.addWidget(texto("Son los del Código de Trabajo y los de los empleados públicos. Desmarque los que no apliquen en su oficina.", "ayuda"))
        self.columna.addWidget(texto("Días que agregó la oficina", "seccion"))
        self.columna.addWidget(texto("Por ejemplo, un acto municipal, un asueto local o un día de trabajo especial. Estos se guardan al agregarlos.", "ayuda"))
        self.propios = tabla(["Nombre", "Fecha", "Se repite"], anchas=("Nombre",))
        self.columna.addWidget(self.propios)
        self._recordatorio = recordatorio(self.propios, "«Editar» y «Quitar»")
        self.columna.addWidget(self._recordatorio)
        fila = QHBoxLayout()
        agregar, self._editar, self._quitar = (QPushButton(n, autoDefault=False) for n in ("Agregar día…", "Editar…", "Quitar"))
        for boton in (agregar, self._editar, self._quitar):
            fila.addWidget(boton)
        fila.addStretch()
        self.columna.addLayout(fila)
        agregar.clicked.connect(lambda: self.editar(None))
        self._editar.clicked.connect(lambda: self.editar(self._elegido()))
        self._quitar.clicked.connect(self._al_quitar)
        self.propios.cellDoubleClicked.connect(lambda *_: self.editar(self._elegido()))
        con_menu(self.propios, lambda _: [("Editar…", lambda: self.editar(self._elegido())), ("Quitar", self._al_quitar)])
        self.anio.currentIndexChanged.connect(self._mostrar_nacionales)
        self._mostrar_nacionales()
        self._mostrar_propios()

    def _mostrar_nacionales(self) -> None:
        lista = reglas.de(self.anio.currentData())
        self.nacionales.poner([f.clave for f in lista], ((f.nombre, f"{DIAS[f.dia.weekday()].capitalize()} {f.dia:%d/%m/%Y}") for f in lista))
        self.nacionales.setFixedHeight(alto_de_tabla(self.nacionales, 7))

    def _mostrar_propios(self) -> None:
        self._lista = feriados.propios(self._base)
        llenar(self.propios, ((d.nombre, f"{d.dia:%d/%m/%Y}" + (f" al {d.hasta:%d/%m/%Y}" if d.hasta != d.dia else ""), "Cada año" if d.cada_anio else "Solo esa vez")
                              for d in self._lista))
        self.propios.setFixedHeight(alto_de_tabla(self.propios, min(len(self._lista), 5)))
        for pieza in (self.propios, self._recordatorio, self._editar, self._quitar):
            poner_visible(pieza, bool(self._lista))
        if self._lista:
            self.propios.selectRow(0)
        if self.isVisible():
            self.ajustar_alto()

    def _elegido(self) -> feriados.DiaEspecial | None:
        filas = elegidas(self.propios)
        return self._lista[filas[0]] if filas and filas[0] < len(self._lista) else None

    def editar(self, dia: feriados.DiaEspecial | None) -> None:
        if DialogoDia(self, self._base, dia).exec():
            self._mostrar_propios()

    def _al_quitar(self) -> None:
        if dia := self._elegido():
            feriados.quitar(self._base, dia.id)
            self._mostrar_propios()

    def revisar(self) -> None:
        feriados.ocultar(self._base, set(reglas.NOMBRES) - self.nacionales.marcadas)

    def reject(self) -> None:
        """Lo que se agregó ya quedó guardado: al cancelar, el calendario se pone al día igual."""
        self.accept()


class DialogoDia(DialogoCorto):
    def __init__(self, padre, base, dia: feriados.DiaEspecial | None):
        super().__init__(padre, "Editar día" if dia else "Agregar día", "Guardar")
        self._base, self._dia = base, dia
        self.nombre = Campo(dia.nombre if dia else "", placeholderText="Por ejemplo: Aniversario del municipio", revisa=TEXTO)
        self.desde, self.hasta = Fecha(puede_ser_futura=True), Fecha(puede_ser_futura=True)
        self.cada_anio = QCheckBox("Se repite cada año en la misma fecha")
        if dia:
            self.desde.poner(dia.dia)
            self.hasta.poner(dia.hasta if dia.hasta != dia.dia else None)
            self.cada_anio.setChecked(dia.cada_anio)
        self.hasta.setPlaceholderText("Solo si dura varios días")
        self.formulario.addRow("Nombre", self.nombre)
        self.formulario.addRow("Fecha", self.desde.con_ayuda())
        self.formulario.addRow("Último día", self.hasta.con_ayuda())
        self.formulario.addRow("", self.cada_anio)

    def revisar(self) -> None:
        try:
            desde, hasta = self.desde.valor(), self.hasta.valor()
        except ValueError:
            raise ValueError("La fecha no es válida. Escriba el día, el mes y el año, por ejemplo 9/11/2027.") from None
        if not desde:
            raise ValueError("Escriba la fecha.")
        feriados.guardar(self._base, self._dia and self._dia.id, self.nombre.text(), desde, hasta, self.cada_anio.isChecked())

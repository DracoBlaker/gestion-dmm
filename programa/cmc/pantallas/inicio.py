"""Bienvenida: accesos rápidos a lo común y a los programas de este equipo."""

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton, QVBoxLayout

from cmc.datos import programas
from cmc.pantallas.piezas import Pagina, tarjeta, texto
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.tareas.respaldo import DIAS_SIN_EXTERNO, dias_sin_respaldo_externo


class PaginaInicio(Pagina):
    ir_a = Signal(str, str)      # sección o herramienta, y programa (vacío si es común)
    registrar = Signal()
    cambio = Signal()            # se eligió qué programas mostrar

    def __init__(self, base):
        super().__init__("Bienvenida", "Seleccione un proyecto o consulte el registro de personas.")
        self._base = base
        self._saludo = self.titulo
        self._aviso, interior = tarjeta()
        self._texto_aviso = texto("")
        ir_a_respaldos = QPushButton("Ir a «Respaldos»")
        ir_a_respaldos.clicked.connect(lambda: self.ir_a.emit("Respaldos", ""))
        interior.addWidget(self._texto_aviso)
        interior.addWidget(ir_a_respaldos, alignment=Qt.AlignmentFlag.AlignLeft)
        self.cuerpo.addWidget(self._aviso)

        self._elegir, self._opciones = tarjeta()
        self._elegir.setObjectName("destacado")
        self.cuerpo.addWidget(self._elegir)

        self._programas = QVBoxLayout()
        self._programas.setSpacing(16)
        self.cuerpo.addLayout(self._programas)

        marco, interior = tarjeta()
        interior.addWidget(texto("Otros proyectos", "seccion"))
        interior.addWidget(texto(
            "Cree un proyecto nuevo o muestre en este equipo uno que ya esté registrado.", "ayuda"))
        crear = QPushButton("Crear o elegir proyectos")
        self._otros = marco
        crear.clicked.connect(lambda: self.ir_a.emit("Programas", ""))
        interior.addWidget(crear, alignment=Qt.AlignmentFlag.AlignLeft)
        self.cuerpo.addWidget(marco)

        marco, interior = tarjeta()
        interior.addWidget(texto("Personas", "seccion"))
        interior.addWidget(texto("Registro común a todos los proyectos. Antes de agregar a una persona, compruebe que no esté registrada.", "ayuda"))
        fila = QHBoxLayout()
        buscar = QPushButton("Buscar personas")
        registrar = QPushButton("Registrar persona", objectName="principal")
        buscar.clicked.connect(lambda: self.ir_a.emit("Personas", ""))
        registrar.clicked.connect(self.registrar)
        fila.addWidget(registrar)
        fila.addWidget(buscar)
        fila.addStretch()
        interior.addLayout(fila)
        self.cuerpo.addWidget(marco)

    def al_mostrar(self) -> None:
        nombre = self._base.fila("SELECT nombre FROM responsable WHERE id = ?", (self._base.responsable_id,))
        self._saludo.setText(f"Hola, {nombre['nombre']}" if nombre else "Le damos la bienvenida")
        dias = dias_sin_respaldo_externo(self._base, datetime.now())
        self._aviso.setVisible(dias is None or dias >= DIAS_SIN_EXTERNO)
        self._texto_aviso.setText(
            "No se ha guardado ningún respaldo fuera de este equipo. Si el equipo se daña, los datos se perderían."
            if dias is None else f"El último respaldo fuera de este equipo se hizo hace {dias} días. Conviene guardar uno nuevo.")
        self._mostrar_programas()

    def _mostrar_programas(self) -> None:
        while self._programas.count():
            anterior = self._programas.takeAt(0).widget()
            anterior.hide()
            anterior.deleteLater()
        visibles = programas.de_este_equipo(self._base)
        self._mostrar_eleccion(not visibles)
        for programa in visibles:
            marco, interior = tarjeta()
            interior.addWidget(texto(programa.nombre, "seccion"))
            if programa.descripcion:
                interior.addWidget(texto(programa.descripcion, "ayuda"))
            fila = QHBoxLayout()
            for clave in programa.paginas:
                boton = QPushButton(HERRAMIENTAS[clave].nombre)
                boton.setToolTip(HERRAMIENTAS[clave].para_que)
                boton.clicked.connect(lambda _=False, c=clave, p=programa.id: self.ir_a.emit(c, p))
                fila.addWidget(boton)
            fila.addStretch()
            interior.addLayout(fila)
            self._programas.addWidget(marco)

    def _mostrar_eleccion(self, si: bool) -> None:
        """La primera vez, o con datos traídos de otro equipo, se elige qué programas ver aquí."""
        self._elegir.setVisible(si)
        self._otros.setVisible(not si)
        while self._opciones.count():
            anterior = self._opciones.takeAt(0).widget()
            anterior.hide()
            anterior.deleteLater()
        if not si:
            return
        self._opciones.addWidget(texto("Seleccione los proyectos que se usarán en este equipo", "seccion"))
        self._opciones.addWidget(texto("Un proyecto reúne los grupos, las planillas y los informes de un curso o de otro trabajo que se hace durante el año. "
                                       "Los que no marque se conservan y se pueden mostrar después en «Proyectos».", "ayuda"))
        self.casillas = {}
        for programa in programas.todos(self._base):
            casilla = QCheckBox(programa.nombre + (f". {programa.descripcion}" if programa.descripcion else ""))
            self.casillas[programa.id] = casilla
            self._opciones.addWidget(casilla)
        if self.casillas:
            mostrar = QPushButton("Mostrar los proyectos marcados", objectName="principal", enabled=False)
            for casilla in self.casillas.values():
                casilla.toggled.connect(lambda: mostrar.setEnabled(any(c.isChecked() for c in self.casillas.values())))
            mostrar.clicked.connect(self.mostrar_marcados)
            self._opciones.addWidget(mostrar, alignment=Qt.AlignmentFlag.AlignLeft)
        crear = QPushButton("Crear un proyecto nuevo")
        crear.clicked.connect(lambda: self.ir_a.emit("Programas", ""))
        self._opciones.addWidget(crear, alignment=Qt.AlignmentFlag.AlignLeft)

    def mostrar_marcados(self) -> None:
        for programa_id, casilla in self.casillas.items():
            if casilla.isChecked():
                programas.mostrar_en_este_equipo(self._base, programa_id, True)
        self.cambio.emit()
        self.al_mostrar()

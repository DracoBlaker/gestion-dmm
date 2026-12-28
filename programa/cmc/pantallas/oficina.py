"""Las oficinas en pantalla: organizar los proyectos la primera vez y la oficina de cada persona que usa el sistema."""

from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QPushButton

from cmc.datos import oficinas
from cmc.pantallas.controles import Lista, ListaEscribible
from cmc.pantallas.iconos import vestir
from cmc.pantallas.piezas import DialogoCorto, tarjeta, texto, vaciar
from cmc.tareas.ortografia import TEXTO

TODAS = "Todas las oficinas"


class Organizar:
    """La tarjeta de Inicio que propone una oficina para cada proyecto. Aparece hasta que alguien responde."""

    def __init__(self, base, al_terminar):
        self._base, self._al_terminar = base, al_terminar
        self.marco, self._interior = tarjeta()
        self.marco.setObjectName("destacado")
        self.listas: dict[str, ListaEscribible] = {}

    def mostrar(self) -> None:
        vaciar(self._interior)
        faltan = oficinas.por_organizar(self._base)
        self.marco.setVisible(bool(faltan))
        if not faltan:
            return
        self._interior.addWidget(texto("Indique de qué oficina es cada proyecto", "seccion"))
        self._interior.addWidget(texto(
            "El sistema ahora se organiza por oficinas. Se proponen los nombres del Plan Operativo Anual; puede elegir otro o escribirlo. "
            "Los grupos, las personas, las actividades y los documentos no cambian.", "ayuda"))
        formulario = QFormLayout()
        formulario.setHorizontalSpacing(16)
        formulario.setVerticalSpacing(8)
        self.listas = {}
        for programa_id, nombre, propuesta in faltan:
            lista = self.listas[programa_id] = ListaEscribible(oficinas.sugeridas(self._base), revisa=TEXTO)
            lista.setEditText(propuesta)
            lista.setMaximumWidth(460)
            formulario.addRow(nombre, lista)
        self._interior.addLayout(formulario)
        self._error = texto("Elija una oficina para cada proyecto.", "error")
        self._error.hide()
        self._interior.addWidget(self._error)
        fila = QHBoxLayout()
        guardar, dejar = QPushButton("Guardar las oficinas"), QPushButton("Dejar como están")
        dejar.setToolTip("Se pueden cambiar después, al editar cada proyecto")
        guardar.clicked.connect(self.guardar)
        dejar.clicked.connect(self.dejar)
        fila.addWidget(guardar)
        fila.addWidget(dejar)
        fila.addStretch()
        self._interior.addLayout(fila)
        vestir(self.marco)

    def guardar(self) -> None:
        elegidas = {i: " ".join(lista.currentText().split()) for i, lista in self.listas.items()}
        if not all(elegidas.values()):
            self._error.show()
            return
        oficinas.organizar(self._base, elegidas)
        self._al_terminar("Se guardaron las oficinas")

    def dejar(self) -> None:
        oficinas.dejar_como_estan(self._base)
        self._al_terminar("Los proyectos quedaron como estaban")


class DialogoOficinaDe(DialogoCorto):
    """En qué oficina trabaja una persona que usa el sistema."""

    def __init__(self, padre, base, responsable_id: str, nombre: str):
        super().__init__(padre, "Oficina de la persona", "Guardar")
        self._base, self._quien = base, responsable_id
        self.columna.addWidget(texto(f"Cuando {nombre} use el sistema, se mostrarán los proyectos, las actividades y los informes de su oficina. Siempre "
                                     "se puede elegir otra en el menú. Quien trabaja en la Dirección ve los de todas."))
        self.oficina = Lista([(TODAS, ""), *((n, n) for n in oficinas.sugeridas(base))])
        actual = oficinas.de_responsable(base, responsable_id)
        nombres = {o.id: o.nombre for o in oficinas.con_algo(base)}
        self.oficina.setCurrentIndex(max(0, self.oficina.findData(nombres.get(actual, ""))))
        self.formulario.addRow("Oficina", self.oficina)

    def revisar(self) -> None:
        oficinas.poner_a_responsable(self._base, self._quien, self.oficina.currentData())

"""Una sola ventana para crear: se elige qué se va a hacer y el sistema propone lo que hace falta."""

from PySide6.QtWidgets import QHBoxLayout, QWidget

from cmc.pantallas.controles import Opciones, poner_visible
from cmc.pantallas.piezas import DialogoCorto, texto
from cmc.pantallas.tipos import Tarjetitas
from cmc.reglas.actividades import TIPOS
from cmc.reglas.catalogos import MODELOS_AL_CREAR


class DialogoCrear(DialogoCorto):
    """Al aceptar, «tipo» tiene el de la actividad o «modelo» el del proyecto."""

    def __init__(self, padre, planificada: bool = False, con_proyectos: bool = True):
        super().__init__(padre, "Crear", "Continuar", 860)
        self.tipo, self.modelo = "", ""
        self.columna.addWidget(texto("Elija qué va a registrar. El sistema propone lo que suele hacer falta, y todo se puede agregar o quitar después."))
        self.estado = Opciones([("Ya se realizó", False), ("En planificación", True)])
        self.estado.poner(planificada)
        fila = QHBoxLayout()
        rotulo = texto("Estado")
        rotulo.setWordWrap(False)
        fila.addWidget(rotulo)
        fila.addWidget(self.estado, 1)
        self._de_estado = QWidget()
        self._de_estado.setLayout(fila)
        fila.setContentsMargins(0, 0, 0, 0)
        self.actividades = Tarjetitas({nombre: t.que for nombre, t in TIPOS.items()} | {"Otra actividad": "Cualquier otra. Se ven todas las partes"})
        self.proyectos = Tarjetitas({nombre: que for nombre, (que, _) in MODELOS_AL_CREAR.items()})
        for titulo, ayuda, piezas, se_ve in (
                ("Una actividad", "Algo concreto que se hace en una o varias fechas y se informa.", (self._de_estado, self.actividades), True),
                ("Un proyecto", "Reúne varias actividades o grupos con un mismo fin, durante semanas o meses.", (self.proyectos,), con_proyectos)):
            for pieza in (texto(titulo, "seccion"), texto(ayuda, "ayuda"), *piezas):
                self.columna.addWidget(pieza)
                if not se_ve:
                    poner_visible(pieza, False)
        self.actividades.elegida.connect(lambda _: self.proyectos.elegir(""))
        self.proyectos.elegida.connect(lambda _: self.actividades.elegir(""))
        for grupo in (self.actividades, self.proyectos):
            grupo.confirmada.connect(self.aceptar)

    def revisar(self) -> None:
        self.modelo = self.proyectos.valor()
        elegida = self.actividades.valor()
        if not elegida and not self.modelo:
            raise ValueError("Elija una de las opciones para continuar.")
        self.tipo = "" if elegida == "Otra actividad" else elegida

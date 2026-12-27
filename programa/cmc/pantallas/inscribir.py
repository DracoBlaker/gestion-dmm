"""Ventana para inscribir a una o varias personas en un grupo."""

from datetime import date

from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout

from cmc.datos import consultas, personas, programas
from cmc.pantallas.controles import FONDO_AVISO, FONDO_NO, TablaMarcable, boton_para_marcar, resaltar
from cmc.pantallas.ficha import DialogoFicha
from cmc.pantallas.filtros import BarraDeFiltros
from cmc.pantallas.piezas import texto
from cmc.reglas.calendario import edad
from cmc.reglas.requisitos import Edad, revisar_edad

MAXIMO = 300


class DialogoInscribir(QDialog):
    """Muestra a todas las personas. Quien ya está en el grupo se ve, pero no se puede marcar."""

    def __init__(self, padre, base, grupo: consultas.Grupo, anio: int):
        super().__init__(padre)
        self.setWindowTitle(f"Inscribir personas en el grupo {grupo.codigo}")
        self.resize(980, 700)
        self._base, self._grupo, self._anio = base, grupo, anio
        self._programa = programas.leer(base)
        columna = QVBoxLayout(self)
        columna.setSpacing(10)
        columna.addWidget(texto("Marque la casilla de las personas que se inscribirán. Para marcar a varias, arrastre el ratón sobre ellas o "
                                "use la tecla Shift."))
        if self._programa.parametros.requisitos:
            columna.addWidget(texto(f"Requisitos del proyecto: {self._programa.parametros.requisitos}", "aviso"))
        self.barra = BarraDeFiltros(base)
        columna.addWidget(self.barra)
        fila = QHBoxLayout()
        self.tabla = TablaMarcable(["Nombre", "Edad", "Situación", "Grupos actuales", "Municipio", "Teléfono"],
                                   anchas=("Nombre", "Situación"))
        self._cuantas = texto("", "ayuda")
        fila.addWidget(boton_para_marcar(self.tabla))
        fila.addWidget(self._cuantas, 1)
        columna.addLayout(fila)
        columna.addWidget(self.tabla, 1)
        botones = QHBoxLayout()
        self.inscribir = QPushButton(objectName="principal")
        self.registrar = QPushButton("Registrar persona…")
        self.registrar.setToolTip("Para quien todavía no está en el sistema. Al guardar su ficha, queda marcada aquí")
        self.registrar.clicked.connect(self._al_registrar)
        cancelar = QPushButton("Cancelar")
        botones.addWidget(self.inscribir)
        botones.addWidget(self.registrar)
        botones.addWidget(cancelar)
        botones.addStretch()
        columna.addLayout(botones)
        self.barra.cambio.connect(self.buscar)
        self.tabla.cambio.connect(self._contar)
        self.inscribir.clicked.connect(self.accept)
        cancelar.clicked.connect(self.reject)
        # Lo más común es buscar a quien se acaba de registrar.
        self.barra.orden.setCurrentIndex(self.barra.orden.findData("registradas"))
        self.buscar()

    @property
    def elegidas(self) -> list[str]:
        return sorted(self.tabla.marcadas)

    def _al_registrar(self) -> None:
        ventana = DialogoFicha(self, self._base, self._programa.parametros.ficha)
        if ventana.exec():
            self.barra.limpiar()  # para que se vea, aunque hubiera un filtro
            self.tabla.marcadas.add(ventana.persona_id)
            self.buscar()

    def buscar(self) -> None:
        halladas = self.barra.buscar()
        vistas, hoy = halladas[:MAXIMO], date.today()
        situaciones = [self._situacion(p) for p in vistas]
        self.tabla.marcadas -= {p.id for p, (_, bloqueada, _) in zip(vistas, situaciones) if bloqueada}
        self.tabla.poner([p.id for p in vistas], (
            (p.nombre, str(edad(p.nacimiento, hoy)) if p.nacimiento else "", situacion, p.grupos, p.municipio,
             p.telefonos[0] if p.telefonos else "") for p, (situacion, *_) in zip(vistas, situaciones)),
            {p.id for p, (_, bloqueada, _) in zip(vistas, situaciones) if bloqueada})
        for fila, (*_, color) in enumerate(situaciones):
            if color:
                resaltar(self.tabla, fila, color)
        self._halladas = len(halladas)
        self._contar()

    def _situacion(self, p: personas.PersonaEnLista) -> tuple[str, bool, str]:
        """Qué decir de la persona, si está bloqueada y con qué color se marca."""
        if any(grupo == self._grupo.id and sigue for _, grupo, sigue in p.pasos):
            return "Ya está inscrita en este grupo", True, ""
        caso, razon = Edad.BIEN, ""
        if self._programa.usa("edades"):
            caso, razon = revisar_edad(self._programa.parametros, p.nacimiento, self._anio)
        if caso == Edad.NO:
            return f"No se puede inscribir: {razon[0].lower()}{razon[1:]}", True, FONDO_NO
        en_otro = any(programa == self._programa.id and sigue for programa, _, sigue in p.pasos)
        razones = [r for r in (razon, "Ya está en otro grupo de este proyecto" if en_otro else "") if r]
        return ". ".join(razones), False, FONDO_AVISO if razon else ""

    def _contar(self) -> None:
        cuantas = len(self.tabla.marcadas)
        self.inscribir.setText(f"Inscribir a {cuantas} personas" if cuantas > 1 else "Inscribir a una persona" if cuantas
                               else "Inscribir")
        self.inscribir.setEnabled(cuantas > 0)
        vistas = (f"Se muestran {MAXIMO} de {self._halladas}: use el buscador o los filtros para ver a las demás"
                  if self._halladas > MAXIMO else "1 persona" if self._halladas == 1 else f"{self._halladas} personas")
        self._cuantas.setText(f"{vistas}. Marcadas: {cuantas}.")

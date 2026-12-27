"""La barra que lleva, uno por uno, a cada dato que falta completar."""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton

from cmc.datos import programas
from cmc.pantallas.piezas import texto
from cmc.tareas import mes as tareas


class Recorrido(QFrame):
    """Va arriba de la página. Cada paso abre el lugar exacto; «Guardar y seguir» lo guarda y pasa al siguiente."""

    def __init__(self, ventana):
        super().__init__(objectName="recorrido")
        self._ventana, self._de_que, self._pasos, self._van = ventana, None, [], 0
        fila = QHBoxLayout(self)
        fila.setContentsMargins(24, 8, 24, 8)
        self._sigue_el_mes = False   # ya no falta nada, y lo que sigue son los documentos
        self.dice = texto("")
        self.seguir, self.saltar, terminar = QPushButton("Guardar y seguir", objectName="principal"), QPushButton("Dejarlo para después"), QPushButton("Terminar")
        for boton, hacer in ((self.seguir, lambda: self._seguir(True)), (self.saltar, lambda: self._seguir(False)), (terminar, self.hide)):
            boton.clicked.connect(hacer)
        fila.addWidget(self.dice, 1)
        for boton in (self.seguir, self.saltar, terminar):
            fila.addWidget(boton)
        self.hide()

    def empezar(self, programa_id: str, anio: int, mes: int, del_mes: bool) -> None:
        """Con «del_mes», lo que falta para el informe de ese mes; sin él, las actividades de cualquier fecha."""
        self._de_que = (programa_id, anio, mes, del_mes)
        self._pasos, self._van, self._sigue_el_mes = self._lo_que_falta(), 0, False
        self.seguir.setText("Guardar y seguir")
        self.saltar.show()
        self._mostrar()

    def _lo_que_falta(self) -> list[tareas.Paso]:
        programa_id, *resto = self._de_que
        return tareas.por_completar(self._ventana._base, programas.leer(self._ventana._base, programa_id), *resto)

    def _seguir(self, guardando: bool) -> None:
        if self._sigue_el_mes:
            self.hide()
            programa_id, anio, mes, _ = self._de_que
            self._ventana.ir_a("Inicio")
            self._ventana.pagina("Inicio").continuar(programa_id, anio, mes)
            return
        if guardando and not self._ventana.guardar_lo_abierto():
            return
        self._van += 1
        falta = set(self._lo_que_falta())  # al completar un dato pudo quedar resuelto otro
        while self._van < len(self._pasos) and self._pasos[self._van] not in falta:
            self._van += 1
        self._mostrar()

    def _mostrar(self) -> None:
        if self._van >= len(self._pasos):
            quedan = len(self._lo_que_falta())
            if self._de_que[3]:  # del mes: lo siguiente es crear sus documentos
                self._sigue_el_mes = True
                self.dice.setText((f"<b>Quedan {quedan} datos por completar.</b> " if quedan else "<b>No queda nada por completar.</b> ")
                                  + "Lo que sigue es crear las planillas y el informe.")
                self.seguir.setText("Continuar con el mes")
                self.saltar.hide()
                self.show()
                return
            self.hide()
            pagina = self._ventana.paginas.currentWidget()
            pagina.hecho(f"Se terminó el recorrido. Quedan {quedan} por completar" if quedan else "No queda nada por completar")
            return
        paso = self._pasos[self._van]
        if not self._ventana.ir_a_un_dato(self._de_que[0], paso):
            self.hide()
            return
        self.dice.setText(f"<b>Falta por completar, {self._van + 1} de {len(self._pasos)}.</b> {paso.donde}: {paso.dato}")
        self.show()

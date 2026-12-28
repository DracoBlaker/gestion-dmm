"""El recorrido del mes, en tres pasos: completar lo que falta, crear las planillas y crear el informe."""

from PySide6.QtWidgets import QApplication, QCheckBox, QPushButton
from PySide6.QtCore import Qt

from cmc.datos import actividades, programas
from cmc.documentos.paquete import ErrorDePlantilla
from cmc.pantallas.controles import Opciones, TablaMarcable, alto_de_tabla, etiquetar
from cmc.pantallas.piezas import DialogoCorto, avisar, texto
from cmc.reglas import calendario
from cmc.reglas.calendario import MESES
from cmc.tareas import mes as tareas


class DialogoPreparar(DialogoCorto):
    def __init__(self, padre, base, programa: programas.Programa, anio: int, mes: int):
        super().__init__(padre, f"Continuar con {MESES[mes - 1]} de {anio}", "Crear los documentos", 640)
        self._base, self._programa, self._mes, self.resumen, self.completar = base, programa, (anio, mes), "", False
        estado = tareas.estado(base, programa, anio, mes)
        self._grupos = {g.id: g for g in estado.con_clases}
        self.columna.addWidget(texto(programa.nombre, "seccion"))
        self._pasos = 0
        self._paso("Completar lo que falta")
        self.informe = QCheckBox("Crear el informe mensual" + (" otra vez, como una versión nueva" if estado.informe_creado else ""))
        self.informe.setChecked(not estado.informe_creado and programa.usa("informe"))
        self._decir_lo_que_falta(anio, mes)
        self.tabla = TablaMarcable(["Grupo", "Horario", "Planilla"], anchas=("Horario",))
        etiquetar(self.tabla, "Planilla")
        self.juntas = Opciones([("Un archivo por grupo", False), ("Un solo documento con todas", True)])
        if programa.usa("planilla"):
            self._paso("Crear las planillas")
            if estado.con_clases:
                self.columna.addWidget(texto("Se crean las planillas de los grupos marcados. Los que ya la tienen aparecen sin marcar.", "ayuda"))
                sin = {g.id for g in estado.sin_planilla}
                self.tabla.marcadas = set(sin)
                self.tabla.poner(list(self._grupos), ((g.codigo, calendario.horario_del_grupo(g).capitalize(), "Sin crear" if g.id in sin else "Creada")
                                                      for g in estado.con_clases))
                self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(len(self._grupos), 7)))
                self.columna.addWidget(self.tabla)
                self.columna.addWidget(self.juntas)
            else:
                self.columna.addWidget(texto("Ningún grupo tiene sesiones en ese mes, así que no hay planillas por crear.", "ayuda"))
        if programa.usa("informe"):
            self._paso("Crear el informe")
            self.columna.addWidget(self.informe)

    def _paso(self, nombre: str) -> None:
        self._pasos += 1
        self.columna.addWidget(texto(f"{self._pasos}. {nombre}", "seccion"))

    def _decir_lo_que_falta(self, anio: int, mes: int) -> None:
        with programas.usando(self._base, self._programa.id):
            try:
                vacios = tareas.vacios_del_informe(self._base, anio, mes) if self._programa.usa("informe") else []
            except ErrorDePlantilla as error:
                self.columna.addWidget(texto(str(error), "error"))
                self.informe.setChecked(False)
                self.informe.setEnabled(False)
                return
            incompletas = [d.actividad.titulo for d in actividades.del_mes(self._base, self._programa.id, anio, mes) if d.faltan
                           ] if self._programa.usa("actividades") else []
        faltas = ([f"Datos del informe sin escribir: {len(vacios)}. Quedarán entre corchetes en el Word, para completarlos ahí o en «Informe mensual»."]
                  if vacios else []) + ([f"Actividades de este mes incompletas: {', '.join(incompletas)}."] if incompletas else [])
        if faltas:
            self.columna.addWidget(texto("\n".join(f"•  {f}" for f in faltas), "aviso"))
            uno_por_uno = QPushButton("Completar uno por uno", autoDefault=False)
            uno_por_uno.setToolTip("Cierra esta ventana y lleva directamente a cada dato que falta")
            uno_por_uno.clicked.connect(self._completar)
            self.columna.addWidget(uno_por_uno, alignment=Qt.AlignmentFlag.AlignLeft)
        else:
            self.columna.addWidget(texto("No falta nada de este mes.", "ayuda"))

    def _completar(self) -> None:
        self.completar = True
        self.reject()

    def revisar(self) -> None:
        grupos = [g for i, g in self._grupos.items() if i in self.tabla.marcadas]
        if not grupos and not self.informe.isChecked():
            raise ValueError("Marque al menos un grupo o el informe.")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            with programas.usando(self._base, self._programa.id):
                creadas, fallas = tareas.crear_planillas(self._base, grupos, *self._mes, self.juntas.valor())
                hechas = [f"{len(creadas)} {'archivo de planillas' if len(creadas) == 1 else 'archivos de planillas'}"] if creadas else []
                if self.informe.isChecked():
                    try:
                        tareas.crear_informe(self._base, *self._mes)
                        hechas.append("el informe")
                    except (ValueError, ErrorDePlantilla, OSError) as error:
                        fallas.append(f"•  Informe mensual: {error}")
        finally:
            QApplication.restoreOverrideCursor()
        if fallas:
            avisar(self, "Continuar con el mes", "No se pudo crear lo siguiente:", "\n".join(fallas))
        self.resumen = f"Se creó: {' y '.join(hechas)}" if hechas else ""

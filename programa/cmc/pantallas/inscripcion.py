"""Ventana para imprimir la planilla de inscripción de una o varias personas."""

from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QPushButton, QVBoxLayout

from cmc.datos import consultas
from cmc.documentos.paquete import ErrorDePlantilla
from cmc.pantallas.controles import Lista, llenar, tabla
from cmc.pantallas.escritura import Fecha
from cmc.pantallas.imprimir import imprimir_pdf
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import ConversionPdf, abrir, avisar, texto
from cmc.reglas import calendario
from cmc.tareas import inscripcion


class DialogoInscripcion(QDialog):
    """Una planilla por persona, con lo que ya dice su ficha. Lo que falta sale en blanco."""

    def __init__(self, padre, base, ids: list[str], grupo: consultas.Grupo | None = None):
        super().__init__(padre)
        self.setWindowTitle("Planilla de inscripción")
        self.resize(760, 560)
        self._base, self._ids, self._conversion = base, ids, None
        columna = QVBoxLayout(self)
        columna.setSpacing(10)
        columna.addWidget(texto("Una planilla por persona, con los datos de su ficha. Lo que falte sale en blanco, para escribirlo a mano."))
        formulario = QFormLayout()
        self.grupo = Lista([("El grupo actual de cada persona", None)])
        self._grupos = {g.id: g for g in consultas.grupos(base, grupo.anio if grupo else calendario.anio_de_trabajo())}
        for uno in self._grupos.values():
            self.grupo.addItem(f"{uno.codigo}: {calendario.horario_del_grupo(uno)}", uno.id)
        self.grupo.setCurrentIndex(max(0, self.grupo.findData(grupo.id if grupo else None)))
        self.fecha = Fecha()
        self.fecha.setText(f"{date.today():%d/%m/%Y}")
        formulario.addRow("Grupo o curso", self.grupo)
        formulario.addRow("Fecha", self.fecha.con_ayuda())
        columna.addLayout(formulario)
        self.lista = tabla(["Persona", "Curso", "Datos en blanco"], anchas=("Persona", "Curso"))
        columna.addWidget(self.lista, 1)
        self._estado = texto("", "ayuda")
        columna.addWidget(self._estado)
        fila = QHBoxLayout()
        self.imprimir, self.guardar = QPushButton("Imprimir…", objectName="principal"), QPushButton("Abrir en Word…")
        cancelar = QPushButton("Cancelar")
        for boton in (self.imprimir, self.guardar, cancelar):
            fila.addWidget(boton)
        fila.addStretch()
        columna.addLayout(fila)
        self.imprimir.clicked.connect(self._al_imprimir)
        self.guardar.clicked.connect(self._al_guardar)
        cancelar.clicked.connect(self.reject)
        self.grupo.currentIndexChanged.connect(self._mostrar)
        self._mostrar()

    def _mostrar(self, *_) -> None:
        filas = []
        for persona_id in self._ids:
            datos = inscripcion.datos_de(self._base, persona_id, self._grupos.get(self.grupo.currentData()))
            nombre = " ".join(filter(None, (datos[c] for c in ("nombre1", "nombre2", "nombre3", "apellido1", "apellido2"))))
            faltan = inscripcion.en_blanco(datos)
            filas.append((nombre, datos.get("curso", ""), str(faltan) if faltan else "Ninguno"))
        llenar(self.lista, filas)
        self._estado.setText("1 planilla." if len(filas) == 1 else f"{len(filas)} planillas.")

    def _crear(self, destino: Path) -> bool:
        try:
            dia = self.fecha.valor()
        except ValueError:
            avisar(self, "Planilla de inscripción", f"La fecha «{self.fecha.text()}» no es válida.", "Escríbala como 5/3/2027 o déjela vacía.")
            return False
        try:
            inscripcion.crear(self._base, self._ids, destino, self._grupos.get(self.grupo.currentData()), dia)
        except (ErrorDePlantilla, OSError) as error:
            avisar(self, "Planilla de inscripción", "No se pudo crear la planilla. Si está abierta en Word, ciérrela y repita la acción.", str(error))
            return False
        return True

    def _nombre(self) -> str:
        return f"Planilla de inscripción de {self.lista.item(0, 0).text()}" if len(self._ids) == 1 else f"Planillas de inscripción de {len(self._ids)} personas"

    def _al_guardar(self) -> None:
        destino = elegir_destino(self, self._nombre(), "docx", "Word (*.docx)")
        if destino and self._crear(destino):
            abrir(destino)
            self.accept()

    # --- Imprimir: pasa primero por PDF, en una carpeta que después se borra ---

    def _al_imprimir(self) -> None:
        self._temporal = TemporaryDirectory(ignore_cleanup_errors=True)
        origen = Path(self._temporal.name) / "inscripcion.docx"
        if not self._crear(origen):
            self._temporal.cleanup()
            return
        self._conversion = ConversionPdf(origen, origen.with_suffix(".pdf"), self)
        self._conversion.finished.connect(self._al_convertir)
        for boton in (self.imprimir, self.guardar):
            boton.setEnabled(False)
        self._estado.setText("Preparando las planillas…")
        self._conversion.start()

    def _al_convertir(self) -> None:
        conversion, self._conversion = self._conversion, None
        for boton in (self.imprimir, self.guardar):
            boton.setEnabled(True)
        self._mostrar()
        impreso = False
        if conversion.error:
            avisar(self, "No se pudo preparar la planilla", "Use «Abrir en Word» e imprímala desde ahí.", conversion.error)
        else:
            impreso = imprimir_pdf(self, self._nombre(), [conversion.destino])
        self._temporal.cleanup()
        if impreso:
            self.accept()

    def reject(self) -> None:
        if not self._conversion:  # mientras Office trabaja, la ventana espera
            super().reject()

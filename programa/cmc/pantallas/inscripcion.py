"""Ventana para ver e imprimir la ficha de inscripción de una o varias personas."""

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
from cmc.pantallas.piezas import ConversionPdf, abrir, avisar, confirmar, texto
from cmc.pantallas.vista import VistaPrevia
from cmc.reglas import calendario
from cmc.tareas import inscripcion


class DialogoInscripcion(QDialog):
    """Una ficha por persona, con lo que ya está registrado. Lo que falta sale en blanco."""

    def __init__(self, padre, base, ids: list[str], grupo: consultas.Grupo | None = None):
        super().__init__(padre)
        self.setWindowTitle("Imprimir ficha de inscripción" if len(ids) == 1 else "Imprimir fichas de inscripción")
        self.resize(780, 560)
        self._base, self._ids, self._conversion = base, ids, None
        columna = QVBoxLayout(self)
        columna.setSpacing(10)
        columna.addWidget(texto("Es la ficha del Ministerio de Educación, con los datos ya registrados de cada persona. Lo que falte sale en "
                                "blanco, para escribirlo a mano."))
        formulario = QFormLayout()
        self.grupo = Lista([("Los grupos en que está cada persona", None)])
        self._grupos = {g.id: g for g in consultas.grupos(base, grupo.anio if grupo else calendario.anio_de_trabajo())}
        for uno in self._grupos.values():
            self.grupo.addItem(f"{uno.codigo}: {calendario.horario_del_grupo(uno)}", uno.id)
        self.grupo.setCurrentIndex(max(0, self.grupo.findData(grupo.id if grupo else None)))
        self.fecha = Fecha()
        self.fecha.setText(f"{date.today():%d/%m/%Y}")
        formulario.addRow("Curso, día y horario de", self.grupo)
        formulario.addRow("Fecha", self.fecha.con_ayuda())
        columna.addLayout(formulario)
        self.lista = tabla(["Persona", "Curso", "Día", "Horario", "Datos en blanco"], anchas=("Persona", "Curso"))
        columna.addWidget(self.lista, 1)
        self._estado = texto("", "ayuda")
        columna.addWidget(self._estado)
        fila = QHBoxLayout()
        self.imprimir, self.previa = QPushButton("Imprimir…", objectName="principal"), QPushButton("Vista previa")
        self.guardar, cancelar = QPushButton("Editar en Word…"), QPushButton("Cancelar")
        self.guardar.setToolTip("Crea un archivo de Word con las fichas y lo abre")
        self._botones = (self.imprimir, self.previa, self.guardar)
        for boton in (*self._botones, cancelar):
            fila.addWidget(boton)
        fila.addStretch()
        columna.addLayout(fila)
        self.imprimir.clicked.connect(lambda: self._convertir(self._imprimir))
        self.previa.clicked.connect(lambda: self._convertir(self._ver))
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
            filas.append((nombre, datos["curso"], datos["dia"], datos["horario"], str(faltan) if faltan else "Ninguno"))
        llenar(self.lista, filas)
        self._estado.setText("1 ficha." if len(filas) == 1 else f"{len(filas)} fichas.")

    def _crear(self, destino: Path) -> bool:
        try:
            dia = self.fecha.valor()
        except ValueError:
            avisar(self, "Ficha de inscripción", f"La fecha «{self.fecha.text()}» no es válida.", "Escríbala como 5/3/2027 o déjela vacía.")
            return False
        try:
            inscripcion.crear(self._base, self._ids, destino, self._grupos.get(self.grupo.currentData()), dia)
        except (ErrorDePlantilla, OSError) as error:
            avisar(self, "Ficha de inscripción", "No se pudo crear el archivo. Si está abierto en Word, ciérrelo y repita la acción.", str(error))
            return False
        return True

    def _nombre(self) -> str:
        return f"Ficha de inscripción de {self.lista.item(0, 0).text()}" if len(self._ids) == 1 else f"Fichas de inscripción de {len(self._ids)} personas"

    def _al_guardar(self) -> None:
        """Lo que se cambia en Word se queda en ese archivo, así que conviene saberlo antes."""
        if not confirmar(self, "Editar en Word", "Para editarla se creará un archivo de Word. En el siguiente paso se elige dónde guardarlo.", "Crear el archivo",
                         "Los cambios que haga en Word no pasan a la ficha de la persona en este programa. Para corregir un dato aquí, edite su ficha."):
            return
        destino = elegir_destino(self, self._nombre(), "docx", "Word (*.docx)")
        if destino and self._crear(destino):
            abrir(destino)
            self.accept()

    # --- Ver e imprimir: pasan primero por PDF, en una carpeta que después se borra ---

    def _convertir(self, despues) -> None:
        self._temporal = TemporaryDirectory(ignore_cleanup_errors=True)
        origen = Path(self._temporal.name) / "inscripcion.docx"
        if not self._crear(origen):
            self._temporal.cleanup()
            return
        self._conversion = ConversionPdf(origen, origen.with_suffix(".pdf"), self)
        self._conversion.finished.connect(lambda: self._al_convertir(despues))
        for boton in self._botones:
            boton.setEnabled(False)
        self._estado.setText("Preparando las fichas…")
        self._conversion.start()

    def _al_convertir(self, despues) -> None:
        conversion, self._conversion = self._conversion, None
        for boton in self._botones:
            boton.setEnabled(True)
        self._mostrar()
        impreso = False
        if conversion.error:
            avisar(self, "No se pudo preparar la ficha", "Use «Editar en Word» e imprímala desde ahí.", conversion.error)
        else:
            impreso = despues(conversion.destino)
        self._temporal.cleanup()
        if impreso:
            self.accept()

    def _imprimir(self, archivo: Path) -> bool:
        return imprimir_pdf(self, self._nombre(), [archivo])

    def _ver(self, archivo: Path) -> bool:
        return bool(VistaPrevia(self, self._nombre(), archivo).exec())

    def reject(self) -> None:
        if not self._conversion:  # mientras Office trabaja, la ventana espera
            super().reject()

"""Programas: crear, elegir sus herramientas y editarlos. Cuáles se ven en este equipo se decide en «Ajustes»."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialogButtonBox, QFormLayout, QHBoxLayout, QPushButton, QScrollArea, QTabWidget, QVBoxLayout,
    QWidget,
)

from cmc.datos import etiquetas, informes, oficinas, programas
from cmc.pantallas.controles import Lista, ListaEscribible, Numero, Opciones, alto_de_tabla, con_menu, elegidas, llenar, tabla
from cmc.pantallas.escritura import Campo, Redaccion
from cmc.pantallas.enlazados import DialogoDocumentos
from cmc.pantallas.etiquetas import DialogoEtiquetar, Etiquetas
from cmc.pantallas.importar import DialogoImportar
from cmc.pantallas.ayudas import DATOS as EXPLICACION
from cmc.pantallas.piezas import Pagina, VentanaConDatos, con_explicacion, recordatorio, texto
from cmc.reglas.calendario import MESES, unir_en_frase
from cmc.reglas.catalogos import HERRAMIENTAS, MODELOS, MODELOS_AL_CREAR, con_lo_necesario, las_que_dependen
from cmc.reglas.requisitos import DATOS, Parametros, explicar_edades
from cmc.tareas.ortografia import NOMBRES, TEXTO

PERSONALIZADO = "Personalizado"


class PaginaProgramas(Pagina):
    cambio = Signal()       # la ventana vuelve a armar el menú
    ver_ocultos = Signal()  # se pide la parte de «Ajustes» donde se eligen

    def __init__(self, base):
        super().__init__(
            "Proyectos", "Los que se usan en este equipo. Aquí se crean y se editan.",
            base, "programas")
        self._base, self._programas = base, []
        self.boton_de_crear("Crear proyecto…", lambda _: self._abrir_dialogo(None))
        self._cambiar = QPushButton("Editar proyecto…")
        fila = QHBoxLayout()
        fila.addWidget(self._cambiar)
        self._documentos, self._etiquetas = QPushButton("Documentos…"), QPushButton("Etiquetas…")
        self._documentos.setToolTip("Los archivos de todo el proyecto, como su perfil o su convenio")
        self._documentos.clicked.connect(lambda: self.ver_documentos())
        self._etiquetas.clicked.connect(lambda: self._al_etiquetar())
        fila.addWidget(self._documentos)
        fila.addWidget(self._etiquetas)
        self._importar = QPushButton("Importar personas…")
        self._importar.setToolTip("Desde un Excel o escribiéndolas. También sus cursos, notas y graduaciones de años anteriores en este proyecto")
        self._importar.clicked.connect(self._al_importar)
        fila.addWidget(self._importar)
        fila.addStretch()
        self.tabla = tabla(["Proyecto", "Oficina", "Informe mensual", "Herramientas", "Etiquetas"],
                           anchas=("Proyecto", "Oficina", "Informe mensual", "Herramientas"))
        self.tabla.setWordWrap(True)
        self.cuerpo.addWidget(self.tabla)
        self.cuerpo.addWidget(recordatorio(self.tabla, "«Editar»"))
        self.cuerpo.addLayout(fila)
        self._ocultos = QPushButton(objectName="enlace")
        self._ocultos.clicked.connect(self.ver_ocultos)
        self.cuerpo.addWidget(self._ocultos, alignment=Qt.AlignmentFlag.AlignLeft)
        self._cambiar.clicked.connect(lambda: self._abrir_dialogo(self.elegido()))
        self.tabla.cellDoubleClicked.connect(lambda *_: self._abrir_dialogo(self.elegido()))
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [(self._cambiar.text(), lambda: self._abrir_dialogo(self.elegido()))])

    def cambiar(self, programa_id: str) -> None:
        """Abre las herramientas y los requisitos de ese programa."""
        self.tabla.selectRow(next(n for n, p in enumerate(self._programas) if p.id == programa_id))
        self._abrir_dialogo(self.elegido())

    def elegido(self) -> programas.Programa | None:
        filas = elegidas(self.tabla)
        return self._programas[filas[0]] if filas and filas[0] < len(self._programas) else None

    def al_mostrar(self) -> None:
        antes = self.elegido()
        todos = programas.todos(self._base)
        self._programas = [p for p in todos if p.en_este_equipo]
        ocultos = len(todos) - len(self._programas)
        self._ocultos.setText(f"Hay {ocultos} {'proyecto oculto' if ocultos == 1 else 'proyectos ocultos'} en este equipo. Elegir cuáles se ven"
                              if ocultos else "Elegir cuáles se ven en este equipo")
        suyos, puestas = {i.id: i.con_snip for i in informes.todos(self._base)}, etiquetas.puestas(self._base, "programa")
        llenar(self.tabla, ((p.nombre, p.oficina, suyos.get(p.informe_id, ""), ", ".join(HERRAMIENTAS[h].nombre for h in p.herramientas), ", ".join(puestas.get(p.id, ())))
                            for p in self._programas))
        self.tabla.setColumnHidden(4, not any(p.id in puestas for p in self._programas))
        self.tabla.resizeRowsToContents()
        altura = sum(self.tabla.rowHeight(f) for f in range(len(self._programas)))
        self.tabla.setFixedHeight(min(alto_de_tabla(self.tabla, 0) + max(altura, 40), 480))
        if self._programas:
            self.tabla.selectRow(next((n for n, p in enumerate(self._programas) if antes and p.id == antes.id), 0))
        self._segun_eleccion()

    def _segun_eleccion(self) -> None:
        elegido = self.elegido()
        for boton in (self._cambiar, self._documentos, self._etiquetas):
            boton.setEnabled(elegido is not None)
        self._importar.setEnabled(elegido is not None and elegido.usa("grupos"))

    def _al_importar(self) -> None:
        ventana = DialogoImportar(self, self._base, programa_id=self.elegido().id)
        if ventana.exec():
            self.cambio.emit()
            self.hecho(ventana.resumen)

    def ver_documentos(self) -> None:
        p = self.elegido()
        DialogoDocumentos(self, self._base, "programa", p.id, p.nombre).exec()

    def _al_etiquetar(self) -> None:
        p = self.elegido()
        if DialogoEtiquetar(self, self._base, "programa", [p.id], p.nombre).exec():
            self.al_mostrar()
            self.hecho("Se guardaron las etiquetas")

    def crear(self, modelo: str) -> None:
        """Desde la ventana «Crear», ya con el punto de partida elegido."""
        self._abrir_dialogo(None, MODELOS_AL_CREAR[modelo][1])

    def _abrir_dialogo(self, programa, modelo: str = "") -> None:
        ventana = DialogoPrograma(self, self._base, programa, modelo)
        if ventana.exec():
            self.al_mostrar()
            self.cambio.emit()
            self.hecho("Se guardó el proyecto" if programa else "Se creó el proyecto y ya aparece en el menú")


class DialogoPrograma(VentanaConDatos):
    def __init__(self, padre, base, programa: programas.Programa | None, modelo: str = ""):
        super().__init__(padre)
        self.setWindowTitle("Editar proyecto" if programa else "Crear proyecto")
        self.resize(720, 700)
        self._base, self._programa = base, programa
        columna = QVBoxLayout(self)
        columna.setSpacing(10)
        self.hojas = QTabWidget()
        self.hojas.addTab(self._crear_herramientas(programa), "Datos y herramientas")
        self.hojas.addTab(self._crear_requisitos(programa.parametros if programa else Parametros()),
                          "Requisitos y valores usuales")
        columna.addWidget(self.hojas, 1)
        self.error = texto("", "error")
        self.error.hide()
        columna.addWidget(self.error)
        botones = QDialogButtonBox()
        botones.addButton("Guardar proyecto" if programa else "Crear proyecto",
                          QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.guardar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)
        self._marcar(programa.herramientas if programa else MODELOS[modelo] if modelo else self.modelo.currentData())
        self._segun_requisitos()

    def aceptar(self) -> None:
        self.guardar()

    @staticmethod
    def _hoja() -> tuple[QScrollArea, QVBoxLayout]:
        hoja, interior = QScrollArea(), QWidget(objectName="interior")
        hoja.setWidgetResizable(True)
        hoja.setWidget(interior)
        columna = QVBoxLayout(interior)
        columna.setContentsMargins(16, 16, 16, 16)
        columna.setSpacing(8)
        return hoja, columna

    @staticmethod
    def _formulario(columna) -> QFormLayout:
        formulario = QFormLayout()
        formulario.setVerticalSpacing(10)
        formulario.setHorizontalSpacing(16)
        columna.addLayout(formulario)
        return formulario

    # --- Datos y herramientas ---

    def _crear_herramientas(self, programa) -> QScrollArea:
        hoja, columna = self._hoja()
        self.nombre = Campo(programa.nombre if programa else "", placeholderText="Por ejemplo: Curso de barbería", revisa=TEXTO)
        self.oficina = ListaEscribible(programas.oficinas(self._base), revisa=TEXTO)
        self.oficina.lineEdit().setPlaceholderText("Oficina o dependencia responsable")
        en_uso = oficinas.en_uso(self._base)
        self.oficina.setEditText(programa.oficina if programa else en_uso.nombre if en_uso else "")
        self.descripcion = Campo(programa.descripcion if programa else "", placeholderText="Opcional. Para qué se hace y qué reúne", revisa=TEXTO)
        self._informes = informes.todos(self._base)
        self.informe = Lista()
        self.informe.addItem("Uno propio, con el nombre del proyecto", None)
        for i in self._informes:
            self.informe.addItem(i.con_snip, i.id)
        self._eligio_informe = bool(programa and programa.informe_id)
        self.informe.setCurrentIndex(max(0, self.informe.findData(programa.informe_id if programa else None)))
        self.informe.activated.connect(lambda _: setattr(self, "_eligio_informe", True))
        self.oficina.editTextChanged.connect(self._proponer_informe)
        self.etiquetas = Etiquetas(self._base, "programa")
        self.etiquetas.poner(etiquetas.de(self._base, "programa", programa.id) if programa else ())
        formulario = self._formulario(columna)
        formulario.addRow("Nombre", self.nombre)
        formulario.addRow("Oficina", self.oficina)
        formulario.addRow("Descripción", self.descripcion)
        self._datos = formulario
        self._de_informe = con_explicacion(self.informe, EXPLICACION["informe_del_proyecto"])
        formulario.addRow("Informe mensual en el que va", self._de_informe)
        formulario.addRow("Etiquetas", self.etiquetas)
        self._proponer_informe()
        columna.addSpacing(8)
        columna.addWidget(texto("Herramientas", "seccion"))
        columna.addWidget(texto("Son las partes del sistema que usará este proyecto. Elija un tipo de proyecto o marque "
                                "las herramientas una por una. Puede cambiarlas después; quitar una no borra sus datos.", "ayuda"))
        self.modelo = Lista([(nombre, claves) for nombre, claves in MODELOS.items()])
        self.modelo.addItem(PERSONALIZADO, None)
        self._formulario(columna).addRow("Tipo de proyecto", self.modelo)
        self.herramientas = {}
        for clave, herramienta in HERRAMIENTAS.items():
            casilla = self.herramientas[clave] = QCheckBox(f"{herramienta.nombre}. {herramienta.para_que}.")
            fila = QHBoxLayout()
            fila.addSpacing(0 if herramienta.tiene_pagina else 26)  # las partes van debajo de la suya
            fila.addWidget(casilla, 1)
            columna.addLayout(fila)
            casilla.toggled.connect(lambda si, c=clave: self._al_marcar(c, si))
        self.nota = texto("", "aviso")
        columna.addWidget(self.nota)
        columna.addWidget(texto("En esta versión, todos los proyectos usan la misma plantilla de planilla y de informe.", "ayuda"))
        columna.addStretch()
        self.modelo.currentIndexChanged.connect(
            lambda: self.modelo.currentData() and self._marcar(self.modelo.currentData()))
        return hoja

    def _proponer_informe(self) -> None:
        """Uno nuevo va, si nadie dice otra cosa, en el informe que su oficina ya entrega."""
        if not self._eligio_informe:
            oficina = " ".join(self.oficina.currentText().split())
            suyo = next((i.id for i in self._informes if i.oficina == oficina), None)
            self.informe.setCurrentIndex(max(0, self.informe.findData(suyo)))

    def marcadas(self) -> tuple[str, ...]:
        return tuple(c for c, casilla in self.herramientas.items() if casilla.isChecked())

    def _marcar(self, claves, nota: str = "") -> None:
        """Pone las casillas y dice a qué tipo de programa corresponde esa combinación."""
        for clave, casilla in self.herramientas.items():
            casilla.blockSignals(True)
            casilla.setChecked(clave in claves)
            casilla.blockSignals(False)
        marcadas = self.marcadas()
        modelo = next((n for n, c in MODELOS.items() if con_lo_necesario(c) == marcadas), PERSONALIZADO)
        self.modelo.blockSignals(True)
        self.modelo.setCurrentIndex(self.modelo.findText(modelo))
        self.modelo.blockSignals(False)
        if not nota and "informe" in marcadas and "grupos" not in marcadas:
            nota = "Sin la herramienta «Grupos», el sistema no tiene a quién contar. En el informe, las cantidades de personas se escriben a mano."
        self._datos.setRowVisible(self._de_informe, "informe" in marcadas)
        self.nota.setText(nota)
        self.nota.setVisible(bool(nota))

    def _al_marcar(self, clave: str, si: bool) -> None:
        """Una parte que necesita otra la agrega sola, y al quitar la principal se quitan sus partes."""
        antes = set(self.marcadas())
        if si:
            despues = set(con_lo_necesario(antes))
            otras, verbo = despues - antes, "También se marcó"
        else:
            otras = antes & set(las_que_dependen(clave))
            despues, verbo = antes - otras, "También se quitó"
        nombres = [f"«{HERRAMIENTAS[h].nombre}»" for h in HERRAMIENTAS if h in otras]
        self._marcar(despues, f"{verbo} {unir_en_frase(nombres)}, porque «{HERRAMIENTAS[clave].nombre}» "
                              f"{'la necesita' if si else 'es su base'}." if nombres else "")
        self._segun_requisitos()

    # --- Requisitos ---

    def _crear_requisitos(self, p: Parametros) -> QScrollArea:
        hoja, columna = self._hoja()
        self._sin_grupos = texto("Los datos de esta pestaña se usan con la herramienta «Grupos», que no está marcada en este proyecto.", "aviso")
        columna.addWidget(self._sin_grupos)

        self.zona_edades = QWidget()
        interior = QVBoxLayout(self.zona_edades)
        interior.setContentsMargins(0, 0, 0, 0)
        interior.addWidget(texto("Edades que admite el proyecto", "seccion"))
        self.con_minima, self.minima = QCheckBox("Edad mínima"), Numero(1, 99, p.edad_minima or 18)
        self.con_maxima, self.maxima = QCheckBox("Edad máxima"), Numero(1, 120, p.edad_maxima or 60)
        self.con_minima.setChecked(p.edad_minima is not None)
        self.con_maxima.setChecked(p.edad_maxima is not None)
        meses = [(m.capitalize(), n) for n, m in enumerate(MESES, 1)]
        self.sin_aviso, self.limite = Lista(meses), Lista([*meses[1:], ("Ninguno: todo el año", 13)])
        self.sin_aviso.setCurrentIndex(p.mes_sin_aviso - 1)
        self.limite.setCurrentIndex(self.limite.findData(p.mes_limite))
        formulario = self._formulario(interior)
        formulario.addRow(self.con_minima, self.minima)
        formulario.addRow("Mes hasta el que se inscribe sin advertencia", con_explicacion(self.sin_aviso, EXPLICACION["margen_libre"]))
        formulario.addRow("Mes desde el que ya no se puede inscribir", con_explicacion(self.limite, EXPLICACION["margen_limite"]))
        formulario.addRow(self.con_maxima, self.maxima)
        self.explicacion = texto("", "ayuda")
        interior.addWidget(self.explicacion)
        interior.addSpacing(8)
        columna.addWidget(self.zona_edades)

        columna.addWidget(texto("Ficha de las personas", "seccion"))
        columna.addWidget(texto("La sencilla pide nombre, nacimiento, sexo, DPI, teléfono y municipio. La detallada agrega los demás documentos, "
                                "correo, dirección, origen y observaciones. En cada ficha se puede cambiar de una a otra sin perder datos.", "ayuda"))
        self.ficha = Opciones([("Sencilla", "sencilla"), ("Detallada", "detallada")])
        self.ficha.poner(p.ficha)
        columna.addWidget(self.ficha)
        self.curso_por_grado = QCheckBox("Indicar en la ficha qué curso corresponde (TAC, Inicial o Intermedio) según el grado que estudia")
        self.curso_por_grado.setChecked(p.curso_por_grado)
        columna.addWidget(self.curso_por_grado)
        columna.addSpacing(8)

        columna.addWidget(texto("Datos que debe tener la ficha", "seccion"))
        columna.addWidget(texto("A quien le falte alguno se le puede inscribir. En «Grupos», la columna «Por revisar» indica qué dato falta.", "ayuda"))
        self.datos = {}
        for clave, nombre in DATOS.items():
            self.datos[clave] = QCheckBox(nombre)
            self.datos[clave].setChecked(clave in p.datos)
            columna.addWidget(self.datos[clave])
        columna.addSpacing(8)

        columna.addWidget(texto("Valores que se proponen al crear un grupo", "seccion"))
        self.con_cupo, self.cupo = QCheckBox("Cupo máximo"), Numero(1, 500, p.cupo or 30)
        self.con_cupo.setChecked(p.cupo is not None)
        self.con_minimo, self.cupo_minimo = QCheckBox("Mínimo de personas para comenzar"), Numero(1, 500, p.cupo_minimo or 10)
        self.con_minimo.setChecked(p.cupo_minimo is not None)
        self.lugar = Campo(p.lugar, placeholderText="Lugar donde se imparten las clases", revisa=NOMBRES)
        formulario = self._formulario(columna)
        self._zona_cupo = con_explicacion(self.cupo, EXPLICACION["cupo"])
        self._zona_minimo = con_explicacion(self.cupo_minimo, EXPLICACION["minimo"])
        formulario.addRow(self.con_cupo, self._zona_cupo)
        formulario.addRow(self.con_minimo, self._zona_minimo)
        formulario.addRow("Lugar", self.lugar)
        columna.addSpacing(8)
        columna.addWidget(texto("Otros requisitos", "seccion"))
        columna.addWidget(texto("Condiciones que el sistema no puede comprobar, por ejemplo saber leer o haber aprobado "
                                "un curso anterior. Se muestran como recordatorio al inscribir.", "ayuda"))
        self.requisitos = Redaccion(self._base, 80)
        self.requisitos.setPlainText(p.requisitos)
        columna.addWidget(self.requisitos)
        columna.addStretch()
        for casilla in (self.con_minima, self.con_maxima, self.con_cupo, self.con_minimo):
            casilla.toggled.connect(self._segun_requisitos)
        for numero in (self.minima, self.maxima):
            numero.valueChanged.connect(self._segun_requisitos)
        for lista in (self.sin_aviso, self.limite):
            lista.currentIndexChanged.connect(self._segun_requisitos)
        return hoja

    def _segun_requisitos(self, *_) -> None:
        marcadas = self.marcadas()
        self._sin_grupos.setVisible("grupos" not in marcadas)
        self.zona_edades.setVisible("edades" in marcadas)
        for control in (self.minima, self.sin_aviso, self.limite):
            control.setEnabled(self.con_minima.isChecked())
        self.maxima.setEnabled(self.con_maxima.isChecked())
        self.cupo_minimo.setEnabled(self.con_minimo.isChecked())
        self.cupo.setEnabled(self.con_cupo.isChecked())
        for control in (self.con_cupo, self._zona_cupo, self.con_minimo, self._zona_minimo):
            control.setVisible("cupos" in marcadas)
        self.explicacion.setText(explicar_edades(self.parametros()))

    def parametros(self) -> Parametros:
        return Parametros(
            edad_minima=self.minima.value() if self.con_minima.isChecked() else None,
            edad_maxima=self.maxima.value() if self.con_maxima.isChecked() else None,
            mes_sin_aviso=self.sin_aviso.currentData(), mes_limite=self.limite.currentData(),
            datos=tuple(c for c, casilla in self.datos.items() if casilla.isChecked()),
            cupo=self.cupo.value() if self.con_cupo.isChecked() else None,
            cupo_minimo=self.cupo_minimo.value() if self.con_minimo.isChecked() else None,
            lugar=" ".join(self.lugar.text().split()), requisitos=self.requisitos.toPlainText().strip(), ficha=self.ficha.valor(),
            curso_por_grado=self.curso_por_grado.isChecked())

    # --- Guardar ---

    def guardar(self) -> None:
        marcadas, p = self.marcadas(), self.parametros()
        hoja = 0
        try:
            if not self.nombre.text().strip() or not self.oficina.currentText().strip():
                raise ValueError("Escriba el nombre del proyecto y la oficina a cargo.")
            if not marcadas:
                raise ValueError("Elija al menos una herramienta.")
            hoja = 1
            if p.edad_minima and p.mes_limite <= p.mes_sin_aviso:
                raise ValueError("El mes desde el que ya no se puede inscribir debe ser posterior al mes sin advertencia.")
            if p.edad_minima and p.edad_maxima and p.edad_maxima < p.edad_minima:
                raise ValueError("La edad máxima debe ser mayor que la mínima.")
            if p.cupo and p.cupo_minimo and p.cupo_minimo > p.cupo:
                raise ValueError("El mínimo de personas para comenzar no puede ser mayor que el cupo máximo.")
            hoja = 0
            with self._base.transaccion():
                nuevo = programas.guardar(self._base, self._programa and self._programa.id, self.nombre.text(), self.descripcion.text(),
                                          self.oficina.currentText(), marcadas, p, self.informe.currentData(), propio=self.informe.currentData() is None)
                etiquetas.poner(self._base, "programa", nuevo, self.etiquetas.valor())
        except ValueError as error:
            self.hojas.setCurrentIndex(hoja)
            self.error.setText(str(error))
            self.error.show()
            return
        self.accept()

"""Página para preparar el informe mensual.

Los campos no están escritos aquí: se leen de la plantilla de Word. Si la
plantilla cambia, esta página cambia sola.
"""

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from cmc import rutas
from cmc.datos import actividades, archivos, asistencia, consultas, informes, oficinas, programas
from cmc.documentos.informe import PUESTOS, campos_de
from cmc.documentos.imagenes import ver
from cmc.documentos.paquete import ErrorDePlantilla
from cmc.pantallas.adjuntar import FOTOS, HOJAS, TarjetaDeArchivos, Tira, explicar_fallas
from cmc.pantallas.controles import Lista, ListaEscribible, TablaMarcable, abrir_bajo, alto_de_tabla, despues, llenar, poner_visible, tabla
from cmc.pantallas.elegir_fechas import SelectorDePeriodo
from cmc.pantallas.escritura import Campo, Redaccion
from cmc.pantallas.iconos import poner_icono
from cmc.pantallas.piezas import (
    DialogoCorto, DocumentosDelMes, Pagina, SelectorDeMes, abrir, avisar, confirmar, llevar_a, momento_en_texto, preguntar, tarjeta, texto,
)
from cmc.pantallas.planilla import confirmar_otra_version
from cmc.reglas.actividades import DATOS
from cmc.reglas.calendario import MESES, unir_en_frase
from cmc.reglas.catalogos import FRASES_DEL_INFORME
from cmc.reglas.periodos import FECHAS, TIPOS, del_mes
from cmc.tareas import emitir, mes as tareas
from cmc.tareas.ortografia import TEXTO

TITULOS = {
    "calc": ("Lo calcula el sistema", "Son cantidades que se obtienen de los registros. No se escriben a mano."),
    "proyecto": ("Sobre el proyecto", "Se escribe una sola vez: el sistema lo repite en el informe de cada mes. Cámbielo aquí si cambia el proyecto."),
    "dato": ("Datos", "Nombres, fechas y horarios. El sistema propone los que ya tiene registrados y usted puede cambiarlos."),
    "narrativa": ("Redacción", "Textos del informe. Las palabras subrayadas en rojo pueden tener una falta de ortografía: con el botón derecho se ven las correcciones."),
}
NO_CONSTA = "No consta"
LARGOS = ("proyecto.objetivo", "proyecto.descripcion", "proyecto.clases")   # textos de varias líneas


class PaginaInforme(Pagina):
    cambio = Signal()   # cambió en qué informe van los proyectos

    def __init__(self, base):
        super().__init__("Informe mensual", "Datos y textos del informe de Word de cada mes.", base, "informe")
        # Con su propia vista: el informe que se muestra aquí no depende del proyecto que se use en el resto del panel.
        self._base = base = base.otra_vista()
        base.informe_id = consultas.informe_en_uso(base)   # se empieza por el del proyecto en uso
        self._programas: list[programas.Programa] = []
        self._informes: list[informes.Informe] = []
        self._mes = SelectorDeMes()
        self._elegir_informe()
        # Como en las demás pantallas: se crea arriba a la derecha o abajo, junto a los documentos ya creados.
        self.documentos = DocumentosDelMes(base, "informe", "Crear informe", lambda _: self._al_crear())
        self.documentos.crear_solo_arriba()
        self.cuerpo.addLayout(self.documentos.barra(self._mes))
        self._cargado, self._guardado = None, {}
        self._campos: dict[str, QWidget] = {}
        self._no_constan: dict[str, QCheckBox] = {}

        try:
            campos = campos_de(rutas.carpeta_de_plantillas() / "informe.docx")
        except ErrorDePlantilla as error:
            self.cuerpo.addWidget(texto(str(error)))
            self.cuerpo.addWidget(self.documentos)
            return
        self._boton_crear = self.boton_de_crear("Crear informe", lambda _: self._al_crear())
        self._traer = QPushButton()
        self._traer.setToolTip("Llena los datos y textos que estén vacíos. Lo que ya escribió no cambia")
        self._traer.clicked.connect(self.traer_anterior)
        poner_icono(self._traer, "copiar", "suave")
        self._de_periodo = QPushButton("Informe de otro período…")
        self._de_periodo.setToolTip("Reúne en un solo documento lo de varios meses: bimestre, trimestre, cuatrimestre, semestre, año o dos fechas")
        self._de_periodo.clicked.connect(self.crear_de_periodo)
        poner_icono(self._de_periodo, "calendario", "suave")
        fila = QHBoxLayout()
        for boton in (self._traer, self._de_periodo):
            fila.addWidget(boton)
        fila.addStretch()
        self.cuerpo.addLayout(fila)

        for clase, (titulo, ayuda) in TITULOS.items():
            marco, interior = tarjeta()
            interior.addWidget(texto(titulo, "seccion"))
            sobre = texto(ayuda, "ayuda")
            interior.addWidget(sobre)
            if clase == "calc":
                self._sobre_calculos = sobre
                self._sobre_conteo = texto("", "aviso")
                interior.addWidget(self._sobre_conteo)
            formulario = QFormLayout()
            formulario.setVerticalSpacing(12)
            formulario.setHorizontalSpacing(16)
            if clase != "calc":
                formulario.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            for campo in (c for c in campos if c.clase == clase):
                control = self._control(clase, campo.etiqueta)
                self._campos[campo.etiqueta] = control
                formulario.addRow(self._nombre(campo), control if clase == "calc" else self._con_ayudas(campo.etiqueta, control))
                if (puesto := campo.etiqueta.replace("dato.firma_", "puesto.")) in PUESTOS:
                    self._campos[puesto] = Campo(revisa=TEXTO, placeholderText="Como debe decir debajo de la firma")
                    formulario.addRow("Puesto que va debajo de ese nombre", self._campos[puesto])
            interior.addLayout(formulario)
            self.cuerpo.addWidget(marco)

        externos = sum(c.clase == "externo" for c in campos)
        self._agregar_actividades()
        self._agregar_imagenes()
        self.cuerpo.addWidget(texto(
            f"Los {externos} campos de otras oficinas (avance financiero y avance físico) "
            "quedan en blanco y resaltados en el documento de Word, para que cada oficina los complete.", "ayuda"))
        self.cuerpo.addWidget(self.documentos)
        limpiar = QPushButton("Borrar lo escrito en este mes…", objectName="peligro")
        limpiar.clicked.connect(self._limpiar)
        self.cuerpo.addWidget(limpiar, alignment=Qt.AlignmentFlag.AlignLeft)
        self._mes.cambio.connect(self._cambiar_mes)
        self._listo = True
        self._leer_informes()
        self._cada_poco = QTimer(self, interval=10000)  # por si se va la luz mientras se escribe
        self._cada_poco.timeout.connect(self._guardar_si_cambio)
        self._cada_poco.start()

    def al_mostrar(self) -> None:
        self._leer_informes()   # pudieron cambiar sus proyectos o sus actividades en otra pantalla

    def ponerse_al_dia(self) -> None:
        self._guardar_si_cambio()
        self._leer_informes()

    # --- Cuál informe ---

    def _elegir_informe(self) -> None:
        """El renglón de arriba: de qué SNIP es el informe, y los botones para editarlo o crear otro."""
        fila = QHBoxLayout()
        rotulo = texto("Informe", "seccion")
        rotulo.setWordWrap(False)
        self.cual = Lista()
        self.cual.setMaximumWidth(460)
        self.cual.currentIndexChanged.connect(lambda: self.cual.currentData() and self.elegir(self.cual.currentData()))
        self._editar, nuevo = QPushButton("Editar informe…"), QPushButton("Crear otro informe…")
        self._editar.setToolTip("Nombre, SNIP, oficina y proyectos que van en él")
        self._editar.clicked.connect(lambda: self._abrir_dialogo(self.en_uso()))
        nuevo.clicked.connect(lambda: self._abrir_dialogo(None))
        fila.addWidget(rotulo)
        fila.addWidget(self.cual, 1)
        fila.addWidget(self._editar)
        fila.addWidget(nuevo)
        fila.addStretch()
        self.cuerpo.addLayout(fila)
        self._sobre_informe = texto("", "ayuda")
        self.cuerpo.addWidget(self._sobre_informe)

    def en_uso(self) -> informes.Informe | None:
        return next((i for i in self._informes if i.id == self._base.informe_id), None)

    def _leer_informes(self) -> None:
        """Pone al día la lista de informes y lo que depende de sus proyectos."""
        if not getattr(self, "_listo", False):
            return
        self._informes = informes.a_la_vista(self._base)
        if self._base.informe_id and not self.en_uso() and (otro := informes.leer(self._base, self._base.informe_id)):
            self._informes.append(otro)   # se pidió uno de otra oficina
        self.cual.blockSignals(True)
        self.cual.clear()
        for i in self._informes:
            self.cual.addItem(i.con_snip, i.id)
        self.cual.blockSignals(False)
        if self.en_uso():
            self.cual.setCurrentIndex(self.cual.findData(self._base.informe_id))
            self._segun_informe()
        elif self._informes:
            self.elegir(self._informes[0].id)
        else:
            self._base.informe_id = self._cargado = None
            self._segun_informe()

    def elegir(self, informe_id: str) -> None:
        """Muestra ese informe. Lo escrito en el anterior se guarda."""
        if informe_id != self._base.informe_id or not self._cargado:
            self.guardar()
            self._base.informe_id, self._cargado = informe_id, None
        self._leer_informes()

    def ver_mes(self, anio: int, mes: int) -> None:
        self._mes.poner(anio, mes)

    def _segun_informe(self) -> None:
        """Muestra solo las partes que usan los proyectos de ese informe."""
        informe = self.en_uso()
        self._programas = informes.sus_programas(self._base) if informe else []
        for pieza in self._partes_del_informe():
            poner_visible(pieza, informe is not None)
        self._editar.setEnabled(informe is not None)
        nombres = unir_en_frase([p.nombre for p in self._programas])
        self._sobre_informe.setText(
            "Todavía no hay ningún informe. Cree uno con «Crear otro informe»: se necesita uno por cada SNIP." if not informe
            else ". ".join(filter(None, (informe.oficina, f"{'Proyectos' if len(self._programas) > 1 else 'Proyecto'}: {nombres}" if nombres
                                         else "Sin proyectos: lleva las actividades de la oficina"))) + ".")
        if not informe:
            return
        self._sobre_calculos.setText(TITULOS["calc"][1] if self._usa("grupos") else
                                     "Ningún proyecto de este informe usa la herramienta «Grupos». Las cantidades quedan entre corchetes en el documento, "
                                     "para escribirlas en Word.")
        for (parte, marco, titulo), dicho in zip(self._listas, ("Fotos de las sesiones de {}", "Planillas mensuales firmadas de los grupos de {}")):
            titulo.setText(dicho.format(nombres))
            poner_visible(marco, self._usa(parte))
        if self._cargado is None:
            self._cargar()
        else:
            self._ofrecer_anterior()
            self._mostrar_actividades()
            self._contar()   # pudo registrarse asistencia desde la última vez
            self.documentos.mostrar_mes(*self._cargado)

    def _partes_del_informe(self) -> list[QWidget]:
        """Todo lo que está debajo del renglón donde se elige el informe."""
        piezas = [self.cuerpo.itemAt(n) for n in range(self.cuerpo.count())]
        return [p.widget() for p in piezas if p.widget() and p.widget() not in (self._sobre_informe, *(m for _, m, _ in self._listas))] + [self._boton_crear]

    def _usa(self, herramienta: str) -> bool:
        return any(p.usa(herramienta) for p in self._programas)

    def nombre_completo(self) -> str:
        informe = self.en_uso()
        return f"{informe.nombre}: Informe mensual" if informe else "Informe mensual"

    def _abrir_dialogo(self, informe) -> None:
        ventana = DialogoInforme(self, self._base, informe)
        if not ventana.exec():
            return
        if ventana.quitado:
            self._base.informe_id = self._cargado = None
            self.hecho("Se quitó el informe", lambda: informes.reactivar(self._base, informe.id) or self.elegir(informe.id))
        else:
            self.elegir(ventana.informe_id)
            self.hecho("Se guardó el informe" if informe else "Se creó el informe")
        self._leer_informes()
        self.cambio.emit()

    @staticmethod
    def _nombre(campo) -> str:
        """Los tres nombres para firmar dicen lo mismo en la plantilla; se distinguen por su orden."""
        firmas = {
            "dato.firma_1": "Nombre del encargado de Educación",
            "dato.firma_2": "Nombre de la directora de la Oficina Municipal de la Mujer",
            "dato.firma_3": "Nombre del gerente municipal",
        }
        return firmas.get(campo.etiqueta, campo.descripcion)

    def _control(self, clase: str, etiqueta: str) -> QWidget:
        if clase == "calc":
            return QLabel()
        if clase == "narrativa" or etiqueta in LARGOS:
            return Redaccion(self._base)
        return Campo(revisa=TEXTO)

    # --- Textos frecuentes y datos que no constan ---

    def _con_ayudas(self, etiqueta: str, control: QWidget) -> QWidget:
        """El campo con su menú de textos ya usados y, si queda vacío al crear el informe, la casilla «No consta»."""
        marco = QWidget()
        columna = QVBoxLayout(marco)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(4)
        columna.addWidget(control)
        fila = QHBoxLayout()
        frecuentes = QPushButton("Textos frecuentes  ▾", objectName="enlace")
        frecuentes.setToolTip("Elegir un texto ya usado en otro mes, uno guardado o uno de los más comunes")
        frecuentes.clicked.connect(lambda: abrir_bajo(frecuentes, self.menu_de_textos(etiqueta, frecuentes)))
        casilla = self._no_constan[etiqueta] = QCheckBox("Falta este dato. Marque aquí si no consta")
        casilla.toggled.connect(lambda si: self._poner_en(etiqueta, NO_CONSTA if si else ""))
        fila.addWidget(frecuentes)
        fila.addWidget(casilla)
        fila.addStretch()
        columna.addLayout(fila)
        casilla.hide()
        control.textChanged.connect(lambda *_: self._segun_escrito(etiqueta))
        return marco

    def _escrito_en(self, etiqueta: str) -> str:
        control = self._campos[etiqueta]
        return (control.toPlainText() if isinstance(control, QPlainTextEdit) else control.text()).strip()

    def _poner_en(self, etiqueta: str, contenido: str) -> None:
        control = self._campos[etiqueta]
        control.setPlainText(contenido) if isinstance(control, QPlainTextEdit) else control.setText(contenido)

    def _segun_escrito(self, etiqueta: str) -> None:
        """Al escribir el dato, la casilla «No consta» deja de hacer falta."""
        casilla, escrito = self._no_constan[etiqueta], self._escrito_en(etiqueta)
        casilla.blockSignals(True)
        casilla.setChecked(escrito == NO_CONSTA)
        casilla.blockSignals(False)
        if escrito and escrito != NO_CONSTA:
            casilla.hide()

    def vacios(self) -> list[str]:
        return [e for e in self._no_constan if not self._escrito_en(e)]

    def ir_a_dato(self, anio: int, mes: int, etiqueta: str) -> None:
        """Lleva la pantalla a ese dato de ese mes."""
        self._mes.poner(anio, mes)
        self._no_constan[etiqueta].show()
        llevar_a(self._campos[etiqueta], self._campos[etiqueta])

    def _senalar_vacios(self) -> None:
        """Muestra la casilla junto a cada dato que falta y lleva la pantalla al primero."""
        vacios = self.vacios()
        for etiqueta in vacios:
            self._no_constan[etiqueta].show()
        llevar_a(self._campos[vacios[0]], self._campos[vacios[0]])

    def menu_de_textos(self, etiqueta: str, padre: QWidget) -> QMenu:
        guardados = consultas.textos_frecuentes(self._base, etiqueta)
        usados = [t for t in consultas.textos_de_otros_meses(self._base, etiqueta, *self._cargado) if t not in guardados and t != NO_CONSTA]
        comunes = [t for t in FRASES_DEL_INFORME.get(etiqueta, ()) if t not in guardados and t not in usados]
        escrito = self._escrito_en(etiqueta)
        menu = QMenu(padre)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        def agregar(donde, contenido, hacer):
            corto = " ".join(contenido.split())
            accion = donde.addAction((corto if len(corto) <= 90 else corto[:87] + "…").replace("&", "&&"))
            accion.triggered.connect(lambda _=False: despues(hacer))

        for titulo, lista in (("Guardados", guardados), ("Escritos en otros meses", usados), ("Comunes", comunes)):
            if lista:
                menu.addSeparator()
                menu.addAction(titulo).setEnabled(False)
            for contenido in lista:
                agregar(menu, contenido, lambda c=contenido: self.usar_texto(etiqueta, c))
        if menu.actions():
            menu.addSeparator()
        guardar = menu.addAction("Guardar lo escrito como texto frecuente")
        guardar.setEnabled(bool(escrito) and escrito not in guardados and escrito != NO_CONSTA)
        guardar.triggered.connect(lambda: consultas.guardar_textos_frecuentes(self._base, etiqueta, [*guardados, escrito]))
        if guardados:
            quitar = menu.addMenu("Quitar de los guardados")
            for contenido in guardados:
                agregar(quitar, contenido, lambda c=contenido: consultas.guardar_textos_frecuentes(
                    self._base, etiqueta, [g for g in guardados if g != c]))
        return menu

    def usar_texto(self, etiqueta: str, contenido: str) -> None:
        """En la redacción se agrega a lo que ya hay, para combinar varios; en un dato corto lo sustituye."""
        control, escrito = self._campos[etiqueta], self._escrito_en(etiqueta)
        seguir = isinstance(control, QPlainTextEdit) and escrito and escrito != NO_CONSTA
        self._poner_en(etiqueta, f"{escrito}\n{contenido}" if seguir else contenido)

    # --- Actividades del mes ---

    def _agregar_actividades(self) -> None:
        self._fuera: set[str] = set()
        marco, interior = tarjeta()
        interior.addWidget(texto("Actividades del mes", "seccion"))
        self._sobre_actividades = texto("", "ayuda")
        interior.addWidget(self._sobre_actividades)
        self._actividades = TablaMarcable(["Fecha", "Actividad", "Personas", "Fotos", "Planillas", "Por completar"], anchas=("Actividad", "Por completar"))
        self._actividades.cambio.connect(self._al_marcar_actividad)
        interior.addWidget(self._actividades)
        self.cuerpo.addWidget(marco)

    def _mostrar_actividades(self) -> None:
        halladas = actividades.del_informe(self._base, self._base.informe_id, del_mes(*self._cargado))
        claves = [d.actividad.codigo for d in halladas]
        self._actividades.marcadas = set(claves) - self._fuera
        self._actividades.poner(claves, (
            (_cuando(d.fechas[0], *self._cargado), d.actividad.titulo, "" if d.personas is None else str(d.personas), str(len(d.fotos) or ""), str(len(d.firmadas) or ""),
             ", ".join(DATOS[c] for c in d.faltan).capitalize()) for d in halladas))
        self._actividades.setFixedHeight(alto_de_tabla(self._actividades, min(len(halladas), 8)))
        self._actividades.setVisible(bool(halladas))
        self._sobre_actividades.setText(
            "El informe incluye las marcadas, con sus datos, todas sus fotos y sus planillas firmadas. Todo eso es de cada actividad: se agrega "
            "y se quita en la pantalla «Actividades»." if halladas
            else "No hay actividades registradas en este mes. Se registran en la pantalla «Actividades».")

    def _al_marcar_actividad(self) -> None:
        # Se anota lo que se quita: así, una actividad que se registre después entra sola.
        vistas = {d.actividad.codigo for d in actividades.del_informe(self._base, self._base.informe_id, del_mes(*self._cargado))}
        self._fuera = vistas - self._actividades.marcadas

    # --- Fotos y planillas escaneadas ---

    def _agregar_imagenes(self) -> None:
        self._listas: list[tuple] = []   # herramienta, tarjeta y título de cada una
        self._fotos = self._lista("Fotos de las sesiones", "las fotos", "foto",
                                  "En el informe, las sesiones del mes son la actividad propia del proyecto, y aquí van sus fotos. Las de un taller, una jornada u otra "
                                  "actividad se agregan dentro de ella, en la pantalla «Actividades», y entran solas. "
                                  "Si no agrega ninguna, el informe no lleva recuadros vacíos.")
        self._planillas = self._lista("Planillas mensuales firmadas de los grupos", "las planillas, en imagen o PDF", "planilla",
                                      "Son las que se crean en «Planilla mensual», ya firmadas. Las planillas firmadas de una actividad se adjuntan dentro de "
                                      "esa actividad, en «Planillas firmadas y escaneadas».")

    def _lista(self, titulo: str, que: str, clase: str, ayuda: str) -> Tira:
        # Primero se coloca en la página: mostrarla suelta la abriría como otra ventana.
        marco = TarjetaDeArchivos(que)
        self.cuerpo.addWidget(marco)
        rotulo = texto(titulo, "seccion")
        # Si ningún proyecto usa esa parte, no se ve; lo que ya tenía se conserva.
        self._listas.append(("fotos" if clase == "foto" else "firmadas", marco, rotulo))
        marco.interior.addWidget(rotulo)
        marco.interior.addWidget(texto(f"{ayuda} Para cambiar el orden, arrastre cada una a su lugar.", "ayuda"))
        marco.interior.addWidget(marco.zona)
        lista = Tira()
        lista.imagenes = {}  # huella: imagen, en el orden en que irán
        marco.interior.addWidget(lista)
        fila = QHBoxLayout()
        agregar, quitar = QPushButton("Agregar…"), QPushButton("Quitar")
        for boton in (agregar, marco.boton_pegar, quitar):
            fila.addWidget(boton)
        fila.addStretch()
        marco.interior.addLayout(fila)

        def al_agregar():
            elegidos, _ = QFileDialog.getOpenFileNames(self, titulo, "", FOTOS if clase == "foto" else HOJAS)
            self.agregar_imagenes(lista, clase, [Path(e) for e in elegidos])

        def al_ordenar(huellas):
            lista.imagenes = {h: lista.imagenes[h] for h in huellas}
            self._guardar_lista(lista, clase)

        agregar.clicked.connect(al_agregar)
        marco.zona.buscar.connect(al_agregar)
        marco.soltadas.connect(lambda rutas: self.agregar_imagenes(lista, clase, rutas))
        lista.ordenadas.connect(al_ordenar)
        quitar.clicked.connect(lambda: al_ordenar([h for h in lista.imagenes if h not in lista.elegidas]))
        lista.itemSelectionChanged.connect(lambda: quitar.setEnabled(bool(lista.elegidas)))
        lista.itemDoubleClicked.connect(lambda e: abrir(archivos.ubicacion(lista.imagenes[e.data(Qt.ItemDataRole.UserRole)])))
        quitar.setEnabled(False)
        return lista

    def agregar_imagenes(self, lista: Tira, clase: str, elegidas: list[Path]) -> None:
        """Copia las imágenes al sistema y las deja anotadas en el mes, sin esperar a «Crear informe»."""
        fallas = []
        for original in elegidas:
            try:
                if (clase == "foto" and original.suffix.lower() == ".pdf") or ver(original, 60).isNull():
                    raise OSError
                imagen = archivos.agregar(self._base, original)
                lista.imagenes.setdefault(imagen.huella, imagen)
            except OSError:
                fallas.append(original.name)
        self._guardar_lista(lista, clase)
        if fallas:
            explicar_fallas(self, fallas)

    @staticmethod
    def _imagenes(lista: Tira) -> list:
        return list(lista.imagenes.values())

    @staticmethod
    def _mostrar_imagenes(lista: Tira) -> None:
        lista.poner(list(lista.imagenes.items()))
        poner_visible(lista, bool(lista.imagenes))

    def _guardar_lista(self, lista: Tira, clase: str) -> None:
        self._mostrar_imagenes(lista)
        consultas.guardar_imagenes_del_informe(self._base, *self._cargado, clase, list(lista.imagenes))

    # --- Guardar y recuperar lo escrito ---

    def _escritos(self) -> dict[str, str]:
        valores = {}
        for etiqueta, control in self._campos.items():
            if isinstance(control, QLineEdit):
                valores[etiqueta] = control.text()
            elif isinstance(control, QPlainTextEdit):
                valores[etiqueta] = control.toPlainText()
        valores[emitir.FUERA] = " ".join(sorted(self._fuera))
        return valores

    def guardar(self) -> None:
        if self._cargado:
            self._guardado = self._escritos()
            consultas.guardar_borrador(self._base, *self._cargado, self._guardado)
            emitir.recordar_lo_del_proyecto(self._base, self._guardado)

    def _guardar_si_cambio(self) -> None:
        if self._cargado and self._escritos() != self._guardado:
            self.guardar()

    # --- Lo del mes anterior ---

    def _ofrecer_anterior(self) -> None:
        self._anterior = tareas.mes_anterior_escrito(self._base, *self._cargado)
        poner_visible(self._traer, self._anterior is not None)
        if self._anterior:
            self._traer.setText(f"Llenar lo vacío con lo de {MESES[self._anterior[1] - 1]} de {self._anterior[0]}")

    def traer_anterior(self) -> None:
        """Las fotos y las actividades no se traen, porque son de su mes."""
        antes, mes = self._escritos(), self._cargado
        escrito = consultas.leer_borrador(self._base, *self._anterior)
        vacios = [e for e in self.vacios() if escrito.get(e, "").strip()]
        for etiqueta in vacios:
            self._poner_en(etiqueta, escrito[etiqueta])

        def volver() -> bool:
            if self._cargado != mes:
                return False
            for etiqueta in vacios:
                self._poner_en(etiqueta, antes[etiqueta])
            return True

        if vacios:
            self.hecho(f"Se llenaron {len(vacios)} datos. Revise las fechas y lo que sea distinto este mes", volver)
        else:
            self.hecho("No hay nada que llenar: todo lo que se escribió ese mes ya tiene texto en este")

    def _cargar(self) -> None:
        self._cargado = (self._mes.anio, self._mes.mes)
        valores = (
            emitir.valores_sugeridos(self._base, *self._cargado)
            | consultas.leer_borrador(self._base, *self._cargado)
            | emitir.valores_calculados(self._base, *self._cargado)
        )
        for etiqueta, control in self._campos.items():
            valor = valores.get(etiqueta, "")
            if isinstance(control, QPlainTextEdit):
                control.setPlainText(valor)
            else:
                control.setText(valor)
        self._fuera = set(valores.get(emitir.FUERA, "").split())
        for lista, clase in ((self._fotos, "foto"), (self._planillas, "planilla")):
            # Las imágenes son de un mes; no deben pasar a otro.
            lista.imagenes = {i.huella: i for i in consultas.imagenes_del_informe(self._base, *self._cargado, clase)}
            self._mostrar_imagenes(lista)
        for casilla in self._no_constan.values():
            casilla.hide()
        self._guardado = self._escritos()
        self._ofrecer_anterior()
        self._mostrar_actividades()
        self._contar()
        self.documentos.mostrar_mes(*self._cargado)

    def _contar(self) -> None:
        """Las cantidades son de lo que ocurrió. Dice qué grupos no se cuentan, o que falta registrar la asistencia."""
        for etiqueta, valor in emitir.valores_calculados(self._base, *self._cargado).items():
            if etiqueta in self._campos:
                self._campos[etiqueta].setText(valor)
        dicho = asistencia.dicho(emitir.lo_ocurrido(self._base, del_mes(*self._cargado))) if self._usa("grupos") else ""
        self._sobre_conteo.setText(dicho)
        poner_visible(self._sobre_conteo, bool(dicho))

    def _cambiar_mes(self) -> None:
        self.guardar()
        self._cargar()

    def _limpiar(self) -> None:
        anio, mes = self._cargado
        if not confirmar(self, "Borrar lo escrito", f"Se borrarán los textos y las imágenes de {MESES[mes - 1]} de {anio}.",
                         "Borrar lo escrito", "Los documentos de Word que ya se crearon no se borran.", quita=True):
            return
        escrito = self._escritos()
        imagenes = {clase: [i.huella for i in consultas.imagenes_del_informe(self._base, anio, mes, clase)] for clase in ("foto", "planilla")}
        consultas.guardar_borrador(self._base, anio, mes, {})
        for clase in ("foto", "planilla"):
            consultas.guardar_imagenes_del_informe(self._base, anio, mes, clase, [])
        self._cargar()

        def volver() -> None:
            consultas.guardar_borrador(self._base, anio, mes, escrito)
            for clase, huellas in imagenes.items():
                consultas.guardar_imagenes_del_informe(self._base, anio, mes, clase, huellas)
            if self._cargado == (anio, mes):
                self._cargar()

        self.hecho(f"Se borró lo escrito en {MESES[mes - 1]} de {anio}", volver)

    def crear_de_periodo(self) -> None:
        """Otro documento, con lo de los informes de varios meses. No cambia lo de ninguno."""
        self.guardar()
        ventana = DialogoPeriodo(self, self._base, self.en_uso(), date(*self._cargado, 1))
        if ventana.exec() and ventana.creados:
            self.hecho("Se creó el informe del período")

    def _al_crear(self) -> None:
        self.guardar()
        ultimo = next(iter(self.documentos.todos), None)  # el más nuevo de ese mes
        if ultimo and ultimo.editado and not confirmar_otra_version(self, ultimo):
            return
        if vacios := self.vacios():
            completar, crear = "Completarlos", "Crear de todos modos"
            respuesta = preguntar(
                self, "Faltan datos del informe", "Falta un dato del informe." if len(vacios) == 1 else f"Faltan {len(vacios)} datos del informe.",
                {completar: "principal", crear: ""},
                "«Completarlos» lleva a cada uno; ahí mismo se puede marcar que no consta. Si crea el informe así, quedan entre corchetes en el Word.")
            if respuesta != crear:
                if respuesta:
                    self._senalar_vacios()
                return
        fotos, planillas = ([archivos.ubicacion(i) for i in self._imagenes(lista)] if self._usa(parte) else []
                            for lista, parte in ((self._fotos, "fotos"), (self._planillas, "firmadas")))
        try:
            emitido = emitir.emitir_informe(self._base, *self._cargado, self._escritos(), fotos, planillas)
        except (ValueError, ErrorDePlantilla, OSError) as error:
            avisar(self, "Informe mensual", "No se pudo crear el informe.", str(error))
            return
        self.documentos.mostrar_mes(*self._cargado, f"Se creó «{emitido.archivo.name}». {emitido.aviso}")
        llevar_a(self.documentos)
        self.hecho(f"Se creó «{emitido.archivo.name}»")


class DialogoPeriodo(DialogoCorto):
    """El informe de un bimestre, un trimestre… con lo que ya tienen sus meses."""

    def __init__(self, padre, base, informe: informes.Informe, dia: date):
        super().__init__(padre, "Informe de otro período", "Crear informe", 760)
        self._base, self._informe_id, self.creados = base, informe.id, 0
        self.columna.addWidget(texto(f"{informe.nombre}. Usa la misma plantilla del informe mensual y reúne las actividades, las cantidades, los textos, las fotos y las "
                                     "planillas firmadas de todos sus meses. Los informes de cada mes no cambian."))
        self.periodo = SelectorDePeriodo(tuple(t for t in (*TIPOS, FECHAS) if t != "mes"), "bimestre")
        self.periodo.poner("bimestre", dia)
        self.columna.addWidget(self.periodo)
        self._que_lleva = texto("", "ayuda")
        self.columna.addWidget(self._que_lleva)
        self.columna.addWidget(texto("Ya creados", "seccion"))
        self.tabla = tabla(["Documento", "Creado"], anchas=("Documento",))
        self.tabla.cellDoubleClicked.connect(lambda fila, _: abrir(self._documentos[fila].archivo))
        self._ninguno = texto("Todavía no se ha creado ninguno.", "ayuda")
        self.columna.addWidget(self.tabla)
        self.columna.addWidget(self._ninguno)
        self.periodo.cambio.connect(self._contar)
        self._contar()
        self._mostrar()

    def _contar(self) -> None:
        p = self.periodo.periodo
        cuantas = len(actividades.del_informe(self._base, self._informe_id, p))
        hubo = emitir.lo_ocurrido(self._base, p)
        partes = [f"{p.nombre[0].upper()}{p.nombre[1:]}. Actividades: {cuantas}."]
        if hubo.grupos or hubo.sin_sesiones:
            partes.append(f"Grupos: {len(hubo.grupos)}. Personas distintas: {hubo.personas}.")
        self._que_lleva.setText(" ".join([*partes, asistencia.dicho(hubo)]).strip())
        if self.isVisible():
            self.ajustar_alto()

    def _mostrar(self) -> None:
        self._documentos = [d for d in emitir.informes_de_periodo(self._base) if not d.falta]
        llenar(self.tabla, ((d.archivo.name, momento_en_texto(d.creado_en)) for d in self._documentos))
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(len(self._documentos), 5)))
        poner_visible(self.tabla, bool(self._documentos))
        poner_visible(self._ninguno, not self._documentos)

    def revisar(self) -> None:
        if not self.periodo.es_valido():
            raise ValueError("Revise las fechas del período.")
        try:
            emitido = tareas.crear_informe_de_periodo(self._base, self.periodo.periodo)
        except (ErrorDePlantilla, OSError) as error:
            raise ValueError(f"No se pudo crear el informe. {error}") from None
        self.creados += 1
        abrir(emitido.archivo)


class DialogoInforme(DialogoCorto):
    """El nombre, el SNIP y lo que va en un informe."""

    def __init__(self, padre, base, informe: informes.Informe | None):
        super().__init__(padre, "Editar informe" if informe else "Crear informe", "Guardar informe" if informe else "Crear informe", 600)
        self._base, self._informe, self.quitado, self.informe_id = base, informe, False, informe and informe.id
        self.columna.addWidget(texto("Se entrega un informe mensual por cada SNIP. En cada uno van los proyectos que se marquen aquí, y también las actividades "
                                     "de la oficina que no sean de ningún proyecto.", "ayuda"))
        self.nombre = Campo(informe.nombre if informe else "", placeholderText="Por ejemplo: Ciclo básico", revisa=TEXTO)
        self.snip = Campo(informe.snip if informe else "", placeholderText="El número del proyecto. También se escribe en el informe")
        self.oficina = ListaEscribible(oficinas.sugeridas(base), revisa=TEXTO)
        en_uso = oficinas.en_uso(base)
        self.oficina.setEditText(informe.oficina if informe else en_uso.nombre if en_uso else "")
        for rotulo, control in (("Nombre", self.nombre), ("SNIP", self.snip), ("Oficina que lo entrega", self.oficina)):
            self.formulario.addRow(rotulo, control)
        self.casillas: dict[str, QCheckBox] = {}
        nombres = {i.id: i.nombre for i in informes.todos(base)}
        marcos = QWidget()
        lista = QVBoxLayout(marcos)
        lista.setContentsMargins(0, 0, 0, 0)
        for p in programas.todos(base):
            otro = "" if not p.informe_id or informe and p.informe_id == informe.id else f" (ahora va en «{nombres.get(p.informe_id, 'otro informe')}»)"
            casilla = self.casillas[p.id] = QCheckBox(f"{p.nombre}{otro}".replace("&", "&&"))
            casilla.setChecked(bool(informe) and p.informe_id == informe.id)
            lista.addWidget(casilla)
        if self.casillas:
            self.formulario.addRow("Proyectos que van en él", marcos)
        if informe and len(nombres) > 1:
            quitar = QPushButton("Quitar este informe…", objectName="peligro", autoDefault=False)
            quitar.clicked.connect(self._quitar)
            self.formulario.addRow("", quitar)

    def _quitar(self) -> None:
        if not confirmar(self, "Quitar informe", f"«{self._informe.nombre}» dejará de aparecer en la lista de informes.", "Quitar informe",
                         "Lo escrito y los documentos que ya se crearon se conservan.", quita=True):
            return
        try:
            informes.anular(self._base, self._informe.id)
        except ValueError as error:
            self.error.setText(str(error))
            self.error.show()
            return
        self.quitado = True
        self.accept()

    def revisar(self) -> None:
        if not self.nombre.text().strip() or not self.oficina.currentText().strip():
            raise ValueError("Escriba el nombre del informe y la oficina que lo entrega.")
        with self._base.transaccion():
            self.informe_id = informes.guardar(self._base, self.informe_id, self.nombre.text(), self.oficina.currentText(), self.snip.text())
            informes.poner_programas(self._base, self.informe_id, {i for i, c in self.casillas.items() if c.isChecked()})


def _cuando(f, anio: int, mes: int) -> str:
    """El día o, si es un período que empezó antes, desde cuándo."""
    return f"{f.dia:%d/%m}" if (f.dia.year, f.dia.month) == (anio, mes) else f"desde {f.dia:%d/%m/%Y}"

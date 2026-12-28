"""Ficha de una persona: datos, participación e historial de cambios."""

from datetime import date

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from cmc.datos import actividades, asistencia, certificados, consultas, establecimientos, etiquetas, personas, programas
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas import acciones
from cmc.pantallas.comparar import DOCUMENTOS, DialogoComparar, legible
from cmc.pantallas.controles import (
    FONDO_AVISO, Casillas, Columnas, EnRenglones, Lista, ListaEscribible, Opciones, alto_de_tabla, con_menu, elegidas, enlazar_lugares, leer_control, llenar, poner_en_control, poner_visible, resaltar, sugerir, tabla,
)
from cmc.pantallas.escritura import Campo, Fecha, Redaccion
from cmc.pantallas.enlazados import Enlazados
from cmc.pantallas.etiquetas import Etiquetas
from cmc.pantallas.anteriores import DialogoRegistroAnterior
from cmc.pantallas.ayudas import DATOS
from cmc.pantallas.iconos import poner_icono
from cmc.pantallas.inscripcion import DialogoInscripcion
from cmc.pantallas.piezas import DialogoCorto, Pestanas, avisar, con_explicacion, confirmar, llevar_a, momento_en_texto, preguntar_guardar, recordatorio, texto
from cmc.reglas import calendario, catalogos, estudios, lugares
from cmc.reglas.personas import CUI, NOMBRE_DEL_DOCUMENTO, DatosPersona, es_mayor_de_edad, nombres_del_contacto, resumen_de_cursos, revisar
from cmc.reglas.requisitos import Edad, revisar_edad
from cmc.tareas.ortografia import NOMBRES, TEXTO

ACCIONES = {
    "crear": "Se registró", "corregir": "Se corrigió un dato", "recuperar": "Se volvió al valor anterior",
    "anular": "Se anuló la ficha", "reactivar": "Se reactivó la ficha", "unir": "Se unió con otra ficha",
    "separar": "Se deshizo la unión", "inscribir": "Se inscribió en un grupo", "cambiar grupo": "Cambió de grupo",
    "quitar": "Se quitó la inscripción", "reponer": "Se deshizo lo anterior", "agregar curso externo": "Se anotó un curso de otro centro",
    "traer": "Se importó de años anteriores", "corregir registro": "Se corrigió un registro anterior",
    "etiquetar": "Se cambiaron sus etiquetas",
    "cambiar curso externo": "Se cambió un curso de otro centro", "quitar curso externo": "Se quitó un curso de otro centro",
}


# Lo que muestra la ficha sencilla. El encargado se agrega si la persona es menor de edad o ya tiene uno.
SENCILLA = {"nombres", "apellidos", "nacimiento", "sexo", CUI, "telefono", "municipio"}
CONTACTO = {"encargado", "encargado_telefono"}
DE_SIEMPRE = {"en_grupo_whatsapp": 0, "nacionalidad": "Guatemalteca"}  # con lo que empieza una ficha nueva
DEL_CAMBIO = ("cambio_pais", "cambio_departamento", "cambio_municipio", "cambio_razon")  # solo si cambió de residencia
# Los datos que un proyecto puede exigir, con sus campos en la ficha: esos se ven siempre.
EXIGIDOS = {"contacto": CONTACTO}


class _Grupo(QWidget):
    """Un título con sus datos. Muestra solo los que se le piden y, si no queda ninguno, desaparece."""

    def __init__(self, titulo: str, ayuda: str):
        super().__init__()
        interior = QVBoxLayout(self)
        interior.setContentsMargins(0, 0, 0, 12)
        interior.addWidget(texto(titulo, "seccion"))
        self._ayuda = texto(ayuda, "ayuda")
        interior.addWidget(self._ayuda)
        self._formulario = Columnas()
        interior.addWidget(self._formulario)
        self.titulo = titulo
        self._claves: list[str] = []

    def agregar(self, clave: str, rotulo: QLabel, control: QWidget) -> None:
        self._claves.append(clave)
        self._formulario.agregar(rotulo, control, entero=isinstance(control, (Casillas, Redaccion, QLabel, QCheckBox)) or clave == "estudia")

    def tiene_mas(self, claves: set[str]) -> bool:
        """Si le quedan datos que no están entre esos."""
        return not set(self._claves) <= claves

    def mostrar(self, claves: set[str], completa: bool) -> None:
        for renglon, clave in enumerate(self._claves):
            self._formulario.mostrar(renglon, completa or clave in claves)
        poner_visible(self, completa or bool(claves & set(self._claves)))
        poner_visible(self._ayuda, completa and bool(self._ayuda.text()))


class Ficha(QWidget):
    salir = Signal()
    hecho = Signal(str)
    deshacible = Signal(str, object)
    otra = Signal(int)   # la siguiente (1) o la anterior (-1)

    def __init__(self, base):
        super().__init__()
        self._base, self._id, self._original = base, None, {}
        self._cargando, self._con_etiquetas = True, ()
        self._poniendo = self._es_menor = False  # si cambia la versión el sistema, y no la persona que usa la ficha
        self._no_son: set[str] = set()  # parecidas que ya se dijo que son otra persona
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(12)
        self.barra = QWidget()  # la página la deja fija arriba
        encima = QVBoxLayout(self.barra)
        encima.setContentsMargins(0, 0, 0, 0)
        arriba, segundo = QHBoxLayout(), EnRenglones()
        encima.addLayout(arriba)
        encima.addLayout(segundo)
        self.volver = QPushButton("← Volver a la lista")
        self.volver.clicked.connect(lambda: self.puede_salir() and self.salir.emit())
        self._nombre = texto("", "seccion")
        arriba.addWidget(self.volver)
        arriba.addWidget(self._nombre, 1)
        self._lugar = texto("", "ayuda")
        self._lugar.setWordWrap(False)
        self.anterior, self.siguiente = QPushButton("Anterior"), QPushButton("Siguiente")
        for boton, paso, clave in ((self.anterior, -1, "anterior"), (self.siguiente, 1, "siguiente")):
            boton.setProperty("atajo", clave)
            boton.setToolTip(f"Ficha {clave}, en el orden de la lista")
            poner_icono(boton, clave, "suave")
            boton.clicked.connect(lambda _=False, p=paso: self.otra.emit(p))
        for pieza in (self.anterior, self.siguiente, self._lugar):
            segundo.addWidget(pieza)
        self._inscribir = QPushButton("Imprimir ficha de inscripción…")
        self._inscribir.clicked.connect(self._al_pedir_planilla)
        segundo.addWidget(self._inscribir)
        self._reactivar = QPushButton("Reactivar ficha", objectName="principal")
        self._reactivar.clicked.connect(self._al_reactivar)
        arriba.addWidget(self._reactivar)
        self._guardar = QPushButton("Guardar", objectName="principal")
        self._guardar.clicked.connect(self.guardar)
        arriba.addWidget(self._guardar)
        columna.addWidget(self.barra)
        self._estado = texto("", "aviso")
        columna.addWidget(self._estado)
        self._programas: dict[str, programas.Programa] = {}

        self.pestanas = Pestanas()
        self.pestanas.addTab(self._crear_datos(), "Datos")
        self.pestanas.addTab(self._crear_trayectoria(), "Participación")
        self.pestanas.addTab(self._crear_cambios(), "Cambios")
        columna.addWidget(self.pestanas)

        # Al terminar de escribir el nombre, la fecha o un documento, busca si ya existe.
        self._reloj = QTimer(self, singleShot=True, interval=200)
        self._reloj.timeout.connect(self.buscar_parecidas)
        for control in (self.campos["nombres"], self.campos["apellidos"], self.campos["nacimiento"],
                        *self.documentos.values()):
            control.editingFinished.connect(self._reloj.start)

    @property
    def persona_id(self) -> str | None:
        return self._id

    def poner_lugar(self, numero: int, de: int) -> None:
        """Con 0, la persona no está en la lista de donde se abrió y no hay siguiente ni anterior."""
        self._lugar.setText(f"{numero} de {de}")
        self.anterior.setEnabled(numero > 1)
        self.siguiente.setEnabled(numero < de)
        for pieza in (self._lugar, self.anterior, self.siguiente):
            pieza.setVisible(numero > 0 and de > 1)

    # --- Armar la ficha ---

    def _crear_datos(self) -> QWidget:
        hoja = QWidget()
        interior = QVBoxLayout(hoja)
        interior.setContentsMargins(16, 16, 16, 16)
        self.campos: dict[str, QWidget] = {}
        self.documentos: dict[str, Campo] = {}

        self._unir = QPushButton("Unir con una ficha repetida…")
        self._anular = QPushButton("Anular ficha…", objectName="peligro")
        self._unir.clicked.connect(self._al_unir)
        self._anular.clicked.connect(self._al_anular)
        fila = QHBoxLayout()
        fila.addWidget(self._unir)
        fila.addWidget(self._anular)
        fila.addStretch()
        interior.addLayout(fila)

        self._parecidas = QFrame(objectName="aviso")
        fila = QHBoxLayout(self._parecidas)
        self._texto_parecidas = texto("")
        comparar = QPushButton("Comparar lado a lado")
        comparar.clicked.connect(self._al_comparar)
        fila.addWidget(self._texto_parecidas, 1)
        fila.addWidget(comparar)
        interior.addWidget(self._parecidas)

        self.version = Opciones([("Sencilla", "sencilla"), ("Detallada", "detallada")])
        self.version.cambio.connect(self._al_cambiar_version)
        fila = QHBoxLayout()
        fila.addWidget(_rotulo("Ficha"))
        fila.addWidget(self.version, 1)
        interior.addLayout(fila)
        self._sobre_la_version = texto("", "ayuda")
        interior.addWidget(self._sobre_la_version)
        self._opcionales = QWidget()    # en la sencilla, un botón por cada parte que se puede agregar
        self._opcionales.setLayout(EnRenglones())
        rotulo = texto("Mostrar todos los datos de:", "ayuda")
        rotulo.setWordWrap(False)
        self._opcionales.layout().addWidget(rotulo)
        self.partes: dict[str, QPushButton] = {}
        interior.addWidget(self._opcionales)
        interior.addSpacing(8)
        self._grupos_de_datos: list[_Grupo] = []

        def grupo(titulo, filas, ayuda=""):
            uno = _Grupo(titulo, ayuda)
            for clave, nombre, control in filas:
                uno.agregar(clave, nombre if isinstance(nombre, QLabel) else _rotulo(nombre), control)
            interior.addWidget(uno)
            self._grupos_de_datos.append(uno)
            boton = self.partes[titulo] = QPushButton(titulo, objectName="opcional", checkable=True)
            boton.toggled.connect(lambda _: self._mostrar_version())
            self._opcionales.layout().addWidget(boton)

        def campo(clave, control=None):
            self.campos[clave] = control or Campo()
            control = self.campos[clave]
            if clave in DATOS:
                return clave, personas.CAMPOS[clave], con_explicacion(control, DATOS[clave])
            return clave, personas.CAMPOS[clave], control.con_ayuda() if isinstance(control, Fecha) else control

        for tipo in DOCUMENTOS:
            self.documentos[tipo] = Campo()
        grupo("Datos personales", [
            *(campo(c, Campo(revisa=NOMBRES)) for c in ("nombres", "apellidos", "apellido_casada")),
            campo("nacimiento", Fecha(con_edad=True)),
            campo("sexo", Opciones([("Sin dato", None), ("Hombre", "M"), ("Mujer", "F")])),
        ])
        grupo("Documentos", [
            (t, NOMBRE_DEL_DOCUMENTO[t], con_explicacion(control, DATOS.get(t, DATOS["DPI"])))
            for t, control in self.documentos.items()])

        grupo("Contacto", [
            campo("telefono"), campo("correo"), campo("en_grupo_whatsapp", Opciones([("No está", 0), ("Ya está", 1)])),
        ])
        # El título depende de la edad: encargado si es menor, otro contacto si es mayor.
        self._titulo_contacto, self._titulo_telefono = _rotulo(""), _rotulo("")
        self._ayuda_contacto = texto("", "ayuda")
        campo("encargado", Campo(revisa=NOMBRES)), campo("encargado_telefono")
        campo("encargado_es", Lista([("Sin dato", None), *((v, v) for v in catalogos.ENCARGADOS)]))
        grupo("Encargado u otro contacto", [
            ("encargado", _rotulo(""), self._ayuda_contacto), ("encargado", self._titulo_contacto, self.campos["encargado"]),
            ("encargado_telefono", self._titulo_telefono, self.campos["encargado_telefono"]),
            ("encargado_es", _rotulo("Quién es"), self.campos["encargado_es"])])
        self.campos["nacimiento"].textChanged.connect(self._segun_edad)
        grupo("Residencia y origen", [
            campo("departamento", ListaEscribible(lugares.MUNICIPIOS, revisa=NOMBRES)),
            campo("municipio", ListaEscribible(lugares.municipios_de(""), revisa=NOMBRES)),
            campo("direccion", Campo(placeholderText="Aldea, barrio, calle o zona", revisa=TEXTO)),
            campo("nacionalidad", ListaEscribible(revisa=TEXTO)), campo("etnia", ListaEscribible(revisa=TEXTO)),
            campo("comunidad_linguistica", Lista(
                [("Sin dato", None)] + [(f"{n}) {c}", n) for n, c in catalogos.COMUNIDADES_LINGUISTICAS.items()])),
        ], "Elija de la lista o escriba el dato. Los municipios dependen del departamento elegido.")
        si_o_no = [("Sin dato", None), ("No", "No"), ("Sí", "Sí")]
        self._crear_estudios(grupo, campo)
        grupo("Otros datos de la ficha de inscripción", [
            campo("area", Opciones([("Sin dato", None), *((a, a) for a in catalogos.AREAS)])),
            campo("nacimiento_departamento", ListaEscribible(lugares.MUNICIPIOS, revisa=NOMBRES)),
            campo("nacimiento_municipio", ListaEscribible(lugares.municipios_de(""), revisa=NOMBRES)),
            campo("nacimiento_direccion", Campo(placeholderText="Aldea, barrio u hospital", revisa=TEXTO)),
            campo("lateralidad", Lista([("Sin dato", None), *((v, v) for v in catalogos.LATERALIDADES)])),
            campo("estado_civil", Lista([("Sin dato", None), *((v, v) for v in catalogos.ESTADOS_CIVILES)])),
            campo("hijos", Lista(catalogos.CANTIDADES)), campo("dependientes", Lista(catalogos.CANTIDADES)),
            campo("gestacion", Opciones(si_o_no)),
            campo("discapacidad", Casillas(catalogos.DISCAPACIDADES, ninguna=catalogos.NINGUNA)),
            campo("situacion_laboral", ListaEscribible(catalogos.SITUACIONES_LABORALES, revisa=TEXTO)),
            campo("actividad_laboral", Campo(revisa=TEXTO)), campo("salario"),
            campo("cambio_residencia", Opciones(si_o_no)),
            campo("cambio_pais", ListaEscribible(("Guatemala", "Honduras", "El Salvador", "Nicaragua", "México", "Estados Unidos"), revisa=NOMBRES)),
            campo("cambio_departamento", ListaEscribible(lugares.MUNICIPIOS, revisa=NOMBRES)),
            campo("cambio_municipio", ListaEscribible(lugares.municipios_de(""), revisa=NOMBRES)),
            campo("cambio_razon", Campo(revisa=TEXTO)),
        ], "Son opcionales. Lo que quede vacío sale en blanco en la ficha de inscripción, para escribirlo a mano.")
        for de in ("", "nacimiento_", "cambio_"):
            enlazar_lugares(self.campos[f"{de}departamento"], self.campos[f"{de}municipio"],
                            lambda c=f"{de}municipio": personas.valores_usados(self._base, c))
        self.campos["cambio_residencia"].cambio.connect(self._segun_cambio_de_residencia)
        grupo("Observaciones", [campo("observaciones", Redaccion(self._base, 80))])
        interior.addWidget(texto("Etiquetas", "seccion"))
        interior.addWidget(texto("Para encontrar juntas a varias personas, por ejemplo quienes dan clases o apoyan en las jornadas.", "ayuda"))
        self.etiquetas = Etiquetas(self._base, "persona")
        interior.addWidget(self.etiquetas)
        interior.addSpacing(12)
        interior.addWidget(self._crear_inscripcion())
        return hoja

    def _crear_estudios(self, grupo, campo) -> None:
        self._titulo_grado = _rotulo("Grado")
        estudia = campo("estudia", Opciones([("Sin dato", None), ("Sí", "Sí"), ("No, o en otro programa", "No")]))
        campo("grado", ListaEscribible(estudios.GRADOS, revisa=TEXTO))
        campo("grado_aprobado", ListaEscribible(estudios.GRADOS, revisa=TEXTO))
        self._propuesto = {"grado_aprobado": "", "escolaridad": ""}
        campo("establecimiento", ListaEscribible(revisa=NOMBRES))
        self._recibe_notas = QCheckBox("A este establecimiento se le envían las notas")
        self._recibe_notas.setToolTip("Se recuerda para todas las personas de ese establecimiento, y así aparece de primero en la lista")
        self._curso_sugerido = texto("", "ayuda")
        grupo("Estudios actuales", [
            estudia,
            ("grado", self._titulo_grado, self.campos["grado"]),
            ("establecimiento", personas.CAMPOS["establecimiento"], self.campos["establecimiento"]),
            ("establecimiento", "", self._recibe_notas), ("estudia", "", self._curso_sugerido)])
        grupo("Estudios completados", [
            ("grado_aprobado", personas.CAMPOS["grado_aprobado"], self.campos["grado_aprobado"]),
            campo("escolaridad", ListaEscribible(catalogos.ESCOLARIDADES, revisa=TEXTO))],
            "Si estudia, se llenan solos con el grado anterior al que cursa. Se pueden cambiar.")
        self.campos["estudia"].cambio.connect(self._segun_estudios)
        self.campos["grado"].currentTextChanged.connect(self._segun_estudios)
        self.campos["grado_aprobado"].currentTextChanged.connect(lambda aprobado: self._proponer("escolaridad", estudios.escolaridad_de(aprobado)))
        self.campos["establecimiento"].currentTextChanged.connect(self._segun_establecimiento)

    def _segun_estudios(self, *_) -> None:
        estudia = self.campos["estudia"].valor()
        if estudia == "Sí":
            self._proponer("grado_aprobado", estudios.ultimo_aprobado(self.campos["grado"].currentText()))
        self.campos["grado"].setEnabled(estudia != "No" or bool(self.campos["grado"].currentText()))
        self._titulo_grado.setText(estudios.titulo_del_grado(estudia, calendario.anio_de_trabajo()))
        curso, razon = estudios.curso_que_corresponde(estudia, self.campos["grado"].currentText().strip())
        se_usa = any(p.parametros.curso_por_grado for p in programas.de_este_equipo(self._base))
        self._curso_sugerido.setText(f"Curso que le corresponde: {curso}, porque {razon}." if curso and se_usa else "")

    def _proponer(self, clave: str, valor: str) -> None:
        """Llena un dato que se deduce de otro, si está vacío o si lo que tiene también se había propuesto."""
        if valor and not self._cargando and self.campos[clave].currentText() in ("", self._propuesto[clave]):
            self._propuesto[clave] = valor
            self.campos[clave].setEditText(valor)

    def _completar_estudios(self) -> None:
        """De una ficha anterior, al guardarla: lo último que aprobó y su nivel, si no están escritos."""
        if self.campos["estudia"].valor() == "Sí":
            self._proponer("grado_aprobado", estudios.ultimo_aprobado(self.campos["grado"].currentText()))
        self._proponer("escolaridad", estudios.escolaridad_de(self.campos["grado_aprobado"].currentText()))

    def _segun_establecimiento(self, nombre: str) -> None:
        self._recibe_notas.setEnabled(bool(nombre.strip()))
        self._recibe_notas.setChecked(establecimientos.recibe_notas(self._base, nombre))

    # --- Ficha sencilla o detallada ---

    def _version_que_toca(self) -> str:
        """La que piden los proyectos de la persona. Para una nueva, la última que se eligió o la sencilla."""
        de_aqui = {p.id: p.parametros.ficha for p in programas.todos(self._base)}
        if self._id:
            suyas = [de_aqui.get(p) for p in personas.proyectos(self._base, self._id)]
            if suyas:
                return "detallada" if "detallada" in suyas else "sencilla"
        return PREFERENCIAS.leer("ficha") or "sencilla"

    def _al_cambiar_version(self) -> None:
        if not self._id and not self._poniendo:
            PREFERENCIAS.guardar("ficha", self.version.valor())  # la próxima persona nueva empieza igual
        self._mostrar_version()

    def _poner_version(self, cual: str) -> None:
        self._poniendo = True
        self.version.poner(cual)
        self._poniendo = False
        self._mostrar_version()

    def _mostrar_version(self) -> None:
        """La sencilla muestra lo principal, lo que ya tiene información y las partes que se agreguen con los botones."""
        completa = self.version.valor() == "detallada"
        escrito = self._escrito()
        se_ven = set(SENCILLA)
        programa = self._programas.get(self.programa.currentData())
        for exigido in programa.parametros.datos if programa else ():
            se_ven |= EXIGIDOS.get(exigido, set())
        if self._es_menor or any(escrito[c] for c in CONTACTO):
            se_ven |= CONTACTO
        se_ven |= {clave.removeprefix("documento ") for clave, valor in escrito.items() if valor and valor != DE_SIEMPRE.get(clave)}
        for uno in self._grupos_de_datos:
            uno.mostrar(se_ven, completa or self.partes[uno.titulo].isChecked())
            poner_visible(self.partes[uno.titulo], uno.tiene_mas(se_ven))
        poner_visible(self._opcionales, not completa)
        self._sobre_la_version.setText("Todos los datos de la ficha." if completa else "Lo principal y lo que ya tiene información.")

    def _crear_inscripcion(self) -> QWidget:
        """Va al final y resaltada: es lo último que se decide al registrar a alguien."""
        self.programa, self.grupo = Lista(), Lista()
        self.programa.currentIndexChanged.connect(self._llenar_grupos)
        self.grupo.currentIndexChanged.connect(self._segun_edad)
        self._inscripcion = QFrame(objectName="destacado")
        formulario = QFormLayout(self._inscripcion)
        formulario.setContentsMargins(18, 16, 18, 16)
        formulario.setVerticalSpacing(10)
        formulario.setHorizontalSpacing(16)
        self._titulo_inscribir, self._ya_esta = texto("", "seccion"), texto("")
        formulario.addRow(self._titulo_inscribir)
        formulario.addRow(self._ya_esta)
        self._ayuda_inscripcion = texto("", "ayuda")
        formulario.addRow(self._ayuda_inscripcion)
        formulario.addRow(_rotulo("Proyecto"), self.programa)
        formulario.addRow(_rotulo("Grupo o curso"), self.grupo)
        self._aviso_edad = texto("", "error")
        formulario.addRow(self._aviso_edad)
        return self._inscripcion

    def ocultar_inscripcion(self) -> None:
        """Donde ya se está inscribiendo en un grupo, no se pregunta otra vez."""
        self._inscripcion.hide()

    def _crear_trayectoria(self) -> QWidget:
        hoja = QWidget()
        interior = QVBoxLayout(hoja)
        interior.setContentsMargins(16, 16, 16, 16)
        self._trayectoria = tabla(["Período", "Proyecto", "Curso oficial", "Curso que recibe", "Estado", "Nota", "Grado que cursaba", "Grupos", "Por revisar"],
                                  anchas=("Grupos", "Por revisar"))
        self._resumen_de_cursos = texto("")
        interior.addWidget(self._resumen_de_cursos)
        interior.addWidget(self._trayectoria)
        self._corregir_registro = QPushButton("Corregir el registro anterior…")
        self._corregir_registro.setToolTip("Solo para los cursos de años anteriores que se agregaron con «Importar personas»")
        self._corregir_registro.clicked.connect(self._al_corregir_registro)
        self._trayectoria.itemSelectionChanged.connect(self._segun_registro)
        self._trayectoria.cellDoubleClicked.connect(lambda *_: self._corregir_registro.isEnabled() and self._corregir_registro.click())
        interior.addWidget(self._corregir_registro, alignment=Qt.AlignmentFlag.AlignLeft)
        self._sin_trayectoria = texto("Esta persona no ha estado en ningún grupo. Puede inscribirla al final de la pestaña «Datos».", "ayuda")
        interior.addWidget(self._sin_trayectoria)
        self._asistencia = texto("", "ayuda")
        interior.addWidget(self._asistencia)
        self._crear_cursos_externos(interior)
        self._titulo_actividades = texto("Actividades a las que asistió", "seccion")
        self._actividades = tabla(["Fecha", "Actividad", "Proyecto u oficina", "Lugar"], anchas=("Actividad", "Lugar"))
        interior.addWidget(self._titulo_actividades)
        interior.addWidget(self._actividades)
        self.enlazados = Enlazados(self._base, "persona", "Documentos de la persona")
        self.enlazados.hecho.connect(self.hecho)
        interior.addWidget(self.enlazados)
        interior.addStretch()
        return hoja

    def _crear_cursos_externos(self, interior) -> None:
        interior.addWidget(texto("Cursos aprobados en otro centro", "seccion"))
        self._sin_externos = texto("Si presenta un certificado de otro centro, anótelo aquí.", "ayuda")
        interior.addWidget(self._sin_externos)
        self._externos = tabla(["Curso", "Centro que lo certificó", "Año", "Detalle"], anchas=("Curso", "Centro que lo certificó"))
        interior.addWidget(self._externos)
        interior.addWidget(recordatorio(self._externos, "«Editar» y «Quitar»"))
        self._agregar_externo, self._cambiar_externo, self._quitar_externo = (
            QPushButton("Agregar curso…"), QPushButton("Editar…"), QPushButton("Quitar…"))
        fila = QHBoxLayout()
        for boton in (self._agregar_externo, self._cambiar_externo, self._quitar_externo):
            fila.addWidget(boton)
        fila.addStretch()
        interior.addLayout(fila)
        self._agregar_externo.clicked.connect(lambda: self._editar_externo(None))
        self._cambiar_externo.clicked.connect(lambda: self._editar_externo(self._externo_elegido()))
        self._quitar_externo.clicked.connect(self._al_quitar_externo)
        self._externos.cellDoubleClicked.connect(lambda *_: self._cambiar_externo.click())
        self._externos.itemSelectionChanged.connect(self._segun_externo)
        con_menu(self._externos, lambda _: [("Editar…", self._cambiar_externo.click), ("Quitar…", self._quitar_externo.click)])

    def _externo_elegido(self) -> certificados.CursoExterno | None:
        filas = elegidas(self._externos)
        return self._cursos_externos[filas[0]] if filas and filas[0] < len(self._cursos_externos) else None

    def _segun_externo(self) -> None:
        se_puede = self._reactivar.isHidden()  # en una ficha anulada no se cambia nada
        self._agregar_externo.setEnabled(se_puede)
        for boton in (self._cambiar_externo, self._quitar_externo):
            boton.setEnabled(se_puede and self._externo_elegido() is not None)

    def _mostrar_externos(self) -> None:
        self._cursos_externos = certificados.de_persona(self._base, self._id)
        llenar(self._externos, ((c.curso, c.centro, str(c.anio or ""), c.detalle) for c in self._cursos_externos))
        self._externos.setFixedHeight(alto_de_tabla(self._externos, len(self._cursos_externos)))
        self._externos.setVisible(bool(self._cursos_externos))
        self._sin_externos.setVisible(not self._cursos_externos)
        resumen = resumen_de_cursos(self._registros, self._cursos_externos)
        self._resumen_de_cursos.setText(resumen)
        poner_visible(self._resumen_de_cursos, bool(resumen))
        if self._cursos_externos:
            self._externos.selectRow(0)
        self._segun_externo()

    def _editar_externo(self, actual: certificados.CursoExterno | None) -> None:
        """Se guarda al aceptar la ventana, sin esperar al botón «Guardar» de la ficha."""
        if DialogoCursoExterno(self, self._base, self._id, actual).exec():
            self._mostrar_externos()
            self._llenar_cambios()

    def _al_quitar_externo(self) -> None:
        curso = self._externo_elegido()
        if confirmar(self, "Quitar curso", f"¿Quitar «{curso.curso}» de esta ficha?", "Quitar",
                     "Quedará anotado en la pestaña «Cambios».", quita=True):
            lote, de_quien = certificados.quitar(self._base, self._id, curso), self._id
            self._mostrar_externos()
            self._llenar_cambios()
            self.deshacible.emit("Se quitó el curso", lambda: self._deshacer_externo(lote, de_quien))

    def _deshacer_externo(self, lote: str, de_quien: str) -> bool:
        if not self._base.deshacer_lote(lote):
            return False
        if self._id == de_quien:
            self._mostrar_externos()
            self._llenar_cambios()
        return True

    def _crear_cambios(self) -> QWidget:
        hoja = QWidget()
        interior = QVBoxLayout(hoja)
        interior.setContentsMargins(16, 16, 16, 16)
        interior.addWidget(texto("Historial de lo que se ha cambiado en esta ficha. Para recuperar un dato, seleccione el cambio y use "
                                 "«Volver al valor anterior».", "ayuda"))
        self.tabla_cambios = tabla(
            ["Fecha y hora", "Quién hizo el cambio", "Qué se hizo", "Dato que cambió", "Valor anterior", "Valor nuevo"],
            anchas=("Valor anterior", "Valor nuevo"))
        interior.addWidget(self.tabla_cambios)
        self._volver_a = QPushButton("Volver al valor anterior")
        self._volver_a.clicked.connect(self._al_volver_a)
        self.tabla_cambios.itemSelectionChanged.connect(self._segun_cambio)
        fila = QHBoxLayout()
        fila.addWidget(self._volver_a)
        fila.addStretch()
        interior.addLayout(fila)
        interior.addStretch()
        return hoja

    # --- Listas que dependen de otra ---

    def _segun_cambio_de_residencia(self, *_) -> None:
        for clave in DEL_CAMBIO:
            self.campos[clave].setEnabled(self.campos["cambio_residencia"].valor() == "Sí" or bool(leer_control(self.campos[clave])))

    def _llenar_programas(self) -> None:
        self.programa.blockSignals(True)
        self.programa.clear()
        self.programa.addItem("Ninguno por ahora", None)
        self._programas = {p.id: p for p in programas.de_este_equipo(self._base) if p.usa("grupos")}
        for p in self._programas.values():
            self.programa.addItem(p.nombre, p.id)
        self.programa.blockSignals(False)
        self._grupos_actuales = consultas.grupos_de_persona(self._base, self._id) if self._id else []
        self._ya_esta.setText("Ya está en: " + "; ".join(
            f"{p}, grupo {g.codigo} ({calendario.horario_del_grupo(g)})" for p, g in self._grupos_actuales) + "."
            if self._grupos_actuales else "")
        poner_visible(self._ya_esta, bool(self._grupos_actuales))
        self._titulo_inscribir.setText("Inscribir en otro proyecto o grupo" if self._grupos_actuales else "Inscribir en un proyecto")
        self._llenar_grupos()

    def _llenar_grupos(self) -> None:
        anio, programa_id = calendario.anio_de_trabajo(), self.programa.currentData()
        self.grupo.clear()
        self.grupo.addItem("Ninguno por ahora", None)
        for g in consultas.grupos(self._base, anio, programa_id) if programa_id else ():
            if g.id not in {actual.id for _, actual in self._grupos_actuales}:
                self.grupo.addItem(f"{g.codigo}: {calendario.horario_del_grupo(g)}", g.id)
        hay = self.grupo.count() > 1
        self.grupo.setEnabled(hay)
        self._ayuda_inscripcion.setText(
            "Es opcional. Puede guardar la ficha sin inscribir a la persona y hacerlo después." if not programa_id
            else "Elija también el grupo. La inscripción se hace al guardar. Si la persona ya está en otro grupo, podrá "
            "conservar los dos." if hay
            else f"No hay otro grupo en {anio} para inscribir a esta persona. Se crean en la herramienta «Grupos».")
        self._segun_edad()

    def _segun_edad(self, *_) -> None:
        """Lo que cambia con la fecha de nacimiento: el contacto y si puede entrar al programa."""
        try:
            nacimiento = self.campos["nacimiento"].valor()
        except ValueError:
            nacimiento = None
        titulo, telefono, ayuda = nombres_del_contacto(nacimiento, date.today())
        self._titulo_contacto.setText(titulo)
        self._titulo_telefono.setText(telefono)
        self._ayuda_contacto.setText(ayuda)
        self._es_menor = nacimiento is not None and not es_mayor_de_edad(nacimiento, date.today())
        programa = self._programas.get(self.programa.currentData())
        edad, razon = Edad.BIEN, ""
        if programa and programa.usa("edades"):
            edad, razon = revisar_edad(programa.parametros, nacimiento, calendario.anio_de_trabajo())
        self._aviso_edad.setVisible(edad != Edad.BIEN)
        self._aviso_edad.setText(f"{razon}. Por su edad no se puede inscribir en {programa.nombre}, pero la ficha sí se puede guardar."
                                 if edad == Edad.NO else f"{razon}. Se puede inscribir y quedará señalado en la lista del grupo." if razon else "")
        if programa and programa.parametros.ficha == "detallada" and self.version.valor() != "detallada" and not self._id:
            self._poner_version("detallada")  # ese proyecto necesita los demás datos
        else:
            self._mostrar_version()

    # --- Mostrar ---

    def cargar(self, persona_id: str | None) -> None:
        self._id, self._no_son, self._cargando = persona_id, set(), True
        for boton in self.partes.values():
            boton.setChecked(False)
        datos = personas.leer(self._base, persona_id) if persona_id else {"documentos": {}, **DE_SIEMPRE}
        for de in ("", "nacimiento_", "cambio_"):  # se vacían antes para que uno no complete al otro
            for clave in ("departamento", "municipio"):
                poner_en_control(self.campos[de + clave], "")
        self.campos["establecimiento"].poner_valores(establecimientos.para_elegir(self._base))
        for clave, fijos in (("nacionalidad", catalogos.NACIONALIDADES), ("etnia", catalogos.ETNIAS)):
            self.campos[clave].poner_valores([*fijos, *personas.valores_usados(self._base, clave)])
        for clave, fijos in (("grado", estudios.GRADOS), ("grado_aprobado", estudios.GRADOS), ("escolaridad", catalogos.ESCOLARIDADES),
                             ("situacion_laboral", catalogos.SITUACIONES_LABORALES)):
            self.campos[clave].poner_valores(list(dict.fromkeys([*fijos, *personas.valores_usados(self._base, clave)])))
        for clave in ("actividad_laboral", "cambio_razon"):
            sugerir(self.campos[clave], personas.valores_usados(self._base, clave))
        self._propuesto = {"grado_aprobado": "", "escolaridad": ""}
        self.etiquetas.poner(etiquetas.de(self._base, "persona", persona_id) if persona_id else ())
        self._con_etiquetas = self.etiquetas.valor()
        sugerir(self.campos["direccion"], personas.valores_usados(self._base, "direccion"))
        for clave, control in self.campos.items():
            valor = datos.get(clave)
            poner_en_control(control, personas.fecha_corta(valor) if clave == "nacimiento" else valor)
        for tipo, control in self.documentos.items():
            control.setText(datos["documentos"].get(tipo, ""))
        self._programas = {}
        # Un municipio guardado sin departamento se queda así; no se cambia nada al abrir.
        for clave in ("departamento", "nacimiento_departamento", "cambio_departamento"):
            poner_en_control(self.campos[clave], datos.get(clave))
        self._segun_estudios()
        self._segun_establecimiento(datos.get("establecimiento") or "")
        self._recibia_notas = self._recibe_notas.isChecked()
        self._llenar_programas()
        self._poner_version(self._version_que_toca())
        self._segun_cambio_de_residencia()
        self._original = self._escrito()
        self._cargando = False

        anulada = bool(datos.get("anulado_en"))
        self._nombre.setText(f"{datos['nombres']} {datos['apellidos']}" if persona_id else "Persona nueva")
        self._estado.setVisible(anulada)
        if anulada:
            unida = personas.leer(self._base, datos["unida_a"]) if datos["unida_a"] else None
            self._estado.setText(
                f"Esta ficha estaba repetida y se unió con {unida['nombres']} {unida['apellidos']}." if unida
                else f"Esta ficha está anulada. Motivo: {datos['anulado_motivo']}")
        self._parecidas.hide()
        self.pestanas.setCurrentIndex(0)
        self.pestanas.widget(0).setEnabled(not anulada)
        self._guardar.setVisible(not anulada)
        self._unir.setVisible(bool(persona_id) and not anulada)
        self._anular.setVisible(bool(persona_id) and not anulada)
        self._inscribir.setVisible(bool(persona_id) and not anulada)
        self._reactivar.setVisible(anulada)
        for numero in (1, 2):
            self.pestanas.setTabEnabled(numero, bool(persona_id))
        if persona_id:
            self._llenar_trayectoria()
            self._llenar_cambios()
        self.campos["nombres"].setFocus()

    def _llenar_trayectoria(self) -> None:
        filas = self._registros = personas.trayectoria(self._base, self._id)
        llenar(self._trayectoria, ((i["periodo"], i["programa"], i["oficial"], i["cursado"],
                                    i["estado"].capitalize(), "" if i["nota"] is None else f"{i['nota']:.0f}", i["grado"] or "", i["grupos"],
                                    i["por_revisar"] or "") for i in filas))
        for columna, clave in ((5, "nota"), (6, "grado"), (8, "por_revisar")):
            self._trayectoria.setColumnHidden(columna, all(i[clave] is None for i in filas))
        for numero, i in enumerate(filas):
            if i["por_revisar"]:
                resaltar(self._trayectoria, numero, FONDO_AVISO)
        poner_visible(self._corregir_registro, any(i["origen"] for i in filas))
        self._segun_registro()
        self._trayectoria.setWordWrap(True)
        self._trayectoria.setFixedHeight(max(160, alto_de_tabla(self._trayectoria, len(filas)) + 40))
        self._trayectoria.setProperty("filasALaVista", None)  # sus renglones no miden todos igual
        self._trayectoria.resizeRowsToContents()
        self._trayectoria.setVisible(bool(filas))
        self._sin_trayectoria.setVisible(not filas)
        suya = asistencia.de_persona(self._base, self._id)
        self._asistencia.setText("Asistencia registrada:\n" + "\n".join(
            f"•  {proyecto}, grupo {grupo}: asistió a {si} de {si + no + permiso} sesiones" + (f", con {permiso} {'permiso' if permiso == 1 else 'permisos'}" if permiso else "")
            for proyecto, grupo, si, no, permiso in suya))
        self._asistencia.setVisible(bool(suya))
        self._mostrar_externos()
        self.enlazados.mostrar(self._id)
        asistio = [(personas.fecha_corta(dia), *resto) for dia, *resto in actividades.de_persona(self._base, self._id)]
        llenar(self._actividades, asistio)
        self._actividades.setFixedHeight(alto_de_tabla(self._actividades, min(len(asistio), 10)))
        for pieza in (self._titulo_actividades, self._actividades):
            pieza.setVisible(bool(asistio))

    def _registro_elegido(self) -> dict | None:
        filas = elegidas(self._trayectoria)
        uno = self._registros[filas[0]] if filas and filas[0] < len(self._registros) else None
        return uno if uno and uno["origen"] else None

    def _segun_registro(self) -> None:
        self._corregir_registro.setEnabled(self._reactivar.isHidden() and self._registro_elegido() is not None)

    def _al_corregir_registro(self) -> None:
        """Se guarda al aceptar la ventana, sin esperar al botón «Guardar» de la ficha."""
        if DialogoRegistroAnterior(self, self._base, self._registro_elegido()).exec():
            self._llenar_trayectoria()
            self._llenar_cambios()

    def _llenar_cambios(self) -> None:
        self._cambios = personas.historial(self._base, self._id)
        filas = []
        for c in self._cambios:
            nombre = {"numero": "Documento", "etiquetas": "Etiquetas"}.get(c.campo, "") or personas.CAMPOS.get(c.campo, "")
            hecho = "Se agregó un dato que faltaba" if c.accion == "corregir" and nombre and c.anterior in (None, "") else ACCIONES.get(c.accion, c.accion)
            filas.append((momento_en_texto(c.momento), c.responsable, hecho, nombre,
                          legible(c.campo, c.anterior) if nombre else "",
                          legible(c.campo, c.nuevo) if nombre else c.motivo))
        llenar(self.tabla_cambios, filas)
        self.tabla_cambios.setFixedHeight(alto_de_tabla(self.tabla_cambios, min(max(len(filas), 3), 12)))
        self._segun_cambio()

    def _segun_cambio(self) -> None:
        fila = self.tabla_cambios.currentRow()
        cambio = self._cambios[fila] if 0 <= fila < len(self._cambios) else None
        self._volver_a.setEnabled(bool(cambio) and self._reactivar.isHidden()
                                  and cambio.accion in ("corregir", "recuperar")
                                  and (cambio.campo in personas.CAMPOS
                                       or (cambio.campo == "numero" and cambio.anterior is not None)))

    # --- Personas parecidas ---

    def _para_comparar(self) -> DatosPersona | None:
        """Lo escrito, listo para buscar parecidas. None si la fecha todavía no se entiende."""
        datos = self._escrito()
        try:
            nacimiento = self.campos["nacimiento"].valor()
        except ValueError:
            return None
        return DatosPersona(datos["nombres"], datos["apellidos"], nacimiento,
                            {t: datos[f"documento {t}"] for t in self.documentos},
                            datos["telefono"], datos["encargado_telefono"], datos["correo"])

    def _halladas(self, datos: DatosPersona) -> list:
        return [p for p in personas.parecidas(self._base, datos, self._id)
                if p.id not in self._no_son or p.caso.impide_guardar]

    def buscar_parecidas(self) -> None:
        """Avisa mientras se escribe, sin esperar a «Guardar»."""
        datos = self._para_comparar() if self._identidad_cambio() else None
        halladas = self._halladas(datos) if datos else []
        self._parecidas.setVisible(bool(halladas))
        if halladas:
            mas = f" y {len(halladas) - 1} más" if len(halladas) > 1 else ""
            self._texto_parecidas.setText(f"Ya está registrada una persona parecida: {halladas[0].nombre}{mas}. {halladas[0].caso.value}.")

    def _al_comparar(self) -> None:
        datos = self._para_comparar()
        halladas = self._halladas(datos) if datos else []
        if halladas:
            self._resolver_parecidas(halladas)
        self.buscar_parecidas()

    def _identidad_cambio(self) -> bool:
        """Solo se buscan parecidos si cambió algo que identifica a la persona."""
        claves = ("nombres", "apellidos", "nacimiento", *(f"documento {t}" for t in self.documentos))
        ahora = self._escrito()
        return any(ahora[c] != self._original[c] for c in claves)

    def _resolver_parecidas(self, halladas) -> str:
        """Compara lado a lado. Devuelve «misma» si ya se guardó en el otro registro, «otra» o vacío."""
        impide = any(p.caso.impide_guardar for p in halladas)
        escrito = self._escrito()
        nacimiento = self.campos["nacimiento"].valor()
        escrito["nacimiento"] = nacimiento.isoformat() if nacimiento else None
        escrito = {c: escrito[c] for c in (*personas.CAMPOS, *(f"documento {t}" for t in self.documentos))}
        ventana = DialogoComparar(
            self, self._base, escrito, [(p.id, p.caso.value) for p in halladas],
            titulo="Posible ficha repetida",
            explicacion="Ese número de documento ya pertenece a otra ficha, por lo que no se puede repetir. Si es la "
                        "misma persona, elija en cada línea el dato que se conservará. Si no lo es, vuelva a la "
                        "ficha y corrija el número."
            if impide else "Ya existe una ficha parecida. Si es la misma persona, elija en cada línea el dato que se "
                           "conservará y se actualizará la ficha existente.",
            nombre_izquierda="Datos que escribió", nombre_derecha="Datos ya registrados",
            accion_misma="Es la misma persona: guardar lo elegido", accion_otra="" if impide else "Es otra persona")
        ventana.exec()
        if ventana.decision == "otra":
            self._no_son.update(p.id for p in halladas)
        elif ventana.decision == "misma":
            datos, documentos = ventana.elegidos()
            if self._id:
                personas.unir(self._base, self._id, ventana.persona_id, datos, documentos)
                queda = self._id
            else:
                queda = personas.guardar(self._base, ventana.persona_id, datos, documentos)
            self._terminar_de_guardar(queda, "Se actualizó la ficha que ya existía")
        return ventana.decision

    # --- Guardar ---

    def _escrito(self) -> dict:
        return {clave: leer_control(control) for clave, control in self.campos.items()} | {
            f"documento {t}": c.text() for t, c in self.documentos.items()}

    def _ir_a_datos(self, clave: str) -> None:
        """Deja a la vista el dato que hay que corregir, listo para escribir."""
        self.pestanas.setCurrentIndex(0)
        llevar_a(self.campos[clave], self.campos[clave])

    def sin_guardar(self) -> bool:
        return (self._escrito() != self._original or self.grupo.currentData() is not None
                or self._recibe_notas.isChecked() != self._recibia_notas or self.etiquetas.valor() != self._con_etiquetas)

    def puede_salir(self) -> bool:
        """Si hay algo sin guardar, ofrece guardarlo, descartarlo o seguir editando."""
        if not self.sin_guardar():
            return True
        respuesta = preguntar_guardar(self)
        return self.guardar() if respuesta == "guardar" else respuesta == "salir"

    def guardar(self) -> bool:
        self._completar_estudios()
        resumen = self._para_comparar()
        datos = self._escrito()
        if resumen is None:
            avisar(self, "No se guardó la ficha", f"La fecha de nacimiento «{datos['nacimiento']}» no es válida.",
                   "Escriba el día, el mes y el año, por ejemplo 5/3/2010.")
            self._ir_a_datos("nacimiento")
            return False
        revision = revisar(resumen, date.today())
        if revision.errores:
            avisar(self, "No se guardó la ficha", "Es necesario corregir lo siguiente:", "\n".join(revision.errores))
            self._ir_a_datos("nombres" if not resumen.nombres.strip() else "apellidos" if not resumen.apellidos.strip() else "nacimiento")
            return False
        if self._identidad_cambio() and (halladas := self._halladas(resumen)):
            decision = self._resolver_parecidas(halladas)
            if decision != "otra":
                return decision == "misma"
        datos |= {clave: lugares.municipio_bien_escrito(datos[clave].strip()) for clave in ("municipio", "nacimiento_municipio", "cambio_municipio")}
        posibles = lugares.departamentos_con(datos["municipio"])
        if posibles and datos["departamento"].strip() in lugares.MUNICIPIOS and datos["departamento"].strip() not in posibles:
            revision.avisos.append(f"El municipio {datos['municipio']} no pertenece a {datos['departamento']}, sino a {' o '.join(posibles)}.")
        if revision.avisos and not confirmar(self, "Datos por revisar", "Compruebe estos datos antes de guardar:",
                                             "Guardar de todos modos", "\n".join(f"•  {a}" for a in revision.avisos)):
            return False
        documentos = {t: datos.pop(f"documento {t}") for t in self.documentos}
        datos["nacimiento"] = resumen.nacimiento.isoformat() if resumen.nacimiento else None
        with self._base.transaccion():
            guardada = personas.guardar(self._base, self._id, datos, documentos)
            establecimientos.anotar(self._base, datos["establecimiento"], self._recibe_notas.isChecked())
            etiquetas.poner(self._base, "persona", guardada, self.etiquetas.valor())
        self._terminar_de_guardar(guardada, "Se guardó la ficha")
        return True

    def _terminar_de_guardar(self, persona_id: str, mensaje: str) -> None:
        """Hace la inscripción elegida, si la hay, y muestra la ficha como quedó."""
        grupo_id = self.grupo.currentData()
        if grupo_id and acciones.inscribir(self, self._base, persona_id, grupo_id):
            mensaje += f" y se inscribió a la persona en el grupo {self.grupo.currentText().split(':')[0]}"
        self.cargar(persona_id)
        self.hecho.emit(mensaje)

    # --- Otras acciones ---

    def _al_pedir_planilla(self) -> None:
        """Sale con lo guardado: si hay algo sin guardar, primero lo pregunta."""
        if self.puede_salir():
            DialogoInscripcion(self, self._base, [self._id]).exec()

    def _al_volver_a(self) -> None:
        cambio = self._cambios[self.tabla_cambios.currentRow()]
        if self.puede_salir():
            personas.volver_a(self._base, cambio)
            self.cargar(self._id)
            self.pestanas.setCurrentIndex(2)

    def _al_anular(self) -> None:
        persona_id = self._id
        if acciones.anular(self, self._base, [persona_id]):
            self.cargar(persona_id)
            self.deshacible.emit("Se anuló la ficha", lambda: self._deshacer_anulacion(persona_id))

    def _deshacer_anulacion(self, persona_id: str) -> None:
        personas.reactivar(self._base, persona_id)
        if self._id == persona_id and not self.isHidden():
            self.cargar(persona_id)

    def _al_reactivar(self) -> None:
        personas.reactivar(self._base, self._id)
        self.cargar(self._id)
        self.hecho.emit("Se reactivó la ficha")

    def _al_unir(self) -> None:
        queda = self._id
        if self.puede_salir() and (repetida := acciones.unir(self, self._base, queda)):
            self.cargar(queda)
            self.deshacible.emit("Se unieron las dos fichas", lambda: self._deshacer_union(queda, repetida))

    def _deshacer_union(self, queda: str, repetida: str) -> None:
        personas.reactivar(self._base, repetida)
        if self._id == queda and not self.isHidden():
            self.cargar(queda)


def _rotulo(nombre: str) -> QLabel:
    """Todos miden lo mismo, para que los campos queden alineados en toda la ficha."""
    rotulo = QLabel(nombre)
    rotulo.setMinimumWidth(215)
    return rotulo


class DialogoCursoExterno(DialogoCorto):
    """Un curso que la persona aprobó en otro centro."""

    def __init__(self, padre, base, persona_id: str, actual: certificados.CursoExterno | None):
        super().__init__(padre, "Curso aprobado en otro centro", "Guardar" if actual else "Agregar", 560)
        self._base, self._persona, self._actual = base, persona_id, actual
        self.curso = ListaEscribible(certificados.usados(base, "curso"), revisa=TEXTO)
        self.centro = ListaEscribible(certificados.usados(base, "centro"), revisa=NOMBRES)
        self.curso.setEditText(actual.curso if actual else "")
        self.centro.setEditText(actual.centro if actual else "")
        self.anio = Campo(str(actual.anio or "") if actual else "", placeholderText="Opcional, por ejemplo 2025")
        self.anio.setMaximumWidth(230)
        self.detalle = Campo(actual.detalle if actual else "", placeholderText="Opcional, por ejemplo el número del certificado", revisa=TEXTO)
        self.formulario.addRow("Curso", con_explicacion(self.curso, DATOS["curso_externo"]))
        for nombre, control in (("Centro que lo certificó", self.centro), ("Año en que lo aprobó", self.anio), ("Detalle", self.detalle)):
            self.formulario.addRow(nombre, control)
        self.curso.setFocus()  # se empieza a escribir ahí, no en el botón

    def revisar(self) -> None:
        escrito = self.anio.text().strip()
        if escrito and not (escrito.isdecimal() and 1950 <= int(escrito) <= date.today().year + 1):
            raise ValueError("Escriba el año con cuatro cifras, por ejemplo 2025.")
        certificados.guardar(self._base, self._persona, certificados.CursoExterno(
            self.curso.currentText(), self.centro.currentText(), int(escrito) if escrito else None, self.detalle.text(),
            self._actual.id if self._actual else None))


class DialogoFicha(QDialog):
    """Registra a una persona sin salir de donde se está. Al aceptar, «persona_id» es la que se guardó."""

    def __init__(self, padre, base, version: str = ""):
        super().__init__(padre)
        self.setWindowTitle("Registrar persona")
        pantalla = self.screen().availableGeometry()
        self.resize(min(880, pantalla.width() - 60), min(820, pantalla.height() - 60))
        self.ficha = Ficha(base)
        self.ficha.cargar(None)
        if version:
            self.ficha._poner_version(version)
        self.ficha.ocultar_inscripcion()
        zona = QScrollArea()
        zona.setWidgetResizable(True)
        zona.setWidget(self.ficha)
        columna = QVBoxLayout(self)
        columna.addWidget(self.ficha.barra)
        columna.addWidget(zona)
        self.ficha.volver.setText("← Volver")
        self.persona_id: str | None = None
        self.ficha.salir.connect(super().reject)
        self.ficha.hecho.connect(self._al_guardar)

    def _al_guardar(self, _mensaje: str) -> None:
        self.persona_id = self.ficha.persona_id
        self.accept()

    def reject(self) -> None:
        if self.ficha.puede_salir() and self.persona_id is None:
            super().reject()

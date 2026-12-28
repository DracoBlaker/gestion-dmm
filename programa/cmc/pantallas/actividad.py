"""Una actividad: qué se hizo, cuándo y dónde, quiénes asistieron y qué lo comprueba.

Todo se cambia en la pantalla y se guarda junto con «Guardar actividad».
"""

import copy
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFrame, QHBoxLayout, QMenu, QPushButton, QVBoxLayout, QWidget,
)

from cmc.datos import actividades, archivos, borradores, consultas, historial, informes, oficinas, programas
from cmc.datos.actividades import Actividad, Adjunto, Fecha as FechaDeActividad
from cmc.datos.base import nuevo_id
from cmc.documentos.imagenes import ver
from cmc.documentos.paquete import ErrorDePlantilla
from cmc.pantallas.adjuntar import FOTOS, HOJAS, TarjetaDeArchivos, Tira, explicar_fallas
from cmc.pantallas.asistentes import DialogoAsistentes
from cmc.pantallas.importar import DialogoImportar
from cmc.pantallas.ayudas import DATOS
from cmc.pantallas.controles import (
    Columnas, EnRenglones, Hora, Lista, ListaEscribible, Numero, Opciones, TablaMarcable, alto_de_tabla, boton_para_marcar, con_menu,
    despues, elegidas, etiquetar, llenar, poner_visible, tabla,
)
from cmc.pantallas.elegir_fechas import CalendarioChico
from cmc.pantallas.escritura import Campo, Fecha, Redaccion
from cmc.pantallas.etiquetas import Etiquetas
from cmc.pantallas.enlazados import Enlazados
from cmc.pantallas.piezas import (
    DialogoCorto, DocumentosDelMes, Interrogante, abrir, avisar, boton_mas, con_explicacion, confirmar, desplegar, llevar_a, momento_en_texto, preguntar_guardar, recordatorio,
    tarjeta, texto,
)
from cmc.pantallas.publico import PublicosEnPantalla, leer_numero
from cmc.reglas import actividades as reglas
from cmc.reglas import calendario
from cmc.tareas.emitir import emitir_planilla_de_actividad
from cmc.tareas.ortografia import NOMBRES, TEXTO

AYUDA_DE_FORMA = {
    "cantidad": "Úsela cuando no tiene los nombres: una feria, una jornada o una charla abierta. Escriba cuántas personas llegaron, "
                "exacta o aproximada, o detalle las mujeres y los hombres y el sistema las suma. La planilla se crea vacía, para firmar. Si después consigue los nombres, cambie a "
                "«Lista de asistentes»: la cantidad no se pierde.",
    "lista": "Úsela cuando sabe quiénes llegaron, aunque no estén en ningún grupo. Con «Agregar asistentes» se eligen del registro o se "
             "registran. La planilla sale con sus nombres. Cada persona se cuenta una vez, aunque asista a varias fechas, y la "
             "actividad aparece en su ficha.",
    "grupos": "Úsela cuando participó un grupo completo del proyecto. Marque los grupos: el sistema cuenta a las personas inscritas en "
              "la fecha de la actividad y la planilla sale con sus nombres. Si solo llegó una parte del grupo, use «Lista de asistentes».",
}


def cuando(f: FechaDeActividad) -> str:
    return f"{f.dia:%d/%m/%Y}" + (f" al {f.hasta:%d/%m/%Y}" if f.hasta else "")


def horario(f: FechaDeActividad) -> str:
    return " a ".join(calendario.hora_en_texto(h) for h in (f.inicio, f.fin) if h)


def numero(valor: int | None) -> str:
    return "" if valor is None else str(valor)


class Faltante(QFrame):
    """Junto a un dato que falta: lo dice y permite aceptar que no consta."""

    cambio = Signal(str, bool)

    def __init__(self, clave: str):
        super().__init__(objectName="faltante")
        self._nombre = reglas.DATOS[clave]
        fila = QHBoxLayout(self)
        fila.setContentsMargins(12, 6, 12, 6)
        self._texto = texto("")
        self.casilla = QCheckBox("No consta: ya no se puede conseguir")
        fila.addWidget(self._texto, 1)
        fila.addWidget(self.casilla)
        self.casilla.toggled.connect(lambda si: self.cambio.emit(clave, si))

    def mostrar(self, falta: bool, no_consta: bool) -> None:
        self.casilla.blockSignals(True)
        self.casilla.setChecked(no_consta)
        self.casilla.blockSignals(False)
        self._texto.setText("En los informes se escribirá «No consta»." if no_consta else f"Falta {self._nombre}. Lo piden los informes.")
        poner_visible(self, falta)


class Editor(QWidget):
    salir = Signal()
    hecho = Signal(str)
    completa = Signal()   # se guardó y no le falta ningún dato mínimo
    pide_ficha = Signal(str)
    deshacible = Signal(str, object)   # lo que se quitó, y cómo revertirlo
    se_volvio_proyecto = Signal(str)

    CREAR = "Crear planilla de la actividad…"

    def __init__(self, base):
        super().__init__()
        self._base = base
        self.a, self._original = Actividad(), None
        self._borrador_id, self._borrador_anotado = nuevo_id(), None
        self._cargando, self._con_avisos = False, False  # los avisos de lo que falta aparecen al guardar por primera vez
        self.faltantes = {clave: Faltante(clave) for clave in reglas.DATOS}
        for faltante in self.faltantes.values():
            faltante.cambio.connect(self._al_no_consta)
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(16)
        self.barra = QWidget()  # la página la deja fija arriba
        encima = QVBoxLayout(self.barra)
        encima.setContentsMargins(0, 0, 0, 0)
        arriba = QHBoxLayout()
        self.regreso = volver = QPushButton("← Volver a actividades")
        volver.clicked.connect(lambda: self.puede_salir() and self.salir.emit())
        self._nombre = texto("", "seccion")
        self._codigo, self._sobre_codigo = texto("", "ayuda"), Interrogante(DATOS["actividad_codigo"])
        self._codigo.setWordWrap(False)
        arriba.addWidget(volver)
        arriba.addWidget(self._nombre, 1)
        arriba.addWidget(self._codigo)
        arriba.addWidget(self._sobre_codigo)
        guardar = QPushButton("Guardar actividad", objectName="principal")
        guardar.clicked.connect(lambda: self.guardar())
        self._mas = boton_mas(lambda: [("Historial de cambios…", self.ver_historial if self.a.id else None),
                                       ("Convertir en proyecto…", self.convertir if self.a.id and not self.a.programa_id else None)])
        arriba.addWidget(self._mas)
        arriba.addWidget(guardar)
        encima.addLayout(arriba)
        columna.addWidget(self.barra)
        self._minimos = texto("", "aviso")
        self._minimos.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self._minimos.linkActivated.connect(self._ir_a_lo_que_falta)
        columna.addWidget(self._minimos)
        partes = {"Datos y fechas": self._crear_datos(), "Personas": self._crear_personas(), "Fotos": self._crear_fotos(),
                  "Planillas firmadas": self._crear_hojas()}
        self.documentos = DocumentosDelMes(base, "actividad", self.CREAR, self.crear_planilla)
        partes["Planillas creadas"] = self.documentos
        self.enlazados = Enlazados(base, "actividad", "Documentos de la actividad")
        partes["Documentos"] = self.enlazados
        self.enlazados.hecho.connect(self.hecho)
        self._abiertas: set[str] = set()     # las que se agregaron con «Agregar otra parte»
        self.otra_parte = QPushButton("Agregar otra parte  ▾")
        self.otra_parte.setToolTip("Personas, fotos o planillas firmadas, si esta actividad también las necesita")
        self.otra_parte.clicked.connect(lambda: desplegar(self.otra_parte, [(p, lambda p=p: self.abrir_parte(p)) for p in self._por_agregar()]))
        enlaces = EnRenglones()
        enlaces.addWidget(texto("Ir a:", "ayuda"))
        self._enlaces = {}
        for nombre, parte in partes.items():
            self._enlaces[nombre] = QPushButton(nombre, objectName="enlace")
            self._enlaces[nombre].clicked.connect(lambda _=False, n=nombre: self.ir_a(n))
            enlaces.addWidget(self._enlaces[nombre])
        encima.addLayout(enlaces)
        self._partes = partes
        for parte in partes.values():
            columna.addWidget(parte)
        columna.addWidget(self.otra_parte, alignment=Qt.AlignmentFlag.AlignLeft)
        self._cada_poco = QTimer(self, interval=5000)
        self._cada_poco.timeout.connect(self.anotar_borrador)
        self._cada_poco.start()

    def ir_a(self, parte: str) -> None:
        """«parte» es uno de los nombres de «Ir a»."""
        llevar_a(self._partes[parte])

    # --- Por si se va la luz ---

    def anotar_borrador(self) -> None:
        """Deja en la base lo que falta guardar. Cuando ya no falta nada, lo quita."""
        escrita = self._escrito() if self._original is not None else None
        if escrita is not None and not self.isHidden() and escrita != self._original:
            if escrita != self._borrador_anotado:
                borradores.ABIERTOS.add(self._borrador_id)
                borradores.anotar(self._base, self._borrador_id, escrita)
                self._borrador_anotado = escrita
        elif self._borrador_anotado is not None:
            borradores.descartar(self._base, self._borrador_id)
            self._borrador_anotado = None

    # --- Deshacer ---

    def _quitando(self, mensaje: str) -> None:
        """Se llama antes de quitar algo: recuerda cómo estaba y ofrece deshacerlo."""
        editada, antes = self._borrador_id, copy.deepcopy(self.a)

        def volver() -> bool:
            if self._borrador_id != editada or self.isHidden():  # ya se cerró o se abrió otra actividad
                return False
            for parte in ("fechas", "asistentes", "publicos", "adjuntos"):
                setattr(self.a, parte, getattr(antes, parte))
            self._mostrar_fechas()
            self._mostrar_publicos()
            self._mostrar_fotos()
            return True

        self.deshacible.emit(mensaje, volver)

    @staticmethod
    def _fila(*botones) -> EnRenglones:
        fila = EnRenglones()
        for boton in botones:
            fila.addWidget(boton)
        return fila

    # --- Datos y fechas ---

    def _crear_datos(self) -> QWidget:
        """Primero el estado, porque de él depende cómo se pregunta todo lo demás."""
        marco, interior = tarjeta()
        interior.addWidget(texto("Datos de la actividad", "seccion"))
        self._falta_obligatorio = texto("", "error")
        self._falta_obligatorio.hide()
        interior.addWidget(self._falta_obligatorio)
        self.planificada = Opciones([("Ya se realizó", False), ("En planificación", True)])
        self.clase = Opciones([(nombre, clave) for clave, nombre in reglas.CLASES.items()])
        self.titulo = Campo(revisa=TEXTO)
        self.descripcion = Redaccion(self._base, 90)
        self.lugar = ListaEscribible(revisa=NOMBRES)
        self.lugar.lineEdit().setPlaceholderText("Salón, escuela, aldea o barrio")
        self.tipo = ListaEscribible(revisa=TEXTO)
        self.tipo.lineEdit().setPlaceholderText("Opcional. Elija uno o escriba otro")
        self.recursos = Campo(revisa=TEXTO, placeholderText="Lo que hace falta. Por ejemplo: cañonera, 30 sillas, refacción")
        self.vehiculo = QCheckBox("Necesita vehículo")
        self.programa = Lista()
        self.oficina = ListaEscribible(revisa=TEXTO)
        self.oficina.lineEdit().setPlaceholderText("Oficina a cargo")
        self.informe = Lista()
        self.etiquetas = Etiquetas(self._base, "actividad")
        self._de_quien_es = texto("", "ayuda")
        self.total = Campo()
        self.total.setFixedWidth(170)
        self.estimada = Opciones([("Exacta", False), ("Aproximada", True)])
        self._cantidad = QWidget()
        fila = QHBoxLayout(self._cantidad)
        fila.setContentsMargins(0, 0, 0, 0)
        for pieza in (self.total, Interrogante(DATOS["actividad_total"]), self.estimada):
            fila.addWidget(pieza)
        fila.addStretch()
        self._rotulos = {clave: texto("") for clave in ("titulo", "descripcion", "personas")}
        for rotulo in self._rotulos.values():
            rotulo.setWordWrap(False)
        self._formulario = formulario = Columnas(2)
        formulario.agregar("Estado", con_explicacion(self.planificada, DATOS["actividad_estado"]), True)
        formulario.agregar("Qué se planifica", self.clase, True)
        formulario.agregar("Tipo de actividad", self.tipo)
        formulario.agregar(self._rotulos["titulo"], self.titulo)
        formulario.agregar(self._rotulos["descripcion"], self.descripcion, True)
        formulario.agregar(self.faltantes["descripcion"])
        formulario.agregar("Lugar", self.lugar)
        formulario.agregar("Proyecto", self.programa)
        formulario.agregar("Oficina", self.oficina)
        formulario.agregar("Informe mensual", self.informe)
        formulario.agregar(self.faltantes["lugar"])
        formulario.agregar("Recursos", self.recursos)
        formulario.agregar("Transporte", self.vehiculo)
        formulario.agregar(self._de_quien_es)
        formulario.agregar("Etiquetas", self.etiquetas, True)
        interior.addWidget(formulario)
        self.tipo.editTextChanged.connect(self._segun_tipo)
        self.oficina.editTextChanged.connect(self._segun_oficina)
        self.planificada.cambio.connect(self._segun_estado)
        self.clase.cambio.connect(self._segun_estado)
        for control in (self.titulo, self.descripcion, self.total):
            control.textChanged.connect(self._revisar_minimos)
        self.total.textChanged.connect(self._segun_cantidades)
        self.lugar.editTextChanged.connect(self._revisar_minimos)
        self.programa.currentIndexChanged.connect(self._segun_programa)
        interior.addWidget(texto("Fechas", "seccion"))
        self.fechas = tabla(["Fecha", "Horario", "Observaciones", "Lugar", "Personas"], anchas=("Lugar", "Observaciones"))
        self._sin_fechas = texto("", "ayuda")
        interior.addWidget(self.fechas)
        interior.addWidget(self._sin_fechas)
        agregar = QPushButton("Agregar fecha…")
        agregar.setToolTip("Un solo día, o un período de varios días, semanas o meses")
        self._cambiar_fecha, self._quitar_fecha = QPushButton("Editar…"), QPushButton("Quitar")
        interior.addWidget(recordatorio(self.fechas, "«Editar» y «Quitar»"))
        interior.addLayout(self._fila(agregar, self._cambiar_fecha, self._quitar_fecha))
        self._aviso_meses = texto("Las fechas son de meses distintos. Para que el informe de cada mes lleve su cantidad, edite cada fecha y "
                                  "anote cuántas personas llegaron ese día.", "ayuda")
        interior.addWidget(self._aviso_meses)
        interior.addWidget(self.faltantes["fecha"])
        agregar.clicked.connect(lambda: self._editar_fecha(None))
        self._cambiar_fecha.clicked.connect(lambda: self._editar_fecha(self.fechas.currentRow()))
        self._quitar_fecha.clicked.connect(lambda: self._al_quitar_fecha(self.fechas.currentRow()))
        self.fechas.cellDoubleClicked.connect(lambda fila, _: self._editar_fecha(fila))
        con_menu(self.fechas, lambda fila: [("Editar…", lambda: self._editar_fecha(fila)),
                                            ("Quitar", lambda: self._al_quitar_fecha(fila))])
        return marco

    def _segun_estado(self) -> None:
        """Pregunta lo que ya pasó o lo que se espera. De lo que todavía no se hace no se piden fotos ni planillas firmadas."""
        planes, proyecto = self.planificada.valor(), self.clase.valor() == "proyecto"
        proyecto = planes and proyecto
        self._formulario.mostrar(self.clase, planes)
        for control in (self.recursos, self.vehiculo):   # salen en la planificación; en lo ya realizado, solo si se anotaron
            self._formulario.mostrar(control, planes or bool(self.a.recursos or self.a.vehiculo))
        self._mostrar_partes()
        self._rotulos["titulo"].setText("Nombre del proyecto" if proyecto else "Nombre")
        self.titulo.setPlaceholderText("Por ejemplo: Escuela de música" if proyecto else "Por ejemplo: Taller de uso seguro de internet")
        self._rotulos["descripcion"].setText("Qué se planea hacer" if planes else "Qué se hizo")
        self.descripcion.setPlaceholderText("Opcional por ahora: el objetivo, lo que se necesita y quién lo dará." if planes else
                                            "Lo que se hizo, con qué fin y quién lo dio. Este texto va en los informes.")
        self._rotulos["personas"].setText("Cantidad de personas que se esperan" if planes else "Cantidad de personas que llegaron")
        self._sin_fechas.setText("Agregue cuándo se hará, si ya se sabe. Puede ser un solo día o un período." if planes else
                                 "Agregue cuándo se hizo. Puede ser un solo día o un período de varios días, semanas o meses.")
        self._titulo_personas.setText("Público que se espera" if planes else "Público que llegó")
        self._sobre_personas.setText("Es opcional. Puede cambiarlo después sin perder lo escrito." if planes else
                                     "Elija según lo que sabe de quienes llegaron. Puede cambiarlo después sin perder lo escrito.")
        self._ayuda_publicos.setText("Diga qué tipo de personas " + ("se esperan" if planes else "llegaron")
                                     + ". Con la cantidad de arriba basta. Si sabe cuántas mujeres y hombres, detállelo y esa cantidad se suma sola.")
        self._revisar_minimos()

    # --- Qué partes se ven ---

    def _del_tipo(self) -> reglas.Tipo:
        return reglas.TIPOS.get(self._tipo_escrito(), reglas.SIN_TIPO)

    def _tipo_escrito(self) -> str:
        return " ".join(self.tipo.currentText().split())

    def _con_datos(self) -> set[str]:
        a, escrito = self.a, self.total.text().strip()
        return {parte for parte, hay in (("Personas", escrito or a.personas or a.publicos or self.grupos.marcadas), ("Fotos", self._de_clase(True)),
                                         ("Planillas firmadas", self._de_clase(False))) if hay}

    def _se_ven(self) -> set[str]:
        """Las que propone su tipo, las que ya tienen algo y las que se agregaron. De lo que no se ha hecho no se proponen archivos."""
        propuestas = set(self._del_tipo().partes) - ({"Fotos", "Planillas firmadas"} if self.planificada.valor() else set())
        return propuestas | self._con_datos() | self._abiertas

    def _por_agregar(self) -> list[str]:
        return [p for p in ("Personas", "Fotos", "Planillas firmadas") if p not in self._se_ven()]

    def _mostrar_partes(self) -> None:
        se_ven = self._se_ven()
        for parte in ("Personas", "Fotos", "Planillas firmadas"):
            poner_visible(self._partes[parte], parte in se_ven)
            poner_visible(self._enlaces[parte], parte in se_ven)
        poner_visible(self.otra_parte, bool(self._por_agregar()))

    def abrir_parte(self, parte: str) -> None:
        self._abiertas.add(parte)
        self._mostrar_partes()
        self.ir_a(parte)

    def _segun_tipo(self) -> None:
        if not self._cargando:
            self._mostrar_partes()
            self._revisar_minimos()

    # --- De quién es ---

    def _segun_programa(self) -> None:
        programa = self._programas.get(self.programa.currentData())
        self._formulario.mostrar(self.oficina, programa is None)
        self._de_quien_es.setText(f"Es de la oficina «{programa.oficina}», la de su proyecto. Para pasarla a otra oficina, elija otro proyecto o «Ninguno: es de una oficina»."
                                  if programa and programa.oficina else "")
        self._formulario.mostrar(self._de_quien_es, bool(programa and programa.oficina))
        self._llenar_informes()
        self._mostrar_grupos()

    def _segun_oficina(self) -> None:
        if not self._cargando:
            self._llenar_informes()

    def _llenar_informes(self) -> None:
        """El que le toca por su proyecto o su oficina, y los demás. Con uno solo no se pregunta."""
        todos, elegido = informes.todos(self._base), self.informe.currentData() if self.informe.count() else self.a.informe_id
        programa = self._programas.get(self.programa.currentData())
        oficina = " ".join(self.oficina.currentText().split())
        suyo = (next((i for i in todos if i.id == programa.informe_id), None) if programa else next((i for i in todos if i.oficina == oficina), None))
        self.informe.blockSignals(True)
        self.informe.clear()
        self.informe.addItem(f"El que le corresponde: {suyo.con_snip}" if suyo else "Ninguno", None)
        for i in todos:
            if i is not suyo:
                self.informe.addItem(i.con_snip, i.id)
        self.informe.setCurrentIndex(max(0, self.informe.findData(elegido)))
        self.informe.blockSignals(False)
        self._formulario.mostrar(self.informe, self.informe.count() > 2 or (self.informe.count() > 1 and suyo is None))

    def _editar_fecha(self, fila: int | None, periodo: bool = False, parecida: FechaDeActividad | None = None) -> None:
        actual = self.a.fechas[fila] if fila is not None else None
        anterior = parecida or (self.a.fechas[-1] if self.a.fechas else None)
        hay_otra = len(self.a.fechas) > (1 if actual else 0)
        ventana = DialogoFecha(self, self._base, actual, periodo or bool(actual and actual.hasta), anterior, self._lugar_escrito(), hay_otra)
        if not ventana.exec():
            return
        if actual:
            self.a.fechas[fila] = ventana.fecha
        else:
            self.a.fechas += ventana.fechas
        self.a.fechas.sort(key=lambda f: (f.dia, f.inicio is None, f.inicio))
        self._mostrar_fechas()

    def _lugar_escrito(self) -> str:
        return " ".join(self.lugar.currentText().split())

    def _es_de_la_actividad(self, lugar: str) -> bool:
        """Si el lugar de una fecha es el mismo de la actividad, el que se cargó o el que ya se corrigió."""
        return lugar in ("", self.a.lugar, self._lugar_escrito())

    def _al_quitar_fecha(self, fila: int) -> None:
        f = self.a.fechas[fila]
        asistieron = len(self.a.asistentes.get(f.id, ()))
        if asistieron and not confirmar(self, "Quitar fecha", f"La fecha {cuando(f)} tiene {asistieron} asistentes en la lista.",
                                        "Quitar la fecha", "Las personas siguen en el registro, pero dejan de aparecer en esta actividad.", quita=True):
            return
        self._quitando("Se quitó la fecha")
        self.a.fechas.pop(fila)
        self.a.asistentes.pop(f.id, None)
        for adjunto in self.a.adjuntos:
            if adjunto.fecha_id == f.id:
                adjunto.fecha_id = None
        self._mostrar_fechas()

    def _mostrar_fechas(self) -> None:
        hay = bool(self.a.fechas)
        propios = ["" if self._es_de_la_actividad(f.lugar) else f.lugar for f in self.a.fechas]
        llenar(self.fechas, ((cuando(f), horario(f), f.observaciones, lugar, numero(f.personas)) for f, lugar in zip(self.a.fechas, propios)))
        # Solo se ven si alguna fecha tuvo un lugar o una cantidad distintos de los de la actividad.
        self.fechas.setColumnHidden(3, not any(propios))
        self.fechas.setColumnHidden(4, all(f.personas is None for f in self.a.fechas))
        self.fechas.setFixedHeight(alto_de_tabla(self.fechas, min(len(self.a.fechas), 8)))
        poner_visible(self.fechas, hay)
        poner_visible(self._sin_fechas, not hay)
        if hay:
            self.fechas.selectRow(0)
        for boton in (self._cambiar_fecha, self._quitar_fecha):
            boton.setEnabled(hay)
        elegida = self.dia_de_lista.currentData()
        self.dia_de_lista.blockSignals(True)
        self.dia_de_lista.clear()
        for f in self.a.fechas:
            self.dia_de_lista.addItem(" ".join(filter(None, (cuando(f), horario(f)))), f.id)
        self.dia_de_lista.setCurrentIndex(max(0, self.dia_de_lista.findData(elegida)))
        self.dia_de_lista.blockSignals(False)
        for pieza in (self._rotulo_dia, self.dia_de_lista):
            poner_visible(pieza, len(self.a.fechas) > 1)
        self._mostrar_asistentes()
        self._mostrar_hojas()

    # --- Personas atendidas ---

    def _crear_personas(self) -> QWidget:
        marco, interior = tarjeta()
        self._titulo_personas = texto("", "seccion")
        interior.addWidget(self._titulo_personas)
        fila = QHBoxLayout()
        self._rotulos["personas"].setObjectName("")
        fila.addWidget(self._rotulos["personas"])
        fila.addWidget(self._cantidad, 1)
        interior.addLayout(fila)
        interior.addWidget(self.faltantes["personas"])
        self._sobre_personas = texto("", "ayuda")
        interior.addWidget(self._sobre_personas)
        self.forma = Opciones([(nombre, clave) for clave, nombre in reglas.FORMAS.items()])
        self._ayuda_forma = texto("", "ayuda")
        interior.addWidget(self.forma)
        interior.addWidget(self._ayuda_forma)

        self._zona_lista = self._crear_lista()
        self._zona_grupos = self._crear_grupos()
        self._zona_desglose = self._crear_desglose()
        for zona in (self._zona_desglose, self._zona_lista, self._zona_grupos):
            interior.addWidget(zona)
        self._diferencia = QWidget(objectName="aviso")
        columna = QVBoxLayout(self._diferencia)
        self._texto_diferencia = texto("")
        self.reporta = Opciones([("La de la lista", "lista"), ("La cantidad escrita", "escrita")])
        columna.addWidget(self._texto_diferencia)
        columna.addWidget(self.reporta)
        interior.addWidget(self._diferencia)
        self.forma.cambio.connect(self._segun_forma)
        self.reporta.cambio.connect(self._segun_cantidades)
        return marco

    @staticmethod
    def _zona() -> tuple[QWidget, QVBoxLayout]:
        zona = QWidget()
        columna = QVBoxLayout(zona)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(10)
        return zona, columna

    def _crear_lista(self) -> QWidget:
        zona, columna = self._zona()
        fila = QHBoxLayout()
        self._rotulo_dia = texto("Asistentes del")
        self._rotulo_dia.setWordWrap(False)
        self.dia_de_lista = Lista()
        self._cuantos = texto("", "ayuda")
        fila.addWidget(self._rotulo_dia)
        fila.addWidget(self.dia_de_lista)
        fila.addWidget(self._cuantos, 1)
        columna.addLayout(fila)
        self.asistentes = tabla(["Nombre", "Edad", "Sexo", "Municipio"], anchas=("Nombre",), varias=True)
        columna.addWidget(self.asistentes)
        agregar = QPushButton("Agregar asistentes…")
        self._ficha, self._quitar_asistentes = QPushButton("Editar su ficha"), QPushButton("Quitar de la lista")
        columna.addWidget(recordatorio(self.asistentes, "«Editar su ficha» y «Quitar de la lista»"))
        traer = QPushButton("Importar personas…")
        traer.setToolTip("Agrega a todas las personas de una lista o de la planilla llena en Excel")
        columna.addLayout(self._fila(agregar, traer, self._ficha, self._quitar_asistentes))
        agregar.clicked.connect(lambda: self._agregar_asistentes())
        traer.clicked.connect(self._al_importar)
        self._ficha.clicked.connect(self._abrir_ficha)
        self._quitar_asistentes.clicked.connect(self._al_quitar_asistentes)
        self.dia_de_lista.currentIndexChanged.connect(self._mostrar_asistentes)
        self.asistentes.itemSelectionChanged.connect(self._segun_asistentes)
        self.asistentes.cellDoubleClicked.connect(lambda *_: self._abrir_ficha())
        con_menu(self.asistentes, lambda _: [
            ("Editar su ficha", self._abrir_ficha if self._ficha.isEnabled() else None),
            ("Quitar de la lista", self._al_quitar_asistentes)])
        return zona

    def _mostrar_asistentes(self) -> None:
        self._vistos = actividades.datos_de_personas(self._base, self.a.asistentes.get(self.dia_de_lista.currentData(), ()))
        dia = next((f.dia for f in self.a.fechas if f.id == self.dia_de_lista.currentData()), None)
        llenar(self.asistentes, (
            (p["nombre"], str(calendario.edad(p["nacimiento"], dia)) if p["nacimiento"] else "",
             {"M": "Hombre", "F": "Mujer"}.get(p["sexo"], ""), p["municipio"] or "") for p in self._vistos))
        self.asistentes.setFixedHeight(alto_de_tabla(self.asistentes, min(len(self._vistos), 10)))
        poner_visible(self.asistentes, bool(self._vistos))
        distintas = len(self.a.personas)
        cuantos = "1 persona" if len(self._vistos) == 1 else f"{len(self._vistos)} personas" if self._vistos else "Todavía no hay nadie en la lista"
        self._cuantos.setText(cuantos + (f". En todas las fechas: {distintas} personas distintas." if len(self.a.fechas) > 1 else "."))
        self._segun_asistentes()
        self._segun_cantidades()

    def _segun_asistentes(self) -> None:
        cuantos = len(elegidas(self.asistentes))
        self._ficha.setEnabled(cuantos == 1)
        self._quitar_asistentes.setEnabled(cuantos > 0)

    def _agregar_asistentes(self, hoja: Adjunto | None = None) -> None:
        if not self.a.fechas:
            avisar(self, "Falta la fecha", "Agregue primero la fecha de la actividad.", "La lista de asistentes es de cada fecha.")
            return
        fecha_id = hoja.fecha_id if hoja and hoja.fecha_id else self.dia_de_lista.currentData()
        f = next(f for f in self.a.fechas if f.id == fecha_id)
        ya_estan = self.a.asistentes.get(fecha_id, [])
        ventana = DialogoAsistentes(self, self._base, cuando(f), set(ya_estan), archivos.ubicacion(hoja.imagen) if hoja else None)
        if hoja:
            ventana.terminada.setChecked(hoja.digitalizada)
        if not ventana.exec():
            return
        self.a.asistentes[fecha_id] = [*ya_estan, *sorted(ventana.elegidas)]
        if hoja:
            hoja.digitalizada = ventana.terminada.isChecked()
            hoja.fecha_id = fecha_id
        if ventana.elegidas:
            self.forma.poner("lista")
        self.dia_de_lista.setCurrentIndex(self.dia_de_lista.findData(fecha_id))
        self._mostrar_asistentes()
        self._mostrar_hojas()

    def _al_importar(self) -> None:
        if not self.a.fechas:
            avisar(self, "Falta la fecha", "Agregue primero la fecha de la actividad.", "La lista de asistentes es de cada fecha.")
            return
        fecha_id = self.dia_de_lista.currentData()
        ventana = DialogoImportar(self, self._base, "a la lista")
        if ventana.exec():
            ya_estan = self.a.asistentes.get(fecha_id, [])
            self.a.asistentes[fecha_id] = [*ya_estan, *(i for i in ventana.ids if i not in ya_estan)]
            self._mostrar_asistentes()
            self._revisar_minimos()
            self.hecho.emit(f"{ventana.resumen}. Falta guardar la actividad")

    def _al_quitar_asistentes(self) -> None:
        fuera = {self._vistos[n]["id"] for n in elegidas(self.asistentes)}
        fecha_id = self.dia_de_lista.currentData()
        self._quitando("Se quitó de la lista a 1 persona" if len(fuera) == 1 else f"Se quitó de la lista a {len(fuera)} personas")
        self.a.asistentes[fecha_id] = [p for p in self.a.asistentes[fecha_id] if p not in fuera]
        self._mostrar_asistentes()

    def _abrir_ficha(self) -> None:
        elegidos = elegidas(self.asistentes)
        if len(elegidos) == 1:  # lo que no se ha guardado espera aquí hasta el regreso
            self.pide_ficha.emit(self._vistos[elegidos[0]]["id"])

    def _crear_grupos(self) -> QWidget:
        zona, columna = self._zona()
        self._sin_grupos = texto("", "ayuda")
        columna.addWidget(self._sin_grupos)
        self.grupos = TablaMarcable(["Grupo", "Horario", "Lugar"], anchas=("Horario", "Lugar"))
        self._marcar_grupos = boton_para_marcar(self.grupos)
        columna.addWidget(self._marcar_grupos, alignment=Qt.AlignmentFlag.AlignLeft)
        columna.addWidget(self.grupos)
        self._en_grupos = texto("", "ayuda")
        columna.addWidget(self._en_grupos)
        self.grupos.cambio.connect(self._segun_cantidades)
        return zona

    def _mostrar_grupos(self) -> None:
        programa, anio = self.programa.currentData(), self._anio()
        lista = consultas.grupos(self._base, anio, programa) if programa else []
        hay = {g.id for g in lista}
        self.grupos.marcadas &= hay
        self.grupos.poner([g.id for g in lista], ((g.codigo, calendario.horario_del_grupo(g), g.lugar) for g in lista))
        self.grupos.setFixedHeight(alto_de_tabla(self.grupos, min(len(lista), 8)))
        for pieza in (self.grupos, self._marcar_grupos):
            poner_visible(pieza, bool(lista))
        self._sin_grupos.setText("" if lista else f"Este proyecto no tiene grupos en {anio}." if programa
                                 else "Para contar grupos, la actividad debe pertenecer a un proyecto.")
        poner_visible(self._sin_grupos, not lista)
        self._segun_cantidades()

    def _anio(self) -> int:
        return self.a.fechas[0].dia.year if self.a.fechas else calendario.anio_de_trabajo()

    def _crear_desglose(self) -> QWidget:
        zona, columna = self._zona()
        self._ayuda_publicos = texto("", "ayuda")
        fila = QHBoxLayout()
        fila.addWidget(self._ayuda_publicos, 1)
        fila.addWidget(Interrogante(DATOS["actividad_publicos"]))
        fila.addStrut(30)  # para que el «?» no se aplaste
        columna.addLayout(fila)
        self.publicos = PublicosEnPantalla()
        columna.addWidget(self.publicos)
        self._aviso_desglose = texto("", "error")
        columna.addWidget(self._aviso_desglose)
        self.publicos.cambio.connect(self._segun_publicos)
        self.publicos.quitando.connect(lambda: self._quitando("Se quitó el tipo de público"))
        return zona

    def _segun_publicos(self) -> None:
        self.a.publicos = self.publicos.valor()
        self._segun_cantidades()

    def _mostrar_publicos(self) -> None:
        self.publicos.poner(self.a.publicos)
        self._segun_cantidades()

    def _segun_forma(self) -> None:
        forma = self.forma.valor()
        self._ayuda_forma.setText(AYUDA_DE_FORMA[forma])
        self._zona_lista.setVisible(forma == "lista")
        self._zona_grupos.setVisible(forma == "grupos")
        self._zona_desglose.setVisible(forma == "cantidad")
        self.estimada.setVisible(forma == "cantidad")
        self.total.setEnabled(forma != "grupos")  # la da el sistema
        self._segun_cantidades()

    def _segun_cantidades(self, *_) -> None:
        """Pone las sumas y advierte cuando los números no coinciden."""
        forma, publicos = self.forma.valor(), self.a.publicos
        por_fecha = [f.personas for f in self.a.fechas]
        suma = reglas.cantidad_escrita(None, por_fecha, [p.total for p in publicos] if forma == "cantidad" else [])
        try:
            escrita = leer_numero(self.total, "El total")
        except ValueError:
            escrita = None
        escrita = suma if escrita is None else escrita
        en_lista = len(self.a.personas)
        self.total.setPlaceholderText(f"{suma} (suma)" if suma is not None else f"{en_lista} (de la lista)" if forma == "lista" and en_lista else "")
        distintas = forma == "lista" and en_lista > 0 and escrita is not None and escrita != en_lista
        if distintas:
            self._texto_diferencia.setText(f"En la lista hay {en_lista} personas distintas y la cantidad escrita es {escrita}. "
                                           "¿Cuál se usará en los informes?")
        poner_visible(self._diferencia, distintas)
        aviso = reglas.revisar_desglose([(p.total,) for p in publicos if p.total], escrita) if forma == "cantidad" else ""
        self._aviso_desglose.setText(aviso)
        poner_visible(self._aviso_desglose, bool(aviso))
        poner_visible(self._aviso_meses, forma != "grupos" and reglas.falta_por_mes([(f.dia, f.personas) for f in self.a.fechas]))
        if self.forma.valor() == "grupos":
            cuantas = len(actividades.personas_en_grupos(self._base, sorted(self.grupos.marcadas), self.a.fechas))
            self.total.setPlaceholderText(f"{cuantas} (de los grupos)" if cuantas else "")
            self._en_grupos.setText(
                "Agregue la fecha de la actividad para contar a las personas inscritas ese día." if not self.a.fechas
                else "Marque los grupos que participaron." if not self.grupos.marcadas
                else f"Personas inscritas en los grupos marcados: {cuantas}. Es la cantidad que se usará en los informes." if cuantas
                else "En la fecha de la actividad todavía no había nadie inscrito en los grupos marcados: revise la fecha. "
                     "La planilla para imprimir lleva a quienes están inscritos ahora.")
        self._revisar_minimos()

    # --- Fotos ---

    def _crear_fotos(self) -> QWidget:
        marco = self.tarjeta_fotos = TarjetaDeArchivos("las fotos")
        interior = marco.interior
        interior.addWidget(texto("Fotos", "seccion"))
        interior.addWidget(texto("Se recomiendan de 2 a 10. Para cambiar el orden, arrastre cada foto a su lugar. Las originales no se modifican.", "ayuda"))
        interior.addWidget(marco.zona)
        self.fotos = Tira()
        interior.addWidget(self.fotos)
        agregar = QPushButton("Agregar fotos…")
        self._antes, self._despues = QPushButton("← Mover antes"), QPushButton("Mover después →")
        self._quitar_fotos = QPushButton("Quitar")
        interior.addLayout(self._fila(agregar, marco.boton_pegar, self._antes, self._despues, self._quitar_fotos))
        interior.addWidget(self.faltantes["comprobante"])
        agregar.clicked.connect(self._al_agregar_fotos)
        self._antes.clicked.connect(lambda: self._mover_foto(-1))
        self._despues.clicked.connect(lambda: self._mover_foto(1))
        self._quitar_fotos.clicked.connect(self._al_quitar_fotos)
        marco.soltadas.connect(self.agregar_fotos)
        marco.zona.buscar.connect(self._al_agregar_fotos)
        self.fotos.ordenadas.connect(self._ordenar_fotos)
        self.fotos.itemSelectionChanged.connect(self._segun_fotos)
        self.fotos.itemDoubleClicked.connect(lambda e: self._abrir_adjunto(e.data(Qt.ItemDataRole.UserRole)))
        self.fotos.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.fotos.customContextMenuRequested.connect(self._menu_de_foto)
        return marco

    def _de_clase(self, foto: bool) -> list[Adjunto]:
        return [x for x in self.a.adjuntos if (x.clase == "foto") == foto]

    def _al_agregar_fotos(self) -> None:
        elegidas_, _ = QFileDialog.getOpenFileNames(self, "Fotos de la actividad", "", FOTOS)
        self.agregar_fotos([Path(e) for e in elegidas_])

    def agregar_fotos(self, rutas: list[Path]) -> None:
        self._agregar(rutas, "foto", None)
        self._mostrar_fotos()

    def _agregar(self, rutas: list[Path], clase: str, fecha_id: str | None) -> None:
        """Copia los archivos al sistema. La misma foto no se repite en la actividad."""
        fallas, repetidas = [], []
        for ruta in rutas:
            try:
                if ver(ruta, 60).isNull():
                    raise OSError
                imagen = archivos.agregar(self._base, ruta)
            except OSError:
                fallas.append(ruta.name)
                continue
            if any(x.imagen.huella == imagen.huella for x in self.a.adjuntos):
                repetidas.append(ruta.name)
            else:
                self.a.adjuntos.append(Adjunto(clase, imagen, fecha_id))
        if fallas:
            explicar_fallas(self, fallas)
        if repetidas:
            avisar(self, "Archivos", "Estos archivos ya estaban en la actividad:", "\n".join(repetidas))

    def _mostrar_fotos(self, elegir: str = "") -> None:
        fotos = self._de_clase(True)
        self.fotos.poner([(f.id, f.imagen) for f in fotos])
        poner_visible(self.fotos, bool(fotos))
        for posicion, foto in enumerate(fotos):
            if foto.id == elegir:
                self.fotos.setCurrentRow(posicion)
        self._segun_fotos()
        self._revisar_minimos()

    def _ordenar_fotos(self, claves: list[str]) -> None:
        elegida = next(iter(self.fotos.elegidas), "")
        self.a.adjuntos = sorted(self._de_clase(True), key=lambda f: claves.index(f.id)) + self._de_clase(False)
        self._mostrar_fotos(elegida)

    def _segun_fotos(self) -> None:
        elegidas_, lugar = self.fotos.elegidas, self.fotos.currentRow()
        self._quitar_fotos.setEnabled(bool(elegidas_))
        self._antes.setEnabled(len(elegidas_) == 1 and lugar > 0)
        self._despues.setEnabled(len(elegidas_) == 1 and lugar < self.fotos.count() - 1)

    def _mover_foto(self, paso: int) -> None:
        fotos, lugar = self._de_clase(True), self.fotos.currentRow()
        foto = fotos.pop(lugar)
        fotos.insert(lugar + paso, foto)
        self.a.adjuntos = fotos + self._de_clase(False)
        self._mostrar_fotos(foto.id)

    def _al_quitar_fotos(self) -> None:
        fuera = set(self.fotos.elegidas)
        self._quitando("Se quitó la foto" if len(fuera) == 1 else f"Se quitaron {len(fuera)} fotos")
        self.a.adjuntos = [x for x in self.a.adjuntos if x.id not in fuera]
        self._mostrar_fotos()

    def _menu_de_foto(self, lugar) -> None:
        elemento = self.fotos.itemAt(lugar)
        if not elemento:
            return
        if not elemento.isSelected():
            self.fotos.setCurrentItem(elemento)
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        menu.addAction("Ver en grande", lambda: self._abrir_adjunto(elemento.data(Qt.ItemDataRole.UserRole)))
        for boton, hacer in ((self._antes, lambda: self._mover_foto(-1)), (self._despues, lambda: self._mover_foto(1)),
                             (self._quitar_fotos, self._al_quitar_fotos)):
            menu.addAction(boton.text(), lambda h=hacer: despues(h)).setEnabled(boton.isEnabled())
        menu.popup(self.fotos.viewport().mapToGlobal(lugar))

    def _abrir_adjunto(self, adjunto_id: str) -> None:
        abrir(archivos.ubicacion(next(x.imagen for x in self.a.adjuntos if x.id == adjunto_id)))

    # --- Hojas firmadas ---

    def _crear_hojas(self) -> QWidget:
        marco = self.tarjeta_hojas = TarjetaDeArchivos("las planillas firmadas, en imagen o PDF")
        interior = marco.interior
        interior.addWidget(texto("Planillas firmadas y escaneadas", "seccion"))
        interior.addWidget(texto("Aquí se adjuntan las planillas de esta actividad ya firmadas, escaneadas o fotografiadas. Con «Copiar los nombres» se ve a un lado mientras elige o "
                                 "registra a las personas. La planilla de alimentación solo se guarda.", "ayuda"))
        self.alimentacion = Opciones([("No aplica", False), ("Sí aplica", True)])
        self._ayuda_alimentacion = Interrogante(DATOS["actividad_alimentacion"])
        rotulo = texto("Planilla de alimentación")
        rotulo.setWordWrap(False)
        fila = QHBoxLayout()
        for pieza in (rotulo, self._ayuda_alimentacion, self.alimentacion):
            fila.addWidget(pieza)
        fila.addStretch()
        interior.addLayout(fila)
        interior.addWidget(self.faltantes["alimentacion"])
        self.alimentacion.cambio.connect(self._revisar_minimos)
        marco.soltadas.connect(self._al_soltar_hojas)
        marco.zona.buscar.connect(self._al_adjuntar)
        interior.addWidget(marco.zona)
        self.hojas = tabla(["Hoja", "Fecha", "Archivo", "Estado"], anchas=("Archivo",))
        interior.addWidget(self.hojas)
        adjuntar = QPushButton("Adjuntar planillas firmadas…")
        self._copiar, self._ver_hoja, self._quitar_hoja = (
            QPushButton("Copiar los nombres…"), QPushButton("Ver"), QPushButton("Quitar"))
        interior.addWidget(recordatorio(self.hojas, "«Copiar los nombres», «Ver» y «Quitar»", 2))
        interior.addLayout(self._fila(adjuntar, marco.boton_pegar, self._copiar, self._ver_hoja, self._quitar_hoja))
        adjuntar.clicked.connect(self._al_adjuntar)
        self._copiar.clicked.connect(lambda: self._agregar_asistentes(self._hoja_elegida()))
        self._ver_hoja.clicked.connect(lambda: self._abrir_adjunto(self._hoja_elegida().id))
        self._quitar_hoja.clicked.connect(self._al_quitar_hoja)
        self.hojas.cellDoubleClicked.connect(lambda *_: self._abrir_adjunto(self._hoja_elegida().id))
        self.hojas.itemSelectionChanged.connect(self._segun_hoja)
        etiquetar(self.hojas, "Estado")
        con_menu(self.hojas, lambda _: [
            ("Copiar los nombres…", self._copiar.click if self._copiar.isEnabled() else None),
            ("Ver", self._ver_hoja.click), ("Quitar", self._al_quitar_hoja)])
        return marco

    def _hoja_elegida(self) -> Adjunto | None:
        filas, hojas = elegidas(self.hojas), self._de_clase(False)
        return hojas[filas[0]] if filas and filas[0] < len(hojas) else None

    def _al_adjuntar(self) -> None:
        elegidas_, _ = QFileDialog.getOpenFileNames(self, "Planillas firmadas", "", HOJAS)
        self._al_soltar_hojas([Path(e) for e in elegidas_])

    def _al_soltar_hojas(self, rutas: list[Path]) -> None:
        """Pregunta qué son y de qué fecha, y las adjunta."""
        ventana = DialogoHoja(self, self.a.fechas, len(rutas)) if rutas else None
        if ventana and ventana.exec():
            self.adjuntar(rutas, ventana.clase.currentData(), ventana.fecha.currentData())

    def adjuntar(self, rutas: list[Path], clase: str, fecha_id: str | None) -> None:
        self._agregar(rutas, clase, fecha_id)
        self._mostrar_hojas()

    def _al_quitar_hoja(self) -> None:
        hoja = self._hoja_elegida()
        self._quitando("Se quitó la planilla")
        self.a.adjuntos.remove(hoja)
        self._mostrar_hojas()

    def _mostrar_hojas(self) -> None:
        hojas, fechas = self._de_clase(False), {f.id: cuando(f) for f in self.a.fechas}
        lugar = max(0, self.hojas.currentRow())
        llenar(self.hojas, (
            (reglas.HOJAS[h.clase], fechas.get(h.fecha_id, ""), h.imagen.nombre,
             "Nombres copiados" if h.digitalizada else "Sin copiar los nombres" if h.clase == "asistencia" else "Guardada")
            for h in hojas))
        # Si ya está adjunta, es que aplica.
        if any(h.clase == "alimentacion" for h in hojas):
            self.alimentacion.poner(True)
        self.alimentacion.setEnabled(all(h.clase != "alimentacion" for h in hojas))
        self.hojas.setFixedHeight(alto_de_tabla(self.hojas, min(len(hojas), 6)))
        poner_visible(self.hojas, bool(hojas))
        if hojas:
            self.hojas.selectRow(min(lugar, len(hojas) - 1))
        self._segun_hoja()

    def _segun_hoja(self) -> None:
        hoja = self._hoja_elegida()
        self._copiar.setEnabled(bool(hoja) and hoja.clase == "asistencia")
        for boton in (self._ver_hoja, self._quitar_hoja):
            boton.setEnabled(bool(hoja))
        self._revisar_minimos()

    # --- Planilla para imprimir ---

    def crear_planilla(self, _boton=None) -> None:
        if not self.a.fechas:
            avisar(self, "Falta la fecha", "Agregue primero la fecha de la actividad.", "La planilla la lleva en el encabezado.")
            return
        ventana = DialogoPlanilla(self, self._base, self._escrito())
        # Se guarda antes, para que la planilla y lo registrado digan lo mismo.
        if not ventana.exec() or not self.guardar(y_revisar=False):
            return
        ventana.recordar()
        try:
            hecha = emitir_planilla_de_actividad(self._base, self.a, ventana.fechas(), ventana.con_nombres.valor(),
                                                 ventana.espacios.value(), ventana.grupo_meta.text().strip(),
                                                 ventana.responsables.text().strip())
        except (ValueError, ErrorDePlantilla, OSError) as error:
            avisar(self, "Planilla de asistencia", "No se pudo crear la planilla.", str(error))
            return
        self.documentos.mostrar_actividad(self.a.codigo, f"Se creó «{hecha.archivo.name}». {hecha.aviso} Con los botones de abajo se abre "
                                                         "para revisarla o editarla, se imprime o se convierte a PDF.")
        self._contar_documentos()
        self.hecho.emit(f"Se creó «{hecha.archivo.name}»")
        self.mostrar_documentos()

    def mostrar_documentos(self) -> None:
        """Lleva la pantalla hasta la lista de planillas creadas."""
        poner_visible(self.documentos, True)
        llevar_a(self.documentos, self.documentos.tabla)

    def _contar_documentos(self) -> None:
        cuantas = len(self.documentos.todos)
        poner_visible(self.documentos, cuantas > 0)
        self._enlaces["Planillas creadas"].setText(f"Planillas creadas ({cuantas}): abrir, imprimir o PDF")
        self._enlaces["Planillas creadas"].setVisible(cuantas > 0)

    # --- Cargar y guardar ---

    def cargar(self, actividad_id: str | None, programa_id: str | None = None) -> None:
        """Muestra una actividad o, sin identificador, una nueva para ese programa."""
        self._original, self._abiertas = None, set()
        self.anotar_borrador()  # lo que había aquí ya se guardó o se descartó
        self._borrador_id = nuevo_id()
        self._con_avisos = actividad_id is not None
        self._falta_obligatorio.hide()
        self.a = actividades.leer(self._base, actividad_id) if actividad_id else Actividad(programa_id=programa_id, oficina=self._oficina_en_uso())
        self._poner_en_pantalla()
        self._al_dia()
        self.titulo.setFocus()

    def continuar(self, borrador: borradores.Borrador) -> None:
        """Vuelve a mostrar lo que se estaba escribiendo cuando el sistema se cerró de golpe."""
        self.cargar(borrador.actividad.id, borrador.actividad.programa_id)
        self._borrador_id, self._borrador_anotado = borrador.id, borrador.actividad
        borradores.ABIERTOS.add(borrador.id)
        self._sin_guardar_aun(borrador.actividad)

    def planificar(self, programa_id: str | None, dias=(), clase: str = "actividad") -> None:
        """Una nueva para hacerla después. Los días seguidos de un proyecto son un solo período."""
        seguidos = clase == "proyecto" and len(dias) > 1 and (dias[-1] - dias[0]).days == len(dias) - 1
        self.nueva(programa_id, "", True, [FechaDeActividad(dias[0], dias[-1])] if seguidos else [FechaDeActividad(d) for d in dias], clase)

    def nueva(self, programa_id: str | None, tipo: str = "", planificada: bool = False, fechas=(), clase: str = "actividad") -> None:
        """Una nueva con lo que propone su tipo."""
        self.cargar(None, programa_id)
        propone = reglas.TIPOS.get(tipo, reglas.SIN_TIPO)
        self.a = Actividad(programa_id=programa_id, oficina=self.a.oficina, planificada=planificada, fechas=list(fechas), clase=clase, tipo=tipo,
                           forma=propone.forma, alimentacion=propone.alimentacion)
        self._poner_en_pantalla()
        self._revisar_minimos()
        self._original = self._escrito()  # todavía no hay nada que se pueda perder

    def duplicar(self, actividad_id: str) -> None:
        """Una actividad nueva con los datos de otra. Lo primero que se pide es su fecha."""
        otra = actividades.leer(self._base, actividad_id)
        self.cargar(None, otra.programa_id)
        self._sin_guardar_aun(actividades.copia_de(otra))
        ultima = otra.fechas[-1] if otra.fechas else None
        self._editar_fecha(None, bool(ultima and ultima.hasta), ultima)

    def _oficina_en_uso(self) -> str:
        una = oficinas.en_uso(self._base)
        return una.nombre if una else ""

    def _sin_guardar_aun(self, a: Actividad) -> None:
        self.a = copy.deepcopy(a)
        self._poner_en_pantalla()
        self._revisar_minimos()

    def _poner_en_pantalla(self) -> None:
        self._cargando = True
        a = self.a
        if a.total is None and len(a.fechas) == 1 and a.forma != "grupos":  # antes de la 0.15.0 la cantidad se escribía en la fecha
            a.total, a.fechas[0].personas = a.fechas[0].personas, None
        self.titulo.setText(a.titulo)
        self.descripcion.setPlainText(a.descripcion)
        self.lugar.poner_valores(actividades.lugares_usados(self._base))
        self.lugar.setEditText(a.lugar)
        self.recursos.setText(a.recursos)
        self.vehiculo.setChecked(a.vehiculo)
        self.tipo.poner_valores(list(dict.fromkeys([*reglas.TIPOS, *actividades.tipos_usados(self._base)])))
        self.tipo.setEditText(a.tipo)
        self.etiquetas.poner(a.etiquetas)
        self.informe.clear()
        self._programas = {p.id: p for p in programas.todos(self._base)}
        self.programa.blockSignals(True)
        self.programa.clear()
        for p in self._programas.values():
            if p.en_este_equipo or p.id == a.programa_id:
                self.programa.addItem(p.nombre, p.id)
        self.programa.addItem("Ninguno: es de una oficina", None)
        self.programa.setCurrentIndex(self.programa.findData(a.programa_id) if a.programa_id else self.programa.count() - 1)
        self.programa.blockSignals(False)
        self.oficina.poner_valores(programas.oficinas(self._base))
        self.oficina.setEditText(a.oficina)
        self.forma.poner(a.forma)
        self.total.setText(numero(a.total))
        self.estimada.poner(a.estimada)
        self.reporta.poner(a.reporta)
        self.alimentacion.poner(a.alimentacion)
        self.planificada.poner(a.planificada)
        self.clase.poner(a.clase)
        self.grupos.marcadas = set(a.grupos)
        self._mostrar_fechas()
        self._segun_programa()
        self._mostrar_publicos()
        self._segun_forma()
        self._mostrar_fotos()
        self._segun_estado()
        self._cargando = False

    def _al_dia(self) -> None:
        """Lo que depende de lo guardado: el nombre, el código y los documentos."""
        a = self.a
        if not self._lugar_escrito():
            self.lugar.setEditText(a.lugar)      # si solo lo tenía una fecha
        self._nombre.setText(a.titulo if a.id else "Actividad nueva")
        self._codigo.setText(f"Código {a.codigo}")
        for pieza in (self._codigo, self._sobre_codigo):
            pieza.setVisible(bool(a.id))
        self.documentos.mostrar_actividad(a.codigo)
        self._contar_documentos()
        self.enlazados.mostrar(a.id)
        self._enlaces["Documentos"].setVisible(bool(a.id))
        self._mas.setVisible(bool(a.id))
        self._con_avisos = self._con_avisos or a.id is not None
        self._revisar_minimos()
        self._original = self._escrito()

    # --- Los datos mínimos ---

    def _que_falta(self) -> list[str]:
        if self.planificada.valor():
            return []
        return reglas.datos_que_faltan(actividades.lo_que_hay(self._base, self._escrito()), self.a.no_consta, self._tipo_escrito())

    def _revisar_minimos(self) -> None:
        """Arriba dice qué tiene y qué falta; junto a cada dato que falta se puede marcar «No consta»."""
        if self._cargando:
            return
        if not self._falta_obligatorio.isHidden():  # el aviso rojo va quedando al día mientras se completa
            self._avisar_obligatorios(self._escrito())
        if self.planificada.valor():
            for faltante in self.faltantes.values():
                poner_visible(faltante, False)
            poner_visible(self._minimos, True)
            self._decir_minimos(False, "En planificación: se ve en el calendario y no entra en los informes. Cuando se haga, "
                                       "cambie el estado a «Ya se realizó» y complete sus datos.")
            return
        hay = actividades.lo_que_hay(self._base, self._escrito())
        con_nombre = bool(self.titulo.text().strip())
        partes = ["✓ nombre" if con_nombre else "<a href='titulo'><b>falta nombre</b></a>"]
        pide = reglas.lo_que_pide(self._tipo_escrito())
        for clave, nombre in reglas.DATOS.items():
            aceptado = clave in self.a.no_consta
            if clave not in pide:
                poner_visible(self.faltantes[clave], False)
                continue
            self.faltantes[clave].mostrar(self._con_avisos and not hay[clave], aceptado)
            if clave == "alimentacion" and not self.alimentacion.valor():
                continue
            nombre = nombre.split(" ", 1)[1]
            partes.append(f"✓ {nombre}" if hay[clave] else f"<a href='{clave}'>{nombre}: no consta</a>" if aceptado
                          else f"<a href='{clave}'><b>falta {nombre}</b></a>")
        # Antes del primer guardado no se reclama nada.
        poner_visible(self._minimos, self._con_avisos)
        completa = con_nombre and all(hay[c] or c in self.a.no_consta for c in pide)
        self._decir_minimos(completa, ("Tiene todos los datos mínimos: " if completa else "Datos mínimos para los informes: ")
                            + "  ·  ".join(partes) + ("" if completa else ". Lo demás puede completarlo después."))

    def _decir_minimos(self, completa: bool, dicho: str) -> None:
        self._minimos.setText(dicho)
        self._minimos.setObjectName("subtitulo" if completa else "aviso")
        self._minimos.style().unpolish(self._minimos)
        self._minimos.style().polish(self._minimos)

    def ir_a_dato(self, clave: str) -> None:
        """«clave» es de reglas.DATOS o «estado», en una planificada cuya fecha ya pasó."""
        llevar_a(self.planificada) if clave == "estado" else self._ir_a_lo_que_falta(clave)

    def _ir_a_lo_que_falta(self, clave: str) -> None:
        if clave == "titulo":
            llevar_a(self.titulo, self.titulo)
            return
        self._con_avisos = True
        self._revisar_minimos()
        parte = {"personas": "Personas", "comprobante": "Fotos", "alimentacion": "Planillas firmadas"}.get(clave)
        if parte and parte not in self._se_ven():
            self._abiertas.add(parte)
            self._mostrar_partes()
        control = {"descripcion": self.descripcion, "lugar": self.lugar, "personas": self.total}.get(clave)
        padre = self.faltantes[clave]
        llevar_a(control or (padre.parentWidget() if clave == "comprobante" else padre), control)

    def _al_no_consta(self, clave: str, si: bool) -> None:
        self.a.no_consta = tuple(c for c in reglas.DATOS if (c in self.a.no_consta and c != clave) or (c == clave and si))
        self._revisar_minimos()

    def _escrito(self) -> Actividad:
        """La actividad como está ahora en la pantalla."""
        escrita = copy.deepcopy(self.a)
        escrita.titulo = " ".join(self.titulo.text().split())
        escrita.descripcion = self.descripcion.toPlainText().strip()
        escrita.programa_id = self.programa.currentData()
        escrita.oficina = "" if escrita.programa_id else " ".join(self.oficina.currentText().split())
        escrita.forma, escrita.estimada, escrita.reporta = self.forma.valor(), self.estimada.valor(), self.reporta.valor()
        escrita.alimentacion = self.alimentacion.valor()
        escrita.planificada, escrita.clase = self.planificada.valor(), self.clase.valor()
        escrita.tipo, escrita.etiquetas = self._tipo_escrito(), self.etiquetas.valor()
        escrita.informe_id = self.informe.currentData()
        escrita.recursos, escrita.vehiculo = " ".join(self.recursos.text().split()), self.vehiculo.isChecked()
        escrita.grupos = sorted(self.grupos.marcadas)
        escrita.publicos = self.publicos.valor()
        escrita.lugar = self._lugar_escrito()
        for f in escrita.fechas:
            if self._es_de_la_actividad(f.lugar):
                f.lugar = escrita.lugar
        try:
            escrita.total = leer_numero(self.total, "El total")
        except ValueError:
            escrita.total = self.total.text()  # se rechaza al guardar
        # Un dato que ya se tiene deja de estar marcado como «No consta».
        hay = actividades.lo_que_hay(self._base, escrita)
        escrita.no_consta = tuple(c for c in escrita.no_consta if not hay[c])
        return escrita

    def sin_guardar(self) -> bool:
        return self._original is not None and self._escrito() != self._original

    def puede_salir(self) -> bool:
        """Se llama al volver a la lista o al cerrar el programa. En otra pantalla, lo escrito espera aquí."""
        if not self.sin_guardar():
            return True
        respuesta = preguntar_guardar(self, "la actividad")
        if respuesta == "salir":
            self.cargar(self.a.id, self.a.programa_id)  # vuelve a lo guardado, para no preguntar otra vez
        listo = self.guardar(y_revisar=False) if respuesta == "guardar" else respuesta == "salir"
        self.anotar_borrador()
        return listo

    def al_volver(self) -> None:
        """Se regresa de otra pantalla: pudo cambiar una ficha o un grupo. Lo escrito sigue igual."""
        self._mostrar_asistentes()
        self._mostrar_grupos()

    def _avisar_obligatorios(self, escrita: Actividad) -> dict[str, str]:
        """Dice arriba, en rojo, todo lo que hace falta para poder guardar. Lo planificado solo necesita su nombre."""
        faltan = {} if escrita.titulo else {"titulo": "el nombre"}
        if not escrita.planificada:
            hay = actividades.lo_que_hay(self._base, escrita)
            pide = reglas.lo_que_pide(escrita.tipo)
            faltan |= {c: reglas.DATOS[c] for c in reglas.OBLIGATORIOS if c in pide and not hay[c] and c not in escrita.no_consta}
        if not escrita.programa_id and not escrita.oficina:
            faltan["oficina"] = "el proyecto o la oficina a cargo"
        self._falta_obligatorio.setText(f"Para guardar falta {calendario.unir_en_frase(list(faltan.values()))}." if faltan else "")
        self._falta_obligatorio.setVisible(bool(faltan))
        return faltan

    def guardar(self, y_revisar: bool = True) -> bool:
        """Con «y_revisar», al terminar lleva la pantalla al primer dato mínimo que falte."""
        escrita = self._escrito()
        faltan = self._avisar_obligatorios(escrita)
        falla = (f"Falta {calendario.unir_en_frase(list(faltan.values()))}." if faltan
                 else "La cantidad de personas debe ser un número, por ejemplo 60." if isinstance(escrita.total, str) else self.publicos.revisar())
        if falla:
            if {"descripcion", "personas"} & faltan.keys():
                self._con_avisos = True      # para que junto a cada uno se pueda marcar que no consta
                self._revisar_minimos()
            avisar(self, "No se guardó la actividad", falla, "Lo escrito sigue en la pantalla." + (
                " Si un dato ya no se puede conseguir, marque «No consta» junto a él." if self._con_avisos and faltan.keys() - {"titulo", "oficina"} else ""))
            control = {"titulo": self.titulo, "oficina": self.oficina, "descripcion": self.descripcion}.get(next(iter(faltan), ""), self.total)
            llevar_a(self._falta_obligatorio if faltan else control, control)
            return False
        nueva = escrita.id is None
        actividades.guardar(self._base, escrita)
        self.a = escrita
        self._al_dia()
        self.anotar_borrador()
        faltan = self._que_falta()
        self.hecho.emit(("Se creó la actividad" if nueva else "Se guardó la actividad")
                        + (". Revise lo que falta" if faltan and y_revisar else ""))
        if faltan and y_revisar:
            self._ir_a_lo_que_falta(faltan[0])
        elif y_revisar:
            self.completa.emit()
        return True


    # --- Su historial y pasarla a proyecto ---

    def ver_historial(self) -> None:
        DialogoHistorial(self, self.a.titulo, historial.de_actividad(self._base, self.a.id)).exec()

    def convertir(self) -> None:
        """La actividad crece: se crea un proyecto con su nombre y queda como la primera de él."""
        if self.sin_guardar() and not self.guardar(y_revisar=False):
            return
        if confirmar(self, "Convertir en proyecto", f"Se creará el proyecto «{self.a.titulo}», para reunir varias actividades con el mismo fin.", "Crear el proyecto",
                     "Esta actividad será la primera del proyecto y conserva sus fechas, personas, fotos y documentos. Después puede agregarle grupos u otras herramientas."):
            try:
                programa_id = programas.desde_actividad(self._base, self.a.id)
            except ValueError as error:
                avisar(self, "No se creó el proyecto", str(error), "Cambie el nombre de la actividad y vuelva a intentarlo.")
                return
            self.cargar(self.a.id)
            self.se_volvio_proyecto.emit(programa_id)


# --- Ventanas pequeñas ---------------------------------------------------------------------


class DialogoHistorial(DialogoCorto):
    def __init__(self, padre, titulo: str, cambios: list[tuple]):
        super().__init__(padre, "Historial de cambios", "Cerrar", 860)
        self.columna.addWidget(texto(f"Lo que se ha cambiado en «{titulo}», de lo último a lo primero."))
        lista = tabla(["Fecha y hora", "Quién", "Qué cambió", "Antes", "Después"], anchas=("Antes", "Después"))
        llenar(lista, ((momento_en_texto(momento), *resto) for momento, *resto in cambios))
        lista.setFixedHeight(alto_de_tabla(lista, min(max(len(cambios), 3), 14)))
        self.columna.addWidget(lista)
        self.solo_cerrar()


VARIOS = "varios"


class DialogoFecha(DialogoCorto):
    """Un día o un período. El lugar y la cantidad son los de la actividad, salvo que esa fecha haya tenido los suyos."""

    def __init__(self, padre, base, actual: FechaDeActividad | None, periodo: bool, anterior: FechaDeActividad | None,
                 lugar: str = "", hay_otra: bool = False):
        super().__init__(padre, "Editar fecha" if actual else "Agregar fecha", "Aceptar" if actual else "Agregar")
        self._actual, self._periodo = actual, periodo
        de = actual or anterior  # una fecha nueva propone el horario de la última
        self.dia, self.hasta = Fecha(puede_ser_futura=True), Fecha(puede_ser_futura=True)
        self.dura = Opciones([("Un solo día", False), *([] if actual else [("Varios días sueltos", VARIOS)]), ("Un período", True)])
        self.dura.poner(periodo)
        self.varios = CalendarioChico([anterior.dia] if anterior and not actual else [])
        if anterior and not actual:   # solo para abrirlo en su mes
            self.varios.poner(())
        self.formulario.addRow("Duró", self.dura)
        if actual:
            self.dia.poner(actual.dia)
            self.hasta.poner(actual.hasta)
        self.con_horario = QCheckBox("Anotar el horario")
        self.con_horario.setChecked(bool(de and de.inicio))
        self.inicio = Hora(de.inicio if de and de.inicio else calendario.entender_hora("8"))
        self.fin = Hora(de.fin if de and de.fin else calendario.entender_hora("10"))
        horas = QWidget()
        fila = QHBoxLayout(horas)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.addWidget(self.inicio)
        fila.addWidget(texto("a"))
        fila.addWidget(self.fin)
        fila.addStretch()
        self.lugar = ListaEscribible(actividades.lugares_usados(base), revisa=NOMBRES)
        propio = bool(actual and (actual.personas is not None or actual.lugar not in ("", lugar)))
        self.lugar.setEditText(actual.lugar if actual else "")
        self.lugar.lineEdit().setPlaceholderText(lugar or "Salón, escuela, aldea o barrio")
        self.tuvo_otro = QCheckBox("Esta fecha tuvo su propio lugar o su propia cantidad de personas")
        self.tuvo_otro.setChecked(propio)
        self.personas = Campo(numero(actual.personas) if actual else "", placeholderText="Opcional")
        self.personas.setMaximumWidth(140)
        self._rotulo_dia, self._ultimo = texto(""), self.hasta.con_ayuda()
        self._marco_dia = self.dia.con_ayuda()
        self.formulario.addRow(self._rotulo_dia, self._marco_dia)
        self.formulario.addRow("Último día", self._ultimo)
        self._cuantos = texto("", "ayuda")
        marco = QWidget()
        columna = QVBoxLayout(marco)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.addWidget(self.varios)
        columna.addWidget(self._cuantos)
        self._marco_varios = marco
        self.formulario.addRow("Días", marco)
        self.varios.cambio.connect(self._contar_dias)
        self._contar_dias()
        self.observaciones = ListaEscribible(reglas.FRECUENCIAS, revisa=TEXTO)
        self.observaciones.setEditText(actual.observaciones if actual else "")
        self._rotulo_observaciones = texto("")
        self.formulario.addRow(self._rotulo_observaciones, self.observaciones)
        self.formulario.addRow(self.con_horario, horas)
        self.formulario.addRow(self.tuvo_otro)
        self.formulario.addRow("Lugar", self.lugar)
        self.formulario.addRow("Personas", self.personas)
        self.formulario.setRowVisible(self.tuvo_otro, hay_otra or propio)
        self.tuvo_otro.toggled.connect(self._segun_propio)
        self._segun_propio()
        horas.setEnabled(self.con_horario.isChecked())
        self.con_horario.toggled.connect(horas.setEnabled)
        self.dura.cambio.connect(self._segun_duracion)
        self._segun_duracion()

    def _segun_propio(self) -> None:
        for control in (self.lugar, self.personas):
            self.formulario.setRowVisible(control, self.tuvo_otro.isChecked())
        if self.isVisible():
            self.ajustar_alto()

    def _segun_duracion(self) -> None:
        """Si se eligió mal, se cambia de fecha a período, o al revés, sin perder lo escrito."""
        varios = self.dura.valor() == VARIOS
        self._periodo = self.dura.valor() is True
        self.formulario.setRowVisible(self._ultimo, self._periodo)
        self.formulario.setRowVisible(self._marco_varios, varios)
        self.formulario.setRowVisible(self._marco_dia, not varios)
        self._rotulo_dia.setText("Primer día" if self._periodo else "Fecha")
        self._rotulo_observaciones.setText("Cada cuánto se reunieron" if self._periodo else "Observaciones")
        self.observaciones.lineEdit().setPlaceholderText("Por ejemplo: cada martes y jueves" if self._periodo else "Opcional")
        if self.isVisible():
            self.ajustar_alto()

    def _contar_dias(self) -> None:
        cuantos = len(self.varios.fechas)
        self._cuantos.setText("Haga clic en cada día. Con Shift se eligen todos los de en medio, y con un clic en «Lun», todos los lunes del mes." if not cuantos
                              else f"{cuantos} {'día elegido' if cuantos == 1 else 'días elegidos'}: "
                              + ", ".join(f"{d:%d/%m}" for d in sorted(self.varios.fechas)[:12]) + ("…" if cuantos > 12 else ""))

    def revisar(self) -> None:
        varios = sorted(self.varios.fechas) if self.dura.valor() == VARIOS else []
        if self.dura.valor() == VARIOS and not varios:
            raise ValueError("Elija al menos un día en el calendario.")
        try:
            dia, hasta = varios[0] if varios else self.dia.valor(), self.hasta.valor() if self._periodo else None
        except ValueError:
            raise ValueError("La fecha no es válida. Escriba el día, el mes y el año, por ejemplo 5/8/2027.") from None
        if not dia or (self._periodo and not hasta):
            raise ValueError("Escriba el primer día y el último." if self._periodo else "Escriba la fecha.")
        if hasta and hasta < dia:
            raise ValueError("El último día debe ser posterior al primero.")
        inicio, fin = (self.inicio.valor(), self.fin.valor()) if self.con_horario.isChecked() else (None, None)
        if self.con_horario.isChecked() and (not inicio or not fin or fin <= inicio):
            raise ValueError("Revise el horario: la hora final debe ser posterior a la inicial.")
        propio = self.tuvo_otro.isChecked()
        self.fecha = FechaDeActividad(dia, hasta if hasta != dia else None, inicio, fin,
                                      " ".join(self.lugar.currentText().split()) if propio else "",
                                      leer_numero(self.personas, "La cantidad") if propio else None,
                                      " ".join(self.observaciones.currentText().split()))
        if self._actual:
            self.fecha.id = self._actual.id
        self.fechas = [self.fecha, *(replace(self.fecha, dia=d, id=nuevo_id()) for d in varios[1:])]   # iguales, menos el día


class DialogoHoja(DialogoCorto):
    def __init__(self, padre, fechas: list[FechaDeActividad], cuantas: int):
        super().__init__(padre, "Adjuntar planillas firmadas" if cuantas > 1 else "Adjuntar planilla firmada", "Adjuntar")
        self.clase = Lista([(nombre, clave) for clave, nombre in reglas.HOJAS.items()])
        self.fecha = Lista([(cuando(f), f.id) for f in fechas] or [("Todavía sin fecha", None)])
        if len(fechas) > 1:
            self.fecha.addItem("De todas las fechas", None)
        self.formulario.addRow("Qué son" if cuantas > 1 else "Qué es", self.clase)
        self.formulario.addRow("De qué fecha", self.fecha)


class DialogoPlanilla(DialogoCorto):
    def __init__(self, padre, base, a: Actividad):
        super().__init__(padre, "Crear planilla de la actividad", "Crear planilla", 560)
        self._base, self._a = base, a
        self.columna.addWidget(texto("Crea un documento de Excel para imprimir y firmar. Lo escrito en la actividad se guarda antes."))
        self._nombres = {f.id: len(actividades.para_la_planilla(base, a, f)) for f in a.fechas}
        hay = any(self._nombres.values())
        self.con_nombres = Opciones([("Con los nombres", True), ("Vacía, para llenarla a mano", False)])
        self.con_nombres.poner(hay)
        self.con_nombres.setEnabled(hay)
        self._sobre_nombres = texto(self._explicar(hay), "ayuda")
        self.de = Lista([("Todas, una planilla por fecha", None)] if len(a.fechas) > 1 else [])
        for f in a.fechas:
            self.de.addItem(cuando(f), f.id)
        mayor = max([15, *(f.personas or 0 for f in a.fechas), *self._nombres.values()])
        self.espacios = Numero(1, 500, min(500, mayor))
        self._clave = a.programa_id or "actividades"
        publicos = calendario.unir_en_frase([p.tipo if not n else p.tipo[:1].lower() + p.tipo[1:] for n, p in enumerate(a.publicos)])
        self.grupo_meta = Campo(publicos, placeholderText="Opcional, por ejemplo: jóvenes de 13 a 17 años", revisa=TEXTO)
        self.responsables = Campo(consultas.leer_configuracion(base, f"planilla_responsables {self._clave}"),
                                  placeholderText="Opcional", revisa=NOMBRES)
        for nombre, control in (("Contenido", self.con_nombres), ("", self._sobre_nombres), ("Fecha", self.de), ("Líneas por fecha, como mínimo", self.espacios),
                                ("Grupo meta", self.grupo_meta), ("Responsables", self.responsables)):
            self.formulario.addRow(nombre, control)

    def _explicar(self, hay: bool) -> str:
        a = self._a
        if not hay:
            return ("Para que salga con nombres, elija antes «Lista de asistentes» y agregue a las personas, o marque los grupos que "
                    "participaron.")
        if a.forma == "grupos":
            return "Lleva los nombres de las personas inscritas en los grupos marcados."
        if any(not a.asistentes.get(f.id) for f in a.fechas):
            return "Lleva los nombres de la lista de asistentes. Una fecha sin lista propia lleva a todas las personas de la actividad."
        return "Lleva los nombres de la lista de asistentes de cada fecha."

    def fechas(self) -> list[FechaDeActividad]:
        return [f for f in self._a.fechas if self.de.currentData() in (None, f.id)]

    def recordar(self) -> None:
        consultas.guardar_configuracion(self._base, f"planilla_responsables {self._clave}", self.responsables.text().strip())

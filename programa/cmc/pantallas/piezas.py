"""Piezas que se repiten en varias pantallas."""

import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QEvent, QPoint, QSize, QThread, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
    QScrollArea,
    QSizePolicy, QTabBar, QVBoxLayout, QWidget,
)

from cmc.datos import consultas
from cmc.documentos import pdf
from cmc.pantallas import ayudas
from cmc.pantallas.controles import (
    Lista, AlCerrarse, abrir_bajo, alto_de_tabla, con_menu, despues, elegidas, elegir_filas, etiquetar, llenar, poner_visible,
    se_acaba_de_cerrar, tabla,
)
from cmc.pantallas.desplazar import en_puntos_enteros
from cmc.pantallas.escritura import Campo
from cmc.pantallas.iconos import vestir
from cmc.reglas import calendario
from cmc.reglas.calendario import MESES
from cmc.tareas.emitir import anotar_pdf, documentos_de_actividad, documentos_del_mes
from cmc.tareas.ortografia import TEXTO

MAXIMO_PARA_ABRIR = 8  # más ventanas de Office a la vez harían lento el equipo


class Interrogante(QPushButton):
    """Un «?» junto a un dato. Al tocarlo aparece una explicación corta, que se va al tocar fuera."""

    def __init__(self, explicacion: str):
        super().__init__("?", objectName="interrogante")
        self.explicacion = explicacion
        self.setFixedSize(26, 26)
        self.setAccessibleName("Ver la explicación")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # con el tabulador se pasa de un dato a otro
        self.clicked.connect(self.mostrar)

    def mostrar(self) -> None:
        if se_acaba_de_cerrar(self):  # con otro clic en el «?» se cierra
            self.setProperty("cerrado", 0)
            return
        self.globo = QFrame(self, Qt.WindowType.Popup, objectName="globo")
        self.globo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        columna = QVBoxLayout(self.globo)
        columna.setContentsMargins(14, 12, 14, 12)
        escrito = QLabel(self.explicacion)
        escrito.setWordWrap(True)
        escrito.setFixedWidth(320)
        columna.addWidget(escrito)
        self.globo.adjustSize()
        lugar = self.mapToGlobal(QPoint(0, self.height() + 4))
        limite = self.screen().availableGeometry()
        lugar.setX(max(limite.left(), min(lugar.x(), limite.right() - self.globo.width())))
        if lugar.y() + self.globo.height() > limite.bottom():
            lugar.setY(self.mapToGlobal(QPoint(0, 0)).y() - self.globo.height() - 4)
        self.globo.move(lugar)
        AlCerrarse(self, self.globo)
        self.globo.show()


def con_explicacion(pieza: QWidget, explicacion: str) -> QWidget:
    """La misma pieza con su «?» al lado."""
    marco = QWidget()
    fila = QHBoxLayout(marco)
    fila.setContentsMargins(0, 0, 0, 0)
    fila.setSpacing(6)
    ancha = isinstance(pieza, (QLineEdit, QComboBox))
    if not ancha:  # que el «?» quede junto a lo que explica
        pieza.setSizePolicy(QSizePolicy.Policy.Maximum, pieza.sizePolicy().verticalPolicy())
    fila.addWidget(pieza, 1 if ancha else 0)
    fila.addWidget(Interrogante(explicacion))
    if not ancha:
        fila.addStretch()
    return marco


PUNTOS_AL_ENTRAR = 3


class Explicacion(QFrame):
    """Para qué sirve una pantalla y cómo se usa.

    Aparece sola la primera vez que cada persona la abre. Al cerrarla no vuelve a salir,
    pero se puede consultar con el botón «¿Cómo funciona?». Los textos están en ayudas.py.
    """

    def __init__(self, base, clave: str):
        super().__init__(objectName="explicacion")
        self._base, self._clave = base, f"explicacion_vista {base.responsable_id} {clave}"
        columna = QVBoxLayout(self)
        columna.setContentsMargins(18, 14, 18, 14)
        columna.setSpacing(6)
        columna.addWidget(texto("¿Cómo funciona?", "seccion"))
        self._demas = []  # solo se ven al pedirlos: al entrar por primera vez bastan los tres primeros
        for numero, parrafo in enumerate(ayudas.EXPLICACIONES[clave]):
            punto = texto(f"•  {parrafo}")
            columna.addWidget(punto)
            if numero >= PUNTOS_AL_ENTRAR:
                punto.hide()
                self._demas.append(punto)
        cerrar = QPushButton("Entendido")
        cerrar.clicked.connect(self.cerrar)
        columna.addWidget(cerrar, alignment=Qt.AlignmentFlag.AlignLeft)
        self.boton = QPushButton("¿Cómo funciona?", objectName="enlace")
        self.boton.clicked.connect(self._mostrar_todo)
        self._poner(not consultas.leer_configuracion(base, self._clave))

    def _mostrar_todo(self) -> None:
        for punto in self._demas:
            punto.show()
        self._poner(True)

    def _poner(self, se_ve: bool) -> None:
        poner_visible(self, se_ve)
        poner_visible(self.boton, not se_ve)

    def cerrar(self) -> None:
        consultas.guardar_configuracion(self._base, self._clave, "sí")
        self._poner(False)


class _Aviso(QFrame):
    """El aviso verde de que algo se completó, con «Deshacer» cuando se puede revertir."""

    def __init__(self, padre):
        super().__init__(padre, objectName="hecho")
        fila = QHBoxLayout(self)
        fila.setContentsMargins(18, 8, 18, 8)
        fila.setSpacing(16)
        self._dicho, self.deshacer = QLabel(), QPushButton("Deshacer")
        fila.addWidget(self._dicho)
        fila.addWidget(self.deshacer)
        self.deshacer.clicked.connect(self._al_deshacer)
        self._como = None
        self._reloj = QTimer(self, singleShot=True)
        self._reloj.timeout.connect(self.hide)
        self.hide()

    def text(self) -> str:
        return self._dicho.text()

    def mostrar(self, mensaje: str, deshacer=None) -> None:
        self._dicho.setText(f"✓  {mensaje}")
        self._como = deshacer
        self.deshacer.setVisible(deshacer is not None)
        self.adjustSize()
        fijo = getattr(self.parentWidget(), "_arriba", None)   # sin tapar «Guardar»
        self.move(max(12, (self.parentWidget().width() - self.width()) // 2), 12 + (fijo.height() if fijo else 0))  # abajo taparía los botones del documento creado
        self.show()
        self.raise_()
        self._reloj.start(12000 if deshacer else 5000)  # más tiempo si hay algo que decidir

    def _al_deshacer(self) -> None:
        como, self._como = self._como, None
        self.hide()
        if como:
            self.mostrar("Se deshizo el cambio" if como() is not False else "Ya no se puede deshacer, porque después cambió otra cosa")


class Pagina(QScrollArea):
    """Página con título y desplazamiento. El contenido se agrega en «self.cuerpo».

    El título y el botón principal quedan siempre a la vista, aunque se baje.
    """

    pide_ficha = Signal(str)   # abrir la ficha de esa persona
    pide_grupo = Signal(str)   # cambiar los datos de ese grupo
    pide_ver_grupo = Signal(str)   # mostrarlo con las personas inscritas
    pide_actividad = Signal(object, str, object)   # actividad, proyecto y lo que se estaba escribiendo
    pide_planificar = Signal(object, str)          # los días con la clase de lo que se planifica, y el proyecto
    pide_informe = Signal(str, int, int)           # informe, año y mes
    pide_proyecto = Signal(str)                    # crear uno, con ese punto de partida
    pide_crear = Signal(str, bool)                 # una actividad: su tipo y si está en planificación
    pide_regresar = Signal()                       # a la pantalla de donde se vino

    def __init__(self, titulo: str, subtitulo: str, base=None, ayuda: str = ""):
        """«ayuda» es la clave de su explicación en ayudas.py."""
        super().__init__()
        self.setWidgetResizable(True)
        interior = QWidget(objectName="interior")
        exterior = QVBoxLayout(interior)
        exterior.setContentsMargins(32, 6, 32, 32)
        self.cuerpo = QVBoxLayout()
        self.cuerpo.setSpacing(16)
        exterior.addLayout(self.cuerpo)
        exterior.addStretch(1)  # el espacio que sobra queda abajo y no dentro de las tarjetas
        self._arriba = QWidget(self, objectName="arriba")  # no se mueve con lo demás
        self._arriba.installEventFilter(self)
        encima = QVBoxLayout(self._arriba)
        encima.setContentsMargins(32, 14, 32, 10)
        self._titular = QWidget()
        encima.addWidget(self._titular)
        fila = self._encabezado = QHBoxLayout(self._titular)
        fila.setContentsMargins(0, 0, 0, 0)
        self.titulo = QLabel(titulo, objectName="titulo")
        fila.addWidget(self.titulo, 1)
        self._de_donde = QPushButton("", objectName="enlace")  # solo se ve si se llegó desde otra pantalla
        self._de_donde.hide()
        self._de_donde.clicked.connect(lambda: self.pide_regresar.emit())
        encima.insertWidget(0, self._de_donde, alignment=Qt.AlignmentFlag.AlignLeft)
        self._subtitulo = texto(subtitulo, "subtitulo")
        self.cuerpo.addWidget(self._subtitulo)
        self._se_veia = []  # lo que se quitó de la vista al editar una ficha o una actividad
        if ayuda:
            self.explicacion = Explicacion(base, ayuda)
            fila.addWidget(self.explicacion.boton)
            self.cuerpo.addWidget(self.explicacion)
        self.setWidget(interior)
        en_puntos_enteros(self)
        self._hecho = _Aviso(self)

    def eventFilter(self, _pieza, evento) -> bool:
        if evento.type() == QEvent.Type.LayoutRequest:
            self._acomodar_arriba()
        return False

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        self._acomodar_arriba()

    def _acomodar_arriba(self) -> None:
        """Le da su lugar a lo que no se mueve. En una pantalla angosta puede ocupar más renglones."""
        ancho, orden = self.viewport().width(), self._arriba.layout()
        alto = orden.totalHeightForWidth(ancho) if orden.hasHeightForWidth() else self._arriba.sizeHint().height()
        if self._arriba.size() != QSize(ancho, alto):
            self._arriba.setGeometry(0, 0, ancho, alto)
        if self.viewportMargins().top() != alto:
            self.setViewportMargins(0, alto, 0, 0)

    def editar_con(self, barra: QWidget | None) -> None:
        """Mientras se edita algo, arriba va su barra en vez del título, y no hay explicaciones. Con None, todo regresa."""
        if barra is None:
            for pieza in self._se_veia:
                poner_visible(pieza, True)
            self._se_veia = []
        elif not self._se_veia:
            if self._arriba.layout().indexOf(barra) < 0:
                self._arriba.layout().addWidget(barra)
            self._barra_de_editar = barra
            self._se_veia = [p for p in (self._titular, self._subtitulo, getattr(self, "explicacion", None)) if p and not p.isHidden()]
            for pieza in self._se_veia:
                poner_visible(pieza, False)
        if hasattr(self, "_barra_de_editar"):
            poner_visible(self._barra_de_editar, barra is not None)
        self._acomodar_arriba()

    def boton_de_crear(self, nombre: str, hacer) -> QPushButton:
        """El botón principal de la pantalla. En todas va en el mismo lugar: arriba a la derecha.

        «hacer» recibe el botón, por si debe desplegar opciones debajo de él.
        """
        boton = QPushButton(nombre, objectName="principal")
        boton.clicked.connect(lambda _=False: hacer(boton))
        boton.setProperty("atajo", "crear")
        self._encabezado.addWidget(boton)
        return boton

    def hecho(self, mensaje: str, deshacer=None) -> None:
        """Confirma arriba que algo se completó. Se quita solo y no mueve lo demás.

        Con «deshacer», una función que revierte lo que se hizo, lleva ese botón. Si da False, ya no se pudo.
        """
        base = getattr(self, "_base", None)
        if base is not None and base.acciones is not None:
            base.acciones.nombrar(mensaje.split(".")[0])
        self._hecho.mostrar(mensaje, deshacer)

    def avisar_sin_nombrar(self, mensaje: str) -> None:
        """Un aviso que no corresponde a algo que se guardó."""
        self._hecho.mostrar(mensaje)

    def decir_de_donde(self, nombre: str) -> None:
        """Se llegó desde otra pantalla: arriba queda cómo regresar a ella. Vacío, no se ofrece."""
        self._de_donde.setText(f"← Volver a {nombre}")
        poner_visible(self._de_donde, bool(nombre))
        self._acomodar_arriba()

    def volver(self) -> None:
        """Cierra la ficha o la actividad que se edita. En las demás páginas no hay nada que cerrar."""

    def editando(self) -> bool:
        """Si en vez de la lista se ve una ficha o una actividad, aunque sea nueva."""
        return False

    def filtros_en_uso(self) -> dict:
        """Lo que se buscó o filtró, para abrir igual la próxima vez."""
        return {}

    def poner_filtros(self, guardados: dict) -> None:
        """Recibe lo que dio «filtros_en_uso»."""

    def al_mostrar(self) -> None:
        """Se llama cada vez que se entra a la página, para refrescar sus datos."""

    def ponerse_al_dia(self) -> None:
        """Algo cambió en otra pantalla. No se llama si aquí hay algo sin guardar."""
        self.al_mostrar()

    def abierto(self) -> tuple | None:
        """Qué ficha o actividad se está editando, para advertir si está en dos pantallas a la vez."""
        return None

    def sin_guardar(self) -> bool:
        """Si hay algo escrito que falta guardar. El menú lo indica con un punto."""
        return False

    def puede_salir(self) -> bool:
        """Se llama antes de cerrar el sistema, si hay algo sin guardar. False detiene el cierre."""
        return True


def texto(contenido: str, nombre: str = "") -> QLabel:
    etiqueta = QLabel(contenido, objectName=nombre)
    etiqueta.setWordWrap(True)
    etiqueta.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return etiqueta


def etiqueta(contenido: str, tono: str = "") -> QLabel:
    """Un estado en una etiqueta de color: «verde», «aviso_tinta», «rojo» o, sin tono, gris."""
    una = QLabel(contenido, objectName="etiqueta")
    una.setProperty("tono", tono)
    return una


def vaciar(lugar) -> None:
    """Quita todas las piezas de una columna o de un renglón, también las que están en otro renglón dentro de él."""
    while lugar.count():
        quitado = lugar.takeAt(0)
        if anterior := quitado.widget():
            anterior.hide()
            anterior.deleteLater()
        elif dentro := quitado.layout():
            vaciar(dentro)


def tarjeta() -> tuple[QFrame, QVBoxLayout]:
    marco = QFrame(objectName="tarjeta")
    interior = QVBoxLayout(marco)
    interior.setContentsMargins(20, 18, 20, 18)
    interior.setSpacing(12)
    return marco, interior


class SelectorDeMes(QWidget):
    cambio = Signal()

    def __init__(self):
        super().__init__()
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        self._mes = Lista()
        self._mes.addItems([m.capitalize() for m in MESES])
        este, mes = calendario.mes_en_curso()
        self._mes.setCurrentIndex(mes - 1)
        self._anio = Lista()
        self._anio.addItems([str(a) for a in range(2025, este + 4)])
        self._anio.setCurrentText(str(este))
        for control in (self._mes, self._anio):
            fila.addWidget(control)
        fila.addStretch()
        self._mes.currentIndexChanged.connect(self.cambio)
        self._anio.currentIndexChanged.connect(self.cambio)

    def poner(self, anio: int, mes: int) -> None:
        """Si el año no está en la lista, no cambia nada."""
        if (anio, mes) != (self.anio, self.mes) and self._anio.findText(str(anio)) >= 0:
            self.blockSignals(True)
            self._anio.setCurrentText(str(anio))
            self._mes.setCurrentIndex(mes - 1)
            self.blockSignals(False)
            self.cambio.emit()

    @property
    def mes(self) -> int:
        return self._mes.currentIndex() + 1

    @property
    def anio(self) -> int:
        return int(self._anio.currentText())


class ConversionPdf(QThread):
    """Hace el PDF aparte, para que la ventana no se congele mientras Office trabaja."""

    def __init__(self, origen: Path, destino: Path, padre):
        super().__init__(padre)
        self.origen, self.destino, self.error = origen, destino, ""

    def run(self):
        try:
            if self.origen.suffix.lower() == ".pdf":  # ya lo es: solo se copia para unirlo o imprimirlo
                shutil.copyfile(self.origen, self.destino)
            else:
                pdf.convertir(self.origen, self.destino)
        except OSError as error:
            self.error = str(error)
        except pdf.NoSePudoConvertir as error:
            self.error = str(error) or "No se obtuvo respuesta."


def desplegar(boton: QPushButton, pares) -> None:
    """Abre debajo del botón un menú con las maneras de hacer algo. Al elegir una, empieza."""
    menu = QMenu(boton)
    menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    for nombre, hacer in pares:
        accion = menu.addAction(nombre)
        accion.setEnabled(hacer is not None)
        accion.triggered.connect(lambda _=False, h=hacer: despues(h))
    abrir_bajo(boton, menu)


def boton_mas(opciones) -> QPushButton:
    """«Más»: las acciones que se usan poco. «opciones» da los pares de nombre y función al abrirlo; sin función, no se puede usar."""
    boton = QPushButton("Más  ▾")
    boton.clicked.connect(lambda: desplegar(boton, opciones()))
    return boton


def llevar_a(pieza: QWidget, enfocar: QWidget | None = None) -> None:
    """Desplaza la página hasta que esa pieza quede arriba, a la vista."""
    pagina = pieza.parentWidget()
    while pagina and not isinstance(pagina, QScrollArea):
        pagina = pagina.parentWidget()
    if not pagina:
        return

    antes, intentos, iguales = None, 0, 0

    def mover() -> None:
        nonlocal antes, intentos, iguales
        lugar, barra = pieza.mapTo(pagina.widget(), QPoint(0, 0)).y() - 46, pagina.verticalScrollBar()  # también se ve su nombre, que va encima
        barra.setValue(max(0, lugar))
        intentos += 1
        iguales = iguales + 1 if lugar == antes else 0
        antes = lugar
        if iguales < 2 and intentos < 12:
            reloj.start(30)  # quizá la página todavía está creciendo, más en un equipo ocupado
            return
        reloj.deleteLater()
        if enfocar:
            enfocar.setFocus()

    reloj = QTimer(pieza, singleShot=True)  # espera a que la página tenga ya su nuevo tamaño
    reloj.timeout.connect(mover)
    reloj.start(40)


def recordatorio(una, para: str, columna: int = 0) -> QLabel:
    """Una línea junto a los botones de una tabla que dice sobre qué fila actúan.

    «para» son los botones que dependen de la fila, y «columna», la que da el nombre de cada una.
    """
    aviso = texto("", "recordatorio")

    def poner() -> None:
        filas = elegidas(una)
        hay = una.item(filas[0], columna) if filas else None
        aviso.setText(f"Seleccione una fila para usar {para}." if not hay
                      else f"Seleccionado: «{hay.text()}». {para} {'es' if para.count('«') == 1 else 'son'} para esa fila." if len(filas) == 1
                      else f"Seleccionados: {len(filas)}. {para} {'es' if para.count('«') == 1 else 'son'} para todos ellos.")
        poner_visible(aviso, bool(una.rowCount()))

    reloj = QTimer(aviso, singleShot=True, interval=0)  # al llenar la tabla se avisa muchas veces: basta con una
    reloj.timeout.connect(poner)
    una.itemSelectionChanged.connect(poner)
    una.itemChanged.connect(lambda _: reloj.start())
    una.model().rowsRemoved.connect(lambda *_: reloj.start())
    aviso.hide()
    return aviso


class DocumentosDelMes(QFrame):
    """Lista los documentos ya creados de un mes para abrirlos, imprimirlos o pasarlos a PDF.

    Sale de la base, así que sigue ahí al cerrar y volver a abrir el sistema.
    """

    COLUMNAS = ("Documento", "Tipo", "Creado", "Estado")

    def __init__(self, base, tipo: str, nombre: str, crear):
        """«nombre» y «crear» son los del botón que crea el documento. También recibe el botón, como el de arriba."""
        super().__init__(objectName="tarjeta")
        self._base, self._tipo = base, tipo
        self._documentos, self._conversion, self._temporal = [], None, None
        self._por_convertir, self._convertidos, self._fallas = [], [], []
        self._al_terminar, self._total, self._en_curso = None, 0, []
        self.enlace = None
        interior = QVBoxLayout(self)
        interior.setContentsMargins(20, 18, 20, 18)
        interior.setSpacing(12)
        self._titulo = texto("", "seccion")
        self._detalle = texto("", "ayuda")
        interior.addWidget(self._titulo)
        interior.addWidget(self._detalle)
        self.tabla = tabla(self.COLUMNAS, anchas=("Documento",), varias=True)
        interior.addWidget(self.tabla)
        interior.addWidget(recordatorio(self.tabla, "«Vista previa», «Abrir», «Imprimir» y «Crear PDF»"))
        botones = QHBoxLayout()
        self.crear = QPushButton(nombre, objectName="principal")
        self.crear.clicked.connect(lambda _=False: crear(self.crear))
        self._ver, self._abrir = QPushButton("Vista previa"), QPushButton("Abrir")
        self._ver.setToolTip("Muestra cómo quedó, sin abrir Word ni Excel")
        self._imprimir = QPushButton("Imprimir…")
        self._pdf = QPushButton("Crear PDF")
        for pieza in (self.crear, self._ver, self._abrir, self._imprimir, self._pdf):
            botones.addWidget(pieza)
        botones.addStretch()
        interior.addLayout(botones)
        etiquetar(self.tabla, "Estado")
        vestir(self)
        self._ver.clicked.connect(self.ver)
        self._abrir.clicked.connect(self.abrir_elegido)
        self.tabla.cellDoubleClicked.connect(self.abrir_elegido)
        self._imprimir.clicked.connect(self.imprimir)
        self._pdf.clicked.connect(self._crear_pdf)
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        con_menu(self.tabla, self._opciones)

    def crear_solo_arriba(self) -> None:
        """La página ya tiene fijo arriba el botón que los crea."""
        self.crear.hide()

    def barra(self, mes: SelectorDeMes) -> QHBoxLayout:
        """El renglón que va debajo del título: el mes y un enlace a los documentos que ya tiene."""
        fila = QHBoxLayout()
        fila.addWidget(mes, 1)
        self.enlace = QPushButton(objectName="enlace")
        self.enlace.clicked.connect(lambda: llevar_a(self))
        fila.addWidget(self.enlace)
        return fila

    def _opciones(self, _fila: int) -> list:
        libre = self._conversion is None
        return [(self._abrir.text(), self.abrir_elegido if self._abrir.isEnabled() else None),
                ("Vista previa", self.ver if self._ver.isEnabled() else None),
                ("Imprimir…", self.imprimir if libre else None), (self._pdf.text(), self._crear_pdf if self._pdf.isEnabled() else None),
                None, ("Mostrar en su carpeta", lambda: abrir(self.elegidos()[0].archivo.parent))]

    def mostrar_mes(self, anio: int, mes: int, aviso: str = "", elegir: int = 1) -> None:
        """«elegir» es cuántos quedan elegidos: los que se acaban de crear."""
        self._mes = (anio, mes)
        self._repetir = lambda: self.mostrar_mes(anio, mes)
        self._mostrar(documentos_del_mes(self._base, self._tipo, anio, mes), f"Documentos de {MESES[mes - 1]} de {anio}",
                      "Todavía no se ha creado ningún documento de este mes.", aviso, elegir)

    def mostrar_actividad(self, codigo: str, aviso: str = "") -> None:
        self._repetir = lambda: self.mostrar_actividad(codigo)
        self._mostrar(documentos_de_actividad(self._base, codigo) if codigo else [], "Planillas creadas para imprimir",
                      "Todavía no se ha creado ninguna planilla de esta actividad.", aviso, 1)

    def _mostrar(self, documentos: list, titulo: str, ninguno: str, aviso: str, elegir: int) -> None:
        self._documentos = documentos
        cuantos = len(documentos)
        self._titulo.setText(titulo)
        self._detalle.setText(aviso or (
            "Aquí se abren para editarlos, se imprimen o se convierten a PDF. Para elegir varios, arrastre el ratón sobre ellos o use Shift o Ctrl."
            if cuantos else ninguno))
        llenar(self.tabla, (
            (d.archivo.name, {".xlsx": "Excel", ".docx": "Word"}.get(d.archivo.suffix, "PDF"), momento_en_texto(d.creado_en),
             "No se encuentra" if d.falta else "Se editó después de crearlo" if d.editado else "Sin cambios")
            for d in self._documentos))
        self.tabla.setVisible(cuantos > 0)
        if self.enlace:
            self.enlace.setText(f"Ver los ya creados este mes ({cuantos})")
            self.enlace.setVisible(cuantos > 0)
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(cuantos, 6)))
        elegir_filas(self.tabla, range(min(elegir, cuantos)))
        self._segun_eleccion()

    @property
    def todos(self) -> list:
        """Los de Word o Excel, sin sus copias en PDF."""
        return [d for d in self._documentos if not d.es_pdf]

    def elegidos(self) -> list:
        return [self._documentos[f] for f in elegidas(self.tabla) if f < len(self._documentos)]

    def _segun_eleccion(self) -> None:
        cuantos, convirtiendo = len(self.elegidos()), self._conversion is not None
        self._abrir.setEnabled(0 < cuantos <= MAXIMO_PARA_ABRIR)
        self._abrir.setText(f"Abrir los {cuantos} elegidos" if 1 < cuantos <= MAXIMO_PARA_ABRIR else "Abrir para editar" if cuantos == 1 and self._sin_pdf() else "Abrir")
        self._ver.setEnabled(cuantos == 1 and not convirtiendo)
        self._imprimir.setEnabled(cuantos > 0 and not convirtiendo)
        self._pdf.setEnabled((cuantos > 1 or bool(self._sin_pdf())) and not convirtiendo)
        if not convirtiendo:
            self._pdf.setText("Crear PDF  ▾" if cuantos > 1 else "Crear PDF")

    def _sin_pdf(self) -> list:
        return [d for d in self.elegidos() if not d.es_pdf]

    def _existen(self, documentos) -> bool:
        perdidos = [d for d in documentos if not d.archivo.is_file()]
        if not perdidos:
            return True
        avisar(self, "No se encuentra el documento",
               f"«{perdidos[0].archivo.name}» ya no está en la carpeta del sistema. "
               "Es posible que se haya movido, borrado o cambiado de nombre.",
               "Los datos siguen guardados en el sistema, así que puede crear el documento otra vez. Si lo había "
               "editado en Word o Excel, búsquelo en la papelera o en un respaldo.")
        self._repetir()
        return False

    def abrir_elegido(self, *_) -> None:
        documentos = self.elegidos()
        if documentos and self._existen(documentos):
            for documento in documentos[:MAXIMO_PARA_ABRIR]:
                abrir(documento.archivo)

    # --- PDF e impresión: las dos pasan primero por PDF ---

    def _crear_pdf(self) -> None:
        """Con varios elegidos, primero se elige si van juntos."""
        cuantos, sueltos = len(self.elegidos()), len(self._sin_pdf())
        if cuantos == 1:
            self.crear_pdf(juntos=False)
            return
        maneras = [(f"Un solo PDF con los {cuantos}", lambda: self.crear_pdf(juntos=True))]
        if sueltos:
            maneras.append((f"Un PDF por documento ({sueltos})", lambda: self.crear_pdf(juntos=False)))
        desplegar(self._pdf, maneras)

    def crear_pdf(self, juntos: bool) -> None:
        if juntos:
            self._convertir(self._unir_pdf, self.elegidos(), aparte=True)
        else:
            self._convertir(self._anotar_pdf, self._sin_pdf())

    def ver(self) -> None:
        self._convertir(self._mostrar_vista, self.elegidos()[:1], aparte=True)

    def _mostrar_vista(self, archivos: list) -> None:
        from cmc.pantallas.vista import VistaPrevia  # aquí, porque esa ventana usa piezas de este archivo

        VistaPrevia(self, self._en_curso[0].archivo.stem, archivos[0]).exec()

    def imprimir(self) -> None:
        self._convertir(self._enviar_a_imprimir, self.elegidos(), aparte=True)

    def _convertir(self, al_terminar, documentos: list, aparte: bool = False) -> None:
        """Convierte esos documentos y luego llama a «al_terminar». «aparte» usa una carpeta que después se borra."""
        documentos = documentos[::-1]  # la lista va del más nuevo al más antiguo; aquí, en el orden en que se crearon
        if self._conversion or not documentos or not self._existen(documentos):
            return
        self._al_terminar, self._total, self._en_curso = al_terminar, len(documentos), documentos
        self._temporal = TemporaryDirectory(ignore_cleanup_errors=True) if aparte else None
        self._por_convertir = [
            (d.archivo, Path(self._temporal.name) / f"{n}.pdf" if aparte else d.archivo.with_suffix(".pdf"))
            for n, d in enumerate(documentos)]
        self._convertidos, self._fallas = [], []
        self._convertir_siguiente()

    def _convertir_siguiente(self) -> None:
        """Uno por uno, porque Office no trabaja bien con varios a la vez."""
        self._conversion = ConversionPdf(*self._por_convertir.pop(0), self)
        numero = self._total - len(self._por_convertir)
        self._pdf.setText("Preparando el documento…" if self._total == 1 else f"Preparando {numero} de {self._total}…")
        self._conversion.finished.connect(self._pdf_terminado)
        self._conversion.start()
        self._segun_eleccion()

    def _pdf_terminado(self) -> None:
        conversion, self._conversion = self._conversion, None
        (self._fallas if conversion.error else self._convertidos).append(conversion)
        if self._por_convertir:
            self._convertir_siguiente()
            return
        self._segun_eleccion()
        if self._fallas:
            nombres = "\n".join(f"•  {c.origen.name}" for c in self._fallas)
            avisar(self, "No se pudo preparar el documento",
                   "El documento original está bien. Ábralo con el programa que use este equipo y elija ahí «Imprimir» o «Guardar como PDF».\n\n"
                   + nombres, self._fallas[0].error)
        # Un documento unido o impreso a medias confunde: si alguno falló, no se hace.
        if self._convertidos and not (self._temporal and self._fallas):
            self._al_terminar([c.destino for c in self._convertidos])
        if self._temporal:
            self._temporal.cleanup()
            self._temporal = None

    def _anotar_pdf(self, archivos: list) -> None:
        """Deja los PDF recién creados en la lista, elegidos."""
        de = {d.archivo.with_suffix(".pdf"): d.referencia for d in self._en_curso}
        self._mostrar_nuevos({archivo: de[archivo] for archivo in archivos})

    def _mostrar_nuevos(self, creados: dict[Path, str]) -> None:
        for archivo, referencia in creados.items():
            anotar_pdf(self._base, self._tipo, referencia, archivo)
        self._repetir()
        elegir_filas(self.tabla, [n for n, d in enumerate(self._documentos) if d.archivo in creados])
        self._detalle.setText(f"Se creó «{next(iter(creados)).name}» y está elegido en la lista. Para verlo, use «Abrir»."
                              if len(creados) == 1 else
                              f"Se crearon {len(creados)} PDF y están elegidos en la lista. Para verlos, use «Abrir».")
        self.tabla.setFocus()
        llevar_a(self)

    def _unir_pdf(self, archivos: list) -> None:
        if self._tipo == "actividad":
            self._unir_en(archivos, self._en_curso[0].archivo.with_suffix("").name + f" y {len(archivos) - 1} más.pdf",
                          self._en_curso[0].referencia)
            return
        nombres = ", ".join(d.referencia.rsplit(" ", 1)[0] for d in self._en_curso)
        titulo, mes = "Planillas" if self._tipo == "planilla" else "Informes", self._mes
        cuales = nombres if self._tipo == "planilla" and len(nombres) <= 50 else f"{len(archivos)} documentos"
        nombre = re.sub(r'[<>:"/\\|?*]', "-", f"{titulo} {cuales} {mes[0]}-{mes[1]:02d}.pdf")
        self._unir_en(archivos, nombre, f"{nombres} {mes[0]}-{mes[1]:02d}")

    def _unir_en(self, archivos: list, nombre: str, referencia: str) -> None:
        destino = self._en_curso[0].archivo.with_name(nombre)
        try:
            pdf.unir(archivos, destino)
        except (pdf.NoSePudoConvertir, OSError) as error:
            avisar(self, "No se pudo crear el PDF", "Los documentos originales están bien.", str(error))
            return
        self._mostrar_nuevos({destino: referencia})

    def _enviar_a_imprimir(self, archivos: list) -> None:
        from cmc.pantallas.imprimir import imprimir_pdf  # aquí, porque esa ventana usa piezas de este archivo

        imprimir_pdf(self, self._en_curso[0].archivo.stem if len(archivos) == 1 else f"{len(archivos)} documentos", archivos)


# --- Fechas y mensajes -------------------------------------------------------------------


def momento_en_texto(momento: str) -> str:
    """De «2027-02-03T14:05:00-06:00» a «03/02/2027 14:05»."""
    return f"{datetime.fromisoformat(momento):%d/%m/%Y %H:%M}"


def avisar(padre, titulo: str, mensaje: str, detalle: str = "") -> None:
    """Mensaje propio del sistema: qué pasó en grande y qué hacer debajo."""
    ventana = QMessageBox(QMessageBox.Icon.Warning, titulo, mensaje, QMessageBox.StandardButton.Ok, padre)
    ventana.setInformativeText(detalle)
    ventana.exec()


class VentanaConDatos(QDialog):
    """Una ventana que, con la tecla Enter, no se cierra de una vez si algo quedó vacío: primero dice qué falta.

    Con otro Enter continúa así. Cada ventana tiene su texto «self.error» y su función «aceptar».
    """

    _avisado: tuple = ()

    def vacios(self) -> list[tuple[str, QWidget]]:
        """Nombre y campo de cada dato a la vista que está sin escribir."""
        hallados = []
        for formulario in self.findChildren(QFormLayout):
            for fila in range(formulario.rowCount()):
                lugar, rotulo = formulario.itemAt(fila, QFormLayout.ItemRole.FieldRole), formulario.itemAt(fila, QFormLayout.ItemRole.LabelRole)
                pieza = lugar.widget() if lugar else None
                if pieza is None or not pieza.isVisibleTo(self) or not pieza.isEnabled():
                    continue
                campos = [pieza] if isinstance(pieza, QLineEdit) else pieza.findChildren(QLineEdit)
                for campo in campos:
                    if campo.isVisibleTo(self) and campo.isEnabled() and not campo.isReadOnly() and not campo.text().strip():
                        nombre = campo.accessibleName() or (rotulo.widget().text() if rotulo and rotulo.widget() else "")
                        hallados.append((nombre, campo))
        return [(nombre, campo) for nombre, campo in hallados if nombre]

    def keyPressEvent(self, evento) -> None:
        if evento.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter) or isinstance(self.focusWidget(), QPushButton):
            super().keyPressEvent(evento)
            return
        vacios = self.vacios()
        nombres = tuple(nombre for nombre, _ in vacios)
        if not vacios or nombres == self._avisado:
            self.aceptar()
            return
        self._avisado = nombres
        self.error.setText(f"Sin completar: {', '.join(nombres)}. Escriba lo que falte o presione Enter otra vez para continuar así.")
        self.error.show()
        llevar_a(vacios[0][1], vacios[0][1])
        vacios[0][1].setFocus()


class ConAltoJusto:
    """Para una ventana con textos largos: al abrirse mide lo que ocupan ya repartidos en renglones. Qt por sí solo se queda corto."""

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self.ajustar_alto()

    def ajustar_alto(self) -> None:
        self.layout().activate()
        alto = self.layout().totalHeightForWidth(self.width())
        self.resize(self.width(), min(max(alto, self.height()), self.screen().availableGeometry().height() - 60))


class Pestanas(QWidget):
    """Pestañas en que cada hoja ocupa solo su alto. Las de Qt toman todas el de la más larga."""

    def __init__(self, con_marco: bool = True):
        super().__init__()
        self._hojas: list[QWidget] = []
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(0 if con_marco else 14)
        self._barra = QTabBar(drawBase=False, expanding=False)
        columna.addWidget(self._barra)
        marco = QFrame(objectName="tarjeta") if con_marco else QWidget()
        self._interior = QVBoxLayout(marco)
        self._interior.setContentsMargins(0, 0, 0, 0)
        columna.addWidget(marco)
        self._barra.currentChanged.connect(self._mostrar)

    def addTab(self, hoja: QWidget, nombre: str) -> None:
        self._hojas.append(hoja)
        self._interior.addWidget(hoja)
        self._barra.addTab(nombre)
        self._mostrar(self._barra.currentIndex())

    def _mostrar(self, elegida: int) -> None:
        for numero, hoja in enumerate(self._hojas):
            hoja.setVisible(numero == elegida)

    def widget(self, numero: int) -> QWidget:
        return self._hojas[numero]

    def setCurrentIndex(self, numero: int) -> None:
        self._barra.setCurrentIndex(numero)

    def setTabEnabled(self, numero: int, si: bool) -> None:
        self._barra.setTabEnabled(numero, si)


class DialogoCorto(ConAltoJusto, VentanaConDatos):
    """Un formulario corto con su mensaje de error y sus dos botones."""

    def __init__(self, padre, titulo: str, accion: str, ancho: int = 520):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.setMinimumWidth(ancho)
        columna = QVBoxLayout(self)
        columna.setSpacing(10)
        self.columna = QVBoxLayout()
        self.columna.setSpacing(10)
        columna.addLayout(self.columna)
        self.formulario = QFormLayout()
        self.formulario.setVerticalSpacing(10)
        self.formulario.setHorizontalSpacing(16)
        columna.addLayout(self.formulario)
        self.error = texto("", "error")
        self.error.hide()
        columna.addWidget(self.error)
        self.botones = botones = QDialogButtonBox()
        botones.addButton(accion, QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.aceptar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

    def solo_cerrar(self) -> None:
        """Para una que solo muestra algo: sin «Cancelar»."""
        self.botones.removeButton(next(b for b in self.botones.buttons() if b.text() == "Cancelar"))

    def revisar(self) -> None:
        """Cada ventana arma aquí su resultado. Da ValueError con la explicación si algo no es válido."""

    def aceptar(self) -> None:
        try:
            self.revisar()
        except ValueError as error:
            self.error.setText(str(error))
            self.error.show()
            return
        self.accept()


def confirmar(padre, titulo: str, mensaje: str, accion: str, detalle: str = "",
              quita: bool = False, otra: str = "Cancelar") -> bool:
    """Pregunta antes de hacer algo. El botón dice la acción, no solo «Sí»."""
    return preguntar(padre, titulo, mensaje, {accion: "peligro" if quita else "principal"}, detalle, otra) == accion


def preguntar(padre, titulo: str, mensaje: str, acciones: dict[str, str], detalle: str = "",
              ninguna: str = "Cancelar") -> str:
    """Ofrece varias acciones, con el estilo de cada botón. Devuelve la elegida, o vacío si fue «ninguna»."""
    ventana = QMessageBox(QMessageBox.Icon.Question, titulo, mensaje, parent=padre)
    ventana.setInformativeText(detalle)
    botones = {}
    for accion, estilo in acciones.items():
        boton = ventana.addButton(accion, QMessageBox.ButtonRole.AcceptRole)
        _dar_estilo(boton, estilo)
        botones[boton] = accion
    cancelar = ventana.addButton(ninguna, QMessageBox.ButtonRole.RejectRole)
    ventana.setDefaultButton(cancelar)
    ventana.setEscapeButton(cancelar)
    ventana.exec()
    return botones.get(ventana.clickedButton(), "")


def _dar_estilo(boton: QPushButton, nombre: str) -> None:
    """Los botones de un mensaje ya traen su aspecto; hay que pedir que se vuelva a leer."""
    boton.setObjectName(nombre)
    boton.style().unpolish(boton)
    boton.style().polish(boton)


def preguntar_guardar(padre, de_que: str = "la ficha") -> str:
    """Al salir con algo sin guardar. Devuelve «guardar», «salir» o «seguir»."""
    ventana = QMessageBox(QMessageBox.Icon.Question, "Cambios sin guardar",
                          f"Hay datos de {de_que} que no se han guardado.", parent=padre)
    ventana.setInformativeText("¿Qué quiere hacer?")
    guardar = ventana.addButton("Guardar y salir", QMessageBox.ButtonRole.AcceptRole)
    salir = ventana.addButton("Salir sin guardar", QMessageBox.ButtonRole.DestructiveRole)
    seguir = ventana.addButton("Seguir editando", QMessageBox.ButtonRole.RejectRole)
    _dar_estilo(guardar, "principal")
    _dar_estilo(salir, "peligro")
    ventana.setDefaultButton(guardar)
    ventana.setEscapeButton(seguir)
    ventana.exec()
    return {guardar: "guardar", salir: "salir"}.get(ventana.clickedButton(), "seguir")


class DialogoTexto(QDialog):
    """Pide un texto obligatorio. Si falta, lo dice ahí mismo y no se cierra."""

    def __init__(self, padre, titulo: str, explicacion: str, etiqueta: str, accion: str, falta: str,
                 inicial: str = "", quita: bool = False, revisar=None, revisa: str = TEXTO):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.setMinimumWidth(460)
        self._falta, self._revisar = falta, revisar
        columna = QVBoxLayout(self)
        columna.setSpacing(10)
        columna.addWidget(texto(explicacion))
        columna.addWidget(QLabel(etiqueta))
        self.campo = Campo(inicial, revisa=revisa)
        columna.addWidget(self.campo)
        self.error = texto("", "error")
        self.error.hide()
        columna.addWidget(self.error)
        botones = QDialogButtonBox()
        hacer = botones.addButton(accion, QDialogButtonBox.ButtonRole.AcceptRole)
        hacer.setObjectName("peligro" if quita else "principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.revisar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)
        self.campo.textEdited.connect(self.error.hide)

    @property
    def valor(self) -> str:
        return " ".join(self.campo.text().split())

    def revisar(self) -> None:
        falla = self._falta if not self.valor else self._revisar(self.valor) if self._revisar else None
        if not falla:
            self.accept()
            return
        self.error.setText(falla)
        self.error.show()
        self.campo.setFocus()


def pedir_texto(padre, *datos, **opciones) -> str | None:
    """Devuelve lo escrito, o None si se canceló. Recibe lo mismo que DialogoTexto."""
    ventana = DialogoTexto(padre, *datos, **opciones)
    return ventana.valor if ventana.exec() else None


def mostrar_en_la_carpeta(ruta: Path) -> None:
    """Abre el explorador con ese archivo ya seleccionado. Fuera de Windows, abre su carpeta."""
    if sys.platform == "win32":
        subprocess.Popen(f'explorer /select,"{ruta}"')   # con comillas solo en la ruta: es como lo entiende el explorador
    else:
        abrir(ruta.parent)


def abrir(ruta: Path) -> None:
    """Abre un archivo o carpeta con el programa que el equipo use para eso."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta)))

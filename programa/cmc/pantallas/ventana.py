"""Ventana principal: menú a la izquierda y, a la derecha, una pantalla o varias a la vez.

El menú tiene cuatro partes: Inicio y Personas, que son lo de cada día; los programas de este
equipo, que se despliegan para ver sus herramientas; lo general, y lo del sistema.
Lo que se elige en él se abre en el panel activo: el último que se tocó.
"""

from datetime import datetime, timedelta

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QMenu, QPushButton, QSplitter, QVBoxLayout, QWidget

from shiboken6 import isValid

from cmc import NOMBRE
from cmc.datos import consultas, oficinas, programas, responsables
from cmc.datos.base import BaseDeDatos
from cmc.datos.deshacer import NoSePuede
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas import apariencia, atajos, logotipo
from cmc.pantallas.buscar import DialogoBuscar
from cmc.pantallas.controles import abrir_bajo, despues
from cmc.pantallas.iconos import poner_icono
from cmc.pantallas.menu import Menu
from cmc.pantallas.oficina import TODAS
from cmc.pantallas.panel import DE_PROGRAMA, ORDEN, PAGINAS, SISTEMA, Panel, llenar_de_pantallas, ve_la_direccion
from cmc.pantallas.piezas import avisar, texto
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.tareas import programados, respaldo
from cmc.tareas.ortografia import corrector

# El dibujo de cada pantalla en el menú.
ICONOS = {"Inicio": "inicio", "Programas": "proyectos", "Actividades": "actividades", "Personas": "personas", "Trabajo": "documentos", "Respaldos": "respaldos",
          "Ajustes": "ajustes", "resumen": "resumen", "grupos": "grupos", "asistencia": "asistencia", "planilla": "planilla", "actividades": "actividades", "informe": "informe", "Direccion": "direccion"}
MAXIMO_JUNTOS = 3  # una mitad y dos cuartos; con más no se leería nada


class VentanaSuelta(QWidget):
    """Un panel en su propia ventana, por ejemplo para otro monitor. Es la misma sesión."""

    def __init__(self, principal, panel: Panel):
        super().__init__(None, objectName="pagina")
        self._principal, self.panel = principal, panel
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.addWidget(panel)
        panel.show()
        self.resize(900, 700)
        self.setWindowTitle(panel.titulo())
        atajos.poner_atajos(self, lambda clave: principal.al_atajo(clave, self.panel))

    def con_el_raton(self, atras: bool, _donde: QWidget) -> None:
        self.panel.atras() if atras else self.panel.adelante()

    def closeEvent(self, evento) -> None:
        """Con «panel» vacío, es que regresó a la ventana principal."""
        if self.panel and not self.panel.puede_cerrar():
            evento.ignore()
            return
        self._principal.se_cerro(self)
        evento.accept()


class _RespaldoAparte(QThread):
    """Hace el respaldo sin detener la ventana, con su propia conexión a la base."""

    def __init__(self, archivo, momento: datetime, aqui: bool, copia: bool, padre):
        super().__init__(padre)
        self._archivo, self.momento, self._aqui, self._copia, self.error = archivo, momento, aqui, copia, ""

    def run(self) -> None:
        base = None
        try:
            base = BaseDeDatos(self._archivo)
            if self._aqui:
                respaldo.respaldar_automatico(base, self.momento, programado=True)
            if self._copia:
                programados.copiar(base, self.momento)
        except Exception as error:  # nada de lo que pase aquí debe cerrar el sistema
            self.error = str(error) or type(error).__name__
        finally:
            if base:
                base.cerrar()


class VentanaPrincipal(QMainWindow):
    cambiar_responsable = Signal()

    def __init__(self, base):
        super().__init__()
        self._base = base
        PREFERENCIAS.base = base
        apariencia.aplicar()
        self.quiere_restaurar = False
        self.instalador = None  # el de una versión nueva, para abrirlo al cerrar
        corrector(base)  # el diccionario se carga aparte, mientras se arma la ventana
        self.setWindowTitle(NOMBRE)
        self.setMinimumSize(900, 560)
        self._ultima = PREFERENCIAS.leer("ultima vez", {})  # tamaño, pantallas y filtros
        self._filtros: dict[str, dict] = self._ultima.get("filtros", {})
        self._abrir_como_estaba()
        self._abiertos = {base.programa_id}   # programas desplegados en el menú
        self._conocidos = [p.id for p in programas.a_la_vista(base)]
        self._oficina = oficinas.en_uso(base)
        self._puntos: list[tuple[QPushButton, str, str, str, str]] = []
        self.panel = Panel(self, base, self._filtros)  # el activo
        self.paneles: list[Panel] = [self.panel]       # los de esta ventana, en orden
        self.sueltas: list[VentanaSuelta] = []

        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        if consultas.leer_configuracion(base, "datos_de_prueba"):
            derecha.addWidget(texto("Versión de prueba: las personas que aparecen son inventadas. "
                                    "Todavía no registre datos reales.", "avisoGeneral"))
        self._mitades, self._cuartos = QSplitter(Qt.Orientation.Horizontal), QSplitter(Qt.Orientation.Vertical)
        for partes in (self._mitades, self._cuartos):
            partes.setChildrenCollapsible(False)
            partes.setHandleWidth(6)
        derecha.addWidget(self._mitades, 1)

        centro, self._derecha = QWidget(objectName="pagina"), QWidget(objectName="pagina")
        self._derecha.setLayout(derecha)
        fila = QHBoxLayout(centro)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        self._lugar_del_menu = QWidget()
        fila.addWidget(self._lugar_del_menu)
        fila.addWidget(self._derecha, 1)
        self.setCentralWidget(centro)
        self.menu = Menu(centro)
        self.menu.quien.setObjectName("quien")
        self.menu.quien.clicked.connect(self.cambiar_responsable)
        self.menu.cambio.connect(self._dar_lugar_al_menu)
        self.menu.se_mueve.connect(lambda ancho: self._derecha.move(ancho, 0))
        self.menu.buscar.connect(self.buscar)
        self.menu.paralelo.clicked.connect(self._al_elegir_como)
        self.menu.oficina.clicked.connect(self._al_elegir_oficina)
        self.menu.deshacer.clicked.connect(lambda: self.deshacer())
        self.menu.rehacer.clicked.connect(lambda: self.deshacer(rehacer=True))
        self._fin_de_accion = QTimer(self, singleShot=True, interval=0)
        self._fin_de_accion.timeout.connect(self._al_terminar_accion)
        base.recordar_acciones(self._al_guardar)
        self._zona = self.menu.zona
        self._dar_lugar_al_menu()
        atajos.rotular(self.menu)
        atajos.poner_atajos(self, self.al_atajo)

        self._acomodar()
        self.poner_logo()
        self.mostrar_responsable()
        self._regresar_a_lo_ultimo()
        self._vigia = QTimer(self, interval=1500)
        self._vigia.timeout.connect(self._vigilar)
        self._abierta, self._respaldando, self._no_antes = datetime.now(), None, datetime.min
        self._turno = QTimer(self, interval=60_000)  # cada minuto mira si toca un respaldo programado
        self._turno.timeout.connect(self.respaldar_si_toca)
        self._con_foco: Panel | None = None
        self._foco = QTimer(self, singleShot=True, interval=0)
        self._foco.timeout.connect(self._al_cambiar_foco)
        QApplication.instance().focusChanged.connect(self._foco.start)

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        self._vigia.start()
        self._turno.start()

    def hideEvent(self, evento) -> None:
        super().hideEvent(evento)
        self._vigia.stop()
        self._turno.stop()

    # --- El panel activo: lo que se pide a la ventana se hace en él ---

    @property
    def _actual(self) -> str:
        return self.panel.actual

    @property
    def recorrido(self):
        return self.panel.recorrido

    def pagina(self, clave: str) -> QWidget:
        return self.panel.pagina(clave)

    def ir_a(self, clave: str, programa_id: str = "") -> None:
        self.panel.ir_a(clave, programa_id, del_menu=True)

    def al_ir_a(self, panel: Panel) -> None:
        """Un panel cambió de pantalla."""
        if panel is self.panel:
            if panel.actual in DE_PROGRAMA:
                self._abiertos.add(panel.base.programa_id)
            self._armar_menu()

    # --- Varias pantallas a la vez ---

    def todos_los_paneles(self) -> list[Panel]:
        return [*self.paneles, *(s.panel for s in self.sueltas)]

    def _nuevo_panel(self, clave: str, programa_id: str) -> Panel:
        nuevo = Panel(self, self._base.otra_vista(), self._filtros)
        nuevo.base.programa_id = self.panel.base.programa_id
        nuevo.ir_a(clave, programa_id)
        return nuevo

    def abrir_al_lado(self, clave: str, programa_id: str = "") -> None:
        """La agrega junto a las que se ven. Si ya no cabe otra, la abre en su propia ventana."""
        if len(self.paneles) >= MAXIMO_JUNTOS:
            self.abrir_en_ventana(clave, programa_id)
            return
        self.paneles.append(self._nuevo_panel(clave, programa_id))
        self._acomodar()
        self.activar(self.paneles[-1])

    def abrir_en_ventana(self, clave: str, programa_id: str = "") -> None:
        self._soltar(self._nuevo_panel(clave, programa_id))

    def _soltar(self, panel: Panel) -> None:
        suelta = VentanaSuelta(self, panel)
        self.sueltas.append(suelta)
        panel.franja.mostrar(True, False, True)
        lugar = self.pos()
        suelta.move(lugar.x() + 40 * len(self.sueltas), lugar.y() + 40 * len(self.sueltas))
        suelta.show()

    def cambiar_de_lugar(self, panel: Panel) -> None:
        """De la ventana principal a una propia, o de regreso."""
        if panel in self.paneles:
            self._quitar(panel)
            self._soltar(panel)
            return
        if len(self.paneles) >= MAXIMO_JUNTOS:
            avisar(self, "No cabe otra pantalla", "La ventana principal ya tiene tres pantallas. Cierre una para regresar esta.")
            return
        suelta = next(s for s in self.sueltas if s.panel is panel)
        self.paneles.append(panel)
        self._acomodar()
        suelta.panel = None
        suelta.close()
        self.activar(panel)
        self.activateWindow()

    def cerrar_panel(self, panel: Panel) -> None:
        if len(self.paneles) > 1 and panel.puede_cerrar():
            self._quitar(panel)
            panel.deleteLater()

    def _quitar(self, panel: Panel) -> None:
        """Lo saca de la ventana principal. Los demás ocupan su lugar."""
        self.paneles.remove(panel)
        panel.setParent(None)
        if self.panel is panel:
            self.panel = self.paneles[0]
        self._acomodar()
        self.activar(self.panel)

    def se_cerro(self, suelta: VentanaSuelta) -> None:
        self.sueltas.remove(suelta)
        suelta.deleteLater()

    def dejar(self, cuantos: int) -> None:
        """Una, dos o tres pantallas. Para agregar, repite la que se ve; para quitar, empieza por la última."""
        while len(self.paneles) < cuantos:
            self.abrir_al_lado(self._actual, self.panel.base.programa_id if self._actual in DE_PROGRAMA else "")
        while len(self.paneles) > cuantos:
            antes = len(self.paneles)
            self.cerrar_panel(self.paneles[-1])
            if len(self.paneles) == antes:  # tiene algo sin guardar y se prefirió seguir en ella
                return

    def _acomodar(self) -> None:
        """Una sola, dos lado a lado, o una mitad y dos cuartos."""
        for lugar, panel in enumerate(self.paneles):
            (self._cuartos if lugar and len(self.paneles) == 3 else self._mitades).addWidget(panel)
            panel.show()
        if len(self.paneles) == 3:
            self._mitades.addWidget(self._cuartos)
            self._cuartos.setSizes([1000, 1000])
        else:
            self._cuartos.setParent(None)
        self._cuartos.setVisible(len(self.paneles) == 3)
        self._mitades.setSizes([1000] * self._mitades.count())
        self._marcar_el_activo()

    def _marcar_el_activo(self) -> None:
        for panel in self.paneles:
            panel.franja.mostrar(len(self.paneles) > 1, panel is self.panel, False)

    def activar(self, panel: Panel) -> None:
        """El menú y los atajos pasan a trabajar con ese panel."""
        if panel is not self.panel:
            self.panel.al_dejarlo()
            self.panel = panel
        self._marcar_el_activo()
        self._armar_menu()

    def _al_cambiar_foco(self) -> None:
        """Se hizo clic en otro panel, de esta ventana o de una suelta.

        Llega un instante después de la señal, por el reloj: la pieza que pierde el foco puede estar borrándose, y
        tocarla en ese momento cierra el programa. Así, además, si se tocó una fila ya quedó elegida.
        """
        ahora = QApplication.focusWidget()
        panel = next((p for p in self.todos_los_paneles() if p.isAncestorOf(ahora)), None) if ahora else None
        if panel is None or panel is self._con_foco:
            return
        if self._con_foco in self.todos_los_paneles():
            self._con_foco.al_dejarlo()
        self._con_foco = panel
        if panel in self.paneles and panel is not self.panel:
            self.activar(panel)
        panel.al_volver_a_el()

    def _al_elegir_como(self) -> None:
        """El botón del menú: cómo se acomodan las pantallas."""
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for cuantos, nombre in enumerate(("Una sola pantalla", "Dos, lado a lado", "Tres: una mitad y dos cuartos"), 1):
            opcion = menu.addAction(nombre)
            opcion.setCheckable(True)
            opcion.setChecked(len(self.paneles) == cuantos)
            opcion.triggered.connect(lambda _=False, c=cuantos: despues(lambda: self.dejar(c)))
        menu.addSeparator()
        llenar_de_pantallas(menu.addMenu("Abrir al lado"), self._base, self.abrir_al_lado)
        llenar_de_pantallas(menu.addMenu("Abrir en otra ventana"), self._base, self.abrir_en_ventana)
        abrir_bajo(self.menu.paralelo, menu)

    def editando(self, actividad_id: str) -> bool:
        """Si alguna pantalla tiene cambios sin guardar de esa actividad."""
        return any(p.sin_guardar() for panel in self.todos_los_paneles() for p in panel.con_esa_actividad(actividad_id))

    def recargar_actividad(self, actividad_id: str) -> None:
        """Cambió desde otra pantalla: la que está abierta muestra lo nuevo."""
        for panel in self.todos_los_paneles():
            for pagina in panel.con_esa_actividad(actividad_id):
                pagina.editor.cargar(actividad_id)

    # --- Buscar y atajos ---

    def buscar(self, panel: Panel | None = None) -> None:
        panel = panel or self.panel
        ventana = DialogoBuscar(panel.window(), panel.base)
        if not ventana.exec():
            return
        clase, que, programa_id = ventana.elegido
        if clase == "persona":
            panel.abrir_ficha(que)
        elif clase == "grupo":
            panel.ir_a("grupos", programa_id)
            panel.pagina("grupos").elegir(que, editar=False)
        elif clase == "actividad":
            panel.abrir_actividad(que, programa_id)
        elif clase == "pantalla":
            panel.ir_a(que, programa_id)

    def al_atajo(self, clave: str, panel: Panel | None = None) -> None:
        if clave == "buscar":
            self.buscar(panel)
        elif clave in ("deshacer", "rehacer"):
            self.deshacer(clave == "rehacer")
        elif clave == "menu":
            self.menu.abrir(not self.menu.abierto)
        else:
            (panel or self.panel).al_atajo(clave)

    # --- Deshacer y rehacer ---

    def deshacer(self, rehacer: bool = False) -> None:
        """Lo último que se guardó, en cualquier pantalla. Lo escrito sin guardar no se pierde: primero hay que decidir sobre ello."""
        pagina = self.panel.pagina(self.panel.actual)
        if any(panel.sin_guardar() for panel in self.todos_los_paneles()):
            pagina.hecho("Primero guarde o descarte lo que está escribiendo")
            return
        antes, acciones = programas.todos(self._base), self._base.acciones
        try:
            nombre = acciones.rehacer() if rehacer else acciones.deshacer()
        except NoSePuede as razon:
            avisar(self, "Ya no se puede deshacer", str(razon), "Los datos quedaron como estaban.")
            return
        if nombre:
            if programas.todos(self._base) != antes:
                self.al_cambiar_programas()
            for panel in self.todos_los_paneles():
                panel.ponerse_al_dia()
            self.mostrar_responsable()
        dicho = f"{'Se rehizo' if rehacer else 'Se deshizo'}: {nombre[:1].lower()}{nombre[1:]}" if nombre else f"No hay nada que {'rehacer' if rehacer else 'deshacer'}"
        self.panel.pagina(self.panel.actual).avisar_sin_nombrar(dicho)
        self._decir_que_se_deshace()

    def _al_guardar(self) -> None:
        """Lo que se guarde hasta que termine lo que la persona pidió es una sola acción."""
        if isValid(self):  # la base puede seguir en uso cuando esta ventana ya no existe
            self._fin_de_accion.start()

    def _al_terminar_accion(self) -> None:
        self._base.acciones.cerrar()
        self._decir_que_se_deshace()

    def _decir_que_se_deshace(self) -> None:
        self.menu.poner_acciones(self._base.acciones.siguiente, self._base.acciones.por_rehacer)

    def con_el_raton(self, atras: bool, donde: QWidget) -> None:
        """Los botones de atrás y adelante que algunos ratones tienen a un lado. Sirven para el panel donde está el ratón."""
        panel = next((p for p in self.paneles if p.isAncestorOf(donde)), self.panel)
        panel.atras() if atras else panel.adelante()

    # --- Aspecto ---

    def _dar_lugar_al_menu(self) -> None:
        self._lugar_del_menu.setFixedWidth(self.menu.ocupa)

    def al_cambiar_aspecto(self) -> None:
        self.poner_logo()  # el municipal tiene otras letras en los temas oscuros
        self.menu.reajustar()
        self._dar_lugar_al_menu()
        self._armar_menu()

    def poner_logo(self) -> None:
        self.menu.poner_logo(logotipo.para_el_menu(self._base))
        for panel in self.todos_los_paneles():
            panel.pagina("Inicio").poner_logo()

    # --- Dónde se quedó ---

    def _abrir_como_estaba(self) -> None:
        pantalla = self.screen().availableGeometry()
        ancho, alto = self._ultima.get("tamano", (1160, 780))
        self.resize(min(max(ancho, 900), pantalla.width()), min(max(alto, 560), pantalla.height()))
        if self._ultima.get("maximizada"):
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def _regresar_a_lo_ultimo(self) -> None:
        """Las últimas pantallas, si todavía existen. Si hay una actividad por recuperar, Inicio, que es donde se ofrece."""
        if self.pagina("Inicio").hay_por_recuperar():
            self.ir_a("Inicio")
            return
        self.ir_a(*self._si_existe(*self._ultima.get("pantalla", ("Inicio", ""))))
        primero = self.panel
        for clave, programa_id in self._ultima.get("al lado", [])[:MAXIMO_JUNTOS - 1]:
            self.abrir_al_lado(*self._si_existe(clave, programa_id))
        self.activar(primero)

    def existe(self, clave: str, programa_id: str) -> bool:
        return self._si_existe(clave, programa_id) == (clave, programa_id)

    def _si_existe(self, clave: str, programa_id: str) -> tuple[str, str]:
        if clave in DE_PROGRAMA:
            programa = next((p for p in programas.de_este_equipo(self._base) if p.id == programa_id), None)
            return (clave, programa_id) if programa and clave in programa.paginas else ("Inicio", "")
        return (clave if clave in PAGINAS else "Inicio"), ""

    def _recordar_donde_se_quedo(self) -> None:
        for panel in self.todos_los_paneles():
            panel.recordar_filtros()
        mide = self.normalGeometry() if self.isMaximized() else self.geometry()
        lugares = [[p.actual, p.base.programa_id if p.actual in DE_PROGRAMA else ""] for p in self.paneles]
        PREFERENCIAS.guardar("ultima vez", {
            "tamano": [mide.width(), mide.height()], "maximizada": self.isMaximized(), "pantalla": lugares[0], "al lado": lugares[1:],
            "filtros": {clave: filtros for clave, filtros in self._filtros.items() if filtros}})

    # --- Menú ---

    def _armar_menu(self) -> None:
        self._mostrar_oficina()
        lugar = self._zona.verticalScrollBar().value()
        interior = QWidget(objectName="menuInterior")
        self._puntos, self._rotulos = [], []
        self._columna = QVBoxLayout(interior)
        self._columna.setContentsMargins(0, 4, 6, 0)
        self._columna.setSpacing(1)
        self._boton("Inicio", "Inicio")
        self._boton("Personas", "Personas")
        self._rotulo("EN ESTE EQUIPO")
        for programa in programas.a_la_vista(self._base):
            abierto = programa.id in self._abiertos
            cabeza = self.menu.boton(f"{programa.nombre}  {'▾' if abierto else '▸'}", "proyecto_abierto" if abierto else "proyecto", objectName="programa")
            cabeza.setToolTip(f"{programa.nombre}: {'ocultar' if abierto else 'ver'} sus herramientas")
            cabeza.clicked.connect(lambda _=False, p=programa.id: self._desplegar(p))
            cabeza.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            cabeza.customContextMenuRequested.connect(
                lambda lugar, b=cabeza, p=programa: self.menu_de_programa(p).popup(b.mapToGlobal(lugar)))
            self._columna.addWidget(cabeza)
            if not abierto:  # plegado, el punto va en su nombre
                self._puntos.append((cabeza, cabeza.text(), "", programa.id, "proyecto"))
            for clave in sorted(programa.paginas, key=ORDEN.index) if abierto else ():
                self._boton(clave, HERRAMIENTAS[clave].nombre, programa.id)
        self._rotulo("GENERAL")
        self._boton("Actividades", "Actividades")
        self._boton("informe", "Informes mensuales")
        if ve_la_direccion(self._base):
            self._boton("Direccion", "Dirección")
        self._boton("Trabajo", "Documentos")
        self._boton("Programas", "Proyectos")
        self._rotulo("SISTEMA")
        for nombre in SISTEMA:
            self._boton(nombre, nombre)
        self._columna.addStretch()
        self.menu.poner_contenido(interior, self._rotulos)
        self._poner_puntos()
        self._zona.verticalScrollBar().setValue(lugar)

    def menu_de_programa(self, programa) -> QMenu:
        """El menú del botón derecho sobre un programa."""
        def cambiar():
            self.ir_a("Programas")
            self.pagina("Programas").cambiar(programa.id)

        def ocultar():
            programas.mostrar_en_este_equipo(self._base, programa.id, False)
            self.al_cambiar_programas()
            self.pagina(self._actual).al_mostrar()

        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for nombre, hacer in (("Editar proyecto…", cambiar), ("Ocultar en este equipo", ocultar)):
            menu.addAction(nombre).triggered.connect(lambda _=False, h=hacer: despues(h))
        return menu

    def _al_menu(self, clave: str, programa_id: str) -> None:
        """Con Ctrl presionada, la abre al lado de la que se ve."""
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier:
            self.abrir_al_lado(clave, programa_id)
            self._armar_menu()
        else:
            self.ir_a(clave, programa_id)

    def _opciones_de_pantalla(self, clave: str, programa_id: str) -> QMenu:
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for nombre, hacer in (("Abrir aquí", self.ir_a), ("Abrir al lado", self.abrir_al_lado), ("Abrir en otra ventana", self.abrir_en_ventana)):
            menu.addAction(nombre).triggered.connect(lambda _=False, h=hacer: despues(lambda: h(clave, programa_id)))
        return menu

    def _rotulo(self, nombre: str) -> None:
        self._columna.addSpacing(3)
        uno = self.menu.rotulo(nombre)
        self._rotulos.append((uno, nombre))
        self._columna.addWidget(uno)

    def _boton(self, clave: str, nombre: str, programa_id: str = "") -> None:
        boton = self.menu.boton(nombre, ICONOS[clave], objectName="herramienta" if programa_id else "", checkable=True)
        aqui = clave == self._actual and programa_id in ("", self.panel.base.programa_id)
        boton.setChecked(aqui and (clave != "informe" or self.panel.desde_proyecto == bool(programa_id)))
        boton.clicked.connect(lambda _=False: self._al_menu(clave, programa_id))
        boton.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        boton.customContextMenuRequested.connect(lambda lugar: self._opciones_de_pantalla(clave, programa_id).popup(boton.mapToGlobal(lugar)))
        self._columna.addWidget(boton)
        self._puntos.append((boton, nombre, clave, programa_id, ICONOS[clave]))

    # --- Lo que no se ha guardado ---

    def _vigilar(self) -> None:
        self._poner_puntos()
        self._advertir_repetidos()

    def _poner_puntos(self) -> None:
        """Un punto en el dibujo y junto al nombre de la pantalla que tiene cambios sin guardar."""
        pendientes = set().union(*(p.sin_guardar() for p in self.todos_los_paneles()))
        for boton, nombre, clave, programa_id, icono in self._puntos:
            si = any(p == programa_id and clave in ("", c) for c, p in pendientes)
            texto_nuevo = f"{nombre}  ●" if si else nombre
            if boton.text() != texto_nuevo:
                boton.setText(texto_nuevo)
                poner_icono(boton, icono, "menu_texto", "menu_elegido_texto", si)
            if clave:
                boton.setToolTip("Hay cambios sin guardar" if si else "")

    def _advertir_repetidos(self) -> None:
        """La misma ficha o actividad abierta en dos pantallas, con cambios en una: se guardaría encima."""
        paneles = self.todos_los_paneles()
        abiertos = [p.se_edita() for p in paneles] if len(paneles) > 1 else [None]
        for panel, que in zip(paneles, abiertos):
            otros = [p for p, otro in zip(paneles, abiertos) if p is not panel and que and otro == que]
            con_cambios = any(p.pagina(p.actual).sin_guardar() for p in (panel, *otros)) if otros else False
            panel.franja.advertir("También está abierta en otra pantalla, con cambios sin guardar. Siga en una sola." if con_cambios else "")

    def _desplegar(self, programa_id: str) -> None:
        self._abiertos ^= {programa_id}
        self._armar_menu()

    def al_cambiar_programas(self) -> None:
        """Se creó, cambió u ocultó un programa."""
        visibles = [p.id for p in programas.a_la_vista(self._base)]
        for panel in self.todos_los_paneles():
            suyo = panel.base.programa_id
            panel.rehacer(suyo if suyo in visibles else next(iter(visibles), None))
        nuevos = [p for p in visibles if p not in self._conocidos]
        self._abiertos.update(nuevos)
        self._conocidos = visibles
        self._armar_menu()
        for panel in self.todos_los_paneles():
            if panel.actual not in DE_PROGRAMA and not panel.pagina(panel.actual).sin_guardar():
                panel.pagina(panel.actual).ponerse_al_dia()

    # --- La oficina que se ve ---

    def _al_elegir_oficina(self) -> None:
        en_uso = oficinas.en_uso(self._base)
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for nombre, cual in [(TODAS, None), *((o.nombre, o.id) for o in oficinas.con_algo(self._base) if not o.es_direccion)]:
            opcion = menu.addAction(nombre.replace("&", "&&"))
            opcion.setCheckable(True)
            opcion.setChecked(cual == (en_uso and en_uso.id))
            opcion.triggered.connect(lambda _=False, c=cual: despues(lambda: self.ver_oficina(c)))
        abrir_bajo(self.menu.oficina, menu)

    def ver_oficina(self, oficina_id: str | None) -> None:
        oficinas.usar(self._base, oficina_id)
        self.al_cambiar_programas()

    def _mostrar_oficina(self) -> None:
        """El botón solo aparece cuando hay más de una."""
        self._oficina = oficinas.en_uso(self._base)
        self.menu.poner_oficina(self._oficina.nombre if self._oficina else TODAS, len(oficinas.con_algo(self._base)) > 1)

    def mostrar_responsable(self) -> None:
        if oficinas.en_uso(self._base) != self._oficina:   # entró alguien de otra oficina
            self.al_cambiar_programas()
        nombre = dict(responsables.todos(self._base)).get(self._base.responsable_id, "Sin nombre")
        self.menu.quien.setText(f"En uso por: {nombre}\nCambiar de persona")
        self.pagina("Inicio").al_mostrar()

    # --- Respaldos programados ---

    def respaldar_si_toca(self, ahora: datetime | None = None) -> None:
        ahora = ahora or datetime.now()
        if self._respaldando or ahora < self._no_antes:
            return
        aqui, copia = programados.toca_en_este_equipo(self._base, ahora, self._abierta), programados.toca_la_copia(self._base, ahora)
        if aqui or copia:
            self._respaldando = _RespaldoAparte(self._base.archivo, ahora, aqui, copia, self)
            self._respaldando.finished.connect(self._al_respaldar_aparte)
            self._respaldando.start()

    def _al_respaldar_aparte(self) -> None:
        hecho, self._respaldando = self._respaldando, None
        if hecho.error:  # no interrumpe: queda dicho en «Inicio» y se intenta otra vez más tarde
            self._no_antes = hecho.momento + timedelta(hours=1)
        for panel in self.todos_los_paneles():
            if panel.actual in ("Inicio", "Respaldos"):
                panel.pagina(panel.actual).al_mostrar()

    # --- Cerrar ---

    def al_restaurar(self) -> None:
        self.quiere_restaurar = self.close()

    def al_actualizar(self, instalador) -> None:
        if self.close():  # antes hace el respaldo del día
            self.instalador = instalador

    def closeEvent(self, evento) -> None:
        """Al cerrar, guarda lo que se estaba escribiendo y hace el respaldo del día."""
        for panel in self.todos_los_paneles():
            if panel.sin_guardar() and panel in self.paneles:
                self.activar(panel)
            if not panel.puede_cerrar():  # se muestra aquello por lo que se pregunta
                evento.ignore()
                return
        self._recordar_donde_se_quedo()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        if self._respaldando:
            self._respaldando.wait()
        try:
            respaldo.respaldar_automatico(self._base, datetime.now())
        except (respaldo.ErrorDeRespaldo, OSError) as error:
            QApplication.setOverrideCursor(Qt.CursorShape.ArrowCursor)
            avisar(self, "Respaldo del día", "No se pudo hacer el respaldo automático de hoy. Los datos registrados "
                   "están guardados.", str(error))
            QApplication.restoreOverrideCursor()
        finally:
            QApplication.restoreOverrideCursor()
        for suelta in list(self.sueltas):
            suelta.panel = None
            suelta.close()
        evento.accept()

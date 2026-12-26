"""Ventana principal: menú a la izquierda y la página elegida a la derecha.

El menú tiene cuatro partes: Inicio, los programas de este equipo, que se despliegan para
ver sus herramientas, las personas, que son comunes a todos, y lo del sistema.
"""

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMainWindow, QMenu, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from cmc import ENTREGA, NOMBRE, VERSION
from cmc.datos import consultas, programas, responsables
from cmc.pantallas.actividades import PaginaActividades, PaginaTodasLasActividades
from cmc.pantallas.ajustes import PaginaAjustes
from cmc.pantallas.grupos import PaginaGrupos
from cmc.pantallas.informe import PaginaInforme
from cmc.pantallas.inicio import PaginaInicio
from cmc.pantallas.personas import PaginaPersonas
from cmc.pantallas.controles import despues
from cmc.pantallas.piezas import avisar, texto
from cmc.pantallas.planilla import PaginaPlanilla
from cmc.pantallas.programas import PaginaProgramas
from cmc.pantallas.respaldos import PaginaRespaldos
from cmc.pantallas.resumen import PaginaResumen
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.tareas import respaldo, sesion
from cmc.tareas.ortografia import corrector

COMUNES = {"Inicio": PaginaInicio, "Programas": PaginaProgramas, "Actividades": PaginaTodasLasActividades,
           "Personas": PaginaPersonas}
SISTEMA = {"Respaldos": PaginaRespaldos, "Ajustes": PaginaAjustes}
# La página de cada herramienta de «reglas/catalogos.py».
DE_PROGRAMA = {"resumen": PaginaResumen, "grupos": PaginaGrupos, "planilla": PaginaPlanilla,
               "actividades": PaginaActividades, "informe": PaginaInforme}
PAGINAS = COMUNES | SISTEMA | DE_PROGRAMA


class VentanaPrincipal(QMainWindow):
    cambiar_responsable = Signal()

    def __init__(self, base):
        super().__init__()
        self._base = base
        self.quiere_restaurar = False
        corrector(base)  # el diccionario se carga aparte, mientras se arma la ventana
        self.setWindowTitle(NOMBRE)
        self.resize(1160, 780)
        self.setMinimumSize(900, 560)
        self._actual = "Inicio"
        self._abiertos = {base.programa_id}   # programas desplegados en el menú
        self._conocidos = [p.id for p in programas.de_este_equipo(base)]
        self._paginas: dict[str, QWidget] = {}
        self._en_espera: dict[str, dict[str, QWidget]] = {}  # de otros programas, con algo sin guardar
        self._puntos: list[tuple[QPushButton, str, str, str]] = []
        self.paginas = QStackedWidget()

        menu = QWidget(objectName="menu")
        menu.setFixedWidth(246)
        columna = QVBoxLayout(menu)
        columna.setContentsMargins(14, 22, 8, 16)
        columna.addWidget(QLabel(NOMBRE, objectName="marca"))
        self._zona = QScrollArea()
        self._zona.setWidgetResizable(True)
        self._zona.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        columna.addWidget(self._zona, 1)
        self._quien = QPushButton(objectName="quien")
        self._quien.setToolTip("Elegir a otra persona, sin cerrar el sistema")
        self._quien.clicked.connect(self.cambiar_responsable)
        columna.addWidget(self._quien)
        columna.addWidget(texto(f"{ENTREGA}\nVersión {VERSION}"))

        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        if consultas.leer_configuracion(base, "datos_de_prueba"):
            derecha.addWidget(texto("Versión de prueba: las personas que aparecen son inventadas. "
                                    "Todavía no registre datos reales.", "avisoGeneral"))
        derecha.addWidget(self.paginas)

        centro = QWidget(objectName="pagina")
        fila = QHBoxLayout(centro)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        fila.addWidget(menu)
        fila.addLayout(derecha, 1)
        self.setCentralWidget(centro)

        self.pagina("Inicio").ir_a.connect(self.ir_a)
        self.pagina("Inicio").registrar.connect(self._registrar_persona)
        self.pagina("Inicio").cambio.connect(self._al_cambiar_programas)
        self.pagina("Programas").cambio.connect(self._al_cambiar_programas)
        self.pagina("Respaldos").reiniciar.connect(self._al_restaurar)
        self.pagina("Ajustes").cambiaron_nombres.connect(self.mostrar_responsable)
        self.mostrar_responsable()
        self.ir_a("Inicio")
        self._vigia = QTimer(self, interval=1500)
        self._vigia.timeout.connect(self._poner_puntos)
        self._vigia.start()

    # --- Páginas ---

    def pagina(self, clave: str) -> QWidget:
        """La página, que se arma la primera vez que hace falta."""
        if clave not in self._paginas:
            self._paginas[clave] = nueva = PAGINAS[clave](self._base)
            nueva.pide_ficha.connect(self._abrir_ficha)
            nueva.pide_grupo.connect(self._abrir_grupo)
            self.paginas.addWidget(nueva)
        return self._paginas[clave]

    def ir_a(self, clave: str, programa_id: str = "") -> None:
        """Abre una sección común o, con «programa_id», una herramienta de ese programa."""
        if programa_id and programa_id != self._base.programa_id:
            self._usar_programa(programa_id)
        self._actual = clave
        if clave in DE_PROGRAMA:
            self._abiertos.add(self._base.programa_id)
        pagina = self.pagina(clave)
        self.paginas.setCurrentWidget(pagina)
        self._armar_menu()
        pagina.setFocus()
        pagina.al_mostrar()

    def _usar_programa(self, programa_id: str | None) -> None:
        """Guarda lo que estaba escrito y quita las páginas del programa anterior.

        La que tiene algo sin guardar no se quita: espera como está hasta que se regrese a ese programa.
        """
        for clave in DE_PROGRAMA:
            if clave in self._paginas and self._paginas[clave].sin_guardar():
                self._en_espera.setdefault(self._base.programa_id, {})[clave] = self._paginas.pop(clave)
                continue
            anterior = self._paginas.pop(clave, None)
            if anterior:
                if hasattr(anterior, "guardar"):
                    anterior.guardar()
                self.paginas.removeWidget(anterior)
                anterior.deleteLater()
        sesion.poner_programa(self._base, programa_id)
        self._paginas |= self._en_espera.pop(programa_id, {})

    def _registrar_persona(self) -> None:
        self.ir_a("Personas")
        pagina = self.pagina("Personas")
        if pagina.puede_salir():
            pagina.abrir_ficha("")

    def _abrir_ficha(self, persona_id: str) -> None:
        """Abre la ficha y, al terminar, regresa a la página de donde se pidió."""
        origen = self._actual
        self.ir_a("Personas")
        pagina = self.pagina("Personas")
        if pagina.puede_salir():
            pagina.abrir_ficha(persona_id, regresar=lambda: self.ir_a(origen))

    def _abrir_grupo(self, grupo_id: str) -> None:
        self.ir_a("grupos")
        self.pagina("grupos").elegir(grupo_id)

    # --- Menú ---

    def _armar_menu(self) -> None:
        lugar = self._zona.verticalScrollBar().value()
        interior = QWidget(objectName="menuInterior")
        self._puntos = []
        self._columna = QVBoxLayout(interior)
        self._columna.setContentsMargins(0, 8, 6, 0)
        self._columna.setSpacing(2)
        self._boton("Inicio", "Inicio")
        self._rotulo("EN ESTE EQUIPO")
        for programa in programas.de_este_equipo(self._base):
            abierto = programa.id in self._abiertos
            cabeza = QPushButton(f"{'▾' if abierto else '▸'}  {programa.nombre}", objectName="programa")
            cabeza.setToolTip(f"{programa.nombre}: {'ocultar' if abierto else 'ver'} sus herramientas")
            cabeza.clicked.connect(lambda _=False, p=programa.id: self._desplegar(p))
            cabeza.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            cabeza.customContextMenuRequested.connect(
                lambda lugar, b=cabeza, p=programa: self.menu_de_programa(p).popup(b.mapToGlobal(lugar)))
            self._columna.addWidget(cabeza)
            if not abierto:  # plegado, el punto va en su nombre
                self._puntos.append((cabeza, cabeza.text(), "", programa.id))
            for clave in programa.paginas if abierto else ():
                self._boton(clave, HERRAMIENTAS[clave].nombre, programa.id)
        self._rotulo("GENERAL")
        self._boton("Programas", "Proyectos")
        self._boton("Actividades", "Actividades")
        self._rotulo("PERSONAS")
        self._boton("Personas", "Lista de personas")
        self._rotulo("SISTEMA")
        for nombre in SISTEMA:
            self._boton(nombre, nombre)
        self._columna.addStretch()
        anterior = self._zona.takeWidget()
        if anterior:  # puede ser el del botón que se acaba de tocar: se borra después
            anterior.deleteLater()
        self._zona.setWidget(interior)
        self._poner_puntos()
        self._zona.verticalScrollBar().setValue(lugar)

    def menu_de_programa(self, programa) -> QMenu:
        """El menú del botón derecho sobre un programa."""
        def cambiar():
            self.ir_a("Programas")
            self.pagina("Programas").cambiar(programa.id)

        def ocultar():
            programas.mostrar_en_este_equipo(self._base, programa.id, False)
            self._al_cambiar_programas()
            if self._actual in DE_PROGRAMA:
                self.ir_a("Inicio")
            else:
                self.pagina(self._actual).al_mostrar()

        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for nombre, hacer in (("Editar proyecto…", cambiar), ("Ocultar en este equipo", ocultar)):
            menu.addAction(nombre).triggered.connect(lambda _=False, h=hacer: despues(h))
        return menu

    def _rotulo(self, nombre: str) -> None:
        self._columna.addSpacing(3)
        self._columna.addWidget(QLabel(nombre, objectName="grupo"))

    def _boton(self, clave: str, nombre: str, programa_id: str = "") -> None:
        boton = QPushButton(nombre, objectName="herramienta" if programa_id else "", checkable=True)
        boton.setChecked(clave == self._actual and programa_id in ("", self._base.programa_id))
        boton.clicked.connect(lambda _=False: self.ir_a(clave, programa_id))
        self._columna.addWidget(boton)
        self._puntos.append((boton, nombre, clave, programa_id))

    # --- Lo que no se ha guardado ---

    def _sin_guardar(self) -> set[tuple[str, str]]:
        """Página y programa de lo que alguien empezó y no ha guardado."""
        activas = {(c, self._base.programa_id if c in DE_PROGRAMA else "") for c, p in self._paginas.items() if p.sin_guardar()}
        return activas | {(c, programa) for programa, paginas in self._en_espera.items() for c, p in paginas.items() if p.sin_guardar()}

    def _poner_puntos(self) -> None:
        """Un punto junto al nombre de la pantalla que tiene cambios sin guardar."""
        pendientes = self._sin_guardar()
        for boton, nombre, clave, programa_id in self._puntos:
            si = any(p == programa_id and clave in ("", c) for c, p in pendientes)
            boton.setText(f"{nombre}  ●" if si else nombre)
            if clave:
                boton.setToolTip("Hay cambios sin guardar" if si else "")

    def _desplegar(self, programa_id: str) -> None:
        self._abiertos ^= {programa_id}
        self._armar_menu()

    def _al_cambiar_programas(self) -> None:
        """Se creó, cambió u ocultó un programa."""
        visibles = [p.id for p in programas.de_este_equipo(self._base)]
        # Las páginas del programa se arman otra vez, porque pudieron cambiar sus herramientas.
        self._usar_programa(self._base.programa_id if self._base.programa_id in visibles
                            else next(iter(visibles), None))
        nuevos = [p for p in visibles if p not in self._conocidos]
        self._abiertos.update(nuevos)
        self._conocidos = visibles
        self._armar_menu()

    def mostrar_responsable(self) -> None:
        nombre = dict(responsables.todos(self._base)).get(self._base.responsable_id, "Sin nombre")
        self._quien.setText(f"En uso por: {nombre}\nCambiar de persona")
        self.pagina("Inicio").al_mostrar()

    # --- Cerrar ---

    def _al_restaurar(self) -> None:
        self.quiere_restaurar = self.close()

    def closeEvent(self, evento) -> None:
        """Al cerrar, guarda lo que se estaba escribiendo y hace el respaldo del día."""
        for clave, programa_id in sorted(self._sin_guardar()):
            self.ir_a(clave, programa_id)  # se muestra aquello por lo que se pregunta
            if not self.pagina(clave).puede_salir():
                evento.ignore()
                return
        for pagina in self._paginas.values():
            if isinstance(pagina, PaginaInforme):
                pagina.guardar()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            respaldo.respaldar_automatico(self._base, datetime.now())
        except (respaldo.ErrorDeRespaldo, OSError) as error:
            QApplication.setOverrideCursor(Qt.CursorShape.ArrowCursor)
            avisar(self, "Respaldo del día", "No se pudo hacer el respaldo automático de hoy. Los datos registrados "
                   "están guardados.", str(error))
            QApplication.restoreOverrideCursor()
        finally:
            QApplication.restoreOverrideCursor()
        evento.accept()

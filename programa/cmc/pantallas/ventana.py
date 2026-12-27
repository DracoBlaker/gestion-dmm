"""Ventana principal: menú a la izquierda y la página elegida a la derecha.

El menú tiene cuatro partes: Inicio y Personas, que son lo de cada día; los programas de este
equipo, que se despliegan para ver sus herramientas; lo general, y lo del sistema.
"""

from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLineEdit, QMainWindow, QMenu, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from cmc import NOMBRE
from cmc.datos import consultas, programas, responsables
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas import apariencia, atajos, logotipo
from cmc.pantallas.actividades import PaginaActividades, PaginaTodasLasActividades
from cmc.pantallas.ajustes import PaginaAjustes
from cmc.pantallas.grupos import PaginaGrupos
from cmc.pantallas.buscar import DialogoBuscar
from cmc.pantallas.iconos import poner_icono, vestir
from cmc.pantallas.informe import PaginaInforme
from cmc.pantallas.inicio import PaginaInicio
from cmc.pantallas.menu import Menu
from cmc.pantallas.personas import PaginaPersonas
from cmc.pantallas.controles import despues
from cmc.pantallas.piezas import avisar, llevar_a, texto
from cmc.pantallas.planilla import PaginaPlanilla
from cmc.pantallas.recorrido import Recorrido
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
# El dibujo de cada pantalla en el menú, y el orden de las herramientas: primero lo que se registra y después lo que se emite.
ICONOS = {"Inicio": "inicio", "Programas": "proyectos", "Actividades": "actividades", "Personas": "personas", "Respaldos": "respaldos",
          "Ajustes": "ajustes", "resumen": "resumen", "grupos": "grupos", "planilla": "planilla", "actividades": "actividades", "informe": "informe"}
ORDEN = ("resumen", "grupos", "actividades", "planilla", "informe")
PAGINAS = COMUNES | SISTEMA | DE_PROGRAMA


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
        self._ultima = PREFERENCIAS.leer("ultima vez", {})  # tamaño, pantalla y filtros
        self._filtros: dict[str, dict] = self._ultima.get("filtros", {})
        self._abrir_como_estaba()
        self._actual = "Inicio"
        self._abiertos = {base.programa_id}   # programas desplegados en el menú
        self._conocidos = [p.id for p in programas.de_este_equipo(base)]
        self._paginas: dict[str, QWidget] = {}
        self._en_espera: dict[str, dict[str, QWidget]] = {}  # de otros programas, con algo sin guardar
        self._puntos: list[tuple[QPushButton, str, str, str, str]] = []
        self.paginas = QStackedWidget()

        derecha = QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(0)
        if consultas.leer_configuracion(base, "datos_de_prueba"):
            derecha.addWidget(texto("Versión de prueba: las personas que aparecen son inventadas. "
                                    "Todavía no registre datos reales.", "avisoGeneral"))
        self.recorrido = Recorrido(self)
        derecha.addWidget(self.recorrido)
        derecha.addWidget(self.paginas)

        centro = QWidget(objectName="pagina")
        fila = QHBoxLayout(centro)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        self._lugar_del_menu = QWidget()
        fila.addWidget(self._lugar_del_menu)
        fila.addLayout(derecha, 1)
        self.setCentralWidget(centro)
        self.menu = Menu(centro)
        self.menu.quien.setObjectName("quien")
        self.menu.quien.clicked.connect(self.cambiar_responsable)
        self.menu.cambio.connect(self._dar_lugar_al_menu)
        self.menu.buscar.connect(self.buscar)
        self._zona = self.menu.zona
        self._dar_lugar_al_menu()
        atajos.rotular(self.menu)
        atajos.poner_atajos(self, self._al_atajo)

        self.pagina("Inicio").ir_a.connect(self.ir_a)
        self.pagina("Inicio").registrar.connect(self._registrar_persona)
        self.pagina("Inicio").cambio.connect(self._al_cambiar_programas)
        self.pagina("Inicio").completar.connect(self.recorrido.empezar)
        self.pagina("Programas").cambio.connect(self._al_cambiar_programas)
        self.pagina("Programas").ver_ocultos.connect(self._ver_proyectos_en_ajustes)
        self.pagina("Ajustes").proyectos.cambio.connect(self._al_cambiar_programas)
        self.pagina("Respaldos").reiniciar.connect(self._al_restaurar)
        self.pagina("Ajustes").cambiaron_nombres.connect(self.mostrar_responsable)
        self.pagina("Ajustes").cambio_aspecto.connect(self._al_cambiar_aspecto)
        self.pagina("Ajustes").cambio_logo.connect(self._poner_logo)
        self.pagina("Ajustes").instalar.connect(self._al_actualizar)
        self._poner_logo()
        self.mostrar_responsable()
        self.ir_a(*self._donde_se_quedo())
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
            nueva.pide_actividad.connect(self._abrir_actividad)
            nueva.pide_planificar.connect(self._planificar)
            vestir(nueva)
            atajos.rotular(nueva)
            if guardados := self._filtros.get(self._de_quien(clave)):
                nueva.poner_filtros(guardados)
            self.paginas.addWidget(nueva)
        return self._paginas[clave]

    def _de_quien(self, clave: str) -> str:
        """Los filtros de una herramienta son de su programa; los de una pantalla común, de todos."""
        return f"{clave} {self._base.programa_id}" if clave in DE_PROGRAMA else clave

    def ir_a(self, clave: str, programa_id: str = "") -> None:
        """Abre una sección común o, con «programa_id», una herramienta de ese programa."""
        if isinstance(self._paginas.get(self._actual), PaginaInforme):
            self._paginas[self._actual].guardar()  # así «Preparar el mes» usa lo que se acaba de escribir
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
                self._filtros[self._de_quien(clave)] = anterior.filtros_en_uso()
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

    def _abrir_actividad(self, actividad_id: str, programa_id: str, borrador=None) -> None:
        """Desde Inicio o el buscador. Las que no son de un programa se abren en la lista de todas."""
        self.ir_a(*(("actividades", programa_id) if programa_id else ("Actividades", "")))
        pagina = self.pagina(self._actual)
        if pagina.puede_salir():
            pagina.abrir_actividad(actividad_id or None, borrador)

    def _ver_proyectos_en_ajustes(self) -> None:
        self.ir_a("Ajustes")
        llevar_a(self.pagina("Ajustes").proyectos)

    def _planificar(self, dia, programa_id: str) -> None:
        self.ir_a("actividades", programa_id)
        pagina = self.pagina("actividades")
        if pagina.puede_salir():
            pagina.planificar(dia)

    # --- Completar uno por uno ---

    def guardar_lo_abierto(self) -> bool:
        """Lo que se escribió en la actividad o en el informe que se ve. False si algo no deja guardar."""
        pagina = self.pagina(self._actual)
        if isinstance(pagina, PaginaActividades) and pagina.sin_guardar():
            return pagina.editor.guardar(y_revisar=False)
        if isinstance(pagina, PaginaInforme):
            pagina.guardar()
        return True

    def ir_a_un_dato(self, programa_id: str, paso) -> bool:
        """Abre el lugar exacto de lo que falta. False si había otra cosa sin guardar y se prefirió seguir en ella."""
        if not paso.actividad_id:
            self.ir_a("informe", programa_id)
            self.pagina("informe").ir_a_dato(*paso.mes, paso.clave)
            return True
        self.ir_a("actividades", programa_id)
        pagina = self.pagina("actividades")
        if pagina.editor.isHidden() or pagina.editor.a.id != paso.actividad_id:
            if not pagina.puede_salir():
                return False
            pagina.abrir_actividad(paso.actividad_id)
        pagina.editor.ir_a_dato(paso.clave)
        return True

    # --- Buscar y atajos ---

    def buscar(self) -> None:
        ventana = DialogoBuscar(self, self._base)
        if not ventana.exec():
            return
        clase, que, programa_id = ventana.elegido
        if clase == "persona":
            self._abrir_ficha(que)
        elif clase == "grupo":
            self.ir_a("grupos", programa_id)
            self.pagina("grupos").elegir(que, editar=False)
        elif clase == "actividad":
            self._abrir_actividad(que, programa_id)
        elif clase == "pantalla":
            self.ir_a(que, programa_id)

    def _al_atajo(self, clave: str) -> None:
        pagina = self.pagina(self._actual)
        if clave == "buscar":
            self.buscar()
        elif clave == "menu":
            self.menu.abrir(not self.menu.abierto)
        elif clave == "filtrar":
            campo = next((c for c in pagina.findChildren(QLineEdit) if c.isVisible() and c.placeholderText().startswith("Buscar")), None)
            campo.setFocus() if campo else self.buscar()
        elif not atajos.presionar(pagina, clave) and clave == "guardar" and isinstance(pagina, PaginaInforme):
            pagina.guardar()
            pagina.hecho("Se guardó lo escrito")

    # --- Aspecto ---

    def _dar_lugar_al_menu(self) -> None:
        self._lugar_del_menu.setFixedWidth(self.menu.ocupa)

    def _al_cambiar_aspecto(self) -> None:
        self._poner_logo()  # el municipal tiene otras letras en los temas oscuros
        self.menu.reajustar()
        self._dar_lugar_al_menu()
        self._armar_menu()

    def _poner_logo(self) -> None:
        self.menu.poner_logo(logotipo.para_el_menu(self._base))
        self.pagina("Inicio").poner_logo()

    # --- Dónde se quedó ---

    def _abrir_como_estaba(self) -> None:
        pantalla = self.screen().availableGeometry()
        ancho, alto = self._ultima.get("tamano", (1160, 780))
        self.resize(min(max(ancho, 900), pantalla.width()), min(max(alto, 560), pantalla.height()))
        if self._ultima.get("maximizada"):
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def _donde_se_quedo(self) -> tuple[str, str]:
        """La última pantalla, si todavía existe. Si hay una actividad por recuperar, Inicio, que es donde se ofrece."""
        clave, programa_id = self._ultima.get("pantalla", ("Inicio", ""))
        if self.pagina("Inicio").hay_por_recuperar():
            return "Inicio", ""
        if clave in DE_PROGRAMA:
            programa = next((p for p in programas.de_este_equipo(self._base) if p.id == programa_id), None)
            return (clave, programa_id) if programa and clave in programa.paginas else ("Inicio", "")
        return (clave if clave in PAGINAS else "Inicio"), ""

    def _recordar_donde_se_quedo(self) -> None:
        for clave, pagina in self._paginas.items():
            self._filtros[self._de_quien(clave)] = pagina.filtros_en_uso()
        mide = self.normalGeometry() if self.isMaximized() else self.geometry()
        PREFERENCIAS.guardar("ultima vez", {
            "tamano": [mide.width(), mide.height()], "maximizada": self.isMaximized(),
            "pantalla": [self._actual, self._base.programa_id if self._actual in DE_PROGRAMA else ""],
            "filtros": {clave: filtros for clave, filtros in self._filtros.items() if filtros}})

    # --- Menú ---

    def _armar_menu(self) -> None:
        lugar = self._zona.verticalScrollBar().value()
        interior = QWidget(objectName="menuInterior")
        self._puntos, self._rotulos = [], []
        self._columna = QVBoxLayout(interior)
        self._columna.setContentsMargins(0, 4, 6, 0)
        self._columna.setSpacing(2)
        self._boton("Inicio", "Inicio")
        self._boton("Personas", "Personas")
        self._rotulo("EN ESTE EQUIPO")
        for programa in programas.de_este_equipo(self._base):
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
        uno = self.menu.rotulo(nombre)
        self._rotulos.append((uno, nombre))
        self._columna.addWidget(uno)

    def _boton(self, clave: str, nombre: str, programa_id: str = "") -> None:
        boton = self.menu.boton(nombre, ICONOS[clave], objectName="herramienta" if programa_id else "", checkable=True)
        boton.setChecked(clave == self._actual and programa_id in ("", self._base.programa_id))
        boton.clicked.connect(lambda _=False: self.ir_a(clave, programa_id))
        self._columna.addWidget(boton)
        self._puntos.append((boton, nombre, clave, programa_id, ICONOS[clave]))

    # --- Lo que no se ha guardado ---

    def _sin_guardar(self) -> set[tuple[str, str]]:
        """Página y programa de lo que alguien empezó y no ha guardado."""
        activas = {(c, self._base.programa_id if c in DE_PROGRAMA else "") for c, p in self._paginas.items() if p.sin_guardar()}
        return activas | {(c, programa) for programa, paginas in self._en_espera.items() for c, p in paginas.items() if p.sin_guardar()}

    def _poner_puntos(self) -> None:
        """Un punto en el dibujo y junto al nombre de la pantalla que tiene cambios sin guardar."""
        pendientes = self._sin_guardar()
        for boton, nombre, clave, programa_id, icono in self._puntos:
            si = any(p == programa_id and clave in ("", c) for c, p in pendientes)
            texto_nuevo = f"{nombre}  ●" if si else nombre
            if boton.text() != texto_nuevo:
                boton.setText(texto_nuevo)
                poner_icono(boton, icono, "menu_texto", "menu_elegido_texto", si)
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
        self.menu.quien.setText(f"En uso por: {nombre}\nCambiar de persona")
        self.pagina("Inicio").al_mostrar()

    # --- Cerrar ---

    def _al_restaurar(self) -> None:
        self.quiere_restaurar = self.close()

    def _al_actualizar(self, instalador) -> None:
        if self.close():  # antes hace el respaldo del día
            self.instalador = instalador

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
        self._recordar_donde_se_quedo()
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

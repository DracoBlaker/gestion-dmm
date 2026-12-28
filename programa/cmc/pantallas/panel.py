"""Un panel: la parte de la ventana que muestra una pantalla. Puede haber varios a la vez.

Cada uno recuerda su proyecto y sus páginas, como si fuera una ventana aparte, pero todos usan los
mismos datos y a la misma persona responsable. La ventana principal decide cómo se acomodan.
"""

from contextlib import contextmanager

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QMenu, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from cmc.datos import informes, oficinas, programas
from cmc.pantallas import atajos
from cmc.pantallas.asistencia import PaginaAsistencia
from cmc.pantallas.actividades import PaginaActividades, PaginaTodasLasActividades
from cmc.pantallas.ajustes import PaginaAjustes
from cmc.pantallas.direccion import PaginaDireccion
from cmc.pantallas.controles import abrir_bajo, despues, poner_visible
from cmc.pantallas.grupos import PaginaGrupos
from cmc.pantallas.iconos import poner_icono, vestir
from cmc.pantallas.informe import PaginaInforme
from cmc.pantallas.inicio import PaginaInicio
from cmc.pantallas.personas import PaginaPersonas
from cmc.pantallas.piezas import llevar_a, texto
from cmc.pantallas.planilla import PaginaPlanilla
from cmc.pantallas.programas import PaginaProgramas
from cmc.pantallas.recorrido import Recorrido
from cmc.pantallas.respaldos import PaginaRespaldos
from cmc.pantallas.resumen import PaginaResumen
from cmc.pantallas.trabajo import PaginaTrabajo
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.tareas import sesion

COMUNES = {"Inicio": PaginaInicio, "Personas": PaginaPersonas, "Actividades": PaginaTodasLasActividades, "Trabajo": PaginaTrabajo,
           "Programas": PaginaProgramas, "informe": PaginaInforme, "Direccion": PaginaDireccion}
SISTEMA = {"Respaldos": PaginaRespaldos, "Ajustes": PaginaAjustes}
# La página de cada herramienta de «reglas/catalogos.py».
DE_PROGRAMA = {"resumen": PaginaResumen, "grupos": PaginaGrupos, "asistencia": PaginaAsistencia, "planilla": PaginaPlanilla,
               "actividades": PaginaActividades}
PAGINAS = COMUNES | SISTEMA | DE_PROGRAMA
# Las que en pantalla se llaman distinto que en el código.
NOMBRES = {"Programas": "Proyectos", "Trabajo": "Documentos", "informe": "Informes mensuales", "Direccion": "Dirección"} | {clave: HERRAMIENTAS[clave].nombre for clave in DE_PROGRAMA}
ORDEN = ("resumen", "grupos", "asistencia", "actividades", "planilla", "informe")  # primero lo que se registra y después lo que se emite

MAXIMO_ATRAS = 40


class Panel(QWidget):
    def __init__(self, ventana, base, filtros: dict):
        """«ventana» es la principal; «base», la conexión con el proyecto de este panel."""
        super().__init__()
        self._ventana, self._base, self._filtros = ventana, base, filtros
        self.actual = "Inicio"
        self.desde_proyecto = False   # el informe que se ve se pidió en el menú de un proyecto
        self._paginas: dict[str, QWidget] = {}
        self._en_espera: dict[str, dict[str, QWidget]] = {}  # de otros proyectos, con algo sin guardar
        self._atras: list[tuple] = []     # por dónde se pasó: pantalla, proyecto y lo que estaba abierto
        self._adelante: list[tuple] = []
        self._recorriendo = False
        self._visto = 0  # cuántos cambios tenían los datos cuando este panel se puso al día
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(0)
        self.franja = _Franja(self)
        self.recorrido = Recorrido(self)
        self.paginas = QStackedWidget()
        for pieza in (self.franja, self.recorrido, self.paginas):
            columna.addWidget(pieza)
        self.franja.hide()

    @property
    def base(self):
        return self._base

    # --- Páginas ---

    def pagina(self, clave: str) -> QWidget:
        """La página, que se arma la primera vez que hace falta."""
        if clave not in self._paginas:
            self._paginas[clave] = nueva = PAGINAS[clave](self._base)
            nueva.pide_ficha.connect(self.abrir_ficha)
            nueva.pide_grupo.connect(self._abrir_grupo)
            nueva.pide_ver_grupo.connect(lambda grupo_id: self._abrir_grupo(grupo_id, editar=False))
            nueva.pide_actividad.connect(self.abrir_actividad)
            nueva.pide_planificar.connect(self._planificar)
            nueva.pide_informe.connect(self.abrir_informe)
            nueva.pide_regresar.connect(self.atras)
            nueva.pide_proyecto.connect(self.crear_proyecto)
            nueva.pide_crear.connect(self.crear_actividad)
            if isinstance(nueva, PaginaActividades):
                nueva.se_volvio_proyecto.connect(self._al_volverse_proyecto)
            self._conectar(clave, nueva)
            vestir(nueva)
            atajos.rotular(nueva)
            if guardados := self._filtros.get(self._de_quien(clave)):
                nueva.poner_filtros(guardados)
            self.paginas.addWidget(nueva)
        return self._paginas[clave]

    def _conectar(self, clave: str, nueva) -> None:
        """Lo que solo tiene una página, y casi siempre es cosa de toda la ventana."""
        v = self._ventana
        if clave == "Inicio":
            nueva.ir_a.connect(self.ir_a)
            nueva.cambio.connect(v.al_cambiar_programas)
            nueva.completar.connect(self.recorrido.empezar)
            nueva.poner_logo()
        elif clave == "Programas":
            nueva.cambio.connect(v.al_cambiar_programas)
            nueva.ver_ocultos.connect(self._ver_proyectos_en_ajustes)
        elif clave == "informe":
            nueva.cambio.connect(v.al_cambiar_programas)
        elif clave == "Trabajo":
            nueva.se_esta_editando = v.editando
            nueva.cambio_actividad.connect(v.recargar_actividad)
        elif clave == "Respaldos":
            nueva.reiniciar.connect(v.al_restaurar)
        elif clave == "Ajustes":
            nueva.proyectos.cambio.connect(v.al_cambiar_programas)
            nueva.cambiaron_nombres.connect(v.mostrar_responsable)
            nueva.cambio_aspecto.connect(v.al_cambiar_aspecto)
            nueva.cambio_logo.connect(v.poner_logo)
            nueva.instalar.connect(v.al_actualizar)

    def _de_quien(self, clave: str) -> str:
        """Los filtros de una herramienta son de su proyecto; los de una pantalla común, de todos."""
        return f"{clave} {self._base.programa_id}" if clave in DE_PROGRAMA else clave

    def ir_a(self, clave: str, programa_id: str = "", del_menu: bool = False) -> None:
        """Abre una sección común o, con «programa_id», una herramienta de ese proyecto.

        Si no se eligió en el menú, la página ofrece regresar a la anterior.
        """
        antes, titulo = self._lugar(), self.titulo()
        self.guardar_informe()  # así «Preparar el mes» usa lo que se acaba de escribir
        if programa_id and programa_id != self._base.programa_id:
            self.usar_programa(programa_id)
        self.actual = clave
        pagina = self.pagina(clave)
        self.desde_proyecto = clave == "informe" and bool(programa_id)
        if self.desde_proyecto and (informe_id := programas.leer(self._base, programa_id).informe_id):
            pagina.elegir(informe_id)
        self.paginas.setCurrentWidget(pagina)
        self._anotar(antes, titulo, del_menu)
        self.franja.poner_titulo(self.titulo())
        self._ventana.al_ir_a(self)
        pagina.setFocus()
        pagina.al_mostrar()
        self._visto = self._base.cuantos_cambios()

    # --- Atrás y adelante ---

    def _lugar(self) -> tuple:
        pagina = self._paginas.get(self.actual)
        abierto = pagina.abierto() if pagina else None
        return self.actual, (self._base.programa_id or "") if self.actual in DE_PROGRAMA else "", abierto[1] if abierto else ""

    def _anotar(self, antes: tuple, titulo: str, del_menu: bool) -> None:
        """Se pasó a otra pantalla: la anterior queda para «atrás»."""
        ahora = self._lugar()
        if ahora[:2] == antes[:2]:
            return
        if not self._recorriendo and antes[0] in self._paginas:
            self._atras = [*self._atras, antes][-MAXIMO_ATRAS:]
            self._adelante = []
        self.pagina(self.actual).decir_de_donde("" if del_menu or self._recorriendo or antes[0] not in self._paginas else titulo)

    def atras(self) -> None:
        """Primero cierra la ficha o la actividad que se esté viendo; después regresa a la pantalla anterior."""
        aqui, pagina = self._lugar(), self.pagina(self.actual)
        if pagina.editando():
            if pagina.puede_salir():
                with self._sin_anotar():
                    pagina.volver()
                self._adelante.append(aqui)
        elif self._atras:
            destino = self._atras.pop()
            self._adelante.append(aqui)
            self._recorrer(destino)

    def adelante(self) -> None:
        if self._adelante and (not self.pagina(self.actual).editando() or self.pagina(self.actual).puede_salir()):
            aqui, destino = self._lugar(), self._adelante.pop()
            if destino[:2] != aqui[:2]:
                self._atras.append(aqui)
            self._recorrer(destino)

    @contextmanager
    def _sin_anotar(self):
        self._recorriendo = True
        try:
            yield
        finally:
            self._recorriendo = False

    def _recorrer(self, destino: tuple) -> None:
        clave, programa_id, abierto = destino
        if not self._ventana.existe(clave, programa_id):
            return
        with self._sin_anotar():
            self.ir_a(clave, programa_id)
            pagina = self.pagina(clave)
            if abierto and not pagina.editando() and hasattr(pagina, "abrir_actividad" if "ctividades" in clave else "abrir_ficha"):
                (pagina.abrir_actividad if "ctividades" in clave else pagina.abrir_ficha)(abierto)

    def titulo(self) -> str:
        nombre = NOMBRES.get(self.actual, self.actual)
        if self.actual == "informe":
            return self.pagina("informe").nombre_completo()
        return f"{programas.leer(self._base).nombre}: {nombre}" if self.actual in DE_PROGRAMA else nombre

    def usar_programa(self, programa_id: str | None) -> None:
        """Guarda lo que estaba escrito y quita las páginas del proyecto anterior.

        La que tiene algo sin guardar no se quita: espera como está hasta que se regrese a ese proyecto.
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
        if "informe" in self._paginas:   # esa se queda: no es de un proyecto
            self._paginas["informe"].guardar()
        sesion.poner_programa(self._base, programa_id)
        self._paginas |= self._en_espera.pop(programa_id, {})

    def rehacer(self, programa_id: str | None) -> None:
        """Cambiaron los proyectos o sus herramientas: las páginas se arman otra vez."""
        self.usar_programa(programa_id)
        if self.actual in DE_PROGRAMA:
            programa = programas.leer(self._base) if programa_id else None
            self.ir_a(self.actual if programa and self.actual in programa.paginas else "Inicio")

    # --- Abrir algo desde otra página ---

    def abrir_ficha(self, persona_id: str) -> None:
        """Abre la ficha y, al terminar, regresa a la página de donde se pidió."""
        regresar, a_donde = self._como_regresar("Personas")
        self.ir_a("Personas")
        pagina = self.pagina("Personas")
        if pagina.puede_salir():
            pagina.abrir_ficha(persona_id, regresar, a_donde)

    def _como_regresar(self, destino: str) -> tuple:
        """Lo que hay que hacer para volver a la página de ahora, y su nombre. Nada, si es la misma a la que se va."""
        origen, programa_id, _ = self._lugar()
        if origen == destino:
            return None, ""

        def regresar() -> None:
            if self._ventana.existe(origen, programa_id):
                with self._sin_anotar():
                    self.ir_a(origen, programa_id)
                if self._atras and self._atras[-1][:2] == (origen, programa_id):
                    self._atras.pop()

        return regresar, self.titulo()

    def _abrir_grupo(self, grupo_id: str, editar: bool = True) -> None:
        self.ir_a("grupos")
        self.pagina("grupos").elegir(grupo_id, editar)

    def abrir_actividad(self, actividad_id: str, programa_id: str, borrador=None) -> None:
        """Desde Inicio o el buscador. Las que no son de un proyecto se abren en la lista de todas."""
        destino = ("actividades", programa_id) if programa_id else ("Actividades", "")
        regresar, a_donde = self._como_regresar(destino[0])
        self.ir_a(*destino)
        pagina = self.pagina(self.actual)
        if pagina.puede_salir():
            pagina.abrir_actividad(actividad_id or None, borrador)
            if regresar:
                pagina.regresar_a(regresar, a_donde)

    def crear_actividad(self, tipo: str, planificada: bool) -> None:
        self.ir_a("Actividades")
        if (pagina := self.pagina("Actividades")).puede_salir():
            pagina.empezar(tipo, planificada)

    def crear_proyecto(self, modelo: str) -> None:
        self.ir_a("Programas")
        self.pagina("Programas").crear(modelo)

    def _al_volverse_proyecto(self, programa_id: str) -> None:
        self._ventana.al_cambiar_programas()
        self.pagina(self.actual).hecho(f"Se creó el proyecto «{programas.leer(self._base, programa_id).nombre}» y ya aparece en el menú")

    def abrir_informe(self, informe_id: str, anio: int, mes: int) -> None:
        self.ir_a("informe")
        self.pagina("informe").elegir(informe_id)
        self.pagina("informe").ver_mes(anio, mes)
        self.franja.poner_titulo(self.titulo())

    def _ver_proyectos_en_ajustes(self) -> None:
        self.ir_a("Ajustes")
        llevar_a(self.pagina("Ajustes").proyectos)

    def _planificar(self, que: tuple, programa_id: str) -> None:
        regresar, a_donde = self._como_regresar("actividades")
        self.ir_a("actividades", programa_id)
        pagina = self.pagina("actividades")
        if pagina.puede_salir():
            pagina.planificar(*que)
            if regresar:
                pagina.regresar_a(regresar, a_donde)

    # --- Completar uno por uno ---

    def guardar_lo_abierto(self) -> bool:
        """Lo que se escribió en la actividad o en el informe que se ve. False si algo no deja guardar."""
        pagina = self.pagina(self.actual)
        if isinstance(pagina, PaginaActividades) and pagina.sin_guardar():
            return pagina.editor.guardar(y_revisar=False)
        self.guardar_informe()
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

    # --- Atajos ---

    def al_atajo(self, clave: str) -> None:
        """Guardar, crear y los demás, en la página que se ve."""
        pagina = self.pagina(self.actual)
        if clave in ("atras", "adelante"):
            self.atras() if clave == "atras" else self.adelante()
        elif clave == "filtrar":
            campo = next((c for c in pagina.findChildren(QLineEdit) if c.isVisible() and c.placeholderText().startswith("Buscar")), None)
            campo.setFocus() if campo else self._ventana.buscar()
        elif not atajos.presionar(pagina, clave) and clave == "guardar" and isinstance(pagina, PaginaInforme):
            pagina.guardar()
            pagina.hecho("Se guardó lo escrito")

    # --- Lo que no se ha guardado ---

    def guardar_informe(self) -> None:
        """El informe se guarda solo, sin preguntar."""
        if isinstance(self._paginas.get(self.actual), PaginaInforme):
            self._paginas[self.actual].guardar()

    def sin_guardar(self) -> set[tuple[str, str]]:
        """Página y proyecto de lo que alguien empezó y no ha guardado."""
        activas = {(c, self._base.programa_id if c in DE_PROGRAMA else "") for c, p in self._paginas.items() if p.sin_guardar()}
        return activas | {(c, programa) for programa, paginas in self._en_espera.items() for c, p in paginas.items() if p.sin_guardar()}

    def puede_cerrar(self) -> bool:
        """Muestra y pregunta por cada cosa sin guardar. False si se prefirió seguir en alguna."""
        for clave, programa_id in sorted(self.sin_guardar()):
            self.ir_a(clave, programa_id)
            if not self.pagina(clave).puede_salir():
                return False
        for pagina in self._paginas.values():
            if isinstance(pagina, PaginaInforme):
                pagina.guardar()
        self.recordar_filtros()
        return True

    def recordar_filtros(self) -> None:
        for clave, pagina in self._paginas.items():
            self._filtros[self._de_quien(clave)] = pagina.filtros_en_uso()

    def con_esa_actividad(self, actividad_id: str) -> list:
        """Las páginas que la tienen abierta, también las que esperan."""
        todas = [*self._paginas.values(), *(p for paginas in self._en_espera.values() for p in paginas.values())]
        return [p for p in todas if isinstance(p, PaginaActividades) and p.abierto() == ("actividad", actividad_id)]

    # --- Con otros paneles al lado ---

    def al_dejarlo(self) -> None:
        """Se pasó a trabajar en otro panel."""
        self.guardar_informe()
        self._visto = self._base.cuantos_cambios()

    def al_volver_a_el(self) -> None:
        """Si en otro panel cambió algo, este lo muestra. Lo que está sin guardar no se toca."""
        if self._base.cuantos_cambios() != self._visto:
            pagina = self.pagina(self.actual)
            if not pagina.sin_guardar():
                pagina.ponerse_al_dia()
            self._visto = self._base.cuantos_cambios()

    def ponerse_al_dia(self) -> None:
        """Se deshizo algo: muestra los datos de ahora. Si lo que estaba abierto ya no existe, regresa a la lista."""
        pagina, abierto = self.pagina(self.actual), self.se_edita()
        if abierto and not self._base.fila(f"SELECT 1 FROM {abierto[0]} WHERE id = ?", (abierto[1],)):
            pagina.volver()
        self.pagina(self.actual).ponerse_al_dia()
        self._visto = self._base.cuantos_cambios()

    def se_edita(self) -> tuple | None:
        return self.pagina(self.actual).abierto()


class _Franja(QFrame):
    """El título de cada panel cuando hay más de uno, con lo que se puede hacer con él."""

    def __init__(self, panel: Panel):
        super().__init__(objectName="franja")
        self._panel = panel
        fila = QHBoxLayout(self)
        fila.setContentsMargins(14, 3, 6, 3)
        fila.setSpacing(4)
        self._titulo, self._aviso = texto("", "tituloDePanel"), texto("", "avisoDePanel")
        self._titulo.setWordWrap(False)
        self._aviso.hide()
        self._ir = QPushButton("Ir a  ▾", objectName="enlace")
        self._sacar = QPushButton("", objectName="redondo")
        self._cerrar = QPushButton("✕", objectName="redondo")
        self._cerrar.setToolTip("Cerrar esta pantalla. Las demás ocupan su lugar")
        fila.addWidget(self._titulo, 1)
        fila.addWidget(self._aviso, 2)
        for boton, hacer in ((self._ir, self._al_ir), (self._sacar, lambda: panel._ventana.cambiar_de_lugar(panel)),
                             (self._cerrar, lambda: panel._ventana.cerrar_panel(panel))):
            boton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            boton.clicked.connect(lambda _=False, h=hacer: h())
            fila.addWidget(boton)

    def poner_titulo(self, titulo: str) -> None:
        self._titulo.setText(titulo)
        self._titulo.setToolTip(titulo)
        if self._panel.window().isWindow() and self._panel.window() is not self._panel._ventana:
            self._panel.window().setWindowTitle(titulo)

    def mostrar(self, si: bool, activo: bool, suelto: bool) -> None:
        poner_visible(self, si)
        self.setProperty("activo", activo and not suelto)
        for pieza in (self, self._titulo):
            pieza.style().unpolish(pieza)
            pieza.style().polish(pieza)
        poner_icono(self._sacar, "paralelo" if suelto else "abrir", "suave")
        self._sacar.setToolTip("Regresarla a la ventana principal" if suelto else "Pasarla a otra ventana")
        self._cerrar.setVisible(not suelto)  # esa ventana ya tiene su propia ✕

    def advertir(self, mensaje: str) -> None:
        if self._aviso.text() != mensaje:
            self._aviso.setText(mensaje)
            self._aviso.setVisible(bool(mensaje))

    def _al_ir(self) -> None:
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        llenar_de_pantallas(menu, self._panel.base, lambda clave, programa: self._panel.ir_a(clave, programa, del_menu=True))
        abrir_bajo(self._ir, menu)


def ve_la_direccion(base) -> bool:
    """Se muestra al ver todas las oficinas, y solo si hay más de una o varios informes que comparar."""
    return oficinas.en_uso(base) is None and (len(oficinas.con_algo(base)) > 1 or len(informes.todos(base)) > 1)


def llenar_de_pantallas(menu: QMenu, base, hacer) -> None:
    """Todas las pantallas, y las de cada proyecto en su propio grupo. «hacer» recibe la elegida y su proyecto."""
    def agregar(donde, clave, programa_id="", nombre=""):
        donde.addAction(nombre or NOMBRES.get(clave, clave)).triggered.connect(lambda _=False: despues(lambda: hacer(clave, programa_id)))

    for clave in ("Inicio", "Personas"):
        agregar(menu, clave)
    menu.addSeparator()
    for programa in programas.a_la_vista(base):
        suyas = menu.addMenu(programa.nombre)
        for clave in sorted(programa.paginas, key=ORDEN.index):
            agregar(suyas, clave, programa.id, HERRAMIENTAS[clave].nombre)
    menu.addSeparator()
    for clave in ("Actividades", "informe", *(["Direccion"] if ve_la_direccion(base) else []), "Trabajo", "Programas", *SISTEMA):
        agregar(menu, clave)

"""Lista de actividades de un programa, o de todos, y la pantalla de cada una."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QBoxLayout, QCheckBox, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from cmc.datos import actividades, oficinas, programas
from cmc.pantallas.actividad import Editor
from cmc.pantallas.adelanto import Adelanto
from cmc.pantallas.calendario import Calendario
from cmc.datos import filtros_de_actividades as filtros
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas.controles import (
    FONDO_ANULADA, EnRenglones, Opciones, con_menu, elegidas, en_orden, etiquetar, llenar, menu_de_fila, ordenable, poner_visible, resaltar, tabla,
)
from cmc.pantallas.crear import DialogoCrear
from cmc.pantallas.escritura import Campo
from cmc.pantallas.etiquetas import DialogoEtiquetar
from cmc.pantallas.feriados import DialogoFeriados
from cmc.pantallas.filtros import RenglonDeFiltros
from cmc.pantallas.imprimir import imprimir_lista
from cmc.pantallas.listas import exportar, formas_de_exportar
from cmc.pantallas.iconos import poner_icono
from cmc.pantallas.piezas import Pagina, boton_mas, desplegar, pedir_texto, recordatorio, texto
from cmc.pantallas.planificacion import DialogoPlanificacion
from cmc.pantallas.tarjetas import Tarjetas
from cmc.reglas.actividades import DATOS
from cmc.reglas.personas import sin_tildes

PARA_EL_ADELANTO = 1000  # con menos ancho, lo de la actividad elegida va debajo de la lista
TIPO = 8      # las dos últimas columnas, que se ven si alguna actividad las tiene
PROGRAMA = 2  # columna que solo se ve en la lista de todos los programas


class PaginaActividades(Pagina):
    """Las del programa que se está usando."""

    de_todos = False
    se_volvio_proyecto = Signal(str)

    def __init__(self, base):
        super().__init__("Actividades",
                         "Eventos, talleres y jornadas de todos los proyectos y oficinas." if self.de_todos
                         else "Eventos, talleres y jornadas de este proyecto.", base, "actividades")
        self._base, self._programa_id = base, None if self.de_todos else base.programa_id
        self._vistas: list[actividades.EnLista] = []
        self._por_poner: dict = {}
        self.lista, self.editor = QWidget(), Editor(base)
        self._armar_lista()
        self.cuerpo.addWidget(self.lista)
        self.cuerpo.addWidget(self.editor)
        self.editor.hide()
        self._regresar = None  # a dónde ir al cerrar la actividad, si se abrió desde otra página
        self.editor.salir.connect(self.volver)
        self.editor.completa.connect(lambda: self._regresar and self.volver())
        self._planificar = QPushButton("Planificar…")
        self._planificar.setToolTip("Una actividad que se hará después o un proyecto por iniciar")
        self._planificar.clicked.connect(lambda: self.crear(planificada=True))
        poner_icono(self._planificar, "planificar", "suave")
        self._encabezado.addWidget(self._planificar)
        self._crear = self.boton_de_crear("Crear actividad…", lambda _: self.crear())
        self.editor.hecho.connect(self.hecho)
        self.editor.deshacible.connect(self.hecho)
        self.editor.pide_ficha.connect(self.pide_ficha)
        self.editor.se_volvio_proyecto.connect(self.se_volvio_proyecto)

    def _armar_lista(self) -> None:
        columna = QVBoxLayout(self.lista)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(12)
        arriba = QHBoxLayout()
        self.buscador = Campo(placeholderText="Buscar por nombre, lugar o código")
        self.buscador.setClearButtonEnabled(True)
        arriba.addWidget(self.buscador, 1)
        self.vista = Opciones([("Tabla", "tabla"), ("Tarjetas con foto", "tarjetas"), ("Calendario", "calendario")])
        self.vista.poner(PREFERENCIAS.leer("actividades como", "tabla"))
        self.vista.cambio.connect(self._al_cambiar_vista)
        marco = QFrame(objectName="barraDeVista")
        dentro = QHBoxLayout(marco)
        dentro.setContentsMargins(12, 5, 6, 5)
        rotulo = texto("Tipo de vista", "seccion")
        rotulo.setWordWrap(False)
        dentro.addWidget(rotulo)
        dentro.addWidget(self.vista)
        arriba.addWidget(marco)
        columna.addLayout(arriba)
        clases = {clave: clase for clave, clase in filtros.FILTROS.items() if clave != "programa" or self.de_todos}
        self._todas: list[actividades.EnLista] = []
        self.filtros = RenglonDeFiltros(lambda: self._todas, clases)
        self.filtros.cambio.connect(self._mostrar)
        columna.addWidget(self.filtros)
        fila = EnRenglones()
        self._abrir, self._anular = QPushButton("Editar"), QPushButton("Anular…", objectName="peligro")
        self._duplicar = QPushButton("Duplicar…")
        self._duplicar.setToolTip("Crea otra actividad con el mismo nombre, descripción y público. Solo se le pone su fecha")
        self._imprimir, self._exportar = QPushButton("Imprimir lista…"), QPushButton("Exportar  ▾")
        self.con_anuladas = QCheckBox("Mostrar también las anuladas")
        self._documento = QPushButton("Planificación semanal o mensual…")
        self._documento.setToolTip("Crea el documento con lo que se hará en una semana, un mes u otro período")
        self._documento.clicked.connect(self._al_planificacion)
        poner_icono(self._documento, "calendario", "suave")
        for pieza in (self._abrir, self._documento, self._imprimir, self._exportar, boton_mas(self._mas), self.con_anuladas):
            fila.addWidget(pieza)
        columna.addLayout(fila)
        self._cuantas = texto("", "ayuda")
        self._sobre_cual = QWidget()
        self._recordatorio = QVBoxLayout(self._sobre_cual)
        self._recordatorio.setContentsMargins(0, 0, 0, 0)
        columna.addWidget(self._sobre_cual)
        columna.addWidget(self._cuantas)
        self.tabla = tabla(["Fecha", "Actividad", "Proyecto u oficina", "Lugar", "Personas", "Fotos", "Estado", "Por completar", "Tipo", "Etiquetas"],
                           anchas=("Actividad", "Proyecto u oficina", "Lugar", "Por completar"))
        self.tabla.setColumnHidden(PROGRAMA, not self.de_todos)
        self.tabla.setMinimumHeight(420)
        self.tabla.columnas.minimos[1] = 230
        etiquetar(self.tabla, "Estado")
        ordenable(self.tabla, self._mostrar)
        self.tarjetas = Tarjetas()
        self.tarjetas.setMinimumHeight(480)
        self._recordatorio.addWidget(recordatorio(self.tabla, "«Editar» y las opciones de «Más»", 1))
        self.calendario = Calendario()
        self.calendario.elegida.connect(self.abrir_actividad)
        self.calendario.planificar.connect(self.planificar)
        self.calendario.dias_especiales.connect(self._ver_feriados)
        self.adelanto = Adelanto(self._base)
        self.adelanto.editar.connect(self._abrir_en)
        self._lado = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._lado.setSpacing(12)
        for pieza in (self.tabla, self.tarjetas, self.calendario):
            self._lado.addWidget(pieza, 1)
        self._lado.addWidget(self.adelanto)
        columna.addLayout(self._lado)
        self._abrir.clicked.connect(self._abrir_elegida)
        self._duplicar.clicked.connect(self._al_duplicar)
        self._exportar.clicked.connect(lambda: desplegar(self._exportar, formas_de_exportar(self._al_exportar)))
        self._anular.clicked.connect(self._al_anular)
        self._imprimir.clicked.connect(self._al_imprimir)
        self.buscador.textChanged.connect(self._mostrar)
        self.con_anuladas.toggled.connect(self._leer)
        self.tabla.cellDoubleClicked.connect(lambda *_: self._abrir_elegida())
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        # La tarjeta y la fila elegidas son siempre la misma: los botones y el menú sirven para las dos vistas.
        self.tarjetas.currentRowChanged.connect(lambda fila: fila >= 0 and self.tabla.selectRow(fila))
        self.tarjetas.itemDoubleClicked.connect(lambda _: self._abrir_elegida())
        self.tarjetas.customContextMenuRequested.connect(self._menu_de_tarjeta)
        con_menu(self.tabla, lambda _: [("Editar", self._abrir_elegida if self._abrir.isEnabled() else None),
                                        ("Duplicar…", self._al_duplicar if self._duplicar.isEnabled() else None),
                                        (self._anular.text(), self._al_anular)])

    def _mas(self) -> list:
        una = self.elegida() if self.vista.valor() != "calendario" else None
        return [("Duplicar…", self._al_duplicar if una else None), ("Etiquetas…", self._al_etiquetar if una else None),
                ("Reactivar" if una and una.anulada else "Anular…", self._al_anular if una else None)]

    def resizeEvent(self, evento) -> None:
        super().resizeEvent(evento)
        cabe = self.viewport().width() >= PARA_EL_ADELANTO
        self._lado.setDirection(QBoxLayout.Direction.LeftToRight if cabe else QBoxLayout.Direction.TopToBottom)
        self.adelanto.setMaximumWidth(330 if cabe else 16777215)

    # --- Lista ---

    def al_mostrar(self) -> None:
        if self.editor.isHidden():
            self._leer()
        else:
            self.editor.al_volver()

    def ponerse_al_dia(self) -> None:
        self.al_mostrar() if self.abierto() is None else self.editor.cargar(self.editor.a.id)

    def abierto(self) -> tuple | None:
        return None if self.editor.isHidden() or not self.editor.a.id else ("actividad", self.editor.a.id)

    def sin_guardar(self) -> bool:
        return not self.editor.isHidden() and self.editor.sin_guardar()

    def _leer(self) -> None:
        self._todas = actividades.todas(self._base, self._programa_id, self.con_anuladas.isChecked())
        if self.de_todos:  # las de programas ocultos en este equipo no se mezclan aquí
            ocultos = {p.nombre for p in programas.todos(self._base) if not p.en_este_equipo}
            oficina = oficinas.en_uso(self._base)
            self._todas = [a for a in self._todas if a.programa not in ocultos and (oficina is None or a.oficina_id == oficina.id)]
        if self._por_poner:  # los filtros de la última vez necesitan saber antes qué hay
            guardados, self._por_poner = self._por_poner, {}
            self.filtros.poner(guardados)
        self.filtros.actualizar()
        self._mostrar()

    def _mostrar(self, *_) -> None:
        antes = self.elegida()
        palabras = sin_tildes(self.buscador.text()).split()
        self._vistas = en_orden(self.tabla, [
            a for a in filtros.aplicar(self._todas, self.filtros.elegidos)
            if all(p in sin_tildes(f"{a.titulo} {a.lugares} {a.codigo} {a.tipo} {' '.join(a.etiquetas)}") for p in palabras)], _fila)
        llenar(self.tabla, map(_fila, self._vistas))
        for columna, hay in ((TIPO, any(a.tipo for a in self._vistas)), (TIPO + 1, any(a.etiquetas for a in self._vistas))):
            self.tabla.setColumnHidden(columna, not hay)
        for fila, a in enumerate(self._vistas):
            if a.anulada:
                resaltar(self.tabla, fila, FONDO_ANULADA)
        self._segun_vista()
        cuantas = len(self._vistas)
        incompletas, planificadas = sum(bool(a.faltan) for a in self._vistas), sum(a.planificada and not a.anulada for a in self._vistas)
        self._cuantas.setText(
            "Todavía no hay actividades. Para registrar la primera, use «Crear actividad»." if not self._todas
            else "Ninguna actividad cumple con la búsqueda." if not cuantas
            else f"{'1 actividad' if cuantas == 1 else f'{cuantas} actividades'}. Incompletas: {incompletas}."
            + (f" En planificación: {planificadas}." if planificadas else ""))
        if cuantas:
            fila = next((n for n, a in enumerate(self._vistas) if antes and a.id == antes.id), 0)
            self.tabla.selectRow(fila)
            self.tarjetas.setCurrentRow(fila)
        self._segun_eleccion()

    def _segun_vista(self) -> None:
        cual = self.vista.valor()
        self.tarjetas.poner(self._vistas if cual == "tarjetas" else [])
        self.calendario.poner(self._vistas if cual == "calendario" else [])
        poner_visible(self._abrir, cual != "calendario")  # ahí se abre con un clic
        poner_visible(self._sobre_cual, cual != "calendario")
        for clave, pieza in (("tabla", self.tabla), ("tarjetas", self.tarjetas), ("calendario", self.calendario)):
            poner_visible(pieza, cual == clave)

    def _al_cambiar_vista(self) -> None:
        PREFERENCIAS.guardar("actividades como", self.vista.valor())
        self._mostrar()

    def _menu_de_tarjeta(self, lugar) -> None:
        if una := self.tarjetas.itemAt(lugar):
            fila = self.tarjetas.row(una)
            self.tarjetas.setCurrentRow(fila)
            menu_de_fila(self.tabla, self.tabla.opciones, fila).popup(self.tarjetas.viewport().mapToGlobal(lugar))

    def filtros_en_uso(self) -> dict:
        return {"filtros": self._por_poner or self.filtros.elegidos}

    def poner_filtros(self, guardados: dict) -> None:
        self._por_poner = guardados.get("filtros", {})

    def elegida(self) -> actividades.EnLista | None:
        filas = elegidas(self.tabla)
        return self._vistas[filas[0]] if filas and filas[0] < len(self._vistas) else None

    def _segun_eleccion(self) -> None:
        una = self.elegida()
        self.adelanto.poner(una if self.vista.valor() != "calendario" else None)
        self._abrir.setEnabled(una is not None and not una.anulada)
        self._duplicar.setEnabled(una is not None)
        self._anular.setEnabled(una is not None)
        self._anular.setText("Reactivar" if una and una.anulada else "Anular…")
        for boton in (self._imprimir, self._exportar):
            boton.setEnabled(bool(self._vistas))

    def _abrir_elegida(self) -> None:
        if (una := self.elegida()) and not una.anulada:
            self.abrir_actividad(una.id)

    def _al_anular(self) -> None:
        una = self.elegida()
        if una.anulada:
            actividades.reactivar(self._base, una.id)
            self.hecho("Se reactivó la actividad")
        else:
            motivo = pedir_texto(self, "Anular actividad", f"«{una.titulo}» dejará de aparecer en las listas y en los informes. "
                                 "No se borra y se puede reactivar después.", "Motivo de la anulación", "Anular",
                                 "Escriba el motivo para continuar.", quita=True)
            if motivo is None:
                return
            actividades.anular(self._base, una.id, motivo)
            self.hecho("Se anuló la actividad", lambda: self._deshacer_anulacion(una.id))
        self._leer()

    def _deshacer_anulacion(self, actividad_id: str) -> None:
        actividades.reactivar(self._base, actividad_id)
        self._leer()

    def _al_etiquetar(self) -> None:
        if (una := self.elegida()) and DialogoEtiquetar(self, self._base, "actividad", [una.id], una.titulo).exec():
            self._leer()
            self.hecho("Se guardaron las etiquetas")

    def _al_duplicar(self) -> None:
        if una := self.elegida():
            self._abrir_editor(lambda: self.editor.duplicar(una.id))

    def _para_llevar(self) -> tuple[str, str, list, list]:
        """Título, detalle, columnas y filas de la lista como se ve, para imprimirla o exportarla."""
        columnas = [self.tabla.horizontalHeaderItem(n).text() for n in range(self.tabla.columnCount())]
        filas = [_fila(a) for a in self._vistas]
        if not self.de_todos:
            columnas.pop(PROGRAMA)
            filas = [f[:PROGRAMA] + f[PROGRAMA + 1:] for f in filas]
        nombre = "Actividades" if self.de_todos else f"Actividades de {programas.leer(self._base).nombre}"
        return nombre, self._cuantas.text(), columnas, filas

    def _al_imprimir(self) -> None:
        imprimir_lista(self, *self._para_llevar())

    def _al_exportar(self, como: str) -> None:
        seccion = self._para_llevar()
        if exportar(self, seccion[0], [seccion], como):
            self.hecho("Se guardó la lista")

    # --- Una actividad ---

    def regresar_a(self, regresar, a_donde: str) -> None:
        """La que se acaba de abrir se pidió desde otra página: al cerrarla o al guardarla completa, se regresa a ella."""
        self._regresar = regresar
        self.editor.regreso.setText(f"← Volver a {a_donde}")

    def abrir_actividad(self, actividad_id: str | None, borrador=None) -> None:
        """Con «borrador» continúa lo que quedó sin guardar."""
        self._abrir_editor(lambda: self.editor.continuar(borrador) if borrador else self.editor.cargar(
            actividad_id, self._programa_id or self._base.programa_id))

    def crear(self, planificada: bool = False) -> None:
        """Primero se elige qué es; con eso el editor muestra lo que hace falta."""
        ventana = DialogoCrear(self, planificada)
        if not ventana.exec():
            return
        if ventana.modelo:
            self.pide_proyecto.emit(ventana.modelo)
        else:
            self.empezar(ventana.tipo, ventana.estado.valor())

    def empezar(self, tipo: str, planificada: bool) -> None:
        self._abrir_editor(lambda: self.editor.nueva(self._programa_id or self._base.programa_id, tipo, planificada))

    def planificar(self, dias=(), clase: str = "actividad") -> None:
        """Una nueva, en planificación. Con «dias», ya con esas fechas."""
        self._abrir_editor(lambda: self.editor.planificar(self._programa_id or self._base.programa_id, dias, clase))

    def _ver_feriados(self) -> None:
        if DialogoFeriados(self, self._base).exec():
            self._mostrar()

    def _al_planificacion(self) -> None:
        """El documento con lo planificado de una semana o de un mes."""
        ventana = DialogoPlanificacion(self, self._base, self._programa_id)
        if ventana.exec():
            self.hecho("Se guardó la planificación")

    def _abrir_en(self, parte: str) -> None:
        """La elegida, directamente en sus fotos o en sus planillas."""
        self._abrir_elegida()
        if not self.editor.isHidden():
            self.editor.ir_a(parte)

    def _abrir_editor(self, cargar) -> None:
        self.regresar_a(None, "actividades")
        self.lista.hide()
        self.editor.show()
        self.editar_con(self.editor.barra)
        cargar()
        self.verticalScrollBar().setValue(0)

    def volver(self) -> None:
        self.editor.hide()
        self.lista.show()
        self.editar_con(None)
        self.verticalScrollBar().setValue(0)
        self._leer()
        if self._regresar:
            regresar, self._regresar = self._regresar, None
            regresar()

    def editando(self) -> bool:
        return not self.editor.isHidden()

    def puede_salir(self) -> bool:
        return self.editor.isHidden() or self.editor.puede_salir()


class PaginaTodasLasActividades(PaginaActividades):
    """Las de todos los programas de este equipo y las que no tienen programa."""

    de_todos = True


def _fila(a: actividades.EnLista) -> tuple:
    fechas = "" if not a.desde else f"{a.desde:%d/%m/%Y}" + (f" al {a.hasta:%d/%m/%Y}" if a.hasta != a.desde else "")
    falta = ", ".join(DATOS[c].split(" ", 1)[1] for c in a.faltan)
    return (fechas, f"{a.titulo} (anulada)" if a.anulada else a.titulo, a.programa, a.lugares,
            "" if a.personas is None else f"{a.personas}{' aprox.' if a.estimada else ''}", str(a.fotos or ""), a.estado,
            falta[:1].upper() + falta[1:], a.tipo, ", ".join(a.etiquetas))

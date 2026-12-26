"""Lista de actividades de un programa, o de todos, y la pantalla de cada una."""

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from cmc.datos import actividades, programas
from cmc.pantallas.actividad import Editor
from cmc.pantallas.controles import EnRenglones, Lista, con_menu, elegidas, llenar, tabla
from cmc.pantallas.escritura import Campo
from cmc.pantallas.imprimir import imprimir_lista
from cmc.pantallas.piezas import Pagina, pedir_texto, recordatorio, texto
from cmc.reglas.actividades import DATOS
from cmc.reglas.personas import sin_tildes

PROGRAMA = 2  # columna que solo se ve en la lista de todos los programas


class PaginaActividades(Pagina):
    """Las del programa que se está usando."""

    de_todos = False

    def __init__(self, base):
        super().__init__("Actividades",
                         "Eventos, talleres y jornadas de todos los proyectos y oficinas." if self.de_todos
                         else "Eventos, talleres y jornadas de este proyecto.", base, "actividades")
        self._base, self._programa_id = base, None if self.de_todos else base.programa_id
        self._vistas: list[actividades.EnLista] = []
        self.lista, self.editor = QWidget(), Editor(base)
        self._armar_lista()
        self.cuerpo.addWidget(self.lista)
        self.cuerpo.addWidget(self.editor)
        self.editor.hide()
        self.editor.salir.connect(self.volver)
        self._crear = self.boton_de_crear("Crear actividad…", self._al_crear)
        self.editor.hecho.connect(self.hecho)
        self.editor.pide_ficha.connect(self.pide_ficha)

    def _armar_lista(self) -> None:
        columna = QVBoxLayout(self.lista)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(12)
        arriba = QHBoxLayout()
        self.buscador = Campo(placeholderText="Buscar por nombre, lugar o código")
        self.buscador.setClearButtonEnabled(True)
        arriba.addWidget(self.buscador, 1)
        columna.addLayout(arriba)
        fila = EnRenglones()
        self._abrir, self._anular = QPushButton("Editar"), QPushButton("Anular…", objectName="peligro")
        self._imprimir = QPushButton("Imprimir lista…")
        self.anio, self.estado = Lista(), Lista([("Completas e incompletas", None), ("Solo las incompletas", False), ("Solo las completas", True)])
        self.con_anuladas = QCheckBox("Mostrar también las anuladas")
        for pieza in (self._abrir, self._anular, self._imprimir, self.anio, self.estado, self.con_anuladas):
            fila.addWidget(pieza)
        columna.addLayout(fila)
        self._cuantas = texto("", "ayuda")
        self._recordatorio = QVBoxLayout()
        columna.addLayout(self._recordatorio)
        columna.addWidget(self._cuantas)
        self.tabla = tabla(["Fecha", "Actividad", "Proyecto u oficina", "Lugar", "Personas", "Fotos", "Por completar"],
                           anchas=("Actividad", "Proyecto u oficina", "Lugar", "Por completar"))
        self.tabla.setColumnHidden(PROGRAMA, not self.de_todos)
        self.tabla.setMinimumHeight(420)
        self._recordatorio.addWidget(recordatorio(self.tabla, "«Editar» y «Anular»", 1))
        columna.addWidget(self.tabla)
        self._abrir.clicked.connect(self._abrir_elegida)
        self._anular.clicked.connect(self._al_anular)
        self._imprimir.clicked.connect(self._al_imprimir)
        self.buscador.textChanged.connect(self._mostrar)
        self.anio.currentIndexChanged.connect(self._mostrar)
        self.estado.currentIndexChanged.connect(self._mostrar)
        self.con_anuladas.toggled.connect(self._leer)
        self.tabla.cellDoubleClicked.connect(lambda *_: self._abrir_elegida())
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [("Editar", self._abrir_elegida if self._abrir.isEnabled() else None),
                                        (self._anular.text(), self._al_anular)])

    # --- Lista ---

    def al_mostrar(self) -> None:
        if self.editor.isHidden():
            self._leer()
        else:
            self.editor.al_volver()

    def sin_guardar(self) -> bool:
        return not self.editor.isHidden() and self.editor.sin_guardar()

    def _leer(self) -> None:
        self._todas = actividades.todas(self._base, self._programa_id, self.con_anuladas.isChecked())
        if self.de_todos:  # las de programas ocultos en este equipo no se mezclan aquí
            ocultos = {p.nombre for p in programas.todos(self._base) if not p.en_este_equipo}
            self._todas = [a for a in self._todas if a.programa not in ocultos]
        elegido = self.anio.currentData()
        self.anio.blockSignals(True)
        self.anio.clear()
        self.anio.addItem("Todos los años", None)
        for anio in sorted({n for a in self._todas if a.desde for n in range(a.desde.year, a.hasta.year + 1)}, reverse=True):
            self.anio.addItem(str(anio), anio)
        self.anio.setCurrentIndex(max(0, self.anio.findData(elegido)))
        self.anio.blockSignals(False)
        self._mostrar()

    def _mostrar(self, *_) -> None:
        antes, anio, completas = self.elegida(), self.anio.currentData(), self.estado.currentData()
        palabras = sin_tildes(self.buscador.text()).split()
        self._vistas = [
            a for a in self._todas
            if (anio is None or not a.desde or a.desde.year <= anio <= a.hasta.year)
            and (completas is None or completas == (not a.faltan))
            and all(p in sin_tildes(f"{a.titulo} {a.lugares} {a.codigo}") for p in palabras)]
        llenar(self.tabla, map(_fila, self._vistas))
        cuantas = len(self._vistas)
        incompletas = sum(bool(a.faltan) for a in self._vistas)
        self._cuantas.setText(
            "Todavía no hay actividades. Para registrar la primera, use «Crear actividad»." if not self._todas
            else "Ninguna actividad cumple con la búsqueda." if not cuantas
            else f"{'1 actividad' if cuantas == 1 else f'{cuantas} actividades'}. Incompletas: {incompletas}.")
        if cuantas:
            self.tabla.selectRow(next((n for n, a in enumerate(self._vistas) if antes and a.id == antes.id), 0))
        self._segun_eleccion()

    def elegida(self) -> actividades.EnLista | None:
        filas = elegidas(self.tabla)
        return self._vistas[filas[0]] if filas and filas[0] < len(self._vistas) else None

    def _segun_eleccion(self) -> None:
        una = self.elegida()
        self._abrir.setEnabled(una is not None and not una.anulada)
        self._anular.setEnabled(una is not None)
        self._anular.setText("Reactivar" if una and una.anulada else "Anular…")
        self._imprimir.setEnabled(bool(self._vistas))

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
            self.hecho("Se anuló la actividad")
        self._leer()

    def _al_imprimir(self) -> None:
        columnas = [self.tabla.horizontalHeaderItem(n).text() for n in range(self.tabla.columnCount())]
        filas = [_fila(a) for a in self._vistas]
        if not self.de_todos:
            columnas.pop(PROGRAMA)
            filas = [f[:PROGRAMA] + f[PROGRAMA + 1:] for f in filas]
        nombre = "Actividades" if self.de_todos else f"Actividades de {programas.leer(self._base).nombre}"
        imprimir_lista(self, nombre, self._cuantas.text(), columnas, filas)

    # --- Una actividad ---

    def _al_crear(self, boton) -> None:
        """El mismo botón crea la actividad o, dentro de ella, su planilla."""
        if self.editor.isHidden():
            self.abrir_actividad(None)
        else:
            self.editor.crear_planilla(boton)

    def abrir_actividad(self, actividad_id: str | None) -> None:
        self.editor.cargar(actividad_id, self._programa_id or self._base.programa_id)
        self.lista.hide()
        self.editor.show()
        self._crear.setText(self.editor.CREAR)
        self.verticalScrollBar().setValue(0)

    def volver(self) -> None:
        self.editor.hide()
        self.lista.show()
        self._crear.setText("Crear actividad…")
        self.verticalScrollBar().setValue(0)
        self._leer()

    def puede_salir(self) -> bool:
        return self.editor.isHidden() or self.editor.puede_salir()


class PaginaTodasLasActividades(PaginaActividades):
    """Las de todos los programas de este equipo y las que no tienen programa."""

    de_todos = True


def _fila(a: actividades.EnLista) -> tuple:
    fechas = "" if not a.desde else f"{a.desde:%d/%m/%Y}" + (f" al {a.hasta:%d/%m/%Y}" if a.hasta != a.desde else "")
    falta = ", ".join(DATOS[c].split(" ", 1)[1] for c in a.faltan)
    return (fechas, f"{a.titulo} (anulada)" if a.anulada else a.titulo, a.programa, a.lugares,
            "" if a.personas is None else f"{a.personas}{' aprox.' if a.estimada else ''}", str(a.fotos or ""),
            falta[:1].upper() + falta[1:])

"""Buscador con filtros y orden, para «Personas» y para inscribir en un grupo.

Cada filtro es un botón que ocupa lo que mide su nombre. Al tocarlo se despliegan sus
opciones y se pueden marcar varias sin que se cierre. Un filtro en uso dice qué se eligió
y tiene al lado una ✕ para quitarlo.
"""

from datetime import date

from PySide6.QtCore import QPoint, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QVBoxLayout, QWidget

from cmc.datos import filtros, personas
from cmc.pantallas.controles import EnRenglones, Lista, poner_visible
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import texto

LARGO_DEL_BOTON = 34  # letras de lo elegido que caben en el botón


class _Menu(QMenu):
    """Al marcar una opción no se cierra, para poder elegir varias seguidas."""

    def mouseReleaseEvent(self, evento) -> None:
        accion = self.actionAt(evento.position().toPoint())
        if accion and accion.isCheckable():
            accion.trigger()
            return
        super().mouseReleaseEvent(evento)


class _BotonDeFiltro(QWidget):
    cambio = Signal()

    def __init__(self, fuente, clase: filtros.ClaseDeFiltro):
        """«fuente» da aquello de donde salen las opciones: la base o una lista."""
        super().__init__()
        self._fuente, self.clase = fuente, clase
        self.elegidas: list[tuple[str, object]] = []  # nombre y valor de cada opción marcada
        fila = QHBoxLayout(self)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        self.boton = QPushButton(objectName="filtro")
        self.quitar = QPushButton("✕", objectName="quitarFiltro")
        self.quitar.setToolTip(f"Quitar el filtro «{self.clase.nombre}»")
        self.quitar.setAccessibleName(self.quitar.toolTip())
        fila.addWidget(self.boton)
        fila.addWidget(self.quitar)
        self.boton.clicked.connect(self._desplegar)
        self.quitar.clicked.connect(self.limpiar)
        self._mostrar()

    @property
    def valores(self) -> list:
        return [valor for _, valor in self.elegidas]

    def _desplegar(self) -> None:
        menu = _Menu(self)
        self.llenar_menu(menu)
        menu.exec(self.boton.mapToGlobal(QPoint(0, self.boton.height() + 2)))
        menu.deleteLater()

    def llenar_menu(self, menu: QMenu) -> None:
        """Las opciones se leen al abrir, así siempre están al día."""
        for nombre, valor in self.clase.opciones(self._fuente()):
            accion = menu.addAction(nombre.replace("&", "&&"))
            accion.setCheckable(True)
            accion.setChecked(valor in self.valores)
            accion.toggled.connect(lambda si, par=(nombre, valor): self._marcar(par, si))

    def _marcar(self, par, si: bool) -> None:
        self.elegidas = [e for e in self.elegidas if e != par] + ([par] if si else [])
        self._mostrar()
        self.cambio.emit()

    def elegir(self, *valores) -> None:
        self.elegidas = [(n, v) for n, v in self.clase.opciones(self._fuente()) if v in valores]
        self._mostrar()
        self.cambio.emit()

    def limpiar(self) -> None:
        self.elegidas = []
        self._mostrar()
        self.cambio.emit()

    def _mostrar(self) -> None:
        en_uso = bool(self.elegidas)
        nombre = self.clase.nombre
        if en_uso:
            primera = self.elegidas[0][0]
            primera = primera if len(primera) <= LARGO_DEL_BOTON else primera[:LARGO_DEL_BOTON - 1] + "…"
            nombre += f": {primera}" + (f" y {len(self.elegidas) - 1} más" if len(self.elegidas) > 1 else "")
        self.boton.setText(f"{nombre}  ▾".replace("&", "&&"))
        self.boton.setToolTip("Se muestra lo que cumple alguna de estas opciones:\n"
                              + "\n".join(n for n, _ in self.elegidas) if en_uso else "")
        self.boton.setProperty("enUso", en_uso)
        self.boton.style().unpolish(self.boton)
        self.boton.style().polish(self.boton)
        self.quitar.setVisible(en_uso)
        # Los que no son de uso diario aparecen aquí solo cuando se eligen en «Más filtros».
        poner_visible(self, en_uso or self.clase.siempre)
        self.updateGeometry()


class RenglonDeFiltros(QWidget):
    """Los botones de los filtros, juntos. Se pueden usar varios a la vez y se limpian con un solo clic."""

    cambio = Signal()

    def __init__(self, fuente, clases: dict[str, filtros.ClaseDeFiltro]):
        super().__init__()
        self._fuente = fuente
        renglones = EnRenglones()
        self.setLayout(renglones)
        self.filtros: dict[str, _BotonDeFiltro] = {}
        for clave, clase in clases.items():
            uno = self.filtros[clave] = _BotonDeFiltro(fuente, clase)
            renglones.addWidget(uno)
            uno.cambio.connect(self._al_filtrar)
        self.mas = QPushButton("Más filtros  ▾", objectName="filtro")
        self.mas.clicked.connect(self._desplegar_mas)
        self.quitar = QPushButton("✕  Limpiar filtros", objectName="limpiar")
        self.quitar.setToolTip("Quita todos los filtros y vuelve a mostrar la lista completa")
        self.quitar.clicked.connect(self.limpiar)
        renglones.addWidget(self.mas)
        renglones.addWidget(self.quitar)
        poner_visible(self.mas, any(not c.siempre for c in clases.values()))
        if all(c.siempre for c in clases.values()):
            self.mas.hide()
        self._segun_uso()

    @property
    def elegidos(self) -> dict[str, list]:
        return {clave: uno.valores for clave, uno in self.filtros.items() if uno.elegidas}

    def poner(self, elegidos: dict[str, list]) -> None:
        """Marca de una vez lo que se guardó. Lo que ya no existe se ignora."""
        self.blockSignals(True)
        for clave, valores in elegidos.items():
            if clave in self.filtros:  # lo guardado convierte en listas los pares de valores
                self.filtros[clave].elegir(*(tuple(v) if isinstance(v, list) else v for v in valores))
        self.blockSignals(False)
        self._al_filtrar()

    def _desplegar_mas(self) -> None:
        menu = _Menu(self)
        self.llenar_mas(menu)
        menu.exec(self.mas.mapToGlobal(QPoint(0, self.mas.height() + 2)))
        menu.deleteLater()

    def llenar_mas(self, menu: QMenu) -> None:
        for uno in self.filtros.values():
            if not uno.clase.siempre:
                interior = _Menu(uno.clase.nombre, menu)
                uno.llenar_menu(interior)
                menu.addMenu(interior)

    def _al_filtrar(self) -> None:
        self._segun_uso()
        self.cambio.emit()

    def _segun_uso(self) -> None:
        self.quitar.setVisible(bool(self.elegidos))
        self.updateGeometry()

    def actualizar(self) -> None:
        """Quita de lo elegido lo que ya no existe, por ejemplo un programa que se ocultó."""
        for uno in self.filtros.values():
            if uno.elegidas:
                hay = uno.clase.opciones(self._fuente())
                if sobran := [e for e in uno.elegidas if e not in hay]:
                    uno.elegir(*(v for e, v in uno.elegidas if (e, v) not in sobran))

    def limpiar(self) -> None:
        self.blockSignals(True)
        for uno in self.filtros.values():
            if uno.elegidas:
                uno.limpiar()
        self.blockSignals(False)
        self._al_filtrar()


class BarraDeFiltros(QWidget):
    """Para listas de personas: el buscador, los filtros y el orden."""

    cambio = Signal()

    def __init__(self, base):
        super().__init__()
        self._base = base
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(8)
        self.buscador = Campo(placeholderText="Buscar por nombre, apellido, número de documento o código del MINEDUC")
        self.buscador.setClearButtonEnabled(True)
        self.arriba = QHBoxLayout()
        self.arriba.addWidget(self.buscador, 1)
        columna.addLayout(self.arriba)

        fila = QHBoxLayout()
        self.renglon = RenglonDeFiltros(lambda: base, filtros.FILTROS)
        self.filtros, self.mas, self.quitar, self.llenar_mas = self.renglon.filtros, self.renglon.mas, self.renglon.quitar, self.renglon.llenar_mas
        self.renglon.cambio.connect(self.cambio)
        self.quitar.clicked.disconnect()
        self.quitar.clicked.connect(self.limpiar)
        fila.addWidget(self.renglon, 1)
        rotulo = texto("Ordenar por", "ayuda")
        rotulo.setWordWrap(False)
        self.orden = Lista([(nombre, clave) for clave, nombre in filtros.ORDENES.items()])
        self.orden.setSizeAdjustPolicy(Lista.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.orden.setMinimumContentsLength(12)
        self.orden.view().setMinimumWidth(self.orden.view().sizeHintForColumn(0) + 40)
        fila.addWidget(rotulo)
        fila.addWidget(self.orden)
        columna.addLayout(fila)
        self.orden.currentIndexChanged.connect(self.cambio)

        # Se busca cuando se deja de escribir, no con cada letra.
        self.espera = QTimer(self, singleShot=True, interval=150)
        self.espera.timeout.connect(self.cambio)
        self.buscador.textChanged.connect(lambda: self.espera.start())

    @property
    def elegidos(self) -> dict[str, list]:
        return self.renglon.elegidos

    def actualizar(self) -> None:
        self.renglon.actualizar()

    def limpiar(self) -> None:
        """Quita los filtros y lo buscado. El orden elegido se queda."""
        self.blockSignals(True)
        self.buscador.clear()
        self.espera.stop()
        self.renglon.limpiar()
        self.blockSignals(False)
        self.cambio.emit()

    def en_uso(self) -> dict:
        """Lo elegido, para abrir igual la próxima vez."""
        return {"orden": self.orden.currentData(), "filtros": self.elegidos}

    def poner(self, guardado: dict) -> None:
        self.orden.setCurrentIndex(max(0, self.orden.findData(guardado.get("orden"))))
        self.renglon.poner(guardado.get("filtros", {}))

    def buscar(self, con_anuladas: bool = False) -> list[personas.PersonaEnLista]:
        self.espera.stop()
        return filtros.aplicar(personas.buscar(self._base, self.buscador.text(), con_anuladas),
                               self.elegidos, self.orden.currentData(), date.today())

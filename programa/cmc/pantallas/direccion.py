"""Dirección: cómo va cada informe mensual de todas las oficinas, para revisarlos en cualquier momento."""

from PySide6.QtWidgets import QHBoxLayout, QPushButton

from cmc.pantallas.controles import alto_de_tabla, con_menu, elegidas, etiquetar, llenar, tabla
from cmc.pantallas.imprimir import imprimir_lista
from cmc.pantallas.listas import exportar, formas_de_exportar
from cmc.pantallas.piezas import Pagina, SelectorDeMes, abrir, desplegar, recordatorio, tarjeta, texto
from cmc.reglas.calendario import MESES
from cmc.tareas import direccion

COLUMNAS = ("Oficina", "Informe", "SNIP", "Proyectos", "Grupos", "Personas en grupos", "Actividades", "Personas en actividades", "Estado")


class PaginaDireccion(Pagina):
    def __init__(self, base):
        super().__init__("Dirección", "Los informes mensuales y las actividades de todas las oficinas.", base, "direccion")
        self._base, self._filas = base, []
        self.mes = SelectorDeMes()
        self.mes.cambio.connect(self.al_mostrar)
        self.cuerpo.addWidget(self.mes)
        marco, interior = tarjeta()
        self._titulo = texto("", "seccion")
        interior.addWidget(self._titulo)
        interior.addWidget(texto("Cada informe se puede abrir y crear cuando haga falta, aunque el mes no haya terminado.", "ayuda"))
        self.tabla = tabla(list(COLUMNAS), anchas=("Informe", "Proyectos"))
        etiquetar(self.tabla, "Estado")
        interior.addWidget(self.tabla)
        interior.addWidget(recordatorio(self.tabla, "«Abrir el informe» y «Ver el documento»"))
        fila = QHBoxLayout()
        self._abrir, self._ver = QPushButton("Abrir el informe"), QPushButton("Ver el documento")
        self._ver.setToolTip("Abre el último documento de Word creado para ese mes")
        self._imprimir, self._exportar = QPushButton("Imprimir lista…"), QPushButton("Exportar  ▾")
        for boton in (self._abrir, self._ver, self._imprimir, self._exportar):
            fila.addWidget(boton)
        fila.addStretch()
        interior.addLayout(fila)
        self._totales = texto("", "ayuda")
        interior.addWidget(self._totales)
        self.cuerpo.addWidget(marco)
        self._abrir.clicked.connect(self._al_abrir)
        self._ver.clicked.connect(lambda: abrir(self.elegido().documento))
        self._imprimir.clicked.connect(lambda: imprimir_lista(self, *self._para_llevar()))
        self._exportar.clicked.connect(lambda: desplegar(self._exportar, formas_de_exportar(self._al_exportar)))
        self.tabla.cellDoubleClicked.connect(lambda *_: self._al_abrir())
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [("Abrir el informe", self._al_abrir), ("Ver el documento", self._ver.click if self._ver.isEnabled() else None)])

    def al_mostrar(self) -> None:
        antes = self.elegido()
        self._filas = direccion.informes_del_mes(self._base, self.mes.anio, self.mes.mes)
        self._titulo.setText(f"Informes de {MESES[self.mes.mes - 1]} de {self.mes.anio}")
        llenar(self.tabla, map(_fila, self._filas))
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self._filas), 1), 12)))
        if self._filas:
            self.tabla.selectRow(next((n for n, f in enumerate(self._filas) if antes and f.informe.id == antes.informe.id), 0))
        creados = sum(f.documento is not None for f in self._filas)
        self._totales.setText("Todavía no hay informes. Se crean en «Informes mensuales»." if not self._filas else
                              f"Informes creados: {creados} de {len(self._filas)}. Actividades: {sum(f.actividades for f in self._filas)}. Las personas de un "
                              "informe pueden estar también en otro; por eso no se suman entre sí.")
        self._segun_eleccion()

    def elegido(self) -> direccion.DelMes | None:
        filas = elegidas(self.tabla)
        return self._filas[filas[0]] if filas and filas[0] < len(self._filas) else None

    def _segun_eleccion(self) -> None:
        una = self.elegido()
        self._abrir.setEnabled(una is not None)
        self._ver.setEnabled(bool(una and una.documento))
        for boton in (self._imprimir, self._exportar):
            boton.setEnabled(bool(self._filas))

    def _al_abrir(self) -> None:
        if una := self.elegido():
            self.pide_informe.emit(una.informe.id, self.mes.anio, self.mes.mes)

    def _para_llevar(self) -> tuple[str, str, list, list]:
        return self._titulo.text(), self._totales.text(), list(COLUMNAS), [_fila(f) for f in self._filas]

    def _al_exportar(self, como: str) -> None:
        seccion = self._para_llevar()
        if exportar(self, seccion[0], [seccion], como):
            self.hecho("Se guardó la lista")


def _fila(f: direccion.DelMes) -> tuple:
    cifra = lambda n: str(n) if n else ""  # noqa: E731
    return (f.informe.oficina, f.informe.nombre, f.informe.snip, ", ".join(f.proyectos), cifra(f.grupos), cifra(f.personas), cifra(f.actividades),
            cifra(f.atendidas), "Informe creado" if f.documento else "Sin crear")

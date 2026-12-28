"""Los documentos de una actividad, un proyecto o una persona: los mismos de «Documentos», enlazados y sin copiarse."""

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QFrame, QPushButton, QVBoxLayout

from cmc.datos import trabajo
from cmc.pantallas.controles import EnRenglones, TablaMarcable, alto_de_tabla, con_menu, elegidas, llenar, poner_visible, tabla
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import DialogoCorto, abrir, avisar, desplegar, mostrar_en_la_carpeta, recordatorio, texto
from cmc.reglas.documentos import proponer_tipo
from cmc.reglas.personas import sin_tildes


def traer(padre, base, originales: list[Path], carpeta: str | None = None) -> tuple[list[str], dict[str, str]] | None:
    """Copia archivos a «Documentos» y dice cuáles ya estaban. Sin «carpeta», cada uno va a la de su tipo. None si algo falló."""
    nuevos, repetidos = [], {}
    try:
        for destino in {carpeta if carpeta is not None else proponer_tipo(o.name) for o in originales}:
            suyos = [o for o in originales if carpeta is not None or proponer_tipo(o.name) == destino]
            mas, otros = trabajo.copiar_aqui(base, suyos, destino)
            nuevos += mas
            repetidos |= otros
    except OSError as error:
        avisar(padre, "No se pudo completar", "Compruebe que el documento no esté abierto en otro programa.", str(error))
        return None
    if nuevos:
        por_ruta = {d.ruta: d for d in trabajo.todos(base)}
        for d in (por_ruta[r] for r in nuevos if r in por_ruta):
            if not d.tipo and (tipo := proponer_tipo(d.nombre)):
                trabajo.anotar(base, d, tipo=tipo)
    return nuevos, repetidos


class Enlazados(QFrame):
    """La tarjeta con la lista y sus botones. Lo que se enlaza o se quita se guarda de inmediato."""

    hecho = Signal(str)

    def __init__(self, base, tabla_: str, titulo: str):
        super().__init__(objectName="tarjeta")
        self._base, self._tabla, self._de, self._documentos = base, tabla_, None, []
        columna = QVBoxLayout(self)
        columna.setContentsMargins(20, 18, 20, 18)
        columna.setSpacing(12)
        columna.addWidget(texto(titulo, "seccion"))
        self._ayuda = texto("Cartas, solicitudes, presentaciones y otros archivos. Un mismo documento puede servir a varias cosas sin copiarse, y siempre está en «Documentos».", "ayuda")
        columna.addWidget(self._ayuda)
        self.tabla = tabla(["Documento", "Tipo", "Se usa en", "Carpeta"], anchas=("Documento", "Se usa en"))
        columna.addWidget(self.tabla)
        columna.addWidget(recordatorio(self.tabla, "«Abrir», «Mostrar en la carpeta» y «Quitar de aquí»"))
        self.agregar = QPushButton("Agregar documento  ▾")
        self.agregar.clicked.connect(lambda: desplegar(self.agregar, [("Elegir de los que ya están…", self.elegir), ("Copiar desde otra carpeta…", self.copiar)]))
        self._abrir, self._mostrar, self._quitar = QPushButton("Abrir"), QPushButton("Mostrar en la carpeta"), QPushButton("Quitar de aquí")
        self._quitar.setToolTip("El documento se conserva en «Documentos». Solo deja de aparecer aquí")
        fila = EnRenglones()
        for boton in (self.agregar, self._abrir, self._mostrar, self._quitar):
            fila.addWidget(boton)
        columna.addLayout(fila)
        self._abrir.clicked.connect(lambda: self._elegido() and abrir(self._elegido().archivo))
        self._mostrar.clicked.connect(lambda: mostrar_en_la_carpeta(self._elegido().archivo))
        self._quitar.clicked.connect(self._al_quitar)
        self.tabla.cellDoubleClicked.connect(lambda *_: self._abrir.click())
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [(b.text(), b.click) for b in (self._abrir, self._mostrar, self._quitar)])

    def mostrar(self, registro_id: str | None) -> None:
        """Sin identificador todavía no se ha guardado y no hay a qué enlazar."""
        self._de = registro_id
        poner_visible(self, bool(registro_id))
        if registro_id:
            self._llenar()

    def _llenar(self) -> None:
        self._documentos = trabajo.de(self._base, self._tabla, self._de)
        llenar(self.tabla, ((d.nombre, d.tipo or "Sin clasificar", ", ".join(e.nombre for e in d.enlaces if e.id != self._de), d.carpeta) for d in self._documentos))
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(len(self._documentos), 8)))
        poner_visible(self.tabla, bool(self._documentos))
        for boton in (self._abrir, self._mostrar, self._quitar):
            poner_visible(boton, bool(self._documentos))
        if self._documentos:
            self.tabla.selectRow(0)
        self._segun_eleccion()

    def _elegido(self) -> trabajo.Documento | None:
        filas = elegidas(self.tabla)
        return self._documentos[filas[0]] if filas and filas[0] < len(self._documentos) else None

    def _segun_eleccion(self) -> None:
        for boton in (self._abrir, self._mostrar, self._quitar):
            boton.setEnabled(self._elegido() is not None)

    def elegir(self) -> None:
        ventana = DialogoElegir(self, [d for d in trabajo.todos(self._base) if d.id and not d.por_eliminar and d.id not in {x.id for x in self._documentos}])
        if ventana.exec():
            self._enlazar(sorted(ventana.tabla.marcadas))

    def copiar(self) -> None:
        escogidos, _ = QFileDialog.getOpenFileNames(self, "Documentos para agregar")
        if escogidos:
            self.agregar_archivos([Path(e) for e in escogidos])

    def agregar_archivos(self, originales: list[Path]) -> None:
        """Los copia y los enlaza. De uno que ya estaba se enlaza el que hay."""
        if traidos := traer(self, self._base, originales):
            nuevos, repetidos = traidos
            por_ruta = {d.ruta: d.id for d in trabajo.todos(self._base)}
            self._enlazar([por_ruta[r] for r in (*nuevos, *repetidos.values()) if r in por_ruta], len(repetidos))

    def _enlazar(self, ids: list[str], ya_estaban: int = 0) -> None:
        with self._base.transaccion():
            for documento_id in ids:
                trabajo.enlazar(self._base, documento_id, self._tabla, self._de)
        self._llenar()
        if ids:
            self.hecho.emit(("Se agregó el documento" if len(ids) == 1 else f"Se agregaron {len(ids)} documentos")
                            + (f". Ya estaban en «Documentos»: {ya_estaban}. Se usó el mismo archivo, sin copiarlo" if ya_estaban else ""))

    def _al_quitar(self) -> None:
        d = self._elegido()
        with self._base.transaccion():
            trabajo.desenlazar(self._base, d.id, self._tabla, self._de)
        self._llenar()
        self.hecho.emit(f"«{d.nombre}» ya no aparece aquí. Sigue en «Documentos»")


class DialogoElegir(DialogoCorto):
    def __init__(self, padre, documentos: list[trabajo.Documento]):
        super().__init__(padre, "Elegir documentos", "Agregar los marcados", 760)
        self._documentos = documentos
        self.buscador = Campo(placeholderText="Buscar por nombre, carpeta, tipo o uso")
        self.tabla = TablaMarcable(["Documento", "Tipo", "Carpeta", "Se usa en"], anchas=("Documento", "Se usa en"))
        self.tabla.setMinimumHeight(340)
        self.columna.addWidget(self.buscador)
        self.columna.addWidget(self.tabla)
        self.buscador.textChanged.connect(self._mostrar)
        self._mostrar()

    def _mostrar(self) -> None:
        palabras = sin_tildes(self.buscador.text()).split()
        hallados = [d for d in self._documentos if all(p in sin_tildes(f"{d.ruta} {d.tipo} {d.nota} {d.programa} {d.enlace}") for p in palabras)]
        self.tabla.poner([d.id for d in hallados], ((d.nombre, d.tipo or "Sin clasificar", d.carpeta, ", ".join(filter(None, (d.programa, d.enlace)))) for d in hallados))

    def revisar(self) -> None:
        if not self.tabla.marcadas:
            raise ValueError("Marque al menos un documento." if self._documentos else "Todavía no hay documentos. Use «Copiar desde otra carpeta».")


class DialogoDocumentos(DialogoCorto):
    """Los de un proyecto, en su propia ventana."""

    def __init__(self, padre, base, tabla_: str, registro_id: str, nombre: str):
        super().__init__(padre, "Documentos", "Cerrar", 860)
        self.enlazados = Enlazados(base, tabla_, f"Documentos de «{nombre}»")
        self.columna.addWidget(self.enlazados)
        self.aviso = texto("", "ayuda")
        self.columna.addWidget(self.aviso)
        self.enlazados.hecho.connect(self.aviso.setText)
        self.enlazados.mostrar(registro_id)
        self.solo_cerrar()

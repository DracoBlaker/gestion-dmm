"""Etiquetas en pantalla: ponerlas en una ficha, en varias a la vez, y administrarlas en «Ajustes»."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from cmc.datos import etiquetas
from cmc.pantallas.controles import EnRenglones, Lista, ListaEscribible, abrir_bajo, alto_de_tabla, con_menu, elegidas, etiquetar, llenar, tabla
from cmc.pantallas.escritura import Campo
from cmc.pantallas.filtros import _agregar_buscador, _Menu
from cmc.pantallas.piezas import DialogoCorto, confirmar, etiqueta as ficha_de_color, pedir_texto, recordatorio, tarjeta, texto
from cmc.reglas import etiquetas as reglas
from cmc.tareas.ortografia import TEXTO


class Etiquetas(QWidget):
    """Las que tiene algo, cada una con su ✕, y un botón para agregar. Se guardan junto con lo demás de la pantalla."""

    cambio = Signal()

    def __init__(self, base, tabla_: str):
        super().__init__()
        self._base, self._tabla, self._nombres = base, tabla_, ()
        self._renglon = EnRenglones()
        self.setLayout(self._renglon)
        self.agregar = QPushButton("Agregar etiqueta  ▾", objectName="filtro")
        self.agregar.setToolTip("Una palabra para agrupar y buscar después. Elija una o cree otra")
        self.agregar.clicked.connect(self._desplegar)
        self._renglon.addWidget(self.agregar)

    def valor(self) -> tuple[str, ...]:
        return self._nombres

    def poner(self, nombres) -> None:
        self._nombres = tuple(sorted(nombres, key=reglas.igual))
        self._mostrar()

    def _mostrar(self) -> None:
        while self._renglon.count():
            una = self._renglon.takeAt(0).widget()
            if una is not self.agregar:
                una.hide()
                una.deleteLater()
        tonos = {e.nombre: e.tono for e in etiquetas.para_elegir(self._base, self._tabla)}
        for nombre in self._nombres:
            self._renglon.addWidget(self._una(nombre, tonos.get(nombre, "")))
        self._renglon.addWidget(self.agregar)
        self.agregar.show()
        self.updateGeometry()

    def _una(self, nombre: str, tono: str) -> QWidget:
        junta = QWidget()
        fila = QHBoxLayout(junta)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(0)
        dicha = ficha_de_color(nombre, tono)
        dicha.setWordWrap(False)
        quitar = QPushButton("✕", objectName="quitarFiltro")
        quitar.setToolTip(f"Quitar la etiqueta «{nombre}»")
        quitar.setAccessibleName(quitar.toolTip())
        quitar.clicked.connect(lambda: self._cambiar([n for n in self._nombres if n != nombre]))
        fila.addWidget(dicha)
        fila.addWidget(quitar)
        return junta

    def _cambiar(self, nombres) -> None:
        self.poner(nombres)
        self.cambio.emit()

    def _desplegar(self) -> None:
        menu = _Menu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.llenar_menu(menu)
        abrir_bajo(self.agregar, menu)

    def llenar_menu(self, menu) -> None:
        opciones, acciones, clase = etiquetas.para_elegir(self._base, self._tabla), [], None
        if len(opciones) > 10:
            _agregar_buscador(menu, acciones)
        for e in sorted(opciones, key=lambda e: e.clase or "zz"):
            if e.clase != clase:
                menu.addSection(e.clase or "Otras")
                clase = e.clase
            accion = menu.addAction(e.nombre.replace("&", "&&"))
            accion.setCheckable(True)
            accion.setChecked(e.nombre in self._nombres)
            accion.toggled.connect(lambda si, n=e.nombre: self._cambiar([*self._nombres, n] if si else [x for x in self._nombres if x != n]))
            acciones.append(accion)
        menu.addSeparator()
        menu.addAction("Crear otra etiqueta…").triggered.connect(self.crear)

    def crear(self) -> None:
        nombre = pedir_texto(self, "Crear etiqueta", "Una palabra o dos, para encontrar juntas las cosas que se parecen. Queda disponible en toda la aplicación.",
                             "Etiqueta", "Agregar", "Escriba el nombre de la etiqueta.", revisa=TEXTO)
        if nombre:
            nombre = " ".join(nombre.split())[:reglas.LARGO].rstrip()
            ya = next((e.nombre for e in etiquetas.todas(self._base) if reglas.igual(e.nombre) == reglas.igual(nombre)), nombre)
            if ya not in self._nombres:
                self._cambiar([*self._nombres, ya])


class DialogoEtiquetar(DialogoCorto):
    """Para varios a la vez: se agregan y se quitan algunas, y las demás de cada uno se conservan."""

    def __init__(self, padre, base, tabla_: str, ids: list[str], de_que: str):
        super().__init__(padre, "Etiquetas", "Guardar", 560)
        self._base, self._tabla, self._ids = base, tabla_, ids
        una = len(ids) == 1
        todos = [set(etiquetas.de(base, tabla_, i)) for i in ids]
        self._antes = set.intersection(*todos) if todos else set()
        self.columna.addWidget(texto(de_que if una else f"{de_que}. Aquí se ven solo las etiquetas que tienen todos: las demás de cada uno se conservan."))
        self.control = Etiquetas(base, tabla_)
        self.control.poner(self._antes)
        self.columna.addWidget(self.control)
        self.cambiados = 0

    def revisar(self) -> None:
        ahora = set(self.control.valor())
        self.cambiados = etiquetas.cambiar_varias(self._base, self._tabla, self._ids, agregar=ahora - self._antes, quitar=self._antes - ahora)


class TarjetaDeEtiquetas(QWidget):
    """En «Ajustes»: crear, cambiar, unir y quitar."""

    cambio = Signal()

    def __init__(self, base):
        super().__init__()
        self._base, self._todas = base, []
        marco, interior = tarjeta()
        fuera = QHBoxLayout(self)
        fuera.setContentsMargins(0, 0, 0, 0)
        fuera.addWidget(marco)
        interior.addWidget(texto("Etiquetas", "seccion"))
        interior.addWidget(texto("Palabras para agrupar y buscar personas, actividades, proyectos y documentos. Los ejes de trabajo y el papel de una persona "
                                 "también son etiquetas. Al cambiar una, cambia en todo lo que la tiene.", "ayuda"))
        self.tabla = tabla(["Etiqueta", "Clase", "Color", "Usos"], anchas=("Etiqueta", "Clase"))
        etiquetar(self.tabla, "Color")
        interior.addWidget(self.tabla)
        interior.addWidget(recordatorio(self.tabla, "«Editar», «Unir con otra» y «Quitar»"))
        fila = EnRenglones()
        crear = QPushButton("Crear etiqueta…")
        self._editar, self._unir = QPushButton("Editar…"), QPushButton("Unir con otra…")
        self._quitar = QPushButton("Quitar…", objectName="peligro")
        for boton, hacer in ((crear, lambda: self._abrir(None)), (self._editar, lambda: self._abrir(self._elegida())), (self._unir, self._al_unir), (self._quitar, self._al_quitar)):
            boton.clicked.connect(lambda _=False, h=hacer: h())
            fila.addWidget(boton)
        interior.addLayout(fila)
        self.tabla.cellDoubleClicked.connect(lambda *_: self._abrir(self._elegida()))
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [("Editar…", lambda: self._abrir(self._elegida())), ("Unir con otra…", self._al_unir if len(self._todas) > 1 else None),
                                        ("Quitar…", self._al_quitar)])

    def mostrar(self) -> None:
        antes = self._elegida()
        self._todas = etiquetas.todas(self._base)
        llenar(self.tabla, ((e.nombre, e.clase or "Sin clase", reglas.NOMBRES_DE_COLOR.get(e.color, "Gris"), str(e.usos)) for e in self._todas))
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self._todas), 1), 10)))
        if self._todas:
            self.tabla.selectRow(next((n for n, e in enumerate(self._todas) if antes and e.id == antes.id), 0))
        self._segun_eleccion()

    def _elegida(self) -> etiquetas.Etiqueta | None:
        filas = elegidas(self.tabla)
        return self._todas[filas[0]] if filas and filas[0] < len(self._todas) else None

    def _segun_eleccion(self) -> None:
        for boton, hacen_falta in ((self._editar, 1), (self._unir, 2), (self._quitar, 1)):
            boton.setEnabled(self._elegida() is not None and len(self._todas) >= hacen_falta)

    def _abrir(self, una: etiquetas.Etiqueta | None) -> None:
        if DialogoEtiqueta(self, self._base, una).exec():
            self._cambiaron()

    def _al_unir(self) -> None:
        sobra = self._elegida()
        ventana = DialogoUnirEtiqueta(self, sobra, [e for e in self._todas if e.id != sobra.id])
        if ventana.exec():
            etiquetas.unir(self._base, sobra.id, ventana.otra.currentData())
            self._cambiaron()

    def _al_quitar(self) -> None:
        una = self._elegida()
        if confirmar(self, "Quitar etiqueta", f"«{una.nombre}» dejará de verse en todo lo que la tiene. Usos: {una.usos}.", "Quitar",
                     "Lo que la tenía no se borra. Si crea otra vez una etiqueta con ese nombre, regresa a donde estaba.", quita=True):
            etiquetas.quitar(self._base, una.id)
            self._cambiaron()

    def _cambiaron(self) -> None:
        self.mostrar()
        self.cambio.emit()


class DialogoEtiqueta(DialogoCorto):
    def __init__(self, padre, base, una: etiquetas.Etiqueta | None):
        super().__init__(padre, "Editar etiqueta" if una else "Crear etiqueta", "Guardar" if una else "Crear")
        self._base, self._una = base, una
        self.nombre = Campo(una.nombre if una else "", placeholderText="Por ejemplo: Feria municipal", revisa=TEXTO)
        self.clase = ListaEscribible(sorted({*reglas.CLASES, *(e.clase for e in etiquetas.todas(base) if e.clase)}))
        self.clase.lineEdit().setPlaceholderText("Opcional")
        self.clase.setEditText(una.clase if una else "")
        self.color = Lista([(nombre, clave) for clave, nombre in reglas.NOMBRES_DE_COLOR.items()])
        self.color.setCurrentIndex(max(0, self.color.findData(una.color if una else "gris")))
        for rotulo, control in (("Etiqueta", self.nombre), ("Clase", self.clase), ("Color", self.color)):
            self.formulario.addRow(rotulo, control)
        self.formulario.addRow(texto("La clase reúne varias etiquetas. Las de «Papel de una persona» se ofrecen solo en las fichas, y las de "
                                     "«Eje de trabajo», en actividades, proyectos y documentos. Las demás se ofrecen en todo.", "ayuda"))

    def revisar(self) -> None:
        etiquetas.guardar(self._base, self._una and self._una.id, self.nombre.text(), self.clase.currentText(), self.color.currentData())


class DialogoUnirEtiqueta(DialogoCorto):
    def __init__(self, padre, sobra: etiquetas.Etiqueta, otras: list[etiquetas.Etiqueta]):
        super().__init__(padre, "Unir con otra etiqueta", "Unir")
        self.columna.addWidget(texto(f"Todo lo que tiene la etiqueta «{sobra.nombre}» pasará a tener la que elija."))
        self.otra = Lista([(e.nombre, e.id) for e in otras])
        self.formulario.addRow("Etiqueta que queda", self.otra)

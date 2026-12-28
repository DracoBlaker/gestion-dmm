"""Cuántas mujeres y hombres llegaron, de aquí y de otro país. Se escribe directamente en la pantalla de la actividad."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from cmc.datos.actividades import Publico
from cmc.pantallas.controles import ListaEscribible, poner_visible
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import texto
from cmc.reglas import actividades as reglas
from cmc.tareas.ortografia import TEXTO

COLUMNAS = ("Nacionales", "Extranjeros")
RENGLONES = {"Mujeres": ("mujeres", "extranjeras"), "Hombres": ("hombres", "extranjeros"), "Sin dato de sexo": ("sin_dato", None)}


def leer_numero(campo: Campo, que: str) -> int | None:
    """Un número que puede quedar vacío. Da ValueError si se escribió otra cosa."""
    escrito = campo.text().strip().replace(",", "")
    if not escrito:
        return None
    if not escrito.isdigit() or int(escrito) > 1_000_000:
        raise ValueError(f"{que} debe ser un número, por ejemplo 60.")
    return int(escrito)


class Cuadro(QFrame):
    """Un tipo de público con su cuadro: mujeres y hombres a un lado, nacionales y extranjeros arriba."""

    cambio = Signal()
    quitar = Signal()

    def __init__(self, publico: Publico):
        super().__init__(objectName="cuadro")
        self._id = publico.id
        columna = QVBoxLayout(self)
        columna.setContentsMargins(14, 12, 14, 12)
        arriba = QHBoxLayout()
        self.tipo = ListaEscribible(reglas.PUBLICOS, revisa=TEXTO)
        self.tipo.setEditText(publico.tipo or reglas.PUBLICOS[0])
        self.tipo.setMinimumWidth(240)
        self.tipo.lineEdit().setPlaceholderText("Elija de la lista o escriba otro")
        self.boton_quitar = QPushButton("Quitar")
        rotulo = texto("Tipo de público")
        rotulo.setWordWrap(False)
        arriba.addWidget(rotulo)
        arriba.addWidget(self.tipo)
        self._rotulo_cantidad = texto("Cantidad")
        self._rotulo_cantidad.setWordWrap(False)
        self.cantidad = Campo()          # sin detallar: es el mismo dato que «Sin dato de sexo»
        self.cantidad.setFixedWidth(110)
        self.cantidad.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.cantidad.setAccessibleName("Cantidad de este tipo de público")
        self.detallar = QPushButton("Detallar mujeres, hombres y extranjeros")
        arriba.addWidget(self._rotulo_cantidad)
        arriba.addWidget(self.cantidad)
        arriba.addWidget(self.detallar)
        arriba.addStretch()
        arriba.addWidget(self.boton_quitar)
        columna.addLayout(arriba)
        self.cuadro = QWidget()
        cuadro = QGridLayout(self.cuadro)
        cuadro.setContentsMargins(0, 0, 0, 0)
        cuadro.setHorizontalSpacing(12)
        cuadro.setVerticalSpacing(8)
        columna.addWidget(self.cuadro)
        for n, nombre in enumerate((*COLUMNAS, "Total"), 1):
            cuadro.addWidget(texto(nombre, "ayuda"), 0, n, Qt.AlignmentFlag.AlignHCenter)
        self.campos: dict[str, Campo] = {}
        self._sumas = []
        for fila, (nombre, claves) in enumerate(RENGLONES.items(), 1):
            rotulo = texto(nombre)
            rotulo.setWordWrap(False)
            cuadro.addWidget(rotulo, fila, 0)
            for n, clave in enumerate(claves, 1):
                if not clave:
                    continue
                self.campos[clave] = campo = Campo("" if getattr(publico, clave) is None else str(getattr(publico, clave)))
                campo.setAccessibleName(f"{nombre}, {COLUMNAS[n - 1].lower()}" if len(claves) == 2 and claves[1] else nombre)
                campo.setFixedWidth(110)
                campo.setAlignment(Qt.AlignmentFlag.AlignRight)
                cuadro.addWidget(campo, fila, n)
                campo.textChanged.connect(self._al_escribir)
            suma = texto("")
            self._sumas.append((suma, [c for c in claves if c]))
            cuadro.addWidget(suma, fila, 3, Qt.AlignmentFlag.AlignHCenter)
        self.total = texto("", "seccion")
        self.total.setWordWrap(False)
        cuadro.addWidget(self.total, 1, 4, 3, 1, Qt.AlignmentFlag.AlignCenter)
        cuadro.setColumnMinimumWidth(3, 70)
        cuadro.setColumnMinimumWidth(4, 170)
        cuadro.setColumnStretch(5, 1)
        self.tipo.editTextChanged.connect(lambda *_: self.cambio.emit())
        self.boton_quitar.clicked.connect(lambda: self.quitar.emit())
        self.cantidad.setText(self.campos["sin_dato"].text())
        self.cantidad.textEdited.connect(lambda escrito: self.campos["sin_dato"].setText(escrito))
        self.detallar.clicked.connect(self._al_detallar)
        self._abierto, self._hay_varios = any(getattr(publico, c) is not None for c in self.campos if c != "sin_dato"), False
        self._sumar()

    def segun_cuantos(self, hay_varios: bool) -> None:
        """Con un solo tipo de público basta la cantidad de la actividad; con varios, cada uno puede llevar la suya."""
        self._hay_varios = hay_varios
        if self._numero("sin_dato") is not None and not hay_varios:
            self._abierto = True         # tiene una cantidad propia, que no debe quedar oculta
        poner_visible(self.cuadro, self._abierto)
        poner_visible(self.detallar, not self._abierto)
        for pieza in (self._rotulo_cantidad, self.cantidad):
            poner_visible(pieza, hay_varios and not self._abierto)
        poner_visible(self.boton_quitar, hay_varios)

    def _al_detallar(self) -> None:
        self._abierto = True
        self.segun_cuantos(self._hay_varios)
        self.campos["mujeres"].setFocus()

    def _numero(self, clave: str) -> int | None:
        try:
            return leer_numero(self.campos[clave], "")
        except ValueError:
            return None         # se rechaza al guardar

    def _al_escribir(self, *_) -> None:
        self._sumar()
        self.cambio.emit()

    def _sumar(self) -> None:
        for suma, claves in self._sumas:
            cuantos = [n for n in map(self._numero, claves) if n is not None]
            suma.setText(str(sum(cuantos)) if cuantos else "")
        total = self.publico.total
        self.total.setText("" if not total else "1 persona" if total == 1 else f"{total} personas")

    @property
    def publico(self) -> Publico:
        return Publico(" ".join(self.tipo.currentText().split()), **{c: self._numero(c) for c in self.campos}, id=self._id)

    def revisar(self) -> str:
        """Lo que impide guardar, o vacío."""
        try:
            for clave, campo in self.campos.items():
                leer_numero(campo, "La cantidad de personas")
        except ValueError as error:
            return str(error)
        return "" if self.publico.tipo or not self.publico.total else "Escriba el tipo de público de las cantidades que anotó."


class PublicosEnPantalla(QWidget):
    """Un cuadro por tipo de público. Siempre hay uno a la vista, listo para escribir."""

    cambio = Signal()
    quitando = Signal()     # justo antes de quitar uno que tenía cantidades

    def __init__(self):
        super().__init__()
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(10)
        self._lugar = QVBoxLayout()
        self._lugar.setSpacing(10)
        columna.addLayout(self._lugar)
        self.agregar = QPushButton("Agregar otro tipo de público")
        self.agregar.setToolTip("Por ejemplo, para anotar aparte a los estudiantes y a los maestros")
        self.agregar.clicked.connect(self._al_agregar)
        columna.addWidget(self.agregar, alignment=Qt.AlignmentFlag.AlignLeft)
        self.cuadros: list[Cuadro] = []
        self.poner([])

    def poner(self, publicos: list[Publico]) -> None:
        for cuadro in self.cuadros:
            self._sacar(cuadro)
        self.cuadros = []
        for publico in publicos or [Publico("")]:
            self._agregar(publico)
        self._segun_cuantos()

    def valor(self) -> list[Publico]:
        """Lo escrito. Un cuadro sin tocar no cuenta."""
        return [p for p in (c.publico for c in self.cuadros) if p.total or p.tipo not in ("", reglas.PUBLICOS[0])]

    def revisar(self) -> str:
        return next(filter(None, (c.revisar() for c in self.cuadros)), "")

    def _agregar(self, publico: Publico) -> Cuadro:
        cuadro = Cuadro(publico)
        cuadro.cambio.connect(self.cambio)
        cuadro.quitar.connect(lambda: self._al_quitar(cuadro))
        self._lugar.addWidget(cuadro)
        self.cuadros.append(cuadro)
        return cuadro

    def _al_agregar(self) -> None:
        usados = {c.publico.tipo for c in self.cuadros}
        cuadro = self._agregar(Publico(next((t for t in reglas.PUBLICOS[1:] if t not in usados), "")))
        self._segun_cuantos()
        cuadro.tipo.setFocus()
        cuadro.tipo.lineEdit().selectAll()
        self.cambio.emit()

    def _al_quitar(self, cuadro: Cuadro) -> None:
        if cuadro.publico.total:
            self.quitando.emit()
        self.cuadros.remove(cuadro)
        self._sacar(cuadro)
        self._segun_cuantos()
        self.cambio.emit()

    def _sacar(self, cuadro: Cuadro) -> None:
        self._lugar.removeWidget(cuadro)
        cuadro.hide()
        cuadro.deleteLater()

    def _segun_cuantos(self) -> None:
        for cuadro in self.cuadros:
            cuadro.segun_cuantos(len(self.cuadros) > 1)

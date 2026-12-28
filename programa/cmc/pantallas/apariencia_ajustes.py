"""La parte de Ajustes donde se elige cómo se ve el sistema en este equipo."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QColorDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cmc.pantallas import apariencia, atajos, logotipo
from cmc.pantallas.controles import EnRenglones, Opciones, poner_visible
from cmc.pantallas.piezas import avisar, tarjeta, texto
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.temas import DEL_EQUIPO, DEL_WORD, EN_EL_WORD, GRUPOS, RESALTADOS, TEMAS, letra_sobre


class Colores(QWidget):
    """De qué color se resalta cada cosa. Mientras no se elija otro, es el del tema."""

    cambio = Signal()

    def __init__(self):
        super().__init__()
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        marco, interior = tarjeta()
        columna.addWidget(marco)
        interior.addWidget(texto("Colores para resaltar", "seccion"))
        interior.addWidget(texto("Elija con qué color se señala cada cosa en las listas y en los calendarios. La letra se aclara o se oscurece sola para que se lea, y "
                                 "lo que significa siempre está escrito. Es solo para este equipo.", "ayuda"))
        self.muestras: dict[str, QLabel] = {}
        self._quitar: dict[str, QPushButton] = {}
        cuadro = QGridLayout()
        cuadro.setHorizontalSpacing(14)
        cuadro.setColumnStretch(3, 1)
        for fila, (clave, nombre) in enumerate({**{c: r[0] for c, r in RESALTADOS.items()}, EN_EL_WORD: "Espacios por llenar del informe, en Word"}.items()):
            muestra = self.muestras[clave] = QLabel(nombre)
            muestra.setMinimumWidth(330)
            elegir, quitar = QPushButton("Elegir color…"), QPushButton("Usar el del tema", objectName="enlace")
            for boton in (elegir, quitar):
                boton.setAccessibleName(f"{boton.text()} {nombre}")
            self._quitar[clave] = quitar
            elegir.clicked.connect(lambda _=False, c=clave: self._al_elegir(c))
            quitar.clicked.connect(lambda _=False, c=clave: self.poner(c, None))
            for n, pieza in enumerate((muestra, elegir, quitar)):
                cuadro.addWidget(pieza, fila, n)
        interior.addLayout(cuadro)
        self.restablecer = QPushButton("Restablecer todos los colores")
        self.restablecer.clicked.connect(self._al_restablecer)
        interior.addWidget(self.restablecer, alignment=Qt.AlignmentFlag.AlignLeft)
        self.mostrar()

    def mostrar(self) -> None:
        propios = apariencia.colores()
        for clave, muestra in self.muestras.items():
            fondo = propios.get(clave) or (DEL_WORD if clave == EN_EL_WORD else ASPECTO.color(f"r_{clave}"))
            letra = letra_sobre(fondo) if clave == EN_EL_WORD else ASPECTO.color(f"l_{clave}")
            muestra.setStyleSheet(f"background: {fondo}; color: {letra}; border-radius: 6px; padding: 7px 12px;")
            self._quitar[clave].setVisible(clave in propios)
        self.restablecer.setEnabled(bool(propios))

    def _al_elegir(self, clave: str) -> None:
        actual = apariencia.colores().get(clave) or (DEL_WORD if clave == EN_EL_WORD else ASPECTO.color(f"r_{clave}"))
        elegido = QColorDialog.getColor(QColor(actual), self, "Elegir color")
        if elegido.isValid():
            self.poner(clave, elegido.name())

    def poner(self, clave: str, color: str | None) -> None:
        apariencia.elegir_color(clave, color)
        self.mostrar()
        self.cambio.emit()

    def _al_restablecer(self) -> None:
        for clave in list(apariencia.colores()):
            apariencia.elegir_color(clave, None)
        self.mostrar()
        self.cambio.emit()


class Apariencia(QWidget):
    """Tema, tamaño de letra y alto de los renglones. Cada cambio se ve de inmediato."""

    cambio = Signal()

    def __init__(self):
        super().__init__()
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        marco, interior = tarjeta()
        columna.addWidget(marco)
        interior.addWidget(texto("Apariencia", "seccion"))
        interior.addWidget(texto("Lo que elija aquí es solo para este equipo.", "ayuda"))
        self._grupo, self._claves = QButtonGroup(self), []
        self._poner_temas(interior, "Automático", [(DEL_EQUIPO, "Como el equipo", (TEMAS["claro"], TEMAS["oscuro"]))])
        for grupo in GRUPOS:
            self._poner_temas(interior, grupo, [(clave, t.nombre, (t,)) for clave, t in TEMAS.items() if t.grupo == grupo])
        self._grupo.button(self._claves.index(apariencia.elegido("tema"))).setChecked(True)
        self._grupo.idToggled.connect(lambda n, puesto: puesto and self._elegir("tema", self._claves[n]))
        self.letra = Opciones([("Normal", "normal"), ("Grande", "grande"), ("Muy grande", "muy grande")])
        self.renglones = Opciones([("Compactos", "compactos"), ("Normales", "normales"), ("Amplios", "amplios")])
        for que, nombre, opciones in (("letra", "Tamaño de la letra", self.letra), ("renglones", "Renglones de las tablas", self.renglones)):
            opciones.poner(apariencia.elegido(que))
            opciones.cambio.connect(lambda q=que, o=opciones: self._elegir(q, o.valor()))
            interior.addWidget(texto(nombre, "ayuda"))
            interior.addWidget(opciones)

    def _poner_temas(self, interior, titulo: str, temas: list) -> None:
        interior.addWidget(texto(titulo, "ayuda"))
        renglon = EnRenglones()
        for clave, nombre, muestra in temas:
            boton = QPushButton(nombre, objectName="muestra", checkable=True)
            boton.setIcon(QIcon(_muestra(muestra)))
            boton.setIconSize(QSize(46, 30))
            self._grupo.addButton(boton, len(self._claves))
            self._claves.append(clave)
            renglon.addWidget(boton)
        interior.addLayout(renglon)

    def elegir_tema(self, clave: str) -> None:
        self._grupo.button(self._claves.index(clave)).setChecked(True)

    def _elegir(self, que: str, valor: str) -> None:
        apariencia.elegir(que, valor)
        self.cambio.emit()


def _muestra(temas) -> QPixmap:
    """Una pantalla en pequeño con los colores del tema. Con dos, mitad y mitad."""
    mapa = QPixmap(138, 90)
    mapa.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(mapa)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setPen(Qt.PenStyle.NoPen)
    for n, tema in enumerate(temas):
        c = lambda nombre, tema=tema: QColor(tema.colores[nombre])  # noqa: E731
        pintor.setClipRect(QRectF(n * 138 / len(temas), 0, 138 / len(temas), 90))
        for color, x, y, ancho, alto in (("fondo", 0, 0, 138, 90), ("menu", 0, 0, 36, 90), ("menu_elegido", 6, 14, 24, 12),
                                         ("papel", 46, 12, 82, 40), ("tinta", 54, 20, 48, 6), ("suave", 54, 33, 62, 5), ("accion", 46, 62, 46, 16)):
            pintor.setBrush(c(color))
            pintor.drawRoundedRect(QRectF(x, y, ancho, alto), 4 if x else 0, 4 if x else 0)
    pintor.end()
    return mapa


class Logotipo(QWidget):
    cambio = Signal()

    def __init__(self, base):
        super().__init__()
        self._base = base
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        marco, interior = tarjeta()
        columna.addWidget(marco)
        interior.addWidget(texto("Logotipo", "seccion"))
        interior.addWidget(texto("La imagen que se ve en el menú y en Inicio. No cambia las planillas ni los informes. "
                                 "Si usa una propia, se recomienda con fondo transparente.", "ayuda"))
        self.opciones = Opciones([*((nombre, clave) for clave, nombre in logotipo.OPCIONES.items()), ("Una imagen propia", "propia")], en_lista=True)
        interior.addWidget(self.opciones)
        fila = QHBoxLayout()
        self._imagen = QLabel()
        self._elegir = QPushButton("Seleccionar imagen…")
        self._elegir.clicked.connect(self._al_elegir)
        for pieza in (self._imagen, self._elegir):
            fila.addWidget(pieza)
        fila.addStretch()
        interior.addLayout(fila)
        self.mostrar()
        self.opciones.cambio.connect(self._al_cambiar)

    def mostrar(self) -> None:
        imagen, cual = logotipo.leer(self._base), logotipo.elegido(self._base)
        self.opciones.blockSignals(True)
        self.opciones.poner(cual if cual in logotipo.OPCIONES else "propia")
        self.opciones.blockSignals(False)
        poner_visible(self._imagen, imagen is not None)
        poner_visible(self._elegir, cual not in logotipo.OPCIONES)
        if imagen:
            self._imagen.setPixmap(imagen.scaled(160, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def _al_cambiar(self) -> None:
        cual = self.opciones.valor()
        if cual == "propia":
            cual = logotipo.propia(self._base)
            if not cual:  # todavía no hay una, o su archivo ya no está
                self._al_elegir()
                return
        logotipo.poner(self._base, cual)
        self.mostrar()
        self.cambio.emit()

    def _al_elegir(self) -> None:
        elegida, _ = QFileDialog.getOpenFileName(self, "Elegir el logotipo", "", "Imágenes (*.png *.jpg *.jpeg *.bmp)")
        if elegida:
            self.poner(Path(elegida))
        else:
            self.mostrar()  # se canceló: queda marcada la que estaba

    def poner(self, archivo: Path) -> None:
        if not logotipo.elegir(self._base, archivo):
            avisar(self, "Logotipo", "Ese archivo no es una imagen que el sistema pueda abrir.", "Elija una imagen PNG o JPG.")
            self.mostrar()
            return
        self.mostrar()
        self.cambio.emit()


def tarjeta_de_atajos() -> QWidget:
    marco, interior = tarjeta()
    interior.addWidget(texto("Atajos del teclado", "seccion"))
    interior.addWidget(texto("\n".join(f"{atajos.teclas(clave)}:  {que}" for clave, (_, que) in atajos.ATAJOS.items())))
    return marco

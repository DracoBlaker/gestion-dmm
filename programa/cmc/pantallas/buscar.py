"""Ventana del buscador general. Se abre desde el menú o con Ctrl+B, en cualquier pantalla."""

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QVBoxLayout

from cmc import rutas
from cmc.datos import programas
from cmc.datos.buscar import Hallazgo, buscar
from cmc.pantallas.escritura import Campo
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.iconos import dibujo
from cmc.pantallas.piezas import abrir, avisar, texto
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.reglas.personas import sin_tildes

TITULOS = {"pantalla": ("Pantallas", "abrir"), "persona": ("Personas", "personas"), "grupo": ("Grupos", "grupos"),
           "actividad": ("Actividades", "actividades"), "documento": ("Documentos", "informe")}
COMUNES = ("Inicio", "Personas", "Actividades", "Respaldos", "Ajustes")


class DialogoBuscar(QDialog):
    """Al aceptar, «elegido» dice qué abrir: clase, identificador y programa. Los documentos se abren aquí mismo."""

    def __init__(self, padre, base):
        super().__init__(padre)
        self.setWindowTitle("Buscar en todo el sistema")
        self.resize(680, 560)
        self._base, self.elegido = base, ("", "", "")
        columna = QVBoxLayout(self)
        self.campo = Campo(placeholderText="Nombre de una persona, un grupo, una actividad, un documento o una pantalla")
        self.campo.setClearButtonEnabled(True)
        columna.addWidget(self.campo)
        self._dicho = texto("", "ayuda")
        columna.addWidget(self._dicho)
        self.lista = QListWidget(objectName="hallazgos")
        self.lista.setWordWrap(True)
        columna.addWidget(self.lista, 1)
        self._reloj = QTimer(self, singleShot=True, interval=180)
        self._reloj.timeout.connect(self.mostrar)
        self.campo.textChanged.connect(lambda: self._reloj.start())
        self.campo.returnPressed.connect(self._al_elegir)
        self.campo.installEventFilter(self)
        self.lista.itemClicked.connect(lambda _: self._al_elegir())
        self.lista.itemActivated.connect(lambda _: self._al_elegir())
        self.mostrar()

    def eventFilter(self, _campo, evento) -> bool:
        """Con las flechas se recorre la lista sin dejar de escribir."""
        if evento.type() == QEvent.Type.KeyPress and evento.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            paso, fila = 1 if evento.key() == Qt.Key.Key_Down else -1, self.lista.currentRow()
            while 0 <= (fila := fila + paso) < self.lista.count():
                if self.lista.item(fila).data(Qt.ItemDataRole.UserRole):
                    self.lista.setCurrentRow(fila)
                    break
            return True
        return False

    def _pantallas(self, escrito: str) -> list[Hallazgo]:
        todas = [Hallazgo("pantalla", c, "", c) for c in COMUNES] + [Hallazgo("pantalla", "Proyectos", "", "Programas")] + [
            Hallazgo("pantalla", HERRAMIENTAS[c].nombre, p.nombre, c, p.id) for p in programas.de_este_equipo(self._base) for c in p.paginas]
        palabras = sin_tildes(escrito).split()
        return [h for h in todas if palabras and all(p in sin_tildes(f"{h.nombre} {h.detalle}") for p in palabras)][:6]

    def mostrar(self) -> None:
        self._reloj.stop()
        escrito = self.campo.text().strip()
        halladas = self._pantallas(escrito) + (buscar(self._base, escrito) if len(escrito) > 1 else [])
        self.lista.clear()
        anterior = ""
        for h in halladas:
            if h.clase != anterior:
                anterior = h.clase
                titulo = QListWidgetItem(TITULOS[h.clase][0])
                titulo.setFlags(Qt.ItemFlag.NoItemFlags)
                titulo.setForeground(QColor(ASPECTO.color("suave")))
                self.lista.addItem(titulo)
            uno = QListWidgetItem(QIcon(dibujo(TITULOS[h.clase][1], ASPECTO.color("suave"), ASPECTO.medida(18))),
                                  h.nombre + (f"\n{h.detalle}" if h.detalle else ""))
            uno.setData(Qt.ItemDataRole.UserRole, h)
            self.lista.addItem(uno)
        if halladas:
            self.lista.setCurrentRow(1)
        self._dicho.setText("Escriba al menos dos letras. Con las flechas se recorre la lista y con Enter se abre." if len(escrito) < 2
                            else "" if halladas else "No se encontró nada con eso. Pruebe con menos letras.")

    def _al_elegir(self) -> None:
        if self._reloj.isActive():
            self.mostrar()
        actual = self.lista.currentItem()
        h = actual.data(Qt.ItemDataRole.UserRole) if actual else None
        if not h:
            return
        if h.clase == "documento":
            archivo = rutas.carpeta_de_datos() / h.que
            if archivo.is_file():
                abrir(archivo)
            else:
                avisar(self, "No se encuentra el documento", f"«{h.nombre}» ya no está en la carpeta del sistema.",
                       "Se puede crear otra vez desde su pantalla.")
                return
        self.elegido = (h.clase, h.que, h.programa_id)
        self.accept()

"""Pregunta quién usa el sistema. No lleva contraseña: solo sirve para el historial."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QVBoxLayout

from cmc.datos import responsables
from cmc.pantallas.controles import tabla, llenar, elegidas
from cmc.pantallas.escritura import Campo
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.piezas import confirmar, texto
from cmc.tareas import sesion
from cmc.tareas.ortografia import NOMBRES, corrector


class DialogoQuien(QDialog):
    """Los nombres guardados aparecen en una lista; escribir uno nuevo es aparte."""

    def __init__(self, base, padre):
        super().__init__(padre)
        self.setWindowTitle("Identificación de la persona que usa el sistema")
        self.setMinimumWidth(480)
        self._base = base
        corrector(base)
        self._nombres = responsables.todos(base)
        columna = QVBoxLayout(self)
        columna.setSpacing(12)
        self.lista = tabla(["Nombres guardados"])
        if self._nombres:
            columna.addWidget(texto("Seleccione su nombre", "seccion"))
            llenar(self.lista, ((nombre,) for _, nombre in self._nombres))
            self.lista.horizontalHeader().hide()
            self.lista.setFixedHeight(ASPECTO.alto_de_renglon * min(len(self._nombres), 7) + 4)
            # Ninguno sale elegido: así nadie entra con el nombre de otra persona sin querer.
            self.lista.clearSelection()
            self.lista.setCurrentCell(-1, -1)
            self.lista.cellDoubleClicked.connect(self.entrar)
            columna.addWidget(self.lista)
            entrar = QPushButton("Entrar", objectName="principal", default=True, enabled=False)
            entrar.clicked.connect(self.entrar)
            self.lista.itemSelectionChanged.connect(lambda: entrar.setEnabled(bool(elegidas(self.lista))))
            columna.addWidget(entrar, alignment=Qt.AlignmentFlag.AlignLeft)
            columna.addSpacing(8)
            columna.addWidget(texto("Si su nombre no está en la lista, escríbalo", "seccion"))
        else:
            columna.addWidget(texto("Escriba su nombre", "seccion"))
            columna.addWidget(texto("Se usa para indicar en el historial quién hizo cada cambio. No necesita contraseña y queda guardado para la "
                "próxima vez.", "ayuda"))
        fila = QHBoxLayout()
        self.nuevo = Campo(placeholderText="Nombre y apellido", revisa=NOMBRES)
        agregar = QPushButton("Agregar y entrar" if self._nombres else "Entrar",
                              objectName="" if self._nombres else "principal", autoDefault=not self._nombres)
        agregar.clicked.connect(self.agregar)
        self.nuevo.returnPressed.connect(self.agregar)
        fila.addWidget(self.nuevo, 1)
        fila.addWidget(agregar)
        columna.addLayout(fila)
        self.error = texto("Escriba al menos un nombre y un apellido.", "error")
        self.error.hide()
        columna.addWidget(self.error)
        (self.lista if self._nombres else self.nuevo).setFocus()

    def entrar(self, *_) -> None:
        filas = elegidas(self.lista)
        if filas and not self.nuevo.hasFocus():
            self._usar(self._nombres[filas[0]][0])

    def agregar(self) -> None:
        nombre = " ".join(self.nuevo.text().split())
        if len(nombre.split()) < 2:
            self.error.show()
            return
        parecido = responsables.parecido(self._base, nombre)
        if parecido and parecido[1] != nombre and confirmar(
                self, "Ya hay un nombre parecido", f"¿Usted es {parecido[1]}?", f"Sí, soy {parecido[1]}",
                f"Usted escribió «{nombre}». Si es otra persona, elija «No, agregar».", otra="No, agregar"):
            self._usar(parecido[0])
            return
        self._usar(responsables.agregar(self._base, nombre))

    def _usar(self, responsable_id: str) -> None:
        sesion.poner_responsable(self._base, responsable_id)
        self.accept()


def elegir_responsable(base, padre) -> bool:
    """Pregunta siempre, aunque solo haya un nombre. Devuelve False si se cerró sin elegir."""
    return bool(DialogoQuien(base, padre).exec())

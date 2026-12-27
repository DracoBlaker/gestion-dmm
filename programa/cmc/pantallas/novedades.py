"""La ventana de novedades. Aparece una sola vez, la primera que se abre una versión nueva.

En cada versión se cambian NOVEDADES y VERSION, de «cmc/__init__.py». Aquí va lo que ahora se puede hacer, no la lista de cambios.
"""

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from cmc import NOMBRE, VERSION
from cmc.datos import consultas
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.iconos import dibujo
from cmc.pantallas.piezas import ConAltoJusto, texto

CLAVE = "novedades"
# Ícono, título y una frase.
NOVEDADES = (
    ("traer", "Importe personas y años anteriores", "Traiga un Excel, péguelo o escriba en la tabla. Compara con las fichas que ya existen y todo se corrige ahí mismo."),
    ("personas", "Registre la trayectoria", "Una persona puede traer varios años, cursos y actividades. Si el proyecto o la actividad no existe, se crea ahí mismo."),
    ("actividades", "Actividades en el orden en que se piensan", "Primero, si ya se hizo o se planifica. La pantalla pide solo lo que corresponde y señala en rojo todo lo que falta."),
    ("deshacer", "Deshacer y rehacer", "Ctrl+Z y Ctrl+Y, también con lo que ya se guardó. Los botones laterales del ratón regresan y avanzan de pantalla."),
    ("informe", "Un informe para cada proyecto", "El nombre, los objetivos y los demás datos del proyecto se escriben una vez y salen en el informe de cada mes."),
    ("vista", "Su logotipo y temas oscuros mejores", "El sistema recuerda el logotipo que agregue. En los temas oscuros cada parte se distingue por su color."),
)


def por_mostrar(base) -> bool:
    """Si este equipo ya usaba el sistema con otra versión. Instalar dos veces la misma no la muestra otra vez."""
    ya_se_usaba = bool(consultas.leer_configuracion(base, "novedades") or base.fila("SELECT 1 FROM responsable"))
    return ya_se_usaba and consultas.leer_configuracion(base, CLAVE) != VERSION


def anotar_vistas(base) -> None:
    if consultas.leer_configuracion(base, CLAVE) != VERSION:
        consultas.guardar_configuracion(base, CLAVE, VERSION)


def mostrar(padre) -> None:
    DialogoNovedades(padre).exec()


class DialogoNovedades(ConAltoJusto, QDialog):
    def __init__(self, padre):
        super().__init__(padre)
        self.setWindowTitle("Novedades")
        self.setProperty("conTitulo", True)
        self.setMinimumWidth(620)
        columna = QVBoxLayout(self)
        columna.setContentsMargins(26, 22, 26, 20)
        columna.setSpacing(14)
        columna.addWidget(texto(f"Lo nuevo en {NOMBRE} {VERSION}", "titulo"))
        for icono, titulo, frase in NOVEDADES:
            fila = QHBoxLayout()
            fila.setSpacing(16)
            imagen = QLabel()
            imagen.setPixmap(dibujo(icono, ASPECTO.color("accion"), ASPECTO.medida(26)))
            fila.addWidget(imagen)
            escrito = QVBoxLayout()
            escrito.setSpacing(1)
            escrito.addWidget(texto(titulo, "seccion"))
            escrito.addWidget(texto(frase, "ayuda"))
            fila.addLayout(escrito, 1)
            columna.addLayout(fila)
        columna.addWidget(texto("Puede volver a ver esto en «Ajustes».", "ayuda"))
        cerrar = QPushButton("Empezar", objectName="principal", default=True)
        cerrar.clicked.connect(self.accept)
        abajo = QHBoxLayout()
        abajo.addStretch()
        abajo.addWidget(cerrar)
        columna.addLayout(abajo)

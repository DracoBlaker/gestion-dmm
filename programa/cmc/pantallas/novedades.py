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
    ("inicio", "Todo el mes, con un botón", "El botón azul de Inicio lleva a cada dato que falta y después crea las planillas y el informe."),
    ("planilla", "Imprima planillas de inscripción", "De una o de varias personas a la vez, desde «Personas», «Grupos» o la ficha. Lo que falte queda en blanco."),
    ("unir", "Una sola ficha por persona", "El sistema avisa si hay fichas parecidas y permite unir varias a la vez, o dejarlo para después."),
    ("traer", "Registre desde un Excel", "Trae una lista de personas, las inscribe y reconoce a las que ya estaban. También trae los registros de años anteriores."),
    ("paralelo", "Dos o tres pantallas a la vez", "Abra «Documentos» junto a un grupo o una actividad, y copie los nombres viendo la hoja."),
    ("respaldos", "Programe sus respaldos", "Copias automáticas en una carpeta y avisos para la memoria USB o la nube personal."),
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

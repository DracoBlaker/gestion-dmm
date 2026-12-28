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
    ("oficina", "Cada oficina con lo suyo", "Indique a qué oficina pertenece cada proyecto. La Dirección puede ver juntos los informes mensuales de todas."),
    ("agregar", "Una sola ventana para crear", "Elija si es una jornada, un taller, una reunión o un proyecto. El sistema muestra solo lo que suele hacer falta."),
    ("documentos", "Documentos clasificados y enlazados", "Un mismo archivo sirve para varias actividades, proyectos y personas sin guardarlo dos veces. Cada uno tiene su historial."),
    ("etiqueta", "Etiquetas", "Ponga etiquetas a personas, actividades, proyectos y documentos, y úselas para filtrar las listas."),
    ("personas", "Fichas a la medida", "La sencilla muestra lo principal y lo que ya tiene información. Lo demás se agrega con un botón, según haga falta."),
    ("respaldos", "Respaldos programados desde el inicio", "El sistema respalda cada cuatro horas y recuerda guardar copias fuera del equipo."),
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

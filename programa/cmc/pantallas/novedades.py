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
    ("calendario", "Planifique el mes en un calendario", "En «Resumen» y en «Actividades» puede programar actividades, proyectos u otros para más adelante. Cuando pase la fecha, el sistema le pide confirmarlos."),
    ("inicio", "Complete lo que falta, uno por uno", "Desde «Inicio» o «Preparar el mes», el sistema lleva directamente a cada dato pendiente."),
    ("foto", "Vea lo que tiene cada actividad", "Al seleccionarla aparecen sus datos, fotos y planillas, sin abrirla."),
    ("informe", "Un informe con todo lo de la actividad", "Lleva todas sus fotos y sus planillas firmadas, y permite escribir el puesto debajo de cada firma."),
    ("telefono", "Teléfonos en una tabla", "Se exportan a Excel con vista previa, de cualquier país, y con un código que dice después de quiénes eran."),
    ("exportar", "Todo lo que se exporta, en un solo botón", "Listas en Excel o PDF, teléfonos y contactos. Quedan en Documentos, en «Gestión DMM», carpeta «Exportados»."),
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

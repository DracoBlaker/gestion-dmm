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
    ("ajustes", "Elija cómo se ve", "En «Ajustes» hay doce temas de color, tres tamaños de letra y tres altos de renglón. De entrada sigue el tema de Windows."),
    ("inicio", "El mes, de un vistazo", "Inicio muestra lo que falta en cada proyecto. «Preparar el mes» crea las planillas y el informe en un solo paso."),
    ("fijar", "Más espacio para trabajar", "El menú se encoge a sus dibujos. Los nombres aparecen al poner el ratón encima."),
    ("buscar", "Busque desde cualquier pantalla", "Con Ctrl+B encuentra personas, grupos, actividades y documentos."),
    ("foto", "Actividades con su foto", "La lista se puede ver como tarjetas, y se filtra por mes, lugar o público."),
    ("telefono", "Teléfonos y listas", "Copie los teléfonos de las personas marcadas, o lleve cualquier lista a Excel."),
    ("limpiar", "Con menos temor a equivocarse", "El aviso verde permite deshacer, y lo que se escribía en una actividad vuelve después de un apagón."),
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

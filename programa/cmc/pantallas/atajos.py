"""Atajos del teclado. Cada botón muestra el suyo al poner el ratón encima; la lista completa está en Ajustes."""

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QPushButton, QWidget

# Clave: teclas (la primera es la que se muestra) y qué hace. Son las que usan Word y Excel en español.
ATAJOS = {
    "guardar": (("Ctrl+G", "Ctrl+S"), "Guardar la ficha, la actividad o lo escrito en el informe"),
    "crear": (("Ctrl+N",), "Crear o registrar, según la pantalla"),
    "buscar": (("Ctrl+B", "Ctrl+K"), "Buscar en todo el sistema"),
    "filtrar": (("Ctrl+F",), "Escribir en el buscador de la pantalla"),
    "imprimir": (("Ctrl+P",), "Imprimir la lista o el documento elegido"),
    "deshacer": (("Ctrl+Z",), "Deshacer lo último que se guardó. En un texto, deshace lo escrito"),
    "rehacer": (("Ctrl+Y", "Ctrl+Shift+Z"), "Rehacer lo que se deshizo"),
    "atras": (("Ctrl+[",), "Regresar a la pantalla anterior, igual que el botón «atrás» del ratón"),
    "adelante": (("Ctrl+]",), "Ir a la pantalla siguiente, igual que el botón «adelante» del ratón"),
    "anterior": (("Alt+Left",), "Ficha anterior"),
    "siguiente": (("Alt+Right",), "Ficha siguiente"),
    "menu": (("Ctrl+M",), "Abrir o cerrar el menú"),
}
_POR_PALABRA = {"Guardar": "guardar", "Imprimir": "imprimir"}


def teclas(clave: str) -> str:
    return ATAJOS[clave][0][0].replace("Left", "←").replace("Right", "→")


def rotular(pieza: QWidget) -> None:
    """Anota en cada botón cuál es su atajo y lo escribe en su explicación."""
    for boton in pieza.findChildren(QPushButton):
        clave = boton.property("atajo") or _POR_PALABRA.get(boton.text().split(" ", 1)[0].rstrip("…"))
        if clave and teclas(clave) not in boton.toolTip():
            boton.setProperty("atajo", clave)
            boton.setToolTip(" ".join(filter(None, (boton.toolTip(), f"({teclas(clave)})"))))


def poner_atajos(ventana, hacer) -> None:
    """«hacer» recibe la clave del atajo que se presionó."""
    for clave, (combinaciones, _) in ATAJOS.items():
        for combinacion in combinaciones:
            QShortcut(QKeySequence(combinacion), ventana, lambda c=clave: hacer(c))


def presionar(pagina: QWidget, clave: str) -> bool:
    """Usa el botón de esa pantalla que tiene ese atajo, si está a la vista y se puede usar."""
    for boton in pagina.findChildren(QPushButton):
        if boton.property("atajo") == clave and boton.isVisible() and boton.isEnabled():
            boton.click()
            return True
    return False

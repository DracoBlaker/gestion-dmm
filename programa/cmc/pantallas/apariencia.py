"""Aplica a todo el sistema el tema, el tamaño de letra y el alto de los renglones que se eligen en Ajustes."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas import iconos, marco, temas
from cmc.pantallas.controles import reajustar_tablas
from cmc.pantallas.estilo import ASPECTO, LETRAS, RENGLONES

DE_SIEMPRE = {"tema": temas.DEL_EQUIPO, "letra": "normal", "renglones": "normales"}


def elegido(que: str) -> str:
    """«que» es «tema», «letra» o «renglones»."""
    return PREFERENCIAS.leer(que, DE_SIEMPRE[que])


def elegir(que: str, valor: str) -> None:
    PREFERENCIAS.guardar(que, valor)
    aplicar()


def colores() -> dict[str, str]:
    """Los que se eligieron para lo resaltado. Los demás son los del tema."""
    return PREFERENCIAS.leer("colores", {})


def elegir_color(clave: str, color: str | None) -> None:
    """Sin color, regresa al del tema."""
    PREFERENCIAS.guardar("colores", {c: v for c, v in (colores() | {clave: color}).items() if v})
    aplicar()


def aplicar() -> None:
    app = QApplication.instance()
    tema, letra, renglones = (elegido(que) for que in DE_SIEMPRE)
    avisos = app.styleHints()
    # Así Windows pinta también del mismo modo la barra de título y las ventanas para elegir archivos.
    if tema in temas.TEMAS:
        avisos.setColorScheme(Qt.ColorScheme.Dark if temas.TEMAS[tema].oscuro else Qt.ColorScheme.Light)
    else:
        avisos.unsetColorScheme()
    ASPECTO.tema = temas.cual(tema, avisos.colorScheme() == Qt.ColorScheme.Dark)
    ASPECTO.letra = letra if letra in LETRAS else "normal"
    ASPECTO.renglones = renglones if renglones in RENGLONES else "normales"
    ASPECTO.propios = {clave: color for clave, color in colores().items() if clave in temas.RESALTADOS}
    puesto = (ASPECTO.tema, ASPECTO.letra, ASPECTO.renglones, *sorted(ASPECTO.propios.items()))
    if app.property("aspecto") == puesto:
        return  # volver a pintar todas las ventanas toma tiempo
    app.setProperty("aspecto", puesto)
    _poner_paleta(app)
    app.setStyleSheet(ASPECTO.estilo())
    iconos.repintar()
    marco.repintar()
    reajustar_tablas()


def _poner_paleta(app) -> None:
    """Los colores de lo que no pasa por la hoja de estilo, como los enlaces y los ejemplos dentro de un campo vacío."""
    paleta, color = app.palette(), lambda nombre: QColor(ASPECTO.color(nombre))
    clase = QPalette.ColorRole
    for lugar, nombre in ((clase.Link, "accion"), (clase.LinkVisited, "accion"), (clase.PlaceholderText, "suave"), (clase.Text, "tinta"),
                          (clase.WindowText, "tinta"), (clase.ButtonText, "tinta"), (clase.Base, "papel"), (clase.Window, "fondo"),
                          (clase.Button, "papel"), (clase.Highlight, "elegido"), (clase.HighlightedText, "tinta"),
                          (clase.AlternateBase, "renglon"), (clase.ToolTipBase, "papel"), (clase.ToolTipText, "tinta")):
        paleta.setColor(lugar, color(nombre))
    app.setPalette(paleta)


def seguir_al_equipo() -> None:
    """Si Windows cambia de claro a oscuro con el sistema abierto, el tema «Como el equipo» cambia también."""
    QApplication.instance().styleHints().colorSchemeChanged.connect(
        lambda _: aplicar() if elegido("tema") not in temas.TEMAS else None)

"""El aspecto de toda la aplicación, en un solo lugar: colores, tamaño de letra y alto de los renglones.

Reglas que se siguen (las fuentes están en el documento de diseño):
  - El color de acción es solo para lo que se puede tocar y para lo principal, uno por zona.
  - El rojo es solo para lo que quita algo, y siempre acompaña a una palabra.
  - El texto contrasta al menos 4.5 a 1 con su fondo; los bordes de los campos, 3 a 1.
  - Todo lo que se toca mide al menos 36 puntos de alto.

Los nombres con @ son los colores del tema elegido; están en «temas.py».
"""

import re
from pathlib import Path

from cmc.pantallas import temas

AQUI = Path(__file__).parent
LETRAS = {"normal": 1.0, "grande": 1.15, "muy grande": 1.3}
RENGLONES = {"compactos": 26, "normales": 34, "amplios": 44}

_ESTILO = """
QWidget { font-family: "Segoe UI", "Carlito", sans-serif; font-size: 14px; color: @tinta; }
QMainWindow, QStackedWidget, QScrollArea, #pagina, #interior, #arriba { background: @fondo; }
QScrollArea { border: none; }

#menu, #menu QScrollArea, #menuInterior { background: @menu; }
#menu QLabel { color: @menu_titulo; }
#menu #orilla { background: @menu_linea; }
#marca { font-size: 19px; font-weight: 600; }
/* Los separadores no se tocan: van en letra pequeña, sobre una línea y sin el alto de un botón. */
#menu #grupo { color: @menu_rotulo; font-size: 11px; font-weight: 600; letter-spacing: 1px; padding: 6px 2px 0 2px; border-top: 1px solid @menu_linea; }
#menu QPushButton {
    color: @menu_texto; background: transparent; border: 1px solid transparent; border-radius: 6px;
    text-align: left; padding: 4px 8px; min-height: 20px;
}
#menu #programa { font-weight: 600; color: @menu_titulo; }
#menu #quien, #menu #ayudaMenu { font-size: 12px; }
#menu #ayudaMenu { color: @menu_rotulo; padding-left: 9px; }
#menu QPushButton:hover { background: @menu_sobre; }
#menu QPushButton:checked { background: @menu_elegido; color: @menu_elegido_texto; font-weight: 600; }
#menu QPushButton:focus { border: 1px solid @menu_rotulo; }

#aviso { background: @aviso; border: 1px solid @aviso_borde; border-radius: 6px; padding: 8px 12px; }
#franja { background: @cabecera; border-bottom: 1px solid @linea; border-top: 3px solid @linea; }
#franja[activo="true"] { background: @elegido; border-top: 3px solid @accion; }
#franja #redondo { border: none; background: transparent; padding: 5px; }
#franja #redondo:hover { background: @linea; border-radius: 6px; }
#tituloDePanel { font-weight: 600; }
#avisoDePanel { color: @aviso_tinta; }
#recorrido { background: @suave_fondo; border-bottom: 2px solid @accion; }
#avisoGeneral { background: @aviso; border-bottom: 1px solid @aviso_borde; padding: 8px 24px; }
#hecho { background: @verde; border-radius: 8px; }
#error { color: @rojo; font-weight: 600; }
#titulo { font-size: 24px; font-weight: 600; }
#tituloDeVentana { font-size: 21px; font-weight: 600; padding-bottom: 4px; }
#subtitulo { color: @suave; }
/* Más clara arriba: en los temas oscuros da profundidad y en los claros es blanca por igual. */
#tarjeta { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @papel_alto, stop:1 @papel); border: 1px solid @linea; border-radius: 8px; }
#tarjeta[tono="uno"] { background: @tono_uno; }
#tarjeta[tono="dos"] { background: @tono_dos; }
#tarjeta[tono="tres"] { background: @tono_tres; }
#cuadro { background: @suave_fondo; border: 1px solid @linea; border-radius: 8px; }
#destacado { background: @suave_fondo; border: 2px solid @accion; border-radius: 8px; }
#explicacion { background: @suave_fondo; border: 1px solid @accion_linea; border-radius: 8px; }
#interrogante {
    border-radius: 12px; padding: 0; min-height: 0; font-size: 13px; font-weight: 600; color: @accion; border-color: @accion_linea;
}
#globo { background: @papel; border: 1px solid @borde; border-radius: 8px; }
#cifra { font-size: 28px; font-weight: 600; color: @fuerte; }
#seccion { font-size: 16px; font-weight: 600; }
#opcional { padding: 4px 12px; border-radius: 12px; }
#opcional:checked { background: @elegido; color: @fuerte; border-color: @accion; }
#tarjetita { background: @papel; border: 1px solid @borde; border-radius: 10px; text-align: left; padding: 0; min-height: 76px; }
#tarjetita:hover { border-color: @accion; }
#tarjetita:checked { background: @elegido; border: 2px solid @accion; }
#nombreDeOpcion { font-weight: 600; }
#etiqueta { border-radius: 11px; padding: 3px 11px; font-size: 13px; background: @cabecera; color: @suave; }
#etiqueta[tono="verde"] { background: @r_completa; color: @l_completa; }
#etiqueta[tono="aviso_tinta"] { background: @r_aviso; color: @l_aviso; }
#etiqueta[tono="rojo"] { background: @r_no; color: @l_no; }
#etiqueta[tono="plan"], #evento[tono="plan"] { background: @r_planificada; color: @l_planificada; }
#ayuda { color: @suave; font-size: 13px; }
#recordatorio { color: @fuerte; font-size: 13px; }
#zona { background: @papel; border: 2px dashed @borde; border-radius: 8px; color: @suave; padding: 12px; }
#zona[encima="true"] { background: @elegido; border-color: @accion; color: @tinta; }
#faltante { background: @r_aviso; color: @l_aviso; border: 1px solid @aviso_borde; border-radius: 6px; }
#distinto { background: @r_aviso; color: @l_aviso; border-radius: 6px; }

QPushButton {
    background: @boton; border: 1px solid @borde; border-radius: 6px; padding: 8px 16px; min-height: 18px;
}
QPushButton:hover { background: @sobre; border-color: @accion; }
QPushButton:pressed { background: @elegido; }
QPushButton:focus { border: 2px solid @accion; padding: 7px 15px; }
QPushButton:disabled { color: @apagado; background: @apagado_fondo; border-color: @linea; }
#principal { background: @accion; color: @sobre_accion; border-color: @accion; font-weight: 600; }
#principal:hover { background: @accion_sobre; }
#principal:pressed { background: @accion_sobre; }
#principal:focus { border: 2px solid @fuerte; }
#principal:disabled { background: @apagado_fondo; border-color: @linea; color: @apagado; }
#peligro { color: @rojo; border-color: @rojo; }
#peligro:hover { background: @rojo_claro; border-color: @rojo; }
#peligro:focus { border: 2px solid @rojo; }
#peligro:disabled { color: @apagado; border-color: @linea; }

/* Filtros: el botón, la ✕ que lo quita y la acción de quitarlos todos. */
#filtro { border-radius: 16px; padding: 6px 12px; }
#filtro:focus { padding: 5px 11px; }
#filtro[enUso="true"] {
    background: @elegido; border-color: @accion; font-weight: 600;
    border-top-right-radius: 0; border-bottom-right-radius: 0;
}
#quitarFiltro {
    background: @elegido; border-color: @accion; border-left: none; padding: 6px 11px; color: @fuerte;
    border-top-left-radius: 0; border-bottom-left-radius: 0; border-top-right-radius: 16px; border-bottom-right-radius: 16px;
}
#quitarFiltro:hover, #filtro[enUso="true"]:hover { background: @elegido_sobre; }
#abreFiltros { border: 1px solid @accion; color: @accion; font-weight: 600; padding: 7px 14px; }
#abreFiltros:checked { background: @elegido; }
#panelDeFiltros, #barraDeVista { background: @suave_fondo; border: 1px solid @accion_linea; border-radius: 8px; }
#enlace { border: none; background: transparent; color: @accion; padding: 7px 6px; }
#enlace:hover { text-decoration: underline; }
QMenu { background: @papel; border: 1px solid @borde; padding: 5px; menu-scrollable: 1; }
QMenu::item { padding: 7px 26px 7px 34px; border-radius: 4px; color: @tinta; }
QMenu::item:selected { background: @elegido; }
QMenu::item:disabled { color: @apagado; }
QMenu::separator { height: 1px; background: @linea; margin: 5px 8px; }
QMenu::indicator { width: 16px; height: 16px; left: 9px; border: 1px solid @borde; border-radius: 4px; background: @papel; }
QMenu::indicator:checked { background: @accion; border-color: @accion; image: url("MARCA"); }

#opcion { background: @boton; border: 1px solid @borde; border-radius: 6px; padding: 5px 12px 5px 10px; }
#opcion:hover { background: @sobre; border-color: @accion; }
#opcion:checked { background: @elegido; border: 2px solid @accion; padding: 4px 11px 4px 9px; }
#opcion:disabled { color: @apagado; background: @apagado_fondo; border-color: @linea; }

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background: @campo; border: 1px solid @borde; border-radius: 6px; padding: 7px 9px; min-height: 18px;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 2px solid @accion; padding: 6px 8px;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled { background: @apagado_fondo; border-color: @linea; }
QComboBox { padding-right: 28px; combobox-popup: 0; }
QComboBox:focus { padding-right: 27px; }
QComboBox QLineEdit, QComboBox QLineEdit:focus { border: none; padding: 0; background: transparent; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url("FLECHA"); width: 14px; height: 14px; }
QListView#desplegado { background: @papel; border: 1px solid @borde; padding: 4px; outline: 0; }
QListView#desplegado::item { min-height: 32px; padding: 0 10px; border-radius: 4px; color: @tinta; }
QListView#desplegado::item:hover { background: @sobre; }
QListView#desplegado::item:selected { background: @elegido; color: @tinta; }

QTableWidget, QListWidget {
    background: @papel; alternate-background-color: @renglon; border: 1px solid @linea; border-radius: 6px;
    gridline-color: @linea;
}
QTableWidget:focus, QListWidget:focus { border: 1px solid @accion; }
QTableWidget { outline: 0; }
QTableWidget::item { padding-left: 6px; }
QTableWidget::item:selected, QListWidget::item:selected { background: @elegido; color: @tinta; }
/* Barras de desplazamiento: anchas y con contraste, para verlas y tomarlas con facilidad. */
QScrollBar:vertical { background: @barra; width: 16px; margin: 0; border: none; }
QScrollBar:horizontal { background: @barra; height: 16px; margin: 0; border: none; }
QScrollBar::handle { background: @mango; border-radius: 5px; margin: 3px; }
QScrollBar::handle:vertical { min-height: 36px; }
QScrollBar::handle:horizontal { min-width: 36px; }
QScrollBar::handle:hover, QScrollBar::handle:pressed { background: @accion; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
#menu QScrollBar:vertical { background: @menu_sobre; width: 12px; }
#menu QScrollBar::handle { background: @menu_rotulo; border-radius: 3px; }
QTabWidget::pane { border: 1px solid @linea; border-radius: 6px; background: @fondo; }
QHeaderView::section { background: @cabecera; border: none; border-bottom: 1px solid @linea; padding: 8px; font-weight: 600; }
QCheckBox, QRadioButton { spacing: 8px; min-height: 24px; }
QCheckBox::indicator, QRadioButton::indicator, QTableWidget::indicator { width: 16px; height: 16px; border: 1px solid @borde; background: @campo; }
QCheckBox::indicator, QTableWidget::indicator { border-radius: 4px; }
QCheckBox::indicator:checked, QTableWidget::indicator:checked { background: @accion; border-color: @accion; image: url("MARCA"); }
QRadioButton::indicator { border-radius: 9px; }
QRadioButton::indicator:checked { width: 8px; height: 8px; border: 5px solid @accion; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: @accion; }
QCheckBox:focus, QRadioButton:focus { color: @accion; }
QTabBar::tab { padding: 9px 18px; color: @suave; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: @fuerte; font-weight: 600; border-bottom-color: @accion; }
QTabBar::tab:hover { color: @accion; }
QTabBar::tab:disabled { color: @apagado; }
QDialog, QMessageBox { background: @fondo; }
QToolTip { background: @papel; color: @tinta; border: 1px solid @borde; padding: 4px; }
/* Botones pequeños que cierran algo o que cambian la vista. */
#hecho QLabel { color: @sobre_verde; font-weight: 600; }
#hecho QPushButton { background: transparent; color: @sobre_verde; border: 1px solid @sobre_verde; padding: 5px 12px; }
#hecho QPushButton:hover { background: @accion_sobre; }
#menu #redondo { padding: 6px; }
#limpiar { border-radius: 16px; padding: 6px 12px; color: @rojo; border-color: @rojo; }
#limpiar:hover { background: @rojo_claro; }
#tarjetas { background: transparent; border: none; }
#tarjetas::item { background: @caja; border: 1px solid @linea; border-radius: 8px; padding: 8px; color: @tinta; }
#tarjetas::item:hover { border-color: @accion; }
#tarjetas::item:selected { background: @elegido; border: 2px solid @accion; color: @tinta; }
#dia { background: @caja; border: 1px solid @caja_linea; border-radius: 6px; }
#dia[fuera="true"] { background: @caja_fuera; }
#dia[feriado="true"] { background: @r_feriado; }
#dia[elegido="true"] { background: @elegido; border: 2px solid @accion; }
#dia:hover { border-color: @accion; }
#nombreDelFeriado { color: @l_feriado; font-size: 12px; padding: 0 5px; }
#dia[elegido="true"] #nombreDelFeriado { color: @fuerte; }
#diaDeLaSemana { border: none; background: transparent; padding: 3px; min-height: 0; font-size: 13px; color: @suave; }
#diaDeLaSemana:hover { color: @accion; text-decoration: underline; }
#diaChico { border: 1px solid transparent; border-radius: 5px; padding: 0; min-height: 28px; min-width: 32px; background: transparent; }
#diaChico[fuera="true"] { color: @apagado; }
#diaChico[feriado="true"] { background: @r_feriado; color: @l_feriado; }
#diaChico[hoy="true"] { border-color: @accion; }
#diaChico:hover, #diaChico:focus { border: 1px solid @accion; padding: 0; }
#diaChico:checked { background: @accion; color: @sobre_accion; font-weight: 600; }
#dia[hoy="true"] { border: 2px solid @accion; }
#numeroDeDia { border: none; background: transparent; padding: 1px 7px; min-height: 0; font-size: 13px; font-weight: 600; }
#numeroDeDia:hover { background: @elegido; }
#evento { border: 1px solid transparent; border-radius: 4px; padding: 2px 6px; min-height: 0; font-size: 12px; text-align: left; background: @cabecera; }
#evento[tono="verde"] { background: @r_completa; color: @l_completa; }
#evento[tono="aviso_tinta"] { background: @r_aviso; color: @l_aviso; }
#evento[tono="rojo"] { background: @r_no; color: @l_no; }
#evento:hover, #evento:focus { border-color: @accion; }
#miniaturas { background: transparent; border: none; }
#hoja { background: #ffffff; border: 1px solid @borde; }
#hallazgos { padding: 4px; }
#hallazgos::item { padding: 6px 8px; border-radius: 6px; }
#hallazgos::item:disabled { color: @suave; }
#muestra { border-radius: 6px; padding: 8px 12px; text-align: left; }
#muestra:checked { border: 3px solid @accion; padding: 6px 10px; }
"""


class Aspecto:
    """Lo que se eligió para este equipo. Hay uno solo, «ASPECTO», y lo consultan todas las pantallas."""

    def __init__(self):
        self.tema, self.letra, self.renglones = "azul", "normal", "normales"  # «tema» es siempre uno de TEMAS
        self.propios: dict[str, str] = {}   # colores elegidos para lo resaltado, por su clave de RESALTADOS

    def color(self, nombre: str) -> str:
        """Uno del tema o, para lo resaltado, «r_» y su clave para el fondo y «l_» para la letra."""
        parte, clave = nombre[:2], nombre[2:]
        if parte in ("r_", "l_") and clave in temas.RESALTADOS:
            if propio := self.propios.get(clave):
                return propio if parte == "r_" else temas.letra_sobre(propio)
            nombre = temas.RESALTADOS[clave][1 if parte == "r_" else 2]
        return temas.TEMAS[self.tema].colores[nombre]

    def medida(self, puntos: int) -> int:
        """Una medida que crece junto con la letra."""
        return round(puntos * LETRAS[self.letra])

    @property
    def alto_de_renglon(self) -> int:
        return self.medida(RENGLONES[self.renglones])

    def estilo(self) -> str:
        oscuro = temas.TEMAS[self.tema].oscuro
        hoja = re.sub(r"@(\w+)", lambda hallado: self.color(hallado[1]), _ESTILO)
        hoja = re.sub(r"font-size: (\d+)px", lambda hallado: f"font-size: {self.medida(int(hallado[1]))}px", hoja)
        for nombre, archivo in (("FLECHA", "flecha"), ("MARCA", "marca")):
            hoja = hoja.replace(nombre, (AQUI / f"{archivo}{'_oscura' if oscuro else ''}.png").as_posix())
        return hoja


ASPECTO = Aspecto()

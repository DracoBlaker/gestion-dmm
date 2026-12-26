"""Colores y tamaños de toda la aplicación, en un solo lugar.

Reglas que se siguen (las fuentes están en el documento de diseño):
  - El azul es solo para lo que se puede tocar y para la acción principal, una por zona.
  - El rojo es solo para lo que quita algo, y siempre acompaña a una palabra.
  - El texto contrasta al menos 4.5 a 1 con su fondo; los bordes de los campos, 3 a 1.
  - Todo lo que se toca mide al menos 36 puntos de alto.
"""

from pathlib import Path

FLECHA, MARCA = ((Path(__file__).parent / f"{n}.png").as_posix() for n in ("flecha", "marca"))

COLORES = {
    "TINTA": "#1d2939",        # texto
    "SUAVE": "#475467",        # texto de ayuda
    "FONDO": "#f5f6f8",
    "LINEA": "#dfe3e8",        # separaciones, no hace falta verlas para entender
    "BORDE": "#7b8794",        # contorno de campos y botones
    "AZUL_OSCURO": "#14315c",  # menú
    "AZUL_MEDIO": "#21447a",
    "AZUL": "#1f5fae",         # acción principal
    "AZUL_CLARO": "#dbe8f8",   # elegido
    "ROJO": "#b42318",
    "VERDE": "#1a6b3c",
    "AMBAR_CLARO": "#fff4d6",
}

_ESTILO = """
QWidget { font-family: "Segoe UI", "Carlito", sans-serif; font-size: 14px; color: TINTA; }
QMainWindow, QStackedWidget, QScrollArea, #pagina, #interior { background: FONDO; }
QScrollArea { border: none; }

#menu, #menu QScrollArea, #menuInterior { background: AZUL_OSCURO; }
#menu QLabel { color: #ffffff; }
#marca { font-size: 19px; font-weight: 600; }
/* Los separadores no se tocan: van en letra pequeña, sobre una línea y sin el alto de un botón. */
#menu #grupo { color: #8fa9cf; font-size: 11px; font-weight: 600; letter-spacing: 1px; padding: 6px 2px 0 2px; border-top: 1px solid #38557f; }
#menu QPushButton {
    color: #e4ecf8; background: transparent; border: 1px solid transparent; border-radius: 6px;
    text-align: left; padding: 8px 12px; min-height: 18px;
}
#menu #programa { font-weight: 600; color: #ffffff; }
#menu #herramienta { padding-left: 30px; }
#menu #quien { font-size: 13px; padding: 6px 2px; }
#menu QPushButton:hover { background: AZUL_MEDIO; }
#menu QPushButton:checked { background: #ffffff; color: AZUL_OSCURO; font-weight: 600; }
#menu QPushButton:focus { border: 1px solid #9db8e0; }

#aviso { background: AMBAR_CLARO; border: 1px solid #d9b44a; border-radius: 6px; padding: 8px 12px; }
#avisoGeneral { background: AMBAR_CLARO; border-bottom: 1px solid #ecd38f; padding: 8px 24px; }
#hecho { background: VERDE; color: #ffffff; border-radius: 8px; padding: 12px 20px; font-weight: 600; }
#error { color: ROJO; font-weight: 600; }
#titulo { font-size: 24px; font-weight: 600; }
#subtitulo { color: SUAVE; }
#tarjeta { background: #ffffff; border: 1px solid LINEA; border-radius: 8px; }
#destacado { background: #eef4fc; border: 2px solid AZUL; border-radius: 8px; }
#explicacion { background: #eef4fc; border: 1px solid #a9c4e8; border-radius: 8px; }
#interrogante {
    border-radius: 12px; padding: 0; min-height: 0; font-size: 13px; font-weight: 600; color: AZUL; border-color: #a9c4e8;
}
#globo { background: #ffffff; border: 1px solid BORDE; border-radius: 8px; }
#cifra { font-size: 28px; font-weight: 600; color: AZUL_OSCURO; }
#seccion { font-size: 16px; font-weight: 600; }
#ayuda { color: SUAVE; font-size: 13px; }
#recordatorio { color: AZUL_OSCURO; font-size: 13px; }
#zona { background: #fafbfc; border: 2px dashed BORDE; border-radius: 8px; color: SUAVE; padding: 12px; }
#zona[encima="true"] { background: AZUL_CLARO; border-color: AZUL; color: TINTA; }
#faltante { background: AMBAR_CLARO; border: 1px solid #d9b44a; border-radius: 6px; }
#distinto { background: AMBAR_CLARO; border-radius: 6px; }

QPushButton {
    background: #ffffff; border: 1px solid BORDE; border-radius: 6px; padding: 8px 16px; min-height: 18px;
}
QPushButton:hover { background: #eaf1fa; border-color: AZUL; }
QPushButton:pressed { background: AZUL_CLARO; }
QPushButton:focus { border: 2px solid AZUL; padding: 7px 15px; }
QPushButton:disabled { color: #8b95a3; background: #f2f4f7; border-color: #cfd5dd; }
#principal { background: AZUL; color: #ffffff; border-color: AZUL; font-weight: 600; }
#principal:hover { background: #194f92; }
#principal:pressed { background: AZUL_OSCURO; }
#principal:focus { border: 2px solid AZUL_OSCURO; }
#principal:disabled { background: #e3e7ed; border-color: #cfd5dd; color: #6b7685; }
#peligro { color: ROJO; border-color: ROJO; }
#peligro:hover { background: #fdeceb; border-color: ROJO; }
#peligro:focus { border: 2px solid ROJO; }
#peligro:disabled { color: #8b95a3; border-color: #cfd5dd; }

/* Filtros: el botón, la ✕ que lo quita y la acción de quitarlos todos. */
#filtro { border-radius: 16px; padding: 6px 12px; }
#filtro:focus { padding: 5px 11px; }
#filtro[enUso="true"] {
    background: AZUL_CLARO; border-color: AZUL; font-weight: 600;
    border-top-right-radius: 0; border-bottom-right-radius: 0;
}
#quitarFiltro {
    background: AZUL_CLARO; border-color: AZUL; border-left: none; padding: 6px 11px; color: AZUL_OSCURO;
    border-top-left-radius: 0; border-bottom-left-radius: 0; border-top-right-radius: 16px; border-bottom-right-radius: 16px;
}
#quitarFiltro:hover, #filtro[enUso="true"]:hover { background: #c5d9f3; }
#enlace { border: none; background: transparent; color: AZUL; padding: 7px 6px; }
#enlace:hover { text-decoration: underline; }
QMenu { background: #ffffff; border: 1px solid BORDE; padding: 5px; menu-scrollable: 1; }
QMenu::item { padding: 7px 26px 7px 34px; border-radius: 4px; color: TINTA; }
QMenu::item:selected { background: AZUL_CLARO; }
QMenu::item:disabled { color: #8b95a3; }
QMenu::separator { height: 1px; background: LINEA; margin: 5px 8px; }
QMenu::indicator { width: 16px; height: 16px; left: 9px; border: 1px solid BORDE; border-radius: 4px; background: #ffffff; }
QMenu::indicator:checked { background: AZUL; border-color: AZUL; image: url("MARCA"); }

#opcion { border-radius: 6px; padding: 7px 14px; }
#opcion:checked { background: AZUL_CLARO; border: 2px solid AZUL; padding: 6px 13px; }

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background: #ffffff; border: 1px solid BORDE; border-radius: 6px; padding: 7px 9px; min-height: 18px;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 2px solid AZUL; padding: 6px 8px;
}
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled { background: #f2f4f7; border-color: #cfd5dd; }
QComboBox { padding-right: 28px; combobox-popup: 0; }
QComboBox:focus { padding-right: 27px; }
QComboBox QLineEdit, QComboBox QLineEdit:focus { border: none; padding: 0; background: transparent; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox::down-arrow { image: url("FLECHA"); width: 14px; height: 14px; }
QListView#desplegado { background: #ffffff; border: 1px solid BORDE; padding: 4px; outline: 0; }
QListView#desplegado::item { min-height: 32px; padding: 0 10px; border-radius: 4px; color: TINTA; }
QListView#desplegado::item:hover { background: #eaf1fa; }
QListView#desplegado::item:selected { background: AZUL_CLARO; color: TINTA; }

QTableWidget, QListWidget {
    background: #ffffff; alternate-background-color: #f8f9fb; border: 1px solid LINEA; border-radius: 6px;
    gridline-color: #eceff3;
}
QTableWidget:focus, QListWidget:focus { border: 1px solid AZUL; }
QTableWidget { outline: 0; }
QTableWidget::item { padding-left: 6px; }
QTableWidget::item:selected, QListWidget::item:selected { background: AZUL_CLARO; color: TINTA; }
/* Barras de desplazamiento: anchas y con contraste, para verlas y tomarlas con facilidad. */
QScrollBar:vertical { background: #e4e8ee; width: 16px; margin: 0; border: none; }
QScrollBar:horizontal { background: #e4e8ee; height: 16px; margin: 0; border: none; }
QScrollBar::handle { background: #6f7f95; border-radius: 5px; margin: 3px; }
QScrollBar::handle:vertical { min-height: 36px; }
QScrollBar::handle:horizontal { min-width: 36px; }
QScrollBar::handle:hover, QScrollBar::handle:pressed { background: AZUL; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
#menu QScrollBar:vertical { background: AZUL_MEDIO; width: 12px; }
#menu QScrollBar::handle { background: #b9cbe6; border-radius: 3px; }
QTabWidget::pane { border: 1px solid LINEA; border-radius: 6px; background: FONDO; }
QHeaderView::section { background: #eef1f5; border: none; border-bottom: 1px solid LINEA; padding: 8px; font-weight: 600; }
QCheckBox, QRadioButton { spacing: 8px; min-height: 24px; }
QCheckBox::indicator, QRadioButton::indicator, QTableWidget::indicator { width: 16px; height: 16px; border: 1px solid BORDE; background: #ffffff; }
QCheckBox::indicator, QTableWidget::indicator { border-radius: 4px; }
QCheckBox::indicator:checked, QTableWidget::indicator:checked { background: AZUL; border-color: AZUL; image: url("MARCA"); }
QRadioButton::indicator { border-radius: 9px; }
QRadioButton::indicator:checked { width: 8px; height: 8px; border: 5px solid AZUL; }
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: AZUL; }
QCheckBox:focus, QRadioButton:focus { color: AZUL; }
QTabBar::tab { padding: 9px 18px; color: SUAVE; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { color: AZUL_OSCURO; font-weight: 600; border-bottom-color: AZUL; }
QTabBar::tab:hover { color: AZUL; }
QTabBar::tab:disabled { color: #8b95a3; }
QDialog, QMessageBox { background: FONDO; }
QToolTip { background: #ffffff; color: TINTA; border: 1px solid BORDE; padding: 4px; }
"""


def _con_colores(estilo: str) -> str:
    # Del nombre más largo al más corto, para que AZUL no toque a AZUL_OSCURO.
    for nombre in sorted(COLORES, key=len, reverse=True):
        estilo = estilo.replace(nombre, COLORES[nombre])
    return estilo.replace("FLECHA", FLECHA).replace("MARCA", MARCA)


ESTILO = _con_colores(_ESTILO)

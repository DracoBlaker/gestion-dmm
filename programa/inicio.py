"""Punto de arranque de Gestión DMM.

Este es el primer archivo que se ejecuta. Solo hace cinco cosas:
  1. prepara la carpeta de datos,
  2. evita que el sistema se abra dos veces,
  3. abre la base de datos (la crea si no existe),
  4. pregunta quién va a usar el sistema,
  5. muestra la ventana principal.
"""

import sys
import threading
import traceback
from datetime import datetime

from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from cmc import NOMBRE, VERSION, rutas
from cmc.candado import Candado, avisar_al_instalador
from cmc.datos.base import BaseDeDatos, ErrorDeBase
from cmc.datos.ejemplo import crear_datos_de_ejemplo
from cmc.pantallas.estilo import ESTILO
from cmc.pantallas.piezas import avisar
from cmc.pantallas.quien import elegir_responsable
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.tareas import respaldo
from cmc.tareas.sesion import elegir_programa, reconocer_equipo

RESTAURAR = 100  # señal interna: abrir otra vez con los datos de un respaldo


def anotar_error(tipo, valor, rastro):
    """Guarda cualquier error inesperado en un archivo y avisa con palabras sencillas."""
    escribir_error(tipo, valor, rastro)
    QMessageBox.critical(
        None,
        NOMBRE,
        "Ocurrió un error inesperado. Los datos guardados se conservan.\n\n"
        f"Los detalles técnicos están en este archivo:\n{rutas.archivo_de_errores()}",
    )


def escribir_error(tipo, valor, rastro):
    texto = "".join(traceback.format_exception(tipo, valor, rastro))
    with open(rutas.archivo_de_errores(), "a", encoding="utf-8") as archivo:
        archivo.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} · versión {VERSION}\n{texto}")


def poner_textos_en_espanol(app):
    """Traduce los botones propios de Qt, como «Cancel», al español."""
    QLocale.setDefault(QLocale(QLocale.Language.Spanish, QLocale.Country.Guatemala))
    traductor = QTranslator(app)
    carpeta = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if traductor.load("qtbase_es", carpeta):
        app.installTranslator(traductor)


def principal():
    if sys.platform == "win32":
        # Windows muestra así el icono propio en la barra de tareas, no el de Python.
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Esquipulas.GestionDMM")
    app = QApplication(sys.argv)
    app.setApplicationName(NOMBRE)
    icono = rutas.carpeta_del_programa() / "icono.ico"
    if icono.exists():
        app.setWindowIcon(QIcon(str(icono)))
    app.setStyle("Fusion")
    app.setStyleSheet(ESTILO)
    poner_textos_en_espanol(app)

    rutas.cambiar_nombre_de_carpeta()  # antes de abrir nada que esté adentro
    rutas.preparar_carpetas()
    sys.excepthook = anotar_error
    # Lo que corre aparte (la carga del diccionario) solo se anota: el programa puede seguir sin eso.
    threading.excepthook = lambda e: escribir_error(e.exc_type, e.exc_value, e.exc_traceback)

    senal = avisar_al_instalador()  # noqa: F841 (dura hasta que el programa se cierra)
    # Un «candado» junto a la carpeta de datos impide que dos ventanas escriban a la vez.
    candado = Candado(rutas.candado())
    if not candado.tomar():
        QMessageBox.information(None, NOMBRE, "El sistema ya está abierto en este equipo.")
        return 0

    # Se repite solo cuando se restaura un respaldo: cierra, cambia los datos y vuelve a abrir.
    while (resultado := trabajar(app)) == RESTAURAR:
        try:
            respaldo.aplicar_restauracion()
        except OSError as error:
            avisar(None, NOMBRE, "No se pudo restaurar el respaldo. Los datos no cambiaron.",
                   f"Cierre los documentos de Word y Excel que estén abiertos y repita la restauración.\n\n{error}")
        rutas.preparar_carpetas()
    candado.soltar()
    return resultado


def trabajar(app) -> int:
    """Abre la base, muestra la ventana y espera a que se cierre."""
    try:
        base = BaseDeDatos(rutas.archivo_de_base())
        base.actualizar_esquema()
    except ErrorDeBase as error:
        QMessageBox.critical(None, NOMBRE, str(error))
        return 3  # el lanzador sabe que este error ya se explicó

    # Las entregas de prueba trabajan solo con alumnos inventados.
    crear_datos_de_ejemplo(base)
    reconocer_equipo(base)
    elegir_programa(base)
    if not elegir_responsable(base, None):  # sin saber quién es, no se abre
        base.cerrar()
        return 0

    ventana = VentanaPrincipal(base)

    def cambiar_responsable():
        if elegir_responsable(base, ventana):
            ventana.mostrar_responsable()

    ventana.cambiar_responsable.connect(cambiar_responsable)
    ventana.show()
    resultado = app.exec()
    base.cerrar()
    return RESTAURAR if ventana.quiere_restaurar else resultado


if __name__ == "__main__":
    sys.exit(principal())

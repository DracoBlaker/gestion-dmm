"""Preparación común: cada prueba usa una carpeta de datos nueva y desechable."""

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programa"))


@pytest.fixture
def base(tmp_path, monkeypatch):
    monkeypatch.setenv("CMC_DATOS", str(tmp_path / "Datos con ñ y espacios"))
    from cmc import rutas
    from cmc.datos.base import BaseDeDatos
    from cmc.datos import programas
    from cmc.datos.preferencias import PREFERENCIAS
    from cmc.datos.ejemplo import crear_datos_de_ejemplo
    from cmc.tareas.sesion import elegir_programa

    rutas.preparar_carpetas()
    nueva = BaseDeDatos(rutas.archivo_de_base())
    nueva.actualizar_esquema()
    crear_datos_de_ejemplo(nueva)
    for programa in programas.todos(nueva):  # como si ya se hubieran elegido en este equipo
        programas.mostrar_en_este_equipo(nueva, programa.id, True)
    elegir_programa(nueva)
    yield nueva
    PREFERENCIAS.base = None
    nueva.cerrar()


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def en_febrero(monkeypatch):
    """Las pantallas se abren en el mes de hoy; las pruebas usan siempre el de los datos de ejemplo."""
    from cmc.reglas import calendario

    monkeypatch.setattr(calendario, "mes_en_curso", lambda: (2027, 2))


@pytest.fixture(autouse=True)
def sin_ventanas_que_esperan(monkeypatch):
    """Una ventana que nadie contesta detendría las pruebas para siempre: mejor que fallen."""
    from PySide6.QtWidgets import QDialog, QMessageBox

    def exec_(ventana, *_):
        dicho = f": {ventana.text()}" if isinstance(ventana, QMessageBox) else ""
        raise AssertionError(f"Se abrió una ventana que la prueba no contesta: {ventana.windowTitle()}{dicho}")

    for clase in (QDialog, QMessageBox):
        monkeypatch.setattr(clase, "exec", exec_)

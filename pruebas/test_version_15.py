"""Lo nuevo de la 0.15.0: deshacer y rehacer, atrás y adelante, regresar a la pantalla de origen, temas y ventanas."""

from datetime import date

import pytest
from PySide6.QtCore import QPoint, QPointF, QSize, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout

from cmc import rutas
from cmc.datos import actividades, personas, programas
from cmc.datos.actividades import Actividad, Fecha
from cmc.pantallas import logotipo, marco
from cmc.pantallas.apariencia_ajustes import Logotipo
from cmc.pantallas.calendario import _Dia
from cmc.pantallas.menu import Menu
from cmc.pantallas.temas import TEMAS
from cmc.pantallas.ventana import VentanaPrincipal

NUEVA = {"nombres": "Zoila Inventada", "apellidos": "Prueba Quince", "sexo": "F", "nacimiento": "2000-05-05"}


@pytest.fixture
def ventana(base, app):
    v = VentanaPrincipal(base)
    v.show()
    yield v
    v.close()


def esperar():
    QTest.qWait(20)


# --- Deshacer y rehacer ---


def test_deshacer_y_rehacer_lo_guardado(ventana, base):
    esperar()
    una = personas.guardar(base, None, NUEVA, {})
    esperar()  # termina lo que se pidió: lo que sigue es otra acción
    personas.guardar(base, una, NUEVA | {"nombres": "Zoila Corregida"}, {})
    esperar()
    assert personas.leer(base, una)["nombres"] == "Zoila Corregida"
    ventana.deshacer()
    assert personas.leer(base, una)["nombres"] == "Zoila Inventada"
    ventana.deshacer()
    assert not base.fila("SELECT 1 FROM persona WHERE id = ?", (una,)) and base.esta_sana()
    ventana.deshacer(rehacer=True)
    ventana.deshacer(rehacer=True)
    assert personas.leer(base, una)["nombres"] == "Zoila Corregida" and base.esta_sana()


def test_una_accion_con_varios_cambios_se_deshace_de_una_vez(ventana, base):
    ids = [p.id for p in personas.buscar(base)[:3]]
    esperar()
    for i in ids:
        personas.anular(base, i, "Prueba")
    esperar()
    ventana.deshacer()
    assert not any(personas.leer(base, i)["anulado_en"] for i in ids)


def test_algo_nuevo_quita_lo_que_se_podia_rehacer(ventana, base):
    una = personas.guardar(base, None, NUEVA, {})
    esperar()
    ventana.deshacer()
    assert ventana.menu.rehacer.isEnabled()
    personas.guardar(base, None, NUEVA | {"nombres": "Otra Inventada"}, {})
    esperar()
    assert not ventana.menu.rehacer.isEnabled()
    ventana.deshacer(rehacer=True)
    assert not base.fila("SELECT 1 FROM persona WHERE id = ?", (una,))


def test_se_dice_que_se_deshace(ventana, base):
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")
    una = personas.guardar(base, None, NUEVA, {})
    pagina.hecho("Se registró a la persona. Revise sus datos")
    esperar()
    assert "Se registró a la persona" in ventana.menu.deshacer.toolTip()
    pagina.abrir_ficha(una)
    ventana.deshacer()                      # la ficha abierta ya no existe: se regresa a la lista
    assert not pagina.editando() and "Se deshizo: se registró a la persona" in pagina._hecho.text()


def test_no_se_deshace_con_algo_sin_guardar(ventana, base):
    una = personas.guardar(base, None, NUEVA, {})
    esperar()
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")
    pagina.abrir_ficha(una)
    pagina.ficha._campos["direccion"].setText("Calle inventada 5") if hasattr(pagina.ficha, "_campos") else None
    if pagina.sin_guardar():
        ventana.deshacer()
        assert base.fila("SELECT 1 FROM persona WHERE id = ?", (una,)) and "Primero guarde" in pagina._hecho.text()
        pagina.ficha.cargar(una)


def test_las_preferencias_no_cuentan_como_acciones(ventana, base):
    from cmc.datos import consultas

    esperar()
    antes = base.acciones.siguiente
    consultas.guardar_configuracion(base, "algo", "1")
    base.acciones.cerrar()
    assert base.acciones.siguiente == antes


# --- Atrás, adelante y regresar al origen ---


def test_atras_y_adelante(ventana):
    panel = ventana.panel
    ventana.ir_a("Inicio")
    ventana.ir_a("Personas")
    ventana.ir_a("grupos")
    panel.atras()
    assert panel.actual == "Personas"
    panel.atras()
    assert panel.actual == "Inicio"
    panel.adelante()
    panel.adelante()
    assert panel.actual == "grupos"
    panel.adelante()                        # no hay más: se queda
    assert panel.actual == "grupos"


def test_atras_cierra_primero_la_ficha(ventana, base):
    panel, una = ventana.panel, personas.buscar(base)[0].id
    ventana.ir_a("Inicio")
    ventana.ir_a("Personas")
    ventana.pagina("Personas").abrir_ficha(una)
    panel.atras()
    assert panel.actual == "Personas" and not ventana.pagina("Personas").editando()
    panel.adelante()
    assert ventana.pagina("Personas").abierto() == ("persona", una)


def test_los_botones_del_raton(ventana, app):
    marco.instalar(app)
    try:
        ventana.ir_a("Inicio")
        ventana.ir_a("Personas")
        tabla = ventana.pagina("Personas").lista.tabla.viewport()
        for boton, queda in ((Qt.MouseButton.BackButton, "Inicio"), (Qt.MouseButton.ForwardButton, "Personas")):
            donde = tabla if ventana._actual == "Personas" else ventana.pagina("Inicio")
            QApplication.sendEvent(donde, QMouseEvent(QMouseEvent.Type.MouseButtonPress, QPointF(5, 5), donde.mapToGlobal(QPointF(5, 5)),
                                                      boton, boton, Qt.KeyboardModifier.NoModifier))
            assert ventana._actual == queda
    finally:
        app.removeEventFilter(app.vestidor)


def test_del_resumen_al_grupo_y_de_regreso(ventana):
    ventana.ir_a("resumen")
    resumen = ventana.pagina("resumen")
    resumen._tabla.cellDoubleClicked.emit(2, 0)
    grupos = ventana.pagina("grupos")
    assert ventana._actual == "grupos" and grupos.elegido().codigo == resumen._grupos[2].codigo
    assert "Resumen" in grupos._de_donde.text() and not grupos._de_donde.isHidden()
    grupos._de_donde.click()
    assert ventana._actual == "resumen"
    ventana.ir_a("grupos")                  # elegida en el menú, no hay a dónde regresar
    assert ventana.pagina("grupos")._de_donde.isHidden()


def test_una_actividad_abierta_desde_el_resumen_regresa_al_guardarla(ventana, base):
    pr = base.programa_id
    una = actividades.guardar(base, Actividad("Charla inventada", "De qué trató", pr, total=20, fechas=[
        Fecha(date(2027, 2, 3), lugar="Salón de prueba")]))
    una = una if isinstance(una, str) else actividades.todas(base, pr)[0].id
    ventana.ir_a("resumen")
    ventana.pagina("resumen").calendario.elegida.emit(una)
    pagina = ventana.pagina("actividades")
    assert pagina.editando() and "Resumen" in pagina.editor.regreso.text()
    pagina.editor.regreso.click()
    assert ventana._actual == "resumen" and not pagina.editando()
    ventana.pagina("resumen").calendario.elegida.emit(una)
    pagina.editor.completa.emit()
    assert ventana._actual == "resumen"


def test_doble_clic_en_un_dia_planifica(ventana):
    ventana.ir_a("resumen")
    calendario = ventana.pagina("resumen").calendario
    dia = calendario.findChildren(_Dia)[10]
    dias = []
    calendario.planificar.connect(lambda dia: dias.append(dia))
    QTest.mouseClick(dia, Qt.MouseButton.LeftButton, pos=QPoint(20, dia.height() - 6))
    QTest.mouseDClick(dia, Qt.MouseButton.LeftButton, pos=QPoint(20, dia.height() - 6))
    esperar()
    assert len(dias) == 1 and ventana._actual == "actividades"


# --- Aspecto ---


@pytest.mark.parametrize("clave", TEMAS)
def test_las_cajas_se_distinguen_y_se_leen(clave):
    from test_version_12 import contraste

    c = TEMAS[clave].colores
    for fondo in ("papel_alto", "caja", "caja_fuera", "campo", "boton", "tono_uno", "tono_dos", "tono_tres"):
        assert contraste(c["tinta"], c[fondo]) >= 4.5 and contraste(c["suave"], c[fondo]) >= 4.5, fondo
    assert contraste(c["borde"], c["campo"]) >= 3
    if TEMAS[clave].oscuro:
        assert len({c[n] for n in ("fondo", "papel", "caja", "caja_fuera", "campo", "boton", "tono_uno", "tono_dos", "tono_tres")}) == 9


def test_una_ventana_que_crece_queda_centrada(app):
    marco.instalar(app)
    try:
        una = QDialog()
        QVBoxLayout(una).addWidget(QLabel("Algo"))
        una.setWindowTitle("Prueba")
        una.resize(300, 200)
        una.show()
        una.move(200, 200)
        centro = una.frameGeometry().center()
        una.resize(QSize(400, 300))
        assert (una.frameGeometry().center() - centro).manhattanLength() <= 2
        una.resize(QSize(300, 5000))        # nunca se sale por arriba
        assert una.frameGeometry().top() >= una.screen().availableGeometry().top()
    finally:
        app.removeEventFilter(app.vestidor)


def test_el_menu_se_abre_con_movimiento_y_termina_en_su_lugar(ventana):
    Menu.DURACION = 60
    try:
        ventana.menu.fijo = False
        ventana.menu.abrir(False)
        QTest.qWait(150)
        assert ventana._derecha.x() == ventana.menu.width() == ventana.menu.ocupa
        ventana.menu.abrir(True)
        QTest.qWait(150)
        assert ventana._derecha.x() == ventana.menu.width() == ventana.menu.ancho
    finally:
        Menu.DURACION = 0


def test_el_logotipo_propio_se_recuerda(ventana, base, tmp_path, monkeypatch):
    imagen = tmp_path / "Mío.png"
    QImage(80, 80, QImage.Format.Format_ARGB32).save(str(imagen))
    parte = Logotipo(base)
    parte.poner(imagen)
    suya = logotipo.elegido(base)
    pedidas = []
    monkeypatch.setattr(parte, "_al_elegir", lambda: pedidas.append(1))
    parte.opciones.poner("completo")
    parte._al_cambiar()
    assert logotipo.elegido(base) == "completo"
    parte.opciones.poner("propia")
    parte._al_cambiar()
    assert logotipo.elegido(base) == suya and not pedidas
    logotipo.poner(base, "completo")
    (rutas.carpeta_de_datos() / suya).unlink()      # si el archivo ya no está, se pide otra
    parte.opciones.poner("propia")
    parte._al_cambiar()
    assert pedidas and programas.todos(base)

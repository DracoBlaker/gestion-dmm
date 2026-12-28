"""Versión 0.11.0: lo que se pidió al probar la 0.10.0."""

from datetime import date

import pytest
from cmc.datos import actividades
from cmc.datos.actividades import Actividad, Fecha, Publico
from cmc.documentos import pdf
from cmc.pantallas import actividad as pantalla
from cmc.pantallas import listas as pantalla_listas
from cmc.pantallas.crear import DialogoCrear
from cmc.pantallas.grupos import DialogoGrupo, PaginaGrupos
from cmc.pantallas.menu import ANGOSTO
from cmc.pantallas.publico import Cuadro
from cmc.pantallas.ventana import PAGINAS, VentanaPrincipal
from cmc.tareas import comprobar
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

ENTER = Qt.Key.Key_Return


@pytest.fixture
def ventana(base, app):
    v = VentanaPrincipal(base)
    v.resize(1160, 780)
    v.show()
    yield v
    v._vigia.stop()
    v.hide()
    v.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def principal(ventana, clave) -> QPushButton:
    """El botón para crear que está arriba en esa pantalla."""
    ventana.ir_a(clave)
    QTest.qWait(20)
    pagina = ventana.pagina(clave)
    return next(b for b in pagina.findChildren(QPushButton) if pagina._encabezado.indexOf(b) == pagina._encabezado.count() - 1)


def test_el_boton_de_crear_esta_siempre_en_el_mismo_lugar(ventana):
    for clave in PAGINAS:  # la explicación se cierra, para que las pantallas se comparen iguales
        if hasattr(ventana.pagina(clave), "explicacion"):
            ventana.pagina(clave).explicacion.cerrar()
    lugares = {}
    for clave in ("Programas", "Actividades", "Personas", "Respaldos", "grupos", "planilla", "actividades", "informe"):
        boton = principal(ventana, clave)
        pagina = ventana.pagina(clave)
        assert boton.objectName() == "principal" and boton.text().startswith(("Crear", "Registrar")), clave
        lugar = boton.mapTo(pagina, QPoint(boton.width(), 0))
        lugares[clave] = (pagina.viewport().width() - lugar.x(), lugar.y())
        pagina.verticalScrollBar().setValue(pagina.verticalScrollBar().maximum())   # al bajar, no se mueve
        assert boton.mapTo(pagina, QPoint(boton.width(), 0)) == lugar, clave
    assert len(set(lugares.values())) == 1, lugares


def test_cada_documento_se_crea_solo_con_el_boton_de_arriba(ventana, monkeypatch):
    ventana.ir_a("planilla")
    planilla = ventana.pagina("planilla")
    planilla.tabla.marcadas = {planilla._grupos[0].id}
    planilla._segun_marcados()
    assert planilla.documentos.crear.isHidden() and ventana.pagina("informe").documentos.crear.isHidden()
    planilla._crear.click()
    QTest.qWait(80)
    assert len(planilla.documentos.elegidos()) == 1 and planilla.documentos._abrir.text() == "Abrir para editar"
    monkeypatch.setattr("cmc.pantallas.informe.preguntar", lambda *a, **k: "Crear de todos modos")
    ventana.ir_a("informe")
    informe = ventana.pagina("informe")
    assert informe.documentos.enlace.isHidden()
    informe._encabezado.itemAt(informe._encabezado.count() - 1).widget().click()
    QTest.qWait(80)
    arriba = informe.documentos.mapTo(informe.viewport(), QPoint(0, 0)).y()
    assert len(informe.documentos.todos) == 1 and 0 <= arriba < informe.viewport().height() - 150   # la pantalla llega hasta ahí
    assert informe.documentos.enlace.text().endswith("(1)")


@pytest.fixture
def sin_tipo(monkeypatch):
    """En la ventana «Crear» se elige una actividad sin tipo."""
    def elegir(v):
        v.actividades.elegir("Otra actividad")
        v.revisar()
        return True
    monkeypatch.setattr(DialogoCrear, "exec", elegir)


def test_dentro_de_una_actividad_arriba_va_su_barra(ventana, base, sin_tipo):
    boton = principal(ventana, "actividades")
    pagina = ventana.pagina("actividades")
    boton.click()
    barra = pagina.editor.barra
    guardar = [b for b in pagina.findChildren(QPushButton) if b.text().startswith("Guardar actividad")]
    assert len(guardar) == 1 and barra.isAncestorOf(guardar[0]) and pagina._arriba.isAncestorOf(barra)
    assert barra.isVisible() and not boton.isVisible() and pagina.explicacion.isHidden()
    assert pagina.editor.documentos.crear.text() == pagina.editor.CREAR
    pagina.volver()
    assert boton.isVisible() and not barra.isVisible() and boton.text() == "Crear actividad…"


def test_nombre_y_descripcion_son_datos_minimos(ventana, sin_tipo):
    principal(ventana, "actividades").click()
    e = ventana.pagina("actividades").editor
    assert "falta nombre" in e._minimos.text() and "falta descripción" in e._minimos.text()
    e.titulo.setText("Taller")
    assert "✓ nombre" in e._minimos.text()


def test_el_recordatorio_dice_a_quien_se_aplica(base, app):
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    QTest.qWait(10)
    aviso = next(x for x in pagina.findChildren(QLabel, "recordatorio") if "L1" in x.text())
    pagina.tabla.selectRow(3)
    assert "«M1»" in aviso.text() and pagina._cambiar.text() == "Editar grupo…"
    pagina.tabla.clearSelection()
    assert aviso.text() == "Seleccione una fila para usar «Editar grupo» y «Duplicar grupo»."


def test_enter_avisa_antes_de_cerrar(base, app):
    v = pantalla.DialogoFecha(None, base, None, True, None)
    v.show()
    v.dia.setText("5/8/27")
    v.dia.setFocus()
    QTest.keyClick(v.dia, ENTER)
    assert v.isVisible() and "Último día" in v.error.text() and "Lugar" not in v.error.text() and "Primer" not in v.error.text()
    v.hasta.setText("9/8/27")
    QTest.keyClick(v.hasta, ENTER)          # se completó algo: avisa otra vez de lo demás
    assert v.isVisible() and "Último" not in v.error.text()
    QTest.keyClick(v.hasta, ENTER)          # sin cambios, el segundo Enter acepta
    assert not v.isVisible() and v.fecha.hasta == date(2027, 8, 9)


def test_enter_en_un_grupo_nuevo_no_lo_guarda_a_medias(base, app):
    v = DialogoGrupo(None, base, 2027, None)
    v.show()
    v.codigo.setFocus()
    QTest.keyClick(v.codigo, ENTER)
    assert v.isVisible() and not v.guardado and "Nombre del grupo" in v.error.text()


def test_cerrar_la_vista_previa_regresa_a_los_datos(base, app, monkeypatch):
    abiertas, vistas = [], iter([False, True])
    monkeypatch.setattr(pantalla_listas.DialogoLista, "exec", lambda v: abiertas.append(v) or True)
    monkeypatch.setattr(pantalla_listas.imprimir, "imprimir_secciones", lambda *a: next(vistas))
    assert pantalla_listas.imprimir_personas(None, base, "Lista", personas=[("Todas", [])])
    assert len(abiertas) == 2 and abiertas[0] is abiertas[1]      # la misma ventana, con lo que se había elegido


def test_publico_mixto_con_extranjeros(base, app):
    v = Cuadro(Publico(""))
    assert v.publico.tipo == "Mixto"
    for clave, n in (("mujeres", 10), ("extranjeras", 3), ("hombres", 8), ("extranjeros", 2)):
        v.campos[clave].setText(str(n))
    assert v.total.text() == "23 personas" and [s.text() for s, _ in v._sumas] == ["13", "10", ""]
    assert not v.revisar()
    a = Actividad("Feria", programa_id=base.programa_id, publicos=[v.publico, Publico("Maestros", 1, 1)], fechas=[Fecha(date(2027, 8, 5))])
    actividades.guardar(base, a)
    leida = actividades.leer(base, a.id)
    assert (leida.publicos[0].extranjeras, leida.publicos[0].extranjeros, leida.escrita) == (3, 2, 25)
    assert actividades.todas(base, base.programa_id)[0].personas == 25


def test_menu_con_nombres_cortos_y_separadores(ventana):
    ventana.ir_a("Inicio")
    assert ventana.menu.width() == ANGOSTO  # encogido, los separadores son solo una línea
    ventana.menu.abrir(True)
    rotulos = [x.text() for x in ventana._zona.widget().findChildren(QLabel, "grupo")]
    assert rotulos == ["EN ESTE EQUIPO", "GENERAL", "SISTEMA"]
    assert ventana.pagina("Programas").titulo.text() == "Proyectos" and ventana.pagina("Actividades").titulo.text() == "Actividades"


def test_sin_office_se_usa_libreoffice(tmp_path, monkeypatch):
    ordenes = []

    def correr(orden, *_):
        ordenes.append(orden[0])
        if orden[0] == "powershell":
            return pdf.NO_CONTESTO
        (tmp_path / "a.pdf").write_bytes(b"pdf")
        return ""

    monkeypatch.setattr(pdf, "_correr", correr)
    monkeypatch.setattr(pdf, "_SIN_RESPUESTA", set())
    monkeypatch.setattr(pdf, "libreoffice", lambda: "soffice")
    monkeypatch.setattr(pdf, "hay_office", lambda _: False)
    pdf.convertir(tmp_path / "a.xlsx", tmp_path / "a.pdf")
    assert ordenes == ["soffice"]
    # Un Office que no contesta se espera una sola vez.
    monkeypatch.setattr(pdf, "hay_office", lambda _: True)
    pdf.convertir(tmp_path / "a.xlsx", tmp_path / "a.pdf")
    pdf.convertir(tmp_path / "a.xlsx", tmp_path / "a.pdf")
    assert ordenes == ["soffice", "powershell", "soffice", "soffice"]
    assert comprobar._pdf().detalle == "Con Microsoft Office"
    monkeypatch.setattr(pdf, "hay_office", lambda _: False)
    assert comprobar._pdf().detalle == "Con LibreOffice"
    monkeypatch.setattr(pdf, "libreoffice", lambda: None)
    assert not comprobar._pdf().bien


def test_el_menu_cabe_sin_desplazarse(ventana):
    ventana.ir_a("planilla")
    QTest.qWait(50)
    assert ventana._zona.verticalScrollBar().maximum() == 0   # con un proyecto abierto y el tamaño con que abre

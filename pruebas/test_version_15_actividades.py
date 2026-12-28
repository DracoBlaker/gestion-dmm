"""Lo de la 0.15.0 en actividades, planilla mensual e informe."""

from datetime import date

import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt

from cmc.datos import actividades, informes, programas
from cmc.datos.actividades import Actividad, Fecha
from cmc.documentos.paquete import Paquete
from cmc.documentos.planilla import X
from cmc.pantallas import actividad as pantalla
from cmc.pantallas.actividades import PaginaActividades
from cmc.pantallas.controles import TONO
from cmc.reglas import actividades as reglas
from cmc.tareas import emitir
from cmc.datos import consultas


@pytest.fixture
def pagina(base, app):
    una = PaginaActividades(base)
    una.resize(1100, 700)
    una.show()
    yield una
    una.close()


def test_de_lo_planificado_solo_se_pide_el_nombre(pagina, base):
    e = pagina.editor
    pagina.planificar([date(2027, 9, 1)])
    assert e._rotulos["descripcion"].text() == "Qué se planea hacer" and e._rotulos["personas"].text() == "Cantidad de personas que se esperan"
    e.clase.poner("proyecto")
    assert e._rotulos["titulo"].text() == "Nombre del proyecto"
    e.titulo.setText("Escuela de música")
    assert e.guardar()
    e.planificada.poner(False)                                  # ya se hizo: ahora sí se piden
    assert e._rotulos["descripcion"].text() == "Qué se hizo" and "falta descripción" in e._minimos.text()


def test_el_lugar_es_de_la_actividad_salvo_en_la_fecha_que_tuvo_otro(pagina, base):
    a = Actividad("Jornada", "x", base.programa_id, total=9, lugar="Salón", fechas=[Fecha(date(2027, 8, 5)), Fecha(date(2027, 8, 6), lugar="Parque")])
    actividades.guardar(base, a)
    assert [f.lugar for f in actividades.leer(base, a.id).fechas] == ["Salón", "Parque"]
    pagina.abrir_actividad(a.id)
    e = pagina.editor
    assert not e.sin_guardar() and not e.fechas.isColumnHidden(3) and e.fechas.item(0, 3).text() == ""
    e.lugar.setEditText("Biblioteca")
    assert e.guardar() and [f.lugar for f in actividades.leer(base, a.id).fechas] == ["Biblioteca", "Parque"]


def test_la_cantidad_de_antes_sube_de_la_fecha_a_la_actividad(pagina, base):
    a = Actividad("Jornada", "x", base.programa_id, fechas=[Fecha(date(2027, 8, 5), lugar="A", personas=60)])
    actividades.guardar(base, a)
    pagina.abrir_actividad(a.id)
    assert pagina.editor.total.text() == "60" and not pagina.editor.sin_guardar()
    assert actividades.todas(base)[0].personas == 60


def test_fechas_de_meses_distintos_avisan(pagina, base):
    assert reglas.falta_por_mes([(date(2027, 1, 5), None), (date(2027, 2, 5), 4)])
    assert not reglas.falta_por_mes([(date(2027, 1, 5), None), (date(2027, 1, 9), None)])


def test_cuadros_de_publico(pagina, base):
    pagina.abrir_actividad(None)
    e = pagina.editor
    p = e.publicos
    p.cuadros[0].campos["mujeres"].setText("4")
    p.agregar.click()
    p.cuadros[1].campos["hombres"].setText("3")
    assert [(x.tipo, x.total) for x in e.a.publicos] == [("Mixto", 4), ("Estudiantes", 3)] and e.total.placeholderText() == "7 (suma)"
    p.cuadros[1].campos["hombres"].setText("tres")
    assert "número" in p.revisar()
    hechos = []
    e.deshacible.connect(lambda _mensaje, volver: hechos.append(volver))
    p.cuadros[0].boton_quitar.click()
    assert len(p.cuadros) == 1 and hechos[0]() and len(p.cuadros) == 2


def test_el_recuadro_de_archivos_es_un_boton(pagina, monkeypatch):
    pagina.abrir_actividad(None)
    e, abiertas = pagina.editor, []
    monkeypatch.setattr(pantalla.QFileDialog, "getOpenFileNames", lambda *a: abiertas.append(a[1]) or ([], ""))
    for zona in (e.tarjeta_fotos.zona, e.tarjeta_hojas.zona):
        QTest.mouseClick(zona, Qt.MouseButton.LeftButton)
        QTest.mouseDClick(zona, Qt.MouseButton.LeftButton)
        QTest.qWait(20)
    assert abiertas == ["Fotos de la actividad", "Planillas firmadas"]


def test_las_anuladas_tienen_su_color(pagina, base):
    a = Actividad("Jornada", "x", base.programa_id, total=1, fechas=[Fecha(date(2027, 8, 5))])
    actividades.guardar(base, a)
    actividades.anular(base, a.id, "Se repitió")
    pagina.con_anuladas.setChecked(True)
    assert pagina.tabla.item(0, 1).data(TONO) == "r_anulada"


def test_otro_ya_no_es_algo_que_se_planifique(base):
    a = Actividad("Algo", programa_id=base.programa_id, planificada=True, clase="otro")
    actividades.guardar(base, a)
    assert actividades.leer(base, a.id).clase == "actividad" and "otro" not in reglas.CLASES


def test_la_planilla_llena_la_hoja_carta(base):
    grupo = consultas.grupos(base, 2027)[0]
    p = Paquete(emitir.emitir_planilla(base, grupo, 2027, 4).archivo)
    raiz = p.leer("xl/worksheets/sheet1.xml")
    alto = sum(float(f.get("ht")) for f in raiz.iter(f"{{{X}}}row"))
    assert 600 < alto < 640 and raiz.find(f"{{{X}}}printOptions").get("horizontalCentered") == "1"


def test_los_textos_del_proyecto_se_escriben_una_vez(base):
    assert emitir.valores_sugeridos(base, 2027, 2)["proyecto.snip"] == "361301"   # los que ya usa el Centro de Computación
    emitir.recordar_lo_del_proyecto(base, {"proyecto.objetivo": "Uno\nDos", "proyecto.nog": " "})
    propuestos = emitir.valores_sugeridos(base, 2027, 7)
    assert propuestos["proyecto.objetivo"] == "Uno\nDos" and propuestos["proyecto.nog"] == "N/A"
    otro = next(p for p in programas.todos(base) if p.id != base.programa_id)
    base.programa_id = otro.id
    informe = informes.guardar(base, None, otro.nombre, otro.oficina)
    informes.poner_programas(base, informe, {otro.id})
    del_otro = emitir.valores_sugeridos(base, 2027, 7)
    assert "proyecto.snip" not in del_otro and del_otro["proyecto.nombre"] == otro.nombre.upper()

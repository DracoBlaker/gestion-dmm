"""La 0.17.0: calendario con varias fechas, feriados, sesiones y asistencia, planificación, informes por período, colores y eliminación solicitada."""

from datetime import date, timedelta
from zipfile import ZipFile

import pytest
from lxml import etree
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from cmc import rutas
from cmc.datos import actividades, asistencia, consultas, feriados, programas, trabajo
from cmc.datos.actividades import Actividad, Fecha
from cmc.documentos.planificacion import Encabezado, Renglon, escribir_planificacion, titulo_de
from cmc.pantallas import apariencia
from cmc.pantallas.apariencia_ajustes import Colores
from cmc.pantallas.asistencia import DialogoNuevaSesion, DialogoSesion
from cmc.pantallas.calendario import Calendario
from cmc.pantallas.controles import TONO
from cmc.pantallas.elegir_fechas import SelectorDePeriodo
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.feriados import DialogoFeriados
from cmc.pantallas.informe import DialogoPeriodo
from cmc.pantallas.planificacion import DialogoPlanificacion
from cmc.pantallas.temas import letra_sobre
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.reglas import feriados as reglas
from cmc.reglas import periodos
from cmc.reglas.periodos import Periodo, del_mes
from cmc.tareas import emitir, planificar

FEBRERO = del_mes(2027, 2)


@pytest.fixture
def grupo(base):
    return next(g for g in consultas.grupos(base, 2027) if len(asistencia.personas(base, g.id, FEBRERO.desde, FEBRERO.hasta)) > 3)


@pytest.fixture
def ventana(base, app):
    v = VentanaPrincipal(base)
    v.resize(1300, 800)
    v.show()
    yield v
    v.close()


@pytest.fixture
def pagina(ventana, grupo):
    ventana.ir_a("asistencia")
    p = ventana.pagina("asistencia")
    p.periodo.poner("mes", FEBRERO.desde)
    p.ver_grupo(grupo.id)
    return p


def _en_documentos(nombre: str) -> None:
    carpeta = rutas.carpeta_de_trabajo()
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / nombre).write_text("algo")


def _es_x(z, celda) -> bool:
    if celda.get("t") != "s":
        return "".join(celda.itertext()) == "X"
    comunes = etree.fromstring(z.read("xl/sharedStrings.xml"))
    return "".join(comunes[int(celda.findtext("{*}v"))].itertext()) == "X"


# --- Feriados y períodos ---


def test_feriados_nacionales():
    de_2026 = {f.clave: f.dia for f in reglas.de(2026)}
    assert date(2026, 6, 29) in de_2026.values() and date(2026, 5, 1) in de_2026.values() and date(2026, 10, 20) in de_2026.values()
    assert reglas.domingo_de_pascua(2027) == date(2027, 3, 28)


def test_un_feriado_se_quita_y_se_agrega_otro(base, app):
    enero = del_mes(2027, 1)
    assert date(2027, 1, 1) in feriados.entre(base, enero.desde, enero.hasta)
    ventana = DialogoFeriados(None, base)
    clave = next(f.clave for f in reglas.de(2027) if f.dia == date(2027, 1, 1))
    ventana.nacionales.marcadas.discard(clave)
    ventana.revisar()
    feriados.guardar(base, None, "Acto inventado", date(2027, 1, 20), date(2027, 1, 21), True)
    assert set(feriados.entre(base, date(2028, 1, 18), date(2028, 1, 31)).values()) == {"Acto inventado"}
    assert date(2027, 1, 1) not in feriados.entre(base, enero.desde, enero.hasta)
    with pytest.raises(ValueError):
        feriados.guardar(base, None, "", date(2027, 1, 20), None, False)


def test_periodos():
    assert [p.desde.month for _, p in periodos.del_anio("cuatrimestre", 2027)] == [1, 5, 9]
    assert periodos.del_anio("bimestre", 2027)[periodos.que_contiene("bimestre", date(2027, 4, 9))][1] == Periodo(date(2027, 3, 1), date(2027, 4, 30))
    assert periodos.semana_de(date(2027, 2, 10)).desde.weekday() == 0
    assert FEBRERO.es_un_mes and not Periodo(date(2027, 2, 1), date(2027, 2, 27)).es_un_mes


def test_el_selector_de_periodo(app):
    s = SelectorDePeriodo()
    s.poner("trimestre", date(2027, 5, 9))
    assert s.periodo == Periodo(date(2027, 4, 1), date(2027, 6, 30)) and s.es_valido()
    for tipo in (*periodos.TIPOS,):
        s.poner(tipo, date(2027, 5, 9))
        assert s.periodo.tiene(date(2027, 5, 9)), tipo


# --- Calendario ---


def test_elegir_varios_dias_y_planificar(app):
    c, pedidos = Calendario(), []
    c.planificar.connect(lambda dias, clase: pedidos.append((dias, clase)))
    c.ir_al_mes(2027, 3)
    nada, con_ctrl, con_shift = Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier
    c._al_tocar(date(2027, 3, 8), nada)
    c._al_tocar(date(2027, 3, 10), con_shift)
    c._al_tocar(date(2027, 3, 19), con_ctrl)
    assert len(c.elegidos) == 4 and not c.barra.isHidden() and c._cuantos.text() == "4 días elegidos"
    c.actividad.click()
    assert pedidos == [([date(2027, 3, 8), date(2027, 3, 9), date(2027, 3, 10), date(2027, 3, 19)], "actividad")]
    assert not c.elegidos and c.barra.isHidden()
    c._elegir_columna(0)
    assert {d.weekday() for d in c.elegidos} == {0} and len(c.elegidos) == 5
    c.proyecto.click()
    assert pedidos[-1][1] == "proyecto"


def test_planificar_en_un_feriado_y_en_varias_fechas(ventana, base):
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    pagina.planificar([date(2027, 5, 1), date(2027, 5, 8)], "actividad")
    e = pagina.editor
    e.titulo.setText("Desfile inventado")
    assert e.guardar()
    suya = next(a for a in actividades.todas(base) if a.titulo == "Desfile inventado")
    assert [f.dia for f in actividades.leer(base, suya.id).fechas] == [date(2027, 5, 1), date(2027, 5, 8)] and suya.planificada


# --- Asistencia ---


def test_marcar_con_clic_con_el_teclado_y_a_todos(pagina, base, grupo):
    assert len(pagina._sesiones) == 4 and pagina.tabla.rowCount() == len(pagina._personas)
    dia, (persona, _) = pagina._sesiones[0].fecha, pagina._personas[0]
    anotado = lambda: asistencia.marcas(base, grupo.id, dia, dia).get((dia, persona))  # noqa: E731
    vistos = []
    for _ in range(4):
        pagina._al_tocar(0, 1)
        vistos.append(anotado())
    assert vistos == ["presente", "ausente", "permiso", None]
    pagina.tabla.setCurrentCell(0, 1)
    QTest.keyClick(pagina.tabla, Qt.Key.Key_P)
    assert anotado() == "permiso" and pagina.tabla.item(0, 1).text() == "P"
    pagina.sesion.setCurrentIndex(0)
    pagina.asistieron_todos()
    assert anotado() == "permiso" and len(asistencia.marcas(base, grupo.id, dia, dia)) == len(pagina._personas)
    assert pagina.tabla.item(1, 1).text() == "X" and pagina.tabla.item(1, pagina.tabla.columnCount() - 1).text() == "100%"
    QTest.keyClick(pagina.tabla, Qt.Key.Key_Delete)
    pagina._borrar_marcas()
    assert not asistencia.marcas(base, grupo.id, dia, dia)


def test_cuando_no_hubo_sesion(pagina, base, grupo, monkeypatch):
    pagina.sesion.setCurrentIndex(1)
    pagina.asistieron_todos()
    monkeypatch.setattr("cmc.pantallas.asistencia.pedir_texto", lambda *a, **k: "Lluvia")
    pagina._no_hubo.click()
    dia = pagina._sesiones[1].fecha
    assert pagina._sesiones[1].suspendida and "Lluvia" in pagina._sobre_sesion.text() and not pagina._todos.isEnabled()
    assert pagina.tabla.item(0, 2).text() == "–" and pagina.tabla.item(0, 2).data(TONO) == "r_anulada"
    pagina._al_tocar(0, 2)
    assert not asistencia.marcas(base, grupo.id, dia, dia)
    pagina._no_hubo.click()                       # sí hubo: lo anotado regresa
    assert len(asistencia.marcas(base, grupo.id, dia, dia)) == len(pagina._personas)


def test_sesion_en_otra_fecha_con_su_tema_y_su_documento(pagina, base, grupo):
    otra = pagina._sesiones[0].fecha + timedelta(days=1)
    d = DialogoNuevaSesion(pagina, base, pagina._sesiones)
    d.dia.setText(f"{pagina._sesiones[0].fecha:%d/%m/%Y}")
    with pytest.raises(ValueError):
        d.revisar()
    asistencia.anotar(base, grupo.id, otra)
    pagina._mostrar(ir_a=otra)
    assert len(pagina._sesiones) == 5 and pagina.elegida().fecha == otra and pagina.elegida().extra
    s = pagina.elegida()
    detalle = DialogoSesion(pagina, base, grupo, s)
    _en_documentos("Guía inventada.txt")
    documento = next(x for x in trabajo.todos(base) if x.nombre == "Guía inventada.txt")
    trabajo.enlazar(base, trabajo.anotar(base, documento), "sesion", s.id)
    detalle.documentos.mostrar(s.id)
    assert detalle.documentos.tabla.rowCount() == 1
    documento = next(x for x in trabajo.todos(base) if x.nombre == "Guía inventada.txt")
    assert any("Sesión del" in uso for uso in trabajo.donde_se_usa(base, documento)) and trabajo.historia(base, documento.id)
    pagina._quitar_sesion()
    assert len(pagina._sesiones) == 4


def test_grupos_de_otro_periodo_y_sin_grupos(pagina):
    pagina.periodo.poner("mes", date(2031, 1, 1))
    assert pagina.grupo.count() == 0 and not pagina._sin_grupos.isHidden() and pagina._marco_cuadro.isHidden()
    pagina.agregar_sesion()


def test_llevar_la_asistencia(pagina, monkeypatch):
    llevado = []
    monkeypatch.setattr("cmc.pantallas.asistencia.exportar", lambda *a: llevado.append(a) or True)
    pagina._al_exportar("xlsx")
    titulo, detalle, columnas, filas = llevado[0][2][0]
    assert len(columnas) == len(filas[0]) and "febrero de 2027" in titulo


def test_la_planilla_lleva_lo_registrado_o_sale_en_blanco(base, grupo):
    persona = asistencia.personas(base, grupo.id, FEBRERO.desde, FEBRERO.hasta)[0][0]
    dia = asistencia.sesiones(base, grupo, FEBRERO.desde, FEBRERO.hasta)[2].fecha
    asistencia.marcar(base, grupo.id, dia, {persona: "presente"})

    def cruces(**como):
        hecho = emitir.emitir_planilla(base, [grupo], 2027, 2, "A", "", "B", "", **como)
        with ZipFile(hecho.archivo) as z:
            hoja = etree.fromstring(z.read(next(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))))
            return [c.get("r") for c in hoja.iter("{*}c") if c.get("r")[0] in "FHJLN" and c.get("r")[1:] not in ("4", "5", "6", "7", "8", "9") and _es_x(z, c)]
    assert len(cruces()) == 1 and cruces(con_asistencia=False) == []


def test_el_informe_cuenta_lo_que_ocurrio(base, grupo):
    p = programas.leer(base)
    antes = asistencia.ocurrido(base, [p], FEBRERO.desde, FEBRERO.hasta)
    assert antes.por_inscripcion and len(antes.grupos) > 1 and "Todavía no hay asistencia" in asistencia.dicho(antes)
    gente = asistencia.personas(base, grupo.id, FEBRERO.desde, FEBRERO.hasta)
    dia = asistencia.sesiones(base, grupo, FEBRERO.desde, FEBRERO.hasta)[0].fecha
    asistencia.marcar(base, grupo.id, dia, {gente[0][0]: "presente", gente[1][0]: "presente", gente[2][0]: "ausente"})
    hubo = asistencia.ocurrido(base, [p], FEBRERO.desde, FEBRERO.hasta)
    assert hubo.personas == 2 and [g.id for g in hubo.grupos] == [grupo.id] and hubo.sin_sesiones and not hubo.por_inscripcion
    assert emitir.valores_calculados(base, 2027, 2)["calc.grupos_mes"] != ""


def test_la_pantalla_del_informe_avisa_y_se_pone_al_dia(ventana, base, grupo):
    ventana.ir_a("informe")
    informe = ventana.pagina("informe")
    informe._mes.poner(2027, 2)
    informe._cambiar_mes()
    assert not informe._sobre_conteo.isHidden() and "Todavía no hay asistencia" in informe._sobre_conteo.text()
    dia = asistencia.sesiones(base, grupo, FEBRERO.desde, FEBRERO.hasta)[0].fecha
    asistencia.marcar(base, grupo.id, dia, {asistencia.personas(base, grupo.id, dia, dia)[0][0]: "presente"})
    informe.al_mostrar()
    assert "No se cuentan estos grupos" in informe._sobre_conteo.text()


def test_la_asistencia_sale_en_la_ficha(ventana, base, grupo):
    persona = asistencia.personas(base, grupo.id, FEBRERO.desde, FEBRERO.hasta)[0][0]
    s = asistencia.sesiones(base, grupo, FEBRERO.desde, FEBRERO.hasta)
    asistencia.marcar(base, grupo.id, s[0].fecha, {persona: "presente"})
    asistencia.marcar(base, grupo.id, s[1].fecha, {persona: "permiso"})
    ventana.ir_a("Personas")
    ventana.pagina("Personas").abrir_ficha(persona)
    assert "asistió a 1 de 2 sesiones, con 1 permiso" in ventana.pagina("Personas").ficha._asistencia.text()


# --- Informe de otro período ---


def test_informe_de_un_bimestre(base, app):
    for m in (1, 2):
        actividades.guardar(base, Actividad(titulo=f"Taller inventado {m}", descripcion="Algo", programa_id=base.programa_id, total=5, lugar="Salón",
                                            fechas=[Fecha(date(2027, m, 9))]))
    from cmc.datos import informes
    informe = informes.leer(base)
    ventana = DialogoPeriodo(None, base, informe, date(2027, 2, 1))
    assert "enero" in ventana._que_lleva.text().lower() and "Actividades: 2" in ventana._que_lleva.text()
    abiertos = []
    import cmc.pantallas.informe as pantalla
    original, pantalla.abrir = pantalla.abrir, abiertos.append
    try:
        ventana.revisar()
    finally:
        pantalla.abrir = original
    assert ventana.creados == 1 and abiertos[0].exists() and len(emitir.informes_de_periodo(base)) == 1
    with ZipFile(abiertos[0]) as z:
        dentro = "".join(etree.fromstring(z.read("word/document.xml")).itertext())
    assert "Taller inventado 1" in dentro and "Taller inventado 2" in dentro
    assert not consultas.documentos_del_mes(base, "informe", 2027, 1)   # no reemplaza al de ningún mes


# --- Planificación semanal y mensual ---


def test_que_entra_en_la_planificacion(base, grupo):
    dia = asistencia.sesiones(base, grupo, FEBRERO.desde, FEBRERO.hasta)[0].fecha
    actividades.guardar(base, Actividad(titulo="Taller por hacer", programa_id=base.programa_id, planificada=True, lugar="Parque", recursos="20 sillas", vehiculo=True,
                                        fechas=[Fecha(dia)]))
    semana = periodos.semana_de(dia)
    todo = planificar.renglones(base, semana, base.programa_id, planificar.Opciones())
    taller = next(r for r in todo if r.actividad == "Taller por hacer")
    assert (taller.lugar, taller.recursos, taller.vehiculo) == ("Parque", "20 sillas", True)
    assert any(f"grupo {grupo.codigo}" in r.actividad for r in todo)
    assert {r.dia.weekday() for r in todo} >= {0, 1, 2, 3, 4}
    solo = planificar.renglones(base, semana, base.programa_id, planificar.Opciones(True, False, False, False))
    assert [r.actividad for r in solo] == ["Taller por hacer"]


def test_el_documento_de_planificacion_es_un_word_valido(tmp_path):
    destino = tmp_path / "p.docx"
    p = Periodo(date(2027, 2, 1), date(2027, 2, 5))
    escribir_planificacion(destino, Encabezado("Muni <X> & Cía", "", "Oficina", "Ana Inventada"), p,
                           [Renglon(p.desde, "Uno\x0b", vehiculo=True), Renglon(p.desde, "Dos"), Renglon(p.hasta, "Día X", asueto=True)])
    with ZipFile(destino) as z:
        for n in z.namelist():
            etree.fromstring(z.read(n))
        dentro = etree.fromstring(z.read("word/document.xml"))
    textos = ["".join(t.itertext()) for t in dentro.iter("{*}tc")]
    assert "MUNI <X> & CÍA" in "".join(dentro.itertext()) and textos.count("Lunes 01/02/2027") == 1 and "Necesita vehículo" in textos
    assert titulo_de(p) == "Planificación semanal" and titulo_de(FEBRERO) == "Planificación mensual"


@pytest.mark.parametrize("como", ["docx", "pdf"])
def test_la_ventana_de_planificacion(base, app, tmp_path, monkeypatch, como):
    monkeypatch.setattr("cmc.pantallas.planificacion.elegir_destino", lambda *a: tmp_path / f"p.{como}")
    abiertos = []
    monkeypatch.setattr("cmc.pantallas.planificacion.abrir", abiertos.append)
    v = DialogoPlanificacion(None, base, base.programa_id)
    v.periodo.poner("mes", FEBRERO.desde)
    v.campos["encargado"].setText("Ana Inventada")
    v.formato.poner(como)
    v.revisar()
    assert abiertos == [tmp_path / f"p.{como}"] and abiertos[0].stat().st_size > 1000
    otra = DialogoPlanificacion(None, base, base.programa_id)
    assert otra.campos["encargado"].text() == "Ana Inventada"


# --- Colores ---


def test_elegir_el_color_de_lo_resaltado(base, app, ventana):
    c = Colores()
    antes = ASPECTO.color("r_aviso")
    c.poner("aviso", "#102030")
    assert ASPECTO.color("r_aviso") == "#102030" and ASPECTO.color("l_aviso") == letra_sobre("#102030") and c.restablecer.isEnabled()
    c.poner("word", "#00ff00")
    assert consultas.color_de_los_espacios(base).lower().lstrip("#") == "00ff00"
    c._al_restablecer()
    assert ASPECTO.color("r_aviso") == antes and not apariencia.colores()


# --- En proceso de eliminación ---


def test_solicitar_la_eliminacion_no_borra(ventana, base, monkeypatch):
    _en_documentos("Carta inventada.txt")
    ventana.ir_a("Trabajo")
    p = ventana.pagina("Trabajo")
    suyo = lambda: next(d for d in trabajo.todos(base) if d.nombre == "Carta inventada.txt")  # noqa: E731
    monkeypatch.setattr("cmc.pantallas.trabajo.pedir_texto", lambda *a, **k: "Está repetida")
    p.tabla.marcadas = {suyo().ruta}
    p.quitar()
    d = suyo()
    assert d.por_eliminar and d.motivo_de_eliminar == "Está repetida" and d.archivo.exists()
    p.cuales.setCurrentIndex(p.cuales.count() - 1)
    assert p.tabla.rowCount() == 1
    p.tabla.marcadas = {d.ruta}
    p.conservar()
    assert not suyo().por_eliminar and len(trabajo.historia(base, d.id)) >= 3


def test_todo_se_escribe_en_el_historial(base, grupo):
    persona = asistencia.personas(base, grupo.id, FEBRERO.desde, FEBRERO.hasta)[0][0]
    dia = asistencia.sesiones(base, grupo, FEBRERO.desde, FEBRERO.hasta)[0].fecha
    asistencia.marcar(base, grupo.id, dia, {persona: "presente"})
    asistencia.marcar(base, grupo.id, dia, {persona: "ausente"})
    assert base.fila("SELECT COUNT(*) FROM cambio WHERE tabla = 'asistencia'")[0] >= 1

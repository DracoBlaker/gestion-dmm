"""Lo que se agregó en la versión 0.4.0, a partir de las notas de la prueba de la 0.3.0."""

from datetime import date, time
from itertools import combinations

import pytest
from cmc import rutas
from cmc.datos import consultas, filtros, grupos, personas, programas, responsables
from cmc.documentos.paquete import Paquete
from cmc.pantallas import acciones, escritura
from cmc.pantallas import grupos as pantalla_grupos
from cmc.pantallas.escritura import Campo, Fecha, Redaccion
from cmc.pantallas.grupos import DialogoGrupo
from cmc.pantallas.inscribir import DialogoInscribir
from cmc.pantallas.programas import PERSONALIZADO, DialogoPrograma
from cmc.pantallas.quien import DialogoQuien, elegir_responsable
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.reglas.calendario import entender_fecha, entender_hora
from cmc.reglas.catalogos import HERRAMIENTAS, con_lo_necesario
from cmc.reglas.personas import nombres_del_contacto
from cmc.reglas.requisitos import Edad, Parametros, datos_que_faltan, revisar_edad
from cmc.tareas import emitir
from cmc.tareas.ortografia import Corrector
from cmc.tareas.sesion import elegir_programa, reconocer_equipo
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QPushButton, QWidget
from test_documentos import celda, grupo

HOY = date(2026, 12, 26)
HOJA = "xl/worksheets/sheet1.xml"
COMPUTACION = Parametros(edad_minima=14, mes_sin_aviso=3, mes_limite=11)


# --- Fechas, horas y edades ---


@pytest.mark.parametrize("escrita, sale", [
    ("1/1/26", date(2026, 1, 1)), ("5-3-10", date(2010, 3, 5)), ("010110", date(2010, 1, 1)),
    ("05032010", date(2010, 3, 5)), ("5 de marzo de 2010", date(2010, 3, 5)), ("5-sept-98", date(1998, 9, 5)),
    ("27/12/26", date(1926, 12, 27)), ("2010-03-05", date(2010, 3, 5)), ("29/2/1996", date(1996, 2, 29)), ("  ", None)])
def test_entender_fecha(escrita, sale):
    assert entender_fecha(escrita, HOY) == sale


@pytest.mark.parametrize("mala", ["31/2/2010", "5/13/2010", "hola", "5/3", "5/3/210", "29/2/2027"])
def test_fecha_que_no_existe(mala):
    with pytest.raises(ValueError):
        entender_fecha(mala, HOY)


@pytest.mark.parametrize("escrita, sale", [
    ("8", time(8)), ("8:30 am", time(8, 30)), ("1 pm", time(13)), ("12:00 p. m.", time(12)), ("12 am", time(0)),
    ("14:00", time(14)), ("1330", time(13, 30)), ("13 pm", None), ("25", None), ("", None)])
def test_entender_hora(escrita, sale):
    assert entender_hora(escrita) == sale


@pytest.mark.parametrize("nacimiento, caso", [
    (date(2010, 6, 1), Edad.BIEN), (date(2013, 3, 31), Edad.BIEN), (date(2013, 4, 1), Edad.AVISO),
    (date(2013, 10, 31), Edad.AVISO), (date(2013, 11, 1), Edad.NO), (date(2014, 1, 1), Edad.NO), (None, Edad.AVISO)])
def test_edad_en_computacion(nacimiento, caso):
    """14 años en 2027: marzo es el mes sin aviso y noviembre, el límite."""
    assert revisar_edad(COMPUTACION, nacimiento, 2027)[0] == caso


def test_cada_programa_tiene_sus_edades():
    adultos = Parametros(edad_minima=18, edad_maxima=60, mes_sin_aviso=1, mes_limite=13)
    assert revisar_edad(adultos, date(2009, 12, 31), 2027)[0] == Edad.AVISO  # el margen es todo el año
    assert revisar_edad(adultos, date(2010, 1, 1), 2027)[0] == Edad.NO
    assert revisar_edad(adultos, date(1960, 1, 1), 2027) == (Edad.AVISO, "Tiene más de 60 años")
    assert revisar_edad(Parametros(), date(2020, 1, 1), 2027)[0] == Edad.BIEN  # sin edades no se marca a nadie
    assert Parametros.de_texto(adultos.como_texto()) == adultos
    assert datos_que_faltan(Parametros(datos=("telefono", "documento")), {"telefono": "1"}) == ["Documento de identidad"]


def test_el_encargado_pasa_a_ser_contacto_al_cumplir_18():
    nacio = date(2008, 12, 27)
    assert nombres_del_contacto(nacio, HOY)[0] == "Encargado"
    assert nombres_del_contacto(nacio, date(2026, 12, 27))[0] == "Otro contacto o de emergencia"


# --- Programas ---


def _borrar(*ventanas) -> None:
    """De una vez: cada una que quede viva hace más lentas las siguientes."""
    for una in ventanas:
        una.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize("parte", range(6))  # en seis partes, para poder correrlas a la vez
def test_toda_combinacion_de_herramientas_funciona(base, app, parte):
    """Se arman todas las páginas con cada combinación que se puede guardar."""
    centro = programas.leer(base)
    combinaciones = {con_lo_necesario(c) for n in range(1, len(HERRAMIENTAS) + 1) for c in combinations(HERRAMIENTAS, n)}
    assert len(combinaciones) == 649
    # La asistencia tiene su propia página y no cambia las otras: con ella se prueban solo las que no traen actividades ni informe.
    probadas = [c for c in sorted(combinaciones) if "asistencia" not in c or not {"actividades", "informe"} & set(c) or len(c) == len(HERRAMIENTAS)]
    for herramientas in probadas[parte::6]:
        programas.guardar(base, centro.id, centro.nombre, "", centro.oficina, herramientas, centro.parametros)
        ventana = VentanaPrincipal(base)
        for clave in programas.leer(base).paginas:
            ventana.ir_a(clave)
        if "informe" in herramientas:
            calculados = emitir.valores_calculados(base, 2027, 2)
            assert ("calc.grupos_mes" in calculados) == ("grupos" in herramientas)
        _borrar(ventana)


def test_el_dialogo_agrega_y_quita_lo_que_depende(base, app):
    dialogo = DialogoPrograma(None, base, None)
    assert dialogo.modelo.currentText() == "Curso sencillo" and not dialogo.con_minima.isChecked()
    assert not any("omputaci" in dialogo.modelo.itemText(i) for i in range(dialogo.modelo.count()))
    dialogo.herramientas["niveles"].click()
    assert dialogo.modelo.currentText() == PERSONALIZADO
    dialogo.herramientas["grupos"].click()
    assert dialogo.marcadas() == () and "También se quitó" in dialogo.nota.text()
    dialogo.herramientas["fotos"].click()
    assert dialogo.marcadas() == ("informe", "fotos") and dialogo.modelo.currentText() == PERSONALIZADO
    dialogo.herramientas["actividades"].click()
    assert dialogo.modelo.currentText().startswith("Varias actividades")
    dialogo.herramientas["edades"].click()
    assert "grupos" in dialogo.marcadas()
    dialogo.nombre.setText("Costura")
    dialogo.oficina.setEditText("Oficina de la Mujer")
    dialogo.con_minima.click()
    dialogo.minima.setValue(18)
    dialogo.sin_aviso.setCurrentIndex(2)
    dialogo.limite.setCurrentIndex(0)  # febrero, antes que el mes sin aviso
    dialogo.guardar()
    assert not dialogo.error.isHidden() and dialogo.hojas.currentIndex() == 1
    dialogo.limite.setCurrentIndex(dialogo.limite.findData(13))
    dialogo.guardar()
    nuevo = programas.todos(base)[-1]
    assert nuevo.parametros.edad_minima == 18 and nuevo.en_este_equipo


def test_la_primera_vez_no_se_ve_ningun_programa(base, app):
    for p in programas.todos(base):
        programas.mostrar_en_este_equipo(base, p.id, False)
    elegir_programa(base)
    ventana = VentanaPrincipal(base)
    menu = lambda: [b.text() for b in ventana._zona.widget().findChildren(QPushButton)]  # noqa: E731
    assert menu() == ["Inicio", "Personas", "Actividades", "Informes mensuales", "Documentos", "Proyectos", "Respaldos", "Ajustes"]
    ventana.ir_a("Personas")
    ventana.pagina("Personas").abrir_ficha("")
    ventana.ir_a("Inicio")
    inicio = ventana.pagina("Inicio")
    assert not inicio._elegir.isHidden()
    cecmert = next(p for p in programas.todos(base) if p.nombre == "CECMERT")
    inicio.casillas[cecmert.id].click()
    inicio.mostrar_marcados()
    assert menu()[:4] == ["Inicio", "Personas", "CECMERT  ▾", "Grupos"] and base.programa_id == cecmert.id
    assert inicio._elegir.isHidden() and len(programas.de_este_equipo(base)) == 1


def test_datos_de_otro_equipo_llegan_con_los_programas_ocultos(base):
    assert not reconocer_equipo(base) and not reconocer_equipo(base)
    assert len(programas.de_este_equipo(base)) == 2
    rutas.archivo_de_equipo().write_text("otro equipo", encoding="utf-8")
    assert reconocer_equipo(base) and base.instalacion() == "otro equipo"
    assert programas.de_este_equipo(base) == [] and not reconocer_equipo(base)


# --- Grupos ---


def crear(base, nombre, nacimiento, **datos):
    return personas.guardar(base, None, {"nombres": nombre, "apellidos": "Zeta", "nacimiento": nacimiento, **datos}, {})


def test_inscribir_a_varias_a_la_vez(base, app, monkeypatch):
    l1 = grupo(base, "L3")
    ana, luis = crear(base, "Ana", "2010-01-01"), crear(base, "Luis", "2013-06-01")
    nino = crear(base, "Beto", "2013-11-20")
    dentro = grupos.inscritos(base, l1.id)[0]["id"]
    otra = grupos.inscritos(base, grupo(base, "L2").id)[0]["id"]
    ventana = DialogoInscribir(None, base, l1, 2027)
    assert not ventana.inscribir.isEnabled()
    ventana.barra.buscador.setText("zeta")
    ventana.buscar()
    assert ventana.tabla.rowCount() == 3
    ventana.tabla.marcar_visibles()
    assert set(ventana.elegidas) == {ana, luis}               # el menor no se puede marcar
    fila = ventana.tabla._claves.index(nino)
    assert ventana.tabla.item(fila, 2).text() == "No se puede inscribir: cumple 14 años en noviembre de 2027"
    ventana.barra.limpiar()
    fila = ventana.tabla._claves.index(dentro)
    ventana.tabla.marcar([dentro, otra])
    assert ventana.tabla.item(fila, 2).text() == "Ya está inscrita en este grupo"
    assert set(ventana.elegidas) == {ana, luis, otra}         # lo marcado antes de filtrar sigue
    assert ventana.inscribir.text() == "Inscribir a 3 personas"

    monkeypatch.setattr(acciones, "preguntar", lambda *a, **k: "Cambiar a L3")
    assert acciones.inscribir_varias(None, base, [*ventana.elegidas, nino], l1) == (3, 1)
    assert {ana, luis, otra} <= {p["id"] for p in grupos.inscritos(base, l1.id)}
    with pytest.raises(grupos.EdadNoPermitida):
        grupos.inscribir(base, nino, l1.id, HOY)

    # Y se quitan varias a la vez.
    pagina = pantalla_grupos.PaginaGrupos(base)
    pagina.al_mostrar()
    pagina.tabla.selectRow(next(n for n, g in enumerate(pagina._grupos) if g.codigo == "L3"))
    pagina.inscritos.marcar([ana, luis])
    assert pagina.inscritos.item(pagina.inscritos._claves.index(luis), 7).text() == "Cumple 14 años en junio de 2027"
    monkeypatch.setattr(pantalla_grupos, "pedir_texto", lambda *a, **k: "Fue un error")
    pagina._al_quitar()
    assert not {ana, luis} & {p["id"] for p in grupos.inscritos(base, l1.id)}


def test_filtros_y_orden(base):
    todas = personas.buscar(base)
    nombres = lambda orden="nombre", **elegidos: [  # noqa: E731
        p.nombre for p in filtros.aplicar(todas, elegidos, orden, HOY)]
    l1 = grupo(base, "L1")
    assert len(nombres(grupo=[("grupo", l1.id)])) == 30 and nombres(situacion=["sin"]) == []
    assert len(nombres(grupo=[("programa", base.programa_id)])) == 222
    assert sum(len(nombres(edad=[rango])) for _, rango in filtros.FILTROS["edad"].opciones(base)) == 222
    assert len(nombres(falta=["telefono"])) == 222
    crear(base, "Una", "2009-01-01", telefono="5555-1234", municipio="Esquipulas")
    crear(base, "Dos", "2011-01-01", encargado="X", encargado_telefono="55551234")
    todas = personas.buscar(base)
    assert set(nombres("telefono")[:2]) == {"Zeta, Una", "Zeta, Dos"}
    assert nombres(municipio=["Esquipulas"], sexo=[]) == ["Zeta, Una"]
    edades = [p.nacimiento for p in filtros.aplicar(todas, {}, "mayor", HOY)]
    assert edades == sorted(edades)
    for orden in filtros.ORDENES:
        assert len(nombres(orden)) == 224
    assert any(nombre.endswith("L1 (2027)") for nombre, _ in filtros.grupos_para_filtrar(base))


def test_el_grupo_llena_el_encabezado_de_la_planilla(base, app):
    dialogo = DialogoGrupo(None, base, 2027, None)
    dialogo.codigo.setText("S1")
    dialogo.nivel.setEditText("Único")
    dialogo.dia.setCurrentIndex(5)
    dialogo.desde.setEditText("11 am")
    dialogo.hasta.setEditText("1 pm")
    dialogo.inicio.setText("1/2/27")
    dialogo.fin.setText("31/3/27")
    dialogo.municipio.setEditText("Camotán")
    dialogo.duracion.setCurrentIndex(dialogo.duracion.findData("curso"))
    assert "8 sesiones y 16 horas" in dialogo._calculada.text()
    dialogo.contar.setChecked(False)
    dialogo.hombres.setValue(12)
    dialogo.mujeres.setValue(13)
    dialogo.guardar()
    assert dialogo.error.isHidden()
    hecho = emitir.emitir_planilla(base, grupo(base, "S1"), 2027, 2)
    p = Paquete(hecho.archivo)
    leidas = {c: celda(p, HOJA, c) for c in ("C4", "F4", "C6", "L3", "M3", "L6", "M6", "S4", "S5", "U3")}
    assert leidas == {"C4": "X", "F4": "X", "C6": "16 horas", "L3": "12", "M3": "13", "L6": "8", "M6": "8",
                      "S4": "Camotán", "S5": "Chiquimula", "U3": "11:00 a 1:00"}
    # Al cambiarlo, se ve lo guardado y se puede escribir la duración.
    otra = DialogoGrupo(None, base, 2027, grupo(base, "S1"))
    assert (otra.desde.currentText(), otra.hombres.value(), otra.contar.isChecked()) == ("11:00 a. m.", 12, False)
    otra.duracion.setCurrentIndex(otra.duracion.findData("escrita"))
    otra.semanas.setValue(10)
    otra.horas.setValue(40)
    otra.guardar()
    p = Paquete(emitir.emitir_planilla(base, grupo(base, "S1"), 2027, 3).archivo)
    assert (celda(p, HOJA, "L6"), celda(p, HOJA, "M6"), celda(p, HOJA, "C6")) == ("10", "", "40 horas")
    otra.fin.setText("1/1/27")
    otra.guardar()
    assert otra.error.text() == "El último día del curso debe ser posterior al primero."


# --- Escribir ---


def test_la_fecha_se_completa_sola(app):
    campo = Fecha()
    campo.setText("1/1/26")
    assert campo.ayuda.text().startswith("Se guardará como 01/01/2026")
    campo.editingFinished.emit()
    assert campo.text() == "01/01/2026"
    campo.setText("31/2/2010")
    campo.editingFinished.emit()
    assert campo.text() == "31/2/2010" and "no es válida" in campo.ayuda.text()  # lo mal escrito no se borra


def test_arrastrar_mueve_el_texto(app):
    uno, otro = Campo("Pérez López"), Campo()
    assert uno.dragEnabled()
    uno.setSelection(0, 5)
    clic, boton = QPointF(12, 12), Qt.MouseButton.LeftButton
    uno.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, clic, clic, boton, boton, Qt.KeyboardModifier.NoModifier))
    uno.deselect()  # Qt lo hace a veces durante el arrastre
    otro.setText("Pérez")
    escritura._quitar_de(uno, otro, "Pérez")
    assert uno.text() == " López"
    uno.undo()
    assert uno.text() == "Pérez López"


def test_ortografia(base, app, monkeypatch):
    monkeypatch.setattr("cmc.tareas.ortografia._leido", None)  # como al abrir el programa
    corrector = Corrector(base)
    assert corrector.errores("haiga") == []  # mientras carga no marca nada
    corrector.esperar()
    texto = "Los alumnos de Esquipulas hisieron la práctica en el CECMERT con Wendy. Entregándoselo a tiempo."
    assert [texto[i:i + n] for i, n in corrector.errores(texto)] == ["hisieron"]
    assert "hicieron" in corrector.sugerir("hisieron")
    corrector.agregar("Hisieron")
    otro = Corrector(base)
    otro.esperar()
    assert otro.errores(texto) == []


def test_corregir_desde_el_menu(base, app):
    campo = Redaccion(base)
    campo._corrector.esperar()
    campo.setPlainText("Buena capasitación hoy")
    cursor = campo.textCursor()
    cursor.setPosition(8)
    acciones_ = campo.menu_en(cursor).actions()
    next(a for a in acciones_ if a.text() == "Cambiar por «capacitación»").trigger()
    assert campo.toPlainText() == "Buena capacitación hoy"


def test_siempre_pregunta_quien_es(base, app, monkeypatch):
    responsables.agregar(base, "Ana Pérez")
    dialogo = DialogoQuien(base, None)
    dialogo.entrar()
    assert base.responsable_id is None and dialogo.result() == 0  # nadie sale elegido
    dialogo.lista.selectRow(0)
    dialogo.entrar()
    assert base.responsable_id and dialogo.result() == 1
    monkeypatch.setattr(DialogoQuien, "exec", lambda d: 0)
    assert not elegir_responsable(base, None)


def test_nada_se_abre_como_ventana_suelta(base, app):
    """Un control que se muestra antes de colocarlo aparece un instante como otra ventana."""
    sueltas = []

    class Vigia(QObject):
        def eventFilter(self, objeto, evento):
            if evento.type() == QEvent.Type.Show and isinstance(objeto, QWidget) and objeto.isWindow():
                sueltas.append(type(objeto).__name__)
            return False

    vigia = Vigia()
    app.installEventFilter(vigia)
    try:
        ventana = VentanaPrincipal(base)
        for clave in (*programas.leer(base).paginas, "Inicio", "Personas", "Programas", "Respaldos", "Ajustes"):
            ventana.ir_a(clave)
        ventana.pagina("Personas").abrir_ficha(personas.buscar(base)[0].id)
        dialogos = [DialogoPrograma(None, base, None), DialogoPrograma(None, base, programas.leer(base)),
                    DialogoGrupo(None, base, 2027, None), DialogoGrupo(None, base, 2027, grupo(base, "L1")),
                    DialogoInscribir(None, base, grupo(base, "L1"), 2027), DialogoQuien(base, None)]
    finally:
        app.removeEventFilter(vigia)
    assert sueltas == [] and dialogos
    _borrar(ventana, *dialogos)

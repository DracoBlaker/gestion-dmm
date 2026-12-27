"""Versión 0.12.0: apariencia, comodidad y recuperación."""

import csv
import hashlib
import json
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from cmc import VERSION, rutas
from cmc.datos import actividades, borradores, consultas, grupos, personas, programas
from cmc.datos.actividades import Actividad, Fecha, Publico
from cmc.datos.buscar import buscar
from cmc.datos.preferencias import PREFERENCIAS
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.pantallas import logotipo
from cmc.pantallas import actividad as pantalla_actividad, apariencia, atajos, novedades, telefonos as pantalla_telefonos, temas
from cmc.pantallas.controles import LLENO
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.grupos import INSCRITOS, DialogoGrupo
from cmc.pantallas.menu import ANGOSTO
from cmc.pantallas.preparar import DialogoPreparar
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.reglas.orden import clave_de_orden
from cmc.reglas.telefonos import para_llamar
from cmc.tareas import actualizar, mes as tareas, telefonos
from test_pantalla_actividades import imagen


@pytest.fixture
def ventana(base, app):
    borradores.ABIERTOS.clear()
    v = VentanaPrincipal(base)
    v.resize(1160, 780)
    v.show()
    yield v
    v._vigia.stop()
    v.hide()
    v.deleteLater()  # si no, cada ventana abierta hace más lentas las pruebas siguientes
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    PREFERENCIAS.base = None
    apariencia.aplicar()


# --- Apariencia ---


def _luz(color: str) -> float:
    partes = [int(color[n:n + 2], 16) / 255 for n in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= .03928 else ((p + .055) / 1.055) ** 2.4 for p in partes)
    return .2126 * r + .7152 * g + .0722 * b


def contraste(uno: str, otro: str) -> float:
    clara, oscura = sorted((_luz(uno), _luz(otro)), reverse=True)
    return (clara + .05) / (oscura + .05)


@pytest.mark.parametrize("clave", temas.TEMAS)
def test_en_todos_los_temas_se_lee_bien(clave):
    c = temas.TEMAS[clave].colores
    for letra, fondo in (
            ("tinta", "fondo"), ("tinta", "papel"), ("tinta", "renglon"), ("tinta", "elegido"), ("tinta", "aviso"), ("tinta", "rojo_claro"),
            ("tinta", "varios"), ("tinta", "anulada"), ("tinta", "sobre"), ("tinta", "suave_fondo"), ("suave", "fondo"), ("suave", "papel"), ("suave", "cabecera"),
            ("accion", "papel"), ("accion", "fondo"), ("fuerte", "papel"), ("fuerte", "elegido"), ("sobre_accion", "accion"), ("sobre_accion", "accion_sobre"),
            ("rojo", "papel"), ("rojo", "rojo_claro"), ("verde", "verde_claro"), ("aviso_tinta", "aviso"), ("sobre_verde", "verde"),
            ("menu_texto", "menu"), ("menu_texto", "menu_sobre"), ("menu_titulo", "menu"), ("menu_rotulo", "menu"), ("menu_elegido_texto", "menu_elegido")):
        assert contraste(c[letra], c[fondo]) >= 4.5, f"{letra} sobre {fondo}: {contraste(c[letra], c[fondo]):.2f}"
    assert contraste(c["borde"], c["papel"]) >= 3


def test_todos_los_temas_tienen_los_mismos_colores():
    nombres = {frozenset(t.colores) for t in temas.TEMAS.values()}
    assert len(nombres) == 1 and temas.cual("equipo", True) == "oscuro" and temas.cual("equipo", False) == "claro"


def test_elegir_tema_letra_y_renglones(ventana, base):
    ventana.ir_a("Ajustes")
    pagina = ventana.pagina("Ajustes").apariencia
    pagina.elegir_tema("oscuro_morado")
    assert ASPECTO.tema == "oscuro_morado" and temas.TEMAS["oscuro_morado"].colores["fondo"] in QApplication.instance().styleSheet()
    ventana.ir_a("grupos")
    tabla = ventana.pagina("grupos").tabla
    antes = tabla.rowHeight(0)
    ventana.ir_a("Ajustes")
    pagina.letra.poner("muy grande")
    pagina.renglones.poner("amplios")
    assert ASPECTO.letra == "muy grande" and tabla.rowHeight(0) > antes
    assert PREFERENCIAS.leer("tema") == "oscuro_morado"  # se guarda en este equipo


def test_menu_se_encoge_y_se_fija(ventana):
    assert ventana.menu.width() == ANGOSTO and ventana._lugar_del_menu.width() == ANGOSTO
    ventana.menu.abrir(True)                              # al poner el ratón, la pantalla se corre y no queda tapada
    assert ventana.menu.width() == ventana.menu.ancho == ventana._lugar_del_menu.width()
    ventana.menu.abrir(False)
    assert ventana._lugar_del_menu.width() == ANGOSTO
    ventana.menu.abrir(True)
    ventana.menu._al_fijar()
    ventana.menu.abrir(False)
    assert ventana.menu.abierto and ventana._lugar_del_menu.width() == ventana.menu.ancho


def test_logotipo(ventana, tmp_path):
    ventana.ir_a("Ajustes")
    ventana.pagina("Ajustes").logotipo.poner(imagen(tmp_path, "logo.png"))
    assert not ventana.pagina("Inicio")._logo.isHidden() and not ventana.pagina("Inicio")._logo.pixmap().isNull()
    ventana.pagina("Ajustes").logotipo.opciones._grupo.buttons()[2].click()   # solo el del programa
    assert ventana.pagina("Inicio")._logo.isHidden()
    ventana.pagina("Ajustes").logotipo.opciones._grupo.buttons()[0].click()   # el de la Municipalidad, que es el de siempre
    assert not ventana.pagina("Inicio")._logo.isHidden() and logotipo.elegido(ventana._base) == logotipo.MUNICIPAL


def test_columnas_se_recuerdan(ventana, base):
    ventana.ir_a("Personas")
    tabla = ventana.pagina("Personas").lista.tabla
    tabla.columnas.recordar(0, 333)
    ventana.close()
    otra = VentanaPrincipal(base)
    otra.ir_a("Personas")
    assert otra.pagina("Personas").lista.tabla.columnWidth(0) == 333
    otra.pagina("Personas").lista.tabla.columnas.restablecer()
    assert PREFERENCIAS.leer(tabla.columnas._clave) == {}
    otra.close()


# --- Inicio y el mes ---


def test_inicio_dice_como_va_el_mes_y_lo_prepara(ventana, base, monkeypatch):
    programa = programas.leer(base)
    inicio = ventana.pagina("Inicio")
    estado = tareas.estado(base, programa, 2027, 2)
    assert estado.con_clases and estado.sin_planilla == estado.con_clases and not estado.informe_creado
    ventana_mes = DialogoPreparar(inicio, base, programa, 2027, 2)
    assert ventana_mes.tabla.marcadas == {g.id for g in estado.con_clases} and ventana_mes.informe.isChecked()
    ventana_mes.juntas.poner(True)
    ventana_mes.aceptar()
    assert ventana_mes.resumen == "Se creó: 1 archivo de planillas y el informe"
    estado = tareas.estado(base, programa, 2027, 2)
    assert not estado.sin_planilla and estado.informe_creado
    assert not DialogoPreparar(inicio, base, programa, 2027, 2).informe.isChecked()
    ventana.ir_a("Inicio")
    dichos = [x.text() for x in inicio.findChildren(type(inicio._respaldo), "etiqueta") if not x.isHidden()]
    assert "Informe creado" in dichos and f"Planillas creadas: {len(estado.con_clases)} de {len(estado.con_clases)}" in dichos


def test_traer_lo_del_mes_anterior(ventana, base):
    consultas.guardar_borrador(base, 2027, 1, {"narr.logros": "Lo de enero"})
    ventana.ir_a("informe")
    pagina = ventana.pagina("informe")
    etiqueta = next(e for e in pagina.vacios())
    consultas.guardar_borrador(base, 2027, 1, {etiqueta: "Lo de enero"})
    pagina._ofrecer_anterior()
    assert pagina._traer.text() == "Llenar lo vacío con lo de enero de 2027"
    pagina.traer_anterior()
    assert pagina._escrito_en(etiqueta) == "Lo de enero"
    pagina._hecho.deshacer.click()
    assert pagina._escrito_en(etiqueta) == ""


# --- Recuperar lo que no se guardó ---


def test_una_actividad_vuelve_despues_de_un_apagon(ventana, base, monkeypatch):
    a = Actividad("Taller", "x", base.programa_id, total=9, fechas=[Fecha(date(2027, 2, 3), lugar="Salón")])
    actividades.guardar(base, a)
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    pagina.abrir_actividad(a.id)
    pagina.editor.titulo.setText("Taller de costura")
    pagina.editor.anotar_borrador()
    assert not ventana.pagina("Inicio").hay_por_recuperar()  # se está escribiendo ahora mismo
    borradores.ABIERTOS.clear()                              # como si el equipo se hubiera apagado
    PREFERENCIAS.guardar("ultima vez", {"pantalla": ["Ajustes", ""]})

    otra = VentanaPrincipal(base)
    inicio = otra.pagina("Inicio")
    assert otra._actual == "Inicio" and not inicio._recuperar.isHidden()
    seguir = next(b for b in inicio._recuperar.findChildren(QPushButton) if b.text() == "Continuar")
    seguir.click()
    editor = otra.pagina("actividades").editor
    assert editor.titulo.text() == "Taller de costura" and editor.sin_guardar() and editor.a.fechas[0].lugar == "Salón"
    assert editor.guardar() and actividades.leer(base, a.id).titulo == "Taller de costura"
    assert borradores.por_recuperar(base) == [] and not base.filas("SELECT 1 FROM configuracion WHERE clave LIKE 'borrador actividad%'")
    otra.close()


def test_descartar_lo_que_no_se_guardo(ventana, base, monkeypatch):
    borradores.anotar(base, "uno", Actividad("Jornada", publicos=[Publico("Vecinos", mujeres=3)]))
    ventana.ir_a("Inicio")
    inicio = ventana.pagina("Inicio")
    next(b for b in inicio._recuperar.findChildren(QPushButton) if b.text() == "Descartar").click()
    assert inicio._recuperar.isHidden()
    inicio._hecho.deshacer.click()
    assert not inicio._recuperar.isHidden() and borradores.por_recuperar(base)[0].actividad.publicos[0].mujeres == 3


def test_deshacer_dentro_de_una_actividad(ventana, base):
    a = Actividad("Taller", "x", base.programa_id, fechas=[Fecha(date(2027, 2, 3), lugar="A"), Fecha(date(2027, 2, 4), lugar="B")])
    actividades.guardar(base, a)
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    pagina.abrir_actividad(a.id)
    pagina.editor.fechas.selectRow(1)
    next(b for b in pagina.editor.findChildren(QPushButton) if b.text().startswith("Quitar") and b.isEnabled()).click()
    assert len(pagina.editor.a.fechas) == 1
    pagina._hecho.deshacer.click()
    assert [f.lugar for f in pagina.editor.a.fechas] == ["A", "B"] and not pagina.editor.sin_guardar()


# --- Listas ---


def test_ordenar_con_el_encabezado(ventana, base):
    ventana.ir_a("grupos")
    pagina = ventana.pagina("grupos")
    leer = lambda c: [pagina.tabla.item(n, c).text() for n in range(pagina.tabla.rowCount())]  # noqa: E731
    antes = leer(0)
    tocar = pagina.tabla.horizontalHeader().sectionClicked.emit
    tocar(INSCRITOS)
    cuentas = [int(x.split()[0]) for x in leer(INSCRITOS)]
    assert cuentas == sorted(cuentas) and [g.codigo for g in pagina._grupos] == leer(0)
    tocar(INSCRITOS)
    assert [int(x.split()[0]) for x in leer(INSCRITOS)] == sorted(cuentas, reverse=True)
    tocar(INSCRITOS)
    assert leer(0) == antes
    ventana.ir_a("Personas")
    lista = ventana.pagina("Personas").lista
    lista.tabla.horizontalHeader().sectionClicked.emit(1)
    fechas = [p.nacimiento for p in lista._personas if p.nacimiento]
    assert fechas == sorted(fechas)
    lista.barra.orden.setCurrentIndex(1)
    assert lista.tabla.orden is None


def test_clave_de_orden():
    en = lambda *t: sorted(t, key=clave_de_orden)  # noqa: E731
    assert en("10", "9", "2 de 30") == ["2 de 30", "9", "10"] and en("03/02/2027", "10/01/2027") == ["10/01/2027", "03/02/2027"]
    assert en("Zoila", "ábaco", "Beto") == ["ábaco", "Beto", "Zoila"] and clave_de_orden("") is None


def test_barra_de_ocupacion(ventana):
    ventana.ir_a("grupos")
    pagina = ventana.pagina("grupos")
    con_cupo = [n for n, g in enumerate(pagina._grupos) if g.cupo]
    celda = pagina.tabla.item(con_cupo[0], INSCRITOS)
    assert " de " in celda.text() and celda.toolTip() == celda.text() and 0 <= celda.data(LLENO) <= 1.5


def test_filtros_de_actividades_se_juntan_y_se_limpian(ventana, base):
    for titulo, dia, lugar, tipo in (("Uno", date(2027, 2, 3), "Salón", "Vecinos"), ("Dos", date(2027, 3, 3), "Salón", "Maestros"),
                                     ("Tres", date(2026, 3, 3), "Parque", "Vecinos")):
        actividades.guardar(base, Actividad(titulo, "x", base.programa_id, fechas=[Fecha(dia, lugar=lugar)], publicos=[Publico(tipo, mujeres=1)]))
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    vistas = lambda: {a.titulo for a in pagina._vistas}  # noqa: E731
    f = pagina.filtros.filtros
    assert "programa" not in f and vistas() == {"Uno", "Dos", "Tres"} and pagina.filtros.quitar.isHidden()
    f["mes"].elegir(2, 3)
    f["lugar"].elegir("Salón")
    assert vistas() == {"Uno", "Dos"}
    f["publico"].elegir("Maestros")
    assert vistas() == {"Dos"}
    ventana._recordar_donde_se_quedo()
    pagina.filtros.quitar.click()
    assert vistas() == {"Uno", "Dos", "Tres"}
    f["anio"].elegir(2026)
    f["mes"].elegir(2)
    assert vistas() == set()                                 # febrero de 2026, no «algo de 2026 y algo de un febrero»
    otra = VentanaPrincipal(base)                            # los filtros vuelven con la siguiente vez
    otra.ir_a("actividades")
    assert {a.titulo for a in otra.pagina("actividades")._vistas} == {"Dos"}
    otra._vigia.stop()


def test_tarjetas_con_foto(ventana, base, tmp_path):
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    pagina.abrir_actividad(None)
    pagina.editor.titulo.setText("Con foto")
    pagina.editor.descripcion.setPlainText("x")
    pagina.editor.total.setText("5")
    pagina.editor.adjuntar([imagen(tmp_path, "a.png")], "foto", None)
    assert pagina.editor.guardar()
    pagina.volver()
    pagina.vista.poner("tarjetas")
    QApplication.processEvents()
    assert pagina.tarjetas.isVisible() and not pagina.tabla.isVisible() and pagina.tarjetas.count() == 1
    assert "Con foto" in pagina.tarjetas.item(0).text() and len(pagina.tarjetas._miniaturas) == 1
    pagina.tarjetas.itemDoubleClicked.emit(pagina.tarjetas.item(0))
    assert not pagina.editor.isHidden() and pagina.editor.titulo.text() == "Con foto"


# --- Duplicar y deshacer ---


def test_duplicar_actividad_y_grupo(ventana, base, monkeypatch):
    a = Actividad("Taller", "De costura", base.programa_id, total=20, fechas=[Fecha(date(2027, 2, 3), lugar="Salón", personas=20)],
                  publicos=[Publico("Vecinos", mujeres=20)])
    actividades.guardar(base, a)
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    propuestas = []
    monkeypatch.setattr(pantalla_actividad.DialogoFecha, "exec", lambda v: propuestas.append(v.formulario.isRowVisible(v.lugar)) or False)
    pagina._duplicar.click()
    e = pagina.editor
    assert e.titulo.text() == "Taller" and not e.a.id and not e.a.fechas and e.a.total is None and propuestas == [False] and e.a.lugar == "Salón"
    assert [(p.tipo, p.mujeres) for p in e.a.publicos] == [("Vecinos", None)] and e.sin_guardar()
    ventana.ir_a("grupos")
    pagina = ventana.pagina("grupos")
    otro = pagina.elegido()
    dialogo = DialogoGrupo(pagina, base, otro.anio, None, otro)
    assert dialogo.codigo.text() == "" and dialogo.lugar.currentText() == otro.lugar and dialogo.dia.currentData() == otro.dia_semana
    dialogo.codigo.setText("Copia")
    dialogo.guardar()
    pagina.al_mostrar()
    nuevo = next(g for g in pagina._grupos if g.id == dialogo.guardado)
    assert nuevo.id != otro.id and nuevo.cupo == otro.cupo and grupos.inscritos(base, nuevo.id) == []
    e._original = None


def test_deshacer_quitar_del_grupo_y_anular(ventana, base, monkeypatch):
    monkeypatch.setattr("cmc.pantallas.grupos.pedir_texto", lambda *a, **k: "Error")
    monkeypatch.setattr("cmc.pantallas.acciones.pedir_texto", lambda *a, **k: "Error")
    ventana.ir_a("grupos")
    pagina = ventana.pagina("grupos")
    ids = [p["id"] for p in pagina._inscritos[:2]]
    antes = len(pagina._inscritos)
    pagina._quitar_a(ids)
    assert len(pagina._inscritos) == antes - 2
    pagina._hecho.deshacer.click()
    assert len(pagina._inscritos) == antes and pagina._hecho.text() == "✓  Se deshizo el cambio"
    pagina._quitar_a(ids[:1])
    grupos.inscribir(base, ids[0], pagina.elegido().id, date(2027, 2, 1))
    pagina._hecho.deshacer.click()                           # ya se había inscrito otra vez: no queda repetida
    assert len(pagina._inscritos) == antes and "Ya no se puede" in pagina._hecho.text()
    ventana.ir_a("Personas")
    personas_ = ventana.pagina("Personas")
    cuantas = len(personas_.lista._personas)
    personas_.lista.tabla.marcar([p.id for p in personas_.lista._personas[:2]])
    personas_.lista.anular()
    assert len(personas_.lista._personas) == cuantas - 2
    personas_._hecho.deshacer.click()
    assert len(personas_.lista._personas) == cuantas


# --- Buscar, atajos y moverse ---


def test_buscador_general(ventana, base):
    p = personas.buscar(base)[0]
    assert buscar(base, p.nombre)[0].que == p.id
    actividades.guardar(base, Actividad("Feria de la salud", programa_id=base.programa_id))
    assert [h.clase for h in buscar(base, "feria salud")] == ["actividad"] and buscar(base, "zzz") == []
    grupo = consultas.grupos(base, 2027)[0]
    assert any(h.que == grupo.id for h in buscar(base, grupo.codigo))


def test_ficha_siguiente_y_anterior(ventana):
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")
    ids = pagina.lista.en_la_lista()
    pagina.abrir_ficha(ids[0])
    assert pagina.ficha._lugar.text() == f"1 de {len(ids)}" and not pagina.ficha.anterior.isEnabled()
    ventana.al_atajo("siguiente")
    assert pagina.ficha.persona_id == ids[1] and pagina.ficha.anterior.isEnabled()
    pagina.abrir_ficha("")
    assert pagina.ficha.siguiente.isHidden()


def test_cada_boton_dice_su_atajo(ventana):
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")
    assert "(Ctrl+N)" in pagina._encabezado.itemAt(pagina._encabezado.count() - 1).widget().toolTip() and "(Ctrl+P)" in pagina.lista._imprimir.toolTip()
    ventana.al_atajo("crear")
    assert not pagina.ficha.isHidden()
    assert len({t for teclas, _ in atajos.ATAJOS.values() for t in teclas}) == sum(len(t) for t, _ in atajos.ATAJOS.values())


def test_abre_donde_se_quedo(ventana, base):
    ventana.ir_a("planilla")
    ventana.resize(1010, 700)
    ventana.close()
    otra = VentanaPrincipal(base)
    assert otra._actual == "planilla" and otra.width() == min(1010, otra.screen().availableGeometry().width()) or otra.width() == 900
    otra.close()


# --- Llevar los datos a otra parte ---


def test_exportar_a_excel(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    destino = tmp_path / "lista.xlsx"
    escribir_hoja(destino, [("Grupo L1/A", "8 a 10", ["Nombre", "DPI"], [("Ñandú & <b>", "0123456789012"), ("Beto", "")]),
                            ("Grupo L1/A", "", ["Nombre"], [])])
    libro = openpyxl.load_workbook(destino)
    assert libro.sheetnames == ["Grupo L1 A", "Grupo L1 A (2)"]
    assert [c.value for c in libro["Grupo L1 A"][5]] == ["Ñandú & <b>", "0123456789012"]
    assert ZipFile(destino).testzip() is None and not list(tmp_path.glob("*.parcial"))


@pytest.mark.parametrize("escrito, sale", [
    ("5555 1234", "+50255551234"), ("5555-1234 / 2222 3333", "+50255551234"), ("55551234 22223333", "+50255551234"),
    ("+502 5555 1234", "+50255551234"), ("502 55551234", "+50255551234"), ("(503) 7777-8888", "+50377778888"), ("555", ""), ("", ""), (None, "")])
def test_telefono_para_llamar(escrito, sale):
    assert para_llamar(escrito) == sale


def test_telefonos_para_whatsapp(base, app, tmp_path, monkeypatch):
    menor = personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Prueba", "nacimiento": f"{date.today().year - 10}-01-01",
                                          "telefono": "11112222", "encargado": "Ana Prueba", "encargado_telefono": "5555 1234"}, {})
    hermano = personas.guardar(base, None, {"nombres": "Yago", "apellidos": "Prueba", "nacimiento": f"{date.today().year - 12}-01-01",
                                            "encargado": "Ana Prueba", "encargado_telefono": "5555-1234"}, {})
    mayor = personas.guardar(base, None, {"nombres": "Ximena", "apellidos": "Prueba", "nacimiento": "1990-01-01", "telefono": "44443333"}, {})
    assert [c.telefono for c in telefonos.reunir(base, [menor, hermano, mayor])] == ["+50211112222", "", "+50244443333"]   # el suyo
    contactos = telefonos.reunir(base, [menor, hermano, mayor], "segun_edad")
    assert [(c.nombre, c.telefono) for c in contactos] == [("Ana Prueba", "+50255551234"), ("Ana Prueba", "+50255551234"), (contactos[2].persona, "+50244443333")]
    assert telefonos.guardar_para_google(tmp_path / "c.csv", contactos, "CMC  L1") == 2
    filas = list(csv.DictReader(open(tmp_path / "c.csv", encoding="utf-8")))
    assert all(f["First Name"].startswith("CMC L1 ") and f["Labels"] == "CMC L1" for f in filas) and "Yago" in filas[0]["First Name"]
    ventana = pantalla_telefonos.DialogoTelefonos(None, base, [("Todas", [menor, mayor])], "CMC L1")
    assert ventana.tabla.item(1, 1).text() == "+50244443333" and ventana.tabla.item(0, 0).text().endswith("Prueba, Zoila")
    destino = tmp_path / "t.xlsx"
    monkeypatch.setattr(pantalla_telefonos, "elegir_destino", lambda *_: destino)
    abiertos = []
    monkeypatch.setattr(pantalla_telefonos, "abrir", abiertos.append)
    codigo = ventana.comienzo.itemText(ventana.comienzo.count() - 1)
    ventana.comienzo.setEditText(codigo)
    ventana.exportar.click()
    assert abiertos == [destino] and destino.exists() and "«t.xlsx»" in ventana._dicho.text()
    assert [(una.prefijo, una.ids) for una in telefonos.exportadas(base)] == [(codigo, [menor, mayor])]
    otra = pantalla_telefonos.DialogoTelefonos(None, base, [("Todas", [hermano])], "CMC L1")   # ese código dice después de quiénes era
    otra._antes.setCurrentIndex(1)
    assert [c.persona_id for c in otra.contactos] == [menor, mayor]
    ventana.anotar.click()
    assert personas.leer(base, menor)["en_grupo_whatsapp"] == 1 and not ventana.anotar.isEnabled()
    ventana.faltan.setChecked(True)
    assert ventana.contactos == [] and not ventana.exportar.isEnabled()


# --- Novedades ---


def test_novedades_solo_una_vez_por_version(base, app):
    base.ejecutar("DELETE FROM responsable")
    assert not novedades.por_mostrar(base)                   # instalación nueva: no hay nada anterior que comparar
    base.insertar("responsable", nombre="Ana Pérez")
    assert novedades.por_mostrar(base)
    novedades.anotar_vistas(base)
    assert not novedades.por_mostrar(base)                   # la misma versión instalada otra vez
    consultas.guardar_configuracion(base, novedades.CLAVE, "0.0.1")
    assert novedades.por_mostrar(base)
    ventana = novedades.DialogoNovedades(None)
    assert VERSION in ventana.findChild(QLabel, "titulo").text()


# --- Actualizaciones ---


@pytest.fixture
def publicado(monkeypatch):
    """Un GitHub de mentira en este mismo equipo."""
    archivos, pedidos = {}, []

    class Responde(BaseHTTPRequestHandler):
        def do_GET(self):
            pedidos.append((self.path, self.headers["Authorization"]))
            nombre = self.path.split("/")[-1].split("?")[0]
            estado = 401 if self.headers["Authorization"] != "Bearer bueno" else 200 if nombre in archivos else 404
            self.send_response(estado)
            self.end_headers()
            self.wfile.write(archivos[nombre] if estado == 200 else b"{}")

        def log_message(self, *_):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Responde)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    monkeypatch.setattr(actualizar, "LUGAR", f"http://127.0.0.1:{servidor.server_port}/{{}}?ref=instaladores")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield archivos
    servidor.shutdown()
    servidor.server_close()


def _ultima(version: str, contenido: bytes) -> bytes:
    return json.dumps({"version": version, "archivo": "i.exe", "sha256": hashlib.sha256(contenido).hexdigest(), "novedades": ["Algo útil"]}).encode()


def test_buscar_y_descargar_una_version(publicado):
    publicado |= {"i.exe": b"instalador" * 90000, "ultima.json": _ultima("99.0.0", b"instalador" * 90000)}
    nueva = actualizar.buscar("bueno")
    assert nueva.version == "99.0.0" and nueva.novedades == ("Algo útil",)
    archivo = actualizar.descargar(nueva, "bueno")
    assert archivo.read_bytes() == publicado["i.exe"]
    publicado["i.exe"] = b"otra cosa"                        # no es el que se publicó: no se instala
    with pytest.raises(actualizar.NoSePudo, match="se borró"):
        actualizar.descargar(nueva, "bueno")
    assert not archivo.exists()
    publicado["ultima.json"] = _ultima(VERSION, b"")
    assert actualizar.buscar("bueno") is None
    publicado["ultima.json"] = _ultima("0.9.0", b"")         # 0.9 es anterior a 0.12
    assert actualizar.buscar("bueno") is None


def test_actualizar_explica_lo_que_falla(publicado, monkeypatch):
    with pytest.raises(actualizar.PermisoNoValido, match="no aceptó"):
        actualizar.buscar("malo")
    with pytest.raises(actualizar.PermisoNoValido, match="todavía no hay"):
        actualizar.buscar("bueno")
    publicado["ultima.json"] = b"<html>"
    with pytest.raises(actualizar.NoSePudo, match="no se entiende"):
        actualizar.buscar("bueno")
    monkeypatch.setattr(actualizar, "LUGAR", "http://127.0.0.1:9/{}")
    with pytest.raises(actualizar.NoSePudo, match="internet"):
        actualizar.buscar("bueno")


def test_actualizar_desde_ajustes(publicado, ventana, monkeypatch):
    publicado |= {"i.exe": b"x" * 99, "ultima.json": _ultima("99.0.0", b"x" * 99)}
    monkeypatch.setattr("cmc.pantallas.actualizar.confirmar", lambda *a, **k: True)
    version = ventana.pagina("Ajustes").version
    version._permiso = "bueno"
    version.buscar.click()
    for _ in range(100):
        QTest.qWait(20)
        if ventana.instalador:
            break
    assert ventana.instalador.read_bytes() == b"x" * 99 and not ventana.isVisible()


@pytest.mark.skipif(sys.platform != "win32", reason="lo cifra Windows")
def test_el_permiso_queda_cifrado(base):
    actualizar.guardar_permiso("github_pat_de_prueba")
    assert b"github_pat" not in actualizar._archivo_del_permiso().read_bytes()
    assert actualizar.leer_permiso() == "github_pat_de_prueba"
    actualizar.olvidar_permiso()
    assert actualizar.leer_permiso() == ""

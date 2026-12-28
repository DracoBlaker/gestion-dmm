"""Pruebas de la 0.13.0: planificar, completar uno por uno, informe con planillas, teléfonos, vista previa y Ajustes."""

import urllib.error
from datetime import date
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPdfWriter, QWheelEvent
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMenu, QPushButton, QVBoxLayout

from cmc import rutas
from cmc.datos import actividades, archivos, borradores, consultas, programas
from cmc.datos.actividades import Actividad, Adjunto, Fecha
from cmc.datos.preferencias import PREFERENCIAS
from cmc.documentos.informe import PUESTOS
from cmc.documentos.paquete import Paquete
from cmc.pantallas import apariencia, controles, listas, logotipo, marco
from cmc.pantallas.inicio import PaginaInicio
from cmc.pantallas.preparar import DialogoPreparar
from cmc.pantallas.vista import VistaPrevia
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.reglas import telefonos
from cmc.tareas import actualizar, comprobar, emitir, mes as tareas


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


def dibujo(carpeta, nombre: str):
    imagen = QImage(400, 300, QImage.Format.Format_RGB32)
    imagen.fill(QColor.fromHsv(sum(nombre.encode()) % 360, 200, 200))
    imagen.save(str(carpeta / nombre))
    return carpeta / nombre


def pdf(carpeta, nombre: str, hojas: int):
    escritor = QPdfWriter(str(carpeta / nombre))
    pintor = QPainter(escritor)
    for n in range(hojas):
        if n:
            escritor.newPage()
        pintor.drawText(500, 500, f"Hoja {n + 1}")
    pintor.end()
    return carpeta / nombre


def una(base, titulo="Taller", **datos) -> Actividad:
    a = Actividad(titulo, datos.pop("descripcion", "Se explicó algo."), base.programa_id, **datos)
    actividades.guardar(base, a)
    return a


# --- Planificar ---


def test_lo_planificado_no_entra_en_el_informe_hasta_confirmarlo(base):
    ayer, falta = date(2026, 1, 5), date(2100, 1, 5)
    vencida = una(base, "Jornada", planificada=True, clase="proyecto", fechas=[Fecha(ayer)])
    una(base, "Feria", planificada=True, fechas=[Fecha(falta)])
    estados = {a.titulo: (a.estado, a.faltan) for a in actividades.todas(base, base.programa_id)}
    assert estados["Jornada"] == ("Por confirmar", ()) and estados["Feria"] == ("Planificada", ())
    assert actividades.del_mes(base, base.programa_id, 2026, 1) == []
    vencida.planificada = False
    actividades.guardar(base, vencida)
    assert [d.actividad.titulo for d in actividades.del_mes(base, base.programa_id, 2026, 1)] == ["Jornada"]


def test_planificar_desde_el_calendario_del_resumen(ventana):
    ventana.ir_a("resumen")
    ventana.pagina("resumen").pide_planificar.emit(([date(2027, 3, 9)], "actividad"), ventana._base.programa_id)
    editor = ventana.pagina("actividades").editor
    assert ventana._actual == "actividades" and editor.planificada.valor() is True and editor.a.fechas[0].dia == date(2027, 3, 9)
    editor.titulo.setText("Feria de la mujer")
    assert editor.guardar()
    assert next(a for a in actividades.todas(ventana._base, ventana._base.programa_id) if a.titulo == "Feria de la mujer").planificada


# --- Informe ---


def test_el_informe_lleva_todas_las_fotos_y_las_planillas_de_cada_actividad(base, app, tmp_path):
    fotos = [archivos.agregar(base, dibujo(tmp_path, f"{n}.png")) for n in range(7)]
    hojas = archivos.agregar(base, pdf(tmp_path, "asistencia.pdf", 2))
    una(base, fechas=[Fecha(date(2027, 8, 5), lugar="Salón", personas=9)], adjuntos=[Adjunto("foto", f) for f in fotos] + [Adjunto("asistencia", hojas)])
    una(base, "Jornada", fechas=[Fecha(date(2027, 8, 6), lugar="Salón", personas=9)])
    hecho = emitir.emitir_informe(base, 2027, 8, {"puesto.1": "Coordinadora de Prueba"}, [], [pdf(tmp_path, "grupo.pdf", 3)])
    with ZipFile(hecho.archivo) as word:
        assert len([n for n in word.namelist() if n.startswith("word/media/informe")] or
                   [n for n in word.namelist() if n.startswith("word/media/") and n.endswith(".jpg")]) == 7 + 2 + 3
    texto = "\n".join("".join(p.itertext()) for p in Paquete(hecho.archivo).leer("word/document.xml").iter("{*}p"))
    assert texto.index("Taller") < texto.index("hoja 1 de 2") < texto.index("hoja 2 de 2") < texto.index("Descripción de la actividad: Jornada")
    # El puesto escrito sustituye solo al suyo, y se propone en los meses siguientes.
    assert "Coordinadora de Prueba" in texto and PUESTOS["puesto.1"] not in texto and PUESTOS["puesto.3"] in texto
    assert tareas.textos_del_informe(base, 2027, 9)["puesto.1"] == "Coordinadora de Prueba"


# --- Completar uno por uno ---


def test_recorrido_de_lo_que_falta(ventana, monkeypatch):
    base = ventana._base
    una(base, "Taller incompleto", descripcion="", fechas=[Fecha(date(2027, 2, 10), lugar="Salón", personas=4)], no_consta=("comprobante",))
    una(base, "De otro mes", fechas=[])
    programa = programas.leer(base)
    del_mes = tareas.por_completar(base, programa, 2027, 2, True)
    assert any(p.mes for p in del_mes) and [p.clave for p in del_mes if "incompleto" in p.donde] == ["descripcion"]
    assert not any("De otro mes" in p.donde for p in del_mes)
    todas = tareas.por_completar(base, programa, 2027, 2, False)
    assert not any(p.mes for p in todas) and any("De otro mes" in p.donde for p in todas)

    ventana.recorrido.empezar(base.programa_id, 2027, 2, True)
    assert not ventana.recorrido.isHidden() and ventana._actual == "informe"
    etiqueta = del_mes[0].clave
    ventana.pagina("informe")._poner_en(etiqueta, "Persona de Prueba")
    ventana.recorrido.seguir.click()
    assert consultas.leer_borrador(base, 2027, 2)[etiqueta] == "Persona de Prueba"
    while not ventana.recorrido._pasos[ventana.recorrido._van].actividad_id:
        ventana.recorrido.saltar.click()
    while "incompleto" not in ventana.recorrido.dice.text():
        ventana.recorrido.saltar.click()
    editor = ventana.pagina("actividades").editor
    assert ventana._actual == "actividades" and editor.titulo.text() == "Taller incompleto"
    editor.descripcion.setPlainText("Ya está escrita.")
    while not ventana.recorrido._sigue_el_mes:
        ventana.recorrido.seguir.click()
    preparados = []
    monkeypatch.setattr(PaginaInicio, "preparar", lambda self, programa: preparados.append((programa.id, self.mes.anio, self.mes.mes)))
    assert ventana.recorrido.seguir.text() == "Continuar con el mes" and ventana.recorrido.saltar.isHidden()
    ventana.recorrido.seguir.click()
    assert ventana._actual == "Inicio" and ventana.recorrido.isHidden() and preparados == [(base.programa_id, 2027, 2)]
    assert not any("incompleto" in p.donde for p in tareas.por_completar(base, programa, 2027, 2, True))


def test_preparar_ofrece_completar(base, app):
    ventana = DialogoPreparar(None, base, programas.leer(base), 2027, 2)
    next(b for b in ventana.findChildren(QPushButton) if b.text() == "Completar uno por uno").click()
    assert ventana.completar and not ventana.resumen


# --- Teléfonos y exportados ---


@pytest.mark.parametrize("escrito, region, sale", [
    ("5555 1234", "502", "+50255551234"), ("55 1234 5678", "52", "+525512345678"), ("+1 (305) 555-0100", "502", "+13055550100"),
    ("5555 1234", "52", ""), ("600 123 456", "34", "+34600123456"), ("5555 1234 2222 3333", "502", "+50255551234")])
def test_region_de_los_telefonos(escrito, region, sale):
    assert telefonos.para_llamar(escrito, region) == sale


def test_comienzo_de_los_contactos():
    assert telefonos.iniciales("Centro de Computación") == "CC" and telefonos.iniciales("CECMERT") == "CECM"
    codigo = telefonos.codigo_de_lista(date(2027, 1, 5))
    assert codigo.startswith("27A-") and len(codigo) == 7
    assert next(iter(telefonos.REGIONES)) == telefonos.GUATEMALA


def test_lo_exportado_va_a_su_carpeta(base, app, monkeypatch):
    pedidos = []
    monkeypatch.setattr(listas.QFileDialog, "getSaveFileName", lambda *a, **k: (pedidos.append(a[2]), ("", ""))[1])
    listas.elegir_destino(None, "Lista", "xlsx", "Excel (*.xlsx)")
    assert rutas.carpeta_de_exportados().is_dir() and pedidos[0].startswith(str(rutas.carpeta_de_exportados()))


def test_exportar_reune_todas_las_formas(ventana, tmp_path, monkeypatch):
    una(ventana._base)
    destino = tmp_path / "lista.pdf"
    monkeypatch.setattr(listas, "elegir_destino", lambda *_: destino)
    abiertos = []
    monkeypatch.setattr(listas, "abrir", abiertos.append)
    monkeypatch.setattr(listas.DialogoLista, "exec", lambda _: True)
    for clave, formas in (("Personas", 4), ("grupos", 4), ("Actividades", 2)):
        ventana.ir_a(clave)
        pagina = ventana.pagina(clave)
        boton = next(b for b in pagina.findChildren(QPushButton) if b.text().startswith("Exportar") and b.isVisibleTo(pagina))
        elegidos = []
        monkeypatch.setattr(f"cmc.pantallas.{clave.lower()}.desplegar", lambda _, pares: elegidos.extend(pares))
        boton.click()
        assert len(elegidos) == formas, clave
        elegidos[1][1]()
        assert abiertos.pop() == destino and destino.read_bytes().startswith(b"%PDF")
        destino.unlink()


# --- Vista previa ---


def test_la_vista_previa_muestra_la_primera_hoja_completa(app, tmp_path):
    vista = VistaPrevia(None, "Prueba", pdf(tmp_path, "dos.pdf", 2))
    vista.show()
    app.processEvents()
    while vista._faltan:
        app.processEvents()
    hoja, libre = vista.hojas[0].size(), vista.zona.viewport().size()
    assert libre.height() * .85 < hoja.height() < libre.height() and hoja.width() < libre.width()
    antes = vista.lado
    vista.mas.click()
    assert vista.lado > antes and vista.completa.isEnabled()
    vista.completa.click()
    assert vista.lado == antes and not vista.completa.isEnabled()
    vista.menos.click()
    assert vista.lado < antes
    rueda = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                        Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(vista.zona.viewport(), rueda)
    assert vista.lado == antes
    vista.close()


# --- Ajustes, proyectos y logotipo ---


def test_ver_u_ocultar_proyectos_esta_en_ajustes(ventana):
    base = ventana._base
    ventana.ir_a("Ajustes")
    otro = next(p for p in programas.todos(base) if p.id != base.programa_id)
    ventana.pagina("Ajustes").proyectos.casillas[otro.id].setChecked(False)
    ventana.ir_a("Programas")
    pagina = ventana.pagina("Programas")
    assert otro.nombre not in [p.nombre for p in pagina._programas] and "1 proyecto oculto" in pagina._ocultos.text()
    pagina._ocultos.click()
    assert ventana._actual == "Ajustes"
    ventana.pagina("Ajustes").proyectos.casillas[otro.id].setChecked(True)
    assert otro.id in [p.id for p in programas.de_este_equipo(base)]


def test_logotipo_municipal_de_siempre(base, app):
    PREFERENCIAS.base = base
    assert logotipo.elegido(base) == logotipo.MUNICIPAL
    assert logotipo.leer(base).width() == logotipo.leer(base).height()       # el emblema, sin el texto
    logotipo.poner(base, logotipo.COMPLETO)
    assert logotipo.leer(base).width() > 2 * logotipo.leer(base).height() and logotipo.para_el_menu(base).width() == logotipo.para_el_menu(base).height()
    logotipo.poner(base, logotipo.NINGUNO)
    assert logotipo.leer(base) is None and logotipo.para_el_menu(base) is None


def test_comprobacion_del_equipo(base, monkeypatch):
    for clave in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        monkeypatch.delenv(clave, raising=False)
    puntos = {p.nombre: p for p in comprobar.comprobar_equipo(base)}
    assert puntos["Guardar archivos"].bien and puntos["OneDrive"].bien and "Hojas de cálculo (.xlsx)" in puntos
    assert not any("Excel" in n or "Word" in n for n in puntos)
    monkeypatch.setenv("OneDriveCommercial", r"C:\Trabajo")
    assert r"C:\Trabajo" in {p.nombre: p for p in comprobar.comprobar_equipo(base)}["OneDrive"].detalle


# --- Ventanas y menús ---


def test_cada_ventana_dice_en_grande_para_que_es(app):
    marco.instalar(app)
    try:
        ventana = QDialog()
        QVBoxLayout(ventana)
        ventana.setWindowTitle("Exportar algo")
        ventana.show()
        ventana.hide()
        ventana.show()
        titulos = [t.text() for t in ventana.findChildren(QLabel) if t.objectName() == "tituloDeVentana"]
        assert titulos == ["Exportar algo"]
        ventana.close()
    finally:
        app.removeEventFilter(app.vestidor)


def test_el_segundo_clic_cierra_las_opciones(app):
    boton, menu, abiertos = QPushButton(), QMenu(), []
    menu.popup = lambda *_: abiertos.append(1)
    boton.show()
    controles.abrir_bajo(boton, menu)
    assert abiertos == [1]
    boton.setProperty("cerrado", controles.monotonic())   # el clic sobre el botón cerró el menú y llega también al botón
    controles.abrir_bajo(boton, menu)
    assert abiertos == [1]
    controles.abrir_bajo(boton, menu)                     # el siguiente clic lo abre otra vez
    assert abiertos == [1, 1]


# --- Actualizaciones ---


def test_actualizar_sin_permiso_si_el_repositorio_es_publico(monkeypatch):
    pedidos = []

    class Abridor:
        def open(self, pedido, timeout):
            pedidos.append(pedido.headers)
            raise urllib.error.HTTPError(pedido.full_url, 404, "", {}, None)

    monkeypatch.setattr(actualizar, "build_opener", lambda *_: Abridor())
    with pytest.raises(actualizar.PermisoNoValido, match="privado"):
        actualizar.buscar()
    with pytest.raises(actualizar.PermisoNoValido, match="permiso"):
        actualizar.buscar("github_pat_x")
    assert "Authorization" not in pedidos[0] and pedidos[1]["Authorization"] == "Bearer github_pat_x"

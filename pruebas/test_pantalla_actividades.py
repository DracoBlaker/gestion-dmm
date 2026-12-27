"""Pantallas de actividades: crear, cambiar, copiar una hoja firmada y salir sin perder nada."""

from datetime import date, time
from pathlib import Path

import pytest
from cmc.datos import actividades, personas
from cmc.datos.actividades import Actividad, Fecha
from cmc.pantallas import actividad as pantalla
from cmc.pantallas import adjuntar
from cmc.pantallas import actividades as lista
from cmc.pantallas import asistentes
from cmc.pantallas.controles import menu_de_fila
from cmc.pantallas.ventana import VentanaPrincipal
from PySide6.QtCore import QMimeData, QPoint, QUrl, Qt
from PySide6.QtGui import QDropEvent, QImage
from PySide6.QtTest import QTest


@pytest.fixture
def avisos(monkeypatch):
    dichos = []
    for modulo in (pantalla, adjuntar):
        monkeypatch.setattr(modulo, "avisar", lambda *a, **k: dichos.append(a[2]))
    return dichos


@pytest.fixture
def pagina(base, app, avisos):
    una = lista.PaginaActividades(base)
    una.resize(910, 780)
    una.show()
    una.al_mostrar()
    yield una
    una.deleteLater()


def aceptar(monkeypatch, clase, llenar=lambda ventana: None):
    """Hace de persona: llena la ventana y presiona su botón."""
    def exec_(ventana):
        llenar(ventana)
        ventana.aceptar() if hasattr(ventana, "aceptar") else ventana.accept()
        return ventana.result()
    monkeypatch.setattr(clase, "exec", exec_)


def imagen(carpeta: Path, nombre: str, tono: int = 1) -> Path:
    una = QImage(300, 200, QImage.Format.Format_RGB32)
    una.fill(tono * 999)
    una.save(str(carpeta / nombre))
    return carpeta / nombre


def test_crear_con_lo_obligatorio_y_completar_despues(pagina, base, avisos, monkeypatch):
    pagina.abrir_actividad(None)
    e = pagina.editor
    assert not e.guardar() and avisos == ["Falta el nombre, la descripción y la cantidad de personas."]
    e.titulo.setText("  Taller   de prueba ")
    assert not e.guardar() and e._falta_obligatorio.text() == "Para guardar falta la descripción y la cantidad de personas."
    e.descripcion.setPlainText("Se enseñó a usar el correo")
    assert e._falta_obligatorio.text() == "Para guardar falta la cantidad de personas."
    assert e.faltantes["personas"].isVisibleTo(e)          # si ya no se puede conseguir, se marca ahí
    e.total.setText("60")
    e.lugar.setEditText("Salón")
    assert e._falta_obligatorio.isHidden() and e.guardar() and e.a.codigo in e._codigo.text() and "falta fecha" in e._minimos.text()
    e.total.clear()

    def fecha(v):
        v.dia.setText("5/8/27")
        v.con_horario.setChecked(True)
        assert not v.formulario.isRowVisible(v.tuvo_otro) and not v.formulario.isRowVisible(v.lugar)  # ya están en la actividad
    aceptar(monkeypatch, pantalla.DialogoFecha, fecha)
    e._editar_fecha(None)
    assert e.fechas.item(0, 0).text() == "05/08/2027" and e.fechas.isColumnHidden(3) and e.fechas.isColumnHidden(4)
    cuadro = e.publicos.cuadros[0]
    cuadro.tipo.setEditText("Maestros")
    cuadro.campos["mujeres"].setText("70")
    assert e.total.placeholderText() == "70 (suma)" and not e._aviso_desglose.text()
    e.total.setText("60")
    assert "suman 70" in e._aviso_desglose.text() and "10 más" in e._aviso_desglose.text()
    assert e.guardar()
    guardada = actividades.leer(base, e.a.id)
    assert guardada.titulo == "Taller de prueba" and guardada.escrita == 60 and guardada.fechas[0].fin == time(10)
    assert guardada.lugar == guardada.fechas[0].lugar == "Salón"
    pagina.volver()
    assert pagina.tabla.rowCount() == 1 and pagina.tabla.item(0, 4).text() == "60"
    assert "Foto" in pagina.tabla.item(0, 7).text() and pagina.tabla.item(0, 6).text() == "Incompleta"


def test_fechas_no_validas(app, base):
    v = pantalla.DialogoFecha(None, base, None, True, None)
    for dia, hasta, falla in (("", "", "primer día"), ("40/1/27", "", "no es válida"), ("5/8/27", "4/8/27", "posterior")):
        v.dia.setText(dia)
        v.hasta.setText(hasta)
        with pytest.raises(ValueError, match=falla):
            v.revisar()
    v.hasta.setText("7/8/27")
    v.tuvo_otro.setChecked(True)
    v.personas.setText("muchas")
    with pytest.raises(ValueError, match="número"):
        v.revisar()
    v.personas.setText("1,200")
    v.revisar()
    assert v.fecha.personas == 1200 and pantalla.cuando(v.fecha) == "05/08/2027 al 07/08/2027"


def con_fechas(base, **mas):
    a = Actividad("Jornada", "x", base.programa_id, fechas=[
        Fecha(date(2027, 8, 5), lugar="A", personas=60), Fecha(date(2027, 8, 6), lugar="B")], **mas)
    actividades.guardar(base, a)
    return a


def test_copiar_una_hoja_firmada(pagina, base, tmp_path, monkeypatch):
    a = con_fechas(base)
    pagina.abrir_actividad(a.id)
    e = pagina.editor
    e.adjuntar([imagen(tmp_path, "hoja.png")], "asistencia", a.fechas[1].id)
    e.adjuntar([imagen(tmp_path, "comida.png", 2)], "alimentacion", a.fechas[1].id)
    e.hojas.selectRow(1)
    assert not e._copiar.isEnabled()                 # la de alimentación solo se guarda
    e.hojas.selectRow(0)
    una, otra = (f[0] for f in base.filas("SELECT id FROM persona LIMIT 2"))

    def copiar(v):
        assert v.findChildren(asistentes.Hoja)
        v.tabla.marcar([una, otra])
        v.terminada.setChecked(True)
    aceptar(monkeypatch, asistentes.DialogoAsistentes, copiar)
    e._copiar.click()
    assert e.forma.valor() == "lista" and e.dia_de_lista.currentData() == a.fechas[1].id
    assert e.asistentes.rowCount() == 2 and e.hojas.item(0, 3).text() == "Nombres copiados"
    assert e._diferencia.isVisibleTo(e) and "2 personas distintas" in e._texto_diferencia.text()
    e.reporta.poner("escrita")
    assert e.guardar() and actividades.todas(base)[0].personas == 60
    ver = [x.text() for x in menu_de_fila(e.asistentes, e.asistentes.opciones, 0).actions()]
    assert ver == ["Editar su ficha", "Quitar de la lista"]
    e.asistentes.selectAll()
    e._quitar_asistentes.click()
    assert not e.a.personas


def test_buscar_y_marcar_con_enter(app, base):
    una = personas.guardar(base, None, {"nombres": "Zoila Única", "apellidos": "Irrepetible"}, {})
    v = asistentes.DialogoAsistentes(None, base, "05/08/2027", set())
    v.show()
    QTest.keyClicks(v.barra.buscador, "irrepetible")
    QTest.keyClick(v.barra.buscador, Qt.Key.Key_Return)
    assert v.isVisible() and v.elegidas == {una} and v.barra.buscador.text() == ""
    assert v.agregar.text() == "Agregar a una persona"
    v.close()
    v = asistentes.DialogoAsistentes(None, base, "05/08/2027", {una})
    v.barra.buscador.setText("irrepetible")
    v._marcar_la_unica()
    assert not v.elegidas                            # ya estaba: no se agrega dos veces


def test_registrar_desde_la_hoja_sin_repetir(app, base, monkeypatch):
    ya = personas.guardar(base, None, {"nombres": "Zoila Única", "apellidos": "Irrepetible"}, {})
    antes = len(personas.buscar(base))
    monkeypatch.setattr(asistentes, "preguntar", lambda *a, **k: next(iter(a[3])))
    v = asistentes.DialogoPersonaRapida(None, base, "zoila única")
    assert v.nombres.text() == "Zoila Única"
    v.guardar()
    assert "apellidos" in v.error.text()
    v.apellidos.setText("Irrepetible")
    v.guardar()
    assert v.persona_id == ya and not v.es_nueva and len(personas.buscar(base)) == antes
    monkeypatch.setattr(asistentes, "preguntar", lambda *a, **k: list(a[3])[-1])
    v.guardar()
    assert v.es_nueva and len(personas.buscar(base)) == antes + 1


def test_fotos_agregar_ordenar_y_arrastrar(pagina, base, tmp_path, avisos):
    pagina.abrir_actividad(con_fechas(base).id)
    e = pagina.editor
    rutas = [imagen(tmp_path, f"{n}.png", n) for n in (1, 2, 3)]
    malo = tmp_path / "no es foto.jpg"
    malo.write_text("x")
    datos = QMimeData()
    datos.setUrls([QUrl.fromLocalFile(str(r)) for r in (*rutas, malo)])
    e.tarjeta_fotos.dropEvent(QDropEvent(QPoint(5, 5).toPointF(), Qt.DropAction.CopyAction, datos, Qt.MouseButton.LeftButton,
                                         Qt.KeyboardModifier.NoModifier))
    for _ in range(100):  # en un equipo ocupado tarda más
        if e.fotos.count() < 3:
            QTest.qWait(20)
    assert e.fotos.count() == 3 and len(avisos) == 1
    e.agregar_fotos(rutas[:1])
    assert e.fotos.count() == 3 and "ya estaban" in avisos[-1]
    e.fotos.setCurrentRow(2)
    e._antes.click()
    assert [x.imagen.nombre for x in e._de_clase(True)] == ["1.png", "3.png", "2.png"] and e.fotos.currentRow() == 1
    assert e.guardar()
    assert [x.imagen.nombre for x in actividades.leer(base, e.a.id).adjuntos] == ["1.png", "3.png", "2.png"]
    e._quitar_fotos.click()
    assert e.fotos.count() == 2 and all(r.exists() for r in rutas)


def test_grupos_y_oficina(pagina, base):
    pagina.abrir_actividad(con_fechas(base).id)
    e = pagina.editor
    e.forma.poner("grupos")
    e.grupos.marcar(e.grupos._claves[:2])
    assert ": 52." in e._en_grupos.text() and e.guardar()
    assert actividades.todas(base)[0].personas == 52
    e.programa.setCurrentIndex(e.programa.count() - 1)
    assert e.oficina.isVisibleTo(e) and not e.grupos.isVisibleTo(e)
    e.oficina.setEditText("Otra oficina")
    e.forma.poner("cantidad")                 # una oficina no tiene grupos que contar
    e.total.setText("30")
    assert e.guardar() and actividades.todas(base)[0].programa == "Otra oficina"
    assert actividades.leer(base, e.a.id).grupos == []


def test_no_consta(pagina, base, tmp_path):
    pagina.abrir_actividad(con_fechas(base).id)
    e = pagina.editor
    falta = e.faltantes["comprobante"]
    assert falta.isVisibleTo(e) and not e.faltantes["lugar"].isVisibleTo(e)
    falta.casilla.setChecked(True)
    assert "no consta" in e._minimos.text() and e.guardar()
    assert actividades.todas(base)[0].faltan == ()
    e.adjuntar([imagen(tmp_path, "hoja.png")], "asistencia", None)   # apareció: ya no hace falta la marca
    assert not falta.isVisibleTo(e) and e.guardar() and actividades.leer(base, e.a.id).no_consta == ()


def test_crear_planilla_guarda_antes(pagina, base, monkeypatch):
    pagina.abrir_actividad(con_fechas(base).id)
    e = pagina.editor
    e.titulo.setText("Con otro título")
    aceptar(monkeypatch, pantalla.DialogoPlanilla, lambda v: v.responsables.setText("Alguien"))
    e.documentos.crear.click()
    hecha, = e.documentos.todos
    assert hecha.archivo.name.startswith("Planilla Con otro título (") and hecha.archivo.is_file()
    assert actividades.leer(base, e.a.id).titulo == "Con otro título"
    v = pantalla.DialogoPlanilla(e, base, e.a)
    assert v.responsables.text() == "Alguien" and v.espacios.value() == 60


def test_lo_que_no_se_guardo_espera_y_se_senala(base, app, monkeypatch):
    ventana = VentanaPrincipal(base)
    a = con_fechas(base)
    ventana.ir_a("actividades")
    pagina = ventana.pagina("actividades")
    pagina.abrir_actividad(a.id)
    preguntas = []
    monkeypatch.setattr(pantalla, "preguntar_guardar", lambda *_: preguntas.append(1) or "seguir")
    otro = base.fila("SELECT id FROM programa WHERE nombre = 'CECMERT'")[0]
    propio = base.programa_id
    con_punto = lambda: [b.text() for b, *_ in ventana._puntos if "●" in b.text()]  # noqa: E731
    pagina.editor.titulo.setText("Cambiado")
    ventana.ir_a("Personas")
    assert not preguntas and con_punto() == ["Actividades  ●"]
    ventana.ir_a("grupos", otro)                     # ni al cambiar de proyecto se pregunta
    assert not preguntas and base.programa_id == otro and len(con_punto()) == 1
    ventana.al_cambiar_programas()
    ventana.ir_a("actividades", propio)
    assert ventana.pagina("actividades") is pagina and pagina.editor.titulo.text() == "Cambiado"
    ventana.ir_a("grupos", otro)
    assert not ventana.close() and preguntas == [1]  # al cerrar sí, y se muestra lo que falta guardar
    assert base.programa_id == propio and ventana._actual == "actividades"
    monkeypatch.setattr(pantalla, "preguntar_guardar", lambda *_: "guardar")
    assert ventana.close() and actividades.leer(base, a.id).titulo == "Cambiado"


def test_lista_de_todas(base, app):
    con_fechas(base)
    actividades.guardar(base, Actividad("Feria", oficina="Oficina", fechas=[Fecha(date(2026, 1, 2))]))
    ventana = VentanaPrincipal(base)
    ventana.ir_a("Actividades")
    p = ventana.pagina("Actividades")
    assert p.tabla.rowCount() == 2 and not p.tabla.isColumnHidden(lista.PROGRAMA)
    p.filtros.filtros["anio"].elegir(2026)
    assert p.tabla.rowCount() == 1 and p.tabla.item(0, 1).text() == "Feria"
    p.filtros.quitar.click()
    p.buscador.setText("jornada")
    assert p.tabla.rowCount() == 1
    ventana.close()


def test_la_ficha_muestra_sus_actividades(base, app):
    una = base.fila("SELECT id FROM persona")[0]
    a = con_fechas(base, forma="lista")
    a.asistentes = {a.fechas[0].id: [una]}
    actividades.guardar(base, a)
    ventana = VentanaPrincipal(base)
    ventana.panel.abrir_ficha(una)
    ficha = ventana.pagina("Personas").ficha
    assert ficha._actividades.item(0, 1).text() == "Jornada"
    ventana.close()


def test_una_foto_heic_explica_como_convertirla(pagina, tmp_path, monkeypatch):
    detalles = []
    monkeypatch.setattr(adjuntar, "avisar", lambda *a, **k: detalles.append(a[3]))
    foto = tmp_path / "IMG_1.HEIC"
    foto.write_bytes(b"no es legible")
    pagina.abrir_actividad(None)
    pagina.editor.agregar_fotos([foto])
    assert "IMG_1.HEIC" in detalles[0] and "JPG" in detalles[0] and not pagina.editor.a.adjuntos


def test_indicar_si_aplica_la_planilla_de_alimentacion(pagina, base, tmp_path):
    pagina.abrir_actividad(con_fechas(base).id)
    e = pagina.editor
    assert e.alimentacion.valor() is False
    e.alimentacion.poner(True)
    assert e._escrito() != e._original and e.guardar() and e.faltantes["alimentacion"].isVisibleTo(e)
    e.alimentacion.poner(False)
    e.adjuntar([imagen(tmp_path, "comida.png")], "alimentacion", None)
    assert e.alimentacion.valor() is True and not e.alimentacion.isEnabled()  # si está adjunta, aplica
    assert e.guardar() and not e.faltantes["alimentacion"].isVisibleTo(e)

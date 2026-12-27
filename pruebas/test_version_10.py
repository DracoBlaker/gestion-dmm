"""Versión 0.10.0: lo que se pidió al probar de la 0.6.0 a la 0.9.0."""

from datetime import date, datetime

import pytest
from cmc import rutas
from cmc.datos import actividades, consultas, grupos, listas, personas
from cmc.datos.actividades import Actividad, Fecha, Publico
from cmc.pantallas import adjuntar, imprimir
from cmc.pantallas import actividad as pantalla
from cmc.pantallas.grupos import DialogoGrupo, PaginaGrupos
from cmc.pantallas.informe import NO_CONSTA, PaginaInforme
from cmc.pantallas.listas import DialogoLista
from cmc.pantallas.personas import PaginaPersonas
from cmc.pantallas.respaldos import PaginaRespaldos
from cmc.pantallas.resumen import PaginaResumen
from cmc.pantallas.actividades import PaginaActividades
from cmc.tareas import emitir, respaldo
from openpyxl import load_workbook
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtTest import QTest
from test_pantalla_actividades import imagen
from test_version_6 import rueda
from test_version_9 import _fotos, _texto


def grupo(base, codigo, anio=2027):
    return next(g for g in consultas.grupos(base, anio) if g.codigo == codigo)


def nombres(hoja):
    return [hoja[f"B{n}"].value for n in range(7, 22) if hoja[f"B{n}"].value]


# --- Planilla de la actividad con sus nombres ---


def test_la_planilla_lleva_los_nombres_de_los_grupos(base):
    l1 = grupo(base, "L1")
    a = Actividad("Taller", programa_id=base.programa_id, forma="grupos", grupos=[l1.id], fechas=[Fecha(date(2027, 8, 5))])
    actividades.guardar(base, a)
    hecha = emitir.emitir_planilla_de_actividad(base, a, a.fechas, True, 15)
    libro = load_workbook(hecha.archivo)
    escritos = [n for hoja in libro.worksheets for n in nombres(hoja)]
    assert escritos == [p["nombre"] for p in grupos.inscritos(base, l1.id)] and len(escritos) == 30
    assert "30 nombres" in hecha.aviso
    # Antes de que comenzara el curso no había nadie: se usan quienes están hoy.
    a.fechas = [Fecha(date(2020, 1, 1))]
    assert len(actividades.para_la_planilla(base, a, a.fechas[0])) == 30


def test_la_ventana_de_la_planilla_usa_lo_que_se_ve(base, app):
    pagina = PaginaActividades(base)
    pagina.abrir_actividad(None)
    e = pagina.editor
    e.a.fechas = [Fecha(date(2027, 8, 5))]
    e.forma.poner("grupos")
    e._mostrar_fechas()
    vacia = pantalla.DialogoPlanilla(e, base, e._escrito())
    assert not vacia.con_nombres.isEnabled() and "Lista de asistentes" in vacia._sobre_nombres.text()
    e.grupos.marcar([grupo(base, "L1").id])          # sin guardar todavía
    llena = pantalla.DialogoPlanilla(e, base, e._escrito())
    assert llena.con_nombres.valor() and llena.espacios.value() == 30
    # «Úsela cuando…» explica cada opción.
    for forma, ayuda in pantalla.AYUDA_DE_FORMA.items():
        e.forma.poner(forma)
        assert e._ayuda_forma.text() == ayuda


# --- Listas ---


def test_la_rueda_se_queda_en_la_lista_activa(base, app):
    pagina = PaginaGrupos(base)
    pagina.resize(910, 500)
    pagina.show()
    pagina.al_mostrar()
    barra, lista = pagina.verticalScrollBar(), pagina.inscritos
    barra.setValue(60)
    QTest.mouseClick(lista.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(200, 8))
    lista.verticalScrollBar().setValue(lista.verticalScrollBar().maximum())
    rueda(lista.viewport())
    assert barra.value() == 60                       # llegó al final y la página no se movió
    lista.verticalScrollBar().setValue(0)
    rueda(lista.viewport(), 120)
    assert barra.value() == 60
    pagina.close()


def test_anular_y_reactivar_solo_las_marcadas(base, app, monkeypatch):
    pagina = PaginaPersonas(base)
    lista = pagina.lista
    lista.buscar()
    tres = lista.tabla._claves[2:5]
    lista.tabla.marcar(tres)
    lista.buscador.setText("zzz")
    lista.buscar()
    assert lista.tabla.rowCount() == 0 and len(lista.elegidas()) == 3   # lo marcado se conserva al buscar
    assert "3 de ellas fuera" in lista._cuantas.text()
    lista.buscador.setText("")
    dichos = []
    monkeypatch.setattr("cmc.pantallas.acciones.pedir_texto", lambda *a, **k: dichos.append(a[2]) or "Prueba")
    lista.buscar()
    lista.anular()
    assert all(personas.leer(base, i)["anulado_en"] for i in tres) and dichos[0].count("•") == 3
    assert not lista.tabla.marcadas
    lista.con_anuladas.setChecked(True)
    lista.buscar()
    lista.tabla.marcar([tres[0], lista.tabla._claves[0]])               # una anulada y una en uso
    assert lista._anular.text() == "Anular…" and lista._reactivar.isEnabled()
    lista.reactivar()
    assert not personas.leer(base, tres[0])["anulado_en"] and personas.leer(base, tres[1])["anulado_en"]


def test_elegir_que_se_imprime(base, app):
    ids = [p.id for p in personas.buscar(base)[:3]]
    v = DialogoLista(None, base, "Lista", personas=[("Solo las marcadas", ids[:2]), ("Todas", ids)])
    (_, detalle, columnas, filas), = v.secciones()
    assert columnas == ["Nombre", "Teléfono", "Encargado u otro contacto", "Teléfono del encargado", "Grupo", "Curso"]
    assert len(filas) == 2 and detalle == "2 personas." and filas[0][4]
    for casilla in v.casillas.values():
        casilla.setChecked(True)
    assert "ficha por persona" in v._sobre_formato.text() or "horizontal" in v._sobre_formato.text()
    v.casillas["correo"].setChecked(False)
    v.revisar()
    otra = DialogoLista(None, base, "Lista", personas=[("Todas", ids)])
    assert "correo" not in otra.datos() and "firma" in otra.datos()     # recuerda lo elegido


def test_imprimir_varios_grupos(base, app):
    dos = [grupo(base, c) for c in ("L1", "M1")]
    v = DialogoLista(None, base, "Grupos", grupos=[(g.id, g.codigo, "x") for g in dos], marcado=dos[0].id,
                     personas_de=lambda i: [p["id"] for p in grupos.inscritos(base, i)])
    assert [s[0] for s in v.secciones()] == ["Grupo L1"]
    v.grupos.marcar([dos[1].id])
    assert [len(s[3]) for s in v.secciones()] == [30, 25]
    assert "grupo" not in v.casillas and "Grupo" not in v.secciones()[0][2]
    v.grupos.marcadas = set()
    with pytest.raises(ValueError):
        v.revisar()


def test_formato_segun_la_cantidad_de_datos(app):
    def lista(columnas):
        return [("T", "", [f"Columna {n}" for n in range(columnas)], [["x" * 25] * columnas])]
    assert [imprimir.formato_para(lista(n)) for n in (2, 5, 9)] == ["vertical", "horizontal", "fichas"]
    assert "Columna 8" in imprimir.documento_de_secciones(lista(9), "fichas").toPlainText()
    con_firma = imprimir.documento_de_lista("T", "", ["Nombre", "Vacía", "Firma"], [["Ana", "", ""]]).toPlainText()
    assert "Firma" in con_firma and "Vacía" not in con_firma


# --- Actividades ---


def test_desglose_o_solo_el_total(base, app):
    pagina = PaginaActividades(base)
    pagina.abrir_actividad(None)
    e = pagina.editor
    e.titulo.setText("Feria")
    e.descripcion.setPlainText("Ventas")
    assert len(e.publicos.cuadros) == 1 and e.publicos.cuadros[0].isVisibleTo(e)   # el cuadro está listo para llenarlo
    e.a.publicos = [Publico("Extranjeros", 3, 4), Publico("Vecinos", 10)]
    e._mostrar_publicos()
    assert e.total.placeholderText() == "17 (suma)" and not e._aviso_desglose.text()
    e.total.setText("20")
    assert "3 menos" in e._aviso_desglose.text()
    e.publicos.cuadros[0].boton_quitar.click()
    for campo in e.publicos.cuadros[0].campos.values():
        campo.clear()
    e.publicos.cuadros[0].tipo.setEditText("Mixto")
    assert not e._aviso_desglose.text() and e.guardar()
    assert actividades.leer(base, e.a.id).publicos == [] and actividades.leer(base, e.a.id).total == 20
    assert pantalla.reglas.PUBLICOS[0] == "Mixto"


def test_periodo_con_observaciones_y_largo(base, app, tmp_path):
    v = pantalla.DialogoFecha(None, base, None, True, None)
    v.dia.setText("10/11/27")
    v.hasta.setText("15/2/28")
    v.observaciones.setEditText("Cada martes y jueves")
    v.revisar()
    a = Actividad("Curso corto", "x", base.programa_id, total=20, fechas=[v.fecha])
    actividades.guardar(base, a)
    assert actividades.leer(base, a.id).fechas[0].observaciones == "Cada martes y jueves"
    # Dura más de un mes: va en el informe de cada mes que abarca, también del año siguiente.
    meses = [(2027, 10), (2027, 11), (2027, 12), (2028, 1), (2028, 2), (2028, 3)]
    assert [len(actividades.del_mes(base, base.programa_id, *m)) for m in meses] == [0, 1, 1, 1, 1, 0]
    texto = _texto(emitir.emitir_informe(base, 2028, 1, {}, [], []).archivo)
    assert "10/11/2027 al 15/02/2028 (cada martes y jueves)" in texto
    pagina = PaginaActividades(base)
    pagina.al_mostrar()
    anio = pagina.filtros.filtros["anio"].clase
    assert [n for _, n in anio.opciones(pagina._todas)] == [2028, 2027]


def test_guardar_lleva_a_lo_que_falta(base, app):
    pagina = PaginaActividades(base)
    pagina.resize(910, 600)
    pagina.show()
    pagina.abrir_actividad(None)
    e = pagina.editor
    assert "falta descripción" in e._minimos.text() and not e.faltantes["lugar"].isVisibleTo(e)
    e.titulo.setText("Taller")
    e.descripcion.setPlainText("Algo")
    e.total.setText("5")
    e.a.fechas = [Fecha(date(2027, 8, 5), lugar="Salón")]
    e._mostrar_fechas()
    assert e.guardar()
    for _ in range(20):
        if not 0 <= e.tarjeta_fotos.mapTo(pagina.viewport(), QPoint(0, 0)).y() < 150:
            QTest.qWait(60)
    assert e.faltantes["comprobante"].isVisibleTo(e) and pagina.verticalScrollBar().value() > 100
    assert 0 <= e.tarjeta_fotos.mapTo(pagina.viewport(), QPoint(0, 0)).y() < 150   # las fotos quedan de frente
    e.faltantes["comprobante"].casilla.setChecked(True)
    assert "todos los datos" in e._minimos.text() and e.sin_guardar()
    pagina.close()


def test_ordenar_fotos_con_el_raton_y_pegar(base, app, tmp_path, monkeypatch):
    pagina = PaginaActividades(base)
    pagina.resize(910, 700)
    pagina.show()
    pagina.abrir_actividad(None)
    e = pagina.editor
    assert e.tarjeta_fotos.zona.isVisible()          # hay dónde soltarlas aunque no haya ninguna
    e.agregar_fotos([imagen(tmp_path, f"{n}.png", n) for n in (1, 2, 3)])
    en_orden = lambda: [x.imagen.nombre[0] for x in e._de_clase(True)]  # noqa: E731
    e.fotos.setCurrentRow(2)
    e.fotos.mover_a(0)
    assert en_orden() == ["3", "1", "2"] and e.fotos.currentRow() == 0
    primera = e.fotos.visualItemRect(e.fotos.item(1))
    assert e.fotos.lugar_en(primera.center() + QPoint(20, 0)) == 2 and e.fotos.lugar_en(QPoint(9999, 9999)) == 3
    # Pegar archivos copiados y una imagen suelta.
    copiado = QMimeData()
    copiado.setUrls([QUrl.fromLocalFile(str(imagen(tmp_path, "4.png", 4)))])
    QGuiApplication.clipboard().setMimeData(copiado)
    e.tarjeta_fotos.pegar()
    suelta = QImage(40, 40, QImage.Format.Format_RGB32)
    suelta.fill(77)
    QGuiApplication.clipboard().setImage(suelta)
    e.tarjeta_fotos.pegar()
    assert e.fotos.count() == 5 and e._de_clase(True)[-1].imagen.nombre.startswith("Imagen pegada")
    avisos = []
    monkeypatch.setattr(adjuntar, "avisar", lambda *a, **k: avisos.append(a[2]))
    QGuiApplication.clipboard().setText("solo texto")
    e.tarjeta_fotos.pegar()
    assert avisos == ["No hay ningún archivo copiado."]
    pagina.close()


# --- Informe ---


def test_el_informe_no_deja_recuadros_vacios(base, tmp_path, app):
    solo_una = emitir.emitir_informe(base, 2027, 2, {}, [imagen(tmp_path, "a.png")], [])
    texto = _texto(solo_una.archivo)
    assert "Fotografía No. 1" in texto and "[FOTO" not in texto and _fotos(solo_una.archivo) == 1
    assert "Planillas de asistencia firmadas" not in texto and "[PLANILLA" not in texto
    ninguna = _texto(emitir.emitir_informe(base, 2027, 2, emitir.valores_sugeridos(base, 2027, 2), [], []).archivo)
    assert "Fotografía No." not in ninguna and "Cursos “Técnico en Computación”" in ninguna
    # Lo de otros compañeros ya no está; lo financiero y las metas siguen igual.
    assert "Docente municipal" not in ninguna and "centros educativos:" not in ninguna
    assert "3. Avance Financiero" in ninguna and "Meta Planificada (a)" in ninguna


def test_textos_frecuentes_y_datos_que_no_constan(base, app, monkeypatch):
    p = PaginaInforme(base)
    clave = "narrativa.dificultades"
    p._campos[clave].setPlainText("Se fue la luz dos días.")
    p._mes._mes.setCurrentIndex(2)
    acciones = lambda: [a.text() for a in p.menu_de_textos(clave, p).actions()]  # noqa: E731
    assert "Se fue la luz dos días." in acciones() and "Fallas en el servicio de internet." in acciones()
    p.usar_texto(clave, "Una.")
    p.usar_texto(clave, "Otra.")
    assert p._escrito_en(clave) == "Una.\nOtra."
    consultas.guardar_textos_frecuentes(base, clave, ["Mi frase"])
    assert "Mi frase" in acciones() and "Quitar de los guardados" in acciones()
    monkeypatch.setattr("cmc.pantallas.informe.preguntar", lambda *a, **k: "Completarlos")
    p._al_crear()
    assert not p.documentos.todos                    # lleva a lo que falta en lugar de crearlo
    falta = p.vacios()[0]
    casilla = p._no_constan[falta]
    assert casilla.isVisibleTo(p) and not p._no_constan[clave].isVisibleTo(p)
    casilla.setChecked(True)
    assert p._escrito_en(falta) == NO_CONSTA and falta not in p.vacios()
    p._campos[falta].setText("Ya lo tengo")
    assert not casilla.isVisibleTo(p)


# --- Más de un año ---


def test_un_grupo_que_termina_el_otro_anio(base, app):
    l1 = grupo(base, "L1")
    v = DialogoGrupo(None, base, 2027, l1)
    v.fin.setText("15/3/2028")
    v.guardar()
    assert v.guardado == l1.id
    assert [g.codigo for g in consultas.grupos(base, 2028)] == ["L1"] and consultas.anios_con_grupos(base) == [2028, 2027]
    assert emitir.emitir_planilla(base, grupo(base, "L1", 2028), 2028, 2).archivo.is_file()
    pagina = PaginaGrupos(base)
    pagina._anio.setCurrentIndex(pagina._anio.findData(2028))
    assert pagina.tabla.item(0, 0).text() == "L1 (desde 2027)" and len(pagina._inscritos) == 30
    # Cambiarlo desde el otro año no lo pasa a ese año.
    v = DialogoGrupo(None, base, pagina.elegido().anio, pagina.elegido())
    v.guardar()
    assert grupo(base, "L1", 2028).anio == 2027
    resumen = PaginaResumen(base)
    resumen.al_mostrar()
    assert resumen.anio.currentData() == 2027 and resumen._cifras["personas"].text() == "222"
    resumen.anio.setCurrentIndex(resumen.anio.findData(2028))
    assert resumen._cifras["personas"].text() == "30" and resumen._cifras["grupos"].text() == "1"
    resumen.anio.setCurrentIndex(resumen.anio.count() - 1)
    assert resumen._cifras["personas"].text() == "222" and resumen._por_anio.rowCount() == 2


# --- Respaldos ---


def test_historial_de_respaldos(base, app, tmp_path):
    respaldo.respaldar_automatico(base, datetime(2027, 2, 1, 10))
    respaldo.respaldar_automatico(base, datetime(2027, 2, 1, 17), a_mano=True)
    externo = tmp_path / respaldo.nombre_externo(datetime(2027, 2, 1, 18, 5))
    assert externo.name == "Respaldo DMM 2027-02-01 18.05.cmcrespaldo"
    respaldo.respaldar_externo(base, externo)
    pagina = PaginaRespaldos(base)
    assert pagina.historial.rowCount() == 3 and pagina.tabla.rowCount() == 2
    externo.unlink()
    respaldo.automaticos()[-1].unlink()
    with open(rutas.carpeta_de_respaldos() / "historial.jsonl", "a", encoding="utf-8") as registro:
        registro.write('{"a medias')
    pagina.al_mostrar()
    estados = {pagina.historial.item(n, 1).text(): pagina.historial.item(n, 4).text() for n in range(3)}
    assert estados["Hecho a mano"] == "Disponible" and "antigüedad" in estados["Al cerrar el sistema"]
    assert "No se encuentra" in estados["Fuera de este equipo"]

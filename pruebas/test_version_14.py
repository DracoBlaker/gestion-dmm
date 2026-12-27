"""Lo nuevo de la versión 0.14.0."""

import json
from datetime import date, datetime, timedelta

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from cmc import rutas
from cmc.datos import actividades, consultas, grupos, personas, programas, trabajo
from cmc.datos.actividades import Actividad, Fecha
from cmc.datos.base import CARPETA_ESQUEMA, _separar_ordenes
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas.controles import poner_en_control
from cmc.pantallas.cambiar_grupo import DialogoCambiarGrupo
from cmc.pantallas.ficha import DialogoFicha, Ficha
from cmc.pantallas.grupos import PaginaGrupos
from cmc.pantallas.inscribir import DialogoInscribir
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.documentos.leer_hoja import fecha_de, leer_hojas
from cmc.pantallas.anteriores import OTRA, DialogoRegistroAnterior, DialogoTraer
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC
from cmc.reglas.requisitos import Parametros
from cmc.pantallas.desde_excel import DECIDIR, NO_AGREGAR, DialogoDesdeExcel
from cmc.pantallas.respaldos import PaginaRespaldos
from cmc.pantallas.trabajo import DialogoActividad, DialogoClasificar, DialogoGrupo, PaginaTrabajo
from cmc.pantallas.unir import DialogoParecidas
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.documentos.paquete import Paquete
from cmc.pantallas.inscripcion import DialogoInscripcion
from cmc.tareas import anteriores, desde_excel, emitir, inscripcion, parecidas, programados, respaldo


@pytest.fixture
def ficha(base, app):
    PREFERENCIAS.base = base
    una = Ficha(base)
    una.show()
    yield una
    una.close()
    una.deleteLater()
    PREFERENCIAS.base = None


def _todos_usan(base, cual):
    for p in programas.todos(base):
        base.ejecutar("UPDATE programa SET parametros = ? WHERE id = ?", (Parametros(ficha=cual).como_texto(), p.id))


def test_la_ficha_nueva_es_la_de_los_proyectos_del_equipo(base, ficha):
    _todos_usan(base, "sencilla")
    ficha.cargar(None)
    assert ficha.version.valor() == "sencilla"
    assert ficha.campos["nombres"].isVisible() and ficha.documentos[CUI].isVisible() and ficha.campos["municipio"].isVisible()
    assert not any(ficha.campos[c].isVisible() for c in ("correo", "direccion", "etnia", "encargado", "observaciones"))
    ficha.version._grupo.button(1).click()   # la que se elige queda para la siguiente
    ficha.cargar(None)
    assert ficha.version.valor() == "detallada" and ficha.campos["correo"].isVisible()


def test_el_encargado_aparece_con_los_menores(base, ficha):
    _todos_usan(base, "sencilla")
    ficha.cargar(None)
    poner_en_control(ficha.campos["nacimiento"], "5/3/2020")
    assert ficha.campos["encargado"].isVisible()
    poner_en_control(ficha.campos["nacimiento"], "5/3/1980")
    assert not ficha.campos["encargado"].isVisible()


def test_pasar_a_la_sencilla_conserva_lo_escrito(base, ficha):
    _todos_usan(base, "detallada")
    ficha.cargar(None)
    ficha.campos["nombres"].setText("Zoila")
    ficha.campos["apellidos"].setText("Inventada")
    ficha.campos["correo"].setText("zoila@ejemplo.com")
    ficha.campos["nacimiento"].setText("5/3/1990")
    ficha.documentos[EXTRANJERO].setText("X-1234")
    ficha.version._grupo.button(0).click()
    assert not ficha.campos["correo"].isVisible() and "correo" in ficha._no_se_ve.text()
    assert ficha.guardar()
    assert personas.leer(base, ficha.persona_id)["correo"] == "zoila@ejemplo.com"
    ficha.cargar(None)
    assert ficha.version.valor() == "sencilla"  # se recuerda para la siguiente persona nueva


def test_elegir_un_proyecto_detallado_abre_los_demas_datos(base, ficha):
    PREFERENCIAS.guardar("ficha", "sencilla")
    ficha.cargar(None)
    ficha.programa.setCurrentIndex(1)
    assert programas.leer(base, ficha.programa.currentData()).parametros.ficha == "detallada"
    assert ficha.version.valor() == "detallada" and PREFERENCIAS.leer("ficha") == "sencilla"


def test_los_proyectos_anteriores_conservan_su_ficha(base):
    esquema = next(CARPETA_ESQUEMA.glob("011*.sql")).read_text(encoding="utf-8")
    ids = [p.id for p in programas.todos(base)]
    base.ejecutar("UPDATE programa SET nombre = 'Otro nombre', parametros = '{\"edad_minima\": 14, \"mes_limite\": 11}' WHERE id = ?", (ids[0],))
    base.ejecutar("UPDATE programa SET nombre = 'Costura', parametros = '{}' WHERE id = ?", (ids[1],))
    for orden in _separar_ordenes(esquema):
        if "UPDATE" in orden:  # lo demás ya está
            base.ejecutar(orden)
    fichas = {p.nombre: p.parametros.ficha for p in programas.todos(base)}
    assert fichas["Otro nombre"] == "detallada" and fichas["Costura"] == "sencilla"
    assert json.loads(Parametros().como_texto())["ficha"] == "sencilla"


# --- Registros de años anteriores ---


def _excel(carpeta, *filas, nombre="Anteriores.xlsx"):
    """Cada fila es un diccionario; lo que falte queda vacío."""
    comun = {"Año": "2025", "Curso oficial": "Inicial", "Estado": "Graduado"}
    destino = carpeta / nombre
    escribir_hoja(destino, [(anteriores.HOJA, "", list(anteriores.COLUMNAS), [[(comun | f).get(c, "") for c in anteriores.COLUMNAS] for f in filas])])
    return destino


ZOILA = {"Apellidos": "Inventada Zeta", "Nombres": "Zoila Beatriz", "Fecha de nacimiento": "5/3/2008", "Código MINEDUC": "A123BCD", "Sexo": "F"}


def test_traer_junta_a_la_misma_persona_y_no_repite(base, tmp_path):
    archivo = _excel(tmp_path, ZOILA | {"Nota": "87"}, ZOILA | {"Año": "2026", "Curso oficial": "Intermedio", "Nota": "91.5", "Grupo": "L1"},
                     {"Apellidos": "Otra Cosa", "Nombres": "Ciro Abel", "Estado": "Retirado", "Por revisar": "Falta su documento"})
    programa = base.programa_id
    plan = anteriores.preparar(base, programa, archivo)
    assert [f[:5] for f in plan.por_anio()] == [(2025, 2, 1, 0, 1), (2026, 1, 1, 0, 0)] and len(plan.personas) == 2
    antes = len(respaldo.automaticos())
    hecho = anteriores.guardar(base, programa, plan, {})
    assert (hecho.registros, hecho.nuevas) == (3, 2) and len(respaldo.automaticos()) == antes + 1
    zoila = next(p for p in personas.buscar(base, "zoila inventada"))
    historia = personas.trayectoria(base, zoila.id)
    assert [(h["periodo"], h["oficial"], h["estado"], h["nota"], h["grupos"]) for h in historia] == [
        ("Ciclo 2026", "Intermedio", "graduado", 91.5, "L1"), ("Ciclo 2025", "Inicial", "graduado", 87.0, "")]
    otra_vez = anteriores.preparar(base, programa, archivo)
    assert otra_vez.repetidos == 2 and len(otra_vez.personas) == 1  # Ciro no tiene fecha ni documento: hay que decidir
    assert otra_vez.personas[0].por_decidir


def test_traer_completa_sin_cambiar_lo_escrito(base, tmp_path):
    suya = personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Inventada Zeta", "nacimiento": "2008-03-05"}, {MINEDUC: "a123bcd"})
    plan = anteriores.preparar(base, base.programa_id, _excel(tmp_path, ZOILA))
    assert plan.personas[0].ya_es == suya
    anteriores.guardar(base, base.programa_id, plan, {})
    datos = personas.leer(base, suya)
    assert datos["nombres"] == "Zoila" and datos["sexo"] == "F" and datos["documentos"][MINEDUC] == "a123bcd"


def test_filas_con_errores_se_explican(base, tmp_path):
    plan = anteriores.leer(_excel(tmp_path, ZOILA | {"Año": "20255"}, ZOILA | {"Estado": "Aprobada"}, ZOILA | {"Nota": "120"}, ZOILA | {"Nombres": ""},
                                  ZOILA | {"Fecha de nacimiento": "31/2/2008"}, ZOILA))
    assert len(plan.errores) == 5 and len(plan.registros) == 1 and plan.errores[0].startswith("Fila 5")
    with pytest.raises(ValueError, match="Registros"):
        anteriores.leer(_hoja_ajena(tmp_path))


def _hoja_ajena(carpeta):
    escribir_hoja(carpeta / "otra.xlsx", [("Lista", "", ["Nombre"], [["Zoila"]])])
    return carpeta / "otra.xlsx"


def test_un_documento_no_queda_en_dos_fichas(base, tmp_path):
    plan = anteriores.leer(_excel(tmp_path, ZOILA, {"Apellidos": "Distinto Total", "Nombres": "Abel Ciro", "Código MINEDUC": "A123BCD"}))
    assert MINEDUC not in plan.personas[1].datos.documentos and "A123BCD" in plan.registros[1].por_revisar


def test_si_algo_falla_no_se_guarda_nada(base, tmp_path, monkeypatch):
    plan = anteriores.preparar(base, base.programa_id, _excel(tmp_path, ZOILA, {"Apellidos": "Otra Cosa", "Nombres": "Ciro Abel"}))
    cuantas, inscribir = len(personas.buscar(base)), anteriores._inscribir
    monkeypatch.setattr(anteriores, "_inscribir", lambda *a: inscribir(*a) if a[3].fila == 5 else 1 / 0)
    with pytest.raises(ZeroDivisionError):
        anteriores.guardar(base, base.programa_id, plan, {})
    assert len(personas.buscar(base)) == cuantas and not anteriores.resumen(base, base.programa_id)


def test_la_ventana_pide_decidir_los_casos_dudosos(base, app, tmp_path):
    personas.guardar(base, None, {"nombres": "Zoila Beatriz", "apellidos": "Inventada Zeta", "nacimiento": "2008-03-05"}, {})
    ventana = DialogoTraer(None, base, programas.leer(base))
    ventana.abrir(_excel(tmp_path, ZOILA, {"Apellidos": "Otra Cosa", "Nombres": "Ciro Abel"}))
    lista = next(iter(ventana._listas.values()))
    assert lista.count() == 3 and not ventana._dudas.isHidden()
    lista.setCurrentIndex(lista.findData(OTRA))
    ventana.aceptar()
    assert ventana.resumen == "Al historial: 2 registros. Fichas nuevas: 2"
    ventana.deleteLater()


def test_corregir_un_registro_anterior(base, ficha, tmp_path):
    anteriores.guardar(base, base.programa_id, anteriores.preparar(base, base.programa_id, _excel(tmp_path, ZOILA | {"Por revisar": "Nota distinta"})), {})
    zoila = personas.buscar(base, "zoila inventada")[0]
    assert zoila.anteriores == (("graduado", True),)
    ficha.cargar(zoila.id)
    ficha._trayectoria.selectRow(0)
    assert ficha._corregir_registro.isEnabled()
    ventana = DialogoRegistroAnterior(ficha, base, ficha._registro_elegido())
    ventana.duda.setText("")
    ventana.nota.setText("77")
    ventana.aceptar()
    registro = personas.trayectoria(base, zoila.id)[0]
    assert registro["nota"] == 77 and registro["por_revisar"] is None
    assert any(c.accion == "corregir registro" for c in personas.historial(base, zoila.id))
    assert anteriores.resumen(base, base.programa_id) == [(2025, "Inicial", 1, 1, 0, 0, 0)]


def test_leer_un_excel_guardado_por_otro_programa(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    libro = openpyxl.Workbook()
    libro.active.title = "Hoja ñ"
    libro.active.append(["Fecha", None, "Número", "Texto"])
    libro.active.append([])
    libro.active.append([date(2010, 3, 5), None, 7.0, " con espacios "])
    libro.save(tmp_path / "x.xlsx")
    filas = leer_hojas(tmp_path / "x.xlsx")["Hoja ñ"]
    assert filas[0] == ["Fecha", "", "Número", "Texto"] and filas[1] == [] and filas[2][2:] == ["7", "con espacios"]
    assert fecha_de(filas[2][0]) == fecha_de("5/3/2010") == fecha_de("2010-03-05") == date(2010, 3, 5)
    (tmp_path / "malo.xlsx").write_text("no es un Excel")
    with pytest.raises(ValueError, match="No se pudo leer"):
        leer_hojas(tmp_path / "malo.xlsx")


# --- Fichas parecidas ---


def _tres_zoilas(base):
    comun = {"apellidos": "Inventada Zeta", "nacimiento": "2008-03-05"}
    return (personas.guardar(base, None, comun | {"nombres": "Zoila Beatriz", "telefono": "11111111"}, {MINEDUC: "A123BCD"}),
            personas.guardar(base, None, comun | {"nombres": "Zoila Beatris", "municipio": "Esquipulas"}, {MINEDUC: "a123-bcd"}),
            personas.guardar(base, None, comun | {"nombres": "Zoila", "telefono": "22222222", "nacimiento": "2008-05-03"}, {}))


def _de(base, *ids):
    return next((g for g in parecidas.buscar(base) if set(ids) & set(g.ids)), None)


def test_reune_las_que_se_parecen(base):
    ids = _tres_zoilas(base)
    otra = personas.guardar(base, None, {"nombres": "Zoila Beatriz", "apellidos": "Inventada Zeta", "nacimiento": "1970-11-28"}, {})
    grupo = _de(base, *ids)
    assert set(grupo.ids) == set(ids) and otra not in grupo.ids  # el mismo nombre con una fecha muy distinta es otra persona
    parecidas.son_distintas(base, ids)
    assert _de(base, *ids) is None
    parecidas.olvidar(base, ids)
    assert _de(base, *ids)


def test_unir_tres_corrigiendo_el_resultado_y_deshacer(base, app):
    ids = _tres_zoilas(base)
    antes = [personas.leer(base, i) for i in ids]
    ventana = DialogoParecidas(None, base)
    ventana.tabla.selectRow(next(n for n, g in enumerate(ventana._grupos) if ids[0] in g.ids))
    ventana._al_revisar()
    union = ventana.union
    union.queda["telefono"].setText("33333333")
    union.queda["nacimiento"].setText("99/99")
    union.unir.click()
    assert not ventana.uniones and not union.error.isHidden()
    union.queda["nacimiento"].setText("5/3/2008")
    cuantos = len(ventana._grupos)
    union.unir.click()
    assert ventana.hojas.currentIndex() == 0 and len(ventana._grupos) == cuantos - 1  # regresa a la lista
    (unidas, queda), = ventana.uniones
    final = personas.leer(base, queda)
    assert (final["telefono"], final["municipio"], final["nacimiento"]) == ("33333333", "Esquipulas", "2008-03-05")
    assert sum(personas.leer(base, i)["anulado_en"] is None for i in ids) == 1
    parecidas.separar(base, unidas, queda)
    sin_fecha = lambda d: {c: v for c, v in d.items() if c not in ("modificado_en", "version")}  # noqa: E731
    assert [sin_fecha(personas.leer(base, i)) for i in ids] == [sin_fecha(d) for d in antes] and base.esta_sana()
    ventana.deleteLater()


def test_dejar_fuera_una_del_grupo(base, app):
    ids = _tres_zoilas(base)
    ventana = DialogoParecidas(None, base, ids)
    ventana.union.incluidas[2].setChecked(False)
    assert ventana.union.unir.text() == "Unir las 2 marcadas"
    ventana.union.unir.click()
    assert personas.leer(base, ids[2])["anulado_en"] is None and set(ventana.uniones[0][0]) == set(ids[:2])
    ventana.deleteLater()


# --- Personas desde Excel ---


@pytest.mark.parametrize("escrito, primero, nombres, apellidos", [
    ("Zoila Beatriz Inventada de León", False, "Zoila Beatriz", "Inventada de León"),
    ("Inventada de León Zoila Beatriz", True, "Zoila Beatriz", "Inventada de León"),
    ("Inventada Zeta, Zoila", False, "Zoila", "Inventada Zeta"), ("Zoila Zeta", False, "Zoila", "Zeta"), ("Zoila", False, "Zoila", "")])
def test_separar_el_nombre(escrito, primero, nombres, apellidos):
    assert desde_excel.separar_nombre(escrito, primero) == (nombres, apellidos)


def _lista(tmp_path, *filas):
    archivo = tmp_path / "lista.xlsx"
    escribir_hoja(archivo, [("Personas", "", [t for t, *_ in desde_excel.COLUMNAS], [[*f, *[""] * (len(desde_excel.COLUMNAS) - len(f))] for f in filas])])
    return archivo


def test_varias_personas_desde_una_lista(base, app, tmp_path):
    ya = personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Inventada Zeta", "telefono": "11111111"}, {})
    casi = personas.guardar(base, None, {"nombres": "Teodoro Abel", "apellidos": "Ficticio Zeta"}, {})
    archivo = _lista(tmp_path, ["Inventada Zeta", "Zoila", "", "", "5/3/2010", "Mujer", "Maya", "Ch'orti'", "", "22222222"],
                     ["Ficticio Zeta", "Teodoro"], ["Imaginaria", "Ursula", "1234567800101", "", "", "x"], ["Sobra", "Alguien"])
    ventana = DialogoDesdeExcel(None, base)
    ventana.abrir(archivo)
    assert [lista.currentData() for lista in ventana._listas] == [ya, DECIDIR, "", ""]
    assert "sexo" in ventana.tabla.item(2, 3).text() and "DPI" in ventana.tabla.item(2, 3).text()
    antes = base.fila("SELECT COUNT(*) FROM persona")[0]
    with pytest.raises(ValueError, match="Decida"):
        ventana.revisar()
    assert base.fila("SELECT COUNT(*) FROM persona")[0] == antes
    ventana.tabla.item(1, 1).setText("Teodoro Abel")  # al corregirlo, ya se sabe quién es
    assert ventana._listas[1].currentData() == casi
    ventana._listas[3].setCurrentIndex(ventana._listas[3].findData(NO_AGREGAR))
    ventana.revisar()
    assert ventana.ids[:2] == [ya, casi] and len(ventana.ids) == 3 and base.fila("SELECT COUNT(*) FROM persona")[0] == antes + 1
    suya = personas.leer(base, ya)
    assert (suya["telefono"], suya["nacimiento"], suya["sexo"], suya["comunidad_linguistica"]) == ("11111111", "2010-03-05", "F", 5)
    ventana.deleteLater()


def test_un_documento_no_queda_en_dos_personas(base, app, tmp_path):
    ventana = DialogoDesdeExcel(None, base)
    ventana.abrir(_lista(tmp_path, ["Imaginaria", "Ursula", "1234567890101"], ["Ficticio", "Abel", "1234567890101"]))
    with pytest.raises(ValueError, match="dos personas"):
        ventana.revisar()
    ventana.deleteLater()


def test_la_planilla_de_la_actividad_se_lee_de_regreso(base):
    a = Actividad(titulo="Taller", oficina="Oficina de prueba", fechas=[Fecha(date(2027, 2, 4)), Fecha(date(2027, 2, 5))])
    actividades.guardar(base, a)
    quien = personas.guardar(base, None, {"nombres": "Zoila Beatriz", "apellidos": "Inventada Zeta", "sexo": "F", "etnia": "Maya",
                                          "nacionalidad": "Hondureña", "comunidad_linguistica": 5}, {CUI: "1234567890101"})
    a.asistentes = {f.id: [quien] for f in a.fechas}
    actividades.guardar(base, a)
    hecha = emitir.emitir_planilla_de_actividad(base, a, a.fechas, True)
    fila, = desde_excel.leer(base, hecha.archivo)  # está en dos fechas y se lee una vez
    assert fila.ficha == quien
    assert fila.datos == {"nombres": "Zoila Beatriz", "apellidos": "Inventada Zeta", "sexo": "F", "etnia": "Maya", "nacionalidad": "Hondureña",
                          "comunidad_linguistica": 5, "nacimiento": None}
    vacia = emitir.emitir_planilla_de_actividad(base, a, a.fechas[:1], False)
    with pytest.raises(ValueError, match="ninguna persona"):
        desde_excel.leer(base, vacia.archivo)


# --- Documentos de trabajo ---


@pytest.fixture
def carpeta(base):
    lugar = rutas.carpeta_de_trabajo()
    (lugar / "Planillas").mkdir(parents=True)
    foto = QImage(60, 40, QImage.Format.Format_RGB32)
    foto.fill(0xFFFFFF)
    foto.save(str(lugar / "Planillas" / "hoja.png"))
    (lugar / "carta.docx").write_bytes(b"una carta")
    (lugar / "~$carta.docx").write_bytes(b"provisional de Word")
    return lugar


def _uno(base, nombre):
    return next(d for d in trabajo.todos(base) if d.nombre == nombre)


def test_detecta_clasifica_y_reconoce_lo_que_se_mueve(base, carpeta):
    assert {(d.ruta, d.tipo) for d in trabajo.todos(base)} == {("Planillas/hoja.png", ""), ("carta.docx", "")}
    trabajo.anotar(base, _uno(base, "carta.docx"), tipo="Carta u oficio", nota="para la dirección")
    trabajo.mover(base, _uno(base, "carta.docx"), "Cartas/2027")
    assert _uno(base, "carta.docx").carpeta == "Cartas/2027" and _uno(base, "carta.docx").tipo == "Carta u oficio"
    (carpeta / "Cartas/2027/carta.docx").rename(carpeta / "otro nombre.docx")  # desde Windows
    assert _uno(base, "otro nombre.docx").nota == "para la dirección"
    (carpeta / "Cartas/2027/otro nombre.docx").write_bytes(b"distinta")
    trabajo.mover(base, next(d for d in trabajo.todos(base) if d.ruta == "otro nombre.docx"), "Cartas/2027")
    assert sorted(a.name for a in (carpeta / "Cartas/2027").iterdir()) == ["otro nombre (2).docx", "otro nombre.docx"]  # no reemplaza
    for mala in ("a:b", ".oculta"):
        with pytest.raises(ValueError):
            trabajo.carpeta_valida(mala)
    assert trabajo.carpeta_valida(" Planillas \\ Marzo /") == "Planillas/Marzo" and trabajo.carpeta_valida("../fuera") == "fuera"
    assert base.esta_sana()


@pytest.fixture
def pagina(base, app, carpeta):
    PREFERENCIAS.base = base
    una = PaginaTrabajo(base)
    una.show()
    una.al_mostrar()
    yield una
    una.close()
    una.deleteLater()
    PREFERENCIAS.base = None


def _elegir(pagina, nombre):
    pagina.tabla.selectRow(next(n for n, d in enumerate(pagina._vistos) if d.nombre == nombre))


def test_clasificar_varios_no_borra_lo_demas(base, pagina, monkeypatch):
    trabajo.anotar(base, _uno(base, "carta.docx"), nota="se conserva")
    pagina.al_mostrar()
    pagina.tabla.marcar_visibles()

    def llenar(ventana):
        ventana.tipo.setEditText("Informe")
        ventana.revisar()
        return True
    monkeypatch.setattr(DialogoClasificar, "exec", llenar)
    pagina.clasificar()
    assert {(d.nombre, d.tipo, d.nota, d.carpeta) for d in trabajo.todos(base)} == {
        ("carta.docx", "Informe", "se conserva", ""), ("hoja.png", "Informe", "", "Planillas")}


def test_de_la_hoja_al_grupo_y_a_la_actividad(base, pagina, monkeypatch):
    ids = [personas.guardar(base, None, {"nombres": n, "apellidos": "Inventada Zeta", "nacimiento": "2005-01-01"}, {}) for n in ("Zoila", "Ursula")]
    _elegir(pagina, "hoja.png")
    assert pagina._copiar.isEnabled() and not pagina._grupo.isEnabled()
    trabajo.agregar_personas(base, trabajo.anotar(base, pagina.elegido(), copiado=1), ids)
    pagina.al_mostrar()
    assert pagina._grupo.isEnabled() and pagina.tabla.item(pagina.tabla.currentRow(), 4).text() == "2 copiados"
    grupo = consultas.grupos(base, 2027)[0]

    def elegir_grupo(ventana):
        ventana.grupo.setCurrentIndex(next(n for n in range(ventana.grupo.count()) if ventana.grupo.itemData(n).id == grupo.id))
        return True
    monkeypatch.setattr(DialogoGrupo, "exec", elegir_grupo)
    pagina.a_un_grupo()
    assert set(ids) <= {p["id"] for p in grupos.inscritos(base, grupo.id)}
    a = Actividad(titulo="Taller", oficina="Oficina de prueba", fechas=[Fecha(date(2027, 2, 4))])
    actividades.guardar(base, a)

    def elegir_actividad(ventana):
        ventana.actividad.setCurrentIndex(ventana.actividad.findData(a.id))
        return True
    monkeypatch.setattr(DialogoActividad, "exec", elegir_actividad)
    pagina.a_una_actividad()
    pagina.a_una_actividad()  # otra vez no repite nada
    guardada = actividades.leer(base, a.id)
    assert set(guardada.asistentes[a.fechas[0].id]) == set(ids) and len(guardada.asistentes[a.fechas[0].id]) == 2
    (hoja,) = guardada.adjuntos
    assert hoja.clase == "asistencia" and hoja.digitalizada
    assert _uno(base, "hoja.png").enlace == f"Grupo {grupo.codigo}. Taller" and base.esta_sana()


def test_unir_fichas_conserva_a_la_persona_en_el_documento(base, carpeta):
    una, otra = (personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Zeta"}, {}) for _ in range(2))
    documento = trabajo.anotar(base, _uno(base, "hoja.png"))
    trabajo.agregar_personas(base, documento, [otra])
    personas.unir(base, una, otra)
    assert trabajo.personas_de(base, documento) == [una]


# --- Pantallas en paralelo ---


@pytest.fixture
def ventana(base, app):
    v = VentanaPrincipal(base)
    v.resize(1300, 800)
    v.show()
    yield v
    v._vigia.stop()
    for suelta in list(v.sueltas):
        suelta.panel = None
        suelta.close()
    v.hide()
    v.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    PREFERENCIAS.base = None


def test_dos_y_tres_pantallas_y_de_regreso_a_una(base, ventana):
    otro = base.fila("SELECT id FROM programa WHERE nombre = 'CECMERT'")[0]
    propio = base.programa_id
    ventana.ir_a("grupos")
    ventana.abrir_al_lado("grupos", otro)
    izquierda, derecha = ventana.paneles
    assert ventana.panel is derecha and base.programa_id == propio and derecha.base.programa_id == otro  # cada una con su proyecto
    assert izquierda.franja.isVisible() and derecha.franja._titulo.text() == "CECMERT: Grupos"
    assert abs(izquierda.width() - derecha.width()) < 20
    ventana.ir_a("Personas")                      # el menú trabaja con la activa
    assert (izquierda.actual, derecha.actual) == ("grupos", "Personas")
    ventana.dejar(3)
    tercera = ventana.paneles[2]
    assert tercera.y() > derecha.y() and tercera.width() == derecha.width() and izquierda.height() > tercera.height() * 1.8
    ventana.abrir_al_lado("Inicio")               # una cuarta ya no cabe: va en su ventana
    assert len(ventana.paneles) == 3 and len(ventana.sueltas) == 1
    ventana.cerrar_panel(derecha)
    ventana.dejar(1)
    assert ventana.paneles == [izquierda] == [ventana.panel] and not izquierda.franja.isVisible()
    ventana.cerrar_panel(izquierda)               # la última no se cierra
    assert ventana.paneles == [izquierda]


def test_lo_que_cambia_en_una_se_ve_en_la_otra(base, ventana):
    ventana.ir_a("Personas")
    ventana.abrir_al_lado("Personas")
    una, otra = ventana.paneles
    antes = len(una.pagina("Personas").lista.en_la_lista())
    personas.guardar(otra.base, None, {"nombres": "Zoila", "apellidos": "Inventada Zeta"}, {})
    una.al_volver_a_el()
    assert len(una.pagina("Personas").lista.en_la_lista()) == antes + 1
    quien = base.fila("SELECT id FROM persona WHERE anulado_en IS NULL")[0]
    for panel in (una, otra):
        panel.abrir_ficha(quien)
    otra.pagina("Personas").ficha.campos["observaciones"].setPlainText("Llega en bus")
    ventana._vigilar()
    assert una.franja._aviso.isVisible() and otra.franja._aviso.isVisible()   # la misma ficha en las dos
    personas.guardar(base, quien, {"observaciones": "Llega en bus"}, {})
    otra.pagina("Personas").ficha.cargar(quien)
    una.al_volver_a_el()
    ventana._vigilar()
    assert una.pagina("Personas").ficha.campos["observaciones"].toPlainText() == "Llega en bus" and not una.franja._aviso.isVisible()


def test_sacar_a_otra_ventana_y_regresarla(base, ventana, monkeypatch):
    ventana.abrir_al_lado("Personas")
    panel = ventana.paneles[1]
    ventana.cambiar_de_lugar(panel)
    suelta, = ventana.sueltas
    assert ventana.paneles != [panel] and suelta.isVisible() and suelta.windowTitle() == "Personas" and panel.isVisible()
    base.responsable_id = "otra"                  # es la misma sesión
    assert panel.base.responsable_id == "otra"
    ventana.cambiar_de_lugar(panel)
    assert ventana.paneles[1] is panel and not ventana.sueltas and panel.isVisible()
    panel.pagina("Personas").abrir_ficha("")
    panel.pagina("Personas").ficha.campos["nombres"].setText("Zoila")
    monkeypatch.setattr(panel.pagina("Personas").ficha, "puede_salir", lambda: False)
    ventana.cerrar_panel(panel)
    assert panel in ventana.paneles and not ventana.close()  # hay algo sin guardar y se prefirió seguir


def test_se_abre_con_las_mismas_pantallas(base, ventana):
    ventana.ir_a("grupos")
    ventana.abrir_al_lado("Trabajo")
    ventana._recordar_donde_se_quedo()
    nueva = VentanaPrincipal(base)
    assert [p.actual for p in nueva.paneles] == ["grupos", "Trabajo"] and nueva.panel is nueva.paneles[0]
    nueva._vigia.stop()
    nueva.deleteLater()


# --- Planilla de inscripción ---


def _letras(archivo) -> str:
    raiz = Paquete(archivo).leer("word/document.xml")
    return "\n".join("".join(p.itertext("{*}t")) for p in raiz.iter("{*}p"))


def _nueva(base, **datos):
    return personas.guardar(base, None, {"nombres": "Ana María de los Ángeles", "apellidos": "de León Ejemplo", **datos}, {CUI: "1234567890101"})


def test_la_planilla_de_inscripcion_lleva_los_datos_de_la_ficha(base, tmp_path):
    grupo = consultas.grupos(base, 2027)[0]
    menor = _nueva(base, nacimiento="2015-03-05", sexo="F", etnia="No indígena", estado_civil="Soltero(a)", hijos=0)
    datos = inscripcion.datos_de(base, menor, grupo, date(2027, 1, 12))
    assert [datos[c] for c in ("nombre1", "nombre2", "nombre3", "apellido1", "apellido2")] == ["Ana", "María", "de los Ángeles", "de León", "Ejemplo"]
    assert (datos["tipo_documento"], datos["sexo"], datos["hijos"], datos["pueblo"], datos["comunidad"]) == ("Partida", "Femenino", "0", "Ladino", "No indígena")
    adulta = _nueva(base, nacimiento="1990-03-05")
    assert inscripcion.datos_de(base, adulta)["tipo_documento"] == "DPI" and not inscripcion.datos_de(base, adulta)["curso"]
    destino = tmp_path / "p.docx"
    inscripcion.crear(base, [menor, adulta], destino, grupo, date(2027, 1, 12))
    letras = _letras(destino)
    assert "«" not in letras and letras.count("FICHA DE PREINSCRIPCIÓN") == 2 and grupo.nombre_curso in letras
    assert "12/01/2027" in letras and letras.count("05/03/1990") == 1
    assert Paquete(destino).partes["word/document.xml"].count(b"pageBreakBefore") == 1  # la segunda empieza en otra hoja


def test_sin_grupo_la_planilla_usa_el_que_tiene_hoy(base):
    grupo = consultas.grupos(base, 2027)[0]
    persona = next(p["id"] for p in grupos.inscritos(base, grupo.id) if not p["ademas"])
    assert [g for _, g in consultas.grupos_de_persona(base, persona)] == [grupo]
    assert inscripcion.datos_de(base, persona)["horario"]


def test_la_ficha_detallada_guarda_lo_de_la_planilla(base, ficha):
    persona = _nueva(base, nacimiento="1990-03-05")
    ficha.cargar(persona)
    ficha._poner_version("detallada")
    assert ficha.campos["lateralidad"].isVisible() and not ficha.campos["cambio_pais"].isEnabled()
    for clave, valor in {"lateralidad": "Zurdo(a)", "hijos": 2, "escolaridad": "Primaria", "area": "Rural", "cambio_residencia": "Sí"}.items():
        poner_en_control(ficha.campos[clave], valor)
    ficha._segun_cambio_de_residencia()
    assert ficha.campos["cambio_pais"].isEnabled()
    assert ficha.guardar()
    guardada = personas.leer(base, persona)
    assert (guardada["lateralidad"], guardada["hijos"], guardada["area"], guardada["cambio_residencia"]) == ("Zurdo(a)", 2, "Rural", "Sí")
    ficha._poner_version("sencilla")
    assert not ficha.campos["lateralidad"].isVisible() and "lateralidad" in ficha._no_se_ve.text()


def test_ventana_de_la_planilla_de_inscripcion(base, app, tmp_path, monkeypatch):
    ids = [_nueva(base), _nueva(base, nacimiento="1990-03-05")]
    ventana = DialogoInscripcion(None, base, ids)
    assert ventana.lista.rowCount() == 2 and ventana.lista.item(0, 2).text() != "Ninguno"
    destino = tmp_path / "salida.docx"
    monkeypatch.setattr("cmc.pantallas.inscripcion.elegir_destino", lambda *_: destino)
    monkeypatch.setattr("cmc.pantallas.inscripcion.abrir", lambda _: None)
    monkeypatch.setattr("cmc.pantallas.inscripcion.confirmar", lambda *_, **__: True)
    ventana.guardar.click()
    assert destino.exists() and ventana.result()
    ventana.deleteLater()


def test_ignorar_por_ahora_vuelve_en_otra_consulta(base, app):
    for apellidos in ("Repetida Inventada", "Repetida Inventada"):
        personas.guardar(base, None, {"nombres": "Zulma", "apellidos": apellidos, "nacimiento": "2001-02-03", "hijos": 2}, {})
    ventana = DialogoParecidas(None, base)
    cuantos = len(ventana._grupos)
    suyo = next(g.ids for g in ventana._grupos if "Zulma" in g.nombres[0])
    assert ventana._otra_vez.isHidden()
    ventana.revisar(suyo)
    ventana.union.ignorar.click()
    assert ventana.tabla.rowCount() == cuantos - 1 and "1 ignorado" in ventana._cuantos.text()
    ventana._otra_vez.click()
    assert ventana.tabla.rowCount() == cuantos
    ventana.revisar(suyo)
    assert ventana.union.queda["hijos"].currentData() == 2
    ventana.union.unir.click()
    assert ventana.uniones
    ventana.deleteLater()


# --- Grupos: cambiar, registrar al inscribir y doble clic ---


def test_cambiar_de_grupo_y_deshacerlo(base, app, monkeypatch):
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    antes, otro = pagina._grupos[0], pagina._grupos[3]
    ids = [p["id"] for p in pagina._inscritos if not p["ademas"]][:2]
    hechos = []
    pagina.hecho = lambda mensaje, deshacer=None: hechos.append((mensaje, deshacer))
    monkeypatch.setattr(DialogoCambiarGrupo, "exec", lambda v: (v.tabla.selectRow([g.id for g in v._grupos].index(otro.id)), v.aceptar(), v.result())[2])
    pagina.inscritos.marcar(ids)
    pagina._mover.click()
    assert hechos[0][0] == f"2 personas pasaron de {antes.codigo} a {otro.codigo}"
    assert set(ids) <= {p["id"] for p in grupos.inscritos(base, otro.id)} and not set(ids) & {p["id"] for p in grupos.inscritos(base, antes.id)}
    assert hechos[0][1]()
    assert set(ids) <= {p["id"] for p in grupos.inscritos(base, antes.id)} and not set(ids) & {p["id"] for p in grupos.inscritos(base, otro.id)}
    pagina.deleteLater()


def test_cambiar_de_grupo_no_toca_su_otro_grupo(base):
    uno, dos, tres = consultas.grupos(base, 2027)[:3]
    persona = _nueva(base, nacimiento="1990-03-05")
    for g in (uno, dos):
        grupos.inscribir(base, persona, g.id, date(2027, 2, 1))
    grupos.cambiar_de_grupo(base, persona, tres.id, date(2027, 3, 1), uno.id)
    esta = [g.codigo for g in (uno, dos, tres) if persona in {p["id"] for p in grupos.inscritos(base, g.id)}]
    assert esta == [dos.codigo, tres.codigo]


def test_registrar_dentro_de_inscribir_la_deja_marcada(base, app, monkeypatch):
    PREFERENCIAS.base = base
    grupo = consultas.grupos(base, 2027)[0]
    ventana = DialogoInscribir(None, base, grupo, 2027)

    def llenar_y_guardar(v):
        assert not v.ficha._inscripcion.isVisibleTo(v)
        for clave, valor in {"nombres": "Yadira", "apellidos": "Recién Llegada", "nacimiento": "5/3/2000"}.items():
            v.ficha.campos[clave].setText(valor)
        v.ficha.guardar()
        return v.result()

    monkeypatch.setattr(DialogoFicha, "exec", llenar_y_guardar)
    monkeypatch.setattr("cmc.pantallas.ficha.confirmar", lambda *_, **__: True)  # avisa que falta su DPI
    ventana.registrar.click()
    assert len(ventana.elegidas) == 1 and personas.leer(base, ventana.elegidas[0])["nombres"] == "Yadira"
    ventana.deleteLater()
    PREFERENCIAS.base = None


def test_doble_clic_en_los_inscritos_abre_la_ficha(base, app):
    pagina = PaginaGrupos(base)
    pagina.resize(1200, 900)
    pagina.show()
    pagina.al_mostrar()
    abiertas = []
    pagina.pide_ficha.connect(abiertas.append)
    app.processEvents()
    una = pagina.inscritos
    lugar = una.visualRect(una.model().index(1, 0)).center()
    QTest.mouseClick(una.viewport(), Qt.MouseButton.LeftButton, pos=lugar)
    QTest.mouseDClick(una.viewport(), Qt.MouseButton.LeftButton, pos=lugar)
    assert abiertas == [pagina._inscritos[1]["id"]] and not una.marcadas
    pagina.close()
    pagina.deleteLater()


# --- Respaldos programados y avisos ---


def test_respaldos_programados_y_avisos(base, tmp_path):
    momento = datetime(2027, 2, 1, 8)
    assert not programados.toca_en_este_equipo(base, momento, momento) and not programados.toca_la_copia(base, momento)
    assert [lugar for lugar, _ in programados.avisos(base, momento)] == ["usb"]  # lo que ya se avisaba
    carpeta = tmp_path / "nube"
    programados.guardar(base, programados.Plan(2, 7, str(carpeta), (("usb", 0), ("carpeta", 0), ("nube", 30))))
    assert not programados.toca_en_este_equipo(base, momento + timedelta(minutes=119), momento)
    assert programados.toca_en_este_equipo(base, momento + timedelta(hours=2), momento)
    assert programados.toca_la_copia(base, momento)
    with pytest.raises(respaldo.ErrorDeRespaldo):
        programados.copiar(base, momento)  # la carpeta no existe
    assert [lugar for lugar, _ in programados.avisos(base, momento)] == ["", "nube"]
    carpeta.mkdir()
    ajeno = carpeta / "Respaldo DMM 2020-01-01 08.00.cmcrespaldo"
    ajeno.write_text("de otro")
    for n in range(programados.COPIAS_QUE_QUEDAN + 2):
        hecha = programados.copiar(base, momento + timedelta(days=n))
    assert len(list(carpeta.glob("Copia*"))) == programados.COPIAS_QUE_QUEDAN and ajeno.exists()
    assert respaldo.revisar(hecha).totales["personas"] > 0 and respaldo.historial()[0].es_externo
    ultimo = momento + timedelta(days=n)
    assert not programados.toca_la_copia(base, ultimo + timedelta(days=6)) and programados.toca_la_copia(base, ultimo + timedelta(days=7))
    respaldo.respaldar_externo(base, tmp_path / "m.cmcrespaldo", lugar="nube")
    assert not programados.avisos(base, datetime.now()) and respaldo.dias_sin_respaldo_externo(base, datetime.now()) is None


def test_la_ventana_respalda_sin_detenerse(base, app, tmp_path):
    PREFERENCIAS.base = base
    ventana = VentanaPrincipal(base)
    ventana.show()
    programados.guardar(base, programados.Plan(1, 1, str(tmp_path)))
    antes = len(respaldo.automaticos())
    ventana.respaldar_si_toca(datetime.now() + timedelta(hours=1))
    ventana._respaldando.wait()
    app.processEvents()
    assert ventana._respaldando is None and len(respaldo.automaticos()) == antes + 1 and len(list(tmp_path.glob("Copia*"))) == 1
    programados.guardar(base, programados.Plan(0, 1, str(tmp_path / "no está")))
    ventana.respaldar_si_toca(datetime.now() + timedelta(days=1))
    ventana._respaldando.wait()
    app.processEvents()
    assert "no se pudo guardar" in ventana.pagina("Inicio")._texto_aviso.text()
    ventana.respaldar_si_toca(datetime.now() + timedelta(days=1))
    assert ventana._respaldando is None  # espera una hora antes de volver a intentar
    ventana.close()
    ventana.deleteLater()


def test_programar_en_la_pantalla(base, app, tmp_path, monkeypatch):
    pagina = PaginaRespaldos(base)
    monkeypatch.setattr("cmc.pantallas.respaldos.QFileDialog.getExistingDirectory", lambda *_: "")
    pagina.cada_dias.setCurrentIndex(1)
    pagina._al_programar()
    assert pagina.cada_dias.currentData() == 0  # sin carpeta no queda programada
    monkeypatch.setattr("cmc.pantallas.respaldos.QFileDialog.getExistingDirectory", lambda *_: str(tmp_path))
    pagina.cada_dias.setCurrentIndex(1)
    pagina._al_programar()
    pagina.avisos["nube"].setCurrentIndex(1)
    pagina._al_programar()
    assert programados.leer(base) == programados.Plan(0, 1, str(tmp_path), (("usb", 7), ("carpeta", 0), ("nube", 7)))
    pagina.deleteLater()

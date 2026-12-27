"""Lo nuevo de la versión 0.14.0."""

import json
from datetime import date

import pytest

from cmc.datos import personas, programas
from cmc.datos.base import CARPETA_ESQUEMA, _separar_ordenes
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas.controles import poner_en_control
from cmc.pantallas.ficha import Ficha
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.documentos.leer_hoja import fecha_de, leer_hojas
from cmc.pantallas.anteriores import OTRA, DialogoRegistroAnterior, DialogoTraer
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC
from cmc.reglas.requisitos import Parametros
from cmc.pantallas.unir import DialogoParecidas
from cmc.tareas import anteriores, parecidas, respaldo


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
    _todos_usan(base, "detallada")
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

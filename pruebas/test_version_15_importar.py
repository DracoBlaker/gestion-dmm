"""«Importar personas»: leer, juntar, comparar, corregir en la tabla y guardar. Todas las personas son inventadas."""

from datetime import date

import pytest

from cmc.datos import actividades, personas, programas
from cmc.datos.actividades import Actividad, Fecha
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.documentos.leer_hoja import leer_hojas
from cmc.pantallas.anteriores import DialogoRegistroAnterior
from cmc.pantallas.importar import CON_ANIOS, DECIDIR, QUE, REVISAR, DialogoImportar
from cmc.pantallas.controles import Lista
from cmc.reglas import importacion as reglas
from cmc.reglas.personas import CUI, MINEDUC
from cmc.tareas import anteriores, emitir, importar, personas_de_prueba, respaldo

ZOILA = {"Apellidos": "Inventada Zeta", "Nombres": "Zoila Beatriz", "Fecha de nacimiento": "5/3/2008", "Código MINEDUC": "A123BCD", "Sexo": "F"}
CIRO = {"Apellidos": "Otra Cosa", "Nombres": "Ciro Abel"}
CURSO = {"Año": "2025", "Curso oficial": "Inicial", "Estado": "Graduado"}


def _excel(carpeta, *filas, nombre="Lista.xlsx"):
    columnas = list(dict.fromkeys(c for f in filas for c in f))
    escribir_hoja(carpeta / nombre, [("Personas", "", columnas, [[f.get(c, "") for c in columnas] for f in filas])])
    return carpeta / nombre


def _leer(base, archivo, programa_id=None):
    lista, registro = importar.leer(archivo), importar.Registro(base, programa_id or base.programa_id)
    for p in lista.personas:
        registro.comparar(p)
    return registro, lista


def _guardar(base, archivo):
    return importar.guardar(*_leer(base, archivo))


@pytest.fixture
def ventana(base, app):
    una = DialogoImportar(None, base)
    yield una
    una.deleteLater()


def _fila(ventana, nombre):
    return next(n for n, r in enumerate(ventana._renglones) if r.que == "lista" and r.persona.nombre == nombre)


def _poner(ventana, fila, clave, escrito):
    ventana.tabla.item(fila, ventana._columna(clave)).setText(escrito)


# --- Leer y juntar ---


@pytest.mark.parametrize("escrito, primero, nombres, apellidos", [
    ("Zoila Beatriz Inventada de León", False, "Zoila Beatriz", "Inventada de León"),
    ("Inventada de León Zoila Beatriz", True, "Zoila Beatriz", "Inventada de León"),
    ("Inventada Zeta, Zoila", False, "Zoila", "Inventada Zeta"), ("Zoila Zeta", False, "Zoila", "Zeta"), ("Zoila", False, "Zoila", "")])
def test_separar_el_nombre(escrito, primero, nombres, apellidos):
    assert importar.separar_nombre(escrito, primero) == (nombres, apellidos)


@pytest.mark.parametrize("escrito, es", [("Pendiente", True), ("por decidir", True), ("Pendiente de entregar", True), ("N/A", True), ("---", True), ("xx", True),
                                         ("No", False), ("Ana Pendola", False), ("Finca El Pendiente", False), ("0", False), ("", False)])
def test_lo_provisional_no_es_un_dato(escrito, es):
    assert reglas.es_provisional(escrito) == es


def test_el_archivo_para_llenar_se_lee_de_regreso(tmp_path):
    importar.crear_archivo(tmp_path / "x.xlsx")
    hojas = leer_hojas(tmp_path / "x.xlsx")
    titulos = next(f for f in hojas["Personas"] if "Apellidos" in f)
    assert [reglas.TITULOS[importar.sin_tildes(t)] for t in titulos] == [c.clave for c in reglas.COLUMNAS]
    with pytest.raises(ValueError, match="ninguna persona"):
        importar.leer(tmp_path / "x.xlsx")


def test_un_archivo_sin_titulos_se_explica(tmp_path):
    escribir_hoja(tmp_path / "x.xlsx", [("Lista", "", ["Cosa"], [["Zoila"]])])
    with pytest.raises(ValueError, match="títulos"):
        importar.leer(tmp_path / "x.xlsx")


def test_la_misma_persona_en_varios_anios_y_no_se_repite(base, tmp_path):
    archivo = _excel(tmp_path, ZOILA | CURSO | {"Nota": "87"}, ZOILA | CURSO | {"Año": "2026", "Curso oficial": "Intermedio", "Nota": "91,5", "Grupo": "L1"},
                     CIRO | CURSO | {"Estado": "Retirado", "Por revisar": "Falta su documento"})
    registro, lista = _leer(base, archivo)
    assert [len(p.participaciones) for p in lista.personas] == [2, 1]
    antes = len(respaldo.automaticos())
    hecho = importar.guardar(registro, lista)
    assert (hecho.registros, hecho.nuevas) == (3, 2) and len(respaldo.automaticos()) == antes + 1
    zoila = personas.buscar(base, "zoila inventada")[0]
    assert [(h["periodo"], h["oficial"], h["estado"], h["nota"], h["grupos"]) for h in personas.trayectoria(base, zoila.id)] == [
        ("Ciclo 2026", "Intermedio", "graduado", 91.5, "L1"), ("Ciclo 2025", "Inicial", "graduado", 87.0, "")]
    _, otra_vez = _leer(base, archivo)
    assert [p.sin_novedad for p in otra_vez.personas] == [True, True]


def test_datos_distintos_entre_dos_filas_de_la_misma(base, tmp_path):
    _, lista = _leer(base, _excel(tmp_path, ZOILA | {"Teléfono": "11111111", "Observaciones": "Uno"}, ZOILA | {"Teléfono": "2222 2222", "Observaciones": "Dos"}))
    p, = lista.personas
    assert "2222 2222" in p.avisos["telefono"] and p.textos["observaciones"] == "Uno Dos"


def test_el_grado_queda_en_ese_anio_y_el_ultimo_en_su_ficha(base, tmp_path):
    filas = [ZOILA | CURSO | {"Año": a, "Curso oficial": c, "Grado de ese año": g} for a, c, g in
             (("2026", "TAC 2", "2.º básico"), ("2025", "TAC 1", "1.º básico"))]
    hecho = _guardar(base, _excel(tmp_path, *filas))
    assert [h["grado"] for h in personas.trayectoria(base, hecho.ids[0])] == ["2.º básico", "1.º básico"]
    assert personas.leer(base, hecho.ids[0])["grado"] == "2.º básico"


def test_si_algo_falla_no_se_guarda_nada(base, tmp_path, monkeypatch):
    registro, lista = _leer(base, _excel(tmp_path, ZOILA | CURSO, CIRO | CURSO))
    cuantas, agregar = len(personas.buscar(base)), anteriores.agregar
    veces = []
    monkeypatch.setattr(anteriores, "agregar", lambda *a: veces.append(1) or (agregar(*a) if len(veces) == 1 else 1 / 0))
    with pytest.raises(ZeroDivisionError):
        importar.guardar(registro, lista)
    assert len(personas.buscar(base)) == cuantas and not anteriores.resumen(base, base.programa_id)


def test_la_planilla_de_la_actividad_se_lee_de_regreso(base):
    a = Actividad(titulo="Taller", oficina="Oficina de prueba", fechas=[Fecha(date(2027, 2, 4)), Fecha(date(2027, 2, 5))])
    actividades.guardar(base, a)
    quien = personas.guardar(base, None, {"nombres": "Zoila Beatriz", "apellidos": "Inventada Zeta", "sexo": "F", "etnia": "Maya",
                                          "nacionalidad": "Hondureña", "comunidad_linguistica": 5}, {CUI: "1234567890101"})
    a.asistentes = {f.id: [quien] for f in a.fechas}
    actividades.guardar(base, a)
    _, lista = _leer(base, emitir.emitir_planilla_de_actividad(base, a, a.fechas, True).archivo)
    p, = lista.personas  # está en dos fechas y se lee una vez
    assert p.ficha == quien and p.sin_novedad and not lista.sin_reconocer
    assert {"sexo", "etnia", "nacionalidad", "comunidad_linguistica"} <= p.valores().keys()
    vacia = emitir.emitir_planilla_de_actividad(base, a, a.fechas[:1], False)
    with pytest.raises(ValueError, match="ninguna persona"):
        importar.leer(vacia.archivo)


# --- La ventana ---


def test_se_comparan_uno_debajo_del_otro_y_se_elige_cual_queda(base, ventana, tmp_path):
    suya = personas.guardar(base, None, {"nombres": "Zoila Beatriz", "apellidos": "Inventada Zeta", "nacimiento": "2008-03-05", "telefono": "11111111",
                                         "direccion": "El Olvido", "observaciones": "Usa lentes"}, {})
    ventana.abrir(_excel(tmp_path, ZOILA | {"Teléfono": "22222222", "Municipio": "Esquipulas", "Observaciones": "Llega tarde", "Correo": "Pendiente"}))
    n = _fila(ventana, "Inventada Zeta, Zoila Beatriz")
    assert [r.que for r in ventana._renglones] == ["lista", "ficha"]
    telefono, direccion = ventana._columna("telefono"), ventana._columna("direccion")
    assert [ventana.tabla.item(f, telefono).text() for f in (n, n + 1)] == ["22222222", "11111111"]
    assert ventana.tabla.item(n, direccion).text() == "El Olvido"  # lo que falta en la lista se toma de la ficha
    assert "Pendiente" in ventana.tabla.item(n, ventana._columna("correo")).toolTip() and not ventana.tabla.item(n, ventana._columna("correo")).text()
    assert not ventana._entre_distintos.isHidden()
    ventana._al_tocar(n, telefono)
    ventana.aceptar()
    datos = personas.leer(base, suya)
    assert (datos["telefono"], datos["municipio"], datos["sexo"], datos["direccion"], datos["correo"]) == ("22222222", "Esquipulas", "F", "El Olvido", None)
    assert datos["observaciones"] == "Usa lentes\nLlega tarde" and ventana.ids == [suya]


def test_lo_registrado_se_conserva_si_no_se_elige_otra_cosa(base, ventana, tmp_path):
    suya = personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Inventada Zeta", "nacimiento": "2008-03-05"}, {MINEDUC: "a123bcd"})
    ventana.abrir(_excel(tmp_path, ZOILA))
    ventana.aceptar()
    datos = personas.leer(base, suya)
    assert datos["nombres"] == "Zoila" and datos["sexo"] == "F" and datos["documentos"][MINEDUC] == "a123bcd"


def test_quien_ya_esta_registrada_igual_queda_sin_marca(base, ventana, tmp_path):
    archivo = _excel(tmp_path, ZOILA)
    _guardar(base, archivo)
    ventana.abrir(archivo)
    marca = ventana.tabla.item(0, 0)
    assert marca.checkState().value == 0 and not marca.flags() & marca.flags().ItemIsEnabled
    ventana.aceptar()
    assert "nada que importar" in ventana.error.text()
    para_un_grupo = DialogoImportar(None, base, "al grupo A1")   # aquí sí hace falta: se inscribirá
    para_un_grupo.abrir(archivo)
    para_un_grupo.aceptar()
    assert len(para_un_grupo.ids) == 1
    para_un_grupo.deleteLater()


def test_los_casos_dudosos_se_deciden_en_la_tabla(base, ventana, tmp_path):
    suya = personas.guardar(base, None, {"nombres": "Ciro", "apellidos": "Otra Cosa"}, {})
    ventana.abrir(_excel(tmp_path, CIRO, ZOILA))
    assert [r.que for r in ventana._renglones] == ["lista", "parecida", "lista"] and ventana.tabla.item(0, QUE).text() == DECIDIR
    ventana.aceptar()
    assert "Decida si" in ventana.error.text() and not ventana.ids
    ventana._al_tocar(1, QUE)
    assert ventana.tabla.item(0, QUE).text() == "Completar su ficha" or ventana.tabla.item(0, QUE).text() == "Ya está registrada"
    ventana.deshacer()
    assert ventana.tabla.item(0, QUE).text() == DECIDIR
    ventana.decidir(0, "")
    ventana.aceptar()
    assert len(ventana.ids) == 2 and suya not in ventana.ids


def test_todo_se_corrige_ahi_mismo(base, ventana, tmp_path):
    casi = personas.guardar(base, None, {"nombres": "Teodoro Abel", "apellidos": "Ficticio Zeta"}, {})
    ventana.abrir(_excel(tmp_path, {"Apellidos": "Ficticio Zeta", "Nombres": "Tito", "Fecha de nacimiento": "31/2/2008"},
                         ZOILA | CURSO | {"Año": "20255", "Nota": "120"}))
    for clave, bien, falta in (("nacimiento", "3/2/2008", "31/2/2008"),):
        ventana.aceptar()
        assert falta in ventana.error.text()
        _poner(ventana, 0, clave, bien)
    _poner(ventana, 0, "nombres", "Teodoro Abel")  # al corregirlo, ya se sabe quién es
    assert ventana._renglones[0].persona.ficha == casi and ventana.error.isHidden()
    n = _fila(ventana, "Inventada Zeta, Zoila Beatriz")
    ventana.aceptar()
    assert "año" in ventana.error.text()
    _poner(ventana, n, "p_anio", "2025")
    _poner(ventana, n, "p_nota", "")
    ventana.aceptar()
    assert ventana.ids[0] == casi and personas.trayectoria(base, ventana.ids[1])[0]["nota"] is None


def test_quitar_la_marca_y_quitar_de_la_lista(base, ventana, tmp_path):
    antes = len(personas.buscar(base))
    ventana.abrir(_excel(tmp_path, ZOILA, CIRO, {"Apellidos": "Imaginaria", "Nombres": "Ursula"}))
    ventana.tabla.item(0, 0).setCheckState(ventana.tabla.item(0, 0).checkState().Unchecked)
    ventana._quitar(ventana._renglones[1].persona)
    ventana.aceptar()
    assert len(ventana.ids) == 1 and len(personas.buscar(base)) == antes + 1


def test_un_documento_no_queda_en_dos_personas(ventana, tmp_path):
    ventana.abrir(_excel(tmp_path, {"Apellidos": "Imaginaria", "Nombres": "Ursula", "DPI": "1234567890101"},
                         {"Apellidos": "Ficticio", "Nombres": "Abel", "DPI": "1234567890101"}))
    ventana.aceptar()
    assert "dos personas" in ventana.error.text() and not ventana.ids


def test_crear_el_proyecto_y_la_actividad_que_no_existen(base, ventana, tmp_path):
    ventana.abrir(_excel(tmp_path, ZOILA | CURSO | {"Proyecto": "Costura fina"}, CIRO | {"Actividad": "Taller de cestas", "Inicio": "4/5/2025"},
                         ZOILA | {"Actividad": "taller de cestas", "Inicio": "4/5/2025"}))
    ventana.aceptar()
    assert "No existe" in ventana.error.text()
    listas = ventana._que_falta.findChildren(Lista)
    assert len(listas) == 2
    for lista in listas:
        lista.setCurrentIndex(1)
    ventana.aceptar()
    nuevo = next(p for p in programas.todos(base) if p.nombre == "Costura fina")
    assert personas.trayectoria(base, ventana.ids[0])[0]["programa"] == "Costura fina" and nuevo.usa("grupos")
    hechas = base.filas("SELECT id FROM actividad WHERE lower(titulo) = 'taller de cestas'")
    assert len(hechas) == 1
    a = actividades.leer(base, hechas[0]["id"])
    assert [f.dia for f in a.fechas] == [date(2025, 5, 4)] and set(a.asistentes[a.fechas[0].id]) == set(ventana.ids)
    otra = DialogoImportar(None, base)  # la segunda vez ya están
    otra.abrir(tmp_path / "Lista.xlsx")
    assert otra._que_falta.isHidden() and all(x.ya_estaba for x in otra._lista.personas[0].participaciones)
    otra.deleteLater()


def test_una_actividad_que_ya_tenia_su_numero_lo_conserva(base, tmp_path):
    a = Actividad(titulo="Jornada vieja", oficina="Oficina de prueba", fechas=[Fecha(date(2025, 5, 4))], forma="cantidad", total=40)
    actividades.guardar(base, a)
    _guardar(base, _excel(tmp_path, ZOILA | {"Actividad": "Jornada vieja", "Año": "2025"}))
    leida = actividades.leer(base, a.id)
    assert leida.forma == "lista" and (leida.escrita, leida.reporta) == (40, "escrita") and len(leida.asistentes[leida.fechas[0].id]) == 1


def test_escribir_en_la_tabla_pegar_y_deshacer(base, ventana):
    ventana.escribir_aqui()
    ventana.tabla.setCurrentCell(0, ventana._columna("apellidos"))
    ventana.pegar("Pegada Uno\tMaría\t1/2/2000\tF\r\nPegada Dos\tJosé Abel\t2/2/2001\tM\r\n")
    assert [p.nombre for p in ventana._lista.personas[:3]] == ["Pegada Uno, María", "Pegada Dos, José Abel", "Sin nombre"]
    assert ventana.tabla.item(1, ventana._columna("sexo")).text() == "Hombre"
    ventana.deshacer()
    assert not any(p.textos for p in ventana._lista.personas)
    ventana.pegar("\n".join(f"Pegada {n}\tPersona" for n in range(20)))  # más filas que las que había
    assert sum(bool(p.textos) for p in ventana._lista.personas) == 20
    ventana.deshacer()
    _poner(ventana, 0, "apellidos", "Teclada Tres")
    _poner(ventana, 0, "nombres", "Rosa")
    ventana.aceptar()
    assert len(ventana.ids) == 1 and "fichas nuevas: 1" in ventana.resumen


def test_agregar_otro_anio_a_mano(base, ventana):
    ventana.escribir_aqui()
    _poner(ventana, 0, "apellidos", "Teclada Tres")
    _poner(ventana, 0, "nombres", "Rosa")
    ventana.columnas.setCurrentIndex(ventana.columnas.findData(CON_ANIOS))
    for clave, dato in (("p_anio", "2024"), ("p_curso", "Inicial"), ("p_estado", "ganado")):
        _poner(ventana, 0, clave, dato)
    ventana._otro_anio(ventana._lista.personas[0])
    ventana.aceptar()   # el renglón de más, vacío, no estorba
    assert [h["periodo"] for h in personas.trayectoria(base, ventana.ids[0])] == ["Ciclo 2024"]


def test_dos_veces_en_la_lista_se_unen(base, ventana):
    ventana.escribir_aqui()
    ventana.pegar("Inventada Zeta\tZoila Beatriz\t5/3/2008\nInventada Zeta\tZoila Beatriz\t5/3/2008\tF")
    assert "Se parece a" in ventana.tabla.item(1, REVISAR).text()
    ventana.aceptar()
    assert "dos veces" in ventana.error.text()
    uno, dos = ventana._lista.personas[:2]
    ventana._unir(uno, dos)
    ventana.aceptar()
    assert len(ventana.ids) == 1 and personas.leer(base, ventana.ids[0])["sexo"] == "F"


def test_poner_lo_mismo_en_todas_las_vacias(ventana):
    ventana.escribir_aqui()
    ventana.pegar("Uno\tMaría\nDos\tJosé\nTres\tAna")
    columna = ventana._columna("municipio")
    ventana.tabla.item(0, columna).setText("Esquipulas")
    menu = ventana.menu(ventana.tabla.model().index(0, columna))
    menu.actions()[0].trigger()
    assert [p.textos.get("municipio") for p in ventana._lista.personas[:4]] == ["Esquipulas"] * 3 + [None]
    assert ventana._lista.personas[1].textos["departamento"] == "Chiquimula"


def test_una_columna_con_otro_titulo_se_puede_usar(ventana, tmp_path):
    ventana.abrir(_excel(tmp_path, ZOILA | {"Cel. mamá": "44445555"}))
    assert ventana._lista.sin_reconocer == ["Cel. mamá"] and not ventana._decir_columnas.isHidden()
    _poner(ventana, 0, "telefono", "11112222")
    ventana.usar_columnas({"Cel. mamá": "encargado_telefono"})
    assert ventana._lista.personas[0].textos["telefono"] == "11112222"   # lo corregido se conserva
    assert ventana._lista.personas[0].textos["encargado_telefono"] == "44445555" and ventana._decir_columnas.isHidden()


# --- Corregir después un registro ---


def test_corregir_un_registro_anterior(base, app, tmp_path):
    from cmc.pantallas.ficha import Ficha
    ficha = Ficha(base)
    _guardar(base, _excel(tmp_path, ZOILA | CURSO | {"Por revisar": "Nota distinta"}))
    zoila = personas.buscar(base, "zoila inventada")[0]
    assert zoila.anteriores == (("graduado", True),)
    ficha.cargar(zoila.id)
    ficha._trayectoria.selectRow(0)
    assert ficha._corregir_registro.isEnabled()
    una = DialogoRegistroAnterior(ficha, base, ficha._registro_elegido())
    una.duda.setText("")
    una.nota.setText("77")
    una.aceptar()
    registro = personas.trayectoria(base, zoila.id)[0]
    assert registro["nota"] == 77 and registro["por_revisar"] is None
    assert any(c.accion == "corregir registro" for c in personas.historial(base, zoila.id))
    assert anteriores.resumen(base, base.programa_id) == [(2025, "Inicial", 1, 1, 0, 0, 0)]
    ficha.deleteLater()


# --- Personas ficticias ---


def test_las_personas_ficticias_tienen_su_trayectoria(base):
    cuantas = personas_de_prueba.agregar(base)
    assert cuantas == len(personas_de_prueba.PERSONAS) and personas_de_prueba.agregar(base) == 0
    assert next(p for p in programas.todos(base) if p.nombre == personas_de_prueba.COSTURA).en_este_equipo
    delia = personas.buscar(base, "muestra completa delia")[0]
    assert {(h["programa"], h["periodo"][-4:], h["estado"]) for h in personas.trayectoria(base, delia.id)} == {
        ("Costura (prueba)", "2024", "graduado"), ("Costura (prueba)", "2026", "graduado"), ("Centro de Computación", "2025", "graduado")}
    assert {f["titulo"] for f in base.filas("SELECT titulo FROM actividad")} == {personas_de_prueba.FERIA, personas_de_prueba.ROBOTICA}
    for datos, *_ in personas_de_prueba.PERSONAS:  # nada quedó sin entenderse
        for clave, dicho in datos.items():
            assert reglas.entender(clave, dicho) is not None
    assert base.fila("SELECT COUNT(*) FROM inscripcion WHERE por_revisar IS NOT NULL")[0] == 1


def test_el_excel_de_prueba_tiene_todos_los_casos(base, ventana, tmp_path):
    from excel_de_prueba import crear
    personas_de_prueba.agregar(base)
    ventana.abrir(crear(tmp_path))
    que = {r.persona.textos["apellidos"]: ventana.tabla.item(n, QUE).text() for n, r in enumerate(ventana._renglones) if r.que == "lista"}
    assert que == {"Ejemplo Trayectoria": "Completar su ficha", "Inventado Distinto": "Ya está registrada", "Muestra Completa": DECIDIR,
                   "Ensayo Varios Años": "Persona nueva", "Prueba Proyecto": "Persona nueva", "Prueba Actividad": "Persona nueva", "Simulado Corregir": "Persona nueva"}
    assert ventana._lista.sin_reconocer == ["Cel. del papá"] and len(ventana._que_falta.findChildren(Lista)) == 2

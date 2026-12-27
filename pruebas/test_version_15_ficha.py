"""La ficha de la 0.15.0: estudios, discapacidades, lugares, ficha de inscripción y filtros de personas."""

from datetime import date

import pytest

from cmc.datos import consultas, establecimientos, filtros, grupos, personas, programas
from cmc.pantallas.controles import Casillas, ListaEscribible, enlazar_lugares, leer_control, poner_en_control
from cmc.pantallas.ficha import Ficha
from cmc.pantallas.filtros import BarraDeFiltros, _Menu
from cmc.pantallas.grupos import PaginaGrupos
from cmc.pantallas.inscripcion import DialogoInscripcion
from cmc.reglas import catalogos, estudios, lugares
from cmc.tareas import inscripcion

NUEVA = {"nombres": "Zoila Inventada", "apellidos": "Prueba Quince", "sexo": "F", "nacimiento": "2010-05-05"}


@pytest.fixture
def ficha(base, app):
    una = Ficha(base)
    una.show()
    yield una
    una.deleteLater()


@pytest.mark.parametrize("estudia, grado, curso", [
    ("Sí", "Segundo básico", "TAC 2"), ("No", "Segundo básico", "Inicial"), ("No", "", "Inicial"),
    ("Sí", "Cuarto diversificado", "Inicial"), ("Sí", "Quinto diversificado", "Intermedio"), ("Sí", "Sexto primaria", ""), (None, "Primero básico", "")])
def test_el_curso_depende_de_si_estudia_en_educacion_ordinaria(estudia, grado, curso):
    assert estudios.curso_que_corresponde(estudia, grado)[0] == curso


def test_estudios_se_guardan_y_quedan_en_la_inscripcion(base, ficha):
    ficha.cargar(None)
    ficha._poner_version("detallada")
    for clave, valor in {**NUEVA, "nacimiento": "5/5/2010", "estudia": "Sí", "grado": "Segundo básico", "establecimiento": "Instituto Inventado",
                         "encargado": "Ana Prueba", "encargado_telefono": "55550000", "encargado_es": "Padre o madre"}.items():
        poner_en_control(ficha.campos[clave], valor)
    assert "TAC 2" in ficha._curso_sugerido.text() and "cursará en" in ficha._titulo_grado.text()
    ficha._recibe_notas.setChecked(True)
    ficha.documentos["CUI"].setText("1234567890101")
    assert ficha.sin_guardar() and ficha.guardar() and not ficha.sin_guardar()
    assert establecimientos.recibe_notas(base, "Instituto Inventado") and establecimientos.para_elegir(base)[0] == "Instituto Inventado"
    grupo = consultas.grupos(base, 2027)[0]
    grupos.inscribir(base, ficha.persona_id, grupo.id, date(2027, 2, 1))
    personas.guardar(base, ficha.persona_id, {"grado": "Tercero básico"}, {})
    assert personas.trayectoria(base, ficha.persona_id)[0]["grado"] == "Segundo básico"  # lo de ese año no cambia


def test_varias_discapacidades_y_ninguna(app):
    control = Casillas(catalogos.DISCAPACIDADES, ninguna=catalogos.NINGUNA)
    control.poner("Visual; Auditiva; Una que se escribió")
    assert leer_control(control) == "Visual; Auditiva; Una que se escribió"
    control._casillas["Ninguna"].click()
    assert control.valor() == "Ninguna"
    control._casillas["Mental"].click()
    assert control.valor() == "Mental"
    control.poner(None)
    assert control.valor() == ""


def test_el_municipio_llena_su_departamento_en_todos_los_lugares(ficha):
    ficha.cargar(None)
    for de in ("", "nacimiento_", "cambio_"):
        ficha.campos[f"{de}municipio"].setEditText("esquipulas")
        assert ficha.campos[f"{de}departamento"].currentText() == "Chiquimula", de
        ficha.campos[f"{de}municipio"].setEditText("Gualán")  # lo llenó el programa: cambia con el municipio
        assert ficha.campos[f"{de}departamento"].currentText() == "Zacapa"
    assert lugares.municipio_bien_escrito("esquipulas") == "Esquipulas" and lugares.municipio_bien_escrito("Ocotepeque") == "Ocotepeque"


def test_no_se_cambia_el_departamento_que_escribio_la_persona(app):
    departamento, municipio = ListaEscribible(lugares.MUNICIPIOS), ListaEscribible()
    enlazar_lugares(departamento, municipio)
    departamento.setEditText("Zacapa")
    municipio.setEditText("Esquipulas")
    assert departamento.currentText() == "Zacapa"


def test_la_ficha_dice_en_que_grupos_esta(base, ficha):
    grupo, otro = consultas.grupos(base, 2027)[:2]
    persona = next(p["id"] for p in grupos.inscritos(base, grupo.id) if not p["ademas"])
    ficha.cargar(persona)
    assert grupo.codigo in ficha._ya_esta.text() and "otro" in ficha._titulo_inscribir.text()
    ficha.programa.setCurrentIndex(1)
    ofrecidos = [ficha.grupo.itemData(n) for n in range(ficha.grupo.count())]
    assert grupo.id not in ofrecidos and otro.id in ofrecidos
    grupos.inscribir(base, persona, otro.id, date(2027, 2, 1))
    datos = inscripcion.datos_de(base, persona)
    assert datos["dia"] and (datos["horario"].count("/") or datos["dia"].count("/")) == 1  # los dos horarios salen en la ficha


def test_la_ficha_de_inscripcion_se_ve_antes_de_imprimir(base, app, monkeypatch):
    persona = personas.guardar(base, None, NUEVA, {})
    vistos, avisos = [], []
    monkeypatch.setattr("cmc.pantallas.inscripcion.VistaPrevia", lambda _p, nombre, archivo: type("V", (), {"exec": lambda s: vistos.append(archivo) or 0})())
    monkeypatch.setattr("cmc.pantallas.inscripcion.confirmar", lambda *d, **_: avisos.append(d) or False)
    monkeypatch.setattr("cmc.pantallas.piezas.pdf.convertir", lambda origen, destino: destino.write_bytes(origen.read_bytes()))
    ventana = DialogoInscripcion(None, base, [persona])
    ventana.previa.click()
    ventana._conversion.wait()
    app.processEvents()
    assert len(vistos) == 1 and not ventana.result()
    ventana.guardar.click()
    assert "archivo de Word" in avisos[0][2]
    ventana.deleteLater()


def test_filtro_de_proyecto_o_actividad_con_buscador(base, app):
    todas = personas.buscar(base)
    opciones = filtros.proyectos_para_filtrar(base)
    proyecto = next(v for n, v in opciones if v[0] == "programa")
    assert filtros.aplicar(todas, {"proyecto": [proyecto]}, "registradas", date.today())
    for nombre, valor in opciones:
        if valor[0] == "actividad":
            assert filtros.aplicar(todas, {"proyecto": [valor]}, "nombre", date.today()), nombre
    barra = BarraDeFiltros(base)
    menu = _Menu(barra)
    barra.filtros["grupo"].llenar_menu(menu)
    buscador = menu.actions()[0].defaultWidget()
    buscador.setText("l1")
    visibles = [a.text() for a in menu.actions()[1:] if a.isVisible()]
    assert visibles and all("l1" in a.lower() for a in visibles) and len(visibles) < len(menu.actions()) - 1
    barra.deleteLater()


def test_filtros_y_orden_en_las_personas_del_grupo(base, app):
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    todas = len(pagina._inscritos)
    pagina.filtros.poner({"sexo": ["F"]})
    assert 0 < len(pagina._inscritos) < todas and "Con estos filtros" in pagina._titulo.text() and str(todas) in pagina._titulo.text()
    pagina.filtros.limpiar()
    pagina.orden.setCurrentIndex(pagina.orden.findData("Registradas más recientemente"))
    assert len(pagina._inscritos) == todas
    momentos = [p["registrada"] for p in pagina._inscritos]
    assert momentos == sorted(momentos, reverse=True)
    pagina.deleteLater()


def test_el_curso_por_grado_se_enciende_en_cada_proyecto(base, app):
    from cmc.pantallas.programas import DialogoPrograma

    centro = programas.leer(base)
    dialogo = DialogoPrograma(None, base, centro)
    dialogo.curso_por_grado.setChecked(True)
    dialogo.guardar()
    assert programas.leer(base).parametros.curso_por_grado
    dialogo.deleteLater()

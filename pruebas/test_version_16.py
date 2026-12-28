"""La 0.16.0: oficinas, informes por SNIP, etiquetas, documentos enlazados, tipos de actividad y ficha según haga falta."""

from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter

from cmc import rutas
from cmc.datos import actividades, etiquetas, historial, informes, oficinas, personas, programas, trabajo
from cmc.datos.actividades import Actividad, Fecha, Publico
from cmc.documentos.imagenes import preparar_hojas, sin_orillas
from cmc.pantallas import actividad as pantalla
from cmc.pantallas.actividades import PaginaActividades
from cmc.pantallas.controles import Columnas, poner_en_control
from cmc.pantallas.crear import DialogoCrear
from cmc.pantallas.ficha import Ficha
from cmc.pantallas.publico import PublicosEnPantalla
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.reglas import actividades as reglas
from cmc.reglas import catalogos, estudios, importacion
from cmc.tareas import direccion


def _persona(base, **datos):
    return personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Inventada", "nacimiento": "2010-05-05"} | datos, {})


def _actividad(base, titulo="Taller inventado", **datos):
    a = Actividad(titulo=titulo, descripcion="Algo", **({"oficina": "Educación", "fechas": [Fecha(date(2027, 2, 4))]} | datos))
    actividades.guardar(base, a)
    return a


@pytest.fixture
def ventana(base, app):
    v = VentanaPrincipal(base)
    v.resize(1300, 800)
    v.show()
    yield v
    v.close()


# --- Oficinas e informes ---


def test_los_proyectos_se_organizan_en_oficinas(base):
    faltan = oficinas.por_organizar(base)
    assert len(faltan) == 2
    oficinas.organizar(base, {i: "Educación" for i, _, _ in faltan})
    assert not oficinas.por_organizar(base) and {p.oficina for p in programas.todos(base)} == {"Educación"}


def test_un_informe_reune_varios_proyectos(base):
    uno, otro = programas.todos(base)[:2]
    informe = informes.guardar(base, None, "Informe de Educación", "Educación", "000001")
    informes.poner_programas(base, informe, {uno.id, otro.id})
    assert {p.id for p in informes.sus_programas(base, informe)} == {uno.id, otro.id}
    assert informes.leer(base, informe).con_snip.endswith("(SNIP 000001)")
    fila = next(f for f in direccion.informes_del_mes(base, 2027, 2) if f.informe.id == informe)
    _actividad(base, programa_id=uno.id, oficina="", total=5)
    _actividad(base, "Otra", programa_id=otro.id, oficina="", total=7)
    despues = next(f for f in direccion.informes_del_mes(base, 2027, 2) if f.informe.id == informe)
    assert despues.actividades == fila.actividades + 2


# --- Etiquetas ---


def test_etiquetas_de_personas_actividades_y_su_historial(base):
    persona, a = _persona(base), _actividad(base, etiquetas=("Salud",))
    assert etiquetas.poner(base, "persona", persona, ["Maestra", "salud"]) and not etiquetas.poner(base, "persona", persona, ["maestra", "Salud"])
    assert set(etiquetas.de(base, "persona", persona)) == {"Maestra", "Salud"}      # no se repite por una mayúscula
    assert actividades.leer(base, a.id).etiquetas == ("Salud",)
    maestra, salud = (next(e for e in etiquetas.todas(base) if e.nombre == n) for n in ("Maestra", "Salud"))
    etiquetas.unir(base, maestra.id, salud.id)
    assert etiquetas.de(base, "persona", persona) == ("Salud",)
    assert next(p for p in personas.buscar(base, "zoila inventada") if p.id == persona).etiquetas == ("Salud",)
    assert any(c.campo == "etiquetas" for c in personas.historial(base, persona))


def test_unir_fichas_conserva_etiquetas_y_documentos(base):
    queda, sobra = _persona(base), _persona(base)
    etiquetas.poner(base, "persona", sobra, ["Voluntaria"])
    personas.unir(base, queda, sobra)
    assert etiquetas.de(base, "persona", queda) == ("Voluntaria",)


# --- Documentos ---


@pytest.fixture
def carpeta(base):
    donde = rutas.carpeta_de_trabajo()
    donde.mkdir(parents=True, exist_ok=True)
    (donde / "carta.docx").write_bytes(b"una carta")
    return donde


def test_un_documento_se_usa_en_varias_cosas_sin_copiarse(base, carpeta, tmp_path):
    a, persona = _actividad(base), _persona(base)
    trabajo.registrar(base)
    (d,) = trabajo.todos(base)
    trabajo.enlazar(base, d.id, "actividad", a.id)
    trabajo.enlazar(base, d.id, "persona", persona)
    trabajo.enlazar(base, d.id, "programa", programas.todos(base)[0].id)
    (d,) = trabajo.todos(base)
    assert len(trabajo.donde_se_usa(base, d)) == 3
    assert [x.id for x in trabajo.de(base, "persona", persona)] == [d.id]
    otra = tmp_path / "la misma con otro nombre.docx"
    otra.write_bytes(b"una carta")
    trabajo.copiar_aqui(base, [otra], "")
    assert len(trabajo.todos(base)) == 1                    # se reconoce por lo que tiene, no por su nombre


def test_renombrar_quitar_y_recuperar_queda_en_su_historial(base, carpeta):
    trabajo.registrar(base)
    (d,) = trabajo.todos(base)
    trabajo.renombrar(base, d, "Carta a la escuela")
    (d,) = trabajo.todos(base)
    assert d.nombre == "Carta a la escuela.docx" and d.archivo.exists()
    trabajo.quitar(base, d)
    assert not trabajo.todos(base) and not d.archivo.exists()
    trabajo.recuperar(base, trabajo.quitados(base)[0][0])
    assert trabajo.todos(base)[0].archivo.read_bytes() == b"una carta"
    assert len(trabajo.historia(base, d.id)) >= 4


# --- Crear, tipos e historial de una actividad ---


def test_la_ventana_crear_ofrece_actividades_y_proyectos(app):
    v = DialogoCrear(None)
    v.show()
    app.processEvents()
    with pytest.raises(ValueError):
        v.revisar()
    assert list(v.actividades.botones) == [*reglas.TIPOS, "Otra actividad"] and list(v.proyectos.botones) == list(catalogos.MODELOS_AL_CREAR)
    assert all(b.height() >= 70 for b in v.actividades.botones.values())       # caben su nombre y su explicación
    v.actividades.botones["Otra actividad"].click()
    v.proyectos.botones[next(iter(catalogos.MODELOS_AL_CREAR))].click()
    v.revisar()
    assert v.modelo and not v.actividades.valor()                              # solo queda elegida una de las dos
    v.close()


def test_cada_tipo_muestra_lo_suyo_y_deja_agregar_lo_demas(base, app):
    pagina = PaginaActividades(base)
    pagina.show()
    con_todo = {"Personas", "Fotos", "Planillas firmadas"}
    tipo = next(n for n, t in reglas.TIPOS.items() if set(t.partes) != con_todo)
    pagina.empezar(tipo, False)
    e = pagina.editor
    falta = next(iter(con_todo - set(reglas.TIPOS[tipo].partes)))
    assert e._tipo_escrito() == tipo and not e._partes[falta].isVisible()
    e.abrir_parte(falta)
    assert e._partes[falta].isVisible()
    pagina.empezar("", False)
    assert all(e._partes[p].isVisible() for p in con_todo)
    pagina.deleteLater()


def test_una_actividad_se_vuelve_proyecto_y_conserva_lo_suyo(base, ventana, monkeypatch):
    persona = _persona(base)
    a = _actividad(base, "Club inventado")
    a.asistentes = {a.fechas[0].id: {persona: None}} if isinstance(a.asistentes, dict) and False else a.asistentes
    trabajo_antes = [f.dia for f in a.fechas]
    nuevo = programas.desde_actividad(base, a.id)
    leida = actividades.leer(base, a.id)
    assert leida.programa_id == nuevo and [f.dia for f in leida.fechas] == trabajo_antes
    p = programas.leer(base, nuevo)
    assert (p.nombre, p.oficina) == ("Club inventado", "Educación")


def test_el_historial_dice_que_dato_se_agrego(base, app):
    a = _actividad(base)
    a.lugar = "Salón inventado"
    actividades.guardar(base, a)
    a.lugar = "Parque inventado"
    actividades.guardar(base, a)
    cambios = [" ".join(map(str, c)) for c in historial.de_actividad(base, a.id)]
    assert any("Salón inventado" in c and "Parque inventado" in c for c in cambios) and len(cambios) >= 3
    pantalla.DialogoHistorial(None, a.titulo, historial.de_actividad(base, a.id)).deleteLater()


def test_crear_desde_inicio_lleva_a_su_pantalla(ventana, monkeypatch):
    def elegir(v):
        v.estado.poner(True)
        v.actividades.elegir(next(iter(reglas.TIPOS)))
        v.revisar()
        return True
    monkeypatch.setattr(DialogoCrear, "exec", elegir)
    ventana.ir_a("Inicio")
    ventana.pagina("Inicio")._crear.click()
    e = ventana.pagina("Actividades").editor
    assert e.isVisible() and e._tipo_escrito() == next(iter(reglas.TIPOS)) and e.planificada.valor()


# --- Público y cantidad ---


def test_el_publico_describe_y_la_cantidad_puede_ser_una_sola(app):
    p = PublicosEnPantalla()
    p.show()
    p.poner([Publico("Vecinos")])
    uno = p.cuadros[0]
    assert not uno.cuadro.isVisible() and not uno.cantidad.isVisible() and p.valor() == [Publico("Vecinos", id=uno.publico.id)]
    p.agregar.click()
    app.processEvents()                                     # con dos, cada uno puede llevar su cantidad
    assert uno.cantidad.isVisible()
    uno.cantidad.setText("25")
    uno.cantidad.textEdited.emit("25")
    assert p.valor()[0].total == 25 and p.valor()[0].sin_dato == 25
    uno.detallar.click()
    assert uno.cuadro.isVisible() and not uno.detallar.isVisible() and uno.campos["sin_dato"].text() == "25"
    p.poner([Publico("Maestros", mujeres=3)])
    app.processEvents()
    assert p.cuadros[0].cuadro.isVisible()                  # lo que ya estaba detallado se ve
    p.deleteLater()


# --- Ficha y estudios ---


@pytest.mark.parametrize("estudia, aprobado, nivel", [
    ("Segundo básico", "Primero básico", "Ciclo básico incompleto"), ("Primero básico", "Sexto primaria", "Primaria"),
    ("Cuarto diversificado", "Tercero básico", "Ciclo básico"), ("5to. bachillerato", "Cuarto diversificado", "Diversificado incompleto"),
    ("Primero primaria", "Ninguno", "Ninguna"), ("Universidad", "", ""), ("", "", "")])
def test_el_ultimo_grado_aprobado_sale_del_que_estudia(estudia, aprobado, nivel):
    assert estudios.ultimo_aprobado(estudia) == aprobado and estudios.escolaridad_de(aprobado) == nivel
    assert not nivel or nivel in catalogos.ESCOLARIDADES


@pytest.fixture
def ficha(base, app, monkeypatch):
    monkeypatch.setattr("cmc.pantallas.ficha.confirmar", lambda *_, **__: True)
    una = Ficha(base)
    una.show()
    yield una
    una.deleteLater()


def test_los_estudios_completados_se_llenan_y_se_pueden_cambiar(base, ficha):
    ficha.cargar(_persona(base))
    poner_en_control(ficha.campos["estudia"], "Sí")
    ficha._segun_estudios()
    ficha.campos["grado"].setEditText("Tercero básico")
    assert ficha.campos["grado_aprobado"].currentText() == "Segundo básico"
    ficha.campos["grado"].setEditText("Segundo básico")
    assert ficha.campos["grado_aprobado"].currentText() == "Primero básico"      # sigue al grado mientras nadie lo cambie
    ficha.campos["grado_aprobado"].setEditText("Sexto primaria")
    ficha.campos["grado"].setEditText("Tercero básico")
    assert ficha.campos["grado_aprobado"].currentText() == "Sexto primaria"      # lo que se escribió se respeta
    assert ficha.guardar() and personas.leer(base, ficha.persona_id)["escolaridad"] == "Primaria"


def test_una_ficha_anterior_se_abre_sin_cambios_y_se_completa_al_guardar(base, ficha):
    ficha.cargar(_persona(base, estudia="Sí", grado="Primero básico"))
    assert not ficha.sin_guardar()
    ficha.campos["correo"].setText("z@ejemplo.com")
    assert ficha.guardar() and personas.leer(base, ficha.persona_id)["grado_aprobado"] == "Sexto primaria"
    agregado = next(c for c in personas.historial(base, ficha.persona_id) if c.campo == "correo")
    assert agregado.anterior in (None, "")
    ficha.pestanas.setCurrentIndex(2) if hasattr(ficha, "pestanas") else None


def test_la_ficha_sencilla_agrega_solo_la_parte_que_hace_falta(base, ficha):
    ficha.cargar(_persona(base))
    ficha._poner_version("sencilla")
    assert not ficha.campos["lateralidad"].isVisible() and not ficha.campos["observaciones"].isVisible()
    ficha.partes["Observaciones"].click()
    assert ficha.campos["observaciones"].isVisible() and not ficha.campos["lateralidad"].isVisible()
    ficha.etiquetas.poner(("Voluntaria",))
    assert ficha.sin_guardar() and ficha.guardar() and not ficha.sin_guardar()
    assert etiquetas.de(base, "persona", ficha.persona_id) == ("Voluntaria",)


def test_el_contacto_va_antes_de_como_le_fue():
    orden = [c.clave for c in importacion.COLUMNAS]
    assert max(orden.index(c) for c in ("telefono", "correo", "direccion", "encargado", "encargado_telefono")) < orden.index("p_anio")
    assert len(orden) == len(set(orden)) and "grado_aprobado" in orden


# --- Pantalla ancha y planillas ---


def test_el_formulario_usa_el_ancho_que_tiene(app):
    from PySide6.QtWidgets import QLineEdit
    f = Columnas(2)
    campos = [QLineEdit() for _ in range(3)]
    for n, c in enumerate(campos):
        f.agregar(f"Dato {n}", c)
    f.resize(500, 200)
    f.show()
    assert campos[0].x() == campos[1].x()
    f.resize(1200, 200)
    app.processEvents()
    assert campos[0].y() == campos[1].y() and campos[0].width() < 600
    f.mostrar(campos[0], False)
    app.processEvents()
    assert campos[1].y() == campos[2].y()                   # lo que se oculta no deja un hueco
    f.deleteLater()


def test_las_planillas_van_sin_orillas_y_caben_dos_por_pagina(app, tmp_path):
    hoja = QImage(1100, 850, QImage.Format.Format_RGB32)
    hoja.fill(Qt.GlobalColor.white)
    pintor = QPainter(hoja)
    pintor.fillRect(200, 250, 700, 350, Qt.GlobalColor.darkGray)
    pintor.fillRect(5, 5, 1, 1, Qt.GlobalColor.black)        # polvo del escáner
    pintor.end()
    sola = sin_orillas(hoja)
    assert 700 <= sola.width() <= 760 and 350 <= sola.height() <= 400
    blanca = QImage(300, 300, QImage.Format.Format_RGB32)
    blanca.fill(Qt.GlobalColor.white)
    assert sin_orillas(blanca).size() == blanca.size()
    hoja.save(str(tmp_path / "planilla.png"))
    (lista,) = preparar_hojas(tmp_path / "planilla.png", 6.0, 3.9, alto_si_es_vertical=7.6)
    assert lista.ancho == pytest.approx(6, abs=.05) and lista.alto <= 3.9

import pytest
from cmc import rutas
from cmc.datos import consultas, personas, programas, responsables
from cmc.pantallas.unir import DialogoParecidas
from cmc.pantallas import acciones, piezas
from cmc.pantallas import ficha as pantalla_ficha
from cmc.pantallas import informe as pantalla_informe
from cmc.pantallas import planilla as pantalla_planilla
from cmc.pantallas import quien as pantalla_quien
from cmc.pantallas.comparar import DialogoComparar
from cmc.pantallas.controles import Lista, poner_en_control
from cmc.pantallas.grupos import DialogoGrupo
from cmc.pantallas.programas import DialogoPrograma
from cmc.pantallas.quien import DialogoQuien
from cmc.pantallas.ventana import PAGINAS, VentanaPrincipal
from cmc.tareas import respaldo
from PySide6.QtWidgets import QPushButton


@pytest.fixture
def ventana(base, app):
    una = VentanaPrincipal(base)
    una.show()
    yield una
    una.deleteLater()


@pytest.fixture
def mensajes(monkeypatch):
    """Responde solo a los avisos y preguntas, y anota cuáles salieron."""
    vistos = []

    def avisar(padre, titulo, mensaje, detalle=""):
        vistos.append(titulo)

    def confirmar(padre, titulo, mensaje, accion, detalle="", **_):
        vistos.append(titulo)
        return True

    def preguntar(_padre, titulo, _mensaje, opciones, *_, **__):
        vistos.append(titulo)
        return list(opciones)[-1]

    for modulo in (pantalla_informe, pantalla_ficha, pantalla_planilla, piezas, acciones):
        monkeypatch.setattr(modulo, "avisar", avisar, raising=False)
        monkeypatch.setattr(modulo, "confirmar", confirmar, raising=False)
        monkeypatch.setattr(modulo, "preguntar", preguntar, raising=False)
    return vistos


def test_recorrido_completo(ventana, base, mensajes):
    for clave in PAGINAS:
        ventana.ir_a(clave)
    planilla, informe = ventana.pagina("planilla"), ventana.pagina("informe")
    planilla._crear.click()                  # sin grupos marcados, dice dónde marcarlos
    assert not planilla._falta_marcar.isHidden() and not planilla.documentos.todos
    planilla.tabla.marcar([planilla._grupos[0].id])
    planilla._crear.click()
    assert planilla.documentos.elegidos()[0].archivo.exists()

    # Lo escrito en febrero no pasa a marzo, y vuelve al regresar.
    informe._campos["narrativa.dificultades"].setPlainText("Solo de febrero")
    informe._mes._mes.setCurrentIndex(2)
    assert informe._campos["narrativa.dificultades"].toPlainText() == ""
    informe._mes._mes.setCurrentIndex(1)
    assert informe._campos["narrativa.dificultades"].toPlainText() == "Solo de febrero"
    informe._al_crear()
    assert informe.documentos.elegidos()[0].archivo.exists()

    # Cerrar guarda lo pendiente y deja un respaldo que sirve.
    informe._campos["dato.jefe_inmediato"].setText("Alguien")
    ventana.close()
    assert consultas.leer_borrador(base, 2027, 2)["dato.jefe_inmediato"] == "Alguien"
    assert respaldo.revisar(respaldo.automaticos()[0]).totales["personas"] == 222


def test_anio_sin_grupos_no_deja_crear(ventana):
    planilla = ventana.pagina("planilla")
    planilla._mes._anio.setCurrentText("2030")
    assert not planilla._crear.isEnabled()
    assert planilla.tabla.rowCount() == 0
    planilla._mes._anio.setCurrentText("2027")
    planilla.tabla.marcar_visibles()
    assert planilla._crear.isEnabled() and planilla._crear.text() == "Crear 12 planillas  ▾"


def test_imagenes_y_documentos_siguen_al_volver_a_abrir(ventana, base, tmp_path, mensajes):
    """Lo que se perdía en la versión 0.1.0."""
    from test_documentos import foto

    informe = ventana.pagina("informe")
    original = foto(tmp_path / "mi foto.png", 400, 300)
    informe.agregar_imagenes(informe._fotos, "foto", [original])
    informe._mes._mes.setCurrentIndex(2)
    assert informe._fotos.count() == 0
    informe._mes._mes.setCurrentIndex(1)
    assert informe._fotos.item(0).text() == "1. mi foto.png"
    original.unlink()  # el programa usa su propia copia
    informe._al_crear()
    ventana.close()

    otra = VentanaPrincipal(base)
    informe = otra.pagina("informe")
    assert informe._fotos.count() == 1
    hecho = informe.documentos.elegidos()[0]
    assert hecho.archivo.name == "Informe 2027-02 v1.docx"

    # Si el informe ya se editó, avisa antes de crear otro desde cero.
    hecho.archivo.write_bytes(b"editado en Word")
    informe.al_mostrar()
    informe._al_crear()
    assert "Ya existe un documento editado" in mensajes and hecho.archivo.read_bytes() == b"editado en Word"

    # Si se borró de la carpeta, lo explica y no falla.
    informe.documentos.elegidos()[0].archivo.unlink()
    informe.documentos.abrir_elegido()
    assert mensajes[-1] == "No se encuentra el documento"
    assert informe.documentos.tabla.item(0, 3).text() == "No se encuentra"

    informe._limpiar()
    assert informe._fotos.count() == 0 and informe.documentos.tabla.rowCount() == 2


def llenar(ficha, **datos):
    for clave, valor in datos.items():
        poner_en_control(ficha.campos[clave], valor)


@pytest.fixture
def comparar(monkeypatch):
    """Responde solo a la ventana que compara dos registros. Devuelve las que se abrieron."""
    abiertas, respuesta = [], {"decision": "", "lado": None}

    def ejecutar(ventana):
        abiertas.append(ventana)
        if respuesta["lado"] is not None:
            ventana.elegir_lado(respuesta["lado"])
        ventana.decision = respuesta["decision"]
        return bool(ventana.decision)

    monkeypatch.setattr(DialogoComparar, "exec", ejecutar)
    return abiertas, respuesta


def test_registrar_corregir_y_volver(ventana, base, mensajes, comparar):
    pagina = ventana.pagina("Personas")
    ventana.ir_a("Personas")
    pagina.abrir_ficha("")
    ficha = pagina.ficha
    llenar(ficha, nombres="Zoila", apellidos="Única Zeta", nacimiento="31/2/2010")
    assert not ficha.guardar() and mensajes == ["No se guardó la ficha"]
    llenar(ficha, nacimiento="5/3/2010")
    assert ficha.programa.currentData() is None and ficha.grupo.count() == 1  # nada elegido de antemano
    ficha.programa.setCurrentIndex(1)
    ficha.grupo.setCurrentIndex(1)
    assert ficha.guardar() and mensajes[-1] == "Datos por revisar"  # no tiene documento
    primera = ficha._id
    assert personas.trayectoria(base, primera)[0]["grupos"].startswith("L1")
    llenar(ficha, telefono="55551234")
    ficha.guardar()
    fila = next(i for i, c in enumerate(ficha._cambios) if c.campo == "telefono")
    ficha.tabla_cambios.selectRow(fila)
    assert ficha._volver_a.isEnabled()
    ficha._al_volver_a()
    assert ficha.campos["telefono"].text() == ""

    # Otra igual: avisa mientras se escribe, y al comparar actualiza a la que ya estaba.
    pagina.abrir_ficha("")
    llenar(ficha, nombres="zoila", apellidos="unica zeta", nacimiento="05-03-2010", telefono="44443333")
    ficha.buscar_parecidas()
    assert not ficha._parecidas.isHidden()
    abiertas, respuesta = comparar
    assert not ficha.guardar() and len(abiertas) == 1 and ficha._id is None  # volvió a editar
    respuesta["decision"] = "misma"
    ficha.programa.setCurrentIndex(1)
    ficha.grupo.setCurrentIndex(2)
    assert ficha.guardar() and ficha._id == primera
    guardada = personas.leer(base, primera)
    assert (guardada["nombres"], guardada["telefono"]) == ("Zoila", "44443333")
    assert mensajes[-1] == "Ya hay una inscripción en otro grupo"
    assert "L2" in personas.trayectoria(base, primera)[0]["grupos"]
    pagina.lista.buscador.setText("zeta")
    pagina.lista.buscar()
    assert pagina.lista.tabla.rowCount() == 1


def test_es_otra_persona_se_guarda_aparte(ventana, base, mensajes, comparar):
    una = personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Única"}, {})
    ficha = ventana.pagina("Personas").ficha
    ventana.pagina("Personas").abrir_ficha("")
    llenar(ficha, nombres="Zoila", apellidos="Única", nacimiento="05/03/2010")
    comparar[1]["decision"] = "otra"
    assert ficha.guardar() and ficha._id not in (None, una)


def test_no_deja_guardar_aparte_un_documento_ajeno(ventana, base, mensajes, comparar):
    personas.guardar(base, None, {"nombres": "Zoila", "apellidos": "Única"}, {"CUI": "1234567890101"})
    ficha = ventana.pagina("Personas").ficha
    ventana.pagina("Personas").abrir_ficha("")
    llenar(ficha, nombres="Carlos", apellidos="Distinto", nacimiento="05/03/2010")
    ficha.documentos["CUI"].setText("1234 56789 0101")
    assert not ficha.guardar()
    botones = [b.text() for b in comparar[0][0].findChildren(QPushButton)]
    assert "Es otra persona" not in botones and "Es la misma persona: guardar lo elegido" in botones


def test_unir_eligiendo_datos_y_deshacer(ventana, base, monkeypatch):
    a = personas.guardar(base, None, {"nombres": "Ana", "apellidos": "Zeta", "telefono": "11111111"}, {})
    b = personas.guardar(base, None, {"nombres": "Anna", "apellidos": "Zeta", "telefono": "22222222"},
                         {"CUI": "1234567890101"})
    ventana.ir_a("Personas")
    lista = ventana.pagina("Personas").lista
    lista.buscador.setText("zeta")
    lista.buscar()
    lista.tabla.marcar_visibles()
    monkeypatch.setattr(DialogoParecidas, "exec", lambda v: v.union.unir.click())
    lista.unir()
    queda, otra = (a, b) if personas.leer(base, b)["anulado_en"] else (b, a)
    junta = personas.leer(base, queda)
    assert junta["telefono"] in ("11111111", "22222222") and junta["documentos"]["CUI"] == "1234567890101"
    personas.reactivar(base, otra)
    assert {personas.leer(base, i)["telefono"] for i in (a, b)} == {"11111111", "22222222"}
    assert personas.leer(base, a)["documentos"] == {} and base.esta_sana()


def test_anular_exige_motivo_y_se_ve_en_su_columna(ventana, app, monkeypatch):
    dialogo = piezas.DialogoTexto(None, "t", "e", "Motivo", "Anular", "Escriba el motivo.")
    dialogo.show()
    dialogo.revisar()
    assert dialogo.isVisible() and dialogo.error.text() == "Escriba el motivo."  # no se cierra
    dialogo.campo.setText("Se repitió")
    dialogo.revisar()
    assert not dialogo.isVisible() and dialogo.valor == "Se repitió"

    monkeypatch.setattr(acciones, "pedir_texto", lambda *a, **k: "Se repitió")
    ventana.ir_a("Personas")
    lista = ventana.pagina("Personas").lista
    assert lista.tabla.isColumnHidden(9) and lista.tabla.rowCount() == 222
    lista.anular()
    assert lista.tabla.rowCount() == 221
    lista.con_anuladas.setChecked(True)
    lista.buscar()
    assert not lista.tabla.isColumnHidden(9) and lista.tabla.item(0, 9).text() == "Se repitió"


@pytest.mark.parametrize("respuesta, sale, telefono", [("guardar", True, "55551234"), ("salir", True, None),
                                                       ("seguir", False, None)])
def test_salir_con_cambios(ventana, base, mensajes, monkeypatch, respuesta, sale, telefono):
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")
    persona = pagina.lista._personas[0].id
    pagina.abrir_ficha(persona)
    assert pagina.puede_salir()
    llenar(pagina.ficha, telefono="55551234")
    monkeypatch.setattr(pantalla_ficha, "preguntar_guardar", lambda padre: respuesta)
    assert pagina.puede_salir() == sale and personas.leer(base, persona)["telefono"] == telefono


def test_departamento_y_municipio(ventana):
    pagina = ventana.pagina("Personas")
    pagina.abrir_ficha("")
    departamento, municipio = pagina.ficha.campos["departamento"], pagina.ficha.campos["municipio"]
    municipio.setEditText("Esquipulas")
    assert departamento.currentText() == "Chiquimula" and municipio.count() == 11
    assert municipio.currentText() == "Esquipulas"
    departamento.setEditText("Ocotepeque")  # se puede escribir un lugar de otro país
    assert municipio.count() > 300 and pagina.ficha._escrito()["departamento"] == "Ocotepeque"


def test_la_rueda_no_cambia_las_listas(app):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent

    lista = Lista([("a", 1), ("b", 2)])
    lista.show()
    giro = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, -120), QPoint(0, -120), Qt.MouseButton.NoButton,
                       Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    app.sendEvent(lista, giro)
    assert lista.currentIndex() == 0


def test_programa_nuevo_de_principio_a_fin(ventana, base, app):
    """Crear un programa, su grupo, inscribir y sacar la planilla, sin tocar el del CMC."""
    centro = base.programa_id
    informe = ventana.pagina("informe")
    informe._campos["narrativa.dificultades"].setPlainText("Del centro")
    dialogo = DialogoPrograma(None, base, None)
    dialogo.guardar()
    assert not dialogo.error.isHidden()
    dialogo.nombre.setText("Barbería")
    dialogo.oficina.setEditText("CECMERT")
    dialogo.guardar()
    nuevo = programas.todos(base)[-1]
    assert (nuevo.nombre, nuevo.oficina, nuevo.herramientas) == ("Barbería", "CECMERT", ("grupos", "asistencia", "planilla"))
    ventana.pagina("Programas").cambio.emit()
    assert "Barbería  ▾" in menu_de(ventana)

    ventana.ir_a("grupos", nuevo.id)
    assert consultas_de(base, centro) == "Del centro"  # al cambiar de programa se guardó lo escrito
    pagina = ventana.pagina("grupos")
    assert pagina.tabla.rowCount() == 0
    grupo = DialogoGrupo(None, base, 2027, None)
    grupo.codigo.setText("Barbería A")
    grupo.guardar()
    assert "Falta escribir" in grupo.error.text()
    for control, valor in ((grupo.curso, "Barbería"), (grupo.nivel, "Único"), (grupo.lugar, "CECMERT")):
        control.setEditText(valor)
    grupo.guardar()
    persona = personas.buscar(base, "")[0]
    assert acciones.inscribir(None, base, persona.id, grupo.guardado)
    pagina.al_mostrar()
    assert pagina.tabla.item(0, 6).text() == "1"  # no usa «Cupos»
    ventana.ir_a("planilla", nuevo.id)
    ventana.pagina("planilla")._crear.click()
    assert "Barbería" in ventana.pagina("planilla").documentos.elegidos()[0].archivo.parts
    ventana.ir_a("resumen", centro)
    assert ventana.pagina("resumen")._cifras["personas"].text() == "222"

    programas.mostrar_en_este_equipo(base, nuevo.id, False)
    ventana.pagina("Programas").cambio.emit()
    assert not any("Barbería" in b for b in menu_de(ventana)) and len(programas.todos(base)) == 3


def consultas_de(base, programa_id):
    actual, base.programa_id = base.programa_id, programa_id
    try:
        return consultas.leer_borrador(base, 2027, 2)["narrativa.dificultades"]
    finally:
        base.programa_id = actual


def menu_de(ventana):
    return [b.text() for b in ventana._zona.widget().findChildren(QPushButton)]


def test_nombres_de_quien_usa(base, app, monkeypatch):
    primero = responsables.agregar(base, "Ana Pérez")
    base.responsable_id = primero
    dialogo = DialogoQuien(base, None)
    dialogo.nuevo.setText("Ana")
    dialogo.agregar()
    assert not dialogo.error.isHidden()
    preguntas = []
    monkeypatch.setattr(pantalla_quien, "confirmar", lambda *a, **k: preguntas.append(a[2]) or True)
    dialogo.nuevo.setText("ana perez")
    dialogo.agregar()
    assert preguntas == ["¿Usted es Ana Pérez?"] and len(responsables.todos(base)) == 1

    # Si ya quedó repetido, se une y el historial muestra el correcto.
    mal = responsables.agregar(base, "Ana Péres")
    base.responsable_id = mal
    persona = personas.guardar(base, None, {"nombres": "X", "apellidos": "Y"}, {})
    responsables.quitar(base, mal, primero)
    assert personas.historial(base, persona)[0].responsable == "Ana Pérez"
    assert responsables.todos(base) == [(primero, "Ana Pérez")]


def test_restaurar_desde_la_pantalla(ventana, base, monkeypatch):
    from cmc.pantallas import respaldos

    archivo = respaldo.respaldar_automatico(base)
    base.insertar("persona", nombres="De más", apellidos="X")
    textos = []
    monkeypatch.setattr(respaldos.DialogoRestaurar, "exec", lambda v: textos.append(v) or True)
    ventana.pagina("Respaldos").restaurar(archivo)
    assert ventana.quiere_restaurar and textos
    assert rutas.carpeta_de_datos().with_name("Datos con ñ y espacios por restaurar").exists()

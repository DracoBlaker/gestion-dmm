"""Las pantallas más sencillas de la versión 0.14.0, y lo que se puede deshacer."""

from datetime import date

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QPushButton

from cmc.datos import actividades, certificados, consultas, personas, programas, responsables, trabajo
from cmc.datos.actividades import Actividad, Fecha
from cmc.datos.preferencias import PREFERENCIAS
from cmc.pantallas import ayudas
from cmc.pantallas.grupos import DialogoGrupo
from cmc.pantallas.piezas import PUNTOS_AL_ENTRAR
from cmc.pantallas.unir import DialogoParecidas
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.reglas.personas import resumen_de_cursos
from cmc.tareas import mes as tareas, parecidas
from cmc import rutas


@pytest.fixture
def ventana(base, app):
    PREFERENCIAS.base = base
    v = VentanaPrincipal(base)
    v.show()
    yield v
    PREFERENCIAS.base = None
    v.close()
    v.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _boton(donde, nombre) -> QPushButton:
    return next(b for b in donde.findChildren(QPushButton) if b.text() == nombre)


def test_explicacion_de_tres_puntos(ventana):
    ventana.ir_a("Personas")
    explicacion = ventana.pagina("Personas").explicacion
    vistos = lambda: sum(q.isVisible() for q in explicacion.findChildren(type(explicacion._demas[0])) if q.text().startswith("•"))  # noqa: E731
    assert vistos() == PUNTOS_AL_ENTRAR == 3
    explicacion.boton.click()
    assert vistos() == len(ayudas.EXPLICACIONES["personas"])
    ventana.pagina("Personas").abrir_ficha("")
    assert not explicacion.isVisible() and not explicacion.boton.isVisible()


def test_los_botones_aparecen_al_marcar(ventana):
    ventana.ir_a("Personas")
    lista = ventana.pagina("Personas").lista
    lista.buscar()
    de_marcadas = (lista._planilla, lista._unir, lista._anular)
    assert not any(b.isVisible() for b in de_marcadas) and lista._imprimir.isVisible() and lista._exportar.isVisible()
    lista.tabla.marcadas = {lista._personas[0].id}
    lista._segun_eleccion()
    assert all(b.isVisible() for b in de_marcadas)
    nombres = [nombre for nombre, _ in lista._mas()]
    assert nombres[0] == "Importar personas…" and all(hacer for _, hacer in lista._mas())


def test_crear_grupo_pide_poco_y_abre_lo_que_falte(base, app):
    ventana = DialogoGrupo(None, base, 2027, None)
    ventana.show()
    assert ventana.codigo.isVisible() and ventana.dia.isVisible() and not ventana.inicio.isVisible() and not ventana.responsable.isVisible()
    ventana.codigo.setText("Nuevo 1")
    ventana.inicio.setText("no es fecha")
    if not ventana.nivel.currentText():
        ventana.nivel.setEditText("Inicial")
    ventana.lugar.setEditText("Salón")
    ventana.guardar()
    assert not ventana.guardado and ventana.inicio.isVisible() and ventana.error.isVisible()
    ventana.inicio.poner(date(2027, 1, 11))
    ventana.guardar()
    assert ventana.guardado
    ventana.deleteLater()


def test_ajustes_en_cuatro_pestanas(ventana):
    ventana.ir_a("Ajustes")
    ajustes = ventana.pagina("Ajustes")
    assert [ajustes.pestanas._barra.tabText(n) for n in range(5)] == ["Apariencia", "Proyectos", "Etiquetas", "Personas que lo usan", "Equipo"]
    assert ajustes.apariencia.isVisible() and not ajustes.version.isVisible()
    ajustes.pestanas.setCurrentIndex(4)
    assert ajustes.version.isVisible() and not ajustes.apariencia.isVisible()


def test_inicio_dice_lo_de_hoy(base, app):
    dia = date(2027, 2, 1)
    while not any(g.dia_semana == dia.weekday() for g in consultas.grupos(base, 2027)):
        dia = date.fromordinal(dia.toordinal() + 1)
    programa = programas.leer(base)
    actividades.guardar(base, Actividad(titulo="Taller de ese día", programa_id=programa.id, fechas=[Fecha(dia, lugar="Salón")]))
    hallado = tareas.hoy(base, [programa], dia)
    assert hallado[0].dicho.startswith("Sesión del grupo") and hallado[-1].actividad_id and "Taller de ese día, en Salón" in hallado[-1].dicho


def test_un_boton_para_continuar_con_el_mes(ventana, monkeypatch):
    ventana.ir_a("Inicio")
    inicio = ventana.pagina("Inicio")
    pedidos = []
    monkeypatch.setattr(type(inicio), "preparar", lambda self, programa: pedidos.append(programa.nombre))
    assert inicio._continuar_mes.text().startswith("Continuar con ") and len(
        [b for b in inicio.findChildren(QPushButton) if b.isVisible() and b.objectName() == "principal"]) == 1
    if len(inicio._con_documentos) == 1:
        inicio._continuar_mes.click()
        assert pedidos


def test_resumen_de_cursos():
    uno = {"cursado": "Inicial", "programa": "P", "periodo": "2025", "estado": "retirado"}
    otro = uno | {"periodo": "2026", "estado": "graduado"}
    assert resumen_de_cursos([], []) == resumen_de_cursos([uno], []) == ""
    dicho = resumen_de_cursos([otro, uno], [certificados.CursoExterno("Excel", "Centro Supuesto", 2024)])
    assert dicho == ("Cursos aprobados: Inicial (2026); Excel (Centro Supuesto, 2024).\n"
                     "Cursos que llevó más de una vez: Inicial, P: 2 veces (2025, 2026).")


# --- Deshacer ---


def test_deshacer_un_curso_quitado(ventana, base, monkeypatch):
    quien = personas.guardar(base, None, {"nombres": "Abel", "apellidos": "Ficticio"}, {})
    certificados.guardar(base, quien, certificados.CursoExterno("Excel", "Centro Supuesto", 2024))
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")
    pagina.abrir_ficha(quien)
    assert "Excel" in pagina.ficha._resumen_de_cursos.text()
    monkeypatch.setattr("cmc.pantallas.ficha.confirmar", lambda *a, **k: True)
    pagina.ficha._al_quitar_externo()
    assert not certificados.de_persona(base, quien) and not pagina.ficha._resumen_de_cursos.text()
    pagina._hecho.deshacer.click()
    assert [c.curso for c in certificados.de_persona(base, quien)] == ["Excel"] and "Excel" in pagina.ficha._resumen_de_cursos.text()


def test_deshacer_un_nombre_quitado_o_unido(base):
    uno, dos = (base.insertar("responsable", nombre=n) for n in ("Uno Supuesto", "Dos Supuesto"))
    lote = responsables.quitar(base, uno, dos)
    assert base.fila("SELECT unida_a FROM responsable WHERE id = ?", (uno,))[0] == dos
    assert base.deshacer_lote(lote)
    assert tuple(base.fila("SELECT unida_a, anulado_en FROM responsable WHERE id = ?", (uno,))) == (None, None)
    lote = responsables.quitar(base, uno)
    base.ejecutar("UPDATE responsable SET anulado_en = NULL WHERE id = ?", (uno,))
    assert not base.deshacer_lote(lote)   # cambió después: no se toca


def test_deshacer_que_son_distintas(ventana, base, monkeypatch):
    for apellido in ("Inventada Zeta", "Inventada Zetta"):
        personas.guardar(base, None, {"nombres": "Zoila Beatriz", "apellidos": apellido, "nacimiento": "2010-03-05"}, {})
    antes = len(parecidas.buscar(base))
    ventana.ir_a("Personas")
    pagina = ventana.pagina("Personas")

    def separar(dialogo):
        dialogo.revisar(dialogo._grupos[0].ids)
        dialogo._al_separar()

    monkeypatch.setattr(DialogoParecidas, "exec", separar)
    pagina.lista.unir([])
    assert antes and len(parecidas.buscar(base)) == antes - 1
    pagina._hecho.deshacer.click()
    assert len(parecidas.buscar(base)) == antes


def test_mover_un_documento_dice_donde_quedo(base):
    carpeta = rutas.carpeta_de_trabajo()
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "lista.txt").write_text("x")
    d = next(d for d in trabajo.todos(base) if d.nombre == "lista.txt")
    assert trabajo.mover(base, d, "Otra") == "Otra/lista.txt" and trabajo.mover(base, d, d.carpeta) == d.ruta

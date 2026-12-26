"""Versión 0.8.0: nombres nuevos y cursos aprobados en otro centro."""

import pytest
from cmc import rutas
from cmc.datos import certificados, personas
from cmc.datos.certificados import CursoExterno
from cmc.pantallas import ficha as pantalla
from cmc.pantallas.ficha import DialogoCursoExterno
from cmc.tareas.comparar import comparar


def _dos(base):
    return [f["id"] for f in base.filas("SELECT id FROM persona ORDER BY id LIMIT 2")]


def test_la_carpeta_de_datos_cambia_de_nombre_sin_perder_nada(tmp_path):
    vieja, nueva = tmp_path / rutas.CARPETA_ANTERIOR, tmp_path / rutas.CARPETA
    (vieja / "Datos").mkdir(parents=True)
    (vieja / "Datos" / "cmc.db").write_text("datos")
    rutas.cambiar_nombre_de_carpeta(tmp_path)
    assert not vieja.exists() and (nueva / "Datos" / "cmc.db").read_text() == "datos"
    vieja.mkdir()                      # si están las dos, no se toca ninguna y vale la nueva
    rutas.cambiar_nombre_de_carpeta(tmp_path)
    assert vieja.exists() and (nueva / "Datos" / "cmc.db").read_text() == "datos"


def test_agregar_cambiar_y_quitar(base):
    p = _dos(base)[0]
    nuevo = certificados.guardar(base, p, CursoExterno(" Operador  Inicial ", "Centro de Prueba", 2025))
    assert certificados.de_persona(base, p) == [CursoExterno("Operador Inicial", "Centro de Prueba", 2025, "", nuevo)]
    assert "Operador Inicial" in certificados.usados(base, "curso") and certificados.usados(base, "centro") == ["Centro de Prueba"]
    with pytest.raises(ValueError, match="ya está anotado"):
        certificados.guardar(base, p, CursoExterno("operador inicial", "centro de prueba", 2025))
    with pytest.raises(ValueError, match="curso y el centro"):
        certificados.guardar(base, p, CursoExterno("Algo", " "))
    certificados.guardar(base, p, CursoExterno("Operador Inicial", "Centro de Prueba", None, "N.º 5", nuevo))
    certificados.quitar(base, p, certificados.de_persona(base, p)[0])
    assert certificados.de_persona(base, p) == []
    assert base.fila("SELECT anio, detalle FROM curso_externo")["detalle"] == "N.º 5"      # se quita, no se borra
    assert {c.accion for c in personas.historial(base, p)} >= {
        "agregar curso externo", "cambiar curso externo", "quitar curso externo"}


def test_al_unir_fichas_los_cursos_pasan_y_vuelven(base):
    queda, repetida = _dos(base)
    certificados.guardar(base, repetida, CursoExterno("Inicial", "Centro de Prueba"))
    personas.unir(base, queda, repetida)
    assert len(certificados.de_persona(base, queda)) == 1
    personas.reactivar(base, repetida)
    assert not certificados.de_persona(base, queda) and len(certificados.de_persona(base, repetida)) == 1


def test_la_ventana_revisa_y_la_ficha_lo_muestra(app, base, monkeypatch):
    p = _dos(base)[0]
    f = pantalla.Ficha(base)
    f.cargar(p)
    assert f._externos.isHidden() and not f._quitar_externo.isEnabled()
    d = DialogoCursoExterno(f, base, p, None)
    d.aceptar()
    assert "curso y el centro" in d.error.text()
    d.curso.setEditText("Operador, Inicial")
    d.centro.setEditText("Centro de Prueba")
    d.anio.setText("25")
    d.aceptar()
    assert "cuatro cifras" in d.error.text()
    d.anio.setText("2025")
    d.aceptar()
    assert d.result()
    f._mostrar_externos()
    assert not f._externos.isHidden() and f._externos.item(0, 1).text() == "Centro de Prueba" and f._cambiar_externo.isEnabled()
    monkeypatch.setattr(pantalla, "confirmar", lambda *a, **k: True)
    f._quitar_externo.click()
    assert f._externos.isHidden() and not certificados.de_persona(base, p)
    personas.anular(base, p, "Se repitió")
    f.cargar(p)
    assert not f._agregar_externo.isEnabled()


def test_comparar_con_un_respaldo_cuenta_los_cursos(base, tmp_path):
    base.copiar_a(tmp_path / "cmc.db")
    certificados.guardar(base, _dos(base)[0], CursoExterno("Inicial", "Centro de Prueba"))
    assert comparar(base, tmp_path, tmp_path).otras == {"Cursos de otros centros": 1}

"""Actividades: lo que se guarda, cuántas personas se reportan y su planilla."""

import re
import zipfile
from datetime import date, time

import pytest
from cmc.datos import actividades, archivos, consultas, personas, programas
from cmc.datos.actividades import Actividad, Adjunto, Fecha, Publico
from cmc.reglas import actividades as reglas
from cmc.reglas.requisitos import Parametros
from cmc.tareas import emitir
from openpyxl import load_workbook


def ids(base, cuantas):
    return [f[0] for f in base.filas("SELECT id FROM persona ORDER BY rowid LIMIT ?", (cuantas,))]


def una(base, **cambios):
    datos = {"titulo": "Taller de prueba", "descripcion": "Se explicó algo.", "programa_id": base.programa_id,
             "fechas": [Fecha(date(2027, 8, 5), None, time(8), time(10), "Salón", 60),
                        Fecha(date(2027, 8, 6), None, time(14), time(16), "Escuela", 45)]}
    a = Actividad(**datos | cambios)
    actividades.guardar(base, a)
    return a


def foto(base, tmp_path, nombre="foto.png"):
    from PySide6.QtGui import QImage

    ruta = tmp_path / nombre
    imagen = QImage(80, 60, QImage.Format.Format_RGB32)
    imagen.fill(sum(map(ord, nombre)) * 1000)
    imagen.save(str(ruta))
    return archivos.agregar(base, ruta)


def test_guardar_y_leer_igual(base, tmp_path):
    a = una(base, publicos=[Publico("Estudiantes", 48, 42), Publico("Maestros", sin_dato=15)],
            adjuntos=[Adjunto("foto", foto(base, tmp_path)), Adjunto("asistencia", foto(base, tmp_path, "h.png"), digitalizada=True)])
    a.adjuntos[1].fecha_id = a.fechas[0].id
    actividades.guardar(base, a)
    leida = actividades.leer(base, a.id)
    assert leida == a and len(a.codigo) == 4
    assert leida.escrita == 105 and leida.publicos[1].total == 15


def test_guardar_sin_cambios_no_toca_nada(base):
    a = una(base, asistentes={}, total=100)
    antes = base.fila("SELECT COUNT(*) FROM cambio")[0]
    actividades.guardar(base, actividades.leer(base, a.id))
    assert base.fila("SELECT COUNT(*) FROM cambio")[0] == antes


def test_lo_que_se_quita_se_anula_y_no_se_borra(base):
    a = una(base)
    quitada = a.fechas[1]
    p = ids(base, 3)
    a.asistentes = {a.fechas[0].id: p, quitada.id: p[:1]}
    actividades.guardar(base, a)
    a.fechas = a.fechas[:1]
    actividades.guardar(base, a)
    leida = actividades.leer(base, a.id)
    assert len(leida.fechas) == 1 and list(leida.asistentes) == [a.fechas[0].id]
    assert base.fila("SELECT anulado_motivo FROM actividad_fecha WHERE id = ?", (quitada.id,))[0]
    assert base.esta_sana()


def test_las_personas_de_varias_fechas_se_cuentan_una_vez(base):
    a = una(base, forma="lista")
    p = ids(base, 5)
    a.asistentes = {a.fechas[0].id: p[:4], a.fechas[1].id: p[2:]}
    actividades.guardar(base, a)
    assert actividades.todas(base)[0].personas == 5
    a.reporta = "escrita"
    actividades.guardar(base, a)
    assert actividades.todas(base)[0].personas == 105
    assert len(actividades.de_persona(base, p[2])) == 2


def test_cantidad_reportada():
    r = reglas.cantidad_reportada
    assert r("cantidad", 60, 0, "lista") == 60 and r("cantidad", None, 0, "lista") is None
    assert r("lista", 60, 58, "lista") == 58 and r("lista", 60, 58, "escrita") == 60
    assert r("lista", 60, 0, "lista") == 60          # la hoja aún no se digitaliza: vale lo escrito
    assert r("grupos", None, 30, "lista") == 30 and r("grupos", 9, 0, "lista") is None
    assert reglas.cantidad_escrita(0, [5]) == 0 and reglas.cantidad_escrita(None, [5, None]) == 5
    assert "suman 70" in reglas.revisar_desglose([(40, 30, None)], 60)
    assert "20 menos" in reglas.revisar_desglose([(40, None, None)], 60) and not reglas.revisar_desglose([], 60)
    assert not reglas.revisar_desglose([(30, 30, None)], 60) and not reglas.revisar_desglose([(4, 1, 1)], None)


def test_que_le_falta(base, tmp_path):
    a = Actividad("Sin nada", programa_id=base.programa_id)
    actividades.guardar(base, a)
    assert actividades.todas(base)[0].faltan == tuple(c for c in reglas.DATOS if c != "alimentacion")
    a.fechas, a.descripcion = [Fecha(date(2027, 1, 2), personas=0)], "x"
    a.no_consta = ("lugar",)
    a.adjuntos = [Adjunto("alimentacion", foto(base, tmp_path))]   # solo se guarda: no comprueba asistencia
    actividades.guardar(base, a)
    assert actividades.todas(base)[0].faltan == ("comprobante",)
    a.adjuntos.append(Adjunto("foto", foto(base, tmp_path, "b.png")))
    actividades.guardar(base, a)
    uno = actividades.todas(base)[0]
    assert uno.faltan == () and (uno.fotos, uno.hojas) == (1, 1)


def test_grupos_cuenta_a_sus_inscritos(base):
    grupos = {g.codigo: g.id for g in consultas.grupos(base, 2027)}
    a = una(base, forma="grupos", grupos=[grupos["L1"], grupos["L2"]])
    assert actividades.todas(base)[0].personas == 52
    a.fechas = [Fecha(date(2026, 8, 5))]            # antes de que empezara el curso
    actividades.guardar(base, a)
    assert actividades.todas(base)[0].personas is None


def test_sin_programa_es_de_una_oficina(base):
    actividades.guardar(base, Actividad("Feria", oficina="Oficina de prueba"))
    assert actividades.todas(base)[0].programa == "Oficina de prueba"
    assert actividades.todas(base, base.programa_id) == []


def test_anular_y_reactivar(base):
    a = una(base)
    actividades.anular(base, a.id, "Repetida")
    assert not actividades.todas(base) and actividades.todas(base, con_anuladas=True)[0].anulada
    actividades.reactivar(base, a.id)
    assert len(actividades.todas(base)) == 1


def test_unir_personas_conserva_sus_actividades(base):
    a = una(base, forma="lista")
    una_, otra = ids(base, 2)
    a.asistentes = {a.fechas[0].id: [una_, otra]}
    actividades.guardar(base, a)
    personas.unir(base, una_, otra)
    assert actividades.leer(base, a.id).asistentes == {a.fechas[0].id: [una_]}
    assert actividades.todas(base)[0].personas == 1 and len(actividades.de_persona(base, una_)) == 1
    personas.reactivar(base, otra)                 # deshacer la unión le devuelve lo suyo
    assert actividades.todas(base)[0].personas == 2


def test_planilla_de_la_actividad(base):
    a = una(base, forma="lista")
    a.asistentes = {a.fechas[0].id: ids(base, 3)}
    actividades.guardar(base, a)
    hecha = emitir.emitir_planilla_de_actividad(base, a, a.fechas, True, 30, "Jóvenes", "Quien organiza")
    libro = load_workbook(hecha.archivo)
    assert libro.sheetnames == ["05-08-2027", "05-08-2027 (2)", "06-08-2027", "06-08-2027 (2)"]
    hoja, segunda, sin_lista = libro.worksheets[0], libro.worksheets[1], libro.worksheets[2]
    assert [hoja[c].value for c in ("A2", "A3", "A4", "P4")] == [
        "Actividad: Taller de prueba", "Grupo meta: Jóvenes", "Responsables: Quien organiza", "Fecha: 05/08/2027"]
    assert hoja["B9"].value and not hoja["B10"].value and hoja["A21"].value == 15
    # Cada persona lleva una sola marca de edad, una de sexo y una de etnia.
    for columnas in ("EFGH", "IJ", "KLMNO"):
        assert [hoja[f"{c}7"].value for c in columnas].count("X") <= 1
    assert "X" in (hoja["I7"].value, hoja["J7"].value)
    assert segunda["A7"].value == 16 and segunda["A2"].value == hoja["A2"].value
    dibujos = [n for n in zipfile.ZipFile(hecha.archivo).namelist() if re.fullmatch(r"xl/drawings/[^/]+\.xml", n)]
    assert len(dibujos) == 4  # el logo va en todas las hojas
    # La fecha que no tiene lista propia lleva a todas las personas de la actividad.
    assert [sin_lista[f"B{n}"].value for n in (7, 8, 9)] == [hoja[f"B{n}"].value for n in (7, 8, 9)] and "Hoja 1 de 2" in hoja.oddFooter.right.text
    assert zipfile.ZipFile(hecha.archivo).testzip() is None
    # Otra versión no reemplaza la primera, y no se mezcla con las del programa.
    otra = emitir.emitir_planilla_de_actividad(base, a, a.fechas[:1], False)
    assert otra.version == 2 and len(emitir.documentos_de_actividad(base, a.codigo)) == 2
    assert not emitir.documentos_del_mes(base, "planilla", 2027, 8)
    with pytest.raises(ValueError):
        emitir.emitir_planilla_de_actividad(base, a, [], False)


def test_programas_anteriores_reciben_la_herramienta(base, tmp_path):
    """Los que hacían informes la reciben; los demás quedan como estaban."""
    usan = {p.nombre: p.usa("actividades") for p in programas.todos(base)}
    assert usan == {"Centro de Computación": True, "CECMERT": False}
    programas.guardar(base, None, "Solo eventos", "", "Oficina", ("actividades",), Parametros())
    assert next(p for p in programas.todos(base) if p.nombre == "Solo eventos").paginas == ("actividades",)


def test_marcas_de_la_planilla():
    from cmc.documentos.planilla_de_actividad import columna_de_edad
    assert [columna_de_edad(e) for e in (0, 12, 13, 30, 31, 60, 61)] == list("EEFFGGH")


def test_la_plantilla_no_trae_datos_de_nadie():
    from cmc import rutas
    libro = load_workbook(rutas.carpeta_del_programa() / "plantillas" / "planilla_actividad.xlsx")
    hoja, = libro.worksheets
    assert all(c.value is None for fila in hoja["B7:Q21"] for c in fila) and not libro.properties.creator


def test_planilla_de_alimentacion_solo_si_aplica(base):
    a = una(base)
    assert "alimentacion" not in actividades.todas(base)[0].faltan
    a.alimentacion = True
    actividades.guardar(base, a)
    assert actividades.leer(base, a.id).alimentacion and "alimentacion" in actividades.todas(base)[0].faltan
    a.no_consta = ("alimentacion",)
    actividades.guardar(base, a)
    assert "alimentacion" not in actividades.todas(base)[0].faltan
    a.alimentacion = False  # si ya no aplica, tampoco se dice que no consta
    actividades.guardar(base, a)
    assert actividades.leer(base, a.id).no_consta == ()

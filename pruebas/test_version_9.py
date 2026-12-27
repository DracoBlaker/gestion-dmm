"""Versión 0.9.0: las actividades del mes en el informe."""

from datetime import date

from cmc import rutas
from cmc.datos import actividades
from cmc.datos.actividades import Adjunto, Fecha
from cmc.documentos.informe import W
from cmc.documentos.paquete import Paquete
from cmc.pantallas.informe import PaginaInforme
from cmc.tareas import emitir
from test_actividades import foto, ids, una


def _texto(archivo):
    raiz = Paquete(archivo).leer("word/document.xml")
    return "\n".join("".join(p.itertext(f"{{{W}}}t")) for p in raiz.iter(f"{{{W}}}p"))


def _fotos(archivo):
    return len([n for n in Paquete(archivo).partes if n.startswith("word/media/cmc")])


def test_el_informe_repite_el_bloque_por_actividad(base, tmp_path, app):
    imagenes = [foto(base, tmp_path, f"{i}.png") for i in range(5)]
    una(base, adjuntos=[Adjunto("foto", i) for i in imagenes] + [Adjunto("asistencia", imagenes[0])], total=105)
    una(base, titulo="Jornada", descripcion="", fechas=[Fecha(date(2027, 8, 20), personas=1)], no_consta=("lugar",))
    una(base, titulo="De otro mes", fechas=[Fecha(date(2027, 9, 1))])
    hecho = emitir.emitir_informe(base, 2027, 8, {}, [], [])
    texto = _texto(hecho.archivo)
    assert "Descripción de la actividad: Taller de prueba. Se explicó algo." in texto
    assert "Ubicación de la actividad: Salón y Escuela" in texto
    assert "Fecha de actividad: 05/08/2027 y 06/08/2027" in texto and "Beneficiados de la actividad: 105 personas." in texto
    assert "Medios de verificación: Fotografías y planilla de asistencia firmada" in texto
    assert "Fotografía No. 1" in texto and "Fotografía No. 2" not in texto      # la segunda no tiene fotos
    assert "Ubicación de la actividad: No consta" in texto and ": 1 persona." in texto
    assert texto.count("[ACTIVIDAD:") == 1                                     # a la segunda le falta el comprobante
    assert "Planilla de asistencia" in texto and "De otro mes" not in texto and "FOTO DE ACTIVIDAD" not in texto
    assert _fotos(hecho.archivo) == 6                                                # las cinco fotos y la planilla
    assert hecho.aviso.startswith("Incluye 2 actividades.")


def test_sin_actividades_no_queda_rastro_del_bloque(base, app):
    hecho = emitir.emitir_informe(base, 2027, 2, {}, [], [])
    assert "ACTIVIDAD" not in _texto(hecho.archivo) and "Fotografía No." not in _texto(hecho.archivo)
    assert "Incluye" not in hecho.aviso


def test_si_sigue_en_otro_mes_solo_cuenta_lo_de_este(base):
    p = ids(base, 5)
    a = una(base, forma="lista", fechas=[Fecha(date(2027, 8, 30), lugar="Salón"), Fecha(date(2027, 9, 2), lugar="Escuela")], total=80)
    a.asistentes = {a.fechas[0].id: p[:2], a.fechas[1].id: p}
    actividades.guardar(base, a)
    una(base, titulo="Solo total", fechas=[Fecha(date(2027, 8, 31)), Fecha(date(2027, 9, 1))], total=50)
    agosto = {d.actividad.titulo: d for d in actividades.del_mes(base, base.programa_id, 2027, 8)}
    assert agosto["Taller de prueba"].personas == 2 and agosto["Taller de prueba"].fechas[0].lugar == "Salón"
    # El total de los dos meses no se puede repartir: se pide el dato en lugar de repetirlo.
    assert agosto["Solo total"].personas is None and "personas" in agosto["Solo total"].faltan


def test_la_pantalla_recuerda_las_que_no_van(base, app, monkeypatch):
    monkeypatch.setattr("cmc.pantallas.informe.preguntar", lambda *a, **k: "Crear de todos modos")
    una(base)
    jornada = una(base, titulo="Jornada")
    p = PaginaInforme(base)
    p._mes._mes.setCurrentIndex(7)
    assert p._actividades.rowCount() == 2 and len(p._actividades.marcadas) == 2
    p._actividades.marcar([jornada.codigo], False)
    p._mes._mes.setCurrentIndex(8)
    assert p._actividades.isHidden() and "No hay actividades" in p._sobre_actividades.text()
    p._mes._mes.setCurrentIndex(7)
    assert jornada.codigo not in p._actividades.marcadas and len(p._actividades.marcadas) == 1
    nueva = una(base, titulo="Registrada después")
    p.al_mostrar()
    assert nueva.codigo in p._actividades.marcadas
    p._al_crear()
    texto = _texto(p.documentos.todos[0].archivo)
    assert "Registrada después" in texto and "Jornada" not in texto


def test_la_plantilla_anterior_se_actualiza_y_la_cambiada_no(base, monkeypatch):
    plantilla = rutas.carpeta_de_plantillas() / "informe.docx"
    actual = plantilla.read_bytes()
    plantilla.write_bytes(b"cambiada por la persona")
    rutas.preparar_carpetas()
    assert plantilla.read_bytes() == b"cambiada por la persona"
    import hashlib
    monkeypatch.setattr(rutas, "PLANTILLAS_ANTERIORES", {hashlib.sha256(b"cambiada por la persona").hexdigest()})
    rutas.preparar_carpetas()
    assert plantilla.read_bytes() == actual

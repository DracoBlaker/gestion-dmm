import sqlite3
from datetime import date

import pytest
from cmc.datos import consultas, programas
from cmc.datos.base import CARPETA_ESQUEMA, BaseDeDatos, ErrorDeBase
from cmc.tareas.sesion import elegir_programa


def test_la_base_nueva_esta_sana_y_no_se_duplica(base):
    from cmc.datos.ejemplo import crear_datos_de_ejemplo

    antes = base.fila("SELECT COUNT(*) FROM persona")[0]
    crear_datos_de_ejemplo(base)
    assert base.fila("SELECT COUNT(*) FROM persona")[0] == antes == 222
    assert base.esta_sana()


def test_una_accion_a_medias_no_se_guarda(base):
    with pytest.raises(sqlite3.IntegrityError), base.transaccion():
        base.insertar("programa", nombre="Programa a medias")
        base.insertar("curso", programa_id="no existe", nombre="X")
    assert not base.fila("SELECT 1 FROM programa WHERE nombre = 'Programa a medias'")


def test_cambio_de_grupo_conserva_la_historia(base):
    l1, l2 = consultas.grupos(base, 2027)[:2]
    paso = base.fila("SELECT * FROM paso_grupo WHERE grupo_id = ? LIMIT 1", (l1.id,))
    with base.transaccion():
        base.ejecutar("UPDATE paso_grupo SET hasta = '2027-03-07' WHERE id = ?", (paso["id"],))
        base.insertar("paso_grupo", inscripcion_id=paso["inscripcion_id"], grupo_id=l2.id, desde="2027-03-08")
    en = lambda g, m: len(consultas.alumnos_del_grupo(base, g.id, date(2027, m, 1), date(2027, m, 28)))
    assert (en(l1, 2), en(l2, 2)) == (30, 22)   # febrero no cambia
    assert (en(l1, 4), en(l2, 4)) == (29, 23)   # abril ya refleja el cambio
    assert consultas.contar_alumnos(base, date(2027, 3, 1), date(2027, 3, 31)) == 222  # no se cuenta dos veces


def test_actualizar_guarda_copia_y_deshace_si_falla(base, tmp_path):
    esquema = tmp_path / "esquema"
    esquema.mkdir()
    (esquema / "010_x.sql").write_text("SELECT 1;")
    (esquema / "011_malo.sql").write_text("CREATE TABLE nueva (a); ESTO NO ES SQL;")
    with pytest.raises(sqlite3.Error):
        base.actualizar_esquema(esquema)
    assert base.version_de_esquema() == 10
    assert not base.filas("SELECT 1 FROM sqlite_master WHERE name = 'nueva'")
    copia = BaseDeDatos(base.archivo.with_name("cmc antes de esquema 011.db"))
    assert copia.esta_sana() and copia.fila("SELECT COUNT(*) FROM persona")[0] == 222
    copia.cerrar()


def test_una_base_mas_nueva_no_se_toca(base):
    base.ejecutar("PRAGMA user_version = 99")
    with pytest.raises(ErrorDeBase):
        base.actualizar_esquema()


def test_orden_alfabetico_en_espanol():
    nombres = ["Nz", "Ñu", "Óscar", "Oa", "Zeta"]
    assert sorted(nombres, key=consultas.para_ordenar) == ["Nz", "Ñu", "Oa", "Óscar", "Zeta"]


def test_una_base_de_la_version_0_1_conserva_todo(tmp_path):
    """Se actualiza una base como la que ya está instalada, con documentos y un informe a medias."""
    base = BaseDeDatos(tmp_path / "cmc.db")
    solo_primero = tmp_path / "esquema"
    solo_primero.mkdir()
    (solo_primero / "001_inicial.sql").write_bytes((CARPETA_ESQUEMA / "001_inicial.sql").read_bytes())
    base.actualizar_esquema(solo_primero)
    cmc = base.insertar("programa", nombre="CMC")
    periodo = base.insertar("periodo", nombre="2027", anio=2027, inicio="2027-01-11", fin="2027-10-29")
    base.insertar("grupo", periodo_id=periodo, programa_id=cmc, codigo="L1", nombre_curso="X", nivel="Inicial",
                  dia_semana=0, hora_inicio="08:00", hora_fin="10:00", lugar="Aquí")
    base.insertar("persona", nombres="Ana", apellidos="Ejemplo")
    base.ejecutar("INSERT INTO borrador_informe VALUES (2027, 2, 'dato.jefe_inmediato', 'Alguien')")
    base.ejecutar("INSERT INTO documento_emitido VALUES ('d', 'informe', '2027-02', 1, 'documentos/a.docx', 'h', "
                  "'2026-12-25T10:00:00-06:00')")

    base.actualizar_esquema()
    assert programas.de_este_equipo(base) == []  # esa versión no anotaba en qué equipo estaba
    programas.mostrar_en_este_equipo(base, cmc, True)
    elegir_programa(base)
    unico = programas.todos(base)[0]
    assert (unico.nombre, unico.oficina) == ("Centro de Computación", "Centro Municipal de Computación")
    assert [g.codigo for g in consultas.grupos(base, 2027)] == ["L1"]
    assert consultas.leer_borrador(base, 2027, 2) == {"dato.jefe_inmediato": "Alguien"}
    assert consultas.documentos_del_mes(base, "informe", 2027, 2)[0].archivo == "documentos/a.docx"
    assert base.esta_sana()
    base.cerrar()


def test_otro_programa_no_ve_los_grupos_ni_los_documentos(base):
    consultas.guardar_borrador(base, 2027, 2, {"narrativa.x": "Del centro"})
    base.programa_id = programas.guardar(base, None, "Barbería", "", "Otra oficina", ["grupos"])
    assert consultas.grupos(base, 2027) == []
    assert consultas.contar_alumnos(base, date(2027, 2, 1), date(2027, 2, 28)) == 0
    assert consultas.leer_borrador(base, 2027, 2) == {}

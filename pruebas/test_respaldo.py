from datetime import datetime, timedelta

import pytest
from cmc import rutas
from cmc.datos import archivos, consultas, personas
from cmc.datos.base import BaseDeDatos
from cmc.tareas import cifrado, comparar, emitir, respaldo

CLAVE = "una frase con ñ"


@pytest.fixture
def con_archivos(base, tmp_path):
    """Una base con un documento creado y una foto en el informe."""
    original = tmp_path / "foto.jpg"
    original.write_bytes(b"foto" * 1000)
    foto = archivos.agregar(base, original)
    consultas.guardar_imagenes_del_informe(base, 2027, 2, "foto", [foto.huella])
    emitir.emitir_planilla(base, consultas.grupos(base, 2027)[0], 2027, 2)
    return base


def contenido_de(carpeta):
    return {a.relative_to(carpeta).as_posix(): a.read_bytes() for c in respaldo.CARPETAS
            for a in (carpeta / c).rglob("*") if a.is_file()}


@pytest.mark.parametrize("externo", [True, False])
def test_restaurar_devuelve_lo_mismo_y_conserva_lo_actual(con_archivos, tmp_path, externo):
    base = con_archivos
    if externo:
        archivo = tmp_path / "usb" / "respaldo.cmcrespaldo"
        archivo.parent.mkdir()
        respaldo.respaldar_externo(base, archivo, CLAVE)
        assert b"SQLite" not in archivo.read_bytes() and b"respaldo.json" not in archivo.read_bytes()
        assert list(archivo.parent.iterdir()) == [archivo]
    else:
        archivo = respaldo.respaldar_automatico(base)
    totales, archivos_antes = respaldo.totales(base), contenido_de(rutas.carpeta_de_datos())

    # Después del respaldo pasa algo malo.
    base.insertar("persona", nombres="De más", apellidos="X")
    for a in rutas.carpeta_de_archivos().rglob("*.jpg"):
        a.unlink()

    contenido = respaldo.preparar_restauracion(archivo, CLAVE if externo else "")
    assert contenido.totales == totales
    base.cerrar()
    anterior = respaldo.aplicar_restauracion()
    nueva = BaseDeDatos(rutas.archivo_de_base())
    assert respaldo.totales(nueva) == totales and nueva.esta_sana()
    nueva.cerrar()
    assert contenido_de(rutas.carpeta_de_datos()) == archivos_antes
    vieja = BaseDeDatos(anterior / "cmc.db")
    assert respaldo.totales(vieja)["personas"] == totales["personas"] + 1
    vieja.cerrar()


def test_descubre_clave_mala_y_archivo_danado(con_archivos, tmp_path):
    archivo = tmp_path / "r.cmcrespaldo"
    respaldo.respaldar_externo(con_archivos, archivo, CLAVE)
    with pytest.raises(respaldo.ErrorDeRespaldo, match="contraseña"):
        respaldo.revisar(archivo, "otra contraseña")
    entero = archivo.read_bytes()
    for danado in (entero[:-1], entero[: len(entero) // 2], entero[:200] + b"\0" + entero[201:]):
        archivo.write_bytes(danado)
        with pytest.raises(respaldo.ErrorDeRespaldo):
            respaldo.revisar(archivo, CLAVE)
    archivo.write_bytes(b"cualquier cosa")
    with pytest.raises(respaldo.ErrorDeRespaldo):
        respaldo.revisar(archivo)


def test_descubre_un_archivo_faltante(con_archivos):
    hecho = respaldo.respaldar_automatico(con_archivos)
    next((rutas.carpeta_de_respaldos() / "archivos").iterdir()).unlink()
    with pytest.raises(respaldo.ErrorDeRespaldo):
        respaldo.revisar(hecho)


@pytest.mark.parametrize("tamano", [0, 1, cifrado.BLOQUE - 1, cifrado.BLOQUE, cifrado.BLOQUE + 1, 2 * cifrado.BLOQUE])
def test_cifrado_ida_y_vuelta(tmp_path, tamano):
    origen, cerrado, vuelto = (tmp_path / n for n in "abc")
    origen.write_bytes(bytes(i % 251 for i in range(tamano)))
    cifrado.cifrar(origen, cerrado, CLAVE)
    cifrado.descifrar(cerrado, vuelto, CLAVE)
    assert vuelto.read_bytes() == origen.read_bytes()
    if tamano > cifrado.BLOQUE:  # quitar el último bloque completo también se nota
        cerrado.write_bytes(cerrado.read_bytes()[: len(cifrado.MARCA) + 23 + cifrado.BLOQUE + 16])
        with pytest.raises(cifrado.ClaveIncorrecta):
            cifrado.descifrar(cerrado, vuelto, CLAVE)


def test_cuales_se_conservan():
    hoy = datetime(2027, 6, 30, 17)
    fechas = [hoy - timedelta(days=d) for d in range(400)] + [hoy - timedelta(hours=3)]
    quedan = respaldo.que_conservar(fechas)
    assert set(fechas[:30]) <= quedan and hoy - timedelta(hours=3) in quedan   # también dos del mismo día
    assert 40 <= len(quedan) <= 55 and len({f.strftime("%Y-%m") for f in quedan}) == 14


def test_la_limpieza_no_borra_fotos_en_uso(con_archivos):
    base, carpeta = con_archivos, rutas.carpeta_de_respaldos()
    primero = respaldo.respaldar_automatico(base, datetime(2027, 2, 1, 10))
    ultimo = respaldo.respaldar_automatico(base, datetime(2027, 2, 1, 17))
    assert respaldo.automaticos() == [ultimo, primero]     # el segundo del día no reemplaza al primero
    (carpeta / "archivos" / ("0" * 64)).write_bytes(b"de nadie")
    ultimo = respaldo.respaldar_automatico(base, datetime(2027, 2, 2, 17))
    assert not (carpeta / "archivos" / ("0" * 64)).exists()
    assert respaldo.revisar(ultimo)


def test_dias_sin_respaldo_externo(con_archivos, tmp_path):
    assert respaldo.dias_sin_respaldo_externo(con_archivos, datetime.now()) is None
    respaldo.respaldar_externo(con_archivos, tmp_path / "r.cmcrespaldo", CLAVE)
    assert respaldo.dias_sin_respaldo_externo(con_archivos, datetime.now() + timedelta(days=9)) == 9


def test_sin_contrasena_es_un_solo_archivo_completo(con_archivos, tmp_path):
    archivo = tmp_path / "usb" / "r.cmcrespaldo"
    archivo.parent.mkdir()
    respaldo.respaldar_externo(con_archivos, archivo)
    antes = contenido_de(rutas.carpeta_de_datos())
    assert not cifrado.esta_cifrado(archivo) and list(archivo.parent.iterdir()) == [archivo]
    respaldo.preparar_restauracion(archivo)
    assert contenido_de(respaldo.carpeta_preparada()) == antes


def test_comparar_ve_cambios_aunque_la_cantidad_sea_igual(con_archivos):
    from cmc.pantallas.respaldos import resumir

    base = con_archivos
    archivo = respaldo.respaldar_automatico(base)

    def ver():
        contenido = respaldo.preparar_restauracion(archivo)
        d = comparar.comparar(base, rutas.carpeta_de_datos(), respaldo.carpeta_preparada())
        return d, resumir(contenido.totales, respaldo.totales(base), d)

    d, frase = ver()
    assert d.iguales and "mismos datos" in frase
    una = personas.buscar(base)[0]
    personas.guardar(base, una.id, {"telefono": "55551234"}, {"CUI": "1234567890101"})
    d, frase = ver()
    assert [(x.quien, x.dato, x.en_respaldo, x.ahora) for x in d.personas] == [
        (una.nombre, "DPI o CUI", "Sin dato", "1234567890101"), (una.nombre, "Teléfono", "Sin dato", "55551234")]
    assert "es la misma" in frase and "1 persona con datos distintos" in frase
    next(rutas.carpeta_de_documentos().rglob("*.xlsx")).write_bytes(b"editada")
    assert ver()[0].archivos == 1

import zipfile

import pytest
from cmc import rutas
from cmc.datos import consultas
from cmc.documentos import planilla
from cmc.documentos.informe import W, campos_de
from cmc.documentos.paquete import ErrorDePlantilla, Paquete
from cmc.tareas import emitir
from lxml import etree
from PySide6.QtGui import QColor, QImage


def celda(paquete, parte, nombre):
    for c in paquete.leer(parte).iter("{*}c"):
        if c.get("r") == nombre:
            return "".join(c.itertext())


def grupo(base, codigo):
    return next(g for g in consultas.grupos(base, 2027) if g.codigo == codigo)


def test_planilla_de_una_hoja(base):
    hecho = emitir.emitir_planilla(base, grupo(base, "M1"), 2027, 3, "Quien elabora & Cía.", "")
    p = Paquete(hecho.archivo)
    hoja = "xl/worksheets/sheet1.xml"
    assert celda(p, hoja, "U2") == "Martes" and celda(p, hoja, "U4") == "Marzo"
    assert celda(p, hoja, "C6") == "10 horas" and celda(p, hoja, "C4") == "X"
    total = next(c for c in p.leer(hoja).iter("{*}c") if c.get("r") == "L4")
    assert total.findtext("{*}v") == "25"           # se ve bien aunque Excel no recalcule
    assert celda(p, hoja, "B34") and "COUNTA" in celda(p, hoja, "L3")
    dibujo = p.partes["xl/drawings/drawing1.xml"].decode()
    # Los cuadros de texto y el logo siguen ahí.
    assert dibujo.count("<xdr:sp ") == 3 and dibujo.count("<xdr:pic>") == 1
    assert "Quien elabora &amp; Cía." in dibujo and "[Nombre de quien" not in dibujo
    assert "CECMERT" not in p.partes["xl/workbook.xml"].decode()


def test_planilla_de_dos_hojas_cuenta_a_todos(base, monkeypatch):
    monkeypatch.setattr(planilla, "EN_LA_PRIMERA", 25)  # normalmente caben 35 en la primera
    hecho = emitir.emitir_planilla(base, grupo(base, "L1"), 2027, 2)
    p = Paquete(hecho.archivo)
    una, dos = "xl/worksheets/sheet1.xml", "xl/worksheets/hojaCmc0x2.xml"
    valor = lambda parte, nombre: next(  # noqa: E731
        c.findtext("{*}v") for c in p.leer(parte).iter("{*}c") if c.get("r") == nombre)
    assert int(valor(una, "L3")) + int(valor(una, "M3")) == 30 == int(valor(una, "L4"))
    assert celda(p, dos, "A10") == "26" and celda(p, dos, "B14") and not celda(p, dos, "B15")
    # La segunda lleva un renglón que la une a la primera, en lugar del encabezado y del resumen.
    assert "Continuación de la planilla del grupo L1" in celda(p, dos, "A7")
    assert [p.leer(h).findtext(".//{*}oddFooter") for h in (una, dos)] == [
        f"&R&9Grupo L1      Hoja {n} de 2" for n in (1, 2)]  # abajo a la derecha
    ocultas = [f.get("r") for f in p.leer(dos).iter("{*}row") if f.get("hidden") == "1"]
    assert ocultas == list("123456") and celda(p, dos, "B39") is None and "drawing" not in str(p.partes[dos])
    # Las cuentas suman las dos hojas.
    assert "'L1 (2)'!" in celda(p, una, "L3") and "'L1'!F$10:F$34" in celda(p, dos, "P10")


@pytest.mark.parametrize("codigo", ["L1", "M1"])
def test_todo_archivo_interno_esta_declarado(base, codigo):
    """Excel se niega a abrir un archivo con piezas sueltas o declaradas de más."""
    p = Paquete(emitir.emitir_planilla(base, grupo(base, codigo), 2027, 2).archivo)
    tipos = p.leer("[Content_Types].xml")
    declaradas = {e.get("PartName")[1:] for e in tipos if e.get("PartName")}
    assert declaradas <= set(p.partes)
    extensiones = {e.get("Extension") for e in tipos if e.get("Extension")}
    for parte in p.partes:
        assert parte == "[Content_Types].xml" or parte in declaradas or parte.rsplit(".", 1)[1] in extensiones
        if parte.endswith(".rels") and parte != "_rels/.rels":
            carpeta = parte.split("_rels/")[0]
            assert carpeta + parte.split("_rels/")[1].removesuffix(".rels") in p.partes
            for r in p.leer(parte):
                if r.get("TargetMode") != "External":
                    partes = (carpeta + r.get("Target")).split("/")
                    while ".." in partes:
                        i = partes.index("..")
                        del partes[i - 1:i + 1]
                    assert "/".join(partes) in p.partes


def test_cada_emision_es_otra_version(base):
    g = grupo(base, "V3")
    uno, dos = (emitir.emitir_planilla(base, g, 2027, 2) for _ in range(2))
    assert (uno.version, dos.version) == (1, 2) and uno.archivo.exists() and dos.archivo.exists()


def test_los_documentos_creados_se_encuentran_despues(base):
    """Al volver a abrir el programa, la lista sale de la base y dice cómo está cada archivo."""
    g = grupo(base, "V3")
    uno, dos, tres = (emitir.emitir_planilla(base, g, 2027, 2) for _ in range(3))
    dos.archivo.write_bytes(b"editado")
    uno.archivo.unlink()
    lista = emitir.documentos_del_mes(base, "planilla", 2027, 2)
    assert [(d.version, d.falta, d.editado) for d in lista] == [
        (3, False, False), (2, False, True), (1, True, False)]
    assert emitir.documentos_del_mes(base, "planilla", 2027, 3) == []


def test_mes_sin_clases(base):
    with pytest.raises(ValueError):
        emitir.emitir_planilla(base, grupo(base, "L1"), 2027, 12)


def foto(ruta, ancho, alto):
    imagen = QImage(ancho, alto, QImage.Format.Format_ARGB32)
    imagen.fill(QColor("teal"))
    imagen.save(str(ruta))
    return ruta


def test_informe(base, tmp_path, app):
    fotos = [foto(tmp_path / f"f{i}.png", 1600, 900) for i in range(2)]
    escaneos = [foto(tmp_path / f"p{i}.jpg", 1100, 850) for i in range(5)]
    hecho = emitir.emitir_informe(base, 2027, 2, {
        "dato.jefe_inmediato": "Jefa & <Prueba>",
        "narrativa.dificultades": "Primera línea.\nSegunda línea.",
        "calc.anio_informe": "1999",
    }, fotos, escaneos)
    p = Paquete(hecho.archivo)
    raiz = p.leer("word/document.xml")
    texto = "".join(raiz.itertext(f"{{{W}}}t"))
    assert "Jefa & <Prueba>" in texto and "Primera línea.Segunda línea." in texto
    assert "[CALC" not in texto and "1999" not in texto and "febrero" in texto and "222 personas" in texto
    assert "MES DE FEBRERO 2027" in texto           # en el título va en mayúsculas
    assert "[EXTERNO" not in texto                  # lo ajeno queda en blanco y resaltado
    assert b"FFF2A8" in p.partes["word/document.xml"]
    assert "Guía de llenado" not in texto
    assert "[FOTO" not in texto and "[PLANILLA" not in texto   # no quedan recuadros vacíos
    assert "Supervis" in texto and "centros educativos:" not in texto and "Fotografía No. 1" in texto and "Fotografía No. 2" not in texto
    assert len([n for n in p.partes if n.startswith("word/media/cmc")]) == 7
    assert raiz.find(f"{{{W}}}body")[-1].tag == f"{{{W}}}sectPr"


def test_los_campos_salen_de_la_plantilla():
    campos = campos_de(rutas.carpeta_del_programa() / "plantillas" / "informe.docx")
    assert {c.clase for c in campos} == {"calc", "proyecto", "dato", "narrativa", "externo", "actividad"}
    assert next(c for c in campos if c.etiqueta == "dato.dias_clase").descripcion == "Días de clase"


def test_plantilla_danada_explica_el_problema(tmp_path):
    (tmp_path / "mala.xlsx").write_text("no es un zip")
    with pytest.raises(ErrorDePlantilla):
        Paquete(tmp_path / "mala.xlsx")

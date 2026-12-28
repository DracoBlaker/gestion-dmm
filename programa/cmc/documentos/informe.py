"""Llena el informe mensual desde la plantilla de Word.

La plantilla marca cada dato con un campo que tiene una etiqueta, por ejemplo
«calc.mes_informe» o «narrativa.dificultades». El sistema lee esas etiquetas del
propio archivo, así que se puede cambiar la plantilla sin tocar el programa.

El comienzo de la etiqueta dice quién la llena:
  calc.       la calcula el sistema
  dato.       alguien la escribe tal cual, como un nombre
  proyecto.   texto del proyecto que casi nunca cambia; se escribe una vez
  narrativa.  texto redactado por la persona encargada
  externo.    lo entrega otra oficina; el sistema no lo calcula
  actividad.  un bloque que se repite por cada actividad del mes
"""

import copy
import re
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from cmc.documentos.imagenes import Imagen, preparar, preparar_hojas
from cmc.documentos.paquete import R, Paquete

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PARTE = "word/document.xml"
# Lo que dice la plantilla debajo del nombre de cada firma.
PUESTOS = {"puesto.1": "Encargado de Educación", "puesto.2": "Directora de la Oficina Municipal de La Mujer", "puesto.3": "Gerente Municipal"}
EMU = 914400  # unidades de Word en una pulgada
TITULO_DE_LA_GUIA = "Guía de llenado"


@dataclass(frozen=True)
class Campo:
    etiqueta: str
    descripcion: str

    @property
    def clase(self) -> str:
        return self.etiqueta.split(".", 1)[0]


@dataclass(frozen=True)
class ActividadDelInforme:
    valores: dict[str, str]             # «lugar», «fecha»… Lo que no está queda marcado entre corchetes
    fotos: list[Path]
    planillas: list[tuple[str, Path]] = field(default_factory=list)   # título y archivo, en imagen o PDF


def _w(nombre: str) -> str:
    return f"{{{W}}}{nombre}"


def campos_de(plantilla: Path) -> list[Campo]:
    """Campos de la plantilla, en orden y sin repetir."""
    encontrados = {}
    for sdt in Paquete(plantilla).leer(PARTE).iter(_w("sdt")):
        etiqueta = _etiqueta(sdt)
        if etiqueta and "." in etiqueta and etiqueta not in encontrados:
            encontrados[etiqueta] = Campo(etiqueta, _descripcion(sdt, etiqueta))
    return list(encontrados.values())


def _etiqueta(sdt) -> str | None:
    tag = sdt.find(f"{_w('sdtPr')}/{_w('tag')}")
    return tag.get(_w("val")) if tag is not None else None


def _descripcion(sdt, etiqueta: str) -> str:
    """Del texto «[DATO: días de clase]» toma «Días de clase»."""
    texto = "".join(sdt.itertext(_w("t")))
    encontrado = re.fullmatch(r"\[[^:\]]+:\s*(.+)\]", texto)
    legible = encontrado[1] if encontrado else etiqueta.split(".", 1)[1].replace("_", " ")
    return legible[0].upper() + legible[1:]


def llenar_informe(plantilla: Path, destino: Path, valores: dict[str, str],
                   fotos: list[Path] = (), planillas: list[Path] = (),
                   actividades: list[ActividadDelInforme] = (), relleno: str = "FFF2A8") -> list[str]:
    """Crea el Word. Devuelve las etiquetas que quedaron sin llenar.

    Lo propio que no tiene valor conserva su marca entre corchetes, para que se note.
    Lo de otras oficinas queda en blanco y resaltado, listo para que ellas lo escriban.
    """
    paquete = Paquete(plantilla)
    raiz = paquete.leer(PARTE)
    _quitar_guia(raiz)
    # Medidas pensadas para los recuadros de la plantilla, en pulgadas.
    _poner_imagenes(paquete, raiz, "[FOTO:", [preparar(f, 2.8, 2.1) for f in fotos])
    _poner_imagenes(paquete, raiz, "[PLANILLA:", [hoja for p in planillas for hoja in preparar_hojas(p, 5.8, 3.9)])
    _poner_actividades(paquete, raiz, actividades)
    _poner_puestos(raiz, valores)

    faltan = []
    for sdt in list(raiz.iter(_w("sdt"))):
        etiqueta = _etiqueta(sdt)
        if not etiqueta or "." not in etiqueta:
            continue
        if etiqueta.startswith("actividad."):  # ya se llenó; queda solo si le falta el dato
            if "[ACTIVIDAD:" in "".join(sdt.itertext(_w("t"))):
                faltan.append(etiqueta)
            continue
        if valores.get(etiqueta, "").strip():
            valor = valores[etiqueta].strip()
            if etiqueta.startswith("proyecto."):
                sdt, valor = _un_parrafo_por_renglon(sdt, valor)
            _escribir_en(sdt, valor.upper() if _en_mayusculas(sdt) else valor)
            continue
        if etiqueta not in faltan:
            faltan.append(etiqueta)
        if etiqueta.startswith("externo."):
            _dejar_en_blanco(sdt, relleno)

    paquete.escribir(PARTE, raiz)
    paquete.guardar(destino)
    return faltan


def admite_actividades(plantilla: Path) -> bool:
    return any(c.clase == "actividad" for c in campos_de(plantilla))


def _poner_actividades(paquete, raiz, actividades: list[ActividadDelInforme]) -> None:
    """Repite el bloque de la plantilla: de su «Fotografía No.» a su último dato."""
    cuerpo = raiz.find(_w("body"))
    partes = [e for e in cuerpo if "ACTIVIDAD:" in "".join(e.itertext(_w("t")))]
    if not partes:
        return
    bloque = list(cuerpo)[cuerpo.index(partes[0]):cuerpo.index(partes[-1]) + 1]
    # La numeración sigue después de la última fotografía que ya tiene la plantilla.
    numeros = [int(n) for e in cuerpo for n in re.findall(r"^Fotografía No\. (\d+)", "".join(e.itertext(_w("t"))))]
    numero = max(numeros, default=0)
    for una in actividades:
        copia = [copy.deepcopy(e) for e in bloque]
        for elemento in copia:
            bloque[0].addprevious(elemento)
        if una.fotos:
            numero += 1
            _llenar_fotos(paquete, copia, una.fotos)
        else:  # sin fotos no lleva recuadros, y su título queda como un renglón en blanco que la separa
            for elemento in [e for e in copia if e.tag == _w("tbl")]:
                cuerpo.remove(elemento)
                copia.remove(elemento)
            for hijo in [h for h in copia[0] if h.tag != _w("pPr")]:
                copia[0].remove(hijo)
        for elemento in copia:
            for sdt in list(elemento.iter(_w("sdt"))):
                propiedades = sdt.find(_w("sdtPr"))
                for repetido in propiedades.findall(_w("id")):  # Word pone uno distinto a cada copia
                    propiedades.remove(repetido)
                clave = (_etiqueta(sdt) or "").removeprefix("actividad.")
                valor = str(numero) if clave == "numero" else una.valores.get(clave, "")
                if valor:
                    _escribir_en(sdt, valor)
        _agregar_planillas(paquete, copia[-1], una.planillas)
    for elemento in bloque:
        cuerpo.remove(elemento)


def _agregar_planillas(paquete, despues_de, planillas: list[tuple[str, Path]]) -> None:
    """Debajo de los datos de la actividad, sus planillas firmadas, cada hoja con su título.

    Van casi del ancho de la página y sin orillas blancas: de las horizontales, que son las usuales, caben dos por página."""
    for titulo, archivo in planillas:
        hojas = preparar_hojas(archivo, 6.0, 3.9, alto_si_es_vertical=7.6)
        for numero, hoja in enumerate(hojas, 1):
            rotulo = etree.Element(_w("p"))
            propiedades = etree.SubElement(rotulo, _w("pPr"))
            etree.SubElement(propiedades, _w("keepNext"))  # que el título no quede solo al final de una página
            etree.SubElement(propiedades, _w("spacing"), {_w("before"): "120", _w("after"): "60"})
            tramo = etree.SubElement(rotulo, _w("r"))
            etree.SubElement(etree.SubElement(tramo, _w("rPr")), _w("b"))
            etree.SubElement(tramo, _w("t")).text = titulo + (f", hoja {numero} de {len(hojas)}" if len(hojas) > 1 else "")
            lugar = etree.Element(_w("p"))
            etree.SubElement(etree.SubElement(lugar, _w("pPr")), _w("jc"), {_w("val"): "center"})
            despues_de.addnext(rotulo)
            rotulo.addnext(lugar)
            _insertar(paquete, lugar, hoja)
            despues_de = lugar


def _poner_puestos(raiz, valores: dict[str, str]) -> None:
    """Cambia el puesto que va debajo de cada firma por el que se escribió."""
    for clave, de_la_plantilla in PUESTOS.items():
        puesto = valores.get(clave, "").strip()
        if not puesto or puesto == de_la_plantilla:
            continue
        for parrafo in raiz.iter(_w("p")):
            letras = list(parrafo.iter(_w("t")))
            if "".join(t.text or "" for t in letras).strip() == de_la_plantilla:
                for t in letras:
                    t.text = ""
                letras[0].text = puesto


def _llenar_fotos(paquete, copia, fotos: list[Path]) -> None:
    fila = next(e for tabla in copia if tabla.tag == _w("tbl") for e in tabla.iter(_w("tr")))
    por_fila = len(fila.findall(_w("tc")))
    filas = [fila] + [copy.deepcopy(fila) for _ in range((len(fotos) - 1) // por_fila)]
    for anterior, nueva in zip(filas, filas[1:]):
        anterior.addnext(nueva)
    casillas = [c.find(_w("p")) for f in filas for c in f.findall(_w("tc"))]
    for casilla, foto in zip(casillas, fotos):
        _insertar(paquete, casilla, preparar(foto, 2.8, 2.1))
    _quitar_recuadros(casillas[len(fotos):])


def _en_mayusculas(sdt) -> bool:
    """El mes va en mayúsculas si el resto de su renglón está así, como en el título."""
    if not _etiqueta(sdt).startswith("calc."):
        return False
    parrafo = next(sdt.iterancestors(_w("p")), None)
    if parrafo is None:
        return False
    fuera = "".join(t.text or "" for t in parrafo.iter(_w("t"))
                    if not any(a.tag == _w("sdt") for a in t.iterancestors()))
    return fuera.isupper()


def _escribir_en(sdt, texto: str) -> None:
    """Pone el texto en el campo con su letra original y quita el color de «pendiente»."""
    propiedades = sdt.find(_w("sdtPr"))
    for nombre in ("showingPlcHdr", "placeholder"):
        for elemento in propiedades.findall(_w(nombre)):
            propiedades.remove(elemento)
    lineas = texto.splitlines()
    tipo = propiedades.find(_w("text"))
    if tipo is not None and len(lineas) > 1:
        tipo.set(_w("multiLine"), "1")
    if len(lineas) > 1:
        # Un renglón corto dentro de un párrafo justificado se estiraría.
        parrafo = next(sdt.iterancestors(_w("p")), None)
        ajuste = parrafo.find(f"{_w('pPr')}/{_w('jc')}") if parrafo is not None else None
        if ajuste is not None and ajuste.get(_w("val")) == "both":
            ajuste.set(_w("val"), "left")

    primero, *demas = sdt.find(_w("sdtContent")).iter(_w("r"))
    for tramo in demas:
        tramo.getparent().remove(tramo)
    formato = primero.find(_w("rPr"))
    if formato is not None:
        for sombra in formato.findall(_w("shd")):
            formato.remove(sombra)
    for hijo in list(primero):
        if hijo is not formato:
            primero.remove(hijo)
    for numero, linea in enumerate(lineas):
        if numero:
            etree.SubElement(primero, _w("br"))
        elemento = etree.SubElement(primero, _w("t"))
        elemento.text = linea
        elemento.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _un_parrafo_por_renglon(sdt, texto: str):
    """Si el campo está solo en su párrafo, lo repite para cada renglón. Devuelve el último y su texto."""
    parrafo = sdt.getparent()
    *antes, ultimo = [r for r in texto.splitlines() if r.strip()]
    if parrafo.tag != _w("p") or any(h.tag not in (_w("pPr"), _w("sdt")) for h in parrafo):
        return sdt, texto
    for renglon in antes:
        otro = copy.deepcopy(parrafo)
        parrafo.addprevious(otro)
        propio = otro.find(_w("sdt"))
        for repetido in propio.find(_w("sdtPr")).findall(_w("id")):
            repetido.getparent().remove(repetido)
        _escribir_en(propio, renglon)
    return sdt, ultimo


def _dejar_en_blanco(sdt, relleno: str) -> None:
    """Cambia la marca por un espacio resaltado."""
    tramos = list(sdt.find(_w("sdtContent")).iter(_w("r")))
    for numero, tramo in enumerate(tramos):
        for texto in tramo.findall(_w("t")):
            texto.text = "\u00a0" * 12 if numero == 0 else ""
        formato = tramo.find(_w("rPr"))
        if formato is None:
            formato = etree.Element(_w("rPr"))
            tramo.insert(0, formato)
        for anterior in formato.findall(_w("shd")):
            anterior.set(_w("fill"), relleno)
        if formato.find(_w("shd")) is None:
            etree.SubElement(formato, _w("shd"), {_w("val"): "clear", _w("color"): "auto", _w("fill"): relleno})


def _quitar_guia(raiz) -> None:
    """Elimina la guía de llenado del final; la plantilla pide no entregarla."""
    cuerpo = raiz.find(_w("body"))
    borrar = False
    for elemento in list(cuerpo):
        if elemento.tag == _w("p") and "".join(elemento.itertext(_w("t"))).startswith(TITULO_DE_LA_GUIA):
            borrar = True
        if borrar and elemento.tag != _w("sectPr"):
            cuerpo.remove(elemento)


# --- Imágenes -------------------------------------------------------------------------


def _poner_imagenes(paquete, raiz, marca: str, imagenes: list[Imagen]) -> None:
    """Pone las imágenes en los recuadros de esa marca. Faltan recuadros: se agregan filas. Sobran: se quitan."""
    def casillas():
        return [p for p in raiz.iter(_w("p"))
                if "".join(p.itertext(_w("t"))).startswith(marca) and p.getparent().tag == _w("tc")]

    libres = casillas()
    if not libres:
        return
    fila = next(libres[-1].iterancestors(_w("tr")))
    por_fila = sum(next(c.iterancestors(_w("tr"))) is fila for c in libres)
    for _ in range(-(-(len(imagenes) - len(libres)) // por_fila)):
        fila.addnext(copy.deepcopy(fila))
    libres = casillas()
    for casilla, imagen in zip(libres, imagenes):
        _insertar(paquete, casilla, imagen)
    _quitar_recuadros(libres[len(imagenes):])


def _quitar_recuadros(vacias: list) -> None:
    """Quita los recuadros sin imagen. La última foto de una fila ocupa el lugar de los que se quitaron.

    Si la tabla se queda sin ninguna, se va también el título que tiene encima, «Fotografía No. 1» por ejemplo.
    """
    for parrafo in reversed(vacias):
        casilla = next(parrafo.iterancestors(_w("tc")))
        fila = casilla.getparent()
        casillas = fila.findall(_w("tc"))
        if len(casillas) > 1:
            _ensanchar(casillas[casillas.index(casilla) - 1], casilla)
            fila.remove(casilla)
            continue
        tabla = fila.getparent()
        tabla.remove(fila)
        if tabla.find(_w("tr")) is None:
            titulo = tabla.getprevious()
            if titulo is not None and titulo.tag == _w("p"):
                titulo.getparent().remove(titulo)
            tabla.getparent().remove(tabla)


def _ensanchar(queda, sale) -> None:
    def medida(casilla, nombre, si_falta):
        elemento = casilla.find(f"{_w('tcPr')}/{_w(nombre)}")
        return elemento, int(elemento.get(_w("w" if nombre == "tcW" else "val"))) if elemento is not None else si_falta

    propiedades = queda.find(_w("tcPr"))
    if propiedades is None:
        propiedades = etree.Element(_w("tcPr"))
        queda.insert(0, propiedades)
    (ancho, uno), (_, otro) = medida(queda, "tcW", 0), medida(sale, "tcW", 0)
    if ancho is not None:
        ancho.set(_w("w"), str(uno + otro))
    (abarca, columnas), (_, mas) = medida(queda, "gridSpan", 1), medida(sale, "gridSpan", 1)
    if abarca is None:
        abarca = etree.Element(_w("gridSpan"))
        # Word exige que vaya justo después del ancho.
        ancho.addnext(abarca) if ancho is not None else propiedades.insert(0, abarca)
    abarca.set(_w("val"), str(columnas + mas))


def _insertar(paquete: Paquete, parrafo, imagen: Imagen) -> None:
    numero = 1
    while f"word/media/cmc{numero}.jpg" in paquete.partes:
        numero += 1
    paquete.partes[f"word/media/cmc{numero}.jpg"] = imagen.contenido
    paquete.declarar_extension("jpg", "image/jpeg")
    identificador = paquete.agregar_relacion("word/_rels/document.xml.rels", "image", f"media/cmc{numero}.jpg")

    for hijo in list(parrafo):
        if hijo.tag != _w("pPr"):
            parrafo.remove(hijo)
    ancho, alto = round(imagen.ancho * EMU), round(imagen.alto * EMU)
    parrafo.append(etree.fromstring(f"""
      <w:r xmlns:w="{W}" xmlns:r="{R}"
           xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
           xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
           xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:drawing>
        <wp:inline distT="0" distB="0" distL="0" distR="0">
          <wp:extent cx="{ancho}" cy="{alto}"/>
          <wp:docPr id="{90000 + numero}" name="Imagen {numero}"/>
          <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
            <pic:pic>
              <pic:nvPicPr><pic:cNvPr id="{numero}" name="cmc{numero}.jpg"/><pic:cNvPicPr/></pic:nvPicPr>
              <pic:blipFill><a:blip r:embed="{identificador}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
              <pic:spPr>
                <a:xfrm><a:off x="0" y="0"/><a:ext cx="{ancho}" cy="{alto}"/></a:xfrm>
                <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
              </pic:spPr>
            </pic:pic>
          </a:graphicData></a:graphic>
        </wp:inline></w:drawing></w:r>"""))

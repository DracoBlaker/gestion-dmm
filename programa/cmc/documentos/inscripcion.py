"""Llena la planilla de inscripción del Ministerio desde la plantilla de Word.

La plantilla marca cada dato con su nombre entre comillas, por ejemplo «nombre1». Para varias
personas se repite la planilla completa dentro del mismo archivo, y cada una empieza en hoja nueva.
"""

import re
from copy import deepcopy
from pathlib import Path

from cmc.documentos.paquete import Paquete

PARTE = "word/document.xml"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_DIBUJO = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr"
_ESPACIO = "{http://www.w3.org/XML/1998/namespace}space"


def llenar_inscripcion(plantilla: Path, destino: Path, personas: list[dict[str, str]]) -> None:
    """Un dato que no venga, o venga vacío, deja su lugar en blanco para escribirlo a mano."""
    paquete = Paquete(plantilla)
    raiz = paquete.leer(PARTE)
    cuerpo = raiz.find(f"{_W}body")
    final = cuerpo.find(f"{_W}sectPr")  # las medidas de la hoja van una sola vez, al final
    modelo = [pieza for pieza in cuerpo if pieza is not final]
    for pieza in modelo:
        cuerpo.remove(pieza)
    for numero, datos in enumerate(personas):
        copia = [deepcopy(pieza) for pieza in modelo]
        if numero:
            _empezar_en_hoja_nueva(copia)
        for pieza in copia:
            for letras in pieza.iter(f"{_W}t"):
                if "«" in (letras.text or ""):
                    letras.text = re.sub("«([^»]*)»", lambda hallado: datos.get(hallado[1]) or "", letras.text)
                    letras.set(_ESPACIO, "preserve")
            final.addprevious(pieza)
    for numero, dibujo in enumerate(raiz.iter(_DIBUJO), 1):
        dibujo.set("id", str(numero))  # Word pide que no se repitan
    paquete.escribir(PARTE, raiz)
    paquete.guardar(destino)


def campos_de(plantilla: Path) -> set[str]:
    letras = "".join(t.text or "" for t in Paquete(plantilla).leer(PARTE).iter(f"{_W}t"))
    return set(re.findall("«([^»]*)»", letras))


def _empezar_en_hoja_nueva(piezas: list) -> None:
    """Marca el primer párrafo de la planilla para que empiece arriba de otra hoja."""
    parrafo = next(p for pieza in piezas for p in pieza.iter(f"{_W}p"))
    orden = parrafo.find(f"{_W}pPr")
    if orden is None:
        orden = parrafo.makeelement(f"{_W}pPr")
        parrafo.insert(0, orden)
    salto = orden.makeelement(f"{_W}pageBreakBefore")
    estilo = orden.find(f"{_W}pStyle")
    orden.insert(0 if estilo is None else 1, salto)

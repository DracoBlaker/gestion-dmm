"""Abrir y guardar archivos de Word y Excel sin perder nada de su diseño.

Un .docx o un .xlsx es un .zip con archivos XML adentro. Aquí se cambia solo el
dato que hace falta y el resto queda igual. Las bibliotecas que reescriben el
Excel completo borran los cuadros de texto de la planilla; por eso no se usan.
"""

import zipfile
from pathlib import Path

from lxml import etree

RELACIONES = "http://schemas.openxmlformats.org/package/2006/relationships"
TIPOS = "http://schemas.openxmlformats.org/package/2006/content-types"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


class ErrorDePlantilla(Exception):
    """La plantilla no tiene lo que el sistema necesita."""


class Paquete:
    def __init__(self, archivo: Path):
        try:
            with zipfile.ZipFile(archivo) as zip_:
                self.partes = {nombre: zip_.read(nombre) for nombre in zip_.namelist()}
        except (OSError, zipfile.BadZipFile) as error:
            raise ErrorDePlantilla(f"No se pudo abrir la plantilla {Path(archivo).name}.") from error

    def leer(self, parte: str) -> etree._Element:
        if parte not in self.partes:
            raise ErrorDePlantilla(f"A la plantilla le falta la parte «{parte}».")
        return etree.fromstring(self.partes[parte])

    def escribir(self, parte: str, raiz: etree._Element) -> None:
        self.partes[parte] = etree.tostring(raiz, xml_declaration=True, encoding="UTF-8", standalone=True)

    def guardar(self, destino: Path) -> None:
        """Escribe primero un archivo provisional; así nunca queda uno a medias."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        provisional = destino.with_name(destino.name + ".parcial")
        with zipfile.ZipFile(provisional, "w", zipfile.ZIP_DEFLATED) as zip_:
            for nombre, contenido in self.partes.items():
                zip_.writestr(nombre, contenido)
        provisional.replace(destino)

    # --- Relaciones: qué archivo interno usa a cuál ---

    def agregar_relacion(self, parte_rels: str, tipo: str, destino: str) -> str:
        """Conecta una parte con otra y devuelve el identificador creado."""
        raiz = self.leer(parte_rels)
        usados = {r.get("Id") for r in raiz}
        numero = 1
        while f"rIdCmc{numero}" in usados:
            numero += 1
        etree.SubElement(raiz, f"{{{RELACIONES}}}Relationship",
                         Id=f"rIdCmc{numero}", Type=f"{R}/{tipo}", Target=destino)
        self.escribir(parte_rels, raiz)
        return f"rIdCmc{numero}"

    def declarar_parte(self, parte: str, tipo: str) -> None:
        raiz = self.leer("[Content_Types].xml")
        etree.SubElement(raiz, f"{{{TIPOS}}}Override", PartName=f"/{parte}", ContentType=tipo)
        self.escribir("[Content_Types].xml", raiz)

    def declarar_extension(self, extension: str, tipo: str) -> None:
        raiz = self.leer("[Content_Types].xml")
        if not any(e.get("Extension", "").lower() == extension for e in raiz):
            nuevo = etree.Element(f"{{{TIPOS}}}Default", Extension=extension, ContentType=tipo)
            raiz.insert(0, nuevo)
            self.escribir("[Content_Types].xml", raiz)

    def quitar_parte(self, parte: str) -> None:
        """Elimina una parte y su declaración."""
        self.partes.pop(parte, None)
        raiz = self.leer("[Content_Types].xml")
        for elemento in list(raiz):
            if elemento.get("PartName") == f"/{parte}":
                raiz.remove(elemento)
        self.escribir("[Content_Types].xml", raiz)

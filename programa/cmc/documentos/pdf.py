"""Convierte un Word o un Excel a PDF con el Office instalado en el equipo.

Se le pide a Word o a Excel que lo haga, para que el PDF salga igual que al
imprimir. Si no hay Office, o si no responde, se usa LibreOffice, que es gratuito.

Para unir varios PDF y para verlos antes de imprimir se usa PDFium, el lector de PDF de Chrome.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


NO_CONTESTO = "El programa que hace el PDF tardó demasiado en responder. Ábralo aparte y revise si muestra algún mensaje."


class NoSePudoConvertir(Exception):
    """No hay con qué hacer el PDF, o el programa de Office no respondió."""


# PowerShell viene con Windows. Las rutas viajan en variables de entorno para que
# los espacios y las tildes no den problemas. ReadOnly evita cambiar el original.
_EXCEL = """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject Excel.Application
try {
  $app.DisplayAlerts = $false
  $libro = $app.Workbooks.Open($env:CMC_ORIGEN, 0, $true)
  $libro.ExportAsFixedFormat(0, $env:CMC_DESTINO)
  $libro.Close($false)
} finally { $app.Quit() }
"""
_WORD = """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject Word.Application
try {
  $app.DisplayAlerts = 0
  $documento = $app.Documents.Open($env:CMC_ORIGEN, $false, $true)
  $documento.ExportAsFixedFormat($env:CMC_DESTINO, 17)
  $documento.Close(0)
} finally { $app.Quit() }
"""


_SIN_RESPUESTA: set[str] = set()  # Word o Excel que no contestó desde que se abrió el sistema: no se espera otra vez


def hay_office(programa: str) -> bool:
    """«programa» es Word o Excel. Al instalarse, Office anota en Windows el nombre con el que se le piden cosas."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, f"{programa}.Application"))
        return True
    except OSError:
        return False


def convertir(origen: Path, destino: Path, espera: int = 120) -> None:
    try:
        destino.unlink(missing_ok=True)
    except OSError as error:
        raise NoSePudoConvertir(f"«{destino.name}» está abierto en otro programa. Ciérrelo y repita la acción.") from error
    detalle = "En este equipo no se encontró Office ni LibreOffice."
    office = "Excel" if origen.suffix == ".xlsx" else "Word"
    if office not in _SIN_RESPUESTA and hay_office(office):
        orden = ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 _EXCEL if origen.suffix == ".xlsx" else _WORD]
        entorno = os.environ | {"CMC_ORIGEN": str(origen), "CMC_DESTINO": str(destino)}
        detalle = _correr(orden, espera, entorno)
        if destino.exists():
            return
        if detalle == NO_CONTESTO:  # por ejemplo, porque pide activarse
            _SIN_RESPUESTA.add(office)
    programa = libreoffice()
    if programa:
        # Con un perfil propio funciona aunque la persona tenga LibreOffice abierto.
        perfil = (Path(tempfile.gettempdir()) / "gestion-dmm-libreoffice").as_uri()
        detalle = _correr([programa, f"-env:UserInstallation={perfil}", "--headless", "--convert-to", "pdf",
                           "--outdir", str(destino.parent), str(origen)], espera)
        hecho = destino.parent / (origen.stem + ".pdf")
        if hecho.exists() and hecho != destino:
            hecho.replace(destino)
    if not destino.exists():
        raise NoSePudoConvertir(detalle)


def unir(partes: list[Path], destino: Path) -> None:
    """Junta varios PDF en uno, en ese orden."""
    import pypdfium2

    junto = pypdfium2.PdfDocument.new()
    try:
        for parte in partes:
            with pypdfium2.PdfDocument(parte) as uno:
                junto.import_pages(uno)
        provisional = destino.with_name(destino.name + ".parcial")
        junto.save(provisional)
    except pypdfium2.PdfiumError as error:
        raise NoSePudoConvertir(str(error)) from error
    finally:
        junto.close()
    try:
        provisional.replace(destino)
    except OSError as error:
        provisional.unlink(missing_ok=True)
        raise NoSePudoConvertir(f"«{destino.name}» está abierto en otro programa. Ciérrelo y repita la acción.") from error


def _correr(orden, espera, entorno=None) -> str:
    """Ejecuta un programa sin mostrar ventanas y devuelve su mensaje de error."""
    try:
        resultado = subprocess.run(
            orden, env=entorno, capture_output=True, timeout=espera,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return resultado.stderr.decode(errors="replace").strip()[:500]
    except subprocess.TimeoutExpired:
        return NO_CONTESTO
    except OSError as error:
        return str(error)


def libreoffice() -> str | None:
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        for carpeta in ("LibreOffice", "Programs/LibreOffice"):
            programa = Path(os.environ.get(variable) or "/no") / carpeta / "program" / "soffice.exe"
            if programa.exists():
                return str(programa)
    return shutil.which("soffice")

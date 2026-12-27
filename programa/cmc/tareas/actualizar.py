"""Buscar e instalar una versión nueva desde GitHub. Solo se usa cuando alguien lo pide en Ajustes.

Si el repositorio es público no hace falta nada más. Si es privado, cada equipo necesita un permiso («token») que solo
deja leerlo. Se guarda cifrado por Windows y fuera de los datos: no va en los respaldos ni sirve en otro equipo.
En la rama «instaladores» están el instalador y «ultima.json», que dice su versión y su huella.
"""

import base64
import ctypes
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import gettempdir
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cmc import VERSION, rutas

LUGAR = "https://api.github.com/repos/DracoBlaker/gestion-dmm/contents/{}?ref=instaladores"
ESPERA = 20  # segundos sin respuesta


class NoSePudo(Exception):
    """El mensaje se puede mostrar tal como está."""


class PermisoNoValido(NoSePudo):
    pass


@dataclass(frozen=True)
class Nueva:
    version: str
    archivo: str
    sha256: str
    novedades: tuple[str, ...]


def buscar(permiso: str = "") -> Nueva | None:
    """La versión publicada, si es más nueva que la de este equipo. Sin permiso solo se ve un repositorio público."""
    try:
        datos = json.loads(b"".join(_pedir("ultima.json", permiso)))
        nueva = Nueva(datos["version"], datos["archivo"], datos["sha256"].lower(), tuple(datos.get("novedades", ())))
        es_nueva = _numeros(nueva.version) > _numeros(VERSION)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise NoSePudo("Lo publicado no se entiende. Es posible que la publicación haya quedado a medias.") from None
    return nueva if es_nueva else None


def descargar(nueva: Nueva, permiso: str, avance=lambda _: None) -> Path:
    """Descarga el instalador y comprueba que llegó completo y sin cambios. «avance» recibe los megas."""
    destino = Path(gettempdir()) / f"Instalar-Gestion-DMM-{nueva.version}.exe"
    huella, van = hashlib.sha256(), 0
    try:
        with open(destino, "wb") as archivo:
            for parte in _pedir(nueva.archivo, permiso):
                archivo.write(parte)
                huella.update(parte)
                van += len(parte)
                avance(van // 1_000_000)
    except OSError as error:
        raise NoSePudo(f"No se pudo guardar el instalador: {error}") from None
    if huella.hexdigest() != nueva.sha256:
        destino.unlink(missing_ok=True)
        raise NoSePudo("La descarga llegó incompleta o distinta de la publicada, y se borró. Repita la búsqueda.")
    return destino


def abrir_instalador(archivo: Path) -> None:
    """Se llama con el sistema ya cerrado."""
    subprocess.Popen([str(archivo)], close_fds=True)


def _numeros(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("."))


class _SinSeguir(HTTPRedirectHandler):
    """El permiso no debe viajar a otra dirección."""

    def redirect_request(self, *_):
        return None


def _pedir(archivo: str, permiso: str):
    pedido = Request(LUGAR.format(archivo), headers=({"Authorization": f"Bearer {permiso}"} if permiso else {}) | {
        "Accept": "application/vnd.github.raw+json", "User-Agent": "Gestion-DMM"})
    try:
        with build_opener(_SinSeguir).open(pedido, timeout=ESPERA) as respuesta:
            while parte := respuesta.read(1 << 18):
                yield parte
    except HTTPError as error:
        if error.code == 401:
            raise PermisoNoValido("GitHub no aceptó el permiso. Es posible que haya vencido o que se copiara incompleto.") from None
        if error.code in (403, 404):
            if not permiso:
                raise PermisoNoValido("El repositorio es privado.") from None
            raise PermisoNoValido("Con ese permiso no se ve el repositorio, o todavía no hay ninguna versión publicada.") from None
        raise NoSePudo(f"GitHub respondió con un error ({error.code}). Intente más tarde.") from None
    except (URLError, OSError):  # incluye la espera agotada
        raise NoSePudo("No hay conexión con GitHub. Compruebe el internet de este equipo.") from None


# --- El permiso de este equipo ---


def _archivo_del_permiso() -> Path:
    datos = rutas.carpeta_de_datos()
    return datos.with_name(f"{datos.name}.permiso")


def leer_permiso() -> str:
    """Vacío si no se ha escrito o si se escribió con otra cuenta de Windows."""
    archivo = _archivo_del_permiso()
    try:
        return _windows("CryptUnprotectData", base64.b64decode(archivo.read_bytes())).decode() if archivo.exists() else ""
    except (OSError, ValueError):
        return ""


def guardar_permiso(permiso: str) -> None:
    _archivo_del_permiso().write_bytes(base64.b64encode(_windows("CryptProtectData", permiso.encode())))


def olvidar_permiso() -> None:
    _archivo_del_permiso().unlink(missing_ok=True)


class _Bloque(ctypes.Structure):
    _fields_ = [("largo", ctypes.c_uint32), ("datos", ctypes.POINTER(ctypes.c_char))]


def _windows(funcion: str, contenido: bytes) -> bytes:
    """Cifra o descifra con la cuenta de Windows de quien usa el equipo."""
    if sys.platform != "win32":
        raise OSError("Solo se puede guardar en Windows.")
    entra = _Bloque(len(contenido), ctypes.cast(ctypes.create_string_buffer(contenido, len(contenido)), ctypes.POINTER(ctypes.c_char)))
    sale = _Bloque()
    if not getattr(ctypes.WinDLL("crypt32"), funcion)(ctypes.byref(entra), None, None, None, None, 1, ctypes.byref(sale)):
        raise OSError("Windows no pudo leer ni guardar el permiso.")
    try:
        return ctypes.string_at(sale.datos, sale.largo)
    finally:
        liberar = ctypes.WinDLL("kernel32").LocalFree
        liberar.argtypes = [ctypes.c_void_p]
        liberar(ctypes.cast(sale.datos, ctypes.c_void_p))

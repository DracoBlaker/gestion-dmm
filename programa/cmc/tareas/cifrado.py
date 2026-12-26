"""Cifra un archivo con contraseña, para que nadie más pueda leer un respaldo perdido.

La contraseña se convierte en una llave con scrypt. El contenido se cifra por
bloques con AES-256-GCM, que también descubre si algo se dañó o se recortó.
"""

import hashlib
import os
import struct
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MARCA = b"CMC-RESPALDO-1\n"
BLOQUE = 1024 * 1024
_SELLO = 16  # lo que AES-GCM agrega a cada bloque


class ClaveIncorrecta(Exception):
    """La contraseña no es la del archivo, o el archivo está dañado."""


def esta_cifrado(archivo: Path) -> bool:
    with open(archivo, "rb") as abierto:
        return abierto.read(len(MARCA)) == MARCA


def cifrar(origen: Path, destino: Path, clave: str) -> None:
    sal, serie = os.urandom(16), os.urandom(7)
    llave = _llave(clave, sal)
    with open(origen, "rb") as entra, open(destino, "wb") as sale:
        sale.write(MARCA + sal + serie)
        bloque, numero = entra.read(BLOQUE), 0
        while True:
            siguiente = entra.read(BLOQUE)
            sale.write(llave.encrypt(_nonce(serie, numero, not siguiente), bloque, MARCA))
            if not siguiente:
                return
            bloque, numero = siguiente, numero + 1


def descifrar(origen: Path, destino: Path, clave: str) -> None:
    with open(origen, "rb") as entra, open(destino, "wb") as sale:
        if entra.read(len(MARCA)) != MARCA:
            raise ClaveIncorrecta("El archivo no es un respaldo cifrado.")
        sal, serie = entra.read(16), entra.read(7)
        llave = _llave(clave, sal)
        bloque, numero = entra.read(BLOQUE + _SELLO), 0
        while True:
            siguiente = entra.read(BLOQUE + _SELLO)
            try:
                sale.write(llave.decrypt(_nonce(serie, numero, not siguiente), bloque, MARCA))
            except InvalidTag:
                raise ClaveIncorrecta("La contraseña no es correcta o el archivo está dañado.") from None
            if not siguiente:
                return
            bloque, numero = siguiente, numero + 1


def _llave(clave: str, sal: bytes) -> AESGCM:
    return AESGCM(hashlib.scrypt(clave.encode(), salt=sal, n=2**15, r=8, p=1, maxmem=2**26, dklen=32))


def _nonce(serie: bytes, numero: int, es_ultimo: bool) -> bytes:
    """Distinto en cada bloque. Marcar el último permite notar si falta el final."""
    return serie + struct.pack(">IB", numero, es_ultimo)

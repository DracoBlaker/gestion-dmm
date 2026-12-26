"""Evita que el programa se abra dos veces sobre los mismos datos.

El candado lo lleva el propio sistema operativo. Si el programa se cierra de
golpe o se va la luz, se suelta solo y no hay que borrar nada a mano.
"""

import ctypes
import sys
from pathlib import Path


class Candado:
    def __init__(self, archivo: Path):
        self._archivo = archivo
        self._abierto = None

    def tomar(self) -> bool:
        """Devuelve False si otra ventana del programa ya lo tiene."""
        abierto = open(self._archivo, "a+b")
        try:
            if sys.platform == "win32":
                import msvcrt

                abierto.seek(0)
                msvcrt.locking(abierto.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(abierto, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            abierto.close()
            return False
        self._abierto = abierto  # mientras siga abierto, el candado dura
        return True

    def soltar(self) -> None:
        if self._abierto:
            self._abierto.close()
            self._abierto = None


def avisar_al_instalador():
    """Deja una señal con nombre en Windows mientras el programa está abierto.

    El instalador la busca y, si existe, pide cerrar el programa antes de
    actualizarlo. Hay que guardar lo que devuelve: al cerrarse, la señal se borra.
    """
    if sys.platform != "win32":
        return None
    crear = ctypes.WinDLL("kernel32").CreateMutexW
    crear.restype = ctypes.c_void_p
    crear.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    return crear(None, 0, "SistemaCMC-abierto")

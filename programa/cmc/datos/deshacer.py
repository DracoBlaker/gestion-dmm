"""Ctrl+Z y Ctrl+Y: deshace y rehace lo último que se guardó en la base, sea de la pantalla que sea.

La propia base anota, por cada registro que cambia, la orden que lo regresa a como estaba (disparadores temporales de
SQLite). Así una herramienta nueva se puede deshacer sin escribir nada más. Solo dura mientras el sistema está abierto.

No se vigilan las preferencias, los borradores ni lo que además movió o creó archivos: eso no se resuelve solo con la base.
"""

import sqlite3
from dataclasses import dataclass

SIN_VIGILAR = {"configuracion", "programa_visible", "borrador_informe", "imagen_informe", "archivo", "documento_emitido", "pdf_creado",
               "documento_trabajo", "documento_trabajo_persona", "documento_enlace", "documento_historia"}
MAXIMO = 50   # acciones que se recuerdan


@dataclass
class Accion:
    ordenes: list[str]
    nombre: str = "último cambio"


class Deshacer:
    """Dos pilas de acciones: las que se pueden deshacer y las que se deshicieron."""

    def __init__(self, base):
        self._base = base
        self._hechas: list[Accion] = []
        self._deshechas: list[Accion] = []
        self._abierta = False      # lo que se guarde ahora es parte de la última acción
        self._trabajando = False
        base.ejecutar("CREATE TEMP TABLE por_deshacer (n INTEGER PRIMARY KEY, orden TEXT NOT NULL)")
        for f in base.filas("SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"):
            if f["name"] not in SIN_VIGILAR:
                self._vigilar(f["name"])

    def _vigilar(self, tabla: str) -> None:
        columnas = [c["name"] for c in self._base.filas(f"PRAGMA table_info({tabla})")]
        antes = " || ', ' || ".join(f"'{c} = ' || quote(old.{c})" for c in columnas)
        valores = " || ', ' || ".join(f"quote(old.{c})" for c in columnas)
        for cuando, orden in (
                ("AFTER INSERT", f"'DELETE FROM {tabla} WHERE rowid = ' || new.rowid"),
                ("AFTER UPDATE", f"'UPDATE {tabla} SET ' || {antes} || ' WHERE rowid = ' || old.rowid"),
                ("BEFORE DELETE", f"'INSERT INTO {tabla} (rowid, {', '.join(columnas)}) VALUES (' || old.rowid || ', ' || {valores} || ')'")):
            self._base.ejecutar(f"CREATE TEMP TRIGGER vigila_{tabla}_{cuando.split()[1].lower()} {cuando} ON main.{tabla} "
                                f"BEGIN INSERT INTO por_deshacer (orden) VALUES ({orden}); END")

    # --- Reunir lo guardado en acciones ---

    def recoger(self) -> None:
        """Lo que se guardó desde la última vez pasa a ser una acción, o parte de la que sigue abierta."""
        if self._trabajando or not (ordenes := self._sacar()):
            return
        if self._abierta and self._hechas:
            self._hechas[-1].ordenes += ordenes
        else:
            self._hechas = [*self._hechas, Accion(ordenes)][-MAXIMO:]
        self._abierta = True
        self._deshechas = []

    def _sacar(self) -> list[str]:
        ordenes = [f["orden"] for f in self._base.filas("SELECT orden FROM por_deshacer ORDER BY n")]
        if ordenes:
            self._base.ejecutar("DELETE FROM por_deshacer")
        return ordenes

    def cerrar(self) -> None:
        """Terminó lo que la persona pidió: lo que se guarde después es otra acción."""
        self.recoger()
        self._abierta = False

    def nombrar(self, nombre: str) -> None:
        """El nombre con que se ofrece deshacerla: el mismo aviso que dio al terminar."""
        self.recoger()
        if self._abierta and self._hechas:
            self._hechas[-1].nombre = nombre

    # --- Usarlas ---

    @property
    def siguiente(self) -> str:
        return self._hechas[-1].nombre if self._hechas else ""

    @property
    def por_rehacer(self) -> str:
        return self._deshechas[-1].nombre if self._deshechas else ""

    def deshacer(self) -> str:
        """Da el nombre de lo que se deshizo. Vacío si no había nada."""
        self.cerrar()
        return self._pasar(self._hechas, self._deshechas)

    def rehacer(self) -> str:
        self.cerrar()
        return self._pasar(self._deshechas, self._hechas)

    def _pasar(self, de: list[Accion], a: list[Accion]) -> str:
        if not de:
            return ""
        accion = de.pop()
        self._trabajando = True
        try:
            with self._base.transaccion():
                self._base.ejecutar("PRAGMA defer_foreign_keys = ON")  # las relaciones se revisan al terminar, no en cada orden
                for orden in reversed(accion.ordenes):
                    self._base.ejecutar(orden)
            a.append(Accion(self._sacar(), accion.nombre))  # la base anotó también cómo regresar
        except sqlite3.Error:  # algo que no se vigila, por ejemplo un documento ya creado, todavía lo usa
            de.clear()
            raise NoSePuede("Otra información guardada después depende de ese cambio.") from None
        finally:
            self._trabajando = False
        return accion.nombre


class NoSePuede(Exception):
    """Lo que se quería deshacer ya no se puede; los datos quedaron como estaban."""

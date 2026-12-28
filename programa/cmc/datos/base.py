"""Conexión con la base de datos.

La base es un solo archivo (cmc.db). SQLite viene dentro de Python, así que no
hay que instalar ningún servidor ni programa aparte.
"""

import copy
import re
import shutil
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

CARPETA_ESQUEMA = Path(__file__).parent / "esquema"


def ultima_version_de_esquema() -> int:
    """La que conoce este programa."""
    return max(int(a.name[:3]) for a in CARPETA_ESQUEMA.glob("[0-9][0-9][0-9]_*.sql"))


class ErrorDeBase(Exception):
    """Problema con la base, explicado con palabras para la persona."""


def ahora() -> str:
    """Fecha y hora con zona, para poder comparar equipos en el futuro."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def nuevo_id() -> str:
    return str(uuid.uuid4())


class BaseDeDatos:
    def __init__(self, archivo: Path):
        self.archivo = Path(archivo)
        # isolation_level=None: las transacciones se abren solo con «transaccion()».
        self._conexion = sqlite3.connect(self.archivo, isolation_level=None)
        self._conexion.row_factory = sqlite3.Row
        self._conexion.execute("PRAGMA foreign_keys = ON")
        self._conexion.execute("PRAGMA synchronous = FULL")  # aguanta un corte de luz
        # Con quién y en qué programa se trabaja ahora. Las consultas los usan.
        self._sesion: dict = {"responsable": None, "deshacer": None, "al guardar": None}
        self.programa_id: str | None = None
        self.informe_id: str | None = None   # vacío: el informe en que va ese programa

    @property
    def responsable_id(self) -> str | None:
        return self._sesion["responsable"]

    @responsable_id.setter
    def responsable_id(self, cual: str | None) -> None:
        self._sesion["responsable"] = cual

    @property
    def acciones(self):
        """Lo que se puede deshacer y rehacer (ver «deshacer.py»). None si no se está usando desde la ventana."""
        return self._sesion["deshacer"]

    def recordar_acciones(self, al_guardar) -> None:
        """Desde ahora lo que se guarde se puede deshacer. «al_guardar» se llama cada vez que se guarda algo."""
        from cmc.datos.deshacer import Deshacer

        if self.acciones is None:
            self._sesion["deshacer"] = Deshacer(self)
        self._sesion["al guardar"] = al_guardar

    def otra_vista(self) -> "BaseDeDatos":
        """La misma conexión y la misma persona, pero con su propio proyecto. La usa cada pantalla en paralelo."""
        return copy.copy(self)

    def cuantos_cambios(self) -> int:
        """Aumenta cada vez que se guarda algo. Sirve para saber si hay que volver a leer."""
        return self._conexion.total_changes

    def cerrar(self) -> None:
        self._conexion.close()

    @contextmanager
    def transaccion(self):
        """Todo lo que ocurra dentro se guarda completo o no se guarda nada. Una dentro de otra es parte de la de afuera."""
        if self._conexion.in_transaction:
            yield
            return
        self._conexion.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._conexion.execute("ROLLBACK")
            raise
        self._conexion.execute("COMMIT")
        if self.acciones is not None:
            self.acciones.recoger()
            self._sesion["al guardar"]()

    def ejecutar(self, sql: str, valores=()) -> None:
        self._conexion.execute(sql, valores)

    def filas(self, sql: str, valores=()) -> list[sqlite3.Row]:
        return self._conexion.execute(sql, valores).fetchall()

    def fila(self, sql: str, valores=()) -> sqlite3.Row | None:
        return self._conexion.execute(sql, valores).fetchone()

    def insertar(self, tabla: str, /, **datos) -> str:
        """Agrega un registro con su identificador y sus fechas de control."""
        momento = ahora()
        datos = {"id": nuevo_id(), "creado_en": momento, "modificado_en": momento, **datos}
        columnas = ", ".join(datos)
        marcas = ", ".join("?" * len(datos))
        self.ejecutar(f"INSERT INTO {tabla} ({columnas}) VALUES ({marcas})", tuple(datos.values()))
        return datos["id"]

    def modificar(self, tabla: str, registro_id: str, nuevos: dict, *, accion: str, lote: str,
                  persona_id: str | None = None, motivo: str | None = None) -> bool:
        """Cambia un registro y deja en el historial cada valor anterior.

        Solo toca lo que de verdad cambió. Devuelve False si no había nada distinto.
        """
        actual = self.fila(f"SELECT * FROM {tabla} WHERE id = ?", (registro_id,))
        distintos = {campo: valor for campo, valor in nuevos.items() if actual[campo] != valor}
        if not distintos:
            return False
        for campo, valor in distintos.items():
            self.anotar_cambio(tabla, registro_id, campo, actual[campo], valor,
                               accion=accion, lote=lote, persona_id=persona_id, motivo=motivo)
        partes = ", ".join(f"{campo} = ?" for campo in distintos)
        self.ejecutar(f"UPDATE {tabla} SET {partes}, version = version + 1, modificado_en = ? WHERE id = ?",
                      (*distintos.values(), ahora(), registro_id))
        return True

    def deshacer_lote(self, lote: str) -> bool:
        """Regresa cada dato a como estaba antes de esos cambios. False, sin tocar nada, si alguno cambió después."""
        cambios = self.filas("SELECT * FROM cambio WHERE lote = ? AND campo IS NOT NULL", (lote,))
        with self.transaccion():
            for c in cambios:
                actual = self.fila(f"SELECT * FROM {c['tabla']} WHERE id = ?", (c["registro_id"],))
                if actual is None or actual[c["campo"]] != c["nuevo"]:
                    return False
            otro = nuevo_id()
            for c in cambios:
                self.modificar(c["tabla"], c["registro_id"], {c["campo"]: c["anterior"]}, accion="reponer", lote=otro, persona_id=c["persona_id"])
        return bool(cambios)

    def anotar_cambio(self, tabla, registro_id, campo, anterior, nuevo, *, accion, lote,
                      persona_id=None, motivo=None) -> None:
        self.ejecutar(
            "INSERT INTO cambio VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nuevo_id(), lote, ahora(), accion, tabla, registro_id, persona_id, campo,
             anterior, nuevo, motivo, self.responsable_id, self.instalacion()),
        )

    def instalacion(self) -> str:
        """Código de este equipo. Servirá para sincronizar varios en el futuro."""
        fila = self.fila("SELECT valor FROM configuracion WHERE clave = 'instalacion'")
        if fila:
            return fila["valor"]
        codigo = nuevo_id()
        self.ejecutar("INSERT INTO configuracion VALUES ('instalacion', ?)", (codigo,))
        return codigo

    # --- Versiones del esquema -------------------------------------------------

    def version_de_esquema(self) -> int:
        return self.fila("PRAGMA user_version")[0]

    def actualizar_esquema(self, carpeta: Path = CARPETA_ESQUEMA) -> None:
        """Aplica en orden los archivos de esquema que falten (001, 002…).

        Antes de cambiar una base que ya tiene datos, guarda una copia al lado.
        """
        pasos = sorted((int(a.name[:3]), a) for a in carpeta.glob("[0-9][0-9][0-9]_*.sql"))
        actual = self.version_de_esquema()
        if pasos and actual > pasos[-1][0]:
            raise ErrorDeBase(
                "La base fue creada con una versión más nueva del sistema.\n"
                "Instale la versión más reciente para abrirla."
            )
        faltan = [paso for paso in pasos if paso[0] > actual]
        if faltan and actual > 0:
            self.copiar_a(self.archivo.with_name(f"cmc antes de esquema {faltan[-1][0]:03d}.db"))
        for numero, archivo in faltan:
            with self.transaccion():
                for orden in _separar_ordenes(archivo.read_text(encoding="utf-8")):
                    self.ejecutar(orden)
                self.ejecutar(f"PRAGMA user_version = {numero}")

    def copiar_a(self, destino: Path) -> None:
        """Copia segura con la función propia de SQLite, aunque la base esté en uso."""
        provisional = destino.with_suffix(".parcial")
        provisional.unlink(missing_ok=True)
        copia = sqlite3.connect(provisional)
        try:
            self._conexion.backup(copia)
        finally:
            copia.close()
        shutil.move(provisional, destino)

    def esta_sana(self) -> bool:
        """Comprueba que el archivo no esté dañado y que las relaciones existan."""
        integra = self.fila("PRAGMA integrity_check")[0] == "ok"
        return integra and not self.filas("PRAGMA foreign_key_check")


def _separar_ordenes(texto: str) -> list[str]:
    """Divide un archivo .sql en órdenes, quitando los comentarios."""
    sin_comentarios = re.sub(r"--[^\n]*", "", texto)
    return [orden.strip() for orden in sin_comentarios.split(";") if orden.strip()]

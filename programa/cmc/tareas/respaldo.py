"""Respaldar y restaurar la base junto con todos sus archivos.

Un respaldo es un .zip con la base, la lista de archivos con sus huellas y los
totales para comparar. Hay dos clases:

  automático  se hace al cerrar el programa, en este mismo equipo. Las fotos y los
              documentos se guardan una sola vez en «archivos», aunque haya muchos
              respaldos, para no llenar el disco. Cada respaldo es un archivo nuevo.
  externo     un solo archivo para una memoria USB o un disco. Con contraseña va cifrado;
              la contraseña es opcional.

Todo respaldo se vuelve a abrir y se comprueba antes de darlo por bueno.
"""

import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cmc import VERSION, rutas
from cmc.datos.archivos import huella_de
from cmc.datos.base import BaseDeDatos, ultima_version_de_esquema
from cmc.datos.consultas import guardar_configuracion, leer_configuracion
from cmc.tareas import cifrado

EXTENSION = ".cmcrespaldo"
CARPETAS = ("documentos", "archivos", "plantillas")  # lo que acompaña a la base
DIAS_COMPLETOS = 30  # en este tiempo no se quita ninguno
TOTALES = {"personas": "persona", "inscripciones": "inscripcion", "grupos": "grupo", "actividades": "actividad",
           "documentos creados": "documento_emitido", "cambios en el historial": "cambio"}


# Cómo se nombra en el historial el que se guarda en cada lugar.
CLASES = {"usb": "Fuera de este equipo", "carpeta": "En otra carpeta", "nube": "En la nube personal", "": "Copia automática"}


class ErrorDeRespaldo(Exception):
    """El respaldo no se pudo hacer o no se puede usar, explicado para la persona."""


@dataclass(frozen=True)
class Contenido:
    fecha: datetime
    version: str
    totales: dict[str, int]


# --- Hacer respaldos -------------------------------------------------------------------


def respaldar_automatico(base: BaseDeDatos, momento: datetime | None = None, a_mano: bool = False, programado: bool = False) -> Path:
    momento = momento or datetime.now()
    carpeta = rutas.carpeta_de_respaldos()
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"{momento:%Y-%m-%d %H.%M.%S}{EXTENSION}"
    _escribir(base, destino, momento, almacen=carpeta / "archivos")
    _anotar(destino, momento, "Hecho a mano" if a_mano else "Programado" if programado else "Al cerrar el sistema")
    _quitar_los_que_sobran(carpeta)
    return destino


def respaldar_externo(base: BaseDeDatos, destino: Path, clave: str = "", lugar: str = "usb") -> None:
    """Un solo archivo con todo adentro. Con «clave» queda cifrado.

    «lugar» es «usb», «carpeta» o «nube», para saber cuándo toca el siguiente; vacío, si es una copia automática.
    """
    momento = datetime.now()
    try:
        with tempfile.TemporaryDirectory(dir=rutas.carpeta_de_datos().parent) as temporal:
            abierto, cerrado = Path(temporal) / "abierto.zip", destino.with_name(destino.name + ".parcial")
            _escribir(base, abierto, momento)
            try:
                if clave:
                    cifrado.cifrar(abierto, cerrado, clave)
                else:
                    shutil.copyfile(abierto, cerrado)
                # Se lee de la memoria USB lo recién escrito: es la única prueba que vale.
                revisar(cerrado, clave)
                cerrado.replace(destino)
            finally:
                cerrado.unlink(missing_ok=True)
    except OSError as error:
        raise ErrorDeRespaldo(f"No se pudo guardar el respaldo. Compruebe que la memoria siga conectada y tenga espacio libre.\n\n{error}") from error
    _anotar(destino, momento, CLASES[lugar] + (", con contraseña" if clave else ""))
    if lugar:
        guardar_configuracion(base, _clave_de(lugar), f"{momento:%Y-%m-%dT%H:%M:%S}")


def _clave_de(lugar: str) -> str:
    return "ultimo_respaldo_externo" if lugar == "usb" else f"ultimo_respaldo_externo {lugar}"


def dias_sin_respaldo_externo(base: BaseDeDatos, hoy: datetime, lugar: str = "usb") -> int | None:
    """Días desde el último respaldo hecho a mano en ese lugar. None si nunca se hizo uno."""
    ultimo = leer_configuracion(base, _clave_de(lugar))
    return (hoy - datetime.fromisoformat(ultimo)).days if ultimo else None


def _escribir(base: BaseDeDatos, destino: Path, momento: datetime, almacen: Path | None = None) -> None:
    """Con «almacen», los archivos se guardan ahí; sin él, van dentro del .zip."""
    datos = rutas.carpeta_de_datos()
    provisional = destino.with_name(destino.name + ".parcial")
    with tempfile.TemporaryDirectory(dir=datos.parent) as temporal:
        copia = Path(temporal) / "cmc.db"
        base.copiar_a(copia)
        lista = []
        with zipfile.ZipFile(provisional, "w", zipfile.ZIP_DEFLATED) as zip_:
            zip_.write(copia, "cmc.db")
            puestos = set()
            for archivo in _archivos_de(datos):
                # Las fotos ya llevan su huella por nombre; así no hay que leerlas todas cada día.
                es_foto = re.fullmatch(r"[0-9a-f]{64}", archivo.stem) and almacen is not None
                huella = archivo.stem if es_foto else huella_de(archivo)
                lista.append({"ruta": archivo.relative_to(datos).as_posix(), "huella": huella})
                if huella in puestos:
                    continue
                puestos.add(huella)
                if almacen is None:
                    zip_.write(archivo, f"archivos/{huella}")
                else:
                    _guardar_una_vez(archivo, almacen / huella)
            zip_.writestr("respaldo.json", json.dumps({
                "formato": 1, "completo": almacen is None, "fecha": f"{momento:%Y-%m-%dT%H:%M:%S}", "version": VERSION,
                "huella_base": huella_de(copia), "totales": totales(base), "archivos": lista,
            }, ensure_ascii=False, indent=1))
    if almacen is not None:
        _comprobar(provisional, almacen, a_fondo=False)
    provisional.replace(destino)


def _archivos_de(datos: Path) -> list[Path]:
    # «~$» son los que Word y Excel crean mientras un documento está abierto.
    return sorted(a for carpeta in CARPETAS for a in (datos / carpeta).rglob("*")
                  if a.is_file() and not a.name.startswith("~$") and a.suffix != ".parcial")


def _guardar_una_vez(archivo: Path, destino: Path) -> None:
    if destino.exists() and destino.stat().st_size == archivo.stat().st_size:
        return
    destino.parent.mkdir(parents=True, exist_ok=True)
    provisional = destino.with_name(destino.name + ".parcial")
    shutil.copyfile(archivo, provisional)
    provisional.replace(destino)


def totales(base: BaseDeDatos) -> dict[str, int]:
    return {nombre: base.fila(f"SELECT COUNT(*) FROM {tabla}")[0] for nombre, tabla in TOTALES.items()}


# --- Historial ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Anotado:
    """Un respaldo que se hizo, aunque su archivo ya no esté."""

    fecha: datetime
    clase: str
    archivo: Path
    tamano: int

    @property
    def esta(self) -> bool:
        return self.archivo.is_file()

    @property
    def es_externo(self) -> bool:
        return self.clase.split(",")[0] in ("Fuera de este equipo", *CLASES.values())


def _archivo_del_historial() -> Path:
    """Está junto a los respaldos y no en la base: así no cambia al restaurar uno anterior."""
    return rutas.carpeta_de_respaldos() / "historial.jsonl"


def _anotar(archivo: Path, momento: datetime, clase: str) -> None:
    registro = _archivo_del_historial()
    try:
        registro.parent.mkdir(parents=True, exist_ok=True)
        with open(registro, "a", encoding="utf-8") as abierto:
            abierto.write(json.dumps({"fecha": f"{momento:%Y-%m-%dT%H:%M:%S}", "clase": clase, "archivo": str(archivo),
                                      "tamano": archivo.stat().st_size}, ensure_ascii=False) + "\n")
    except OSError:  # el respaldo ya está hecho y comprobado; que falte su renglón no debe decir lo contrario
        pass


def historial() -> list[Anotado]:
    """Todos los respaldos, del más nuevo al más antiguo. Incluye los que se hicieron antes de llevar este registro."""
    anotados = []
    if _archivo_del_historial().is_file():
        for renglon in _archivo_del_historial().read_text(encoding="utf-8").splitlines():
            try:
                a = json.loads(renglon)
                anotados.append(Anotado(datetime.fromisoformat(a["fecha"]), a["clase"], Path(a["archivo"]), a["tamano"]))
            except (ValueError, KeyError, TypeError):  # un renglón a medias, por un corte de luz
                continue
    conocidos = {a.archivo.name for a in anotados if not a.es_externo}
    anotados += [Anotado(_fecha_de(r), "En este equipo", r, r.stat().st_size) for r in automaticos() if r.name not in conocidos]
    return sorted(anotados, key=lambda a: a.fecha, reverse=True)


def nombre_externo(momento: datetime) -> str:
    """Con la hora, para que dos respaldos del mismo día sean dos archivos."""
    return f"Respaldo DMM {momento:%Y-%m-%d %H.%M}{EXTENSION}"


# --- Cuáles se conservan -----------------------------------------------------------------


def automaticos() -> list[Path]:
    """Del más nuevo al más antiguo."""
    carpeta = rutas.carpeta_de_respaldos()
    return sorted((a for a in carpeta.glob(f"*{EXTENSION}") if _fecha_de(a)), reverse=True)


def _fecha_de(archivo: Path) -> datetime | None:
    try:
        return datetime.strptime(archivo.stem, "%Y-%m-%d %H.%M.%S")
    except ValueError:
        return None


def que_conservar(fechas: list[datetime]) -> set[datetime]:
    """Todos los de los últimos 30 días y, de los anteriores, el último de cada uno de 12 semanas y 24 meses."""
    ultimo = max(fechas, default=datetime.min)
    conservar = {f for f in fechas if (ultimo - f).days < DIAS_COMPLETOS}
    for cuantos, periodo in ((12, "%G-%V"), (24, "%Y-%m")):
        vistos = {}
        for fecha in sorted(fechas, reverse=True):
            vistos.setdefault(fecha.strftime(periodo), fecha)
        conservar.update(list(vistos.values())[:cuantos])
    return conservar


def _quitar_los_que_sobran(carpeta: Path) -> None:
    existentes = {_fecha_de(a): a for a in automaticos()}
    conservar = que_conservar(list(existentes))
    for fecha, archivo in existentes.items():
        if fecha not in conservar:
            archivo.unlink()
    # Un archivo se quita del almacén solo si ningún respaldo lo menciona. Si algún
    # respaldo no se puede leer, no se quita nada.
    try:
        usados = {a["huella"] for r in automaticos() for a in _leer_lista(r)["archivos"]}
    except ErrorDeRespaldo:
        return
    for guardado in (carpeta / "archivos").glob("*"):
        if re.fullmatch(r"[0-9a-f]{64}", guardado.name) and guardado.name not in usados:
            guardado.unlink()


# --- Revisar y restaurar -------------------------------------------------------------------


def revisar(archivo: Path, clave: str = "") -> Contenido:
    """Abre el respaldo, comprueba cada pieza y devuelve sus totales."""
    with _abierto(archivo, clave) as (zip_, almacen):
        return _comprobar(zip_, almacen)


def preparar_restauracion(archivo: Path, clave: str = "") -> Contenido:
    """Deja lo restaurado en una carpeta nueva. Los datos actuales aún no cambian."""
    nueva = carpeta_preparada()
    if nueva.exists():
        shutil.rmtree(nueva)
    with _abierto(archivo, clave) as (origen, almacen):
        contenido = _comprobar(origen, almacen)
        nueva.mkdir(parents=True)
        with zipfile.ZipFile(origen) as zip_:
            zip_.extract("cmc.db", nueva)
            for a in _leer_lista(origen)["archivos"]:
                destino = nueva / a["ruta"]
                if not destino.resolve().is_relative_to(nueva.resolve()):
                    raise ErrorDeRespaldo("El respaldo contiene un archivo con una ubicación no válida y no se puede restaurar.")
                destino.parent.mkdir(parents=True, exist_ok=True)
                if almacen is None:
                    with zip_.open(f"archivos/{a['huella']}") as entra, open(destino, "wb") as sale:
                        shutil.copyfileobj(entra, sale)
                else:
                    shutil.copyfile(almacen / a["huella"], destino)
    return contenido


def aplicar_restauracion(momento: datetime | None = None) -> Path:
    """Pone la carpeta restaurada en uso y conserva la anterior con otro nombre.

    La base debe estar cerrada. Devuelve dónde quedaron los datos anteriores.
    """
    datos, nueva = rutas.carpeta_de_datos(), carpeta_preparada()
    anterior = datos.with_name(f"{datos.name} anteriores {momento or datetime.now():%Y-%m-%d %H.%M.%S}")
    datos.rename(anterior)
    try:
        nueva.rename(datos)
    except OSError:
        anterior.rename(datos)
        raise
    return anterior


def descartar_restauracion() -> None:
    shutil.rmtree(carpeta_preparada(), ignore_errors=True)


def carpeta_preparada() -> Path:
    datos = rutas.carpeta_de_datos()
    return datos.with_name(f"{datos.name} por restaurar")


class _abierto:
    """Entrega el .zip listo para leer. Si está cifrado, lo descifra en una carpeta temporal."""

    def __init__(self, archivo: Path, clave: str):
        self._archivo, self._clave, self._temporal = Path(archivo), clave, None

    def __enter__(self) -> tuple[Path, Path | None]:
        try:
            cifrada = cifrado.esta_cifrado(self._archivo)
        except OSError as error:
            raise ErrorDeRespaldo("No se pudo abrir el archivo del respaldo.") from error
        if not cifrada:
            # Los que se hacen solos guardan las fotos aparte; el de la memoria USB las lleva dentro.
            completo = _leer_lista(self._archivo).get("completo", False)
            return self._archivo, None if completo else self._archivo.parent / "archivos"
        self._temporal = tempfile.TemporaryDirectory(dir=rutas.carpeta_de_datos().parent)
        abierto = Path(self._temporal.name) / "abierto.zip"
        try:
            cifrado.descifrar(self._archivo, abierto, self._clave)
        except cifrado.ClaveIncorrecta as error:
            self._temporal.cleanup()
            raise ErrorDeRespaldo(str(error)) from error
        return abierto, None

    def __exit__(self, *_):
        if self._temporal:
            self._temporal.cleanup()


def _leer_lista(origen: Path) -> dict:
    try:
        with zipfile.ZipFile(origen) as zip_:
            return json.loads(zip_.read("respaldo.json"))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile) as error:
        raise ErrorDeRespaldo("El archivo no es un respaldo de este sistema o está dañado.") from error


def _comprobar(origen: Path, almacen: Path | None, a_fondo: bool = True) -> Contenido:
    """Sin «a_fondo» solo se mira que las fotos y documentos estén, sin leerlos completos."""
    lista = _leer_lista(origen)
    with zipfile.ZipFile(origen) as zip_, tempfile.TemporaryDirectory(dir=rutas.carpeta_de_datos().parent) as temporal:
        try:
            if zip_.testzip():
                raise ErrorDeRespaldo("El respaldo está dañado y no se puede restaurar.")
            copia = Path(zip_.extract("cmc.db", temporal))
            for a in lista["archivos"]:
                if almacen is None:
                    with zip_.open(f"archivos/{a['huella']}") as abierto:
                        huella = hashlib.file_digest(abierto, "sha256").hexdigest()
                elif a_fondo:
                    huella = huella_de(almacen / a["huella"])
                else:
                    huella = a["huella"] if (almacen / a["huella"]).is_file() else ""
                if huella != a["huella"]:
                    raise ErrorDeRespaldo(f"En el respaldo está dañado el archivo {a['ruta']}.")
        except (KeyError, OSError, zipfile.BadZipFile) as error:
            raise ErrorDeRespaldo("Al respaldo le faltan archivos o está dañado.") from error
        if huella_de(copia) != lista["huella_base"]:
            raise ErrorDeRespaldo("La base del respaldo está dañada.")
        base = BaseDeDatos(copia)
        try:
            if base.version_de_esquema() > ultima_version_de_esquema():
                raise ErrorDeRespaldo("El respaldo se hizo con una versión más nueva del sistema. Instale esa versión antes de restaurarlo.")
            if not base.esta_sana() or totales(base) != lista["totales"]:
                raise ErrorDeRespaldo("La base del respaldo está dañada.")
        finally:
            base.cerrar()
    return Contenido(datetime.fromisoformat(lista["fecha"]), lista["version"], lista["totales"])

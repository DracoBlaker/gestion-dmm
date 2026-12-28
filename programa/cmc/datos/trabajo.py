"""Documentos: los archivos que se ponen en su carpeta, dentro de «Documentos», y para qué se usa cada uno.

El archivo se queda en su carpeta. El sistema mira qué hay en ella y recuerda cómo se clasificó cada uno, a qué está
enlazado y qué le ha pasado; si se mueve o se le cambia el nombre, lo reconoce por su contenido. Un mismo documento
puede servir a varias actividades, proyectos y grupos sin copiarse.
"""

import os
import shutil
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from cmc import rutas
from cmc.datos import etiquetas
from cmc.datos.archivos import huella_de
from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.reglas.calendario import MESES
from cmc.reglas.documentos import por_que_revisar, proponer_nombre, proponer_tipo
from cmc.reglas.personas import sin_tildes

PARA_VER = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}  # de estos se copian los nombres a la vista
MAXIMO = 5000
PROHIBIDOS = '<>:"|?*\\'
QUITADOS = ".quitados"      # carpeta donde esperan los que se quitaron, por si se recuperan
HECHOS = {
    "agregar": "Se agregó", "cambiar": "Cambió su contenido", "renombrar": "Cambió de nombre", "mover": "Cambió de carpeta", "clasificar": "Se clasificó",
    "enlazar": "Se enlazó con", "desenlazar": "Se quitó el enlace con", "quitar": "Se quitó", "recuperar": "Se recuperó", "falta": "Ya no estaba en la carpeta",
    "pedir eliminar": "Se pidió eliminarlo", "conservar": "Se canceló su eliminación",
}


@dataclass(frozen=True)
class Enlace:
    tabla: str           # programa, actividad, grupo o persona
    id: str
    nombre: str


@dataclass(frozen=True)
class Documento:
    ruta: str                    # desde la carpeta de trabajo
    cambio: datetime
    id: str = ""                 # vacío: el sistema todavía no lo ha leído
    tipo: str = ""
    nota: str = ""
    copiado: bool = False
    enlaces: tuple[Enlace, ...] = ()
    personas: int = 0
    huella: str = ""
    agregado: datetime | None = None
    etiquetas: tuple[str, ...] = ()
    copias: tuple[str, ...] = ()  # otros archivos con el mismo contenido
    adjunto_en: tuple[Enlace, ...] = ()   # actividades que ya lo tienen como foto o planilla
    por_eliminar: str = ""                # la fecha en que se pidió, si está en proceso de eliminación
    motivo_de_eliminar: str = ""

    def _de(self, tabla: str) -> tuple[Enlace, ...]:
        return tuple(e for e in self.enlaces if e.tabla == tabla)

    @property
    def nombre(self) -> str:
        return self.ruta.rsplit("/", 1)[-1]

    @property
    def carpeta(self) -> str:
        return self.ruta.rpartition("/")[0]

    @property
    def archivo(self) -> Path:
        return rutas.carpeta_de_trabajo() / self.ruta

    @property
    def programa_id(self) -> str | None:
        return next((e.id for e in self._de("programa")), None)

    @property
    def programa(self) -> str:
        return ", ".join(e.nombre for e in self._de("programa"))

    @property
    def actividades(self) -> tuple[Enlace, ...]:
        """Las enlazadas y las que lo tienen adjunto, sin repetir."""
        return tuple({e.id: e for e in (*self._de("actividad"), *self.adjunto_en)}.values())

    @property
    def enlace(self) -> str:
        """Dónde se usa, además de su proyecto."""
        return ", ".join([*(f"Grupo {e.nombre}" for e in self._de("grupo")), *(e.nombre for e in self.actividades), *(e.nombre for e in self._de("persona")),
                          *(f"Sesión del {e.nombre}" for e in self._de("sesion"))])


# --- Lo que hay en la carpeta ---


def _en_la_carpeta() -> dict[str, os.stat_result]:
    """Sin los ocultos ni los provisionales de Office."""
    raiz, hallados = rutas.carpeta_de_trabajo(), {}
    raiz.mkdir(parents=True, exist_ok=True)
    for lugar, carpetas, archivos in os.walk(raiz):
        carpetas[:] = sorted(c for c in carpetas if not c.startswith("."))
        for nombre in sorted(archivos):
            if nombre.startswith((".", "~$")) or nombre.lower() in ("desktop.ini", "thumbs.db"):
                continue
            archivo = Path(lugar) / nombre
            try:
                hallados[archivo.relative_to(raiz).as_posix()] = archivo.stat()
            except OSError:
                continue  # se borró en este instante
            if len(hallados) >= MAXIMO:
                return hallados
    return hallados


def carpetas() -> list[str]:
    raiz = rutas.carpeta_de_trabajo()
    raiz.mkdir(parents=True, exist_ok=True)
    return sorted((c.relative_to(raiz).as_posix() for c in raiz.rglob("*")
                   if c.is_dir() and not any(p.startswith(".") for p in c.relative_to(raiz).parts)), key=str.lower)


def todos(base: BaseDeDatos, segundos: float = 30) -> list[Documento]:
    """Los de la carpeta, primero los más recientes. «segundos» es lo más que se tarda en leer los que son nuevos."""
    archivos = _en_la_carpeta()
    registrar(base, archivos, segundos)
    enlaces, adjuntos, por_huella, puestas = _enlaces(base), _adjuntos(base), {}, etiquetas.puestas(base, "documento_trabajo")
    filas = {f["ruta"]: f for f in base.filas(
        """SELECT d.*, (SELECT COUNT(*) FROM documento_trabajo_persona x WHERE x.documento_id = d.id) AS personas
           FROM documento_trabajo d WHERE d.anulado_en IS NULL""")}
    for ruta, f in filas.items():
        por_huella.setdefault(f["huella"], []).append(ruta)
    lista = []
    for ruta, datos in archivos.items():
        f, cambio = filas.get(ruta), datetime.fromtimestamp(datos.st_mtime)
        lista.append(Documento(ruta, cambio) if f is None else Documento(
            ruta, cambio, f["id"], f["tipo"] or "", f["nota"] or "", bool(f["copiado"]), tuple(enlaces.get(f["id"], ())), f["personas"],
            f["huella"], datetime.fromisoformat(f["creado_en"]), puestas.get(f["id"], ()), tuple(r for r in por_huella[f["huella"]] if r != ruta),
            tuple(adjuntos.get(f["huella"], ())), f["eliminacion_en"] or "", f["eliminacion_motivo"] or ""))
    return sorted(lista, key=lambda d: d.cambio, reverse=True)


def _enlaces(base: BaseDeDatos) -> dict[str, list[Enlace]]:
    """Por documento. Lo anulado no aparece."""
    juntos: dict[str, list[Enlace]] = {}
    for tabla, nombre in (("programa", "nombre"), ("grupo", "codigo"), ("actividad", "titulo"), ("persona", "nombres || ' ' || x.apellidos"), ("sesion", "fecha")):
        for f in base.filas(f"""SELECT e.documento_id, x.id, x.{nombre} FROM documento_enlace e JOIN {tabla} x ON x.id = e.registro_id
                                WHERE e.tabla = ? AND x.anulado_en IS NULL ORDER BY e.creado_en, e.rowid""", (tabla,)):
            juntos.setdefault(f[0], []).append(Enlace(tabla, f[1], "/".join(reversed(f[2].split("-"))) if tabla == "sesion" else f[2]))
    return juntos


def _adjuntos(base: BaseDeDatos) -> dict[str, list[Enlace]]:
    """Por contenido: las actividades que tienen ese archivo como foto o como planilla."""
    juntos: dict[str, list[Enlace]] = {}
    for f in base.filas("""SELECT DISTINCT x.huella, a.id, a.titulo FROM actividad_archivo x JOIN actividad a ON a.id = x.actividad_id
                           WHERE x.anulado_en IS NULL AND a.anulado_en IS NULL ORDER BY a.rowid"""):
        juntos.setdefault(f[0], []).append(Enlace("actividad", f[1], f[2]))
    return juntos


def registrar(base: BaseDeDatos, archivos: dict | None = None, segundos: float = 30) -> int:
    """Pone al día lo que se sabe de la carpeta. Devuelve cuántos archivos quedaron por leer cuando se acabó el tiempo.

    Leer uno por primera vez toma un momento; los que ya se conocen y no cambiaron no se vuelven a leer.
    """
    archivos, limite = _en_la_carpeta() if archivos is None else archivos, time.monotonic() + segundos
    filas = {f["ruta"]: f for f in base.filas("SELECT id, ruta, huella, tamano, fecha_archivo FROM documento_trabajo WHERE anulado_en IS NULL")}
    perdidos: dict[str, list] = {}
    for f in filas.values():
        if f["ruta"] not in archivos:
            perdidos.setdefault(f["huella"], []).append(f)
    faltan = 0
    for ruta, datos in archivos.items():
        f, medidas = filas.get(ruta), (datos.st_size, datetime.fromtimestamp(datos.st_mtime).isoformat(timespec="seconds"))
        if f and (f["tamano"], f["fecha_archivo"]) == medidas:
            continue
        if time.monotonic() > limite:
            faltan += 1
            continue
        try:
            huella = huella_de(rutas.carpeta_de_trabajo() / ruta)
        except OSError:
            continue  # está abierto en otro programa: se lee la próxima vez
        if f:
            base.ejecutar("UPDATE documento_trabajo SET huella = ?, tamano = ?, fecha_archivo = ? WHERE id = ?", (huella, *medidas, f["id"]))
            if f["huella"] != huella:
                _contar(base, f["id"], "cambiar")
        elif perdidos.get(huella):
            _cambio_de_lugar(base, perdidos[huella].pop(0), ruta, medidas)
        elif antes := base.fila("""SELECT * FROM documento_trabajo WHERE huella = ? AND anulado_motivo = 'Ya no está en la carpeta'
                                   ORDER BY anulado_en DESC LIMIT 1""", (huella,)):
            base.ejecutar("""UPDATE documento_trabajo SET ruta = ?, tamano = ?, fecha_archivo = ?, anulado_en = NULL, anulado_motivo = NULL
                             WHERE id = ?""", (ruta, *medidas, antes["id"]))
            _contar(base, antes["id"], "recuperar", ruta)
        else:
            nuevo, momento = nuevo_id(), ahora()
            base.ejecutar("""INSERT INTO documento_trabajo (id, ruta, huella, tamano, fecha_archivo, creado_en, modificado_en)
                             VALUES (?, ?, ?, ?, ?, ?, ?)""", (nuevo, ruta, huella, *medidas, momento, momento))
            _contar(base, nuevo, "agregar", ruta)
    if not faltan and len(archivos) < MAXIMO:  # hasta leerlos todos no se sabe si uno que falta solo cambió de lugar
        for f in (f for grupo in perdidos.values() for f in grupo):
            base.ejecutar("UPDATE documento_trabajo SET anulado_en = ?, anulado_motivo = 'Ya no está en la carpeta' WHERE id = ?", (ahora(), f["id"]))
            _contar(base, f["id"], "falta", f["ruta"])
    return faltan


def _cambio_de_lugar(base: BaseDeDatos, f, ruta: str, medidas: tuple) -> None:
    base.ejecutar("UPDATE documento_trabajo SET ruta = ?, tamano = ?, fecha_archivo = ? WHERE id = ?", (ruta, *medidas, f["id"]))
    _contar_mudanza(base, f["id"], f["ruta"], ruta)


# --- Su historia ---


def _contar(base: BaseDeDatos, documento_id: str, que: str, detalle: str = "") -> None:
    base.ejecutar("INSERT INTO documento_historia (documento_id, momento, que, detalle, responsable_id) VALUES (?, ?, ?, ?, ?)",
                  (documento_id, ahora(), que, detalle or None, base.responsable_id))


def _contar_mudanza(base: BaseDeDatos, documento_id: str, antes: str, despues: str) -> None:
    (carpeta, _, nombre), (otra, _, otro) = antes.rpartition("/"), despues.rpartition("/")
    if nombre != otro:
        _contar(base, documento_id, "renombrar", f"antes «{nombre}»")
    if carpeta != otra:
        _contar(base, documento_id, "mover", f"de «{carpeta or 'la carpeta principal'}» a «{otra or 'la carpeta principal'}»")


def historia(base: BaseDeDatos, documento_id: str) -> list[tuple[str, str, str]]:
    """Momento, lo que pasó y quién lo hizo, de lo último a lo primero."""
    return [(f["momento"], f"{HECHOS[f['que']]}{': ' if f['detalle'] and f['que'] not in ('enlazar', 'desenlazar') else ' '}{f['detalle'] or ''}".strip(), f["nombre"] or "")
            for f in base.filas("""SELECT h.*, r.nombre FROM documento_historia h LEFT JOIN responsable r ON r.id = h.responsable_id
                                   WHERE h.documento_id = ? ORDER BY h.id DESC""", (documento_id,))]


# --- Clasificar y enlazar ---


def anotar(base: BaseDeDatos, d: Documento, **datos) -> str:
    """Guarda el tipo, la nota o si ya se copiaron sus nombres. Devuelve su identificador."""
    with base.transaccion():
        documento_id = d.id
        if not documento_id:
            registrar(base)
            documento_id = base.fila("SELECT id FROM documento_trabajo WHERE ruta = ? AND anulado_en IS NULL", (d.ruta,))["id"]
        actual = base.fila("SELECT * FROM documento_trabajo WHERE id = ?", (documento_id,))
        distintos = {c: v for c, v in datos.items() if actual[c] != v}
        if distintos:
            base.ejecutar(f"UPDATE documento_trabajo SET {', '.join(f'{c} = ?' for c in distintos)}, modificado_en = ? WHERE id = ?",
                          (*distintos.values(), ahora(), documento_id))
            if "tipo" in distintos:
                _contar(base, documento_id, "clasificar", distintos["tipo"] or "sin tipo")
        return documento_id


def enlazar(base: BaseDeDatos, documento_id: str, tabla: str, registro_id: str) -> None:
    if not base.fila("SELECT 1 FROM documento_enlace WHERE documento_id = ? AND tabla = ? AND registro_id = ?", (documento_id, tabla, registro_id)):
        base.ejecutar("INSERT INTO documento_enlace VALUES (?, ?, ?, ?)", (documento_id, tabla, registro_id, ahora()))
        _contar(base, documento_id, "enlazar", _nombre_de(base, tabla, registro_id))


def desenlazar(base: BaseDeDatos, documento_id: str, tabla: str, registro_id: str) -> None:
    base.ejecutar("DELETE FROM documento_enlace WHERE documento_id = ? AND tabla = ? AND registro_id = ?", (documento_id, tabla, registro_id))
    _contar(base, documento_id, "desenlazar", _nombre_de(base, tabla, registro_id))


def _nombre_de(base: BaseDeDatos, tabla: str, registro_id: str) -> str:
    campo, que = {"programa": ("nombre", "el proyecto"), "actividad": ("titulo", "la actividad"), "grupo": ("codigo", "el grupo"),
                  "persona": ("nombres || ' ' || apellidos", "la ficha de"), "sesion": ("fecha", "la sesión del")}[tabla]
    return f"{que} «{base.fila(f'SELECT {campo} FROM {tabla} WHERE id = ?', (registro_id,))[0]}»"


def poner_programa(base: BaseDeDatos, documento_id: str, programa_id: str | None) -> None:
    """Lo deja solo con ese proyecto, o con ninguno."""
    for f in base.filas("SELECT registro_id FROM documento_enlace WHERE documento_id = ? AND tabla = 'programa'", (documento_id,)):
        if f[0] != programa_id:
            desenlazar(base, documento_id, "programa", f[0])
    if programa_id:
        enlazar(base, documento_id, "programa", programa_id)


def de(base: BaseDeDatos, tabla: str, registro_id: str) -> list[Documento]:
    """Los documentos enlazados con una actividad, un proyecto o un grupo."""
    return [d for d in todos(base, 2) if any(e.tabla == tabla and e.id == registro_id for e in d.enlaces)]


def donde_se_usa(base: BaseDeDatos, d: Documento) -> list[str]:
    """Todo lo que depende de ese contenido, para decirlo antes de quitarlo."""
    usos = [{"programa": "Proyecto", "actividad": "Actividad", "grupo": "Grupo", "persona": "Ficha de", "sesion": "Sesión del"}[e.tabla] + f" «{e.nombre}»" for e in d.enlaces]
    usos += [f"Adjunto en la actividad «{e.nombre}»" for e in d.adjunto_en]
    usos += [f"Informe de {MESES[f['mes'] - 1]} de {f['anio']}, «{f['nombre']}»" for f in base.filas(
        """SELECT DISTINCT i.anio, i.mes, n.nombre FROM imagen_informe i JOIN informe n ON n.id = i.informe_id
           WHERE i.huella = ? ORDER BY i.anio, i.mes""", (d.huella,))]
    if d.personas:
        usos.append(f"Personas copiadas de este documento: {d.personas}")
    return usos


def nombre_propuesto(base: BaseDeDatos, d: Documento) -> str:
    """Con la fecha y el nombre de su actividad o, si no tiene, con la fecha en que cambió y su proyecto."""
    una = next(iter(d.actividades), None)
    fila = base.fila("SELECT MIN(fecha) FROM actividad_fecha WHERE actividad_id = ? AND anulado_en IS NULL", (una.id,)) if una else None
    dia = date.fromisoformat(fila[0]) if fila and fila[0] else d.cambio.date()
    return proponer_nombre(dia, d.tipo or proponer_tipo(d.nombre), una.nombre if una else d.programa or ("" if d.tipo else Path(d.nombre).stem), Path(d.nombre).suffix)


def personas_de(base: BaseDeDatos, documento_id: str) -> list[str]:
    """Si después se unió una ficha con otra, da la que quedó."""
    return [f[0] for f in base.filas(
        """WITH RECURSIVE sigue(id) AS (
               SELECT persona_id FROM documento_trabajo_persona WHERE documento_id = ?
               UNION SELECT p.unida_a FROM persona p JOIN sigue s ON p.id = s.id WHERE p.anulado_en IS NOT NULL AND p.unida_a IS NOT NULL)
           SELECT s.id FROM sigue s JOIN persona p ON p.id = s.id WHERE p.anulado_en IS NULL""", (documento_id,))]


def agregar_personas(base: BaseDeDatos, documento_id: str, ids) -> None:
    with base.transaccion():
        for persona_id in ids:
            base.ejecutar("INSERT OR IGNORE INTO documento_trabajo_persona VALUES (?, ?)", (documento_id, persona_id))


# --- Mover y agregar archivos ---


def carpeta_valida(escrita: str) -> str:
    """«Planillas / Marzo» y «Planillas/Marzo» son la misma. No puede salir de la carpeta de trabajo."""
    partes = [" ".join(p.split()).rstrip(".") for p in escrita.replace("\\", "/").split("/")]
    partes = [p for p in partes if p]
    if any(set(p) & set(PROHIBIDOS) or p.startswith(".") for p in partes):
        raise ValueError(f"El nombre de la carpeta no puede llevar {' '.join(PROHIBIDOS)}, ni comenzar con un punto.")
    return "/".join(partes)


def mover(base: BaseDeDatos, d: Documento, carpeta: str) -> str:
    """Lo pasa a otra carpeta de trabajo. Si ahí ya hay uno con ese nombre, no lo reemplaza. Devuelve dónde quedó."""
    return d.ruta if carpeta == d.carpeta else _llevar(base, d, rutas.carpeta_de_trabajo() / carpeta / d.nombre)


def renombrar(base: BaseDeDatos, d: Documento, nombre: str) -> str:
    """Conserva la extensión. Devuelve dónde quedó."""
    nombre, extension = " ".join(nombre.split()).rstrip("."), Path(d.nombre).suffix
    if nombre.lower().endswith(extension.lower()) and extension:
        nombre = nombre[:-len(extension)].rstrip()
    if not nombre or set(nombre) & set(PROHIBIDOS + "/") or nombre.startswith("."):
        raise ValueError(f"Escriba un nombre sin estos signos: {' '.join(PROHIBIDOS + '/')}")
    return d.ruta if nombre + extension == d.nombre else _llevar(base, d, d.archivo.with_name(nombre + extension))


def _llevar(base: BaseDeDatos, d: Documento, donde: Path) -> str:
    destino = _libre(donde)
    destino.parent.mkdir(parents=True, exist_ok=True)
    d.archivo.rename(destino)
    nueva = destino.relative_to(rutas.carpeta_de_trabajo()).as_posix()
    if d.id:
        base.ejecutar("UPDATE documento_trabajo SET ruta = ? WHERE id = ?", (nueva, d.id))
        _contar_mudanza(base, d.id, d.ruta, nueva)
    return nueva


def pedir_eliminacion(base: BaseDeDatos, d: Documento, motivo: str) -> str:
    """Lo deja marcado «En proceso de eliminación». El archivo no se toca. Devuelve su identificador."""
    documento_id = d.id or anotar(base, d)
    base.ejecutar("UPDATE documento_trabajo SET eliminacion_en = ?, eliminacion_motivo = ?, eliminacion_responsable_id = ?, modificado_en = ? WHERE id = ?",
                  (ahora(), motivo, base.responsable_id, ahora(), documento_id))
    _contar(base, documento_id, "pedir eliminar", motivo)
    return documento_id


def conservar(base: BaseDeDatos, documento_id: str) -> None:
    """Cancela la eliminación que se había pedido."""
    base.ejecutar("UPDATE documento_trabajo SET eliminacion_en = NULL, eliminacion_motivo = NULL, eliminacion_responsable_id = NULL, modificado_en = ? WHERE id = ?",
                  (ahora(), documento_id))
    _contar(base, documento_id, "conservar")


def quitar(base: BaseDeDatos, d: Documento) -> str:
    """Lo guarda aparte, con su clasificación, por si se recupera. Devuelve su identificador."""
    documento_id = d.id or anotar(base, d)
    destino = rutas.carpeta_de_trabajo() / QUITADOS / documento_id / d.nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    d.archivo.replace(destino)
    base.ejecutar("UPDATE documento_trabajo SET anulado_en = ?, anulado_motivo = 'Se quitó' WHERE id = ?", (ahora(), documento_id))
    _contar(base, documento_id, "quitar", d.ruta)
    return documento_id


def quitados(base: BaseDeDatos) -> list[tuple[str, str, str]]:
    """Identificador, dónde estaba y cuándo se quitó, de los que todavía se pueden recuperar."""
    return [(f["id"], f["ruta"], f["anulado_en"]) for f in base.filas(
        "SELECT id, ruta, anulado_en FROM documento_trabajo WHERE anulado_motivo = 'Se quitó' ORDER BY anulado_en DESC") if _apartado(f["id"])]


def _apartado(documento_id: str) -> Path | None:
    carpeta = rutas.carpeta_de_trabajo() / QUITADOS / documento_id
    return next(iter(carpeta.iterdir()), None) if carpeta.is_dir() else None


def recuperar(base: BaseDeDatos, documento_id: str) -> str:
    """Regresa a la carpeta donde estaba. Devuelve dónde quedó."""
    ruta, archivo = base.fila("SELECT ruta FROM documento_trabajo WHERE id = ?", (documento_id,))[0], _apartado(documento_id)
    destino = _libre(rutas.carpeta_de_trabajo() / ruta)
    destino.parent.mkdir(parents=True, exist_ok=True)
    archivo.rename(destino)
    archivo.parent.rmdir()
    nueva = destino.relative_to(rutas.carpeta_de_trabajo()).as_posix()
    base.ejecutar("UPDATE documento_trabajo SET ruta = ?, anulado_en = NULL, anulado_motivo = NULL WHERE id = ?", (nueva, documento_id))
    _contar(base, documento_id, "recuperar", nueva)
    return nueva


def copiar_aqui(base: BaseDeDatos, originales: list[Path], carpeta: str) -> tuple[list[str], dict[str, str]]:
    """Copia archivos de otro lugar; el original no se toca. Uno que ya está, aunque tenga otro nombre, no se copia.

    Devuelve dónde quedaron los nuevos y, de los repetidos, su nombre y dónde está el igual.
    """
    registrar(base)
    ya_estan = {f["huella"]: f["ruta"] for f in base.filas("SELECT huella, ruta FROM documento_trabajo WHERE anulado_en IS NULL")}
    nuevos, repetidos = [], {}
    for original in originales:
        huella = huella_de(original)
        if huella in ya_estan:
            repetidos[original.name] = ya_estan[huella]
            continue
        destino = _libre(rutas.carpeta_de_trabajo() / carpeta / original.name)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, destino)
        ya_estan[huella] = destino.relative_to(rutas.carpeta_de_trabajo()).as_posix()
        nuevos.append(ya_estan[huella])
    registrar(base)
    return nuevos, repetidos


def _libre(destino: Path) -> Path:
    numero, libre = 2, destino
    while libre.exists():
        libre = destino.with_name(f"{destino.stem} ({numero}){destino.suffix}")
        numero += 1
    return libre


# --- Revisar una carpeta antes de traerla ---


@dataclass(frozen=True)
class Revisado:
    archivo: Path
    carpeta: str         # desde la que se revisó
    tamano: int
    tipo: str            # el que se propone por su nombre
    motivo: str          # por qué convendría no traerlo; vacío si no hay ninguno
    huella: str = ""


def revisar_carpeta(base: BaseDeDatos, raiz: Path, avisar=lambda van: None) -> list[Revisado]:
    """Todos los archivos de esa carpeta y de las de adentro. Solo mira: no copia, no mueve y no borra nada.

    «avisar» recibe cuántos van y, si devuelve True, se deja de revisar.
    """
    hallados, vistas = [], {f["huella"]: f"Ya está en Documentos: {f['ruta']}" for f in base.filas(
        "SELECT huella, ruta FROM documento_trabajo WHERE anulado_en IS NULL")}
    for lugar, carpetas_, archivos in os.walk(raiz):
        carpetas_[:] = sorted((c for c in carpetas_ if not c.startswith(".")), key=sin_tildes)
        for nombre in sorted(archivos, key=lambda n: (n.count("("), len(n))):   # el que no dice «(1)» se toma como el primero
            archivo, desde = Path(lugar) / nombre, Path(lugar).relative_to(raiz).as_posix()
            if nombre.startswith(".") or nombre.lower() in ("desktop.ini", "thumbs.db"):
                continue
            try:
                tamano = archivo.stat().st_size
                motivo, huella = por_que_revisar(nombre, tamano), ""
                if not motivo:
                    huella = huella_de(archivo)
                    motivo = vistas.get(huella, "")
                    vistas.setdefault(huella, f"Es igual a: {archivo.relative_to(raiz).as_posix()}")
            except OSError:
                tamano, motivo, huella = 0, "No se pudo leer: está abierto en otro programa o no se tiene permiso", ""
            hallados.append(Revisado(archivo, "" if desde == "." else desde, tamano, proponer_tipo(nombre), motivo, huella))
            if avisar(len(hallados)) or len(hallados) >= MAXIMO:
                return hallados
    return hallados

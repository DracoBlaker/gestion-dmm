"""Documentos de trabajo: los archivos que se ponen en su carpeta, dentro de «Documentos».

El sistema no los copia ni los cambia. Mira qué hay en la carpeta y recuerda cómo se clasificó cada uno;
si se mueve o se le cambia el nombre, lo reconoce por su contenido.
"""

import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cmc import rutas
from cmc.datos.archivos import huella_de
from cmc.datos.base import BaseDeDatos, nuevo_id

TIPOS = ("Planilla de asistencia", "Planilla de alimentación", "Lista de personas", "Informe", "Carta u oficio", "Certificado o diploma",
         "Foto", "Compra o presupuesto", "Otro")
PARA_VER = {".pdf", ".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}  # de estos se copian los nombres a la vista
MAXIMO = 5000
PROHIBIDOS = '<>:"|?*\\'


@dataclass(frozen=True)
class Documento:
    ruta: str                    # desde la carpeta de trabajo
    cambio: datetime
    id: str = ""                 # vacío: todavía no se ha clasificado
    tipo: str = ""
    programa_id: str | None = None
    programa: str = ""
    nota: str = ""
    copiado: bool = False
    grupo_id: str | None = None
    grupo: str = ""
    actividad_id: str | None = None
    actividad: str = ""
    personas: int = 0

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
    def enlace(self) -> str:
        return ". ".join(filter(None, (self.grupo and f"Grupo {self.grupo}", self.actividad)))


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
    return sorted((c.relative_to(raiz).as_posix() for c in raiz.rglob("*") if c.is_dir() and not c.name.startswith(".")), key=str.lower)


def todos(base: BaseDeDatos) -> list[Documento]:
    """Los de la carpeta, primero los más recientes."""
    archivos = _en_la_carpeta()
    _reconocer_los_movidos(base, archivos)
    conocidos = {f["ruta"]: f for f in base.filas(
        """SELECT d.*, p.nombre AS programa, g.codigo AS grupo, a.titulo AS actividad,
                  (SELECT COUNT(*) FROM documento_trabajo_persona x WHERE x.documento_id = d.id) AS personas
           FROM documento_trabajo d LEFT JOIN programa p ON p.id = d.programa_id LEFT JOIN grupo g ON g.id = d.grupo_id
           LEFT JOIN actividad a ON a.id = d.actividad_id WHERE d.anulado_en IS NULL""")}
    lista = []
    for ruta, datos in archivos.items():
        f, cambio = conocidos.get(ruta), datetime.fromtimestamp(datos.st_mtime)
        lista.append(Documento(ruta, cambio) if f is None else Documento(
            ruta, cambio, f["id"], f["tipo"] or "", f["programa_id"], f["programa"] or "", f["nota"] or "", bool(f["copiado"]),
            f["grupo_id"], f["grupo"] or "", f["actividad_id"], f["actividad"] or "", f["personas"]))
    return sorted(lista, key=lambda d: d.cambio, reverse=True)


def _reconocer_los_movidos(base: BaseDeDatos, archivos: dict) -> None:
    """Un clasificado que ya no está donde estaba puede ser uno de los que nadie ha clasificado."""
    filas = base.filas("SELECT id, ruta, huella FROM documento_trabajo WHERE anulado_en IS NULL")
    perdidos = {f["huella"]: f["id"] for f in filas if f["ruta"] not in archivos}
    if not perdidos:
        return
    conocidas = {f["ruta"] for f in filas}
    for ruta in archivos:
        if ruta not in conocidas and perdidos:
            try:
                documento = perdidos.pop(huella_de(rutas.carpeta_de_trabajo() / ruta), None)
            except OSError:
                continue  # está abierto en otro programa
            if documento:
                base.ejecutar("UPDATE documento_trabajo SET ruta = ? WHERE id = ?", (ruta, documento))


# --- Clasificar ---


def anotar(base: BaseDeDatos, d: Documento, **datos) -> str:
    """Guarda datos de un documento. La primera vez lo empieza a recordar."""
    with base.transaccion():
        if not d.id:
            fila = base.fila("SELECT id FROM documento_trabajo WHERE ruta = ? AND anulado_en IS NULL", (d.ruta,))
            if not fila:
                return base.insertar("documento_trabajo", ruta=d.ruta, huella=huella_de(d.archivo), **datos)
        base.modificar("documento_trabajo", d.id or fila["id"], datos, accion="clasificar", lote=nuevo_id())
        return d.id or fila["id"]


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
    if carpeta == d.carpeta:
        return d.ruta
    destino = _libre(rutas.carpeta_de_trabajo() / carpeta / d.nombre)
    destino.parent.mkdir(parents=True, exist_ok=True)
    d.archivo.rename(destino)
    nueva = destino.relative_to(rutas.carpeta_de_trabajo()).as_posix()
    base.ejecutar("UPDATE documento_trabajo SET ruta = ? WHERE ruta = ? AND anulado_en IS NULL", (nueva, d.ruta))
    return nueva


def copiar_aqui(originales: list[Path], carpeta: str) -> int:
    """Copia archivos de otro lugar. El original no se toca."""
    for original in originales:
        destino = _libre(rutas.carpeta_de_trabajo() / carpeta / original.name)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, destino)
    return len(originales)


def _libre(destino: Path) -> Path:
    numero, libre = 2, destino
    while libre.exists():
        libre = destino.with_name(f"{destino.stem} ({numero}){destino.suffix}")
        numero += 1
    return libre

"""Compara lo que hay ahora con un respaldo, dato por dato.

Sirve para saber qué cambiaría al restaurar aunque la cantidad de registros sea la misma.
"""

from dataclasses import dataclass, field
from pathlib import Path

from cmc.datos.archivos import huella_de
from cmc.datos.base import BaseDeDatos
from cmc.datos.consultas import nombre_para_lista
from cmc.datos.personas import CAMPOS
from cmc.reglas.personas import NOMBRE_DEL_DOCUMENTO

# Lo que se compara además de las personas: tabla, nombre y cómo reconocer cada registro.
OTRAS = (
    ("inscripcion", "Inscripciones"), ("paso_grupo", "Cambios de grupo"), ("grupo", "Grupos"),
    ("programa", "Proyectos"), ("documento_emitido", "Planillas e informes creados"),
    ("actividad", "Actividades"), ("actividad_fecha", "Actividades"), ("actividad_publico", "Actividades"),
    ("actividad_asistente", "Asistencia a actividades"), ("actividad_grupo", "Actividades"),
    ("actividad_archivo", "Fotos y planillas de actividades"), ("curso_externo", "Cursos de otros centros"),
    ("documento_trabajo", "Documentos de trabajo clasificados"), ("sesion", "Sesiones de los grupos"), ("asistencia", "Asistencia a sesiones"),
    ("dia_especial", "Feriados y días especiales"),
)
SIN_IMPORTANCIA = {"version", "creado_en", "modificado_en"}


@dataclass(frozen=True)
class Diferencia:
    persona_id: str
    quien: str
    dato: str
    en_respaldo: str
    ahora: str


@dataclass
class Comparacion:
    personas: list[Diferencia] = field(default_factory=list)
    otras: dict[str, int] = field(default_factory=dict)   # nombre → registros distintos
    archivos: int = 0                                     # fotos, planillas e informes

    @property
    def iguales(self) -> bool:
        return not (self.personas or self.otras or self.archivos)

    @property
    def personas_distintas(self) -> int:
        return len({d.persona_id for d in self.personas})


def comparar(actual: BaseDeDatos, carpeta_actual: Path, carpeta_del_respaldo: Path) -> Comparacion:
    otra = BaseDeDatos(carpeta_del_respaldo / "cmc.db")
    try:
        otra.actualizar_esquema()  # un respaldo antiguo puede no tener todas las columnas
        resultado = Comparacion(_personas(actual, otra))
        for tabla, nombre in OTRAS:
            a, b = _registros(actual, tabla), _registros(otra, tabla)
            distintos = sum(_util(a.get(i)) != _util(b.get(i)) for i in a.keys() | b.keys())
            if distintos:
                resultado.otras[nombre] = resultado.otras.get(nombre, 0) + distintos
    finally:
        otra.cerrar()
    a, b = _archivos(carpeta_actual), _archivos(carpeta_del_respaldo)
    resultado.archivos = sum(a.get(r) != b.get(r) for r in a.keys() | b.keys())
    return resultado


def _registros(base, tabla) -> dict[str, dict]:
    return {f["id"]: dict(f) for f in base.filas(f"SELECT * FROM {tabla}")}


def _util(registro: dict | None) -> dict | None:
    return registro and {c: v for c, v in registro.items() if c not in SIN_IMPORTANCIA}


def _personas(actual, otra) -> list[Diferencia]:
    ahora, antes = _fichas(actual), _fichas(otra)
    lista = []
    for i in ahora.keys() | antes.keys():
        a, b = ahora.get(i), antes.get(i)
        quien = (a or b)["quien"]
        if not (a and b):
            lista.append(Diferencia(i, quien, "Ficha completa", "Está" if b else "No está", "Está" if a else "No está"))
            continue
        for dato in a.keys() | b.keys():
            if dato != "quien" and a.get(dato, "") != b.get(dato, ""):
                lista.append(Diferencia(i, quien, dato, b.get(dato, "") or "Sin dato", a.get(dato, "") or "Sin dato"))
    return sorted(lista, key=lambda d: (d.quien, d.dato))


def _fichas(base) -> dict[str, dict[str, str]]:
    fichas = {}
    for f in base.filas("SELECT * FROM persona"):
        ficha = {nombre: str(f[campo]) for campo, nombre in CAMPOS.items() if f[campo] not in (None, "")}
        ficha["quien"] = nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"])
        ficha["Estado"] = "Anulada" if f["anulado_en"] else "En uso"
        fichas[f["id"]] = ficha
    for f in base.filas("SELECT persona_id, tipo, numero FROM documento_persona WHERE anulado_en IS NULL ORDER BY creado_en"):
        fichas[f["persona_id"]][NOMBRE_DEL_DOCUMENTO.get(f["tipo"], f["tipo"])] = f["numero"]
    return fichas


def _archivos(datos: Path) -> dict[str, str]:
    huellas = {}
    for carpeta in ("documentos", "archivos"):
        for archivo in (datos / carpeta).rglob("*"):
            if archivo.is_file() and not archivo.name.startswith("~$") and archivo.suffix != ".parcial":
                huellas[archivo.relative_to(datos).as_posix()] = huella_de(archivo)
    return huellas

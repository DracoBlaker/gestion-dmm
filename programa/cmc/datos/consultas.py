"""Consultas a la base. Las pantallas y tareas piden datos aquí y no escriben SQL."""

import json
from dataclasses import dataclass
from datetime import date, time

from cmc.datos.base import BaseDeDatos, ahora, nuevo_id


@dataclass(frozen=True)
class Grupo:
    id: str
    codigo: str
    nombre_curso: str
    nivel: str
    dia_semana: int
    hora_inicio: time
    hora_fin: time
    lugar: str
    cupo: int | None     # vacío = sin límite
    inicio: date         # del curso; si no se escribieron, son las del período
    fin: date
    # Lo demás es para el encabezado de la planilla.
    municipio: str
    departamento: str
    responsable: str
    duracion: str        # «mes», «curso» o «escrita»
    semanas: int | None
    dias: int | None
    horas: int | None
    hombres: int | None  # vacíos = se cuentan los inscritos
    mujeres: int | None
    anio: int            # en el que se creó; puede terminar en otro


@dataclass(frozen=True)
class Alumno:
    nombre_completo: str
    nacimiento: date | None
    sexo: str | None
    nacionalidad: str
    etnia: str
    comunidad_linguistica: int | None
    id: str = ""


@dataclass(frozen=True)
class ImagenGuardada:
    huella: str
    nombre: str
    ruta: str        # relativa a la carpeta de datos


@dataclass(frozen=True)
class DocumentoEmitido:
    referencia: str
    version: int
    archivo: str     # relativo a la carpeta de datos
    huella: str
    creado_en: str


def grupos(base: BaseDeDatos, anio: int, programa_id: str | None = None) -> list[Grupo]:
    """Grupos de un programa en un año; si no se indica cuál, del que se está usando.

    Un grupo que empieza en un año y termina en otro aparece en los dos.
    """
    filas = base.filas(
        """SELECT g.*, p.anio, coalesce(g.inicio, p.inicio) AS desde, coalesce(g.fin, p.fin) AS hasta FROM grupo g JOIN periodo p ON p.id = g.periodo_id
           WHERE (p.anio = ? OR (desde <= ? AND hasta >= ?)) AND g.programa_id = ? AND g.anulado_en IS NULL AND p.anulado_en IS NULL
           ORDER BY g.dia_semana, g.hora_inicio, g.codigo""",
        (anio, f"{anio}-12-31", f"{anio}-01-01", programa_id or base.programa_id),
    )
    return [_grupo_de(f) for f in filas]


def grupo(base: BaseDeDatos, grupo_id: str) -> Grupo:
    """Un grupo de cualquier proyecto y año."""
    return _grupo_de(base.fila(
        """SELECT g.*, p.anio, coalesce(g.inicio, p.inicio) AS desde, coalesce(g.fin, p.fin) AS hasta
           FROM grupo g JOIN periodo p ON p.id = g.periodo_id WHERE g.id = ?""", (grupo_id,)))


def grupos_de_persona(base: BaseDeDatos, persona_id: str) -> list[tuple[str, Grupo]]:
    """Los grupos en que está hoy, de cualquier proyecto, cada uno con el nombre de su proyecto."""
    return [(f["programa"], _grupo_de(f)) for f in base.filas(
        """SELECT DISTINCT g.*, p.anio, coalesce(g.inicio, p.inicio) AS desde, coalesce(g.fin, p.fin) AS hasta, pr.nombre AS programa
           FROM paso_grupo pg JOIN inscripcion i ON i.id = pg.inscripcion_id JOIN grupo g ON g.id = pg.grupo_id
           JOIN periodo p ON p.id = g.periodo_id JOIN programa pr ON pr.id = g.programa_id
           WHERE i.persona_id = ? AND i.anulado_en IS NULL AND pg.anulado_en IS NULL AND pg.hasta IS NULL AND g.anulado_en IS NULL
           ORDER BY g.dia_semana, g.hora_inicio""", (persona_id,))]


def _grupo_de(f) -> Grupo:
    return Grupo(
        f["id"], f["codigo"], f["nombre_curso"], f["nivel"], f["dia_semana"],
        time.fromisoformat(f["hora_inicio"]), time.fromisoformat(f["hora_fin"]),
        f["lugar"], f["cupo"], date.fromisoformat(f["desde"]), date.fromisoformat(f["hasta"]),
        *(f[c] for c in ("municipio", "departamento", "responsable", "duracion", "semanas", "dias", "horas",
                         "hombres", "mujeres", "anio")),
    )


def anios_con_grupos(base: BaseDeDatos) -> list[int]:
    """Los años que abarcan los grupos del programa en uso, del más reciente al más antiguo."""
    anios: set[int] = set()
    for f in base.filas("""SELECT p.anio, coalesce(g.inicio, p.inicio) AS desde, coalesce(g.fin, p.fin) AS hasta
                           FROM grupo g JOIN periodo p ON p.id = g.periodo_id
                           WHERE g.programa_id = ? AND g.anulado_en IS NULL AND p.anulado_en IS NULL""", (base.programa_id,)):
        anios |= {f["anio"], *range(int(f["desde"][:4]), int(f["hasta"][:4]) + 1)}
    return sorted(anios, reverse=True)


# Un alumno cuenta en el mes si su paso por el grupo toca al menos un día de ese mes.
_EN_EL_GRUPO = """
    FROM paso_grupo pg
    JOIN grupo g ON g.id = pg.grupo_id AND g.programa_id = :programa
    JOIN periodo p ON p.id = g.periodo_id
    JOIN inscripcion i ON i.id = pg.inscripcion_id AND i.anulado_en IS NULL
    JOIN persona pe ON pe.id = i.persona_id AND pe.anulado_en IS NULL
    WHERE pg.anulado_en IS NULL AND pg.desde <= :hasta
      AND (pg.hasta IS NULL OR pg.hasta >= :desde)
      AND coalesce(g.inicio, p.inicio) <= :hasta AND coalesce(g.fin, p.fin) >= :desde
"""


def alumnos_del_grupo(base: BaseDeDatos, grupo_id: str, desde: date, hasta: date) -> list[Alumno]:
    filas = base.filas(
        "SELECT DISTINCT pe.*" + _EN_EL_GRUPO + " AND pg.grupo_id = :grupo",
        {"programa": base.programa_id, "grupo": grupo_id, "desde": desde.isoformat(), "hasta": hasta.isoformat()},
    )
    alumnos = [
        Alumno(
            nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"]),
            date.fromisoformat(f["nacimiento"]) if f["nacimiento"] else None,
            f["sexo"], f["nacionalidad"] or "", f["etnia"] or "", f["comunidad_linguistica"], f["id"],
        )
        for f in filas
    ]
    return sorted(alumnos, key=lambda a: para_ordenar(a.nombre_completo))


def quienes_estuvieron(base: BaseDeDatos, desde: date, hasta: date, de: list[str]) -> set[str]:
    """Personas distintas inscritas en algún grupo de esos programas en esas fechas."""
    return {f[0] for programa_id in de for f in base.filas(
        "SELECT DISTINCT pe.id" + _EN_EL_GRUPO, {"programa": programa_id, "desde": desde.isoformat(), "hasta": hasta.isoformat()})}


def contar_alumnos(base: BaseDeDatos, desde: date, hasta: date) -> int:
    """Las del programa en uso."""
    return len(quienes_estuvieron(base, desde, hasta, [base.programa_id]))


def nombre_para_lista(nombres: str, apellidos: str, casada: str | None) -> str:
    return f"{apellidos}{f' de {casada}' if casada else ''}, {nombres}"


def para_ordenar(texto: str) -> str:
    """Ordena como en español: sin fijarse en tildes, y con la ñ después de la n."""
    cambios = str.maketrans("áéíóúü", "aeiouu")
    return texto.lower().translate(cambios).replace("ñ", "n~")


# --- Configuración y borradores --------------------------------------------------


def leer_configuracion(base: BaseDeDatos, clave: str, si_falta: str = "") -> str:
    fila = base.fila("SELECT valor FROM configuracion WHERE clave = ?", (clave,))
    return fila["valor"] if fila else si_falta


def guardar_configuracion(base: BaseDeDatos, clave: str, valor: str) -> None:
    base.ejecutar("INSERT OR REPLACE INTO configuracion (clave, valor) VALUES (?, ?)", (clave, valor))


def color_de_los_espacios(base: BaseDeDatos) -> str:
    """Con qué color se resaltan en Word los espacios por llenar del informe. Se elige en Ajustes, con los demás colores."""
    try:
        propios = json.loads(leer_configuracion(base, "ver colores") or "{}")
    except ValueError:
        propios = {}
    return propios.get("word", "#FFF2A8").lstrip("#").upper()


def informe_en_uso(base: BaseDeDatos) -> str | None:
    """El informe mensual que se está viendo o, si no se eligió uno, el del proyecto en uso."""
    if base.informe_id:
        return base.informe_id
    fila = base.fila("SELECT informe_id FROM programa WHERE id = ?", (base.programa_id,))
    return fila["informe_id"] if fila else None


def leer_borrador(base: BaseDeDatos, anio: int, mes: int) -> dict[str, str]:
    filas = base.filas("SELECT campo, valor FROM borrador_informe WHERE informe_id = ? AND anio = ? AND mes = ?",
                       (informe_en_uso(base), anio, mes))
    return {f["campo"]: f["valor"] for f in filas}


def guardar_borrador(base: BaseDeDatos, anio: int, mes: int, valores: dict[str, str]) -> None:
    with base.transaccion():
        base.ejecutar("DELETE FROM borrador_informe WHERE informe_id = ? AND anio = ? AND mes = ?",
                      (informe_en_uso(base), anio, mes))
        for campo, valor in valores.items():
            if valor.strip():
                base.ejecutar("INSERT INTO borrador_informe VALUES (?, ?, ?, ?, ?)",
                              (informe_en_uso(base), anio, mes, campo, valor))


def textos_de_otros_meses(base: BaseDeDatos, campo: str, anio: int, mes: int, cuantos: int = 6) -> list[str]:
    """Lo que se escribió en ese campo del informe en otros meses, del más reciente al más antiguo."""
    filas = base.filas("""SELECT valor FROM borrador_informe WHERE informe_id = ? AND campo = ? AND NOT (anio = ? AND mes = ?)
                          ORDER BY anio DESC, mes DESC""", (informe_en_uso(base), campo, anio, mes))
    return list(dict.fromkeys(f["valor"].strip() for f in filas))[:cuantos]


def textos_frecuentes(base: BaseDeDatos, campo: str) -> list[str]:
    return json.loads(leer_configuracion(base, f"frecuentes {informe_en_uso(base)} {campo}", "[]"))


def guardar_textos_frecuentes(base: BaseDeDatos, campo: str, textos: list[str]) -> None:
    guardar_configuracion(base, f"frecuentes {informe_en_uso(base)} {campo}", json.dumps(textos, ensure_ascii=False))


def imagenes_del_informe(base: BaseDeDatos, anio: int, mes: int, clase: str) -> list[ImagenGuardada]:
    filas = base.filas(
        """SELECT a.huella, a.nombre, a.ruta FROM imagen_informe i JOIN archivo a ON a.huella = i.huella
           WHERE i.informe_id = ? AND i.anio = ? AND i.mes = ? AND i.clase = ? ORDER BY i.orden""",
        (informe_en_uso(base), anio, mes, clase))
    return [ImagenGuardada(*f) for f in filas]


def guardar_imagenes_del_informe(base: BaseDeDatos, anio: int, mes: int, clase: str, huellas: list[str]) -> None:
    lugar = (informe_en_uso(base), anio, mes, clase)
    with base.transaccion():
        base.ejecutar("DELETE FROM imagen_informe WHERE informe_id = ? AND anio = ? AND mes = ? AND clase = ?", lugar)
        for orden, huella in enumerate(huellas):
            base.ejecutar("INSERT INTO imagen_informe VALUES (?, ?, ?, ?, ?, ?)", (*lugar, orden, huella))


# --- Documentos emitidos -----------------------------------------------------------


def _de_quien(base: BaseDeDatos, tipo: str) -> tuple[str | None, str | None]:
    """El programa y el informe de un documento. Las planillas son del programa; las de una actividad, solo de ella."""
    return base.programa_id if tipo == "planilla" else None, informe_en_uso(base) if tipo == "informe" else None


def siguiente_version(base: BaseDeDatos, tipo: str, referencia: str) -> int:
    fila = base.fila(
        "SELECT MAX(numero_version) FROM documento_emitido WHERE programa_id IS ? AND informe_id IS ? AND tipo = ? AND referencia = ?",
        (*_de_quien(base, tipo), tipo, referencia),
    )
    return (fila[0] or 0) + 1


def registrar_documento(base, tipo, referencia, version, archivo, huella) -> None:
    base.ejecutar(
        "INSERT INTO documento_emitido VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (nuevo_id(), *_de_quien(base, tipo), tipo, referencia, version, archivo, huella, ahora()),
    )


def registrar_pdf(base, tipo: str, referencia: str, archivo: str, huella: str) -> None:
    programa_id, informe_id = _de_quien(base, tipo)
    base.ejecutar("INSERT OR REPLACE INTO pdf_creado (archivo, programa_id, tipo, referencia, huella, creado_en, informe_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                  (archivo, programa_id, tipo, referencia, huella, ahora(), informe_id))


def pdf_creados(base: BaseDeDatos, tipo: str, referencia: str) -> list[DocumentoEmitido]:
    """«referencia» puede llevar «%» en lugar de una parte. La versión de un PDF es siempre 0."""
    filas = base.filas("""SELECT referencia, 0, archivo, huella, creado_en FROM pdf_creado
                          WHERE programa_id IS ? AND informe_id IS ? AND tipo = ? AND referencia LIKE ? ORDER BY creado_en DESC, rowid DESC""",
                       (*_de_quien(base, tipo), tipo, referencia))
    return [DocumentoEmitido(*f) for f in filas]


def documentos_del_mes(base: BaseDeDatos, tipo: str, anio: int, mes: int) -> list[DocumentoEmitido]:
    """Todas las versiones creadas para un mes, de la más nueva a la más antigua."""
    filas = base.filas(
        """SELECT referencia, numero_version, archivo, huella, creado_en FROM documento_emitido
           WHERE programa_id IS ? AND informe_id IS ? AND tipo = ? AND referencia LIKE ? ORDER BY creado_en DESC, rowid DESC""",
        (*_de_quien(base, tipo), tipo, f"%{anio}-{mes:02d}"))
    return [DocumentoEmitido(*f) for f in filas]


def informes_de_periodo(base: BaseDeDatos) -> list[DocumentoEmitido]:
    """Los del informe en uso que abarcan otras fechas que las de un mes."""
    return [DocumentoEmitido(*f) for f in base.filas(
        """SELECT referencia, numero_version, archivo, huella, creado_en FROM documento_emitido
           WHERE informe_id IS ? AND tipo = 'informe' AND referencia LIKE '% a %' ORDER BY creado_en DESC, rowid DESC""", (informe_en_uso(base),))]


def documentos_de_actividad(base: BaseDeDatos, codigo: str) -> list[DocumentoEmitido]:
    filas = base.filas(
        """SELECT referencia, numero_version, archivo, huella, creado_en FROM documento_emitido
           WHERE tipo = 'actividad' AND referencia = ? ORDER BY creado_en DESC, rowid DESC""", (codigo,))
    return [DocumentoEmitido(*f) for f in filas]

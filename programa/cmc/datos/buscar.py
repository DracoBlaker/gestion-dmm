"""El buscador general: personas, grupos, actividades y documentos de los proyectos de este equipo."""

from dataclasses import dataclass
from pathlib import PurePosixPath

from cmc.datos import actividades, informes, personas, programas
from cmc.datos.base import BaseDeDatos
from cmc.reglas.calendario import DIAS
from cmc.reglas.personas import sin_tildes

MAXIMO = 8  # de cada clase; para ver más se escribe algo más preciso


@dataclass(frozen=True)
class Hallazgo:
    clase: str            # persona, grupo, actividad, documento o pantalla
    nombre: str
    detalle: str
    que: str              # identificador; en un documento, su ruta dentro de los datos
    programa_id: str = ""


def buscar(base: BaseDeDatos, escrito: str) -> list[Hallazgo]:
    palabras = sin_tildes(escrito).split()
    if not palabras:
        return []
    cumple = lambda texto: all(p in sin_tildes(texto) for p in palabras)  # noqa: E731
    en_uso = {p.id: p.nombre for p in programas.de_este_equipo(base)}
    halladas = [Hallazgo("persona", p.nombre, "  ·  ".join(filter(None, (p.documento, p.grupos, p.municipio))), p.id)
                for p in personas.buscar(base, escrito)[:MAXIMO]]
    return halladas + _grupos(base, en_uso, cumple) + _actividades(base, en_uso, cumple) + _documentos(base, en_uso, cumple)


def _grupos(base, en_uso, cumple) -> list[Hallazgo]:
    filas = base.filas("""SELECT g.*, p.anio FROM grupo g JOIN periodo p ON p.id = g.periodo_id
                          WHERE g.anulado_en IS NULL ORDER BY p.anio DESC, g.dia_semana, g.hora_inicio""")
    return [Hallazgo("grupo", f"{f['codigo']} ({f['anio']})", f"{en_uso[f['programa_id']]}  ·  {f['nombre_curso']}  ·  {DIAS[f['dia_semana']]}",
                     f["id"], f["programa_id"])
            for f in filas if f["programa_id"] in en_uso
            and cumple(f"grupo {f['codigo']} {f['nombre_curso']} {f['nivel']} {f['lugar']} {f['anio']} {en_uso[f['programa_id']]}")][:MAXIMO]


def _actividades(base, en_uso, cumple) -> list[Hallazgo]:
    de = {f["id"]: f["programa_id"] for f in base.filas("SELECT id, programa_id FROM actividad")}
    return [Hallazgo("actividad", a.titulo, "  ·  ".join(filter(None, (f"{a.desde:%d/%m/%Y}" if a.desde else "", a.lugares, a.programa))),
                     a.id, de[a.id] or "")
            for a in actividades.todas(base) if (de[a.id] is None or de[a.id] in en_uso) and cumple(f"{a.titulo} {a.lugares} {a.codigo}")][:MAXIMO]


def _documentos(base, en_uso, cumple) -> list[Hallazgo]:
    """Los de Word y Excel y los PDF, del más nuevo al más antiguo."""
    filas = base.filas("""SELECT archivo, programa_id, informe_id, creado_en FROM documento_emitido
                          UNION ALL SELECT archivo, programa_id, informe_id, creado_en FROM pdf_creado ORDER BY creado_en DESC""")
    de = {i.id: f"Informe mensual  ·  {i.nombre}" for i in informes.todos(base)}
    return [Hallazgo("documento", PurePosixPath(f["archivo"]).name,
                     de.get(f["informe_id"], "Informe mensual") if f["informe_id"] else en_uso.get(f["programa_id"], "Planilla de una actividad"), f["archivo"])
            for f in filas if (f["programa_id"] is None or f["programa_id"] in en_uso) and cumple(PurePosixPath(f["archivo"]).name)][:MAXIMO]

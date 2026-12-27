"""Reúne los datos de la planilla de inscripción de una o varias personas."""

from datetime import date
from pathlib import Path

from cmc import rutas
from cmc.datos import consultas, personas
from cmc.datos.base import BaseDeDatos
from cmc.documentos.inscripcion import campos_de, llenar_inscripcion
from cmc.reglas import calendario, catalogos
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC, en_partes, es_mayor_de_edad

# Los que se escriben en la planilla igual que en la ficha.
_IGUALES = (
    "departamento", "municipio", "area", "direccion", "telefono", "correo", "nacionalidad", "lateralidad", "estado_civil",
    "escolaridad", "hijos", "dependientes", "gestacion", "cambio_residencia", "cambio_pais", "cambio_departamento",
    "cambio_municipio", "cambio_razon", "situacion_laboral", "actividad_laboral", "salario", "discapacidad",
)
# Los que no se cuentan como faltantes, porque es normal que no los tenga.
_PUEDEN_FALTAR = {"codigo", "nombre2", "nombre3", "apellido2", "casada", "telefono_contacto", "contacto", "correo", "gestacion",
                  "cambio_pais", "cambio_departamento", "cambio_municipio", "cambio_razon", "salario", "comunidad"}


def crear(base: BaseDeDatos, ids: list[str], destino: Path, grupo: consultas.Grupo | None = None, fecha: date | None = None) -> None:
    llenar_inscripcion(rutas.carpeta_de_plantillas() / "inscripcion.docx", destino,
                       [datos_de(base, persona_id, grupo, fecha) for persona_id in ids])


def datos_de(base: BaseDeDatos, persona_id: str, grupo: consultas.Grupo | None = None, fecha: date | None = None) -> dict[str, str]:
    """Lo que dice la planilla de una persona. Sin «grupo», se usa el suyo si hoy está en uno solo."""
    p = personas.leer(base, persona_id)
    grupo = grupo or su_grupo(base, persona_id)
    documentos = p["documentos"]
    nacimiento = date.fromisoformat(p["nacimiento"]) if p["nacimiento"] else None
    nombres, apellidos = en_partes(p["nombres"]), en_partes(p["apellidos"])
    datos = {clave: "" if p[clave] is None else str(p[clave]) for clave in _IGUALES}
    datos |= {
        "codigo": documentos.get(MINEDUC, ""),
        "nombre1": nombres[0], "nombre2": " ".join(nombres[1:2]), "nombre3": " ".join(nombres[2:]),
        "apellido1": apellidos[0], "apellido2": " ".join(apellidos[1:]), "casada": p["apellido_casada"] or "",
        "nacimiento": personas.fecha_corta(p["nacimiento"]), "nac_departamento": p["nacimiento_departamento"] or "",
        "nac_municipio": p["nacimiento_municipio"] or "", "nac_direccion": p["nacimiento_direccion"] or "",
        "sexo": {"M": "Masculino", "F": "Femenino"}.get(p["sexo"], ""),
        "contacto": p["encargado"] or "", "telefono_contacto": p["encargado_telefono"] or "",
        "hoy": f"{fecha:%d/%m/%Y}" if fecha else "____/____/______",
    }
    # Un menor de edad se identifica con su partida de nacimiento; un adulto, con su DPI. El número es el mismo.
    if CUI in documentos:
        datos["documento"] = documentos[CUI]
        datos["tipo_documento"] = "" if nacimiento is None else "DPI" if es_mayor_de_edad(nacimiento, fecha or date.today()) else "Partida"
    elif EXTRANJERO in documentos:
        datos["documento"], datos["tipo_documento"] = documentos[EXTRANJERO], "Pasaporte"
    if p["etnia"] in ("Ladino", "No indígena"):
        datos["pueblo"], datos["comunidad"] = "Ladino", "No indígena"
    else:
        datos["pueblo"] = p["etnia"] or ""
        datos["comunidad"] = catalogos.COMUNIDADES_LINGUISTICAS.get(p["comunidad_linguistica"], "")
    if grupo:
        datos |= {"dia": calendario.DIAS[grupo.dia_semana].capitalize(), "horario": calendario.horario_en_texto(grupo),
                  "curso": " ".join(filter(None, (grupo.nombre_curso, f"Nivel {grupo.nivel}" if grupo.nivel not in ("", "Único") else "")))}
    return datos


def su_grupo(base: BaseDeDatos, persona_id: str) -> consultas.Grupo | None:
    """El grupo en que está hoy. Si está en varios, ninguno: hay que elegirlo."""
    suyos = {f["grupo_id"] for f in base.filas(
        """SELECT pg.grupo_id FROM paso_grupo pg JOIN inscripcion i ON i.id = pg.inscripcion_id
           WHERE i.persona_id = ? AND i.anulado_en IS NULL AND pg.anulado_en IS NULL AND pg.hasta IS NULL""", (persona_id,))}
    return consultas.grupo(base, suyos.pop()) if len(suyos) == 1 else None


def en_blanco(datos: dict[str, str]) -> int:
    """Cuántos datos habrá que escribir a mano."""
    esperados = campos_de(rutas.carpeta_de_plantillas() / "inscripcion.docx") - _PUEDEN_FALTAR
    return sum(1 for clave in esperados if not datos.get(clave))

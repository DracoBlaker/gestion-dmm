"""Cursos que una persona aprobó en otro centro, según el certificado que presentó."""

from dataclasses import dataclass

from cmc.datos.base import BaseDeDatos, ahora, nuevo_id


@dataclass(frozen=True)
class CursoExterno:
    curso: str
    centro: str
    anio: int | None = None
    detalle: str = ""
    id: str | None = None


def de_persona(base: BaseDeDatos, persona_id: str) -> list[CursoExterno]:
    """Del más reciente al más antiguo; al final, los que no tienen año."""
    return [CursoExterno(f["curso"], f["centro"], f["anio"], f["detalle"] or "", f["id"]) for f in base.filas(
        "SELECT * FROM curso_externo WHERE persona_id = ? AND anulado_en IS NULL ORDER BY coalesce(anio, 0) DESC, curso",
        (persona_id,))]


def usados(base: BaseDeDatos, campo: str) -> list[str]:
    """Los cursos o centros ya escritos, para no escribirlos de otra forma. «campo» es «curso» o «centro»."""
    propios = "UNION SELECT nombre_curso || CASE WHEN nivel IN ('', 'Único') THEN '' ELSE ', ' || nivel END FROM grupo" if campo == "curso" else ""
    return [f[0] for f in base.filas(
        f"SELECT {campo} FROM curso_externo WHERE anulado_en IS NULL {propios} ORDER BY 1") if f[0]]


def guardar(base: BaseDeDatos, persona_id: str, c: CursoExterno) -> str:
    """Agrega o cambia un curso y lo deja en el historial de la ficha."""
    datos = {"curso": " ".join(c.curso.split()), "centro": " ".join(c.centro.split()), "anio": c.anio,
             "detalle": " ".join(c.detalle.split()) or None}
    if not datos["curso"] or not datos["centro"]:
        raise ValueError("Escriba el curso y el centro que lo certificó.")
    parecido = next((x for x in de_persona(base, persona_id) if x.id != c.id and (x.curso.lower(), x.centro.lower(), x.anio)
                     == (datos["curso"].lower(), datos["centro"].lower(), c.anio)), None)
    if parecido:
        raise ValueError("Ese curso ya está anotado en esta ficha.")
    lote = nuevo_id()
    with base.transaccion():
        if c.id:
            base.modificar("curso_externo", c.id, datos, accion="cambiar curso externo", lote=lote, persona_id=persona_id,
                           motivo=_en_texto(datos))
            return c.id
        nuevo = base.insertar("curso_externo", persona_id=persona_id, **datos)
        base.anotar_cambio("curso_externo", nuevo, "curso", None, datos["curso"], accion="agregar curso externo", lote=lote,
                           persona_id=persona_id, motivo=_en_texto(datos))
        return nuevo


def quitar(base: BaseDeDatos, persona_id: str, c: CursoExterno) -> str:
    """Deja de aparecer, pero no se borra. Devuelve el lote, por si se deshace."""
    lote = nuevo_id()
    with base.transaccion():
        base.modificar("curso_externo", c.id, {"anulado_en": ahora()}, accion="quitar curso externo", lote=lote,
                       persona_id=persona_id, motivo=_en_texto({"curso": c.curso, "centro": c.centro, "anio": c.anio}))
    return lote


def _en_texto(datos: dict) -> str:
    return f"{datos['curso']}, {datos['centro']}" + (f", {datos['anio']}" if datos["anio"] else "")

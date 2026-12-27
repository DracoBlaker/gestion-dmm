"""Qué curso le corresponde a una persona según lo que estudia. Solo lo usan los proyectos que lo piden."""

BASICOS = ("Primero básico", "Segundo básico", "Tercero básico")
DIVERSIFICADO = ("Cuarto diversificado", "Quinto diversificado", "Sexto diversificado")
GRADOS = (
    "Primero primaria", "Segundo primaria", "Tercero primaria", "Cuarto primaria", "Quinto primaria", "Sexto primaria",
    *BASICOS, *DIVERSIFICADO, "Universidad", "Ninguno",
)


def curso_que_corresponde(estudia: str | None, grado: str) -> tuple[str, str]:
    """El curso y la razón. Vacíos si todavía no se sabe lo suficiente.

    TAC es solo para quien cursa ese grado de básico en educación ordinaria. Un adulto que se quedó en
    básico, o que lo lleva en otro programa, empieza en Inicial.
    """
    if estudia == "Sí" and grado in BASICOS:
        return f"TAC {BASICOS.index(grado) + 1}", f"cursará {grado.lower()} en educación ordinaria"
    if estudia == "Sí" and grado in DIVERSIFICADO:
        return ("Inicial" if grado == DIVERSIFICADO[0] else "Intermedio"), f"cursará {grado.lower()}"
    if estudia == "No":
        return "Inicial", "no cursa básico ni diversificado en educación ordinaria"
    return "", ""


def titulo_del_grado(estudia: str | None, anio: int) -> str:
    return {"Sí": f"Grado que cursará en {anio}", "No": "Último grado que completó"}.get(estudia, "Grado")

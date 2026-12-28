"""Qué curso le corresponde a una persona según lo que estudia. Solo lo usan los proyectos que lo piden."""

import re

from cmc.reglas.personas import sin_tildes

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
    return f"Grado que cursará en {anio}" if estudia == "Sí" else "Grado que estudia"


_EN_LETRAS = ("primer", "segund", "tercer", "cuart", "quint", "sext")


def _lugar(grado: str) -> int | None:
    """Del 1, primero primaria, al 12, sexto diversificado. Se entiende «Segundo básico», «2do. básico» y «5to. bachillerato»."""
    limpio = sin_tildes(grado)
    numero = next((n for n, letras in enumerate(_EN_LETRAS, 1) if letras in limpio), None) or (int(m.group()) if (m := re.search(r"\d", limpio)) else 0)
    if "primaria" in limpio and 1 <= numero <= 6:
        return numero
    if "basico" in limpio and 1 <= numero <= 3:
        return 6 + numero
    if re.search("diversificado|bachiller|perito|magisterio|secretariado", limpio) and 4 <= numero <= 6:
        return 6 + numero
    return None


def ultimo_aprobado(grado: str) -> str:
    """El grado anterior al que se estudia. Vacío si no se sabe."""
    lugar = _lugar(grado)
    return "" if lugar is None else GRADOS[lugar - 2] if lugar > 1 else "Ninguno"


def escolaridad_de(aprobado: str) -> str:
    """El nivel, como lo pide la ficha de inscripción, según el último grado aprobado."""
    if sin_tildes(aprobado) == "ninguno":
        return "Ninguna"
    lugar = _lugar(aprobado)
    if lugar is None:
        return ""
    nivel, completo = (("Primaria", 6) if lugar <= 6 else ("Ciclo básico", 9) if lugar <= 9 else ("Diversificado", 12))
    return nivel if lugar == completo else f"{nivel} {'incompleta' if nivel == 'Primaria' else 'incompleto'}"

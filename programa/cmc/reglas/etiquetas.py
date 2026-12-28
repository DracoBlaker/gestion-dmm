"""Etiquetas: los colores, las clases y las que se proponen. Cada oficina crea además las suyas."""

from cmc.reglas.personas import sin_tildes

# Nombre del color y tono con que se pinta: son los del tema elegido, así siempre se leen bien.
COLORES = {"gris": "", "tema": "plan", "verde": "verde", "amarillo": "aviso_tinta", "rojo": "rojo"}
NOMBRES_DE_COLOR = {"gris": "Gris", "tema": "Color del tema", "verde": "Verde", "amarillo": "Amarillo", "rojo": "Rojo"}
EJE, PAPEL = "Eje de trabajo", "Papel de una persona"
CLASES = (EJE, PAPEL)
SUGERIDAS = {
    EJE: ("Educación", "Salud", "Economía", "Prevención de violencia"),
    PAPEL: ("Coordinadora o coordinador", "Voluntariado", "Instructora o instructor", "Apoyo"),
}
COLOR_DE_CLASE = {EJE: "tema", PAPEL: "verde"}
# Dónde se pone cada clase. Una de otra clase, o sin clase, sirve para todo.
SOLO_PARA = {PAPEL: ("persona",), EJE: ("actividad", "programa", "documento_trabajo")}
LARGO = 40


def igual(nombre: str) -> str:
    """Para comparar: «Educación» y «educacion» son la misma etiqueta."""
    return " ".join(sin_tildes(nombre).split())


def limpiar(nombre: str) -> str:
    """Da ValueError si no sirve como etiqueta."""
    limpio = " ".join(nombre.split())
    if not limpio:
        raise ValueError("Escriba el nombre de la etiqueta.")
    if len(limpio) > LARGO:
        raise ValueError(f"Una etiqueta es corta: use {LARGO} letras o menos.")
    return limpio


def sirve_para(clase: str, tabla: str) -> bool:
    return tabla in SOLO_PARA.get(clase, (tabla,))

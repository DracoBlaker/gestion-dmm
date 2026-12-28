"""Los temas de color. Cada uno da un valor a los mismos nombres, que son los que usa «estilo.py».

Para agregar un tema basta con una línea en TEMAS: sus colores principales. Los demás se calculan aquí.
Una prueba comprueba que en todos se lea bien el texto (contraste de 4.5 a 1 o más).
"""

from dataclasses import dataclass

DEL_EQUIPO = "equipo"   # el claro o el oscuro, según lo que tenga elegido Windows
GRUPOS = ("Claros", "Pastel", "Oscuros")


@dataclass(frozen=True)
class Tema:
    nombre: str
    grupo: str
    colores: dict[str, str]

    @property
    def oscuro(self) -> bool:
        return self.grupo == "Oscuros"


def mezclar(uno: str, otro: str, parte: float) -> str:
    """Un color entre los dos: con 0 es el primero y con 1, el segundo."""
    a, b = ([int(c[n:n + 2], 16) for n in (1, 3, 5)] for c in (uno, otro))
    return "#" + "".join(f"{round(x + (y - x) * parte):02x}" for x, y in zip(a, b))


def _claro(accion: str, fuerte: str, elegido: str, fondo: str, menu: str) -> dict[str, str]:
    """«fuerte» es el tono más oscuro del tema; «menu», el fondo del menú, que puede ser claro u oscuro."""
    blanco, tinta, linea = "#ffffff", "#1d2939", mezclar(fondo, "#475467", .16)
    menu_oscuro = sum(int(menu[n:n + 2], 16) for n in (1, 3, 5)) < 380
    if menu_oscuro:
        del_menu = {"menu_titulo": blanco, "menu_texto": mezclar(menu, blanco, .9), "menu_rotulo": mezclar(menu, blanco, .62),
                    "menu_linea": mezclar(menu, blanco, .22), "menu_sobre": mezclar(menu, blanco, .13),
                    "menu_elegido": blanco, "menu_elegido_texto": fuerte}
    else:
        del_menu = {"menu_titulo": fuerte, "menu_texto": "#344054", "menu_rotulo": mezclar(fuerte, "#667085", .5),
                    "menu_linea": mezclar(menu, fuerte, .16), "menu_sobre": mezclar(menu, fuerte, .07),
                    "menu_elegido": elegido if menu == blanco else blanco, "menu_elegido_texto": fuerte}
    return del_menu | {
        "menu": menu, "tinta": tinta, "suave": "#475467", "fondo": fondo, "papel": blanco, "linea": linea, "borde": "#7b8794",
        "accion": accion, "accion_sobre": mezclar(accion, "#000000", .18), "sobre_accion": blanco, "accion_linea": mezclar(elegido, accion, .35),
        "fuerte": fuerte, "elegido": elegido, "elegido_sobre": mezclar(elegido, accion, .18), "sobre": mezclar(blanco, elegido, .6),
        "suave_fondo": mezclar(blanco, elegido, .5), "renglon": mezclar(blanco, fondo, .6), "cabecera": mezclar(fondo, elegido, .35),
        "barra": mezclar(fondo, linea, .7), "mango": mezclar("#7b8794", accion, .2),
        "apagado": "#7f8a99", "apagado_fondo": mezclar(blanco, linea, .45),
        "rojo": "#b42318", "rojo_claro": "#fdeceb", "verde": "#1a6b3c", "verde_claro": "#dcf3e4", "sobre_verde": blanco,
        "aviso": "#fff4d6", "aviso_borde": "#d9b44a", "aviso_tinta": "#7a4b00", "varios": mezclar(blanco, elegido, .8),
        "anulada": "#e3e0ea", "feriado": "#fde3d3", "feriado_tinta": "#8a3b12",
        # Sobre fondo claro las cajas ya se distinguen por su línea: todas son blancas.
        "papel_alto": blanco, "caja": blanco, "caja_linea": linea, "caja_fuera": fondo, "campo": blanco, "boton": blanco,
        "tono_uno": blanco, "tono_dos": blanco, "tono_tres": blanco}


def _oscuro(accion: str, elegido: str, fondo: str, papel: str, menu: str, tonos: tuple[str, str, str]) -> dict[str, str]:
    """En lo oscuro una línea fina casi no se ve: cada nivel se distingue por su color. De atrás hacia adelante: fondo, papel, caja y botón.

    «tonos» son tres matices que se mezclan apenas en las tarjetas que van juntas, para que no sean un solo bloque gris.
    """
    blanco, tinta = "#ffffff", "#e6eaf0"
    linea = mezclar(papel, blanco, .12)
    uno, dos, tres = (mezclar(papel, t, .16) for t in tonos)
    return {
        "menu": menu, "menu_titulo": blanco, "menu_texto": "#dbe1ea", "menu_rotulo": "#93a0b2", "menu_linea": mezclar(menu, blanco, .16),
        "menu_sobre": mezclar(menu, blanco, .1), "menu_elegido": elegido, "menu_elegido_texto": blanco,
        "tinta": tinta, "suave": "#adb7c5", "fondo": fondo, "papel": papel, "linea": linea, "borde": "#7d8a9a",
        "accion": accion, "accion_sobre": mezclar(accion, blanco, .25), "sobre_accion": "#0f1319", "accion_linea": mezclar(papel, accion, .45),
        "fuerte": mezclar(accion, blanco, .5), "elegido": elegido, "elegido_sobre": mezclar(elegido, accion, .2),
        "sobre": mezclar(papel, blanco, .08), "suave_fondo": mezclar(papel, elegido, .4), "renglon": mezclar(papel, fondo, .45),
        "cabecera": mezclar(papel, blanco, .06), "barra": mezclar(fondo, papel, .6), "mango": "#66758a",
        "apagado": "#8491a3", "apagado_fondo": mezclar(papel, fondo, .5),
        "rojo": "#ff9a91", "rojo_claro": "#4a2424", "verde": "#8fdcae", "verde_claro": "#1d4230", "sobre_verde": "#0f1319",
        "aviso": "#46390f", "aviso_borde": "#94782a", "aviso_tinta": "#ffd97a", "varios": mezclar(papel, elegido, .6),
        "anulada": "#4b4458", "feriado": "#54301c", "feriado_tinta": "#ffc3a0",
        "papel_alto": mezclar(papel, accion, .1), "caja": mezclar(papel, accion, .13), "caja_linea": mezclar(papel, accion, .2),
        "caja_fuera": mezclar(papel, fondo, .5), "campo": mezclar(fondo, papel, .3), "boton": mezclar(papel, accion, .15),
        "tono_uno": uno, "tono_dos": dos, "tono_tres": tres}


# Lo que se resalta con un color y se puede cambiar en Ajustes: nombre, fondo y letra del tema mientras no se elija otro.
RESALTADOS = {
    "completa": ("Completo o creado", "verde_claro", "verde"),
    "aviso": ("Incompleto o por revisar", "aviso", "aviso_tinta"),
    "no": ("Por confirmar, o no cumple un requisito", "rojo_claro", "rojo"),
    "planificada": ("Planificado", "elegido", "fuerte"),
    "varios": ("Está en varios grupos", "varios", "tinta"),
    "anulada": ("Anulado, sin sesión o por eliminar", "anulada", "tinta"),
    "feriado": ("Feriado o día especial", "feriado", "feriado_tinta"),
}
EN_EL_WORD, DEL_WORD = "word", "#fff2a8"   # los espacios por llenar del informe: igual en todos los temas


def letra_sobre(fondo: str) -> str:
    """Oscura o clara, la que mejor se lea sobre ese color."""
    r, g, b = ((int(fondo[n:n + 2], 16) / 255) ** 2.2 for n in (1, 3, 5))
    return "#1d2939" if .2126 * r + .7152 * g + .0722 * b > .2 else "#ffffff"


BLANCO = "#ffffff"
TEMAS = {
    "claro": Tema("Claro", "Claros", _claro("#1f5fae", "#14315c", "#dbe8f8", "#f7f8fa", BLANCO)),
    "azul": Tema("Azul", "Claros", _claro("#1f5fae", "#14315c", "#dbe8f8", "#f5f6f8", "#14315c")),   # el de las primeras versiones
    "verde": Tema("Verde", "Claros", _claro("#0f6e66", "#17443f", "#d3eeea", "#f6f6f3", "#1f3a37")),
    "morado": Tema("Morado", "Claros", _claro("#6b3fa0", "#3b2163", "#eadff7", "#f8f6fb", "#3b2163")),
    "lavanda": Tema("Lavanda", "Pastel", _claro("#6350a8", "#3b2f6b", "#e2dcf6", "#faf8ff", "#e6e0f8")),
    "celeste": Tema("Celeste", "Pastel", _claro("#23669c", "#1c4363", "#d5e9f8", "#f6fbff", "#d8ebf9")),
    "menta": Tema("Menta", "Pastel", _claro("#1f7059", "#1d4a3d", "#d2efe3", "#f6fcf9", "#d5f0e5")),
    "durazno": Tema("Durazno", "Pastel", _claro("#9c4a1f", "#5e3018", "#fbe2d3", "#fffaf6", "#fce5d8")),
    "rosa": Tema("Rosa", "Pastel", _claro("#a03763", "#5f2440", "#f8dbe6", "#fff8fb", "#f9dfe9")),
    "oscuro": Tema("Oscuro", "Oscuros", _oscuro("#6aa9ff", "#23415f", "#12171f", "#1d2531", "#0c1016", ("#6aa9ff", "#5fd0b4", "#c0a1f5"))),
    "oscuro_verde": Tema("Verde oscuro", "Oscuros", _oscuro("#5fd0b4", "#1f4a44", "#0f1716", "#1a2827", "#0a1110", ("#5fd0b4", "#8fd06a", "#6aa9ff"))),
    "oscuro_morado": Tema("Morado oscuro", "Oscuros", _oscuro("#c0a1f5", "#453463", "#15121b", "#241e2f", "#0e0c13", ("#c0a1f5", "#f29ac0", "#6aa9ff"))),
}


def cual(elegido: str, equipo_oscuro: bool) -> str:
    """La clave del tema que toca, según lo elegido en Ajustes y cómo está Windows."""
    return elegido if elegido in TEMAS else "oscuro" if equipo_oscuro else "claro"

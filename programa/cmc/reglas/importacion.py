"""Qué columnas puede traer una lista de personas y cómo se entiende lo escrito en cada una.

Las usan la ventana «Importar personas», el archivo de Excel para llenar y la tabla donde se escribe dentro del sistema.
"""

import re
from dataclasses import dataclass
from datetime import date

from cmc.reglas.calendario import fecha_de
from cmc.reglas import catalogos, estudios, lugares
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC, cui_correcto, limpiar_documento, sin_tildes

SENCILLA, CONTACTO, TRAYECTORIA, DETALLADA = "Datos sencillos", "Contacto", "Detallado: años y cómo le fue", "Detallado: lo demás, todo opcional"
SI_NO = ("Sí", "No")
SEXOS = {"F": "Mujer", "M": "Hombre"}
ESTADOS = {"graduado": "Graduado", "finalizado": "Finalizado", "retirado": "Retirado"}


@dataclass(frozen=True)
class Columna:
    titulo: str
    clave: str
    grupo: str
    que: str                          # qué se escribe en ella
    otros: tuple[str, ...] = ()       # otras formas en que suele venir el título
    opciones: tuple[str, ...] = ()    # lo que se propone al escribir

    @property
    def es_de_la_persona(self) -> bool:
        return self.grupo != TRAYECTORIA


COLUMNAS = (
    Columna("Apellidos", "apellidos", SENCILLA, "Obligatorio", ("apellido",)),
    Columna("Nombres", "nombres", SENCILLA, "Obligatorio"),
    Columna("Fecha de nacimiento", "nacimiento", SENCILLA, "Día/mes/año, por ejemplo 5/3/2010", ("nacimiento",)),
    Columna("Sexo", "sexo", SENCILLA, "Mujer u Hombre; también F o M", ("genero",), tuple(SEXOS.values())),
    Columna("DPI o CUI", CUI, SENCILLA, "Si no lo tiene, déjelo vacío", ("dpi", "cui", "documento", "identificacion", "numero de dpi", "numero de cui")),
    Columna("Teléfono", "telefono", SENCILLA, "El de la persona", ("celular", "numero de telefono", "telefono del estudiante")),
    Columna("Etnia", "etnia", SENCILLA, ", ".join(catalogos.ETNIAS), ("pueblo",), catalogos.ETNIAS),
    Columna("Comunidad lingüística", "comunidad_linguistica", SENCILLA, "Su nombre o su número en la planilla", ("comunidad",),
            tuple(catalogos.COMUNIDADES_LINGUISTICAS.values())),
    Columna("Nacionalidad", "nacionalidad", SENCILLA, "Por ejemplo Guatemalteca", (), catalogos.NACIONALIDADES),
    Columna("Departamento", "departamento", SENCILLA, "Donde vive. Si se conoce el municipio, se llena solo", ("departamento donde vive",), tuple(lugares.MUNICIPIOS)),
    Columna("Municipio", "municipio", SENCILLA, "Donde vive", ("municipio donde vive",), tuple(lugares.municipios_de(""))),
    Columna("Correo", "correo", CONTACTO, "Correo electrónico", ("correo electronico", "email")),
    Columna("Grupo de WhatsApp", "en_grupo_whatsapp", CONTACTO, "Sí o No", ("whatsapp",), SI_NO),
    Columna("Dirección", "direccion", CONTACTO, "Aldea, barrio o colonia", ("direccion de residencia", "domicilio")),
    Columna("Encargado u otro contacto", "encargado", CONTACTO, "Nombre completo", ("encargado", "nombre del encargado")),
    Columna("Quién es el encargado", "encargado_es", CONTACTO, "Por ejemplo Padre o madre", (), catalogos.ENCARGADOS),
    Columna("Teléfono del encargado", "encargado_telefono", CONTACTO, "Ocho cifras", ("telefono del encargado u otro contacto",)),

    Columna("Año", "p_anio", TRAYECTORIA, "Año en que participó. Si estuvo varios años, use una fila por cada uno", ("ciclo", "ciclo escolar")),
    Columna("Proyecto", "p_proyecto", TRAYECTORIA, "Vacío: el que se elija en la ventana. Si no existe, se puede crear ahí mismo", ("programa",)),
    Columna("Actividad", "p_actividad", TRAYECTORIA, "Solo si fue a un taller, una jornada u otra actividad en vez de un curso"),
    Columna("Curso oficial", "p_curso", TRAYECTORIA, "El que dice el diploma o la planilla de SIREEX", ("curso", "nivel")),
    Columna("Curso que recibió", "p_recibido", TRAYECTORIA, "Si fue distinto del oficial", ("curso recibido",)),
    Columna("Estado", "p_estado", TRAYECTORIA, "Graduado: aparece como ganado en la planilla de SIREEX. Finalizado: llegó al final, pero no se graduó. Retirado: los demás",
            (), tuple(ESTADOS.values())),
    Columna("Nota", "p_nota", TRAYECTORIA, "De 0 a 100. Puede quedar vacía", ("nota final", "promedio")),
    Columna("Grupo", "p_grupo", TRAYECTORIA, "Como se llamaba ese año"),
    Columna("Grado de ese año", "p_grado", TRAYECTORIA, "El que cursaba en educación ordinaria", ("grado",), estudios.GRADOS),
    Columna("Establecimiento de ese año", "p_establecimiento", TRAYECTORIA, "Donde estudiaba", ("establecimiento", "instituto", "establecimiento educativo")),
    Columna("Inicio", "p_inicio", TRAYECTORIA, "Primer día del curso, o el día de la actividad", ("fecha", "fecha de la actividad")),
    Columna("Fin", "p_fin", TRAYECTORIA, "Último día. Puede quedar vacío"),
    Columna("Por revisar", "p_revisar", TRAYECTORIA, "Una duda sobre esa fila. Se podrá ver y resolver en la ficha"),

    Columna("Código MINEDUC", MINEDUC, DETALLADA, "Código personal, si lo tiene", ("codigo personal", "codigo", "codigo personal del mineduc")),
    Columna("Documento de otro país", EXTRANJERO, DETALLADA, "Pasaporte u otro", ("pasaporte",)),
    Columna("Apellido de casada", "apellido_casada", DETALLADA, "Sin «de»"),
    Columna("Estudia", "estudia", DETALLADA, "Sí o No, en educación ordinaria", ("estudia en educacion ordinaria",), SI_NO),
    Columna("Último grado aprobado", "grado_aprobado", DETALLADA, "Lo último que completó en educación ordinaria", ("ultimo grado", "ultimo grado que completo"), estudios.GRADOS),
    Columna("Área donde vive", "area", DETALLADA, ", ".join(catalogos.AREAS), ("area",), catalogos.AREAS),
    Columna("Departamento de nacimiento", "nacimiento_departamento", DETALLADA, "", (), tuple(lugares.MUNICIPIOS)),
    Columna("Municipio de nacimiento", "nacimiento_municipio", DETALLADA, "", (), tuple(lugares.municipios_de(""))),
    Columna("Lugar de nacimiento", "nacimiento_direccion", DETALLADA, "Aldea, barrio o colonia"),
    Columna("Lateralidad", "lateralidad", DETALLADA, ", ".join(catalogos.LATERALIDADES), (), catalogos.LATERALIDADES),
    Columna("Estado civil", "estado_civil", DETALLADA, ", ".join(catalogos.ESTADOS_CIVILES), (), catalogos.ESTADOS_CIVILES),
    Columna("Último nivel de escolaridad", "escolaridad", DETALLADA, "Por ejemplo Primaria o Ciclo básico", ("escolaridad",), catalogos.ESCOLARIDADES),
    Columna("Número de hijos", "hijos", DETALLADA, "Un número", ("hijos",)),
    Columna("Personas dependientes", "dependientes", DETALLADA, "Un número", ("dependientes",)),
    Columna("Discapacidad", "discapacidad", DETALLADA, "Si son varias, sepárelas con punto y coma", ("discapacidad o necesidad especial",), catalogos.DISCAPACIDADES),
    Columna("Situación laboral", "situacion_laboral", DETALLADA, "En los últimos 6 meses", ("situacion laboral, ultimos 6 meses",), catalogos.SITUACIONES_LABORALES),
    Columna("Actividad laboral", "actividad_laboral", DETALLADA, "En qué trabaja"),
    Columna("Salario promedio", "salario", DETALLADA, "", ("salario",)),
    Columna("Observaciones", "observaciones", DETALLADA, "Se agregan a las que ya tenga su ficha; nunca las reemplazan", ("observacion", "notas", "comentarios")),
)
POR_CLAVE = {c.clave: c for c in COLUMNAS}
DE_LA_PERSONA = tuple(c.clave for c in COLUMNAS if c.es_de_la_persona)
DE_LA_PARTICIPACION = tuple(c.clave for c in COLUMNAS if not c.es_de_la_persona)
DOCUMENTOS = (CUI, EXTRANJERO, MINEDUC)
COMPLETO = "completo"   # nombres y apellidos en una sola columna
TITULOS = {sin_tildes(t): c.clave for c in COLUMNAS for t in (c.titulo, *c.otros)} | dict.fromkeys(
    ("nombre", "nombre completo", "nombres y apellidos", "apellidos y nombres", "nombre del estudiante", "nombre del participante"), COMPLETO)

# Lo que se escribe mientras no se tiene el dato. En una lista eso es un espacio vacío.
_PROVISIONAL = re.compile(
    r"(por|a) (decidir|definir|confirmar|asignar|completar|preguntar|averiguar)|pendientes?( .*)?|en proceso|sin (datos?|definir|especificar|informacion|confirmar)"
    r"|no (consta|definid[oa]|especificad[oa]|se sabe|sabe|tiene|disponible|aplica)|n\.? ?/ ?a\.?|s ?/ ?[dn]|x{2,}|[-–—?.*_/ ]+|null|nulo|falta|faltante")


def es_provisional(escrito: str) -> bool:
    return bool(escrito.strip()) and bool(_PROVISIONAL.fullmatch(sin_tildes(escrito)))


_SINONIMOS = {
    "p_estado": {"graduada": "graduado", "ganado": "graduado", "gano": "graduado", "aprobado": "graduado", "aprobada": "graduado", "aprobo": "graduado",
                 "finalizada": "finalizado", "termino": "finalizado", "terminado": "finalizado", "no se graduo": "finalizado", "no graduado": "finalizado",
                 "retirada": "retirado", "retiro": "retirado", "abandono": "retirado"},
    "sexo": {"f": "F", "femenino": "F", "mujer": "F", "m": "M", "masculino": "M", "hombre": "M", "h": "M"},
}


def entender(clave: str, escrito: str):
    """El valor que se guarda. Da ValueError con la explicación si no se entiende; vacío da None."""
    escrito = " ".join(escrito.split())
    if not escrito:
        return None
    limpio = sin_tildes(escrito)
    if clave in ("nacimiento", "p_inicio", "p_fin"):
        dia = fecha_de(escrito)
        if clave == "nacimiento" and not date(1900, 1, 1) <= dia <= date.today():
            raise ValueError(f"La fecha «{escrito}» no puede ser de nacimiento")
        return dia.isoformat()
    if clave == "sexo":
        if limpio not in _SINONIMOS[clave]:
            raise ValueError(f"El sexo «{escrito}» no se entiende: escriba Mujer u Hombre")
        return _SINONIMOS[clave][limpio]
    if clave == "p_estado":
        estado = _SINONIMOS[clave].get(limpio, limpio)
        if estado not in ESTADOS:
            raise ValueError(f"El estado «{escrito}» debe ser Graduado, Finalizado o Retirado")
        return estado
    if clave == "comunidad_linguistica":
        letras = lambda t: re.sub(r"[^a-z]", "", sin_tildes(t))  # noqa: E731
        numero = int(escrito) if escrito.isdigit() else next((n for n, c in catalogos.COMUNIDADES_LINGUISTICAS.items() if letras(c) == letras(escrito)), None)
        if numero not in catalogos.COMUNIDADES_LINGUISTICAS:
            raise ValueError(f"La comunidad «{escrito}» no está en el catálogo")
        return numero
    if clave == "p_anio":
        if not re.fullmatch(r"(19|20)\d\d", escrito) or not 1990 <= int(escrito) <= date.today().year + 1:
            raise ValueError(f"El año «{escrito}» no es válido")
        return int(escrito)
    if clave == "p_nota":
        nota = float(escrito.replace(",", ".")) if re.fullmatch(r"\d+([.,]\d+)?", escrito) else -1
        if not 0 <= nota <= 100:
            raise ValueError(f"La nota «{escrito}» debe ser un número de 0 a 100")
        return nota
    if clave in ("hijos", "dependientes"):
        if not escrito.isdigit() or int(escrito) > 30:
            raise ValueError(f"«{escrito}» debe ser un número")
        return int(escrito)
    if clave == "en_grupo_whatsapp":
        if limpio not in ("si", "no", "x"):
            raise ValueError(f"«{escrito}» debe ser Sí o No")
        return int(limpio != "no")
    if clave in ("municipio", "nacimiento_municipio"):
        return lugares.municipio_bien_escrito(escrito)
    # Lo que está en su catálogo se guarda como dice el catálogo; lo demás, como se escribió.
    return next((o for o in POR_CLAVE[clave].opciones if sin_tildes(o) == limpio), escrito)


def mostrar(clave: str, valor) -> str:
    """Al revés que «entender»: cómo se ve en la tabla un valor guardado."""
    if valor is None or valor == "":
        return ""
    if clave in ("nacimiento", "p_inicio", "p_fin"):
        return f"{date.fromisoformat(valor):%d/%m/%Y}"
    if clave == "sexo":
        return SEXOS.get(valor, "")
    if clave == "p_estado":
        return ESTADOS[valor]
    if clave == "comunidad_linguistica":
        return catalogos.COMUNIDADES_LINGUISTICAS.get(valor, "")
    if clave == "p_nota":
        return f"{valor:g}"
    if clave == "en_grupo_whatsapp":
        return "Sí" if valor else ""
    return str(valor)


def aviso_del_documento(numero: str) -> str:
    limpio = limpiar_documento(numero)
    return "Revise el DPI: tiene una cifra equivocada o le falta alguna" if limpio and not cui_correcto(limpio) else ""


def son_iguales(clave: str, uno, otro) -> bool:
    """Si dos valores dicen lo mismo. No cuentan tildes, mayúsculas ni guiones."""
    if clave in DOCUMENTOS:
        return limpiar_documento(str(uno)) == limpiar_documento(str(otro))
    if clave in ("telefono", "encargado_telefono"):
        cifras = [re.sub(r"\D", "", str(x)).removeprefix("502") for x in (uno, otro)]
        return cifras[0] == cifras[1]
    return sin_tildes(str(uno)) == sin_tildes(str(otro))


def juntar_textos(antes: str | None, nuevo: str | None) -> str:
    """Las observaciones no se comparan: lo nuevo se agrega en otro renglón, si todavía no estaba."""
    antes, nuevo = (antes or "").strip(), (nuevo or "").strip()
    return antes if not nuevo or sin_tildes(nuevo) in sin_tildes(antes) else f"{antes}\n{nuevo}".strip()

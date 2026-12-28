"""Lectura y escritura de personas, con su historial de cambios."""

from dataclasses import dataclass
from datetime import date

from cmc.datos import etiquetas
from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.datos.consultas import nombre_para_lista, para_ordenar
from cmc.reglas.personas import Coincidencia, DatosPersona, comparar, limpiar_documento, sin_tildes

# Datos que se escriben en la ficha y el nombre con que se muestran en el historial.
CAMPOS = {
    "nombres": "Nombres", "apellidos": "Apellidos", "apellido_casada": "Apellido de casada",
    "nacimiento": "Fecha de nacimiento", "sexo": "Sexo", "nacionalidad": "Nacionalidad",
    "etnia": "Etnia", "comunidad_linguistica": "Comunidad lingüística",
    "telefono": "Teléfono", "correo": "Correo", "en_grupo_whatsapp": "Grupo de WhatsApp",
    "departamento": "Departamento", "municipio": "Municipio", "direccion": "Dirección",
    "encargado": "Encargado u otro contacto", "encargado_es": "Quién es el encargado", "encargado_telefono": "Teléfono del encargado u otro contacto",
    "observaciones": "Observaciones",
    "estudia": "Estudia en educación ordinaria", "grado": "Grado que estudia", "establecimiento": "Establecimiento educativo",
    "grado_aprobado": "Último grado aprobado",
    # Solo para la ficha de inscripción del Ministerio.
    "area": "Área donde vive", "nacimiento_departamento": "Departamento de nacimiento",
    "nacimiento_municipio": "Municipio de nacimiento", "nacimiento_direccion": "Lugar de nacimiento",
    "lateralidad": "Lateralidad", "estado_civil": "Estado civil", "escolaridad": "Último nivel de escolaridad",
    "hijos": "Número de hijos", "dependientes": "Personas dependientes", "gestacion": "Estado de gestación",
    "discapacidad": "Discapacidad o necesidad especial",
    "situacion_laboral": "Situación laboral, últimos 6 meses", "actividad_laboral": "Actividad laboral",
    "salario": "Salario promedio", "cambio_residencia": "Cambió de residencia, últimos 3 años",
    "cambio_pais": "País anterior", "cambio_departamento": "Departamento anterior",
    "cambio_municipio": "Municipio anterior", "cambio_razon": "Razón del cambio",
}


@dataclass(frozen=True)
class PersonaEnLista:
    id: str
    nombre: str
    nacimiento: date | None
    documento: str
    municipio: str
    grupos: str
    anulada: bool
    motivo: str      # por qué se anuló; vacío si está en uso
    sexo: str | None
    departamento: str
    nacionalidad: str
    etnia: str
    comunidad: int | None
    en_whatsapp: bool
    direccion: str
    telefonos: tuple[str, ...]   # el suyo y el de su encargado, solo cifras
    con_telefono: bool
    con_contacto: bool
    registrada: str              # momento en que se registró
    inscrita: str                # momento de su última inscripción; vacío si no tiene
    # Grupos por los que ha pasado: programa, grupo y si todavía sigue en él.
    pasos: tuple[tuple[str, str, bool], ...]
    # De años anteriores: cómo terminó en cada curso y si algo está por revisar.
    anteriores: tuple[tuple[str, bool], ...] = ()
    actividades: frozenset[str] = frozenset()   # aquellas a las que asistió
    etiquetas: tuple[str, ...] = ()

    @property
    def en_varios(self) -> bool:
        """Está hoy en más de un grupo."""
        return len({grupo for _, grupo, sigue in self.pasos if sigue}) > 1


@dataclass(frozen=True)
class Parecida:
    id: str
    nombre: str
    nacimiento: date | None
    caso: Coincidencia


@dataclass(frozen=True)
class CambioHecho:
    id: str
    momento: str
    responsable: str
    accion: str
    tabla: str
    campo: str
    anterior: str | None
    nuevo: str | None
    motivo: str
    lote: str


# --- Leer ------------------------------------------------------------------------------


def buscar(base: BaseDeDatos, texto: str = "", con_anuladas: bool = False) -> list[PersonaEnLista]:
    """Busca por partes del nombre, por documento o por código, sin importar tildes ni orden."""
    documentos: dict[str, list[str]] = {}
    for f in base.filas("SELECT persona_id, numero FROM documento_persona WHERE anulado_en IS NULL ORDER BY tipo"):
        documentos.setdefault(f["persona_id"], []).append(f["numero"])
    pasos: dict[str, list[tuple[str, str, bool]]] = {}
    inscritas: dict[str, str] = {}
    actuales: dict[str, dict[str, tuple[str, str]]] = {}  # persona: {grupo: (nombre, programa)}
    for f in base.filas(
        """SELECT i.persona_id, g.programa_id, pg.grupo_id, pg.hasta IS NULL AS sigue, i.creado_en, g.codigo, pr.nombre
           FROM paso_grupo pg JOIN inscripcion i ON i.id = pg.inscripcion_id JOIN grupo g ON g.id = pg.grupo_id
           JOIN programa pr ON pr.id = g.programa_id
           WHERE pg.anulado_en IS NULL AND i.anulado_en IS NULL ORDER BY i.creado_en"""):
        pasos.setdefault(f["persona_id"], []).append((f["programa_id"], f["grupo_id"], bool(f["sigue"])))
        inscritas[f["persona_id"]] = f["creado_en"]
        if f["sigue"]:
            actuales.setdefault(f["persona_id"], {})[f["grupo_id"]] = (f["codigo"], f["nombre"])
    anteriores: dict[str, list[tuple[str, bool]]] = {}
    for f in base.filas("SELECT persona_id, estado, por_revisar FROM inscripcion WHERE origen IS NOT NULL AND anulado_en IS NULL"):
        anteriores.setdefault(f["persona_id"], []).append((f["estado"], bool(f["por_revisar"])))
    asistio: dict[str, set[str]] = {}
    for f in base.filas("SELECT DISTINCT persona_id, actividad_id FROM actividad_asistente WHERE anulado_en IS NULL"):
        asistio.setdefault(f["persona_id"], set()).add(f["actividad_id"])
    puestas = etiquetas.puestas(base, "persona")
    palabras = sin_tildes(texto).split()
    numero = limpiar_documento(texto)
    encontradas = []
    for f in base.filas("SELECT * FROM persona" + ("" if con_anuladas else " WHERE anulado_en IS NULL")):
        nombre = nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"])
        numeros = documentos.get(f["id"], [])
        partes = sin_tildes(nombre)
        por_numero = len(numero) >= 4 and any(numero in limpiar_documento(n) for n in numeros)
        if all(p in partes for p in palabras) or por_numero:
            encontradas.append(PersonaEnLista(
                f["id"], nombre, _fecha(f["nacimiento"]), numeros[0] if numeros else "",
                f["municipio"] or "", _nombrar_grupos(actuales.get(f["id"], {}).values()), bool(f["anulado_en"]),
                f["anulado_motivo"] or "", f["sexo"], f["departamento"] or "", f["nacionalidad"] or "",
                f["etnia"] or "", f["comunidad_linguistica"], bool(f["en_grupo_whatsapp"]), f["direccion"] or "",
                tuple(t for t in (limpiar_documento(f[c] or "") for c in ("telefono", "encargado_telefono")) if t),
                bool(f["telefono"]), bool(f["encargado"] and f["encargado_telefono"]), f["creado_en"],
                inscritas.get(f["id"], ""), tuple(pasos.get(f["id"], ())), tuple(anteriores.get(f["id"], ())),
                frozenset(asistio.get(f["id"], ())), puestas.get(f["id"], ())))
    return sorted(encontradas, key=lambda p: para_ordenar(p.nombre))


def _nombrar_grupos(grupos) -> str:
    """«L1, M2»; si son de programas distintos, también dice de cuál es cada uno."""
    varios = len({programa for _, programa in grupos}) > 1
    return ", ".join(sorted(f"{codigo} de {programa}" if varios else codigo for codigo, programa in grupos))


def leer(base: BaseDeDatos, persona_id: str) -> dict:
    """Todos los datos de la ficha, más «documentos», «anulado_en» y «unida_a»."""
    persona = dict(base.fila("SELECT * FROM persona WHERE id = ?", (persona_id,)))
    persona["documentos"] = {
        f["tipo"]: f["numero"] for f in base.filas(
            """SELECT tipo, numero FROM documento_persona
               WHERE persona_id = ? AND anulado_en IS NULL ORDER BY creado_en DESC""", (persona_id,))}
    return persona


def trayectoria(base: BaseDeDatos, persona_id: str) -> list[dict]:
    """Inscripciones de la persona, con los grupos por los que pasó en cada una."""
    pasos: dict[str, list[str]] = {}
    for f in base.filas(
        """SELECT pg.inscripcion_id, g.codigo, pg.desde, pg.hasta FROM paso_grupo pg
           JOIN grupo g ON g.id = pg.grupo_id JOIN inscripcion i ON i.id = pg.inscripcion_id
           WHERE i.persona_id = ? AND pg.anulado_en IS NULL ORDER BY pg.desde""", (persona_id,)):
        hasta = f"hasta {fecha_corta(f['hasta'])}" if f["hasta"] else "sigue"
        pasos.setdefault(f["inscripcion_id"], []).append(f"{f['codigo']} (desde {fecha_corta(f['desde'])}, {hasta})")
    return [
        {**dict(f), "grupos": "; ".join(pasos.get(f["id"], [])) or f["grupo_anterior"] or ""} for f in base.filas(
            """SELECT i.id, p.nombre AS periodo, pr.nombre AS programa, o.nombre AS oficial, c.nombre AS cursado, i.estado,
                      i.nota, i.grupo_anterior, i.origen, i.por_revisar, i.grado, i.establecimiento, i.fecha
               FROM inscripcion i JOIN periodo p ON p.id = i.periodo_id
               JOIN curso o ON o.id = i.curso_oficial_id JOIN curso c ON c.id = i.curso_cursado_id
               JOIN programa pr ON pr.id = c.programa_id
               WHERE i.persona_id = ? AND i.anulado_en IS NULL ORDER BY p.anio DESC""", (persona_id,))]


def proyectos(base: BaseDeDatos, persona_id: str) -> list[str]:
    """Los proyectos en que tiene una inscripción."""
    return [f["programa_id"] for f in base.filas(
        """SELECT DISTINCT c.programa_id FROM inscripcion i JOIN curso c ON c.id = i.curso_cursado_id
           WHERE i.persona_id = ? AND i.anulado_en IS NULL""", (persona_id,))]


def historial(base: BaseDeDatos, persona_id: str) -> list[CambioHecho]:
    return [
        CambioHecho(f["id"], f["momento"], f["responsable"] or "Sin nombre", f["accion"], f["tabla"], f["campo"],
                    f["anterior"], f["nuevo"], f["motivo"] or "", f["lote"])
        for f in base.filas(
            """SELECT c.*, coalesce(correcto.nombre, r.nombre) AS responsable
               FROM cambio c LEFT JOIN responsable r ON r.id = c.responsable_id
               LEFT JOIN responsable correcto ON correcto.id = r.unida_a
               WHERE c.persona_id = ? ORDER BY c.momento DESC, c.rowid DESC""", (persona_id,))]


def valores_usados(base: BaseDeDatos, campo: str) -> list[str]:
    """Lo que ya se escribió en ese campo, para ofrecerlo y no escribirlo de dos maneras."""
    if campo not in CAMPOS:
        raise ValueError(campo)
    filas = base.filas(f"""SELECT {campo} AS v FROM persona WHERE trim(coalesce({campo}, '')) <> ''
                           GROUP BY {campo} ORDER BY COUNT(*) DESC, {campo}""")
    return [f["v"] for f in filas]


def parecidas(base: BaseDeDatos, datos: DatosPersona, sin_contar: str | None = None) -> list[Parecida]:
    """Personas ya registradas que podrían ser la misma, primero las más seguras."""
    documentos: dict[str, dict[str, str]] = {}
    for f in base.filas("SELECT persona_id, tipo, numero FROM documento_persona WHERE anulado_en IS NULL"):
        documentos.setdefault(f["persona_id"], {})[f["tipo"]] = f["numero"]
    halladas = []
    for f in base.filas("SELECT * FROM persona WHERE anulado_en IS NULL AND id IS NOT ?", (sin_contar,)):
        otra = DatosPersona(f["nombres"], f["apellidos"], _fecha(f["nacimiento"]), documentos.get(f["id"], {}))
        caso = comparar(datos, otra)
        if caso:
            nombre = nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"])
            halladas.append(Parecida(f["id"], nombre, otra.nacimiento, caso))
    return sorted(halladas, key=lambda p: (list(Coincidencia).index(p.caso), para_ordenar(p.nombre)))


# --- Escribir ----------------------------------------------------------------------------


def guardar(base: BaseDeDatos, persona_id: str | None, datos: dict, documentos: dict[str, str],
            motivo: str = "") -> str:
    """Crea o corrige una persona. Todo queda en el historial."""
    lote = nuevo_id()
    datos = {campo: _vacio_a_nada(datos.get(campo)) for campo in CAMPOS if campo in datos}
    with base.transaccion():
        if persona_id is None:
            persona_id = base.insertar("persona", **datos)
            base.anotar_cambio("persona", persona_id, "", None, None,
                               accion="crear", lote=lote, persona_id=persona_id)
        else:
            base.modificar("persona", persona_id, datos, accion="corregir", lote=lote,
                           persona_id=persona_id, motivo=motivo or None)
        for tipo, numero in documentos.items():
            _guardar_documento(base, persona_id, tipo, numero.strip(), lote, motivo)
    return persona_id


def completar(base: BaseDeDatos, persona_id: str, datos: dict, documentos: dict[str, str], motivo: str) -> bool:
    """Agrega solo lo que la ficha no tiene. Lo que ya está escrito nunca se cambia."""
    actual = leer(base, persona_id)
    datos = {c: v for c, v in datos.items() if v and not actual[c]}
    documentos = {t: n for t, n in documentos.items() if t not in actual["documentos"]}
    if datos or documentos:
        guardar(base, persona_id, datos, documentos, motivo=motivo)
    return bool(datos or documentos)


def _guardar_documento(base, persona_id, tipo, numero, lote, motivo, accion="corregir") -> None:
    actual = base.fila(
        """SELECT id, numero FROM documento_persona WHERE persona_id = ? AND tipo = ? AND anulado_en IS NULL
           ORDER BY creado_en DESC""", (persona_id, tipo))
    comun = {"accion": accion, "lote": lote, "persona_id": persona_id, "motivo": motivo or None}
    if actual and not numero:
        base.modificar("documento_persona", actual["id"],
                       {"anulado_en": ahora(), "anulado_motivo": "Se quitó de la ficha"}, **comun)
    elif actual:
        base.modificar("documento_persona", actual["id"], {"numero": numero}, **comun)
    elif numero:
        nuevo = base.insertar("documento_persona", persona_id=persona_id, tipo=tipo, numero=numero)
        base.anotar_cambio("documento_persona", nuevo, "numero", None, numero, **comun)


def volver_a(base: BaseDeDatos, cambio: CambioHecho) -> None:
    """Recupera el valor que tenía un dato antes de un cambio. También queda en el historial."""
    f = base.fila("SELECT * FROM cambio WHERE id = ?", (cambio.id,))
    with base.transaccion():
        base.modificar(f["tabla"], f["registro_id"], {f["campo"]: f["anterior"]}, accion="recuperar",
                       lote=nuevo_id(), persona_id=f["persona_id"])


def anular(base: BaseDeDatos, persona_id: str, motivo: str) -> None:
    with base.transaccion():
        base.modificar("persona", persona_id, {"anulado_en": ahora(), "anulado_motivo": motivo},
                       accion="anular", lote=nuevo_id(), persona_id=persona_id, motivo=motivo)


def reactivar(base: BaseDeDatos, persona_id: str) -> None:
    """Devuelve una persona anulada. Si se había unido a otra, deshace la unión completa."""
    union = base.fila("""SELECT lote FROM cambio WHERE registro_id = ? AND tabla = 'persona' AND accion = 'unir'
                         AND campo = 'unida_a' ORDER BY momento DESC, rowid DESC""", (persona_id,))
    unida = base.fila("SELECT unida_a FROM persona WHERE id = ?", (persona_id,))["unida_a"]
    lote = nuevo_id()
    with base.transaccion():
        if unida and union:
            for c in base.filas("SELECT * FROM cambio WHERE lote = ? AND accion = 'unir' ORDER BY rowid DESC",
                                (union["lote"],)):
                if c["tabla"] == "documento_persona" and c["campo"] == "numero" and c["anterior"] is None:
                    # Este documento se escribió al unir; antes no existía.
                    base.modificar("documento_persona", c["registro_id"],
                                   {"anulado_en": ahora(), "anulado_motivo": "Se deshizo la unión"},
                                   accion="separar", lote=lote, persona_id=c["persona_id"])
                    continue
                actual = base.fila(f"SELECT {c['campo']} AS v FROM {c['tabla']} WHERE id = ?", (c["registro_id"],))
                if _texto(actual["v"]) == c["nuevo"]:  # si alguien lo cambió después, se respeta
                    base.modificar(c["tabla"], c["registro_id"], {c["campo"]: c["anterior"]},
                                   accion="separar", lote=lote, persona_id=c["persona_id"])
        else:
            base.modificar("persona", persona_id, {"anulado_en": None, "anulado_motivo": None},
                           accion="reactivar", lote=lote, persona_id=persona_id)


def unir(base: BaseDeDatos, queda: str, repetida: str, datos: dict | None = None,
         documentos: dict[str, str] | None = None) -> None:
    """Une dos registros de la misma persona.

    «datos» y «documentos» son los elegidos al comparar; sin ellos, «queda» conserva los
    suyos. También recibe las inscripciones de la repetida y los datos que le falten.
    La repetida no se borra: queda anulada y la unión se puede deshacer.
    """
    if queda == repetida:
        raise ValueError("Es la misma ficha.")
    lote = nuevo_id()
    comun = {"accion": "unir", "lote": lote}
    una, otra = leer(base, queda), leer(base, repetida)
    with base.transaccion():
        finales = {c: otra[c] for c in CAMPOS if una[c] in (None, "") and otra[c] not in (None, "")}
        finales |= {c: _vacio_a_nada(v) for c, v in (datos or {}).items()}
        base.modificar("persona", queda, finales, persona_id=queda, **comun)
        for f in base.filas("SELECT id FROM inscripcion WHERE persona_id = ?", (repetida,)):
            base.modificar("inscripcion", f["id"], {"persona_id": queda}, persona_id=queda, **comun)
        for f in base.filas("SELECT id FROM actividad_asistente WHERE persona_id = ?", (repetida,)):
            base.modificar("actividad_asistente", f["id"], {"persona_id": queda}, persona_id=queda, **comun)
        suyas = {f["sesion_id"]: f for f in base.filas("SELECT * FROM asistencia WHERE persona_id = ?", (queda,))}
        for f in base.filas("SELECT * FROM asistencia WHERE persona_id = ? AND marca IS NOT NULL", (repetida,)):
            if propia := suyas.get(f["sesion_id"]):   # si con una de las dos fichas consta que llegó, llegó
                base.modificar("asistencia", propia["id"], {"marca": "presente" if "presente" in (f["marca"], propia["marca"]) else propia["marca"] or f["marca"]},
                               persona_id=queda, **comun)
            else:
                base.modificar("asistencia", f["id"], {"persona_id": queda}, persona_id=queda, **comun)
        for f in base.filas("SELECT id FROM curso_externo WHERE persona_id = ?", (repetida,)):
            base.modificar("curso_externo", f["id"], {"persona_id": queda}, persona_id=queda, **comun)
        for f in base.filas("SELECT id, tipo FROM documento_persona WHERE persona_id = ? AND anulado_en IS NULL",
                            (repetida,)):
            if f["tipo"] not in una["documentos"]:
                base.modificar("documento_persona", f["id"], {"persona_id": queda}, persona_id=queda, **comun)
        for tipo, numero in (documentos or {}).items():
            if numero.strip():
                _guardar_documento(base, queda, tipo, numero.strip(), lote, "", accion="unir")
        base.ejecutar("""INSERT OR IGNORE INTO documento_enlace SELECT documento_id, tabla, ?, creado_en FROM documento_enlace
                         WHERE tabla = 'persona' AND registro_id = ?""", (queda, repetida))
        etiquetas.cambiar_varias(base, "persona", [queda], agregar=etiquetas.de(base, "persona", repetida))
        base.modificar("persona", repetida,
                       {"unida_a": queda, "anulado_en": ahora(), "anulado_motivo": "Ficha repetida"},
                       persona_id=repetida, **comun)


def _vacio_a_nada(valor):
    """Un campo vacío se guarda como «sin dato»; el texto, sin espacios de más."""
    if isinstance(valor, str):
        valor = "\n".join(" ".join(linea.split()) for linea in valor.strip().splitlines())
    return None if valor == "" else valor


def _fecha(valor: str | None) -> date | None:
    return date.fromisoformat(valor) if valor else None


def fecha_corta(valor: str | date | None) -> str:
    if not valor:
        return ""
    dia = date.fromisoformat(valor[:10]) if isinstance(valor, str) else valor
    return f"{dia:%d/%m/%Y}"


def _texto(valor) -> str | None:
    """El historial guarda todo como texto, también los números."""
    return None if valor is None else str(valor)

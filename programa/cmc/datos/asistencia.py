"""Las sesiones de un grupo y quién asistió a cada una.

Las fechas salen del día del grupo; una sesión se guarda solo cuando se anota algo en ella. Un feriado no la impide:
se puede registrar igual, y también se puede agregar una sesión en cualquier otra fecha.
"""

from dataclasses import dataclass, field
from datetime import date

from cmc.datos import feriados
from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.datos.consultas import Grupo, grupos, nombre_para_lista, para_ordenar, quienes_estuvieron
from cmc.reglas import calendario

MARCAS = {"presente": "X", "ausente": "A", "permiso": "P"}
NOMBRES = {"presente": "Asistió", "ausente": "Faltó", "permiso": "Permiso"}


@dataclass(frozen=True)
class Sesion:
    fecha: date
    id: str = ""                 # vacío: todavía no se ha anotado nada en ella
    suspendida: bool = False
    motivo: str = ""
    tema: str = ""
    observaciones: str = ""
    feriado: str = ""
    extra: bool = False          # no cae en el día del grupo


def sesiones(base: BaseDeDatos, grupo: Grupo, desde: date, hasta: date) -> list[Sesion]:
    """Las que tocan por su horario y las que se agregaron, por fecha."""
    habituales = set(calendario.clases_entre(grupo.dia_semana, max(desde, grupo.inicio), min(hasta, grupo.fin)))
    guardadas = {date.fromisoformat(f["fecha"]): f for f in base.filas(
        "SELECT * FROM sesion WHERE grupo_id = ? AND fecha BETWEEN ? AND ? AND anulado_en IS NULL", (grupo.id, desde.isoformat(), hasta.isoformat()))}
    especiales = feriados.entre(base, desde, hasta)
    lista = []
    for dia in sorted(habituales | guardadas.keys()):
        f, comunes = guardadas.get(dia), {"feriado": especiales.get(dia, ""), "extra": dia not in habituales}
        lista.append(Sesion(dia, **comunes) if f is None else Sesion(
            dia, f["id"], f["estado"] == "suspendida", f["motivo"] or "", f["tema"] or "", f["observaciones"] or "", **comunes))
    return lista


def personas(base: BaseDeDatos, grupo_id: str, desde: date, hasta: date) -> list[tuple[str, str]]:
    """Identificador y nombre de quienes estuvieron inscritos en esas fechas y de quienes tienen algo anotado."""
    filas = base.filas(
        """SELECT DISTINCT pe.id, pe.nombres, pe.apellidos, pe.apellido_casada FROM persona pe WHERE pe.anulado_en IS NULL AND (
               pe.id IN (SELECT i.persona_id FROM paso_grupo pg JOIN inscripcion i ON i.id = pg.inscripcion_id AND i.anulado_en IS NULL
                         WHERE pg.grupo_id = :grupo AND pg.anulado_en IS NULL AND pg.desde <= :hasta AND (pg.hasta IS NULL OR pg.hasta >= :desde))
               OR pe.id IN (SELECT a.persona_id FROM asistencia a JOIN sesion s ON s.id = a.sesion_id AND s.anulado_en IS NULL
                            WHERE s.grupo_id = :grupo AND s.fecha BETWEEN :desde AND :hasta AND a.marca IS NOT NULL))""",
        {"grupo": grupo_id, "desde": desde.isoformat(), "hasta": hasta.isoformat()})
    return sorted(((f["id"], nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"])) for f in filas), key=lambda p: para_ordenar(p[1]))


def marcas(base: BaseDeDatos, grupo_id: str, desde: date, hasta: date) -> dict[tuple[date, str], str]:
    """Lo anotado, por fecha y persona. Lo de una sesión suspendida no cuenta, aunque se conserva."""
    return {(date.fromisoformat(f["fecha"]), f["persona_id"]): f["marca"] for f in base.filas(
        """SELECT s.fecha, a.persona_id, a.marca FROM asistencia a JOIN sesion s ON s.id = a.sesion_id
           WHERE s.grupo_id = ? AND s.fecha BETWEEN ? AND ? AND s.anulado_en IS NULL AND s.estado = 'normal' AND a.marca IS NOT NULL""",
        (grupo_id, desde.isoformat(), hasta.isoformat()))}


def marcar(base: BaseDeDatos, grupo_id: str, fecha: date, nuevas: dict[str, str | None]) -> None:
    """«nuevas»: persona y su marca, de MARCAS, o None para dejarla sin anotar."""
    with base.transaccion():
        sesion_id, lote = _sesion(base, grupo_id, fecha), nuevo_id()
        antes = {f["persona_id"]: f for f in base.filas("SELECT * FROM asistencia WHERE sesion_id = ?", (sesion_id,))}
        for persona_id, marca in nuevas.items():
            if f := antes.get(persona_id):
                base.modificar("asistencia", f["id"], {"marca": marca}, accion="corregir", lote=lote, persona_id=persona_id)
            elif marca:
                base.insertar("asistencia", sesion_id=sesion_id, persona_id=persona_id, marca=marca)


def _sesion(base: BaseDeDatos, grupo_id: str, fecha: date) -> str:
    """La de ese día. Si no existe, la crea; si se había quitado, la regresa."""
    f = base.fila("SELECT id, anulado_en FROM sesion WHERE grupo_id = ? AND fecha = ?", (grupo_id, fecha.isoformat()))
    if f is None:
        return base.insertar("sesion", grupo_id=grupo_id, fecha=fecha.isoformat())
    if f["anulado_en"]:
        base.modificar("sesion", f["id"], {"anulado_en": None, "anulado_motivo": None}, accion="reactivar", lote=nuevo_id())
    return f["id"]


def anotar(base: BaseDeDatos, grupo_id: str, fecha: date, **datos) -> str:
    """Guarda el tema, las observaciones o que no hubo sesión. Con solo la fecha, agrega una."""
    with base.transaccion():
        sesion_id = _sesion(base, grupo_id, fecha)
        limpios = {c: v if c == "estado" else (v or "").strip() or None for c, v in datos.items()}
        base.modificar("sesion", sesion_id, limpios, accion="corregir", lote=nuevo_id())
        return sesion_id


def quitar(base: BaseDeDatos, sesion_id: str) -> None:
    """Para una que se agregó por error. Lo anotado en ella se conserva, por si se vuelve a agregar."""
    with base.transaccion():
        base.modificar("sesion", sesion_id, {"anulado_en": ahora(), "anulado_motivo": "Se quitó"}, accion="quitar", lote=nuevo_id())


def para_la_planilla(base: BaseDeDatos, grupo: Grupo, desde: date, hasta: date) -> tuple[dict[str, dict[int, str]], int]:
    """Por persona, en qué semanas de la planilla asistió, y cuántas sesiones ya no cupieron en sus cinco columnas.

    La que se suspendió conserva su columna vacía, para que las demás queden en su semana, salvo que haga falta el lugar.
    """
    todas = sesiones(base, grupo, desde, hasta)
    anotado = marcas(base, grupo.id, desde, hasta)
    con_algo = {dia for (dia, _), marca in anotado.items() if marca == "presente"}
    while len(todas) > 5 and (sobra := next((s for s in todas if s.suspendida or (s.extra and s.fecha not in con_algo)), None)):
        todas.remove(sobra)
    semana = {s.fecha: n for n, s in enumerate(todas[:5])}
    hechas: dict[str, dict[int, str]] = {}
    for (dia, persona), marca in anotado.items():
        if marca == "presente" and dia in semana:
            hechas.setdefault(persona, {})[semana[dia]] = MARCAS[marca]
    return hechas, sum(s.fecha in con_algo for s in todas[5:])


# --- Lo que de verdad ocurrió, para los informes ---


@dataclass
class Ocurrido:
    grupos: list[Grupo] = field(default_factory=list)         # los que tuvieron al menos una sesión con alguien
    sin_sesiones: list[Grupo] = field(default_factory=list)   # tocaban en esas fechas, pero no llegó nadie
    personas: int = 0
    por_inscripcion: list[str] = field(default_factory=list)  # proyectos sin asistencia registrada: se cuenta a los inscritos


def ocurrido(base: BaseDeDatos, proyectos: list, desde: date, hasta: date) -> Ocurrido:
    """Cuenta a quien asistió al menos una vez y a los grupos que se reunieron.

    De un proyecto que no ha registrado ninguna asistencia en esas fechas no se sabe: se cuentan sus grupos con horario y sus inscritos.
    """
    todo, distintas, inscritos = Ocurrido(), set(), []
    for p in proyectos:
        if not p.usa("grupos"):
            continue
        tocaban = {g.id: g for anio in range(desde.year, hasta.year + 1) for g in grupos(base, anio, p.id)}
        presentes = base.filas(
            """SELECT DISTINCT s.grupo_id, a.persona_id FROM asistencia a JOIN sesion s ON s.id = a.sesion_id JOIN grupo g ON g.id = s.grupo_id
               JOIN persona pe ON pe.id = a.persona_id AND pe.anulado_en IS NULL
               WHERE g.programa_id = ? AND g.anulado_en IS NULL AND s.fecha BETWEEN ? AND ? AND s.anulado_en IS NULL AND s.estado = 'normal'
                 AND a.marca = 'presente'""", (p.id, desde.isoformat(), hasta.isoformat())) if p.usa("asistencia") else []
        con_horario = [g for g in tocaban.values() if calendario.clases_entre(g.dia_semana, max(desde, g.inicio), min(hasta, g.fin))]
        if presentes:
            reunidos = {f["grupo_id"] for f in presentes}
            distintas |= {f["persona_id"] for f in presentes}
            todo.grupos += [g for g in tocaban.values() if g.id in reunidos]
            todo.sin_sesiones += [g for g in con_horario if g.id not in reunidos]
        else:
            todo.grupos += con_horario
            inscritos.append(p.id)
            if con_horario and p.usa("asistencia"):
                todo.por_inscripcion.append(p.nombre)
    todo.personas = len(distintas | quienes_estuvieron(base, desde, hasta, inscritos))
    return todo


def dicho(o: Ocurrido) -> str:
    """Lo que hay que saber de esas cantidades antes de crear el informe."""
    partes = []
    if o.sin_sesiones:
        partes.append("No se cuentan estos grupos, porque no tienen a nadie con asistencia en esas fechas: "
                      f"{calendario.unir_en_frase([g.codigo for g in o.sin_sesiones])}.")
    if o.por_inscripcion:
        partes.append(f"Todavía no hay asistencia registrada en {calendario.unir_en_frase(o.por_inscripcion)}: se cuenta a todas las personas inscritas. "
                      "Al registrarla en «Asistencia», solo se cuenta a quienes llegaron al menos una vez.")
    return " ".join(partes)


def de_persona(base: BaseDeDatos, persona_id: str) -> list[tuple[str, str, int, int, int]]:
    """Proyecto, grupo y cuántas veces asistió, faltó y tuvo permiso."""
    return [tuple(f) for f in base.filas(
        """SELECT p.nombre, g.codigo, SUM(a.marca = 'presente'), SUM(a.marca = 'ausente'), SUM(a.marca = 'permiso')
           FROM asistencia a JOIN sesion s ON s.id = a.sesion_id AND s.anulado_en IS NULL AND s.estado = 'normal'
           JOIN grupo g ON g.id = s.grupo_id JOIN programa p ON p.id = g.programa_id
           WHERE a.persona_id = ? AND a.marca IS NOT NULL GROUP BY g.id ORDER BY MAX(s.fecha) DESC""", (persona_id,))]

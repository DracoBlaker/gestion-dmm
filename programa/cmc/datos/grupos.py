"""Grupos de un programa y las personas inscritas en ellos."""

from datetime import date, timedelta

from cmc.datos import consultas
from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.reglas.requisitos import Edad, Parametros, revisar_edad


class YaInscrita(Exception):
    """La persona ya está en ese mismo grupo."""


class EdadNoPermitida(Exception):
    """La persona no cumple la edad del programa ni con el margen."""


def guardar(base: BaseDeDatos, grupo_id: str | None, anio: int, datos: dict) -> str:
    """Crea o cambia un grupo. «datos» son columnas de la tabla grupo."""
    with base.transaccion():
        # Un grupo que ya existe conserva su año, aunque se cambie viéndolo en el siguiente.
        periodo = base.fila("SELECT periodo_id FROM grupo WHERE id = ?", (grupo_id,))[0] if grupo_id else _periodo(base, anio)
        repetido = base.fila(
            "SELECT id FROM grupo WHERE periodo_id = ? AND programa_id = ? AND codigo = ? AND id IS NOT ?",
            (periodo, base.programa_id, datos["codigo"], grupo_id))
        if repetido:
            raise ValueError(f"Ya hay un grupo «{datos['codigo']}» en {anio}.")
        if grupo_id:
            base.modificar("grupo", grupo_id, datos, accion="corregir", lote=nuevo_id())
            return grupo_id
        return base.insertar("grupo", periodo_id=periodo, programa_id=base.programa_id, **datos)


def _periodo(base, anio: int) -> str:
    """El período de ese año. Si no existe, lo crea de enero a diciembre."""
    fila = base.fila("SELECT id FROM periodo WHERE anio = ? AND anulado_en IS NULL ORDER BY rowid", (anio,))
    return fila["id"] if fila else base.insertar(
        "periodo", nombre=f"Ciclo {anio}", anio=anio, inicio=f"{anio}-01-01", fin=f"{anio}-12-31")


def inscritos(base: BaseDeDatos, grupo_id: str) -> list[dict]:
    """Personas que están hoy en el grupo, en orden alfabético.

    «hay» dice qué datos tiene su ficha y «ademas», en qué otros grupos está hoy.
    """
    propio = base.fila("SELECT programa_id FROM grupo WHERE id = ?", (grupo_id,))["programa_id"]
    ademas: dict[str, list[str]] = {}
    for f in base.filas(
        """SELECT DISTINCT i.persona_id, g.codigo, g.programa_id, pr.nombre FROM paso_grupo pg
           JOIN inscripcion i ON i.id = pg.inscripcion_id AND i.anulado_en IS NULL
           JOIN grupo g ON g.id = pg.grupo_id JOIN programa pr ON pr.id = g.programa_id
           WHERE pg.hasta IS NULL AND pg.anulado_en IS NULL AND pg.grupo_id <> ? ORDER BY pr.rowid, g.codigo""",
            (grupo_id,)):
        nombre = f["codigo"] if f["programa_id"] == propio else f"{f['codigo']} de {f['nombre']}"
        ademas.setdefault(f["persona_id"], []).append(nombre)
    filas = base.filas(
        """SELECT pe.*, pg.desde, i.creado_en AS inscrita,
                  EXISTS (SELECT 1 FROM documento_persona d WHERE d.persona_id = pe.id AND d.anulado_en IS NULL
                          AND d.tipo <> 'MINEDUC') AS con_documento,
                  (SELECT d.numero FROM documento_persona d WHERE d.persona_id = pe.id AND d.anulado_en IS NULL
                   AND d.tipo = 'MINEDUC' ORDER BY d.creado_en DESC) AS codigo
           FROM paso_grupo pg JOIN inscripcion i ON i.id = pg.inscripcion_id AND i.anulado_en IS NULL
           JOIN persona pe ON pe.id = i.persona_id AND pe.anulado_en IS NULL
           WHERE pg.grupo_id = ? AND pg.hasta IS NULL AND pg.anulado_en IS NULL""", (grupo_id,))
    lista = [{"id": f["id"], "ademas": ", ".join(ademas.get(f["id"], ())), "telefono": f["telefono"] or "", "desde": f["desde"], "inscrita": f["inscrita"], "registrada": f["creado_en"],
              "nacimiento": date.fromisoformat(f["nacimiento"]) if f["nacimiento"] else None,
              "hay": {"documento": f["con_documento"], "nacimiento": f["nacimiento"], "telefono": f["telefono"],
                      "contacto": f["encargado"] and f["encargado_telefono"], "municipio": f["municipio"]},
              "nombres": f["nombres"], "apellidos": f["apellidos"], "codigo": f["codigo"] or "",
              "nombre": consultas.nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"])}
             for f in {f["id"]: f for f in filas}.values()]  # una vez cada persona, aunque se hayan unido dos
    return sorted(lista, key=lambda p: consultas.para_ordenar(p["nombre"]))


def _pasos_actuales(base, persona_id: str, grupo) -> list:
    """En qué grupos está la persona, en el mismo programa y período de ese grupo."""
    return base.filas(
        """SELECT pg.*, g.codigo FROM paso_grupo pg JOIN grupo g ON g.id = pg.grupo_id
           JOIN inscripcion i ON i.id = pg.inscripcion_id
           WHERE i.persona_id = ? AND g.programa_id = ? AND i.periodo_id = ?
             AND pg.hasta IS NULL AND pg.anulado_en IS NULL AND i.anulado_en IS NULL ORDER BY pg.desde, pg.rowid""",
        (persona_id, grupo["programa_id"], grupo["periodo_id"]))


def otros_grupos(base: BaseDeDatos, persona_id: str, grupo_id: str) -> list[str]:
    """Nombres de los demás grupos del mismo programa y período en que está la persona."""
    grupo = base.fila("SELECT * FROM grupo WHERE id = ?", (grupo_id,))
    return [p["codigo"] for p in _pasos_actuales(base, persona_id, grupo) if p["grupo_id"] != grupo_id]


def inscribir(base: BaseDeDatos, persona_id: str, grupo_id: str, hoy: date) -> None:
    """Inscribe a la persona en el grupo. Puede estar en varios a la vez.

    Si ya está en ese mismo grupo, avisa con YaInscrita. Si no puede por su edad, con
    EdadNoPermitida.
    """
    grupo = base.fila(
        """SELECT g.*, coalesce(g.inicio, p.inicio) AS empieza, p.anio, pr.herramientas, pr.parametros
           FROM grupo g JOIN periodo p ON p.id = g.periodo_id JOIN programa pr ON pr.id = g.programa_id
           WHERE g.id = ?""", (grupo_id,))
    if any(p["grupo_id"] == grupo_id for p in _pasos_actuales(base, persona_id, grupo)):
        raise YaInscrita(grupo["codigo"])
    persona = base.fila("SELECT nacimiento, estudia, grado, establecimiento FROM persona WHERE id = ?", (persona_id,))
    if "edades" in grupo["herramientas"].split(","):
        nacimiento = persona["nacimiento"]
        edad, razon = revisar_edad(Parametros.de_texto(grupo["parametros"]),
                                   date.fromisoformat(nacimiento) if nacimiento else None, grupo["anio"])
        if edad == Edad.NO:
            raise EdadNoPermitida(razon)
    desde = max(hoy.isoformat(), grupo["empieza"])
    with base.transaccion():
        # El curso oficial y el cursado empiezan iguales, según el nivel del grupo.
        curso = base.fila("SELECT id FROM curso WHERE programa_id = ? AND nombre = ?",
                          (grupo["programa_id"], grupo["nivel"]))
        curso_id = curso["id"] if curso else base.insertar(
            "curso", programa_id=grupo["programa_id"], nombre=grupo["nivel"])
        inscripcion = base.insertar(
            "inscripcion", persona_id=persona_id, periodo_id=grupo["periodo_id"], fecha=hoy.isoformat(),
            curso_oficial_id=curso_id, curso_cursado_id=curso_id,
            # Lo que estudiaba ese año queda aquí, aunque después cambie en su ficha.
            grado=persona["grado"], establecimiento=persona["establecimiento"])
        base.insertar("paso_grupo", inscripcion_id=inscripcion, grupo_id=grupo_id, desde=desde)
        _anotar(base, "inscribir", inscripcion, persona_id, f"Grupo {grupo['codigo']}")


def cambiar_de_grupo(base: BaseDeDatos, persona_id: str, grupo_id: str, hoy: date, de: str | None = None) -> tuple[str, str]:
    """Cierra su paso por el grupo «de» y abre uno en este. La historia se conserva.

    Sin «de», cierra los de todos los demás grupos del programa. Devuelve lo que pide «deshacer_cambio».
    """
    grupo = base.fila("SELECT * FROM grupo WHERE id = ?", (grupo_id,))
    pasos = _pasos_actuales(base, persona_id, grupo)
    if any(p["grupo_id"] == grupo_id for p in pasos):
        raise YaInscrita(grupo["codigo"])
    pasos = [p for p in pasos if de in (None, p["grupo_id"])]
    with base.transaccion():
        lote, desde = nuevo_id(), hoy.isoformat()
        for actual in pasos:
            if actual["desde"] >= hoy.isoformat():  # todavía no había empezado en el anterior
                desde = max(desde, actual["desde"])
                base.modificar("paso_grupo", actual["id"],
                               {"anulado_en": ahora(), "anulado_motivo": "Cambió de grupo antes de empezar"},
                               accion="cambiar grupo", lote=lote)
            else:
                base.modificar("paso_grupo", actual["id"], {"hasta": (hoy - timedelta(days=1)).isoformat()},
                               accion="cambiar grupo", lote=lote)
        inscripcion = pasos[0]["inscripcion_id"]
        nuevo = base.insertar("paso_grupo", inscripcion_id=inscripcion, grupo_id=grupo_id, desde=desde)
        _anotar(base, "cambiar grupo", inscripcion, persona_id,
                f"De {', '.join(p['codigo'] for p in pasos)} a {grupo['codigo']}")
    return lote, nuevo


def deshacer_cambio(base: BaseDeDatos, lote: str, nuevo: str) -> bool:
    """La persona regresa al grupo de antes. False si mientras tanto cambió otra vez o se quitó."""
    paso = base.fila("""SELECT pg.*, i.persona_id, i.anulado_en AS sin_inscripcion, g.codigo FROM paso_grupo pg
                        JOIN inscripcion i ON i.id = pg.inscripcion_id JOIN grupo g ON g.id = pg.grupo_id WHERE pg.id = ?""", (nuevo,))
    if paso["hasta"] or paso["anulado_en"] or paso["sin_inscripcion"]:
        return False
    with base.transaccion():
        otro = nuevo_id()
        base.modificar("paso_grupo", nuevo, {"anulado_en": ahora(), "anulado_motivo": "Se deshizo el cambio de grupo"},
                       accion="reponer", lote=otro)
        for c in base.filas("SELECT * FROM cambio WHERE lote = ? AND tabla = 'paso_grupo'", (lote,)):
            base.modificar("paso_grupo", c["registro_id"], {c["campo"]: c["anterior"]}, accion="reponer", lote=otro)
        _anotar(base, "reponer", paso["inscripcion_id"], paso["persona_id"], f"Cambio al grupo {paso['codigo']}")
    return True


def quitar(base: BaseDeDatos, persona_id: str, grupo_id: str, motivo: str) -> str:
    """Anula una inscripción hecha por error. No es un retiro: no cuenta en las planillas. Devuelve cuál fue, por si se deshace."""
    fila = base.fila("""SELECT i.id, g.codigo FROM inscripcion i JOIN paso_grupo pg ON pg.inscripcion_id = i.id
                        JOIN grupo g ON g.id = pg.grupo_id
                        WHERE i.persona_id = ? AND pg.grupo_id = ? AND pg.hasta IS NULL
                          AND pg.anulado_en IS NULL AND i.anulado_en IS NULL""", (persona_id, grupo_id))
    with base.transaccion():
        base.modificar("inscripcion", fila["id"], {"anulado_en": ahora(), "anulado_motivo": motivo},
                       accion="quitar", lote=nuevo_id())
        _anotar(base, "quitar", fila["id"], persona_id, f"Grupo {fila['codigo']}: {motivo}")
    return fila["id"]


def reponer(base: BaseDeDatos, inscripcion_id: str) -> bool:
    """Deshace «quitar». False si mientras tanto se inscribió otra vez a la persona en ese grupo."""
    fila = base.fila("""SELECT i.persona_id, g.* FROM inscripcion i JOIN paso_grupo pg ON pg.inscripcion_id = i.id
                        JOIN grupo g ON g.id = pg.grupo_id WHERE i.id = ? AND pg.hasta IS NULL AND pg.anulado_en IS NULL""", (inscripcion_id,))
    if any(p["grupo_id"] == fila["id"] for p in _pasos_actuales(base, fila["persona_id"], fila)):
        return False
    with base.transaccion():
        base.modificar("inscripcion", inscripcion_id, {"anulado_en": None, "anulado_motivo": None}, accion="reponer", lote=nuevo_id())
        _anotar(base, "reponer", inscripcion_id, fila["persona_id"], f"Grupo {fila['codigo']}")
    return True


def _anotar(base, accion, inscripcion_id, persona_id, detalle) -> None:
    """Una sola línea, fácil de leer, en el historial de la persona."""
    base.anotar_cambio("inscripcion", inscripcion_id, "", None, None, accion=accion, lote=nuevo_id(),
                       persona_id=persona_id, motivo=detalle)

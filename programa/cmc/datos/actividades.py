"""Actividades: crear, cambiar y consultar. Todo lo de una actividad se guarda junto."""

from dataclasses import dataclass, field
from datetime import date, time

from cmc.datos import etiquetas, oficinas
from cmc.datos.base import BaseDeDatos, ahora, nuevo_id
from cmc.datos.consultas import ImagenGuardada, nombre_para_lista, para_ordenar
from cmc.reglas import actividades as reglas
from cmc.reglas.periodos import Periodo, del_mes as periodo_del_mes

CAMPOS = ("programa_id", "oficina_id", "titulo", "descripcion", "forma", "total", "estimada", "reporta", "alimentacion",
          "no_consta", "clase", "planificada", "lugar", "tipo", "informe_id", "recursos", "vehiculo")


@dataclass
class Fecha:
    dia: date
    hasta: date | None = None           # último día, si es un período
    inicio: time | None = None
    fin: time | None = None
    lugar: str = ""                     # vacío = el de la actividad
    personas: int | None = None         # solo si esta fecha tuvo su propia cantidad
    observaciones: str = ""             # por ejemplo, cada cuánto se reunieron
    id: str = field(default_factory=nuevo_id)


@dataclass
class Publico:
    tipo: str
    mujeres: int | None = None
    hombres: int | None = None
    sin_dato: int | None = None
    extranjeras: int | None = None
    extranjeros: int | None = None
    id: str = field(default_factory=nuevo_id)

    @property
    def total(self) -> int:
        return (self.mujeres or 0) + (self.hombres or 0) + (self.sin_dato or 0) + (self.extranjeras or 0) + (self.extranjeros or 0)


@dataclass
class Adjunto:
    """Una foto o una hoja firmada."""

    clase: str
    imagen: ImagenGuardada
    fecha_id: str | None = None
    digitalizada: bool = False
    id: str = field(default_factory=nuevo_id)


@dataclass
class Actividad:
    titulo: str = ""
    descripcion: str = ""
    programa_id: str | None = None
    oficina: str = ""                   # solo si no tiene programa
    forma: str = "cantidad"
    total: int | None = None
    estimada: bool = False
    reporta: str = "lista"
    alimentacion: bool = False          # si se dio alimentación y lleva su planilla
    no_consta: tuple[str, ...] = ()
    fechas: list[Fecha] = field(default_factory=list)
    publicos: list[Publico] = field(default_factory=list)
    asistentes: dict[str, list[str]] = field(default_factory=dict)  # fecha: personas
    grupos: list[str] = field(default_factory=list)
    adjuntos: list[Adjunto] = field(default_factory=list)
    clase: str = "actividad"            # de reglas.CLASES
    planificada: bool = False           # todavía no se ha hecho
    id: str | None = None               # vacío = todavía no se ha guardado
    codigo: str = ""
    lugar: str = ""
    tipo: str = ""                      # de reglas.TIPOS u otro que se escriba
    informe_id: str | None = None       # solo si va en uno distinto del que le corresponde
    etiquetas: tuple[str, ...] = ()
    recursos: str = ""                  # lo que hace falta, para la planificación
    vehiculo: bool = False

    @property
    def personas(self) -> set[str]:
        """Personas distintas de la lista, aunque hayan llegado a varias fechas."""
        return {p for ids in self.asistentes.values() for p in ids}

    @property
    def escrita(self) -> int | None:
        return reglas.cantidad_escrita(self.total, [f.personas for f in self.fechas], [p.total for p in self.publicos])


@dataclass(frozen=True)
class EnLista:
    """Una actividad como se ve en la lista."""

    id: str
    codigo: str
    titulo: str
    programa: str
    desde: date | None
    hasta: date | None
    lugares: str
    personas: int | None
    estimada: bool
    fotos: int
    hojas: int
    faltan: tuple[str, ...]
    anulada: bool
    sitios: tuple[str, ...] = ()                    # cada lugar por separado
    publicos: tuple[str, ...] = ()
    meses: tuple[tuple[int, int], ...] = ()         # año y mes de todas sus fechas
    foto: ImagenGuardada | None = None              # la primera
    dias: tuple[tuple[date, date], ...] = ()        # primer y último día de cada fecha
    clase: str = "actividad"
    planificada: bool = False
    programa_id: str | None = None
    oficina_id: str | None = None                   # la suya o la de su proyecto
    tipo: str = ""
    etiquetas: tuple[str, ...] = ()

    @property
    def estado(self) -> str:
        return reglas.estado(self.anulada, self.planificada, self.hasta, bool(self.faltan), date.today())


# --- Leer --------------------------------------------------------------------------------


def leer(base: BaseDeDatos, actividad_id: str) -> Actividad:
    f = base.fila("""SELECT a.*, o.nombre AS oficina FROM actividad a LEFT JOIN oficina o ON o.id = a.oficina_id
                     WHERE a.id = ?""", (actividad_id,))

    def hijos(tabla, orden="rowid"):
        return base.filas(f"SELECT * FROM {tabla} WHERE actividad_id = ? AND anulado_en IS NULL ORDER BY {orden}",
                          (actividad_id,))

    fechas = [Fecha(date.fromisoformat(h["fecha"]), _dia(h["hasta"]), _hora(h["hora_inicio"]), _hora(h["hora_fin"]),
                    h["lugar"] or "", h["personas"], h["observaciones"] or "", h["id"])
              for h in hijos("actividad_fecha", "fecha, coalesce(hora_inicio, ''), rowid")]
    asistentes: dict[str, list[str]] = {}
    for h in hijos("actividad_asistente"):
        if h["persona_id"] not in asistentes.setdefault(h["fecha_id"], []):  # al unir dos registros puede repetirse
            asistentes[h["fecha_id"]].append(h["persona_id"])
    adjuntos = [
        Adjunto(h["clase"], ImagenGuardada(h["huella"], h["nombre"], h["ruta"]), h["fecha_id"], bool(h["digitalizada"]), h["id"])
        for h in base.filas("""SELECT x.*, a.nombre, a.ruta FROM actividad_archivo x JOIN archivo a ON a.huella = x.huella
                               WHERE x.actividad_id = ? AND x.anulado_en IS NULL ORDER BY x.orden, x.rowid""", (actividad_id,))]
    return Actividad(
        f["titulo"], f["descripcion"] or "", f["programa_id"], f["oficina"] or "", f["forma"], f["total"],
        bool(f["estimada"]), f["reporta"], bool(f["alimentacion"]), tuple(c for c in f["no_consta"].split(",") if c), fechas,
        [Publico(h["tipo"], h["mujeres"], h["hombres"], h["sin_dato"], h["extranjeras"], h["extranjeros"], h["id"]) for h in hijos("actividad_publico")],
        asistentes, [h["grupo_id"] for h in hijos("actividad_grupo")], adjuntos, "actividad" if f["clase"] == "otro" else f["clase"], bool(f["planificada"]), f["id"], f["codigo"],
        # Antes de la 0.15.0 el lugar se escribía solo en las fechas.
        f["lugar"] or next((x.lugar for x in fechas if x.lugar), ""), f["tipo"] or "", f["informe_id"],
        etiquetas.de(base, "actividad", actividad_id), f["recursos"] or "", bool(f["vehiculo"]))


def todas(base: BaseDeDatos, programa_id: str | None = None, con_anuladas: bool = False) -> list[EnLista]:
    """De la más reciente a la más antigua. Con «programa_id», solo las de ese programa."""
    filas = base.filas(
        f"""SELECT a.*, coalesce(p.nombre, o.nombre) AS de, coalesce(p.oficina_id, a.oficina_id) AS de_oficina FROM actividad a
            LEFT JOIN programa p ON p.id = a.programa_id LEFT JOIN oficina o ON o.id = a.oficina_id
            WHERE (? IS NULL OR a.programa_id = ?) {'' if con_anuladas else 'AND a.anulado_en IS NULL'}""",
        (programa_id, programa_id))
    fechas = _por_actividad(base, "SELECT actividad_id, fecha, hasta, lugar, personas FROM actividad_fecha WHERE anulado_en IS NULL ORDER BY fecha")
    asisten = {f[0]: f[1] for f in base.filas(
        "SELECT actividad_id, COUNT(DISTINCT persona_id) FROM actividad_asistente WHERE anulado_en IS NULL GROUP BY actividad_id")}
    fotos = {f["actividad_id"]: ImagenGuardada(f["huella"], f["nombre"], f["ruta"]) for f in base.filas(
        """SELECT x.actividad_id, a.* FROM actividad_archivo x JOIN archivo a ON a.huella = x.huella
           WHERE x.clase = 'foto' AND x.anulado_en IS NULL ORDER BY x.orden DESC, x.rowid DESC""")}  # queda la de menor orden
    desgloses = _por_actividad(base, """SELECT actividad_id, coalesce(mujeres, 0) + coalesce(hombres, 0) + coalesce(sin_dato, 0)
                                               + coalesce(extranjeras, 0) + coalesce(extranjeros, 0), tipo
                                        FROM actividad_publico WHERE anulado_en IS NULL""")
    adjuntos = _por_actividad(base, "SELECT actividad_id, clase FROM actividad_archivo WHERE anulado_en IS NULL")
    puestas = etiquetas.puestas(base, "actividad")
    lista = []
    for f in filas:
        suyas = fechas.get(f["id"], [])
        clases = [a["clase"] for a in adjuntos.get(f["id"], [])]
        lugares = list(dict.fromkeys(s["lugar"] for s in suyas if s["lugar"])) or [f["lugar"]] * bool(f["lugar"])
        en_lista = len(personas_de_los_grupos(base, f["id"])) if f["forma"] == "grupos" else asisten.get(f["id"], 0)
        escrita = reglas.cantidad_escrita(f["total"], [s["personas"] for s in suyas], [d[1] for d in desgloses.get(f["id"], [])])
        personas = reglas.cantidad_reportada(f["forma"], escrita, en_lista, f["reporta"])
        hay = {"descripcion": bool(f["descripcion"]), "fecha": bool(suyas), "lugar": bool(lugares),
               "personas": personas is not None, "comprobante": any(c in ("foto", "asistencia") for c in clases),
               "alimentacion": not f["alimentacion"] or "alimentacion" in clases}
        lista.append(EnLista(
            f["id"], f["codigo"], f["titulo"], f["de"] or "", _dia(suyas[0]["fecha"]) if suyas else None,
            _dia(max(s["hasta"] or s["fecha"] for s in suyas)) if suyas else None, ", ".join(lugares), personas,
            bool(f["estimada"]) and f["forma"] == "cantidad", clases.count("foto"), len(clases) - clases.count("foto"),
            () if f["planificada"] else tuple(reglas.datos_que_faltan(hay, f["no_consta"].split(","), f["tipo"] or "")), bool(f["anulado_en"]),
            tuple(lugares), tuple(dict.fromkeys(d["tipo"] for d in desgloses.get(f["id"], []))), _meses_de(suyas), fotos.get(f["id"]),
            tuple((_dia(s["fecha"]), _dia(s["hasta"] or s["fecha"])) for s in suyas), f["clase"], bool(f["planificada"]),
            f["programa_id"], f["de_oficina"], f["tipo"] or "", puestas.get(f["id"], ())))
    return sorted(lista, key=lambda a: (a.desde is None, a.desde or date.max), reverse=True)


def _meses_de(fechas) -> tuple[tuple[int, int], ...]:
    """Los meses en que hubo algo. Un período cuenta en todos los que abarca."""
    meses = set()
    for f in fechas:
        desde, hasta = date.fromisoformat(f["fecha"]), date.fromisoformat(f["hasta"] or f["fecha"])
        primero, ultimo = desde.year * 12 + desde.month - 1, hasta.year * 12 + hasta.month - 1
        meses |= {(n // 12, n % 12 + 1) for n in range(primero, ultimo + 1)}
    return tuple(sorted(meses))


def copia_de(a: Actividad) -> Actividad:
    """Una actividad nueva con lo que suele repetirse. Las fechas, las personas y los archivos son de cada una."""
    return Actividad(a.titulo, a.descripcion, a.programa_id, a.oficina, a.forma, alimentacion=a.alimentacion,
                     publicos=[Publico(p.tipo) for p in a.publicos], grupos=list(a.grupos), clase=a.clase, planificada=a.planificada, lugar=a.lugar,
                     tipo=a.tipo, informe_id=a.informe_id, etiquetas=a.etiquetas, recursos=a.recursos, vehiculo=a.vehiculo)


def lo_que_hay(base: BaseDeDatos, a: Actividad) -> dict[str, bool]:
    """Cuáles de los datos mínimos tiene la actividad, aunque todavía no se haya guardado."""
    clases = {x.clase for x in a.adjuntos}
    en_lista = len(personas_en_grupos(base, a.grupos, a.fechas)) if a.forma == "grupos" else len(a.personas)
    return {"descripcion": bool(a.descripcion), "fecha": bool(a.fechas), "lugar": bool(a.lugar) or any(f.lugar for f in a.fechas),
            "personas": reglas.cantidad_reportada(a.forma, a.escrita, en_lista, a.reporta) is not None,
            "comprobante": bool(clases & {"foto", "asistencia"}), "alimentacion": not a.alimentacion or "alimentacion" in clases}


@dataclass(frozen=True)
class DelMes:
    """Lo que un informe dice de una actividad: solo sus fechas de ese mes o período."""

    actividad: Actividad
    fechas: list[Fecha]
    personas: int | None
    fotos: list[ImagenGuardada]
    hojas: tuple[str, ...]              # clases de documentos firmados
    firmadas: list[Adjunto]             # las planillas de asistencia y de alimentación
    faltan: tuple[str, ...]


def del_mes(base: BaseDeDatos, programa_id: str, anio: int, mes: int) -> list[DelMes]:
    """Las actividades de un programa que ya se hicieron en un mes, por fecha."""
    return _del_periodo(base, "a.programa_id", programa_id, periodo_del_mes(anio, mes))


def del_informe(base: BaseDeDatos, informe_id: str | None, periodo: Periodo) -> list[DelMes]:
    """Las que van en ese informe: las de sus proyectos, las sueltas de su oficina y las que lo eligieron."""
    from cmc.datos.informes import DE_LA_ACTIVIDAD

    return _del_periodo(base, DE_LA_ACTIVIDAD, informe_id, periodo)


def _del_periodo(base: BaseDeDatos, donde: str, cual: str | None, periodo: Periodo) -> list[DelMes]:
    """«donde» dice de qué se buscan: de un programa o de un informe.

    Una fecha de varios días va en el mes en que empieza. Una de más de un mes va en todos los que abarca.
    """
    ids = base.filas(f"""SELECT DISTINCT a.id FROM actividad a JOIN actividad_fecha f ON f.actividad_id = a.id AND f.anulado_en IS NULL
                        WHERE {donde} = ? AND a.anulado_en IS NULL AND NOT a.planificada AND f.fecha <= ? AND coalesce(f.hasta, f.fecha) >= ?""",
                     (cual, periodo.hasta.isoformat(), periodo.desde.isoformat()))
    halladas = (leer(base, f["id"]) for f in ids)
    return sorted((_en_el_periodo(base, a, periodo) for a in halladas if any(_va_en(f, periodo) for f in a.fechas)),
                  key=lambda d: (d.fechas[0].dia, d.fechas[0].inicio or time(), d.actividad.titulo))


def _va_en(f: Fecha, periodo: Periodo) -> bool:
    if periodo.tiene(f.dia):
        return True
    largo = f.hasta is not None and (f.hasta - f.dia).days > 31
    return largo and f.dia <= periodo.hasta and f.hasta >= periodo.desde


def _en_el_periodo(base, a: Actividad, periodo: Periodo) -> DelMes:
    fechas = [f for f in a.fechas if _va_en(f, periodo)]
    ids = {f.id for f in fechas}
    # Si la actividad sigue en otro mes, el total es de todas sus fechas y aquí no sirve.
    escrita = a.escrita if len(fechas) == len(a.fechas) else reglas.cantidad_escrita(None, [f.personas for f in fechas])
    lista = (personas_en_grupos(base, a.grupos, fechas) if a.forma == "grupos"
             else {p for i in ids for p in a.asistentes.get(i, ())})
    personas = reglas.cantidad_reportada(a.forma, escrita, len(lista), a.reporta)
    adjuntos = [x for x in a.adjuntos if x.fecha_id is None or x.fecha_id in ids]
    hojas = tuple(c for c in reglas.HOJAS if any(x.clase == c for x in adjuntos))
    fotos = [x.imagen for x in adjuntos if x.clase == "foto"]
    hay = {"descripcion": bool(a.descripcion), "fecha": True, "lugar": any(f.lugar for f in fechas),
           "personas": personas is not None, "comprobante": bool(fotos) or "asistencia" in hojas,
           "alimentacion": not a.alimentacion or "alimentacion" in hojas}
    return DelMes(a, fechas, personas, fotos, hojas, [x for x in adjuntos if x.clase in ("asistencia", "alimentacion")], tuple(reglas.datos_que_faltan(hay, a.no_consta, a.tipo)))


def _por_actividad(base, sql: str) -> dict[str, list]:
    juntas: dict[str, list] = {}
    for f in base.filas(sql):
        juntas.setdefault(f["actividad_id"], []).append(f)
    return juntas


def personas_en_grupos(base: BaseDeDatos, grupos: list[str], fechas: list[Fecha]) -> set[str]:
    """Personas inscritas en esos grupos en alguna de las fechas."""
    halladas = set()
    marcas = ",".join("?" * len(grupos))
    for f in fechas if grupos else ():
        halladas |= {r[0] for r in base.filas(
            f"""SELECT DISTINCT i.persona_id FROM paso_grupo pg
                JOIN inscripcion i ON i.id = pg.inscripcion_id AND i.anulado_en IS NULL
                JOIN persona pe ON pe.id = i.persona_id AND pe.anulado_en IS NULL
                WHERE pg.grupo_id IN ({marcas}) AND pg.anulado_en IS NULL AND pg.desde <= ?
                  AND (pg.hasta IS NULL OR pg.hasta >= ?)""",
            (*grupos, (f.hasta or f.dia).isoformat(), f.dia.isoformat()))}
    return halladas


def para_la_planilla(base: BaseDeDatos, a: Actividad, f: Fecha) -> set[str]:
    """Personas que van con su nombre en la planilla de una fecha.

    Con lista, las de esa fecha; si esa fecha no tiene lista propia, todas las de la actividad.
    Con grupos, las inscritas ese día; si todavía no había nadie, las que siguen inscritas.
    """
    if a.forma == "grupos":
        return personas_en_grupos(base, a.grupos, [f]) or personas_en_grupos(base, a.grupos, [Fecha(date.max)])
    return set(a.asistentes.get(f.id, ())) or a.personas


def personas_de_los_grupos(base: BaseDeDatos, actividad_id: str) -> set[str]:
    guardada = leer(base, actividad_id)
    return personas_en_grupos(base, guardada.grupos, guardada.fechas)


def datos_de_personas(base: BaseDeDatos, ids) -> list[dict]:
    """Lo necesario para mostrar una lista de asistentes y para su planilla, en orden alfabético."""
    lista = [
        {**dict(f), "nombre": nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"]),
         "nacimiento": _dia(f["nacimiento"]), "documento": _documento(base, f["id"])}
        for f in (base.fila("SELECT * FROM persona WHERE id = ?", (i,)) for i in ids)]
    return sorted(lista, key=lambda p: para_ordenar(p["nombre"]))


def _documento(base, persona_id: str) -> str:
    """El número con que se identifica: su DPI o CUI o, si no tiene, el de otro documento de identidad."""
    fila = base.fila("""SELECT numero FROM documento_persona WHERE persona_id = ? AND anulado_en IS NULL AND tipo <> 'MINEDUC'
                        ORDER BY tipo <> 'CUI', creado_en DESC""", (persona_id,))
    return fila["numero"] if fila else ""


def de_persona(base: BaseDeDatos, persona_id: str) -> list[tuple[str, str, str, str]]:
    """Fecha, actividad, programa y lugar de cada actividad a la que asistió."""
    return [tuple(f) for f in base.filas(
        """SELECT DISTINCT d.fecha, a.titulo, coalesce(p.nombre, o.nombre), coalesce(d.lugar, '')
           FROM actividad_asistente s JOIN actividad a ON a.id = s.actividad_id AND a.anulado_en IS NULL
           JOIN actividad_fecha d ON d.id = s.fecha_id AND d.anulado_en IS NULL
           LEFT JOIN programa p ON p.id = a.programa_id LEFT JOIN oficina o ON o.id = a.oficina_id
           WHERE s.persona_id = ? AND s.anulado_en IS NULL ORDER BY d.fecha DESC""", (persona_id,))]


def lugares_usados(base: BaseDeDatos) -> list[str]:
    return [f[0] for f in base.filas(
        """SELECT lugar FROM (SELECT lugar FROM actividad_fecha WHERE lugar <> '' UNION ALL SELECT lugar FROM grupo)
           GROUP BY lugar ORDER BY COUNT(*) DESC, lugar""")]


def tipos_usados(base: BaseDeDatos) -> list[str]:
    return [f[0] for f in base.filas("SELECT tipo FROM actividad WHERE tipo <> '' GROUP BY tipo ORDER BY COUNT(*) DESC, tipo")]


def _dia(valor: str | None) -> date | None:
    return date.fromisoformat(valor) if valor else None


def _hora(valor: str | None) -> time | None:
    return time.fromisoformat(valor) if valor else None


# --- Escribir ----------------------------------------------------------------------------


def guardar(base: BaseDeDatos, a: Actividad) -> str:
    """Crea o cambia la actividad con todas sus partes. Lo que se quitó queda anulado, no borrado."""
    lote = nuevo_id()
    a.lugar = a.lugar.strip() or next((f.lugar for f in a.fechas if f.lugar), "")
    with base.transaccion():
        oficina = None
        if not a.programa_id:
            oficina = oficinas.con_nombre(base, a.oficina)
        datos = dict(zip(CAMPOS, (
            a.programa_id, oficina, " ".join(a.titulo.split()), a.descripcion.strip() or None, a.forma, a.total,
            int(a.estimada), a.reporta, int(a.alimentacion),
            ",".join(c for c in a.no_consta if c != "alimentacion" or a.alimentacion), a.clase, int(a.planificada), a.lugar or None,
            " ".join(a.tipo.split()) or None, a.informe_id, " ".join(a.recursos.split()) or None, int(a.vehiculo))))
        if a.id:
            base.modificar("actividad", a.id, datos, accion="corregir", lote=lote)
        else:
            while base.fila("SELECT 1 FROM actividad WHERE codigo = ?", (codigo := reglas.codigo_nuevo(),)):
                pass
            a.id, a.codigo = base.insertar("actividad", codigo=codigo, **datos), codigo
        _guardar_partes(base, "actividad_fecha", a.id, lote, {f.id: {
            "fecha": f.dia.isoformat(), "hasta": f.hasta.isoformat() if f.hasta else None,
            "hora_inicio": f"{f.inicio:%H:%M}" if f.inicio else None, "hora_fin": f"{f.fin:%H:%M}" if f.fin else None,
            "lugar": f.lugar or a.lugar or None, "personas": f.personas, "observaciones": f.observaciones or None} for f in a.fechas})
        _guardar_partes(base, "actividad_publico", a.id, lote, {p.id: {
            "tipo": p.tipo, "mujeres": p.mujeres, "hombres": p.hombres, "sin_dato": p.sin_dato,
            "extranjeras": p.extranjeras, "extranjeros": p.extranjeros} for p in a.publicos})
        en_uso = {f.id for f in a.fechas}
        _guardar_partes(base, "actividad_archivo", a.id, lote, {x.id: {
            "clase": x.clase, "fecha_id": x.fecha_id if x.fecha_id in en_uso else None, "orden": orden,
            "huella": x.imagen.huella, "digitalizada": int(x.digitalizada)} for orden, x in enumerate(a.adjuntos)})
        _guardar_pares(base, "actividad_asistente", ("fecha_id", "persona_id"), a.id, lote,
                       {(fecha, persona) for fecha, ids in a.asistentes.items() if fecha in en_uso for persona in ids})
        _guardar_pares(base, "actividad_grupo", ("grupo_id",), a.id, lote, {(g,) for g in a.grupos})
        etiquetas.poner(base, "actividad", a.id, a.etiquetas)
    return a.id


def _guardar_partes(base, tabla: str, actividad_id: str, lote: str, nuevas: dict[str, dict]) -> None:
    antes = {f["id"] for f in base.filas(
        f"SELECT id FROM {tabla} WHERE actividad_id = ? AND anulado_en IS NULL", (actividad_id,))}
    for parte_id, datos in nuevas.items():
        if parte_id in antes:
            base.modificar(tabla, parte_id, datos, accion="corregir", lote=lote)
        else:
            base.insertar(tabla, id=parte_id, actividad_id=actividad_id, **datos)
    _quitar(base, tabla, antes - nuevas.keys(), lote)


def _guardar_pares(base, tabla: str, campos: tuple[str, ...], actividad_id: str, lote: str, nuevos: set[tuple]) -> None:
    """Para las tablas que solo unen: agrega los que faltan y anula los que sobran."""
    antes = {f["id"]: tuple(f[c] for c in campos) for f in base.filas(
        f"SELECT * FROM {tabla} WHERE actividad_id = ? AND anulado_en IS NULL", (actividad_id,))}
    for par in sorted(nuevos - set(antes.values())):
        base.insertar(tabla, actividad_id=actividad_id, **dict(zip(campos, par)))
    _quitar(base, tabla, [i for i, par in antes.items() if par not in nuevos], lote)


def _quitar(base, tabla: str, ids, lote: str) -> None:
    for parte_id in ids:
        base.modificar(tabla, parte_id, {"anulado_en": ahora(), "anulado_motivo": "Se quitó de la actividad"},
                       accion="quitar", lote=lote)


def anular(base: BaseDeDatos, actividad_id: str, motivo: str) -> None:
    with base.transaccion():
        base.modificar("actividad", actividad_id, {"anulado_en": ahora(), "anulado_motivo": motivo},
                       accion="anular", lote=nuevo_id(), motivo=motivo)


def reactivar(base: BaseDeDatos, actividad_id: str) -> None:
    with base.transaccion():
        base.modificar("actividad", actividad_id, {"anulado_en": None, "anulado_motivo": None},
                       accion="reactivar", lote=nuevo_id())

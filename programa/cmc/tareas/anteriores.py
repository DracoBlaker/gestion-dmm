"""Traer al historial de un proyecto los registros de años anteriores, desde un Excel.

Se hace en tres pasos: leer el archivo, preparar (decir qué pasaría, sin guardar nada) y guardar.
Las personas que ya tienen ficha no se repiten, y a sus datos solo se les agrega lo que esté vacío.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from cmc.datos import personas
from cmc.datos.base import BaseDeDatos, nuevo_id
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.documentos.leer_hoja import fecha_de, leer_hojas
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC, Coincidencia, DatosPersona, comparar, cui_correcto, limpiar_documento, sin_tildes
from cmc.tareas import respaldo

HOJA = "Registros"
# Columna del Excel y qué se escribe en ella. Solo las cuatro primeras son obligatorias.
COLUMNAS = {
    "Año": "Obligatorio. Por ejemplo 2025",
    "Apellidos": "Obligatorio",
    "Nombres": "Obligatorio",
    "Curso oficial": "Obligatorio. El que dice el diploma o el cuadro",
    "Curso que recibió": "Si fue otro. Vacío: el mismo",
    "Estado": "Graduado, Finalizado o Retirado",
    "Nota": "De 0 a 100. Puede quedar vacía",
    "Grupo": "Como se llamaba ese año",
    "Documento": "DPI, CUI o documento de otro país",
    "Código MINEDUC": "Si lo tiene",
    "Fecha de nacimiento": "Día/mes/año",
    "Sexo": "F o M",
    "Inicio": "Primer día del curso. Puede quedar vacío",
    "Fin": "Último día del curso. Puede quedar vacío",
    "Por revisar": "Una duda sobre este registro. Se podrá ver y resolver en la ficha",
}
OBLIGATORIAS = ("Año", "Apellidos", "Nombres", "Curso oficial")
ESTADOS = ("graduado", "finalizado", "retirado")


@dataclass
class Registro:
    """Una persona en un curso de un año."""
    fila: int
    anio: int
    curso: str
    recibido: str
    estado: str
    nota: float | None
    grupo: str
    inicio: date | None
    fin: date | None
    por_revisar: str


@dataclass
class Persona:
    datos: DatosPersona
    sexo: str | None
    registros: list[Registro]
    ya_es: str = ""                                          # su ficha, si es seguro que es la misma
    parecidas: list[personas.Parecida] = field(default_factory=list)  # podría ser una de estas: lo decide quien usa el sistema

    @property
    def nombre(self) -> str:
        return f"{self.datos.apellidos}, {self.datos.nombres}"

    @property
    def por_decidir(self) -> bool:
        return not self.ya_es and bool(self.parecidas)


@dataclass
class Plan:
    archivo: str
    personas: list[Persona]
    errores: list[str]            # filas que no se pueden traer y por qué
    repetidos: int = 0            # registros que ya estaban en el historial

    @property
    def registros(self) -> list[Registro]:
        return [r for p in self.personas for r in p.registros]

    def por_anio(self) -> list[tuple]:
        """Año, registros, graduados, finalizados, retirados y por revisar."""
        filas = []
        for anio in sorted({r.anio for r in self.registros}):
            suyos = [r for r in self.registros if r.anio == anio]
            estados = Counter(r.estado for r in suyos)
            filas.append((anio, len(suyos), *(estados[e] for e in ESTADOS), sum(bool(r.por_revisar) for r in suyos)))
        return filas


def crear_plantilla(destino: Path) -> None:
    """Un Excel vacío con las columnas, y otra hoja que explica cada una."""
    escribir_hoja(destino, [
        (HOJA, "Una fila por cada curso de cada persona. Si estuvo dos años, lleva dos filas.", list(COLUMNAS), []),
        ("Qué va en cada columna", "No cambie los títulos de la hoja «Registros».", ["Columna", "Qué se escribe"], list(COLUMNAS.items())),
    ])


# --- Leer ---


def leer(archivo: Path) -> Plan:
    """Lee el Excel y junta los registros de cada persona. Todavía no mira qué hay en el sistema."""
    hojas = leer_hojas(archivo)
    filas = hojas.get(HOJA) or next(iter(hojas.values()), [])
    titulo = next((n for n, fila in enumerate(filas) if set(OBLIGATORIAS) <= set(fila)), None)
    if titulo is None:
        raise ValueError(f"El archivo no tiene la hoja «{HOJA}» con las columnas {', '.join(OBLIGATORIAS)}. "
                         "Use «Crear una plantilla vacía» para ver cómo debe estar.")
    lugares = {nombre: n for n, nombre in enumerate(filas[titulo]) if nombre in COLUMNAS}
    plan = Plan(archivo.name, [], [])
    for numero, fila in enumerate(filas[titulo + 1:], titulo + 2):
        dato = {nombre: fila[n] if n < len(fila) else "" for nombre, n in lugares.items()}
        if not any(dato.values()):
            continue
        try:
            _agregar(plan, *_entender(numero, {**dict.fromkeys(COLUMNAS, ""), **dato}))
        except ValueError as error:
            plan.errores.append(f"Fila {numero}: {error}.")
    _documentos_repetidos(plan)
    return plan


def _documentos_repetidos(plan: Plan) -> None:
    """Un documento es de una sola persona. Si aparece con otro nombre, la segunda queda sin él y se anota la duda."""
    de_quien: dict[tuple[str, str], str] = {}
    for p in plan.personas:
        for tipo, numero in list(p.datos.documentos.items()):
            otra = de_quien.setdefault((tipo, limpiar_documento(numero)), p.nombre)
            if otra != p.nombre:
                del p.datos.documentos[tipo]
                p.registros[0].por_revisar = " ".join(filter(None, (
                    p.registros[0].por_revisar, f"Su documento {numero} también aparece con el nombre {otra}.")))


def _entender(numero: int, d: dict[str, str]) -> tuple[DatosPersona, str | None, Registro]:
    if faltan := [c for c in OBLIGATORIAS if not d[c]]:
        raise ValueError(f"falta {', '.join(faltan).lower()}")
    if not d["Año"].isdigit() or not 1990 <= int(d["Año"]) <= date.today().year + 1:
        raise ValueError(f"el año «{d['Año']}» no es válido")
    estado = sin_tildes(d["Estado"]).rstrip("s")
    estado = {"graduada": "graduado", "finalizada": "finalizado", "retirada": "retirado"}.get(estado, estado)
    if estado not in ESTADOS:
        raise ValueError(f"el estado «{d['Estado']}» debe ser Graduado, Finalizado o Retirado")
    try:
        nota = float(d["Nota"].replace(",", ".")) if d["Nota"] else None
    except ValueError:
        nota = -1.0
    if nota is not None and not 0 <= nota <= 100:
        raise ValueError(f"la nota «{d['Nota']}» debe ser un número de 0 a 100")
    sexo = d["Sexo"].upper()[:1]
    documento, papeles = limpiar_documento(d["Documento"]), {}
    if documento:
        papeles[CUI if cui_correcto(documento) or len(documento) == 13 and documento.isdigit() else EXTRANJERO] = d["Documento"]
    if d["Código MINEDUC"]:
        papeles[MINEDUC] = d["Código MINEDUC"]
    inicio, fin = fecha_de(d["Inicio"]), fecha_de(d["Fin"])
    return (DatosPersona(d["Nombres"], d["Apellidos"], fecha_de(d["Fecha de nacimiento"]), papeles),
            sexo if sexo in ("F", "M") else None,
            Registro(numero, int(d["Año"]), d["Curso oficial"], d["Curso que recibió"] or d["Curso oficial"], estado, nota, d["Grupo"],
                     inicio, fin, d["Por revisar"]))


def _agregar(plan: Plan, datos: DatosPersona, sexo: str | None, registro: Registro) -> None:
    """Junta el registro con los de la misma persona, si ya apareció en otra fila."""
    for p in plan.personas:
        caso = comparar(datos, p.datos)
        chocan = any(t in p.datos.documentos and limpiar_documento(p.datos.documentos[t]) != limpiar_documento(n)
                     for t, n in datos.documentos.items())
        if caso == Coincidencia.MISMA or caso == Coincidencia.POSIBLE and not chocan:
            p.registros.append(registro)
            p.datos = DatosPersona(p.datos.nombres, p.datos.apellidos, p.datos.nacimiento or datos.nacimiento,
                                   {**datos.documentos, **p.datos.documentos})
            p.sexo = p.sexo or sexo
            return
    plan.personas.append(Persona(datos, sexo, [registro]))


# --- Preparar ---


def preparar(base: BaseDeDatos, programa_id: str, archivo: Path) -> Plan:
    """Lee el archivo y dice qué se haría con cada persona. No guarda nada."""
    plan = leer(archivo)
    quedan = []
    for p in plan.personas:
        halladas = personas.parecidas(base, p.datos)
        seguras = [h for h in halladas if h.caso == Coincidencia.MISMA]
        if len(seguras) == 1:
            p.ya_es = seguras[0].id
            antes = len(p.registros)
            p.registros = [r for r in p.registros if not _ya_esta(base, programa_id, p.ya_es, r)]
            plan.repetidos += antes - len(p.registros)
        else:
            p.parecidas = halladas[:5]
        if p.registros:
            quedan.append(p)
    plan.personas = sorted(quedan, key=lambda p: sin_tildes(p.nombre))
    return plan


def _ya_esta(base, programa_id: str, persona_id: str, r: Registro) -> bool:
    return bool(base.fila(
        """SELECT 1 FROM inscripcion i JOIN periodo p ON p.id = i.periodo_id JOIN curso o ON o.id = i.curso_oficial_id
           WHERE i.persona_id = ? AND p.anio = ? AND o.programa_id = ? AND o.nombre = ? AND i.origen IS NOT NULL AND i.anulado_en IS NULL""",
        (persona_id, r.anio, programa_id, r.curso)))


# --- Guardar ---


@dataclass
class Resultado:
    registros: int = 0
    nuevas: int = 0
    completadas: int = 0
    sin_decidir: int = 0


def guardar(base: BaseDeDatos, programa_id: str, plan: Plan, decisiones: dict[int, str], momento: datetime | None = None) -> Resultado:
    """Hace antes un respaldo y después guarda todo o nada.

    «decisiones» dice, por el lugar de la persona en el plan, cuál es su ficha, o vacío si es otra persona.
    Quien está por decidir y no aparece ahí se queda fuera; se puede traer otro día con el mismo archivo.
    """
    respaldo.respaldar_automatico(base, momento, a_mano=True)
    hecho = Resultado()
    with base.transaccion():
        for lugar, p in enumerate(plan.personas):
            if p.por_decidir and lugar not in decisiones:
                hecho.sin_decidir += 1
                continue
            registros = p.registros
            suya = p.ya_es or decisiones.get(lugar, "")
            if suya:
                registros = [r for r in registros if not _ya_esta(base, programa_id, suya, r)]
                hecho.completadas += _completar(base, suya, p)
            else:
                suya = personas.guardar(base, None, _ficha(p), p.datos.documentos)
                hecho.nuevas += 1
            for r in registros:
                _inscribir(base, programa_id, suya, r, plan.archivo)
                hecho.registros += 1
    return hecho


def _ficha(p: Persona) -> dict:
    return {"nombres": p.datos.nombres, "apellidos": p.datos.apellidos, "sexo": p.sexo,
            "nacimiento": p.datos.nacimiento.isoformat() if p.datos.nacimiento else None}


def _completar(base, persona_id: str, p: Persona) -> bool:
    """Agrega solo lo que la ficha no tiene. Lo que ya está escrito nunca se cambia."""
    actual = personas.leer(base, persona_id)
    datos = {c: v for c, v in _ficha(p).items() if v and not actual[c]}
    documentos = {t: n for t, n in p.datos.documentos.items() if t not in actual["documentos"]}
    if datos or documentos:
        personas.guardar(base, persona_id, datos, documentos, motivo="Registros de años anteriores")
    return bool(datos or documentos)


def _inscribir(base, programa_id: str, persona_id: str, r: Registro, archivo: str) -> None:
    periodo = base.fila("SELECT id FROM periodo WHERE anio = ? AND anulado_en IS NULL ORDER BY rowid", (r.anio,))
    periodo_id = periodo["id"] if periodo else base.insertar(
        "periodo", nombre=f"Ciclo {r.anio}", anio=r.anio, inicio=f"{r.anio}-01-01", fin=f"{r.anio}-12-31")
    nuevo = base.insertar(
        "inscripcion", persona_id=persona_id, periodo_id=periodo_id, curso_oficial_id=_curso(base, programa_id, r.curso),
        curso_cursado_id=_curso(base, programa_id, r.recibido), fecha=(r.inicio or date(r.anio, 1, 1)).isoformat(), estado=r.estado,
        nota=r.nota, grupo_anterior=r.grupo or None, origen=archivo, por_revisar=r.por_revisar or None)
    base.anotar_cambio("inscripcion", nuevo, "", None, None, accion="traer", lote=nuevo_id(), persona_id=persona_id,
                       motivo=f"{r.anio}: {r.curso}, {r.estado}")


def _curso(base, programa_id: str, nombre: str) -> str:
    fila = base.fila("SELECT id FROM curso WHERE programa_id = ? AND nombre = ?", (programa_id, nombre))
    return fila["id"] if fila else base.insertar("curso", programa_id=programa_id, nombre=nombre)


# --- Consultar y corregir ---


def cursos(base: BaseDeDatos, inscripcion_id: str) -> list[str]:
    """Los del proyecto de ese registro, para elegir al corregirlo."""
    return [f["nombre"] for f in base.filas(
        """SELECT nombre FROM curso WHERE anulado_en IS NULL AND programa_id = (
               SELECT c.programa_id FROM inscripcion i JOIN curso c ON c.id = i.curso_oficial_id WHERE i.id = ?) ORDER BY nombre""", (inscripcion_id,))]


def corregir(base: BaseDeDatos, inscripcion_id: str, oficial: str, recibido: str, estado: str, nota: float | None, por_revisar: str) -> None:
    """Cambia un registro anterior. Cada dato que cambia queda en el historial de la persona."""
    fila = base.fila("""SELECT i.persona_id, c.programa_id FROM inscripcion i JOIN curso c ON c.id = i.curso_oficial_id WHERE i.id = ?""",
                     (inscripcion_id,))
    with base.transaccion():
        base.modificar("inscripcion", inscripcion_id, {
            "curso_oficial_id": _curso(base, fila["programa_id"], oficial), "curso_cursado_id": _curso(base, fila["programa_id"], recibido),
            "estado": estado, "nota": nota, "por_revisar": por_revisar.strip() or None},
            accion="corregir registro", lote=nuevo_id(), persona_id=fila["persona_id"], motivo=f"{oficial}, {estado}")


def resumen(base: BaseDeDatos, programa_id: str) -> list[tuple]:
    """Año, curso oficial, personas, graduados, finalizados, retirados y por revisar."""
    return [tuple(f) for f in base.filas(
        """SELECT p.anio, o.nombre, COUNT(DISTINCT i.persona_id), SUM(i.estado = 'graduado'), SUM(i.estado = 'finalizado'),
                  SUM(i.estado = 'retirado'), SUM(i.por_revisar IS NOT NULL)
           FROM inscripcion i JOIN periodo p ON p.id = i.periodo_id JOIN curso o ON o.id = i.curso_oficial_id
           JOIN persona pe ON pe.id = i.persona_id AND pe.anulado_en IS NULL
           WHERE i.origen IS NOT NULL AND i.anulado_en IS NULL AND o.programa_id = ?
           GROUP BY p.anio, o.nombre ORDER BY p.anio DESC, o.nombre""", (programa_id,))]

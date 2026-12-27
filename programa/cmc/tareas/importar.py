"""Importar personas: desde un Excel, una planilla llena o lo que se escribe en la tabla del sistema.

Son cuatro pasos. Nada se guarda antes del último:
  1. leer        las filas del archivo, tal como están escritas
  2. juntar      las filas que son de la misma persona, aunque sean de años distintos
  3. comparar    cada persona con las fichas que ya existen
  4. guardar     todo o nada, después de hacer un respaldo
"""

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from cmc.datos import actividades, establecimientos, personas, programas
from cmc.datos.base import BaseDeDatos
from cmc.datos.consultas import nombre_para_lista
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.documentos.leer_hoja import leer_hojas
from cmc.reglas import importacion as reglas
from cmc.reglas import lugares
from cmc.reglas.personas import CUI, EXTRANJERO, Coincidencia, DatosPersona, Indice, en_partes, limpiar_documento, sin_tildes
from cmc.tareas import anteriores, respaldo

HOJA, HOJA_DE_AYUDA = "Personas", "Qué va en cada columna"
# En las planillas, debajo del encabezado hay otra línea donde se marca con una X.
MARCAS_DE_ACTIVIDAD = {"m": ("sexo", "Mujer"), "h": ("sexo", "Hombre"), "ladino": ("etnia", "Ladino"), "maya": ("etnia", "Maya"),
                       "garifuna": ("etnia", "Garífuna"), "xinca": ("etnia", "Xinca")}
MARCAS_DE_PLANILLA = {"m": ("sexo", "Hombre"), "f": ("sexo", "Mujer")}
SIN_USO = {"", "no", "no.", "n.º", "firma", "firma del participante", "edad", "asistencia"}


@dataclass
class Participacion:
    """Un curso de un año, o una actividad a la que asistió."""
    lugar: str
    textos: dict[str, str]
    avisos: dict[str, str] = field(default_factory=dict)
    provisionales: dict[str, str] = field(default_factory=dict)
    ya_estaba: bool = False


@dataclass
class Persona:
    """Una persona de la lista. «textos» es lo escrito en cada columna y se puede corregir."""
    lugar: str
    textos: dict[str, str]
    participaciones: list[Participacion] = field(default_factory=list)
    provisionales: dict[str, str] = field(default_factory=dict)   # lo que decía en vez de un dato: «pendiente», «por decidir»
    notas: dict[str, str] = field(default_factory=dict)           # datos distintos en otra fila de la misma persona
    sueltos: dict[str, str] = field(default_factory=dict)         # lo de las columnas que no se reconocieron, por su título
    incluir: bool = True
    # Lo que sale de comparar:
    avisos: dict[str, str] = field(default_factory=dict)
    parecidas: list[personas.Parecida] = field(default_factory=list)
    ficha: str | None = ""                                        # su ficha; vacío: una nueva; None: falta decidir
    registrados: dict[str, object] = field(default_factory=dict)  # lo que ya dice esa ficha
    del_archivo: set[str] = field(default_factory=set)            # datos distintos en los que vale lo del archivo

    @property
    def nombre(self) -> str:
        return ", ".join(filter(None, (self.textos.get("apellidos"), self.textos.get("nombres")))) or "Sin nombre"

    @property
    def impide_nueva(self) -> bool:
        """Un documento no puede quedar en dos fichas."""
        return any(p.caso.impide_guardar for p in self.parecidas)

    def valores(self) -> dict[str, object]:
        """Lo que se entendió de cada columna. Lo que tiene un aviso no se usa, salvo un DPI dudoso, que solo se advierte."""
        hallados = {}
        for clave, escrito in self.textos.items():
            try:
                if (valor := reglas.entender(clave, escrito)) is not None:
                    hallados[clave] = valor
            except ValueError:
                pass
        return hallados

    def distintos(self) -> set[str]:
        """Datos en que el archivo y la ficha no dicen lo mismo."""
        if not self.ficha:
            return set()
        return {c for c, v in self.valores().items() if c != "observaciones" and self.registrados.get(c) not in (None, "")
                and not reglas.son_iguales(c, v, self.registrados[c])}

    def cambios(self) -> dict[str, object]:
        """Lo que cambiaría en su ficha: datos que le faltan y los distintos en que se eligió el archivo."""
        valores, distintos = self.valores(), self.distintos()
        nuevos = {c: v for c, v in valores.items() if c != "observaciones" and (self.registrados.get(c) in (None, "") or c in distintos & self.del_archivo)}
        juntas = reglas.juntar_textos(self.registrados.get("observaciones"), valores.get("observaciones"))
        return nuevos | ({"observaciones": juntas} if juntas != (self.registrados.get("observaciones") or "") else {})

    @property
    def sin_novedad(self) -> bool:
        """Ya está registrada y la lista no trae nada que agregar."""
        return bool(self.ficha) and not self.cambios() and all(p.ya_estaba for p in self.participaciones)


@dataclass
class Lista:
    personas: list[Persona]
    nombre: str = ""
    sin_reconocer: list[str] = field(default_factory=list)   # títulos de columnas que no se usaron
    en_una_columna: bool = False                             # traía nombres y apellidos juntos: pueden venir al revés


# --- El archivo para llenar ---


def crear_archivo(destino: Path) -> None:
    ejemplo = {"apellidos": "Ejemplo Ficticio", "nombres": "Ana Lucía", "nacimiento": "5/3/2010", "sexo": "Mujer", "municipio": "Esquipulas", "telefono": "5555 0000",
               "p_anio": "2026", "p_curso": "Inicial", "p_estado": "Graduado", "p_nota": "87"}
    escribir_hoja(destino, [
        (HOJA, "Una fila por persona. Si estuvo varios años o en varios cursos, una fila por cada uno. Solo son obligatorios los nombres y los apellidos.",
         [c.titulo for c in reglas.COLUMNAS], []),
        (HOJA_DE_AYUDA, "No cambie los títulos de la hoja «Personas». Puede quitar las columnas que no use.", ["Columna", "Grupo", "Qué se escribe", "Ejemplo"],
         [(c.titulo, c.grupo, c.que, ejemplo.get(c.clave, "")) for c in reglas.COLUMNAS]),
    ])


# --- 1. Leer ---


def leer(archivo: Path, apellidos_primero: bool = False, elegidas: dict[str, str] | None = None) -> Lista:
    """«apellidos_primero» se usa si el nombre viene en una sola columna. «elegidas» dice qué es cada columna que no se reconoció."""
    hechas: list[Persona] = []
    con_titulos, en_una_columna, sin_reconocer = False, False, []
    for nombre, hoja in leer_hojas(archivo).items():
        inicio = next((n for n, f in enumerate(hoja) if _es_encabezado(f)), None)
        if inicio is None or nombre == HOJA_DE_AYUDA:
            continue
        con_titulos = True
        claves = [(elegidas or {}).get(t) or reglas.TITULOS.get(sin_tildes(t)) for t in hoja[inicio]]
        if "apellidos" in claves and "nombres" not in claves:  # «Nombre» junto a «Apellidos» es solo el nombre
            claves = ["nombres" if c == reglas.COMPLETO else c for c in claves]
        en_una_columna |= reglas.COMPLETO in claves
        marcas = _marcas(hoja[inicio + 1] if inicio + 1 < len(hoja) else [])
        cuerpo = hoja[inicio + (2 if marcas else 1):]
        sin_reconocer += [t for n, t in enumerate(hoja[inicio]) if not claves[n] and n not in marcas and sin_tildes(t) not in SIN_USO
                          and any(n < len(f) and f[n] for f in cuerpo)]
        for numero, celdas in enumerate(cuerpo, inicio + (3 if marcas else 2)):
            textos: dict[str, str] = {}
            for n, clave in enumerate(claves):
                if clave and n not in marcas and n < len(celdas) and celdas[n].strip():
                    textos.setdefault(clave, " ".join(celdas[n].split()))
            if not any(textos.get(c) for c in (reglas.COMPLETO, "nombres", "apellidos")):
                continue
            textos |= {dato: valor for n, (dato, valor) in marcas.items() if n < len(celdas) and celdas[n]}
            if completo := textos.pop(reglas.COMPLETO, ""):
                textos["nombres"], textos["apellidos"] = separar_nombre(completo, apellidos_primero)
            una = _persona(f"{nombre}, fila {numero}", textos)
            una.sueltos = {t: celdas[n] for n, t in enumerate(hoja[inicio]) if t in sin_reconocer and n < len(celdas) and celdas[n].strip()}
            hechas.append(una)
    if not con_titulos:
        raise ValueError("No se encontraron los títulos de las columnas. El archivo debe tener una fila con «Nombre», o con «Nombres» y "
                         "«Apellidos». Use «Crear archivo para llenar…» para ver cómo debe estar.")
    if not hechas:
        raise ValueError("El archivo no tiene a ninguna persona escrita.")
    return Lista(juntar(hechas), archivo.name, list(dict.fromkeys(sin_reconocer)), en_una_columna)


def _es_encabezado(celdas: list[str]) -> bool:
    claves = {reglas.TITULOS.get(sin_tildes(t)) for t in celdas}
    return reglas.COMPLETO in claves or {"nombres", "apellidos"} <= claves


def _marcas(celdas: list[str]) -> dict[int, tuple[str, str]]:
    escritas = [sin_tildes(t) for t in celdas]
    cuales = MARCAS_DE_ACTIVIDAD if {"m", "h", "ladino"} <= set(escritas) else MARCAS_DE_PLANILLA if {"m", "f"} <= set(escritas) else {}
    return {n: cuales[t] for n, t in enumerate(escritas) if t in cuales}


def separar_nombre(completo: str, apellidos_primero: bool = False) -> tuple[str, str]:
    """Nombres y apellidos. Con coma no hay duda; sin ella, los apellidos son las dos últimas palabras (o las dos primeras)."""
    if "," in completo:
        apellidos, nombres = completo.split(",", 1)
        return nombres.strip(), apellidos.strip()
    partes = en_partes(completo)
    cuantos = 1 if len(partes) == 2 else 2
    if len(partes) < 2:
        return completo, ""
    if apellidos_primero:
        return " ".join(partes[cuantos:]), " ".join(partes[:cuantos])
    return " ".join(partes[:-cuantos]), " ".join(partes[-cuantos:])


def persona_vacia() -> Persona:
    """Un renglón en blanco para escribir en la tabla."""
    return Persona("", {})


def _persona(lugar: str, textos: dict[str, str]) -> Persona:
    una = Persona(lugar, {})
    suya = Participacion(lugar, {})
    for clave, escrito in textos.items():
        escribir(suya if clave in reglas.DE_LA_PARTICIPACION else una, clave, escrito)
    if es_participacion(suya):
        una.participaciones = [suya]
    else:  # sin año ni curso, el grado y el establecimiento son los de ahora
        una.textos |= {c.removeprefix("p_"): suya.textos[c] for c in ("p_grado", "p_establecimiento") if c in suya.textos}
    return una


def es_participacion(p: Participacion) -> bool:
    return any(p.textos.get(c) for c in ("p_anio", "p_proyecto", "p_actividad", "p_curso", "p_estado", "p_nota"))


def escribir(donde: Persona | Participacion, clave: str, escrito: str) -> None:
    """Cambia una columna. Lo provisional, como «pendiente», queda vacío y se recuerda para señalarlo."""
    escrito = " ".join(escrito.split())
    donde.provisionales.pop(clave, None)
    if reglas.es_provisional(escrito):
        donde.provisionales[clave] = escrito
        escrito = ""
    if clave == CUI and escrito and not re.fullmatch(r"[\d\s.-]{12,20}", escrito):  # un DPI solo tiene cifras: es de otro país
        donde.textos.pop(clave, None)
        clave = EXTRANJERO
    if clave in ("municipio", "nacimiento_municipio") and escrito:
        de = "departamento" if clave == "municipio" else "nacimiento_departamento"
        posibles = lugares.departamentos_con(escrito)
        if len(posibles) == 1 and not donde.textos.get(de):
            donde.textos[de] = posibles[0]
    if escrito:
        donde.textos[clave] = escrito
    else:
        donde.textos.pop(clave, None)


# --- 2. Juntar las filas de la misma persona ---


def _datos(p: Persona) -> DatosPersona:
    v = p.valores()
    return DatosPersona(v.get("nombres", ""), v.get("apellidos", ""), date.fromisoformat(v["nacimiento"]) if "nacimiento" in v else None,
                        {t: v[t] for t in reglas.DOCUMENTOS if t in v})


def _es_segura(datos: DatosPersona, otra: DatosPersona, caso: Coincidencia) -> bool:
    """Si basta para juntarlas sin preguntar: mismo documento, o el mismo nombre completo sin nada que lo contradiga."""
    if caso == Coincidencia.MISMA:
        return True
    if any(t in otra.documentos and not reglas.son_iguales(t, n, otra.documentos[t]) for t, n in datos.documentos.items()):
        return False
    if caso == Coincidencia.POSIBLE:
        return True
    palabras, otras = (re.findall(r"\w+", sin_tildes(f"{d.nombres} {d.apellidos}")) for d in (datos, otra))
    fechas_bien = not datos.nacimiento or not otra.nacimiento or datos.nacimiento == otra.nacimiento
    return caso == Coincidencia.NOMBRE and len(palabras) > 2 and sorted(palabras) == sorted(otras) and fechas_bien


def juntar(sueltas: list[Persona]) -> list[Persona]:
    """Una sola por persona, con los datos de todas sus filas y sus años en orden."""
    indice, unicas = Indice(), {}
    for p in sueltas:
        datos = _datos(p)
        igual = next((c for c, caso in indice.buscar(datos) if _es_segura(datos, indice.datos[c], caso)), None) if datos.nombres and datos.apellidos else None
        if igual is None:
            igual = str(len(unicas))
            unicas[igual] = p
        else:
            _unir(unicas[igual], p)
        indice.agregar(igual, _datos(unicas[igual]))
    for p in unicas.values():
        p.participaciones.sort(key=lambda x: x.textos.get("p_anio", ""))
    return list(unicas.values())


def _unir(queda: Persona, otra: Persona) -> None:
    for clave, escrito in otra.textos.items():
        antes = queda.textos.get(clave)
        if clave == "observaciones":
            queda.textos[clave] = " ".join(reglas.juntar_textos(antes, escrito).splitlines())
        elif not antes:
            queda.textos[clave] = escrito
            queda.provisionales.pop(clave, None)
        elif not reglas.son_iguales(clave, antes, escrito) and clave not in ("grado", "establecimiento"):
            queda.notas[clave] = f"En {otra.lugar} dice «{escrito}»"
    queda.sueltos = otra.sueltos | queda.sueltos
    ya = [p.textos for p in queda.participaciones]
    queda.participaciones += [p for p in otra.participaciones if p.textos not in ya]


# --- 3. Comparar con lo registrado ---


class Registro:
    """Lo que ya hay en el sistema, leído una sola vez para comparar toda la lista."""

    def __init__(self, base: BaseDeDatos, programa_id: str | None):
        self.base, self.programa_id = base, programa_id
        self.fichas = Indice()
        self._nombres = {}
        documentos: dict[str, dict[str, str]] = {}
        for f in base.filas("SELECT persona_id, tipo, numero FROM documento_persona WHERE anulado_en IS NULL"):
            documentos.setdefault(f["persona_id"], {})[f["tipo"]] = f["numero"]
        self._registradas: dict[str, dict[str, object]] = {}
        for f in base.filas("SELECT * FROM persona WHERE anulado_en IS NULL"):
            self._registradas[f["id"]] = {**dict(f), **documentos.get(f["id"], {})}
            self.fichas.agregar(f["id"], DatosPersona(f["nombres"], f["apellidos"], date.fromisoformat(f["nacimiento"]) if f["nacimiento"] else None,
                                                      documentos.get(f["id"], {})))
            self._nombres[f["id"]] = nombre_para_lista(f["nombres"], f["apellidos"], f["apellido_casada"])
        self.leer_destinos()
        # A dónde va un proyecto o una actividad que no se encontró: su identificador, o «crear».
        self.decididos: dict[tuple[str, str], str] = {}

    def leer_destinos(self) -> None:
        self.proyectos = {sin_tildes(p.nombre): p.id for p in programas.todos(self.base)}
        self.actividades: dict[str, list[tuple[str, set[int]]]] = {}
        anios: dict[str, set[int]] = {}
        for f in self.base.filas("SELECT actividad_id, substr(fecha, 1, 4) AS anio FROM actividad_fecha WHERE anulado_en IS NULL"):
            anios.setdefault(f["actividad_id"], set()).add(int(f["anio"]))
        for f in self.base.filas("SELECT id, titulo FROM actividad WHERE anulado_en IS NULL"):
            self.actividades.setdefault(sin_tildes(f["titulo"]), []).append((f["id"], anios.get(f["id"], set())))

    def comparar(self, p: Persona) -> None:
        """Busca su ficha y propone qué hacer. Se repite cada vez que se corrige su nombre, su fecha o un documento."""
        datos = _datos(p)
        halladas = self.fichas.buscar(datos)
        p.parecidas = [personas.Parecida(i, self._nombres[i], self.fichas.datos[i].nacimiento, caso) for i, caso in halladas][:5]
        seguras = [i for i, caso in halladas if caso == Coincidencia.MISMA] or [i for i, caso in halladas if _es_segura(datos, self.fichas.datos[i], caso)]
        self.elegir_ficha(p, "" if not halladas else seguras[0] if len(seguras) == 1 else None)

    def elegir_ficha(self, p: Persona, ficha: str | None) -> None:
        p.ficha, p.registrados, p.del_archivo = ficha, self.datos_de(ficha) if ficha else {}, set()
        self.revisar(p)

    def datos_de(self, ficha: str) -> dict[str, object]:
        return {c: self._registradas[ficha].get(c) for c in (*reglas.DE_LA_PERSONA, "grado", "establecimiento")}

    def revisar(self, p: Persona) -> None:
        """Anota junto a cada columna lo que no se entiende o conviene mirar."""
        p.avisos = dict(p.notas)
        for clave, escrito in p.textos.items():
            _anotar(p.avisos, clave, escrito)
        for clave in ("nombres", "apellidos"):
            if not p.textos.get(clave):
                p.avisos[clave] = f"Faltan los {clave}"
        if aviso := reglas.aviso_del_documento(p.textos.get(CUI, "")):
            p.avisos[CUI] = aviso
        for x in p.participaciones:
            self._revisar_participacion(p, x)

    def _revisar_participacion(self, p: Persona, x: Participacion) -> None:
        x.avisos, x.ya_estaba = {}, False
        for clave, escrito in x.textos.items():
            _anotar(x.avisos, clave, escrito)
        clase, nombre, destino = self.destino(x)
        if clase == "actividad":
            if destino in ("", "crear") and not x.textos.get("p_inicio"):
                x.avisos.setdefault("p_inicio", "Falta la fecha de la actividad")
        else:
            for clave, falta in (("p_anio", "Falta el año"), ("p_estado", "Falta el estado: Graduado, Finalizado o Retirado")):
                if not x.textos.get(clave):
                    x.avisos.setdefault(clave, falta)
            if not nombre and not self.programa_id:
                x.avisos["p_proyecto"] = "Falta el proyecto"
        if nombre and not destino:
            x.avisos[f"p_{clase}"] = f"No existe {'el proyecto' if clase == 'proyecto' else 'la actividad'} «{nombre}». Decida abajo de la tabla qué hacer"
        if p.ficha and destino not in ("", "crear") and not x.avisos:
            x.ya_estaba = (_asistio(self.base, destino, p.ficha, x) if clase == "actividad"
                           else anteriores.ya_esta(self.base, destino, p.ficha, self.registro_de(x, destino)))

    def destino(self, x: Participacion) -> tuple[str, str, str]:
        """Si es de un proyecto o de una actividad, su nombre escrito y su identificador; vacío si no existe todavía."""
        clase = "actividad" if x.textos.get("p_actividad") else "proyecto"
        nombre = x.textos.get(f"p_{clase}", "")
        if clase == "proyecto" and not nombre:
            return clase, "", self.programa_id or ""
        buscado = sin_tildes(nombre)
        if decidido := self.decididos.get((clase, buscado)):
            return clase, nombre, decidido
        if clase == "proyecto":
            return clase, nombre, self.proyectos.get(buscado, "")
        anio = _anio_de(x)
        candidatas = [i for i, anios in self.actividades.get(buscado, []) if not anio or anio in anios]
        return clase, nombre, candidatas[0] if len(candidatas) == 1 else ""

    def registro_de(self, x: Participacion, programa_id: str) -> anteriores.Registro:
        v = {c: reglas.entender(c, t) for c, t in x.textos.items()}
        curso = v.get("p_curso") or next((n for n in (p.nombre for p in programas.todos(self.base) if p.id == programa_id)), "") or "Único"
        dia = lambda c: date.fromisoformat(v[c]) if v.get(c) else None  # noqa: E731
        return anteriores.Registro(v["p_anio"], curso, v.get("p_recibido") or curso, v["p_estado"], v.get("p_nota"), v.get("p_grupo", ""),
                                   v.get("p_grado", ""), v.get("p_establecimiento", ""), dia("p_inicio"), dia("p_fin"), v.get("p_revisar", ""))


def _anotar(avisos: dict[str, str], clave: str, escrito: str) -> None:
    try:
        reglas.entender(clave, escrito)
    except ValueError as error:
        avisos[clave] = str(error)


def _anio_de(x: Participacion) -> int | None:
    for clave in ("p_inicio", "p_anio"):
        try:
            if valor := reglas.entender(clave, x.textos.get(clave, "")):
                return int(str(valor)[:4])
        except ValueError:
            pass
    return None


def _asistio(base, actividad_id: str, persona_id: str, x: Participacion) -> bool:
    dia = reglas.entender("p_inicio", x.textos.get("p_inicio", ""))
    return bool(base.fila("""SELECT 1 FROM actividad_asistente s JOIN actividad_fecha f ON f.id = s.fecha_id
                             WHERE s.actividad_id = ? AND s.persona_id = ? AND s.anulado_en IS NULL AND (? IS NULL OR f.fecha = ?)""",
                          (actividad_id, persona_id, dia, dia)))


def repetidas(lista: list[Persona]) -> dict[int, tuple[Persona, bool]]:
    """Quienes se parecen a otra persona de la misma lista: con «id», a quién y si es seguro que son la misma."""
    indice, hallada = Indice(), {}
    for n, p in enumerate(lista):
        datos = _datos(p)
        if not p.incluir or not datos.nombres or not datos.apellidos:
            continue
        if suyas := indice.buscar(datos):
            otra, caso = lista[int(suyas[0][0])], suyas[0][1]
            if not (p.ficha and otra.ficha and p.ficha != otra.ficha):
                hallada[id(p)] = otra, caso in (Coincidencia.MISMA, Coincidencia.POSIBLE)
        indice.agregar(str(n), datos)
    return hallada


def unir(lista: list[Persona], queda: Persona, otra: Persona) -> None:
    """Dos renglones de la lista son la misma persona. Lo distinto se anota para decidir."""
    _unir(queda, otra)
    lista[:] = [p for p in lista if p is not otra]


def sin_destino(registro: Registro, lista: list[Persona]) -> dict[tuple[str, str], tuple[str, int]]:
    """Los proyectos y las actividades que no existen: cómo se escribieron y en cuántas filas."""
    faltan: dict[tuple[str, str], tuple[str, int]] = {}
    for p in lista:
        for x in p.participaciones if p.incluir else ():
            clase, nombre, _ = registro.destino(x)
            clave = (clase, sin_tildes(nombre))
            if nombre and (clave in registro.decididos or not registro.destino(x)[2]):
                faltan[clave] = (nombre, faltan.get(clave, (nombre, 0))[1] + 1)
    return faltan


def que_impide(registro: Registro, lista: list[Persona]) -> tuple[Persona, str, str] | None:
    """La primera persona que todavía no se puede guardar, la columna y por qué."""
    documentos: dict[tuple[str, str], Persona] = {}
    parecidas = repetidas(lista)
    for p in lista:
        if not p.incluir or p.sin_novedad:
            continue
        if p.ficha is None:
            return p, "", f"Decida si {p.nombre} es alguien que ya está registrado, en la columna «Qué se hará»."
        if id(p) in parecidas and parecidas[id(p)][1] and not p.ficha:
            return p, "", f"{p.nombre} está dos veces en la lista. Haga clic derecho en su fila y únalas, o quite la marca de una."
        for clave in ("nombres", "apellidos"):
            if not p.textos.get(clave):
                return p, clave, f"En una fila faltan los {clave}. Escríbalos o quite la marca de esa persona."
        for clave, aviso in p.avisos.items():
            if clave not in p.notas and clave not in (CUI, "nombres", "apellidos"):
                return p, clave, f"{p.nombre}: {aviso}. Corríjalo, déjelo vacío o quite la marca de esa persona."
        for x in p.participaciones:
            for clave, aviso in x.avisos.items():
                return p, clave, f"{p.nombre}: {aviso}."
        for tipo in reglas.DOCUMENTOS:
            if numero := limpiar_documento(p.textos.get(tipo, "")):
                otra = documentos.setdefault((tipo, numero), p)
                if otra is not p and not (p.ficha and p.ficha == otra.ficha):
                    return p, tipo, f"El documento {p.textos[tipo]} está en dos personas: {otra.nombre} y {p.nombre}. Corrija uno."
    return None


# --- 4. Guardar ---


@dataclass
class Hecho:
    ids: list[str] = field(default_factory=list)   # las fichas, en el orden de la lista
    nuevas: int = 0
    completadas: int = 0
    registros: int = 0
    creados: list[str] = field(default_factory=list)


def guardar(registro: Registro, lista: Lista, con_respaldo: bool = True) -> Hecho:
    """Todo o nada. Antes de agregar años anteriores hace un respaldo."""
    base, hecho = registro.base, Hecho()
    elegidas = [p for p in lista.personas if p.incluir]
    if con_respaldo and any(p.participaciones for p in elegidas):
        respaldo.respaldar_automatico(base, None, a_mano=True)
    asistencias: dict[str, list[tuple[str, Participacion]]] = {}
    with base.transaccion():
        _crear_proyectos(registro, elegidas, hecho)
        for p in elegidas:
            suya = _guardar_ficha(base, p, hecho)
            if suya not in hecho.ids:
                hecho.ids.append(suya)
            for x in p.participaciones:
                clase, nombre, destino = registro.destino(x)
                if clase == "actividad":
                    asistencias.setdefault(destino if destino != "crear" else f"crear {sin_tildes(nombre)}", []).append((suya, x))
                    continue
                r = registro.registro_de(x, destino)
                if not anteriores.ya_esta(base, destino, suya, r):
                    anteriores.agregar(base, destino, suya, r, lista.nombre or "Escrito en el sistema")
                    hecho.registros += 1
                    if r.establecimiento:  # para sugerirlo la próxima vez
                        establecimientos.anotar(base, r.establecimiento, establecimientos.recibe_notas(base, r.establecimiento))
        for destino, quienes in asistencias.items():
            _guardar_asistencia(registro, destino, quienes, hecho)
    return hecho


def _guardar_ficha(base, p: Persona, hecho: Hecho) -> str:
    valores = p.cambios() if p.ficha else p.valores()
    ultima = max((x for x in p.participaciones if x.textos.get("p_grado")), key=lambda x: x.textos.get("p_anio", ""), default=None)
    if ultima and not p.registrados.get("grado") and not valores.get("grado"):  # el grado más reciente que se conoce
        valores["grado"] = reglas.entender("p_grado", ultima.textos["p_grado"])
        if ultima.textos.get("p_establecimiento"):
            valores.setdefault("establecimiento", ultima.textos["p_establecimiento"])
    documentos = {t: valores.pop(t) for t in reglas.DOCUMENTOS if t in valores}
    if not p.ficha:
        hecho.nuevas += 1
        return personas.guardar(base, None, {"nombres": "", "apellidos": ""} | valores, documentos)
    if valores or documentos:
        personas.guardar(base, p.ficha, valores, documentos, motivo="Importar personas")
        hecho.completadas += 1
    return p.ficha


def _crear_proyectos(registro: Registro, lista: list[Persona], hecho: Hecho) -> None:
    base = registro.base
    for (clase, buscado), (nombre, _) in sin_destino(registro, lista).items():
        if clase == "proyecto" and registro.decididos.get((clase, buscado)) == "crear":
            actual = next((p for p in programas.todos(base) if p.id == registro.programa_id), None)
            oficina = actual.oficina if actual else next(iter(programas.oficinas(base)), "Oficina por definir")
            registro.decididos[clase, buscado] = programas.guardar(base, None, nombre, "", oficina, ("grupos", "actividades"))
            hecho.creados.append(nombre)


def _guardar_asistencia(registro: Registro, destino: str, quienes: list[tuple[str, Participacion]], hecho: Hecho) -> None:
    """Agrega a todas las personas de una actividad de una vez. Si no existía, la crea con las fechas de la lista."""
    base = registro.base
    if destino.startswith("crear "):
        x = quienes[0][1]
        proyecto = registro.proyectos.get(sin_tildes(x.textos.get("p_proyecto", ""))) or registro.programa_id
        a = actividades.Actividad(x.textos["p_actividad"], programa_id=proyecto, oficina="" if proyecto else next(iter(programas.oficinas(base)), "Oficina por definir"),
                                  forma="lista")
        hecho.creados.append(a.titulo)
    else:
        a = actividades.leer(base, destino)
    if a.forma == "cantidad":  # tenía solo un número: ese número se conserva para los informes
        a.reporta = "escrita" if a.escrita is not None else "lista"
        a.forma = "lista"
    for suya, x in quienes:
        inicio, fin = (reglas.entender(c, x.textos.get(c, "")) for c in ("p_inicio", "p_fin"))
        dia = date.fromisoformat(inicio) if inicio else None
        fecha = next((f for f in a.fechas if dia in (None, f.dia)), None)
        if fecha is None:
            fecha = actividades.Fecha(dia, date.fromisoformat(fin) if fin and fin != inicio else None)
            a.fechas.append(fecha)
        de_ese_dia = a.asistentes.setdefault(fecha.id, [])
        if suya not in de_ese_dia:
            de_ese_dia.append(suya)
            hecho.registros += 1
    actividades.guardar(base, a)

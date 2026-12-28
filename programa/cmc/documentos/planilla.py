"""Llena la planilla de asistencia desde la plantilla de Excel.

La plantilla tiene 25 líneas y un cuadro de resumen que no se usa: se quita, y su espacio es para
líneas más altas. En la primera hoja caben hasta 35 personas. Si el grupo tiene más, se agregan hojas
de continuación: en lugar del encabezado llevan un solo renglón que las une a la primera. El encabezado
cuenta a las personas de todas las hojas. Un archivo puede llevar las planillas de varios grupos.
"""

import copy
import re
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from cmc.documentos.paquete import R, ErrorDePlantilla, Paquete

X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
HOJA = "CMC"                     # nombre de la hoja vigente dentro de la plantilla
PRIMERA_FILA, ULTIMA_FILA = 10, 34
COLUMNAS_DE_ASISTENCIA = "FHJLN"  # una por semana
DE_LA_PLANTILLA = ULTIMA_FILA - PRIMERA_FILA + 1
# Excel achica la hoja hasta que quepa en una página. El alto se elige para que tenga la misma proporción que el papel carta
# horizontal: así se llena a lo ancho y a lo alto, y la letra se achica lo menos posible.
EN_LA_PRIMERA, ALTO_EN_LA_PRIMERA = 35, 510  # cuántas caben y los puntos de alto que se reparten entre ellas
# Lo que dice la plantilla debajo de cada firma, mientras no se escriba otro puesto.
PUESTO_ELABORA, PUESTO_REVISA = "Técnico de los Centros de Capacitación Municipal", "Encargada Centro Municipal de Computación"
# Hojas de continuación: caben hasta 45 líneas. Con 25 o menos, las líneas son más altas
# y es más fácil firmar.
EN_LAS_DEMAS, ALTO_PARA_LINEAS, ALTO_MAYOR = 45, 630, 24


@dataclass(frozen=True)
class LineaDePlanilla:
    nombre: str
    edad: int | None
    sexo: str | None
    comunidad_linguistica: int | None
    nacionalidad: str
    etnia: str
    semanas: tuple[int, ...] = ()    # en cuáles asistió, contando desde cero


@dataclass(frozen=True)
class DatosDePlanilla:
    curso: str
    nivel: str
    lugar: str
    dia: str
    horario: str
    mes: str
    anio: int
    es_de_manana: bool
    es_de_tarde: bool
    semanas: int | None
    dias: int | None
    horas: str
    elaborado_por: str
    revisado_por: str
    puesto_elabora: str
    puesto_revisa: str
    lineas: list[LineaDePlanilla]
    municipio: str
    departamento: str
    responsable: str
    grupo: str = ""
    hombres: int | None = None      # si se escribieron, van en lugar de contar la lista
    mujeres: int | None = None
    no_cupieron: int = 0            # sesiones con asistencia que ya no tienen columna


@dataclass(frozen=True)
class _Parte:
    archivo: str     # dentro del Excel
    nombre: str      # como se ve en la pestaña
    inicio: int      # cuántas personas van en las hojas anteriores
    lineas: int

    @property
    def ultima_fila(self) -> int:
        return PRIMERA_FILA + self.lineas - 1


def llenar_planilla(plantilla: Path, destino: Path, *grupos: DatosDePlanilla) -> int:
    """Crea el Excel con la planilla de uno o de varios grupos y devuelve cuántas hojas tiene."""
    paquete = Paquete(plantilla)
    parte = dejar_solo_la_hoja(paquete, HOJA)
    # Primero se hacen todas las copias, mientras la hoja de la plantilla está limpia.
    usados: set[str] = set()
    planillas = [_repartir(paquete, parte, datos, posicion, nombre_de_hoja(datos.grupo or HOJA, usados))
                 for posicion, datos in enumerate(grupos)]
    for datos, hojas in zip(grupos, planillas):
        _poner_nombres_de_firmas(paquete, hojas[0].archivo, datos, hojas[0].lineas)
        for numero in range(len(hojas)):
            _llenar_hoja(paquete, hojas, numero, datos)
    paquete.guardar(destino)
    return sum(len(hojas) for hojas in planillas)


def _repartir(paquete, parte: str, datos: DatosDePlanilla, posicion: int, nombre: str) -> list[_Parte]:
    """Las hojas que necesita un grupo. El primero usa la de la plantilla; los demás, una copia con su logo y firmas."""
    if posicion:
        primera = copiar_hoja(paquete, parte, f"{posicion}x1", nombre, con_dibujo=True)
    else:
        primera = parte
        libro = paquete.leer("xl/workbook.xml")
        libro.find(f"{{{X}}}sheets")[0].set("name", nombre)
        paquete.escribir("xl/workbook.xml", libro)
    hojas = [_Parte(primera, nombre, 0, min(max(len(datos.lineas), DE_LA_PLANTILLA), EN_LA_PRIMERA))]
    demas = max(0, len(datos.lineas) - EN_LA_PRIMERA)
    for numero in range(2, 2 + -(-demas // EN_LAS_DEMAS)):
        inicio = hojas[-1].inicio + hojas[-1].lineas
        lineas = min(max(len(datos.lineas) - inicio, DE_LA_PLANTILLA), EN_LAS_DEMAS)
        otra = f"{nombre} ({numero})"
        hojas.append(_Parte(copiar_hoja(paquete, parte, f"{posicion}x{numero}", otra), otra, inicio, lineas))
    return hojas


def nombre_de_hoja(grupo: str, usados: set[str]) -> str:
    """Excel no admite algunos signos, más de 31 letras ni dos hojas con el mismo nombre."""
    limpio = re.sub(r"[\[\]:*?/\\']", "-", grupo).strip()[:24] or HOJA
    nombre, numero = limpio, 2
    while nombre.lower() in usados:
        nombre, numero = f"{limpio}-{numero}", numero + 1
    usados.add(nombre.lower())
    return nombre


# --- Contenido de cada hoja ---------------------------------------------------------


def _llenar_hoja(paquete, hojas: list[_Parte], numero: int, datos: DatosDePlanilla) -> None:
    esta = hojas[numero]
    raiz = paquete.leer(esta.archivo)
    if numero:
        _hacer_de_continuacion(raiz)
    _poner_lineas(raiz, esta.lineas, min(ALTO_MAYOR, ALTO_PARA_LINEAS / esta.lineas) if numero else ALTO_EN_LA_PRIMERA / esta.lineas)
    _contar_en_todas(raiz, hojas)
    margenes = raiz.find(f"{{{X}}}pageMargins")
    margenes.attrib.update({"top": "0.4", "bottom": "0.55"})
    if raiz.find(f"{{{X}}}printOptions") is None:
        margenes.addprevious(etree.Element(f"{{{X}}}printOptions", horizontalCentered="1"))
    estilos = Estilos(paquete)
    hoja = Hoja(raiz, estilos)

    hoja.poner("S2", datos.curso)
    hoja.poner("S3", datos.lugar)
    hoja.poner("U2", datos.dia)
    hoja.poner("S4", datos.municipio)
    hoja.poner("S5", datos.departamento)
    hoja.poner("S6", datos.responsable, "ajustado")
    hoja.poner("U3", datos.horario, "ajustado")
    hoja.poner("U4", datos.mes)
    hoja.poner("U5", datos.anio)
    hoja.poner("U6", datos.nivel)
    hoja.poner("C4", "X" if datos.es_de_manana else None)
    hoja.poner("F4", "X" if datos.es_de_tarde else None)
    hoja.poner("C6", datos.horas)
    hoja.poner("L6", datos.semanas, "centrado")
    hoja.poner("M6", datos.dias, "centrado")

    con_sesion = {semana for linea in datos.lineas for semana in linea.semanas}   # en las que llegó alguien
    for posicion in range(esta.lineas):
        fila = PRIMERA_FILA + posicion
        hoja.a_media_altura(fila)
        hoja.poner(f"A{fila}", esta.inicio + posicion + 1)
        if esta.inicio + posicion >= len(datos.lineas):
            continue
        linea = datos.lineas[esta.inicio + posicion]
        hoja.poner(f"B{fila}", linea.nombre, "ajustado")
        hoja.poner(f"C{fila}", linea.edad, "centrado")
        hoja.poner(f"D{fila}", "X" if linea.sexo == "M" else None, "centrado")
        hoja.poner(f"E{fila}", "X" if linea.sexo == "F" else None, "centrado")
        hoja.poner(f"R{fila}", linea.comunidad_linguistica, "centrado")
        hoja.poner(f"T{fila}", linea.nacionalidad, "ajustado")
        hoja.poner(f"U{fila}", linea.etnia, "ajustado")
        for semana in linea.semanas:
            hoja.poner(f"{COLUMNAS_DE_ASISTENCIA[semana]}{fila}", "X", "centrado")
        if con_sesion:
            hoja.poner_resultado(f"P{fila}", len(linea.semanas))
            hoja.poner_resultado(f"Q{fila}", len(linea.semanas) / len(con_sesion))

    escritos = datos.hombres is not None or datos.mujeres is not None
    hombres = (datos.hombres or 0) if escritos else sum(linea.sexo == "M" for linea in datos.lineas)
    mujeres = (datos.mujeres or 0) if escritos else sum(linea.sexo == "F" for linea in datos.lineas)
    hoja.poner_resultado("L4", hombres + mujeres)
    # Escritos a mano reemplazan la fórmula; si no, se deja la fórmula con su resultado.
    for celda, cuantos in (("L3", hombres), ("M3", mujeres)):
        hoja.poner(celda, cuantos) if escritos else hoja.poner_resultado(celda, cuantos)
    if numero:
        curso = datos.curso if datos.nivel in ("", "Único") else f"{datos.curso}, {datos.nivel}"
        hoja.poner("A7", "      ".join(filter(None, (
            "Continuación de la planilla" + (f" del grupo {datos.grupo}" if datos.grupo else ""), curso, f"{datos.dia} {datos.horario}",
            f"{datos.mes} de {datos.anio}"))))
    numerar(raiz, datos.grupo, numero + 1, len(hojas))

    paquete.escribir(esta.archivo, raiz)
    estilos.guardar()


def numerar(raiz, grupo: str, numero: int, total: int) -> None:
    """Pone el número de hoja en el pie, abajo a la derecha. Se ve al imprimir y en el PDF."""
    pie = etree.Element(f"{{{X}}}headerFooter")
    # «&R» lo lleva a la derecha y «&9» es el tamaño. Un «&» del nombre se escribe doble.
    nombre = f"Grupo {grupo}      ".replace("&", "&&") if grupo else ""
    etree.SubElement(pie, f"{{{X}}}oddFooter").text = f"&R&9{nombre}Hoja {numero} de {total}"
    raiz.find(f"{{{X}}}pageSetup").addnext(pie)


def _hacer_de_continuacion(raiz) -> None:
    """Oculta el encabezado y deja en su lugar un renglón."""
    datos = raiz.find(f"{{{X}}}sheetData")
    filas = {int(f.get("r")): f for f in datos}
    for numero in range(1, 7):
        filas[numero].set("hidden", "1")
    titulo = next(iter(filas[1])).get("s")
    next(iter(filas[7])).set("s", titulo)
    filas[7].attrib.update({"ht": "18", "customHeight": "1"})


def _poner_lineas(raiz, lineas: int, alto: float) -> None:
    """Quita el cuadro de resumen y pone tantas líneas como hagan falta."""
    datos = raiz.find(f"{{{X}}}sheetData")
    filas = {int(f.get("r")): f for f in datos}
    comun, ultima = filas[ULTIMA_FILA - 1], filas[ULTIMA_FILA]  # la última lleva el borde de abajo
    for numero in [n for n in filas if n >= PRIMERA_FILA]:
        datos.remove(filas[numero])
    for posicion in range(lineas):
        modelo = ultima if posicion == lineas - 1 else comun
        datos.append(_copiar_fila(modelo, PRIMERA_FILA + posicion, alto))
    # Las celdas unidas del resumen ya no existen en esta hoja.
    unidas = raiz.find(f"{{{X}}}mergeCells")
    for una in list(unidas):
        if int(re.search(r"\d+", una.get("ref"))[0]) > ULTIMA_FILA:
            unidas.remove(una)
    unidas.set("count", str(len(unidas)))
    raiz.find(f"{{{X}}}dimension").set("ref", f"A1:U{PRIMERA_FILA + lineas - 1}")


def _copiar_fila(modelo, numero: int, alto: float):
    nueva, antes = copy.deepcopy(modelo), modelo.get("r")
    nueva.attrib.update({"r": str(numero), "ht": f"{alto:.1f}", "customHeight": "1"})
    for celda in nueva:
        celda.set("r", celda.get("r").replace(antes, str(numero)))
        formula = celda.find(f"{{{X}}}f")
        if formula is not None:  # «F34» es de esta fila; «F$34» es el final de la lista
            formula.text = re.sub(rf"(\$?[A-Z]){antes}\b", rf"\g<1>{numero}", formula.text)
    return nueva


def _contar_en_todas(raiz, hojas: list[_Parte]) -> None:
    """Las fórmulas de la plantilla cuentan de la fila 10 a la 34; aquí, hasta donde llegue y en cada hoja."""
    def en_cada_hoja(cuenta) -> str:
        if len(hojas) == 1:
            return re.sub(rf"({PRIMERA_FILA}:\$?[A-Z]\$?){ULTIMA_FILA}\b", rf"\g<1>{hojas[0].ultima_fila}", cuenta[0])
        return "(" + "+".join(
            re.sub(rf"(\$?[A-Z]\$?{PRIMERA_FILA}:\$?[A-Z]\$?){ULTIMA_FILA}\b", rf"'{h.nombre}'!\g<1>{h.ultima_fila}", cuenta[0])
            for h in hojas) + ")"

    for formula in raiz.iter(f"{{{X}}}f"):
        formula.text = re.sub(rf"COUNT[A-Z]*\([^()]*{PRIMERA_FILA}:[^()]*\)", en_cada_hoja, formula.text)


class Estilos:
    """Crea variantes de los estilos de la plantilla: mismo borde y letra, otra alineación."""

    ALINEACION = {
        "centrado": {"horizontal": "center", "vertical": "center"},
        "medio": {"vertical": "center"},
        "ajustado": {"shrinkToFit": "1"},  # un nombre largo se achica y no se corta
    }

    def __init__(self, paquete: Paquete):
        self._paquete = paquete
        self._raiz = paquete.leer("xl/styles.xml")
        self._lista = self._raiz.find(f"{{{X}}}cellXfs")
        self._hechos = {}

    def variante(self, estilo: str, clase: str) -> str:
        if (estilo, clase) not in self._hechos:
            nuevo = copy.deepcopy(self._lista[int(estilo)])
            alineacion = nuevo.find(f"{{{X}}}alignment")
            if alineacion is None:
                alineacion = etree.Element(f"{{{X}}}alignment")
                nuevo.insert(0, alineacion)
            alineacion.attrib.update(self.ALINEACION[clase])
            nuevo.set("applyAlignment", "1")
            self._lista.append(nuevo)
            self._hechos[estilo, clase] = str(len(self._lista) - 1)
        return self._hechos[estilo, clase]

    def guardar(self) -> None:
        self._lista.set("count", str(len(self._lista)))
        self._paquete.escribir("xl/styles.xml", self._raiz)


class Hoja:
    """Acceso a las celdas de una hoja por su nombre, como «B10»."""

    def __init__(self, raiz, estilos: Estilos):
        self._estilos = estilos
        self._celdas = {c.get("r"): c for c in raiz.iter(f"{{{X}}}c")}

    def _celda(self, nombre):
        if nombre not in self._celdas:
            raise ErrorDePlantilla(f"A la planilla le falta la celda {nombre}.")
        return self._celdas[nombre]

    def a_media_altura(self, fila: int) -> None:
        """En una línea alta, lo escrito va al centro y no pegado abajo."""
        for nombre, celda in self._celdas.items():
            if nombre.lstrip("ABCDEFGHIJKLMNOPQRSTU") == str(fila):
                celda.set("s", self._estilos.variante(celda.get("s", "0"), "medio"))

    def poner(self, nombre: str, valor, alineacion: str | None = None) -> None:
        """Cambia el valor de una celda y conserva su borde, letra y color."""
        celda = self._celda(nombre)
        if alineacion:
            celda.set("s", self._estilos.variante(celda.get("s", "0"), alineacion))
        for hijo in list(celda):
            celda.remove(hijo)
        celda.attrib.pop("t", None)
        if valor is None or valor == "":
            return
        if isinstance(valor, int):
            etree.SubElement(celda, f"{{{X}}}v").text = str(valor)
            return
        # El texto se guarda como texto, así que nada escrito por una persona
        # puede convertirse en fórmula.
        celda.set("t", "inlineStr")
        texto = etree.SubElement(etree.SubElement(celda, f"{{{X}}}is"), f"{{{X}}}t")
        texto.text = valor
        texto.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")

    def poner_resultado(self, nombre: str, valor: float) -> None:
        """Deja la fórmula y actualiza su resultado guardado.

        Excel no recalcula en la «Vista protegida»; sin esto se vería un cero.
        """
        resultado = self._celda(nombre).find(f"{{{X}}}v")
        if resultado is None:
            resultado = etree.SubElement(self._celda(nombre), f"{{{X}}}v")
        resultado.text = str(valor)
        self._celda(nombre).attrib.pop("t", None)  # el resultado guardado podía ser un texto vacío

    def leer(self, nombre: str, paquete: Paquete) -> str:
        celda = self._celda(nombre)
        valor = celda.findtext(f"{{{X}}}v") or ""
        if celda.get("t") == "s":  # el texto está en la lista compartida del libro
            compartidos = paquete.leer("xl/sharedStrings.xml")
            return "".join(compartidos[int(valor)].itertext(f"{{{X}}}t"))
        return valor


def _poner_nombres_de_firmas(paquete, parte_hoja, datos: DatosDePlanilla, lineas: int) -> None:
    """Los nombres de quienes firman están en cuadros de texto, no en celdas."""
    dibujo = _dibujo_de(paquete, parte_hoja)
    raiz = paquete.leer(dibujo)
    cambios = {"[Nombre de quien elabora]": datos.elaborado_por, "[Nombre de quien revisa]": datos.revisado_por,
               PUESTO_ELABORA: datos.puesto_elabora, PUESTO_REVISA: datos.puesto_revisa}
    for texto in raiz.iter(f"{{{A}}}t"):
        if texto.text in cambios:
            # Sin nombre queda en blanco, para escribirlo a mano.
            texto.text = cambios[texto.text] or " "
    for renglon in raiz.iter("{*}row"):  # las firmas bajan junto con la última línea
        if int(renglon.text) >= ULTIMA_FILA:
            renglon.text = str(int(renglon.text) + lineas - DE_LA_PLANTILLA)
    paquete.escribir(dibujo, raiz)


# --- Hojas del libro ------------------------------------------------------------------


def _relaciones_de(parte: str) -> str:
    carpeta, nombre = parte.rsplit("/", 1)
    return f"{carpeta}/_rels/{nombre}.rels"


def _dibujo_de(paquete, parte_hoja: str) -> str:
    for relacion in paquete.leer(_relaciones_de(parte_hoja)):
        if relacion.get("Type").endswith("/drawing"):
            return "xl/drawings/" + relacion.get("Target").rsplit("/", 1)[1]
    raise ErrorDePlantilla("A la planilla le falta el dibujo con el logo y las firmas.")


def dejar_solo_la_hoja(paquete: Paquete, nombre: str) -> str:
    """Quita del archivo generado las demás hojas de la plantilla y devuelve la elegida."""
    libro = paquete.leer("xl/workbook.xml")
    relaciones = paquete.leer("xl/_rels/workbook.xml.rels")
    destinos = {r.get("Id"): r for r in relaciones}
    hojas = libro.find(f"{{{X}}}sheets")
    elegida = None
    for hoja in list(hojas):
        relacion = destinos[hoja.get(f"{{{R}}}id")]
        parte = "xl/" + relacion.get("Target").removeprefix("/xl/")
        if hoja.get("name") == nombre:
            elegida = parte
        else:
            hojas.remove(hoja)
            relaciones.remove(relacion)
            if _relaciones_de(parte) in paquete.partes:
                paquete.quitar_parte(_dibujo_de(paquete, parte))
                paquete.partes.pop(_relaciones_de(parte))
            paquete.quitar_parte(parte)
    if elegida is None:
        raise ErrorDePlantilla(f"La planilla no tiene la hoja «{nombre}».")

    # El orden de cálculo guardado ya no sirve; Excel lo rehace al abrir.
    for relacion in list(relaciones):
        if relacion.get("Type").endswith("/calcChain"):
            relaciones.remove(relacion)
            paquete.quitar_parte("xl/calcChain.xml")
    calculo = libro.find(f"{{{X}}}calcPr")
    if calculo is not None:
        calculo.set("fullCalcOnLoad", "1")
    # Los dibujos eliminados dejan sus relaciones sueltas; se quitan también.
    for dibujo in list(paquete.partes):
        encontrado = re.fullmatch(r"xl/drawings/_rels/(.+)\.rels", dibujo)
        if encontrado and f"xl/drawings/{encontrado[1]}" not in paquete.partes:
            paquete.partes.pop(dibujo)
    paquete.escribir("xl/workbook.xml", libro)
    paquete.escribir("xl/_rels/workbook.xml.rels", relaciones)
    return elegida


def _copiar_dibujo(paquete: Paquete, dibujo: str, clave: str) -> str:
    nombre = f"dibujoCmc{clave}.xml"
    paquete.partes[f"xl/drawings/{nombre}"] = paquete.partes[dibujo]
    if _relaciones_de(dibujo) in paquete.partes:  # la imagen del logo es la misma para todos
        paquete.partes[_relaciones_de(f"xl/drawings/{nombre}")] = paquete.partes[_relaciones_de(dibujo)]
    paquete.declarar_parte(f"xl/drawings/{nombre}", "application/vnd.openxmlformats-officedocument.drawing+xml")
    return nombre


def copiar_hoja(paquete: Paquete, parte: str, clave: str, nombre: str, con_dibujo: bool = False) -> str:
    """Duplica la hoja. El dibujo tiene el logo y las firmas, que van solo en la primera de cada grupo."""
    nueva = f"xl/worksheets/hojaCmc{clave}.xml"
    raiz = paquete.leer(parte)
    for vista in raiz.iter(f"{{{X}}}sheetView"):
        vista.attrib.pop("tabSelected", None)  # solo la primera hoja queda elegida
    if not con_dibujo:
        raiz.remove(raiz.find(f"{{{X}}}drawing"))
    paquete.escribir(nueva, raiz)
    relaciones = paquete.leer(_relaciones_de(parte))
    for relacion in list(relaciones):
        if relacion.get("Type").endswith("/drawing"):
            if con_dibujo:
                relacion.set("Target", f"../drawings/{_copiar_dibujo(paquete, _dibujo_de(paquete, parte), clave)}")
            else:
                relaciones.remove(relacion)
    if len(relaciones):
        paquete.escribir(_relaciones_de(nueva), relaciones)
    paquete.declarar_parte(nueva, "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml")
    identificador = paquete.agregar_relacion("xl/_rels/workbook.xml.rels", "worksheet", nueva.removeprefix("xl/"))

    libro = paquete.leer("xl/workbook.xml")
    hojas = libro.find(f"{{{X}}}sheets")
    hoja = etree.SubElement(hojas, f"{{{X}}}sheet", name=nombre,
                            sheetId=str(max(int(h.get("sheetId")) for h in hojas if h.get("sheetId")) + 1))
    hoja.set(f"{{{R}}}id", identificador)
    paquete.escribir("xl/workbook.xml", libro)
    return nueva

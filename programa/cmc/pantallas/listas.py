"""Ventana para imprimir o exportar una lista de personas: a quiénes incluye, qué datos lleva y en qué formato."""

import re
from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QFileDialog, QGridLayout

from cmc import rutas
from cmc.datos import consultas, listas
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.pantallas import imprimir
from cmc.pantallas.controles import Opciones, TablaMarcable, alto_de_tabla, poner_visible
from cmc.pantallas.piezas import DialogoCorto, abrir, avisar, texto

FORMATOS = [("Automático", ""), ("Vertical", "vertical"), ("Horizontal", "horizontal"), ("Una ficha por persona", "fichas")]


IMPRIMIR, EXCEL, PDF = "imprimir", "excel", "pdf"
TITULOS = {IMPRIMIR: ("Imprimir lista", "Ver e imprimir…"), EXCEL: ("Exportar lista a Excel", "Guardar en Excel…"), PDF: ("Exportar lista a PDF", "Guardar en PDF…")}


class DialogoLista(DialogoCorto):
    """«personas» son pares: nombre de la opción e identificadores. «grupos» son ternas: identificador, nombre y detalle.

    Con «grupos» se puede elegir varios, y cada uno sale en su propia hoja. «personas_de» da las de un grupo;
    ahí, «personas» puede llevar a las marcadas del grupo «marcado». «ademas» son datos que conviene proponer.
    """

    def __init__(self, padre, base, titulo: str, personas=(), grupos=(), marcado: str = "", personas_de=None, detalle: str = "",
                 ademas=(), como: str = IMPRIMIR):
        super().__init__(padre, *TITULOS[como], 640)
        self._base, self._titulo, self._detalle, self._personas_de = base, titulo, detalle, personas_de
        self._marcado = marcado
        self._clave = "lista_de_grupos" if grupos else "lista_de_personas"
        self._grupos = {clave: (nombre, sobre) for clave, nombre, sobre in grupos}
        self.quienes = Opciones([(f"{nombre} ({len(ids)})", ids) for nombre, ids in personas]
                                + ([("Todas las inscritas", None)] if grupos else []))
        if personas:
            self.columna.addWidget(texto("Personas", "seccion"))
            self.columna.addWidget(self.quienes)
        self.grupos = TablaMarcable(["Grupo", "Horario y lugar"], anchas=("Horario y lugar",))
        self._sobre_grupos = texto("Marque uno o varios grupos. Cada uno va en su propia hoja.", "ayuda")
        if grupos:
            self.columna.addWidget(self._sobre_grupos)
            self.grupos.marcadas = {marcado}
            self.grupos.poner(list(self._grupos), self._grupos.values())
            self.grupos.setFixedHeight(alto_de_tabla(self.grupos, min(len(self._grupos), 4)))
            self.columna.addWidget(self.grupos)
        self.columna.addWidget(texto("Datos que llevará la lista", "seccion"))
        self.columna.addWidget(texto("El nombre va siempre. Lo que elija se recuerda para la próxima vez.", "ayuda"))
        guardados = consultas.leer_configuracion(base, self._clave, "nada")
        elegidos = {*(listas.USUALES if guardados == "nada" else guardados.split(",")), *ademas}
        self.casillas: dict[str, QCheckBox] = {}
        cuadro = QGridLayout()
        cuadro.setHorizontalSpacing(24)
        # Con grupos no se ofrecen los datos del curso: ya los dice el encabezado de cada uno.
        partes = {nombre: datos for nombre, datos in listas.DATOS.items() if not (grupos and nombre == "Curso")}
        for columna, (nombre, datos) in enumerate(partes.items()):
            # «Para llenar a mano» va debajo de «Contacto»: todas se ven sin desplazarse.
            fila, columna = (len(listas.DATOS["Contacto"]) + 1, 0) if nombre == "Para llenar a mano" else (0, columna)
            cuadro.addWidget(texto(nombre, "ayuda"), fila, columna)
            for posicion, (clave, dato) in enumerate(datos.items(), fila + 1):
                self.casillas[clave] = QCheckBox(dato)
                self.casillas[clave].setChecked(clave in elegidos)
                self.casillas[clave].toggled.connect(self._segun_datos)
                if grupos and nombre == "Persona" and posicion > 4:  # en dos columnas, para que la ventana sea más baja
                    cuadro.addWidget(self.casillas[clave], posicion - 4, columna + 1)
                else:
                    cuadro.addWidget(self.casillas[clave], posicion, columna)
        self.columna.addLayout(cuadro)
        self.formato = Opciones(FORMATOS)
        self._sobre_formato = texto("", "ayuda")
        for pieza in () if como == EXCEL else (texto("Formato", "seccion"), self.formato, self._sobre_formato):
            self.columna.addWidget(pieza)
        self.formato.cambio.connect(self._segun_datos)
        self.quienes.cambio.connect(self._segun_datos)
        self.grupos.cambio.connect(self._segun_datos)
        self._segun_datos()

    def datos(self) -> list[str]:
        return [clave for clave, casilla in self.casillas.items() if casilla.isChecked()]

    def secciones(self) -> list[tuple]:
        """Título, detalle, columnas y filas de cada parte de la lista."""
        claves = self.datos()
        if not self._grupos:
            ids = self.quienes.valor()
            cuantas = "1 persona." if len(ids) == 1 else f"{len(ids)} personas."
            return [(self._titulo, f"{self._detalle} {cuantas}".strip(), ["Nombre", *(listas.NOMBRES[c] for c in claves)],
                     listas.filas(self._base, ids, claves))]
        columnas = ["Nombre", *(listas.NOMBRES[c] for c in claves)]
        elegidas, marcados = self.quienes.valor(), self.grupos.marcadas
        return [(f"Grupo {nombre}", f"{self._detalle} {sobre}.", columnas,
                 listas.filas(self._base, elegidas or self._personas_de(clave), claves))
                for clave, (nombre, sobre) in self._grupos.items() if clave in ({self._marcado} if elegidas else marcados)]

    def _segun_datos(self, *_) -> None:
        for pieza in (self.grupos, self._sobre_grupos) if self._grupos else ():
            poner_visible(pieza, not self.quienes.valor())
        if self.formato.valor():
            self._sobre_formato.setText("")
            return
        secciones = self.secciones()
        como = {"vertical": "hoja vertical", "horizontal": "hoja horizontal, porque son varios datos",
                "fichas": "una ficha por persona, porque son muchos datos para una tabla"}
        self._sobre_formato.setText(f"Se usará: {como[imprimir.formato_para(secciones)]}." if secciones else "")

    def revisar(self) -> None:
        if not self.secciones():
            raise ValueError("Marque al menos un grupo.")
        consultas.guardar_configuracion(self._base, self._clave, ",".join(self.datos()))


def imprimir_personas(padre, base, titulo: str, **opciones) -> bool:
    ventana = DialogoLista(padre, base, titulo, **opciones)
    while ventana.exec():
        if imprimir.imprimir_secciones(padre, titulo, ventana.secciones(), ventana.formato.valor(), "← Volver a los datos"):
            return True  # si se cierra sin imprimir, regresa a elegir los datos, como los dejó
    return False


def exportar_personas(padre, base, titulo: str, como: str, **opciones) -> bool:
    ventana = DialogoLista(padre, base, titulo, como=como, **opciones)
    while ventana.exec():
        if exportar(padre, titulo, ventana.secciones(), como, ventana.formato.valor()):
            return True
    return False


def exportar(padre, titulo: str, secciones: list[tuple], como: str, formato: str = "") -> bool:
    return guardar_en_excel(padre, titulo, secciones) if como == EXCEL else guardar_en_pdf(padre, titulo, secciones, formato)


def guardar_en_pdf(padre, titulo: str, secciones: list[tuple], formato: str = "") -> bool:
    """Igual que impresa, pero en un archivo. No necesita impresora ni Office."""
    destino = elegir_destino(padre, titulo, "pdf", "PDF (*.pdf)")
    if not destino:
        return False
    if not imprimir.secciones_en_pdf(destino, titulo, secciones, formato):
        avisar(padre, "Exportar a PDF", "No se pudo guardar el archivo. Si está abierto en otro programa, ciérrelo y repita la acción.")
        return False
    abrir(destino)
    return True


def formas_de_exportar(lista, telefonos=None) -> list[tuple]:
    """Las opciones del botón «Exportar». «lista» recibe EXCEL o PDF; «telefonos», «tabla» o «contactos»."""
    formas = [("Lista en Excel…", lambda: lista(EXCEL)), ("Lista en PDF…", lambda: lista(PDF))]
    if telefonos:
        formas += [("Teléfonos en Excel…", lambda: telefonos("tabla")), ("Contactos para el teléfono…", lambda: telefonos("contactos"))]
    return formas


def guardar_en_excel(padre, titulo: str, secciones: list[tuple]) -> bool:
    """Pregunta dónde, guarda y lo abre. Cada sección va en una hoja del mismo archivo."""
    destino = elegir_destino(padre, titulo, "xlsx", "Excel (*.xlsx)")
    if not destino:
        return False
    try:
        escribir_hoja(destino, secciones)
    except OSError as error:
        avisar(padre, "Exportar a Excel", "No se pudo guardar el archivo. Si está abierto en Excel, ciérrelo y repita la acción.", str(error))
        return False
    abrir(destino)
    return True


def elegir_destino(padre, nombre: str, terminacion: str, clase: str) -> Path | None:
    """La ventana de Windows para guardar. Propone la carpeta de exportados, que está en «Documentos»."""
    carpeta = rutas.carpeta_de_exportados()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError:
        carpeta = Path.home()
    limpio = re.sub(r'[<>:"/\\|?*]', "-", nombre)
    elegido, _ = QFileDialog.getSaveFileName(padre, "Dónde guardar el archivo", str(carpeta / f"{limpio}.{terminacion}"), clase)
    return Path(elegido).with_suffix(f".{terminacion}") if elegido else None

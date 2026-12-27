"""Ventana para registrar a varias personas desde un Excel, revisando antes lo que se entendió."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QCheckBox, QFileDialog, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from cmc.datos import personas
from cmc.pantallas.controles import FONDO_AVISO, Lista, llenar, poner_visible, resaltar, tabla
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import DialogoCorto, avisar, texto
from cmc.reglas.personas import CUI, EXTRANJERO
from cmc.tareas import desde_excel

APELLIDOS, NOMBRES, DOCUMENTO, AVISOS, QUE_SE_HARA = range(5)
DECIDIR, NO_AGREGAR = "decidir", "no"


class DialogoDesdeExcel(DialogoCorto):
    """«para» completa la frase del botón, por ejemplo «en el grupo A1». Al aceptar, «ids» son las personas y «resumen» lo que se hizo."""

    def __init__(self, padre, base, para: str = ""):
        super().__init__(padre, "Traer personas desde Excel", f"Agregar {para}".strip(), 980)
        self._base, self._archivo, self._filas = base, None, []
        self._listas: list[Lista] = []
        self.ids: list[str] = []
        self.resumen = ""
        self.columna.addWidget(texto("Sirve una lista con títulos en sus columnas o la planilla de asistencia de una actividad, ya llena en Excel. Aquí se "
                                     "revisa y se corrige. No se guarda nada hasta presionar el botón de abajo."))
        fila = QHBoxLayout()
        elegir, vacia = QPushButton("Elegir el Excel…"), QPushButton("Crear lista para llenar…")
        elegir.clicked.connect(self._al_elegir)
        vacia.clicked.connect(self._al_crear)
        for boton in (elegir, vacia):
            boton.setAutoDefault(False)
            fila.addWidget(boton)
        fila.addStretch()
        self.columna.addLayout(fila)
        self._zona = QWidget()
        interior = QVBoxLayout(self._zona)
        interior.setContentsMargins(0, 0, 0, 0)
        self._que_hay = texto("")
        self.apellidos_primero = QCheckBox("En el archivo, los apellidos van antes que los nombres")
        self.apellidos_primero.toggled.connect(lambda: self.abrir(self._archivo))
        self.tabla = tabla(["Apellidos", "Nombres", "Documento", "Por revisar", "Qué se hará"],
                           anchas=("Apellidos", "Nombres", "Por revisar", "Qué se hará"))
        self.tabla.setMinimumHeight(330)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tabla.cellChanged.connect(self._al_corregir)
        for pieza in (self._que_hay, self.apellidos_primero, self.tabla, texto("Para corregir un nombre o un documento, haga doble clic en él.", "ayuda")):
            interior.addWidget(pieza)
        self.columna.addWidget(self._zona)
        self._zona.hide()

    def _al_crear(self) -> None:
        if destino := elegir_destino(self, "Lista de personas para llenar", "xlsx", "Excel (*.xlsx)"):
            try:
                desde_excel.crear_lista_vacia(destino)
            except OSError as error:
                avisar(self, "No se pudo guardar", "Compruebe que el archivo no esté abierto en Excel.", str(error))

    def _al_elegir(self) -> None:
        elegido, _ = QFileDialog.getOpenFileName(self, "Personas en Excel", "", "Excel (*.xlsx)")
        if elegido:
            self.abrir(Path(elegido))

    def abrir(self, archivo: Path) -> None:
        self.error.hide()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._filas = desde_excel.leer(self._base, archivo, self.apellidos_primero.isChecked())
        except (ValueError, OSError) as error:
            self._filas = []
            self.error.setText(str(error))
            self.error.show()
        finally:
            QApplication.restoreOverrideCursor()
        self._archivo = archivo
        poner_visible(self._zona, bool(self._filas))
        self._mostrar()

    # --- La tabla ---

    def _mostrar(self) -> None:
        self.tabla.blockSignals(True)
        self._listas = []
        llenar(self.tabla, ((f.datos["apellidos"], f.datos["nombres"], _documento(f), "", "") for f in self._filas))
        for n in range(len(self._filas)):
            for columna in (AVISOS, QUE_SE_HARA):
                self.tabla.item(n, columna).setFlags(Qt.ItemFlag.ItemIsEnabled)
            self._listas.append(Lista([]))
            self._listas[n].currentIndexChanged.connect(self._contar)
            self.tabla.setCellWidget(n, QUE_SE_HARA, self._listas[n])
            self.tabla.setRowHeight(n, 40)
            self._poner_opciones(n)
        self.tabla.blockSignals(False)
        self._contar()
        self.ajustar_alto()

    def _poner_opciones(self, n: int) -> None:
        fila, lista = self._filas[n], self._listas[n]
        opciones = [("Decida qué hacer…", DECIDIR)] if fila.ficha is None else []
        opciones += [(f"Su ficha: {p.nombre}" + (f", {personas.fecha_corta(p.nacimiento)}" if p.nacimiento else ""), p.id) for p in fila.parecidas]
        opciones += [] if fila.impide_nueva else [("Persona nueva", "")]
        lista.blockSignals(True)
        lista.clear()
        for nombre, valor in (*opciones, ("No agregar", NO_AGREGAR)):
            lista.addItem(nombre, valor)
        lista.setCurrentIndex(lista.findData(DECIDIR if fila.ficha is None else fila.ficha))
        lista.blockSignals(False)
        avisos = [*fila.avisos, *([] if fila.datos["apellidos"] and fila.datos["nombres"] else ["Falta el nombre o el apellido"]),
                  *(["Se parece a alguien ya registrado"] if fila.ficha is None else [])]
        self.tabla.item(n, AVISOS).setText(". ".join(avisos))
        self.tabla.item(n, AVISOS).setToolTip(f"{fila.lugar}. " + ". ".join(avisos))
        resaltar(self.tabla, n, FONDO_AVISO if avisos else "")

    def _al_corregir(self, n: int, columna: int) -> None:
        """Se cambió un nombre o un documento: se vuelve a buscar si ya tiene ficha."""
        if columna > DOCUMENTO:
            return
        fila, escrito = self._filas[n], " ".join(self.tabla.item(n, columna).text().split())
        if columna == DOCUMENTO:
            desde_excel.poner_documento(fila, escrito)
        else:
            fila.datos["apellidos" if columna == APELLIDOS else "nombres"] = escrito
        desde_excel.comparar(self._base, fila)
        self.tabla.blockSignals(True)
        self._poner_opciones(n)
        self.tabla.blockSignals(False)
        self._contar()

    def _contar(self, *_) -> None:
        elegidas = [lista.currentData() for lista in self._listas]
        nuevas, fuera, faltan = (elegidas.count(v) for v in ("", NO_AGREGAR, DECIDIR))
        partes = [f"Personas nuevas: {nuevas}", f"ya tienen ficha: {len(elegidas) - nuevas - fuera - faltan}"]
        partes += ([f"no se agregan: {fuera}"] if fuera else []) + ([f"faltan por decidir: {faltan}"] if faltan else [])
        self._que_hay.setText(f"{self._archivo.name if self._archivo else ''}. " + ", ".join(partes) + ".")

    def revisar(self) -> None:
        if not self._filas:
            raise ValueError("Elija primero el Excel con las personas.")
        elegidas = []
        for n, (fila, lista) in enumerate(zip(self._filas, self._listas)):
            decision = lista.currentData()
            if decision == NO_AGREGAR:
                continue
            if decision == DECIDIR or not (fila.datos["nombres"] and fila.datos["apellidos"]):
                self.tabla.selectRow(n)
                self.tabla.scrollToItem(self.tabla.item(n, 0))
                raise ValueError("Decida qué hacer con la persona seleccionada, en la última columna." if decision == DECIDIR
                                 else "Escriba los nombres y los apellidos de la persona seleccionada, o elija «No agregar».")
            fila.ficha = decision
            elegidas.append(fila)
        if not elegidas:
            raise ValueError("No quedó ninguna persona por agregar.")
        self._sin_documentos_repetidos(elegidas)
        self.ids, nuevas = desde_excel.guardar(self._base, elegidas)
        self.resumen = f"Personas del Excel: {len(self.ids)}. Fichas nuevas: {nuevas}"

    @staticmethod
    def _sin_documentos_repetidos(filas) -> None:
        vistos = {}
        for fila in filas:
            for tipo, numero in fila.documentos.items():
                otra = vistos.setdefault((tipo, desde_excel.limpiar_documento(numero)), fila)
                if otra is not fila and not (fila.ficha and fila.ficha == otra.ficha):
                    raise ValueError(f"El documento {numero} está en dos personas: {otra.datos['nombres']} {otra.datos['apellidos']} y "
                                     f"{fila.datos['nombres']} {fila.datos['apellidos']}. Corrija uno.")


def _documento(fila) -> str:
    return fila.documentos.get(CUI) or fila.documentos.get(EXTRANJERO) or ""

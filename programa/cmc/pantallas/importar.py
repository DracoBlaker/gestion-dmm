"""Ventana «Importar personas»: trae personas desde un Excel, o se escriben aquí mismo, y todo se revisa y corrige antes de guardar.

Cada persona ocupa uno o varios renglones seguidos, para comparar sin buscar:
  - el primero es lo que trae la lista
  - debajo va su ficha, si ya está registrada, o las fichas que se le parecen, si hay que decidir
  - después, un renglón por cada año, curso o actividad de más
Qué se propone y cómo se guarda está en «cmc/tareas/importar.py».
"""

from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemDelegate, QAbstractItemView, QApplication, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QMenu, QPushButton, QCheckBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from cmc.datos import establecimientos, personas, programas
from cmc.pantallas.controles import TONO, Lista, Opciones, Pintor, dar_aspecto, poner_visible, sugerir
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import DialogoCorto, avisar, texto
from cmc.reglas import importacion as reglas
from cmc.reglas import lugares
from cmc.reglas.personas import Coincidencia
from cmc.tareas import importar
from cmc.tareas.importar import Participacion, Persona

AGREGAR, QUE, REVISAR = range(3)
FIJAS = ("✓", "Qué se hará", "Por revisar")
DECIDIR = "Decida quién es…"
LETRA = Qt.ItemDataRole.UserRole + 5   # «tachada» o «fuerte»
RAZONES = {
    Coincidencia.MISMA: "tiene sus datos", Coincidencia.DOCUMENTO_AJENO: "tiene el mismo documento y otros datos",
    Coincidencia.CODIGO_AJENO: "tiene el mismo código MINEDUC y otros datos", Coincidencia.POSIBLE: "tiene el mismo nombre y la misma fecha",
    Coincidencia.NOMBRE: "tiene un nombre parecido",
}
CON_DATOS, SENCILLOS, CON_ANIOS, TODAS = "datos", "sencillos", "anios", "todas"
RENGLONES_NUEVOS = 15


@dataclass
class Renglon:
    persona: Persona
    que: str                                   # «lista», «ficha», «parecida» o «otro año»
    participacion: Participacion | None = None
    ficha: str = ""


class _PintorDeLista(Pintor):
    """Además de los tonos, tacha el dato que no se usará y abre un editor con sugerencias."""

    def __init__(self, una, ventana):
        super().__init__(una)
        self._ventana = ventana

    def initStyleOption(self, opcion, lugar) -> None:
        super().initStyleOption(opcion, lugar)
        if letra := lugar.data(LETRA):
            opcion.font.setStrikeOut(letra == "tachada")
            opcion.font.setBold(letra == "fuerte")

    def createEditor(self, padre, opcion, lugar) -> QWidget:
        if lugar.column() == QUE:
            lista = Lista(self._ventana.opciones(lugar.row()), padre)
            lista.activated.connect(lambda *_: self._listo(lista))
            QTimer.singleShot(0, lista, lambda: lista.showPopup())
            return lista
        campo = QLineEdit(padre, frame=False)
        campo.setStyleSheet("padding: 0 4px; min-height: 0;")
        if propuestas := self._ventana.propuestas(lugar.row(), lugar.column()):
            sugerir(campo, propuestas)
            if len(propuestas) < 13:  # tan pocas que conviene verlas de una vez
                QTimer.singleShot(0, campo, lambda: campo.completer().complete())
        return campo

    def _listo(self, editor) -> None:
        self.commitData.emit(editor)
        self.closeEditor.emit(editor, QAbstractItemDelegate.EndEditHint.NoHint)

    def setEditorData(self, editor, lugar) -> None:
        if isinstance(editor, Lista):
            editor.setCurrentIndex(max(0, editor.findText(lugar.data() or "")))
        else:
            super().setEditorData(editor, lugar)

    def setModelData(self, editor, modelo, lugar) -> None:
        if isinstance(editor, Lista):
            self._ventana.decidir(lugar.row(), editor.currentData())
        elif editor.text() != (lugar.data() or ""):
            super().setModelData(editor, modelo, lugar)

    def updateEditorGeometry(self, editor, opcion, lugar) -> None:
        editor.setGeometry(opcion.rect)


class _TablaDeLista(QTableWidget):
    """Se usa como una hoja de Excel: se escribe encima, Enter baja, se copia, se pega y se borra."""

    def __init__(self, ventana, columnas):
        super().__init__(0, len(columnas))
        self._ventana = ventana
        dar_aspecto(self, columnas)
        self.setItemDelegate(_PintorDeLista(self, ventana))
        self.setAlternatingRowColors(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ContiguousSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
                             | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setTabKeyNavigation(True)
        nombres = self.verticalHeader()   # el nombre queda siempre a la vista al mover la tabla hacia un lado
        nombres.show()
        nombres.setFixedWidth(210)
        nombres.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        nombres.setTextElideMode(Qt.TextElideMode.ElideRight)
        nombres.setHighlightSections(False)
        self.setCornerButtonEnabled(False)

    def keyPressEvent(self, evento) -> None:
        if evento.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.state() != QAbstractItemView.State.EditingState and (lugar := self.currentIndex()).isValid():
                self.edit(lugar)
        elif evento.matches(QKeySequence.StandardKey.Paste):
            self._ventana.pegar(QApplication.clipboard().text())
        elif evento.matches(QKeySequence.StandardKey.Copy):
            self._ventana.copiar()
        elif evento.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._ventana.borrar()
        else:
            super().keyPressEvent(evento)

    def closeEditor(self, editor, siguiente) -> None:
        super().closeEditor(editor, siguiente)
        if siguiente == QAbstractItemDelegate.EndEditHint.SubmitModelCache and self.currentColumn() > REVISAR:
            abajo = next((n for n in range(self.currentRow() + 1, self.rowCount()) if self._ventana.se_escribe(n) and not self.isRowHidden(n)), None)
            if abajo is not None:
                self.setCurrentCell(abajo, self.currentColumn())


class DialogoImportar(DialogoCorto):
    """«para» completa la frase del botón, por ejemplo «al grupo A1». Al aceptar, «ids» son las personas y «resumen» lo que se hizo."""

    def __init__(self, padre, base, para: str = "", programa_id: str | None = None):
        super().__init__(padre, "Importar personas", f"Importar {para}".strip(), 1180)
        self._base, self._para = base, para
        self._programa_id = programa_id or base.programa_id
        self._archivo: Path | None = None
        self._elegidas: dict[str, str] = {}   # qué es cada columna que no se reconoció
        self._lista = importar.Lista([])
        self._registro = importar.Registro(base, self._programa_id)
        self._renglones: list[Renglon] = []
        self._repetidas: dict[int, tuple[Persona, bool]] = {}
        self._pasos: list[tuple[list[Persona], list[tuple[Persona, dict]]]] = []   # para deshacer
        self._pares: dict[str, list[str]] = {}
        self.ids: list[str] = []
        self.resumen = ""
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint)
        self._armar()

    # --- Lo que se ve ---

    def _armar(self) -> None:
        self._entrada = texto("Traiga una lista de Excel o escríbala aquí mismo. Puede traer datos de años anteriores: cursos, notas y actividades. "
                                     "Todo se revisa y se corrige en esta tabla, y nada se guarda hasta presionar «" + self._accion() + "».")
        self.columna.addWidget(self._entrada)
        arriba = QHBoxLayout()
        for nombre, hacer in (("Elegir el Excel…", self._al_elegir), ("Escribir aquí", self.escribir_aqui), ("Crear archivo para llenar…", self._al_crear)):
            boton = QPushButton(nombre, autoDefault=False)
            boton.clicked.connect(lambda _=False, h=hacer: h())
            arriba.addWidget(boton)
        arriba.addStretch()
        self.columna.addLayout(arriba)

        self._zona = QWidget()
        interior = QVBoxLayout(self._zona)
        interior.setContentsMargins(0, 0, 0, 0)
        self._que_hay = texto("")
        interior.addWidget(self._que_hay)
        self.apellidos_primero = QCheckBox("En el archivo, los apellidos van antes que los nombres")
        self.apellidos_primero.toggled.connect(lambda: self.abrir(self._archivo))
        interior.addWidget(self.apellidos_primero)
        self._sin_reconocer, self._decir_columnas = texto("", "ayuda"), QPushButton("Decir qué son…", objectName="enlace", autoDefault=False)
        self._decir_columnas.clicked.connect(lambda: self._al_decir_columnas())
        fila = QHBoxLayout()
        fila.addWidget(self._sin_reconocer, 1)
        fila.addWidget(self._decir_columnas)
        interior.addLayout(fila)

        self.ver = Lista([("Todas", ""), ("Por revisar", "revisar"), ("Nuevas", "nuevas"), ("Ya registradas", "registradas")])
        self.ver.currentIndexChanged.connect(lambda _: self._filtrar())
        self.columnas = Lista([("Las que traen datos", CON_DATOS), ("Datos sencillos", SENCILLOS), ("Sencillos, años y participación", CON_ANIOS), ("Todas", TODAS)])
        self.columnas.currentIndexChanged.connect(lambda _: self._segun_columnas())
        self._proyecto = Lista([(p.nombre, p.id) for p in programas.todos(self._base) if p.usa("grupos")])
        self._proyecto.setCurrentIndex(max(0, self._proyecto.findData(self._programa_id)))
        self._proyecto.currentIndexChanged.connect(lambda _: self._al_elegir_proyecto())
        self._rotulo_proyecto = texto("Proyecto de los cursos:")
        opciones = QHBoxLayout()
        for rotulo, lista in ((texto("Personas:"), self.ver), (texto("Columnas:"), self.columnas), (self._rotulo_proyecto, self._proyecto)):
            rotulo.setWordWrap(False)
            opciones.addWidget(rotulo)
            opciones.addWidget(lista)
        opciones.addStretch()
        interior.addLayout(opciones)

        self.tabla = _TablaDeLista(self, [*FIJAS, *(c.titulo for c in reglas.COLUMNAS)])
        self.tabla.setMinimumHeight(230)
        for n, c in enumerate(reglas.COLUMNAS, len(FIJAS)):
            self.tabla.horizontalHeaderItem(n).setToolTip(c.que)
        self.tabla.itemChanged.connect(self._al_cambiar)
        self.tabla.cellClicked.connect(self._al_tocar)
        self.tabla.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabla.customContextMenuRequested.connect(lambda lugar: self.menu(self.tabla.indexAt(lugar)).popup(self.tabla.viewport().mapToGlobal(lugar)))
        interior.addWidget(self.tabla, 1)
        interior.addWidget(texto("Doble clic: corregir. También se puede pegar desde Excel. Verde: se completará. Amarillo: no coinciden, toque el que debe quedar. Rojo: por revisar. "
                                 "Clic derecho: más opciones.", "ayuda"))

        self._entre_distintos = QWidget()
        fila = QHBoxLayout(self._entre_distintos)
        fila.setContentsMargins(0, 0, 0, 0)
        rotulo = texto("Donde la lista y la ficha no coinciden, dejar:")
        rotulo.setWordWrap(False)
        fila.addWidget(rotulo)
        self.gana = Opciones([("Lo de la ficha", "ficha"), ("Lo de la lista", "lista")])
        self.gana.poner("ficha")
        self.gana.cambio.connect(lambda: self._al_elegir_quien_gana())
        fila.addWidget(self.gana)
        fila.addStretch()
        interior.addWidget(self._entre_distintos)
        self._que_falta = QWidget()   # proyectos y actividades que no existen todavía
        self._formulario_falta = QFormLayout(self._que_falta)
        self._formulario_falta.setContentsMargins(0, 0, 0, 0)
        interior.addWidget(self._que_falta)
        self.columna.addWidget(self._zona, 1)
        self._zona.hide()
        QShortcut(QKeySequence.StandardKey.Undo, self, lambda: self.deshacer())

    def _accion(self) -> str:
        return f"Importar {self._para}".strip()

    def _al_crear(self) -> None:
        if destino := elegir_destino(self, "Personas para importar", "xlsx", "Excel (*.xlsx)"):
            try:
                importar.crear_archivo(destino)
            except OSError as error:
                avisar(self, "No se pudo guardar", "Compruebe que el archivo no esté abierto en Excel.", str(error))

    def _al_elegir(self) -> None:
        elegido, _ = QFileDialog.getOpenFileName(self, "Personas en Excel", "", "Excel (*.xlsx)")
        if elegido:
            self._elegidas = {}
            self.abrir(Path(elegido))

    def abrir(self, archivo: Path) -> None:
        self.error.hide()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._leer_registro()
            self._lista = importar.leer(archivo, self.apellidos_primero.isChecked(), self._elegidas)
            for p in self._lista.personas:
                self._registro.comparar(p)
        except (ValueError, OSError) as error:
            self._lista = importar.Lista([])
            self.error.setText(str(error))
            self.error.show()
        finally:
            QApplication.restoreOverrideCursor()
        self._archivo = archivo
        self._pasos = []
        self._mostrar(CON_DATOS)

    def _leer_registro(self) -> None:
        decididos = self._registro.decididos
        self._registro = importar.Registro(self._base, self._registro.programa_id)
        self._registro.decididos = decididos

    def escribir_aqui(self) -> None:
        """Agrega renglones en blanco. Con la tabla vacía, además la muestra."""
        nueva = not self._lista.personas
        if nueva:
            self._leer_registro()
        primero = len(self._renglones)
        if not nueva:
            self._recordar([])
        self._lista.personas += [importar.persona_vacia() for _ in range(RENGLONES_NUEVOS)]
        if nueva:
            self._archivo = None
            self._mostrar(SENCILLOS)
        else:
            self._poner_todos()
        self.tabla.setCurrentCell(primero, self._columna("apellidos"))
        self.tabla.setFocus()

    def _mostrar(self, columnas: str) -> None:
        poner_visible(self._zona, bool(self._lista.personas))
        poner_visible(self._entrada, not self._lista.personas)   # deja más espacio a la tabla
        poner_visible(self.apellidos_primero, self._lista.en_una_columna)
        sin = self._lista.sin_reconocer
        self._sin_reconocer.setText("" if not sin else "No se sabe qué dato es: " + ", ".join(f"«{t}»" for t in sin) + ". No se usará.")
        for pieza in (self._sin_reconocer, self._decir_columnas):
            poner_visible(pieza, bool(sin))
        self.columnas.setCurrentIndex(self.columnas.findData(columnas))
        self._poner_todos()
        self._segun_columnas()
        if self._lista.personas:
            self.resize(max(self.width(), min(1500, self.screen().availableGeometry().width() - 60)), max(self.height(), 760))
        self.ajustar_alto()

    # --- La tabla ---

    @staticmethod
    def _columna(clave: str) -> int:
        return len(FIJAS) + next(n for n, c in enumerate(reglas.COLUMNAS) if c.clave == clave)

    @staticmethod
    def _clave(columna: int) -> str:
        return reglas.COLUMNAS[columna - len(FIJAS)].clave if columna >= len(FIJAS) else ""

    def _renglones_de(self, p: Persona) -> list[Renglon]:
        unos = [Renglon(p, "lista", p.participaciones[0] if p.participaciones else None)]
        if p.ficha and not p.sin_novedad:
            unos.append(Renglon(p, "ficha", ficha=p.ficha))
        elif p.ficha is None:
            unos += [Renglon(p, "parecida", ficha=x.id) for x in p.parecidas]
        return unos + [Renglon(p, "otro año", x) for x in p.participaciones[1:]]

    def _poner_todos(self) -> None:
        self._repetidas = importar.repetidas(self._lista.personas)
        self._renglones = [r for p in self._lista.personas for r in self._renglones_de(p)]
        with QSignalBlocker(self.tabla):
            self.tabla.setUpdatesEnabled(False)
            self.tabla.setRowCount(0)
            self.tabla.setRowCount(len(self._renglones))
            for n in range(len(self._renglones)):
                self._poner_renglon(n)
            self.tabla.setUpdatesEnabled(True)
        self._segun_lista()

    def _rehacer(self, p: Persona) -> None:
        """Vuelve a poner los renglones de una persona. Si cambió su cantidad, se agregan o quitan justo debajo del primero."""
        antes = [n for n, r in enumerate(self._renglones) if r.persona is p]
        nuevos = self._renglones_de(p)
        with QSignalBlocker(self.tabla):
            for _ in range(len(nuevos) - len(antes)):
                self.tabla.insertRow(antes[0] + 1)
            for _ in range(len(antes) - len(nuevos)):
                self.tabla.removeRow(antes[0] + 1)
            self._renglones[antes[0]:antes[-1] + 1] = nuevos
            for n in range(antes[0], antes[0] + len(nuevos)):
                self._poner_renglon(n)

    def _poner_renglon(self, n: int) -> None:
        r = self._renglones[n]
        p, base = r.persona, "suave_fondo" if r.que in ("ficha", "parecida") else ""
        nombre = {"lista": p.nombre if p.textos else "", "ficha": "      Su ficha", "parecida": "      Se le parece", "otro año": "      Otro año o curso"}[r.que]
        rotulo = QTableWidgetItem(nombre)
        rotulo.setToolTip(p.lugar and f"{p.nombre}\n{p.lugar}")
        self.tabla.setVerticalHeaderItem(n, rotulo)
        fijo = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        marca = self._celda(n, AGREGAR, "", base)
        if r.que == "lista" and p.textos:
            de_mas = self._no_hace_falta(p)
            marca.setFlags(Qt.ItemFlag.ItemIsUserCheckable | (Qt.ItemFlag.NoItemFlags if de_mas else Qt.ItemFlag.ItemIsEnabled))
            marca.setCheckState(Qt.CheckState.Checked if p.incluir and not de_mas else Qt.CheckState.Unchecked)
            marca.setToolTip("Ya está registrada con estos datos: no hay nada que agregar" if de_mas else "Quite la marca para no importar a esta persona")
        else:
            marca.setData(Qt.ItemDataRole.CheckStateRole, None)
            marca.setFlags(fijo)
        que = self._celda(n, QUE, self._que_se_hara(r), base or ("rojo_claro" if r.que == "lista" and p.ficha is None else ""), "fuerte" if r.que == "parecida" else "")
        que.setFlags(fijo | (Qt.ItemFlag.ItemIsEditable if r.que == "lista" and p.textos else Qt.ItemFlag.NoItemFlags))
        dudas = self._dudas(r)
        self._celda(n, REVISAR, dudas, base).setFlags(fijo)
        distintos = p.distintos() if p.ficha else set()
        for columna, c in enumerate(reglas.COLUMNAS, len(FIJAS)):
            if c.es_de_la_persona:
                dicho, tono, letra, explica = self._dato(r, c.clave, distintos)
            elif r.participacion or (r.que == "lista" and p.textos):
                dicho, tono, letra, explica = self._dato_de(r.participacion, c.clave)
            else:
                dicho = tono = letra = explica = ""
            celda = self._celda(n, columna, dicho, tono or base, letra, explica)
            escribible = r.que == "lista" or (r.que == "otro año" and not c.es_de_la_persona)
            celda.setFlags(fijo | (Qt.ItemFlag.ItemIsEditable if escribible else Qt.ItemFlag.NoItemFlags))

    def _celda(self, n: int, columna: int, dicho: str, tono: str = "", letra: str = "", explica: str = "") -> QTableWidgetItem:
        celda = self.tabla.item(n, columna)
        if celda is None:
            celda = QTableWidgetItem()
            self.tabla.setItem(n, columna, celda)
        celda.setText(dicho)
        celda.setData(TONO, tono)
        celda.setData(LETRA, letra)
        celda.setToolTip("\n".join(filter(None, (dicho, explica))))
        return celda

    def _dato(self, r: Renglon, clave: str, distintos: set[str]) -> tuple[str, str, str, str]:
        """Lo que se ve de un dato de la persona: texto, tono, letra y explicación."""
        p = r.persona
        escrito = _bien_escrito(clave, p.textos.get(clave, ""))
        if r.que == "otro año":
            return "", "", "", ""
        if r.que == "parecida":
            suyo = reglas.mostrar(clave, self._registro.datos_de(r.ficha).get(clave))
            otro = bool(suyo and escrito and not reglas.son_iguales(clave, suyo, escrito))
            return suyo, "aviso" if otro else "", "", "No coincide con la lista" if otro else ""
        suyo = reglas.mostrar(clave, p.registrados.get(clave))
        if clave in distintos:
            de_la_lista = clave in p.del_archivo
            queda = de_la_lista == (r.que == "lista")
            return (escrito if r.que == "lista" else suyo), "aviso", "fuerte" if queda else "tachada", "Este dato queda" if queda else "Toque aquí para dejar este"
        if r.que == "ficha":
            if clave == "observaciones" and escrito:
                return " / ".join(reglas.juntar_textos(suyo, escrito).splitlines()), "verde_claro", "", "Se juntan las de la ficha y las de la lista"
            return (suyo, "", "", "") if suyo or clave in p.avisos else (escrito, "verde_claro" if escrito else "", "", "Se agregará a su ficha" if escrito else "")
        if clave in p.avisos:
            return escrito, "rojo_claro", "", p.avisos[clave]
        if not escrito and suyo:
            return suyo, "verde_claro", "", "Tomado de su ficha"
        if not escrito and clave in p.provisionales:
            return "", "rojo_claro", "", f"Decía «{p.provisionales[clave]}», que no es un dato: quedará vacío si no lo escribe"
        return escrito, "", "", ""

    @staticmethod
    def _dato_de(x: Participacion | None, clave: str) -> tuple[str, str, str, str]:
        if x is None:
            return "", "", "", ""
        escrito = _bien_escrito(clave, x.textos.get(clave, ""))
        if clave in x.avisos:
            return escrito, "rojo_claro", "", x.avisos[clave]
        if clave in x.provisionales and not escrito:
            return "", "rojo_claro", "", f"Decía «{x.provisionales[clave]}», que no es un dato"
        return escrito, "", "", "Ya está en su historial" if x.ya_estaba else ""

    def _no_hace_falta(self, p: Persona) -> bool:
        """Ya registrada y sin nada nuevo. Si se importa a un grupo o a una lista, igual hace falta."""
        return p.sin_novedad and not self._para

    def _que_se_hara(self, r: Renglon) -> str:
        p = r.persona
        if r.que == "ficha":
            return "Ya registrada"
        if r.que == "parecida":
            return "Es esta persona"
        if r.que == "otro año":
            return "Ya está en su historial" if r.participacion.ya_estaba else "Agregar a su historial"
        if not p.textos:
            return ""
        if p.ficha is None:
            return DECIDIR
        return "Persona nueva" if not p.ficha else "Ya está registrada" if p.sin_novedad else "Completar su ficha" if p.cambios() else "Agregar a su historial"

    def _dudas(self, r: Renglon) -> str:
        p = r.persona
        if r.que == "parecida":
            caso = next(x.caso for x in p.parecidas if x.id == r.ficha)
            return RAZONES[caso][0].upper() + RAZONES[caso][1:]
        partes = []
        if r.que == "lista" and p.textos:
            partes += p.avisos.values()
            partes += [f"«{dicho}» en {reglas.POR_CLAVE[c].titulo.lower()}" for c, dicho in p.provisionales.items() if c not in p.registrados or not p.registrados[c]]
            if p.ficha and not p.sin_novedad and any(x.id == p.ficha and x.caso == Coincidencia.NOMBRE for x in p.parecidas):
                partes.append("Solo coincide el nombre: compruebe que sea la misma persona")
            if id(p) in self._repetidas:
                partes.append(f"Se parece a {self._repetidas[id(p)][0].nombre}, de esta misma lista")
        if r.participacion:
            partes += r.participacion.avisos.values()
        return ". ".join(partes)

    def se_escribe(self, n: int) -> bool:
        return self._renglones[n].que in ("lista", "otro año")

    # --- Lo que cambia alrededor de la tabla ---

    def _segun_lista(self) -> None:
        """Pone al día las cuentas y las decisiones que valen para toda la lista."""
        self.error.hide()   # lo que decía ya se atendió
        vivas = [p for p in self._lista.personas if p.textos]
        van = [p for p in vivas if p.incluir and not self._no_hace_falta(p)]
        partes = [f"Personas en la lista: {len(vivas)}", f"nuevas: {sum(p.ficha == '' for p in van)}",
                  f"ya registradas: {sum(bool(p.ficha) for p in vivas)}"]
        if completan := sum(bool(p.ficha and p.cambios()) for p in van):
            partes.append(f"fichas por completar: {completan}")
        if anios := sum(not x.ya_estaba for p in van for x in p.participaciones):
            partes.append(f"años y actividades por agregar: {anios}")
        if faltan := sum(p.ficha is None for p in van):
            partes.append(f"por decidir: {faltan}")
        if fuera := sum(not p.incluir for p in vivas):
            partes.append(f"no se importan: {fuera}")
        self._que_hay.setText((f"{self._archivo.name}. " if self._archivo else "") + ", ".join(partes) + ".")
        poner_visible(self._entre_distintos, any(p.distintos() for p in van))
        sueltos = any(not x.textos.get("p_proyecto") and not x.textos.get("p_actividad") for p in van for x in p.participaciones)
        for pieza in (self._rotulo_proyecto, self._proyecto):
            poner_visible(pieza, sueltos and self._proyecto.count() > 0)
        self._segun_faltantes()
        self._filtrar()

    def _segun_faltantes(self) -> None:
        faltan = importar.sin_destino(self._registro, self._lista.personas)
        if self._que_falta.property("cuales") != (cuales := sorted(f"{c} {n}" for c, n in faltan)):
            self._que_falta.setProperty("cuales", cuales)
            while self._formulario_falta.rowCount():
                self._formulario_falta.removeRow(0)
            for (clase, buscado), (nombre, cuantas) in faltan.items():
                es_proyecto = clase == "proyecto"
                lista = Lista([("Decida qué hacer…", ""), (f"Crear {'el proyecto' if es_proyecto else 'la actividad'} «{nombre}»", "crear")])
                for otro, valor in self._existentes(clase):
                    lista.addItem(f"Es «{otro}»", valor)
                lista.setCurrentIndex(max(0, lista.findData(self._registro.decididos.get((clase, buscado), ""))))
                lista.currentIndexChanged.connect(lambda _, l=lista, clave=(clase, buscado): self._al_decidir_destino(clave, l.currentData()))
                veces = "1 vez" if cuantas == 1 else f"{cuantas} veces"
                self._formulario_falta.addRow(f"No existe {'el proyecto' if es_proyecto else 'la actividad'} «{nombre}» ({veces}):", lista)
        poner_visible(self._que_falta, bool(faltan))

    def _existentes(self, clase: str) -> list[tuple[str, str]]:
        if clase == "proyecto":
            return [(p.nombre, p.id) for p in programas.todos(self._base)]
        return [(f["titulo"] + (f", {personas.fecha_corta(f['dia'])}" if f["dia"] else ""), f["id"]) for f in self._base.filas(
            """SELECT a.id, a.titulo, MIN(f.fecha) AS dia FROM actividad a LEFT JOIN actividad_fecha f ON f.actividad_id = a.id AND f.anulado_en IS NULL
               WHERE a.anulado_en IS NULL GROUP BY a.id ORDER BY dia DESC LIMIT 300""")]

    def _al_decidir_destino(self, clave: tuple[str, str], decidido: str) -> None:
        self._registro.decididos.pop(clave, None)
        if decidido:
            self._registro.decididos[clave] = decidido
        self._revisar_todas()

    def _al_elegir_proyecto(self) -> None:
        self._registro.programa_id = self._proyecto.currentData()
        self._revisar_todas()

    def _revisar_todas(self) -> None:
        for p in self._lista.personas:
            self._registro.revisar(p)
        self._poner_todos()

    def _al_elegir_quien_gana(self) -> None:
        self._recordar(self._lista.personas)
        for p in self._lista.personas:
            p.del_archivo = p.distintos() if self.gana.valor() == "lista" else set()
        self._poner_todos()

    def _segun_columnas(self) -> None:
        cuales = self.columnas.currentData()
        grupos = {SENCILLOS: (reglas.SENCILLA, reglas.CONTACTO), CON_ANIOS: (reglas.SENCILLA, reglas.CONTACTO, reglas.TRAYECTORIA)}.get(cuales)
        con_datos = {c for p in self._lista.personas for d in (p, *p.participaciones) for c in (*d.textos, *d.provisionales, *d.avisos)}
        for n, c in enumerate(reglas.COLUMNAS, len(FIJAS)):
            self.tabla.setColumnHidden(n, not (c.clave in con_datos or c.clave in ("apellidos", "nombres") if cuales == CON_DATOS else cuales == TODAS or c.grupo in grupos))
        self._medir()

    def _medir(self) -> None:
        """Cada columna, del ancho de lo que tiene, sin pasarse."""
        self.tabla.setColumnWidth(AGREGAR, 40)
        for n in range(1, self.tabla.columnCount()):
            if not self.tabla.isColumnHidden(n):
                self.tabla.resizeColumnToContents(n)
                self.tabla.setColumnWidth(n, min(max(self.tabla.columnWidth(n) + 16, 180 if n == QUE else 110), 320 if n == REVISAR else 240))

    def _filtrar(self) -> None:
        cual = self.ver.currentData()
        for n, r in enumerate(self._renglones):
            p = r.persona
            se_ve = (not cual or (cual == "nuevas" and p.ficha == "") or (cual == "registradas" and bool(p.ficha))
                     or (cual == "revisar" and (p.ficha is None or any(self._dudas(x) for x in self._renglones_de(p)) or bool(p.distintos()))))
            self.tabla.setRowHidden(n, not se_ve)

    # --- Corregir ---

    def _recordar(self, cuales: list[Persona]) -> None:
        """Guarda cómo estaba, para poder deshacer."""
        self._pasos.append((list(self._lista.personas), [(p, deepcopy(p.__dict__)) for p in cuales]))
        del self._pasos[:-50]

    def deshacer(self) -> None:
        if self._pasos:
            self._lista.personas[:], antes = self._pasos.pop()
            for p, datos in antes:
                p.__dict__.update(datos)
            self._poner_todos()

    def _al_cambiar(self, celda: QTableWidgetItem) -> None:
        r = self._renglones[celda.row()]
        if celda.column() == AGREGAR:
            r.persona.incluir = celda.checkState() == Qt.CheckState.Checked
            self._segun_lista()
        elif celda.column() > REVISAR:
            self._recordar([r.persona])
            self._escribir(r, self._clave(celda.column()), celda.text())
            self._al_corregir([r.persona])

    def _escribir(self, r: Renglon, clave: str, escrito: str) -> None:
        p = r.persona
        if clave in reglas.DE_LA_PARTICIPACION:
            if r.participacion is None:
                if not escrito.strip():
                    return
                r.participacion = Participacion(p.lugar, {})
                p.participaciones.append(r.participacion)
            importar.escribir(r.participacion, clave, escrito)
            if not r.participacion.textos and not r.participacion.provisionales:
                p.participaciones = [x for x in p.participaciones if x is not r.participacion]
            return
        p.notas.pop(clave, None)
        importar.escribir(p, clave, escrito)
        p.del_archivo.add(clave)   # si lo escribió, es lo que quiere dejar

    def _al_corregir(self, cuales: list[Persona], comparar: bool | None = None) -> None:
        """Vuelve a buscar su ficha, salvo que ya se haya decidido cuál es."""
        for p in cuales:
            if comparar is False or p.ficha or not (p.textos.get("nombres") and p.textos.get("apellidos")):
                self._registro.revisar(p)
            else:
                escritos = p.del_archivo
                self._registro.comparar(p)
                p.del_archivo |= escritos
        self._repetidas = importar.repetidas(self._lista.personas)
        if len(cuales) > 5:
            self._poner_todos()
        else:
            for p in cuales:
                self._rehacer(p)
            self._segun_lista()

    def opciones(self, n: int) -> list[tuple[str, str | None]]:
        """Lo que se puede hacer con esa persona."""
        p = self._renglones[n].persona
        pares = [(DECIDIR, "decidir")] if p.ficha is None else []
        pares += [(f"Es {x.nombre}" + (f", {personas.fecha_corta(x.nacimiento)}" if x.nacimiento else ""), x.id) for x in p.parecidas]
        return pares + ([] if p.impide_nueva else [("Persona nueva", "")])

    def decidir(self, n: int, ficha: str | None) -> None:
        if ficha == "decidir" or ficha is None:
            return
        p = self._renglones[n].persona
        self._recordar([p])
        self._registro.elegir_ficha(p, ficha)
        if self.gana.valor() == "lista":
            p.del_archivo = p.distintos()
        self._al_corregir([p], comparar=False)

    def _al_tocar(self, n: int, columna: int) -> None:
        r = self._renglones[n]
        p, clave = r.persona, self._clave(columna)
        if columna == QUE and r.que == "parecida":
            self.decidir(n, r.ficha)
        elif columna == QUE and r.que == "lista" and p.parecidas:
            self.tabla.editItem(self.tabla.item(n, columna))
        elif r.que in ("lista", "ficha") and clave and clave in p.distintos():
            if (r.que == "lista") != (clave in p.del_archivo):
                self._recordar([p])
                p.del_archivo ^= {clave}
                self._rehacer(p)
                self._segun_lista()

    def propuestas(self, n: int, columna: int) -> list[str]:
        """Lo que se ofrece al escribir en esa columna: el catálogo y lo que ya se ha usado."""
        clave, r = self._clave(columna), self._renglones[n]
        if clave in ("municipio", "nacimiento_municipio"):
            return lugares.municipios_de(r.persona.textos.get("departamento" if clave == "municipio" else "nacimiento_departamento", ""))
        if fijas := reglas.POR_CLAVE[clave].opciones:
            return list(fijas)
        if clave not in self._pares:
            self._pares[clave] = self._ya_usados(clave)
        return self._pares[clave]

    def _ya_usados(self, clave: str) -> list[str]:
        if clave == "p_proyecto":
            return [nombre for nombre, _ in self._existentes("proyecto")]
        if clave == "p_actividad":
            return [f["titulo"] for f in self._base.filas("SELECT DISTINCT titulo FROM actividad WHERE anulado_en IS NULL ORDER BY titulo")]
        if clave == "p_establecimiento":
            return establecimientos.para_elegir(self._base)
        if clave in ("p_curso", "p_recibido"):
            return [f["nombre"] for f in self._base.filas("SELECT DISTINCT nombre FROM curso WHERE anulado_en IS NULL ORDER BY nombre")]
        if clave == "p_grupo":
            return [f["codigo"] for f in self._base.filas("SELECT DISTINCT codigo FROM grupo WHERE anulado_en IS NULL ORDER BY codigo")]
        if clave in ("direccion", "nacimiento_direccion", "actividad_laboral"):
            return [f[clave] for f in self._base.filas(f"SELECT DISTINCT {clave} FROM persona WHERE trim(coalesce({clave}, '')) <> '' AND anulado_en IS NULL ORDER BY 1")]
        return []

    # --- Como en una hoja de Excel ---

    def _celdas_elegidas(self) -> list[tuple[Renglon, str]]:
        lugares_ = [(i.row(), i.column()) for i in self.tabla.selectedIndexes()]
        return [(self._renglones[n], self._clave(c)) for n, c in lugares_ if c > REVISAR and not self.tabla.isColumnHidden(c) and not self.tabla.isRowHidden(n)
                and self.tabla.item(n, c).flags() & Qt.ItemFlag.ItemIsEditable]

    def copiar(self) -> None:
        tramo = self.tabla.selectedRanges()
        if tramo:
            columnas = [c for c in range(tramo[0].leftColumn(), tramo[0].rightColumn() + 1) if not self.tabla.isColumnHidden(c)]
            QApplication.clipboard().setText("\n".join("\t".join(self.tabla.item(n, c).text() for c in columnas)
                                                       for n in range(tramo[0].topRow(), tramo[0].bottomRow() + 1) if not self.tabla.isRowHidden(n)))

    def borrar(self) -> None:
        self._cambiar([(r, clave, "") for r, clave in self._celdas_elegidas()])

    def pegar(self, copiado: str) -> None:
        """Pega desde la celda elegida hacia abajo y a la derecha. Si faltan renglones, los agrega."""
        filas = [f.split("\t") for f in copiado.replace("\r", "").rstrip("\n").split("\n")]
        columna = max(self.tabla.currentColumn(), len(FIJAS))
        columnas = [c for c in range(columna, self.tabla.columnCount()) if not self.tabla.isColumnHidden(c)]
        desde = max(self.tabla.currentRow(), 0)
        destinos = [r for n, r in enumerate(self._renglones[desde:], desde) if r.que == "lista" and not self.tabla.isRowHidden(n)]
        self._recordar([r.persona for r in destinos[:len(filas)]])
        while len(destinos) < len(filas):
            nueva = importar.persona_vacia()
            self._lista.personas.append(nueva)
            destinos.append(Renglon(nueva, "lista"))
        self._cambiar([(r, self._clave(c), escrito) for r, fila in zip(destinos, filas) for c, escrito in zip(columnas, fila)], recordar=False, todos=True)

    def _cambiar(self, cambios: list[tuple[Renglon, str, str]], recordar: bool = True, todos: bool = False) -> None:
        cuales = list({id(r.persona): r.persona for r, _, _ in cambios}.values())
        if not cuales:
            return
        if recordar:
            self._recordar(cuales)
        for r, clave, escrito in cambios:
            self._escribir(r, clave, escrito)
        self._al_corregir(cuales)
        if todos:
            self._poner_todos()

    def menu(self, lugar) -> QMenu:
        """Lo que se puede hacer con un clic derecho."""
        menu = QMenu(self.tabla)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        if not lugar.isValid():
            return menu
        r = self._renglones[lugar.row()]
        p, clave = r.persona, self._clave(lugar.column())
        dicho = lugar.data() or ""
        if clave and dicho:
            vacias = [(x, clave, dicho) for n, x in enumerate(self._renglones) if self.se_escribe(n) and x.persona.textos and x.persona.incluir
                      and (x.que == "lista" if clave in reglas.DE_LA_PERSONA else x.participacion) and not self.tabla.item(n, lugar.column()).text()]
            menu.addAction(f"Poner «{dicho}» donde «{reglas.POR_CLAVE[clave].titulo}» está vacío ({len(vacias)})", lambda: self._cambiar(vacias)).setEnabled(bool(vacias))
        if p.textos:
            menu.addAction("Agregar otro año, curso o actividad de esta persona", lambda: self._otro_anio(p))
        if r.participacion and (r.que == "otro año" or r.participacion.textos):
            menu.addAction("Quitar este año o curso de la lista", lambda: self._quitar_participacion(r))
        if id(p) in self._repetidas:
            otra = self._repetidas[id(p)][0]
            menu.addAction(f"Es la misma persona que «{otra.nombre}»: unir sus renglones", lambda: self._unir(otra, p))
        menu.addAction("Quitar a esta persona de la lista", lambda: self._quitar(p))
        menu.addSeparator()
        menu.addAction("Agregar renglones en blanco", self.escribir_aqui)
        menu.addAction("Deshacer", self.deshacer).setEnabled(bool(self._pasos))
        return menu

    def _otro_anio(self, p: Persona) -> None:
        self._recordar([p])
        if not p.participaciones:
            p.participaciones.append(Participacion(p.lugar, {}))
        p.participaciones.append(Participacion(p.lugar, {}))
        if self.columnas.currentData() != TODAS:
            self.columnas.setCurrentIndex(self.columnas.findData(CON_ANIOS))
        self._al_corregir([p], comparar=False)

    def _quitar_participacion(self, r: Renglon) -> None:
        self._recordar([r.persona])
        r.persona.participaciones = [x for x in r.persona.participaciones if x is not r.participacion]
        self._al_corregir([r.persona], comparar=False)

    def _unir(self, queda: Persona, otra: Persona) -> None:
        self._recordar([queda, otra])
        importar.unir(self._lista.personas, queda, otra)
        self._poner_todos()
        self._al_corregir([queda])

    def _quitar(self, p: Persona) -> None:
        self._recordar([])
        self._lista.personas = [x for x in self._lista.personas if x is not p]
        self._poner_todos()

    def _al_decir_columnas(self) -> None:
        ventana = _DialogoColumnas(self, self._lista.sin_reconocer)
        if ventana.exec():
            self.usar_columnas(ventana.elegidas)

    def usar_columnas(self, elegidas: dict[str, str]) -> None:
        self._elegidas |= elegidas
        if not set(elegidas.values()) <= set(reglas.DE_LA_PERSONA):
            self.abrir(self._archivo)   # años y nombres completos cambian cómo se juntan las filas: se lee otra vez
            return
        self._recordar(self._lista.personas)
        for p in self._lista.personas:
            for titulo, clave in elegidas.items():
                if titulo in p.sueltos and not p.textos.get(clave):
                    importar.escribir(p, clave, p.sueltos[titulo])
        self._lista.sin_reconocer = [t for t in self._lista.sin_reconocer if t not in elegidas]
        self._al_corregir(self._lista.personas)
        self._mostrar(self.columnas.currentData())

    # --- Guardar ---

    def revisar(self) -> None:
        self._lista.personas, todas = [p for p in self._lista.personas if p.textos or p.participaciones], self._lista.personas
        try:
            van = [p for p in self._lista.personas if p.incluir and not self._no_hace_falta(p)]
            if not self._lista.personas:
                raise ValueError("Elija primero un Excel o escriba a las personas.")
            if not van:
                raise ValueError("No hay nada que importar: nadie tiene marca, o todas las personas ya están registradas con esos datos.")
            for p in van:  # un renglón de participación que quedó en blanco no cuenta
                p.participaciones = [x for x in p.participaciones if x.textos]
            if impide := importar.que_impide(self._registro, van):
                self._llevar_a(*impide[:2])
                raise ValueError(impide[2])
            hecho = importar.guardar(self._registro, importar.Lista(van, self._lista.nombre))
        except ValueError:
            self._lista.personas = todas
            raise
        self.ids = hecho.ids
        partes = [f"Personas importadas: {len(hecho.ids)}", f"fichas nuevas: {hecho.nuevas}"]
        partes += [f"fichas completadas: {hecho.completadas}"] * bool(hecho.completadas) + [f"años y actividades agregados: {hecho.registros}"] * bool(hecho.registros)
        partes += ["se creó " + " y ".join(f"«{n}»" for n in hecho.creados)] * bool(hecho.creados)
        self.resumen = ", ".join(partes)

    def _llevar_a(self, p: Persona, clave: str) -> None:
        self.ver.setCurrentIndex(0)
        n = next((n for n, r in enumerate(self._renglones) if r.persona is p and (clave not in reglas.DE_LA_PARTICIPACION or r.participacion
                  and clave in r.participacion.avisos)), None)
        if n is not None:
            columna = self._columna(clave) if clave else QUE
            self.tabla.setColumnHidden(columna, False)
            self.tabla.setCurrentCell(n, columna)
            self.tabla.scrollToItem(self.tabla.item(n, columna), QAbstractItemView.ScrollHint.PositionAtCenter)


class _DialogoColumnas(DialogoCorto):
    """Para un Excel con títulos propios: qué dato es cada columna."""

    def __init__(self, padre, titulos: list[str]):
        super().__init__(padre, "Columnas que no se reconocieron", "Usar estas columnas")
        self.columna.addWidget(texto("Elija qué dato es cada una. Las que deje sin elegir no se usarán."))
        self.elegidas: dict[str, str] = {}
        self._listas = {}
        for titulo in titulos:
            self._listas[titulo] = Lista([("No usar", ""), ("Nombre completo", reglas.COMPLETO), *((c.titulo, c.clave) for c in reglas.COLUMNAS)])
            self.formulario.addRow(f"«{titulo}»", self._listas[titulo])

    def revisar(self) -> None:
        self.elegidas = {t: lista.currentData() for t, lista in self._listas.items() if lista.currentData()}


def _bien_escrito(clave: str, escrito: str) -> str:
    """Lo escrito, como quedará guardado; si no se entiende, tal como está."""
    try:
        return reglas.mostrar(clave, reglas.entender(clave, escrito)) or escrito
    except ValueError:
        return escrito

"""Revisar fichas parecidas y unir dos o más en una, viendo y corrigiendo cómo queda."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QPushButton, QRadioButton, QScrollArea, QStackedWidget,
    QVBoxLayout, QWidget,
)

from cmc.datos import personas
from cmc.pantallas.comparar import DOCUMENTOS, ficha_para_comparar, legible
from cmc.pantallas.controles import Lista, elegidas, leer_control, llenar, poner_en_control, poner_visible, tabla
from cmc.pantallas.escritura import Campo, Fecha
from cmc.pantallas.piezas import texto
from cmc.reglas import catalogos
from cmc.reglas.personas import NOMBRE_DEL_DOCUMENTO, Coincidencia
from cmc.tareas import parecidas

RAZONES = {
    Coincidencia.MISMA: "Mismo documento", Coincidencia.DOCUMENTO_AJENO: "Mismo documento, otros datos",
    Coincidencia.CODIGO_AJENO: "Mismo código MINEDUC, otros datos", Coincidencia.POSIBLE: "Mismo nombre y fecha", Coincidencia.NOMBRE: "Nombre parecido",
}


class DialogoParecidas(QDialog):
    """Primero la lista de grupos; al elegir uno, sus fichas. Después de cada decisión regresa a la lista.

    Con «ids» empieza en esas fichas, sin buscar otras. Al cerrar, «uniones» y «separadas» tienen lo hecho, para poder deshacerlo.
    """

    def __init__(self, padre, base, ids=()):
        super().__init__(padre)
        self.setWindowTitle("Unir fichas repetidas")
        self.resize(1040, 700)
        self._base, self._grupos, self._solo = base, [], bool(ids)
        self._ignoradas: set[tuple[str, ...]] = set()  # solo en esta consulta: al abrir la ventana otra vez, aparecen
        self.uniones: list[tuple[tuple[str, ...], str]] = []
        self.separadas: list[tuple[str, ...]] = []   # las que se dijo que son personas distintas
        self.otra = False  # se pidió buscar a mano la ficha repetida
        columna = QVBoxLayout(self)
        self.hojas = QStackedWidget()
        self.hojas.addWidget(self._crear_lista())
        self._lugar_de_union = QVBoxLayout(revision := QWidget())
        self._lugar_de_union.setContentsMargins(0, 0, 0, 0)
        self.union: _Union | None = None
        self.hojas.addWidget(revision)
        columna.addWidget(self.hojas)
        self.revisar(tuple(ids)) if ids else self.buscar()

    def _crear_lista(self) -> QWidget:
        hoja = QWidget()
        columna = QVBoxLayout(hoja)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(12)
        columna.addWidget(texto("Estas fichas podrían ser de la misma persona. Revise cada grupo y decida si se unen o si son personas distintas. "
                                "Los que ignore por ahora aparecerán en la próxima consulta."))
        self._cuantos = texto("", "seccion")
        columna.addWidget(self._cuantos)
        self.tabla = tabla(["Fichas", "Por qué se parecen", "Personas"], anchas=("Personas",))
        self.tabla.cellDoubleClicked.connect(lambda *_: self._al_revisar())
        columna.addWidget(self.tabla, 1)
        fila = QHBoxLayout()
        self._revisar = QPushButton("Revisar este grupo", objectName="principal")
        self._revisar.clicked.connect(self._al_revisar)
        self._ignorar = QPushButton("Ignorar por ahora")
        self._ignorar.clicked.connect(lambda: self._al_ignorar(self._grupos[elegidas(self.tabla)[0]].ids))
        self._otra_vez = QPushButton("Consultar de nuevo")
        self._otra_vez.clicked.connect(self._consultar_de_nuevo)
        a_mano = QPushButton("Buscar otra ficha a mano…")
        a_mano.setToolTip("Para unir la ficha que estaba seleccionada con otra que no aparece aquí")
        a_mano.clicked.connect(self._a_mano)
        cerrar = QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        for boton in (self._revisar, self._ignorar, a_mano, self._otra_vez):
            fila.addWidget(boton)
        fila.addStretch()
        fila.addWidget(cerrar)
        columna.addLayout(fila)
        return hoja

    def _a_mano(self) -> None:
        self.otra = True
        self.accept()

    def _al_ignorar(self, ids: tuple[str, ...]) -> None:
        self._ignoradas.add(ids)
        self._seguir()

    def _consultar_de_nuevo(self) -> None:
        self._ignoradas.clear()
        self.buscar()

    def buscar(self) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._grupos = [g for g in parecidas.buscar(self._base) if g.ids not in self._ignoradas]
        finally:
            QApplication.restoreOverrideCursor()
        cuantos = len(self._grupos)
        self._cuantos.setText("No hay fichas parecidas por revisar." if not cuantos else "Un grupo por revisar" if cuantos == 1 else f"{cuantos} grupos por revisar")
        ignorados = len(self._ignoradas)
        if ignorados:
            self._cuantos.setText(f"{self._cuantos.text().rstrip('.')}. {ignorados} {'ignorado' if ignorados == 1 else 'ignorados'} por ahora")
        poner_visible(self._otra_vez, bool(ignorados))
        llenar(self.tabla, ((str(len(g.ids)), RAZONES[g.caso], "  /  ".join(g.nombres)) for g in self._grupos))
        for boton in (self._revisar, self._ignorar):
            boton.setEnabled(bool(cuantos))
        if cuantos:
            self.tabla.selectRow(0)
        self.hojas.setCurrentIndex(0)

    def _al_revisar(self) -> None:
        if filas := elegidas(self.tabla):
            self.revisar(self._grupos[filas[0]].ids)

    def revisar(self, ids: tuple[str, ...]) -> None:
        if self.union:
            self._lugar_de_union.removeWidget(self.union)
            self.union.deleteLater()
        self.union = _Union(self._base, ids, "Cancelar" if self._solo else "← Volver a los grupos")
        self.union.volver.clicked.connect(self.reject if self._solo else self.buscar)
        self.union.unir.clicked.connect(self._al_unir)
        self.union.distintas.clicked.connect(self._al_separar)
        self.union.ignorar.clicked.connect(lambda: self._al_ignorar(ids))
        self.union.ignorar.setVisible(not self._solo)
        self._lugar_de_union.addWidget(self.union)
        self.hojas.setCurrentIndex(1)

    def _al_unir(self) -> None:
        if (elegido := self.union.resultado()) is None:
            return
        ids, datos, documentos = elegido
        self.uniones.append((ids, parecidas.unir(self._base, ids, datos, documentos)))
        self._seguir()

    def _al_separar(self) -> None:
        self.separadas.append(self.union.ids)
        parecidas.son_distintas(self._base, self.union.ids)
        self._seguir()

    def _seguir(self) -> None:
        self.accept() if self._solo else self.buscar()


class _Union(QWidget):
    """Una columna por ficha y, al final, cómo queda. Lo de la última columna se puede corregir escribiendo."""

    def __init__(self, base, ids: tuple[str, ...], volver: str):
        super().__init__()
        self._base, self.ids = base, ids
        self._fichas = [ficha_para_comparar(base, i) for i in ids]
        self._opciones: dict[str, QButtonGroup] = {}
        self.queda: dict[str, QWidget] = {}
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(12)
        columna.addWidget(texto("En cada línea elija el dato correcto, o escríbalo en «Cómo queda». Sus grupos, cursos y actividades se reúnen en una "
                                "sola ficha. Las otras se anulan, no se borran."))
        zona = QScrollArea()
        zona.setWidgetResizable(True)
        zona.setWidget(self._crear_rejilla())
        columna.addWidget(zona, 1)
        self.error = texto("", "error")
        self.error.hide()
        columna.addWidget(self.error)
        fila = QHBoxLayout()
        self.unir = QPushButton("Unir en una sola ficha", objectName="principal")
        self.distintas = QPushButton("Son personas distintas")
        self.distintas.setToolTip("No se vuelven a proponer juntas")
        self.ignorar = QPushButton("Ignorar por ahora")
        self.ignorar.setToolTip("Se decide después: aparece otra vez en la próxima consulta")
        self.volver = QPushButton(volver)
        for boton in (self.unir, self.distintas, self.ignorar):
            fila.addWidget(boton)
        fila.addStretch()
        fila.addWidget(self.volver)
        columna.addLayout(fila)
        self._segun_incluidas()

    def _crear_rejilla(self) -> QWidget:
        hoja = QFrame(objectName="tarjeta")
        rejilla = QGridLayout(hoja)
        rejilla.setContentsMargins(16, 14, 16, 14)
        rejilla.setVerticalSpacing(6)
        rejilla.setHorizontalSpacing(12)
        ultima = len(self.ids) + 1
        self.incluidas = []
        for n, (persona_id, ficha) in enumerate(zip(self.ids, self._fichas), 1):
            casilla = QCheckBox(f"Ficha {n}")
            casilla.setChecked(True)
            casilla.setToolTip("Quite la marca si esta ficha es de otra persona")
            casilla.toggled.connect(self._segun_incluidas)
            self.incluidas.append(casilla)
            rejilla.addWidget(casilla, 0, n)
            rejilla.addWidget(texto(self._participa(persona_id), "ayuda"), 1, n)
            rejilla.setColumnStretch(n, 1)
        rejilla.addWidget(texto("Cómo queda", "seccion"), 0, ultima)
        rejilla.setColumnStretch(ultima, 1)
        rejilla.setColumnMinimumWidth(ultima, 220)
        fila = 2
        for clave in self._fichas[0]:
            valores = [f[clave] for f in self._fichas]
            nombre = personas.CAMPOS.get(clave) or NOMBRE_DEL_DOCUMENTO[clave.removeprefix("documento ")]
            escritos = [v for v in valores if v not in (None, "")]
            if not escritos:
                continue
            rejilla.addWidget(texto(nombre), fila, 0)
            grupo = self._opciones[clave] = QButtonGroup(hoja)
            for n, valor in enumerate(valores):
                opcion = QRadioButton(legible(clave, valor).replace("&", "&&"))
                opcion.setToolTip(legible(clave, valor))
                opcion.setMinimumWidth(60)
                opcion.setEnabled(valor not in (None, ""))
                grupo.addButton(opcion, n)
                rejilla.addWidget(opcion, fila, n + 1)
            control = self.queda[clave] = self._control(clave)
            rejilla.addWidget(control, fila, ultima)
            grupo.idToggled.connect(lambda n, si, c=clave: si and self._poner(c, n))
            fila += 1
        rejilla.setRowStretch(fila, 1)
        return hoja

    def _participa(self, persona_id: str) -> str:
        cuantas = len(personas.trayectoria(self._base, persona_id))
        return "Sin participaciones" if not cuantas else "1 participación" if cuantas == 1 else f"{cuantas} participaciones"

    @staticmethod
    def _control(clave: str) -> QWidget:
        if clave == "nacimiento":
            return Fecha()
        fijas = {"sexo": [("Sin dato", None), ("Hombre", "M"), ("Mujer", "F")], "en_grupo_whatsapp": [("No", 0), ("Sí", 1)],
                 "comunidad_linguistica": [("Sin dato", None), *((c, n) for n, c in catalogos.COMUNIDADES_LINGUISTICAS.items())]}
        fijas |= {"hijos": catalogos.CANTIDADES, "dependientes": catalogos.CANTIDADES}
        return Lista(fijas[clave]) if clave in fijas else Campo()

    def _poner(self, clave: str, ficha: int) -> None:
        valor = self._fichas[ficha][clave]
        poner_en_control(self.queda[clave], personas.fecha_corta(valor) if clave == "nacimiento" else valor)

    def _segun_incluidas(self, *_) -> None:
        """Propone el dato más repetido entre las marcadas; si empatan, el más completo."""
        marcadas = [n for n, c in enumerate(self.incluidas) if c.isChecked()]
        for clave, grupo in self._opciones.items():
            con_dato = [n for n in marcadas if self._fichas[n][clave] not in (None, "")]
            for n in range(len(self._fichas)):
                grupo.button(n).setEnabled(n in con_dato)
            if con_dato and grupo.checkedId() not in con_dato:
                valores = [str(self._fichas[n][clave]) for n in con_dato]
                grupo.button(max(con_dato, key=lambda n: (valores.count(str(self._fichas[n][clave])), len(str(self._fichas[n][clave]))))).setChecked(True)
            elif not con_dato:
                grupo.setExclusive(False)
                for boton in grupo.buttons():
                    boton.setChecked(False)
                grupo.setExclusive(True)
                poner_en_control(self.queda[clave], None)
        self.unir.setEnabled(len(marcadas) > 1)
        self.unir.setText("Unir en una sola ficha" if len(marcadas) == len(self.ids) else f"Unir las {len(marcadas)} marcadas")

    def resultado(self) -> tuple[tuple[str, ...], dict, dict] | None:
        """Las fichas marcadas, los datos y los documentos. None si algo no es válido; en ese caso dice qué."""
        datos = {clave: leer_control(control) for clave, control in self.queda.items()}
        try:
            if "nacimiento" in datos:
                dia = self.queda["nacimiento"].valor()
                datos["nacimiento"] = dia.isoformat() if dia else None
            if not datos["nombres"].strip() or not datos["apellidos"].strip():
                raise ValueError("Escriba los nombres y los apellidos.")
        except ValueError as error:
            self.error.setText(str(error) or "La fecha de nacimiento no es válida.")
            poner_visible(self.error, True)
            return None
        documentos = {t: datos.pop(f"documento {t}", "") or "" for t in DOCUMENTOS}
        return tuple(i for i, casilla in zip(self.ids, self.incluidas) if casilla.isChecked()), datos, documentos

"""Ventanas para comparar dos registros lado a lado y para elegir a una persona."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QPushButton, QRadioButton,
    QScrollArea, QTabBar, QVBoxLayout,
)

from cmc.datos import personas
from cmc.pantallas.controles import elegidas, llenar, tabla
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import texto
from cmc.reglas import catalogos
from cmc.reglas.personas import CUI, EXTRANJERO, MINEDUC, NOMBRE_DEL_DOCUMENTO

DOCUMENTOS = (CUI, EXTRANJERO, MINEDUC)


def legible(campo: str, valor) -> str:
    """El valor de un dato como lo leería una persona."""
    if valor in (None, ""):
        return "Sin dato"
    if campo == "nacimiento":
        return personas.fecha_corta(valor)
    if campo == "sexo":
        return {"M": "Hombre", "F": "Mujer"}.get(valor, valor)
    if campo == "en_grupo_whatsapp":
        return "Sí" if str(valor) == "1" else "No"
    if campo == "comunidad_linguistica":
        return catalogos.COMUNIDADES_LINGUISTICAS.get(int(valor), str(valor))
    return str(valor)


def ficha_para_comparar(base, persona_id: str) -> dict:
    """Los datos de una persona con sus documentos al mismo nivel: «documento CUI»…"""
    guardada = personas.leer(base, persona_id)
    datos = {campo: guardada[campo] for campo in personas.CAMPOS}
    return datos | {f"documento {t}": guardada["documentos"].get(t, "") for t in DOCUMENTOS}


class DialogoComparar(QDialog):
    """Dos registros lado a lado. En cada dato distinto se elige cuál se queda.

    «otras» son las personas ya registradas que se parecen; si hay varias, cada una es
    una pestaña. Al cerrar, «decision» es "misma", "otra" o "" si no se decidió nada.
    """

    def __init__(self, padre, base, izquierda: dict, otras: list[tuple[str, str]], *, titulo: str, explicacion: str,
                 nombre_izquierda: str, nombre_derecha: str, accion_misma: str, accion_otra: str = ""):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.resize(900, 640)
        self.decision, self.persona_id = "", ""
        self._base, self._izquierda, self._otras = base, izquierda, otras
        self._nombres = (nombre_izquierda, nombre_derecha)
        columna = QVBoxLayout(self)
        columna.setSpacing(12)
        columna.addWidget(texto(explicacion))
        self._barra = QTabBar(drawBase=False, expanding=False)
        for persona_id, motivo in otras:
            datos = personas.leer(base, persona_id)
            numero = self._barra.addTab(f"{datos['nombres']} {datos['apellidos']}")
            self._barra.setTabToolTip(numero, motivo)
        self._barra.setVisible(len(otras) > 1)
        columna.addWidget(self._barra)
        self._motivo = texto("", "aviso")
        columna.addWidget(self._motivo)
        self._hoja = QScrollArea()
        self._hoja.setWidgetResizable(True)
        columna.addWidget(self._hoja, 1)

        botones = QHBoxLayout()
        misma = QPushButton(accion_misma, objectName="principal")
        misma.clicked.connect(lambda: self._decidir("misma"))
        botones.addWidget(misma)
        if accion_otra:
            otra = QPushButton(accion_otra)
            otra.clicked.connect(lambda: self._decidir("otra"))
            botones.addWidget(otra)
        botones.addStretch()
        seguir = QPushButton("Cancelar y volver")
        seguir.clicked.connect(self.reject)
        botones.addWidget(seguir)
        columna.addLayout(botones)
        self._barra.currentChanged.connect(self._mostrar)
        self._mostrar(0)

    def _mostrar(self, numero: int) -> None:
        self.persona_id, motivo = self._otras[max(0, numero)]
        self._motivo.setText(motivo)
        self._motivo.setVisible(bool(motivo))
        self._derecha = ficha_para_comparar(self._base, self.persona_id)
        self._elegidos: dict[str, QButtonGroup] = {}
        hoja = QFrame(objectName="tarjeta")
        rejilla = QGridLayout(hoja)
        rejilla.setContentsMargins(16, 14, 16, 14)
        rejilla.setVerticalSpacing(6)
        rejilla.setHorizontalSpacing(12)
        rejilla.setColumnStretch(1, 1)
        rejilla.setColumnStretch(2, 1)
        for lado, nombre in enumerate(self._nombres):
            rejilla.addWidget(texto(nombre, "seccion"), 0, lado + 1)
            todos = QPushButton("Conservar todos los de este lado")
            todos.clicked.connect(lambda _=False, l=lado: self.elegir_lado(l))
            rejilla.addWidget(todos, 1, lado + 1, Qt.AlignmentFlag.AlignLeft)
        distintos, iguales, fila = [], [], 2
        for clave in self._izquierda:
            una, otra = (legible(clave, d[clave]) for d in (self._izquierda, self._derecha))
            if una == otra == "Sin dato":
                continue
            (iguales if una == otra else distintos).append((clave, una, otra))
        for clave, una, otra in distintos:
            grupo = self._elegidos[clave] = QButtonGroup(hoja)
            etiqueta = texto(_nombre(clave))
            rejilla.addWidget(etiqueta, fila, 0)
            for lado, valor in enumerate((una, otra)):
                opcion = QRadioButton(valor.replace("&", "&&"))
                opcion.setToolTip(valor)
                grupo.addButton(opcion, lado)
                marco = QFrame(objectName="distinto")
                interior = QHBoxLayout(marco)
                interior.setContentsMargins(10, 4, 10, 4)
                interior.addWidget(opcion)
                rejilla.addWidget(marco, fila, lado + 1)
            # Se propone lo ya registrado; si ahí falta el dato, el otro.
            grupo.button(0 if otra == "Sin dato" else 1).setChecked(True)
            fila += 1
        if not distintos:
            rejilla.addWidget(texto("Las dos fichas tienen los mismos datos.", "ayuda"), fila, 0, 1, 3)
            fila += 1
        if iguales:
            rejilla.addWidget(texto("Datos que son iguales en las dos fichas", "ayuda"), fila, 0, 1, 3)
            for clave, una, _ in iguales:
                fila += 1
                rejilla.addWidget(texto(_nombre(clave), "ayuda"), fila, 0)
                rejilla.addWidget(texto(una, "ayuda"), fila, 1, 1, 2)
        rejilla.setRowStretch(fila + 1, 1)
        self._hoja.setWidget(hoja)

    def elegir_lado(self, lado: int) -> None:
        """0 es la izquierda y 1 la derecha. Un dato vacío no reemplaza a uno escrito."""
        for clave, grupo in self._elegidos.items():
            valor = (self._izquierda, self._derecha)[lado][clave]
            grupo.button(lado if valor not in (None, "") else 1 - lado).setChecked(True)

    def elegidos(self) -> tuple[dict, dict]:
        """Los datos y los documentos que se quedan."""
        datos = dict(self._izquierda)
        datos |= {c: (self._izquierda, self._derecha)[g.checkedId()][c] for c, g in self._elegidos.items()}
        documentos = {t: datos.pop(f"documento {t}") or "" for t in DOCUMENTOS}
        return datos, documentos

    def _decidir(self, decision: str) -> None:
        self.decision = decision
        self.accept()


def _nombre(clave: str) -> str:
    return personas.CAMPOS.get(clave) or NOMBRE_DEL_DOCUMENTO[clave.removeprefix("documento ")]


class DialogoElegirPersona(QDialog):
    """Buscador para elegir a una persona ya registrada."""

    def __init__(self, padre, base, titulo: str, explicacion: str, accion: str, sin_contar: str = "",
                 inicial: str = ""):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.resize(760, 480)
        self._base, self._sin_contar, self.elegida = base, sin_contar, None
        columna = QVBoxLayout(self)
        columna.setSpacing(12)
        columna.addWidget(texto(explicacion))
        self.buscador = Campo(placeholderText="Buscar por nombre, apellido o número de documento")
        self.buscador.setClearButtonEnabled(True)
        columna.addWidget(self.buscador)
        self.tabla = tabla(["Nombre", "Nacimiento", "Documento", "Grupos actuales"], anchas=("Nombre",))
        columna.addWidget(self.tabla, 1)
        self.error = texto("Seleccione a una persona de la lista.", "error")
        self.error.hide()
        columna.addWidget(self.error)
        botones = QHBoxLayout()
        elegir, cancelar = QPushButton(accion, objectName="principal"), QPushButton("Cancelar")
        botones.addWidget(elegir)
        botones.addWidget(cancelar)
        botones.addStretch()
        columna.addLayout(botones)
        elegir.clicked.connect(self.elegir)
        cancelar.clicked.connect(self.reject)
        self.tabla.cellDoubleClicked.connect(self.elegir)
        self.buscador.textChanged.connect(self.buscar)
        self.buscador.setText(inicial)
        self.buscar()

    def buscar(self, *_) -> None:
        self._personas = [p for p in personas.buscar(self._base, self.buscador.text())
                          if p.id != self._sin_contar][:100]
        llenar(self.tabla, ((p.nombre, personas.fecha_corta(p.nacimiento), p.documento, p.grupos)
                            for p in self._personas))
        self.tabla.clearSelection()

    def elegir(self, *_) -> None:
        filas = elegidas(self.tabla)
        self.error.setVisible(not filas)
        if filas:
            self.elegida = self._personas[filas[0]]
            self.accept()

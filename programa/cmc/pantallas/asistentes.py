"""Agregar asistentes a una actividad: se eligen del registro o se registran ahí mismo.

Si se abre desde una hoja firmada, la hoja se ve a la izquierda para copiar los nombres.
"""

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSplitter, QVBoxLayout,
    QWidget,
)

from cmc.datos import personas
from cmc.documentos.imagenes import paginas_de, ver
from cmc.pantallas.controles import Opciones, TablaMarcable, poner_visible
from cmc.pantallas.escritura import Campo, Fecha
from cmc.pantallas.filtros import BarraDeFiltros
from cmc.pantallas.piezas import preguntar, texto
from cmc.reglas.calendario import edad
from cmc.reglas.personas import DatosPersona, revisar
from cmc.tareas.ortografia import NOMBRES

MAXIMO = 300


class Hoja(QWidget):
    """Una foto o un PDF escaneado, con acercamiento y paso de páginas."""

    ANCHOS = (500, 700, 1000, 1400, 2000)

    def __init__(self, archivo: Path):
        super().__init__()
        self._archivo, self._pagina, self._acercar = archivo, 0, 1
        self._paginas = paginas_de(archivo)
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        fila = QHBoxLayout()
        self._menos, self._mas = QPushButton("Alejar"), QPushButton("Acercar")
        self._antes, self._despues = QPushButton("← Página"), QPushButton("Página →")
        self._cual = texto("", "ayuda")
        for boton, hacer in ((self._menos, lambda: self._mover(0, -1)), (self._mas, lambda: self._mover(0, 1)),
                             (self._antes, lambda: self._mover(-1, 0)), (self._despues, lambda: self._mover(1, 0))):
            boton.clicked.connect(hacer)
            fila.addWidget(boton)
        fila.addWidget(self._cual, 1)
        columna.addLayout(fila)
        self._zona = QScrollArea()
        self._imagen = QLabel(alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._zona.setWidget(self._imagen)
        self._zona.setWidgetResizable(True)
        columna.addWidget(self._zona, 1)
        self._mover(0, 0)

    def _mover(self, paginas: int, acercar: int) -> None:
        self._pagina = max(0, min(self._pagina + paginas, self._paginas - 1))
        self._acercar = max(0, min(self._acercar + acercar, len(self.ANCHOS) - 1))
        foto = ver(self._archivo, self.ANCHOS[self._acercar], self._pagina)
        if foto.isNull():
            self._imagen.setText("No se pudo leer esta hoja.")
        else:
            self._imagen.setPixmap(QPixmap.fromImage(foto))
        self._menos.setEnabled(self._acercar > 0)
        self._mas.setEnabled(self._acercar < len(self.ANCHOS) - 1)
        for boton in (self._antes, self._despues):
            boton.setVisible(self._paginas > 1)
        self._antes.setEnabled(self._pagina > 0)
        self._despues.setEnabled(self._pagina < self._paginas - 1)
        self._cual.setText(f"{self._pagina + 1} de {self._paginas}" if self._paginas > 1 else "")


class DialogoAsistentes(QDialog):
    """«elegidas» son las personas marcadas. Quien ya está en la lista se ve, pero no se puede marcar."""

    def __init__(self, padre, base, cuando: str, ya_estan: set[str], hoja: Path | None = None):
        super().__init__(padre)
        self.setWindowTitle(f"Agregar asistentes del {cuando}")
        cabe = self.screen().availableSize()  # en una pantalla pequeña no debe quedar cortada
        self.resize(min(1240 if hoja else 900, cabe.width() - 20), min(720, cabe.height() - 50))
        self._base, self._ya_estan, self._nuevas = base, set(ya_estan), set()
        exterior = QVBoxLayout(self)
        exterior.setSpacing(10)
        partes = QSplitter(Qt.Orientation.Horizontal)
        exterior.addWidget(partes, 1)
        if hoja:
            partes.addWidget(Hoja(hoja))
        derecha = QWidget()
        partes.addWidget(derecha)
        columna = QVBoxLayout(derecha)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.addWidget(texto("Busque a cada persona y marque su casilla. Lo marcado se conserva aunque cambie la búsqueda. "
                                "Si al buscar queda una sola persona, la tecla Enter la marca. A quien no aparezca, regístrelo con "
                                "el botón de la derecha."))
        self.barra = BarraDeFiltros(base)
        registrar = QPushButton("Registrar persona…")
        self.barra.arriba.addWidget(registrar)
        columna.addWidget(self.barra)
        self._cuantas = texto("", "ayuda")
        columna.addWidget(self._cuantas)
        self.tabla = TablaMarcable(["Nombre", "Edad", "Municipio", "Grupos actuales"], anchas=("Nombre",))
        columna.addWidget(self.tabla, 1)
        self.terminada = QCheckBox("Ya se copiaron todos los nombres de esta hoja")
        poner_visible(self.terminada, bool(hoja))
        exterior.addWidget(self.terminada)
        self.terminada.setVisible(bool(hoja))
        botones = QHBoxLayout()
        self.agregar, cancelar = QPushButton(objectName="principal"), QPushButton("Cancelar")
        botones.addWidget(self.agregar)
        botones.addWidget(cancelar)
        botones.addStretch()
        exterior.addLayout(botones)
        self.barra.cambio.connect(self.buscar)
        self.tabla.cambio.connect(self._contar)
        self.terminada.toggled.connect(self._contar)
        registrar.clicked.connect(self._al_registrar)
        self.agregar.clicked.connect(self.accept)
        cancelar.clicked.connect(self.reject)
        self.barra.buscador.returnPressed.connect(self._marcar_la_unica)
        for boton in self.findChildren(QPushButton):  # Enter es para marcar, no para pulsar un botón
            boton.setAutoDefault(False)
        if hoja:
            partes.setSizes([600, 620])
        self.buscar()
        self.barra.buscador.setFocus()

    @property
    def elegidas(self) -> set[str]:
        return set(self.tabla.marcadas)

    def buscar(self) -> None:
        halladas = self.barra.buscar()
        # Lo recién registrado va primero: es lo que se está copiando de la hoja.
        halladas.sort(key=lambda p: p.id not in self._nuevas)
        vistas, hoy = halladas[:MAXIMO], date.today()
        self.tabla.poner([p.id for p in vistas], (
            (p.nombre, str(edad(p.nacimiento, hoy)) if p.nacimiento else "", p.municipio,
             "Ya está en la lista" if p.id in self._ya_estan else "Recién registrada" if p.id in self._nuevas else p.grupos)
            for p in vistas), {p.id for p in vistas if p.id in self._ya_estan})
        self._halladas, self._vistas = len(halladas), [p.id for p in vistas]
        self._contar()

    def _marcar_la_unica(self) -> None:
        """Para copiar una hoja sin soltar el teclado: buscar, Enter, buscar a la siguiente."""
        self.buscar()
        if len(self._vistas) == 1 and self._vistas[0] not in self._ya_estan:
            self.tabla.marcar(self._vistas)
            self.barra.buscador.clear()

    def _contar(self, *_) -> None:
        cuantas = len(self.tabla.marcadas)
        self.agregar.setText(f"Agregar a {cuantas} personas" if cuantas > 1 else "Agregar a una persona" if cuantas
                             else "Guardar" if self.terminada.isChecked() else "Agregar")
        self.agregar.setEnabled(cuantas > 0 or self.terminada.isChecked())
        vistas = (f"Se muestran {MAXIMO} de {self._halladas}: use el buscador para ver a las demás"
                  if self._halladas > MAXIMO else "1 persona" if self._halladas == 1 else f"{self._halladas} personas")
        self._cuantas.setText(f"{vistas}. Marcadas: {cuantas}.")

    def _al_registrar(self) -> None:
        ventana = DialogoPersonaRapida(self, self._base, self.barra.buscador.text())
        if not ventana.exec():
            return
        if ventana.es_nueva:
            self._nuevas.add(ventana.persona_id)
        self.barra.buscador.clear()
        if ventana.persona_id not in self._ya_estan:
            self.tabla.marcadas.add(ventana.persona_id)
        self.buscar()
        self.barra.buscador.setFocus()


class DialogoPersonaRapida(QDialog):
    """Registra con lo que suele traer una planilla. Lo demás se completa después en su ficha."""

    def __init__(self, padre, base, buscado: str = ""):
        super().__init__(padre)
        self.setWindowTitle("Registrar persona")
        self.setMinimumWidth(480)
        self._base, self.persona_id, self.es_nueva = base, "", False
        columna = QVBoxLayout(self)
        columna.addWidget(texto("Escriba lo que aparece en la planilla. Los demás datos se pueden completar después en su ficha."))
        self.nombres, self.apellidos = Campo(revisa=NOMBRES), Campo(revisa=NOMBRES)
        if buscado and not any(c.isdigit() for c in buscado):
            self.nombres.setText(buscado.strip().title())
        self.sexo = Opciones([("Sin dato", None), ("Hombre", "M"), ("Mujer", "F")])
        self.nacimiento = Fecha(con_edad=True)
        formulario = QFormLayout()
        formulario.setVerticalSpacing(10)
        formulario.setHorizontalSpacing(16)
        for nombre, control in (("Nombres", self.nombres), ("Apellidos", self.apellidos), ("Sexo", self.sexo),
                                ("Fecha de nacimiento", self.nacimiento.con_ayuda())):
            formulario.addRow(nombre, control)
        columna.addLayout(formulario)
        self.error = texto("", "error")
        self.error.hide()
        columna.addWidget(self.error)
        botones = QDialogButtonBox()
        botones.addButton("Registrar", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.guardar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

    def guardar(self) -> None:
        try:
            datos = DatosPersona(self.nombres.text().strip(), self.apellidos.text().strip(), self.nacimiento.valor())
            if errores := revisar(datos, date.today()).errores:
                raise ValueError(" ".join(errores))
        except ValueError as error:
            self.error.setText(str(error))
            self.error.show()
            return
        parecidas = personas.parecidas(self._base, datos)[:3]
        if parecidas:
            es = {f"Es {p.nombre}" + (f", {personas.fecha_corta(p.nacimiento)}" if p.nacimiento else ""): p.id for p in parecidas}
            otra = "Es otra persona, registrarla"
            elegida = preguntar(self, "Hay fichas parecidas", "Ya hay personas registradas con un nombre parecido.",
                                {**dict.fromkeys(es, ""), otra: "principal"}, "Así se evita registrar dos veces a la misma persona.")
            if not elegida:
                return
            if elegida != otra:
                self.persona_id = es[elegida]
                self.accept()
                return
        self.persona_id = personas.guardar(self._base, None, {
            "nombres": datos.nombres, "apellidos": datos.apellidos, "sexo": self.sexo.valor(),
            "nacimiento": datos.nacimiento.isoformat() if datos.nacimiento else None}, {})
        self.es_nueva = True
        self.accept()

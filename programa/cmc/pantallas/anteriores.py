"""Ventanas para traer registros de años anteriores y para corregir uno."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from cmc.datos import consultas, personas, programas
from cmc.pantallas.controles import Lista, ListaEscribible, Opciones, alto_de_tabla, llenar, poner_en_control, poner_visible, tabla
from cmc.pantallas.escritura import Campo
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import DialogoCorto, avisar, texto
from cmc.reglas.personas import Coincidencia
from cmc.tareas import anteriores

FUERA, OTRA = "fuera", ""
RAZONES = {
    Coincidencia.MISMA: "Hay varias fichas con sus datos", Coincidencia.DOCUMENTO_AJENO: "Mismo documento, otros datos",
    Coincidencia.CODIGO_AJENO: "Mismo código MINEDUC, otros datos", Coincidencia.POSIBLE: "Mismo nombre y fecha", Coincidencia.NOMBRE: "Nombre parecido",
}


def _cuantos(numero: int, uno: str, varios: str) -> str:
    return f"{numero} {uno if numero == 1 else varios}"


class DialogoTraer(DialogoCorto):
    """Primero muestra qué pasaría. Solo guarda con el botón de abajo, y antes hace un respaldo."""

    def __init__(self, padre, base, programa: programas.Programa):
        super().__init__(padre, "Traer registros de años anteriores", "Guardar en el historial", 860)
        self._base, self._programa, self._plan, self.resumen = base, programa, None, ""
        self._listas: dict[int, Lista] = {}
        self.columna.addWidget(texto(f"Agrega al historial de «{programa.nombre}» los cursos, las notas y las graduaciones de otros años. "
                                     "Primero verá qué contiene el archivo. No se guarda nada hasta que presione «Guardar en el historial»."))
        if consultas.leer_configuracion(base, "datos_de_prueba"):
            self.columna.addWidget(texto("Esta es la versión de prueba, con personas inventadas. Lo que traiga se mezclará con ellas.", "aviso"))
        fila = QHBoxLayout()
        elegir, vacia = QPushButton("Elegir el Excel…"), QPushButton("Crear una plantilla vacía…")
        elegir.clicked.connect(self._al_elegir)
        vacia.clicked.connect(self._al_crear_plantilla)
        for boton in (elegir, vacia):
            boton.setAutoDefault(False)
            fila.addWidget(boton)
        fila.addStretch()
        self.columna.addLayout(fila)
        self._zona = QWidget()
        self._interior = QVBoxLayout(self._zona)
        self._interior.setContentsMargins(0, 0, 0, 0)
        self._que_hay = texto("")
        self._por_anio = tabla(["Año", "Registros", "Graduados", "Finalizados", "Retirados", "Por revisar"])
        self._fuera = texto("", "aviso")
        self._sobre_dudas = texto("", "aviso")
        self._dudas = tabla(["En el archivo", "Se parece a", "Por qué", "¿Es la misma persona?"], anchas=("En el archivo", "Se parece a", "Por qué", "¿Es la misma persona?"))
        for pieza in (self._que_hay, self._por_anio, self._fuera, self._sobre_dudas, self._dudas):
            self._interior.addWidget(pieza)
        self.columna.addWidget(self._zona)
        self._zona.hide()

    def _al_crear_plantilla(self) -> None:
        destino = elegir_destino(self, "Registros anteriores", "xlsx", "Excel (*.xlsx)")
        if destino:
            try:
                anteriores.crear_plantilla(destino)
            except OSError as error:
                avisar(self, "No se pudo guardar", "Compruebe que el archivo no esté abierto en Excel.", str(error))

    def _al_elegir(self) -> None:
        elegido, _ = QFileDialog.getOpenFileName(self, "Registros de años anteriores", "", "Excel (*.xlsx)")
        if elegido:
            self.abrir(Path(elegido))

    def abrir(self, archivo: Path) -> None:
        self.error.hide()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._plan = anteriores.preparar(self._base, self._programa.id, archivo)
        except (ValueError, OSError) as error:
            self._plan = None
            self.error.setText(str(error))
            self.error.show()
        finally:
            QApplication.restoreOverrideCursor()
        poner_visible(self._zona, self._plan is not None)
        if self._plan:
            self._mostrar()

    def _mostrar(self) -> None:
        plan = self._plan
        dudas = [(n, p) for n, p in enumerate(plan.personas) if p.por_decidir]
        seguras = sum(bool(p.ya_es) for p in plan.personas)
        self._que_hay.setText(
            f"{plan.archivo}: {_cuantos(len(plan.registros), 'registro', 'registros')} de {_cuantos(len(plan.personas), 'persona', 'personas')}. Fichas nuevas: "
            f"{len(plan.personas) - seguras - len(dudas)}. Ya tienen ficha: {seguras}." + (f" Ya estaban en el historial: {plan.repetidos}." if plan.repetidos else ""))
        filas = [tuple(str(v) for v in f) for f in plan.por_anio()]
        llenar(self._por_anio, filas)
        self._por_anio.setFixedHeight(alto_de_tabla(self._por_anio, len(filas)))
        poner_visible(self._por_anio, bool(filas))
        self._fuera.setText(f"No se {'puede' if len(plan.errores) == 1 else 'pueden'} traer {_cuantos(len(plan.errores), 'fila', 'filas')}:\n" + "\n".join(plan.errores[:6])
                            + (f"\ny {len(plan.errores) - 6} más" if len(plan.errores) > 6 else ""))
        poner_visible(self._fuera, bool(plan.errores))
        self._sobre_dudas.setText(f"Personas que se parecen a alguien ya registrado: {len(dudas)}. Decida cada caso. Las que deje sin decidir "
                                  "no se traen, y puede hacerlo otro día con el mismo archivo.")
        llenar(self._dudas, ((f"{p.nombre}\n{personas.fecha_corta(p.datos.nacimiento)}",
                              f"{p.parecidas[0].nombre}\n{personas.fecha_corta(p.parecidas[0].nacimiento)}", RAZONES[p.parecidas[0].caso], "") for _, p in dudas))
        self._listas = {}
        for fila, (lugar, p) in enumerate(dudas):
            opciones = [("Sin decidir", FUERA), *((f"Sí: {q.nombre}, {personas.fecha_corta(q.nacimiento)}", q.id) for q in p.parecidas)]
            if not any(q.caso.impide_guardar for q in p.parecidas):  # un documento no puede quedar en dos fichas
                opciones.append(("No, es otra persona", OTRA))
            self._listas[lugar] = Lista(opciones)
            self._dudas.setCellWidget(fila, 3, self._listas[lugar])
            self._dudas.setRowHeight(fila, 48)
        self._dudas.setFixedHeight(min(300, 40 + 48 * len(dudas)))
        for pieza in (self._sobre_dudas, self._dudas):
            poner_visible(pieza, bool(dudas))
        self.ajustar_alto()

    def revisar(self) -> None:
        if not self._plan:
            raise ValueError("Elija primero el Excel con los registros.")
        if not self._plan.registros:
            raise ValueError("No hay nada nuevo que traer de ese archivo.")
        decisiones = {lugar: lista.currentData() for lugar, lista in self._listas.items() if lista.currentData() != FUERA}
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            hecho = anteriores.guardar(self._base, self._programa.id, self._plan, decisiones)
        except OSError as error:
            raise ValueError(f"No se pudo hacer el respaldo previo, así que no se guardó nada: {error}") from error
        finally:
            QApplication.restoreOverrideCursor()
        self.resumen = (f"Al historial: {_cuantos(hecho.registros, 'registro', 'registros')}. Fichas nuevas: {hecho.nuevas}"
                        + (f". Sin decidir: {hecho.sin_decidir}" if hecho.sin_decidir else ""))


class DialogoRegistroAnterior(DialogoCorto):
    def __init__(self, padre, base, registro: dict):
        super().__init__(padre, f"Registro de {registro['periodo']}", "Guardar registro")
        self._base, self._id = base, registro["id"]
        lista = anteriores.cursos(base, self._id)
        self.oficial, self.recibido = ListaEscribible(lista), ListaEscribible(lista)
        poner_en_control(self.oficial, registro["oficial"])
        poner_en_control(self.recibido, registro["cursado"])
        self.estado = Opciones([(e.capitalize(), e) for e in anteriores.ESTADOS])
        self.estado.poner(registro["estado"])
        self.nota = Campo("" if registro["nota"] is None else f"{registro['nota']:g}", placeholderText="De 0 a 100, o vacía")
        self.duda = Campo(registro["por_revisar"] or "", placeholderText="Vacío: ya no hay nada por revisar")
        for nombre, control in (("Curso oficial", self.oficial), ("Curso que recibió", self.recibido), ("Estado", self.estado),
                                ("Nota", self.nota), ("Por revisar", self.duda)):
            self.formulario.addRow(nombre, control)
        self.formulario.addRow(texto("Al resolver la duda, borre el texto de «Por revisar». El valor anterior queda en «Cambios».", "ayuda"))

    def revisar(self) -> None:
        oficial = " ".join(self.oficial.currentText().split())
        if not oficial:
            raise ValueError("Escriba el curso oficial.")
        try:
            nota = float(self.nota.text().replace(",", ".")) if self.nota.text().strip() else None
        except ValueError:
            nota = -1.0
        if nota is not None and not 0 <= nota <= 100:
            raise ValueError("La nota debe ser un número de 0 a 100.")
        anteriores.corregir(self._base, self._id, oficial, " ".join(self.recibido.currentText().split()) or oficial,
                            self.estado.valor(), nota, self.duda.text())

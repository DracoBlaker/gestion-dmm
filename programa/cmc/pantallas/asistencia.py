"""Asistencia de un grupo: una fila por persona y una columna por sesión. Cada marca se guarda de inmediato."""

from datetime import date

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from cmc.datos import asistencia, consultas, feriados
from cmc.datos.asistencia import MARCAS, NOMBRES, Sesion
from cmc.pantallas.controles import TONO, EnRenglones, Lista, alto_de_tabla, llenar, poner_visible, tabla
from cmc.pantallas.elegir_fechas import SelectorDePeriodo
from cmc.pantallas.enlazados import Enlazados
from cmc.pantallas.escritura import Campo, Fecha, Redaccion
from cmc.pantallas.imprimir import imprimir_lista
from cmc.pantallas.listas import exportar, formas_de_exportar
from cmc.pantallas.piezas import DialogoCorto, Pagina, boton_mas, desplegar, etiqueta, pedir_texto, tarjeta, texto, vaciar
from cmc.reglas import calendario
from cmc.reglas.calendario import DIAS
from cmc.tareas.ortografia import TEXTO

CICLO = (None, "presente", "ausente", "permiso")   # lo que pone cada clic en una casilla
TECLAS = {Qt.Key.Key_X: "presente", Qt.Key.Key_A: "ausente", Qt.Key.Key_P: "permiso", Qt.Key.Key_Delete: None, Qt.Key.Key_Backspace: None}
AL_FINAL = ("Asistió", "Faltó", "Permisos", "%")
SIN_SESION = "–"


class _Teclado(QObject):
    """X, A, P y Suprimir marcan la casilla donde está el teclado; las flechas lo mueven."""

    marca = Signal(int, int, object)

    def __init__(self, una):
        super().__init__(una)
        self._una = una
        una.installEventFilter(self)

    def eventFilter(self, _pieza, evento) -> bool:
        if evento.type() == QEvent.Type.KeyPress and evento.key() in TECLAS and not evento.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.marca.emit(self._una.currentRow(), self._una.currentColumn(), TECLAS[evento.key()])
            return True
        return False


class PaginaAsistencia(Pagina):
    def __init__(self, base):
        super().__init__("Asistencia", "Quién asistió a cada sesión de un grupo.", base, "asistencia")
        self._base = base
        self._grupos: list[consultas.Grupo] = []
        self._sesiones: list[Sesion] = []
        self._personas: list[tuple[str, str]] = []
        self._marcas: dict[tuple[date, str], str] = {}
        self._listo = False
        arriba = EnRenglones()
        self.grupo = Lista()
        self.grupo.setAccessibleName("Grupo")
        self.grupo.setMinimumWidth(330)
        self.periodo = SelectorDePeriodo()
        for nombre, control in (("Grupo", self.grupo), ("Período", self.periodo)):
            par = QWidget()   # el nombre y su control no se separan al cambiar de renglón
            dentro = QHBoxLayout(par)
            dentro.setContentsMargins(0, 0, 12, 0)
            rotulo = texto(nombre)
            rotulo.setWordWrap(False)
            dentro.addWidget(rotulo)
            dentro.addWidget(control)
            arriba.addWidget(par)
        self.cuerpo.addLayout(arriba)
        self._sin_grupos = texto("Este proyecto no tiene grupos en esas fechas. Se crean en la herramienta «Grupos».", "ayuda")
        self.cuerpo.addWidget(self._sin_grupos)
        self._crear_de_la_sesion()
        self._crear_cuadro()
        self.boton_de_crear("Agregar sesión…", lambda _: self.agregar_sesion())
        self.grupo.currentIndexChanged.connect(self._mostrar)
        self.periodo.cambio.connect(self._leer_grupos)
        self._listo = True

    def _crear_de_la_sesion(self) -> None:
        """Lo que se hace con una sesión completa. Se elige aquí o con un clic en su columna."""
        self._marco, interior = tarjeta()
        fila = EnRenglones()
        self.sesion = Lista()
        self.sesion.setAccessibleName("Sesión")
        self.sesion.setMinimumWidth(230)
        self._todos, self._no_hubo, self._detalle = QPushButton("Asistieron todos", objectName="principal"), QPushButton("No hubo sesión…"), QPushButton("Tema y documentos…")
        self._todos.setToolTip("Marca como presente a quien no tenga nada anotado. Después solo se cambia a quien faltó")
        self._detalle.setToolTip("Lo que se vio en esa sesión y los archivos que se usaron")
        rotulo = texto("Sesión", "seccion")
        rotulo.setWordWrap(False)
        for pieza in (rotulo, self.sesion, self._todos, self._no_hubo, self._detalle, boton_mas(self._mas)):
            fila.addWidget(pieza)
        interior.addLayout(fila)
        self._sobre_sesion = texto("", "ayuda")
        interior.addWidget(self._sobre_sesion)
        self.cuerpo.addWidget(self._marco)
        self.sesion.currentIndexChanged.connect(self._segun_sesion)
        self._todos.clicked.connect(self.asistieron_todos)
        self._no_hubo.clicked.connect(self._al_no_hubo)
        self._detalle.clicked.connect(self._ver_detalle)

    def _crear_cuadro(self) -> None:
        self._marco_cuadro, interior = tarjeta()
        fila = QHBoxLayout()
        fila.addWidget(texto("Haga clic en una casilla para marcarla. Otro clic la cambia: asistió, faltó, permiso y en blanco.", "ayuda"), 1)
        for nombre, tono in (("X  Asistió", "verde"), ("A  Faltó", "rojo"), ("P  Permiso", "aviso_tinta")):
            fila.addWidget(etiqueta(nombre, tono), alignment=Qt.AlignmentFlag.AlignTop)
        interior.addLayout(fila)
        self._lugar = QVBoxLayout()   # la tabla se arma de nuevo cuando cambian las sesiones
        interior.addLayout(self._lugar)
        self.tabla = None
        self._resumen = texto("", "ayuda")
        interior.addWidget(self._resumen)
        botones = QHBoxLayout()
        self._imprimir, self._exportar = QPushButton("Imprimir…"), QPushButton("Exportar  ▾")
        self._imprimir.clicked.connect(lambda: imprimir_lista(self, *self._para_llevar()))
        self._exportar.clicked.connect(lambda: desplegar(self._exportar, formas_de_exportar(self._al_exportar)))
        for boton in (self._imprimir, self._exportar):
            botones.addWidget(boton)
        botones.addStretch()
        interior.addLayout(botones)
        self.cuerpo.addWidget(self._marco_cuadro)

    # --- Leer y mostrar ---

    def al_mostrar(self) -> None:
        self._leer_grupos()

    def ver_grupo(self, grupo_id: str) -> None:
        self.grupo.setCurrentIndex(max(0, self.grupo.findData(grupo_id)))

    def _leer_grupos(self) -> None:
        """Los que tienen fechas dentro del período. Se queda en el mismo grupo si todavía está."""
        if not self._listo:
            return
        antes, p = self.grupo.currentData(), self.periodo.periodo
        todos = {g.id: g for anio in range(p.desde.year, p.hasta.year + 1) for g in consultas.grupos(self._base, anio)}
        self._grupos = [g for g in todos.values() if g.inicio <= p.hasta and g.fin >= p.desde]
        self.grupo.blockSignals(True)
        self.grupo.clear()
        for g in self._grupos:
            self.grupo.addItem(f"{g.codigo}: {calendario.horario_del_grupo(g)}", g.id)
        self.grupo.setCurrentIndex(max(0, self.grupo.findData(antes)) if self._grupos else -1)
        self.grupo.blockSignals(False)
        self._mostrar()

    def _el_grupo(self) -> consultas.Grupo | None:
        return next((g for g in self._grupos if g.id == self.grupo.currentData()), None)

    def _mostrar(self, *_, ir_a: date | None = None) -> None:
        grupo, p = self._el_grupo(), self.periodo.periodo
        poner_visible(self._sin_grupos, grupo is None)
        antes = ir_a or self.sesion.currentData()
        if grupo:
            self._sesiones = asistencia.sesiones(self._base, grupo, p.desde, p.hasta)
            self._personas = asistencia.personas(self._base, grupo.id, p.desde, p.hasta)
            self._marcas = asistencia.marcas(self._base, grupo.id, p.desde, p.hasta)
        else:
            self._sesiones, self._personas, self._marcas = [], [], {}
        for marco in (self._marco, self._marco_cuadro):
            poner_visible(marco, grupo is not None)
        self.sesion.blockSignals(True)
        self.sesion.clear()
        for s in self._sesiones:
            self.sesion.addItem(f"{DIAS[s.fecha.weekday()].capitalize()} {s.fecha:%d/%m/%Y}" + (" (no hubo)" if s.suspendida else ""), s.fecha)
        fechas = [s.fecha for s in self._sesiones]
        # Se empieza en la última que ya pasó: es la que toca registrar.
        propuesta = fechas.index(antes) if antes in fechas else max(0, sum(f <= date.today() for f in fechas) - 1)
        self.sesion.setCurrentIndex(propuesta if fechas else -1)
        self.sesion.blockSignals(False)
        self._armar_tabla()
        self._segun_sesion()

    def _armar_tabla(self) -> None:
        lugar = (self.tabla.currentRow(), self.tabla.currentColumn(), self.tabla.horizontalScrollBar().value()) if self.tabla else (0, 1, 0)
        vaciar(self._lugar)
        titulos = [f"{DIAS[s.fecha.weekday()][:3].capitalize()}\n{s.fecha.day}/{s.fecha.month}" for s in self._sesiones]
        self.tabla = una = tabla(["Persona", *titulos, *AL_FINAL], anchas=("Persona",))
        una.columnas.minimos[0] = 230
        una.setAccessibleName("Asistencia")
        for n, s in enumerate(self._sesiones, 1):
            una.horizontalHeaderItem(n).setToolTip(self._sobre(s))
            una.horizontalHeaderItem(n).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        llenar(una, (self._fila(persona_id, nombre) for persona_id, nombre in self._personas))
        for fila in range(una.rowCount()):
            for columna in range(1, una.columnCount()):
                una.item(fila, columna).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        una.setFixedHeight(alto_de_tabla(una, min(max(len(self._personas), 1), 40)))
        una.setProperty("filasALaVista", None)   # el alto ya quedó puesto, con sus títulos de dos renglones
        self._lugar.addWidget(una)
        una.cellClicked.connect(self._al_tocar)
        una.horizontalHeader().sectionClicked.connect(self._elegir_columna)
        _Teclado(una).marca.connect(self._poner)
        if self._personas:
            una.setCurrentCell(min(max(lugar[0], 0), len(self._personas) - 1), min(max(lugar[1], 0), una.columnCount() - 1))
            una.horizontalScrollBar().setValue(lugar[2])
        self._pintar()
        self._resumir()

    def _fila(self, persona_id: str, nombre: str) -> tuple:
        suyas = [SIN_SESION if s.suspendida else MARCAS.get(self._marcas.get((s.fecha, persona_id)), "") for s in self._sesiones]
        si, no, permiso = (suyas.count(MARCAS[m]) for m in ("presente", "ausente", "permiso"))
        anotadas = si + no + permiso
        return nombre, *suyas, *(str(n or "") for n in (si, no, permiso)), f"{si / anotadas:.0%}" if anotadas else ""

    def _pintar(self) -> None:
        """La sesión elegida, los feriados y las que no hubo se distinguen; la razón está escrita arriba y en el título de la columna."""
        elegida = self.sesion.currentIndex()
        for n, s in enumerate(self._sesiones):
            tono = "r_anulada" if s.suspendida else "elegido" if n == elegida else "r_feriado" if s.feriado else None
            for fila in range(self.tabla.rowCount()):
                self.tabla.item(fila, n + 1).setData(TONO, tono)

    def _resumir(self) -> None:
        hechas = {dia for (dia, _), marca in self._marcas.items() if marca == "presente"}
        llegaron = {persona for (_, persona), marca in self._marcas.items() if marca == "presente"}
        self._resumen.setText(
            "Todavía no hay personas inscritas en este grupo en esas fechas." if not self._personas
            else f"{len(self._personas)} {'persona' if len(self._personas) == 1 else 'personas'}. Sesiones con asistencia: {len(hechas)} de {len(self._sesiones)}. "
            f"Asistieron al menos una vez: {len(llegaron)}. El porcentaje es de las sesiones en que cada persona tiene algo anotado.")

    @staticmethod
    def _sobre(s: Sesion) -> str:
        partes = []
        if s.suspendida:
            partes.append(f"No hubo sesión{f': {s.motivo}' if s.motivo else ''}.")
        elif s.feriado:
            partes.append(f"Es feriado o día especial: {s.feriado}. Si hubo sesión, se registra igual; si no, use «No hubo sesión».")
        if s.extra and not s.suspendida:
            partes.append("Se agregó fuera del día usual del grupo.")
        if s.tema:
            partes.append(f"Tema: {s.tema}.")
        return " ".join(partes)

    def elegida(self) -> Sesion | None:
        n = self.sesion.currentIndex()
        return self._sesiones[n] if 0 <= n < len(self._sesiones) else None

    def _segun_sesion(self, *_) -> None:
        s = self.elegida()
        self._sobre_sesion.setText(self._sobre(s) or "Presione «Asistieron todos» y después cambie a quien no llegó." if s else "Este grupo no tiene sesiones en esas fechas. Con «Agregar sesión» se registra una en cualquier día.")
        for boton in (self._no_hubo, self._detalle):
            boton.setEnabled(s is not None)
        self._todos.setEnabled(s is not None and not s.suspendida and bool(self._personas))
        self._no_hubo.setText("Sí hubo sesión" if s and s.suspendida else "No hubo sesión…")
        self._pintar()

    def _elegir_columna(self, columna: int) -> None:
        if 0 < columna <= len(self._sesiones):
            self.sesion.setCurrentIndex(columna - 1)

    # --- Marcar ---

    def _al_tocar(self, fila: int, columna: int) -> None:
        if 0 < columna <= len(self._sesiones):
            actual = self._marcas.get((self._sesiones[columna - 1].fecha, self._personas[fila][0]))
            self._poner(fila, columna, CICLO[(CICLO.index(actual) + 1) % len(CICLO)])

    def _poner(self, fila: int, columna: int, marca: str | None) -> None:
        if not 0 < columna <= len(self._sesiones) or not 0 <= fila < len(self._personas):
            return
        s, (persona_id, nombre) = self._sesiones[columna - 1], self._personas[fila]
        self.sesion.setCurrentIndex(columna - 1)
        if s.suspendida:
            self.avisar_sin_nombrar("Ese día está anotado que no hubo sesión. Para registrar asistencia, use antes «Sí hubo sesión»")
            return
        asistencia.marcar(self._base, self._el_grupo().id, s.fecha, {persona_id: marca})
        self._marcas.pop((s.fecha, persona_id), None)
        if marca:
            self._marcas[s.fecha, persona_id] = marca
        for n, dicho in enumerate(self._fila(persona_id, nombre)):
            self.tabla.item(fila, n).setText(dicho)
        self.tabla.item(fila, columna).setToolTip(NOMBRES.get(marca, ""))
        self._resumir()

    def asistieron_todos(self) -> None:
        s = self.elegida()
        faltan = {p: "presente" for p, _ in self._personas if (s.fecha, p) not in self._marcas}
        asistencia.marcar(self._base, self._el_grupo().id, s.fecha, faltan)
        self._mostrar()
        self.hecho(f"Asistencia marcada: {len(faltan)}. Cambie a quien no llegó" if faltan else "Todas las personas ya tenían algo anotado en esa sesión")

    # --- La sesión ---

    def _al_no_hubo(self) -> None:
        s, grupo = self.elegida(), self._el_grupo()
        if s.suspendida:
            asistencia.anotar(self._base, grupo.id, s.fecha, estado="normal", motivo="")
            self._mostrar()
            self.hecho("Se anotó que sí hubo sesión")
            return
        anotadas = sum(dia == s.fecha for dia, _ in self._marcas)
        motivo = pedir_texto(self, "No hubo sesión", f"El {s.fecha:%d/%m/%Y} quedará sin sesión y no contará en los informes."
                             + (f" Hay {anotadas} asistencias anotadas ese día: se conservan, pero no se cuentan." if anotadas else ""),
                             "Motivo", "Anotar que no hubo", "Escriba el motivo para continuar.", inicial=s.feriado)
        if motivo is None:
            return
        asistencia.anotar(self._base, grupo.id, s.fecha, estado="suspendida", motivo=motivo)
        self._mostrar()
        self.hecho("Se anotó que no hubo sesión")

    def agregar_sesion(self) -> None:
        """En una fecha que no es la usual del grupo: una reposición o una sesión extra."""
        if not (grupo := self._el_grupo()):
            self.avisar_sin_nombrar("Primero elija un grupo")
            return
        ventana = DialogoNuevaSesion(self, self._base, self._sesiones)
        if not ventana.exec():
            return
        asistencia.anotar(self._base, grupo.id, ventana.fecha)
        if not self.periodo.periodo.tiene(ventana.fecha):
            self.periodo.poner("mes", ventana.fecha)
        self._mostrar(ir_a=ventana.fecha)
        self.hecho("Se agregó la sesión")

    def _mas(self) -> list:
        s = self.elegida()
        con_marcas = bool(s) and any(dia == s.fecha for dia, _ in self._marcas)
        return [("Borrar lo marcado en esta sesión", self._borrar_marcas if con_marcas else None),
                ("Quitar la sesión agregada", self._quitar_sesion if s and s.extra and s.id and not con_marcas else None)]

    def _borrar_marcas(self) -> None:
        s = self.elegida()
        asistencia.marcar(self._base, self._el_grupo().id, s.fecha, {p: None for dia, p in self._marcas if dia == s.fecha})
        self._mostrar()
        self.hecho("Se borró lo marcado en esa sesión")

    def _quitar_sesion(self) -> None:
        asistencia.quitar(self._base, self.elegida().id)
        self._mostrar()
        self.hecho("Se quitó la sesión")

    def _ver_detalle(self) -> None:
        s, grupo = self.elegida(), self._el_grupo()
        ventana = DialogoSesion(self, self._base, grupo, s)
        if ventana.exec():
            asistencia.anotar(self._base, grupo.id, s.fecha, tema=ventana.tema.text(), observaciones=ventana.observaciones.toPlainText())
            self._mostrar()
            self.hecho("Se guardaron los datos de la sesión")

    # --- Llevarla fuera ---

    def _para_llevar(self) -> tuple[str, str, list, list]:
        grupo, p = self._el_grupo(), self.periodo.periodo
        columnas = ["Persona", *(f"{s.fecha:%d/%m}" for s in self._sesiones), *AL_FINAL]
        return (f"Asistencia del grupo {grupo.codigo}, {p.nombre}", "X: asistió. A: faltó. P: permiso.", columnas,
                [self._fila(*persona) for persona in self._personas])

    def _al_exportar(self, como: str) -> None:
        seccion = self._para_llevar()
        if exportar(self, seccion[0], [seccion], como):
            self.hecho("Se guardó la asistencia")


class DialogoNuevaSesion(DialogoCorto):
    def __init__(self, padre, base, ya_estan: list[Sesion]):
        super().__init__(padre, "Agregar sesión", "Agregar")
        self._base, self._ya_estan = base, {s.fecha for s in ya_estan}
        self.columna.addWidget(texto("Las sesiones del día usual del grupo ya aparecen solas. Agregue aquí una reposición o una sesión en otra fecha.", "ayuda"))
        self.dia = Fecha(puede_ser_futura=True)
        self.formulario.addRow("Fecha", self.dia.con_ayuda())
        self._especial = texto("", "aviso")
        self._especial.hide()
        self.columna.addWidget(self._especial)
        self.dia.textChanged.connect(self._segun_dia)

    def _segun_dia(self) -> None:
        try:
            dia = self.dia.valor()
        except ValueError:
            dia = None
        nombre = feriados.entre(self._base, dia, dia).get(dia, "") if dia else ""
        self._especial.setText(f"Ese día es: {nombre}. Puede agregar la sesión de todos modos.")
        poner_visible(self._especial, bool(nombre))
        if self.isVisible():
            self.ajustar_alto()

    def revisar(self) -> None:
        try:
            self.fecha = self.dia.valor()
        except ValueError:
            self.fecha = None
        if not self.fecha:
            raise ValueError("Escriba la fecha, por ejemplo 5/8/2027, o elíjala en el calendario.")
        if self.fecha in self._ya_estan:
            raise ValueError("Ese día ya tiene su columna en el cuadro.")


class DialogoSesion(DialogoCorto):
    """El tema, las observaciones y los documentos de una sesión."""

    def __init__(self, padre, base, grupo: consultas.Grupo, s: Sesion):
        super().__init__(padre, f"Sesión del {s.fecha:%d/%m/%Y}", "Guardar", 720)
        self.columna.addWidget(texto(f"Grupo {grupo.codigo}, {calendario.horario_del_grupo(grupo)}", "ayuda"))
        self.tema = Campo(s.tema, placeholderText="Opcional. Lo que se vio o se hizo", revisa=TEXTO)
        self.observaciones = Redaccion(base, 80)
        self.observaciones.setPlainText(s.observaciones)
        self.formulario.addRow("Tema", self.tema)
        self.formulario.addRow("Observaciones", self.observaciones)
        # Para enlazar un documento, la sesión tiene que estar guardada.
        self.documentos = Enlazados(base, "sesion", "Documentos de la sesión")
        self.formulario.addRow(self.documentos)
        self.documentos.mostrar(s.id or asistencia.anotar(base, grupo.id, s.fecha))

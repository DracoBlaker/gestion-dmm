"""Inicio: cómo va el mes en cada proyecto, lo que quedó sin guardar y accesos a lo común."""

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from cmc.datos import borradores, programas
from cmc.pantallas import logotipo
from cmc.pantallas.controles import EnRenglones, poner_visible
from cmc.pantallas.iconos import poner_icono, vestir
from cmc.pantallas.piezas import Pagina, SelectorDeMes, etiqueta, momento_en_texto, tarjeta, texto, vaciar
from cmc.pantallas.preparar import DialogoPreparar
from cmc.reglas.calendario import MESES
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.tareas import mes as tareas, respaldo
from cmc.tareas.respaldo import DIAS_SIN_EXTERNO, dias_sin_respaldo_externo

DEL_MES = {"planilla", "informe", "actividades"}   # herramientas de las que hay algo que decir cada mes
ALTO_DEL_LOGO = 64


class PaginaInicio(Pagina):
    ir_a = Signal(str, str)      # sección o herramienta, y programa (vacío si es común)
    registrar = Signal()
    completar = Signal(str, int, int, bool)   # recorrer uno por uno lo que falta: programa, año, mes y si es solo lo del mes
    cambio = Signal()            # se eligió qué programas mostrar

    def __init__(self, base):
        super().__init__("Bienvenida", "Seleccione un proyecto o consulte el registro de personas.")
        self._base = base
        self._saludo = self.titulo
        self._logo = QLabel()
        self._encabezado.insertWidget(0, self._logo)
        self._encabezado.setSpacing(16)

        self._recuperar, self._borradores = tarjeta()
        self._recuperar.setObjectName("destacado")
        self.cuerpo.addWidget(self._recuperar)

        self._aviso, interior = tarjeta()
        self._texto_aviso = texto("")
        ir_a_respaldos = QPushButton("Ir a «Respaldos»")
        ir_a_respaldos.clicked.connect(lambda: self.ir_a.emit("Respaldos", ""))
        interior.addWidget(self._texto_aviso)
        interior.addWidget(ir_a_respaldos, alignment=Qt.AlignmentFlag.AlignLeft)
        self.cuerpo.addWidget(self._aviso)

        self._elegir, self._opciones = tarjeta()
        self._elegir.setObjectName("destacado")
        self.cuerpo.addWidget(self._elegir)

        self._del_mes = QWidget()
        fila = QHBoxLayout(self._del_mes)
        fila.setContentsMargins(0, 0, 0, 0)
        rotulo = texto("Así va el mes de", "seccion")
        rotulo.setWordWrap(False)
        self.mes = SelectorDeMes()
        self.mes.cambio.connect(self._mostrar_programas)
        fila.addWidget(rotulo)
        fila.addWidget(self.mes, 1)
        self.cuerpo.addWidget(self._del_mes)

        self._programas = QVBoxLayout()
        self._programas.setSpacing(16)
        self.cuerpo.addLayout(self._programas)

        marco, interior = tarjeta()
        interior.addWidget(texto("Otros proyectos", "seccion"))
        interior.addWidget(texto(
            "Cree un proyecto nuevo. Los que ya están registrados se muestran o se ocultan en «Ajustes».", "ayuda"))
        crear = QPushButton("Ir a «Proyectos»")
        self._otros = marco
        crear.clicked.connect(lambda: self.ir_a.emit("Programas", ""))
        interior.addWidget(crear, alignment=Qt.AlignmentFlag.AlignLeft)
        self.cuerpo.addWidget(marco)

        marco, interior = tarjeta()
        interior.addWidget(texto("Personas", "seccion"))
        interior.addWidget(texto("Registro común a todos los proyectos. Antes de agregar a una persona, compruebe que no esté registrada.", "ayuda"))
        fila = QHBoxLayout()
        buscar = QPushButton("Buscar personas")
        registrar = QPushButton("Registrar persona", objectName="principal")
        buscar.clicked.connect(lambda: self.ir_a.emit("Personas", ""))
        registrar.clicked.connect(self.registrar)
        fila.addWidget(registrar)
        fila.addWidget(buscar)
        fila.addStretch()
        interior.addLayout(fila)
        self.cuerpo.addWidget(marco)

        self._respaldo = texto("", "ayuda")
        self.cuerpo.addWidget(self._respaldo)

    def poner_logo(self) -> None:
        imagen = logotipo.leer(self._base)
        self._logo.setPixmap(imagen.scaledToHeight(ALTO_DEL_LOGO, Qt.TransformationMode.SmoothTransformation) if imagen else QPixmap())
        poner_visible(self._logo, imagen is not None)

    def al_mostrar(self) -> None:
        nombre = self._base.fila("SELECT nombre FROM responsable WHERE id = ?", (self._base.responsable_id,))
        self._saludo.setText(f"Hola, {nombre['nombre']}" if nombre else "Le damos la bienvenida")
        dias = dias_sin_respaldo_externo(self._base, datetime.now())
        self._aviso.setVisible(dias is None or dias >= DIAS_SIN_EXTERNO)
        self._texto_aviso.setText(
            "No se ha guardado ningún respaldo fuera de este equipo. Si el equipo se daña, los datos se perderían."
            if dias is None else f"El último respaldo fuera de este equipo se hizo hace {dias} días. Conviene guardar uno nuevo.")
        automaticos = respaldo.automaticos()
        self._respaldo.setText(
            (f"Último respaldo en este equipo: {datetime.fromtimestamp(automaticos[0].stat().st_mtime):%d/%m/%Y %H:%M}. " if automaticos
             else "Todavía no hay respaldos en este equipo: se hace uno al cerrar el sistema. ")
            + ("" if dias is None else "Último respaldo fuera de este equipo: hoy." if dias == 0
               else f"Último respaldo fuera de este equipo: hace {dias} {'día' if dias == 1 else 'días'}."))
        self._mostrar_borradores()
        self._mostrar_programas()

    # --- Lo que quedó sin guardar ---

    def hay_por_recuperar(self) -> bool:
        return bool(borradores.por_recuperar(self._base))

    def _mostrar_borradores(self) -> None:
        vaciar(self._borradores)
        hallados = borradores.por_recuperar(self._base)
        self._recuperar.setVisible(bool(hallados))
        if not hallados:
            return
        self._borradores.addWidget(texto("Quedó algo sin guardar", "seccion"))
        self._borradores.addWidget(texto("El sistema se cerró antes de guardar lo siguiente. Puede continuar donde se quedó o descartarlo.", "ayuda"))
        for b in hallados:
            renglon = QWidget()
            fila = QHBoxLayout(renglon)
            fila.setContentsMargins(0, 0, 0, 0)
            fila.addWidget(texto(f"Actividad «{b.actividad.titulo.strip() or 'sin nombre'}», escrita el {momento_en_texto(b.momento)}"), 1)
            seguir, quitar = QPushButton("Continuar", objectName="principal"), QPushButton("Descartar")
            seguir.clicked.connect(lambda _=False, b=b: self._continuar(b))
            quitar.clicked.connect(lambda _=False, b=b: self._descartar(b))
            fila.addWidget(seguir)
            fila.addWidget(quitar)
            self._borradores.addWidget(renglon)

    def _continuar(self, b: borradores.Borrador) -> None:
        visibles = {p.id for p in programas.de_este_equipo(self._base)}
        de_quien = b.actividad.programa_id if b.actividad.programa_id in visibles else ""
        self.pide_actividad.emit(b.actividad.id, de_quien, b)

    def _descartar(self, b: borradores.Borrador) -> None:
        borradores.descartar(self._base, b.id)
        self._mostrar_borradores()
        self.hecho("Se descartó lo que quedó sin guardar", lambda: self._no_descartar(b))

    def _no_descartar(self, b: borradores.Borrador) -> None:
        borradores.anotar(self._base, b.id, b.actividad)
        self._mostrar_borradores()

    # --- Proyectos y su mes ---

    def _mostrar_programas(self) -> None:
        vaciar(self._programas)
        visibles = programas.de_este_equipo(self._base)
        self._mostrar_eleccion(not visibles)
        self._del_mes.setVisible(any(DEL_MES & set(p.paginas) for p in visibles))
        for programa in visibles:
            marco, interior = tarjeta()
            interior.addWidget(texto(programa.nombre, "seccion"))
            if programa.descripcion:
                interior.addWidget(texto(programa.descripcion, "ayuda"))
            if DEL_MES & set(programa.paginas):
                interior.addLayout(self._como_va(programa))
            fila = EnRenglones()
            for clave in programa.paginas:
                boton = QPushButton(HERRAMIENTAS[clave].nombre)
                boton.setToolTip(HERRAMIENTAS[clave].para_que)
                boton.clicked.connect(lambda _=False, c=clave, p=programa.id: self.ir_a.emit(c, p))
                poner_icono(boton, clave, "suave")
                fila.addWidget(boton)
            interior.addLayout(fila)
            self._programas.addWidget(marco)
        vestir(self)

    def _como_va(self, programa) -> EnRenglones:
        """Las etiquetas de lo que falta en el mes y, si se puede, el botón que lo crea todo."""
        anio, mes = self.mes.anio, self.mes.mes
        estado = tareas.estado(self._base, programa, anio, mes)
        fila = EnRenglones()
        if programa.usa("planilla"):
            con_clases, sin = len(estado.con_clases), len(estado.sin_planilla)
            fila.addWidget(etiqueta("Sin clases este mes" if not con_clases else f"Planillas creadas: {con_clases - sin} de {con_clases}",
                                    "" if not con_clases else "aviso_tinta" if sin else "verde"))
        if programa.usa("informe"):
            fila.addWidget(etiqueta("Informe creado" if estado.informe_creado else "Informe sin crear", "verde" if estado.informe_creado else "aviso_tinta"))
        if programa.usa("actividades"):
            cuantas = len(estado.incompletas)
            if estado.por_confirmar:
                una = etiqueta(f"Por confirmar: {len(estado.por_confirmar)}", "aviso_tinta")
                una.setToolTip("Actividades planificadas cuya fecha ya pasó:\n" + "\n".join(f"•  {a.titulo}" for a in estado.por_confirmar[:12]))
                fila.addWidget(una)
            una = etiqueta(f"Actividades incompletas: {cuantas}" if cuantas else "Actividades al día", "aviso_tinta" if cuantas else "verde")
            una.setToolTip("\n".join(f"•  {a.titulo}" for a in estado.incompletas[:12]))
            fila.addWidget(una)
            if cuantas or estado.por_confirmar:
                completar = QPushButton("Completar una por una", objectName="enlace")
                completar.setToolTip("Lleva directamente a cada dato que falta en las actividades")
                completar.clicked.connect(lambda _=False, p=programa.id: self.completar.emit(p, anio, mes, False))
                fila.addWidget(completar)
        if programa.usa("planilla") or programa.usa("informe"):
            preparar = QPushButton(f"Preparar {MESES[mes - 1]}…", objectName="enlace")
            preparar.setToolTip("Crea en un paso las planillas y el informe del mes, y dice qué falta")
            preparar.clicked.connect(lambda _=False, p=programa: self.preparar(p))
            fila.addWidget(preparar)
        return fila

    def preparar(self, programa) -> None:
        ventana = DialogoPreparar(self, self._base, programa, self.mes.anio, self.mes.mes)
        if ventana.exec() and ventana.resumen:
            self.hecho(ventana.resumen)
        if ventana.completar:
            self.completar.emit(programa.id, self.mes.anio, self.mes.mes, True)
            return
        self._mostrar_programas()

    def _mostrar_eleccion(self, si: bool) -> None:
        """La primera vez, o con datos traídos de otro equipo, se elige qué programas ver aquí."""
        self._elegir.setVisible(si)
        self._otros.setVisible(not si)
        vaciar(self._opciones)
        if not si:
            return
        self._opciones.addWidget(texto("Seleccione los proyectos que se usarán en este equipo", "seccion"))
        self._opciones.addWidget(texto("Un proyecto reúne los grupos, las planillas y los informes de un curso o de otro trabajo que se hace durante el año. "
                                       "Los que no marque se conservan y se pueden mostrar después en «Ajustes».", "ayuda"))
        self.casillas = {}
        for programa in programas.todos(self._base):
            casilla = QCheckBox(programa.nombre + (f". {programa.descripcion}" if programa.descripcion else ""))
            self.casillas[programa.id] = casilla
            self._opciones.addWidget(casilla)
        if self.casillas:
            mostrar = QPushButton("Mostrar los proyectos marcados", objectName="principal", enabled=False)
            for casilla in self.casillas.values():
                casilla.toggled.connect(lambda: mostrar.setEnabled(any(c.isChecked() for c in self.casillas.values())))
            mostrar.clicked.connect(self.mostrar_marcados)
            self._opciones.addWidget(mostrar, alignment=Qt.AlignmentFlag.AlignLeft)
        crear = QPushButton("Crear un proyecto nuevo")
        crear.clicked.connect(lambda: self.ir_a.emit("Programas", ""))
        self._opciones.addWidget(crear, alignment=Qt.AlignmentFlag.AlignLeft)

    def mostrar_marcados(self) -> None:
        for programa_id, casilla in self.casillas.items():
            if casilla.isChecked():
                programas.mostrar_en_este_equipo(self._base, programa_id, True)
        self.cambio.emit()
        self.al_mostrar()

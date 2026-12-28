"""Aspecto, nombres de quienes usan el sistema, carpetas y revisión del equipo."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget,
)

from cmc import rutas
from cmc.datos import consultas, oficinas, programas, responsables
from cmc.pantallas.actualizar import Version
from cmc.pantallas.apariencia_ajustes import Apariencia, Colores, Logotipo, tarjeta_de_atajos
from cmc.pantallas.controles import EnRenglones, Lista, alto_de_tabla, con_menu, elegidas, llenar, tabla
from cmc.pantallas.etiquetas import TarjetaDeEtiquetas
from cmc.pantallas.piezas import Pagina, Pestanas, abrir, avisar, confirmar, pedir_texto, recordatorio, tarjeta, texto, vaciar
from cmc.pantallas.oficina import TODAS, DialogoOficinaDe
from cmc.tareas import personas_de_prueba, sesion
from cmc.tareas.comprobar import comprobar_equipo
from cmc.tareas.ortografia import NOMBRES


class Proyectos(QWidget):
    """Qué proyectos se ven en este equipo. Los demás se conservan."""

    cambio = Signal()  # la ventana vuelve a armar el menú

    def __init__(self, base):
        super().__init__()
        self._base = base
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        marco, interior = tarjeta()
        columna.addWidget(marco)
        interior.addWidget(texto("Proyectos que se ven en este equipo", "seccion"))
        interior.addWidget(texto("Los que no marque desaparecen del menú y de «Proyectos», solo en este equipo. Sus datos se conservan "
                                 "y se pueden mostrar de nuevo.", "ayuda"))
        self._lugar = QVBoxLayout()
        interior.addLayout(self._lugar)
        self.casillas: dict[str, QCheckBox] = {}

    def mostrar(self) -> None:
        vaciar(self._lugar)
        self.casillas = {}
        for programa in programas.todos(self._base):
            casilla = self.casillas[programa.id] = QCheckBox(programa.nombre + (f". {programa.oficina}" if programa.oficina else ""))
            casilla.setChecked(programa.en_este_equipo)
            casilla.toggled.connect(lambda si, p=programa.id: self._al_marcar(p, si))
            self._lugar.addWidget(casilla)
        if not self.casillas:
            self._lugar.addWidget(texto("Todavía no hay proyectos. Se crean en la pantalla «Proyectos»."))

    def _al_marcar(self, programa_id: str, si: bool) -> None:
        programas.mostrar_en_este_equipo(self._base, programa_id, si)
        self.cambio.emit()


class PaginaAjustes(Pagina):
    cambiaron_nombres = Signal()
    cambio_aspecto = Signal()
    cambio_logo = Signal()
    instalar = Signal(object)   # el instalador de una versión nueva

    def __init__(self, base):
        super().__init__("Ajustes", "Lo que elija aquí es para este equipo.", base, "ajustes")
        self._base = base
        self.apariencia, self.logotipo = Apariencia(), Logotipo(base)
        self.apariencia.cambio.connect(self.cambio_aspecto)
        self.apariencia.cambio.connect(self.logotipo.mostrar)
        self.logotipo.cambio.connect(self.cambio_logo)
        self.pestanas = Pestanas(con_marco=False)
        self.cuerpo.addWidget(self.pestanas)
        apariencia, proyectos, de_etiquetas, quienes, equipo = (self._hoja(nombre) for nombre in ("Apariencia", "Proyectos", "Etiquetas", "Personas que lo usan", "Equipo"))
        apariencia.addWidget(self.apariencia)
        self.colores = Colores()
        self.colores.cambio.connect(self.cambio_aspecto)
        self.apariencia.cambio.connect(self.colores.mostrar)
        apariencia.addWidget(self.colores)
        apariencia.addWidget(self.logotipo)
        apariencia.addWidget(tarjeta_de_atajos())
        self.proyectos = Proyectos(base)
        proyectos.addWidget(self.proyectos)
        self.etiquetas = TarjetaDeEtiquetas(base)
        de_etiquetas.addWidget(self.etiquetas)
        self._crear_nombres(quienes)
        marco, interior = tarjeta()
        interior.addWidget(texto("Comprobación del equipo", "seccion"))
        self._puntos = QFormLayout()
        self._puntos.setVerticalSpacing(10)
        self._puntos.setHorizontalSpacing(24)
        interior.addLayout(self._puntos)
        equipo.addWidget(marco)

        botones = QHBoxLayout()
        self._copiar = QPushButton("Copiar resultado")
        self._copiar.clicked.connect(self._al_copiar)
        botones.addWidget(self._copiar)
        botones.addStretch()
        interior.addLayout(botones)

        marco, interior = tarjeta()
        interior.addWidget(texto("Carpetas", "seccion"))
        interior.addWidget(texto(
            "Son las carpetas donde el sistema guarda sus archivos. Úselas para consultarlos o copiarlos. Si "
            "mueve o borra uno, el sistema no podrá encontrarlo.", "ayuda"))
        fila = EnRenglones()
        for nombre, carpeta in (("Documentos de trabajo", rutas.carpeta_de_trabajo), ("Archivos exportados", rutas.carpeta_de_exportados), ("Documentos creados", rutas.carpeta_de_documentos), ("Plantillas", rutas.carpeta_de_plantillas),
                                ("Respaldos", rutas.carpeta_de_respaldos), ("Todos los datos", rutas.carpeta_de_datos)):
            boton = QPushButton(nombre)
            boton.clicked.connect(lambda _=False, c=carpeta: self._abrir(c()))
            fila.addWidget(boton)
        interior.addLayout(fila)
        interior.addWidget(texto(f"Lo que se exporta va a: {rutas.carpeta_de_exportados()}", "ayuda"))
        interior.addWidget(texto(f"Ubicación de los datos: {rutas.carpeta_de_datos()}", "ayuda"))
        equipo.addWidget(marco)

        if consultas.leer_configuracion(base, "datos_de_prueba"):  # solo en una instalación de prueba
            marco, interior = tarjeta()
            interior.addWidget(texto("Datos de prueba", "seccion"))
            interior.addWidget(texto("Agrega a nueve personas ficticias que estuvieron en varios años, cursos, proyectos y actividades: graduadas, "
                                     "finalizadas y retiradas. Sirven para probar el historial, las listas y las fichas parecidas.", "ayuda"))
            self.ficticias = QPushButton("Agregar personas ficticias")
            self.ficticias.clicked.connect(self._al_agregar_ficticias)
            interior.addWidget(self.ficticias, alignment=Qt.AlignmentFlag.AlignLeft)
            equipo.addWidget(marco)

        self.version = Version()
        self.version.instalar.connect(self.instalar)
        equipo.addWidget(self.version)

    def _hoja(self, nombre: str) -> QVBoxLayout:
        hoja = QWidget()
        columna = QVBoxLayout(hoja)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(16)
        self.pestanas.addTab(hoja, nombre)
        return columna

    def _al_agregar_ficticias(self) -> None:
        cuantas = personas_de_prueba.agregar(self._base)
        self.hecho(f"Se agregaron {cuantas} personas ficticias. Búsquelas en «Personas»" if cuantas
                   else "Ya están agregadas, o falta un proyecto con grupos")
        self.proyectos.cambio.emit()   # con ellas se crea un proyecto

    # --- Nombres ---

    def _crear_nombres(self, hoja) -> None:
        marco, interior = tarjeta()
        interior.addWidget(texto("Personas que usan el sistema", "seccion"))
        interior.addWidget(texto("Son los nombres que aparecen al abrir el sistema y en el historial de cambios. Si uno está "
                                 "mal escrito, corríjalo. Si está repetido, elija el incorrecto y únalo con el correcto. La oficina decide qué se "
                                 "muestra primero a cada persona; quien no tiene ve lo de todas.", "ayuda"))
        self.nombres = tabla(["Nombre", "Oficina"], anchas=("Nombre", "Oficina"))
        interior.addWidget(self.nombres)
        interior.addWidget(recordatorio(self.nombres, "«Editar nombre», «Elegir su oficina», «Unir» y «Quitar»"))
        fila = QHBoxLayout()
        corregir = QPushButton("Editar nombre…")
        oficina = QPushButton("Elegir su oficina…")
        self._unir = QPushButton("Unir con otro nombre…")
        self._quitar = QPushButton("Quitar de la lista…", objectName="peligro")
        acciones = ((corregir, self._al_corregir), (oficina, self._al_elegir_oficina), (self._unir, self._al_unir), (self._quitar, self._al_quitar))
        con_menu(self.nombres, lambda _: [(b.text(), hacer if b.isEnabled() else None) for b, hacer in acciones])
        for boton, accion in acciones:
            boton.clicked.connect(accion)
            fila.addWidget(boton)
        fila.addStretch()
        interior.addLayout(fila)
        hoja.addWidget(marco)

    def _llenar_nombres(self) -> None:
        self._responsables = responsables.todos(self._base)
        nombres = {o.id: o.nombre for o in oficinas.con_algo(self._base)}
        llenar(self.nombres, ((f"{n} (en uso ahora)" if i == self._base.responsable_id else n,
                               nombres.get(oficinas.de_responsable(self._base, i), TODAS))
                              for i, n in self._responsables))
        self.nombres.setFixedHeight(alto_de_tabla(self.nombres, min(max(len(self._responsables), 1), 6)))
        self.nombres.selectRow(0)
        for boton in (self._unir, self._quitar):
            boton.setEnabled(len(self._responsables) > 1)

    def _elegido(self) -> tuple[str, str]:
        filas = elegidas(self.nombres)
        return self._responsables[filas[0] if filas else 0]

    def _al_corregir(self) -> None:
        if not self._responsables:
            return
        quien, nombre = self._elegido()
        nuevo = pedir_texto(self, "Editar nombre", "El nombre corregido también aparecerá en el historial de cambios.", "Nombre y apellido",
                            "Guardar", "Escriba el nombre para continuar.", inicial=nombre, revisa=NOMBRES)
        if nuevo:
            try:
                responsables.corregir(self._base, quien, nuevo)
            except ValueError as error:
                avisar(self, "No se corrigió el nombre", str(error))
                return
            self._cambiaron("Se corrigió el nombre")

    def _al_elegir_oficina(self) -> None:
        if not self._responsables:
            return
        quien, nombre = self._elegido()
        if DialogoOficinaDe(self, self._base, quien, nombre).exec():
            if quien == self._base.responsable_id:
                oficinas.usar(self._base, oficinas.de_responsable(self._base, quien))
            self._cambiaron("Se guardó su oficina")

    def _al_unir(self) -> None:
        sobra, nombre = self._elegido()
        parecido = responsables.parecido(self._base, nombre, sin_contar=sobra)
        otros = [r for r in self._responsables if r[0] != sobra]
        ventana = DialogoUnirNombre(self, nombre, otros, parecido)
        if ventana.exec():
            correcto = ventana.lista.currentData()
            lote, usaba = responsables.quitar(self._base, sobra, correcto), self._base.responsable_id == sobra
            if usaba:
                sesion.poner_responsable(self._base, correcto)
            self._cambiaron("Se unieron los nombres", lambda: self._deshacer_quitado(lote, sobra if usaba else None))

    def _al_quitar(self) -> None:
        quien, nombre = self._elegido()
        if quien == self._base.responsable_id:
            avisar(self, "Nombre en uso", f"{nombre} es quien usa el sistema en este momento.",
                   "Para quitar este nombre, elija antes a otra persona en la parte inferior del menú.")
        elif confirmar(self, "Quitar de la lista", f"{nombre} ya no aparecerá al abrir el sistema.",
                       "Quitar de la lista", "Los cambios que hizo se conservan en el historial con su nombre.", quita=True):
            lote = responsables.quitar(self._base, quien)
            self._cambiaron("Se quitó el nombre de la lista", lambda: self._deshacer_quitado(lote))

    def _deshacer_quitado(self, lote: str, usaba: str | None = None) -> bool:
        if not self._base.deshacer_lote(lote):
            return False
        if usaba:
            sesion.poner_responsable(self._base, usaba)
        self._llenar_nombres()
        self.cambiaron_nombres.emit()
        return True

    def _cambiaron(self, mensaje: str, deshacer=None) -> None:
        self._llenar_nombres()
        self.cambiaron_nombres.emit()
        self.hecho(mensaje, deshacer)

    @staticmethod
    def _abrir(carpeta) -> None:
        carpeta.mkdir(parents=True, exist_ok=True)
        abrir(carpeta)

    def al_mostrar(self) -> None:
        self.proyectos.mostrar()
        self.etiquetas.mostrar()
        self._llenar_nombres()
        while self._puntos.rowCount():
            self._puntos.removeRow(0)
        self._copiar.setText("Copiar resultado")
        self._resultado = comprobar_equipo(self._base)
        for punto in self._resultado:
            # El estado va con palabra además de símbolo, para no depender del color.
            self._puntos.addRow(punto.nombre, texto(f"{'✓' if punto.bien else '⚠ Revisar:'} {punto.detalle}"))

    def _al_copiar(self) -> None:
        lineas = [f"{'Bien' if p.bien else 'REVISAR'} | {p.nombre}: {p.detalle}" for p in self._resultado]
        QApplication.clipboard().setText("\n".join(lineas))
        self._copiar.setText("Resultado copiado")


class DialogoUnirNombre(QDialog):
    def __init__(self, padre, sobra: str, otros, parecido):
        super().__init__(padre)
        self.setWindowTitle("Unir con otro nombre")
        self.setMinimumWidth(460)
        columna = QVBoxLayout(self)
        columna.setSpacing(12)
        columna.addWidget(texto(f"«{sobra}» dejará de aparecer y sus cambios se mostrarán con el nombre correcto. "
                                "Elija el nombre correcto:"))
        self.lista = Lista([(nombre, quien) for quien, nombre in otros])
        if parecido:
            self.lista.setCurrentIndex(self.lista.findData(parecido[0]))
        columna.addWidget(self.lista)
        botones = QDialogButtonBox()
        botones.addButton("Unir nombres", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

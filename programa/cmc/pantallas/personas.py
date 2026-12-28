"""Lista de personas: buscar, registrar, unir repetidas y anular."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QPushButton, QVBoxLayout, QWidget,
)

from cmc.datos import personas, programas
from cmc.pantallas import acciones
from cmc.pantallas.controles import (
    FONDO_ANULADA, FONDO_AVISO, FONDO_NO, FONDO_VARIOS, EnRenglones, TablaMarcable, boton_para_marcar, con_menu, despues, elegidas, en_orden, ordenable,
    poner_visible, quitar_orden, resaltar,
)
from cmc.pantallas.etiquetas import DialogoEtiquetar
from cmc.pantallas.ficha import Ficha
from cmc.pantallas.importar import DialogoImportar
from cmc.pantallas.filtros import BarraDeFiltros
from cmc.pantallas.inscripcion import DialogoInscripcion
from cmc.pantallas.listas import exportar_personas, formas_de_exportar, imprimir_personas
from cmc.pantallas.piezas import Pagina, boton_mas, desplegar, momento_en_texto, texto
from cmc.pantallas.telefonos import ver_telefonos
from cmc.pantallas.unir import DialogoParecidas
from cmc.reglas.calendario import anio_de_trabajo
from cmc.reglas.requisitos import Edad, revisar_edad
from cmc.tareas import parecidas

MAXIMO_EN_LISTA = 300
ETIQUETAS, EDAD, MOTIVO = 7, 8, 9  # columnas que solo se ven cuando hacen falta


class PaginaPersonas(Pagina):
    def __init__(self, base):
        super().__init__("Personas", "Una sola ficha por persona, para todos los proyectos.", base, "personas")
        self._base = base
        self.lista = _Lista(base)
        self.ficha = Ficha(base)
        self.cuerpo.addWidget(self.lista)
        self.cuerpo.addWidget(self.ficha)
        self.ficha.hide()
        self._regresar = None  # a dónde ir al cerrar la ficha, si se abrió desde otra página
        self.lista.abrir_persona.connect(self.abrir_ficha)
        for parte in (self.lista, self.ficha):
            parte.hecho.connect(self.hecho)
            parte.deshacible.connect(self.hecho)
        self.ficha.otra.connect(self._ir_a_otra)
        self.ficha.salir.connect(self.volver)
        self.boton_de_crear("Registrar persona…", lambda _: self.abrir_ficha(""))

    def abrir_ficha(self, persona_id: str, regresar=None, a_donde: str = "") -> None:
        """Con el identificador vacío, abre una ficha nueva. «regresar» es a dónde ir al cerrarla, y «a_donde», su nombre."""
        self._regresar, self._a_donde = regresar, a_donde
        self.ficha.volver.setText(f"← Volver a {a_donde}" if a_donde else "← Volver" if regresar else "← Volver a la lista")
        self.ficha.cargar(persona_id or None)
        self._decir_lugar()
        self.lista.hide()
        self.ficha.show()
        self.editar_con(self.ficha.barra)
        self.verticalScrollBar().setValue(0)

    # --- Ficha siguiente y anterior, en el orden de la lista ---

    def _decir_lugar(self) -> None:
        ids = self.lista.en_la_lista()
        self.ficha.poner_lugar(ids.index(self.ficha.persona_id) + 1 if self.ficha.persona_id in ids else 0, len(ids))

    def _ir_a_otra(self, paso: int) -> None:
        ids = self.lista.en_la_lista()
        if self.ficha.persona_id in ids and self.ficha.puede_salir():
            lugar = ids.index(self.ficha.persona_id) + paso
            if 0 <= lugar < len(ids):
                self.abrir_ficha(ids[lugar], self._regresar, self._a_donde)
                self.lista.elegir(ids[lugar])

    def filtros_en_uso(self) -> dict:
        return self.lista.barra.en_uso()

    def poner_filtros(self, guardados: dict) -> None:
        self.lista.barra.poner(guardados)

    def volver(self) -> None:
        self.ficha.hide()
        self.lista.show()
        self.editar_con(None)
        # La lista aparece como estaba y enseguida se pone al día.
        self.lista.barra.actualizar()
        despues(self.lista.buscar)
        if self._regresar:
            regresar, self._regresar = self._regresar, None
            regresar()

    def al_mostrar(self) -> None:
        self.lista.barra.actualizar()
        if self.lista.isVisibleTo(self):
            self.lista.buscar()

    def ponerse_al_dia(self) -> None:
        self.al_mostrar() if self.abierto() is None else self.ficha.cargar(self.ficha.persona_id)

    def abierto(self) -> tuple | None:
        return None if self.ficha.isHidden() or not self.ficha.persona_id else ("persona", self.ficha.persona_id)

    def editando(self) -> bool:
        return not self.ficha.isHidden()

    def sin_guardar(self) -> bool:
        return not self.ficha.isHidden() and self.ficha.sin_guardar()

    def puede_salir(self) -> bool:
        return self.ficha.isHidden() or self.ficha.puede_salir()


class _Lista(QWidget):
    abrir_persona = Signal(str)
    hecho = Signal(str)
    deshacible = Signal(str, object)

    def __init__(self, base):
        super().__init__()
        self._casos = QTimer(self, singleShot=True, interval=1500)  # una vez por sesión: comparar a todos toma un momento
        self._casos.timeout.connect(self._contar_parecidas)
        self._base, self._personas, self._vistas, self._sobre_la_lista = base, [], None, ""
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        columna.setSpacing(12)
        self.barra = BarraDeFiltros(base)
        self.buscador = self.barra.buscador
        columna.addWidget(self.barra)

        self._ver = QPushButton("Editar ficha")
        self._unir = QPushButton("Unir fichas repetidas…")
        self._unir.setToolTip("Busca las fichas que podrían ser de la misma persona. Si marca dos o más, une esas")
        self._anular = QPushButton("Anular…", objectName="peligro")
        self._reactivar = QPushButton("Reactivar")
        self.con_anuladas = QCheckBox("Mostrar también las fichas anuladas")
        self._planilla = QPushButton("Imprimir ficha de inscripción…")
        self._planilla.setToolTip("La ficha del Ministerio, llena, de cada persona marcada")
        self._planilla.clicked.connect(lambda: self.planilla())
        self._imprimir, self._exportar = QPushButton("Imprimir lista…"), QPushButton("Exportar  ▾")
        self.tabla = TablaMarcable(["Nombre", "Nacimiento", "Documento", "Municipio", "Grupos actuales", "Registrada", "Última inscripción", "Etiquetas", "Edad por revisar",
                            "Motivo de anulación"], anchas=("Nombre", "Edad por revisar", "Motivo de anulación"), con_elegida=True)
        fila = EnRenglones()
        # Las que cambian varias fichas aparecen al marcar a alguien. Siempre están también en «Más».
        for pieza in (boton_para_marcar(self.tabla), self._ver, self._imprimir, self._exportar, self._planilla, self._unir, self._anular,
                      self._reactivar, boton_mas(self._mas), self.con_anuladas):
            fila.addWidget(pieza)
        columna.addLayout(fila)
        self._hay_parecidas = QPushButton(objectName="enlace")
        self._hay_parecidas.clicked.connect(lambda: self.unir([]))
        self._hay_parecidas.hide()
        columna.addWidget(self._hay_parecidas, alignment=Qt.AlignmentFlag.AlignLeft)
        self._cuantas = texto("", "ayuda")
        self._para_quien = texto("", "recordatorio")
        columna.addWidget(self._para_quien)
        columna.addWidget(self._cuantas)
        self.tabla.setColumnHidden(MOTIVO, True)
        self.tabla.columnas.minimos[0] = 250
        self.tabla.setMinimumHeight(460)
        columna.addWidget(self.tabla)

        ordenable(self.tabla, self.buscar)
        self.barra.orden.currentIndexChanged.connect(self._al_elegir_orden)
        self.barra.cambio.connect(self.buscar)
        self.buscador.returnPressed.connect(self._abrir_elegida)
        self.con_anuladas.toggled.connect(self._al_mostrar_anuladas)
        self._ver.clicked.connect(self._abrir_elegida)
        self._unir.clicked.connect(lambda: self.unir())
        self._anular.clicked.connect(lambda: self.anular())
        self._reactivar.clicked.connect(lambda: self.reactivar())
        self.tabla.cellDoubleClicked.connect(self._abrir_elegida)
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        self.tabla.cambio.connect(self._segun_eleccion)
        self._imprimir.clicked.connect(self._al_imprimir)
        self._exportar.clicked.connect(lambda: desplegar(self._exportar, formas_de_exportar(self._al_exportar, self._al_ver_telefonos)))
        con_menu(self.tabla, self._opciones)

    def _mas(self) -> list:
        en_uso = [p for p in self.elegidas() if not p.anulada]
        return [("Importar personas…", self._al_importar), ("Buscar fichas repetidas…", lambda: self.unir([])),
                (f"Imprimir {len(en_uso)} fichas de inscripción…" if len(en_uso) > 1 else "Imprimir ficha de inscripción…", self.planilla if en_uso else None),
                ("Etiquetas…", self.etiquetar if en_uso else None),
                (_con_cantidad("Anular", en_uso) + "…", self.anular if en_uso else None)]

    def _opciones(self, fila: int) -> list:
        """Las acciones de los botones, para la fila tocada o, si está marcada, para todas las marcadas."""
        una = self._personas[fila]
        lista = self.elegidas() if una.id in self.tabla.marcadas else [una]
        en_uso, anuladas = [p for p in lista if not p.anulada], [p for p in lista if p.anulada]
        opciones = [("Editar ficha", self._abrir_elegida),
                    (self._planilla.text(), (lambda: self.planilla(en_uso)) if en_uso else None),
                    ("Etiquetas…", (lambda: self.etiquetar(en_uso)) if en_uso else None),
                    (self._unir.text(), (lambda: self.unir(lista)) if not anuladas else None),
                    (_con_cantidad("Anular", en_uso) + "…", (lambda: self.anular(lista)) if en_uso else None)]
        return opciones + ([(_con_cantidad("Reactivar", anuladas), lambda: self.reactivar(lista))] if anuladas else [])

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        if self._hay_parecidas.property("contadas") is None:
            self._casos.start()

    def _contar_parecidas(self) -> None:
        cuantas = len(parecidas.buscar(self._base))
        self._hay_parecidas.setProperty("contadas", cuantas)
        self._hay_parecidas.setText("Hay un caso de fichas parecidas. Revisarlo" if cuantas == 1 else f"Hay {cuantas} casos de fichas parecidas. Revisarlos")
        poner_visible(self._hay_parecidas, bool(cuantas))

    def en_la_lista(self) -> list[str]:
        return [p.id for p in self._vistas[0]] if self._vistas else []

    def elegir(self, persona_id: str) -> None:
        if (fila := next((n for n, p in enumerate(self._personas) if p.id == persona_id), None)) is not None:
            self.tabla.selectRow(fila)

    def _al_elegir_orden(self) -> None:
        quitar_orden(self.tabla)
        self.buscar()

    def _al_imprimir(self) -> None:
        imprimir_personas(self, self._base, "Lista de personas", personas=self._quienes())

    def _al_exportar(self, como: str) -> None:
        if exportar_personas(self, self._base, "Lista de personas", como, personas=self._quienes()):
            self.hecho.emit("Se guardó la lista")

    def _al_ver_telefonos(self, formato: str) -> None:
        if ver_telefonos(self, self._base, self._quienes(), formato=formato):
            self._vistas = None
            self.buscar()

    def _quienes(self) -> list:
        """Las marcadas o todas las que cumplen con los filtros, aunque en pantalla se muestre solo una parte."""
        halladas = [p.id for p in self._vistas[0]]
        marcadas = [p.id for p in self.elegidas()] if self.tabla.marcadas else []
        return [*([("Solo las marcadas", marcadas)] if marcadas else []), *([("Todas las de la lista", halladas)] if halladas else [])]

    def _al_mostrar_anuladas(self) -> None:
        """La casilla se marca de inmediato; la lista llega un instante después."""
        self._cuantas.setText("Actualizando la lista…")
        self.repaint()
        QApplication.processEvents()
        despues(self.buscar, 10)

    def buscar(self, *_) -> None:
        con_anuladas = self.con_anuladas.isChecked()
        con_edades = [p for p in programas.de_este_equipo(self._base) if p.usa("edades")]
        halladas = en_orden(self.tabla, self.barra.buscar(con_anuladas), lambda p: _fila(p, aviso_por_edad(p, con_edades)))
        self._sobre_la_lista = (
            ("1 persona" if len(halladas) == 1 else f"{len(halladas)} personas") if 0 < len(halladas) <= MAXIMO_EN_LISTA
            else "Ninguna persona cumple con la búsqueda y los filtros." if not halladas
            else f"Se muestran {MAXIMO_EN_LISTA} de {len(halladas)}. Use el buscador o los filtros para ver a las demás.")
        vistas = (halladas, con_anuladas, con_edades)
        if vistas == self._vistas:
            self._segun_eleccion()
            return  # nada cambió: se conservan la elección y el lugar en la lista
        antes = self._la_elegida()
        self._vistas, self._personas = vistas, halladas[:MAXIMO_EN_LISTA]
        avisos = [aviso_por_edad(p, con_edades) for p in self._personas]
        self.tabla.setColumnHidden(ETIQUETAS, not any(p.etiquetas for p in self._personas))
        self.tabla.setColumnHidden(EDAD, not any(razon for _, razon in avisos))
        self.tabla.setColumnHidden(MOTIVO, not con_anuladas)
        self.tabla.poner([p.id for p in self._personas], (_fila(p, aviso) for p, aviso in zip(self._personas, avisos)))
        for fila, (edad, _) in enumerate(avisos):
            if self._personas[fila].anulada:
                resaltar(self.tabla, fila, FONDO_ANULADA)
            elif edad != Edad.BIEN:
                resaltar(self.tabla, fila, FONDO_NO if edad == Edad.NO else FONDO_AVISO)
            elif self._personas[fila].en_varios:
                resaltar(self.tabla, fila, FONDO_VARIOS)
        if self._personas:
            self.tabla.selectRow(next((n for n, p in enumerate(self._personas) if antes and p.id == antes.id), 0))
        self._segun_eleccion()

    def _la_elegida(self) -> personas.PersonaEnLista | None:
        """La de la fila elegida, esté marcada o no."""
        filas = elegidas(self.tabla)
        return self._personas[filas[0]] if filas and filas[0] < len(self._personas) else None

    def elegidas(self) -> list[personas.PersonaEnLista]:
        """Las marcadas, aunque ahora un filtro no las muestre. Si no hay ninguna, la de la fila elegida."""
        marcadas = self.tabla.marcadas
        if not marcadas:
            return [self._la_elegida()] if self._la_elegida() else []
        halladas = [p for p in self._vistas[0] if p.id in marcadas] if self._vistas else []
        return halladas if len(halladas) == len(marcadas) else [
            p for p in personas.buscar(self._base, con_anuladas=True) if p.id in marcadas]

    def _segun_eleccion(self) -> None:
        lista, marcadas = self.elegidas(), len(self.tabla.marcadas)
        en_uso, anuladas = [p for p in lista if not p.anulada], [p for p in lista if p.anulada]
        self._ver.setEnabled(self._la_elegida() is not None)
        self._unir.setEnabled(bool(lista) and not anuladas)
        self._anular.setEnabled(bool(en_uso))
        self._planilla.setEnabled(bool(en_uso))
        self._anular.setText(_con_cantidad("Anular", en_uso) + "…")
        for boton in (self._planilla, self._unir, self._anular):
            poner_visible(boton, marcadas > 0)
        self._reactivar.setVisible(self.con_anuladas.isChecked() or bool(anuladas))
        self._reactivar.setEnabled(bool(anuladas))
        self._reactivar.setText(_con_cantidad("Reactivar", anuladas))
        for boton in (self._imprimir, self._exportar):
            boton.setEnabled(bool(marcadas or (self._vistas and self._vistas[0])))
        ocultas = marcadas - len(self.tabla.marcadas & {p.id for p in self._personas})
        una = self._la_elegida()
        self._para_quien.setText(
            "" if not lista else f"Seleccionado: «{una.nombre}». Los botones son para esa ficha." if not marcadas
            else (f"«Editar ficha» es para la fila seleccionada: «{una.nombre}». " if una else "")
            + "Los demás botones son para " + ("la marcada." if marcadas == 1 else f"las {marcadas} marcadas."))
        self._cuantas.setText(self._sobre_la_lista + ("" if not marcadas else
            f"  Marcadas: {marcadas}" + (f", {ocultas} de ellas fuera de esta búsqueda." if ocultas else ".")))

    def _abrir_elegida(self, *_) -> None:
        if self.barra.espera.isActive():
            self.buscar()
        if una := self._la_elegida():
            self.abrir_persona.emit(una.id)

    def planilla(self, lista: list | None = None) -> None:
        DialogoInscripcion(self, self._base, [p.id for p in lista or self.elegidas() if not p.anulada]).exec()

    def etiquetar(self, lista: list | None = None) -> None:
        ids = [p.id for p in lista or self.elegidas() if not p.anulada]
        una = self._la_elegida()
        if DialogoEtiquetar(self, self._base, "persona", ids, una.nombre if len(ids) == 1 and una else f"{len(ids)} personas").exec():
            self.barra.actualizar()
            self._terminar("Se guardaron las etiquetas")

    def _al_importar(self) -> None:
        ventana = DialogoImportar(self, self._base)
        if ventana.exec():
            self._terminar(ventana.resumen)

    def unir(self, lista: list | None = None) -> None:
        """Con dos o más marcadas, une esas. Si no, muestra las que se parecen en todo el registro."""
        ids = [p.id for p in (self.elegidas() if lista is None else lista)]
        ventana = DialogoParecidas(self, self._base, ids if len(ids) > 1 else ())
        ventana.exec()
        self._casos.start()
        if ventana.separadas and not ventana.uniones:
            self._terminar("Se anotó que son personas distintas", lambda: self._deshacer_uniones([], ventana.separadas))
        elif ventana.uniones:
            hechas = len(ventana.uniones)
            self._terminar("Se unieron las fichas" if hechas == 1 else f"Se unieron las fichas de {hechas} personas",
                           lambda: self._deshacer_uniones(ventana.uniones, ventana.separadas))
        elif ventana.otra and ids and (repetida := acciones.unir(self, self._base, ids[0])):
            self._terminar("Se unieron las dos fichas", lambda: self._deshacer_uniones([((ids[0], repetida), ids[0])], []))

    def _deshacer_uniones(self, uniones: list, separadas: list) -> None:
        for distintas in separadas:
            parecidas.olvidar(self._base, distintas)
        for ids, queda in reversed(uniones):
            parecidas.separar(self._base, ids, queda)
        self._vistas = None
        self.buscar()

    def anular(self, lista: list | None = None) -> None:
        """Anula solo las que están en uso, aunque también haya anuladas entre las marcadas."""
        ids = [p.id for p in lista or self.elegidas() if not p.anulada]
        if acciones.anular(self, self._base, ids):
            self._terminar("Se anuló la ficha" if len(ids) == 1 else f"Se anularon {len(ids)} fichas", lambda: self._deshacer_anulacion(ids))

    def _deshacer_anulacion(self, ids: list[str]) -> None:
        for persona_id in ids:
            personas.reactivar(self._base, persona_id)
        self._vistas = None
        self.buscar()

    def reactivar(self, lista: list | None = None) -> None:
        ids = [p.id for p in lista or self.elegidas() if p.anulada]
        for persona_id in ids:
            personas.reactivar(self._base, persona_id)
        self._terminar("Se reactivó la ficha" if len(ids) == 1 else f"Se reactivaron {len(ids)} fichas")

    def _terminar(self, mensaje: str, deshacer=None) -> None:
        self.tabla.marcadas = set()
        self._vistas = None  # para que la lista se arme otra vez, ya sin marcas
        self.deshacible.emit(mensaje, deshacer)
        self.buscar()


def _con_cantidad(accion: str, lista: list) -> str:
    return f"{accion} {len(lista)}" if len(lista) > 1 else accion


def _fila(p, aviso) -> tuple:
    return (f"{p.nombre} (anulada)" if p.anulada else p.nombre, personas.fecha_corta(p.nacimiento), p.documento,
            p.municipio, p.grupos, momento_en_texto(p.registrada), momento_en_texto(p.inscrita) if p.inscrita else "", ", ".join(p.etiquetas), aviso[1], p.motivo)


def aviso_por_edad(persona, con_edades) -> tuple[Edad, str]:
    """Lo peor que pasa con su edad en los programas de este equipo, y en cuáles."""
    casos: dict[tuple[Edad, str], list[str]] = {}
    for p in con_edades:
        edad, razon = revisar_edad(p.parametros, persona.nacimiento, anio_de_trabajo())
        if edad != Edad.BIEN:
            casos.setdefault((edad, razon), []).append(p.nombre)
    if not casos:
        return Edad.BIEN, ""
    (edad, razon), nombres = min(casos.items(), key=lambda caso: caso[0][0] != Edad.NO)
    if edad == Edad.NO:
        razon = f"No se puede inscribir: {razon[0].lower()}{razon[1:]}"
    # Si es igual en todos los programas, sobra decir en cuáles.
    return edad, razon if len(nombres) == len(con_edades) else f"{razon} ({', '.join(nombres)})"

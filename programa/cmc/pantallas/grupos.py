"""Grupos de un programa: horario, cupo y personas inscritas."""

from datetime import date, time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialogButtonBox, QFormLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from cmc.datos import consultas, filtros, grupos, personas, programas
from cmc.pantallas import acciones
from cmc.pantallas.controles import (
    FONDO_AVISO, FONDO_NO, FONDO_VARIOS, EnRenglones, Hora, Lista, ListaEscribible, Numero, TablaMarcable, abrir_bajo,
    alto_de_tabla, boton_para_marcar, con_menu, elegidas, en_orden, llenar, ordenable, poner_barras, poner_visible, quitar_orden, resaltar, tabla,
)
from cmc.pantallas.elegir_fechas import menu_de_periodos
from cmc.pantallas.escritura import Campo, Fecha
from cmc.pantallas.filtros import RenglonDeFiltros
from cmc.pantallas.listas import exportar_personas, formas_de_exportar, imprimir_personas
from cmc.pantallas.cambiar_grupo import DialogoCambiarGrupo
from cmc.pantallas.importar import DialogoImportar
from cmc.pantallas.inscribir import DialogoInscribir
from cmc.pantallas.inscripcion import DialogoInscripcion
from cmc.pantallas.ayudas import DATOS
from cmc.pantallas.telefonos import ver_telefonos
from cmc.pantallas.piezas import (
    Interrogante, Pagina, VentanaConDatos, boton_mas, con_explicacion, confirmar, desplegar, llevar_a, momento_en_texto, pedir_texto, recordatorio, tarjeta,
    texto,
)
from cmc.reglas import calendario, lugares, sireex
from cmc.reglas.requisitos import Edad, datos_que_faltan, revisar_edad
from cmc.tareas.ortografia import NOMBRES, TEXTO

COMO_SIREEX = "Como en SIREEX"
ORDENES = {
    "Nombre": lambda p: (),       # ya vienen por nombre
    "Inscritas más recientemente": lambda p: tuple(-ord(letra) for letra in p["inscrita"]),
    "Registradas más recientemente": lambda p: tuple(-ord(letra) for letra in p["registrada"]),
    "De menor a mayor edad": lambda p: -(p["nacimiento"] or date.min).toordinal(),
    "De mayor a menor edad": lambda p: (p["nacimiento"] or date.max).toordinal(),
    COMO_SIREEX: lambda p: sireex.clave(p["nombres"], p["apellidos"]),
}

# Columnas que se ven solo a veces: con el orden de SIREEX, y si alguien está en varios grupos.
CODIGO, TELEFONO, DESDE, INSCRITA, EN_OTROS = 1, 3, 4, 5, 6
FILTROS_DEL_GRUPO = ("edad", "sexo", "municipio", "falta", "registrada", "whatsapp")
INSCRITOS = 6  # en la tabla de grupos


class PaginaGrupos(Pagina):
    def __init__(self, base):
        super().__init__("Grupos", "Horarios del proyecto y personas inscritas en cada uno.", base, "grupos")
        self._base, self._grupos, self._inscritos = base, [], []
        self._programa = programas.leer(base)
        self._anio = Lista([(str(a), a) for a in range(min([2026, *consultas.anios_con_grupos(base)]),
                                                       max([calendario.anio_de_trabajo() + 1, *consultas.anios_con_grupos(base)]) + 1)])
        self._anio.setCurrentIndex(self._anio.findData(calendario.anio_de_trabajo()))
        self.boton_de_crear("Crear grupo…", lambda _: self._abrir_dialogo(None))
        self._cambiar, self._duplicar = QPushButton("Editar grupo…"), QPushButton("Duplicar grupo…")
        self._duplicar.setToolTip("Crea otro grupo con los mismos datos, sin sus personas")
        fila = QHBoxLayout()
        fila.addWidget(texto("Año"))
        fila.addWidget(self._anio)
        fila.addStretch()
        fila.itemAt(0).widget().setWordWrap(False)
        self.cuerpo.addLayout(fila)
        self.tabla = tabla(["Grupo", "Día", "Horario", "Curso", "Nivel", "Lugar", "Inscritos"], anchas=("Curso", "Lugar"))
        self.tabla.setColumnHidden(4, not self._programa.usa("niveles"))
        self._vacio = texto("No hay grupos registrados en este año. Para agregar el primero, use «Crear grupo».", "ayuda")
        self.cuerpo.addWidget(self.tabla)
        self.cuerpo.addWidget(self._vacio)
        self.cuerpo.addWidget(recordatorio(self.tabla, "«Editar grupo» y «Duplicar grupo»"))
        fila = QHBoxLayout()
        fila.addWidget(self._cambiar)
        fila.addWidget(self._duplicar)
        fila.addStretch()
        self.cuerpo.addLayout(fila)

        self._marco, interior = tarjeta()
        self._titulo = texto("", "seccion")
        interior.addWidget(self._titulo)
        fila = EnRenglones()
        inscribir = QPushButton("Inscribir personas…", objectName="principal")
        self._quitar = QPushButton("Quitar del grupo…", objectName="peligro")
        fila.addWidget(inscribir)
        self._mover = QPushButton("Cambiar de grupo…")
        self.inscritos = TablaMarcable(["Nombre", "Código MINEDUC", "Edad", "Teléfono", "Desde", "Se inscribió", "También está en", "Por revisar"],
                                       anchas=("Nombre", "Por revisar"), se_abre=True)
        fila.addWidget(boton_para_marcar(self.inscritos))
        self._planilla = QPushButton("Imprimir ficha de inscripción…")
        self._planilla.setToolTip("La ficha del Ministerio, llena, de las personas marcadas o de todo el grupo")
        self._planilla.clicked.connect(self._al_pedir_planilla)
        self._imprimir, self._exportar = QPushButton("Imprimir lista…"), QPushButton("Exportar  ▾")
        # Las tres últimas aparecen al marcar a alguien. Con el botón derecho sobre una persona también están.
        for boton in (self._imprimir, self._exportar, self._planilla, self._mover, self._quitar, boton_mas(self._mas)):
            fila.addWidget(boton)
        ordenar = QHBoxLayout()  # el texto y su lista pasan juntos al otro renglón
        self.orden_explicado = Interrogante(DATOS["orden_sireex"])
        rotulo = texto("Ordenar por")
        rotulo.setWordWrap(False)
        ordenar.addWidget(rotulo)
        self.orden = Lista([(nombre, nombre) for nombre in ORDENES])
        ordenar.addWidget(self.orden)
        ordenar.addWidget(self.orden_explicado)
        ordenar.setContentsMargins(0, 0, 0, 0)
        orden = QWidget()
        orden.setLayout(ordenar)
        fila.addWidget(orden)
        interior.addLayout(fila)
        self.filtros = RenglonDeFiltros(lambda: base, {c: filtros.FILTROS[c] for c in FILTROS_DEL_GRUPO})
        self.filtros.cambio.connect(self._mostrar_inscritos)
        interior.addWidget(self.filtros)
        interior.addWidget(self.inscritos)
        self.cuerpo.addWidget(self._marco)

        self._anio.currentIndexChanged.connect(self.al_mostrar)
        ordenable(self.tabla, self.al_mostrar)
        ordenable(self.inscritos, self._mostrar_inscritos)
        self.orden.currentIndexChanged.connect(lambda: quitar_orden(self.inscritos))  # antes de mostrarlos otra vez
        self._cambiar.clicked.connect(lambda: self._abrir_dialogo(self.elegido()))
        self._duplicar.clicked.connect(self._al_duplicar)
        self.tabla.cellDoubleClicked.connect(lambda *_: self._abrir_dialogo(self.elegido()))
        self.tabla.itemSelectionChanged.connect(self._otro_grupo)
        self.inscritos.cambio.connect(self._segun_marcadas)
        self._imprimir.clicked.connect(self._al_imprimir)
        self._exportar.clicked.connect(lambda: desplegar(self._exportar, self._formas()))
        con_menu(self.tabla, self._opciones_de_grupo)
        con_menu(self.inscritos, self._opciones_de_persona)
        self.orden.currentIndexChanged.connect(self._mostrar_inscritos)
        inscribir.clicked.connect(self._al_inscribir)
        self._quitar.clicked.connect(self._al_quitar)
        self._mover.clicked.connect(lambda: self.cambiar_a_otro(self._marcadas()))
        self.inscritos.cellDoubleClicked.connect(lambda fila, _: self.pide_ficha.emit(self._inscritos[fila]["id"]))

    def _opciones_de_grupo(self, _fila: int) -> list:
        return [("Editar grupo…", lambda: self._abrir_dialogo(self.elegido())),
                ("Duplicar grupo…", self._al_duplicar),
                ("Inscribir personas…", self._al_inscribir),
                ("Imprimir lista…", self._al_imprimir if self._inscritos else None),
                *((f"Exportar: {nombre}", hacer if self._inscritos else None) for nombre, hacer in self._formas())]

    def _mas(self) -> list[tuple]:
        ids, marcadas = [p["id"] for p in self._inscritos], self._marcadas()
        return [("Importar personas…", self._al_importar),
                ("Imprimir las fichas de inscripción de todo el grupo…", (lambda: self.planilla(ids)) if ids else None),
                ("Cambiar de grupo a las marcadas…", (lambda: self.cambiar_a_otro(marcadas)) if marcadas else None),
                ("Quitar del grupo a las marcadas…", self._al_quitar if marcadas else None)]

    def _formas(self) -> list[tuple]:
        return formas_de_exportar(self._al_exportar, self._al_ver_telefonos)

    def _opciones_de_persona(self, fila: int) -> list:
        """Con el botón derecho se trabaja con esa persona, aunque haya otras marcadas."""
        persona = self._inscritos[fila]["id"]
        return [("Editar su ficha", lambda: self.pide_ficha.emit(persona)),
                ("Imprimir ficha de inscripción…", lambda: self.planilla([persona])),
                ("Cambiar de grupo…", lambda: self.cambiar_a_otro([persona])),
                ("Quitar del grupo…", lambda: self._quitar_a([persona]))]

    def filtros_en_uso(self) -> dict:
        return {"anio": self._anio.currentData()} if self._anio.currentData() != calendario.anio_de_trabajo() else {}

    def poner_filtros(self, guardados: dict) -> None:
        if (lugar := self._anio.findData(guardados.get("anio"))) >= 0:
            self._anio.setCurrentIndex(lugar)

    def elegir(self, grupo_id: str, editar: bool = True) -> None:
        """Muestra ese grupo y, si se pide, abre sus datos."""
        for anio in (self._anio.currentData(), *(self._anio.itemData(n) for n in range(self._anio.count()))):
            if any(g.id == grupo_id for g in consultas.grupos(self._base, anio)):
                self._anio.setCurrentIndex(self._anio.findData(anio))
                break
        else:
            return
        self.tabla.selectRow(next(n for n, g in enumerate(self._grupos) if g.id == grupo_id))
        if editar:
            self._abrir_dialogo(self.elegido())

    def _marcadas(self) -> list[str]:
        return [p["id"] for p in self._inscritos if p["id"] in self.inscritos.marcadas]

    def _al_ver_telefonos(self, formato: str) -> None:
        grupo, marcadas = self.elegido(), self._marcadas()
        quienes = ([("Las marcadas", marcadas)] if marcadas else []) + [(f"Todas las de {grupo.codigo}", [p["id"] for p in self._inscritos])]
        if ver_telefonos(self, self._base, quienes, grupo.codigo, formato):
            self._mostrar_inscritos()

    def _al_pedir_planilla(self) -> None:
        self.planilla(self._marcadas() or [p["id"] for p in self._inscritos])

    def planilla(self, ids: list[str]) -> None:
        DialogoInscripcion(self, self._base, ids, self.elegido()).exec()

    def _al_duplicar(self) -> None:
        if grupo := self.elegido():
            self._abrir_dialogo(None, copia=grupo)

    def _al_imprimir(self) -> None:
        imprimir_personas(self, self._base, "Lista de grupos", **self._para_llevar())

    def _al_exportar(self, como: str) -> None:
        if exportar_personas(self, self._base, "Lista de grupos", como, **self._para_llevar()):
            self.hecho("Se guardó la lista")

    def _para_llevar(self) -> dict:
        """Lo que va en una lista para imprimir o exportar: uno o varios grupos, en el orden que se ve en pantalla."""
        grupo, marcadas = self.elegido(), self._marcadas()
        orden = ORDENES[self.orden.currentData()]
        return dict(
            detalle=f"{self._programa.nombre}.", marcado=grupo.id,
            personas=[(f"Solo las marcadas de {grupo.codigo}", marcadas)] if marcadas else [],
            grupos=[(g.id, g.codigo, f"{g.nombre_curso}. {calendario.horario_del_grupo(g).capitalize()}. {g.lugar}") for g in self._grupos],
            personas_de=lambda grupo_id: [p["id"] for p in sorted(grupos.inscritos(self._base, grupo_id), key=orden)],
            ademas=("mineduc",) if self.orden.currentData() == COMO_SIREEX else ())

    def elegido(self) -> consultas.Grupo | None:
        filas = elegidas(self.tabla)
        return self._grupos[filas[0]] if filas and filas[0] < len(self._grupos) else None

    def al_mostrar(self, *_) -> None:
        antes = self.elegido()
        self._grupos = consultas.grupos(self._base, self._anio.currentData())
        cuentas = {g.id: len(grupos.inscritos(self._base, g.id)) for g in self._grupos}

        def fila_de(g) -> tuple:
            return (
             g.codigo + _de_otro_anio(g, self._anio.currentData()), calendario.DIAS[g.dia_semana].capitalize(), calendario.horario_en_texto(g),
             g.nombre_curso, g.nivel, g.lugar, self._cuantas(cuentas[g.id], g))

        self._grupos = en_orden(self.tabla, self._grupos, fila_de)
        llenar(self.tabla, map(fila_de, self._grupos))
        poner_barras(self.tabla, INSCRITOS, [(cuentas[g.id], g.cupo) if self._programa.usa("cupos") and g.cupo else None for g in self._grupos])
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self._grupos), 1), 8)))
        hay = bool(self._grupos)
        for pieza in (self.tabla, self._marco):
            pieza.setVisible(hay)
        self._vacio.setVisible(not hay)
        self._cambiar.setEnabled(hay)
        self._duplicar.setEnabled(hay)
        if hay:
            self.tabla.selectRow(next((n for n, g in enumerate(self._grupos) if antes and g.id == antes.id), 0))

    def _cuantas(self, inscritas: int, grupo) -> str:
        con_cupo = self._programa.usa("cupos") and grupo.cupo
        return f"{inscritas} de {grupo.cupo}" if con_cupo else str(inscritas)

    def _otro_grupo(self) -> None:
        self.inscritos.marcadas.clear()  # lo marcado era del grupo anterior
        self._mostrar_inscritos()

    def _mostrar_inscritos(self, *_) -> None:
        grupo = self.elegido()
        if not grupo:
            return
        hoy = date.today()

        def fila_de(p) -> tuple:
            return (p["nombre"], p["codigo"], str(calendario.edad(p["nacimiento"], hoy)) if p["nacimiento"] else "", p["telefono"],
                    personas.fecha_corta(p["desde"]), momento_en_texto(p["inscrita"]), p["ademas"], self._por_revisar(p)[0])

        todos = grupos.inscritos(self._base, grupo.id)
        self._total = len(todos)
        if elegidos := self.filtros.elegidos:
            quedan = {p.id for p in filtros.aplicar(personas.buscar(self._base), elegidos, "nombre", hoy)}
            todos = [p for p in todos if p["id"] in quedan]
        self._inscritos = en_orden(self.inscritos, sorted(todos, key=ORDENES[self.orden.currentData()]), fila_de)
        self.inscritos.marcadas &= {p["id"] for p in self._inscritos}
        self._titulo.setText(f"Personas inscritas en {grupo.codigo}: {self._cuantas(self._total, grupo)}"
                             + (f". Con estos filtros: {len(self._inscritos)}" if elegidos else ""))
        revisiones = [self._por_revisar(p) for p in self._inscritos]
        self.inscritos.poner([p["id"] for p in self._inscritos], map(fila_de, self._inscritos))
        # El código permite comprobar que cada fila sea la misma persona que en SIREEX.
        para_notas = self.orden.currentData() == COMO_SIREEX
        self.inscritos.setColumnHidden(CODIGO, not para_notas)
        for columna in (TELEFONO, DESDE, INSCRITA):  # dejan espacio para leer los nombres completos
            self.inscritos.setColumnHidden(columna, para_notas)
        self.inscritos.setColumnHidden(EN_OTROS, not any(p["ademas"] for p in self._inscritos))
        for fila, (_, color) in enumerate(revisiones):
            if color or self._inscritos[fila]["ademas"]:
                resaltar(self.inscritos, fila, color or FONDO_VARIOS)
        self.inscritos.setFixedHeight(alto_de_tabla(self.inscritos, min(max(len(self._inscritos), 1), 10)))
        for boton in (self._planilla, self._imprimir, self._exportar):
            boton.setEnabled(bool(self._inscritos))
        self._segun_marcadas()

    def _por_revisar(self, p: dict) -> tuple[str, str]:
        """Lo que falta o no cumple una persona inscrita, y el color de su fila."""
        caso, razon = Edad.BIEN, ""
        if self._programa.usa("edades"):
            caso, razon = revisar_edad(self._programa.parametros, p["nacimiento"], self.elegido().anio)
        if caso == Edad.NO:
            razon = f"No cumple la edad mínima: {razon[0].lower()}{razon[1:]}"
        faltan = [f for f in datos_que_faltan(self._programa.parametros, p["hay"]) if f not in razon]
        razones = [r for r in (razon, f"Falta: {calendario.unir_en_frase([f.lower() for f in faltan])}" if faltan else "") if r]
        return ". ".join(razones), FONDO_NO if caso == Edad.NO else FONDO_AVISO if razones else ""

    def _segun_marcadas(self) -> None:
        cuantas = len(self.inscritos.marcadas)
        self._quitar.setEnabled(cuantas > 0)
        for boton in (self._planilla, self._mover, self._quitar):
            poner_visible(boton, cuantas > 0)
        self._mover.setEnabled(cuantas > 0)
        self._mover.setText(f"Cambiar a {cuantas} de grupo…" if cuantas > 1 else "Cambiar de grupo…")
        self._quitar.setText(f"Quitar a {cuantas} del grupo…" if cuantas > 1 else "Quitar del grupo…")

    def _abrir_dialogo(self, grupo, copia=None) -> None:
        de = grupo or copia
        ventana = DialogoGrupo(self, self._base, de.anio if de else self._anio.currentData(), grupo, copia)
        if ventana.exec():
            self.al_mostrar()
            self.tabla.selectRow(next((n for n, g in enumerate(self._grupos) if g.id == ventana.guardado), 0))
            self.hecho("Se guardó el grupo")

    def _al_inscribir(self) -> None:
        grupo = self.elegido()
        ventana = DialogoInscribir(self, self._base, grupo, grupo.anio)
        if ventana.exec():
            self.inscribir(ventana.elegidas)

    def _al_importar(self) -> None:
        ventana = DialogoImportar(self, self._base, f"al grupo {self.elegido().codigo}")
        if ventana.exec():
            self.inscribir(ventana.ids)

    def inscribir(self, ids: list[str]) -> None:
        grupo = self.elegido()
        total = self._total + len(ids)
        if self._programa.usa("cupos") and grupo.cupo and total > grupo.cupo and not confirmar(
                self, "Se supera el cupo", f"El grupo {grupo.codigo} quedaría con {total} personas y su cupo máximo es de "
                f"{grupo.cupo}.", "Inscribir de todos modos", "Puede cancelar y elegir a menos personas, o cambiar el cupo "
                "en «Editar grupo»."):
            return
        listas, fuera = acciones.inscribir_varias(self, self._base, ids, grupo)
        self.al_mostrar()
        self._mostrar_inscritos()
        mensaje = f"{listas} {'persona inscrita' if listas == 1 else 'personas inscritas'} en {grupo.codigo}"
        self.hecho(mensaje + (f". Sin cambios: {fuera}" if fuera else ""))

    def cambiar_a_otro(self, ids: list[str]) -> None:
        """Pasa a esas personas a otro grupo del proyecto. Su tiempo en este queda en la historia."""
        grupo = self.elegido()
        ventana = DialogoCambiarGrupo(self, self._base, grupo, len(ids), self._programa.usa("cupos"))
        if not ventana.exec():
            return
        nuevo, hechos = ventana.nuevo, []
        for persona_id in ids:
            try:
                hechos.append(grupos.cambiar_de_grupo(self._base, persona_id, nuevo.id, date.today(), grupo.id))
            except grupos.YaInscrita:  # ya estaba también en ese: no se toca
                pass
        self.al_mostrar()
        self._mostrar_inscritos()
        mensaje = f"{len(hechos)} {'persona pasó' if len(hechos) == 1 else 'personas pasaron'} de {grupo.codigo} a {nuevo.codigo}"
        ya = len(ids) - len(hechos)
        self.hecho(mensaje + (f". Ya {'estaba' if ya == 1 else 'estaban'} en {nuevo.codigo}: {ya}" if ya else ""),
                   (lambda: self._deshacer_cambios(hechos)) if hechos else None)

    def _deshacer_cambios(self, hechos: list) -> bool:
        deshechos = [grupos.deshacer_cambio(self._base, *uno) for uno in hechos]
        self.al_mostrar()
        self._mostrar_inscritos()
        return any(deshechos)

    def _al_quitar(self) -> None:
        self._quitar_a(sorted(self.inscritos.marcadas))

    def _quitar_a(self, ids: list[str]) -> None:
        grupo = self.elegido()
        quienes = (next(p["nombre"] for p in self._inscritos if p["id"] == ids[0]) + " dejará"
                   if len(ids) == 1 else f"{len(ids)} personas dejarán")
        motivo = pedir_texto(
            self, "Quitar del grupo", f"{quienes} de aparecer en el grupo {grupo.codigo}. Esta opción "
            "es para corregir una inscripción hecha por error. No borra la ficha ni la inscripción en otros grupos.",
            "Motivo", "Quitar del grupo", "Escriba el motivo para continuar.", quita=True)
        if motivo:
            quitadas = [grupos.quitar(self._base, persona_id, grupo.id, motivo) for persona_id in ids]
            self.al_mostrar()
            self._mostrar_inscritos()
            self.hecho("Se quitó a la persona del grupo" if len(ids) == 1 else f"Se quitó a {len(ids)} personas del grupo",
                       lambda: self._reponer(quitadas))

    def _reponer(self, inscripciones: list[str]) -> bool:
        repuestas = [grupos.reponer(self._base, i) for i in inscripciones]
        self.al_mostrar()
        self._mostrar_inscritos()
        return any(repuestas)


def _de_otro_anio(grupo, anio: int) -> str:
    """Señala al grupo que se creó en otro año y sigue en este."""
    return "" if grupo.anio == anio else f" (desde {grupo.anio})" if grupo.anio < anio else f" (sigue en {grupo.anio})"


DURACIONES = {
    "curso": "Calcular la de todo el curso", "mes": "Calcular la de cada mes", "escrita": "Escribirla a mano",
}


class DialogoGrupo(VentanaConDatos):
    """Datos del grupo y los que pide el encabezado de la planilla."""

    def __init__(self, padre, base, anio: int, grupo: consultas.Grupo | None, copia: consultas.Grupo | None = None):
        """«copia» es el grupo del que se toman los datos para crear otro."""
        super().__init__(padre)
        self.setWindowTitle(f"Editar el grupo {grupo.codigo}" if grupo else f"Duplicar el grupo {copia.codigo}" if copia else f"Crear un grupo en {anio}")
        self._base, self._anio, self._grupo, self._de, self.guardado = base, anio, grupo, grupo or copia, ""
        self._programa = programas.leer(base)
        # Lo que ya se usó en este programa se ofrece para no escribirlo otra vez.
        otros = consultas.grupos(base, anio)
        self._muestra = self._de or (otros[0] if otros else None)
        exterior = QVBoxLayout(self)
        hoja, interior = QScrollArea(), QWidget(objectName="interior")
        hoja.setWidgetResizable(True)
        hoja.setWidget(interior)
        exterior.addWidget(hoja, 1)
        columna = QVBoxLayout(interior)
        columna.setContentsMargins(4, 4, 16, 4)
        columna.setSpacing(10)
        self._crear_datos(columna, otros)
        self._ver_mas = QPushButton(objectName="enlace")
        columna.addWidget(self._ver_mas, alignment=Qt.AlignmentFlag.AlignLeft)
        self._mas_datos = QWidget()   # lo que el proyecto o el grupo anterior ya dicen
        columna.addWidget(self._mas_datos)
        dentro = QVBoxLayout(self._mas_datos)
        dentro.setContentsMargins(0, 0, 0, 0)
        self._crear_otros_datos(dentro)
        self._crear_planilla(dentro, otros)
        self._ver_mas.clicked.connect(lambda: self._mostrar_mas(self._mas_datos.isHidden()))
        self._mostrar_mas(grupo is not None)
        columna.addStretch()
        self.error = texto("", "error")
        self.error.hide()
        exterior.addWidget(self.error)
        botones = QDialogButtonBox()
        botones.addButton("Guardar grupo", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.guardar)
        botones.rejected.connect(self.reject)
        exterior.addWidget(botones)
        self._calcular()

    def aceptar(self) -> None:
        self.guardar()

    def _mostrar_mas(self, si: bool) -> None:
        self._mas_datos.setVisible(si)
        self._ver_mas.setText("Menos datos  ▴" if si else "Más datos: fechas, lugar y encabezado de la planilla  ▾" if self._programa.usa("planilla")
                              else "Más datos: fechas y lugar  ▾")
        self.resize(680, 720 if si else 420)

    def _crear_datos(self, columna, otros) -> None:
        grupo, muestra, usuales = self._de, self._muestra, self._programa.parametros
        self.codigo = Campo(self._grupo.codigo if self._grupo else "", placeholderText="Nombre corto, por ejemplo: L1 o Grupo A")
        self.curso, self.nivel, self.lugar = (
            ListaEscribible(sorted({getattr(g, campo) for g in otros}), revisa=TEXTO) for campo in ("nombre_curso", "nivel", "lugar"))
        self.curso.setEditText(muestra.nombre_curso if muestra else self._programa.nombre)
        self.nivel.setEditText(grupo.nivel if grupo else "" if self._programa.usa("niveles") else "Único")
        self.lugar.setEditText(grupo.lugar if grupo else usuales.lugar or (muestra.lugar if muestra else ""))
        self.dia = Lista([(d.capitalize(), n) for n, d in enumerate(calendario.DIAS)])
        self.dia.setCurrentIndex(grupo.dia_semana if grupo else 0)
        self.desde, self.hasta = Hora(grupo.hora_inicio if grupo else time(8)), Hora(grupo.hora_fin if grupo else time(10))
        self.inicio, self.fin = Fecha(puede_ser_futura=True), Fecha(puede_ser_futura=True)
        self.inicio.poner(muestra.inicio if muestra else date(self._anio, 1, 1))
        self.fin.poner(muestra.fin if muestra else date(self._anio, 12, 31))
        usual = grupo.cupo if grupo else usuales.cupo
        self.con_cupo, self.cupo = QCheckBox("Limitar a"), Numero(1, 500, usual or 30)
        self.con_cupo.setChecked(usual is not None)
        self.cupo.setEnabled(usual is not None)
        self.con_cupo.toggled.connect(self.cupo.setEnabled)
        formulario = _formulario(columna)
        formulario.addRow("Nombre del grupo", self.codigo)
        formulario.addRow("Curso", self.curso)
        if self._programa.usa("niveles"):
            formulario.addRow("Nivel", con_explicacion(self.nivel, DATOS["nivel"]))
        formulario.addRow("Día", self.dia)
        formulario.addRow("Horario", _juntos(self.desde, "a", self.hasta))
        if not self.lugar.currentText():  # el proyecto no tiene uno: hay que escribirlo
            formulario.addRow("Lugar", self.lugar)

    def _crear_otros_datos(self, columna) -> None:
        formulario = _formulario(columna)
        rapido = QPushButton("Elegir un período  ▾", autoDefault=False)
        rapido.setToolTip("Llena las dos fechas con un mes, bimestre, trimestre, cuatrimestre, semestre o el año completo")
        rapido.clicked.connect(lambda: abrir_bajo(rapido, menu_de_periodos(rapido, self._anio, lambda p: (self.inicio.poner(p.desde), self.fin.poner(p.hasta)))))
        formulario.addRow("Cuánto dura", _juntos(rapido, "o escriba las fechas"))
        formulario.addRow("Primer día del curso", self.inicio.con_ayuda())
        formulario.addRow("Último día del curso", self.fin.con_ayuda())
        if self.lugar.currentText():
            formulario.addRow("Lugar", self.lugar)
        if self._programa.usa("cupos"):
            formulario.addRow("Cupo máximo", con_explicacion(_juntos(self.con_cupo, self.cupo, "personas"), DATOS["cupo"]))

    def _crear_planilla(self, columna, otros) -> None:
        """Lo que va en el encabezado de la planilla además de lo anterior."""
        grupo, muestra = self._de, self._muestra
        zona = QWidget()
        columna.addWidget(zona)  # primero se coloca; mostrarla suelta la abriría como otra ventana
        zona.setVisible(self._programa.usa("planilla"))
        interior = QVBoxLayout(zona)
        interior.setContentsMargins(0, 8, 0, 0)
        interior.setSpacing(10)
        interior.addWidget(texto("Datos para el encabezado de la planilla", "seccion"))
        self.departamento = ListaEscribible(lugares.MUNICIPIOS)
        self.departamento.setEditText(muestra.departamento if muestra else "")
        self.municipio = ListaEscribible(lugares.municipios_de(self.departamento.currentText()))
        self.municipio.setEditText(muestra.municipio if muestra else "")
        self.departamento.currentTextChanged.connect(lambda d: self.municipio.poner_valores(lugares.municipios_de(d)))
        self.responsable = ListaEscribible(sorted({g.responsable for g in otros} | {self._programa.oficina} - {""}), revisa=NOMBRES)
        self.responsable.setEditText(muestra.responsable if muestra else self._programa.oficina)
        self.duracion = Lista([(nombre, clave) for clave, nombre in DURACIONES.items()])
        self.duracion.setCurrentIndex(self.duracion.findData(muestra.duracion if muestra else "curso"))
        self.semanas, self.dias, self.horas = (
            Numero(0, 2000, (grupo and getattr(grupo, campo)) or 0) for campo in ("semanas", "dias", "horas"))
        self._calculada = texto("", "ayuda")
        contados = grupo is None or (grupo.hombres is None and grupo.mujeres is None)
        self.contar = QCheckBox("Contar a las personas inscritas")
        self.contar.setChecked(contados)
        self.hombres, self.mujeres = Numero(0, 2000, (grupo and grupo.hombres) or 0), Numero(0, 2000, (grupo and grupo.mujeres) or 0)
        self._participantes = _juntos("Hombres", self.hombres, "Mujeres", self.mujeres)
        formulario = _formulario(interior)
        formulario.addRow("Departamento", self.departamento)
        formulario.addRow("Municipio", self.municipio)
        formulario.addRow("Responsable", self.responsable)
        formulario.addRow("Duración del curso", con_explicacion(self.duracion, DATOS["duracion"]))
        self._escrita = _juntos("Semanas", self.semanas, "Días", self.dias, "Horas", self.horas)
        formulario.addRow("", self._escrita)
        formulario.addRow("", self._calculada)
        formulario.addRow("Cantidad de participantes", con_explicacion(self.contar, DATOS["participantes"]))
        formulario.addRow("", self._participantes)
        for senal in (self.duracion.currentIndexChanged, self.dia.currentIndexChanged, self.contar.toggled,
                      self.desde.currentTextChanged, self.hasta.currentTextChanged,
                      self.inicio.textChanged, self.fin.textChanged):
            senal.connect(self._calcular)

    def _calcular(self, *_) -> None:
        """Muestra la duración que saldría con lo que está escrito."""
        self._participantes.setVisible(not self.contar.isChecked())
        como = self.duracion.currentData()
        self._escrita.setVisible(como == "escrita")
        if como != "curso":
            self._calculada.setText("Cada planilla llevará las sesiones y las horas de su mes." if como == "mes" else "")
        else:
            try:
                desde, hasta, inicio, fin = self._tiempos()
                clases = len(calendario.clases_entre(self.dia.currentData(), inicio, fin))
                horas = calendario.minutos_entre(desde, hasta) * clases / 60
                self._calculada.setText(f"Según el horario y las fechas: {clases} sesiones y {horas:g} horas.")
            except ValueError:
                self._calculada.setText("Se calculará al completar el horario y las fechas.")
        self._calculada.setVisible(bool(self._calculada.text()))

    def _tiempos(self) -> tuple[time, time, date, date]:
        """Horario y fechas del curso. Da ValueError si algo no se entiende o está al revés."""
        desde, hasta = self.desde.valor(), self.hasta.valor()
        if not desde or not hasta:
            raise ValueError("No se reconoce la hora. Escríbala, por ejemplo, como «8:00 am» o «1:30 pm».")
        if hasta <= desde:
            raise ValueError("La hora de salida debe ser posterior a la hora de entrada.")
        try:
            inicio, fin = self.inicio.valor(), self.fin.valor()
        except ValueError:
            inicio = fin = None
        if not inicio or not fin:
            raise ValueError("Escriba el primer y el último día del curso, por ejemplo 11/1/27.")
        if fin < inicio:
            raise ValueError("El último día del curso debe ser posterior al primero.")
        if not inicio.year <= self._anio <= fin.year:
            raise ValueError(f"El grupo se creó en {self._anio}, pero esas fechas no incluyen ese año. Un curso puede empezar en un "
                             "año y terminar en otro.")
        return desde, hasta, inicio, fin

    def guardar(self) -> None:
        textos = {"codigo": self.codigo.text(), "nombre_curso": self.curso.currentText(),
                  "nivel": self.nivel.currentText(), "lugar": self.lugar.currentText(),
                  "municipio": self.municipio.currentText(), "departamento": self.departamento.currentText(),
                  "responsable": self.responsable.currentText()}
        textos = {campo: " ".join(valor.split()) for campo, valor in textos.items()}
        faltan = [n for c, n in (("codigo", "el nombre del grupo"), ("nombre_curso", "el curso"), ("nivel", "el nivel"),
                                 ("lugar", "el lugar")) if not textos[c]]
        escrita, contar = self.duracion.currentData() == "escrita", self.contar.isChecked()
        controles = {"codigo": self.codigo, "nombre_curso": self.curso, "nivel": self.nivel, "lugar": self.lugar}
        try:
            if faltan:
                primero = controles[next(c for c in controles if not textos[c])]
                if self._mas_datos.isAncestorOf(primero):
                    self._mostrar_mas(True)
                llevar_a(primero, primero)
                raise ValueError(f"Falta escribir {calendario.unir_en_frase(faltan)}.")
            desde, hasta, inicio, fin = self._tiempos()
            self.guardado = grupos.guardar(self._base, self._grupo and self._grupo.id, self._anio, textos | {
                "dia_semana": self.dia.currentData(), "hora_inicio": f"{desde:%H:%M}", "hora_fin": f"{hasta:%H:%M}",
                "inicio": inicio.isoformat(), "fin": fin.isoformat(), "cupo": self.cupo.value() if self.con_cupo.isChecked() else None,
                "duracion": self.duracion.currentData(),
                **{c: getattr(self, c).value() or None if escrita else None for c in ("semanas", "dias", "horas")},
                **{c: None if contar else getattr(self, c).value() for c in ("hombres", "mujeres")}})
        except ValueError as error:
            if "día del curso" in str(error) or "esas fechas" in str(error):  # están entre «Más datos»
                self._mostrar_mas(True)
            self.error.setText(str(error))
            self.error.show()
            return
        self.accept()


def _formulario(columna) -> QFormLayout:
    formulario = QFormLayout()
    formulario.setVerticalSpacing(10)
    formulario.setHorizontalSpacing(16)
    columna.addLayout(formulario)
    return formulario


def _juntos(*piezas) -> QWidget:
    """Varios controles en un mismo renglón, con palabras entre ellos."""
    marco = QWidget()
    fila = QHBoxLayout(marco)
    fila.setContentsMargins(0, 0, 0, 0)
    fila.setSpacing(8)
    for pieza in piezas:
        if isinstance(pieza, str):
            pieza = texto(pieza)
            pieza.setWordWrap(False)
        fila.addWidget(pieza)
    fila.addStretch()
    return marco

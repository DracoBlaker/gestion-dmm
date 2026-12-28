"""Ventana para crear la planificación semanal, mensual o de otro período con lo que ya está planificado."""

from PySide6.QtWidgets import QCheckBox

from cmc.datos.preferencias import PREFERENCIAS
from cmc.documentos.planificacion import columnas_y_filas, titulo_de
from cmc.pantallas.controles import EnRenglones, Opciones, alto_de_tabla, llenar, poner_visible, tabla
from cmc.pantallas.elegir_fechas import SelectorDePeriodo
from cmc.pantallas.escritura import Campo
from cmc.pantallas.imprimir import secciones_en_pdf
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import DialogoCorto, abrir, avisar, texto
from cmc.reglas import periodos
from cmc.reglas.calendario import unir_en_frase
from cmc.tareas import planificar
from cmc.tareas.ortografia import NOMBRES

CASILLAS = {"feriados": "Feriados y días especiales", "sesiones": "Sesiones de los grupos", "realizadas": "Actividades que ya se realizaron",
            "dias_vacios": "Días sin nada, de lunes a viernes"}
WORD, PDF = "docx", "pdf"


class DialogoPlanificacion(DialogoCorto):
    def __init__(self, padre, base, programa_id: str | None):
        super().__init__(padre, "Planificación semanal o mensual", "Guardar y abrir…", 940)
        self._base, self._programa_id, self._lista = base, programa_id, []
        self.columna.addWidget(texto("Reúne lo que está planificado en esas fechas, con su lugar, su horario y sus recursos. Esos datos se escriben en cada actividad.", "ayuda"))
        self.periodo = SelectorDePeriodo((periodos.SEMANA, "mes", "bimestre", "trimestre", "cuatrimestre", "semestre", periodos.FECHAS), periodos.SEMANA)
        self.columna.addWidget(self.periodo)
        guardadas = PREFERENCIAS.leer("planificacion", {})
        self.casillas = {}
        fila = EnRenglones()
        for clave, nombre in CASILLAS.items():
            casilla = self.casillas[clave] = QCheckBox(nombre)
            casilla.setChecked(guardadas.get(clave, True))
            casilla.toggled.connect(self._mostrar)
            fila.addWidget(casilla)
        self.columna.addLayout(fila)
        self.campos = {}
        for clave, escrito in planificar.encabezado(base, programa_id).items():
            campo = self.campos[clave] = Campo(escrito, revisa=NOMBRES, placeholderText="Va en el encabezado. Si queda vacío, no aparece")
            self.formulario.addRow(planificar.DATOS[clave], campo)
        self.formato = Opciones([("Word, para editarlo", WORD), ("PDF", PDF)])
        self.formulario.addRow("Guardar en", self.formato)
        self.tabla = tabla(["Fecha", "Actividad", "Lugar", "Hora", "Recursos", "Necesita vehículo"], anchas=("Actividad",))
        self._sin_nada = texto("No hay nada en esas fechas. Planifique una actividad o elija otro período.", "ayuda")
        self.columna.addWidget(self.tabla)
        self.columna.addWidget(self._sin_nada)
        self.periodo.cambio.connect(self._mostrar)
        self._mostrar()

    def _mostrar(self, *_) -> None:
        que = planificar.Opciones(**{clave: casilla.isChecked() for clave, casilla in self.casillas.items()})
        self._lista = planificar.renglones(self._base, self.periodo.periodo, self._programa_id, que)
        poner_visible(self.casillas["dias_vacios"], self.periodo.tipo.currentData() == periodos.SEMANA)
        columnas, filas = columnas_y_filas(self._lista)
        completas = [(*f, *[""] * (6 - len(f))) for f in filas]
        llenar(self.tabla, completas)
        self.tabla.setColumnHidden(5, len(columnas) < 6)
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(filas), 3), 8)))
        poner_visible(self.tabla, bool(filas))
        poner_visible(self._sin_nada, not filas)

    def revisar(self) -> None:
        if not self.periodo.es_valido():
            raise ValueError("Revise las fechas del período.")
        if not self._lista:
            raise ValueError("No hay nada que poner en el documento en esas fechas.")
        PREFERENCIAS.guardar("planificacion", {clave: casilla.isChecked() for clave, casilla in self.casillas.items()})
        datos, p = {clave: " ".join(campo.text().split()) for clave, campo in self.campos.items()}, self.periodo.periodo
        planificar.recordar(self._base, self._programa_id, datos)
        nombre, como = f"{titulo_de(p)} {p.nombre}", self.formato.valor()
        destino = elegir_destino(self, nombre, como, "Word (*.docx)" if como == WORD else "PDF (*.pdf)")
        if not destino:
            raise ValueError("Elija dónde guardar el documento para terminar.")
        try:
            if como == WORD:
                planificar.crear_documento(destino, datos, p, self._lista)
            else:
                columnas, filas = columnas_y_filas(self._lista)
                detalle = ". ".join(filter(None, (unir_en_frase([datos[c] for c in ("institucion", "direccion", "oficina") if datos[c]]),
                                                  f"Persona encargada: {datos['encargado']}" if datos["encargado"] else "", p.nombre.capitalize())))
                if not secciones_en_pdf(destino, titulo_de(p), [(titulo_de(p), detalle, columnas, filas)], "horizontal"):
                    raise OSError
        except OSError:
            avisar(self, "Planificación", "No se pudo guardar el archivo.", "Si está abierto en otro programa, ciérrelo y repita la acción.")
            raise ValueError("No se guardó el documento.") from None
        abrir(destino)

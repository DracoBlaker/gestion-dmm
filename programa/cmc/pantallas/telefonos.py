"""Ventana para sacar los teléfonos de varias personas: a una tabla de Excel o a los contactos del teléfono."""

from datetime import datetime

from PySide6.QtWidgets import QCheckBox, QDialogButtonBox, QHBoxLayout, QPushButton, QVBoxLayout

from cmc.datos import programas
from cmc.pantallas.controles import Lista, ListaEscribible, Opciones, llenar, tabla
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import DialogoCorto, Interrogante, abrir, avisar, texto
from cmc.reglas.telefonos import GUATEMALA, REGIONES, iniciales
from cmc.tareas import telefonos

COMO_SE_HACE = (
    "Para agregar a varias personas a un grupo de WhatsApp:\n\n"
    "1.  Elija un comienzo para los nombres y exporte los «Contactos para el teléfono».\n"
    "2.  En una computadora abra contacts.google.com con la cuenta de Google del teléfono, elija «Importar» y ese archivo.\n"
    "3.  En WhatsApp, al agregar participantes, escriba ese comienzo: salen todos juntos y solo se marcan.\n\n"
    "También puede enviar el enlace de invitación del grupo: cada quien se une y no hay que guardar contactos.\n\n"
    "Los archivos llevan datos personales. Bórrelos cuando ya no los necesite.")


class DialogoTelefonos(DialogoCorto):
    """«personas» son pares: nombre de la opción e identificadores. «comienzo» es lo que mejor los distingue, por ejemplo el grupo."""

    def __init__(self, padre, base, personas: list, comienzo: str, formato: str = "tabla"):
        super().__init__(padre, "Exportar teléfonos", "Cerrar", 1160)
        self._base, self._titulo, self.cambiaron = base, comienzo or "personas", []
        lados = QHBoxLayout()
        lados.setSpacing(28)
        izquierda = QVBoxLayout()
        izquierda.setSpacing(6)

        def parte(titulo: str, *piezas) -> None:
            izquierda.addWidget(texto(titulo, "seccion"))
            for pieza in piezas:
                izquierda.addWidget(pieza)
            izquierda.addSpacing(8)

        self.quienes = Opciones([(f"{nombre} ({len(ids)})", ids) for nombre, ids in personas], en_lista=True)
        self._antes = Lista([("Una lista que ya se exportó…", None)])
        for una in telefonos.exportadas(base):
            self._antes.addItem(f"{una.prefijo}: {una.titulo}, {datetime.fromisoformat(una.momento):%d/%m/%Y} ({len(una.ids)})", una)
        self._antes.setSizeAdjustPolicy(Lista.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._antes.setHidden(self._antes.count() < 2)
        self.faltan = QCheckBox("Solo quienes todavía no están en el grupo de WhatsApp")
        parte("1. De quiénes", self.quienes, self._antes, self.faltan)
        self.de_quien = Opciones([("El de la persona", "persona"), ("El de su encargado u otro contacto", "encargado"),
                                  ("Según la edad: si es menor de 18 años, el de su encargado; si no, el suyo", "segun_edad")], en_lista=True)
        parte("2. Qué teléfono", self.de_quien)
        self.region = Lista([(f"{nombre} (+{codigo})", codigo) for codigo, (nombre, _) in REGIONES.items()])
        parte("3. Región de los números que no la traen", self.region)
        self.comienzo = ListaEscribible(self._propuestas(comienzo))
        self.comienzo.setCurrentIndex(0)
        parte("4. Cómo empieza el nombre de cada contacto", self.comienzo, texto(
            "Sirve para hallarlos juntos en el teléfono. La última propuesta es un código: si lo busca aquí otro día, dice de quiénes era.", "ayuda"))
        self.formato = Opciones([("Tabla de Excel, para verla, imprimirla o copiarla", "tabla"),
                                 ("Contactos para el teléfono, en un archivo CSV", "contactos")], en_lista=True)
        self.formato.poner(formato)
        parte("5. En qué archivo", self.formato)
        izquierda.addStretch()
        lados.addLayout(izquierda, 4)

        derecha = QVBoxLayout()
        arriba = QHBoxLayout()
        arriba.addWidget(texto("Vista previa", "seccion"), 1)
        arriba.addWidget(texto("Usarlos en WhatsApp", "ayuda"))
        arriba.itemAt(1).widget().setWordWrap(False)
        arriba.addWidget(Interrogante(COMO_SE_HACE))
        derecha.addLayout(arriba)
        self._cuantos = texto("", "ayuda")
        derecha.addWidget(self._cuantos)
        self.tabla = tabla(telefonos.COLUMNAS, anchas=("Persona",))
        self.tabla.setMinimumHeight(400)
        derecha.addWidget(self.tabla, 1)
        self._dicho = texto("", "recordatorio")
        derecha.addWidget(self._dicho)
        lados.addLayout(derecha, 6)
        self.columna.addLayout(lados)

        self.exportar, self.anotar = QPushButton("Exportar…", objectName="principal"), QPushButton("Anotar que ya están en el grupo de WhatsApp")
        botones = self.findChild(QDialogButtonBox)
        cerrar, cancelar = botones.buttons()
        cancelar.hide()  # aquí no hay nada que cancelar
        cerrar.setObjectName("")
        cerrar.style().unpolish(cerrar)  # quita el azul: lo principal aquí es exportar
        cerrar.style().polish(cerrar)
        cerrar.setDefault(False)
        cerrar.setAutoDefault(False)
        for boton, hacer in ((self.anotar, self._al_anotar), (self.exportar, self._al_exportar)):
            boton.setAutoDefault(False)
            boton.clicked.connect(hacer)
            botones.addButton(boton, QDialogButtonBox.ButtonRole.ActionRole)
        for senal in (self.quienes.cambio, self.de_quien.cambio, self.faltan.toggled, self.region.currentIndexChanged,
                      self._antes.currentIndexChanged, self.comienzo.editTextChanged):
            senal.connect(self._mostrar)
        self._mostrar()

    def _propuestas(self, comienzo: str) -> list[str]:
        """Del más propio de lo que se exporta al más general, y al final un código nuevo."""
        corto = iniciales(programas.leer(self._base).nombre) if self._base.programa_id else ""
        juntos = f"{corto} {comienzo}".strip()
        return [p for p in dict.fromkeys((juntos, comienzo, f"{corto} {datetime.now():%Y}".strip(), telefonos.codigo_libre(self._base))) if p]

    def revisar(self) -> None:
        """No hay nada que comprobar: el botón solo cierra."""

    def vacios(self) -> list:
        return []

    @property
    def _prefijo(self) -> str:
        return " ".join(self.comienzo.currentText().split())

    def _mostrar(self, *_) -> None:
        otra = self._antes.currentData()  # con una lista anterior elegida, es de esa gente
        self.quienes.setEnabled(otra is None)
        self.contactos = [c for c in telefonos.reunir(self._base, otra.ids if otra else self.quienes.valor(), self.de_quien.valor(),
                                                      self.region.currentData() or GUATEMALA)
                          if not (self.faltan.isChecked() and c.en_whatsapp)]
        llenar(self.tabla, telefonos.filas(self.contactos, self._prefijo))
        con = len({c.telefono for c in self.contactos if c.telefono})
        sin = sum(not c.telefono for c in self.contactos)
        self._cuantos.setText(f"Así saldrán en el archivo. Teléfonos distintos: {con}." + (f" Personas sin un teléfono completo: {sin}." if sin else ""))
        self.exportar.setEnabled(con > 0)
        self.anotar.setEnabled(any(not c.en_whatsapp for c in self.contactos))

    def _al_exportar(self) -> None:
        prefijo, en_tabla = self._prefijo, self.formato.valor() == "tabla"
        clase = ("xlsx", "Excel (*.xlsx)") if en_tabla else ("csv", "Contactos de Google (*.csv)")
        destino = elegir_destino(self, f"{'Teléfonos' if en_tabla else 'Contactos'} {prefijo or self._titulo}", *clase)
        if not destino:
            return
        try:
            cuantos = (telefonos.guardar_tabla(destino, self.contactos, prefijo, f"Teléfonos de {self._titulo}") if en_tabla
                       else telefonos.guardar_para_google(destino, self.contactos, prefijo))
        except OSError as error:
            avisar(self, "Exportar teléfonos", "No se pudo guardar el archivo. Si está abierto en Excel, ciérrelo y repita la acción.", str(error))
            return
        telefonos.recordar(self._base, prefijo, self._titulo, [c.persona_id for c in self.contactos])
        self._dicho.setText(f"✓  Se guardaron {cuantos} en «{destino.name}», en la carpeta «{destino.parent.name}».")
        if en_tabla:
            abrir(destino)

    def _al_anotar(self) -> None:
        self.cambiaron += telefonos.anotar_en_whatsapp(self._base, [c.persona_id for c in self.contactos])
        self._dicho.setText("✓  Se anotó en sus fichas que ya están en el grupo.")
        self._mostrar()


def ver_telefonos(padre, base, personas: list, comienzo: str = "", formato: str = "tabla") -> list[str]:
    """Muestra la ventana. Devuelve las personas en cuyas fichas se anotó algo."""
    ventana = DialogoTelefonos(padre, base, personas, comienzo, formato)
    ventana.exec()
    return ventana.cambiaron

"""Ventana con los teléfonos de varias personas: copiarlos, llevarlos a los contactos o anotar quién ya está en el grupo."""

from PySide6.QtWidgets import QApplication, QCheckBox, QDialogButtonBox, QPushButton

from cmc.pantallas.controles import EnRenglones, Opciones, alto_de_tabla, llenar, tabla
from cmc.pantallas.escritura import Campo
from cmc.pantallas.listas import elegir_destino
from cmc.pantallas.piezas import DialogoCorto, avisar, texto
from cmc.tareas import telefonos

COMO_SE_HACE = (
    "Para agregar a varias personas a un grupo de WhatsApp:\n"
    "1.  Escriba un comienzo para los nombres, por ejemplo «CMC L1», y use «Guardar contactos (CSV)».\n"
    "2.  En una computadora abra contacts.google.com con la cuenta de Google del teléfono, elija «Importar» y ese archivo.\n"
    "3.  En WhatsApp, al agregar participantes, escriba «CMC L1»: salen todos juntos y solo se marcan.\n"
    "También puede enviar el enlace de invitación del grupo o mostrar su código QR: cada quien se une y no hay que guardar contactos.\n"
    "El archivo lleva datos personales. Bórrelo cuando termine de importarlo.")


class DialogoTelefonos(DialogoCorto):
    """«personas» son pares: nombre de la opción e identificadores."""

    def __init__(self, padre, base, personas: list, comienzo: str):
        super().__init__(padre, "Teléfonos", "Cerrar", 700)
        self._base, self.cambiaron = base, []
        self.quienes = Opciones([(f"{nombre} ({len(ids)})", ids) for nombre, ids in personas])
        self.de_quien = Opciones([("Según la edad", "segun_edad"), ("De la persona", "persona"), ("Del encargado u otro contacto", "encargado")])
        self.faltan = QCheckBox("Solo quienes todavía no están en el grupo de WhatsApp")
        self.tabla = tabla(["Persona", "Contesta", "Teléfono", "Grupo de WhatsApp"], anchas=("Persona", "Contesta"))
        self._cuantos = texto("", "ayuda")
        self.comienzo = Campo(comienzo)
        self.comienzo.setMaximumWidth(260)
        if len(personas) > 1:
            self.columna.addWidget(self.quienes)
        for pieza in (self.de_quien, texto("«Según la edad» usa el del encargado si la persona es menor de edad.", "ayuda"), self.faltan, self.tabla, self._cuantos):
            self.columna.addWidget(pieza)
        self.copiar, self.copiar_con_nombre = QPushButton("Copiar teléfonos"), QPushButton("Copiar con nombre")
        self.guardar, self.anotar = QPushButton("Guardar contactos (CSV)…"), QPushButton("Anotar que ya están en el grupo")
        self.copiar_con_nombre.setToolTip("Se pega en Excel en dos columnas")
        fila = EnRenglones()
        for boton, hacer in ((self.copiar, lambda: self._al_copiar(False)), (self.copiar_con_nombre, lambda: self._al_copiar(True)),
                             (self.guardar, self._al_guardar), (self.anotar, self._al_anotar)):
            boton.setAutoDefault(False)
            boton.clicked.connect(lambda _=False, h=hacer: h())
            fila.addWidget(boton)
        self.columna.addLayout(fila)
        self._dicho = texto("", "recordatorio")
        self.columna.addWidget(self._dicho)
        self.formulario.addRow("Comienzo de los nombres", self.comienzo)
        self.formulario.addRow(texto(COMO_SE_HACE, "ayuda"))
        self.findChild(QDialogButtonBox).buttons()[1].hide()  # aquí no hay nada que cancelar
        for senal in (self.quienes.cambio, self.de_quien.cambio, self.faltan.toggled):
            senal.connect(self._mostrar)
        self._mostrar()

    def revisar(self) -> None:
        """No hay nada que comprobar: el botón solo cierra."""

    def vacios(self) -> list:
        return []

    def _mostrar(self, *_) -> None:
        self.contactos = [c for c in telefonos.reunir(self._base, self.quienes.valor(), self.de_quien.valor())
                          if not (self.faltan.isChecked() and c.en_whatsapp)]
        llenar(self.tabla, ((c.persona, c.nombre, c.telefono or "Sin teléfono completo", "Ya está" if c.en_whatsapp else "No está")
                            for c in self.contactos))
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self.contactos), 1), 7)))
        con = len({c.telefono for c in self.contactos if c.telefono})
        sin = sum(not c.telefono for c in self.contactos)
        self._cuantos.setText(f"Teléfonos distintos: {con}." + (f" Personas sin un teléfono completo: {sin}." if sin else ""))
        for boton in (self.copiar, self.copiar_con_nombre, self.guardar):
            boton.setEnabled(con > 0)
        self.anotar.setEnabled(any(not c.en_whatsapp for c in self.contactos))
        if self.isVisible():
            self.ajustar_alto()

    def _al_copiar(self, con_nombre: bool) -> None:
        copiado = telefonos.para_copiar(self.contactos, con_nombre)
        QApplication.clipboard().setText(copiado)
        self._dicho.setText(f"✓  Se copiaron {len(copiado.splitlines())}. Péguelos con Ctrl+V.")

    def _al_guardar(self) -> None:
        comienzo = self.comienzo.text().strip()
        destino = elegir_destino(self, f"Contactos {comienzo}".strip(), "csv", "Contactos de Google (*.csv)")
        if not destino:
            return
        try:
            cuantos = telefonos.guardar_para_google(destino, self.contactos, comienzo)
        except OSError as error:
            avisar(self, "Guardar contactos", "No se pudo guardar el archivo.", str(error))
            return
        self._dicho.setText(f"✓  Se guardaron {cuantos} contactos en «{destino.name}».")

    def _al_anotar(self) -> None:
        self.cambiaron += telefonos.anotar_en_whatsapp(self._base, [c.persona_id for c in self.contactos])
        self._dicho.setText("✓  Se anotó en sus fichas que ya están en el grupo.")
        self._mostrar()


def ver_telefonos(padre, base, personas: list, comienzo: str = "") -> list[str]:
    """Muestra la ventana. Devuelve las personas en cuyas fichas se anotó algo."""
    ventana = DialogoTelefonos(padre, base, personas, comienzo)
    ventana.exec()
    return ventana.cambiaron

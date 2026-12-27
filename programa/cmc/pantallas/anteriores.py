"""Ventana para corregir un registro de un año anterior."""

from cmc.pantallas.controles import ListaEscribible, Opciones, poner_en_control
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import DialogoCorto, texto
from cmc.tareas import anteriores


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

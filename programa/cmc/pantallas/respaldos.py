"""Respaldar en una memoria USB y restaurar un respaldo."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout,
)

from cmc import rutas
from cmc.pantallas.ayudas import DATOS
from cmc.pantallas.comparar import legible
from cmc.pantallas.controles import alto_de_tabla, con_menu, llenar, tabla
from cmc.pantallas.piezas import Pagina, abrir, avisar, desplegar, recordatorio, tarjeta, texto
from cmc.datos.personas import CAMPOS
from cmc.tareas import cifrado, comparar, respaldo

CLAVE_MINIMA = 8


class PaginaRespaldos(Pagina):
    reiniciar = Signal()  # la ventana cierra la base y vuelve a abrir con los datos restaurados

    def __init__(self, base):
        super().__init__("Respaldos", "Copias de todos los datos, las fotos y los documentos del sistema.", base, "respaldos")
        self._base = base
        self.boton_de_crear("Crear respaldo  ▾", lambda boton: desplegar(boton, [
            ("En este equipo", self._al_respaldar_aqui), ("En una memoria USB…", self._al_respaldar)]))

        marco, interior = tarjeta()
        interior.addWidget(texto("Respaldo fuera de este equipo", "seccion"))
        interior.addWidget(texto(
            "Se guarda en un solo archivo, en una memoria USB o un disco externo. Protege los datos si el equipo se daña o "
            "se pierde. La contraseña es opcional."))
        self._ultimo = texto("", "ayuda")
        interior.addWidget(self._ultimo)
        fila = QHBoxLayout()
        crear = QPushButton("Respaldar en una memoria USB…")
        crear.clicked.connect(self._al_respaldar)
        fila.addWidget(crear)
        fila.addStretch()
        interior.addLayout(fila)
        self.cuerpo.addWidget(marco)

        marco, interior = tarjeta()
        interior.addWidget(texto("Respaldos en este equipo", "seccion"))
        interior.addWidget(texto(
            "Se hacen automáticamente al cerrar el sistema y cuando usted lo pide. Cada uno es un archivo nuevo. Se conservan todos los "
            "de los últimos 30 días y, de los anteriores, uno por semana y uno por mes."))
        self.tabla = tabla(["Fecha", "Tamaño de la base"])
        interior.addWidget(self.tabla)
        interior.addWidget(recordatorio(self.tabla, "«Restaurar el seleccionado»"))
        con_menu(self.tabla, lambda _: [("Restaurar este respaldo…", self._al_restaurar_elegido)])
        fila = QHBoxLayout()
        ahora = QPushButton("Respaldar ahora")
        self._restaurar = QPushButton("Restaurar el seleccionado…")
        archivo = QPushButton("Restaurar desde un archivo…")
        ahora.clicked.connect(self._al_respaldar_aqui)
        self._restaurar.clicked.connect(self._al_restaurar_elegido)
        archivo.clicked.connect(self._al_restaurar_archivo)
        for boton in (ahora, self._restaurar, archivo):
            fila.addWidget(boton)
        fila.addStretch()
        interior.addLayout(fila)
        self.cuerpo.addWidget(marco)

        marco, interior = tarjeta()
        interior.addWidget(texto("Historial de respaldos", "seccion"))
        interior.addWidget(texto("Todos los que se han hecho, también los guardados fuera de este equipo.", "ayuda"))
        self.historial = tabla(["Fecha", "Clase", "Archivo", "Tamaño", "Estado"], anchas=("Archivo", "Estado"))
        interior.addWidget(self.historial)
        con_menu(self.historial, self._opciones_del_historial)
        self.cuerpo.addWidget(marco)
        self.al_mostrar()

    def al_mostrar(self) -> None:
        dias = respaldo.dias_sin_respaldo_externo(self._base, datetime.now())
        self._ultimo.setText("Todavía no se ha guardado ninguno." if dias is None
                             else "El último se hizo hoy." if dias == 0 else f"El último se hizo hace {dias} {'día' if dias == 1 else 'días'}.")
        self._archivos = respaldo.automaticos()
        llenar(self.tabla, (
            (f"{datetime.strptime(a.stem, '%Y-%m-%d %H.%M.%S'):%d/%m/%Y %H:%M}", f"{a.stat().st_size / 1024:,.0f} KB")
            for a in self._archivos))
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self._archivos), 1), 8)))
        if self._archivos:
            self.tabla.selectRow(0)
        self._restaurar.setEnabled(bool(self._archivos))

        self._anotados = respaldo.historial()
        llenar(self.historial, (
            (f"{a.fecha:%d/%m/%Y %H:%M}", a.clase, str(a.archivo) if a.es_externo else a.archivo.name, f"{a.tamano / 1024:,.0f} KB",
             "Disponible" if a.esta else "No se encuentra: conecte la memoria o el disco" if a.es_externo
             else "Se quitó por su antigüedad") for a in self._anotados))
        self.historial.setFixedHeight(alto_de_tabla(self.historial, min(max(len(self._anotados), 1), 10)))

    def _opciones_del_historial(self, fila: int) -> list:
        uno = self._anotados[fila]
        return [("Restaurar este respaldo…", (lambda: self.restaurar(uno.archivo)) if uno.esta else None),
                ("Mostrar en su carpeta", (lambda: abrir(uno.archivo.parent)) if uno.archivo.parent.is_dir() else None)]

    # --- Respaldar ---

    def _al_respaldar(self) -> None:
        ventana = DialogoClave(self)
        if not ventana.exec():
            return
        carpeta = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        nombre = respaldo.nombre_externo(datetime.now())
        destino, _ = QFileDialog.getSaveFileName(
            self, "Dónde guardar el respaldo", str(Path(carpeta) / nombre), f"Respaldo (*{respaldo.EXTENSION})")
        if destino:
            self.respaldar_en(Path(destino), ventana.clave)

    def respaldar_en(self, destino: Path, clave: str) -> None:
        if self._intentar(lambda: respaldo.respaldar_externo(self._base, destino, clave)):
            self.al_mostrar()
            self.hecho(f"Se guardó el respaldo «{destino.name}» y se comprobó que está completo")

    def _al_respaldar_aqui(self) -> None:
        if self._intentar(lambda: respaldo.respaldar_automatico(self._base, a_mano=True)):
            self.hecho("Se hizo un respaldo en este equipo")
        self.al_mostrar()

    # --- Restaurar ---

    def _al_restaurar_elegido(self) -> None:
        self.restaurar(self._archivos[self.tabla.currentRow()])

    def _al_restaurar_archivo(self) -> None:
        elegido, _ = QFileDialog.getOpenFileName(self, "Seleccionar el respaldo", "", f"Respaldo (*{respaldo.EXTENSION})")
        if elegido:
            self.restaurar(Path(elegido))

    def restaurar(self, archivo: Path) -> None:
        clave = ""
        try:
            if cifrado.esta_cifrado(archivo):
                clave = self._pedir_clave()
                if not clave:
                    return
        except OSError as error:
            avisar(self, "Respaldos", "No se pudo abrir el archivo del respaldo.", str(error))
            return
        contenido = self._intentar(lambda: respaldo.preparar_restauracion(archivo, clave))
        if not contenido:
            return
        diferencias = self._intentar(lambda: comparar.comparar(
            self._base, rutas.carpeta_de_datos(), respaldo.carpeta_preparada()))
        if diferencias and self.confirmar_restauracion(contenido, diferencias):
            self.reiniciar.emit()
        else:
            respaldo.descartar_restauracion()

    def confirmar_restauracion(self, contenido, diferencias) -> bool:
        return bool(DialogoRestaurar(self, contenido, respaldo.totales(self._base), diferencias).exec())

    def _pedir_clave(self) -> str:
        ventana = QDialog(self)
        ventana.setWindowTitle("Contraseña del respaldo")
        ventana.setMinimumWidth(400)
        columna = QVBoxLayout(ventana)
        columna.addWidget(texto("Este respaldo tiene contraseña. Escríbala para abrirlo."))
        campo = QLineEdit()
        campo.setEchoMode(QLineEdit.EchoMode.Password)
        columna.addWidget(campo)
        botones = QDialogButtonBox()
        botones.addButton("Abrir respaldo", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(ventana.accept)
        botones.rejected.connect(ventana.reject)
        columna.addWidget(botones)
        return campo.text() if ventana.exec() else ""

    def _intentar(self, accion):
        """Hace algo que tarda, con el reloj de espera, y explica si falla."""
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            return accion() or True
        except (respaldo.ErrorDeRespaldo, OSError) as error:
            QApplication.restoreOverrideCursor()
            QApplication.setOverrideCursor(Qt.CursorShape.ArrowCursor)
            avisar(self, "Respaldos", "No se pudo completar la operación.", str(error))
            return None
        finally:
            QApplication.restoreOverrideCursor()


class DialogoRestaurar(QDialog):
    """Dice qué cambiaría al restaurar, aunque la cantidad de registros sea la misma."""

    def __init__(self, padre, contenido, actuales: dict[str, int], diferencias: comparar.Comparacion):
        super().__init__(padre)
        self.setWindowTitle("Restaurar un respaldo")
        self.resize(820, 620)
        columna = QVBoxLayout(self)
        columna.setSpacing(12)
        columna.addWidget(texto(f"Respaldo del {contenido.fecha:%d/%m/%Y a las %H:%M}", "seccion"))
        columna.addWidget(texto(resumir(contenido.totales, actuales, diferencias), "aviso"))
        cuentas = tabla(["", "En el respaldo", "Ahora"])
        llenar(cuentas, ((n.capitalize(), str(contenido.totales.get(n, 0)), str(actuales[n])) for n in actuales))
        cuentas.setFixedHeight(alto_de_tabla(cuentas, len(actuales)))
        cuentas.setSelectionMode(cuentas.SelectionMode.NoSelection)
        cuentas.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        columna.addWidget(cuentas)
        if diferencias.personas:
            columna.addWidget(texto("Personas cuyos datos son distintos", "seccion"))
            detalle = tabla(["Persona", "Dato", "En el respaldo", "Ahora"], anchas=("Persona", "En el respaldo", "Ahora"))
            campos = {nombre: campo for campo, nombre in CAMPOS.items()}
            llenar(detalle, ((d.quien, d.dato, *(_valor(campos.get(d.dato, ""), v) for v in (d.en_respaldo, d.ahora)))
                             for d in diferencias.personas[:300]))
            columna.addWidget(detalle, 1)
        else:
            columna.addStretch()
        if not diferencias.iguales:
            columna.addWidget(texto("Los datos actuales no se borran. Se guardan en otra carpeta por si necesita recuperarlos.", "ayuda"))
        botones = QHBoxLayout()
        cancelar = QPushButton("Cerrar" if diferencias.iguales else "Cancelar")
        cancelar.clicked.connect(self.reject)
        if not diferencias.iguales:
            usar = QPushButton("Restaurar este respaldo", objectName="principal", autoDefault=False)
            usar.clicked.connect(self.accept)
            botones.addWidget(usar)
        botones.addWidget(cancelar)
        botones.addStretch()
        cancelar.setDefault(True)
        columna.addLayout(botones)


def _valor(campo: str, valor: str) -> str:
    return valor if valor == "Sin dato" else legible(campo, valor)


def resumir(en_respaldo: dict[str, int], actuales: dict[str, int], d: comparar.Comparacion) -> str:
    """Una o dos frases con lo que cambiaría."""
    if d.iguales:
        return "El respaldo tiene los mismos datos que el sistema. No es necesario restaurarlo."
    partes = []
    if d.personas_distintas:
        partes.append("1 persona con datos distintos" if d.personas_distintas == 1
                      else f"{d.personas_distintas} personas con datos distintos")
    partes += [f"{nombre.lower()}: {n} con diferencias" for nombre, n in d.otras.items()]
    if d.archivos:
        partes.append(f"{d.archivos} fotos o documentos distintos")
    propios = [n for n in actuales if n != "cambios en el historial"]
    mismas = all(en_respaldo.get(n) == actuales[n] for n in propios)
    inicio = "La cantidad de registros es la misma, pero algunos datos son distintos. " if mismas else ""
    return f"{inicio}Al restaurar cambiará lo siguiente: {'; '.join(partes)}."


class DialogoClave(QDialog):
    """Contraseña opcional. Se pide dos veces: un error al escribirla dejaría el respaldo inservible."""

    def __init__(self, padre):
        super().__init__(padre)
        self.setWindowTitle("Contraseña del respaldo")
        self.clave = ""
        columna = QVBoxLayout(self)
        self.setMinimumWidth(500)
        columna.addWidget(texto("La contraseña es opcional. Para guardar sin contraseña, deje los dos campos vacíos y elija «Continuar»."))
        columna.addWidget(texto(DATOS["contrasena"], "ayuda"))
        formulario = QFormLayout()
        self.una, self.otra = QLineEdit(), QLineEdit()
        for nombre, campo in (("Contraseña", self.una), ("Repita la contraseña", self.otra)):
            campo.setEchoMode(QLineEdit.EchoMode.Password)
            formulario.addRow(nombre, campo)
        columna.addLayout(formulario)
        self.falla = texto("", "error")
        columna.addWidget(self.falla)
        botones = QDialogButtonBox()
        botones.addButton("Continuar", QDialogButtonBox.ButtonRole.AcceptRole).setObjectName("principal")
        botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        botones.accepted.connect(self.revisar)
        botones.rejected.connect(self.reject)
        columna.addWidget(botones)

    def revisar(self) -> None:
        if 0 < len(self.una.text()) < CLAVE_MINIMA:
            self.falla.setText(f"La contraseña debe tener al menos {CLAVE_MINIMA} caracteres.")
        elif self.una.text() != self.otra.text():
            self.falla.setText("Las dos contraseñas no son iguales. Escríbalas de nuevo.")
        else:
            self.clave = self.una.text()
            self.accept()

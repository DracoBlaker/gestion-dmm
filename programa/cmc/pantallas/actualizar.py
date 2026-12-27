"""La parte de Ajustes que muestra la versión y busca otra más nueva, solo cuando se le pide."""

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from cmc import NOMBRE, VERSION
from cmc.pantallas import novedades
from cmc.pantallas.controles import poner_visible
from cmc.pantallas.piezas import DialogoCorto, confirmar, tarjeta, texto
from cmc.tareas import actualizar

PAGINA = "https://github.com/settings/personal-access-tokens/new"
COMO_SE_HACE = (
    "Se hace una sola vez en cada equipo, con la cuenta de GitHub dueña del repositorio:\n"
    "1.  Abra la página con el enlace de abajo.\n"
    "2.  Póngale un nombre, por ejemplo «Gestión DMM», y elija cuándo vence.\n"
    "3.  En «Repository access» elija «Only select repositories» y marque solo «gestion-dmm».\n"
    "4.  En «Permissions» agregue «Contents» y déjelo en «Read-only».\n"
    "5.  Presione «Generate token», cópielo y péguelo aquí.\n"
    "Ese permiso solo deja leer el programa. Queda cifrado en este equipo y no va en los respaldos.")


class _Tarea(QThread):
    """Lo que espera por internet va aparte, para que la ventana no se congele."""

    listo = Signal(object)
    fallo = Signal(object)
    avance = Signal(int)

    def __init__(self, padre, hacer):
        super().__init__(padre)
        self._hacer = hacer

    def run(self) -> None:
        try:
            self.listo.emit(self._hacer(self.avance.emit))
        except actualizar.NoSePudo as error:
            self.fallo.emit(error)


class Version(QWidget):
    instalar = Signal(object)   # el instalador ya comprobado: la ventana principal se cierra y lo abre

    def __init__(self):
        super().__init__()
        self._permiso, self._en_uso, self._tarea = actualizar.leer_permiso(), "", None
        columna = QVBoxLayout(self)
        columna.setContentsMargins(0, 0, 0, 0)
        marco, interior = tarjeta()
        columna.addWidget(marco)
        interior.addWidget(texto("Versión", "seccion"))
        interior.addWidget(texto(f"Este equipo tiene {NOMBRE} {VERSION}. El sistema no busca otras por su cuenta: solo cuando se le pide aquí."))
        fila = QHBoxLayout()
        self.buscar, ver = QPushButton("Buscar actualizaciones"), QPushButton("Ver las novedades")
        self._olvidar = QPushButton("Cambiar el permiso de GitHub…", objectName="enlace")
        self.buscar.clicked.connect(self._al_buscar)
        ver.clicked.connect(lambda: novedades.mostrar(self))
        self._olvidar.clicked.connect(self._pedir_permiso)
        for pieza in (self.buscar, ver, self._olvidar):
            fila.addWidget(pieza)
        fila.addStretch()
        interior.addLayout(fila)
        self.dicho = texto("", "recordatorio")
        interior.addWidget(self.dicho)
        self.dicho.hide()
        self._segun_permiso()

    def _segun_permiso(self) -> None:
        poner_visible(self._olvidar, bool(self._permiso))

    def _decir(self, que: str) -> None:
        self.dicho.setText(que)
        poner_visible(self.dicho, bool(que))

    def _pedir_permiso(self) -> bool:
        ventana = DialogoPermiso(self)
        if ventana.exec():
            self._permiso = ventana.permiso
            self._segun_permiso()
            return True
        return False

    def _al_buscar(self) -> None:
        self._decir("Buscando…")
        self._empezar(lambda _: self._sin_permiso_o_con_el(), self._al_hallar)

    def _sin_permiso_o_con_el(self):
        """Primero como si el repositorio fuera público: así no hace falta ningún permiso."""
        try:
            self._en_uso = ""
            return actualizar.buscar()
        except actualizar.PermisoNoValido:
            if not self._permiso:
                raise
        self._en_uso = self._permiso
        return actualizar.buscar(self._permiso)

    def _empezar(self, hacer, al_terminar) -> None:
        self.buscar.setEnabled(False)
        self._tarea = _Tarea(self, hacer)
        self._tarea.listo.connect(al_terminar)
        self._tarea.fallo.connect(self._al_fallar)
        self._tarea.avance.connect(lambda megas: self._decir(f"Descargando… {megas} MB"))
        self._tarea.finished.connect(lambda: self.buscar.setEnabled(True))
        self._tarea.start()

    def _al_fallar(self, error) -> None:
        self._decir(str(error))
        # Es privado y este equipo todavía no tiene permiso: se pide y se busca otra vez.
        if isinstance(error, actualizar.PermisoNoValido) and not self._permiso and self._pedir_permiso():
            self._tarea.wait()
            self._al_buscar()

    def _al_hallar(self, nueva) -> None:
        if nueva is None:
            self._decir("Este equipo ya tiene la versión más reciente.")
            return
        self._decir(f"Está disponible la versión {nueva.version}.")
        if confirmar(self, "Hay una versión nueva", f"Está disponible {NOMBRE} {nueva.version}.", "Descargar e instalar",
                     "\n".join(f"•  {n}" for n in nueva.novedades) + "\n\nEl sistema se cerrará para instalarla. Los datos se conservan.", otra="Ahora no"):
            self._empezar(lambda avance: actualizar.descargar(nueva, self._en_uso, avance), self._al_descargar)

    def _al_descargar(self, archivo) -> None:
        self._decir("La versión nueva está lista para instalarse.")
        self.instalar.emit(archivo)


class DialogoPermiso(DialogoCorto):
    def __init__(self, padre):
        super().__init__(padre, "Permiso de GitHub", "Guardar y buscar", 620)
        self.permiso = ""
        self.columna.addWidget(texto("El programa está en un repositorio privado, y este equipo necesita un permiso para leerlo."))
        self.columna.addWidget(texto(COMO_SE_HACE, "ayuda"))
        abrir = QPushButton("Abrir la página de GitHub", objectName="enlace")
        abrir.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PAGINA)))
        self.columna.addWidget(abrir, alignment=Qt.AlignmentFlag.AlignLeft)
        self.campo = QLineEdit(placeholderText="github_pat_…")
        self.campo.setEchoMode(QLineEdit.EchoMode.Password)
        self.formulario.addRow("Permiso", self.campo)
        self.campo.setFocus()

    def revisar(self) -> None:
        self.permiso = "".join(self.campo.text().split())
        if not self.permiso.isascii() or len(self.permiso) < 20:
            raise ValueError("Pegue el permiso completo. Comienza con «github_pat_».")
        try:
            actualizar.guardar_permiso(self.permiso)
        except OSError:
            pass  # sirve para esta vez; la próxima se pide de nuevo

"""Agregar fotos y documentos: con el botón, arrastrándolos hasta la tarjeta o pegándolos con Ctrl+V."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtGui import QDrag, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFrame, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)

from cmc.datos import archivos
from cmc.documentos.imagenes import ver
from cmc.pantallas.controles import despues
from cmc.pantallas.desplazar import ceder_rueda
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.piezas import avisar

HOJAS = "Imágenes y PDF (*.jpg *.jpeg *.png *.bmp *.heic *.pdf)"
FOTOS = "Imágenes (*.jpg *.jpeg *.png *.bmp *.heic)"
HEIC = ("Las fotos HEIC son de iPhone. Ábralas en Windows, guárdelas como JPG y agréguelas de nuevo. Para que el "
        "teléfono las tome en JPG: Ajustes, Cámara, Formatos, «Más compatible».")
_DE_LA_TIRA = "application/x-fotos-de-la-tira"  # marca lo que se arrastra dentro de la misma tira
_pegadas = TemporaryDirectory(ignore_cleanup_errors=True)  # imágenes sin archivo, mientras se copian al sistema


def trae_archivos(datos: QMimeData) -> bool:
    return datos.hasImage() or any(u.isLocalFile() for u in datos.urls())


def archivos_en(datos: QMimeData) -> list[Path]:
    """Los archivos que se soltaron o copiaron. Una imagen suelta, como un recorte de pantalla, se guarda primero."""
    rutas = [Path(u.toLocalFile()) for u in datos.urls() if u.isLocalFile()]
    if rutas or not datos.hasImage():
        return [r for r in rutas if r.is_file()]
    ruta = Path(_pegadas.name) / f"Imagen pegada {datetime.now():%Y-%m-%d %H.%M.%S.%f}.png"
    return [ruta] if QImage(datos.imageData()).save(str(ruta)) else []


def explicar_fallas(padre, nombres: list[str]) -> None:
    detalle = "\n".join(nombres)
    if any(n.lower().endswith((".heic", ".heif")) for n in nombres):
        detalle += "\n\n" + HEIC
    avisar(padre, "Archivos", "Estos archivos no se pudieron leer y no se agregaron:", detalle)


class Zona(QLabel):
    """El recuadro donde se sueltan los archivos. También es un botón: con doble clic se buscan en las carpetas."""

    buscar = Signal()

    def __init__(self, que: str):
        super().__init__(f"Haga doble clic aquí para buscar {que}, o arrastre los archivos desde su carpeta.\n"
                         "También puede copiarlos (Ctrl+C), hacer un clic aquí y pegarlos (Ctrl+V).", objectName="zona")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseDoubleClickEvent(self, evento) -> None:
        if evento.button() == Qt.MouseButton.LeftButton:
            despues(lambda: self.buscar.emit())


class TarjetaDeArchivos(QFrame):
    """Una tarjeta que recibe archivos en cualquier parte. «soltadas» da sus rutas."""

    soltadas = Signal(list)

    def __init__(self, que: str):
        """«que» completa la frase «Haga doble clic aquí para buscar…», por ejemplo «las fotos»."""
        super().__init__(objectName="tarjeta")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # para que Ctrl+V sea de la tarjeta que se tocó
        self.interior = QVBoxLayout(self)
        self.interior.setContentsMargins(20, 18, 20, 18)
        self.interior.setSpacing(12)
        self.zona = Zona(que)
        self.boton_pegar = QPushButton("Pegar")
        self.boton_pegar.setToolTip("Agrega los archivos o la imagen que copió con Ctrl+C")
        self.boton_pegar.clicked.connect(self.pegar)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Paste), self, self.pegar,
                  context=Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def pegar(self) -> None:
        rutas = archivos_en(QApplication.clipboard().mimeData())
        if rutas:
            self.soltadas.emit(rutas)
        else:
            avisar(self, "Pegar", "No hay ningún archivo copiado.",
                   "En su carpeta, seleccione los archivos y presione Ctrl+C. Después vuelva aquí y use «Pegar».")

    def _encima(self, si: bool) -> None:
        self.zona.setProperty("encima", si)
        self.zona.style().unpolish(self.zona)
        self.zona.style().polish(self.zona)

    def dragEnterEvent(self, evento) -> None:
        if trae_archivos(evento.mimeData()):
            evento.setDropAction(Qt.DropAction.CopyAction)  # nunca se mueven: el original queda en su lugar
            evento.accept()
            self._encima(True)

    def dragMoveEvent(self, evento) -> None:
        if trae_archivos(evento.mimeData()):
            evento.setDropAction(Qt.DropAction.CopyAction)
            evento.accept()

    def dragLeaveEvent(self, _evento) -> None:
        self._encima(False)

    def dropEvent(self, evento) -> None:
        self._encima(False)
        rutas = archivos_en(evento.mimeData())
        evento.setDropAction(Qt.DropAction.CopyAction)
        evento.accept()
        if rutas:
            despues(lambda: self.soltadas.emit(rutas))  # la carpeta de origen no espera a que se copien


class Tira(QListWidget):
    """Fotos en miniatura. Se cambian de orden arrastrándolas; los archivos los recibe la tarjeta."""

    ordenadas = Signal(list)  # identificadores en su nuevo orden
    LADO = 150

    def __init__(self):
        super().__init__()
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setIconSize(QSize(self.LADO, self.LADO * 3 // 4))
        self.setGridSize(QSize(self.LADO + 14, self.LADO * 3 // 4 + 34))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setWordWrap(True)
        self.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self._miniaturas: dict[str, QIcon] = {}
        self._entre: int | None = None  # antes de cuál foto quedaría la que se arrastra
        ceder_rueda(self)

    def poner(self, fotos: list) -> None:
        """«fotos» son pares: identificador e imagen guardada."""
        self.clear()
        for posicion, (clave, imagen) in enumerate(fotos, 1):
            if imagen.huella not in self._miniaturas:
                self._miniaturas[imagen.huella] = QIcon(QPixmap.fromImage(ver(archivos.ubicacion(imagen), self.LADO * 2)))
            elemento = QListWidgetItem(self._miniaturas[imagen.huella], f"{posicion}. {imagen.nombre}")
            elemento.setData(Qt.ItemDataRole.UserRole, clave)
            elemento.setToolTip(f"{imagen.nombre}\nArrástrela para cambiar el orden")
            self.addItem(elemento)
        por_fila = max(1, (self.width() or 700) // self.gridSize().width())
        self.setFixedHeight(min(2, -(-len(fotos) // por_fila)) * self.gridSize().height() + 12)

    @property
    def claves(self) -> list:
        return [self.item(n).data(Qt.ItemDataRole.UserRole) for n in range(self.count())]

    @property
    def elegidas(self) -> list:
        return [e.data(Qt.ItemDataRole.UserRole) for e in self.selectedItems()]

    # --- Cambiar el orden con el ratón ---

    def startDrag(self, _acciones) -> None:
        datos = QMimeData()
        datos.setData(_DE_LA_TIRA, b"1")
        arrastre = QDrag(self)
        arrastre.setMimeData(datos)
        if self.selectedItems():
            arrastre.setPixmap(self.selectedItems()[0].icon().pixmap(self.LADO // 2, self.LADO // 2))
        arrastre.exec(Qt.DropAction.CopyAction)
        self._marcar_lugar(None)

    def _es_suya(self, evento) -> bool:
        return evento.source() is self and evento.mimeData().hasFormat(_DE_LA_TIRA)

    def dragEnterEvent(self, evento) -> None:
        evento.acceptProposedAction() if self._es_suya(evento) else evento.ignore()  # la tarjeta recibe los archivos

    def dragMoveEvent(self, evento) -> None:
        if not self._es_suya(evento):
            evento.ignore()
            return
        self._marcar_lugar(self.lugar_en(evento.position().toPoint()))
        evento.acceptProposedAction()

    def dragLeaveEvent(self, _evento) -> None:
        self._marcar_lugar(None)

    def dropEvent(self, evento) -> None:
        if not self._es_suya(evento):
            evento.ignore()
            return
        lugar = self.lugar_en(evento.position().toPoint())
        evento.acceptProposedAction()
        despues(lambda: self.mover_a(lugar))

    def lugar_en(self, punto) -> int:
        """Antes de cuál foto cae ese punto; el total, si va al final."""
        for fila in range(self.count()):
            donde = self.visualItemRect(self.item(fila))
            if punto.y() < donde.top() or (punto.y() <= donde.bottom() and punto.x() < donde.center().x()):
                return fila
        return self.count()

    def mover_a(self, lugar: int) -> None:
        """Pone las elegidas juntas, antes de la que está en ese lugar."""
        todas, mueve = self.claves, set(self.elegidas)
        nuevo = ([c for c in todas[:lugar] if c not in mueve] + [c for c in todas if c in mueve]
                 + [c for c in todas[lugar:] if c not in mueve])
        if nuevo != todas:
            self.ordenadas.emit(nuevo)

    def _marcar_lugar(self, lugar: int | None) -> None:
        if lugar != self._entre:
            self._entre = lugar
            self.viewport().update()

    def paintEvent(self, evento) -> None:
        super().paintEvent(evento)
        if self._entre is None or not self.count():
            return
        al_final = self._entre >= self.count()
        donde = self.visualItemRect(self.item(self.count() - 1 if al_final else self._entre))
        x = donde.right() + 3 if al_final else donde.left() - 2
        pintor = QPainter(self.viewport())
        pintor.setPen(QPen(QColor(ASPECTO.color("accion")), 4))
        pintor.drawLine(x, donde.top() + 4, x, donde.bottom() - 4)
        pintor.end()

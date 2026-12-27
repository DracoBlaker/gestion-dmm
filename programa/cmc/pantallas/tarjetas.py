"""Las actividades como tarjetas con su foto. Es otra manera de ver la misma lista."""

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from cmc.datos import archivos
from cmc.documentos.imagenes import ver
from cmc.pantallas.estilo import ASPECTO
from cmc.pantallas.iconos import dibujo

ANCHO, ALTO = 216, 132  # de la foto


class Tarjetas(QListWidget):
    def __init__(self):
        super().__init__(objectName="tarjetas")
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setIconSize(QSize(ANCHO, ALTO))
        self.setWordWrap(True)
        self.setSpacing(6)
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._miniaturas: dict[str, QPixmap] = {}
        self._pendientes: list = []
        self._reloj = QTimer(self, interval=0)  # las fotos se cargan una por una, sin detener la pantalla
        self._reloj.timeout.connect(self._cargar_una)

    def poner(self, vistas: list) -> None:
        self.clear()
        self._pendientes = []
        mide = QSize(ANCHO + 22, ALTO + ASPECTO.medida(92))
        for a in vistas:
            cuando = f"{a.desde:%d/%m/%Y}" if a.desde else "Sin fecha"
            personas = "" if a.personas is None else f"  ·  {a.personas} {'persona' if a.personas == 1 else 'personas'}"
            estado = f"Incompleta: {len(a.faltan)} por completar" if a.estado == "Incompleta" else a.estado
            titulo = a.titulo if len(a.titulo) <= 52 else a.titulo[:51].rstrip() + "…"
            uno = QListWidgetItem(self._icono(a, None), f"{titulo}\n{cuando}{personas}\n{estado}")
            uno.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            uno.setToolTip(f"{a.titulo}\n{a.lugares}".strip())
            uno.setSizeHint(mide)
            self.addItem(uno)
            if a.foto:
                if a.foto.huella in self._miniaturas:
                    uno.setIcon(self._icono(a, self._miniaturas[a.foto.huella]))
                else:
                    self._pendientes.append((uno, a))
        if self._pendientes:
            self._reloj.start()

    def _cargar_una(self) -> None:
        if not self._pendientes:
            self._reloj.stop()
            return
        uno, a = self._pendientes.pop(0)
        self._miniaturas[a.foto.huella] = QPixmap.fromImage(ver(archivos.ubicacion(a.foto), ANCHO * 3))
        uno.setIcon(self._icono(a, self._miniaturas[a.foto.huella]))

    @staticmethod
    def _icono(a, foto: QPixmap | None) -> QIcon:
        """La foto recortada para llenar su lugar o, si no hay, un dibujo. La orilla de color dice cómo está."""
        escala = 2
        mapa = QPixmap(ANCHO * escala, ALTO * escala)
        mapa.fill(Qt.GlobalColor.transparent)
        pintor = QPainter(mapa)
        pintor.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        marco = QRectF(mapa.rect())
        camino = QPainterPath()
        camino.addRoundedRect(marco, 14, 14)
        pintor.setClipPath(camino)
        pintor.fillRect(marco, QColor(ASPECTO.color("cabecera")))
        if foto and not foto.isNull():
            llena = foto.size().scaled(mapa.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            pintor.drawPixmap((mapa.width() - llena.width()) // 2, (mapa.height() - llena.height()) // 2, llena.width(), llena.height(), foto)
        else:
            vacio = dibujo("foto", ASPECTO.color("apagado"), 40)
            pintor.drawPixmap((mapa.width() - 80) // 2, (mapa.height() - 80) // 2, 80, 80, vacio)
        tono = "rojo" if a.anulada else "accion" if a.planificada else "aviso_borde" if a.faltan else "verde"
        pintor.fillRect(QRectF(0, mapa.height() - 12, mapa.width(), 12), QColor(ASPECTO.color(tono)))
        pintor.end()
        mapa.setDevicePixelRatio(escala)
        icono = QIcon(mapa)
        icono.addPixmap(mapa, QIcon.Mode.Selected)
        return icono

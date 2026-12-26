"""La rueda del ratón mueve la página, aunque el ratón pase sobre una lista que también se desplaza.

Una lista solo toma la rueda después de hacer clic en ella o en su barra, y la suelta cuando el
ratón sale. Mientras la tiene, al llegar a su principio o a su final la página no se mueve. Si la página cabe completa en la ventana, la lista se mueve sin necesidad del clic.
"""

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QAbstractScrollArea, QScrollArea


class _Rueda(QObject):
    """Vigila una sola lista."""

    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self._area, self.activa = area, False
        for pieza in (area, area.viewport(), area.verticalScrollBar()):
            pieza.installEventFilter(self)

    def eventFilter(self, pieza, evento) -> bool:
        clase = evento.type()
        if clase == QEvent.Type.MouseButtonPress:
            self.activa = True
        elif clase == QEvent.Type.Leave and pieza is self._area:
            self.activa = False
        elif clase == QEvent.Type.Wheel and not self.activa and pieza is self._area.viewport() and self._pagina_se_mueve():
            evento.ignore()  # Qt se lo ofrece entonces a la página
            return True
        elif clase == QEvent.Type.Wheel and self.activa and pieza is not self._area and self._en_el_borde(evento):
            evento.accept()  # se queda aquí: si no, Qt movería la página
            return True
        return False

    def _en_el_borde(self, evento) -> bool:
        """La lista se desplaza, pero en esa dirección ya no hay más."""
        barra, paso = self._area.verticalScrollBar(), evento.angleDelta().y() or evento.pixelDelta().y()
        return barra.maximum() > barra.minimum() and (
            (paso > 0 and barra.value() == barra.minimum()) or (paso < 0 and barra.value() == barra.maximum()))

    def _pagina_se_mueve(self) -> bool:
        padre = self._area.parentWidget()
        while padre:
            if isinstance(padre, QScrollArea):
                return padre.verticalScrollBar().maximum() > 0
            padre = None if padre.isWindow() else padre.parentWidget()
        return False


def ceder_rueda(area: QAbstractScrollArea) -> None:
    area.rueda = _Rueda(area)

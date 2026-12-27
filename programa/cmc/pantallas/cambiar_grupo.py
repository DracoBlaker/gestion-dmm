"""Ventana para pasar a una o varias personas a otro grupo del mismo proyecto."""

from cmc.datos import consultas, grupos
from cmc.pantallas.controles import FONDO_AVISO, alto_de_tabla, elegidas, llenar, resaltar, tabla
from cmc.pantallas.piezas import DialogoCorto, texto
from cmc.reglas import calendario


class DialogoCambiarGrupo(DialogoCorto):
    """Muestra los demás grupos con sus lugares libres. Al aceptar, «nuevo» es el elegido."""

    def __init__(self, padre, base, actual: consultas.Grupo, cuantas: int, con_cupos: bool):
        super().__init__(padre, f"Cambiar de grupo: {actual.codigo}", "Cambiar", 640)
        self.nuevo: consultas.Grupo | None = None
        self._cuantas = cuantas
        self._grupos = [g for g in consultas.grupos(base, actual.anio) if g.id != actual.id]
        self._libres = [g.cupo - len(grupos.inscritos(base, g.id)) if con_cupos and g.cupo else None for g in self._grupos]
        self.columna.addWidget(texto(f"{'La persona pasará' if cuantas == 1 else f'Las {cuantas} personas pasarán'} al grupo que elija, "
                                     f"desde hoy. Su tiempo en {actual.codigo} queda en su historial."))
        self.tabla = tabla(["Grupo", "Horario", "Curso", "Lugares libres"], anchas=("Horario", "Curso"))
        llenar(self.tabla, ((g.codigo, calendario.horario_del_grupo(g).capitalize(), g.nombre_curso,
                             "Sin límite" if libres is None else "Lleno" if libres <= 0 else str(libres))
                            for g, libres in zip(self._grupos, self._libres)))
        for fila, libres in enumerate(self._libres):
            if libres is not None and libres < cuantas:
                resaltar(self.tabla, fila, FONDO_AVISO)
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self._grupos), 1), 10)))
        self.columna.addWidget(self.tabla)
        self._aviso = texto("", "aviso")
        self.columna.addWidget(self._aviso)
        self.tabla.itemSelectionChanged.connect(self._segun_elegido)
        self.tabla.cellDoubleClicked.connect(lambda *_: self.aceptar())
        self._segun_elegido()

    def _segun_elegido(self) -> None:
        filas = elegidas(self.tabla)
        libres = self._libres[filas[0]] if filas else None
        falta = libres is not None and libres < self._cuantas
        self._aviso.setVisible(falta or not self._grupos)
        self._aviso.setText("Este proyecto no tiene otro grupo en ese año." if not self._grupos
                            else f"{self._grupos[filas[0]].codigo} superaría su cupo. Puede cambiar de todos modos." if falta else "")

    def revisar(self) -> None:
        if not (filas := elegidas(self.tabla)):
            raise ValueError("Elija el grupo al que pasará.")
        self.nuevo = self._grupos[filas[0]]

"""Resumen del programa: alumnos, grupos y cupos de un año."""

from datetime import date

from PySide6.QtWidgets import QHBoxLayout

from cmc.datos import actividades, consultas, programas
from cmc.pantallas.calendario import Calendario
from cmc.pantallas.feriados import DialogoFeriados
from cmc.pantallas.controles import Lista, alto_de_tabla, con_menu, llenar, poner_barras, tabla
from cmc.pantallas.piezas import Pagina, tarjeta, texto
from cmc.reglas import calendario
from cmc.tareas import anteriores


class PaginaResumen(Pagina):
    def __init__(self, base):
        super().__init__("Resumen", "Personas, grupos y lugares disponibles en cada año.", base, "resumen")
        self._base, self._grupos = base, []
        self.anio = Lista()
        self.anio.currentIndexChanged.connect(self._mostrar)
        fila = QHBoxLayout()
        rotulo = texto("Año")
        rotulo.setWordWrap(False)
        fila.addWidget(rotulo)
        fila.addWidget(self.anio)
        fila.addStretch()
        self.cuerpo.addLayout(fila)
        cifras = QHBoxLayout()
        self._cifras = {}
        for nombre, tono in (("personas", "uno"), ("grupos", "dos"), ("lugares libres", "tres")):
            marco, interior = tarjeta()
            marco.setProperty("tono", tono)
            self._cifras[nombre] = texto("0", "cifra")
            interior.addWidget(self._cifras[nombre])
            interior.addWidget(texto(nombre, "ayuda"))
            cifras.addWidget(marco)
            self._marco_libres = marco
        self.cuerpo.addLayout(cifras)
        self._marco_calendario, interior = tarjeta()
        interior.addWidget(texto("Calendario de actividades", "seccion"))
        self.calendario = Calendario()
        self.calendario.elegida.connect(lambda i: self.pide_actividad.emit(i, base.programa_id, None))
        self.calendario.planificar.connect(lambda dias, clase: self.pide_planificar.emit((dias, clase), base.programa_id))
        self.calendario.dias_especiales.connect(lambda: DialogoFeriados(self, base).exec() and self.calendario.poner(self._suyas))
        interior.addWidget(self.calendario)
        self.cuerpo.addWidget(self._marco_calendario)
        self._tabla = tabla(["Grupo", "Día", "Horario", "Nivel", "Personas", "Cupo", "Faltan para comenzar"],
                            anchas=("Grupo", "Día", "Nivel", "Personas", "Cupo", "Faltan para comenzar"))
        con_menu(self._tabla, lambda fila: [
            ("Ver grupo", lambda: self.pide_ver_grupo.emit(self._grupos[fila].id)),
            ("Editar grupo…", lambda: self.pide_grupo.emit(self._grupos[fila].id))])
        self._tabla.cellDoubleClicked.connect(lambda fila, _: self.pide_ver_grupo.emit(self._grupos[fila].id))
        self._tabla.setToolTip("Doble clic para entrar al grupo")
        self._vacio = texto("Este proyecto todavía no tiene grupos en ese año. Se crean en la herramienta «Grupos».", "ayuda")
        self.cuerpo.addWidget(self._tabla)
        self.cuerpo.addWidget(self._vacio)
        # Solo cuando el proyecto abarca más de un año.
        self._por_anio = tabla(["Año", "Personas", "Grupos", "Actividades"])
        self._titulo_por_anio = texto("Año por año", "seccion")
        self.cuerpo.addWidget(self._titulo_por_anio)
        self.cuerpo.addWidget(self._por_anio)
        self._titulo_anteriores = texto("Registros de años anteriores", "seccion")
        self._anteriores = tabla(["Año", "Curso", "Personas", "Graduadas", "Finalizaron sin diploma", "Se retiraron", "Por revisar"], anchas=("Curso",))
        self.cuerpo.addWidget(self._titulo_anteriores)
        self.cuerpo.addWidget(self._anteriores)

    def al_mostrar(self) -> None:
        """Ofrece los años que tienen algo registrado, además del que está en curso."""
        de_trabajo, elegido = calendario.anio_de_trabajo(), self.anio.currentData()
        con_actividades = programas.leer(self._base).usa("actividades")
        suyas = actividades.todas(self._base, self._base.programa_id) if con_actividades else []
        self._marco_calendario.setVisible(con_actividades)
        self._suyas = suyas
        self.calendario.poner(suyas)
        self._actividades = [(a.desde.year, a.hasta.year) for a in suyas if a.desde and not a.planificada]
        anios = sorted({de_trabajo, *consultas.anios_con_grupos(self._base),
                        *(n for desde, hasta in self._actividades for n in range(desde, hasta + 1))}, reverse=True)
        nuevo = self.anio.count() == 0
        self.anio.blockSignals(True)
        self.anio.clear()
        for n in anios:
            self.anio.addItem(str(n), n)
        if len(anios) > 1:
            self.anio.addItem("Todos los años", None)
        self.anio.setCurrentIndex(max(0, self.anio.findData(de_trabajo if nuevo else elegido)))
        self.anio.blockSignals(False)
        self._anios = anios
        previos = anteriores.resumen(self._base, self._base.programa_id)
        llenar(self._anteriores, (tuple(str(v) for v in f) for f in previos))
        self._anteriores.setFixedHeight(alto_de_tabla(self._anteriores, len(previos)))
        for pieza in (self._titulo_anteriores, self._anteriores):
            pieza.setVisible(bool(previos))
        self._mostrar()

    def _mostrar(self, *_) -> None:
        programa, anio = programas.leer(self._base), self.anio.currentData()
        minimo = programa.parametros.cupo_minimo if programa.usa("cupos") else None
        for columna, si in ((3, programa.usa("niveles")), (5, programa.usa("cupos")), (6, bool(minimo))):
            self._tabla.setColumnHidden(columna, not si)
        por_anio = {n: consultas.grupos(self._base, n) for n in self._anios}
        # Con «Todos los años», cada grupo aparece una vez aunque abarque dos.
        grupos = self._grupos = por_anio[anio] if anio else list({g.id: g for lista in por_anio.values() for g in lista}.values())
        self._marco_libres.setVisible(programa.usa("cupos") and any(g.cupo for g in grupos))
        por_grupo = {g.id: len(consultas.alumnos_del_grupo(self._base, g.id, g.inicio, g.fin)) for g in grupos}
        self._cifras["personas"].setText(str(self._personas(grupos, anio)))
        self._cifras["grupos"].setText(str(len(grupos)))
        self._cifras["lugares libres"].setText(str(sum(max(0, g.cupo - por_grupo[g.id]) for g in grupos if g.cupo)))
        llenar(self._tabla, (
            (g.codigo + (f" ({g.anio})" if g.anio != anio else ""), calendario.DIAS[g.dia_semana].capitalize(), calendario.horario_en_texto(g),
             g.nivel, f"{por_grupo[g.id]} de {g.cupo}" if programa.usa("cupos") and g.cupo else str(por_grupo[g.id]), str(g.cupo or "Sin límite"),
             "" if not minimo else "Completo" if por_grupo[g.id] >= minimo else str(minimo - por_grupo[g.id])) for g in grupos))
        poner_barras(self._tabla, 4, [(por_grupo[g.id], g.cupo) if programa.usa("cupos") and g.cupo else None for g in grupos])
        # La tabla se muestra completa; quien se desplaza es la página.
        self._tabla.setFixedHeight(alto_de_tabla(self._tabla, len(grupos)))
        self._tabla.setVisible(bool(grupos))
        self._vacio.setVisible(not grupos)
        llenar(self._por_anio, (
            (str(n), str(self._personas(por_anio[n], n)), str(len(por_anio[n])), str(sum(desde <= n <= hasta for desde, hasta in self._actividades)))
            for n in self._anios))
        self._por_anio.setColumnHidden(3, not programa.usa("actividades"))
        self._por_anio.setFixedHeight(alto_de_tabla(self._por_anio, len(self._anios)))
        for pieza in (self._titulo_por_anio, self._por_anio):
            pieza.setVisible(len(self._anios) > 1)

    def _personas(self, grupos: list, anio: int | None) -> int:
        """Personas distintas: quien está en dos grupos, o en dos años, cuenta una vez."""
        if not grupos:
            return 0
        desde, hasta = min(g.inicio for g in grupos), max(g.fin for g in grupos)
        if anio:  # de un grupo que sigue en otro año, solo quienes estuvieron en este
            desde, hasta = max(desde, date(anio, 1, 1)), min(hasta, date(anio, 12, 31))
        return consultas.contar_alumnos(self._base, desde, hasta)

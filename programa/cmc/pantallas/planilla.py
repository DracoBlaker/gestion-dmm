"""Página para emitir las planillas de asistencia de uno o varios grupos."""

from PySide6.QtWidgets import QCheckBox, QFormLayout, QHBoxLayout

from cmc.datos import consultas, programas
from cmc.documentos.paquete import ErrorDePlantilla
from cmc.pantallas.controles import TablaMarcable, alto_de_tabla, boton_para_marcar, con_menu, etiquetar, poner_visible
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import (
    DocumentosDelMes, Pagina, SelectorDeMes, avisar, confirmar, desplegar, llevar_a, preguntar, tarjeta, texto,
)
from cmc.reglas import calendario
from cmc.tareas.emitir import emitir_planilla, firmas_de_la_planilla, grupos_de, recordar_firmas
from cmc.tareas.ortografia import NOMBRES


class PaginaPlanilla(Pagina):
    def __init__(self, base):
        super().__init__("Planilla mensual", "Planillas mensuales en Excel, listas para imprimir y firmar.",
                         base, "planilla")
        self._base, self._grupos = base, []
        marco, interior = tarjeta()
        formulario = QFormLayout()
        formulario.setVerticalSpacing(12)
        formulario.setHorizontalSpacing(16)
        self._mes = SelectorDeMes()
        self._firmas = [Campo(escrito, revisa=NOMBRES) for escrito in firmas_de_la_planilla(base)]
        self._elabora, self._revisa, *puestos = self._firmas
        for rotulo, campo, puesto in (("Elaborado por", self._elabora, puestos[0]), ("Revisado por", self._revisa, puestos[1])):
            campo.setPlaceholderText("Nombre. Si queda vacío, se escribe a mano")
            puesto.setPlaceholderText("Puesto, como debe decir debajo de la firma")
            puesto.setAccessibleName(f"Puesto de «{rotulo}»")
            renglon = QHBoxLayout()
            renglon.addWidget(campo, 1)
            renglon.addWidget(texto("Puesto", "ayuda"))
            renglon.addWidget(puesto, 1)
            renglon.itemAt(1).widget().setWordWrap(False)
            formulario.addRow(rotulo, renglon)
        interior.addLayout(formulario)

        fila = QHBoxLayout()
        fila.addWidget(texto("Grupos", "seccion"), 1)
        interior.addLayout(fila)
        self.tabla = TablaMarcable(["Grupo", "Horario", "Lugar", "Planilla de este mes"],
                                   anchas=("Horario", "Lugar", "Planilla de este mes"))
        etiquetar(self.tabla, "Planilla de este mes")
        self._todos = boton_para_marcar(self.tabla)
        fila.addWidget(self._todos)
        self._falta_marcar = texto("Marque en esta lista los grupos de los que quiere la planilla y use otra vez el botón de arriba.", "aviso")
        self._falta_marcar.hide()
        interior.addWidget(self._falta_marcar)
        interior.addWidget(self.tabla)
        self.con_asistencia = QCheckBox("Incluir la asistencia ya registrada")
        self.con_asistencia.setChecked(True)
        self._sobre_asistencia = texto("La planilla lleva la X de las sesiones que ya tienen asistencia. Lo demás sale en blanco, para firmar y completar a mano. "
                                       "Si después hay correcciones, cree otra cuando quiera: la anterior se conserva.", "ayuda")
        for pieza in (self.con_asistencia, self._sobre_asistencia):
            interior.addWidget(pieza)
        self._sin_grupos = texto("Este proyecto no tiene grupos en ese año. Se crean en la herramienta «Grupos».", "ayuda")
        interior.addWidget(self._sin_grupos)
        self._crear = self.boton_de_crear("Crear planilla", self._al_crear)
        self.documentos = DocumentosDelMes(base, "planilla", "Crear planilla", self._al_crear)
        self.documentos.crear_solo_arriba()
        self.cuerpo.addLayout(self.documentos.barra(self._mes))
        self.cuerpo.addWidget(marco)
        self.cuerpo.addWidget(self.documentos)
        self._mes.cambio.connect(self._cargar_grupos)
        self.tabla.cambio.connect(self._segun_marcados)
        con_menu(self.tabla, self._opciones)

    def _opciones(self, fila: int) -> list:
        grupo = self._grupos[fila]
        con_clases = grupo.id not in self.tabla._bloqueadas
        return [("Crear su planilla", (lambda: self._crear_de([grupo])) if con_clases else None),
                ("Editar grupo…", lambda: self.pide_grupo.emit(grupo.id))]

    def al_mostrar(self) -> None:
        for pieza in (self.con_asistencia, self._sobre_asistencia):
            poner_visible(pieza, programas.leer(self._base).usa("asistencia"))
        self._cargar_grupos()  # pudo crearse alguno desde la última vez

    def _cargar_grupos(self, aviso: str = "", nuevos: int = 1) -> None:
        anio, mes = self._mes.anio, self._mes.mes
        self.documentos.mostrar_mes(anio, mes, aviso, nuevos)
        self._grupos = consultas.grupos(self._base, anio)
        ultimas = self._ultimas()
        filas, sin_clases = [], set()
        for g in self._grupos:
            estado = "Sin crear"
            if d := ultimas.get(g.codigo):
                estado = "Creada, junto con otros grupos" if len(grupos_de(d.referencia)) > 1 else f"Creada (versión {d.version})"
            if not calendario.dias_de_clase(anio, mes, g.dia_semana, g.inicio, g.fin):
                estado = "Sin sesiones en este mes"
                sin_clases.add(g.id)
            filas.append((g.codigo, f"{calendario.DIAS[g.dia_semana].capitalize()}, {calendario.horario_en_texto(g)}", g.lugar, estado))
        self.tabla.marcadas &= {g.id for g in self._grupos} - sin_clases
        if len(self._grupos) == 1 and not sin_clases:
            self.tabla.marcadas = {self._grupos[0].id}  # no hay otro que elegir
        self.tabla.poner([g.id for g in self._grupos], filas, sin_clases)
        self.tabla.setFixedHeight(alto_de_tabla(self.tabla, min(max(len(self._grupos), 1), 12)))
        for pieza in (self.tabla, self._todos):
            pieza.setVisible(bool(self._grupos))
        self._sin_grupos.setVisible(not self._grupos)
        self._segun_marcados()

    def _ultimas(self) -> dict:
        """El documento más nuevo de cada grupo. Uno solo puede llevar las planillas de varios."""
        ultimas = {}
        for d in self.documentos.todos:  # el más nuevo va primero
            for codigo in grupos_de(d.referencia):
                ultimas.setdefault(codigo, d)
        return ultimas

    def _segun_marcados(self) -> None:
        cuantos = len(self.tabla.marcadas)
        if cuantos:
            self._falta_marcar.hide()
        # «Nueva» solo si ya hay una de lo que está marcado o, sin nada marcado, de cualquiera.
        con_planilla = self._ultimas()
        otra = any(g.codigo in con_planilla for g in self._grupos if not cuantos or g.id in self.tabla.marcadas)
        self._crear.setText(f"Crear {cuantos} planillas{' nuevas' if otra else ''}  ▾" if cuantos > 1 else "Crear nueva planilla" if otra else "Crear planilla")
        self._crear.setEnabled(bool(self._grupos))

    def _al_crear(self, boton) -> None:
        """Con varios grupos, primero se elige si van en un solo archivo."""
        grupos = [g for g in self._grupos if g.id in self.tabla.marcadas]
        if not grupos:
            llevar_a(self._falta_marcar)
            poner_visible(self._falta_marcar, True)
        elif len(grupos) == 1:
            self._crear_de(grupos)
        else:
            desplegar(boton, [
                (f"Un solo documento con los {len(grupos)} grupos", lambda: self._crear_de(grupos, True)),
                ("Un archivo por grupo", lambda: self._crear_de(grupos, False))])

    def _crear_de(self, grupos: list, juntos: bool = True) -> None:
        anio, mes = self._mes.anio, self._mes.mes
        grupos = self._sin_los_editados(grupos)
        if not grupos:
            return
        firmas = [campo.text().strip() for campo in self._firmas]
        recordar_firmas(self._base, firmas)
        creadas, fallas = [], []
        for tanda in [grupos] if juntos else [[g] for g in grupos]:
            try:
                creadas.append(emitir_planilla(self._base, tanda, anio, mes, *firmas, con_asistencia=self.con_asistencia.isChecked()))
            except (ValueError, ErrorDePlantilla, OSError) as error:
                fallas.append(f"•  {', '.join(g.codigo for g in tanda)}: {error}")
        self.tabla.marcadas = set()
        if creadas:
            una = creadas[0]
            aviso = (f"Se creó «{una.archivo.name}». {una.aviso}" if len(creadas) == 1
                     else f"Se crearon {len(creadas)} planillas y están seleccionadas para imprimirlas o convertirlas a PDF.")
            self._cargar_grupos(aviso, len(creadas))
            self.documentos.tabla.setFocus()  # el teclado sigue en lo recién creado, no en otro botón
            llevar_a(self.documentos)
            self.hecho(f"Se creó «{una.archivo.name}»" if len(creadas) == 1 else f"Se crearon {len(creadas)} planillas")
        else:
            self._cargar_grupos()
        if fallas:
            avisar(self, "Planilla de asistencia", "No se pudo crear la planilla de estos grupos:", "\n".join(fallas))

    def _sin_los_editados(self, grupos: list) -> list:
        """Si alguien trabajó en Excel una de esas planillas, pregunta antes de crear otra."""
        ultimas = self._ultimas()
        editados = {g.id: d for g in grupos if (d := ultimas.get(g.codigo)) and d.editado}
        if not editados:
            return grupos
        if len(grupos) == 1:
            return grupos if confirmar_otra_version(self, next(iter(editados.values()))) else []
        demas = [g for g in grupos if g.id not in editados]
        todas, solo_demas = "Crear todas", f"Crear solo las demás ({len(demas)})"
        nombres = "\n".join(f"•  {nombre}" for nombre in dict.fromkeys(d.archivo.name for d in editados.values()))
        elegida = preguntar(
            self, "Hay planillas editadas", "Estas planillas se editaron en Excel después de crearlas:\n\n" + nombres,
            {todas: "principal"} | ({solo_demas: ""} if demas else {}),
            "Las nuevas se crean desde la plantilla y no incluyen esos cambios. Las anteriores se conservan.")
        return grupos if elegida == todas else demas if elegida else []


def confirmar_otra_version(padre, editado) -> bool:
    return confirmar(
        padre, "Ya existe un documento editado", f"«{editado.archivo.name}» se editó después de crearlo.", "Crear otro",
        "El documento nuevo se crea desde la plantilla y no incluye esos cambios. Si desea continuar con el que ya "
        "editó, cancele y ábralo en la lista de documentos. En cualquier caso, el anterior se conserva.")

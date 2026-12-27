"""Documentos de trabajo: ver lo que hay en la carpeta, clasificarlo, copiar sus nombres y enlazarlo."""

from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import QCheckBox, QFileDialog, QHBoxLayout, QPushButton

from cmc import rutas
from cmc.datos import actividades, archivos, consultas, programas, trabajo
from cmc.datos.actividades import Adjunto
from cmc.pantallas import acciones
from cmc.pantallas.asistentes import DialogoAsistentes
from cmc.pantallas.controles import (
    EnRenglones, Lista, ListaEscribible, TablaMarcable, boton_para_marcar, con_menu, despues, elegidas, en_orden, etiquetar, ordenable, poner_visible,
)
from cmc.pantallas.importar import DialogoImportar
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import DialogoCorto, Pagina, abrir, avisar, recordatorio, texto
from cmc.reglas.personas import sin_tildes

TODAS, SIN_CLASIFICAR = "todas", ""
COLUMNAS = ("Documento", "Carpeta", "Tipo", "Proyecto", "Nombres", "Enlazado con", "Cambió")


class PaginaTrabajo(Pagina):
    cambio_actividad = Signal(str)

    @staticmethod
    def se_esta_editando(_actividad_id: str) -> bool:
        """La ventana pone aquí cómo saber si esa actividad tiene cambios sin guardar en alguna pantalla."""
        return False

    def __init__(self, base):
        super().__init__("Documentos", "Planillas, listas y otros archivos, para clasificarlos y registrar a quienes aparecen en ellos.", base, "trabajo")
        self._base = base
        self._todos: list[trabajo.Documento] = []
        self._vistos: list[trabajo.Documento] = []
        self.boton_de_crear("Agregar documentos…", lambda _: self._al_agregar())
        fila = QHBoxLayout()
        self.buscador = Campo(placeholderText="Buscar por nombre, carpeta, nota o enlace")
        self.carpeta, self.tipo = Lista(), Lista()
        fila.addWidget(self.buscador, 1)
        for rotulo, lista in (("Carpeta", self.carpeta), ("Tipo", self.tipo)):
            suelto = texto(rotulo)
            suelto.setWordWrap(False)
            fila.addWidget(suelto)
            fila.addWidget(lista)
        self.cuerpo.addLayout(fila)

        self.tabla = TablaMarcable(list(COLUMNAS), anchas=("Documento", "Enlazado con"), con_elegida=True)
        etiquetar(self.tabla, "Tipo")
        self.tabla.setMinimumHeight(380)
        self._clasificar, self._abrir = QPushButton("Clasificar…"), QPushButton("Abrir")
        self._copiar, self._grupo, self._actividad = QPushButton("Copiar los nombres…"), QPushButton("Inscribir en un grupo…"), QPushButton("Agregar a una actividad…")
        carpeta = QPushButton("Abrir la carpeta")
        self._copiar.setToolTip("Muestra la hoja a un lado para registrar a cada persona. Si es un Excel, abre «Importar personas»")
        self._grupo.setToolTip("Inscribe en un grupo a las personas copiadas de este documento")
        self._actividad.setToolTip("Adjunta el documento a una actividad, con las personas que se hayan copiado")
        botones = EnRenglones()
        for boton in (boton_para_marcar(self.tabla), self._clasificar, self._abrir, self._copiar, self._grupo, self._actividad, carpeta):
            botones.addWidget(boton)
        self.cuerpo.addLayout(botones)
        self.cuerpo.addWidget(recordatorio(self.tabla, "«Abrir», «Copiar los nombres» y los demás botones"))
        self._cuantos = texto("", "ayuda")
        self.cuerpo.addWidget(self._cuantos)
        self.cuerpo.addWidget(self.tabla)

        self.buscador.textChanged.connect(self._mostrar)
        for lista in (self.carpeta, self.tipo):
            lista.currentIndexChanged.connect(self._mostrar)
        ordenable(self.tabla, self._mostrar)
        for boton, hacer in ((self._clasificar, self.clasificar), (self._abrir, self._al_abrir), (self._copiar, self.copiar), (self._grupo, self.a_un_grupo),
                             (self._actividad, self.a_una_actividad), (carpeta, lambda: abrir(rutas.carpeta_de_trabajo()))):
            boton.clicked.connect(lambda _=False, h=hacer: h())
        self.tabla.cellDoubleClicked.connect(lambda *_: self._al_abrir())
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        self.tabla.cambio.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [(b.text(), b.click if b.isEnabled() else None)
                                        for b in (self._abrir, self._clasificar, self._copiar, self._grupo, self._actividad)])

    def changeEvent(self, evento) -> None:
        """Al regresar del explorador de archivos se ve lo que se puso en la carpeta."""
        super().changeEvent(evento)
        if evento.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.isVisible():
            despues(self.al_mostrar)

    # --- La lista ---

    def al_mostrar(self) -> None:
        """Mira otra vez la carpeta: lo que se puso en ella aparece solo."""
        self._todos = trabajo.todos(self._base)
        self.tabla.marcadas &= {d.ruta for d in self._todos}
        for lista, primeros, valores in (
                (self.carpeta, [("Todas", TODAS), ("Sin carpeta", "")], trabajo.carpetas()),
                (self.tipo, [("Todos", TODAS), ("Sin clasificar", SIN_CLASIFICAR)], sorted({d.tipo for d in self._todos if d.tipo}, key=sin_tildes))):
            antes = lista.currentData()
            lista.blockSignals(True)
            lista.clear()
            for nombre, valor in (*primeros, *((v, v) for v in valores)):
                lista.addItem(nombre, valor)
            lista.setCurrentIndex(max(0, lista.findData(antes)))
            lista.blockSignals(False)
        self._mostrar()

    def _mostrar(self, *_) -> None:
        palabras, carpeta, tipo = sin_tildes(self.buscador.text()).split(), self.carpeta.currentData(), self.tipo.currentData()
        antes = self.elegido()
        self._vistos = en_orden(self.tabla, [
            d for d in self._todos
            if (carpeta == TODAS or d.carpeta == carpeta or carpeta and d.carpeta.startswith(f"{carpeta}/")) and tipo in (TODAS, d.tipo)
            and all(p in sin_tildes(f"{d.ruta} {d.nota} {d.enlace} {d.programa}") for p in palabras)], _fila)
        self.tabla.poner([d.ruta for d in self._vistos], (_fila(d) for d in self._vistos))
        if self._vistos:
            self.tabla.selectRow(next((n for n, d in enumerate(self._vistos) if antes and d.ruta == antes.ruta), 0))
        faltan = sum(not d.tipo for d in self._todos)
        self._cuantos.setText(
            f"Todavía no hay documentos. Con «Agregar documentos» se copian aquí desde otra carpeta o una memoria. También puede ponerlos en: {rutas.carpeta_de_trabajo()}" if not self._todos
            else f"{len(self._vistos)} de {len(self._todos)} documentos. Sin clasificar: {faltan}. Carpeta: {rutas.carpeta_de_trabajo()}")
        self._segun_eleccion()

    def elegido(self) -> trabajo.Documento | None:
        filas = elegidas(self.tabla)
        return self._vistos[filas[0]] if filas and filas[0] < len(self._vistos) else None

    def _marcados(self) -> list[trabajo.Documento]:
        """Los marcados o, si no hay, el de la fila elegida."""
        marcados = [d for d in self._todos if d.ruta in self.tabla.marcadas]
        return marcados or ([self.elegido()] if self.elegido() else [])

    def _segun_eleccion(self) -> None:
        d, varios = self.elegido(), len(self.tabla.marcadas) > 1
        self._clasificar.setText(f"Clasificar {len(self.tabla.marcadas)}…" if varios else "Clasificar…")
        self._clasificar.setEnabled(bool(d or self.tabla.marcadas))
        extension = Path(d.ruta).suffix.lower() if d else ""
        self._abrir.setEnabled(bool(d))
        self._copiar.setEnabled(bool(d) and extension in trabajo.PARA_VER | {".xlsx"})
        self._grupo.setEnabled(bool(d and d.personas))
        self._actividad.setEnabled(bool(d) and (extension in trabajo.PARA_VER or d.personas > 0))

    def filtros_en_uso(self) -> dict:
        return {c: v for c, v in (("carpeta", self.carpeta.currentData()), ("tipo", self.tipo.currentData())) if v not in (None, TODAS)}

    def poner_filtros(self, guardados: dict) -> None:
        self.al_mostrar()
        for clave, lista in (("carpeta", self.carpeta), ("tipo", self.tipo)):
            if clave in guardados:
                lista.setCurrentIndex(max(0, lista.findData(guardados[clave])))

    # --- Lo que se puede hacer ---

    def _al_agregar(self) -> None:
        escogidos, _ = QFileDialog.getOpenFileNames(self, "Copiar documentos a la carpeta de trabajo")
        if escogidos:
            self._con_archivos(lambda: trabajo.copiar_aqui([Path(e) for e in escogidos], self.carpeta.currentData() if self.carpeta.currentIndex() > 1 else ""))
            self.al_mostrar()
            self.hecho("Se copió el documento" if len(escogidos) == 1 else f"Se copiaron {len(escogidos)} documentos")

    def _con_archivos(self, hacer) -> bool:
        try:
            hacer()
        except OSError as error:
            avisar(self, "No se pudo completar", "Compruebe que el documento no esté abierto en otro programa.", str(error))
            return False
        return True

    def _al_abrir(self) -> None:
        if d := self.elegido():
            abrir(d.archivo)

    def clasificar(self) -> None:
        marcados = self._marcados()
        ventana = DialogoClasificar(self, self._base, marcados)
        if not ventana.exec():
            return

        movidos = []   # el documento ya movido y la carpeta de antes

        def guardar():
            for d in marcados:
                trabajo.anotar(self._base, d, **ventana.datos)
                if ventana.carpeta_nueva is not None:
                    llegada = trabajo.mover(self._base, d, ventana.carpeta_nueva)
                    if llegada != d.ruta:
                        movidos.append((replace(d, ruta=llegada), d.carpeta))

        def volver() -> bool:
            listo = self._con_archivos(lambda: [trabajo.mover(self._base, d, antes) for d, antes in movidos])
            self.al_mostrar()
            return listo

        listo = self._con_archivos(guardar)
        self.tabla.marcadas = set()
        self.al_mostrar()
        if listo:
            self.hecho("Se clasificó el documento" if len(marcados) == 1 else f"Se clasificaron {len(marcados)} documentos",
                       volver if movidos else None)

    def copiar(self) -> None:
        """De una foto o un PDF se copian viendo la hoja; de un Excel se leen."""
        d = self.elegido()
        if d.archivo.suffix.lower() == ".xlsx":
            ventana = DialogoImportar(self, self._base, "al documento")
            ventana.abrir(d.archivo)
            if not ventana.exec():
                return
            ids, listo = ventana.ids, True
        else:
            ya_estan = set(trabajo.personas_de(self._base, d.id)) if d.id else set()
            ventana = DialogoAsistentes(self, self._base, "", ya_estan, d.archivo)
            ventana.setWindowTitle(f"Copiar los nombres de «{d.nombre}»")
            ventana.terminada.setChecked(d.copiado)
            if not ventana.exec():
                return
            ids, listo = sorted(ventana.elegidas), ventana.terminada.isChecked()
        if self._con_archivos(lambda: trabajo.agregar_personas(self._base, trabajo.anotar(self._base, d, copiado=int(listo)), ids)):
            self.al_mostrar()
            self.hecho(f"Nombres copiados: {len(ids)}. Ya puede inscribirlos en un grupo o agregarlos a una actividad")

    def a_un_grupo(self) -> None:
        d = self.elegido()
        ventana = DialogoGrupo(self, self._base, d)
        if not ventana.exec():
            return
        grupo = ventana.grupo.currentData()
        listas, fuera = acciones.inscribir_varias(self, self._base, trabajo.personas_de(self._base, d.id), grupo)
        trabajo.anotar(self._base, d, grupo_id=grupo.id)
        self.al_mostrar()
        self.hecho(f"Inscritas en {grupo.codigo}: {listas}" + (f". Sin cambios, porque ya estaban o no cumplen la edad: {fuera}" if fuera else ""))

    def a_una_actividad(self) -> None:
        d = self.elegido()
        ventana = DialogoActividad(self, self._base, d)
        if not ventana.exec():
            return
        a, fecha_id = actividades.leer(self._base, ventana.actividad.currentData()), ventana.fecha.currentData()
        if self.se_esta_editando(a.id):
            avisar(self, "La actividad tiene cambios sin guardar", f"Guarde o descarte primero lo escrito en «{a.titulo}».")
            return
        nuevas = [i for i in (trabajo.personas_de(self._base, d.id) if d.id else []) if i not in a.asistentes.get(fecha_id, [])]
        if nuevas:
            a.asistentes[fecha_id] = [*a.asistentes.get(fecha_id, []), *nuevas]
            a.forma = "lista"
        if d.archivo.suffix.lower() in trabajo.PARA_VER:
            if not self._con_archivos(lambda: self._adjuntar(a, d, ventana.clase.currentData(), fecha_id)):
                return
        actividades.guardar(self._base, a)
        trabajo.anotar(self._base, d, actividad_id=a.id)
        self.al_mostrar()
        self.hecho(f"Se agregó a «{a.titulo}»" + (f", con {len(nuevas)} personas" if nuevas else ""))
        self.cambio_actividad.emit(a.id)

    def _adjuntar(self, a, d: trabajo.Documento, clase: str, fecha_id: str) -> None:
        imagen = archivos.agregar(self._base, d.archivo)
        if all(x.imagen.huella != imagen.huella for x in a.adjuntos):
            a.adjuntos.append(Adjunto(clase, imagen, None if clase == "foto" else fecha_id, d.copiado))
        if clase == "alimentacion":
            a.alimentacion = True


def _fila(d: trabajo.Documento) -> tuple:
    nombres = f"{d.personas} copiados" if d.copiado and d.personas else f"{d.personas}, sin terminar" if d.personas else ""
    return (d.nombre, d.carpeta, d.tipo or "Sin clasificar", d.programa, nombres, d.enlace, f"{d.cambio:%d/%m/%Y %H:%M}")


# --- Ventanas pequeñas ---


class DialogoClasificar(DialogoCorto):
    """Con varios documentos, solo cambia lo que se elija."""

    def __init__(self, padre, base, documentos: list[trabajo.Documento]):
        varios = len(documentos) > 1
        super().__init__(padre, f"Clasificar {len(documentos)} documentos" if varios else "Clasificar documento", "Guardar")
        self._varios, self.datos, self.carpeta_nueva = varios, {}, None
        primero = documentos[0]
        self.columna.addWidget(texto("Lo que deje vacío se queda como está en cada documento." if varios else primero.ruta))
        usados = sorted({d.tipo for d in padre._todos if d.tipo} - set(trabajo.TIPOS), key=sin_tildes) if hasattr(padre, "_todos") else []
        self.tipo = ListaEscribible([*trabajo.TIPOS, *usados])
        self.programa = Lista([*([("Sin cambiar", TODAS)] if varios else []), ("De ninguno", None), *((p.nombre, p.id) for p in programas.de_este_equipo(base))])
        self.carpeta = ListaEscribible(trabajo.carpetas())
        self.carpeta.lineEdit().setPlaceholderText("Escriba una nueva o elija otra")
        self.nota = Campo("" if varios else primero.nota, placeholderText="Opcional")
        self.tipo.setEditText("" if varios else primero.tipo)
        self.carpeta.setEditText("" if varios else primero.carpeta)
        self.programa.setCurrentIndex(max(0, self.programa.findData(TODAS if varios else primero.programa_id)))
        for nombre, control in (("Tipo", self.tipo), ("Proyecto", self.programa), ("Carpeta", self.carpeta), ("Nota", self.nota)):
            self.formulario.addRow(nombre, control)
        self.formulario.addRow(texto("Si cambia la carpeta, el archivo se mueve a ella. Para una dentro de otra, escriba «Planillas/Marzo».", "ayuda"))

    def revisar(self) -> None:
        escritos = {"tipo": " ".join(self.tipo.currentText().split()), "nota": self.nota.text().strip()}
        self.datos = {c: v or None for c, v in escritos.items() if v or not self._varios}
        if self.programa.currentData() != TODAS:
            self.datos["programa_id"] = self.programa.currentData()
        carpeta = trabajo.carpeta_valida(self.carpeta.currentText())
        self.carpeta_nueva = carpeta if carpeta or not self._varios else None


class DialogoGrupo(DialogoCorto):
    def __init__(self, padre, base, d: trabajo.Documento):
        super().__init__(padre, "Inscribir en un grupo", "Inscribir")
        self._base = base
        self.columna.addWidget(texto(f"Se inscribirá a las {d.personas} personas copiadas de «{d.nombre}»." if d.personas > 1
                                     else f"Se inscribirá a la persona copiada de «{d.nombre}»."))
        self.programa = Lista([(p.nombre, p.id) for p in programas.de_este_equipo(base) if p.usa("grupos")])
        self.programa.setCurrentIndex(max(0, self.programa.findData(d.programa_id or base.programa_id)))
        self.grupo = Lista()
        self.formulario.addRow("Proyecto", self.programa)
        self.formulario.addRow("Grupo", self.grupo)
        self.programa.currentIndexChanged.connect(self._segun_programa)
        self._segun_programa()

    def _segun_programa(self) -> None:
        self.grupo.clear()
        if self.programa.currentData():
            for anio in (date.today().year, date.today().year + 1):
                for g in consultas.grupos(self._base, anio, self.programa.currentData()):
                    if all(self.grupo.itemData(n).id != g.id for n in range(self.grupo.count())):
                        self.grupo.addItem(f"{g.codigo}: {g.nombre_curso}, {g.anio}", g)

    def revisar(self) -> None:
        if not self.grupo.currentData():
            raise ValueError("Este proyecto no tiene grupos. Cree uno en «Grupos».")


class DialogoActividad(DialogoCorto):
    CLASES = {"Planilla de alimentación": "alimentacion", "Foto": "foto", "Planilla de asistencia": "asistencia", "Lista de personas": "asistencia"}

    def __init__(self, padre, base, d: trabajo.Documento):
        super().__init__(padre, "Agregar a una actividad", "Agregar", 600)
        self._base = base
        se_adjunta = d.archivo.suffix.lower() in trabajo.PARA_VER
        self.columna.addWidget(texto(". ".join(filter(None, (
            se_adjunta and f"«{d.nombre}» se copiará a la actividad" , d.personas and f"Personas que se agregan a su lista: {d.personas}"))) + "."))
        self._todas = [a for a in actividades.todas(base) if a.desde and not a.anulada]
        self._solo = QCheckBox("Mostrar solo las del proyecto del documento")
        self.actividad, self.fecha = Lista(), Lista()
        self.clase = Lista([("Planilla de asistencia", "asistencia"), ("Planilla de alimentación", "alimentacion"), ("Foto", "foto"), ("Otro documento", "otro")])
        self.clase.setCurrentIndex(self.clase.findData(self.CLASES.get(d.tipo, "asistencia" if not d.tipo or d.personas else "otro")))
        self._programa = d.programa
        poner_visible(self._solo, bool(d.programa))
        self._solo.setChecked(bool(d.programa))
        self.formulario.addRow(self._solo)
        self.formulario.addRow("Actividad", self.actividad)
        self.formulario.addRow("Fecha", self.fecha)
        if se_adjunta:
            self.formulario.addRow("Qué es", self.clase)
        self._solo.toggled.connect(self._llenar)
        self.actividad.currentIndexChanged.connect(self._segun_actividad)
        self._llenar()

    def _llenar(self) -> None:
        self.actividad.clear()
        for a in sorted(self._todas, key=lambda a: a.desde, reverse=True):
            if not self._solo.isChecked() or a.programa == self._programa:
                self.actividad.addItem(f"{a.desde:%d/%m/%Y}  {a.titulo}", a.id)

    def _segun_actividad(self) -> None:
        self.fecha.clear()
        if self.actividad.currentData():
            for f in actividades.leer(self._base, self.actividad.currentData()).fechas:
                self.fecha.addItem(f"{f.dia:%d/%m/%Y}" + (f" al {f.hasta:%d/%m/%Y}" if f.hasta else ""), f.id)

    def revisar(self) -> None:
        if not self.actividad.currentData():
            raise ValueError("No hay actividades con fecha. Créela primero en «Actividades».")

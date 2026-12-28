"""Documentos de trabajo: ver lo que hay en la carpeta, clasificarlo, copiar sus nombres y enlazarlo."""

from dataclasses import replace
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QCheckBox, QFileDialog, QHBoxLayout, QProgressDialog, QPushButton, QWidget

from cmc import rutas
from cmc.datos import actividades, archivos, consultas, programas, trabajo
from cmc.datos.actividades import Adjunto
from cmc.pantallas import acciones
from cmc.pantallas.enlazados import traer
from cmc.pantallas.etiquetas import DialogoEtiquetar
from cmc.pantallas.asistentes import DialogoAsistentes
from cmc.pantallas.controles import (
    FONDO_ANULADA, FONDO_AVISO, EnRenglones, Lista, ListaEscribible, TablaMarcable, alto_de_tabla, boton_para_marcar, con_menu, despues, elegidas, en_orden, etiquetar, llenar,
    ordenable, poner_visible, resaltar, tabla,
)
from cmc.pantallas.importar import DialogoImportar
from cmc.pantallas.escritura import Campo
from cmc.pantallas.piezas import (
    DialogoCorto, Pagina, abrir, avisar, boton_mas, momento_en_texto, mostrar_en_la_carpeta, pedir_texto, recordatorio, tarjeta, texto,
)
from cmc.reglas.documentos import TIPOS, proponer_tipo
from cmc.reglas.personas import sin_tildes

TODAS, SIN_CLASIFICAR = "todas", ""
COLUMNAS = ("Documento", "Carpeta", "Tipo", "Proyecto", "Nombres", "Se usa en", "Etiquetas", "Agregado", "Cambió")
CON_COPIAS, SIN_USO = "copias", "sin uso"     # opciones de «Mostrar»
POR_ELIMINAR = "En proceso de eliminación"
SOLO_ENLAZAR = "enlazar"    # aparece en la actividad, pero no es foto ni planilla
SEGUNDOS = 0.8              # lo más que se detiene la pantalla leyendo archivos nuevos


class PaginaTrabajo(Pagina):
    cambio_actividad = Signal(str)

    @staticmethod
    def se_esta_editando(_actividad_id: str) -> bool:
        """La ventana pone aquí cómo saber si esa actividad tiene cambios sin guardar en alguna pantalla."""
        return False

    def __init__(self, base):
        super().__init__("Documentos", "Los archivos del trabajo: qué son, en qué se usan y qué les ha pasado.", base, "trabajo")
        self._base = base
        self._todos: list[trabajo.Documento] = []
        self._vistos: list[trabajo.Documento] = []
        self._faltaban = 0
        self._revisar = QPushButton("Revisar una carpeta…")
        self._revisar.setToolTip("Muestra lo que hay en una carpeta del equipo, con las copias y los temporales aparte, para elegir qué traer")
        self._revisar.clicked.connect(lambda: self.revisar_carpeta())
        self._encabezado.addWidget(self._revisar)
        self.boton_de_crear("Agregar documentos…", lambda _: self._al_agregar())
        fila = EnRenglones()
        self.buscador = Campo(placeholderText="Buscar por nombre, carpeta, nota, etiqueta o uso")
        self.buscador.setClearButtonEnabled(True)
        self.buscador.setMinimumWidth(340)
        self.carpeta, self.tipo, self.etiqueta = Lista(), Lista(), Lista()
        self.cuales = Lista([("Todos", TODAS), ("Con otra copia igual", CON_COPIAS), ("Que no se usan en nada", SIN_USO), (POR_ELIMINAR, POR_ELIMINAR)])
        fila.addWidget(self.buscador)
        for rotulo, lista in (("Carpeta", self.carpeta), ("Tipo", self.tipo), ("Etiqueta", self.etiqueta), ("Mostrar", self.cuales)):
            junto = QWidget()
            dentro = QHBoxLayout(junto)
            dentro.setContentsMargins(0, 0, 0, 0)
            suelto = texto(rotulo)
            suelto.setWordWrap(False)
            dentro.addWidget(suelto)
            dentro.addWidget(lista)
            fila.addWidget(junto)
        self.cuerpo.addLayout(fila)

        self.tabla = TablaMarcable(list(COLUMNAS), anchas=("Documento", "Se usa en"), con_elegida=True)
        self.tabla.columnas.minimos[0] = 260
        etiquetar(self.tabla, "Tipo")
        self.tabla.setMinimumHeight(380)
        self._clasificar, self._abrir = QPushButton("Clasificar…"), QPushButton("Abrir")
        self._mostrar_en = QPushButton("Mostrar en la carpeta")
        self._copiar, self._grupo, self._actividad = QPushButton("Copiar los nombres…"), QPushButton("Inscribir en un grupo…"), QPushButton("Agregar a una actividad…")
        self._mostrar_en.setToolTip("Abre el explorador de archivos con el documento ya seleccionado")
        self._copiar.setToolTip("Muestra la hoja a un lado para registrar a cada persona. Si es un Excel, abre «Importar personas»")
        self._grupo.setToolTip("Inscribe en un grupo a las personas copiadas de este documento")
        self._actividad.setToolTip("Lo usa en una actividad, con las personas que se hayan copiado")
        botones = EnRenglones()
        for boton in (boton_para_marcar(self.tabla), self._clasificar, self._abrir, self._mostrar_en, self._copiar, self._grupo, self._actividad, boton_mas(self._mas)):
            botones.addWidget(boton)
        self.cuerpo.addLayout(botones)
        self.cuerpo.addWidget(recordatorio(self.tabla, "«Abrir», «Mostrar en la carpeta» y los demás botones"))
        self._cuantos = texto("", "ayuda")
        self.cuerpo.addWidget(self._cuantos)
        self.cuerpo.addWidget(self.tabla)
        self._detalle, dentro = tarjeta()
        self._sobre_cual, self._usos, self._pasos = texto("", "seccion"), texto(""), texto("", "ayuda")
        for pieza in (self._sobre_cual, self._usos, self._pasos):
            dentro.addWidget(pieza)
        self._ver_todo = QPushButton("Ver todo su historial", objectName="enlace")
        self._ver_todo.clicked.connect(self.ver_historial)
        dentro.addWidget(self._ver_todo, alignment=Qt.AlignmentFlag.AlignLeft)
        self.cuerpo.addWidget(self._detalle)
        self._poco_a_poco = QTimer(self, singleShot=True, interval=120)  # una carpeta con cientos de archivos se lee por partes
        self._poco_a_poco.timeout.connect(self.al_mostrar)

        self.buscador.textChanged.connect(self._mostrar)
        for lista in (self.carpeta, self.tipo, self.etiqueta, self.cuales):
            lista.currentIndexChanged.connect(self._mostrar)
        ordenable(self.tabla, self._mostrar)
        for boton, hacer in ((self._clasificar, self.clasificar), (self._abrir, self._al_abrir), (self._copiar, self.copiar), (self._grupo, self.a_un_grupo),
                             (self._actividad, self.a_una_actividad), (self._mostrar_en, lambda: mostrar_en_la_carpeta(self.elegido().archivo))):
            boton.clicked.connect(lambda _=False, h=hacer: h())
        self.tabla.cellDoubleClicked.connect(lambda *_: self._al_abrir())
        self.tabla.itemSelectionChanged.connect(self._segun_eleccion)
        self.tabla.cambio.connect(self._segun_eleccion)
        con_menu(self.tabla, lambda _: [*((b.text(), b.click if b.isEnabled() else None)
                                          for b in (self._abrir, self._mostrar_en, self._clasificar, self._copiar, self._grupo, self._actividad)), *self._de_uno()])

    def _de_uno(self) -> list:
        d, marcados = self.elegido(), self._marcados()
        return [("Cambiar nombre…", self.renombrar if d else None), ("Etiquetas…", self.etiquetar if marcados else None),
                (f"Solicitar eliminación de {len(marcados)}…" if len(marcados) > 1 else "Solicitar eliminación…",
                 self.quitar if any(not m.por_eliminar for m in marcados) else None),
                ("Cancelar la eliminación", self.conservar if any(m.por_eliminar for m in marcados) else None)]

    def _mas(self) -> list:
        quitados = len(trabajo.quitados(self._base))
        return [*self._de_uno(), ("Abrir la carpeta de documentos", lambda: abrir(rutas.carpeta_de_trabajo())),
                (f"Recuperar uno quitado ({quitados})…" if quitados else "Recuperar uno quitado…", self.recuperar if quitados else None)]

    def changeEvent(self, evento) -> None:
        """Al regresar del explorador de archivos se ve lo que se puso en la carpeta."""
        super().changeEvent(evento)
        if evento.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self.isVisible():
            despues(self.al_mostrar)

    # --- La lista ---

    def al_mostrar(self) -> None:
        """Mira otra vez la carpeta: lo que se puso en ella aparece solo."""
        self._todos = trabajo.todos(self._base, SEGUNDOS)
        faltan = sum(not d.id for d in self._todos)
        if faltan and faltan != self._faltaban and self.isVisible():
            self._poco_a_poco.start()       # si no se avanza, es que están abiertos en otro programa: se leen la próxima vez
            self._faltaban = faltan
        else:
            self._faltaban = 0
        self.tabla.marcadas &= {d.ruta for d in self._todos}
        for lista, primeros, valores in (
                (self.carpeta, [("Todas", TODAS), ("Sin carpeta", "")], trabajo.carpetas()),
                (self.tipo, [("Todos", TODAS), ("Sin clasificar", SIN_CLASIFICAR)], sorted({d.tipo for d in self._todos if d.tipo}, key=sin_tildes)),
                (self.etiqueta, [("Todas", TODAS), ("Sin etiqueta", "")], sorted({e for d in self._todos for e in d.etiquetas}, key=sin_tildes))):
            antes = lista.currentData()
            lista.blockSignals(True)
            lista.clear()
            for nombre, valor in (*primeros, *((v, v) for v in valores)):
                lista.addItem(nombre, valor)
            lista.setCurrentIndex(max(0, lista.findData(antes)))
            lista.blockSignals(False)
        self._mostrar()

    def _cumple(self, d: trabajo.Documento) -> bool:
        carpeta, tipo, etiqueta, cuales = (x.currentData() for x in (self.carpeta, self.tipo, self.etiqueta, self.cuales))
        return ((carpeta == TODAS or d.carpeta == carpeta or bool(carpeta) and d.carpeta.startswith(f"{carpeta}/")) and tipo in (TODAS, d.tipo)
                and (etiqueta == TODAS or (etiqueta in d.etiquetas if etiqueta else not d.etiquetas))
                and (cuales == TODAS or bool(d.por_eliminar if cuales == POR_ELIMINAR else d.copias if cuales == CON_COPIAS else not (d.enlaces or d.adjunto_en or d.personas))))

    def _mostrar(self, *_) -> None:
        palabras, antes = sin_tildes(self.buscador.text()).split(), self.elegido()
        self._vistos = en_orden(self.tabla, [
            d for d in self._todos if self._cumple(d)
            and all(p in sin_tildes(f"{d.ruta} {d.nota} {d.enlace} {d.programa} {' '.join(d.etiquetas)}") for p in palabras)], _fila)
        self.tabla.poner([d.ruta for d in self._vistos], (_fila(d) for d in self._vistos))
        self.tabla.setColumnHidden(COLUMNAS.index("Etiquetas"), not any(d.etiquetas for d in self._vistos))
        for fila, d in enumerate(self._vistos):
            if d.copias or d.por_eliminar:
                resaltar(self.tabla, fila, FONDO_ANULADA if d.por_eliminar else FONDO_AVISO)
        if self._vistos:
            self.tabla.selectRow(next((n for n, d in enumerate(self._vistos) if antes and d.ruta == antes.ruta), 0))
        faltan, copias = sum(not d.tipo for d in self._todos), sum(bool(d.copias) for d in self._todos)
        sin_leer = sum(not d.id for d in self._todos)
        self._cuantos.setText(
            f"Todavía no hay documentos. Con «Agregar documentos» se copian aquí desde otra carpeta o una memoria. También puede ponerlos en: {rutas.carpeta_de_trabajo()}" if not self._todos
            else f"{len(self._vistos)} de {len(self._todos)} documentos. Sin clasificar: {faltan}."
            + (f" Resaltados, porque hay otro igual: {copias}." if copias else "") + (f" Leyendo los nuevos: faltan {sin_leer}…" if self._poco_a_poco.isActive() else "")
            + f" Carpeta: {rutas.carpeta_de_trabajo()}")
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
        for boton in (self._abrir, self._mostrar_en, self._actividad):
            boton.setEnabled(bool(d))
        self._copiar.setEnabled(bool(d) and extension in trabajo.PARA_VER | {".xlsx"})
        self._grupo.setEnabled(bool(d and d.personas))
        self._mostrar_detalle(d)

    def _mostrar_detalle(self, d: trabajo.Documento | None) -> None:
        poner_visible(self._detalle, bool(d and d.id))
        if not d or not d.id:
            return
        usos, pasos = trabajo.donde_se_usa(self._base, d), trabajo.historia(self._base, d.id)
        self._sobre_cual.setText(d.nombre)
        self._usos.setText("\n".join([*([f"Dónde se usa: {'; '.join(usos)}."] if usos else ["Todavía no se usa en ninguna actividad ni proyecto."]),
                                      *([f"Es igual a: {', '.join(d.copias)}. Puede solicitar la eliminación del que sobre."] if d.copias else []), *([f"Nota: {d.nota}"] if d.nota else []),
                                      *([f"En proceso de eliminación desde el {momento_en_texto(d.por_eliminar)}. Motivo: {d.motivo_de_eliminar}. Hasta que se autorice, el archivo sigue en su carpeta."]
                                        if d.por_eliminar else [])]))
        self._pasos.setText("Historial:\n" + "\n".join(f"{momento_en_texto(m)}  {que}" + (f", por {quien}" if quien else "") for m, que, quien in pasos[:4]))
        poner_visible(self._ver_todo, len(pasos) > 4)

    def ver_historial(self) -> None:
        d = self.elegido()
        ventana = DialogoCorto(self, "Historial del documento", "Cerrar", 760)
        ventana.columna.addWidget(texto(f"Lo que le ha pasado a «{d.nombre}», de lo último a lo primero."))
        lista, pasos = tabla(["Fecha y hora", "Qué pasó", "Quién"], anchas=("Qué pasó",)), trabajo.historia(self._base, d.id)
        llenar(lista, ((momento_en_texto(m), que, quien) for m, que, quien in pasos))
        lista.setFixedHeight(alto_de_tabla(lista, min(len(pasos), 14)))
        ventana.columna.addWidget(lista)
        ventana.solo_cerrar()
        ventana.exec()

    def _en_listas(self) -> tuple:
        return ("carpeta", self.carpeta), ("tipo", self.tipo), ("etiqueta", self.etiqueta), ("cuales", self.cuales)

    def filtros_en_uso(self) -> dict:
        return {c: lista.currentData() for c, lista in self._en_listas() if lista.currentData() not in (None, TODAS)}

    def poner_filtros(self, guardados: dict) -> None:
        self.al_mostrar()
        for clave, lista in self._en_listas():
            if clave in guardados:
                lista.setCurrentIndex(max(0, lista.findData(guardados[clave])))

    # --- Lo que se puede hacer ---

    def _al_agregar(self) -> None:
        escogidos, _ = QFileDialog.getOpenFileNames(self, "Copiar documentos a la carpeta de trabajo")
        if escogidos:
            self.agregar([Path(e) for e in escogidos], self.carpeta.currentData() if self.carpeta.currentIndex() > 1 else "")

    def agregar(self, originales: list[Path], carpeta: str | None = "") -> None:
        """Copia los que no estén. De los repetidos dice dónde está el que ya hay."""
        traidos = traer(self, self._base, originales, carpeta)
        self.al_mostrar()
        if traidos is None:
            return
        nuevos, repetidos = traidos
        if repetidos:
            avisar(self, "Documentos que ya estaban", "No se copiaron otra vez, porque aquí hay uno con el mismo contenido:",
                   "\n".join(f"•  {nombre}: está en «{ruta}»" for nombre, ruta in repetidos.items()))
        if nuevos:
            self.hecho("Se copió el documento" if len(nuevos) == 1 else f"Se copiaron {len(nuevos)} documentos")

    def revisar_carpeta(self) -> None:
        elegida = QFileDialog.getExistingDirectory(self, "Carpeta que se revisará")
        if elegida:
            ventana = DialogoRevisar(self, self._base, Path(elegida))
            if ventana.exec():
                self.agregar(ventana.elegidos, None)

    def renombrar(self) -> None:
        d = self.elegido()
        ventana = DialogoNombre(self, d, trabajo.nombre_propuesto(self._base, d))
        if ventana.exec() and self._con_archivos(lambda: trabajo.renombrar(self._base, d, ventana.nombre.text())):
            self.al_mostrar()
            self.hecho("Se cambió el nombre del documento")

    def etiquetar(self) -> None:
        marcados = self._marcados()
        ids = [d.id or trabajo.anotar(self._base, d) for d in marcados]
        if DialogoEtiquetar(self, self._base, "documento_trabajo", ids, marcados[0].nombre if len(ids) == 1 else f"{len(ids)} documentos").exec():
            self.al_mostrar()
            self.hecho("Se guardaron las etiquetas")

    def quitar(self) -> None:
        """No se borran ni se mueven: quedan marcados hasta que se autorice. Dice antes en qué se usan."""
        marcados = [d for d in self._marcados() if not d.por_eliminar]
        usos = [f"•  {d.nombre}: {'; '.join(suyos)}" for d in marcados if (suyos := trabajo.donde_se_usa(self._base, d))]
        cuales = f"{len(marcados)} documentos quedarán marcados" if len(marcados) > 1 else f"«{marcados[0].nombre}» quedará marcado"
        motivo = pedir_texto(self, "Solicitar eliminación", f"{cuales} «En proceso de eliminación». No se borra nada: se puede cancelar en cualquier momento."
                             + ("\n\nSe usan en lo siguiente:\n" + "\n".join([*usos[:8], *(["•  Y otros más."] if len(usos) > 8 else [])]) if usos else ""),
                             "Motivo", "Solicitar eliminación", "Escriba el motivo para continuar.", quita=True)
        if motivo is None:
            return
        ids = []
        self._con_archivos(lambda: ids.extend(trabajo.pedir_eliminacion(self._base, d, motivo) for d in marcados))
        self.tabla.marcadas = set()
        self.al_mostrar()
        self.hecho("El documento quedó en proceso de eliminación" if len(ids) == 1 else f"{len(ids)} documentos quedaron en proceso de eliminación",
                   lambda: self._conservar(ids))

    def conservar(self) -> None:
        ids = [d.id for d in self._marcados() if d.por_eliminar]
        self.tabla.marcadas = set()
        self._conservar(ids)
        self.hecho("Se canceló la eliminación" if len(ids) == 1 else f"Se canceló la eliminación de {len(ids)} documentos")

    def _conservar(self, ids: list[str]) -> bool:
        for documento_id in ids:
            trabajo.conservar(self._base, documento_id)
        self.al_mostrar()
        return True

    def _regresar(self, ids: list[str]) -> bool:
        listo = self._con_archivos(lambda: [trabajo.recuperar(self._base, i) for i in ids])
        self.al_mostrar()
        return listo

    def recuperar(self) -> None:
        ventana = DialogoRecuperar(self, trabajo.quitados(self._base))
        if ventana.exec() and self._regresar(sorted(ventana.tabla.marcadas)):
            self.hecho("Se recuperaron los documentos")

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
                documento_id = trabajo.anotar(self._base, d, **ventana.datos)
                if ventana.programa_nuevo != TODAS:
                    trabajo.poner_programa(self._base, documento_id, ventana.programa_nuevo)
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
        trabajo.enlazar(self._base, d.id, "grupo", grupo.id)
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
        como = ventana.clase.currentData()
        nuevas = [i for i in (trabajo.personas_de(self._base, d.id) if d.id else []) if i not in a.asistentes.get(fecha_id, [])]
        if nuevas:
            a.asistentes[fecha_id] = [*a.asistentes.get(fecha_id, []), *nuevas]
            a.forma = "lista"
        if como != SOLO_ENLAZAR and not self._con_archivos(lambda: self._adjuntar(a, d, como, fecha_id)):
            return
        actividades.guardar(self._base, a)
        trabajo.enlazar(self._base, d.id or trabajo.anotar(self._base, d), "actividad", a.id)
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
    return (d.nombre, d.carpeta, POR_ELIMINAR if d.por_eliminar else d.tipo or "Sin clasificar", d.programa, nombres, d.enlace, ", ".join(d.etiquetas),
            f"{d.agregado:%d/%m/%Y %H:%M}" if d.agregado else "Leyendo…", f"{d.cambio:%d/%m/%Y %H:%M}")


# --- Ventanas pequeñas ---


class DialogoClasificar(DialogoCorto):
    """Con varios documentos, solo cambia lo que se elija."""

    def __init__(self, padre, base, documentos: list[trabajo.Documento]):
        varios = len(documentos) > 1
        super().__init__(padre, f"Clasificar {len(documentos)} documentos" if varios else "Clasificar documento", "Guardar")
        self._varios, self.datos, self.carpeta_nueva, self.programa_nuevo = varios, {}, None, TODAS
        primero = documentos[0]
        self.columna.addWidget(texto("Lo que deje vacío se queda como está en cada documento." if varios else primero.ruta))
        usados = sorted({d.tipo for d in padre._todos if d.tipo} - set(TIPOS), key=sin_tildes) if hasattr(padre, "_todos") else []
        self.tipo = ListaEscribible([*TIPOS, *usados])
        self.tipo.lineEdit().setPlaceholderText("Elija qué es")
        self.programa = Lista([*([("Sin cambiar", TODAS)] if varios else []), ("De ninguno", None), *((p.nombre, p.id) for p in programas.de_este_equipo(base))])
        self.carpeta = ListaEscribible(trabajo.carpetas())
        self.carpeta.lineEdit().setPlaceholderText("Escriba una nueva o elija otra")
        self.nota = Campo("" if varios else primero.nota, placeholderText="Opcional")
        self.tipo.setEditText("" if varios else primero.tipo or proponer_tipo(primero.nombre))
        self._que_es = texto("", "ayuda")
        self.tipo.editTextChanged.connect(self._explicar)
        self.carpeta.setEditText("" if varios else primero.carpeta)
        self.programa.setCurrentIndex(max(0, self.programa.findData(TODAS if varios else primero.programa_id)))
        for nombre, control in (("Tipo", self.tipo), ("", self._que_es), ("Proyecto", self.programa), ("Carpeta", self.carpeta), ("Nota", self.nota)):
            self.formulario.addRow(nombre, control)
        self.formulario.addRow(texto("Si cambia la carpeta, el archivo se mueve a ella. Para una dentro de otra, escriba «Planillas/Marzo».", "ayuda"))
        self._explicar()

    def _explicar(self) -> None:
        self._que_es.setText(TIPOS.get(" ".join(self.tipo.currentText().split()), ""))

    def revisar(self) -> None:
        escritos = {"tipo": " ".join(self.tipo.currentText().split()), "nota": self.nota.text().strip()}
        self.datos = {c: v or None for c, v in escritos.items() if v or not self._varios}
        self.programa_nuevo = self.programa.currentData()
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
    CLASES = {"Fotografías": "foto", "Planillas firmadas": "asistencia", "Listados y notas": "asistencia"}

    def __init__(self, padre, base, d: trabajo.Documento):
        super().__init__(padre, "Agregar a una actividad", "Agregar", 600)
        self._base = base
        se_adjunta = d.archivo.suffix.lower() in trabajo.PARA_VER
        self.columna.addWidget(texto(". ".join(filter(None, (
            f"«{d.nombre}» aparecerá en la actividad", d.personas and f"Personas que se agregan a su lista: {d.personas}"))) + "."))
        self._todas = [a for a in actividades.todas(base) if a.desde and not a.anulada]
        self._solo = QCheckBox("Mostrar solo las del proyecto del documento")
        self.actividad, self.fecha = Lista(), Lista()
        self.clase = Lista([("Planilla de asistencia", "asistencia"), ("Planilla de alimentación", "alimentacion"), ("Foto", "foto"), ("Otro documento firmado", "otro")] if se_adjunta else [])
        self.clase.addItem("Un documento de la actividad", SOLO_ENLAZAR)
        sugerida = "alimentacion" if "alimentacion" in sin_tildes(d.nombre) else self.CLASES.get(d.tipo, "asistencia" if not d.tipo or d.personas else SOLO_ENLAZAR)
        self.clase.setCurrentIndex(max(0, self.clase.findData(sugerida)))
        self._programa = d.programa
        poner_visible(self._solo, bool(d.programa))
        self._solo.setChecked(bool(d.programa))
        self.formulario.addRow(self._solo)
        self.formulario.addRow("Actividad", self.actividad)
        self.formulario.addRow("Fecha", self.fecha)
        self.formulario.addRow("Se usa como", self.clase)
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


class DialogoNombre(DialogoCorto):
    def __init__(self, padre, d: trabajo.Documento, propuesto: str):
        super().__init__(padre, "Cambiar nombre", "Guardar", 640)
        extension = Path(d.nombre).suffix
        self.nombre = Campo(Path(d.nombre).stem)
        self._propuesto = Path(propuesto).stem
        self.formulario.addRow("Nombre", self.nombre)
        usar = QPushButton(f"Usar el propuesto: {self._propuesto}", objectName="enlace")
        usar.clicked.connect(lambda: self.nombre.setText(self._propuesto))
        self.columna.addWidget(texto("El nombre propuesto lleva la fecha, el tipo y la actividad. Con el año primero, los archivos se ordenan solos."
                                     + (f" Se conserva la terminación «{extension}»." if extension else ""), "ayuda"))
        self.formulario.addRow("", usar)

    def revisar(self) -> None:
        if not self.nombre.text().strip():
            raise ValueError("Escriba el nombre del documento.")


class DialogoRecuperar(DialogoCorto):
    def __init__(self, padre, quitados: list[tuple[str, str, str]]):
        super().__init__(padre, "Recuperar documentos quitados", "Recuperar los marcados", 700)
        self.tabla = TablaMarcable(["Documento", "Se quitó"], anchas=("Documento",))
        self.tabla.poner([i for i, *_ in quitados], ((ruta, momento_en_texto(cuando)) for _, ruta, cuando in quitados))
        self.tabla.setMinimumHeight(260)
        self.columna.addWidget(texto("Regresan a la carpeta donde estaban, con su clasificación y sus usos."))
        self.columna.addWidget(self.tabla)

    def revisar(self) -> None:
        if not self.tabla.marcadas:
            raise ValueError("Marque al menos un documento.")


class DialogoRevisar(DialogoCorto):
    """Lo que hay en una carpeta, antes de traerlo. Aquí solo se mira: los originales no se tocan."""

    def __init__(self, padre, base, carpeta: Path):
        super().__init__(padre, "Revisar una carpeta", "Traer los marcados", 1000)
        espera = QProgressDialog("Leyendo la carpeta…", "Detener", 0, 0, padre)
        espera.setWindowTitle("Revisar una carpeta")
        espera.setMinimumDuration(400)

        def avisar_cuantos(van: int) -> bool:
            if van % 10 == 0:
                espera.setLabelText(f"Leyendo la carpeta: {van} archivos…")
                espera.setValue(0)
                QApplication.processEvents()
            return espera.wasCanceled()

        self.hallados = trabajo.revisar_carpeta(base, carpeta, avisar_cuantos)
        espera.close()
        espera.deleteLater()
        self.elegidos: list[Path] = []
        por_revisar = sum(bool(h.motivo) for h in self.hallados)
        self.columna.addWidget(texto(f"Archivos en «{carpeta.name}»: {len(self.hallados)}. Conviene revisar antes: {por_revisar}. Marcados están los que no tienen observaciones. "
                                     "Se copian a «Documentos», en una carpeta por tipo; los originales se quedan donde están y no se borra nada."))
        self.cuales = Lista([("Todos", ""), ("Sin observaciones", "bien"), ("Por revisar", "revisar")])
        self.formulario.addRow("Mostrar", self.cuales)
        self.tabla = TablaMarcable(["Archivo", "Carpeta", "Tipo propuesto", "Observación"], anchas=("Archivo", "Carpeta", "Observación"))
        self.tabla.setMinimumHeight(420)
        self.columna.addWidget(boton_para_marcar(self.tabla), alignment=Qt.AlignmentFlag.AlignLeft)
        self.columna.addWidget(self.tabla)
        self.tabla.marcadas = {str(h.archivo) for h in self.hallados if not h.motivo}
        self.cuales.currentIndexChanged.connect(self._mostrar)
        self._mostrar()

    def _mostrar(self) -> None:
        cual = self.cuales.currentData()
        vistos = [h for h in self.hallados if not cual or bool(h.motivo) == (cual == "revisar")]
        self.tabla.poner([str(h.archivo) for h in vistos], ((h.archivo.name, h.carpeta, h.tipo or "Sin tipo", h.motivo) for h in vistos))
        for fila, h in enumerate(vistos):
            if h.motivo:
                resaltar(self.tabla, fila, FONDO_AVISO)

    def revisar(self) -> None:
        self.elegidos = [h.archivo for h in self.hallados if str(h.archivo) in self.tabla.marcadas]
        if not self.elegidos:
            raise ValueError("Marque al menos un archivo.")

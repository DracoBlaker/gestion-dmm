"""Lo que se agregó en la versión 0.6.0."""

import re

import pytest
from cmc.datos import consultas, grupos
from cmc.documentos import pdf
from cmc.documentos.paquete import Paquete
from cmc.pantallas import grupos as pantalla_grupos
from cmc.pantallas import imprimir, piezas
from cmc.pantallas import planilla as pantalla_planilla
from cmc.pantallas.controles import TablaMarcable, boton_para_marcar, menu_de_fila
from cmc.pantallas.escritura import Campo, Redaccion
from cmc.pantallas.grupos import PaginaGrupos
from cmc.pantallas.personas import PaginaPersonas
from cmc.pantallas.planilla import PaginaPlanilla
from cmc.pantallas.ventana import VentanaPrincipal
from cmc.tareas import emitir
from cmc.tareas.ortografia import NOMBRES, corrector
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

IZQUIERDO, NADA = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier


def grupo(base, codigo):
    return next(g for g in consultas.grupos(base, 2027) if g.codigo == codigo)


def rueda(pieza, cuanto=-120):
    """Como la manda Windows: si nadie la usa, Qt se la ofrece a la pieza que la contiene."""
    while pieza:
        centro = QPointF(pieza.rect().center())
        evento = QWheelEvent(centro, QPointF(pieza.mapToGlobal(centro.toPoint())), QPoint(), QPoint(0, cuanto),
                             Qt.MouseButton.NoButton, NADA, Qt.ScrollPhase.NoScrollPhase, False)
        if QApplication.sendEvent(pieza, evento) and evento.isAccepted():
            return
        pieza = pieza.parentWidget()


def esperar(condicion):
    for _ in range(2000):  # hasta 20 segundos: hay equipos lentos
        if condicion():
            return
        QTest.qWait(10)
    raise AssertionError("No ocurrió a tiempo")


# --- Desplazamiento ---


def test_la_rueda_mueve_la_pagina_y_no_la_lista(base, app):
    pagina = PaginaPersonas(base)
    pagina.resize(900, 500)
    pagina.al_mostrar()
    pagina.show()
    app.processEvents()
    lista, barra = pagina.lista.tabla, pagina.verticalScrollBar()
    assert barra.maximum() > 0 and lista.verticalScrollBar().maximum() > 0
    rueda(lista.viewport())
    assert barra.value() > 0 and lista.verticalScrollBar().value() == 0
    barra.setValue(0)
    QTest.mouseClick(lista.viewport(), IZQUIERDO, NADA, QPoint(60, 20))       # con un clic, se mueve la lista
    rueda(lista.viewport())
    assert barra.value() == 0 and lista.verticalScrollBar().value() > 0
    QApplication.sendEvent(lista, QEvent(QEvent.Type.Leave))                  # al salir, vuelve a mover la página
    antes = lista.verticalScrollBar().value()
    rueda(lista.viewport())
    assert barra.value() > 0 and lista.verticalScrollBar().value() == antes
    pagina.close()


def test_si_la_pagina_cabe_la_lista_se_mueve_sin_clic(base, app):
    pagina = PaginaPersonas(base)
    pagina.resize(1000, 1600)
    pagina.al_mostrar()
    pagina.show()
    app.processEvents()   # necesita una pantalla de más de 1000 puntos de alto
    assert pagina.verticalScrollBar().maximum() == 0
    rueda(pagina.lista.tabla.viewport())
    assert pagina.lista.tabla.verticalScrollBar().value() > 0
    pagina.close()


# --- Marcar ---


@pytest.fixture
def lista(app):
    una = TablaMarcable(["Nombre", "Dato"])
    una.poner(list("abcdefgh"), ((letra, "x") for letra in "abcdefgh"), {"d"})
    una.resize(400, 34 * 8 + 60)
    una.show()
    yield una
    una.close()


def test_solo_marcan_la_casilla_y_el_doble_clic(lista):
    vista = lista.viewport()
    en = lambda x, fila: QPoint(x, lista.rowViewportPosition(fila) + 10)  # noqa: E731
    QTest.mouseClick(vista, IZQUIERDO, NADA, en(150, 1))
    assert lista.marcadas == set()
    QTest.mouseClick(vista, IZQUIERDO, NADA, en(15, 1))
    assert lista.marcadas == {"b"}
    QTest.mouseDClick(vista, IZQUIERDO, NADA, en(150, 2))
    assert lista.marcadas == {"b", "c"}
    # Arrastrar funciona desde cualquier parte de la fila.
    QTest.mousePress(vista, IZQUIERDO, NADA, en(150, 5))
    QTest.mouseMove(vista, en(150, 5) + QPoint(5, 2))
    assert lista.marcadas == {"b", "c"}
    QTest.mouseMove(vista, en(150, 7))
    QTest.mouseRelease(vista, IZQUIERDO, NADA, en(150, 7))
    assert lista.marcadas == set("bcfgh")


def test_invertir(lista):
    lista.marcar("ab")
    opciones = {a.text(): a for a in boton_para_marcar(lista).opciones.actions()}
    opciones["Invertir lo marcado"].trigger()
    assert lista.marcadas == set("cefgh")          # la bloqueada sigue sin marcar
    opciones["Todas"].trigger()
    assert lista.marcadas == set("abcefgh")
    opciones["Ninguna"].trigger()
    assert lista.marcadas == set()


# --- Botón derecho ---


def opciones_de(tabla, fila):
    return {a.text(): a for a in menu_de_fila(tabla, tabla.opciones, fila).actions()}


def test_menus_del_boton_derecho(base, app, monkeypatch):
    ventana = VentanaPrincipal(base)
    ventana.show()
    abiertos = []
    monkeypatch.setattr(PaginaGrupos, "_abrir_dialogo", lambda s, g: abiertos.append(g.codigo))
    ventana.ir_a("grupos")
    pagina = ventana.pagina("grupos")
    opciones_de(pagina.tabla, 3)["Editar grupo…"].trigger()
    QTest.qWait(150)
    assert abiertos == ["M1"]                       # el de la fila tocada, no el que estaba elegido
    # De una persona del grupo se va a su ficha y se regresa al grupo.
    quien = pagina._inscritos[2]["id"]
    opciones_de(pagina.inscritos, 2)["Editar su ficha"].trigger()
    QTest.qWait(150)
    fichas = ventana.pagina("Personas")
    assert ventana.panel.paginas.currentWidget() is fichas and fichas.ficha._id == quien
    fichas.volver()
    assert ventana.panel.paginas.currentWidget() is pagina and pagina.elegido().codigo == "M1"
    # Desde la planilla y el resumen se llega a los datos del grupo.
    ventana.ir_a("planilla")
    opciones_de(ventana.pagina("planilla").tabla, 1)["Editar grupo…"].trigger()
    QTest.qWait(150)
    assert abiertos == ["M1", "L2"]
    ventana.ir_a("resumen")
    opciones_de(ventana.pagina("resumen")._tabla, 0)["Editar grupo…"].trigger()
    QTest.qWait(150)
    assert abiertos == ["M1", "L2", "L1"]
    ventana.close()


def test_boton_derecho_en_varias_personas(base, app):
    pagina = PaginaPersonas(base)
    pagina.al_mostrar()
    tabla = pagina.lista.tabla
    tabla.marcar(tabla._claves[:3])
    assert "Anular 3…" in opciones_de(tabla, 1)                          # el menú es para las tres marcadas
    assert "Anular…" in opciones_de(tabla, 5) and len(pagina.lista.elegidas()) == 3


def test_quitar_a_una_no_toca_a_las_marcadas(base, app, monkeypatch):
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    ids = [p["id"] for p in pagina._inscritos]
    pagina.inscritos.marcar(ids[:3])
    monkeypatch.setattr(pantalla_grupos, "pedir_texto", lambda *a, **k: "Se inscribió por error")
    opciones_de(pagina.inscritos, 5)["Quitar del grupo…"].trigger()
    QTest.qWait(20)
    quedan = {p["id"] for p in grupos.inscritos(base, pagina.elegido().id)}
    assert set(ids) - quedan == {ids[5]}


def test_menu_de_un_programa(base, app, monkeypatch):
    from cmc.datos import programas
    from cmc.pantallas.programas import PaginaProgramas

    ventana, abiertos = VentanaPrincipal(base), []
    monkeypatch.setattr(PaginaProgramas, "_abrir_dialogo", lambda s, p: abiertos.append(p.nombre))
    uno, otro = programas.de_este_equipo(base)
    ventana.menu_de_programa(otro).actions()[0].trigger()
    QTest.qWait(20)
    assert abiertos == [otro.nombre]
    ventana.menu_de_programa(otro).actions()[1].trigger()
    QTest.qWait(20)
    assert [p.id for p in programas.de_este_equipo(base)] == [uno.id]


# --- Un solo documento ---


def test_planillas_en_un_solo_excel(base, app, monkeypatch):
    monkeypatch.setattr("cmc.documentos.planilla.EN_LA_PRIMERA", 25)  # para que un grupo ocupe dos hojas
    pagina = PaginaPlanilla(base)
    pagina.al_mostrar()
    pagina.tabla.marcar([grupo(base, c).id for c in ("L1", "M1", "V3")])
    monkeypatch.setattr(pantalla_planilla, "desplegar", lambda _, pares: pares[0][1]())
    pagina._crear.click()
    creado, = pagina.documentos.elegidos()
    assert creado.archivo.name == "Planilla L1, M1, V3 2027-02 v1.xlsx"
    assert pagina.tabla.item(0, 3).text() == pagina.tabla.item(3, 3).text() == "Creada, junto con otros grupos"
    p = Paquete(creado.archivo)
    libro = p.leer("xl/workbook.xml")
    assert [h.get("name") for h in libro.iter("{*}sheet")] == ["L1", "L1 (2)", "M1", "V3"]
    hoja = lambda n: p.leer(f"xl/worksheets/{n}.xml")  # noqa: E731
    pies = [hoja(n).findtext(".//{*}oddFooter") for n in ("sheet1", "hojaCmc0x2", "hojaCmc1x1", "hojaCmc2x1")]
    assert [re.sub(".*Hoja", "Hoja", pie) for pie in pies] == ["Hoja 1 de 2", "Hoja 2 de 2", "Hoja 1 de 1", "Hoja 1 de 1"]
    assert all(pie.startswith("&R") for pie in pies)
    # Cada grupo lleva su logo y sus firmas, y todas las partes están declaradas.
    dibujos = [n for n in p.partes if re.fullmatch(r"xl/drawings/[^/]+\.xml", n)]
    tipos = {e.get("PartName") for e in p.leer("[Content_Types].xml")}
    assert len(dibujos) == 3 and all(f"/{d}" in tipos for d in dibujos)
    # Si ese archivo se edita, avisa por cada grupo que contiene.
    creado.archivo.write_bytes(b"editado")
    pagina.al_mostrar()
    assert all(pagina._ultimas()[c].editado for c in ("L1", "M1", "V3"))


def test_nombres_de_hoja_que_excel_admite():
    from cmc.documentos.planilla import nombre_de_hoja

    usados = set()
    nombres = [nombre_de_hoja(n, usados) for n in ("A/B: 'x'", "A/B: 'X'", "Grupo con un nombre demasiado largo", "")]
    assert len({n.lower() for n in nombres}) == 4 and all(len(n) <= 27 and not re.search(r"[\[\]:*?/\\']", n) for n in nombres)


def hacer_pdf(ruta, paginas, horizontal=False):
    import pypdfium2

    d = pypdfium2.PdfDocument.new()
    for _ in range(paginas):
        d.new_page(*((792, 612) if horizontal else (612, 792)))
    d.save(ruta)
    d.close()


def contar_paginas(ruta):
    import pypdfium2

    with pypdfium2.PdfDocument(ruta) as d:
        return len(d)


def test_un_solo_pdf(base, app, monkeypatch):
    for codigo in ("L1", "M1", "V3"):
        emitir.emitir_planilla(base, grupo(base, codigo), 2027, 2)
    monkeypatch.setattr(piezas.pdf, "convertir", lambda origen, destino: hacer_pdf(destino, 2 if "L1" in origen.name else 1))
    avisos = []
    monkeypatch.setattr(piezas, "desplegar", lambda _, pares: pares[0][1]())
    monkeypatch.setattr(piezas, "avisar", lambda *a, **k: avisos.append(a))
    documentos = piezas.DocumentosDelMes(base, "planilla", "Crear planilla", print)
    documentos.mostrar_mes(2027, 2, elegir=3)
    documentos._pdf.click()
    esperar(lambda: documentos.tabla.rowCount() == 4 or avisos)
    assert not avisos
    unido = documentos.elegidos()[0].archivo
    assert unido.name == "Planillas L1, M1, V3 2027-02.pdf" and contar_paginas(unido) == 4 and not avisos
    assert [a.name for a in unido.parent.glob("*.pdf")] == [unido.name]       # no quedan los de paso

    # Si uno falla, no se entrega un documento incompleto.
    def falla(origen, destino):
        if "M1" in origen.name:
            raise pdf.NoSePudoConvertir("x")
        hacer_pdf(destino, 1)

    unido.unlink()
    documentos.mostrar_mes(2027, 2, elegir=3)
    monkeypatch.setattr(piezas.pdf, "convertir", falla)
    documentos._pdf.click()
    esperar(lambda: avisos)
    assert not unido.exists() and "M1" in avisos[0][2]


# --- Imprimir ---


def test_imprimir_documentos_y_listas(app, tmp_path):
    import pypdfium2

    hacer_pdf(tmp_path / "a.pdf", 2, horizontal=True)
    hacer_pdf(tmp_path / "b.pdf", 1)
    abiertos = [pypdfium2.PdfDocument(tmp_path / n) for n in ("a.pdf", "b.pdf")]
    impresora = QPrinter(QPrinter.PrinterMode.HighResolution)
    impresora.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    impresora.setOutputFileName(str(tmp_path / "salida.pdf"))
    imprimir.pintar_paginas(impresora, [p for d in abiertos for p in d], False)
    with pypdfium2.PdfDocument(tmp_path / "salida.pdf") as salida:
        medidas = [tuple(round(m) for m in pagina.get_size()) for pagina in salida]
    assert medidas == [(792, 612), (792, 612), (612, 792)]                    # cada página con su orientación
    for uno in abiertos:
        uno.close()

    documento = imprimir.documento_de_lista("Grupo <L1>", "Prueba", ["Nombre", "Teléfono"], [[f"Persona & {n}", ""] for n in range(90)])
    assert "Teléfono" not in documento.toPlainText() and "Persona & 89" in documento.toPlainText()  # sin columnas vacías
    otra = QPrinter(QPrinter.PrinterMode.HighResolution)
    otra.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    otra.setOutputFileName(str(tmp_path / "lista.pdf"))
    imprimir.pintar_lista(otra, documento)
    assert contar_paginas(tmp_path / "lista.pdf") >= 2


def test_sin_impresora_lo_dice(base, app, monkeypatch):
    avisos = []
    monkeypatch.setattr(imprimir.QPrinterInfo, "availablePrinterNames", staticmethod(lambda: []))
    monkeypatch.setattr(imprimir, "avisar", lambda *a, **k: avisos.append(a[2]))
    respuestas = iter([True, False])   # al no imprimir, regresa a elegir los datos
    monkeypatch.setattr("cmc.pantallas.listas.DialogoLista.exec", lambda ventana: next(respuestas))
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    pagina._imprimir.click()
    assert avisos == ["No se encontró ninguna impresora en este equipo."]


def test_la_vista_previa_muestra_todas_las_paginas(app):
    documento = imprimir.documento_de_lista("Lista", "", ["Nombre"], [[f"Persona {n}"] for n in range(120)])
    ventana = imprimir.DialogoImprimir(None, "Lista", lambda i, _: imprimir.pintar_lista(i, documento))
    ventana.show()
    esperar(lambda: ventana.vista.pageCount() > 1)
    assert ventana.vista.pageCount() >= 2 and "páginas" in ventana._cuantas.text()
    ventana.close()


# --- Ortografía: dejarla así ---


@pytest.fixture
def revisor(base):
    uno = corrector(base)
    uno.esperar()
    return uno


def test_dejar_asi_y_volver_a_escribir(revisor, app):
    campo = Campo("", revisa=NOMBRES)
    campo.show()
    QTest.keyClicks(campo, "Maria Perez ")
    campo.subrayar()
    assert campo.marcadas == [(0, 5), (6, 5)]
    {a.text(): a for a in campo.menu_en(2).actions()}["Dejar «Maria» así"].trigger()
    assert campo.marcadas == [(6, 5)]
    guardado = Campo("Maria", revisa=NOMBRES)        # donde ya estaba escrita no vuelve a señalarse
    guardado.subrayar()
    assert guardado.marcadas == []
    campo.setCursorPosition(5)
    QTest.keyClick(campo, Qt.Key.Key_Backspace)
    QTest.keyClicks(campo, "a")
    campo.setCursorPosition(12)
    campo.subrayar()
    assert campo.marcadas == [(0, 5), (6, 5)]        # se volvió a escribir: se señala otra vez
    {a.text(): a for a in campo.menu_en(2).actions()}["Agregar «Maria» al diccionario"].trigger()
    campo.clear()
    QTest.keyClicks(campo, "Maria ")
    campo.subrayar()
    assert campo.marcadas == []                      # en el diccionario ya no se señala
    campo.close()


def test_dejar_asi_al_redactar(base, revisor, app):
    texto = Redaccion(base)
    texto.show()
    QTest.keyClicks(texto, "orarrio ")
    cursor = texto.textCursor()
    cursor.setPosition(3)
    {a.text(): a for a in texto.menu_en(cursor).actions()}["Dejar «orarrio» así"].trigger()
    assert revisor.errores("orarrio") == [] and "orarrio" not in texto._escritas
    QTest.keyClicks(texto, "orarrio ")
    assert "orarrio" in texto._escritas and revisor.errores("orarrio", escritas=texto._escritas)
    texto.close()


def test_la_planilla_ya_no_borra_nombres(base, app):
    assert not [b for b in PaginaPlanilla(base).findChildren(QPushButton) if "Borrar" in b.text()]


def test_marcar_en_grupos_no_ensancha_la_pantalla(base, app):
    """Con todos marcados, el botón «Quitar a 30 del grupo…» es más largo y debe caber en la ventana más pequeña."""
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    pagina.show()
    pagina.resize(1160 - 250, 780)
    pagina.inscritos.marcar_visibles()
    QTest.qWait(50)
    assert "Quitar a" in pagina._quitar.text()
    assert pagina.horizontalScrollBar().maximum() == 0

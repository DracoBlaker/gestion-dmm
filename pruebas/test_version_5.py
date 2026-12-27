"""Lo que se pidió después de probar la 0.4.0."""

import sqlite3
from datetime import date

import pytest
from cmc.datos import consultas, filtros, grupos, personas, programas
from cmc.datos.base import CARPETA_ESQUEMA, BaseDeDatos
from cmc.documentos.paquete import Paquete
from cmc.pantallas import acciones, ayudas, piezas
from cmc.pantallas import grupos as pantalla_grupos
from cmc.pantallas import planilla as pantalla_planilla
from cmc.pantallas.controles import TablaMarcable
from cmc.pantallas.escritura import Campo
from cmc.pantallas.filtros import BarraDeFiltros
from cmc.pantallas.grupos import EN_OTROS, DialogoGrupo, PaginaGrupos
from cmc.pantallas.inscribir import DialogoInscribir
from cmc.pantallas.personas import PaginaPersonas
from cmc.pantallas.planilla import PaginaPlanilla
from cmc.pantallas.programas import DialogoPrograma
from cmc.pantallas.resumen import PaginaResumen
from cmc.reglas.requisitos import Parametros
from cmc.tareas import emitir
from cmc.tareas.ortografia import NOMBRES, TEXTO, corrector
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

HOY = date(2027, 2, 1)
IZQUIERDO, SHIFT, NADA = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.NoModifier


def grupo(base, codigo):
    return next(g for g in consultas.grupos(base, 2027) if g.codigo == codigo)


def crear(base, nombre, nacimiento="2009-05-01", **datos):
    return personas.guardar(base, None, {"nombres": nombre, "apellidos": "Zeta", "nacimiento": nacimiento, **datos}, {})


# --- Elegir a varios ---


@pytest.fixture
def lista(app):
    una = TablaMarcable(["Nombre", "Dato"])
    una.poner(list("abcdefgh"), ((letra, "x") for letra in "abcdefgh"), {"d"})
    una.resize(400, 34 * 8 + 60)
    una.show()
    yield una
    una.close()


def en_fila(tabla, fila) -> QPoint:
    return QPoint(20, tabla.rowViewportPosition(fila) + 10)


def test_arrastrar_marca_el_tramo_y_lo_ajusta_al_volver(lista):
    vista = lista.viewport()
    QTest.mousePress(vista, IZQUIERDO, NADA, en_fila(lista, 1))
    for fila in (2, 3, 4, 5):
        QTest.mouseMove(vista, en_fila(lista, fila))
    assert lista.marcadas == set("bcef")                 # la bloqueada no se marca
    QTest.mouseMove(vista, en_fila(lista, 2))            # si se regresa, suelta las que sobran
    assert lista.marcadas == set("bc")
    QTest.mouseRelease(vista, IZQUIERDO, NADA, en_fila(lista, 2))
    QTest.mouseMove(vista, en_fila(lista, 7))            # sin el botón presionado no hace nada
    assert lista.marcadas == set("bc")
    # Si la primera ya estaba marcada, el tramo se desmarca.
    QTest.mousePress(vista, IZQUIERDO, NADA, en_fila(lista, 2))
    QTest.mouseMove(vista, en_fila(lista, 1))
    QTest.mouseRelease(vista, IZQUIERDO, NADA, en_fila(lista, 1))
    assert lista.marcadas == set()


def test_shift_y_teclado(lista):
    vista = lista.viewport()
    QTest.mouseClick(vista, IZQUIERDO, NADA, en_fila(lista, 7))
    QTest.mouseClick(vista, IZQUIERDO, NADA, en_fila(lista, 0))
    QTest.mouseClick(vista, IZQUIERDO, SHIFT, en_fila(lista, 4))
    assert lista.marcadas == set("abceh")                # lo que ya estaba marcado sigue
    QTest.mouseClick(vista, IZQUIERDO, SHIFT, en_fila(lista, 1))
    assert lista.marcadas == set("abh")                  # el tramo sale siempre de la primera
    QTest.keyClick(lista, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert lista.marcadas == set("abcefgh")
    lista.setCurrentCell(5, 0)
    QTest.keyClick(lista, Qt.Key.Key_Space)
    assert "f" not in lista.marcadas


# --- Filtros ---


def test_varias_opciones_de_un_filtro_y_varios_filtros(base):
    crear(base, "Una", "2009-01-01", sexo="F", municipio="Ipala", etnia="Xinca", en_grupo_whatsapp=1)
    crear(base, "Dos", "1990-01-01", sexo="M", municipio="Olopa")
    crear(base, "Tres", None, sexo="F")
    todas = personas.buscar(base)
    nombres = lambda **f: {p.nombre for p in filtros.aplicar(todas, f, "nombre", HOY) if "Zeta" in p.nombre}  # noqa: E731
    assert nombres(municipio=["Ipala", "Olopa"]) == {"Zeta, Una", "Zeta, Dos"}      # una u otra
    assert nombres(municipio=["Ipala", "Olopa"], sexo=["F"]) == {"Zeta, Una"}       # y además esto
    assert nombres(edad=["", (30, 59)]) == {"Zeta, Tres", "Zeta, Dos"}
    assert nombres(falta=["nacimiento"]) == {"Zeta, Tres"} and nombres(whatsapp=[True]) == {"Zeta, Una"}
    assert nombres(etnia=["Xinca"]) == {"Zeta, Una"} and len(nombres(situacion=["sin"])) == 3
    recientes = filtros.aplicar(todas, {"registrada": [0]}, "nombre", date.today())
    assert {"Zeta, Una", "Zeta, Dos", "Zeta, Tres"} <= {p.nombre for p in recientes}
    # Todas las opciones de todos los filtros funcionan con cualquier persona.
    for clave, clase in filtros.FILTROS.items():
        for _, valor in clase.opciones(base):
            filtros.aplicar(todas, {clave: [valor]}, "nombre", HOY)


def test_la_barra_es_compacta_y_dice_lo_elegido(base, app):
    barra = BarraDeFiltros(base)
    barra.resize(1200, 100)
    barra.show()
    app.processEvents()
    assert barra.heightForWidth(1200) <= 100             # cerrado: el buscador y un renglón
    barra.renglon.abrir.setChecked(True)
    app.processEvents()
    sexo, etnia = barra.filtros["sexo"], barra.filtros["etnia"]
    assert sexo.isVisible() and sexo.quitar.isHidden() and etnia.isHidden() and barra.quitar.isHidden()
    avisos = []
    barra.cambio.connect(lambda: avisos.append(1))
    menu = QMenu()
    sexo.llenar_menu(menu)
    menu.actions()[1].trigger()
    assert barra.elegidos == {"sexo": ["F"]} and "Sexo: Mujeres" in sexo.boton.text() and avisos
    menu.actions()[2].trigger()
    assert "Mujeres y 1 más" in sexo.boton.text() and not sexo.quitar.isHidden() and not barra.quitar.isHidden()
    mas = QMenu()
    barra.llenar_mas(mas)
    assert "Etnia" in [a.text() for a in mas.actions()] and "Sexo" not in [a.text() for a in mas.actions()]
    etnia.elegir("Maya")
    assert etnia.isVisible()                             # aparece al usarlo
    sexo.quitar.click()
    assert barra.elegidos == {"etnia": ["Maya"]}
    barra.quitar.click()
    assert barra.elegidos == {} and etnia.isHidden() and len(barra.buscar()) == 222
    barra.close()


# --- Varios grupos ---


def test_una_persona_en_varios_grupos(base, app, monkeypatch):
    ana = crear(base, "Ana")
    l1, m1 = grupo(base, "L1"), grupo(base, "M1")
    grupos.inscribir(base, ana, l1.id, HOY)
    preguntas = []

    def preguntar(padre, titulo, mensaje, opciones, *a, **k):
        preguntas.append(mensaje)
        return list(opciones)[0]

    monkeypatch.setattr(acciones, "preguntar", preguntar)
    assert acciones.inscribir(None, base, ana, m1.id) and "L1" in preguntas[0]
    esta = next(p for p in grupos.inscritos(base, m1.id) if p["id"] == ana)
    assert esta["ademas"] == "L1" and ana in {p["id"] for p in grupos.inscritos(base, l1.id)}
    # La cuenta general no la repite; cada planilla sí la lleva.
    assert consultas.contar_alumnos(base, date(2027, 2, 1), date(2027, 2, 28)) == 223
    persona = next(p for p in personas.buscar(base, "zeta"))
    assert persona.en_varios and persona.grupos == "L1, M1"
    assert [p.id for p in filtros.aplicar(personas.buscar(base), {"situacion": ["varios"]}, "nombre", HOY)] == [ana]
    # En «Grupos» aparece una columna, solo cuando alguien está en varios.
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    fila = pagina.inscritos._claves.index(ana)
    assert not pagina.inscritos.isColumnHidden(EN_OTROS) and pagina.inscritos.item(fila, EN_OTROS).text() == "M1"
    pagina.tabla.selectRow(1)
    assert pagina.inscritos.isColumnHidden(EN_OTROS)
    # Quitarla de uno no toca el otro.
    grupos.quitar(base, ana, m1.id, "Error")
    assert ana in {p["id"] for p in grupos.inscritos(base, l1.id)}
    # Cambiar a otro termina los demás.
    grupos.inscribir(base, ana, m1.id, HOY)
    grupos.cambiar_de_grupo(base, ana, grupo(base, "V1").id, date(2027, 3, 1))
    assert next(iter(personas.buscar(base, "zeta"))).grupos == "V1"
    with pytest.raises(grupos.YaInscrita):
        grupos.cambiar_de_grupo(base, ana, grupo(base, "V1").id, date(2027, 3, 1))
    assert base.esta_sana()


def test_al_inscribir_varias_se_puede_dejar_fuera_a_las_de_otro_grupo(base, monkeypatch):
    ana, luis = crear(base, "Ana"), crear(base, "Luis")
    grupos.inscribir(base, ana, grupo(base, "L1").id, HOY)
    monkeypatch.setattr(acciones, "preguntar", lambda *a, **k: "")
    assert acciones.inscribir_varias(None, base, [ana, luis], grupo(base, "M1")) == (1, 1)
    assert next(p for p in personas.buscar(base, "zeta") if p.id == ana).grupos == "L1"


# --- Cupo opcional ---


def test_el_cupo_es_opcional(base, app, monkeypatch):
    assert Parametros().cupo is None and Parametros.de_texto('{"cupo": 20}').cupo == 20
    programa = DialogoPrograma(None, base, programas.leer(base))
    assert programa.con_cupo.isChecked() and programa.cupo.value() == 30
    programa.con_cupo.setChecked(False)
    assert programa.parametros().cupo is None and not programa.cupo.isEnabled()

    g = grupo(base, "L1")
    dialogo = DialogoGrupo(None, base, 2027, g)
    assert dialogo.con_cupo.isChecked()
    dialogo.con_cupo.setChecked(False)
    dialogo.guardar()
    assert grupo(base, "L1").cupo is None
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    assert pagina.tabla.item(0, 6).text() == "30" and pagina.tabla.item(1, 6).text().endswith("de 30")
    monkeypatch.setattr(pantalla_grupos, "confirmar", lambda *a, **k: pytest.fail("no hay cupo que superar"))
    pagina.inscribir([crear(base, "Ana")])
    assert len(grupos.inscritos(base, g.id)) == 31
    resumen = PaginaResumen(base)
    resumen.al_mostrar()
    assert resumen._tabla.item(0, 5).text() == "Sin límite"


def test_al_actualizar_cada_grupo_conserva_su_cupo(tmp_path):
    vieja = tmp_path / "esquema"
    vieja.mkdir()
    for archivo in CARPETA_ESQUEMA.glob("00[1-4]_*.sql"):
        (vieja / archivo.name).write_text(archivo.read_text(encoding="utf-8"), encoding="utf-8")
    base = BaseDeDatos(tmp_path / "cmc.db")
    base.actualizar_esquema(vieja)
    oficina = base.insertar("oficina", nombre="O", nombre_corto="O")
    con, sin = (base.insertar("programa", nombre=n, oficina_id=oficina, herramientas=h)
                for n, h in (("Con", "grupos,cupos"), ("Sin", "grupos")))
    periodo = base.insertar("periodo", nombre="P", anio=2027, inicio="2027-01-01", fin="2027-12-31")
    base.insertar("grupo", periodo_id=periodo, programa_id=con, codigo="A", nombre_curso="C", nivel="Único",
                  dia_semana=0, hora_inicio="08:00", hora_fin="10:00", lugar="X", cupo=17)
    base.actualizar_esquema()
    assert base.fila("SELECT cupo FROM grupo")[0] == 17 and base.esta_sana()
    cupos = {p.nombre: p.parametros.cupo for p in programas.todos(base)}
    assert cupos == {"Con": 30, "Sin": None} and con != sin
    base.ejecutar("UPDATE grupo SET cupo = NULL")
    with pytest.raises(sqlite3.IntegrityError):
        base.ejecutar("UPDATE grupo SET cupo = 0")
    base.cerrar()


# --- Planillas ---


def test_planillas_de_varios_grupos(base, app, monkeypatch):
    pagina = PaginaPlanilla(base)
    pagina.al_mostrar()
    tres = [grupo(base, c) for c in ("L1", "M1", "V3")]
    pagina.tabla.marcar([g.id for g in tres])
    assert pagina._crear.text() == "Generar 3 planillas  ▾"
    maneras = []
    monkeypatch.setattr(pantalla_planilla, "desplegar", lambda _, pares: (maneras.append([n for n, _ in pares]), pares[-1][1]()))
    pagina._crear.click()
    creados = pagina.documentos.elegidos()
    assert {d.referencia for d in creados} == {f"{g.codigo} 2027-02" for g in tres}   # quedan elegidas para el PDF
    assert maneras == [["Un solo documento con los 3 grupos", "Un archivo por grupo"]]
    assert pagina.documentos._pdf.text() == "Crear PDF  ▾" and pagina.tabla.marcadas == set()
    assert pagina.tabla.item(0, 3).text() == "Creada (versión 1)"

    # Si una se editó en Excel, se puede crear solo las demás.
    next(d for d in creados if d.referencia.startswith("M1")).archivo.write_bytes(b"editada")
    pagina.al_mostrar()
    monkeypatch.setattr(pantalla_planilla, "preguntar", lambda *a, **k: list(a[3])[1])
    pagina.tabla.marcar([g.id for g in tres])
    pagina._crear.click()
    versiones = {d.referencia[:2]: d.version for d in reversed(pagina.documentos.todos)}
    assert versiones == {"L1": 2, "M1": 1, "V3": 2}

    # Un grupo sin clases en el mes no se puede marcar.
    pagina._mes._mes.setCurrentIndex(11)
    pagina.tabla.marcar_visibles()
    assert pagina.tabla.marcadas == set() and pagina.tabla.item(0, 3).text() == "Sin clases en este mes"


def test_varios_pdf_se_crean_uno_por_uno(base, app, monkeypatch):
    for codigo in ("L1", "M1"):
        emitir.emitir_planilla(base, grupo(base, codigo), 2027, 2)
    monkeypatch.setattr(piezas.pdf, "convertir", lambda origen, destino: destino.write_bytes(b"pdf"))
    monkeypatch.setattr(piezas, "desplegar", lambda _, pares: pares[-1][1]())
    lista = piezas.DocumentosDelMes(base, "planilla", "Crear planilla", print)
    lista.mostrar_mes(2027, 2, elegir=2)
    lista._pdf.click()
    for _ in range(200):
        QTest.qWait(10)
        if lista.tabla.rowCount() == 4:
            break
    # Quedan en la lista, elegidos, para abrirlos o imprimirlos desde ahí.
    assert [d.es_pdf for d in lista.elegidos()] == [True, True] and len(lista.todos) == 2
    assert {lista.tabla.item(n, 1).text() for n in range(4)} == {"PDF", "Excel"} and lista._abrir.isEnabled()


@pytest.mark.parametrize("cuantos, hojas, en_la_ultima", [(25, 1, 25), (35, 1, 35), (36, 2, 25), (80, 2, 45), (81, 3, 25)])
def test_hojas_de_continuacion(base, tmp_path, cuantos, hojas, en_la_ultima):
    from cmc import rutas
    from cmc.documentos.planilla import DatosDePlanilla, LineaDePlanilla, llenar_planilla

    lineas = [LineaDePlanilla(f"Prueba, {n}", 15, "MF"[n % 2], 25, "Guatemalteca", "Maya") for n in range(cuantos)]
    datos = DatosDePlanilla("Curso", "Único", "Lugar", "Lunes", "8:00 a 10:00", "Febrero", 2027, True, False, 4, 4,
                            "8 horas", "", "", "Encargada", "Directora", lineas, "Mun", "Dep", "Resp", "L1")
    destino = tmp_path / "p.xlsx"
    assert llenar_planilla(rutas.carpeta_de_plantillas() / "planilla.xlsx", destino, datos) == hojas
    p = Paquete(destino)
    ultima = "xl/worksheets/sheet1.xml" if hojas == 1 else f"xl/worksheets/hojaCmc0x{hojas}.xml"
    raiz = p.leer(ultima)
    numeradas = [c.findtext("{*}v") for f in raiz.iter("{*}row") if int(f.get("r")) >= 10
                 for c in f if c.get("r").startswith("A") and c.findtext("{*}v")]
    assert len(numeradas) == en_la_ultima and int(numeradas[-1]) >= cuantos
    nombres = [c for h in range(1, hojas + 1) for c in p.leer(
        "xl/worksheets/sheet1.xml" if h == 1 else f"xl/worksheets/hojaCmc0x{h}.xml").iter("{*}t")
        if (c.text or "").startswith("Prueba, ")]
    assert len(nombres) == cuantos


# --- Ortografía en los campos ---


@pytest.fixture
def revisor(base):
    uno = corrector(base)
    uno.esperar()
    return uno


def test_nombres_sin_tilde_o_sin_mayuscula(revisor):
    mal = lambda t: [t[i:i + n] for i, n in revisor.errores(t, NOMBRES)]  # noqa: E731
    assert mal("Maria José garcia de los Ángeles") == ["Maria", "garcia"]
    assert mal("Zoila Kimberly Xajil MARIA") == []       # un nombre poco común no es una falta
    assert revisor.sugerir("garcia", NOMBRES) == ["García"] and revisor.sugerir("juan", NOMBRES) == ["Juan"]
    revisor.agregar("Maria")                             # así está en su documento
    assert mal("Maria") == []
    # Al redactar también se revisa la tilde de los nombres, y los lugares conocidos no se marcan.
    faltas = lambda t: [t[i:i + n] for i, n in revisor.errores(t, TEXTO)]  # noqa: E731
    assert faltas("Asistió Sebastian de Quezaltepeque") == ["Sebastian"] and faltas("Esquipulas es sede") == []


def test_un_campo_subraya_y_corrige(revisor, app):
    campo = Campo("Taller de barberia", revisa=TEXTO)
    campo.subrayar()
    assert campo.marcadas == [(10, 8)] and campo.text() == "Taller de barberia"
    opciones = {a.text(): a for a in campo.menu_en(12).actions()}
    opciones["Cambiar por «barbería»"].trigger()
    assert campo.text() == "Taller de barbería" and campo.marcadas == []
    campo.undo()
    assert campo.text() == "Taller de barberia"
    libre = Campo("barberia")                            # sin «revisa» no se marca nada
    menu = libre.menu_en(2)
    assert not any("Cambiar por" in a.text() for a in menu.actions())


# --- Explicaciones ---


def test_la_explicacion_aparece_una_vez_y_se_puede_volver_a_ver(base, app):
    pagina = PaginaPersonas(base)
    assert not pagina.explicacion.isHidden() and pagina.explicacion.boton.isHidden()
    pagina.explicacion.cerrar()
    assert pagina.explicacion.isHidden() and not pagina.explicacion.boton.isHidden()
    otra = PaginaPersonas(base)
    assert otra.explicacion.isHidden()
    otra.explicacion.boton.click()
    assert not otra.explicacion.isHidden()
    base.responsable_id = "otra persona"                 # quien llega nuevo también la ve
    assert not PaginaPersonas(base).explicacion.isHidden()


def test_el_interrogante_explica_y_se_quita(base, app):
    dialogo = DialogoGrupo(None, base, 2027, None)
    dialogo.show()
    uno = next(i for i in dialogo.findChildren(piezas.Interrogante) if i.explicacion == ayudas.DATOS["cupo"])
    uno.click()
    assert uno.globo.isVisible()
    uno.globo.close()
    dialogo.close()


def test_personas_en_lista_se_eligen_varias(base, app):
    pagina = PaginaPersonas(base)
    pagina.al_mostrar()
    tabla = pagina.lista.tabla
    tabla.selectRow(0)
    QTest.mouseClick(tabla.viewport(), IZQUIERDO, SHIFT, QPoint(20, tabla.rowViewportPosition(4) + 8))
    assert len(pagina.lista.elegidas()) == 5
    pagina.lista._vistas = None
    pagina.lista.buscar()
    assert len(pagina.lista.elegidas()) == 5             # al actualizar la lista no se pierde lo elegido


def test_inscribir_senala_a_quien_ya_esta_en_otro_grupo(base, app):
    ventana = DialogoInscribir(None, base, grupo(base, "M1"), 2027)
    de_l1 = grupos.inscritos(base, grupo(base, "L1").id)[0]["id"]
    assert "Ya está en otro grupo" in ventana.tabla.item(ventana.tabla._claves.index(de_l1), 2).text()


def test_marcar_en_grupos_no_ensancha_la_pagina(base, app):
    pagina = PaginaGrupos(base)
    pagina.resize(880, 720)  # lo que queda a la derecha del menú en la ventana más pequeña
    pagina.al_mostrar()
    pagina.show()
    pagina.inscritos.marcar_visibles()
    app.processEvents()
    assert "30" in pagina._quitar.text() and pagina.horizontalScrollBar().maximum() == 0
    pagina.close()

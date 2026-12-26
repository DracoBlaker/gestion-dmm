"""El orden de SIREEX. Los nombres son inventados y cada lista ya está en el orden correcto."""

import pytest
from cmc.datos import grupos
from cmc.pantallas.grupos import CODIGO, COMO_SIREEX, PaginaGrupos
from cmc.reglas.sireex import clave

CASOS = {
    "tilde después de la Z": [("ANA", "LEIVA SOTO"), ("ANA", "LUNA SOTO"), ("ANA", "LÁZARO SOTO"), ("ANA", "LÓPEZ SOTO")],
    "con y sin tilde son distintos": [("ZOILA", "PEREZ SOTO"), ("ANA", "PINTO SOTO"), ("ANA", "PÉREZ SOTO")],
    "tilde en el segundo apellido": [("ZOILA", "SOTO CORTEZ"), ("ANA", "SOTO CORTÉZ")],
    "tilde en el nombre": [("ZOILA", "SOTO DÍAZ"), ("ÁNGEL", "SOTO DÍAZ")],
    "sin segundo apellido, al final": [("ZOILA", "SOTO ALBA"), ("ZOILA", "SOTO ZEPEDA"), ("ANA", "SOTO"), ("ANA", "SOTOMAYOR ALBA")],
    "apellido compuesto": [("ANA", "DE LA CRUZ ZEPEDA"), ("ANA", "DE PAZ ALBA"), ("ANA", "DEL CID ALBA"), ("ANA", "DUARTE ALBA")],
    "minúsculas y espacios de más": [("Ana", " soto  alba"), ("BEA", "SOTO ALBA")],
}


@pytest.mark.parametrize("caso", CASOS)
def test_orden(caso):
    assert sorted(reversed(CASOS[caso]), key=lambda p: clave(*p)) == CASOS[caso]


def test_opcion_en_la_lista_del_grupo(base, app, monkeypatch):
    pagina = PaginaGrupos(base)
    pagina.al_mostrar()
    assert pagina.inscritos.isColumnHidden(CODIGO)       # el orden de siempre queda igual
    pagina.orden.setCurrentIndex(pagina.orden.findData(COMO_SIREEX))
    assert not pagina.inscritos.isColumnHidden(CODIGO)
    lista = grupos.inscritos(base, pagina.elegido().id)
    esperado = [p["nombre"] for p in sorted(lista, key=lambda p: clave(p["nombres"], p["apellidos"]))]
    assert [pagina.inscritos.item(n, 0).text() for n in range(len(lista))] == esperado
    respuestas = iter([True, False])   # al no imprimir, regresa a elegir los datos
    monkeypatch.setattr("cmc.pantallas.listas.DialogoLista.exec", lambda ventana: next(respuestas))
    impresas = []
    monkeypatch.setattr("cmc.pantallas.imprimir.imprimir_secciones", lambda _p, _t, secciones, *_: impresas.extend(secciones))
    pagina._al_imprimir()
    (_, _, columnas, filas), = impresas
    assert "Código MINEDUC" in columnas and [f[0] for f in filas] == esperado and len(filas[0]) == len(columnas)

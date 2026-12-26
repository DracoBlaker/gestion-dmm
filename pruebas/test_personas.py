from datetime import date

import pytest
from cmc.datos import consultas, grupos, personas, responsables
from cmc.reglas.personas import (
    CUI, EXTRANJERO, MINEDUC, Coincidencia, DatosPersona, comparar, cui_correcto, nombres_parecidos, revisar,
)

HOY = date(2027, 2, 1)
NACIO = date(2010, 3, 5)
DPI, OTRO_DPI = "1234567890101", "2345678920101"


def persona(nombres="Ana Lucía", apellidos="Ejemplo Prueba", nacimiento=NACIO, **documentos):
    return DatosPersona(nombres, apellidos, nacimiento, documentos)


# Los cinco casos del diseño.
@pytest.mark.parametrize("otra, caso", [
    (persona(CUI="1234 56789 0101"), Coincidencia.MISMA),
    (persona(nacimiento=None, CUI=DPI), Coincidencia.MISMA),
    (persona("Carlos", "Distinto Total", CUI=DPI), Coincidencia.DOCUMENTO_AJENO),
    (persona(nacimiento=date(2011, 3, 5), CUI=DPI), Coincidencia.DOCUMENTO_AJENO),
    (persona(CUI=OTRO_DPI, MINEDUC="C123ABC"), Coincidencia.CODIGO_AJENO),
    (persona(CUI=OTRO_DPI), Coincidencia.POSIBLE),
    (persona(), Coincidencia.POSIBLE),
    (persona("Ana Lucia", "Ejemplo", nacimiento=None), Coincidencia.NOMBRE),
    (persona("Carlos", "Distinto Total"), None),
])
def test_cinco_tipos_de_coincidencia(otra, caso):
    assert comparar(persona(CUI=DPI, MINEDUC="c123abc"), otra) is caso


@pytest.mark.parametrize("uno, otro, si", [
    ("José Ángel Pérez López", "perez lopez jose angel", True),
    ("María Fernanda González Ruiz", "Maria Fernanda Gonzalez", True),
    ("Kevin Estuardo Gonzales Ruiz", "Kevin Estuardo González Ruiz", True),
    ("Ana Pérez", "Ana Pérez", True),
    ("Ana Pérez", "Ana Lucía Pérez Gómez", False),       # dos palabras en común son casualidad
    ("José Ángel Pérez López", "Luis Ángel Pérez Gómez", False),
])
def test_nombres_parecidos(uno, otro, si):
    assert nombres_parecidos(uno, otro) is si


def test_digito_del_cui():
    def con_digito(ocho, lugar):
        return next((c for d in range(10) if cui_correcto(c := f"{ocho}{d}{lugar}")), None)

    bueno = con_digito("23456789", "2007")
    assert bueno
    assert not cui_correcto(bueno[:3] + str((int(bueno[3]) + 1) % 10) + bueno[4:])  # un número cambiado
    assert not cui_correcto(bueno[:-1]) and not cui_correcto(bueno[:9] + "9907")


def test_revisar_distingue_error_de_aviso():
    assert revisar(DatosPersona("", "X", date(2030, 1, 1)), HOY).errores == [
        "Faltan los nombres.", "La fecha de nacimiento es posterior a la fecha de hoy."]
    raro = revisar(DatosPersona("Ana", "Ejemplo", date(2024, 1, 1), {CUI: "123"}, "123", "", "sin arroba"), HOY)
    assert not raro.errores and len(raro.avisos) == 4
    bien = revisar(DatosPersona("Ana", "Ejemplo", NACIO, {EXTRANJERO: "E1"}, "5555-1234", "+502 5555 1234", "a@b.gt"), HOY)
    assert not bien.errores and not bien.avisos


def crear(base, nombres="Zoila", apellidos="Única Zeta", documentos=None, **datos):
    return personas.guardar(base, None, {"nombres": nombres, "apellidos": apellidos, **datos}, documentos or {})


def test_corregir_deja_historial_y_se_puede_volver(base):
    base.responsable_id = responsables.agregar(base, "Quien Registra")
    p = crear(base, telefono="55551234", documentos={CUI: DPI})
    personas.guardar(base, p, {"nombres": "Zoila  María ", "telefono": "", "comunidad_linguistica": 25}, {CUI: OTRO_DPI})
    ficha = personas.leer(base, p)
    assert (ficha["nombres"], ficha["telefono"], ficha["documentos"]) == ("Zoila María", None, {CUI: OTRO_DPI})
    cambios = {c.campo: c for c in personas.historial(base, p) if c.accion == "corregir"}
    assert (cambios["telefono"].anterior, cambios["telefono"].nuevo) == ("55551234", None)
    assert cambios["nombres"].responsable == "Quien Registra"

    for campo in ("telefono", "nombres"):
        personas.volver_a(base, cambios[campo])
    numero = next(c for c in personas.historial(base, p) if c.campo == "numero" and c.anterior == DPI)
    personas.volver_a(base, numero)
    ficha = personas.leer(base, p)
    assert (ficha["nombres"], ficha["telefono"], ficha["documentos"]) == ("Zoila", "55551234", {CUI: DPI})


def test_guardar_sin_cambios_no_ensucia_el_historial(base):
    p = crear(base, documentos={CUI: DPI})
    antes = len(personas.historial(base, p))
    personas.guardar(base, p, {"nombres": "Zoila", "apellidos": "Única Zeta"}, {CUI: DPI, MINEDUC: ""})
    assert len(personas.historial(base, p)) == antes


def test_buscar(base):
    p = crear(base, documentos={CUI: DPI})
    for texto in ("unica zoila", "ZETA", "7890101", "1234 56789"):
        assert [e.id for e in personas.buscar(base, texto)] == [p]
    assert len(personas.buscar(base)) == 223
    personas.anular(base, p, "Prueba")
    assert personas.buscar(base, "zeta") == []
    assert personas.buscar(base, "zeta", con_anuladas=True)[0].anulada
    personas.reactivar(base, p)
    assert len(personas.buscar(base, "zeta")) == 1


def test_parecidas_ignora_a_la_misma_ficha(base):
    p = crear(base, nacimiento=NACIO.isoformat(), documentos={CUI: DPI})
    datos = DatosPersona("Zoila", "Única Zeta", NACIO, {CUI: DPI})
    assert [(x.id, x.caso) for x in personas.parecidas(base, datos)] == [(p, Coincidencia.MISMA)]
    assert personas.parecidas(base, datos, sin_contar=p) == []


def test_unir_y_deshacer(base):
    repetida = base.fila("SELECT persona_id FROM inscripcion LIMIT 1")[0]
    personas.guardar(base, repetida, {"telefono": "55550000", "comunidad_linguistica": 5}, {CUI: DPI, MINEDUC: "M1"})
    queda = crear(base, documentos={CUI: OTRO_DPI})
    antes_queda, antes_repetida = personas.leer(base, queda), personas.leer(base, repetida)

    personas.unir(base, queda, repetida)
    unida = personas.leer(base, queda)
    assert unida["telefono"] == "55550000" and unida["nombres"] == "Zoila"
    assert unida["documentos"] == {CUI: OTRO_DPI, MINEDUC: "M1"}          # no se pisa el suyo
    assert len(personas.trayectoria(base, queda)) == 1
    assert repetida not in [p.id for p in personas.buscar(base)]

    personas.reactivar(base, repetida)
    ignorar = ("version", "modificado_en")
    for antes, ahora in ((antes_queda, personas.leer(base, queda)), (antes_repetida, personas.leer(base, repetida))):
        assert {k: v for k, v in antes.items() if k not in ignorar} == {k: v for k, v in ahora.items() if k not in ignorar}
    assert len(personas.trayectoria(base, repetida)) == 1 and personas.trayectoria(base, queda) == []
    assert base.esta_sana()


def test_grupos_inscribir_cambiar_y_quitar(base):
    from datetime import date

    grupos_del_cmc = {g.codigo: g.id for g in consultas.grupos(base, 2027)}
    ana = personas.guardar(base, None, {"nombres": "Ana", "apellidos": "Zeta"}, {})
    en = lambda codigo: ana in [p["id"] for p in grupos.inscritos(base, grupos_del_cmc[codigo])]  # noqa: E731
    grupos.inscribir(base, ana, grupos_del_cmc["L1"], date(2026, 12, 26))
    assert en("L1")
    with pytest.raises(grupos.YaInscrita, match="L1"):
        grupos.inscribir(base, ana, grupos_del_cmc["L1"], date(2026, 12, 26))
    # Antes de empezar el año, el cambio no deja rastro en la planilla del grupo anterior.
    grupos.cambiar_de_grupo(base, ana, grupos_del_cmc["M2"], date(2026, 12, 26))
    assert en("M2") and not en("L1")
    assert personas.trayectoria(base, ana)[0]["grupos"] == "M2 (desde 11/01/2027, sigue)"
    grupos.cambiar_de_grupo(base, ana, grupos_del_cmc["V3"], date(2027, 3, 10))
    assert "M2 (desde 11/01/2027, hasta 09/03/2027); V3" in personas.trayectoria(base, ana)[0]["grupos"]
    grupos.quitar(base, ana, grupos_del_cmc["V3"], "Fue un error")
    assert not en("V3") and personas.trayectoria(base, ana) == []
    assert [c.motivo for c in personas.historial(base, ana)][0] == "Grupo V3: Fue un error"


def test_municipios():
    from cmc.reglas.lugares import MUNICIPIOS, departamentos_con, municipios_de

    assert len(MUNICIPIOS) == 22 and sum(map(len, MUNICIPIOS.values())) == 340
    assert departamentos_con("Esquipulas") == ["Chiquimula"] and len(departamentos_con("La Libertad")) == 2
    assert "Esquipulas" in municipios_de("Chiquimula") and "Esquipulas" in municipios_de("")

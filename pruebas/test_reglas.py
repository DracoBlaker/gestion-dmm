from datetime import date, time

from cmc.reglas import calendario as c


def test_dias_de_clase_respetan_el_periodo():
    lunes = c.dias_de_clase(2027, 2, 0, date(2027, 1, 11), date(2027, 10, 29))
    assert lunes == [date(2027, 2, d) for d in (1, 8, 15, 22)]
    # Marzo de 2027 tiene cinco lunes: la planilla tiene cinco semanas.
    assert len(c.dias_de_clase(2027, 3, 0, date(2027, 1, 11), date(2027, 10, 29))) == 5
    # En enero solo cuentan los lunes desde el inicio del ciclo.
    assert c.dias_de_clase(2027, 1, 0, date(2027, 1, 11), date(2027, 10, 29))[0] == date(2027, 1, 11)
    assert c.dias_de_clase(2027, 11, 0, date(2027, 1, 11), date(2027, 10, 29)) == []
    assert c.dias_de_clase(2027, 12, 0, date(2027, 1, 1), date(2027, 12, 31))[-1] == date(2027, 12, 27)


def test_edad_en_la_fecha_del_documento():
    assert c.edad(date(2010, 2, 28), date(2027, 2, 27)) == 16
    assert c.edad(date(2010, 2, 28), date(2027, 2, 28)) == 17
    assert c.edad(date(2008, 2, 29), date(2027, 2, 28)) == 18


def test_textos():
    assert c.hora_en_texto(time(13, 0)) == "1:00 p. m."
    assert c.hora_en_texto(time(12, 30)) == "12:30 p. m."
    assert c.hora_en_texto(time(0, 5)) == "12:05 a. m."
    assert c.unir_en_frase([]) == ""
    assert c.unir_en_frase(["lunes"]) == "lunes"
    assert c.unir_en_frase(["lunes", "martes", "viernes"]) == "lunes, martes y viernes"

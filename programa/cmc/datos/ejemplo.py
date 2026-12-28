"""Alumnos inventados para las entregas de prueba.

Ningún nombre es real: todos los apellidos son «Ejemplo», «Ficticio», «Prueba»…
Los horarios sí imitan los de 2027, para que las planillas se vean como las del CMC.
"""

import random
from dataclasses import replace
from datetime import date, timedelta

from cmc.datos.base import BaseDeDatos
from cmc.reglas.catalogos import HERRAMIENTAS
from cmc.reglas.requisitos import Parametros

NOMBRES = {
    "F": ["Ana Lucía", "María José", "Karla Sofía", "Rosa Elena", "Dulce Abigail", "Heidy Paola",
          "Wendy Yamileth", "Nuria Ñandú", "Lidia Maribel", "Sara Noemí"],
    "M": ["Luis Fernando", "José Ángel", "Carlos Andrés", "Óscar Iván", "Kevin Estuardo",
          "Marvin Alexander", "Edwin Josué", "Byron René", "Diego Alejandro", "Hugo Leonel"],
}
APELLIDOS = ["Ejemplo", "Ficticio", "Prueba", "Inventado", "Muestra", "Demostración",
             "Supuesto", "Simulado", "Imaginario", "Ensayo"]
# Los dos trabajan desde los 14 años, con el margen de marzo a noviembre.
EDADES = Parametros(edad_minima=14, mes_sin_aviso=3, mes_limite=11, cupo=30, ficha="detallada")
LUGAR = "Centro Municipal de Computación"

# código, día (0 = lunes), horario, nivel que se imparte y cantidad de alumnos.
# L1 lleva 30 a propósito: la planilla tiene 25 líneas y debe salir en dos hojas.
GRUPOS = [
    ("L1", 0, 1, "Intermedio", 30), ("L2", 0, 2, "Inicial", 22), ("L3", 0, 3, "Inicial", 11),
    ("M1", 1, 1, "Inicial", 25), ("M2", 1, 2, "Intermedio", 18), ("M3", 1, 3, "Intermedio", 16),
    ("Mi1", 2, 1, "Inicial", 26), ("Mi2", 2, 2, "Inicial", 20), ("Mi3", 2, 3, "Inicial", 9),
    ("V1", 4, 1, "Inicial", 14), ("V2", 4, 2, "Inicial", 19), ("V3", 4, 3, "Intermedio", 12),
]
HORARIOS = {1: ("08:00", "10:00"), 2: ("13:00", "15:00"), 3: ("15:00", "17:00")}


def crear_datos_de_ejemplo(base: BaseDeDatos) -> bool:
    """Llena una base vacía. Si ya tiene personas, no hace nada y devuelve False."""
    if base.fila("SELECT 1 FROM persona LIMIT 1"):
        return False
    azar = random.Random(2027)  # siempre los mismos alumnos, para poder comparar
    with base.transaccion():
        base.ejecutar("INSERT OR REPLACE INTO configuracion VALUES ('datos_de_prueba', 'sí')")
        oficina = base.insertar("oficina", nombre="Centro Municipal de Computación",
                                nombre_corto="Centro de Computación")
        informe = base.insertar("informe", nombre="Centro de Computación", oficina_id=oficina)
        cmc = base.insertar("programa", nombre="Centro de Computación", oficina_id=oficina, informe_id=informe,
                            herramientas=",".join(HERRAMIENTAS), parametros=replace(EDADES, curso_por_grado=True).como_texto())
        base.insertar("programa", nombre="CECMERT", oficina_id=oficina,
                      herramientas="grupos,niveles,cupos,edades,asistencia,planilla", parametros=EDADES.como_texto())
        cursos = {
            nombre: base.insertar("curso", programa_id=cmc, nombre=nombre)
            for nombre in ("TAC 1", "TAC 2", "TAC 3", "Inicial", "Intermedio")
        }
        periodo = base.insertar("periodo", nombre="Ciclo 2027", anio=2027,
                                inicio="2027-01-11", fin="2027-10-29")
        for codigo, dia, horario, nivel, cantidad in GRUPOS:
            grupo = base.insertar(
                "grupo", periodo_id=periodo, programa_id=cmc, codigo=codigo,
                nombre_curso="Técnico en Computación", nivel=nivel, dia_semana=dia,
                hora_inicio=HORARIOS[horario][0], hora_fin=HORARIOS[horario][1], lugar=LUGAR, cupo=30,
            )
            for _ in range(cantidad):
                sexo = azar.choice("MF")
                persona = base.insertar(
                    "persona", nombres=azar.choice(NOMBRES[sexo]),
                    apellidos=" ".join(azar.sample(APELLIDOS, 2)), sexo=sexo,
                    nacimiento=(date(2009, 1, 1) + timedelta(days=azar.randrange(1800))).isoformat(),
                    nacionalidad="Guatemalteca",
                    etnia=azar.choice(["No indígena", "Maya", "No indígena"]),
                    comunidad_linguistica=azar.choice([25, 25, 5]),
                )
                inscripcion = base.insertar(
                    "inscripcion", persona_id=persona, periodo_id=periodo, fecha="2027-01-11",
                    curso_oficial_id=cursos[nivel], curso_cursado_id=cursos[nivel],
                )
                base.insertar("paso_grupo", inscripcion_id=inscripcion, grupo_id=grupo, desde="2027-01-11")
    return True

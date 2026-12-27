"""Personas ficticias con años de trayectoria, para probar el sistema. Ninguna existe.

Entran por el mismo camino que «Importar personas», así que también sirven de ejemplo de cómo se escribe una lista.
"""

from cmc.datos import programas
from cmc.datos.base import BaseDeDatos
from cmc.reglas.personas import EXTRANJERO, sin_tildes
from cmc.tareas import importar

COSTURA, ROBOTICA, FERIA = "Costura (prueba)", "Taller de robótica (prueba)", "Feria de emprendimiento (prueba)"
VIVE = {"municipio": "Esquipulas", "departamento": "Chiquimula", "nacionalidad": "Guatemalteca"}


def _curso(anio, curso, estado, nota="", **otros) -> dict[str, str]:
    return {"p_anio": str(anio), "p_curso": curso, "p_estado": estado, "p_nota": str(nota), **{f"p_{c}": v for c, v in otros.items()}}


def _actividad(titulo, dia) -> dict[str, str]:
    return {"p_actividad": titulo, "p_inicio": dia}


# Cada una: sus datos y, después, cada curso o actividad.
PERSONAS = (
    # Graduada dos veces y después voluntaria en un taller.
    ({"apellidos": "Ejemplo Trayectoria", "nombres": "Andrea Marisol", "sexo": "F", "nacimiento": "12/4/2008", "telefono": "5555 0101", "etnia": "Ladino", **VIVE},
     _curso(2024, "Inicial", "graduado", 85, grupo="L2", grado="Primero básico"), _curso(2025, "Intermedio", "graduado", 91, grupo="M1", grado="Segundo básico"),
     _actividad(ROBOTICA, "16/5/2026")),
    # Sigue los cursos de su grado. El último año llegó al final, pero no se graduó.
    ({"apellidos": "Ficticio Constante", "nombres": "Bruno Daniel", "sexo": "M", "nacimiento": "3/9/2011", "encargado": "Marta Ficticio", "encargado_es": "Padre o madre",
      "encargado_telefono": "5555 0102", "estudia": "Sí", **VIVE},
     _curso(2024, "TAC 1", "graduado", 78, grado="Primero básico"), _curso(2025, "TAC 2", "graduado", 82, grado="Segundo básico"),
     _curso(2026, "TAC 3", "finalizado", 58, grado="Tercero básico", revisar="Falta confirmar la nota del último bimestre")),
    # Se retiró, repitió el curso y se volvió a retirar.
    ({"apellidos": "Prueba Regreso", "nombres": "Carla Jimena", "sexo": "F", "nacimiento": "25/1/2006", "telefono": "5555 0103", "etnia": "Maya", "comunidad_linguistica": "5", **VIVE},
     _curso(2024, "Inicial", "retirado", grupo="V1"), _curso(2025, "Inicial", "graduado", 74, grupo="V2"), _curso(2026, "Intermedio", "retirado", grupo="V3")),
    # Adulta que participa en dos proyectos y en dos actividades.
    ({"apellidos": "Muestra Completa", "nombres": "Delia Rosario", "sexo": "F", "nacimiento": "8/8/1987", "telefono": "5555 0104", "hijos": "3", "dependientes": "3",
      "situacion_laboral": "Con negocio propio", "actividad_laboral": "Venta de comida", "escolaridad": "Primaria", "observaciones": "Prefiere el horario de la tarde", **VIVE},
     {"p_proyecto": COSTURA} | _curso(2024, "Corte y confección", "graduado", 95), _curso(2025, "Inicial", "graduado", 88, grupo="Mi1"),
     {"p_proyecto": COSTURA} | _curso(2026, "Máquina industrial", "graduado", 93), _actividad(FERIA, "7/11/2025"), _actividad(ROBOTICA, "16/5/2026")),
    # Su diploma dice un curso y recibió otro.
    ({"apellidos": "Inventado Distinto", "nombres": "Elías Rubén", "sexo": "M", "nacimiento": "30/6/2007", "telefono": "5555 0105", **VIVE},
     _curso(2025, "Inicial", "graduado", 80, recibido="Intermedio", grado="Cuarto diversificado")),
    # De otro país.
    ({"apellidos": "Supuesto Frontera", "nombres": "Fátima Belén", "sexo": "F", "nacimiento": "19/2/2005", "nacionalidad": "Hondureña", EXTRANJERO: "P-0000106",
      "municipio": "Ocotepeque", "telefono": "+504 5555 0106"}, _curso(2026, "Inicial", "finalizado", 61, grupo="L1")),
    # Solo ha ido a actividades.
    ({"apellidos": "Simulado Visitante", "nombres": "Gerson Iván", "sexo": "M", "nacimiento": "14/12/1999", **VIVE}, _actividad(FERIA, "7/11/2025"), _actividad(ROBOTICA, "16/5/2026")),
    # Dos fichas de la misma persona, para probar que se unan.
    ({"apellidos": "Imaginario Repetido", "nombres": "Hilda Noemí", "sexo": "F", "nacimiento": "2/2/2009", "telefono": "5555 0108", **VIVE}, _curso(2025, "Inicial", "graduado", 84)),
    ({"apellidos": "Imaginario Repetido", "nombres": "Ilda Noemy", "sexo": "F", "nacimiento": "2/2/2009", "direccion": "Barrio de prueba"}, _curso(2026, "Intermedio", "graduado", 89)),
)


def ya_estan(base: BaseDeDatos) -> bool:
    primera = PERSONAS[0][0]
    return bool(base.fila("SELECT 1 FROM persona WHERE nombres = ? AND apellidos = ? AND anulado_en IS NULL", (primera["nombres"], primera["apellidos"])))


def agregar(base: BaseDeDatos) -> int:
    """Las agrega al Centro de Computación o, si no está, al primer proyecto con grupos. Devuelve cuántas son."""
    con_grupos = [p for p in programas.todos(base) if p.usa("grupos")]
    if ya_estan(base) or not con_grupos:
        return 0
    destino = next((p for p in con_grupos if sin_tildes(p.nombre) == "centro de computacion"), con_grupos[0])
    registro = importar.Registro(base, destino.id)
    lista = importar.Lista([_persona(*datos) for datos in PERSONAS], "Personas ficticias")
    for p in lista.personas:
        registro.revisar(p)
    for clave in importar.sin_destino(registro, lista.personas):
        registro.decididos[clave] = "crear"
    importar.guardar(registro, lista, con_respaldo=False)
    return len(lista.personas)


def _persona(datos: dict[str, str], *participaciones: dict[str, str]) -> importar.Persona:
    p = importar.Persona("Personas ficticias", dict(datos))
    p.participaciones = [importar.Participacion("Personas ficticias", {c: v for c, v in x.items() if v}) for x in participaciones]
    return p

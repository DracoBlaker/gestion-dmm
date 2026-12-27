"""Crea «Personas ficticias para importar.xlsx», con los casos que hay que saber resolver en «Importar personas».

    python pruebas/excel_de_prueba.py carpeta

Antes de importarlo conviene agregar las personas ficticias, en «Ajustes», «Equipo». Todas son inventadas.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programa"))

from cmc.documentos.hoja_simple import escribir_hoja  # noqa: E402

NOMBRE = "Personas ficticias para importar.xlsx"
INES = {"Apellidos": "Ensayo Varios Años", "Nombres": "Inés Aurora", "Fecha de nacimiento": "17/5/2008", "Sexo": "Mujer"}
FILAS = (
    # Ya registrada, con un teléfono distinto, un dato que falta en su ficha y una observación.
    {"Apellidos": "Ejemplo Trayectoria", "Nombres": "Andrea Marisol", "Fecha de nacimiento": "12/4/2008", "Teléfono": "5555 9901", "Dirección": "Colonia Ficticia",
     "Observaciones": "Dato agregado desde el Excel"},
    # Ya registrada y sin nada nuevo: queda sin marca.
    {"Apellidos": "Inventado Distinto", "Nombres": "Elías Rubén", "Fecha de nacimiento": "30/6/2007", "Sexo": "Hombre"},
    # Su nombre se parece al de alguien registrado: hay que decidir.
    {"Apellidos": "Muestra Completa", "Nombres": "Delia", "Teléfono": "Pendiente"},
    # La misma en tres años.
    INES | {"Año": "2024", "Curso oficial": "Inicial", "Estado": "Retirado"},
    INES | {"Año": "2025", "Curso oficial": "Inicial", "Estado": "Graduado", "Nota": "81", "Grado de ese año": "Tercero básico"},
    INES | {"Año": "2026", "Curso oficial": "Intermedio", "Estado": "Finalizado", "Grado de ese año": "Cuarto diversificado"},
    # Un proyecto y una actividad que no existen.
    {"Apellidos": "Prueba Proyecto", "Nombres": "Joel Antonio", "Sexo": "Hombre", "Año": "2025", "Proyecto": "Barbería ficticia", "Curso oficial": "Corte básico", "Estado": "Graduado"},
    {"Apellidos": "Prueba Actividad", "Nombres": "Karen Lisbeth", "Sexo": "Mujer", "Actividad": "Taller ficticio de velas", "Inicio": "20/8/2025"},
    # Datos por corregir: una fecha que no existe y valores que no son datos.
    {"Apellidos": "Simulado Corregir", "Nombres": "Leonel Isaac", "Fecha de nacimiento": "31/2/2009", "Sexo": "Hombre", "Etnia": "Por decidir", "Correo": "Pendiente",
     "Cel. del papá": "5555 9902"},
)


def crear(carpeta: Path) -> Path:
    columnas = ["Apellidos", "Nombres", "Fecha de nacimiento", "Sexo", "Teléfono", "Etnia", "Año", "Proyecto", "Actividad", "Curso oficial", "Estado", "Nota",
                "Grado de ese año", "Inicio", "Dirección", "Correo", "Cel. del papá", "Observaciones"]
    escribir_hoja(carpeta / NOMBRE, [("Personas", "Todas son inventadas.", columnas, [[f.get(c, "") for c in columnas] for f in FILAS])])
    return carpeta / NOMBRE


if __name__ == "__main__":
    print(crear(Path(sys.argv[1])))

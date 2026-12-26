"""Datos de las personas para imprimir listas. La persona elige cuáles lleva cada lista."""

from datetime import date, time
from types import SimpleNamespace

from cmc.datos import personas
from cmc.datos.base import BaseDeDatos
from cmc.reglas import calendario

# Grupo de datos: clave y nombre de cada uno, en el orden en que se imprimen.
DATOS = {
    "Contacto": {"telefono": "Teléfono", "encargado": "Encargado u otro contacto", "encargado_telefono": "Teléfono del encargado",
                 "correo": "Correo", "en_grupo_whatsapp": "Grupo de WhatsApp"},
    "Curso": {"grupo": "Grupo", "curso": "Curso", "nivel": "Nivel", "horario": "Horario", "lugar": "Lugar"},
    "Persona": {"edad": "Edad", "nacimiento": "Nacimiento", "sexo": "Sexo", "documento": "Documento", "mineduc": "Código MINEDUC",
                "municipio": "Municipio", "direccion": "Dirección", "observaciones": "Observaciones"},
    "Para llenar a mano": {"firma": "Firma"},
}
NOMBRES = {clave: nombre for grupo in DATOS.values() for clave, nombre in grupo.items()}
USUALES = ("telefono", "encargado", "encargado_telefono", "grupo", "curso")  # lo que se propone la primera vez


def filas(base: BaseDeDatos, ids: list[str], claves: list[str]) -> list[list[str]]:
    """Una fila por persona, en el orden recibido: su nombre y los datos pedidos."""
    cursos = _cursos(base)
    todas = []
    for persona_id in ids:
        p = personas.leer(base, persona_id)
        nacio = date.fromisoformat(p["nacimiento"]) if p["nacimiento"] else None
        documentos = p["documentos"]
        datos = {c: p[c] or "" for c in ("telefono", "encargado", "encargado_telefono", "correo", "municipio", "direccion",
                                        "observaciones")} | cursos.get(persona_id, {}) | {
            "en_grupo_whatsapp": "Sí" if p["en_grupo_whatsapp"] else "No",
            "edad": str(calendario.edad(nacio, date.today())) if nacio else "", "nacimiento": personas.fecha_corta(nacio),
            "sexo": {"M": "Hombre", "F": "Mujer"}.get(p["sexo"], ""), "mineduc": documentos.get("MINEDUC", ""),
            "documento": next((n for t, n in sorted(documentos.items(), key=lambda d: d[0] != "CUI") if t != "MINEDUC"), "")}
        todas.append([personas.nombre_para_lista(p["nombres"], p["apellidos"], p["apellido_casada"]),
                      *(datos.get(c, "") for c in claves)])
    return todas


def _cursos(base) -> dict[str, dict[str, str]]:
    """Lo de sus grupos actuales. Si está en varios, cada dato los nombra a todos, sin repetir."""
    juntos: dict[str, dict[str, list[str]]] = {}
    for f in base.filas(
        """SELECT DISTINCT i.persona_id, g.codigo, g.nombre_curso, g.nivel, g.dia_semana, g.hora_inicio, g.hora_fin, g.lugar
           FROM paso_grupo pg JOIN inscripcion i ON i.id = pg.inscripcion_id AND i.anulado_en IS NULL
           JOIN grupo g ON g.id = pg.grupo_id AND g.anulado_en IS NULL
           WHERE pg.hasta IS NULL AND pg.anulado_en IS NULL ORDER BY g.codigo"""):
        horas = SimpleNamespace(hora_inicio=time.fromisoformat(f["hora_inicio"]), hora_fin=time.fromisoformat(f["hora_fin"]))
        suyos = juntos.setdefault(f["persona_id"], {})
        for clave, valor in (("grupo", f["codigo"]), ("curso", f["nombre_curso"]),
                             ("nivel", "" if f["nivel"] == "Único" else f["nivel"]), ("lugar", f["lugar"]),
                             ("horario", f"{calendario.DIAS[f['dia_semana']].capitalize()}, {calendario.horario_en_texto(horas)}")):
            if valor and valor not in suyos.setdefault(clave, []):
                suyos[clave].append(valor)
    return {quien: {clave: "; ".join(valores) for clave, valores in suyos.items()} for quien, suyos in juntos.items()}

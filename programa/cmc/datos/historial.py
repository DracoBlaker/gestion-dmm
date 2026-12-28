"""Lo que se ha cambiado en una actividad: cuándo, quién y qué. El de las personas está en «personas.py»."""

from cmc.datos.base import BaseDeDatos
from cmc.reglas import actividades as reglas

# Los datos que se pueden leer. Lo demás, como el orden de las fotos, no se muestra.
DATOS = {
    "titulo": "Nombre", "descripcion": "Descripción", "lugar": "Lugar", "tipo": "Tipo", "programa_id": "Proyecto", "oficina_id": "Oficina",
    "informe_id": "Informe", "planificada": "Estado", "forma": "Forma de anotar a las personas", "total": "Cantidad de personas",
    "estimada": "Cantidad", "alimentacion": "Planilla de alimentación", "etiquetas": "Etiquetas", "recursos": "Recursos", "vehiculo": "Vehículo", "fecha": "Fecha", "hasta": "Último día",
    "hora_inicio": "Hora de inicio", "hora_fin": "Hora de finalización", "personas": "Personas de esa fecha", "observaciones": "Observaciones",
    "mujeres": "Mujeres", "hombres": "Hombres", "sin_dato": "Personas sin dato de sexo", "extranjeras": "Mujeres extranjeras", "extranjeros": "Hombres extranjeros",
}
PALABRAS = {"planificada": {"0": "Ya se realizó", "1": "En planificación"}, "estimada": {"0": "Exacta", "1": "Aproximada"},
            "alimentacion": {"0": "No aplica", "1": "Sí aplica"}, "vehiculo": {"0": "No hace falta", "1": "Necesita vehículo"}, "forma": reglas.FORMAS}
DE_OTRA_TABLA = {"programa_id": "programa", "oficina_id": "oficina", "informe_id": "informe"}
PARTES = {"actividad_fecha": ("una fecha", "fechas"), "actividad_publico": ("un tipo de público", "tipos de público"),
          "actividad_archivo": ("un archivo", "archivos"), "actividad_asistente": ("a una persona de la lista", "personas de la lista"),
          "actividad_grupo": ("un grupo", "grupos")}


def de_actividad(base: BaseDeDatos, actividad_id: str) -> list[tuple[str, str, str, str, str]]:
    """Momento, quién, qué, valor anterior y valor nuevo, de lo último a lo primero."""
    partes = " UNION ALL ".join(f"SELECT id FROM {t} WHERE actividad_id = :a" for t in PARTES)
    filas = base.filas(f"""SELECT c.*, coalesce(correcto.nombre, r.nombre, '') AS quien FROM cambio c
        LEFT JOIN responsable r ON r.id = c.responsable_id LEFT JOIN responsable correcto ON correcto.id = r.unida_a
        WHERE c.registro_id = :a OR c.registro_id IN ({partes}) ORDER BY c.momento DESC, c.rowid DESC""", {"a": actividad_id})
    lista, contados = [], {}
    for f in filas:
        if f["campo"] == "anulado_en" and f["tabla"] in PARTES:  # quitar a veinte personas a la vez es un solo renglón
            clave = (f["lote"], f["tabla"])
            if clave in contados:
                contados[clave][1] += 1
                continue
            contados[clave] = [len(lista), 1]
            lista.append((f["momento"], f["quien"], f"Se quitó {PARTES[f['tabla']][0]}", "", ""))
        elif f["campo"] == "anulado_en":
            lista.append((f["momento"], f["quien"], "Se anuló" if f["nuevo"] else "Se reactivó", "", f["motivo"] or ""))
        elif f["campo"] in DATOS:
            lista.append((f["momento"], f["quien"], DATOS[f["campo"]], _legible(base, f["campo"], f["anterior"]), _legible(base, f["campo"], f["nuevo"])))
    for (_, tabla), (lugar, cuantos) in contados.items():
        if cuantos > 1:
            momento, quien, *_ = lista[lugar]
            lista[lugar] = (momento, quien, f"Se quitaron {cuantos} {PARTES[tabla][1]}", "", "")
    creada = base.fila("SELECT creado_en FROM actividad WHERE id = ?", (actividad_id,))
    return [*lista, (creada[0], "", "Se creó la actividad", "", "")]


def _legible(base: BaseDeDatos, campo: str, valor: str | None) -> str:
    if valor in (None, ""):
        return ""
    if campo in DE_OTRA_TABLA:
        fila = base.fila(f"SELECT nombre FROM {DE_OTRA_TABLA[campo]} WHERE id = ?", (valor,))
        return fila["nombre"] if fila else ""
    if campo in ("fecha", "hasta"):
        return "/".join(reversed(str(valor)[:10].split("-")))
    return PALABRAS.get(campo, {}).get(str(valor), str(valor))

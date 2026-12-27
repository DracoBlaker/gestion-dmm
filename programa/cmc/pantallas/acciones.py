"""Acciones sobre personas que se usan desde la lista y desde la ficha."""

from datetime import date

from cmc.datos import consultas, grupos, personas
from cmc.pantallas.comparar import DialogoComparar, DialogoElegirPersona, ficha_para_comparar
from cmc.pantallas.piezas import avisar, pedir_texto, preguntar
from cmc.reglas.calendario import unir_en_frase


def anular(padre, base, ids: list[str]) -> bool:
    nombres = [consultas.nombre_para_lista(p["nombres"], p["apellidos"], p["apellido_casada"])
               for p in (personas.leer(base, i) for i in ids)]
    quienes = "\n".join(f"•  {n}" for n in nombres[:12]) + (f"\n•  y {len(ids) - 12} más" if len(ids) > 12 else "")
    motivo = pedir_texto(
        padre, "Anular ficha" if len(ids) == 1 else f"Anular {len(ids)} fichas",
        f"{'Se anulará la ficha de' if len(ids) == 1 else 'Se anularán las fichas de'}:\n{quienes}\n\nUna ficha anulada deja de aparecer en las listas. No se borra y se puede reactivar después.", "Motivo de la anulación",
        "Anular", "Escriba el motivo para continuar.", quita=True)
    if motivo is None:
        return False
    for persona_id in ids:
        personas.anular(base, persona_id, motivo)
    return True


def unir(padre, base, queda: str, repetida: str | None = None) -> str:
    """Compara dos registros y los une con los datos elegidos. Si falta el segundo, lo pregunta. Devuelve cuál se anuló, o vacío."""
    una = personas.leer(base, queda)
    if repetida is None:
        ventana = DialogoElegirPersona(
            padre, base, "Buscar la ficha repetida",
            f"Seleccione la otra ficha de {una['nombres']} {una['apellidos']}.", "Comparar las dos fichas",
            sin_contar=queda, inicial=una["apellidos"].split()[0])
        if not ventana.exec():
            return ""
        repetida = ventana.elegida.id
    ventana = DialogoComparar(
        padre, base, ficha_para_comparar(base, queda), [(repetida, "")],
        titulo="Unir dos fichas de la misma persona",
        explicacion="Seleccione en cada línea el dato que se conservará. Las inscripciones de las dos fichas se "
                    "reúnen en una. Para deshacer la unión, reactive la ficha anulada.",
        nombre_izquierda="Primera ficha", nombre_derecha="Segunda ficha", accion_misma="Unir con los datos seleccionados")
    if not ventana.exec():
        return ""
    personas.unir(base, queda, repetida, *ventana.elegidos())
    return repetida


def _en_dos_grupos(padre, nuevo: str, mensaje: str) -> str:
    """Quien ya está en otro grupo puede quedar en los dos o cambiar. Devuelve «también», «cambiar» o vacío."""
    tambien, cambiar = f"Inscribir también en {nuevo}", f"Cambiar a {nuevo}"
    elegida = preguntar(
        padre, "Ya hay una inscripción en otro grupo", mensaje, {tambien: "principal", cambiar: ""},
        f"«{tambien}» conserva los dos grupos. «{cambiar}» termina la inscripción anterior con la fecha de hoy y la "
        "conserva en «Participación».", ninguna="No inscribir")
    return {tambien: "también", cambiar: "cambiar"}.get(elegida, "")


def inscribir(padre, base, persona_id: str, grupo_id: str) -> bool:
    """Inscribe en un grupo. Si ya está en otro del mismo programa, pregunta si queda en los dos."""
    hoy = date.today()
    otros = grupos.otros_grupos(base, persona_id, grupo_id)
    nuevo = base.fila("SELECT codigo FROM grupo WHERE id = ?", (grupo_id,))["codigo"]
    try:
        como = _en_dos_grupos(padre, nuevo, f"Esta persona ya está inscrita en {unir_en_frase(otros)}.") if otros else "también"
        if como == "cambiar":
            grupos.cambiar_de_grupo(base, persona_id, grupo_id, hoy)
        elif como:
            grupos.inscribir(base, persona_id, grupo_id, hoy)
        return bool(como)
    except grupos.EdadNoPermitida as caso:
        avisar(padre, "No se puede inscribir por su edad", f"{caso}. La ficha se guardó, pero sin la inscripción.",
               "Las edades que admite cada proyecto se definen en «Proyectos», en la pestaña de requisitos.")
    except grupos.YaInscrita:
        avisar(padre, "Ya está en el grupo", f"Esta persona ya está inscrita en el grupo {nuevo}.")
    return False


def inscribir_varias(padre, base, ids: list[str], grupo: consultas.Grupo) -> tuple[int, int]:
    """Inscribe a varias a la vez. Devuelve cuántas entraron y cuántas quedaron fuera."""
    hoy, listas = date.today(), 0
    en_otro = {i for i in ids if grupos.otros_grupos(base, i, grupo.id)}
    como = "también"
    if en_otro:
        cuantas = "Una de las personas ya está inscrita" if len(en_otro) == 1 else f"{len(en_otro)} personas ya están inscritas"
        como = _en_dos_grupos(padre, grupo.codigo, f"{cuantas} en otro grupo de este proyecto.")
    for persona_id in ids:
        if persona_id in en_otro and not como:
            continue
        hacer = grupos.cambiar_de_grupo if persona_id in en_otro and como == "cambiar" else grupos.inscribir
        try:
            hacer(base, persona_id, grupo.id, hoy)
            listas += 1
        except (grupos.YaInscrita, grupos.EdadNoPermitida):
            pass
    return listas, len(ids) - listas

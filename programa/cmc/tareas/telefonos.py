"""Teléfonos de varias personas, para llevarlos a una tabla o a los contactos del teléfono."""

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from cmc.datos import consultas, personas
from cmc.datos.base import BaseDeDatos, nuevo_id
from cmc.datos.consultas import nombre_para_lista
from cmc.documentos.hoja_simple import escribir_hoja
from cmc.reglas import calendario
from cmc.reglas.telefonos import GUATEMALA, codigo_de_lista, para_llamar

MAYORIA = 18
COLUMNAS = ("Nombre del contacto", "Teléfono", "Persona", "En WhatsApp")
_LISTA = "lista de telefonos "


@dataclass(frozen=True)
class Contacto:
    persona_id: str
    persona: str       # de quién se trata
    nombre: str        # quién contesta: la persona o su encargado
    telefono: str      # vacío si no tiene uno completo
    de_encargado: bool
    en_whatsapp: bool


def reunir(base: BaseDeDatos, ids: list[str], de_quien: str = "persona", region: str = GUATEMALA) -> list[Contacto]:
    """«de_quien» es «persona», «encargado» o «segun_edad»: el del encargado si es menor, y el propio si es mayor."""
    contactos = []
    for persona_id in ids:
        p = personas.leer(base, persona_id)
        nombre = nombre_para_lista(p["nombres"], p["apellidos"], p["apellido_casada"])
        edad = calendario.edad(date.fromisoformat(p["nacimiento"]), date.today()) if p["nacimiento"] else None
        menor = edad is not None and edad < MAYORIA
        encargado = de_quien == "encargado" or (de_quien == "segun_edad" and menor)
        telefono = para_llamar(p["encargado_telefono"] if encargado else p["telefono"], region)
        contactos.append(Contacto(persona_id, nombre, (p["encargado"] or "Encargado") if encargado else nombre,
                                  telefono, encargado, bool(p["en_grupo_whatsapp"])))
    return contactos


def filas(contactos: list[Contacto], prefijo: str) -> list[tuple[str, ...]]:
    """Una por persona, en el orden de COLUMNAS. Es lo que se ve en la vista previa y lo que lleva la tabla."""
    return [(_con_prefijo(prefijo, _como_se_llama(c)), c.telefono or "Sin teléfono completo", c.persona,
             "Sí" if c.en_whatsapp else "No") for c in contactos]


def guardar_tabla(destino: Path, contactos: list[Contacto], prefijo: str, titulo: str) -> int:
    """Un Excel con todas las personas, también las que no tienen teléfono, para ver a quién falta pedírselo."""
    con = sum(bool(c.telefono) for c in contactos)
    escribir_hoja(destino, [(titulo, f"{date.today():%d/%m/%Y}. Con teléfono: {con} de {len(contactos)}.", list(COLUMNAS), filas(contactos, prefijo))])
    return len(contactos)


def guardar_para_google(destino: Path, contactos: list[Contacto], prefijo: str) -> int:
    """Escribe el archivo que aceptan los Contactos de Google. Todos empiezan con el prefijo, para hallarlos juntos en WhatsApp."""
    prefijo, por_numero = " ".join(prefijo.split()), {}
    for c in contactos:
        if c.telefono:
            por_numero.setdefault(c.telefono, []).append(c)
    with open(destino, "w", encoding="utf-8", newline="") as archivo:
        hoja = csv.writer(archivo)
        hoja.writerow(["First Name", "Last Name", "Labels", "Phone 1 - Label", "Phone 1 - Value"])
        for telefono, suyos in por_numero.items():
            nombre = _como_se_llama(suyos[0]) if len(suyos) == 1 else _como_se_llama(suyos[0], ", ".join(c.persona for c in suyos))
            hoja.writerow([_con_prefijo(prefijo, nombre), "", prefijo, "Mobile", telefono])
    return len(por_numero)


def _con_prefijo(prefijo: str, nombre: str) -> str:
    return " ".join(f"{prefijo} {nombre}".split())


def _como_se_llama(c: Contacto, de_quienes: str = "") -> str:
    return f"{c.nombre} (encargado de {de_quienes or c.persona})" if c.de_encargado else c.nombre


def anotar_en_whatsapp(base: BaseDeDatos, ids: list[str], si: bool = True) -> list[str]:
    """Anota en sus fichas que ya están en el grupo. Devuelve en cuáles cambió."""
    lote = nuevo_id()
    with base.transaccion():
        return [i for i in ids if base.modificar("persona", i, {"en_grupo_whatsapp": int(si)}, accion="corregir", lote=lote, persona_id=i)]


# --- Las listas exportadas, para saber después de quiénes eran ---


@dataclass(frozen=True)
class ListaExportada:
    prefijo: str
    titulo: str
    momento: str
    ids: list[str]


def codigo_libre(base: BaseDeDatos) -> str:
    """Un código que ninguna lista ha usado."""
    while consultas.leer_configuracion(base, _LISTA + (codigo := codigo_de_lista(date.today()))):
        pass
    return codigo


def recordar(base: BaseDeDatos, prefijo: str, titulo: str, ids: list[str]) -> None:
    """Con el mismo comienzo, vale la última lista."""
    if prefijo:
        consultas.guardar_configuracion(base, _LISTA + prefijo, json.dumps(
            {"titulo": titulo, "momento": datetime.now().isoformat(timespec="minutes"), "ids": ids}, ensure_ascii=False))


def exportadas(base: BaseDeDatos) -> list[ListaExportada]:
    """De la más reciente a la más antigua."""
    halladas = []
    for f in base.filas("SELECT clave, valor FROM configuracion WHERE clave LIKE ?", (_LISTA + "%",)):
        d = json.loads(f["valor"])
        halladas.append(ListaExportada(f["clave"].removeprefix(_LISTA), d["titulo"], d["momento"], d["ids"]))
    return sorted(halladas, key=lambda una: una.momento, reverse=True)

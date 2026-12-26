"""Teléfonos de varias personas, para copiarlos o para llevarlos a los contactos del teléfono."""

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from cmc.datos import personas
from cmc.datos.base import BaseDeDatos, nuevo_id
from cmc.datos.consultas import nombre_para_lista
from cmc.reglas import calendario
from cmc.reglas.telefonos import para_llamar

MAYORIA = 18


@dataclass(frozen=True)
class Contacto:
    persona_id: str
    persona: str       # de quién se trata
    nombre: str        # quién contesta: la persona o su encargado
    telefono: str      # vacío si no tiene uno completo
    de_encargado: bool
    en_whatsapp: bool


def reunir(base: BaseDeDatos, ids: list[str], de_quien: str = "segun_edad") -> list[Contacto]:
    """«de_quien» es «persona», «encargado» o «segun_edad»: el del encargado si es menor, y el propio si es mayor."""
    contactos = []
    for persona_id in ids:
        p = personas.leer(base, persona_id)
        nombre = nombre_para_lista(p["nombres"], p["apellidos"], p["apellido_casada"])
        edad = calendario.edad(date.fromisoformat(p["nacimiento"]), date.today()) if p["nacimiento"] else None
        menor = edad is not None and edad < MAYORIA
        encargado = de_quien == "encargado" or (de_quien == "segun_edad" and menor)
        telefono = para_llamar(p["encargado_telefono"] if encargado else p["telefono"])
        contactos.append(Contacto(persona_id, nombre, (p["encargado"] or "Encargado") if encargado else nombre,
                                  telefono, encargado, bool(p["en_grupo_whatsapp"])))
    return contactos


def para_copiar(contactos: list[Contacto], con_nombre: bool) -> str:
    """Uno por línea y sin repetir: dos hermanos pueden tener el mismo encargado."""
    if con_nombre:
        return "\n".join(f"{_como_se_llama(c)}\t{c.telefono}" for c in contactos if c.telefono)
    return "\n".join(dict.fromkeys(c.telefono for c in contactos if c.telefono))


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
            hoja.writerow([f"{prefijo} {nombre}".strip(), "", prefijo, "Mobile", telefono])
    return len(por_numero)


def _como_se_llama(c: Contacto, de_quienes: str = "") -> str:
    return f"{c.nombre} (encargado de {de_quienes or c.persona})" if c.de_encargado else c.nombre


def anotar_en_whatsapp(base: BaseDeDatos, ids: list[str], si: bool = True) -> list[str]:
    """Anota en sus fichas que ya están en el grupo. Devuelve en cuáles cambió."""
    lote = nuevo_id()
    with base.transaccion():
        return [i for i in ids if base.modificar("persona", i, {"en_grupo_whatsapp": int(si)}, accion="corregir", lote=lote, persona_id=i)]

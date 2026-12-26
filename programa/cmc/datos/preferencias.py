"""Lo que cada equipo recuerda de cómo se trabaja en él: tema, letra, columnas, filtros y dónde se quedó."""

import json

from cmc.datos import consultas


class Preferencias:
    """Hay una sola, «PREFERENCIAS». Mientras no hay una base abierta, usa el valor de siempre y no guarda nada."""

    def __init__(self):
        self.base = None

    def leer(self, clave: str, si_falta=None):
        guardado = consultas.leer_configuracion(self.base, f"ver {clave}") if self.base else ""
        try:
            return json.loads(guardado) if guardado else si_falta
        except ValueError:
            return si_falta

    def guardar(self, clave: str, valor) -> None:
        if self.base:
            consultas.guardar_configuracion(self.base, f"ver {clave}", json.dumps(valor, ensure_ascii=False))


PREFERENCIAS = Preferencias()

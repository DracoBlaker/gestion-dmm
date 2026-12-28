"""Lo que la Dirección ve de cada informe mensual, sin abrirlo."""

from dataclasses import dataclass
from pathlib import Path

from cmc.datos import actividades, informes
from cmc.datos.base import BaseDeDatos
from cmc.reglas.periodos import del_mes
from cmc.tareas import emitir


@dataclass(frozen=True)
class DelMes:
    informe: informes.Informe
    proyectos: tuple[str, ...]
    grupos: int            # los que se reunieron en el mes
    personas: int          # las que asistieron al menos una vez
    actividades: int
    atendidas: int         # la suma de las personas de cada actividad
    documento: Path | None  # el último que se creó


def informes_del_mes(base: BaseDeDatos, anio: int, mes: int) -> list[DelMes]:
    """Uno por informe, en el orden de las oficinas."""
    vista, hallados = base.otra_vista(), []
    for informe in informes.todos(base):
        vista.informe_id = informe.id
        cuenta = emitir.valores_calculados(vista, anio, mes)
        suyas = actividades.del_informe(base, informe.id, del_mes(anio, mes))
        creados = [d.archivo for d in emitir.documentos_del_mes(vista, "informe", anio, mes) if not d.falta and not d.es_pdf]
        hallados.append(DelMes(informe, tuple(p.nombre for p in informes.sus_programas(base, informe.id)), int(cuenta.get("calc.grupos_mes", 0)),
                               int(cuenta.get("calc.beneficiados_mes", 0)), len(suyas), sum(d.personas or 0 for d in suyas), next(iter(creados), None)))
    return sorted(hallados, key=lambda d: d.informe.oficina.lower())

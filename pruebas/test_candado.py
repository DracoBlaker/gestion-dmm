import subprocess
import sys
from pathlib import Path

from cmc.candado import Candado

PROGRAMA = Path(__file__).resolve().parent.parent / "programa"
OTRO = ("import sys, os; sys.path.insert(0, sys.argv[1]); from pathlib import Path; "
        "from cmc.candado import Candado; c = Candado(Path(sys.argv[2])); "
        "print(c.tomar(), flush=True); os._exit(1)")  # termina de golpe, sin soltarlo


def otro_programa(archivo):
    orden = [sys.executable, "-c", OTRO, str(PROGRAMA), str(archivo)]
    return subprocess.run(orden, capture_output=True, text=True).stdout.strip()


def test_uno_a_la_vez_y_un_cierre_de_golpe_no_deja_bloqueado(tmp_path):
    archivo = tmp_path / "en-uso.lock"
    mio = Candado(archivo)
    assert mio.tomar()
    assert otro_programa(archivo) == "False"
    mio.soltar()
    assert otro_programa(archivo) == "True"
    assert mio.tomar()

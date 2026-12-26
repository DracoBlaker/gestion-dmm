#!/usr/bin/env bash
# Publica un instalador ya probado, para que los equipos lo encuentren con «Buscar actualizaciones».
# Uso: PYTHON=/ruta/python empaquetado/publicar.sh "carpeta/Instalar Gestión DMM X.exe" https://github.com/…/gestion-dmm.git
set -euo pipefail
instalador="$(realpath "$1")"; destino="$2"; py="${PYTHON:-python3}"
raiz="$(dirname "$(dirname "$(realpath "$0")")")"
carpeta="$(mktemp -d)"; trap 'rm -rf "$carpeta"' EXIT

PYTHONPATH="$raiz/programa" QT_QPA_PLATFORM=offscreen "$py" -B - "$instalador" "$carpeta" <<'FIN'
import hashlib, json, shutil, sys
from pathlib import Path
from cmc import VERSION
from cmc.pantallas.novedades import NOVEDADES

instalador, carpeta = Path(sys.argv[1]), Path(sys.argv[2])
if VERSION not in instalador.name:
    sys.exit(f"El instalador no es de la versión {VERSION}")
nombre = f"Instalar-Gestion-DMM-{VERSION}.exe"
shutil.copyfile(instalador, carpeta / nombre)
datos = {"version": VERSION, "archivo": nombre, "sha256": hashlib.sha256(instalador.read_bytes()).hexdigest(),
         "novedades": [titulo for _, titulo, _ in NOVEDADES]}
(carpeta / "ultima.json").write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
FIN

# La rama tiene un solo commit y se reemplaza entera: así el repositorio no crece con cada instalador.
cd "$carpeta"
git init -q -b instaladores
git add .
git commit -q -m "${MENSAJE:-Instalador de la versión más reciente}"
git push -q --force "$destino" instaladores

#!/usr/bin/env bash
# Arma el instalador de Windows desde Linux.
# Necesita: python 3.13 con PySide6-Essentials, lxml, cryptography, spylls, pypdfium2 y ziglang; nsis; curl; unzip.
# Uso: PYTHON=/ruta/python empaquetado/construir.sh carpeta_de_trabajo
set -euo pipefail
aqui="$(cd "$(dirname "$0")" && pwd)"; raiz="$(dirname "$aqui")"
trabajo="$(mkdir -p "$1" && cd "$1" && pwd)"; py="${PYTHON:-python3}"
version="$(sed -n 's/^VERSION = "\(.*\)"/\1/p' "$raiz/programa/cmc/__init__.py")"
PYTHON_WIN=3.13.17 QT_WIN=6.12.1 CRIPTO_WIN=51.0.1 LXML_WIN="${LXML_WIN:-}"
app="$trabajo/app"; rm -rf "$app"; mkdir -p "$app" "$trabajo/descargas" "$trabajo/paquetes"

# 1. Python para Windows, desde su paquete oficial de NuGet.
[ -f "$trabajo/descargas/python.zip" ] || curl -fsSL -o "$trabajo/descargas/python.zip" \
  "https://api.nuget.org/v3-flatcontainer/python/$PYTHON_WIN/python.$PYTHON_WIN.nupkg"
unzip -qo "$trabajo/descargas/python.zip" 'tools/*' -d "$trabajo/python"
cp -r "$trabajo/python/tools" "$app/runtime"
rm -rf "$app/runtime/"{include,libs} "$app/runtime/Lib/"{test,ensurepip,idlelib,tkinter,turtledemo,venv,site-packages}
rm -f "$app/runtime/DLLs/"{_tkinter.pyd,tcl*.dll,tk*.dll,_test*.pyd}

# 2. Bibliotecas para Windows, solo con las partes que se usan.
"$py" -m pip download -q --no-deps --platform win_amd64 --python-version 3.13 --only-binary=:all: \
  -d "$trabajo/descargas" "PySide6-Essentials==$QT_WIN" "shiboken6==$QT_WIN" "lxml${LXML_WIN:+==$LXML_WIN}" \
  "cryptography==$CRIPTO_WIN" cffi spylls==0.1.7 pypdfium2==5.16.0
for rueda in "$trabajo/descargas/"*.whl; do unzip -qo "$rueda" -d "$trabajo/paquetes"; done
sitio="$app/runtime/Lib/site-packages"; mkdir -p "$sitio/PySide6/plugins/"{platforms,styles,imageformats} "$sitio/PySide6/translations"
p="$trabajo/paquetes"
cp -r "$p/shiboken6" "$p/lxml" "$p/cryptography" "$p/cffi" "$p/"_cffi_backend*.pyd "$p/"*.dist-info "$sitio/"
cp -r "$p/"pypdfium2{,_raw,_cfg}* "$sitio/"
cp -r "$p/spylls" "$sitio/"; rm -rf "$sitio/spylls/hunspell/data/"{en,ru,sv}  # el de español va en programa/diccionario
rm -rf "$sitio/lxml/"{includes,isoschematron,html}
cp "$p/PySide6/"{__init__.py,_config.py,_git_pyside_version.py,pyside6.abi3.dll,Qt{Core,Gui,Widgets,PrintSupport}.pyd,Qt6{Core,Gui,Widgets,PrintSupport}.dll,msvcp140*.dll,vcruntime140*.dll} "$sitio/PySide6/"
cp "$p/PySide6/plugins/platforms/qwindows.dll" "$sitio/PySide6/plugins/platforms/"
cp "$p/PySide6/plugins/imageformats/"{qjpeg,qico}.dll "$sitio/PySide6/plugins/imageformats/"
cp "$p/PySide6/translations/qtbase_es.qm" "$sitio/PySide6/translations/"

# Solo se puede cargar código de estas carpetas. python.exe no hace falta: abre el lanzador.
printf 'Lib\r\nDLLs\r\nLib\\site-packages\r\n..\\programa\r\n' > "$app/runtime/python313._pth"
rm -f "$app/runtime/"python*.exe

# 3. El programa, ya compilado para que abra más rápido la primera vez.
cp -r "$raiz/programa" "$app/programa"
find "$app" -name __pycache__ -prune -exec rm -rf {} +
"$py" -m compileall -q --invalidation-mode unchecked-hash "$app/runtime/Lib" "$app/programa" || true

# La ortografía se comprueba con lo que se va a entregar: si falta algo, no hay instalador.
"$py" -I -B -c "
import sys; sys.path.insert(0, sys.argv[1])
from spylls.hunspell import Dictionary
d = Dictionary.from_files(sys.argv[2])
assert d.lookup('horario') and not d.lookup('orarrio')" "$sitio" "$app/programa/diccionario/es_GT"

# Lo que piden las bibliotecas de PDF tiene que estar en la entrega.
for pieza in $(grep -rhoE '(from|import) pypdfium2[a-z_]*' "$sitio/pypdfium2" "$sitio/pypdfium2_raw" --include='*.py' | awk '{print $2}' | sort -u); do
  [ -e "$sitio/$pieza" ] || [ -e "$sitio/$pieza.py" ] || { echo "Falta $pieza en la entrega"; exit 1; }
done

# 4. El .exe que lo abre y el instalador.
"$py" "$aqui/icono.py" "$trabajo"
cp "$aqui/"{lanzador.c,lanzador.rc,lanzador.manifest,instalador.nsi} "$trabajo/"
cd "$trabajo"
sed -e "s/VERSION_COMAS/${version//./,},0/" -e "s/VERSION_TEXTO/\"$version\"/" "$aqui/lanzador.rc" > lanzador.rc
"$py" -m ziglang cc -target x86_64-windows-gnu -municode -Wl,--subsystem,windows -Os -s -o "app/Gestión DMM.exe" lanzador.c lanzador.rc
cp icono.ico "$app/programa/icono.ico"
export LC_ALL=C.UTF-8  # sin esto, makensis no acepta el acento del nombre
salida="$trabajo/Instalar Gestión DMM $version.exe"
makensis -V2 -INPUTCHARSET UTF8 "-DVERSION=$version" "-DORIGEN=$app" "-DSALIDA=$salida" instalador.nsi
du -sh "$app" "$salida"

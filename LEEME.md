# Gestión DMM

Sistema de escritorio para llevar personas, cursos y actividades. Se organiza en «proyectos»: cada uno
agrupa las herramientas, los requisitos, los grupos y los documentos de un curso o trabajo.
Las personas son comunes a todos. El Centro de Computación y el CECMERT son dos proyectos con su propia
configuración; no son el modelo para los demás.

En pantalla se dice «proyecto» y «ficha»; en el código y en la base siguen siendo `programa` y `persona`.

## Carpetas

- `programa/inicio.py`: primer archivo que se ejecuta.
- `programa/cmc/`: el código, dividido en `pantallas`, `tareas`, `reglas`, `datos` y `documentos`.
- `programa/plantillas/`: planilla de cursos, planilla de actividades, planilla de inscripción e informe, vacíos.
- `programa/imagenes/`: logotipos de la oficina que se pueden elegir en Ajustes.
- `programa/diccionario/`: ortografía en español (proyecto RLA-ES, ver su licencia).
- `pruebas/`: comprobaciones automáticas.
- `empaquetado/`: lo que arma el instalador de Windows. El ícono del programa sale de `logo.png`.

## Trabajar con el código

Se necesita Python 3.13.

    pip install PySide6-Essentials==6.12.1 lxml cryptography spylls pypdfium2 pytest
    python programa/inicio.py          abrir el programa
    python -m pytest pruebas           correr las pruebas
    empaquetado/construir.sh trabajo   armar el instalador (en Linux, con nsis y ziglang)

Para no tocar los datos del equipo al probar, indique otra carpeta en la variable `CMC_DATOS`.

## Cómo se agregan cosas

- Una herramienta para los programas: se crea su página en `pantallas/`, se describe en `HERRAMIENTAS`
  (`reglas/catalogos.py`) y se suma a `DE_PROGRAMA`, en `pantallas/ventana.py`. Si es parte de otra, no lleva
  página: se indica cuál `necesita` y se pregunta con `programa.usa("…")`.
- Un requisito o valor habitual de los programas: en `Parametros` (`reglas/requisitos.py`) y en su ventana.
- Un filtro u orden para las listas de personas: en `FILTROS` y `ORDENES`, de `datos/filtros.py`.
- La explicación de una pantalla o de un dato (el «?»): en `pantallas/ayudas.py`.
- El menú del botón derecho de una tabla: con `con_menu`, de `pantallas/controles.py`.
- Una actividad: sus datos en `datos/actividades.py`, sus reglas en `reglas/actividades.py` y su pantalla en
  `pantallas/actividad.py`. Agregar asistentes y copiar una hoja firmada, en `pantallas/asistentes.py`.
- Otra forma de exportar: en `formas_de_exportar`, de `pantallas/listas.py`; aparece en todas las pantallas.
- Imprimir una lista o un PDF: con `imprimir_lista` e `imprimir_pdf`, de `pantallas/imprimir.py`.
- Un nombre que se escribe con tilde: en `reglas/nombres.py`.
- Un control nuevo (lista, tabla, opciones): en `pantallas/controles.py`. Los campos para escribir,
  en `pantallas/escritura.py`. Los colores, en `pantallas/estilo.py`.
- Un dato de la persona: columna nueva en `datos/esquema/`, y se agrega a `CAMPOS` en `datos/personas.py`.
- Un proyecto se crea desde la pantalla «Proyectos»; no hace falta tocar el código.
- Un tema de color: una línea en `TEMAS`, de `pantallas/temas.py`. Las pantallas usan nombres de color, nunca un número.
- Un ícono: el dibujo en `pantallas/iconos/` y la palabra con que empieza el botón en `POR_PALABRA`, de `pantallas/iconos.py`.
- Un atajo del teclado: en `ATAJOS`, de `pantallas/atajos.py`.
- Un filtro de actividades: en `datos/filtros_de_actividades.py`.
- Algo que se pueda deshacer: se pasa la función que lo revierte a `self.hecho(mensaje, deshacer)`. Para lo que solo cambia
  datos basta `base.deshacer_lote(lote)`.
- Una acción que se usa poco: en `_mas`, de su lista; se abre con `boton_mas`, de `pantallas/piezas.py`.
- Un campo de la planilla de inscripción: la marca en `plantillas/inscripcion.docx` y su dato en `tareas/inscripcion.py`.
- Algo que se programa por horas o días: en `tareas/programados.py`; lo revisa cada minuto `pantallas/ventana.py`.
- Lo que cada equipo recuerda (tema, anchos, filtros): con `PREFERENCIAS`, de `datos/preferencias.py`.
- Lo que se anuncia de una versión: `NOVEDADES`, de `pantallas/novedades.py`. Se muestra una sola vez por versión.
- Un dato que falta y a dónde lleva: en `por_completar`, de `tareas/mes.py`; la barra es `pantallas/recorrido.py`.
- Una región para los teléfonos: en `REGIONES`, de `reglas/telefonos.py`.
- El nombre del sistema está en `cmc/__init__.py`, en `rutas.py` y en `empaquetado/`.

## Publicar una versión

1. Cambiar `VERSION` y `ENTREGA` (`cmc/__init__.py`) y `NOVEDADES`; correr las pruebas y armar el instalador.
2. `empaquetado/publicar.sh` deja en la rama `instaladores` solo ese instalador y `ultima.json`, con su versión y su huella.

Los equipos la encuentran con «Buscar actualizaciones», en Ajustes (`tareas/actualizar.py`). Si el repositorio es público no se
necesita nada más; si es privado, cada equipo pide una vez un permiso de lectura.

## Cambiar la base de datos

Nunca se edita un archivo de `datos/esquema/` ya entregado. Se agrega el siguiente
(`012_…sql`). Al abrir, el programa copia la base y aplica lo que falte.

## Dónde quedan los datos en Windows

`%LOCALAPPDATA%\Gestión DMM\Datos`. Hasta la 0.7.0 la carpeta se llamaba `Sistema CMC`; se renombra sola. Desinstalar o actualizar no los borra.
Al lado están `Respaldos`, `Datos.equipo` (el código de este equipo) y, si alguna vez se restauró, `Datos anteriores …`.

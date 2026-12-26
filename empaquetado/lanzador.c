/* «Gestión DMM.exe»: el programa, con el Python que viene en su propia carpeta.
   Python se carga aquí mismo como biblioteca; por eso en el Administrador de tareas
   aparece el nombre del sistema y no «Python». No usa ni busca otro Python instalado.

   runtime\python313._pth dice de qué carpetas puede cargar código, y ninguna otra. */
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

typedef int (*PyMain)(int, wchar_t **);

static HMODULE cargar(const wchar_t *carpeta, const wchar_t *nombre) {
    static wchar_t ruta[32768];
    _snwprintf(ruta, 32767, L"%ls\\runtime\\%ls", carpeta, nombre);
    return LoadLibraryExW(ruta, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
}

int WINAPI wWinMain(HINSTANCE a, HINSTANCE b, LPWSTR c, int d) {
    static wchar_t exe[32768], carpeta[32768], inicio[32768];
    GetModuleFileNameW(NULL, exe, 32767);
    wcscpy(carpeta, exe);
    *wcsrchr(carpeta, L'\\') = 0;
    _snwprintf(inicio, 32767, L"%ls\\programa\\inicio.py", carpeta);

    /* Estas bibliotecas se cargan antes porque las demás las buscan por su nombre. */
    cargar(carpeta, L"vcruntime140.dll");
    cargar(carpeta, L"vcruntime140_1.dll");
    HMODULE python = cargar(carpeta, L"python313.dll");
    cargar(carpeta, L"python3.dll");
    PyMain principal = python ? (PyMain)(void *)GetProcAddress(python, "Py_Main") : NULL;
    if (!principal || GetFileAttributesW(inicio) == INVALID_FILE_ATTRIBUTES) {
        MessageBoxW(NULL, L"Faltan archivos del programa. Vuelva a instalarlo; sus datos no se borran.",
                    L"Gestión DMM", MB_ICONERROR);
        return 1;
    }

    /* El programa no usa consola. Sin esto, Python podría fallar si lo abre otro
       programa que le pase una entrada o salida que ya no sirve. */
    _wfreopen(L"NUL", L"r", stdin);
    _wfreopen(L"NUL", L"w", stdout);
    _wfreopen(L"NUL", L"w", stderr);

    wchar_t *orden[] = {exe, inicio, NULL};
    int codigo = principal(2, orden);
    /* Si falló, se avisa; si no, parecería que no pasó nada al hacer doble clic.
       El código 3 ya mostró su propio mensaje. */
    if (codigo != 0 && codigo != 3) {
        MessageBoxW(NULL, L"El programa no pudo iniciar en este equipo. Sus datos no se borraron.\n\n"
                    L"Avise para revisarlo e indique qu\u00e9 versi\u00f3n de Windows tiene.",
                    L"Gestión DMM", MB_ICONERROR);
    }
    return codigo;
}

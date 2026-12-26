; Instalador de un solo archivo. No pide permisos de administrador.
; El programa va en una carpeta y los datos en otra: actualizar o desinstalar
; nunca borra los datos.
Unicode true
!include MUI2.nsh
!define NOMBRE "Gestión DMM"
!define ANTERIOR "Sistema CMC"  ; su nombre hasta la 0.7.0
!define REGISTRO "Software\Microsoft\Windows\CurrentVersion\Uninstall\GestionDMM"
!define REGISTRO_ANTERIOR "Software\Microsoft\Windows\CurrentVersion\Uninstall\SistemaCMC"

Name "${NOMBRE}"
OutFile "${SALIDA}"
InstallDir "$LOCALAPPDATA\Programs\${NOMBRE}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON "icono.ico"
!define MUI_UNICON "icono.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${NOMBRE}.exe"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Spanish"
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=${LANG_SPANISH} "ProductName" "${NOMBRE}"
VIAddVersionKey /LANG=${LANG_SPANISH} "FileDescription" "Instalador de ${NOMBRE}"
VIAddVersionKey /LANG=${LANG_SPANISH} "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=${LANG_SPANISH} "LegalCopyright" "Dirección Municipal de la Mujer"

!macro RevisarAbierto un
Function ${un}RevisarAbierto
  ; El programa deja esta señal mientras está abierto (ver cmc/candado.py).
  System::Call 'kernel32::OpenMutexW(i 0x100000, i 0, w "SistemaCMC-abierto") p .r0'
  StrCmp $0 0 cerrado
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_ICONEXCLAMATION "Cierre ${NOMBRE} y vuelva a intentarlo." /SD IDOK
    SetErrorLevel 2
    Quit
  cerrado:
FunctionEnd
!macroend
!insertmacro RevisarAbierto ""
!insertmacro RevisarAbierto "un."

Function QuitarElAnterior
  ; Con el nombre nuevo ya copiado, se quita el programa que tenía el nombre anterior.
  ; Son las mismas carpetas que borra su desinstalador. Los datos están en otra parte y se quedan.
  StrCpy $1 "$LOCALAPPDATA\Programs\${ANTERIOR}"
  IfFileExists "$1\${ANTERIOR}.exe" 0 listo
    RMDir /r "$1\runtime"
    RMDir /r "$1\programa"
    Delete "$1\${ANTERIOR}.exe"
    Delete "$1\Desinstalar.exe"
    RMDir "$1"
    Delete "$DESKTOP\${ANTERIOR}.lnk"
    Delete "$SMPROGRAMS\${ANTERIOR}.lnk"
    DeleteRegKey HKCU "${REGISTRO_ANTERIOR}"
  listo:
FunctionEnd

Section
  Call RevisarAbierto
  ; La versión anterior se aparta y solo se borra cuando la nueva ya está copiada.
  RMDir /r "$INSTDIR\anterior"
  IfFileExists "$INSTDIR\runtime\*.*" 0 limpio
    CreateDirectory "$INSTDIR\anterior"
    ClearErrors
    Rename "$INSTDIR\runtime" "$INSTDIR\anterior\runtime"
    IfErrors 0 movido
      MessageBox MB_ICONEXCLAMATION "Cierre ${NOMBRE} y vuelva a ejecutar el instalador." /SD IDOK
      Abort
    movido:
    Rename "$INSTDIR\programa" "$INSTDIR\anterior\programa"
  limpio:
  SetOutPath "$INSTDIR"
  File /r "${ORIGEN}/*.*"
  RMDir /r "$INSTDIR\anterior"
  Call QuitarElAnterior
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  CreateShortcut "$DESKTOP\${NOMBRE}.lnk" "$INSTDIR\${NOMBRE}.exe"
  CreateShortcut "$SMPROGRAMS\${NOMBRE}.lnk" "$INSTDIR\${NOMBRE}.exe"
  WriteRegStr HKCU "${REGISTRO}" "DisplayName" "${NOMBRE}"
  WriteRegStr HKCU "${REGISTRO}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${REGISTRO}" "DisplayIcon" "$INSTDIR\${NOMBRE}.exe"
  WriteRegStr HKCU "${REGISTRO}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegDWORD HKCU "${REGISTRO}" "NoModify" 1
  WriteRegDWORD HKCU "${REGISTRO}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Call un.RevisarAbierto
  ; Solo se borran las carpetas del programa. Los datos se quedan.
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\programa"
  Delete "$INSTDIR\${NOMBRE}.exe"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\${NOMBRE}.lnk"
  Delete "$SMPROGRAMS\${NOMBRE}.lnk"
  DeleteRegKey HKCU "${REGISTRO}"
  MessageBox MB_ICONINFORMATION "Se desinstaló ${NOMBRE}. Los datos se conservan en$\r$\n$LOCALAPPDATA\${NOMBRE}" /SD IDOK
SectionEnd

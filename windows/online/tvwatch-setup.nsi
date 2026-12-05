; TV Watch - NSIS instalator (online varianta): program + knihovny jsou uvnitr, Python 3.12 (embeddable) se stahne pri instalaci
; Preklad: makensis tvwatch-setup.nsi   (ve slozce windows\online)
Unicode true
!define APP_NAME    "TV Watch"
!define APP_VERSION "3.4"
!define APP_KEY     "TVWatch"
!define PY_VER      "3.12.8"
!define PY_URL      "https://www.python.org/ftp/python/${PY_VER}/python-${PY_VER}-embed-amd64.zip"
!define UNINST_KEY  "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_KEY}"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "out\TVWatch-${APP_VERSION}-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\TVWatch"
InstallDirRegKey HKCU "Software\${APP_KEY}" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ManifestDPIAware true
BrandingText "${APP_NAME} ${APP_VERSION}"

!include "MUI2.nsh"
!define MUI_ICON "tvwatch.ico"
!define MUI_UNICON "tvwatch.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN ""
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_RUN_TEXT "Spustit TV Watch"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Czech"
!insertmacro MUI_LANGUAGE "English"

Function LaunchApp
  SetOutPath "$INSTDIR\app"
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\app\run.py"'
FunctionEnd

Section "Install"
  SetOutPath "$INSTDIR"
  File "tvwatch.ico"
  RMDir /r "$INSTDIR\app"
  SetOutPath "$INSTDIR\app"
  File /r "stage\app\*"
  SetOutPath "$INSTDIR\lib"
  File /r "stage\lib\*"

  ; Python (embeddable) - stahne se z python.org
  DetailPrint "Stahuji Python ${PY_VER} ..."
  nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $$ErrorActionPreference=\"Stop\"; Invoke-WebRequest -UseBasicParsing -Uri ${PY_URL} -OutFile \"$INSTDIR\py.zip\"; Expand-Archive -Force -LiteralPath \"$INSTDIR\py.zip\" -DestinationPath \"$INSTDIR\python\"; Remove-Item -Force \"$INSTDIR\py.zip\""'
  Pop $0
  ${If} $0 != 0
    MessageBox MB_ICONSTOP "Nepodarilo se stahnout Python (kod $0). Zkontrolujte pripojeni k internetu a spustte instalator znovu."
    Abort
  ${EndIf}

  ; cesty pro embeddable Python (relativne k souboru _pth)
  FileOpen $1 "$INSTDIR\python\python312._pth" w
  FileWrite $1 "python312.zip$\r$\n.$\r$\n..\lib$\r$\n..\app$\r$\n"
  FileClose $1

  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateDirectory "$SMPROGRAMS\TV Watch"
  CreateShortcut "$SMPROGRAMS\TV Watch\TV Watch.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\run.py"' "$INSTDIR\tvwatch.ico" 0 SW_SHOWNORMAL "" "TV Watch"
  CreateShortcut "$SMPROGRAMS\TV Watch\Odinstalovat.lnk" "$INSTDIR\uninstall.exe"
  CreateShortcut "$DESKTOP\TV Watch.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\run.py"' "$INSTDIR\tvwatch.ico" 0
  WriteRegStr HKCU "Software\${APP_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME} ${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\tvwatch.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\TV Watch.lnk"
  RMDir /r "$SMPROGRAMS\TV Watch"
  RMDir /r "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\${APP_KEY}"
SectionEnd

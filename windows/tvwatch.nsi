; TV Watch – NSIS instalátor (Modern UI 2) s průvodcem a volbami.
; Překlad:  makensis windows\tvwatch.nsi (nebo makensis tvwatch.nsi po zkopírování do kořene)   (vyžaduje složku dist\TVWatch z PyInstalleru, viz build-windows.ps1)
Unicode true

; Cesty: skript funguje ve složce windows\ i zkopírovaný do kořene projektu (vedle tvwatch.ico)
!if /FileExists "..\tvwatch.ico"
  !define BASE "..\"
!else if /FileExists "tvwatch.ico"
  !define BASE ""
!else
  !error "Nenalezen tvwatch.ico - spust makensis ze slozky windows\ nebo z korene projektu."
!endif
!if /FileExists "${BASE}dist\TVWatch\TVWatch.exe"
!else
  !error "Chybi ${BASE}dist\TVWatch\TVWatch.exe - nejdriv sestavte program: windows\build-windows.bat (PyInstaller), pak teprve instalator."
!endif
!define APP_NAME     "TV Watch"
!define APP_VERSION  "3.3"
!define APP_EXE      "TVWatch.exe"
!define APP_KEY      "TVWatch"
!define COMPANY      "Marek Chromý"
!define UNINST_KEY   "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_KEY}"
!define RUN_KEY      "Software\Microsoft\Windows\CurrentVersion\Run"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "${BASE}installer\TVWatch-${APP_VERSION}-setup.exe"
SetCompressor /SOLID lzma
ManifestDPIAware true
BrandingText "${APP_NAME} ${APP_VERSION}"

VIProductVersion "${APP_VERSION}.0.0"
VIAddVersionKey "ProductName" "${APP_NAME}"
VIAddVersionKey "FileDescription" "${APP_NAME} – instalátor"
VIAddVersionKey "FileVersion" "${APP_VERSION}"
VIAddVersionKey "LegalCopyright" "${COMPANY}"

; --- instalace pro všechny uživatele / jen pro mě (stránka průvodce) ---
!define MULTIUSER_EXECUTIONLEVEL Highest
!define MULTIUSER_MUI
!define MULTIUSER_INSTALLMODE_COMMANDLINE
!define MULTIUSER_INSTALLMODE_INSTDIR "TVWatch"
!define MULTIUSER_INSTALLMODE_INSTDIR_REGISTRY_KEY "Software\${APP_KEY}"
!define MULTIUSER_INSTALLMODE_INSTDIR_REGISTRY_VALUENAME "InstallDir"
!define MULTIUSER_INSTALLMODE_DEFAULT_REGISTRY_KEY "Software\${APP_KEY}"
!define MULTIUSER_INSTALLMODE_DEFAULT_REGISTRY_VALUENAME "InstallDir"
!define MULTIUSER_USE_PROGRAMFILES64
!include MultiUser.nsh
!include MUI2.nsh
!include LogicLib.nsh
!include x64.nsh

!define MUI_ICON   "${BASE}tvwatch.ico"
!define MUI_UNICON "${BASE}tvwatch.ico"
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "$(T_RUN)"
!define MUI_STARTMENUPAGE_REGISTRY_ROOT SHCTX
!define MUI_STARTMENUPAGE_REGISTRY_KEY "Software\${APP_KEY}"
!define MUI_STARTMENUPAGE_REGISTRY_VALUENAME "StartMenuFolder"
!define MUI_STARTMENUPAGE_DEFAULTFOLDER "${APP_NAME}"

Var StartMenuFolder

!insertmacro MUI_PAGE_WELCOME
!insertmacro MULTIUSER_PAGE_INSTALLMODE
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_STARTMENU Application $StartMenuFolder
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "Czech"
!insertmacro MUI_LANGUAGE "Slovak"
!insertmacro MUI_LANGUAGE "English"

; --- texty ---
LangString T_RUN          ${LANG_CZECH}   "Spustit TV Watch"
LangString T_RUN          ${LANG_SLOVAK}  "Spustiť TV Watch"
LangString T_RUN          ${LANG_ENGLISH} "Launch TV Watch"
LangString S_MAIN         ${LANG_CZECH}   "TV Watch (povinné)"
LangString S_MAIN         ${LANG_SLOVAK}  "TV Watch (povinné)"
LangString S_MAIN         ${LANG_ENGLISH} "TV Watch (required)"
LangString S_FFMPEG       ${LANG_CZECH}   "ffmpeg (nahrávání, timeshift, hardwarové kódování)"
LangString S_FFMPEG       ${LANG_SLOVAK}  "ffmpeg (nahrávanie, timeshift, hardvérové kódovanie)"
LangString S_FFMPEG       ${LANG_ENGLISH} "ffmpeg (recording, timeshift, hardware encoding)"
LangString S_START        ${LANG_CZECH}   "Zástupce v nabídce Start"
LangString S_START        ${LANG_SLOVAK}  "Zástupca v ponuke Štart"
LangString S_START        ${LANG_ENGLISH} "Start menu shortcut"
LangString S_DESKTOP      ${LANG_CZECH}   "Zástupce na ploše"
LangString S_DESKTOP      ${LANG_SLOVAK}  "Zástupca na ploche"
LangString S_DESKTOP      ${LANG_ENGLISH} "Desktop shortcut"
LangString S_AUTORUN      ${LANG_CZECH}   "Spouštět při přihlášení do Windows (na pozadí)"
LangString S_AUTORUN      ${LANG_SLOVAK}  "Spúšťať pri prihlásení do Windows (na pozadí)"
LangString S_AUTORUN      ${LANG_ENGLISH} "Start at Windows sign-in (in background)"
LangString D_MAIN         ${LANG_CZECH}   "Program TV Watch – přehrávač, program (EPG), plánování."
LangString D_MAIN         ${LANG_SLOVAK}  "Program TV Watch – prehrávač, program (EPG), plánovanie."
LangString D_MAIN         ${LANG_ENGLISH} "TV Watch application – player, guide (EPG), scheduling."
LangString D_FFMPEG       ${LANG_CZECH}   "Potřebné pro nahrávání, překódování a timeshift. Bez něj půjde jen přehrávat."
LangString D_FFMPEG       ${LANG_SLOVAK}  "Potrebné pre nahrávanie, prekódovanie a timeshift. Bez neho pôjde len prehrávať."
LangString D_FFMPEG       ${LANG_ENGLISH} "Required for recording, transcoding and timeshift. Without it you can only watch."
LangString D_START        ${LANG_CZECH}   "Přidá TV Watch do nabídky Start."
LangString D_START        ${LANG_SLOVAK}  "Pridá TV Watch do ponuky Štart."
LangString D_START        ${LANG_ENGLISH} "Adds TV Watch to the Start menu."
LangString D_DESKTOP      ${LANG_CZECH}   "Vytvoří ikonu TV Watch na ploše."
LangString D_DESKTOP      ${LANG_SLOVAK}  "Vytvorí ikonu TV Watch na ploche."
LangString D_DESKTOP      ${LANG_ENGLISH} "Creates a TV Watch icon on the desktop."
LangString D_AUTORUN      ${LANG_CZECH}   "TV Watch se spustí minimalizovaný po přihlášení (kvůli plánovaným nahrávkám)."
LangString D_AUTORUN      ${LANG_SLOVAK}  "TV Watch sa spustí minimalizovaný po prihlásení (kvôli plánovaným nahrávkam)."
LangString D_AUTORUN      ${LANG_ENGLISH} "TV Watch starts minimized after sign-in (needed for scheduled recordings)."
LangString U_DELDATA      ${LANG_CZECH}   "Smazat také nastavení, seznamy kanálů a mezipaměť (%APPDATA%\TVWatch)?$\nNahrávky zůstanou zachovány."
LangString U_DELDATA      ${LANG_SLOVAK}  "Zmazať aj nastavenia, zoznamy kanálov a medzipamäť (%APPDATA%\TVWatch)?$\nNahrávky zostanú zachované."
LangString U_DELDATA      ${LANG_ENGLISH} "Also delete settings, channel lists and cache (%APPDATA%\TVWatch)?$\nRecordings are kept."
LangString E_RUNNING      ${LANG_CZECH}   "TV Watch právě běží. Zavřete ho (i v oznamovací oblasti) a zkuste to znovu."
LangString E_RUNNING      ${LANG_SLOVAK}  "TV Watch práve beží. Zavrite ho (aj v oznamovacej oblasti) a skúste to znova."
LangString E_RUNNING      ${LANG_ENGLISH} "TV Watch is running. Close it (also from the tray) and try again."

Function .onInit
  !insertmacro MULTIUSER_INIT
  !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd

Function un.onInit
  !insertmacro MULTIUSER_UNINIT
FunctionEnd

; Zavřený program je podmínka pro přepsání souborů
Function CheckRunning
  nsExec::ExecToStack 'cmd /c tasklist /FI "IMAGENAME eq ${APP_EXE}" | find /I "${APP_EXE}"'
  Pop $0
  ${If} $0 == 0
    MessageBox MB_ICONEXCLAMATION|MB_OK "$(E_RUNNING)"
    Abort
  ${EndIf}
FunctionEnd

Section "$(S_MAIN)" SecMain
  SectionIn RO
  Call CheckRunning
  SetOutPath "$INSTDIR"
  File /r /x ffmpeg "${BASE}dist\TVWatch\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr SHCTX "Software\${APP_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr SHCTX "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr SHCTX "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr SHCTX "${UNINST_KEY}" "Publisher" "${COMPANY}"
  WriteRegStr SHCTX "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr SHCTX "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr SHCTX "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe" /$MultiUser.InstallMode'
  WriteRegStr SHCTX "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /$MultiUser.InstallMode /S'
  WriteRegDWORD SHCTX "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD SHCTX "${UNINST_KEY}" "NoRepair" 1
SectionEnd

Section "$(S_FFMPEG)" SecFfmpeg
  SetOutPath "$INSTDIR\ffmpeg"
  File /nonfatal /r "${BASE}dist\TVWatch\ffmpeg\*.*"
SectionEnd

Section "$(S_START)" SecStart
  !insertmacro MUI_STARTMENU_WRITE_BEGIN Application
    CreateDirectory "$SMPROGRAMS\$StartMenuFolder"
    CreateShortcut "$SMPROGRAMS\$StartMenuFolder\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
    CreateShortcut "$SMPROGRAMS\$StartMenuFolder\Odinstalovat ${APP_NAME}.lnk" "$INSTDIR\uninstall.exe"
  !insertmacro MUI_STARTMENU_WRITE_END
SectionEnd

Section "$(S_DESKTOP)" SecDesktop
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
SectionEnd

Section /o "$(S_AUTORUN)" SecAutorun
  ; stejný klíč, který používá volba „Spustit při přihlášení“ v Nastavení aplikace
  WriteRegStr HKCU "${RUN_KEY}" "TVWatch" '"$INSTDIR\${APP_EXE}" --minimized'
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain}    "$(D_MAIN)"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecFfmpeg}  "$(D_FFMPEG)"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecStart}   "$(D_START)"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "$(D_DESKTOP)"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecAutorun} "$(D_AUTORUN)"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  nsExec::ExecToStack 'cmd /c tasklist /FI "IMAGENAME eq ${APP_EXE}" | find /I "${APP_EXE}"'
  Pop $0
  ${If} $0 == 0
    MessageBox MB_ICONEXCLAMATION|MB_OK "$(E_RUNNING)"
    Abort
  ${EndIf}
  RMDir /r "$INSTDIR"
  !insertmacro MUI_STARTMENU_GETFOLDER Application $StartMenuFolder
  Delete "$SMPROGRAMS\$StartMenuFolder\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\$StartMenuFolder\Odinstalovat ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\$StartMenuFolder"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  DeleteRegValue HKCU "${RUN_KEY}" "TVWatch"
  DeleteRegKey SHCTX "${UNINST_KEY}"
  DeleteRegKey SHCTX "Software\${APP_KEY}"
  ${IfNot} ${Silent}
    MessageBox MB_ICONQUESTION|MB_YESNO|MB_DEFBUTTON2 "$(U_DELDATA)" IDNO +2
    RMDir /r "$APPDATA\TVWatch"
  ${EndIf}
SectionEnd

; SuluCut-Setup.exe, built by packaging/build.sh (makensis). It copies SuluCut to C:\SuluCut (or a folder you pick),
; runs INSTALL-WINDOWS.bat /auto in a window you can watch (Python, what SuluCut needs, ffmpeg), and makes the
; desktop and Start menu icons. No administrator rights: everything goes into the folder you choose and your account.

Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"

!ifndef VERSION
  !define VERSION "1.0.0"
!endif
!ifndef SRC
  !define SRC "..\..\build\SuluCut"
!endif
!ifndef OUT
  !define OUT "..\..\dist\SuluCut-Setup.exe"
!endif

Name "SuluCut"
Caption "SuluCut ${VERSION} setup"
OutFile "${OUT}"
InstallDir "C:\SuluCut"
InstallDirRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\SuluCut" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "SuluCut ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "SuluCut"
VIAddVersionKey "FileDescription" "SuluCut setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT licence"

!define MUI_ICON "${SRC}/web/brand/sulucut.ico"
!define MUI_UNICON "${SRC}/web/brand/sulucut.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Welcome to SuluCut"
!define MUI_WELCOMEPAGE_TEXT "SuluCut turns long videos and live streams into captioned vertical clips.$\r$\n$\r$\nThis puts SuluCut in a folder of its own, then a window opens and sets it up: Python (if it is missing), what SuluCut needs, and ffmpeg. That takes a few minutes and needs the internet.$\r$\n$\r$\nNo administrator rights are needed."
!define MUI_DIRECTORYPAGE_TEXT_TOP "Pick a short folder that stays put, like C:\SuluCut. Long folder paths (over 100 characters) stop the speech model from loading on Windows."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Open SuluCut now"
!define MUI_FINISHPAGE_RUN_FUNCTION OpenSuluCut
!define MUI_FINISHPAGE_TEXT "SuluCut is installed. Open it from the SuluCut icon on your desktop or in the Start menu.$\r$\n$\r$\nFirst time: open the AI page, pick your AI service, paste your key and press Save. The first start downloads the speech model once (about 480 MB)."

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${SRC}/LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SuluCut"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "SuluCut requires 64-bit Windows."
    Abort
  ${EndIf}
FunctionEnd

Function .onVerifyInstDir
  StrLen $0 $INSTDIR
  ${If} $0 > 100
    Abort
  ${EndIf}
FunctionEnd

Section "SuluCut" SecMain
  SetOutPath "$INSTDIR"
  ; the program; a .env, storage.json and the data folder already there (your keys, videos and clips) are left alone
  File /r "${SRC}/*"
  WriteUninstaller "$INSTDIR\Uninstall SuluCut.exe"

  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "SuluCut"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "SuluCut"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\web\brand\sulucut.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall SuluCut.exe"'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1

  DetailPrint "Setting SuluCut up in a new window (Python, what it needs, ffmpeg). This takes a few minutes..."
  ExecWait '"$SYSDIR\cmd.exe" /c ""$INSTDIR\INSTALL-WINDOWS.bat" /auto"' $0
  ${If} $0 != 0
    MessageBox MB_ICONEXCLAMATION|MB_OK "SuluCut's files are in place, but setting it up didn't finish (no internet, or Python couldn't be installed).$\r$\n$\r$\nOpen $INSTDIR and double-click INSTALL-WINDOWS.bat to try again." /SD IDOK
  ${EndIf}

  ; icons: straight to SuluCut's own Python (no black window), or the .bat if setup didn't finish
  ${If} ${FileExists} "$INSTDIR\.venv\Scripts\pythonw.exe"
    CreateShortCut "$DESKTOP\SuluCut.lnk" "$INSTDIR\.venv\Scripts\pythonw.exe" "-m studio.launch" "$INSTDIR\web\brand\sulucut.ico" 0
    CreateDirectory "$SMPROGRAMS\SuluCut"
    CreateShortCut "$SMPROGRAMS\SuluCut\SuluCut.lnk" "$INSTDIR\.venv\Scripts\pythonw.exe" "-m studio.launch" "$INSTDIR\web\brand\sulucut.ico" 0
  ${Else}
    CreateShortCut "$DESKTOP\SuluCut.lnk" "$INSTDIR\START-SULUCUT.bat" "" "$INSTDIR\web\brand\sulucut.ico" 0
    CreateDirectory "$SMPROGRAMS\SuluCut"
    CreateShortCut "$SMPROGRAMS\SuluCut\SuluCut.lnk" "$INSTDIR\START-SULUCUT.bat" "" "$INSTDIR\web\brand\sulucut.ico" 0
  ${EndIf}
  CreateShortCut "$SMPROGRAMS\SuluCut\SuluCut on my Wi-Fi (phones and tablets).lnk" "$INSTDIR\START-SULUCUT-WIFI.bat" "" "$INSTDIR\web\brand\sulucut.ico" 0
  CreateShortCut "$SMPROGRAMS\SuluCut\SuluCut online (from anywhere).lnk" "$INSTDIR\ONLINE-SULUCUT.bat" "" "$INSTDIR\web\brand\sulucut.ico" 0
  CreateShortCut "$SMPROGRAMS\SuluCut\Uninstall SuluCut.lnk" "$INSTDIR\Uninstall SuluCut.exe"
SectionEnd

Function OpenSuluCut
  ${If} ${FileExists} "$INSTDIR\.venv\Scripts\pythonw.exe"
    Exec '"$INSTDIR\.venv\Scripts\pythonw.exe" -m studio.launch'
  ${Else}
    Exec '"$SYSDIR\cmd.exe" /c ""$INSTDIR\START-SULUCUT.bat""'
  ${EndIf}
FunctionEnd

Section "Uninstall"
  ; stop SuluCut if it is running from this folder, so its files can be removed
  nsExec::Exec '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -like \"$INSTDIR\.venv\*\" } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force }"'
  Delete "$DESKTOP\SuluCut.lnk"
  RMDir /r "$SMPROGRAMS\SuluCut"
  DeleteRegKey HKCU "${UNINST_KEY}"

  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete your videos, clips, AI key and settings?$\r$\n$\r$\nChoose No to keep them in $INSTDIR, so a new install picks them up." /SD IDNO IDYES wipe
  ; keep the data folder, .env and storage.json; remove the program
  RMDir /r "$INSTDIR\studio"
  RMDir /r "$INSTDIR\web"
  RMDir /r "$INSTDIR\website"
  RMDir /r "$INSTDIR\tools"
  RMDir /r "$INSTDIR\tests"
  RMDir /r "$INSTDIR\docs"
  RMDir /r "$INSTDIR\deploy"
  RMDir /r "$INSTDIR\packaging"
  RMDir /r "$INSTDIR\.github"
  RMDir /r "$INSTDIR\.venv"
  Delete "$INSTDIR\*.bat"
  Delete "$INSTDIR\*.sh"
  Delete "$INSTDIR\*.command"
  Delete "$INSTDIR\*.md"
  Delete "$INSTDIR\*.txt"
  Delete "$INSTDIR\*.yml"
  Delete "$INSTDIR\vercel.json"
  Delete "$INSTDIR\sulucut-build.json"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\Dockerfile"
  Delete "$INSTDIR\.env.example"
  Delete "$INSTDIR\.dockerignore"
  Delete "$INSTDIR\.gitattributes"
  Delete "$INSTDIR\.gitignore"
  Delete "$INSTDIR\Uninstall SuluCut.exe"
  Goto done
  wipe:
  RMDir /r "$INSTDIR"
  done:
SectionEnd

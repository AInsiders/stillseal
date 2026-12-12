Unicode true
!include "MUI2.nsh"

!ifndef PAYLOAD
  !error "Pass /DPAYLOAD=path to the portable Stillseal folder."
!endif
!ifndef OUTFILE
  !error "Pass /DOUTFILE=path for the setup program."
!endif
!ifndef APPICON
  !error "Pass /DAPPICON=path to stillseal.ico."
!endif

Name "StillSeal"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\StillSeal"
RequestExecutionLevel user
SetCompressor zlib
ManifestDPIAware true
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "StillSeal"
VIAddVersionKey "CompanyName" "A.Insiders Network"
VIAddVersionKey "LegalCopyright" "Copyright (c) 2026 A.Insiders Network. All rights reserved."
VIAddVersionKey "FileDescription" "StillSeal Setup"
VIAddVersionKey "FileVersion" "1.0.0.0"
VIAddVersionKey "ProductVersion" "1.0"

!define MUI_ICON "${APPICON}"
!define MUI_UNICON "${APPICON}"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Install StillSeal"
!define MUI_WELCOMEPAGE_TEXT "Setup installs StillSeal for this Windows account and adds Start Menu and Desktop shortcuts.$\r$\n$\r$\nYour vault stays in your profile. Uninstall removes the program only."
!define MUI_FINISHPAGE_TITLE "StillSeal is ready"
!define MUI_FINISHPAGE_TEXT "You can open StillSeal from the Start Menu, the Desktop shortcut, or the button below."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Stillseal.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open StillSeal"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "StillSeal"
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\StillSeal.lnk" "$INSTDIR\Stillseal.exe" "" "$INSTDIR\Stillseal.exe" 0
  CreateShortcut "$DESKTOP\StillSeal.lnk" "$INSTDIR\Stillseal.exe" "" "$INSTDIR\Stillseal.exe" 0
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "DisplayName" "StillSeal"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "DisplayVersion" "1.0"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "Publisher" "StillSeal"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\StillSeal.lnk"
  Delete "$SMPROGRAMS\StillSeal.lnk"
  Delete "$DESKTOP\Stillseal.lnk"
  Delete "$SMPROGRAMS\Stillseal.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt"
  SetOutPath "$TEMP"
  RMDir /r "$INSTDIR"
SectionEnd

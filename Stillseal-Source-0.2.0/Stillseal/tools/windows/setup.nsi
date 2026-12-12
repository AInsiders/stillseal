Unicode true
Name "StillSeal"
OutFile "STILLSEAL_OUTPUT"
InstallDir "$PROGRAMFILES64\StillSeal"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
ShowInstDetails show
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "StillSeal"
VIAddVersionKey "CompanyName" "A.Insiders Network"
VIAddVersionKey "LegalCopyright" "Copyright (c) 2026 A.Insiders Network. All rights reserved."
VIAddVersionKey "FileDescription" "StillSeal Setup"
VIAddVersionKey "FileVersion" "1.0.0.0"
VIAddVersionKey "ProductVersion" "1.0"
Page instfiles
UninstPage uninstConfirm
UninstPage instfiles

Section "StillSeal"
  SetRegView 64
  IfFileExists "$INSTDIR\*.*" 0 fresh
    MessageBox MB_ICONSTOP "Uninstall the existing StillSeal application first. Its vault stays in your Windows profile."
    SetErrorLevel 1
    Abort
  fresh:
  SetOutPath "$INSTDIR"
  File /r "STILLSEAL_PAYLOAD\*.*"
  ExecWait '"$INSTDIR\Stillseal.exe" --install-isolation' $0
  IntCmp $0 0 installed
    SetOutPath "$TEMP"
    RMDir /r "$INSTDIR"
    MessageBox MB_ICONSTOP "StillSeal could not register offline filters. Check the Base Filtering Engine service."
    SetErrorLevel 1
    Abort
  installed:
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  SetShellVarContext all
  CreateDirectory "$SMPROGRAMS\StillSeal"
  CreateShortcut "$SMPROGRAMS\StillSeal\StillSeal.lnk" "$INSTDIR\Stillseal.exe"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "DisplayName" "StillSeal"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "DisplayVersion" "1.0"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  SetRegView 64
  ExecWait '"$INSTDIR\Stillseal.exe" --remove-isolation' $0
  IntCmp $0 0 removed
    MessageBox MB_ICONSTOP "StillSeal could not remove its offline filters. Check the Base Filtering Engine service."
    SetErrorLevel 1
    Abort
  removed:
  SetShellVarContext all
  Delete "$SMPROGRAMS\StillSeal\StillSeal.lnk"
  Delete "$SMPROGRAMS\Stillseal Rebuilt\Stillseal.lnk"
  RMDir "$SMPROGRAMS\StillSeal"
  RMDir "$SMPROGRAMS\Stillseal Rebuilt"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\StillsealRebuilt"
  SetOutPath "$TEMP"
  RMDir /r "$INSTDIR"
SectionEnd

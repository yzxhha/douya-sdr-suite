; Douya SDR 套件（简体中文版）NSIS 安装脚本
; 用法：makensis 打包配置/installer_zh.nsi
!define APP_NAME "DouyaSDRSuite"
!define APP_VERSION "1.0.0"
!define APP_PUBLISHER "Douya"
!define APP_EXE "DouyaSDRSuite.exe"
!define APP_URL "https://github.com/yzxhha/douya-sdr-suite"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "..\dist\DouyaSDRSuite_安装程序_${APP_VERSION}.exe"
InstallDir "$PROGRAMFILES64\DouyaSDRSuite"
InstallDirRegKey HKLM "Software\DouyaSDRSuite" "InstallDir"
RequestExecutionLevel admin
Unicode true

!include "MUI2.nsh"
!define MUI_ICON "..\资源\icon.ico"
!define MUI_UNICON "..\资源\icon.ico"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Section "主程序" SEC_MAIN
  SectionIn RO
  SetOutPath "$INSTDIR"
  File "..\dist\${APP_EXE}"
  File "..\资源\icon.ico"
  WriteRegStr HKLM "Software\DouyaSDRSuite" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DouyaSDRSuite" \
      "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DouyaSDRSuite" \
      "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DouyaSDRSuite" \
      "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DouyaSDRSuite" \
      "URLInfoAbout" "${APP_URL}"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DouyaSDRSuite" \
      "UninstallString" "$INSTDIR\uninstall.exe"
  WriteUninstaller "$INSTDIR\uninstall.exe"
SectionEnd

Section "桌面快捷方式" SEC_DESK
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\icon.ico"
SectionEnd

Section "Uninstall"
  Delete "$INSTDIR\${APP_EXE}"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\Uninstall\DouyaSDRSuite"
  DeleteRegKey HKLM "Software\DouyaSDRSuite"
SectionEnd

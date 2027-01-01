Unicode True
SetCompressor /SOLID lzma
SetCompressorDictSize 64

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"

!define APP_NAME "Zero Player 播放器"
!define APP_VERSION "1.3.0"
!define APP_PUBLISHER "zeroapp"
!define APP_EXE "ZeroPlayer.exe"
!define APP_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\ZeroPlayer"
!define DIST_DIR "..\dist\ZeroPlayer"
!define ASSETS_DIR "..\assets"

Name "${APP_NAME}"
Caption "${APP_NAME} v${APP_VERSION} 安装程序"
BrandingText "Zero Player · 全格式本地播放器"
OutFile "..\dist\ZeroPlayer_v${APP_VERSION}_Setup.exe"
InstallDir "$PROGRAMFILES64\Zero Player"
InstallDirRegKey HKLM "Software\ZeroPlayer" "InstallDir"
RequestExecutionLevel admin

!define MUI_ABORTWARNING
!define MUI_ICON "${ASSETS_DIR}\zero_player.ico"
!define MUI_UNICON "${ASSETS_DIR}\zero_player.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${ASSETS_DIR}\installer_sidebar.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${ASSETS_DIR}\installer_sidebar.bmp"
!define MUI_WELCOMEPAGE_TITLE "欢迎安装 ${APP_NAME}"
!define MUI_WELCOMEPAGE_TEXT "Zero Player 是一款面向 Windows 10/11 的本地音视频播放器：支持 157 种音视频格式、4K 120 帧、HDR10 与杜比视界色调映射、外挂字幕、歌词逐行平滑放大高亮，以及 Windows 任务栏媒体控制与系统媒体中心集成。$\r$\n$\r$\n本向导将把 ${APP_NAME} v${APP_VERSION} 安装到您的电脑。"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即启动 ${APP_NAME}"
!define MUI_FINISHPAGE_LINK "访问项目主页（Gitee）"
!define MUI_FINISHPAGE_LINK_LOCATION "https://gitee.com/zeroapp/zero-player"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Var UpdateMode

Function .onInit
  StrCpy $UpdateMode "0"
  ${GetParameters} $R0
  ${GetOptions} $R0 "/UPDATE=1" $R1
  ${If} $R1 != ""
    StrCpy $UpdateMode "1"
  ${EndIf}
  ${If} ${Silent}
    StrCpy $UpdateMode "1"
  ${EndIf}
  ${If} $UpdateMode == "1"
    ; 自动更新：等待主程序完成数据落盘并退出，再兜底结束残留进程
    Sleep 1200
    nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /IM ${APP_EXE}'
    Pop $0
  ${EndIf}
FunctionEnd

Section "Zero Player 播放器（核心程序）" SecMain
  SectionIn RO
  SetShellVarContext all
  SetOutPath "$INSTDIR"
  File /r "${DIST_DIR}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  WriteRegStr HKLM "Software\ZeroPlayer" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "Software\ZeroPlayer" "Version" "${APP_VERSION}"

  WriteRegStr HKLM "${APP_UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM "${APP_UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "${APP_UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "${APP_UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKLM "${APP_UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${APP_UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${APP_UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegStr HKLM "${APP_UNINST_KEY}" "URLInfoAbout" "https://gitee.com/zeroapp/zero-player"
  WriteRegDWORD HKLM "${APP_UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${APP_UNINST_KEY}" "NoRepair" 1

  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\App Paths\${APP_EXE}" "" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\App Paths\${APP_EXE}" "Path" "$INSTDIR"

  CreateDirectory "$SMPROGRAMS\Zero Player"
  CreateShortCut "$SMPROGRAMS\Zero Player\Zero Player 播放器.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$DESKTOP\Zero Player 播放器.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0

  ${If} $UpdateMode == "1"
    ; 静默自动更新完成后重新启动新版本
    Exec '"$INSTDIR\${APP_EXE}"'
  ${EndIf}
SectionEnd

Function un.onInit
  SetShellVarContext all
FunctionEnd

Section "Uninstall"
  SetShellVarContext all

  Delete "$DESKTOP\Zero Player 播放器.lnk"
  Delete "$SMPROGRAMS\Zero Player\Zero Player 播放器.lnk"
  RMDir "$SMPROGRAMS\Zero Player"

  DeleteRegKey HKLM "${APP_UNINST_KEY}"
  DeleteRegKey HKLM "Software\ZeroPlayer"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\App Paths\${APP_EXE}"

  ; 清理当前用户下由播放器注册的文件关联与能力信息
  DeleteRegValue HKCU "Software\RegisteredApplications" "ZeroPlayer"
  DeleteRegKey HKCU "Software\ZeroPlayer"
  DeleteRegKey HKCU "Software\Classes\Applications\ZeroPlayer.exe"
  DeleteRegKey HKCU "Software\Classes\ZeroPlayer"
  StrCpy $R2 0
  un_assoc_loop:
    EnumRegKey $0 HKCU "Software\Classes" $R2
    StrCmp $0 "" un_assoc_done
    IntOp $R2 $R2 + 1
    StrCpy $1 $0 11
    StrCmp $1 "ZeroPlayer." 0 un_assoc_loop
    DeleteRegKey HKCU "Software\Classes\$0"
    Goto un_assoc_loop
  un_assoc_done:

  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\mpv"
  RMDir /r "$INSTDIR\assets"
  Delete "$INSTDIR\ZeroPlayer.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"

  ${IfNot} ${Silent}
    MessageBox MB_YESNO|MB_ICONQUESTION "是否同时删除个人媒体库、播放记录与全部设置？$\r$\n$\r$\n选择“否”将保留这些数据，重新安装后可继续使用。" IDNO un_keep_data
    RMDir /r "$APPDATA\ZeroPlayer"
    RMDir /r "$LOCALAPPDATA\ZeroPlayer"
  ${EndIf}
  un_keep_data:
SectionEnd

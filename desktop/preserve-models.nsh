; electron-builder normally removes the entire install tree, including downloaded
; models and runtime components. Remove only application files on upgrade and on
; an ordinary uninstall; keep downloaded models/components and user data.
; When the user ticks "delete personal files" in the uninstaller (or passes
; --delete-app-data), also remove the install tree, user data and app-managed
; model/cache files, including custom model/cache locations.

; An all-users installation can require elevation even to create a subfolder.
; Prepare the two download roots now so the installing account can use them
; later without elevation. Never change permissions on the app or existing data.
!macro customInstall
  ${If} $installMode == "all"
    System::Store "s"
    ; TOKEN_USER (TokenUser = 1) and its SID fit in 128 bytes. -4 is
    ; GetCurrentProcessToken(), the read-only process token pseudo-handle.
    System::Alloc 128
    Pop $0
    ${If} $0 P<> 0
      System::Call 'advapi32::GetTokenInformation(p -4, i 1, p r0, i 128, *i .r1) i.r2'
      ${If} $2 != 0
        System::Call '*$0(p .r1)'
        System::Call 'advapi32::ConvertSidToStringSidW(p r1, *p .r3) i.r2'
        ${If} $2 != 0
          System::Call 'kernel32::lstrcpynW(w .r1, p r3, i ${NSIS_MAX_STRLEN})'
          System::Call 'kernel32::LocalFree(p r3)'
          ; SYSTEM and administrators retain full access. Only this account
          ; gets read/write/execute here and Modify on downloaded children.
          StrCpy $3 "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;0x1201bf;;;$1)(A;OICIIO;0x1301bf;;;$1)"
          System::Call 'advapi32::ConvertStringSecurityDescriptorToSecurityDescriptorW(w r3, i 1, *p .r4, p 0) i.r2'
          ${If} $2 != 0
            ; The NSIS stub is x86 even when installing the x64 app.
            System::Call '*(i 12, p r4, i 0) p.r5'
            ${If} $5 P<> 0
              StrCpy $6 "$INSTDIR\models"
              System::Call 'kernel32::CreateDirectoryW(w r6, p r5)'
              StrCpy $6 "$INSTDIR\components"
              System::Call 'kernel32::CreateDirectoryW(w r6, p r5)'
              System::Free $5
            ${EndIf}
            System::Call 'kernel32::LocalFree(p r4)'
          ${EndIf}
        ${EndIf}
      ${EndIf}
      System::Free $0
    ${EndIf}
    System::Store "l"
  ${EndIf}
!macroend

!ifdef BUILD_UNINSTALLER
  Var DeletePersonalFilesCheckbox
  Var DeletePersonalFilesState
  Var DeletePersonalFilesActive
!endif

!macro customUnInit
  StrCpy $DeletePersonalFilesState "0"
!macroend

!macro customUnWelcomePage
  Function un.CaptionDeleteFilesPage
    StrCpy $R0 "Uninstall Caption Workbench"
    StrCpy $R1 "Choose uninstall options"
    StrCpy $R2 "Remove the application files from this computer."
    StrCpy $R3 "Delete personal files (downloaded models, projects, cache and settings)"
    StrCpy $R4 "Checked: downloaded models and runtime components, projects, recognition cache, settings, and files managed by this app in custom model or cache folders are permanently deleted. Videos you exported are not touched.$\r$\nUnchecked: only application files are removed; models, projects and settings are kept."
    ${If} $LANGUAGE == 2052
      StrCpy $R0 "卸载字幕工作台"
      StrCpy $R1 "选择卸载选项"
      StrCpy $R2 "将移除本机上的字幕工作台程序文件。"
      StrCpy $R3 "删除个人文件（下载的模型、项目、缓存和设置）"
      StrCpy $R4 "勾选：将永久删除已下载的模型与运行组件、项目与识别缓存、设置，以及自定义模型或缓存目录中由本应用管理的文件；你自己导出的视频不受影响。$\r$\n不勾选：只移除程序文件，保留模型、项目和设置。"
    ${ElseIf} $LANGUAGE == 1028
      StrCpy $R0 "解除安裝字幕工作台"
      StrCpy $R1 "選擇解除安裝選項"
      StrCpy $R2 "將移除本機上的字幕工作台程式檔案。"
      StrCpy $R3 "刪除個人檔案（下載的模型、專案、快取與設定）"
      StrCpy $R4 "勾選：將永久刪除已下載的模型與執行元件、專案與辨識快取、設定，以及自訂模型或快取資料夾中由本應用程式管理的檔案；你自己匯出的影片不受影響。$\r$\n不勾選：只移除程式檔案，保留模型、專案與設定。"
    ${EndIf}
    !insertmacro MUI_HEADER_TEXT "$R0" "$R1"
    nsDialogs::Create 1018
    Pop $0
    ${If} $0 == error
      Abort
    ${EndIf}
    ${NSD_CreateLabel} 0u 0u 280u 20u "$R2"
    Pop $0
    ${NSD_CreateCheckbox} 0u 26u 280u 22u "$R3"
    Pop $DeletePersonalFilesCheckbox
    ${NSD_CreateLabel} 12u 54u 268u 72u "$R4"
    Pop $0
    ${If} $DeletePersonalFilesState == "1"
      ${NSD_Check} $DeletePersonalFilesCheckbox
    ${EndIf}
    nsDialogs::Show
  FunctionEnd

  Function un.CaptionDeleteFilesLeave
    ${NSD_GetState} $DeletePersonalFilesCheckbox $DeletePersonalFilesState
    ${If} $DeletePersonalFilesState == "1"
      StrCpy $R0 "Delete personal files? This cannot be undone."
      ${If} $LANGUAGE == 2052
        StrCpy $R0 "确定要删除个人文件吗？$\r$\n$\r$\n已下载的模型、项目、缓存和设置将被永久删除，无法恢复。"
      ${ElseIf} $LANGUAGE == 1028
        StrCpy $R0 "確定要刪除個人檔案嗎？$\r$\n$\r$\n已下載的模型、專案、快取與設定將被永久刪除，無法復原。"
      ${EndIf}
      MessageBox MB_YESNO|MB_ICONEXCLAMATION|MB_DEFBUTTON2 "$R0" IDYES CaptionDeleteFilesConfirmed
      Abort
      CaptionDeleteFilesConfirmed:
    ${EndIf}
  FunctionEnd

  UninstPage custom un.CaptionDeleteFilesPage un.CaptionDeleteFilesLeave
!macroend

!macro customRemoveFiles
  SetOutPath "$TEMP"

  StrCpy $DeletePersonalFilesActive "0"
  ${IfNot} ${isUpdated}
    ${If} $DeletePersonalFilesState == "1"
    ${OrIf} ${isDeleteAppData}
      StrCpy $DeletePersonalFilesActive "1"
    ${EndIf}
  ${EndIf}

  ${If} $DeletePersonalFilesActive == "1"
    ${If} $installMode == "all"
      SetShellVarContext current
    ${EndIf}
    ${If} ${FileExists} "$INSTDIR\resources\runtime\python\python.exe"
      ExecWait '"$INSTDIR\resources\runtime\python\python.exe" -B -X utf8 -m caption_workbench.uninstall_cleanup "$APPDATA\${APP_PACKAGE_NAME}"' $R1
    ${EndIf}
    RMDir /r "$APPDATA\${APP_PACKAGE_NAME}"
    RMDir /r "$APPDATA\${APP_FILENAME}"
    RMDir /r "$LOCALAPPDATA\${APP_PACKAGE_NAME}-updater"
    RMDir /r "$LOCALAPPDATA\${APP_FILENAME}-updater"
    ${If} $installMode == "all"
      SetShellVarContext all
    ${EndIf}
  ${EndIf}

  Delete "$INSTDIR\${APP_EXECUTABLE_FILENAME}"
  Delete "$INSTDIR\${UNINSTALL_FILENAME}"
  Delete "$INSTDIR\uninstallerIcon.ico"
  Delete "$INSTDIR\chrome_100_percent.pak"
  Delete "$INSTDIR\chrome_200_percent.pak"
  Delete "$INSTDIR\d3dcompiler_47.dll"
  Delete "$INSTDIR\dxcompiler.dll"
  Delete "$INSTDIR\electron_wer.dll"
  Delete "$INSTDIR\ffmpeg.dll"
  Delete "$INSTDIR\icudtl.dat"
  Delete "$INSTDIR\LICENSE.electron.txt"
  Delete "$INSTDIR\LICENSES.chromium.html"
  Delete "$INSTDIR\resources.pak"
  Delete "$INSTDIR\snapshot_blob.bin"
  Delete "$INSTDIR\v8_context_snapshot.bin"
  Delete "$INSTDIR\vk_swiftshader_icd.json"
  Delete "$INSTDIR\vk_swiftshader.dll"
  Delete "$INSTDIR\vulkan-1.dll"
  RMDir /r "$INSTDIR\locales"
  RMDir /r "$INSTDIR\resources"
  RMDir "$INSTDIR"
  ${If} $DeletePersonalFilesActive == "1"
    RMDir /r "$INSTDIR"
  ${EndIf}
!macroend

; OLYQA's optional EXE surface. Payload, shortcuts, registry, uninstall and silent
; updates remain electron-builder's NSIS implementation.
!include nsDialogs.nsh
!include WinMessages.nsh
!include LogicLib.nsh

!ifndef BUILD_UNINSTALLER
!define MUI_CUSTOMFUNCTION_GUIINIT AroGuiInit
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT ""
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT ""

!macro customInstallMode
  StrCpy $isForceCurrentInstall "1"
!macroend

!macro customInstall
  ; Only MUI's own finish page turns this on. Without it the progress page waits
  ; for a Next button that is hidden.
  SetAutoClose true
  ${IfNot} ${Silent}
  ${AndIf} $AroMode != ""
    FileOpen $0 "$INSTDIR\resources\installer-appearance" w
    ${IfNot} ${Errors}
      FileWrite $0 "$AroMode"
      FileClose $0
    ${EndIf}
    ClearErrors
  ${EndIf}
!macroend
!endif

!macro AroColors control lightInk lightBg darkInk darkBg
  ${If} $AroDark == 1
    SetCtlColors ${control} ${darkInk} ${darkBg}
  ${Else}
    SetCtlColors ${control} ${lightInk} ${lightBg}
  ${EndIf}
!macroend

!macro AroModeButton x label mode
  ${NSD_CreateButton} ${x} 396 64 28 "${label}"
  Pop $0
  ${NSD_OnNotify} $0 AroDrawButton
  nsDialogs::SetUserData $0 "${mode}"
  ${NSD_OnClick} $0 AroChooseMode
!macroend

; Choose a path after electron-builder resolves the per-user installation mode.
!macro customPageAfterChangeDir
  Page custom AroWelcome AroWelcomeLeave

  ; Defined here, not at the top: every MUI page consumes this hook, and electron-builder's
  ; skipped install-mode page would take it. The next page is the progress page.
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW AroProgressShow

  Var AroPage
  Var AroPath
  Var AroBrowse
  Var AroDisclosure
  Var AroLaunch
  Var AroLaunchLabel
  Var AroFont
  Var AroButtonFont
  Var AroProgress
  Var AroBrandBitmap
  Var AroBrandLight
  Var AroBrandDark
  Var AroBrandControl
  Var AroMode
  Var AroDark
  Var AroBackground
  Var AroInk
  Var AroAccent
  Var AroAccentHover
  Var AroOnAccent
  Var AroTrack
  Var AroMuted
  Var AroHover

  Function AroGuiInit
    StrCpy $AroMode "system"
    ; One native caption on every page, painted in the page colour. It keeps dragging,
    ; minimize and close working while NSIS owns the progress page.
    ${NSD_RemoveStyle} $HWNDPARENT 0x00050000 ; WS_MAXIMIZEBOX | WS_THICKFRAME
    ${NSD_AddStyle} $HWNDPARENT 0x00CA0000 ; WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX
    ${NSD_AddExStyle} $HWNDPARENT 1 ; WS_EX_DLGMODALFRAME
    ; A blank small icon keeps the caption clean. The taskbar uses the big one.
    System::Call 'user32::CreateIcon(p 0, i 1, i 1, i 1, i 1, *i 255, *i 0) p.r0'
    SendMessage $HWNDPARENT 0x0080 0 $0 ; WM_SETICON, ICON_SMALL
    ; Centre a window whose client area is 600 x 440.
    System::Call '*(i 0, i 0, i 600, i 440) p.r0'
    System::Call 'user32::GetWindowLongW(p $HWNDPARENT, i -16) i.r1'
    System::Call 'user32::GetWindowLongW(p $HWNDPARENT, i -20) i.r2'
    System::Call 'user32::AdjustWindowRectEx(p r0, i r1, i 0, i r2)'
    System::Call '*$0(i.r1, i.r2, i.r3, i.r4)'
    System::Free $0
    IntOp $3 $3 - $1
    IntOp $4 $4 - $2
    System::Call 'user32::GetSystemMetrics(i 0) i.r1'
    System::Call 'user32::GetSystemMetrics(i 1) i.r2'
    IntOp $1 $1 - $3
    IntOp $1 $1 / 2
    IntOp $2 $2 - $4
    IntOp $2 $2 / 2
    System::Call 'user32::SetWindowPos(p $HWNDPARENT, p 0, i r1, i r2, i r3, i r4, i 0x24)'
    ; GDI+ draws the rounded buttons without jagged corners.
    System::Call '*(i 1, p 0, i 0, i 0) p.r0'
    System::Call 'gdiplus::GdiplusStartup(*p .r1, p r0, p 0)'
    System::Free $0
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 33, *i 2, i 4)'
    CreateFont $AroFont "Segoe UI" 11
    CreateFont $AroButtonFont "Segoe UI" 12
    InitPluginsDir
    File /oname=$PLUGINSDIR\aro-brand.bmp "${PROJECT_DIR}\packaging\nsis\brand.bmp"
    System::Call 'user32::LoadImageW(p 0, w "$PLUGINSDIR\aro-brand.bmp", i 0, i 0, i 0, i 16) p .r0'
    StrCpy $AroBrandLight $0
    File /oname=$PLUGINSDIR\aro-brand-dark.bmp "${PROJECT_DIR}\packaging\nsis\brand-dark.bmp"
    System::Call 'user32::LoadImageW(p 0, w "$PLUGINSDIR\aro-brand-dark.bmp", i 0, i 0, i 0, i 16) p .r0'
    StrCpy $AroBrandDark $0
    Call AroResolveAppearance
  FunctionEnd

  Function AroResolveAppearance
    StrCpy $AroDark 0
    ${If} $AroMode == "dark"
      StrCpy $AroDark 1
    ${ElseIf} $AroMode == "system"
      ReadRegDWORD $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Themes\Personalize" "AppsUseLightTheme"
      ${If} $0 == 0
        StrCpy $AroDark 1
      ${EndIf}
      ClearErrors
    ${EndIf}

    ; COLORREF is BGR. SetCtlColors takes RGB literals.
    ${If} $AroDark == 1
      ; OLYQA brand kit, dark: Charcoal #18181B, White, Electric Mint #4ADE80.
      StrCpy $AroBackground 0x1B1818
      StrCpy $AroInk 0xFFFFFF
      StrCpy $AroAccent 0x80DE4A
      StrCpy $AroAccentHover 0xACEF86
      StrCpy $AroOnAccent 0x141212
      StrCpy $AroTrack 0x2A2727
      StrCpy $AroMuted 0xAAA1A1
      StrCpy $AroHover 0x2A2727
      StrCpy $AroBrandBitmap $AroBrandDark
    ${Else}
      ; OLYQA brand kit, light: White, Deep Charcoal #121214, green #15803D
      ; (the kit's Signal Green, one step darker so white button text passes contrast).
      StrCpy $AroBackground 0xFFFFFF
      StrCpy $AroInk 0x141212
      StrCpy $AroAccent 0x3D8015
      StrCpy $AroAccentHover 0x346516
      StrCpy $AroOnAccent 0xFFFFFF
      StrCpy $AroTrack 0xE7E4E4
      StrCpy $AroMuted 0x7A7171
      StrCpy $AroHover 0xF5F4F4
      StrCpy $AroBrandBitmap $AroBrandLight
    ${EndIf}
  FunctionEnd

  Function AroPaintAppearance
    !insertmacro AroColors $HWNDPARENT 121214 FFFFFF FFFFFF 18181B
    !insertmacro AroColors $AroPage 121214 FFFFFF FFFFFF 18181B
    ${If} $AroPath != 0
      !insertmacro AroColors $AroPath 121214 F4F4F5 FFFFFF 27272A
      ${If} $AroDark == 1
        System::Call 'uxtheme::SetWindowTheme(p $AroPath, w "DarkMode_CFD", p 0)'
      ${Else}
        System::Call 'uxtheme::SetWindowTheme(p $AroPath, p 0, p 0)'
      ${EndIf}
    ${EndIf}
    ${If} $AroLaunch != 0
      !insertmacro AroColors $AroLaunch 121214 FFFFFF FFFFFF 18181B
      !insertmacro AroColors $AroLaunchLabel 121214 FFFFFF FFFFFF 18181B
    ${EndIf}
    SendMessage $AroBrandControl ${STM_SETIMAGE} ${IMAGE_BITMAP} $AroBrandBitmap
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 20, *i $AroDark, i 4)'
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 35, *i $AroBackground, i 4)'
    ; The title stays for the taskbar and screen readers, but is invisible in the caption.
    System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 36, *i $AroBackground, i 4)'
    System::Call 'user32::RedrawWindow(p $HWNDPARENT, p 0, p 0, i 0x185)'
  FunctionEnd

  Function AroRefreshSystemMode
    ${If} $AroMode == "system"
      StrCpy $R0 $AroDark
      Call AroResolveAppearance
      ${If} $R0 != $AroDark
        Call AroPaintAppearance
      ${EndIf}
    ${EndIf}
  FunctionEnd

  Function AroChooseMode
    Pop $0
    nsDialogs::GetUserData $0
    Pop $AroMode
    Call AroResolveAppearance
    Call AroPaintAppearance
  FunctionEnd

  Function AroHideChrome
    ; The page owns the whole client surface, without wizard rails.
    GetDlgItem $0 $HWNDPARENT 1
    ShowWindow $0 0
    GetDlgItem $0 $HWNDPARENT 2
    ShowWindow $0 0
    GetDlgItem $0 $HWNDPARENT 3
    ShowWindow $0 0
    GetDlgItem $0 $HWNDPARENT 1035
    ShowWindow $0 0
    GetDlgItem $0 $HWNDPARENT 1028
    ShowWindow $0 0
    GetDlgItem $0 $HWNDPARENT 1256
    ShowWindow $0 0
  FunctionEnd

  Function AroBrand
    System::Call 'user32::SetWindowPos(p $AroPage, p 0, i 0, i 0, i 600, i 440, i 4)'
    ${NSD_CreateBitmap} 156 62 288 160 "OLYQA"
    Pop $AroBrandControl
  FunctionEnd

  Function AroWelcome
    Call AroHideChrome
    nsDialogs::Create 1018
    Pop $AroPage
    Call AroBrand
    StrCpy $AroLaunch 0
    !insertmacro AroModeButton 200 "System" "system"
    !insertmacro AroModeButton 268 "Light" "light"
    !insertmacro AroModeButton 336 "Dark" "dark"
    ${NSD_CreateButton} 210 316 180 32 "Choose location"
    Pop $AroDisclosure
    ${NSD_OnNotify} $AroDisclosure AroDrawButton
    ${NSD_OnClick} $AroDisclosure AroShowLocation
    ${NSD_CreateText} 82 318 350 28 "$INSTDIR"
    Pop $AroPath
    ShowWindow $AroPath 0
    ${NSD_CreateButton} 440 316 78 32 "Browse"
    Pop $AroBrowse
    ShowWindow $AroBrowse 0
    ${NSD_OnNotify} $AroBrowse AroDrawButton
    ${NSD_OnClick} $AroBrowse AroBrowseLocation
    ${NSD_CreateButton} 200 258 200 44 "Install now"
    Pop $0
    ${NSD_OnNotify} $0 AroDrawButton
    nsDialogs::SetUserData $0 primary
    ${NSD_OnClick} $0 AroNext
    Call AroPaintAppearance
    ${NSD_CreateTimer} AroRefreshSystemMode 750
    nsDialogs::Show
  FunctionEnd

  Function AroShowLocation
    Pop $0
    ShowWindow $AroDisclosure 0
    ShowWindow $AroPath 5
    ShowWindow $AroBrowse 5
    SendMessage $AroPath ${WM_SETFONT} $AroFont 1
    SendMessage $AroBrowse ${WM_SETFONT} $AroFont 1
    ${NSD_SetFocus} $AroPath
  FunctionEnd

  Function AroBrowseLocation
    Pop $0
    ${NSD_GetText} $AroPath $0
    nsDialogs::SelectFolderDialog "Choose OLYQA install location" "$0"
    Pop $0
    ${If} $0 != "error"
      ${GetFileName} "$0" $1
      ${If} $1 != "${APP_FILENAME}"
        StrCpy $0 "$0\${APP_FILENAME}"
      ${EndIf}
      ${NSD_SetText} $AroPath $0
    ${EndIf}
  FunctionEnd

  Function AroWelcomeLeave
    ${NSD_GetText} $AroPath $0
    StrCpy $1 $0 4
    ${If} $0 == ""
    ${OrIf} $1 == "\\?\"
    ${OrIf} $1 == "\\.\"
      Goto unsafe
    ${EndIf}
    System::Call 'shlwapi::PathIsRelativeW(w r0) i.r1'
    ${If} $1 != 0
      Goto unsafe
    ${EndIf}
    ; Not NSIS's GetFullPathName: that fails for a folder that does not exist yet,
    ; which is every first install.
    System::Call 'kernel32::GetFullPathNameW(w r0, i ${NSIS_MAX_STRLEN}, w .r2, p 0) i.r1'
    ${If} $1 = 0
    ${OrIf} $1 >= ${NSIS_MAX_STRLEN}
      Goto unsafe
    ${EndIf}
    StrCpy $0 $2
    System::Call 'shlwapi::PathIsRootW(w r0) i.r1'
    ${GetRoot} "$0" $2
    ${If} $1 != 0
    ${OrIfNot} ${FileExists} "$2\*.*"
      Goto unsafe
    ${EndIf}
    ReadRegStr $1 HKCU "${INSTALL_REGISTRY_KEY}" InstallLocation
    ${If} $0 != $1
      ; The standard uninstaller owns and removes the entire install folder.
      ; Permit only a new or empty folder, or the registered OLYQA install.
      System::Call 'kernel32::GetFileAttributesW(w r0) i.r1'
      ${If} $1 != -1
        IntOp $1 $1 & 0x410
        ${If} $1 <> 0x10
          Goto unsafe
        ${EndIf}
        ClearErrors
        FindFirst $1 $2 "$0\*"
        IfErrors unsafe
        ${DoWhile} $2 != ""
          ${If} $2 != "."
          ${AndIf} $2 != ".."
            FindClose $1
            Goto unsafe
          ${EndIf}
          FindNext $1 $2
        ${Loop}
        FindClose $1
      ${EndIf}
    ${EndIf}
    StrCpy $INSTDIR $0
    ${NSD_KillTimer} AroRefreshSystemMode
    Return
    unsafe:
      MessageBox MB_OK|MB_ICONEXCLAMATION "Choose a new or empty folder for OLYQA."
      Abort
  FunctionEnd

  Function AroNext
    Pop $0
    SendMessage $HWNDPARENT ${WM_COMMAND} 1 0
  FunctionEnd

  ; Fills the button ($4 x $5, on DC $3) with colour $9 and rounded, smooth corners.
  Function AroFillRound
    ; COLORREF (BGR) to opaque ARGB.
    IntOp $1 $9 & 0xFF
    IntOp $1 $1 << 16
    IntOp $7 $9 & 0xFF00
    IntOp $1 $1 | $7
    IntOp $7 $9 >> 16
    IntOp $1 $1 | $7
    IntOp $1 $1 | 0xFF000000
    System::Call 'gdiplus::GdipCreateSolidFill(i r1, *p .R1)'
    System::Call 'gdiplus::GdipCreateFromHDC(p r3, *p .R2)'
    System::Call 'gdiplus::GdipSetSmoothingMode(p R2, i 4)'
    System::Call 'gdiplus::GdipSetPixelOffsetMode(p R2, i 4)'
    System::Call 'gdiplus::GdipCreatePath(i 0, *p .R3)'
    IntOp $1 $4 - 16
    IntOp $7 $5 - 16
    ; System has no float type, so the angles are IEEE bits: 180, 270, 0 and 90 degrees.
    System::Call 'gdiplus::GdipAddPathArcI(p R3, i 0, i 0, i 16, i 16, i 0x43340000, i 0x42B40000)'
    System::Call 'gdiplus::GdipAddPathArcI(p R3, i r1, i 0, i 16, i 16, i 0x43870000, i 0x42B40000)'
    System::Call 'gdiplus::GdipAddPathArcI(p R3, i r1, i r7, i 16, i 16, i 0, i 0x42B40000)'
    System::Call 'gdiplus::GdipAddPathArcI(p R3, i 0, i r7, i 16, i 16, i 0x42B40000, i 0x42B40000)'
    System::Call 'gdiplus::GdipFillPath(p R2, p R1, p R3)'
    System::Call 'gdiplus::GdipDeletePath(p R3)'
    System::Call 'gdiplus::GdipDeleteBrush(p R1)'
    System::Call 'gdiplus::GdipDeleteGraphics(p R2)'
  FunctionEnd

  Function AroDrawButton
    ; Common Controls custom drawing keeps the standard button's keyboard,
    ; focus, click and accessibility behavior.
    Pop $0 ; HWND
    Pop $1 ; notification
    Pop $2 ; NMCUSTOMDRAW (32-bit NSIS)
    ${If} $1 != -12 ; NM_CUSTOMDRAW
      Return
    ${EndIf}
    System::Call '*$2(p, p, i, i.r1, p.r3, i, i, i.r4, i.r5, p, i.r6)'
    ${If} $1 != 1 ; CDDS_PREPAINT
      Return
    ${EndIf}
    nsDialogs::GetUserData $0
    Pop $7
    ${NSD_GetText} $0 $8
    System::Call '*(i 0, i 0, i r4, i r5) p.r2'
    System::Call 'gdi32::CreateSolidBrush(i $AroBackground) p.r1'
    System::Call 'user32::FillRect(p r3, p r2, p r1)'
    System::Call 'gdi32::DeleteObject(p r1)'
    IntOp $R0 $6 & 0x41 ; selected or hot
    ${If} $7 == "primary"
      StrCpy $9 $AroAccent
      ${If} $R0 != 0
        StrCpy $9 $AroAccentHover
      ${EndIf}
      Call AroFillRound
      StrCpy $9 $AroOnAccent
      StrCpy $7 $AroButtonFont
    ${Else}
      ${If} $R0 != 0
      ${OrIf} $7 == $AroMode
        StrCpy $9 $AroHover
        Call AroFillRound
        StrCpy $9 $AroInk
      ${Else}
        StrCpy $9 $AroMuted
      ${EndIf}
      StrCpy $7 $AroFont
    ${EndIf}
    System::Call 'gdi32::SelectObject(p r3, p r7) p.r1'
    System::Call 'gdi32::SetTextColor(p r3, i r9)'
    System::Call 'gdi32::SetBkMode(p r3, i 1)'
    System::Call 'user32::DrawTextW(p r3, w r8, i -1, p r2, i 0x25)'
    System::Call 'gdi32::SelectObject(p r3, p r1)'
    IntOp $6 $6 & 0x10 ; CDIS_FOCUS
    SendMessage $0 0x129 0 0 $7 ; WM_QUERYUISTATE
    IntOp $7 $7 & 1 ; UISF_HIDEFOCUS
    ${If} $6 != 0
    ${AndIf} $7 == 0
      System::Call 'user32::InflateRect(p r2, i -3, i -3)'
      System::Call 'user32::DrawFocusRect(p r3, p r2)'
    ${EndIf}
    System::Free $2
    ${NSD_Return} 4 ; CDRF_SKIPDEFAULT
  FunctionEnd

  Function AroProgressShow
    Call AroHideChrome
    FindWindow $AroPage "#32770" "" $HWNDPARENT
    ; Retain the actual NSIS progress control: both embedding and extraction
    ; update this control. No elapsed-time estimate or simulated percentage.
    GetDlgItem $AroProgress $AroPage 1004
    GetDlgItem $0 $AroPage 1006
    ShowWindow $0 0
    GetDlgItem $0 $AroPage 1027
    ShowWindow $0 0
    GetDlgItem $0 $AroPage 1016
    ShowWindow $0 0
    System::Call 'user32::SetWindowPos(p $AroPage, p 0, i 0, i 0, i 600, i 440, i 4)'
    System::Call 'uxtheme::SetWindowTheme(p $AroProgress, w "", w "")'
    ${NSD_RemoveStyle} $AroProgress 0x00800000 ; WS_BORDER
    ${NSD_RemoveExStyle} $AroProgress 0x00020200 ; WS_EX_STATICEDGE | WS_EX_CLIENTEDGE
    System::Call 'user32::SetWindowPos(p $AroProgress, p 0, i 140, i 296, i 320, i 6, i 0x24)'
    System::Call 'gdi32::CreateRoundRectRgn(i 0, i 0, i 321, i 7, i 6, i 6) p.r0'
    System::Call 'user32::SetWindowRgn(p $AroProgress, p r0, i 1)'
    Call AroResolveAppearance
    SendMessage $AroProgress 1033 0 $AroAccent
    SendMessage $AroProgress 8193 0 $AroTrack
    System::Call 'user32::CreateWindowExW(i 0, w "STATIC", w "", i 0x5000000E, i 156, i 62, i 288, i 160, p $AroPage, p 0, p 0, p 0) p .r0'
    StrCpy $AroBrandControl $0
    System::Call 'user32::CreateWindowExW(i 0, w "STATIC", w "Installing OLYQA", i 0x50000001, i 140, i 262, i 320, i 24, p $AroPage, p 0, p 0, p 0) p .r0'
    SendMessage $0 ${WM_SETFONT} $AroFont 1
    !insertmacro AroColors $0 52525B FFFFFF A1A1AA 18181B
    StrCpy $AroPath 0
    Call AroPaintAppearance
  FunctionEnd
!macroend

!macro customFinishPage
  Page custom AroFinish AroFinishLeave
  Function AroFinish
    Call AroHideChrome
    nsDialogs::Create 1018
    Pop $AroPage
    Call AroBrand
    ; Windows always draws a checkbox's own text black, so only the box shows (the text still
    ; names it for screen readers) and a label beside it carries the visible words.
    ${NSD_CreateCheckbox} 236 316 16 32 "Open OLYQA now"
    Pop $AroLaunch
    ${NSD_CreateLabel} 258 322 120 24 "Open OLYQA now"
    Pop $AroLaunchLabel
    SendMessage $AroLaunchLabel ${WM_SETFONT} $AroFont 1
    ${NSD_OnClick} $AroLaunchLabel AroToggleLaunch
    ${NSD_Check} $AroLaunch
    ${NSD_CreateButton} 200 258 200 44 "Finish"
    Pop $0
    ${NSD_OnNotify} $0 AroDrawButton
    nsDialogs::SetUserData $0 primary
    ${NSD_OnClick} $0 AroNext
    Call AroResolveAppearance
    Call AroPaintAppearance
    ${NSD_CreateTimer} AroRefreshSystemMode 750
    nsDialogs::Show
  FunctionEnd
  Function AroToggleLaunch
    Pop $0
    SendMessage $AroLaunch ${BM_CLICK} 0 0
  FunctionEnd
  Function AroFinishLeave
    ${NSD_KillTimer} AroRefreshSystemMode
    ${NSD_GetState} $AroLaunch $0
    ${If} $0 == ${BST_CHECKED}
      StrCpy $1 ""
      ${If} ${isUpdated}
        StrCpy $1 "--updated"
      ${EndIf}
      ${StdUtils.ExecShellAsUser} $0 "$launchLink" "open" "$1"
    ${EndIf}
  FunctionEnd
!macroend

; AutoClip NSIS 훅 (tauri.windows.conf.json → bundle.windows.nsis.installerHooks)
;
; 덮어쓰기 설치 / 제거 전에 설치 폴더에 남아 있는 python.exe, ffmpeg.exe, ffprobe.exe를 종료합니다.
; 1.4.0 및 이전 버전에는 Job Object가 없어서, 메인 프로그램이 종료된 뒤에도 백엔드 프로세스 트리가 살아 있을 수 있습니다.
; 이 프로세스가 resources\python\*.pyd를 붙잡고 있으면 설치 프로그램이 「_asyncio.pyd 파일을 쓰기 위해 열 수 없습니다」 오류를 냅니다 (#224).
; 새 버전의 Job Object는 새 버전 런타임에서만 동작하고, 업그레이드를 실행하는 쪽은 사용자 손에 있는 이전 버전이므로 설치 프로그램에서 보완해야 합니다.
;
; 설치 폴더의 실행 파일 경로만 대조하므로 사용자가 따로 쓰는 Python / ffmpeg는 잘못 종료하지 않습니다.
; 설치 폴더는 환경 변수로 PowerShell에 넘겨, 경로의 특수 문자가 PowerShell에 의해 해석되는 일을 막습니다.
; NSIS 문자열은 백틱으로 감쌉니다. $$는 NSIS에서 리터럴 $입니다.

!macro AUTOCLIP_KILL_BUNDLED_PROCESSES
  System::Call 'Kernel32::SetEnvironmentVariable(t "AUTOCLIP_INSTDIR", t "$INSTDIR")i'
  nsExec::ExecToLog `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "$$root = [IO.Path]::GetFullPath($$env:AUTOCLIP_INSTDIR).TrimEnd([char]92) + [char]92; Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -and $$_.ExecutablePath.StartsWith($$root, [StringComparison]::OrdinalIgnoreCase) -and @('python.exe','pythonw.exe','ffmpeg.exe','ffprobe.exe') -contains $$_.Name.ToLower() } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }"`
  Pop $0
  ; 시스템이 파일 핸들을 해제할 시간을 조금 줍니다
  Sleep 800
!macroend

; Tauri 템플릿은 PREINSTALL / PREUNINSTALL 훅을 먼저 호출한 뒤 메인 프로그램 실행 여부(CheckIfAppIsRunning)를 확인합니다.
; 훅이 백엔드를 먼저 종료했는데 메인 프로그램이 종료되지 않으면(사용자가 팝업에서 취소하거나, 무인 설치에서 Restart Manager가
; 다른 세션의 메인 프로그램을 종료하지 못해 Abort되는 경우) 「UI는 남아 있고 백엔드는 죽은」 앱이 남습니다 (RC156 Win QA #4).
; 그래서 훅에서 메인 프로그램이 종료되었는지 먼저 확인한 뒤 잔류 프로세스를 정리합니다. 이어지는 템플릿의 검사는 프로세스를 찾지 못하므로 아무 일도 하지 않습니다.
; CheckIfAppIsRunning은 템플릿의 utils.nsh에서 오며(훅보다 먼저 include됨), 레이블은 삽입 줄 번호로 구분되므로 여러 번 삽입해도 됩니다.

; 덮어쓰기 설치는 이번 버전의 파일만 쓰고 폴더를 정리하지 않습니다. 이전 버전에는 있고 새 버전에서 삭제된 백엔드 소스와 Python 의존성이
; resources\backend와 resources\python\Lib\site-packages에 계속 남아 import되거나 버전 불일치를 일으킬 수 있습니다
; (RC156 Win QA #2). 메인 프로그램이 종료되고 잔류 프로세스가 정리된 것을 확인한 뒤 이 두 폴더를 정리하고, 이어서 템플릿이 이번 버전의 파일을 씁니다.
; 설치 폴더 아래의 백엔드 소스와 번들 의존성만 삭제합니다. 사용자 데이터(프로젝트, 설정, 로그, Whisper 런타임과 모델)는
; %APPDATA%\AutoClip에 있어 영향이 없습니다. resources\python 루트 폴더 자체는 #224의 핵심 DLL/pyd 점유 위험을 피하려고 남겨 둡니다.
!macro AUTOCLIP_REMOVE_OLD_BACKEND
  ${If} "$INSTDIR" != ""
  ${AndIf} ${FileExists} "$INSTDIR\resources\backend\*.*"
    RMDir /r "$INSTDIR\resources\backend"
  ${EndIf}
  ${If} "$INSTDIR" != ""
  ${AndIf} ${FileExists} "$INSTDIR\resources\python\Lib\site-packages\*.*"
    RMDir /r "$INSTDIR\resources\python\Lib\site-packages"
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  !insertmacro AUTOCLIP_KILL_BUNDLED_PROCESSES
  !insertmacro AUTOCLIP_REMOVE_OLD_BACKEND
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  !insertmacro AUTOCLIP_KILL_BUNDLED_PROCESSES
!macroend

; 제거할 때 사용자 데이터를 삭제합니다 (RC156 Win QA #15). 템플릿의 「앱 데이터 삭제」 체크박스는
; $APPDATA\com.autoclip.desktop 과 $LOCALAPPDATA\com.autoclip.desktop (WebView 데이터)만 지우고,
; 프로젝트, 설정, API 키가 있는 %APPDATA%\AutoClip은 계속 남아 개인정보 안내와 맞지 않았습니다.
; 무인 /DELETEAPPDATA는 템플릿의 체크박스 분기를 거치지 않아 지금까지 %APPDATA%\AutoClip만 지우고 WebView 데이터는 남겼습니다
; (RC156 Win QA #24). 그래서 여기서는 그래픽 화면에서 체크했을 때와 같은 세 폴더를 삭제합니다. 체크했을 때 템플릿이 이미 지운 두 폴더는
; 여기서는 이미 없으므로 FileExists가 성립하지 않아 아무 일도 하지 않습니다.
; 파괴적인 동작이므로 모든 조건이 충족될 때만 삭제하며, 고정된 세 폴더만 지웁니다 (와일드카드를 쓰지 않고 상위 폴더도 건드리지 않음):
;   - 업데이트가 아닐 것: 템플릿의 /UPDATE ($UpdateMode = 1)는 항상 삭제하지 않습니다.
;   - 설치 프로그램이 시작한 「설치 전 제거」가 아닐 것: 사용자가 직접 실행한 제거 프로그램은 먼저 자신을 %TEMP%로 복사한 뒤 실행하고,
;     설치 프로그램은 _?= 로 제자리에서 실행하므로($EXEDIR = $INSTDIR) 이런 업그레이드 제거는 항상 삭제하지 않습니다.
;   - 그래픽 화면: 사용자가 체크했는지만 봅니다 (기본은 체크 해제이며, 체크하지 않으면 데이터를 보존).
;   - 무인(/S) 또는 수동(/P) 제거: 체크박스가 나타나지 않으므로 /DELETEAPPDATA를 명시적으로 전달해야만 삭제합니다.
!macro AUTOCLIP_DELETE_USER_DATA
  Push $R8
  Push $R9
  StrCpy $R9 0
  ${If} $UpdateMode <> 1
  ${AndIf} "$EXEDIR" != "$INSTDIR"
    ${If} ${Silent}
    ${OrIf} $PassiveMode = 1
      ClearErrors
      ${GetOptions} $CMDLINE "/DELETEAPPDATA" $R8
      ${IfNot} ${Errors}
        StrCpy $R9 1
      ${EndIf}
    ${ElseIf} $DeleteAppDataCheckboxState = 1
      StrCpy $R9 1
    ${EndIf}
  ${EndIf}
  ${If} $R9 = 1
    SetShellVarContext current
    ${If} "$APPDATA" != ""
    ${AndIf} ${FileExists} "$APPDATA\AutoClip\*.*"
      DetailPrint "Deleting AutoClip data: $APPDATA\AutoClip"
      RMDir /r "$APPDATA\AutoClip"
    ${EndIf}
    ${If} "$APPDATA" != ""
    ${AndIf} ${FileExists} "$APPDATA\${BUNDLEID}\*.*"
      RMDir /r "$APPDATA\${BUNDLEID}"
    ${EndIf}
    ${If} "$LOCALAPPDATA" != ""
    ${AndIf} ${FileExists} "$LOCALAPPDATA\${BUNDLEID}\*.*"
      DetailPrint "Deleting WebView data: $LOCALAPPDATA\${BUNDLEID}"
      RMDir /r "$LOCALAPPDATA\${BUNDLEID}"
    ${EndIf}
  ${EndIf}
  Pop $R9
  Pop $R8
!macroend

; 제거 후 설치 폴더가 깨끗이 지워지지 않는 문제 (RC156 Win QA #23): 내장 Python 런타임이 만든 바이트코드(예:
; resources\python\Lib\encodings\__pycache__\gbk.cpython-313.pyc)는 설치 목록에 없어, 템플릿은 목록의 파일만
; Delete하고 각 단계 폴더에 비재귀 RMDir만 하므로 resources\python\... 폴더 체인과 설치 폴더가 남습니다.
; 템플릿이 목록의 파일을 지운 뒤 이 세 폴더에 남는 것은 런타임이 만든 파일뿐이므로 폴더째 삭제하고,
; 이어서 resources와 설치 폴더 자체에만 비재귀 RMDir를 실행합니다 (안에 다른 것이 있으면 보존).
;   - $INSTDIR\resources 아래의 번들 폴더 세 개만 건드립니다 (tauri.windows.conf.json의 resources와 일치).
;     와일드카드를 쓰지 않고 %APPDATA% / %LOCALAPPDATA%도 건드리지 않습니다.
;   - 업데이트(/UPDATE)와 설치 프로그램이 시작한 「설치 전 제거」($EXEDIR = $INSTDIR)에서는 하지 않습니다. 곧바로 제자리에 새 버전을 설치하며,
;     resources\python에는 #224의 파일 점유 위험이 있으므로 PREINSTALL은 resources\backend만 정리합니다.
!macro AUTOCLIP_REMOVE_INSTALL_LEFTOVERS
  ${If} $UpdateMode <> 1
  ${AndIf} "$EXEDIR" != "$INSTDIR"
  ${AndIf} "$INSTDIR" != ""
  ${AndIfNot} ${FileExists} "$INSTDIR\${MAINBINARYNAME}.exe"
    RMDir /r "$INSTDIR\resources\python"
    RMDir /r "$INSTDIR\resources\backend"
    RMDir /r "$INSTDIR\resources\ffmpeg"
    RMDir "$INSTDIR\resources"
    RMDir "$INSTDIR"
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  !insertmacro AUTOCLIP_DELETE_USER_DATA
  !insertmacro AUTOCLIP_REMOVE_INSTALL_LEFTOVERS
!macroend

; 제거 확인 페이지 상단 설명: 기본은 데이터 보존이며, 체크해야 영구 삭제됩니다 (문구는 windows/lang/*.nsh).
; 훅은 템플릿의 페이지 정의보다 먼저 include되며, MUI_UNPAGE_CONFIRM이 삽입될 때 이 정의를 읽고 지웁니다.
!define MUI_UNCONFIRMPAGE_TEXT_TOP "$(autoclipUninstallNote)"

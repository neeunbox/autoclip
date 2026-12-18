# Windows 덮어쓰기 업그레이드 + 설치 후 스모크. desktop-build.yml의 smoke-windows-x64와 windows-install-smoke.yml이 공용으로 쓴다.
#
#   pwsh scripts/windows_upgrade_smoke.ps1 -NewInstaller <이번 빌드의 setup.exe>
#
# 1. 이전 정식 버전을 무인 설치(GitHub latest release, GH_TOKEN 필요)
# 2. 설치 폴더의 python.exe로 프로세스를 띄워 _asyncio.pyd를 점유해 구버전 잔존 백엔드를 흉내 낸다(#224)
# 3. 새 패키지를 무인 덮어쓰기 설치: 설치 프로그램은 잔존 프로세스를 종료하고, 구버전 resources\backend를 지우고, 새 파일을 쓰며, 사용자 데이터를 보존해야 한다
# 4. 설치 폴더에 들어 있는 Python으로 scripts/verify_windows_install.py를 실행
param(
  [Parameter(Mandatory = $true)][string]$NewInstaller,
  [string]$Report = 'windows-smoke.json'
)
$ErrorActionPreference = 'Stop'
$repo = $env:GITHUB_REPOSITORY

function Get-InstallDir {
  $key = Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall |
    Get-ItemProperty | Where-Object DisplayName -like 'AutoClip*' | Select-Object -First 1
  if (-not $key) { throw '레지스트리에서 AutoClip 설치 기록을 찾을 수 없습니다' }
  # NSIS가 쓴 InstallLocation에는 따옴표가 붙어 있다. 예: "C:\Users\<user>\AppData\Local\AutoClip Desktop"
  $dir = ($key.InstallLocation -replace '"', '').TrimEnd('\')
  if (-not $dir) { $dir = Split-Path ($key.UninstallString -replace '"', '') }
  if (-not (Test-Path (Join-Path $dir 'resources\python\python.exe'))) {
    throw "설치 폴더에서 resources\python\python.exe를 찾을 수 없습니다: $dir"
  }
  return @{ Dir = $dir; Version = $key.DisplayVersion }
}

Write-Host '==> 이전 정식 버전 설치'
$prev = gh release view --repo $repo --json tagName -q .tagName
gh release download $prev --repo $repo --pattern '*x64-setup.exe' --dir old --clobber
$old = Get-ChildItem old\*x64-setup.exe | Select-Object -First 1
$p = Start-Process $old.FullName -ArgumentList '/S' -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "구버전 $prev 설치 실패: $($p.ExitCode)" }
$install = Get-InstallDir
Write-Host "구버전 $prev 을(를) $($install.Dir)에 설치했습니다($($install.Version))"

Write-Host '==> 센티널 파일 배치: 구버전 백엔드의 낡은 소스와 사용자 데이터 폴더의 파일'
# 덮어쓰기 설치는 구버전 resources\backend에서 이번 버전이 삭제한 소스를 지워야 한다(RC156 Win QA #2).
# 단 %APPDATA%\AutoClip의 사용자 데이터는 건드리면 안 된다.
$staleMarker = Join-Path $install.Dir 'resources\backend\stale_marker.py'
Set-Content -Path $staleMarker -Value '# stale file from the previous version' -Encoding utf8
$userData = Join-Path $env:APPDATA 'AutoClip'
New-Item -ItemType Directory -Force -Path $userData | Out-Null
$userMarker = Join-Path $userData 'upgrade_smoke_user_marker.txt'
Set-Content -Path $userMarker -Value 'user data must survive the upgrade' -Encoding utf8

Write-Host '==> 구버전 잔존 백엔드가 _asyncio.pyd를 점유하는 상황 모사'
$py = Join-Path $install.Dir 'resources\python\python.exe'
$lock = Start-Process $py -ArgumentList '-c', '"import asyncio, time; time.sleep(900)"' -PassThru -WindowStyle Hidden
Start-Sleep 3
if ($lock.HasExited) { throw '모사한 잔존 프로세스가 시작되지 않았습니다' }
Write-Host "잔존 python.exe PID=$($lock.Id)"

Write-Host '==> 새 패키지 무인 덮어쓰기 설치'
$p = Start-Process (Resolve-Path $NewInstaller).Path -ArgumentList '/S' -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "덮어쓰기 설치 실패: $($p.ExitCode)" }
if (Get-Process -Id $lock.Id -ErrorAction SilentlyContinue) {
  Stop-Process -Id $lock.Id -Force
  throw '설치 프로그램이 잔존 python.exe를 종료하지 않았습니다'
}
$install = Get-InstallDir
$marker = Join-Path $install.Dir 'resources\backend\core\local_origin_guard.py'
if (-not (Test-Path $marker)) { throw '덮어쓰기 설치 후에도 옛 파일 그대로입니다(새 파일이 기록되지 않음)' }
if (Test-Path $staleMarker) { throw '덮어쓰기 설치 후에도 resources\backend에 구버전 잔존 파일이 있습니다' }
if (-not (Test-Path $userMarker)) { throw '덮어쓰기 설치가 %APPDATA%\AutoClip의 사용자 데이터를 삭제했습니다' }
Remove-Item $userMarker -Force
Write-Host "$prev 에서 $($install.Version)(으)로 덮어쓰기 업그레이드에 성공했고, 잔존 프로세스는 설치 프로그램이 종료했습니다"

Write-Host '==> 설치 후 런타임 스모크'
$res = Join-Path $install.Dir 'resources'
# 데스크톱이 백엔드를 시작할 때와 같이 UTF-8을 강제한다. 그렇지 않으면 중국어 출력이 cp1252 콘솔에서 바로 오류가 난다
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
& (Join-Path $res 'python\python.exe') -B scripts\verify_windows_install.py --resources $res --report $Report --launch-desktop
if ($LASTEXITCODE -ne 0) { throw "설치 후 스모크 실패: $LASTEXITCODE" }

Write-Host '==> 설치 패키지 내 SenseVoice 구성요소와 실제 오프라인 전사 검증'
& (Join-Path $res 'python\python.exe') -B scripts\verify_sensevoice.py --resources $res --report windows-sensevoice-installed.json
if ($LASTEXITCODE -ne 0) { throw "설치 패키지 SenseVoice 검증 실패: $LASTEXITCODE" }

Write-Host '==> 설치 패키지 내 Whisper 구성요소와 실제 C++ DLL 로드 위치 검증'
& (Join-Path $res 'python\python.exe') -B scripts\verify_whisper_recovery.py --resources $res --report windows-whisper-installed.json
if ($LASTEXITCODE -ne 0) { throw "설치 패키지 Whisper 검증 실패: $LASTEXITCODE" }

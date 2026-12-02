#Requires -Version 5.1
<#
.SYNOPSIS
    NEXUS Remapper --onedir 빌드 및 Inno Setup 인스톨러 빌드 스크립트
.DESCRIPTION
    사내 보안 솔루션(AppGuard)의 %TEMP% 압축 해제 차단을 우회하기 위해
    PyInstaller --onedir 모드로 dist_release\NEXUS_Remapper\ 폴더에 빌드하고,
    Inno Setup 6(ISCC.exe)이 설치되어 있으면 installer.iss를 컴파일합니다.
#>

param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

$VenvPython = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    throw "가상환경 인터프리터를 찾을 수 없습니다: $VenvPython"
}

$IconPath = Join-Path $RootDir "assets\app_icon.ico"
$AssetsDir = Join-Path $RootDir "assets"
$DistRoot = Join-Path $RootDir "dist_release"
$OnedirTarget = Join-Path $DistRoot "NEXUS_Remapper"
$BuildWork = Join-Path $RootDir "build_release_onedir"
$IssPath = Join-Path $RootDir "installer.iss"

if (Test-Path $OnedirTarget) {
    Write-Host "[1/4] 기존 --onedir 출력 폴더 정리: $OnedirTarget"
    Remove-Item -Recurse -Force $OnedirTarget
}
if (Test-Path $BuildWork) {
    Remove-Item -Recurse -Force $BuildWork
}

Write-Host "[2/4] PyInstaller --onedir 빌드 시작..."
$PyInstallerArgs = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", "NEXUS_Remapper",
    "--icon", $IconPath,
    "--add-data", "$AssetsDir;assets",
    "--distpath", $DistRoot,
    "--workpath", $BuildWork,
    "--specpath", $BuildWork,
    "--exclude-module", "PyQt6.QtWebEngineWidgets",
    "--exclude-module", "PyQt6.QtWebEngineCore",
    "--exclude-module", "PyQt6.QtWebEngineQuick",
    "main.py"
)

& $VenvPython @PyInstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller --onedir 빌드가 실패했습니다 (exit=$LASTEXITCODE)."
}

$ExePath = Join-Path $OnedirTarget "NEXUS_Remapper.exe"
$InternalDir = Join-Path $OnedirTarget "_internal"
if (-not (Test-Path $ExePath) -or -not (Test-Path $InternalDir)) {
    throw "--onedir 산출물 검증 실패: $ExePath 또는 _internal 폴더가 없습니다."
}

if (Test-Path $BuildWork) {
    Remove-Item -Recurse -Force $BuildWork -ErrorAction SilentlyContinue
}

Write-Host "[3/4] --onedir 빌드 완료: $ExePath"

if ($SkipInstaller) {
    Write-Host "[4/4] -SkipInstaller 옵션으로 Inno Setup 컴파일을 건너뜁니다."
    exit 0
}

$IsccCandidates = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$IsccCmd = Get-Command "iscc.exe" -ErrorAction SilentlyContinue
if ($IsccCmd) {
    $IsccCandidates = @($IsccCmd.Source) + $IsccCandidates
}

$IsccExe = $IsccCandidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $IsccExe) {
    Write-Warning "[4/4] Inno Setup 6 (ISCC.exe)가 설치되어 있지 않아 인스톨러 컴파일을 건너뛰었습니다."
    Write-Host "      Inno Setup 6 설치 후 아래 명령으로 인스톨러를 생성할 수 있습니다:"
    Write-Host "      ISCC.exe `"$IssPath`""
    exit 0
}

Write-Host "[4/4] Inno Setup 인스톨러 컴파일 시작: $IsccExe"
& $IsccExe $IssPath
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup 컴파일이 실패했습니다 (exit=$LASTEXITCODE)."
}

Write-Host "[DONE] 인스톨러 생성 완료: $(Join-Path $RootDir 'dist_installer\NEXUS_Remapper_Setup.exe')"

<#
.SYNOPSIS
  One-command Windows x64 release builder for Moltskin (.exe launcher, portable .zip, and Inno Setup .exe).

.EXAMPLE
  .\release\windows\build_release.ps1 `
      -RuntimeDir C:\chromium-baseline\src\out\Moltskin `
      -PythonDir C:\portable-python-3.12
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$RuntimeDir,

    [Parameter(Mandatory = $true)]
    [string]$PythonDir,

    [string]$Version = "",
    [string]$OutputRoot = "",
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$WinDir = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($Version)) {
    $upstream = Get-Content (Join-Path $RepoRoot "chromium\upstream.json") -Raw | ConvertFrom-Json
    $Version = $upstream.version
}
if ([string]::IsNullOrWhiteSpace($OutputRoot)) {
    $OutputRoot = Join-Path $RepoRoot "dist"
}
New-Item -ItemType Directory -Force -Path $OutputRoot | Out-Null

Write-Host "==> [1/5] Compiling Moltskin.exe launcher with icon & HiDPI manifest..." -ForegroundColor Cyan
$BuildTmp = Join-Path $OutputRoot "_launcher_build"
New-Item -ItemType Directory -Force -Path $BuildTmp | Out-Null
$ResFile = Join-Path $BuildTmp "launcher.res"
$LauncherExe = Join-Path $BuildTmp "Moltskin.exe"

Push-Location $WinDir
try {
    & rc.exe /nologo /fo $ResFile "launcher.rc"
    if ($LASTEXITCODE -ne 0) { throw "rc.exe failed (run from a VS 2022 x64 Developer PowerShell)" }

    & cl.exe /nologo /O2 /EHsc /DUNICODE /D_UNICODE /Fo"$BuildTmp\" "launcher.cpp" $ResFile /Fe:$LauncherExe /link /SUBSYSTEM:WINDOWS user32.lib
    if ($LASTEXITCODE -ne 0) { throw "cl.exe failed (run from a VS 2022 x64 Developer PowerShell)" }
} finally {
    Pop-Location
}

Write-Host "==> [2/5] Assembling portable Windows bundle..." -ForegroundColor Cyan
$BundleDir = Join-Path $OutputRoot "Moltskin-$Version-Windows-x64"
Push-Location $RepoRoot
try {
    & python "chromium\windows_bundle.py" $RuntimeDir `
        --version $Version `
        --output $BundleDir `
        --python $PythonDir `
        --launcher $LauncherExe
    if ($LASTEXITCODE -ne 0) { throw "windows_bundle.py failed" }
} finally {
    Pop-Location
}

Write-Host "==> [3/5] Compressing portable ZIP archive..." -ForegroundColor Cyan
$ZipPath = Join-Path $OutputRoot "Moltskin-$Version-Windows-x64.zip"
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
Compress-Archive -Path $BundleDir -DestinationPath $ZipPath -CompressionLevel Optimal

$Artifacts = @($ZipPath)

if (-not $SkipInstaller) {
    $IsccCandidates = @(
        (Get-Command "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
        "${env:LOCALAPPDATA}\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    ) | Where-Object { $_ -and (Test-Path $_) }

    if ($IsccCandidates.Count -gt 0) {
        Write-Host "==> [4/5] Building Moltskin-$Version-Setup-x64.exe via Inno Setup..." -ForegroundColor Cyan
        $Iscc = @($IsccCandidates)[0]
        & $Iscc "/DAppVersion=$Version" "/DBundleDir=$BundleDir" "/DOutputDir=$OutputRoot" (Join-Path $WinDir "MoltskinSetup.iss")
        if ($LASTEXITCODE -ne 0) { throw "ISCC.exe failed" }
        $SetupExe = Join-Path $OutputRoot "Moltskin-$Version-Setup-x64.exe"
        if (Test-Path $SetupExe) { $Artifacts += $SetupExe }
    } else {
        Write-Warning "[4/5] Inno Setup 6 (ISCC.exe) not found; skipping Setup.exe. Install Inno Setup 6 to build the installer."
    }
}

Write-Host "==> [5/5] Writing SHA256SUMS.txt..." -ForegroundColor Cyan
$SumsPath = Join-Path $OutputRoot "SHA256SUMS.txt"
$Lines = foreach ($file in $Artifacts) {
    $hash = (Get-FileHash -Algorithm SHA256 -Path $file).Hash.ToLowerInvariant()
    "$hash  $(Split-Path -Leaf $file)"
}
Set-Content -Path $SumsPath -Value $Lines -Encoding Ascii

Write-Host "`nDone! Windows release artifacts:" -ForegroundColor Green
$Lines | ForEach-Object { Write-Host "  $_" }

<#
.SYNOPSIS
  Builds dist\IgrisSetup.exe with Inno Setup (requires ISCC.exe from https://jrsoftware.org/isinfo.php).
#>
param([string]$Version = "1.0.0")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    foreach ($p in @(
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )) { if (Test-Path $p) { $iscc = $p; break } }
}
if (-not $iscc) { throw "Inno Setup 6 not found. Install it from https://jrsoftware.org/isinfo.php and re-run." }
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $env:TEMP "igris-installer-stage"
if (Test-Path $stage) { Remove-Item -Path $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
& $iscc "/DMyAppVersion=$Version" "/O$stage" (Join-Path $PSScriptRoot "igris.iss")
if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }
Copy-Item -Path (Join-Path $stage "IgrisSetup.exe") -Destination (Join-Path $dist "IgrisSetup.exe") -Force
Remove-Item -Path $stage -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Installer built in $dist"

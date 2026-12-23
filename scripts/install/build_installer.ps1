<#
.SYNOPSIS
  Builds dist\IgrisSetup.exe with Inno Setup (requires ISCC.exe from https://jrsoftware.org/isinfo.php).
.DESCRIPTION
  Pass -CertificateThumbprint <sha1> to Authenticode-sign the installer with a
  code-signing certificate installed in Cert:\CurrentUser\My or
  Cert:\LocalMachine\My. Signing requires signtool.exe from the Windows SDK.
#>
param(
    [string]$Version = "1.0.6",
    [string]$CertificateThumbprint = "",
    [string]$TimestampUrl = "http://timestamp.digicert.com"
)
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
$staticIndex = Join-Path $root "src\igris\server\static\index.html"
if (-not (Test-Path $staticIndex)) {
    Write-Warning "No bundled HUD build at src\igris\server\static\index.html; machines without Node.js 24+ will not have a HUD. Build it with 'npm ci && npm run build' in frontend first (the Windows installer workflow does this)."
}
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$stage = Join-Path $env:TEMP "igris-installer-stage"
if (Test-Path $stage) { Remove-Item -Path $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
& $iscc "/DMyAppVersion=$Version" "/O$stage" (Join-Path $PSScriptRoot "igris.iss")
if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }
$out = Join-Path $dist "IgrisSetup.exe"
Copy-Item -Path (Join-Path $stage "IgrisSetup.exe") -Destination $out -Force
Remove-Item -Path $stage -Recurse -Force -ErrorAction SilentlyContinue

if ($CertificateThumbprint) {
    $signtool = (Get-Command signtool.exe -ErrorAction SilentlyContinue).Source
    if (-not $signtool) {
        $sdkRoots = @(
            "${env:ProgramFiles(x86)}\Windows Kits\10\bin",
            "$env:ProgramFiles\Windows Kits\10\bin"
        ) | Where-Object { $_ -and (Test-Path $_) }
        foreach ($sdkRoot in $sdkRoots) {
            $candidate = Get-ChildItem -Path $sdkRoot -Recurse -Filter signtool.exe -ErrorAction SilentlyContinue |
                Where-Object { $_.FullName -match '\\x64\\signtool\.exe$' } |
                Sort-Object FullName -Descending |
                Select-Object -First 1
            if ($candidate) { $signtool = $candidate.FullName; break }
        }
    }
    if (-not $signtool) { throw "signtool.exe not found. Install the Windows SDK or add signtool to PATH." }
    & $signtool sign /sha1 $CertificateThumbprint /fd SHA256 /tr $TimestampUrl /td SHA256 $out
    if ($LASTEXITCODE -ne 0) { throw "signtool failed ($LASTEXITCODE)" }
    $sig = Get-AuthenticodeSignature $out
    Write-Host "Signed installer: $($sig.Status) - $($sig.SignerCertificate.Subject)"
    if ($sig.Status -ne "Valid") {
        Write-Warning "Signature status is $($sig.Status); use a trusted code-signing certificate for SmartScreen trust."
    }
} else {
    Write-Warning "IgrisSetup.exe is unsigned. Pass -CertificateThumbprint <sha1> with a trusted code-signing certificate in Cert:\CurrentUser\My to sign it."
}
Write-Host "Installer built in $dist"

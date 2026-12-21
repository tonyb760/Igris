<#
.SYNOPSIS
  Uninstalls Igris shortcuts, autostart and app folder. Your data (~/.igris) and Documents\Knowledge Base are kept unless -PurgeData.
#>
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\Igris"),
    [switch]$PurgeData,
    [switch]$DryRun
)
$ErrorActionPreference = "Continue"
if ($DryRun) { Write-Host "[Igris uninstall] Would stop Igris, remove shortcuts + autostart, remove $InstallDir"; if ($PurgeData) { Write-Host "and delete ~/.igris user data" }; exit 0 }
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match "igris_desktop|igris\.cli|igris\.exe|igris\\frontend.*vite" -and $_.Name -match "^(pythonw?|igris|node)\.exe$" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
$programs = [Environment]::GetFolderPath("Programs")
$startMenu = Join-Path $programs "Igris.lnk"
$startMenuDir = Join-Path $programs "Igris"
$desktop = Join-Path ([Environment]::GetFolderPath("Desktop")) "Igris.lnk"
Remove-Item -Force -ErrorAction SilentlyContinue $startMenu, $desktop
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $startMenuDir
Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name "Igris" -ErrorAction SilentlyContinue
$uninstallKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8A3E0D2C-7B44-4A9E-9F39-6A1C5C4B7D10}_is1'
if (Test-Path $uninstallKey) { Remove-Item -Path $uninstallKey -Recurse -Force -ErrorAction SilentlyContinue }
if (Test-Path $InstallDir) { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $InstallDir }
if ($PurgeData) { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $HOME ".igris") }
Write-Host "Igris uninstalled. Documents\Knowledge Base was kept (your files)."

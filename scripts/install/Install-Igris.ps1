<#
.SYNOPSIS
  Installs Igris into your user profile (no admin rights needed).
  During setup you can pick local Ollama (downloads Ollama + qwen3.5:2b) and/or
  sign in to one or more direct cloud providers (OpenCode Go, Groq, Mistral,
  xAI, Moonshot/Kimi, MiniMax, Atlas Cloud, Gemini, OpenAI, Claude, GLM,
  DeepSeek, OpenRouter, NVIDIA or a custom OpenAI-compatible endpoint).
  All keys are saved in ~/.igris/cloud-keys.env; switch the active model later
  in the app under Settings > AI Models.
.EXAMPLE
  .\Install-Igris.ps1 -DryRun
  .\Install-Igris.ps1 -StartWithWindows -DesktopShortcut
  .\Install-Igris.ps1 -Provider opencode -Model deepseek-v4.1-flash
  .\Install-Igris.ps1 -ConfigureBrainOnly -Provider ollama
#>
param(
    [string]$SourceDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path,
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Programs\Igris"),
    [string]$Provider = "",
    [string]$ApiKey = "",
    [string]$Model = "",
    [string]$ApiBase = "",
    [string]$SetupConfigFile = "",
    [string]$VoiceConfigFile = "",
    [string]$ConfigDir = (Join-Path $env:USERPROFILE ".igris"),
    [string]$AppVersion = "",
    [switch]$StartWithWindows,
    [switch]$DesktopShortcut,
    [switch]$NoLaunch,
    [switch]$Isolated,
    [switch]$ConfigureBrainOnly,
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"
if ($Isolated) {
    if (-not $PSBoundParameters.ContainsKey('InstallDir') -or -not $PSBoundParameters.ContainsKey('ConfigDir')) {
        throw 'Isolated installation requires explicit InstallDir and ConfigDir paths.'
    }
    $defaultInstall = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'Programs\Igris')).TrimEnd('\')
    $defaultConfig = [IO.Path]::GetFullPath((Join-Path $env:USERPROFILE '.igris')).TrimEnd('\')
    $targetInstall = [IO.Path]::GetFullPath($InstallDir).TrimEnd('\')
    $targetConfig = [IO.Path]::GetFullPath($ConfigDir).TrimEnd('\')
    foreach ($target in @($targetInstall, $targetConfig)) {
        foreach ($protected in @($defaultInstall, $defaultConfig)) {
            if ($target -ieq $protected -or $target.StartsWith($protected + '\', [StringComparison]::OrdinalIgnoreCase) -or $protected.StartsWith($target + '\', [StringComparison]::OrdinalIgnoreCase)) {
                throw 'Isolated paths must not overlap the default installation or configuration.'
            }
        }
    }
    if ($targetInstall -ieq $targetConfig -or $targetInstall.StartsWith($targetConfig + '\', [StringComparison]::OrdinalIgnoreCase) -or $targetConfig.StartsWith($targetInstall + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Isolated installation and configuration paths must be separate.'
    }
    if ($StartWithWindows -or $DesktopShortcut -or -not $NoLaunch) {
        throw 'Isolated installation requires -NoLaunch and does not create shortcuts or autostart entries.'
    }
}
$ConfigPath = Join-Path $ConfigDir "cloud-keys.env"
$InstallLog = Join-Path $ConfigDir "install.log"
function Write-InstallLog($m) {
    try {
        if (-not (Test-Path $ConfigDir)) { New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null }
        $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m
        Add-Content -Path $InstallLog -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue
    } catch { }
}
function Say($m) { Write-Host "[Igris install] $m"; Write-InstallLog $m }
trap {
    $detail = ($_ | Out-String).Trim()
    if ($_.InvocationInfo) { $detail += " | at line $($_.InvocationInfo.ScriptLineNumber): $($_.InvocationInfo.Line.Trim())" }
    Write-InstallLog ("ERROR: " + $detail)
    Write-Error $_ -ErrorAction Continue
    exit 1
}
Write-InstallLog ("Starting Install-Igris.ps1 | SourceDir=$SourceDir | InstallDir=$InstallDir | ConfigDir=$ConfigDir | AppVersion=$AppVersion")
Write-InstallLog "Installer arguments omitted for privacy"
$OllamaDefaultModel = "qwen3.5:2b"
$BrainProviders = [ordered]@{
    opencode = @{ Label = "OpenCode Go"; KeyVar = "OPENCODE_API_KEY"; Default = "deepseek-v4.1-flash" }
    groq = @{ Label = "Groq"; KeyVar = "GROQ_API_KEY"; Default = "openai/gpt-oss-120b" }
    mistral = @{ Label = "Mistral"; KeyVar = "MISTRAL_API_KEY"; Default = "mistral-small-latest" }
    xai = @{ Label = "xAI (Grok)"; KeyVar = "XAI_API_KEY"; Default = "grok-4.7" }
    moonshot = @{ Label = "Moonshot (Kimi)"; KeyVar = "MOONSHOT_API_KEY"; Default = "kimi-k3.1-pro" }
    minimax = @{ Label = "MiniMax"; KeyVar = "MINIMAX_API_KEY"; Default = "MiniMax-M3" }
    atlascloud = @{ Label = "Atlas Cloud"; KeyVar = "ATLASCLOUD_API_KEY"; Default = "atlascloud/openai/gpt-5.4-mini" }
    gemini = @{ Label = "Gemini"; KeyVar = "GEMINI_API_KEY"; Default = "gemini-3.8-flash" }
    openai = @{ Label = "OpenAI"; KeyVar = "OPENAI_API_KEY"; Default = "gpt-6-luna" }
    claude = @{ Label = "Claude"; KeyVar = "ANTHROPIC_API_KEY"; Default = "claude-haiku-5-5" }
    glm = @{ Label = "GLM (Z.ai)"; KeyVar = "ZAI_API_KEY"; Default = "glm-5.3-flash" }
    deepseek = @{ Label = "DeepSeek"; KeyVar = "DEEPSEEK_API_KEY"; Default = "deepseek-chat" }
    openrouter = @{ Label = "OpenRouter"; KeyVar = "OPENROUTER_API_KEY"; Default = "nvidia/nemotron-3.5-lightning:free" }
    nvidia = @{ Label = "NVIDIA"; KeyVar = "NVIDIA_API_KEY"; Default = "nvidia/nemotron-3.5-lightning-30b-a3b" }
    custom = @{ Label = "Custom OpenAI-compatible"; KeyVar = "IGRIS_API_KEY"; Default = "" }
}

# ---------------------------------------------------------------------------
# Brain setup helpers (local Ollama or a direct provider)
# ---------------------------------------------------------------------------

function Test-Interactive {
    if ($env:IGRIS_INSTALL_NONINTERACTIVE) { return $false }
    try { if ([Console]::IsInputRedirected) { return $false } } catch { return $false }
    return [Environment]::UserInteractive
}

function Read-SecretText {
    param([string]$Prompt)
    $secure = Read-Host $Prompt -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

function Find-OllamaExe {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { return $cmd.Source }
    $candidates = @()
    if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe") }
    if ($env:ProgramFiles) { $candidates += (Join-Path $env:ProgramFiles "Ollama\ollama.exe") }
    foreach ($c in $candidates) { if (Test-Path $c) { return $c } }
    return $null
}

function Test-OllamaApi {
    try {
        $r = Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -TimeoutSec 3
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Install-Ollama {
    $exe = Find-OllamaExe
    if ($exe) { return $exe }
    Say "Ollama not found - downloading the Ollama installer..."
    try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }
    $setup = Join-Path $env:TEMP "OllamaSetup.exe"
    Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $setup -UseBasicParsing
    if (-not (Test-Path $setup)) { throw "Ollama installer download failed" }
    try {
        $sig = Get-AuthenticodeSignature -FilePath $setup -ErrorAction SilentlyContinue
        if ($sig -and $sig.Status -ne "Valid") { Write-Warning "Ollama installer signature status: $($sig.Status)" }
    } catch { }
    Say "Installing Ollama (silent)..."
    $proc = Start-Process -FilePath $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
    Remove-Item -Path $setup -Force -ErrorAction SilentlyContinue
    $exe = Find-OllamaExe
    if (-not $exe) { throw "Ollama install did not finish (exit $($proc.ExitCode))" }
    Say "Ollama installed: $exe"
    return $exe
}

function Start-OllamaServerIfNeeded {
    param([string]$Exe)
    if (Test-OllamaApi) { return }
    Say "Starting Ollama..."
    Start-Process -FilePath $Exe -ArgumentList "serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        if (Test-OllamaApi) { return }
    }
    throw "Ollama API did not start on http://localhost:11434"
}

function Test-OllamaModelPresent {
    param([string]$Exe, [string]$ModelName)
    try {
        foreach ($line in @(& $Exe list 2>$null)) {
            if (-not $line) { continue }
            $first = ($line.Trim() -split "\s+")[0]
            if ($first -eq $ModelName) { return $true }
        }
    } catch { }
    return $false
}

function Install-OllamaModel {
    param([string]$Exe, [string]$ModelName)
    if (Test-OllamaModelPresent -Exe $Exe -ModelName $ModelName) {
        Say "Ollama model $ModelName is already installed"
        return
    }
    Say "Downloading Ollama model $ModelName (about 2 GB - this can take a few minutes)..."
    & $Exe pull $ModelName
    if ($LASTEXITCODE -ne 0) { throw "ollama pull $ModelName failed (exit $LASTEXITCODE)" }
    Say "Ollama model $ModelName ready"
}

function Find-Uv {
    $cmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { return $cmd.Source }
    foreach ($candidate in @(
        (Join-Path $env:USERPROFILE ".local\bin\uv.exe"),
        (Join-Path $env:USERPROFILE ".cargo\bin\uv.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\uv\uv.exe")
    )) {
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Install-Uv {
    Say "uv not found - installing uv (user scope)"
    $installer = Join-Path $env:TEMP "igris-uv-install.ps1"
    try {
        try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }
        Invoke-WebRequest -Uri "https://astral.sh/uv/install.ps1" -OutFile $installer -UseBasicParsing
        $proc = Start-Process -FilePath "powershell.exe" -ArgumentList "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $installer -NoNewWindow -Wait -PassThru
        Write-InstallLog "uv installer exit: $($proc.ExitCode)"
    } finally {
        Remove-Item -Force $installer -ErrorAction SilentlyContinue
    }
    $found = Find-Uv
    if (-not $found) {
        throw "uv could not be installed automatically. Install it from https://docs.astral.sh/uv/getting-started/installation/ and re-run."
    }
    $dir = Split-Path -Parent $found
    if (($env:PATH -split ';') -notcontains $dir) { $env:PATH = "$dir;$env:PATH" }
    Say "uv installed: $found"
    return $found
}

function Test-NodeToolchain {
    $node = Get-Command node -ErrorAction SilentlyContinue
    $npm = Get-Command npm -ErrorAction SilentlyContinue
    if (-not ($node -and $npm)) { return $false }
    try {
        $nv = (& $node.Source -v 2>$null | Select-Object -First 1).Trim().TrimStart("v")
        $npmv = (& $npm.Source --version 2>$null | Select-Object -First 1).Trim()
        $nodeObj = [version]($nv -replace '[^0-9.].*$', '')
        $npmObj = [version](($npmv -split '-')[0])
        return ($nodeObj -ge [version]"22.22") -and ($npmObj -ge [version]"11.19.0") -and ($npmObj -lt [version]"12.0.0")
    } catch { return $false }
}

function Set-IgrisEnv {
    # Update keys in cloud-keys.env, keeping unrelated lines and making a backup.
    param([string]$Path, [hashtable]$Values, [string[]]$RemoveKeys = @())
    $dir = Split-Path -Parent $Path
    if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    $existing = @()
    if (Test-Path $Path) {
        $stamp = Get-Date -Format "yyyyMMddTHHmmssZ"
        Copy-Item -Path $Path -Destination "$Path.backup.$stamp" -Force -ErrorAction SilentlyContinue
        $existing = @(Get-Content -Path $Path -Encoding UTF8 -ErrorAction SilentlyContinue)
    }
    $out = @()
    $seen = @{}
    foreach ($line in $existing) {
        if ($null -eq $line) { continue }
        $trim = $line.Trim()
        if ($trim -and -not $trim.StartsWith("#") -and $line.Contains("=")) {
            $idx = $line.IndexOf("=")
            $k = $line.Substring(0, $idx).Trim()
            $isRemoved = $false
            foreach ($rk in $RemoveKeys) { if ($rk -eq $k) { $isRemoved = $true; break } }
            if ($isRemoved) { continue }
            if ($Values.ContainsKey($k)) {
                if (-not $seen.ContainsKey($k)) {
                    $out += ("$k=" + [string]$Values[$k])
                    $seen[$k] = $true
                }
                continue
            }
        }
        $out += $line
    }
    foreach ($k in $Values.Keys) {
        if (-not $seen.ContainsKey($k)) {
            $out += ("$k=" + [string]$Values[$k])
            $seen[$k] = $true
        }
    }
    $enc = New-Object System.Text.UTF8Encoding($false)
    [IO.File]::WriteAllLines($Path, [string[]]$out, $enc)
}

function Get-EnvValue {
    param([string]$Path, [string]$Key)
    if (-not (Test-Path $Path)) { return "" }
    foreach ($line in @(Get-Content -Path $Path -Encoding UTF8 -ErrorAction SilentlyContinue)) {
        if ($null -eq $line) { continue }
        $trim = $line.Trim()
        if (-not $trim -or $trim.StartsWith("#")) { continue }
        $i = $line.IndexOf("=")
        if ($i -le 0) { continue }
        if ($line.Substring(0, $i).Trim() -eq $Key) { return $line.Substring($i + 1).Trim() }
    }
    return ""
}

function Read-BrainSetupFile {
    param([string]$Path)
    $result = @{}
    if (-not (Test-Path $Path)) { return $result }
    try {
        foreach ($line in @(Get-Content -Path $Path -Encoding UTF8 -ErrorAction Stop)) {
            if ($null -eq $line) { continue }
            $i = $line.IndexOf("=")
            if ($i -gt 0) {
                $k = $line.Substring(0, $i).Trim().ToLower()
                $v = $line.Substring($i + 1).Trim()
                if ($k) { $result[$k] = $v }
            }
        }
    } finally {
        Remove-Item -Path $Path -Force -ErrorAction SilentlyContinue
    }
    return $result
}

function Resolve-BrainSetup {
    param([string]$ProviderName, [string]$Key, [string]$ModelName, [string]$Base, [string]$SetupFile)
    $choice = @{ Active = ""; Setup = @{} }
    if ($SetupFile) {
        $cfg = Read-BrainSetupFile -Path $SetupFile
        $multi = $false
        foreach ($k in $cfg.Keys) { if ($k.Contains(".") -or $k -eq "active") { $multi = $true; break } }
        if ($multi) {
            if ($cfg.ContainsKey("active")) { $choice.Active = $cfg["active"] }
            foreach ($k in $cfg.Keys) {
                $idx = $k.IndexOf(".")
                if ($idx -le 0) { continue }
                $p = $k.Substring(0, $idx)
                $field = $k.Substring($idx + 1)
                if (-not $choice.Setup.ContainsKey($p)) {
                    $choice.Setup[$p] = @{ ApiKey = ""; Model = ""; ApiBase = "" }
                }
                if ($field -eq "api_key") { $choice.Setup[$p].ApiKey = $cfg[$k] }
                elseif ($field -eq "model") { $choice.Setup[$p].Model = $cfg[$k] }
                elseif ($field -eq "base_url") { $choice.Setup[$p].ApiBase = $cfg[$k] }
            }
        } elseif ($cfg.ContainsKey("provider")) {
            $p = $cfg["provider"]
            if ($p -and $p -ne "skip") {
                $choice.Active = $p
                $entry = @{ ApiKey = ""; Model = ""; ApiBase = "" }
                if ($cfg.ContainsKey("api_key")) { $entry.ApiKey = $cfg["api_key"] }
                if ($cfg.ContainsKey("model")) { $entry.Model = $cfg["model"] }
                if ($cfg.ContainsKey("api_base")) { $entry.ApiBase = $cfg["api_base"] }
                $choice.Setup[$p] = $entry
            } else {
                $choice.Active = "skip"
            }
        }
        if (-not $choice.Active) {
            if ($choice.Setup.ContainsKey("ollama")) { $choice.Active = "ollama" }
            else { foreach ($p in $choice.Setup.Keys) { $choice.Active = $p; break } }
        }
        if (-not $choice.Active) { $choice.Active = "skip" }
        return $choice
    }
    if ($ProviderName -or $Key -or $ModelName -or $Base) {
        $p = ""
        if ($ProviderName) { $p = $ProviderName.ToLower() }
        if (-not $p -or $p -eq "skip") { $choice.Active = "skip"; return $choice }
        $entry = @{ ApiKey = $Key; Model = $ModelName; ApiBase = $Base }
        if ($p -eq "ollama") { $entry.ApiKey = ""; $entry.ApiBase = "" }
        $choice.Setup[$p] = $entry
        $choice.Active = $p
        return $choice
    }
    if (-not (Test-Interactive)) {
        Say "No brain selection given; leaving any existing configuration untouched."
        $choice.Active = "skip"
        return $choice
    }
    Write-Host ""
    Write-Host "How should Igris think? You can add more providers later in Settings > AI Models."
    Write-Host "  1) Local Ollama - free and private (downloads Ollama + qwen3.5:2b, about 2 GB) [recommended]"
    Write-Host "  2) Direct cloud providers - enter API keys for one or more providers"
    Write-Host "  0) Skip for now"
    $pick = Read-Host "Choose a number [1]"
    if (-not $pick) { $pick = "1" }
    if ($pick -eq "0") { $choice.Active = "skip"; return $choice }
    if ($pick -eq "1") {
        $m = Read-Host "Local model [$OllamaDefaultModel]"
        if (-not $m) { $m = $OllamaDefaultModel }
        $choice.Setup["ollama"] = @{ ApiKey = ""; Model = $m; ApiBase = "" }
        $choice.Active = "ollama"
        return $choice
    }
    if ($pick -ne "2") { Say "Invalid choice; skipping brain setup."; $choice.Active = "skip"; return $choice }
    $names = @($BrainProviders.Keys)
    Write-Host ""
    Write-Host "Direct providers:"
    for ($i = 0; $i -lt $names.Count; $i++) {
        $n = $names[$i]
        $info = $BrainProviders[$n]
        $def = $info.Default
        if (-not $def) { $def = "enter model next" }
        Write-Host ("  {0,2}) {1} - default model: {2}" -f ($i + 1), $info.Label, $def)
    }
    $raw = Read-Host "Enter provider numbers separated by commas (e.g. 1,2,5) or 0 to skip"
    if (-not $raw -or $raw.Trim() -eq "0") { $choice.Active = "skip"; return $choice }
    $picked = @()
    foreach ($part in ($raw -split "[,\s]+")) {
        if (-not $part) { continue }
        $num = 0
        if (-not [int]::TryParse($part, [ref]$num)) { continue }
        if ($num -lt 1 -or $num -gt $names.Count) { continue }
        $n = $names[$num - 1]
        if ($picked -notcontains $n) { $picked += $n }
    }
    if ($picked.Count -eq 0) { Say "No valid providers selected; skipping brain setup."; $choice.Active = "skip"; return $choice }
    foreach ($n in $picked) {
        $info = $BrainProviders[$n]
        $baseInput = ""
        if ($n -eq "custom") { $baseInput = Read-Host "Base URL for custom provider (e.g. https://host/v1)" }
        $default = $info.Default
        $m = Read-Host "Model for $($info.Label) [$default]"
        if (-not $m) { $m = $default }
        $k = Read-SecretText "Paste $($info.Label) API key (hidden)"
        $choice.Setup[$n] = @{ ApiKey = $k; Model = $m; ApiBase = $baseInput }
    }
    if ($picked.Count -gt 1) {
        Write-Host ""
        Write-Host "Which provider should be active now?"
        for ($i = 0; $i -lt $picked.Count; $i++) {
            Write-Host ("  {0}) {1}" -f ($i + 1), $BrainProviders[$picked[$i]].Label)
        }
        $ap = Read-Host "Choose a number [1]"
        $ai = 0
        if ($ap) { [void][int]::TryParse($ap, [ref]$ai) }
        if ($ai -lt 1 -or $ai -gt $picked.Count) { $ai = 1 }
        $choice.Active = $picked[$ai - 1]
    } else {
        $choice.Active = $picked[0]
    }
    return $choice
}

function Invoke-BrainSetup {
    param([hashtable]$Choice, [string]$TargetPath)
    if (-not $Choice -or -not $Choice.Active -or $Choice.Active -eq "skip" -or -not $Choice.Setup -or $Choice.Setup.Count -eq 0) {
        Say "Brain setup skipped - edit $TargetPath later (or use Settings > AI Models in the app)."
        return
    }
    $setup = $Choice.Setup
    $active = $Choice.Active
    $ollamaOk = $false
    if ($setup.ContainsKey("ollama")) {
        $oModel = $setup["ollama"].Model
        if (-not $oModel) { $oModel = $OllamaDefaultModel }
        $setup["ollama"].Model = $oModel
        try {
            $exe = Install-Ollama
            Start-OllamaServerIfNeeded -Exe $exe
            Install-OllamaModel -Exe $exe -ModelName $oModel
            $ollamaOk = $true
        } catch {
            Write-Warning "Local Ollama setup failed: $($_.Exception.Message)"
            Write-Warning "Install Ollama from https://ollama.com/download, run 'ollama pull $oModel', then pick Ollama in Settings > AI Models."
        }
    }
    $values = @{}
    $remove = @()
    $saved = @()
    foreach ($p in $setup.Keys) {
        if ($p -eq "ollama") { continue }
        if (-not $BrainProviders.Contains($p)) { Write-Warning "Unknown provider '$p'; skipped."; continue }
        $info = $BrainProviders[$p]
        $entry = $setup[$p]
        $k = $entry.ApiKey
        if (-not $k) { Write-Warning "No API key given for $($info.Label); skipped."; continue }
        if ($p -eq "custom" -and -not $entry.ApiBase) {
            Write-Warning "Custom provider needs a base URL; skipped."
            continue
        }
        $values[$info.KeyVar] = $k
        if ($p -eq "custom") { $values["IGRIS_API_BASE"] = $entry.ApiBase }
        $saved += $p
    }
    if ($active -eq "ollama") {
        if ($ollamaOk) {
            $values["IGRIS_PROVIDER"] = "ollama"
            $values["IGRIS_BRAIN_MODEL"] = $setup["ollama"].Model
        } elseif ($saved.Count -gt 0) {
            Write-Warning "Ollama is unavailable; using $($BrainProviders[$saved[0]].Label) as the active provider for now."
            $active = $saved[0]
        } else {
            Write-Warning "Igris was installed without a configured brain. Open Settings > AI Models to add one."
            return
        }
    }
    $activeModel = ""
    if ($active -ne "ollama") {
        if ($saved -notcontains $active) {
            if ($saved.Count -gt 0) {
                Write-Warning "Active provider '$active' was not configured; using $($BrainProviders[$saved[0]].Label)."
                $active = $saved[0]
            } else {
                Write-Warning "No usable provider selected; brain setup skipped."
                return
            }
        }
        $entry = $setup[$active]
        $info = $BrainProviders[$active]
        $activeModel = $entry.Model
        if (-not $activeModel) { $activeModel = $info.Default }
        if ($active -eq "custom" -and -not $activeModel) {
            Write-Warning "Custom provider needs a model name; switch to another provider or re-run -ConfigureBrainOnly."
            if ($saved.Count -gt 1) {
                foreach ($p in $saved) { if ($p -ne "custom") { $active = $p; $activeModel = $setup[$p].Model; if (-not $activeModel) { $activeModel = $BrainProviders[$p].Default }; break } }
            } else {
                # Save the key/base for later model selection, but leave active config untouched.
                Set-IgrisEnv -Path $TargetPath -Values $values
                Say "Saved provider keys in $TargetPath - pick a model in Settings > AI Models."
                return
            }
        }
        $values["IGRIS_PROVIDER"] = $active
        $values["IGRIS_BRAIN_MODEL"] = $activeModel
    }
    $oldProvider = (Get-EnvValue -Path $TargetPath -Key "IGRIS_PROVIDER").ToLower()
    if ($oldProvider -eq "custom" -and $active -ne "custom" -and ($saved -notcontains "custom")) {
        $remove += @("IGRIS_API_KEY", "IGRIS_EXTRA_HEADERS", "IGRIS_API_BASE")
    }
    Set-IgrisEnv -Path $TargetPath -Values $values -RemoveKeys $remove
    if ($active -eq "ollama") {
        Say "Brain configured: local Ollama ($($values['IGRIS_BRAIN_MODEL'])) -> $TargetPath"
    } else {
        Say "Brain configured: $active ($activeModel) -> $TargetPath"
    }
    if ($saved.Count -gt 1) {
        $labels = @()
        foreach ($p in $saved) { $labels += $BrainProviders[$p].Label }
        Say "Saved API keys for: $($labels -join ', ') - switch models anytime in Settings > AI Models."
    }
}

$KnownVoicePacks = @("en-core", "en-extra", "fr", "es", "it", "de", "hi")

function Resolve-VoicePacks {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path $Path)) { return @() }
    $packs = @()
    foreach ($line in @(Get-Content -Path $Path)) {
        $name = "$line".Trim().ToLower()
        if (-not $name) { continue }
        if (($KnownVoicePacks -contains $name) -and ($packs -notcontains $name)) { $packs += $name }
    }
    return $packs
}

function Invoke-VoiceSetup {
    param([string]$SelectionFile, [string]$InstallDir, [string]$ConfigDir, [string]$PythonExe)
    $packs = @(Resolve-VoicePacks -Path $SelectionFile)
    if ($packs.Count -eq 0) {
        Say "Voice packs: no installer selection; leaving voice settings unchanged."
        return
    }
    if (-not (Test-Path $PythonExe)) {
        Say "Voice packs: Python env not ready; skipping local voice download."
        return
    }
    $voiceJson = Join-Path $ConfigDir "voice.json"
    $packList = $packs -join ","
    Write-InstallLog "Applying voice packs: $packList -> $voiceJson"
    try {
        $srcDir = Join-Path $InstallDir "src"
        $prevPyPath = $env:PYTHONPATH
        if ($prevPyPath) { $env:PYTHONPATH = "$srcDir;$prevPyPath" } else { $env:PYTHONPATH = $srcDir }
        try {
            $out = & $PythonExe -m igris.voice_catalog apply --packs $packList --config-file $voiceJson 2>&1
            $voiceCode = $LASTEXITCODE
        } finally {
            if ($null -eq $prevPyPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue }
            else { $env:PYTHONPATH = $prevPyPath }
        }
        if ($voiceCode -ne 0) { throw "voice_catalog exited $voiceCode" }
        Write-InstallLog ("Voice setup output: " + (($out | Out-String).Trim()))
        Say "Voice packs ready: $packList (local Kokoro voices downloaded; more can be enabled in Settings > Voice)."
        foreach ($line in @($out)) {
            if ("$line" -match 'failed|Warning|Error') { Write-Warning "$line" }
        }
    } catch {
        Write-Warning "Could not apply voice packs: $($_.Exception.Message). You can enable voices later in Settings > Voice."
        Write-InstallLog ("Voice setup warning: " + ($_ | Out-String).Trim())
    }
}

if (-not (Test-Path (Join-Path $SourceDir "pyproject.toml"))) { throw "No pyproject.toml in $SourceDir" }
if (-not (Test-Path (Join-Path $SourceDir "src\igris"))) { throw "No src\igris in $SourceDir" }

if ($DryRun) {
    Say "Would install from: $SourceDir"
    Say "Install folder: $InstallDir"
    Say "Steps: copy files, create Python env with uv, download chosen voice packs, build HUD (npm), create Documents\Knowledge Base, shortcuts, optional Start with Windows, launch Igris."
    if ($Provider -eq "ollama") {
        $dryModel = $Model
        if (-not $dryModel) { $dryModel = $OllamaDefaultModel }
        Say "Brain: would install Ollama if missing, pull $dryModel, and write IGRIS_PROVIDER=ollama to $ConfigPath."
    } elseif ($Provider) {
        Say "Brain: would configure provider '$Provider' in $ConfigPath (local Ollama or a direct provider)."
    } else {
        Say "Brain setup: asks Local Ollama (downloads Ollama + qwen3.5:2b) or one or more direct providers (OpenCode Go, Groq, Mistral, xAI, Moonshot/Kimi, MiniMax, Atlas Cloud, Gemini, OpenAI, Claude, GLM, DeepSeek, OpenRouter, NVIDIA, custom) and saves them in $ConfigPath."
    }
    exit 0
}

if ($ConfigureBrainOnly) {
    $choice = Resolve-BrainSetup -ProviderName $Provider -Key $ApiKey -ModelName $Model -Base $ApiBase -SetupFile $SetupConfigFile
    Invoke-BrainSetup -Choice $choice -TargetPath $ConfigPath
    exit 0
}

$same = ([IO.Path]::GetFullPath($SourceDir).TrimEnd('\') -ieq [IO.Path]::GetFullPath($InstallDir).TrimEnd('\'))
if (-not $same) {
    Say "Copying app to $InstallDir"
    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    $rc = robocopy $SourceDir $InstallDir /E /XD .venv node_modules __pycache__ .streamlit .pytest_cache /XF *.pyc /NFL /NDL /NJH /NJS /NP
    if ($LASTEXITCODE -ge 8) { throw "Copy failed (robocopy exit $LASTEXITCODE)" }
} else { Say "Using $InstallDir in place" }

$uv = Find-Uv
if (-not $uv) { $uv = Install-Uv }
Write-InstallLog "uv path: $uv"
$py = Join-Path $InstallDir ".venv\Scripts\python.exe"
$needsSync = -not (Test-Path $py)
$versionChanged = $false
if (-not $needsSync -and $AppVersion) {
    $currentVersion = ""
    try {
        $currentVersion = (& $py -c "import importlib.metadata as m; print(m.version('Igris'))" 2>$null | Select-Object -First 1)
    } catch { $currentVersion = "" }
    if (("$currentVersion").Trim() -ne $AppVersion) {
        $needsSync = $true
        $versionChanged = $true
        Say "Updating Igris Python environment to version $AppVersion"
    }
}
if ($needsSync) {
    if (Test-Path $py) { Say "Updating Python environment and Igris (this can take a few minutes)" }
    else { Say "Creating Python environment and installing Igris (this can take a few minutes)" }
    Push-Location $InstallDir
    try {
        $uvOut = Join-Path $ConfigDir "install-uv.log"
        $uvErr = Join-Path $ConfigDir "install-uv.err.log"
        Write-InstallLog ("Running uv sync | PS64=$([Environment]::Is64BitProcess) | " + $uv)
        $uvArgs = @("sync", "--locked", "--python", "3.12", "--extra", "desktop", "--extra", "voice", "--extra", "igris-desktop", "--extra", "browser")
        if ($versionChanged) { $uvArgs += @("--reinstall-package", "igris") }
        $prevPretend = $env:SETUPTOOLS_SCM_PRETEND_VERSION
        if ($AppVersion) { $env:SETUPTOOLS_SCM_PRETEND_VERSION = $AppVersion }
        try {
            $uvProc = Start-Process -FilePath $uv -ArgumentList $uvArgs -WorkingDirectory $InstallDir -NoNewWindow -Wait -PassThru -RedirectStandardOutput $uvOut -RedirectStandardError $uvErr
        } finally {
            if ($null -eq $prevPretend) { Remove-Item Env:SETUPTOOLS_SCM_PRETEND_VERSION -ErrorAction SilentlyContinue }
            else { $env:SETUPTOOLS_SCM_PRETEND_VERSION = $prevPretend }
        }
        $uvCode = $uvProc.ExitCode
        Write-InstallLog "uv sync exit: $uvCode"
        if ($uvCode -ne 0) {
            $tail = @(Get-Content -Path $uvErr -Tail 15 -ErrorAction SilentlyContinue) + @(Get-Content -Path $uvOut -Tail 15 -ErrorAction SilentlyContinue)
            throw "uv sync failed ($uvCode): $($tail -join ' | ')"
        }
    } finally { Pop-Location }
} else { Say "Existing Python environment found" }

$frontend = Join-Path $InstallDir "frontend"
$staticIndex = Join-Path $InstallDir "src\igris\server\static\index.html"
$npm = (Get-Command npm -ErrorAction SilentlyContinue).Source
if ((Test-NodeToolchain) -and $npm -and (Test-Path (Join-Path $frontend "package.json"))) {
    $depsOk = $false
    if (Test-Path (Join-Path $frontend "node_modules")) {
        Push-Location $frontend; try { & npm ls --depth=0 --silent 2>$null | Out-Null; $depsOk = ($LASTEXITCODE -eq 0) } finally { Pop-Location }
    }
    if (-not $depsOk) {
        Say "Installing HUD dependencies (npm install)"
        Push-Location $frontend; try { & npm install --no-audit --no-fund; if ($LASTEXITCODE -ne 0) { throw "npm install failed" } } finally { Pop-Location }
    }
    Say "Building HUD"
    Push-Location $frontend; try { & npm run build | Out-Null } finally { Pop-Location }
} elseif (Test-Path $staticIndex) {
    Say "Node.js 24+ not found - using the bundled HUD build"
} else {
    throw "Node.js 24+ (npm 11.19+) is required to build the HUD and no bundled HUD build exists. Install Node.js from https://nodejs.org and re-run."
}

$docs = if ($Isolated) { $ConfigDir } else { [Environment]::GetFolderPath("MyDocuments") }
if ($docs) { New-Item -ItemType Directory -Force -Path (Join-Path $docs "Knowledge Base") | Out-Null; Say "Knowledge Base ready: $(Join-Path $docs 'Knowledge Base')" }

$choice = Resolve-BrainSetup -ProviderName $Provider -Key $ApiKey -ModelName $Model -Base $ApiBase -SetupFile $SetupConfigFile
Invoke-BrainSetup -Choice $choice -TargetPath $ConfigPath
Invoke-VoiceSetup -SelectionFile $VoiceConfigFile -InstallDir $InstallDir -ConfigDir $ConfigDir -PythonExe $py

if (-not $Isolated) {
$shell = New-Object -ComObject WScript.Shell
$startMenu = Join-Path ([Environment]::GetFolderPath("Programs")) "Igris.lnk"
$lnk = $shell.CreateShortcut($startMenu)
$lnk.TargetPath = Join-Path $InstallDir ".venv\Scripts\pythonw.exe"
$lnk.Arguments = "-m igris.igris_desktop"
$lnk.WorkingDirectory = $InstallDir
$lnk.Description = "Igris - Personal AI"
$iconPath = Join-Path $InstallDir "assets\igris-logo.ico"
if (Test-Path $iconPath) { $lnk.IconLocation = "$iconPath,0" }
$lnk.Save(); Say "Start Menu shortcut created"
if ($DesktopShortcut) {
    $lnk2 = $shell.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Igris.lnk"))
    $lnk2.TargetPath = $lnk.TargetPath; $lnk2.Arguments = $lnk.Arguments; $lnk2.WorkingDirectory = $InstallDir
    if (Test-Path $iconPath) { $lnk2.IconLocation = "$iconPath,0" }
    $lnk2.Save(); Say "Desktop shortcut created"
}
if ($StartWithWindows) {
    $run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    Set-ItemProperty -Path $run -Name "Igris" -Value ('"' + (Join-Path $InstallDir ".venv\Scripts\pythonw.exe") + '" -m igris.igris_desktop')
    Say "Start with Windows enabled"
}
}
Say "Installed to $InstallDir"
if (-not $NoLaunch) {
    Start-Process -FilePath (Join-Path $InstallDir ".venv\Scripts\pythonw.exe") -ArgumentList "-m", "igris.igris_desktop", "--open" -WorkingDirectory $InstallDir
    Say "Igris launched"
}

#Requires -Version 5.1
# Mutarjim - Windows installer. Needs internet once; the app runs offline afterwards.
param([switch]$Light, [switch]$NoLLM, [switch]$Cpu)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
New-Item -ItemType Directory -Force -Path "$Root\data", "$Root\models", "$Root\bin" | Out-Null
Start-Transcript -Path "$Root\data\install.log" -Append | Out-Null

function Step($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Cyan }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Fail($msg) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($msg, "مترجم", "OK", "Error") | Out-Null
    Stop-Transcript | Out-Null
    exit 1
}

if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Fail "برنامج winget غير موجود. حدّث 'App Installer' من متجر مايكروسوفت ثم أعد التشغيل."
}

# ---------------------------------------------------------------- Python (3.10 - 3.12)
Step "Python"
function Test-Py([string]$exe, [string[]]$pre) {
    # Runs the interpreter for real: stale registrations or missing files fail here.
    $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    try {
        $v = & $exe @pre -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
        return ($LASTEXITCODE -eq 0 -and "$v".Trim() -match '^3\.(10|11|12)$')
    } catch { return $false } finally { $ErrorActionPreference = $old }
}
function Find-Py {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($ver in "3.11", "3.12", "3.10") { if (Test-Py "py" @("-$ver")) { return @("py", "-$ver") } }
    }
    $cands = foreach ($n in "311", "312", "310") {
        "$env:LOCALAPPDATA\Programs\Python\Python$n\python.exe"
        "$env:ProgramFiles\Python$n\python.exe"
    }
    foreach ($c in $cands) { if ((Test-Path $c) -and (Test-Py $c @())) { return @($c) } }
    return $null
}
$py = @(Find-Py | Where-Object { $_ })
if (-not $py) {
    Write-Host "   Python missing or broken: installing"
    $old = $ErrorActionPreference; $ErrorActionPreference = "Continue"
    winget install -e --id Python.Python.3.12 --scope user --force --silent --accept-package-agreements --accept-source-agreements
    if (-not (Find-Py)) {
        winget install -e --id Python.Python.3.11 --scope user --force --silent --accept-package-agreements --accept-source-agreements
    }
    $ErrorActionPreference = $old
    Refresh-Path
    $py = @(Find-Py | Where-Object { $_ })
}
if (-not $py) { Fail "تعذّر تثبيت Python. ثبّته يدوياً من python.org (نسخة 3.12) ثم أعد تشغيل ملف التثبيت." }
Write-Host "   using: $($py -join ' ')"

# ---------------------------------------------------------------- ffmpeg
Step "ffmpeg"
if (-not (Test-Path "$Root\bin\ffmpeg.exe")) {
    winget install -e --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements
    $exe = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue |
           Select-Object -First 1
    if (-not $exe) { Refresh-Path; $c = Get-Command ffmpeg -ErrorAction SilentlyContinue; if ($c) { $exe = Get-Item $c.Source } }
    if (-not $exe) { Fail "تعذّر تثبيت ffmpeg." }
    Copy-Item $exe.FullName "$Root\bin\ffmpeg.exe" -Force
}

# ---------------------------------------------------------------- Python packages
Step "Python environment"
if (-not (Test-Path "$Root\.venv\Scripts\python.exe")) {
    $pyArgs = @($py | Select-Object -Skip 1)
    & $py[0] @pyArgs -m venv "$Root\.venv"
}
$vpy = "$Root\.venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip wheel

$gpu = (-not $Cpu) -and [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
if ($gpu) {
    Step "NVIDIA GPU found: installing GPU build"
    & $vpy -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124
} else {
    Step "No NVIDIA GPU: installing CPU build"
    & $vpy -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
}
& $vpy -m pip install -r "$Root\requirements.txt"
if ($LASTEXITCODE -ne 0) { Fail "تعذّر تثبيت المكتبات. راجع الملف data\install.log" }

# ---------------------------------------------------------------- models
Step "Downloading models (one time, large download)"
$env:HF_HOME = "$Root\models"
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = "1"
if ($Light) { & $vpy "$Root\download_models.py" --whisper medium }
else        { & $vpy "$Root\download_models.py" }
if ($LASTEXITCODE -ne 0) { Fail "تعذّر تحميل النماذج. تأكد من الإنترنت وأعد تشغيل التثبيت، وبيكمل من مكان ما وقف." }

# ---------------------------------------------------------------- local report model
$llm = if ($Light) { "qwen2.5:3b" } else { "qwen2.5:7b" }
if (-not $NoLLM) {
    Step "Report model ($llm via Ollama)"
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
        winget install -e --id Ollama.Ollama --silent --accept-package-agreements --accept-source-agreements
        Refresh-Path
    }
    $ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
    if (-not $ollama) { $ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
    if (Test-Path $ollama) {
        try { & $ollama list *> $null } catch {}
        if ($LASTEXITCODE -ne 0) { Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 4 }
        & $ollama pull $llm
    } else { Write-Host "Ollama not installed; the report feature will be off." -ForegroundColor Yellow }
}

$quality = if ($Light) { "balanced" } else { "best" }
Set-Content -Path "$Root\.env" -Encoding ASCII -Value @("MUTARJIM_LLM=$llm", "MUTARJIM_DEFAULT_QUALITY=$quality")

# ---------------------------------------------------------------- shortcuts
Step "Shortcuts"
$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @([Environment]::GetFolderPath("Desktop"), "$env:APPDATA\Microsoft\Windows\Start Menu\Programs")) {
    $lnk = $shell.CreateShortcut((Join-Path $dir "مترجم.lnk"))
    $lnk.TargetPath = "$env:WINDIR\System32\wscript.exe"
    $lnk.Arguments = "`"$Root\windows\launch.vbs`""
    $lnk.WorkingDirectory = $Root
    $lnk.IconLocation = "$Root\web\icon.ico"
    $lnk.Description = "مترجم"
    $lnk.Save()
}

Stop-Transcript | Out-Null
Add-Type -AssemblyName PresentationFramework
$open = [System.Windows.MessageBox]::Show(
    "تم التثبيت بنجاح.`n`nتلقى أيقونة 'مترجم' على سطح المكتب وفي قائمة ابدأ.`nمن الحين تقدر تفصل الإنترنت، والتطبيق يشتغل بدونه.`n`nتبي تفتحه الحين؟",
    "مترجم", "YesNo", "Information")
if ($open -eq "Yes") { Start-Process "$env:WINDIR\System32\wscript.exe" -ArgumentList "`"$Root\windows\launch.vbs`"" -WorkingDirectory $Root }

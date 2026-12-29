# GPU Taxi Cloud installer for Windows. No administrator rights needed.
param([switch]$NoLaunch, [switch]$NoShortcut)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$italian = (Get-UICulture).Name -like 'it*'
function Get-Text($it, $en) { if ($italian) { $it } else { $en } }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host (Get-Text 'Serve uv, un programma gratuito che scarica Python e i componenti dell''app, senza permessi di amministratore' 'uv is required: a free program that downloads Python and the components of this app, without administrator rights')
    $answer = 'n'
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $answer = Read-Host (Get-Text 'Installo uv adesso con winget? [s/N]' 'Install uv now with winget? [y/N]')
    }
    if ($answer -notmatch '^[yYsS]') {
        Write-Host (Get-Text 'Installa uv da https://docs.astral.sh/uv/ poi riapri questo file' 'Install uv from https://docs.astral.sh/uv/ then run this file again')
        exit 1
    }
    winget install --id astral-sh.uv -e --source winget
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host (Get-Text 'uv non risulta ancora installato: chiudi questa finestra e riapri install-windows. Se succede di nuovo, installalo da https://docs.astral.sh/uv/' 'uv is not available yet: close this window and open install-windows again. If it happens again, install it from https://docs.astral.sh/uv/')
        exit 1
    }
}

Write-Host (Get-Text 'Preparo i componenti: la prima volta ci vuole circa un minuto' 'Preparing the components: the first time takes about a minute')
# --frozen: exactly the versions in uv.lock, each one checked with its SHA-256
uv sync --no-dev --frozen
if ($LASTEXITCODE -ne 0) {
    Write-Host (Get-Text 'Installazione non riuscita: controlla la connessione a Internet, chiudi GPU Taxi Cloud se e aperta e riprova' 'Installation failed: check your internet connection, close GPU Taxi Cloud if it is open and try again')
    exit 1
}

if (-not (Test-Path "$env:SystemRoot\System32\OpenSSH\ssh.exe") -and -not (Get-Command ssh -ErrorAction SilentlyContinue)) {
    Write-Host (Get-Text 'Manca il client OpenSSH: aggiungilo da Impostazioni, Sistema, Funzionalita facoltative' 'OpenSSH Client is missing: add it from Settings, System, Optional features')
}

$pythonw = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$app = Join-Path $PSScriptRoot 'taxi.py'
if (-not $NoShortcut) {
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'GPU Taxi Cloud.lnk'))
    $link.TargetPath = $pythonw
    $link.Arguments = "-X utf8 `"$app`""
    $link.WorkingDirectory = $PSScriptRoot
    $link.IconLocation = Join-Path $PSScriptRoot 'gpu_taxi_cloud\web\icon.ico'
    $link.Save()
    Write-Host (Get-Text 'Icona creata sul desktop' 'Desktop shortcut created')
}
if (-not $NoLaunch) { Start-Process $pythonw -ArgumentList '-X', 'utf8', "`"$app`"" -WorkingDirectory $PSScriptRoot }
Write-Host (Get-Text 'Fatto: da ora apri GPU Taxi Cloud dalla sua icona sul desktop' 'Done: from now on open GPU Taxi Cloud from the desktop icon')

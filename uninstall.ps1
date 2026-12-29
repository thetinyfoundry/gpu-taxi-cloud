# GPU Taxi Cloud uninstaller for Windows. No administrator rights needed.
# It deletes only the files listed here: anything else found in the folder stays.
param([switch]$Yes, [string]$Desktop = [Environment]::GetFolderPath('Desktop'))
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location -LiteralPath $env:SystemRoot
$italian = (Get-UICulture).Name -like 'it*'
$e = [char]0xE8  # this file stays plain ASCII: Windows PowerShell misreads accents
function Get-Text($it, $en) { if ($italian) { $it } else { $en } }
function Read-Yes($it, $en) { $Yes -or ((Read-Host (Get-Text "$it [s/N]" "$en [y/N]")) -match '^[yYsS]') }
function Stop-Here($code) {
    if (-not $Yes) { Write-Host ''; [void](Read-Host (Get-Text 'Premi Invio per chiudere' 'Press Enter to close')) }
    exit $code
}

trap {
    Write-Host $_ -ForegroundColor Red
    Write-Host (Get-Text 'Qualcosa non ha funzionato: riapri questo file per riprovare' 'Something went wrong: open this file again to retry')
    Stop-Here 1
}

$files = @'
taxi.py
pyproject.toml
uv.lock
.gitignore
taxi_config.example.json
taxi_config.json
taxi_config.json.tmp
LICENSE
README.md
README.it.md
START-HERE.txt
install-windows.cmd
install.ps1
install.sh
brand/gpu-taxi-banner.svg
brand/gpu-taxi-icon.svg
brand/gpu-taxi-mark.svg
docs/assets/choose-en.png
docs/assets/choose-it.png
docs/assets/meter-en.png
docs/assets/meter-it.png
docs/unsloth.md
docs/unsloth.it.md
docs/agent.md
docs/agent.it.md
notebook/gpu-taxi-free.ipynb
notebook/gpu-taxi-free.it.ipynb
tests/fake_colab.py
tests/test_first_run.py
tests/test_app.py
gpu_taxi_cloud/__init__.py
gpu_taxi_cloud/config.py
gpu_taxi_cloud/auth.py
gpu_taxi_cloud/project.py
gpu_taxi_cloud/models.py
gpu_taxi_cloud/folders.py
gpu_taxi_cloud/desktop.py
gpu_taxi_cloud/colab.py
gpu_taxi_cloud/server.py
gpu_taxi_cloud/github.py
gpu_taxi_cloud/launcher.py
gpu_taxi_cloud/uninstall.py
gpu_taxi_cloud/presets.json
gpu_taxi_cloud/web/index.html
gpu_taxi_cloud/web/app.css
gpu_taxi_cloud/web/app.js
gpu_taxi_cloud/web/strings.js
gpu_taxi_cloud/web/icon.ico
data/app.log
data/ssh.log
data/runtime.json
data/settings.json
data/history.json
data/rates.json
data/models.json
uninstall-windows.cmd
uninstall.ps1
'@ -split '\r?\n'
$folders = 'gpu_taxi_cloud/__pycache__', 'gpu_taxi_cloud/web', 'gpu_taxi_cloud', 'tests/__pycache__', 'tests', 'docs/assets', 'docs', 'brand', 'notebook', 'data'

Write-Host ''
Write-Host (Get-Text 'Disinstalla GPU Taxi Cloud' 'Uninstall GPU Taxi Cloud')
Write-Host ''
Write-Host (Get-Text "Cartella: $root" "Folder: $root")
Write-Host (Get-Text 'Elimino app, impostazioni, storico delle corse, icona sul desktop, accesso Google e chiave SSH dell''app' 'This deletes the app, its settings, past rides, desktop icon, Google sign-in and the app''s SSH key')
Write-Host (Get-Text 'Restano Unsloth, i tuoi modelli e ogni altro file che hai messo nella cartella' 'Unsloth, your models and any other file you put in the folder stay')
Write-Host ''
if (-not (Read-Yes 'Vuoi continuare?' 'Do you want to continue?')) { exit 0 }

# After an update into a new folder the icon opens the new copy, which still needs icon, sign-in and key
$link = if ($Desktop) { Join-Path $Desktop 'GPU Taxi Cloud.lnk' }
$linkIsMine = $false; $anotherCopy = $false
if ($link -and (Test-Path -LiteralPath $link)) {
    $opens = (New-Object -ComObject WScript.Shell).CreateShortcut($link).WorkingDirectory
    $linkIsMine = $opens.TrimEnd('\') -eq $root.TrimEnd('\')
    $anotherCopy = -not $linkIsMine -and $opens -and (Test-Path -LiteralPath (Join-Path $opens 'taxi.py'))
}

$python = Join-Path $root '.venv\Scripts\python.exe'
function Invoke-App([string[]]$more) {
    if (-not (Test-Path -LiteralPath $python)) { return 1 }
    if ($anotherCopy) { $more += '--another-copy' }
    $ErrorActionPreference = 'Continue'  # a line on stderr is not a reason to stop
    & $python -B -X utf8 (Join-Path $root 'taxi.py') uninstall @more 2>&1 | Out-Null
    $LASTEXITCODE
}
Write-Host (Get-Text 'Controllo che la GPU sia spenta' 'Checking that the GPU is off')
$result = Invoke-App @()
if ($result -eq 30) {
    Write-Host (Get-Text "La GPU $e accesa: spegnila dall'app e riapri questo file. Non ho cancellato nulla" 'The GPU is on: turn it off from the app and open this file again. Nothing was deleted')
    Stop-Here 1
}
$broken = $result -lt 20 -or $result -gt 34
if ($result -in 31, 32 -or ($broken -and (Test-Path -LiteralPath (Join-Path $root 'data\runtime.json')))) {
    if ($result -eq 31) {
        Write-Host (Get-Text "Nel tuo account Colab c'$e una GPU accesa da GPU Taxi Cloud, forse da un altro computer. Se non la stai usando apri l'app e spegnila, altrimenti consuma" 'Your Colab account has a GPU turned on by GPU Taxi Cloud, maybe from another computer. If you are not using it open the app and turn it off, or it keeps billing')
    } else {
        Write-Host (Get-Text 'Non riesco a verificare che la GPU sia spenta. Controlla da https://colab.research.google.com nel menu Runtime, Gestisci sessioni: se resta accesa, consuma' 'I cannot verify that the GPU is off. Check on https://colab.research.google.com in the menu Runtime, Manage sessions: if it stays on, it keeps billing')
    }
    if ($Yes) { exit 1 }  # never decided without a person
    if (-not (Read-Yes 'Disinstallo lo stesso?' 'Uninstall anyway?')) {
        Write-Host (Get-Text 'Non ho cancellato nulla' 'Nothing was deleted')
        Stop-Here 1
    }
    if (-not $broken) { $result = Invoke-App @('--force') }
}
if ($result -eq 33) {
    Write-Host (Get-Text "L'app $e ancora aperta: chiudila dalle impostazioni e riapri questo file. Non ho cancellato nulla" 'The app is still open: close it from the settings and open this file again. Nothing was deleted')
    Stop-Here 1
}
$keptSignIn = $result -eq 21 -or ($broken -and $anotherCopy)
$signInLeft = $result -eq 34 -or ($broken -and -not $anotherCopy -and (Test-Path -LiteralPath (Join-Path $root 'taxi_config.json')))
if ($broken -and -not $anotherCopy) {  # the components are missing or damaged: do here what the app would do
    foreach ($name in 'gpu_taxi_cloud_ed25519', 'gpu_taxi_cloud_ed25519.pub') {
        Remove-Item -LiteralPath (Join-Path $env:USERPROFILE ".ssh\$name") -Force -ErrorAction SilentlyContinue
    }
}

Write-Host (Get-Text 'Elimino i file' 'Deleting the files')
function Remove-Patiently($path, [switch]$All) {  # the app that has just closed can hold its files for a moment
    foreach ($try in 1..20) {
        if (-not (Test-Path -LiteralPath $path)) { return }
        try { Remove-Item -LiteralPath $path -Force -Recurse:$All -ErrorAction Stop; return } catch { Start-Sleep -Milliseconds 300 }
    }
}
function Remove-IfEmpty($path) {
    if ((Test-Path -LiteralPath $path -PathType Container) -and -not (Get-ChildItem -LiteralPath $path -Force | Select-Object -First 1)) { Remove-Patiently $path }
}
if ($linkIsMine) { Remove-Patiently $link }
$venv = Join-Path $root '.venv'
if (Test-Path -LiteralPath (Join-Path $venv 'pyvenv.cfg')) { Remove-Patiently $venv -All }
foreach ($cache in 'gpu_taxi_cloud\__pycache__', 'tests\__pycache__') {
    Get-ChildItem -LiteralPath (Join-Path $root $cache) -Filter '*.pyc' -Force -ErrorAction SilentlyContinue | ForEach-Object { Remove-Patiently $_.FullName }
}
Get-ChildItem -LiteralPath (Join-Path $root 'data') -Filter '*.json.tmp' -Force -ErrorAction SilentlyContinue | ForEach-Object { Remove-Patiently $_.FullName }
foreach ($file in $files) { Remove-Patiently (Join-Path $root $file) }
foreach ($folder in $folders) { Remove-IfEmpty (Join-Path $root $folder) }
Remove-IfEmpty $root
$outer = Split-Path $root  # Extract All makes a folder with the name of the ZIP around this one
if (-not (Test-Path -LiteralPath $root) -and (Split-Path $outer -Leaf) -like 'GPU-Taxi-Cloud*') { Remove-IfEmpty $outer }

Write-Host ''
if (Test-Path -LiteralPath $root) {
    Write-Host (Get-Text "GPU Taxi Cloud $e stato tolto. Nella cartella restano file che non fanno parte dell'app, o che un altro programma sta usando: $root" "GPU Taxi Cloud was removed. The folder still has files that are not part of the app, or that another program is using: $root")
} else {
    Write-Host (Get-Text "Fatto: GPU Taxi Cloud $e stato tolto" 'Done: GPU Taxi Cloud was removed')
}
if ($keptSignIn) {
    Write-Host (Get-Text 'Accesso Google e chiave SSH restano: li usa l''altra copia dell''app' 'Google sign-in and SSH key stay: the other copy of the app uses them')
}
if ($signInLeft) {
    Write-Host (Get-Text "Da fare a mano: apri Gestione credenziali di Windows, Credenziali Windows, e se c'$e rimuovi gpu-taxi-cloud" 'To do by hand: open Windows Credential Manager, Windows Credentials, and remove gpu-taxi-cloud if it is there')
}
Write-Host ''
Write-Host (Get-Text 'Se vuoi togliere anche il resto:' 'If you want to remove the rest too:')
Write-Host (Get-Text '- Unsloth: elimina il collegamento a GPU Taxi Cloud dai fornitori di modelli' '- Unsloth: delete the GPU Taxi Cloud connection from the model providers')
Write-Host (Get-Text '- Google: togli Google Auth Library da https://myaccount.google.com/connections, se non la usi con altri programmi' '- Google: remove Google Auth Library from https://myaccount.google.com/connections, unless other programs use it')
Write-Host (Get-Text '- uv e Python: restano, altri programmi possono usarli' '- uv and Python: they stay, because other programs may use them')
Stop-Here 0

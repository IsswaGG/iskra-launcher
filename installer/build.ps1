# Сборка payload: пересобирает Iskra.exe и складывает его в installer\payload
param(
    [string]$Venv = "$env:LOCALAPPDATA\Iskra\build-venv",
    [string]$Payload = (Join-Path $PSScriptRoot 'payload')
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $Venv 'Scripts\python.exe'

if (-not (Test-Path $python)) {
    throw "Не найден python из venv: $python"
}

Write-Host 'Сборка Iskra.exe…'
Push-Location $project
try {
    & $python -m PyInstaller --noconfirm --clean --noconsole --name Iskra `
        --icon "$project\assets\iskra.ico" `
        --add-data "$project\assets;assets" `
        --distpath "$project\dist" --workpath "$project\build" --specpath "$project\build" `
        "$project\Iskra.pyw" | Out-Null
} finally {
    Pop-Location
}

if (Test-Path $Payload) { Remove-Item $Payload -Recurse -Force }
New-Item -ItemType Directory -Path $Payload -Force | Out-Null
Copy-Item "$project\dist\Iskra\*" $Payload -Recurse -Force
Remove-Item (Join-Path $Payload 'config.json') -Force -ErrorAction SilentlyContinue

$exe = Join-Path $Payload 'Iskra.exe'
if (-not (Test-Path $exe)) { throw 'Сборка не дала Iskra.exe' }
$size = [math]::Round((Get-ChildItem $Payload -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "Готово: $Payload ($size МБ)"

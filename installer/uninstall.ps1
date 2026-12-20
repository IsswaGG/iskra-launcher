param(
    [switch]$Silent,
    [switch]$RemoveData
)

$ErrorActionPreference = 'Stop'
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host 'Искра — удаление' -ForegroundColor Cyan

Get-Process Iskra -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 400

$desktop = [Environment]::GetFolderPath('Desktop')
$group = Join-Path ([Environment]::GetFolderPath('Programs')) 'Искра'
$games = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Games'
foreach ($path in @((Join-Path $desktop 'Искра.lnk'),
                    (Join-Path $group 'Искра.lnk'),
                    (Join-Path $games 'Искра.lnk'),
                    (Join-Path $desktop 'Искра Minecraft.lnk'))) {
    if (Test-Path $path) { Remove-Item $path -Force }
}
if (Test-Path $group) { Remove-Item $group -Recurse -Force -ErrorAction SilentlyContinue }

$regKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Iskra'
if (Test-Path $regKey) { Remove-Item $regKey -Recurse -Force }

# снимаем DPI-флаг, который лаунчер ставил Java 8 в своей папке
$layers = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers'
$dataDir = Join-Path $env:LOCALAPPDATA 'Iskra'
if (Test-Path $layers) {
    $props = Get-ItemProperty $layers
    foreach ($name in $props.PSObject.Properties.Name) {
        if ($name -like 'PS*') { continue }
        $value = [string]$props.$name
        if (($name -like "*$dataDir*") -and ($value -match 'HIGHDPIAWARE')) {
            $tokens = ($value -split '\s+' | Where-Object { $_ -and $_ -ne 'HIGHDPIAWARE' })
            if ($tokens.Count -le 1) {
                Remove-ItemProperty -Path $layers -Name $name -ErrorAction SilentlyContinue
            } else {
                Set-ItemProperty -Path $layers -Name $name -Value ($tokens -join ' ')
            }
            Write-Host "DPI-флаг снят: $name"
        }
    }
}

if ($RemoveData -and (Test-Path $dataDir)) {
    Remove-Item $dataDir -Recurse -Force -ErrorAction SilentlyContinue
}

Start-Sleep -Milliseconds 300
if (Test-Path $Dir) {
    Remove-Item $Dir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host 'Искра удалена.' -ForegroundColor Green
if (-not $Silent) {
    Write-Host "Папка данных (аккаунты, сборки, миры) сохранена: $dataDir"
    Read-Host 'Нажми Enter, чтобы закрыть'
}

param(
    [string]$Dir = (Join-Path $env:LOCALAPPDATA 'Programs\Iskra'),
    [switch]$NoLaunch,
    [string]$Restore = '',
    [switch]$AcceptDocs
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

# --- откуда берём файлы: payload\ рядом или готовая сборка рядом ----------------
$src = $null
if (Test-Path (Join-Path $here 'payload\Iskra.exe')) {
    $src = Join-Path $here 'payload'
} elseif (Test-Path (Join-Path $here 'Iskra.exe')) {
    $src = $here
}
if (-not $src) {
    Write-Host 'Рядом с установщиком нет Iskra.exe (и нет папки payload).' -ForegroundColor Red
    Write-Host 'Распакуй архив целиком и запусти «Установить Искру.cmd» из него.'
    exit 1
}

$fullSrc = [IO.Path]::GetFullPath($src).TrimEnd('\')
$fullDir = [IO.Path]::GetFullPath($Dir).TrimEnd('\')
if ($fullSrc -eq $fullDir) {
    Write-Host 'Нельзя ставить лаунчер в ту же папку, где лежит установщик.' -ForegroundColor Red
    Write-Host 'Запусти установщик из другой папки (например, прямо из распакованного архива).'
    exit 1
}

# --- документы перед установкой ------------------------------------------------
$docsScript = Join-Path $here 'docs-dialog.ps1'
if (-not $Restore -and (Test-Path $docsScript)) {
    if ($AcceptDocs) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $docsScript -AutoAccept
    } else {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $docsScript
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Установка отменена: документы не приняты.' -ForegroundColor Yellow
        exit 1
    }
}

Write-Host 'Искра — установка' -ForegroundColor Cyan
Write-Host "  откуда: $src"
Write-Host "  куда:   $Dir"

Get-Process Iskra -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 600

# сохраняем настройки, если лаунчер уже стоял
$savedConfig = $null
$configPath = Join-Path $Dir 'config.json'
if (Test-Path $configPath) {
    $savedConfig = Get-Content $configPath -Raw -Encoding utf8
}

if (Test-Path $Dir) { Remove-Item $Dir -Recurse -Force }
New-Item -ItemType Directory -Path $Dir -Force | Out-Null

foreach ($item in Get-ChildItem $src) {
    if ($item.Name -in @('install.ps1', 'uninstall.ps1', 'Прочти меня.txt', 'Установить Искру.cmd', 'Восстановить из копии.cmd')) { continue }
    Copy-Item $item.FullName (Join-Path $Dir $item.Name) -Recurse -Force
}

if ($savedConfig -and -not (Test-Path $configPath)) {
    # без BOM: иначе лаунчер не прочитает настройки и потеряет аккаунты
    [System.IO.File]::WriteAllText($configPath, $savedConfig, (New-Object System.Text.UTF8Encoding($false)))
}

$uninstaller = Join-Path $here 'uninstall.ps1'
if (Test-Path $uninstaller) { Copy-Item $uninstaller (Join-Path $Dir 'uninstall.ps1') -Force }

$exe = Join-Path $Dir 'Iskra.exe'
if (-not (Test-Path $exe)) {
    Write-Host 'После копирования не найден Iskra.exe — установка прервана.' -ForegroundColor Red
    exit 1
}

# --- ярлыки --------------------------------------------------------------------
$shell = New-Object -ComObject WScript.Shell
$desktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Искра.lnk'
$group = Join-Path ([Environment]::GetFolderPath('Programs')) 'Искра'
New-Item -ItemType Directory -Path $group -Force | Out-Null
$startLnk = Join-Path $group 'Искра.lnk'
$games = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\Games'
New-Item -ItemType Directory -Path $games -Force | Out-Null
$gamesLnk = Join-Path $games 'Искра.lnk'

$month = (Get-Date).Month
$season = if ($month -ge 3 -and $month -le 5) { 'spring' } elseif ($month -ge 6 -and $month -le 8) { 'summer' } elseif ($month -ge 9 -and $month -le 11) { 'autumn' } else { 'winter' }
$seasonIco = Join-Path $Dir "_internal\assets\seasons\$season-v6.ico"
if (-not (Test-Path $seasonIco)) { $seasonIco = $exe }

foreach ($lnk in @($desktopLnk, $startLnk, $gamesLnk)) {
    $shortcut = $shell.CreateShortcut($lnk)
    $shortcut.TargetPath = $exe
    $shortcut.WorkingDirectory = $Dir
    $shortcut.IconLocation = "$seasonIco,0"
    $shortcut.Description = 'Искра — лаунчер Minecraft'
    $shortcut.Save()
}
Write-Host 'Ярлыки: рабочий стол, «Пуск» и «Игры»' -ForegroundColor Green

# --- запись в «Установленные приложения» ---------------------------------------
$regKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Iskra'
New-Item -Path $regKey -Force | Out-Null
$sizeKb = [math]::Round((Get-ChildItem $Dir -Recurse -File | Measure-Object Length -Sum).Sum / 1KB)
Set-ItemProperty $regKey 'DisplayName' 'Искра — лаунчер Minecraft'
Set-ItemProperty $regKey 'DisplayVersion' '1.0.0'
Set-ItemProperty $regKey 'Publisher' 'Iskra'
Set-ItemProperty $regKey 'InstallLocation' $Dir
Set-ItemProperty $regKey 'DisplayIcon' $exe
Set-ItemProperty $regKey 'EstimatedSize' $sizeKb -Type DWord
Set-ItemProperty $regKey 'NoModify' 1 -Type DWord
Set-ItemProperty $regKey 'NoRepair' 1 -Type DWord
Set-ItemProperty $regKey 'UninstallString' "powershell -NoProfile -ExecutionPolicy Bypass -File `"$Dir\uninstall.ps1`""
Set-ItemProperty $regKey 'QuietUninstallString' "powershell -NoProfile -ExecutionPolicy Bypass -File `"$Dir\uninstall.ps1`" -Silent"

# --- восстановление из резервной копии ----------------------------------------
if ($Restore) {
    $archive = [IO.Path]::GetFullPath($Restore)
    if (-not (Test-Path $archive)) {
        Write-Host "Файл копии не найден: $archive" -ForegroundColor Red
        exit 1
    }
    Write-Host "Восстанавливаю из $archive" -ForegroundColor Cyan
    $tmp = Join-Path $env:TEMP ('iskra-restore-' + [guid]::NewGuid().ToString('N'))
    try {
        Expand-Archive -LiteralPath $archive -DestinationPath $tmp -Force
        $dataRoot = Join-Path $env:LOCALAPPDATA 'Iskra\data'
        New-Item -ItemType Directory -Path $dataRoot -Force | Out-Null
        $srcData = Join-Path $tmp 'data'
        if (Test-Path $srcData) {
            Copy-Item (Join-Path $srcData '*') $dataRoot -Recurse -Force
            Write-Host '  данные (сборки, миры, версии) восстановлены' -ForegroundColor Green
        }
        $srcConfig = Join-Path $tmp 'config.json'
        if (Test-Path $srcConfig) {
            $profileConfig = Join-Path $env:LOCALAPPDATA 'Iskra\config.json'
            New-Item -ItemType Directory -Path (Split-Path $profileConfig) -Force | Out-Null
            Copy-Item $srcConfig $profileConfig -Force
            Copy-Item $srcConfig $configPath -Force
            # блокировку из копии не переносим, иначе лаунчер не запустится
            try {
                $cfg = Get-Content $profileConfig -Raw -Encoding utf8 | ConvertFrom-Json
                if ($cfg.blocked) { $cfg.blocked.enabled = $false }
                $json = $cfg | ConvertTo-Json -Depth 20
                [System.IO.File]::WriteAllText($profileConfig, $json, (New-Object System.Text.UTF8Encoding($false)))
                if (Test-Path $configPath) {
                    [System.IO.File]::WriteAllText($configPath, $json, (New-Object System.Text.UTF8Encoding($false)))
                }
            } catch { }
            Write-Host '  аккаунты и настройки восстановлены' -ForegroundColor Green
        }
        $srcProgram = Join-Path $tmp 'program'
        if (Test-Path $srcProgram) {
            Copy-Item (Join-Path $srcProgram '*') $Dir -Recurse -Force
            Write-Host '  файлы лаунчера из копии обновлены' -ForegroundColor Green
        }
    } finally {
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Write-Host 'Установка завершена.' -ForegroundColor Green
if (-not $NoLaunch) {
    Start-Process -FilePath $exe -WorkingDirectory $Dir
}

param(
    [switch]$Silent,
    [switch]$AutoAccept
)

# Экран документов перед установкой: EULA, соглашение, конфиденциальность.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$EULA = 'https://www.minecraft.net/eula'
$TERMS = 'https://t.me/iskra_launcher/13'
$PRIVACY = 'https://t.me/iskra_launcher/12'
$CHANNEL = 'https://t.me/iskra_launcher'
$DOCS_VERSION = '1'

if ($Silent) { exit 0 }
$auto = $AutoAccept.IsPresent

if ($auto) {
    # молчаливое принятие (для тихой установки и тестов)
    $cfgDir0 = Join-Path $env:LOCALAPPDATA 'Iskra'
    New-Item -ItemType Directory -Path $cfgDir0 -Force | Out-Null
    $cfgPath0 = Join-Path $cfgDir0 'config.json'
    $cfg0 = $null
    if (Test-Path $cfgPath0) {
        try { $cfg0 = Get-Content $cfgPath0 -Raw -Encoding utf8 | ConvertFrom-Json } catch { $cfg0 = $null }
    }
    if (-not $cfg0) { $cfg0 = [pscustomobject]@{} }
    $docs0 = [pscustomobject]@{
        accepted = $true
        version = $DOCS_VERSION
        accepted_at = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
        eula = $EULA
        terms = $TERMS
        privacy = $PRIVACY
        channel = $CHANNEL
    }
    if ($cfg0.PSObject.Properties.Name -contains 'accepted_docs') {
        $cfg0.accepted_docs = $docs0
    } else {
        $cfg0 | Add-Member -NotePropertyName accepted_docs -NotePropertyValue $docs0
    }
    $json0 = $cfg0 | ConvertTo-Json -Depth 20
    [System.IO.File]::WriteAllText($cfgPath0, $json0, (New-Object System.Text.UTF8Encoding($false)))
    exit 0
}

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Искра — установка'
$form.Size = New-Object System.Drawing.Size(560, 430)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.BackColor = [System.Drawing.Color]::FromArgb(14, 16, 22)
$form.ForeColor = [System.Drawing.Color]::FromArgb(230, 232, 239)
$form.Font = New-Object System.Drawing.Font('Segoe UI', 10)

$title = New-Object System.Windows.Forms.Label
$title.Text = 'Перед установкой'
$title.Font = New-Object System.Drawing.Font('Segoe UI', 16, [System.Drawing.FontStyle]::Bold)
$title.AutoSize = $true
$title.Location = New-Object System.Drawing.Point(22, 18)
$form.Controls.Add($title)

$subtitle = New-Object System.Windows.Forms.Label
$subtitle.Text = 'Прочитай документы и подтверди согласие.'
$subtitle.AutoSize = $true
$subtitle.ForeColor = [System.Drawing.Color]::FromArgb(150, 155, 170)
$subtitle.Location = New-Object System.Drawing.Point(24, 56)
$form.Controls.Add($subtitle)

function New-DocLink($text, $url, $y) {
    $link = New-Object System.Windows.Forms.LinkLabel
    $link.Text = $text
    $link.AutoSize = $true
    $link.LinkColor = [System.Drawing.Color]::FromArgb(255, 122, 69)
    $link.ActiveLinkColor = [System.Drawing.Color]::FromArgb(255, 145, 102)
    $link.LinkBehavior = 'HoverUnderline'
    $link.Location = New-Object System.Drawing.Point(26, $y)
    $link.Add_LinkClicked({ param($s, $e) Start-Process $url })
    $form.Controls.Add($link)
}

New-DocLink 'Лицензионное соглашение Minecraft (EULA)' $EULA 100
New-DocLink 'Пользовательское соглашение лаунчера' $TERMS 132
New-DocLink 'Политика конфиденциальности' $PRIVACY 164

$note = New-Object System.Windows.Forms.Label
$note.Text = 'Лаунчер бесплатный и распространяется «как есть».' + [Environment]::NewLine +
             'Аккаунты, сборки и миры хранятся только на вашем ПК.' + [Environment]::NewLine +
             'При первом запуске отправляются: ID установки, имя ПК и время согласия.'
$note.AutoSize = $true
$note.ForeColor = [System.Drawing.Color]::FromArgb(150, 155, 170)
$note.Location = New-Object System.Drawing.Point(26, 205)
$form.Controls.Add($note)

$check = New-Object System.Windows.Forms.CheckBox
$check.Text = 'Я принимаю условия и политику конфиденциальности'
$check.AutoSize = $true
$check.ForeColor = [System.Drawing.Color]::FromArgb(230, 232, 239)
$check.Location = New-Object System.Drawing.Point(26, 285)
$form.Controls.Add($check)

$install = New-Object System.Windows.Forms.Button
$install.Text = 'Установить'
$install.Size = New-Object System.Drawing.Size(150, 40)
$install.Location = New-Object System.Drawing.Point(378, 335)
$install.Enabled = $false
$install.BackColor = [System.Drawing.Color]::FromArgb(255, 122, 69)
$install.ForeColor = [System.Drawing.Color]::FromArgb(27, 15, 8)
$install.FlatStyle = 'Flat'
$check.Add_CheckedChanged({ $install.Enabled = $check.Checked })

$cancel = New-Object System.Windows.Forms.Button
$cancel.Text = 'Отмена'
$cancel.Size = New-Object System.Drawing.Size(110, 40)
$cancel.Location = New-Object System.Drawing.Point(250, 335)
$cancel.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
$form.Controls.Add($cancel)

$install.Add_Click({ $form.DialogResult = [System.Windows.Forms.DialogResult]::OK; $form.Close() })
$form.Controls.Add($install)
$form.AcceptButton = $install
$form.CancelButton = $cancel

$result = $form.ShowDialog()
if ($result -ne [System.Windows.Forms.DialogResult]::OK) { exit 1 }

# сохраняем отметку в профиль лаунчера
$cfgDir = Join-Path $env:LOCALAPPDATA 'Iskra'
New-Item -ItemType Directory -Path $cfgDir -Force | Out-Null
$cfgPath = Join-Path $cfgDir 'config.json'
$cfg = $null
if (Test-Path $cfgPath) {
    try { $cfg = Get-Content $cfgPath -Raw -Encoding utf8 | ConvertFrom-Json } catch { $cfg = $null }
}
if (-not $cfg) { $cfg = [pscustomobject]@{} }
$stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
$docs = [pscustomobject]@{
    accepted = $true
    version = $DOCS_VERSION
    accepted_at = $stamp
    eula = $EULA
    terms = $TERMS
    privacy = $PRIVACY
    channel = $CHANNEL
}
if ($cfg.PSObject.Properties.Name -contains 'accepted_docs') {
    $cfg.accepted_docs = $docs
} else {
    $cfg | Add-Member -NotePropertyName accepted_docs -NotePropertyValue $docs
}
$json = $cfg | ConvertTo-Json -Depth 20
[System.IO.File]::WriteAllText($cfgPath, $json, (New-Object System.Text.UTF8Encoding($false)))
exit 0

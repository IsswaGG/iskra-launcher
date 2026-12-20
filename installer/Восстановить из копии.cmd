@echo off
chcp 65001 >nul
setlocal
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "Add-Type -AssemblyName System.Windows.Forms; " ^
  "$d = New-Object System.Windows.Forms.OpenFileDialog; " ^
  "$d.Title = 'Выбери резервную копию Искры'; " ^
  "$d.Filter = 'Архив Искры (*.zip)|*.zip|Все файлы (*.*)|*.*'; " ^
  "if ($d.ShowDialog() -eq 'OK') { & '%~dp0install.ps1' -Restore $d.FileName }"
if errorlevel 1 pause

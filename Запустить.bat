@echo off
setlocal
set APP=%LOCALAPPDATA%\Iskra\app\Iskra.exe
if exist "%APP%" (
    start "" "%APP%"
    exit /b 0
)
start "" pythonw "%~dp0Iskra.pyw"

@echo off
chcp 65001 >nul
set "DIR=%USERPROFILE%\Desktop"
if not exist "%DIR%" set "DIR=%USERPROFILE%"
echo Делаю полную копию лаунчера на рабочем столе...
echo Это может занять несколько минут (несколько ГБ).
"%LOCALAPPDATA%\Programs\Iskra\Iskra.exe" --backup "%DIR%"
echo.
echo Готово. Архив лежит в: %DIR%
pause

@echo off
setlocal
cd /d "%~dp0"
set "APP=%~dp0"
if "%APP:~-1%"=="\" set "APP=%APP:~0,-1%"
echo.
echo   This removes Figure Studio's private Python, its libraries, its settings/cache
echo   in "%LOCALAPPDATA%\Figure Studio", and the Desktop / Start-menu shortcuts.
echo   Your saved .figstudio figure files and exported plots are not touched.
echo.
choice /c YN /m "  Remove Figure Studio"
if errorlevel 2 exit /b 0
powershell -NoProfile -ExecutionPolicy Bypass -Command "foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $d 'Figure Studio.lnk') }"
if exist "%APP%\runtime" rmdir /s /q "%APP%\runtime"
if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Figure Studio" rmdir /s /q "%LOCALAPPDATA%\Figure Studio"
if exist "%APP%\runtime" goto :in_use
if defined LOCALAPPDATA if exist "%LOCALAPPDATA%\Figure Studio" goto :in_use
goto :removed
:in_use
echo.
echo   Some files are still in use: close Figure Studio and run this again.
pause
exit /b 1
:removed
echo.
echo   Removed. You can now delete this folder as well.
echo.
pause

@echo off
rem Starts Figure Studio with a console window, so error messages stay visible.
rem Normally you use the Desktop / Start-menu shortcut instead.
setlocal
cd /d "%~dp0"
set "APP=%~dp0"
if "%APP:~-1%"=="\" set "APP=%APP:~0,-1%"
if exist "%APP%\runtime\venv\Scripts\python.exe" goto :run
echo Figure Studio is not installed yet: double-click "Install Figure Studio" first.
pause
exit /b 1
:run
"%APP%\runtime\venv\Scripts\python.exe" "%APP%\windows\start.pyw" %*
if errorlevel 1 pause

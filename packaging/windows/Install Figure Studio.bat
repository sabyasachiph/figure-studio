@echo off
setlocal EnableExtensions
title Figure Studio setup
cd /d "%~dp0"
set "APP=%~dp0"
if "%APP:~-1%"=="\" set "APP=%APP:~0,-1%"
set "RT=%APP%\runtime"
set "UV=%RT%\bin\uv.exe"
set "PY=%RT%\venv\Scripts\python.exe"
set "PYW=%RT%\venv\Scripts\pythonw.exe"
set "UV_VERSION=0.13.12"
set "UV_PYTHON_INSTALL_DIR=%RT%\python"
set "UV_CACHE_DIR=%RT%\cache"
set "UV_NO_CONFIG=1"

echo.
echo   Figure Studio setup
echo   -------------------
echo   This downloads a private copy of Python 3.13 and the libraries the app needs,
echo   about 500 MB, into the "runtime" folder next to this file. Nothing is installed
echo   anywhere else and no administrator rights are needed. Internet is only needed now.
echo   Running this again repairs or updates the installation.
echo.

if exist "%APP%\figstudio\__init__.py" goto :step1
echo   The app files are not next to this script.
echo   Extract the whole zip first: right-click the zip, choose "Extract All...",
echo   then double-click "Install Figure Studio" inside the extracted folder.
goto :fail

:step1
echo "%APP%" | find /i "OneDrive" >nul && echo   Note: this folder is inside OneDrive. Better: move it to C:\Users\%USERNAME%\Figure Studio first.
if exist "%UV%" "%UV%" --version >nul 2>&1 && goto :have_uv
echo [1/5] Downloading the installer tool uv %UV_VERSION% ...
if not exist "%RT%\bin" mkdir "%RT%\bin"
if errorlevel 1 goto :fail
curl.exe -L --fail -o "%RT%\uv.zip" "https://github.com/astral-sh/uv/releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip"
if errorlevel 1 goto :fail
tar.exe -xf "%RT%\uv.zip" -C "%RT%\bin"
if errorlevel 1 goto :fail
del "%RT%\uv.zip"
"%UV%" --version >nul 2>&1 || goto :fail
goto :step2
:have_uv
echo [1/5] Installer tool uv: already there.

:step2
if exist "%PY%" "%PY%" -c "import sys" >nul 2>&1 && goto :have_python
echo [2/5] Downloading Python 3.13 ...
"%UV%" venv "%RT%\venv" --clear --python 3.13 --python-preference only-managed
if errorlevel 1 goto :fail
goto :step3
:have_python
echo [2/5] Python: already there.

:step3
echo [3/5] Downloading and installing the libraries, this takes a few minutes ...
"%UV%" pip install --python "%PY%" -r "%APP%\requirements-windows.txt"
if errorlevel 1 goto :fail

echo [4/5] Checking that the app starts ...
"%PY%" "%APP%\windows\start.pyw" --selftest
if errorlevel 1 goto :fail

echo [5/5] Making shortcuts on the Desktop and in the Start menu ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $bad=0; $q=[string][char]34; $sh=New-Object -ComObject WScript.Shell; foreach ($d in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) { try { $l=$sh.CreateShortcut((Join-Path $d 'Figure Studio.lnk')); $l.TargetPath=$env:PYW; $l.Arguments=$q + (Join-Path $env:APP 'windows\start.pyw') + $q; $l.WorkingDirectory=$env:APP; $l.IconLocation=(Join-Path $env:APP 'figstudio\resources\icon.ico') + ',0'; $l.Description='Figure Studio: compose multi-panel scientific figures'; $l.Save() } catch { $bad=1 } }; exit $bad"
if errorlevel 1 echo   Could not make the shortcuts. Use "Start Figure Studio" in this folder instead.

echo.
echo   Done. Start Figure Studio from the Desktop shortcut or the Start menu.
echo.
choice /c YN /m "  Start Figure Studio now"
if errorlevel 2 exit /b 0
start "" "%PYW%" "%APP%\windows\start.pyw"
exit /b 0

:fail
echo.
echo   Setup did not finish. Check the internet connection and run "Install Figure Studio"
echo   again; it continues where it stopped. If it keeps failing, send a screenshot of
echo   this window to the person who gave you Figure Studio.
echo.
pause
exit /b 1

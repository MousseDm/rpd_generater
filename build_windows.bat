@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo RPD Audio Generator - Windows Builder
echo ==========================================
echo.

where py >nul 2>nul
if %errorlevel%==0 (
    set "SYSTEM_PY=py -3"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "SYSTEM_PY=python"
    ) else (
        echo Python was not found.
        echo Please install Python 3.10+ from https://www.python.org/downloads/
        echo During installation, check "Add python.exe to PATH".
        echo.
        pause
        exit /b 1
    )
)

echo Using system Python only to create .venv_build:
%SYSTEM_PY% --version
echo.

if not exist ".venv_build\Scripts\python.exe" (
    echo Creating isolated build environment: .venv_build
    %SYSTEM_PY% -m venv .venv_build
    if errorlevel 1 goto failed
)

set "PY=.venv_build\Scripts\python.exe"

echo.
echo Using isolated environment:
"%PY%" --version
echo.

echo Installing build dependencies into .venv_build only...
"%PY%" -m pip install --upgrade pip
if errorlevel 1 goto failed

"%PY%" -m pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo Building single-file EXE...
set "BUILD_WORK=.pyinstaller_work_%RANDOM%"
set "APP_NAME=RPD_Audio_Generator"
if exist "dist\RPD_Audio_Generator.exe" (
    set "APP_NAME=RPD_Audio_Generator_new_%RANDOM%"
    echo Existing dist\RPD_Audio_Generator.exe found. Building %APP_NAME%.exe instead.
)
"%PY%" -m PyInstaller --noconfirm --onefile --windowed --name "%APP_NAME%" --workpath "%BUILD_WORK%" --specpath "%BUILD_WORK%" --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all imageio_ffmpeg app.py
if errorlevel 1 goto failed

echo.
echo Done.
echo Send this file to Windows users:
echo dist\%APP_NAME%.exe
echo.
pause
exit /b 0

:failed
echo.
echo Build failed. Dependencies were installed only inside .venv_build.
echo Please copy the error above and send it to the developer.
echo.
pause
exit /b 1

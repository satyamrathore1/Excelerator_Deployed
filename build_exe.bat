@echo off
REM ===========================================================
REM  Excelerator - one-click build script (run this on Windows)
REM
REM  Produces: dist\Excelerator\  <- zip this folder and share it
REM  Your teammates just unzip and double-click Excelerator.exe.
REM  They do NOT need Python, Streamlit, or anything else installed.
REM ===========================================================

echo.
echo ============================================
echo   Building Excelerator...
echo ============================================
echo.

REM --- check Python is available on THIS machine (build machine only) ---
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python was not found on this machine.
    echo You only need it here, to BUILD the exe - not on your teammates' machines.
    echo Install Python 3.10+ from https://www.python.org/downloads/
    echo and make sure "Add Python to PATH" is ticked during install.
    pause
    exit /b 1
)

echo [1/3] Installing build dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements-desktop.txt
if errorlevel 1 (
    echo ERROR: dependency install failed. See the messages above.
    pause
    exit /b 1
)

echo.
echo [2/3] Cleaning previous build...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo.
echo [3/3] Packaging with PyInstaller (this takes a few minutes)...
python -m PyInstaller Excelerator.spec --noconfirm
if errorlevel 1 (
    echo ERROR: PyInstaller build failed. See the messages above.
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Build complete.
echo.
echo   Your app is here:  dist\Excelerator\
echo   Launch it with:    dist\Excelerator\Excelerator.exe
echo.
echo   BEFORE sharing with your team: double-click Excelerator.exe yourself
echo   and confirm (1) it opens in its own window, and (2) after you close
echo   that window, Excelerator.exe is gone from Task Manager - not still
echo   running in the background. See README.md if it isn't.
echo.
echo   To share: zip the whole "Excelerator" folder from dist\
echo   and send it. Teammates unzip and double-click the exe.
echo ============================================
echo.
pause

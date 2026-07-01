@echo off
chcp 65001 >nul
title 爽爽贵阳 · 实时文旅助手

echo.
echo  ========================================
echo    Shuangshuang Guiyang Launcher
echo    Real-time Travel Assistant
echo  ========================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python not found!
    pause
    exit /b 1
)

:: Set working directory
cd /d "%~dp0"

:: Activate conda environment if exists
if exist "E:\Anaconda3\python.exe" (
    set PYTHON=E:\Anaconda3\python.exe
) else (
    set PYTHON=python
)

echo  [1/2] Starting backend API on port 8000...
start "Guiyang-API" /min %PYTHON% -m uvicorn api.main:app --host 0.0.0.0 --port 8000

:: Wait for backend
echo  [*] Waiting for backend to be ready...
:wait
%PYTHON% -c "import requests; requests.get('http://localhost:8000/health', timeout=2)" >nul 2>&1
if errorlevel 1 (
    timeout /t 2 /nobreak >nul
    goto wait
)
echo  [OK] Backend ready!

:: Open standalone frontend
echo  [2/2] Opening frontend in browser...
start "" "%~dp0frontend\standalone.html"

echo.
echo  ========================================
echo    All systems go!
echo.
echo    Backend:  http://localhost:8000
echo    API Docs: http://localhost:8000/docs
echo    Frontend: standalone.html (opened)
echo.
echo    Close this window to stop services.
echo  ========================================
echo.

:: Keep window open, kill backend on exit
echo Press any key to stop all services...
pause >nul
taskkill /FI "WINDOWTITLE eq Guiyang-API*" /T /F >nul 2>&1
echo Services stopped.

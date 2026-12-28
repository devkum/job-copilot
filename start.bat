@echo off
rem Double-click this file to start Job Copilot. The first start also installs what the app needs.
title Job Copilot
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Setting up for the first time. This takes a few minutes.
    python -m venv .venv
    if errorlevel 1 goto failed
)

rem Install again only when requirements.txt has changed since the last time.
fc /b requirements.txt .venv\installed.txt >nul 2>&1
if errorlevel 1 (
    echo Installing what the app needs...
    .venv\Scripts\python -m pip install -q -r requirements.txt
    if errorlevel 1 goto failed
    copy /y requirements.txt .venv\installed.txt >nul
)

if not exist .env (
    copy .env.example .env >nul
    echo Put your Claude API key in the file that opens now, save it and close it.
    notepad .env
)

.venv\Scripts\python app.py
if errorlevel 1 goto failed
exit /b

:failed
echo.
echo Something went wrong. The lines above say what.
pause

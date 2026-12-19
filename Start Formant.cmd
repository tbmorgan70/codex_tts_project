@echo off
setlocal
title Formant - Voice Studio
cd /d "%~dp0" || exit /b 1
if not exist ".venv-qwen\Scripts\python.exe" (
    echo Run setup_qwen.ps1 first. See INSTALL.md for instructions.
    pause
    exit /b 1
)
echo Formant runs on this PC. Press Ctrl+C in the server window to stop it.
".venv-qwen\Scripts\python.exe" -u formant.py --open
if errorlevel 1 pause

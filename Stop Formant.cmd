@echo off
setlocal
cd /d "%~dp0" || exit /b 1
".venv-qwen\Scripts\python.exe" formant.py --stop
if errorlevel 1 pause

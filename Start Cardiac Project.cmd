@echo off
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" -B "%~dp0launch_windows.py"
if errorlevel 1 pause

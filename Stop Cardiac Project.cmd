@echo off
"%~dp0.venv\Scripts\python.exe" -B "%~dp0stop_windows.py"
if errorlevel 1 pause

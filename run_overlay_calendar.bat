@echo off
REM Starts the transparent desktop calendar
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe overlay_calendar.py

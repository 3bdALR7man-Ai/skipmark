@echo off
rem Starts the local SkipMark engine (127.0.0.1:8765). Extra options are passed through, for example:
rem   start-engine.cmd --map "/media=H:/series"
set PYTHONPATH=
set PYTHONHOME=
set PYTHONIOENCODING=utf-8
if not exist "%~dp0venv\Scripts\python.exe" (
  echo Run setup.cmd first.
  exit /b 1
)
cd /d "%~dp0engine"
"%~dp0venv\Scripts\python.exe" -u server.py %*

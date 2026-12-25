@echo off
rem First-time setup: private Python environment + text-detection model (97 MB download).
setlocal
set PYTHONPATH=
set PYTHONHOME=
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
  py -3 -m venv venv 2>nul || python -m venv venv || goto :nopython
)
venv\Scripts\python.exe -m ensurepip --upgrade >nul 2>nul
venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || goto :failed
venv\Scripts\python.exe engine\get_model.py || goto :failed
echo.
echo Ready. Run start-engine.cmd
exit /b 0
:nopython
echo Python 3.12 or newer is required: https://www.python.org/downloads/
exit /b 1
:failed
echo Setup failed, see the message above.
exit /b 1

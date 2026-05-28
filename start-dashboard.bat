@echo off
cd /d "%~dp0"
call build.bat
if errorlevel 1 pause & exit /b 1
if not exist .venv\Scripts\activate.bat (
  echo Creating virtual environment...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -r requirements.txt -q
echo.
echo Open in browser: http://127.0.0.1:5000/
echo.
python server.py
pause

@echo off
cd /d "%~dp0"
if not exist run.py (echo PROBLEM: put start.bat in the folder that has run.py & goto end)
if not exist .env (echo PROBLEM: the .env file is not in this folder & goto end)
set PY=python
where py >nul 2>nul && set PY=py
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
if not exist .venv\Scripts\python.exe (echo PROBLEM: Python was not found. Install it from python.org & goto end)
echo Installing, please wait...
.venv\Scripts\python -m pip install -q -r requirements.txt || goto failed
echo Preparing the database...
.venv\Scripts\python -m backend.init_db || goto failed
echo.
echo Open http://127.0.0.1:5000 in your browser. Keep this window open.
echo.
.venv\Scripts\python run.py
goto end
:failed
echo.
echo PROBLEM: something failed. Send a photo of the lines above, hiding passwords and keys.
:end
pause

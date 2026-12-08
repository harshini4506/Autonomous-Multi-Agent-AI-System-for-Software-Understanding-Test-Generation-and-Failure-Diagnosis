@echo off
echo ========================================================
echo  Starting AUTONOMA Platform (Backend + Frontend)
echo ========================================================

cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PYTHON=.venv\Scripts\python.exe"
) else (
    set "PYTHON=venv\Scripts\python.exe"
)

echo [1/2] Starting Backend Server on http://127.0.0.1:8000 ...
start "AUTONOMA Backend (FastAPI)" cmd /k "%PYTHON% backend\run_backend.py"

timeout /t 2 /nobreak >nul

echo [2/2] Starting Frontend Dashboard on http://127.0.0.1:5173 ...
start "AUTONOMA Frontend (Vite)" cmd /k "cd frontend && npm run dev -- --host 127.0.0.1 --port 5173"

timeout /t 3 /nobreak >nul

echo Opening Browser...
start "" "http://127.0.0.1:5173"

echo.
echo Both servers started!
echo Frontend: http://127.0.0.1:5173
echo Backend API Docs: http://127.0.0.1:8000/docs
echo ========================================================
pause

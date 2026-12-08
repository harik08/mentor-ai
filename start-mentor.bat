@echo off
rem Starts Mentor AI on this laptop: backend (port 8000) and app (port 5173).
rem Close the two windows that open to stop it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo The Python environment is missing. Run: python -m venv .venv ^&^& .venv\Scripts\python -m pip install -r requirements.txt
  pause
  exit /b 1
)
start "Mentor AI backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1"
rem Serve the built, bundled app: the dev server sends hundreds of separate files and is very slow on the phone.
rem (For editing the app with live reload, run: npm --prefix frontend run dev)
start "Mentor AI app" cmd /k "npm --prefix frontend run build && npm --prefix frontend run preview -- --host 0.0.0.0 --port 5173 --strictPort"
timeout /t 8 /nobreak >nul
start "" http://127.0.0.1:5173
echo On your phone (same Wi-Fi), open one of these:
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do for /f "tokens=*" %%b in ("%%a") do echo    http://%%b:5173

@echo off
setlocal
cd /d "%~dp0\.."

echo Starting JARVIS (dev mode)...
echo Electron will launch the Python backend automatically on 127.0.0.1:8765.

if not exist "backend\.venv\Scripts\python.exe" (
    echo [ERROR] backend\.venv not found. Run:
    echo   cd backend ^&^& py -3.12 -m venv .venv ^&^& .\.venv\Scripts\pip install -r requirements.txt
    exit /b 1
)

if not exist "node_modules" (
    echo [ERROR] node_modules not found. Run: npm install
    exit /b 1
)

npm run dev

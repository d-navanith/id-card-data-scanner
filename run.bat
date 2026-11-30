@echo off
REM Production Startup Script for Sri Lanka ID Card Scanner

set PORT=%PORT%
if "%PORT%"=="" set PORT=8000

set HOST=%HOST%
if "%HOST%"=="" set HOST=0.0.0.0

if exist ".venv\Scripts\python.exe" (
    echo Using virtual environment at .venv...
    ".venv\Scripts\python.exe" -m uvicorn main:app --host %HOST% --port %PORT%
) else (
    echo Using system Python...
    python -m uvicorn main:app --host %HOST% --port %PORT%
)

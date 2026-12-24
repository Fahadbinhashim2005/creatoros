@echo off
setlocal
cd /d "%~dp0apps\api"
set "DATABASE_URL="
set "PRIVATE_BASE_URL=http://localhost:8090"
"..\..\.venv\Scripts\python.exe" launch.py %*
if errorlevel 1 pause

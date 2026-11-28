@echo off
cd /d "%~dp0"
if exist "dist\Beatly\Beatly.exe" (
 start "" "dist\Beatly\Beatly.exe"
 exit /b
)
if exist ".venv\Scripts\python.exe" (
 ".venv\Scripts\python.exe" beatly.py
) else (
 echo Extrae el ZIP portatil y abre Beatly.exe. Consulta README.md para desarrollo.
 pause
)

@echo off
cd /d "%~dp0Project" || exit /b 1
".venv\Scripts\python.exe" manage.py runserver
pause

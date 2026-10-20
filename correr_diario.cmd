@echo off
rem Lo ejecuta la tarea programada "Arriendos MDE" cada mañana.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
"C:\Users\seru1\AppData\Local\Python\pythoncore-3.14-64\python.exe" -I arriendos.py --abrir > data\tarea.log 2>&1

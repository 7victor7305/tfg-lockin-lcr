@echo off
rem Abre la aplicacion desde el codigo fuente (mientras no haya .exe).
rem Busca un Python con PySide6: primero el entorno de desarrollo de este PC y, si no, el .venv de
rem "Lock IN" (el del PC del laboratorio). pythonw.exe no deja ventana de consola.
setlocal
set "PYW=%LOCALAPPDATA%\venvs\tfg_app\Scripts\pythonw.exe"
if not exist "%PYW%" set "PYW=%~dp0..\Lock IN\.venv\Scripts\pythonw.exe"
if not exist "%PYW%" (
    echo No se encuentra ningun Python con las librerias de la app.
    echo Se ha buscado en %LOCALAPPDATA%\venvs\tfg_app y en "..\Lock IN\.venv".
    pause
    exit /b 1
)
set "PYTHONPATH=%~dp0src"
start "" /D "%~dp0" "%PYW%" -m tfg_app

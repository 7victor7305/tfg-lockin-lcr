@echo off
rem Construye el .exe y el instalador en este PC, en un entorno virtual limpio solo para esto.
rem Necesita Python 3.11 de python.org (py -3.11) e Inno Setup 6 (winget install JRSoftware.InnoSetup).
rem Resultado en %LOCALAPPDATA%\tfg_build: dist\TFG_Lockin_LCR\ (el programa) e Instalar_TFG_Lockin_LCR_<version>.exe
setlocal
set "VENV=%LOCALAPPDATA%\venvs\tfg_build"
if not exist "%VENV%\Scripts\python.exe" (
    echo Creando el entorno de construccion en %VENV% ...
    py -3.11 -m venv "%VENV%" || goto :error
)
"%VENV%\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r "%~dp0..\requirements-build.txt" || goto :error
"%VENV%\Scripts\python.exe" "%~dp0construir.py" %* || goto :error
echo.
echo Hecho. Los ficheros estan en %LOCALAPPDATA%\tfg_build
pause
exit /b 0

:error
echo.
echo Ha fallado la construccion: mira los mensajes de arriba.
pause
exit /b 1

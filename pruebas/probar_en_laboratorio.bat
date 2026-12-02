@echo off
rem Pruebas de la Fase 1 en el PC del laboratorio.
rem Usa el Python del .venv de "Lock IN" (el mismo que "Abrir medidas Lock-in.bat");
rem si no existe, el Python del sistema. No instala nada.
chcp 65001 >nul
setlocal
set "PY=%~dp0..\..\Lock IN\.venv\Scripts\python.exe"
if not exist "%PY%" (
    where py >nul 2>nul && (set "PY=py -3") || set "PY=python"
)
cd /d "%~dp0"

:menu
echo.
echo ================= PRUEBAS DE LOS DRIVERS (FASE 1) =================
echo  Python: %PY%
echo.
echo  1. Diagnostico: drivers instalados e instrumentos visibles
echo  2. SR830: conectar y leer (no cambia nada)            GPIB0::8::INSTR
echo  3. SR830: medir un punto a 1 kHz, 0.1 V rms           GPIB0::8::INSTR
echo  4. 7600 Plus: conectar y pedir *IDN? (no cambia nada) GPIB0::4::INSTR
echo  5. 7600 Plus: medir Z-theta 5 veces a 1 kHz, 1 V       GPIB0::4::INSTR
echo  6. Simuladores (sin instrumentos)
echo  7. Orden a mano (para otra direccion, COM, opciones...)
echo  0. Salir
echo.
set "OP="
set /p "OP=Elige una opcion: "
if "%OP%"=="1" %PY% diagnostico.py
if "%OP%"=="2" %PY% consola_sr830.py
if "%OP%"=="3" %PY% consola_sr830.py --punto -f 1000 --amplitud 0.1
if "%OP%"=="4" %PY% consola_lcr.py
if "%OP%"=="5" %PY% consola_lcr.py --medir -f 1000 --nivel 1 --repetir 5
if "%OP%"=="6" (
    %PY% consola_sr830.py --sim --punto
    %PY% consola_lcr.py --sim --medir --repetir 3
)
if "%OP%"=="7" (
    echo Ejemplos:  consola_sr830.py --recurso COM3 --punto -f 500 --rs 1e4
    echo            consola_lcr.py --recurso GPIB0::5::INSTR --medir --precision Lenta
    echo            consola_sr830.py --help
    set /p "ORDEN=python "
    call %PY% %%ORDEN%%
)
if "%OP%"=="0" goto :eof
goto menu

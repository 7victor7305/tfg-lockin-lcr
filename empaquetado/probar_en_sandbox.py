# -*- coding: utf-8 -*-
"""
Prueba del instalador en Windows Sandbox (un Windows limpio y desechable, sin Python ni drivers).

    python empaquetado/probar_en_sandbox.py [--salida %LOCALAPPDATA%\\tfg_build]

Genera <salida>\\sandbox\\prueba.wsb y probar.cmd y abre el Sandbox. Dentro, sin intervención:
instala en silencio, comprueba los accesos directos, ejecuta la autoprueba, desinstala y comprueba que
no queda nada. El informe aparece en <salida>\\sandbox\\resultado\\informe.txt; este script lo espera
y lo muestra. El Sandbox se puede cerrar al terminar.

Requisitos: Windows 10/11 Pro, «Espacio aislado de Windows» activado (Características de Windows) y
la virtualización activada en la BIOS.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time

CMD = r'''@echo off
rem Se ejecuta DENTRO de Windows Sandbox al iniciar sesión.
set "E=C:\Users\WDAGUtilityAccount\Desktop\entrada"
set "R=C:\Users\WDAGUtilityAccount\Desktop\resultado"
set "INF=%R%\informe.txt"
set "APP=%LOCALAPPDATA%\Programs\TFG_Lockin_LCR"
echo Prueba en Windows Sandbox - %DATE% %TIME% > "%INF%"
ver >> "%INF%"
echo. >> "%INF%"
echo [1] Instalacion silenciosa (usuario actual, sin administrador) >> "%INF%"
"%E%\{instalador}" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /TASKS="escritorio" /LOG="%R%\instalacion.log"
echo     codigo %ERRORLEVEL% >> "%INF%"
if exist "%APP%\TFG_Lockin_LCR.exe" (echo     [OK] programa en %APP% >> "%INF%") else (echo     [FALLO] no esta %APP%\TFG_Lockin_LCR.exe >> "%INF%")
if exist "%USERPROFILE%\Desktop\TFG Lock-in y LCR.lnk" (echo     [OK] acceso en el escritorio >> "%INF%") else (echo     [FALLO] sin acceso en el escritorio >> "%INF%")
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\TFG Lock-in y LCR\TFG Lock-in y LCR.lnk" (echo     [OK] acceso en el menu Inicio >> "%INF%") else (echo     [FALLO] sin acceso en el menu Inicio >> "%INF%")
if exist "%APP%\unins000.exe" (echo     [OK] desinstalador >> "%INF%") else (echo     [FALLO] sin desinstalador >> "%INF%")
echo. >> "%INF%"
echo [2] Autoprueba del programa instalado (sin Python, sin NI-VISA, sin NI-488.2) >> "%INF%"
start "" /wait "%APP%\TFG_Lockin_LCR.exe" --autoprueba "%R%\autoprueba.txt"
echo     codigo %ERRORLEVEL% (0 = todo correcto) >> "%INF%"
type "%R%\autoprueba.txt" >> "%INF%"
echo. >> "%INF%"
echo [3] Desinstalacion >> "%INF%"
"%APP%\unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
timeout /t 5 /nobreak > nul
if exist "%APP%\TFG_Lockin_LCR.exe" (echo     [FALLO] el programa sigue instalado >> "%INF%") else (echo     [OK] programa borrado >> "%INF%")
if exist "%USERPROFILE%\Desktop\TFG Lock-in y LCR.lnk" (echo     [FALLO] queda el acceso del escritorio >> "%INF%") else (echo     [OK] accesos borrados >> "%INF%")
echo. >> "%INF%"
echo FIN >> "%INF%"
'''

WSB = '''<Configuration>
  <VGpu>Disable</VGpu>
  <Networking>Disable</Networking>
  <MappedFolders>
    <MappedFolder>
      <HostFolder>{entrada}</HostFolder>
      <ReadOnly>true</ReadOnly>
    </MappedFolder>
    <MappedFolder>
      <HostFolder>{resultado}</HostFolder>
      <ReadOnly>false</ReadOnly>
    </MappedFolder>
  </MappedFolders>
  <LogonCommand>
    <Command>cmd.exe /c C:\\Users\\WDAGUtilityAccount\\Desktop\\entrada\\probar.cmd</Command>
  </LogonCommand>
</Configuration>
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', default=os.path.join(os.environ.get('LOCALAPPDATA', '.'), 'tfg_build'))
    ap.add_argument('--esperar', type=int, default=600, help='segundos que se espera el informe')
    args = ap.parse_args()
    sandbox = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsSandbox.exe')
    if not os.path.exists(sandbox):
        sys.exit('Windows Sandbox no está activado. Actívalo (como administrador) con:\n'
                 '  Enable-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM -All\n'
                 'y reinicia el ordenador.')
    instaladores = sorted(glob.glob(os.path.join(args.salida, 'Instalar_TFG_Lockin_LCR_*.exe')), key=os.path.getmtime)
    if not instaladores:
        sys.exit(f'No hay ningún instalador en {args.salida}: ejecuta antes empaquetado/construir.bat')
    instalador = instaladores[-1]
    base = os.path.join(args.salida, 'sandbox')
    entrada, resultado = os.path.join(base, 'entrada'), os.path.join(base, 'resultado')
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(entrada)
    os.makedirs(resultado)
    shutil.copy2(instalador, entrada)
    with open(os.path.join(entrada, 'probar.cmd'), 'w', encoding='ascii', newline='\r\n') as fh:
        fh.write(CMD.replace('{instalador}', os.path.basename(instalador)))
    wsb = os.path.join(base, 'prueba.wsb')
    with open(wsb, 'w', encoding='utf-8') as fh:
        fh.write(WSB.format(entrada=entrada, resultado=resultado))
    print(f'Instalador: {instalador}\nAbriendo Windows Sandbox ({wsb})...', flush=True)
    os.startfile(wsb)
    informe = os.path.join(resultado, 'informe.txt')
    fin = time.time() + args.esperar
    while time.time() < fin:
        if os.path.exists(informe):
            with open(informe, encoding='cp1252', errors='replace') as fh:
                texto = fh.read()
            if 'FIN' in texto:
                print(texto)
                return 0 if '[FALLO]' not in texto and 'RESULTADO: todo correcto' in texto else 1
        time.sleep(3)
    sys.exit(f'No ha llegado el informe en {args.esperar} s (mira la ventana del Sandbox).')


if __name__ == '__main__':
    sys.exit(main())

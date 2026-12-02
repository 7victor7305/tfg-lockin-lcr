# -*- coding: utf-8 -*-
"""
Construye el .exe (PyInstaller --onedir), lo prueba (--autoprueba) y crea el instalador (Inno Setup).

    python empaquetado/construir.py [--salida CARPETA] [--sin-instalador]

Debe ejecutarse con el Python del entorno limpio de construcción (requirements-build.txt): lo hacen
empaquetado/construir.bat en este PC y .github/workflows/construir.yml en GitHub.
Por defecto la salida va a %LOCALAPPDATA%\\tfg_build (fuera del pendrive: es mucho más rápido).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
NOMBRE = 'TFG_Lockin_LCR'


def version():
    with open(os.path.join(RAIZ, 'src', 'tfg_app', '__init__.py'), encoding='utf-8') as fh:
        return re.search(r"__version__\s*=\s*'([^']+)'", fh.read()).group(1)


def buscar_iscc():
    candidatos = [os.environ.get('ISCC', ''), shutil.which('ISCC') or '', shutil.which('iscc') or '']
    for base in (os.environ.get('ProgramFiles(x86)', ''), os.environ.get('ProgramFiles', ''),
                 os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs')):
        candidatos.append(os.path.join(base, 'Inno Setup 6', 'ISCC.exe'))
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


def tamano(carpeta):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(carpeta) for f in fs)


def paso(texto):
    print(f'\n=== {texto}', flush=True)


def main():
    try:                                           # la consola de Windows no siempre es UTF-8 (Ω, µ...)
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', default=os.path.join(os.environ.get('LOCALAPPDATA', RAIZ), 'tfg_build'))
    ap.add_argument('--sin-instalador', action='store_true')
    args = ap.parse_args()
    v = version()
    salida = os.path.abspath(args.salida)
    dist, work = os.path.join(salida, 'dist'), os.path.join(salida, 'build')
    print(f'TFG Lock-in y LCR {v} · Python {sys.version.split()[0]} · salida: {salida}')

    paso('PyInstaller (--onedir)')
    t0 = time.time()
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', dist,
                    '--workpath', work, os.path.join(AQUI, 'tfg_app.spec')], check=True)
    carpeta = os.path.join(dist, NOMBRE)
    exe = os.path.join(carpeta, NOMBRE + '.exe')
    print(f'{exe}  ({tamano(carpeta) / 1e6:.0f} MB, {time.time() - t0:.0f} s)')

    paso('Autoprueba del .exe')
    informe = os.path.join(salida, 'autoprueba.txt')
    if os.path.exists(informe):
        os.remove(informe)
    r = subprocess.run([exe, '--autoprueba', informe], timeout=300)
    with open(informe, encoding='utf-8') as fh:
        print(fh.read())
    if r.returncode != 0:
        sys.exit(f'La autoprueba del .exe ha fallado (código {r.returncode}).')

    if args.sin_instalador:
        return
    paso('Instalador (Inno Setup)')
    iscc = buscar_iscc()
    if not iscc:
        sys.exit('No se encuentra Inno Setup 6 (ISCC.exe). Instálalo con:  winget install JRSoftware.InnoSetup')
    subprocess.run([iscc, f'/DVersion={v}', f'/DOrigen={carpeta}', f'/DSalida={salida}',
                    os.path.join(AQUI, 'instalador.iss')], check=True)
    instalador = os.path.join(salida, f'Instalar_{NOMBRE}_{v}.exe')
    print(f'\n{instalador}  ({os.path.getsize(instalador) / 1e6:.0f} MB)')


if __name__ == '__main__':
    main()

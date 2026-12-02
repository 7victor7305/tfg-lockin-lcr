# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller --onedir para la app del TFG.

    pyinstaller --noconfirm --clean empaquetado/tfg_app.spec

Resultado: dist/TFG_Lockin_LCR/TFG_Lockin_LCR.exe (con sus DLL y librerías al lado). Lo usa
empaquetado/construir.bat (en este PC) y .github/workflows/construir.yml (en GitHub).
"""
import os
import re
import sys

from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

RAIZ = os.path.abspath(os.path.join(SPECPATH, '..'))
SRC = os.path.join(RAIZ, 'src')
sys.path.insert(0, SRC)

# versión de la app (de src/tfg_app/__init__.py)
with open(os.path.join(SRC, 'tfg_app', '__init__.py'), encoding='utf-8') as fh:
    VERSION = re.search(r"__version__\s*=\s*'([^']+)'", fh.read()).group(1)
numeros = tuple(int(x) for x in re.findall(r'\d+', VERSION)[:3]) + (0,) * 3
numeros = numeros[:4]

NOMBRE = 'TFG_Lockin_LCR'

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numeros, prodvers=numeros),
    kids=[
        StringFileInfo([StringTable('0C0A04B0', [
            StringStruct('CompanyName', 'Universidad de Alicante - TFG de Física'),
            StringStruct('FileDescription', 'TFG Lock-in y LCR: medidas con el SR830 y el IET 7600 Plus'),
            StringStruct('FileVersion', VERSION),
            StringStruct('InternalName', NOMBRE),
            StringStruct('OriginalFilename', NOMBRE + '.exe'),
            StringStruct('ProductName', 'TFG Lock-in y LCR'),
            StringStruct('ProductVersion', VERSION),
        ])]),
        VarFileInfo([VarStruct('Translation', [0x0C0A, 1200])]),
    ],
)

ocultos = (
    # pyvisa carga los backends por nombre ('@py' -> pyvisa_py) y pyvisa-py sus sesiones igual
    ['pyvisa_py'] + collect_submodules('pyvisa_py')
    + ['serial', 'serial.tools.list_ports', 'serial.tools.list_ports_windows']
    # matplotlib embebido en Qt y exportación a PDF/SVG
    + ['matplotlib.backends.backend_qtagg', 'matplotlib.backends.backend_pdf', 'matplotlib.backends.backend_svg']
)

a = Analysis(
    [os.path.join(SPECPATH, 'lanzador.py')],
    pathex=[SRC],
    binaries=[],
    datas=[(os.path.join(SRC, 'tfg_app', 'recursos'), os.path.join('tfg_app', 'recursos'))],
    hiddenimports=ocultos,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        'tkinter', '_tkinter', 'pandas', 'IPython', 'jupyter', 'notebook', 'pytest', 'PyQt5', 'PyQt6',
        'PySide2', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.Qt3DCore',
        'PySide6.QtQuick', 'PySide6.QtQml', 'PySide6.QtMultimedia', 'PySide6.QtPdf',
    ],
    noarchive=False,
)

# Fuera lo que la app no usa: el OpenGL por software (los widgets y matplotlib/Agg no lo necesitan)
# y las traducciones de Qt que no son al español (los botones de los diálogos salen en español).
a.binaries = [b for b in a.binaries if os.path.basename(b[0]).lower() != 'opengl32sw.dll']
a.datas = [d for d in a.datas
           if not (os.sep + 'translations' + os.sep in os.path.normpath(d[0]) and
                   not re.search(r'_es\.qm$', d[0]))]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NOMBRE,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                       # UPX dispara falsos positivos de los antivirus
    console=False,                   # sin ventana de consola (los errores van a registro.log)
    icon=os.path.join(SPECPATH, 'icono.ico'),
    version=version_info,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=NOMBRE,
)

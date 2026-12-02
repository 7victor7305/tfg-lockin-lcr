# -*- coding: utf-8 -*-
"""
DIAGNÓSTICO del PC: qué drivers hay instalados y qué instrumentos se ven.

No envía nada a los instrumentos salvo la búsqueda GPIB (SendIFC + FindLstn de NI-488.2).

    python pruebas\\diagnostico.py
"""
import os
import platform
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
try:
    sys.stdout.reconfigure(errors='replace')     # la consola de Windows no siempre tiene 'Ω' o 'θ'
except AttributeError:
    pass

from tfg_app.instrumentos import visa  # noqa: E402


def main():
    print('=' * 70)
    print(f'Python {platform.python_version()} ({platform.architecture()[0]}) en {platform.platform()}')
    try:
        import pyvisa
        print(f'pyvisa {pyvisa.__version__}')
    except ImportError:
        print('pyvisa NO está instalado')
    print('=' * 70)

    print('\nBackends:')
    estado = visa.estado_backends()
    for nombre, (ok, detalle) in estado.items():
        print(f'  [{"OK" if ok else "--"}] {nombre:10s} {detalle}')
    ayuda = visa.texto_ayuda(estado)
    if ayuda:
        print('\nAVISO:\n' + ayuda)

    print('\nRecursos visibles (incluida la búsqueda en el bus GPIB):')
    recursos = visa.listar_recursos(sondear_gpib=True)
    for r in recursos:
        print(f'  {r}')
    if not recursos:
        print('  (ninguno)')

    print('\nPuertos serie:')
    puertos = visa.puertos_serie()
    for r, desc in puertos:
        print(f'  {r:16s} {desc}')
    if not puertos:
        print('  (ninguno)')
    print('\nSR830 por defecto: GPIB0::8::INSTR    7600 Plus por defecto: GPIB0::4::INSTR')
    return 0


if __name__ == '__main__':
    sys.exit(main())

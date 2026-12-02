# -*- coding: utf-8 -*-
"""
PRUEBA POR CONSOLA del medidor LCR IET 7600 Plus con el driver nuevo.

Sin opciones solo pide *IDN? (no cambia nada en el instrumento).
Con --medir configura y mide igual que lcr7600.py / interfaz_lcr.py:
    CONF:PPAR, CONF:SPAR, CONF:ACTY, CONF:ACV, CONF:FREQ, CONF:MAC, CONF:RANG, CONF:AVER,
    CONF:TDEL, CONF:DISP M, CONF:FRES SCI  ->  MEAS:, espera estimada, FETC?

    python pruebas\\consola_lcr.py                                   (GPIB0::4::INSTR, solo *IDN?)
    python pruebas\\consola_lcr.py --recurso COM3 --baudios 9600
    python pruebas\\consola_lcr.py --medir -f 1000 --nivel 1 --repetir 5
    python pruebas\\consola_lcr.py --sim --medir                     (sin instrumento)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
try:
    sys.stdout.reconfigure(errors='replace')
except AttributeError:
    pass

from tfg_app.instrumentos import lcr7600 as lcr  # noqa: E402
from tfg_app.instrumentos.base import ErrorInstrumento  # noqa: E402


def main():
    p = argparse.ArgumentParser(description='Prueba del 7600 Plus por consola')
    p.add_argument('--recurso', default=lcr.RECURSO_POR_DEFECTO, help='GPIB0::4::INSTR, COM3...')
    p.add_argument('--baudios', type=int, default=9600, help='solo RS-232')
    p.add_argument('--sim', action='store_true', help='usar el simulador (sin instrumento)')
    p.add_argument('--componente', default='RC serie', choices=lcr.ModeloDUT.TIPOS, help='solo simulador')
    p.add_argument('--medir', action='store_true', help='configurar y medir (cambia la configuración)')
    p.add_argument('-f', '--frecuencia', type=float, default=1000.0)
    p.add_argument('--nivel', type=float, default=1.0, help='V rms (o A rms con --corriente)')
    p.add_argument('--corriente', action='store_true', help='señal AC en corriente')
    p.add_argument('--primario', default='Z', choices=list(lcr.PARAMETROS))
    p.add_argument('--secundario', default='P', choices=['N'] + list(lcr.PARAMETROS))
    p.add_argument('--precision', default='Media', choices=list(lcr.PRECISIONES))
    p.add_argument('--rango', default='AUTO')
    p.add_argument('--promedios', type=int, default=1)
    p.add_argument('--retardo', type=float, default=0.0, help='ms')
    p.add_argument('--repetir', type=int, default=1, help='número de medidas')
    a = p.parse_args()

    try:
        if a.sim:
            aparato = lcr.LCR7600Simulado(lcr.ModeloDUT(a.componente), log=print)
        else:
            print(f'Conectando con {a.recurso}...')
            aparato = lcr.LCR7600Real(a.recurso, baudios=a.baudios, log=print)
        with aparato:
            print(f'Conectado: {aparato.idn}   (backend: {aparato.backend})')
            if a.medir:
                aparato.configurar(primario=a.primario, secundario=a.secundario,
                                   tipo_ac='I' if a.corriente else 'V', nivel=a.nivel,
                                   frecuencia=a.frecuencia, precision=a.precision, rango=a.rango,
                                   promedios=a.promedios, retardo_ms=a.retardo)
                print(f'Configurado: {lcr.nombre(aparato.primario)}'
                      + (f'-{lcr.nombre(aparato.secundario)}' if aparato.secundario in lcr.PARAMETROS else '')
                      + f', f = {aparato.frecuencia:g} Hz, nivel {aparato.nivel:g} {aparato.tipo_ac} rms, '
                      f'precisión {aparato.precision}; espera por medida ≈ {aparato.tiempo_estimado() + 0.1:.2f} s')
                for n in range(a.repetir):
                    m = aparato.medir()
                    linea = (f'  [{n + 1}] {lcr.nombre(m["p_codigo"])} = {m["primario"]:.6e} '
                             f'{lcr.unidad(m["p_codigo"])}')
                    if m['s_codigo'] in lcr.PARAMETROS:
                        linea += f'   {lcr.nombre(m["s_codigo"])} = {m["secundario"]:.6e} {lcr.unidad(m["s_codigo"])}'
                    print(linea + f'      (FETC?: {m["texto"]!r})')
        print('\nOK: conexión cerrada.')
        return 0
    except ErrorInstrumento as e:
        print(f'\nERROR: {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())

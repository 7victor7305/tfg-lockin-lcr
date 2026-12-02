# -*- coding: utf-8 -*-
"""
PRUEBA POR CONSOLA del Lock-in SR830 con el driver nuevo.

Sin opciones solo LEE: conecta (OUTX 1 + *IDN?), pide SENS?, SNAP? 1,2 y LIAS?, y devuelve el
control al panel (LOCL 0). No cambia la configuración del instrumento.

Con --punto mide un punto con los mismos comandos que medir_lockin.py:
    FMOD 1, ISRC 0, IGND 1, OFSL, SYNC 1, SLVL  ->  FREQ, ICPL, OFLT, SENS 26
    espera de ESPERA_TAU · τ  ->  N lecturas SNAP? 1,2 con LIAS?, separadas 1 τ
(sin el ajuste automático de escala, que llegará con la pestaña de medida).

    python pruebas\\consola_sr830.py                          (GPIB0::8::INSTR, solo lectura)
    python pruebas\\consola_sr830.py --recurso COM3
    python pruebas\\consola_sr830.py --punto -f 1000 --amplitud 0.1 --rs 1e4
    python pruebas\\consola_sr830.py --sim --punto             (sin instrumento)
"""
import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
try:
    sys.stdout.reconfigure(errors='replace')
except AttributeError:
    pass

from tfg_app.instrumentos import sr830  # noqa: E402
from tfg_app.instrumentos.base import ErrorInstrumento  # noqa: E402


def leer_estado(li):
    i = li.sensibilidad()
    x, y = li.xy()
    ovl = li.sobrecarga()
    print(f'  SENS? = {i}  (fondo de escala {sr830.SENSIBILIDADES[i]:g} V)')
    print(f'  SNAP? 1,2 -> X = {x:.6e} V   Y = {y:.6e} V   R = {math.hypot(x, y):.6e} V   '
          f'θ = {math.degrees(math.atan2(y, x)):.3f}°')
    print(f'  LIAS? -> sobrecarga: {"SÍ" if ovl else "no"}')


def medir_punto(li, a):
    tau_i = sr830.indice_tau(a.frecuencia, a.tau, a.ciclos)
    tau = sr830.CONSTANTES[tau_i]
    espera = sr830.ESPERA_TAU[a.pendiente] * tau
    print(f'\nPunto a f = {a.frecuencia:g} Hz, Vref = {a.amplitud:g} V rms, pendiente {a.pendiente} dB/oct, '
          f'τ = {tau:g} s (OFLT {tau_i}), espera {espera:.2f} s, {a.lecturas} lecturas')
    li.preparar(a.amplitud, a.pendiente)
    li.frecuencia(a.frecuencia)
    li.acople(a.frecuencia < sr830.F_ACOPLE_DC)
    li.constante(tau_i)
    li.sensibilidad(26)
    time.sleep(0.01 if li.simulado else espera)
    li.sobrecarga()                                  # borra el enclavado
    xs, ys, ovl = [], [], False
    for _ in range(a.lecturas):
        x, y = li.xy()
        xs.append(x)
        ys.append(y)
        ovl |= li.sobrecarga()
        time.sleep(0.01 if li.simulado else tau)
    V = complex(sum(xs) / len(xs), sum(ys) / len(ys))
    Z = complex(sr830.Z_desde_V(V, a.frecuencia, a.amplitud, a.rs, a.cp, a.rsrc))
    print(f'  V = {V.real:.6e} {V.imag:+.6e}j V   |V| = {abs(V):.6e} V' + ('   SOBRECARGA' if ovl else ''))
    print(f'  Z (Rs = {a.rs:g} Ω, Cp = {a.cp:g} pF, Rsrc = {a.rsrc:g} Ω): '
          f"Z' = {Z.real:.6g} Ω   Z'' = {Z.imag:.6g} Ω   |Z| = {abs(Z):.6g} Ω   "
          f'θ = {math.degrees(math.atan2(Z.imag, Z.real)):.3f}°')


def main():
    p = argparse.ArgumentParser(description='Prueba del SR830 por consola')
    p.add_argument('--recurso', default=sr830.RECURSO_POR_DEFECTO, help='GPIB0::8::INSTR, COM3...')
    p.add_argument('--sim', action='store_true', help='usar el simulador (sin instrumento)')
    p.add_argument('--circuito', default='RC serie', choices=sr830.CIRCUITOS, help='solo simulador')
    p.add_argument('--R', type=float, default=1e3, help='solo simulador (Ω)')
    p.add_argument('--C', type=float, default=100e-9, help='solo simulador (F)')
    p.add_argument('--punto', action='store_true', help='medir un punto (cambia la configuración)')
    p.add_argument('-f', '--frecuencia', type=float, default=1000.0)
    p.add_argument('--amplitud', type=float, default=0.1, help='Sine Out, V rms')
    p.add_argument('--pendiente', type=int, default=24, choices=(6, 12, 18, 24))
    p.add_argument('--tau', type=float, default=0.0, help='s; 0 = automática')
    p.add_argument('--ciclos', type=float, default=10.0)
    p.add_argument('--lecturas', type=int, default=3)
    p.add_argument('--rs', type=float, default=10e6, help='Rs a masa (Ω)')
    p.add_argument('--cp', type=float, default=25.0, help='Cp en paralelo con Rs (pF)')
    p.add_argument('--rsrc', type=float, default=50.0)
    a = p.parse_args()

    try:
        if a.sim:
            li = sr830.SR830Simulado(a.circuito, R=a.R, C=a.C, Rs=a.rs, Cp_pF=a.cp, Rsrc=a.rsrc)
        else:
            print(f'Conectando con {a.recurso}...')
            li = sr830.SR830(a.recurso)
        with li:
            print(f'Conectado: {li.idn}   (backend: {li.backend})')
            leer_estado(li)
            if a.punto:
                medir_punto(li, a)
        print('\nOK: conexión cerrada (LOCL 0).')
        return 0
    except ErrorInstrumento as e:
        print(f'\nERROR: {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())

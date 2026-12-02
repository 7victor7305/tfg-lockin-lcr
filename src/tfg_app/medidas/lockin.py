# -*- coding: utf-8 -*-
"""
Barrido en frecuencia con el Lock-in SR830 (sin interfaz gráfica).

Copia de medir() de Lock IN\\medir_lockin.py, con los mismos comandos, esperas y orden:

    OUTX, *IDN?                      (lo que el original hace al abrir el instrumento)
    FMOD 1, ISRC 0, IGND 1, OFSL, SYNC 1, SLVL          preparar
    SENS 26 (autorango) o la sensibilidad fija
    en cada frecuencia:
        FREQ, ICPL, OFLT (si cambia), espera ESPERA_TAU·τ, autorango, LIAS? (borra),
        promedios × (SNAP? 1,2, LIAS?, espera τ), SENS?
    LOCL 0                           (lo que el original hace al cerrar)

Diferencias, ninguna física:
- La conexión sigue abierta entre barridos (la tiene la pestaña Conexión); por eso se envían
  OUTX/*IDN? al empezar y LOCL 0 al acabar, como si se abriera y cerrara.
- Pausa: solo entre dos puntos, sin enviar nada.
- Cada punto se entrega a al_punto() nada más medirlo (ahí se escribe el CSV).
"""
import math
import time

import numpy as np

from ..instrumentos.sr830 import (CONSTANTES, ESPERA_TAU, F_ACOPLE_DC, F_MAX_HZ, F_MIN_HZ, SENSIBILIDADES,
                                  V_MAX, V_MIN, Z_desde_V, indice_sensibilidad, indice_tau)

# columnas del CSV (las de guardar() en medir_lockin.py)
COLUMNAS = ['f (Hz)', 'X (V)', 'Y (V)', 'R (V)', 'theta (deg)', "Z' (Ω)", "Z'' (Ω)", '|Z| (Ω)',
            'fase Z (deg)', 'sobrecarga', 'sensibilidad (V)', 'constante de tiempo (s)']


class Configuracion:
    """Parámetros de un barrido (los de Configuracion en medir_lockin.py, sin recurso ni carpeta)."""

    def __init__(self, f_inicio=10.0, f_fin=100e3, puntos=40, logaritmico=True, amplitud=1.0,
                 Rs=10e6, Cp_pF=25.0, Rsrc=50.0, correccion_fase=0.0, tau=0.0, ciclos_tau=10.0,
                 pendiente=24, promedios=3, acople_dc_bajo=F_ACOPLE_DC, autorango=True, sensibilidad=1.0):
        self.f_inicio, self.f_fin, self.puntos, self.logaritmico = f_inicio, f_fin, int(puntos), logaritmico
        self.amplitud, self.Rs, self.Cp_pF, self.Rsrc = amplitud, Rs, Cp_pF, Rsrc
        self.correccion_fase, self.tau, self.ciclos_tau = correccion_fase, tau, ciclos_tau
        self.pendiente, self.promedios, self.acople_dc_bajo = int(pendiente), int(promedios), acople_dc_bajo
        self.autorango, self.sensibilidad = autorango, sensibilidad


def frecuencias(cfg):
    if cfg.logaritmico:
        return np.logspace(np.log10(cfg.f_inicio), np.log10(cfg.f_fin), int(cfg.puntos))
    return np.linspace(cfg.f_inicio, cfg.f_fin, int(cfg.puntos))


def validar(cfg):
    """Mismas comprobaciones que validar() del original. Lanza ValueError con todos los motivos."""
    errores = []
    for nom, f in (('f inicio', cfg.f_inicio), ('f fin', cfg.f_fin)):
        if not (F_MIN_HZ <= f <= F_MAX_HZ):
            errores.append(f'{nom} = {f:g} Hz fuera del rango del SR830 ({F_MIN_HZ:g} Hz – {F_MAX_HZ:g} Hz).')
    if cfg.puntos < 2:
        errores.append('Hacen falta al menos 2 puntos.')
    if not (V_MIN <= cfg.amplitud <= V_MAX):
        errores.append(f'Amplitud {cfg.amplitud:g} V fuera de {V_MIN:g} – {V_MAX:g} V rms.')
    if cfg.Rs <= 0:
        errores.append('Rs debe ser positiva.')
    if errores:
        raise ValueError('\n'.join(errores))


def autorango(li, esperar):
    """_autorango del original: R entre el 25 % y el 85 % del fondo de escala."""
    # LIAS? es enclavado y cada cambio de escala produce un transitorio que lo activa: hay que
    # borrarlo, dejar asentar y solo entonces mirar si hay sobrecarga de verdad.
    subio = False
    for _ in range(30):
        li.sobrecarga()
        esperar(3)
        i = li.sensibilidad()
        x, y = li.xy()
        r = math.hypot(x, y)
        ovl = li.sobrecarga()
        if (ovl or r > 0.85 * SENSIBILIDADES[i]) and i < len(SENSIBILIDADES) - 1:
            li.sensibilidad(i + 1)
            subio = True                          # una vez que sube, no vuelve a bajar (sin rebotes)
        elif not subio and i > 0 and r < 0.7 * SENSIBILIDADES[i - 1]:
            # salta directamente a la escala más pequeña en la que r queda por debajo del 70 %
            li.sensibilidad(next(k for k, s in enumerate(SENSIBILIDADES) if r < 0.7 * s or k == i - 1))
        else:
            return


def fila_csv(fila):
    """Punto -> fila del CSV, con los mismos valores (y tipos) que guardar() del original."""
    Z = fila['Z']
    vals = [fila['f'], fila['X'], fila['Y'], fila['R'], fila['theta'], Z.real, Z.imag, abs(Z),
            math.degrees(math.atan2(Z.imag, Z.real)), fila['sobrecarga'], fila['sens'], fila['tau']]
    return dict(zip(COLUMNAS, vals))


def barrido(li, cfg, debe_parar, esperar_pausa, al_punto, log=print):
    """Hace el barrido. al_punto(fila) tras cada punto. Devuelve 'completo' o 'detenido'."""
    validar(cfg)
    fs = frecuencias(cfg)
    li.sesion()
    log(f'Instrumento: {li.idn}')
    esperas = ESPERA_TAU.get(int(cfg.pendiente), 10)
    motivo = 'completo'
    try:
        li.preparar(cfg.amplitud, cfg.pendiente)
        if cfg.autorango:
            li.sensibilidad(26)
        else:
            i_fija = indice_sensibilidad(cfg.sensibilidad)
            li.sensibilidad(i_fija)
            log(f'Sensibilidad fija: {SENSIBILIDADES[i_fija]:g} V (sin autorango)')
        tau_actual = None
        for n, f in enumerate(fs):
            esperar_pausa()
            if debe_parar():
                log('Barrido detenido por el usuario.')
                motivo = 'detenido'
                break
            li.frecuencia(f)
            li.acople(f < cfg.acople_dc_bajo)
            it = indice_tau(f, cfg.tau, cfg.ciclos_tau)
            if it != tau_actual:
                li.constante(it)
                tau_actual = it
            tau = CONSTANTES[it]

            def esperar(k, _tau=tau):
                if li.simulado:
                    time.sleep(0.01)
                    return
                fin = time.time() + k * _tau
                while not debe_parar():
                    resto = fin - time.time()
                    if resto <= 0:
                        break
                    time.sleep(min(0.05, resto))

            esperar(esperas)
            if cfg.autorango:
                autorango(li, esperar)
            li.sobrecarga()                   # borra el enclavado: solo cuenta la que ocurra al leer
            xs, ys, ovl = [], [], False
            for _ in range(max(1, int(cfg.promedios))):
                x, y = li.xy()
                xs.append(x)
                ys.append(y)
                ovl |= li.sobrecarga()
                esperar(1)
            V = complex(np.mean(xs), np.mean(ys))
            Z = complex(Z_desde_V(V, f, cfg.amplitud, cfg.Rs, cfg.Cp_pF, cfg.Rsrc, cfg.correccion_fase))
            fila = dict(f=float(f), X=V.real, Y=V.imag, R=abs(V), theta=math.degrees(math.atan2(V.imag, V.real)),
                        Z=Z, sobrecarga=int(ovl), sens=SENSIBILIDADES[li.sensibilidad()], tau=tau,
                        n=n + 1, total=len(fs))
            log(f'{n + 1:3d}/{len(fs)}  f = {f:10.4g} Hz   |Z| = {abs(Z):11.5g} Ω   '
                f'θ = {math.degrees(math.atan2(Z.imag, Z.real)):7.2f}°' + ('   SOBRECARGA' if ovl else ''))
            al_punto(fila)
    finally:
        li.local()
    return motivo


def aviso_sobrecarga(n_ovl, n):
    return (f'AVISO: {n_ovl} de {n} puntos con SOBRECARGA: esos datos no son válidos. '
            'Baja la amplitud del Sine Out (la entrada A admite como mucho ~1 V rms), pon una Rs '
            'a masa del orden de |Z| o, con escala fija, elige una sensibilidad mayor.')


def texto_barrido(cfg, n_medidos=None):
    """'10 - 100000, 40 de 40 puntos, log' (sin 'x de' mientras no se sabe cuántos se han medido)."""
    puntos = f'{cfg.puntos} puntos' if n_medidos is None else f'{n_medidos} de {cfg.puntos} puntos'
    return f'{cfg.f_inicio:g} - {cfg.f_fin:g}, {puntos}, {"log" if cfg.logaritmico else "lineal"}'


def parametros(cfg, circuito, idn, modo, R_nom=None, C_nom=None, n_medidos=None):
    """Claves y textos de _parametros.txt de medir_lockin.py (las lee analizar_csv_7600.py)."""
    p = {
        'Programa': 'medir_lockin.py (app TFG)',
        'Instrumento': idn,
        'Circuito': circuito,
        'Modo': modo,
        'Amplitud Sine Out (V rms)': f'{cfg.amplitud:g}',
        'Rs (ohm)': f'{cfg.Rs:g}',
        'Capacidad parasita en Rs (pF)': f'{cfg.Cp_pF:g}',
        'Rsrc (ohm)': f'{cfg.Rsrc:g}',
        'Correccion de fase aplicada a Z (deg)': f'{cfg.correccion_fase:g}',
        'Barrido (Hz)': texto_barrido(cfg, n_medidos),
        'Constante de tiempo': f'{"automatica" if cfg.tau <= 0 else f"{cfg.tau:g} s"}, '
                               f'pendiente {cfg.pendiente} dB/oct, {cfg.promedios} promedios',
        'Sensibilidad': ('automatica en cada punto' if cfg.autorango else f'fija {cfg.sensibilidad:g} V'),
    }
    if R_nom is not None:
        p['R nominal (ohm)'] = f'{R_nom:g}'
    if C_nom is not None:
        p['C nominal (F)'] = f'{C_nom:g}'
    return p

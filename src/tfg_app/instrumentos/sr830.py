# -*- coding: utf-8 -*-
"""
DRIVER del amplificador Lock-in Stanford Research SR830 (GPIB o RS-232) + SIMULADOR.

Comandos, formatos y orden copiados de Lock IN\\medir_lockin.py (clase SR830), sin cambios:

    conexión     OUTX 1 (GPIB) / OUTX 0 (RS-232, 9600 baudios, lectura terminada en CR), *IDN?
    preparar     FMOD 1, ISRC 0, IGND 1, OFSL n, SYNC 1, SLVL a   (en este orden)
    barrido      FREQ f, ICPL 0|1, OFLT i, SENS i / SENS?, SNAP? 1,2, LIAS?
    cierre       LOCL 0

Añadido en la app (no está en el original): SLVL? tras preparar, para comprobar la amplitud
del Sine Out que ha quedado puesta. Es solo una consulta: no cambia nada en el instrumento.

Las dos clases, SR830 (real) y SR830Simulado, tienen los mismos métodos y atributos, así que el
código de medida no necesita saber con cuál trabaja.

Uso rápido:
    from tfg_app.instrumentos.sr830 import SR830, SR830Simulado
    with SR830('GPIB0::8::INSTR') as li:          # o SR830Simulado(circuito='RC serie', R=1e3, C=100e-9)
        print(li.idn)
        li.preparar(amplitud=1.0, pendiente=24)
        li.frecuencia(1000)
        print(li.xy())
"""
import math

import numpy as np

from . import visa
from .base import ErrorConexion, ErrorInstrumento, ErrorTimeout

# ==============================================================================
# TABLAS DEL SR830 (de medir_lockin.py)
# ==============================================================================
F_MIN_HZ, F_MAX_HZ = 1e-3, 102e3                        # frecuencia del oscilador interno
V_MIN, V_MAX = 0.004, 5.0                               # amplitud del Sine Out (V rms)

# OFLT i: constantes de tiempo (s)
CONSTANTES = [10e-6, 30e-6, 100e-6, 300e-6, 1e-3, 3e-3, 10e-3, 30e-3, 100e-3, 300e-3,
              1, 3, 10, 30, 100, 300, 1e3, 3e3, 10e3, 30e3]
# SENS i: fondos de escala (V)
SENSIBILIDADES = [2e-9, 5e-9, 10e-9, 20e-9, 50e-9, 100e-9, 200e-9, 500e-9, 1e-6, 2e-6, 5e-6, 10e-6,
                  20e-6, 50e-6, 100e-6, 200e-6, 500e-6, 1e-3, 2e-3, 5e-3, 10e-3, 20e-3, 50e-3,
                  100e-3, 200e-3, 500e-3, 1.0]
PENDIENTES = {6: 0, 12: 1, 18: 2, 24: 3}                # dB/oct -> OFSL
ESPERA_TAU = {6: 5, 12: 7, 18: 9, 24: 10}               # constantes de tiempo hasta el 99 %
F_ACOPLE_DC = 0.16                                      # Hz: por debajo, entrada en acople DC

CIRCUITOS = ['RC serie', 'RC paralelo', 'R', 'C']
RECURSO_POR_DEFECTO = 'GPIB0::8::INSTR'
IDN_SIMULADO = 'Stanford_Research_Systems,SR830,SIMULADO,1.0'


def indice_tau(f, tau_fija=0.0, ciclos=10.0):
    """Código OFLT de la constante de tiempo para la frecuencia f (igual que _indice_tau):
    la fija si tau_fija > 0; si no, la menor que cumpla τ ≥ max(ciclos/f, 30 ms)."""
    tau = tau_fija if tau_fija > 0 else max(ciclos / f, 0.03)
    for i, t in enumerate(CONSTANTES):
        if t >= tau * 0.999:
            return i
    return len(CONSTANTES) - 1


def indice_sensibilidad(fondo_escala):
    """Código SENS del menor fondo de escala ≥ fondo_escala (el de 1 V si es mayor)."""
    return next((i for i, s in enumerate(SENSIBILIDADES) if s >= fondo_escala * 0.999),
                len(SENSIBILIDADES) - 1)


# ==============================================================================
# MONTAJE: Sine Out (Rsrc) ── DUT ──┬── entrada A,  Zs = Rs ‖ Cp a masa
# ==============================================================================

def Zs(f, Rs, Cp_pF):
    """Impedancia a masa en la entrada A: Rs en paralelo con Cp."""
    w = 2 * np.pi * np.asarray(f, dtype=float)
    return Rs / (1 + 1j * w * Rs * Cp_pF * 1e-12)


def Z_dut_nominal(circuito, f, R, C):
    """Impedancia nominal del componente bajo prueba (la C sola lleva una ESR de 0.05 Ω)."""
    w = 2 * np.pi * np.asarray(f, dtype=float)
    if circuito == 'R':
        return R + 0j * w
    if circuito == 'C':
        return 0.05 + 1 / (1j * w * C)
    if circuito == 'RC serie':
        return R + 1 / (1j * w * C)
    if circuito == 'RC paralelo':
        return 1 / (1 / R + 1j * w * C)
    raise ValueError(f'Circuito desconocido: {circuito}')


def Z_desde_V(V, f, amplitud, Rs, Cp_pF, Rsrc, correccion_fase=0.0):
    """Impedancia del componente a partir de la tensión medida V = X + jY:
    H = V/Vref · e^(−jδ),   Z = Zs/H − Zs − Rsrc."""
    H = np.asarray(V) / amplitud * np.exp(-1j * np.radians(correccion_fase))
    zs = Zs(f, Rs, Cp_pF)
    with np.errstate(divide='ignore', invalid='ignore'):
        return zs / H - zs - Rsrc


def Z_desde_V_calibrada(V, V_cal, f, Rs, Cp_pF, Rsrc):
    """Impedancia con calibración THRU: V_cal es la tensión en A medida a la misma frecuencia con el
    circuito sustituido por un corto (Sine Out directo a A, con la Rs puesta).

        corto:     V_cal = V_out · Zs/(Zs + Rsrc)
        circuito:  V     = V_out · Zs/(Zs + Rsrc + Z)      ->   Z = (Zs + Rsrc)·(V_cal/V − 1)

    Es la fórmula de Z_desde_V con la V_out real (deducida de V_cal) en vez de la amplitud nominal;
    la fase del instrumento y del cable se cancela, así que no se aplica corrección de fase."""
    zs = Zs(f, Rs, Cp_pF)
    with np.errstate(divide='ignore', invalid='ignore'):
        return (zs + Rsrc) * (np.asarray(V_cal) / np.asarray(V) - 1)


# ==============================================================================
# INSTRUMENTO REAL
# ==============================================================================

class SR830:
    """Control del SR830 por GPIB o RS-232 (mismos comandos que medir_lockin.py)."""

    simulado = False

    def __init__(self, recurso=RECURSO_POR_DEFECTO, timeout_ms=10000):
        self.recurso = visa.normalizar(recurso)
        inst, self.backend = visa.abrir(self.recurso, timeout_ms)
        self.canal = visa.Canal(inst, 'SR830', self.backend)
        try:
            inst.timeout = timeout_ms
            inst.read_termination = '\n'
            inst.write_termination = '\n'
            if visa.es_serie(self.recurso):
                inst.baud_rate = 9600
                inst.read_termination = '\r'
                self.w('OUTX 0')
            else:
                self.w('OUTX 1')
            self.idn = self.q('*IDN?')
        except ErrorTimeout as e:
            self.canal.cerrar()
            raise ErrorConexion(f'{self.recurso} no responde: ¿está encendido el SR830 y es correcta la '
                                f'dirección? ({e})') from e
        except ErrorInstrumento:
            self.canal.cerrar()
            raise
        except Exception as e:                    # p. ej. un atributo que el backend no admite
            self.canal.cerrar()
            raise ErrorConexion(f'No se ha podido configurar {self.recurso}: {e}') from e
        if 'SR830' not in self.idn.upper():
            self.canal.cerrar()
            raise ErrorConexion(f'{self.recurso} no es un SR830 (responde: {self.idn!r})')

    # ------------------------------------------------------------------ bajo nivel
    def w(self, cmd):
        self.canal.escribir(cmd)

    def q(self, cmd):
        return self.canal.consultar(cmd).strip()

    # ------------------------------------------------------------------ sesión de un barrido
    def sesion(self):
        """Lo que hace medir_lockin.py al abrir el SR830 al principio de cada barrido: OUTX y *IDN?.
        (En la app la conexión sigue abierta entre barridos; así el aparato recibe lo mismo.)"""
        self.w('OUTX 0' if visa.es_serie(self.recurso) else 'OUTX 1')
        self.idn = self.q('*IDN?')

    def local(self):
        """Lo que hace medir_lockin.py al acabar cada barrido: LOCL 0 (panel frontal), sin errores."""
        try:
            self.w('LOCL 0')
        except Exception:
            pass

    # ------------------------------------------------------------------ alto nivel
    def preparar(self, amplitud, pendiente=24):
        """Referencia interna, entrada A a tierra, pendiente, filtro síncrono y amplitud del Sine Out."""
        self.w('FMOD 1')                          # referencia interna (Sine Out)
        self.w('ISRC 0')                          # entrada A
        self.w('IGND 1')                          # masa de la entrada a tierra
        self.w(f'OFSL {PENDIENTES.get(int(pendiente), 3)}')
        self.w('SYNC 1')                          # filtro síncrono (< 200 Hz)
        self.w(f'SLVL {amplitud:.3f}')

    def amplitud_leida(self):
        """Amplitud del Sine Out que tiene puesta el SR830 (SLVL?, V rms). Solo lee."""
        return float(self.q('SLVL?'))

    def frecuencia(self, f):
        self.w(f'FREQ {f:.6g}')

    def acople(self, dc):
        self.w(f'ICPL {1 if dc else 0}')

    def constante(self, i):
        self.w(f'OFLT {int(i)}')

    def sensibilidad(self, i=None):
        """Sin argumento devuelve el código SENS actual; con él, lo fija."""
        if i is None:
            return int(self.q('SENS?'))
        self.w(f'SENS {int(i)}')

    def xy(self):
        """(X, Y) en voltios."""
        x, y = (float(v) for v in self.q('SNAP? 1,2').split(','))
        return x, y

    def sobrecarga(self):
        """True si hubo sobrecarga de entrada, filtro o salida desde la última consulta
        (bits 0-2 de LIAS?; la consulta los borra)."""
        return bool(int(self.q('LIAS?')) & 0b111)

    def cerrar(self):
        """Devuelve el control al panel frontal y cierra (sin lanzar errores)."""
        try:
            self.w('LOCL 0')
        except Exception:
            pass
        self.canal.cerrar()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()


# ==============================================================================
# SIMULADOR
# ==============================================================================

class SR830Simulado:
    """Responde como el SR830 con el circuito nominal del montaje y algo de ruido
    (mismo modelo que SR830Simulado de medir_lockin.py).

    Además, para que los datos sean realistas, marca sobrecarga cuando la lectura supera el fondo
    de escala. fallar_tras = n hace que la lectura n+1 dé un timeout (para probar los errores).

    Para probar la calibración: corto = True sustituye el circuito por un cable, y factor_sine_out
    es la fracción de la amplitud pedida que llega de verdad (1 = ideal; 0.545 imita un Sine Out
    que da la mitad de lo esperado)."""

    simulado = True
    backend = 'simulador'

    def __init__(self, circuito='RC serie', R=1e3, C=100e-9, Rs=10e6, Cp_pF=25.0, Rsrc=50.0,
                 semilla=None, fallar_tras=None, factor_sine_out=1.0):
        if circuito not in CIRCUITOS:
            raise ValueError(f'Circuito desconocido: {circuito}')
        self.recurso = 'SIM'
        self.idn = IDN_SIMULADO
        self.circuito, self.R, self.C = circuito, R, C
        self.Rs, self.Cp_pF, self.Rsrc = Rs, Cp_pF, Rsrc
        self.f, self.amplitud, self.sens, self.oflt = 1000.0, 1.0, 26, 8
        self.dc = False
        self.rng = np.random.default_rng(semilla)
        self.fallar_tras = fallar_tras
        self.factor_sine_out = factor_sine_out
        self.corto = False
        self.lecturas = 0
        self._ovl = False
        self.abierto = True

    def _comprobar(self):
        if not self.abierto:
            raise ErrorInstrumento('El SR830 simulado está cerrado.')

    def sesion(self):
        self._comprobar()

    def local(self):
        pass

    def preparar(self, amplitud, pendiente=24):
        self._comprobar()
        self.amplitud = float(f'{amplitud:.3f}')

    def amplitud_leida(self):
        self._comprobar()
        return self.amplitud

    def frecuencia(self, f):
        self._comprobar()
        self.f = float(f'{f:.6g}')

    def acople(self, dc):
        self.dc = bool(dc)

    def constante(self, i):
        self.oflt = int(i)

    def sensibilidad(self, i=None):
        self._comprobar()
        if i is None:
            return self.sens
        self.sens = int(i)

    def tension(self):
        """Tensión compleja sin ruido en la entrada A."""
        zs = Zs(self.f, self.Rs, self.Cp_pF)
        z = 0.0 if self.corto else Z_dut_nominal(self.circuito, self.f, self.R, self.C)
        return complex(self.amplitud * self.factor_sine_out * zs / (zs + self.Rsrc + z))

    def xy(self):
        self._comprobar()
        self.lecturas += 1
        if self.fallar_tras is not None and self.lecturas > self.fallar_tras:
            raise ErrorTimeout('SR830 (simulado): al consultar «SNAP? 1,2»: el instrumento no responde '
                               '(timeout simulado).')
        V = self.tension()
        V += (2e-4 * abs(V) + 2e-7) * (self.rng.standard_normal() + 1j * self.rng.standard_normal())
        if math.hypot(V.real, V.imag) > SENSIBILIDADES[self.sens]:
            self._ovl = True
        return float(V.real), float(V.imag)

    def sobrecarga(self):
        ovl, self._ovl = self._ovl, False
        return ovl

    def cerrar(self):
        self.abierto = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()

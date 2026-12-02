# -*- coding: utf-8 -*-
"""
DRIVER del medidor LCR IET Labs 7600 Plus (GPIB/IEEE-488 o RS-232) + SIMULADOR.

Copiado de LCR meter\\lcr7600.py sin cambios en los comandos, las pausas ni el orden. Lo único
que cambia es la organización: la lógica está en la clase LCR7600 y el transporte lo pone cada
subclase (LCR7600Real abre el recurso VISA/GPIB; LCR7600Simulado usa un instrumento simulado que
entiende el mismo protocolo de texto). Así el simulado recorre exactamente el mismo código.

Comandos (manual 7600 Plus 151053 A4, Tabla 3 "IEEE & RS-232 Commands"):

    CONF:FREQ <Hz>        frecuencia 10 Hz ... 2 MHz
    CONF:PPAR <p>         parámetro primario   (A CS CP LS LP RP RS DF Q Z Y P ESR GP XS BP)
    CONF:SPAR <p>         parámetro secundario (N CS CP LS LP RP RS DF Q Z Y P ESR GP XS BP)
    CONF:ACTY V|I         tipo de señal AC (antes de ACV)
    CONF:ACV <valor>      amplitud AC (V o A rms)
    CONF:BIAS INT|EXT|OFF
    CONF:RANG AUTO|HOLD|1-59
    CONF:MAC SLO|MED|FAS  precisión/velocidad (1 s / 125 ms / 8.3 ms por medida)
    CONF:TDEL <ms>        retardo antes de medir
    CONF:AVER <n>         número de medidas promediadas
    CONF:MED ON|OFF       mediana
    CONF:DISP M           mostrar el valor medido
    CONF:FRES SCI         resultados en formato científico
    MEAS:                 dispara una medida
    FETC?                 devuelve la última medida (campos separados por tabuladores)
    CAL:OPEN / CAL:SHOR   corrección de abierto / corto (con CONTINUE)

Uso rápido:
    from tfg_app.instrumentos.lcr7600 import LCR7600Real, LCR7600Simulado, ModeloDUT
    with LCR7600Real('GPIB0::4::INSTR') as lcr:      # o LCR7600Simulado(ModeloDUT('RC serie'))
        print(lcr.idn)
        lcr.configurar(frecuencia=1000, primario='Z', secundario='P', nivel=1.0)
        print(lcr.medir())
"""
import math
import re
import time

import numpy as np

from . import visa
from .base import ErrorComunicacion, ErrorConexion, ErrorInstrumento, ErrorTimeout

RECURSO_POR_DEFECTO = 'GPIB0::4::INSTR'
IDN_SIMULADO = 'IET Labs,7600Plus,SIMULADO,v1.0'

# ==============================================================================
# PARÁMETROS DEL 7600 PLUS
# ==============================================================================
# código del comando -> (nombre mostrado, unidad SI)
PARAMETROS = {
    'Z':   ('|Z|', 'Ω'),
    'P':   ('θ', '°'),
    'RS':  ('Rs', 'Ω'),
    'XS':  ('Xs', 'Ω'),
    'CS':  ('Cs', 'F'),
    'LS':  ('Ls', 'H'),
    'RP':  ('Rp', 'Ω'),
    'CP':  ('Cp', 'F'),
    'LP':  ('Lp', 'H'),
    'DF':  ('D', ''),
    'Q':   ('Q', ''),
    'ESR': ('ESR', 'Ω'),
    'Y':   ('|Y|', 'S'),
    'GP':  ('Gp', 'S'),
    'BP':  ('Bp', 'S'),
}
SECUNDARIO_NINGUNO = 'N'
PRECISIONES = {'Rapida': 'FAS', 'Media': 'MED', 'Lenta': 'SLO'}
F_MIN_HZ, F_MAX_HZ = 10.0, 2.0e6
V_MIN, V_MAX = 0.020, 5.0          # V rms
I_MIN, I_MAX = 0.00025, 0.1        # A rms (aprox.)

# nombres que puede devolver FETC? -> código
_ALIAS = {
    'z': 'Z', '|z|': 'Z', 'p': 'P', 'phase': 'P', 'θ': 'P', 'angle': 'P', 'theta': 'P',
    'rs': 'RS', 'xs': 'XS', 'cs': 'CS', 'ls': 'LS', 'rp': 'RP', 'cp': 'CP', 'lp': 'LP',
    'df': 'DF', 'd': 'DF', 'q': 'Q', 'esr': 'ESR', 'y': 'Y', '|y|': 'Y', 'gp': 'GP', 'bp': 'BP',
}
_PREFIJOS = {'f': 1e-15, 'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'μ': 1e-6,
             'm': 1e-3, 'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9}
_UNIDADES_BASE = ('F', 'H', 'Ω', 'Ohm', 'ohm', 'OHM', 'Ohms', 'ohms', 'S', 'V', 'A')
_NUM = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$')


def nombre(codigo):
    return PARAMETROS[codigo][0]


def unidad(codigo):
    return PARAMETROS[codigo][1]


# ==============================================================================
# MAGNITUDES DERIVADAS DE LA IMPEDANCIA COMPLEJA
# ==============================================================================

def parametros_desde_Z(Z, f):
    """Todas las magnitudes del 7600 Plus a partir de la impedancia compleja Z a la frecuencia f."""
    Z = np.asarray(Z, dtype=complex)
    w = 2 * np.pi * np.asarray(f, dtype=float)
    R, X = Z.real, Z.imag
    Y = 1 / Z
    G, B = Y.real, Y.imag
    with np.errstate(divide='ignore', invalid='ignore'):
        return {
            'Z': np.abs(Z), 'P': np.degrees(np.angle(Z)),
            'RS': R, 'XS': X, 'CS': -1 / (w * X), 'LS': X / w,
            'RP': 1 / G, 'CP': B / w, 'LP': -1 / (w * B),
            'DF': np.abs(R / X), 'Q': np.abs(X / R), 'ESR': R,
            'Y': np.abs(Y), 'GP': G, 'BP': B,
        }


def Z_desde_parametros(codigo1, v1, codigo2, v2, f):
    """Reconstruye la impedancia compleja a partir de una pareja de medidas (o None si no se puede).
    Parejas soportadas: Z-P, RS-XS, RS-CS, RS-LS, CS-DF, LS-Q, CP-RP, CP-DF, LP-RP, LP-Q, GP-BP, Y-P."""
    w = 2 * np.pi * np.asarray(f, dtype=float)
    d = {codigo1: np.asarray(v1, dtype=float), codigo2: np.asarray(v2, dtype=float)}
    k = set(d)
    if k == {'Z', 'P'}:
        return d['Z'] * np.exp(1j * np.radians(d['P']))
    if k == {'Y', 'P'}:                          # el 7600 da el ángulo de Z
        return (1 / d['Y']) * np.exp(1j * np.radians(d['P']))
    if k == {'RS', 'XS'}:
        return d['RS'] + 1j * d['XS']
    if k == {'RS', 'CS'}:
        return d['RS'] - 1j / (w * d['CS'])
    if k == {'RS', 'LS'}:
        return d['RS'] + 1j * w * d['LS']
    if k == {'CS', 'DF'}:
        X = -1 / (w * d['CS'])
        return d['DF'] * np.abs(X) + 1j * X
    if k == {'LS', 'Q'}:
        X = w * d['LS']
        return np.abs(X) / d['Q'] + 1j * X
    if k == {'GP', 'BP'}:
        return 1 / (d['GP'] + 1j * d['BP'])
    if k == {'CP', 'RP'}:
        return 1 / (1 / d['RP'] + 1j * w * d['CP'])
    if k == {'LP', 'RP'}:
        return 1 / (1 / d['RP'] - 1j / (w * d['LP']))
    if k == {'CP', 'DF'}:
        B = w * d['CP']
        return 1 / (d['DF'] * np.abs(B) + 1j * B)
    if k == {'LP', 'Q'}:
        B = -1 / (w * d['LP'])
        return 1 / (np.abs(B) / d['Q'] + 1j * B)
    return None


# ==============================================================================
# LECTURA DE LA RESPUESTA DE FETC?
# ==============================================================================

def _a_float(tok):
    tok = tok.strip().replace(',', '.') if tok.count(',') == 1 and '.' not in tok else tok.strip()
    return float(tok) if _NUM.match(tok) else None


def _factor_unidad(u):
    """Multiplicador por el prefijo de la unidad ('nF' -> 1e-9, 'kΩ' -> 1e3, 'F' -> 1)."""
    u = u.strip()
    if len(u) > 1 and u[0] in _PREFIJOS and u[1:] in _UNIDADES_BASE:
        return _PREFIJOS[u[0]]
    return 1.0


def interpretar_fetch(texto, primario=None, secundario=None):
    """Convierte la respuesta de FETC? en un diccionario.

    Formato del manual:  <nombre1>\\t<valor1>\\t<unidad1> <nombre2>\\t<valor2>\\t<unidad2>\\t<bin>...
    También acepta la forma IEEE 488.2 pura '<valor1>,<valor2>'.
    Devuelve {'primario': float, 'secundario': float|nan, 'unidad1', 'unidad2', 'texto'}."""
    txt = texto.strip()
    toks = [t for t in re.split(r'[\t;]+|\s{2,}|\s(?=[A-Za-zθ|])', txt) if t.strip()]
    valores, unidades = [], []
    i = 0
    while i < len(toks) and len(valores) < 2:
        v = _a_float(toks[i])
        if v is None:
            i += 1
            continue
        u = ''
        if i + 1 < len(toks) and _a_float(toks[i + 1]) is None \
                and toks[i + 1].strip().lower() not in _ALIAS:
            u = toks[i + 1].strip()
            if 'rad' in u.lower():
                v = math.degrees(v)
            v *= _factor_unidad(u)
            i += 1
        valores.append(v)
        unidades.append(u)
        i += 1
    if not valores:                               # forma '1.0E+003,2.0E+000'
        valores = [float(t) for t in re.findall(r'[+-]?\d+\.?\d*[eE][+-]?\d+', txt)][:2]
        unidades = [''] * len(valores)
    if not valores:
        raise ValueError(f'Respuesta del LCR no reconocida: {texto!r}')
    if secundario in (None, SECUNDARIO_NINGUNO) or len(valores) < 2:
        valores = valores[:1] + [float('nan')]
        unidades = unidades[:1] + ['']
    return dict(primario=valores[0], secundario=valores[1],
                unidad1=unidades[0], unidad2=unidades[1], texto=txt)


# ==============================================================================
# INSTRUMENTO SIMULADO (mismo protocolo de texto que el real)
# ==============================================================================

class ModeloDUT:
    """Componente simulado. tipo: 'R', 'RC serie', 'RC paralelo', 'RLC serie', 'RLC paralelo'."""

    TIPOS = ('R', 'RC serie', 'RC paralelo', 'RLC serie', 'RLC paralelo')

    def __init__(self, tipo='RC serie', R=1e3, C=100e-9, L=10e-3, ruido=1e-3):
        if tipo not in self.TIPOS:
            raise ValueError(f'Tipo de componente desconocido: {tipo}')
        self.tipo, self.R, self.C, self.L, self.ruido = tipo, R, C, L, ruido

    def Z_ideal(self, f):
        w = 2 * np.pi * f
        R, C, L = self.R, self.C, self.L
        t = self.tipo
        if t == 'R':
            return R + 1j * w * 20e-9                 # pequeña inductancia de los cables
        if t == 'RC serie':
            return R + 1 / (1j * w * C)
        if t == 'RC paralelo':
            return 1 / (1 / R + 1j * w * C)
        if t == 'RLC serie':
            return R + 1j * w * L + 1 / (1j * w * C)
        return 1 / (1 / R + 1j * w * C + 1 / (1j * w * L))

    def Z(self, f):
        rng = np.random.default_rng()
        return self.Z_ideal(f) * (1 + self.ruido * (rng.normal() + 1j * rng.normal()))


class InstrumentoSimulado:
    """Imita un recurso pyvisa del 7600 Plus (write/query/read/clear/close).

    fallar_tras = n: a partir de la medida n+1 deja de responder (timeout), para probar errores."""

    def __init__(self, dut=None, fallar_tras=None):
        self.dut = dut or ModeloDUT()
        self.estado = dict(FREQ=1000.0, PPAR='Z', SPAR='P', ACTY='V', ACV=1.0, MAC='MED',
                           AVER=1, TDEL=0.0)
        self._ultima = ''
        self._cal_paso = None
        self.timeout = 5000
        self.fallar_tras = fallar_tras
        self.medidas = 0

    def write(self, cmd):
        c = cmd.strip().upper()
        if c.startswith('CONF:'):
            partes = c[5:].split(None, 1)
            clave = partes[0]
            valor = partes[1].strip() if len(partes) > 1 else ''
            for corto in ('FREQ', 'PPAR', 'SPAR', 'ACTY', 'ACV', 'MAC', 'AVER', 'TDEL'):
                if clave.startswith(corto):
                    try:
                        self.estado[corto] = float(valor) if corto in ('FREQ', 'ACV', 'AVER', 'TDEL') else valor
                    except ValueError:
                        self.estado[corto] = valor
        elif c.startswith('MEAS'):
            self._medir()
        elif c.startswith('CAL:'):
            self._cal_paso = c[4:]
        elif c.startswith('CONTINUE'):
            self._cal_paso = None
        return len(cmd)

    def _medir(self):
        self.medidas += 1
        if self.fallar_tras is not None and self.medidas > self.fallar_tras:
            raise TimeoutError('timeout simulado')
        e = self.estado
        tiempo = {'FAS': 0.01, 'MED': 0.125, 'SLO': 1.0}.get(e['MAC'][:3], 0.125)
        time.sleep(min(0.3, tiempo * 0.3 * max(1, int(e['AVER']))))   # algo más rápido que el real
        f = e['FREQ']
        p = parametros_desde_Z(self.dut.Z(f), f)
        cp, cs = e['PPAR'][:3].strip(), e['SPAR'][:3].strip()
        cp = 'Z' if cp == 'A' else cp
        partes = [nombre(cp), f'{float(p[cp]):.5E}', unidad(cp)]
        if cs not in ('N', ''):
            partes += [nombre(cs), f'{float(p[cs]):.5E}', unidad(cs)]
        self._ultima = '\t'.join(partes) + '\t\t\t\t'

    def query(self, cmd):
        c = cmd.strip().upper()
        if c in ('*IDN?', 'IDN?'):
            return IDN_SIMULADO
        if c.startswith('FETC'):
            if self.fallar_tras is not None and self.medidas > self.fallar_tras:
                raise TimeoutError('timeout simulado')
            if self._cal_paso:
                return 'Connect the ' + ('Open' if 'OPEN' in self._cal_paso else 'Short') + ' Circuit'
            return self._ultima
        if c in ('*ESR?', 'ESR?'):
            return '1'
        if c in ('*STB?', 'STB?'):
            return '0'
        self.write(cmd)
        return ''

    def read(self):
        return 'Complete'

    def clear(self):
        pass

    def close(self):
        pass


# ==============================================================================
# DRIVER
# ==============================================================================

class LCR7600:
    """Lógica común del 7600 Plus. No se instancia directamente: usa LCR7600Real o LCR7600Simulado."""

    simulado = False

    def __init__(self, canal, recurso, serie=False, log=None):
        self.canal = canal
        self.recurso = recurso
        self.backend = canal.backend
        self.serie = serie
        self.log = log or (lambda *a: None)
        self.primario, self.secundario = 'Z', 'P'
        self.precision, self.promedios, self.retardo_ms = 'MED', 1, 0.0
        self.frecuencia, self.nivel, self.tipo_ac = 1000.0, 1.0, 'V'
        try:
            self.idn = self.consultar('*IDN?')
        except ErrorTimeout as e:
            self.cerrar()
            raise ErrorConexion(f'{recurso} no responde: ¿está encendido el 7600 Plus, en modo '
                                f'Talk/Listen, y es correcta la dirección? ({e})') from e
        except ErrorInstrumento:
            self.cerrar()
            raise

    # -------------------------------------------------------------- bajo nivel
    def escribir(self, cmd):
        self.canal.escribir(cmd)
        time.sleep(0.02 if not self.serie else 0.05)

    def consultar(self, cmd):
        return self.canal.consultar(cmd).strip().strip('\r')

    def cerrar(self):
        self.canal.cerrar()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.cerrar()

    # -------------------------------------------------------------- configuración
    def configurar(self, frecuencia=None, primario=None, secundario=None, nivel=None,
                   tipo_ac=None, precision=None, rango=None, promedios=None, retardo_ms=None,
                   bias=None, mediana=None):
        """Envía solo los ajustes que se pasan (None = no tocar)."""
        if primario is not None:
            self.primario = primario.upper()
            self.escribir(f'CONF:PPAR {self.primario}')
        if secundario is not None:
            self.secundario = secundario.upper()
            self.escribir(f'CONF:SPAR {self.secundario}')
        if tipo_ac is not None:
            self.tipo_ac = tipo_ac.upper()[0]
            self.escribir(f'CONF:ACTY {self.tipo_ac}')
        if nivel is not None:
            self.fijar_nivel(nivel)
        if frecuencia is not None:
            self.fijar_frecuencia(frecuencia)
        if precision is not None:
            self.precision = PRECISIONES.get(precision, precision).upper()[:3]
            self.escribir(f'CONF:MAC {self.precision}')
        if rango is not None:
            self.escribir(f'CONF:RANG {str(rango).upper()}')
        if promedios is not None:
            self.promedios = int(promedios)
            self.escribir(f'CONF:AVER {self.promedios}')
        if retardo_ms is not None:
            self.retardo_ms = float(retardo_ms)
            self.escribir(f'CONF:TDEL {int(round(self.retardo_ms))}')
        if bias is not None:
            self.escribir(f'CONF:BIAS {bias.upper()}')
        if mediana is not None:
            self.escribir(f'CONF:MED {"ON" if mediana else "OFF"}')
        self.escribir('CONF:DISP M')
        self.escribir('CONF:FRES SCI')

    def fijar_frecuencia(self, f):
        f = float(min(max(f, F_MIN_HZ), F_MAX_HZ))
        self.frecuencia = f
        self.escribir(f'CONF:FREQ {f:.2f}')
        return f

    def fijar_nivel(self, valor):
        lo, hi = (V_MIN, V_MAX) if self.tipo_ac == 'V' else (I_MIN, I_MAX)
        valor = float(min(max(valor, lo), hi))
        self.nivel = valor
        self.escribir(f'CONF:ACV {valor:.4f}')
        return valor

    # -------------------------------------------------------------- medida
    def tiempo_estimado(self):
        """Segundos que tarda una medida (manual: Rápida 8.3 ms o 1 ciclo, Media 125 ms, Lenta 1 s)."""
        base = {'FAS': 0.0083, 'MED': 0.125, 'SLO': 1.0}.get(self.precision, 0.125)
        if self.frecuencia > 150e3 and self.precision != 'FAS':
            base /= 2
        ciclo = 1.0 / self.frecuencia
        return (max(base, 2 * ciclo) + 0.06) * max(1, self.promedios) + self.retardo_ms / 1e3

    def medir(self, espera_extra=0.1):
        """Dispara una medida y la lee. Devuelve dict con primario, secundario, frecuencia, nivel...

        Si el instrumento deja de responder lanza ErrorComunicacion (o ErrorTimeout)."""
        self.escribir('MEAS:')
        time.sleep(self.tiempo_estimado() + espera_extra)
        ultimo = None
        for intento in range(3):
            try:
                r = interpretar_fetch(self.consultar('FETC?'), self.primario, self.secundario)
                break
            except (ErrorComunicacion, ValueError) as e:      # medida aún no lista o timeout
                ultimo = e
                time.sleep(0.3 * (intento + 1))
        else:
            if isinstance(ultimo, ErrorComunicacion):
                raise ultimo
            raise ErrorComunicacion(f'7600 Plus: no se pudo leer la medida: {ultimo}')
        r.update(frecuencia=self.frecuencia, nivel=self.nivel, tipo_ac=self.tipo_ac,
                 p_codigo=self.primario, s_codigo=self.secundario, t=time.time())
        return r

    # -------------------------------------------------------------- corrección abierto/corto
    def calibrar(self, tipo, pedir_confirmacion, timeout_s=180):
        """Corrección de circuito abierto ('OPEN') o corto ('SHOR').
        pedir_confirmacion(mensaje) debe bloquear hasta que el usuario conecte el abierto/corto
        y devolver True para continuar (False cancela)."""
        tipo = 'OPEN' if tipo.upper().startswith('O') else 'SHOR'
        self.escribir('*CLS')
        self.escribir(f'CAL:{tipo}')
        time.sleep(0.5)
        try:
            msg = self.consultar('FETC?')
        except Exception:
            msg = 'Conecta el ' + ('circuito abierto' if tipo == 'OPEN' else 'cortocircuito')
        self.log(f'LCR: {msg}')
        if not pedir_confirmacion(msg):
            return False
        self.escribir('CONTINUE')
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            time.sleep(1.0)
            try:
                if self.serie or self.simulado:
                    r = self.canal.leer()
                    if 'complete' in r.lower():
                        return True
                elif int(float(self.consultar('*ESR?'))) & 1:    # bit 0 = Operation Complete
                    return True
            except Exception:
                pass
        raise ErrorTimeout('7600 Plus: la corrección no terminó a tiempo')


class LCR7600Real(LCR7600):
    """7600 Plus real. recurso: 'GPIB0::4::INSTR', 'ASRL3::INSTR' o 'COM3'."""

    def __init__(self, recurso=RECURSO_POR_DEFECTO, timeout_ms=10000, baudios=9600,
                 terminacion_escritura='\n', log=None):
        recurso = visa.normalizar(recurso)
        serie = visa.es_serie(recurso)
        inst, backend = visa.abrir(recurso, timeout_ms)
        canal = visa.Canal(inst, '7600 Plus', backend)
        try:
            inst.timeout = timeout_ms
            inst.read_termination = '\n'
            inst.write_termination = terminacion_escritura
            if serie:
                from pyvisa.constants import Parity, StopBits
                inst.baud_rate = baudios
                inst.data_bits = 8
                inst.parity = Parity.none
                inst.stop_bits = StopBits.one
        except Exception as e:
            canal.cerrar()
            raise ErrorConexion(f'No se ha podido configurar {recurso}: {e}') from e
        canal.limpiar()
        super().__init__(canal, recurso, serie=serie, log=log)


class LCR7600Simulado(LCR7600):
    """7600 Plus simulado: mismo código que el real, con un InstrumentoSimulado detrás."""

    simulado = True

    def __init__(self, dut=None, log=None, fallar_tras=None):
        inst = InstrumentoSimulado(dut, fallar_tras=fallar_tras)
        self.dut = inst.dut
        super().__init__(visa.Canal(inst, '7600 Plus (simulado)', 'simulador'), 'SIM', serie=False, log=log)


# ==============================================================================
# LISTAS DE BARRIDO
# ==============================================================================

def lista_barrido(inicio, fin, puntos, log=True):
    if log:
        return np.logspace(np.log10(inicio), np.log10(fin), int(puntos))
    return np.linspace(inicio, fin, int(puntos))

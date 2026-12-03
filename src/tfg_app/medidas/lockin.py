# -*- coding: utf-8 -*-
"""
Barrido en frecuencia con el Lock-in SR830 (sin interfaz gráfica).

Copia de medir() de Lock IN\\medir_lockin.py, con los mismos comandos, esperas y orden:

    OUTX, *IDN?                      (lo que el original hace al abrir el instrumento)
    FMOD 1, ISRC 0, IGND 1, OFSL, SYNC 1, SLVL          preparar
    SLVL?                            (añadido en la app: solo lee la amplitud puesta)
    SENS 26 (autorango) o la sensibilidad fija
    en cada frecuencia:
        FREQ, ICPL, OFLT (si cambia), espera ESPERA_TAU·τ, autorango, LIAS? (borra),
        promedios × (SNAP? 1,2, LIAS?, espera τ), SENS?
    LOCL 0                           (lo que el original hace al cerrar)

Diferencias, ninguna física:
- La conexión sigue abierta entre barridos (la tiene la pestaña Conexión); por eso se envían
  OUTX/*IDN? al empezar y LOCL 0 al acabar, como si se abriera y cerrara.
- SLVL? tras preparar, para avisar si la amplitud puesta no es la pedida.
- Pausa: solo entre dos puntos, sin enviar nada.
- Cada punto se entrega a al_punto() nada más medirlo (ahí se escribe el CSV).

Calibración THRU (añadida en la app): calibrar() hace el mismo barrido, con la misma secuencia de
comandos, con el circuito sustituido por un corto (Sine Out directo a A, con la Rs puesta). Si la
Configuracion lleva esa calibración, Z = (Zs + Rsrc)·(V_cal/V − 1) con la V_cal de cada
frecuencia en vez de la amplitud nominal (ver sr830.Z_desde_V_calibrada).

Indicadores de cada punto:
- sobrecarga: la del SR830 (bits 0-2 de LIAS?: entrada, filtro o salida). Es el del instrumento.
- poca caída de tensión: criterio de la app. |1 − V/V_ref| < 1 %, con V_ref la tensión que habría
  en A con el circuito en corto (la medida en la calibración o, sin ella, la nominal). Significa que
  el circuito se lleva menos del 1 % de la señal: Z sale de una diferencia muy pequeña y tiene
  mucho error (típico de Rs ≫ |Z|).
"""
import math
import os
import time

import numpy as np

from ..formato import formato_si, texto_numero
from ..instrumentos.sr830 import (CIRCUITOS, CONSTANTES, ESPERA_TAU, F_ACOPLE_DC, F_MAX_HZ, F_MIN_HZ,
                                  SENSIBILIDADES, V_MAX, V_MIN, Z_desde_V, Z_desde_V_calibrada,
                                  Z_dut_nominal, Zs, indice_sensibilidad, indice_tau)

# columnas del CSV (las de guardar() en medir_lockin.py)
COLUMNAS = ['f (Hz)', 'X (V)', 'Y (V)', 'R (V)', 'theta (deg)', "Z' (Ω)", "Z'' (Ω)", '|Z| (Ω)',
            'fase Z (deg)', 'sobrecarga', 'sensibilidad (V)', 'constante de tiempo (s)']
# columnas del CSV de una calibración THRU
COLUMNAS_CAL = ['f (Hz)', 'X (V)', 'Y (V)', 'R (V)', 'theta (deg)', 'sobrecarga', 'sensibilidad (V)',
                'constante de tiempo (s)']
TIPO_CAL = 'Calibracion THRU del Lock-in (circuito en corto)'

UMBRAL_CAIDA = 0.01          # poca caída de tensión: |1 − V/V_ref| por debajo del 1 %
FACTOR_RS = 100              # aviso antes del barrido: |Zs| y |Z| nominal difieren más de 100 veces
TOL_FRECUENCIA = 1e-6        # frecuencias de la calibración y del barrido «iguales»


class Configuracion:
    """Parámetros de un barrido (los de Configuracion en medir_lockin.py, sin recurso ni carpeta).
    calibracion: Calibracion THRU que se aplica al calcular Z (None = amplitud nominal)."""

    def __init__(self, f_inicio=10.0, f_fin=100e3, puntos=40, logaritmico=True, amplitud=1.0,
                 Rs=10e6, Cp_pF=25.0, Rsrc=50.0, correccion_fase=0.0, tau=0.0, ciclos_tau=10.0,
                 pendiente=24, promedios=3, acople_dc_bajo=F_ACOPLE_DC, autorango=True, sensibilidad=1.0,
                 calibracion=None):
        self.f_inicio, self.f_fin, self.puntos, self.logaritmico = f_inicio, f_fin, int(puntos), logaritmico
        self.amplitud, self.Rs, self.Cp_pF, self.Rsrc = amplitud, Rs, Cp_pF, Rsrc
        self.correccion_fase, self.tau, self.ciclos_tau = correccion_fase, tau, ciclos_tau
        self.pendiente, self.promedios, self.acople_dc_bajo = int(pendiente), int(promedios), acople_dc_bajo
        self.autorango, self.sensibilidad = autorango, sensibilidad
        self.calibracion = calibracion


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


def fila_csv_cal(fila):
    """Punto de una calibración -> fila del CSV de calibración."""
    vals = [fila['f'], fila['X'], fila['Y'], fila['R'], fila['theta'], fila['sobrecarga'], fila['sens'],
            fila['tau']]
    return dict(zip(COLUMNAS_CAL, vals))


def _comprobar_amplitud(li, cfg, log, info):
    """SLVL?: amplitud que tiene puesta el SR830. Avisa si no es la pedida (con 3 decimales, como
    se envía). Ojo: es lo que el instrumento cree que da; un fallo del cable o del Sine Out solo
    se ve midiendo (calibración)."""
    leida = li.amplitud_leida()
    if info is not None:
        info['amplitud_leida'] = leida
    pedida = float(f'{cfg.amplitud:.3f}')
    if abs(leida - pedida) > max(0.01 * pedida, 0.0025):
        log(f'AVISO: se ha pedido SLVL {pedida:.3f} V rms y el SR830 tiene puesto {leida:g} V rms '
            '(SLVL?). Z se calcula con la amplitud pedida salvo que se use una calibración.')
    else:
        log(f'Amplitud del Sine Out (SLVL?): {leida:g} V rms')


def _recorrer(li, cfg, debe_parar, esperar_pausa, al_medir, log, info):
    """Secuencia de comandos de medir() del original (más SLVL?). Para cada frecuencia llama a
    al_medir(n, f, V, sobrecarga, sensibilidad, tau, total). Devuelve 'completo' o 'detenido'."""
    validar(cfg)
    fs = frecuencias(cfg)
    li.sesion()
    log(f'Instrumento: {li.idn}')
    esperas = ESPERA_TAU.get(int(cfg.pendiente), 10)
    motivo = 'completo'
    try:
        li.preparar(cfg.amplitud, cfg.pendiente)
        _comprobar_amplitud(li, cfg, log, info)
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
            al_medir(n, float(f), V, ovl, SENSIBILIDADES[li.sensibilidad()], tau, len(fs))
    finally:
        li.local()
    return motivo


def barrido(li, cfg, debe_parar, esperar_pausa, al_punto, log=print, info=None):
    """Hace el barrido. al_punto(fila) tras cada punto. Devuelve 'completo' o 'detenido'.
    info (dict opcional) recibe 'amplitud_leida' (SLVL?)."""
    validar(cfg)
    cal = cfg.calibracion
    if cal is not None:
        motivo = cal.frecuencias_distintas(frecuencias(cfg))
        if motivo:
            raise ValueError(f'La calibración {cal.nombre} no se puede aplicar: {motivo}')

    def al_medir(n, f, V, ovl, sens, tau, total):
        if cal is None:
            Z = complex(Z_desde_V(V, f, cfg.amplitud, cfg.Rs, cfg.Cp_pF, cfg.Rsrc, cfg.correccion_fase))
            zs = complex(Zs(f, cfg.Rs, cfg.Cp_pF))
            V_ref = cfg.amplitud * zs / (zs + cfg.Rsrc)
        else:
            V_ref = complex(cal.V[n])
            Z = complex(Z_desde_V_calibrada(V, V_ref, f, cfg.Rs, cfg.Cp_pF, cfg.Rsrc))
        poca = bool(V_ref != 0 and abs(1 - V / V_ref) < UMBRAL_CAIDA)
        fila = dict(f=f, X=V.real, Y=V.imag, R=abs(V), theta=math.degrees(math.atan2(V.imag, V.real)),
                    Z=Z, sobrecarga=int(ovl), poca_caida=poca, sens=sens, tau=tau, n=n + 1, total=total)
        log(f'{n + 1:3d}/{total}  f = {f:10.4g} Hz   |Z| = {abs(Z):11.5g} Ω   '
            f'θ = {math.degrees(math.atan2(Z.imag, Z.real)):7.2f}°' + ('   SOBRECARGA' if ovl else '')
            + ('   POCA CAÍDA' if poca else ''))
        al_punto(fila)

    return _recorrer(li, cfg, debe_parar, esperar_pausa, al_medir, log, info)


def calibrar(li, cfg, debe_parar, esperar_pausa, al_punto, log=print, info=None):
    """Barrido de calibración THRU, con el circuito sustituido por un corto (Sine Out directo a A,
    con la Rs puesta). Misma secuencia de comandos que barrido(). al_punto(fila) recibe f, X, Y,
    R, theta, sobrecarga, sens, tau, n y total. Devuelve 'completo' o 'detenido'."""
    def al_medir(n, f, V, ovl, sens, tau, total):
        fila = dict(f=f, X=V.real, Y=V.imag, R=abs(V), theta=math.degrees(math.atan2(V.imag, V.real)),
                    sobrecarga=int(ovl), sens=sens, tau=tau, n=n + 1, total=total)
        log(f'{n + 1:3d}/{total}  f = {f:10.4g} Hz   |V| = {abs(V):11.5g} V   θ = {fila["theta"]:7.2f}°'
            + ('   SOBRECARGA' if ovl else ''))
        al_punto(fila)

    return _recorrer(li, cfg, debe_parar, esperar_pausa, al_medir, log, info)


def aviso_sobrecarga(n_ovl, n):
    return (f'AVISO: {n_ovl} de {n} puntos con SOBRECARGA: esos datos no son válidos. '
            'Baja la amplitud del Sine Out (la entrada A admite como mucho ~1 V rms), pon una Rs '
            'a masa del orden de |Z| o, con escala fija, elige una sensibilidad mayor.')


def aviso_poca_caida(n_poca, n):
    return (f'AVISO: {n_poca} de {n} puntos con POCA CAÍDA DE TENSIÓN en el circuito (menos del '
            f'{UMBRAL_CAIDA:.0%} de la señal): su Z tiene mucho error. No es una sobrecarga del SR830: '
            'la Rs a masa es mucho mayor que |Z|. Pon una Rs del orden de |Z|.')


def texto_barrido(cfg, n_medidos=None):
    """'10 - 100000, 40 de 40 puntos, log' (sin 'x de' mientras no se sabe cuántos se han medido)."""
    puntos = f'{cfg.puntos} puntos' if n_medidos is None else f'{n_medidos} de {cfg.puntos} puntos'
    return f'{cfg.f_inicio:g} - {cfg.f_fin:g}, {puntos}, {"log" if cfg.logaritmico else "lineal"}'


def parametros(cfg, circuito, idn, modo, R_nom=None, C_nom=None, n_medidos=None):
    """Claves y textos de _parametros.txt de medir_lockin.py (las lee analizar_csv_7600.py)."""
    cal = cfg.calibracion
    p = {
        'Programa': 'medir_lockin.py (app TFG)',
        'Instrumento': idn,
        'Circuito': circuito,
        'Modo': modo,
        'Amplitud Sine Out (V rms)': f'{cfg.amplitud:g}',
        'Rs (ohm)': f'{cfg.Rs:g}',
        'Capacidad parasita en Rs (pF)': f'{cfg.Cp_pF:g}',
        'Rsrc (ohm)': f'{cfg.Rsrc:g}',
        # con calibración no se aplica (la fase ya va en V_cal)
        'Correccion de fase aplicada a Z (deg)': f'{0 if cal is not None else cfg.correccion_fase:g}',
        'Barrido (Hz)': texto_barrido(cfg, n_medidos),
        'Constante de tiempo': f'{"automatica" if cfg.tau <= 0 else f"{cfg.tau:g} s"}, '
                               f'pendiente {cfg.pendiente} dB/oct, {cfg.promedios} promedios',
        'Sensibilidad': ('automatica en cada punto' if cfg.autorango else f'fija {cfg.sensibilidad:g} V'),
    }
    if R_nom is not None:
        p['R nominal (ohm)'] = f'{R_nom:g}'
    if C_nom is not None:
        p['C nominal (F)'] = f'{C_nom:g}'
    if cal is not None:
        p['Calibracion THRU'] = cal.ruta or cal.nombre
        p['Formula de Z'] = 'Z = (Zs + Rsrc)(V_cal/V - 1), V_cal = tension en A con el circuito en corto'
    return p


# ==============================================================================
# AVISO DE Rs
# ==============================================================================

_COMPONENTES = {'R': ('R',), 'C': ('C',), 'RC serie': ('R', 'C'), 'RC paralelo': ('R', 'C')}


def comprobar_rs(cfg, tipo, nominales):
    """Antes de un barrido: compara |Zs| = |Rs ∥ Cp| con |Z| nominal del circuito en todas las
    frecuencias. Devuelve un texto de aviso si en alguna difieren más de FACTOR_RS veces, o None
    (también si el circuito es «Otro» o le faltan valores nominales)."""
    if tipo not in CIRCUITOS or any(not nominales.get(k) or nominales[k] <= 0 for k in _COMPONENTES[tipo]):
        return None
    fs = frecuencias(cfg)
    zn = np.abs(Z_dut_nominal(tipo, fs, nominales.get('R', 0.0), nominales.get('C', 0.0)))
    zs = np.abs(Zs(fs, cfg.Rs, cfg.Cp_pF))
    r = zs / zn
    partes = []
    for mask, k, texto in ((r > FACTOR_RS, r, 'mucho MAYOR que |Z| (casi no cae tensión en el circuito)'),
                           (r < 1 / FACTOR_RS, 1 / r, 'mucho MENOR que |Z| (casi toda la tensión cae en el '
                                                      'circuito y en A llega muy poca)')):
        if mask.any():
            partes.append(f'· Entre {fs[mask].min():g} Hz y {fs[mask].max():g} Hz, |Zs| es {texto}: '
                          f'hasta {k[mask].max():.0f} veces.')
    if not partes:
        return None
    sugerida = float(f'{10 ** np.mean(np.log10(zn)):.2g}')
    return (f'Rs a masa = {formato_si(cfg.Rs, "Ω")} (Zs = Rs ∥ {cfg.Cp_pF:g} pF) y |Z| nominal del '
            f'circuito entre {formato_si(zn.min(), "Ω")} y {formato_si(zn.max(), "Ω")}.\n'
            + '\n'.join(partes)
            + f'\nCon más de {FACTOR_RS} veces de diferencia la Z del circuito sale con mucho error. '
              f'Pon una Rs del orden de |Z|, por ejemplo {texto_numero(sugerida)}Ω.')


# ==============================================================================
# CALIBRACIÓN THRU: fichero, lectura y comprobaciones
# ==============================================================================

def parametros_calibracion(cfg, idn, modo):
    """Metadatos del CSV de una calibración (con lo necesario para comprobar que encaja)."""
    return {
        'Tipo': TIPO_CAL,
        'Programa': 'app TFG',
        'Instrumento': idn,
        'Modo': modo,
        'Montaje': 'Sine Out -- corto -- entrada A, con la Rs a masa puesta',
        'Amplitud Sine Out (V rms)': f'{cfg.amplitud:.10g}',
        'Rs (ohm)': f'{cfg.Rs:.10g}',
        'Capacidad parasita en Rs (pF)': f'{cfg.Cp_pF:.10g}',
        'Rsrc (ohm)': f'{cfg.Rsrc:.10g}',
        'f inicio (Hz)': f'{cfg.f_inicio:.10g}',
        'f fin (Hz)': f'{cfg.f_fin:.10g}',
        'Puntos del barrido': cfg.puntos,
        'Escala': 'log' if cfg.logaritmico else 'lineal',
        'Barrido (Hz)': texto_barrido(cfg),
        'Constante de tiempo': f'{"automatica" if cfg.tau <= 0 else f"{cfg.tau:g} s"}, '
                               f'pendiente {cfg.pendiente} dB/oct, {cfg.promedios} promedios',
        'Sensibilidad': ('automatica en cada punto' if cfg.autorango else f'fija {cfg.sensibilidad:g} V'),
    }


class Calibracion:
    """Tensiones en la entrada A con el circuito en corto, una por frecuencia del barrido."""

    def __init__(self, f, V, metadatos, sobrecarga=None, ruta=''):
        self.f = np.asarray(f, dtype=float)
        self.V = np.asarray(V, dtype=complex)
        self.meta = dict(metadatos)
        self.sobrecarga = (np.zeros(len(self.f), dtype=bool) if sobrecarga is None
                           else np.asarray(sobrecarga, dtype=bool))
        self.ruta = ruta

    @property
    def nombre(self):
        return os.path.basename(self.ruta) if self.ruta else 'calibración'

    def _num(self, clave):
        try:
            return float(self.meta[clave])
        except (KeyError, ValueError):
            return None

    def texto_barrido(self):
        return (f'{self.meta.get("f inicio (Hz)", "?")} - {self.meta.get("f fin (Hz)", "?")} Hz, '
                f'{len(self.f)} puntos, {self.meta.get("Escala", "?")}')

    def frecuencias_distintas(self, fs):
        """None si la calibración tiene exactamente las frecuencias fs; si no, el motivo."""
        fs = np.asarray(fs, dtype=float)
        if len(fs) != len(self.f):
            return (f'tiene {len(self.f)} puntos ({self.texto_barrido()}) y el barrido {len(fs)}. '
                    'Hay que calibrar con el mismo barrido (f inicio, f fin, puntos y escala).')
        if not np.allclose(self.f, fs, rtol=TOL_FRECUENCIA, atol=0):
            return (f'sus frecuencias ({self.texto_barrido()}) no son las del barrido. '
                    'Hay que calibrar con el mismo barrido (f inicio, f fin, puntos y escala).')
        return None

    def problemas(self, cfg):
        """(graves, leves) para medir con cfg. Graves: no se puede aplicar. Leves: se puede, pero
        Z tendrá más error (distinto montaje, puntos con sobrecarga...)."""
        graves, leves = [], []
        motivo = self.frecuencias_distintas(frecuencias(cfg))
        if motivo:
            graves.append('La calibración ' + motivo)
        for clave, valor, unidad in (('Amplitud Sine Out (V rms)', cfg.amplitud, 'V rms'),
                                     ('Rs (ohm)', cfg.Rs, 'Ω'),
                                     ('Capacidad parasita en Rs (pF)', cfg.Cp_pF, 'pF'),
                                     ('Rsrc (ohm)', cfg.Rsrc, 'Ω')):
            c = self._num(clave)
            if c is None:
                leves.append(f'La calibración no indica «{clave}».')
            elif not math.isclose(c, valor, rel_tol=1e-6, abs_tol=1e-12):
                leves.append(f'{clave.split(" (")[0]}: calibración {c:g} {unidad}, ahora {valor:g} {unidad}.')
        n_ovl = int(self.sobrecarga.sum())
        if n_ovl:
            leves.append(f'{n_ovl} puntos de la calibración tuvieron sobrecarga.')
        if np.any(np.abs(self.V) == 0):
            graves.append('La calibración tiene puntos con tensión 0 (¿estaba conectado el corto?).')
        return graves, leves

    def resumen(self):
        """Texto para después de calibrar: cuánto llega a A frente a lo esperado sin pérdidas."""
        amp, rs, cp, rsrc = (self._num(k) for k in ('Amplitud Sine Out (V rms)', 'Rs (ohm)',
                                                     'Capacidad parasita en Rs (pF)', 'Rsrc (ohm)'))
        if None in (amp, rs, cp, rsrc) or not len(self.f):
            return ''
        zs = Zs(self.f, rs, cp)
        esperada = np.abs(amp * zs / (zs + rsrc))
        rel = np.abs(self.V) / esperada
        fase = np.degrees(np.angle(self.V / (amp * zs / (zs + rsrc))))
        texto = (f'|V_cal| / |V esperada| entre {rel.min():.3f} y {rel.max():.3f}; '
                 f'desfase entre {fase.min():+.2f}° y {fase.max():+.2f}°.')
        if rel.min() < 0.9 or rel.max() > 1.1:
            texto += ('\nLa tensión en A con el corto se aleja más de un 10 % de la esperada: revisa el '
                      'Sine Out, el cable y la Rs. La calibración lo corrige en el cálculo de Z, pero '
                      'conviene saber de dónde viene.')
        return texto


def leer_calibracion(ruta):
    """Lee un CSV escrito con parametros_calibracion() y fila_csv_cal(). ValueError si no lo es."""
    meta, filas, cab = {}, [], None
    try:
        with open(ruta, encoding='utf-8-sig') as fh:
            for linea in fh:
                t = linea.strip()
                if not t:
                    continue
                if t.startswith('#'):
                    k, _, v = t[1:].partition(':')
                    meta[k.strip()] = v.strip()
                elif cab is None:
                    cab = [c.strip() for c in t.split(';')]
                else:
                    filas.append([float(x) for x in t.split(';')])
    except OSError as e:
        raise ValueError(f'No se puede leer la calibración {ruta}: {e}') from None
    except ValueError:
        raise ValueError(f'{os.path.basename(ruta)}: hay datos que no son números.') from None
    if meta.get('Tipo') != TIPO_CAL:
        raise ValueError(f'{os.path.basename(ruta)} no es un fichero de calibración THRU del Lock-in.')
    if cab is None or not filas:
        raise ValueError(f'{os.path.basename(ruta)} no tiene puntos medidos.')
    i = {c: k for k, c in enumerate(cab)}
    a = np.array(filas, dtype=float)
    return Calibracion(a[:, i['f (Hz)']], a[:, i['X (V)']] + 1j * a[:, i['Y (V)']], meta,
                       a[:, i['sobrecarga']] > 0, ruta=ruta)

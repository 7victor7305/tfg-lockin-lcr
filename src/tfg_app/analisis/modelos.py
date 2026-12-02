# -*- coding: utf-8 -*-
"""
Copiado sin cambios de hub\\modelos.py (se ajustará cuando haga falta).

Modelos del hub: impedancia de circuitos R, RC y RLC, modelo dieléctrico (Debye, Cole-Cole,
Davidson-Cole, Havriliak-Negami) y capacidad de electrodos interdigitados.

Referencias de las fórmulas de los electrodos interdigitados:

  [O95]  W. Olthuis, W. Streekstra y P. Bergveld, «Theoretical and experimental determination of
         cell constants of planar-interdigitated electrolyte conductivity sensors», Sensors and
         Actuators B 24-25, 252-256 (1995).
  [ID04] R. Igreja y C. J. Dias, «Analytical evaluation of the interdigital electrodes capacitance
         for a multi-layered structure», Sensors and Actuators A 112, 291-301 (2004).

OJO: las fórmulas de [O95] e [ID04] están escritas a partir de fuentes secundarias que las citan
(no del PDF original, que aún no está en la bibliografía). Las dos coinciden entre sí en el caso
común (ver prueba en comprobar_coherencia), pero conviene cotejarlas con los artículos antes de
usarlas en la memoria. Solo está el caso de medios semiinfinitos: la versión de [ID04] para capas
de espesor finito NO está implementada. El espesor del oro no entra en ninguno de los dos modelos
(suponen electrodos de espesor nulo).
"""
import numpy as np
from scipy.special import ellipk

EPS0 = 8.8541878128e-12        # F/m

# ==============================================================================
# CIRCUITOS
# ==============================================================================
CIRCUITOS = {
    'R': ('R',),
    'RC serie': ('R', 'C'),
    'RC paralelo': ('R', 'C'),
    'RLC serie': ('R', 'L', 'C'),
    'RLC paralelo': ('R', 'L', 'C'),
    'RLC paralelo con R de la bobina': ('R', 'L', 'C', 'RL'),
}
UNIDADES = {'R': 'Ω', 'L': 'H', 'C': 'F', 'RL': 'Ω'}


def Z_circuito(modelo, f, p):
    """Impedancia compleja del circuito a las frecuencias f (Hz). p = {'R': Ω, 'L': H, 'C': F}."""
    w = 2 * np.pi * np.asarray(f, dtype=float)
    if modelo == 'R':
        return p['R'] + 0j * w
    if modelo == 'RC serie':
        return p['R'] + 1 / (1j * w * p['C'])
    if modelo == 'RC paralelo':
        return 1 / (1 / p['R'] + 1j * w * p['C'])
    if modelo == 'RLC serie':
        return p['R'] + 1j * w * p['L'] + 1 / (1j * w * p['C'])
    if modelo == 'RLC paralelo':
        return 1 / (1 / p['R'] + 1j * w * p['C'] + 1 / (1j * w * p['L']))
    if modelo == 'RLC paralelo con R de la bobina':     # R || C || (RL + jwL): bobina real
        return 1 / (1 / p['R'] + 1j * w * p['C'] + 1 / (p['RL'] + 1j * w * p['L']))
    raise ValueError(f'modelo desconocido: {modelo}')


# ==============================================================================
# DIELÉCTRICO
# ==============================================================================

def permitividad(f, eps_s, eps_inf, tau, alfa=0.0, beta=1.0, sigma=0.0):
    """Permitividad relativa compleja ε*(f) = ε' − jε'' (Havriliak-Negami con conducción):

        ε* = ε∞ + (εs − ε∞) / [1 + (jωτ)^(1−α)]^β − jσ/(ε0 ω)

    α = 0, β = 1: Debye.   0 < α < 1, β = 1: Cole-Cole.   α = 0, 0 < β < 1: Davidson-Cole.
    tau en s, sigma en S/m."""
    w = 2 * np.pi * np.asarray(f, dtype=float)
    eps = eps_inf + (eps_s - eps_inf) / (1 + (1j * w * tau) ** (1 - alfa)) ** beta
    return eps - 1j * sigma / (EPS0 * w)


def Z_dielectrico(f, C0, eps, C_par=0.0):
    """Impedancia de una celda de capacidad geométrica C0 (en vacío, F) llena del dieléctrico,
    con una capacidad parásita C_par en paralelo:  Z = 1 / [jω (C0 ε* + C_par)]."""
    w = 2 * np.pi * np.asarray(f, dtype=float)
    return 1 / (1j * w * (C0 * np.asarray(eps) + C_par))


# ==============================================================================
# ELECTRODOS INTERDIGITADOS
# ==============================================================================

def _K(k):
    return ellipk(k * k)            # scipy usa el parámetro m = k²


def geometria_olthuis(N, L, w, s):
    """Modelo de Olthuis et al. [O95]. N dedos en total, longitud L, anchura w y separación s (m).

    Devuelve (G, kappa): factor geométrico G (m) y constante de celda kappa = 1/G (m⁻¹) para UN
    semiespacio (el medio que está encima de los electrodos):

        k = cos(π/2 · w/(s+w))        kappa = 2/((N−1) L) · K(k)/K(√(1−k²))

    La capacidad que aporta un medio de permitividad εr en ese semiespacio es C = ε0 εr G."""
    k = np.cos(np.pi / 2 * w / (s + w))
    kappa = 2 / ((N - 1) * L) * _K(k) / _K(np.sqrt(1 - k * k))
    return 1 / kappa, kappa


def geometria_igreja(N, L, w, s):
    """Modelo de Igreja y Dias [ID04] para capas semiinfinitas. Como el de Olthuis, pero trata
    aparte los dos dedos de los extremos (para N > 3):

        η = w/(w+s)    k_I = sen(πη/2)    k_E = 2√η/(1+η)
        C_I = ε0 εr L K(k_I)/K(k_I')     C_E = ε0 εr L K(k_E)/K(k_E')
        C = (N−3) C_I/2 + 2 C_I C_E/(C_I + C_E)

    Devuelve (G, kappa) de UN semiespacio, con C = ε0 εr G."""
    eta = w / (w + s)
    kI, kE = np.sin(np.pi * eta / 2), 2 * np.sqrt(eta) / (1 + eta)
    gI = L * _K(kI) / _K(np.sqrt(1 - kI * kI))
    gE = L * _K(kE) / _K(np.sqrt(1 - kE * kE))
    G = gE / 2 if N == 2 else (N - 3) * gI / 2 + 2 * gI * gE / (gI + gE)
    return G, 1 / G


MODELOS_IDE = {'Olthuis et al. (1995)': geometria_olthuis, 'Igreja y Dias (2004)': geometria_igreja}
CITAS_IDE = {
    'Olthuis et al. (1995)': 'W. Olthuis, W. Streekstra y P. Bergveld, «Theoretical and experimental determination '
                             'of cell constants of planar-interdigitated electrolyte conductivity sensors», '
                             'Sensors and Actuators B: Chemical 24-25, 252–256 (1995).',
    'Igreja y Dias (2004)': 'R. Igreja y C. J. Dias, «Analytical evaluation of the interdigital electrodes '
                            'capacitance for a multi-layered structure», Sensors and Actuators A: Physical 112, '
                            '291–301 (2004). https://doi.org/10.1016/j.sna.2004.01.040',
}


def permitividad_desde_capacidad(C, G, eps_sustrato=None, C_par=0.0, C_aire=None, u_C=None):
    """Permitividad efectiva de la muestra que cubre los electrodos (medio semiinfinito).

    Método absoluto (C_aire = None):   C = C_par + ε0 (ε_muestra + ε_sustrato) G
    Método diferencial (con C_aire):   C − C_aire = ε0 (ε_muestra − 1) G
        (no necesita ε del sustrato ni la capacidad parásita, que se cancelan en la resta)

    Devuelve (ε, u_ε): u_ε solo propaga la incertidumbre de C (u_C), no la de la geometría."""
    if C_aire is not None:
        eps = 1 + (C - C_aire) / (EPS0 * G)
    else:
        eps = (C - C_par) / (EPS0 * G) - (eps_sustrato or 0.0)
    return eps, (u_C / (EPS0 * G) if u_C else None)


def comprobar_coherencia():
    """Los dos modelos deben coincidir en los dedos interiores, y con w = s debe salir K(k)/K(k') = 1."""
    G, kappa = geometria_olthuis(101, 1e-3, 10e-6, 10e-6)
    assert abs(kappa - 2 / (100 * 1e-3)) < 1e-9 * kappa
    Go, _ = geometria_olthuis(1001, 1e-3, 5e-6, 15e-6)
    Gi, _ = geometria_igreja(1001, 1e-3, 5e-6, 15e-6)
    assert abs(Go / Gi - 1) < 5e-3, (Go, Gi)
    return True


# ==============================================================================
# COMPARACIONES
# ==============================================================================

def desviacion(valor, referencia):
    """Desviación relativa en % (None si no se puede calcular)."""
    if valor is None or not referencia:
        return None
    return 100 * (valor / referencia - 1)


UMBRAL_VERDE, UMBRAL_AMBAR = 2.0, 3.0


def compatibilidad(valor, u, referencia, u_ref):
    """Compara dos valores con sus incertidumbres. Devuelve (diferencia, z, color):

        z = |valor − referencia| / √(u² + u_ref²)

    color: 'verde' (z ≤ 2), 'ambar' (2 < z ≤ 3), 'rojo' (z > 3) o 'gris' si no hay ninguna
    incertidumbre con la que calcular z. Si solo hay una, se usa esa y se avisa con 'z*'."""
    if valor is None or referencia is None:
        return None, None, 'gris'
    dif = valor - referencia
    s2 = (u or 0.0) ** 2 + (u_ref or 0.0) ** 2
    if s2 <= 0:
        return dif, None, 'gris'
    z = abs(dif) / np.sqrt(s2)
    return dif, float(z), 'verde' if z <= UMBRAL_VERDE else ('ambar' if z <= UMBRAL_AMBAR else 'rojo')

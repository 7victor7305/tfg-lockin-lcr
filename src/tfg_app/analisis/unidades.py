# -*- coding: utf-8 -*-
"""
Copiado sin cambios de hub\\unidades.py (se ajustará cuando haga falta).

Números con unidades: lectura tolerante ('1.3077 kΩ', '94,5 nF', '887.6457 pF', '1 MHz',
'2.5 µS/cm', '0.14 cm-1') y escritura con prefijos del SI.
"""
import math
import re

PREFIJOS = {'f': 1e-15, 'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'μ': 1e-6, 'm': 1e-3,
            'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9, 'T': 1e12}

# unidad escrita (en minúsculas) -> (unidad base, factor a la base)
_BASES = {
    'ω': ('Ω', 1), 'ohm': ('Ω', 1), 'ohms': ('Ω', 1), 'ohmio': ('Ω', 1), 'ohmios': ('Ω', 1),
    'f': ('F', 1), 'h': ('H', 1), 'hz': ('Hz', 1), 's': ('s', 1), 'v': ('V', 1), 'a': ('A', 1),
    'k': ('K', 1), '°c': ('°C', 1), 'ºc': ('°C', 1), '°': ('°', 1), 'deg': ('°', 1), '%': ('%', 1),
    's/m': ('S/m', 1), 's/cm': ('S/m', 100.0), 'm-1': ('m⁻¹', 1), 'cm-1': ('m⁻¹', 100.0),
    '1/m': ('m⁻¹', 1), '1/cm': ('m⁻¹', 100.0), 'm': ('m', 1), 'pa·s': ('Pa·s', 1), 'pa s': ('Pa·s', 1),
    'cp': ('Pa·s', 1e-3), 'rad/s': ('rad/s', 1), '': ('', 1),
}
_EXACTAS = {'S': ('S', 1)}                      # distingue siemens (S) de segundos (s)

_NUM = r'[-+−]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][-+−]?\d+)?'


def a_float(texto):
    """'94,5' / '1.3e-3' / '−2' -> float (None si no es un número)."""
    t = str(texto).strip().replace('−', '-').replace(' ', '')
    if t.count(',') == 1 and '.' not in t:
        t = t.replace(',', '.')
    try:
        return float(t)
    except ValueError:
        return None


def _normalizar(u):
    u = u.strip().replace('⁻¹', '-1').replace('^-1', '-1').replace('\u2126', 'Ω')
    return u.replace('Ohm', 'ohm').replace('OHM', 'ohm')


def _base(u):
    if u in _EXACTAS:
        return _EXACTAS[u]
    return _BASES.get(u.lower())


def factor_unidad(unidad):
    """'kΩ' -> ('Ω', 1e3); 'nF' -> ('F', 1e-9); 'µS/cm' -> ('S/m', 1e-4). Desconocida -> (tal cual, 1)."""
    u = _normalizar(unidad or '')
    b = _base(u)                                     # la unidad entera, sin prefijo ('Hz', 'm', 'cm-1')
    if b is None and len(u) > 1 and u[0] in PREFIJOS:
        b = _base(u[1:])
        if b is not None:
            return b[0], b[1] * PREFIJOS[u[0]]
    return b if b is not None else (u, 1.0)


_VALOR_UNIDAD = re.compile(rf'^\s*({_NUM})\s*([^\s±]*(?:\s?[^\s±\d][^\s±]*)?)\s*$')


def leer(texto):
    """'1.3077 kΩ' -> (1307.7, 'Ω'). Devuelve (None, '') si no empieza por un número."""
    m = _VALOR_UNIDAD.match(str(texto))
    if not m:
        return None, ''
    v = a_float(m.group(1))
    if v is None:
        return None, ''
    base, f = factor_unidad(m.group(2))
    return v * f, base


def leer_con_incertidumbre(texto):
    """'1.3077 kΩ  ± 8.0158 Ω' -> (1307.7, 8.0158, 'Ω'). La incertidumbre es None si no hay '±'."""
    partes = re.split(r'±|\+/-|\+-', str(texto), maxsplit=1)
    v, base = leer(partes[0])
    if v is None:
        return None, None, ''
    u = None
    if len(partes) == 2:
        u, base_u = leer(partes[1])
        if u is not None and not base_u:              # '± 0.5' sin unidad: la misma que el valor
            _, f = factor_unidad(partes[0].split()[-1]) if len(partes[0].split()) > 1 else ('', 1.0)
            u *= f
    return v, u, base


def formato(valor, unidad='', cifras=4):
    """1.5e-9, 'F' -> '1.500 nF'. Las unidades compuestas o vacías se escriben sin prefijo."""
    if valor is None or not math.isfinite(valor):
        return '—'
    if unidad not in ('Ω', 'F', 'H', 'Hz', 's', 'V', 'A', 'm') or valor == 0:
        return f'{valor:.{cifras + 1}g} {unidad}'.strip()
    for fac, p in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1, ''), (1e-3, 'm'), (1e-6, 'µ'),
                   (1e-9, 'n'), (1e-12, 'p'), (1e-15, 'f')):
        if abs(valor) >= fac:
            return f'{valor / fac:.{cifras}g} {p}{unidad}'
    return f'{valor:.{cifras}g} {unidad}'


def formato_con_incertidumbre(valor, u, unidad=''):
    """(9.45176e-08, 8.9e-10, 'F') -> '94.52 ± 0.89 nF': el mismo prefijo y dos cifras en la incertidumbre."""
    if valor is None or not math.isfinite(valor):
        return '—'
    if u is None or not math.isfinite(u) or u <= 0:
        return formato(valor, unidad)
    fac, pref = 1.0, ''
    if unidad in ('Ω', 'F', 'H', 'Hz', 's', 'V', 'A', 'm') and valor != 0:
        for fac, pref in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1, ''), (1e-3, 'm'), (1e-6, 'µ'),
                          (1e-9, 'n'), (1e-12, 'p'), (1e-15, 'f')):
            if abs(valor) >= fac:
                break
    v, e = valor / fac, u / fac
    decimales = max(0, 1 - int(math.floor(math.log10(e))))
    if decimales > 9 or abs(v) >= 1e6:
        return f'{v:.5g} ± {e:.2g} {pref}{unidad}'.strip()
    return f'{v:.{decimales}f} ± {e:.{decimales}f} {pref}{unidad}'.strip()

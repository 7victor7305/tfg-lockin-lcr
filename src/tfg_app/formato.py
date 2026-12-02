# -*- coding: utf-8 -*-
"""
Números con prefijos SI, como en los formularios de los scripts originales:

    leer_numero('1k') -> 1000.0      leer_numero('100n') -> 1e-07     leer_numero('2,2u') -> 2.2e-06
    texto_numero(1e-07) -> '100n'    formato_si(1.5e-9, 'F') -> '1.5000 nF'

Ojo: 'm' es mili y 'M' es mega (igual que en los scripts originales).
"""
import math

PREFIJOS = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'µ': 1e-6, 'μ': 1e-6, 'm': 1e-3,
            'k': 1e3, 'K': 1e3, 'M': 1e6, 'G': 1e9}
_PARA_ESCRIBIR = [(1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1, ''), (1e-3, 'm'), (1e-6, 'u'),
                  (1e-9, 'n'), (1e-12, 'p')]


def leer_numero(texto, defecto=None):
    """Número escrito con coma o punto decimal y prefijo SI opcional.
    Vacío -> defecto (o ValueError si no hay defecto)."""
    t = str(texto).strip().replace(',', '.').replace(' ', '')
    if not t:
        if defecto is None:
            raise ValueError('Falta un valor obligatorio.')
        return defecto
    try:
        if t[-1] in PREFIJOS:
            return float(t[:-1]) * PREFIJOS[t[-1]]
        return float(t)
    except ValueError:
        raise ValueError(f'«{texto}» no es un número válido (ejemplos: 1000, 1k, 100n, 2,2u).') from None


def texto_numero(valor):
    """Escribe un número de forma compacta con prefijo SI (para rellenar formularios)."""
    if valor == 0 or not math.isfinite(valor):
        return f'{valor:g}'
    for fac, p in _PARA_ESCRIBIR:
        if abs(valor) >= fac * 0.9999999:
            return f'{valor / fac:.6g}{p}'
    return f'{valor:g}'


def formato_si(valor, unidad=''):
    """1.5e-9, 'F' -> '1.5000 nF' (mismo formato que analisis.formato_si de los scripts)."""
    if valor is None or not math.isfinite(valor):
        return f'nan {unidad}'.strip()
    if valor == 0:
        return f'0 {unidad}'.strip()
    if unidad in ('', '°'):
        return f'{valor:.5g} {unidad}'.strip()
    pref = [(1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1, ''), (1e-3, 'm'), (1e-6, 'µ'),
            (1e-9, 'n'), (1e-12, 'p'), (1e-15, 'f')]
    for fac, p in pref:
        if abs(valor) >= fac:
            return f'{valor / fac:.4f} {p}{unidad}'
    return f'{valor:.4e} {unidad}'

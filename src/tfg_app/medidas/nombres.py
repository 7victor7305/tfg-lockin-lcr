# -*- coding: utf-8 -*-
"""
Dónde y con qué nombre se guarda cada medida.

    <carpeta de datos>\\<instrumento>\\<circuito>\\<circuito>_<valores nominales>.csv

    p. ej.  F:\\TFG\\LCR meter\\RC-serie\\RC-serie_R1k_C100n.csv
            F:\\TFG\\Lock IN\\RC-paralelo\\RC-paralelo_R10k_C10n.csv

El nombre de la carpeta del circuito es el mismo que ya usan los scripts ('RC serie' -> 'RC-serie').
Los valores se escriben con prefijo SI y coma decimal (2,2k). Si ya existe una medida con ese
nombre no se sobrescribe: se añade _2, _3...
"""
import os

from ..formato import texto_numero

# símbolos que Windows no admite en nombres de fichero
_PROHIBIDOS = '\\/:*?"<>|'


def limpiar(texto):
    """Texto apto para un nombre de fichero o carpeta (espacios -> '-')."""
    t = ''.join('-' if c in _PROHIBIDOS else c for c in str(texto).strip())
    t = '-'.join(t.split())
    return t.strip('. ') or 'medida'


def texto_valor(valor):
    """1e3 -> '1k', 2.2e-9 -> '2,2n', 1e-5 -> '10u'."""
    return texto_numero(float(valor)).replace('.', ',')


def nombre_medida(circuito, nominales):
    """'RC serie', {'R': 1e3, 'C': 1e-7} -> 'RC-serie_R1k_C100n'."""
    partes = [limpiar(circuito)]
    for clave, valor in nominales.items():
        if valor is not None:
            partes.append(f'{limpiar(clave)}{texto_valor(valor)}')
    return '_'.join(partes)


def existe(base):
    return any(os.path.exists(base + ext) for ext in ('.csv', '_parametros.txt', '.xlsx', '.png'))


def ruta_libre(carpeta, nombre):
    """Ruta base (sin extensión) que no pisa ninguna medida anterior."""
    base = os.path.join(carpeta, nombre)
    n = 2
    while existe(base):
        base = os.path.join(carpeta, f'{nombre}_{n}')
        n += 1
    return base


def ruta_medida(carpeta_instrumento, circuito, nominales, crear=True):
    """Ruta base (sin extensión) para una medida nueva: carpeta del circuito + nombre libre."""
    carpeta = os.path.join(carpeta_instrumento, limpiar(circuito))
    if crear:
        os.makedirs(carpeta, exist_ok=True)
    return ruta_libre(carpeta, nombre_medida(circuito, nominales))

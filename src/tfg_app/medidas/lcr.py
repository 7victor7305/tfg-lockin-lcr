# -*- coding: utf-8 -*-
"""
Bucles de medida del IET 7600 Plus (sin interfaz gráfica).

Reproducen interfaz_lcr.py (_trabajo_puntual y _trabajo_barrido) con los mismos comandos, pausas
y orden:  configurar(...)  y, en cada punto,  fijar_frecuencia / fijar_nivel  ->  medir().

Lo único añadido es la PAUSA, que solo actúa entre dos puntos (nunca a mitad de una medida) y no
envía nada al instrumento.
"""
import time

import numpy as np

from ..analisis.impedancia import tabla_desde_medidas
from ..instrumentos.lcr7600 import F_MAX_HZ, F_MIN_HZ, lista_barrido, nombre

__all__ = ['lista_barrido', 'validar_barrido', 'medida_puntual', 'barrido', 'fila_de_medida']


def validar_barrido(variable, inicio, fin, logaritmica):
    """Mismas comprobaciones que interfaz_lcr.py. Devuelve '' si es válido o el motivo."""
    if variable == 'f' and not (F_MIN_HZ <= min(inicio, fin) and max(inicio, fin) <= F_MAX_HZ):
        return 'El 7600 Plus mide de 10 Hz a 2 MHz'
    if logaritmica and min(inicio, fin) <= 0:
        return 'La escala logarítmica necesita valores > 0'
    return ''


def fila_de_medida(m):
    """Una medida -> fila del CSV con las mismas columnas que los scripts originales."""
    return {k: float(np.asarray(v)[0]) for k, v in tabla_desde_medidas([m]).items()}


def medida_puntual(lcr, ajustes, continua, debe_parar, al_punto):
    """Como _trabajo_puntual: configura y mide una vez (o sin parar hasta debe_parar())."""
    lcr.configurar(**ajustes)
    while True:
        m = lcr.medir()
        al_punto(m)
        if not continua or debe_parar():
            break


def barrido(lcr, ajustes, variable, valores, debe_parar, esperar_pausa, al_punto, log=print):
    """Como _trabajo_barrido. variable: 'f' (frecuencia) o 'nivel' (nivel AC).

    al_punto(i, medida) se llama tras cada punto (ahí se escribe el CSV).
    esperar_pausa() bloquea mientras el usuario tenga la medida en pausa.
    Devuelve 'completo' o 'detenido'."""
    lcr.configurar(**ajustes)
    log(f'Barrido de {"frecuencia" if variable == "f" else "nivel AC"}: {len(valores)} puntos, '
        f'{nombre(ajustes["primario"])} / {ajustes["secundario"]}')
    t0 = time.time()
    for i, v in enumerate(valores):
        esperar_pausa()
        if debe_parar():
            log('Barrido detenido')
            return 'detenido'
        if variable == 'f':
            lcr.fijar_frecuencia(v)
        else:
            lcr.fijar_nivel(v)
        m = lcr.medir()
        al_punto(i, m)
    log(f'Barrido terminado en {time.time() - t0:.1f} s')
    return 'completo'

# -*- coding: utf-8 -*-
"""
Superponer varias medidas (de cualquier formato que lea lectores.py) en las mismas gráficas:
Bode (|Z| y θ), Nyquist y una magnitud a elegir (Rs, Xs, Cs, Cp, Rp, D o Q) frente a f.
"""
import os

import numpy as np

from . import impedancia
from . import lectores

# magnitud de la cuarta gráfica -> (columna de la tabla, etiqueta del eje, factor de escala)
MAGNITUDES = {
    'Cs': ('Cs (F)', 'Cs (nF)', 1e9),
    'Cp': ('Cp (F)', 'Cp (nF)', 1e9),
    'Rs': ('Rs (Ω)', 'Rs (Ω)', 1.0),
    'Xs': ('Xs (Ω)', 'Xs (Ω)', 1.0),
    'Rp': ('Rp (Ω)', 'Rp (Ω)', 1.0),
    'D': ('D ()', 'D = |Rs/Xs|', 1.0),
    'Q': ('Q ()', 'Q = |Xs/Rs|', 1.0),
}


def cargar(ruta):
    """Lee un fichero y devuelve dict(nombre, f, Z, cols) (lanza ValueError si no tiene Z)."""
    datos = lectores.leer_csv_7600(ruta)
    cols = impedancia.tabla_desde_medidas(lectores.a_medidas(datos))
    Z = impedancia.Z_de_tabla(cols)
    if Z is None:
        raise ValueError(f'{os.path.basename(ruta)}: el fichero no tiene una pareja que defina Z.')
    return dict(ruta=ruta, nombre=datos['nombre'], f=np.asarray(cols['f (Hz)']), Z=Z, cols=cols)


def dibujar(fig, medidas, magnitud='Cs', titulo=''):
    """medidas: lista de dicts de cargar() (con 'etiqueta' opcional)."""
    fig.clear()
    ax = fig.subplots(2, 2)
    a_m, a_f, a_n, a_x = ax[0, 0], ax[0, 1], ax[1, 0], ax[1, 1]
    columna, eje, factor = MAGNITUDES[magnitud]
    todos = []
    for i, m in enumerate(medidas):
        color = f'C{i % 10}'
        et = m.get('etiqueta') or m['nombre']
        f, Z = m['f'], m['Z']
        a_m.loglog(f, np.abs(Z), 'o-', ms=3, lw=0.9, color=color, label=et)
        a_f.semilogx(f, np.degrees(np.angle(Z)), 'o-', ms=3, lw=0.9, color=color)
        a_n.plot(Z.real, -Z.imag, 'o-', ms=3, lw=0.9, color=color)
        y = np.asarray(m['cols'].get(columna, np.full(len(f), np.nan)), dtype=float) * factor
        if magnitud in ('Cs', 'Cp'):
            y = np.where(y > 0, y, np.nan)          # como el original: los puntos inductivos no se dibujan
        a_x.semilogx(f, y, 'o-', ms=3, lw=0.9, color=color)
        todos.append(y[np.isfinite(y)])
    # valores positivos que abarcan varios órdenes de magnitud: escala logarítmica. Si no, escala
    # entre los percentiles 5 y 95 (como _equivalente de analizar_csv_7600.py), para que un punto
    # disparado no aplaste el resto
    todos = np.concatenate(todos) if todos else np.array([])
    if todos.size and np.all(todos > 0) and todos.max() / todos.min() > 20:
        a_x.set_yscale('log')
    elif todos.size:
        lo, hi = np.percentile(todos, [5, 95])
        marg = 0.5 * (hi - lo) + 1e-12
        a_x.set_ylim(lo - marg, hi + marg)
    a_m.set(xlabel='f (Hz)', ylabel='|Z| (Ω)', title='Bode: módulo')
    a_f.set(xlabel='f (Hz)', ylabel='θ (°)', title='Bode: fase')
    a_n.set(xlabel="Z' (Ω)", ylabel="−Z'' (Ω)", title='Nyquist')
    a_x.set(xlabel='f (Hz)', ylabel=eje, title=f'{magnitud} frente a f')
    for a in ax.flat:
        a.grid(True, which='both', alpha=0.28)
        a.tick_params(labelsize=8.5)
    if medidas:
        h, l = a_m.get_legend_handles_labels()
        fig.legend(h, l, loc='outside lower center', ncol=min(len(h), 3), fontsize=8.5, frameon=False)
    if titulo:
        fig.suptitle(titulo, fontsize=11, fontweight='bold')

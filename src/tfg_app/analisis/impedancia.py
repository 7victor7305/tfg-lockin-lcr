# -*- coding: utf-8 -*-
"""
Modelos de impedancia, ajustes por mínimos cuadrados, tabla de magnitudes y figura de Bode/Nyquist
de los barridos del IET 7600 Plus.

Copiado de LCR meter\\analisis.py sin cambios en los cálculos. Únicas diferencias:
- formato_si viene de tfg_app.formato (es idéntica);
- figura_impedancia crea la figura con matplotlib.figure.Figure en vez de pyplot, para poder
  hacerla fuera del hilo principal y sin abrir ventanas.

Modelos:  'R', 'RC serie', 'RC paralelo', 'RLC serie', 'RLC paralelo'
El ajuste usa la impedancia compleja Z(f) = |Z| e^{jθ} medida (residuo relativo en Re e Im).
"""
import numpy as np
from scipy.optimize import least_squares

from ..formato import formato_si
from ..instrumentos.lcr7600 import PARAMETROS, Z_desde_parametros, nombre, parametros_desde_Z, unidad

MODELOS = {
    'R':            ('R',),
    'RC serie':     ('R', 'C'),
    'RC paralelo':  ('R', 'C'),
    'RLC serie':    ('R', 'L', 'C'),
    'RLC paralelo': ('R', 'L', 'C'),
}
UNIDADES = {'R': 'Ω', 'L': 'H', 'C': 'F'}


def Z_modelo(modelo, f, p):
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
    raise ValueError(modelo)


def _estimacion_inicial(modelo, f, Z):
    w = 2 * np.pi * f
    R0 = float(np.median(np.abs(Z.real))) or 1.0
    X = Z.imag
    p = {'R': R0}
    if modelo == 'RC serie':
        neg = X < 0
        p['C'] = float(np.median(-1 / (w[neg] * X[neg]))) if neg.any() else 1e-7
    elif modelo == 'RC paralelo':
        Y = 1 / Z
        p['R'] = float(np.median(1 / np.abs(Y.real)))
        p['C'] = float(np.median(np.abs(Y.imag / w)))
    elif modelo == 'RLC serie':
        i0 = int(np.argmin(np.abs(Z)))
        p['R'] = float(abs(Z[i0].real))
        neg, pos = X < 0, X > 0
        p['C'] = float(np.median(-1 / (w[neg] * X[neg]))) if neg.any() else 1e-7
        p['L'] = float(np.median(X[pos] / w[pos])) if pos.any() else 1 / (w[i0] ** 2 * p['C'])
    elif modelo == 'RLC paralelo':
        Y = 1 / Z
        i0 = int(np.argmax(np.abs(Z)))
        p['R'] = float(abs(Z[i0]))
        B = Y.imag
        pos, neg = B > 0, B < 0
        p['C'] = float(np.median(B[pos] / w[pos])) if pos.any() else 1e-7
        p['L'] = float(np.median(-1 / (w[neg] * B[neg]))) if neg.any() else 1 / (w[i0] ** 2 * p['C'])
    return p


def ajustar(modelo, f, Z, inicial=None):
    """Ajuste por mínimos cuadrados. Devuelve (parámetros, incertidumbres, info)."""
    f = np.asarray(f, dtype=float)
    Z = np.asarray(Z, dtype=complex)
    ok = np.isfinite(Z) & (np.abs(Z) > 0) & (np.abs(Z) < 1e30)
    f, Z = f[ok], Z[ok]
    nombres = MODELOS[modelo]
    p0 = _estimacion_inicial(modelo, f, Z)
    if inicial:
        p0.update({k: v for k, v in inicial.items() if k in nombres and v and v > 0})
    por_defecto = {'R': 1e3, 'L': 1e-3, 'C': 1e-7}
    p0 = {k: (abs(v) if np.isfinite(v) and v != 0 else por_defecto[k]) for k, v in p0.items()}
    x0 = np.log([p0[k] for k in nombres])                 # parámetros positivos (ajuste en log)

    def residuos(x):
        p = dict(zip(nombres, np.exp(x)))
        d = (Z_modelo(modelo, f, p) - Z) / np.abs(Z)
        return np.concatenate([d.real, d.imag])

    try:
        sol = least_squares(residuos, x0, method='lm')
        if not np.all(np.isfinite(sol.x)) or not sol.success:
            raise ValueError
    except Exception:                                  # más robusto con límites
        sol = least_squares(residuos, x0, method='trf', bounds=(x0 - 15, x0 + 15))
    valores = dict(zip(nombres, np.exp(sol.x)))
    # incertidumbre a partir del jacobiano (en log -> relativa)
    try:
        dof = max(1, 2 * len(f) - len(nombres))
        s2 = 2 * sol.cost / dof
        cov = np.linalg.inv(sol.jac.T @ sol.jac) * s2
        errores = {k: valores[k] * np.sqrt(cov[i, i]) for i, k in enumerate(nombres)}
    except np.linalg.LinAlgError:
        errores = {k: float('nan') for k in nombres}
    info = {'rms_relativo': float(np.sqrt(np.mean(sol.fun ** 2)))}
    if 'L' in valores and 'C' in valores:
        L, C, R = valores['L'], valores['C'], valores['R']
        info['f0'] = 1 / (2 * np.pi * np.sqrt(L * C))
        info['Q0'] = (1 / R) * np.sqrt(L / C) if modelo == 'RLC serie' else R * np.sqrt(C / L)
    if modelo.startswith('RC'):
        info['fc'] = 1 / (2 * np.pi * valores['R'] * valores['C'])
    return valores, errores, info


def texto_ajuste(modelo, valores, errores, info):
    lineas = [f'Ajuste {modelo}:']
    for k in MODELOS[modelo]:
        lineas.append(f'  {k} = {formato_si(valores[k], UNIDADES[k])}  ± {formato_si(errores[k], UNIDADES[k])}')
    if 'fc' in info:
        lineas.append(f'  fc = 1/(2πRC) = {formato_si(info["fc"], "Hz")}')
    if 'f0' in info:
        lineas.append(f'  f0 = {formato_si(info["f0"], "Hz")}   Q0 = {info["Q0"]:.4g}')
    lineas.append(f'  error rms relativo = {100 * info["rms_relativo"]:.3f} %')
    return '\n'.join(lineas)


# ==============================================================================
# TABLA DE DATOS
# ==============================================================================

def tabla_desde_medidas(medidas):
    """Lista de dicts (de LCR7600.medir) -> dict de columnas (con todas las magnitudes si hay Z,θ)."""
    if not medidas:
        return {}
    cp, cs = medidas[0]['p_codigo'], medidas[0]['s_codigo']
    f = np.array([m['frecuencia'] for m in medidas])
    v1 = np.array([m['primario'] for m in medidas])
    v2 = np.array([m['secundario'] for m in medidas])
    cols = {'f (Hz)': f, 'nivel AC': np.array([m['nivel'] for m in medidas])}
    cols[f'{nombre(cp) if cp in PARAMETROS else cp} ({unidad(cp) if cp in PARAMETROS else ""})'] = v1
    if cs in PARAMETROS:
        cols[f'{nombre(cs)} ({unidad(cs)})'] = v2
    Z = Z_desde_parametros(cp, v1, cs, v2, f) if cs in PARAMETROS else None
    if Z is not None:
        der = parametros_desde_Z(Z, f)
        for c in ('Z', 'P', 'RS', 'XS', 'CS', 'LS', 'RP', 'CP', 'LP', 'DF', 'Q'):
            clave = f'{nombre(c)} ({unidad(c)})'
            if clave not in cols:
                cols[clave] = der[c]
        cols["Z' (Ω)"] = Z.real
        cols["Z'' (Ω)"] = Z.imag
    return cols


def Z_de_tabla(cols):
    if "Z' (Ω)" in cols:
        return np.asarray(cols["Z' (Ω)"]) + 1j * np.asarray(cols["Z'' (Ω)"])
    return None


# ==============================================================================
# GRÁFICAS (Bode de |Z| y θ + Nyquist)
# ==============================================================================

def leyenda(ax, handles=None, labels=None, fontsize=7.5):
    """Leyenda pequeña dentro del eje, en la esquina con menos datos y semitransparente."""
    if handles is None:
        handles, labels = ax.get_legend_handles_labels()
    if not handles:
        return None
    return ax.legend(handles, labels, loc='best', fontsize=fontsize, framealpha=0.85, edgecolor='0.85',
                     borderpad=0.35, labelspacing=0.25, handlelength=1.4, handletextpad=0.4)


def leyenda_figura(fig, handles, labels, fontsize=9):
    """Una sola leyenda para toda la figura, al pie, cuando se repite en todos los paneles."""
    if not handles:
        return None
    return fig.legend(handles, labels, loc='outside lower center', ncol=len(handles), fontsize=fontsize,
                      frameon=False, handletextpad=0.4, columnspacing=1.8)


# ==============================================================================
# GUARDADO (analisis.guardar de los scripts; el Excel con openpyxl en vez de pandas)
# ==============================================================================

def guardar(cols, carpeta, prefijo, parametros=None, fig=None, ajuste_txt=None):
    """Guarda CSV, Excel, PNG (si se pasa fig) y un .txt con los parámetros.
    Devuelve la ruta base (sin extensión)."""
    import os
    from datetime import datetime

    from ..medidas.fichero import guardar_excel
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.join(carpeta, f'{prefijo}_{datetime.now():%Y%m%d_%H%M%S}')
    claves = list(cols)
    datos = np.column_stack([np.asarray(cols[k], dtype=float) for k in claves])
    np.savetxt(base + '.csv', datos, delimiter=';', header=';'.join(claves), comments='',
               fmt='%.8e', encoding='utf-8')
    try:
        guardar_excel(base + '.xlsx', cols, parametros, ajuste_txt)
    except ImportError:
        pass
    with open(base + '_parametros.txt', 'w', encoding='utf-8') as fh:
        fh.write(f'Fecha: {datetime.now():%Y-%m-%d %H:%M:%S}\n')
        for k, v in (parametros or {}).items():
            fh.write(f'{k}: {v}\n')
        if ajuste_txt:
            fh.write('\n' + ajuste_txt + '\n')
    if fig is not None:
        fig.savefig(base + '.png', dpi=150, bbox_inches='tight')
    return base


def figura_impedancia(f, Z, modelo=None, valores=None, titulo=''):
    from matplotlib.figure import Figure
    fig = Figure(figsize=(15, 5.2), layout='constrained')
    ax = fig.subplots(1, 3)
    ax[0].loglog(f, np.abs(Z), 'o', ms=4, label='medida')
    ax[1].semilogx(f, np.degrees(np.angle(Z)), 'o', ms=4, label='medida')
    ax[2].plot(Z.real, -Z.imag, 'o', ms=4, label='medida')
    if modelo and valores:
        ff = np.logspace(np.log10(min(f)), np.log10(max(f)), 400)
        Zm = Z_modelo(modelo, ff, valores)
        ax[0].loglog(ff, np.abs(Zm), '-', label=f'ajuste {modelo}')
        ax[1].semilogx(ff, np.degrees(np.angle(Zm)), '-', label=f'ajuste {modelo}')
        ax[2].plot(Zm.real, -Zm.imag, '-', label=f'ajuste {modelo}')
    ax[0].set(xlabel='f (Hz)', ylabel='|Z| (Ω)', title='Módulo')
    ax[1].set(xlabel='f (Hz)', ylabel='θ (°)', title='Fase')
    ax[2].set(xlabel="Z' (Ω)", ylabel="-Z'' (Ω)", title='Nyquist')
    for a in ax:
        a.grid(True, which='both', alpha=0.3)
        leyenda(a)
    if titulo:
        fig.suptitle(titulo)
    return fig

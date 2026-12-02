# -*- coding: utf-8 -*-
"""
Análisis de un barrido de impedancia: los .csv del IET 7600 Plus («Results to USB»), los del Lock-in
SR830 (de medir_lockin.py, de los scripts antiguos y de esta app) y cualquier tabla con frecuencia y
columnas que definan Z (ver lectores.leer_csv_generico).

Copiado de LCR meter\analizar_csv_7600.py sin cambios en los cálculos ni en las gráficas.
Diferencias: los imports de la app, y que guardar_resultados recibe la carpeta (en el original
era datos\<circuito> junto al script; la pestaña Análisis decide la carpeta).

    from tfg_app.analisis.barridos import analizar
    res = analizar(r'F:\20-10000.CSV', 'RC serie', f_min=200, f_max=1e5)
"""
import logging

import numpy as np
from matplotlib.figure import Figure

from . import impedancia as analisis
from . import lectores as usb7600
from .impedancia import MODELOS, UNIDADES, formato_si

# Nyquist con misma escala: matplotlib avisa de que amplia los limites fijados; es justo lo que se quiere
logging.getLogger('matplotlib.axes._base').addFilter(
    lambda r: 'to fulfill fixed data aspect' not in r.getMessage())

CIRCUITOS = ['RC serie', 'RC paralelo', 'RLC serie', 'RLC paralelo', 'R', 'Sin ajuste']
ESQUEMAS = {
    'R': 'IH/PH ── R ── PL/IL',
    'RC serie': 'IH/PH ── R ── C ── PL/IL',
    'RC paralelo': 'IH/PH ──┬─ R ─┬── PL/IL\n        └─ C ─┘',
    'RLC serie': 'IH/PH ── R ── L ── C ── PL/IL',
    'RLC paralelo': 'IH/PH ──┬─ R ─┬── PL/IL\n        ├─ L ─┤\n        └─ C ─┘',
    'Sin ajuste': 'solo se dibujan las medidas',
}
# Subcarpeta donde se guarda cada tipo de circuito
CARPETAS = {c: c.replace(' ', '-') for c in CIRCUITOS}        # 'RC serie' -> 'RC-serie'


# ==============================================================================
# CALCULO
# ==============================================================================

def _cruce(f, y, nivel):
    """Primera frecuencia (interpolada en log f) donde y cruza 'nivel'."""
    d = np.asarray(y) - nivel
    for i in range(len(d) - 1):
        if np.isfinite(d[i]) and np.isfinite(d[i + 1]) and d[i] * d[i + 1] < 0:
            t = d[i] / (d[i] - d[i + 1])
            return float(10 ** (np.log10(f[i]) + t * (np.log10(f[i + 1]) - np.log10(f[i]))))
    return None


def caracteristicas_medidas(circuito, f, Z):
    """Valores leidos directamente de la curva medida (sin modelo)."""
    th = np.degrees(np.angle(Z))
    out = {}
    if circuito.startswith('RC'):
        fc = _cruce(f, th, -45.0)
        if fc:
            out['fc medida (θ = −45°)'] = formato_si(fc, 'Hz')
    elif circuito == 'RLC serie':
        i = int(np.argmin(np.abs(Z)))
        out['|Z| mínimo'] = f'{formato_si(abs(Z[i]), "Ω")} a {formato_si(f[i], "Hz")}'
        f0 = _cruce(f, th, 0.0)
        if f0:
            out['f0 medida (θ = 0°)'] = formato_si(f0, 'Hz')
    elif circuito == 'RLC paralelo':
        i = int(np.argmax(np.abs(Z)))
        out['|Z| máximo'] = f'{formato_si(abs(Z[i]), "Ω")} a {formato_si(f[i], "Hz")}'
        f0 = _cruce(f, th, 0.0)
        if f0:
            out['f0 medida (θ = 0°)'] = formato_si(f0, 'Hz')
    elif circuito == 'R':
        out['R media'] = formato_si(float(np.mean(Z.real)), 'Ω')
    return out


def analizar(ruta, circuito, f_min=None, f_max=None, nominales=None, excluir_fase=True):
    """Lee el fichero, calcula todas las magnitudes y ajusta el modelo.
    Devuelve un dict con datos, columnas, mascara del ajuste, resultado del ajuste y avisos."""
    datos = usb7600.leer_csv_7600(ruta)
    medidas = usb7600.a_medidas(datos)
    cols = analisis.tabla_desde_medidas(medidas)
    Z = analisis.Z_de_tabla(cols)
    if Z is None:
        raise ValueError(f'El fichero tiene {datos["p_codigo"]} y {datos["s_codigo"]}: para Bode y Nyquist hace '
                         'falta una pareja que defina Z (lo mejor, |Z| y θ).')
    f = np.asarray(cols['f (Hz)'])
    th = np.degrees(np.angle(Z))
    usar = np.isfinite(Z) & np.isfinite(f)
    if f_min:
        usar &= f >= f_min
    if f_max:
        usar &= f <= f_max
    formato = datos.get('formato', '7600')
    avisos = list(datos.get('avisos', []))
    fuera = np.abs(th) > 90.0
    if fuera.any():
        causa = ('falta de corrección de abierto/corto' if formato in ('7600', 'propio') else
                 'calibración de fase del Lock-in' if formato == 'lockin' else 'error de calibración')
        avisos.append(f'{int(fuera.sum())} puntos con |θ| > 90° (imposible en un circuito pasivo): ruido o '
                      f'{causa}' + ('; se excluyen del ajuste.' if excluir_fase else '.'))
        if excluir_fase:
            usar &= ~fuera
    cab = datos['cabecera']
    if formato in ('7600', 'propio') and not (cab.get('correction status', 0) >= 1 or
                                              cab.get('correction', 0) >= 1):
        avisos.append('La cabecera no indica corrección de abierto/corto: los extremos del barrido pueden '
                      'desviarse (sobre todo a baja frecuencia con |Z| alta y a alta frecuencia).')
    if datos['frecuencia_reconstruida']:
        avisos.append('Las filas no traían la frecuencia: se ha reconstruido con sweep begin/end (escala log).')

    ajuste = None
    if circuito in MODELOS:
        n = int(usar.sum())
        if n < len(MODELOS[circuito]) + 1:
            avisos.append('Muy pocos puntos en el rango elegido para ajustar.')
        else:
            valores, errores, info = analisis.ajustar(circuito, f[usar], Z[usar], nominales)
            ajuste = dict(modelo=circuito, valores=valores, errores=errores, info=info,
                          texto=analisis.texto_ajuste(circuito, valores, errores, info))
    return dict(ruta=ruta, nombre=datos['nombre'], datos=datos, cols=cols, f=f, Z=Z, usar=usar,
                circuito=circuito, ajuste=ajuste, avisos=avisos, nominales=nominales or {},
                caracteristicas=caracteristicas_medidas(circuito, f, Z), f_min=f_min, f_max=f_max)


def texto_resultados(res):
    d = res['datos']
    lineas = [f'Fichero: {res["ruta"]}', f'Circuito: {res["circuito"]}',
              f'Puntos: {len(res["f"])} ({formato_si(res["f"].min(), "Hz")} – {formato_si(res["f"].max(), "Hz")})',
              f'Medida: {usb7600.resumen_cabecera(d["cabecera"])}']
    if res['f_min'] or res['f_max']:
        lineas.append(f'Rango del ajuste: {formato_si(res["f_min"] or res["f"].min(), "Hz")} – '
                      f'{formato_si(res["f_max"] or res["f"].max(), "Hz")}  ({int(res["usar"].sum())} puntos)')
    lineas.append('')
    if res['ajuste']:
        lineas.append(res['ajuste']['texto'])
        nom = res['nominales']
        if nom:
            lineas.append('  Comparación con los valores nominales:')
            for k, v in nom.items():
                if k in res['ajuste']['valores'] and v:
                    a = res['ajuste']['valores'][k]
                    lineas.append(f'    {k}: nominal {formato_si(v, UNIDADES[k])}, ajuste {formato_si(a, UNIDADES[k])}'
                                  f'  ({100 * (a / v - 1):+.2f} %)')
        lineas.append('')
    if res['caracteristicas']:
        lineas.append('Leído de la curva medida:')
        lineas += [f'  {k} = {v}' for k, v in res['caracteristicas'].items()]
        lineas.append('')
    if res['avisos']:
        lineas.append('Avisos:')
        lineas += [f'  - {a}' for a in res['avisos']]
    return '\n'.join(lineas)


# ==============================================================================
# GRAFICAS
# ==============================================================================

def _modelo_denso(res):
    if not res['ajuste']:
        return None, None
    f = res['f']
    ff = np.logspace(np.log10(f.min()), np.log10(f.max()), 600)
    return ff, analisis.Z_modelo(res['ajuste']['modelo'], ff, res['ajuste']['valores'])


def _estilo(ax):
    ax.grid(True, which='both', alpha=0.28)
    ax.tick_params(labelsize=8.5)


def _bode(ax_m, ax_f, res):
    f, Z, u = res['f'], res['Z'], res['usar']
    ff, Zm = _modelo_denso(res)
    ax_m.loglog(f[u], np.abs(Z[u]), 'o', ms=4, color='C0', label='medida')
    ax_f.semilogx(f[u], np.degrees(np.angle(Z[u])), 'o', ms=4, color='C0', label='medida')
    if (~u).any():
        ax_m.loglog(f[~u], np.abs(Z[~u]), 'x', ms=5, color='0.6', label='excluida del ajuste')
        ax_f.semilogx(f[~u], np.degrees(np.angle(Z[~u])), 'x', ms=5, color='0.6', label='excluida del ajuste')
    if ff is not None:
        ax_m.loglog(ff, np.abs(Zm), '-', lw=1.6, color='C3', label=f'ajuste {res["ajuste"]["modelo"]}')
        ax_f.semilogx(ff, np.degrees(np.angle(Zm)), '-', lw=1.6, color='C3', label=f'ajuste {res["ajuste"]["modelo"]}')
        info = res['ajuste']['info']
        for clave in ('fc', 'f0'):
            if clave in info:
                for ax in (ax_m, ax_f):
                    ax.axvline(info[clave], color='C3', ls=':', lw=1)
                ax_f.annotate(f'{clave} = {_fhz(info[clave])}', (info[clave], 0.03),
                              xycoords=('data', 'axes fraction'), fontsize=8, color='C3', ha='left',
                              xytext=(4, 0), textcoords='offset points')
    for y in (-90, 90):
        ax_f.axhline(y, color='0.5', ls='--', lw=0.8)
    if res['circuito'].startswith('RC'):
        ax_f.axhline(-45, color='0.5', ls=':', lw=0.8)
    ax_m.set(xlabel='f (Hz)', ylabel='|Z| (Ω)', title='Bode: módulo')
    ax_f.set(xlabel='f (Hz)', ylabel='θ (°)', title='Bode: fase')
    for ax in (ax_m, ax_f):
        _estilo(ax)


def _fhz(x):
    """Frecuencia corta para etiquetas: 1.06 kHz, 20 Hz, 1 MHz."""
    for fac, p in ((1e6, 'M'), (1e3, 'k'), (1, '')):
        if x >= fac:
            return f'{x / fac:.3g} {p}Hz'
    return f'{x:.3g} Hz'


# Escalas del Nyquist: clave -> texto del desplegable de la interfaz
ESCALAS_NYQUIST = {
    'puntos': 'Ajustada a los puntos usados',
    'igual': 'Misma escala en x e y (puntos usados)',
    'completa': 'Vista completa del ajuste (misma escala)',
    'todos': 'Todos los puntos (también los excluidos)',
}


def _nyquist(ax, res):
    f, Z, u = res['f'], res['Z'], res['usar']
    escala = res.get('escala_nyquist', 'puntos')
    ff, Zm = _modelo_denso(res)
    ax.plot(Z.real[u], -Z.imag[u], 'o', ms=4, color='C0', label='medida')
    # por defecto la escala la marcan los puntos usados: los excluidos (ruido) pueden quedar fuera
    x, y = Z.real[u], -Z.imag[u]
    if not u.any() or escala == 'todos':
        ok = np.isfinite(Z)
        x, y = Z.real[ok], -Z.imag[ok]
    if escala == 'completa' and ff is not None:
        # el modelo en el rango medido mas el origen: se ve el semicirculo (o la recta) entero
        x = np.concatenate([x, Zm.real, [0.0]])
        y = np.concatenate([y, -Zm.imag, [0.0]])
        # curva del modelo mas alla del rango medido, para cerrar el semicirculo
        ff = np.logspace(np.log10(f.min()) - 2, np.log10(f.max()) + 2, 1200)
        Zm = analisis.Z_modelo(res['ajuste']['modelo'], ff, res['ajuste']['valores'])
    dx, dy = np.ptp(x) or abs(x.mean()) or 1.0, np.ptp(y) or abs(y.mean()) or 1.0
    xlim = (x.min() - 0.12 * dx, x.max() + 0.12 * dx)
    ylim = (min(y.min(), 0) - 0.08 * dy, y.max() + 0.12 * dy)
    if (~u).any():
        ex = ~u
        dentro = ex & (Z.real >= xlim[0]) & (Z.real <= xlim[1]) & (-Z.imag >= ylim[0]) & (-Z.imag <= ylim[1])
        fuera = int(ex.sum() - dentro.sum())
        ax.plot(Z.real[dentro], -Z.imag[dentro], 'x', ms=5, color='0.6', label='excluida del ajuste')
        if fuera:
            ax.text(0.99, 0.015, f'{fuera} puntos excluidos fuera de escala', transform=ax.transAxes,
                    ha='right', va='bottom', fontsize=7.5, color='0.45')
    if ff is not None:
        ax.plot(Zm.real, -Zm.imag, '-', lw=1.6, color='C3', label=f'ajuste {res["ajuste"]["modelo"]}')
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    if escala in ('igual', 'completa'):
        # 1 Ω mide lo mismo en los dos ejes: se amplian los limites del eje mas corto
        ax.set_aspect('equal', adjustable='datalim')
    # etiquetas de frecuencia en las decadas, sin amontonarlas
    cand = [i for i in range(len(f)) if u[i]]
    dec = sorted({min(cand, key=lambda i: abs(np.log10(f[i]) - d))
                  for d in range(int(np.ceil(np.log10(f[cand].min()))), int(np.log10(f[cand].max())) + 1)}
                 | {cand[0], cand[-1]}) if cand else []
    puestos = []
    for i in dec:
        px, py = (Z.real[i] - xlim[0]) / (xlim[1] - xlim[0]), (-Z.imag[i] - ylim[0]) / (ylim[1] - ylim[0])
        if all(np.hypot(px - a, py - b) > 0.07 for a, b in puestos):
            ax.annotate(_fhz(f[i]), (Z.real[i], -Z.imag[i]), fontsize=7.5, color='0.3',
                        xytext=(6, 2), textcoords='offset points')
            puestos.append((px, py))
    ax.axhline(0, color='0.5', lw=0.8)
    ax.set(xlabel="Z' = Rs (Ω)", ylabel="−Z'' = −Xs (Ω)", title='Nyquist')
    _estilo(ax)


def _rs_xs(ax, res):
    f, Z = res['f'], res['Z']
    ff, Zm = _modelo_denso(res)
    ax.loglog(f, np.abs(Z.real), 'o', ms=3.5, color='C0', label='|Rs|')
    ax.loglog(f, np.abs(Z.imag), 's', ms=3.5, color='C2', label='|Xs|')
    if ff is not None:
        ax.loglog(ff, np.abs(Zm.real), '-', lw=1.2, color='C0', alpha=.7)
        ax.loglog(ff, np.abs(Zm.imag), '-', lw=1.2, color='C2', alpha=.7)
    ax.set(xlabel='f (Hz)', ylabel='Ω', title='Parte real e imaginaria (serie)')
    _estilo(ax)
    analisis.leyenda(ax)


def _equivalente(ax, res):
    """Cs (circuitos serie), Cp (paralelo) o Rs (resistencia), frente a f."""
    f, Z, c = res['f'], res['Z'], res['circuito']
    cols = res['cols']
    if c == 'R':
        y, et, valor = np.asarray(cols['Rs (Ω)']), 'Rs (Ω)', ('R', 'Ω')
        ax.semilogx(f, y, 'o', ms=3.5, color='C0', label='Rs medida')
    else:
        clave = 'Cp (F)' if 'paralelo' in c else 'Cs (F)'
        y = np.asarray(cols[clave])
        et, valor = clave, ('C', 'F')
        pos = y > 0
        ax.semilogx(f[pos], y[pos] * 1e9, 'o', ms=3.5, color='C0', label=f'{clave[:2]} medida')
        if (~pos).any():
            ax.text(0.99, 0.015, f'{int((~pos).sum())} puntos inductivos sin dibujar', transform=ax.transAxes,
                    ha='right', va='bottom', fontsize=7.5, color='0.45')
        et = f'{clave[:2]} (nF)'
        y = y * 1e9
    if res['ajuste'] and valor[0] in res['ajuste']['valores']:
        v = res['ajuste']['valores'][valor[0]] * (1e9 if valor[1] == 'F' else 1)
        ax.axhline(v, color='C3', lw=1.4, label=f'{valor[0]} ajuste = {formato_si(res["ajuste"]["valores"][valor[0]], valor[1])}')
    ax.set(xlabel='f (Hz)', ylabel=et, title='Valor equivalente frente a f')
    fin = np.isfinite(y) & (y > 0) if c != 'R' else np.isfinite(y)
    if fin.any():
        lo, hi = np.percentile(y[fin], [5, 95])
        marg = 0.5 * (hi - lo) + 1e-12
        ax.set_ylim(lo - marg, hi + marg)
    _estilo(ax)
    analisis.leyenda(ax)


def _residuos(ax, res):
    f, Z, u = res['f'], res['Z'], res['usar']
    if not res['ajuste']:
        D = np.asarray(res['cols']['D ()'])
        ax.loglog(f, D, 'o', ms=3.5, color='C0', label='D = |Rs/Xs|')
        ax.set(xlabel='f (Hz)', ylabel='D = |Rs/Xs|', title='Factor de disipación')
        _estilo(ax)
        return
    Zm = analisis.Z_modelo(res['ajuste']['modelo'], f, res['ajuste']['valores'])
    dm = 100 * (np.abs(Z) / np.abs(Zm) - 1)
    dth = np.degrees(np.angle(Z)) - np.degrees(np.angle(Zm))
    ax.semilogx(f[u], dm[u], 'o-', ms=3.5, lw=0.8, color='C0', label='Δ|Z| (%)')
    ax.semilogx(f[~u], dm[~u], 'x', ms=5, color='0.6')
    ax.axhline(0, color='0.5', lw=0.8)
    ax.set(xlabel='f (Hz)', title='Residuos (medida − ajuste): Δ|Z| y Δθ')
    ax.set_ylabel('Δ|Z| (%)', color='C0')
    ax.tick_params(axis='y', colors='C0')
    ax2 = ax.twinx()
    ax2.semilogx(f[u], dth[u], 's-', ms=3.2, lw=0.8, color='C1', label='Δθ (°)')
    ax2.set_ylabel('Δθ (°)', color='C1')
    ax2.tick_params(labelsize=8.5, colors='C1')
    lim = np.nanmax(np.abs(dm[u])) if u.any() else 1
    ax.set_ylim(-1.2 * lim, 1.2 * lim)
    lim2 = np.nanmax(np.abs(dth[u])) if u.any() else 1
    ax2.set_ylim(-1.2 * lim2, 1.2 * lim2)
    _estilo(ax)
    ax.tick_params(axis='y', colors='C0')


def _leyenda_comun(fig, ax):
    """Medida / excluida / ajuste: iguales en Bode y Nyquist, asi que van una sola vez arriba."""
    h, l = ax.get_legend_handles_labels()
    analisis.leyenda_figura(fig, h, l)


def dibujar_todo(fig, res):
    fig.clear()
    gs = fig.add_gridspec(3, 2)
    axs = [fig.add_subplot(gs[i, j]) for i in range(3) for j in range(2)]
    _bode(axs[0], axs[1], res)
    _nyquist(axs[2], res)
    _rs_xs(axs[3], res)
    _equivalente(axs[4], res)
    _residuos(axs[5], res)
    fig.suptitle(f'{res["nombre"]}  ·  {res["circuito"]}', fontsize=11, fontweight='bold')
    _leyenda_comun(fig, axs[0])


def figura_bode(res):
    fig = Figure(figsize=(8, 7), layout='constrained')
    a, b = fig.subplots(2, 1, sharex=True)
    _bode(a, b, res)
    a.set_xlabel('')
    fig.suptitle(f'Bode · {res["nombre"]} · {res["circuito"]}', fontsize=11)
    _leyenda_comun(fig, a)
    return fig


def figura_nyquist(res):
    fig = Figure(figsize=(7, 6), layout='constrained')
    ax = fig.add_subplot(1, 1, 1)
    _nyquist(ax, res)
    ax.set_title('')
    fig.suptitle(f'Nyquist · {res["nombre"]} · {res["circuito"]}', fontsize=11)
    _leyenda_comun(fig, ax)
    return fig


def guardar_resultados(res, carpeta, fig_todo=None, nombre=None):
    """Guarda en 'carpeta': CSV, Excel, PNG (todas, Bode, Nyquist) y _parametros.txt.
    Devuelve la ruta base."""
    nombre = ''.join(c for c in (nombre or res['nombre']) if c not in '\\/:*?"<>|').strip() or 'medida'
    nombre = f'{nombre}_{res["circuito"].replace(" ", "_")}'
    if fig_todo is None:
        fig_todo = Figure(figsize=(13, 13), layout='constrained')
        dibujar_todo(fig_todo, res)
    cab = res['datos']['cabecera']
    parametros = {'Fichero original': res['ruta'], 'Circuito': res['circuito'],
                  'Medida': usb7600.resumen_cabecera(cab), 'Puntos': len(res['f']),
                  'Rango del ajuste (Hz)': f'{res["f_min"] or res["f"].min():g} - {res["f_max"] or res["f"].max():g}'}
    for k, v in res['nominales'].items():
        parametros[f'{k} nominal ({UNIDADES[k]})'] = v
    usados = np.asarray(res['usar'], dtype=float)
    cols = dict(res['cols'], **{'usado en el ajuste': usados})
    base = analisis.guardar(cols, carpeta, nombre, parametros, fig_todo,
                            texto_resultados(res))
    figura_bode(res).savefig(base + '_bode.png', dpi=160)
    figura_nyquist(res).savefig(base + '_nyquist.png', dpi=160)
    return base

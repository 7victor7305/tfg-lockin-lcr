# -*- coding: utf-8 -*-
"""
Calibración THRU del Lock-in (circuito en corto), indicador de «poca caída de tensión», aviso de
Rs frente a |Z| nominal y lectura de la amplitud con SLVL?.

Caso del laboratorio (3 de diciembre de 2026): RC paralelo 10k ∥ 10n, Sine Out 0,2 V rms, sin Rs
externa (Zs = entrada A, 10 MΩ ∥ 25 pF) y en la entrada A 0,109 V en vez de ~0,2 V. Sin
calibración, la fórmula da Z ≈ 0,83·Zs (≈ 8 MΩ, ≈ 30 pF): la entrada A, no el circuito.
"""
import numpy as np
import pytest

from test_equivalencia_original import grabadora  # noqa: F401  (fixture)
from test_interfaz import app, dialogos, esperar, ventana  # noqa: F401  (fixtures)
from test_medida_lockin import _preparar, _solo_instrumento, reloj  # noqa: F401  (reloj: fixture)

from tfg_app.instrumentos import sr830
from tfg_app.instrumentos.sr830 import SR830Simulado
from tfg_app.medidas import lockin as medida
from tfg_app.medidas.fichero import FicheroMedida


def _medir(li, cfg, **k):
    filas = []
    medida.barrido(li, cfg, lambda: False, lambda: None, filas.append, log=lambda t: None, **k)
    return filas


def _calibrar(li, cfg, base):
    """Calibración con el simulador en corto, escrita como la escribe la pestaña."""
    li.corto = True
    fm = FicheroMedida(base, medida.parametros_calibracion(cfg, li.idn, 'simulación'))
    medida.calibrar(li, cfg, lambda: False, lambda: None, lambda f: fm.anadir(medida.fila_csv_cal(f)),
                    log=lambda t: None)
    fm.cerrar({})
    li.corto = False
    return medida.leer_calibracion(base + '.csv')


# ==============================================================================
# FÓRMULA Y CASO DEL LABORATORIO
# ==============================================================================

def test_formula_calibrada_recupera_Z_sea_cual_sea_la_V_out_real():
    f = np.logspace(1, 5, 20)
    Rs, Cp, Rsrc = 1e4, 30.0, 50.0
    Zdut = sr830.Z_dut_nominal('RC paralelo', f, 1e4, 1e-8)
    Vout = 0.2 * 0.545 * np.exp(1j * np.radians(3))        # amplitud y fase reales «desconocidas»
    zs = sr830.Zs(f, Rs, Cp)
    V_cal = Vout * zs / (zs + Rsrc)
    V = Vout * zs / (zs + Rsrc + Zdut)
    np.testing.assert_allclose(sr830.Z_desde_V_calibrada(V, V_cal, f, Rs, Cp, Rsrc), Zdut, rtol=1e-9)


def test_caso_del_laboratorio_sin_rs_externa():
    cfg = medida.Configuracion(f_inicio=10, f_fin=100e3, puntos=15, amplitud=0.2, Rs=10e6, Cp_pF=25, Rsrc=50)
    li = SR830Simulado('RC paralelo', R=1e4, C=1e-8, Rs=10e6, Cp_pF=25, Rsrc=50, semilla=1,
                       factor_sine_out=0.545)
    filas = _medir(li, cfg)
    np.testing.assert_allclose([r['R'] for r in filas], 0.109, rtol=0.01)   # 0,109 V casi constantes
    Z = np.array([r['Z'] for r in filas])
    assert 7e6 < abs(Z[0]) < 9e6                       # sale la entrada A (~0,83·10 MΩ), no los 10 kΩ
    # el aviso de Rs lo habría detectado antes de medir
    aviso = medida.comprobar_rs(cfg, 'RC paralelo', {'R': 1e4, 'C': 1e-8})
    assert aviso and 'MAYOR' in aviso and 'por ejemplo' in aviso
    # con calibración la amplitud ya no importa, pero el circuito se lleva < 1 % de la señal en
    # todas las frecuencias: todos los puntos quedan marcados con poca caída de tensión
    li.corto = True
    cal_filas = []
    medida.calibrar(li, cfg, lambda: False, lambda: None, cal_filas.append, log=lambda t: None)
    li.corto = False
    cfg.calibracion = medida.Calibracion([r['f'] for r in cal_filas],
                                         [complex(r['X'], r['Y']) for r in cal_filas],
                                         medida.parametros_calibracion(cfg, li.idn, 'simulación'))
    assert all(r['poca_caida'] for r in _medir(li, cfg))


def test_calibracion_corrige_la_amplitud_real_con_una_rs_adecuada(tmp_path):
    cfg = medida.Configuracion(f_inicio=10, f_fin=100e3, puntos=12, amplitud=0.2, Rs=1e4, Cp_pF=25, Rsrc=50)
    li = SR830Simulado('RC paralelo', R=1e4, C=1e-8, Rs=1e4, Cp_pF=25, Rsrc=50, semilla=2,
                       factor_sine_out=0.545)
    f = medida.frecuencias(cfg)
    Zn = sr830.Z_dut_nominal('RC paralelo', f, 1e4, 1e-8)
    sin_cal = np.array([r['Z'] for r in _medir(li, cfg)])
    assert np.max(np.abs(sin_cal / Zn - 1)) > 0.5      # con la amplitud nominal: muy mal

    cal = _calibrar(li, cfg, str(tmp_path / 'calibraciones' / 'THRU'))
    assert cal.problemas(cfg) == ([], [])
    assert 'revisa el Sine Out' in cal.resumen()        # 0,545 de lo esperado: se avisa
    cfg.calibracion = cal
    filas = _medir(li, cfg)
    Z = np.array([r['Z'] for r in filas])
    np.testing.assert_allclose(np.abs(Z), np.abs(Zn), rtol=0.05)
    np.testing.assert_allclose(np.angle(Z, deg=True), np.angle(Zn, deg=True), atol=2)
    assert not any(r['poca_caida'] for r in filas)
    p = medida.parametros(cfg, 'RC paralelo', li.idn, 'simulación', 1e4, 1e-8)
    assert p['Calibracion THRU'].endswith('THRU.csv') and p['Correccion de fase aplicada a Z (deg)'] == '0'


def test_calibracion_que_no_encaja():
    cfg = medida.Configuracion(f_inicio=10, f_fin=1e3, puntos=5, amplitud=0.5, Rs=1e3)
    cal = medida.Calibracion(medida.frecuencias(cfg), 0.5 * np.ones(5),
                             medida.parametros_calibracion(cfg, 'x', 'simulación'))
    assert cal.problemas(cfg) == ([], [])
    otro = medida.Configuracion(f_inicio=10, f_fin=1e3, puntos=6, amplitud=0.5, Rs=1e3)
    graves, _ = cal.problemas(otro)
    assert graves and 'mismo barrido' in graves[0]
    otro = medida.Configuracion(f_inicio=10, f_fin=1e3, puntos=5, amplitud=0.2, Rs=2e3)
    graves, leves = cal.problemas(otro)
    assert not graves and len(leves) == 2              # se puede usar igualmente, con aviso
    with pytest.raises(ValueError, match='no se puede aplicar'):
        _medir(SR830Simulado(), medida.Configuracion(f_inicio=10, f_fin=1e3, puntos=6, calibracion=cal))


def test_leer_calibracion_rechaza_otros_ficheros(tmp_path):
    fm = FicheroMedida(str(tmp_path / 'medida'), {'Programa': 'otro'})
    fm.anadir({'f (Hz)': 1.0, 'X (V)': 1.0})
    fm.cerrar({})
    with pytest.raises(ValueError, match='no es un fichero de calibración'):
        medida.leer_calibracion(str(tmp_path / 'medida.csv'))
    with pytest.raises(ValueError, match='No se puede leer'):
        medida.leer_calibracion(str(tmp_path / 'no_existe.csv'))


# ==============================================================================
# AVISO DE Rs
# ==============================================================================

def test_aviso_de_rs():
    cfg = medida.Configuracion(f_inicio=10, f_fin=100e3, puntos=10, Rs=1e4, Cp_pF=25)
    assert medida.comprobar_rs(cfg, 'R', {'R': 1e4}) is None
    assert 'MENOR' in medida.comprobar_rs(cfg, 'R', {'R': 1e7})
    assert medida.comprobar_rs(cfg, 'Otro', {}) is None
    assert medida.comprobar_rs(cfg, 'RC serie', {'R': 1e3}) is None        # falta C: no se calcula


# ==============================================================================
# COMANDOS: SLVL? y la calibración manda lo mismo que el barrido
# ==============================================================================

def test_slvl_distinto_del_pedido_avisa(reloj):  # noqa: F811
    from tfg_app.instrumentos.sr830 import SR830
    li = SR830('GPIB0::8::INSTR')                      # el grabador responde '1' a SLVL?
    textos, info = [], {}
    _medir_con = medida.Configuracion(f_inicio=10, f_fin=100, puntos=2, amplitud=0.2, promedios=1)
    medida.barrido(li, _medir_con, lambda: False, lambda: None, lambda f: None, log=textos.append, info=info)
    assert info['amplitud_leida'] == 1.0
    assert any('AVISO' in t and 'SLVL' in t for t in textos)


def test_calibrar_manda_los_mismos_comandos_que_barrido(reloj):  # noqa: F811
    from tfg_app.instrumentos.sr830 import SR830
    li = SR830('GPIB0::8::INSTR')
    cfg = medida.Configuracion(f_inicio=10, f_fin=1000, puntos=3, promedios=2)
    reloj.clear()
    medida.barrido(li, cfg, lambda: False, lambda: None, lambda f: None, log=lambda t: None)
    a = _solo_instrumento(reloj)
    reloj.clear()
    medida.calibrar(li, cfg, lambda: False, lambda: None, lambda f: None, log=lambda t: None)
    assert _solo_instrumento(reloj) == a


# ==============================================================================
# LA PESTAÑA (SR830 simulado que da el 54,5 % de la amplitud)
# ==============================================================================

def _conectar(v):
    v.gestor.conectar('sr830', lambda: SR830Simulado('RC serie', semilla=3, factor_sine_out=0.545))
    esperar(lambda: v.gestor.estado('sr830')[0] == 'simulado')
    return v.medida_lockin


def test_pestana_calibrar_y_medir(ventana, dialogos, monkeypatch, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 6)                                   # RC serie 1k/100n, Rs 1k, 0,5 V, 10 Hz - 10 kHz
    p.b_calibrar.click()
    esperar(lambda: not p.ocupada(), 60)
    assert 'calibraciones' in p.ruta_cal and p.ch_cal.isChecked()
    assert dialogos[-1][1] == 'Calibración'          # resumen (avisa del 54,5 %)
    assert not ventana.gestor.instrumento('sr830').corto

    # medida con la calibración: Z correcta aunque el Sine Out dé la mitad
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 60)
    assert any(d[1] == 'Rs a masa' for d in dialogos)  # 159 kΩ a 10 Hz frente a 1 kΩ: aviso
    f = np.array([r['f'] for r in p.filas])
    Z = np.array([r['Z'] for r in p.filas])
    np.testing.assert_allclose(np.abs(Z), np.abs(1e3 + 1 / (1j * 2 * np.pi * f * 1e-7)), rtol=0.03)
    with open(p.ultima[0][:-4] + '_parametros.txt', encoding='utf-8') as fh:
        txt = fh.read()
    assert 'Calibracion THRU:' in txt and 'Amplitud Sine Out leida con SLVL? (V rms): 0.5' in txt

    # otro número de puntos: la calibración no encaja -> se puede medir sin ella...
    p.campos['puntos'].setText('7')
    monkeypatch.setattr(p, '_preguntar_calibracion', lambda cal, problemas: False)
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 60)
    assert len(p.filas) == 7 and 'Calibración descartada' in p.registro.toPlainText()
    with open(p.ultima[0][:-4] + '_parametros.txt', encoding='utf-8') as fh:
        assert 'Calibracion THRU' not in fh.read()

    # ... o cancelar
    monkeypatch.setattr(p, '_preguntar_calibracion', lambda cal, problemas: None)
    n = len(p.filas)
    p.b_iniciar.click()
    assert not p.ocupada() and len(p.filas) == n

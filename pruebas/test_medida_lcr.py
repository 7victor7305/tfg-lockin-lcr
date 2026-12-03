# -*- coding: utf-8 -*-
"""
Fase 3: medida con el LCR.

- Nombres y carpetas de los ficheros (<circuito>\\<circuito>_<valores>.csv, sin sobrescribir).
- El CSV se escribe punto a punto y lo leen numpy y el lector de los scripts originales.
- Los bucles de medida mandan EXACTAMENTE lo mismo que interfaz_lcr.py.
- Los ajustes y la tabla dan lo mismo que analisis.py.
- La pestaña completa con el instrumento simulado: barrido, pausa, parada y error a mitad.
"""
import os
import queue
import threading

import numpy as np
import pytest

from conftest import RAIZ_TFG, cargar_original
from test_equivalencia_original import grabadora  # noqa: F401  (fixture)
from test_interfaz import app, dialogos, esperar, ventana  # noqa: F401  (fixtures)

from tfg_app.analisis import impedancia as imp
from tfg_app.medidas import lcr as medida
from tfg_app.medidas import nombres
from tfg_app.medidas.fichero import FicheroMedida


# ==============================================================================
# NOMBRES
# ==============================================================================

@pytest.mark.parametrize('circuito,nominales,esperado', [
    ('RC serie', {'R': 1e3, 'C': 100e-9}, 'RC-serie_R1k_C100n'),
    ('RC paralelo', {'R': 10e3, 'C': 10e-9}, 'RC-paralelo_R10k_C10n'),
    ('RLC serie', {'R': 47.0, 'L': 10e-3, 'C': 2.2e-6}, 'RLC-serie_R47_L10m_C2,2u'),
    ('R', {'R': 2.2e6}, 'R_R2,2M'),
    ('película Au/vidrio', {}, 'película-Au-vidrio'),
])
def test_nombre_de_la_medida(circuito, nominales, esperado):
    assert nombres.nombre_medida(circuito, nominales) == esperado


def test_no_se_sobrescribe(tmp_path):
    b1 = nombres.ruta_medida(str(tmp_path), 'RC serie', {'R': 1e3, 'C': 1e-7})
    assert b1 == str(tmp_path / 'RC-serie' / 'RC-serie_R1k_C100n')
    open(b1 + '.csv', 'w').close()
    b2 = nombres.ruta_medida(str(tmp_path), 'RC serie', {'R': 1e3, 'C': 1e-7})
    assert b2.endswith('RC-serie_R1k_C100n_2')
    open(b2 + '_parametros.txt', 'w').close()
    assert nombres.ruta_medida(str(tmp_path), 'RC serie', {'R': 1e3, 'C': 1e-7}).endswith('_3')


# ==============================================================================
# FICHERO PUNTO A PUNTO
# ==============================================================================

def _medidas_simuladas(n=6):
    from tfg_app.instrumentos.lcr7600 import Z_desde_parametros, ModeloDUT, parametros_desde_Z
    dut = ModeloDUT('RC serie', R=1e3, C=100e-9, ruido=0)
    out = []
    for f in np.logspace(2, 5, n):
        p = parametros_desde_Z(dut.Z(f), f)
        out.append(dict(primario=float(p['Z']), secundario=float(p['P']), frecuencia=float(f), nivel=1.0,
                        tipo_ac='V', p_codigo='Z', s_codigo='P', unidad1='Ω', unidad2='°', texto='', t=0))
    assert Z_desde_parametros('Z', 1, 'P', 0, 1) is not None
    return out


def test_csv_punto_a_punto(tmp_path):
    base = str(tmp_path / 'RC-serie' / 'RC-serie_R1k_C100n')
    fm = FicheroMedida(base, {'Circuito': 'RC serie', 'R nominal (Ω)': 1000.0, 'Raro': 'a;b\nc'})
    medidas = _medidas_simuladas()
    for i, m in enumerate(medidas):
        fm.anadir(medida.fila_de_medida(m))
        # ya está en el disco antes de cerrar
        with open(base + '.csv', encoding='utf-8-sig') as fh:
            assert len([l for l in fh if not l.startswith('#')]) == i + 2
    with open(base + '_parametros.txt', encoding='utf-8') as fh:
        assert 'Estado: en curso' in fh.read()
    cols = imp.tabla_desde_medidas(medidas)
    fm.cerrar({'Estado': 'completo'}, 'Ajuste RC serie:\n  R = 1 kΩ', tabla=cols)
    with open(base + '.csv', 'rb') as fh:
        assert fh.read(3) == b'\xef\xbb\xbf'                       # UTF-8 con BOM
    with open(base + '.csv', encoding='utf-8-sig') as fh:
        lineas = fh.read().splitlines()
    assert lineas[0].startswith('# Fecha: ')
    assert '# Raro: a,b c' in lineas                             # sin ';' ni saltos en los metadatos
    cabecera = [l for l in lineas if not l.startswith('#')][0].split(';')
    assert cabecera == list(cols)                                # mismas columnas que los scripts
    filas = [l for l in lineas if not l.startswith('#')][1:]
    datos = np.array([[float(v) for v in l.split(';')] for l in filas])
    np.testing.assert_allclose(datos[:, 0], cols['f (Hz)'], rtol=1e-8)
    with open(base + '_parametros.txt', encoding='utf-8') as fh:
        txt = fh.read()
    assert 'Estado: completo' in txt and 'Puntos: 6' in txt and 'Ajuste RC serie' in txt
    assert os.path.exists(base + '.xlsx')


def test_el_lector_original_lee_el_csv_nuevo(tmp_path, monkeypatch):
    """analizar_csv_7600.py (usb7600.leer_csv_generico) debe poder abrir los CSV nuevos."""
    if not (RAIZ_TFG / 'LCR meter' / 'usb7600.py').is_file():
        pytest.skip('No están los scripts originales')
    monkeypatch.syspath_prepend(str(RAIZ_TFG / 'LCR meter'))
    usb = cargar_original('LCR meter', 'usb7600.py')
    base = str(tmp_path / 'm')
    fm = FicheroMedida(base, {'Circuito': 'RC serie', 'Recurso': 'GPIB0::4::INSTR', 'Nivel AC (V rms)': 1.0})
    medidas = _medidas_simuladas()
    for m in medidas:
        fm.anadir(medida.fila_de_medida(m))
    fm.cerrar({'Estado': 'completo'})
    datos = usb.leer_csv_generico(base + '.csv')
    assert datos is not None
    Z = imp.Z_de_tabla(imp.tabla_desde_medidas(medidas))
    f_leida = np.asarray(datos['f'] if 'f' in datos else datos['frecuencia'])
    np.testing.assert_allclose(f_leida, [m['frecuencia'] for m in medidas], rtol=1e-7)
    assert len(Z) == len(f_leida)


# ==============================================================================
# MISMOS CÁLCULOS QUE analisis.py
# ==============================================================================

@pytest.fixture
def analisis_original(monkeypatch):
    if not (RAIZ_TFG / 'LCR meter' / 'analisis.py').is_file():
        pytest.skip('No están los scripts originales')
    monkeypatch.syspath_prepend(str(RAIZ_TFG / 'LCR meter'))
    return cargar_original('LCR meter', 'analisis.py')


def test_misma_tabla(analisis_original):
    medidas = _medidas_simuladas()
    nuevo, viejo = imp.tabla_desde_medidas(medidas), analisis_original.tabla_desde_medidas(medidas)
    assert list(nuevo) == list(viejo)
    for k in nuevo:
        np.testing.assert_array_equal(nuevo[k], viejo[k])


@pytest.mark.parametrize('modelo,dut', [('RC serie', dict(R=1e3, C=1e-7)), ('RC paralelo', dict(R=1e4, C=1e-8)),
                                        ('RLC serie', dict(R=10, L=1e-3, C=1e-7)), ('R', dict(R=470.0))])
def test_mismo_ajuste(analisis_original, modelo, dut):
    f = np.logspace(2, 6, 30)
    p = {'R': 1e3, 'L': 1e-3, 'C': 1e-7}
    p.update(dut)
    Z = imp.Z_modelo(modelo, f, p) * (1 + 0.01 * np.sin(np.arange(30)))
    nv, ne, ni = imp.ajustar(modelo, f, Z, dut)
    vv, ve, vi = analisis_original.ajustar(modelo, f, Z, dut)
    assert nv == vv and ni == vi
    assert imp.texto_ajuste(modelo, nv, ne, ni) == analisis_original.texto_ajuste(modelo, vv, ve, vi)


# ==============================================================================
# MISMOS COMANDOS QUE interfaz_lcr.py
# ==============================================================================

AJUSTES = dict(primario='Z', secundario='P', tipo_ac='V', nivel=0.5, frecuencia=1000.0, precision='Media',
               rango='AUTO', promedios=2, retardo_ms=5.0)


class _VentanaFalsa:
    """Lo que usan _trabajo_barrido y _trabajo_puntual de la interfaz original."""

    def __init__(self, lcr):
        self.lcr = lcr
        self.stop_ev = threading.Event()
        self.q = queue.Queue()

    def log(self, texto):
        pass


@pytest.fixture
def interfaz_original(monkeypatch):
    if not (RAIZ_TFG / 'LCR meter' / 'interfaz_lcr.py').is_file():
        pytest.skip('No están los scripts originales')
    monkeypatch.syspath_prepend(str(RAIZ_TFG / 'LCR meter'))
    return cargar_original('LCR meter', 'interfaz_lcr.py')


@pytest.mark.parametrize('recurso', ['GPIB0::4::INSTR', 'ASRL3::INSTR'])
@pytest.mark.parametrize('variable,valores', [('f', [20.0, 1e3, 1e6]), ('nivel', [0.02, 1.0, 5.0])])
def test_barrido_mismos_comandos(grabadora, interfaz_original, recurso, variable, valores):  # noqa: F811
    import lcr7600 as lcr_original                     # el que importa interfaz_lcr.py
    from tfg_app.instrumentos.lcr7600 import LCR7600Real

    viejo = lcr_original.LCR7600(recurso, log=None)
    viejo.idn()                                        # el driver nuevo pide *IDN? al conectar
    interfaz_original.Ventana._trabajo_barrido(_VentanaFalsa(viejo), dict(AJUSTES), variable, valores)
    grabacion_original = list(grabadora)
    grabadora.clear()

    nuevo = LCR7600Real(recurso)
    medida.barrido(nuevo, dict(AJUSTES), variable, valores, lambda: False, lambda: None,
                   lambda i, m: None, log=lambda t: None)
    assert grabadora == grabacion_original


def test_puntual_mismos_comandos(grabadora, interfaz_original):  # noqa: F811
    import lcr7600 as lcr_original
    from tfg_app.instrumentos.lcr7600 import LCR7600Real

    viejo = lcr_original.LCR7600('GPIB0::4::INSTR', log=None)
    viejo.idn()
    interfaz_original.Ventana._trabajo_puntual(_VentanaFalsa(viejo), dict(AJUSTES), False, False)
    grabacion_original = list(grabadora)
    grabadora.clear()

    medida.medida_puntual(LCR7600Real('GPIB0::4::INSTR'), dict(AJUSTES), False, lambda: False, lambda m: None)
    assert grabadora == grabacion_original


def test_validacion_como_el_original():
    assert medida.validar_barrido('f', 5, 1e3, True)
    assert medida.validar_barrido('f', 20, 3e6, True)
    assert medida.validar_barrido('nivel', 0, 1, True)
    assert medida.validar_barrido('f', 20, 1e6, True) == ''
    assert medida.validar_barrido('nivel', 0, 1, False) == ''


# ==============================================================================
# LA PESTAÑA COMPLETA (instrumento simulado)
# ==============================================================================

def _conectar(v, fallar_tras=None):
    from tfg_app.instrumentos.lcr7600 import LCR7600Simulado, ModeloDUT
    v.gestor.conectar('lcr', lambda: LCR7600Simulado(ModeloDUT('RC serie', R=1e3, C=100e-9),
                                                     fallar_tras=fallar_tras))
    esperar(lambda: v.gestor.estado('lcr')[0] == 'simulado')
    return v.medida_lcr


def _preparar(p, puntos):
    p.cb_circuito.setCurrentText('RC serie')
    p.ed_nom['R'][1].setText('1k')
    p.ed_nom['C'][1].setText('100n')
    p.cb_prec.setCurrentText('Rapida')
    p.cb_var.setCurrentIndex(0)
    p.ed_ini.setText('100')
    p.ed_fin.setText('100k')
    p.sp_pts.setValue(puntos)
    p.ch_log.setChecked(True)


def test_barrido_completo_guarda_en_la_carpeta_del_circuito(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 5)
    assert 'RC-serie_R1k_C100n.csv' in p.lb_destino.text()
    p.b_iniciar.click()
    assert ventana.gestor.estado('lcr')[0] == 'midiendo'
    assert not p.b_iniciar.isEnabled() and p.b_parar.isEnabled() and p.b_pausa.isEnabled()
    esperar(lambda: not p.ocupada(), 30)
    base = tmp_path / 'datos' / 'LCR meter' / 'RC-serie' / 'RC-serie_R1k_C100n'
    for ext in ('.csv', '_parametros.txt', '.xlsx', '.png'):
        assert os.path.exists(str(base) + ext), ext
    with open(str(base) + '.csv', encoding='utf-8-sig') as fh:
        lineas = fh.read().splitlines()
    assert '# Circuito: RC serie' in lineas and '# R nominal (Ω): 1000' in lineas
    assert len([l for l in lineas if not l.startswith('#')]) == 6       # cabecera + 5 puntos
    with open(str(base) + '_parametros.txt', encoding='utf-8') as fh:
        txt = fh.read()
    assert 'Estado: completo' in txt and 'Ajuste RC serie' in txt
    assert p.ajuste is not None and p.ajuste[1]['R'] == pytest.approx(1e3, rel=0.05)
    assert ventana.gestor.estado('lcr')[0] == 'simulado' and p.b_iniciar.isEnabled()
    # una segunda medida igual no pisa la primera
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 30)
    assert os.path.exists(str(base) + '_2.csv')


def test_pausa_y_parada(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 40)
    p.b_iniciar.click()
    esperar(lambda: len(p.medidas) >= 2, 20)
    p.b_pausa.click()
    assert p.b_pausa.text() == 'Reanudar'
    esperar(lambda: "En pausa" in p.registro.toPlainText(), 30)   # el punto en curso ya ha terminado
    n = len(p.medidas)
    QtCore_esperar_ms(800)
    assert len(p.medidas) == n                     # en pausa no se mide
    p.b_pausa.click()
    esperar(lambda: len(p.medidas) > n, 20)
    p.b_parar.click()
    esperar(lambda: not p.ocupada(), 20)
    assert len(p.medidas) < 40
    base = str(tmp_path / 'datos' / 'LCR meter' / 'RC-serie' / 'RC-serie_R1k_C100n')
    with open(base + '_parametros.txt', encoding='utf-8') as fh:
        assert 'Estado: detenido por el usuario' in fh.read()
    with open(base + '.csv', encoding='utf-8-sig') as fh:
        assert len([l for l in fh if not l.startswith('#')]) == len(p.medidas) + 1


def test_error_a_mitad_no_pierde_datos(ventana, dialogos, tmp_path):  # noqa: F811
    p = _conectar(ventana, fallar_tras=3)
    _preparar(p, 10)
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 40)
    assert len(p.medidas) == 3
    assert dialogos and 'están guardados' in dialogos[-1][2]
    base = str(tmp_path / 'datos' / 'LCR meter' / 'RC-serie' / 'RC-serie_R1k_C100n')
    with open(base + '.csv', encoding='utf-8-sig') as fh:
        assert len([l for l in fh if not l.startswith('#')]) == 4
    with open(base + '_parametros.txt', encoding='utf-8') as fh:
        assert 'interrumpido por un error' in fh.read()
    assert ventana.isVisible() and ventana.gestor.conectado('lcr')


def test_valor_nominal_mal_escrito(ventana, dialogos):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 5)
    p.ed_nom['C'][1].setText('cien')
    p.b_iniciar.click()
    assert not p.ocupada() and 'C nominal' in dialogos[-1][2]


def test_circuito_otro(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 3)
    p.cb_circuito.setCurrentText('Otro')
    p.ed_otro.setText('pelicula Au')
    for k in ('R', 'L', 'C'):
        p.ed_nom[k][1].setText('')
    p.ed_nom['R'][1].setText('50')
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 30)
    assert os.path.exists(str(tmp_path / 'datos' / 'LCR meter' / 'pelicula-Au' / 'pelicula-Au_R50.csv'))


def test_sin_instrumento_no_se_puede_medir(ventana):  # noqa: F811
    p = ventana.medida_lcr
    assert not p.b_iniciar.isEnabled() and not p.b_medir.isEnabled()
    assert 'Conexión' in p.lb_inst.text()


def test_medida_puntual(ventana):  # noqa: F811
    p = _conectar(ventana)
    p.ch_continua.setChecked(False)
    p.b_medir.click()
    esperar(lambda: not p.ocupada(), 10)
    assert p.lb_l1.text().startswith('|Z| = ') and p.lb_l2.text().startswith('θ = ')


def test_correccion_abierto(ventana, dialogos):  # noqa: F811
    p = _conectar(ventana)
    p.corregir('OPEN')
    esperar(lambda: not p.ocupada(), 15)
    assert any('Conecta el circuito ABIERTO' in d[2] for d in dialogos)
    assert 'Corrección terminada' in p.registro.toPlainText()


def test_cerrar_durante_un_barrido(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 40)
    p.b_iniciar.click()
    esperar(lambda: len(p.medidas) >= 1, 20)
    ventana.close()
    base = str(tmp_path / 'datos' / 'LCR meter' / 'RC-serie' / 'RC-serie_R1k_C100n')
    with open(base + '_parametros.txt', encoding='utf-8') as fh:
        assert 'Estado: detenido por el usuario' in fh.read()


def QtCore_esperar_ms(ms):
    from PySide6 import QtCore, QtWidgets
    fin = QtCore.QDeadlineTimer(ms)
    while not fin.hasExpired():
        QtWidgets.QApplication.processEvents()
        QtCore.QThread.msleep(10)

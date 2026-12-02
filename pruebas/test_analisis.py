# -*- coding: utf-8 -*-
"""
Fase 5: análisis.

Regresión frente a analizar_csv_7600.py: con los mismos ficheros (todas las medidas que hay en el
pendrive, las que guarda la app y un CSV con el formato del 7600 Plus) y cada circuito, el análisis
nuevo debe dar EXACTAMENTE lo mismo: tabla, puntos usados, ajuste, avisos, texto de resultados y
CSV guardado. Además: comparar medidas, electrodos interdigitados y la pestaña.
"""
import glob
import os

import numpy as np
import pytest

from conftest import RAIZ_TFG, cargar_original
from test_interfaz import app, dialogos, esperar, ventana  # noqa: F401  (fixtures)

from tfg_app.analisis import barridos, comparar, lectores, modelos

# CSV con el formato del pendrive del 7600 Plus («Results to USB»), según el manual y usb7600.py
CSV_7600 = """1000.000000\t\t;frequency
1.000000\t\t;ac signal value
0.000000\t\t;ac signal type
1.000000\t\t;measurment speed
1.000000\t\t;# to average
1.000000\t\t;sweep
0.000000\t\t;sweep parameter
100.000000\t\t;sweep begin
100000.000000\t\t;sweep end
1.000000\t\t;correction status
ENDHEADER
{filas}
"""


def _csv_7600(ruta, R=1e3, C=100e-9, n=25, con_frecuencia=True):
    f = np.logspace(2, 5, n)
    Z = R + 1 / (1j * 2 * np.pi * f * C)
    filas = []
    for fi, z in zip(f, Z):
        mod, th = abs(z), np.degrees(np.angle(z))
        k = 'k' if fi >= 1e3 else ' '
        fv = fi / 1e3 if fi >= 1e3 else fi
        medida = f'|Z|,{mod:.5e},OHMS,THETA,{th:.5f},DEGREES,,,,'
        filas.append(f'Frequency,{fv:.4f},{k},Hz,{medida}' if con_frecuencia else medida)
    with open(ruta, 'w', encoding='latin-1') as fh:
        fh.write(CSV_7600.format(filas='\n'.join(filas)))
    return ruta


@pytest.fixture(scope='module')
def ficheros(tmp_path_factory):
    """Todas las medidas del pendrive + las de la app + CSV del 7600."""
    d = tmp_path_factory.mktemp('ficheros')
    out = []
    for patron in ('LCR meter/datos/*/*.csv', 'Lock IN/datos/*/*.csv', 'datos 10k y 10 nf/*/*.csv'):
        out += sorted(glob.glob(str(RAIZ_TFG.parent / patron if patron.startswith('datos 10k') else
                                    RAIZ_TFG / patron)))
    out.append(_csv_7600(str(d / '20-100000.CSV')))
    out.append(_csv_7600(str(d / 'SIN_FREQ.CSV'), con_frecuencia=False))
    # una medida de cada pestaña de la app (simuladas)
    from tfg_app.instrumentos.lcr7600 import LCR7600Simulado, ModeloDUT
    from tfg_app.instrumentos.sr830 import SR830Simulado
    from tfg_app.medidas import lcr as mlcr
    from tfg_app.medidas import lockin as mli
    from tfg_app.medidas.fichero import FicheroMedida
    fm = FicheroMedida(str(d / 'RC-serie_R1k_C100n'), {'Circuito': 'RC serie'})
    lcr = LCR7600Simulado(ModeloDUT('RC serie', 1e3, 100e-9))
    mlcr.barrido(lcr, dict(primario='Z', secundario='P', tipo_ac='V', nivel=1.0, frecuencia=1e3,
                           precision='Rapida', rango='AUTO', promedios=1, retardo_ms=0), 'f',
                 mlcr.lista_barrido(100, 1e5, 8), lambda: False, lambda: None,
                 lambda i, m: fm.anadir(mlcr.fila_de_medida(m)), log=lambda t: None)
    fm.cerrar()
    out.append(fm.ruta_csv)
    cfg = mli.Configuracion(f_inicio=10, f_fin=10e3, puntos=8, Rs=1e3)
    fm = FicheroMedida(str(d / 'RC-paralelo_R10k_C10n'), mli.parametros(cfg, 'RC paralelo', 'SIM', 'simulación'))
    mli.barrido(SR830Simulado('RC paralelo', R=1e4, C=1e-8, Rs=1e3, semilla=2), cfg, lambda: False, lambda: None,
                lambda r: fm.anadir(mli.fila_csv(r)), log=lambda t: None)
    fm.cerrar({'Barrido (Hz)': mli.texto_barrido(cfg, 8)})
    out.append(fm.ruta_csv)
    return out


@pytest.fixture(scope='module')
def original():
    if not (RAIZ_TFG / 'LCR meter' / 'analizar_csv_7600.py').is_file():
        pytest.skip('No están los scripts originales')
    import sys
    sys.path.insert(0, str(RAIZ_TFG / 'LCR meter'))
    try:
        yield cargar_original('LCR meter', 'analizar_csv_7600.py')
    finally:
        sys.path.remove(str(RAIZ_TFG / 'LCR meter'))


def _igual(a, b, donde):
    """Igualdad exacta que admite nan y arrays dentro de dicts y listas."""
    if isinstance(a, dict):
        assert isinstance(b, dict) and list(a) == list(b), donde
        for k in a:
            _igual(a[k], b[k], f'{donde}.{k}')
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), donde
        for i, (x, y) in enumerate(zip(a, b)):
            _igual(x, y, f'{donde}[{i}]')
    elif isinstance(a, np.ndarray) or isinstance(b, np.ndarray):
        np.testing.assert_array_equal(np.asarray(a), np.asarray(b), err_msg=donde)
    elif isinstance(a, float) and isinstance(b, float) and np.isnan(a):
        assert np.isnan(b), donde
    else:
        assert a == b, donde


CIRCUITOS = ['RC serie', 'RC paralelo', 'RLC serie', 'RLC paralelo', 'R', 'Sin ajuste']


def test_hay_ficheros(ficheros):
    assert len(ficheros) >= 4          # en GitHub solo están los generados aquí


@pytest.mark.parametrize('circuito', CIRCUITOS)
def test_mismo_analisis_que_el_original(original, ficheros, circuito):
    probados = 0
    for ruta in ficheros:
        for fmin, fmax, nom in ((None, None, None), (200.0, 5e4, {'R': 1e3, 'C': 1e-7})):
            try:
                viejo = original.analizar(ruta, circuito, fmin, fmax, nom)
            except Exception as e:                    # si el original no puede, el nuevo tampoco
                with pytest.raises(type(e)):
                    barridos.analizar(ruta, circuito, fmin, fmax, nom)
                continue
            nuevo = barridos.analizar(ruta, circuito, fmin, fmax, nom)
            donde = f'{os.path.basename(ruta)} / {circuito}'
            for k in ('nombre', 'f', 'Z', 'usar', 'cols', 'ajuste', 'avisos', 'caracteristicas', 'nominales'):
                _igual(nuevo[k], viejo[k], f'{donde}: {k}')
            _igual(nuevo['datos']['cabecera'], viejo['datos']['cabecera'], f'{donde}: cabecera')
            assert barridos.texto_resultados(nuevo) == original.texto_resultados(viejo)
            probados += 1
    assert probados >= len(ficheros)


def test_mismo_csv_de_resultados(original, ficheros, tmp_path):
    from matplotlib.figure import Figure
    for ruta in ficheros[:3] + ficheros[-4:]:
        try:
            viejo = original.analizar(ruta, 'RC serie')
        except Exception:
            continue
        nuevo = barridos.analizar(ruta, 'RC serie')
        bv = original.guardar_resultados(viejo, Figure(), 'x', str(tmp_path / 'v'))
        bn = barridos.guardar_resultados(nuevo, str(tmp_path / 'n'), Figure(), 'x')
        with open(bv + '.csv', encoding='utf-8') as a, open(bn + '.csv', encoding='utf-8') as b:
            assert a.read() == b.read()
        for ext in ('_parametros.txt', '.png', '_bode.png', '_nyquist.png', '.xlsx'):
            assert os.path.exists(bn + ext), ext
        os.remove(bv + '.csv')
        os.remove(bn + '.csv')


@pytest.mark.parametrize('escala', list(barridos.ESCALAS_NYQUIST))
def test_las_figuras_se_dibujan(ficheros, escala):
    from matplotlib.figure import Figure
    for ruta in ficheros[-4:]:
        for circuito in ('RC serie', 'Sin ajuste', 'R'):
            res = barridos.analizar(ruta, circuito)
            res['escala_nyquist'] = escala
            barridos.dibujar_todo(Figure(figsize=(12, 12), layout='constrained'), res)


def test_formato_7600_y_frecuencia_reconstruida(ficheros):
    res = barridos.analizar(ficheros[-4], 'RC serie')         # 20-100000.CSV
    assert res['datos']['formato'] == '7600' and len(res['f']) == 25
    assert res['ajuste']['valores']['R'] == pytest.approx(1e3, rel=1e-3)
    assert res['ajuste']['valores']['C'] == pytest.approx(1e-7, rel=1e-3)
    sin_f = barridos.analizar(ficheros[-3], 'RC serie')       # SIN_FREQ.CSV
    assert sin_f['datos']['frecuencia_reconstruida']
    assert any('reconstruido' in a for a in sin_f['avisos'])


def test_excel_igual_que_csv(tmp_path):
    from openpyxl import Workbook
    f = np.logspace(2, 5, 10)
    Z = 1e3 + 1 / (1j * 2 * np.pi * f * 1e-7)
    wb = Workbook()
    h = wb.active
    h.append(['f (Hz)', "Z' (Ω)", "Z'' (Ω)"])
    for fi, z in zip(f, Z):
        h.append([float(fi), float(z.real), float(z.imag)])
    wb.save(tmp_path / 'tabla.xlsx')
    d = lectores.leer_csv_7600(str(tmp_path / 'tabla.xlsx'))
    np.testing.assert_allclose(d['f'], f)
    np.testing.assert_allclose(d['p'], np.abs(Z))


def test_comparar(ficheros):
    from matplotlib.figure import Figure
    medidas = [comparar.cargar(r) for r in ficheros[-4:]]
    for mag in comparar.MAGNITUDES:
        comparar.dibujar(Figure(), medidas, mag, 'prueba')
    comparar.dibujar(Figure(), [], 'Cs')


def test_modelos_del_hub():
    assert modelos.comprobar_coherencia()


# ==============================================================================
# PESTAÑA
# ==============================================================================

def test_pestana_analiza_guarda_y_exporta(ventana, dialogos, ficheros, tmp_path, monkeypatch):  # noqa: F811
    from PySide6 import QtWidgets
    p = ventana.analisis.barrido
    p.cb_fich.setEditText(ficheros[-4])
    p.cb_circ.setCurrentText('RC serie')
    p.ed_nom['R'].setText('1k')
    assert p.analizar()
    assert 'Ajuste RC serie' in p.txt.toPlainText() and 'nominal 1.0000 kΩ' in p.txt.toPlainText()
    assert p.tabla.rowCount() == 25 and p.b_gu.isEnabled()
    # fuera de la carpeta de datos: LCR meter\RC-serie\analisis
    assert p.carpeta().endswith(os.path.join('LCR meter', 'RC-serie', 'analisis'))
    base = p.guardar()
    assert base and os.path.exists(base + '_nyquist.png')
    destino = str(tmp_path / 'figura.pdf')
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getSaveFileName', lambda *a, **k: (destino, 'PDF (*.pdf)'))
    from tfg_app.ui.pestana_analisis import exportar_figura
    assert exportar_figura(p, p.fig, 'x') == destino and os.path.getsize(destino) > 1000


def test_fichero_que_no_se_puede_analizar(ventana, dialogos, tmp_path):  # noqa: F811
    malo = tmp_path / 'malo.csv'
    malo.write_text('a;b\n1;2\n', encoding='utf-8')
    p = ventana.analisis.barrido
    p.cb_fich.setEditText(str(malo))
    assert p.analizar() is False
    assert dialogos[-1][1] == 'No se pudo analizar' and ventana.isVisible()


def test_comparar_en_la_pestana(ventana, dialogos, ficheros):  # noqa: F811
    from PySide6 import QtCore
    c = ventana.analisis.comparar
    errores = c.anadir(ficheros[-4:] + [ficheros[-4]])       # repetido: no se añade dos veces
    assert not errores and c.lista.count() == 4
    c.lista.item(0).setCheckState(QtCore.Qt.Unchecked)
    assert len(c.marcadas()) == 3
    assert c.anadir(['no_existe.csv'])


def test_electrodos(ventana):  # noqa: F811
    e = ventana.analisis.electrodos
    e.ed['N'].setText('101')
    e.ed['L'].setText('1000')
    e.ed['w'].setText('10')
    e.ed['s'].setText('10')
    e.ed['C'].setText('5p')
    e.ed['C_aire'].setText('2p')
    G = e.calcular()
    assert G == pytest.approx(modelos.geometria_olthuis(101, 1e-3, 1e-5, 1e-5)[0])
    assert 'εr de la muestra' in e.txt.toPlainText()


def test_analizar_esta_medida_desde_lcr(ventana, tmp_path):  # noqa: F811
    from test_medida_lcr import _conectar, _preparar
    p = _conectar(ventana)
    _preparar(p, 6)
    assert not p.b_analizar.isEnabled()
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 30)
    p.b_analizar.click()
    assert ventana.pestanas.currentWidget() is ventana.analisis
    res = ventana.analisis.barrido.res
    assert res is not None and res['circuito'] == 'RC serie'
    assert res['ajuste']['valores']['R'] == pytest.approx(1e3, rel=0.05)
    # junto a la medida, en «analisis»
    assert ventana.analisis.barrido.carpeta() == str(tmp_path / 'datos' / 'LCR meter' / 'RC-serie' / 'analisis')


def test_analizar_esta_medida_desde_lockin(ventana):  # noqa: F811
    from test_medida_lockin import _conectar, _preparar
    p = _conectar(ventana)
    _preparar(p, 6)
    p.grupo_circuito.cb_circuito.setCurrentText('C')
    p.grupo_circuito.ed_nom['C'][1].setText('100n')
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 30)
    p.b_analizar.click()
    res = ventana.analisis.barrido.res
    assert res['circuito'] == 'RC serie' and res['nominales'] == {'C': 1e-7}   # C sola -> RC serie

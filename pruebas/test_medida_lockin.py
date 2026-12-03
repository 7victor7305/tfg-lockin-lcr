# -*- coding: utf-8 -*-
"""
Fase 4: medida con el Lock-in SR830.

- El barrido manda EXACTAMENTE lo mismo que medir() de medir_lockin.py (comandos, esperas y orden),
  con un reloj falso para que las esperas sean deterministas.
- El CSV tiene las mismas filas (texto idéntico) y el _parametros.txt las mismas claves.
- El lector de analizar_csv_7600.py abre los CSV nuevos.
- La pestaña completa con el SR830 simulado: barrido, pausa, parada y error a mitad.
"""
import os
import time

import numpy as np
import pytest

from conftest import RAIZ_TFG, cargar_original
from test_equivalencia_original import grabadora  # noqa: F401  (fixture)
from test_interfaz import app, dialogos, esperar, ventana  # noqa: F401  (fixtures)
from test_medida_lcr import QtCore_esperar_ms

from tfg_app.medidas import lockin as medida
from tfg_app.medidas.fichero import FicheroMedida

SIN_CONEXION = ('abre', 'atributo', 'close', 'clear')     # abrir/cerrar la sesión VISA


@pytest.fixture
def reloj(grabadora, monkeypatch):  # noqa: F811
    """time.time falso que avanza con time.sleep (las esperas de τ no tardan de verdad)."""
    ahora = [1000.0]

    def dormir(s):
        grabadora.append(('pausa', round(float(s), 9)))
        ahora[0] += float(s)

    monkeypatch.setattr(time, 'sleep', dormir)
    monkeypatch.setattr(time, 'time', lambda: ahora[0])
    return grabadora


def _solo_instrumento(grabacion):
    return [r for r in grabacion if r[0] not in SIN_CONEXION]


def _sin_slvl(grabacion):
    """La app añade una sola consulta SLVL? justo después de SLVL (no está en el original):
    se comprueba su sitio y se quita para comparar el resto con el script original."""
    i = grabacion.index(('consulta', 'SLVL?'))
    assert grabacion[i - 1][:2] == ('escribe', grabacion[i - 1][1]) and grabacion[i - 1][1].startswith('SLVL ')
    resto = grabacion[:i] + grabacion[i + 1:]
    assert ('consulta', 'SLVL?') not in resto
    return resto


CASOS = [
    dict(f_inicio=10, f_fin=1000, puntos=3, promedios=2, pendiente=24),
    dict(f_inicio=0.05, f_fin=50, puntos=4, promedios=1, pendiente=12, tau=0.3, logaritmico=False),
    dict(f_inicio=100, f_fin=100e3, puntos=3, promedios=3, pendiente=6, autorango=False,
         sensibilidad=20e-3, ciclos_tau=3, correccion_fase=1.5, Rs=1e3, Cp_pF=80, Rsrc=50, amplitud=0.25),
]


@pytest.mark.parametrize('recurso', ['GPIB0::8::INSTR', 'ASRL3::INSTR'])
@pytest.mark.parametrize('caso', CASOS)
def test_barrido_mismos_comandos_y_mismo_csv(reloj, tmp_path, recurso, caso):
    original = cargar_original('Lock IN', 'medir_lockin.py')
    from tfg_app.instrumentos.sr830 import SR830

    # --- original: medir() abre, mide, cierra y guarda el CSV al final
    cfg_o = original.Configuracion(circuito='RC serie', recurso=recurso, R_nom=1e3, C_nom=1e-7,
                                   carpeta=str(tmp_path / 'original'), nombre='o', **caso)
    ruta_o = original.medir(cfg_o, registro=lambda t: None)
    grabacion_original = _solo_instrumento(reloj)

    # --- nuevo: conexión ya abierta (pestaña Conexión) + barrido con CSV punto a punto
    li = SR830(recurso)
    reloj.clear()
    cfg = medida.Configuracion(**caso)
    base = str(tmp_path / 'nuevo' / 'n')
    fm = FicheroMedida(base, medida.parametros(cfg, 'RC serie', li.idn, recurso, 1e3, 1e-7))
    filas = []

    def al_punto(fila):
        filas.append(fila)
        fm.anadir(medida.fila_csv(fila))

    assert medida.barrido(li, cfg, lambda: False, lambda: None, al_punto, log=lambda t: None) == 'completo'
    assert _sin_slvl(_solo_instrumento(reloj)) == grabacion_original
    fm.cerrar({'Barrido (Hz)': medida.texto_barrido(cfg, len(filas)), 'Duracion (s)': '0.0'})

    # --- mismas filas de datos, carácter a carácter
    with open(ruta_o, encoding='utf-8') as fh:
        lineas_o = fh.read().splitlines()
    with open(base + '.csv', encoding='utf-8-sig') as fh:
        lineas_n = [l for l in fh.read().splitlines() if not l.startswith('#')]
    assert lineas_n == lineas_o

    # --- _parametros.txt: las claves del original con el mismo valor
    def leer(ruta):
        with open(ruta, encoding='utf-8') as fh:
            return dict(l.rstrip('\n').split(': ', 1) for l in fh if ': ' in l)
    po = leer(ruta_o[:-4] + '_parametros.txt')
    pn = leer(base + '_parametros.txt')
    for k, v in po.items():
        if k in ('Fecha', 'Programa', 'Duracion (s)'):
            assert k in pn
        else:
            assert pn.get(k) == v, k


def test_parar_corta_las_esperas_y_cierra_igual(reloj):
    """Con «Parar» a mitad: deja de medir y manda LOCL 0, como el original."""
    from tfg_app.instrumentos.sr830 import SR830
    li = SR830('GPIB0::8::INSTR')
    reloj.clear()
    n = []
    motivo = medida.barrido(li, medida.Configuracion(f_inicio=10, f_fin=1000, puntos=5),
                            lambda: len(n) >= 2, lambda: None, n.append, log=lambda t: None)
    assert motivo == 'detenido' and len(n) == 2
    assert reloj[-1] == ('escribe', 'LOCL 0')


def test_validacion():
    with pytest.raises(ValueError, match='fuera del rango'):
        medida.validar(medida.Configuracion(f_fin=200e3))
    with pytest.raises(ValueError, match='Amplitud'):
        medida.validar(medida.Configuracion(amplitud=6))
    with pytest.raises(ValueError, match='Rs'):
        medida.validar(medida.Configuracion(Rs=0))
    medida.validar(medida.Configuracion())


def test_el_lector_original_lee_el_csv_nuevo(tmp_path, monkeypatch):
    if not (RAIZ_TFG / 'LCR meter' / 'usb7600.py').is_file():
        pytest.skip('No están los scripts originales')
    monkeypatch.syspath_prepend(str(RAIZ_TFG / 'LCR meter'))
    usb = cargar_original('LCR meter', 'usb7600.py')
    from tfg_app.instrumentos.sr830 import SR830Simulado
    li = SR830Simulado('RC serie', R=1e3, C=1e-7, Rs=1e3, Cp_pF=25, Rsrc=50, semilla=1)
    cfg = medida.Configuracion(f_inicio=10, f_fin=10e3, puntos=6, Rs=1e3)
    base = str(tmp_path / 'RC-serie_R1k_C100n')
    fm = FicheroMedida(base, medida.parametros(cfg, 'RC serie', li.idn, 'simulación', 1e3, 1e-7))
    filas = []
    medida.barrido(li, cfg, lambda: False, lambda: None,
                   lambda f: (filas.append(f), fm.anadir(medida.fila_csv(f))), log=lambda t: None)
    fm.cerrar({'Barrido (Hz)': medida.texto_barrido(cfg, len(filas))})
    datos = usb.leer_csv_generico(base + '.csv')
    assert datos is not None
    f_leida = np.asarray(datos['f'] if 'f' in datos else datos['frecuencia'])
    np.testing.assert_allclose(f_leida, [r['f'] for r in filas], rtol=1e-7)
    # la impedancia medida (simulada) es la del RC serie nominal
    Z = np.array([r['Z'] for r in filas])
    Zn = 1e3 + 1 / (1j * 2 * np.pi * f_leida * 1e-7)
    np.testing.assert_allclose(np.abs(Z), np.abs(Zn), rtol=0.02)


# ==============================================================================
# LA PESTAÑA COMPLETA (SR830 simulado)
# ==============================================================================

def _conectar(v, fallar_tras=None):
    from tfg_app.instrumentos.sr830 import SR830Simulado
    v.gestor.conectar('sr830', lambda: SR830Simulado('RC paralelo', R=5e3, C=1e-9, fallar_tras=fallar_tras))
    esperar(lambda: v.gestor.estado('sr830')[0] == 'simulado')
    return v.medida_lockin


def _preparar(p, puntos):
    g = p.grupo_circuito
    g.cb_circuito.setCurrentText('RC serie')
    g.ed_nom['R'][1].setText('1k')
    g.ed_nom['C'][1].setText('100n')
    c = p.campos
    c['f_inicio'].setText('10')
    c['f_fin'].setText('10k')
    c['puntos'].setText(str(puntos))
    c['Rs'].setText('1k')
    c['amplitud'].setText('0.5')


def _base(tmp_path):
    return str(tmp_path / 'datos' / 'Lock IN' / 'RC-serie' / 'RC-serie_R1k_C100n')


def test_barrido_completo_guarda_en_lock_in(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 8)
    assert 'Lock IN' in p.grupo_circuito.lb_destino.text()
    p.b_iniciar.click()
    assert ventana.gestor.estado('sr830')[0] == 'midiendo'
    esperar(lambda: not p.ocupada(), 60)
    base = _base(tmp_path)
    for ext in ('.csv', '_parametros.txt', '.xlsx', '.png'):
        assert os.path.exists(base + ext), ext
    with open(base + '.csv', encoding='utf-8-sig') as fh:
        lineas = fh.read().splitlines()
    datos = [l for l in lineas if not l.startswith('#')]
    assert datos[0].split(';') == medida.COLUMNAS and len(datos) == 9
    with open(base + '_parametros.txt', encoding='utf-8') as fh:
        txt = fh.read()
    assert 'Estado: completo' in txt and 'Rs (ohm): 1000' in txt and '8 de 8 puntos' in txt
    # la simulación usa el circuito del formulario: |Z| sale la del RC serie de 1k y 100n
    f = np.array([r['f'] for r in p.filas])
    Z = np.array([r['Z'] for r in p.filas])
    np.testing.assert_allclose(np.abs(Z), np.abs(1e3 + 1 / (1j * 2 * np.pi * f * 1e-7)), rtol=0.02)
    assert ventana.gestor.estado('sr830')[0] == 'simulado' and p.b_iniciar.isEnabled()
    assert '_2.csv' in p.grupo_circuito.lb_destino.text()


def test_pausa_y_parada(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 80)
    p.b_iniciar.click()
    esperar(lambda: len(p.filas) >= 2, 30)
    p.b_pausa.click()
    esperar(lambda: "En pausa" in p.registro.toPlainText(), 30)   # el punto en curso ya ha terminado
    n = len(p.filas)
    QtCore_esperar_ms(600)
    assert len(p.filas) == n
    p.b_pausa.click()
    esperar(lambda: len(p.filas) > n, 30)
    p.b_parar.click()
    esperar(lambda: not p.ocupada(), 30)
    assert len(p.filas) < 80
    with open(_base(tmp_path) + '_parametros.txt', encoding='utf-8') as fh:
        txt = fh.read()
    assert 'Estado: detenido por el usuario' in txt and f'{len(p.filas)} de 80 puntos' in txt


def test_error_a_mitad_no_pierde_datos(ventana, dialogos, tmp_path):  # noqa: F811
    p = _conectar(ventana, fallar_tras=40)
    _preparar(p, 30)
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 60)
    n = len(p.filas)
    assert 0 < n < 30
    assert dialogos and 'están guardados' in dialogos[-1][2]
    with open(_base(tmp_path) + '.csv', encoding='utf-8-sig') as fh:
        assert len([l for l in fh if not l.startswith('#')]) == n + 1
    with open(_base(tmp_path) + '_parametros.txt', encoding='utf-8') as fh:
        assert 'interrumpido por un error' in fh.read()
    assert ventana.isVisible() and ventana.gestor.conectado('sr830')


def test_parametro_fuera_de_rango(ventana, dialogos):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 5)
    p.campos['f_fin'].setText('200k')
    p.b_iniciar.click()
    assert not p.ocupada() and 'fuera del rango' in dialogos[-1][2]


def test_sin_instrumento_no_se_puede_medir(ventana):  # noqa: F811
    p = ventana.medida_lockin
    assert not p.b_iniciar.isEnabled()
    assert 'Conexión' in p.lb_inst.text()


def test_formulario_se_recuerda(ventana):  # noqa: F811
    from tfg_app import config
    p = _conectar(ventana)
    _preparar(p, 4)
    p.cb_pend.setCurrentText('12')
    p.b_iniciar.click()
    esperar(lambda: not p.ocupada(), 30)
    leido, _ = config.cargar()
    m = leido['medida_lockin']
    assert (m['circuito'], m['R'], m['Rs'], m['puntos'], m['pendiente']) == ('RC serie', '1k', '1k', '4', 12)


def test_cerrar_durante_un_barrido(ventana, tmp_path):  # noqa: F811
    p = _conectar(ventana)
    _preparar(p, 80)
    p.b_iniciar.click()
    esperar(lambda: len(p.filas) >= 1, 30)
    ventana.close()
    with open(_base(tmp_path) + '_parametros.txt', encoding='utf-8') as fh:
        assert 'Estado: detenido por el usuario' in fh.read()

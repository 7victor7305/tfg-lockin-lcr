# -*- coding: utf-8 -*-
"""
Interfaz de la Fase 2 (sin pantalla: QT_QPA_PLATFORM=offscreen).

Se crea la ventana, se pulsan los botones como lo haría el usuario y se comprueba el estado de
los instrumentos, los mensajes y el fichero de configuración. Los cuadros de diálogo se sustituyen
por funciones que apuntan el mensaje (si no, bloquearían el test).
"""
import json
import os
import time

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6 import QtCore, QtWidgets  # noqa: E402

from tfg_app import config  # noqa: E402


@pytest.fixture(scope='session')
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def esperar(condicion, segundos=8.0):
    """Procesa eventos hasta que se cumpla la condición (o falla)."""
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        QtWidgets.QApplication.processEvents()
        if condicion():
            return
        QtCore.QThread.msleep(10)
    raise AssertionError('Tiempo de espera agotado')


@pytest.fixture
def dialogos(monkeypatch):
    """Sustituye los cuadros de diálogo: apunta (tipo, título, texto) y responde 'Sí'."""
    vistos = []
    M = QtWidgets.QMessageBox

    def falso(tipo, respuesta=None):
        def f(parent, titulo, texto, *a, **k):
            vistos.append((tipo, titulo, texto))
            return respuesta if respuesta is not None else M.Ok
        return f

    monkeypatch.setattr(M, 'warning', falso('aviso'))
    monkeypatch.setattr(M, 'critical', falso('error'))
    monkeypatch.setattr(M, 'information', falso('info'))
    monkeypatch.setattr(M, 'question', falso('pregunta', M.Yes))
    return vistos


@pytest.fixture
def ventana(app, tmp_path, monkeypatch, dialogos):
    monkeypatch.setenv('TFG_APP_CONFIG_DIR', str(tmp_path / 'cfg'))
    from tfg_app.ui.estilo import aplicar_tema
    from tfg_app.ui.ventana import Ventana
    aplicar_tema(app)
    cfg, _ = config.cargar()
    cfg['carpeta_datos'] = str(tmp_path / 'datos')
    v = Ventana(cfg)
    v.show()
    esperar(lambda: v.conexion.b_drivers.isEnabled() and not v.conexion._buscando)
    yield v
    v.close()
    v.deleteLater()
    QtWidgets.QApplication.processEvents()


def conectar_simulado(v, clave):
    t = v.conexion.tarjetas[clave]
    t.ch_sim.setChecked(True)
    t.b_conectar.click()
    esperar(lambda: v.gestor.estado(clave)[0] == 'simulado')
    return t


def test_pestanas(ventana):
    nombres = [ventana.pestanas.tabText(i) for i in range(ventana.pestanas.count())]
    assert nombres == ['Conexión', 'Medida Lock-in', 'Medida LCR', 'Análisis', 'Ajustes']


def test_drivers_se_muestran(ventana):
    textos = [ind.texto.text() for ind in ventana.conexion.filas_backend.values()]
    assert all('comprobando' not in t for t in textos)
    assert any('pyvisa-py' in t for t in textos)


@pytest.mark.parametrize('clave', ['sr830', 'lcr'])
def test_conectar_y_desconectar_simulado(ventana, clave):
    t = conectar_simulado(ventana, clave)
    assert 'SIMULADO' in t.lb_idn.text()
    assert t.b_conectar.text() == 'Desconectar'
    assert not t.cb_recurso.isEnabled() and not t.ch_sim.isEnabled()
    assert 'Simulado' in ventana.indicadores[clave].texto.text()
    # se recuerda para la próxima vez
    with open(config.fichero_config(), encoding='utf-8') as fh:
        assert json.load(fh)[clave]['simulado'] is True
    t.b_conectar.click()
    esperar(lambda: ventana.gestor.estado(clave)[0] == 'desconectado')
    assert t.b_conectar.text() == 'Conectar' and t.lb_idn.text() == '—'


def test_instrumento_simulado_funciona_desde_el_gestor(ventana):
    conectar_simulado(ventana, 'sr830')
    li = ventana.gestor.instrumento('sr830')
    li.preparar(0.5)
    li.frecuencia(1000)
    x, y = li.xy()
    assert 0 < (x * x + y * y) ** 0.5 < 0.5


def test_numero_mal_escrito_avisa_y_no_conecta(ventana, dialogos):
    t = ventana.conexion.tarjetas['lcr']
    t.ch_sim.setChecked(True)
    t.campos_sim['R'].setText('mil')
    t.b_conectar.click()
    QtWidgets.QApplication.processEvents()
    assert dialogos and 'no es un número' in dialogos[-1][2]
    assert ventana.gestor.estado('lcr')[0] == 'desconectado'


@pytest.mark.parametrize('clave,recurso', [('sr830', 'ASRL250::INSTR'), ('lcr', 'COM250')])
def test_error_de_conexion_no_cierra_la_app(ventana, dialogos, clave, recurso):
    t = ventana.conexion.tarjetas[clave]
    t.ch_sim.setChecked(False)
    t.cb_recurso.setEditText(recurso)
    t.b_conectar.click()
    esperar(lambda: ventana.gestor.estado(clave)[0] == 'error')
    assert dialogos and 'No se ha podido conectar' in dialogos[-1][1]
    assert t.b_conectar.isEnabled() and t.b_conectar.text() == 'Conectar'
    assert ventana.isVisible()


def test_ocupado_bloquea_desconectar_y_buscar(ventana):
    t = conectar_simulado(ventana, 'sr830')
    ventana.gestor.poner_ocupado('sr830', True)
    assert not t.b_conectar.isEnabled()
    assert not ventana.conexion.b_buscar.isEnabled()
    assert 'Midiendo' in ventana.indicadores['sr830'].texto.text()
    ventana.gestor.poner_ocupado('sr830', False)
    assert t.b_conectar.isEnabled() and ventana.conexion.b_buscar.isEnabled()


def test_buscar_instrumentos(ventana):
    ventana.conexion.buscar(sondear_gpib=False)
    esperar(lambda: not ventana.conexion._buscando)
    assert ventana.conexion.lista.count() >= 1
    assert 'recursos' in ventana.conexion.lb_busqueda.text()


def test_ajustes_se_guardan_y_llegan_a_conexion(ventana, tmp_path):
    a = ventana.ajustes
    a.w['sr830']['recurso'].setText('GPIB0::9::INSTR')
    a.w['sr830']['recurso'].textEdited.emit('GPIB0::9::INSTR')
    assert a.hay_cambios()
    a._poner_carpeta(str(tmp_path / 'mis_datos'))
    assert a.guardar()
    assert not a.hay_cambios()
    assert ventana.conexion.tarjetas['sr830'].cb_recurso.currentText() == 'GPIB0::9::INSTR'
    leido, _ = config.cargar()
    assert leido['sr830']['recurso'] == 'GPIB0::9::INSTR'
    assert config.carpeta_datos(leido) == str(tmp_path / 'mis_datos')


def test_carpeta_sin_permiso_no_se_guarda(ventana, dialogos, monkeypatch):
    monkeypatch.setattr(config, 'comprobar_escritura', lambda c: 'No se puede escribir en X')
    assert ventana.ajustes.guardar() is False
    assert 'No se puede escribir' in dialogos[-1][2]


def test_cerrar_con_instrumentos_conectados(ventana):
    conectar_simulado(ventana, 'sr830')
    conectar_simulado(ventana, 'lcr')
    ventana.close()
    assert not ventana.gestor.conectado('sr830') and not ventana.gestor.conectado('lcr')

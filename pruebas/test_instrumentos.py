# -*- coding: utf-8 -*-
"""Simuladores, detección de backends y gestión de errores de los drivers."""
import time

import numpy as np
import pytest

from tfg_app.instrumentos import base, visa
from tfg_app.instrumentos import lcr7600 as lcr
from tfg_app.instrumentos import sr830


@pytest.fixture
def sin_esperas(monkeypatch):
    monkeypatch.setattr(time, 'sleep', lambda s: None)


# ==============================================================================
# SR830 simulado
# ==============================================================================

@pytest.mark.parametrize('circuito', sr830.CIRCUITOS)
def test_sr830_simulado_recupera_la_impedancia(circuito):
    li = sr830.SR830Simulado(circuito, R=2.2e3, C=47e-9, Rs=1e4, Cp_pF=80, Rsrc=50, semilla=1)
    li.preparar(amplitud=0.5, pendiente=24)
    for f in (20.0, 1e3, 5e4):
        li.frecuencia(f)
        V = complex(*li.xy())
        Z = sr830.Z_desde_V(V, f, 0.5, 1e4, 80, 50)
        Zn = sr830.Z_dut_nominal(circuito, f, 2.2e3, 47e-9)
        assert abs(Z / Zn - 1) < 0.05, (circuito, f, Z, Zn)


def test_sr830_simulado_marca_sobrecarga_y_la_borra_al_leerla():
    li = sr830.SR830Simulado('R', R=1e3, Rs=1e3, semilla=2)
    li.preparar(amplitud=1.0)
    li.sensibilidad(sr830.indice_sensibilidad(1e-3))       # 1 mV de fondo de escala: sobrecarga
    li.xy()
    assert li.sobrecarga() is True
    assert li.sobrecarga() is False
    li.sensibilidad(26)                                     # 1 V
    li.xy()
    assert li.sobrecarga() is False


def test_sr830_simulado_puede_fallar_a_proposito():
    li = sr830.SR830Simulado(fallar_tras=2)
    li.xy()
    li.xy()
    with pytest.raises(base.ErrorTimeout):
        li.xy()


def test_sr830_simulado_cerrado_no_responde():
    li = sr830.SR830Simulado()
    li.cerrar()
    with pytest.raises(base.ErrorInstrumento):
        li.xy()


def test_sr830_simulado_tiene_la_misma_interfaz_que_el_real():
    publicos = lambda c: {n for n in dir(c) if not n.startswith('_')}
    faltan = publicos(sr830.SR830) - publicos(sr830.SR830Simulado) - {'w', 'q'}
    assert not faltan, f'Métodos del real que no tiene el simulado: {faltan}'


# ==============================================================================
# 7600 Plus simulado
# ==============================================================================

@pytest.mark.parametrize('tipo', lcr.ModeloDUT.TIPOS)
def test_lcr_simulado_mide_el_componente(sin_esperas, tipo):
    dut = lcr.ModeloDUT(tipo, R=1e3, C=100e-9, L=10e-3, ruido=1e-4)
    with lcr.LCR7600Simulado(dut) as aparato:
        assert 'SIMULADO' in aparato.idn
        aparato.configurar(frecuencia=1000, primario='Z', secundario='P', nivel=1.0, precision='Media')
        for f in (100.0, 1e3, 1e5):
            aparato.fijar_frecuencia(f)
            m = aparato.medir()
            Z = lcr.Z_desde_parametros('Z', m['primario'], 'P', m['secundario'], f)
            assert abs(Z / dut.Z_ideal(f) - 1) < 1e-2
            assert m['frecuencia'] == f and m['p_codigo'] == 'Z' and m['s_codigo'] == 'P'


def test_lcr_simulado_otras_parejas(sin_esperas):
    dut = lcr.ModeloDUT('RC paralelo', R=1e4, C=1e-9, ruido=0)
    with lcr.LCR7600Simulado(dut) as aparato:
        aparato.configurar(frecuencia=2e3, primario='CP', secundario='RP')
        m = aparato.medir()
        assert m['primario'] == pytest.approx(1e-9, rel=1e-4)
        assert m['secundario'] == pytest.approx(1e4, rel=1e-4)
        aparato.configurar(secundario='N')
        assert np.isnan(aparato.medir()['secundario'])


def test_lcr_simulado_error_de_comunicacion(sin_esperas):
    with lcr.LCR7600Simulado(fallar_tras=1) as aparato:
        aparato.configurar(frecuencia=1000, primario='Z', secundario='P')
        aparato.medir()
        with pytest.raises(base.ErrorComunicacion):
            aparato.medir()


def test_lcr_simulado_correccion(sin_esperas):
    with lcr.LCR7600Simulado() as aparato:
        mensajes = []
        assert aparato.calibrar('OPEN', lambda m: mensajes.append(m) or True) is True
        assert 'Open' in mensajes[0]
        assert aparato.calibrar('SHORT', lambda m: False) is False


# ==============================================================================
# Backends y errores de conexión
# ==============================================================================

def test_estado_backends_no_lanza_errores():
    estado = visa.estado_backends()
    assert set(estado) == {'NI-VISA', 'NI-488.2', 'pyvisa-py'}
    assert estado['pyvisa-py'][0], 'pyvisa-py debería ir incluido'
    assert isinstance(visa.texto_ayuda(estado), str)


def test_listar_recursos_no_lanza_errores():
    assert isinstance(visa.listar_recursos(sondear_gpib=False), list)
    assert isinstance(visa.puertos_serie(), list)


def test_normalizar_recursos():
    assert visa.normalizar(' com7 ') == 'ASRL7::INSTR'
    assert visa.es_serie('COM3') and not visa.es_serie('GPIB0::8::INSTR')
    assert visa.es_gpib('GPIB0::8::INSTR') and visa.es_gpib('GPIB::4')


@pytest.mark.skipif(visa._gestor('') is not None or visa.ni4882_disponible(),
                    reason='este PC tiene un driver GPIB instalado')
@pytest.mark.parametrize('clase,recurso', [(sr830.SR830, 'GPIB0::8::INSTR'),
                                           (lcr.LCR7600Real, 'GPIB0::4::INSTR')])
def test_sin_driver_gpib_da_un_mensaje_claro(clase, recurso):
    with pytest.raises(base.ErrorBackend) as e:
        clase(recurso)
    assert 'NI-488.2' in str(e.value)


@pytest.mark.parametrize('clase', [sr830.SR830, lcr.LCR7600Real])
def test_puerto_serie_inexistente_da_error_de_conexion(clase):
    with pytest.raises(base.ErrorInstrumento):
        clase('ASRL250::INSTR')

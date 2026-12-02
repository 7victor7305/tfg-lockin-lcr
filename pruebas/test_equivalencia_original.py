# -*- coding: utf-8 -*-
"""
Los drivers nuevos deben mandar EXACTAMENTE lo mismo que los scripts originales.

Se conecta un instrumento falso que graba todo lo que recibe (comandos, consultas, atributos
de configuración y pausas con time.sleep) y se compara la grabación del script original con la
del driver nuevo haciendo las mismas operaciones.
"""
import time

import numpy as np
import pytest

from conftest import cargar_original

FETC_7600 = 'Z\t1.00000E+03\tΩ\tθ\t-4.50000E+01\t°\t\t\t\t'
RESPUESTAS = {
    '*IDN?': 'Stanford_Research_Systems,SR830,s/n00000,ver1.07',
    'SENS?': '20',
    'SNAP? 1,2': '1.234e-03,-5.6e-04',
    'LIAS?': '0',
}


class InstrumentoGrabador:
    """Recurso falso que apunta en self.registro todo lo que se le hace."""

    def __init__(self, registro, respuestas):
        object.__setattr__(self, 'registro', registro)
        object.__setattr__(self, 'respuestas', respuestas)

    def __setattr__(self, nombre, valor):
        self.registro.append(('atributo', nombre, str(valor)))
        object.__setattr__(self, nombre, valor)

    def write(self, cmd):
        self.registro.append(('escribe', cmd))

    def query(self, cmd):
        self.registro.append(('consulta', cmd))
        return self.respuestas.get(cmd, FETC_7600 if cmd.startswith('FETC') else '1')

    def read(self):
        self.registro.append(('lee',))
        return 'Complete'

    def clear(self):
        self.registro.append(('clear',))

    def close(self):
        self.registro.append(('close',))


@pytest.fixture
def grabadora(monkeypatch):
    """Sustituye pyvisa.ResourceManager y time.sleep por versiones que graban en una lista."""
    import pyvisa
    from tfg_app.instrumentos import visa

    registro = []

    class GestorFalso:
        def __init__(self, *a, **k):
            self.visalib = object()             # «NI-VISA» falso (no es pyvisa-py)

        def open_resource(self, recurso):
            registro.append(('abre', recurso))
            return InstrumentoGrabador(registro, RESPUESTAS)

        def list_resources(self):
            return ()

    monkeypatch.setattr(pyvisa, 'ResourceManager', GestorFalso)
    monkeypatch.setattr(time, 'sleep', lambda s: registro.append(('pausa', round(float(s), 9))))
    monkeypatch.setattr(visa, '_gestores', {})
    return registro


# ==============================================================================
# SR830 frente a Lock IN\medir_lockin.py
# ==============================================================================

def _secuencia_sr830(li, preparar):
    preparar(li)
    li.frecuencia(1234.56789)
    li.acople(True)
    li.acople(False)
    li.constante(9)
    li.sensibilidad(22)
    li.sensibilidad()
    li.xy()
    li.sobrecarga()
    li.cerrar()


@pytest.mark.parametrize('recurso', ['GPIB0::8::INSTR', 'ASRL3::INSTR'])
@pytest.mark.parametrize('amplitud,pendiente', [(1.0, 24), (0.0123456, 12), (5.0, 6)])
def test_sr830_mismos_comandos(grabadora, recurso, amplitud, pendiente):
    original = cargar_original('Lock IN', 'medir_lockin.py')
    from tfg_app.instrumentos.sr830 import SR830

    cfg = original.Configuracion(amplitud=amplitud, pendiente=pendiente)
    _secuencia_sr830(original.SR830(recurso), lambda li: li.preparar(cfg))
    grabacion_original = list(grabadora)
    grabadora.clear()

    _secuencia_sr830(SR830(recurso), lambda li: li.preparar(amplitud, pendiente))
    assert grabadora == grabacion_original


def test_sr830_tablas_iguales():
    original = cargar_original('Lock IN', 'medir_lockin.py')
    from tfg_app.instrumentos import sr830
    assert sr830.CONSTANTES == original.CONSTANTES
    assert sr830.SENSIBILIDADES == original.SENSIBILIDADES
    assert sr830.PENDIENTES == original.PENDIENTES
    assert sr830.ESPERA_TAU == original.ESPERA_TAU
    assert (sr830.F_MIN_HZ, sr830.F_MAX_HZ, sr830.V_MIN, sr830.V_MAX) == \
           (original.F_MIN_HZ, original.F_MAX_HZ, original.V_MIN, original.V_MAX)


@pytest.mark.parametrize('f', [1e-3, 0.05, 0.3, 1, 7.7, 33, 100, 333, 1e3, 1e4, 1.02e5])
@pytest.mark.parametrize('tau,ciclos', [(0.0, 10.0), (0.0, 3.0), (0.1, 10.0), (2.0, 10.0)])
def test_sr830_misma_constante_de_tiempo(f, tau, ciclos):
    original = cargar_original('Lock IN', 'medir_lockin.py')
    from tfg_app.instrumentos.sr830 import indice_tau
    cfg = original.Configuracion(tau=tau, ciclos_tau=ciclos)
    assert indice_tau(f, tau, ciclos) == original._indice_tau(cfg, f)


def test_sr830_mismo_calculo_de_impedancia():
    original = cargar_original('Lock IN', 'medir_lockin.py')
    from tfg_app.instrumentos import sr830
    f = np.logspace(0, 5, 30)
    for circuito in sr830.CIRCUITOS:
        cfg = original.Configuracion(circuito=circuito, amplitud=0.7, Rs=1e4, Cp_pF=80, Rsrc=50,
                                     correccion_fase=0.3, R_nom=2.2e3, C_nom=47e-9)
        np.testing.assert_allclose(sr830.Z_dut_nominal(circuito, f, 2.2e3, 47e-9),
                                   original.Z_dut_nominal(cfg, f))
        V = (1e-3 + 2e-4j) * np.ones_like(f)
        np.testing.assert_allclose(sr830.Z_desde_V(V, f, 0.7, 1e4, 80, 50, 0.3),
                                   original.Z_desde_V(cfg, f, V))


# ==============================================================================
# 7600 Plus frente a LCR meter\lcr7600.py
# ==============================================================================

def _secuencia_lcr(lcr):
    lcr.configurar(frecuencia=1234.5, primario='Z', secundario='P', nivel=1.0, tipo_ac='V',
                   precision='Media', rango='AUTO', promedios=3, retardo_ms=12.6)
    lcr.medir()
    lcr.fijar_frecuencia(5)                 # por debajo del mínimo: se recorta a 10 Hz
    lcr.fijar_frecuencia(3e6)               # por encima del máximo
    lcr.configurar(precision='Lenta', primario='CS', secundario='DF', bias='OFF', mediana=True)
    lcr.medir()
    lcr.configurar(tipo_ac='I', nivel=0.5, precision='Rapida', secundario='N')
    lcr.medir(espera_extra=0.3)
    lcr.calibrar('OPEN', lambda msg: True)
    lcr.calibrar('SHORT', lambda msg: False)
    lcr.cerrar()


@pytest.mark.parametrize('recurso', ['GPIB0::4::INSTR', 'ASRL3::INSTR'])
def test_lcr_mismos_comandos_y_pausas(grabadora, recurso):
    original = cargar_original('LCR meter', 'lcr7600.py')
    from tfg_app.instrumentos.lcr7600 import LCR7600Real

    lcr = original.LCR7600(recurso, log=None)
    lcr.idn()                    # el driver nuevo pide *IDN? al conectar; la interfaz original, justo después
    _secuencia_lcr(lcr)
    grabacion_original = list(grabadora)
    grabadora.clear()

    _secuencia_lcr(LCR7600Real(recurso))
    assert grabadora == grabacion_original


FETCH_DE_PRUEBA = [
    FETC_7600,
    'Cs\t9.69000E-09\tF\tD\t5.30000E-03\t\tBin\t1',
    'Cs 9.69 nF D 0.0053',
    '1.0E+003,2.0E+000',
    'Rs\t1,234\tkOhm\tXs\t-56\tOhm',
    'Z 1.5E3 Ohm P 0.5 rad',
    'Lp\t2.2E-03\tH',
]


@pytest.mark.parametrize('texto', FETCH_DE_PRUEBA)
@pytest.mark.parametrize('secundario', ['P', 'N', None])
def test_lcr_misma_interpretacion_de_fetch(texto, secundario):
    original = cargar_original('LCR meter', 'lcr7600.py')
    from tfg_app.instrumentos.lcr7600 import interpretar_fetch
    try:
        viejo = original.interpretar_fetch(texto, 'Z', secundario)
    except ValueError:                                # si el original no lo entiende, el nuevo tampoco
        with pytest.raises(ValueError):
            interpretar_fetch(texto, 'Z', secundario)
        return
    nuevo = interpretar_fetch(texto, 'Z', secundario)
    assert nuevo.keys() == viejo.keys()
    for k in nuevo:                                   # nan == nan es falso: se compara aparte
        if isinstance(viejo[k], float) and np.isnan(viejo[k]):
            assert np.isnan(nuevo[k]), k
        else:
            assert nuevo[k] == viejo[k], k


def test_lcr_mismas_magnitudes():
    original = cargar_original('LCR meter', 'lcr7600.py')
    from tfg_app.instrumentos import lcr7600
    assert lcr7600.PARAMETROS == original.PARAMETROS
    f = np.logspace(1, 6, 25)
    Z = (1e3 - 2e3j) * (1 + 0.1 * np.sin(f))
    nuevo, viejo = lcr7600.parametros_desde_Z(Z, f), original.parametros_desde_Z(Z, f)
    assert nuevo.keys() == viejo.keys()
    for k in nuevo:
        np.testing.assert_array_equal(nuevo[k], viejo[k])
    for a in lcr7600.PARAMETROS:
        for b in lcr7600.PARAMETROS:
            zn = lcr7600.Z_desde_parametros(a, nuevo[a], b, nuevo[b], f)
            zv = original.Z_desde_parametros(a, viejo[a], b, viejo[b], f)
            if zv is None:
                assert zn is None
            else:
                np.testing.assert_array_equal(zn, zv)

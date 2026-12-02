# -*- coding: utf-8 -*-
"""Configuración y lectura de números con prefijos."""
import json
import os

import pytest

from tfg_app import config
from tfg_app.formato import formato_si, leer_numero, texto_numero


@pytest.fixture
def carpeta_cfg(tmp_path, monkeypatch):
    monkeypatch.setenv('TFG_APP_CONFIG_DIR', str(tmp_path))
    return tmp_path


def test_sin_fichero_da_valores_por_defecto(carpeta_cfg):
    cfg, aviso = config.cargar()
    assert aviso == ''
    assert cfg == config.POR_DEFECTO
    assert cfg['sr830']['recurso'] == 'GPIB0::8::INSTR' and cfg['lcr']['recurso'] == 'GPIB0::4::INSTR'


def test_sin_pendrive_usa_documentos(carpeta_cfg, monkeypatch):
    monkeypatch.setenv('TFG_APP_CARPETA_TFG', '')            # «no hay pendrive»
    cfg, _ = config.cargar()
    assert config.carpeta_datos(cfg).endswith('TFG_datos')
    assert config.carpeta_instrumento(cfg, 'lcr').endswith(os.path.join('TFG_datos', 'LCR meter'))
    assert config.carpeta_instrumento(cfg, 'sr830').endswith(os.path.join('TFG_datos', 'Lock IN'))


def test_con_pendrive_usa_su_carpeta_tfg(carpeta_cfg, monkeypatch, tmp_path):
    tfg = tmp_path / 'X' / 'TFG'
    (tfg / 'LCR meter').mkdir(parents=True)
    assert config.es_carpeta_tfg(str(tfg)) and not config.es_carpeta_tfg(str(tmp_path))
    monkeypatch.setenv('TFG_APP_CARPETA_TFG', str(tfg))
    cfg, _ = config.cargar()
    assert config.carpeta_instrumento(cfg, 'lcr') == str(tfg / 'LCR meter')
    cfg['carpeta_datos'] = r'E:\otra'                        # una carpeta elegida manda
    assert config.carpeta_instrumento(cfg, 'sr830') == r'E:\otra\Lock IN'


def test_encuentra_la_carpeta_tfg_del_pendrive(monkeypatch):
    """Ejecutado desde el pendrive (TFG\\app_tfg), encuentra TFG subiendo de carpeta."""
    from conftest import APP
    if not config.es_carpeta_tfg(str(APP.parent)):
        pytest.skip('app_tfg no está dentro de la carpeta TFG del pendrive')
    monkeypatch.delenv('TFG_APP_CARPETA_TFG', raising=False)
    assert os.path.normcase(config.buscar_carpeta_tfg()) == os.path.normcase(str(APP.parent))


def test_guardar_y_cargar(carpeta_cfg):
    cfg, _ = config.cargar()
    cfg['sr830']['recurso'] = 'COM3'
    cfg['lcr']['sim']['R'] = 2200.0
    cfg['carpeta_datos'] = r'E:\TFG\datos'
    config.guardar(cfg)
    leido, aviso = config.cargar()
    assert aviso == ''
    assert leido['sr830']['recurso'] == 'COM3'
    assert leido['lcr']['sim']['R'] == 2200.0
    assert config.carpeta_datos(leido) == r'E:\TFG\datos'
    assert not os.path.exists(config.fichero_config() + '.tmp')


def test_claves_que_faltan_o_de_tipo_raro(carpeta_cfg):
    with open(config.fichero_config(), 'w', encoding='utf-8') as fh:
        json.dump({'sr830': {'recurso': 'GPIB0::9::INSTR', 'timeout_s': 'mucho', 'simulado': 1},
                   'lcr': {'baudios': 4800.0}, 'clave_desconocida': 3}, fh)
    cfg, aviso = config.cargar()
    assert aviso == ''
    assert cfg['sr830']['recurso'] == 'GPIB0::9::INSTR'
    assert cfg['sr830']['timeout_s'] == 10.0               # tipo incorrecto: valor por defecto
    assert cfg['sr830']['simulado'] is False               # 1 no es un booleano
    assert cfg['lcr']['baudios'] == 4800.0
    assert cfg['lcr']['recurso'] == 'GPIB0::4::INSTR'      # faltaba: valor por defecto
    assert 'clave_desconocida' not in cfg


def test_fichero_danado(carpeta_cfg):
    with open(config.fichero_config(), 'w', encoding='utf-8') as fh:
        fh.write('{esto no es json')
    cfg, aviso = config.cargar()
    assert cfg == config.POR_DEFECTO
    assert 'dañado' in aviso
    assert os.path.exists(config.fichero_config() + '.danado')


def test_comprobar_escritura(tmp_path):
    assert config.comprobar_escritura(str(tmp_path / 'nueva' / 'sub')) == ''
    fichero = tmp_path / 'soy_un_fichero'
    fichero.write_text('x')
    assert config.comprobar_escritura(str(fichero)) != ''


@pytest.mark.parametrize('texto,valor', [('1000', 1000), ('1k', 1e3), ('100n', 100e-9), ('2,2u', 2.2e-6),
                                         ('2.2µ', 2.2e-6), ('10m', 10e-3), ('1M', 1e6), (' 25 ', 25),
                                         ('1e-3', 1e-3), ('-3', -3)])
def test_leer_numero(texto, valor):
    assert leer_numero(texto) == pytest.approx(valor)


@pytest.mark.parametrize('texto', ['abc', '1x', 'k', '1,2,3'])
def test_leer_numero_invalido(texto):
    with pytest.raises(ValueError):
        leer_numero(texto)


def test_leer_numero_vacio():
    assert leer_numero('', 7.0) == 7.0
    with pytest.raises(ValueError):
        leer_numero('  ')


@pytest.mark.parametrize('valor', [1e3, 100e-9, 2.2e-6, 10e6, 50.0, 25.0, 0.0, 1.5e-12, 4.7e9])
def test_texto_numero_ida_y_vuelta(valor):
    assert leer_numero(texto_numero(valor)) == pytest.approx(valor)


def test_formato_si():
    assert formato_si(1.5e-9, 'F') == '1.5000 nF'
    assert formato_si(1295.0, 'Ω') == '1.2950 kΩ'
    assert formato_si(-45.0, '°') == '-45 °'

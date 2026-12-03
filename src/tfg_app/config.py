# -*- coding: utf-8 -*-
"""
Configuración del programa: un JSON pequeño en la carpeta del usuario, nunca junto al .exe.

    %APPDATA%\\TFG_Lockin_LCR\\config.json      (p. ej. C:\\Users\\Ana\\AppData\\Roaming\\...)

Para las pruebas se puede cambiar la carpeta con la variable de entorno TFG_APP_CONFIG_DIR.

- Si falta una clave (configuración de una versión anterior) se usa su valor por defecto.
- Si el fichero está dañado se aparta (config.json.danado) y se arranca con los valores por defecto.
- Se escribe en un temporal y se renombra: un corte a mitad no deja el fichero a medias.

Carpeta de datos: vacía = automática. Se usa la carpeta TFG del pendrive (la que contiene
«Lock IN» y «LCR meter»), esté en la letra de unidad que esté; si el pendrive no está conectado,
Documentos\\TFG_datos. Dentro, cada instrumento tiene su subcarpeta y cada circuito la suya:

    <carpeta>\\LCR meter\\RC-serie\\RC-serie_R1k_C100n.csv
    <carpeta>\\Lock IN\\RC-serie\\RC-serie_R10k_C10n.csv
"""
import copy
import json
import os
import sys
from datetime import datetime

NOMBRE_CARPETA = 'TFG_Lockin_LCR'
VERSION = 1

POR_DEFECTO = {
    'version': VERSION,
    'carpeta_datos': '',                 # '' = automática (pendrive TFG o Documentos\TFG_datos)
    'conectar_al_iniciar': False,
    'sr830': {
        'recurso': 'GPIB0::8::INSTR',
        'simulado': False,
        'timeout_s': 10.0,
        'sim': {'circuito': 'RC serie', 'R': 1e3, 'C': 100e-9, 'Rs': 10e6, 'Cp_pF': 25.0, 'Rsrc': 50.0},
    },
    'lcr': {
        'recurso': 'GPIB0::4::INSTR',
        'simulado': False,
        'timeout_s': 10.0,
        'baudios': 9600,
        'sim': {'tipo': 'RC serie', 'R': 1e3, 'C': 100e-9, 'L': 10e-3},
    },
    # último formulario de la pestaña «Medida LCR» (valores por defecto = los de interfaz_lcr.py)
    'medida_lcr': {
        'circuito': 'RC serie', 'otro': '', 'R': '1k', 'C': '100n', 'L': '10m',
        'primario': 'Z', 'secundario': 'P', 'tipo_ac': 'V', 'nivel': '1.0', 'frecuencia': '1000',
        'precision': 'Media', 'rango': 'AUTO', 'promedios': 1, 'retardo_ms': '0',
        'variable': 'f', 'inicio': '20', 'fin': '1M', 'puntos': 41, 'log': True, 'ajuste': '',
    },
    # pestaña «Análisis»: carpeta de resultados ('' = automática, junto a la medida)
    'analisis': {'carpeta': '', 'escala_nyquist': 'puntos', 'magnitud': 'Cs'},
    # último formulario de la pestaña «Medida Lock-in» (valores por defecto = los de medir_lockin.py)
    'medida_lockin': {
        'circuito': 'RC serie', 'otro': '', 'R': '1k', 'C': '100n',
        'f_inicio': '10', 'f_fin': '100k', 'puntos': '40', 'log': True, 'amplitud': '1',
        'Rs': '10M', 'Cp': '25', 'Rsrc': '50', 'fase': '0',
        'tau': '', 'ciclos': '10', 'pendiente': 24, 'promedios': '3', 'autorango': True, 'sensibilidad': 1.0,
        # calibración THRU (circuito en corto): última calibración y si se aplica a las medidas
        'calibracion': '', 'usar_calibracion': False,
    },
}


# ==============================================================================
# CARPETAS
# ==============================================================================

def carpeta_config():
    if os.environ.get('TFG_APP_CONFIG_DIR'):
        return os.environ['TFG_APP_CONFIG_DIR']
    base = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(base, NOMBRE_CARPETA)


def fichero_config():
    return os.path.join(carpeta_config(), 'config.json')


def carpeta_documentos():
    """Documentos del usuario (aunque esté redirigida, p. ej. a OneDrive)."""
    try:
        from PySide6.QtCore import QStandardPaths
        d = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
        if d:
            return os.path.normpath(d)
    except ImportError:
        pass
    return os.path.join(os.path.expanduser('~'), 'Documents')


def carpeta_datos_por_defecto():
    return os.path.join(carpeta_documentos(), 'TFG_datos')


# subcarpeta de cada instrumento (las que ya hay en el pendrive)
SUBCARPETAS = {'sr830': 'Lock IN', 'lcr': 'LCR meter'}


def es_carpeta_tfg(ruta):
    """True si la carpeta contiene «Lock IN» o «LCR meter» (la carpeta TFG del pendrive)."""
    try:
        return any(os.path.isdir(os.path.join(ruta, s)) for s in SUBCARPETAS.values())
    except OSError:
        return False


def _unidades():
    """Letras de las unidades locales, primero las extraíbles. Las de red y los lectores de CD
    se saltan: pueden tardar segundos en responder."""
    if os.name != 'nt':
        return []
    import ctypes
    k32 = ctypes.windll.kernel32
    mascara = k32.GetLogicalDrives()
    extraibles, fijas = [], []
    for i in range(26):
        if mascara & (1 << i):
            letra = chr(65 + i)
            tipo = k32.GetDriveTypeW(f'{letra}:\\')
            if tipo == 2:                                  # DRIVE_REMOVABLE (pendrive)
                extraibles.append(letra)
            elif tipo == 3:                                # DRIVE_FIXED (también discos USB)
                fijas.append(letra)
    return extraibles + fijas


def buscar_carpeta_tfg():
    """Carpeta TFG del pendrive, o '' si no se encuentra.

    1) Si el programa se ejecuta desde dentro de ella (p. ej. F:\\TFG\\app_tfg), esa.
    2) Si no, X:\\TFG en cada unidad (primero las extraíbles).
    Para las pruebas se puede fijar con la variable de entorno TFG_APP_CARPETA_TFG."""
    if 'TFG_APP_CARPETA_TFG' in os.environ:
        return os.environ['TFG_APP_CARPETA_TFG']
    aqui = os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__)
    d = os.path.dirname(aqui)
    while True:
        if es_carpeta_tfg(d):
            return d
        padre = os.path.dirname(d)
        if padre == d:
            break
        d = padre
    if os.name == 'nt':
        import ctypes
        # sin el cuadro «No hay ningún disco en la unidad» si hay un lector de tarjetas vacío
        k32 = ctypes.windll.kernel32
        previo = ctypes.c_uint(0)
        k32.SetThreadErrorMode(0x0001 | 0x8000, ctypes.byref(previo))
        try:
            for letra in _unidades():
                ruta = f'{letra}:\\TFG'
                if es_carpeta_tfg(ruta):
                    return ruta
        finally:
            k32.SetThreadErrorMode(previo.value, None)
    return ''


def carpeta_datos(cfg):
    """Carpeta donde se guardan las medidas: la elegida o, en automático, la carpeta TFG del
    pendrive (o Documentos\\TFG_datos si el pendrive no está)."""
    return cfg.get('carpeta_datos') or buscar_carpeta_tfg() or carpeta_datos_por_defecto()


def carpeta_instrumento(cfg, clave):
    """Carpeta de las medidas de un instrumento ('sr830' o 'lcr')."""
    return os.path.join(carpeta_datos(cfg), SUBCARPETAS[clave])


def comprobar_escritura(carpeta):
    """Crea la carpeta si no existe y prueba a escribir en ella. Devuelve '' si se puede o el error."""
    try:
        os.makedirs(carpeta, exist_ok=True)
        prueba = os.path.join(carpeta, '.prueba_escritura')
        with open(prueba, 'w', encoding='utf-8') as fh:
            fh.write('ok')
        os.remove(prueba)
        return ''
    except OSError as e:
        return f'No se puede escribir en {carpeta}: {e.strerror or e}'


# ==============================================================================
# LECTURA Y ESCRITURA
# ==============================================================================

def _mezclar(defecto, leido):
    """Valores por defecto actualizados con los leídos (solo claves conocidas y de tipo compatible)."""
    out = copy.deepcopy(defecto)
    if not isinstance(leido, dict):
        return out
    for k, v_def in defecto.items():
        if k not in leido:
            continue
        v = leido[k]
        if isinstance(v_def, dict):
            out[k] = _mezclar(v_def, v)
        elif isinstance(v_def, bool):
            if isinstance(v, bool):
                out[k] = v
        elif isinstance(v_def, (int, float)):
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[k] = type(v_def)(v) if isinstance(v_def, float) else v
        elif isinstance(v_def, str):
            if isinstance(v, str):
                out[k] = v
    return out


def cargar():
    """Devuelve (configuración, aviso). aviso es '' o un texto para enseñar al usuario."""
    ruta = fichero_config()
    if not os.path.exists(ruta):
        return copy.deepcopy(POR_DEFECTO), ''
    try:
        with open(ruta, encoding='utf-8') as fh:
            leido = json.load(fh)
        if not isinstance(leido, dict):
            raise ValueError('no es un objeto JSON')
    except (OSError, ValueError) as e:
        apartado = ruta + '.danado'
        try:
            os.replace(ruta, apartado)
        except OSError:
            apartado = ''
        return (copy.deepcopy(POR_DEFECTO),
                f'El fichero de configuración estaba dañado ({e}) y se han restablecido los valores por '
                f'defecto.' + (f' Se ha guardado una copia en {apartado}.' if apartado else ''))
    cfg = _mezclar(POR_DEFECTO, leido)
    cfg['version'] = VERSION
    return cfg, ''


def guardar(cfg):
    """Escribe la configuración (lanza OSError si no se puede)."""
    os.makedirs(carpeta_config(), exist_ok=True)
    ruta = fichero_config()
    tmp = ruta + '.tmp'
    datos = dict(cfg, version=VERSION, guardado=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(datos, fh, indent=2, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, ruta)

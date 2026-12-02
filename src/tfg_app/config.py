# -*- coding: utf-8 -*-
"""
Configuración del programa: un JSON pequeño en la carpeta del usuario, nunca junto al .exe.

    %APPDATA%\\TFG_Lockin_LCR\\config.json      (p. ej. C:\\Users\\Ana\\AppData\\Roaming\\...)

Para las pruebas se puede cambiar la carpeta con la variable de entorno TFG_APP_CONFIG_DIR.

- Si falta una clave (configuración de una versión anterior) se usa su valor por defecto.
- Si el fichero está dañado se aparta (config.json.danado) y se arranca con los valores por defecto.
- Se escribe en un temporal y se renombra: un corte a mitad no deja el fichero a medias.

La carpeta de datos se guarda vacía mientras sea la de por defecto (Documentos\\TFG_datos), así
sigue funcionando si se copia la configuración a otro usuario u otro PC.
"""
import copy
import json
import os
from datetime import datetime

NOMBRE_CARPETA = 'TFG_Lockin_LCR'
VERSION = 1

POR_DEFECTO = {
    'version': VERSION,
    'carpeta_datos': '',                 # '' = Documentos\TFG_datos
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


def carpeta_datos(cfg):
    """Carpeta donde se guardan las medidas (la elegida o la de por defecto)."""
    return cfg.get('carpeta_datos') or carpeta_datos_por_defecto()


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

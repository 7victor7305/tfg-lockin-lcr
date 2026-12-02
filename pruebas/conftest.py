# -*- coding: utf-8 -*-
"""Configuración común de los tests: añade src/ al camino de importación y localiza los
scripts originales del TFG (carpeta hermana de app_tfg en el pendrive)."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / 'src'))

# Raíz del TFG: la carpeta que contiene app_tfg (o la variable de entorno TFG_ORIGINALES)
RAIZ_TFG = Path(os.environ.get('TFG_ORIGINALES', APP.parent))


def cargar_original(*partes):
    """Importa un script original con un nombre de módulo propio (o salta el test si no está)."""
    ruta = RAIZ_TFG.joinpath(*partes)
    if not ruta.is_file():
        pytest.skip(f'No se encuentra el script original {ruta}')
    nombre = 'original_' + '_'.join(p.replace(' ', '_').replace('.py', '') for p in partes)
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

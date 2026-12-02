# -*- coding: utf-8 -*-
"""La autoprueba del .exe (--autoprueba) también pasa desde el código."""
from test_interfaz import app, dialogos, ventana  # noqa: F401  (fixtures)

from tfg_app import autoprueba


def test_autoprueba(ventana, tmp_path):  # noqa: F811
    informe = tmp_path / 'informe.txt'
    assert autoprueba.ejecutar(ventana, str(informe)) == 0
    texto = informe.read_text(encoding='utf-8')
    assert 'RESULTADO: todo correcto' in texto and '[FALLO]' not in texto
    assert texto.count('[OK]') == 8


def test_version():
    from tfg_app import __version__
    from tfg_app.app import main
    assert main(['x', '--version']) == 0 and __version__

# -*- coding: utf-8 -*-
"""Punto de entrada del .exe (PyInstaller): lo mismo que «python -m tfg_app»."""
import sys

from tfg_app.app import main

if __name__ == '__main__':
    sys.exit(main())

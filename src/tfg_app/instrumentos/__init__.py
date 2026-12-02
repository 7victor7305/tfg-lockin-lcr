# -*- coding: utf-8 -*-
"""Drivers de los instrumentos (Fase 1).

Un módulo por instrumento (sr830.py, lcr7600.py), cada uno con una clase real y otra simulada
que ofrecen exactamente los mismos métodos, de modo que el resto del programa no distingue
entre ellas. visa.py se encarga de detectar el backend disponible (NI-VISA, ni4882.dll directo
para GPIB o pyvisa-py para el puerto serie). Este paquete no usa Qt.
"""

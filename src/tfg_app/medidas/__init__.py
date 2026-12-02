# -*- coding: utf-8 -*-
"""Bucles de medida y escritura de CSV (Fases 3 y 4).

Reproducen el comportamiento de los scripts originales (mismos comandos, tiempos de espera y
orden de operaciones). El CSV se escribe punto a punto para no perder datos si la comunicación
falla a mitad de un barrido. El hilo de trabajo (QThread) que los ejecuta está en trabajador.py.
"""

# -*- coding: utf-8 -*-
"""
Gestor de los instrumentos conectados.

Es el único dueño de los objetos SR830 / LCR7600: la pestaña Conexión le pide conectar o
desconectar, y las pestañas de medida (Fases 3 y 4) le piden el instrumento y lo marcan como
ocupado mientras miden. Todo lo que puede tardar (abrir la conexión, *IDN?, cerrar) se hace en un
hilo aparte, así un instrumento apagado (timeout de 10 s) no congela la ventana.

Claves: 'sr830' y 'lcr'. Estados: desconectado, conectando, conectado, simulado, midiendo,
desconectando, error.
"""
import threading

from PySide6 import QtCore

from .comunes import lanzar

NOMBRES = {'sr830': 'Lock-in SR830', 'lcr': 'LCR 7600 Plus'}


class GestorInstrumentos(QtCore.QObject):
    cambiado = QtCore.Signal(str)               # clave del instrumento cuyo estado ha cambiado
    error = QtCore.Signal(str, str)             # clave, mensaje de error al conectar

    def __init__(self, parent=None):
        super().__init__(parent)
        self._inst = {k: None for k in NOMBRES}
        self._estado = {k: ('desconectado', '') for k in NOMBRES}
        self._ocupado = {k: False for k in NOMBRES}

    # ------------------------------------------------------------------ consultas
    def estado(self, clave):
        """(estado, detalle)."""
        return self._estado[clave]

    def instrumento(self, clave):
        """El objeto del instrumento conectado, o None."""
        return self._inst[clave]

    def conectado(self, clave):
        return self._inst[clave] is not None

    def ocupado(self, clave):
        return self._ocupado[clave]

    def alguno_ocupado(self):
        return any(self._ocupado.values())

    def en_transicion(self, clave):
        return self._estado[clave][0] in ('conectando', 'desconectando')

    # ------------------------------------------------------------------ cambios
    def _poner(self, clave, estado, detalle=''):
        self._estado[clave] = (estado, detalle)
        self.cambiado.emit(clave)

    def conectar(self, clave, fabrica):
        """Conecta en segundo plano. fabrica() crea el instrumento (real o simulado)."""
        if self._inst[clave] is not None or self.en_transicion(clave):
            return
        self._poner(clave, 'conectando')
        lanzar(self, fabrica,
               al_terminar=lambda inst: self._al_conectar(clave, inst),
               al_fallar=lambda msg: self._al_fallar(clave, msg))

    def _al_conectar(self, clave, inst):
        self._inst[clave] = inst
        self._poner(clave, 'simulado' if inst.simulado else 'conectado')

    def _al_fallar(self, clave, mensaje):
        self._poner(clave, 'error', mensaje.splitlines()[0] if mensaje else '')
        self.error.emit(clave, mensaje)

    def desconectar(self, clave):
        """Cierra la conexión en segundo plano (no se puede mientras se mide)."""
        inst = self._inst[clave]
        if inst is None or self._ocupado[clave]:
            return
        self._inst[clave] = None
        self._poner(clave, 'desconectando')
        fin = lambda *_: self._poner(clave, 'desconectado')
        lanzar(self, inst.cerrar, al_terminar=fin, al_fallar=fin)

    def poner_ocupado(self, clave, ocupado):
        """Lo llaman las pestañas de medida al empezar y al terminar."""
        self._ocupado[clave] = bool(ocupado)
        inst = self._inst[clave]
        if ocupado:
            self._poner(clave, 'midiendo')
        elif inst is not None:
            self._poner(clave, 'simulado' if inst.simulado else 'conectado')

    def cerrar_todo(self, espera_s=5.0):
        """Al salir del programa: cierra todo, sin esperar más de espera_s en total."""
        hilos = []
        for clave, inst in self._inst.items():
            if inst is not None:
                h = threading.Thread(target=inst.cerrar, daemon=True)
                h.start()
                hilos.append(h)
                self._inst[clave] = None
        for h in hilos:
            h.join(espera_s / max(1, len(hilos)))

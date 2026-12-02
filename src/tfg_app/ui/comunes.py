# -*- coding: utf-8 -*-
"""Piezas comunes de la interfaz: tareas en segundo plano, indicador de estado y avisos."""
import traceback

from PySide6 import QtCore, QtWidgets

from ..instrumentos.base import ErrorInstrumento
from .estilo import ESTADOS


class Tarea(QtCore.QThread):
    """Ejecuta funcion(*args) en un hilo aparte para no congelar la ventana.

    Al terminar emite 'terminado(resultado)' o 'fallo(mensaje)'. Los errores de los instrumentos
    llegan con su mensaje tal cual; cualquier otro, con el tipo y la traza para poder depurarlo."""

    terminado = QtCore.Signal(object)
    fallo = QtCore.Signal(str)

    def __init__(self, funcion, *args, parent=None):
        super().__init__(parent)
        self.funcion, self.args = funcion, args

    def run(self):
        try:
            resultado = self.funcion(*self.args)
        except ErrorInstrumento as e:
            self.fallo.emit(str(e))
        except Exception as e:
            self.fallo.emit(f'{type(e).__name__}: {e}\n\n{traceback.format_exc()}')
        else:
            self.terminado.emit(resultado)


def lanzar(dueno, funcion, *args, al_terminar=None, al_fallar=None):
    """Crea y arranca una Tarea. 'dueno' guarda la referencia hasta que acaba (si no, Python
    podría destruir el hilo en marcha)."""
    tarea = Tarea(funcion, *args, parent=dueno)
    vivas = dueno.__dict__.setdefault('_tareas_vivas', set())
    vivas.add(tarea)
    if al_terminar:
        tarea.terminado.connect(al_terminar)
    if al_fallar:
        tarea.fallo.connect(al_fallar)
    tarea.finished.connect(lambda: vivas.discard(tarea))
    tarea.finished.connect(tarea.deleteLater)
    tarea.start()
    return tarea


class Indicador(QtWidgets.QWidget):
    """Círculo de color + texto del estado de un instrumento."""

    def __init__(self, texto_previo='', grande=False, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._d = 14 if grande else 10
        self.punto = QtWidgets.QLabel()
        self.punto.setFixedSize(self._d, self._d)
        self.texto = QtWidgets.QLabel()
        if grande:
            self.texto.setObjectName('estado')
        self.previo = texto_previo
        lay.addWidget(self.punto)
        lay.addWidget(self.texto)
        lay.addStretch(1)
        self.poner('desconectado')

    def poner(self, estado, detalle='', texto=None):
        """estado da el color; texto (opcional) sustituye a la palabra del estado."""
        color, palabra = ESTADOS.get(estado, ESTADOS['error'])
        texto = palabra if texto is None else texto
        self.punto.setStyleSheet(f'background: {color}; border-radius: {self._d // 2}px;')
        partes = [p for p in (self.previo, texto) if p]
        self.texto.setText(': '.join(partes) + (f' — {detalle}' if detalle else ''))
        self.texto.setStyleSheet(f'color: {color};' if estado in ('error',) else '')


class Aviso(QtWidgets.QFrame):
    """Recuadro amarillo con un texto (se oculta solo si el texto está vacío)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('aviso')
        lay = QtWidgets.QHBoxLayout(self)
        self.etiqueta = QtWidgets.QLabel()
        self.etiqueta.setWordWrap(True)
        self.etiqueta.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        lay.addWidget(self.etiqueta)
        self.poner('')

    def poner(self, texto):
        self.etiqueta.setText(texto)
        self.setVisible(bool(texto))


def nota(texto):
    lb = QtWidgets.QLabel(texto)
    lb.setObjectName('nota')
    lb.setWordWrap(True)
    return lb

# -*- coding: utf-8 -*-
"""Piezas comunes de la interfaz: tareas en segundo plano, indicador de estado y avisos."""
import threading
import time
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


class HiloMedida(QtCore.QThread):
    """Hilo de una medida larga, con pausa y parada.

    trabajo(hilo) hace la medida y devuelve el motivo del final ('completo', 'detenido'...). Dentro
    puede usar hilo.debe_parar(), hilo.esperar_pausa(), hilo.log(texto) y hilo.punto.emit(dato).
    Al acabar emite acabado(motivo, mensaje); si hubo un error, motivo = 'error'."""

    punto = QtCore.Signal(object)
    registro = QtCore.Signal(str)
    acabado = QtCore.Signal(str, str)

    def __init__(self, trabajo, parent=None):
        super().__init__(parent)
        self.trabajo = trabajo
        self._parar = threading.Event()
        self._seguir = threading.Event()
        self._seguir.set()

    # --- desde la ventana
    def parar(self):
        self._parar.set()
        self._seguir.set()                       # si estaba en pausa, que salga

    def pausar(self, pausa):
        if pausa:
            self._seguir.clear()
        else:
            self._seguir.set()

    def en_pausa(self):
        return not self._seguir.is_set()

    # --- desde el trabajo
    def debe_parar(self):
        return self._parar.is_set()

    def esperar_pausa(self):
        if not self._seguir.is_set():
            self.log('En pausa')
            self._seguir.wait()
            if not self._parar.is_set():
                self.log('Se reanuda la medida')

    def log(self, texto):
        self.registro.emit(f'{time.strftime("%H:%M:%S")}  {texto}')

    def run(self):
        try:
            motivo = self.trabajo(self) or 'completo'
        except ErrorInstrumento as e:
            self.acabado.emit('error', str(e))
        except OSError as e:                     # p. ej. se ha quitado el pendrive
            self.acabado.emit('error', f'No se puede escribir el fichero: {e}')
        except Exception as e:
            self.acabado.emit('error', f'{type(e).__name__}: {e}\n\n{traceback.format_exc()}')
        else:
            self.acabado.emit(motivo, '')


class Preguntador(QtCore.QObject):
    """Para preguntar al usuario desde un hilo de trabajo: el hilo espera la respuesta."""

    _pedir = QtCore.Signal(str, str, object)

    def __init__(self, parent):
        super().__init__(parent)
        self._pedir.connect(self._mostrar, QtCore.Qt.BlockingQueuedConnection)

    def preguntar(self, titulo, texto):
        """Llamar SOLO desde un hilo de trabajo. Devuelve True si el usuario pulsa Aceptar."""
        respuesta = {}
        self._pedir.emit(titulo, texto, respuesta)
        return respuesta.get('ok', False)

    def _mostrar(self, titulo, texto, respuesta):
        M = QtWidgets.QMessageBox
        respuesta['ok'] = M.information(self.parent(), titulo, texto, M.Ok | M.Cancel) == M.Ok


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

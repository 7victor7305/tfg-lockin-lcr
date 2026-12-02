# -*- coding: utf-8 -*-
"""
Errores comunes a los dos instrumentos.

La interfaz gráfica solo tiene que capturar ErrorInstrumento: cualquier fallo de comunicación
llega como una de estas clases, con un mensaje en español que se puede enseñar tal cual.

    ErrorInstrumento
    ├── ErrorBackend        falta el software para hablar con el instrumento (NI-VISA, NI-488.2...)
    ├── ErrorConexion       no se ha podido abrir el recurso o no es el instrumento esperado
    └── ErrorComunicacion   fallo durante la comunicación (instrumento apagado, cable suelto...)
        └── ErrorTimeout    el instrumento no ha respondido a tiempo
"""


class ErrorInstrumento(Exception):
    """Clase base de todos los errores de los instrumentos."""


class ErrorBackend(ErrorInstrumento):
    """No hay ningún backend capaz de abrir el recurso pedido."""


class ErrorConexion(ErrorInstrumento):
    """No se ha podido abrir la conexión o el instrumento no es el esperado."""


class ErrorComunicacion(ErrorInstrumento):
    """Fallo al escribir o leer (instrumento apagado, cable desconectado...)."""


class ErrorTimeout(ErrorComunicacion):
    """El instrumento no ha respondido dentro del tiempo de espera."""

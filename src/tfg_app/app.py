# -*- coding: utf-8 -*-
"""
Arranque de la aplicación.

    python -m tfg_app          (desde la carpeta src, o con src en PYTHONPATH)

Los errores no previstos se enseñan en un mensaje (la ventana sigue abierta) y se apuntan en
%APPDATA%\\TFG_Lockin_LCR\\registro.log, que es lo que hay que mirar si algo falla en el .exe
(no tiene consola).
"""
import logging
import logging.handlers
import os
import sys
import traceback

from . import NOMBRE_APP, __version__, config

log = logging.getLogger('tfg_app')


def preparar_registro():
    """Registro en un fichero de la carpeta de configuración (como mucho 2 × 1 MB)."""
    try:
        os.makedirs(config.carpeta_config(), exist_ok=True)
        h = logging.handlers.RotatingFileHandler(os.path.join(config.carpeta_config(), 'registro.log'),
                                                 maxBytes=1_000_000, backupCount=1, encoding='utf-8')
    except OSError:
        h = logging.StreamHandler()
    h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s'))
    raiz = logging.getLogger()
    raiz.addHandler(h)
    raiz.setLevel(logging.INFO)


def _excepthook(tipo, valor, tb):
    """Un error no capturado se enseña en un mensaje y la ventana sigue abierta."""
    texto = ''.join(traceback.format_exception(tipo, valor, tb))
    log.error('Error no capturado:\n%s', texto)
    if sys.__stderr__ is not None:
        sys.__stderr__.write(texto)
    try:
        from PySide6 import QtWidgets
        QtWidgets.QMessageBox.critical(
            None, 'Error inesperado',
            f'Ha ocurrido un error inesperado; el programa sigue abierto.\n\n{texto[-2000:]}\n\n'
            f'El detalle está en {os.path.join(config.carpeta_config(), "registro.log")}')
    except Exception:
        pass


def main(argv=None):
    preparar_registro()
    log.info('Inicio de %s v%s (Python %s)', NOMBRE_APP, __version__, sys.version.split()[0])
    from PySide6 import QtWidgets
    os.environ.setdefault('QT_API', 'pyside6')                # matplotlib con PySide6, no PyQt
    from .ui.estilo import aplicar_tema
    from .ui.ventana import Ventana

    sys.excepthook = _excepthook
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv if argv is None else argv)
    app.setApplicationName(NOMBRE_APP)
    app.setApplicationVersion(__version__)
    aplicar_tema(app)
    cfg, aviso = config.cargar()
    if aviso:
        log.warning(aviso)
    ventana = Ventana(cfg, aviso)
    ventana.show()
    codigo = app.exec()
    log.info('Fin (código %s)', codigo)
    return codigo

# -*- coding: utf-8 -*-
"""Ventana principal: una pestaña por bloque y el estado de los instrumentos en la barra inferior."""
import logging

from PySide6 import QtCore, QtWidgets

from .. import NOMBRE_APP, __version__, config
from .comunes import Indicador
from .gestor import NOMBRES, GestorInstrumentos
from .pestana_ajustes import PestanaAjustes
from .pestana_analisis import PestanaAnalisis
from .pestana_conexion import PestanaConexion
from .pestana_lcr import PestanaLCR
from .pestana_lockin import PestanaLockin

log = logging.getLogger(__name__)
QMessageBox = QtWidgets.QMessageBox


class Ventana(QtWidgets.QMainWindow):
    def __init__(self, cfg, aviso_config=''):
        super().__init__()
        self.cfg = cfg
        self.setWindowTitle(f'{NOMBRE_APP} · v{__version__}')
        pantalla = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.resize(min(1280, pantalla.width() - 60), min(860, pantalla.height() - 80))

        self.gestor = GestorInstrumentos(self)
        self.pestanas = QtWidgets.QTabWidget()
        self.conexion = PestanaConexion(self.gestor, cfg, self.recordar)
        self.ajustes = PestanaAjustes(cfg)
        self.medida_lockin = PestanaLockin(self.gestor, cfg)
        self.medida_lcr = PestanaLCR(self.gestor, cfg)
        self.analisis = PestanaAnalisis(cfg)
        self.medida_lockin.analizar.connect(self._analizar_medida)
        self.medida_lcr.analizar.connect(self._analizar_medida)
        self.pestanas.addTab(self.conexion, 'Conexión')
        self.pestanas.addTab(self.medida_lockin, 'Medida Lock-in')
        self.pestanas.addTab(self.medida_lcr, 'Medida LCR')
        self.pestanas.addTab(self.analisis, 'Análisis')
        self.pestanas.addTab(self.ajustes, 'Ajustes')
        self.setCentralWidget(self.pestanas)

        # estado de los instrumentos, siempre visible
        self.indicadores = {}
        for clave, nombre in NOMBRES.items():
            ind = Indicador(nombre)
            self.statusBar().addPermanentWidget(ind)
            self.indicadores[clave] = ind
        self.gestor.cambiado.connect(self._estado_cambiado)
        self.gestor.error.connect(self._error_conexion)
        self.ajustes.guardada.connect(self._ajustes_guardados)
        self.statusBar().showMessage(f'Datos en {config.carpeta_datos(cfg)}', 8000)

        if aviso_config:
            QtCore.QTimer.singleShot(0, lambda: QMessageBox.warning(self, 'Configuración', aviso_config))
        if cfg['conectar_al_iniciar']:
            QtCore.QTimer.singleShot(300, self.conexion.conectar_todos)

    # -------------------------------------------------------------- instrumentos
    def _estado_cambiado(self, clave):
        estado, detalle = self.gestor.estado(clave)
        self.indicadores[clave].poner(estado)
        if estado in ('conectado', 'simulado'):
            inst = self.gestor.instrumento(clave)
            self.statusBar().showMessage(f'{NOMBRES[clave]} listo', 5000)
            log.info('%s conectado: %s (%s)', clave, inst.idn, inst.backend)

    def _error_conexion(self, clave, mensaje):
        log.warning('Error al conectar %s: %s', clave, mensaje)
        QMessageBox.warning(self, f'No se ha podido conectar: {NOMBRES[clave]}', mensaje)

    def recordar(self, clave, recurso, simulado, sim):
        """Al conectar se recuerda lo elegido como valor por defecto para la próxima vez."""
        c = self.cfg[clave]
        if recurso:
            c['recurso'] = recurso
        c['simulado'] = simulado
        if sim:
            c['sim'].update(sim)
        try:
            config.guardar(self.cfg)
        except OSError as e:
            log.warning('No se pudo guardar la configuración: %s', e)
        if not self.ajustes.hay_cambios():
            self.ajustes.cargar()

    def _analizar_medida(self, ruta, circuito, nominales):
        self.pestanas.setCurrentWidget(self.analisis)
        if self.analisis.analizar_medida(ruta, circuito, nominales):
            self.statusBar().showMessage(self.analisis.barrido.resumen(), 10000)

    def _ajustes_guardados(self):
        self.conexion.aplicar_config()
        self.medida_lockin.actualizar_config()
        self.medida_lcr.actualizar_config()
        self.analisis.actualizar_config()
        self.statusBar().showMessage(f'Ajustes guardados. Datos en {config.carpeta_datos(self.cfg)}', 8000)

    # -------------------------------------------------------------- cierre
    def closeEvent(self, ev):
        if self.gestor.alguno_ocupado():
            r = QMessageBox.question(self, 'Medida en curso',
                                     'Hay una medida en curso. ¿Detenerla y salir?\n'
                                     '(Los puntos ya medidos están guardados.)')
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        if self.ajustes.hay_cambios():
            r = QMessageBox.question(self, 'Ajustes', 'Hay ajustes sin guardar. ¿Guardarlos antes de salir?',
                                     QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if r == QMessageBox.Cancel or (r == QMessageBox.Yes and not self.ajustes.guardar()):
                ev.ignore()
                return
        self.medida_lockin.detener_y_esperar()    # termina el punto en curso y cierra el CSV
        self.medida_lcr.detener_y_esperar()
        self.gestor.cerrar_todo()
        ev.accept()

# -*- coding: utf-8 -*-
"""
Pestaña «Ajustes»: carpeta de datos e instrumentos por defecto.

Se guardan en %APPDATA%\\TFG_Lockin_LCR\\config.json (ver config.py), nunca junto al .exe.
"""
import os

from PySide6 import QtCore, QtWidgets

from .. import config
from .comunes import nota

QMessageBox = QtWidgets.QMessageBox


def abrir_en_explorador(ruta):
    if os.path.isdir(ruta):
        os.startfile(ruta)                 # noqa: solo existe en Windows
    else:
        QMessageBox.information(None, 'Carpeta', f'La carpeta todavía no existe:\n{ruta}')


class PestanaAjustes(QtWidgets.QWidget):
    guardada = QtCore.Signal()                       # se emite tras guardar la configuración

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self._carpeta_elegida = ''
        lay = QtWidgets.QVBoxLayout(self)

        # --- carpeta de datos
        g = QtWidgets.QGroupBox('Carpeta de datos')
        gl = QtWidgets.QGridLayout(g)
        self.ed_carpeta = QtWidgets.QLineEdit()
        self.ed_carpeta.setReadOnly(True)
        b_cambiar = QtWidgets.QPushButton('Cambiar…')
        b_cambiar.clicked.connect(self._elegir_carpeta)
        b_abrir = QtWidgets.QPushButton('Abrir')
        b_abrir.clicked.connect(lambda: abrir_en_explorador(self._carpeta_mostrada()))
        self.b_defecto = QtWidgets.QPushButton('Automática')
        self.b_defecto.setToolTip('La carpeta TFG del pendrive, en la letra de unidad que tenga')
        self.b_defecto.clicked.connect(lambda: self._poner_carpeta(''))
        gl.addWidget(self.ed_carpeta, 0, 0)
        gl.addWidget(b_cambiar, 0, 1)
        gl.addWidget(b_abrir, 0, 2)
        gl.addWidget(self.b_defecto, 0, 3)
        gl.addWidget(nota('Las medidas del Lock-in se guardan en «Lock IN» y las del LCR en «LCR meter», '
                          'dentro de una carpeta por circuito: …\\LCR meter\\RC-serie\\RC-serie_R1k_C100n.csv. '
                          'En automático se usa la carpeta TFG del pendrive (la que tiene «Lock IN» y '
                          '«LCR meter»), aunque cambie la letra de la unidad; si el pendrive no está, '
                          'Documentos\\TFG_datos.'), 1, 0, 1, 4)
        gl.setColumnStretch(0, 1)
        lay.addWidget(g)

        # --- instrumentos por defecto
        fila = QtWidgets.QHBoxLayout()
        self.w = {}
        for clave, titulo in (('sr830', 'Lock-in SR830 por defecto'), ('lcr', 'LCR 7600 Plus por defecto')):
            g = QtWidgets.QGroupBox(titulo)
            f = QtWidgets.QFormLayout(g)
            rec = QtWidgets.QLineEdit()
            rec.setToolTip('GPIB0::8::INSTR, ASRL3::INSTR, COM3...')
            sim = QtWidgets.QCheckBox('Empezar en modo simulado')
            tmo = QtWidgets.QDoubleSpinBox()
            tmo.setRange(1, 120)
            tmo.setDecimals(0)
            tmo.setSuffix(' s')
            tmo.setToolTip('Tiempo máximo de espera de una respuesta del instrumento')
            f.addRow('Recurso', rec)
            f.addRow('Tiempo de espera', tmo)
            w = dict(recurso=rec, simulado=sim, timeout_s=tmo)
            if clave == 'lcr':
                bd = QtWidgets.QComboBox()
                bd.addItems(['9600', '4800', '2400', '1200'])
                f.addRow('Baudios (RS-232)', bd)
                w['baudios'] = bd
            f.addRow(sim)
            self.w[clave] = w
            fila.addWidget(g, 1)
        lay.addLayout(fila)

        g = QtWidgets.QGroupBox('Al abrir el programa')
        gl = QtWidgets.QVBoxLayout(g)
        self.ch_auto = QtWidgets.QCheckBox('Conectar automáticamente los dos instrumentos')
        gl.addWidget(self.ch_auto)
        lay.addWidget(g)

        # --- fichero de configuración
        g = QtWidgets.QGroupBox('Fichero de configuración')
        gl = QtWidgets.QHBoxLayout(g)
        lb = QtWidgets.QLabel(config.fichero_config())
        lb.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        b = QtWidgets.QPushButton('Abrir carpeta')
        b.clicked.connect(lambda: abrir_en_explorador(config.carpeta_config()))
        gl.addWidget(lb, 1)
        gl.addWidget(b)
        lay.addWidget(g)

        # --- botones
        fila = QtWidgets.QHBoxLayout()
        self.lb_cambios = nota('')
        self.b_guardar = QtWidgets.QPushButton('Guardar')
        self.b_guardar.setObjectName('principal')
        self.b_guardar.clicked.connect(self.guardar)
        self.b_descartar = QtWidgets.QPushButton('Descartar cambios')
        self.b_descartar.clicked.connect(self.cargar)
        fila.addWidget(self.lb_cambios, 1)
        fila.addWidget(self.b_descartar)
        fila.addWidget(self.b_guardar)
        lay.addLayout(fila)
        lay.addStretch(1)

        self.cargar()
        for w in self.w.values():
            w['recurso'].textEdited.connect(self._sucio)
            w['simulado'].toggled.connect(self._sucio)
            w['timeout_s'].valueChanged.connect(self._sucio)
            if 'baudios' in w:
                w['baudios'].currentIndexChanged.connect(self._sucio)
        self.ch_auto.toggled.connect(self._sucio)

    # -------------------------------------------------------------- carpeta
    def _carpeta_mostrada(self):
        return config.carpeta_datos({'carpeta_datos': self._carpeta_elegida})

    def _poner_carpeta(self, carpeta, sucio=True):
        self._carpeta_elegida = carpeta
        if carpeta:
            sufijo = ''
        elif config.buscar_carpeta_tfg():
            sufijo = '   (automática: pendrive)'
        else:
            sufijo = '   (automática: no se encuentra el pendrive)'
        self.ed_carpeta.setText(self._carpeta_mostrada() + sufijo)
        self.b_defecto.setEnabled(bool(carpeta))
        if sucio:
            self._sucio()

    def _elegir_carpeta(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de datos', self._carpeta_mostrada())
        if d:
            d = os.path.normpath(d)
            self._poner_carpeta('' if os.path.normcase(d) == os.path.normcase(self._carpeta_mostrada()) and
                                not self._carpeta_elegida else d)

    # -------------------------------------------------------------- cargar / guardar
    def _sucio(self, *_):
        self.lb_cambios.setText('Hay cambios sin guardar.')
        self.lb_cambios.setStyleSheet('color: #a15c00; font-weight: bold;')

    def cargar(self):
        """Rellena los campos con la configuración actual (descarta lo no guardado)."""
        self._poner_carpeta(self.cfg['carpeta_datos'], sucio=False)
        for clave, w in self.w.items():
            c = self.cfg[clave]
            for widget in w.values():
                widget.blockSignals(True)
            w['recurso'].setText(c['recurso'])
            w['simulado'].setChecked(c['simulado'])
            w['timeout_s'].setValue(c['timeout_s'])
            if 'baudios' in w:
                w['baudios'].setCurrentText(str(c['baudios']))
            for widget in w.values():
                widget.blockSignals(False)
        self.ch_auto.blockSignals(True)
        self.ch_auto.setChecked(self.cfg['conectar_al_iniciar'])
        self.ch_auto.blockSignals(False)
        self.lb_cambios.setText('')

    def guardar(self):
        carpeta = self._carpeta_mostrada()
        error = config.comprobar_escritura(carpeta)
        if error:
            QMessageBox.warning(self, 'Carpeta de datos', error + '\n\nElige otra carpeta.')
            return False
        for clave, w in self.w.items():
            recurso = w['recurso'].text().strip()
            if not recurso:
                QMessageBox.warning(self, 'Ajustes', 'El recurso de cada instrumento no puede estar vacío.')
                return False
            c = self.cfg[clave]
            c['recurso'] = recurso
            c['simulado'] = w['simulado'].isChecked()
            c['timeout_s'] = float(w['timeout_s'].value())
            if 'baudios' in w:
                c['baudios'] = int(w['baudios'].currentText())
        self.cfg['carpeta_datos'] = self._carpeta_elegida
        self.cfg['conectar_al_iniciar'] = self.ch_auto.isChecked()
        try:
            config.guardar(self.cfg)
        except OSError as e:
            QMessageBox.critical(self, 'Ajustes', f'No se ha podido guardar la configuración:\n{e}')
            return False
        self.lb_cambios.setText('Guardado.')
        self.lb_cambios.setStyleSheet('color: #2e7d32;')
        self.guardada.emit()
        return True

    def hay_cambios(self):
        return self.lb_cambios.text() == 'Hay cambios sin guardar.'

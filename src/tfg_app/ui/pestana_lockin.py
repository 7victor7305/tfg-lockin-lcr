# -*- coding: utf-8 -*-
"""
Pestaña «Medida Lock-in»: la ventana de medir_lockin.py, con el SR830 de la pestaña Conexión.

    Sine Out (Rsrc) ── [ circuito ] ──┬── entrada A,   Zs = Rs ‖ Cp a masa
    H = (X + jY)/Vref,   Z = Zs/H − Zs − Rsrc
    con calibración THRU (circuito en corto):   Z = (Zs + Rsrc)·(V_cal/V − 1)

- Circuito medido y valores nominales: deciden dónde y con qué nombre se guarda la medida
  (<carpeta>\\Lock IN\\RC-serie\\RC-serie_R1k_C100n.csv).
- Barrido, montaje, filtro y lectura: los mismos campos y valores por defecto que medir_lockin.py.
- Iniciar / pausar / parar, gráfica en vivo (Bode, Nyquist y tensión en la entrada A) y CSV
  escrito punto a punto, con las columnas y el _parametros.txt del script original.
- Antes de medir: aviso si Rs y |Z| nominal difieren más de 100 veces y comprobación de la
  calibración (si falla, se puede medir igualmente con ella o sin ella).
- Calibración (circuito en corto): <carpeta>\\Lock IN\\calibraciones\\THRU_Rs..._A...V_<fecha>.csv

Los comandos, esperas y orden de operaciones son los de medir_lockin.py (ver medidas/lockin.py).
"""
import logging
import os
import time

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6 import QtCore, QtWidgets

from .. import NOMBRE_APP, __version__, config
from ..formato import formato_si, leer_numero
from ..instrumentos.sr830 import CIRCUITOS, SENSIBILIDADES, Z_dut_nominal
from ..medidas import lockin as medida
from ..medidas import nombres
from ..medidas.fichero import FicheroMedida, guardar_tabla
from .circuito import OTRO, GrupoCircuito
from .comunes import HiloMedida, Indicador, nota

log = logging.getLogger(__name__)
QMessageBox = QtWidgets.QMessageBox
Qt = QtCore.Qt

CLAVE = 'sr830'
# circuitos de medir_lockin.py (+ «Otro») y sus componentes, en el orden del nombre del fichero
COMPONENTES = {'RC serie': ('R', 'C'), 'RC paralelo': ('R', 'C'), 'R': ('R',), 'C': ('C',),
               OTRO: ('R', 'C')}
ESQUEMAS = {
    'R': 'Sine Out ── R ── A',
    'C': 'Sine Out ── C ── A',
    'RC serie': 'Sine Out ── R ── C ── A',
    'RC paralelo': 'Sine Out ──┬─ R ─┬── A\n           └─ C ─┘',
}


# modelo de analizar_csv_7600 para cada circuito (C sola = C con su ESR = RC serie), de medir_lockin.py
MODELO_ANALISIS = {'R': 'R', 'C': 'RC serie', 'RC serie': 'RC serie', 'RC paralelo': 'RC paralelo'}


def texto_sensibilidad(s):
    for fac, p in ((1, 'V'), (1e-3, 'mV'), (1e-6, 'µV'), (1e-9, 'nV')):
        if s >= fac * 0.999:
            return f'{s / fac:g} {p}'
    return f'{s:g} V'


class PestanaLockin(QtWidgets.QWidget):
    analizar = QtCore.Signal(str, str, object)      # ruta del CSV, circuito para el análisis, nominales

    def __init__(self, gestor, cfg, parent=None):
        super().__init__(parent)
        self.gestor = gestor
        self.cfg = cfg
        self.filas = []                # puntos del barrido actual (dicts de medidas.lockin.barrido)
        self.config_barrido = None     # medida.Configuracion del barrido actual
        self.nominales = {}
        self.tipo_circuito = ''
        self.hilo = None
        self.fichero = None
        self.meta = {}
        self.ultima = None             # (ruta, circuito, nominales) de la última medida guardada
        self.ruta_cal = ''             # fichero de la calibración THRU elegida
        self.filas_cal = []            # puntos de la calibración en curso
        self.info = {}                 # lo que devuelve el barrido además de los puntos (SLVL?)
        self.n_total = 0
        self.t_inicio = 0.0
        self._ultimo_dibujo = 0.0
        self.temporizador = QtCore.QTimer(self)
        self.temporizador.setSingleShot(True)
        self.temporizador.timeout.connect(lambda: self._dibujar(forzar=True))
        self._construir()
        self.cargar_formulario()
        gestor.cambiado.connect(self._estado_gestor)
        self._estado_gestor(CLAVE)
        self._dibujar(forzar=True)

    # ==========================================================================
    # CONSTRUCCIÓN
    # ==========================================================================
    def _construir(self):
        lay = QtWidgets.QHBoxLayout(self)
        columna = QtWidgets.QWidget()
        columna.setFixedWidth(440)
        cl = QtWidgets.QVBoxLayout(columna)
        cl.setContentsMargins(0, 0, 0, 0)
        izq = QtWidgets.QWidget()
        il = QtWidgets.QVBoxLayout(izq)
        il.setContentsMargins(0, 0, 6, 0)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(izq)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        cl.addWidget(scroll, 1)
        lay.addWidget(columna)
        self.campos = {}

        def campo(form, clave, etiqueta, ayuda=''):
            e = QtWidgets.QLineEdit()
            if ayuda:
                e.setToolTip(ayuda)
            form.addRow(etiqueta, e)
            self.campos[clave] = e
            return e

        # --- instrumento
        g = QtWidgets.QGroupBox('Instrumento')
        gl = QtWidgets.QVBoxLayout(g)
        self.ind = Indicador('Lock-in SR830')
        self.lb_inst = nota('')
        gl.addWidget(self.ind)
        gl.addWidget(self.lb_inst)
        il.addWidget(g)

        # --- circuito
        self.grupo_circuito = GrupoCircuito(self.cfg, CLAVE, COMPONENTES, ESQUEMAS)
        il.addWidget(self.grupo_circuito)

        # --- barrido
        g = QtWidgets.QGroupBox('Barrido')
        f = QtWidgets.QFormLayout(g)
        campo(f, 'f_inicio', 'f inicio (Hz)')
        campo(f, 'f_fin', 'f fin (Hz)', 'Máximo del SR830: 102 kHz')
        campo(f, 'puntos', 'Puntos')
        self.ch_log = QtWidgets.QCheckBox('Escala logarítmica')
        f.addRow(self.ch_log)
        campo(f, 'amplitud', 'Amplitud Sine Out (V rms)', '0.004 – 5 V rms')
        il.addWidget(g)

        # --- montaje
        g = QtWidgets.QGroupBox('Montaje (entrada A)')
        f = QtWidgets.QFormLayout(g)
        campo(f, 'Rs', 'Rs a masa (Ω)', 'Sin resistencia de medida: impedancia de entrada, 10 MΩ')
        campo(f, 'Cp', 'Cp en paralelo con Rs (pF)', 'Capacidad de entrada + cable')
        campo(f, 'Rsrc', 'Rsrc del Sine Out (Ω)')
        campo(f, 'fase', 'Corrección de fase (°)')
        f.addRow(nota('Pon una Rs del orden de |Z| del circuito (p. ej. 1 kΩ a masa para medir 1 kΩ). '
                      'Con solo la entrada (10 MΩ) casi toda la tensión cae en la entrada y las '
                      'impedancias bajas salen con mucho error.'))
        il.addWidget(g)

        # --- calibración THRU
        g = QtWidgets.QGroupBox('Calibración (circuito en corto)')
        gl = QtWidgets.QVBoxLayout(g)
        gl.addWidget(nota('Quita el circuito, une Sine Out y la entrada A con un cable dejando la Rs a masa '
                          'y calibra con el mismo barrido, amplitud y Rs de la medida. Así Z se calcula '
                          'con la tensión real en cada frecuencia en vez de con la amplitud nominal.'))
        self.ch_cal = QtWidgets.QCheckBox('Usar la calibración al calcular Z')
        gl.addWidget(self.ch_cal)
        self.lb_cal = nota('')
        gl.addWidget(self.lb_cal)
        hb = QtWidgets.QHBoxLayout()
        self.b_calibrar = QtWidgets.QPushButton('Calibrar (corto)…')
        self.b_calibrar.clicked.connect(self.calibrar)
        self.b_elegir_cal = QtWidgets.QPushButton('Elegir fichero…')
        self.b_elegir_cal.clicked.connect(self.elegir_calibracion)
        hb.addWidget(self.b_calibrar)
        hb.addWidget(self.b_elegir_cal)
        gl.addLayout(hb)
        il.addWidget(g)

        # --- filtro y lectura
        g = QtWidgets.QGroupBox('Filtro y lectura')
        f = QtWidgets.QFormLayout(g)
        campo(f, 'tau', 'Constante de tiempo (s)', 'Vacío = automática (≥ ciclos/f)')
        self.campos['tau'].setPlaceholderText('automática')
        campo(f, 'ciclos', 'Ciclos por τ (automática)')
        self.cb_pend = QtWidgets.QComboBox()
        self.cb_pend.addItems(['6', '12', '18', '24'])
        f.addRow('Pendiente (dB/oct)', self.cb_pend)
        campo(f, 'promedios', 'Lecturas por punto')
        self.ch_auto = QtWidgets.QCheckBox('Ajustar la escala automáticamente en cada punto')
        self.ch_auto.setToolTip('Desmarcado: la sensibilidad se queda fija en todo el barrido; '
                                'los puntos con sobrecarga solo se marcan')
        f.addRow(self.ch_auto)
        self.cb_sens = QtWidgets.QComboBox()
        for s in SENSIBILIDADES:
            self.cb_sens.addItem(texto_sensibilidad(s), s)
        f.addRow('Sensibilidad fija', self.cb_sens)
        self.ch_auto.toggled.connect(lambda on: self.cb_sens.setEnabled(not on))
        il.addWidget(g)
        il.addStretch(1)

        # --- botones fijos
        self.b_iniciar = QtWidgets.QPushButton('Iniciar barrido')
        self.b_iniciar.setObjectName('principal')
        self.b_iniciar.clicked.connect(self.iniciar_barrido)
        self.b_pausa = QtWidgets.QPushButton('Pausar')
        self.b_pausa.setCheckable(True)
        self.b_pausa.toggled.connect(self._pausar)
        self.b_parar = QtWidgets.QPushButton('Parar')
        self.b_parar.setObjectName('peligro')
        self.b_parar.clicked.connect(self.parar)
        self.barra = QtWidgets.QProgressBar()
        self.lb_progreso = nota('')
        marco = QtWidgets.QFrame()
        marco.setObjectName('tarjeta')
        ml = QtWidgets.QGridLayout(marco)
        ml.addWidget(self.b_iniciar, 0, 0, 1, 2)
        ml.addWidget(self.b_pausa, 0, 2)
        ml.addWidget(self.b_parar, 0, 3)
        ml.addWidget(self.barra, 1, 0, 1, 4)
        ml.addWidget(self.lb_progreso, 2, 0, 1, 4)
        cl.addWidget(marco)

        # --- panel derecho
        der = QtWidgets.QWidget()
        dl = QtWidgets.QVBoxLayout(der)
        dl.setContentsMargins(0, 0, 0, 0)
        self.tabs = QtWidgets.QTabWidget()
        w = QtWidgets.QWidget()
        wl = QtWidgets.QVBoxLayout(w)
        self.fig = Figure(figsize=(10, 7), layout='constrained')
        self.canvas = FigureCanvasQTAgg(self.fig)
        wl.addWidget(NavigationToolbar2QT(self.canvas, self))
        wl.addWidget(self.canvas, 1)
        self.tabs.addTab(w, 'Gráficas')
        self.tabla = QtWidgets.QTableWidget()
        self.tabla.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tabs.addTab(self.tabla, 'Tabla')
        self.registro = QtWidgets.QPlainTextEdit()
        self.registro.setReadOnly(True)
        self.registro.setStyleSheet('font-family: Consolas; font-size: 9pt;')
        self.tabs.addTab(self.registro, 'Registro')
        dl.addWidget(self.tabs, 1)
        hl = QtWidgets.QHBoxLayout()
        self.lb_fichero = nota('')
        self.lb_fichero.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.b_copia = QtWidgets.QPushButton('Guardar copia como…')
        self.b_copia.setToolTip('Guarda los puntos medidos en otra carpeta (por ejemplo, si se ha '
                                'quitado el pendrive a mitad de la medida)')
        self.b_copia.clicked.connect(self.guardar_copia)
        hl.addWidget(self.lb_fichero, 1)
        hl.addWidget(self.b_copia)
        self.b_analizar = QtWidgets.QPushButton('Analizar esta medida')
        self.b_analizar.setToolTip('Abre la medida en la pestaña «Análisis» con su circuito y valores nominales')
        self.b_analizar.setEnabled(False)
        self.b_analizar.clicked.connect(self._pedir_analisis)
        hl.addWidget(self.b_analizar)
        dl.addLayout(hl)
        lay.addWidget(der, 1)

    # ==========================================================================
    # FORMULARIO
    # ==========================================================================
    def cargar_formulario(self):
        c = self.cfg['medida_lockin']
        self.grupo_circuito.cargar(c)
        for k, e in self.campos.items():
            e.setText(str(c[k]))
        self.ch_log.setChecked(c['log'])
        self.cb_pend.setCurrentText(str(c['pendiente']))
        self.ch_auto.setChecked(c['autorango'])
        i = self.cb_sens.findData(float(c['sensibilidad']))
        self.cb_sens.setCurrentIndex(i if i >= 0 else len(SENSIBILIDADES) - 1)
        self.cb_sens.setEnabled(not self.ch_auto.isChecked())
        self.ruta_cal = c['calibracion']
        self.ch_cal.setChecked(c['usar_calibracion'])
        self._mostrar_calibracion()

    def _recordar_formulario(self):
        c = self.cfg['medida_lockin']
        c.update(self.grupo_circuito.valores())
        c.update({k: e.text().strip() for k, e in self.campos.items()})
        c.update(log=self.ch_log.isChecked(), pendiente=int(self.cb_pend.currentText()),
                 autorango=self.ch_auto.isChecked(), sensibilidad=float(self.cb_sens.currentData()),
                 calibracion=self.ruta_cal, usar_calibracion=self.ch_cal.isChecked())
        try:
            config.guardar(self.cfg)
        except OSError as e:
            log.warning('No se pudo guardar la configuración: %s', e)

    def leer_configuracion(self):
        """medida.Configuracion a partir del formulario (como _config de medir_lockin.py)."""
        c = self.campos
        num = leer_numero
        tau = c['tau'].text().strip()
        cfg = medida.Configuracion(
            f_inicio=num(c['f_inicio'].text()), f_fin=num(c['f_fin'].text()),
            puntos=int(num(c['puntos'].text())), logaritmico=self.ch_log.isChecked(),
            amplitud=num(c['amplitud'].text()),
            Rs=num(c['Rs'].text()), Cp_pF=num(c['Cp'].text(), 0.0), Rsrc=num(c['Rsrc'].text(), 0.0),
            correccion_fase=num(c['fase'].text(), 0.0),
            tau=num(tau) if tau else 0.0, ciclos_tau=num(c['ciclos'].text(), 10.0),
            pendiente=int(self.cb_pend.currentText()), promedios=int(num(c['promedios'].text(), 1)),
            autorango=self.ch_auto.isChecked(), sensibilidad=float(self.cb_sens.currentData()))
        medida.validar(cfg)
        return cfg

    def actualizar_config(self):
        """Tras guardar los Ajustes (puede haber cambiado la carpeta de datos)."""
        self.grupo_circuito.actualizar_destino()

    # ==========================================================================
    # ESTADO
    # ==========================================================================
    def ocupada(self):
        return self.hilo is not None

    def _estado_gestor(self, clave):
        if clave != CLAVE:
            return
        estado, detalle = self.gestor.estado(CLAVE)
        self.ind.poner(estado, detalle)
        inst = self.gestor.instrumento(CLAVE)
        if inst is None:
            self.lb_inst.setText('Conéctalo en la pestaña «Conexión».')
        else:
            sim = ('  ·  en simulación se usan el circuito y los valores de esta pestaña'
                   if inst.simulado else '')
            self.lb_inst.setText(f'{inst.idn}  ·  {inst.recurso}{sim}')
        self._actualizar_botones()

    def _actualizar_botones(self):
        ocupada = self.ocupada()
        self.b_iniciar.setEnabled(self.gestor.instrumento(CLAVE) is not None and not ocupada)
        self.b_parar.setEnabled(ocupada)
        self.b_pausa.setEnabled(ocupada)
        if not ocupada and self.b_pausa.isChecked():
            self.b_pausa.blockSignals(True)
            self.b_pausa.setChecked(False)
            self.b_pausa.blockSignals(False)
        self.b_pausa.setText('Reanudar' if self.b_pausa.isChecked() else 'Pausar')
        self.b_copia.setEnabled(bool(self.filas) and not ocupada)
        self.grupo_circuito.cb_circuito.setEnabled(not ocupada)
        self.b_calibrar.setEnabled(self.gestor.instrumento(CLAVE) is not None and not ocupada)
        self.b_elegir_cal.setEnabled(not ocupada)
        self.ch_cal.setEnabled(not ocupada)

    def log(self, texto):
        self.registro.appendPlainText(texto)

    def _log_ahora(self, texto):
        self.log(f'{time.strftime("%H:%M:%S")}  {texto}')

    # ==========================================================================
    # BARRIDO
    # ==========================================================================
    def iniciar_barrido(self):
        li = self.gestor.instrumento(CLAVE)
        if li is None or self.ocupada() or self.gestor.ocupado(CLAVE):
            return
        try:
            cfg = self.leer_configuracion()
            circuito, nominales = self.grupo_circuito.circuito()
        except ValueError as e:
            QMessageBox.warning(self, 'Parámetros', str(e))
            return
        tipo = self.grupo_circuito.tipo()
        previos = []                   # avisos que se apuntan en el registro al empezar

        # --- Rs frente a |Z| nominal (criterio de la app: más de FACTOR_RS veces de diferencia)
        aviso = medida.comprobar_rs(cfg, tipo, nominales)
        if aviso:
            r = QMessageBox.question(self, 'Rs a masa', aviso + '\n\n¿Medir de todas formas?')
            if r != QMessageBox.Yes:
                return
            previos.append('AVISO Rs: ' + aviso.replace('\n', ' '))

        # --- calibración: si falla, se elige medir con ella igualmente, sin ella o cancelar
        if self.ch_cal.isChecked():
            cal = self._decidir_calibracion(cfg)
            if cal is None:
                return
            if cal is False:
                previos.append('Calibración descartada: Z con la amplitud nominal del Sine Out.')
            else:
                cfg.calibracion = cal
                previos.append(f'Calibración THRU: {cal.ruta}')

        if li.simulado:
            li.corto = False
            # como en medir_lockin.py: la simulación usa el circuito, los valores nominales y el
            # montaje del formulario (si el circuito es «Otro», los de la pestaña Conexión)
            if tipo in CIRCUITOS:
                li.circuito = tipo
                li.R = nominales.get('R', li.R)
                li.C = nominales.get('C', li.C)
            li.Rs, li.Cp_pF, li.Rsrc = cfg.Rs, cfg.Cp_pF, cfg.Rsrc

        meta = {'Aplicacion': f'{NOMBRE_APP} v{__version__} (Medida Lock-in)'}
        meta.update(medida.parametros(cfg, circuito, li.idn, 'simulación' if li.simulado else li.recurso,
                                      nominales.get('R'), nominales.get('C')))
        meta['Conexion'] = li.backend
        if li.simulado:
            meta['Componente simulado'] = f'{li.circuito} R={li.R:g} C={li.C:g}'
        try:
            self.fichero = FicheroMedida(self.grupo_circuito.nueva_ruta(), meta)
        except OSError as e:
            QMessageBox.critical(self, 'No se puede guardar',
                                 f'No se puede crear el fichero de la medida en\n{self.grupo_circuito.carpeta()}'
                                 f'\n\n{e}\n\n¿Está conectado el pendrive? Puedes elegir otra carpeta en «Ajustes».')
            self.fichero = None
            return
        self._recordar_formulario()

        self.meta = meta
        self.config_barrido = cfg
        self.nominales = nominales
        self.tipo_circuito = tipo
        self.filas = []
        self.n_total = cfg.puntos
        self.barra.setRange(0, cfg.puntos)
        self.barra.setValue(0)
        self.lb_progreso.setText('')
        self.lb_fichero.setText(f'Guardando en {self.fichero.ruta_csv}')
        self.registro.clear()
        self.t_inicio = time.time()
        self._log_ahora(f'Fichero: {self.fichero.ruta_csv}')
        for t in previos:
            self._log_ahora(t)
        self._dibujar(forzar=True)
        fichero = self.fichero
        info = self.info = {}

        def trabajo(hilo):
            def al_punto(fila):
                fichero.anadir(medida.fila_csv(fila))           # primero al disco
                hilo.punto.emit(fila)
            return medida.barrido(li, cfg, hilo.debe_parar, hilo.esperar_pausa, al_punto, hilo.log, info)

        self.hilo = HiloMedida(trabajo, self)
        self.hilo.punto.connect(self._punto)
        self.hilo.registro.connect(self.log)
        self.hilo.acabado.connect(self._acabado)
        self.gestor.poner_ocupado(CLAVE, True)
        self.hilo.start()
        self._actualizar_botones()

    def _pedir_analisis(self):
        if self.ultima:
            self.analizar.emit(*self.ultima)

    def _pausar(self, pausa):
        if self.hilo is not None:
            self.hilo.pausar(pausa)
            self.lb_progreso.setText('En pausa (termina el punto en curso)' if pausa else 'Reanudando…')
        self.b_pausa.setText('Reanudar' if pausa else 'Pausar')

    def parar(self):
        if self.hilo is not None:
            self.hilo.parar()
            self._log_ahora('Deteniendo (se termina el punto en curso)…')

    def detener_y_esperar(self, espera_ms=8000):
        """Al cerrar el programa: para la medida y espera a que el hilo acabe."""
        if self.hilo is not None:
            self.hilo.parar()
            self.hilo.wait(espera_ms)
            QtWidgets.QApplication.processEvents()    # atiende 'acabado': cierra los ficheros

    def _punto(self, fila):
        self.filas.append(fila)
        n = len(self.filas)
        self.barra.setValue(fila['n'])
        dt = time.time() - self.t_inicio
        resto = dt / n * (self.n_total - n)
        if not (self.hilo and self.hilo.en_pausa()):
            self.lb_progreso.setText(f'{n}/{self.n_total} puntos · {dt:.0f} s · quedan ~{resto:.0f} s')
        self._dibujar()

    def _tabla(self):
        """Columnas del CSV con los puntos medidos (listas con los valores tal cual)."""
        filas = [medida.fila_csv(r) for r in self.filas]
        return {k: [f[k] for f in filas] for k in medida.COLUMNAS}

    def _acabado(self, motivo, mensaje):
        fichero, cfg = self.fichero, self.config_barrido
        self.hilo.wait()
        self.hilo.deleteLater()
        self.hilo = None
        self.fichero = None
        self.gestor.poner_ocupado(CLAVE, False)
        n = len(self.filas)
        dur = time.time() - self.t_inicio
        estado = {'completo': 'completo', 'detenido': 'detenido por el usuario'}.get(
            motivo, f'interrumpido por un error: {mensaje.splitlines()[0] if mensaje else ""}')
        n_ovl = sum(r['sobrecarga'] for r in self.filas)
        n_poca = sum(r['poca_caida'] for r in self.filas)
        if n_ovl:
            self._log_ahora(medida.aviso_sobrecarga(n_ovl, n))
        if n_poca:
            self._log_ahora(medida.aviso_poca_caida(n_poca, n))
        self._log_ahora(f'Barrido {estado}: {n} puntos en {dur:.1f} s')
        self.lb_progreso.setText(f'{n}/{self.n_total} puntos · {estado}'
                                 + (f' · {n_ovl} con sobrecarga' if n_ovl else '')
                                 + (f' · {n_poca} con poca caída' if n_poca else ''))
        self._dibujar(forzar=True)
        if fichero is not None:
            extra = {'Barrido (Hz)': medida.texto_barrido(cfg, n), 'Duracion (s)': f'{dur:.1f}',
                     'Estado': estado, 'Puntos con sobrecarga': n_ovl,
                     'Puntos con poca caida de tension': n_poca}
            if 'amplitud_leida' in self.info:
                extra['Amplitud Sine Out leida con SLVL? (V rms)'] = f'{self.info["amplitud_leida"]:g}'
            try:
                avisos = fichero.cerrar(extra, tabla=self._tabla() if n else None,
                                        fig=self.fig if n else None)
            except OSError as e:
                avisos = [f'No se han podido escribir los ficheros finales: {e}']
            for a in avisos:
                self._log_ahora(a)
            self._log_ahora(f'Guardado: {fichero.ruta_csv}')
            self.lb_fichero.setText(f'Guardado en {fichero.ruta_csv}')
            self.grupo_circuito.actualizar_destino()          # la siguiente será ..._2
            if n:
                self.ultima = (fichero.ruta_csv, MODELO_ANALISIS.get(self.tipo_circuito, 'Sin ajuste'),
                               dict(self.nominales))
                self.b_analizar.setEnabled(True)
        if motivo == 'error':
            self.log('ERROR: ' + mensaje)
            donde = f'\n\nLos {n} puntos medidos están guardados en\n{fichero.ruta_csv}' if fichero else ''
            QMessageBox.warning(self, 'Error durante el barrido', mensaje.split('\n\n')[0] + donde)
        elif n_ovl or n_poca:
            textos = ([medida.aviso_sobrecarga(n_ovl, n)] if n_ovl else []) + \
                     ([medida.aviso_poca_caida(n_poca, n)] if n_poca else [])
            QMessageBox.warning(self, 'Sobrecarga' if n_ovl else 'Poca caída de tensión', '\n\n'.join(textos))
        self._actualizar_botones()

    # ==========================================================================
    # CALIBRACIÓN THRU (circuito en corto)
    # ==========================================================================
    def _mostrar_calibracion(self):
        if not self.ruta_cal:
            self.lb_cal.setText('Sin calibración: Z se calcula con la amplitud nominal.')
            return
        try:
            cal = medida.leer_calibracion(self.ruta_cal)
        except ValueError as e:
            self.lb_cal.setText(f'<span style="color:#a15c00">{e}</span>')
            return
        m = cal.meta
        self.lb_cal.setText(f'<b>{cal.nombre}</b><br>{cal.texto_barrido()} · '
                            f'{m.get("Amplitud Sine Out (V rms)", "?")} V rms · Rs = {m.get("Rs (ohm)", "?")} Ω')

    def elegir_calibracion(self):
        carpeta = os.path.join(self.grupo_circuito.carpeta(), 'calibraciones')
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, 'Elegir calibración', carpeta if os.path.isdir(carpeta) else self.grupo_circuito.carpeta(),
            'CSV (*.csv)')
        if not ruta:
            return
        try:
            medida.leer_calibracion(ruta)
        except ValueError as e:
            QMessageBox.warning(self, 'Calibración', str(e))
            return
        self.ruta_cal = ruta
        self.ch_cal.setChecked(True)
        self._mostrar_calibracion()
        self._recordar_formulario()

    def _decidir_calibracion(self, cfg):
        """Calibración que se aplica: la Calibracion, False (medir sin ella) o None (cancelar)."""
        cal = None
        try:
            if not self.ruta_cal:
                raise ValueError('No hay ninguna calibración elegida.')
            cal = medida.leer_calibracion(self.ruta_cal)
            graves, leves = cal.problemas(cfg)
        except ValueError as e:
            graves, leves = [str(e)], []
        if not graves and not leves:
            return cal
        return self._preguntar_calibracion(cal if not graves else None, graves + leves)

    def _preguntar_calibracion(self, cal, problemas):
        """cal = None si no se puede aplicar. Devuelve cal, False (sin calibración) o None (cancelar)."""
        texto = ('Problemas con la calibración:\n\n· ' + '\n· '.join(problemas) +
                 ('\n\nSe puede aplicar, pero Z tendrá más error.' if cal is not None else
                  '\n\nNo se puede aplicar a este barrido.'))
        caja = QMessageBox(QMessageBox.Warning, 'Calibración', texto, parent=self)
        b_usar = caja.addButton('Usar la calibración igualmente', QMessageBox.AcceptRole) if cal else None
        b_sin = caja.addButton('Medir sin calibración', QMessageBox.ActionRole)
        caja.addButton('Cancelar', QMessageBox.RejectRole)
        caja.exec()
        pulsado = caja.clickedButton()
        if b_usar is not None and pulsado is b_usar:
            return cal
        if pulsado is b_sin:
            return False
        return None

    def calibrar(self):
        li = self.gestor.instrumento(CLAVE)
        if li is None or self.ocupada() or self.gestor.ocupado(CLAVE):
            return
        try:
            cfg = self.leer_configuracion()
        except ValueError as e:
            QMessageBox.warning(self, 'Parámetros', str(e))
            return
        r = QMessageBox.question(
            self, 'Calibrar con el circuito en corto',
            'Quita el circuito y une el Sine Out con la entrada A con un cable (corto), dejando puesta '
            f'la Rs a masa ({formato_si(cfg.Rs, "Ω")}).\n\n'
            f'Se medirá el barrido {medida.texto_barrido(cfg)} con {cfg.amplitud:g} V rms. Al acabar, '
            'vuelve a poner el circuito para medir.\n\n¿Empezar la calibración?')
        if r != QMessageBox.Yes:
            return
        carpeta = os.path.join(self.grupo_circuito.carpeta(), 'calibraciones')
        nombre = (f'THRU_Rs{nombres.texto_valor(cfg.Rs)}_A{nombres.texto_valor(cfg.amplitud)}V_'
                  f'{time.strftime("%Y%m%d-%H%M%S")}')
        meta = {'Aplicacion': f'{NOMBRE_APP} v{__version__} (Medida Lock-in)'}
        meta.update(medida.parametros_calibracion(cfg, li.idn, 'simulación' if li.simulado else li.recurso))
        meta['Conexion'] = li.backend
        try:
            os.makedirs(carpeta, exist_ok=True)
            fichero = FicheroMedida(nombres.ruta_libre(carpeta, nombre), meta)
        except OSError as e:
            QMessageBox.critical(self, 'No se puede guardar',
                                 f'No se puede crear el fichero de la calibración en\n{carpeta}\n\n{e}')
            return
        if li.simulado:
            li.Rs, li.Cp_pF, li.Rsrc = cfg.Rs, cfg.Cp_pF, cfg.Rsrc
            li.corto = True
        self._recordar_formulario()
        self.fichero = fichero
        self.config_barrido = cfg
        self.filas_cal = []
        self.n_total = cfg.puntos
        self.barra.setRange(0, cfg.puntos)
        self.barra.setValue(0)
        self.lb_progreso.setText('Calibrando…')
        self.registro.clear()
        self.t_inicio = time.time()
        self._log_ahora(f'CALIBRACIÓN (circuito en corto): {fichero.ruta_csv}')
        info = self.info = {}

        def trabajo(hilo):
            def al_punto(fila):
                fichero.anadir(medida.fila_csv_cal(fila))
                hilo.punto.emit(fila)
            return medida.calibrar(li, cfg, hilo.debe_parar, hilo.esperar_pausa, al_punto, hilo.log, info)

        self.hilo = HiloMedida(trabajo, self)
        self.hilo.punto.connect(self._punto_cal)
        self.hilo.registro.connect(self.log)
        self.hilo.acabado.connect(self._acabado_cal)
        self.gestor.poner_ocupado(CLAVE, True)
        self.hilo.start()
        self._actualizar_botones()

    def _punto_cal(self, fila):
        self.filas_cal.append(fila)
        n = len(self.filas_cal)
        self.barra.setValue(fila['n'])
        if not (self.hilo and self.hilo.en_pausa()):
            self.lb_progreso.setText(f'Calibrando: {n}/{self.n_total} puntos')

    def _acabado_cal(self, motivo, mensaje):
        fichero, cfg = self.fichero, self.config_barrido
        self.hilo.wait()
        self.hilo.deleteLater()
        self.hilo = None
        self.fichero = None
        self.gestor.poner_ocupado(CLAVE, False)
        li = self.gestor.instrumento(CLAVE)
        if li is not None and li.simulado:
            li.corto = False
        n = len(self.filas_cal)
        n_ovl = sum(r['sobrecarga'] for r in self.filas_cal)
        estado = {'completo': 'completa', 'detenido': 'detenida por el usuario'}.get(
            motivo, f'interrumpida por un error: {mensaje.splitlines()[0] if mensaje else ""}')
        extra = {'Estado': estado, 'Puntos con sobrecarga': n_ovl}
        if 'amplitud_leida' in self.info:
            extra['Amplitud Sine Out leida con SLVL? (V rms)'] = f'{self.info["amplitud_leida"]:g}'
        try:
            for a in fichero.cerrar(extra):
                self._log_ahora(a)
        except OSError as e:
            self._log_ahora(f'No se han podido escribir los ficheros finales: {e}')
        self._log_ahora(f'Calibración {estado}: {n} de {cfg.puntos} puntos. Guardada en {fichero.ruta_csv}')
        self.lb_progreso.setText(f'Calibración {estado} ({n}/{cfg.puntos} puntos)')
        cal = None
        if motivo == 'completo' and n == cfg.puntos:
            try:
                cal = medida.leer_calibracion(fichero.ruta_csv)
            except ValueError as e:
                self._log_ahora(f'No se puede releer la calibración: {e}')
        if cal is not None:
            graves, leves = cal.problemas(cfg)
            self.ruta_cal = fichero.ruta_csv
            self.ch_cal.setChecked(not graves)
            self._recordar_formulario()
            self._mostrar_calibracion()
            resumen = cal.resumen()
            self._log_ahora(resumen.replace('\n', ' '))
            texto = (f'Calibración guardada en\n{fichero.ruta_csv}\n\n{resumen}\n\n'
                     'Vuelve a poner el circuito antes de medir.')
            if graves or leves:
                QMessageBox.warning(self, 'Calibración', texto + '\n\nAvisos:\n· ' + '\n· '.join(graves + leves))
            else:
                QMessageBox.information(self, 'Calibración', texto)
        else:
            self._log_ahora('La calibración no está completa: no se elige para las medidas.')
            if motivo == 'error':
                self.log('ERROR: ' + mensaje)
                QMessageBox.warning(self, 'Error durante la calibración', mensaje.split('\n\n')[0])
        self._actualizar_botones()

    # ==========================================================================
    # TABLA Y GRÁFICAS (como medir_lockin.py)
    # ==========================================================================
    def _actualizar_tabla(self):
        cols = self._tabla()
        claves = list(cols)
        self.tabla.clear()
        self.tabla.setColumnCount(len(claves))
        self.tabla.setRowCount(len(self.filas))
        self.tabla.setHorizontalHeaderLabels(claves)
        for j, k in enumerate(claves):
            for i, v in enumerate(cols[k]):
                self.tabla.setItem(i, j, QtWidgets.QTableWidgetItem(f'{v:.6g}' if isinstance(v, float) else str(v)))
        self.tabla.resizeColumnsToContents()

    def _ejes(self):
        self.fig.clear()
        self.ax = self.fig.subplots(2, 2)
        t = [('|Z| (Ω)', 'Bode: módulo'), ('θ (°)', 'Bode: fase'),
             ("−Z'' (Ω)", 'Nyquist'), ('|V| (V)', 'Tensión en la entrada A')]
        for a, (yl, tit) in zip(self.ax.flat, t):
            a.set(ylabel=yl, title=tit, xlabel='f (Hz)')
            a.grid(True, which='both', alpha=0.28)
        self.ax[1, 0].set_xlabel("Z' (Ω)")

    def _dibujar(self, forzar=False):
        """Redibuja como mucho cada 0,3 s durante el barrido."""
        ahora = time.time()
        if not forzar and ahora - self._ultimo_dibujo < 0.3:
            if not self.temporizador.isActive():
                self.temporizador.start(300)
            return
        self._ultimo_dibujo = ahora
        self._ejes()
        p = self.filas
        if not p:
            self.canvas.draw_idle()
            return
        if self.tabla.rowCount() != len(p) or forzar:
            self._actualizar_tabla()
        f = np.array([x['f'] for x in p])
        Z = np.array([x['Z'] for x in p])
        V = np.array([x['R'] for x in p])
        ovl = np.array([x['sobrecarga'] for x in p], dtype=bool)
        poca = np.array([x['poca_caida'] for x in p], dtype=bool)
        a = self.ax
        a[0, 0].loglog(f, np.abs(Z), 'o-', ms=4, lw=0.8, color='C0', label='medida')
        a[0, 1].semilogx(f, np.degrees(np.angle(Z)), 'o-', ms=4, lw=0.8, color='C0')
        a[1, 0].plot(Z.real, -Z.imag, 'o-', ms=4, lw=0.8, color='C0')
        a[1, 1].loglog(f, V, 'o-', ms=4, lw=0.8, color='C2')
        if ovl.any():
            a[0, 0].loglog(f[ovl], np.abs(Z[ovl]), 'x', ms=8, color='C3', label='sobrecarga')
        if poca.any():
            a[0, 0].loglog(f[poca], np.abs(Z[poca]), 's', ms=8, mfc='none', color='C1', label='poca caída')
        # curva nominal (si el circuito es uno de los de medir_lockin.py y tiene sus valores)
        tipo, nom = self.tipo_circuito, self.nominales
        if tipo in CIRCUITOS and all(k in nom for k in COMPONENTES[tipo]) and len(f) > 1:
            ff = np.logspace(np.log10(f.min()), np.log10(f.max()), 300)
            Zn = Z_dut_nominal(tipo, ff, nom.get('R', 0.0), nom.get('C', 0.0))
            a[0, 0].loglog(ff, np.abs(Zn), '--', lw=1, color='0.5', label='nominal')
            a[0, 1].semilogx(ff, np.degrees(np.angle(Zn)), '--', lw=1, color='0.5')
        a[0, 0].legend(fontsize=8)
        nombre = self.meta.get('Circuito', '')
        self.fig.suptitle(f'{nombre} · {len(p)}/{p[-1]["total"]} puntos', fontsize=11)
        self.canvas.draw_idle()

    # ==========================================================================
    # COPIA
    # ==========================================================================
    def guardar_copia(self):
        if not self.filas:
            return
        sugerido = os.path.join(os.path.expanduser('~'), 'Desktop', 'medida_lockin.csv')
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Guardar copia', sugerido, 'CSV (*.csv)')
        if not ruta:
            return
        base = ruta[:-4] if ruta.lower().endswith('.csv') else ruta
        try:
            avisos = guardar_tabla(base, self._tabla(), self.meta)
        except OSError as e:
            QMessageBox.critical(self, 'Guardar copia', f'No se ha podido guardar:\n{e}')
            return
        for a in avisos:
            self._log_ahora(a)
        self._log_ahora(f'Copia guardada en {base}.csv')

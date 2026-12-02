# -*- coding: utf-8 -*-
"""
Pestaña «Medida LCR»: lo que hacía interfaz_lcr.py, con el instrumento de la pestaña Conexión.

- Circuito medido y valores nominales: deciden dónde y con qué nombre se guarda la medida
  (<carpeta>\\LCR meter\\RC-serie\\RC-serie_R1k_C100n.csv).
- Configuración de la medida (parámetros, señal, nivel, precisión, rango, promedios, retardo).
- Barrido en frecuencia o en nivel AC con iniciar / pausar / parar, gráfica en vivo y CSV
  escrito punto a punto. Al terminar: ajuste (si se elige modelo), _parametros.txt, Excel y PNG.
- Medida puntual (una o continua) y corrección de abierto / corto.

Los comandos, las pausas y el orden de operaciones son los de interfaz_lcr.py (ver medidas/lcr.py).
"""
import logging
import os
import time

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6 import QtCore, QtWidgets

from .. import NOMBRE_APP, __version__, config
from ..analisis import impedancia as imp
from ..formato import formato_si, leer_numero
from ..instrumentos.lcr7600 import PARAMETROS, PRECISIONES, nombre, parametros_desde_Z, unidad
from ..medidas import lcr as medida
from ..medidas import nombres
from ..medidas.fichero import FicheroMedida, guardar_tabla
from .comunes import HiloMedida, Indicador, Preguntador, nota
from .pestana_ajustes import abrir_en_explorador

log = logging.getLogger(__name__)
QMessageBox = QtWidgets.QMessageBox
Qt = QtCore.Qt

CLAVE = 'lcr'
CODIGOS = list(PARAMETROS)                                    # Z, P, RS, XS, CS, ...
ETIQUETAS = [f'{nombre(c)}  ({c})' for c in CODIGOS]
CIRCUITOS = ['R', 'RC serie', 'RC paralelo', 'RLC serie', 'RLC paralelo', 'Otro']
OTRO = 'Otro'
# componentes de cada circuito, en el orden del nombre del fichero
COMPONENTES = {'R': ('R',), 'RC serie': ('R', 'C'), 'RC paralelo': ('R', 'C'),
               'RLC serie': ('R', 'L', 'C'), 'RLC paralelo': ('R', 'L', 'C'), OTRO: ('R', 'L', 'C')}
SIN_AJUSTE = 'Ninguno'


class PestanaLCR(QtWidgets.QWidget):
    def __init__(self, gestor, cfg, parent=None):
        super().__init__(parent)
        self.gestor = gestor
        self.cfg = cfg
        self.medidas = []              # dicts de LCR7600.medir() del barrido actual
        self.variable_x = 'f'          # 'f' o 'nivel'
        self.ajuste = None             # (modelo, valores, errores, info)
        self.hilo = None
        self.modo = ''                 # 'barrido', 'puntual' o 'correccion'
        self.fichero = None            # FicheroMedida del barrido en curso
        self.meta = {}                 # metadatos del último barrido (para «Guardar copia»)
        self.n_total = 0
        self.t_inicio = 0.0
        self._ultimo_dibujo = 0.0
        self.preguntador = Preguntador(self)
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
        # columna izquierda: formularios (con barra de desplazamiento) y, debajo, siempre a la
        # vista, los botones de iniciar / pausar / parar y el progreso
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

        # --- instrumento
        g = QtWidgets.QGroupBox('Instrumento')
        gl = QtWidgets.QVBoxLayout(g)
        self.ind = Indicador('LCR 7600 Plus')
        self.lb_inst = nota('')
        gl.addWidget(self.ind)
        gl.addWidget(self.lb_inst)
        il.addWidget(g)

        # --- circuito
        g = QtWidgets.QGroupBox('Circuito medido')
        f = QtWidgets.QFormLayout(g)
        self.cb_circuito = QtWidgets.QComboBox()
        self.cb_circuito.addItems(CIRCUITOS)
        self.ed_otro = QtWidgets.QLineEdit()
        self.ed_otro.setPlaceholderText('nombre del circuito, p. ej. pelicula-Au')
        self.lb_otro = QtWidgets.QLabel('Nombre')
        self.ed_nom = {}
        f.addRow('Circuito', self.cb_circuito)
        f.addRow(self.lb_otro, self.ed_otro)
        for k, texto, ayuda in (('R', 'R nominal (Ω)', '1k, 2,2M'), ('L', 'L nominal (H)', '10m, 1u'),
                                ('C', 'C nominal (F)', '100n, 10p')):
            e = QtWidgets.QLineEdit()
            e.setPlaceholderText(ayuda)
            self.ed_nom[k] = (QtWidgets.QLabel(texto), e)
            f.addRow(*self.ed_nom[k])
            e.textChanged.connect(self._actualizar_destino)
        self.lb_destino = QtWidgets.QLabel()
        self.lb_destino.setWordWrap(True)
        self.lb_destino.setObjectName('nota')
        self.lb_destino.setTextInteractionFlags(Qt.TextSelectableByMouse)
        b = QtWidgets.QPushButton('Abrir carpeta')
        b.clicked.connect(self._abrir_carpeta)
        f.addRow(self.lb_destino)
        f.addRow(b)
        self.cb_circuito.currentTextChanged.connect(self._cambio_circuito)
        self.ed_otro.textChanged.connect(self._actualizar_destino)
        il.addWidget(g)

        # --- configuración (como interfaz_lcr.py)
        g = QtWidgets.QGroupBox('Configuración de la medida')
        f = QtWidgets.QFormLayout(g)
        self.cb_p = QtWidgets.QComboBox()
        self.cb_p.addItems(ETIQUETAS)
        self.cb_s = QtWidgets.QComboBox()
        self.cb_s.addItems(['Ninguno  (N)'] + ETIQUETAS)
        self.cb_ac = QtWidgets.QComboBox()
        self.cb_ac.addItems(['Tensión (V rms)', 'Corriente (A rms)'])
        self.ed_nivel = QtWidgets.QLineEdit()
        self.ed_frec = QtWidgets.QLineEdit()
        self.cb_prec = QtWidgets.QComboBox()
        self.cb_prec.addItems(list(PRECISIONES))
        self.cb_rango = QtWidgets.QComboBox()
        self.cb_rango.setEditable(True)
        self.cb_rango.addItems(['AUTO', 'HOLD'] + [str(i) for i in range(1, 60)])
        self.sp_aver = QtWidgets.QSpinBox()
        self.sp_aver.setRange(1, 999)
        self.ed_retardo = QtWidgets.QLineEdit()
        f.addRow('Parámetro primario', self.cb_p)
        f.addRow('Parámetro secundario', self.cb_s)
        f.addRow('Señal AC', self.cb_ac)
        f.addRow('Nivel AC', self.ed_nivel)
        f.addRow('Frecuencia (Hz)', self.ed_frec)
        f.addRow('Precisión', self.cb_prec)
        f.addRow('Rango', self.cb_rango)
        f.addRow('Promedios', self.sp_aver)
        f.addRow('Retardo (ms)', self.ed_retardo)
        f.addRow(nota('Z-θ, Rs-Xs, Cs-D, Cp-Rp, Ls-Q... permiten calcular todas las magnitudes y '
                      'ajustar modelos. En un barrido de frecuencia, «Frecuencia» no se usa.'))
        il.addWidget(g)

        # --- barrido
        g = QtWidgets.QGroupBox('Barrido')
        gl = QtWidgets.QGridLayout(g)
        self.cb_var = QtWidgets.QComboBox()
        self.cb_var.addItems(['Frecuencia (Hz)', 'Nivel AC'])
        self.cb_var.activated.connect(self._cambio_variable)
        self.ed_ini, self.ed_fin = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        self.sp_pts = QtWidgets.QSpinBox()
        self.sp_pts.setRange(2, 2000)
        self.ch_log = QtWidgets.QCheckBox('Escala logarítmica')
        self.cb_ajuste = QtWidgets.QComboBox()
        self.cb_ajuste.addItems([SIN_AJUSTE] + list(imp.MODELOS))
        b_aj = QtWidgets.QPushButton('Ajustar')
        b_aj.clicked.connect(lambda: self._ajustar())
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
        gl.addWidget(QtWidgets.QLabel('Variable'), 0, 0)
        gl.addWidget(self.cb_var, 0, 1, 1, 3)
        gl.addWidget(QtWidgets.QLabel('Inicio'), 1, 0)
        gl.addWidget(self.ed_ini, 1, 1)
        gl.addWidget(QtWidgets.QLabel('Fin'), 1, 2)
        gl.addWidget(self.ed_fin, 1, 3)
        gl.addWidget(QtWidgets.QLabel('Puntos'), 2, 0)
        gl.addWidget(self.sp_pts, 2, 1)
        gl.addWidget(self.ch_log, 2, 2, 1, 2)
        gl.addWidget(QtWidgets.QLabel('Ajuste'), 3, 0)
        gl.addWidget(self.cb_ajuste, 3, 1, 1, 2)
        gl.addWidget(b_aj, 3, 3)
        il.addWidget(g)
        # botones fijos (fuera de la zona con desplazamiento)
        marco = QtWidgets.QFrame()
        marco.setObjectName('tarjeta')
        ml = QtWidgets.QGridLayout(marco)
        ml.addWidget(self.b_iniciar, 0, 0, 1, 2)
        ml.addWidget(self.b_pausa, 0, 2)
        ml.addWidget(self.b_parar, 0, 3)
        ml.addWidget(self.barra, 1, 0, 1, 4)
        ml.addWidget(self.lb_progreso, 2, 0, 1, 4)
        cl.addWidget(marco)

        # --- medida puntual
        g = QtWidgets.QGroupBox('Medida puntual (no se guarda)')
        vl = QtWidgets.QVBoxLayout(g)
        self.lb_l1, self.lb_l2 = QtWidgets.QLabel('—'), QtWidgets.QLabel('')
        for lb in (self.lb_l1, self.lb_l2):
            lb.setObjectName('lectura')
            lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
            vl.addWidget(lb)
        hl = QtWidgets.QHBoxLayout()
        self.b_medir = QtWidgets.QPushButton('Medir')
        self.b_medir.clicked.connect(self.medir_puntual)
        self.ch_continua = QtWidgets.QCheckBox('Continua (hasta «Parar»)')
        hl.addWidget(self.b_medir)
        hl.addWidget(self.ch_continua, 1)
        vl.addLayout(hl)
        il.addWidget(g)

        # --- corrección
        g = QtWidgets.QGroupBox('Corrección')
        hl = QtWidgets.QHBoxLayout(g)
        self.b_open = QtWidgets.QPushButton('Corrección abierto')
        self.b_short = QtWidgets.QPushButton('Corrección corto')
        self.b_open.clicked.connect(lambda: self.corregir('OPEN'))
        self.b_short.clicked.connect(lambda: self.corregir('SHOR'))
        hl.addWidget(self.b_open)
        hl.addWidget(self.b_short)
        il.addWidget(g)
        il.addStretch(1)

        # --- panel derecho: gráficas, tabla y registro
        der = QtWidgets.QWidget()
        dl = QtWidgets.QVBoxLayout(der)
        dl.setContentsMargins(0, 0, 0, 0)
        self.tabs = QtWidgets.QTabWidget()
        w = QtWidgets.QWidget()
        wl = QtWidgets.QVBoxLayout(w)
        hl = QtWidgets.QHBoxLayout()
        hl.addWidget(QtWidgets.QLabel('Tercera gráfica:'))
        self.cb_graf3 = QtWidgets.QComboBox()
        self.cb_graf3.addItem('Nyquist')
        self.cb_graf3.currentIndexChanged.connect(lambda _: self._dibujar(forzar=True))
        hl.addWidget(self.cb_graf3)
        hl.addStretch(1)
        self.lb_ajuste = QtWidgets.QLabel('')
        self.lb_ajuste.setStyleSheet('font-family: Consolas; color: #1f4e79;')
        self.lb_ajuste.setTextInteractionFlags(Qt.TextSelectableByMouse)
        hl.addWidget(self.lb_ajuste)
        wl.addLayout(hl)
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
        self.tabs.addTab(self.registro, 'Registro')
        dl.addWidget(self.tabs, 1)
        hl = QtWidgets.QHBoxLayout()
        self.lb_fichero = nota('')
        self.lb_fichero.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.b_copia = QtWidgets.QPushButton('Guardar copia como…')
        self.b_copia.setToolTip('Guarda los puntos de la tabla en otra carpeta (por ejemplo, si se '
                                'ha quitado el pendrive a mitad de la medida)')
        self.b_copia.clicked.connect(self.guardar_copia)
        hl.addWidget(self.lb_fichero, 1)
        hl.addWidget(self.b_copia)
        dl.addLayout(hl)
        lay.addWidget(der, 1)

    # ==========================================================================
    # FORMULARIO
    # ==========================================================================
    def cargar_formulario(self):
        """Rellena el formulario con lo último que se usó (config['medida_lcr'])."""
        c = self.cfg['medida_lcr']
        self.cb_circuito.setCurrentText(c['circuito'] if c['circuito'] in CIRCUITOS else 'RC serie')
        self.ed_otro.setText(c['otro'])
        for k in ('R', 'C', 'L'):
            self.ed_nom[k][1].setText(c[k])
        self.cb_p.setCurrentIndex(CODIGOS.index(c['primario']) if c['primario'] in CODIGOS else 0)
        self.cb_s.setCurrentIndex(1 + CODIGOS.index(c['secundario']) if c['secundario'] in CODIGOS else 0)
        self.cb_ac.setCurrentIndex(0 if c['tipo_ac'] == 'V' else 1)
        self.ed_nivel.setText(c['nivel'])
        self.ed_frec.setText(c['frecuencia'])
        self.cb_prec.setCurrentText(c['precision'])
        self.cb_rango.setCurrentText(c['rango'])
        self.sp_aver.setValue(c['promedios'])
        self.ed_retardo.setText(c['retardo_ms'])
        self.cb_var.setCurrentIndex(0 if c['variable'] == 'f' else 1)
        self.ed_ini.setText(c['inicio'])
        self.ed_fin.setText(c['fin'])
        self.sp_pts.setValue(c['puntos'])
        self.ch_log.setChecked(c['log'])
        self._cambio_circuito(self.cb_circuito.currentText())
        if c['ajuste'] in imp.MODELOS or c['ajuste'] == SIN_AJUSTE:
            self.cb_ajuste.setCurrentText(c['ajuste'])

    def _recordar_formulario(self):
        p, s = self._codigos()
        self.cfg['medida_lcr'].update(
            circuito=self.cb_circuito.currentText(), otro=self.ed_otro.text().strip(),
            R=self.ed_nom['R'][1].text().strip(), C=self.ed_nom['C'][1].text().strip(),
            L=self.ed_nom['L'][1].text().strip(), primario=p, secundario=s,
            tipo_ac='V' if self.cb_ac.currentIndex() == 0 else 'I', nivel=self.ed_nivel.text().strip(),
            frecuencia=self.ed_frec.text().strip(), precision=self.cb_prec.currentText(),
            rango=self.cb_rango.currentText().strip() or 'AUTO', promedios=self.sp_aver.value(),
            retardo_ms=self.ed_retardo.text().strip(), variable=self._variable(),
            inicio=self.ed_ini.text().strip(), fin=self.ed_fin.text().strip(),
            puntos=self.sp_pts.value(), log=self.ch_log.isChecked(), ajuste=self.cb_ajuste.currentText())
        try:
            config.guardar(self.cfg)
        except OSError as e:
            log.warning('No se pudo guardar la configuración: %s', e)

    def _cambio_circuito(self, circuito):
        otro = circuito == OTRO
        self.lb_otro.setVisible(otro)
        self.ed_otro.setVisible(otro)
        for k, (lb, e) in self.ed_nom.items():
            visible = k in COMPONENTES[circuito]
            lb.setVisible(visible)
            e.setVisible(visible)
        if circuito in imp.MODELOS:                 # el ajuste por defecto es el del circuito
            self.cb_ajuste.setCurrentText(circuito)
        self._actualizar_destino()

    def _cambio_variable(self, i):
        """Como interfaz_lcr.py: valores típicos al cambiar de variable."""
        if i == 0:
            self.ed_ini.setText('20')
            self.ed_fin.setText('1M')
            self.ch_log.setChecked(True)
        else:
            self.ed_ini.setText('0.02' if self.cb_ac.currentIndex() == 0 else '0.001')
            self.ed_fin.setText('5' if self.cb_ac.currentIndex() == 0 else '0.1')
            self.ch_log.setChecked(False)

    def _variable(self):
        return 'f' if self.cb_var.currentIndex() == 0 else 'nivel'

    def _codigos(self):
        p = CODIGOS[self.cb_p.currentIndex()]
        i = self.cb_s.currentIndex()
        return p, ('N' if i == 0 else CODIGOS[i - 1])

    def _leer_ajustes(self):
        """Configuración del instrumento (la misma que _leer_config de interfaz_lcr.py)."""
        p, s = self._codigos()
        return dict(primario=p, secundario=s, tipo_ac='V' if self.cb_ac.currentIndex() == 0 else 'I',
                    nivel=leer_numero(self.ed_nivel.text()), frecuencia=leer_numero(self.ed_frec.text()),
                    precision=self.cb_prec.currentText(),
                    rango=self.cb_rango.currentText().strip() or 'AUTO',
                    promedios=self.sp_aver.value(), retardo_ms=leer_numero(self.ed_retardo.text(), 0.0))

    def _circuito(self):
        """(nombre del circuito, {componente: valor nominal}). Lanza ValueError si falta algo."""
        circuito = self.cb_circuito.currentText()
        if circuito == OTRO:
            circuito = self.ed_otro.text().strip()
            if not circuito:
                raise ValueError('Escribe el nombre del circuito.')
        nominales = {}
        for k in COMPONENTES[self.cb_circuito.currentText()]:
            texto = self.ed_nom[k][1].text()
            if self.cb_circuito.currentText() == OTRO and not texto.strip():
                continue                            # en «Otro» los valores son opcionales
            try:
                nominales[k] = leer_numero(texto)
            except ValueError as e:
                raise ValueError(f'{k} nominal: {e}') from None
        return circuito, nominales

    # ==========================================================================
    # DESTINO DE LOS DATOS
    # ==========================================================================
    def carpeta(self):
        return config.carpeta_instrumento(self.cfg, CLAVE)

    def _actualizar_destino(self, *_):
        carpeta = self.carpeta()
        try:
            circuito, nominales = self._circuito()
            base = nombres.ruta_medida(carpeta, circuito, nominales, crear=False)
            texto = f'Se guardará en:<br><b>{base}.csv</b>'
        except ValueError as e:
            texto = f'Se guardará en {carpeta}<br><span style="color:#a15c00">{e}</span>'
        if not self.cfg.get('carpeta_datos') and not config.buscar_carpeta_tfg():
            texto += ('<br><span style="color:#a15c00">No se encuentra la carpeta TFG del pendrive: '
                      'se usa Documentos.</span>')
        self.lb_destino.setText(texto)

    def _abrir_carpeta(self):
        try:
            circuito, _ = self._circuito()
            d = os.path.join(self.carpeta(), nombres.limpiar(circuito))
        except ValueError:
            d = self.carpeta()
        abrir_en_explorador(d if os.path.isdir(d) else self.carpeta())

    def actualizar_config(self):
        """Tras guardar los Ajustes (puede haber cambiado la carpeta de datos)."""
        self._actualizar_destino()

    # ==========================================================================
    # ESTADO DE LOS BOTONES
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
            self.lb_inst.setText(f'{inst.idn}  ·  {inst.recurso}')
        self._actualizar_botones()

    def _actualizar_botones(self):
        listo = self.gestor.instrumento(CLAVE) is not None and not self.ocupada()
        for b in (self.b_iniciar, self.b_medir, self.b_open, self.b_short):
            b.setEnabled(listo)
        self.b_parar.setEnabled(self.ocupada() and self.modo in ('barrido', 'puntual'))
        self.b_pausa.setEnabled(self.ocupada() and self.modo == 'barrido')
        if not (self.ocupada() and self.modo == 'barrido') and self.b_pausa.isChecked():
            self.b_pausa.blockSignals(True)
            self.b_pausa.setChecked(False)
            self.b_pausa.blockSignals(False)
        self.b_pausa.setText('Reanudar' if self.b_pausa.isChecked() else 'Pausar')
        self.b_copia.setEnabled(bool(self.medidas) and not self.ocupada())
        self.cb_circuito.setEnabled(not self.ocupada())

    def log(self, texto):
        self.registro.appendPlainText(texto)

    def _log_ahora(self, texto):
        self.log(f'{time.strftime("%H:%M:%S")}  {texto}')

    # ==========================================================================
    # BARRIDO
    # ==========================================================================
    def iniciar_barrido(self):
        inst = self.gestor.instrumento(CLAVE)
        if inst is None or self.ocupada() or self.gestor.ocupado(CLAVE):
            return
        try:
            ajustes = self._leer_ajustes()
            circuito, nominales = self._circuito()
            ini, fin = leer_numero(self.ed_ini.text()), leer_numero(self.ed_fin.text())
        except ValueError as e:
            QMessageBox.warning(self, 'Valor no válido', str(e))
            return
        var, logaritmica = self._variable(), self.ch_log.isChecked()
        error = medida.validar_barrido(var, ini, fin, logaritmica)
        if error:
            QMessageBox.warning(self, 'Rango', error)
            return
        valores = medida.lista_barrido(ini, fin, self.sp_pts.value(), logaritmica)

        p, s = ajustes['primario'], ajustes['secundario']
        meta = {
            'Programa': f'{NOMBRE_APP} v{__version__} (Medida LCR)',
            'Instrumento': inst.idn, 'Recurso': inst.recurso,
            'Conexion': inst.backend, 'Simulado': 'si' if inst.simulado else 'no',
            'Circuito': circuito,
        }
        for k, v in nominales.items():
            meta[f'{k} nominal ({imp.UNIDADES[k]})'] = v
        meta.update({
            'Parametro primario': nombre(p),
            'Parametro secundario': nombre(s) if s in PARAMETROS else 'Ninguno',
            'Variable barrida': 'frecuencia' if var == 'f' else 'nivel AC',
            'Inicio': ini, 'Fin': fin, 'Puntos previstos': len(valores),
            'Escala': 'log' if logaritmica else 'lineal',
            'Senal AC': ajustes['tipo_ac'], f'Nivel AC ({ajustes["tipo_ac"]} rms)': ajustes['nivel'],
            'Precision': ajustes['precision'], 'Rango': ajustes['rango'],
            'Promedios': ajustes['promedios'], 'Retardo (ms)': ajustes['retardo_ms'],
        })
        if var != 'f':
            meta['Frecuencia (Hz)'] = ajustes['frecuencia']
        if inst.simulado:
            d = inst.dut
            meta['Componente simulado'] = f'{d.tipo} R={d.R:g} C={d.C:g} L={d.L:g}'
        try:
            base = nombres.ruta_medida(self.carpeta(), circuito, nominales)
            self.fichero = FicheroMedida(base, meta)
        except OSError as e:
            QMessageBox.critical(self, 'No se puede guardar',
                                 f'No se puede crear el fichero de la medida en\n{self.carpeta()}\n\n{e}\n\n'
                                 '¿Está conectado el pendrive? Puedes elegir otra carpeta en «Ajustes».')
            self.fichero = None
            return
        self._recordar_formulario()

        self.meta = meta
        self.medidas = []
        self.ajuste = None
        self.lb_ajuste.setText('')
        self.variable_x = var
        self.n_total = len(valores)
        self.barra.setRange(0, len(valores))
        self.barra.setValue(0)
        self.lb_progreso.setText('')
        self.lb_fichero.setText(f'Guardando en {self.fichero.ruta_csv}')
        self.t_inicio = time.time()
        self._log_ahora(f'Fichero: {self.fichero.ruta_csv}')
        self._dibujar(forzar=True)
        fichero = self.fichero

        def trabajo(hilo):
            def al_punto(i, m):
                fichero.anadir(medida.fila_de_medida(m))        # primero al disco
                hilo.punto.emit(m)
            return medida.barrido(inst, ajustes, var, valores, hilo.debe_parar, hilo.esperar_pausa,
                                  al_punto, hilo.log)

        self._lanzar('barrido', trabajo)

    def _lanzar(self, modo, trabajo):
        self.modo = modo
        self.hilo = HiloMedida(trabajo, self)
        self.hilo.punto.connect(self._punto)
        self.hilo.registro.connect(self.log)
        self.hilo.acabado.connect(self._acabado)
        self.gestor.poner_ocupado(CLAVE, True)
        self.hilo.start()
        self._actualizar_botones()

    def _pausar(self, pausa):
        if self.hilo is not None and self.modo == 'barrido':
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

    def _punto(self, m):
        if self.modo == 'puntual':
            self._mostrar_lectura(m)
            return
        if self.modo != 'barrido':
            return
        self.medidas.append(m)
        self._mostrar_lectura(m)
        n = len(self.medidas)
        self.barra.setValue(n)
        dt = time.time() - self.t_inicio
        resto = dt / n * (self.n_total - n)
        if not (self.hilo and self.hilo.en_pausa()):
            self.lb_progreso.setText(f'{n}/{self.n_total} puntos · {dt:.0f} s · quedan ~{resto:.0f} s')
        self._dibujar()

    def _acabado(self, motivo, mensaje):
        modo, fichero = self.modo, self.fichero
        self.hilo.wait()
        self.hilo.deleteLater()
        self.hilo = None
        self.modo = ''
        self.fichero = None
        self.gestor.poner_ocupado(CLAVE, False)
        if modo == 'barrido':
            self._fin_barrido(fichero, motivo, mensaje)
        elif motivo == 'error':
            self.log('ERROR: ' + mensaje)
            QMessageBox.warning(self, 'Error de comunicación', mensaje.split('\n\n')[0])
        elif modo == 'correccion':
            self._log_ahora('Corrección ' + ('terminada' if motivo == 'completo' else 'cancelada'))
        self._actualizar_botones()

    def _fin_barrido(self, fichero, motivo, mensaje):
        n = len(self.medidas)
        dur = time.time() - self.t_inicio
        estado = {'completo': 'completo', 'detenido': 'detenido por el usuario'}.get(
            motivo, f'interrumpido por un error: {mensaje.splitlines()[0] if mensaje else ""}')
        self._log_ahora(f'Barrido {estado}: {n} puntos en {dur:.1f} s')
        self.lb_progreso.setText(f'{n}/{self.n_total} puntos · {estado}')
        self._actualizar_tabla()
        if self.cb_ajuste.currentText() != SIN_AJUSTE:
            self._ajustar(silencioso=True)
        self._dibujar(forzar=True)
        if fichero is not None:
            cols = imp.tabla_desde_medidas(self.medidas)
            extra = {'Estado': estado, 'Puntos': n, 'Duracion (s)': round(dur, 1)}
            ajuste_txt = imp.texto_ajuste(self.ajuste[0], *self.ajuste[1:]) if self.ajuste else None
            fig = self._figura_final(cols, os.path.basename(fichero.base))
            try:
                avisos = fichero.cerrar(extra, ajuste_txt, tabla=cols if n else None, fig=fig)
            except OSError as e:
                avisos = [f'No se han podido escribir los ficheros finales: {e}']
            for a in avisos:
                self._log_ahora(a)
            self._log_ahora(f'Guardado: {fichero.base}.csv / _parametros.txt'
                            + (' / .xlsx / .png' if n else ''))
            self.lb_fichero.setText(f'Guardado en {fichero.ruta_csv}')
            self._actualizar_destino()                # la siguiente será ..._2
        if motivo == 'error':
            self.log('ERROR: ' + mensaje)
            donde = f'\n\nLos {n} puntos medidos están guardados en\n{fichero.ruta_csv}' if fichero else ''
            QMessageBox.warning(self, 'Error durante el barrido', mensaje.split('\n\n')[0] + donde)

    def _figura_final(self, cols, titulo):
        """Como barrido.py: Bode de |Z| y θ + Nyquist con el ajuste, si hay Z y es en frecuencia.
        Si no, la figura de la pantalla."""
        Z = imp.Z_de_tabla(cols)
        if Z is not None and self.variable_x == 'f' and len(Z):
            modelo, valores = (self.ajuste[0], self.ajuste[1]) if self.ajuste else (None, None)
            return imp.figura_impedancia(cols['f (Hz)'], Z, modelo, valores,
                                         titulo=f'{titulo} - IET 7600 Plus')
        return self.fig if self.medidas else None

    # ==========================================================================
    # MEDIDA PUNTUAL Y CORRECCIÓN
    # ==========================================================================
    def medir_puntual(self):
        inst = self.gestor.instrumento(CLAVE)
        if inst is None or self.ocupada():
            return
        try:
            ajustes = self._leer_ajustes()
        except ValueError as e:
            QMessageBox.warning(self, 'Valor no válido', str(e))
            return
        continua = self.ch_continua.isChecked()
        self._lanzar('puntual', lambda hilo: medida.medida_puntual(
            inst, ajustes, continua, hilo.debe_parar, hilo.punto.emit))

    def corregir(self, tipo):
        inst = self.gestor.instrumento(CLAVE)
        if inst is None or self.ocupada():
            return
        texto = 'circuito ABIERTO' if tipo == 'OPEN' else 'CORTOCIRCUITO'
        if QMessageBox.question(self, 'Corrección', f'Se hará la corrección de {texto} con la '
                                f'configuración actual del instrumento.\n¿Continuar?') != QMessageBox.Yes:
            return

        def trabajo(hilo):
            hilo.log(f'Corrección de {texto}...')
            ok = inst.calibrar(tipo, lambda msg: self.preguntador.preguntar(
                'Corrección', f'El LCR indica:\n\n{msg}\n\nConecta el {texto} en los terminales y '
                              'pulsa Aceptar.'))
            return 'completo' if ok else 'cancelada'

        self._lanzar('correccion', trabajo)

    def _mostrar_lectura(self, m):
        cp, cs = m['p_codigo'], m['s_codigo']
        self.lb_l1.setText(f'{nombre(cp)} = {formato_si(m["primario"], unidad(cp))}')
        self.lb_l2.setText(f'{nombre(cs)} = {formato_si(m["secundario"], unidad(cs))}'
                           if cs in PARAMETROS else '')

    # ==========================================================================
    # TABLA, AJUSTE Y GRÁFICAS (como interfaz_lcr.py)
    # ==========================================================================
    def _actualizar_tabla(self):
        cols = imp.tabla_desde_medidas(self.medidas)
        claves = list(cols)
        self.tabla.clear()
        self.tabla.setColumnCount(len(claves))
        self.tabla.setRowCount(len(self.medidas))
        self.tabla.setHorizontalHeaderLabels(claves)
        for j, k in enumerate(claves):
            for i, v in enumerate(cols[k]):
                self.tabla.setItem(i, j, QtWidgets.QTableWidgetItem(f'{v:.6g}'))
        self.tabla.resizeColumnsToContents()
        actual = self.cb_graf3.currentText()
        self.cb_graf3.blockSignals(True)
        self.cb_graf3.clear()
        self.cb_graf3.addItems(['Nyquist'] + [k for k in claves if k != 'f (Hz)'])
        if actual and self.cb_graf3.findText(actual) >= 0:
            self.cb_graf3.setCurrentText(actual)
        self.cb_graf3.blockSignals(False)
        self.b_copia.setEnabled(bool(self.medidas) and not self.ocupada())

    def _ajustar(self, silencioso=False):
        modelo = self.cb_ajuste.currentText()
        if modelo == SIN_AJUSTE:
            if not silencioso:
                QMessageBox.information(self, 'Ajuste', 'Elige un modelo (R, RC, RLC).')
            return
        cols = imp.tabla_desde_medidas(self.medidas)
        Z = imp.Z_de_tabla(cols)
        if Z is None or self.variable_x != 'f' or len(Z) < len(imp.MODELOS[modelo]) + 1:
            msg = ('Para ajustar hay que medir una pareja que defina Z (Z-θ, Rs-Xs, Cs-D, Cp-Rp...) '
                   'en un barrido de frecuencia con suficientes puntos.')
            self._log_ahora(msg)
            if not silencioso:
                QMessageBox.information(self, 'Ajuste', msg)
            return
        try:
            _, nominales = self._circuito()
        except ValueError:
            nominales = None
        try:
            valores, errores, info = imp.ajustar(modelo, cols['f (Hz)'], Z, nominales or None)
        except Exception as e:
            self._log_ahora(f'Error en el ajuste: {e}')
            return
        self.ajuste = (modelo, valores, errores, info)
        self.log(imp.texto_ajuste(modelo, valores, errores, info))
        resumen = '   '.join(f'{k} = {formato_si(valores[k], imp.UNIDADES[k])}' for k in imp.MODELOS[modelo])
        if 'fc' in info:
            resumen += f'   fc = {formato_si(info["fc"], "Hz")}'
        if 'f0' in info:
            resumen += f'   f0 = {formato_si(info["f0"], "Hz")}   Q0 = {info["Q0"]:.3g}'
        self.lb_ajuste.setText(resumen)
        self._dibujar(forzar=True)

    def _dibujar(self, forzar=False):
        """Redibuja como mucho cada 0,3 s durante el barrido (si no, la ventana va a tirones)."""
        ahora = time.time()
        if not forzar and ahora - self._ultimo_dibujo < 0.3:
            if not self.temporizador.isActive():
                self.temporizador.start(300)
            return
        self._ultimo_dibujo = ahora
        if self.medidas and (forzar or self.tabla.rowCount() != len(self.medidas)):
            self._actualizar_tabla()
        self.fig.clear()
        gs = self.fig.add_gridspec(2, 2)
        ax1 = self.fig.add_subplot(gs[0, 0])
        ax2 = self.fig.add_subplot(gs[0, 1])
        ax3 = self.fig.add_subplot(gs[1, :])
        if not self.medidas:
            for a in (ax1, ax2, ax3):
                a.grid(True, alpha=0.3)
            ax1.set_title('Sin datos')
            self.canvas.draw_idle()
            return
        cp, cs = self.medidas[0]['p_codigo'], self.medidas[0]['s_codigo']
        if self.variable_x == 'f':
            x = np.array([m['frecuencia'] for m in self.medidas])
            xlab = 'f (Hz)'
        else:
            x = np.array([m['nivel'] for m in self.medidas])
            xlab = f'Nivel AC ({self.medidas[0]["tipo_ac"]} rms)'
        y1 = np.array([m['primario'] for m in self.medidas])
        y2 = np.array([m['secundario'] for m in self.medidas])
        xlog = self.variable_x == 'f' and np.all(x > 0) and x.max() / x.min() > 20

        def trazar(ax, y, cod, etiqueta=None):
            ax.plot(x, y, 'o-', ms=3.5, lw=1, label='medida')
            fin = y[np.isfinite(y)]
            pos = fin.size > 0 and np.all(fin > 0) and np.nanmax(fin) / max(np.nanmin(fin), 1e-300) > 20
            ax.set_xscale('log' if xlog else 'linear')
            ax.set_yscale('log' if pos else 'linear')
            ax.set_xlabel(xlab)
            ax.set_ylabel(etiqueta or f'{nombre(cod)} ({unidad(cod)})')
            ax.grid(True, which='both', alpha=0.3)

        trazar(ax1, y1, cp)
        if cs in PARAMETROS:
            trazar(ax2, y2, cs)
        else:
            ax2.set_axis_off()

        cols = imp.tabla_desde_medidas(self.medidas)
        Z = imp.Z_de_tabla(cols)
        g3 = self.cb_graf3.currentText() or 'Nyquist'
        if g3 == 'Nyquist':
            if Z is not None:
                ax3.plot(Z.real, -Z.imag, 'o-', ms=3.5, lw=1, label='medida')
                ax3.set_xlabel("Z' (Ω)")
                ax3.set_ylabel("-Z'' (Ω)")
            else:
                ax3.text(0.5, 0.5, 'Nyquist: mide una pareja que defina Z (p. ej. Z-θ)',
                         ha='center', va='center', transform=ax3.transAxes, color='#5b6470')
            ax3.grid(True, alpha=0.3)
        elif g3 in cols:
            trazar(ax3, np.asarray(cols[g3]), None, g3)

        if self.ajuste and self.variable_x == 'f' and Z is not None:
            modelo, valores = self.ajuste[0], self.ajuste[1]
            ff = (np.logspace(np.log10(x.min()), np.log10(x.max()), 400) if xlog
                  else np.linspace(x.min(), x.max(), 400))
            Zm = imp.Z_modelo(modelo, ff, valores)
            pm = parametros_desde_Z(Zm, ff)
            for ax, cod in ((ax1, cp), (ax2, cs)):
                if cod in pm:
                    ax.plot(ff, pm[cod], '-', lw=1.6, label=f'ajuste {modelo}')
                    imp.leyenda(ax)
            if g3 == 'Nyquist':
                ax3.plot(Zm.real, -Zm.imag, '-', lw=1.6, label=f'ajuste {modelo}')
                imp.leyenda(ax3)
        self.canvas.draw_idle()

    # ==========================================================================
    # COPIA
    # ==========================================================================
    def guardar_copia(self):
        if not self.medidas:
            return
        sugerido = os.path.join(os.path.expanduser('~'), 'Desktop', 'medida_LCR.csv')
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, 'Guardar copia', sugerido, 'CSV (*.csv)')
        if not ruta:
            return
        base = ruta[:-4] if ruta.lower().endswith('.csv') else ruta
        try:
            avisos = guardar_tabla(base, imp.tabla_desde_medidas(self.medidas), self.meta)
        except OSError as e:
            QMessageBox.critical(self, 'Guardar copia', f'No se ha podido guardar:\n{e}')
            return
        for a in avisos:
            self._log_ahora(a)
        self._log_ahora(f'Copia guardada en {base}.csv')

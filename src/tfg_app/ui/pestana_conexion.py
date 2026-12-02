# -*- coding: utf-8 -*-
"""
Pestaña «Conexión»: drivers instalados, búsqueda de instrumentos y conexión de cada uno
(real o simulado), con su estado y su identificación (*IDN?).
"""
from datetime import datetime

from PySide6 import QtCore, QtWidgets

from ..formato import leer_numero, texto_numero
from ..instrumentos import lcr7600, sr830, visa
from .comunes import Aviso, Indicador, lanzar, nota
from .gestor import NOMBRES

QMessageBox = QtWidgets.QMessageBox


# ==============================================================================
# TARJETA DE UN INSTRUMENTO
# ==============================================================================

class TarjetaInstrumento(QtWidgets.QFrame):
    """Recuadro con el estado, el recurso, el modo simulado y el botón de conectar de un instrumento.
    Las subclases definen los campos del componente simulado y cómo se crea el instrumento."""

    clave = ''
    titulo = ''
    esquema = ''

    def __init__(self, gestor, cfg, recordar, parent=None):
        super().__init__(parent)
        self.setObjectName('tarjeta')
        self.gestor, self.cfg, self.recordar = gestor, cfg, recordar
        self.campos_sim = {}
        v = QtWidgets.QVBoxLayout(self)
        t = QtWidgets.QLabel(self.titulo)
        t.setObjectName('titulo')
        v.addWidget(t)
        self.indicador = Indicador(grande=True)
        v.addWidget(self.indicador)

        form = QtWidgets.QFormLayout()
        self.cb_recurso = QtWidgets.QComboBox()
        self.cb_recurso.setEditable(True)
        self.cb_recurso.setMinimumWidth(220)
        self.cb_recurso.setToolTip('GPIB0::8::INSTR, ASRL3::INSTR, COM3...')
        form.addRow('Recurso', self.cb_recurso)
        self._campos_extra(form)
        v.addLayout(form)

        self.ch_sim = QtWidgets.QCheckBox('Modo simulado (sin instrumento, datos realistas)')
        self.ch_sim.toggled.connect(self._cambio_sim)
        v.addWidget(self.ch_sim)
        self.g_sim = QtWidgets.QGroupBox('Componente simulado')
        fs = QtWidgets.QFormLayout(self.g_sim)
        self._campos_simulador(fs)
        if self.esquema:
            e = QtWidgets.QLabel(self.esquema)
            e.setStyleSheet('font-family: Consolas; color: #1f4e79;')
            fs.addRow(e)
        v.addWidget(self.g_sim)

        self.b_conectar = QtWidgets.QPushButton('Conectar')
        self.b_conectar.setObjectName('principal')
        self.b_conectar.clicked.connect(self._pulsar)
        v.addWidget(self.b_conectar)

        self.lb_idn = QtWidgets.QLabel('—')
        self.lb_idn.setObjectName('idn')
        self.lb_idn.setWordWrap(True)
        self.lb_idn.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.lb_backend = nota('')
        fi = QtWidgets.QFormLayout()
        fi.addRow('Identificación', self.lb_idn)
        fi.addRow('Conexión', self.lb_backend)
        v.addLayout(fi)
        v.addStretch(1)

        self.aplicar_config()
        gestor.cambiado.connect(lambda c: c == self.clave and self.actualizar())
        self.actualizar()

    # -------------------------------------------------------------- para las subclases
    def _campos_extra(self, form):
        pass

    def _campos_simulador(self, form):
        raise NotImplementedError

    def _fabrica_real(self, recurso):
        raise NotImplementedError

    def _fabrica_simulada(self, valores):
        raise NotImplementedError

    def _anadir_sim(self, form, clave, etiqueta, ayuda=''):
        e = QtWidgets.QLineEdit()
        if ayuda:
            e.setToolTip(ayuda)
        form.addRow(etiqueta, e)
        self.campos_sim[clave] = e
        return e

    def _combo_sim(self, form, clave, etiqueta, opciones):
        c = QtWidgets.QComboBox()
        c.addItems(opciones)
        form.addRow(etiqueta, c)
        self.campos_sim[clave] = c
        return c

    # -------------------------------------------------------------- configuración
    def cfg_inst(self):
        return self.cfg[self.clave]

    def aplicar_config(self):
        """Rellena los campos con la configuración (solo si no está conectado)."""
        if self.gestor.conectado(self.clave) or self.gestor.en_transicion(self.clave):
            return
        c = self.cfg_inst()
        self.cb_recurso.setEditText(c['recurso'])
        self.ch_sim.setChecked(c['simulado'])
        for k, w in self.campos_sim.items():
            valor = c['sim'][k]
            if isinstance(w, QtWidgets.QComboBox):
                w.setCurrentText(str(valor))
            else:
                w.setText(texto_numero(valor))
        self._cambio_sim(self.ch_sim.isChecked())

    def poner_recursos(self, recursos):
        """Opciones del desplegable (conserva lo escrito)."""
        actual = self.cb_recurso.currentText()
        self.cb_recurso.blockSignals(True)
        self.cb_recurso.clear()
        self.cb_recurso.addItems(recursos)
        self.cb_recurso.setEditText(actual)
        self.cb_recurso.blockSignals(False)

    def _leer_sim(self):
        valores = {}
        for k, w in self.campos_sim.items():
            if isinstance(w, QtWidgets.QComboBox):
                valores[k] = w.currentText()
            else:
                v = leer_numero(w.text())
                if v < 0 or (v == 0 and k not in ('Cp_pF', 'Rsrc')):
                    raise ValueError(f'El valor de {k} del componente simulado debe ser positivo.')
                valores[k] = v
        return valores

    # -------------------------------------------------------------- acciones
    def _cambio_sim(self, sim):
        self.g_sim.setVisible(sim)
        self.actualizar()

    def _pulsar(self):
        if self.gestor.conectado(self.clave):
            self.gestor.desconectar(self.clave)
            return
        self.conectar()

    def conectar(self, silencioso=False):
        """Lee el formulario y pide al gestor que conecte (en segundo plano)."""
        if self.gestor.conectado(self.clave) or self.gestor.en_transicion(self.clave):
            return
        sim = self.ch_sim.isChecked()
        recurso = self.cb_recurso.currentText().strip()
        try:
            if sim:
                valores = self._leer_sim()
                fabrica = self._fabrica_simulada(valores)
            else:
                if not recurso:
                    raise ValueError('Escribe o elige el recurso del instrumento (p. ej. GPIB0::8::INSTR).')
                valores = None
                fabrica = self._fabrica_real(recurso)
        except ValueError as e:
            if not silencioso:
                QMessageBox.warning(self, self.titulo, str(e))
            return
        self.recordar(self.clave, recurso=recurso, simulado=sim, sim=valores)
        self.gestor.conectar(self.clave, fabrica)

    def actualizar(self):
        estado, detalle = self.gestor.estado(self.clave)
        self.indicador.poner(estado, detalle if estado == 'error' else '')
        inst = self.gestor.instrumento(self.clave)
        conectado = inst is not None
        transicion = self.gestor.en_transicion(self.clave)
        ocupado = self.gestor.ocupado(self.clave)
        self.b_conectar.setText('Desconectar' if conectado else 'Conectar')
        self.b_conectar.setObjectName('peligro' if conectado else 'principal')
        self.b_conectar.style().unpolish(self.b_conectar)
        self.b_conectar.style().polish(self.b_conectar)
        self.b_conectar.setEnabled(not transicion and not ocupado)
        self.b_conectar.setToolTip('No se puede desconectar mientras se mide.' if ocupado else '')
        editable = not conectado and not transicion
        self.ch_sim.setEnabled(editable)
        self.cb_recurso.setEnabled(editable and not self.ch_sim.isChecked())
        self.g_sim.setEnabled(editable)
        for w in self._widgets_extra():
            w.setEnabled(editable and not self.ch_sim.isChecked())
        if conectado:
            self.lb_idn.setText(inst.idn)
            self.lb_backend.setText('simulador' if inst.simulado else f'{inst.recurso} mediante {inst.backend}')
        elif estado in ('desconectado', 'error'):
            self.lb_idn.setText('—')
            self.lb_backend.setText('')

    def _widgets_extra(self):
        return []


class TarjetaSR830(TarjetaInstrumento):
    clave = 'sr830'
    titulo = 'Lock-in SR830'
    esquema = 'Sine Out (Rsrc) ── DUT ──┬── entrada A\n                          Rs ‖ Cp a masa'

    def _campos_simulador(self, form):
        self._combo_sim(form, 'circuito', 'Circuito', sr830.CIRCUITOS)
        self._anadir_sim(form, 'R', 'R (Ω)', 'Admite prefijos: 1k, 2.2M')
        self._anadir_sim(form, 'C', 'C (F)', 'Admite prefijos: 100n, 10p')
        self._anadir_sim(form, 'Rs', 'Rs a masa (Ω)', 'Sin resistencia de medida: la entrada, 10M')
        self._anadir_sim(form, 'Cp_pF', 'Cp en paralelo con Rs (pF)')
        self._anadir_sim(form, 'Rsrc', 'Rsrc del Sine Out (Ω)')

    def _fabrica_real(self, recurso):
        timeout = int(self.cfg_inst()['timeout_s'] * 1000)
        return lambda: sr830.SR830(recurso, timeout_ms=timeout)

    def _fabrica_simulada(self, valores):
        return lambda: sr830.SR830Simulado(**valores)


class TarjetaLCR(TarjetaInstrumento):
    clave = 'lcr'
    titulo = 'LCR IET 7600 Plus'

    def _campos_extra(self, form):
        self.cb_baudios = QtWidgets.QComboBox()
        self.cb_baudios.addItems(['9600', '4800', '2400', '1200'])
        self.cb_baudios.setToolTip('Solo para RS-232 (MENU > I/O > RS-232 del 7600)')
        form.addRow('Baudios (RS-232)', self.cb_baudios)

    def _widgets_extra(self):
        return [self.cb_baudios]

    def aplicar_config(self):
        super().aplicar_config()
        if not self.gestor.conectado(self.clave):
            self.cb_baudios.setCurrentText(str(self.cfg_inst()['baudios']))

    def _campos_simulador(self, form):
        self._combo_sim(form, 'tipo', 'Componente', list(lcr7600.ModeloDUT.TIPOS))
        self._anadir_sim(form, 'R', 'R (Ω)', 'Admite prefijos: 1k, 2.2M')
        self._anadir_sim(form, 'C', 'C (F)', 'Admite prefijos: 100n, 10p')
        self._anadir_sim(form, 'L', 'L (H)', 'Admite prefijos: 10m, 1u')

    def _fabrica_real(self, recurso):
        timeout = int(self.cfg_inst()['timeout_s'] * 1000)
        baudios = int(self.cb_baudios.currentText())
        self.cfg_inst()['baudios'] = baudios
        return lambda: lcr7600.LCR7600Real(recurso, timeout_ms=timeout, baudios=baudios)

    def _fabrica_simulada(self, valores):
        dut = lcr7600.ModeloDUT(valores['tipo'], R=valores['R'], C=valores['C'], L=valores['L'])
        return lambda: lcr7600.LCR7600Simulado(dut)


# ==============================================================================
# PESTAÑA
# ==============================================================================

class PestanaConexion(QtWidgets.QWidget):
    def __init__(self, gestor, cfg, recordar, parent=None):
        super().__init__(parent)
        self.gestor = gestor
        self._buscando = False
        # todo dentro de una zona desplazable: en pantallas pequeñas (o con el escalado de Windows
        # al 125-150 %) aparece una barra en vez de aplastar los campos
        externo = QtWidgets.QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        zona = QtWidgets.QScrollArea()
        zona.setWidgetResizable(True)
        zona.setFrameShape(QtWidgets.QFrame.NoFrame)
        externo.addWidget(zona)
        contenido = QtWidgets.QWidget()
        zona.setWidget(contenido)
        lay = QtWidgets.QVBoxLayout(contenido)
        arriba = QtWidgets.QHBoxLayout()
        lay.addLayout(arriba)

        # --- drivers
        g = QtWidgets.QGroupBox('Drivers instalados en este PC')
        gl = QtWidgets.QVBoxLayout(g)
        self.filas_backend = {}
        for nombre, texto in (('NI-VISA', 'NI-VISA'), ('NI-488.2', 'NI-488.2 (GPIB)'),
                              ('pyvisa-py', 'pyvisa-py (puerto serie)')):
            ind = Indicador(texto)
            ind.poner('conectando', texto='comprobando…')
            gl.addWidget(ind)
            self.filas_backend[nombre] = ind
        self.aviso_drivers = Aviso()
        gl.addWidget(self.aviso_drivers)
        self.b_drivers = QtWidgets.QPushButton('Comprobar de nuevo')
        self.b_drivers.clicked.connect(self.comprobar_drivers)
        gl.addWidget(self.b_drivers, alignment=QtCore.Qt.AlignLeft)
        gl.addStretch(1)
        arriba.addWidget(g, 1)

        # --- búsqueda
        g = QtWidgets.QGroupBox('Instrumentos encontrados')
        gl = QtWidgets.QGridLayout(g)
        self.b_buscar = QtWidgets.QPushButton('Buscar instrumentos')
        self.b_buscar.clicked.connect(lambda: self.buscar(sondear_gpib=True))
        self.lb_busqueda = nota('')
        self.lista = QtWidgets.QListWidget()
        self.lista.setMinimumHeight(70)
        gl.addWidget(self.b_buscar, 0, 0)
        gl.addWidget(self.lb_busqueda, 0, 1)
        gl.addWidget(self.lista, 1, 0, 1, 2)
        gl.setColumnStretch(1, 1)
        arriba.addWidget(g, 1)

        # --- instrumentos
        fila = QtWidgets.QHBoxLayout()
        self.tarjetas = {'sr830': TarjetaSR830(gestor, cfg, recordar), 'lcr': TarjetaLCR(gestor, cfg, recordar)}
        for t in self.tarjetas.values():
            fila.addWidget(t, 1)
        lay.addLayout(fila, 1)
        lay.addWidget(nota('El modo simulado genera datos realistas a partir del componente indicado, para '
                           'probar y enseñar el programa sin instrumentos. Las direcciones por defecto se '
                           'cambian en Ajustes.'))

        gestor.cambiado.connect(lambda _c: self._actualizar_busqueda())
        self.comprobar_drivers()
        self.buscar(sondear_gpib=False)          # al abrir, sin reiniciar el bus GPIB

    # -------------------------------------------------------------- drivers
    def comprobar_drivers(self):
        self.b_drivers.setEnabled(False)
        lanzar(self, visa.estado_backends, al_terminar=self._mostrar_drivers,
               al_fallar=lambda m: self.aviso_drivers.poner(f'No se han podido comprobar los drivers: {m}'))

    def _mostrar_drivers(self, estado):
        self.b_drivers.setEnabled(True)
        for nombre, (ok, detalle) in estado.items():
            self.filas_backend[nombre].poner('conectado' if ok else 'desconectado', texto=detalle)
        self.aviso_drivers.poner(visa.texto_ayuda(estado))

    # -------------------------------------------------------------- búsqueda
    def _actualizar_busqueda(self):
        bloqueo = self.gestor.alguno_ocupado() or any(self.gestor.en_transicion(c) for c in NOMBRES)
        self.b_buscar.setEnabled(not self._buscando and not bloqueo)
        self.b_buscar.setToolTip('No se puede buscar mientras se mide o se conecta: la búsqueda GPIB '
                                 'reinicia el bus.' if bloqueo else
                                 'Busca instrumentos GPIB (reinicia el bus GPIB), VISA y puertos serie.')

    def buscar(self, sondear_gpib=True):
        if self._buscando:
            return
        self._buscando = True
        self._actualizar_busqueda()
        self.lb_busqueda.setText('Buscando…')

        def trabajo():
            return visa.listar_recursos(sondear_gpib=sondear_gpib), visa.puertos_serie()

        lanzar(self, trabajo, al_terminar=self._mostrar_busqueda, al_fallar=self._fallo_busqueda)

    def _mostrar_busqueda(self, resultado):
        recursos, puertos = resultado
        descripcion = dict(puertos)
        todos = list(recursos) + [r for r, _ in puertos if r not in recursos]
        self.lista.clear()
        for r in todos:
            self.lista.addItem(f'{r}    {descripcion[r]}' if r in descripcion else r)
        if not todos:
            self.lista.addItem('(no se ha encontrado ningún instrumento ni puerto serie)')
        for t in self.tarjetas.values():
            t.poner_recursos(todos)
        self.lb_busqueda.setText(f'{len(todos)} recursos · {datetime.now():%H:%M:%S}')
        self._buscando = False
        self._actualizar_busqueda()

    def _fallo_busqueda(self, mensaje):
        self.lb_busqueda.setText('Error al buscar')
        self._buscando = False
        self._actualizar_busqueda()
        QMessageBox.warning(self, 'Buscar instrumentos', mensaje)

    # -------------------------------------------------------------- otros
    def aplicar_config(self):
        for t in self.tarjetas.values():
            t.aplicar_config()

    def conectar_todos(self):
        for t in self.tarjetas.values():
            t.conectar(silencioso=True)

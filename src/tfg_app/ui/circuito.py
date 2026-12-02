# -*- coding: utf-8 -*-
"""
Grupo «Circuito medido» de las pestañas de medida: circuito, valores nominales y dónde se
guardará la medida (<carpeta del instrumento>\\<circuito>\\<circuito>_<valores>.csv).
"""
import os

from PySide6 import QtCore, QtWidgets

from .. import config
from ..formato import leer_numero
from ..medidas import nombres
from .pestana_ajustes import abrir_en_explorador

OTRO = 'Otro'
ETIQUETAS = {'R': ('R nominal (Ω)', '1k, 2,2M'), 'L': ('L nominal (H)', '10m, 1u'),
             'C': ('C nominal (F)', '100n, 10p')}


class GrupoCircuito(QtWidgets.QGroupBox):
    cambiado = QtCore.Signal(str)                    # circuito elegido en la lista

    def __init__(self, cfg, clave, componentes, esquemas=None, parent=None):
        """componentes: {circuito: (componentes en el orden del nombre)}; debe incluir OTRO.
        esquemas: {circuito: dibujo en texto} (opcional)."""
        super().__init__('Circuito medido', parent)
        self.cfg, self.clave = cfg, clave
        self.componentes = componentes
        self.esquemas = esquemas or {}
        f = QtWidgets.QFormLayout(self)
        self.cb_circuito = QtWidgets.QComboBox()
        self.cb_circuito.addItems(list(componentes))
        self.lb_esquema = QtWidgets.QLabel()
        self.lb_esquema.setStyleSheet('font-family: Consolas; color: #1f4e79;')
        self.ed_otro = QtWidgets.QLineEdit()
        self.ed_otro.setPlaceholderText('nombre del circuito, p. ej. pelicula-Au')
        self.lb_otro = QtWidgets.QLabel('Nombre')
        f.addRow('Circuito', self.cb_circuito)
        f.addRow(self.lb_esquema)
        f.addRow(self.lb_otro, self.ed_otro)
        usados = [k for k in ('R', 'L', 'C') if any(k in c for c in componentes.values())]
        self.ed_nom = {}
        for k in usados:
            texto, ayuda = ETIQUETAS[k]
            e = QtWidgets.QLineEdit()
            e.setPlaceholderText(ayuda)
            self.ed_nom[k] = (QtWidgets.QLabel(texto), e)
            f.addRow(*self.ed_nom[k])
            e.textChanged.connect(self.actualizar_destino)
        self.lb_destino = QtWidgets.QLabel()
        self.lb_destino.setWordWrap(True)
        self.lb_destino.setObjectName('nota')
        self.lb_destino.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        b = QtWidgets.QPushButton('Abrir carpeta')
        b.clicked.connect(self.abrir_carpeta)
        f.addRow(self.lb_destino)
        f.addRow(b)
        self.cb_circuito.currentTextChanged.connect(self._cambio)
        self.ed_otro.textChanged.connect(self.actualizar_destino)
        self._cambio(self.cb_circuito.currentText())

    # -------------------------------------------------------------- valores
    def cargar(self, c):
        """c: dict con circuito, otro y los valores nominales en texto."""
        if c.get('circuito') in self.componentes:
            self.cb_circuito.setCurrentText(c['circuito'])
        self.ed_otro.setText(c.get('otro', ''))
        for k, (_, e) in self.ed_nom.items():
            e.setText(c.get(k, ''))
        self._cambio(self.cb_circuito.currentText())

    def valores(self):
        """Para guardar en la configuración."""
        d = {'circuito': self.cb_circuito.currentText(), 'otro': self.ed_otro.text().strip()}
        d.update({k: e.text().strip() for k, (_, e) in self.ed_nom.items()})
        return d

    def tipo(self):
        """El elegido en la lista ('RC serie', ..., 'Otro')."""
        return self.cb_circuito.currentText()

    def circuito(self):
        """(nombre del circuito, {componente: valor nominal}). Lanza ValueError si falta algo."""
        tipo = self.tipo()
        nombre = tipo
        if tipo == OTRO:
            nombre = self.ed_otro.text().strip()
            if not nombre:
                raise ValueError('Escribe el nombre del circuito.')
        nominales = {}
        for k in self.componentes[tipo]:
            texto = self.ed_nom[k][1].text()
            if tipo == OTRO and not texto.strip():
                continue                            # en «Otro» los valores son opcionales
            try:
                nominales[k] = leer_numero(texto)
            except ValueError as e:
                raise ValueError(f'{k} nominal: {e}') from None
        return nombre, nominales

    def _cambio(self, tipo):
        otro = tipo == OTRO
        self.lb_otro.setVisible(otro)
        self.ed_otro.setVisible(otro)
        for k, (lb, e) in self.ed_nom.items():
            visible = k in self.componentes[tipo]
            lb.setVisible(visible)
            e.setVisible(visible)
        self.lb_esquema.setText(self.esquemas.get(tipo, ''))
        self.lb_esquema.setVisible(tipo in self.esquemas)
        self.actualizar_destino()
        self.cambiado.emit(tipo)

    # -------------------------------------------------------------- destino
    def carpeta(self):
        return config.carpeta_instrumento(self.cfg, self.clave)

    def nueva_ruta(self):
        """Ruta base (sin extensión) para empezar una medida ahora (crea la carpeta)."""
        nombre, nominales = self.circuito()
        return nombres.ruta_medida(self.carpeta(), nombre, nominales)

    def actualizar_destino(self, *_):
        carpeta = self.carpeta()
        try:
            nombre, nominales = self.circuito()
            base = nombres.ruta_medida(carpeta, nombre, nominales, crear=False)
            texto = f'Se guardará en:<br><b>{base}.csv</b>'
        except ValueError as e:
            texto = f'Se guardará en {carpeta}<br><span style="color:#a15c00">{e}</span>'
        if not self.cfg.get('carpeta_datos') and not config.buscar_carpeta_tfg():
            texto += ('<br><span style="color:#a15c00">No se encuentra la carpeta TFG del pendrive: '
                      'se usa Documentos.</span>')
        self.lb_destino.setText(texto)

    def abrir_carpeta(self):
        try:
            nombre, _ = self.circuito()
            d = os.path.join(self.carpeta(), nombres.limpiar(nombre))
        except ValueError:
            d = self.carpeta()
        abrir_en_explorador(d if os.path.isdir(d) else self.carpeta())

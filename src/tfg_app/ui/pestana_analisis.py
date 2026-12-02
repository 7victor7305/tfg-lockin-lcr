# -*- coding: utf-8 -*-
"""
Pestaña «Análisis».

- Un barrido: lo que hacía analizar_csv_7600.py (lee 7600, Lock-in, CSV de la app y cualquier tabla;
  ajusta R/RC/RLC; Bode, Nyquist, Rs/Xs, valor equivalente y residuos; guarda CSV, Excel, PNG y
  _parametros.txt).
- Comparar: superpone varias medidas en las mismas gráficas.
- Electrodos interdigitados: factor geométrico y permitividad (modelos.py del hub).

Todas las figuras se pueden exportar a PNG, PDF o SVG.
"""
import logging
import os
import traceback

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6 import QtCore, QtWidgets

from .. import config
from ..analisis import barridos, comparar, lectores, modelos
from ..analisis.impedancia import UNIDADES
from ..formato import formato_si, leer_numero
from .comunes import nota
from .pestana_ajustes import abrir_en_explorador

log = logging.getLogger(__name__)
QMessageBox = QtWidgets.QMessageBox
Qt = QtCore.Qt

FILTRO_TABLAS = 'Tablas (*.csv *.CSV *.txt *.tsv *.dat *.xlsx *.xls);;CSV (*.csv *.CSV);;Todos (*.*)'
FILTRO_FIGURAS = 'PNG (*.png);;PDF (*.pdf);;SVG (*.svg)'


def _num_opcional(texto):
    """Como num() de analizar_csv_7600.py: vacío -> None."""
    return leer_numero(texto, None) if str(texto).strip() else None


def medidas_recientes(cfg, maximo=40):
    """CSV de medidas en las carpetas de los instrumentos (sin los de resultados), más recientes primero."""
    out = []
    for clave in config.SUBCARPETAS:
        raiz = config.carpeta_instrumento(cfg, clave)
        if not os.path.isdir(raiz):
            continue
        for d, subdirs, ficheros in os.walk(raiz):
            subdirs[:] = [s for s in subdirs if s.lower() not in ('analisis', '.venv', '__pycache__', 'hub')]
            out += [os.path.join(d, f) for f in ficheros if f.lower().endswith('.csv')]
    try:
        out.sort(key=os.path.getmtime, reverse=True)
    except OSError:
        pass
    return out[:maximo]


def exportar_figura(padre, fig, nombre):
    """Diálogo para guardar la figura en PNG, PDF o SVG."""
    sugerido = os.path.join(os.path.expanduser('~'), 'Desktop', nombre + '.png')
    ruta, filtro = QtWidgets.QFileDialog.getSaveFileName(padre, 'Exportar figura', sugerido, FILTRO_FIGURAS)
    if not ruta:
        return None
    if not os.path.splitext(ruta)[1]:
        ruta += '.' + filtro.split('*.')[1].rstrip(')')
    try:
        fig.savefig(ruta, dpi=200, bbox_inches='tight')
    except Exception as e:
        QMessageBox.critical(padre, 'Exportar figura', f'No se ha podido guardar:\n{e}')
        return None
    return ruta


def _lienzo(padre, figsize):
    fig = Figure(figsize=figsize, layout='constrained')
    canvas = FigureCanvasQTAgg(fig)
    w = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(NavigationToolbar2QT(canvas, padre))
    lay.addWidget(canvas, 1)
    return fig, canvas, w


def _columna_izquierda(ancho=420):
    """Columna con desplazamiento para los formularios. Devuelve (widget exterior, layout interior)."""
    izq = QtWidgets.QWidget()
    il = QtWidgets.QVBoxLayout(izq)
    il.setContentsMargins(0, 0, 6, 0)
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(izq)
    scroll.setFixedWidth(ancho)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
    return scroll, il


# ==============================================================================
# UN BARRIDO
# ==============================================================================

class AnalisisBarrido(QtWidgets.QWidget):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.res = None
        lay = QtWidgets.QHBoxLayout(self)
        scroll, v = _columna_izquierda()
        lay.addWidget(scroll)

        g = QtWidgets.QGroupBox('Fichero (7600, Lock-in, app o cualquier tabla)')
        gl = QtWidgets.QGridLayout(g)
        self.cb_fich = QtWidgets.QComboBox()
        self.cb_fich.setEditable(True)
        self.cb_fich.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.cb_fich.lineEdit().setPlaceholderText('ruta del fichero')
        b_exam = QtWidgets.QPushButton('Examinar…')
        b_exam.clicked.connect(self._examinar)
        b_ref = QtWidgets.QPushButton('Buscar medidas')
        b_ref.setToolTip('Los .csv del pendrive del 7600 y las últimas medidas de «Lock IN» y «LCR meter»')
        b_ref.clicked.connect(self.buscar)
        gl.addWidget(self.cb_fich, 0, 0, 1, 2)
        gl.addWidget(b_exam, 1, 0)
        gl.addWidget(b_ref, 1, 1)
        v.addWidget(g)

        g = QtWidgets.QGroupBox('Circuito')
        f = QtWidgets.QFormLayout(g)
        self.cb_circ = QtWidgets.QComboBox()
        self.cb_circ.addItems(barridos.CIRCUITOS)
        self.lb_esq = QtWidgets.QLabel()
        self.lb_esq.setStyleSheet('font-family: Consolas; color: #1f4e79;')
        self.cb_circ.currentTextChanged.connect(lambda t: self.lb_esq.setText(barridos.ESQUEMAS[t]))
        self.cb_circ.currentTextChanged.connect(lambda _t: self._mostrar_carpeta())
        self.lb_esq.setText(barridos.ESQUEMAS[self.cb_circ.currentText()])
        f.addRow('Tipo', self.cb_circ)
        f.addRow(self.lb_esq)
        self.ed_nom = {}
        for k, ph in (('R', '1k'), ('L', '10m'), ('C', '100n')):
            e = QtWidgets.QLineEdit()
            e.setPlaceholderText(f'p. ej. {ph}  (opcional)')
            f.addRow(f'{k} nominal ({UNIDADES[k]})', e)
            self.ed_nom[k] = e
        v.addWidget(g)

        g = QtWidgets.QGroupBox('Ajuste')
        f = QtWidgets.QFormLayout(g)
        self.ed_fmin, self.ed_fmax = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        self.ed_fmin.setPlaceholderText('vacío = desde el primer punto')
        self.ed_fmax.setPlaceholderText('vacío = hasta el último punto')
        self.ch_fase = QtWidgets.QCheckBox('Excluir puntos con |θ| > 90°')
        self.ch_fase.setChecked(True)
        f.addRow('f mínima (Hz)', self.ed_fmin)
        f.addRow('f máxima (Hz)', self.ed_fmax)
        f.addRow(self.ch_fase)
        f.addRow(nota('Acota el rango si los extremos se apartan del modelo (ruido a baja frecuencia, '
                      'cables y placa a alta). Admite 200, 1k, 100k, 1M.'))
        self.b_analizar = QtWidgets.QPushButton('Analizar')
        self.b_analizar.setObjectName('principal')
        self.b_analizar.clicked.connect(self.analizar)
        f.addRow(self.b_analizar)
        v.addWidget(g)

        g = QtWidgets.QGroupBox('Gráficas')
        f = QtWidgets.QFormLayout(g)
        self.cb_nyq = QtWidgets.QComboBox()
        for clave, texto in barridos.ESCALAS_NYQUIST.items():
            self.cb_nyq.addItem(texto, clave)
        i = self.cb_nyq.findData(cfg['analisis']['escala_nyquist'])
        self.cb_nyq.setCurrentIndex(max(0, i))
        self.cb_nyq.currentIndexChanged.connect(self._redibujar)
        f.addRow('Escala del Nyquist', self.cb_nyq)
        b_exp = QtWidgets.QPushButton('Exportar figura (PNG/PDF)…')
        b_exp.clicked.connect(lambda: self.res and exportar_figura(self, self.fig, self.res['nombre']))
        f.addRow(b_exp)
        v.addWidget(g)

        g = QtWidgets.QGroupBox('Guardar resultados')
        gl = QtWidgets.QGridLayout(g)
        self.ed_nombre = QtWidgets.QLineEdit()
        self.ed_carpeta = QtWidgets.QLineEdit()
        self.ed_carpeta.setReadOnly(True)
        self.b_gu = QtWidgets.QPushButton('Guardar resultados')
        self.b_gu.clicked.connect(self.guardar)
        self.b_gu.setEnabled(False)
        b_ca = QtWidgets.QPushButton('Abrir carpeta')
        b_ca.clicked.connect(lambda: abrir_en_explorador(self.carpeta()))
        b_sel = QtWidgets.QPushButton('Elegir carpeta…')
        b_sel.clicked.connect(self._elegir_carpeta)
        self.b_def = QtWidgets.QPushButton('Automática')
        self.b_def.setToolTip('Junto a la medida, en una subcarpeta «analisis»')
        self.b_def.clicked.connect(lambda: self._poner_carpeta(''))
        gl.addWidget(QtWidgets.QLabel('Nombre'), 0, 0)
        gl.addWidget(self.ed_nombre, 0, 1)
        gl.addWidget(QtWidgets.QLabel('Carpeta'), 1, 0)
        gl.addWidget(self.ed_carpeta, 1, 1)
        gl.addWidget(b_sel, 2, 0)
        gl.addWidget(self.b_def, 2, 1)
        gl.addWidget(self.b_gu, 3, 0)
        gl.addWidget(b_ca, 3, 1)
        v.addWidget(g)
        v.addStretch(1)

        self.tabs = QtWidgets.QTabWidget()
        self.fig, self.canvas, w = _lienzo(self, (12, 12))
        self.tabs.addTab(w, 'Gráficas')
        self.txt = QtWidgets.QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setStyleSheet('font-family: Consolas; font-size: 10pt;')
        self.tabs.addTab(self.txt, 'Resultados')
        self.tabla = QtWidgets.QTableWidget()
        self.tabla.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tabs.addTab(self.tabla, 'Datos')
        lay.addWidget(self.tabs, 1)
        self.cb_fich.currentTextChanged.connect(self._fichero_cambiado)
        self._mostrar_carpeta()

    # -------------------------------------------------------------- ficheros
    def buscar(self):
        actual = self.cb_fich.currentText()
        try:
            usb = lectores.buscar_csv_en_usb()
        except Exception:
            usb = []
        tfg = config.buscar_carpeta_tfg()
        usb = [p for p in usb if not (tfg and os.path.normcase(p).startswith(os.path.normcase(tfg)))]
        fich = usb + [p for p in medidas_recientes(self.cfg) if p not in usb]
        self.cb_fich.blockSignals(True)
        self.cb_fich.clear()
        self.cb_fich.addItems(fich)
        self.cb_fich.setEditText(actual)
        self.cb_fich.blockSignals(False)
        return fich

    def _examinar(self):
        ini = os.path.dirname(self.cb_fich.currentText()) or config.carpeta_datos(self.cfg)
        r, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Fichero de medidas', ini, FILTRO_TABLAS)
        if r:
            self.cb_fich.setEditText(os.path.normpath(r))

    def _fichero_cambiado(self, ruta):
        self.ed_nombre.setText(os.path.splitext(os.path.basename(ruta.strip()))[0])
        self._mostrar_carpeta()

    # -------------------------------------------------------------- carpeta de resultados
    def carpeta(self):
        """La elegida o, en automático, <carpeta de la medida>\\analisis si la medida está en la carpeta
        de datos; si no (p. ej. un CSV del pendrive del 7600), LCR meter\\<circuito>\\analisis."""
        elegida = self.cfg['analisis']['carpeta']
        if elegida:
            return elegida
        ruta = self.cb_fich.currentText().strip()
        datos = os.path.normcase(os.path.abspath(config.carpeta_datos(self.cfg)))
        if ruta and os.path.normcase(os.path.abspath(ruta)).startswith(datos + os.sep):
            return os.path.join(os.path.dirname(os.path.abspath(ruta)), 'analisis')
        return os.path.join(config.carpeta_instrumento(self.cfg, 'lcr'),
                            barridos.CARPETAS.get(self.cb_circ.currentText(), 'otros'), 'analisis')

    def _mostrar_carpeta(self):
        d = self.carpeta()
        self.ed_carpeta.setText(d)
        self.ed_carpeta.setToolTip(d)
        self.ed_carpeta.setCursorPosition(len(d))
        self.b_def.setEnabled(bool(self.cfg['analisis']['carpeta']))

    def _poner_carpeta(self, carpeta):
        self.cfg['analisis']['carpeta'] = carpeta
        self._guardar_cfg()
        self._mostrar_carpeta()

    def _elegir_carpeta(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, 'Carpeta de resultados', self.carpeta())
        if d:
            self._poner_carpeta(os.path.normpath(d))

    def _guardar_cfg(self):
        try:
            config.guardar(self.cfg)
        except OSError as e:
            log.warning('No se pudo guardar la configuración: %s', e)

    # -------------------------------------------------------------- análisis
    def cargar(self, ruta, circuito, nominales):
        """Desde las pestañas de medida: rellena el formulario con la medida y la analiza."""
        self.cb_fich.setEditText(ruta)
        self.cb_circ.setCurrentText(circuito)
        for k, e in self.ed_nom.items():
            e.setText(f'{nominales[k]:g}' if k in nominales else '')
        self.ed_fmin.clear()
        self.ed_fmax.clear()
        return self.analizar()

    def analizar(self):
        ruta = self.cb_fich.currentText().strip()
        if not ruta:
            QMessageBox.information(self, 'Análisis', 'Elige un fichero.')
            return False
        try:
            nom = {k: _num_opcional(e.text()) for k, e in self.ed_nom.items()}
            nom = {k: x for k, x in nom.items() if x}
            fmin, fmax = _num_opcional(self.ed_fmin.text()), _num_opcional(self.ed_fmax.text())
        except ValueError as e:
            QMessageBox.warning(self, 'Valor no válido', str(e))
            return False
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.res = barridos.analizar(ruta, self.cb_circ.currentText(), fmin, fmax, nom,
                                         self.ch_fase.isChecked())
        except Exception as e:
            QtWidgets.QApplication.restoreOverrideCursor()
            log.info('No se pudo analizar %s: %s', ruta, e)
            QMessageBox.critical(self, 'No se pudo analizar', f'{e}')
            self.txt.setPlainText(traceback.format_exc())
            return False
        try:
            self._redibujar()
            self.txt.setPlainText(barridos.texto_resultados(self.res))
            self._llenar_tabla()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.b_gu.setEnabled(True)
        return True

    def resumen(self):
        """Una línea con el ajuste (para la barra de estado)."""
        if not self.res:
            return ''
        a = self.res['ajuste']
        if not a:
            return 'Analizado (sin ajuste)'
        return ('Ajuste: ' + '   '.join(f'{k} = {formato_si(x, UNIDADES[k])}' for k, x in a['valores'].items())
                + f'   (error {100 * a["info"]["rms_relativo"]:.2f} %)')

    def _llenar_tabla(self):
        cols = self.res['cols']
        claves = list(cols)
        self.tabla.clear()
        self.tabla.setColumnCount(len(claves))
        self.tabla.setRowCount(len(self.res['f']))
        self.tabla.setHorizontalHeaderLabels(claves)
        for j, k in enumerate(claves):
            for i, x in enumerate(cols[k]):
                self.tabla.setItem(i, j, QtWidgets.QTableWidgetItem(f'{x:.6g}'))
        self.tabla.resizeColumnsToContents()

    def _redibujar(self, *_):
        clave = self.cb_nyq.currentData()
        if clave != self.cfg['analisis']['escala_nyquist']:
            self.cfg['analisis']['escala_nyquist'] = clave
            self._guardar_cfg()
        if not self.res:
            return
        self.res['escala_nyquist'] = clave
        barridos.dibujar_todo(self.fig, self.res)
        self.canvas.draw_idle()

    def guardar(self):
        if not self.res:
            return None
        carpeta = self.carpeta()
        nombre = self.ed_nombre.text().strip() or None
        try:
            base = barridos.guardar_resultados(self.res, carpeta, self.fig, nombre)
        except Exception as e:
            QMessageBox.critical(self, 'Error al guardar', str(e))
            return None
        QMessageBox.information(self, 'Guardado', f'Resultados guardados en:\n{os.path.dirname(base)}\n\n'
                                f'{os.path.basename(base)}.csv, .xlsx, .png, _bode.png, _nyquist.png '
                                'y _parametros.txt')
        return base


# ==============================================================================
# COMPARAR VARIAS MEDIDAS
# ==============================================================================

class CompararBarridos(QtWidgets.QWidget):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.cache = {}                          # ruta -> medida leída
        lay = QtWidgets.QHBoxLayout(self)
        scroll, v = _columna_izquierda()
        lay.addWidget(scroll)

        g = QtWidgets.QGroupBox('Medidas')
        gl = QtWidgets.QVBoxLayout(g)
        self.lista = QtWidgets.QListWidget()
        self.lista.setMinimumHeight(240)
        self.lista.itemChanged.connect(lambda _i: self.dibujar())
        gl.addWidget(nota('Marca las que quieras ver. Doble clic para cambiar la etiqueta de la leyenda.'))
        gl.addWidget(self.lista, 1)
        self.lista.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked)
        fila = QtWidgets.QHBoxLayout()
        b_anadir = QtWidgets.QPushButton('Añadir…')
        b_anadir.clicked.connect(self._anadir_dialogo)
        b_quitar = QtWidgets.QPushButton('Quitar')
        b_quitar.clicked.connect(self._quitar)
        b_vaciar = QtWidgets.QPushButton('Vaciar')
        b_vaciar.clicked.connect(self._vaciar)
        for b in (b_anadir, b_quitar, b_vaciar):
            fila.addWidget(b)
        gl.addLayout(fila)
        v.addWidget(g)

        g = QtWidgets.QGroupBox('Gráficas')
        f = QtWidgets.QFormLayout(g)
        self.cb_mag = QtWidgets.QComboBox()
        self.cb_mag.addItems(list(comparar.MAGNITUDES))
        self.cb_mag.setCurrentText(cfg['analisis']['magnitud'])
        self.cb_mag.currentTextChanged.connect(self._cambio_magnitud)
        self.ed_titulo = QtWidgets.QLineEdit()
        self.ed_titulo.setPlaceholderText('título (opcional)')
        self.ed_titulo.editingFinished.connect(self.dibujar)
        b_exp = QtWidgets.QPushButton('Exportar figura (PNG/PDF)…')
        b_exp.clicked.connect(lambda: exportar_figura(self, self.fig, 'comparacion'))
        f.addRow('Cuarta gráfica', self.cb_mag)
        f.addRow('Título', self.ed_titulo)
        f.addRow(b_exp)
        v.addWidget(g)
        v.addStretch(1)

        self.fig, self.canvas, w = _lienzo(self, (11, 9))
        lay.addWidget(w, 1)
        self.dibujar()

    def anadir(self, rutas):
        """Añade ficheros a la lista. Devuelve los mensajes de error de los que no se pudieron leer."""
        errores = []
        presentes = {self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())}
        self.lista.blockSignals(True)
        for ruta in rutas:
            ruta = os.path.normpath(ruta)
            if ruta in presentes:
                continue
            try:
                self.cache[ruta] = comparar.cargar(ruta)
            except Exception as e:
                errores.append(f'{os.path.basename(ruta)}: {e}')
                continue
            it = QtWidgets.QListWidgetItem(self.cache[ruta]['nombre'])
            it.setData(Qt.UserRole, ruta)
            it.setToolTip(ruta)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
            it.setCheckState(Qt.Checked)
            self.lista.addItem(it)
            presentes.add(ruta)
        self.lista.blockSignals(False)
        self.dibujar()
        return errores

    def _anadir_dialogo(self):
        rutas, _ = QtWidgets.QFileDialog.getOpenFileNames(self, 'Medidas para comparar',
                                                          config.carpeta_datos(self.cfg), FILTRO_TABLAS)
        errores = self.anadir(rutas)
        if errores:
            QMessageBox.warning(self, 'Comparar', 'No se han podido leer:\n\n' + '\n'.join(errores))

    def _quitar(self):
        for it in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(it))
        self.dibujar()

    def _vaciar(self):
        self.lista.clear()
        self.dibujar()

    def _cambio_magnitud(self, m):
        self.cfg['analisis']['magnitud'] = m
        try:
            config.guardar(self.cfg)
        except OSError:
            pass
        self.dibujar()

    def marcadas(self):
        out = []
        for i in range(self.lista.count()):
            it = self.lista.item(i)
            if it.checkState() == Qt.Checked:
                m = dict(self.cache[it.data(Qt.UserRole)])
                m['etiqueta'] = it.text()
                out.append(m)
        return out

    def dibujar(self):
        comparar.dibujar(self.fig, self.marcadas(), self.cb_mag.currentText(), self.ed_titulo.text().strip())
        self.canvas.draw_idle()


# ==============================================================================
# ELECTRODOS INTERDIGITADOS
# ==============================================================================

class Electrodos(QtWidgets.QWidget):
    """Factor geométrico de unos electrodos interdigitados y permitividad a partir de C."""

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QHBoxLayout(self)
        scroll, v = _columna_izquierda(460)
        lay.addWidget(scroll)
        g = QtWidgets.QGroupBox('Geometría')
        f = QtWidgets.QFormLayout(g)
        self.cb_modelo = QtWidgets.QComboBox()
        self.cb_modelo.addItems(list(modelos.MODELOS_IDE))
        self.ed = {}
        for k, et, defecto in (('N', 'Número de dedos (total)', '50'), ('L', 'Longitud de los dedos (µm)', '1000'),
                               ('w', 'Anchura de los dedos (µm)', '10'), ('s', 'Separación (µm)', '10')):
            self.ed[k] = QtWidgets.QLineEdit(defecto)
            f.addRow(et, self.ed[k])
        f.addRow('Modelo', self.cb_modelo)
        v.addWidget(g)
        g = QtWidgets.QGroupBox('Permitividad de la muestra (opcional)')
        f = QtWidgets.QFormLayout(g)
        for k, et, ph in (('C', 'C medida (F)', '2,5p'), ('C_aire', 'C en aire (F)', 'método diferencial'),
                          ('eps_sus', 'εr del sustrato', '3,8 (vidrio)'), ('C_par', 'C parásita (F)', '0')):
            self.ed[k] = QtWidgets.QLineEdit()
            self.ed[k].setPlaceholderText(ph)
            f.addRow(et, self.ed[k])
        f.addRow(nota('Con «C en aire» se usa el método diferencial (no hacen falta ni el sustrato ni la '
                      'parásita). Sin ella: C = C_par + ε0 (ε_muestra + ε_sustrato) G.'))
        v.addWidget(g)
        b = QtWidgets.QPushButton('Calcular')
        b.setObjectName('principal')
        b.clicked.connect(self.calcular)
        v.addWidget(b)
        v.addWidget(nota('Fórmulas de modelos.py del hub, para medios semiinfinitos y electrodos de espesor '
                         'nulo. Están tomadas de fuentes que citan los artículos: hay que cotejarlas con los '
                         'originales antes de usarlas en la memoria.'))
        v.addStretch(1)
        self.txt = QtWidgets.QPlainTextEdit()
        self.txt.setReadOnly(True)
        self.txt.setStyleSheet('font-family: Consolas; font-size: 10pt;')
        lay.addWidget(self.txt, 1)

    def calcular(self):
        try:
            N = int(leer_numero(self.ed['N'].text()))
            L, w, s = (leer_numero(self.ed[k].text()) * 1e-6 for k in ('L', 'w', 's'))
            C = _num_opcional(self.ed['C'].text())
            C_aire = _num_opcional(self.ed['C_aire'].text())
            eps_sus = _num_opcional(self.ed['eps_sus'].text())
            C_par = _num_opcional(self.ed['C_par'].text()) or 0.0
            if N < 2 or min(L, w, s) <= 0:
                raise ValueError('Hacen falta al menos 2 dedos y dimensiones positivas.')
        except ValueError as e:
            QMessageBox.warning(self, 'Valor no válido', str(e))
            return None
        nombre = self.cb_modelo.currentText()
        G, kappa = modelos.MODELOS_IDE[nombre](N, L, w, s)
        lineas = [f'Modelo: {nombre}',
                  f'N = {N}, L = {L * 1e6:g} µm, w = {w * 1e6:g} µm, s = {s * 1e6:g} µm', '',
                  f'Factor geométrico G = {G:.6g} m   (un semiespacio)',
                  f'Constante de celda κ = 1/G = {kappa:.6g} m⁻¹',
                  f'Capacidad en vacío ε0·G = {formato_si(modelos.EPS0 * G, "F")}']
        if C is not None:
            eps, _ = modelos.permitividad_desde_capacidad(C, G, eps_sus, C_par, C_aire)
            metodo = 'diferencial (C − C_aire)' if C_aire is not None else 'absoluto'
            lineas += ['', f'C medida = {formato_si(C, "F")}   método {metodo}',
                       f'εr de la muestra = {eps:.5g}']
        lineas += ['', 'Referencia:', modelos.CITAS_IDE[nombre]]
        self.txt.setPlainText('\n'.join(lineas))
        return G


# ==============================================================================
# PESTAÑA
# ==============================================================================

class PestanaAnalisis(QtWidgets.QWidget):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.sub = QtWidgets.QTabWidget()
        self.barrido = AnalisisBarrido(cfg)
        self.comparar = CompararBarridos(cfg)
        self.electrodos = Electrodos()
        self.sub.addTab(self.barrido, 'Un barrido')
        self.sub.addTab(self.comparar, 'Comparar medidas')
        self.sub.addTab(self.electrodos, 'Electrodos interdigitados')
        lay.addWidget(self.sub)
        QtCore.QTimer.singleShot(0, self.barrido.buscar)

    def analizar_medida(self, ruta, circuito, nominales):
        """La llaman las pestañas de medida con «Analizar esta medida»."""
        self.sub.setCurrentWidget(self.barrido)
        self.comparar.anadir([ruta])
        return self.barrido.cargar(ruta, circuito, nominales)

    def actualizar_config(self):
        self.barrido._mostrar_carpeta()

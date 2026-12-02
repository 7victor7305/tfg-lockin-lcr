# -*- coding: utf-8 -*-
"""Aspecto de la aplicación: tema claro fijo (el del hub del TFG) y colores de estado."""
from PySide6 import QtCore, QtGui

# estado -> (color del indicador, texto)
ESTADOS = {
    'desconectado':  ('#9aa3ad', 'Desconectado'),
    'conectando':    ('#e0a100', 'Conectando…'),
    'desconectando': ('#e0a100', 'Desconectando…'),
    'conectado':     ('#2e9e44', 'Conectado'),
    'simulado':      ('#1f6feb', 'Simulado'),
    'midiendo':      ('#8a3ffc', 'Midiendo'),
    'error':         ('#d1242f', 'Error'),
}

HOJA = """
QWidget { font-family: 'Segoe UI'; font-size: 10pt; }
QTabBar::tab { padding: 7px 16px; }
QGroupBox { font-weight: bold; border: 1px solid #c8ced6; border-radius: 6px;
            margin-top: 22px; padding: 10px 8px 8px 8px; background: #fbfcfd; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 4px; top: 2px;
                   padding: 0 3px; color: #1f4e79; }
QGroupBox QLabel, QGroupBox QCheckBox { font-weight: normal; }
QPushButton { padding: 6px 12px; border-radius: 5px; border: 1px solid #b6bec8; background: #f2f4f7; }
QPushButton:hover { background: #e6ebf1; }
QPushButton:disabled { color: #9aa3ad; background: #f4f5f7; }
QPushButton#principal { background: #1f6feb; color: white; border: 1px solid #1a5fcc; font-weight: bold; }
QPushButton#principal:hover { background: #1a5fcc; }
QPushButton#principal:disabled { background: #9db8e6; }
QPushButton#peligro { background: #fdecea; border: 1px solid #e5a29b; color: #a12b1f; }
QPushButton#peligro:disabled { background: #f4f5f7; border: 1px solid #d5dae0; color: #9aa3ad; }
QLineEdit, QComboBox { padding: 3px 6px; border: 1px solid #c8ced6; border-radius: 4px; background: white; }
QLineEdit:disabled, QComboBox:disabled { background: #f1f3f5; color: #8a93a0; }
QListWidget, QPlainTextEdit { border: 1px solid #c8ced6; border-radius: 4px; background: white; }
QLabel#nota { color: #5b6470; }
QLabel#titulo { font-size: 13pt; font-weight: bold; color: #1f4e79; }
QLabel#idn { font-family: Consolas; color: #1c2430; }
QLabel#estado { font-size: 12pt; font-weight: bold; }
QLabel#lectura { font-family: Consolas; font-size: 18pt; font-weight: bold; color: #1f4e79; }
QFrame#aviso { background: #fff6dd; border: 1px solid #e8c76a; border-radius: 6px; }
QFrame#aviso QLabel { color: #6b4e00; }
QFrame#tarjeta { border: 1px solid #c8ced6; border-radius: 8px; background: #fbfcfd; }
"""


def aplicar_tema(app):
    """Colores claros fijos: con Windows en modo oscuro el texto saldría blanco sobre blanco."""
    app.setStyle('Fusion')
    try:
        app.styleHints().setColorScheme(QtCore.Qt.ColorScheme.Light)
    except AttributeError:                                 # Qt anterior a 6.8
        pass
    P = QtGui.QPalette
    p = P()
    for rol, color in ((P.Window, '#f3f5f8'), (P.WindowText, '#1c2430'), (P.Base, '#ffffff'),
                       (P.AlternateBase, '#f2f4f7'), (P.Text, '#1c2430'), (P.Button, '#f2f4f7'),
                       (P.ButtonText, '#1c2430'), (P.ToolTipBase, '#ffffff'), (P.ToolTipText, '#1c2430'),
                       (P.PlaceholderText, '#8a93a0'), (P.Highlight, '#1f6feb'),
                       (P.HighlightedText, '#ffffff'), (P.Link, '#1f6feb')):
        p.setColor(rol, QtGui.QColor(color))
    for rol in (P.WindowText, P.Text, P.ButtonText):
        p.setColor(P.Disabled, rol, QtGui.QColor('#9aa3ad'))
    app.setPalette(p)
    app.setStyleSheet(HOJA)

# -*- coding: utf-8 -*-
"""
Autoprueba del programa instalado:   TFG_Lockin_LCR.exe --autoprueba [informe.txt]

Abre la ventana y comprueba lo que suele romperse al empaquetar con PyInstaller (módulos que se
cargan de forma dinámica, DLL, backends de pyvisa, gráficas, Excel, PDF). Escribe un informe
(por defecto en el Escritorio) y cierra el programa con código 0 si todo va bien y 1 si no.
No necesita instrumentos ni toca la configuración del usuario.
"""
import os
import sys
import tempfile
import time
import traceback


def _comprobaciones(carpeta):
    """Lista de (nombre, función). Cada función devuelve un texto corto o lanza una excepción."""

    def drivers():
        from .instrumentos import visa
        estado = visa.estado_backends()
        return '; '.join(f'{k}: {"sí" if ok else "no"} ({d})' for k, (ok, d) in estado.items())

    def pyvisa_py():
        import pyvisa
        rm = pyvisa.ResourceManager('@py')
        try:
            return f'backend pyvisa-py cargado; recursos: {list(rm.list_resources()) or "ninguno"}'
        finally:
            rm.close()

    def puertos_serie():
        from .instrumentos import visa
        return f'{len(visa.puertos_serie())} puertos COM'

    def scipy_ajuste():
        import numpy as np
        from .analisis import impedancia
        f = np.logspace(2, 5, 20)
        Z = impedancia.Z_modelo('RC serie', f, {'R': 1e3, 'C': 1e-7})
        v, _, _ = impedancia.ajustar('RC serie', f, Z)
        assert abs(v['R'] / 1e3 - 1) < 1e-3 and abs(v['C'] / 1e-7 - 1) < 1e-3, v
        return f'ajuste RC serie: R = {v["R"]:.6g} Ω, C = {v["C"]:.6g} F'

    def electrodos():
        from .analisis import modelos
        assert modelos.comprobar_coherencia()
        return 'funciones elípticas de scipy'

    def barrido_lcr_simulado():
        from .instrumentos.lcr7600 import LCR7600Simulado, ModeloDUT
        from .medidas import lcr
        from .medidas.fichero import FicheroMedida
        fm = FicheroMedida(os.path.join(carpeta, 'RC-serie_R1k_C100n'), {'Circuito': 'RC serie'})
        inst = LCR7600Simulado(ModeloDUT('RC serie', 1e3, 100e-9))
        lcr.barrido(inst, dict(primario='Z', secundario='P', tipo_ac='V', nivel=1.0, frecuencia=1e3,
                               precision='Rapida', rango='AUTO', promedios=1, retardo_ms=0), 'f',
                    lcr.lista_barrido(100, 1e5, 6), lambda: False, lambda: None,
                    lambda i, m: fm.anadir(lcr.fila_de_medida(m)), log=lambda t: None)
        fm.cerrar({'Estado': 'completo'})
        return f'{fm.filas} puntos en {fm.ruta_csv}'

    def barrido_lockin_simulado():
        from .instrumentos.sr830 import SR830Simulado
        from .medidas import lockin
        cfg = lockin.Configuracion(f_inicio=10, f_fin=10e3, puntos=4, Rs=1e3)
        filas = []
        lockin.barrido(SR830Simulado(Rs=1e3), cfg, lambda: False, lambda: None, filas.append, log=lambda t: None)
        return f'{len(filas)} puntos'

    def analisis_y_figuras():
        from matplotlib.figure import Figure
        from .analisis import barridos
        res = barridos.analizar(os.path.join(carpeta, 'RC-serie_R1k_C100n.csv'), 'RC serie')
        base = barridos.guardar_resultados(res, carpeta)
        fig = Figure(figsize=(12, 12), layout='constrained')
        barridos.dibujar_todo(fig, res)
        fig.savefig(os.path.join(carpeta, 'figura.pdf'))
        for ext in ('.xlsx', '.png', '_bode.png', '_nyquist.png'):
            assert os.path.exists(base + ext), ext
        return 'análisis, Excel, PNG y PDF'

    return [('Drivers', drivers), ('pyvisa-py', pyvisa_py), ('Puertos serie', puertos_serie),
            ('Ajuste (scipy)', scipy_ajuste), ('Electrodos (scipy.special)', electrodos),
            ('Barrido LCR simulado + CSV', barrido_lcr_simulado),
            ('Barrido Lock-in simulado', barrido_lockin_simulado), ('Análisis y figuras', analisis_y_figuras)]


def ejecutar(ventana, ruta_informe):
    """Hace las comprobaciones (con la ventana ya abierta) y devuelve el código de salida."""
    from . import NOMBRE_APP, __version__
    lineas = [f'{NOMBRE_APP} v{__version__} · autoprueba · {time.strftime("%Y-%m-%d %H:%M:%S")}',
              f'Ejecutable: {sys.executable}', f'Empaquetado: {"sí" if getattr(sys, "frozen", False) else "no"}',
              f'Ventana: {ventana.windowTitle()} · pestañas: '
              + ', '.join(ventana.pestanas.tabText(i) for i in range(ventana.pestanas.count())), '']
    fallos = 0
    with tempfile.TemporaryDirectory() as carpeta:
        for nombre, fn in _comprobaciones(carpeta):
            try:
                lineas.append(f'[OK]    {nombre}: {fn()}')
            except Exception as e:
                fallos += 1
                lineas.append(f'[FALLO] {nombre}: {type(e).__name__}: {e}')
                lineas.append('        ' + traceback.format_exc().replace('\n', '\n        '))
    lineas += ['', 'RESULTADO: ' + ('todo correcto' if not fallos else f'{fallos} comprobaciones fallidas')]
    texto = '\n'.join(lineas)
    try:
        with open(ruta_informe, 'w', encoding='utf-8') as fh:
            fh.write(texto + '\n')
    except OSError:
        pass
    if sys.__stdout__ is not None:
        try:
            sys.__stdout__.write(texto + '\n')
        except Exception:
            pass
    return 1 if fallos else 0


def ruta_por_defecto():
    escritorio = os.path.join(os.path.expanduser('~'), 'Desktop')
    return os.path.join(escritorio if os.path.isdir(escritorio) else tempfile.gettempdir(),
                        'TFG_autoprueba.txt')

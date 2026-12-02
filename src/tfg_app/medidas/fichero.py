# -*- coding: utf-8 -*-
"""
Guardado de una medida, PUNTO A PUNTO: si la comunicación falla o se va la luz a mitad de un
barrido, en el disco quedan todos los puntos medidos hasta ese momento.

Ficheros (misma ruta base):
    .csv               metadatos '# clave: valor', cabecera con los nombres de las columnas y una
                       fila por punto. Separador ';', punto decimal, '%.8e', UTF-8 con BOM.
                       Mismas columnas que los CSV de los scripts originales.
    _parametros.txt    los mismos metadatos en el formato de los scripts originales (así lo leen
                       analizar_csv_7600.py y los demás programas antiguos). Se escribe al empezar
                       y se reescribe al terminar con el estado final y el ajuste.
    .xlsx / .png       al terminar (Excel con openpyxl, si está instalado; figura si se pasa).
"""
import math
import os
from datetime import datetime


def _texto_meta(valor):
    """Un valor en una sola línea y sin ';' (para que ningún lector lo confunda con datos)."""
    if isinstance(valor, float):
        valor = f'{valor:.10g}'
    return ' '.join(str(valor).replace(';', ',').split())


class FicheroMedida:
    def __init__(self, base, metadatos):
        """base: ruta sin extensión. metadatos: dict ordenado {clave: valor}."""
        self.base = base
        self.metadatos = dict(metadatos)
        self.columnas = None
        self.filas = 0
        self.inicio = datetime.now()
        carpeta = os.path.dirname(base)
        if carpeta:
            os.makedirs(carpeta, exist_ok=True)
        self._fh = open(base + '.csv', 'w', encoding='utf-8-sig', newline='')
        self._fh.write(f'# Fecha: {self.inicio:%Y-%m-%d %H:%M:%S}\n')
        for k, v in self.metadatos.items():
            self._fh.write(f'# {k}: {_texto_meta(v)}\n')
        self._guardar_disco()
        self.escribir_parametros({'Estado': 'en curso'})

    @property
    def ruta_csv(self):
        return self.base + '.csv'

    def _guardar_disco(self):
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def anadir(self, fila):
        """fila: dict {columna: número}. La primera fija las columnas."""
        if self.columnas is None:
            self.columnas = list(fila)
            self._fh.write(';'.join(self.columnas) + '\n')
        valores = []
        for k in self.columnas:
            v = fila.get(k, math.nan)
            if isinstance(v, int) and not isinstance(v, bool):
                valores.append(str(v))           # como los scripts: los enteros tal cual
                continue
            try:
                valores.append('%.8e' % float(v))
            except (TypeError, ValueError):
                valores.append('nan')
        self._fh.write(';'.join(valores) + '\n')
        self.filas += 1
        self._guardar_disco()

    def escribir_parametros(self, extra=None, ajuste_txt=None):
        """_parametros.txt con el formato de los scripts originales. Las claves de 'extra' que ya
        están en los metadatos los sustituyen en su sitio; las nuevas van al final."""
        todos = dict(self.metadatos)
        todos.update(extra or {})
        with open(self.base + '_parametros.txt', 'w', encoding='utf-8') as fh:
            fh.write(f'Fecha: {self.inicio:%Y-%m-%d %H:%M:%S}\n')
            for k, v in todos.items():
                fh.write(f'{k}: {_texto_meta(v)}\n')
            if ajuste_txt:
                fh.write('\n' + ajuste_txt + '\n')

    def cerrar(self, extra=None, ajuste_txt=None, tabla=None, fig=None):
        """Cierra el CSV y escribe los ficheros finales. Devuelve la lista de avisos (vacía si
        todo fue bien): un fallo del Excel o de la figura no debe estropear la medida."""
        avisos = []
        if not self._fh.closed:
            try:
                self._guardar_disco()
            finally:
                self._fh.close()
        extra = dict(extra or {})
        extra.setdefault('Puntos', self.filas)
        self.escribir_parametros(extra, ajuste_txt)
        if tabla:
            try:
                guardar_excel(self.base + '.xlsx', tabla, dict(self.metadatos, **extra), ajuste_txt)
            except ImportError:
                pass
            except Exception as e:
                avisos.append(f'No se pudo guardar el Excel: {e}')
        if fig is not None:
            try:
                fig.savefig(self.base + '.png', dpi=150, bbox_inches='tight')
            except Exception as e:
                avisos.append(f'No se pudo guardar la figura: {e}')
        return avisos


def guardar_excel(ruta, tabla, parametros=None, ajuste_txt=None):
    """Hojas 'datos' y 'parametros', como analisis.guardar de los scripts (allí con pandas)."""
    from openpyxl import Workbook
    wb = Workbook()
    hoja = wb.active
    hoja.title = 'datos'
    claves = list(tabla)
    hoja.append(claves)
    n = len(tabla[claves[0]]) if claves else 0
    for i in range(n):
        fila = []
        for k in claves:
            v = float(tabla[k][i])
            fila.append(v if math.isfinite(v) else None)
        hoja.append(fila)
    if parametros:
        hp = wb.create_sheet('parametros')
        hp.append(['parametro', 'valor'])
        for k, v in parametros.items():
            hp.append([k, v if isinstance(v, (int, float)) else _texto_meta(v)])
        if ajuste_txt:
            hp.append(['', ''])
            for linea in ajuste_txt.splitlines():
                hp.append([linea, ''])
    wb.save(ruta)


def guardar_tabla(base, tabla, metadatos):
    """Copia completa de una tabla de una vez (botón «Guardar copia como…»)."""
    fm = FicheroMedida(base, metadatos)
    claves = list(tabla)
    n = len(tabla[claves[0]]) if claves else 0
    for i in range(n):
        fm.anadir({k: tabla[k][i] for k in claves})
    return fm.cerrar({'Estado': 'copia'}, tabla=tabla)

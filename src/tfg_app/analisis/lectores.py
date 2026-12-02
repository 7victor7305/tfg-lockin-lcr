# -*- coding: utf-8 -*-
"""
Copiado de LCR meter\\usb7600.py sin cambios en la lectura. Diferencias: los imports del driver de
la app, y los .xlsx se leen con openpyxl (la app no lleva pandas).

LECTURA de los ficheros .csv que guarda el IET 7600 Plus en el pendrive (MENU > I/O > Results to USB).

Formato real del 7600 Plus:
    1000.000000		;frequency            cabecera: <valor> ;<nombre>
    ...
    ENDHEADER
    Frequency,1.0645,k,Hz,|Z|,2.09478e+03,OHMS,THETA,-49.46367,DEGREES,,,,     una linea por punto

Tambien acepta lineas sin frecuencia ('Cs, 9.69e-09, F, DF, 0.0053, Bin, 1'), como en el manual:
en ese caso, si es un barrido, la frecuencia se reconstruye con 'sweep begin', 'sweep end' y el
numero de puntos (reparto logaritmico).
"""
import math
import os
import re

import numpy as np

from ..instrumentos.lcr7600 import PARAMETROS, Z_desde_parametros, _ALIAS, _PREFIJOS, lista_barrido

_CABECERA = re.compile(r'^\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*;\s*(.+?)\s*$')
_NUM = re.compile(r'^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$')
_UNIDADES = {'ohms': 'Ω', 'ohm': 'Ω', 'Ω': 'Ω', 'degrees': '°', 'deg': '°', '°': '°', 'rad': 'rad',
             'f': 'F', 'h': 'H', 's': 'S', 'hz': 'Hz', 'v': 'V', 'a': 'A', '': ''}

# codigos numericos de la cabecera ('primary parameter', 'secondary parameter'), orden del menu Setup
SWEEP_VARIABLE = {0: 'f', 1: 'nivel', 2: 'nivel'}           # Freq, Voltage, Current


def _num(t):
    t = t.strip()
    return float(t) if _NUM.match(t) else None


def _codigo(etiqueta, unidad):
    e = etiqueta.strip().lower()
    if e in _ALIAS:
        return _ALIAS[e]
    if e.upper() in PARAMETROS:
        return e.upper()
    if unidad in ('°', 'rad'):
        return 'P'
    return etiqueta.strip()


def _grupos(tokens):
    """['Frequency','1.06','k','Hz','|Z|','2.09e3','OHMS',...] -> [(etiqueta, valor_SI, unidad), ...]."""
    out, i, n = [], 0, len(tokens)
    while i < n:
        etq = tokens[i].strip()
        if not etq or _num(etq) is not None:
            i += 1
            continue
        if i + 1 >= n or _num(tokens[i + 1]) is None:
            i += 1
            continue
        valor = _num(tokens[i + 1])
        j = i + 2
        factor = 1.0
        # prefijo opcional en su propio campo ('k', 'M', ' ')
        if j + 1 < n:
            p, siguiente = tokens[j].strip(), tokens[j + 1].strip()
            if (p == '' or p in _PREFIJOS) and siguiente and _num(siguiente) is None:
                factor = _PREFIJOS.get(p, 1.0)
                j += 1
        unidad = ''
        if j < n and _num(tokens[j]) is None:
            u = tokens[j].strip()
            if len(u) > 1 and u[0] in _PREFIJOS and u[1:].lower() in _UNIDADES:   # 'nF', 'kOHMS'
                factor *= _PREFIJOS[u[0]]
                u = u[1:]
            unidad = _UNIDADES.get(u.lower(), u)
            j += 1
        if unidad == 'rad':
            valor, unidad = math.degrees(valor), '°'
        out.append((etq, valor * factor, unidad))
        i = j
    return out


def leer_csv_7600(ruta):
    """Lee un .csv del 7600 Plus. Devuelve un dict con:
        cabecera  {nombre: valor}
        f         frecuencias (Hz) (np.array)
        p, s      valores del parametro primario y secundario (np.array, unidades SI, θ en grados)
        p_codigo, s_codigo, p_unidad, s_unidad
        frecuencia_reconstruida  True si la frecuencia no venia en las filas
    Si el fichero tiene varios bloques (se cambio la configuracion) se devuelve el ultimo con datos.
    Si el fichero no tiene el formato del 7600 se lee con leer_csv_generico: cualquier tabla
    (.csv, .txt, .xlsx) con frecuencia y columnas que definan Z, incluidos los del Lock-in SR830 y
    los que guardan estos mismos programas."""
    if not _es_formato_7600(ruta):
        tabla = leer_csv_generico(ruta)
        if tabla is not None:
            return tabla
    with open(ruta, 'r', encoding='latin-1', errors='replace') as fh:
        lineas = fh.read().splitlines()
    bloques, cab, filas = [], {}, []
    for linea in lineas:
        if not linea.strip():
            continue
        m = _CABECERA.match(linea)
        if m:
            if filas:                                   # empieza un bloque nuevo
                bloques.append((cab, filas))
                cab, filas = {}, []
            cab[m.group(2).strip().lower()] = float(m.group(1))
            continue
        if linea.strip().upper().startswith(('ENDHEADER', 'COPYRIGHT')):
            continue
        g = _grupos([t for t in linea.split(',')])
        if g:
            filas.append(g)
    if filas:
        bloques.append((cab, filas))
    if not bloques:
        raise ValueError(f'No hay medidas en {ruta}')
    cab, filas = bloques[-1]

    f, p, s = [], [], []
    pc = sc = None
    pu = su = ''
    for g in filas:
        fi = next((v for e, v, u in g if e.lower().startswith('freq')), None)
        medidas = [(e, v, u) for e, v, u in g if not e.lower().startswith(('freq', 'bin', 'volt', 'curr'))]
        if not medidas:
            continue
        e1, v1, u1 = medidas[0]
        pc, pu = _codigo(e1, u1), u1
        p.append(v1)
        if len(medidas) > 1:
            e2, v2, u2 = medidas[1]
            sc, su = _codigo(e2, u2), u2
            s.append(v2)
        else:
            s.append(float('nan'))
        f.append(fi if fi is not None else float('nan'))
    f = np.array(f, dtype=float)
    reconstruida = False
    if np.isnan(f).all():
        n = len(p)
        if cab.get('sweep', 0) >= 1 and SWEEP_VARIABLE.get(int(cab.get('sweep parameter', 0))) == 'f' and n > 1:
            f = lista_barrido(cab['sweep begin'], cab['sweep end'], n, log=True)
        else:
            f = np.full(n, cab.get('frequency', float('nan')))
        reconstruida = True
    return dict(cabecera=cab, f=f, p=np.array(p), s=np.array(s), p_codigo=pc, s_codigo=sc or 'N',
                p_unidad=pu, s_unidad=su, frecuencia_reconstruida=reconstruida, bloques=len(bloques),
                nombre=os.path.splitext(os.path.basename(ruta))[0], formato='7600', avisos=[],
                origen=f'{pc} y {sc}')


# ==============================================================================
# LECTOR GENERICO: cualquier .csv / .txt / .xlsx con las columnas necesarias
# ==============================================================================
# Se buscan las columnas por su nombre y su unidad (la que va entre parentesis):
#   - frecuencia:  f, freq, frequency, frecuencia  (Hz, kHz, MHz)
#   - impedancia:  Re Z / Im Z, Z' / Z'', |Z| / fase Z (o θ), o cualquier pareja del
#                  7600 (Rs-Xs, Rs-Cs, Cp-Rp, Cs-D, Ls-Q, Gp-Bp, ...)
#   - Lock-in:     si solo hay tensiones (X, Y en V, o R en V y theta), Z se calcula
#                  con el montaje de lockin_comun.py: Z = Zs/H - Zs - Rsrc,
#                  H = (X + jY)/Vref, Zs = Rs || Cp, leyendo Rs, Rsrc, Vref, Cp y la
#                  correccion de fase del _parametros.txt que acompana al fichero.
# Separador ';', ',', tabulador o espacios; coma o punto decimal; cabecera en
# cualquier linea (se saltan los comentarios y lineas previas).

import unicodedata

_BASE_UNIDAD = {'ω': 'ohm', 'ohm': 'ohm', 'ohms': 'ohm', 'ohmios': 'ohm', 'ohmio': 'ohm',
                '°': 'deg', 'º': 'deg', 'deg': 'deg', 'degrees': 'deg', 'grados': 'deg', 'rad': 'rad',
                'hz': 'hz', 'f': 'F', 'h': 'H', 's': 'S', 'v': 'V', 'vrms': 'V', 'v rms': 'V', 'a': 'A',
                'db': 'dB', '': ''}
_DIM_CODIGO = {'Z': 'ohm', 'RS': 'ohm', 'XS': 'ohm', 'RP': 'ohm', 'ESR': 'ohm', 'CS': 'F', 'CP': 'F',
               'LS': 'H', 'LP': 'H', 'Y': 'S', 'GP': 'S', 'BP': 'S', 'DF': '', 'Q': ''}


def _unidad(u):
    """'kΩ' -> ('ohm', 1e3); 'nF' -> ('F', 1e-9); 'deg' -> ('deg', 1). Desconocida -> (None, 1)."""
    t = u.strip().replace('Ω', 'Ω')
    low = t.lower()
    if low in _BASE_UNIDAD:
        return _BASE_UNIDAD[low], 1.0
    if len(t) > 1 and t[0] in _PREFIJOS and t[1:].lower() in _BASE_UNIDAD and t[1:].lower() != '':
        return _BASE_UNIDAD[t[1:].lower()], _PREFIJOS[t[0]]
    return None, 1.0


def _clave(nombre):
    """Nombre de columna normalizado: minusculas, sin tildes, sin espacios, '_' ni parentesis."""
    n = unicodedata.normalize('NFKD', nombre)
    n = ''.join(c for c in n if not unicodedata.combining(c)).lower()
    return re.sub(r'[\s_()\[\]]', '', n)


def _partes(cab):
    """'|Z| (kohm)' -> ('|z|', 'ohm', 1e3)."""
    cab = cab.strip().strip('"').strip()
    m = re.match(r'^(.*?)\s*[\(\[]\s*([^()\[\]]*)\s*[\)\]]\s*$', cab)
    nombre, u = (m.group(1), m.group(2)) if m else (cab, '')
    dim, fac = _unidad(u)
    return _clave(nombre), dim, fac


_FREQ = {'f', 'freq', 'frequency', 'frecuencia', 'fhz', 'frec'}
_RE_Z = {"z'", 'rez', 'realz', 'zreal', 'zre', 'zr', "z'(re)", 'resistenciaz'}
_IM_Z = {"z''", 'imz', 'imagz', 'zimag', 'zim', 'zi'}
_MOD_Z = {'|z|', 'z', 'modz', 'moduloz', 'magz', 'zmag', 'absz', 'zabs', 'impedancia', 'modulo'}
_FASE_Z = {'fasez', 'phasez', 'zphase', 'zfase', 'thetaz', 'θz', 'argz', 'anglez', 'zangle', 'φz', 'phiz'}
_FASE = {'θ', 'theta', 'fase', 'phase', 'angle', 'angulo', 'phi', 'φ', 'arg', 'p'}
_SOBRECARGA = {'sobrecarga', 'overload', 'ovld', 'overloadovld'}
_R_OHM = {'r', 'resistencia', 'resistance'}
_X_OHM = {'x', 'reactancia', 'reactance'}


def _clasificar(cabeceras):
    """Para cada columna: (papel, factor, signo). Papel: 'f', 'reZ', 'imZ', 'modZ', 'faseZ', 'fase',
    'vx', 'vy', 'vr', 'nivel', 'sobrecarga', un codigo del 7600 ('RS', 'CP', ...) o None."""
    out = []
    for cab in cabeceras:
        k, dim, fac = _partes(cab)
        signo = 1.0
        if k.startswith('-') and len(k) > 1:
            k, signo = k[1:], -1.0
        papel = None
        ohm_ok = dim in ('ohm', '', None)
        if k in _FREQ or (k.startswith(('freq', 'frecuencia')) and dim in ('hz', '', None)):
            papel = 'f'
        elif k in _RE_Z and ohm_ok:
            papel = 'reZ'
        elif k in _IM_Z and ohm_ok:
            papel = 'imZ'
        elif k in _MOD_Z and ohm_ok:
            papel = 'modZ'
        elif k in _FASE_Z and dim in ('deg', 'rad', '', None):
            papel = 'faseZ'
        elif k in _FASE and dim in ('deg', 'rad', '', None):
            papel = 'fase'
        elif dim == 'V' and k in ('x', 'vx', 'xv'):
            papel = 'vx'
        elif dim == 'V' and k in ('y', 'vy', 'yv'):
            papel = 'vy'
        elif dim == 'V' and k in ('r', 'vr', 'rv'):
            papel = 'vr'
        elif k in ('nivelac', 'nivel', 'acsignal', 'level'):
            papel = 'nivel'
        elif k in _SOBRECARGA:
            papel = 'sobrecarga'
        elif k in _R_OHM and dim == 'ohm':
            papel = 'RS'
        elif k in _X_OHM and dim == 'ohm':
            papel = 'XS'
        else:
            cod = _ALIAS.get(k) or (k.upper() if k.upper() in PARAMETROS else None)
            if cod and cod not in ('Z', 'P') and dim in (_DIM_CODIGO.get(cod), '', None):
                papel = cod
        if dim == 'rad':
            fac = math.degrees(1.0)          # las fases se pasan a grados
        out.append((papel, fac * signo, cab.strip()))
    return out


def _valor(t, coma_decimal):
    t = t.strip().strip('"').strip()
    if not t:
        return float('nan')
    tl = t.lower()
    if tl in ('true', 'si', 'sí', 'yes'):
        return 1.0
    if tl in ('false', 'no'):
        return 0.0
    if coma_decimal:
        t = t.replace('.', '').replace(',', '.') if re.match(r'^[+-]?\d{1,3}(\.\d{3})+,\d*$', t) \
            else t.replace(',', '.')
    try:
        return float(t)
    except ValueError:
        return None


def _filas_de_texto(texto):
    """Elige el separador que da la tabla mas grande. Devuelve (filas como listas de str, coma_decimal)."""
    lineas = [l for l in texto.splitlines() if l.strip()]
    mejor = ([], False, 0)
    for sep in (';', '\t', ',', None):
        filas = [(l.split(sep) if sep else l.split()) for l in lineas]
        # tabla: cabecera + filas con el mismo numero de columnas (>= 2)
        coma = sep != ','
        for i, cab in enumerate(filas):
            n = len([c for c in cab if c.strip()])
            if n < 2 or any(_valor(c, coma) is not None for c in cab if c.strip()):
                continue                       # una cabecera no lleva numeros
            datos = [f for f in filas[i + 1:] if len(f) >= n and
                     sum(_valor(c, coma) is not None for c in f[:n]) >= max(2, n // 2)]
            if len(datos) * n > mejor[2]:
                mejor = ([cab] + datos, coma, len(datos) * n)
            break
    return mejor[0], mejor[1]


def _leer_tabla(ruta):
    """(cabeceras, matriz de floats) de un .csv/.txt/.tsv/.dat o de la primera hoja de un .xlsx/.xls."""
    if ruta.lower().endswith(('.xlsx', '.xls', '.xlsm')):
        texto = _texto_de_excel(ruta)
    else:
        texto = None
        for cod in ('utf-8-sig', 'cp1252', 'latin-1'):
            try:
                with open(ruta, 'r', encoding=cod) as fh:
                    texto = fh.read()
                break
            except UnicodeDecodeError:
                continue
    filas, coma = _filas_de_texto(texto or '')
    if len(filas) < 2:
        return None, None
    cab = filas[0]
    n = len(cab)
    M = np.array([[(_valor(c, coma) if _valor(c, coma) is not None else np.nan) for c in f[:n]]
                  for f in filas[1:]], dtype=float)
    return cab, M


def _texto_de_excel(ruta):
    """Primera hoja de un Excel como texto con ';' (lo que hacía pandas.read_excel(dtype=str))."""
    from openpyxl import load_workbook
    wb = load_workbook(ruta, read_only=True, data_only=True)
    try:
        hoja = wb.worksheets[0]
        return '\n'.join(';'.join('' if c is None else str(c) for c in fila)
                         for fila in hoja.iter_rows(values_only=True))
    finally:
        wb.close()


def leer_parametros_txt(ruta):
    """{clave: valor (float si se puede)} del _parametros.txt que acompana al fichero (o {})."""
    txt = os.path.splitext(ruta)[0] + '_parametros.txt'
    out = {}
    if os.path.isfile(txt):
        with open(txt, 'r', encoding='utf-8', errors='replace') as fh:
            for linea in fh:
                if ':' in linea:
                    k, v = linea.split(':', 1)
                    v = v.strip()
                    try:
                        out[k.strip()] = float(v)
                    except ValueError:
                        out[k.strip()] = v
    return out


def _buscar(par, *claves):
    for k in claves:
        for kk, v in par.items():
            if kk.lower() == k.lower() and isinstance(v, float):
                return v
    return None


def leer_csv_generico(ruta):
    """Lee cualquier tabla con frecuencia y una forma de obtener Z. Mismo dict que leer_csv_7600.
    Devuelve None si el fichero no parece una tabla con columnas; lanza ValueError (con las
    columnas encontradas) si es una tabla pero le falta algo para calcular Z."""
    cabeceras, M = _leer_tabla(ruta)
    if cabeceras is None:
        return None
    clas = _clasificar(cabeceras)
    col = {}
    for j, (papel, fac, _) in enumerate(clas):
        if papel and papel not in col and j < M.shape[1]:
            col[papel] = M[:, j] * fac
    lista = ', '.join(c.strip() for c in cabeceras if c.strip())
    if 'f' not in col:
        raise ValueError(f'{os.path.basename(ruta)}: no hay columna de frecuencia (f, freq, frecuencia...).\n'
                         f'Columnas encontradas: {lista}')
    f = col['f']
    par = leer_parametros_txt(ruta)
    avisos, origen = [], ''

    Z = None
    if 'reZ' in col and 'imZ' in col:
        Z, origen = col['reZ'] + 1j * col['imZ'], 'Re Z e Im Z'
    elif 'modZ' in col and ('faseZ' in col or 'fase' in col):
        fase = col.get('faseZ', col.get('fase'))
        Z, origen = col['modZ'] * np.exp(1j * np.radians(fase)), '|Z| y fase'
    if Z is None:
        codigos = [p for p in col if p in PARAMETROS]
        for a in range(len(codigos)):
            for b in range(a + 1, len(codigos)):
                Zp = Z_desde_parametros(codigos[a], col[codigos[a]], codigos[b], col[codigos[b]], f)
                if Zp is not None:
                    Z, origen = Zp, f'{nombre_param(codigos[a])} y {nombre_param(codigos[b])}'
                    break
            if Z is not None:
                break
    if Z is None and (('vx' in col and 'vy' in col) or ('vr' in col and 'fase' in col)):
        # Lock-in: tensiones en la entrada A -> Z con el montaje de lockin_comun.py
        V = col['vx'] + 1j * col['vy'] if 'vx' in col else col['vr'] * np.exp(1j * np.radians(col['fase']))
        rs = _buscar(par, 'Rs (ohm)')
        vref = _buscar(par, 'Amplitud Sine Out (V rms)', 'Vref (V)', 'Amplitud (V)')
        if rs is None or vref is None:
            raise ValueError(
                f'{os.path.basename(ruta)} solo trae tensiones del Lock-in ({lista}).\n'
                'Para pasar a impedancia hace falta la resistencia de medida Rs a masa y la amplitud del '
                'Sine Out, que se leen del _parametros.txt ("Rs (ohm)" y "Amplitud Sine Out (V rms)").\n'
                + ('No hay _parametros.txt junto al fichero.' if not par else
                   'El _parametros.txt no tiene "Rs (ohm)": este montaje no usa resistencia de medida, así '
                   'que la impedancia no se puede calcular solo con estos datos.'))
        rsrc = _buscar(par, 'Rsrc (ohm)') or 50.0
        cpar = (_buscar(par, 'Capacidad parasita en Rs (pF)') or 0.0) * 1e-12
        delta = _buscar(par, 'Correccion de fase aplicada a Z (deg)') or 0.0
        H = V / vref * np.exp(-1j * np.radians(delta))
        zs = rs / (1 + 1j * 2 * np.pi * f * rs * cpar) if cpar else rs
        with np.errstate(divide='ignore', invalid='ignore'):
            Z = zs / H - zs - rsrc
        origen = (f'X e Y del Lock-in (Rs = {rs:g} Ω, Rsrc = {rsrc:g} Ω, Vref = {vref:g} V, '
                  f'Cp = {cpar * 1e12:.1f} pF, corrección de fase {delta:+.2f}°)')
    if Z is None:
        raise ValueError(f'{os.path.basename(ruta)}: hay frecuencia pero no una pareja de columnas que '
                         'defina Z (Re Z / Im Z, |Z| / fase, Rs / Xs, Cp / Rp, ... o X / Y del Lock-in '
                         f'con su _parametros.txt).\nColumnas encontradas: {lista}')

    ok = np.isfinite(f) & np.isfinite(Z)
    if 'sobrecarga' in col:
        n = int(np.nansum(col['sobrecarga'][ok] > 0))
        if n:
            avisos.append(f'{n} puntos marcados con sobrecarga del Lock-in.')
    f, Z = f[ok], Z[ok]
    orden = np.argsort(f, kind='stable')
    f, Z = f[orden], Z[orden]

    # descripcion de la medida para los resultados (la cabecera del 7600 no existe aqui)
    lockin = any(p in col for p in ('vx', 'vy', 'vr')) or 'Rsrc (ohm)' in par
    propio = "Z' (Ω)" in [c.strip() for c in cabeceras] and 'nivel' in col
    cab = {}
    if 'nivel' in col and np.isfinite(col['nivel']).any():
        cab['ac signal value'] = float(np.nanmedian(col['nivel']))
    if propio:
        if 'corrección abierto/corto: sí' in str(par.get('Medida', '')):
            cab['correction status'] = 1.0
        formato = 'propio'
    else:
        formato = 'lockin' if lockin else 'generico'
        partes = ['Lock-in SR830' if lockin else 'tabla genérica', f'Z a partir de {origen}']
        for k in ('Rs (ohm)', 'R (ohm)', 'Amplitud Sine Out (V rms)', 'Calibracion', 'Calibracion THRU',
                  'Circuito', 'Programa'):
            if k in par:
                partes.append(f'{k}: {par[k]:g}' if isinstance(par[k], float) else f'{k}: {par[k]}')
        cab['_texto'] = ' · '.join(partes)
        if lockin and 'Calibracion' in par and 'descartada' in str(par['Calibracion']):
            avisos.append('La calibración del Lock-in se descartó al medir: la impedancia puede tener un '
                          'error de fase/capacidad parásita sin corregir.')
    return dict(cabecera=cab, f=f, p=np.abs(Z), s=np.degrees(np.angle(Z)), p_codigo='Z', s_codigo='P',
                p_unidad='Ω', s_unidad='°', frecuencia_reconstruida=False, bloques=1,
                nombre=os.path.splitext(os.path.basename(ruta))[0], formato=formato, avisos=avisos,
                origen=origen)


def nombre_param(codigo):
    return PARAMETROS[codigo][0] if codigo in PARAMETROS else codigo


def _es_formato_7600(ruta):
    """True si el fichero tiene la cabecera del 7600 ('<valor> ;<nombre>' / ENDHEADER) o filas
    'Frequency,1.06,k,Hz,...'."""
    if ruta.lower().endswith(('.xlsx', '.xls', '.xlsm')):
        return False
    with open(ruta, 'r', encoding='latin-1', errors='replace') as fh:
        cabeza = [fh.readline() for _ in range(60)]
    if any('ENDHEADER' in l.upper() for l in cabeza):
        return True
    # cabecera '<valor> ;<nombre en palabras>' (una fila de datos con ';' tendria numeros detras)
    nombres = sum(1 for l in cabeza if (m := _CABECERA.match(l)) and re.match(r'[A-Za-z#][^;]*$', m.group(2))
                  and m.group(2).strip().lower() not in ('nan', 'inf'))
    # filas 'Frequency,1.06,k,Hz,|Z|,...': etiqueta, valor, etiqueta, valor...
    filas = sum(1 for l in cabeza if ';' not in l and len(_grupos(l.split(','))) >= 2
                and _num(l.split(',')[0]) is None)
    return nombres >= 2 or filas >= 2


def a_medidas(datos):
    """Convierte el resultado de leer_csv_7600 en la lista de dicts que usa analisis.tabla_desde_medidas."""
    cab = datos['cabecera']
    nivel = cab.get('ac signal value', float('nan'))
    tipo = 'I' if cab.get('ac signal type', 0) >= 1 else 'V'
    return [dict(primario=float(a), secundario=float(b), frecuencia=float(fi), nivel=nivel, tipo_ac=tipo,
                 p_codigo=datos['p_codigo'], s_codigo=datos['s_codigo'], texto='', t=float(i))
            for i, (fi, a, b) in enumerate(zip(datos['f'], datos['p'], datos['s']))]


def buscar_csv_en_usb():
    """Los .csv de las unidades extraibles (pendrives), del mas reciente al mas antiguo."""
    import ctypes
    import glob
    import string
    out = []
    for letra in string.ascii_uppercase:
        raiz = f'{letra}:\\'
        try:
            if ctypes.windll.kernel32.GetDriveTypeW(raiz) == 2:      # DRIVE_REMOVABLE
                out += [p for p in glob.glob(raiz + '*') if p.lower().endswith('.csv')]
        except Exception:
            pass
    return sorted(out, key=os.path.getmtime, reverse=True)


def resumen_cabecera(cab):
    """Texto corto con la configuracion de la medida."""
    if '_texto' in cab:                       # ficheros que no son del 7600 (Lock-in, tablas)
        return cab['_texto']
    vel = {0: 'Fast', 1: 'Medium', 2: 'Slow'}.get(int(cab.get('measurment speed', -1)), '?')
    tipo = 'I' if cab.get('ac signal type', 0) >= 1 else 'V'
    partes = [f'nivel AC {cab.get("ac signal value", float("nan")):g} {tipo}', f'precisión {vel}',
              f'promedios {int(cab.get("# to average", 1))}']
    if cab.get('sweep', 0) >= 1:
        partes.append(f'barrido {cab.get("sweep begin", 0):g} Hz → {cab.get("sweep end", 0):g} Hz')
    partes.append('corrección abierto/corto: ' + ('sí' if cab.get('correction status', 0) >= 1 or
                                                   cab.get('correction', 0) >= 1 else 'no consta'))
    return ' · '.join(partes)

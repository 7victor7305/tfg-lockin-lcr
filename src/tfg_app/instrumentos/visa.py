# -*- coding: utf-8 -*-
"""
Acceso a los instrumentos: detección de backends, listado de recursos y apertura de conexiones.

Hay tres formas de hablar con un instrumento, que se prueban en este orden:

    1. NI-VISA (pyvisa con su backend por defecto). Vale para GPIB y para el puerto serie.
    2. GPIB directo con la librería de NI-488.2 (ni4882.dll), sin NI-VISA.
       Es la misma solución que ya usaba LCR meter\\lcr7600.py en el laboratorio.
    3. pyvisa-py (Python puro, va dentro del programa). Solo sirve para el puerto serie
       (RS-232 o adaptador USB-serie): para GPIB en Windows necesita igualmente NI-488.2.

Los drivers (sr830.py, lcr7600.py) no usan pyvisa directamente: piden la conexión con abrir()
y hablan a través de un Canal, que convierte cualquier error en las excepciones de base.py.

Este módulo no usa Qt y es compatible con Python 3.9 (el del PC del laboratorio).
"""
import os
import re
import threading
import warnings

from .base import ErrorBackend, ErrorComunicacion, ErrorConexion, ErrorInstrumento, ErrorTimeout

EN_WINDOWS = os.name == 'nt'

AYUDA_GPIB = ('Para GPIB (adaptador NI GPIB-USB-HS) hay que instalar el driver NI-488.2 de National '
              'Instruments (ni.com > Support > Drivers > NI-488.2). Con NI-488.2 es suficiente; '
              'NI-VISA es opcional.')
AYUDA_SERIE = ('Para RS-232 basta con el driver del adaptador USB-serie: el puerto debe aparecer como '
               'COMn en el Administrador de dispositivos de Windows. El programa ya incluye pyvisa-py, '
               'así que no hace falta NI-VISA.')


# ==============================================================================
# NOMBRES DE RECURSO
# ==============================================================================

def normalizar(recurso):
    """'COM3' -> 'ASRL3::INSTR'; el resto se devuelve sin espacios."""
    r = recurso.strip()
    m = re.match(r'^COM(\d+)$', r, re.I)
    return f'ASRL{m.group(1)}::INSTR' if m else r


def es_serie(recurso):
    return normalizar(recurso).upper().startswith('ASRL')


def es_gpib(recurso):
    return re.match(r'^GPIB(\d*)::(\d+)', normalizar(recurso), re.I) is not None


# ==============================================================================
# BACKENDS
# ==============================================================================

_gestores = {}                       # backend ('' = NI-VISA, '@py' = pyvisa-py) -> ResourceManager
_cerrojo_gestores = threading.Lock()


def _gestor(backend):
    """ResourceManager del backend pedido, o None si no está disponible (se recuerda)."""
    with _cerrojo_gestores:
        if backend in _gestores:
            return _gestores[backend]
        rm = None
        try:
            import pyvisa
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                if backend == '':
                    # OJO: pyvisa.ResourceManager() sin argumento NO falla si falta NI-VISA: se
                    # pasa en silencio a pyvisa-py. Se pide NI-VISA explícitamente ('@ivi') y se
                    # comprueba que lo cargado no es pyvisa-py.
                    try:
                        rm = pyvisa.ResourceManager('@ivi')
                    except Exception:
                        rm = pyvisa.ResourceManager()        # pyvisa antiguo, sin '@ivi'
                    if 'pyvisa_py' in type(rm.visalib).__module__:
                        rm = None
                else:
                    rm = pyvisa.ResourceManager(backend)
        except Exception:                 # ValueError/OSError: no hay implementación VISA
            rm = None
        _gestores[backend] = rm
        return rm


def _nombre_backend(backend):
    return 'NI-VISA' if backend == '' else 'pyvisa-py'


def ni4882_disponible():
    if not EN_WINDOWS:
        return False
    try:
        import ctypes
        ctypes.WinDLL('ni4882.dll')
        return True
    except OSError:
        return False


def estado_backends():
    """{nombre: (disponible, detalle)} de los tres backends, para la pestaña Conexión."""
    estado = {}
    rm = _gestor('')
    if rm is not None:
        ruta = getattr(getattr(rm, 'visalib', None), 'library_path', '')
        estado['NI-VISA'] = (True, f'instalado ({ruta})' if ruta else 'instalado')
    else:
        estado['NI-VISA'] = (False, 'no instalado (opcional)')
    estado['NI-488.2'] = ((True, 'instalado (GPIB directo con ni4882.dll)') if ni4882_disponible()
                          else (False, 'no instalado: sin él no se puede usar GPIB'))
    try:
        import pyvisa_py  # noqa: F401
        import serial  # noqa: F401
        estado['pyvisa-py'] = (True, 'incluido (puerto serie sin NI-VISA)')
    except ImportError:
        estado['pyvisa-py'] = (False, 'no disponible')
    return estado


def texto_ayuda(estado=None):
    """Explicación de qué falta instalar según el estado de los backends ('' si no falta nada)."""
    estado = estado or estado_backends()
    partes = []
    if not estado['NI-VISA'][0] and not estado['NI-488.2'][0]:
        partes.append('No se podrá usar GPIB. ' + AYUDA_GPIB)
    if not estado['NI-VISA'][0] and not estado['pyvisa-py'][0]:
        partes.append('No se podrá usar el puerto serie. ' + AYUDA_SERIE)
    return '\n\n'.join(partes)


# ==============================================================================
# GPIB DIRECTO CON NI-488.2 (copiado de LCR meter\lcr7600.py, sin cambios de comportamiento)
# ==============================================================================

class GPIBNI4882:
    """Acceso GPIB directo con la librería de NI-488.2 (ni4882.dll), sin NI-VISA.
    Ofrece write/query/read/clear/close como un recurso de pyvisa."""

    _TMO = [(0.1, 9), (0.3, 10), (1, 11), (3, 12), (10, 13), (30, 14), (100, 15)]   # s -> código NI

    def __init__(self, direccion, placa=0, timeout_ms=10000):
        import ctypes
        self._ct = ctypes
        self.lib = ctypes.WinDLL('ni4882.dll')
        for f in ('ThreadIbsta', 'ThreadIberr', 'ThreadIbcnt'):
            getattr(self.lib, f).restype = ctypes.c_int
        self.read_termination = '\n'
        self.write_termination = '\n'
        self.ud = self.lib.ibdev(placa, direccion, 0, self._codigo_tmo(timeout_ms), 1, 0)
        if self.ud < 0:
            raise ConnectionError(f'ibdev falló (iberr {self.lib.ThreadIberr()})')
        self._timeout = timeout_ms

    def _codigo_tmo(self, ms):
        return next((c for s, c in self._TMO if ms / 1e3 <= s), 15)

    @property
    def timeout(self):
        return self._timeout

    @timeout.setter
    def timeout(self, ms):
        self._timeout = ms
        self.lib.ibconfig(self.ud, 0x0003, self._codigo_tmo(ms))      # IbcTMO

    def _comprobar(self, que):
        if self.lib.ThreadIbsta() & 0x8000:                  # bit ERR
            err = self.lib.ThreadIberr()
            if err == 6:
                raise TimeoutError(f'GPIB {que}: timeout (el instrumento no responde)')
            if err == 14:
                raise OSError(f'GPIB {que}: ningún instrumento escucha en el bus (ENOL). Comprueba '
                              'el cable, la dirección GPIB y que el instrumento está encendido')
            raise OSError(f'GPIB {que}: iberr {err}')

    def write(self, cmd):
        b = (cmd + self.write_termination).encode('ascii')
        self.lib.ibwrt(self.ud, b, len(b))
        self._comprobar('escritura')
        return len(b)

    def read(self):
        buf = self._ct.create_string_buffer(4096)
        self.lib.ibrd(self.ud, buf, 4096)
        self._comprobar('lectura')
        return buf.raw[:self.lib.ThreadIbcnt()].decode('latin-1').rstrip('\r\n')

    def query(self, cmd):
        self.write(cmd)
        return self.read()

    def clear(self):
        self.lib.ibclr(self.ud)

    def close(self):
        try:
            self.lib.ibonl(self.ud, 0)
        except Exception:
            pass


def gpib_escuchas(placa=0):
    """Direcciones de los instrumentos presentes en el bus GPIB (FindLstn de NI-488.2).

    OJO: envía SendIFC, que reinicia el bus. No se debe llamar mientras se mide con un
    instrumento conectado a la misma placa GPIB."""
    if not EN_WINDOWS:
        return []
    import ctypes
    try:
        lib = ctypes.WinDLL('ni4882.dll')
    except OSError:
        return []
    lib.ThreadIbcnt.restype = ctypes.c_int
    pads = (ctypes.c_short * 31)(*range(1, 31), -1)          # -1 = NOADDR (fin de lista)
    res = (ctypes.c_short * 31)()
    lib.SendIFC(placa)
    lib.FindLstn(placa, pads, res, 30)
    n = max(0, lib.ThreadIbcnt())
    return [int(res[i]) & 0xFF for i in range(n)]


# ==============================================================================
# LISTADO DE RECURSOS
# ==============================================================================

def listar_recursos(sondear_gpib=True):
    """Recursos visibles: GPIB por NI-488.2 (si sondear_gpib), NI-VISA y pyvisa-py, sin repetir.
    Nunca lanza excepciones: si no hay backends devuelve una lista vacía."""
    out = []
    if sondear_gpib:
        try:
            out += [f'GPIB0::{a}::INSTR' for a in gpib_escuchas()]
        except Exception:
            pass
    for backend in ('', '@py'):
        rm = _gestor(backend)
        if rm is None:
            continue
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                out += [r for r in rm.list_resources() if r not in out]
        except Exception:
            pass
    return out


def puertos_serie():
    """[(recurso, descripción)] de los puertos COM del PC (p. ej. ('ASRL3::INSTR', 'COM3 – USB Serial Port'))."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return []
    out = []
    for p in sorted(list_ports.comports(), key=lambda p: p.device):
        m = re.match(r'^COM(\d+)$', p.device, re.I)
        if m:
            out.append((f'ASRL{m.group(1)}::INSTR', f'{p.device} – {p.description}'))
    return out


# ==============================================================================
# APERTURA
# ==============================================================================

def abrir(recurso, timeout_ms=10000):
    """Abre el recurso con el primer backend que funcione. Devuelve (instrumento, nombre del backend).

    GPIB: NI-VISA y, si falla, NI-488.2 directo.  Serie y otros: NI-VISA y, si falla, pyvisa-py.
    (El mismo orden que LCR meter\\lcr7600.py.)  Lanza ErrorBackend si no hay ningún backend capaz
    de abrirlo y ErrorConexion si los hay pero ninguno lo ha conseguido."""
    r = normalizar(recurso)
    if not r:
        raise ErrorConexion('No se ha indicado el recurso del instrumento.')
    gpib = re.match(r'^GPIB(\d*)::(\d+)', r, re.I)
    errores, alguno = [], False
    for backend in (('',) if gpib else ('', '@py')):
        rm = _gestor(backend)
        if rm is None:
            continue
        alguno = True
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                return rm.open_resource(r), _nombre_backend(backend)
        except Exception as e:
            errores.append(f'{_nombre_backend(backend)}: {e}')
    if gpib:
        if not ni4882_disponible():
            if alguno:
                raise ErrorConexion(f'No se ha podido abrir {r}.\n' + '\n'.join(errores))
            raise ErrorBackend(f'No se puede abrir {r}: no hay ningún driver GPIB instalado.\n\n'
                               + AYUDA_GPIB)
        try:
            return GPIBNI4882(int(gpib.group(2)), int(gpib.group(1) or 0), timeout_ms), 'NI-488.2'
        except Exception as e:
            errores.append(f'NI-488.2: {e}')
            raise ErrorConexion(f'No se ha podido abrir {r}.\n' + '\n'.join(errores))
    if not alguno:
        raise ErrorBackend(f'No se puede abrir {r}: no hay NI-VISA ni pyvisa-py.\n\n' + AYUDA_SERIE)
    raise ErrorConexion(f'No se ha podido abrir {r}.\n' + '\n'.join(errores))


# ==============================================================================
# CANAL: escritura/lectura con cerrojo y traducción de errores
# ==============================================================================

def _es_timeout(e):
    if isinstance(e, TimeoutError):
        return True
    try:
        from pyvisa import constants, errors
        return isinstance(e, errors.VisaIOError) and e.error_code == constants.StatusCode.error_timeout
    except ImportError:
        return False


def traducir_error(e, que):
    """Convierte cualquier excepción de comunicación en ErrorTimeout / ErrorComunicacion."""
    if isinstance(e, ErrorInstrumento):
        return e
    if _es_timeout(e):
        return ErrorTimeout(f'{que}: el instrumento no responde (timeout). Comprueba que está '
                            'encendido y que el cable está conectado.')
    return ErrorComunicacion(f'{que}: {e}')


class Canal:
    """Envoltorio de un recurso (pyvisa, GPIBNI4882 o un simulador) que:
      - serializa el acceso con un cerrojo (seguro desde varios hilos),
      - traduce cualquier error a las excepciones de base.py.
    No añade esperas ni modifica los comandos: eso lo hace cada driver."""

    def __init__(self, inst, nombre='', backend=''):
        self.inst, self.nombre, self.backend = inst, nombre, backend
        self._cerrojo = threading.Lock()

    def escribir(self, cmd):
        with self._cerrojo:
            try:
                self.inst.write(cmd)
            except Exception as e:
                raise traducir_error(e, f'{self.nombre}: al enviar «{cmd}»') from e

    def consultar(self, cmd):
        with self._cerrojo:
            try:
                return self.inst.query(cmd)
            except Exception as e:
                raise traducir_error(e, f'{self.nombre}: al consultar «{cmd}»') from e

    def leer(self):
        with self._cerrojo:
            try:
                return self.inst.read()
            except Exception as e:
                raise traducir_error(e, f'{self.nombre}: al leer') from e

    def limpiar(self):
        """clear() del recurso; los errores se ignoran (igual que en los scripts originales)."""
        try:
            self.inst.clear()
        except Exception:
            pass

    def cerrar(self):
        try:
            self.inst.close()
        except Exception:
            pass

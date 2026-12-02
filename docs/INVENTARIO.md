# Inventario del código de partida (Fase 0, 2 de diciembre de 2026)

Rutas relativas al pendrive (la letra cambia según el PC). Los scripts originales **no se
modifican**: la app es un proyecto nuevo en `TFG\app_tfg`.

## Dónde está cada cosa

| Carpeta | Contenido | ¿Entra en la app? |
|---|---|---|
| `TFG\Lock IN\` | `medir_lockin.py` (SR830, 1-dic-2026), copias de los programas del LCR, `.venv` con Python 3.9.6 del PC del laboratorio, `Abrir medidas Lock-in.bat`, `Abrir analisis CSV.bat` | **Sí**: es la referencia del Lock-in y del análisis |
| `TFG\LCR meter\` | `lcr7600.py`, `usb7600.py`, `analisis.py`, `analizar_csv_7600.py`, `interfaz_lcr.py`, `barrido*.py`, manual PDF | **Sí** |
| `TFG\hub\` | App PySide6 previa (Bibliografía / Contraste / Herramientas) | Solo `modelos.py` y `unidades.py` |
| `datos 10k y 10 nf\` | Scripts antiguos del SR830 con rutas fijas `D:\TFG` | **No** (decisión del autor: solo el modo de `Abrir medidas Lock-in.bat`) |

## Lock-in SR830: `medir_lockin.py` (modo que se lleva a la app)

**Montaje**

```
Sine Out (Rsrc = 50 Ω) ── DUT ──┬── entrada A
                                Zs = Rs ‖ Cp   (por defecto la propia entrada: 10 MΩ ‖ 25 pF)
                               masa
H = (X + jY)/Vref · e^(−jδ)     Z = Zs/H − Zs − Rsrc
```

**Comunicación**

pyvisa con el backend por defecto (NI-VISA).
- GPIB: `GPIB0::8::INSTR`.
- RS-232: 9600 baudios, terminador de lectura `\r` y `OUTX 0`. Por GPIB se envía `OUTX 1`.
- Al conectar comprueba que `*IDN?` contiene «SR830».

**Orden de operaciones de un barrido**

1. `FMOD 1`, `ISRC 0`, `IGND 1`, `OFSL <pendiente>`, `SYNC 1`, `SLVL <amplitud>`.
2. Sensibilidad: con autorango, `SENS 26` (1 V); con escala fija, la elegida.
3. Para cada frecuencia:
   1. `FREQ`.
   2. `ICPL 1` si f < 0,16 Hz; si no, `ICPL 0`.
   3. `OFLT` (solo si cambia la τ).
   4. Espera de `ESPERA_TAU[pendiente]` × τ (6 dB → 5 τ, 12 → 7, 18 → 9, 24 → 10).
   5. Autorango (hasta 30 iteraciones): borra `LIAS?`, espera 3 τ, `SENS?`, `SNAP? 1,2` y `LIAS?`.
      - Si hay sobrecarga o R > 0,85·FE, sube una escala y ya no vuelve a bajar.
      - Si R < 0,7·FE de la escala inferior, salta a la escala más pequeña con R < 0,7·FE.
   6. `LIAS?` para borrar el enclavado.
   7. N lecturas `SNAP? 1,2`, cada una seguida de `LIAS?` (bits 0 a 2) y de una espera de 1 τ.
      Se promedian X e Y.
4. Al cerrar: `LOCL 0`.

**τ automática**

τ = max(ciclos/f, 30 ms), redondeada hacia arriba a la tabla del SR830 (10 µs … 30 ks).

**Parámetros por defecto**

| Parámetro | Valor |
|---|---|
| Circuito | RC serie (también R, C, RC paralelo) |
| Barrido | 10 Hz – 100 kHz, 40 puntos, logarítmico |
| Amplitud | 1 V rms |
| Rs, Cp, Rsrc | 10 MΩ, 25 pF, 50 Ω |
| Corrección de fase | 0° |
| Ciclos por τ | 10 |
| Pendiente | 24 dB/oct |
| Lecturas por punto | 3 |
| Sensibilidad | autorango |

Límites: f entre 1 mHz y 102 kHz; amplitud entre 4 mV y 5 V rms.

**Simulador**

Calcula V = Vref·Zs/(Zs + Rsrc + Z_nominal) con ruido relativo de 2·10⁻⁴ más 0,2 µV.

**Salida**

- `<nombre>_AAAAMMDD_HHMMSS.csv`: separador `;`, punto decimal.
  Columnas: `f (Hz); X (V); Y (V); R (V); theta (deg); Z' (Ω); Z'' (Ω); |Z| (Ω); fase Z (deg); sobrecarga; sensibilidad (V); constante de tiempo (s)`.
- `_parametros.txt`: fecha, instrumento, circuito, amplitud, Rs, Cp, Rsrc, corrección de fase, barrido, τ, pendiente, promedios, sensibilidad, valores nominales y duración.

## LCR IET 7600 Plus: `lcr7600.py`, `interfaz_lcr.py`, `barrido.py`

**Comunicación**

- GPIB `GPIB0::4::INSTR`: primero NI-VISA; si falla, directamente con `ni4882.dll` (solo hace falta NI-488.2).
- RS-232 (`ASRL3::INSTR` o `COM3`): 9600 8N1, primero NI-VISA y después pyvisa-py.
- `SIM`: simulador con el mismo protocolo de texto.
- Timeout de 10 s.
- Pausa de 20 ms tras cada escritura (50 ms por RS-232).

**Comandos**

- Configuración: `CONF:PPAR`, `CONF:SPAR`, `CONF:ACTY V|I`, `CONF:ACV`, `CONF:FREQ <f:.2f>`, `CONF:MAC FAS|MED|SLO`, `CONF:RANG`, `CONF:AVER`, `CONF:TDEL`, `CONF:BIAS`, `CONF:MED`, y siempre `CONF:DISP M` y `CONF:FRES SCI`.
- Medida: `MEAS:`, espera del tiempo estimado más 0,1 s, y `FETC?` (3 reintentos con esperas de 0,3, 0,6 y 0,9 s).
- Tiempo estimado: (max(base, 2/f) + 0,06) × promedios + retardo. La base es 8,3 ms (rápida), 125 ms (media) o 1 s (lenta), y se divide entre 2 por encima de 150 kHz si no es rápida.
- Corrección: `*CLS`, `CAL:OPEN|SHOR`, `FETC?` (mensaje), confirmación del usuario, `CONTINUE` y espera de fin (por RS-232, lectura de «Complete»; por GPIB, bit 0 de `*ESR?`; máximo 180 s).

**Parámetros**

| Parámetro | Valor |
|---|---|
| Parejas | primario y secundario de entre Z, P, RS, XS, CS, LS, RP, CP, LP, DF, Q, ESR, Y, GP, BP |
| Rango del instrumento | f de 10 Hz a 2 MHz; nivel de 20 mV a 5 V o de 0,25 mA a 100 mA |
| Barridos de la interfaz | en f (20 Hz – 1 MHz, 41 puntos, log) o en nivel AC (lineal) |
| Scripts de barrido | Z-θ; R: 20 Hz – 1 MHz, 40 puntos; RC: 50 puntos; RLC: 100 Hz – 200 kHz, 80 puntos; 1 V, precisión media |

**Salida (`analisis.guardar`)**

- CSV con separador `;` y punto decimal.
  Columnas: `f (Hz); nivel AC; <primario>; <secundario>`, y si la pareja define Z, también `|Z|, θ, Rs, Xs, Cs, Ls, Rp, Cp, Lp, D, Q, Z', Z''`.
- Además: `.xlsx`, `.png` y `_parametros.txt` (con el texto del ajuste).

## Análisis: `analizar_csv_7600.py` (versión de `Lock IN`) + `usb7600.py` + `analisis.py`

**Lectura**

- CSV del pendrive del 7600 (`valor ;nombre` … `ENDHEADER`, filas `Frequency,1.06,k,Hz,|Z|,…`).
- Cualquier tabla `.csv`, `.txt` o `.xlsx`; las columnas se reconocen por nombre y unidad.
- Lock-in con solo X e Y: Z se calcula con su `_parametros.txt`.

**Cálculo**

- Todas las magnitudes a partir de Z.
- Ajuste R / RC serie / RC paralelo / RLC serie / RLC paralelo por `least_squares` sobre log(parámetros), con residuo relativo complejo e incertidumbres a partir del jacobiano.
- fc, f0 y Q0 del ajuste; fc y f0 leídas en la curva (θ = −45° y θ = 0°).
- Exclusión opcional de los puntos con |θ| > 90°.
- Avisos: falta de corrección de abierto/corto, sobrecarga, frecuencia reconstruida.

**Figuras**

- Una figura de 3×2 paneles: Bode |Z|, Bode θ, Nyquist (cuatro escalas), |Rs| y |Xs|, Cs o Cp (o Rs) frente a f, y residuos Δ|Z| % y Δθ.
- Bode y Nyquist sueltos.
- Guardado: CSV, Excel, PNG, `_bode.png`, `_nyquist.png` y `_parametros.txt`.

## Hub: qué se aprovecha

`modelos.py` (impedancia de circuitos, dieléctrico Debye / Cole-Cole / Davidson-Cole / Havriliak-Negami,
electrodos interdigitados de Olthuis 1995 e Igreja y Dias 2004, compatibilidad z) y `unidades.py`.
Pendiente de cotejar con los artículos originales: las fórmulas de los electrodos interdigitados.
No se reutiliza el armazón del hub: lanza los scripts con un Python externo, lo que es imposible en
un .exe. La Bibliografía queda fuera.

## Errores y fragilidades detectados

| # | Dónde | Problema | Qué se hace |
|---|---|---|---|
| 1 | `medir_lockin.py` | El CSV solo se escribe al final: un timeout a mitad del barrido pierde todo lo medido | Se escribirá punto a punto (no cambia la medida) |
| 2 | `medir_lockin.py`, `analisis.py` | Carpeta de datos relativa al script (en un .exe instalado no se puede escribir ahí) | Carpeta elegible, por defecto `Documentos\TFG_datos` |
| 3 | `medir_lockin.py` | No envía `PHAS 0`: un desfase puesto en el panel gira X e Y | **Sin cambios** hasta poder probarlo con el instrumento |
| 4 | `lcr7600.gpib_escuchas` | `SendIFC` reinicia el bus GPIB al buscar instrumentos | La búsqueda queda bloqueada mientras se mide (el SR830 y el LCR no comparten adaptador, así que el riesgo es bajo) |
| 5 | `LCR7600.calibrar` (GPIB) | Espera el bit OPC de `*ESR?` sin haber enviado `*OPC` | **Sin cambios**: comprobar en el laboratorio si la corrección por GPIB termina |
| 6 | `LCR7600.medir` | La lectura depende de una espera estimada antes de `FETC?` (puede devolver la anterior) | Sin cambios (documentado en el LEEME original) |
| 7 | `analizar_csv_7600.py`, `usb7600.py` | Dos copias distintas en `Lock IN` y `LCR meter` | Se unifican (la de `Lock IN` es la más completa) |
| 8 | Medida del 1-dic (RC paralelo, Rs = 10 MΩ) | θ < −90° y Z' negativa: la Cp de 25 pF parece baja (los scripts antiguos estimaban unos 115 pF con el cable) | Física del montaje, no del código: comentarlo con el tutor |
| 10 | `listar_recursos` / `SR830` (pyvisa por defecto) | `pyvisa.ResourceManager()` no falla si falta NI-VISA: se pasa en silencio a pyvisa-py (encontrado en la Fase 1) | La app pide NI-VISA explícitamente (`@ivi`) y avisa si no está |
| 11 | `interpretar_fetch` | Las respuestas separadas solo por espacios (`Z 1.5E3 Ohm P 0.5 rad`) pierden el secundario | Sin cambios: el 7600 separa con tabuladores (manual) |
| 9 | `Bodev1.py`, `medir V e I.py` (no entran en la app) | `OATC` no existe (es `OFLT`); `SNAP? 1,2` devuelve X e Y, no R y θ | Solo informativo |

## Datos de referencia disponibles

- LCR: `TFG\LCR meter\datos\{R,RC-serie,RC-paralelo,RLC-serie,RLC-paralelo}\*.csv` con su análisis guardado.
- Lock-in: `TFG\Lock IN\datos\lockin_RC-serie` y `lockin_RC-paralelo` (1-dic-2026).
- **Falta**: un CSV en bruto del pendrive del 7600 (con `ENDHEADER`) para la prueba de regresión de la Fase 5.

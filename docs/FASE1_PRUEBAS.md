# Fase 1 · Pruebas de los drivers en el laboratorio

Se prueban los drivers nuevos (`src/tfg_app/instrumentos/`) con los instrumentos reales, **sin la
interfaz gráfica**. No hay que instalar nada: se usa el Python del `.venv` de `TFG\Lock IN` (el
mismo que abre `Abrir medidas Lock-in.bat`).

## Cómo

1. Conecta el pendrive y abre `TFG\app_tfg\pruebas\probar_en_laboratorio.bat` (doble clic).
2. Ve eligiendo las opciones del menú en este orden y apunta lo que sale (o haz una captura).

| Paso | Opción | Qué hace | Qué debería salir |
|---|---|---|---|
| 1 | **1** Diagnóstico | Lista los drivers y los instrumentos visibles | NI-488.2 `[OK]` (y NI-VISA `[OK]` si está instalado); en «Recursos visibles», `GPIB0::8::INSTR` y `GPIB0::4::INSTR` (o `GPIB1::…` si el LCR está en el otro adaptador) |
| 2 | **2** SR830, leer | Conecta, `*IDN?`, `SENS?`, `SNAP? 1,2`, `LIAS?`, `LOCL 0`. **No cambia nada** | `Stanford_Research_Systems,SR830,s/n55208,…` y los valores que muestra el panel |
| 3 | **3** SR830, un punto | Mismos comandos que `medir_lockin.py` a 1 kHz y 0,1 V rms (sensibilidad 1 V, τ = 30 ms) | X, Y y Z. Con la R conocida en el montaje, Z' ≈ R |
| 4 | **4** 7600 Plus, `*IDN?` | Solo identifica. **No cambia nada** | `IET Labs,7600Plus,…` |
| 5 | **5** 7600 Plus, medir | Z-θ a 1 kHz, 1 V, precisión media, 5 veces | Los mismos valores que la pantalla del 7600 |

Para el SR830 por RS-232 o una dirección distinta, usa la opción **7**, por ejemplo:
`consola_sr830.py --recurso COM3` o `consola_lcr.py --recurso GPIB1::4::INSTR --medir`.

## Pruebas de errores (importantes)

Con la opción 5 (o la 3) en marcha:

- **Apaga el instrumento o desconecta el cable GPIB a mitad.** Debe salir un `ERROR: … no responde
  (timeout)…` **sin que se cierre la ventana ni salga un traceback** de Python.
- Pon una **dirección que no existe** (opción 7: `consola_lcr.py --recurso GPIB0::20::INSTR`):
  debe dar un error claro.

## Si algo falla

Copia el texto completo de la ventana y pásamelo. Lo más útil:
- la salida del **diagnóstico** (opción 1),
- el texto del error.

## Pendiente de comprobar con el instrumento (no se ha tocado)

- `medir_lockin.py` no envía `PHAS 0`: mira que en el panel del SR830 la fase de referencia esté a 0°.
- Corrección abierto/corto del 7600 por GPIB (`LCR7600.calibrar`): espera el bit OPC de `*ESR?`
  sin haber enviado `*OPC`. Se probará con la pestaña del LCR (Fase 3).

# Fase 4 · Pruebas de la pestaña «Medida Lock-in»

Se abre igual que antes: **`TFG\app_tfg\Abrir app (desarrollo).bat`**.

## Qué es igual que `medir_lockin.py` y qué cambia

**Igual** (comprobado por test, comando a comando y con las esperas):
- Los comandos, las esperas (10 τ a 24 dB/oct, autorango, τ entre lecturas) y el orden.
- Las columnas y los números del CSV, idénticos carácter a carácter.
- Las claves del `_parametros.txt`, así que `analizar_csv_7600.py` lo abre igual.
- Los campos y valores por defecto del formulario.

En la app la conexión queda abierta entre barridos. Para que el SR830 reciba lo mismo que con el
script, cada barrido empieza con `OUTX` + `*IDN?` (lo que el script hacía al abrir) y acaba con
`LOCL 0` (lo que hacía al cerrar).

**Nuevo** (no cambia la medida):
- **Dónde se guarda:** `<pendrive>\TFG\Lock IN\<circuito>\<circuito>_<valores>.csv`, por ejemplo
  `F:\TFG\Lock IN\RC-serie\RC-serie_R1k_C100n.csv`. Si ya existe, `_2`, `_3`... Se añade el circuito
  «Otro» con nombre libre, para las películas.
- **El CSV se escribe punto a punto.** El script lo escribía solo al final: si fallaba a mitad, se
  perdía todo. Al principio lleva los metadatos `# clave: valor`; al final se guardan Excel y PNG.
- **Pausar / reanudar:** solo entre dos puntos, sin enviar nada al aparato.
- **En simulación:** se usan el circuito, los valores nominales y el montaje (Rs, Cp, Rsrc) de esta
  pestaña, como hacía el script.

## En cualquier PC (simulado)

1. **Conexión**: conecta el SR830 en modo simulado.
2. **Medida Lock-in**: «RC serie», R `1k`, C `100n`, Rs a masa `1k`, 10 Hz – 100 kHz, 25 puntos.
   Debe poner «Se guardará en: …\TFG\Lock IN\RC-serie\RC-serie_R1k_C100n.csv».
3. **Iniciar barrido**: se ven en vivo Bode (con la curva nominal discontinua), Nyquist y la tensión
   en la entrada A. Al acabar, el siguiente nombre pasa a `_2`.
4. **Pausar / Reanudar / Parar** a mitad: el `_parametros.txt` dice «detenido por el usuario» y
   «N de 25 puntos».
5. Abre el CSV con `Abrir analisis CSV.bat`: debe leerlo como los de `medir_lockin.py`.

## En el laboratorio (con el SR830)

1. Conecta el SR830 (GPIB) en «Conexión».
2. Mide el mismo RC con la app y con `Abrir medidas Lock-in.bat`, con los mismos parámetros.
   Las curvas deben coincidir y el tiempo del barrido ser parecido.
3. Mira el panel del SR830 durante el barrido (cambios de escala, τ) y después: con `LOCL 0` vuelve
   a responder a los botones del panel.
4. **Suelta el cable GPIB a mitad**: debe salir un mensaje diciendo que los puntos medidos están
   guardados, y la app sigue abierta.
5. Haz un segundo barrido seguido sin desconectar: debe funcionar igual que el primero.

`PHAS 0` sigue sin añadirse (pendiente desde la Fase 0): si la fase sale desplazada respecto al
script, apúntalo.

## Calibración con el circuito en corto (v0.7.0)

Se añadió tras medir un RC paralelo 10k ∥ 10n sin Rs externa: en la entrada A había 0,109 V en vez
de ~0,2 V y la app daba la impedancia de la entrada (≈ 8 MΩ, ≈ 30 pF) en vez de la del circuito.

- **Amplitud:** tras `SLVL` se lee `SLVL?` (solo lectura). Si no coincide con la pedida, aviso en el
  registro; el valor queda en el `_parametros.txt`.
- **Calibrar (corto)…:** quita el circuito, une Sine Out y la entrada A con un cable **dejando la Rs
  a masa** y calibra con el mismo barrido, amplitud y Rs que la medida. Misma secuencia de comandos
  que un barrido. Se guarda en `TFG\Lock IN\calibraciones\THRU_Rs..._A...V_<fecha>.csv`.
  Con «Usar la calibración», Z = (Zs + Rsrc)·(V_cal/V − 1) con la V_cal de cada frecuencia (sin
  corrección de fase: ya va incluida). Si la calibración no encaja o tiene avisos, se puede medir
  con ella igualmente, sin ella o cancelar.
- **Sobrecarga** sigue siendo la del SR830 (bits 0-2 de `LIAS?`). **Poca caída de tensión** es un
  criterio de la app: el circuito se lleva menos del 1 % de la señal (cuadrado naranja en Bode).
- **Aviso de Rs:** antes de medir, si |Rs ∥ Cp| y |Z| nominal difieren más de 100 veces en alguna
  frecuencia (se puede medir de todas formas).

En el laboratorio: con el Sine Out directo a A y SLVL 0,2 V, el panel debe marcar R ≈ 0,200 V. Si
marca ≈ 0,109 V, el problema está en el Sine Out o en el cable, no en el circuito.

Si algo falla, pásame `%APPDATA%\TFG_Lockin_LCR\registro.log` y el CSV de la medida.

# Fase 3 · Pruebas de la pestaña «Medida LCR»

Se abre igual que en la Fase 2: **`TFG\app_tfg\Abrir app (desarrollo).bat`**.

## Dónde se guardan las medidas

```
<pendrive>\TFG\LCR meter\<circuito>\<circuito>_<valores nominales>.csv
                                    (+ _parametros.txt, .xlsx y .png)
p. ej.  F:\TFG\LCR meter\RC-serie\RC-serie_R1k_C100n.csv
```

- La carpeta TFG del pendrive se busca sola (es la que contiene «Lock IN» y «LCR meter»), sea cual sea
  la letra de la unidad. Si el pendrive no está, se usa `Documentos\TFG_datos\LCR meter\...` y la
  pestaña lo avisa en naranja. En «Ajustes» se puede elegir otra carpeta o volver a «Automática».
- Si ya existe una medida con el mismo nombre no se sobrescribe: la nueva es `..._2`, `..._3`...
- El CSV se escribe **punto a punto** (cada punto llega al disco al medirlo). Empieza con líneas
  `# clave: valor` (instrumento, circuito, valores nominales, configuración) y luego las mismas columnas
  que los CSV de `interfaz_lcr.py`.

## En cualquier PC (simulado)

1. **Conexión**: conecta el LCR en modo simulado (RC serie, 1k, 100n).
2. **Medida LCR**: circuito «RC serie», R nominal `1k`, C nominal `100n`. Debajo debe poner
   «Se guardará en: …\TFG\LCR meter\RC-serie\RC-serie_R1k_C100n.csv».
3. **Iniciar barrido** (20 Hz – 1 MHz, 41 puntos): la gráfica se dibuja en vivo, la barra avanza y se
   ve el tiempo que queda. El indicador del LCR pasa a «Midiendo».
4. Al terminar: el ajuste RC serie (R ≈ 1 kΩ, C ≈ 100 nF) aparece arriba de la gráfica y en
   «Registro». **Abrir carpeta**: deben estar el `.csv`, `_parametros.txt`, `.xlsx` y `.png`.
5. Repite el barrido: el nuevo fichero debe ser `RC-serie_R1k_C100n_2.csv`.
6. **Pausar** a mitad: deja de medir (acaba el punto en curso). **Reanudar** y luego **Parar**: el
   `_parametros.txt` dice «Estado: detenido por el usuario» y el CSV tiene los puntos medidos.
7. Circuito «Otro»: escribe un nombre (p. ej. `pelicula Au`) y, si quieres, algún valor: se guarda en
   `LCR meter\pelicula-Au\`.
8. **Medir** (medida puntual) y **Corrección abierto / corto** en simulado.
9. Abre el CSV nuevo con `Abrir analisis CSV.bat` (el `analizar_csv_7600.py` de siempre): debe leerlo.

## En el laboratorio (con el 7600 Plus)

1. Conecta el LCR (GPIB) en «Conexión».
2. **Corrección abierto** y **corto** con los cables y el montaje de la medida. *Pendiente de comprobar
   por GPIB*: la espera del final de la corrección mira el bit OPC de `*ESR?` (sin cambios respecto a
   `lcr7600.py`); si se queda esperando hasta el tiempo límite, apúntalo.
3. Monta un RC conocido, pon sus valores nominales y haz un barrido de 20 Hz a 1 MHz.
   Compara con un barrido del mismo circuito hecho con `interfaz_lcr.py`: deben salir iguales (mismos
   comandos, mismas pausas).
4. **Quita el cable GPIB a mitad de un barrido**: tras el tiempo de espera debe salir un mensaje
   diciendo que los puntos medidos están guardados, la app sigue abierta y el CSV tiene esos puntos.
5. Si se quita el pendrive a mitad, sale un error de escritura: los puntos siguen en la tabla y se
   pueden guardar con **Guardar copia como…**.

Si algo falla, pásame `%APPDATA%\TFG_Lockin_LCR\registro.log` y el CSV de la medida.

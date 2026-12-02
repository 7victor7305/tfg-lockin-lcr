# Fase 5 · Pruebas de la pestaña «Análisis»

Se abre igual que antes: **`TFG\app_tfg\Abrir app (desarrollo).bat`**. La pestaña tiene tres partes.

## Un barrido (lo que hacía `analizar_csv_7600.py`)

Los cálculos, las gráficas y el CSV de resultados salen **idénticos** a los del script. Se ha
comprobado con todas las medidas que hay en el pendrive (`LCR meter\datos`, `Lock IN\datos` y
`datos 10k y 10 nf`), con las que guarda la app y con un CSV en el formato del 7600, en los seis
circuitos y con y sin rango de ajuste.

1. **Buscar medidas**: lista los `.csv` del pendrive del 7600 (en la raíz) y las últimas medidas de
   «Lock IN» y «LCR meter». También vale **Examinar…** con cualquier tabla (`.csv`, `.txt`, `.xlsx`).
2. Elige el circuito y, si quieres, los valores nominales y el rango f mín – f máx. Pulsa **Analizar**.
3. Gráficas (Bode, Nyquist, Rs/Xs, valor equivalente y residuos), **Resultados** (el ajuste, la
   comparación con los nominales y los avisos) y **Datos**.
4. **Guardar resultados**: CSV, Excel, PNG, `_bode.png`, `_nyquist.png` y `_parametros.txt`.
   Por defecto van junto a la medida, en una subcarpeta `analisis`, por ejemplo
   `TFG\LCR meter\RC-serie\analisis\`. Si el fichero es del pendrive del 7600 (fuera de la carpeta TFG),
   van a `TFG\LCR meter\<circuito>\analisis\`. Se puede elegir otra carpeta.
5. **Exportar figura**: PNG, PDF o SVG. El botón de guardar de la barra de la gráfica también
   permite estos formatos.

Desde **Medida LCR** y **Medida Lock-in**, al acabar un barrido, el botón **Analizar esta medida** la
abre aquí con su circuito y sus valores nominales. En el Lock-in se usa el mismo modelo que en
`medir_lockin.py`: «C» se analiza como «RC serie».

## Comparar medidas

**Añadir…** varias medidas (de cualquier formato): se superponen en Bode, Nyquist y una cuarta gráfica
a elegir (Cs, Cp, Rs, Xs, Rp, D o Q). Marca o desmarca cada una, y haz doble clic para cambiar el
texto de la leyenda. Se puede poner un título y exportar a PNG o PDF.

## Electrodos interdigitados

Viene de `modelos.py` del hub. Con el número de dedos, la longitud, la anchura y la separación da
el factor geométrico G y la constante de celda (modelos de Olthuis 1995 e Igreja y Dias 2004). Con
una C medida da la permitividad de la muestra; si además pones la C en aire, usa el método diferencial.
**Ojo:** como avisaba el hub, las fórmulas están tomadas de fuentes que citan los artículos: hay que
cotejarlas con los originales antes de usarlas en la memoria.

## Pendiente

- **Un CSV real del pendrive del 7600** (de los que llevan `ENDHEADER`). El lector es el mismo que el de
  `usb7600.py` y lo he probado con un fichero construido según su formato, pero no con uno de verdad.
  Pásame uno y lo añado a las pruebas.

Si algo falla, pásame `%APPDATA%\TFG_Lockin_LCR\registro.log` y el fichero que intentabas analizar.

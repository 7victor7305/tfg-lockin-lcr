# Fase 2 · Pruebas de la ventana (pestañas Conexión y Ajustes)

Mientras no haya .exe, la app se abre con **`TFG\app_tfg\Abrir app (desarrollo).bat`**:
- en tu PC usa el entorno de desarrollo (`%LOCALAPPDATA%\venvs\tfg_app`);
- en el PC del laboratorio, el `.venv` de `TFG\Lock IN` (tiene PySide6 6.10 y Python 3.9; no hay que instalar nada).

## En cualquier PC (sin instrumentos)

1. **Conexión → Drivers**: deben aparecer NI-VISA, NI-488.2 y pyvisa-py con su estado. Si falta el
   driver GPIB, sale un recuadro amarillo explicando qué instalar.
2. **Buscar instrumentos**: lista los recursos y los puertos COM con su descripción.
3. Marca **Modo simulado** en las dos tarjetas, cambia algún valor del componente (admite `1k`, `100n`,
   `2,2u`) y pulsa **Conectar**: el indicador pasa a azul «Simulado», sale la identificación
   `…SIMULADO…` y la barra inferior muestra el estado de los dos.
4. Escribe un valor que no sea un número (p. ej. `mil`) y pulsa Conectar: debe avisar y no conectar.
5. Sin modo simulado, pon un recurso que no existe (`COM99`) y conecta: debe salir un mensaje de
   error claro y la ventana debe seguir abierta.
6. **Ajustes**: cambia la carpeta de datos y las direcciones por defecto y pulsa Guardar. Cierra y
   vuelve a abrir la app: deben mantenerse. «Abrir carpeta» del fichero de configuración lleva a
   `%APPDATA%\TFG_Lockin_LCR`.
7. Cierra la app con un instrumento conectado: debe cerrarse sin quedarse colgada.

## En el laboratorio (con los instrumentos)

1. Abre la app con el `.bat` de arriba.
2. **Buscar instrumentos** (con ningún instrumento midiendo): deben aparecer `GPIB0::8::INSTR` y el
   del LCR (`GPIB0::4::INSTR` o `GPIB1::4::INSTR`, según el adaptador).
3. Elige cada recurso en su tarjeta y **Conectar**: indicador verde «Conectado», la identificación
   del instrumento y «Conexión: GPIB0::8::INSTR mediante NI-VISA» (o NI-488.2).
4. **Desconectar** y volver a conectar.
5. **Con el SR830 apagado** (o el cable suelto) pulsa Conectar: la ventana no debe congelarse
   (el indicador queda en «Conectando…» hasta el tiempo de espera, 10 s por defecto) y después sale
   un error claro.

Si algo falla, el detalle queda en `%APPDATA%\TFG_Lockin_LCR\registro.log`: pásame ese fichero.

# Plan de trabajo

## Decisiones (2 de diciembre de 2026)

| Tema | Decisión |
|---|---|
| Repositorio | `TFG\app_tfg` en el pendrive, con copia en GitHub (cuenta 7victor7305). El .exe se genera con GitHub Actions |
| Lock-in | Solo el modo de `medir_lockin.py` (el de `Abrir medidas Lock-in.bat`). Las familias antiguas (serie con entrada A y THRU, `lockin_comun`, Bode/I-V) quedan fuera |
| Comportamiento físico | Sin cambios en comandos, tiempos ni orden. `PHAS 0` y la corrección del LCR por GPIB, pendientes de probar con los instrumentos |
| Borrado automático de medidas anteriores | No existe en el modo elegido; no se implementa |
| Hub | Se traen `modelos.py` (electrodos interdigitados y dieléctrico) y `unidades.py` a Análisis. Sin Bibliografía |
| Instrumentos | SR830 y LCR en adaptadores GPIB distintos. PC del laboratorio con Windows 10 |
| Gráficas | matplotlib embebido en todas las pestañas: se reutiliza el código de dibujo existente, la exportación tiene calidad de publicación y el ritmo de datos (≤ ~10 puntos/s) no necesita pyqtgraph |
| CSV nuevos | Metadatos en líneas `# clave: valor` al principio, mismas columnas que los scripts actuales, `;` y punto decimal, UTF-8 con BOM. Se sigue escribiendo `_parametros.txt` para que los programas antiguos los lean |
| Configuración | `%APPDATA%\TFG_Lockin_LCR\config.json` |
| Dónde se guardan los datos (cambiado el 2 de diciembre al empezar la Fase 3) | En la carpeta TFG del pendrive, buscada sola en cualquier letra de unidad: `TFG\Lock IN\<circuito>\` o `TFG\LCR meter\<circuito>\`, con nombre `<circuito>_<valores nominales>.csv` (p. ej. `RC-serie_R1k_C100n.csv`; si existe, `_2`, `_3`...). Sin pendrive, `Documentos\TFG_datos\...` |
| Build | venv limpio con Python 3.11 de python.org (sin conda) y sin pandas (Excel con openpyxl) |
| Backend VISA | GPIB: NI-VISA o, si falta, `ni4882.dll` directo. Serie: NI-VISA o pyvisa-py + pyserial. Si no hay ninguno, mensaje claro con qué instalar |

## Fases (no se pasa de fase sin confirmación)

- [x] **Fase 0**: inventario, plan, estructura del proyecto y git.
- [ ] **Fase 1**: drivers del SR830 y del 7600 Plus (real y simulado, misma interfaz) y scripts de prueba por consola. *Prueba en el laboratorio: conexión real.*
  - [x] Drivers, simuladores, detección de backends y errores claros (99 tests; los comandos, atributos y pausas coinciden con los scripts originales).
  - [ ] Prueba con los instrumentos reales: [`docs/FASE1_PRUEBAS.md`](FASE1_PRUEBAS.md).
- [ ] **Fase 2**: esqueleto de la app; pestañas Conexión y Ajustes.
  - [x] Ventana con las cinco pestañas, Conexión (drivers, búsqueda, conexión real/simulada en segundo plano, estado e *IDN?) y Ajustes (carpeta de datos, instrumentos por defecto, `%APPDATA%\TFG_Lockin_LCR\config.json`). 142 tests.
  - [ ] Prueba del usuario: [`docs/FASE2_PRUEBAS.md`](FASE2_PRUEBAS.md).
- [ ] **Fase 3**: pestaña de medida del LCR.
  - [x] Pestaña con lo de `interfaz_lcr.py` (barrido en frecuencia o nivel, medida puntual, corrección, ajuste), iniciar/pausar/parar, gráfica en vivo, CSV punto a punto con metadatos, `_parametros.txt`, Excel y PNG. Carpetas por circuito en el pendrive. Mismos comandos que el original (comprobado por test). 173 tests.
  - [ ] Prueba del usuario: [`docs/FASE3_PRUEBAS.md`](FASE3_PRUEBAS.md).
- [ ] **Fase 4**: pestaña de medida del Lock-in.
  - [x] Pestaña con lo de `medir_lockin.py` (mismos comandos, esperas y orden; mismo CSV carácter a carácter y mismas claves del `_parametros.txt`, comprobado por test), iniciar/pausar/parar, gráficas en vivo, CSV punto a punto, carpetas por circuito en `TFG\Lock IN`. La conexión queda abierta entre barridos: cada barrido envía `OUTX`/`*IDN?` al empezar y `LOCL 0` al acabar, como al abrir/cerrar en el script. 189 tests.
  - [ ] Prueba del usuario: [`docs/FASE4_PRUEBAS.md`](FASE4_PRUEBAS.md).
  - [x] (3 de diciembre, v0.7.0) Tras la primera medida real: lectura de `SLVL?`, calibración con el circuito en corto (opcional, se puede medir aunque falle), indicador «poca caída de tensión» (distinto de la sobrecarga de `LIAS?`) y aviso si Rs y |Z| nominal difieren más de 100 veces. Única novedad en los comandos: la consulta `SLVL?` tras `SLVL`.
- [ ] **Fase 5**: pestaña de Análisis, con tests de regresión frente a los scripts antiguos.
  - [x] «Un barrido» (cálculos, gráficas y CSV de resultados idénticos a `analizar_csv_7600.py` con todas las medidas del pendrive, las de la app y el formato del 7600), «Comparar medidas» (superponer y exportar PNG/PDF/SVG) y «Electrodos interdigitados» (`modelos.py` del hub; `unidades.py` incluido). Botón «Analizar esta medida» en las pestañas de medida. 211 tests.
  - [ ] Prueba del usuario: [`docs/FASE5_PRUEBAS.md`](FASE5_PRUEBAS.md). Falta un CSV real del pendrive del 7600.
- [ ] **Fase 6**: PyInstaller `--onedir`, Inno Setup, GitHub Actions y prueba en Windows Sandbox.
  - [x] `.spec` versionado, entorno limpio con versiones fijadas (`requirements-build.txt`, PySide6-Essentials), autoprueba del .exe (`--autoprueba`), instalador por usuario con accesos y desinstalador, flujo de GitHub Actions (tests + .exe + autoprueba + instalador + .zip; Release con etiquetas). Evaluación de pyvisa-py en [`FASE6_EMPAQUETADO.md`](FASE6_EMPAQUETADO.md).
  - [ ] Prueba en Windows Sandbox (activado; falta reiniciar el PC) y en el PC del laboratorio.
- [ ] **Fase 7**: guía de uso e instalación para el laboratorio; publicación en GitHub Releases.

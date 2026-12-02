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
| Configuración | `%APPDATA%\TFG_Lockin_LCR\config.json`. Datos por defecto en `Documentos\TFG_datos` |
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
- [ ] **Fase 4**: pestaña de medida del Lock-in.
- [ ] **Fase 5**: pestaña de Análisis, con tests de regresión frente a los scripts antiguos.
- [ ] **Fase 6**: PyInstaller `--onedir`, Inno Setup, GitHub Actions y prueba en Windows Sandbox.
- [ ] **Fase 7**: guía de uso e instalación para el laboratorio; publicación en GitHub Releases.

# Fase 6 · Empaquetado: .exe, instalador y pruebas

## Qué se genera

| Fichero | Para qué |
|---|---|
| `Instalar_TFG_Lockin_LCR_<versión>.exe` | Instalador (Inno Setup). Es lo que se usa en el laboratorio |
| `TFG_Lockin_LCR_<versión>_portatil.zip` | La misma carpeta del programa sin instalar (solo desde GitHub) |
| `dist\TFG_Lockin_LCR\TFG_Lockin_LCR.exe` | El programa (PyInstaller `--onedir`: el .exe con sus librerías al lado) |
| `autoprueba.txt` | Informe de la autoprueba del .exe recién construido |

El instalador:
- instala para el usuario actual (`%LOCALAPPDATA%\Programs\TFG_Lockin_LCR`) **sin pedir permisos
  de administrador**; en el asistente se puede elegir «para todos los usuarios» (Archivos de programa);
- crea el acceso del menú Inicio, el del escritorio (opcional) y el desinstalador (también en
  «Aplicaciones» de Windows);
- al actualizar borra la versión anterior del programa, **nunca** los datos (pendrive / Documentos) ni
  la configuración (`%APPDATA%\TFG_Lockin_LCR`).

## Cómo se construye

**En GitHub (lo normal):** cada `git push` a `main` lanza «Construir el .exe» (pestaña *Actions* del
repositorio). Hace los tests, construye en un Windows limpio, ejecuta la autoprueba del .exe y deja el
instalador y el .zip en *Artifacts* de esa ejecución (30 días). También se puede lanzar a mano
(*Run workflow*). Con una etiqueta `vX.Y.Z` además publica una *Release* (Fase 7).

**En este PC:** `empaquetado\construir.bat`. Crea (la primera vez) el entorno limpio
`%LOCALAPPDATA%\venvs\tfg_build` con las versiones exactas de `requirements-build.txt` y deja todo en
`%LOCALAPPDATA%\tfg_build`. Necesita Python 3.11 de python.org e Inno Setup 6
(`winget install JRSoftware.InnoSetup`).

**Prueba en Windows Sandbox:** `python empaquetado\probar_en_sandbox.py` (con cualquier Python). Abre un
Windows limpio y desechable sin Python ni drivers, instala en silencio, comprueba los accesos
directos, ejecuta la autoprueba, desinstala y comprueba que no queda nada; el informe sale por pantalla.

## Autoprueba

`TFG_Lockin_LCR.exe --autoprueba [informe.txt]` abre la ventana y comprueba lo que suele romperse al
empaquetar: los drivers, el backend pyvisa-py, los puertos serie, scipy (ajuste y funciones elípticas),
un barrido simulado de cada instrumento con su CSV, el análisis y las figuras (Excel, PNG y PDF).
Escribe el informe (por defecto en el Escritorio), se cierra sola y no toca la configuración del
usuario. Sirve para comprobar el programa en el PC del laboratorio sin instrumentos.

## Drivers de los instrumentos: qué hace falta en cada PC

No van dentro del instalador: son de National Instruments y dependen del adaptador.

| Conexión | Qué instalar | Si falta |
|---|---|---|
| GPIB (NI GPIB-USB-HS) | **NI-488.2** (con él la app habla directamente con `ni4882.dll`) | La pestaña Conexión lo dice en un recuadro amarillo; se puede seguir en simulado o por RS-232 |
| GPIB, opcional | NI-VISA (si está, se usa primero) | Nada: basta NI-488.2 |
| RS-232 / USB-serie | El driver del adaptador USB-serie (si no es un COM de la placa) | La app usa pyvisa-py, que va incluido |

### Evaluación de pyvisa-py como respaldo

- **Puerto serie (RS-232 / USB-serie): sí.** pyvisa-py + pyserial van dentro del .exe y funcionan sin
  NI-VISA (comprobado en la autoprueba: lista los COM del PC). Es el respaldo para el LCR por RS-232.
- **GPIB: no sirve en Windows.** pyvisa-py solo habla GPIB con `linux-gpib` o con `gpib-ctypes`, y este
  último necesita igualmente la DLL de NI-488.2. Por eso el respaldo de GPIB es el acceso directo a
  `ni4882.dll` (el de `lcr7600.py`), que solo necesita NI-488.2 y no NI-VISA.
- **USB-TMC / TCP/IP:** no los usan estos instrumentos.

## Tamaño

Unos 200 MB instalado (el instalador comprimido, unos 60 MB). La mayor parte es Qt (PySide6-Essentials,
sin WebEngine), scipy y numpy. Se han quitado el OpenGL por software de Qt y sus traducciones salvo el
español.

## Qué falta comprobar a mano

1. **Windows Sandbox** (este PC): hay que reiniciar una vez para terminar de activarlo; después,
   `python empaquetado\probar_en_sandbox.py`.
2. **PC del laboratorio** (Windows 10, con NI-488.2): instalar con `Instalar_TFG_Lockin_LCR_<v>.exe`,
   abrir desde el acceso del escritorio, ejecutar la autoprueba y repetir las pruebas de las fases 2–5
   con los instrumentos de verdad.
3. **Antivirus del laboratorio:** los .exe sin firmar de PyInstaller a veces los marca SmartScreen
   («Windows protegió su PC» → «Más información» → «Ejecutar de todas formas»). Se ha desactivado UPX
   para reducir los falsos positivos.

## Publicar una versión (web de descarga)

Web: **https://7victor7305.github.io/tfg-lockin-lcr/** (carpeta `web/`, la publica
`.github/workflows/web.yml`). La página lee las versiones con la API de GitHub y su botón apunta a
`releases/latest/download/Instalar_TFG_Lockin_LCR.exe`, así que no hay que tocarla al sacar una versión.

Para publicar la versión X.Y.Z: subir `__version__` en `src/tfg_app/__init__.py`, hacer commit y

    git tag vX.Y.Z
    git push origin vX.Y.Z

GitHub Actions construye, prueba y crea la *Release* con `Instalar_TFG_Lockin_LCR.exe` y
`TFG_Lockin_LCR_portatil.zip`; a partir de ese momento la web descarga esa versión.

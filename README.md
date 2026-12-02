# TFG · Transporte electrónico en películas delgadas (Lock-in SR830 + LCR IET 7600 Plus)

Aplicación de escritorio para Windows que reúne en un solo programa las medidas con el
amplificador **Lock-in Stanford Research SR830** y el **medidor LCR IET 7600 Plus**, y el
análisis de los CSV resultantes.

Trabajo Fin de Grado en Física — Universidad de Alicante.
Título: «Estudio del transporte electrónico en películas delgadas mediante espectroscopía Lock-in
y medidas RLC». Tutor: Carlos Sabater Piqueres.

> **Estado:** en desarrollo (Fase 5: las cinco pestañas hechas; falta empaquetar el .exe).
> Las medidas se guardan en la carpeta TFG del pendrive: `TFG\LCR meter\<circuito>\<circuito>_<valores>.csv`
> (y `TFG\Lock IN\...` para el Lock-in).
> El plan por fases está en [`docs/PLAN.md`](docs/PLAN.md) y el inventario del código de partida
> en [`docs/INVENTARIO.md`](docs/INVENTARIO.md).

## Instalar

**Web de descarga: https://7victor7305.github.io/tfg-lockin-lcr/** (o la última
[Release](https://github.com/7victor7305/tfg-lockin-lcr/releases/latest)).

Descarga `Instalar_TFG_Lockin_LCR.exe` y ejecútalo: no necesita Python ni permisos de administrador.
Crea los accesos del menú Inicio y del escritorio y se desinstala desde «Aplicaciones» de Windows.
Para comprobar que funciona sin instrumentos: `TFG_Lockin_LCR.exe --autoprueba` (deja un informe en el
Escritorio). Detalles en [`docs/FASE6_EMPAQUETADO.md`](docs/FASE6_EMPAQUETADO.md).

## Estructura

```
src/tfg_app/
    instrumentos/   drivers del SR830 y del 7600 Plus (real y simulado, misma interfaz)
    medidas/        bucles de medida (sin interfaz gráfica) y escritura de CSV
    analisis/       lectura de CSV, ajustes, modelos y figuras
    ui/             pestañas de la interfaz (PySide6)
pruebas/            scripts de prueba por consola y tests
empaquetado/        PyInstaller (.spec) e instalador (Inno Setup)
docs/               inventario, plan y guías
```

## Desarrollo

Requisitos: Python 3.11 (de python.org).

```
py -3.11 -m venv %LOCALAPPDATA%\venvs\tfg_app
%LOCALAPPDATA%\venvs\tfg_app\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
```

El entorno virtual se crea **fuera** del pendrive (es más rápido y no depende de la letra de unidad).

Para abrir la app desde el código: `Abrir app (desarrollo).bat`. Tests: `python -m pytest pruebas`.

Construir el .exe y el instalador en este PC: `empaquetado\construir.bat` (entorno limpio con
`requirements-build.txt`; necesita Inno Setup 6). Probarlo en Windows Sandbox:
`python empaquetado\probar_en_sandbox.py`.

## Drivers de los instrumentos

No van dentro del programa; se instalan aparte en cada PC:

- **GPIB** (adaptador NI GPIB-USB-HS): NI-488.2 (y opcionalmente NI-VISA).
- **RS-232 / USB-serie**: el driver del adaptador USB-serie.

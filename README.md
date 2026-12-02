# TFG · Transporte electrónico en películas delgadas (Lock-in SR830 + LCR IET 7600 Plus)

Aplicación de escritorio para Windows que reúne en un solo programa las medidas con el
amplificador **Lock-in Stanford Research SR830** y el **medidor LCR IET 7600 Plus**, y el
análisis de los CSV resultantes.

Trabajo Fin de Grado en Física — Universidad de Alicante.
Título: «Estudio del transporte electrónico en películas delgadas mediante espectroscopía Lock-in
y medidas RLC». Tutor: Carlos Sabater Piqueres.

> **Estado:** en desarrollo (Fase 4: pestañas Conexión, Medida Lock-in, Medida LCR y Ajustes).
> Las medidas se guardan en la carpeta TFG del pendrive: `TFG\LCR meter\<circuito>\<circuito>_<valores>.csv`
> (y `TFG\Lock IN\...` para el Lock-in).
> El plan por fases está en [`docs/PLAN.md`](docs/PLAN.md) y el inventario del código de partida
> en [`docs/INVENTARIO.md`](docs/INVENTARIO.md).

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

## Drivers de los instrumentos

No van dentro del programa; se instalan aparte en cada PC:

- **GPIB** (adaptador NI GPIB-USB-HS): NI-488.2 (y opcionalmente NI-VISA).
- **RS-232 / USB-serie**: el driver del adaptador USB-serie.

; Instalador de la app del TFG (Inno Setup 6).
;
;   ISCC /DVersion=0.6.0 /DOrigen=<carpeta dist\TFG_Lockin_LCR> /DSalida=<carpeta> instalador.iss
;
; Lo ejecuta empaquetado/construir.py. Instala la carpeta de PyInstaller (--onedir), crea los accesos
; directos del menú Inicio y (opcional) del escritorio, y registra el desinstalador.
; Por defecto se instala solo para el usuario actual (no pide permisos de administrador); en el
; asistente se puede elegir instalar para todos los usuarios.

#ifndef Version
  #define Version "0.0.0"
#endif
#ifndef Origen
  #define Origen "..\dist\TFG_Lockin_LCR"
#endif
#ifndef Salida
  #define Salida "salida"
#endif

#define Nombre "TFG Lock-in y LCR"
#define Exe "TFG_Lockin_LCR.exe"

[Setup]
; AppId fijo: identifica la app para las actualizaciones y la desinstalación (no cambiarlo)
AppId={{6B1E2A8C-3F4D-4E7A-9C51-2D8B7A0F4E13}
AppName={#Nombre}
AppVersion={#Version}
AppVerName={#Nombre} {#Version}
AppPublisher=TFG de Física - Universidad de Alicante
AppPublisherURL=https://github.com/7victor7305/tfg-lockin-lcr
DefaultDirName={autopf}\TFG_Lockin_LCR
DefaultGroupName={#Nombre}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Salida}
OutputBaseFilename=Instalar_TFG_Lockin_LCR_{#Version}
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Nombre}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
VersionInfoVersion={#Version}

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
; al actualizar se borra la versión anterior del programa (nunca los datos ni la configuración,
; que están en el pendrive / Documentos y en %APPDATA%)
Source: "{#Origen}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\{#Nombre}"; Filename: "{app}\{#Exe}"
Name: "{group}\Desinstalar {#Nombre}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#Nombre}"; Filename: "{app}\{#Exe}"; Tasks: escritorio

[Run]
Filename: "{app}\{#Exe}"; Description: "Abrir {#Nombre}"; Flags: nowait postinstall skipifsilent

[Messages]
es.WelcomeLabel2=Se instalará [name/ver] en este ordenador.%n%nLos drivers de los instrumentos se instalan aparte: NI-488.2 para el adaptador GPIB (y, si se quiere, NI-VISA). Sin ellos el programa funciona en modo simulado y con el puerto serie.

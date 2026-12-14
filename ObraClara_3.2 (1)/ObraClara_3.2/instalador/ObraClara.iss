; Script de Inno Setup para ObraClara  (se compila con instalador\construir.bat)
#ifndef MyVersion
  #define MyVersion "3.1"
#endif
#define MyAppName "ObraClara"
#define MyPublisher "Tu Empresa S.A. de C.V."
#define MyURL "https://www.tuempresa.com/obraclara"

[Setup]
AppId={{8F3C2B1A-6D4E-4B7A-9C55-0A1E2D3F4B6C}
AppName={#MyAppName}
AppVersion={#MyVersion}
AppPublisher={#MyPublisher}
AppPublisherURL={#MyURL}
AppSupportURL={#MyURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputDir=salida
OutputBaseFilename=ObraClara-Setup-{#MyVersion}
SetupIconFile=..\assets\icono.ico
UninstallDisplayIcon={app}\ObraClara.exe
UninstallDisplayName={#MyAppName} {#MyVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible
; LicenseFile=..\EULA.txt     <- (opcional) pon aquí tu contrato revisado por un abogado

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"
Name: "asociarlic"; Description: "Abrir los archivos de licencia (.lic) con ObraClara"; GroupDescription: "Archivos:"

[Files]
Source: "..\dist\ObraClara\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\ObraClara.exe"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\ObraClara.exe"; Tasks: desktopicon

[Registry]
; Doble clic en un .lic abre ObraClara y activa la licencia
Root: HKA; Subkey: "Software\Classes\.lic"; ValueType: string; ValueData: "ObraClara.Licencia"; Flags: uninsdeletevalue; Tasks: asociarlic
Root: HKA; Subkey: "Software\Classes\ObraClara.Licencia"; ValueType: string; ValueData: "Licencia de ObraClara"; Flags: uninsdeletekey; Tasks: asociarlic
Root: HKA; Subkey: "Software\Classes\ObraClara.Licencia\DefaultIcon"; ValueType: string; ValueData: "{app}\ObraClara.exe,0"; Tasks: asociarlic
Root: HKA; Subkey: "Software\Classes\ObraClara.Licencia\shell\open\command"; ValueType: string; ValueData: """{app}\ObraClara.exe"" ""%1"""; Tasks: asociarlic

[Run]
Filename: "{app}\ObraClara.exe"; Description: "Abrir {#MyAppName} ahora"; Flags: nowait postinstall skipifsilent

; Nota: los datos del cliente viven en %LOCALAPPDATA%\ObraClara y NO se borran al desinstalar
; (así no se pierde información por accidente).

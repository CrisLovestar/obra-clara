@echo off
REM ============================================================================
REM  Construye ObraClara.exe y el instalador (Setup).  Ejecutar desde la carpeta
REM  del proyecto:   instalador\construir.bat
REM
REM  Requisitos (una sola vez):
REM    pip install -r requirements.txt pyinstaller
REM    Inno Setup 6 (gratis): https://jrsoftware.org/isinfo.php
REM
REM  Firma de código (opcional, recomendado para vender): define antes de ejecutar
REM    set CERT_PFX=C:\ruta\certificado.pfx
REM    set CERT_PASS=tu_contraseña
REM  y se firmará el .exe y el instalador (necesita signtool del Windows SDK).
REM ============================================================================
setlocal
cd /d "%~dp0\.."

for /f %%v in ('python -c "from obraclara_app.config import VERSION; print(VERSION)"') do set VERSION=%%v
echo Construyendo ObraClara %VERSION% ...

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

REM --- 1) Ejecutable (carpeta dist\ObraClara)  [la clave PRIVADA nunca se incluye]
python -m PyInstaller --noconfirm --clean --windowed --name ObraClara ^
  --icon assets\icono.ico --add-data "assets;assets" obraclara.py
if errorlevel 1 goto error

if defined CERT_PFX (
  echo Firmando ObraClara.exe ...
  signtool sign /f "%CERT_PFX%" /p "%CERT_PASS%" /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 dist\ObraClara\ObraClara.exe
  if errorlevel 1 goto error
)

REM --- 2) Instalador (Inno Setup)
set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (
  echo No se encontro Inno Setup 6. Instalalo y vuelve a ejecutar. El .exe ya quedo en dist\ObraClara
  goto fin
)
%ISCC% /DMyVersion=%VERSION% instalador\ObraClara.iss
if errorlevel 1 goto error

if defined CERT_PFX (
  echo Firmando el instalador ...
  signtool sign /f "%CERT_PFX%" /p "%CERT_PASS%" /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 instalador\salida\ObraClara-Setup-%VERSION%.exe
)
echo.
echo LISTO: instalador\salida\ObraClara-Setup-%VERSION%.exe
goto fin

:error
echo.
echo *** Hubo un error. Revisa los mensajes de arriba. ***
exit /b 1
:fin
endlocal

# ObraClara 3.2 — Control de obra

Presupuesto, avance, gastos y tiempo de varias obras, con usuarios y permisos, bitácora de auditoría, licencias y reportes listos para presentar.

## 1. Cómo correrlo (modo desarrollo)

```
pip install -r requirements.txt
python obraclara.py
```

En el primer arranque: aceptas el contrato, creas la cuenta del Administrador y el asistente te guía. Los datos se guardan junto al proyecto (`obraclara_datos.db`).

## Novedades de la 3.2

- **Logo e icono nuevos** y arreglo del icono de Python: la ventana y la barra de tareas muestran el de ObraClara. Pantalla de bienvenida (splash).
- **Bitácora de obra**, **estimaciones** (anticipo, retención e IVA), **evidencias** (fotos y archivos) y **flujo mensual**. Salieron de revisar apps parecidas (Neodata, Opus, Procore, Buildertrend).
- Revisión de integridad de la base al abrir y *Ayuda > Copiar información de diagnóstico* para soporte.
- `ObraClara.pyw` abre la app sin ventana negra; `crear_acceso_directo.vbs` crea el acceso directo con icono en el Escritorio.
- Tus datos de la 3.1 se actualizan solos al abrir la 3.2.

## 2. Estructura

| Ruta | Qué es |
|---|---|
| `obraclara.py` | Punto de entrada (aquí se activa la nitidez en pantallas HD). |
| `obraclara_app/config.py` | Constantes, temas, roles, **planes y datos de tu empresa** (edítalo). |
| `obraclara_app/datos.py` | Base de datos SQLite, migración y consultas. |
| `obraclara_app/calculos.py` | Presupuesto, proyección, semáforo, tiempos y portafolio. |
| `obraclara_app/licencia.py` | Licencias firmadas, prueba gratuita y modo solo lectura. |
| `obraclara_app/informes.py` | Informe ejecutivo e informe para cliente (HTML/PDF). |
| `obraclara_app/legal.py` | Contrato (EULA), privacidad y soporte — **borradores**. |
| `obraclara_app/actualizaciones.py` | Chequeo de versión (opcional). |
| `obraclara_app/widgets.py` | Formularios, ayudas emergentes, asistente, ventana de licencia. |
| `obraclara_app/app.py` | Ventana principal. |
| `assets/` | Icono de la app y logo de demostración. |
| `instalador/` | `construir.bat` (PyInstaller + Inno Setup) y `ObraClara.iss`. |
| `herramientas_vendedor/` | **PRIVADO**: generar claves y emitir licencias. No lo entregues a clientes. |
| `pruebas_obraclara.py` | 39 pruebas automáticas. |

## 3. Pruebas

```
python -m unittest pruebas_obraclara -v
```

## 4. Antes de vender: personaliza (5 minutos)

1. En `obraclara_app/config.py` cambia `EMPRESA_VENDEDORA`, `SOPORTE_EMAIL`, `SITIO_WEB` y, si lo usarás, `URL_ACTUALIZACIONES`.
2. Cambia el nombre de tu empresa y el sitio en `instalador/ObraClara.iss` (`MyPublisher`, `MyURL`).
3. **Genera TUS claves de licencia** (la demo incluida es solo de prueba):
   ```
   cd herramientas_vendedor
   python generar_claves.py --forzar
   ```
   Guarda `clave_privada.txt` en un lugar seguro (nunca en el instalador ni en internet).
4. Pide a un abogado que revise `legal.py` (contrato y privacidad).
5. Reemplaza `assets/icono.png` y `assets/icono.ico` si quieres tu propia marca.

## 5. Licencias

| Plan | Obras | Usuarios |
|---|---|---|
| Prueba gratuita (30 días) | 5 | 5 |
| Basic | 1 | 1 |
| Pro | 5 | 5 |
| Enterprise | sin límite | sin límite |

Flujo de venta (funciona **sin internet**):

1. El cliente instala y prueba 30 días. Al vencer, la app queda en **solo lectura** (puede consultar y exportar, no registrar).
2. Para comprar, abre *Ayuda > Licencia* y te manda su **código de equipo** (solo si quieres atar la licencia a su PC).
3. Tú emites la licencia:
   ```
   python emitir_licencia.py --cliente "Constructora Norte" --plan pro --vence 2027-12-31 --salida norte.lic
   ```
   (agrega `--maquina XXXX-XXXX-XXXX-XXXX` para atarla a un equipo).
4. El cliente pega la clave o abre el archivo `.lic` (doble clic si aceptó la asociación al instalar).

Límites honestos: un usuario muy técnico con el código fuente podría saltarse las comprobaciones; esto protege contra el uso casual, no contra un atacante decidido. Para blindaje fuerte se usa un servidor de licencias.

## 6. Crear el instalador (Windows)

1. `pip install -r requirements.txt pyinstaller`
2. Instala **Inno Setup 6** (gratis).
3. `instalador\construir.bat`
4. Resultado: `instalador\salida\ObraClara-Setup-3.2.exe` (icono, acceso directo, desinstalador, asociación de `.lic`).

Los datos del cliente quedan en `%LOCALAPPDATA%\ObraClara` y **no se borran** al desinstalar. Si dejas un archivo `portable.txt` junto al `.exe`, usa su propia carpeta (modo portable).

**Firma de código:** para que Windows no marque el instalador como sospechoso necesitas un certificado de firma de código (se compra, ~ cientos de dólares al año). `construir.bat` ya firma automáticamente si defines `CERT_PFX` y `CERT_PASS`.

## 7. Actualizaciones

Si publicas un archivo `version.json` como este y pones su dirección en *Administración > Ajustes*:

```json
{"version": "3.2", "url": "https://tuempresa.com/descargas", "notas": "Qué trae"}
```

la app avisa al abrir si hay una versión nueva. No instala nada sola: abre la página de descarga.

## 8. Lo que todavía NO hace (fase siguiente)

- Varios usuarios editando a la vez por red (necesita servidor + base PostgreSQL + versión web).
- Cifrado de la base de datos (SQLCipher) y contraseña maestra.
- Alertas por correo o WhatsApp, integraciones (CONTPAQi, SAP), versión móvil.
- Flujo de aprobación de varios niveles, multi-idioma y multimoneda.
- Reporte automático de errores (hoy se guardan en `obraclara.log`).

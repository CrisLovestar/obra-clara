"""Textos legales dentro de la app.

IMPORTANTE: son BORRADORES de referencia. Antes de vender el software, un abogado debe
revisarlos y adaptarlos a tu empresa (razón social, domicilio, jurisdicción, precios).
"""
from .config import APP, EMPRESA_VENDEDORA, SITIO_WEB, SOPORTE_EMAIL, VERSION

VERSION_TERMINOS = "2026-12"      # cambia cuando cambies los textos: la app vuelve a pedir aceptación

AVISO_BORRADOR = ("[BORRADOR — debe ser revisado por un abogado antes de comercializar el software]\n\n")


def texto_eula() -> str:
    return AVISO_BORRADOR + f"""CONTRATO DE LICENCIA DE USUARIO FINAL (EULA) — {APP} {VERSION}

Este contrato es entre {EMPRESA_VENDEDORA} ("el Licenciante") y la persona o empresa que instala o usa el software ("el Licenciatario").

1. LICENCIA. El Licenciante otorga una licencia limitada, no exclusiva e intransferible para usar {APP} conforme al plan contratado (Basic, Pro o Enterprise) y dentro de sus límites de obras y usuarios. Durante la prueba gratuita el uso es temporal y con fines de evaluación.

2. RESTRICCIONES. No se permite copiar el software para terceros, venderlo, sublicenciarlo, descompilarlo, eludir los mecanismos de licencia ni retirar avisos de propiedad.

3. PROPIEDAD. El software, su diseño y su documentación son propiedad del Licenciante. Los datos capturados (obras, costos, usuarios) son y seguirán siendo del Licenciatario.

4. DATOS Y RESPALDOS. Los datos se guardan localmente en el equipo del Licenciatario. El Licenciatario es responsable de mantener respaldos adicionales y de proteger el acceso a su equipo y a las contraseñas.

5. VIGENCIA Y VENCIMIENTO. Al vencer la licencia o la prueba, el software pasa a modo de solo lectura: el Licenciatario conserva acceso para consultar y exportar su información.

6. SOPORTE Y ACTUALIZACIONES. El soporte y las actualizaciones se ofrecen según el plan contratado, por correo a {SOPORTE_EMAIL}.

7. GARANTÍA LIMITADA. El software se entrega "tal cual". Las proyecciones, semáforos e indicadores son herramientas de apoyo y no sustituyen el criterio profesional del Licenciatario ni la contabilidad oficial.

8. LIMITACIÓN DE RESPONSABILIDAD. En la medida permitida por la ley, el Licenciante no responde por daños indirectos, pérdida de utilidades o de datos, y su responsabilidad total no excederá lo pagado por la licencia en los últimos 12 meses.

9. TERMINACIÓN. El Licenciante puede terminar la licencia si se incumple este contrato.

10. LEY APLICABLE. Este contrato se rige por las leyes de México. Para su interpretación las partes se someten a los tribunales competentes de [CIUDAD, ESTADO].

Al marcar "Acepto" confirmas que leíste y aceptas estos términos.
"""


def texto_privacidad() -> str:
    return AVISO_BORRADOR + f"""AVISO DE PRIVACIDAD — {APP} {VERSION}

Responsable: {EMPRESA_VENDEDORA}. Contacto: {SOPORTE_EMAIL}.

QUÉ DATOS MANEJA LA APLICACIÓN
- Datos de acceso de los usuarios (usuario, nombre, rol y contraseña protegida con hash).
- Datos de obras que el propio cliente captura: conceptos, costos, avances, proveedores, folios, nombres de clientes y responsables.
- Una bitácora de actividad (quién hizo qué y cuándo).

DÓNDE SE GUARDAN
Todo se almacena únicamente en el equipo del Licenciatario (archivo de base de datos local). {APP} no envía esta información a servidores del Licenciante.

CONEXIONES A INTERNET
La única conexión opcional es el chequeo de nuevas versiones, que consulta una dirección configurada y no envía datos de tus obras.

DERECHOS
Como los datos residen en tu equipo, tú los controlas: puedes consultarlos, corregirlos, exportarlos o eliminarlos desde la aplicación. Para dudas sobre este aviso escribe a {SOPORTE_EMAIL}.

CAMBIOS AL AVISO
Si este aviso cambia, la aplicación te lo mostrará en una próxima versión.
"""


def texto_soporte() -> str:
    return (f"Soporte técnico de {APP}\n\n"
            f"Correo:  {SOPORTE_EMAIL}\nSitio:   {SITIO_WEB}\n\n"
            "Al escribir, incluye:\n"
            "  - La versión de la aplicación (menú Ayuda > Acerca de).\n"
            "  - Qué estabas haciendo y qué mensaje apareció.\n"
            "  - El archivo obraclara.log (está en la carpeta de datos de la aplicación).\n\n"
            "Horario de atención: [DEFINIR, ej. lunes a viernes 9:00–18:00].")

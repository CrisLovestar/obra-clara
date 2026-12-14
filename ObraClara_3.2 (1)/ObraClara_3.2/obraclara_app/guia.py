"""Contenido de la guía (pestaña Guía y hoja de Excel)."""
from .config import DIAS_PRUEBA, PLAN_PRUEBA, PLANES, SOPORTE_EMAIL, UMBRAL


# ----------------------------------------------------------------------------
# GUÍA (pestaña "Guía" y hoja de Excel)
# ----------------------------------------------------------------------------
def guia():
    v, a = f"{UMBRAL['verde']:.0%}", f"{UMBRAL['amarillo']:.0%}"
    return [
        ("PRIMEROS PASOS", "Inicio de sesión",
         "Cada persona entra con su usuario y contraseña. La primera vez se crea el Administrador."),
        ("PRIMEROS PASOS", "Obras (proyectos)",
         "Puedes manejar varias obras. El selector de arriba cambia de obra; la pestaña Portafolio "
         "compara todas."),
        ("PRIMEROS PASOS", "Flujo recomendado",
         "1) Datos de la obra  2) Importar o capturar conceptos  3) Registrar avances y gastos  "
         "4) Revisar Resumen y Gráficas  5) Emitir informe ejecutivo."),
        ("PRIMEROS PASOS", "Asistente de primer uso",
         "Al abrir por primera vez, el asistente de 4 pasos te pide empresa y moneda, tu primera obra y "
         "cómo quieres empezar. Se repite desde Ayuda > Asistente de primer uso."),
        ("PRIMEROS PASOS", "Ayudas emergentes",
         "Deja el cursor sobre las tarjetas, botones y campos para ver una explicación corta."),

        ("LICENCIA Y PRUEBA", "Prueba gratuita",
         f"{DIAS_PRUEBA} días con las funciones del plan {PLANES[PLAN_PRUEBA]['nombre']}. "
         "Los días restantes se ven en la barra lateral."),
        ("LICENCIA Y PRUEBA", "Planes",
         " · ".join(f"{p['nombre']}: " + ("sin límite de obras y usuarios" if p["max_obras"] is None else
                    f"{p['max_obras']} obra(s) y {p['max_usuarios']} usuario(s)") for p in PLANES.values())),
        ("LICENCIA Y PRUEBA", "Activar una licencia",
         "Ayuda > Licencia: pega la clave o carga el archivo .lic que te entregó tu proveedor. "
         "Funciona sin internet. Si tu licencia es por equipo, envía el 'código de este equipo'."),
        ("LICENCIA Y PRUEBA", "Cuando vence",
         "La app pasa a SOLO LECTURA: puedes consultar y exportar tus datos, pero no registrar "
         "información nueva hasta renovar."),

        ("OBRA DÍA A DÍA", "Bitácora",
         "Registro cronológico de la obra: fecha, tipo de nota (avance, incidencia, visita...), clima, "
         "personal y descripción. Las últimas notas salen en el informe ejecutivo."),
        ("OBRA DÍA A DÍA", "Estimaciones",
         "Cobros por avance: toma lo ejecutado hasta la fecha de corte, resta lo ya estimado, descuenta la "
         "amortización del anticipo y la retención, y suma el IVA. Los porcentajes se definen en Datos de la "
         "obra. Es un cálculo simplificado: valídalo con tu contador."),
        ("OBRA DÍA A DÍA", "Evidencias",
         "Adjunta fotos o archivos (JPG, PNG, PDF...) a la obra o a un concepto. Se copian a la carpeta "
         "'adjuntos'; doble clic para abrirlos. Respáldala junto con la base de datos."),
        ("OBRA DÍA A DÍA", "Flujo mensual",
         "En Gráficas: valor construido contra gastado mes por mes."),

        ("MARCA E INFORMES", "Logo de la empresa",
         "Administración > Logo de la empresa (PNG o GIF). Sale en la pantalla principal y en los informes."),
        ("MARCA E INFORMES", "Informe para cliente",
         "Archivo > Informe para cliente: muestra avance, tiempo, importe ejecutado y cambios aprobados, "
         "SIN gastos, proveedores, proyección ni sobrecostos. Ideal para compartir con quien paga la obra."),

        ("AYUDA Y LEGAL", "Contrato, privacidad y soporte",
         f"Ayuda > Contrato de licencia, Aviso de privacidad y Soporte técnico ({SOPORTE_EMAIL})."),
        ("AYUDA Y LEGAL", "Actualizaciones",
         "Ayuda > Buscar actualizaciones avisa si hay una versión nueva (requiere que el Administrador "
         "configure la dirección en Ajustes)."),

        ("ROLES Y SEGURIDAD", "Administrador",
         "Todo: usuarios, ajustes, aprobar cambios, eliminar, auditoría y respaldos."),
        ("ROLES Y SEGURIDAD", "Editor / Residente",
         "Captura conceptos, avances y gastos, importa Excel y propone órdenes de cambio "
         "(quedan Pendientes hasta que un Administrador las apruebe)."),
        ("ROLES Y SEGURIDAD", "Solo lectura",
         "Consulta todo y exporta reportes, sin poder modificar nada."),
        ("ROLES Y SEGURIDAD", "Contraseñas",
         "Se guardan con PBKDF2-SHA256 y sal aleatoria (nunca en texto). Mínimo 8 caracteres."),
        ("ROLES Y SEGURIDAD", "Bitácora de auditoría",
         "Registra quién hizo qué y cuándo. Cada línea lleva un sello encadenado: si alguien "
         "altera la base de datos por fuera, la app avisa que la bitácora fue alterada."),

        ("TARJETAS DE ARRIBA", "Presupuesto",
         "Presupuesto vigente = Σ(cantidad × precio unitario) + órdenes de cambio aprobadas."),
        ("TARJETAS DE ARRIBA", "Gastado", "Suma de todos los gastos registrados."),
        ("TARJETAS DE ARRIBA", "Proyección final",
         "Costo final estimado si sigues al mismo ritmo: gastado ÷ avance, por concepto."),
        ("TARJETAS DE ARRIBA", "Desviación",
         "Proyección − Presupuesto. Rojo = sobrecosto, verde = ahorro."),
        ("TARJETAS DE ARRIBA", "Avance físico / financiero",
         "Físico: obra construida (ponderada por presupuesto). Financiero: gastado ÷ presupuesto."),
        ("TARJETAS DE ARRIBA", "Tiempo",
         "Porcentaje del plazo (inicio–fin) ya transcurrido."),
        ("TARJETAS DE ARRIBA", "Barra de aviso",
         "⚠ gasto más rápido que la construcción · ⏱ atraso vs calendario · 🚨 la proyección "
         "rebasa la reserva de contingencia. Incluye CPI y SPI."),

        ("SEMÁFORO", "Verde / Amarillo / Rojo",
         f"Verde: proyección hasta {v} sobre presupuesto. Amarillo: hasta {a}. Rojo: más de {a}. "
         "Gris: sin avance ni gasto. Los límites se cambian en Ajustes."),

        ("PORTAFOLIO", "Vista de todas las obras",
         "Presupuesto, gasto, proyección, avances y semáforo de cada obra. Doble clic abre la obra."),

        ("DATOS Y REGISTRO", "Importar Excel / plantilla",
         "5 columnas: Clave, Concepto, Unidad, Cantidad, Precio unitario. Reemplazar o agregar; "
         "respaldo automático antes de reemplazar."),
        ("DATOS Y REGISTRO", "Registrar avance / gasto",
         "Avance con fecha y nota. Gasto con tipo, proveedor, folio de factura, fecha y nota."),
        ("DATOS Y REGISTRO", "Órdenes de cambio",
         "Aditivas (+) o deductivas (−) a un concepto. Solo las Aprobadas modifican el presupuesto."),
        ("DATOS Y REGISTRO", "Contingencia",
         "Reserva (% del presupuesto) definida en Datos de la obra. La app avisa si la proyección "
         "la rebasa."),
        ("DATOS Y REGISTRO", "Deshacer último (Ctrl+Z)",
         "Quita el último avance o gasto registrado en la sesión."),

        ("REPORTES", "Informe ejecutivo",
         "Documento HTML con KPIs, semáforo, sobrecostos, capítulos, cambios y firmas. Se abre en "
         "el navegador y se guarda como PDF con Imprimir."),
        ("REPORTES", "Exportar Excel",
         "Libro con Resumen, Conceptos, Por capítulo, Cambios, Avances, Gastos y Guía."),
        ("REPORTES", "Copiar resumen / CSV / Respaldo",
         "Resumen en texto para WhatsApp o correo, tabla en CSV y copia completa de la base."),

        ("PESTAÑAS", "Resumen / Conceptos / Cambios / Gráficas / Historial",
         "Resumen: dona, avances, sobrecostos y capítulos. Conceptos: tabla con búsqueda y "
         "filtros. Cambios: órdenes de cambio. Gráficas: curva S, barras, gasto por tipo y por "
         "proveedor. Historial: cada avance y gasto."),

        ("ATAJOS", "Teclado",
         "Ctrl+N nuevo concepto · Ctrl+F buscar · Ctrl+E exportar Excel · Ctrl+Z deshacer · "
         "F5 actualizar."),

        ("GLOSARIO", "Valor ganado", "Presupuesto ya 'construido': Σ(presupuesto × avance)."),
        ("GLOSARIO", "CPI", "Valor ganado ÷ gastado. >1 rinde más de lo planeado; <1 se gasta de más."),
        ("GLOSARIO", "SPI", "Avance físico ÷ tiempo transcurrido. >1 adelantado; <1 atrasado."),
        ("GLOSARIO", "Curva S", "Gasto y valor construido acumulados en el tiempo."),
    ]

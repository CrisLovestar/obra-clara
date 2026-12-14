"""Constantes, temas, roles, planes y rutas de ObraClara (sin dependencias de Tkinter)."""
import logging
import os
import sys
from pathlib import Path

# ----------------------------------------------------------------------------
# CONFIGURACIÓN GENERAL
# ----------------------------------------------------------------------------
APP = "ObraClara"
VERSION = "3.2"
SCHEMA_VERSION = 4

# --- Dónde viven los datos --------------------------------------------------
# * Desarrollo (python obraclara.py): junto al script.
# * Instalado con el .exe: en %LOCALAPPDATA%\\ObraClara (Program Files no permite escribir).
# * Modo portable: si existe un archivo "portable.txt" junto al .exe, se usa esa carpeta.
FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    EXE_DIR = Path(sys.executable).resolve().parent
    if (EXE_DIR / "portable.txt").exists():
        BASE = EXE_DIR
    else:
        BASE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ObraClara"
    RECURSOS = Path(getattr(sys, "_MEIPASS", EXE_DIR)) / "assets"
else:
    BASE = Path(__file__).resolve().parent.parent
    RECURSOS = BASE / "assets"
try:
    BASE.mkdir(parents=True, exist_ok=True)
except OSError:
    pass
DB = BASE / "obraclara_datos.db"
RESPALDOS = BASE / "respaldos"
ADJUNTOS = BASE / "adjuntos"          # fotos y archivos de evidencia

try:
    logging.basicConfig(filename=BASE / "obraclara.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
except Exception:                     # carpeta de solo lectura, etc.
    logging.basicConfig(level=logging.WARNING)
LOG = logging.getLogger("obraclara")

# --- Datos comerciales (CÁMBIALOS por los de tu empresa) -----------------------
EMPRESA_VENDEDORA = "Tu Empresa S.A. de C.V."
SOPORTE_EMAIL = "soporte@tuempresa.com"
SITIO_WEB = "https://www.tuempresa.com/obraclara"
URL_ACTUALIZACIONES = ""      # ej. https://www.tuempresa.com/obraclara/version.json (vacío = sin chequeo)
DIAS_PRUEBA = 30

# --- Planes de licencia ------------------------------------------------------
# max_obras / max_usuarios: None = sin límite
PLANES = {
    "basic": {"nombre": "Basic", "max_obras": 1, "max_usuarios": 1},
    "pro": {"nombre": "Pro", "max_obras": 5, "max_usuarios": 5},
    "enterprise": {"nombre": "Enterprise", "max_obras": None, "max_usuarios": None},
}
PLAN_PRUEBA = "pro"           # durante la prueba se comporta como este plan

# En el Excel que importas, la 5ª columna es el PRECIO UNITARIO (True)
# o el PRESUPUESTO TOTAL del concepto (False).
PRECIO_ES_UNITARIO = True

# Valores que el administrador puede cambiar desde  Administración > Ajustes
UMBRAL = {"verde": 0.05, "amarillo": 0.15}   # semáforo: sobrecosto máximo permitido
MONEDA = {"simbolo": "$", "codigo": "MXN"}

TIPOS_GASTO = ["Materiales", "Mano de obra", "Subcontrato", "Maquinaria", "Otros"]
UNIDADES = ["m", "m2", "m3", "ml", "kg", "ton", "pza", "lote", "salida", "jor"]
ESTADOS_CAMBIO = ["Pendiente", "Aprobado", "Rechazado"]
TIPOS_BITACORA = ["Avance", "Incidencia", "Instrucción", "Visita", "Entrega de material",
                  "Seguridad", "Otro"]
CLIMAS = ["Soleado", "Nublado", "Lluvia", "Tormenta", "Viento fuerte"]
APP_ID = "TuEmpresa.ObraClara"      # identidad en la barra de tareas de Windows (para que no salga Python)

# ----------------------------------------------------------------------------
# ROLES Y PERMISOS
# ----------------------------------------------------------------------------
ROLES = {"admin": "Administrador", "editor": "Editor / Residente", "lector": "Solo lectura"}
P_LECTOR = {"ver", "exportar"}
P_EDITOR = P_LECTOR | {"registrar", "editar", "importar", "proponer"}
P_ADMIN = P_EDITOR | {"aprobar", "eliminar", "usuarios", "ajustes", "auditoria", "respaldar", "licencia"}
PERMISOS = {"lector": P_LECTOR, "editor": P_EDITOR, "admin": P_ADMIN}

# ----------------------------------------------------------------------------
# TEMAS (claro / oscuro)
# ----------------------------------------------------------------------------
CLARO = {
    "bg": "#f3f5f9", "side": "#1b2540", "side_hover": "#2c3b66", "card": "#ffffff",
    "texto": "#1f2937", "suave": "#6b7280", "acento": "#3b82f6", "naranja": "#f59e0b",
    "borde": "#e2e6ee", "enc": "#e8ecf5", "tab": "#e3e8f2",
    "bg_VERDE": "#dcf5e3", "bg_AMARILLO": "#fff4cc", "bg_ROJO": "#fde0e0",
    "bg_PENDIENTE": "#eef0f4",
    "ok": "#15803d", "ok_bg": "#dcf5e3", "mal": "#b91c1c", "mal_bg": "#fde0e0",
    "neutro_bg": "#e8ecf5",
}
OSCURO = {
    "bg": "#0f1524", "side": "#0a0f1c", "side_hover": "#1a2440", "card": "#1a2235",
    "texto": "#e5e9f2", "suave": "#98a2b8", "acento": "#60a5fa", "naranja": "#fbbf24",
    "borde": "#2a3550", "enc": "#243049", "tab": "#141c2e",
    "bg_VERDE": "#12372a", "bg_AMARILLO": "#3b3213", "bg_ROJO": "#431b1f",
    "bg_PENDIENTE": "#222b40",
    "ok": "#4ade80", "ok_bg": "#12372a", "mal": "#f87171", "mal_bg": "#431b1f",
    "neutro_bg": "#243049",
}
TEMAS = {"claro": CLARO, "oscuro": OSCURO}
C = dict(CLARO)   # tema activo

ESTADOS = {   # estado -> (texto, color fuerte)
    "VERDE": ("En presupuesto", "#16a34a"),
    "AMARILLO": ("Atención", "#d97706"),
    "ROJO": ("Sobrecosto", "#dc2626"),
    "PENDIENTE": ("Sin iniciar", "#6b7280"),
}
ORDEN_ESTADO = {"ROJO": 0, "AMARILLO": 1, "VERDE": 2, "PENDIENTE": 3}

ESC = [1.0]   # factor de escala de pantalla


def px(n):
    """Convierte píxeles 'de diseño' a píxeles reales según la pantalla."""
    return int(round(n * ESC[0]))


# Obra de ejemplo: clave, concepto, unidad, cantidad, precio unitario, avance, factor de gasto
EJEMPLO = [
    ("A01", "Trazo y nivelación", "m2", 320, 28, 1.0, 0.95),
    ("A02", "Excavación para cimentación", "m3", 150, 185, 1.0, 1.08),
    ("B01", "Cimbra en zapatas", "m2", 210, 240, 0.8, 1.20),
    ("B02", "Acero de refuerzo", "kg", 4800, 32, 0.6, 1.35),
    ("B03", "Concreto f'c=250 en cimentación", "m3", 75, 2450, 0.5, 1.0),
    ("C01", "Muro de block 15 cm", "m2", 420, 390, 0.25, 1.0),
    ("C02", "Castillos y cadenas", "ml", 380, 210, 0.10, 1.15),
    ("D01", "Instalación hidrosanitaria", "salida", 24, 1350, 0.0, 0.0),
    ("D02", "Instalación eléctrica", "salida", 36, 980, 0.0, 0.0),
    ("E01", "Acabados en pisos", "m2", 260, 520, 0.0, 0.0),
]
CAMBIOS_EJEMPLO = [
    ("B02", "Acero adicional por ajuste estructural", 18000, "Aprobado"),
    ("C01", "Muros adicionales en terraza", 12500, "Pendiente"),
    ("E01", "Cambio a piso más económico", -3000, "Aprobado"),
]
PROVEEDORES_EJEMPLO = {"Materiales": "Materiales del Norte S.A.",
                       "Mano de obra": "Cuadrilla Hernández",
                       "Subcontrato": "Subcontratos GM"}

"""Funciones de apoyo: formato de dinero, números, contraseñas."""
import hashlib
import hmac
import re
import secrets
from datetime import date

from .config import MONEDA


# ----------------------------------------------------------------------------
# UTILIDADES
# ----------------------------------------------------------------------------
def dinero(x):
    s = MONEDA["simbolo"]
    return f"-{s}{abs(x):,.2f}" if x < 0 else f"{s}{x:,.2f}"


def dinero_corto(x):
    s, a, sim = ("-" if x < 0 else ""), abs(x), MONEDA["simbolo"]
    if a >= 1e6:
        return f"{s}{sim}{a / 1e6:,.2f} M"
    if a >= 1e4:
        return f"{s}{sim}{a / 1e3:,.1f} k"
    return f"{s}{sim}{a:,.0f}"


def num(x):
    """Convierte 1234, '1,234.5' o '$1,234.5' a float."""
    if isinstance(x, (int, float)):
        return float(x)
    return float(re.sub(r"[^\d.\-]", "", str(x).replace(",", "")) or "x")


def recortar(texto, n):
    return texto if len(texto) <= n else texto[: n - 1] + "…"


def slug(texto):
    return re.sub(r"[^A-Za-z0-9]+", "_", texto).strip("_") or "obra"


def capitulo(clave):
    m = re.match(r"[A-Za-z]+", clave)
    return m.group(0).upper() if m else "General"


def acumular(filas):
    total, salida = 0.0, []
    for f, v in filas:
        total += v
        salida.append((date.fromisoformat(f), total))
    return salida


# --- contraseñas
ITER = 200_000


def hash_pw(password, sal=None):
    sal = sal or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sal, ITER)
    return sal.hex(), h.hex()


def verificar_pw(password, sal_hex, hash_hex):
    h = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(sal_hex), ITER)
    return hmac.compare_digest(h.hex(), hash_hex)

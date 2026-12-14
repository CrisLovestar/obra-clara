"""
Licencias y periodo de prueba.

* La licencia es un texto firmado con Ed25519 (clave privada: solo el vendedor).
  La app solo trae la clave PÚBLICA, así que nadie puede fabricar licencias con el .exe.
* Funciona SIN internet: el cliente manda su "código de equipo" y el vendedor le devuelve
  una licencia (texto o archivo .lic).
* Si la licencia o la prueba vencen, la app pasa a modo SOLO LECTURA: el cliente sigue
  pudiendo consultar y exportar sus datos, pero no registrar nada nuevo.
* Esto desalienta el uso sin pagar; no es infalible (un usuario experto con el código
  fuente podría saltarlo). Para blindaje fuerte se usa servidor de licencias.
"""
import base64
import hashlib
import json
import os
import platform
import uuid
from datetime import date, datetime
from pathlib import Path

from .clave_publica import CLAVE_PUBLICA_B64
from .config import DIAS_PRUEBA, LOG, PLAN_PRUEBA, PLANES

PREFIJO = "OC1"


class LicenciaInvalida(Exception):
    """La licencia no se pudo leer, no está firmada por el vendedor o no aplica a este equipo."""


def b64e(datos: bytes) -> str:
    return base64.urlsafe_b64encode(datos).decode().rstrip("=")


def b64d(texto: str) -> bytes:
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


def codigo_maquina() -> str:
    """Código corto y estable del equipo (para licencias atadas a una computadora)."""
    crudo = f"{uuid.getnode()}|{platform.node()}|{platform.system()}"
    h = hashlib.sha256(crudo.encode()).hexdigest().upper()[:16]
    return "-".join(h[i:i + 4] for i in range(0, 16, 4))


def _verificar_firma(mensaje: bytes, firma: bytes, clave_pub_b64: str) -> bool:
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as e:
        raise LicenciaInvalida("Falta la librería 'cryptography'. Instálala con: "
                               "pip install cryptography") from e
    publica = Ed25519PublicKey.from_public_bytes(b64d(clave_pub_b64))
    try:
        publica.verify(firma, mensaje)
        return True
    except InvalidSignature:
        return False


def leer_licencia(texto: str, clave_pub_b64: str = CLAVE_PUBLICA_B64, maquina: str = None) -> dict:
    """Valida la firma y devuelve los datos de la licencia. Lanza LicenciaInvalida si falla."""
    t = "".join((texto or "").split())
    if not t.startswith(PREFIJO + "-") or t.count(".") != 1:
        raise LicenciaInvalida("El texto no tiene el formato de una licencia de ObraClara.")
    try:
        cuerpo, firma = t[len(PREFIJO) + 1:].split(".")
        payload, sig = b64d(cuerpo), b64d(firma)
    except Exception as e:
        raise LicenciaInvalida("La licencia está incompleta o dañada.") from e
    if not _verificar_firma(payload, sig, clave_pub_b64):
        raise LicenciaInvalida("La firma de la licencia no es válida (texto alterado o de otro vendedor).")
    try:
        datos = json.loads(payload.decode("utf-8"))
        date.fromisoformat(datos["vence"])
    except Exception as e:
        raise LicenciaInvalida("La licencia no tiene datos válidos.") from e
    if datos.get("plan") not in PLANES:
        raise LicenciaInvalida("La licencia indica un plan desconocido.")
    atada = datos.get("maquina") or ""
    if atada and atada != (maquina or codigo_maquina()):
        raise LicenciaInvalida("Esta licencia fue emitida para otro equipo.")
    return datos


# ---------------------------------------------------------------- prueba gratuita
def _archivo_marca() -> Path:
    base = os.environ.get("APPDATA") or os.environ.get("XDG_DATA_HOME") or str(Path.home())
    return Path(base) / "ObraClara" / "prueba.json"


def control_prueba(inicio_bd: str, ultimo_bd: str, hoy: date = None, archivo: Path = None) -> dict:
    """Lleva la fecha de inicio de la prueba en DOS lugares (base de datos y un archivo
    fuera de ella) y se queda con la más antigua; así borrar la base no reinicia la prueba.
    Si el reloj se atrasó respecto a la última ejecución, se usa la fecha más reciente vista."""
    hoy = hoy or date.today()
    archivo = Path(archivo) if archivo else _archivo_marca()

    def f(x):
        try:
            return date.fromisoformat(x)
        except (TypeError, ValueError):
            return None

    marca = {}
    try:
        marca = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    inicios = [d for d in (f(inicio_bd), f(marca.get("inicio"))) if d]
    ultimos = [d for d in (f(ultimo_bd), f(marca.get("ultimo"))) if d]
    inicio = min(inicios) if inicios else hoy
    ultimo = max(ultimos) if ultimos else hoy
    efectiva = max(hoy, ultimo)                      # el reloj no puede "regresar"
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(json.dumps({"inicio": inicio.isoformat(), "ultimo": efectiva.isoformat()}),
                           encoding="utf-8")
    except OSError:
        LOG.warning("No se pudo escribir la marca de prueba")
    return {"inicio": inicio, "ultimo": efectiva, "hoy": efectiva, "reloj_atrasado": hoy < ultimo}


# ---------------------------------------------------------------- estado de la licencia
def _estado(modo, plan, **extra):
    p = PLANES[plan]
    base = {"modo": modo, "plan": plan, "plan_nombre": p["nombre"], "max_obras": p["max_obras"],
            "max_usuarios": p["max_usuarios"], "cliente": "", "vence": None,
            "dias_restantes": None, "lectura": False, "mensaje": ""}
    base.update(extra)
    return base


def evaluar(licencia_texto: str, prueba: dict, maquina: str = None, clave_pub_b64: str = CLAVE_PUBLICA_B64) -> dict:
    """Devuelve el estado: modo = licenciada | vencida | prueba | prueba_vencida."""
    hoy = prueba["hoy"]
    aviso = ""
    if licencia_texto:
        try:
            d = leer_licencia(licencia_texto, clave_pub_b64, maquina)
            vence = date.fromisoformat(d["vence"])
            restan = (vence - hoy).days
            if restan >= 0:
                msg = f"Licencia {PLANES[d['plan']]['nombre']} · vence en {restan} días"
                return _estado("licenciada", d["plan"], cliente=d.get("cliente", ""), vence=vence,
                               dias_restantes=restan, mensaje=msg)
            return _estado("vencida", d["plan"], cliente=d.get("cliente", ""), vence=vence,
                           dias_restantes=restan, lectura=True,
                           mensaje=f"Licencia vencida el {vence:%d/%m/%Y}: modo solo lectura")
        except LicenciaInvalida as e:
            aviso = f" ({e})"
            LOG.warning("Licencia guardada no válida: %s", e)
    restan = DIAS_PRUEBA - (hoy - prueba["inicio"]).days
    if restan > 0:
        return _estado("prueba", PLAN_PRUEBA, dias_restantes=restan,
                       mensaje=f"Prueba gratuita: quedan {restan} días" + aviso)
    return _estado("prueba_vencida", PLAN_PRUEBA, dias_restantes=0, lectura=True,
                   mensaje="La prueba terminó: modo solo lectura. Activa una licencia." + aviso)


def nombre_edicion(estado: dict) -> str:
    if estado["modo"] == "licenciada":
        return estado["plan_nombre"]
    return {"vencida": "Licencia vencida", "prueba": "Prueba", "prueba_vencida": "Prueba terminada"}[estado["modo"]]


def puede_agregar(estado: dict, recurso: str, cantidad_actual: int):
    """recurso: 'obras' o 'usuarios'. Devuelve (permitido, mensaje)."""
    limite = estado["max_obras" if recurso == "obras" else "max_usuarios"]
    if limite is None or cantidad_actual < limite:
        return True, ""
    return False, (f"Tu plan {estado['plan_nombre']} permite {limite} {recurso}. "
                   "Para agregar más, actualiza tu licencia (Ayuda > Licencia).")

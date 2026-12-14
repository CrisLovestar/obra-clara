"""
Emite una licencia firmada para un cliente.

Ejemplos:
    python emitir_licencia.py --cliente "Constructora Norte" --plan pro --vence 2027-12-31
    python emitir_licencia.py --cliente "Grupo ABC" --plan enterprise --vence 2027-06-30 \
        --maquina 1A2B-3C4D-5E6F-7A8B --salida grupo_abc.lic

--maquina es opcional: si lo indicas, la licencia solo funciona en ese equipo (el cliente ve su
código en la app: Ayuda > Licencia). Planes: basic, pro, enterprise.
"""
import argparse
import base64
import json
import sys
from datetime import date
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from obraclara_app.config import PLANES            # noqa: E402
from obraclara_app.licencia import PREFIJO, b64d, b64e, leer_licencia   # noqa: E402
from obraclara_app.clave_publica import CLAVE_PUBLICA_B64                # noqa: E402

ap = argparse.ArgumentParser(description="Emite una licencia de ObraClara")
ap.add_argument("--cliente", required=True)
ap.add_argument("--plan", required=True, choices=list(PLANES))
ap.add_argument("--vence", required=True, help="AAAA-MM-DD")
ap.add_argument("--maquina", default="", help="código de equipo (opcional)")
ap.add_argument("--salida", default="", help="archivo .lic de salida (opcional)")
a = ap.parse_args()

date.fromisoformat(a.vence)
privada = AQUI / "clave_privada.txt"
if not privada.exists():
    sys.exit("Falta clave_privada.txt. Ejecuta primero:  python generar_claves.py")

datos = {"cliente": a.cliente, "plan": a.plan, "vence": a.vence, "maquina": a.maquina,
         "emitida": date.today().isoformat()}
payload = json.dumps(datos, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
llave = Ed25519PrivateKey.from_private_bytes(b64d(privada.read_text().strip()))
texto = f"{PREFIJO}-{b64e(payload)}.{b64e(llave.sign(payload))}"
leer_licencia(texto, CLAVE_PUBLICA_B64, maquina=a.maquina or None)   # comprobación de seguridad
if a.salida:
    Path(a.salida).write_text(texto + "\n", encoding="utf-8")
    print("Licencia guardada en", a.salida)
print(texto)

"""
Genera TU par de claves de licencias (hazlo UNA sola vez, antes de vender).

    python generar_claves.py

Crea:
  clave_privada.txt            -> SECRETA. Guárdala en un lugar seguro. Sin ella no puedes emitir licencias.
                                  NUNCA la subas a internet ni la incluyas en el instalador.
  ../obraclara_app/clave_publica.py  -> la clave pública que irá dentro de la app.

Después de generar claves nuevas, vuelve a construir el instalador. Las licencias emitidas con
claves anteriores dejan de ser válidas.
"""
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization as S
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

AQUI = Path(__file__).resolve().parent
PRIVADA = AQUI / "clave_privada.txt"
PUBLICA_PY = AQUI.parent / "obraclara_app" / "clave_publica.py"

if PRIVADA.exists() and "--forzar" not in sys.argv:
    sys.exit("Ya existe clave_privada.txt. Si de verdad quieres reemplazarla (invalidará todas las "
             "licencias emitidas) ejecuta:  python generar_claves.py --forzar")

import base64

b64 = lambda x: base64.urlsafe_b64encode(x).decode().rstrip("=")
k = Ed25519PrivateKey.generate()
PRIVADA.write_text(b64(k.private_bytes(S.Encoding.Raw, S.PrivateFormat.Raw, S.NoEncryption())) + "\n")
pub = b64(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw))
PUBLICA_PY.write_text(
    '"""Clave PÚBLICA con la que la app verifica las licencias.\n\n'
    'Se regenera con  herramientas_vendedor/generar_claves.py  (no la edites a mano).\n'
    'Es seguro distribuirla: solo sirve para VERIFICAR, no para crear licencias.\n"""\n'
    f'CLAVE_PUBLICA_B64 = "{pub}"\n', encoding="utf-8")
print("Listo. Clave privada:", PRIVADA)
print("Clave pública escrita en:", PUBLICA_PY)
print("\nGUARDA clave_privada.txt en un lugar seguro y NO la distribuyas.")

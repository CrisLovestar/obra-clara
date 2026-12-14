"""Chequeo de versión (opcional): consulta un JSON público y avisa si hay una versión nueva.

Formato del JSON publicado por el vendedor:
    {"version": "3.2", "url": "https://tuempresa.com/descargas", "notas": "Qué trae"}
No descarga ni instala nada solo: únicamente avisa y abre la página de descarga.
"""
import json
import re
import urllib.request

from .config import LOG


def tupla_version(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))) or (0,)


def es_mas_nueva(nueva: str, actual: str) -> bool:
    return tupla_version(nueva) > tupla_version(actual)


def consultar(url: str, timeout: float = 4.0):
    """Devuelve el JSON como dict, o None si no hay URL, no hay internet o es inválido."""
    if not url or not url.lower().startswith(("https://", "http://")):
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "ObraClara-updater"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            datos = json.loads(r.read(65536).decode("utf-8"))
        return datos if isinstance(datos, dict) and "version" in datos else None
    except Exception as e:                      # sin internet, caído, JSON malo...
        LOG.info("Chequeo de actualización no disponible: %s", e)
        return None


def hay_actualizacion(url: str, version_actual: str):
    info = consultar(url)
    if info and es_mas_nueva(info["version"], version_actual):
        return info
    return None

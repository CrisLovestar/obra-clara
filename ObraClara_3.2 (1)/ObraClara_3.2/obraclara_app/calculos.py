"""Cálculos de presupuesto, proyección, semáforo, tiempos y portafolio."""
from datetime import date

from .config import ESTADOS, ORDEN_ESTADO, UMBRAL
from .utils import capitulo


# ----------------------------------------------------------------------------
# CÁLCULOS
# ----------------------------------------------------------------------------
def clasificar_pct(pct):
    if pct <= UMBRAL["verde"]:
        return "VERDE"
    return "AMARILLO" if pct <= UMBRAL["amarillo"] else "ROJO"


def calcular(f):
    cant = f["cantidad"]
    base = cant * f["precio_unitario"]
    ajuste = f["ajustes"]
    pres = base + ajuste                      # presupuesto vigente
    ejec, real = f["ejecutado"], f["gastado"]
    av = ejec / cant if cant else 0

    # Si hay avance y gasto, se proyecta: lo gastado dividido entre lo avanzado.
    proy = real / av if (av > 0 and real > 0) else max(pres, real)
    desv = proy - pres
    pct = desv / pres if pres > 0 else 0
    estado = "PENDIENTE" if (av == 0 and real == 0) else clasificar_pct(pct)

    return {
        "id": f["id"], "clave": f["clave"], "concepto": f["concepto"],
        "unidad": f["unidad"], "cant": cant, "pu": f["precio_unitario"],
        "base": base, "ajuste": ajuste, "ejec": ejec, "pres": pres, "av": av,
        "real": real, "proy": proy, "desv": desv, "pct": pct, "estado": estado,
        "sev": ORDEN_ESTADO[estado],
    }


def totales(calc, contingencia=0.0):
    pres = sum(m["pres"] for m in calc)
    real = sum(m["real"] for m in calc)
    proy = sum(m["proy"] for m in calc)
    valor = sum(m["pres"] * min(m["av"], 1) for m in calc)
    reserva = pres * (contingencia or 0) / 100
    return {
        "n": len(calc), "pres": pres, "real": real, "proy": proy,
        "desv": proy - pres, "valor": valor,
        "ajustes": sum(m["ajuste"] for m in calc),
        "fisico": valor / pres if pres else 0,
        "financiero": real / pres if pres else 0,
        "cpi": valor / real if real else None,
        "reserva": reserva, "fuera_reserva": proy > pres + reserva + 0.005,
        "conteo": {e: sum(1 for m in calc if m["estado"] == e) for e in ESTADOS},
    }


def por_capitulo(calc):
    grupos = {}
    for m in calc:
        grupos.setdefault(capitulo(m["clave"]), []).append(m)
    filas = []
    for cap, lista in sorted(grupos.items()):
        pres = sum(m["pres"] for m in lista)
        filas.append({
            "cap": cap, "n": len(lista), "pres": pres,
            "real": sum(m["real"] for m in lista), "proy": sum(m["proy"] for m in lista),
            "fisico": sum(m["pres"] * min(m["av"], 1) for m in lista) / pres if pres else 0,
        })
    return filas


def tiempo_obra(obra):
    try:
        ini = date.fromisoformat(obra.get("inicio") or "")
        fin = date.fromisoformat(obra.get("fin") or "")
    except ValueError:
        return None
    total = (fin - ini).days
    if total <= 0:
        return None
    hoy = date.today()
    trans = (hoy - ini).days
    return {"ini": ini, "fin": fin, "total": total, "trans": trans,
            "pct": min(max(trans / total, 0), 1), "restan": (fin - hoy).days}


def resumen_portafolio(datos):
    filas = []
    for o in datos.obras():
        calc = [calcular(f) for f in datos.filas(o["id"])]
        t = totales(calc, o["contingencia"])
        pct = t["desv"] / t["pres"] if t["pres"] > 0 else 0
        estado = "PENDIENTE" if (t["real"] == 0 and t["fisico"] == 0) else clasificar_pct(pct)
        filas.append({"id": o["id"], "obra": dict(o), "t": t, "tm": tiempo_obra(dict(o)),
                      "estado": estado})
    return filas


def calcular_estimacion(acumulado, previo, anticipo_pct, retencion_pct, iva_pct):
    """Cálculo SIMPLIFICADO de una estimación (cobro por avance).

    bruto        = avance ejecutado acumulado − acumulado de la estimación anterior
    amortización = bruto × % de anticipo (se va devolviendo el anticipo en cada cobro)
    retención    = bruto × % de fondo de garantía
    IVA          = (bruto − amortización − retención) × % de IVA
    total        = (bruto − amortización − retención) + IVA
    Los tratamientos fiscales reales varían por contrato: valida con tu contador.
    """
    bruto = acumulado - previo
    if bruto <= 0.005:
        raise ValueError("No hay avance nuevo para estimar desde la estimación anterior.")
    amortizacion = bruto * anticipo_pct / 100
    retencion = bruto * retencion_pct / 100
    neto = bruto - amortizacion - retencion
    iva = neto * iva_pct / 100
    return {"bruto": bruto, "amortizacion": amortizacion, "retencion": retencion,
            "neto": neto, "iva": iva, "total": neto + iva}

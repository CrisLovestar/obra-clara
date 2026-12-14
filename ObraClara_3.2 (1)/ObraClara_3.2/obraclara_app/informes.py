"""Informe ejecutivo en HTML (versión interna y versión para cliente)."""
import html
from datetime import datetime

from .calculos import por_capitulo, tiempo_obra, totales
from .config import APP, ESTADOS, VERSION
from .utils import dinero


# ----------------------------------------------------------------------------
# INFORME EJECUTIVO (HTML imprimible / PDF)
# ----------------------------------------------------------------------------
CSS_INFORME = """
:root{--azul:#1b2540;--acento:#3b82f6;--borde:#e2e6ee;--suave:#6b7280}
*{box-sizing:border-box}
body{font-family:'Segoe UI',Arial,sans-serif;color:#1f2937;margin:0;background:#f3f5f9}
.pagina{max-width:1050px;margin:24px auto;background:#fff;padding:36px 44px;border-radius:10px;
box-shadow:0 2px 12px rgba(0,0,0,.08)}
header{display:flex;justify-content:space-between;border-bottom:3px solid var(--azul);
padding-bottom:14px;margin-bottom:18px}
h1{margin:0;font-size:24px;color:var(--azul)}
h2{font-size:15px;color:var(--azul);margin:26px 0 8px;border-left:4px solid var(--acento);
padding-left:8px}
.meta{color:var(--suave);font-size:12px;line-height:1.6}.der{text-align:right}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.kpi{border:1px solid var(--borde);border-radius:8px;padding:10px 12px}
.kpi small{display:block;color:var(--suave);font-size:10px;text-transform:uppercase}
.kpi b{font-size:18px}
.aviso{margin:14px 0;padding:10px 14px;border-radius:8px;font-weight:600;font-size:13px}
.ok{background:#dcf5e3;color:#15803d}.mal{background:#fde0e0;color:#b91c1c}
.neutro{background:#e8ecf5;color:#374151}
table{width:100%;border-collapse:collapse;font-size:12px}
th{background:#1b2540;color:#fff;padding:7px 8px;text-align:right}
td{padding:6px 8px;border-bottom:1px solid var(--borde);text-align:right}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}
tr.VERDE{background:#dcf5e3}tr.AMARILLO{background:#fff4cc}tr.ROJO{background:#fde0e0}
tr.PENDIENTE{background:#eef0f4}
.barra{background:#e8ecf5;border-radius:6px;height:16px;margin:4px 0 10px}
.barra div{height:16px;border-radius:6px}
.firmas{display:grid;grid-template-columns:repeat(3,1fr);gap:30px;margin-top:70px;
text-align:center;font-size:12px}
.firmas div{border-top:1px solid #1f2937;padding-top:6px}
button{background:var(--acento);color:#fff;border:0;padding:8px 16px;border-radius:6px;
cursor:pointer;font-size:13px}
footer{margin-top:28px;font-size:10px;color:var(--suave);text-align:center}
@media print{body{background:#fff}.pagina{box-shadow:none;margin:0;padding:0;max-width:none}
.noimp{display:none}}
.logo{max-height:56px;max-width:220px;display:block;margin-bottom:8px}
"""


def _logo_html(logo):
    return f"<img class='logo' alt='logo' src='data:{logo[0]};base64,{logo[1]}'>" if logo else ""


def generar_informe(obra, calc, cambios, empresa, emitido_por, logo=None, modo="interno", edicion="",
                    estimaciones=None, bitacora=None):
    """Devuelve el HTML del informe de una obra.

    modo="interno": con costos, proveedores y semáforo (para la gerencia).
    modo="cliente": SIN gastos, proyección ni sobrecostos; solo avance, tiempo, importe
                    ejecutado y órdenes de cambio aprobadas (para compartir con quien paga la obra).
    logo: (mime, base64) o None.
    """
    h = html.escape
    es_cliente = modo == "cliente"
    t = totales(calc, obra.get("contingencia") or 0)
    tm = tiempo_obra(obra)
    atraso = bool(tm and tm["pct"] > 0.02 and t["fisico"] < tm["pct"] - 0.10)

    if es_cliente:
        if not calc:
            clase, aviso = "neutro", "La obra aún no tiene conceptos."
        elif tm and tm["pct"] > 0.02:
            clase, aviso = (("mal", "La obra presenta atraso respecto al calendario.") if atraso
                            else ("ok", "La obra avanza conforme al calendario."))
        else:
            clase, aviso = "neutro", f"Avance de obra al {datetime.now():%d/%m/%Y}."
    elif not calc:
        clase, aviso = "neutro", "La obra aún no tiene conceptos."
    elif not t["real"]:
        clase, aviso = "neutro", "Aún no hay gastos registrados."
    elif t["fuera_reserva"]:
        clase, aviso = "mal", "🚨 La proyección rebasa el presupuesto más la reserva de contingencia."
    elif t["financiero"] > t["fisico"] * 1.10 or atraso:
        clase = "mal"
        aviso = "⚠ Se gasta más rápido de lo que se construye." if not atraso else \
            "⏱ La obra presenta atraso contra el calendario."
    else:
        clase, aviso = "ok", "✔ El gasto va acorde al avance de la obra."

    def kpi(titulo, valor):
        return f"<div class='kpi'><small>{h(titulo)}</small><b>{h(valor)}</b></div>"

    if es_cliente:
        kpis = "".join([
            kpi("Presupuesto vigente", dinero(t["pres"])), kpi("Importe ejecutado", dinero(t["valor"])),
            kpi("Avance físico", f"{t['fisico']:.0%}"),
            kpi("Tiempo transcurrido", f"{tm['pct']:.0%}" if tm else "-"),
            kpi("Órdenes de cambio aprobadas", dinero(t["ajustes"])),
            kpi("Fecha de corte", f"{datetime.now():%d/%m/%Y}"),
        ])
    else:
        kpis = "".join([
            kpi("Presupuesto vigente", dinero(t["pres"])), kpi("Gastado", dinero(t["real"])),
            kpi("Proyección final", dinero(t["proy"])), kpi("Desviación", dinero(t["desv"])),
            kpi("Avance físico", f"{t['fisico']:.0%}"), kpi("Avance financiero", f"{t['financiero']:.0%}"),
            kpi("CPI", f"{t['cpi']:.2f}" if t["cpi"] else "-"),
            kpi("Reserva de contingencia", dinero(t["reserva"])),
        ])

    def barra(nombre, val, color):
        return (f"<div>{h(nombre)}: <b>{val:.0%}</b></div><div class='barra'>"
                f"<div style='width:{min(val, 1) * 100:.0f}%;background:{color}'></div></div>")

    barras = barra("Avance físico", t["fisico"], "#3b82f6")
    if not es_cliente:
        barras += barra("Avance financiero", t["financiero"], "#f59e0b")
    if tm:
        barras += barra("Tiempo transcurrido", tm["pct"], "#8b5cf6")

    if es_cliente:
        filas = "".join(
            f"<tr><td>{h(m['clave'])}</td><td>{h(m['concepto'])}</td><td>{h(m['unidad'])}</td>"
            f"<td>{m['cant']:,.2f}</td><td>{m['ejec']:,.2f}</td><td>{m['av']:.0%}</td>"
            f"<td>{h(dinero(m['pres'] * min(m['av'], 1)))}</td></tr>" for m in calc)
        tabla_conceptos = ("<h2>Avance por concepto</h2><table><tr><th>Clave</th><th>Concepto</th>"
                           "<th>Unidad</th><th>Cantidad</th><th>Ejecutado</th><th>Avance</th>"
                           f"<th>Importe ejecutado</th></tr>{filas}</table>")
        caps = "".join(
            f"<tr><td>{h(r['cap'])}</td><td>{r['n']}</td><td>{h(dinero(r['pres']))}</td>"
            f"<td>{r['fisico']:.0%}</td><td>{h(dinero(r['pres'] * min(r['fisico'], 1)))}</td></tr>"
            for r in por_capitulo(calc))
        tabla_extra = ("<h2>Resumen por capítulo</h2><table><tr><th>Capítulo</th><th>Conceptos</th>"
                       f"<th>Presupuesto</th><th>Avance</th><th>Importe ejecutado</th></tr>{caps}</table>")
        cambios = [c for c in cambios if c["estado"] == "Aprobado"]
    else:
        filas = "".join(
            f"<tr class='{m['estado']}'><td>{h(m['clave'])}</td><td>{h(m['concepto'])}</td>"
            f"<td>{h(dinero(m['pres']))}</td><td>{m['av']:.0%}</td><td>{h(dinero(m['real']))}</td>"
            f"<td>{h(dinero(m['proy']))}</td><td>{h(dinero(m['desv']))}</td>"
            f"<td>{h(ESTADOS[m['estado']][0])}</td></tr>" for m in calc)
        tabla_conceptos = ("<h2>Detalle por concepto</h2><table><tr><th>Clave</th><th>Concepto</th>"
                           "<th>Presupuesto</th><th>Avance</th><th>Gastado</th><th>Proyección</th>"
                           f"<th>Desviación</th><th>Estado</th></tr>{filas}</table>")
        peores = sorted((m for m in calc if m["desv"] > 0.005), key=lambda m: m["desv"], reverse=True)[:8]
        top = "".join(f"<tr><td>{h(m['clave'])}</td><td>{h(m['concepto'])}</td><td>{m['pct']:+.0%}</td>"
                      f"<td>{h(dinero(m['desv']))}</td></tr>" for m in peores) or \
            "<tr><td colspan='4'>Sin sobrecostos proyectados.</td></tr>"
        caps = "".join(
            f"<tr><td>{h(r['cap'])}</td><td>{r['n']}</td><td>{h(dinero(r['pres']))}</td>"
            f"<td>{h(dinero(r['real']))}</td><td>{h(dinero(r['proy']))}</td><td>{r['fisico']:.0%}</td></tr>"
            for r in por_capitulo(calc))
        tabla_extra = ("<h2>Mayores sobrecostos</h2><table><tr><th>Clave</th><th>Concepto</th>"
                       f"<th>% sobre pres.</th><th>Desviación</th></tr>{top}</table>"
                       "<h2>Resumen por capítulo</h2><table><tr><th>Capítulo</th><th>Conceptos</th>"
                       f"<th>Presupuesto</th><th>Gastado</th><th>Proyección</th><th>Avance</th></tr>{caps}</table>")

    estado_col = "" if es_cliente else "<th>Estado</th>"
    cam = "".join(
        f"<tr><td>{h(c['fecha'])}</td><td>{h(c['clave'])}</td><td>{h(c['descripcion'])}</td>"
        f"<td>{h(dinero(c['monto']))}</td>" + ("" if es_cliente else f"<td>{h(c['estado'])}</td>") + "</tr>"
        for c in cambios) or f"<tr><td colspan='5'>Sin órdenes de cambio{' aprobadas' if es_cliente else ''}.</td></tr>"

    bloque_est = ""
    if estimaciones:
        fil = "".join(
            f"<tr><td>{e['numero']}</td><td>{h(e['fecha_corte'])}</td><td>{h(dinero(e['bruto']))}</td>"
            f"<td>{h(dinero(e['amortizacion']))}</td><td>{h(dinero(e['retencion']))}</td>"
            f"<td>{h(dinero(e['iva']))}</td><td><b>{h(dinero(e['total']))}</b></td></tr>"
            for e in estimaciones)
        bloque_est = ("<h2>Estimaciones</h2><table><tr><th>No.</th><th>Fecha de corte</th>"
                      "<th>Importe bruto</th><th>Amortización de anticipo</th><th>Retención</th>"
                      f"<th>IVA</th><th>Total a pagar</th></tr>{fil}</table>")
    bloque_bit = ""
    if bitacora and not es_cliente:
        fil = "".join(
            f"<tr><td>{h(b['fecha'])}</td><td>{h(b['tipo'])}</td><td>{h(b['clima'])}</td>"
            f"<td>{b['personal']}</td><td style='text-align:left'>{h(b['nota'])}</td></tr>"
            for b in bitacora)
        bloque_bit = ("<h2>Bitácora reciente</h2><table><tr><th>Fecha</th><th>Tipo</th><th>Clima</th>"
                      f"<th>Personal</th><th>Nota</th></tr>{fil}</table>")

    periodo = f"{tm['ini']:%d/%m/%Y} → {tm['fin']:%d/%m/%Y}" if tm else "Sin fechas definidas"
    titulo_doc = "Informe de avance de obra" if es_cliente else "Informe ejecutivo"
    return (
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
        f"<title>{h(titulo_doc)} · {h(obra['nombre'])}</title><style>{CSS_INFORME}</style></head>"
        "<body><div class='pagina'>"
        f"<header><div>{_logo_html(logo)}<h1>{h(obra['nombre'])}</h1><div class='meta'>"
        f"Cliente: {h(obra.get('cliente') or '-')}<br>Responsable: {h(obra.get('responsable') or '-')}"
        f"<br>Periodo: {h(periodo)}</div></div><div class='meta der'>"
        f"<b>{h(empresa or APP)}</b><br>{h(titulo_doc)}<br>Emitido: {datetime.now():%d/%m/%Y %H:%M}"
        f"<br>Por: {h(emitido_por)}</div></header>"
        "<div class='noimp' style='text-align:right'><button onclick='window.print()'>"
        "🖨 Imprimir / Guardar como PDF</button></div>"
        f"<div class='aviso {clase}'>{h(aviso)}</div><div class='kpis'>{kpis}</div>"
        f"<h2>Avances</h2>{barras}{tabla_conceptos}{tabla_extra}{bloque_est}{bloque_bit}"
        "<h2>Órdenes de cambio</h2><table><tr><th>Fecha</th><th>Clave</th><th>Descripción</th>"
        f"<th>Monto</th>{estado_col}</tr>{cam}</table>"
        "<div class='firmas'><div>Elaboró</div><div>Revisó</div><div>Autorizó</div></div>"
        f"<footer>Generado por {APP} {h(edicion)} {VERSION} · El presupuesto vigente incluye las "
        "órdenes de cambio aprobadas.</footer></div></body></html>")

"""Base de datos SQLite: esquema, migración y todas las consultas."""
import hashlib
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from . import config as K
from .calculos import calcular_estimacion
from .config import (CAMBIOS_EJEMPLO, DB, EJEMPLO, LOG, PROVEEDORES_EJEMPLO, SCHEMA_VERSION)
from .utils import hash_pw, verificar_pw


# ----------------------------------------------------------------------------
# BASE DE DATOS
# ----------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS obras(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    cliente TEXT NOT NULL DEFAULT '',
    responsable TEXT NOT NULL DEFAULT '',
    inicio TEXT NOT NULL DEFAULT '',
    fin TEXT NOT NULL DEFAULT '',
    contingencia REAL NOT NULL DEFAULT 0,
    anticipo_pct REAL NOT NULL DEFAULT 0,
    retencion_pct REAL NOT NULL DEFAULT 0,
    iva_pct REAL NOT NULL DEFAULT 16
);
CREATE TABLE IF NOT EXISTS conceptos(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    obra_id INTEGER NOT NULL REFERENCES obras(id) ON DELETE CASCADE,
    clave TEXT NOT NULL,
    concepto TEXT NOT NULL,
    unidad TEXT NOT NULL DEFAULT '',
    cantidad REAL NOT NULL CHECK(cantidad > 0),
    precio_unitario REAL NOT NULL CHECK(precio_unitario >= 0),
    UNIQUE(obra_id, clave)
);
CREATE TABLE IF NOT EXISTS avances(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concepto_id INTEGER NOT NULL REFERENCES conceptos(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    cantidad REAL NOT NULL,
    nota TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS gastos(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concepto_id INTEGER NOT NULL REFERENCES conceptos(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    tipo TEXT NOT NULL,
    monto REAL NOT NULL,
    nota TEXT NOT NULL DEFAULT '',
    proveedor TEXT NOT NULL DEFAULT '',
    folio TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS cambios(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    concepto_id INTEGER NOT NULL REFERENCES conceptos(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    monto REAL NOT NULL,
    estado TEXT NOT NULL DEFAULT 'Pendiente'
        CHECK(estado IN ('Pendiente','Aprobado','Rechazado'))
);
CREATE TABLE IF NOT EXISTS usuarios(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    rol TEXT NOT NULL CHECK(rol IN ('admin','editor','lector')),
    sal TEXT NOT NULL,
    hash TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS auditoria(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha_hora TEXT NOT NULL,
    usuario TEXT NOT NULL,
    accion TEXT NOT NULL,
    detalle TEXT NOT NULL DEFAULT '',
    sello TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS bitacora(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    obra_id INTEGER NOT NULL REFERENCES obras(id) ON DELETE CASCADE,
    fecha TEXT NOT NULL,
    clima TEXT NOT NULL DEFAULT '',
    personal INTEGER NOT NULL DEFAULT 0,
    tipo TEXT NOT NULL DEFAULT 'Avance',
    nota TEXT NOT NULL,
    usuario TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS estimaciones(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    obra_id INTEGER NOT NULL REFERENCES obras(id) ON DELETE CASCADE,
    numero INTEGER NOT NULL,
    fecha_corte TEXT NOT NULL,
    acumulado REAL NOT NULL,
    bruto REAL NOT NULL,
    amortizacion REAL NOT NULL,
    retencion REAL NOT NULL,
    iva REAL NOT NULL,
    total REAL NOT NULL,
    usuario TEXT NOT NULL DEFAULT '',
    UNIQUE(obra_id, numero)
);
CREATE TABLE IF NOT EXISTS evidencias(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    obra_id INTEGER NOT NULL REFERENCES obras(id) ON DELETE CASCADE,
    concepto_id INTEGER REFERENCES conceptos(id) ON DELETE SET NULL,
    fecha TEXT NOT NULL,
    descripcion TEXT NOT NULL DEFAULT '',
    archivo TEXT NOT NULL,
    usuario TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS config(
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""

SQL_FILAS = """
SELECT c.*,
  COALESCE((SELECT SUM(cantidad) FROM avances WHERE concepto_id = c.id), 0) AS ejecutado,
  COALESCE((SELECT SUM(monto)    FROM gastos  WHERE concepto_id = c.id), 0) AS gastado,
  COALESCE((SELECT SUM(monto)    FROM cambios WHERE concepto_id = c.id AND estado = 'Aprobado'), 0)
      AS ajustes
FROM conceptos c WHERE c.obra_id = ? ORDER BY c.clave
"""


class Datos:
    def __init__(self, ruta=DB):
        self.ruta = Path(ruta)
        self.con = sqlite3.connect(self.ruta)
        self.con.row_factory = sqlite3.Row
        try:
            self.con.execute("PRAGMA journal_mode = WAL")
        except sqlite3.DatabaseError:
            pass
        self.con.execute("PRAGMA foreign_keys = ON")
        self._migrar_v2()
        self._migrar_columnas()
        self.con.executescript(SCHEMA)
        self.con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        self.con.commit()
        self.integridad = self.con.execute("PRAGMA integrity_check").fetchone()[0]
        if self.integridad != "ok":
            LOG.error("Revisión de integridad de la base: %s", self.integridad)

    # --- migración desde la versión 2 (un solo proyecto) --------------------
    def _migrar_v2(self):
        cols = [r[1] for r in self.con.execute("PRAGMA table_info(conceptos)")]
        if not cols or "obra_id" in cols:
            return
        LOG.info("Migrando base de datos v2 -> v3")
        try:
            cfg = {r[0]: r[1] for r in self.con.execute("SELECT clave, valor FROM config")}
        except sqlite3.OperationalError:
            cfg = {}
        self.con.commit()
        self.respaldar(K.RESPALDOS / f"pre_migracion_{datetime.now():%Y%m%d_%H%M%S}.db")
        self.con.execute("PRAGMA foreign_keys = OFF")
        self.con.executescript(
            "ALTER TABLE conceptos RENAME TO v2_conceptos;"
            "ALTER TABLE avances RENAME TO v2_avances;"
            "ALTER TABLE gastos RENAME TO v2_gastos;")
        self.con.executescript(SCHEMA)
        oid = self.con.execute(
            "INSERT INTO obras(nombre, cliente, responsable, inicio, fin) VALUES (?,?,?,?,?)",
            (cfg.get("nombre") or "Obra migrada", cfg.get("cliente", ""),
             cfg.get("responsable", ""), cfg.get("inicio", ""), cfg.get("fin", ""))).lastrowid
        self.con.execute(
            "INSERT INTO conceptos(id, obra_id, clave, concepto, unidad, cantidad, precio_unitario) "
            "SELECT id, ?, clave, concepto, unidad, cantidad, precio_unitario FROM v2_conceptos",
            (oid,))
        self.con.execute(
            "INSERT INTO avances(id, concepto_id, fecha, cantidad, nota) "
            "SELECT id, concepto_id, fecha, cantidad, nota FROM v2_avances")
        self.con.execute(
            "INSERT INTO gastos(id, concepto_id, fecha, tipo, monto, nota) "
            "SELECT id, concepto_id, fecha, tipo, monto, nota FROM v2_gastos")
        for t in ("v2_avances", "v2_gastos", "v2_conceptos"):
            self.con.execute(f"DROP TABLE {t}")
        self.con.commit()
        self.con.execute("PRAGMA foreign_keys = ON")

    def _migrar_columnas(self):
        """Versión 3 -> 4: agrega a las obras los parámetros de anticipo, retención e IVA."""
        cols = {r[1] for r in self.con.execute("PRAGMA table_info(obras)")}
        if not cols:
            return
        for nombre, defecto in (("anticipo_pct", "0"), ("retencion_pct", "0"), ("iva_pct", "16")):
            if nombre not in cols:
                self.con.execute(f"ALTER TABLE obras ADD COLUMN {nombre} REAL NOT NULL DEFAULT {defecto}")
        self.con.commit()

    # --- configuración global ----------------------------------------------
    def cfg(self):
        return {r["clave"]: r["valor"] for r in self.con.execute("SELECT * FROM config")}

    def set_cfg(self, **valores):
        with self.con:
            for k, v in valores.items():
                self.con.execute("INSERT OR REPLACE INTO config(clave, valor) VALUES (?,?)",
                                 (k, str(v)))

    # --- obras --------------------------------------------------------------
    def obras(self):
        return self.con.execute("SELECT * FROM obras ORDER BY nombre COLLATE NOCASE").fetchall()

    def obra(self, oid):
        return self.con.execute("SELECT * FROM obras WHERE id = ?", (oid,)).fetchone()

    def crear_obra(self, nombre, cliente="", responsable="", inicio="", fin="", contingencia=0.0,
                   anticipo_pct=0.0, retencion_pct=0.0, iva_pct=16.0):
        with self.con:
            return self.con.execute(
                "INSERT INTO obras(nombre, cliente, responsable, inicio, fin, contingencia, "
                "anticipo_pct, retencion_pct, iva_pct) VALUES (?,?,?,?,?,?,?,?,?)",
                (nombre, cliente, responsable, inicio, fin, contingencia, anticipo_pct,
                 retencion_pct, iva_pct)).lastrowid

    def editar_obra(self, oid, **campos):
        permitidos = {"nombre", "cliente", "responsable", "inicio", "fin", "contingencia",
                      "anticipo_pct", "retencion_pct", "iva_pct"}
        campos = {k: v for k, v in campos.items() if k in permitidos}
        if not campos:
            return
        sets = ", ".join(f"{k} = ?" for k in campos)
        with self.con:
            self.con.execute(f"UPDATE obras SET {sets} WHERE id = ?", (*campos.values(), oid))

    def eliminar_obra(self, oid):
        with self.con:
            self.con.execute("DELETE FROM obras WHERE id = ?", (oid,))

    # --- lectura de datos de una obra ---------------------------------------
    def filas(self, oid):
        return self.con.execute(SQL_FILAS, (oid,)).fetchall()

    def historial_avances(self, oid, cid=None):
        sql = ("SELECT a.id, a.fecha, c.clave, c.concepto, a.cantidad, a.nota "
               "FROM avances a JOIN conceptos c ON c.id = a.concepto_id WHERE c.obra_id = ? ")
        args = [oid]
        if cid is not None:
            sql += "AND a.concepto_id = ? "
            args.append(cid)
        return self.con.execute(sql + "ORDER BY a.fecha DESC, a.id DESC", args).fetchall()

    def historial_gastos(self, oid, cid=None):
        sql = ("SELECT g.id, g.fecha, c.clave, c.concepto, g.tipo, g.monto, g.proveedor, "
               "g.folio, g.nota FROM gastos g JOIN conceptos c ON c.id = g.concepto_id "
               "WHERE c.obra_id = ? ")
        args = [oid]
        if cid is not None:
            sql += "AND g.concepto_id = ? "
            args.append(cid)
        return self.con.execute(sql + "ORDER BY g.fecha DESC, g.id DESC", args).fetchall()

    def gasto_por_tipo(self, oid):
        return self.con.execute(
            "SELECT g.tipo AS nombre, SUM(g.monto) AS total FROM gastos g "
            "JOIN conceptos c ON c.id = g.concepto_id WHERE c.obra_id = ? "
            "GROUP BY g.tipo ORDER BY total DESC", (oid,)).fetchall()

    def gasto_por_proveedor(self, oid):
        return self.con.execute(
            "SELECT CASE WHEN g.proveedor = '' THEN '(sin proveedor)' ELSE g.proveedor END "
            "AS nombre, SUM(g.monto) AS total FROM gastos g JOIN conceptos c "
            "ON c.id = g.concepto_id WHERE c.obra_id = ? GROUP BY nombre "
            "ORDER BY total DESC", (oid,)).fetchall()

    def serie_gasto(self, oid):
        return [(r[0], r[1]) for r in self.con.execute(
            "SELECT g.fecha, SUM(g.monto) FROM gastos g JOIN conceptos c ON c.id = g.concepto_id "
            "WHERE c.obra_id = ? GROUP BY g.fecha ORDER BY g.fecha", (oid,))]

    def serie_valor(self, oid):
        return [(r[0], r[1]) for r in self.con.execute(
            "SELECT a.fecha, SUM(a.cantidad * c.precio_unitario) FROM avances a "
            "JOIN conceptos c ON c.id = a.concepto_id WHERE c.obra_id = ? "
            "GROUP BY a.fecha ORDER BY a.fecha", (oid,))]

    def cambios(self, oid):
        return self.con.execute(
            "SELECT ch.id, ch.fecha, c.clave, c.concepto, ch.descripcion, ch.monto, ch.estado "
            "FROM cambios ch JOIN conceptos c ON c.id = ch.concepto_id WHERE c.obra_id = ? "
            "ORDER BY ch.fecha DESC, ch.id DESC", (oid,)).fetchall()

    # --- escritura de conceptos y registros ----------------------------------
    def insertar_concepto(self, oid, clave, concepto, unidad, cantidad, precio):
        with self.con:
            self.con.execute(
                "INSERT INTO conceptos(obra_id, clave, concepto, unidad, cantidad, precio_unitario) "
                "VALUES (?,?,?,?,?,?)", (oid, clave, concepto, unidad, cantidad, precio))

    def editar_concepto(self, cid, clave, concepto, unidad, cantidad, precio):
        with self.con:
            self.con.execute(
                "UPDATE conceptos SET clave=?, concepto=?, unidad=?, cantidad=?, "
                "precio_unitario=? WHERE id=?", (clave, concepto, unidad, cantidad, precio, cid))

    def eliminar_concepto(self, cid):
        with self.con:
            self.con.execute("DELETE FROM conceptos WHERE id = ?", (cid,))

    def importar(self, oid, filas, reemplazar):
        """filas: lista de (clave, concepto, unidad, cantidad, precio_unitario)."""
        ok, omitidas = 0, []
        with self.con:
            if reemplazar:
                self.con.execute("DELETE FROM conceptos WHERE obra_id = ?", (oid,))
            for f in filas:
                try:
                    self.con.execute(
                        "INSERT INTO conceptos(obra_id, clave, concepto, unidad, cantidad, "
                        "precio_unitario) VALUES (?,?,?,?,?,?)", (oid, *f))
                    ok += 1
                except sqlite3.IntegrityError:
                    omitidas.append(f[0])
        return ok, omitidas

    def agregar_avance(self, cid, cantidad, fecha, nota=""):
        with self.con:
            return self.con.execute(
                "INSERT INTO avances(concepto_id, fecha, cantidad, nota) VALUES (?,?,?,?)",
                (cid, fecha, cantidad, nota)).lastrowid

    def agregar_gasto(self, cid, tipo, monto, fecha, nota="", proveedor="", folio=""):
        with self.con:
            return self.con.execute(
                "INSERT INTO gastos(concepto_id, fecha, tipo, monto, nota, proveedor, folio) "
                "VALUES (?,?,?,?,?,?,?)", (cid, fecha, tipo, monto, nota, proveedor, folio)).lastrowid

    def eliminar_registro(self, tabla, rid):
        if tabla not in ("avances", "gastos", "cambios", "bitacora", "evidencias"):
            raise ValueError("Tabla no válida")
        with self.con:
            self.con.execute(f"DELETE FROM {tabla} WHERE id = ?", (rid,))

    def agregar_cambio(self, cid, fecha, descripcion, monto, estado="Pendiente"):
        with self.con:
            return self.con.execute(
                "INSERT INTO cambios(concepto_id, fecha, descripcion, monto, estado) "
                "VALUES (?,?,?,?,?)", (cid, fecha, descripcion, monto, estado)).lastrowid

    def estado_cambio(self, chid, estado):
        with self.con:
            self.con.execute("UPDATE cambios SET estado = ? WHERE id = ?", (estado, chid))

    def crear_obra_ejemplo(self):
        hoy = date.today()
        oid = self.crear_obra("Casa habitación (ejemplo)", "Cliente de ejemplo",
                              "Residente de obra", (hoy - timedelta(days=45)).isoformat(),
                              (hoy + timedelta(days=75)).isoformat(), 5.0)
        ids = {}
        with self.con:
            for i, (clave, conc, uni, cant, pu, av, fac) in enumerate(EJEMPLO):
                cid = self.con.execute(
                    "INSERT INTO conceptos(obra_id, clave, concepto, unidad, cantidad, "
                    "precio_unitario) VALUES (?,?,?,?,?,?)", (oid, clave, conc, uni, cant, pu)
                ).lastrowid
                ids[clave] = cid
                if av <= 0:
                    continue
                for parte, dias in ((0.6, 28), (0.4, 9)):
                    self.con.execute(
                        "INSERT INTO avances(concepto_id, fecha, cantidad, nota) VALUES (?,?,?,?)",
                        (cid, (hoy - timedelta(days=dias + i)).isoformat(),
                         round(cant * av * parte, 2), "Registro de ejemplo"))
                total = cant * pu * av * fac
                for k, (tipo, parte, dias) in enumerate((("Materiales", 0.55, 24),
                                                         ("Mano de obra", 0.35, 12),
                                                         ("Subcontrato", 0.10, 5))):
                    self.con.execute(
                        "INSERT INTO gastos(concepto_id, fecha, tipo, monto, nota, proveedor, folio) "
                        "VALUES (?,?,?,?,?,?,?)",
                        (cid, (hoy - timedelta(days=dias + i)).isoformat(), tipo,
                         round(total * parte, 2), "Registro de ejemplo",
                         PROVEEDORES_EJEMPLO[tipo], f"F-{1000 + i * 10 + k}"))
            for clave, desc, monto, estado in CAMBIOS_EJEMPLO:
                self.con.execute(
                    "INSERT INTO cambios(concepto_id, fecha, descripcion, monto, estado) "
                    "VALUES (?,?,?,?,?)",
                    (ids[clave], (hoy - timedelta(days=6)).isoformat(), desc, monto, estado))
        return oid

    # --- bitácora de obra ----------------------------------------------------
    def agregar_bitacora(self, oid, fecha, clima, personal, tipo, nota, usuario=""):
        with self.con:
            return self.con.execute(
                "INSERT INTO bitacora(obra_id, fecha, clima, personal, tipo, nota, usuario) "
                "VALUES (?,?,?,?,?,?,?)", (oid, fecha, clima, int(personal), tipo, nota, usuario)).lastrowid

    def bitacora_obra(self, oid, limite=None):
        sql = "SELECT * FROM bitacora WHERE obra_id = ? ORDER BY fecha DESC, id DESC"
        args = [oid]
        if limite:
            sql += " LIMIT ?"
            args.append(limite)
        return self.con.execute(sql, args).fetchall()

    # --- estimaciones (cobros por avance) -----------------------------------
    def acumulado_ejecutado(self, oid, hasta_fecha):
        """Valor del avance ejecutado hasta una fecha (cantidad avanzada × precio unitario)."""
        return self.con.execute(
            "SELECT COALESCE(SUM(a.cantidad * c.precio_unitario), 0) FROM avances a "
            "JOIN conceptos c ON c.id = a.concepto_id WHERE c.obra_id = ? AND a.fecha <= ?",
            (oid, hasta_fecha)).fetchone()[0]

    def estimaciones(self, oid):
        return self.con.execute("SELECT * FROM estimaciones WHERE obra_id = ? ORDER BY numero",
                                (oid,)).fetchall()

    def generar_estimacion(self, oid, fecha_corte, usuario=""):
        """Crea la siguiente estimación. Lanza ValueError si no hay avance nuevo o la fecha no avanza."""
        obra = self.obra(oid)
        previas = self.estimaciones(oid)
        if previas and fecha_corte <= previas[-1]["fecha_corte"]:
            raise ValueError("La fecha de corte debe ser posterior a la de la estimación anterior "
                             f"({previas[-1]['fecha_corte']}).")
        acumulado = self.acumulado_ejecutado(oid, fecha_corte)
        previo = previas[-1]["acumulado"] if previas else 0.0
        e = calcular_estimacion(acumulado, previo, obra["anticipo_pct"], obra["retencion_pct"],
                                obra["iva_pct"])
        numero = (previas[-1]["numero"] + 1) if previas else 1
        with self.con:
            self.con.execute(
                "INSERT INTO estimaciones(obra_id, numero, fecha_corte, acumulado, bruto, amortizacion, "
                "retencion, iva, total, usuario) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (oid, numero, fecha_corte, acumulado, e["bruto"], e["amortizacion"], e["retencion"],
                 e["iva"], e["total"], usuario))
        return numero

    def eliminar_ultima_estimacion(self, oid):
        previas = self.estimaciones(oid)
        if not previas:
            return None
        with self.con:
            self.con.execute("DELETE FROM estimaciones WHERE id = ?", (previas[-1]["id"],))
        return previas[-1]["numero"]

    # --- evidencias (fotos y archivos) ---------------------------------------
    def agregar_evidencia(self, oid, concepto_id, fecha, descripcion, archivo, usuario=""):
        with self.con:
            return self.con.execute(
                "INSERT INTO evidencias(obra_id, concepto_id, fecha, descripcion, archivo, usuario) "
                "VALUES (?,?,?,?,?,?)", (oid, concepto_id, fecha, descripcion, archivo, usuario)).lastrowid

    def evidencias(self, oid):
        return self.con.execute(
            "SELECT e.*, COALESCE(c.clave, '') AS clave FROM evidencias e "
            "LEFT JOIN conceptos c ON c.id = e.concepto_id WHERE e.obra_id = ? "
            "ORDER BY e.fecha DESC, e.id DESC", (oid,)).fetchall()

    def evidencia(self, eid):
        return self.con.execute("SELECT * FROM evidencias WHERE id = ?", (eid,)).fetchone()

    # --- flujo mensual -------------------------------------------------------
    def gasto_por_mes(self, oid):
        return [(r[0], r[1]) for r in self.con.execute(
            "SELECT substr(g.fecha, 1, 7) AS mes, SUM(g.monto) FROM gastos g "
            "JOIN conceptos c ON c.id = g.concepto_id WHERE c.obra_id = ? GROUP BY mes ORDER BY mes",
            (oid,))]

    def valor_por_mes(self, oid):
        return [(r[0], r[1]) for r in self.con.execute(
            "SELECT substr(a.fecha, 1, 7) AS mes, SUM(a.cantidad * c.precio_unitario) FROM avances a "
            "JOIN conceptos c ON c.id = a.concepto_id WHERE c.obra_id = ? GROUP BY mes ORDER BY mes",
            (oid,))]

    # --- usuarios -----------------------------------------------------------
    def hay_usuarios(self):
        return self.con.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] > 0

    def crear_usuario(self, usuario, nombre, rol, password):
        sal, h = hash_pw(password)
        with self.con:
            self.con.execute(
                "INSERT INTO usuarios(usuario, nombre, rol, sal, hash) VALUES (?,?,?,?,?)",
                (usuario.strip().lower(), nombre.strip(), rol, sal, h))

    def verificar(self, usuario, password):
        u = self.con.execute("SELECT * FROM usuarios WHERE usuario = ? AND activo = 1",
                             (usuario.strip().lower(),)).fetchone()
        if u and verificar_pw(password, u["sal"], u["hash"]):
            return u
        return None

    def usuarios(self):
        return self.con.execute("SELECT * FROM usuarios ORDER BY usuario").fetchall()

    def cambiar_password(self, uid, password):
        sal, h = hash_pw(password)
        with self.con:
            self.con.execute("UPDATE usuarios SET sal = ?, hash = ? WHERE id = ?", (sal, h, uid))

    def set_rol(self, uid, rol):
        with self.con:
            self.con.execute("UPDATE usuarios SET rol = ? WHERE id = ?", (rol, uid))

    def set_activo(self, uid, activo):
        with self.con:
            self.con.execute("UPDATE usuarios SET activo = ? WHERE id = ?", (1 if activo else 0, uid))

    def admins_activos(self):
        return self.con.execute(
            "SELECT COUNT(*) FROM usuarios WHERE rol = 'admin' AND activo = 1").fetchone()[0]

    # --- auditoría con sellos encadenados --------------------------------------
    @staticmethod
    def _sello(prev, fecha, usuario, accion, detalle):
        return hashlib.sha256(f"{prev}|{fecha}|{usuario}|{accion}|{detalle}".encode("utf-8")).hexdigest()

    def auditar(self, usuario, accion, detalle=""):
        ahora = datetime.now().isoformat(timespec="seconds")
        fila = self.con.execute("SELECT sello FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()
        sello = self._sello(fila[0] if fila else "", ahora, usuario, accion, detalle)
        with self.con:
            self.con.execute(
                "INSERT INTO auditoria(fecha_hora, usuario, accion, detalle, sello) "
                "VALUES (?,?,?,?,?)", (ahora, usuario, accion, detalle, sello))

    def bitacora(self, limite=500):
        return self.con.execute(
            "SELECT * FROM auditoria ORDER BY id DESC LIMIT ?", (limite,)).fetchall()

    def verificar_bitacora(self):
        prev = ""
        for r in self.con.execute("SELECT * FROM auditoria ORDER BY id"):
            if self._sello(prev, r["fecha_hora"], r["usuario"], r["accion"], r["detalle"]) != r["sello"]:
                return False
            prev = r["sello"]
        return True

    # --- respaldos ----------------------------------------------------------
    def respaldar(self, destino):
        destino = Path(destino)
        destino.parent.mkdir(parents=True, exist_ok=True)
        copia = sqlite3.connect(destino)
        try:
            self.con.backup(copia)
        finally:
            copia.close()

    def respaldo_automatico(self, prefijo="auto", conservar=10):
        self.respaldar(K.RESPALDOS / f"{prefijo}_{datetime.now():%Y%m%d_%H%M%S}.db")
        for viejo in sorted(K.RESPALDOS.glob(f"{prefijo}_*.db"))[:-conservar]:
            try:
                viejo.unlink()
            except OSError:
                pass

    def cerrar(self):
        self.con.close()

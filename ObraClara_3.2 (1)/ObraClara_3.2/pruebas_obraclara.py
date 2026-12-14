"""
Pruebas automáticas de ObraClara (lógica, base de datos, seguridad, licencias, informes y migración).

Ejecutar:   python -m unittest pruebas_obraclara -v
No abren ventanas ni tocan tus datos reales: usan bases de datos temporales.
"""
import base64
import json
import sqlite3
import tempfile
import types
import unittest
from datetime import date, timedelta
from pathlib import Path

from obraclara_app import actualizaciones, config, legal, licencia
from obraclara_app.calculos import calcular, calcular_estimacion, totales
from obraclara_app.config import EJEMPLO, PERMISOS
from obraclara_app.datos import Datos
from obraclara_app.informes import generar_informe
from obraclara_app.utils import capitulo

o = types.SimpleNamespace(Datos=Datos, calcular=calcular, totales=totales, capitulo=capitulo,
                          PERMISOS=PERMISOS, EJEMPLO=EJEMPLO)

try:
    from cryptography.hazmat.primitives import serialization as _S
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    HAY_CRYPTO = True
except ImportError:                      # pragma: no cover
    HAY_CRYPTO = False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        config.RESPALDOS = self.tmp / "respaldos"
        self.d = o.Datos(self.tmp / "t.db")
        self.oid = self.d.crear_obra("Obra de prueba", contingencia=5)
        self.d.insertar_concepto(self.oid, "A01", "Concepto A", "m2", 100, 10)   # pres 1000
        self.cid = self.d.filas(self.oid)[0]["id"]

    def tearDown(self):
        self.d.cerrar()

    def calc(self):
        return [o.calcular(f) for f in self.d.filas(self.oid)]


class PruebasCalculo(Base):
    def test_sin_movimientos_es_pendiente(self):
        m = self.calc()[0]
        self.assertEqual(m["pres"], 1000)
        self.assertEqual(m["estado"], "PENDIENTE")

    def test_semaforo(self):
        self.d.agregar_avance(self.cid, 50, "2026-01-01")        # 50 % de avance
        self.d.agregar_gasto(self.cid, "Materiales", 500, "2026-01-01")
        self.assertEqual(self.calc()[0]["estado"], "VERDE")       # proy = 1000
        self.d.agregar_gasto(self.cid, "Materiales", 70, "2026-01-02")
        self.assertEqual(self.calc()[0]["estado"], "AMARILLO")    # proy = 1140 (+14 %)
        self.d.agregar_gasto(self.cid, "Materiales", 100, "2026-01-03")
        self.assertEqual(self.calc()[0]["estado"], "ROJO")        # proy = 1340

    def test_proyeccion(self):
        self.d.agregar_avance(self.cid, 25, "2026-01-01")
        self.d.agregar_gasto(self.cid, "Materiales", 300, "2026-01-01")
        self.assertAlmostEqual(self.calc()[0]["proy"], 1200)

    def test_orden_de_cambio_solo_cuenta_si_esta_aprobada(self):
        chid = self.d.agregar_cambio(self.cid, "2026-01-01", "Adicional", 200, "Pendiente")
        self.assertEqual(self.calc()[0]["pres"], 1000)
        self.d.estado_cambio(chid, "Aprobado")
        self.assertEqual(self.calc()[0]["pres"], 1200)
        self.d.estado_cambio(chid, "Rechazado")
        self.assertEqual(self.calc()[0]["pres"], 1000)

    def test_reserva_de_contingencia(self):
        self.d.agregar_avance(self.cid, 50, "2026-01-01")
        self.d.agregar_gasto(self.cid, "Materiales", 600, "2026-01-01")   # proy 1200
        t = o.totales(self.calc(), 5)
        self.assertAlmostEqual(t["reserva"], 50)
        self.assertTrue(t["fuera_reserva"])

    def test_capitulos(self):
        self.assertEqual(o.capitulo("B12"), "B")
        self.assertEqual(o.capitulo("123"), "General")


class PruebasDatos(Base):
    def test_obras_estan_aisladas(self):
        otra = self.d.crear_obra("Otra")
        self.d.insertar_concepto(otra, "A01", "Mismo código, otra obra", "m", 1, 1)
        self.assertEqual(len(self.d.filas(self.oid)), 1)
        self.assertEqual(len(self.d.filas(otra)), 1)

    def test_clave_repetida_en_la_misma_obra(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.d.insertar_concepto(self.oid, "A01", "Duplicado", "m", 1, 1)

    def test_eliminar_obra_borra_todo_en_cascada(self):
        self.d.agregar_avance(self.cid, 1, "2026-01-01")
        self.d.agregar_gasto(self.cid, "Otros", 10, "2026-01-01")
        self.d.eliminar_obra(self.oid)
        for tabla in ("conceptos", "avances", "gastos", "cambios"):
            self.assertEqual(self.d.con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0], 0)

    def test_respaldo(self):
        self.d.respaldo_automatico("prueba")
        self.assertEqual(len(list(config.RESPALDOS.glob("prueba_*.db"))), 1)

    def test_obra_de_ejemplo(self):
        oid = self.d.crear_obra_ejemplo()
        self.assertEqual(len(self.d.filas(oid)), len(o.EJEMPLO))
        self.assertTrue(self.d.cambios(oid))


class PruebasSeguridad(Base):
    def test_login_y_contrasenas(self):
        self.d.crear_usuario("Ana", "Ana López", "admin", "clave-segura-1")
        self.assertIsNotNone(self.d.verificar("ana", "clave-segura-1"))
        self.assertIsNone(self.d.verificar("ana", "incorrecta"))
        fila = self.d.con.execute("SELECT hash FROM usuarios").fetchone()[0]
        self.assertNotIn("clave-segura-1", fila)                 # nunca en texto plano

    def test_usuario_inactivo_no_entra(self):
        self.d.crear_usuario("beto", "Beto", "editor", "otra-clave-22")
        uid = self.d.usuarios()[0]["id"]
        self.d.set_activo(uid, False)
        self.assertIsNone(self.d.verificar("beto", "otra-clave-22"))

    def test_permisos_por_rol(self):
        self.assertNotIn("registrar", o.PERMISOS["lector"])
        self.assertIn("registrar", o.PERMISOS["editor"])
        self.assertNotIn("aprobar", o.PERMISOS["editor"])
        self.assertIn("aprobar", o.PERMISOS["admin"])

    def test_bitacora_detecta_alteraciones(self):
        self.d.auditar("ana", "accion1", "detalle 1")
        self.d.auditar("ana", "accion2", "detalle 2")
        self.assertTrue(self.d.verificar_bitacora())
        self.d.con.execute("UPDATE auditoria SET detalle = 'manipulado' WHERE id = 1")
        self.d.con.commit()
        self.assertFalse(self.d.verificar_bitacora())


class PruebasMigracion(unittest.TestCase):
    def test_migracion_desde_v2_conserva_los_datos(self):
        tmp = Path(tempfile.mkdtemp())
        config.RESPALDOS = tmp / "respaldos"
        ruta = tmp / "v2.db"
        con = sqlite3.connect(ruta)
        con.executescript("""
            CREATE TABLE conceptos(id INTEGER PRIMARY KEY AUTOINCREMENT, clave TEXT NOT NULL UNIQUE,
                concepto TEXT NOT NULL, unidad TEXT NOT NULL DEFAULT '', cantidad REAL NOT NULL,
                precio_unitario REAL NOT NULL);
            CREATE TABLE avances(id INTEGER PRIMARY KEY AUTOINCREMENT, concepto_id INTEGER NOT NULL
                REFERENCES conceptos(id) ON DELETE CASCADE, fecha TEXT NOT NULL, cantidad REAL NOT NULL,
                nota TEXT NOT NULL DEFAULT '');
            CREATE TABLE gastos(id INTEGER PRIMARY KEY AUTOINCREMENT, concepto_id INTEGER NOT NULL
                REFERENCES conceptos(id) ON DELETE CASCADE, fecha TEXT NOT NULL, tipo TEXT NOT NULL,
                monto REAL NOT NULL, nota TEXT NOT NULL DEFAULT '');
            CREATE TABLE config(clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
            INSERT INTO conceptos(clave, concepto, unidad, cantidad, precio_unitario)
                VALUES ('A01', 'Viejo', 'm2', 10, 5);
            INSERT INTO avances(concepto_id, fecha, cantidad) VALUES (1, '2026-01-01', 4);
            INSERT INTO gastos(concepto_id, fecha, tipo, monto) VALUES (1, '2026-01-01', 'Otros', 30);
            INSERT INTO config VALUES ('nombre', 'Mi obra anterior');
        """)
        con.commit()
        con.close()

        d = o.Datos(ruta)
        obras = d.obras()
        self.assertEqual(obras[0]["nombre"], "Mi obra anterior")
        m = o.calcular(d.filas(obras[0]["id"])[0])
        self.assertEqual((m["ejec"], m["real"]), (4, 30))
        self.assertEqual(d.con.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertTrue(list(config.RESPALDOS.glob("pre_migracion_*.db")))   # respaldo automático
        d.cerrar()


# ----------------------------------------------------------------------------
# LICENCIAS
# ----------------------------------------------------------------------------
def _par_de_claves():
    k = Ed25519PrivateKey.generate()
    pub = k.public_key().public_bytes(_S.Encoding.Raw, _S.PublicFormat.Raw)
    return k, licencia.b64e(pub)


def _emitir(k, **campos):
    datos = {"cliente": "Cliente de prueba", "plan": "pro", "vence": "2030-01-01", "maquina": "",
             "emitida": "2026-01-01"}
    datos.update(campos)
    payload = json.dumps(datos, separators=(",", ":"), sort_keys=True).encode()
    return f"{licencia.PREFIJO}-{licencia.b64e(payload)}.{licencia.b64e(k.sign(payload))}"


@unittest.skipUnless(HAY_CRYPTO, "falta la librería cryptography")
class PruebasLicencia(unittest.TestCase):
    def setUp(self):
        self.k, self.pub = _par_de_claves()
        self.marca = Path(tempfile.mkdtemp()) / "prueba.json"

    def prueba(self, hoy, inicio_bd=""):
        return licencia.control_prueba(inicio_bd, "", hoy=hoy, archivo=self.marca)

    def test_licencia_valida(self):
        d = licencia.leer_licencia(_emitir(self.k), self.pub)
        self.assertEqual((d["plan"], d["cliente"]), ("pro", "Cliente de prueba"))

    def test_texto_alterado_se_rechaza(self):
        texto = _emitir(self.k)
        cuerpo, firma = texto[4:].split(".")
        otro = _emitir(self.k, plan="enterprise").split("-", 1)[1].split(".")[0]
        with self.assertRaises(licencia.LicenciaInvalida):
            licencia.leer_licencia(f"OC1-{otro}.{firma}", self.pub)     # payload cambiado, firma vieja
        with self.assertRaises(licencia.LicenciaInvalida):
            licencia.leer_licencia(texto, _par_de_claves()[1])         # firmada por otro vendedor
        with self.assertRaises(licencia.LicenciaInvalida):
            licencia.leer_licencia("esto no es una licencia", self.pub)

    def test_licencia_atada_a_un_equipo(self):
        texto = _emitir(self.k, maquina="AAAA-BBBB-CCCC-DDDD")
        with self.assertRaises(licencia.LicenciaInvalida):
            licencia.leer_licencia(texto, self.pub, maquina="1111-2222-3333-4444")
        self.assertTrue(licencia.leer_licencia(texto, self.pub, maquina="AAAA-BBBB-CCCC-DDDD"))

    def test_licencia_vigente_y_vencida(self):
        hoy = date(2026, 12, 6)
        vigente = licencia.evaluar(_emitir(self.k, vence="2027-01-01"), self.prueba(hoy), clave_pub_b64=self.pub)
        self.assertEqual((vigente["modo"], vigente["lectura"], vigente["dias_restantes"]), ("licenciada", False, 26))
        vencida = licencia.evaluar(_emitir(self.k, vence="2026-12-01"), self.prueba(hoy), clave_pub_b64=self.pub)
        self.assertEqual((vencida["modo"], vencida["lectura"]), ("vencida", True))

    def test_prueba_de_30_dias(self):
        inicio = date(2026, 12, 1)
        dia1 = licencia.evaluar("", self.prueba(inicio))
        self.assertEqual((dia1["modo"], dia1["dias_restantes"]), ("prueba", config.DIAS_PRUEBA))
        fin = licencia.evaluar("", self.prueba(inicio + timedelta(days=config.DIAS_PRUEBA)))
        self.assertEqual((fin["modo"], fin["lectura"]), ("prueba_vencida", True))

    def test_borrar_la_base_no_reinicia_la_prueba(self):
        self.prueba(date(2026, 12, 1))
        despues = licencia.evaluar("", self.prueba(date(2026, 12, 21), inicio_bd=""))   # BD sin fecha
        self.assertEqual(despues["dias_restantes"], config.DIAS_PRUEBA - 20)

    def test_atrasar_el_reloj_no_extiende_la_prueba(self):
        self.prueba(date(2026, 12, 1))
        self.prueba(date(2026, 12, 25))
        atrasado = licencia.evaluar("", self.prueba(date(2026, 12, 3)))
        self.assertEqual(atrasado["dias_restantes"], config.DIAS_PRUEBA - 24)

    def test_limites_por_plan(self):
        hoy = date(2026, 12, 6)
        basic = licencia.evaluar(_emitir(self.k, plan="basic"), self.prueba(hoy), clave_pub_b64=self.pub)
        self.assertTrue(licencia.puede_agregar(basic, "obras", 0)[0])
        self.assertFalse(licencia.puede_agregar(basic, "obras", 1)[0])
        self.assertFalse(licencia.puede_agregar(basic, "usuarios", 1)[0])
        ent = licencia.evaluar(_emitir(self.k, plan="enterprise"), self.prueba(hoy), clave_pub_b64=self.pub)
        self.assertTrue(licencia.puede_agregar(ent, "obras", 9999)[0])

    def test_la_licencia_demo_incluida_funciona_con_la_clave_publica_de_la_app(self):
        demo = Path(__file__).resolve().parent / "herramientas_vendedor" / "licencia_demo_pro.lic"
        if not demo.exists():
            self.skipTest("no hay licencia demo")
        self.assertEqual(licencia.leer_licencia(demo.read_text())["plan"], "pro")


class PruebasActualizaciones(unittest.TestCase):
    def test_comparacion_de_versiones(self):
        self.assertTrue(actualizaciones.es_mas_nueva("3.10", "3.9"))
        self.assertTrue(actualizaciones.es_mas_nueva("4.0", "3.1"))
        self.assertFalse(actualizaciones.es_mas_nueva("3.1", "3.1"))
        self.assertFalse(actualizaciones.es_mas_nueva("3.0", "3.1"))

    def test_sin_direccion_o_direccion_insegura_no_consulta(self):
        self.assertIsNone(actualizaciones.consultar(""))
        self.assertIsNone(actualizaciones.consultar("ftp://servidor/version.json"))


class PruebasInformes(Base):
    def setUp(self):
        super().setUp()
        self.d.agregar_avance(self.cid, 50, "2026-01-01")
        self.d.agregar_gasto(self.cid, "Materiales", 777.77, "2026-01-01", proveedor="Proveedor Secreto SA")
        self.d.agregar_cambio(self.cid, "2026-01-02", "PENDIENTE-XYZ", 100, "Pendiente")
        self.d.agregar_cambio(self.cid, "2026-01-02", "APROBADO-ABC", 50, "Aprobado")

    def html(self, modo, **kw):
        obra = dict(self.d.obra(self.oid))
        return generar_informe(obra, self.calc(), self.d.cambios(self.oid), "ACME", "Ana", modo=modo, **kw)

    def test_informe_interno_muestra_costos(self):
        h = self.html("interno")
        self.assertIn("$777.77", h)
        self.assertIn("PENDIENTE-XYZ", h)

    def test_informe_para_cliente_oculta_costos_internos(self):
        h = self.html("cliente")
        for secreto in ("777.77", "Proveedor Secreto", "PENDIENTE-XYZ", "Proyección", "Sobrecosto", "CPI"):
            self.assertNotIn(secreto, h)
        self.assertIn("APROBADO-ABC", h)           # solo cambios aprobados
        self.assertIn("Informe de avance de obra", h)

    def test_logo_y_escape_de_html(self):
        self.d.editar_obra(self.oid, nombre="<script>alert(1)</script>")
        h = self.html("interno", logo=("image/png", "AAAA"))
        self.assertIn("data:image/png;base64,AAAA", h)
        self.assertNotIn("<script>alert(1)</script>", h)


class PruebasLegal(unittest.TestCase):
    def test_textos_incluyen_contacto_y_aviso_de_borrador(self):
        for texto in (legal.texto_eula(), legal.texto_privacidad()):
            self.assertIn("BORRADOR", texto)
            self.assertIn(config.SOPORTE_EMAIL, texto)
        self.assertTrue(legal.VERSION_TERMINOS)

    def test_planes_configurados(self):
        self.assertEqual(config.PLANES["basic"]["max_obras"], 1)
        self.assertIsNone(config.PLANES["enterprise"]["max_obras"])


# ----------------------------------------------------------------------------
# VERSIÓN 3.2: bitácora, estimaciones, evidencias, flujo mensual y migración 3 -> 4
# ----------------------------------------------------------------------------
class PruebasBitacoraEstimaciones(Base):
    def test_bitacora_ordenada_por_fecha(self):
        self.d.agregar_bitacora(self.oid, "2026-01-01", "Soleado", 5, "Avance", "Primera nota", "ana")
        self.d.agregar_bitacora(self.oid, "2026-01-03", "Lluvia", 0, "Incidencia", "Lluvia fuerte", "ana")
        notas = self.d.bitacora_obra(self.oid)
        self.assertEqual([n["nota"] for n in notas], ["Lluvia fuerte", "Primera nota"])
        self.assertEqual(len(self.d.bitacora_obra(self.oid, limite=1)), 1)

    def test_calculo_de_estimacion(self):
        e = calcular_estimacion(acumulado=1000, previo=0, anticipo_pct=30, retencion_pct=5, iva_pct=16)
        self.assertAlmostEqual(e["amortizacion"], 300)
        self.assertAlmostEqual(e["retencion"], 50)
        self.assertAlmostEqual(e["iva"], 0.16 * 650)
        self.assertAlmostEqual(e["total"], 650 * 1.16)
        with self.assertRaises(ValueError):
            calcular_estimacion(1000, 1000, 0, 0, 16)           # sin avance nuevo

    def test_estimaciones_consecutivas(self):
        self.d.editar_obra(self.oid, anticipo_pct=0, retencion_pct=0, iva_pct=0)
        self.d.agregar_avance(self.cid, 40, "2026-01-10")        # 40 × $10 = $400
        self.assertEqual(self.d.generar_estimacion(self.oid, "2026-01-15"), 1)
        self.d.agregar_avance(self.cid, 10, "2026-01-20")        # +$100
        self.assertEqual(self.d.generar_estimacion(self.oid, "2026-01-25"), 2)
        e1, e2 = self.d.estimaciones(self.oid)
        self.assertEqual((e1["bruto"], e2["bruto"], e2["acumulado"]), (400, 100, 500))
        with self.assertRaises(ValueError):                      # la fecha debe avanzar
            self.d.generar_estimacion(self.oid, "2026-01-25")
        self.assertEqual(self.d.eliminar_ultima_estimacion(self.oid), 2)
        self.assertEqual(len(self.d.estimaciones(self.oid)), 1)

    def test_evidencias_y_cascada(self):
        eid = self.d.agregar_evidencia(self.oid, self.cid, "2026-01-01", "Colado de losa", "obra_1/foto.jpg", "ana")
        ev = self.d.evidencias(self.oid)[0]
        self.assertEqual((ev["clave"], ev["archivo"]), ("A01", "obra_1/foto.jpg"))
        self.d.eliminar_concepto(self.cid)                       # el archivo queda como "(general)"
        self.assertEqual(self.d.evidencias(self.oid)[0]["clave"], "")
        self.d.eliminar_registro("evidencias", eid)
        self.assertEqual(self.d.evidencias(self.oid), [])

    def test_flujo_mensual(self):
        self.d.agregar_avance(self.cid, 10, "2026-01-05")
        self.d.agregar_avance(self.cid, 20, "2026-02-05")
        self.d.agregar_gasto(self.cid, "Materiales", 70, "2026-01-06")
        self.assertEqual(self.d.valor_por_mes(self.oid), [("2026-01", 100), ("2026-02", 200)])
        self.assertEqual(self.d.gasto_por_mes(self.oid), [("2026-01", 70)])

    def test_informe_para_cliente_incluye_estimaciones_pero_no_la_bitacora_interna(self):
        self.d.agregar_avance(self.cid, 50, "2026-01-01")
        self.d.generar_estimacion(self.oid, "2026-01-31")
        self.d.agregar_bitacora(self.oid, "2026-01-02", "Soleado", 3, "Incidencia", "NOTA-INTERNA-XYZ", "ana")
        obra = dict(self.d.obra(self.oid))
        args = (obra, self.calc(), self.d.cambios(self.oid), "ACME", "Ana")
        kw = dict(estimaciones=self.d.estimaciones(self.oid), bitacora=self.d.bitacora_obra(self.oid))
        cliente = generar_informe(*args, modo="cliente", **kw)
        interno = generar_informe(*args, modo="interno", **kw)
        self.assertIn("Estimaciones", cliente)
        self.assertNotIn("NOTA-INTERNA-XYZ", cliente)
        self.assertIn("NOTA-INTERNA-XYZ", interno)


class PruebasMigracionV3aV4(unittest.TestCase):
    def test_columnas_nuevas_se_agregan_sin_perder_datos(self):
        tmp = Path(tempfile.mkdtemp())
        config.RESPALDOS = tmp / "respaldos"
        ruta = tmp / "v3.db"
        con = sqlite3.connect(ruta)
        con.executescript("""
            CREATE TABLE obras(id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL,
                cliente TEXT NOT NULL DEFAULT '', responsable TEXT NOT NULL DEFAULT '',
                inicio TEXT NOT NULL DEFAULT '', fin TEXT NOT NULL DEFAULT '',
                contingencia REAL NOT NULL DEFAULT 0);
            INSERT INTO obras(nombre, contingencia) VALUES ('Obra v3', 7);
            CREATE TABLE conceptos(id INTEGER PRIMARY KEY AUTOINCREMENT,
                obra_id INTEGER NOT NULL REFERENCES obras(id) ON DELETE CASCADE, clave TEXT NOT NULL,
                concepto TEXT NOT NULL, unidad TEXT NOT NULL DEFAULT '', cantidad REAL NOT NULL,
                precio_unitario REAL NOT NULL, UNIQUE(obra_id, clave));
            INSERT INTO conceptos(obra_id, clave, concepto, cantidad, precio_unitario) VALUES (1, 'A01', 'X', 1, 1);
        """)
        con.commit()
        con.close()
        d = Datos(ruta)
        obra = d.obras()[0]
        self.assertEqual((obra["nombre"], obra["contingencia"], obra["anticipo_pct"], obra["iva_pct"]),
                         ("Obra v3", 7, 0, 16))
        self.assertEqual(len(d.filas(obra["id"])), 1)
        self.assertEqual(d.integridad, "ok")
        d.cerrar()


if __name__ == "__main__":
    unittest.main()

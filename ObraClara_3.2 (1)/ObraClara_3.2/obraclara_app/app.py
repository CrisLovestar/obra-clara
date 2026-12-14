"""Ventana principal de ObraClara."""
import base64
import csv
import os
import platform
import shutil
import sqlite3
import sys
import threading
import time
import webbrowser
from datetime import date, datetime
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import actualizaciones, legal, licencia
from .calculos import (calcular, clasificar_pct, por_capitulo, resumen_portafolio, tiempo_obra, totales)
from .config import *
from .datos import Datos
from .guia import guia
from .informes import generar_informe
from .utils import acumular, capitulo, dinero, dinero_corto, num, recortar, slug
from .widgets import (AsistentePrimerUso, DialogoLegal, Formulario, Splash, Tooltip, VentanaLicencia,
                      VentanaUsuarios, ayuda)


# ----------------------------------------------------------------------------
# APLICACIÓN
# ----------------------------------------------------------------------------
COLUMNAS = [  # id, encabezado, ancho, alineación
    ("clave", "Clave", 70, "w"),
    ("concepto", "Concepto", 250, "w"),
    ("unidad", "Unidad", 65, "center"),
    ("cantidad", "Cantidad", 85, "e"),
    ("ejecutado", "Ejecutado", 85, "e"),
    ("presupuesto", "Presupuesto", 110, "e"),
    ("avance", "Avance", 70, "e"),
    ("gastado", "Gastado", 110, "e"),
    ("proyeccion", "Proyección", 110, "e"),
    ("desviacion", "Desviación", 110, "e"),
    ("estado", "Estado", 115, "center"),
]
CLAVE_ORDEN = {
    "clave": "clave", "concepto": "concepto", "unidad": "unidad", "cantidad": "cant",
    "ejecutado": "ejec", "presupuesto": "pres", "avance": "av", "gastado": "real",
    "proyeccion": "proy", "desviacion": "desv", "estado": "sev",
}
AYUDAS_KPI = {
    "pres": "Lo que debería costar la obra: cantidad × precio unitario de cada concepto, más las "
            "órdenes de cambio aprobadas.",
    "real": "Suma de todos los gastos registrados hasta hoy.",
    "proy": "Costo final estimado si sigues gastando al mismo ritmo (gastado ÷ avance, por concepto).",
    "desv": "Proyección menos presupuesto. Rojo = te pasarás; verde = ahorro estimado.",
    "fis": "Porcentaje de obra construida, ponderado por el presupuesto de cada concepto.",
    "fin": "Porcentaje del presupuesto que ya se gastó. Si supera al avance físico, se gasta más "
           "rápido de lo que se construye.",
    "tmp": "Porcentaje del plazo (inicio a fin) que ya transcurrió. Requiere las fechas de la obra.",
}
CAMPOS_CONCEPTO = [
    ("clave", "Clave", "texto"),
    ("concepto", "Concepto", "texto"),
    ("unidad", "Unidad", "lista", UNIDADES),
    ("cantidad", "Cantidad total", "numero"),
    ("precio", "Precio unitario", "numero0"),
]


class App(tk.Tk):
    def __init__(self, archivo_lic=None):
        super().__init__()
        self.autenticado = False
        self.msg_inicio = None
        self.usuario = None
        # Escala de pantalla: evita que todo se vea chico o borroso en pantallas HD
        dpi = self.winfo_fpixels("1i")
        ESC[0] = min(max(dpi / 96, 1.0), 3.0)
        try:
            self.tk.call("tk", "scaling", dpi / 72)
        except tk.TclError:
            pass

        try:
            self.datos = Datos()
        except sqlite3.DatabaseError as e:
            LOG.exception("No se pudo abrir la base de datos")
            messagebox.showerror(APP, "No se pudo abrir la base de datos (¿archivo dañado?).\n\n"
                                      f"{e}\n\nRestaura un respaldo desde la carpeta 'respaldos'.")
            self.destroy()
            return
        self.cfg = self.datos.cfg()
        self._aplicar_ajustes()
        self._cargar_licencia()
        self.tema = self.cfg.get("tema", "claro")
        C.clear()
        C.update(TEMAS.get(self.tema, CLARO))
        self.configure(bg=C["bg"])
        self.title(self._titulo_ventana())

        self.withdraw()
        self._estilos()
        self._icono()
        t0 = time.time()
        splash = Splash(self, VERSION, self._icono_chico())
        time.sleep(max(0.0, 1.2 - (time.time() - t0)))
        splash.destroy()
        if not self._aceptar_terminos() or not self._iniciar_sesion():
            self.datos.cerrar()
            self.destroy()
            return
        self.autenticado = True
        if archivo_lic:
            self._importar_lic_inicial(archivo_lic)

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        ancho, alto = min(int(sw * 0.94), px(1500)), min(int(sh * 0.90), px(880))
        self.geometry(f"{ancho}x{alto}+{(sw - ancho) // 2}+{max((sh - alto) // 3, 0)}")
        self.minsize(min(px(1150), sw), min(px(680), sh))

        self.calc = []
        self.obra = {}
        self.obra_id = None
        self.obras_ids = []
        self.orden = ("clave", False)
        self.ultimos = []
        self.var_buscar = tk.StringVar()
        self.var_filtro = tk.StringVar(value="Todos")
        self.var_solo_sel = tk.BooleanVar(value=False)

        self._elegir_obra_inicial()
        self._atajos()
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self._construir()
        self.deiconify()
        self.refrescar()
        self._tras_inicio()

    # --------------------------------------------------- manejo de errores
    def report_callback_exception(self, exc, val, tb):
        LOG.error("Error inesperado", exc_info=(exc, val, tb))
        messagebox.showerror(APP, f"Ocurrió un error inesperado:\n\n{val}\n\n"
                                  "El detalle se guardó en obraclara.log")

    # ------------------------------------------- licencia, legal y marca
    def _edicion(self):
        return licencia.nombre_edicion(self.licencia)

    def _titulo_ventana(self):
        return f"{APP} · {self._edicion()}"

    def _icono(self):
        """Icono propio en la barra de título y en la barra de tareas (en lugar del de Python)."""
        ico, png = RECURSOS / "icono.ico", RECURSOS / "icono.png"
        if sys.platform == "win32" and ico.exists():
            try:
                self.iconbitmap(default=str(ico))
            except tk.TclError:
                LOG.info("No se pudo cargar %s", ico)
        try:
            self._img_icono = tk.PhotoImage(file=str(png))
            self.iconphoto(True, self._img_icono)
        except tk.TclError:
            self._img_icono = None
            LOG.info("No se encontró el icono en %s", RECURSOS)

    def _icono_chico(self):
        img = getattr(self, "_img_icono", None)
        self._img_icono_chico = img.subsample(2, 2) if img else None
        return self._img_icono_chico

    def _cargar_licencia(self):
        cfg = self.datos.cfg()
        self.prueba = licencia.control_prueba(cfg.get("prueba_inicio", ""), cfg.get("prueba_ultimo", ""))
        self.datos.set_cfg(prueba_inicio=self.prueba["inicio"].isoformat(),
                           prueba_ultimo=self.prueba["ultimo"].isoformat())
        self.licencia = licencia.evaluar(cfg.get("licencia", ""), self.prueba)

    def activar_licencia(self, texto):
        """Devuelve (ok, mensaje). No reconstruye la pantalla: lo hace quien la llama."""
        if not self._puede("licencia"):
            return False, "Solo un Administrador puede activar licencias."
        limpio = "".join((texto or "").split())
        try:
            datos = licencia.leer_licencia(limpio)
        except licencia.LicenciaInvalida as e:
            return False, str(e)
        estado = licencia.evaluar(limpio, self.prueba)
        if estado["modo"] != "licenciada":
            return False, f"Esta licencia ya venció ({datos['vence']}). Solicita una renovación."
        self.datos.set_cfg(licencia=limpio)
        self.licencia = estado
        self._audit("licencia_activada", f"{datos['cliente']} · {datos['plan']} · vence {datos['vence']}")
        return True, (f"Licencia activada: plan {PLANES[datos['plan']]['nombre']} para "
                      f"{datos['cliente']} (vence el {datos['vence']}).")

    def _importar_lic_inicial(self, ruta):
        try:
            ok, msg = self.activar_licencia(Path(ruta).read_text(encoding="utf-8"))
        except OSError as e:
            ok, msg = False, f"No se pudo leer el archivo de licencia: {e}"
        self.msg_inicio = msg
        self.title(self._titulo_ventana())

    def ver_licencia(self):
        VentanaLicencia(self)

    def _reconstruir_ui(self):
        idx = self.nb.index(self.nb.select()) if hasattr(self, "nb") else 0
        for w in self.winfo_children():
            w.destroy()
        self.configure(bg=C["bg"])
        self.title(self._titulo_ventana())
        self._construir()
        self.nb.select(min(idx, len(self.nb.tabs()) - 1))
        self.refrescar()

    def _aceptar_terminos(self):
        if self.cfg.get("eula_version") == legal.VERSION_TERMINOS:
            return True
        d = DialogoLegal(self, "Contrato de licencia de usuario final", legal.texto_eula(), aceptar=True)
        if not d.aceptado:
            return False
        self.datos.set_cfg(eula_version=legal.VERSION_TERMINOS,
                           eula_fecha=datetime.now().isoformat(timespec="seconds"))
        self.datos.auditar("(instalación)", "terminos_aceptados", legal.VERSION_TERMINOS)
        self.cfg = self.datos.cfg()
        return True

    def ver_eula(self):
        DialogoLegal(self, "Contrato de licencia de usuario final", legal.texto_eula())

    def ver_privacidad(self):
        DialogoLegal(self, "Aviso de privacidad", legal.texto_privacidad())

    def ver_soporte(self):
        if messagebox.askyesno("Soporte técnico",
                               legal.texto_soporte() + "\n\n¿Abrir tu programa de correo para escribirnos?"):
            webbrowser.open(f"mailto:{SOPORTE_EMAIL}?subject={APP}%20{VERSION}%20-%20Soporte")

    # --- logo de la empresa
    def _logo(self):
        b64 = self.cfg.get("logo_b64", "")
        return (self.cfg.get("logo_mime", "image/png"), b64) if b64 else None

    def elegir_logo(self):
        if not self._exige("ajustes", "cambiar el logo"):
            return
        ruta = filedialog.askopenfilename(title="Elige el logo (PNG o GIF)",
                                          filetypes=[("Imagen PNG o GIF", "*.png *.gif")])
        if not ruta:
            return
        crudo = Path(ruta).read_bytes()
        if len(crudo) > 2_000_000:
            messagebox.showerror(APP, "La imagen pesa más de 2 MB. Usa una más pequeña.")
            return
        b64 = base64.b64encode(crudo).decode()
        try:
            tk.PhotoImage(data=b64)
        except tk.TclError:
            messagebox.showerror(APP, "No se pudo leer la imagen. Usa un archivo PNG o GIF.")
            return
        self.datos.set_cfg(logo_b64=b64, logo_mime="image/png" if ruta.lower().endswith(".png") else "image/gif")
        self._audit("logo_cambiado", Path(ruta).name)
        self.refrescar()

    def quitar_logo(self):
        if self._exige("ajustes", "quitar el logo"):
            self.datos.set_cfg(logo_b64="")
            self._audit("logo_quitado")
            self.refrescar()

    def _pintar_logo(self):
        self._img_logo = None
        b64 = self.cfg.get("logo_b64", "")
        if b64:
            try:
                img = tk.PhotoImage(data=b64)
                f = max(1, -(-img.height() // px(48)))      # se reduce con enteros hasta ~48 px de alto
                self._img_logo = img.subsample(f, f) if f > 1 else img
            except tk.TclError:
                self._img_logo = None
        if self._img_logo:
            self.lbl_logo.configure(image=self._img_logo)
            self.lbl_logo.pack(anchor="w", before=self.lbl_empresa)
        else:
            self.lbl_logo.pack_forget()

    # --- asistente de primer uso y chequeo de versión
    def _tras_inicio(self):
        if getattr(self.datos, "integridad", "ok") != "ok":
            messagebox.showwarning(
                APP, "La revisión automática encontró problemas en la base de datos.\n\n"
                     "Se recomienda restaurar el último respaldo de la carpeta 'respaldos' "
                     "(copiándolo como obraclara_datos.db) y avisar a soporte.\n\n"
                     f"Detalle: {self.datos.integridad}")
        if self.msg_inicio:
            messagebox.showinfo(APP, self.msg_inicio)
            self.msg_inicio = None
            self._reconstruir_ui()
        if (self._puede("ajustes") and not self.cfg.get("onboarding_hecho") and not self.calc
                and self.obra.get("nombre") == "Mi primera obra"):
            self.after(300, self.asistente)
        self.buscar_actualizacion(manual=False)

    def asistente(self):
        if not self._exige("editar", "usar el asistente"):
            return
        r = AsistentePrimerUso(self, self.obra, self.cfg.get("empresa", ""),
                               MONEDA["simbolo"], MONEDA["codigo"]).resultado
        self.datos.set_cfg(onboarding_hecho="1")
        if not r:
            return
        if self._puede("ajustes"):
            self.datos.set_cfg(empresa=r["empresa"], moneda_simbolo=r["moneda_simbolo"],
                               moneda_codigo=r["moneda_codigo"])
        self.datos.editar_obra(self.obra_id, nombre=r["nombre"], cliente=r["cliente"],
                               responsable=r["responsable"], inicio=r["inicio"], fin=r["fin"],
                               contingencia=r["contingencia"])
        self._audit("asistente_completado", r["nombre"])
        self.refrescar()
        if r["modo"] == "importar":
            self.importar()
        elif r["modo"] == "ejemplo":
            self.ejemplo()
        else:
            self.nb.select(self.tab_conceptos)
            self.nuevo()

    def buscar_actualizacion(self, manual=True):
        url = self.cfg.get("url_actualizaciones") or URL_ACTUALIZACIONES
        if not url:
            if manual:
                messagebox.showinfo(APP, "No hay una dirección de actualizaciones configurada.\n"
                                         "El Administrador puede ponerla en Administración > Ajustes.")
            return
        self._res_update = []
        threading.Thread(target=lambda: self._res_update.append(actualizaciones.consultar(url) or {}),
                         daemon=True).start()
        self.after(1200, lambda: self._revisar_update(manual, 0))

    def _revisar_update(self, manual, intentos):
        if not self._res_update:
            if intentos < 8:
                self.after(1000, lambda: self._revisar_update(manual, intentos + 1))
            elif manual:
                messagebox.showinfo(APP, "No se pudo consultar (¿sin internet?).")
            return
        info = self._res_update[0]
        if not info:
            if manual:
                messagebox.showinfo(APP, "No se pudo consultar (¿sin internet?).")
        elif actualizaciones.es_mas_nueva(info["version"], VERSION):
            self._aviso_barra(f"Hay una versión nueva: {info['version']} (Ayuda > Buscar actualizaciones)")
            if messagebox.askyesno(APP, f"Hay una versión nueva de {APP}: {info['version']} "
                                        f"(tienes la {VERSION}).\n\n{info.get('notas', '')}\n\n"
                                        "¿Abrir la página de descarga?"):
                webbrowser.open(info.get("url") or SITIO_WEB)
        elif manual:
            messagebox.showinfo(APP, f"Ya tienes la versión más reciente ({VERSION}).")

    # ------------------------------------------------- ajustes y sesión
    def _aplicar_ajustes(self):
        c = self.cfg
        try:
            UMBRAL["verde"] = float(c.get("umbral_verde", UMBRAL["verde"]))
            UMBRAL["amarillo"] = float(c.get("umbral_amarillo", UMBRAL["amarillo"]))
        except ValueError:
            pass
        MONEDA["simbolo"] = c.get("moneda_simbolo", MONEDA["simbolo"])
        MONEDA["codigo"] = c.get("moneda_codigo", MONEDA["codigo"])

    def _iniciar_sesion(self):
        if not self.datos.hay_usuarios():
            messagebox.showinfo(
                f"Bienvenido a {APP} {self._edicion()}",
                "Primer arranque: crea la cuenta del Administrador.\n"
                "Con ella podrás dar de alta a los demás usuarios.")
            while True:
                r = Formulario(self, "Crear administrador", [
                    ("usuario", "Usuario", "texto"), ("nombre", "Nombre completo", "texto"),
                    ("clave", "Contraseña (mín. 8)", "clave_nueva"),
                    ("clave2", "Repite la contraseña", "clave")]).resultado
                if r is None:
                    return False
                if r["clave"] != r["clave2"]:
                    messagebox.showerror(APP, "Las contraseñas no coinciden.")
                    continue
                self.datos.crear_usuario(r["usuario"], r["nombre"], "admin", r["clave"])
                self.datos.auditar(r["usuario"].strip().lower(), "admin_creado", "Primer arranque")
                break
        for _ in range(5):
            r = Formulario(self, f"Iniciar sesión · {APP}", [
                ("usuario", "Usuario", "texto"), ("clave", "Contraseña", "clave")],
                ayuda=f"{APP} {self._edicion()} {VERSION}").resultado
            if r is None:
                return False
            u = self.datos.verificar(r["usuario"], r["clave"])
            if u:
                self.usuario = dict(u)
                self.datos.auditar(u["usuario"], "inicio_sesion")
                return True
            self.datos.auditar(r["usuario"].strip().lower() or "?", "inicio_sesion_fallido")
            messagebox.showerror(APP, "Usuario o contraseña incorrectos.")
        messagebox.showerror(APP, "Demasiados intentos fallidos. La aplicación se cerrará.")
        return False

    def cerrar_sesion(self):
        self._audit("cierre_sesion")
        self.withdraw()
        for w in self.winfo_children():
            w.destroy()
        self.config(menu=tk.Menu(self))
        if not self._iniciar_sesion():
            self._cerrar(salir_directo=True)
            return
        self._construir()
        self.deiconify()
        self.refrescar()

    def _puede(self, permiso):
        permisos = PERMISOS.get(self.usuario["rol"], set())
        if self.licencia["lectura"]:          # licencia o prueba vencida: solo consulta y exporta
            permisos = permisos & (P_LECTOR | {"respaldar", "licencia", "auditoria"})
        return permiso in permisos

    def _exige(self, permiso, accion="realizar esta acción"):
        if self._puede(permiso):
            return True
        if self.licencia["lectura"] and permiso in PERMISOS.get(self.usuario["rol"], set()):
            messagebox.showwarning(APP, "Tu licencia o periodo de prueba terminó y la aplicación está "
                                        "en modo SOLO LECTURA.\n\nPuedes consultar y exportar tus datos. "
                                        "Para volver a registrar información activa una licencia "
                                        "(Ayuda > Licencia).")
            return False
        messagebox.showwarning(APP, f"Tu rol ({ROLES[self.usuario['rol']]}) no permite {accion}.")
        return False

    def _audit(self, accion, detalle=""):
        if self.usuario:
            self.datos.auditar(self.usuario["usuario"], accion, detalle)

    def cambiar_mi_clave(self):
        r = Formulario(self, "Cambiar mi contraseña", [
            ("actual", "Contraseña actual", "clave"),
            ("nueva", "Nueva contraseña (mín. 8)", "clave_nueva"),
            ("nueva2", "Repite la nueva", "clave")]).resultado
        if not r:
            return
        if not self.datos.verificar(self.usuario["usuario"], r["actual"]):
            messagebox.showerror(APP, "La contraseña actual no es correcta.")
        elif r["nueva"] != r["nueva2"]:
            messagebox.showerror(APP, "Las contraseñas nuevas no coinciden.")
        else:
            self.datos.cambiar_password(self.usuario["id"], r["nueva"])
            self._audit("password_cambiada")
            messagebox.showinfo(APP, "Contraseña actualizada.")

    # ------------------------------------------------------------ estilos
    def _estilos(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=("Segoe UI", 10), background=C["bg"], foreground=C["texto"])
        st.configure("TNotebook", background=C["bg"], borderwidth=0)
        st.configure("TNotebook.Tab", padding=(px(14), px(8)), font=("Segoe UI", 10, "bold"),
                     background=C["tab"], foreground=C["suave"], borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected", C["card"])],
               foreground=[("selected", C["acento"])])
        st.configure("Treeview", rowheight=px(30), background=C["card"],
                     fieldbackground=C["card"], foreground=C["texto"], borderwidth=0,
                     font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background=C["enc"], foreground=C["texto"],
                     font=("Segoe UI", 10, "bold"), relief="flat", padding=(px(6), px(8)))
        st.map("Treeview.Heading", background=[("active", C["borde"])])
        st.configure("TButton", padding=(px(12), px(6)), background=C["enc"],
                     foreground=C["texto"], bordercolor=C["borde"], focuscolor=C["enc"])
        st.map("TButton", background=[("active", C["borde"])])
        st.configure("Accent.TButton", background=C["acento"], foreground="#ffffff",
                     font=("Segoe UI", 10, "bold"), bordercolor=C["acento"])
        st.map("Accent.TButton", background=[("active", "#2563eb")])
        st.configure("TEntry", fieldbackground=C["card"], foreground=C["texto"],
                     insertcolor=C["texto"], bordercolor=C["borde"], padding=px(4))
        st.configure("TCombobox", fieldbackground=C["card"], foreground=C["texto"],
                     background=C["enc"], arrowcolor=C["texto"], bordercolor=C["borde"],
                     padding=px(4))
        st.map("TCombobox", fieldbackground=[("readonly", C["card"])],
               foreground=[("readonly", C["texto"])])
        st.configure("TScrollbar", background=C["enc"], troughcolor=C["bg"],
                     arrowcolor=C["suave"], bordercolor=C["bg"])
        for nombre, color in (("Obra", C["acento"]), ("Fin", C["naranja"]), ("Tmp", "#8b5cf6")):
            st.configure(f"{nombre}.Horizontal.TProgressbar", troughcolor=C["enc"],
                         background=color, thickness=px(8), borderwidth=0)
        st.configure("TCheckbutton", background=C["card"], foreground=C["texto"])
        self.option_add("*TCombobox*Listbox.background", C["card"])
        self.option_add("*TCombobox*Listbox.foreground", C["texto"])
        self.option_add("*TCombobox*Listbox.selectBackground", C["acento"])

        def fijo(opcion):   # arreglo de colores de fila en algunas versiones de Tk
            return [e for e in st.map("Treeview", query_opt=opcion)
                    if e[:2] != ("!disabled", "!selected")]
        st.map("Treeview", foreground=fijo("foreground") + [("selected", "#ffffff")],
               background=fijo("background") + [("selected", C["acento"])])

    # ----------------------------------------------------------- menú
    def _menu(self):
        barra = tk.Menu(self)

        def cascada(titulo, items):
            m = tk.Menu(barra, tearoff=0)
            for it in items:
                if it is None:
                    m.add_separator()
                else:
                    m.add_command(label=it[0], command=it[1],
                                  accelerator=it[2] if len(it) > 2 else "")
            barra.add_cascade(label=titulo, menu=m)

        cascada("Archivo", [
            ("Importar Excel…", self.importar), ("Descargar plantilla…", self.plantilla), None,
            ("Informe ejecutivo (HTML/PDF)…", self.informe),
            ("Informe para cliente (sin costos internos)…", self.informe_cliente),
            ("Exportar Excel…", self.exportar, "Ctrl+E"),
            ("Exportar CSV…", self.exportar_csv), ("Copiar resumen", self.copiar_resumen), None,
            ("Respaldar base de datos…", self.respaldar), None,
            ("Cerrar sesión", self.cerrar_sesion), ("Salir", self._cerrar)])
        cascada("Obra", [
            ("Nueva obra…", self.nueva_obra), ("Datos de la obra…", self.datos_obra),
            ("Crear obra de ejemplo", self.ejemplo), None, ("Eliminar obra…", self.eliminar_obra)])
        cascada("Registro", [
            ("Nuevo concepto…", self.nuevo, "Ctrl+N"), ("Editar concepto…", self.editar),
            ("Eliminar concepto…", self.eliminar), None,
            ("Registrar avance…", self.avance), ("Registrar gasto…", self.gasto),
            ("Nueva orden de cambio…", self.nuevo_cambio),
            ("Nueva nota de bitácora…", self.nueva_nota), ("Generar estimación…", self.generar_estimacion),
            ("Agregar evidencia (foto o archivo)…", self.agregar_evidencia), None,
            ("Deshacer último", self.deshacer, "Ctrl+Z")])
        cascada("Administración", [
            ("Usuarios…", self.usuarios), ("Ajustes…", self.ajustes),
            ("Logo de la empresa…", self.elegir_logo), ("Quitar logo", self.quitar_logo),
            ("Licencia…", self.ver_licencia), None,
            ("Ver bitácora de auditoría", self._ir_auditoria), None,
            ("Cambiar mi contraseña…", self.cambiar_mi_clave)])
        cascada("Ver", [("Cambiar tema claro/oscuro", self.cambiar_tema),
                        ("Actualizar", self.refrescar, "F5")])
        cascada("Ayuda", [("Guía", lambda: self.nb.select(self.tab_guia)),
                          ("Asistente de primer uso…", self.asistente), None,
                          ("Licencia…", self.ver_licencia),
                          ("Contrato de licencia (EULA)", self.ver_eula),
                          ("Aviso de privacidad", self.ver_privacidad), None,
                          ("Soporte técnico…", self.ver_soporte),
                          ("Copiar información de diagnóstico", self.copiar_diagnostico),
                          ("Buscar actualizaciones", self.buscar_actualizacion),
                          ("Acerca de", self.acerca)])
        self.config(menu=barra)

    # ----------------------------------------------------------------- UI
    def _construir(self):
        self._estilos()
        self._menu()
        self._ui()

    def _ui(self):
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self._sidebar()

        main = tk.Frame(self, bg=C["bg"])
        main.grid(row=0, column=1, sticky="nsew", padx=px(14), pady=(px(12), px(4)))
        main.columnconfigure(0, weight=1)
        main.rowconfigure(3, weight=1)

        # encabezado con selector de obra
        head = tk.Frame(main, bg=C["bg"])
        head.grid(row=0, column=0, sticky="ew", pady=(0, px(10)))
        head.columnconfigure(0, weight=1)
        izq = tk.Frame(head, bg=C["bg"])
        izq.grid(row=0, column=0, sticky="w", padx=5)
        self.lbl_logo = tk.Label(izq, bg=C["bg"])
        self.lbl_empresa = tk.Label(izq, text="", bg=C["bg"], fg=C["acento"],
                                    font=("Segoe UI", 9, "bold"))
        self.lbl_empresa.pack(anchor="w")
        self.cb_obra = ttk.Combobox(izq, state="readonly", width=38, font=("Segoe UI", 14, "bold"))
        self.cb_obra.pack(anchor="w", pady=2)
        self.cb_obra.bind("<<ComboboxSelected>>", self._cambiar_obra)
        Tooltip(self.cb_obra, "Cambia de obra. Cada obra tiene sus propios conceptos, avances y gastos.")
        self.lbl_sub = tk.Label(izq, text="", bg=C["bg"], fg=C["suave"], font=("Segoe UI", 9))
        self.lbl_sub.pack(anchor="w")
        for col, (texto, cmd, tip) in enumerate([
                ("⚙ Datos de la obra", self.datos_obra, "Cliente, responsable, fechas y reserva de contingencia."),
                ("➕ Nueva obra", self.nueva_obra, "Crea otra obra; el portafolio las compara todas."),
                ("☀ / 🌙", self.cambiar_tema, "Cambia entre modo claro y modo oscuro.")], start=1):
            b = ttk.Button(head, text=texto, command=cmd)
            b.grid(row=0, column=col, padx=4)
            Tooltip(b, tip)

        # tarjetas
        fila = tk.Frame(main, bg=C["bg"])
        fila.grid(row=1, column=0, sticky="ew")
        self.kpi = {}
        for i, (clave, titulo, barra) in enumerate([
            ("pres", "Presupuesto vigente", None), ("real", "Gastado", None),
            ("proy", "Proyección final", None), ("desv", "Desviación", None),
            ("fis", "Avance físico", "Obra.Horizontal.TProgressbar"),
            ("fin", "Avance financiero", "Fin.Horizontal.TProgressbar"),
            ("tmp", "Tiempo", "Tmp.Horizontal.TProgressbar"),
        ]):
            self.kpi[clave] = self._tarjeta(fila, titulo, i, barra, AYUDAS_KPI.get(clave, ""))

        self.aviso = tk.Label(main, text="", anchor="w", font=("Segoe UI", 10, "bold"),
                              padx=px(14), pady=px(9))
        self.aviso.grid(row=2, column=0, sticky="ew", pady=(px(10), px(8)))

        self.nb = ttk.Notebook(main)
        self.nb.grid(row=3, column=0, sticky="nsew")
        self._tab_portafolio()
        self._tab_resumen()
        self._tab_conceptos()
        self._tab_cambios()
        self._tab_bitacora()
        self._tab_estimaciones()
        self._tab_evidencias()
        self._tab_graficas()
        self._tab_historial()
        self.t_aud = None
        if self._puede("auditoria"):
            self._tab_auditoria()
        self._tab_guia()
        self.nb.select(self.tab_resumen)

        self.barra = tk.Label(self, text="", anchor="w", bg=C["tab"], fg=C["suave"],
                              font=("Segoe UI", 9), padx=px(12), pady=px(4))
        self.barra.grid(row=1, column=0, columnspan=2, sticky="ew")
        self._aviso_barra(f"Sesión: {self.usuario['nombre']} ({ROLES[self.usuario['rol']]})  ·  "
                          f"{self.licencia['mensaje']}")

    def _tarjeta(self, padre, titulo, col, barra=None, ayuda_txt=""):
        f = tk.Frame(padre, bg=C["card"], highlightbackground=C["borde"], highlightthickness=1)
        f.grid(row=0, column=col, sticky="nsew", padx=4)
        padre.columnconfigure(col, weight=1, uniform="kpi")
        tk.Label(f, text=titulo.upper(), bg=C["card"], fg=C["suave"],
                 font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=px(12), pady=(px(10), 0))
        valor = tk.Label(f, text="-", bg=C["card"], fg=C["texto"], font=("Segoe UI", 15, "bold"))
        valor.pack(anchor="w", padx=px(12))
        sub = tk.Label(f, text="", bg=C["card"], fg=C["suave"], font=("Segoe UI", 8))
        sub.pack(anchor="w", padx=px(12), pady=(0, px(4) if barra else px(10)))
        pb = None
        if barra:
            pb = ttk.Progressbar(f, style=barra, maximum=100, length=px(100))
            pb.pack(fill="x", padx=px(12), pady=(0, px(10)))
        if ayuda_txt:
            for w in (f, valor, sub):
                Tooltip(w, ayuda_txt)
        return valor, sub, pb

    def _sidebar(self):
        lado = tk.Frame(self, bg=C["side"], width=px(222))
        lado.grid(row=0, column=0, sticky="ns")
        lado.grid_propagate(False)
        lado.pack_propagate(False)

        tk.Label(lado, text="🏗  ObraClara", bg=C["side"], fg="#ffffff",
                 font=("Segoe UI", 17, "bold")).pack(anchor="w", padx=px(18), pady=(px(18), 0))
        tk.Label(lado, text=f"{self._edicion()} · v{VERSION}", bg=C["side"], fg="#9fb0d6",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=px(20), pady=(0, px(8)))

        grupos = [
            ("ACCESOS RÁPIDOS", [
                ("📈  Registrar avance", self.avance),
                ("💲  Registrar gasto", self.gasto),
                ("📝  Nota de bitácora", self.nueva_nota),
                ("🔁  Nueva orden de cambio", self.nuevo_cambio),
                ("➕  Nuevo concepto", self.nuevo),
                ("📥  Importar Excel", self.importar),
                ("↩️  Deshacer último", self.deshacer),
            ]),
            ("REPORTES", [
                ("📑  Informe ejecutivo", self.informe),
                ("📊  Exportar Excel", self.exportar),
                ("📋  Copiar resumen", self.copiar_resumen),
            ]),
        ]
        for titulo, botones in grupos:
            tk.Label(lado, text=titulo, bg=C["side"], fg="#6f82b3",
                     font=("Segoe UI", 8, "bold")).pack(anchor="w", padx=px(20), pady=(px(10), 1))
            for texto, cmd in botones:
                b = tk.Button(lado, text=texto, command=cmd, anchor="w", relief="flat",
                              bg=C["side"], fg="#ffffff", activebackground=C["side_hover"],
                              activeforeground="#ffffff", font=("Segoe UI", 10),
                              padx=px(18), pady=px(4), bd=0, cursor="hand2")
                b.pack(fill="x")
                b.bind("<Enter>", lambda e, w=b: w.config(bg=C["side_hover"]))
                b.bind("<Leave>", lambda e, w=b: w.config(bg=C["side"]))

        # tarjeta de usuario (abajo)
        usr = tk.Frame(lado, bg=C["side_hover"])
        usr.pack(side="bottom", fill="x", padx=px(10), pady=px(12))
        tk.Label(usr, text=f"👤 {self.usuario['nombre']}", bg=C["side_hover"], fg="#ffffff",
                 font=("Segoe UI", 10, "bold"), anchor="w").pack(fill="x", padx=px(10), pady=(px(8), 0))
        tk.Label(usr, text=ROLES[self.usuario["rol"]], bg=C["side_hover"], fg="#9fb0d6",
                 font=("Segoe UI", 9), anchor="w").pack(fill="x", padx=px(10))
        tk.Button(usr, text="Cerrar sesión", command=self.cerrar_sesion, relief="flat",
                  bg=C["side_hover"], fg="#ffffff", activebackground=C["side"],
                  activeforeground="#ffffff", cursor="hand2", bd=0, anchor="w",
                  font=("Segoe UI", 9)).pack(fill="x", padx=px(10), pady=(0, px(8)))
        if self.licencia["modo"] != "licenciada":
            caja = tk.Frame(lado, bg="#7c2d12" if self.licencia["lectura"] else "#1e3a8a")
            caja.pack(side="bottom", fill="x", padx=px(10))
            tk.Label(caja, text=self.licencia["mensaje"], bg=caja["bg"], fg="#ffffff", wraplength=px(180),
                     justify="left", font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=px(10), pady=(px(8), 0))
            tk.Button(caja, text="Activar licencia", command=self.ver_licencia, relief="flat", bd=0,
                      bg="#ffffff", fg="#1b2540", cursor="hand2", font=("Segoe UI", 9, "bold"),
                      pady=px(3)).pack(fill="x", padx=px(10), pady=px(8))

    # ------------------------------------------------ utilidades de tablas
    def _crear_tabla(self, padre, columnas, alto=None):
        marco = tk.Frame(padre, bg=C["card"])
        marco.columnconfigure(0, weight=1)
        marco.rowconfigure(0, weight=1)
        extra = {"height": alto} if alto else {}
        t = ttk.Treeview(marco, columns=[c[0] for c in columnas], show="headings",
                         selectmode="browse", **extra)
        for cid, texto, ancho, anchor in columnas:
            t.heading(cid, text=texto)
            t.column(cid, width=px(ancho), anchor=anchor,
                     stretch=(cid in ("concepto", "cap", "detalle", "descripcion", "obra", "nota", "archivo")))
        sb = ttk.Scrollbar(marco, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        t.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        return marco, t

    def _tags_estado(self, tabla):
        for e in ESTADOS:
            tabla.tag_configure(e, background=C["bg_" + e])

    # -------------------------------------------------- pestaña Portafolio
    def _tab_portafolio(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Portafolio  ")
        self.tab_portafolio = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        self.lbl_port = tk.Label(tab, text="", bg=C["card"], fg=C["texto"],
                                 font=("Segoe UI", 11, "bold"), anchor="w")
        self.lbl_port.grid(row=0, column=0, sticky="ew", padx=px(12), pady=px(10))
        marco, self.t_port = self._crear_tabla(tab, [
            ("obra", "Obra", 220, "w"), ("cliente", "Cliente", 130, "w"),
            ("presupuesto", "Presupuesto", 115, "e"), ("gastado", "Gastado", 115, "e"),
            ("proyeccion", "Proyección", 115, "e"), ("desviacion", "Desviación", 115, "e"),
            ("fisico", "Físico", 65, "e"), ("financiero", "Financ.", 70, "e"),
            ("tiempo", "Tiempo", 65, "e"), ("estado", "Estado", 110, "center")])
        marco.grid(row=1, column=0, sticky="nsew", padx=px(10), pady=(0, px(6)))
        self._tags_estado(self.t_port)
        self.t_port.bind("<Double-1>", self._abrir_desde_portafolio)
        tk.Label(tab, text="Doble clic en una obra para abrirla.", bg=C["card"], fg=C["suave"],
                 font=("Segoe UI", 9)).grid(row=2, column=0, sticky="w", padx=px(12), pady=(0, px(8)))

    # --------------------------------------------------- pestaña Resumen
    def _tab_resumen(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Resumen  ")
        self.tab_resumen = tab
        tab.columnconfigure(0, weight=2, uniform="r")
        tab.columnconfigure(1, weight=3, uniform="r")
        tab.rowconfigure(0, weight=1)
        self.panel = tk.Canvas(tab, bg=C["card"], highlightthickness=0)
        self.panel.grid(row=0, column=0, sticky="nsew", padx=(px(6), 0), pady=px(6))
        self.panel.bind("<Configure>", lambda e: self._dibujar_panel())

        der = tk.Frame(tab, bg=C["card"])
        der.grid(row=0, column=1, sticky="nsew", padx=px(12), pady=px(6))
        der.columnconfigure(0, weight=1)
        der.rowconfigure(1, weight=1)
        der.rowconfigure(3, weight=1)
        tk.Label(der, text="Mayores sobrecostos", bg=C["card"], fg=C["texto"],
                 font=("Segoe UI", 11, "bold")).grid(row=0, column=0, sticky="w", pady=(px(6), px(4)))
        m1, self.t_top = self._crear_tabla(der, [
            ("clave", "Clave", 60, "w"), ("concepto", "Concepto", 200, "w"),
            ("pct", "% sobre pres.", 90, "e"), ("desv", "Desviación", 110, "e")])
        m1.grid(row=1, column=0, sticky="nsew")
        tk.Label(der, text="Resumen por capítulo", bg=C["card"], fg=C["texto"],
                 font=("Segoe UI", 11, "bold")).grid(row=2, column=0, sticky="w", pady=(px(12), px(4)))
        m2, self.t_cap = self._crear_tabla(der, [
            ("cap", "Capítulo", 80, "w"), ("n", "Conceptos", 75, "e"),
            ("pres", "Presupuesto", 105, "e"), ("real", "Gastado", 105, "e"),
            ("proy", "Proyección", 105, "e"), ("fis", "Avance", 65, "e")])
        m2.grid(row=3, column=0, sticky="nsew")

    # --------------------------------------------------- pestaña Conceptos
    def _tab_conceptos(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Conceptos  ")
        self.tab_conceptos = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)

        barra = tk.Frame(tab, bg=C["card"])
        barra.grid(row=0, column=0, columnspan=2, sticky="ew", padx=px(10), pady=px(10))
        tk.Label(barra, text="🔍", bg=C["card"], fg=C["texto"]).pack(side="left")
        self.entry_buscar = ttk.Entry(barra, textvariable=self.var_buscar, width=28)
        self.entry_buscar.pack(side="left", padx=(4, 14))
        Tooltip(self.entry_buscar, "Busca por clave o por nombre del concepto (Ctrl+F).")
        self.var_buscar.trace_add("write", lambda *a: self._pintar_tabla())
        tk.Label(barra, text="Estado:", bg=C["card"], fg=C["suave"]).pack(side="left")
        filtro = ttk.Combobox(barra, textvariable=self.var_filtro, state="readonly", width=16,
                              values=["Todos"] + [v[0] for v in ESTADOS.values()])
        filtro.pack(side="left", padx=6)
        filtro.bind("<<ComboboxSelected>>", lambda e: self._pintar_tabla())
        ttk.Button(barra, text="Limpiar", command=self._limpiar_filtros).pack(side="left", padx=6)
        self.lbl_cuenta = tk.Label(barra, text="", bg=C["card"], fg=C["suave"])
        self.lbl_cuenta.pack(side="right")

        cols = [c[0] for c in COLUMNAS]
        self.tabla = ttk.Treeview(tab, columns=cols, show="headings", selectmode="browse")
        for cid, texto, ancho, anchor in COLUMNAS:
            self.tabla.heading(cid, text=texto, command=lambda c=cid: self._ordenar(c))
            self.tabla.column(cid, width=px(ancho), anchor=anchor, stretch=(cid == "concepto"))
        self._tags_estado(self.tabla)
        sb = ttk.Scrollbar(tab, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=sb.set)
        self.tabla.grid(row=1, column=0, sticky="nsew", padx=(px(10), 0), pady=(0, px(10)))
        sb.grid(row=1, column=1, sticky="ns", pady=(0, px(10)), padx=(0, 6))
        self.tabla.bind("<Double-1>", self._doble_clic)
        self.tabla.bind("<Button-3>", self._menu_contextual)
        self.tabla.bind("<<TreeviewSelect>>", lambda e: self._pintar_historial())

        self.menu = tk.Menu(self, tearoff=0, bg=C["card"], fg=C["texto"],
                            activebackground=C["acento"], activeforeground="#ffffff")
        self.menu.add_command(label="📈  Registrar avance", command=self.avance)
        self.menu.add_command(label="💲  Registrar gasto", command=self.gasto)
        self.menu.add_command(label="🔁  Orden de cambio", command=self.nuevo_cambio)
        self.menu.add_separator()
        self.menu.add_command(label="✏️  Editar concepto", command=self.editar)
        self.menu.add_command(label="🗑  Eliminar concepto", command=self.eliminar)
        self.menu.add_separator()
        self.menu.add_command(label="🕘  Ver historial", command=self._ver_historial)

    # ----------------------------------------------------- pestaña Cambios
    def _tab_cambios(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Cambios  ")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        barra = tk.Frame(tab, bg=C["card"])
        barra.grid(row=0, column=0, sticky="ew", padx=px(10), pady=px(10))
        for texto, cmd in [("➕ Nueva orden de cambio", self.nuevo_cambio),
                           ("✔ Aprobar", lambda: self._resolver_cambio("Aprobado")),
                           ("✖ Rechazar", lambda: self._resolver_cambio("Rechazado")),
                           ("🗑 Eliminar", self._eliminar_cambio)]:
            ttk.Button(barra, text=texto, command=cmd).pack(side="left", padx=(0, 6))
        self.lbl_cambios = tk.Label(barra, text="", bg=C["card"], fg=C["suave"])
        self.lbl_cambios.pack(side="right")
        marco, self.t_cam = self._crear_tabla(tab, [
            ("fecha", "Fecha", 90, "w"), ("clave", "Clave", 60, "w"),
            ("concepto", "Concepto", 180, "w"), ("descripcion", "Descripción", 280, "w"),
            ("monto", "Monto", 110, "e"), ("estado", "Estado", 100, "center")])
        marco.grid(row=1, column=0, sticky="nsew", padx=px(10), pady=(0, px(10)))
        self.t_cam.tag_configure("Aprobado", background=C["bg_VERDE"])
        self.t_cam.tag_configure("Pendiente", background=C["bg_AMARILLO"])
        self.t_cam.tag_configure("Rechazado", background=C["bg_ROJO"])

    # ------------------------------ pestañas: bitácora, estimaciones, evidencias
    def _tab_bitacora(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Bitácora  ")
        self.tab_bitacora = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        barra = tk.Frame(tab, bg=C["card"])
        barra.grid(row=0, column=0, sticky="ew", padx=px(10), pady=px(10))
        for texto, cmd in [("➕ Nueva nota", self.nueva_nota), ("🗑 Eliminar", self.eliminar_nota)]:
            ttk.Button(barra, text=texto, command=cmd).pack(side="left", padx=(0, 6))
        self.lbl_bitacora = tk.Label(barra, text="", bg=C["card"], fg=C["suave"])
        self.lbl_bitacora.pack(side="right")
        marco, self.t_bit = self._crear_tabla(tab, [
            ("fecha", "Fecha", 90, "w"), ("tipo", "Tipo", 130, "w"), ("clima", "Clima", 90, "w"),
            ("personal", "Personal", 75, "e"), ("nota", "Nota", 420, "w"), ("usuario", "Registró", 110, "w")])
        marco.grid(row=1, column=0, sticky="nsew", padx=px(10), pady=(0, px(10)))

    def _tab_estimaciones(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Estimaciones  ")
        self.tab_estimaciones = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(2, weight=1)
        barra = tk.Frame(tab, bg=C["card"])
        barra.grid(row=0, column=0, sticky="ew", padx=px(10), pady=(px(10), 0))
        for texto, cmd in [("➕ Generar estimación", self.generar_estimacion),
                           ("🗑 Eliminar la última", self.eliminar_estimacion)]:
            ttk.Button(barra, text=texto, command=cmd).pack(side="left", padx=(0, 6))
        self.lbl_est_total = tk.Label(barra, text="", bg=C["card"], fg=C["suave"])
        self.lbl_est_total.pack(side="right")
        self.lbl_est_param = tk.Label(tab, text="", bg=C["card"], fg=C["suave"], anchor="w",
                                      font=("Segoe UI", 9))
        self.lbl_est_param.grid(row=1, column=0, sticky="ew", padx=px(12), pady=(px(2), px(8)))
        marco, self.t_est = self._crear_tabla(tab, [
            ("no", "No.", 50, "center"), ("corte", "Fecha de corte", 100, "w"),
            ("acum", "Acumulado", 120, "e"), ("bruto", "Importe bruto", 120, "e"),
            ("amort", "Amortización", 115, "e"), ("ret", "Retención", 105, "e"),
            ("iva", "IVA", 100, "e"), ("total", "Total a pagar", 130, "e")])
        marco.grid(row=2, column=0, sticky="nsew", padx=px(10), pady=(0, px(10)))

    def _tab_evidencias(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Evidencias  ")
        self.tab_evidencias = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        barra = tk.Frame(tab, bg=C["card"])
        barra.grid(row=0, column=0, sticky="ew", padx=px(10), pady=px(10))
        for texto, cmd in [("📷 Agregar foto o archivo", self.agregar_evidencia),
                           ("📂 Abrir", self.abrir_evidencia), ("🗑 Eliminar", self.eliminar_evidencia)]:
            ttk.Button(barra, text=texto, command=cmd).pack(side="left", padx=(0, 6))
        self.lbl_evidencias = tk.Label(barra, text="", bg=C["card"], fg=C["suave"])
        self.lbl_evidencias.pack(side="right")
        marco, self.t_evi = self._crear_tabla(tab, [
            ("fecha", "Fecha", 90, "w"), ("clave", "Concepto", 80, "w"),
            ("descripcion", "Descripción", 320, "w"), ("archivo", "Archivo", 260, "w"),
            ("usuario", "Registró", 110, "w")])
        marco.grid(row=1, column=0, sticky="nsew", padx=px(10), pady=(0, px(10)))
        self.t_evi.bind("<Double-1>", lambda e: self.abrir_evidencia())

    def _pintar_bitacora(self):
        if not hasattr(self, "t_bit"):
            return
        self.t_bit.delete(*self.t_bit.get_children())
        filas = self.datos.bitacora_obra(self.obra_id)
        for r in filas:
            self.t_bit.insert("", "end", iid=str(r["id"]), values=(
                r["fecha"], r["tipo"], r["clima"], r["personal"], r["nota"], r["usuario"]))
        self.lbl_bitacora.config(text=f"{len(filas)} notas")

    def _pintar_estimaciones(self):
        if not hasattr(self, "t_est"):
            return
        o = self.obra
        self.lbl_est_param.config(
            text=f"Anticipo {float(o.get('anticipo_pct') or 0):g}%   ·   Retención "
                 f"{float(o.get('retencion_pct') or 0):g}%   ·   IVA {float(o.get('iva_pct') or 0):g}%"
                 "     (se cambian en Datos de la obra)")
        self.t_est.delete(*self.t_est.get_children())
        filas = self.datos.estimaciones(self.obra_id)
        for e in filas:
            self.t_est.insert("", "end", iid=str(e["id"]), values=(
                e["numero"], e["fecha_corte"], dinero(e["acumulado"]), dinero(e["bruto"]),
                dinero(e["amortizacion"]), dinero(e["retencion"]), dinero(e["iva"]), dinero(e["total"])))
        self.lbl_est_total.config(
            text=f"{len(filas)} estimaciones   ·   Bruto {dinero_corto(sum(e['bruto'] for e in filas))}"
                 f"   ·   Total a pagar {dinero_corto(sum(e['total'] for e in filas))}")

    def _pintar_evidencias(self):
        if not hasattr(self, "t_evi"):
            return
        self.t_evi.delete(*self.t_evi.get_children())
        filas = self.datos.evidencias(self.obra_id)
        for r in filas:
            self.t_evi.insert("", "end", iid=str(r["id"]), values=(
                r["fecha"], r["clave"] or "(general)", r["descripcion"], Path(r["archivo"]).name,
                r["usuario"]))
        self.lbl_evidencias.config(text=f"{len(filas)} archivos")

    # ---------------------------------------------------- pestaña Gráficas
    def _tab_graficas(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Gráficas  ")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)
        self.lienzo = tk.Canvas(tab, bg=C["card"], highlightthickness=0)
        sb = ttk.Scrollbar(tab, orient="vertical", command=self.lienzo.yview)
        self.lienzo.configure(yscrollcommand=sb.set)
        self.lienzo.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.lienzo.bind("<Configure>", lambda e: self._dibujar_graficas())
        self.lienzo.bind("<MouseWheel>",
                         lambda e: self.lienzo.yview_scroll(int(-e.delta / 120), "units"))

    # --------------------------------------------------- pestaña Historial
    def _tab_historial(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Historial  ")
        self.tab_historial = tab
        tab.columnconfigure((0, 1), weight=1, uniform="h")
        tab.rowconfigure(2, weight=1)
        ttk.Checkbutton(tab, text="Mostrar solo el concepto seleccionado",
                        variable=self.var_solo_sel, command=self._pintar_historial
                        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=12, pady=10)
        tk.Label(tab, text="Avances registrados", bg=C["card"], fg=C["texto"],
                 font=("Segoe UI", 11, "bold")).grid(row=1, column=0, sticky="w", padx=12)
        tk.Label(tab, text="Gastos registrados", bg=C["card"], fg=C["texto"],
                 font=("Segoe UI", 11, "bold")).grid(row=1, column=1, sticky="w", padx=12)
        m1, self.t_av = self._crear_tabla(tab, [
            ("fecha", "Fecha", 90, "w"), ("clave", "Clave", 60, "w"),
            ("concepto", "Concepto", 170, "w"), ("cantidad", "Cantidad", 80, "e"),
            ("nota", "Nota", 120, "w")])
        m1.grid(row=2, column=0, sticky="nsew", padx=10, pady=4)
        m2, self.t_ga = self._crear_tabla(tab, [
            ("fecha", "Fecha", 85, "w"), ("clave", "Clave", 55, "w"),
            ("concepto", "Concepto", 130, "w"), ("tipo", "Tipo", 90, "w"),
            ("monto", "Monto", 90, "e"), ("proveedor", "Proveedor", 120, "w"),
            ("folio", "Folio", 70, "w")])
        m2.grid(row=2, column=1, sticky="nsew", padx=10, pady=4)
        ttk.Button(tab, text="Eliminar avance seleccionado",
                   command=lambda: self._borrar_registro("avances", self.t_av)
                   ).grid(row=3, column=0, sticky="w", padx=12, pady=10)
        ttk.Button(tab, text="Eliminar gasto seleccionado",
                   command=lambda: self._borrar_registro("gastos", self.t_ga)
                   ).grid(row=3, column=1, sticky="w", padx=12, pady=10)

    # -------------------------------------------------- pestaña Auditoría
    def _tab_auditoria(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Auditoría  ")
        self.tab_auditoria = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(1, weight=1)
        barra = tk.Frame(tab, bg=C["card"])
        barra.grid(row=0, column=0, sticky="ew", padx=px(10), pady=px(10))
        ttk.Button(barra, text="Exportar CSV", command=self.exportar_auditoria).pack(side="left")
        self.lbl_integridad = tk.Label(barra, text="", bg=C["card"], font=("Segoe UI", 10, "bold"))
        self.lbl_integridad.pack(side="left", padx=14)
        marco, self.t_aud = self._crear_tabla(tab, [
            ("fecha", "Fecha y hora", 150, "w"), ("usuario", "Usuario", 110, "w"),
            ("accion", "Acción", 170, "w"), ("detalle", "Detalle", 380, "w")])
        marco.grid(row=1, column=0, sticky="nsew", padx=px(10), pady=(0, px(10)))

    # ------------------------------------------------------- pestaña Guía
    def _tab_guia(self):
        tab = tk.Frame(self.nb, bg=C["card"])
        self.nb.add(tab, text="  Guía  ")
        self.tab_guia = tab
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)
        txt = tk.Text(tab, wrap="word", bg=C["card"], fg=C["texto"], relief="flat",
                      font=("Segoe UI", 10), padx=px(24), pady=px(16), spacing1=2, spacing3=4,
                      highlightthickness=0)
        sb = ttk.Scrollbar(tab, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        txt.tag_configure("h1", font=("Segoe UI", 15, "bold"), foreground=C["acento"],
                          spacing1=4, spacing3=8)
        txt.tag_configure("h2", font=("Segoe UI", 11, "bold"), foreground=C["acento"],
                          spacing1=16, spacing3=4)
        txt.tag_configure("b", font=("Segoe UI", 10, "bold"))
        txt.insert("end", f"Guía rápida de {APP} {self._edicion()}\n", "h1")
        txt.insert("end", "Qué hace cada función. Esta guía también va como hoja del Excel exportado.\n")
        seccion = None
        for sec, nombre, desc in guia():
            if sec != seccion:
                txt.insert("end", f"\n{sec}\n", "h2")
                seccion = sec
            txt.insert("end", f"•  {nombre}: ", "b")
            txt.insert("end", desc + "\n")
        txt.configure(state="disabled")

    # ----------------------------------------------------------- atajos
    def _atajos(self):
        self.bind("<Control-n>", lambda e: self.nuevo())
        self.bind("<Control-f>", lambda e: (self.nb.select(self.tab_conceptos),
                                            self.entry_buscar.focus_set()))
        self.bind("<Control-e>", lambda e: self.exportar())
        self.bind("<Control-z>", lambda e: self.deshacer())
        self.bind("<F5>", lambda e: self.refrescar())

    def _aviso_barra(self, texto):
        self.barra.config(text=f"  {texto}")

    def _cerrar(self, salir_directo=False):
        try:
            if not salir_directo and self.usuario:
                self._audit("cierre_aplicacion")
                self.datos.respaldo_automatico()
        except Exception:
            LOG.exception("No se pudo crear el respaldo automático")
        try:
            self.datos.cerrar()
        finally:
            self.destroy()

    def cambiar_tema(self):
        idx = self.nb.index(self.nb.select())
        self.tema = "oscuro" if self.tema == "claro" else "claro"
        self.datos.set_cfg(tema=self.tema)
        C.clear()
        C.update(TEMAS[self.tema])
        for w in self.winfo_children():
            w.destroy()
        self.configure(bg=C["bg"])
        self._construir()
        self.nb.select(min(idx, len(self.nb.tabs()) - 1))
        self.refrescar()

    def acerca(self):
        e = self.licencia
        messagebox.showinfo(
            f"Acerca de {APP}",
            f"{APP} {self._edicion()} · versión {VERSION}\n\n"
            "Control de presupuesto, avance, gastos y tiempo de obra.\n"
            "Multi-obra · Roles y permisos · Auditoría · Órdenes de cambio · Informes\n\n"
            f"Licencia: {e['mensaje']}\n"
            f"Soporte: {SOPORTE_EMAIL}\n\n"
            "Hecho con Python, Tkinter, SQLite y openpyxl.")

    # --------------------------------------------------------------- obras
    def _elegir_obra_inicial(self):
        obras = self.datos.obras()
        if not obras:
            oid = self.datos.crear_obra("Mi primera obra")
            self._audit("obra_creada", "Mi primera obra (automática)")
            obras = self.datos.obras()
        ids = [o["id"] for o in obras]
        try:
            guardada = int(self.cfg.get("obra_actual", ""))
        except ValueError:
            guardada = None
        self.obra_id = guardada if guardada in ids else ids[0]

    def _cambiar_obra(self, e=None):
        idx = self.cb_obra.current()
        if 0 <= idx < len(self.obras_ids):
            self.obra_id = self.obras_ids[idx]
            self.datos.set_cfg(obra_actual=self.obra_id)
            self.ultimos.clear()
            self.refrescar()

    def _abrir_desde_portafolio(self, e):
        fila = self.t_port.identify_row(e.y)
        if fila:
            self.obra_id = int(fila)
            self.datos.set_cfg(obra_actual=self.obra_id)
            self.ultimos.clear()
            self.refrescar()
            self.nb.select(self.tab_resumen)

    def nueva_obra(self):
        if not self._exige("editar", "crear obras"):
            return
        permitido, msg = licencia.puede_agregar(self.licencia, "obras", len(self.datos.obras()))
        if not permitido:
            messagebox.showinfo(APP, msg)
            return
        r = Formulario(self, "Nueva obra", [
            ("nombre", "Nombre de la obra", "texto"), ("cliente", "Cliente", "opcional"),
            ("responsable", "Responsable / residente", "opcional"),
            ("inicio", "Inicio (AAAA-MM-DD)", "fecha_op"), ("fin", "Fin (AAAA-MM-DD)", "fecha_op"),
            ("contingencia", "Reserva de contingencia (%)", "pct"),
            ("anticipo_pct", "Anticipo (% del contrato)", "pct"),
            ("retencion_pct", "Retención / fondo de garantía (%)", "pct"),
            ("iva_pct", "IVA (%)", "pct")],
            inicial={"contingencia": 0, "anticipo_pct": 0, "retencion_pct": 0, "iva_pct": 16}).resultado
        if not r or not self._fechas_ok(r):
            return
        oid = self.datos.crear_obra(r["nombre"], r["cliente"], r["responsable"], r["inicio"],
                                    r["fin"], r["contingencia"], r["anticipo_pct"], r["retencion_pct"],
                                    r["iva_pct"])
        self._audit("obra_creada", r["nombre"])
        self.obra_id = oid
        self.datos.set_cfg(obra_actual=oid)
        self.refrescar()

    def _fechas_ok(self, r):
        if r["inicio"] and r["fin"] and r["fin"] <= r["inicio"]:
            messagebox.showerror(APP, "La fecha de fin debe ser posterior a la de inicio.")
            return False
        return True

    def datos_obra(self):
        if not self._exige("editar", "editar los datos de la obra"):
            return
        r = Formulario(self, "Datos de la obra", [
            ("nombre", "Nombre de la obra", "texto"), ("cliente", "Cliente", "opcional"),
            ("responsable", "Responsable / residente", "opcional"),
            ("inicio", "Inicio (AAAA-MM-DD)", "fecha_op"), ("fin", "Fin (AAAA-MM-DD)", "fecha_op"),
            ("contingencia", "Reserva de contingencia (%)", "pct"),
            ("anticipo_pct", "Anticipo (% del contrato)", "pct"),
            ("retencion_pct", "Retención / fondo de garantía (%)", "pct"),
            ("iva_pct", "IVA (%)", "pct")], inicial=self.obra,
            ayuda="Las fechas activan Tiempo, SPI y el plan de la curva S.\n"
                  "La reserva avisa si la proyección la rebasa.").resultado
        if not r or not self._fechas_ok(r):
            return
        self.datos.editar_obra(self.obra_id, **r)
        self._audit("obra_editada", r["nombre"])
        self.refrescar()

    def eliminar_obra(self):
        if not self._exige("eliminar", "eliminar obras"):
            return
        if len(self.datos.obras()) <= 1:
            messagebox.showinfo(APP, "Debe existir al menos una obra.")
            return
        nombre = self.obra["nombre"]
        if messagebox.askyesno(APP, f"¿Eliminar la obra «{nombre}» con TODOS sus conceptos, "
                                    "avances, gastos y cambios?\n\nSe hará un respaldo antes.",
                               icon="warning"):
            self.datos.respaldo_automatico("pre_eliminar_obra")
            self.datos.eliminar_obra(self.obra_id)
            shutil.rmtree(ADJUNTOS / f"obra_{self.obra_id}", ignore_errors=True)
            self._audit("obra_eliminada", nombre)
            self._elegir_obra_inicial_forzada()
            self.refrescar()

    def _elegir_obra_inicial_forzada(self):
        self.obra_id = self.datos.obras()[0]["id"]
        self.datos.set_cfg(obra_actual=self.obra_id)
        self.ultimos.clear()

    def ejemplo(self):
        if not self._exige("editar", "crear obras"):
            return
        permitido, msg = licencia.puede_agregar(self.licencia, "obras", len(self.datos.obras()))
        if not permitido:
            messagebox.showinfo(APP, msg)
            return
        if messagebox.askyesno("Ejemplo", "Se creará una obra de ejemplo con avances, gastos y "
                                          "órdenes de cambio.\nNo se modifica ninguna obra existente.\n"
                                          "¿Continuar?"):
            self.obra_id = self.datos.crear_obra_ejemplo()
            self.datos.set_cfg(obra_actual=self.obra_id)
            self._audit("obra_ejemplo_creada")
            self.ultimos.clear()
            self.refrescar()

    # --------------------------------------------------------- refrescar
    def refrescar(self):
        self.cfg = self.datos.cfg()
        self._aplicar_ajustes()
        fila = self.datos.obra(self.obra_id)
        if fila is None:
            self._elegir_obra_inicial_forzada()
            fila = self.datos.obra(self.obra_id)
        self.obra = dict(fila)
        self.calc = [calcular(f) for f in self.datos.filas(self.obra_id)]
        self._pintar_encabezado()
        self._pintar_logo()
        self._pintar_kpis()
        self._pintar_tabla()
        self._pintar_historial()
        self._pintar_cambios()
        self._pintar_bitacora()
        self._pintar_estimaciones()
        self._pintar_evidencias()
        self._pintar_portafolio()
        self._pintar_auditoria()
        self._pintar_resumen()
        self._dibujar_graficas()

    def _pintar_encabezado(self):
        self.lbl_empresa.config(text=(self.cfg.get("empresa") or "").upper() or
                                f"{APP.upper()} {self._edicion().upper()}")
        obras = self.datos.obras()
        self.obras_ids = [o["id"] for o in obras]
        self.cb_obra["values"] = [o["nombre"] for o in obras]
        if self.obra_id in self.obras_ids:
            self.cb_obra.current(self.obras_ids.index(self.obra_id))
        partes = []
        if self.obra.get("cliente"):
            partes.append(f"Cliente: {self.obra['cliente']}")
        if self.obra.get("responsable"):
            partes.append(f"Responsable: {self.obra['responsable']}")
        t = tiempo_obra(self.obra)
        if t:
            partes.append(f"{t['ini']:%d/%m/%Y} → {t['fin']:%d/%m/%Y}")
            partes.append(f"Día {max(t['trans'], 0)} de {t['total']}")
        if not partes:
            partes = ["Configura cliente, responsable y fechas en «Datos de la obra»"]
        self.lbl_sub.config(text="   ·   ".join(partes))

    def _pintar_kpis(self):
        t = totales(self.calc, self.obra.get("contingencia"))
        k = self.kpi
        k["pres"][0].config(text=dinero_corto(t["pres"]))
        extra = f" · cambios {dinero_corto(t['ajustes'])}" if abs(t["ajustes"]) > 0.005 else ""
        k["pres"][1].config(text=f"{t['n']} conceptos{extra}")
        k["real"][0].config(text=dinero_corto(t["real"]))
        k["real"][1].config(text=f"{t['financiero']:.0%} del presupuesto")
        k["proy"][0].config(text=dinero_corto(t["proy"]))
        k["proy"][1].config(text="Si sigues a este ritmo")
        d = t["desv"]
        color = C["texto"] if abs(d) < 0.005 else ("#dc2626" if d > 0 else "#16a34a")
        k["desv"][0].config(text=dinero_corto(d), fg=color)
        k["desv"][1].config(text="Te pasarías" if d > 0.005 else
                            "Ahorro estimado" if d < -0.005 else "Sin desviación")
        k["fis"][0].config(text=f"{t['fisico']:.0%}")
        k["fis"][1].config(text="Obra construida")
        k["fis"][2]["value"] = min(t["fisico"], 1) * 100
        k["fin"][0].config(text=f"{t['financiero']:.0%}")
        k["fin"][1].config(text="Dinero gastado")
        k["fin"][2]["value"] = min(t["financiero"], 1) * 100

        tm = tiempo_obra(self.obra)
        if tm:
            k["tmp"][0].config(text=f"{tm['pct']:.0%}")
            k["tmp"][1].config(text=(f"Faltan {tm['restan']} días" if tm["restan"] >= 0
                                     else f"Vencida hace {-tm['restan']} días"))
            k["tmp"][2]["value"] = tm["pct"] * 100
        else:
            k["tmp"][0].config(text="-")
            k["tmp"][1].config(text="Configura las fechas")
            k["tmp"][2]["value"] = 0

        cpi = f"  ·  CPI {t['cpi']:.2f}" if t["cpi"] else ""
        spi, atraso = "", False
        if tm and tm["pct"] > 0.02:
            spi = f"  ·  SPI {t['fisico'] / tm['pct']:.2f}"
            atraso = t["fisico"] < tm["pct"] - 0.10
        c = t["conteo"]
        resumen = (f"     🟢 {c['VERDE']}   🟡 {c['AMARILLO']}   🔴 {c['ROJO']}   "
                   f"⚪ {c['PENDIENTE']}")
        if not self.calc:
            texto, fg, bg = ("Esta obra no tiene conceptos: importa un Excel o captúralos.",
                             C["suave"], C["neutro_bg"])
        elif not t["real"]:
            texto, fg, bg = "Aún no hay gastos registrados.", C["suave"], C["neutro_bg"]
        else:
            partes = []
            if t["fuera_reserva"]:
                partes.append("🚨 La proyección rebasa la reserva de contingencia")
            elif t["financiero"] > t["fisico"] * 1.10:
                partes.append("⚠ Se está gastando más rápido de lo que se construye")
            else:
                partes.append("✔ El gasto va acorde al avance")
            if atraso:
                partes.append("⏱ Atraso contra el calendario")
            malo = t["fuera_reserva"] or atraso or t["financiero"] > t["fisico"] * 1.10
            texto = "   ·   ".join(partes) + cpi + spi + resumen
            fg, bg = (C["mal"], C["mal_bg"]) if malo else (C["ok"], C["ok_bg"])
        self.aviso.config(text=texto, fg=fg, bg=bg)

    def _filtrados(self):
        txt = self.var_buscar.get().strip().lower()
        est = self.var_filtro.get()
        lista = [m for m in self.calc
                 if (not txt or txt in m["clave"].lower() or txt in m["concepto"].lower())
                 and (est == "Todos" or ESTADOS[m["estado"]][0] == est)]
        col, inverso = self.orden
        clave = CLAVE_ORDEN[col]
        lista.sort(key=lambda m: m[clave].lower() if isinstance(m[clave], str) else m[clave],
                   reverse=inverso)
        return lista

    def _pintar_tabla(self):
        if not hasattr(self, "tabla"):
            return
        previo = self.tabla.selection()
        self.tabla.delete(*self.tabla.get_children())
        lista = self._filtrados()
        for m in lista:
            self.tabla.insert("", "end", iid=str(m["id"]), tags=(m["estado"],), values=(
                m["clave"], m["concepto"], m["unidad"], f"{m['cant']:,.2f}",
                f"{m['ejec']:,.2f}", dinero(m["pres"]), f"{m['av']:.0%}", dinero(m["real"]),
                dinero(m["proy"]), dinero(m["desv"]), ESTADOS[m["estado"]][0]))
        if previo and self.tabla.exists(previo[0]):
            self.tabla.selection_set(previo[0])
        col, inverso = self.orden
        for cid, texto, _, _ in COLUMNAS:
            flecha = (" ▼" if inverso else " ▲") if cid == col else ""
            self.tabla.heading(cid, text=texto + flecha)
        self.lbl_cuenta.config(text=f"{len(lista)} de {len(self.calc)} conceptos")

    def _pintar_historial(self):
        if not hasattr(self, "t_av"):
            return
        cid = None
        if self.var_solo_sel.get():
            sel = self.tabla.selection()
            cid = int(sel[0]) if sel else -1
        for t in (self.t_av, self.t_ga):
            t.delete(*t.get_children())
        for r in self.datos.historial_avances(self.obra_id, cid):
            self.t_av.insert("", "end", iid=str(r["id"]), values=(
                r["fecha"], r["clave"], r["concepto"], f"{r['cantidad']:,.2f}", r["nota"]))
        for r in self.datos.historial_gastos(self.obra_id, cid):
            self.t_ga.insert("", "end", iid=str(r["id"]), values=(
                r["fecha"], r["clave"], r["concepto"], r["tipo"], dinero(r["monto"]),
                r["proveedor"], r["folio"]))

    def _pintar_cambios(self):
        if not hasattr(self, "t_cam"):
            return
        self.t_cam.delete(*self.t_cam.get_children())
        filas = self.datos.cambios(self.obra_id)
        for r in filas:
            self.t_cam.insert("", "end", iid=str(r["id"]), tags=(r["estado"],), values=(
                r["fecha"], r["clave"], r["concepto"], r["descripcion"], dinero(r["monto"]),
                r["estado"]))
        aprob = sum(r["monto"] for r in filas if r["estado"] == "Aprobado")
        pend = sum(r["monto"] for r in filas if r["estado"] == "Pendiente")
        self.lbl_cambios.config(text=f"Aprobado: {dinero(aprob)}   ·   Pendiente: {dinero(pend)}")

    def _pintar_portafolio(self):
        if not hasattr(self, "t_port"):
            return
        self.t_port.delete(*self.t_port.get_children())
        filas = resumen_portafolio(self.datos)
        for f in filas:
            t, o, tm = f["t"], f["obra"], f["tm"]
            self.t_port.insert("", "end", iid=str(f["id"]), tags=(f["estado"],), values=(
                o["nombre"], o["cliente"], dinero(t["pres"]), dinero(t["real"]), dinero(t["proy"]),
                dinero(t["desv"]), f"{t['fisico']:.0%}", f"{t['financiero']:.0%}",
                f"{tm['pct']:.0%}" if tm else "-", ESTADOS[f["estado"]][0]))
        pres = sum(f["t"]["pres"] for f in filas)
        real = sum(f["t"]["real"] for f in filas)
        proy = sum(f["t"]["proy"] for f in filas)
        self.lbl_port.config(text=(f"{len(filas)} obras   ·   Presupuesto {dinero_corto(pres)}   ·   "
                                   f"Gastado {dinero_corto(real)}   ·   Proyección {dinero_corto(proy)}"))

    def _pintar_auditoria(self):
        if not getattr(self, "t_aud", None):
            return
        self.t_aud.delete(*self.t_aud.get_children())
        for r in self.datos.bitacora():
            self.t_aud.insert("", "end", values=(r["fecha_hora"].replace("T", " "), r["usuario"],
                                                 r["accion"], r["detalle"]))
        ok = self.datos.verificar_bitacora()
        self.lbl_integridad.config(
            text="✔ Bitácora íntegra" if ok else "⚠ ¡La bitácora fue alterada!",
            fg=C["ok"] if ok else C["mal"])

    def _pintar_resumen(self):
        if not hasattr(self, "t_top"):
            return
        for t in (self.t_top, self.t_cap):
            t.delete(*t.get_children())
        peores = sorted((m for m in self.calc if m["desv"] > 0.005),
                        key=lambda m: m["desv"], reverse=True)[:8]
        for m in peores:
            self.t_top.insert("", "end", values=(m["clave"], m["concepto"], f"{m['pct']:+.0%}",
                                                 dinero(m["desv"])))
        for r in por_capitulo(self.calc):
            self.t_cap.insert("", "end", values=(
                r["cap"], r["n"], dinero(r["pres"]), dinero(r["real"]), dinero(r["proy"]),
                f"{r['fisico']:.0%}"))
        self._dibujar_panel()

    # ------------------------------------------------------ dibujo: panel
    def _dibujar_panel(self):
        cv = getattr(self, "panel", None)
        if cv is None:
            return
        cv.delete("all")
        w = max(cv.winfo_width(), px(380))
        t = totales(self.calc, self.obra.get("contingencia"))
        y = px(24)
        cv.create_text(px(16), y, text="Semáforo de conceptos", anchor="w",
                       font=("Segoe UI", 12, "bold"), fill=C["texto"])
        r = px(78)
        cx, cy = px(16) + r + px(14), y + px(30) + r
        grosor = px(26)
        total = t["n"]
        bbox = (cx - r, cy - r, cx + r, cy + r)
        if total == 0:
            cv.create_arc(*bbox, start=90, extent=-359.9, style="arc", outline=C["enc"], width=grosor)
        else:
            inicio = 90.0
            for e in ("VERDE", "AMARILLO", "ROJO", "PENDIENTE"):
                n = t["conteo"][e]
                if not n:
                    continue
                barrido = min(360.0 * n / total, 359.9)
                cv.create_arc(*bbox, start=inicio, extent=-barrido, style="arc",
                              outline=ESTADOS[e][1], width=grosor)
                inicio -= barrido
        cv.create_text(cx, cy - px(8), text=str(total), font=("Segoe UI", 20, "bold"), fill=C["texto"])
        cv.create_text(cx, cy + px(14), text="conceptos", font=("Segoe UI", 9), fill=C["suave"])
        ly = cy - px(46)
        for e in ("VERDE", "AMARILLO", "ROJO", "PENDIENTE"):
            lx = cx + r + px(34)
            cv.create_rectangle(lx, ly, lx + px(12), ly + px(12), fill=ESTADOS[e][1], width=0)
            cv.create_text(lx + px(20), ly + px(6), anchor="w", font=("Segoe UI", 10),
                           fill=C["texto"], text=f"{ESTADOS[e][0]}: {t['conteo'][e]}")
            ly += px(24)

        y = cy + r + px(46)
        cv.create_text(px(16), y, text="Avance: físico vs financiero vs tiempo", anchor="w",
                       font=("Segoe UI", 12, "bold"), fill=C["texto"])
        y += px(30)
        tm = tiempo_obra(self.obra)
        barras = [("Físico", t["fisico"], C["acento"]), ("Financiero", t["financiero"], C["naranja"])]
        if tm:
            barras.append(("Tiempo", tm["pct"], "#8b5cf6"))
        x0, x1 = px(96), w - px(70)
        for nombre, val, color in barras:
            cv.create_text(px(16), y + px(9), text=nombre, anchor="w", font=("Segoe UI", 10),
                           fill=C["texto"])
            cv.create_rectangle(x0, y, x1, y + px(18), fill=C["enc"], width=0)
            cv.create_rectangle(x0, y, x0 + (x1 - x0) * min(val, 1), y + px(18), fill=color, width=0)
            cv.create_text(x1 + px(8), y + px(9), text=f"{val:.0%}", anchor="w",
                           font=("Segoe UI", 10, "bold"), fill=C["texto"])
            y += px(34)

        y += px(8)
        lineas = []
        if t["cpi"]:
            lineas.append((f"CPI {t['cpi']:.2f}: " + ("cada peso rinde más de lo planeado."
                           if t["cpi"] >= 1 else "se gasta de más para lo construido."),
                           C["ok"] if t["cpi"] >= 1 else C["mal"]))
        if tm and tm["pct"] > 0.02:
            spi = t["fisico"] / tm["pct"]
            lineas.append((f"SPI {spi:.2f}: " + ("vas a tiempo o adelantado."
                           if spi >= 1 else "vas atrasado vs calendario."),
                           C["ok"] if spi >= 1 else C["mal"]))
        cont = float(self.obra.get("contingencia") or 0)
        if cont > 0 and self.calc:
            lineas.append((f"Reserva {cont:g}% = {dinero(t['reserva'])}: " +
                           ("la proyección la rebasa." if t["fuera_reserva"]
                            else "la proyección está dentro."),
                           C["mal"] if t["fuera_reserva"] else C["ok"]))
        if abs(t["ajustes"]) > 0.005:
            lineas.append((f"Órdenes de cambio aprobadas: {dinero(t['ajustes'])}.", C["texto"]))
        for texto, color in lineas:
            cv.create_text(px(16), y, text=texto, anchor="nw", width=w - px(32),
                           font=("Segoe UI", 10, "bold"), fill=color)
            y += px(26)

    # ----------------------------------------------------- dibujo: gráficas
    def _curva_s(self, cv, y, w):
        cv.create_text(px(20), y, text="Curva S: gastado vs valor construido (acumulado)",
                       anchor="w", font=("Segoe UI", 12, "bold"), fill=C["texto"])
        y += px(24)
        gasto = acumular(self.datos.serie_gasto(self.obra_id))
        valor = acumular(self.datos.serie_valor(self.obra_id))
        tm = tiempo_obra(self.obra)
        t = totales(self.calc, self.obra.get("contingencia"))
        fechas = [f for f, _ in gasto + valor] + [date.today()]
        if tm:
            fechas += [tm["ini"], tm["fin"]]
        if len(gasto) + len(valor) < 2 or max(fechas) == min(fechas):
            cv.create_text(px(20), y + px(10), anchor="w", fill=C["suave"], font=("Segoe UI", 10),
                           text="Registra avances y gastos en distintas fechas para ver la curva.")
            return y + px(50)
        izq, der = px(90), w - px(50)
        alto = px(250)
        f0, f1 = min(fechas), max(fechas)
        ymax = max([t["pres"]] + [v for _, v in gasto + valor]) * 1.08 or 1

        def X(d):
            return izq + (der - izq) * (d - f0).days / (f1 - f0).days

        def Y(v):
            return y + alto - alto * v / ymax

        for i in range(5):
            v = ymax * i / 4
            cv.create_line(izq, Y(v), der, Y(v), fill=C["enc"])
            cv.create_text(izq - px(8), Y(v), text=dinero_corto(v), anchor="e",
                           font=("Segoe UI", 8), fill=C["suave"])
        for d in (f0, f0 + (f1 - f0) / 2, f1):
            cv.create_text(X(d), y + alto + px(14), text=f"{d:%d/%m/%y}",
                           font=("Segoe UI", 8), fill=C["suave"])

        def linea(puntos, color):
            if len(puntos) >= 2:
                cv.create_line(*[c for p in puntos for c in p], fill=color, width=max(px(2), 2))
            for (a, b) in puntos:
                cv.create_oval(a - px(3), b - px(3), a + px(3), b + px(3), fill=color, width=0)

        if tm:
            cv.create_line(X(tm["ini"]), Y(0), X(tm["fin"]), Y(t["pres"]),
                           fill=C["suave"], dash=(6, 4), width=2)
        hoy = date.today()
        if f0 <= hoy <= f1:
            cv.create_line(X(hoy), y, X(hoy), y + alto, fill="#8b5cf6", dash=(3, 3))
            cv.create_text(X(hoy), y - px(6), text="Hoy", font=("Segoe UI", 8, "bold"), fill="#8b5cf6")
        linea([(X(d), Y(v)) for d, v in valor], C["acento"])
        linea([(X(d), Y(v)) for d, v in gasto], C["naranja"])

        ly = y + alto + px(32)
        for i, (nombre, color) in enumerate([("Valor construido", C["acento"]),
                                             ("Gastado", C["naranja"]), ("Plan lineal", C["suave"])]):
            xi = px(20) + i * px(170)
            cv.create_rectangle(xi, ly, xi + px(12), ly + px(12), fill=color, width=0)
            cv.create_text(xi + px(18), ly + px(6), text=nombre, anchor="w",
                           font=("Segoe UI", 9), fill=C["suave"])
        return ly + px(40)

    def _flujo_mensual(self, cv, y, w):
        cv.create_text(px(20), y, text="Flujo mensual: valor construido vs gastado", anchor="w",
                       font=("Segoe UI", 12, "bold"), fill=C["texto"])
        y += px(30)
        gas = dict(self.datos.gasto_por_mes(self.obra_id))
        val = dict(self.datos.valor_por_mes(self.obra_id))
        meses = sorted(set(gas) | set(val))[-18:]
        if not meses:
            cv.create_text(px(20), y, text="Sin movimientos todavía.", anchor="w", fill=C["suave"],
                           font=("Segoe UI", 10))
            return y + px(40)
        izq, der, alto = px(90), w - px(50), px(190)
        vmax = max([gas.get(m, 0) for m in meses] + [val.get(m, 0) for m in meses]) or 1
        for i in range(5):
            nivel = vmax * i / 4
            yy = y + alto - alto * i / 4
            cv.create_line(izq, yy, der, yy, fill=C["enc"])
            cv.create_text(izq - px(8), yy, text=dinero_corto(nivel), anchor="e", font=("Segoe UI", 8),
                           fill=C["suave"])
        paso = (der - izq) / len(meses)
        ancho = min(px(30), paso * 0.32)
        for i, m in enumerate(meses):
            xc = izq + paso * (i + 0.5)
            for j, (v, color) in enumerate(((val.get(m, 0), C["acento"]), (gas.get(m, 0), C["naranja"]))):
                xa = xc + (j - 1) * ancho
                alt = alto * v / vmax
                cv.create_rectangle(xa, y + alto - alt, xa + ancho, y + alto, fill=color, width=0)
            cv.create_text(xc, y + alto + px(14), text=f"{m[5:]}/{m[2:4]}", font=("Segoe UI", 8),
                           fill=C["suave"])
        ly = y + alto + px(34)
        for i, (nombre, color) in enumerate([("Valor construido", C["acento"]), ("Gastado", C["naranja"])]):
            xi = px(20) + i * px(170)
            cv.create_rectangle(xi, ly, xi + px(12), ly + px(12), fill=color, width=0)
            cv.create_text(xi + px(18), ly + px(6), text=nombre, anchor="w", font=("Segoe UI", 9),
                           fill=C["suave"])
        return ly + px(44)

    def _barras_h(self, cv, y, titulo, filas, x0, x1):
        cv.create_text(px(20), y, text=titulo, anchor="w", font=("Segoe UI", 12, "bold"),
                       fill=C["texto"])
        y += px(28)
        if not filas:
            cv.create_text(px(20), y, text="Sin datos.", anchor="w", fill=C["suave"],
                           font=("Segoe UI", 10))
            return y + px(34)
        vmax = max(v for _, v in filas) or 1
        colores = ["#3b82f6", "#f59e0b", "#10b981", "#8b5cf6", "#ef4444", "#14b8a6"]
        for i, (nombre, val) in enumerate(filas):
            cv.create_text(px(20), y + px(10), text=recortar(str(nombre), 34), anchor="w",
                           font=("Segoe UI", 10), fill=C["texto"])
            largo = max((x1 - x0) * val / vmax, 1)
            cv.create_rectangle(x0, y, x0 + largo, y + px(20), fill=colores[i % len(colores)], width=0)
            cv.create_text(x0 + largo + px(10), y + px(10), text=dinero(val), anchor="w",
                           font=("Segoe UI", 9), fill=C["suave"])
            y += px(32)
        return y + px(14)

    def _dibujar_graficas(self):
        if not hasattr(self, "lienzo"):
            return
        cv = self.lienzo
        cv.delete("all")
        w = max(cv.winfo_width(), px(800))
        y = self._curva_s(cv, px(24), w) + px(10)

        x0, x1 = px(300), w - px(160)
        cv.create_text(px(20), y, text="Presupuesto vs gastado vs proyección por concepto",
                       anchor="w", font=("Segoe UI", 12, "bold"), fill=C["texto"])
        y += px(26)
        for i, (nombre, color) in enumerate([("Presupuesto", C["acento"]), ("Gastado", C["naranja"]),
                                             ("Proyección (color del semáforo)", "#16a34a")]):
            xi = px(20) + i * px(170)
            cv.create_rectangle(xi, y, xi + px(12), y + px(12), fill=color, width=0)
            cv.create_text(xi + px(18), y + px(6), text=nombre, anchor="w",
                           font=("Segoe UI", 9), fill=C["suave"])
        y += px(28)
        if not self.calc:
            cv.create_text(px(20), y + px(10), anchor="w", fill=C["suave"], font=("Segoe UI", 10),
                           text="Esta obra aún no tiene conceptos.")
            y += px(40)
        vmax = max([m[k] for m in self.calc for k in ("pres", "real", "proy")] or [1]) or 1
        for m in self.calc:
            cv.create_text(px(20), y + px(14), anchor="w", font=("Segoe UI", 9), fill=C["texto"],
                           text=f"{m['clave']}  {recortar(m['concepto'], 32)}")
            for j, (k, color) in enumerate((("pres", C["acento"]), ("real", C["naranja"]),
                                            ("proy", ESTADOS[m["estado"]][1]))):
                largo = max((x1 - x0) * m[k] / vmax, 1)
                cv.create_rectangle(x0, y + j * px(10), x0 + largo, y + j * px(10) + px(8),
                                    fill=color, width=0)
            cv.create_text(x1 + px(12), y + px(14), anchor="w", font=("Segoe UI", 9), fill=C["suave"],
                           text=f"{dinero_corto(m['real'])} / {dinero_corto(m['pres'])}")
            y += px(42)

        y += px(14)
        y = self._flujo_mensual(cv, y, w)
        y = self._barras_h(cv, y, "Gasto por tipo",
                           [(r["nombre"], r["total"]) for r in self.datos.gasto_por_tipo(self.obra_id)],
                           x0, x1)
        y = self._barras_h(cv, y, "Gasto por proveedor (top 8)",
                           [(r["nombre"], r["total"])
                            for r in self.datos.gasto_por_proveedor(self.obra_id)[:8]], x0, x1)
        cv.configure(scrollregion=(0, 0, w, y + px(20)))

    # ----------------------------------------------------------- tabla
    def _ordenar(self, col):
        self.orden = (col, not self.orden[1]) if self.orden[0] == col else (col, False)
        self._pintar_tabla()

    def _limpiar_filtros(self):
        self.var_buscar.set("")
        self.var_filtro.set("Todos")
        self._pintar_tabla()

    def _doble_clic(self, e):
        if self.tabla.identify_row(e.y):
            self.avance()

    def _menu_contextual(self, e):
        fila = self.tabla.identify_row(e.y)
        if fila:
            self.tabla.selection_set(fila)
            self.menu.tk_popup(e.x_root, e.y_root)

    def _ver_historial(self):
        self.var_solo_sel.set(True)
        self._pintar_historial()
        self.nb.select(self.tab_historial)

    def _ir_auditoria(self):
        if self._exige("auditoria", "ver la bitácora de auditoría"):
            self.nb.select(self.tab_auditoria)

    def _seleccion(self):
        sel = self.tabla.selection()
        if not sel:
            messagebox.showinfo(APP, "Selecciona primero un concepto de la tabla.")
            self.nb.select(self.tab_conceptos)
            return None
        return int(sel[0])

    def _concepto(self, cid):
        return next((m for m in self.calc if m["id"] == cid), None)

    def _concepto_seleccionado(self):
        cid = self._seleccion()
        return self._concepto(cid) if cid is not None else None

    # ------------------------------------------------------- conceptos
    def nuevo(self):
        if not self._exige("editar", "crear conceptos"):
            return
        r = Formulario(self, "Nuevo concepto", CAMPOS_CONCEPTO,
                       ayuda="La clave debe ser única dentro de la obra (ejemplo: A01).").resultado
        if not r:
            return
        try:
            self.datos.insertar_concepto(self.obra_id, r["clave"], r["concepto"], r["unidad"],
                                         r["cantidad"], r["precio"])
        except sqlite3.IntegrityError:
            messagebox.showerror(APP, f"Ya existe un concepto con la clave {r['clave']} en esta obra.")
            return
        self._audit("concepto_creado", f"{self.obra['nombre']} · {r['clave']}")
        self.refrescar()
        self._aviso_barra(f"Concepto {r['clave']} agregado.")

    def editar(self):
        if not self._exige("editar", "editar conceptos"):
            return
        m = self._concepto_seleccionado()
        if not m:
            return
        r = Formulario(self, f"Editar concepto {m['clave']}", CAMPOS_CONCEPTO, inicial={
            "clave": m["clave"], "concepto": m["concepto"], "unidad": m["unidad"],
            "cantidad": m["cant"], "precio": m["pu"]}).resultado
        if not r:
            return
        try:
            self.datos.editar_concepto(m["id"], r["clave"], r["concepto"], r["unidad"],
                                       r["cantidad"], r["precio"])
        except sqlite3.IntegrityError:
            messagebox.showerror(APP, f"Ya existe otro concepto con la clave {r['clave']}.")
            return
        self._audit("concepto_editado", f"{m['clave']} → {r['clave']}")
        self.refrescar()
        self._aviso_barra(f"Concepto {r['clave']} actualizado.")

    def eliminar(self):
        if not self._exige("eliminar", "eliminar conceptos"):
            return
        m = self._concepto_seleccionado()
        if m and messagebox.askyesno(
                APP, f"¿Eliminar {m['clave']} - {m['concepto']}?\n\n"
                     "También se borrará su historial de avances, gastos y cambios."):
            self.datos.respaldo_automatico("pre_eliminar_concepto")
            self.datos.eliminar_concepto(m["id"])
            self._audit("concepto_eliminado", m["clave"])
            self.refrescar()
            self._aviso_barra(f"Concepto {m['clave']} eliminado.")

    def avance(self):
        if not self._exige("registrar", "registrar avances"):
            return
        m = self._concepto_seleccionado()
        if not m:
            return
        r = Formulario(
            self, f"Registrar avance · {m['clave']}",
            [("cantidad", f"Cantidad ejecutada ({m['unidad'] or 'unidades'})", "numero"),
             ("fecha", "Fecha (AAAA-MM-DD)", "fecha"), ("nota", "Nota (opcional)", "opcional")],
            inicial={"fecha": date.today().isoformat()},
            ayuda=f"{m['concepto']}\nLlevas {m['ejec']:,.2f} de {m['cant']:,.2f} ({m['av']:.0%}).").resultado
        if not r:
            return
        if m["ejec"] + r["cantidad"] > m["cant"] * 1.0001 and not messagebox.askyesno(
                APP, "Con este avance superas la cantidad total del concepto.\n¿Registrarlo de todos modos?"):
            return
        rid = self.datos.agregar_avance(m["id"], r["cantidad"], r["fecha"], r["nota"])
        self.ultimos.append(("avances", rid, m["clave"]))
        self._audit("avance_registrado", f"{m['clave']} +{r['cantidad']:g}")
        self.refrescar()
        self._aviso_barra(f"Avance registrado en {m['clave']}.")

    def gasto(self):
        if not self._exige("registrar", "registrar gastos"):
            return
        m = self._concepto_seleccionado()
        if not m:
            return
        r = Formulario(
            self, f"Registrar gasto · {m['clave']}",
            [("tipo", "Tipo de gasto", "lista", TIPOS_GASTO),
             ("monto", f"Monto ({MONEDA['simbolo']})", "numero"),
             ("proveedor", "Proveedor (opcional)", "opcional"),
             ("folio", "Folio / factura (opcional)", "opcional"),
             ("fecha", "Fecha (AAAA-MM-DD)", "fecha"), ("nota", "Nota (opcional)", "opcional")],
            inicial={"tipo": TIPOS_GASTO[0], "fecha": date.today().isoformat()},
            ayuda=f"{m['concepto']}\nGastado: {dinero(m['real'])} de {dinero(m['pres'])}.").resultado
        if not r:
            return
        rid = self.datos.agregar_gasto(m["id"], r["tipo"], r["monto"], r["fecha"], r["nota"],
                                       r["proveedor"], r["folio"])
        self.ultimos.append(("gastos", rid, m["clave"]))
        self._audit("gasto_registrado", f"{m['clave']} {dinero(r['monto'])} {r['proveedor']}".strip())
        self.refrescar()
        self._aviso_barra(f"Gasto registrado en {m['clave']}.")

    def deshacer(self):
        if not self._exige("registrar", "deshacer registros"):
            return
        if not self.ultimos:
            self._aviso_barra("No hay nada que deshacer en esta sesión.")
            return
        tabla, rid, clave = self.ultimos.pop()
        self.datos.eliminar_registro(tabla, rid)
        self._audit("registro_deshecho", f"{tabla} {clave}")
        self.refrescar()
        self._aviso_barra(f"Se deshizo el último {'avance' if tabla == 'avances' else 'gasto'} de {clave}.")

    def _borrar_registro(self, tabla, widget):
        if not self._exige("eliminar", "eliminar registros del historial"):
            return
        sel = widget.selection()
        if not sel:
            messagebox.showinfo(APP, "Selecciona primero un registro de la lista.")
            return
        if messagebox.askyesno(APP, "¿Eliminar este registro?"):
            self.datos.eliminar_registro(tabla, int(sel[0]))
            self._audit("registro_eliminado", f"{tabla} #{sel[0]}")
            self.refrescar()
            self._aviso_barra("Registro eliminado.")

    # --------------------------------------------------- órdenes de cambio
    def nuevo_cambio(self):
        if not self._exige("proponer", "proponer órdenes de cambio"):
            return
        if not self.calc:
            messagebox.showinfo(APP, "Primero agrega conceptos a la obra.")
            return
        sel = self.tabla.selection()
        previo = self._concepto(int(sel[0]))["clave"] if sel else self.calc[0]["clave"]
        campos = [("clave", "Concepto afectado (clave)", "lista", [m["clave"] for m in self.calc], "ro"),
                  ("descripcion", "Descripción del cambio", "texto"),
                  ("monto", "Monto (+ aditiva / − deductiva)", "numero_neg"),
                  ("fecha", "Fecha (AAAA-MM-DD)", "fecha")]
        if self._puede("aprobar"):
            campos.append(("estado", "Estado", "lista", ESTADOS_CAMBIO, "ro"))
        r = Formulario(self, "Nueva orden de cambio", campos,
                       inicial={"clave": previo, "fecha": date.today().isoformat(), "estado": "Pendiente"},
                       ayuda="Solo las órdenes Aprobadas modifican el presupuesto.").resultado
        if not r:
            return
        m = next((x for x in self.calc if x["clave"] == r["clave"]), None)
        if not m:
            messagebox.showerror(APP, "Esa clave no existe en la obra.")
            return
        estado = r.get("estado") or "Pendiente"
        self.datos.agregar_cambio(m["id"], r["fecha"], r["descripcion"], r["monto"], estado)
        self._audit("cambio_creado", f"{m['clave']} {dinero(r['monto'])} [{estado}]")
        self.refrescar()
        self.nb.select(self.nb.tabs()[3])
        self._aviso_barra("Orden de cambio registrada.")

    def _cambio_seleccionado(self):
        sel = self.t_cam.selection()
        if not sel:
            messagebox.showinfo(APP, "Selecciona una orden de cambio de la lista.")
            return None
        return int(sel[0])

    def _resolver_cambio(self, estado):
        if not self._exige("aprobar", "aprobar o rechazar órdenes de cambio"):
            return
        chid = self._cambio_seleccionado()
        if chid is not None:
            self.datos.estado_cambio(chid, estado)
            self._audit("cambio_" + estado.lower(), f"#{chid}")
            self.refrescar()

    def _eliminar_cambio(self):
        if not self._exige("eliminar", "eliminar órdenes de cambio"):
            return
        chid = self._cambio_seleccionado()
        if chid is not None and messagebox.askyesno(APP, "¿Eliminar esta orden de cambio?"):
            self.datos.eliminar_registro("cambios", chid)
            self._audit("cambio_eliminado", f"#{chid}")
            self.refrescar()

    # ------------------------------------------------- bitácora de obra
    def nueva_nota(self):
        if not self._exige("registrar", "registrar notas de bitácora"):
            return
        r = Formulario(self, "Nueva nota de bitácora", [
            ("fecha", "Fecha (AAAA-MM-DD)", "fecha"),
            ("tipo", "Tipo de nota", "lista", TIPOS_BITACORA, "ro"),
            ("clima", "Clima", "lista", CLIMAS, "ro"),
            ("personal", "Personal en obra (personas)", "numero0"),
            ("nota", "Nota / descripción", "texto")],
            inicial={"fecha": date.today().isoformat(), "tipo": "Avance", "clima": "Soleado",
                     "personal": 0},
            ayuda="Registro cronológico de lo que ocurre en la obra: avances, incidencias, visitas, "
                  "instrucciones, entregas.").resultado
        if not r:
            return
        self.datos.agregar_bitacora(self.obra_id, r["fecha"], r["clima"], int(r["personal"]), r["tipo"],
                                    r["nota"], self.usuario["usuario"])
        self._audit("bitacora_nota", f"{r['tipo']}: {recortar(r['nota'], 60)}")
        self.refrescar()
        self.nb.select(self.tab_bitacora)

    def eliminar_nota(self):
        if not self._exige("eliminar", "eliminar notas de bitácora"):
            return
        sel = self.t_bit.selection()
        if not sel:
            messagebox.showinfo(APP, "Selecciona una nota de la lista.")
        elif messagebox.askyesno(APP, "La bitácora es un registro histórico.\n¿Eliminar de todos modos esta nota?"):
            self.datos.eliminar_registro("bitacora", int(sel[0]))
            self._audit("bitacora_nota_eliminada", f"#{sel[0]}")
            self.refrescar()

    # ------------------------------------------------------ estimaciones
    def generar_estimacion(self):
        if not self._exige("registrar", "generar estimaciones"):
            return
        previas = self.datos.estimaciones(self.obra_id)
        r = Formulario(self, f"Generar estimación No. {len(previas) + 1}", [
            ("fecha", "Fecha de corte (AAAA-MM-DD)", "fecha")],
            inicial={"fecha": date.today().isoformat()},
            ayuda="Cobra el avance ejecutado hasta la fecha de corte, menos lo ya estimado antes.\n"
                  "Usa el anticipo, retención e IVA de «Datos de la obra».").resultado
        if not r:
            return
        try:
            n = self.datos.generar_estimacion(self.obra_id, r["fecha"], self.usuario["usuario"])
        except ValueError as e:
            messagebox.showerror(APP, str(e))
            return
        self._audit("estimacion_generada", f"No. {n} al {r['fecha']}")
        self.refrescar()
        self.nb.select(self.tab_estimaciones)
        self._aviso_barra(f"Estimación No. {n} generada.")

    def eliminar_estimacion(self):
        if not self._exige("eliminar", "eliminar estimaciones"):
            return
        if not self.datos.estimaciones(self.obra_id):
            messagebox.showinfo(APP, "Esta obra no tiene estimaciones.")
        elif messagebox.askyesno(APP, "Solo se puede eliminar la ÚLTIMA estimación. ¿Eliminarla?"):
            n = self.datos.eliminar_ultima_estimacion(self.obra_id)
            self._audit("estimacion_eliminada", f"No. {n}")
            self.refrescar()

    # --------------------------------------------------------- evidencias
    def agregar_evidencia(self):
        if not self._exige("registrar", "adjuntar evidencias"):
            return
        ruta = filedialog.askopenfilename(
            title="Elige la foto o el archivo",
            filetypes=[("Fotos y documentos", "*.jpg *.jpeg *.png *.gif *.bmp *.webp *.heic *.pdf"),
                       ("Todos los archivos", "*.*")])
        if not ruta:
            return
        origen = Path(ruta)
        if origen.stat().st_size > 25_000_000:
            messagebox.showerror(APP, "El archivo pesa más de 25 MB. Usa uno más pequeño.")
            return
        r = Formulario(self, "Agregar evidencia", [
            ("clave", "Concepto relacionado", "lista", ["(general)"] + [m["clave"] for m in self.calc], "ro"),
            ("descripcion", "Descripción", "opcional"),
            ("fecha", "Fecha (AAAA-MM-DD)", "fecha")],
            inicial={"clave": "(general)", "fecha": date.today().isoformat()},
            ayuda=f"Archivo: {origen.name}").resultado
        if not r:
            return
        carpeta = ADJUNTOS / f"obra_{self.obra_id}"
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = f"{datetime.now():%Y%m%d_%H%M%S}_{slug(origen.stem)}{origen.suffix.lower()}"
        shutil.copy2(origen, carpeta / nombre)
        m = next((x for x in self.calc if x["clave"] == r["clave"]), None)
        self.datos.agregar_evidencia(self.obra_id, m["id"] if m else None, r["fecha"], r["descripcion"],
                                     f"obra_{self.obra_id}/{nombre}", self.usuario["usuario"])
        self._audit("evidencia_agregada", origen.name)
        self.refrescar()
        self.nb.select(self.tab_evidencias)

    def _evidencia_seleccionada(self):
        sel = self.t_evi.selection()
        if not sel:
            messagebox.showinfo(APP, "Selecciona un archivo de la lista.")
            return None
        return self.datos.evidencia(int(sel[0]))

    def abrir_evidencia(self):
        ev = self._evidencia_seleccionada()
        if not ev:
            return
        ruta = ADJUNTOS / ev["archivo"]
        if not ruta.exists():
            messagebox.showerror(APP, f"No se encontró el archivo:\n{ruta}")
            return
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(ruta))
            else:
                webbrowser.open(ruta.resolve().as_uri())
        except OSError as e:
            messagebox.showerror(APP, f"No se pudo abrir el archivo.\n\n{e}")

    def eliminar_evidencia(self):
        if not self._exige("eliminar", "eliminar evidencias"):
            return
        ev = self._evidencia_seleccionada()
        if ev and messagebox.askyesno(APP, "¿Eliminar esta evidencia y su archivo?"):
            try:
                (ADJUNTOS / ev["archivo"]).unlink()
            except OSError:
                pass
            self.datos.eliminar_registro("evidencias", ev["id"])
            self._audit("evidencia_eliminada", ev["archivo"])
            self.refrescar()

    def copiar_diagnostico(self):
        e = self.licencia
        texto = "\n".join([
            f"{APP} {VERSION} ({self._edicion()})", f"Licencia: {e['mensaje']}",
            f"Python {sys.version.split()[0]} · {platform.platform()}",
            f"Base de datos: {DB} (integridad: {self.datos.integridad})",
            f"Carpeta de datos: {BASE}",
            f"Obras: {len(self.datos.obras())} · Usuario: {self.usuario['usuario']} ({self.usuario['rol']})"])
        self.clipboard_clear()
        self.clipboard_append(texto)
        self.update()
        messagebox.showinfo(APP, "Información copiada. Pégala en tu correo a soporte (Ctrl+V).\n\n" + texto)

    # ------------------------------------------------- administración
    def usuarios(self):
        if self._exige("usuarios", "administrar usuarios"):
            VentanaUsuarios(self)

    def ajustes(self):
        if not self._exige("ajustes", "cambiar los ajustes"):
            return
        r = Formulario(self, "Ajustes de la aplicación", [
            ("empresa", "Nombre de la empresa", "opcional"),
            ("moneda_simbolo", "Símbolo de moneda", "texto"),
            ("moneda_codigo", "Código de moneda (MXN, USD…)", "texto"),
            ("umbral_verde", "Semáforo verde hasta (% sobrecosto)", "pct"),
            ("umbral_amarillo", "Semáforo amarillo hasta (%)", "pct"),
            ("url_actualizaciones", "Dirección de actualizaciones (opcional)", "opcional")],
            inicial={"empresa": self.cfg.get("empresa", ""), "moneda_simbolo": MONEDA["simbolo"],
                     "moneda_codigo": MONEDA["codigo"], "umbral_verde": UMBRAL["verde"] * 100,
                     "umbral_amarillo": UMBRAL["amarillo"] * 100,
                     "url_actualizaciones": self.cfg.get("url_actualizaciones", "")}).resultado
        if not r:
            return
        if r["umbral_amarillo"] <= r["umbral_verde"]:
            messagebox.showerror(APP, "El límite amarillo debe ser mayor que el verde.")
            return
        self.datos.set_cfg(empresa=r["empresa"], moneda_simbolo=r["moneda_simbolo"],
                           moneda_codigo=r["moneda_codigo"],
                           umbral_verde=r["umbral_verde"] / 100,
                           umbral_amarillo=r["umbral_amarillo"] / 100,
                           url_actualizaciones=r["url_actualizaciones"])
        self._audit("ajustes_cambiados", f"verde {r['umbral_verde']:g}% / amarillo {r['umbral_amarillo']:g}%")
        self.refrescar()

    # ------------------------------------------------- importar
    def importar(self):
        if not self._exige("importar", "importar datos"):
            return
        ruta = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx")])
        if not ruta:
            return
        filas, errores = [], []
        try:
            hoja = load_workbook(ruta, data_only=True).active
            for n, r in enumerate(hoja.iter_rows(min_row=2, max_col=5, values_only=True), start=2):
                if r[0] is None or r[3] is None or r[4] is None:
                    continue
                try:
                    cant, valor = num(r[3]), num(r[4])
                    if cant <= 0:
                        raise ValueError
                    precio = valor if PRECIO_ES_UNITARIO else valor / cant
                    filas.append((str(r[0]).strip(), str(r[1] or "").strip(),
                                  str(r[2] or "").strip(), cant, precio))
                except ValueError:
                    errores.append(n)
        except Exception as e:
            LOG.exception("Error al leer Excel")
            messagebox.showerror(APP, f"No se pudo leer el archivo.\n\n{e}")
            return
        if not filas:
            messagebox.showwarning(APP, "No se encontraron filas válidas.\n"
                                        "Descarga la plantilla para ver el formato correcto.")
            return
        existe = bool(self.calc)
        reemplazar = True
        if existe:
            r = messagebox.askyesnocancel(
                "Importar", f"Se encontraron {len(filas)} conceptos.\n\n"
                            "SÍ = reemplazar los conceptos de esta obra\n"
                            "NO = agregar a los que ya tienes\nCancelar = no hacer nada")
            if r is None:
                return
            reemplazar = r
        if reemplazar and existe:
            self.datos.respaldo_automatico("pre_importar")
        ok, omitidas = self.datos.importar(self.obra_id, filas, reemplazar)
        self._audit("importacion_excel", f"{Path(ruta).name}: {ok} conceptos "
                                         f"({'reemplazo' if reemplazar else 'agregado'})")
        self.refrescar()
        msg = f"Se importaron {ok} conceptos."
        if omitidas:
            msg += f"\nOmitidos por clave repetida: {', '.join(omitidas[:10])}"
        if errores:
            msg += f"\nFilas con datos inválidos (omitidas): {', '.join(map(str, errores[:10]))}"
        messagebox.showinfo(APP, msg)

    def plantilla(self):
        ruta = filedialog.asksaveasfilename(defaultextension=".xlsx",
                                            initialfile="plantilla_obraclara.xlsx")
        if not ruta:
            return
        wb = Workbook()
        ws = wb.active
        ws.title = "Conceptos"
        ws.append(["Clave", "Concepto", "Unidad", "Cantidad", "Precio unitario"])
        ws.append(["A01", "Trazo y nivelación", "m2", 320, 28])
        ws.append(["A02", "Excavación para cimentación", "m3", 150, 185])
        self._estilo_encabezado(ws)
        self._autoajustar(ws)
        ins = wb.create_sheet("Instrucciones")
        for linea in [
            "Cómo llenar la plantilla",
            "1. No cambies los encabezados de la fila 1.",
            "2. Una fila por concepto: Clave (única), Concepto, Unidad, Cantidad, Precio unitario.",
            "3. Cantidad debe ser mayor que 0. Puedes escribir números con o sin $ y comas.",
            "4. Las letras al inicio de la clave forman el capítulo (A01 y A02 → capítulo A).",
            "5. Borra las filas de ejemplo antes de importar.",
            "6. En ObraClara: Archivo > Importar Excel y elige este archivo.",
        ]:
            ins.append([linea])
        ins["A1"].font = Font(bold=True, size=14)
        ins.column_dimensions["A"].width = 90
        try:
            wb.save(ruta)
        except PermissionError:
            messagebox.showerror(APP, "No se pudo guardar. ¿Tienes el archivo abierto en Excel?")
            return
        messagebox.showinfo(APP, "Plantilla guardada.")

    # ------------------------------------------------------- reportes
    @staticmethod
    def _estilo_encabezado(ws, fila=1):
        relleno = PatternFill("solid", fgColor="1B2540")
        for celda in ws[fila]:
            celda.fill = relleno
            celda.font = Font(bold=True, color="FFFFFF")
            celda.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = ws.cell(row=fila + 1, column=1)

    @staticmethod
    def _autoajustar(ws, maximo=60):
        for col in ws.columns:
            largo = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(largo + 3, maximo)

    def informe(self):
        self._emitir_informe("interno")

    def informe_cliente(self):
        self._emitir_informe("cliente")

    def _emitir_informe(self, modo):
        if not self._exige("exportar", "emitir informes"):
            return
        etiqueta = "cliente" if modo == "cliente" else "ejecutivo"
        ruta = filedialog.asksaveasfilename(
            defaultextension=".html",
            initialfile=f"informe_{etiqueta}_{slug(self.obra['nombre'])}_{date.today():%Y%m%d}.html",
            filetypes=[("Informe HTML", "*.html")])
        if not ruta:
            return
        doc = generar_informe(self.obra, self.calc, self.datos.cambios(self.obra_id),
                              self.cfg.get("empresa", ""), self.usuario["nombre"],
                              logo=self._logo(), modo=modo, edicion=self._edicion(),
                              estimaciones=self.datos.estimaciones(self.obra_id),
                              bitacora=self.datos.bitacora_obra(self.obra_id, 8))
        Path(ruta).write_text(doc, encoding="utf-8")
        self._audit("informe_cliente_emitido" if modo == "cliente" else "informe_emitido", Path(ruta).name)
        self._aviso_barra(f"Informe emitido: {Path(ruta).name}")
        try:
            webbrowser.open(Path(ruta).resolve().as_uri())
        except Exception:
            pass

    def copiar_resumen(self):
        if not self._exige("exportar", "copiar el resumen"):
            return
        if not self.calc:
            messagebox.showinfo(APP, "Aún no hay datos para resumir.")
            return
        t = totales(self.calc, self.obra.get("contingencia"))
        rojos = [m for m in self.calc if m["estado"] == "ROJO"]
        tm = tiempo_obra(self.obra)
        lineas = [f"📊 {self.obra['nombre']} · {APP}", f"Fecha: {date.today():%d/%m/%Y}",
                  f"Presupuesto: {dinero(t['pres'])}", f"Gastado: {dinero(t['real'])}",
                  f"Proyección final: {dinero(t['proy'])}", f"Desviación: {dinero(t['desv'])}",
                  f"Avance físico: {t['fisico']:.0%} · Avance financiero: {t['financiero']:.0%}"]
        if tm:
            lineas.append(f"Tiempo transcurrido: {tm['pct']:.0%} (faltan {tm['restan']} días)")
        if t["cpi"]:
            lineas.append(f"CPI: {t['cpi']:.2f}")
        if t["fuera_reserva"]:
            lineas.append("🚨 La proyección rebasa la reserva de contingencia")
        if rojos:
            lineas.append("🔴 Conceptos en sobrecosto: " +
                          ", ".join(f"{m['clave']} ({dinero(m['desv'])})" for m in rojos))
        self.clipboard_clear()
        self.clipboard_append("\n".join(lineas))
        self.update()
        self._audit("resumen_copiado")
        self._aviso_barra("Resumen copiado. Pégalo donde quieras (Ctrl+V).")

    def exportar(self):
        if not self._exige("exportar", "exportar reportes"):
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=f"reporte_{slug(self.obra['nombre'])}_{date.today():%Y%m%d}.xlsx")
        if not ruta:
            return
        t = totales(self.calc, self.obra.get("contingencia"))
        tm = tiempo_obra(self.obra)
        money, pct = f'"{MONEDA["simbolo"]}"#,##0.00', "0%"
        borde = Border(bottom=Side(style="thin", color="D0D5E0"))
        wb = Workbook()

        ws = wb.active
        ws.title = "Resumen"
        ws["A1"] = f"{self.cfg.get('empresa') or APP} · {self.obra['nombre']}"
        ws["A1"].font = Font(bold=True, size=16, color="1B2540")
        ws["A2"] = (f"Cliente: {self.obra.get('cliente') or '-'}   ·   Responsable: "
                    f"{self.obra.get('responsable') or '-'}   ·   Emitido por {self.usuario['nombre']} "
                    f"el {datetime.now():%d/%m/%Y %H:%M}")
        filas = [
            ("Presupuesto vigente", t["pres"], money), ("Órdenes de cambio aprobadas", t["ajustes"], money),
            ("Gastado", t["real"], money), ("Proyección final", t["proy"], money),
            ("Desviación", t["desv"], money), ("Reserva de contingencia", t["reserva"], money),
            ("Avance físico", t["fisico"], pct), ("Avance financiero", t["financiero"], pct),
            ("Tiempo transcurrido", tm["pct"] if tm else "-", pct),
            ("CPI (índice de costo)", t["cpi"] if t["cpi"] else "-", "0.00"),
            ("SPI (índice de calendario)",
             (t["fisico"] / tm["pct"]) if tm and tm["pct"] > 0.02 else "-", "0.00"),
            ("Conceptos en presupuesto", t["conteo"]["VERDE"], "0"),
            ("Conceptos en atención", t["conteo"]["AMARILLO"], "0"),
            ("Conceptos en sobrecosto", t["conteo"]["ROJO"], "0"),
            ("Conceptos sin iniciar", t["conteo"]["PENDIENTE"], "0"),
        ]
        for i, (a, b, fmt) in enumerate(filas, start=4):
            ws.cell(row=i, column=1, value=a).font = Font(bold=True)
            c = ws.cell(row=i, column=2, value=b)
            c.number_format = fmt
            c.alignment = Alignment(horizontal="right")
            ws.cell(row=i, column=1).border = borde
            c.border = borde
        ws.column_dimensions["A"].width = 34
        ws.column_dimensions["B"].width = 22

        wc = wb.create_sheet("Conceptos")
        wc.append(["Clave", "Concepto", "Unidad", "Cantidad", "Ejecutado", "Precio unitario",
                   "Ajustes aprobados", "Presupuesto", "Avance", "Gastado", "Proyección",
                   "Desviación", "Estado"])
        for m in self.calc:
            wc.append([m["clave"], m["concepto"], m["unidad"], m["cant"], m["ejec"], m["pu"],
                       m["ajuste"], m["pres"], round(m["av"], 4), m["real"], m["proy"], m["desv"],
                       ESTADOS[m["estado"]][0]])
            fila = wc.max_row
            relleno = PatternFill("solid", fgColor=CLARO["bg_" + m["estado"]].lstrip("#"))
            for col in range(1, 14):
                wc.cell(row=fila, column=col).fill = relleno
            for col in (6, 7, 8, 10, 11, 12):
                wc.cell(row=fila, column=col).number_format = money
            wc.cell(row=fila, column=9).number_format = pct
            for col in (4, 5):
                wc.cell(row=fila, column=col).number_format = "#,##0.00"
        n = len(self.calc)
        if n:
            fin = n + 1
            wc.append([])
            wc.append(["TOTAL"] + [""] * 5 + [f"=SUM(G2:G{fin})", f"=SUM(H2:H{fin})", "",
                                              f"=SUM(J2:J{fin})", f"=SUM(K2:K{fin})",
                                              f"=SUM(L2:L{fin})", ""])
            for col in range(1, 14):
                wc.cell(row=wc.max_row, column=col).font = Font(bold=True)
            for col in (7, 8, 10, 11, 12):
                wc.cell(row=wc.max_row, column=col).number_format = money
        self._estilo_encabezado(wc)
        wc.auto_filter.ref = f"A1:M{max(n + 1, 2)}"
        self._autoajustar(wc)

        wk = wb.create_sheet("Por capítulo")
        wk.append(["Capítulo", "Conceptos", "Presupuesto", "Gastado", "Proyección", "Avance"])
        for r in por_capitulo(self.calc):
            wk.append([r["cap"], r["n"], r["pres"], r["real"], r["proy"], round(r["fisico"], 4)])
            for col in (3, 4, 5):
                wk.cell(row=wk.max_row, column=col).number_format = money
            wk.cell(row=wk.max_row, column=6).number_format = pct
        self._estilo_encabezado(wk)
        self._autoajustar(wk)

        wch = wb.create_sheet("Cambios")
        wch.append(["Fecha", "Clave", "Concepto", "Descripción", "Monto", "Estado"])
        for r in self.datos.cambios(self.obra_id):
            wch.append([r["fecha"], r["clave"], r["concepto"], r["descripcion"], r["monto"], r["estado"]])
            wch.cell(row=wch.max_row, column=5).number_format = money
        self._estilo_encabezado(wch)
        self._autoajustar(wch)

        we = wb.create_sheet("Estimaciones")
        we.append(["No.", "Fecha de corte", "Acumulado", "Importe bruto", "Amortización de anticipo",
                   "Retención", "IVA", "Total a pagar"])
        for e in self.datos.estimaciones(self.obra_id):
            we.append([e["numero"], e["fecha_corte"], e["acumulado"], e["bruto"], e["amortizacion"],
                       e["retencion"], e["iva"], e["total"]])
            for col in range(3, 9):
                we.cell(row=we.max_row, column=col).number_format = money
        self._estilo_encabezado(we)
        self._autoajustar(we)

        wbit = wb.create_sheet("Bitácora")
        wbit.append(["Fecha", "Tipo", "Clima", "Personal", "Nota", "Registró"])
        for b in self.datos.bitacora_obra(self.obra_id):
            wbit.append([b["fecha"], b["tipo"], b["clima"], b["personal"], b["nota"], b["usuario"]])
        self._estilo_encabezado(wbit)
        self._autoajustar(wbit)

        wev = wb.create_sheet("Evidencias")
        wev.append(["Fecha", "Clave", "Descripción", "Archivo", "Registró"])
        for ev in self.datos.evidencias(self.obra_id):
            wev.append([ev["fecha"], ev["clave"], ev["descripcion"], ev["archivo"], ev["usuario"]])
        self._estilo_encabezado(wev)
        self._autoajustar(wev)

        wa = wb.create_sheet("Avances")
        wa.append(["Fecha", "Clave", "Concepto", "Cantidad", "Nota"])
        for r in self.datos.historial_avances(self.obra_id):
            wa.append([r["fecha"], r["clave"], r["concepto"], r["cantidad"], r["nota"]])
        self._estilo_encabezado(wa)
        self._autoajustar(wa)

        wg = wb.create_sheet("Gastos")
        wg.append(["Fecha", "Clave", "Concepto", "Tipo", "Monto", "Proveedor", "Folio", "Nota"])
        for r in self.datos.historial_gastos(self.obra_id):
            wg.append([r["fecha"], r["clave"], r["concepto"], r["tipo"], r["monto"],
                       r["proveedor"], r["folio"], r["nota"]])
            wg.cell(row=wg.max_row, column=5).number_format = money
        self._estilo_encabezado(wg)
        self._autoajustar(wg)

        wguia = wb.create_sheet("Guía")
        wguia.append(["Sección", "Función", "Qué hace"])
        for sec, nombre, desc in guia():
            wguia.append([sec, nombre, desc])
            for col in (1, 2, 3):
                wguia.cell(row=wguia.max_row, column=col).alignment = Alignment(
                    wrap_text=True, vertical="top")
        self._estilo_encabezado(wguia)
        wguia.column_dimensions["A"].width = 26
        wguia.column_dimensions["B"].width = 30
        wguia.column_dimensions["C"].width = 95

        try:
            wb.save(ruta)
        except PermissionError:
            messagebox.showerror(APP, "No se pudo guardar. ¿Tienes el archivo abierto en Excel?")
            return
        self._audit("excel_exportado", Path(ruta).name)
        self._aviso_barra(f"Reporte exportado: {Path(ruta).name}")
        messagebox.showinfo(APP, "Reporte exportado.")

    def exportar_csv(self):
        if not self._exige("exportar", "exportar reportes"):
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv",
                                            initialfile=f"conceptos_{slug(self.obra['nombre'])}.csv")
        if not ruta:
            return
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow([c[1] for c in COLUMNAS])
            for m in self.calc:
                w.writerow([m["clave"], m["concepto"], m["unidad"], m["cant"], m["ejec"],
                            round(m["pres"], 2), round(m["av"], 4), round(m["real"], 2),
                            round(m["proy"], 2), round(m["desv"], 2), ESTADOS[m["estado"]][0]])
        self._audit("csv_exportado", Path(ruta).name)
        messagebox.showinfo(APP, "CSV exportado.")

    def exportar_auditoria(self):
        if not self._exige("auditoria", "exportar la bitácora"):
            return
        ruta = filedialog.asksaveasfilename(defaultextension=".csv",
                                            initialfile=f"auditoria_{date.today():%Y%m%d}.csv")
        if not ruta:
            return
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["Fecha y hora", "Usuario", "Acción", "Detalle", "Sello"])
            for r in reversed(self.datos.bitacora(100000)):
                w.writerow([r["fecha_hora"], r["usuario"], r["accion"], r["detalle"], r["sello"]])
        self._audit("auditoria_exportada", Path(ruta).name)
        messagebox.showinfo(APP, "Bitácora exportada.")

    def respaldar(self):
        if not self._exige("respaldar", "respaldar la base de datos"):
            return
        ruta = filedialog.asksaveasfilename(
            defaultextension=".db", initialfile=f"respaldo_obraclara_{date.today():%Y%m%d}.db")
        if ruta:
            self.datos.respaldar(ruta)
            self._audit("respaldo_manual", Path(ruta).name)
            messagebox.showinfo(APP, "Respaldo guardado.")


if __name__ == "__main__":
    app = App()
    if app.autenticado:
        app.mainloop()

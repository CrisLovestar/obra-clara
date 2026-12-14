"""Ventanas y componentes reutilizables de Tkinter."""
import sqlite3
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from . import licencia
from .config import APP, C, PLANES, ROLES, SOPORTE_EMAIL, px
from .utils import num


# ----------------------------------------------------------------------------
# FORMULARIO GENÉRICO (ventanita para pedir datos)
# ----------------------------------------------------------------------------
class Formulario(tk.Toplevel):
    """campos: lista de (clave, etiqueta, tipo[, opciones[, 'ro']]).
    tipos: texto, opcional, numero (>0), numero0 (>=0), numero_neg (≠0), pct (0-100),
           fecha, fecha_op, lista, clave, clave_nueva (mín. 8 caracteres)."""

    def __init__(self, master, titulo, campos, inicial=None, ayuda=""):
        super().__init__(master)
        self.title(titulo)
        self.configure(bg=C["bg"], padx=px(24), pady=px(20))
        self.resizable(False, False)
        visible = bool(master.winfo_viewable())
        if visible:
            self.transient(master)
        else:
            self.attributes("-topmost", True)
        self.resultado = None
        self.campos = campos
        self.vars = {}
        inicial = inicial or {}

        tk.Label(self, text=titulo, font=("Segoe UI", 14, "bold"),
                 bg=C["bg"], fg=C["texto"]).grid(row=0, column=0, columnspan=2, sticky="w")
        fila = 1
        if ayuda:
            tk.Label(self, text=ayuda, font=("Segoe UI", 9), bg=C["bg"], fg=C["suave"],
                     justify="left").grid(row=fila, column=0, columnspan=2, sticky="w",
                                          pady=(2, 8))
            fila += 1

        primero = None
        for clave, etiqueta, tipo, *opc in campos:
            tk.Label(self, text=etiqueta, bg=C["bg"], fg=C["texto"],
                     font=("Segoe UI", 10)).grid(row=fila, column=0, sticky="w",
                                                 pady=6, padx=(0, 16))
            var = tk.StringVar(value=str(inicial.get(clave, "") or ""))
            if tipo == "lista":
                estado = "readonly" if len(opc) > 1 and opc[1] == "ro" else "normal"
                w = ttk.Combobox(self, textvariable=var, values=opc[0], width=29, state=estado)
            elif tipo in ("clave", "clave_nueva"):
                w = ttk.Entry(self, textvariable=var, width=32, show="•")
            else:
                w = ttk.Entry(self, textvariable=var, width=32)
            w.grid(row=fila, column=1, pady=6)
            self.vars[clave] = var
            primero = primero or w
            fila += 1

        botones = tk.Frame(self, bg=C["bg"])
        botones.grid(row=fila, column=0, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(botones, text="Cancelar", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(botones, text="Aceptar", style="Accent.TButton",
                   command=self._aceptar).pack(side="right")

        self.bind("<Return>", lambda e: self._aceptar())
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        if visible:
            x = master.winfo_rootx() + (master.winfo_width() - self.winfo_width()) // 2
            y = master.winfo_rooty() + (master.winfo_height() - self.winfo_height()) // 3
        else:
            x = (self.winfo_screenwidth() - self.winfo_width()) // 2
            y = (self.winfo_screenheight() - self.winfo_height()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        primero.focus_set()
        self.wait_visibility()
        self.grab_set()
        self.wait_window(self)

    def _aceptar(self):
        datos = {}
        for clave, etiqueta, tipo, *opc in self.campos:
            txt = self.vars[clave].get()
            if tipo not in ("clave", "clave_nueva"):
                txt = txt.strip()
            if tipo == "opcional" or (tipo == "fecha_op" and not txt):
                datos[clave] = txt
                continue
            if not txt:
                messagebox.showerror(APP, f"Falta el campo: {etiqueta}", parent=self)
                return
            try:
                if tipo in ("numero", "numero0", "numero_neg", "pct"):
                    valor = num(txt)
                    if ((tipo == "numero" and valor <= 0) or (tipo == "numero0" and valor < 0)
                            or (tipo == "numero_neg" and valor == 0)
                            or (tipo == "pct" and not 0 <= valor <= 100)):
                        raise ValueError
                    txt = valor
                elif tipo in ("fecha", "fecha_op"):
                    date.fromisoformat(txt)
                elif tipo == "clave_nueva" and len(txt) < 8:
                    messagebox.showerror(APP, "La contraseña debe tener al menos 8 caracteres.",
                                         parent=self)
                    return
            except ValueError:
                if "fecha" in tipo:
                    msg = "Usa el formato AAAA-MM-DD (ejemplo: 2026-12-03)."
                elif tipo == "pct":
                    msg = "Escribe un porcentaje entre 0 y 100."
                elif tipo == "numero_neg":
                    msg = "Escribe un número distinto de cero (negativo = deductiva)."
                else:
                    msg = "Escribe un número válido y positivo."
                messagebox.showerror(APP, f"{etiqueta}: {msg}", parent=self)
                return
            datos[clave] = txt
        self.resultado = datos
        self.destroy()


# ----------------------------------------------------------------------------
# VENTANA DE USUARIOS (solo administrador)
# ----------------------------------------------------------------------------
class VentanaUsuarios(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.datos = app, app.datos
        self.title("Administración de usuarios")
        self.configure(bg=C["bg"], padx=px(16), pady=px(14))
        self.transient(app)
        self.geometry(f"{px(720)}x{px(420)}")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)

        cols = [("usuario", "Usuario", 120), ("nombre", "Nombre", 220),
                ("rol", "Rol", 160), ("estado", "Estado", 90)]
        self.tabla = ttk.Treeview(self, columns=[c[0] for c in cols], show="headings",
                                  selectmode="browse")
        for cid, texto, ancho in cols:
            self.tabla.heading(cid, text=texto)
            self.tabla.column(cid, width=px(ancho), anchor="w")
        self.tabla.grid(row=0, column=0, sticky="nsew")

        fila = tk.Frame(self, bg=C["bg"])
        fila.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        for texto, cmd in [("➕ Nuevo usuario", self.nuevo), ("🔑 Restablecer contraseña", self.clave),
                           ("🎭 Cambiar rol", self.rol), ("⏯ Activar / desactivar", self.activo),
                           ("Cerrar", self.destroy)]:
            ttk.Button(fila, text=texto, command=cmd).pack(side="left", padx=(0, 6))
        self._pintar()

    def _pintar(self):
        self.tabla.delete(*self.tabla.get_children())
        for u in self.datos.usuarios():
            self.tabla.insert("", "end", iid=str(u["id"]), values=(
                u["usuario"], u["nombre"], ROLES[u["rol"]], "Activo" if u["activo"] else "Inactivo"))

    def _sel(self):
        sel = self.tabla.selection()
        if not sel:
            messagebox.showinfo(APP, "Selecciona un usuario de la lista.", parent=self)
            return None
        return next(u for u in self.datos.usuarios() if u["id"] == int(sel[0]))

    def nuevo(self):
        activos = sum(1 for u in self.datos.usuarios() if u["activo"])
        permitido, msg = licencia.puede_agregar(self.app.licencia, "usuarios", activos)
        if not permitido:
            messagebox.showinfo(APP, msg, parent=self)
            return
        r = Formulario(self, "Nuevo usuario", [
            ("usuario", "Usuario", "texto"), ("nombre", "Nombre completo", "texto"),
            ("rol", "Rol", "lista", list(ROLES.values()), "ro"),
            ("clave", "Contraseña (mín. 8)", "clave_nueva")],
            inicial={"rol": ROLES["editor"]}).resultado
        if not r:
            return
        rol = next(k for k, v in ROLES.items() if v == r["rol"])
        try:
            self.datos.crear_usuario(r["usuario"], r["nombre"], rol, r["clave"])
        except sqlite3.IntegrityError:
            messagebox.showerror(APP, "Ese nombre de usuario ya existe.", parent=self)
            return
        self.app._audit("usuario_creado", f"{r['usuario']} ({rol})")
        self._pintar()

    def clave(self):
        u = self._sel()
        if not u:
            return
        r = Formulario(self, f"Nueva contraseña para {u['usuario']}",
                       [("clave", "Nueva contraseña (mín. 8)", "clave_nueva")]).resultado
        if r:
            self.datos.cambiar_password(u["id"], r["clave"])
            self.app._audit("password_restablecida", u["usuario"])
            messagebox.showinfo(APP, "Contraseña actualizada.", parent=self)

    def rol(self):
        u = self._sel()
        if not u:
            return
        r = Formulario(self, f"Rol de {u['usuario']}", [
            ("rol", "Rol", "lista", list(ROLES.values()), "ro")],
            inicial={"rol": ROLES[u["rol"]]}).resultado
        if not r:
            return
        nuevo = next(k for k, v in ROLES.items() if v == r["rol"])
        if u["rol"] == "admin" and nuevo != "admin" and u["activo"] and self.datos.admins_activos() <= 1:
            messagebox.showerror(APP, "Debe quedar al menos un administrador activo.", parent=self)
            return
        self.datos.set_rol(u["id"], nuevo)
        self.app._audit("rol_cambiado", f"{u['usuario']} → {nuevo}")
        self._pintar()

    def activo(self):
        u = self._sel()
        if not u:
            return
        if u["activo"] and u["rol"] == "admin" and self.datos.admins_activos() <= 1:
            messagebox.showerror(APP, "Debe quedar al menos un administrador activo.", parent=self)
            return
        self.datos.set_activo(u["id"], not u["activo"])
        self.app._audit("usuario_activado" if not u["activo"] else "usuario_desactivado", u["usuario"])
        self._pintar()


# ----------------------------------------------------------------------------
# AYUDAS EMERGENTES (tooltips)
# ----------------------------------------------------------------------------
class Tooltip:
    """Globito de ayuda que aparece al dejar el cursor sobre un componente."""

    def __init__(self, widget, texto, retraso=450):
        self.w, self.texto, self.retraso = widget, texto, retraso
        self.tip, self._job = None, None
        widget.bind("<Enter>", self._programar, add="+")
        widget.bind("<Leave>", self._ocultar, add="+")
        widget.bind("<ButtonPress>", self._ocultar, add="+")

    def _programar(self, e=None):
        self._ocultar()
        self._job = self.w.after(self.retraso, self._mostrar)

    def _mostrar(self):
        self._job = None
        if self.tip or not self.w.winfo_exists():
            return
        x = self.w.winfo_rootx() + px(12)
        y = self.w.winfo_rooty() + self.w.winfo_height() + px(6)
        self.tip = tk.Toplevel(self.w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.texto, justify="left", bg="#1f2937", fg="#ffffff",
                 font=("Segoe UI", 9), padx=px(10), pady=px(6), wraplength=px(300)).pack()

    def _ocultar(self, e=None):
        if self._job:
            try:
                self.w.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


def ayuda(widget, texto):
    Tooltip(widget, texto)
    return widget


def _centrar(ventana, master):
    ventana.update_idletasks()
    if master.winfo_viewable():
        x = master.winfo_rootx() + (master.winfo_width() - ventana.winfo_width()) // 2
        y = master.winfo_rooty() + (master.winfo_height() - ventana.winfo_height()) // 3
    else:
        x = (ventana.winfo_screenwidth() - ventana.winfo_width()) // 2
        y = (ventana.winfo_screenheight() - ventana.winfo_height()) // 3
    ventana.geometry(f"+{max(x, 0)}+{max(y, 0)}")


def _modal(ventana, master):
    if master.winfo_viewable():
        ventana.transient(master)
    else:
        ventana.attributes("-topmost", True)


# ----------------------------------------------------------------------------
# TEXTOS LEGALES (EULA, privacidad, soporte)
# ----------------------------------------------------------------------------
class DialogoLegal(tk.Toplevel):
    """Muestra un texto largo. Con aceptar=True exige marcar «Acepto» para continuar."""

    def __init__(self, master, titulo, texto, aceptar=False):
        super().__init__(master)
        self.title(titulo)
        self.configure(bg=C["bg"], padx=px(18), pady=px(14))
        _modal(self, master)
        self.aceptado = False
        tk.Label(self, text=titulo, font=("Segoe UI", 14, "bold"), bg=C["bg"],
                 fg=C["texto"]).pack(anchor="w", pady=(0, px(8)))
        marco = tk.Frame(self, bg=C["bg"])
        marco.pack(fill="both", expand=True)
        txt = tk.Text(marco, wrap="word", width=88, height=22, bg=C["card"], fg=C["texto"],
                      relief="flat", font=("Segoe UI", 10), padx=px(12), pady=px(10),
                      highlightthickness=1, highlightbackground=C["borde"])
        sb = ttk.Scrollbar(marco, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        txt.insert("1.0", texto)
        txt.configure(state="disabled")

        pie = tk.Frame(self, bg=C["bg"])
        pie.pack(fill="x", pady=(px(10), 0))
        if aceptar:
            self.var = tk.BooleanVar(value=False)
            tk.Checkbutton(pie, text="He leído y acepto estos términos", variable=self.var,
                           command=self._marcar, bg=C["bg"], fg=C["texto"], selectcolor=C["card"],
                           activebackground=C["bg"], activeforeground=C["texto"],
                           font=("Segoe UI", 10)).pack(side="left")
            ttk.Button(pie, text="Rechazar", command=self.destroy).pack(side="right", padx=(8, 0))
            self.btn = ttk.Button(pie, text="Aceptar y continuar", style="Accent.TButton",
                                  command=self._aceptar, state="disabled")
            self.btn.pack(side="right")
        else:
            ttk.Button(pie, text="Cerrar", command=self.destroy).pack(side="right")
        self.bind("<Escape>", lambda e: self.destroy())
        _centrar(self, master)
        self.wait_visibility()
        self.grab_set()
        self.wait_window(self)

    def _marcar(self):
        self.btn.configure(state="normal" if self.var.get() else "disabled")

    def _aceptar(self):
        self.aceptado = True
        self.destroy()


# ----------------------------------------------------------------------------
# LICENCIA
# ----------------------------------------------------------------------------
class VentanaLicencia(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Licencia de uso")
        self.configure(bg=C["bg"], padx=px(22), pady=px(18))
        self.transient(app)
        self.resizable(False, False)
        e = app.licencia
        fila = lambda t, **k: tk.Label(self, text=t, bg=C["bg"], fg=k.pop("fg", C["texto"]),
                                       justify="left", anchor="w", **k)
        fila("Licencia de uso", font=("Segoe UI", 14, "bold")).pack(fill="x")
        fila(f"Edición actual: {licencia.nombre_edicion(e)}", font=("Segoe UI", 11, "bold")).pack(
            fill="x", pady=(px(6), 0))
        color = C["ok"] if e["modo"] in ("licenciada", "prueba") else C["mal"]
        fila(e["mensaje"], fg=color, font=("Segoe UI", 10)).pack(fill="x")
        if e["cliente"]:
            fila(f"Licenciada a: {e['cliente']}", font=("Segoe UI", 10)).pack(fill="x")
        lim = lambda n: "sin límite" if n is None else str(n)
        planes = "   ·   ".join(f"{p['nombre']}: {lim(p['max_obras'])} obras / {lim(p['max_usuarios'])} usuarios"
                                for p in PLANES.values())
        fila(planes, fg=C["suave"], font=("Segoe UI", 9)).pack(fill="x", pady=(px(8), px(10)))

        fila("Código de este equipo (envíalo a tu proveedor si tu licencia es por equipo):",
             font=("Segoe UI", 9), fg=C["suave"]).pack(fill="x")
        cod = tk.Frame(self, bg=C["bg"])
        cod.pack(fill="x", pady=(2, px(10)))
        self.var_cod = tk.StringVar(value=licencia.codigo_maquina())
        ttk.Entry(cod, textvariable=self.var_cod, state="readonly", width=28).pack(side="left")
        ttk.Button(cod, text="Copiar", command=self._copiar).pack(side="left", padx=6)

        fila("Pega aquí tu clave de licencia o carga el archivo .lic:",
             font=("Segoe UI", 9), fg=C["suave"]).pack(fill="x")
        self.txt = tk.Text(self, width=70, height=5, bg=C["card"], fg=C["texto"], relief="flat",
                           font=("Consolas", 9), highlightthickness=1, highlightbackground=C["borde"],
                           insertbackground=C["texto"], wrap="char")
        self.txt.pack(fill="x", pady=(2, px(6)))
        fila(f"¿Quieres comprar o renovar? Escribe a {SOPORTE_EMAIL}", fg=C["suave"],
             font=("Segoe UI", 9)).pack(fill="x")

        botones = tk.Frame(self, bg=C["bg"])
        botones.pack(fill="x", pady=(px(14), 0))
        ttk.Button(botones, text="Cargar archivo .lic…", command=self._cargar).pack(side="left")
        ttk.Button(botones, text="Cerrar", command=self.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(botones, text="Activar licencia", style="Accent.TButton",
                   command=self._activar).pack(side="right")
        self.bind("<Escape>", lambda ev: self.destroy())
        _centrar(self, app)

    def _copiar(self):
        self.clipboard_clear()
        self.clipboard_append(self.var_cod.get())

    def _cargar(self):
        ruta = filedialog.askopenfilename(parent=self, filetypes=[("Licencia", "*.lic"), ("Texto", "*.txt")])
        if ruta:
            try:
                texto = open(ruta, encoding="utf-8").read()
            except OSError as e:
                messagebox.showerror(APP, f"No se pudo leer el archivo.\n\n{e}", parent=self)
                return
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", texto.strip())

    def _activar(self):
        ok, msg = self.app.activar_licencia(self.txt.get("1.0", "end"))
        if not ok:
            messagebox.showerror(APP, msg, parent=self)
            return
        app = self.app
        self.destroy()
        messagebox.showinfo(APP, msg, parent=app)
        app._reconstruir_ui()


# ----------------------------------------------------------------------------
# ASISTENTE DE PRIMER USO
# ----------------------------------------------------------------------------
class AsistentePrimerUso(tk.Toplevel):
    """Guía de 4 pasos: empresa y moneda, primera obra, cómo empezar y resumen."""
    TOTAL = 4

    def __init__(self, app, obra, empresa="", simbolo="$", codigo="MXN"):
        super().__init__(app)
        self.title("Asistente de primer uso")
        self.configure(bg=C["bg"], padx=px(26), pady=px(20))
        self.transient(app)
        self.resizable(False, False)
        self.resultado = None
        self.paso = 0
        g = lambda k: obra.get(k) or ""
        self.v = {k: tk.StringVar(value=val) for k, val in {
            "empresa": empresa, "moneda_simbolo": simbolo, "moneda_codigo": codigo,
            "nombre": g("nombre") if g("nombre") != "Mi primera obra" else "",
            "cliente": g("cliente"), "responsable": g("responsable"),
            "inicio": g("inicio"), "fin": g("fin"),
            "contingencia": str(obra.get("contingencia") or 5), "modo": "manual"}.items()}
        self.marco = tk.Frame(self, bg=C["bg"], width=px(560), height=px(330))
        self.marco.pack(fill="both", expand=True)
        self.marco.pack_propagate(False)
        pie = tk.Frame(self, bg=C["bg"])
        pie.pack(fill="x", pady=(px(14), 0))
        self.lbl_paso = tk.Label(pie, bg=C["bg"], fg=C["suave"], font=("Segoe UI", 9))
        self.lbl_paso.pack(side="left")
        self.btn_sig = ttk.Button(pie, text="Siguiente ›", style="Accent.TButton", command=self._siguiente)
        self.btn_sig.pack(side="right")
        self.btn_atras = ttk.Button(pie, text="‹ Atrás", command=self._atras)
        self.btn_atras.pack(side="right", padx=6)
        ttk.Button(pie, text="Omitir", command=self._omitir).pack(side="right", padx=6)
        self.protocol("WM_DELETE_WINDOW", self._omitir)
        self._mostrar()
        _centrar(self, app)
        self.wait_visibility()
        self.grab_set()
        self.wait_window(self)

    # -- construcción de cada paso
    def _titulo(self, titulo, sub):
        tk.Label(self.marco, text=titulo, bg=C["bg"], fg=C["texto"],
                 font=("Segoe UI", 15, "bold")).pack(anchor="w")
        tk.Label(self.marco, text=sub, bg=C["bg"], fg=C["suave"], font=("Segoe UI", 10),
                 justify="left", wraplength=px(540)).pack(anchor="w", pady=(2, px(12)))

    def _campo(self, padre, fila, etiqueta, clave, ayuda_txt, ancho=34):
        tk.Label(padre, text=etiqueta, bg=C["bg"], fg=C["texto"], font=("Segoe UI", 10)).grid(
            row=fila, column=0, sticky="w", pady=5, padx=(0, 14))
        e = ttk.Entry(padre, textvariable=self.v[clave], width=ancho)
        e.grid(row=fila, column=1, sticky="w", pady=5)
        Tooltip(e, ayuda_txt)
        return e

    def _mostrar(self):
        for w in self.marco.winfo_children():
            w.destroy()
        n = self.paso
        if n == 0:
            self._titulo("¡Bienvenido a ObraClara!",
                         "En 4 pasos dejamos todo listo. Empecemos con los datos de tu empresa.")
            f = tk.Frame(self.marco, bg=C["bg"])
            f.pack(anchor="w")
            self._campo(f, 0, "Nombre de la empresa", "empresa", "Aparece en el encabezado y en los informes.")
            self._campo(f, 1, "Símbolo de moneda", "moneda_simbolo", "Ejemplo: $ o US$", 10)
            self._campo(f, 2, "Código de moneda", "moneda_codigo", "Ejemplo: MXN, USD", 10)
        elif n == 1:
            self._titulo("Tu primera obra",
                         "Estos datos activan el tiempo, el SPI y la reserva de contingencia. "
                         "Puedes cambiarlos después en Obra > Datos de la obra.")
            f = tk.Frame(self.marco, bg=C["bg"])
            f.pack(anchor="w")
            self._campo(f, 0, "Nombre de la obra *", "nombre", "Obligatorio. Ej.: Torre Norte, Casa Pérez.")
            self._campo(f, 1, "Cliente", "cliente", "Quien paga la obra (opcional).")
            self._campo(f, 2, "Responsable / residente", "responsable", "Opcional.")
            self._campo(f, 3, "Inicio (AAAA-MM-DD)", "inicio", "Ej.: 2026-12-15. Opcional.", 16)
            self._campo(f, 4, "Fin (AAAA-MM-DD)", "fin", "Ej.: 2027-06-30. Opcional.", 16)
            self._campo(f, 5, "Reserva de contingencia (%)", "contingencia",
                        "Colchón para imprevistos, como % del presupuesto. Típico: 3 a 10.", 8)
        elif n == 2:
            self._titulo("¿Cómo quieres empezar?", "Elige una opción; podrás hacer las demás cuando quieras.")
            for valor, texto in [("importar", "Importar mis conceptos desde un Excel"),
                                 ("manual", "Capturar los conceptos a mano"),
                                 ("ejemplo", "Ver una obra de ejemplo con datos de muestra")]:
                tk.Radiobutton(self.marco, text=texto, variable=self.v["modo"], value=valor,
                               bg=C["bg"], fg=C["texto"], selectcolor=C["card"],
                               activebackground=C["bg"], activeforeground=C["texto"],
                               font=("Segoe UI", 11)).pack(anchor="w", pady=4)
            tk.Label(self.marco, text="Tip: en Archivo > Descargar plantilla tienes el Excel con el formato correcto.",
                     bg=C["bg"], fg=C["suave"], font=("Segoe UI", 9)).pack(anchor="w", pady=(px(14), 0))
        else:
            self._titulo("¡Todo listo!", "Así se usa día a día:")
            for t in ["1.  Selecciona un concepto y haz doble clic para registrar un avance.",
                      "2.  Registra los gastos con proveedor y folio (Registro > Registrar gasto).",
                      "3.  Mira el semáforo: rojo = se pasará de presupuesto.",
                      "4.  Emite el Informe ejecutivo o el Informe para cliente (menú Archivo).",
                      "5.  Pasa el cursor sobre las tarjetas y botones para ver ayudas.",
                      "Atajos: Ctrl+N nuevo concepto · Ctrl+F buscar · Ctrl+Z deshacer · F5 actualizar."]:
                tk.Label(self.marco, text=t, bg=C["bg"], fg=C["texto"], font=("Segoe UI", 10),
                         justify="left").pack(anchor="w", pady=3)
        self.lbl_paso.config(text=f"Paso {n + 1} de {self.TOTAL}")
        self.btn_atras.configure(state="normal" if n else "disabled")
        self.btn_sig.configure(text="Finalizar" if n == self.TOTAL - 1 else "Siguiente ›")

    def _validar(self):
        from datetime import date
        v = {k: x.get().strip() for k, x in self.v.items()}
        if self.paso == 0 and (not v["moneda_simbolo"] or not v["moneda_codigo"]):
            messagebox.showerror(APP, "Escribe el símbolo y el código de la moneda.", parent=self)
            return False
        if self.paso == 1:
            if not v["nombre"]:
                messagebox.showerror(APP, "Escribe el nombre de la obra.", parent=self)
                return False
            try:
                ini = date.fromisoformat(v["inicio"]) if v["inicio"] else None
                fin = date.fromisoformat(v["fin"]) if v["fin"] else None
                cont = num(v["contingencia"] or "0")
                if not 0 <= cont <= 100:
                    raise ValueError
            except ValueError:
                messagebox.showerror(APP, "Revisa las fechas (AAAA-MM-DD) y la contingencia (0 a 100).", parent=self)
                return False
            if ini and fin and fin <= ini:
                messagebox.showerror(APP, "La fecha de fin debe ser posterior a la de inicio.", parent=self)
                return False
        return True

    def _siguiente(self):
        if not self._validar():
            return
        if self.paso < self.TOTAL - 1:
            self.paso += 1
            self._mostrar()
        else:
            r = {k: x.get().strip() for k, x in self.v.items()}
            r["contingencia"] = num(r["contingencia"] or "0")
            self.resultado = r
            self.destroy()

    def _atras(self):
        if self.paso:
            self.paso -= 1
            self._mostrar()

    def _omitir(self):
        self.resultado = None
        self.destroy()


# ----------------------------------------------------------------------------
# PANTALLA DE PRESENTACIÓN (splash)
# ----------------------------------------------------------------------------
class Splash(tk.Toplevel):
    """Ventana de bienvenida sin bordes mientras la aplicación se prepara."""

    def __init__(self, master, version, imagen=None):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        fondo = "#0a1330"
        self.configure(bg=fondo)
        ancho, alto = px(480), px(300)
        x = (self.winfo_screenwidth() - ancho) // 2
        y = (self.winfo_screenheight() - alto) // 3
        self.geometry(f"{ancho}x{alto}+{x}+{y}")
        marco = tk.Frame(self, bg=fondo, highlightbackground="#3b82f6", highlightthickness=2)
        marco.pack(fill="both", expand=True)
        self._imagen = imagen
        if imagen is not None:
            tk.Label(marco, image=imagen, bg=fondo).pack(pady=(px(28), px(4)))
        tk.Label(marco, text="ObraClara", bg=fondo, fg="#ffffff",
                 font=("Segoe UI", 26, "bold")).pack()
        tk.Label(marco, text=f"Control de obra  ·  versión {version}", bg=fondo, fg="#93c5fd",
                 font=("Segoe UI", 10)).pack()
        self.lbl = tk.Label(marco, text="Cargando…", bg=fondo, fg="#94a3b8", font=("Segoe UI", 9))
        self.lbl.pack(pady=(px(16), 0))
        self.update()

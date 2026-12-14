"""
ObraClara - Punto de entrada.

    python obraclara.py                 -> abre la aplicación
    python obraclara.py licencia.lic    -> abre y activa esa licencia (así funciona el doble clic en un .lic)
"""
import sys

if sys.platform == "win32":
    try:
        from ctypes import windll
        # 1) Nitidez: avisar que la app soporta pantallas de alta resolución ANTES de crear la ventana.
        try:
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            windll.user32.SetProcessDPIAware()
        # 2) Identidad propia en la barra de tareas: así Windows muestra el icono de ObraClara
        #    y no el de Python.
        from obraclara_app.config import APP_ID
        windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass

from obraclara_app.app import App


def main():
    archivo = next((a for a in sys.argv[1:] if a.lower().endswith(".lic")), None)
    app = App(archivo_lic=archivo)
    if app.autenticado:
        app.mainloop()


if __name__ == "__main__":
    main()

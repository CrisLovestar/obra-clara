"""
Genera el icono de ObraClara (assets/icono.png, icono_512.png, icono_1024.png e icono.ico).

    pip install pillow
    python generar_icono.py

Cambia los colores de abajo para usar tu propia marca y vuelve a construir el instalador.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ASSETS = Path(__file__).resolve().parent.parent / "assets"
COLOR_FONDO_ARRIBA, COLOR_FONDO_ABAJO = "#2f6bff", "#0a1330"
COLOR_ARCO_INICIO, COLOR_ARCO_FIN = "#22d3ee", "#4ade80"
COLORES_BARRAS = ("#ffffff", "#93c5fd", "#fbbf24")

S = 2048                      # se dibuja grande y se reduce (bordes suaves)


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def punto(cx, cy, R, grados):
    r = math.radians(grados)
    return cx + R * math.cos(r), cy + R * math.sin(r)


def dibujar():
    fondo = Image.new("RGB", (S, S))
    d = ImageDraw.Draw(fondo)
    c1, c2 = hexc(COLOR_FONDO_ARRIBA), hexc(COLOR_FONDO_ABAJO)
    for y in range(S):
        d.line([(0, y), (S, y)], fill=lerp(c1, c2, (y / S) ** 0.8))
    mascara = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.225), fill=255)
    icono = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    icono.paste(fondo, (0, 0), mascara)

    brillo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(brillo).ellipse((-S * 0.25, -S * 0.75, S * 1.25, S * 0.42), fill=(255, 255, 255, 34))
    brillo = brillo.filter(ImageFilter.GaussianBlur(S * 0.012))
    recorte = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    recorte.paste(brillo, (0, 0), mascara)
    icono = Image.alpha_composite(icono, recorte)

    cap = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cap)
    cx = cy = S // 2
    R, W = int(S * 0.315), int(S * 0.085)
    caja = (cx - R - W // 2, cy - R - W // 2, cx + R + W // 2, cy + R + W // 2)
    cd.ellipse(caja, outline=(255, 255, 255, 46), width=W)

    total = 300
    a0, a1 = hexc(COLOR_ARCO_INICIO), hexc(COLOR_ARCO_FIN)
    for i in range(total * 2):
        ang = -90 + i / 2
        cd.arc(caja, ang, ang + 1.2, fill=lerp(a0, a1, i / (total * 2)) + (255,), width=W)
    rad = W // 2
    for g, col in ((-90, a0), (-90 + total, a1)):
        x, y = punto(cx, cy, R, g)
        cd.ellipse((x - rad, y - rad, x + rad, y + rad), fill=col + (255,))

    base = cy + int(R * 0.50)
    ancho, sep = int(S * 0.085), int(S * 0.030)
    x0 = cx - (3 * ancho + 2 * sep) // 2
    for i, (h, c) in enumerate(zip((0.17, 0.28, 0.40), COLORES_BARRAS)):
        x = x0 + i * (ancho + sep)
        cd.rounded_rectangle((x, base - int(S * h), x + ancho, base), radius=int(ancho * 0.32),
                             fill=hexc(c) + (255,))
    cd.rounded_rectangle((x0 - int(S * 0.02), base + int(S * 0.018),
                          x0 + 3 * ancho + 2 * sep + int(S * 0.02), base + int(S * 0.034)),
                         radius=int(S * 0.008), fill=(255, 255, 255, 130))

    x, y = punto(cx, cy, R, -90 + total)
    r2 = int(S * 0.062)
    cd.ellipse((x - r2, y - r2, x + r2, y + r2), fill=(255, 255, 255, 255))
    cd.line([(x - r2 * 0.50, y + r2 * 0.02), (x - r2 * 0.12, y + r2 * 0.42), (x + r2 * 0.55, y - r2 * 0.38)],
            fill=hexc("#16a34a") + (255,), width=int(r2 * 0.32), joint="curve")

    sombra = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sombra.putalpha(cap.filter(ImageFilter.GaussianBlur(S * 0.012)).split()[3].point(lambda v: int(v * 0.35)))
    icono = Image.alpha_composite(icono, sombra)
    icono = Image.alpha_composite(icono, cap)

    borde = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(borde).rounded_rectangle((S * 0.012, S * 0.012, S * 0.988, S * 0.988),
                                            radius=int(S * 0.215), outline=(255, 255, 255, 38),
                                            width=int(S * 0.006))
    return Image.alpha_composite(icono, borde)


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    m = dibujar().resize((1024, 1024), Image.LANCZOS)
    m.save(ASSETS / "icono_1024.png")
    m.resize((512, 512), Image.LANCZOS).save(ASSETS / "icono_512.png")
    m.resize((256, 256), Image.LANCZOS).save(ASSETS / "icono.png")
    m.save(ASSETS / "icono.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Iconos generados en", ASSETS)

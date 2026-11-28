"""
Visual ESMS — GENERADOR DE 32 ESCUDOS FICTICIOS HERÁLDICOS EN ALTA RESOLUCIÓN
Genera 32 escudos elegantes de fútbol (256x256 RGBA transparentes, renderizados a
1024x1024 supersampleados con Pillow + LANCZOS) en static/escudos_ficticios/
y permite estampar opcionalmente un monograma de 3 letras centrado.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
FICTIONAL_SHIELDS_DIR = ROOT_DIR / "static" / "escudos_ficticios"

# Catálogo determinista de 32 diseños elegantes y variados
FICTIONAL_SHIELD_SPECS: List[Dict[str, Any]] = [
    {"id": "ficticio_01", "nombre": "Blasón Carmesí Real", "silueta": "real", "patron": "rayas_verticales", "emblema": "estrella", "c1": "#be123c", "c2": "#0f172a", "metal": "#fbbf24"},
    {"id": "ficticio_02", "nombre": "Estrella Azul Noche", "silueta": "clasico", "patron": "banda_diagonal", "emblema": "estrella", "c1": "#0f172a", "c2": "#2563eb", "metal": "#e2e8f0"},
    {"id": "ficticio_03", "nombre": "Esmeralda Imperial", "silueta": "ingles", "patron": "mitades", "emblema": "corona", "c1": "#047857", "c2": "#ffffff", "metal": "#fbbf24"},
    {"id": "ficticio_04", "nombre": "Ámbar Atlético", "silueta": "circular", "patron": "sol_estrella", "emblema": "balon", "c1": "#1e293b", "c2": "#d97706", "metal": "#fde68a"},
    {"id": "ficticio_05", "nombre": "Cruz de Plata", "silueta": "suizo", "patron": "cruz", "emblema": "rombo", "c1": "#1d4ed8", "c2": "#ffffff", "metal": "#e2e8f0"},
    {"id": "ficticio_06", "nombre": "Púrpura Soberano", "silueta": "real", "patron": "cuadrantes", "emblema": "corona", "c1": "#581c87", "c2": "#f8fafc", "metal": "#fbbf24"},
    {"id": "ficticio_07", "nombre": "Chevrón Turquesa", "silueta": "hexagonal", "patron": "chevron", "emblema": "estrella", "c1": "#0f172a", "c2": "#0d9488", "metal": "#99f6e4"},
    {"id": "ficticio_08", "nombre": "Furia Naranja", "silueta": "ingles", "patron": "rayas_verticales", "emblema": "balon", "c1": "#ea580c", "c2": "#111827", "metal": "#fbbf24"},
    {"id": "ficticio_09", "nombre": "Blasón Borgoña", "silueta": "clasico", "patron": "franjas_horizontales", "emblema": "tri_estrellas", "c1": "#881337", "c2": "#1e3a8a", "metal": "#fbbf24"},
    {"id": "ficticio_10", "nombre": "Círculo Celeste", "silueta": "circular", "patron": "banda_diagonal", "emblema": "estrella", "c1": "#0284c7", "c2": "#ffffff", "metal": "#fbbf24"},
    {"id": "ficticio_11", "nombre": "Oro y Obsidiana", "silueta": "hexagonal", "patron": "mitades", "emblema": "rombo", "c1": "#111827", "c2": "#b45309", "metal": "#fde68a"},
    {"id": "ficticio_12", "nombre": "Escudo Atlante", "silueta": "suizo", "patron": "rayas_verticales", "emblema": "escudete", "c1": "#0369a1", "c2": "#e0f2fe", "metal": "#fbbf24"},
    {"id": "ficticio_13", "nombre": "Corona Rubí", "silueta": "real", "patron": "chevron", "emblema": "estrella", "c1": "#991b1b", "c2": "#ffffff", "metal": "#fbbf24"},
    {"id": "ficticio_14", "nombre": "Verde Bosque", "silueta": "clasico", "patron": "cruz", "emblema": "balon", "c1": "#14532d", "c2": "#f8fafc", "metal": "#fbbf24"},
    {"id": "ficticio_15", "nombre": "Índigo Estelar", "silueta": "circular", "patron": "sol_estrella", "emblema": "tri_estrellas", "c1": "#312e81", "c2": "#4f46e5", "metal": "#e2e8f0"},
    {"id": "ficticio_16", "nombre": "Vanguardia Roja", "silueta": "ingles", "patron": "banda_diagonal", "emblema": "escudete", "c1": "#dc2626", "c2": "#ffffff", "metal": "#cbd5e1"},
    {"id": "ficticio_17", "nombre": "Cuartel de Oro", "silueta": "clasico", "patron": "cuadrantes", "emblema": "corona", "c1": "#ca8a04", "c2": "#0f172a", "metal": "#fef08a"},
    {"id": "ficticio_18", "nombre": "Acero del Norte", "silueta": "hexagonal", "patron": "franjas_horizontales", "emblema": "estrella", "c1": "#334155", "c2": "#38bdf8", "metal": "#f1f5f9"},
    {"id": "ficticio_19", "nombre": "Albiverde Clásico", "silueta": "suizo", "patron": "rayas_verticales", "emblema": "tri_estrellas", "c1": "#16a34a", "c2": "#ffffff", "metal": "#fbbf24"},
    {"id": "ficticio_20", "nombre": "Blasón Magenta", "silueta": "ingles", "patron": "chevron", "emblema": "rombo", "c1": "#9d174d", "c2": "#0f172a", "metal": "#f9a8d4"},
    {"id": "ficticio_21", "nombre": "Sol de Levante", "silueta": "circular", "patron": "rayas_verticales", "emblema": "balon", "c1": "#b91c1c", "c2": "#1d4ed8", "metal": "#fbbf24"},
    {"id": "ficticio_22", "nombre": "Real Marino", "silueta": "real", "patron": "mitades", "emblema": "escudete", "c1": "#1e3a8a", "c2": "#ffffff", "metal": "#fbbf24"},
    {"id": "ficticio_23", "nombre": "Cobre y Carbón", "silueta": "hexagonal", "patron": "banda_diagonal", "emblema": "corona", "c1": "#1c1917", "c2": "#c2410c", "metal": "#fdba74"},
    {"id": "ficticio_24", "nombre": "Cruz Esmeralda", "silueta": "clasico", "patron": "cruz", "emblema": "estrella", "c1": "#065f46", "c2": "#34d399", "metal": "#fef08a"},
    {"id": "ficticio_25", "nombre": "Violeta Real", "silueta": "suizo", "patron": "sol_estrella", "emblema": "corona", "c1": "#4c1d95", "c2": "#7c3aed", "metal": "#fde68a"},
    {"id": "ficticio_26", "nombre": "Albinegro Histórico", "silueta": "ingles", "patron": "rayas_verticales", "emblema": "tri_estrellas", "c1": "#0f172a", "c2": "#f8fafc", "metal": "#fbbf24"},
    {"id": "ficticio_27", "nombre": "Banda Carmín", "silueta": "circular", "patron": "banda_diagonal", "emblema": "rombo", "c1": "#ffffff", "c2": "#e11d48", "metal": "#0f172a"},
    {"id": "ficticio_28", "nombre": "Cuadrante Marino", "silueta": "real", "patron": "cuadrantes", "emblema": "balon", "c1": "#0c4a6e", "c2": "#0ea5e9", "metal": "#fde68a"},
    {"id": "ficticio_29", "nombre": "Escudo Fenix", "silueta": "hexagonal", "patron": "chevron", "emblema": "estrella", "c1": "#7f1d1d", "c2": "#f59e0b", "metal": "#fef08a"},
    {"id": "ficticio_30", "nombre": "Bicolor Jade", "silueta": "suizo", "patron": "mitades", "emblema": "escudete", "c1": "#0f766e", "c2": "#1e293b", "metal": "#e2e8f0"},
    {"id": "ficticio_31", "nombre": "Franjas de Plata", "silueta": "clasico", "patron": "franjas_horizontales", "emblema": "estrella", "c1": "#1e293b", "c2": "#64748b", "metal": "#e2e8f0"},
    {"id": "ficticio_32", "nombre": "Corona Imperial", "silueta": "real", "patron": "sol_estrella", "emblema": "tri_estrellas", "c1": "#0f172a", "c2": "#e11d48", "metal": "#fbbf24"},
]


def _hex_to_rgb(h: str) -> Tuple[int, int, int]:
    s = h.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def _darken(rgb: Tuple[int, int, int], factor: float = 0.72) -> Tuple[int, int, int]:
    return tuple(max(0, int(c * factor)) for c in rgb)


def _lighten(rgb: Tuple[int, int, int], factor: float = 0.25) -> Tuple[int, int, int]:
    return tuple(min(255, int(c + (255 - c) * factor)) for c in rgb)


def _cubic(p0, p1, p2, p3, S: int, steps: int = 36):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x * S, y * S))
    return pts


def _pt(x: float, y: float, S: int) -> Tuple[float, float]:
    return (x * S, y * S)


def _silhouette_polygons(silueta: str, inset: float, S: int) -> List[Tuple[float, float]]:
    """Devuelve polígono cerrado (coordenadas en grilla 0..100 escalada por S)."""
    k = inset
    if silueta == "circular":
        cx, cy, r = 50.0, 50.0, 44.0 - k
        return [
            ((cx + r * math.cos(a)) * S, (cy + r * math.sin(a)) * S)
            for a in [2 * math.pi * i / 96 for i in range(96)]
        ]

    if silueta == "hexagonal":
        return [
            _pt(50, 7 + k, S),
            _pt(88 - k, 24 + k * 0.5, S),
            _pt(88 - k, 64 - k * 0.3, S),
            _pt(50, 94 - k, S),
            _pt(12 + k, 64 - k * 0.3, S),
            _pt(12 + k, 24 + k * 0.5, S),
        ]

    if silueta == "ingles":
        top_y = 11 + k
        return (
            [_pt(13 + k, top_y, S), _pt(50, top_y + 4, S), _pt(87 - k, top_y, S), _pt(87 - k, 52, S)]
            + _cubic((87 - k, 52), (87 - k, 74), (70 - k * 0.5, 86), (50, 94 - k), S)[1:]
            + _cubic((50, 94 - k), (30 + k * 0.5, 86), (13 + k, 74), (13 + k, 52), S)[1:]
        )

    if silueta == "suizo":
        return (
            [_pt(50, 7 + k, S), _pt(86 - k, 15 + k * 0.8, S), _pt(83 - k, 54, S)]
            + _cubic((83 - k, 54), (80 - k, 76), (66 - k * 0.4, 87), (50, 94 - k), S)[1:]
            + _cubic((50, 94 - k), (34 + k * 0.4, 87), (20 + k, 76), (17 + k, 54), S)[1:]
            + [_pt(14 + k, 15 + k * 0.8, S)]
        )

    # 'clasico' y 'real' (real añade corona arriba)
    top_base = 22 if silueta == "real" else 10
    return (
        [_pt(13 + k, top_base + k, S), _pt(87 - k, top_base + k, S), _pt(87 - k, 52, S)]
        + _cubic((87 - k, 52), (87 - k, 75), (69 - k * 0.5, 87), (50, 94 - k), S)[1:]
        + _cubic((50, 94 - k), (31 + k * 0.5, 87), (13 + k, 75), (13 + k, 52), S)[1:]
    )


def _draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r_out: float, r_in: float, fill: Tuple[int, ...]):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def _draw_crown(draw: ImageDraw.ImageDraw, cx: float, cy: float, w: float, h: float, fill: Tuple[int, ...], accent: Tuple[int, ...]):
    x0, x1 = cx - w / 2, cx + w / 2
    y_bot = cy + h / 2
    y_top = cy - h / 2
    pts = [
        (x0 + w * 0.1, y_bot),
        (x0, y_top + h * 0.2),
        (x0 + w * 0.28, y_top + h * 0.55),
        (cx, y_top),
        (x1 - w * 0.28, y_top + h * 0.55),
        (x1, y_top + h * 0.2),
        (x1 - w * 0.1, y_bot),
    ]
    draw.polygon(pts, fill=fill)
    draw.rounded_rectangle([x0 + w * 0.08, y_bot - h * 0.22, x1 - w * 0.08, y_bot + h * 0.04], radius=max(2, int(h * 0.1)), fill=accent)


def _make_metal_gradient(W: int, metal_hex: str) -> Image.Image:
    base = _hex_to_rgb(metal_hex)
    hi = _lighten(base, 0.42)
    lo = _darken(base, 0.68)
    img = Image.new("RGBA", (W, W))
    px = img.load()
    denom = float(2 * (W - 1))
    lut = []
    for k in range(2 * W - 1):
        t = k / denom
        if t < 0.45:
            u = t / 0.45
            c = tuple(int(hi[i] + (base[i] - hi[i]) * u) for i in range(3))
        else:
            u = (t - 0.45) / 0.55
            c = tuple(int(base[i] + (lo[i] - base[i]) * u) for i in range(3))
        lut.append((*c, 255))
    for y in range(W):
        for x in range(W):
            px[x, y] = lut[x + y]
    return img


def render_fictional_shield(spec: Dict[str, Any], monogram: Optional[str] = None, size: int = 256) -> Image.Image:
    """Renderiza un escudo heráldico elegante a 1024x1024 y lo escala limpiamente a `size`."""
    S = 10  # 100 * 10 = 1000px master
    W = 100 * S
    c1 = _hex_to_rgb(spec["c1"])
    c2 = _hex_to_rgb(spec["c2"])
    metal = _hex_to_rgb(spec["metal"])
    sil = spec["silueta"]
    pat = spec["patron"]
    emb = spec["emblema"]

    canvas = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    metal_grad = _make_metal_gradient(W, spec["metal"])

    # Si silueta 'real', corona superior heráldica
    if sil == "real":
        crown_mask = Image.new("L", (W, W), 0)
        _draw_crown(ImageDraw.Draw(crown_mask), 50 * S, 12.5 * S, 36 * S, 13 * S, 255, 255)
        canvas.paste(metal_grad, (0, 0), crown_mask)

    # Borde metálico exterior sólido (0 muescas)
    outer_poly = _silhouette_polygons(sil, inset=0.0, S=S)
    outer_mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(outer_mask).polygon(outer_poly, fill=255)

    # Sombra suave detrás del escudo
    drop = outer_mask.filter(ImageFilter.GaussianBlur(radius=2.2 * S))
    drop_img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    drop_img.paste(Image.new("RGBA", (W, W), (15, 23, 42, 75)), (0, int(1.6 * S)), drop)
    canvas = Image.alpha_composite(drop_img, canvas)
    canvas.paste(metal_grad, (0, 0), outer_mask)

    # Campo interior con patrón futbolístico
    inner_poly = _silhouette_polygons(sil, inset=4.8, S=S)
    inner_mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(inner_mask).polygon(inner_poly, fill=255)

    field = Image.new("RGBA", (W, W), (*c1, 255))
    fd = ImageDraw.Draw(field)

    if pat == "rayas_verticales":
        stripe_w = 13.5 * S
        for i in range(-4, 6):
            if i % 2 == 0:
                x0 = 50 * S + (i - 0.5) * stripe_w
                fd.rectangle([x0, 0, x0 + stripe_w, W], fill=(*c2, 255))
    elif pat == "franjas_horizontales":
        band_h = 14.5 * S
        for i in range(0, 8):
            if i % 2 == 1:
                y0 = i * band_h
                fd.rectangle([0, y0, W, y0 + band_h], fill=(*c2, 255))
    elif pat == "mitades":
        fd.rectangle([50 * S, 0, W, W], fill=(*c2, 255))
    elif pat == "cuadrantes":
        cy_mid = 54 * S if sil == "real" else 48 * S
        fd.rectangle([50 * S, 0, W, cy_mid], fill=(*c2, 255))
        fd.rectangle([0, cy_mid, 50 * S, W], fill=(*c2, 255))
    elif pat == "banda_diagonal":
        fd.polygon([(0, 14 * S), (22 * S, 0), (W, 78 * S), (78 * S, W)], fill=(*metal, 255))
        fd.polygon([(0, 18 * S), (18 * S, 0), (W, 82 * S), (82 * S, W)], fill=(*c2, 255))
    elif pat == "chevron":
        cy_v = 56 * S if sil == "real" else 50 * S
        fd.polygon([(0, cy_v - 18 * S), (50 * S, cy_v + 12 * S), (W, cy_v - 18 * S), (W, cy_v - 2 * S), (50 * S, cy_v + 28 * S), (0, cy_v - 2 * S)], fill=(*metal, 255))
        fd.polygon([(0, cy_v - 14 * S), (50 * S, cy_v + 15 * S), (W, cy_v - 14 * S), (W, cy_v - 5 * S), (50 * S, cy_v + 24 * S), (0, cy_v - 5 * S)], fill=(*c2, 255))
    elif pat == "cruz":
        cy_c = 52 * S if sil == "real" else 47 * S
        fd.rectangle([41 * S, 0, 59 * S, W], fill=(*c2, 255))
        fd.rectangle([0, cy_c - 9 * S, W, cy_c + 9 * S], fill=(*c2, 255))
    elif pat == "sol_estrella":
        cy_s = 54 * S if sil == "real" else 50 * S
        for i in range(12):
            a1 = 2 * math.pi * i / 12
            a2 = a1 + math.pi / 24
            pts = [
                (50 * S, cy_s),
                (50 * S + 70 * S * math.cos(a1), cy_s + 70 * S * math.sin(a1)),
                (50 * S + 70 * S * math.cos(a2), cy_s + 70 * S * math.sin(a2)),
            ]
            fd.polygon(pts, fill=(*c2, 110))

    # Brillo especular lateral sutil (efecto heráldico premium)
    gloss = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).rectangle([0, 0, 50 * S, W], fill=(255, 255, 255, 24))
    field = Image.alpha_composite(field, gloss)

    # Sombra interior sutil en el borde del campo
    canvas.paste(field, (0, 0), inner_mask)

    # Emblema central o Monograma de 3 letras
    cy_center = 56 * S if sil == "real" else 50 * S
    emblem_layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ed = ImageDraw.Draw(emblem_layer)
    badge_bg = (*_darken(c1, 0.55), 235)
    metal_hi = (*_lighten(metal, 0.35), 255)
    metal_solid = (*metal, 255)

    if monogram and monogram.strip():
        code = monogram.strip().upper()[:3]
        # Cinta / medallón elegante para las 3 letras
        ed.rounded_rectangle(
            [20 * S, cy_center - 13 * S, 80 * S, cy_center + 13 * S],
            radius=7 * S,
            fill=(15, 23, 42, 240),
            outline=metal_solid,
            width=int(2.2 * S),
        )
        font = None
        for font_path in [
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]:
            if Path(font_path).exists():
                try:
                    font = ImageFont.truetype(font_path, int(17.5 * S))
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()
        bbox = ed.textbbox((0, 0), code, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = 50 * S - tw / 2 - bbox[0]
        ty = cy_center - th / 2 - bbox[1]
        ed.text((tx, ty), code, font=font, fill=metal_hi)
    else:
        if emb == "estrella":
            ed.ellipse([33 * S, cy_center - 17 * S, 67 * S, cy_center + 17 * S], fill=badge_bg, outline=metal_solid, width=int(2.2 * S))
            _draw_star(ed, 50 * S, cy_center, 12.5 * S, 5.2 * S, metal_hi)
        elif emb == "corona":
            ed.ellipse([32 * S, cy_center - 17 * S, 68 * S, cy_center + 17 * S], fill=badge_bg, outline=metal_solid, width=int(2.2 * S))
            _draw_crown(ed, 50 * S, cy_center, 22 * S, 13 * S, metal_hi, metal_solid)
        elif emb == "rombo":
            pts_o = [(50 * S, cy_center - 19 * S), (68 * S, cy_center), (50 * S, cy_center + 19 * S), (32 * S, cy_center)]
            pts_i = [(50 * S, cy_center - 12 * S), (61 * S, cy_center), (50 * S, cy_center + 12 * S), (39 * S, cy_center)]
            ed.polygon(pts_o, fill=badge_bg)
            ed.line(pts_o + [pts_o[0]], fill=metal_solid, width=int(2.2 * S))
            ed.polygon(pts_i, fill=metal_hi)
        elif emb == "balon":
            r_b = 15 * S
            ed.ellipse([50 * S - r_b, cy_center - r_b, 50 * S + r_b, cy_center + r_b], fill=(248, 250, 252, 255), outline=(15, 23, 42, 255), width=int(2.2 * S))
            # Pentágono central + líneas clásicas de balón
            pent = [
                (50 * S + 6.2 * S * math.cos(-math.pi / 2 + i * 2 * math.pi / 5), cy_center + 6.2 * S * math.sin(-math.pi / 2 + i * 2 * math.pi / 5))
                for i in range(5)
            ]
            ed.polygon(pent, fill=(15, 23, 42, 255))
            for px_v, py_v in pent:
                dx, dy = px_v - 50 * S, py_v - cy_center
                ed.line([(px_v, py_v), (50 * S + dx * 2.3, cy_center + dy * 2.3)], fill=(15, 23, 42, 255), width=int(1.6 * S))
        elif emb == "tri_estrellas":
            ed.rounded_rectangle([24 * S, cy_center - 10 * S, 76 * S, cy_center + 10 * S], radius=9 * S, fill=badge_bg, outline=metal_solid, width=int(2 * S))
            _draw_star(ed, 35 * S, cy_center, 5.8 * S, 2.5 * S, metal_hi)
            _draw_star(ed, 50 * S, cy_center - 1.5 * S, 7.2 * S, 3.1 * S, metal_hi)
            _draw_star(ed, 65 * S, cy_center, 5.8 * S, 2.5 * S, metal_hi)
        else:
            # escudete
            mini_o = [(36 * S, cy_center - 14 * S), (64 * S, cy_center - 14 * S), (64 * S, cy_center + 2 * S), (50 * S, cy_center + 16 * S), (36 * S, cy_center + 2 * S)]
            ed.polygon(mini_o, fill=badge_bg)
            ed.line(mini_o + [mini_o[0]], fill=metal_solid, width=int(2.4 * S))
            _draw_star(ed, 50 * S, cy_center - 1 * S, 6.5 * S, 2.8 * S, metal_hi)

    # Recortar emblema dentro del campo interior
    clipped_emblem = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    clipped_emblem.paste(emblem_layer, (0, 0), inner_mask)
    canvas = Image.alpha_composite(canvas, clipped_emblem)

    # Redimensionar limpiamente
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def ensure_fictional_shields_catalog(force: bool = False) -> List[Dict[str, Any]]:
    """Genera los 32 escudos ficticios en static/escudos_ficticios/ si aún no existen."""
    FICTIONAL_SHIELDS_DIR.mkdir(parents=True, exist_ok=True)
    catalog_out: List[Dict[str, Any]] = []

    for spec in FICTIONAL_SHIELD_SPECS:
        fname = f"{spec['id']}.png"
        fpath = FICTIONAL_SHIELDS_DIR / fname
        if force or not fpath.exists():
            im = render_fictional_shield(spec, monogram=None, size=256)
            im.save(fpath, format="PNG", optimize=True)
        catalog_out.append({
            **spec,
            "filename": fname,
            "url": f"/static/escudos_ficticios/{fname}",
        })

    manifest_path = FICTIONAL_SHIELDS_DIR / "catalog.json"
    if force or not manifest_path.exists():
        manifest_path.write_text(json.dumps(catalog_out, ensure_ascii=False, indent=2), encoding="utf-8")

    return catalog_out

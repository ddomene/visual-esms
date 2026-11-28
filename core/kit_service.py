"""
Visual ESMS — Servicio de Camisetas Genéricas (16 Local + 16 Visitante) y Gestor de Camisetas por Club.
- Genera 32 diseños vectoriales-rasterizados con Pillow en static/camisetas_genericas/.
- Permite asignar camisetas genéricas, subir imágenes 1 a 1 o importar un ZIP asignando cada imagen
  al club y equipación (1 = Local, 2 = Visitante, 3 = Tercera) con el formato estándar `<codigo><slot>.png`.
"""

from __future__ import annotations

import base64
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from core.constants import equipos_liga

ROOT_DIR = Path(__file__).resolve().parent.parent
GENERIC_KITS_DIR = ROOT_DIR / "static" / "camisetas_genericas"
CLUB_KITS_DIR = ROOT_DIR / "static" / "camisetas"

MAX_ZIP_FILE_BYTES = 10 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 64 * 1024 * 1024
VALID_IMG_EXTS = (".png", ".jpg", ".jpeg", ".webp")

# 32 camisetas genéricas: 16 Locales + 16 Visitantes
GENERIC_KIT_SPECS: List[Dict[str, Any]] = [
    # --- 16 LOCALES ---
    {"id": "local_01", "tipo": "local", "nombre": "Franjas Carmesí", "patron": "stripes", "c1": "#c81e1e", "c2": "#ffffff", "trim": "#111827"},
    {"id": "local_02", "tipo": "local", "nombre": "Azul Real Clásico", "patron": "solid_sleeves", "c1": "#1d4ed8", "c2": "#ffffff", "trim": "#fbbf24"},
    {"id": "local_03", "tipo": "local", "nombre": "Banda Imperial", "patron": "sash", "c1": "#ffffff", "c2": "#b91c1c", "trim": "#0f172a"},
    {"id": "local_04", "tipo": "local", "nombre": "Verdiblanca Clásica", "patron": "stripes", "c1": "#047857", "c2": "#ffffff", "trim": "#064e3b"},
    {"id": "local_05", "tipo": "local", "nombre": "Oro y Marino", "patron": "hoops", "c1": "#0f172a", "c2": "#f59e0b", "trim": "#fde68a"},
    {"id": "local_06", "tipo": "local", "nombre": "Mitades Borgoña", "patron": "halves", "c1": "#881337", "c2": "#1e3a8a", "trim": "#fbbf24"},
    {"id": "local_07", "tipo": "local", "nombre": "Chevrón Turquesa", "patron": "chevron", "c1": "#0f766e", "c2": "#0f172a", "trim": "#99f6e4"},
    {"id": "local_08", "tipo": "local", "nombre": "Furia Naranja", "patron": "chest_band", "c1": "#ea580c", "c2": "#111827", "trim": "#ffffff"},
    {"id": "local_09", "tipo": "local", "nombre": "Celeste Marino", "patron": "stripes", "c1": "#0284c7", "c2": "#e0f2fe", "trim": "#0c4a6e"},
    {"id": "local_10", "tipo": "local", "nombre": "Púrpura Real", "patron": "pinstripes", "c1": "#6d28d9", "c2": "#ddd6fe", "trim": "#fbbf24"},
    {"id": "local_11", "tipo": "local", "nombre": "Rojinegra Clásica", "patron": "stripes", "c1": "#dc2626", "c2": "#111827", "trim": "#f8fafc"},
    {"id": "local_12", "tipo": "local", "nombre": "Amarilla Solar", "patron": "solid_sleeves", "c1": "#eab308", "c2": "#1e3a8a", "trim": "#1e3a8a"},
    {"id": "local_13", "tipo": "local", "nombre": "Bosque Dorado", "patron": "chest_band", "c1": "#14532d", "c2": "#f59e0b", "trim": "#dcfce7"},
    {"id": "local_14", "tipo": "local", "nombre": "Azulgrana Rayada", "patron": "stripes", "c1": "#9f1239", "c2": "#1d4ed8", "trim": "#fbbf24"},
    {"id": "local_15", "tipo": "local", "nombre": "Blanca y Oro", "patron": "pinstripes", "c1": "#f8fafc", "c2": "#d97706", "trim": "#1e293b"},
    {"id": "local_16", "tipo": "local", "nombre": "Acero y Coral", "patron": "halves", "c1": "#1e293b", "c2": "#f43f5e", "trim": "#f8fafc"},
    # --- 16 VISITANTES ---
    {"id": "visitante_01", "tipo": "visitante", "nombre": "Obsidiana Oro", "patron": "solid_sleeves", "c1": "#111827", "c2": "#1f2937", "trim": "#fbbf24"},
    {"id": "visitante_02", "tipo": "visitante", "nombre": "Hielo Polar", "patron": "chevron", "c1": "#e0f2fe", "c2": "#0284c7", "trim": "#0f172a"},
    {"id": "visitante_03", "tipo": "visitante", "nombre": "Blanca Noche", "patron": "chest_band", "c1": "#ffffff", "c2": "#0f172a", "trim": "#e11d48"},
    {"id": "visitante_04", "tipo": "visitante", "nombre": "Menta Eléctrica", "patron": "sash", "c1": "#d1fae5", "c2": "#059669", "trim": "#064e3b"},
    {"id": "visitante_05", "tipo": "visitante", "nombre": "Carbón Neón", "patron": "pinstripes", "c1": "#18181b", "c2": "#84cc16", "trim": "#a3e635"},
    {"id": "visitante_06", "tipo": "visitante", "nombre": "Arena y Bronce", "patron": "hoops", "c1": "#fef3c7", "c2": "#b45309", "trim": "#78350f"},
    {"id": "visitante_07", "tipo": "visitante", "nombre": "Lavanda Urbana", "patron": "solid_sleeves", "c1": "#ede9fe", "c2": "#7c3aed", "trim": "#4c1d95"},
    {"id": "visitante_08", "tipo": "visitante", "nombre": "Rosa Dinámico", "patron": "chevron", "c1": "#ffe4e6", "c2": "#e11d48", "trim": "#881337"},
    {"id": "visitante_09", "tipo": "visitante", "nombre": "Grafito Celeste", "patron": "chest_band", "c1": "#334155", "c2": "#38bdf8", "trim": "#f8fafc"},
    {"id": "visitante_10", "tipo": "visitante", "nombre": "Crema Esmeralda", "patron": "sash", "c1": "#fefce8", "c2": "#15803d", "trim": "#14532d"},
    {"id": "visitante_11", "tipo": "visitante", "nombre": "Índigo Plata", "patron": "pinstripes", "c1": "#1e1b4b", "c2": "#cbd5e1", "trim": "#94a3b8"},
    {"id": "visitante_12", "tipo": "visitante", "nombre": "Plata y Carmesí", "patron": "halves", "c1": "#e2e8f0", "c2": "#cbd5e1", "trim": "#be123c"},
    {"id": "visitante_13", "tipo": "visitante", "nombre": "Ámbar Oscuro", "patron": "solid_sleeves", "c1": "#292524", "c2": "#d97706", "trim": "#fde68a"},
    {"id": "visitante_14", "tipo": "visitante", "nombre": "Turquesa Claro", "patron": "hoops", "c1": "#ccfbf1", "c2": "#0d9488", "trim": "#134e4a"},
    {"id": "visitante_15", "tipo": "visitante", "nombre": "Cielo y Marino", "patron": "solid_sleeves", "c1": "#bae6fd", "c2": "#1e3a8a", "trim": "#1e3a8a"},
    {"id": "visitante_16", "tipo": "visitante", "nombre": "Blanca Minimal", "patron": "pinstripes", "c1": "#ffffff", "c2": "#94a3b8", "trim": "#0f172a"},
]


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _darken(rgb: Tuple[int, int, int], factor: float = 0.78) -> Tuple[int, int, int]:
    return tuple(max(0, min(255, int(c * factor))) for c in rgb)  # type: ignore[return-value]


def _render_jersey_image(spec: Dict[str, Any], size: int = 256) -> Image.Image:
    """Genera una camiseta futbolística estilizada en RGBA con supersampling 2x."""
    S = size * 2  # 512px canvas
    c1 = _hex_to_rgb(spec["c1"])
    c2 = _hex_to_rgb(spec["c2"])
    trim = _hex_to_rgb(spec["trim"])
    patron = spec["patron"]

    # Silueta principal de la camiseta (coordenadas normalizadas sobre 512x512)
    jersey_poly = [
        (190, 62),   # cuello izq
        (256, 98),   # cuello centro V
        (322, 62),   # cuello der
        (388, 86),   # hombro der
        (468, 178),  # manga der exterior
        (414, 242),  # manga der puño inferior
        (366, 206),  # axila der
        (362, 444),  # bajo der
        (150, 444),  # bajo izq
        (146, 206),  # axila izq
        (98, 242),   # manga izq puño inferior
        (44, 178),   # manga izq exterior
        (124, 86),   # hombro izq
    ]

    # Máscara principal
    mask = Image.new("L", (S, S), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.polygon(jersey_poly, fill=255)

    # Lienzo del patrón
    pattern_img = Image.new("RGBA", (S, S), (*c1, 255))
    pdraw = ImageDraw.Draw(pattern_img)

    if patron == "stripes":
        stripe_w = 34
        for x in range(120, 400, stripe_w * 2):
            pdraw.rectangle([x, 50, x + stripe_w, 460], fill=(*c2, 255))
    elif patron == "hoops":
        band_h = 46
        for y in range(110, 450, band_h * 2):
            pdraw.rectangle([30, y, 480, y + band_h], fill=(*c2, 255))
    elif patron == "sash":
        pdraw.polygon([(115, 70), (195, 70), (395, 450), (315, 450)], fill=(*c2, 255))
    elif patron == "halves":
        pdraw.rectangle([256, 40, 480, 460], fill=(*c2, 255))
    elif patron == "chevron":
        pdraw.polygon([(120, 145), (256, 238), (392, 145), (392, 210), (256, 303), (120, 210)], fill=(*c2, 255))
    elif patron == "chest_band":
        pdraw.rectangle([130, 178, 382, 266], fill=(*c2, 255))
        pdraw.rectangle([130, 168, 382, 178], fill=(*trim, 255))
        pdraw.rectangle([130, 266, 382, 276], fill=(*trim, 255))
    elif patron == "pinstripes":
        for x in range(154, 366, 22):
            pdraw.rectangle([x, 60, x + 5, 450], fill=(*c2, 255))
    elif patron == "solid_sleeves":
        # Mangas en color secundario
        pdraw.polygon([(124, 86), (170, 96), (146, 206), (98, 242), (44, 178)], fill=(*c2, 255))
        pdraw.polygon([(388, 86), (342, 96), (366, 206), (414, 242), (468, 178)], fill=(*c2, 255))

    # Sombreo lateral sutil para volumen 3D
    shade = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shade)
    sdraw.rectangle([146, 80, 172, 448], fill=(0, 0, 0, 24))
    sdraw.rectangle([340, 80, 366, 448], fill=(0, 0, 0, 34))
    sdraw.rectangle([146, 424, 366, 448], fill=(0, 0, 0, 28))
    pattern_img = Image.alpha_composite(pattern_img, shade)

    # Puños de las mangas
    pdraw = ImageDraw.Draw(pattern_img)
    pdraw.polygon([(44, 178), (62, 158), (116, 222), (98, 242)], fill=(*trim, 255))
    pdraw.polygon([(468, 178), (450, 158), (396, 222), (414, 242)], fill=(*trim, 255))

    # Ribete inferior
    pdraw.rectangle([148, 430, 364, 446], fill=(*trim, 255))

    # Cuello deportivo en V
    collar_outer = [(182, 58), (256, 114), (330, 58), (316, 52), (256, 94), (196, 52)]
    pdraw.polygon(collar_outer, fill=(*trim, 255))

    # Emblema minimalista en el pecho izquierdo
    badge_x, badge_y = 304, 166
    pdraw.ellipse([badge_x - 16, badge_y - 16, badge_x + 16, badge_y + 16], fill=(*trim, 235), outline=(255, 255, 255, 220), width=3)
    pdraw.ellipse([badge_x - 8, badge_y - 8, badge_x + 8, badge_y + 8], fill=(*_darken(c1, 0.85), 255))

    # Componer con la máscara
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(pattern_img, (0, 0), mask)

    # Contorno limpio de la silueta
    odraw = ImageDraw.Draw(out)
    odraw.line(jersey_poly + [jersey_poly[0]], fill=(15, 23, 42, 210), width=6, joint="curve")

    return out.resize((size, size), Image.Resampling.LANCZOS)


def ensure_generic_kits_catalog(force: bool = False) -> List[Dict[str, Any]]:
    """Garantiza que existan las 32 camisetas genéricas (16 local + 16 visitante) y su catalog.json."""
    GENERIC_KITS_DIR.mkdir(parents=True, exist_ok=True)
    catalog_path = GENERIC_KITS_DIR / "catalog.json"

    catalog: List[Dict[str, Any]] = []
    for spec in GENERIC_KIT_SPECS:
        fname = f"{spec['id']}.png"
        fpath = GENERIC_KITS_DIR / fname
        if force or not fpath.exists():
            im = _render_jersey_image(spec, size=256)
            im.save(fpath, format="PNG", optimize=True)
        catalog.append({
            **spec,
            "filename": fname,
            "url": f"/static/camisetas_genericas/{fname}",
        })

    if force or not catalog_path.exists():
        catalog_path.write_text(
            json.dumps(catalog, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return catalog


def _normalize_kit_image(raw_bytes: bytes, size: int = 256) -> Image.Image:
    """Valida una imagen y la normaliza a PNG RGBA cuadrado centrado manteniendo proporción."""
    try:
        im = Image.open(io.BytesIO(raw_bytes))
        im.load()
    except Exception as e:
        raise ValueError(f"Archivo de imagen no válido: {e}")

    im = im.convert("RGBA")
    im.thumbnail((size, size), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ox = (size - im.width) // 2
    oy = (size - im.height) // 2
    canvas.paste(im, (ox, oy), im)
    return canvas


def _validar_codigo_y_slot(codigo: str, slot: int | str) -> Tuple[str, int]:
    cod = re.sub(r"[^a-z0-9]", "", str(codigo or "").strip().lower())
    if not cod or len(cod) < 2 or len(cod) > 6:
        raise ValueError("Código de club inválido (debe tener entre 2 y 6 caracteres alfanuméricos).")
    try:
        s = int(slot)
    except (TypeError, ValueError):
        raise ValueError("La equipación debe ser 1 (Local), 2 (Visitante) o 3 (Tercera).")
    if s not in (1, 2, 3):
        raise ValueError("La equipación debe ser 1 (Local), 2 (Visitante) o 3 (Tercera).")
    return cod, s


def listar_camisetas_clubes() -> List[Dict[str, Any]]:
    """Devuelve todos los clubes registrados con el estado de sus camisetas (1, 2 y 3)."""
    CLUB_KITS_DIR.mkdir(parents=True, exist_ok=True)
    items: List[Dict[str, Any]] = []
    for cod, info in sorted(equipos_liga.items(), key=lambda kv: (kv[1].get("division", 99), kv[1].get("nombre", kv[0]).lower())):
        if cod.lower() == "lib":
            continue
        kits = {}
        for slot in (1, 2, 3):
            p = CLUB_KITS_DIR / f"{cod}{slot}.png"
            if p.exists():
                kits[str(slot)] = {
                    "exists": True,
                    "filename": p.name,
                    "url": f"/static/camisetas/{p.name}?v={int(p.stat().st_mtime)}",
                }
            else:
                kits[str(slot)] = {"exists": False, "filename": f"{cod}{slot}.png", "url": ""}
        items.append({
            "id": cod,
            "nombre": info.get("nombre", cod.upper()),
            "color": info.get("color", "#0f172a"),
            "division": int(info.get("division", 0)),
            "kits": kits,
        })
    return items


def asignar_camiseta_generica(codigo: str, slot: int | str, generic_id: str) -> Dict[str, Any]:
    """Asigna una de las 32 camisetas genéricas a `<codigo><slot>.png`."""
    cod, s = _validar_codigo_y_slot(codigo, slot)
    ensure_generic_kits_catalog()
    gid = re.sub(r"[^a-z0-9_]", "", str(generic_id or "").strip().lower())
    src = GENERIC_KITS_DIR / f"{gid}.png"
    if not src.exists():
        raise ValueError(f"Camiseta genérica '{generic_id}' no encontrada.")

    CLUB_KITS_DIR.mkdir(parents=True, exist_ok=True)
    dest = CLUB_KITS_DIR / f"{cod}{s}.png"
    dest.write_bytes(src.read_bytes())
    return {
        "status": "ok",
        "codigo": cod,
        "slot": s,
        "filename": dest.name,
        "url": f"/static/camisetas/{dest.name}?v={int(dest.stat().st_mtime)}",
        "mensaje": f"Camiseta genérica asignada como {dest.name}.",
    }


def subir_camiseta_individual(codigo: str, slot: int | str, raw_bytes: bytes) -> Dict[str, Any]:
    """Sube y normaliza una camiseta individual a `static/camisetas/<codigo><slot>.png`."""
    cod, s = _validar_codigo_y_slot(codigo, slot)
    if not raw_bytes:
        raise ValueError("Debes adjuntar una imagen de camiseta.")
    im = _normalize_kit_image(raw_bytes)
    CLUB_KITS_DIR.mkdir(parents=True, exist_ok=True)
    dest = CLUB_KITS_DIR / f"{cod}{s}.png"
    im.save(dest, format="PNG", optimize=True)
    return {
        "status": "ok",
        "codigo": cod,
        "slot": s,
        "filename": dest.name,
        "url": f"/static/camisetas/{dest.name}?v={int(dest.stat().st_mtime)}",
        "mensaje": f"Camiseta guardada correctamente como {dest.name}.",
    }


def eliminar_camiseta_club(codigo: str, slot: int | str) -> Dict[str, Any]:
    """Elimina `static/camisetas/<codigo><slot>.png` si existe."""
    cod, s = _validar_codigo_y_slot(codigo, slot)
    dest = CLUB_KITS_DIR / f"{cod}{s}.png"
    if dest.exists():
        dest.unlink()
    return {"status": "ok", "codigo": cod, "slot": s, "mensaje": f"Camiseta {dest.name} eliminada."}


def _sugerir_asignacion_desde_nombre(filename: str, valid_codes: set[str]) -> Tuple[str, int]:
    """Intenta deducir (codigo_club, slot) a partir del nombre del fichero dentro de un ZIP."""
    stem = Path(filename).stem.lower().strip()
    slot = 1
    if any(w in stem for w in ("visitante", "away", "vis", "segunda", "_2", "-2")):
        slot = 2
    elif any(w in stem for w in ("tercera", "third", "_3", "-3")):
        slot = 3

    # Patrón exacto <cod><1|2|3> (ej: aur1, sol2)
    m = re.match(r"^([a-z0-9]{2,6})([123])$", stem)
    if m and m.group(1) in valid_codes:
        return m.group(1), int(m.group(2))

    # Patrón con separador <cod>_local, <cod>-away, etc.
    tokens = re.split(r"[^a-z0-9]+", stem)
    for tok in tokens:
        if tok in valid_codes:
            return tok, slot
        m2 = re.match(r"^([a-z0-9]{2,6})([123])$", tok)
        if m2 and m2.group(1) in valid_codes:
            return m2.group(1), int(m2.group(2))

    return "", slot


def inspeccionar_zip_camisetas(zip_bytes: bytes) -> List[Dict[str, Any]]:
    """
    Lee un archivo ZIP de imágenes y devuelve previsualizaciones (miniaturas base64)
    y sugerencias automáticas de club/equipación para que el admin las asigne antes de guardar.
    """
    valid_codes = {k.lower() for k in equipos_liga.keys() if k.lower() != "lib"}
    items: List[Dict[str, Any]] = []
    remaining = MAX_ZIP_TOTAL_BYTES

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename.replace("\\", "/")
            parts = [p for p in raw_name.split("/") if p and p != "."]
            if ".." in parts or "__MACOSX" in parts:
                continue
            fname = parts[-1]
            if fname.startswith(".") or not fname.lower().endswith(VALID_IMG_EXTS):
                continue
            if info.file_size > MAX_ZIP_FILE_BYTES or info.file_size > remaining:
                raise ValueError(f"La imagen '{fname}' supera el límite de tamaño permitido.")
            data = zf.read(info.filename)
            if len(data) > MAX_ZIP_FILE_BYTES or len(data) > remaining:
                raise ValueError(f"La imagen '{fname}' supera el límite de descompresión permitido.")
            remaining -= len(data)

            try:
                thumb = _normalize_kit_image(data, size=96)
                buf = io.BytesIO()
                thumb.save(buf, format="PNG", optimize=True)
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            except ValueError:
                continue

            sug_cod, sug_slot = _sugerir_asignacion_desde_nombre(fname, valid_codes)
            items.append({
                "entry_name": raw_name,
                "filename": fname,
                "suggested_codigo": sug_cod,
                "suggested_slot": sug_slot,
                "preview_data_url": f"data:image/png;base64,{b64}",
            })

    if not items:
        raise ValueError("El archivo ZIP no contiene imágenes válidas (PNG, JPG o WEBP).")
    return items


def aplicar_importacion_zip_camisetas(
    zip_bytes: bytes,
    asignaciones: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Aplica las asignaciones elegidas por el administrador para las imágenes del ZIP
    y guarda cada una como `static/camisetas/<codigo><slot>.png`.
    """
    if not asignaciones:
        raise ValueError("No se ha asignado ninguna imagen a un club.")

    by_entry: Dict[str, Tuple[str, int]] = {}
    for row in asignaciones:
        entry = str(row.get("entry_name") or row.get("filename") or "").strip()
        cod_raw = str(row.get("codigo") or "").strip()
        if not entry or not cod_raw:
            continue
        cod, slot = _validar_codigo_y_slot(cod_raw, row.get("slot", 1))
        by_entry[entry] = (cod, slot)

    if not by_entry:
        raise ValueError("Selecciona al menos un club destino antes de importar.")

    CLUB_KITS_DIR.mkdir(parents=True, exist_ok=True)
    saved: List[Dict[str, Any]] = []
    remaining = MAX_ZIP_TOTAL_BYTES

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename.replace("\\", "/")
            fname = Path(raw_name).name
            target = by_entry.get(raw_name) or by_entry.get(fname)
            if not target:
                continue
            if info.file_size > MAX_ZIP_FILE_BYTES or info.file_size > remaining:
                raise ValueError(f"La imagen '{fname}' supera el límite de tamaño permitido.")
            data = zf.read(info.filename)
            if len(data) > MAX_ZIP_FILE_BYTES or len(data) > remaining:
                raise ValueError(f"La imagen '{fname}' supera el límite de descompresión permitido.")
            remaining -= len(data)

            cod, slot = target
            im = _normalize_kit_image(data, size=256)
            dest = CLUB_KITS_DIR / f"{cod}{slot}.png"
            im.save(dest, format="PNG", optimize=True)
            saved.append({"codigo": cod, "slot": slot, "filename": dest.name})

    if not saved:
        raise ValueError("No se pudo guardar ninguna camiseta del ZIP con las asignaciones indicadas.")

    return {
        "status": "ok",
        "guardadas": saved,
        "total": len(saved),
        "mensaje": f"Se importaron y asignaron {len(saved)} camisetas correctamente.",
    }

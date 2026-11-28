"""
Visual ESMS — SERVICIO DE GESTIÓN DE EQUIPOS Y ESCUDOS
Administra el listado de equipos oficiales y personalizados, subida inteligente
de plantillas .txt ESMS a competiciones/Liga/ (PreMercado por defecto si la
temporada no está iniciada), buscador de escudos reales online (TheSportsDB +
Wikimedia Commons) y selección de los 32 escudos ficticios elegantes.
"""

from __future__ import annotations

import io
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image

from core.constants import EQUIPOS, equipos_liga
from core.season_service import ROOT_DIR, get_active_season_id, load_seasons_data, save_seasons_data, season_path
from core.shield_generator import (
    FICTIONAL_SHIELD_SPECS,
    ensure_fictional_shields_catalog,
    render_fictional_shield,
)

CUSTOM_TEAMS_FILE = ROOT_DIR / "data" / "equipos_custom.json"
ESCUDOS_DIR = ROOT_DIR / "static" / "escudos"

# Instantánea de códigos protegidos (vacía por defecto en Visual ESMS para gestión 100% libre)
BUILTIN_TEAM_CODES: frozenset[str] = frozenset()

HEADERS_SHIELD_API = {
    "User-Agent": "VisualESMS-ShieldFinder/1.0 (https://github.com/ddomene/visual-esms)",
    "Accept": "application/json,image/*,*/*;q=0.8",
}


def _load_custom_teams_raw() -> Dict[str, Dict[str, Any]]:
    if not CUSTOM_TEAMS_FILE.exists():
        return {}
    try:
        data = json.loads(CUSTOM_TEAMS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("equipos"), dict):
            return data["equipos"]
    except Exception:
        pass
    return {}


def _save_custom_teams_raw(teams_map: Dict[str, Dict[str, Any]]) -> None:
    CUSTOM_TEAMS_FILE.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_TEAMS_FILE.write_text(
        json.dumps(
            {
                "actualizado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "equipos": teams_map,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def sync_custom_teams_into_constants() -> Dict[str, Dict[str, Any]]:
    """
    Sincroniza in-place los equipos personalizados en `equipos_liga` y `EQUIPOS`
    para que los 37 módulos de Visual ESMS los reconozcan automáticamente.
    """
    custom = _load_custom_teams_raw()

    # Retirar códigos personalizados que ya no existan en disco
    for cod in list(equipos_liga.keys()):
        if cod not in BUILTIN_TEAM_CODES and cod not in custom:
            equipos_liga.pop(cod, None)
            EQUIPOS.pop(cod, None)

    for cod, info in custom.items():
        c = cod.strip().lower()
        if not c or c == "lib":
            continue
        equipos_liga[c] = {
            "nombre": info.get("nombre", c.upper()),
            "color": info.get("color", "#0f172a"),
            "division": int(info.get("division", 0)),
        }
        EQUIPOS[c] = info.get("nombre", c.upper())

    return custom


# Sincronizar automáticamente al importar el servicio
sync_custom_teams_into_constants()


def _contar_jugadores_esms(texto: str) -> int:
    """Cuenta líneas válidas de jugador en un archivo de plantilla ESMS (.txt)."""
    count = 0
    for line in (texto or "").splitlines():
        s = line.strip()
        if not s or s.startswith("-") or s.lower().startswith("name "):
            continue
        parts = s.split()
        if len(parts) >= 12 and parts[1].isdigit() and parts[3].isdigit() and parts[4].isdigit():
            count += 1
    return count


def previsualizar_txt_plantilla(raw_bytes: bytes) -> Dict[str, Any]:
    """Decodifica y valida una plantilla ESMS .txt devolviendo conteo y muestra."""
    try:
        texto = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = raw_bytes.decode("latin-1", errors="ignore")
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")

    jugadores = []
    for line in texto.splitlines():
        s = line.strip()
        if not s or s.startswith("-") or s.lower().startswith("name "):
            continue
        parts = s.split()
        if len(parts) >= 12 and parts[1].isdigit() and parts[3].isdigit() and parts[4].isdigit():
            jugadores.append({
                "nombre": parts[0].replace("_", " "),
                "edad": int(parts[1]),
                "nat": parts[2],
                "st": int(parts[3]),
                "tk": int(parts[4]),
                "ps": int(parts[5]),
                "sh": int(parts[6]),
            })

    if not jugadores:
        raise ValueError(
            "El archivo .txt no parece una plantilla ESMS válida (no se detectaron filas de futbolistas con formato Name Age Nat St Tk Ps Sh...)."
        )

    return {
        "texto": texto,
        "total_jugadores": len(jugadores),
        "muestra": jugadores[:6],
    }


def obtener_carpetas_liga_disponibles(season_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Inspecciona competiciones/Liga/ en la temporada activa:
    - Si existen jornadas (J1..JN) con plantillas, marca `temporada_iniciada = True`
      y permite elegir cualquier carpeta existente (por defecto la más reciente).
    - Si la temporada no está iniciada o competiciones/Liga está vacía, selecciona
      `PreMercado` por defecto.
    """
    liga_dir = season_path("competiciones/Liga", season_id)
    jornadas: List[Tuple[int, str, int]] = []
    especiales: List[Tuple[str, int]] = []

    if liga_dir.exists() and liga_dir.is_dir():
        for sub in liga_dir.iterdir():
            if not sub.is_dir():
                continue
            n_txts = sum(1 for f in sub.glob("*.txt") if f.is_file())
            if re.match(r"^J\d+$", sub.name, re.I):
                jornadas.append((int(sub.name[1:]), sub.name, n_txts))
            else:
                especiales.append((sub.name, n_txts))

    jornadas.sort(key=lambda x: x[0], reverse=True)
    especiales.sort(key=lambda x: x[0].lower())

    # Temporada iniciada si hay al menos 1 jornada J* con algún archivo .txt
    temporada_iniciada = any(cnt > 0 for _, _, cnt in jornadas)

    carpetas: List[Dict[str, Any]] = []
    seen = set()

    if not temporada_iniciada:
        pre_cnt = next((cnt for nom, cnt in especiales if nom.lower() == "premercado"), 0)
        carpetas.append({"nombre": "PreMercado", "archivos": pre_cnt, "tipo": "pretemporada"})
        seen.add("premercado")

    for _, nom, cnt in jornadas:
        carpetas.append({"nombre": nom, "archivos": cnt, "tipo": "jornada"})
        seen.add(nom.lower())

    for nom, cnt in especiales:
        if nom.lower() not in seen:
            carpetas.append({"nombre": nom, "archivos": cnt, "tipo": "especial"})
            seen.add(nom.lower())

    if "premercado" not in seen:
        carpetas.append({"nombre": "PreMercado", "archivos": 0, "tipo": "pretemporada"})

    if temporada_iniciada and jornadas:
        carpeta_default = jornadas[0][1]
    else:
        carpeta_default = "PreMercado"

    return {
        "temporada_iniciada": temporada_iniciada,
        "carpeta_por_defecto": carpeta_default,
        "carpetas": carpetas,
    }


def _buscar_ultimo_roster_equipo(cod: str, season_id: Optional[str] = None) -> Tuple[Optional[str], int, List[str]]:
    liga_dir = season_path("competiciones/Liga", season_id)
    if not liga_dir.exists():
        return (None, 0, [])

    presentes_j: List[Tuple[int, str, Path]] = []
    presentes_esp: List[Tuple[str, Path]] = []

    for sub in liga_dir.iterdir():
        if not sub.is_dir():
            continue
        f = sub / f"{cod}.txt"
        if f.exists() and f.is_file():
            if re.match(r"^J\d+$", sub.name, re.I):
                presentes_j.append((int(sub.name[1:]), sub.name, f))
            else:
                presentes_esp.append((sub.name, f))

    presentes_j.sort(key=lambda x: x[0], reverse=True)
    presentes_esp.sort(key=lambda x: x[0].lower())

    carpetas_lista = [x[1] for x in presentes_j] + [x[0] for x in presentes_esp]
    ultimo_path = None
    ultima_carpeta = None

    if presentes_j:
        ultima_carpeta = presentes_j[0][1]
        ultimo_path = presentes_j[0][2]
    elif presentes_esp:
        # Priorizar PostMercado > PreMercado > resto
        for pref in ("postmercado", "premercado"):
            hit = next((x for x in presentes_esp if x[0].lower() == pref), None)
            if hit:
                ultima_carpeta, ultimo_path = hit
                break
        if ultimo_path is None:
            ultima_carpeta, ultimo_path = presentes_esp[0]

    num_jug = 0
    if ultimo_path is not None:
        try:
            num_jug = _contar_jugadores_esms(ultimo_path.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            num_jug = 0

    return (ultima_carpeta, num_jug, carpetas_lista)


def listar_todos_los_equipos(season_id: Optional[str] = None) -> List[Dict[str, Any]]:
    custom = sync_custom_teams_into_constants()
    res: List[Dict[str, Any]] = []

    for cod, info in equipos_liga.items():
        if cod == "lib":
            continue
        escudo_file = ESCUDOS_DIR / f"{cod}.png"
        tiene_escudo = escudo_file.exists()
        ver = int(escudo_file.stat().st_mtime) if tiene_escudo else 0
        ultima_carp, num_jug, carpetas = _buscar_ultimo_roster_equipo(cod, season_id)

        meta_custom = custom.get(cod)
        res.append({
            "id": cod,
            "nombre": info.get("nombre", cod.upper()),
            "color": info.get("color", "#0f172a"),
            "division": int(info.get("division", 0)),
            "es_personalizado": cod in custom and cod not in BUILTIN_TEAM_CODES,
            "escudo": f"/static/escudos/{cod}.png?v={ver}" if tiene_escudo else "/static/escudos_ficticios/ficticio_01.png",
            "tiene_escudo": tiene_escudo,
            "escudo_origen": (meta_custom or {}).get("escudo_origen", "oficial"),
            "ultima_carpeta": ultima_carp,
            "num_jugadores": num_jug,
            "carpetas_presentes": carpetas,
            "creado_en": (meta_custom or {}).get("creado_en"),
        })

    # Ordenar: 1ª Div, 2ª Div, Extra/Personalizados, luego alfabético
    def _sort_key(e):
        div_order = {1: 1, 2: 2}.get(e["division"], 3)
        return (div_order, e["nombre"].lower())

    res.sort(key=_sort_key)
    return res


def _normalizar_y_guardar_png_escudo(img_bytes: bytes, dest_path: Path, size: int = 256) -> None:
    """Convierte cualquier imagen recibida en PNG RGBA transparente de alta nitidez (256x256)."""
    if len(img_bytes) > 6 * 1024 * 1024:
        raise ValueError("La imagen del escudo supera el límite máximo de 6 MB.")
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            rgba = im.convert("RGBA")
            rgba.thumbnail((size - 12, size - 12), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            ox = (size - rgba.width) // 2
            oy = (size - rgba.height) // 2
            canvas.paste(rgba, (ox, oy), rgba)
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            canvas.save(dest_path, format="PNG", optimize=True)
    except Exception as e:
        raise ValueError(f"No se pudo procesar la imagen como escudo PNG válido: {e}")


def guardar_escudo_equipo(
    codigo: str,
    modo: str,
    ficticio_id: Optional[str] = None,
    estampar_iniciales: bool = False,
    escudo_url: Optional[str] = None,
    archivo_bytes: Optional[bytes] = None,
) -> str:
    """Guarda el escudo definitivo en static/escudos/{codigo}.png y devuelve el origen registrado."""
    cod = codigo.strip().lower()
    dest = ESCUDOS_DIR / f"{cod}.png"
    modo_c = str(modo or "ficticio").strip().lower()

    if modo_c == "ficticio":
        ensure_fictional_shields_catalog()
        spec = next((s for s in FICTIONAL_SHIELD_SPECS if s["id"] == ficticio_id), FICTIONAL_SHIELD_SPECS[0])
        im = render_fictional_shield(spec, monogram=(cod.upper() if estampar_iniciales else None), size=256)
        dest.parent.mkdir(parents=True, exist_ok=True)
        im.save(dest, format="PNG", optimize=True)
        return f"ficticio:{spec['id']}"

    if modo_c == "real_url":
        from core.security_utils import safe_read_http_response, validate_public_http_url

        url = validate_public_http_url(str(escudo_url or "").strip())
        req = urllib.request.Request(url, headers=HEADERS_SHIELD_API)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = safe_read_http_response(resp, max_bytes=8 * 1024 * 1024)
        except ValueError:
            raise
        except Exception as e:
            raise ValueError(f"No se pudo descargar el escudo real seleccionado: {e}")
        _normalizar_y_guardar_png_escudo(raw, dest, size=256)
        return "real_online"

    if modo_c == "archivo":
        if not archivo_bytes:
            raise ValueError("Debes adjuntar un archivo de imagen para el escudo.")
        _normalizar_y_guardar_png_escudo(archivo_bytes, dest, size=256)
        return "archivo_subido"

    raise ValueError(f"Modo de escudo no reconocido: {modo_c}")


def buscar_escudos_reales_online(query: str) -> List[Dict[str, Any]]:
    """
    Busca escudos oficiales de equipos reales en fuentes abiertas:
      1. TheSportsDB (strBadge PNG transparente)
      2. Wikimedia Commons (archivos logo/crest/escudo de fútbol)
    """
    q = str(query or "").strip()
    if len(q) < 2:
        raise ValueError("Escribe al menos 2 caracteres del nombre del equipo para buscar su escudo.")

    resultados: List[Dict[str, Any]] = []
    seen_urls = set()

    # 1. TheSportsDB
    try:
        tsdb_url = f"https://www.thesportsdb.com/api/v1/json/3/searchteams.php?t={urllib.parse.quote(q)}"
        req = urllib.request.Request(tsdb_url, headers=HEADERS_SHIELD_API)
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        for team in (data.get("teams") or [])[:6]:
            badge = team.get("strBadge") or team.get("strTeamBadge")
            if badge and badge not in seen_urls:
                seen_urls.add(badge)
                resultados.append({
                    "url": badge,
                    "titulo": team.get("strTeam") or q,
                    "subtitulo": " • ".join(x for x in [team.get("strLeague"), team.get("strCountry")] if x),
                    "fuente": "TheSportsDB",
                })
    except Exception:
        pass

    # 2. Wikimedia Commons (fallback / ampliación)
    try:
        wm_params = urllib.parse.urlencode({
            "action": "query",
            "generator": "search",
            "gsrsearch": f"{q} football logo OR crest OR escudo",
            "gsrnamespace": "6",
            "gsrlimit": "8",
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "iiurlwidth": "256",
            "format": "json",
        })
        wm_url = f"https://commons.wikimedia.org/w/api.php?{wm_params}"
        req = urllib.request.Request(wm_url, headers=HEADERS_SHIELD_API)
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
        pages = ((data.get("query") or {}).get("pages") or {}).values()
        for page in pages:
            ii = (page.get("imageinfo") or [{}])[0]
            mime = str(ii.get("mime") or "").lower()
            thumb = ii.get("thumburl") or ii.get("url")
            title = str(page.get("title") or "").replace("File:", "")
            if not thumb or thumb in seen_urls:
                continue
            if any(ext in mime for ext in ("png", "svg", "webp", "jpeg")) and not thumb.lower().endswith(".svg"):
                seen_urls.add(thumb)
                resultados.append({
                    "url": thumb,
                    "titulo": title[:48],
                    "subtitulo": "Wikimedia Commons",
                    "fuente": "Wikimedia",
                })
            if len(resultados) >= 8:
                break
    except Exception:
        pass

    return resultados[:8]


def _invalidar_caches_plantillas() -> None:
    try:
        from core.player_service import invalidar_cache_jugadores
        invalidar_cache_jugadores()
    except Exception:
        pass


def crear_equipo(
    nombre_largo: str,
    codigo_corto: str,
    color: str = "#0f172a",
    division: int = 0,
    txt_bytes: Optional[bytes] = None,
    carpeta_destino: Optional[str] = None,
    escudo_modo: str = "ficticio",
    ficticio_id: Optional[str] = None,
    estampar_iniciales: bool = False,
    escudo_url: Optional[str] = None,
    escudo_archivo_bytes: Optional[bytes] = None,
    season_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Crea un equipo personalizado, guarda su plantilla .txt en competiciones/Liga/ y su escudo PNG."""
    sync_custom_teams_into_constants()

    nombre = str(nombre_largo or "").strip()
    if len(nombre) < 2:
        raise ValueError("El nombre largo del equipo debe tener al menos 2 caracteres.")

    cod = str(codigo_corto or "").strip().lower()
    if not re.match(r"^[a-z0-9]{3}$", cod):
        raise ValueError("El nombre corto debe tener exactamente 3 letras o dígitos (ej: imp, mun, fcb).")
    if cod == "lib" or cod in equipos_liga:
        raise ValueError(f"El código '{cod}' ya está en uso por otro club. Elige otro código de 3 letras.")

    try:
        div_int = int(division)
    except (TypeError, ValueError):
        div_int = 0
    if div_int not in (0, 1, 2):
        div_int = 0

    col_clean = str(color or "#0f172a").strip()
    if not re.match(r"^#[0-9a-fA-F]{6}$", col_clean):
        col_clean = "#0f172a"

    if not txt_bytes:
        raise ValueError("Debes subir el fichero .txt de la plantilla del equipo.")
    parsed_txt = previsualizar_txt_plantilla(txt_bytes)

    # Resolver carpeta destino dentro de competiciones/Liga/
    info_carpetas = obtener_carpetas_liga_disponibles(season_id)
    carpeta_final = str(carpeta_destino or "").strip()
    if not info_carpetas["temporada_iniciada"] and not carpeta_final:
        carpeta_final = "PreMercado"
    elif not carpeta_final:
        carpeta_final = info_carpetas["carpeta_por_defecto"]

    carpeta_final = re.sub(r"[^A-Za-z0-9_-]", "", carpeta_final) or "PreMercado"

    # Guardar escudo primero (para no dejar .txt huérfano si falla descarga de escudo)
    escudo_origen = guardar_escudo_equipo(
        codigo=cod,
        modo=escudo_modo,
        ficticio_id=ficticio_id,
        estampar_iniciales=estampar_iniciales,
        escudo_url=escudo_url,
        archivo_bytes=escudo_archivo_bytes,
    )

    # Escribir archivo {cod}.txt en competiciones/Liga/{carpeta_final}/
    dest_dir = season_path(f"competiciones/Liga/{carpeta_final}", season_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    (dest_dir / f"{cod}.txt").write_text(parsed_txt["texto"], encoding="utf-8", newline="\n")

    # Persistir equipo personalizado
    custom = _load_custom_teams_raw()
    custom[cod] = {
        "nombre": nombre,
        "color": col_clean,
        "division": div_int,
        "escudo_origen": escudo_origen,
        "carpeta_inicial": carpeta_final,
        "creado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    _save_custom_teams_raw(custom)
    sync_custom_teams_into_constants()

    # Si se asignó a 1ª o 2ª División, registrar también en divisiones de la temporada activa
    if div_int in (1, 2):
        try:
            sdata = load_seasons_data()
            sid = (season_id or get_active_season_id()).upper()
            for t in sdata.get("temporadas", []):
                if t.get("id", "").upper() == sid:
                    t.setdefault("divisiones", {})[cod] = div_int
                    break
            save_seasons_data(sdata)
        except Exception:
            pass

    _invalidar_caches_plantillas()

    return {
        "id": cod,
        "nombre": nombre,
        "color": col_clean,
        "division": div_int,
        "carpeta": carpeta_final,
        "total_jugadores": parsed_txt["total_jugadores"],
        "escudo": f"/static/escudos/{cod}.png",
        "escudo_origen": escudo_origen,
    }


def actualizar_equipo_existente(
    codigo: str,
    nombre_largo: Optional[str] = None,
    color: Optional[str] = None,
    division: Optional[int] = None,
    txt_bytes: Optional[bytes] = None,
    carpeta_destino: Optional[str] = None,
    escudo_modo: Optional[str] = None,
    ficticio_id: Optional[str] = None,
    estampar_iniciales: bool = False,
    escudo_url: Optional[str] = None,
    escudo_archivo_bytes: Optional[bytes] = None,
    season_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Permite subir plantilla .txt actualizada o cambiar el escudo a cualquier equipo existente."""
    sync_custom_teams_into_constants()
    cod = str(codigo or "").strip().lower()
    if cod not in equipos_liga or cod == "lib":
        raise ValueError(f"Equipo '{cod}' no encontrado.")

    cambios: List[str] = []

    if escudo_modo and escudo_modo != "mantener":
        origen = guardar_escudo_equipo(
            codigo=cod,
            modo=escudo_modo,
            ficticio_id=ficticio_id,
            estampar_iniciales=estampar_iniciales,
            escudo_url=escudo_url,
            archivo_bytes=escudo_archivo_bytes,
        )
        cambios.append("escudo actualizado")
        custom = _load_custom_teams_raw()
        if cod in custom:
            custom[cod]["escudo_origen"] = origen
            _save_custom_teams_raw(custom)

    if txt_bytes:
        parsed = previsualizar_txt_plantilla(txt_bytes)
        info_c = obtener_carpetas_liga_disponibles(season_id)
        carp = re.sub(r"[^A-Za-z0-9_-]", "", str(carpeta_destino or info_c["carpeta_por_defecto"]).strip()) or "PreMercado"
        dest_dir = season_path(f"competiciones/Liga/{carp}", season_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        (dest_dir / f"{cod}.txt").write_text(parsed["texto"], encoding="utf-8", newline="\n")
        cambios.append(f"plantilla subida a {carp} ({parsed['total_jugadores']} jugadores)")
        _invalidar_caches_plantillas()

    # Solo equipos personalizados pueden cambiar nombre/color/división aquí
    custom = _load_custom_teams_raw()
    if cod in custom and cod not in BUILTIN_TEAM_CODES:
        if nombre_largo and len(nombre_largo.strip()) >= 2:
            custom[cod]["nombre"] = nombre_largo.strip()
            cambios.append("nombre actualizado")
        if color and re.match(r"^#[0-9a-fA-F]{6}$", color.strip()):
            custom[cod]["color"] = color.strip()
            cambios.append("color actualizado")
        if division is not None:
            try:
                div_i = int(division)
                if div_i in (0, 1, 2):
                    custom[cod]["division"] = div_i
                    cambios.append("división actualizada")
                    try:
                        sdata = load_seasons_data()
                        sid = (season_id or get_active_season_id()).upper()
                        for t in sdata.get("temporadas", []):
                            if t.get("id", "").upper() == sid:
                                divs = t.setdefault("divisiones", {})
                                if div_i in (1, 2):
                                    divs[cod] = div_i
                                else:
                                    divs.pop(cod, None)
                                break
                        save_seasons_data(sdata)
                    except Exception:
                        pass
            except (TypeError, ValueError):
                pass
        _save_custom_teams_raw(custom)
        sync_custom_teams_into_constants()

    if not cambios:
        raise ValueError("No se seleccionó ningún cambio para guardar (escudo, plantilla .txt o datos).")

    return {
        "status": "ok",
        "mensaje": f"Equipo '{equipos_liga[cod]['nombre']}' actualizado: {', '.join(cambios)}.",
        "id": cod,
    }


def eliminar_equipo_personalizado(codigo: str, season_id: Optional[str] = None) -> Dict[str, Any]:
    sync_custom_teams_into_constants()
    cod = str(codigo or "").strip().lower()
    if cod in BUILTIN_TEAM_CODES:
        raise ValueError("Los 32 clubes oficiales base de Visual ESMS están protegidos y no pueden eliminarse.")

    custom = _load_custom_teams_raw()
    if cod not in custom:
        raise ValueError(f"El equipo personalizado '{cod}' no existe.")

    nombre = custom[cod].get("nombre", cod.upper())
    del custom[cod]
    _save_custom_teams_raw(custom)
    sync_custom_teams_into_constants()

    # Limpiar división en temporada activa si estaba registrada
    try:
        sdata = load_seasons_data()
        for t in sdata.get("temporadas", []):
            divs = t.get("divisiones") or {}
            if cod in divs:
                divs.pop(cod, None)
        save_seasons_data(sdata)
    except Exception:
        pass

    # Eliminar escudo y ficheros .txt del club personalizado en competiciones/Liga/
    escudo_f = ESCUDOS_DIR / f"{cod}.png"
    if escudo_f.exists():
        try:
            escudo_f.unlink()
        except Exception:
            pass

    liga_dir = season_path("competiciones/Liga", season_id)
    if liga_dir.exists():
        for txt_f in liga_dir.rglob(f"{cod}.txt"):
            try:
                txt_f.unlink()
            except Exception:
                pass

    _invalidar_caches_plantillas()
    return {"status": "ok", "mensaje": f"Equipo '{nombre}' ({cod.upper()}) eliminado correctamente."}

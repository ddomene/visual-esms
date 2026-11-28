"""
Visual ESMS — SERVICIO CENTRAL DE GESTIÓN DE COMPETICIONES Y PLANTILLAS
Gestiona:
  1. Plantillas globales reutilizables (data/competition_templates.json):
     6 plantillas oficiales precargadas + plantillas personalizadas.
  2. Competiciones activas por temporada (season_path("competiciones_config.json")):
     6 competiciones oficiales protegidas + competiciones personalizadas (Liga o Copa).
  3. Generación automática/manual de calendarios Round-Robin (Berger),
     fases de grupos, cuadros eliminatorios prefijados (estilo Mundial) o por sorteo puro,
     escritura en formato ESMS estándar (J1/J1.txt, Octavos/Octavos.txt) y
     cálculo en vivo de clasificaciones, zonas, playoffs y cuadros para el Front-End.
"""

from __future__ import annotations

import copy
import io
import json
import math
import random
import re
import shutil
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.constants import equipos_liga, EQUIPOS
from core.season_service import ROOT_DIR, get_active_season_id, get_season_info, season_path

TEMPLATES_FILE = ROOT_DIR / "data" / "competition_templates.json"
CONFIG_FILENAME = "competiciones_config.json"

THEME_PALETTES: Dict[str, Dict[str, str]] = {
    "crimson": {
        "id": "crimson",
        "label": "Carmesí Visual ESMS",
        "color": "#e11d48",
        "dark": "#be123c",
        "bg": "#ffe4e6",
        "tone": "tone-crimson",
    },
    "cyan": {
        "id": "cyan",
        "label": "Azul Plata",
        "color": "#0284c7",
        "dark": "#0369a1",
        "bg": "#e0f2fe",
        "tone": "tone-cyan",
    },
    "amber": {
        "id": "amber",
        "label": "Oro Real",
        "color": "#d97706",
        "dark": "#b45309",
        "bg": "#fef3c7",
        "tone": "tone-amber",
    },
    "teal": {
        "id": "teal",
        "label": "Turquesa Continental",
        "color": "#0d9488",
        "dark": "#0f766e",
        "bg": "#ccfbf1",
        "tone": "tone-teal",
    },
    "orange": {
        "id": "orange",
        "label": "Naranja Regional",
        "color": "#ea580c",
        "dark": "#c2410c",
        "bg": "#ffedd5",
        "tone": "tone-orange",
    },
    "indigo": {
        "id": "indigo",
        "label": "Índigo Supercopa",
        "color": "#4f46e5",
        "dark": "#4338ca",
        "bg": "#e0e7ff",
        "tone": "tone-indigo",
    },
    "emerald": {
        "id": "emerald",
        "label": "Esmeralda Clásico",
        "color": "#059669",
        "dark": "#047857",
        "bg": "#d1fae5",
        "tone": "tone-emerald",
    },
    "violet": {
        "id": "violet",
        "label": "Violeta Élite",
        "color": "#7c3aed",
        "dark": "#6d28d9",
        "bg": "#ede9fe",
        "tone": "tone-violet",
    },
}

TROPHY_OPTIONS: List[Dict[str, str]] = [
    {"path": "/static/trofeos/primera.png", "label": "Trofeo Primera"},
    {"path": "/static/trofeos/liga.png", "label": "Trofeo Liga"},
    {"path": "/static/trofeos/rey.png", "label": "Trofeo Copa del Rey"},
    {"path": "/static/trofeos/federacion.png", "label": "Trofeo Federación"},
    {"path": "/static/trofeos/regional.png", "label": "Trofeo Regional"},
    {"path": "/static/trofeos/supercopa.png", "label": "Trofeo Supercopa"},
]

ROUND_NAMES_BY_COUNT = {
    32: "Dieciseisavos",
    16: "Octavos",
    8: "Cuartos",
    4: "Semifinales",
    2: "Final",
}


def _slugify(texto: str) -> str:
    norm = "".join(
        c for c in unicodedata.normalize("NFD", str(texto or "").lower())
        if unicodedata.category(c) != "Mn"
    )
    slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")
    return slug or "competicion"


def _folder_name_from_slug(slug: str) -> str:
    parts = [p.capitalize() for p in re.split(r"[-_]+", slug) if p]
    return "".join(parts) or "CompeticionCustom"


def _clean_positions(vals: Any, max_n: int) -> List[int]:
    if not vals:
        return []
    out = set()
    if isinstance(vals, str):
        for chunk in re.split(r"[,;\s]+", vals.strip()):
            if not chunk:
                continue
            if "-" in chunk:
                a, b = chunk.split("-", 1)
                if a.isdigit() and b.isdigit():
                    lo, hi = sorted((int(a), int(b)))
                    for x in range(lo, hi + 1):
                        if 1 <= x <= max_n:
                            out.add(x)
            elif chunk.isdigit():
                x = int(chunk)
                if 1 <= x <= max_n:
                    out.add(x)
    elif isinstance(vals, (list, tuple, set)):
        for v in vals:
            try:
                x = int(v)
                if 1 <= x <= max_n:
                    out.add(x)
            except (TypeError, ValueError):
                pass
    return sorted(out)


def _derive_ko_rounds(num_qualifiers: int) -> List[str]:
    n = max(2, int(num_qualifiers))
    if n <= 2:
        return ["Final"]
    # Potencia de 2 más cercana por debajo o igual
    pow2 = 2 ** int(math.floor(math.log2(n)))
    rondas: List[str] = []
    if n > pow2:
        rondas.append("Previa")
    cur = pow2
    while cur >= 2:
        rondas.append(ROUND_NAMES_BY_COUNT.get(cur, f"Ronda_{cur}"))
        cur //= 2
    return rondas


def _palette(theme_id: str) -> Dict[str, str]:
    return THEME_PALETTES.get(str(theme_id or "crimson").lower(), THEME_PALETTES["crimson"])


def _team_info(cod: str) -> Dict[str, Any]:
    c = str(cod or "").strip().lower()
    info = equipos_liga.get(c, {})
    return {
        "id": c,
        "nombre": info.get("nombre", EQUIPOS.get(c, c.upper())),
        "color": info.get("color", "#0f172a"),
        "division": info.get("division", 0),
        "escudo": f"/static/escudos/{c}.png",
    }


def _active_league_team_ids(division: Optional[int] = None) -> List[str]:
    res = []
    for c, info in sorted(equipos_liga.items(), key=lambda x: x[1].get("nombre", "")):
        if c == "lib":
            continue
        if division is None or int(info.get("division", 0)) == division:
            res.append(c)
    return res


def _default_builtin_definitions() -> List[Dict[str, Any]]:
    """Definiciones oficiales exactas de las 6 competiciones actuales de Visual ESMS."""
    return [
        {
            "slug": "primera",
            "template_id": "tpl_primera",
            "nombre": "Primera División",
            "categoria_label": "Máxima Categoría",
            "tag_corta": "Liga",
            "tipo": "liga",
            "descripcion": "La élite del fútbol virtual. 16 clubes compiten durante 30 jornadas a doble vuelta por el título, con descenso directo (15º–16º) y Playout de permanencia (13º vs 14º).",
            "tema": "crimson",
            "trofeo": "/static/trofeos/primera.png",
            "url": "/primera",
            "url_stats": "/estadisticas/primera",
            "carpeta": "competiciones/Primera",
            "is_builtin": True,
            "locked": True,
            "formato": {
                "num_equipos": 16,
                "vueltas": "ida_vuelta",
                "total_jornadas": 30,
                "generar_calendario_ahora": True,
                "tiene_descensos": True,
                "descensos": {
                    "directos_posiciones": [15, 16],
                    "tiene_playout": True,
                    "playout_posiciones": [13, 14],
                    "playout_formato": "ida_vuelta",
                },
                "tiene_ascensos": False,
                "ascensos": {
                    "directos_posiciones": [],
                    "tiene_playoff": False,
                    "playoff_posiciones": [],
                    "playoff_libran_primera_fase": [],
                    "playoff_juegan_primera_fase": [],
                    "playoff_emparejamiento": "mejor_vs_peor",
                    "playoff_formato": "ida_vuelta",
                },
            },
        },
        {
            "slug": "segunda",
            "template_id": "tpl_segunda",
            "nombre": "Segunda División",
            "categoria_label": "Categoría de Plata",
            "tag_corta": "Liga",
            "tipo": "liga",
            "descripcion": "La batalla por alcanzar la máxima categoría. 16 clubes a 30 jornadas con 2 plazas de ascenso directo (1º y 2º) y Playoff de ascenso (3º–8º, librando 3º y 4º la 1ª fase).",
            "tema": "cyan",
            "trofeo": "/static/trofeos/liga.png",
            "url": "/segunda",
            "url_stats": "/estadisticas/segunda",
            "carpeta": "competiciones/Segunda",
            "is_builtin": True,
            "locked": True,
            "formato": {
                "num_equipos": 16,
                "vueltas": "ida_vuelta",
                "total_jornadas": 30,
                "generar_calendario_ahora": True,
                "tiene_descensos": False,
                "descensos": {
                    "directos_posiciones": [],
                    "tiene_playout": False,
                    "playout_posiciones": [],
                    "playout_formato": "partido_unico",
                },
                "tiene_ascensos": True,
                "ascensos": {
                    "directos_posiciones": [1, 2],
                    "tiene_playoff": True,
                    "playoff_posiciones": [3, 4, 5, 6, 7, 8],
                    "playoff_libran_primera_fase": [3, 4],
                    "playoff_juegan_primera_fase": [5, 6, 7, 8],
                    "playoff_emparejamiento": "mejor_vs_peor",
                    "playoff_formato": "ida_vuelta",
                },
            },
        },
        {
            "slug": "rey",
            "template_id": "tpl_rey",
            "nombre": "Copa del Rey",
            "categoria_label": "Torneo del KO",
            "tag_corta": "Copa KO",
            "tipo": "copa",
            "descripcion": "El torneo copero por excelencia. Cruces directos a partido único por sorteo puro desde Octavos de Final hasta la Gran Final.",
            "tema": "amber",
            "trofeo": "/static/trofeos/rey.png",
            "url": "/coparey",
            "url_stats": "/estadisticas/coparey",
            "carpeta": "competiciones/Rey",
            "is_builtin": True,
            "locked": True,
            "formato": {
                "subtipo_copa": "eliminatoria_pura",
                "num_equipos": 16,
                "fase_grupos": None,
                "eliminatorias": {
                    "rondas": ["Octavos", "Cuartos", "Semifinales", "Final"],
                    "formato_partido": "partido_unico",
                    "final_partido_unico": True,
                    "determinacion_cruces": "sorteo_puro",
                    "esquema_prefijado": "mundial",
                },
                "sorteo_inicial": "mas_adelante",
            },
        },
        {
            "slug": "federacion",
            "template_id": "tpl_federacion",
            "nombre": "Copa Federación",
            "categoria_label": "Formato Europeo",
            "tag_corta": "Mixto",
            "tipo": "copa",
            "descripcion": "Los 32 clubes de 1ª y 2ª División en una Fase Liga única de 8 jornadas, seguida de ronda previa (9º al 24º) y cuadro eliminatorio a Ida y Vuelta.",
            "tema": "teal",
            "trofeo": "/static/trofeos/federacion.png",
            "url": "/federacion",
            "url_stats": "/estadisticas/federacion",
            "carpeta": "competiciones/Federacion",
            "is_builtin": True,
            "locked": True,
            "formato": {
                "subtipo_copa": "grupos_eliminatoria",
                "num_equipos": 32,
                "fase_grupos": {
                    "equipos_por_grupo": 32,
                    "num_grupos": 1,
                    "modalidad_jornadas": "jornadas_fijas",
                    "jornadas_fijas": 8,
                    "clasificados_por_grupo": 24,
                    "mejores_terceros": 0,
                },
                "eliminatorias": {
                    "rondas": ["Previa", "Octavos", "Cuartos", "Semifinales", "Final"],
                    "formato_partido": "ida_vuelta",
                    "final_partido_unico": True,
                    "determinacion_cruces": "prefijado",
                    "esquema_prefijado": "clasificacion_general",
                },
                "sorteo_inicial": "mas_adelante",
            },
        },
        {
            "slug": "regional",
            "template_id": "tpl_regional",
            "nombre": "Copa Regional",
            "categoria_label": "Orgullo y Rivalidad",
            "tag_corta": "Copa KO",
            "tipo": "copa",
            "descripcion": "Duelos de máxima tensión competitiva en eliminatoria directa a partido único desde Octavos de Final hasta la Final.",
            "tema": "orange",
            "trofeo": "/static/trofeos/regional.png",
            "url": "/regional",
            "url_stats": "/estadisticas/regional",
            "carpeta": "competiciones/Regional",
            "is_builtin": True,
            "locked": True,
            "formato": {
                "subtipo_copa": "eliminatoria_pura",
                "num_equipos": 16,
                "fase_grupos": None,
                "eliminatorias": {
                    "rondas": ["Octavos", "Cuartos", "Semifinales", "Final"],
                    "formato_partido": "partido_unico",
                    "final_partido_unico": True,
                    "determinacion_cruces": "sorteo_puro",
                    "esquema_prefijado": "mundial",
                },
                "sorteo_inicial": "mas_adelante",
            },
        },
        {
            "slug": "supercopa",
            "template_id": "tpl_supercopa",
            "nombre": "Supercopa Visual ESMS",
            "categoria_label": "Duelo de Campeones",
            "tag_corta": "Finales",
            "tipo": "copa",
            "descripcion": "El torneo que abre el palmarés enfrentando a los campeones y mejores clasificados desde Cuartos de Final hasta la Gran Final.",
            "tema": "indigo",
            "trofeo": "/static/trofeos/supercopa.png",
            "url": "/supercopa",
            "url_stats": "/estadisticas/supercopa",
            "carpeta": "competiciones/Supercopa",
            "is_builtin": True,
            "locked": True,
            "formato": {
                "subtipo_copa": "eliminatoria_pura",
                "num_equipos": 8,
                "fase_grupos": None,
                "eliminatorias": {
                    "rondas": ["Cuartos", "Semifinales", "Final"],
                    "formato_partido": "partido_unico",
                    "final_partido_unico": True,
                    "determinacion_cruces": "prefijado",
                    "esquema_prefijado": "clasificacion_general",
                },
                "sorteo_inicial": "mas_adelante",
            },
        },
    ]


# =========================================================================
#  VALIDACIÓN Y NORMALIZACIÓN DE FORMATO (LIGA O COPA)
# =========================================================================

def normalizar_y_validar_formato(tipo: str, formato_raw: Dict[str, Any]) -> Dict[str, Any]:
    tipo_clean = str(tipo or "").strip().lower()
    if tipo_clean not in ("liga", "copa"):
        raise ValueError("El tipo de competición debe ser 'liga' o 'copa'.")

    f = formato_raw or {}

    if tipo_clean == "liga":
        try:
            num_eq = int(f.get("num_equipos", 16))
        except (TypeError, ValueError):
            raise ValueError("El número de equipos debe ser un número entero.")
        if num_eq < 2 or num_eq > 32:
            raise ValueError("Una Liga debe tener entre 2 y 32 equipos.")

        vueltas = str(f.get("vueltas", "ida_vuelta")).strip().lower()
        if vueltas not in ("ida", "ida_vuelta"):
            vueltas = "ida_vuelta"

        n_eff = num_eq if num_eq % 2 == 0 else num_eq + 1
        jornadas_ida = n_eff - 1
        total_jornadas = jornadas_ida * (2 if vueltas == "ida_vuelta" else 1)

        generar_cal = bool(f.get("generar_calendario_ahora", False))

        # Descensos
        tiene_desc = bool(f.get("tiene_descensos", False))
        desc_raw = f.get("descensos") or {}
        desc_directos = _clean_positions(desc_raw.get("directos_posiciones"), num_eq) if tiene_desc else []
        tiene_playout = bool(desc_raw.get("tiene_playout", False)) if tiene_desc else False
        playout_pos = _clean_positions(desc_raw.get("playout_posiciones"), num_eq) if tiene_playout else []
        playout_fmt = str(desc_raw.get("playout_formato", "ida_vuelta")).lower()
        if playout_fmt not in ("partido_unico", "ida_vuelta"):
            playout_fmt = "ida_vuelta"

        if tiene_desc and not desc_directos and not playout_pos:
            raise ValueError("Si activas descensos, indica al menos las posiciones de descenso directo o de playoff de permanencia.")
        if set(desc_directos) & set(playout_pos):
            raise ValueError("Las posiciones de descenso directo y playoff de permanencia no pueden solaparse.")
        if tiene_playout and len(playout_pos) < 2:
            raise ValueError("El playoff de permanencia requiere al menos 2 posiciones.")

        # Ascensos
        tiene_asc = bool(f.get("tiene_ascensos", False))
        asc_raw = f.get("ascensos") or {}
        asc_directos = _clean_positions(asc_raw.get("directos_posiciones"), num_eq) if tiene_asc else []
        tiene_playoff = bool(asc_raw.get("tiene_playoff", False)) if tiene_asc else False
        po_libran = _clean_positions(asc_raw.get("playoff_libran_primera_fase"), num_eq) if tiene_playoff else []
        po_juegan = _clean_positions(asc_raw.get("playoff_juegan_primera_fase"), num_eq) if tiene_playoff else []
        po_pos = sorted(set(po_libran) | set(po_juegan))
        if tiene_playoff and not po_pos:
            po_pos = _clean_positions(asc_raw.get("playoff_posiciones"), num_eq)
            po_juegan = list(po_pos)

        po_emp = str(asc_raw.get("playoff_emparejamiento", "mejor_vs_peor")).lower()
        if po_emp not in ("mejor_vs_peor", "sorteo"):
            po_emp = "mejor_vs_peor"
        po_fmt = str(asc_raw.get("playoff_formato", "ida_vuelta")).lower()
        if po_fmt not in ("partido_unico", "ida_vuelta"):
            po_fmt = "ida_vuelta"

        if tiene_asc and not asc_directos and not po_pos:
            raise ValueError("Si activas ascensos, indica las posiciones de ascenso directo o de playoff de ascenso.")
        if set(po_libran) & set(po_juegan):
            raise ValueError("Una misma posición no puede librar y jugar la 1ª fase del playoff a la vez.")
        if set(asc_directos) & set(po_pos):
            raise ValueError("Las posiciones de ascenso directo y playoff de ascenso no pueden solaparse.")
        if tiene_playoff and len(po_pos) < 2:
            raise ValueError("El playoff de ascenso requiere al menos 2 posiciones.")
        if tiene_playoff and po_juegan and len(po_juegan) % 2 != 0:
            raise ValueError("Las posiciones que juegan la 1ª fase del playoff de ascenso deben formar un número par.")

        zona_asc_total = set(asc_directos) | set(po_pos)
        zona_desc_total = set(desc_directos) | set(playout_pos)
        if zona_asc_total & zona_desc_total:
            raise ValueError("Las zonas de ascenso y descenso no pueden solaparse en la clasificación.")

        return {
            "num_equipos": num_eq,
            "vueltas": vueltas,
            "total_jornadas": total_jornadas,
            "generar_calendario_ahora": generar_cal,
            "tiene_descensos": tiene_desc,
            "descensos": {
                "directos_posiciones": desc_directos,
                "tiene_playout": tiene_playout,
                "playout_posiciones": playout_pos,
                "playout_formato": playout_fmt,
            },
            "tiene_ascensos": tiene_asc,
            "ascensos": {
                "directos_posiciones": asc_directos,
                "tiene_playoff": tiene_playoff,
                "playoff_posiciones": po_pos,
                "playoff_libran_primera_fase": po_libran,
                "playoff_juegan_primera_fase": po_juegan,
                "playoff_emparejamiento": po_emp,
                "playoff_formato": po_fmt,
            },
        }

    # --- TIPO COPA ---
    subtipo = str(f.get("subtipo_copa", "eliminatoria_pura")).strip().lower()
    if subtipo not in ("eliminatoria_pura", "grupos_eliminatoria"):
        raise ValueError("El subtipo de copa debe ser 'eliminatoria_pura' o 'grupos_eliminatoria'.")

    try:
        num_eq = int(f.get("num_equipos", 16))
    except (TypeError, ValueError):
        raise ValueError("El número total de equipos de la copa debe ser un entero.")
    if num_eq < 2 or num_eq > 32:
        raise ValueError("Una Copa debe tener entre 2 y 32 equipos.")

    elim_raw = f.get("eliminatorias") or {}
    fmt_partido = str(elim_raw.get("formato_partido", "partido_unico")).lower()
    if fmt_partido not in ("partido_unico", "ida_vuelta"):
        fmt_partido = "partido_unico"
    final_unico = bool(elim_raw.get("final_partido_unico", True))
    det_cruces = str(elim_raw.get("determinacion_cruces", "sorteo_puro")).lower()
    if det_cruces not in ("prefijado", "sorteo_puro"):
        det_cruces = "sorteo_puro"
    esq_pref = str(elim_raw.get("esquema_prefijado", "mundial")).lower()
    if esq_pref not in ("mundial", "clasificacion_general"):
        esq_pref = "mundial"

    sorteo_inicial = str(f.get("sorteo_inicial", "mas_adelante")).lower()
    if sorteo_inicial not in ("ahora_auto", "ahora_manual", "mas_adelante"):
        sorteo_inicial = "mas_adelante"

    fase_grupos = None
    ko_equipos = num_eq

    if subtipo == "grupos_eliminatoria":
        fg_raw = f.get("fase_grupos") or {}
        try:
            eq_por_grupo = int(fg_raw.get("equipos_por_grupo", 4))
        except (TypeError, ValueError):
            raise ValueError("Los equipos por grupo deben ser un número entero.")
        if eq_por_grupo < 2 or eq_por_grupo > num_eq:
            raise ValueError("Los equipos por grupo deben estar entre 2 y el total de equipos de la copa.")
        if num_eq % eq_por_grupo != 0:
            raise ValueError(
                f"El total de equipos ({num_eq}) debe ser divisible por los equipos por grupo ({eq_por_grupo})."
            )
        num_grupos = num_eq // eq_por_grupo

        modalidad = str(fg_raw.get("modalidad_jornadas", "ida")).lower()
        if modalidad not in ("ida", "ida_vuelta", "jornadas_fijas"):
            modalidad = "ida"

        n_eff_g = eq_por_grupo if eq_por_grupo % 2 == 0 else eq_por_grupo + 1
        max_ida_g = n_eff_g - 1
        if modalidad == "ida":
            jornadas_grupo = max_ida_g
        elif modalidad == "ida_vuelta":
            jornadas_grupo = max_ida_g * 2
        else:
            try:
                jornadas_grupo = int(fg_raw.get("jornadas_fijas", min(4, max_ida_g)))
            except (TypeError, ValueError):
                jornadas_grupo = min(4, max_ida_g)
            if jornadas_grupo < 1 or jornadas_grupo > max_ida_g * 2:
                raise ValueError(
                    f"Las jornadas determinadas deben estar entre 1 y {max_ida_g * 2} para grupos de {eq_por_grupo} equipos."
                )

        try:
            clasif_por_grupo = int(fg_raw.get("clasificados_por_grupo", min(2, eq_por_grupo - 1)))
        except (TypeError, ValueError):
            clasif_por_grupo = min(2, eq_por_grupo - 1)
        if clasif_por_grupo < 1 or clasif_por_grupo >= eq_por_grupo:
            raise ValueError("Los clasificados por grupo deben ser al menos 1 y menores al tamaño del grupo.")

        try:
            mejores_terceros = max(0, int(fg_raw.get("mejores_terceros", 0)))
        except (TypeError, ValueError):
            mejores_terceros = 0

        ko_equipos = num_grupos * clasif_por_grupo + mejores_terceros
        if ko_equipos < 2 or ko_equipos > num_eq:
            raise ValueError("El total de clasificados a eliminatorias debe estar entre 2 y el total de equipos.")

        fase_grupos = {
            "equipos_por_grupo": eq_por_grupo,
            "num_grupos": num_grupos,
            "modalidad_jornadas": modalidad,
            "jornadas_fijas": jornadas_grupo,
            "clasificados_por_grupo": clasif_por_grupo,
            "mejores_terceros": mejores_terceros,
        }

    rondas = _derive_ko_rounds(ko_equipos)

    return {
        "subtipo_copa": subtipo,
        "num_equipos": num_eq,
        "fase_grupos": fase_grupos,
        "eliminatorias": {
            "rondas": rondas,
            "equipos_ko": ko_equipos,
            "formato_partido": fmt_partido,
            "final_partido_unico": final_unico,
            "determinacion_cruces": det_cruces,
            "esquema_prefijado": esq_pref,
        },
        "sorteo_inicial": sorteo_inicial,
    }


def resumir_formato(comp: Dict[str, Any]) -> Dict[str, Any]:
    """Genera etiquetas y 3 métricas limpias para mostrar en /inicio, /competiciones y /admin."""
    tipo = comp.get("tipo", "liga")
    f = comp.get("formato") or {}
    num_eq = int(f.get("num_equipos", len(comp.get("equipos") or []) or 16))

    if tipo == "liga":
        tot_j = int(f.get("total_jornadas", 30))
        vueltas_txt = "Ida y Vuelta" if f.get("vueltas") == "ida_vuelta" else "Solo Ida"
        extras = []
        if f.get("tiene_ascensos"):
            asc = f.get("ascensos") or {}
            if asc.get("tiene_playoff") and asc.get("playoff_posiciones"):
                po = asc["playoff_posiciones"]
                extras.append(f"PO {min(po)}º-{max(po)}º")
            else:
                extras.append("Ascenso")
        if f.get("tiene_descensos"):
            desc = f.get("descensos") or {}
            if desc.get("tiene_playout"):
                extras.append("Playout")
            else:
                extras.append("Descenso")
        fmt_corto = " + ".join(extras) if extras else vueltas_txt
        meta_strip = f"{num_eq} Equipos • {tot_j} Jornadas"
        return {
            "tag_corta": comp.get("tag_corta") or "Liga",
            "meta_strip": meta_strip,
            "metricas": [
                {"val": str(num_eq), "lbl": "Clubes"},
                {"val": str(tot_j), "lbl": "Jornadas"},
                {"val": fmt_corto, "lbl": "Formato"},
            ],
            "formato_humano": f"Liga {vueltas_txt} ({num_eq} equipos, {tot_j} jornadas)",
        }

    # Copa
    sub = f.get("subtipo_copa", "eliminatoria_pura")
    elim = f.get("eliminatorias") or {}
    rondas = elim.get("rondas") or _derive_ko_rounds(num_eq)
    ronda_ini = rondas[0] if rondas else "Octavos"
    fmt_ko = "Ida y Vuelta" if elim.get("formato_partido") == "ida_vuelta" else "Partido Único"

    if sub == "grupos_eliminatoria":
        fg = f.get("fase_grupos") or {}
        ng = int(fg.get("num_grupos", 1))
        jf = int(fg.get("jornadas_fijas", 3))
        fase_txt = f"{ng} Grupos ({jf}J)" if ng > 1 else f"Fase Liga ({jf}J)"
        return {
            "tag_corta": comp.get("tag_corta") or ("Mixto" if ng == 1 else "Grupos + KO"),
            "meta_strip": f"{fase_txt} + {ronda_ini} → Final",
            "metricas": [
                {"val": str(num_eq), "lbl": "Clubes"},
                {"val": fase_txt, "lbl": "Fase Inicial"},
                {"val": fmt_ko, "lbl": "Cuadro KO"},
            ],
            "formato_humano": f"Copa {fase_txt} + Eliminatorias ({fmt_ko})",
        }

    return {
        "tag_corta": comp.get("tag_corta") or "Copa KO",
        "meta_strip": f"{num_eq} Clubes • {ronda_ini} → Final",
        "metricas": [
            {"val": str(num_eq), "lbl": "Participantes"},
            {"val": fmt_ko, "lbl": "Eliminatoria"},
            {"val": f"{ronda_ini} → Final", "lbl": "Cuadro"},
        ],
        "formato_humano": f"Eliminatoria Pura ({num_eq} equipos, {fmt_ko})",
    }


# =========================================================================
#  PLANTILLAS GLOBALES (data/competition_templates.json)
# =========================================================================

def _ensure_builtin_templates(templates: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], bool]:
    by_id = {t.get("id"): t for t in templates}
    changed = False
    defaults = _default_builtin_definitions()
    ordered = []
    seen = set()

    for d in defaults:
        tid = d["template_id"]
        tpl = {
            "id": tid,
            "nombre": d["nombre"],
            "categoria_label": d["categoria_label"],
            "tag_corta": d["tag_corta"],
            "tipo": d["tipo"],
            "descripcion": d["descripcion"],
            "tema": d["tema"],
            "trofeo": d["trofeo"],
            "is_builtin": True,
            "formato": copy.deepcopy(d["formato"]),
        }
        if tid not in by_id:
            changed = True
            ordered.append(tpl)
        else:
            # Mantener oficiales siempre consistentes
            if by_id[tid] != tpl:
                changed = True
            ordered.append(tpl)
        seen.add(tid)

    for t in templates:
        if t.get("id") not in seen:
            ordered.append(t)
    return ordered, changed


def load_templates() -> List[Dict[str, Any]]:
    TEMPLATES_FILE.parent.mkdir(parents=True, exist_ok=True)
    raw_list: List[Dict[str, Any]] = []
    if TEMPLATES_FILE.exists():
        try:
            data = json.loads(TEMPLATES_FILE.read_text(encoding="utf-8"))
            raw_list = data.get("plantillas", []) if isinstance(data, dict) else []
        except Exception:
            raw_list = []

    merged, changed = _ensure_builtin_templates(raw_list)
    if changed or not TEMPLATES_FILE.exists():
        save_templates(merged)

    out = []
    for t in merged:
        item = copy.deepcopy(t)
        item["paleta"] = _palette(item.get("tema", "crimson"))
        item["resumen"] = resumir_formato(item)
        out.append(item)
    return out


def save_templates(templates: List[Dict[str, Any]]) -> None:
    TEMPLATES_FILE.parent.mkdir(parents=True, exist_ok=True)
    clean = []
    for t in templates:
        c = {k: v for k, v in t.items() if k not in ("paleta", "resumen")}
        clean.append(c)
    TEMPLATES_FILE.write_text(
        json.dumps({"plantillas": clean}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def create_template(payload: Dict[str, Any]) -> Dict[str, Any]:
    nombre = str(payload.get("nombre") or "").strip()
    if not nombre:
        raise ValueError("El nombre de la plantilla es obligatorio.")
    tipo = str(payload.get("tipo") or "").strip().lower()
    formato = normalizar_y_validar_formato(tipo, payload.get("formato") or {})

    templates = load_templates()
    base_id = "tpl_" + _slugify(nombre).replace("-", "_")
    tid = base_id
    existing_ids = {t["id"] for t in templates}
    idx = 2
    while tid in existing_ids:
        tid = f"{base_id}_{idx}"
        idx += 1

    tema = str(payload.get("tema") or ("crimson" if tipo == "liga" else "amber")).lower()
    if tema not in THEME_PALETTES:
        tema = "crimson" if tipo == "liga" else "amber"

    trofeo = str(payload.get("trofeo") or ("/static/trofeos/liga.png" if tipo == "liga" else "/static/trofeos/rey.png"))
    tag_corta = str(payload.get("tag_corta") or ("Liga" if tipo == "liga" else ("Grupos + KO" if formato.get("subtipo_copa") == "grupos_eliminatoria" else "Copa KO"))).strip()

    nueva = {
        "id": tid,
        "nombre": nombre,
        "categoria_label": str(payload.get("categoria_label") or ("Liga Personalizada" if tipo == "liga" else "Copa Personalizada")).strip(),
        "tag_corta": tag_corta,
        "tipo": tipo,
        "descripcion": str(payload.get("descripcion") or "").strip() or f"Plantilla personalizada de {tipo} ({formato['num_equipos']} equipos).",
        "tema": tema,
        "trofeo": trofeo,
        "is_builtin": False,
        "creada_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "formato": formato,
    }
    templates.append(nueva)
    save_templates(templates)

    res = copy.deepcopy(nueva)
    res["paleta"] = _palette(tema)
    res["resumen"] = resumir_formato(res)
    return res


def update_template(template_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    templates = load_templates()
    target = next((t for t in templates if t["id"] == template_id), None)
    if not target:
        raise ValueError("Plantilla no encontrada.")
    if target.get("is_builtin"):
        raise ValueError("Las plantillas oficiales base están protegidas. Duplícala para crear una variante editable.")

    nombre = str(payload.get("nombre") or target["nombre"]).strip()
    if not nombre:
        raise ValueError("El nombre de la plantilla es obligatorio.")
    tipo = str(payload.get("tipo") or target["tipo"]).strip().lower()
    formato = normalizar_y_validar_formato(tipo, payload.get("formato") or target["formato"])
    tema = str(payload.get("tema") or target.get("tema", "crimson")).lower()
    if tema not in THEME_PALETTES:
        tema = target.get("tema", "crimson")

    target["nombre"] = nombre
    target["tipo"] = tipo
    target["categoria_label"] = str(payload.get("categoria_label") or target.get("categoria_label", "")).strip()
    target["tag_corta"] = str(payload.get("tag_corta") or target.get("tag_corta", "Liga" if tipo == "liga" else "Copa KO")).strip()
    target["descripcion"] = str(payload.get("descripcion") or target.get("descripcion", "")).strip()
    target["tema"] = tema
    target["trofeo"] = str(payload.get("trofeo") or target.get("trofeo", "/static/trofeos/liga.png"))
    target["formato"] = formato
    target["actualizada_en"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    save_templates(templates)
    res = copy.deepcopy(target)
    res["paleta"] = _palette(tema)
    res["resumen"] = resumir_formato(res)
    return res


def delete_template(template_id: str) -> None:
    templates = load_templates()
    target = next((t for t in templates if t["id"] == template_id), None)
    if not target:
        raise ValueError("Plantilla no encontrada.")
    if target.get("is_builtin"):
        raise ValueError("No se pueden eliminar las 6 plantillas oficiales del sistema.")
    remaining = [t for t in templates if t["id"] != template_id]
    save_templates(remaining)


# =========================================================================
#  COMPETICIONES POR TEMPORADA (season_path("competiciones_config.json"))
# =========================================================================

def _season_config_file(season_id: Optional[str] = None) -> Path:
    return season_path(CONFIG_FILENAME, season_id)


def _detect_builtin_status(comp: Dict[str, Any], season_id: Optional[str] = None) -> Dict[str, Any]:
    """Lee métricas reales del disco para una competición oficial o personalizada."""
    carpeta = season_path(comp.get("carpeta", ""), season_id)
    tipo = comp.get("tipo", "liga")
    jugadas = 0
    programadas = 0
    ronda_actual = "En Curso"

    if carpeta.exists():
        if tipo == "liga":
            j_dirs = [
                d for d in carpeta.iterdir()
                if d.is_dir() and re.match(r"^J\d+$", d.name, re.I)
            ]
            j_dirs.sort(key=lambda d: int(d.name[1:]))
            programadas = len(j_dirs)
            for jd in j_dirs:
                jf = jd / f"{jd.name}.txt"
                if jf.exists():
                    txt = jf.read_text(encoding="utf-8", errors="ignore")
                    if re.search(r"\d+\s*-\s*\d+", txt):
                        jugadas += 1
            if jugadas > 0:
                ronda_actual = f"Jornada {jugadas}"
            elif programadas > 0:
                ronda_actual = "Calendario Listo"
            else:
                ronda_actual = "Sin Calendario"
        else:
            rondas_cfg = (comp.get("formato") or {}).get("eliminatorias", {}).get("rondas") or []
            j_dirs = [d for d in carpeta.iterdir() if d.is_dir() and re.match(r"^J\d+$", d.name, re.I)]
            ultima_jugada = None
            ultima_prog = None
            for jd in sorted(j_dirs, key=lambda d: int(d.name[1:])):
                jf = jd / f"{jd.name}.txt"
                if jf.exists():
                    programadas += 1
                    txt = jf.read_text(encoding="utf-8", errors="ignore")
                    if re.search(r"\d+\s*-\s*\d+", txt):
                        jugadas += 1
                        ultima_jugada = f"Grupos {jd.name}"
                    else:
                        ultima_prog = f"Grupos {jd.name}"
            for r in rondas_cfg:
                rd = carpeta / r
                rf = rd / f"{r}.txt"
                if not rf.exists():
                    rf = rd / f"{r.lower()}.txt"
                if rf.exists():
                    programadas += 1
                    txt = rf.read_text(encoding="utf-8", errors="ignore")
                    if re.search(r"\d+\s*-\s*\d+", txt):
                        jugadas += 1
                        ultima_jugada = r
                    else:
                        ultima_prog = r
            if ultima_jugada == "Final":
                ronda_actual = "Finalizada"
            elif ultima_prog:
                ronda_actual = ultima_prog
            elif ultima_jugada:
                ronda_actual = ultima_jugada
            else:
                ronda_actual = "Pendiente de Sorteo" if not comp.get("is_builtin") else "En Curso"

    return {
        "rondas_jugadas": jugadas,
        "rondas_programadas": programadas,
        "estado_badge": ronda_actual,
    }


def _enrich_competition(comp: Dict[str, Any], season_id: Optional[str] = None) -> Dict[str, Any]:
    item = copy.deepcopy(comp)
    item["paleta"] = _palette(item.get("tema", "crimson"))
    item["resumen"] = resumir_formato(item)

    if item.get("is_builtin"):
        slug = item["slug"]
        if slug == "primera":
            item["equipos"] = _active_league_team_ids(1)
        elif slug == "segunda":
            item["equipos"] = _active_league_team_ids(2)
        elif slug == "federacion":
            item["equipos"] = _active_league_team_ids(None)
        else:
            item.setdefault("equipos", [])

    item["equipos_detalle"] = [_team_info(c) for c in item.get("equipos", [])]
    item["estado_live"] = _detect_builtin_status(item, season_id)

    # Detectar si tiene sorteo o calendario pendiente (para acciones operativas en custom)
    if not item.get("is_builtin"):
        if item["tipo"] == "liga":
            item["calendario_generado"] = bool(item.get("calendario_jornadas"))
            item["sorteo_pendiente"] = False
        else:
            sub = (item.get("formato") or {}).get("subtipo_copa")
            if sub == "grupos_eliminatoria":
                item["sorteo_pendiente"] = not bool(item.get("grupos"))
            else:
                rondas_ko = item.get("rondas_ko") or {}
                rondas_cfg = (item.get("formato") or {}).get("eliminatorias", {}).get("rondas") or []
                primera_ronda = rondas_cfg[0] if rondas_cfg else "Final"
                item["sorteo_pendiente"] = not bool(rondas_ko.get(primera_ronda))
            item["calendario_generado"] = not item["sorteo_pendiente"]
    else:
        item["calendario_generado"] = True
        item["sorteo_pendiente"] = False

    return item


def _builtin_has_disk_data(comp: Dict[str, Any], season_id: Optional[str] = None) -> bool:
    """Comprueba si una competición clásica tiene datos reales (jornadas, rondas o clasificación) en disco."""
    carpeta = season_path(comp.get("carpeta", ""), season_id)
    if not carpeta.exists() or not carpeta.is_dir():
        return False
    for item in carpeta.iterdir():
        if item.name == ".gitkeep":
            continue
        if item.is_file() and item.suffix.lower() == ".txt":
            return True
        if item.is_dir():
            for child in item.iterdir():
                if child.name != ".gitkeep" and child.is_file() and child.suffix.lower() == ".txt":
                    return True
    return False


def _load_raw_season_competitions(season_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Carga únicamente las competiciones activas en la temporada:
    - En estado en blanco (sin datos ni competiciones creadas): devuelve [].
    - Si existen competiciones definidas en competiciones_config.json (personalizadas o demo),
      se muestran exactamente esas.
    - Si existen carpetas clásicas con datos reales (.txt) en disco sin registro en config,
      se detectan automáticamente para compatibilidad con importaciones ESMS.
    """
    cfg_path = _season_config_file(season_id)
    custom_only: List[Dict[str, Any]] = []
    explicit_builtins: Optional[List[str]] = None
    builtin_overrides: Dict[str, Dict[str, Any]] = {}

    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                custom_only = [
                    c for c in data.get("competiciones_personalizadas", [])
                    if isinstance(c, dict) and not c.get("is_builtin")
                ]
                if "competiciones_oficiales_activas" in data and isinstance(data["competiciones_oficiales_activas"], list):
                    explicit_builtins = [str(s).strip().lower() for s in data["competiciones_oficiales_activas"]]
                if isinstance(data.get("competiciones_oficiales_meta"), dict):
                    builtin_overrides = data["competiciones_oficiales_meta"]
        except Exception:
            custom_only = []

    custom_slugs = {str(c.get("slug", "")).lower() for c in custom_only}
    active_builtins: List[Dict[str, Any]] = []
    for d in _default_builtin_definitions():
        slug = d["slug"].lower()
        if slug in custom_slugs:
            continue
        if explicit_builtins is not None:
            if slug not in explicit_builtins:
                continue
        else:
            if not _builtin_has_disk_data(d, season_id):
                continue
        entry = copy.deepcopy(d)
        ov = builtin_overrides.get(slug)
        if isinstance(ov, dict):
            for k, v in ov.items():
                if k == "formato" and isinstance(v, dict):
                    entry["formato"] = {**(entry.get("formato") or {}), **v}
                else:
                    entry[k] = v
        active_builtins.append(entry)

    return active_builtins + custom_only


def _save_custom_competitions(custom_list: List[Dict[str, Any]], season_id: Optional[str] = None) -> None:
    cfg_path = _season_config_file(season_id)
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    prev_data: Dict[str, Any] = {}
    if cfg_path.exists():
        try:
            loaded = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                prev_data = loaded
        except Exception:
            prev_data = {}

    clean = []
    for c in custom_list:
        if c.get("is_builtin"):
            continue
        c_copy = {
            k: v for k, v in c.items()
            if k not in ("paleta", "resumen", "equipos_detalle", "estado_live", "calendario_generado", "sorteo_pendiente")
        }
        clean.append(c_copy)

    payload: Dict[str, Any] = {
        "temporada": season_id or get_active_season_id(),
        "actualizado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "competiciones_oficiales_activas": prev_data.get("competiciones_oficiales_activas", []),
        "competiciones_personalizadas": clean,
    }
    if isinstance(prev_data.get("competiciones_oficiales_meta"), dict):
        payload["competiciones_oficiales_meta"] = prev_data["competiciones_oficiales_meta"]

    cfg_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def get_all_competitions(season_id: Optional[str] = None) -> List[Dict[str, Any]]:
    raw = _load_raw_season_competitions(season_id)
    return [_enrich_competition(c, season_id) for c in raw]


def get_custom_competitions(season_id: Optional[str] = None) -> List[Dict[str, Any]]:
    return [c for c in get_all_competitions(season_id) if not c.get("is_builtin")]


def get_competition_by_slug(slug: str, season_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    s = str(slug or "").strip().lower()
    for c in get_all_competitions(season_id):
        if c["slug"].lower() == s:
            return c
    return None


# =========================================================================
#  GENERADORES: BERGER ROUND-ROBIN, GRUPOS Y CUADRO ELIMINATORIO
# =========================================================================

def generar_jornadas_berger(
    equipos_ids: List[str],
    vueltas: str = "ida_vuelta",
    max_jornadas: Optional[int] = None,
    aleatorizar: bool = True,
) -> List[Dict[str, Any]]:
    """
    Algoritmo estándar de Berger (Round-Robin balanceado con alternancia local/visitante).
    Devuelve lista de jornadas: [{"jornada": 1, "nombre": "J1", "partidos": [{"local": ..., "visitante": ...}]}]
    """
    teams = list(dict.fromkeys(equipos_ids))
    if aleatorizar:
        random.shuffle(teams)
    if len(teams) % 2 == 1:
        teams.append("__BYE__")

    n = len(teams)
    num_rounds_ida = n - 1
    half = n // 2
    fixed = teams[0]
    rotating = teams[1:]

    jornadas_ida: List[List[Tuple[str, str]]] = []
    for r in range(num_rounds_ida):
        cur = [fixed] + rotating
        matches: List[Tuple[str, str]] = []
        for i in range(half):
            t1 = cur[i]
            t2 = cur[n - 1 - i]
            if t1 == "__BYE__" or t2 == "__BYE__":
                continue
            # Alternancia local/visitante equilibrada
            if (r + i) % 2 == 1:
                matches.append((t2, t1))
            else:
                matches.append((t1, t2))
        jornadas_ida.append(matches)
        rotating = [rotating[-1]] + rotating[:-1]

    todas_rondas = list(jornadas_ida)
    if vueltas == "ida_vuelta":
        for matches in jornadas_ida:
            todas_rondas.append([(v, l) for (l, v) in matches])

    if max_jornadas is not None and max_jornadas > 0:
        if max_jornadas > len(todas_rondas):
            # Completar con vuelta si pide más que una vuelta
            for matches in jornadas_ida:
                todas_rondas.append([(v, l) for (l, v) in matches])
        todas_rondas = todas_rondas[:max_jornadas]

    resultado = []
    for idx, matches in enumerate(todas_rondas, 1):
        resultado.append({
            "jornada": idx,
            "nombre": f"J{idx}",
            "partidos": [
                {"orden": m_idx, "local": l, "visitante": v, "goles_local": None, "goles_visitante": None}
                for m_idx, (l, v) in enumerate(matches, 1)
            ],
        })
    return resultado


def _escribir_fichero_ronda_esms(ruta_archivo: Path, partidos: List[Dict[str, Any]]) -> None:
    """Escribe un archivo estándar ESMS (J1.txt, Octavos.txt, etc.) compatible con ParserRonda."""
    ruta_archivo.parent.mkdir(parents=True, exist_ok=True)
    sep = "-" * 92
    lineas: List[str] = []
    for m in partidos:
        l_cod = str(m.get("local") or "").lower()
        v_cod = str(m.get("visitante") or "").lower()
        nom_l = equipos_liga.get(l_cod, {}).get("nombre", EQUIPOS.get(l_cod, l_cod.upper()))
        nom_v = equipos_liga.get(v_cod, {}).get("nombre", EQUIPOS.get(v_cod, v_cod.upper()))
        gl = m.get("goles_local")
        gv = m.get("goles_visitante")
        lineas.append(sep)
        if gl is not None and gv is not None:
            lineas.append(f"{nom_l} {int(gl)} - {int(gv)} {nom_v}")
            pen_l = m.get("penaltis_local")
            pen_v = m.get("penaltis_visitante")
            if pen_l is not None and pen_v is not None:
                lineas.append(f"Penaltis: {int(pen_l)} - {int(pen_v)}")
        else:
            lineas.append(f"{nom_l} - {nom_v}")
    lineas.append(sep)
    lineas.append("")
    ruta_archivo.write_text("\n".join(lineas), encoding="utf-8")


def _build_groups_schedule(
    grupos: Dict[str, List[str]],
    fg_cfg: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Genera jornadas combinadas de todos los grupos en estructura ESMS."""
    modalidad = fg_cfg.get("modalidad_jornadas", "ida")
    jf = int(fg_cfg.get("jornadas_fijas", 3))
    vueltas_arg = "ida_vuelta" if modalidad == "ida_vuelta" else "ida"
    max_j = jf if modalidad == "jornadas_fijas" else None

    por_grupo: Dict[str, List[Dict[str, Any]]] = {}
    max_len = 0
    for g_name, g_teams in grupos.items():
        j_list = generar_jornadas_berger(g_teams, vueltas=vueltas_arg, max_jornadas=max_j, aleatorizar=False)
        por_grupo[g_name] = j_list
        max_len = max(max_len, len(j_list))

    combinadas: List[Dict[str, Any]] = []
    for j_idx in range(max_len):
        partidos_j = []
        orden = 1
        for g_name in sorted(por_grupo.keys()):
            j_list = por_grupo[g_name]
            if j_idx < len(j_list):
                for m in j_list[j_idx]["partidos"]:
                    partidos_j.append({
                        "orden": orden,
                        "grupo": g_name,
                        "local": m["local"],
                        "visitante": m["visitante"],
                        "goles_local": None,
                        "goles_visitante": None,
                    })
                    orden += 1
        combinadas.append({
            "jornada": j_idx + 1,
            "nombre": f"J{j_idx + 1}",
            "partidos": partidos_j,
        })
    return combinadas


def _build_prefixed_group_ko_slots(fg_cfg: Dict[str, Any], elim_cfg: Dict[str, Any]) -> List[Dict[str, str]]:
    """
    Construye el mapa de llaves prefijadas desde fase de grupos (ej. estilo Mundial):
    1º Grupo A vs 2º Grupo B, 1º Grupo B vs 2º Grupo A, etc.
    """
    num_g = int(fg_cfg.get("num_grupos", 1))
    clasif = int(fg_cfg.get("clasificados_por_grupo", 2))
    esq = elim_cfg.get("esquema_prefijado", "mundial")
    letras = [chr(ord("A") + i) for i in range(num_g)]
    slots: List[Dict[str, str]] = []

    if num_g == 1 or esq == "clasificacion_general":
        total = int(elim_cfg.get("equipos_ko", num_g * clasif))
        for i in range(total // 2):
            slots.append({
                "llave": f"Cruce {i + 1}",
                "local_slot": f"{i + 1}º Clasificado",
                "visitante_slot": f"{total - i}º Clasificado",
            })
        return slots

    # Estilo Mundial: emparejar pares de grupos (A-B, C-D, E-F, G-H) cruzando 1º vs 2º
    if num_g >= 2 and clasif >= 2:
        for i in range(0, num_g, 2):
            g1 = letras[i]
            g2 = letras[i + 1] if i + 1 < num_g else letras[0]
            slots.append({
                "llave": f"Cruce {len(slots) + 1}",
                "local_slot": f"1º Grupo {g1}",
                "visitante_slot": f"2º Grupo {g2}",
            })
            slots.append({
                "llave": f"Cruce {len(slots) + 1}",
                "local_slot": f"1º Grupo {g2}",
                "visitante_slot": f"2º Grupo {g1}",
            })
    else:
        for i in range(0, num_g, 2):
            g1 = letras[i]
            g2 = letras[i + 1] if i + 1 < num_g else letras[0]
            slots.append({
                "llave": f"Cruce {len(slots) + 1}",
                "local_slot": f"1º Grupo {g1}",
                "visitante_slot": f"1º Grupo {g2}",
            })
    return slots


def _build_ko_matches_from_pairs(
    pairs: List[Tuple[str, str]],
    formato_partido: str = "partido_unico",
    es_final: bool = False,
    final_partido_unico: bool = True,
) -> List[Dict[str, Any]]:
    doble = formato_partido == "ida_vuelta" and not (es_final and final_partido_unico)
    matches = []
    orden = 1
    for l_cod, v_cod in pairs:
        matches.append({
            "orden": orden,
            "local": l_cod,
            "visitante": v_cod,
            "vuelta": False,
            "goles_local": None,
            "goles_visitante": None,
        })
        orden += 1
        if doble:
            matches.append({
                "orden": orden,
                "local": v_cod,
                "visitante": l_cod,
                "vuelta": True,
                "goles_local": None,
                "goles_visitante": None,
            })
            orden += 1
    return matches


# =========================================================================
#  CREACIÓN, SORTEO POSTERIOR, RESULTADOS Y ELIMINACIÓN DE COMPETICIONES
# =========================================================================

def create_competition(payload: Dict[str, Any], season_id: Optional[str] = None) -> Dict[str, Any]:
    nombre = str(payload.get("nombre") or "").strip()
    if not nombre:
        raise ValueError("El nombre de la competición es obligatorio.")

    tipo = str(payload.get("tipo") or "").strip().lower()
    formato = normalizar_y_validar_formato(tipo, payload.get("formato") or {})
    num_eq = formato["num_equipos"]

    # Validar equipos participantes
    equipos_raw = payload.get("equipos") or []
    equipos_ids = []
    for c in equipos_raw:
        cod = str(c).strip().lower()
        if cod in equipos_liga and cod != "lib" and cod not in equipos_ids:
            equipos_ids.append(cod)

    if len(equipos_ids) != num_eq:
        raise ValueError(
            f"Debes seleccionar exactamente {num_eq} equipos participantes (has seleccionado {len(equipos_ids)})."
        )

    all_comps = _load_raw_season_competitions(season_id)
    existing_slugs = {c["slug"].lower() for c in all_comps}
    base_slug = _slugify(nombre)
    if base_slug in ("primera", "segunda", "rey", "coparey", "federacion", "regional", "supercopa", "liga"):
        base_slug = f"{base_slug}-custom"
    slug = base_slug
    idx = 2
    while slug in existing_slugs:
        slug = f"{base_slug}-{idx}"
        idx += 1

    folder_name = _folder_name_from_slug(slug)
    carpeta_rel = f"competiciones/{folder_name}"
    carpeta_abs = season_path(carpeta_rel, season_id)
    carpeta_abs.mkdir(parents=True, exist_ok=True)

    tema = str(payload.get("tema") or ("crimson" if tipo == "liga" else "amber")).lower()
    if tema not in THEME_PALETTES:
        tema = "crimson" if tipo == "liga" else "amber"

    trofeo = str(payload.get("trofeo") or ("/static/trofeos/liga.png" if tipo == "liga" else "/static/trofeos/rey.png"))
    tag_corta = str(
        payload.get("tag_corta")
        or ("Liga" if tipo == "liga" else ("Grupos + KO" if formato.get("subtipo_copa") == "grupos_eliminatoria" else "Copa KO"))
    ).strip()

    comp: Dict[str, Any] = {
        "slug": slug,
        "nombre": nombre,
        "categoria_label": str(payload.get("categoria_label") or ("Campeonato de Liga" if tipo == "liga" else "Torneo de Copa")).strip(),
        "tag_corta": tag_corta,
        "tipo": tipo,
        "descripcion": str(payload.get("descripcion") or "").strip() or f"Competición oficial {nombre} ({num_eq} equipos).",
        "tema": tema,
        "trofeo": trofeo,
        "url": f"/competicion/{slug}",
        "url_stats": f"/competicion/{slug}#formato",
        "carpeta": carpeta_rel,
        "is_builtin": False,
        "locked": True,
        "plantilla_origen": payload.get("template_id") or None,
        "creada_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "equipos": equipos_ids,
        "formato": formato,
        "calendario_jornadas": [],
        "grupos": {},
        "rondas_ko": {},
        "llaves_prefijadas": [],
    }

    # --- EJECUCIÓN INICIAL: CALENDARIO (LIGA) O SORTEO (COPA) ---
    if tipo == "liga":
        if formato.get("generar_calendario_ahora"):
            jornadas = generar_jornadas_berger(
                equipos_ids,
                vueltas=formato["vueltas"],
                aleatorizar=True,
            )
            comp["calendario_jornadas"] = jornadas
            for j in jornadas:
                _escribir_fichero_ronda_esms(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt", j["partidos"])
    else:
        subtipo = formato["subtipo_copa"]
        sorteo_modo = formato["sorteo_inicial"]
        elim = formato["eliminatorias"]
        rondas_ko_names = elim["rondas"]

        # Crear carpetas de rondas KO vacías
        for r_name in rondas_ko_names:
            (carpeta_abs / r_name).mkdir(parents=True, exist_ok=True)

        if subtipo == "grupos_eliminatoria":
            fg = formato["fase_grupos"]
            comp["llaves_prefijadas"] = _build_prefixed_group_ko_slots(fg, elim)

            if sorteo_modo == "ahora_auto":
                shuffled = list(equipos_ids)
                random.shuffle(shuffled)
                eq_g = fg["equipos_por_grupo"]
                num_g = fg["num_grupos"]
                grupos: Dict[str, List[str]] = {}
                for gi in range(num_g):
                    g_key = "Fase Liga" if num_g == 1 else f"Grupo {chr(ord('A') + gi)}"
                    grupos[g_key] = shuffled[gi * eq_g:(gi + 1) * eq_g]
                comp["grupos"] = grupos
                jornadas_g = _build_groups_schedule(grupos, fg)
                comp["calendario_jornadas"] = jornadas_g
                for j in jornadas_g:
                    _escribir_fichero_ronda_esms(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt", j["partidos"])

            elif sorteo_modo == "ahora_manual":
                grupos_manual = payload.get("grupos_manual") or {}
                grupos_valid = _validar_grupos_manuales(grupos_manual, equipos_ids, fg)
                comp["grupos"] = grupos_valid
                jornadas_g = _build_groups_schedule(grupos_valid, fg)
                comp["calendario_jornadas"] = jornadas_g
                for j in jornadas_g:
                    _escribir_fichero_ronda_esms(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt", j["partidos"])
        else:
            # Eliminatoria pura
            primera_ronda = rondas_ko_names[0]
            es_final = primera_ronda == "Final"
            if sorteo_modo == "ahora_auto":
                lista_eq = list(equipos_ids)
                if elim["determinacion_cruces"] == "sorteo_puro":
                    random.shuffle(lista_eq)
                    pairs = [(lista_eq[i], lista_eq[i + 1]) for i in range(0, len(lista_eq) - 1, 2)]
                else:
                    # Prefijado: 1º vs Último, 2º vs Penúltimo...
                    half = len(lista_eq) // 2
                    pairs = [(lista_eq[i], lista_eq[len(lista_eq) - 1 - i]) for i in range(half)]
                matches = _build_ko_matches_from_pairs(
                    pairs,
                    formato_partido=elim["formato_partido"],
                    es_final=es_final,
                    final_partido_unico=elim["final_partido_unico"],
                )
                comp["rondas_ko"][primera_ronda] = matches
                _escribir_fichero_ronda_esms(carpeta_abs / primera_ronda / f"{primera_ronda}.txt", matches)

            elif sorteo_modo == "ahora_manual":
                cruces_raw = payload.get("cruces_manual") or []
                pairs = _validar_cruces_manuales(cruces_raw, equipos_ids)
                matches = _build_ko_matches_from_pairs(
                    pairs,
                    formato_partido=elim["formato_partido"],
                    es_final=es_final,
                    final_partido_unico=elim["final_partido_unico"],
                )
                comp["rondas_ko"][primera_ronda] = matches
                _escribir_fichero_ronda_esms(carpeta_abs / primera_ronda / f"{primera_ronda}.txt", matches)

    custom_list = [c for c in all_comps if not c.get("is_builtin")]
    custom_list.append(comp)
    _save_custom_competitions(custom_list, season_id)

    # Opcionalmente guardar también como plantilla reutilizable si el usuario marcó el check
    if payload.get("guardar_tambien_como_plantilla"):
        try:
            create_template({
                "nombre": f"{nombre} (Plantilla)",
                "tipo": tipo,
                "categoria_label": comp["categoria_label"],
                "tag_corta": tag_corta,
                "descripcion": comp["descripcion"],
                "tema": tema,
                "trofeo": trofeo,
                "formato": formato,
            })
        except Exception:
            pass

    return _enrich_competition(comp, season_id)


def _validar_grupos_manuales(
    grupos_manual: Dict[str, List[str]],
    equipos_esperados: List[str],
    fg_cfg: Dict[str, Any],
) -> Dict[str, List[str]]:
    num_g = int(fg_cfg["num_grupos"])
    eq_g = int(fg_cfg["equipos_por_grupo"])
    if not isinstance(grupos_manual, dict) or len(grupos_manual) != num_g:
        raise ValueError(f"Debes definir exactamente {num_g} grupos en el sorteo manual.")

    usados = []
    out: Dict[str, List[str]] = {}
    for g_name, members in grupos_manual.items():
        clean_m = [str(c).strip().lower() for c in (members or []) if str(c).strip()]
        if len(clean_m) != eq_g:
            raise ValueError(f"El {g_name} debe tener exactamente {eq_g} equipos (tiene {len(clean_m)}).")
        usados.extend(clean_m)
        out[str(g_name)] = clean_m

    if sorted(usados) != sorted(equipos_esperados):
        raise ValueError("Todos los equipos participantes deben estar repartidos una única vez entre los grupos.")
    return out


def _validar_cruces_manuales(
    cruces_raw: List[Dict[str, Any]],
    equipos_permitidos: List[str],
    permitir_subconjunto: bool = False,
) -> List[Tuple[str, str]]:
    if not cruces_raw:
        raise ValueError("Debes definir al menos un emparejamiento en el sorteo manual.")
    pairs: List[Tuple[str, str]] = []
    usados = set()
    permitidos = set(equipos_permitidos)
    for m in cruces_raw:
        l_cod = str(m.get("local") or m.get("local_id") or "").strip().lower()
        v_cod = str(m.get("visitante") or m.get("visitante_id") or "").strip().lower()
        if not l_cod or not v_cod:
            raise ValueError("Todos los cruces deben tener equipo local y visitante.")
        if l_cod == v_cod:
            raise ValueError("Un equipo no puede enfrentarse a sí mismo.")
        if l_cod not in permitidos or v_cod not in permitidos:
            raise ValueError(f"Equipo no válido en el cruce: {l_cod} vs {v_cod}.")
        if l_cod in usados or v_cod in usados:
            raise ValueError("No se pueden repetir equipos dentro de la misma ronda.")
        usados.add(l_cod)
        usados.add(v_cod)
        pairs.append((l_cod, v_cod))

    if not permitir_subconjunto and len(usados) != len(permitidos):
        raise ValueError(f"Debes emparejar a todos los {len(permitidos)} equipos participantes.")
    return pairs


def ejecutar_accion_operativa_competicion(
    slug: str,
    accion: str,
    payload: Dict[str, Any],
    season_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Acciones operativas permitidas sobre competiciones personalizadas SIN modificar su formato:
      - 'generar_calendario': genera el calendario pendiente de una Liga.
      - 'sortear_grupos': ejecuta sorteo automático o manual de grupos pendientes.
      - 'sortear_ronda_ko': sortea automáticamente o manualmente una ronda KO.
      - 'guardar_resultados': guarda marcadores de una jornada o ronda KO y actualiza ESMS .txt.
    """
    all_comps = _load_raw_season_competitions(season_id)
    target = next((c for c in all_comps if c["slug"].lower() == slug.lower()), None)
    if not target:
        raise ValueError("Competición no encontrada.")
    if target.get("is_builtin"):
        raise ValueError("Las competiciones oficiales usan sus módulos dedicados de calendario y sorteo.")

    carpeta_abs = season_path(target["carpeta"], season_id)
    carpeta_abs.mkdir(parents=True, exist_ok=True)
    formato = target["formato"]
    equipos_ids = target["equipos"]

    if accion == "generar_calendario":
        if target["tipo"] != "liga":
            raise ValueError("Esta acción solo aplica a competiciones de tipo Liga.")
        if target.get("calendario_jornadas"):
            raise ValueError("El calendario de esta liga ya fue generado.")
        jornadas = generar_jornadas_berger(equipos_ids, vueltas=formato["vueltas"], aleatorizar=True)
        target["calendario_jornadas"] = jornadas
        for j in jornadas:
            _escribir_fichero_ronda_esms(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt", j["partidos"])

    elif accion == "sortear_grupos":
        if target["tipo"] != "copa" or formato.get("subtipo_copa") != "grupos_eliminatoria":
            raise ValueError("Esta competición no dispone de fase de grupos.")
        if target.get("grupos"):
            raise ValueError("Los grupos de esta copa ya fueron sorteados.")
        fg = formato["fase_grupos"]
        modo = str(payload.get("modo") or "auto").lower()
        if modo == "manual":
            grupos = _validar_grupos_manuales(payload.get("grupos_manual") or {}, equipos_ids, fg)
        else:
            shuffled = list(equipos_ids)
            random.shuffle(shuffled)
            eq_g = fg["equipos_por_grupo"]
            num_g = fg["num_grupos"]
            grupos = {}
            for gi in range(num_g):
                g_key = "Fase Liga" if num_g == 1 else f"Grupo {chr(ord('A') + gi)}"
                grupos[g_key] = shuffled[gi * eq_g:(gi + 1) * eq_g]
        target["grupos"] = grupos
        jornadas_g = _build_groups_schedule(grupos, fg)
        target["calendario_jornadas"] = jornadas_g
        for j in jornadas_g:
            _escribir_fichero_ronda_esms(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt", j["partidos"])

    elif accion == "sortear_ronda_ko":
        if target["tipo"] != "copa":
            raise ValueError("Esta acción solo aplica a competiciones de tipo Copa.")
        elim = formato["eliminatorias"]
        rondas = elim["rondas"]
        ronda_nom = str(payload.get("ronda") or rondas[0]).strip()
        if ronda_nom not in rondas:
            raise ValueError(f"Ronda '{ronda_nom}' no pertenece a esta copa ({', '.join(rondas)}).")

        modo = str(payload.get("modo") or "auto").lower()
        eq_ronda = [str(c).strip().lower() for c in (payload.get("equipos_ronda") or []) if str(c).strip() in equipos_liga]
        if not eq_ronda:
            # Si es la primera ronda de eliminatoria pura, usar todos los equipos; si hay grupos, usar clasificados actuales
            if formato["subtipo_copa"] == "eliminatoria_pura" and ronda_nom == rondas[0]:
                eq_ronda = list(equipos_ids)
            else:
                vista = construir_vista_competicion_custom(slug, season_id)
                idx_r = rondas.index(ronda_nom)
                if idx_r == 0 and vista.get("clasificados_grupos"):
                    eq_ronda = [c["id"] for c in vista["clasificados_grupos"]]
                elif idx_r > 0:
                    prev_r = rondas[idx_r - 1]
                    prev_ties = (vista.get("rondas_ko_detalle") or {}).get(prev_r, {}).get("eliminatorias", [])
                    eq_ronda = [t["ganador_id"] for t in prev_ties if t.get("ganador_id")]

        if len(eq_ronda) < 2 or len(eq_ronda) % 2 != 0:
            raise ValueError(
                f"Se necesita un número par de al menos 2 equipos disponibles para sortear {ronda_nom} (detectados: {len(eq_ronda)})."
            )

        if modo == "manual":
            pairs = _validar_cruces_manuales(payload.get("cruces_manual") or [], eq_ronda, permitir_subconjunto=True)
        else:
            lista = list(eq_ronda)
            if elim["determinacion_cruces"] == "sorteo_puro" or payload.get("forzar_aleatorio"):
                random.shuffle(lista)
                pairs = [(lista[i], lista[i + 1]) for i in range(0, len(lista) - 1, 2)]
            else:
                half = len(lista) // 2
                pairs = [(lista[i], lista[len(lista) - 1 - i]) for i in range(half)]

        matches = _build_ko_matches_from_pairs(
            pairs,
            formato_partido=elim["formato_partido"],
            es_final=(ronda_nom == "Final"),
            final_partido_unico=elim["final_partido_unico"],
        )
        target.setdefault("rondas_ko", {})[ronda_nom] = matches
        _escribir_fichero_ronda_esms(carpeta_abs / ronda_nom / f"{ronda_nom}.txt", matches)

    elif accion == "guardar_resultados":
        fase = str(payload.get("fase") or "").strip()  # Ej: "J1" o "Octavos"
        resultados = payload.get("partidos") or []
        if not fase:
            raise ValueError("Debes indicar la jornada o ronda a actualizar.")

        updated_matches = None
        # Buscar en jornadas de liga/grupos
        for j in target.get("calendario_jornadas") or []:
            if j["nombre"].lower() == fase.lower():
                by_pair = {
                    (str(r.get("local")).lower(), str(r.get("visitante")).lower()): r
                    for r in resultados
                }
                for m in j["partidos"]:
                    key = (m["local"].lower(), m["visitante"].lower())
                    if key in by_pair:
                        gl = by_pair[key].get("goles_local")
                        gv = by_pair[key].get("goles_visitante")
                        m["goles_local"] = None if gl in (None, "") else int(gl)
                        m["goles_visitante"] = None if gv in (None, "") else int(gv)
                updated_matches = j["partidos"]
                _escribir_fichero_ronda_esms(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt", updated_matches)
                break

        # Buscar en rondas KO
        if updated_matches is None:
            for r_nom, r_matches in (target.get("rondas_ko") or {}).items():
                if r_nom.lower() == fase.lower():
                    by_ord = {int(r.get("orden", idx + 1)): r for idx, r in enumerate(resultados)}
                    for idx, m in enumerate(r_matches):
                        ord_key = int(m.get("orden", idx + 1))
                        if ord_key in by_ord:
                            r_in = by_ord[ord_key]
                            gl = r_in.get("goles_local")
                            gv = r_in.get("goles_visitante")
                            m["goles_local"] = None if gl in (None, "") else int(gl)
                            m["goles_visitante"] = None if gv in (None, "") else int(gv)
                            pl = r_in.get("penaltis_local")
                            pv = r_in.get("penaltis_visitante")
                            m["penaltis_local"] = None if pl in (None, "") else int(pl)
                            m["penaltis_visitante"] = None if pv in (None, "") else int(pv)
                    updated_matches = r_matches
                    _escribir_fichero_ronda_esms(carpeta_abs / r_nom / f"{r_nom}.txt", updated_matches)
                    break

        if updated_matches is None:
            raise ValueError(f"No se encontró la jornada/ronda '{fase}' en esta competición.")
    else:
        raise ValueError(f"Acción operativa no reconocida: {accion}")

    custom_list = [c for c in all_comps if not c.get("is_builtin")]
    _save_custom_competitions(custom_list, season_id)
    return _enrich_competition(target, season_id)


def importar_zip_competicion_custom(
    slug: str,
    fase: str,
    zip_bytes: bytes,
    season_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Importa un ZIP de actas ESMS en competiciones/<Carpeta>/<fase>/ y sincroniza resultados."""
    comp = get_competition_by_slug(slug, season_id)
    if not comp:
        raise ValueError("Competición no encontrada.")
    if comp.get("is_builtin"):
        raise ValueError("Para competiciones oficiales utiliza el importador estándar.")
    fase_clean = re.sub(r"[^A-Za-z0-9_-]", "", str(fase or "").strip())
    if not fase_clean:
        raise ValueError("Debes indicar la jornada o ronda de destino (ej: J1, Octavos).")

    dest_dir = season_path(f"{comp['carpeta']}/{fase_clean}", season_id)
    dest_dir.mkdir(parents=True, exist_ok=True)

    extracted = []
    remaining_bytes = 64 * 1024 * 1024
    max_file_bytes = 10 * 1024 * 1024
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            fname = Path(info.filename).name
            if not fname.lower().endswith(".txt"):
                continue
            if info.file_size > max_file_bytes or info.file_size > remaining_bytes:
                raise ValueError(f"El archivo '{fname}' excede el tamaño máximo permitido.")
            data = zf.read(info.filename)
            if len(data) > max_file_bytes or len(data) > remaining_bytes:
                raise ValueError(f"El archivo '{fname}' excede el límite de descompresión permitido.")
            remaining_bytes -= len(data)
            target_file = dest_dir / fname
            target_file.write_bytes(data)
            extracted.append(fname)

    if not extracted:
        raise ValueError("El archivo ZIP no contiene ficheros .txt válidos.")

    return {
        "status": "ok",
        "mensaje": f"Se importaron {len(extracted)} archivos en {comp['nombre']} ({fase_clean}).",
        "archivos": extracted,
    }


def delete_competition(slug: str, season_id: Optional[str] = None) -> Dict[str, Any]:
    all_comps = _load_raw_season_competitions(season_id)
    target = next((c for c in all_comps if c["slug"].lower() == slug.lower()), None)
    if not target:
        raise ValueError("Competición no encontrada.")
    if target.get("is_builtin"):
        raise ValueError("Las 6 competiciones oficiales del ecosistema Visual ESMS no se pueden eliminar.")

    carpeta_abs = season_path(target["carpeta"], season_id)
    if carpeta_abs.exists() and carpeta_abs.is_dir():
        try:
            shutil.rmtree(carpeta_abs)
        except Exception:
            pass

    remaining_custom = [
        c for c in all_comps
        if not c.get("is_builtin") and c["slug"].lower() != slug.lower()
    ]
    _save_custom_competitions(remaining_custom, season_id)
    return {"status": "ok", "mensaje": f"Competición '{target['nombre']}' eliminada correctamente."}


# =========================================================================
#  CÁLCULO DE CLASIFICACIONES, ZONAS, GRUPOS Y CUADRO PARA EL FRONT-END
# =========================================================================

def _parse_scores_from_esms_file(ruta_archivo: Path) -> Dict[Tuple[str, str], Tuple[int, int]]:
    """Extrae marcadores 'Local X - Y Visitante' de un fichero ESMS si fue actualizado en disco."""
    scores: Dict[Tuple[str, str], Tuple[int, int]] = {}
    if not ruta_archivo.exists():
        return scores
    try:
        from core.cup_draw_service import resolver_codigo_equipo
        txt = ruta_archivo.read_text(encoding="utf-8", errors="ignore")
        for line in txt.splitlines():
            m = re.match(r"^\s*([A-Za-zÁÉÍÓÚáéíóúÑñ0-9 .'\-]+?)\s+(\d+)\s*-\s*(\d+)\s+([A-Za-zÁÉÍÓÚáéíóúÑñ0-9 .'\-]+?)\s*$", line)
            if m:
                c_l = resolver_codigo_equipo(m.group(1).strip())
                c_v = resolver_codigo_equipo(m.group(4).strip())
                if c_l and c_v:
                    scores[(c_l, c_v)] = (int(m.group(2)), int(m.group(3)))
    except Exception:
        pass
    return scores


def _calcular_tabla_posiciones(
    equipos_ids: List[str],
    partidos: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    stats: Dict[str, Dict[str, Any]] = {}
    for cod in equipos_ids:
        t = _team_info(cod)
        stats[cod] = {
            **t,
            "pj": 0,
            "pg": 0,
            "pe": 0,
            "pp": 0,
            "gf": 0,
            "gc": 0,
            "dg": 0,
            "pts": 0,
            "racha": [],
        }

    for m in partidos:
        l_cod = m["local"]
        v_cod = m["visitante"]
        gl = m.get("goles_local")
        gv = m.get("goles_visitante")
        if gl is None or gv is None:
            continue
        if l_cod not in stats or v_cod not in stats:
            continue
        gl_i, gv_i = int(gl), int(gv)
        sl, sv = stats[l_cod], stats[v_cod]
        sl["pj"] += 1
        sv["pj"] += 1
        sl["gf"] += gl_i
        sl["gc"] += gv_i
        sv["gf"] += gv_i
        sv["gc"] += gl_i
        if gl_i > gv_i:
            sl["pg"] += 1
            sl["pts"] += 3
            sl["racha"].append("W")
            sv["pp"] += 1
            sv["racha"].append("L")
        elif gv_i > gl_i:
            sv["pg"] += 1
            sv["pts"] += 3
            sv["racha"].append("W")
            sl["pp"] += 1
            sl["racha"].append("L")
        else:
            sl["pe"] += 1
            sv["pe"] += 1
            sl["pts"] += 1
            sv["pts"] += 1
            sl["racha"].append("D")
            sv["racha"].append("D")

    rows = list(stats.values())
    for r in rows:
        r["dg"] = r["gf"] - r["gc"]
        r["racha"] = r["racha"][-5:]

    rows.sort(key=lambda r: (-r["pts"], -r["dg"], -r["gf"], r["nombre"].lower()))
    for idx, r in enumerate(rows, 1):
        r["pos"] = idx
    return rows


def _asignar_zona_liga(pos: int, formato: Dict[str, Any]) -> Tuple[str, str]:
    """Devuelve (clase_zona, etiqueta_zona) para una posición de tabla de Liga."""
    if formato.get("tiene_ascensos"):
        asc = formato.get("ascensos") or {}
        if pos in (asc.get("directos_posiciones") or []):
            return ("zone-asc-direct", "Ascenso Directo")
        if asc.get("tiene_playoff"):
            if pos in (asc.get("playoff_libran_primera_fase") or []):
                return ("zone-po-bye", "Playoff Ascenso (Libra 1ª Fase)")
            if pos in (asc.get("playoff_juegan_primera_fase") or []):
                return ("zone-po-first", "Playoff Ascenso (1ª Fase)")
            if pos in (asc.get("playoff_posiciones") or []):
                return ("zone-po-first", "Playoff Ascenso")
    elif pos == 1:
        return ("zone-champ", "Campeón / Líder")

    if formato.get("tiene_descensos"):
        desc = formato.get("descensos") or {}
        if pos in (desc.get("directos_posiciones") or []):
            return ("zone-desc-direct", "Descenso Directo")
        if desc.get("tiene_playout") and pos in (desc.get("playout_posiciones") or []):
            return ("zone-playout", "Playoff Permanencia")

    return ("zone-mid", "Zona Media")


def construir_vista_competicion_custom(slug: str, season_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Prepara todos los datos calculados en vivo para renderizar /competicion/<slug>."""
    comp = get_competition_by_slug(slug, season_id)
    if not comp or comp.get("is_builtin"):
        return None

    carpeta_abs = season_path(comp["carpeta"], season_id)
    formato = comp["formato"]

    # Sincronizar marcadores desde archivos ESMS en disco sobre jornadas en memoria
    jornadas_enriched = []
    all_league_matches = []
    partidos_jugados_total = 0
    goles_totales = 0

    for j in comp.get("calendario_jornadas") or []:
        disk_scores = _parse_scores_from_esms_file(carpeta_abs / j["nombre"] / f"{j['nombre']}.txt")
        partidos_j = []
        jugados_j = 0
        for m in j.get("partidos") or []:
            mc = dict(m)
            key = (mc["local"].lower(), mc["visitante"].lower())
            if mc.get("goles_local") is None and key in disk_scores:
                mc["goles_local"], mc["goles_visitante"] = disk_scores[key]
            mc["local_info"] = _team_info(mc["local"])
            mc["visitante_info"] = _team_info(mc["visitante"])
            # Verificar si existe acta individual en disco
            acta_path = carpeta_abs / j["nombre"] / f"{mc['local']}_{mc['visitante']}.txt"
            mc["reporte_url"] = (
                f"/reporte/{Path(comp['carpeta']).name}/{j['nombre']}/{acta_path.name}"
                if acta_path.exists()
                else None
            )
            if mc.get("goles_local") is not None and mc.get("goles_visitante") is not None:
                jugados_j += 1
                partidos_jugados_total += 1
                goles_totales += int(mc["goles_local"]) + int(mc["goles_visitante"])
            partidos_j.append(mc)
            all_league_matches.append(mc)
        jornadas_enriched.append({
            "jornada": j["jornada"],
            "nombre": j["nombre"],
            "jugados": jugados_j,
            "total": len(partidos_j),
            "partidos": partidos_j,
        })

    vista: Dict[str, Any] = {
        "comp": comp,
        "jornadas": jornadas_enriched,
        "partidos_jugados": partidos_jugados_total,
        "goles_totales": goles_totales,
        "media_goles": round(goles_totales / partidos_jugados_total, 2) if partidos_jugados_total else 0.0,
    }

    if comp["tipo"] == "liga":
        tabla = _calcular_tabla_posiciones(comp["equipos"], all_league_matches)
        leyenda_map: Dict[str, str] = {}
        for row in tabla:
            z_cls, z_lbl = _asignar_zona_liga(row["pos"], formato)
            row["zona_clase"] = z_cls
            row["zona_label"] = z_lbl
            if z_cls != "zone-mid":
                leyenda_map[z_cls] = z_lbl

        # Proyección de playoffs / playout con la tabla actual
        by_pos = {r["pos"]: r for r in tabla}
        proyecciones = {"ascenso_libran": [], "ascenso_primera_fase": [], "playout": []}
        if formato.get("tiene_ascensos"):
            asc = formato["ascensos"]
            if asc.get("tiene_playoff"):
                proyecciones["ascenso_libran"] = [by_pos[p] for p in asc.get("playoff_libran_primera_fase", []) if p in by_pos]
                juegan = [by_pos[p] for p in asc.get("playoff_juegan_primera_fase", []) if p in by_pos]
                if len(juegan) >= 2:
                    half = len(juegan) // 2
                    for i in range(half):
                        proyecciones["ascenso_primera_fase"].append({
                            "local": juegan[i],
                            "visitante": juegan[len(juegan) - 1 - i],
                        })
        if formato.get("tiene_descensos"):
            desc = formato["descensos"]
            if desc.get("tiene_playout"):
                po_d = [by_pos[p] for p in desc.get("playout_posiciones", []) if p in by_pos]
                if len(po_d) >= 2:
                    half = len(po_d) // 2
                    for i in range(half):
                        proyecciones["playout"].append({
                            "local": po_d[i],
                            "visitante": po_d[len(po_d) - 1 - i],
                        })

        vista["tabla"] = tabla
        vista["leyenda_zonas"] = [{"clase": k, "label": v} for k, v in leyenda_map.items()]
        vista["proyecciones"] = proyecciones
        return vista

    # --- VISTA COPA ---
    grupos_tablas = []
    clasificados_grupos = []
    if formato.get("subtipo_copa") == "grupos_eliminatoria":
        fg = formato["fase_grupos"]
        clasif_n = int(fg.get("clasificados_por_grupo", 2))
        for g_name, g_teams in (comp.get("grupos") or {}).items():
            g_matches = [m for m in all_league_matches if m.get("grupo") == g_name]
            t_g = _calcular_tabla_posiciones(g_teams, g_matches)
            for row in t_g:
                row["clasifica"] = row["pos"] <= clasif_n
                if row["clasifica"]:
                    clasificados_grupos.append({**row, "grupo": g_name})
            grupos_tablas.append({
                "nombre": g_name,
                "tabla": t_g,
                "clasifican": clasif_n,
            })

    # Rondas KO y eliminatorias agrupadas (soporta partido único e ida/vuelta)
    elim_cfg = formato["eliminatorias"]
    rondas_ko_detalle: Dict[str, Dict[str, Any]] = {}
    rondas_ko_lista = []
    campeon_ko = None

    for r_nom in elim_cfg["rondas"]:
        raw_matches = (comp.get("rondas_ko") or {}).get(r_nom) or []
        disk_scores = _parse_scores_from_esms_file(carpeta_abs / r_nom / f"{r_nom}.txt")
        enriched_m = []
        for m in raw_matches:
            mc = dict(m)
            key = (mc["local"].lower(), mc["visitante"].lower())
            if mc.get("goles_local") is None and key in disk_scores:
                mc["goles_local"], mc["goles_visitante"] = disk_scores[key]
            mc["local_info"] = _team_info(mc["local"])
            mc["visitante_info"] = _team_info(mc["visitante"])
            acta_path = carpeta_abs / r_nom / f"{mc['local']}_{mc['visitante']}.txt"
            mc["reporte_url"] = (
                f"/reporte/{Path(comp['carpeta']).name}/{r_nom}/{acta_path.name}"
                if acta_path.exists()
                else None
            )
            enriched_m.append(mc)

        # Agrupar eliminatorias (ida + vuelta -> marcador global)
        usados = set()
        ties = []
        for i, m1 in enumerate(enriched_m):
            if i in usados:
                continue
            usados.add(i)
            pareja = None
            for j in range(i + 1, len(enriched_m)):
                if j in usados:
                    continue
                m2 = enriched_m[j]
                if m2["local"] == m1["visitante"] and m2["visitante"] == m1["local"]:
                    pareja = m2
                    usados.add(j)
                    break

            if pareja:
                gl1, gv1 = m1.get("goles_local"), m1.get("goles_visitante")
                gl2, gv2 = pareja.get("goles_local"), pareja.get("goles_visitante")
                jugado = gl1 is not None and gv1 is not None and gl2 is not None and gv2 is not None
                agg_a = (int(gl1) + int(gv2)) if jugado else None
                agg_b = (int(gv1) + int(gl2)) if jugado else None
                ganador_id = None
                if jugado:
                    if agg_a > agg_b:
                        ganador_id = m1["local"]
                    elif agg_b > agg_a:
                        ganador_id = m1["visitante"]
                    elif pareja.get("penaltis_local") is not None and pareja.get("penaltis_visitante") is not None:
                        ganador_id = pareja["local"] if int(pareja["penaltis_local"]) > int(pareja["penaltis_visitante"]) else pareja["visitante"]
                ties.append({
                    "equipo_a": m1["local_info"],
                    "equipo_b": m1["visitante_info"],
                    "goles_a": agg_a,
                    "goles_b": agg_b,
                    "doble_partido": True,
                    "ida": f"{gl1}-{gv1}" if gl1 is not None else "Pend.",
                    "vuelta": f"{gl2}-{gv2}" if gl2 is not None else "Pend.",
                    "ganador_id": ganador_id,
                    "reporte_url": pareja.get("reporte_url") or m1.get("reporte_url"),
                })
            else:
                gl, gv = m1.get("goles_local"), m1.get("goles_visitante")
                jugado = gl is not None and gv is not None
                ganador_id = None
                if jugado:
                    if int(gl) > int(gv):
                        ganador_id = m1["local"]
                    elif int(gv) > int(gl):
                        ganador_id = m1["visitante"]
                    elif m1.get("penaltis_local") is not None and m1.get("penaltis_visitante") is not None:
                        ganador_id = m1["local"] if int(m1["penaltis_local"]) > int(m1["penaltis_visitante"]) else m1["visitante"]
                ties.append({
                    "equipo_a": m1["local_info"],
                    "equipo_b": m1["visitante_info"],
                    "goles_a": gl,
                    "goles_b": gv,
                    "doble_partido": False,
                    "penaltis": (
                        f"Pen. {m1['penaltis_local']}-{m1['penaltis_visitante']}"
                        if m1.get("penaltis_local") is not None and m1.get("penaltis_visitante") is not None
                        else None
                    ),
                    "ganador_id": ganador_id,
                    "reporte_url": m1.get("reporte_url"),
                })

        if r_nom == "Final" and ties and ties[0].get("ganador_id"):
            campeon_ko = _team_info(ties[0]["ganador_id"])

        info_r = {
            "nombre": r_nom,
            "partidos": enriched_m,
            "eliminatorias": ties,
            "sorteada": len(enriched_m) > 0,
        }
        rondas_ko_detalle[r_nom] = info_r
        rondas_ko_lista.append(info_r)

    vista["grupos_tablas"] = grupos_tablas
    vista["clasificados_grupos"] = clasificados_grupos
    vista["rondas_ko_detalle"] = rondas_ko_detalle
    vista["rondas_ko_lista"] = rondas_ko_lista
    vista["campeon_ko"] = campeon_ko
    return vista


# =========================================================================
#  ADAPTADORES DINÁMICOS PARA CALENDAR_SERVICE Y CUP_DRAW_SERVICE
# =========================================================================

def get_dynamic_calendar_metadata(season_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    meta: Dict[str, Dict[str, Any]] = {}
    for c in get_custom_competitions(season_id):
        pal = c["paleta"]
        meta[c["slug"]] = {
            "id": c["slug"],
            "nombre": c["nombre"],
            "icono": c["trofeo"],
            "color": pal["color"],
            "bg_color": pal["bg"],
            "tipo": c["tipo"],
            "url": c["url"],
            "descripcion_default": c["resumen"]["formato_humano"],
        }
    return meta


def get_dynamic_cup_draw_configs(season_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    configs: Dict[str, Dict[str, Any]] = {}
    for c in get_custom_competitions(season_id):
        if c["tipo"] != "copa":
            continue
        pal = c["paleta"]
        elim = c["formato"]["eliminatorias"]
        rondas = elim["rondas"]
        max_map = {}
        for r in rondas:
            for cnt, rname in ROUND_NAMES_BY_COUNT.items():
                if rname == r:
                    max_map[r] = cnt
                    break
            else:
                max_map[r] = c["formato"]["num_equipos"]
        configs[c["slug"]] = {
            "slug": c["slug"],
            "nombre": c["nombre"],
            "carpeta": c["carpeta"],
            "color": pal["color"],
            "bg_color": pal["bg"],
            "icono": c["trofeo"],
            "icono_fa": "fa-trophy",
            "url_cuadro": c["url"],
            "rondas": rondas,
            "max_equipos_ronda": max_map,
        }
    return configs

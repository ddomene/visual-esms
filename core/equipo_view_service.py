"""Servicios auxiliares para construir la telemetría de la vista de equipo (/equipo/<id_equipo>)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from core.constants import equipos_liga
from core.league_service import calcular_clasificacion_desde_jornadas
from core.parser_reporte.parser_reporte import ParserReporte
from core.press_service import ESTADIOS_LFV
from core.season_service import season_path

_MANAGERS_LIBRES = {"", "-", "libre", "sin manager", "sin entrenador", "n/a", "none", "null"}

_LINEAS_META = (
    ("GK", "Porteros", "#f59e0b"),
    ("DF", "Defensas", "#3b82f6"),
    ("DM", "Medios Def.", "#14b8a6"),
    ("MF", "Medios", "#22c55e"),
    ("AM", "Medios Of.", "#84cc16"),
    ("FW", "Delanteros", "#ef4444"),
)


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def extraer_telemetria_jugador(j: list[Any], pos: str) -> dict[str, Any]:
    """Calcula métricas derivadas del registro ESMS del jugador (minutos, MVP, DP y progreso AB)."""
    st = _to_int(j[3])
    tk = _to_int(j[4])
    ps = _to_int(j[5])
    sh = _to_int(j[6])
    kab = _to_int(j[8])
    tab = _to_int(j[9])
    pab = _to_int(j[10])
    sab = _to_int(j[11])

    if pos == "GK":
        ab_label, ab_val, skill_main = "KAb", kab, st
    elif pos == "DF":
        ab_label, ab_val, skill_main = "TAb", tab, tk
    elif pos == "DM":
        ab_label, ab_val = ("TAb", tab) if tab >= pab else ("PAb", pab)
        skill_main = max(tk, ps)
    elif pos == "MF":
        ab_label, ab_val, skill_main = "PAb", pab, ps
    elif pos == "AM":
        ab_label, ab_val = ("PAb", pab) if pab >= sab else ("SAb", sab)
        skill_main = max(ps, sh)
    else:
        ab_label, ab_val, skill_main = "SAb", sab, sh

    ab_pct = min(100, max(0, round(ab_val / 10.0)))
    edad = _to_int(j[1])
    gam = _to_int(j[12])
    sub = _to_int(j[13])
    minutos = _to_int(j[14])
    mom = _to_int(j[15])
    sav = _to_int(j[16])
    con = _to_int(j[17])
    ktk = _to_int(j[18])
    kps = _to_int(j[19])
    sht = _to_int(j[20])
    gls = _to_int(j[21])
    ass = _to_int(j[22])
    dp = _to_int(j[23])
    inj = _to_int(j[24])
    sus = _to_int(j[25])
    fit = _to_int(j[26], 100)

    return {
        "edad": edad,
        "pj_total": gam + sub,
        "gam": gam,
        "sub": sub,
        "minutos": minutos,
        "mom": mom,
        "sav": sav,
        "con": con,
        "ktk": ktk,
        "kps": kps,
        "sht": sht,
        "gls": gls,
        "ass": ass,
        "ga": gls + ass,
        "dp": dp,
        "inj": inj,
        "sus": sus,
        "fit": fit,
        "disponible": inj == 0 and sus == 0,
        "skill_main": skill_main,
        "ab_label": ab_label,
        "ab_val": ab_val,
        "ab_pct": ab_pct,
    }


def _serializar_lider(p: list[Any] | None, id_equipo: str, valor: Any, etiqueta: str) -> dict[str, Any] | None:
    if not p:
        return None
    nombre_raw = str(p[0])
    return {
        "nombre": nombre_raw.replace("_", " "),
        "slug": nombre_raw.replace(" ", "_"),
        "url": f"/jugador/{id_equipo}/{nombre_raw.replace(' ', '_')}",
        "pos": p[28],
        "foto": p[27],
        "potencial": p[30],
        "valor": valor,
        "etiqueta": etiqueta,
    }


def _obtener_manager_desde_ultima_acta(id_equipo: str, historial_partidos: list[dict[str, Any]]) -> dict[str, Any]:
    """Lee únicamente la última acta liguera del club (<2 ms) para determinar el mánager actual."""
    if not historial_partidos:
        return {"nombre": None, "libre": False, "conocido": False}

    url_acta = str(historial_partidos[-1].get("url") or "").strip()
    if not url_acta.startswith("/reporte/"):
        return {"nombre": None, "libre": False, "conocido": False}

    rel = url_acta.removeprefix("/reporte/").strip("/")
    ruta_acta = Path(season_path("competiciones")) / f"{rel}.txt"
    if not ruta_acta.exists():
        return {"nombre": None, "libre": False, "conocido": False}

    try:
        reporte = ParserReporte(equipos_liga).parsear(ruta_acta)
        cab = reporte.cabecera
        loc_cod = (cab.local.codigo or "").strip().lower() if cab.local else ""
        vis_cod = (cab.visitante.codigo or "").strip().lower() if cab.visitante else ""
        eq_cod = id_equipo.strip().lower()
        if eq_cod == loc_cod:
            mgr_raw = (cab.entrenador_local or "").strip()
        elif eq_cod == vis_cod:
            mgr_raw = (cab.entrenador_visitante or "").strip()
        else:
            return {"nombre": None, "libre": False, "conocido": False}

        if mgr_raw.casefold() in _MANAGERS_LIBRES:
            return {"nombre": "Libre", "libre": True, "conocido": True}
        return {"nombre": mgr_raw, "libre": False, "conocido": True}
    except Exception:
        return {"nombre": None, "libre": False, "conocido": False}


def _obtener_contexto_liga(id_equipo: str, division_num: int) -> dict[str, Any]:
    """Obtiene posición, puntos, balance liguero, racha reciente y mánager actual usando la caché de liga."""
    comp_dir = "competiciones/Primera" if division_num == 1 else "competiciones/Segunda"
    comp_url = "/primera" if division_num == 1 else "/segunda"
    vacio = {
        "pos": None,
        "pj": 0,
        "pg": 0,
        "pe": 0,
        "pp": 0,
        "gf": 0,
        "gc": 0,
        "dif": 0,
        "pts": 0,
        "racha": [],
        "url_tabla": comp_url,
        "manager": {"nombre": None, "libre": False, "conocido": False},
    }
    try:
        tabla = calcular_clasificacion_desde_jornadas(division_num, [comp_dir])
    except Exception:
        return vacio

    for idx, fila in enumerate(tabla, start=1):
        if str(fila.get("id", "")).lower() == id_equipo.lower():
            hist = fila.get("historial_partidos") or []
            return {
                "pos": idx if fila.get("pj", 0) > 0 else None,
                "pj": fila.get("pj", 0),
                "pg": fila.get("pg", 0),
                "pe": fila.get("pe", 0),
                "pp": fila.get("pp", 0),
                "gf": fila.get("gf", 0),
                "gc": fila.get("gc", 0),
                "dif": fila.get("dif", 0),
                "pts": fila.get("pts", 0),
                "racha": hist[-5:],
                "url_tabla": comp_url,
                "manager": _obtener_manager_desde_ultima_acta(id_equipo, hist),
            }
    return vacio


def construir_telemetria_equipo(
    id_equipo: str,
    division_num: int,
    lista: list[list[Any]],
    grupos: dict[str, list[list[Any]]],
    potencial_total: float,
    masa_salarial: float,
) -> dict[str, Any]:
    """Agrupa KPIs avanzados, Top 16, líderes del vestuario, radiografía por líneas y contexto liguero."""
    total_jug = len(lista)
    porteros = grupos.get("GK", [])
    campo = sorted([p for p in lista if p[28] != "GK"], key=lambda p: p[30], reverse=True)
    top16_jugs = porteros[:1] + campo[:15]
    potencial_top16 = round(sum(p[30] for p in top16_jugs), 2)
    potencial_medio = round(potencial_total / total_jug, 2) if total_jug else 0.0
    salario_medio = round(masa_salarial / total_jug, 2) if total_jug else 0.0

    lesionados_count = sum(1 for p in lista if p[32]["inj"] > 0)
    sancionados_count = sum(1 for p in lista if p[32]["sus"] > 0)
    bajas_count = sum(1 for p in lista if not p[32]["disponible"])
    disponibles_count = total_jug - bajas_count
    fit_medio = round(sum(p[32]["fit"] for p in lista) / total_jug, 1) if total_jug else 0.0
    sub23_count = sum(1 for p in lista if p[32]["edad"] <= 23)
    pct_sub23 = round((sub23_count / total_jug) * 100, 1) if total_jug else 0.0

    radiografia_lineas = []
    for codigo, titulo, color_hex in _LINEAS_META:
        bloque = grupos.get(codigo, [])
        n_b = len(bloque)
        radiografia_lineas.append({
            "codigo": codigo,
            "titulo": titulo,
            "color": color_hex,
            "cantidad": n_b,
            "pct": round((n_b / total_jug) * 100, 1) if total_jug else 0.0,
            "pot_total": round(sum(p[30] for p in bloque), 2) if n_b else 0.0,
            "pot_medio": round(sum(p[30] for p in bloque) / n_b, 2) if n_b else 0.0,
            "edad_media": round(sum(p[32]["edad"] for p in bloque) / n_b, 1) if n_b else 0.0,
            "disponibles": sum(1 for p in bloque if p[32]["disponible"]),
            "bajas": sum(1 for p in bloque if not p[32]["disponible"]),
        })

    mvp_player = max(lista, key=lambda p: p[30]) if lista else None
    pichichi_raw = max((p for p in lista if p[32]["gls"] > 0), key=lambda p: (p[32]["gls"], p[32]["ass"], p[30]), default=None)
    asistente_raw = max((p for p in lista if p[32]["ass"] > 0), key=lambda p: (p[32]["ass"], p[32]["kps"], p[30]), default=None)
    motor_raw = max((p for p in lista if p[32]["minutos"] > 0), key=lambda p: (p[32]["minutos"], p[32]["mom"], p[30]), default=None)

    liga = _obtener_contexto_liga(id_equipo, division_num)

    return {
        "estadio": ESTADIOS_LFV.get(id_equipo.lower(), ""),
        "liga": liga,
        "potencial_top16": potencial_top16,
        "top16_count": len(top16_jugs),
        "potencial_medio": potencial_medio,
        "salario_medio": salario_medio,
        "disponibles_count": disponibles_count,
        "bajas_count": bajas_count,
        "lesionados_count": lesionados_count,
        "sancionados_count": sancionados_count,
        "fit_medio": fit_medio,
        "sub23_count": sub23_count,
        "pct_sub23": pct_sub23,
        "radiografia_lineas": radiografia_lineas,
        "lideres": {
            "franquicia": _serializar_lider(mvp_player, id_equipo, f"{mvp_player[30]:.2f}", "Potencial") if mvp_player else None,
            "pichichi": _serializar_lider(pichichi_raw, id_equipo, pichichi_raw[32]["gls"], "Goles") if pichichi_raw else None,
            "asistente": _serializar_lider(asistente_raw, id_equipo, asistente_raw[32]["ass"], "Asist.") if asistente_raw else None,
            "motor": _serializar_lider(motor_raw, id_equipo, motor_raw[32]["minutos"], "Minutos") if motor_raw else None,
        },
    }

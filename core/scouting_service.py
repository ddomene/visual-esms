"""
core/scouting_service.py
========================
Motor de Inteligencia Deportiva y Scouting Avanzado (TransferLab Visual ESMS).
Provee:
1. Catálogo enriquecido con Overall Rating (OVR 0-100) y Métricas Hexagonales Radar.
2. Clasificación por Matriz Calidad vs Precio (4 Cuadrantes de Valor).
3. Motor de Similitud Táctica ("Player Lookalike Finder") con cálculo de ahorro salarial.
4. Radar de Jóvenes Promesas Sub-23 (Wonderkids).
5. APIs estructuradas para visualización interactiva (Scatter Plot, Radars, Listados).
"""

from __future__ import annotations
import math
from typing import Any
from core.comparator_service import construir_catalogo_jugadores_comparador

# ===================================================================
#  SISTEMA DE CACHÉ EN MEMORIA PARA SCOUTING / TRANSFERLAB (FASE 1)
# ===================================================================
_SCOUTING_CATALOGO_CACHE: list[dict[str, Any]] | None = None
_SCOUTING_DICT_BY_UID: dict[str, dict[str, Any]] | None = None
_SCOUTING_SELECTOR_CACHE: list[dict[str, Any]] | None = None
_SCOUTING_RESUMEN_CACHE: dict[str, Any] | None = None


def invalidar_cache_scouting() -> None:
    """
    Limpia la caché global de scouting en memoria para forzar la recarga
    de datos en la próxima consulta (útil tras actualizar fichajes o plantillas).
    """
    global _SCOUTING_CATALOGO_CACHE, _SCOUTING_DICT_BY_UID, _SCOUTING_SELECTOR_CACHE, _SCOUTING_RESUMEN_CACHE
    _SCOUTING_CATALOGO_CACHE = None
    _SCOUTING_DICT_BY_UID = None
    _SCOUTING_SELECTOR_CACHE = None
    _SCOUTING_RESUMEN_CACHE = None


def _obtener_catalogo_base_enriquecido(force_refresh: bool = False) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """
    Garantiza que el universo completo de jugadores esté cargado y enriquecido en memoria.
    Pasa de ~1.84s por lectura de disco a < 0.1ms en llamadas subsecuentes.
    """
    global _SCOUTING_CATALOGO_CACHE, _SCOUTING_DICT_BY_UID
    if _SCOUTING_CATALOGO_CACHE is None or force_refresh:
        raw_cat = construir_catalogo_jugadores_comparador(None)
        _SCOUTING_CATALOGO_CACHE = [enriquecer_jugador_scouting(p) for p in raw_cat]
        _SCOUTING_DICT_BY_UID = {}
        for p in _SCOUTING_CATALOGO_CACHE:
            _SCOUTING_DICT_BY_UID[p["uid"].lower()] = p
            _SCOUTING_DICT_BY_UID[p["name"].lower()] = p
            _SCOUTING_DICT_BY_UID[p["name_clean"].lower()] = p
    return _SCOUTING_CATALOGO_CACHE, _SCOUTING_DICT_BY_UID


def obtener_selector_scouting() -> list[dict[str, Any]]:
    """
    Retorna el listado ligero y ordenado de todos los jugadores para el buscador
    y selectores en cascada, sirviéndose de la caché en memoria.
    """
    global _SCOUTING_SELECTOR_CACHE
    if _SCOUTING_SELECTOR_CACHE is None:
        cat, _ = _obtener_catalogo_base_enriquecido()
        _SCOUTING_SELECTOR_CACHE = sorted(
            [
                {
                    "uid": p["uid"],
                    "name": p["name_clean"],
                    "equipo": p["equipo"],
                    "equipo_id": p["equipo_id"],
                    "division": int(p.get("division", 1)),
                    "pos": p["pos"],
                    "ovr": p["ovr"],
                    "salario_anual": p["salario_anual"],
            "valor_mercado": p.get("valor_mercado", 0.0),
                    "valor_mercado": p.get("valor_mercado", 0.0),
                    "oportunidad_titulo": p.get("oportunidad_titulo", ""),
                    "foto": p.get("foto", ""),
                    "escudo": p.get("escudo", ""),
                }
                for p in cat
            ],
            key=lambda x: (-x["ovr"], x["name"])
        )
    return _SCOUTING_SELECTOR_CACHE



def calcular_overall_rating(pos: str, st: int, tk: int, ps: int, sh: int) -> int:
    """
    Calcula una valoración global (OVR de 45 a 99) adaptada a cada rol táctico en ESMS.
    """
    p = (pos or "").upper()
    if p == "GK":
        raw = (st * 6.6) + (ps * 1.1) + (tk * 0.4) + (sh * 0.2)
    elif p in ("DF", "DM"):
        raw = (tk * 6.1) + (ps * 1.5) + (sh * 0.4) + (st * 0.2)
    elif p in ("MF", "AM"):
        raw = (ps * 4.9) + (tk * 1.8) + (sh * 1.5) + (st * 0.2)
    else:  # FW
        raw = (sh * 6.1) + (ps * 1.5) + (tk * 0.4) + (st * 0.2)

    score = round(max(45, min(99, raw * 0.95 + 10)))
    return score


def calcular_metricas_radar(p: dict[str, Any]) -> dict[str, int]:
    """
    Genera 6 métricas estandarizadas en escala 0-100 para el gráfico de radar hexagonal:
    - Remate (Sh)
    - Pase (Ps)
    - Defensa (Tk)
    - Portería (St)
    - Potencial (Proyección / Techo)
    - Físico (Fit + Factor de Juventud/Regularidad)
    """
    st = float(p.get("st", 1))
    tk = float(p.get("tk", 1))
    ps = float(p.get("ps", 1))
    sh = float(p.get("sh", 1))
    pot = float(p.get("potencial", 10.0))
    fit = float(p.get("fit", 100))
    age = float(p.get("age", 25))

    # Escalamiento armónico 0-100 con base en topes reales de liga (max st/tk: 12, ps/sh: 13, pot: 28.5)
    remate = min(100, max(15, round((sh / 13.0) * 85 + 15)))
    pase = min(100, max(15, round((ps / 13.0) * 85 + 15)))
    defensa = min(100, max(15, round((tk / 12.0) * 85 + 15)))
    porteria = min(100, max(10, round((st / 12.0) * 90 + 10)))
    potencial_norm = min(100, max(20, round((pot / 28.5) * 85 + 15)))

    # Físico: combina estado físico actual y ventana atlética por edad
    bonus_edad = max(0.0, (35.0 - age) * 1.2) if age <= 35 else -max(0.0, (age - 35.0) * 2.5)
    fisico = min(100, max(25, round(fit * 0.70 + bonus_edad + 10)))

    return {
        "remate": remate,
        "pase": pase,
        "defensa": defensa,
        "porteria": porteria,
        "potencial": potencial_norm,
        "fisico": fisico,
    }


def clasificar_cuadrante(ovr: int, salario_anual: float) -> tuple[str, str, str, str]:
    """
    Clasifica a un jugador en la Matriz Calidad vs Precio (4 Cuadrantes de Valor):
    - Gangas (Oro): OVR >= 70 y Salario <= 3.5 M€
    - Cracks (Azul): OVR >= 70 y Salario > 3.5 M€
    - Sobrepagados (Rojo): OVR < 70 y Salario > 3.5 M€
    - Fondo de Armario (Gris): OVR < 70 y Salario <= 3.5 M€

    Retorna: (clave, titulo, color_hex, descripcion)
    """
    if ovr >= 70:
        if salario_anual <= 3.5:
            return (
                "ganga",
                "Ganga / Chollo de Mercado",
                "#eab308",  # Amber/Gold
                "Alto rendimiento con impacto salarial muy eficiente (ROI excelente)."
            )
        else:
            return (
                "crack",
                "Crack Consolidado",
                "#3b82f6",  # Blue
                "Jugador franquicia con salario de superestrella acorde a su nivel."
            )
    else:
        if salario_anual > 3.5:
            return (
                "sobrepagado",
                "Riesgo Salarial / Sobrepagado",
                "#ef4444",  # Red
                "Salario elevado respecto a sus atributos base; candidato a venta o ajuste."
            )
        else:
            return (
                "rotacion",
                "Fondo de Armario / Rotación",
                "#94a3b8",  # Slate
                "Pieza de profundidad económica o canterano en proceso de consolidación."
            )


# ===================================================================
#  MOTOR DE VALOR DE MERCADO & TASACIÓN FINANCIERA (FASE 2)
# ===================================================================
def calcular_valor_mercado(
    ovr: int,
    age: int,
    potencial: float,
    pos: str,
    puntos_prog: int = 0,
    gls: int = 0,
    ass: int = 0,
    mvp: int = 0
) -> float:
    """
    Calcula el valor de mercado estimado (€ M€) de un futbolista en ESMS:
    1. Base exponencial por OVR (de 0.5 M€ a ~95 M€)
    2. Curva de edad (prima de futuro Sub-22 vs depreciación veteranía >31)
    3. Multiplicador de posición (FW/AM > MF/DM > DF > GK)
    4. Techo de potencial y progresión en cantera
    5. Bonus por rendimiento en goles, asistencias y MVPs
    """
    if ovr < 60:
        base = 0.5 + max(0, ovr - 45) * 0.15
    elif ovr < 70:
        base = 2.75 + (ovr - 60) * 0.7
    elif ovr < 80:
        base = 9.75 + (ovr - 70) * 1.8
    elif ovr < 90:
        base = 27.75 + (ovr - 80) * 3.5
    else:
        base = 62.75 + (ovr - 90) * 5.5

    # 2. Factor edad
    if age <= 19:
        f_edad = 1.35
    elif age <= 22:
        f_edad = 1.25
    elif age <= 25:
        f_edad = 1.15
    elif age <= 28:
        f_edad = 1.05
    elif age <= 30:
        f_edad = 0.95
    elif age <= 32:
        f_edad = 0.75
    elif age <= 34:
        f_edad = 0.55
    else:
        f_edad = 0.38

    # 3. Factor posición
    p = (pos or "").upper()
    if p in ("FW", "AM"):
        f_pos = 1.12
    elif p in ("MF", "DM"):
        f_pos = 1.00
    elif p == "DF":
        f_pos = 0.92
    else:  # GK
        f_pos = 0.82

    # 4. Factor potencial
    f_pot = 1.0
    if potencial > 22.0:
        f_pot = 1.18
    elif potencial > 18.0:
        f_pot = 1.10
    elif potencial > 15.0:
        f_pot = 1.04

    # 5. Bonus rendimiento
    bonus_perf = (gls * 0.3) + (ass * 0.25) + (mvp * 0.4) + (min(1000, puntos_prog) * 0.0015)

    val = (base * f_edad * f_pos * f_pot) + bonus_perf
    return round(max(0.3, min(220.0, val)), 1)


def clasificar_oportunidad_financiera(valor_mercado: float, salario_anual: float) -> tuple[str, str, str, str]:
    """
    Evalúa la relación entre Valor de Mercado (€) y Salario Anual (€) para determinar
    el retorno de inversión (ROI) y la oportunidad de mercado.
    Retorna: (clave, etiqueta, color_hex, icono_css)
    """
    ratio = valor_mercado / max(0.4, salario_anual)
    if ratio >= 8.5:
        return ("ganga", "Ganga de Mercado", "#10b981", "fa-gem")
    elif ratio >= 5.0:
        return ("inversion", "Inversión Rentable", "#3b82f6", "fa-arrow-trend-up")
    elif ratio >= 2.5:
        return ("justo", "Precio Justo", "#64748b", "fa-scale-balanced")
    else:
        return ("riesgo", "Sobrepagado / Riesgo", "#ef4444", "fa-triangle-exclamation")


def proyectar_techo_sub23(p: dict[str, Any]) -> dict[str, Any]:
    """
    Proyector de Techo Sub-23 (Peak OVR Forecaster).
    Modela la evolución biológica y deportiva de un futbolista joven:
    - Techo OVR proyectado a su plenitud (Peak OVR).
    - Proyección intermedia a 2 temporadas (OVR +2T).
    - Desglose proyectado de estadísticas clave (St, Tk, Ps, Sh).
    - Revalorización financiera estimada (+M€ y multiplicador ROI).
    - Índice de certeza del scouting y arquetipo de carrera.
    """
    edad = int(p.get("age", 25))
    ovr_actual = int(p.get("ovr", 60))
    pot = float(p.get("potencial", 10.0))
    pos = (p.get("pos") or "MF").upper()
    st = int(p.get("st", 1))
    tk = int(p.get("tk", 1))
    ps = int(p.get("ps", 1))
    sh = int(p.get("sh", 1))
    puntos_prog = int(p.get("puntos_progresion", 0))
    val_actual = float(p.get("valor_mercado", 1.0))

    if edad > 24:
        return {
            "es_elegible": False,
            "edad_actual": edad,
            "edad_prime": edad,
            "ovr_actual": ovr_actual,
            "ovr_techo": ovr_actual,
            "ovr_2t": ovr_actual,
            "delta_ovr_techo": 0,
            "delta_ovr_2t": 0,
            "stats_actual": {"st": st, "tk": tk, "ps": ps, "sh": sh},
            "stats_techo": {"st": st, "tk": tk, "ps": ps, "sh": sh},
            "stats_2t": {"st": st, "tk": tk, "ps": ps, "sh": sh},
            "valor_mercado_actual": val_actual,
            "valor_mercado_techo": val_actual,
            "plusvalia_estimada": 0.0,
            "roi_multiplicador": 1.0,
            "arquetipo": "Plenitud / Consolidado",
            "arquetipo_color": "#64748b",
            "certeza_scouting": "Perfil Cerrado",
            "certeza_pct": 100,
            "texto_analisis": "El futbolista ya se encuentra en su edad de máxima madurez deportiva."
        }

    # Factor de juventud
    if edad <= 18:
        factor_edad = 1.60
        edad_prime = 24
    elif edad <= 20:
        factor_edad = 1.35
        edad_prime = 24
    elif edad <= 22:
        factor_edad = 1.05
        edad_prime = 25
    elif edad <= 23:
        factor_edad = 0.75
        edad_prime = 25
    else:  # 24
        factor_edad = 0.40
        edad_prime = 25

    # Factor de potencial genético (normalizado 10 - 28.5)
    factor_pot = max(0.4, (pot - 8.0) / 14.0)

    # Factor de acumulación de progresión en cantera/minutos
    factor_cantera = min(1.8, max(0.0, puntos_prog / 1200.0))

    # Margen disponible hasta el techo técnico absoluto (99)
    margen_disponible = max(0, 99 - ovr_actual)

    if margen_disponible == 0:
        crecimiento_techo = 0
    else:
        crecimiento_raw = factor_edad * (factor_pot * 5.2 + factor_cantera * 1.4)
        crecimiento_techo = min(margen_disponible, max(1, round(crecimiento_raw)))

    # Crecimiento a 2 temporadas
    if crecimiento_techo <= 1:
        crecimiento_2t = crecimiento_techo
    elif crecimiento_techo <= 3:
        crecimiento_2t = max(1, crecimiento_techo - 1)
    else:
        crecimiento_2t = max(2, round(crecimiento_techo * 0.65))

    ovr_techo_estimado = min(99, ovr_actual + crecimiento_techo)
    ovr_2t_estimado = min(ovr_techo_estimado, ovr_actual + crecimiento_2t)

    # Distribuir subidas según rol
    st_t, tk_t, ps_t, sh_t = st, tk, ps, sh
    st_2, tk_2, ps_2, sh_2 = st, tk, ps, sh

    pts_stat_techo = max(1, round(crecimiento_techo / 2.2))
    pts_stat_2t = max(1, round(crecimiento_2t / 2.2)) if crecimiento_2t > 0 else 0

    if pos == "GK":
        st_t = min(13, st + pts_stat_techo)
        st_2 = min(st_t, st + pts_stat_2t)
    elif pos in ("DF", "DM"):
        tk_t = min(13, tk + pts_stat_techo)
        tk_2 = min(tk_t, tk + pts_stat_2t)
        if pts_stat_techo >= 2:
            ps_t = min(13, ps + 1)
        if pts_stat_2t >= 2:
            ps_2 = min(ps_t, ps + 1)
    elif pos in ("MF", "AM"):
        ps_t = min(13, ps + pts_stat_techo)
        ps_2 = min(ps_t, ps + pts_stat_2t)
        if pts_stat_techo >= 2:
            if pos == "AM":
                sh_t = min(13, sh + 1)
            else:
                tk_t = min(13, tk + 1)
        if pts_stat_2t >= 2:
            if pos == "AM":
                sh_2 = min(sh_t, sh + 1)
            else:
                tk_2 = min(tk_t, tk + 1)
    else:  # FW
        sh_t = min(13, sh + pts_stat_techo)
        sh_2 = min(sh_t, sh + pts_stat_2t)
        if pts_stat_techo >= 2:
            ps_t = min(13, ps + 1)
        if pts_stat_2t >= 2:
            ps_2 = min(ps_t, ps + 1)

    ovr_techo_recalc = calcular_overall_rating(pos, st_t, tk_t, ps_t, sh_t)
    ovr_2t_recalc = calcular_overall_rating(pos, st_2, tk_2, ps_2, sh_2)

    ovr_techo = max(ovr_actual, max(ovr_techo_estimado, ovr_techo_recalc))
    ovr_2t = min(ovr_techo, max(ovr_actual, max(ovr_2t_estimado, ovr_2t_recalc)))

    delta_techo = ovr_techo - ovr_actual
    delta_2t = ovr_2t - ovr_actual

    # Valor de mercado proyectado
    val_techo_calc = calcular_valor_mercado(
        ovr=ovr_techo,
        age=edad_prime,
        potencial=pot,
        pos=pos,
        puntos_prog=min(3000, puntos_prog + 1500),
        gls=int(p.get("goles", 0)) + 6,
        ass=int(p.get("asistencias", 0)) + 5,
        mvp=int(p.get("mvp", 0)) + 2,
    )
    val_techo = max(val_actual, val_techo_calc)
    plusvalia = round(max(0.0, val_techo - val_actual), 1)
    roi_mult = round(val_techo / max(0.5, val_actual), 1)

    # Arquetipo y Certeza
    if ovr_techo >= 90:
        arquetipo = "Generacional 👑"
        color_arquetipo = "#8b5cf6"
    elif ovr_techo >= 84:
        arquetipo = "Élite de Liga 🌟"
        color_arquetipo = "#3b82f6"
    elif ovr_techo >= 78:
        arquetipo = "Titular Consolidado 🛡️"
        color_arquetipo = "#10b981"
    else:
        arquetipo = "Especialista de Rotación 🔄"
        color_arquetipo = "#64748b"

    if edad <= 19 and pot >= 20.0:
        certeza = "Proyección Explosiva"
        certeza_pct = 88
    elif edad >= 22 and ovr_actual >= 78:
        certeza = "Alta Certeza"
        certeza_pct = 94
    elif puntos_prog >= 1000:
        certeza = "Sólida / En Maduración"
        certeza_pct = 82
    else:
        certeza = "Moderada (Requiere minutos)"
        certeza_pct = 74

    return {
        "es_elegible": True,
        "edad_actual": edad,
        "edad_prime": edad_prime,
        "ovr_actual": ovr_actual,
        "ovr_techo": ovr_techo,
        "ovr_2t": ovr_2t,
        "delta_ovr_techo": delta_techo,
        "delta_ovr_2t": delta_2t,
        "stats_actual": {"st": st, "tk": tk, "ps": ps, "sh": sh},
        "stats_techo": {"st": st_t, "tk": tk_t, "ps": ps_t, "sh": sh_t},
        "stats_2t": {"st": st_2, "tk": tk_2, "ps": ps_2, "sh": sh_2},
        "valor_mercado_actual": val_actual,
        "valor_mercado_techo": val_techo,
        "plusvalia_estimada": plusvalia,
        "roi_multiplicador": roi_mult,
        "arquetipo": arquetipo,
        "arquetipo_color": color_arquetipo,
        "certeza_scouting": certeza,
        "certeza_pct": certeza_pct,
        "texto_analisis": f"Proyección de +{delta_techo} puntos de OVR (+{plusvalia} M€ de plusvalía) hacia los {edad_prime} años."
    }


def obtener_proyeccion_jugador_scouting(uid_o_nombre: str) -> dict[str, Any]:
    """
    Retorna la ficha del jugador con su proyección completa de techo Sub-23.
    """
    cat, by_uid = _obtener_catalogo_base_enriquecido()
    uid_needle = (uid_o_nombre or "").strip().lower()
    target = by_uid.get(uid_needle)
    if not target:
        for p in cat:
            if uid_needle in p["uid"].lower() or uid_needle in p["name"].lower():
                target = p
                break

    if not target:
        return {"status": "error", "error": f"Jugador '{uid_o_nombre}' no encontrado."}

    proy = target.get("proyeccion") or proyectar_techo_sub23(target)
    return {
        "status": "ok",
        "jugador": target,
        "proyeccion": proy,
    }


def enriquecer_jugador_scouting(p: dict[str, Any]) -> dict[str, Any]:
    """
    Agrega al diccionario del jugador todas las métricas analíticas de TransferLab.
    """
    ovr = calcular_overall_rating(p["pos"], p["st"], p["tk"], p["ps"], p["sh"])
    radar = calcular_metricas_radar(p)
    salario_anual = float(p.get("salario_anual", 1.0))
    cuadrante_key, cuadrante_tit, cuadrante_col, cuadrante_desc = clasificar_cuadrante(ovr, salario_anual)

    # Ratio de eficiencia económica (puntos de rating por cada millón de salario anual)
    ratio_calidad_precio = round(ovr / max(0.4, salario_anual), 1)

    # Categoría juvenil si es sub-23
    edad = int(p.get("age", 25))
    es_sub23 = edad <= 23
    etiqueta_sub23 = None
    if es_sub23:
        puntos_ab = int(p.get("kab", 0)) + int(p.get("tab", 0)) + int(p.get("pab", 0)) + int(p.get("sab", 0))
        pot = float(p.get("potencial", 10.0))
        if pot >= 20.0 or ovr >= 85:
            etiqueta_sub23 = "Gema Mundial 💎"
        elif pot >= 16.5 or puntos_ab >= 1800:
            etiqueta_sub23 = "Wonderkid Oro ⭐"
        elif puntos_ab >= 1000:
            etiqueta_sub23 = "Promesa en Alza 🚀"
        else:
            etiqueta_sub23 = "Joven Proyecto 🌱"

    puntos_prog = int(p.get("kab", 0)) + int(p.get("tab", 0)) + int(p.get("pab", 0)) + int(p.get("sab", 0))
    valor_mercado = calcular_valor_mercado(
        ovr=ovr,
        age=edad,
        potencial=float(p.get("potencial", 10.0)),
        pos=p["pos"],
        puntos_prog=puntos_prog,
        gls=int(p.get("goles", p.get("gls", 0))),
        ass=int(p.get("asistencias", p.get("ass", 0))),
        mvp=int(p.get("mvp", p.get("mom", 0))),
    )
    oport_key, oport_tit, oport_col, oport_ico = clasificar_oportunidad_financiera(valor_mercado, salario_anual)

    item = dict(p)
    item["ovr"] = ovr
    item["radar"] = radar
    item["cuadrante"] = cuadrante_key
    item["cuadrante_titulo"] = cuadrante_tit
    item["cuadrante_color"] = cuadrante_col
    item["cuadrante_desc"] = cuadrante_desc
    item["ratio_calidad_precio"] = ratio_calidad_precio
    item["es_sub23"] = es_sub23
    item["etiqueta_sub23"] = etiqueta_sub23
    item["puntos_progresion"] = puntos_prog
    item["valor_mercado"] = valor_mercado
    item["oportunidad_clave"] = oport_key
    item["oportunidad_titulo"] = oport_tit
    item["oportunidad_color"] = oport_col
    item["oportunidad_icono"] = oport_ico
    item["proyeccion"] = proyectar_techo_sub23(item)
    return item


def obtener_catalogo_scouting(
    division: str | None = None,
    posicion: str | None = None,
    cuadrante: str | None = None,
    buscar: str | None = None
) -> list[dict[str, Any]]:
    """
    Retorna el catálogo completo de jugadores enriquecido con filtros opcionales.
    Utiliza la caché en memoria para una respuesta instantánea (< 1ms).
    """
    cat, _ = _obtener_catalogo_base_enriquecido()

    div_f = (division or "").strip().lower()
    pos_f = (posicion or "").strip().upper()
    cuad_f = (cuadrante or "").strip().lower()
    busq_f = (buscar or "").strip().lower()

    if not div_f and not pos_f and not cuad_f and not busq_f:
        return list(cat)

    resultado = []
    for p in cat:
        # Filtro división
        if div_f and div_f not in ("todas", "all"):
            p_div = str(p.get("division", "")).lower()
            if div_f == "primera" and "primera" not in p_div and "1" not in p_div:
                continue
            if div_f == "segunda" and "segunda" not in p_div and "2" not in p_div:
                continue

        # Filtro posición
        if pos_f and pos_f not in ("TODAS", "ALL"):
            if pos_f == "DEF" and p.get("pos") not in ("DF", "DM"):
                continue
            elif pos_f == "MED" and p.get("pos") not in ("MF", "AM"):
                continue
            elif pos_f not in ("DEF", "MED") and p.get("pos") != pos_f:
                continue

        # Filtro texto de búsqueda
        if busq_f:
            nombre = str(p.get("name", "")).lower()
            nombre_c = str(p.get("name_clean", "")).lower()
            equipo = str(p.get("equipo", "")).lower()
            if busq_f not in nombre and busq_f not in nombre_c and busq_f not in equipo:
                continue

        # Filtro cuadrante
        if cuad_f and cuad_f not in ("todos", "all"):
            if p["cuadrante"] != cuad_f:
                continue

        resultado.append(p)

    return resultado


def obtener_resumen_scouting() -> dict[str, Any]:
    """
    Genera KPIs globales del mercado para el dashboard de TransferLab:
    - Total de jugadores analizados
    - Conteo por cuadrante (Gangas, Cracks, Sobrepagados, Rotación)
    - Total de jóvenes promesas Sub-23
    - Salario anual promedio y OVR promedio
    - Top 5 mejores gangas
    - Top 5 mayores sobrecostes salariales
    """
    global _SCOUTING_RESUMEN_CACHE
    if _SCOUTING_RESUMEN_CACHE is not None:
        return _SCOUTING_RESUMEN_CACHE

    catalogo, _ = _obtener_catalogo_base_enriquecido()
    total = len(catalogo)
    if total == 0:
        return {}

    salario_medio = round(sum(p["salario_anual"] for p in catalogo) / total, 2)
    ovr_medio = round(sum(p["ovr"] for p in catalogo) / total, 1)

    gangas = [p for p in catalogo if p["cuadrante"] == "ganga"]
    cracks = [p for p in catalogo if p["cuadrante"] == "crack"]
    sobrepagados = [p for p in catalogo if p["cuadrante"] == "sobrepagado"]
    rotacion = [p for p in catalogo if p["cuadrante"] == "rotacion"]
    sub23 = [p for p in catalogo if p["es_sub23"]]

    # Top gangas ordenadas por ratio calidad/precio descendente
    top_gangas = sorted(gangas, key=lambda x: (-x["ratio_calidad_precio"], -x["ovr"]))[:6]

    # Top sobrecostes ordenados por menor ratio calidad/precio
    top_sobrepagados = sorted(sobrepagados, key=lambda x: (x["ratio_calidad_precio"], -x["salario_anual"]))[:6]

    # Top wonderkids ordenados por potencial y progresión
    top_wonderkids = sorted(sub23, key=lambda x: (-x["potencial"], -x["puntos_progresion"]))[:6]

    sub23_con_proy = [p for p in sub23 if p.get("proyeccion") and p["proyeccion"].get("es_elegible")]
    if sub23_con_proy:
        wk_crec_medio = round(sum(p["proyeccion"]["delta_ovr_techo"] for p in sub23_con_proy) / len(sub23_con_proy), 1)
        wk_plusv_total = round(sum(p["proyeccion"]["plusvalia_estimada"] for p in sub23_con_proy), 1)
        wk_top_proy = max(sub23_con_proy, key=lambda x: (x["proyeccion"]["delta_ovr_techo"], x["potencial"]))
    else:
        wk_crec_medio = 0.0
        wk_plusv_total = 0.0
        wk_top_proy = None

    valor_mercado_total = round(sum(p.get("valor_mercado", 0.0) for p in catalogo), 1)
    valor_mercado_medio = round(valor_mercado_total / total, 1)
    top_valiosos = sorted(catalogo, key=lambda x: -x.get("valor_mercado", 0.0))[:6]

    _SCOUTING_RESUMEN_CACHE = {
        "total_jugadores": total,
        "salario_medio": salario_medio,
        "ovr_medio": ovr_medio,
        "conteo_gangas": len(gangas),
        "conteo_cracks": len(cracks),
        "conteo_sobrepagados": len(sobrepagados),
        "conteo_rotacion": len(rotacion),
        "total_sub23": len(sub23),
        "valor_mercado_total": valor_mercado_total,
        "valor_mercado_medio": valor_mercado_medio,
        "top_valiosos": top_valiosos,
        "top_gangas": top_gangas,
        "top_sobrepagados": top_sobrepagados,
        "top_wonderkids": top_wonderkids,
        "wonderkids_crecimiento_medio": wk_crec_medio,
        "wonderkids_plusvalia_total": wk_plusv_total,
        "wonderkids_top_proyeccion": wk_top_proy,
    }
    return _SCOUTING_RESUMEN_CACHE


def obtener_datos_scatter(
    division: str | None = None,
    posicion: str | None = None
) -> list[dict[str, Any]]:
    """
    Prepara una carga de datos optimizada y ligera para renderizar el Scatter Plot Canvas/SVG:
    (x: salario_anual en M€, y: ovr 45-99).
    """
    catalogo = obtener_catalogo_scouting(division=division, posicion=posicion)
    puntos = []
    for p in catalogo:
        puntos.append({
            "uid": p["uid"],
            "name": p["name_clean"],
            "equipo": p["equipo"],
            "equipo_id": p["equipo_id"],
            "escudo": p.get("escudo", ""),
            "pos": p["pos"],
            "edad": p["age"],
            "salario_anual": p["salario_anual"],
            "valor_mercado": p.get("valor_mercado", 0.0),
            "oportunidad_titulo": p.get("oportunidad_titulo", ""),
            "ovr": p["ovr"],
            "cuadrante": p["cuadrante"],
            "color": p["cuadrante_color"],
            "ratio": p["ratio_calidad_precio"],
        })
    return puntos


def obtener_wonderkids_scouting(
    limite: int = 40,
    division: str | None = None,
    posicion: str | None = None
) -> list[dict[str, Any]]:
    """
    Retorna la lista de mejores perlas Sub-23 ordenada por potencial y puntos de cantera.
    """
    catalogo = obtener_catalogo_scouting(division=division, posicion=posicion)
    sub23 = [p for p in catalogo if p["es_sub23"]]
    sub23.sort(key=lambda x: (-x["potencial"], -x["puntos_progresion"], x["age"]))
    return sub23[:limite]


def buscar_clones_scouting(
    uid_o_nombre: str,
    limite: int = 6,
    solo_mas_baratos: bool = False,
    solo_mas_jovenes: bool = False,
    max_salario: float | None = None,
    division_filtro: str | None = None,
) -> dict[str, Any]:
    """
    Motor de similitud táctica y clonación estadística para Scouting.
    Compara al jugador objetivo frente al universo de la liga y calcula similitud,
    ahorro salarial anual proyectado, diferencias de edad y compatibilidad táctica.
    """
    catalogo, by_uid = _obtener_catalogo_base_enriquecido()
    uid_needle = (uid_o_nombre or "").strip().lower()
    target = by_uid.get(uid_needle)

    if not target:
        for p in catalogo:
            if uid_needle in p["uid"].lower() or uid_needle in p["name"].lower():
                target = p
                break

    if not target:
        return {
            "status": "error",
            "error": f"Jugador '{uid_o_nombre}' no encontrado.",
            "target": None,
            "clones": [],
        }

    pos_target = target["pos"]

    # Posiciones compatibles tácticamente
    if pos_target == "GK":
        pos_compatibles = {"GK"}
    elif pos_target in ("DF", "DM"):
        pos_compatibles = {"DF", "DM"}
    elif pos_target in ("MF", "AM"):
        pos_compatibles = {"MF", "AM", "DM"}
    else:  # FW
        pos_compatibles = {"FW", "AM"}

    candidatos = [
        p for p in catalogo
        if p["uid"] != target["uid"] and p["pos"] in pos_compatibles
    ]

    # Filtros adicionales
    if solo_mas_baratos:
        candidatos = [p for p in candidatos if p["salario_anual"] < target["salario_anual"]]
    if solo_mas_jovenes:
        candidatos = [p for p in candidatos if p["age"] < target["age"]]
    if max_salario is not None and max_salario > 0:
        candidatos = [p for p in candidatos if p["salario_anual"] <= max_salario]
    if division_filtro and division_filtro.lower() not in ("todas", "all"):
        candidatos = [
            p for p in candidatos
            if division_filtro.lower() in str(p.get("division", "")).lower()
        ]

    def _vector_perfil(p: dict) -> list[float]:
        if pos_target == "GK":
            return [
                p["st"] / 12.0 * 3.5,
                p["potencial"] / 28.5 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                p["fit"] / 100.0 * 1.0,
                (p.get("sav", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.5,
            ]
        elif pos_target in ("DF", "DM"):
            return [
                p["tk"] / 12.0 * 3.2,
                p["ps"] / 13.0 * 1.6,
                p["st"] / 12.0 * 0.4,
                p["sh"] / 13.0 * 0.3,
                p["potencial"] / 28.5 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                (p.get("ktk", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.2,
            ]
        elif pos_target in ("MF", "AM"):
            return [
                p["ps"] / 13.0 * 3.2,
                p["tk"] / 12.0 * 1.5,
                p["sh"] / 13.0 * 1.5,
                p["potencial"] / 28.5 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                (p.get("kps", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.2,
                (p.get("contribucion", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.2,
            ]
        else:  # FW
            return [
                p["sh"] / 13.0 * 3.5,
                p["ps"] / 13.0 * 1.5,
                p["tk"] / 12.0 * 0.4,
                p["potencial"] / 28.5 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                (p.get("goles", 0) / max(1, p.get("minutos", 90))) * 90.0 * 2.0,
                (p.get("tiros", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.0,
            ]

    v_target = _vector_perfil(target)
    norm_target = math.sqrt(sum(x * x for x in v_target))

    scored = []
    for cand in candidatos:
        v_cand = _vector_perfil(cand)
        norm_cand = math.sqrt(sum(x * x for x in v_cand))

        dot = sum(a * b for a, b in zip(v_target, v_cand))
        cos_sim = (dot / (norm_target * norm_cand)) if (norm_target > 0 and norm_cand > 0) else 0.0

        dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(v_target, v_cand)) / len(v_target))
        dist_sim = max(0.0, 1.0 - dist * 1.25)

        sim_pct = round((cos_sim * 0.65 + dist_sim * 0.35) * 100.0, 1)
        sim_pct = max(10.0, min(99.9, sim_pct))

        diff_salario_anual = round(target["salario_anual"] - cand["salario_anual"], 2)
        diff_edad = target["age"] - cand["age"]

        if sim_pct >= 90.0:
            etiqueta = "Clon Directo"
            color_etiqueta = "#10b981"  # Emerald
            icono_etiqueta = "bi-copy"
        elif diff_salario_anual >= 1.5:
            etiqueta = "Alternativa Low-Cost"
            color_etiqueta = "#f59e0b"  # Amber
            icono_etiqueta = "bi-piggy-bank"
        elif cand["es_sub23"] and diff_edad >= 3:
            etiqueta = "Gema Joven de Futuro"
            color_etiqueta = "#8b5cf6"  # Purple
            icono_etiqueta = "bi-stars"
        else:
            etiqueta = "Sustituto Táctico"
            color_etiqueta = "#3b82f6"  # Blue
            icono_etiqueta = "bi-shuffle"

        scored.append({
            "uid": cand["uid"],
            "name": cand["name"],
            "name_clean": cand["name_clean"],
            "equipo_id": cand["equipo_id"],
            "equipo": cand["equipo"],
            "division": cand.get("division", "Primera"),
            "color_club": cand.get("color_club", "#1e293b"),
            "escudo": cand.get("escudo", ""),
            "foto": cand.get("foto", ""),
            "pos": cand["pos"],
            "pos_larga": cand.get("pos_larga", cand["pos"]),
            "age": cand["age"],
            "nat": cand.get("nat", ""),
            "flag": cand.get("flag", "🇪🇸"),
            "st": cand["st"],
            "tk": cand["tk"],
            "ps": cand["ps"],
            "sh": cand["sh"],
            "ovr": cand["ovr"],
            "radar": cand["radar"],
            "fit": cand["fit"],
            "potencial": cand["potencial"],
            "salario_anual": cand["salario_anual"],
            "valor_mercado": cand.get("valor_mercado", 0.0),
            "oportunidad_titulo": cand.get("oportunidad_titulo", ""),
            "oportunidad_color": cand.get("oportunidad_color", "#64748b"),
            "oportunidad_icono": cand.get("oportunidad_icono", "fa-scale-balanced"),
            "cuadrante": cand["cuadrante"],
            "cuadrante_titulo": cand["cuadrante_titulo"],
            "cuadrante_color": cand["cuadrante_color"],
            "similitud": sim_pct,
            "etiqueta": etiqueta,
            "color_etiqueta": color_etiqueta,
            "icono_etiqueta": icono_etiqueta,
            "ahorro_salario": diff_salario_anual,
            "diferencia_edad": diff_edad,
            "goles": cand.get("goles", 0),
            "asistencias": cand.get("asistencias", 0),
            "minutos": cand.get("minutos", 0),
        })

    scored.sort(key=lambda x: -x["similitud"])

    return {
        "status": "ok",
        "target": target,
        "clones": scored[:limite],
        "total_candidatos": len(candidatos),
    }


def obtener_ficha_jugador_scouting(uid_o_nombre: str) -> dict[str, Any] | None:
    """
    Retorna la ficha técnica completa de scouting de un jugador específico.
    Utiliza acceso directo O(1) vía diccionario indexado por UID.
    """
    catalogo, by_uid = _obtener_catalogo_base_enriquecido()
    uid_needle = (uid_o_nombre or "").strip().lower()

    if uid_needle in by_uid:
        return by_uid[uid_needle]

    for p in catalogo:
        if uid_needle in p["uid"].lower() or uid_needle in p["name"].lower():
            return p

    return None



def buscar_talentos_parametrico(
    min_st: int = 1,
    min_tk: int = 1,
    min_ps: int = 1,
    min_sh: int = 1,
    min_ovr: int = 45,
    max_edad: int = 45,
    max_salario: float | None = None,
    max_valor_mercado: float | None = None,
    min_potencial: float = 0.0,
    min_fit: int = 0,
    posicion: str | None = None,
    division: str | None = None,
    cuadrante: str | None = None,
    orden_por: str = "ovr",
    orden_dir: str = "desc",
    limite: int = 60,
) -> dict[str, Any]:
    """
    Motor de Búsqueda Paramétrica Multicriterio (Scout Pro Search).
    Filtra en memoria los 721 futbolistas de la liga por atributos mínimos (St, Tk, Ps, Sh),
    edad máxima, salario tope, valor de mercado, potencial y cuadrante en < 1ms.
    """
    cat, _ = _obtener_catalogo_base_enriquecido()

    div_f = (division or "").strip().lower()
    pos_f = (posicion or "").strip().upper()
    cuad_f = (cuadrante or "").strip().lower()

    filtrados = []
    for p in cat:
        # Atributos base
        if p.get("st", 0) < min_st:
            continue
        if p.get("tk", 0) < min_tk:
            continue
        if p.get("ps", 0) < min_ps:
            continue
        if p.get("sh", 0) < min_sh:
            continue
        if p.get("ovr", 0) < min_ovr:
            continue
        if p.get("age", 25) > max_edad:
            continue
        if p.get("potencial", 0.0) < min_potencial:
            continue
        if p.get("fit", 100) < min_fit:
            continue

        if max_salario is not None and max_salario > 0:
            if p.get("salario_anual", 0.0) > max_salario:
                continue

        if max_valor_mercado is not None and max_valor_mercado > 0:
            if p.get("valor_mercado", 0.0) > max_valor_mercado:
                continue

        # Posición
        if pos_f and pos_f not in ("TODAS", "ALL"):
            if pos_f == "DEF" and p.get("pos") not in ("DF", "DM"):
                continue
            elif pos_f == "MED" and p.get("pos") not in ("MF", "AM"):
                continue
            elif pos_f not in ("DEF", "MED") and p.get("pos") != pos_f:
                continue

        # División
        if div_f and div_f not in ("todas", "all"):
            p_div = str(p.get("division", "")).lower()
            if div_f == "primera" and "primera" not in p_div and "1" not in p_div:
                continue
            if div_f == "segunda" and "segunda" not in p_div and "2" not in p_div:
                continue

        # Cuadrante / Oportunidad
        if cuad_f and cuad_f not in ("todos", "all"):
            if p.get("cuadrante") != cuad_f and p.get("oportunidad_clave") != cuad_f:
                continue

        filtrados.append(p)

    # Ordenación
    reverse = (orden_dir.lower() != "asc")
    key_field = orden_por.lower()
    valid_keys = {
        "ovr": "ovr",
        "valor_mercado": "valor_mercado",
        "salario": "salario_anual",
        "salario_anual": "salario_anual",
        "ratio": "ratio_calidad_precio",
        "ratio_calidad_precio": "ratio_calidad_precio",
        "potencial": "potencial",
        "age": "age",
        "edad": "age",
        "sh": "sh",
        "tk": "tk",
        "ps": "ps",
        "st": "st",
        "fit": "fit"
    }
    field_to_sort = valid_keys.get(key_field, "ovr")
    filtrados.sort(key=lambda x: x.get(field_to_sort, 0), reverse=reverse)

    return {
        "status": "ok",
        "total": len(filtrados),
        "total_universo": len(cat),
        "jugadores": filtrados[:limite]
    }


def comparar_jugadores_h2h(uid_a: str, uid_b: str) -> dict[str, Any]:
    """
    Comparador Cara a Cara Dinámico (Head-to-Head Player Comparator).
    Enfrenta directamente a dos futbolistas de la liga en memoria (< 0.1 ms):
    - Fichas completas enriquecidas de Jugador A y Jugador B.
    - Radars de 6 ejes con compatibilidad de superposición.
    - Matriz de deltas técnicos, económicos y generacionales.
    - Veredicto sintético (Ganador Deportivo, Ganador Económico, Ventaja Futuro, Dictamen Global).
    """
    cat, by_uid = _obtener_catalogo_base_enriquecido()

    def _resolver_jugador(ref: str) -> dict[str, Any] | None:
        if not ref:
            return None
        key = ref.strip().lower()
        if key in by_uid:
            return by_uid[key]
        for p in cat:
            if key == p["uid"].lower() or key == p["name"].lower():
                return p
        for p in cat:
            if key in p["uid"].lower() or key in p["name"].lower():
                return p
        return None

    p_a = _resolver_jugador(uid_a)
    p_b = _resolver_jugador(uid_b)

    if not p_a:
        p_a = cat[0] if cat else None
    if not p_b:
        p_b = cat[1] if len(cat) > 1 else p_a

    if not p_a or not p_b:
        return {"status": "error", "error": "No se encontraron futbolistas para comparar."}

    # Deltas (Jugador A - Jugador B)
    d_ovr = p_a["ovr"] - p_b["ovr"]
    d_st = p_a["st"] - p_b["st"]
    d_tk = p_a["tk"] - p_b["tk"]
    d_ps = p_a["ps"] - p_b["ps"]
    d_sh = p_a["sh"] - p_b["sh"]
    d_age = p_a["age"] - p_b["age"]
    d_sal = round(p_a["salario_anual"] - p_b["salario_anual"], 2)
    d_val = round(p_a.get("valor_mercado", 0.0) - p_b.get("valor_mercado", 0.0), 1)
    d_pot = round(p_a.get("potencial", 10.0) - p_b.get("potencial", 10.0), 2)
    d_roi = round(p_a.get("ratio_calidad_precio", 0.0) - p_b.get("ratio_calidad_precio", 0.0), 1)

    # Veredicto Deportivo
    if d_ovr > 2:
        gan_dep = p_a["name_clean"]
        desc_dep = f"Superioridad de +{d_ovr} puntos de media global (OVR {p_a['ovr']} vs {p_b['ovr']})."
        color_dep = "#4f46e5"
        icono_dep = "fa-trophy"
    elif d_ovr < -2:
        gan_dep = p_b["name_clean"]
        desc_dep = f"Superioridad de +{abs(d_ovr)} puntos de media global (OVR {p_b['ovr']} vs {p_a['ovr']})."
        color_dep = "#059669"
        icono_dep = "fa-trophy"
    else:
        gan_dep = "Empate Técnico"
        desc_dep = f"Nivel futbolístico sumamente equilibrado (OVR {p_a['ovr']} vs {p_b['ovr']})."
        color_dep = "#64748b"
        icono_dep = "fa-scale-balanced"

    # Veredicto Económico
    if d_roi > 2.0:
        gan_eco = p_a["name_clean"]
        desc_eco = f"Mayor eficiencia de inversión ({p_a['ratio_calidad_precio']} vs {p_b['ratio_calidad_precio']} pts/M€)."
        color_eco = "#4f46e5"
    elif d_roi < -2.0:
        gan_eco = p_b["name_clean"]
        desc_eco = f"Mayor eficiencia de inversión ({p_b['ratio_calidad_precio']} vs {p_a['ratio_calidad_precio']} pts/M€)."
        color_eco = "#059669"
    elif d_sal < 0:
        gan_eco = p_a["name_clean"]
        desc_eco = f"Ahorro salarial de {abs(d_sal):.2f} M€/año para la plantilla."
        color_eco = "#4f46e5"
    elif d_sal > 0:
        gan_eco = p_b["name_clean"]
        desc_eco = f"Ahorro salarial de {d_sal:.2f} M€/año para la plantilla."
        color_eco = "#059669"
    else:
        gan_eco = "Mismo Coste"
        desc_eco = "Ambos futbolistas tienen exactamente el mismo impacto salarial."
        color_eco = "#64748b"

    # Veredicto Generacional
    if p_a.get("es_sub23") and not p_b.get("es_sub23"):
        gan_gen = p_a["name_clean"]
        desc_gen = f"Perfil Sub-23 con amplio margen de progresión ({p_a['age']}a vs {p_b['age']}a)."
        color_gen = "#7c3aed"
    elif p_b.get("es_sub23") and not p_a.get("es_sub23"):
        gan_gen = p_b["name_clean"]
        desc_gen = f"Perfil Sub-23 con amplio margen de progresión ({p_b['age']}a vs {p_a['age']}a)."
        color_gen = "#7c3aed"
    elif d_age <= -3:
        gan_gen = p_a["name_clean"]
        desc_gen = f"{abs(d_age)} años más joven con mayor vida útil restante."
        color_gen = "#4f46e5"
    elif d_age >= 3:
        gan_gen = p_b["name_clean"]
        desc_gen = f"{d_age} años más joven con mayor vida útil restante."
        color_gen = "#059669"
    else:
        gan_gen = "Maduración Equivalente"
        desc_gen = f"Edades muy similares ({p_a['age']}a vs {p_b['age']}a)."
        color_gen = "#64748b"

    # Dictamen Ejecutivo del Scout
    if gan_dep == gan_eco and gan_dep != "Empate Técnico":
        dictamen = f"{gan_dep} domina claramente tanto en el apartado futbolístico como en rentabilidad económica."
    elif gan_dep != "Empate Técnico" and gan_eco != "Mismo Coste":
        dictamen = f"{gan_dep} ofrece mayor rendimiento deportivo sobre el campo, pero {gan_eco} representa una operación económica más ventajosa."
    else:
        dictamen = f"Duelo muy disputado: la elección dependerá de las prioridades tácticas inmediatas del entrenador."

    return {
        "status": "ok",
        "jugador_a": p_a,
        "jugador_b": p_b,
        "deltas": {
            "ovr": d_ovr,
            "st": d_st,
            "tk": d_tk,
            "ps": d_ps,
            "sh": d_sh,
            "age": d_age,
            "salario": d_sal,
            "valor_mercado": d_val,
            "potencial": d_pot,
            "ratio_roi": d_roi,
        },
        "veredicto": {
            "ganador_deportivo": gan_dep,
            "desc_deportivo": desc_dep,
            "color_deportivo": color_dep,
            "icono_deportivo": icono_dep,
            "ganador_financiero": gan_eco,
            "desc_financiero": desc_eco,
            "color_financiero": color_eco,
            "ganador_generacional": gan_gen,
            "desc_generacional": desc_gen,
            "color_generacional": color_gen,
            "dictamen_scout": dictamen,
        }
    }

"""
core/fairplay_service.py
=============================================================================
Servicio de Auditoría de Fair Play Financiero, Salud Económica y Previsiones
de Cierre de Ejercicio para los 32 clubes de la Visual ESMS.

Calcula:
1. Tesorería real en caja desde presupuestos/<equipo>.txt.
2. Ingresos deportivos previstos por Liga y Copas (Copa del Rey / Regional y Federación).
3. Compromisos de masa salarial (semestral y anual).
4. Saldo neto proyectado a cierre de temporada (Superávit / Déficit).
5. Ratio FFP (Masa Salarial / Ingresos Operativos Disponibles).
6. Rating crediticio y de solvencia (AAA, AA, A, BBB, BB, B, D).
7. Eficiencia económica: Coste en millones por punto conseguido en Liga (Moneyball).
8. Simulador 'What-If' interactivo para proyectar escenarios de mercado y rondas coperas.
=============================================================================
"""

import os
import re
from pathlib import Path
from core.season_service import season_path
from core.finance_service import (
    cargar_presupuesto_equipo,
    premio_liga,
    premio_copa,
    salario_jugador,
    cargar_rangos,
    TABLA_FEDERACION,
    TABLA_REY,
    TABLA_REGIONAL,
    TABLA_PRIMERA,
    TABLA_SEGUNDA
)
from core.proyector_liga_service import obtener_clasificacion_actual
from core.player_service import cargar_jugadores
from core.league_service import potencial_jugador
from core.constants import equipos_liga, traducir_equipos


def _get_roster_path(equipo_id: str) -> Path | None:
    """Busca el archivo de plantilla más reciente del equipo en competiciones."""
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return archivos[0]


def calcular_rating_financiero(saldo_proyectado: float, ratio_ffp: float) -> tuple[str, str, str, str]:
    """
    Determina el Rating Crediticio y de Salud Financiera según el saldo proyectado y ratio FFP.
    Retorna: (rating, etiqueta, color_hex, descripcion)
    """
    if saldo_proyectado < 0:
        return (
            "D",
            "Quiebra / Insolvencia",
            "#ef4444",
            "Déficit proyectado al cierre de temporada. El club entrará en números rojos sin ventas urgentes."
        )
    elif ratio_ffp < 35.0:
        return (
            "AAA",
            "Solvencia Excepcional",
            "#10b981",
            "Salud financiera de élite. Gran solvencia y margen presupuestario para acometer fichajes de primer nivel."
        )
    elif ratio_ffp < 50.0:
        return (
            "AA",
            "Muy Saludable",
            "#059669",
            "Excelente gestión presupuestaria con superávit holgado y nóminas completamente garantizadas."
        )
    elif ratio_ffp < 65.0:
        return (
            "A",
            "Solvente / Equilibrado",
            "#0284c7",
            "Estructura financiera equilibrada dentro de los parámetros recomendados por la federación."
        )
    elif ratio_ffp < 80.0:
        return (
            "BBB",
            "Aceptable / Vigilancia",
            "#f59e0b",
            "Presupuesto ajustado. Las fichas absorben gran parte de los recursos; poco margen para contratiempos."
        )
    elif ratio_ffp < 95.0:
        return (
            "BB",
            "Tensión Financiera",
            "#f97316",
            "Riesgo de desvío presupuestario ante una eliminación copera temprana o caída en la tabla de liga."
        )
    else:
        return (
            "B",
            "Límite Salarial Excedido",
            "#dc2626",
            "Masa salarial crítica rozando el total de recursos operativos. Se exige contención de gasto inmediata."
        )


def detectar_rondas_copa_club(club_id: str, div: int = 1) -> tuple[str, str, str]:
    """
    Escanea las carpetas de torneos de copa para identificar la participación y
    la ronda máxima alcanzada por el club.
    Retorna: (tipo_copa, ronda_copa, ronda_fede)
    """
    fede_path = season_path("competiciones/Federacion")
    ronda_fede = "Cuartos"
    if fede_path.exists():
        for r, nombre_ronda in [
            ("Final", "Finalista"),
            ("Semifinales", "Semifinales"),
            ("Cuartos", "Cuartos"),
            ("Octavos", "Octavos"),
            ("Previa", "1ª ronda")
        ]:
            r_dir = fede_path / r
            if r_dir.exists():
                try:
                    files = os.listdir(r_dir)
                    if any(f.startswith(f"{club_id}_") or f.endswith(f"_{club_id}.txt") or f == f"{club_id}.txt" for f in files):
                        ronda_fede = nombre_ronda
                        break
                except Exception:
                    pass

    tipo_copa = "rey" if div == 1 else "regional"
    rey_path = season_path("competiciones/Rey")
    reg_path = season_path("competiciones/Regional")
    ronda_copa = "Octavos"

    in_rey = False
    if rey_path.exists():
        for r, nombre_ronda in [
            ("Final", "Finalista"),
            ("Semifinales", "Semifinales"),
            ("Cuartos", "Cuartos"),
            ("Octavos", "Octavos")
        ]:
            r_dir = rey_path / r
            if r_dir.exists():
                try:
                    files = os.listdir(r_dir)
                    if any(f.startswith(f"{club_id}_") or f.endswith(f"_{club_id}.txt") or f == f"{club_id}.txt" for f in files):
                        in_rey = True
                        tipo_copa = "rey"
                        ronda_copa = nombre_ronda
                        break
                except Exception:
                    pass

    if not in_rey and reg_path.exists():
        tipo_copa = "regional"
        for r, nombre_ronda in [
            ("Final", "Finalista"),
            ("Semifinales", "Semifinales"),
            ("Cuartos", "Cuartos"),
            ("Octavos", "Octavos")
        ]:
            r_dir = reg_path / r
            if r_dir.exists():
                try:
                    files = os.listdir(r_dir)
                    if any(f.startswith(f"{club_id}_") or f.endswith(f"_{club_id}.txt") or f == f"{club_id}.txt" for f in files):
                        ronda_copa = nombre_ronda
                        break
                except Exception:
                    pass

    return tipo_copa, ronda_copa, ronda_fede


def obtener_detalle_plantilla_salarios(club_id: str) -> dict:
    """
    Carga la plantilla activa del club y desglosa sus salarios, contratos y jugadores clave.
    """
    ruta = _get_roster_path(club_id)
    if not ruta:
        return {
            "jugadores": [],
            "total_semestre": 0.0,
            "total_anual": 0.0,
            "salario_medio": 0.0,
            "num_primaria": 0,
            "num_secundaria": 0,
            "top_3": [],
            "estrella": None
        }

    jugadores_raw = cargar_jugadores(ruta)
    lista = []
    total_semestre = 0.0
    num_primaria = 0
    num_secundaria = 0

    for j in jugadores_raw:
        try:
            st, tk, ps, sh = int(j[3]), int(j[4]), int(j[5]), int(j[6])
            sueldo, media, secundario, col = salario_jugador(st, tk, ps, sh)
            pot = potencial_jugador(st, tk, ps, sh)
            sueldo = round(sueldo, 2)
            total_semestre += sueldo
            if col == 1:
                num_secundaria += 1
            else:
                num_primaria += 1

            lista.append({
                "nombre": j[0],
                "edad": int(j[1]),
                "nacionalidad": j[2],
                "st": st, "tk": tk, "ps": ps, "sh": sh,
                "media": media,
                "secundario": secundario,
                "tipo_escala": "Secundaria" if col == 1 else "Primaria",
                "sueldo_semestre": sueldo,
                "sueldo_anual": round(sueldo * 2, 2),
                "potencial": pot
            })
        except Exception:
            continue

    total_semestre = round(total_semestre, 2)
    total_anual = round(total_semestre * 2, 2)
    salario_medio = round(total_semestre / len(lista), 2) if lista else 0.0

    for item in lista:
        item["pct_masa"] = round((item["sueldo_semestre"] / total_semestre) * 100, 1) if total_semestre > 0 else 0.0

    lista.sort(key=lambda x: (x["sueldo_semestre"], x["potencial"]), reverse=True)
    top_3 = lista[:3]
    estrella = top_3[0] if top_3 else None

    return {
        "jugadores": lista,
        "total_semestre": total_semestre,
        "total_anual": total_anual,
        "salario_medio": salario_medio,
        "num_primaria": num_primaria,
        "num_secundaria": num_secundaria,
        "top_3": top_3,
        "estrella": estrella
    }


def obtener_auditoria_club(
    club_id: str,
    posicion_custom: int | None = None,
    ronda_copa_custom: str | None = None,
    ronda_fede_custom: str | None = None,
    ajuste_fichas: float = 0.0
) -> dict:
    """
    Genera el informe de auditoría financiera completo de un club individual.
    Admite parámetros 'custom' para alimentar el Simulador What-If.
    """
    club_id = (club_id or "").strip().lower()
    info = equipos_liga.get(club_id, {})
    nombre = info.get("nombre") or (traducir_equipos(club_id) if club_id else "Sin clubes registrados")
    div = info.get("division", 1)
    color = info.get("color", "#0f172a")
    escudo = f"/static/escudos/{club_id}.png" if club_id else "/static/escudos/default.png"

    # Clasificación actual en vivo
    division_str = "primera" if div == 1 else "segunda"
    clasif = {c["equipo_id"]: c for c in obtener_clasificacion_actual(division_str)}
    c_info = clasif.get(club_id, {})
    pos_actual = c_info.get("posicion", 10)
    puntos_liga = c_info.get("puntos", 20)

    # Posición a evaluar
    pos_eval = int(posicion_custom) if posicion_custom is not None else pos_actual
    pos_eval = max(1, min(16, pos_eval))

    # Rangos de patrocinio
    rangos_dict = cargar_rangos()
    club_rangos = rangos_dict.get(club_id, {"liga": "C", "copa": "C"})
    rango_liga = club_rangos.get("liga", "C")
    rango_copa = club_rangos.get("copa", "C")

    # Copas
    tipo_copa, auto_copa, auto_fede = detectar_rondas_copa_club(club_id, div)
    ronda_copa_eval = ronda_copa_custom if ronda_copa_custom else auto_copa
    ronda_fede_eval = ronda_fede_custom if ronda_fede_custom else auto_fede

    tabla_copa_elegida = TABLA_REY if tipo_copa == "rey" else TABLA_REGIONAL
    nombre_copa = "Copa del Rey" if tipo_copa == "rey" else "Copa Regional"

    # Ingresos deportivos
    ingreso_liga = round(premio_liga(club_id, division_str, pos_eval), 2)
    ingreso_copa = round(premio_copa(rango_copa, ronda_copa_eval, tabla_copa_elegida), 2)
    ingreso_fede = round(premio_copa(rango_copa, ronda_fede_eval, TABLA_FEDERACION), 2)
    ingresos_deportivos = round(ingreso_liga + ingreso_copa + ingreso_fede, 2)

    # Saldo en tesorería actual
    presupuesto_items = cargar_presupuesto_equipo(club_id)
    saldo_actual = round(sum(p["cantidad"] for p in presupuesto_items), 2)
    ultimos_movs = presupuesto_items[-5:] if presupuesto_items else []
    ultimos_movs.reverse()

    # Masa salarial de plantilla
    plantilla = obtener_detalle_plantilla_salarios(club_id)
    masa_semestre_base = plantilla["total_semestre"]
    masa_anual_base = plantilla["total_anual"]

    # Ajuste por simulación What-If
    masa_semestre = round(max(0.0, masa_semestre_base + (ajuste_fichas / 2.0)), 2)
    masa_anual = round(max(0.0, masa_anual_base + ajuste_fichas), 2)

    # Balances y Ratios FFP
    disponible_total = round(saldo_actual + ingresos_deportivos, 2)
    saldo_proyectado_anual = round(disponible_total - masa_anual, 2)
    saldo_proyectado_semestre = round(disponible_total - masa_semestre, 2)
    margen_deportivo = round(ingresos_deportivos - masa_semestre, 2)

    ratio_ffp = round((masa_anual / max(0.1, disponible_total)) * 100, 1) if disponible_total > 0 else 999.0
    coste_por_punto = round(masa_anual / max(1, puntos_liga), 2)

    # Rating y Dictamen
    rating, etiqueta_rating, color_rating, dictamen = calcular_rating_financiero(saldo_proyectado_anual, ratio_ffp)

    return {
        "club_id": club_id,
        "nombre": nombre,
        "division": div,
        "division_str": "1ª División" if div == 1 else "2ª División",
        "color": color,
        "escudo": escudo,
        "posicion_actual": pos_actual,
        "posicion_evaluada": pos_eval,
        "puntos_liga": puntos_liga,
        "rango_liga": rango_liga,
        "rango_copa": rango_copa,
        "tipo_copa": tipo_copa,
        "nombre_copa": nombre_copa,
        "ronda_copa": ronda_copa_eval,
        "ronda_fede": ronda_fede_eval,
        "saldo_actual": saldo_actual,
        "num_movimientos": len(presupuesto_items),
        "ultimos_movimientos": ultimos_movs,
        "ingreso_liga": ingreso_liga,
        "ingreso_copa": ingreso_copa,
        "ingreso_fede": ingreso_fede,
        "ingresos_deportivos": ingresos_deportivos,
        "disponible_total": disponible_total,
        "masa_semestre": masa_semestre,
        "masa_anual": masa_anual,
        "salario_medio": plantilla["salario_medio"],
        "num_jugadores": len(plantilla["jugadores"]),
        "num_primaria": plantilla["num_primaria"],
        "num_secundaria": plantilla["num_secundaria"],
        "estrella": plantilla["estrella"],
        "top_3": plantilla["top_3"],
        "saldo_proyectado_anual": saldo_proyectado_anual,
        "saldo_proyectado_semestre": saldo_proyectado_semestre,
        "margen_deportivo": margen_deportivo,
        "ratio_ffp": ratio_ffp,
        "coste_por_punto": coste_por_punto,
        "rating": rating,
        "etiqueta_rating": etiqueta_rating,
        "color_rating": color_rating,
        "dictamen": dictamen,
        "es_simulado": bool(posicion_custom is not None or ronda_copa_custom or ronda_fede_custom or ajuste_fichas != 0.0)
    }


_CACHE_FAIRPLAY_GLOBAL: dict[tuple, dict] = {}


def invalidar_cache_fairplay():
    """Limpia la caché de Fair Play Financiero."""
    global _CACHE_FAIRPLAY_GLOBAL
    _CACHE_FAIRPLAY_GLOBAL.clear()


def obtener_informe_fairplay_global(division_filtro: int | None = None) -> dict:
    """
    Genera el informe general de Fair Play Financiero para todos los clubes de la Visual ESMS.
    Permite filtrar por division_filtro = 1 o 2.
    """
    from core.season_service import get_active_season_id
    cache_key = (get_active_season_id(), division_filtro)
    if cache_key in _CACHE_FAIRPLAY_GLOBAL:
        return _CACHE_FAIRPLAY_GLOBAL[cache_key]

    clubes = []
    for eq_id, info in equipos_liga.items():
        div = info.get("division")
        if div not in (1, 2):
            continue
        if division_filtro and div != division_filtro:
            continue
        audit = obtener_auditoria_club(eq_id)
        clubes.append(audit)

    # Ordenar por defecto por Saldo Proyectado a Cierre (mayor a menor)
    clubes.sort(key=lambda c: c["saldo_proyectado_anual"], reverse=True)

    # Asignar posición en el ranking de solvencia
    for idx, c in enumerate(clubes, start=1):
        c["ranking_solvencia"] = idx

    # KPIs agregados
    total_tesoreria = round(sum(c["saldo_actual"] for c in clubes), 2)
    total_masa_anual = round(sum(c["masa_anual"] for c in clubes), 2)
    total_ingresos_dep = round(sum(c["ingresos_deportivos"] for c in clubes), 2)
    total_proyectado = round(sum(c["saldo_proyectado_anual"] for c in clubes), 2)

    ratios = [c["ratio_ffp"] for c in clubes if c["ratio_ffp"] < 500]
    promedio_ratio = round(sum(ratios) / len(ratios), 1) if ratios else 0.0

    num_superavit = sum(1 for c in clubes if c["saldo_proyectado_anual"] >= 0)
    num_deficit = sum(1 for c in clubes if c["saldo_proyectado_anual"] < 0)

    top_solvente = clubes[0] if clubes else None
    top_eficiente = min([c for c in clubes if c["puntos_liga"] > 0], key=lambda c: c["coste_por_punto"]) if clubes else None
    mayor_masa = max(clubes, key=lambda c: c["masa_anual"]) if clubes else None

    # Conteo por Ratings
    conteo_ratings = {"AAA": 0, "AA": 0, "A": 0, "BBB": 0, "BB": 0, "B": 0, "D": 0}
    for c in clubes:
        r = c["rating"]
        conteo_ratings[r] = conteo_ratings.get(r, 0) + 1

    res = {
        "clubes": clubes,
        "total_clubes": len(clubes),
        "total_tesoreria": total_tesoreria,
        "total_masa_anual": total_masa_anual,
        "total_ingresos_dep": total_ingresos_dep,
        "total_proyectado": total_proyectado,
        "promedio_ratio": promedio_ratio,
        "num_superavit": num_superavit,
        "num_deficit": num_deficit,
        "top_solvente": top_solvente,
        "top_eficiente": top_eficiente,
        "mayor_masa": mayor_masa,
        "conteo_ratings": conteo_ratings,
        "division_filtro": division_filtro
    }
    _CACHE_FAIRPLAY_GLOBAL[cache_key] = res
    return res


def simular_escenario_club(club_id: str, params: dict) -> dict:
    """
    Recibe ajustes desde la interfaz y devuelve el análisis comparativo entre
    la situación real del club y el escenario simulado.
    """
    situacion_real = obtener_auditoria_club(club_id)
    
    pos_custom = int(params.get("posicion")) if params.get("posicion") else None
    ronda_copa = params.get("ronda_copa") or None
    ronda_fede = params.get("ronda_fede") or None
    ajuste_fichas = float(params.get("ajuste_fichas", 0.0))

    situacion_simulada = obtener_auditoria_club(
        club_id,
        posicion_custom=pos_custom,
        ronda_copa_custom=ronda_copa,
        ronda_fede_custom=ronda_fede,
        ajuste_fichas=ajuste_fichas
    )

    diff_saldo = round(situacion_simulada["saldo_proyectado_anual"] - situacion_real["saldo_proyectado_anual"], 2)
    diff_ratio = round(situacion_simulada["ratio_ffp"] - situacion_real["ratio_ffp"], 1)

    return {
        "status": "ok",
        "club_id": club_id,
        "real": situacion_real,
        "simulado": situacion_simulada,
        "delta_saldo": diff_saldo,
        "delta_ratio": diff_ratio
    }

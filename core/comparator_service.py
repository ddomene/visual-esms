from collections import Counter
from pathlib import Path
from core.constants import (
    equipos_liga,
    traducir_equipos,
    COLORES_LIGA,
    COLORES_COPA,
)
from core.finance_service import salario_jugador, cargar_rangos
from core.league_service import (
    potencial_jugador,
    calcular_potencial_equipo_v2,
)
from core.player_service import (
    cargar_jugadores,
    cargar_todos_los_jugadores,
    foto_jugador,
    detectar_posicion_por_stats,
    detectar_posicion_larga_por_stats,
)
from core.performance_service import construir_rendimiento_equipo


def _obtener_ruta_equipo_mas_reciente(equipo_id: str) -> Path | None:
    from core.season_service import season_path
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return archivos[0]


def _analizar_plantilla_y_lineas(id_eq: str, ruta_txt: Path | None, rend_data: dict) -> dict:
    filas = cargar_jugadores(ruta_txt) if ruta_txt else []
    lineas_orden = ["GK", "DF", "DM", "MF", "AM", "FW"]
    nombres_lineas = {
        "GK": "Portería (GK)",
        "DF": "Defensa (DF)",
        "DM": "Medios Def. (DM)",
        "MF": "Mediocentros (MF)",
        "AM": "Mediapuntas (AM)",
        "FW": "Delantera (FW)",
    }
    lineas_data = {
        cod: {
            "codigo": cod,
            "nombre": nombres_lineas[cod],
            "cantidad": 0,
            "potencial_total": 0.0,
            "potencial_medio": 0.0,
            "media_hab_ppal": 0.0,
            "mejor_jugador": None,
            "jugadores": [],
        }
        for cod in lineas_orden
    }

    jugadores_enriq = []
    jugadores_para_v2 = []
    masa_salarial_1_2 = 0.0
    lesionados = []
    sancionados = []
    cerca_subida = []

    for f in filas:
        nom = f[0].strip()
        nom_clean = nom.replace("_", " ")
        edad = int(f[1]) if str(f[1]).isdigit() else 0
        st = int(f[3]) if str(f[3]).lstrip("-").isdigit() else 1
        tk = int(f[4]) if str(f[4]).lstrip("-").isdigit() else 1
        ps = int(f[5]) if str(f[5]).lstrip("-").isdigit() else 1
        sh = int(f[6]) if str(f[6]).lstrip("-").isdigit() else 1
        kab = int(f[8]) if len(f) > 8 and str(f[8]).lstrip("-").isdigit() else 0
        tab = int(f[9]) if len(f) > 9 and str(f[9]).lstrip("-").isdigit() else 0
        pab = int(f[10]) if len(f) > 10 and str(f[10]).lstrip("-").isdigit() else 0
        sab = int(f[11]) if len(f) > 11 and str(f[11]).lstrip("-").isdigit() else 0
        inj = int(f[24]) if len(f) > 24 and str(f[24]).lstrip("-").isdigit() else 0
        sus = int(f[25]) if len(f) > 25 and str(f[25]).lstrip("-").isdigit() else 0
        fit = int(f[26]) if len(f) > 26 and str(f[26]).lstrip("-").isdigit() else 100

        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        sueldo, media_hab, _, _ = salario_jugador(st, tk, ps, sh)
        masa_salarial_1_2 += sueldo

        j_obj = {
            "nombre": nom,
            "nombre_limpio": nom_clean,
            "foto": foto_jugador(nom),
            "edad": edad,
            "pos": pos,
            "pos_larga": pos_larga,
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "media_ppal": max(st, tk, ps, sh),
            "kab": kab,
            "tab": tab,
            "pab": pab,
            "sab": sab,
            "inj": inj,
            "sus": sus,
            "fit": fit,
            "potencial": pot,
            "salario": round(sueldo, 2),
        }
        jugadores_enriq.append(j_obj)
        jugadores_para_v2.append({"name": nom, "st": st, "tk": tk, "ps": ps, "sh": sh})

        if pos in lineas_data:
            lineas_data[pos]["jugadores"].append(j_obj)

        if inj > 0:
            lesionados.append(j_obj)
        if sus > 0:
            sancionados.append(j_obj)

        # Detectar jugadores a menos de 250 puntos de subir media (1000 pts)
        for hab_lbl, val_ab in (("GK (KAb)", kab), ("DF (TAb)", tab), ("MF (PAb)", pab), ("FW (SAb)", sab)):
            if 750 <= val_ab < 1000:
                cerca_subida.append({
                    "nombre": nom,
                    "nombre_limpio": nom_clean,
                    "foto": j_obj["foto"],
                    "pos": pos,
                    "hab_label": hab_lbl,
                    "puntos_ab": val_ab,
                    "faltan": 1000 - val_ab,
                })

    for cod in lineas_orden:
        ld = lineas_data[cod]
        ld["jugadores"].sort(key=lambda x: (-x["potencial"], -x["media_ppal"]))
        cnt = len(ld["jugadores"])
        ld["cantidad"] = cnt
        ld["potencial_total"] = round(sum(x["potencial"] for x in ld["jugadores"]), 2)
        ld["potencial_medio"] = round(ld["potencial_total"] / cnt, 2) if cnt > 0 else 0.0
        ld["media_hab_ppal"] = round(sum(x["media_ppal"] for x in ld["jugadores"]) / cnt, 1) if cnt > 0 else 0.0
        ld["mejor_jugador"] = ld["jugadores"][0] if cnt > 0 else None

    v2_info = calcular_potencial_equipo_v2(jugadores_para_v2, id_eq) if jugadores_para_v2 else {"potencial": 0.0, "numerojugadores": 0}
    jugadores_enriq.sort(key=lambda x: (-x["potencial"], -x["media_ppal"]))
    cerca_subida.sort(key=lambda x: x["faltan"])

    # Analizar tácticas usadas en todos los partidos del club
    conteo_tacticas = Counter()
    victorias_tactica = Counter()
    for m in rend_data.get("todos_los_partidos_club", []):
        tac = (m.get("tactica") or "").strip().upper()
        if tac:
            conteo_tacticas[tac] += 1
            if m.get("resultado") == "V":
                victorias_tactica[tac] += 1

    tacticas_usadas = []
    for tac, usos in conteo_tacticas.most_common():
        v_tac = victorias_tactica[tac]
        tacticas_usadas.append({
            "tactica": tac,
            "usos": usos,
            "victorias": v_tac,
            "win_rate": round((v_tac / usos) * 100, 1) if usos > 0 else 0.0,
        })

    return {
        "num_jugadores": len(jugadores_enriq),
        "edad_media": round(sum(x["edad"] for x in jugadores_enriq) / len(jugadores_enriq), 1) if jugadores_enriq else 0.0,
        "potencial_total": round(sum(x["potencial"] for x in jugadores_enriq), 2),
        "potencial_top16": v2_info["potencial"],
        "masa_salarial_1_2": round(masa_salarial_1_2, 2),
        "masa_salarial_anual": round(masa_salarial_1_2 * 2, 2),
        "top_5_potencial": jugadores_enriq[:5],
        "lineas": lineas_data,
        "lesionados": lesionados,
        "sancionados": sancionados,
        "cerca_subida": cerca_subida[:6],
        "tacticas_usadas": tacticas_usadas,
    }


def construir_comparativa_clubes(eq1_id: str, eq2_id: str) -> dict:
    c1 = (eq1_id or "fcb").strip().lower()
    c2 = (eq2_id or "rma").strip().lower()
    if c1 not in equipos_liga or c1 == "lib":
        c1 = next((k for k, v in equipos_liga.items() if v.get("division") in (1, 2)), "fcb")
    if c2 not in equipos_liga or c2 == "lib":
        c2 = next((k for k, v in equipos_liga.items() if k != c1 and v.get("division") in (1, 2)), "rma")

    rangos_all = cargar_rangos()

    def _build_club_pack(cid: str) -> dict:
        info = equipos_liga.get(cid, {})
        ruta = _obtener_ruta_equipo_mas_reciente(cid)
        rend = construir_rendimiento_equipo(cid, ruta)
        plantilla_analisis = _analizar_plantilla_y_lineas(cid, ruta, rend)
        r_club = rangos_all.get(cid, {"liga": "-", "copa": "-"})
        div = info.get("division", 1)
        return {
            "id": cid,
            "nombre": info.get("nombre") or traducir_equipos(cid),
            "escudo": f"/static/escudos/{cid}.png",
            "color": info.get("color", "#0f172a"),
            "division": div,
            "division_nombre": "Primera División" if div == 1 else "Segunda División",
            "rango_liga": r_club["liga"],
            "rango_copa": r_club["copa"],
            "color_rango_liga": COLORES_LIGA.get(r_club["liga"], "#64748b"),
            "color_rango_copa": COLORES_COPA.get(r_club["copa"], "#64748b"),
            "rend": rend,
            "plantilla": plantilla_analisis,
        }

    pack1 = _build_club_pack(c1)
    pack2 = _build_club_pack(c2)

    # Enfrentamientos directos (H2H) entre c1 y c2 en la temporada
    duelos_h2h = []
    for m in pack1["rend"]["todos_los_partidos_club"]:
        if m["rival_id"] == c2:
            ganador_id = None
            if m["resultado"] == "V":
                ganador_id = c1
            elif m["resultado"] == "D":
                ganador_id = c2
            duelos_h2h.append({
                "comp_nombre": m["comp_nombre"],
                "etiqueta_ronda": m["etiqueta_ronda"],
                "local_id": m["local_id"],
                "local_nombre": m["local_nombre"],
                "visitante_id": m["visitante_id"],
                "visitante_nombre": m["visitante_nombre"],
                "goles_local": m["goles_local"],
                "goles_visitante": m["goles_visitante"],
                "goles_eq1": m["gf"],
                "goles_eq2": m["gc"],
                "marcador": m["marcador"],
                "ganador_id": ganador_id,
                "url_reporte": m["url_reporte"],
                "mvp_nombre": m["mvp_nombre"],
            })

    total_h2h = len(duelos_h2h)
    v_eq1 = sum(1 for d in duelos_h2h if d["ganador_id"] == c1)
    v_eq2 = sum(1 for d in duelos_h2h if d["ganador_id"] == c2)
    emp_h2h = sum(1 for d in duelos_h2h if d["ganador_id"] is None)
    gf_eq1_h2h = sum(d["goles_eq1"] for d in duelos_h2h)
    gf_eq2_h2h = sum(d["goles_eq2"] for d in duelos_h2h)

    h2h_summary = {
        "total": total_h2h,
        "v_eq1": v_eq1,
        "empates": emp_h2h,
        "v_eq2": v_eq2,
        "goles_eq1": gf_eq1_h2h,
        "goles_eq2": gf_eq2_h2h,
        "pct_eq1": round((v_eq1 / total_h2h) * 100, 1) if total_h2h > 0 else 33.3,
        "pct_emp": round((emp_h2h / total_h2h) * 100, 1) if total_h2h > 0 else 33.4,
        "pct_eq2": round((v_eq2 / total_h2h) * 100, 1) if total_h2h > 0 else 33.3,
        "duelos": duelos_h2h,
    }

    # Comparativa línea por línea lista para iterar en la plantilla HTML
    lineas_comparadas = []
    for cod in ("GK", "DF", "DM", "MF", "AM", "FW"):
        l1 = pack1["plantilla"]["lineas"][cod]
        l2 = pack2["plantilla"]["lineas"][cod]
        tot_pot = l1["potencial_total"] + l2["potencial_total"]
        pct1 = round((l1["potencial_total"] / tot_pot) * 100, 1) if tot_pot > 0 else 50.0
        pct2 = round(100.0 - pct1, 1)
        diff = round(l1["potencial_total"] - l2["potencial_total"], 2)
        lineas_comparadas.append({
            "codigo": cod,
            "nombre": l1["nombre"],
            "eq1": l1,
            "eq2": l2,
            "pct_eq1": pct1,
            "pct_eq2": pct2,
            "diff": diff,
            "ventaja": "eq1" if diff > 0.05 else ("eq2" if diff < -0.05 else "empate"),
        })

    return {
        "eq1": pack1,
        "eq2": pack2,
        "h2h": h2h_summary,
        "lineas_comparadas": lineas_comparadas,
    }


_CACHE_CATALOGO_COMPARADOR: dict[tuple, list[dict]] = {}


def invalidar_cache_comparador():
    """Limpia la caché de catálogo del comparador."""
    global _CACHE_CATALOGO_COMPARADOR
    _CACHE_CATALOGO_COMPARADOR.clear()


def construir_catalogo_jugadores_comparador(ranking_global) -> list[dict]:
    """
    Construye el catálogo enriquecido de todos los futbolistas de la Visual ESMS combinando
    los atributos de su plantilla actual con las estadísticas de los reportes oficiales.
    """
    from core.season_service import get_active_season_id
    cache_key = (get_active_season_id(), id(ranking_global) if ranking_global else 0)
    if cache_key in _CACHE_CATALOGO_COMPARADOR:
        return _CACHE_CATALOGO_COMPARADOR[cache_key]

    todos = cargar_todos_los_jugadores()
    stats_reportes = {}
    if ranking_global and hasattr(ranking_global, "jugadores"):
        for nom_k, st_obj in ranking_global.jugadores.items():
            cod_eq = (getattr(getattr(st_obj, "equipo", None), "codigo", "") or "").lower()
            stats_reportes[(cod_eq, nom_k.lower())] = st_obj
            stats_reportes[("", nom_k.lower())] = st_obj

    catalogo = []
    for j in todos:
        eq_id = j["equipo_id"].lower()
        nom_low = j["name"].lower()
        rep_st = stats_reportes.get((eq_id, nom_low)) or stats_reportes.get(("", nom_low))

        pj = getattr(rep_st, "partidos", 0) if rep_st else j["gam"]
        minutos = getattr(rep_st, "minutos", 0) if rep_st else j["min"]
        goles = getattr(rep_st, "goles", 0) if rep_st else j["gls"]
        asist = getattr(rep_st, "asistencias", 0) if rep_st else j["ass"]
        tiros = getattr(rep_st, "tiros", 0) if rep_st else 0
        kps = getattr(rep_st, "pases_clave", 0) if rep_st else 0
        ktk = getattr(rep_st, "entradas", 0) if rep_st else 0
        sav = getattr(rep_st, "paradas", 0) if rep_st else 0
        mvp = getattr(rep_st, "mvp", 0) if rep_st else j["mom"]
        amarillas = getattr(rep_st, "amarillas", 0) if rep_st else 0
        rojas = getattr(rep_st, "rojas", 0) if rep_st else 0

        contrib = goles + asist
        goles_90 = round((goles / minutos) * 90, 2) if minutos >= 45 else 0.0
        asist_90 = round((asist / minutos) * 90, 2) if minutos >= 45 else 0.0
        contrib_90 = round((contrib / minutos) * 90, 2) if minutos >= 45 else 0.0
        kps_90 = round((kps / minutos) * 90, 2) if minutos >= 45 else 0.0
        ktk_90 = round((ktk / minutos) * 90, 2) if minutos >= 45 else 0.0

        catalogo.append({
            "uid": f"{eq_id}:{j['name']}",
            "equipo_id": eq_id,
            "equipo": j["equipo"],
            "division": j["division"],
            "color_club": j["color_club"],
            "escudo": j["escudo"],
            "name": j["name"],
            "name_clean": j["name_clean"],
            "foto": j["foto"],
            "age": j["age"],
            "nat": j["nat"],
            "flag": j["flag"],
            "pos": j["pos"],
            "pos_larga": j["pos_larga"],
            "st": j["st"],
            "tk": j["tk"],
            "ps": j["ps"],
            "sh": j["sh"],
            "ag": j["ag"],
            "kab": j["kab"],
            "tab": j["tab"],
            "pab": j["pab"],
            "sab": j["sab"],
            "inj": j["inj"],
            "sus": j["sus"],
            "fit": j["fit"],
            "potencial": j["potencial"],
            "salario": j["salario"],
            "salario_anual": j["salario_anual"],
            "pj": pj,
            "minutos": minutos,
            "goles": goles,
            "asistencias": asist,
            "contribucion": contrib,
            "tiros": tiros,
            "kps": kps,
            "ktk": ktk,
            "sav": sav,
            "mvp": mvp,
            "amarillas": amarillas,
            "rojas": rojas,
            "goles_90": goles_90,
            "asist_90": asist_90,
            "contrib_90": contrib_90,
            "kps_90": kps_90,
            "ktk_90": ktk_90,
        })

    catalogo.sort(key=lambda x: (-x["potencial"], -x["minutos"], x["name_clean"]))
    _CACHE_CATALOGO_COMPARADOR[cache_key] = catalogo
    return catalogo


def buscar_jugadores_similares(
    uid_o_nombre: str,
    catalogo: list[dict] = None,
    limite: int = 6,
    solo_mas_baratos: bool = False,
    solo_mas_jovenes: bool = False
) -> dict:
    """
    Algoritmo de Scouting Pro y búsqueda de clones estadísticos.
    Compara al jugador objetivo con todos los jugadores de la liga usando similitud del coseno
    y distancia normalizada multivariable sobre habilidades, rol, edad, salario y rendimiento.
    """
    import math

    if catalogo is None:
        catalogo = construir_catalogo_jugadores_comparador(None)

    uid_needle = (uid_o_nombre or "").strip().lower()
    target = None

    # Localizar jugador objetivo
    for p in catalogo:
        if p["uid"].lower() == uid_needle or p["name"].lower() == uid_needle or p["name_clean"].lower() == uid_needle:
            target = p
            break

    if not target:
        for p in catalogo:
            if uid_needle in p["uid"].lower() or uid_needle in p["name"].lower():
                target = p
                break

    if not target:
        return {
            "status": "error",
            "error": f"Jugador '{uid_o_nombre}' no encontrado en la base de datos.",
            "target": None,
            "clones": []
        }

    pos_target = target["pos"]

    # Definir posiciones compatibles según rol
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

    # Aplicar filtros opcionales
    if solo_mas_baratos:
        candidatos = [p for p in candidatos if p["salario"] < target["salario"]]
    if solo_mas_jovenes:
        candidatos = [p for p in candidatos if p["age"] < target["age"]]

    def _vector_perfil(p: dict) -> list[float]:
        if pos_target == "GK":
            return [
                p["st"] / 12.0 * 3.0,
                p["potencial"] / 25.0 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                p["fit"] / 100.0 * 1.0,
                (p.get("sav", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.5,
            ]
        elif pos_target in ("DF", "DM"):
            return [
                p["tk"] / 12.0 * 3.0,
                p["ps"] / 12.0 * 1.5,
                p["st"] / 12.0 * 0.5,
                p["sh"] / 12.0 * 0.3,
                p["potencial"] / 25.0 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                (p.get("ktk", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.2,
            ]
        elif pos_target in ("MF", "AM"):
            return [
                p["ps"] / 12.0 * 3.0,
                p["tk"] / 12.0 * 1.5,
                p["sh"] / 12.0 * 1.5,
                p["potencial"] / 25.0 * 2.0,
                (40 - p["age"]) / 22.0 * 1.5,
                (p.get("kps", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.2,
                (p.get("contribucion", 0) / max(1, p.get("minutos", 90))) * 90.0 * 1.2,
            ]
        else:  # FW
            return [
                p["sh"] / 12.0 * 3.5,
                p["ps"] / 12.0 * 1.2,
                p["tk"] / 12.0 * 0.4,
                p["potencial"] / 25.0 * 2.0,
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

        diff_salario = round(target["salario"] - cand["salario"], 2)
        diff_edad = target["age"] - cand["age"]

        if sim_pct >= 92.0:
            etiqueta = "Clon Directo"
            color_etiqueta = "#10b981"
        elif diff_salario >= 1.0:
            etiqueta = "Alternativa Low-Cost"
            color_etiqueta = "#f59e0b"
        elif diff_edad >= 3:
            etiqueta = "Gema Joven de Futuro"
            color_etiqueta = "#8b5cf6"
        else:
            etiqueta = "Sustituto Táctico"
            color_etiqueta = "#3b82f6"

        scored.append({
            "uid": cand["uid"],
            "name": cand["name"],
            "name_clean": cand["name_clean"],
            "equipo_id": cand["equipo_id"],
            "equipo": cand["equipo"],
            "escudo": cand["escudo"],
            "foto": cand["foto"],
            "pos": cand["pos"],
            "pos_larga": cand["pos_larga"],
            "age": cand["age"],
            "nat": cand["nat"],
            "flag": cand["flag"],
            "st": cand["st"],
            "tk": cand["tk"],
            "ps": cand["ps"],
            "sh": cand["sh"],
            "fit": cand["fit"],
            "potencial": cand["potencial"],
            "salario": cand["salario"],
            "similitud": sim_pct,
            "etiqueta": etiqueta,
            "color_etiqueta": color_etiqueta,
            "ahorro_salario": diff_salario,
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
        "total_candidatos_analizados": len(candidatos),
    }

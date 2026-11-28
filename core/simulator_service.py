"""
Módulo de Simulación Predictiva Pre-Match y Motor Monte Carlo para ESMS 2.0.
Calcula probabilidades de victoria, resultados más probables, Expected Goals (xG),
duelos clave y análisis táctico avanzado ejecutando cientos de simulaciones en milisegundos.
"""

from collections import Counter
import math
from pathlib import Path
import random
import time
from core.season_service import season_path
from core.constants import equipos_liga, traducir_equipos
from core.player_service import (
    cargar_jugadores,
    detectar_posicion_por_stats,
    detectar_posicion_larga_por_stats,
    foto_jugador
)
from core.league_service import potencial_jugador


_CACHE_CLUB_SIMULADOR = {}
_CACHE_CLUB_SIMULADOR_EXPIRY = 300.0  # 5 minutos

_CACHE_RATINGS_TACTICOS = {}
_CACHE_RATINGS_TACTICOS_EXPIRY = 300.0  # 5 minutos

_CACHE_MATRIZ_TACTICA = {}
_CACHE_MATRIZ_TACTICA_EXPIRY = 300.0  # 5 minutos

_CACHE_SIM_PREDICCION = {}
_CACHE_SIM_PREDICCION_EXPIRY = 60.0  # 60 segundos


def invalidar_cache_simulador():
    """Limpia todas las cachés en memoria del módulo del simulador y H2H."""
    global _CACHE_CLUB_SIMULADOR, _CACHE_RATINGS_TACTICOS, _CACHE_MATRIZ_TACTICA, _CACHE_SIM_PREDICCION, _H2H_CACHE
    _CACHE_CLUB_SIMULADOR.clear()
    _CACHE_RATINGS_TACTICOS.clear()
    _CACHE_MATRIZ_TACTICA.clear()
    _CACHE_SIM_PREDICCION.clear()
    _H2H_CACHE = None


def _obtener_ruta_reciente_club(equipo_id: str) -> Path | None:
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return archivos[0]


def cargar_datos_club_simulador(equipo_id: str, tactica: str = "N", titulares_custom: list[str] = None) -> dict:
    """
    Carga la plantilla completa del club, analiza estados de forma, lesiones,
    sanciones y selecciona el once óptimo o personalizado, devolviendo además
    el banquillo de suplentes disponibles.
    """
    equipo_id = (equipo_id or "").strip().lower()
    tac_upper = (tactica or "N").strip().upper()
    custom_tuple = tuple(titulares_custom) if isinstance(titulares_custom, (list, tuple)) else (tuple(titulares_custom.split(',')) if isinstance(titulares_custom, str) else None)
    cache_key = (equipo_id, tac_upper, custom_tuple)
    ahora = time.time()
    if cache_key in _CACHE_CLUB_SIMULADOR and (ahora - _CACHE_CLUB_SIMULADOR[cache_key]["ts"]) < _CACHE_CLUB_SIMULADOR_EXPIRY:
        return _CACHE_CLUB_SIMULADOR[cache_key]["data"]
    info = equipos_liga.get(equipo_id, {})
    nombre = info.get("nombre") or traducir_equipos(equipo_id)
    color = info.get("color", "#0f172a")
    division = info.get("division", 1)
    escudo = f"/static/escudos/{equipo_id}.png"

    ruta = _obtener_ruta_reciente_club(equipo_id)
    filas = cargar_jugadores(ruta) if ruta and ruta.exists() else []

    jugadores = []
    bajas = []

    for f in filas:
        if not f or len(f) < 7:
            continue
        nom = f[0].strip()
        nom_clean = nom.replace("_", " ")
        edad = int(f[1]) if str(f[1]).isdigit() else 25
        nat = f[2].strip() if len(f) > 2 else "esp"
        st = int(f[3]) if str(f[3]).lstrip("-").isdigit() else 1
        tk = int(f[4]) if str(f[4]).lstrip("-").isdigit() else 1
        ps = int(f[5]) if str(f[5]).lstrip("-").isdigit() else 1
        sh = int(f[6]) if str(f[6]).lstrip("-").isdigit() else 1
        ag = int(f[7]) if len(f) > 7 and str(f[7]).lstrip("-").isdigit() else 20

        minutos = int(f[14]) if len(f) > 14 and str(f[14]).lstrip("-").isdigit() else 0
        sav = int(f[16]) if len(f) > 16 and str(f[16]).lstrip("-").isdigit() else 0
        con = int(f[17]) if len(f) > 17 and str(f[17]).lstrip("-").isdigit() else 0
        ktk = int(f[18]) if len(f) > 18 and str(f[18]).lstrip("-").isdigit() else 0
        kps = int(f[19]) if len(f) > 19 and str(f[19]).lstrip("-").isdigit() else 0
        sht = int(f[20]) if len(f) > 20 and str(f[20]).lstrip("-").isdigit() else 0
        gls = int(f[21]) if len(f) > 21 and str(f[21]).lstrip("-").isdigit() else 0
        ass = int(f[22]) if len(f) > 22 and str(f[22]).lstrip("-").isdigit() else 0
        inj = int(f[24]) if len(f) > 24 and str(f[24]).lstrip("-").isdigit() else 0
        sus = int(f[25]) if len(f) > 25 and str(f[25]).lstrip("-").isdigit() else 0
        fit = int(f[26]) if len(f) > 26 and str(f[26]).lstrip("-").isdigit() else 100

        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        foto = foto_jugador(nom)

        j_dict = {
            "nombre": nom,
            "nombre_clean": nom_clean,
            "edad": edad,
            "nat": nat,
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "ag": ag,
            "minutos": minutos,
            "sav": sav,
            "con": con,
            "ktk": ktk,
            "kps": kps,
            "sht": sht,
            "gls": gls,
            "ass": ass,
            "inj": inj,
            "sus": sus,
            "fit": fit,
            "pos": pos,
            "pos_larga": pos_larga,
            "pot": pot,
            "foto": foto,
            "disponible": (inj == 0 and sus == 0),
        }

        if inj > 0 or sus > 0:
            bajas.append({
                "nombre": nom,
                "nombre_clean": nom_clean,
                "foto": foto,
                "pos": pos,
                "tipo": "Lesión" if inj > 0 else "Sanción",
                "partidos": inj if inj > 0 else sus,
            })

        jugadores.append(j_dict)

    disponibles = [j for j in jugadores if j["disponible"]]
    if not disponibles:
        disponibles = list(jugadores)

    jugadores_map = {j["nombre"]: j for j in jugadores}
    disponibles_set = {j["nombre"] for j in disponibles}

    tac_upper = (tactica or "N").strip().upper()
    esquemas = {
        "N": {"df": 4, "mf": 4, "fw": 2, "nombre": "4-4-2"},
        "A": {"df": 4, "mf": 3, "fw": 3, "nombre": "4-3-3"},
        "D": {"df": 5, "mf": 3, "fw": 2, "nombre": "5-3-2"},
        "C": {"df": 5, "mf": 4, "fw": 1, "nombre": "5-4-1"},
        "L": {"df": 4, "mf": 4, "fw": 2, "nombre": "4-4-2 Directo"},
        "P": {"df": 4, "mf": 5, "fw": 1, "nombre": "4-5-1 Posesión"},
    }
    cfg_form = esquemas.get(tac_upper, esquemas["N"])

    once_titular = []
    es_once_personalizado = False

    if titulares_custom:
        if isinstance(titulares_custom, str):
            titulares_custom = [x.strip() for x in titulares_custom.split(",") if x.strip()]

        candidatos = [jugadores_map[n] for n in titulares_custom if n in jugadores_map and n in disponibles_set]
        vistos = set()
        candidatos_unicos = []
        for c in candidatos:
            if c["nombre"] not in vistos:
                vistos.add(c["nombre"])
                candidatos_unicos.append(c)

        if len(candidatos_unicos) >= 11:
            once_titular = candidatos_unicos[:11]
            es_once_personalizado = True
        elif len(candidatos_unicos) > 0:
            once_titular = list(candidatos_unicos)
            es_once_personalizado = True

    if not once_titular:
        target_df = cfg_form["df"]
        target_mf = cfg_form["mf"]
        target_fw = cfg_form["fw"]
        formacion_nombre = cfg_form["nombre"]

        gks = [j for j in disponibles if j["pos"] == "GK"]
        gks.sort(key=lambda j: (-j["st"] * (j["fit"] / 100), -j["sav"]))
        gk_titular = gks[0] if gks else (disponibles[0] if disponibles else None)
        usados = {gk_titular["nombre"]} if gk_titular else set()

        dfs = [j for j in disponibles if j["pos"] in ("DF", "DM") and j["nombre"] not in usados]
        dfs.sort(key=lambda j: (-j["tk"] * (j["fit"] / 100), -j["pot"]))
        df_titulares = dfs[:target_df]
        for d in df_titulares:
            usados.add(d["nombre"])

        mfs = [j for j in disponibles if j["pos"] in ("MF", "AM", "DM") and j["nombre"] not in usados]
        mfs.sort(key=lambda j: (-j["ps"] * (j["fit"] / 100), -j["pot"]))
        mf_titulares = mfs[:target_mf]
        for m in mf_titulares:
            usados.add(m["nombre"])

        fws = [j for j in disponibles if j["pos"] in ("FW", "AM") and j["nombre"] not in usados]
        fws.sort(key=lambda j: (-j["sh"] * (j["fit"] / 100), -j["pot"]))
        fw_titulares = fws[:target_fw]
        for fw in fw_titulares:
            usados.add(fw["nombre"])

        if gk_titular:
            once_titular.append(gk_titular)
        once_titular.extend(df_titulares)
        once_titular.extend(mf_titulares)
        once_titular.extend(fw_titulares)

        while len(once_titular) < 11 and len(usados) < len(disponibles):
            rest = [j for j in disponibles if j["nombre"] not in usados]
            if not rest:
                break
            rest.sort(key=lambda j: -j["pot"])
            pick = rest[0]
            usados.add(pick["nombre"])
            once_titular.append(pick)
    else:
        # Completar si la selección custom tenía menos de 11 jugadores
        usados = {p["nombre"] for p in once_titular}
        while len(once_titular) < 11 and len(usados) < len(disponibles):
            rest = [j for j in disponibles if j["nombre"] not in usados]
            if not rest:
                break
            rest.sort(key=lambda j: -j["pot"])
            pick = rest[0]
            usados.add(pick["nombre"])
            once_titular.append(pick)

    # Si el club aún no tiene plantilla (estado en blanco), sintetizar un XI neutro para evitar fallos
    if not once_titular:
        _placeholder_roles = [
            ("GK", "Portero", 8, 1, 1, 1),
            ("DF", "Defensa", 1, 8, 4, 2), ("DF", "Defensa", 1, 8, 4, 2),
            ("DF", "Defensa", 1, 8, 4, 2), ("DF", "Defensa", 1, 8, 4, 2),
            ("MF", "Centrocampista", 1, 4, 8, 4), ("MF", "Centrocampista", 1, 4, 8, 4),
            ("MF", "Centrocampista", 1, 4, 8, 4), ("MF", "Centrocampista", 1, 4, 8, 4),
            ("FW", "Delantero", 1, 1, 4, 8), ("FW", "Delantero", 1, 1, 4, 8),
        ]
        for idx_p, (pos_p, pos_l, st_p, tk_p, ps_p, sh_p) in enumerate(_placeholder_roles, 1):
            once_titular.append({
                "nombre": f"Jugador_{idx_p}", "nombre_clean": f"Jugador {idx_p}",
                "edad": 25, "nat": "ESP", "st": st_p, "tk": tk_p, "ps": ps_p, "sh": sh_p,
                "ag": 20, "minutos": 0, "sav": 0, "con": 0, "ktk": 0, "kps": 0, "sht": 0,
                "gls": 0, "ass": 0, "inj": 0, "sus": 0, "fit": 100,
                "pos": pos_p, "pos_larga": pos_l, "pot": 8.0,
                "foto": "/static/escudos/default.png", "disponible": True,
            })

    # Identificar portero y líneas
    gks_en_once = [p for p in once_titular if p["pos"] == "GK"]
    if gks_en_once:
        gks_en_once.sort(key=lambda j: (-j["st"] * (j["fit"] / 100.0), -j["sav"]))
        gk_titular = gks_en_once[0]
    else:
        once_titular.sort(key=lambda j: -j["st"])
        gk_titular = once_titular[0]

    campo_jugadores = [p for p in once_titular if p["nombre"] != gk_titular["nombre"]]
    df_titulares = [p for p in campo_jugadores if p["pos"] in ("DF", "DM")]
    mf_titulares = [p for p in campo_jugadores if p["pos"] in ("MF", "AM")]
    fw_titulares = [p for p in campo_jugadores if p["pos"] == "FW"]

    asignados = set(d["nombre"] for d in df_titulares) | set(m["nombre"] for m in mf_titulares) | set(f["nombre"] for f in fw_titulares)
    for c in campo_jugadores:
        if c["nombre"] not in asignados:
            if c["tk"] >= c["ps"] and c["tk"] >= c["sh"]:
                df_titulares.append(c)
            elif c["ps"] >= c["sh"]:
                mf_titulares.append(c)
            else:
                fw_titulares.append(c)

    formacion_nombre = f"{len(df_titulares)}-{len(mf_titulares)}-{len(fw_titulares)}"

    # Suplentes disponibles ordenados por posición
    usados_final = {p["nombre"] for p in once_titular}
    suplentes = [j for j in disponibles if j["nombre"] not in usados_final]
    orden_pos = {"GK": 0, "DF": 1, "DM": 2, "MF": 3, "AM": 4, "FW": 5}
    suplentes.sort(key=lambda j: (orden_pos.get(j["pos"], 9), -j["pot"]))

    # Figuras del club para duelos clave
    goleadores = [j for j in jugadores if j["pos"] in ("FW", "AM", "MF")]
    goleadores.sort(key=lambda j: (-j["gls"], -j["sh"], -j["minutos"]))
    pichichi = goleadores[0] if goleadores else (fw_titulares[0] if fw_titulares else None)

    pasadores = [j for j in jugadores if j["pos"] in ("MF", "AM")]
    pasadores.sort(key=lambda j: (-j["kps"], -j["ps"], -j["ass"]))
    creador = pasadores[0] if pasadores else (mf_titulares[0] if mf_titulares else None)

    defensas_rec = [j for j in jugadores if j["pos"] in ("DF", "DM")]
    defensas_rec.sort(key=lambda j: (-j["ktk"], -j["tk"]))
    destructor = defensas_rec[0] if defensas_rec else (df_titulares[0] if df_titulares else None)

    # Medias de poder base
    st_gk = gk_titular["st"] if gk_titular else 9
    fit_gk = (gk_titular["fit"] / 100.0) if gk_titular else 1.0
    pwr_gk = st_gk * fit_gk

    pwr_def = sum(d["tk"] * (d["fit"] / 100.0) for d in df_titulares) + sum(m["tk"] * 0.25 for m in mf_titulares)
    pwr_mid = sum(m["ps"] * (m["fit"] / 100.0) for m in mf_titulares) + sum(d["ps"] * 0.20 for d in df_titulares) + sum(f["ps"] * 0.15 for f in fw_titulares)
    pwr_att = sum(f["sh"] * (f["fit"] / 100.0) for f in fw_titulares) + sum(m["sh"] * 0.35 for m in mf_titulares)

    resultado = {
        "id": equipo_id,
        "nombre": nombre,
        "color": color,
        "division": division,
        "escudo": escudo,
        "formacion": formacion_nombre,
        "jugadores": jugadores,
        "bajas": bajas,
        "once_titular": once_titular,
        "suplentes": suplentes,
        "es_once_personalizado": es_once_personalizado,
        "gk_titular": gk_titular,
        "pichichi": pichichi,
        "creador": creador,
        "destructor": destructor,
        "ratings_base": {
            "porteria": round(pwr_gk, 1),
            "defensa": round(pwr_def, 1),
            "mediocampo": round(pwr_mid, 1),
            "delantera": round(pwr_att, 1),
            "media_global": round((pwr_gk * 3.5 + pwr_def + pwr_mid + pwr_att) / 4.0, 1),
        }
    }
    _CACHE_CLUB_SIMULADOR[cache_key] = {"data": resultado, "ts": ahora}
    return resultado


_H2H_CACHE = None

def _ronda_peso(ronda_nombre: str) -> int:
    r = (ronda_nombre or "").strip().lower()
    if r.startswith("j") and r[1:].isdigit():
        return int(r[1:])
    if "diecis" in r:
        return 35
    if "octav" in r:
        return 40
    if "cuart" in r:
        return 50
    if "semi" in r:
        return 60
    if "final" in r:
        return 70
    return 10

def _cargar_todos_los_partidos():
    global _H2H_CACHE
    if _H2H_CACHE is not None:
        return _H2H_CACHE

    comp_dir = season_path("competiciones")
    partidos = []

    if not comp_dir.exists():
        _H2H_CACHE = []
        return _H2H_CACHE

    from core.parser.parser_ronda import ParserRonda
    parser_ronda = ParserRonda(equipos_liga)

    for comp_folder in comp_dir.iterdir():
        if not comp_folder.is_dir():
            continue
        comp_name = comp_folder.name
        for sub in comp_folder.iterdir():
            if not sub.is_dir():
                continue
            ronda_name = sub.name
            peso = _ronda_peso(ronda_name)
            try:
                mtime = sub.stat().st_mtime
            except Exception:
                mtime = 0

            try:
                ronda = parser_ronda.parsear(sub)
                for p in ronda.partidos:
                    loc = getattr(p.local, "codigo", None)
                    vis = getattr(p.visitante, "codigo", None)
                    if loc and vis:
                        partidos.append({
                            "competicion": comp_name,
                            "ronda": ronda_name,
                            "peso_ronda": peso,
                            "mtime": mtime,
                            "local": loc.lower(),
                            "visitante": vis.lower(),
                            "goles_local": int(getattr(p, "goles_local", 0)),
                            "goles_visitante": int(getattr(p, "goles_visitante", 0)),
                            "archivo": str(p.archivo_detalle or "")
                        })
            except Exception:
                pass

    _H2H_CACHE = partidos
    return _H2H_CACHE

def buscar_h2h_historico(eq_local_id: str, eq_vis_id: str) -> dict:
    """
    Busca y analiza exhaustivamente el historial de enfrentamientos directos (H2H)
    entre ambos equipos en todas las competiciones oficiales de la temporada actual.
    Calcula victorias, empates, derrotas, media de goles, rachas y desglose detallado.
    """
    eq1_id = (eq_local_id or "").strip().lower()
    eq2_id = (eq_vis_id or "").strip().lower()

    partidos_totales = _cargar_todos_los_partidos()

    enfrentamientos = []
    for p in partidos_totales:
        loc = p["local"]
        vis = p["visitante"]
        if (loc == eq1_id and vis == eq2_id) or (loc == eq2_id and vis == eq1_id):
            enfrentamientos.append(p)

    # Ordenar enfrentamientos del más reciente al más antiguo
    enfrentamientos.sort(key=lambda x: (x["peso_ronda"], x["mtime"]), reverse=True)

    total = len(enfrentamientos)
    eq1_nombre = equipos_liga.get(eq1_id, {}).get("nombre", eq1_id.upper())
    eq2_nombre = equipos_liga.get(eq2_id, {}).get("nombre", eq2_id.upper())

    if total == 0:
        return {
            "hay_datos": False,
            "total_partidos": 0,
            "victorias_local": 0,
            "victorias_visitante": 0,
            "empates": 0,
            "pct_victoria_local": 0.0,
            "pct_victoria_visitante": 0.0,
            "pct_empate": 0.0,
            "goles_local": 0,
            "goles_visitante": 0,
            "media_goles": 0.0,
            "ambos_marcan_pct": 0.0,
            "resumen_balance": "Sin antecedentes oficiales registrados en la temporada actual",
            "racha_actual": "Primer enfrentamiento directo oficial de la temporada",
            "ultimos_partidos": [],
            "partidos": [],
        }

    vic_eq1 = 0
    vic_eq2 = 0
    empates = 0
    goles_eq1 = 0
    goles_eq2 = 0
    ambos_marcan_count = 0
    lista_ultimos = []

    for m in enfrentamientos:
        es_eq1_local = (m["local"] == eq1_id)
        g_eq1 = m["goles_local"] if es_eq1_local else m["goles_visitante"]
        g_eq2 = m["goles_visitante"] if es_eq1_local else m["goles_local"]

        goles_eq1 += g_eq1
        goles_eq2 += g_eq2

        if g_eq1 > 0 and g_eq2 > 0:
            ambos_marcan_count += 1

        ganador = None
        if g_eq1 > g_eq2:
            vic_eq1 += 1
            ganador = eq1_id
            signo = "1" if es_eq1_local else "2"
            res_texto = f"Victoria {eq1_nombre}"
            badge_clase = "vic-loc"
        elif g_eq2 > g_eq1:
            vic_eq2 += 1
            ganador = eq2_id
            signo = "2" if es_eq1_local else "1"
            res_texto = f"Victoria {eq2_nombre}"
            badge_clase = "vic-vis"
        else:
            empates += 1
            signo = "X"
            res_texto = "Empate"
            badge_clase = "empate"

        loc_data = equipos_liga.get(m["local"], {})
        vis_data = equipos_liga.get(m["visitante"], {})

        lista_ultimos.append({
            "competicion": m["competicion"],
            "ronda": m["ronda"],
            "local_id": m["local"],
            "local_nombre": loc_data.get("nombre", m["local"].upper()),
            "local_escudo": f"/static/escudos/{m['local']}.png",
            "visitante_id": m["visitante"],
            "visitante_nombre": vis_data.get("nombre", m["visitante"].upper()),
            "visitante_escudo": f"/static/escudos/{m['visitante']}.png",
            "goles_local": m["goles_local"],
            "goles_visitante": m["goles_visitante"],
            "marcador": f"{m['goles_local']} - {m['goles_visitante']}",
            "signo": signo,
            "ganador": ganador,
            "resultado_texto": res_texto,
            "badge_clase": badge_clase,
            "es_victoria_local": (ganador == eq1_id),
            "es_victoria_visitante": (ganador == eq2_id),
            "es_empate": (ganador is None),
            "archivo": m["archivo"],
            "resumen": f"{m['competicion']} {m['ronda']}: {m['local'].upper()} {m['goles_local']}-{m['goles_visitante']} {m['visitante'].upper()}"
        })

    pct_vic_eq1 = round((vic_eq1 / total) * 100, 1)
    pct_vic_eq2 = round((vic_eq2 / total) * 100, 1)
    pct_emp = round((empates / total) * 100, 1)
    media_goles = round((goles_eq1 + goles_eq2) / total, 2)
    ambos_marcan_pct = round((ambos_marcan_count / total) * 100, 1)

    if vic_eq1 > vic_eq2:
        resumen = f"{eq1_nombre} domina el H2H ({vic_eq1}V - {empates}E - {vic_eq2}D)"
        racha = f"{eq1_nombre} invicto en sus últimos enfrentamientos directos"
    elif vic_eq2 > vic_eq1:
        resumen = f"{eq2_nombre} domina el H2H ({vic_eq2}V - {empates}E - {vic_eq1}D)"
        racha = f"{eq2_nombre} mantiene ventaja psicológica en los precedentes"
    else:
        resumen = f"Historial igualado ({vic_eq1}V - {empates}E - {vic_eq2}D)"
        racha = "Máxima paridad en los precedentes directos oficiales"

    return {
        "hay_datos": True,
        "total_partidos": total,
        "victorias_local": vic_eq1,
        "victorias_visitante": vic_eq2,
        "empates": empates,
        "pct_victoria_local": pct_vic_eq1,
        "pct_victoria_visitante": pct_vic_eq2,
        "pct_empate": pct_emp,
        "goles_local": goles_eq1,
        "goles_visitante": goles_eq2,
        "media_goles": media_goles,
        "ambos_marcan_pct": ambos_marcan_pct,
        "resumen_balance": resumen,
        "racha_actual": racha,
        "ultimos_partidos": lista_ultimos,
        "partidos": lista_ultimos,
    }

obtener_h2h_historico = buscar_h2h_historico


def calcular_duelos_clave(eq_loc_data: dict, eq_vis_data: dict, prob_local: float, prob_vis: float) -> list[dict]:
    """
    Genera los 4 duelos individuales más decisivos que marcarán el rumbo del partido.
    """
    duelos = []

    # Duelo 1: Goleador Local vs Portero Visitante
    pichichi_loc = eq_loc_data.get("pichichi")
    gk_vis = eq_vis_data.get("gk_titular")
    if pichichi_loc and gk_vis:
        sh_loc = pichichi_loc["sh"]
        st_vis = gk_vis["st"]
        score_diff = sh_loc - st_vis
        if score_diff >= 2:
            veredicto = f"Ventaja clara para {pichichi_loc['nombre_clean']} (Sh {sh_loc} vs St {st_vis}). Muy probable que logre perforar la red."
            ventaja = "local"
        elif score_diff <= -2:
            veredicto = f"Muralla bajo palos: {gk_vis['nombre_clean']} (St {st_vis}) cuenta con solvencia para neutralizar las ocasiones."
            ventaja = "visitante"
        else:
            veredicto = f"Duelo al milímetro: {pichichi_loc['nombre_clean']} ({pichichi_loc['gls']} goles) exigirá al máximo a {gk_vis['nombre_clean']} ({gk_vis['sav']} paradas)."
            ventaja = "neutro"

        duelos.append({
            "titulo": "⚔️ Goleador Local vs Portero Visitante",
            "tipo": "Ataque vs Cerrojo",
            "jugador_local": {
                "nombre": pichichi_loc["nombre_clean"],
                "foto": pichichi_loc["foto"],
                "stat_nombre": "Sh",
                "stat_valor": sh_loc,
                "secundario": f"{pichichi_loc['gls']} goles en la temporada",
            },
            "jugador_visitante": {
                "nombre": gk_vis["nombre_clean"],
                "foto": gk_vis["foto"],
                "stat_nombre": "St",
                "stat_valor": st_vis,
                "secundario": f"{gk_vis['sav']} paradas efectuadas",
            },
            "veredicto": veredicto,
            "ventaja": ventaja,
        })

    # Duelo 2: Goleador Visitante vs Portero Local
    pichichi_vis = eq_vis_data.get("pichichi")
    gk_loc = eq_loc_data.get("gk_titular")
    if pichichi_vis and gk_loc:
        sh_vis = pichichi_vis["sh"]
        st_loc = gk_loc["st"]
        score_diff = sh_vis - st_loc
        if score_diff >= 2:
            veredicto = f"Amenaza visitante: {pichichi_vis['nombre_clean']} (Sh {sh_vis}) llega con gran pegada para castigar al anfitrión."
            ventaja = "visitante"
        elif score_diff <= -2:
            veredicto = f"Garantía local: {gk_loc['nombre_clean']} (St {st_loc}) lidera una de las porterías más firmes del campeonato."
            ventaja = "local"
        else:
            veredicto = f"Tensión máxima: {pichichi_vis['nombre_clean']} pondrá a prueba los reflejos de {gk_loc['nombre_clean']}."
            ventaja = "neutro"

        duelos.append({
            "titulo": "🎯 Goleador Visitante vs Portero Local",
            "tipo": "Ataque vs Cerrojo",
            "jugador_local": {
                "nombre": gk_loc["nombre_clean"],
                "foto": gk_loc["foto"],
                "stat_nombre": "St",
                "stat_valor": st_loc,
                "secundario": f"{gk_loc['sav']} paradas salvadoras",
            },
            "jugador_visitante": {
                "nombre": pichichi_vis["nombre_clean"],
                "foto": pichichi_vis["foto"],
                "stat_nombre": "Sh",
                "stat_valor": sh_vis,
                "secundario": f"{pichichi_vis['gls']} goles marcados",
            },
            "veredicto": veredicto,
            "ventaja": ventaja,
        })

    # Duelo 3: Batalla de la Medular (Creación Local vs Destrucción Visitante)
    creador_loc = eq_loc_data.get("creador")
    destructor_vis = eq_vis_data.get("destructor")
    if creador_loc and destructor_vis:
        ps_loc = creador_loc["ps"]
        tk_vis = destructor_vis["tk"]
        if ps_loc > tk_vis:
            veredicto = f"{creador_loc['nombre_clean']} (Ps {ps_loc}) tiene la visión y temple para filtrar pases y desarticular la presión rival."
            ventaja = "local"
        elif tk_vis > ps_loc:
            veredicto = f"{destructor_vis['nombre_clean']} (Tk {tk_vis}) ejercerá un cerco asfixiante para cortar la creación de juego local."
            ventaja = "visitante"
        else:
            veredicto = f"Colisión equilibrada en la sala de máquinas entre distribución de balón ({ps_loc}) y corte defensivo ({tk_vis})."
            ventaja = "neutro"

        duelos.append({
            "titulo": "🧠 La Batalla de la Medular",
            "tipo": "Organizador vs Recuperador",
            "jugador_local": {
                "nombre": creador_loc["nombre_clean"],
                "foto": creador_loc["foto"],
                "stat_nombre": "Ps",
                "stat_valor": ps_loc,
                "secundario": f"{creador_loc['kps']} pases clave registrados",
            },
            "jugador_visitante": {
                "nombre": destructor_vis["nombre_clean"],
                "foto": destructor_vis["foto"],
                "stat_nombre": "Tk",
                "stat_valor": tk_vis,
                "secundario": f"{destructor_vis['ktk']} entradas con éxito",
            },
            "veredicto": veredicto,
            "ventaja": ventaja,
        })

    # Duelo 4: Duelo de Muros Defensivos
    def_loc = eq_loc_data.get("destructor")
    creador_vis = eq_vis_data.get("creador")
    if def_loc and creador_vis:
        tk_loc = def_loc["tk"]
        ps_vis = creador_vis["ps"]
        duelos.append({
            "titulo": "🛡️ Contención Local vs Organización Rival",
            "tipo": "Corte vs Fantasía",
            "jugador_local": {
                "nombre": def_loc["nombre_clean"],
                "foto": def_loc["foto"],
                "stat_nombre": "Tk",
                "stat_valor": tk_loc,
                "secundario": f"{def_loc['ktk']} recuperaciones defensivas",
            },
            "jugador_visitante": {
                "nombre": creador_vis["nombre_clean"],
                "foto": creador_vis["foto"],
                "stat_nombre": "Ps",
                "stat_valor": ps_vis,
                "secundario": f"{creador_vis['kps']} pases clave ejecutados",
            },
            "veredicto": f"Un enfrentamiento decisivo para dictar el ritmo del partido y los contragolpes.",
            "ventaja": "local" if tk_loc >= ps_vis else "visitante",
        })

    return duelos


TACTICAS_CLAVES = ["N", "A", "D", "C", "L", "P"]

TACTICAS_INFO = {
    "N": {"id": "N", "nombre": "Normal", "esquema": "4-4-2", "desc": "Equilibrada", "icon": "fa-scale-balanced"},
    "A": {"id": "A", "nombre": "Ataque", "esquema": "4-3-3", "desc": "Ofensiva total", "icon": "fa-forward"},
    "D": {"id": "D", "nombre": "Defensa", "esquema": "5-3-2", "desc": "Bloque bajo", "icon": "fa-shield-halved"},
    "C": {"id": "C", "nombre": "Contraataque", "esquema": "5-4-1", "desc": "Transición rápida", "icon": "fa-bolt-lightning"},
    "L": {"id": "L", "nombre": "Balón Largo", "esquema": "4-4-2 Dir", "desc": "Juego directo", "icon": "fa-plane"},
    "P": {"id": "P", "nombre": "Posesión", "esquema": "4-5-1 Pos", "desc": "Control de pase", "icon": "fa-circle-dot"},
}

MOD_TAC_MATRIZ = {
    "N": {"att": 1.00, "mid": 1.00, "def": 1.00, "gk": 1.00},
    "A": {"att": 1.22, "mid": 1.05, "def": 0.85, "gk": 0.95},
    "D": {"att": 0.78, "mid": 0.95, "def": 1.25, "gk": 1.10},
    "C": {"att": 0.90, "mid": 0.90, "def": 1.15, "gk": 1.05},
    "L": {"att": 1.15, "mid": 0.88, "def": 1.05, "gk": 1.00},
    "P": {"att": 0.95, "mid": 1.25, "def": 1.00, "gk": 1.00},
}


def _extraer_ratings_tacticos_club(equipo_id: str) -> dict:
    """
    Carga la plantilla del club una sola vez y genera los ratings de las cuatro líneas
    para cada una de las 6 tácticas (N, A, D, C, L, P).
    """
    eq_id = (equipo_id or "").strip().lower()
    ahora = time.time()
    if eq_id in _CACHE_RATINGS_TACTICOS and (ahora - _CACHE_RATINGS_TACTICOS[eq_id]["ts"]) < _CACHE_RATINGS_TACTICOS_EXPIRY:
        return _CACHE_RATINGS_TACTICOS[eq_id]["data"]

    ruta = _obtener_ruta_reciente_club(equipo_id)
    filas = cargar_jugadores(ruta) if ruta and ruta.exists() else []
    disponibles = []
    for f in filas:
        if not f or len(f) < 7:
            continue
        nom = f[0].strip()
        st = int(f[3]) if str(f[3]).lstrip("-").isdigit() else 1
        tk = int(f[4]) if str(f[4]).lstrip("-").isdigit() else 1
        ps = int(f[5]) if str(f[5]).lstrip("-").isdigit() else 1
        sh = int(f[6]) if str(f[6]).lstrip("-").isdigit() else 1
        inj = int(f[24]) if len(f) > 24 and str(f[24]).lstrip("-").isdigit() else 0
        sus = int(f[25]) if len(f) > 25 and str(f[25]).lstrip("-").isdigit() else 0
        fit = int(f[26]) if len(f) > 26 and str(f[26]).lstrip("-").isdigit() else 100
        if inj == 0 and sus == 0:
            pos = detectar_posicion_por_stats(st, tk, ps, sh)
            pot = potencial_jugador(st, tk, ps, sh)
            disponibles.append({
                "nombre": nom, "st": st, "tk": tk, "ps": ps, "sh": sh,
                "fit": fit, "pos": pos, "pot": pot
            })

    esquemas = {
        "N": {"df": 4, "mf": 4, "fw": 2},
        "A": {"df": 4, "mf": 3, "fw": 3},
        "D": {"df": 5, "mf": 3, "fw": 2},
        "C": {"df": 5, "mf": 4, "fw": 1},
        "L": {"df": 4, "mf": 4, "fw": 2},
        "P": {"df": 4, "mf": 5, "fw": 1},
    }

    res = {}
    for tac in TACTICAS_CLAVES:
        cfg = esquemas[tac]
        usados = set()
        gks = [j for j in disponibles if j["pos"] == "GK"]
        gks.sort(key=lambda j: -j["st"] * (j["fit"] / 100))
        gk = gks[0] if gks else None
        if gk:
            usados.add(gk["nombre"])

        dfs = [j for j in disponibles if j["pos"] in ("DF", "DM") and j["nombre"] not in usados]
        dfs.sort(key=lambda j: (-j["tk"] * (j["fit"] / 100), -j["pot"]))
        df_tit = dfs[:cfg["df"]]
        for d in df_tit:
            usados.add(d["nombre"])

        mfs = [j for j in disponibles if j["pos"] in ("MF", "AM", "DM") and j["nombre"] not in usados]
        mfs.sort(key=lambda j: (-j["ps"] * (j["fit"] / 100), -j["pot"]))
        mf_tit = mfs[:cfg["mf"]]
        for m in mf_tit:
            usados.add(m["nombre"])

        fws = [j for j in disponibles if j["pos"] in ("FW", "AM") and j["nombre"] not in usados]
        fws.sort(key=lambda j: (-j["sh"] * (j["fit"] / 100), -j["pot"]))
        fw_tit = fws[:cfg["fw"]]

        st_gk = gk["st"] if gk else 9
        fit_gk = (gk["fit"] / 100.0) if gk else 1.0
        pwr_gk = round(st_gk * fit_gk, 1)
        pwr_def = round(sum(d["tk"] * (d["fit"] / 100.0) for d in df_tit) + sum(m["tk"] * 0.25 for m in mf_tit), 1)
        pwr_mid = round(sum(m["ps"] * (m["fit"] / 100.0) for m in mf_tit) + sum(d["ps"] * 0.20 for d in df_tit) + sum(f["ps"] * 0.15 for f in fw_tit), 1)
        pwr_att = round(sum(f["sh"] * (f["fit"] / 100.0) for f in fw_tit) + sum(m["sh"] * 0.35 for m in mf_tit), 1)

        res[tac] = {
            "gk": pwr_gk, "def": pwr_def, "mid": pwr_mid, "att": pwr_att
        }
    _CACHE_RATINGS_TACTICOS[eq_id] = {"data": res, "ts": ahora}
    return res


def _simular_par_tactico(r_loc, r_vis, tac_l, tac_v, factor_campo="local", agresividad_local="N", agresividad_visitante="N", n_sims=120):
    """
    Simulación rápida de un emparejamiento táctico concreto para la matriz 6x6.
    """
    m_l = MOD_TAC_MATRIZ[tac_l]
    m_v = MOD_TAC_MATRIZ[tac_v]
    att_l = r_loc["att"] * m_l["att"]
    mid_l = r_loc["mid"] * m_l["mid"]
    def_l = r_loc["def"] * m_l["def"]
    gk_l = r_loc["gk"] * m_l["gk"]

    att_v = r_vis["att"] * m_v["att"]
    mid_v = r_vis["mid"] * m_v["mid"]
    def_v = r_vis["def"] * m_v["def"]
    gk_v = r_vis["gk"] * m_v["gk"]

    if tac_l == "C" and tac_v == "A":
        att_l *= 1.20
    if tac_v == "C" and tac_l == "A":
        att_v *= 1.20

    if factor_campo == "local":
        mid_l *= 1.07
        att_l *= 1.07
        def_l *= 1.03
    elif factor_campo == "visitante":
        mid_v *= 1.07
        att_v *= 1.07
        def_v *= 1.03

    ag_map = {"L": 15, "N": 20, "H": 25, "F": 30}
    val_ag_l = ag_map.get(str(agresividad_local).upper(), 20)
    val_ag_v = ag_map.get(str(agresividad_visitante).upper(), 20)
    def_l *= (1.0 + (val_ag_l - 20) * 0.015)
    def_v *= (1.0 + (val_ag_v - 20) * 0.015)

    vic_l, emp, vic_v = 0, 0, 0
    tot_gl, tot_gv = 0, 0
    tot_pos_l = 0.0

    sum_mid = max(10.0, mid_l + mid_v)
    base_pos = (mid_l / sum_mid) * 100.0

    for _ in range(n_sims):
        pos_l = max(28.0, min(72.0, base_pos + random.gauss(0, 3.2)))
        pos_v = 100.0 - pos_l
        tot_pos_l += pos_l

        ocasiones = random.randint(10, 16)
        peso_l = (pos_l / 100.0) * (max(5.0, att_l) / max(5.0, def_v))
        peso_v = (pos_v / 100.0) * (max(5.0, att_v) / max(5.0, def_l))
        tot_p = max(0.001, peso_l + peso_v)

        c_l = math.floor(ocasiones * (peso_l / tot_p))
        c_v = math.floor(ocasiones * (peso_v / tot_p))

        gl = 0
        for _ in range(max(2, c_l)):
            prec = min(0.75, max(0.25, 0.45 + (att_l - def_v) * 0.008))
            if random.random() < prec:
                pg = min(0.48, max(0.10, 0.28 + (att_l * 0.05 - gk_v * 0.04)))
                if random.random() < pg:
                    gl += 1

        gv = 0
        for _ in range(max(2, c_v)):
            prec_v = min(0.75, max(0.25, 0.45 + (att_v - def_l) * 0.008))
            if random.random() < prec_v:
                pg_v = min(0.48, max(0.10, 0.28 + (att_v * 0.05 - gk_l * 0.04)))
                if random.random() < pg_v:
                    gv += 1

        tot_gl += gl
        tot_gv += gv
        if gl > gv:
            vic_l += 1
        elif gl < gv:
            vic_v += 1
        else:
            emp += 1

    p_l = round((vic_l / n_sims) * 100.0, 1)
    p_e = round((emp / n_sims) * 100.0, 1)
    p_v = round((vic_v / n_sims) * 100.0, 1)
    diff = 100.0 - (p_l + p_e + p_v)
    if abs(diff) > 0.01:
        p_e = round(p_e + diff, 1)

    balance = round(p_l - p_v, 1)
    pts_esp_loc = round((vic_l * 3 + emp * 1) / n_sims, 2)
    pts_esp_vis = round((vic_v * 3 + emp * 1) / n_sims, 2)

    return {
        "vic_local": p_l,
        "empate": p_e,
        "vic_visitante": p_v,
        "balance": balance,
        "pts_esp_loc": pts_esp_loc,
        "pts_esp_vis": pts_esp_vis,
        "xg_local": round(tot_gl / n_sims, 2),
        "xg_vis": round(tot_gv / n_sims, 2),
        "pos_local": round(tot_pos_l / n_sims, 1),
    }


def calcular_matriz_tactica(
    equipo_local_id: str,
    equipo_visitante_id: str,
    tactica_actual_local: str = "N",
    tactica_actual_visitante: str = "N",
    factor_campo: str = "local",
    agresividad_local: str = "N",
    agresividad_visitante: str = "N",
    n_sims: int = 120,
) -> dict:
    """
    Genera el heatmap estocástico de las 36 combinaciones tácticas (6x6) y evalúa
    la contratáctica óptima para el mánager local y visitante.
    """
    cache_key = (
        (equipo_local_id or "").strip().lower(),
        (equipo_visitante_id or "").strip().lower(),
        (tactica_actual_local or "N").strip().upper(),
        (tactica_actual_visitante or "N").strip().upper(),
        (factor_campo or "local").strip().lower(),
        str(agresividad_local or "N").strip().upper(),
        str(agresividad_visitante or "N").strip().upper(),
        n_sims,
    )
    ahora = time.time()
    if cache_key in _CACHE_MATRIZ_TACTICA and (ahora - _CACHE_MATRIZ_TACTICA[cache_key]["ts"]) < _CACHE_MATRIZ_TACTICA_EXPIRY:
        return _CACHE_MATRIZ_TACTICA[cache_key]["data"]

    t0 = time.time()
    ratings_loc = _extraer_ratings_tacticos_club(equipo_local_id)
    ratings_vis = _extraer_ratings_tacticos_club(equipo_visitante_id)

    tac_act_l = (tactica_actual_local or "N").strip().upper()
    tac_act_v = (tactica_actual_visitante or "N").strip().upper()
    if tac_act_l not in TACTICAS_CLAVES:
        tac_act_l = "N"
    if tac_act_v not in TACTICAS_CLAVES:
        tac_act_v = "N"

    matriz = {}
    for tl in TACTICAS_CLAVES:
        matriz[tl] = {}
        for tv in TACTICAS_CLAVES:
            matriz[tl][tv] = _simular_par_tactico(
                ratings_loc[tl], ratings_vis[tv], tl, tv,
                factor_campo=factor_campo,
                agresividad_local=agresividad_local,
                agresividad_visitante=agresividad_visitante,
                n_sims=n_sims
            )

    # 1. Asesor para Local frente a la táctica actual del rival
    opciones_loc = []
    base_n_loc = matriz["N"][tac_act_v]
    for tl in TACTICAS_CLAVES:
        celda = matriz[tl][tac_act_v]
        opciones_loc.append({
            "tactica": tl,
            "info": TACTICAS_INFO[tl],
            "vic_local": celda["vic_local"],
            "balance": celda["balance"],
            "pts_esp": celda["pts_esp_loc"],
            "xg_loc": celda["xg_local"],
            "xg_vis": celda["xg_vis"],
            "delta_vic_vs_n": round(celda["vic_local"] - base_n_loc["vic_local"], 1),
            "delta_pts_vs_n": round(celda["pts_esp_loc"] - base_n_loc["pts_esp_loc"], 2),
        })

    opciones_loc.sort(key=lambda x: (-x["pts_esp"], -x["vic_local"]))
    mejor_loc = opciones_loc[0]

    # Asesor para Visitante frente a la táctica actual del local
    opciones_vis = []
    base_n_vis = matriz[tac_act_l]["N"]
    for tv in TACTICAS_CLAVES:
        celda = matriz[tac_act_l][tv]
        opciones_vis.append({
            "tactica": tv,
            "info": TACTICAS_INFO[tv],
            "vic_vis": celda["vic_visitante"],
            "balance": -celda["balance"],
            "pts_esp": celda["pts_esp_vis"],
            "xg_loc": celda["xg_local"],
            "xg_vis": celda["xg_vis"],
            "delta_vic_vs_n": round(celda["vic_visitante"] - base_n_vis["vic_visitante"], 1),
        })
    opciones_vis.sort(key=lambda x: (-x["pts_esp"], -x["vic_vis"]))
    mejor_vis = opciones_vis[0]

    # Diagnóstico táctico específico y auténtico ESMS
    rival_tac_nom = TACTICAS_INFO[tac_act_v]["nombre"]
    optima_nom = mejor_loc["info"]["nombre"]
    delta_v = mejor_loc["delta_vic_vs_n"]

    explicaciones = {
        "A": {
            "C": "Tu rival juega en Ataque volcado (A). La táctica Contraataque (C) explota los huecos a la espalda de su zaga con transiciones letales (+20% de pegada ofensiva por bonus ESMS).",
            "D": "Frente al acoso ofensivo rival (A), formar un Catenaccio (D) densifica tu área y reduce drásticamente sus opciones de remate limpio.",
        },
        "D": {
            "P": "El rival se encierra en bloque bajo (D). Plantear Posesión (P) amasa el balón pacientemente para hallar fisuras entre líneas sin rifar el cuero.",
            "A": "Contra una defensa cerrada (D), Ataque (A) acumula más efectivos en el área rival para forzar rechaces, centros y ocasiones.",
        },
        "C": {
            "D": "El adversario busca salir al contragolpe (C). Un bloque bajo (D) no concede metros a la espalda de tus centrales y desactiva su velocidad.",
            "N": "Una estructura equilibrada (N) frena la salida rival manteniendo solidez en el mediocampo sin desguarnecerte.",
        },
        "P": {
            "L": "Frente a un equipo combinativo (P), Balón Largo (L) salta su línea de presión en el medio para descargar balones directos sobre el área.",
            "A": "Presionar arriba con Ataque (A) asfixia la salida de balón del rival posesivo y fuerza pérdidas comprometedoras en campo propio.",
        },
        "L": {
            "D": "Ante el juego directo por alto (L), blindar el juego aéreo con Defensa (D) neutraliza sus peinadas y segundas jugadas.",
            "P": "Bajar el balón al piso con Posesión (P) impone un tempo pausado que desactiva el ritmo vertical de balón largo del contrario.",
        },
        "N": {
            "A": "Frente a un esquema Equilibrado (N), la agresividad ofensiva de Ataque (A) inclina el caudal de disparos a tu favor.",
            "P": "Imponer un mayor porcentaje de pases con Posesión (P) te otorga la iniciativa y el control territorial del encuentro.",
            "C": "Aguardar en Contraataque (C) atrae al rival equilibrado para sorprenderlo con transiciones verticales rápidas.",
        }
    }

    detalle_exp = explicaciones.get(tac_act_v, {}).get(mejor_loc["tactica"])
    if not detalle_exp:
        detalle_exp = f"La formación {optima_nom} ({mejor_loc['info']['esquema']}) es la que mejor rentabiliza tus puntos esperados frente al esquema {rival_tac_nom} rival."

    resumen_asesor = {
        "rival_tactica": tac_act_v,
        "rival_tactica_nombre": rival_tac_nom,
        "tactica_recomendada": mejor_loc["tactica"],
        "tactica_recomendada_nombre": optima_nom,
        "esquema_recomendado": mejor_loc["info"]["esquema"],
        "vic_esperada": mejor_loc["vic_local"],
        "pts_esperados": mejor_loc["pts_esp"],
        "delta_vic_vs_n": delta_v,
        "explicacion": detalle_exp,
        "es_actual_optima": (mejor_loc["tactica"] == tac_act_l),
        # perspectiva visitante
        "visitante_recomendada": mejor_vis["tactica"],
        "visitante_recomendada_nombre": mejor_vis["info"]["nombre"],
        "visitante_vic_esperada": mejor_vis["vic_vis"],
    }

    t1 = time.time()
    resultado = {
        "tacticas_info": TACTICAS_INFO,
        "tacticas_orden": TACTICAS_CLAVES,
        "matriz": matriz,
        "asesor": resumen_asesor,
        "tactica_actual_local": tac_act_l,
        "tactica_actual_visitante": tac_act_v,
        "tiempo_ms": round((t1 - t0) * 1000, 1),
    }
    _CACHE_MATRIZ_TACTICA[cache_key] = {"data": resultado, "ts": ahora}
    return resultado


def simular_enfrentamiento_monte_carlo(
    equipo_local_id: str,
    equipo_visitante_id: str,
    tactica_local: str = "N",
    tactica_visitante: str = "N",
    agresividad_local: str = "N",
    agresividad_visitante: str = "N",
    factor_campo: str = "local",
    num_simulaciones: int = 500,
    titulares_local: list[str] = None,
    titulares_visitante: list[str] = None,
) -> dict:
    """
    Ejecuta el motor estocástico Monte Carlo de ESMS con N iteraciones.
    Devuelve probabilidades, marcadores más repetidos, Expected Goals (xG),
    duelos clave y estadísticas proyectadas.
    """
    eq_loc_id = (equipo_local_id or "fcb").strip().lower()
    eq_vis_id = (equipo_visitante_id or "rma").strip().lower()

    if eq_loc_id not in equipos_liga or eq_loc_id == "lib":
        eq_loc_id = "fcb"
    if eq_vis_id not in equipos_liga or eq_vis_id == "lib":
        eq_vis_id = "rma"

    if eq_loc_id == eq_vis_id:
        eq_vis_id = "rma" if eq_loc_id != "rma" else "fcb"

    num_simulaciones = max(50, min(2000, int(num_simulaciones or 500)))

    tactica_loc = (tactica_local or "N").strip().upper()
    tactica_vis = (tactica_visitante or "N").strip().upper()

    custom_loc_key = tuple(titulares_local) if isinstance(titulares_local, (list, tuple)) else (tuple(titulares_local.split(',')) if isinstance(titulares_local, str) else None)
    custom_vis_key = tuple(titulares_visitante) if isinstance(titulares_visitante, (list, tuple)) else (tuple(titulares_visitante.split(',')) if isinstance(titulares_visitante, str) else None)

    cache_key = (
        eq_loc_id, eq_vis_id,
        tactica_loc, tactica_vis,
        str(agresividad_local).upper(), str(agresividad_visitante).upper(),
        (factor_campo or "local").strip().lower(), num_simulaciones,
        custom_loc_key, custom_vis_key,
    )
    ahora = time.time()
    if cache_key in _CACHE_SIM_PREDICCION and (ahora - _CACHE_SIM_PREDICCION[cache_key]["ts"]) < _CACHE_SIM_PREDICCION_EXPIRY:
        return _CACHE_SIM_PREDICCION[cache_key]["data"]

    # 1. Modificadores Tácticos ESMS

    # Cargar datos enriquecidos de ambos clubes según esquema táctico
        # Cargar datos enriquecidos de ambos clubes según esquema táctico y once personalizado si aplica
    eq_loc = cargar_datos_club_simulador(eq_loc_id, tactica=tactica_loc, titulares_custom=titulares_local)
    eq_vis = cargar_datos_club_simulador(eq_vis_id, tactica=tactica_vis, titulares_custom=titulares_visitante)

    # Ratings base
    rb_loc = eq_loc["ratings_base"]
    rb_vis = eq_vis["ratings_base"]

    pwr_gk_loc = rb_loc["porteria"]
    pwr_def_loc = rb_loc["defensa"]
    pwr_mid_loc = rb_loc["mediocampo"]
    pwr_att_loc = rb_loc["delantera"]

    pwr_gk_vis = rb_vis["porteria"]
    pwr_def_vis = rb_vis["defensa"]
    pwr_mid_vis = rb_vis["mediocampo"]
    pwr_att_vis = rb_vis["delantera"]

    mod_tac = {
        "N": {"att": 1.00, "mid": 1.00, "def": 1.00, "gk": 1.00, "contra": 1.0},
        "A": {"att": 1.22, "mid": 1.05, "def": 0.85, "gk": 0.95, "contra": 0.8},
        "D": {"att": 0.78, "mid": 0.95, "def": 1.25, "gk": 1.10, "contra": 1.0},
        "C": {"att": 0.90, "mid": 0.90, "def": 1.15, "gk": 1.05, "contra": 1.35},
        "L": {"att": 1.15, "mid": 0.88, "def": 1.05, "gk": 1.00, "contra": 1.1},
        "P": {"att": 0.95, "mid": 1.25, "def": 1.00, "gk": 1.00, "contra": 0.9},
    }

    t_loc_m = mod_tac.get(tactica_loc, mod_tac["N"])
    t_vis_m = mod_tac.get(tactica_vis, mod_tac["N"])

    pwr_att_loc *= t_loc_m["att"]
    pwr_mid_loc *= t_loc_m["mid"]
    pwr_def_loc *= t_loc_m["def"]
    pwr_gk_loc *= t_loc_m["gk"]

    pwr_att_vis *= t_vis_m["att"]
    pwr_mid_vis *= t_vis_m["mid"]
    pwr_def_vis *= t_vis_m["def"]
    pwr_gk_vis *= t_vis_m["gk"]

    # Dinámica Táctica Especial: Si rival ataca con A y yo juego con C, contragolpes letales
    if tactica_loc == "C" and tactica_vis == "A":
        pwr_att_loc *= 1.20
    if tactica_vis == "C" and tactica_loc == "A":
        pwr_att_vis *= 1.20

    # 2. Factor Campo
    factor_campo = (factor_campo or "local").strip().lower()
    if factor_campo == "local":
        pwr_mid_loc *= 1.07
        pwr_att_loc *= 1.07
        pwr_def_loc *= 1.03
    elif factor_campo == "visitante":
        pwr_mid_vis *= 1.07
        pwr_att_vis *= 1.07
        pwr_def_vis *= 1.03

    # 3. Agresividad ESMS
    ag_loc_map = {"L": 15, "N": 20, "H": 25, "F": 30}
    ag_vis_map = {"L": 15, "N": 20, "H": 25, "F": 30}
    val_ag_loc = ag_loc_map.get(str(agresividad_local).upper(), 20)
    val_ag_vis = ag_vis_map.get(str(agresividad_visitante).upper(), 20)

    # Mayor agresividad aumenta el robo de balón (Tk) pero eleva el riesgo de tarjetas y penaltis
    mult_ag_def_loc = 1.0 + (val_ag_loc - 20) * 0.015
    mult_ag_def_vis = 1.0 + (val_ag_vis - 20) * 0.015
    pwr_def_loc *= mult_ag_def_loc
    pwr_def_vis *= mult_ag_def_vis

    # 4. Bucle Monte Carlo
    victorias_loc = 0
    empates = 0
    victorias_vis = 0

    total_goles_loc = 0
    total_goles_vis = 0

    total_tiros_loc = 0
    total_tiros_vis = 0
    total_tiros_puerta_loc = 0
    total_tiros_puerta_vis = 0

    total_paradas_loc = 0
    total_paradas_vis = 0

    total_faltas_loc = 0
    total_faltas_vis = 0
    total_amarillas_loc = 0
    total_amarillas_vis = 0
    total_rojas_loc = 0
    total_rojas_vis = 0

    total_pos_loc = 0.0

    partidos_ambos_marcan = 0
    partidos_over_1_5 = 0
    partidos_over_2_5 = 0
    partidos_over_3_5 = 0
    partidos_porteria_cero_loc = 0
    partidos_porteria_cero_vis = 0

    conteo_marcadores = Counter()

    # Ratios de posesión esperada
    sum_mid = max(10.0, pwr_mid_loc + pwr_mid_vis)
    base_pos_loc = (pwr_mid_loc / sum_mid) * 100.0

    # Probabilidades base por ocasión según el motor ESMS
    for _ in range(num_simulaciones):
        # Ruido de posesión del partido (~ campana de Gauss)
        ruido_pos = random.gauss(0, 3.2)
        pos_partido_loc = max(28.0, min(72.0, base_pos_loc + ruido_pos))
        pos_partido_vis = 100.0 - pos_partido_loc
        total_pos_loc += pos_partido_loc

        # Ocasiones de gol generadas (media ~ 10-15 ocasiones totales distribuidas)
        ocasiones_base = random.randint(10, 16)
        peso_loc = (pos_partido_loc / 100.0) * (max(5.0, pwr_att_loc) / max(5.0, pwr_def_vis))
        peso_vis = (pos_partido_vis / 100.0) * (max(5.0, pwr_att_vis) / max(5.0, pwr_def_loc))
        tot_peso = max(0.001, peso_loc + peso_vis)

        chances_loc = math.floor(ocasiones_base * (peso_loc / tot_peso))
        chances_vis = math.floor(ocasiones_base * (peso_vis / tot_peso))

        # Simular tiros y goles del Local
        goles_loc = 0
        tiros_loc = 0
        tiros_p_loc = 0
        for _ in range(max(2, chances_loc)):
            tiros_loc += 1
            # ¿Es a puerta?
            ratio_precision = min(0.75, max(0.25, 0.45 + (pwr_att_loc - pwr_def_vis) * 0.008))
            if random.random() < ratio_precision:
                tiros_p_loc += 1
                # Duelo Disparo vs Parada Portero Visitante
                # ESMS+: Si Sh atacante + azar > St portero
                prob_gol = min(0.48, max(0.10, 0.28 + (pwr_att_loc * 0.05 - pwr_gk_vis * 0.04)))
                if random.random() < prob_gol:
                    goles_loc += 1
                else:
                    total_paradas_vis += 1

        # Penalti por agresividad visitante
        if val_ag_vis > 20 and random.random() < (val_ag_vis - 20) * 0.012:
            tiros_loc += 1
            tiros_p_loc += 1
            if random.random() < 0.76:  # Conversión media de penaltis
                goles_loc += 1

        # Simular tiros y goles del Visitante
        goles_vis = 0
        tiros_vis = 0
        tiros_p_vis = 0
        for _ in range(max(2, chances_vis)):
            tiros_vis += 1
            ratio_precision_vis = min(0.75, max(0.25, 0.45 + (pwr_att_vis - pwr_def_loc) * 0.008))
            if random.random() < ratio_precision_vis:
                tiros_p_vis += 1
                prob_gol_vis = min(0.48, max(0.10, 0.28 + (pwr_att_vis * 0.05 - pwr_gk_loc * 0.04)))
                if random.random() < prob_gol_vis:
                    goles_vis += 1
                else:
                    total_paradas_loc += 1

        # Penalti por agresividad local
        if val_ag_loc > 20 and random.random() < (val_ag_loc - 20) * 0.012:
            tiros_vis += 1
            tiros_p_vis += 1
            if random.random() < 0.76:
                goles_vis += 1

        # Tarjetas y faltas estimadas
        faltas_l = int(random.gauss(10 + (val_ag_loc - 20) * 0.7, 2.5))
        faltas_v = int(random.gauss(10 + (val_ag_vis - 20) * 0.7, 2.5))
        total_faltas_loc += max(4, faltas_l)
        total_faltas_vis += max(4, faltas_v)

        amarillas_l = int(random.gauss(1.5 + (val_ag_loc - 20) * 0.18, 0.9))
        amarillas_v = int(random.gauss(1.5 + (val_ag_vis - 20) * 0.18, 0.9))
        total_amarillas_loc += max(0, amarillas_l)
        total_amarillas_vis += max(0, amarillas_v)

        if val_ag_loc > 20 and random.random() < (val_ag_loc - 20) * 0.015:
            total_rojas_loc += 1
        if val_ag_vis > 20 and random.random() < (val_ag_vis - 20) * 0.015:
            total_rojas_vis += 1

        # Registrar resultado
        total_goles_loc += goles_loc
        total_goles_vis += goles_vis
        total_tiros_loc += tiros_loc
        total_tiros_vis += tiros_vis
        total_tiros_puerta_loc += tiros_p_loc
        total_tiros_puerta_vis += tiros_p_vis

        conteo_marcadores[f"{goles_loc}-{goles_vis}"] += 1

        if goles_loc > goles_vis:
            victorias_loc += 1
        elif goles_loc < goles_vis:
            victorias_vis += 1
        else:
            empates += 1

        if goles_loc > 0 and goles_vis > 0:
            partidos_ambos_marcan += 1
        tot_goles_partido = goles_loc + goles_vis
        if tot_goles_partido >= 2:
            partidos_over_1_5 += 1
        if tot_goles_partido >= 3:
            partidos_over_2_5 += 1
        if tot_goles_partido >= 4:
            partidos_over_3_5 += 1

        if goles_vis == 0:
            partidos_porteria_cero_loc += 1
        if goles_loc == 0:
            partidos_porteria_cero_vis += 1

    # Porcentajes y medias finales
    pct_vic_loc = round((victorias_loc / num_simulaciones) * 100.0, 1)
    pct_empate = round((empates / num_simulaciones) * 100.0, 1)
    pct_vic_vis = round((victorias_vis / num_simulaciones) * 100.0, 1)

    # Ajuste para sumar exactamente 100%
    diff_pct = 100.0 - (pct_vic_loc + pct_empate + pct_vic_vis)
    if abs(diff_pct) > 0.01:
        pct_empate = round(pct_empate + diff_pct, 1)

    xg_loc = round(total_goles_loc / num_simulaciones, 2)
    xg_vis = round(total_goles_vis / num_simulaciones, 2)

    top_marcadores = []
    for marc, cnt in conteo_marcadores.most_common(6):
        pct = round((cnt / num_simulaciones) * 100.0, 1)
        top_marcadores.append({
            "marcador": marc,
            "repeticiones": cnt,
            "probabilidad": pct,
        })

    # Goleadores probables y curva temporal de goles (Fase 4)
    goleadores_probables = {
        "local": calcular_goleadores_probables(eq_loc, xg_loc),
        "visitante": calcular_goleadores_probables(eq_vis, xg_vis),
    }

    avg_fit_loc = sum(p.get("fit", 100) for p in eq_loc.get("once_titular", [])) / max(1, len(eq_loc.get("once_titular", [])))
    avg_fit_vis = sum(p.get("fit", 100) for p in eq_vis.get("once_titular", [])) / max(1, len(eq_vis.get("once_titular", [])))

    curva_temporal = calcular_curva_temporal_goles(
        xg_loc=xg_loc,
        xg_vis=xg_vis,
        fit_loc=avg_fit_loc,
        fit_vis=avg_fit_vis,
        ag_loc=agresividad_local,
        ag_vis=agresividad_visitante,
    )

    # Duelos clave y H2H
    duelos_clave = calcular_duelos_clave(eq_loc, eq_vis, pct_vic_loc, pct_vic_vis)
    h2h_partidos = buscar_h2h_historico(eq_loc_id, eq_vis_id)

    # Diagnóstico táctico
    tacticas_nombres = {
        "N": "Normal (Equilibrada)",
        "A": "Ataque (Ofensiva total)",
        "D": "Defensa (Catenaccio y bloque bajo)",
        "C": "Contraataque (Transición rápida)",
        "L": "Balón Largo (Juego directo aéreo)",
        "P": "Posesión / Pases (Control de balón)",
    }

    if pct_vic_loc >= 55.0:
        diagnostico = f"Pronóstico favorable para {eq_loc['nombre']} ({pct_vic_loc}%). Su mayor volumen ofensivo y el factor campo inclinan la balanza."
    elif pct_vic_vis >= 55.0:
        diagnostico = f"Pronóstico favorable para {eq_vis['nombre']} ({pct_vic_vis}%). La calidad y pegada visitante les otorgan el papel de favoritos."
    elif pct_empate >= 35.0 or abs(pct_vic_loc - pct_vic_vis) <= 6.0:
        diagnostico = f"Máxima igualdad previsible. Se espera un choque de trincheras muy disputado ({pct_empate}% probabilidad de tablas)."
    else:
        equipo_lider = eq_loc['nombre'] if pct_vic_loc > pct_vic_vis else eq_vis['nombre']
        pct_lider = max(pct_vic_loc, pct_vic_vis)
        diagnostico = f"Ligera ventaja para {equipo_lider} ({pct_lider}%), aunque el partido se decidirá en los detalles de las áreas."

    # Matriz Táctica 6x6 & Asesor Inteligente de Contratáctica
    matriz_tactica = calcular_matriz_tactica(
        equipo_local_id=eq_loc_id,
        equipo_visitante_id=eq_vis_id,
        tactica_actual_local=tactica_loc,
        tactica_actual_visitante=tactica_vis,
        factor_campo=factor_campo,
        agresividad_local=agresividad_local,
        agresividad_visitante=agresividad_visitante,
    )

    resultado = {
        "status": "ok",
        "config": {
            "equipo_local_id": eq_loc_id,
            "equipo_visitante_id": eq_vis_id,
            "tactica_local": tactica_loc,
            "tactica_visitante": tactica_vis,
            "tactica_local_nombre": tacticas_nombres.get(tactica_loc, tactica_loc),
            "tactica_visitante_nombre": tacticas_nombres.get(tactica_vis, tactica_vis),
            "agresividad_local": agresividad_local,
            "agresividad_visitante": agresividad_visitante,
            "factor_campo": factor_campo,
            "num_simulaciones": num_simulaciones,
            "titulares_personalizados_local": bool(eq_loc.get("es_once_personalizado")),
            "titulares_personalizados_visitante": bool(eq_vis.get("es_once_personalizado")),
        },
        "equipos": {
            "local": eq_loc,
            "visitante": eq_vis,
        },
        "probabilidades": {
            "victoria_local": pct_vic_loc,
            "empate": pct_empate,
            "victoria_visitante": pct_vic_vis,
        },
        "xg": {
            "local": xg_loc,
            "visitante": xg_vis,
            "total": round(xg_loc + xg_vis, 2),
        },
        "top_marcadores": top_marcadores,
        "mercados_estadisticos": {
            "ambos_marcan": round((partidos_ambos_marcan / num_simulaciones) * 100.0, 1),
            "over_1_5": round((partidos_over_1_5 / num_simulaciones) * 100.0, 1),
            "over_2_5": round((partidos_over_2_5 / num_simulaciones) * 100.0, 1),
            "over_3_5": round((partidos_over_3_5 / num_simulaciones) * 100.0, 1),
            "porteria_cero_local": round((partidos_porteria_cero_loc / num_simulaciones) * 100.0, 1),
            "porteria_cero_visitante": round((partidos_porteria_cero_vis / num_simulaciones) * 100.0, 1),
        },
        "medias_partido": {
            "posesion_local": round(total_pos_loc / num_simulaciones, 1),
            "posesion_visitante": round(100.0 - (total_pos_loc / num_simulaciones), 1),
            "tiros_local": round(total_tiros_loc / num_simulaciones, 1),
            "tiros_visitante": round(total_tiros_vis / num_simulaciones, 1),
            "tiros_puerta_local": round(total_tiros_puerta_loc / num_simulaciones, 1),
            "tiros_puerta_visitante": round(total_tiros_puerta_vis / num_simulaciones, 1),
            "paradas_portero_local": round(total_paradas_loc / num_simulaciones, 1),
            "paradas_portero_visitante": round(total_paradas_vis / num_simulaciones, 1),
            "faltas_local": round(total_faltas_loc / num_simulaciones, 1),
            "faltas_visitante": round(total_faltas_vis / num_simulaciones, 1),
            "amarillas_local": round(total_amarillas_loc / num_simulaciones, 1),
            "amarillas_visitante": round(total_amarillas_vis / num_simulaciones, 1),
            "rojas_total": round((total_rojas_loc + total_rojas_vis) / num_simulaciones, 2),
        },
        "duelos_clave": duelos_clave,
        "goleadores_probables": goleadores_probables,
        "desglose_temporal": curva_temporal,
        "h2h_historico": h2h_partidos,
        "h2h": h2h_partidos,
        "diagnostico": diagnostico,
        "matriz_tactica": matriz_tactica,
    }
    _CACHE_SIM_PREDICCION[cache_key] = {"data": resultado, "ts": ahora}
    return resultado





def calcular_goleadores_probables(club_data: dict, team_xg: float) -> list[dict]:
    """
    Estima la probabilidad individual de marcar gol (Any-Time Goalscorer) y el xG proyectado
    para cada jugador de campo titular basándose en su atributo Sh, posición táctica,
    condición física (Fit) y goles previos en la temporada.
    """
    titulares = club_data.get("once_titular", [])
    campo = [p for p in titulares if p["pos"] != "GK"]
    if not campo:
        return []

    pos_mult = {
        "FW": 2.6,
        "AM": 1.7,
        "MF": 1.1,
        "DM": 0.6,
        "DF": 0.45,
    }

    pesos = []
    for p in campo:
        sh_eff = max(1.0, p["sh"] * (p["fit"] / 100.0))
        mult = pos_mult.get(p["pos"], 1.0)
        gls = p.get("gls", 0)
        gls_weight = 1.0 + min(0.6, gls * 0.04)
        peso = (sh_eff ** 1.32) * mult * gls_weight
        pesos.append((p, peso))

    tot_peso = sum(w for _, w in pesos) or 1.0

    ranking = []
    for p, w in pesos:
        share = w / tot_peso
        xg_indiv = round(team_xg * share, 2)
        # Distribución de Poisson para al menos un gol: P(X >= 1) = 1 - exp(-xg_indiv)
        prob = round((1.0 - math.exp(-xg_indiv)) * 100.0, 1)
        ranking.append({
            "nombre": p["nombre"],
            "nombre_clean": p["nombre_clean"],
            "foto": p["foto"],
            "pos": p["pos"],
            "sh": p["sh"],
            "gls": p.get("gls", 0),
            "fit": p["fit"],
            "probabilidad": prob,
            "xg_estimado": xg_indiv,
        })

    ranking.sort(key=lambda x: (-x["probabilidad"], -x["xg_estimado"]))
    return ranking[:5]


def calcular_curva_temporal_goles(
    xg_loc: float,
    xg_vis: float,
    fit_loc: float,
    fit_vis: float,
    ag_loc: str = "N",
    ag_vis: str = "N"
) -> dict:
    """
    Calcula la distribución esperada de goles por cuartos de hora (1'-15', 16'-30', etc.)
    modulada por el impacto de la fatiga en el segundo tiempo y la agresividad táctica.
    """
    tramos_base = [
        {"id": "1-15", "label": "1' - 15'", "peso": 0.12},
        {"id": "16-30", "label": "16' - 30'", "peso": 0.15},
        {"id": "31-45", "label": "31' - 45'", "peso": 0.18},
        {"id": "46-60", "label": "46' - 60'", "peso": 0.15},
        {"id": "61-75", "label": "61' - 75'", "peso": 0.18},
        {"id": "76-90", "label": "76' - 90'", "peso": 0.22},
    ]

    ag_val_l = {"L": 15, "N": 20, "H": 25, "F": 30}.get(str(ag_loc).upper(), 20)
    ag_val_v = {"L": 15, "N": 20, "H": 25, "F": 30}.get(str(ag_vis).upper(), 20)

    # El cansancio rival o la agresividad alta incrementan el peligro en el tramo final (61'-90')
    late_fatigue_mod_loc = 1.0 + max(0.0, (100.0 - fit_vis) * 0.005) + (ag_val_v - 20) * 0.009
    late_fatigue_mod_vis = 1.0 + max(0.0, (100.0 - fit_loc) * 0.005) + (ag_val_l - 20) * 0.009

    tramos = []
    tot_peso_l = 0.0
    tot_peso_v = 0.0

    for idx, t in enumerate(tramos_base):
        mult_l = 1.0
        mult_v = 1.0
        if idx >= 4:
            mult_l = late_fatigue_mod_loc
            mult_v = late_fatigue_mod_vis

        p_l = t["peso"] * mult_l
        p_v = t["peso"] * mult_v
        tot_peso_l += p_l
        tot_peso_v += p_v
        tramos.append({
            "tramo": t["label"],
            "raw_l": p_l,
            "raw_v": p_v,
        })

    max_danger_tramo = None
    max_tot_xg = -1.0

    resultado_tramos = []
    for tr in tramos:
        pct_l = round((tr["raw_l"] / tot_peso_l) * 100.0, 1)
        pct_v = round((tr["raw_v"] / tot_peso_v) * 100.0, 1)
        xg_l = round(xg_loc * (pct_l / 100.0), 2)
        xg_v = round(xg_vis * (pct_v / 100.0), 2)
        tot_tr_xg = xg_l + xg_v

        if tot_tr_xg > max_tot_xg:
            max_tot_xg = tot_tr_xg
            max_danger_tramo = tr["tramo"]

        resultado_tramos.append({
            "tramo": tr["tramo"],
            "pct_goles_local": pct_l,
            "pct_goles_visitante": pct_v,
            "xg_local": xg_l,
            "xg_visitante": xg_v,
            "xg_total": round(tot_tr_xg, 2),
        })

    return {
        "tramos": resultado_tramos,
        "tramo_mas_peligroso": max_danger_tramo,
        "xg_tramo_critico": round(max_tot_xg, 2),
    }


def simular_partido_en_vivo_90min(
    equipo_local_id: str,
    equipo_visitante_id: str,
    tactica_local: str = "N",
    tactica_visitante: str = "N",
    agresividad_local: str = "N",
    agresividad_visitante: str = "N",
    factor_campo: str = "local",
    titulares_local: list[str] = None,
    titulares_visitante: list[str] = None,
) -> dict:
    """
    Simula un partido individual minuto a minuto (90 min) de forma estocástica
    con el motor ESMS, generando la crónica completa con incidencias en directo
    (goles, paradas, faltas, tarjetas, ocasiones) y nombres reales de los futbolistas.
    """
    eq_loc_id = (equipo_local_id or "fcb").strip().lower()
    eq_vis_id = (equipo_visitante_id or "rma").strip().lower()

    if eq_loc_id not in equipos_liga or eq_loc_id == "lib":
        eq_loc_id = "fcb"
    if eq_vis_id not in equipos_liga or eq_vis_id == "lib":
        eq_vis_id = "rma"
    if eq_loc_id == eq_vis_id:
        eq_vis_id = "rma" if eq_loc_id != "rma" else "fcb"

    tac_loc = (tactica_local or "N").strip().upper()
    tac_vis = (tactica_visitante or "N").strip().upper()

    loc = cargar_datos_club_simulador(eq_loc_id, tactica=tac_loc, titulares_custom=titulares_local)
    vis = cargar_datos_club_simulador(eq_vis_id, tactica=tac_vis, titulares_custom=titulares_visitante)

    rb_loc = loc["ratings_base"]
    rb_vis = vis["ratings_base"]

    mod_tac = {
        "N": {"att": 1.00, "mid": 1.00, "def": 1.00, "gk": 1.00},
        "A": {"att": 1.22, "mid": 1.05, "def": 0.85, "gk": 0.95},
        "D": {"att": 0.78, "mid": 0.95, "def": 1.25, "gk": 1.10},
        "C": {"att": 0.90, "mid": 0.90, "def": 1.15, "gk": 1.05},
        "L": {"att": 1.15, "mid": 0.88, "def": 1.05, "gk": 1.00},
        "P": {"att": 0.95, "mid": 1.25, "def": 1.00, "gk": 1.00},
    }
    m_loc = mod_tac.get(tac_loc, mod_tac["N"])
    m_vis = mod_tac.get(tac_vis, mod_tac["N"])

    pwr_gk_loc = rb_loc["porteria"] * m_loc["gk"]
    pwr_def_loc = rb_loc["defensa"] * m_loc["def"]
    pwr_mid_loc = rb_loc["mediocampo"] * m_loc["mid"]
    pwr_att_loc = rb_loc["delantera"] * m_loc["att"]

    pwr_gk_vis = rb_vis["porteria"] * m_vis["gk"]
    pwr_def_vis = rb_vis["defensa"] * m_vis["def"]
    pwr_mid_vis = rb_vis["mediocampo"] * m_vis["mid"]
    pwr_att_vis = rb_vis["delantera"] * m_vis["att"]

    if tac_loc == "C" and tac_vis == "A":
        pwr_att_loc *= 1.20
    if tac_vis == "C" and tac_loc == "A":
        pwr_att_vis *= 1.20

    factor_campo = (factor_campo or "local").strip().lower()
    if factor_campo == "local":
        pwr_mid_loc *= 1.07
        pwr_att_loc *= 1.07
        pwr_def_loc *= 1.03
    elif factor_campo == "visitante":
        pwr_mid_vis *= 1.07
        pwr_att_vis *= 1.07
        pwr_def_vis *= 1.03

    ag_map = {"L": 15, "N": 20, "H": 25, "F": 30}
    val_ag_loc = ag_map.get(str(agresividad_local).upper(), 20)
    val_ag_vis = ag_map.get(str(agresividad_visitante).upper(), 20)

    pwr_def_loc *= (1.0 + (val_ag_loc - 20) * 0.015)
    pwr_def_vis *= (1.0 + (val_ag_vis - 20) * 0.015)

    sum_mid = max(10.0, pwr_mid_loc + pwr_mid_vis)
    base_pos_loc = (pwr_mid_loc / sum_mid) * 100.0
    pos_loc = max(28.0, min(72.0, base_pos_loc + random.gauss(0, 3.2)))
    pos_vis = round(100.0 - pos_loc, 1)
    pos_loc = round(pos_loc, 1)

    titulares_loc = loc["once_titular"]
    titulares_vis = vis["once_titular"]

    gk_loc = loc["gk_titular"] or titulares_loc[0]
    gk_vis = vis["gk_titular"] or titulares_vis[0]

    def _get_shooters(team_players):
        weights = []
        for p in team_players:
            if p["pos"] == "GK":
                w = 0.01
            elif p["pos"] in ("DF", "DM"):
                w = max(0.5, p["sh"] * 0.5)
            elif p["pos"] in ("MF", "AM"):
                w = max(2.0, p["sh"] * 1.5 + p["ps"] * 0.5)
            else:
                w = max(5.0, p["sh"] * 3.0)
            weights.append(w)
        return weights

    w_shooters_loc = _get_shooters(titulares_loc)
    w_shooters_vis = _get_shooters(titulares_vis)

    def _get_assister(team_players, shooter_nom):
        cands = [p for p in team_players if p["nombre"] != shooter_nom and p["pos"] != "GK"]
        if not cands:
            return None
        weights = [max(1.0, p["ps"] * 2.0 + p.get("kps", 0)) for p in cands]
        return random.choices(cands, weights=weights, k=1)[0]

    def _get_fouler(team_players):
        cands = [p for p in team_players if p["pos"] != "GK"]
        if not cands:
            cands = team_players
        weights = [max(1.0, p.get("ag", 20) * 1.2 + p["tk"]) for p in cands]
        return random.choices(cands, weights=weights, k=1)[0]

    num_ocasiones = random.randint(13, 19)
    minutos_ocasiones = sorted(random.sample(range(2, 90), num_ocasiones))

    peso_loc = (pos_loc / 100.0) * (max(5.0, pwr_att_loc) / max(5.0, pwr_def_vis))
    peso_vis = (pos_vis / 100.0) * (max(5.0, pwr_att_vis) / max(5.0, pwr_def_loc))
    tot_peso = max(0.001, peso_loc + peso_vis)

    marcador_loc = 0
    marcador_vis = 0

    stats = {
        "tiros_local": 0, "tiros_visitante": 0,
        "puerta_local": 0, "puerta_visitante": 0,
        "paradas_local": 0, "paradas_visitante": 0,
        "faltas_local": 0, "faltas_visitante": 0,
        "amarillas_local": 0, "amarillas_visitante": 0,
        "rojas_local": 0, "rojas_visitante": 0,
        "posesion_local": pos_loc,
        "posesion_visitante": pos_vis,
    }

    eventos = []

    frases_gol = [
        "¡GOOOOL! {autor} remata al fondo de las mallas con un disparo inapelable tras un pase medido de {asistente}.",
        "¡GOOOL! Espléndida definición de {autor} batiendo al guardameta en el mano a mano.",
        "¡GOOOOL! {autor} se anticipa a la defensa rival y cabecea con potencia pegado al poste.",
        "¡GOLAZO! Zapatazo descomunal de {autor} desde fuera del área que se cuela por toda la escuadra.",
        "¡GOOOOL! Buena triangulación ofensiva que culmina {autor} cruzando el balón ante la salida del arquero.",
    ]
    frases_parada = [
        "¡Paradón milagroso de {gk}! {autor} remató a bocajarro pero el arquero sacó una mano providencial.",
        "Gran intervención de {gk} atajando un disparo envenenado de {autor} que buscaba portería.",
        "{autor} prueba fortuna con un disparo seco, pero {gk} embolsa la pelota con total seguridad.",
        "¡Vuela {gk}! Espectacular estirada del guardameta para desviar a córner el remate de {autor}.",
    ]
    frases_fuera = [
        "Ocasión clara para {autor}, pero su remate se marcha lamiendo el poste.",
        "Disparo potente de {autor} que sale ligeramente desviado por encima del travesaño.",
        "{autor} engancha una volea en la frontal que se va fuera por muy poco.",
        "Pase al espacio para {autor}, que saca el latigazo pero la pelota no encuentra puerta.",
    ]
    frases_amarilla = [
        "Falta táctica muy dura de {jugador} para cortar una transición prometedora. Tarjeta amarilla.",
        "Entrada a destiempo de {jugador} con fuerza excesiva. El colegiado le muestra la cartulina amarilla.",
        "El árbitro amonesta a {jugador} tras reiteradas faltas de fricción en la medular.",
    ]

    for m in minutos_ocasiones:
        es_local = (random.random() < (peso_loc / tot_peso))
        if es_local:
            stats["tiros_local"] += 1
            autor = random.choices(titulares_loc, weights=w_shooters_loc, k=1)[0]
            asist = _get_assister(titulares_loc, autor["nombre"])
            prec = min(0.75, max(0.25, 0.45 + (pwr_att_loc - pwr_def_vis) * 0.008))
            if random.random() < prec:
                stats["puerta_local"] += 1
                prob_g = min(0.48, max(0.10, 0.28 + (pwr_att_loc * 0.05 - pwr_gk_vis * 0.04)))
                if random.random() < prob_g:
                    marcador_loc += 1
                    txt = random.choice(frases_gol).format(autor=autor["nombre_clean"], asistente=asist["nombre_clean"] if asist else "la banda")
                    eventos.append({
                        "minuto": m, "tipo": "gol", "equipo": "local", "club": loc["nombre"],
                        "autor": autor["nombre_clean"], "asistente": asist["nombre_clean"] if asist else None,
                        "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
                        "running_stats": dict(stats),
                    })
                else:
                    stats["paradas_visitante"] += 1
                    txt = random.choice(frases_parada).format(gk=gk_vis["nombre_clean"], autor=autor["nombre_clean"])
                    eventos.append({
                        "minuto": m, "tipo": "parada", "equipo": "local", "club": loc["nombre"],
                        "autor": autor["nombre_clean"], "portero": gk_vis["nombre_clean"],
                        "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
                        "running_stats": dict(stats),
                    })
            else:
                txt = random.choice(frases_fuera).format(autor=autor["nombre_clean"])
                eventos.append({
                    "minuto": m, "tipo": "ocasion", "equipo": "local", "club": loc["nombre"],
                    "autor": autor["nombre_clean"], "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
                    "running_stats": dict(stats),
                })
        else:
            stats["tiros_visitante"] += 1
            autor = random.choices(titulares_vis, weights=w_shooters_vis, k=1)[0]
            asist = _get_assister(titulares_vis, autor["nombre"])
            prec_v = min(0.75, max(0.25, 0.45 + (pwr_att_vis - pwr_def_loc) * 0.008))
            if random.random() < prec_v:
                stats["puerta_visitante"] += 1
                prob_gv = min(0.48, max(0.10, 0.28 + (pwr_att_vis * 0.05 - pwr_gk_loc * 0.04)))
                if random.random() < prob_gv:
                    marcador_vis += 1
                    txt = random.choice(frases_gol).format(autor=autor["nombre_clean"], asistente=asist["nombre_clean"] if asist else "la banda")
                    eventos.append({
                        "minuto": m, "tipo": "gol", "equipo": "visitante", "club": vis["nombre"],
                        "autor": autor["nombre_clean"], "asistente": asist["nombre_clean"] if asist else None,
                        "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
                        "running_stats": dict(stats),
                    })
                else:
                    stats["paradas_local"] += 1
                    txt = random.choice(frases_parada).format(gk=gk_loc["nombre_clean"], autor=autor["nombre_clean"])
                    eventos.append({
                        "minuto": m, "tipo": "parada", "equipo": "visitante", "club": vis["nombre"],
                        "autor": autor["nombre_clean"], "portero": gk_loc["nombre_clean"],
                        "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
                        "running_stats": dict(stats),
                    })
            else:
                txt = random.choice(frases_fuera).format(autor=autor["nombre_clean"])
                eventos.append({
                    "minuto": m, "tipo": "ocasion", "equipo": "visitante", "club": vis["nombre"],
                    "autor": autor["nombre_clean"], "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
                    "running_stats": dict(stats),
                })

    # Faltas y Tarjetas
    num_faltas_l = int(random.gauss(10 + (val_ag_loc - 20) * 0.7, 2.0))
    num_faltas_v = int(random.gauss(10 + (val_ag_vis - 20) * 0.7, 2.0))
    stats["faltas_local"] = max(4, num_faltas_l)
    stats["faltas_visitante"] = max(4, num_faltas_v)

    num_am_l = max(0, int(random.gauss(1.6 + (val_ag_loc - 20) * 0.16, 0.8)))
    num_am_v = max(0, int(random.gauss(1.6 + (val_ag_vis - 20) * 0.16, 0.8)))

    minutos_am_l = random.sample(range(6, 88), min(num_am_l, 4)) if num_am_l > 0 else []
    minutos_am_v = random.sample(range(6, 88), min(num_am_v, 4)) if num_am_v > 0 else []

    for cm in minutos_am_l:
        fouler = _get_fouler(titulares_loc)
        stats["amarillas_local"] += 1
        txt = random.choice(frases_amarilla).format(jugador=fouler["nombre_clean"])
        eventos.append({
            "minuto": cm, "tipo": "amarilla", "equipo": "local", "club": loc["nombre"],
            "autor": fouler["nombre_clean"], "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
            "running_stats": dict(stats),
        })

    for cm in minutos_am_v:
        fouler = _get_fouler(titulares_vis)
        stats["amarillas_visitante"] += 1
        txt = random.choice(frases_amarilla).format(jugador=fouler["nombre_clean"])
        eventos.append({
            "minuto": cm, "tipo": "amarilla", "equipo": "visitante", "club": vis["nombre"],
            "autor": fouler["nombre_clean"], "texto": txt, "marcador": f"{marcador_loc} - {marcador_vis}",
            "running_stats": dict(stats),
        })

    # Eventos de tiempo
    eventos.append({
        "minuto": 45, "tipo": "descanso", "equipo": "neutral", "club": "Árbitro",
        "texto": "Fin del primer tiempo. Los futbolistas enfilan el túnel de vestuarios tras 45 minutos de intensa pugna táctica.",
        "marcador": f"{marcador_loc} - {marcador_vis}", "running_stats": dict(stats),
    })

    eventos.append({
        "minuto": 90, "tipo": "final", "equipo": "neutral", "club": "Árbitro",
        "texto": f"¡Final del partido! El colegiado pita la conclusión. Resultado final: {loc['nombre']} {marcador_loc} - {marcador_vis} {vis['nombre']}.",
        "marcador": f"{marcador_loc} - {marcador_vis}", "running_stats": dict(stats),
    })

    eventos.sort(key=lambda e: (e["minuto"], 0 if e["tipo"] not in ("descanso", "final") else 1))

    return {
        "status": "ok",
        "marcador_final": f"{marcador_loc} - {marcador_vis}",
        "goles_local": marcador_loc,
        "goles_visitante": marcador_vis,
        "ganador": "local" if marcador_loc > marcador_vis else ("visitante" if marcador_vis > marcador_loc else "empate"),
        "equipos": {
            "local": {
                "id": eq_loc_id,
                "nombre": loc["nombre"],
                "escudo": loc["escudo"],
                "formacion": loc.get("formacion", "4-4-2"),
                "tactica": tac_loc,
                "color": loc.get("color", "#0f172a"),
            },
            "visitante": {
                "id": eq_vis_id,
                "nombre": vis["nombre"],
                "escudo": vis["escudo"],
                "formacion": vis.get("formacion", "4-4-2"),
                "tactica": tac_vis,
                "color": vis.get("color", "#dc2626"),
            },
        },
        "eventos": eventos,
        "estadisticas_finales": stats,
    }

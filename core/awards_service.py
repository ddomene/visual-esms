import time
from pathlib import Path
from core.season_service import season_path
from core.constants import equipos_liga, traducir_equipos
from core.player_service import (
    cargar_jugadores,
    detectar_posicion_por_stats,
    foto_jugador
)
from core.parser.parser_ronda import ParserRonda
from core.parser_reporte.parser_reporte import ParserReporte


_CACHE_GALA = {}
_CACHE_EXPIRY = 3600  # Segundos (1 hora)

_CACHE_MAPA_JUGADORES = None
_CACHE_MAPA_TS = 0.0
_CACHE_MAPA_EXPIRY = 3600.0  # 1 hora

_CACHE_TOTW = {}
_CACHE_TOTW_EXPIRY = 3600.0  # 1 hora

_CACHE_JORNADAS_DISP = {}
_CACHE_JORNADAS_EXPIRY = 3600.0  # 1 hora


def invalidar_cache_awards():
    """Limpia todas las cachés en memoria del módulo de premios."""
    global _CACHE_MAPA_JUGADORES, _CACHE_MAPA_TS, _CACHE_TOTW, _CACHE_GALA, _CACHE_JORNADAS_DISP
    _CACHE_MAPA_JUGADORES = None
    _CACHE_MAPA_TS = 0.0
    _CACHE_TOTW.clear()
    _CACHE_GALA.clear()
    _CACHE_JORNADAS_DISP.clear()


def _obtener_ruta_equipo_mas_reciente(equipo_id: str) -> Path | None:
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return archivos[0]


def obtener_mapa_jugadores_liga() -> dict:
    """Mapea la metadata de plantilla (edad, stats actuales, puntos acumulados) de todos los jugadores."""
    global _CACHE_MAPA_JUGADORES, _CACHE_MAPA_TS
    ahora = time.time()
    if _CACHE_MAPA_JUGADORES is not None and (ahora - _CACHE_MAPA_TS) < _CACHE_MAPA_EXPIRY:
        return _CACHE_MAPA_JUGADORES

    meta = {}
    for cid, info in equipos_liga.items():
        if cid == "lib":
            continue
        div = info.get("division", 1)
        nombre_club = info.get("nombre") or traducir_equipos(cid)
        color_club = info.get("color", "#0f172a")
        ruta = _obtener_ruta_equipo_mas_reciente(cid)
        if not ruta:
            continue
        filas = cargar_jugadores(ruta)
        for f in filas:
            if not f or len(f) < 7:
                continue
            nom = f[0].strip()
            edad = int(f[1]) if str(f[1]).isdigit() else 25
            st = int(f[3]) if str(f[3]).lstrip("-").isdigit() else 1
            tk = int(f[4]) if str(f[4]).lstrip("-").isdigit() else 1
            ps = int(f[5]) if str(f[5]).lstrip("-").isdigit() else 1
            sh = int(f[6]) if str(f[6]).lstrip("-").isdigit() else 1
            kab = int(f[8]) if len(f) > 8 and str(f[8]).lstrip("-").isdigit() else 0
            tab = int(f[9]) if len(f) > 9 and str(f[9]).lstrip("-").isdigit() else 0
            pab = int(f[10]) if len(f) > 10 and str(f[10]).lstrip("-").isdigit() else 0
            sab = int(f[11]) if len(f) > 11 and str(f[11]).lstrip("-").isdigit() else 0

            meta[nom] = {
                "nombre_clean": nom.replace("_", " "),
                "edad": edad,
                "club_id": cid,
                "club_nombre": nombre_club,
                "club_escudo": f"/static/escudos/{cid}.png",
                "club_color": color_club,
                "division": div,
                "st": st, "tk": tk, "ps": ps, "sh": sh,
                "media_ppal": max(st, tk, ps, sh),
                "kab": kab, "tab": tab, "pab": pab, "sab": sab,
                "foto": foto_jugador(nom),
            }
    _CACHE_MAPA_JUGADORES = meta
    _CACHE_MAPA_TS = ahora
    return meta


def calcular_puntuacion_partido(j, es_mvp: bool = False, eq_gc: int = 0) -> float:
    """Calcula la puntuación objetiva del partido (escala 4.0 a 10.0) a partir de los datos del acta."""
    if j.minutos == 0:
        return 0.0

    pts = 6.0
    if j.minutos >= 80:
        pts += 0.3
    elif j.minutos < 45:
        pts -= 0.4

    pts += (j.goles * 1.5)
    pts += (j.asistencias * 1.0)

    pos = (j.posicion or "MF").upper()
    if pos == "GK":
        pts += (j.paradas * 0.35)
        pts -= (eq_gc * 0.4)
        if eq_gc == 0 and j.minutos >= 60:
            pts += 1.2
    elif pos in ("DF", "DM"):
        pts += (j.entradas_ganadas * 0.4)
        pts += (j.pases_clave * 0.25)
        if eq_gc == 0 and j.minutos >= 60:
            pts += 0.8
    elif pos in ("MF", "AM"):
        pts += (j.pases_clave * 0.35)
        pts += (j.entradas_ganadas * 0.2)
        pts += (j.tiros * 0.15)
    elif pos == "FW":
        pts += (j.tiros * 0.2)
        pts += (j.pases_clave * 0.2)

    if j.amarillas > 0:
        pts -= (j.amarillas * 0.4)
    if j.rojas > 0:
        pts -= 2.0

    if es_mvp:
        pts += 1.2

    return round(max(4.0, min(10.0, pts)), 1)


def obtener_jornadas_disponibles(competicion_slug: str = "primera") -> list[str]:
    """Obtiene la lista ordenada de jornadas jugadas en una competición."""
    cache_key = competicion_slug.lower()
    ahora = time.time()
    if cache_key in _CACHE_JORNADAS_DISP and (ahora - _CACHE_JORNADAS_DISP[cache_key]["ts"]) < _CACHE_JORNADAS_EXPIRY:
        return _CACHE_JORNADAS_DISP[cache_key]["data"]

    slug_map = {
        "primera": "Primera",
        "segunda": "Segunda",
        "federacion": "Federacion",
        "rey": "Rey",
        "copa_del_rey": "Rey",
        "regional": "Regional",
        "copa_regional": "Regional",
        "supercopa": "Supercopa",
    }
    dir_name = slug_map.get(competicion_slug.lower(), "Primera")
    base = season_path(f"competiciones/{dir_name}")
    if not base.exists():
        return []

    jornadas = []
    pr = ParserRonda(equipos_liga)
    for j_dir in sorted(base.glob("J*"), key=lambda d: int(d.name[1:]) if d.name[1:].isdigit() else 999):
        r = pr.parsear(j_dir)
        if r and r.partidos and any(p.goles_local is not None for p in r.partidos):
            jornadas.append(j_dir.name)
    _CACHE_JORNADAS_DISP[cache_key] = {"data": jornadas, "ts": ahora}
    return jornadas


def calcular_once_ideal_jornada(competicion_slug: str = "primera", ronda_slug: str = "J1") -> dict:
    """Calcula el Once Ideal (TOTW) y MVP de una jornada específica."""
    cache_key = (competicion_slug.lower(), ronda_slug.lower())
    ahora = time.time()
    if cache_key in _CACHE_TOTW and (ahora - _CACHE_TOTW[cache_key]["ts"]) < _CACHE_TOTW_EXPIRY:
        return _CACHE_TOTW[cache_key]["data"]

    slug_map = {
        "primera": "Primera",
        "segunda": "Segunda",
        "federacion": "Federacion",
        "rey": "Rey",
        "copa_del_rey": "Rey",
        "regional": "Regional",
        "copa_regional": "Regional",
        "supercopa": "Supercopa",
    }
    dir_name = slug_map.get(competicion_slug.lower(), "Primera")
    dir_ronda = season_path(f"competiciones/{dir_name}/{ronda_slug}")
    if not dir_ronda.exists():
        ronda_base = ronda_slug.split("-")[0]
        dir_ronda_cand = season_path(f"competiciones/{dir_name}/{ronda_base}")
        if dir_ronda_cand.exists():
            dir_ronda = dir_ronda_cand
        else:
            comp_dir = season_path(f"competiciones/{dir_name}")
            if comp_dir.exists():
                for sub in comp_dir.iterdir():
                    if sub.is_dir() and (sub.name.lower() == ronda_slug.lower() or sub.name.lower() == ronda_base.lower()):
                        dir_ronda = sub
                        break

    pr = ParserRonda(equipos_liga)
    prep = ParserReporte(equipos_liga)
    ronda = pr.parsear(dir_ronda) if dir_ronda.exists() else None

    if not ronda or not ronda.partidos:
        return {
            "ronda": ronda_slug,
            "competicion": dir_name,
            "titulares": [],
            "suplentes": [],
            "mvp": None,
            "todos": []
        }

    meta_liga = obtener_mapa_jugadores_liga()
    mvps_acta = {m.mvp.jugador: m.mvp.equipo for m in ronda.partidos if getattr(m, "mvp", None)}

    porteros = []
    defensas = []
    medios = []
    delanteros = []
    todos_jugadores = []

    for m in ronda.partidos:
        if not m.archivo_detalle or not m.archivo_detalle.exists():
            continue
        rep = prep.parsear(m.archivo_detalle)
        gc_loc = m.goles_visitante or 0
        gc_vis = m.goles_local or 0

        # MVPs declarados en el acta
        mvp_nom_loc = getattr(rep.detalles_local, "mejor_jugador", "") or ""
        mvp_nom_vis = getattr(rep.detalles_visitante, "mejor_jugador", "") or ""

        for j in rep.jugadores:
            if j.minutos == 0:
                continue

            es_mvp = (
                j.nombre in mvps_acta or
                (mvp_nom_loc and j.nombre in mvp_nom_loc) or
                (mvp_nom_vis and j.nombre in mvp_nom_vis)
            )

            is_local = (j.equipo.codigo == m.local.codigo)
            eq_gc = gc_loc if is_local else gc_vis
            rating = calcular_puntuacion_partido(j, es_mvp=es_mvp, eq_gc=eq_gc)

            j_meta = meta_liga.get(j.nombre, {})
            club_code = j.equipo.codigo or j_meta.get("club_id", "")
            club_info = equipos_liga.get(club_code, {})

            p_data = {
                "nombre": j.nombre,
                "nombre_clean": j.nombre.replace("_", " "),
                "foto": foto_jugador(j.nombre),
                "pos": (j.posicion or "MF").upper(),
                "club_id": club_code,
                "club_nombre": j.equipo.nombre or club_info.get("nombre", club_code.upper()),
                "club_escudo": f"/static/escudos/{club_code}.png",
                "club_color": club_info.get("color", "#0f172a"),
                "rating": rating,
                "es_mvp": es_mvp,
                "minutos": j.minutos,
                "goles": j.goles,
                "asistencias": j.asistencias,
                "tiros": j.tiros,
                "paradas": j.paradas,
                "entradas": j.entradas_ganadas,
                "pases_clave": j.pases_clave,
                "amarillas": j.amarillas,
                "rojas": j.rojas,
                "edad": j_meta.get("edad", 25),
                "rival": m.visitante.nombre if is_local else m.local.nombre,
                "marcador": f"{m.goles_local}-{m.goles_visitante}",
            }

            todos_jugadores.append(p_data)
            pos_u = p_data["pos"]
            if pos_u == "GK":
                porteros.append(p_data)
            elif pos_u in ("DF", "DM"):
                defensas.append(p_data)
            elif pos_u in ("MF", "AM"):
                medios.append(p_data)
            else:
                delanteros.append(p_data)

    # Ordenar por rating descendente, luego goles, asistencias y minutos
    porteros.sort(key=lambda x: (-x["rating"], -x["paradas"], x["minutos"]))
    defensas.sort(key=lambda x: (-x["rating"], -x["goles"], -x["entradas"], -x["asistencias"]))
    medios.sort(key=lambda x: (-x["rating"], -x["asistencias"], -x["goles"], -x["pases_clave"]))
    delanteros.sort(key=lambda x: (-x["rating"], -x["goles"], -x["tiros"], -x["asistencias"]))
    todos_jugadores.sort(key=lambda x: (-x["rating"], -x["goles"], -x["asistencias"], -x["minutos"]))

    # Seleccionar 11 Titulares en formación 4-3-3
    gk = porteros[0] if porteros else None
    dfs = defensas[:4]
    mfs = medios[:3]
    fws = delanteros[:3]

    # Asignar coordenadas tácticas (x, y en %) en el campo vertical
    coords_map = [
        {"role": "GK", "pos_label": "POR", "x": 50, "y": 88},
        {"role": "LB", "pos_label": "LI", "x": 16, "y": 68},
        {"role": "LCB", "pos_label": "DFC", "x": 38, "y": 72},
        {"role": "RCB", "pos_label": "DFC", "x": 62, "y": 72},
        {"role": "RB", "pos_label": "LD", "x": 84, "y": 68},
        {"role": "LCM", "pos_label": "MC", "x": 26, "y": 46},
        {"role": "CM", "pos_label": "MC", "x": 50, "y": 42},
        {"role": "RCM", "pos_label": "MC", "x": 74, "y": 46},
        {"role": "LW", "pos_label": "EI", "x": 20, "y": 18},
        {"role": "ST", "pos_label": "DC", "x": 50, "y": 14},
        {"role": "RW", "pos_label": "ED", "x": 80, "y": 18},
    ]

    titulares = []
    slots_players = [gk] + dfs + mfs + fws
    for idx, slot_info in enumerate(coords_map):
        p = slots_players[idx] if idx < len(slots_players) else None
        if p:
            p_copy = dict(p)
            p_copy.update(slot_info)
            titulares.append(p_copy)

    # Suplentes de lujo (1 por posición)
    suplentes = []
    if len(porteros) > 1:
        suplentes.append({**porteros[1], "sub_role": "Portero Suplente"})
    if len(defensas) > 4:
        suplentes.append({**defensas[4], "sub_role": "Defensa Suplente"})
    if len(medios) > 3:
        suplentes.append({**medios[3], "sub_role": "Medio Suplente"})
    if len(delanteros) > 3:
        suplentes.append({**delanteros[3], "sub_role": "Delantero Suplente"})

    # MVP de la jornada: el mejor rating global
    mvp = todos_jugadores[0] if todos_jugadores else None

    resultado = {
        "ronda": ronda_slug,
        "competicion": dir_name,
        "titulares": titulares,
        "suplentes": suplentes,
        "mvp": mvp,
        "todos": todos_jugadores[:25],
    }
    _CACHE_TOTW[cache_key] = {"data": resultado, "ts": ahora}
    return resultado


def calcular_gala_temporada(competicion_slug: str = "primera") -> dict:
    """Calcula el Once Ideal de la Temporada (TOTS) y todos los trofeos oficiales (Zamora, Pichichi, Asistencias, Golden Boy, Veteranazo, Radar)."""
    now = time.time()
    cache_key = competicion_slug.lower()
    if cache_key in _CACHE_GALA and (now - _CACHE_GALA[cache_key]["ts"]) < _CACHE_EXPIRY:
        return _CACHE_GALA[cache_key]["data"]

    slug_map = {
        "primera": "Primera",
        "segunda": "Segunda",
        "federacion": "Federacion",
        "rey": "Rey",
        "copa_del_rey": "Rey",
        "regional": "Regional",
        "copa_regional": "Regional",
        "supercopa": "Supercopa",
    }
    dir_name = slug_map.get(competicion_slug.lower(), "Primera")
    base = season_path(f"competiciones/{dir_name}")

    meta_liga = obtener_mapa_jugadores_liga()
    pr = ParserRonda(equipos_liga)
    prep = ParserReporte(equipos_liga)

    jugadores_stats = {}

    if base.exists():
        for j_dir in sorted(base.glob("J*"), key=lambda d: int(d.name[1:]) if d.name[1:].isdigit() else 999):
            r = pr.parsear(j_dir)
            if not r or not r.partidos:
                continue
            mvps_acta = {m.mvp.jugador: m.mvp.equipo for m in r.partidos if getattr(m, "mvp", None)}

            for m in r.partidos:
                if not m.archivo_detalle or not m.archivo_detalle.exists():
                    continue
                rep = prep.parsear(m.archivo_detalle)
                gc_loc = m.goles_visitante or 0
                gc_vis = m.goles_local or 0

                mvp_nom_loc = getattr(rep.detalles_local, "mejor_jugador", "") or ""
                mvp_nom_vis = getattr(rep.detalles_visitante, "mejor_jugador", "") or ""

                for j in rep.jugadores:
                    if j.minutos == 0:
                        continue

                    nom = j.nombre
                    if nom not in jugadores_stats:
                        j_meta = meta_liga.get(nom, {})
                        club_code = j.equipo.codigo or j_meta.get("club_id", "")
                        club_info = equipos_liga.get(club_code, {})
                        jugadores_stats[nom] = {
                            "nombre": nom,
                            "nombre_clean": nom.replace("_", " "),
                            "foto": foto_jugador(nom),
                            "pos": (j.posicion or "MF").upper(),
                            "club_id": club_code,
                            "club_nombre": j.equipo.nombre or club_info.get("nombre", club_code.upper()),
                            "club_escudo": f"/static/escudos/{club_code}.png",
                            "club_color": club_info.get("color", "#0f172a"),
                            "edad": j_meta.get("edad", 25),
                            "pj": 0,
                            "minutos": 0,
                            "goles": 0,
                            "asistencias": 0,
                            "tiros": 0,
                            "paradas": 0,
                            "entradas": 0,
                            "pases_clave": 0,
                            "amarillas": 0,
                            "rojas": 0,
                            "goles_encajados": 0,
                            "clean_sheets": 0,
                            "mvps": 0,
                            "ratings": [],
                        }

                    is_local = (j.equipo.codigo == m.local.codigo)
                    eq_gc = gc_loc if is_local else gc_vis
                    es_mvp = (
                        nom in mvps_acta or
                        (mvp_nom_loc and nom in mvp_nom_loc) or
                        (mvp_nom_vis and nom in mvp_nom_vis)
                    )

                    r_val = calcular_puntuacion_partido(j, es_mvp=es_mvp, eq_gc=eq_gc)

                    entry = jugadores_stats[nom]
                    entry["pj"] += 1
                    entry["minutos"] += j.minutos
                    entry["goles"] += j.goles
                    entry["asistencias"] += j.asistencias
                    entry["tiros"] += j.tiros
                    entry["paradas"] += j.paradas
                    entry["entradas"] += j.entradas_ganadas
                    entry["pases_clave"] += j.pases_clave
                    entry["amarillas"] += j.amarillas
                    entry["rojas"] += j.rojas
                    entry["ratings"].append(r_val)
                    if es_mvp:
                        entry["mvps"] += 1

                    if entry["pos"] == "GK":
                        entry["goles_encajados"] += eq_gc
                        if eq_gc == 0 and j.minutos >= 60:
                            entry["clean_sheets"] += 1
                    elif entry["pos"] in ("DF", "DM") and eq_gc == 0 and j.minutos >= 60:
                        entry["clean_sheets"] += 1

    # Calcular promedios para todos los jugadores
    all_players = list(jugadores_stats.values())
    for p in all_players:
        pj = p["pj"]
        mins = p["minutos"]
        p["rating_medio"] = round(sum(p["ratings"]) / pj, 2) if pj > 0 else 6.0
        p["goles_por_90"] = round((p["goles"] / mins) * 90, 2) if mins >= 90 else 0.0
        p["asist_por_90"] = round((p["asistencias"] / mins) * 90, 2) if mins >= 90 else 0.0
        p["contribucion"] = p["goles"] + p["asistencias"]
        p["efectividad"] = round((p["goles"] / p["tiros"]) * 100, 1) if p["tiros"] > 0 else 0.0
        if p["pos"] == "GK":
            p["promedio_encajados"] = round(p["goles_encajados"] / pj, 2) if pj > 0 else 99.0
            p["paradas_por_partido"] = round(p["paradas"] / pj, 1) if pj > 0 else 0.0

    # 1. TROFEO ZAMORA (mínimo 5 partidos jugados)
    porteros = [p for p in all_players if p["pos"] == "GK" and p["pj"] >= 4]
    porteros.sort(key=lambda x: (x["promedio_encajados"], -x["clean_sheets"], -x["paradas"]))
    zamora_ranking = porteros[:8]

    # 2. TROFEO PICHICHI
    goleadores = [p for p in all_players if p["goles"] > 0]
    goleadores.sort(key=lambda x: (-x["goles"], -x["asistencias"], -x["goles_por_90"], x["minutos"]))
    pichichi_ranking = goleadores[:10]

    # 3. TROFEO MÁXIMO ASISTENTE
    asistentes = [p for p in all_players if p["asistencias"] > 0 or p["pases_clave"] > 0]
    asistentes.sort(key=lambda x: (-x["asistencias"], -x["pases_clave"], -x["asist_por_90"]))
    asistentes_ranking = asistentes[:10]

    # 4. GOLDEN BOY (SUB-21)
    golden_boys = [p for p in all_players if p["edad"] <= 21 and p["pj"] >= 3]
    golden_boys.sort(key=lambda x: (-x["contribucion"], -x["rating_medio"], -x["minutos"]))
    golden_boy_ranking = golden_boys[:6]

    # 5. VETERANAZO (30+ AÑOS)
    veteranazos = [p for p in all_players if p["edad"] >= 30 and p["pj"] >= 3]
    veteranazos.sort(key=lambda x: (-x["contribucion"], -x["rating_medio"], -x["minutos"]))
    veteranazo_ranking = veteranazos[:6]

    # 6. RADAR DE SUBIDAS DE HABILIDAD INMINENTES (>= 750 puntos)
    subidas_inminentes = []
    club_filter = {cid for cid, info in equipos_liga.items() if info.get("division") == (1 if competicion_slug == "primera" else 2)}
    if competicion_slug == "federacion":
        club_filter = set(equipos_liga.keys())

    for nom, m in meta_liga.items():
        if m["club_id"] not in club_filter:
            continue
        for stat_lbl, stat_val in (("GK (KAb)", m["kab"]), ("DF (TAb)", m["tab"]), ("MF (PAb)", m["pab"]), ("FW (SAb)", m["sab"])):
            if 750 <= stat_val < 1000:
                faltan = 1000 - stat_val
                subidas_inminentes.append({
                    "nombre": nom,
                    "nombre_clean": m["nombre_clean"],
                    "foto": m["foto"],
                    "club_id": m["club_id"],
                    "club_nombre": m["club_nombre"],
                    "club_escudo": m["club_escudo"],
                    "stat_label": stat_lbl,
                    "puntos": stat_val,
                    "faltan": faltan,
                    "progreso_pct": round((stat_val / 1000) * 100, 1),
                })
    subidas_inminentes.sort(key=lambda x: x["faltan"])

    # 7. ONCE IDEAL DE LA TEMPORADA (TOTS)
    # Exigir mínimo 5 partidos jugados
    elegibles = [p for p in all_players if p["pj"] >= 4]
    tots_gk = sorted([p for p in elegibles if p["pos"] == "GK"], key=lambda x: (-x["rating_medio"], x["promedio_encajados"]))[:1]
    tots_df = sorted([p for p in elegibles if p["pos"] in ("DF", "DM")], key=lambda x: (-x["rating_medio"], -x["entradas"], -x["goles"]))[:4]
    tots_mf = sorted([p for p in elegibles if p["pos"] in ("MF", "AM")], key=lambda x: (-x["rating_medio"], -x["contribucion"], -x["pases_clave"]))[:3]
    tots_fw = sorted([p for p in elegibles if p["pos"] == "FW"], key=lambda x: (-x["rating_medio"], -x["goles"], -x["contribucion"]))[:3]

    coords_map = [
        {"role": "GK", "pos_label": "POR", "x": 50, "y": 88},
        {"role": "LB", "pos_label": "LI", "x": 16, "y": 68},
        {"role": "LCB", "pos_label": "DFC", "x": 38, "y": 72},
        {"role": "RCB", "pos_label": "DFC", "x": 62, "y": 72},
        {"role": "RB", "pos_label": "LD", "x": 84, "y": 68},
        {"role": "LCM", "pos_label": "MC", "x": 26, "y": 46},
        {"role": "CM", "pos_label": "MC", "x": 50, "y": 42},
        {"role": "RCM", "pos_label": "MC", "x": 74, "y": 46},
        {"role": "LW", "pos_label": "EI", "x": 20, "y": 18},
        {"role": "ST", "pos_label": "DC", "x": 50, "y": 14},
        {"role": "RW", "pos_label": "ED", "x": 80, "y": 18},
    ]

    tots_titulares = []
    slots_tots = tots_gk + tots_df + tots_mf + tots_fw
    for idx, slot_info in enumerate(coords_map):
        p = slots_tots[idx] if idx < len(slots_tots) else None
        if p:
            p_copy = dict(p)
            p_copy.update(slot_info)
            tots_titulares.append(p_copy)

    resultado = {
        "competicion": dir_name,
        "competicion_slug": competicion_slug,
        "zamora": zamora_ranking,
        "pichichi": pichichi_ranking,
        "asistentes": asistentes_ranking,
        "golden_boy": golden_boy_ranking,
        "veteranazos": veteranazo_ranking,
        "subidas_inminentes": subidas_inminentes[:15],
        "tots": tots_titulares,
        "total_jugadores_analizados": len(all_players),
    }

    _CACHE_GALA[cache_key] = {"data": resultado, "ts": now}
    return resultado


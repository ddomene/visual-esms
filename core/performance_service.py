from pathlib import Path
import re
from core.constants import (
    equipos_liga,
    traducir_equipos,
    detectar_iso2,
    flag_svg,
    posicion_chip,
    nombre_a_abreviatura,
)
from core.league_service import (
    potencial_jugador,
    calcular_clasificacion_desde_jornadas,
)
from core.player_service import (
    cargar_jugadores,
    foto_jugador,
    detectar_posicion_por_stats,
    detectar_posicion_larga_por_stats,
)
from core.parser.parser_ronda import ParserRonda
from core.parser_reporte.parser_reporte import ParserReporte
from core.season_service import season_path


ETIQUETAS_RONDA = {
    "Previa": "Fase Previa",
    "Dieciseisavos": "1/16 de Final",
    "Octavos": "Octavos de Final",
    "Cuartos": "Cuartos de Final",
    "Semifinales": "Semifinales",
    "Semis": "Semifinales",
    "Final": "Gran Final",
    "Playout": "Playout Permanencia",
}


def _formatear_etiqueta_ronda(ronda_nombre: str, indice_en_ronda: int = 1, total_en_ronda: int = 1) -> str:
    if ronda_nombre.upper().startswith("J") and ronda_nombre[1:].isdigit():
        return f"Jornada {int(ronda_nombre[1:])}"
    base = ETIQUETAS_RONDA.get(ronda_nombre, ronda_nombre)
    if total_en_ronda == 2 and ronda_nombre in ("Octavos", "Cuartos", "Semifinales", "Semis", "Previa"):
        suf = "Ida" if indice_en_ronda == 1 else "Vuelta"
        return f"{base} ({suf})"
    return base


def _calcular_kpis_bloque(partidos: list[dict]) -> dict:
    pj = len(partidos)
    pg = sum(1 for m in partidos if m["resultado"] == "V")
    pe = sum(1 for m in partidos if m["resultado"] == "E")
    pp = sum(1 for m in partidos if m["resultado"] == "D")
    gf = sum(m["gf"] for m in partidos)
    gc = sum(m["gc"] for m in partidos)
    dg = gf - gc
    pts = pg * 3 + pe
    pts_max = pj * 3

    ppg = round(pts / pj, 2) if pj > 0 else 0.0
    win_rate = round((pg / pj) * 100, 1) if pj > 0 else 0.0
    draw_rate = round((pe / pj) * 100, 1) if pj > 0 else 0.0
    loss_rate = round((pp / pj) * 100, 1) if pj > 0 else 0.0
    rendimiento = round((pts / pts_max) * 100, 1) if pts_max > 0 else 0.0

    gf_prom = round(gf / pj, 2) if pj > 0 else 0.0
    gc_prom = round(gc / pj, 2) if pj > 0 else 0.0

    porterias_cero = sum(1 for m in partidos if m["gc"] == 0)
    pct_porteria_cero = round((porterias_cero / pj) * 100, 1) if pj > 0 else 0.0

    partidos_marcando = sum(1 for m in partidos if m["gf"] > 0)
    pct_marcando = round((partidos_marcando / pj) * 100, 1) if pj > 0 else 0.0

    con_stats = [m for m in partidos if m.get("tiene_stats_reporte")]
    n_stats = len(con_stats)
    posesion_media = round(sum(m.get("posesion", 50) for m in con_stats) / n_stats, 1) if n_stats > 0 else 0.0
    ocasiones_media = round(sum(m.get("ocasiones", 0) for m in con_stats) / n_stats, 1) if n_stats > 0 else 0.0
    tiros_puerta_media = round(sum(m.get("tiros_puerta", 0) for m in con_stats) / n_stats, 1) if n_stats > 0 else 0.0

    # Racha actual y últimos 5
    ultimos_5 = partidos[-5:] if partidos else []
    racha_actual_texto = "Sin partidos"
    racha_actual_tipo = "neutral"
    if partidos:
        ultimo_res = partidos[-1]["resultado"]
        cont_igual = 0
        for m in reversed(partidos):
            if m["resultado"] == ultimo_res:
                cont_igual += 1
            else:
                break
        if ultimo_res == "V":
            racha_actual_texto = f"{cont_igual} {'Victoria' if cont_igual == 1 else 'Victorias'} seg."
            racha_actual_tipo = "win"
        elif ultimo_res == "E":
            racha_actual_texto = f"{cont_igual} {'Empate' if cont_igual == 1 else 'Empates'} seg."
            racha_actual_tipo = "draw"
        else:
            racha_actual_texto = f"{cont_igual} {'Derrota' if cont_igual == 1 else 'Derrotas'} seg."
            racha_actual_tipo = "loss"

    # Racha invicto
    invicto_count = 0
    for m in reversed(partidos):
        if m["resultado"] in ("V", "E"):
            invicto_count += 1
        else:
            break

    # Mayor victoria y peor derrota
    victorias = [m for m in partidos if m["resultado"] == "V"]
    derrotas = [m for m in partidos if m["resultado"] == "D"]
    mayor_victoria = max(victorias, key=lambda x: (x["dg"], x["gf"])) if victorias else None
    peor_derrota = min(derrotas, key=lambda x: (x["dg"], -x["gc"])) if derrotas else None

    return {
        "pj": pj,
        "pg": pg,
        "pe": pe,
        "pp": pp,
        "pts": pts,
        "pts_max": pts_max,
        "ppg": ppg,
        "win_rate": win_rate,
        "draw_rate": draw_rate,
        "loss_rate": loss_rate,
        "rendimiento": rendimiento,
        "gf": gf,
        "gc": gc,
        "dg": dg,
        "gf_prom": gf_prom,
        "gc_prom": gc_prom,
        "porterias_cero": porterias_cero,
        "pct_porteria_cero": pct_porteria_cero,
        "partidos_marcando": partidos_marcando,
        "pct_marcando": pct_marcando,
        "posesion_media": posesion_media,
        "ocasiones_media": ocasiones_media,
        "tiros_puerta_media": tiros_puerta_media,
        "ultimos_5": ultimos_5,
        "racha_actual_texto": racha_actual_texto,
        "racha_actual_tipo": racha_actual_tipo,
        "invicto_count": invicto_count,
        "mayor_victoria": mayor_victoria,
        "peor_derrota": peor_derrota,
    }


def _construir_splits_kpis(partidos: list[dict]) -> dict:
    partidos_local = [m for m in partidos if m["condicion"] == "Local"]
    partidos_visit = [m for m in partidos if m["condicion"] == "Visitante"]
    partidos_v1 = [m for m in partidos if m.get("vuelta") == 1]
    partidos_v2 = [m for m in partidos if m.get("vuelta") == 2]
    return {
        "todos": _calcular_kpis_bloque(partidos),
        "local": _calcular_kpis_bloque(partidos_local),
        "visitante": _calcular_kpis_bloque(partidos_visit),
        "vuelta_1": _calcular_kpis_bloque(partidos_v1),
        "vuelta_2": _calcular_kpis_bloque(partidos_v2),
    }


_CACHE_RENDIMIENTO: dict[tuple, dict] = {}


def invalidar_cache_rendimiento():
    """Limpia la caché en memoria de rendimiento de equipos."""
    global _CACHE_RENDIMIENTO
    _CACHE_RENDIMIENTO.clear()


def construir_rendimiento_equipo(id_equipo: str, ruta_plantilla_reciente: Path | None) -> dict:
    id_eq = id_equipo.lower()
    from core.season_service import get_active_season_id
    ruta_mtime = 0.0
    if ruta_plantilla_reciente and Path(ruta_plantilla_reciente).exists():
        try:
            ruta_mtime = Path(ruta_plantilla_reciente).stat().st_mtime
        except OSError:
            pass
    cache_key = (get_active_season_id(), id_eq, ruta_mtime)
    if cache_key in _CACHE_RENDIMIENTO:
        return _CACHE_RENDIMIENTO[cache_key]

    info_club = equipos_liga.get(id_eq, {})
    div_num = info_club.get("division", 1)
    comp_liga_slug = "Primera" if div_num == 1 else "Segunda"
    comp_liga_nombre = "Primera División" if div_num == 1 else "Segunda División"

    parser_ronda = ParserRonda(equipos_liga)
    parser_rep = ParserReporte(equipos_liga)

    # ------------------------------------------------------------------
    # 1. Cargar plantilla actual del club para metadatos de jugadores
    # ------------------------------------------------------------------
    jugadores_base = cargar_jugadores(ruta_plantilla_reciente) if ruta_plantilla_reciente else []
    mapa_plantilla = {}
    for j in jugadores_base:
        nom_raw = j[0].strip()
        clave_nom = nom_raw.lower()
        nat = j[2]
        iso = detectar_iso2(nat)
        bandera = flag_svg(iso)
        st, tk, ps, sh = int(j[3]), int(j[4]), int(j[5]), int(j[6])
        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        mapa_plantilla[clave_nom] = {
            "nombre": nom_raw,
            "nombre_limpio": nom_raw.replace("_", " "),
            "edad": int(j[1]) if str(j[1]).isdigit() else 0,
            "nat": nat.upper(),
            "iso": iso,
            "flag": bandera,
            "foto": foto_jugador(nom_raw),
            "posicion": pos,
            "pos_larga": pos_larga,
            "pos_clase": posicion_chip(pos),
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "potencial": pot,
            "fit": int(j[26]) if len(j) > 26 and str(j[26]).isdigit() else 100,
            "en_plantilla_actual": True,
        }

    # Acumulador de estadísticas de jugadores por competición y global
    # Claves de ámbito: 'global', 'liga', 'federacion', 'rey', 'regional', 'supercopa'
    ambitos_jugadores = {
        "global": {},
        "liga": {},
        "federacion": {},
        "rey": {},
        "regional": {},
        "supercopa": {},
    }

    def _obtener_entry_jugador(ambito: str, nombre_raw: str, pos_hint: str = "", st_h: int = 0, tk_h: int = 0, ps_h: int = 0, sh_h: int = 0):
        bucket = ambitos_jugadores[ambito]
        clave = nombre_raw.strip().lower()
        if clave not in bucket:
            meta = mapa_plantilla.get(clave)
            if meta:
                pos_final = meta["posicion"]
                pos_clase = meta["pos_clase"]
                pos_larga = meta["pos_larga"]
                foto = meta["foto"]
                flag = meta["flag"]
                nat = meta["nat"]
                edad = meta["edad"]
                pot = meta["potencial"]
                fit = meta["fit"]
                st_v, tk_v, ps_v, sh_v = meta["st"], meta["tk"], meta["ps"], meta["sh"]
                en_plantilla = True
            else:
                pos_final = (pos_hint or "MF").upper()
                if pos_final not in ("GK", "DF", "DM", "MF", "AM", "FW"):
                    pos_final = detectar_posicion_por_stats(st_h, tk_h, ps_h, sh_h) if (st_h or tk_h or ps_h or sh_h) else "MF"
                pos_clase = posicion_chip(pos_final)
                pos_larga = pos_final
                foto = foto_jugador(nombre_raw)
                flag = None
                nat = "-"
                edad = 0
                pot = round(potencial_jugador(st_h, tk_h, ps_h, sh_h), 2) if (st_h or tk_h or ps_h or sh_h) else 0.0
                fit = 100
                st_v, tk_v, ps_v, sh_v = st_h, tk_h, ps_h, sh_h
                en_plantilla = False

            bucket[clave] = {
                "clave": clave,
                "nombre": nombre_raw.strip(),
                "nombre_limpio": nombre_raw.strip().replace("_", " "),
                "foto": foto,
                "flag": flag,
                "nat": nat,
                "edad": edad,
                "posicion": pos_final,
                "pos_larga": pos_larga,
                "pos_clase": pos_clase,
                "st": st_v,
                "tk": tk_v,
                "ps": ps_v,
                "sh": sh_v,
                "potencial": pot,
                "fit": fit,
                "en_plantilla_actual": en_plantilla,
                "convocado": 0,
                "pj": 0,
                "titular": 0,
                "suplente": 0,
                "minutos": 0,
                "goles": 0,
                "asistencias": 0,
                "contribucion": 0,
                "tiros": 0,
                "pases_clave": 0,
                "entradas": 0,
                "paradas": 0,
                "goles_encajados": 0,
                "porterias_cero": 0,
                "mvp": 0,
                "amarillas": 0,
                "rojas": 0,
                "kab": 0,
                "tab": 0,
                "pab": 0,
                "sab": 0,
                "exp_total": 0,
            }
        return bucket[clave]

    # Inicializar todos los jugadores de la plantilla actual en 'global' y 'liga' para que aparezcan aunque tengan 0 PJ
    for clave, meta in mapa_plantilla.items():
        for amb in ambitos_jugadores.keys():
            _obtener_entry_jugador(amb, meta["nombre"])

    def _procesar_partido_y_reporte(
        m,
        carpeta_ronda: Path,
        comp_key: str,
        comp_slug_url: str,
        comp_nombre: str,
        ronda_nombre: str,
        etiqueta_ronda: str,
        numero_jornada: int = 0,
        vuelta: int = 0,
    ) -> dict | None:
        cod_loc = (getattr(m.local, "codigo", "") or "").lower()
        cod_vis = (getattr(m.visitante, "codigo", "") or "").lower()
        if id_eq not in (cod_loc, cod_vis):
            return None
        if m.goles_local is None or m.goles_visitante is None:
            return None

        es_local = (cod_loc == id_eq)
        rival_id = cod_vis if es_local else cod_loc
        info_rival = equipos_liga.get(rival_id, {})
        rival_nombre = info_rival.get("nombre") or traducir_equipos(rival_id)
        rival_color = info_rival.get("color", "#64748b")

        gl = int(m.goles_local)
        gv = int(m.goles_visitante)
        gf = gl if es_local else gv
        gc = gv if es_local else gl
        dg = gf - gc

        if gf > gc:
            res = "V"
            pts_partido = 3
        elif gf == gc:
            res = "E"
            pts_partido = 1
        else:
            res = "D"
            pts_partido = 0

        archivo_rep = carpeta_ronda / f"{cod_loc}_{cod_vis}.txt"
        tiene_reporte = archivo_rep.exists()
        url_reporte = f"/reporte/{comp_slug_url}/{ronda_nombre}/{cod_loc}_{cod_vis}" if tiene_reporte else None

        tiene_stats_reporte = False
        posesion_eq = 50
        posesion_riv = 50
        ocasiones_eq = 0
        ocasiones_riv = 0
        disparos_eq = 0
        disparos_riv = 0
        tiros_puerta_eq = 0
        tiros_puerta_riv = 0
        corners_eq = 0
        corners_riv = 0
        faltas_eq = 0
        faltas_riv = 0
        tactica_eq = ""
        tactica_riv = ""
        goleadores_eq = []
        goleadores_riv = []
        mvp_nombre = ""
        mvp_es_nuestro = False

        if tiene_reporte:
            try:
                rep = parser_rep.parsear(archivo_rep)
                est_eq = rep.estadisticas.local if es_local else rep.estadisticas.visitante
                est_rv = rep.estadisticas.visitante if es_local else rep.estadisticas.local
                det_eq = rep.detalles_local if es_local else rep.detalles_visitante
                det_rv = rep.detalles_visitante if es_local else rep.detalles_local

                tiene_stats_reporte = True
                posesion_eq = est_eq.posesion or 50
                posesion_riv = est_rv.posesion or 50
                ocasiones_eq = est_eq.ocasiones
                ocasiones_riv = est_rv.ocasiones
                disparos_eq = est_eq.disparos
                disparos_riv = est_rv.disparos
                tiros_puerta_eq = est_eq.puerta
                tiros_puerta_riv = est_rv.puerta
                corners_eq = est_eq.corners
                corners_riv = est_rv.corners
                faltas_eq = est_eq.faltas
                faltas_riv = est_rv.faltas

                tactica_eq = (rep.cabecera.tactica_local if es_local else rep.cabecera.tactica_visitante) or ""
                tactica_riv = (rep.cabecera.tactica_visitante if es_local else rep.cabecera.tactica_local) or ""

                goleadores_eq = [g.replace("_", " ") for g in (det_eq.goleadores or [])]
                goleadores_riv = [g.replace("_", " ") for g in (det_rv.goleadores or [])]

                # Determinar MVP del partido
                mejor_jug_partido = None
                if getattr(rep.detalles_local, "es_mvp_partido", False):
                    mejor_jug_partido = rep.detalles_local.mejor_jugador
                    mvp_es_nuestro = es_local
                elif getattr(rep.detalles_visitante, "es_mvp_partido", False):
                    mejor_jug_partido = rep.detalles_visitante.mejor_jugador
                    mvp_es_nuestro = (not es_local)
                elif getattr(m, "mvp", None) and getattr(m.mvp, "jugador", None):
                    mejor_jug_partido = m.mvp.jugador
                    eq_mvp_cod = nombre_a_abreviatura(getattr(m.mvp, "equipo", ""))
                    mvp_es_nuestro = (eq_mvp_cod == id_eq)
                elif getattr(det_eq, "mejor_jugador", None):
                    mejor_jug_partido = det_eq.mejor_jugador
                    mvp_es_nuestro = True

                if mejor_jug_partido:
                    mvp_nombre = mejor_jug_partido.replace("_", " ")

                # Conjunto de titulares del equipo en este partido
                once_eq = rep.cabecera.once_local if es_local else rep.cabecera.once_visitante
                nombres_titulares = {jt.nombre.strip().lower() for jt in (once_eq or [])}

                # Estadísticas de jugadores del equipo
                jugs_partido = [
                    j for j in (rep.jugadores or [])
                    if j and getattr(j.equipo, "codigo", "").lower() == id_eq
                ]

                for j in jugs_partido:
                    es_tit = j.nombre.strip().lower() in nombres_titulares
                    es_mvp_j = bool(mejor_jug_partido and j.nombre.strip().lower() == mejor_jug_partido.strip().lower() and mvp_es_nuestro)

                    for amb in (comp_key, "global"):
                        entry = _obtener_entry_jugador(
                            amb,
                            j.nombre,
                            pos_hint=j.posicion,
                            st_h=j.st,
                            tk_h=j.tk,
                            ps_h=j.ps,
                            sh_h=j.sh,
                        )
                        entry["convocado"] += 1
                        if j.minutos > 0:
                            entry["pj"] += 1
                            if es_tit:
                                entry["titular"] += 1
                            else:
                                entry["suplente"] += 1
                        entry["minutos"] += j.minutos
                        entry["goles"] += j.goles
                        entry["asistencias"] += j.asistencias
                        entry["contribucion"] = entry["goles"] + entry["asistencias"]
                        entry["tiros"] += j.tiros
                        entry["pases_clave"] += j.pases_clave
                        entry["entradas"] += j.entradas_ganadas
                        entry["paradas"] += j.paradas
                        if entry["posicion"] == "GK" and j.minutos > 0:
                            entry["goles_encajados"] += gc
                            if gc == 0 and j.minutos >= 45:
                                entry["porterias_cero"] += 1
                        if es_mvp_j:
                            entry["mvp"] += 1
                        entry["amarillas"] += j.amarillas
                        entry["rojas"] += j.rojas
                        entry["kab"] += j.kab
                        entry["tab"] += j.tab
                        entry["pab"] += j.pab
                        entry["sab"] += j.sab
                        entry["exp_total"] = entry["kab"] + entry["tab"] + entry["pab"] + entry["sab"]

            except Exception:
                pass
        else:
            # Fallback al resumen de ronda si no existe archivo de reporte individual
            for ev in getattr(m, "eventos", []):
                if not getattr(ev, "jugador", None):
                    continue
                eq_ev_cod = (getattr(getattr(ev, "equipo", None), "codigo", "") or "").lower()
                tipo_str = (ev.tipo.value if hasattr(ev.tipo, "value") else str(ev.tipo)).lower().strip()
                if "autogol" in tipo_str or "og" in tipo_str:
                    continue
                if eq_ev_cod == id_eq:
                    if tipo_str in ("gol", "penalti"):
                        goleadores_eq.append(f"{ev.jugador.replace('_', ' ')} ({ev.minuto}')")
                        for amb in (comp_key, "global"):
                            entry = _obtener_entry_jugador(amb, ev.jugador)
                            entry["goles"] += 1
                            entry["contribucion"] = entry["goles"] + entry["asistencias"]
                    elif tipo_str in ("expulsion", "roja", "doble_amarilla"):
                        for amb in (comp_key, "global"):
                            entry = _obtener_entry_jugador(amb, ev.jugador)
                            entry["rojas"] += 1
                elif eq_ev_cod == rival_id and tipo_str in ("gol", "penalti"):
                    goleadores_riv.append(f"{ev.jugador.replace('_', ' ')} ({ev.minuto}')")

            mvp_obj = getattr(m, "mvp", None)
            if mvp_obj and getattr(mvp_obj, "jugador", None):
                mvp_nombre = mvp_obj.jugador.replace("_", " ")
                eq_mvp_cod = nombre_a_abreviatura(getattr(mvp_obj, "equipo", ""))
                if eq_mvp_cod == id_eq:
                    mvp_es_nuestro = True
                    for amb in (comp_key, "global"):
                        entry = _obtener_entry_jugador(amb, mvp_obj.jugador)
                        entry["mvp"] += 1

        return {
            "comp_key": comp_key,
            "comp_nombre": comp_nombre,
            "ronda": ronda_nombre,
            "etiqueta_ronda": etiqueta_ronda,
            "jornada": numero_jornada,
            "vuelta": vuelta,
            "es_local": es_local,
            "condicion": "Local" if es_local else "Visitante",
            "local_id": cod_loc,
            "local_nombre": equipos_liga.get(cod_loc, {}).get("nombre") or traducir_equipos(cod_loc),
            "visitante_id": cod_vis,
            "visitante_nombre": equipos_liga.get(cod_vis, {}).get("nombre") or traducir_equipos(cod_vis),
            "rival_id": rival_id,
            "rival_nombre": rival_nombre,
            "rival_escudo": f"/static/escudos/{rival_id}.png",
            "rival_color": rival_color,
            "goles_local": gl,
            "goles_visitante": gv,
            "gf": gf,
            "gc": gc,
            "dg": dg,
            "marcador": f"{gl} - {gv}",
            "marcador_perspectiva": f"{gf} - {gc}",
            "resultado": res,
            "pts": pts_partido,
            "porteria_cero": (gc == 0),
            "tiene_reporte": tiene_reporte,
            "url_reporte": url_reporte,
            "tiene_stats_reporte": tiene_stats_reporte,
            "posesion": posesion_eq,
            "posesion_rival": posesion_riv,
            "ocasiones": ocasiones_eq,
            "ocasiones_rival": ocasiones_riv,
            "disparos": disparos_eq,
            "disparos_rival": disparos_riv,
            "tiros_puerta": tiros_puerta_eq,
            "tiros_puerta_rival": tiros_puerta_riv,
            "corners": corners_eq,
            "corners_rival": corners_riv,
            "faltas": faltas_eq,
            "faltas_rival": faltas_riv,
            "tactica": tactica_eq,
            "tactica_rival": tactica_riv,
            "goleadores": goleadores_eq,
            "goleadores_rival": goleadores_riv,
            "mvp_nombre": mvp_nombre,
            "mvp_es_nuestro": mvp_es_nuestro,
            "prorroga": bool(getattr(m, "prorroga", False)),
            "penaltis": bool(getattr(m, "penaltis", False)),
        }

    # ------------------------------------------------------------------
    # 2. LIGA (1ª o 2ª División): Evolución Jornada a Jornada + Partidos
    # ------------------------------------------------------------------
    base_dirs_liga = [f"competiciones/{comp_liga_slug}", "competiciones/Liga"]
    stats_liga = {
        cod: {
            "id": cod,
            "nombre": info["nombre"],
            "pj": 0, "pg": 0, "pe": 0, "pp": 0,
            "gf": 0, "gc": 0, "dif": 0, "pts": 0,
        }
        for cod, info in equipos_liga.items()
        if info.get("division") == div_num
    }

    partidos_liga_procesados = set()
    partidos_liga_club = []
    evolucion_liga = []

    for num_j in range(1, 31):
        hubo_partidos_jornada = False
        partido_club_en_j = None

        for b_dir in base_dirs_liga:
            dir_j = season_path(f"{b_dir}/J{num_j}")
            if not dir_j.exists():
                continue
            ronda = parser_ronda.parsear(dir_j)
            if not ronda or not ronda.partidos:
                continue

            for m in ronda.partidos:
                loc = (getattr(m.local, "codigo", "") or "").lower()
                vis = (getattr(m.visitante, "codigo", "") or "").lower()
                gl = m.goles_local
                gv = m.goles_visitante
                clave_m = (num_j, loc, vis)
                if clave_m in partidos_liga_procesados:
                    continue
                if loc in stats_liga and vis in stats_liga and gl is not None and gv is not None:
                    partidos_liga_procesados.add(clave_m)
                    hubo_partidos_jornada = True

                    stats_liga[loc]["pj"] += 1
                    stats_liga[vis]["pj"] += 1
                    stats_liga[loc]["gf"] += gl
                    stats_liga[loc]["gc"] += gv
                    stats_liga[vis]["gf"] += gv
                    stats_liga[vis]["gc"] += gl
                    stats_liga[loc]["dif"] += (gl - gv)
                    stats_liga[vis]["dif"] += (gv - gl)

                    if gl > gv:
                        stats_liga[loc]["pg"] += 1
                        stats_liga[loc]["pts"] += 3
                        stats_liga[vis]["pp"] += 1
                    elif gl < gv:
                        stats_liga[vis]["pg"] += 1
                        stats_liga[vis]["pts"] += 3
                        stats_liga[loc]["pp"] += 1
                    else:
                        stats_liga[loc]["pe"] += 1
                        stats_liga[loc]["pts"] += 1
                        stats_liga[vis]["pe"] += 1
                        stats_liga[vis]["pts"] += 1

                    if id_eq in (loc, vis):
                        vuelta_num = 1 if num_j <= 15 else 2
                        info_m = _procesar_partido_y_reporte(
                            m=m,
                            carpeta_ronda=dir_j,
                            comp_key="liga",
                            comp_slug_url=comp_liga_slug,
                            comp_nombre=comp_liga_nombre,
                            ronda_nombre=f"J{num_j}",
                            etiqueta_ronda=f"Jornada {num_j}",
                            numero_jornada=num_j,
                            vuelta=vuelta_num,
                        )
                        if info_m:
                            partidos_liga_club.append(info_m)
                            partido_club_en_j = info_m

        if hubo_partidos_jornada:
            tabla_j = sorted(
                stats_liga.values(),
                key=lambda x: (-x["pts"], -x["dif"], -x["gf"], x["nombre"])
            )
            puesto_j = next((idx for idx, r in enumerate(tabla_j, 1) if r["id"] == id_eq), 16)
            mi_fila = stats_liga[id_eq]
            lider_pts = tabla_j[0]["pts"] if tabla_j else 0

            if partido_club_en_j is not None:
                partido_club_en_j["puesto_jornada"] = puesto_j
                partido_club_en_j["pts_acumulados"] = mi_fila["pts"]
                partido_club_en_j["dif_acumulada"] = mi_fila["dif"]

            evolucion_liga.append({
                "jornada": num_j,
                "etiqueta": f"J{num_j}",
                "vuelta": 1 if num_j <= 15 else 2,
                "puesto": puesto_j,
                "pts": mi_fila["pts"],
                "dif": mi_fila["dif"],
                "gf": mi_fila["gf"],
                "gc": mi_fila["gc"],
                "pj": mi_fila["pj"],
                "distancia_lider": lider_pts - mi_fila["pts"],
                "rival": partido_club_en_j["rival_nombre"] if partido_club_en_j else "Sin partido",
                "rival_id": partido_club_en_j["rival_id"] if partido_club_en_j else "",
                "condicion": partido_club_en_j["condicion"] if partido_club_en_j else "-",
                "marcador": partido_club_en_j["marcador"] if partido_club_en_j else "-",
                "resultado": partido_club_en_j["resultado"] if partido_club_en_j else "-",
                "url_reporte": partido_club_en_j["url_reporte"] if partido_club_en_j else None,
            })

    # Playout / Playoff en Liga si existiera
    for ronda_extra in ("Playout", "Semifinales", "Final"):
        dir_ex = season_path(f"competiciones/{comp_liga_slug}/{ronda_extra}")
        if dir_ex.exists():
            r_ex = parser_ronda.parsear(dir_ex)
            if r_ex and r_ex.partidos:
                partidos_eq_r = [
                    m for m in r_ex.partidos
                    if id_eq in ((getattr(m.local, "codigo", "") or "").lower(), (getattr(m.visitante, "codigo", "") or "").lower())
                ]
                for idx_m, m in enumerate(partidos_eq_r, 1):
                    info_m = _procesar_partido_y_reporte(
                        m=m,
                        carpeta_ronda=dir_ex,
                        comp_key="liga",
                        comp_slug_url=comp_liga_slug,
                        comp_nombre=comp_liga_nombre,
                        ronda_nombre=ronda_extra,
                        etiqueta_ronda=_formatear_etiqueta_ronda(ronda_extra, idx_m, len(partidos_eq_r)),
                        numero_jornada=0,
                        vuelta=0,
                    )
                    if info_m:
                        partidos_liga_club.append(info_m)

    tabla_liga_actual = calcular_clasificacion_desde_jornadas(
        division=div_num,
        base_dirs=base_dirs_liga,
    )
    fila_liga_actual = next((r for r in tabla_liga_actual if r["id"] == id_eq), None)
    puesto_liga_actual = fila_liga_actual["puesto"] if fila_liga_actual else "-"
    mejor_puesto_liga = min((e["puesto"] for e in evolucion_liga), default=puesto_liga_actual)
    peor_puesto_liga = max((e["puesto"] for e in evolucion_liga), default=puesto_liga_actual)

    # ------------------------------------------------------------------
    # 3. ESCANEAR COPAS (Federación, Rey, Regional, Supercopa)
    # ------------------------------------------------------------------
    def _escanear_competicion_copas(comp_key: str, carpeta_rel: str, comp_slug_url: str, comp_nombre: str, orden_rondas: list[str]) -> tuple[list[dict], str]:
        base_c = season_path(carpeta_rel)
        partidos_comp = []
        ultima_ronda_etiqueta = "No participó"
        if not base_c.exists():
            return partidos_comp, ultima_ronda_etiqueta

        # Recoger carpetas según orden_rondas + cualquier otra subcarpeta
        carpetas_disp = {d.name.lower(): d for d in base_c.iterdir() if d.is_dir() and d.name.lower() not in ("premercado", "postmercado")}
        secuencia = []
        vistos = set()
        for r_nom in orden_rondas:
            if r_nom.lower() in carpetas_disp:
                secuencia.append(carpetas_disp[r_nom.lower()])
                vistos.add(r_nom.lower())
        for k_low, d_path in sorted(carpetas_disp.items()):
            if k_low not in vistos:
                secuencia.append(d_path)

        partidos_vistos = set()
        for dir_r in secuencia:
            ronda_obj = parser_ronda.parsear(dir_r)
            if not ronda_obj or not ronda_obj.partidos:
                continue

            partidos_eq = [
                m for m in ronda_obj.partidos
                if id_eq in ((getattr(m.local, "codigo", "") or "").lower(), (getattr(m.visitante, "codigo", "") or "").lower())
                and m.goles_local is not None and m.goles_visitante is not None
            ]
            total_eq_ronda = len(partidos_eq)
            for idx_m, m in enumerate(partidos_eq, 1):
                loc = (getattr(m.local, "codigo", "") or "").lower()
                vis = (getattr(m.visitante, "codigo", "") or "").lower()
                clave_u = (dir_r.name.lower(), loc, vis, m.orden)
                if clave_u in partidos_vistos:
                    continue
                partidos_vistos.add(clave_u)

                num_j = int(dir_r.name[1:]) if (dir_r.name.upper().startswith("J") and dir_r.name[1:].isdigit()) else 0
                etiqueta = _formatear_etiqueta_ronda(dir_r.name, idx_m, total_eq_ronda)
                info_m = _procesar_partido_y_reporte(
                    m=m,
                    carpeta_ronda=dir_r,
                    comp_key=comp_key,
                    comp_slug_url=comp_slug_url,
                    comp_nombre=comp_nombre,
                    ronda_nombre=dir_r.name,
                    etiqueta_ronda=etiqueta,
                    numero_jornada=num_j,
                    vuelta=0,
                )
                if info_m:
                    partidos_comp.append(info_m)
                    if num_j > 0:
                        ultima_ronda_etiqueta = f"Fase Liga (J{num_j})"
                    else:
                        ultima_ronda_etiqueta = ETIQUETAS_RONDA.get(dir_r.name, dir_r.name)

        return partidos_comp, ultima_ronda_etiqueta

    rondas_fede = [f"J{i}" for i in range(1, 9)] + ["Previa", "Octavos", "Cuartos", "Semifinales", "Final"]
    partidos_fede, fase_fede = _escanear_competicion_copas(
        "federacion", "competiciones/Federacion", "Federacion", "Copa Federación", rondas_fede
    )
    # Posición en Liguilla de Copa Federación
    tabla_fede_liga = calcular_clasificacion_desde_jornadas(0, ["competiciones/Federacion"])
    fila_fede_liga = next((r for r in tabla_fede_liga if r["id"] == id_eq), None)
    puesto_fede_liga = fila_fede_liga["puesto"] if (fila_fede_liga and fila_fede_liga["pj"] > 0) else None
    if puesto_fede_liga and fase_fede.startswith("Fase Liga"):
        fase_fede = f"{puesto_fede_liga}º en Fase Liga"

    rondas_copas = ["Previa", "Dieciseisavos", "Octavos", "Cuartos", "Semifinales", "Semis", "Final"]
    partidos_rey, fase_rey = _escanear_competicion_copas(
        "rey", "competiciones/Rey", "Rey", "Copa del Rey", rondas_copas
    )
    partidos_regional, fase_regional = _escanear_competicion_copas(
        "regional", "competiciones/Regional", "Regional", "Copa Regional", rondas_copas
    )
    partidos_supercopa, fase_supercopa = _escanear_competicion_copas(
        "supercopa", "competiciones/Supercopa", "Supercopa", "Supercopa Visual ESMS", ["Semifinales", "Semis", "Final"]
    )

    # ------------------------------------------------------------------
    # 4. ESTRUCTURAR COMPETICIONES DEL CLUB Y GLOBAL
    # ------------------------------------------------------------------
    todos_los_partidos_club = (
        partidos_liga_club
        + partidos_fede
        + partidos_rey
        + partidos_regional
        + partidos_supercopa
    )

    competiciones_detalle = [
        {
            "key": "liga",
            "nombre": comp_liga_nombre,
            "nombre_corto": "Liga",
            "icono": "fa-trophy" if div_num == 1 else "fa-medal",
            "color": "#e11d48" if div_num == 1 else "#0284c7",
            "bg_soft": "rgba(225, 29, 72, 0.1)" if div_num == 1 else "rgba(2, 132, 199, 0.1)",
            "url": "/primera" if div_num == 1 else "/segunda",
            "url_stats": "/estadisticas/primera" if div_num == 1 else "/estadisticas/segunda",
            "estado_actual": f"{puesto_liga_actual}º Clasificado" if puesto_liga_actual != "-" else "En curso",
            "puesto_actual": puesto_liga_actual,
            "mejor_puesto": mejor_puesto_liga,
            "peor_puesto": peor_puesto_liga,
            "participa": len(partidos_liga_club) > 0,
            "partidos": partidos_liga_club,
            "kpis": _construir_splits_kpis(partidos_liga_club),
        },
        {
            "key": "federacion",
            "nombre": "Copa Federación",
            "nombre_corto": "Copa Federación",
            "icono": "fa-shield-halved",
            "color": "#0d9488",
            "bg_soft": "rgba(13, 148, 136, 0.1)",
            "url": "/federacion",
            "url_stats": "/estadisticas/federacion",
            "estado_actual": fase_fede,
            "puesto_liguilla": puesto_fede_liga,
            "participa": len(partidos_fede) > 0,
            "partidos": partidos_fede,
            "kpis": _construir_splits_kpis(partidos_fede),
        },
        {
            "key": "rey",
            "nombre": "Copa del Rey",
            "nombre_corto": "Copa del Rey",
            "icono": "fa-crown",
            "color": "#d97706",
            "bg_soft": "rgba(217, 119, 6, 0.1)",
            "url": "/coparey",
            "url_stats": "/estadisticas/coparey",
            "estado_actual": fase_rey,
            "participa": len(partidos_rey) > 0,
            "partidos": partidos_rey,
            "kpis": _construir_splits_kpis(partidos_rey),
        },
        {
            "key": "regional",
            "nombre": "Copa Regional",
            "nombre_corto": "Copa Regional",
            "icono": "fa-flag",
            "color": "#ea580c",
            "bg_soft": "rgba(234, 88, 12, 0.1)",
            "url": "/regional",
            "url_stats": "/estadisticas/regional",
            "estado_actual": fase_regional,
            "participa": len(partidos_regional) > 0,
            "partidos": partidos_regional,
            "kpis": _construir_splits_kpis(partidos_regional),
        },
        {
            "key": "supercopa",
            "nombre": "Supercopa Visual ESMS",
            "nombre_corto": "Supercopa",
            "icono": "fa-star",
            "color": "#4f46e5",
            "bg_soft": "rgba(79, 70, 229, 0.1)",
            "url": "/supercopa",
            "url_stats": "/estadisticas/supercopa",
            "estado_actual": fase_supercopa,
            "participa": len(partidos_supercopa) > 0,
            "partidos": partidos_supercopa,
            "kpis": _construir_splits_kpis(partidos_supercopa),
        },
    ]

    competiciones_activas = [c for c in competiciones_detalle if c["participa"] or c["key"] == "liga"]
    kpis_global_club = _construir_splits_kpis(todos_los_partidos_club)

    # ------------------------------------------------------------------
    # 5. PROCESAR DASHBOARD DE JUGADORES POR COMPETICIÓN Y GLOBAL
    # ------------------------------------------------------------------
    orden_pos = {"GK": 1, "DF": 2, "DM": 3, "MF": 4, "AM": 5, "FW": 6}
    datos_jugadores_por_ambito = {}

    for amb_key, bucket in ambitos_jugadores.items():
        lista_jug = []
        for j in bucket.values():
            # En copas donde un jugador no fue ni convocado ni está activo, aún podemos mostrar la plantilla o filtrar
            mins = j["minutos"]
            tiros = j["tiros"]
            j["goles_por_90"] = round((j["goles"] / mins) * 90, 2) if mins >= 45 else 0.0
            j["asist_por_90"] = round((j["asistencias"] / mins) * 90, 2) if mins >= 45 else 0.0
            j["contrib_por_90"] = round((j["contribucion"] / mins) * 90, 2) if mins >= 45 else 0.0
            j["efectividad_tiro"] = round((j["goles"] / tiros) * 100, 1) if tiros > 0 else 0.0
            j["orden_pos"] = orden_pos.get(j["posicion"], 9)
            lista_jug.append(j)

        # Ordenar por defecto: más minutos, luego contribución, luego potencial
        lista_jug.sort(key=lambda x: (-x["minutos"], -x["contribucion"], -x["pj"], -x["potencial"]))

        # Líderes del ámbito
        con_goles = [x for x in lista_jug if x["goles"] > 0]
        con_asist = [x for x in lista_jug if x["asistencias"] > 0]
        con_contrib = [x for x in lista_jug if x["contribucion"] > 0]
        con_mvp = [x for x in lista_jug if x["mvp"] > 0]
        con_min = [x for x in lista_jug if x["minutos"] > 0]
        con_paradas = [x for x in lista_jug if x["posicion"] == "GK" and (x["paradas"] > 0 or x["minutos"] > 0)]
        con_entradas = [x for x in lista_jug if x["entradas"] > 0]
        con_pases = [x for x in lista_jug if x["pases_clave"] > 0]

        max_goleador = max(con_goles, key=lambda x: (x["goles"], x["asistencias"], -x["minutos"])) if con_goles else None
        max_asistente = max(con_asist, key=lambda x: (x["asistencias"], x["pases_clave"], -x["minutos"])) if con_asist else None
        max_contrib = max(con_contrib, key=lambda x: (x["contribucion"], x["goles"], -x["minutos"])) if con_contrib else None
        max_mvp = max(con_mvp, key=lambda x: (x["mvp"], x["contribucion"], x["minutos"])) if con_mvp else None
        max_minutos = max(con_min, key=lambda x: (x["minutos"], x["pj"], x["titular"])) if con_min else None
        mejor_gk = max(con_paradas, key=lambda x: (x["paradas"], x["porterias_cero"], x["minutos"])) if con_paradas else None
        muro_def = max(con_entradas, key=lambda x: (x["entradas"], x["minutos"])) if con_entradas else None
        motor_creativo = max(con_pases, key=lambda x: (x["pases_clave"], x["asistencias"], x["minutos"])) if con_pases else None

        top_goleadores = sorted(con_goles, key=lambda x: (-x["goles"], -x["asistencias"], x["minutos"]))[:6]
        top_asistentes = sorted(con_asist, key=lambda x: (-x["asistencias"], -x["pases_clave"], x["minutos"]))[:6]
        top_contribucion = sorted(con_contrib, key=lambda x: (-x["contribucion"], -x["goles"], x["minutos"]))[:8]
        top_defensivos = sorted(con_entradas, key=lambda x: (-x["entradas"], -x["minutos"]))[:6]
        top_creativos = sorted(con_pases, key=lambda x: (-x["pases_clave"], -x["asistencias"]))[:6]

        # Totales acumulados de plantilla en este ámbito
        tot_goles = sum(x["goles"] for x in lista_jug)
        tot_asist = sum(x["asistencias"] for x in lista_jug)
        tot_tiros = sum(x["tiros"] for x in lista_jug)
        tot_kps = sum(x["pases_clave"] for x in lista_jug)
        tot_ktk = sum(x["entradas"] for x in lista_jug)
        tot_sav = sum(x["paradas"] for x in lista_jug)
        tot_mvp = sum(x["mvp"] for x in lista_jug)
        tot_amarillas = sum(x["amarillas"] for x in lista_jug)
        tot_rojas = sum(x["rojas"] for x in lista_jug)
        jugadores_utilizados = sum(1 for x in lista_jug if x["pj"] > 0)

        datos_jugadores_por_ambito[amb_key] = {
            "jugadores": lista_jug,
            "jugadores_utilizados": jugadores_utilizados,
            "totales": {
                "goles": tot_goles,
                "asistencias": tot_asist,
                "contribucion": tot_goles + tot_asist,
                "tiros": tot_tiros,
                "pases_clave": tot_kps,
                "entradas": tot_ktk,
                "paradas": tot_sav,
                "mvp": tot_mvp,
                "amarillas": tot_amarillas,
                "rojas": tot_rojas,
            },
            "lideres": {
                "goleador": max_goleador,
                "asistente": max_asistente,
                "contribucion": max_contrib,
                "mvp": max_mvp,
                "minutos": max_minutos,
                "portero": mejor_gk,
                "defensa": muro_def,
                "creativo": motor_creativo,
            },
            "rankings": {
                "goleadores": top_goleadores,
                "asistentes": top_asistentes,
                "contribucion": top_contribucion,
                "defensivos": top_defensivos,
                "creativos": top_creativos,
            },
        }

    resultado = {
        "comp_liga_slug": comp_liga_slug,
        "comp_liga_nombre": comp_liga_nombre,
        "puesto_liga_actual": puesto_liga_actual,
        "mejor_puesto_liga": mejor_puesto_liga,
        "peor_puesto_liga": peor_puesto_liga,
        "fila_liga_actual": fila_liga_actual,
        "tabla_liga_actual": tabla_liga_actual,
        "evolucion_liga": evolucion_liga,
        "partidos_liga": partidos_liga_club,
        "kpis_liga": _construir_splits_kpis(partidos_liga_club),
        "competiciones_detalle": competiciones_detalle,
        "competiciones_activas": competiciones_activas,
        "todos_los_partidos_club": todos_los_partidos_club,
        "kpis_global_club": kpis_global_club,
        "jugadores_por_ambito": datos_jugadores_por_ambito,
    }
    _CACHE_RENDIMIENTO[cache_key] = resultado
    return resultado

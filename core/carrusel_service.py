from pathlib import Path
import re
import copy
from core.constants import (
    equipos_liga,
    traducir_equipos,
    extraer_marcador_linea_resumen,
    nombre_a_abreviatura,
)
from core.league_service import calcular_clasificacion_desde_jornadas
from core.parser.parser_ronda import ParserRonda
from core.parser_reporte.parser_reporte import ParserReporte
from core.season_service import season_path


CONFIG_COMPETICIONES = {
    "primera": {
        "slug": "primera",
        "nombre": "Primera División",
        "division": 1,
        "carpetas": ["competiciones/Primera", "competiciones/Liga"],
        "color": "#e11d48",
        "icono": "fa-trophy",
        "es_liga": True,
        "max_jornadas": 30,
    },
    "segunda": {
        "slug": "segunda",
        "nombre": "Segunda División",
        "division": 2,
        "carpetas": ["competiciones/Segunda", "competiciones/Liga"],
        "color": "#0284c7",
        "icono": "fa-medal",
        "es_liga": True,
        "max_jornadas": 30,
    },
    "federacion": {
        "slug": "federacion",
        "nombre": "Copa Federación",
        "division": 0,
        "carpetas": ["competiciones/Federacion"],
        "color": "#0d9488",
        "icono": "fa-shield-halved",
        "es_liga": True,
        "max_jornadas": 8,
        "rondas_orden": ["Previa", "Octavos", "Cuartos", "Semifinales", "Final"],
    },
    "rey": {
        "slug": "rey",
        "nombre": "Copa del Rey",
        "division": None,
        "carpetas": ["competiciones/Rey"],
        "color": "#d97706",
        "icono": "fa-crown",
        "es_liga": False,
        "rondas_orden": ["Previa", "Dieciseisavos", "Octavos", "Cuartos", "Semifinales", "Final"],
    },
    "regional": {
        "slug": "regional",
        "nombre": "Copa Regional",
        "division": None,
        "carpetas": ["competiciones/Regional"],
        "color": "#ea580c",
        "icono": "fa-flag",
        "es_liga": False,
        "rondas_orden": ["Octavos", "Cuartos", "Semifinales", "Final"],
    },
    "supercopa": {
        "slug": "supercopa",
        "nombre": "Supercopa Visual ESMS",
        "division": None,
        "carpetas": ["competiciones/Supercopa"],
        "color": "#4f46e5",
        "icono": "fa-star",
        "es_liga": False,
        "rondas_orden": ["Cuartos", "Semifinales", "Final"],
    },
}

ALIAS_COMPETICIONES = {
    "coparey": "rey",
    "copa_del_rey": "rey",
    "copa-del-rey": "rey",
    "copa": "rey",
    "supercopa_lfv": "supercopa",
    "supercopa-lfv": "supercopa",
    "copa_regional": "regional",
    "copa-regional": "regional",
    "copa_federacion": "federacion",
    "copa-federacion": "federacion",
    "liga": "primera",
}

# ---------------------------------------------------------------------------
# CACHÉ EN MEMORIA PARA CARRUSEL
# ---------------------------------------------------------------------------
_CARRUSEL_CACHE = {}


def invalidar_cache_carrusel():
    """Limpia la caché de datos de carrusel (útil tras simular partidos)."""
    _CARRUSEL_CACHE.clear()


def normalizar_competicion_slug(slug: str) -> str:
    s = (slug or "primera").strip().lower()
    return ALIAS_COMPETICIONES.get(s, s)


def _carpeta_tiene_partidos_disputados(p: Path, ronda_str: str) -> bool:
    """
    Comprueba si una carpeta de ronda/jornada contiene partidos disputados con crónica.
    No se considera disponible una carpeta que solo contenga el calendario programado (ej: J20.txt sin resultados).
    """
    if not p.exists() or not p.is_dir():
        return False

    # 1. Si contiene actas individuales de partidos (ej: fcb_rma.txt, ala_atm.txt)
    for f in p.glob("*.txt"):
        if f.stem.lower() in (ronda_str.lower(), "clasificacion", "posiciones", "totales"):
            continue
        if "_" in f.stem:
            return True

    # 2. Si el fichero de resumen de la ronda contiene marcadores jugados (\\d+ - \\d+)
    f_res = p / f"{ronda_str}.txt"
    if not f_res.exists():
        f_res = p / f"{ronda_str.upper()}.txt"
    if not f_res.exists():
        f_res = p / f"{ronda_str.lower()}.txt"
    if not f_res.exists():
        for f in p.glob("*.txt"):
            if f.stem.lower() == ronda_str.lower():
                f_res = f
                break
    if f_res and f_res.exists():
        try:
            txt = f_res.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\d+\s*-\s*\d+", txt):
                return True
        except Exception:
            pass

    return False


def listar_jornadas_disponibles(comp_slug: str = "primera") -> list[dict]:
    norm_slug = normalizar_competicion_slug(comp_slug)
    cfg = CONFIG_COMPETICIONES.get(norm_slug, CONFIG_COMPETICIONES["primera"])
    resultado = []

    if cfg["es_liga"]:
        max_j = cfg.get("max_jornadas", 30)
        for num_j in range(1, max_j + 1):
            ronda_str = f"J{num_j}"
            tiene_archivos = False
            for base_rel in cfg["carpetas"]:
                p = season_path(f"{base_rel}/{ronda_str}")
                if not p.exists():
                    p = season_path(f"{base_rel}/{ronda_str.lower()}")
                if _carpeta_tiene_partidos_disputados(p, ronda_str):
                    tiene_archivos = True
                    break
            resultado.append({
                "clave": ronda_str,
                "numero": num_j,
                "etiqueta": f"Jornada {num_j}",
                "disponible": tiene_archivos,
            })
        if "rondas_orden" in cfg:
            for r_nom in cfg["rondas_orden"]:
                tiene_archivos = False
                for base_rel in cfg["carpetas"]:
                    p = season_path(f"{base_rel}/{r_nom}")
                    if _carpeta_tiene_partidos_disputados(p, r_nom):
                        tiene_archivos = True
                        break
                resultado.append({
                    "clave": r_nom,
                    "numero": 0,
                    "etiqueta": r_nom,
                    "disponible": tiene_archivos,
                })
    else:
        for r_nom in cfg.get("rondas_orden", []):
            tiene_archivos = False
            for base_rel in cfg["carpetas"]:
                p = season_path(f"{base_rel}/{r_nom}")
                if _carpeta_tiene_partidos_disputados(p, r_nom):
                    tiene_archivos = True
                    break
            resultado.append({
                "clave": r_nom,
                "numero": 0,
                "etiqueta": r_nom,
                "disponible": tiene_archivos,
            })

    return resultado


def construir_datos_carrusel(competicion_raw: str, ronda_raw: str) -> dict:
    comp_key = normalizar_competicion_slug(competicion_raw)
    if comp_key not in CONFIG_COMPETICIONES:
        comp_key = "primera"

    cfg = CONFIG_COMPETICIONES[comp_key]
    div_filtro = cfg["division"]
    ronda_nombre = (ronda_raw or "").strip()
    if ronda_nombre.lower() in ("default", "actual", "none", "null", ""):
        ronda_nombre = ""

    jornadas_disp = listar_jornadas_disponibles(comp_key)
    disponibles_con_partidos = [j for j in jornadas_disp if j["disponible"]]

    if not ronda_nombre:
        if disponibles_con_partidos:
            ronda_nombre = disponibles_con_partidos[-1]["clave"]
        else:
            ronda_nombre = "J1" if cfg["es_liga"] else (cfg.get("rondas_orden", ["Octavos"])[0])

    # Normalizar ronda_nombre mayúsculas
    if ronda_nombre.lower().startswith("j") and ronda_nombre[1:].isdigit():
        ronda_nombre = f"J{int(ronda_nombre[1:])}"

    # Localizar carpeta de la ronda
    carpeta_ronda = None
    for base_rel in cfg["carpetas"]:
        cand = season_path(f"{base_rel}/{ronda_nombre}")
        if not cand.exists():
            cand = season_path(f"{base_rel}/{ronda_nombre.lower()}")
        if cand.exists():
            carpeta_ronda = cand
            break

    # Comprobación de caché
    cache_mtime = 0.0
    cache_count = 0
    if carpeta_ronda and carpeta_ronda.exists():
        try:
            cache_mtime = carpeta_ronda.stat().st_mtime
            archivos_txt = list(carpeta_ronda.glob("*.txt"))
            cache_count = len(archivos_txt)
            if archivos_txt:
                cache_mtime = max(cache_mtime, max(f.stat().st_mtime for f in archivos_txt))
        except Exception:
            pass

    cache_key = (comp_key, ronda_nombre, cache_mtime, cache_count)
    if cache_key in _CARRUSEL_CACHE:
        return copy.deepcopy(_CARRUSEL_CACHE[cache_key])

    parser_ronda = ParserRonda(equipos_liga)
    parser_rep = ParserReporte(equipos_liga)

    partidos_carrusel = []
    master_timeline = []

    # Determinar si es jornada de liga y número
    es_jornada_liga = bool(cfg["es_liga"] and ronda_nombre.startswith("J") and ronda_nombre[1:].isdigit())
    num_jornada = int(ronda_nombre[1:]) if es_jornada_liga else 0

    # 1. Tabla de clasificación inicial previa a la jornada
    tabla_previa = []
    if cfg["es_liga"]:
        if es_jornada_liga and num_jornada > 1:
            tabla_raw = calcular_clasificacion_desde_jornadas(
                division=div_filtro,
                base_dirs=cfg["carpetas"],
                max_jornada=num_jornada - 1,
            )
        else:
            # J1 o sin partidos previos: todos a 0 pts
            if div_filtro in (0, None, (1, 2), [1, 2]):
                div_cond = lambda d: d in (1, 2)
            else:
                div_cond = lambda d: d == div_filtro

            tabla_raw = [
                {
                    "id": cod,
                    "nombre": info["nombre"],
                    "color": info.get("color", "#0f172a"),
                    "escudo": f"/static/escudos/{cod}.png",
                    "pj": 0, "pg": 0, "pe": 0, "pp": 0,
                    "gf": 0, "gc": 0, "dif": 0, "pts": 0,
                }
                for cod, info in sorted(equipos_liga.items(), key=lambda x: x[1]["nombre"])
                if div_cond(info.get("division"))
            ]

        for idx, r in enumerate(tabla_raw, 1):
            tabla_previa.append({
                "puesto_inicial": idx,
                "id": r["id"],
                "nombre": r["nombre"],
                "escudo": r.get("escudo") or f"/static/escudos/{r['id']}.png",
                "color": r.get("color", "#0f172a"),
                "pj": r["pj"],
                "pg": r["pg"],
                "pe": r["pe"],
                "pp": r["pp"],
                "gf": r["gf"],
                "gc": r["gc"],
                "dif": r["dif"],
                "pts": r["pts"],
            })

    # Mapeo rápido de tabla previa por ID
    mapa_previa = {r["id"]: r for r in tabla_previa}

    if carpeta_ronda and carpeta_ronda.exists():
        ronda_obj = parser_ronda.parsear(carpeta_ronda)
        partidos_ronda = ronda_obj.partidos if ronda_obj else []

        for p_idx, m in enumerate(partidos_ronda, 1):
            cod_loc = (getattr(m.local, "codigo", "") or "").lower()
            cod_vis = (getattr(m.visitante, "codigo", "") or "").lower()
            if not cod_loc or not cod_vis:
                continue

            # Si es liga divisional, verificar que pertenece a la categoría
            if div_filtro in (1, 2):
                if equipos_liga.get(cod_loc, {}).get("division") != div_filtro:
                    continue

            info_loc = equipos_liga.get(cod_loc, {})
            info_vis = equipos_liga.get(cod_vis, {})
            nom_loc = info_loc.get("nombre") or traducir_equipos(cod_loc)
            nom_vis = info_vis.get("nombre") or traducir_equipos(cod_vis)
            col_loc = info_loc.get("color", "#e11d48")
            col_vis = info_vis.get("color", "#0284c7")
            if col_loc.lower() == col_vis.lower():
                col_vis = "#2563eb"

            partido_id = f"{cod_loc}_{cod_vis}"
            archivo_rep = carpeta_ronda / f"{partido_id}.txt"
            tiene_rep = archivo_rep.exists()

            gl_final = int(m.goles_local) if m.goles_local is not None else 0
            gv_final = int(m.goles_visitante) if m.goles_visitante is not None else 0
            descanso_l = 0
            descanso_v = 0

            url_reporte = f"/reporte/{cfg['slug'].capitalize()}/{ronda_nombre}/{partido_id}"

            eventos_partido = []
            running_gl = 0
            running_gv = 0
            rep = None

            if tiene_rep:
                try:
                    rep = parser_rep.parsear(archivo_rep)
                    gl_final = rep.estadisticas.goles_local
                    gv_final = rep.estadisticas.goles_visitante

                    # Marcador descanso si existe evento descanso o estadísticas
                    if hasattr(rep.estadisticas, "descanso_local") and rep.estadisticas.descanso_local is not None:
                        descanso_l = rep.estadisticas.descanso_local
                        descanso_v = rep.estadisticas.descanso_visitante
                    else:
                        for ev in rep.eventos:
                            if ev.tipo == "descanso":
                                m_d = re.search(r"(\d+)\s*-\s*(\d+)", ev.descripcion)
                                if m_d:
                                    descanso_l = int(m_d.group(1))
                                    descanso_v = int(m_d.group(2))
                                break

                    def parse_goleadores(lista):
                        res = {}
                        for s in lista or []:
                            m_j = re.search(r"([A-Za-z0-9_]+)\s*\(([\d\s,penag]+)\)", s)
                            if m_j:
                                nom = m_j.group(1).replace("_", " ")
                                for ms in re.findall(r"\d+", m_j.group(2)):
                                    res[int(ms)] = nom
                        return res

                    mapa_goleadores_loc = parse_goleadores(getattr(rep.detalles_local, "goleadores", []))
                    mapa_goleadores_vis = parse_goleadores(getattr(rep.detalles_visitante, "goleadores", []))

                    for ev_idx, ev in enumerate(rep.eventos):
                        tipo_norm = ev.tipo.lower()
                        # IMPORTANTE: 'penalti' NO es un gol automáticamente; sólo 'gol' y 'autogol'
                        es_gol_raw = tipo_norm in ("gol", "autogol")
                        es_roja = tipo_norm in ("roja", "tarjeta_roja", "doble_amarilla", "expulsion")
                        es_amarilla = tipo_norm in ("amarilla", "tarjeta_amarilla")
                        es_lesion = (tipo_norm == "lesion")

                        eq_cod = (getattr(ev.equipo, "codigo", "") or "").lower() if ev.equipo else ""
                        es_lado_local = (eq_cod == cod_loc)

                        es_gol = False
                        jugador_limpio = (ev.jugador or "").replace("_", " ")
                        alerta = ev.descripcion.replace("_", " ")

                        # Evaluar goles con clamp contra gl_final y gv_final oficiales
                        if es_gol_raw:
                            if tipo_norm == "autogol":
                                equipo_beneficiado = "visitante" if es_lado_local else "local"
                            else:
                                equipo_beneficiado = "local" if es_lado_local else "visitante"

                            ev_min = int(ev.minuto) if ev.minuto else 1
                            if not jugador_limpio:
                                if equipo_beneficiado == "local":
                                    jugador_limpio = mapa_goleadores_loc.get(ev_min)
                                    if not jugador_limpio:
                                        for gm, nom_g in mapa_goleadores_loc.items():
                                            if abs(gm - ev_min) <= 2:
                                                jugador_limpio = nom_g
                                                break
                                else:
                                    jugador_limpio = mapa_goleadores_vis.get(ev_min)
                                    if not jugador_limpio:
                                        for gm, nom_g in mapa_goleadores_vis.items():
                                            if abs(gm - ev_min) <= 2:
                                                jugador_limpio = nom_g
                                                break

                            if not jugador_limpio:
                                jugador_limpio = f"Jugador de {nom_loc if equipo_beneficiado == 'local' else nom_vis}"

                            if equipo_beneficiado == "local":
                                if running_gl < gl_final:
                                    running_gl += 1
                                    es_gol = True
                                    if tipo_norm == "autogol":
                                        alerta = f"⚽ ¡AUTOGOL! {jugador_limpio} marca en propia meta a favor de {nom_loc} ({running_gl} - {running_gv})"
                                    else:
                                        alerta = f"⚽ ¡GOOOOOL! {jugador_limpio} marca para {nom_loc} ({running_gl} - {running_gv})"
                                else:
                                    # Descartado como gol para no sobrepasar el marcador oficial
                                    tipo_norm = "ocasion"
                                    alerta = f"⚠️ Gran ocasión de {jugador_limpio} ({nom_loc}) que roza el gol"
                            else:
                                if running_gv < gv_final:
                                    running_gv += 1
                                    es_gol = True
                                    if tipo_norm == "autogol":
                                        alerta = f"⚽ ¡AUTOGOL! {jugador_limpio} marca en propia meta a favor de {nom_vis} ({running_gl} - {running_gv})"
                                    else:
                                        alerta = f"⚽ ¡GOOOOOL! {jugador_limpio} marca para {nom_vis} ({running_gl} - {running_gv})"
                                else:
                                    tipo_norm = "ocasion"
                                    alerta = f"⚠️ Gran ocasión de {jugador_limpio} ({nom_vis}) que roza el gol"

                        elif es_roja:
                            alerta = f"🟥 ¡EXPULSIÓN! Tarjeta roja para {jugador_limpio} ({nom_loc if es_lado_local else nom_vis})"
                        elif es_lesion:
                            alerta = f"🚑 Lesión: {jugador_limpio} ({nom_loc if es_lado_local else nom_vis}) debe ser atendido"
                        elif es_amarilla:
                            alerta = f"🟨 Tarjeta amarilla para {jugador_limpio} ({nom_loc if es_lado_local else nom_vis})"

                        ev_dict = {
                            "partido_id": partido_id,
                            "minuto": int(ev.minuto) if ev.minuto else 1,
                            "anadido": int(ev.añadido) if ev.añadido else 0,
                            "tipo": tipo_norm,
                            "es_gol": es_gol,
                            "es_roja": es_roja,
                            "es_amarilla": es_amarilla,
                            "es_lesion": es_lesion,
                            "lado": "local" if es_lado_local else "visitante",
                            "equipo_id": eq_cod,
                            "equipo_nombre": nom_loc if es_lado_local else nom_vis,
                            "rival_nombre": nom_vis if es_lado_local else nom_loc,
                            "jugador": jugador_limpio,
                            "descripcion": ev.descripcion.replace("_", " "),
                            "alerta_texto": alerta,
                            "gl_tras_evento": running_gl,
                            "gv_tras_evento": running_gv,
                            "score_str": f"{running_gl} - {running_gv}",
                            "lineas": [l.replace("_", " ") for l in (ev.lineas or [])[:3]],
                        }
                        eventos_partido.append(ev_dict)

                except Exception:
                    pass

            # ---------------------------------------------------------------
            # RECONCILIADOR DE GOLES FALTANTES (INTEGRIDAD TOTAL DE MARCADOR)
            # ---------------------------------------------------------------
            goles_pend_loc = gl_final - running_gl
            goles_pend_vis = gv_final - running_gv

            if goles_pend_loc > 0 or goles_pend_vis > 0:
                def _extraer_goleadores_acta(lista_str):
                    res = []
                    for s in lista_str or []:
                        m_j = re.search(r"([A-Za-z0-9_]+)\s*\(([\d\s,penag]+)\)", s)
                        if m_j:
                            nom = m_j.group(1).replace("_", " ")
                            min_strs = re.findall(r"\d+", m_j.group(2))
                            for ms in min_strs:
                                res.append((int(ms), nom))
                    return res

                acta_loc = _extraer_goleadores_acta(getattr(rep.detalles_local, "goleadores", [])) if rep else []
                acta_vis = _extraer_goleadores_acta(getattr(rep.detalles_visitante, "goleadores", [])) if rep else []

                mins_loc_existentes = {e["minuto"] for e in eventos_partido if e.get("es_gol") and e.get("lado") == "local"}
                mins_vis_existentes = {e["minuto"] for e in eventos_partido if e.get("es_gol") and e.get("lado") == "visitante"}

                tiene_indebida = bool(rep and getattr(rep, "estadisticas", None) and getattr(rep.estadisticas, "indebida_texto", None))

                # Reconciliar goles locales
                for min_g, nom_g in acta_loc:
                    if running_gl >= gl_final:
                        break
                    if min_g not in mins_loc_existentes:
                        mins_loc_existentes.add(min_g)
                        running_gl += 1
                        eventos_partido.append({
                            "partido_id": partido_id,
                            "minuto": min_g,
                            "anadido": 0,
                            "tipo": "gol",
                            "es_gol": True,
                            "es_roja": False,
                            "es_amarilla": False,
                            "es_lesion": False,
                            "lado": "local",
                            "equipo_id": cod_loc,
                            "equipo_nombre": nom_loc,
                            "rival_nombre": nom_vis,
                            "jugador": nom_g,
                            "descripcion": f"Gol anotado por {nom_g}",
                            "alerta_texto": f"⚽ ¡GOOOOOL! {nom_g} anota para {nom_loc}",
                            "gl_tras_evento": running_gl,
                            "gv_tras_evento": running_gv,
                            "score_str": f"{running_gl} - {running_gv}",
                            "lineas": [],
                        })

                while running_gl < gl_final:
                    fake_m = min(89, 22 + (running_gl * 20))
                    desc_motivo = "Resolución federativa / Sanción" if tiene_indebida else f"Gol de {nom_loc}"
                    running_gl += 1
                    eventos_partido.append({
                        "partido_id": partido_id,
                        "minuto": fake_m,
                        "anadido": 0,
                        "tipo": "gol",
                        "es_gol": True,
                        "es_roja": False,
                        "es_amarilla": False,
                        "es_lesion": False,
                        "lado": "local",
                        "equipo_id": cod_loc,
                        "equipo_nombre": nom_loc,
                        "rival_nombre": nom_vis,
                        "jugador": f"Gol de {nom_loc}",
                        "descripcion": desc_motivo,
                        "alerta_texto": f"⚽ ¡GOL! {nom_loc} suma en el marcador ({desc_motivo})",
                        "gl_tras_evento": running_gl,
                        "gv_tras_evento": running_gv,
                        "score_str": f"{running_gl} - {running_gv}",
                        "lineas": [],
                    })

                # Reconciliar goles visitantes
                for min_g, nom_g in acta_vis:
                    if running_gv >= gv_final:
                        break
                    if min_g not in mins_vis_existentes:
                        mins_vis_existentes.add(min_g)
                        running_gv += 1
                        eventos_partido.append({
                            "partido_id": partido_id,
                            "minuto": min_g,
                            "anadido": 0,
                            "tipo": "gol",
                            "es_gol": True,
                            "es_roja": False,
                            "es_amarilla": False,
                            "es_lesion": False,
                            "lado": "visitante",
                            "equipo_id": cod_vis,
                            "equipo_nombre": nom_vis,
                            "rival_nombre": nom_loc,
                            "jugador": nom_g,
                            "descripcion": f"Gol anotado por {nom_g}",
                            "alerta_texto": f"⚽ ¡GOOOOOL! {nom_g} anota para {nom_vis}",
                            "gl_tras_evento": running_gl,
                            "gv_tras_evento": running_gv,
                            "score_str": f"{running_gl} - {running_gv}",
                            "lineas": [],
                        })

                while running_gv < gv_final:
                    fake_m = min(89, 25 + (running_gv * 22))
                    desc_motivo = "Resolución federativa / Sanción" if tiene_indebida else f"Gol de {nom_vis}"
                    running_gv += 1
                    eventos_partido.append({
                        "partido_id": partido_id,
                        "minuto": fake_m,
                        "anadido": 0,
                        "tipo": "gol",
                        "es_gol": True,
                        "es_roja": False,
                        "es_amarilla": False,
                        "es_lesion": False,
                        "lado": "visitante",
                        "equipo_id": cod_vis,
                        "equipo_nombre": nom_vis,
                        "rival_nombre": nom_loc,
                        "jugador": f"Gol de {nom_vis}",
                        "descripcion": desc_motivo,
                        "alerta_texto": f"⚽ ¡GOL! {nom_vis} suma en el marcador ({desc_motivo})",
                        "gl_tras_evento": running_gl,
                        "gv_tras_evento": running_gv,
                        "score_str": f"{running_gl} - {running_gv}",
                        "lineas": [],
                    })

            # Reordenar cronológicamente eventos del partido y recalcular tanteador progresivo exacto
            eventos_partido.sort(key=lambda x: (
                x["minuto"],
                x["anadido"],
                0 if x["es_gol"] else (1 if x["es_roja"] else 2)
            ))

            curr_l = 0
            curr_v = 0
            for ev in eventos_partido:
                if ev["es_gol"]:
                    if ev["lado"] == "local":
                        curr_l += 1
                    else:
                        curr_v += 1
                    if "GOOOOOL" in ev["alerta_texto"] or "¡GOL!" in ev["alerta_texto"] or "AUTOGOL" in ev["alerta_texto"]:
                        ev["alerta_texto"] = re.sub(r"\(\d+\s*-\s*\d+\)", f"({curr_l} - {curr_v})", ev["alerta_texto"])
                ev["gl_tras_evento"] = curr_l
                ev["gv_tras_evento"] = curr_v
                ev["score_str"] = f"{curr_l} - {curr_v}"

            # Extraer estadísticas para el modal interactivo de detalles de partido
            stats_loc = getattr(rep, "estadisticas", None) and getattr(rep.estadisticas, "local", None)
            stats_vis = getattr(rep, "estadisticas", None) and getattr(rep.estadisticas, "visitante", None)
            match_stats = {
                "posesion_l": getattr(stats_loc, "posesion", 50) if stats_loc else 50,
                "posesion_v": getattr(stats_vis, "posesion", 50) if stats_vis else 50,
                "tiros_l": getattr(stats_loc, "disparos", 0) if stats_loc else 0,
                "tiros_v": getattr(stats_vis, "disparos", 0) if stats_vis else 0,
                "puerta_l": getattr(stats_loc, "puerta", 0) if stats_loc else 0,
                "puerta_v": getattr(stats_vis, "puerta", 0) if stats_vis else 0,
                "corners_l": getattr(stats_loc, "corners", 0) if stats_loc else 0,
                "corners_v": getattr(stats_vis, "corners", 0) if stats_vis else 0,
                "faltas_l": getattr(stats_loc, "faltas", 0) if stats_loc else 0,
                "faltas_v": getattr(stats_vis, "faltas", 0) if stats_vis else 0,
                "amarillas_l": getattr(stats_loc, "amarillas", 0) if stats_loc else 0,
                "amarillas_v": getattr(stats_vis, "amarillas", 0) if stats_vis else 0,
                "rojas_l": getattr(stats_loc, "rojas", 0) if stats_loc else 0,
                "rojas_v": getattr(stats_vis, "rojas", 0) if stats_vis else 0,
                "mvp": (getattr(rep.detalles_local, "mejor_jugador", None) or getattr(rep.detalles_visitante, "mejor_jugador", None) or "").replace("_", " ") if rep else "",
                "indebida": getattr(rep.estadisticas, "indebida_texto", "") or "" if rep else "",
                "goleadores_l": [g.replace("_", " ") for g in (getattr(rep.detalles_local, "goleadores", []) or [])] if rep else [],
                "goleadores_v": [g.replace("_", " ") for g in (getattr(rep.detalles_visitante, "goleadores", []) or [])] if rep else [],
            }

            # Añadir partido al carrusel
            partido_obj = {
                "id": partido_id,
                "orden": p_idx,
                "local_id": cod_loc,
                "local_nombre": nom_loc,
                "local_escudo": f"/static/escudos/{cod_loc}.png",
                "local_color": col_loc,
                "visitante_id": cod_vis,
                "visitante_nombre": nom_vis,
                "visitante_escudo": f"/static/escudos/{cod_vis}.png",
                "visitante_color": col_vis,
                "gl_final": gl_final,
                "gv_final": gv_final,
                "marcador_final": f"{gl_final} - {gv_final}",
                "descanso_l": descanso_l,
                "descanso_v": descanso_v,
                "marcador_descanso": f"{descanso_l} - {descanso_v}",
                "url_reporte": url_reporte,
                "tiene_reporte": tiene_rep,
                "eventos": eventos_partido,
                "stats": match_stats,
            }
            partidos_carrusel.append(partido_obj)

            # Volcar eventos a la línea temporal maestra
            for ev in eventos_partido:
                master_timeline.append({
                    **ev,
                    "partido_local_id": cod_loc,
                    "partido_local_nombre": nom_loc,
                    "partido_visitante_id": cod_vis,
                    "partido_visitante_nombre": nom_vis,
                    "url_reporte": url_reporte,
                })

    # Ordenar línea temporal maestra cronológicamente:
    # 1º minuto, 2º tiempo añadido, 3º goles antes que otras jugadas del mismo minuto
    master_timeline.sort(key=lambda x: (
        x["minuto"],
        x["anadido"],
        0 if x["es_gol"] else (1 if x["es_roja"] else 2)
    ))

    # Anotar en tabla_previa los rivales de esta jornada
    for p in partidos_carrusel:
        if p["local_id"] in mapa_previa:
            mapa_previa[p["local_id"]]["juega_en_carrusel"] = True
            mapa_previa[p["local_id"]]["partido_id"] = p["id"]
            mapa_previa[p["local_id"]]["es_local"] = True
            mapa_previa[p["local_id"]]["rival_id"] = p["visitante_id"]
            mapa_previa[p["local_id"]]["rival_nombre"] = p["visitante_nombre"]
        if p["visitante_id"] in mapa_previa:
            mapa_previa[p["visitante_id"]]["juega_en_carrusel"] = True
            mapa_previa[p["visitante_id"]]["partido_id"] = p["id"]
            mapa_previa[p["visitante_id"]]["es_local"] = False
            mapa_previa[p["visitante_id"]]["rival_id"] = p["local_id"]
            mapa_previa[p["visitante_id"]]["rival_nombre"] = p["local_nombre"]

    # Cuadro de eliminatorias para competiciones no liga (Copas) o fases KO
    cruces_eliminatoria = []
    if not cfg["es_liga"] or not es_jornada_liga:
        for p in partidos_carrusel:
            cruces_eliminatoria.append({
                "id": p["id"],
                "local_id": p["local_id"],
                "local_nombre": p["local_nombre"],
                "local_escudo": p["local_escudo"],
                "visitante_id": p["visitante_id"],
                "visitante_nombre": p["visitante_nombre"],
                "visitante_escudo": p["visitante_escudo"],
                "gl_final": p["gl_final"],
                "gv_final": p["gv_final"],
                "marcador_final": p["marcador_final"],
                "descanso": p["marcador_descanso"],
                "url_reporte": p["url_reporte"],
            })

    # Máximo minuto registrado en la fecha (soporte para prórrogas 90'+ y 120')
    max_minuto_jornada = 90
    for ev in master_timeline:
        if ev.get("minuto") and ev["minuto"] > max_minuto_jornada:
            max_minuto_jornada = ev["minuto"]

    total_partidos = len(partidos_carrusel)
    total_goles = sum(p["gl_final"] + p["gv_final"] for p in partidos_carrusel)
    promedio_goles = round(total_goles / total_partidos, 2) if total_partidos > 0 else 0.0

    # Partido con más goles en la fecha
    partido_top_goles = None
    if partidos_carrusel:
        top_p = max(partidos_carrusel, key=lambda p: p["gl_final"] + p["gv_final"])
        partido_top_goles = {
            "nombre": f"{top_p['local_nombre']} {top_p['gl_final']} - {top_p['gv_final']} {top_p['visitante_nombre']}",
            "goles": top_p["gl_final"] + top_p["gv_final"]
        }

    # Máximo anotador de la jornada (Pichichi de la fecha)
    conteo_goleadores = {}
    for p in partidos_carrusel:
        stats = p.get("stats") or {}
        for lista in (stats.get("goleadores_l", []), stats.get("goleadores_v", [])):
            for s in lista:
                m_j = re.search(r"([A-Za-z0-9_]+)\s*\(([\d\s,penag]+)\)", s)
                if m_j:
                    nom = m_j.group(1).replace("_", " ")
                    cant = len(re.findall(r"\d+", m_j.group(2)))
                    conteo_goleadores[nom] = conteo_goleadores.get(nom, 0) + cant

    pichichi_jornada = None
    if conteo_goleadores:
        top_jug, top_cant = max(conteo_goleadores.items(), key=lambda x: x[1])
        pichichi_jornada = {"jugador": top_jug, "goles": top_cant}

    res = {
        "comp_key": comp_key,
        "comp_nombre": cfg["nombre"],
        "comp_color": cfg["color"],
        "comp_icono": cfg["icono"],
        "es_liga": es_jornada_liga if cfg.get("rondas_orden") else cfg["es_liga"],
        "ronda_nombre": ronda_nombre,
        "jornadas_disponibles": jornadas_disp,
        "partidos": partidos_carrusel,
        "master_timeline": master_timeline,
        "tabla_previa": tabla_previa,
        "cruces_eliminatoria": cruces_eliminatoria,
        "total_partidos": total_partidos,
        "total_goles": total_goles,
        "promedio_goles": promedio_goles,
        "partido_top_goles": partido_top_goles,
        "pichichi_jornada": pichichi_jornada,
        "max_minuto": max_minuto_jornada,
        "hay_prorroga": bool(max_minuto_jornada > 90),
    }

    # Guardar en caché
    _CARRUSEL_CACHE[cache_key] = res
    return copy.deepcopy(res)

"""
core/records_service.py
=======================
Servicio de Archivo Histórico, Libro Oficial de Récords, Salón de la Fama
y Vitrina de Trofeos de la Visual ESMS (ESMS 2.0).

Analiza todas las actas de partido de todas las competiciones (Liga, Copas,
Supercopa, etc.) y genera:
1. Libro Oficial de Récords (Mayores goleadas, partidos con más goles, récord
   de paradas en un solo partido, repókers/pókers individuales).
2. Rankings de Leyendas Visual ESMS (Top goleadores históricos, asistentes, Zamora
   y minutos jugados).
3. Vitrina Interactiva de Trofeos por Club (Palmarés oficial de los 32 clubes).
4. Comparador de Campeones Históricos (Duelo de equipos legendarios).
"""

from __future__ import annotations
import os
import json
import time
from pathlib import Path
from typing import Any
from core.constants import equipos_liga, traducir_equipos
from core.season_service import load_seasons_data, build_palmares_view_data

# Memoria caché en runtime para evitar re-parsear 467+ archivos en cada petición HTTP
_CACHE_RECORDS: dict[str, Any] | None = None
_CACHE_TIMESTAMP: float = 0.0
CACHE_TTL_SECONDS = 300.0  # 5 minutos
CACHE_FILE_PATH = Path(__file__).resolve().parent.parent / "records_cache.json"
RECORDS_CACHE_SCHEMA_VERSION = 2


def _obtener_logo_escudo(equipo_id_o_nombre: str) -> str:
    cod = equipo_id_o_nombre.lower().strip()
    if cod in equipos_liga:
        return f"/static/escudos/{cod}.png"
    for cid, info in equipos_liga.items():
        if info.get("nombre", "").lower() == cod:
            return f"/static/escudos/{cid}.png"
    return "/static/escudos/default.png"


def _obtener_color_club(equipo_id_o_nombre: str) -> str:
    cod = equipo_id_o_nombre.lower().strip()
    if cod in equipos_liga:
        return equipos_liga[cod].get("color", "#0284c7")
    for cid, info in equipos_liga.items():
        if info.get("nombre", "").lower() == cod:
            return info.get("color", "#0284c7")
    return "#0284c7"


def obtener_datos_records_completos(forzar_recarga: bool = False) -> dict[str, Any]:
    """
    Rastrea y consolida todos los récords de la Visual ESMS procesando las actas de partidos
    y los títulos históricos en seasons_data.json.
    """
    global _CACHE_RECORDS, _CACHE_TIMESTAMP

    ahora = time.time()
    if not forzar_recarga and _CACHE_RECORDS is not None and (ahora - _CACHE_TIMESTAMP) < CACHE_TTL_SECONDS:
        return _CACHE_RECORDS

    # Intentar cargar desde caché persistente en disco si no se fuerza recarga
    if not forzar_recarga and CACHE_FILE_PATH.exists():
        try:
            mtime = CACHE_FILE_PATH.stat().st_mtime
            if (ahora - mtime) < 3600:  # 1 hora
                with open(CACHE_FILE_PATH, "r", encoding="utf-8") as f:
                    cached_data = json.load(f)
                    if cached_data.get("_schema_version") == RECORDS_CACHE_SCHEMA_VERSION:
                        _CACHE_RECORDS = cached_data
                        _CACHE_TIMESTAMP = ahora
                        return _CACHE_RECORDS
        except Exception:
            pass

    from core.parser_reporte.parser_reporte import ParserReporte
    parser = ParserReporte(equipos_liga)

    partidos_paths = list(Path("competiciones").glob("*/*/*_*.txt"))
    # Excluir resúmenes de jornada como J1.txt o Ronda.txt (buscan el guion bajo en nombre de archivo)
    partidos_paths = [p for p in partidos_paths if "_" in p.stem]

    jugadores_agregados: dict[str, dict[str, Any]] = {}
    stats_equipo_comp: dict[tuple[str, str], dict[str, Any]] = {}
    goleadas_list: list[dict[str, Any]] = []
    partidos_mas_goles_list: list[dict[str, Any]] = []
    max_paradas_list: list[dict[str, Any]] = []
    max_goles_partido_list: list[dict[str, Any]] = []
    max_asist_partido_list: list[dict[str, Any]] = []

    total_goles_historia = 0
    total_paradas_historia = 0
    total_partidos_analizados = 0

    for p in partidos_paths:
        try:
            rep = parser.parsear(p)
            gl = rep.estadisticas.goles_local
            gv = rep.estadisticas.goles_visitante
            loc_nom = rep.cabecera.local.nombre if rep.cabecera.local else "Local"
            vis_nom = rep.cabecera.visitante.nombre if rep.cabecera.visitante else "Visitante"
            loc_id = rep.cabecera.local.codigo.lower() if rep.cabecera.local and getattr(rep.cabecera.local, "codigo", None) else (p.stem.split("_")[0].lower() if "_" in p.stem else "loc")
            vis_id = rep.cabecera.visitante.codigo.lower() if rep.cabecera.visitante and getattr(rep.cabecera.visitante, "codigo", None) else (p.stem.split("_")[1].lower() if "_" in p.stem else "vis")
            comp = p.parts[1]
            ronda = p.parts[2]

            diff = abs(gl - gv)
            tot_g = gl + gv
            total_goles_historia += tot_g
            total_partidos_analizados += 1

            ganador_nom = loc_nom if gl > gv else (vis_nom if gv > gl else "Empate")
            ganador_id = loc_id if gl > gv else (vis_id if gv > gl else "")

            match_data = {
                "local": loc_nom,
                "local_id": loc_id,
                "local_escudo": _obtener_logo_escudo(loc_id),
                "visitante": vis_nom,
                "visitante_id": vis_id,
                "visitante_escudo": _obtener_logo_escudo(vis_id),
                "goles_local": gl,
                "goles_visitante": gv,
                "marcador": f"{gl} - {gv}",
                "competicion": comp,
                "ronda": ronda,
                "diferencia": diff,
                "total_goles": tot_g,
                "ganador": ganador_nom,
                "ganador_id": ganador_id,
                "archivo": p.name,
            }

            goleadas_list.append(match_data)
            partidos_mas_goles_list.append(match_data)

            # Acumular balance por competición y club (para campeones de la temporada activa)
            comp_norm = comp.lower().strip()
            for eq_id, gf_m, gc_m in ((loc_id, gl, gv), (vis_id, gv, gl)):
                key_ec = (comp_norm, eq_id)
                if key_ec not in stats_equipo_comp:
                    stats_equipo_comp[key_ec] = {
                        "partidos": 0, "victorias": 0, "empates": 0, "derrotas": 0,
                        "goles_favor": 0, "goles_contra": 0,
                        "goleadores": {}, "porteros": {},
                    }
                st_ec = stats_equipo_comp[key_ec]
                st_ec["partidos"] += 1
                st_ec["goles_favor"] += gf_m
                st_ec["goles_contra"] += gc_m
                if gf_m > gc_m:
                    st_ec["victorias"] += 1
                elif gf_m == gc_m:
                    st_ec["empates"] += 1
                else:
                    st_ec["derrotas"] += 1

            # Estadísticas individuales del partido
            for j in rep.jugadores:
                if not j.nombre:
                    continue
                nom_clean = j.nombre.strip()
                es_local = (j.equipo == rep.cabecera.local)
                club_nom = loc_nom if es_local else vis_nom
                club_id = loc_id if es_local else vis_id

                if nom_clean not in jugadores_agregados:
                    jugadores_agregados[nom_clean] = {
                        "nombre": nom_clean,
                        "nombre_limpio": nom_clean.replace("_", " "),
                        "equipo": club_nom,
                        "equipo_id": club_id,
                        "escudo": _obtener_logo_escudo(club_id),
                        "pos": j.posicion,
                        "partidos": 0,
                        "minutos": 0,
                        "goles": 0,
                        "asistencias": 0,
                        "paradas": 0,
                        "tiros": 0,
                        "pases_clave": 0,
                        "entradas": 0,
                        "porterias_a_cero": 0,
                        "amarillas": 0,
                        "rojas": 0,
                    }

                reg = jugadores_agregados[nom_clean]
                reg["partidos"] += 1
                reg["minutos"] += j.minutos
                reg["goles"] += j.goles
                reg["asistencias"] += j.asistencias
                reg["paradas"] += j.paradas
                reg["tiros"] += j.tiros
                reg["pases_clave"] += j.pases_clave
                reg["entradas"] += j.entradas_ganadas
                reg["amarillas"] += j.amarillas
                reg["rojas"] += j.rojas
                total_paradas_historia += j.paradas

                st_comp_club = stats_equipo_comp.get((comp.lower().strip(), club_id))
                if st_comp_club is not None:
                    if j.goles > 0:
                        st_comp_club["goleadores"][nom_clean] = st_comp_club["goleadores"].get(nom_clean, 0) + j.goles
                    if j.posicion == "GK" and j.minutos > 0:
                        st_comp_club["porteros"][nom_clean] = st_comp_club["porteros"].get(nom_clean, 0) + j.minutos

                # Clean sheet para porteros
                if j.posicion == "GK" and j.minutos >= 45:
                    goles_recibidos = gv if es_local else gl
                    if goles_recibidos == 0:
                        reg["porterias_a_cero"] += 1

                # Hitos de partido
                if j.paradas >= 11:
                    max_paradas_list.append({
                        "paradas": j.paradas,
                        "jugador": nom_clean.replace("_", " "),
                        "equipo": club_nom,
                        "escudo": _obtener_logo_escudo(club_id),
                        "competicion": comp,
                        "ronda": ronda,
                        "partido": f"{loc_nom} {gl}-{gv} {vis_nom}",
                    })

                if j.goles >= 3:
                    tipo_hito = "Repóker (5 goles)" if j.goles >= 5 else ("Póker (4 goles)" if j.goles == 4 else "Hat-Trick (3 goles)")
                    max_goles_partido_list.append({
                        "goles": j.goles,
                        "tipo_hito": tipo_hito,
                        "jugador": nom_clean.replace("_", " "),
                        "equipo": club_nom,
                        "escudo": _obtener_logo_escudo(club_id),
                        "competicion": comp,
                        "ronda": ronda,
                        "partido": f"{loc_nom} {gl}-{gv} {vis_nom}",
                    })

                if j.asistencias >= 2 or j.pases_clave >= 5:
                    max_asist_partido_list.append({
                        "asistencias": j.asistencias,
                        "pases_clave": j.pases_clave,
                        "jugador": nom_clean.replace("_", " "),
                        "equipo": club_nom,
                        "escudo": _obtener_logo_escudo(club_id),
                        "competicion": comp,
                        "ronda": ronda,
                        "partido": f"{loc_nom} {gl}-{gv} {vis_nom}",
                    })

        except Exception:
            continue

    # Ordenar y filtrar récords de partidos
    goleadas_top = sorted(goleadas_list, key=lambda x: (-x["diferencia"], -x["total_goles"]))[:6]
    partidos_mas_goles_top = sorted(partidos_mas_goles_list, key=lambda x: (-x["total_goles"], -x["diferencia"]))[:6]
    max_paradas_top = sorted(max_paradas_list, key=lambda x: -x["paradas"])[:6]
    max_goles_partido_top = sorted(max_goles_partido_list, key=lambda x: -x["goles"])[:6]
    max_asist_partido_top = sorted(max_asist_partido_list, key=lambda x: (-x["asistencias"], -x["pases_clave"]))[:6]

    # Rankings de Leyendas Visual ESMS
    todos_jugadores = list(jugadores_agregados.values())

    top_goleadores = sorted(todos_jugadores, key=lambda x: (-x["goles"], -x["asistencias"], x["partidos"]))[:15]
    top_asistentes = sorted(todos_jugadores, key=lambda x: (-x["asistencias"], -x["pases_clave"], x["partidos"]))[:15]
    top_porteros = sorted([p for p in todos_jugadores if p["pos"] == "GK"], key=lambda x: (-x["porterias_a_cero"], -x["paradas"], x["partidos"]))[:15]
    top_minutos = sorted(todos_jugadores, key=lambda x: (-x["minutos"], -x["partidos"]))[:15]
    top_recuperadores = sorted(todos_jugadores, key=lambda x: (-x["entradas"], -x["partidos"]))[:15]

    # Palmarés de trofeos y vitrina por clubes
    palmares_resumen = build_palmares_view_data()
    seasons_data = load_seasons_data()
    palmares_hist = seasons_data.get("palmares_historico", [])

    # Construir vitrinas de trofeos para todos los clubes de la Visual ESMS
    vitrinas_clubes: dict[str, dict[str, Any]] = {}

    for cid, info in equipos_liga.items():
        vitrinas_clubes[cid] = {
            "id": cid,
            "nombre": info.get("nombre", cid.upper()),
            "color": info.get("color", "#0284c7"),
            "escudo": f"/static/escudos/{cid}.png",
            "division": info.get("division", 1),
            "titulos": [],
            "total_titulos": 0,
            "total_primera": 0,
            "total_segunda": 0,
            "total_rey": 0,
            "total_supercopa": 0,
            "total_federacion": 0,
            "total_regional": 0,
        }

    for temp in palmares_hist:
        num_t = temp.get("numero", 1)
        nom_t = temp.get("nombre", f"Temporada {num_t}")
        camps = temp.get("campeones") or {}

        comp_nombres = {
            "primera": ("Primera División", "👑", "#f59e0b", "/static/trofeos/primera.png"),
            "segunda": ("Segunda División", "🥈", "#0284c7", "/static/trofeos/liga.png"),
            "rey": ("Copa del Rey", "🏆", "#d97706", "/static/trofeos/rey.png"),
            "supercopa": ("Supercopa Visual ESMS", "⚡", "#4f46e5", "/static/trofeos/supercopa.png"),
            "federacion": ("Copa Federación", "🛡️", "#0d9488", "/static/trofeos/federacion.png"),
            "regional": ("Copa Regional", "🚩", "#ea580c", "/static/trofeos/regional.png"),
        }

        for comp_k, (comp_nom, comp_emoji, comp_color, comp_trofeo) in comp_nombres.items():
            campeon_cod = camps.get(comp_k)
            if campeon_cod and campeon_cod in vitrinas_clubes:
                v = vitrinas_clubes[campeon_cod]
                v["total_titulos"] += 1
                if comp_k == "primera":
                    v["total_primera"] += 1
                elif comp_k == "segunda":
                    v["total_segunda"] += 1
                elif comp_k == "rey":
                    v["total_rey"] += 1
                elif comp_k == "supercopa":
                    v["total_supercopa"] += 1
                elif comp_k == "federacion":
                    v["total_federacion"] += 1
                elif comp_k == "regional":
                    v["total_regional"] += 1

                v["titulos"].append({
                    "competicion": comp_nom,
                    "comp_key": comp_k,
                    "emoji": comp_emoji,
                    "color": comp_color,
                    "trofeo_img": comp_trofeo,
                    "temporada": nom_t,
                    "numero_temporada": num_t,
                })

    # Ordenar lista de clubes para la vitrina (los que tienen títulos primero)
    clubes_vitrina = sorted(
        vitrinas_clubes.values(),
        key=lambda x: (
            -x["total_titulos"],
            -x["total_primera"],
            -x["total_rey"],
            -x["total_supercopa"],
            x["nombre"],
        )
    )

    # Campeones históricos detallados para el comparador
    campeones_historicos = [
        {
            "id": "t1_osa",
            "comp_key": "primera",
            "temporada": 1,
            "temporada_nombre": "Temporada 1",
            "club_id": "osa",
            "club_nombre": "CA Osasuna",
            "escudo": "/static/escudos/osa.png",
            "color": "#b91c1c",
            "titulo": "Campeón de Primera División T1",
            "puntos": 68,
            "partidos": 30,
            "victorias": 21,
            "empates": 5,
            "derrotas": 4,
            "goles_favor": 58,
            "goles_contra": 22,
            "dif_goles": 36,
            "efectividad_pct": 75.5,
            "portero_titular": "S_Herrera",
            "goleador_estrella": "Budimir",
            "entrenador": "Mánager Visual ESMS",
            "estadisticas_disponibles": True,
            "descripcion": "Campeón inaugural de la Visual ESMS con un bloque defensivo implacable y máxima solidez en El Sadar.",
        },
        {
            "id": "t2_rma",
            "comp_key": "primera",
            "temporada": 2,
            "temporada_nombre": "Temporada 2",
            "club_id": "rma",
            "club_nombre": "Real Madrid",
            "escudo": "/static/escudos/rma.png",
            "color": "#1e293b",
            "titulo": "Campeón de Primera División T2",
            "puntos": 74,
            "partidos": 30,
            "victorias": 23,
            "empates": 5,
            "derrotas": 2,
            "goles_favor": 72,
            "goles_contra": 26,
            "dif_goles": 46,
            "efectividad_pct": 82.2,
            "portero_titular": "Courtois",
            "goleador_estrella": "K_Mbappe / Vinicius_Jr",
            "entrenador": "Mánager Visual ESMS",
            "estadisticas_disponibles": True,
            "descripcion": "Campeón récord de la Temporada 2 con el ataque más demoledor del torneo y solo 2 derrotas en todo el curso.",
        },
        {
            "id": "t1_eib",
            "comp_key": "rey",
            "temporada": 1,
            "temporada_nombre": "Temporada 1",
            "club_id": "eib",
            "club_nombre": "SD Eibar",
            "escudo": "/static/escudos/eib.png",
            "color": "#0284c7",
            "titulo": "Campeón de Copa del Rey T1",
            "puntos": 0,
            "partidos": 8,
            "victorias": 7,
            "empates": 1,
            "derrotas": 0,
            "goles_favor": 19,
            "goles_contra": 5,
            "dif_goles": 14,
            "efectividad_pct": 91.6,
            "portero_titular": "Luca_Zidane",
            "goleador_estrella": "Bautista",
            "entrenador": "Mánager Visual ESMS",
            "estadisticas_disponibles": True,
            "descripcion": "Gestación heroica de la Copa del Rey ganando todas las eliminatorias directas con disciplina táctica.",
        },
        {
            "id": "t2_zar",
            "comp_key": "rey",
            "temporada": 2,
            "temporada_nombre": "Temporada 2",
            "club_id": "zar",
            "club_nombre": "Real Zaragoza",
            "escudo": "/static/escudos/zar.png",
            "color": "#0284c7",
            "titulo": "Campeón de Copa del Rey T2",
            "puntos": 0,
            "partidos": 8,
            "victorias": 6,
            "empates": 2,
            "derrotas": 0,
            "goles_favor": 22,
            "goles_contra": 8,
            "dif_goles": 14,
            "efectividad_pct": 83.3,
            "portero_titular": "Poussin",
            "goleador_estrella": "Pau_Sans",
            "entrenador": "Mánager Visual ESMS",
            "estadisticas_disponibles": True,
            "descripcion": "Copa del Rey conquistada en La Romareda con un Pau Sans desatado en semifinales y la gran final.",
        },
        {
            "id": "t2_fcb",
            "comp_key": "supercopa",
            "temporada": 2,
            "temporada_nombre": "Temporada 2",
            "club_id": "fcb",
            "club_nombre": "FC Barcelona",
            "escudo": "/static/escudos/fcb.png",
            "color": "#b91c1c",
            "titulo": "Campeón de Supercopa Visual ESMS T2",
            "puntos": 0,
            "partidos": 3,
            "victorias": 3,
            "empates": 0,
            "derrotas": 0,
            "goles_favor": 9,
            "goles_contra": 2,
            "dif_goles": 7,
            "efectividad_pct": 100.0,
            "portero_titular": "Ter_Stegen",
            "goleador_estrella": "Lewandowski / L_Yamal",
            "entrenador": "Mánager Visual ESMS",
            "estadisticas_disponibles": True,
            "descripcion": "Paseo triunfal en la Supercopa imponiendo su fútbol de posesión y contundencia en las áreas.",
        },
        {
            "id": "t3_alm",
            "comp_key": "supercopa",
            "temporada": 3,
            "temporada_nombre": "Temporada 3",
            "club_id": "alm",
            "club_nombre": "UD Almería",
            "escudo": "/static/escudos/alm.png",
            "color": "#ef4444",
            "titulo": "Campeón de Supercopa Visual ESMS T3",
            "puntos": 0,
            "partidos": 3,
            "victorias": 2,
            "empates": 1,
            "derrotas": 0,
            "goles_favor": 7,
            "goles_contra": 3,
            "dif_goles": 4,
            "efectividad_pct": 88.8,
            "portero_titular": "Maximiano",
            "goleador_estrella": "Luis_Suarez",
            "entrenador": "Mánager Visual ESMS",
            "estadisticas_disponibles": True,
            "descripcion": "Conquista de la Supercopa en el curso actual superando a rivales de Primera con contragolpes letales.",
        },
    ]

    # Incorporar campeones oficiales de palmares_historico que faltaran (p. ej. Copa Federación T1/T2, Segunda o nuevos títulos)
    temporadas_activas = seasons_data.get("temporadas", [])
    temporada_actual_num = max((t.get("numero", 3) for t in temporadas_activas), default=3)
    comp_titulos_map = {
        "primera": ("Primera División", "primera"),
        "segunda": ("Segunda División", "segunda"),
        "rey": ("Copa del Rey", "rey"),
        "supercopa": ("Supercopa Visual ESMS", "supercopa"),
        "federacion": ("Copa Federación", "federacion"),
        "regional": ("Copa Regional", "regional"),
    }
    claves_existentes = {
        (int(c.get("temporada", 0)), str(c.get("comp_key", "")).lower(), str(c.get("club_id", "")).lower())
        for c in campeones_historicos
    }

    for item_p in sorted(palmares_hist, key=lambda x: x.get("numero", 0)):
        num_t = int(item_p.get("numero", 0))
        nom_t = item_p.get("nombre", f"Temporada {num_t}")
        camps = item_p.get("campeones", {})
        for comp_k, (comp_label, folder_key) in comp_titulos_map.items():
            cid = camps.get(comp_k)
            if not cid:
                continue
            cid_l = cid.lower().strip()
            if (num_t, comp_k, cid_l) in claves_existentes:
                continue

            info_club = equipos_liga.get(cid_l, {})
            club_nombre = info_club.get("nombre", cid_l.upper())
            st_live = stats_equipo_comp.get((folder_key, cid_l)) if num_t == temporada_actual_num else None

            if st_live and st_live["partidos"] > 0:
                pj = st_live["partidos"]
                vic = st_live["victorias"]
                emp = st_live["empates"]
                der = st_live["derrotas"]
                gf = st_live["goles_favor"]
                gc = st_live["goles_contra"]
                pts = (vic * 3 + emp) if comp_k in ("primera", "segunda") else 0
                efec = round(((vic * 3 + emp) / (pj * 3)) * 100, 1)
                top_gk = max(st_live["porteros"].items(), key=lambda kv: kv[1])[0] if st_live["porteros"] else "Archivo Visual ESMS"
                top_g = max(st_live["goleadores"].items(), key=lambda kv: kv[1])[0] if st_live["goleadores"] else "Archivo Visual ESMS"
                stats_ok = True
                desc = f"Campeón oficial de {comp_label} ({nom_t}) según los registros y actas disputadas en la temporada."
            else:
                pj = vic = emp = der = gf = gc = pts = 0
                efec = 0.0
                top_gk = f"Archivo T{num_t}"
                top_g = f"Archivo T{num_t}"
                stats_ok = False
                desc = f"Campeón oficial de {comp_label} en {nom_t} según el palmarés histórico (edición sin actas individuales archivadas en disco)."

            campeones_historicos.append({
                "id": f"t{num_t}_{cid_l}_{comp_k}",
                "comp_key": comp_k,
                "temporada": num_t,
                "temporada_nombre": nom_t,
                "club_id": cid_l,
                "club_nombre": club_nombre,
                "escudo": _obtener_logo_escudo(cid_l),
                "color": _obtener_color_club(cid_l),
                "titulo": f"Campeón de {comp_label} T{num_t}",
                "puntos": pts,
                "partidos": pj,
                "victorias": vic,
                "empates": emp,
                "derrotas": der,
                "goles_favor": gf,
                "goles_contra": gc,
                "dif_goles": gf - gc,
                "efectividad_pct": efec,
                "portero_titular": top_gk,
                "goleador_estrella": top_g,
                "entrenador": "Mánager Visual ESMS",
                "estadisticas_disponibles": stats_ok,
                "descripcion": desc,
            })
            claves_existentes.add((num_t, comp_k, cid_l))

    # KPIs Generales del Salón de la Fama
    kpis = {
        "total_partidos_oficiales": total_partidos_analizados,
        "total_goles_historicos": total_goles_historia,
        "promedio_goles_partido": round(total_goles_historia / max(1, total_partidos_analizados), 2),
        "total_paradas_historicas": total_paradas_historia,
        "total_titulos_entregados": palmares_resumen.get("total_titulos", 0),
        "total_clubes_con_titulo": len([c for c in clubes_vitrina if c["total_titulos"] > 0]),
        "club_mas_laureado": palmares_resumen.get("lider_medallero_str", "Varios"),
    }

    resultado = {
        "_schema_version": RECORDS_CACHE_SCHEMA_VERSION,
        "kpis": kpis,
        "records_partidos": {
            "goleadas": goleadas_top,
            "partidos_mas_goles": partidos_mas_goles_top,
            "max_paradas": max_paradas_top,
            "max_goles_partido": max_goles_partido_top,
            "max_asist_partido": max_asist_partido_top,
        },
        "rankings_leyendas": {
            "top_goleadores": top_goleadores,
            "top_asistentes": top_asistentes,
            "top_porteros": top_porteros,
            "top_minutos": top_minutos,
            "top_recuperadores": top_recuperadores,
        },
        "clubes_vitrina": clubes_vitrina,
        "palmares_oficial": palmares_resumen,
        "campeones_historicos": campeones_historicos,
    }

    _CACHE_RECORDS = resultado
    _CACHE_TIMESTAMP = ahora

    # Guardar en disco para que futuras cargas sean instantáneas
    try:
        with open(CACHE_FILE_PATH, "w", encoding="utf-8") as f:
            json.dump(resultado, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

    return resultado


def obtener_vitrina_club(club_id: str) -> dict[str, Any] | None:
    """
    Retorna la ficha de vitrina y trofeos de un club específico.
    """
    datos = obtener_datos_records_completos()
    cid = club_id.lower().strip()
    for c in datos["clubes_vitrina"]:
        if c["id"] == cid:
            return c
    return None

"""
=============================================================================
  ESMS 2.0 - SERVICIO DE IMPACTO EN CLASIFICACIÓN & HISTORIAL CARA A CARA (H2H)
  Archivo: core/standings_h2h_service.py
  Propósito: Calcula el impacto del resultado en la tabla de clasificación
             (posiciones previas vs posteriores, deltas de puntos y mini-tabla)
             y extrae el balance histórico de enfrentamientos directos (H2H).
=============================================================================
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from core.season_service import season_path
from core.parser_reporte.parser_reporte import ParserReporte


def obtener_historial_h2h(
    cod_loc: str,
    cod_vis: str,
    nom_loc: str,
    nom_vis: str,
    current_match_file: Optional[Path] = None,
    equipos_liga: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Busca y procesa todos los partidos históricos entre dos clubes en la temporada.
    """
    cod_l = (cod_loc or "").lower().strip()
    cod_v = (cod_vis or "").lower().strip()
    slugs = {f"{cod_l}_{cod_v}.txt", f"{cod_v}_{cod_l}.txt"}

    base = season_path("competiciones")
    parser = ParserReporte(equipos_liga or {})
    partidos_h2h = []

    if base.exists():
        for p in sorted(base.rglob("*.txt")):
            if p.name.lower() in slugs:
                try:
                    rep = parser.parsear(p)
                    c_loc = (rep.cabecera.local.codigo if rep.cabecera and rep.cabecera.local else "").lower()
                    c_vis = (rep.cabecera.visitante.codigo if rep.cabecera and rep.cabecera.visitante else "").lower()
                    n_loc = rep.cabecera.local.nombre if rep.cabecera and rep.cabecera.local else c_loc.upper()
                    n_vis = rep.cabecera.visitante.nombre if rep.cabecera and rep.cabecera.visitante else c_vis.upper()
                    gl = rep.estadisticas.goles_local
                    gv = rep.estadisticas.goles_visitante

                    comp_dir = p.parent.parent.name
                    ronda_dir = p.parent.name
                    comp_title = rep.cabecera.competicion if rep.cabecera and rep.cabecera.competicion else comp_dir

                    es_actual = False
                    if current_match_file and p.resolve() == current_match_file.resolve():
                        es_actual = True

                    partidos_h2h.append({
                        "path": str(p),
                        "archivo": p.name,
                        "competicion": comp_title,
                        "competicion_slug": comp_dir,
                        "ronda": ronda_dir,
                        "local_cod": c_loc,
                        "local_nom": n_loc,
                        "vis_cod": c_vis,
                        "vis_nom": n_vis,
                        "goles_l": gl,
                        "goles_v": gv,
                        "fecha": rep.cabecera.fecha if rep.cabecera else "",
                        "url": f"/reporte/{comp_dir}/{ronda_dir}/{p.name}",
                        "es_este_partido": es_actual,
                    })
                except Exception:
                    pass

    # Balance histórico desde la perspectiva del equipo local del partido actual
    victorias_loc = 0
    empates = 0
    victorias_vis = 0
    goles_a_favor_loc = 0
    goles_a_favor_vis = 0

    for m in partidos_h2h:
        gl = m["goles_l"]
        gv = m["goles_v"]
        if m["local_cod"] == cod_l:
            goles_a_favor_loc += gl
            goles_a_favor_vis += gv
            if gl > gv:
                victorias_loc += 1
            elif gl < gv:
                victorias_vis += 1
            else:
                empates += 1
        else:  # Jugó como visitante
            goles_a_favor_loc += gv
            goles_a_favor_vis += gl
            if gv > gl:
                victorias_loc += 1
            elif gv < gl:
                victorias_vis += 1
            else:
                empates += 1

    total_encuentros = len(partidos_h2h)
    if total_encuentros > 1:
        if victorias_loc > victorias_vis:
            resumen_balance = f"Dominio histórico del {nom_loc}: {victorias_loc} victorias frente a {victorias_vis} del {nom_vis} ({empates} empates)."
        elif victorias_vis > victorias_loc:
            resumen_balance = f"Ventaja histórica para el {nom_vis}: {victorias_vis} triunfos frente a {victorias_loc} del {nom_loc} ({empates} empates)."
        else:
            resumen_balance = f"Máxima paridad histórica: {victorias_loc} victorias para cada bando y {empates} empates en {total_encuentros} duelos directos."
    elif total_encuentros == 1:
        resumen_balance = f"Primer enfrentamiento oficial registrado de la temporada entre {nom_loc} y {nom_vis}."
    else:
        resumen_balance = f"Sin registros previos de enfrentamientos directos entre {nom_loc} y {nom_vis}."

    return {
        "total_partidos": total_encuentros,
        "victorias_local": victorias_loc,
        "empates": empates,
        "victorias_visitante": victorias_vis,
        "goles_favor_local": goles_a_favor_loc,
        "goles_favor_vis": goles_a_favor_vis,
        "partidos": partidos_h2h,
        "resumen_balance": resumen_balance,
    }


def obtener_impacto_clasificacion(
    competicion_slug: str,
    ronda_slug: str,
    cod_loc: str,
    cod_vis: str,
    goles_l: int,
    goles_v: int,
    equipos_liga: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Calcula el impacto en vivo del resultado sobre la tabla de clasificación.
    """
    from core.league_service import calcular_clasificacion_desde_jornadas

    c_slug = (competicion_slug or "primera").strip().lower()
    r_slug = (ronda_slug or "").strip().upper()

    es_jornada_liga = bool(
        c_slug in ("primera", "segunda", "liga") and
        r_slug.startswith("J") and
        r_slug[1:].isdigit()
    )

    nom_loc = equipos_liga.get(cod_loc, {}).get("nombre", cod_loc.upper())
    nom_vis = equipos_liga.get(cod_vis, {}).get("nombre", cod_vis.upper())

    if not es_jornada_liga:
        # Modo Eliminatoria / Copa
        if goles_l > goles_v:
            vencedor_txt = f"¡{nom_loc} se impone en la eliminatoria y avanza de ronda!"
        elif goles_v > goles_l:
            vencedor_txt = f"¡{nom_vis} se impone en la eliminatoria y avanza de ronda!"
        else:
            vencedor_txt = "Eliminatoria igualada: desenlace en prórroga o tanda de penaltis."

        return {
            "es_liga": False,
            "estado_copa_texto": vencedor_txt,
            "mini_tabla": [],
            "puesto_post_local": 0,
            "puesto_post_vis": 0,
            "delta_puestos_local": 0,
            "delta_puestos_vis": 0,
            "pts_post_local": 0,
            "pts_post_vis": 0,
            "impacto_local_texto": vencedor_txt,
            "impacto_vis_texto": "",
        }

    # Modo Liga
    num_jornada = int(r_slug[1:])
    div = equipos_liga.get(cod_loc, {}).get("division", 1)
    base_folder = "competiciones/Primera" if div == 1 else "competiciones/Segunda"

    tabla_post = calcular_clasificacion_desde_jornadas(
        division=div,
        base_dirs=[base_folder],
        max_jornada=num_jornada
    )

    tabla_prev = None
    if num_jornada > 1:
        tabla_prev = calcular_clasificacion_desde_jornadas(
            division=div,
            base_dirs=[base_folder],
            max_jornada=num_jornada - 1
        )

    # Ubicar puestos y puntos de ambos equipos
    puesto_post_l = 0
    puesto_post_v = 0
    pts_post_l = 0
    pts_post_v = 0
    dif_post_l = 0
    dif_post_v = 0

    for idx, r in enumerate(tabla_post, 1):
        if r["id"] == cod_loc:
            puesto_post_l = idx
            pts_post_l = r["pts"]
            dif_post_l = r["dif"]
        elif r["id"] == cod_vis:
            puesto_post_v = idx
            pts_post_v = r["pts"]
            dif_post_v = r["dif"]

    puesto_prev_l = puesto_post_l
    puesto_prev_v = puesto_post_v
    pts_prev_l = 0
    pts_prev_v = 0

    if tabla_prev:
        for idx, r in enumerate(tabla_prev, 1):
            if r["id"] == cod_loc:
                puesto_prev_l = idx
                pts_prev_l = r["pts"]
            elif r["id"] == cod_vis:
                puesto_prev_v = idx
                pts_prev_v = r["pts"]

    delta_pos_l = puesto_prev_l - puesto_post_l  # Positivo = escaló puestos
    delta_pos_v = puesto_prev_v - puesto_post_v

    delta_pts_l = 3 if goles_l > goles_v else (1 if goles_l == goles_v else 0)
    delta_pts_v = 3 if goles_v > goles_l else (1 if goles_l == goles_v else 0)

    # Texto de impacto
    if delta_pos_l > 0:
        txt_l = f"Suma {delta_pts_l} pts y escala {delta_pos_l} puestos ({puesto_prev_l}º -> {puesto_post_l}º)"
    elif delta_pos_l < 0:
        txt_l = f"Suma {delta_pts_l} pts y cede {abs(delta_pos_l)} puestos ({puesto_prev_l}º -> {puesto_post_l}º)"
    else:
        txt_l = f"Suma {delta_pts_l} pts y mantiene la {puesto_post_l}ª posición"

    if delta_pos_v > 0:
        txt_v = f"Suma {delta_pts_v} pts y escala {delta_pos_v} puestos ({puesto_prev_v}º -> {puesto_post_v}º)"
    elif delta_pos_v < 0:
        txt_v = f"Suma {delta_pts_v} pts y cede {abs(delta_pos_v)} puestos ({puesto_prev_v}º -> {puesto_post_v}º)"
    else:
        txt_v = f"Suma {delta_pts_v} pts y mantiene la {puesto_post_v}ª posición"

    # Seleccionar mini-tabla representativa (en ligas de 16-20 equipos incluimos toda la tabla para visión completa)
    total_equipos = len(tabla_post)
    if total_equipos <= 20:
        start_idx = 0
        end_idx = total_equipos
    else:
        min_p = min(puesto_post_l, puesto_post_v) if puesto_post_l and puesto_post_v else 1
        max_p = max(puesto_post_l, puesto_post_v) if puesto_post_l and puesto_post_v else min_p
        if max_p - min_p <= 6:
            start_idx = max(0, min_p - 3)
            end_idx = min(total_equipos, max_p + 3)
        else:
            start_idx = 0
            end_idx = min(total_equipos, 10)

    mini_tabla = []
    for idx, r in enumerate(tabla_post[start_idx:end_idx], start_idx + 1):
        # Determinar zona deportiva
        if idx <= 4:
            zona = "zona-ucl"
            zona_title = "Puestos de Champions League"
        elif idx in (5, 6):
            zona = "zona-uel"
            zona_title = "Puestos de Europa League"
        elif idx == 7:
            zona = "zona-uecl"
            zona_title = "Puesto de Conference League"
        elif idx > (total_equipos - 3):
            zona = "zona-descenso"
            zona_title = "Puestos de Descenso Directo"
        else:
            zona = "zona-normal"
            zona_title = "Zona Media"

        mini_tabla.append({
            "puesto": idx,
            "id": r["id"],
            "nombre": r["nombre"],
            "escudo": r.get("escudo", f"/static/escudos/{r['id']}.png"),
            "pj": r["pj"],
            "pg": r["pg"],
            "pe": r["pe"],
            "pp": r["pp"],
            "gf": r["gf"],
            "gc": r["gc"],
            "dif": r["dif"],
            "pts": r["pts"],
            "zona_clase": zona,
            "zona_title": zona_title,
            "es_local": r["id"] == cod_loc,
            "es_visitante": r["id"] == cod_vis,
        })

    return {
        "es_liga": True,
        "puesto_prev_local": puesto_prev_l,
        "puesto_post_local": puesto_post_l,
        "delta_puestos_local": delta_pos_l,
        "pts_post_local": pts_post_l,
        "delta_pts_local": delta_pts_l,
        "dif_post_local": dif_post_l,
        "impacto_local_texto": txt_l,
        "puesto_prev_vis": puesto_prev_v,
        "puesto_post_vis": puesto_post_v,
        "delta_puestos_vis": delta_pos_v,
        "pts_post_vis": pts_post_v,
        "delta_pts_vis": delta_pts_v,
        "dif_post_vis": dif_post_v,
        "impacto_vis_texto": txt_v,
        "mini_tabla": mini_tabla,
        "total_equipos": total_equipos,
    }

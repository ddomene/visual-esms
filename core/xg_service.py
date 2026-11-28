"""
=============================================================================
  ESMS 2.0 - MODELO DE GOLES ESPERADOS (xG) & MAPA DE TIROS
  Archivo: core/xg_service.py
  Propósito: Cuantifica la probabilidad matemática de gol de cada ocasión de
             partido (Expected Goals) mediante análisis semántico del relato
             y proyecta los remates en una media cancha visual interactiva.
=============================================================================
"""

import re
import unicodedata
from typing import Any, Dict, List, Tuple


def _norm_txt(s: str) -> str:
    """Normaliza texto eliminando tildes y diacríticos."""
    if not s:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower())
        if unicodedata.category(c) != "Mn"
    )


def _extraer_goleadores_acta(lista_str: List[str]) -> List[Tuple[int, str, bool]]:
    """
    Extrae goleadores, minuto y flag de penalti del acta oficial.
    Ej: 'L_Yamal (58 pen)' -> (58, 'L Yamal', True)
    """
    res = []
    for s in lista_str or []:
        m_j = re.search(r"([A-Za-z0-9_]+)\s*\(([\d\s,penag]+)\)", s)
        if m_j:
            nom = m_j.group(1).replace("_", " ").strip()
            detalle = m_j.group(2)
            es_penalti = "pen" in detalle.lower()
            min_strs = re.findall(r"\d+", detalle)
            for ms in min_strs:
                res.append((int(ms), nom, es_penalti))
    return res


def _calcular_coord_espacial(tipo_accion: str, idx_seed: int) -> Tuple[float, float]:
    """
    Calcula coordenadas espaciales continuas (pos_x, pos_y en %) sobre la media cancha
    de ataque orientada hacia la portería superior (pos_y: 6% = línea de gol).
    """
    seed_x = ((idx_seed * 43 + 17) % 100) / 100.0
    seed_y = ((idx_seed * 61 + 29) % 100) / 100.0

    if tipo_accion == "Penalti":
        return 50.0, 28.0
    elif tipo_accion == "Remate a bocajarro":
        return round(44.0 + seed_x * 12.0, 1), round(8.0 + seed_y * 8.0, 1)
    elif tipo_accion == "Mano a mano":
        return round(40.0 + seed_x * 20.0, 1), round(14.0 + seed_y * 12.0, 1)
    elif tipo_accion == "Remate de cabeza":
        return round(36.0 + seed_x * 28.0, 1), round(18.0 + seed_y * 16.0, 1)
    elif tipo_accion == "Falta directa":
        return round(32.0 + seed_x * 36.0, 1), round(52.0 + seed_y * 14.0, 1)
    elif tipo_accion == "Chut lejano":
        return round(26.0 + seed_x * 48.0, 1), round(56.0 + seed_y * 22.0, 1)
    elif tipo_accion == "Disparo escorado":
        side_x = 22.0 + seed_x * 10.0 if seed_x < 0.5 else 68.0 + seed_x * 10.0
        return round(side_x, 1), round(18.0 + seed_y * 26.0, 1)
    else:  # Disparo en el área
        return round(32.0 + seed_x * 36.0, 1), round(24.0 + seed_y * 20.0, 1)


def generar_datos_xg_partido(reporte: Any, equipos_liga: Dict[str, Any], cronica_data: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    Genera el modelo analítico completo de Expected Goals (xG) y mapa de tiros
    a partir del reporte parsed de ESMS.
    """
    cod_loc = (reporte.cabecera.local.codigo if reporte.cabecera.local else "").lower()
    cod_vis = (reporte.cabecera.visitante.codigo if reporte.cabecera.visitante else "").lower()
    nom_loc = equipos_liga.get(cod_loc, {}).get("nombre", reporte.cabecera.local.nombre if reporte.cabecera.local else "Local")
    nom_vis = equipos_liga.get(cod_vis, {}).get("nombre", reporte.cabecera.visitante.nombre if reporte.cabecera.visitante else "Visitante")

    goles_real_l = reporte.estadisticas.goles_local
    goles_real_v = reporte.estadisticas.goles_visitante

    nom_loc_norm = _norm_txt(nom_loc)
    nom_vis_norm = _norm_txt(nom_vis)

    tokens_loc = set([cod_loc, nom_loc_norm] + [w for w in nom_loc_norm.split() if len(w) > 3])
    tokens_vis = set([cod_vis, nom_vis_norm] + [w for w in nom_vis_norm.split() if len(w) > 3])

    # Mapeo de jugadores conocidos por bando
    jugs_loc = {}
    jugs_vis = {}
    if hasattr(reporte, "jugadores"):
        for j in getattr(reporte.jugadores, "local", []):
            if hasattr(j, "nombre") and j.nombre:
                clean_name = j.nombre.replace("_", " ").strip()
                jugs_loc[_norm_txt(clean_name)] = clean_name
        for j in getattr(reporte.jugadores, "visitante", []):
            if hasattr(j, "nombre") and j.nombre:
                clean_name = j.nombre.replace("_", " ").strip()
                jugs_vis[_norm_txt(clean_name)] = clean_name

    acta_goles_loc = _extraer_goleadores_acta(getattr(reporte.detalles_local, "goleadores", []))
    acta_goles_vis = _extraer_goleadores_acta(getattr(reporte.detalles_visitante, "goleadores", []))

    tiros = []
    stopwords = set([
        "pero", "con", "el", "la", "los", "las", "un", "una", "oh", "gol", "sale", "entra",
        "jornada", "dispara", "chuta", "remata", "busca", "este", "ese", "que", "se", "le",
        "tras", "ante", "del", "al", "hace", "muy", "tan", "sin", "su", "sus"
    ])

    for idx, ev in enumerate(reporte.eventos):
        m = ev.minuto or 1
        lineas_raw = [ev.descripcion] + (ev.lineas or [])
        lineas_str = " ".join(lineas_raw)
        lineas_norm = _norm_txt(lineas_str)

        es_tiro = False
        if ev.tipo in ("gol", "parada"):
            es_tiro = True
        elif any(k in lineas_norm for k in ["chut", "dispar", "remat", "larguero", "palo", "roza el poste", "mano a mano", "penalti", "a bocajarro"]):
            es_tiro = True

        if not es_tiro:
            continue

        # Determinación del equipo ejecutor
        desc_norm = _norm_txt(ev.descripcion)
        first_token = desc_norm.split()[0] if desc_norm.split() else ""
        lado = "local"
        if any(t in first_token for t in tokens_vis) or any(t in desc_norm[:28] for t in tokens_vis):
            lado = "visitante"
        elif any(t in first_token for t in tokens_loc) or any(t in desc_norm[:28] for t in tokens_loc):
            lado = "local"
        else:
            c_loc = sum(1 for t in tokens_loc if t in lineas_norm)
            c_vis = sum(1 for t in tokens_vis if t in lineas_norm)
            if c_vis > c_loc:
                lado = "visitante"

        # Identificación del tirador
        tirador = None
        m_jug = re.search(r"([A-Za-z0-9_]+)\s*(?:chuta|dispara|remata|busca|trata|encara|suelta|fusila|conecta|le pega|marca|hace el gol|se abre un hueco)", lineas_str, re.IGNORECASE)
        if m_jug:
            cand = m_jug.group(1).replace("_", " ").strip()
            if len(cand) > 2 and cand.lower() not in stopwords:
                tirador = cand

        target_map = jugs_loc if lado == "local" else jugs_vis
        if not tirador or tirador.lower() in stopwords:
            for j_norm, j_clean in target_map.items():
                if j_norm in lineas_norm and len(j_norm) > 3:
                    tirador = j_clean
                    break

        # Rechequeo cruzado si el tirador pertenece al rival
        if not tirador:
            other_map = jugs_vis if lado == "local" else jugs_loc
            for j_norm, j_clean in other_map.items():
                if j_norm in lineas_norm and len(j_norm) > 3:
                    tirador = j_clean
                    lado = "visitante" if lado == "local" else "local"
                    break

        if not tirador:
            tirador = "Atacante " + (nom_loc if lado == "local" else nom_vis)

        # Resultado del tiro
        resultado = "bloqueado"
        if ev.tipo == "gol" or any(k in lineas_norm for k in ["gol1 !!", "¡gol!", "golazo", "marca el", "empata el", "manda en el marcador"]):
            resultado = "gol"
        elif ev.tipo == "parada" or any(k in lineas_norm for k in ["parada", "desvia", "atrapa", "repele", "vuela", "salva", "gran intervencion"]):
            resultado = "parada"
        elif any(k in lineas_norm for k in ["larguero", "palo", "poste", "madera"]):
            resultado = "madera"
        elif any(k in lineas_norm for k in ["fuera", "alto", "desviado", "abierto", "roza"]):
            resultado = "desviado"

        # Tipo de acción táctica y asignación de probabilidad base xG
        tipo_accion = "Disparo en el área"
        xg = 0.16

        if "penalti" in lineas_norm or "pena maxima" in lineas_norm:
            tipo_accion = "Penalti"
            xg = 0.76
        elif any(k in lineas_norm for k in ["bocajarro", "area pequena", "linea de gol", "a placer"]):
            tipo_accion = "Remate a bocajarro"
            xg = 0.46
        elif any(k in lineas_norm for k in ["mano a mano", "cara a cara", "solo ante", "encara al portero", "fusila"]):
            tipo_accion = "Mano a mano"
            xg = 0.38
        elif any(k in lineas_norm for k in ["cabeza", "cabezazo", "corner", "centro al area"]):
            tipo_accion = "Remate de cabeza"
            xg = 0.12
        elif any(k in lineas_norm for k in ["falta", "lanzamiento de la falta", "tiro libre"]):
            tipo_accion = "Falta directa"
            xg = 0.08
        elif any(k in lineas_norm for k in ["lejano", "distancia", "fuera del area", "desde lejos", "chut lejano"]):
            tipo_accion = "Chut lejano"
            xg = 0.04
        elif any(k in lineas_norm for k in ["escorado", "carrera", "banda", "sin angulo", "muy abierto"]):
            tipo_accion = "Disparo escorado"
            xg = 0.06

        if resultado == "gol" and xg < 0.15 and tipo_accion != "Chut lejano":
            xg = 0.22

        pos_x, pos_y = _calcular_coord_espacial(tipo_accion, idx)

        # Frase destacada del remate
        frase = ""
        for l in ev.lineas or []:
            if any(k in _norm_txt(l) for k in ["chut", "dispar", "gol", "parada", "larguero", "vuela"]):
                frase = l.replace("_", " ").strip()
                break
        if not frase:
            frase = ev.descripcion.replace("_", " ").strip()

        tiros.append({
            "id": f"shot_{idx}_{m}",
            "minuto": m,
            "lado": lado,
            "equipo_nombre": nom_loc if lado == "local" else nom_vis,
            "equipo_codigo": cod_loc if lado == "local" else cod_vis,
            "tirador": tirador,
            "tipo_accion": tipo_accion,
            "resultado": resultado,
            "xg": round(xg, 2),
            "pos_x": pos_x,
            "pos_y": pos_y,
            "frase": frase,
        })

    # Vincular y asegurar goleadores oficiales con sus nombres certificados
    for m_gol, nom_goleador, es_pen in acta_goles_loc:
        coincidente = next((t for t in tiros if t["lado"] == "local" and t["resultado"] == "gol" and abs(t["minuto"] - m_gol) <= 2), None)
        if coincidente:
            coincidente["tirador"] = nom_goleador
            if es_pen:
                coincidente["tipo_accion"] = "Penalti"
                coincidente["xg"] = 0.76
                coincidente["pos_x"], coincidente["pos_y"] = 50.0, 28.0
        else:
            px, py = (50.0, 28.0) if es_pen else _calcular_coord_espacial("Disparo en el área", m_gol + 7)
            tiros.append({
                "id": f"shot_recon_loc_{m_gol}",
                "minuto": m_gol,
                "lado": "local",
                "equipo_nombre": nom_loc,
                "equipo_codigo": cod_loc,
                "tirador": nom_goleador,
                "tipo_accion": "Penalti" if es_pen else "Disparo en el área",
                "resultado": "gol",
                "xg": 0.76 if es_pen else 0.32,
                "pos_x": px,
                "pos_y": py,
                "frase": f"¡Gol de {nom_goleador}!",
            })

    for m_gol, nom_goleador, es_pen in acta_goles_vis:
        coincidente = next((t for t in tiros if t["lado"] == "visitante" and t["resultado"] == "gol" and abs(t["minuto"] - m_gol) <= 2), None)
        if coincidente:
            coincidente["tirador"] = nom_goleador
            if es_pen:
                coincidente["tipo_accion"] = "Penalti"
                coincidente["xg"] = 0.76
                coincidente["pos_x"], coincidente["pos_y"] = 50.0, 28.0
        else:
            px, py = (50.0, 28.0) if es_pen else _calcular_coord_espacial("Disparo en el área", m_gol + 11)
            tiros.append({
                "id": f"shot_recon_vis_{m_gol}",
                "minuto": m_gol,
                "lado": "visitante",
                "equipo_nombre": nom_vis,
                "equipo_codigo": cod_vis,
                "tirador": nom_goleador,
                "tipo_accion": "Penalti" if es_pen else "Disparo en el área",
                "resultado": "gol",
                "xg": 0.76 if es_pen else 0.32,
                "pos_x": px,
                "pos_y": py,
                "frase": f"¡Gol de {nom_goleador}!",
            })

    tiros.sort(key=lambda t: t["minuto"])

    # Cálculos analíticos globales
    tiros_loc = [t for t in tiros if t["lado"] == "local"]
    tiros_vis = [t for t in tiros if t["lado"] == "visitante"]

    xg_total_l = round(sum(t["xg"] for t in tiros_loc), 2)
    xg_total_v = round(sum(t["xg"] for t in tiros_vis), 2)

    diff_l = round(goles_real_l - xg_total_l, 2)
    diff_v = round(goles_real_v - xg_total_v, 2)

    xg_per_shot_l = round(xg_total_l / len(tiros_loc), 2) if tiros_loc else 0.0
    xg_per_shot_v = round(xg_total_v / len(tiros_vis), 2) if tiros_vis else 0.0

    grandes_ocas_l = sum(1 for t in tiros_loc if t["xg"] >= 0.25)
    grandes_ocas_v = sum(1 for t in tiros_vis if t["xg"] >= 0.25)
    falladas_l = sum(1 for t in tiros_loc if t["xg"] >= 0.25 and t["resultado"] != "gol")
    falladas_v = sum(1 for t in tiros_vis if t["xg"] >= 0.25 and t["resultado"] != "gol")

    # Step Chart evolutivo minuto a minuto
    step_chart = [{"minuto": 0, "cum_l": 0.0, "cum_v": 0.0}]
    cum_l = 0.0
    cum_v = 0.0
    for t in tiros:
        if t["lado"] == "local":
            cum_l = round(cum_l + t["xg"], 2)
        else:
            cum_v = round(cum_v + t["xg"], 2)
        step_chart.append({"minuto": t["minuto"], "cum_l": cum_l, "cum_v": cum_v})

    if step_chart[-1]["minuto"] < 90:
        step_chart.append({"minuto": 90, "cum_l": cum_l, "cum_v": cum_v})

    # Veredicto periodístico de justicia xG
    if abs(xg_total_l - xg_total_v) < 0.35 and goles_real_l == goles_real_v:
        veredicto = f"Empate equitativo: Las fuerzas estuvieron parejas tanto en el marcador ({goles_real_l}-{goles_real_v}) como en la producción ofensiva esperada ({xg_total_l} vs {xg_total_v} xG)."
    elif goles_real_l > goles_real_v and xg_total_l > xg_total_v:
        veredicto = f"Triunfo merecido del {nom_loc}: Justificó su victoria con un mayor caudal de peligro ({xg_total_l} xG frente a {xg_total_v} xG) y dominio en las áreas."
    elif goles_real_v > goles_real_l and xg_total_v > xg_total_l:
        veredicto = f"Triunfo inapelable del {nom_vis}: Superó a su rival en ocasiones ({xg_total_v} xG vs {xg_total_l} xG) traduciendo su dominio en el electrónico."
    elif goles_real_l > goles_real_v and xg_total_l <= xg_total_v:
        veredicto = f"Pegada y efectividad letal del {nom_loc}: Se llevó el triunfo con menor volumen esperado ({xg_total_l} xG frente a {xg_total_v} xG), castigando la falta de puntería rival."
    elif goles_real_v > goles_real_l and xg_total_v <= xg_total_l:
        veredicto = f"Máxima rentabilidad del {nom_vis}: Rentabilizó al extremo sus llegadas ({xg_total_v} xG) ante un {nom_loc} que perdonó claras opciones ({xg_total_l} xG)."
    elif goles_real_l == goles_real_v and xg_total_l > xg_total_v + 0.5:
        veredicto = f"Empate con sabor agridulce para el {nom_loc}: Generó méritos para ganar ({xg_total_l} xG vs {xg_total_v} xG) pero se topó con el desacierto o la muralla rival."
    elif goles_real_l == goles_real_v and xg_total_v > xg_total_l + 0.5:
        veredicto = f"El {nom_vis} mereció mayor premio: Acumuló mayor calidad de tiro ({xg_total_v} xG frente a {xg_total_l} xG), pero tuvo que conformarse con la igualada."
    else:
        veredicto = f"Partido disputado con alternativas: {nom_loc} acumuló {xg_total_l} xG y {nom_vis} firmó {xg_total_v} xG en un choque de alto ritmo táctico."

    shot_filter_counts = {
        "todos": len(tiros),
        "local": len(tiros_loc),
        "visitante": len(tiros_vis),
        "goles": sum(1 for t in tiros if t["resultado"] == "gol"),
        "paradas": sum(1 for t in tiros if t["resultado"] == "parada"),
        "grandes": sum(1 for t in tiros if t["xg"] >= 0.25),
    }

    return {
        "tiros": tiros,
        "xg_total_local": xg_total_l,
        "xg_total_visitante": xg_total_v,
        "diff_local": diff_l,
        "diff_visitante": diff_v,
        "xg_per_shot_local": xg_per_shot_l,
        "xg_per_shot_visitante": xg_per_shot_v,
        "grandes_ocasiones_local": grandes_ocas_l,
        "grandes_ocasiones_visitante": grandes_ocas_v,
        "falladas_local": falladas_l,
        "falladas_visitante": falladas_v,
        "total_tiros_local": len(tiros_loc),
        "total_tiros_visitante": len(tiros_vis),
        "step_chart": step_chart,
        "veredicto": veredicto,
        "shot_filter_counts": shot_filter_counts,
    }


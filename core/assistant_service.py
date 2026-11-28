from collections import Counter
from pathlib import Path
from core.season_service import season_path
from core.constants import equipos_liga, traducir_equipos
from core.player_service import (
    cargar_jugadores,
    detectar_posicion_por_stats,
    detectar_posicion_larga_por_stats,
    foto_jugador
)
from core.performance_service import construir_rendimiento_equipo
from core.league_service import potencial_jugador


def _obtener_ruta_equipo_mas_reciente(equipo_id: str) -> Path | None:
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return archivos[0]


def sugerir_alineacion_inteligente(
    jugadores: list[dict],
    formacion: str = "4-4-2",
    criterio: str = "potencial"
) -> dict:
    """
    Rellena automáticamente el Once Inicial y el Banquillo óptimos
    según la formación y el criterio elegido, descartando solos a lesionados y sancionados.
    
    Criterios disponibles:
    - 'potencial': Máxima calidad / Once de Gala (orden por potencial y media principal).
    - 'fitness': Rotación por frescura física (prioriza jugadores con Fit >= 95).
    - 'progresion': Minutos a jugadores cercanos a subir de nivel (KAb, TAb, PAb, SAb >= 750).
    """
    # Filtrar solo disponibles (sin lesión ni sanción)
    disponibles = [
        j for j in jugadores
        if (j.get("inj", 0) == 0 and j.get("sus", 0) == 0 and j.get("disponible", True))
    ]

    if not disponibles:
        disponibles = list(jugadores)

    def _score_jugador(j: dict, target_pos: str) -> float:
        st = int(j.get("st", 1))
        tk = int(j.get("tk", 1))
        ps = int(j.get("ps", 1))
        sh = int(j.get("sh", 1))
        pot = float(j.get("pot", 0.0) or potencial_jugador(st, tk, ps, sh))
        fit = int(j.get("fit", 100))
        pos_natural = (j.get("pos") or detectar_posicion_por_stats(st, tk, ps, sh)).upper()

        score = pot

        # Bonificación por ajuste a la posición requerida
        if target_pos == "GK":
            score = (st * 15.0) + pot
            if pos_natural != "GK":
                score -= 500.0  # Penalizar fuertemente poner jugadores de campo en portería
        elif target_pos in ("DF", "DM"):
            if pos_natural in ("DF", "DM"):
                score += 15.0
            elif pos_natural == "GK":
                score -= 500.0
        elif target_pos in ("MF", "AM"):
            if pos_natural in ("MF", "AM", "DM"):
                score += 15.0
            elif pos_natural == "GK":
                score -= 500.0
        elif target_pos == "FW":
            if pos_natural in ("FW", "AM"):
                score += 15.0
            elif pos_natural == "GK":
                score -= 500.0

        # Modificadores según el criterio de selección
        if criterio == "fitness":
            score += (fit * 0.35)
            if fit < 85:
                score -= 30.0
        elif criterio == "progresion":
            # Detectar si está cerca de 1000 puntos
            kab = int(j.get("kab", 0))
            tab = int(j.get("tab", 0))
            pab = int(j.get("pab", 0))
            sab = int(j.get("sab", 0))
            max_ab = max(kab, tab, pab, sab)
            if 750 <= max_ab < 1000:
                score += 45.0 + (max_ab * 0.05)

        return score

    # Parsear formación (ej: 4-4-2 -> num_df=4, num_mf=4, num_fw=2)
    partes = formacion.split("-")
    num_df = 4
    num_mf = 4
    num_fw = 2
    try:
        if len(partes) == 3:
            num_df = int(partes[0])
            num_mf = int(partes[1])
            num_fw = int(partes[2])
        elif len(partes) == 4:
            # ej 4-2-3-1 -> 4 DF, 5 MF, 1 FW
            num_df = int(partes[0])
            num_mf = int(partes[1]) + int(partes[2])
            num_fw = int(partes[3])
    except Exception:
        num_df, num_mf, num_fw = 4, 4, 2

    elegidos = set()
    once_titular = []

    # 1. Elegir Portero Titular
    porteros_disp = [j for j in disponibles if j.get("name") not in elegidos]
    porteros_disp.sort(key=lambda j: -_score_jugador(j, "GK"))
    if porteros_disp:
        mejor_gk = porteros_disp[0]
        elegidos.add(mejor_gk["name"])
        once_titular.append({"slot": 1, "pos": "GK", "name": mejor_gk["name"]})

    # 2. Elegir Defensas Titulares
    defensas_disp = [j for j in disponibles if j.get("name") not in elegidos]
    defensas_disp.sort(key=lambda j: -_score_jugador(j, "DF"))
    elegidos_df = defensas_disp[:num_df]
    for idx, d in enumerate(elegidos_df):
        elegidos.add(d["name"])
        once_titular.append({"slot": len(once_titular) + 1, "pos": "DF", "name": d["name"]})

    # 3. Elegir Mediocampistas Titulares
    medios_disp = [j for j in disponibles if j.get("name") not in elegidos]
    medios_disp.sort(key=lambda j: -_score_jugador(j, "MF"))
    elegidos_mf = medios_disp[:num_mf]
    for idx, m in enumerate(elegidos_mf):
        elegidos.add(m["name"])
        # Asignar DM o AM según formación si aplica
        pos_linea = "MF"
        if len(partes) == 4 and idx < int(partes[1]):
            pos_linea = "DM"
        elif len(partes) == 4 and idx >= int(partes[1]):
            pos_linea = "AM"
        once_titular.append({"slot": len(once_titular) + 1, "pos": pos_linea, "name": m["name"]})

    # 4. Elegir Delanteros Titulares
    delanteros_disp = [j for j in disponibles if j.get("name") not in elegidos]
    delanteros_disp.sort(key=lambda j: -_score_jugador(j, "FW"))
    elegidos_fw = delanteros_disp[:num_fw]
    for idx, f in enumerate(elegidos_fw):
        elegidos.add(f["name"])
        once_titular.append({"slot": len(once_titular) + 1, "pos": "FW", "name": f["name"]})

    # Si faltan jugadores para completar 11 titulares
    while len(once_titular) < 11:
        restantes = [j for j in disponibles if j.get("name") not in elegidos]
        if not restantes:
            break
        restantes.sort(key=lambda j: -_score_jugador(j, "MF"))
        pick = restantes[0]
        elegidos.add(pick["name"])
        pos_pick = pick.get("pos", "MF")
        once_titular.append({"slot": len(once_titular) + 1, "pos": pos_pick, "name": pick["name"]})

    # 5. Elegir los 5 Substitutos (12 a 16)
    substitutos = []
    # 1 GK suplente
    gk_sub = [j for j in disponibles if j.get("name") not in elegidos and j.get("pos") == "GK"]
    if gk_sub:
        gk_sub.sort(key=lambda j: -_score_jugador(j, "GK"))
        pick_gk = gk_sub[0]
        elegidos.add(pick_gk["name"])
        substitutos.append({"slot": 12, "pos": "GK", "name": pick_gk["name"]})

    # 1 DF suplente
    df_sub = [j for j in disponibles if j.get("name") not in elegidos and j.get("pos") in ("DF", "DM")]
    if df_sub:
        df_sub.sort(key=lambda j: -_score_jugador(j, "DF"))
        pick_df = df_sub[0]
        elegidos.add(pick_df["name"])
        substitutos.append({"slot": 12 + len(substitutos), "pos": "DF", "name": pick_df["name"]})

    # 1 MF suplente
    mf_sub = [j for j in disponibles if j.get("name") not in elegidos and j.get("pos") in ("MF", "AM", "DM")]
    if mf_sub:
        mf_sub.sort(key=lambda j: -_score_jugador(j, "MF"))
        pick_mf = mf_sub[0]
        elegidos.add(pick_mf["name"])
        substitutos.append({"slot": 12 + len(substitutos), "pos": "MF", "name": pick_mf["name"]})

    # 1 FW suplente
    fw_sub = [j for j in disponibles if j.get("name") not in elegidos and j.get("pos") in ("FW", "AM")]
    if fw_sub:
        fw_sub.sort(key=lambda j: -_score_jugador(j, "FW"))
        pick_fw = fw_sub[0]
        elegidos.add(pick_fw["name"])
        substitutos.append({"slot": 12 + len(substitutos), "pos": "FW", "name": pick_fw["name"]})

    # Completar los que falten hasta 5 suplentes
    while len(substitutos) < 5:
        restantes_sub = [j for j in disponibles if j.get("name") not in elegidos]
        if not restantes_sub:
            break
        restantes_sub.sort(key=lambda j: -_score_jugador(j, "MF"))
        pick_ext = restantes_sub[0]
        elegidos.add(pick_ext["name"])
        substitutos.append({"slot": 12 + len(substitutos), "pos": pick_ext.get("pos", "MF"), "name": pick_ext["name"]})

    # 6. Lanzador de Penaltis Óptimo (Outfield con mayor SH)
    mapa_jugs = {j["name"]: j for j in jugadores}
    candidatos_pk = [
        mapa_jugs[s["name"]] for s in once_titular
        if s["pos"] != "GK" and s["name"] in mapa_jugs
    ]
    if candidatos_pk:
        candidatos_pk.sort(key=lambda j: (-int(j.get("sh", 1)), -float(j.get("pot", 0.0))))
        lanzador_pk = candidatos_pk[0]["name"]
    else:
        lanzador_pk = once_titular[1]["name"] if len(once_titular) > 1 else ""

    # Táctica y agresividad sugeridas según criterio
    tactica_sugerida = "N"
    agresividad_sugerida = "N"
    if criterio == "fitness":
        tactica_sugerida = "D"  # Más conservador para cuidar el físico
        agresividad_sugerida = "L"
    elif criterio == "potencial":
        tactica_sugerida = "A" if num_fw >= 3 else "N"
        agresividad_sugerida = "N"

    return {
        "status": "ok",
        "formacion": formacion,
        "criterio": criterio,
        "once_titular": once_titular,
        "substitutos": substitutos,
        "lanzador_penaltis": lanzador_pk,
        "tactica_sugerida": tactica_sugerida,
        "agresividad_sugerida": agresividad_sugerida,
        "jugadores_descartados_bajas": [
            {"name": j["name"], "name_clean": j.get("name_clean", j["name"]), "motivo": "Lesionado" if j.get("inj", 0) > 0 else "Sancionado"}
            for j in jugadores if j.get("inj", 0) > 0 or j.get("sus", 0) > 0
        ],
    }


def obtener_informe_rival(rival_id: str) -> dict:
    """
    Escanea al próximo rival: analiza sus últimos partidos, tácticas empleadas,
    bajas confirmadas por lesión o sanción, y genera una recomendación táctica.
    """
    rival_id = (rival_id or "").strip().lower()
    info = equipos_liga.get(rival_id, {})
    nombre_club = info.get("nombre") or traducir_equipos(rival_id)
    escudo = f"/static/escudos/{rival_id}.png"
    color = info.get("color", "#0f172a")
    division = info.get("division", 1)

    ruta = _obtener_ruta_equipo_mas_reciente(rival_id)
    bajas = []
    amenazas = []
    if ruta and ruta.exists():
        filas = cargar_jugadores(ruta)
        jugs_enriq = []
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
            pot = round(potencial_jugador(st, tk, ps, sh), 2)
            pos = detectar_posicion_por_stats(st, tk, ps, sh)

            if inj > 0 or sus > 0:
                bajas.append({
                    "nombre": nom,
                    "nombre_clean": nom.replace("_", " "),
                    "foto": foto_jugador(nom),
                    "pos": pos,
                    "tipo": "Lesión" if inj > 0 else "Sanción",
                    "partidos_restantes": inj if inj > 0 else sus,
                })
            else:
                jugs_enriq.append({
                    "nombre": nom,
                    "nombre_clean": nom.replace("_", " "),
                    "foto": foto_jugador(nom),
                    "pos": pos,
                    "media_ppal": max(st, tk, ps, sh),
                    "pot": pot,
                })

        jugs_enriq.sort(key=lambda x: -x["pot"])
        amenazas = jugs_enriq[:4]

    # Analizar últimos 5 partidos jugados por el rival
    rend = construir_rendimiento_equipo(rival_id, ruta) if ruta else {}
    partidos_club = rend.get("todos_los_partidos_club", [])
    ultimos_5 = partidos_club[-5:] if len(partidos_club) >= 5 else partidos_club

    ultimos_resumen = []
    conteo_tacticas = Counter()
    for m in ultimos_5:
        tac = (m.get("tactica") or "N").strip().upper()
        if tac:
            conteo_tacticas[tac] += 1
        ultimos_resumen.append({
            "comp": m.get("comp_nombre", "Liga"),
            "ronda": m.get("etiqueta_ronda", ""),
            "rival": m.get("rival_nombre", ""),
            "marcador": m.get("marcador", ""),
            "resultado": m.get("resultado", "E"),
            "tactica": tac,
        })

    tactica_predominante = conteo_tacticas.most_common(1)[0][0] if conteo_tacticas else "N"

    # Generar recomendación táctica frente a este rival
    consejos = {
        "A": "El rival suele jugar al Ataque (A). Se recomienda formar con bloque sólido (4-2-3-1 o 4-4-2) y plantear Táctica de Contraataque (C) o Normal (N) con agresividad media.",
        "D": "El rival suele encerrarse en Defensa (D). Conviene abrir el campo con extremos (4-3-3 o 3-4-3), apostar por Táctica Ofensiva (A) y disparos lejanos.",
        "C": "El rival busca el Contraataque (C). Evita subir en exceso a los laterales y utiliza marcaje estrecho para evitar transiciones rápidas.",
        "L": "El rival utiliza Balón Largo (L). Refuerza la línea defensiva con centrales de gran físico y entradas (DF/DM con alto Tk).",
        "P": "El rival practica Pase Corto / Posesión (P). Presión alta en el mediocampo con agresividad Normal o Alta para forzar pérdidas en salida de balón.",
        "N": "El rival utiliza Táctica Normal (N) equilibrada. Plantea tu Once de Gala habitual buscando superioridad numérica en la medular.",
    }
    consejo = consejos.get(tactica_predominante[:1], consejos["N"])
    tactica_sugerida_map = {
        "A": "C",
        "D": "A",
        "C": "N",
        "L": "D",
        "P": "C",
        "N": "N",
    }
    tactica_recomendada = tactica_sugerida_map.get(tactica_predominante[:1], "N")

    return {
        "status": "ok",
        "rival": {
            "id": rival_id,
            "nombre": nombre_club,
            "escudo": escudo,
            "color": color,
            "division": division,
        },
        "ultimos_partidos": ultimos_resumen,
        "tacticas_frecuentes": dict(conteo_tacticas),
        "tactica_predominante": tactica_predominante,
        "bajas_confirmadas": bajas,
        "amenazas": amenazas,
        "consejo_tactico": consejo,
        "tactica_recomendada": tactica_recomendada,
    }

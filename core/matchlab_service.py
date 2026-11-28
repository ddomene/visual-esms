import time
from core.constants import equipos_liga, traducir_equipos
from core.proyector_liga_service import obtener_calendario_restante
from core.assistant_service import obtener_informe_rival
from core.simulator_service import simular_enfrentamiento_monte_carlo


def obtener_proximo_rival_equipo(equipo_id: str) -> dict:
    """
    Detecta el próximo rival de un equipo según el calendario oficial activo.
    Identifica si juega como local o visitante y devuelve el informe de scouting.
    """
    eq_id = (equipo_id or "").strip().lower()
    info_club = equipos_liga.get(eq_id, {})
    nombre_club = info_club.get("nombre") or traducir_equipos(eq_id)
    division = info_club.get("division", 1)
    comp_slug = "primera" if division == 1 else "segunda"
    comp_nombre = "Primera División" if division == 1 else "Segunda División"

    # 1. Consultar calendario oficial
    cal = obtener_calendario_restante(comp_slug)
    proxima_jornada = None
    partido_encontrado = None

    if cal:
        jornadas_ordenadas = sorted(cal.keys())
        for j_num in jornadas_ordenadas:
            partidos_j = cal[j_num]
            for p in partidos_j:
                if p["local_id"] == eq_id or p["visitante_id"] == eq_id:
                    proxima_jornada = j_num
                    partido_encontrado = p
                    break
            if partido_encontrado:
                break

    # 2. Si se localizó el partido en el calendario
    if partido_encontrado:
        es_local = (partido_encontrado["local_id"] == eq_id)
        rival_id = partido_encontrado["visitante_id"] if es_local else partido_encontrado["local_id"]
        factor_campo = "local" if es_local else "visitante"
    else:
        # Fallback si el calendario está completo o no se encontró
        proxima_jornada = 20
        es_local = True
        factor_campo = "local"
        candidatos = [c for c, inf in equipos_liga.items() if inf.get("division") == division and c != eq_id and c != "lib"]
        rival_id = candidatos[0] if candidatos else ("rma" if eq_id != "rma" else "fcb")

    info_rival = equipos_liga.get(rival_id, {})
    nombre_rival = info_rival.get("nombre") or traducir_equipos(rival_id)
    escudo_rival = f"/static/escudos/{rival_id}.png"
    color_rival = info_rival.get("color", "#0f172a")

    # 3. Obtener informe de scouting del rival
    scout = obtener_informe_rival(rival_id)

    return {
        "status": "ok",
        "equipo": {
            "id": eq_id,
            "nombre": nombre_club,
            "escudo": f"/static/escudos/{eq_id}.png",
            "division": division,
            "color": info_club.get("color", "#0f172a"),
        },
        "proximo_partido": {
            "jornada": proxima_jornada,
            "competicion": comp_nombre,
            "es_local": es_local,
            "factor_campo": factor_campo,
            "condicion_texto": "En casa (Local)" if es_local else "Fuera de casa (Visitante)",
        },
        "rival": {
            "id": rival_id,
            "nombre": nombre_rival,
            "escudo": escudo_rival,
            "color": color_rival,
            "division": info_rival.get("division", division),
        },
        "scout": scout,
    }


def ejecutar_ensayo_matchlab(params: dict) -> dict:
    """
    Ejecuta una simulación estocástica Monte Carlo (Match Lab) enfrentando la alineación
    diseñada por el mánager con la proyección táctica del rival.
    """
    eq_id = (params.get("equipo_id") or "atm").strip().lower()
    rival_id = (params.get("rival_id") or "rma").strip().lower()

    if eq_id not in equipos_liga or eq_id == "lib":
        eq_id = "atm"
    if rival_id not in equipos_liga or rival_id == "lib":
        rival_id = "rma" if eq_id != "rma" else "fcb"

    factor_campo = params.get("factor_campo", "local")
    es_local = (factor_campo == "local")

    tactica_propia = (params.get("tactica_propia") or "N").strip().upper()
    agresividad_propia = (params.get("agresividad_propia") or "N").strip().upper()

    tactica_rival = (params.get("tactica_rival") or "N").strip().upper()
    agresividad_rival = (params.get("agresividad_rival") or "N").strip().upper()

    titulares_raw = params.get("titulares_propios") or []
    if isinstance(titulares_raw, str):
        titulares_raw = [x.strip() for x in titulares_raw.split(",") if x.strip()]

    # Normalizar nombres de jugadores propios
    titulares_propios = [p.replace(" ", "_") for p in titulares_raw]

    num_sims = int(params.get("num_simulaciones") or 100)
    num_sims = max(25, min(500, num_sims))

    # Definir parámetros según quién es local y quién visitante
    if es_local:
        eq_loc_id = eq_id
        eq_vis_id = rival_id
        tac_loc = tactica_propia
        tac_vis = tactica_rival
        agr_loc = agresividad_propia
        agr_vis = agresividad_rival
        titulares_loc = titulares_propios
        titulares_vis = None
        fc_sim = "local"
    else:
        eq_loc_id = rival_id
        eq_vis_id = eq_id
        tac_loc = tactica_rival
        tac_vis = tactica_propia
        agr_loc = agresividad_rival
        agr_vis = agresividad_propia
        titulares_loc = None
        titulares_vis = titulares_propios
        fc_sim = "local"  # El rival juega en casa

    # Ejecutar simulación Monte Carlo
    res_sim = simular_enfrentamiento_monte_carlo(
        equipo_local_id=eq_loc_id,
        equipo_visitante_id=eq_vis_id,
        tactica_local=tac_loc,
        tactica_visitante=tac_vis,
        agresividad_local=agr_loc,
        agresividad_visitante=agr_vis,
        factor_campo=fc_sim,
        num_simulaciones=num_sims,
        titulares_local=titulares_loc,
        titulares_visitante=titulares_vis,
    )

    probs = res_sim.get("probabilidades", {})
    xg_data = res_sim.get("xg", {})
    eqs = res_sim.get("equipos", {})

    eq_loc_obj = eqs.get("local", {})
    eq_vis_obj = eqs.get("visitante", {})

    # Traducir probabilidades y métricas al punto de vista del mánager
    if es_local:
        prob_victoria = probs.get("victoria_local", 33.3)
        prob_empate = probs.get("empate", 33.3)
        prob_derrota = probs.get("victoria_visitante", 33.3)
        xg_propio = xg_data.get("local", 1.0)
        xg_rival = xg_data.get("visitante", 1.0)
        ratings_propios = eq_loc_obj.get("ratings_base", {})
        ratings_rival = eq_vis_obj.get("ratings_base", {})
        goleadores_propios = res_sim.get("goleadores_probables", {}).get("local", [])
        goleadores_rival = res_sim.get("goleadores_probables", {}).get("visitante", [])
    else:
        prob_victoria = probs.get("victoria_visitante", 33.3)
        prob_empate = probs.get("empate", 33.3)
        prob_derrota = probs.get("victoria_local", 33.3)
        xg_propio = xg_data.get("visitante", 1.0)
        xg_rival = xg_data.get("local", 1.0)
        ratings_propios = eq_vis_obj.get("ratings_base", {})
        ratings_rival = eq_loc_obj.get("ratings_base", {})
        goleadores_propios = res_sim.get("goleadores_probables", {}).get("visitante", [])
        goleadores_rival = res_sim.get("goleadores_probables", {}).get("local", [])

    # Marcadores más probables desde la perspectiva del mánager (goles propios - goles rival)
    marcadores_top = []
    for m in res_sim.get("top_marcadores", [])[:4]:
        marcador_raw = m.get("marcador", "0-0")
        partes = marcador_raw.split("-")
        if len(partes) == 2:
            g_l = partes[0].strip()
            g_v = partes[1].strip()
            if es_local:
                m_str = f"{g_l} - {g_v}"
            else:
                m_str = f"{g_v} - {g_l}"
            marcadores_top.append({
                "marcador": m_str,
                "probabilidad": m.get("probabilidad", 0.0),
                "veces": m.get("veces", 0),
            })

    # Auditoría Táctica Pre-Partido (Generación de Diagnóstico y Consejos)
    ventajas = []
    alertas = []
    tactica_sugerida = None

    pwr_mid_prop = ratings_propios.get("mediocampo", 30)
    pwr_mid_riv = ratings_rival.get("mediocampo", 30)
    diff_mid = round(pwr_mid_prop - pwr_mid_riv, 1)

    pwr_att_prop = ratings_propios.get("delantera", 25)
    pwr_def_riv = ratings_rival.get("defensa", 40)

    pwr_def_prop = ratings_propios.get("defensa", 40)
    pwr_att_riv = ratings_rival.get("delantera", 25)

    if diff_mid >= 8:
        ventajas.append(f"Dominio claro de la medular (+{diff_mid} pts frente al rival). Mayor volumen de posesión y control del ritmo.")
    elif diff_mid <= -8:
        alertas.append(f"La medular rival supera a tu centro del campo ({diff_mid} pts). Riesgo de asedio si no se refuerza la contención.")

    if pwr_att_prop >= pwr_def_riv * 0.7:
        ventajas.append("Tu delantera presenta un alto índice de pegada capaz de perforar el bloque defensivo rival.")
    else:
        alertas.append("La defensa rival es férrea y compacta. Se requerirán disparos lejanos o balones parados.")

    if pwr_att_riv >= pwr_def_prop * 0.75:
        alertas.append("Peligro en transiciones rivales: Su ataque tiene capacidad para generar peligro con pocas llegadas.")

    # Interacción de estilos tácticos
    if tactica_propia == "C" and tactica_rival == "A":
        ventajas.append("⚡ Efecto Contratáctica: Tu estilo de Contraataque (C) neutraliza los espacios que deja el Ataque (A) rival.")
    elif tactica_propia == "A" and tactica_rival == "D":
        alertas.append("⚠️ Bloqueo: El Catenaccio (D) rival neutraliza el Ataque (A). Prueba con Pase Corto (P) o Contraataque (C).")
        tactica_sugerida = "P"
    elif tactica_propia == "A" and tactica_rival == "C":
        alertas.append("⚠️ Riesgo de Contragolpe: Al atacar con (A), te expones a las transiciones rápidas del rival (C).")
        tactica_sugerida = "N"

    # Nivel de Viabilidad / Semáforo
    if prob_victoria >= 50.0:
        semaforo = "verde"
        semaforo_titulo = "Planteamiento Favorable"
        semaforo_desc = f"Tu 11 titular y táctica proyectan una probabilidad de victoria del {prob_victoria}%. Mantén la disciplina y el plan de partido."
    elif prob_victoria >= 35.0 or (prob_victoria + prob_empate >= 65.0):
        semaforo = "amarillo"
        semaforo_titulo = "Duelo Equilibrado e Incierto"
        semaforo_desc = f"Partido muy parejo ({prob_empate}% empate). Los detalles tácticos y las órdenes de sustitución en segundas partes serán determinantes."
    else:
        semaforo = "rojo"
        semaforo_titulo = "Alerta Táctica: Riesgo Elevado"
        semaforo_desc = f"El rival parte con ventaja ({prob_derrota}% prob. de victoria rival). Se sugiere ajustar el esquema o proteger la línea defensiva."
        if not tactica_sugerida:
            tactica_sugerida = "D" if not es_local else "C"

    return {
        "status": "ok",
        "equipo_id": eq_id,
        "rival_id": rival_id,
        "es_local": es_local,
        "factor_campo": factor_campo,
        "config": {
            "tactica_propia": tactica_propia,
            "agresividad_propia": agresividad_propia,
            "tactica_rival": tactica_rival,
            "agresividad_rival": agresividad_rival,
            "num_simulaciones": num_sims,
            "titulares_custom_usados": len(titulares_propios),
        },
        "probabilidades": {
            "victoria": prob_victoria,
            "empate": prob_empate,
            "derrota": prob_derrota,
        },
        "xg": {
            "propio": xg_propio,
            "rival": xg_rival,
            "diferencia": round(xg_propio - xg_rival, 2),
        },
        "marcadores_probables": marcadores_top,
        "ratings": {
            "propios": ratings_propios,
            "rival": ratings_rival,
        },
        "goleadores_esperados": {
            "propios": goleadores_propios[:3],
            "rival": goleadores_rival[:3],
        },
        "auditoria": {
            "semaforo": semaforo,
            "semaforo_titulo": semaforo_titulo,
            "semaforo_desc": semaforo_desc,
            "ventajas": ventajas,
            "alertas": alertas,
            "tactica_sugerida": tactica_sugerida,
        },
    }

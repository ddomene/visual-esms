"""
Módulo de Planificación Exhaustiva de Plantilla y Mercado de Fichajes.
Analiza la estructura deportiva, pirámide de edad, masa salarial y Top 16 de un equipo
para asesorar al mánager sobre qué líneas reforzar, qué jugadores blindar y qué jugadores
conviene transferir en los mercados de Foroactivo.
"""

from core.trade_service import obtener_club_trade_completo, estimar_valor_mercado_jugador


def planificar_plantilla(equipo_id: str) -> dict:
    """
    Realiza una auditoría exhaustiva de la plantilla actual de un club
    y genera la propuesta estratégica para la próxima temporada.
    """
    club = obtener_club_trade_completo(equipo_id)
    jugadores = club["jugadores"]

    # 1. Determinar Top 16 V2 oficial
    porteros = sorted([j for j in jugadores if j["pos"] == "GK"], key=lambda x: x["potencial"], reverse=True)
    campo = sorted([j for j in jugadores if j["pos"] != "GK"], key=lambda x: x["potencial"], reverse=True)

    top16_gk = [porteros[0]["name"]] if porteros else []
    top16_campo = [j["name"] for j in campo[:15]]
    top16_set = set(top16_gk + top16_campo)

    for j in jugadores:
        j["in_top16"] = j["name"] in top16_set
        j["valor_mercado"] = estimar_valor_mercado_jugador(j)

    # 2. Pirámide de edad
    jovenes = [j for j in jugadores if j["edad"] <= 22]
    prime = [j for j in jugadores if 23 <= j["edad"] <= 29]
    veteranos = [j for j in jugadores if j["edad"] >= 30]

    pct_jovenes = int(round((len(jovenes) / len(jugadores) * 100))) if jugadores else 0
    pct_prime = int(round((len(prime) / len(jugadores) * 100))) if jugadores else 0
    pct_veteranos = 100 - pct_jovenes - pct_prime if jugadores else 0

    # 3. Categorización: NO VENDER (Intocables / Pilares / Joyas)
    no_vender = []
    ids_no_vender = set()

    # A) Joyas de futuro (sub-22 con potencial alto o en Top 16)
    for j in jugadores:
        if j["edad"] <= 22 and (j["in_top16"] or j["potencial"] >= 12.0 or j["media_ppal"] >= 8):
            no_vender.append({
                "jugador": j,
                "categoria": "joya",
                "etiqueta": "💎 Joya de Futuro (Patrimonio Estratégico)",
                "icono": "fa-gem",
                "color": "#06b6d4",
                "badge_class": "badge-joya",
                "motivo": f"Joven talento de {j['edad']} años con proyección estelar (Potencial: {j['potencial']:.2f}). Su venta prematura enriquecería a un rival directo. Es un activo indispensable para el futuro del club."
            })
            ids_no_vender.add(j["name"])

    # B) Pilares del once titular (Prime 23-29 años en Top 16)
    for j in jugadores:
        if j["name"] in ids_no_vender:
            continue
        if j["in_top16"] and 23 <= j["edad"] <= 29 and j["pos"] != "GK":
            no_vender.append({
                "jugador": j,
                "categoria": "pilar",
                "etiqueta": "⭐ Pilar del Once Titular (Prime)",
                "icono": "fa-star",
                "color": "#f59e0b",
                "badge_class": "badge-pilar",
                "motivo": f"Eje vertebrador del once titular en plena madurez deportiva ({j['edad']} años, {j['pos']}). Aporta {j['potencial']:.2f} pts al Top 16. Su salida desarmaría la competitividad inmediata del equipo."
            })
            ids_no_vender.add(j["name"])

    # C) Guardián titular de la portería
    if porteros and porteros[0]["name"] not in ids_no_vender:
        gk_tit = porteros[0]
        no_vender.append({
            "jugador": gk_tit,
            "categoria": "portero",
            "etiqueta": "🛡️ Guardián Clave del Marco",
            "icono": "fa-shield-halved",
            "color": "#10b981",
            "badge_class": "badge-guardian",
            "motivo": f"Portero titular de máxima garantía ({gk_tit['edad']} años, Media: {gk_tit['media_ppal']}, Potencial: {gk_tit['potencial']:.2f}). Mantener la seguridad bajo palos es prioridad absoluta de la directiva."
        })
        ids_no_vender.add(gk_tit["name"])

    # 4. Categorización: CONVENIENTE VENDER (Transferibles / Excedentes / Fin de Ciclo)
    conveniente_vender = []
    ids_vender = set()

    for j in jugadores:
        if j["name"] in ids_no_vender:
            continue

        # A) Fin de ciclo / Veteranos devaluables (>= 31 años con cotización alta)
        if j["edad"] >= 31 and (j["salario"] >= 1.2 or j["valor_mercado"] >= 5.0):
            conveniente_vender.append({
                "jugador": j,
                "categoria": "fin_ciclo",
                "etiqueta": "⏳ Fin de Ciclo / Veterano Devaluable",
                "icono": "fa-hourglass-end",
                "color": "#ea580c",
                "badge_class": "badge-finciclo",
                "motivo": f"Supera los {j['edad']} años y aún conserva un valor de mercado alto ({j['valor_mercado']:.2f} M€). Conviene traspasarlo en el foro ahora antes de que sufra devaluación patrimonial o declive físico irreversible.",
                "rol_mercado": "Traspaso directo por dinero o venta con recambio"
            })
            ids_vender.add(j["name"])
        # B) Excedentes de alto salario fuera del Top 16
        elif not j["in_top16"] and j["salario"] >= 1.5:
            conveniente_vender.append({
                "jugador": j,
                "categoria": "excedente_salarial",
                "etiqueta": "💸 Excedente Salarial (Aliviar Masa)",
                "icono": "fa-money-bill-transfer",
                "color": "#ef4444",
                "badge_class": "badge-excedente",
                "motivo": f"Suplente fuera del Top 16 que devenga un coste salarial elevado ({j['salario']:.2f} M€/semestre). Desprenderse de esta ficha liberará margen presupuestario crítico para acometer fichajes titulares.",
                "rol_mercado": "Traspaso, cesión remunerada o rescisión"
            })
            ids_vender.add(j["name"])
        # C) Fondo de armario prescindible / Moneda de trueque
        elif not j["in_top16"] and j["edad"] >= 24:
            conveniente_vender.append({
                "jugador": j,
                "categoria": "moneda_cambio",
                "etiqueta": "🔄 Fondo de Armario / Moneda de Cambio",
                "icono": "fa-arrows-rotate",
                "color": "#8b5cf6",
                "badge_class": "badge-trueque",
                "motivo": f"Jugador de rotación secundaria ({j['potencial']:.2f} pts) que no computa en el Top 16. Constituye una pieza idónea para incluir como moneda de trueque (paquetes 2x1 o jugador + dinero) en operaciones de mercado.",
                "rol_mercado": "Incluir como moneda de cambio en trueques"
            })
            ids_vender.add(j["name"])

    # 5. Diagnóstico Exhaustivo por Líneas Tácticas
    lineas_raw = {
        "GK": [j for j in jugadores if j["pos"] == "GK"],
        "DF": [j for j in jugadores if j["pos"] == "DF"],
        "MED": [j for j in jugadores if j["pos"] in ("DM", "MF", "AM")],
        "FW": [j for j in jugadores if j["pos"] == "FW"],
    }

    lineas_analisis = {}

    # --- PORTERÍA ---
    gks = lineas_raw["GK"]
    num_gk = len(gks)
    gk_tit_edad = gks[0]["edad"] if gks else 30
    if num_gk < 2:
        gk_prio = "alta"
        gk_prio_lbl = "Prioridad Alta (Urgente)"
        gk_prio_color = "#ef4444"
        gk_diag = f"Peligro Reglamentario: Solo dispones de {num_gk} guardameta en plantilla. Una sanción por tarjeta o lesión dejaría la portería desierta sin alineación válida en ESMS."
        gk_fichaje = "Fichar urgentemente un segundo portero de garantías (20-27 años, Media >= 10)."
    elif gk_tit_edad >= 32 and (num_gk < 2 or gks[1]["edad"] >= 30):
        gk_prio = "media"
        gk_prio_lbl = "Prioridad Media (Vigilancia)"
        gk_prio_color = "#f59e0b"
        gk_diag = f"Portería envejecida: El guardameta titular tiene {gk_tit_edad} años y la plantilla carece de un sustituto joven con proyección para relevarlo."
        gk_fichaje = "Captar un portero sub-23 con proyección para asumir la transición bajo palos a corto plazo."
    else:
        gk_prio = "baja"
        gk_prio_lbl = "Línea Cubierta (Estable)"
        gk_prio_color = "#10b981"
        gk_diag = "Portería blindada: Titular de nivel garantizado y suplente reglamentario. No requiere destinar presupuesto."
        gk_fichaje = "Mantener la estabilidad actual y rechazar ofertas por el guardameta principal."

    lineas_analisis["GK"] = {
        "codigo": "GK",
        "nombre": "Portería",
        "icono": "fa-mitten",
        "jugadores": gks,
        "cantidad": num_gk,
        "en_top16": sum(1 for j in gks if j["in_top16"]),
        "edad_media": round(sum(j["edad"] for j in gks) / num_gk, 1) if num_gk else 0,
        "prioridad": gk_prio,
        "prioridad_label": gk_prio_lbl,
        "prioridad_color": gk_prio_color,
        "diagnostico": gk_diag,
        "perfil_fichaje": gk_fichaje,
    }

    # --- DEFENSA ---
    dfs = lineas_raw["DF"]
    num_df = len(dfs)
    edad_df = round(sum(j["edad"] for j in dfs) / num_df, 1) if num_df else 0
    top16_df = sum(1 for j in dfs if j["in_top16"])
    if num_df < 5:
        df_prio = "alta"
        df_prio_lbl = "Prioridad Alta (Urgente)"
        df_prio_color = "#ef4444"
        df_diag = f"Efectivos insuficientes ({num_df} defensas). Para una temporada completa con Liga y Copa se requieren al menos 6-7 zagueros para cubrir tarjetas y rotaciones."
        df_fichaje = "Incorporar 1-2 defensas (un central titular solvente y un lateral de recambio)."
    elif edad_df >= 29.5:
        df_prio = "media"
        df_prio_lbl = "Prioridad Media (Rejuvenecimiento)"
        df_prio_color = "#f59e0b"
        df_diag = f"Línea defensiva envejecida (media de {edad_df} años). Varios titulares superan los 30 años y su pérdida de prestaciones afectará a corto plazo."
        df_fichaje = "Fichar un central joven (20-25 años) con Potencial > 14 para asegurar la renovación defensiva."
    elif top16_df < 4:
        df_prio = "media"
        df_prio_lbl = "Prioridad Media (Calidad Titular)"
        df_prio_color = "#f59e0b"
        df_diag = f"Solo {top16_df} defensas forman parte del Top 16. El nivel defensivo actual penaliza la solidez del equipo frente a los grandes ataques."
        df_fichaje = "Fichar un zaguero de jerarquía para el once inicial con Tackle (Tk >= 11)."
    else:
        df_prio = "baja"
        df_prio_lbl = "Línea Cubierta (Estable)"
        df_prio_color = "#10b981"
        df_diag = f"Zaga muy bien estructurada ({num_df} efectivos, {top16_df} en Top 16) con contundencia y jerarquía demostradas."
        df_fichaje = "Línea cubierta. Solo incorporar si se produce una venta lucrativa de algún veterano."

    lineas_analisis["DF"] = {
        "codigo": "DF",
        "nombre": "Defensa",
        "icono": "fa-shield",
        "jugadores": dfs,
        "cantidad": num_df,
        "en_top16": top16_df,
        "edad_media": edad_df,
        "prioridad": df_prio,
        "prioridad_label": df_prio_lbl,
        "prioridad_color": df_prio_color,
        "diagnostico": df_diag,
        "perfil_fichaje": df_fichaje,
    }

    # --- MEDIOCAMPO ---
    meds = lineas_raw["MED"]
    num_med = len(meds)
    edad_med = round(sum(j["edad"] for j in meds) / num_med, 1) if num_med else 0
    top16_med = sum(1 for j in meds if j["in_top16"])
    num_dm = sum(1 for j in meds if j["pos"] == "DM")
    num_creativos = sum(1 for j in meds if j["pos"] in ("MF", "AM"))

    if num_dm == 0:
        med_prio = "alta"
        med_prio_lbl = "Prioridad Alta (Desequilibrio Táctico)"
        med_prio_color = "#ef4444"
        med_diag = "Carencia de músculo: La plantilla no dispone de ningún Medio Defensivo (DM). La contención y recuperación en la medular quedan desprotegidas."
        med_fichaje = "Fichar prioritariamente un pivote defensivo (DM) con Tackle alto (Tk >= 10) y buena resistencia."
    elif num_med < 5:
        med_prio = "alta"
        med_prio_lbl = "Prioridad Alta (Plantilla Corta)"
        med_prio_color = "#ef4444"
        med_diag = f"Mediocampo muy reducido ({num_med} centrocampistas). Es la zona de mayor desgaste y riesgo de tarjetas/lesiones del simulador ESMS."
        med_fichaje = "Fichar al menos 2 centrocampistas para completar un fondo de armario de 7-8 piezas."
    elif num_creativos == 0:
        med_prio = "media"
        med_prio_lbl = "Prioridad Media (Falta Creación)"
        med_prio_color = "#f59e0b"
        med_diag = "Falta creatividad: La medular carece de perfiles de pase y mediapunta (MF/AM) para abastecer a los delanteros."
        med_fichaje = "Incorporar un mediocentro creativo o mediapunta con Pase y Visión (Ps >= 10)."
    elif edad_med >= 30.0:
        med_prio = "media"
        med_prio_lbl = "Prioridad Media (Rejuvenecimiento)"
        med_prio_color = "#f59e0b"
        med_diag = f"La medular promedia {edad_med} años. Falta dinamismo y piernas frescas para resistir la segunda vuelta del campeonato."
        med_fichaje = "Buscar un interior sub-24 con alta capacidad de trabajo y potencial de progresión."
    else:
        med_prio = "baja"
        med_prio_lbl = "Línea Cubierta (Estable)"
        med_prio_color = "#10b981"
        med_diag = f"Excelente balance medular ({num_med} medios: {num_dm} DM de contención y {num_creativos} organizadores). La sala de máquinas está garantizada."
        med_fichaje = "Línea autosuficiente. No invertir dinero salvo oportunidad excepcional de mercado."

    lineas_analisis["MED"] = {
        "codigo": "MED",
        "nombre": "Centrocampo",
        "icono": "fa-arrows-split-up-and-left",
        "jugadores": meds,
        "cantidad": num_med,
        "en_top16": top16_med,
        "edad_media": edad_med,
        "prioridad": med_prio,
        "prioridad_label": med_prio_lbl,
        "prioridad_color": med_prio_color,
        "diagnostico": med_diag,
        "perfil_fichaje": med_fichaje,
    }

    # --- DELANTERA ---
    fws = lineas_raw["FW"]
    num_fw = len(fws)
    edad_fw = round(sum(j["edad"] for j in fws) / num_fw, 1) if num_fw else 0
    top16_fw = sum(1 for j in fws if j["in_top16"])

    if num_fw < 3:
        fw_prio = "alta"
        fw_prio_lbl = "Prioridad Alta (Falta de Gol)"
        fw_prio_color = "#ef4444"
        fw_diag = f"Delantera en cuadro ({num_fw} delanteros centro). Una sola lesión o sanción arruinará la pegada realizadora del equipo en los momentos decisivos."
        fw_fichaje = "Fichar un 9 titular determinante con disparo de primer nivel (Sh >= 10)."
    elif fws and fws[0]["edad"] >= 31 and not any(j["edad"] <= 24 for j in fws):
        fw_prio = "media"
        fw_prio_lbl = "Prioridad Media (Relevo Goleador)"
        fw_prio_color = "#f59e0b"
        fw_diag = f"Ataque veterano ({edad_fw} años de media). Se necesita un ariete joven con hambre de gol para evitar quedarse sin recambio cuando los veteranos bajen ritmo."
        fw_fichaje = "Fichar un delantero joven (19-23 años) que crezca a la sombra del titular."
    elif top16_fw < 2:
        fw_prio = "media"
        fw_prio_lbl = "Prioridad Media (Pegada en Once)"
        fw_prio_color = "#f59e0b"
        fw_diag = "Escasa aportación de delanteros al Top 16 titular. Falta poder de definición para desatascar encuentros cerrados."
        fw_fichaje = "Incorporar un atacante desequilibrante con potencial competitivo contrastado."
    else:
        fw_prio = "baja"
        fw_prio_lbl = "Línea Cubierta (Estable)"
        fw_prio_color = "#10b981"
        fw_diag = f"Delantera con pegada contrastada ({num_fw} efectivos, {top16_fw} en Top 16). La cuota goleadora está plenamente asegurada."
        fw_fichaje = "Ataque consolidado. Mantener el bloque ofensivo y no tocar la delantera."

    lineas_analisis["FW"] = {
        "codigo": "FW",
        "nombre": "Delantera",
        "icono": "fa-bullseye",
        "jugadores": fws,
        "cantidad": num_fw,
        "en_top16": top16_fw,
        "edad_media": edad_fw,
        "prioridad": fw_prio,
        "prioridad_label": fw_prio_lbl,
        "prioridad_color": fw_prio_color,
        "diagnostico": fw_diag,
        "perfil_fichaje": fw_fichaje,
    }

    # 6. Proyección Financiera para el Mercado
    ingresos_estimados_ventas = round(sum(it["jugador"]["valor_mercado"] * 0.85 for it in conveniente_vender), 2)
    ahorro_salarial_sem = round(sum(it["jugador"]["salario"] for it in conveniente_vender), 2)
    ahorro_salarial_anual = round(ahorro_salarial_sem * 2, 2)
    presupuesto_total_mercado = round(club["presupuesto"] + ingresos_estimados_ventas, 2)
    masa_salarial_actual = club["metricas"]["masa_salarial_1_2"]
    masa_salarial_proyectada = round(max(0.0, masa_salarial_actual - ahorro_salarial_sem), 2)

    # 7. Resumen de prioridades ordenadas
    prioridad_orden = {"alta": 1, "media": 2, "baja": 3}
    lineas_ordenadas = sorted(lineas_analisis.values(), key=lambda l: prioridad_orden.get(l["prioridad"], 9))

    resultado = {
        "club": club,
        "num_jugadores": len(jugadores),
        "piramide_edad": {
            "jovenes": len(jovenes),
            "pct_jovenes": pct_jovenes,
            "prime": len(prime),
            "pct_prime": pct_prime,
            "veteranos": len(veteranos),
            "pct_veteranos": pct_veteranos,
            "edad_media": club["metricas"]["edad_media"],
        },
        "no_vender": no_vender,
        "conveniente_vender": conveniente_vender,
        "lineas": lineas_analisis,
        "lineas_ordenadas": lineas_ordenadas,
        "finanzas_proyectadas": {
            "presupuesto_actual": club["presupuesto"],
            "ingresos_estimados_ventas": ingresos_estimados_ventas,
            "presupuesto_total_mercado": presupuesto_total_mercado,
            "ahorro_salarial_semestral": ahorro_salarial_sem,
            "ahorro_salarial_anual": ahorro_salarial_anual,
            "masa_salarial_actual": masa_salarial_actual,
            "masa_salarial_proyectada": masa_salarial_proyectada,
        }
    }

    resultado["bbcode_informe"] = generar_planificacion_bbcode(resultado)
    return resultado


def generar_planificacion_bbcode(res: dict) -> str:
    """Genera el informe de planificación en formato BBCode oficial para Foroactivo."""
    club = res["club"]
    fin = res["finanzas_proyectadas"]
    pir = res["piramide_edad"]

    lineas = [
        "[b]═════════════════════════════════════════════════════════════[/b]",
        f"[b]📋 PLANIFICACIÓN ESTRATÉGICA DE PLANTILLA & MERCADO - {club['nombre'].upper()}[/b]",
        "[b]═════════════════════════════════════════════════════════════[/b]",
        "",
        f"[b]Club:[/b] {club['nombre']} ({club['division_nombre']})",
        f"[b]Plantilla:[/b] {res['num_jugadores']} fichas | [b]Top 16 V2:[/b] {club['metricas']['potencial_top16']} pts | [b]Edad Media:[/b] {club['metricas']['edad_media']} años",
        f"[b]Pirámide de Edad:[/b] {pir['jovenes']} Promesas (<=22a) | {pir['prime']} en Pleno Prime (23-29a) | {pir['veteranos']} Veteranos (>=30a)",
        f"[b]Presupuesto Actual:[/b] {fin['presupuesto_actual']:.2f} M€ | [b]Masa Salarial:[/b] {fin['masa_salarial_actual']:.2f} M€/semestre",
        "",
        "[b]─────────────────────────────────────────────────────────────[/b]",
        "[b]🔍 DIAGNÓSTICO DE LÍNEAS & REFUERZOS PARA LA PRÓXIMA TEMPORADA:[/b]",
        "[b]─────────────────────────────────────────────────────────────[/b]",
    ]

    for ld in res["lineas_ordenadas"]:
        lineas.append(f"• [b]{ld['nombre']}:[/b] {ld['prioridad_label']} ({ld['cantidad']} efectivos, {ld['en_top16']} en Top 16, {ld['edad_media']} años)")
        lineas.append(f"  - [i]Diagnóstico:[/i] {ld['diagnostico']}")
        lineas.append(f"  - [i]Objetivo de fichaje:[/i] [b]{ld['perfil_fichaje']}[/b]")
        lineas.append("")

    lineas.extend([
        "[b]─────────────────────────────────────────────────────────────[/b]",
        f"[b]💎 JUGADORES NO TRANSFERIBLES / INTOCABLES ({len(res['no_vender'])}):[/b]",
        "[b]─────────────────────────────────────────────────────────────[/b]",
    ])
    for it in res["no_vender"][:12]:
        j = it["jugador"]
        lineas.append(f"• [b]{j['name_clean']}[/b] ({j['pos']}, {j['edad']} años) | Pot: {j['potencial']:.2f} | Val: {j['valor_mercado']:.2f} M€")
        lineas.append(f"  - [{it['etiqueta']}] {it['motivo']}")

    lineas.extend([
        "",
        "[b]─────────────────────────────────────────────────────────────[/b]",
        f"[b]📤 SALIDAS RECOMENDADAS / TRANSFERIBLES ({len(res['conveniente_vender'])}):[/b]",
        "[b]─────────────────────────────────────────────────────────────[/b]",
    ])
    for it in res["conveniente_vender"]:
        j = it["jugador"]
        lineas.append(f"• [b]{j['name_clean']}[/b] ({j['pos']}, {j['edad']} años) | Salario: {j['salario']:.2f} M€ | Val: {j['valor_mercado']:.2f} M€")
        lineas.append(f"  - Motivo: {it['motivo']}")
        lineas.append(f"  - Acción aconsejada: {it['rol_mercado']}")

    lineas.extend([
        "",
        "[b]─────────────────────────────────────────────────────────────[/b]",
        "[b]💰 PROYECCIÓN FINANCIERA PARA EL MERCADO:[/b]",
        "[b]─────────────────────────────────────────────────────────────[/b]",
        f"• [b]Presupuesto actual en caja:[/b] {fin['presupuesto_actual']:.2f} M€",
        f"• [b]Ingresos estimados por ventas recomendadas:[/b] +{fin['ingresos_estimados_ventas']:.2f} M€",
        f"• [b]Capacidad inversora total proyectada:[/b] [b]{fin['presupuesto_total_mercado']:.2f} M€[/b]",
        f"• [b]Ahorro de masa salarial estimado:[/b] {fin['ahorro_salarial_semestral']:.2f} M€/semestre ({fin['ahorro_salarial_anual']:.2f} M€/año)",
        f"• [b]Masa salarial resultante:[/b] {fin['masa_salarial_proyectada']:.2f} M€/semestre",
        "",
        "[i]Planificación técnica de plantilla generada por el Asistente Oficial de Mercado de Visual ESMS.[/i]",
        "[b]═════════════════════════════════════════════════════════════[/b]",
    ])

    return "\n".join(lineas)


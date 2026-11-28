import os
import time
from pathlib import Path

_CACHE_CLUB_TRADE = {}
_CACHE_CLUB_TRADE_EXPIRY = 300.0  # 5 minutos

_CACHE_CLUBES_RESUMEN = None
_CACHE_CLUBES_RESUMEN_TS = 0.0
_CACHE_CLUBES_RESUMEN_EXPIRY = 300.0  # 5 minutos


def invalidar_cache_trade():
    """Limpia todas las cachés en memoria del módulo de Trade Machine."""
    global _CACHE_CLUB_TRADE, _CACHE_CLUBES_RESUMEN, _CACHE_CLUBES_RESUMEN_TS
    _CACHE_CLUB_TRADE.clear()
    _CACHE_CLUBES_RESUMEN = None
    _CACHE_CLUBES_RESUMEN_TS = 0.0
from core.season_service import season_path
from core.constants import equipos_liga, traducir_equipos
from core.player_service import (
    cargar_jugadores,
    detectar_posicion_por_stats,
    detectar_posicion_larga_por_stats,
    foto_jugador
)
from core.finance_service import salario_jugador, cargar_presupuesto_equipo
from core.league_service import potencial_jugador, calcular_potencial_equipo_v2


def _obtener_ruta_equipo_mas_reciente(equipo_id: str) -> Path | None:
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    return archivos[0]


def _obtener_lineas_raw_plantilla(ruta: Path | None) -> dict[str, str]:
    """Lee el archivo de plantilla más reciente y devuelve un mapeo {nombre_jugador_lower: linea_cruda}."""
    if not ruta or not ruta.exists():
        return {}
    try:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            lineas = f.readlines()
        mapping = {}
        for linea in lineas[2:]:
            l_strip = linea.strip()
            if not l_strip:
                continue
            partes = l_strip.split()
            if partes:
                nom = partes[0].strip()
                mapping[nom.lower()] = l_strip
        return mapping
    except Exception:
        return {}


def cargar_saldo_presupuesto(equipo_id: str) -> float:
    """Calcula el saldo neto acumulado del presupuesto del equipo."""
    pres = cargar_presupuesto_equipo(equipo_id)
    if not pres:
        return 0.0
    saldo = sum(item.get("cantidad", 0.0) for item in pres)
    return round(saldo, 2)


def obtener_jugadores_club(equipo_id: str) -> list[dict]:
    """Obtiene y enriquece la plantilla completa más reciente de un equipo."""
    ruta = _obtener_ruta_equipo_mas_reciente(equipo_id)
    raw_lines_map = _obtener_lineas_raw_plantilla(ruta)
    filas = cargar_jugadores(ruta) if ruta else []
    jugadores = []

    for f in filas:
        if not f or len(f) < 7:
            continue
        nom = f[0].strip()
        nom_clean = nom.replace("_", " ")
        edad = int(f[1]) if str(f[1]).isdigit() else 0
        st = int(f[3]) if str(f[3]).lstrip("-").isdigit() else 1
        tk = int(f[4]) if str(f[4]).lstrip("-").isdigit() else 1
        ps = int(f[5]) if str(f[5]).lstrip("-").isdigit() else 1
        sh = int(f[6]) if str(f[6]).lstrip("-").isdigit() else 1
        inj = int(f[24]) if len(f) > 24 and str(f[24]).lstrip("-").isdigit() else 0
        sus = int(f[25]) if len(f) > 25 and str(f[25]).lstrip("-").isdigit() else 0
        fit = int(f[26]) if len(f) > 26 and str(f[26]).lstrip("-").isdigit() else 100

        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        sueldo, media_hab, _, _ = salario_jugador(st, tk, ps, sh)

        raw_line = raw_lines_map.get(nom.lower(), "")
        if not raw_line and f:
            raw_line = " ".join(str(x) for x in f[:27])

        jugadores.append({
            "name": nom,
            "name_clean": nom_clean,
            "foto": foto_jugador(nom),
            "edad": edad,
            "pos": pos,
            "pos_larga": pos_larga,
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "media_ppal": max(st, tk, ps, sh),
            "potencial": pot,
            "salario": round(sueldo, 2),
            "salario_anual": round(sueldo * 2, 2),
            "inj": inj,
            "sus": sus,
            "fit": fit,
            "club_id": equipo_id,
            "raw_line": raw_line,
        })

    # Ordenar por potencial descendente, luego por media principal
    jugadores.sort(key=lambda x: (-x["potencial"], -x["media_ppal"]))
    return jugadores


def calcular_metricas_plantilla(jugadores: list[dict], equipo_id: str) -> dict:
    """Calcula las métricas deportivas y financieras clave de una lista de jugadores."""
    num_jugadores = len(jugadores)
    if num_jugadores == 0:
        return {
            "num_jugadores": 0,
            "num_porteros": 0,
            "edad_media": 0.0,
            "potencial_total": 0.0,
            "potencial_top16": 0.0,
            "masa_salarial_1_2": 0.0,
            "masa_salarial_anual": 0.0,
        }

    num_porteros = sum(1 for j in jugadores if j["pos"] == "GK")
    edad_media = round(sum(j["edad"] for j in jugadores) / num_jugadores, 1)
    potencial_total = round(sum(j["potencial"] for j in jugadores), 2)
    masa_salarial_1_2 = round(sum(j["salario"] for j in jugadores), 2)
    masa_salarial_anual = round(masa_salarial_1_2 * 2, 2)

    # Calcular Potencial Top 16 (V2)
    v2_input = [{"name": j["name"], "st": j["st"], "tk": j["tk"], "ps": j["ps"], "sh": j["sh"]} for j in jugadores]
    res_v2 = calcular_potencial_equipo_v2(v2_input, equipo_id)
    potencial_top16 = res_v2.get("potencial", 0.0)

    return {
        "num_jugadores": num_jugadores,
        "num_porteros": num_porteros,
        "edad_media": edad_media,
        "potencial_total": potencial_total,
        "potencial_top16": potencial_top16,
        "masa_salarial_1_2": masa_salarial_1_2,
        "masa_salarial_anual": masa_salarial_anual,
    }


def obtener_club_trade_completo(equipo_id: str) -> dict:
    """Devuelve los datos completos de un club para el simulador de traspasos."""
    equipo_id = equipo_id.lower().strip()
    ahora = time.time()
    if equipo_id in _CACHE_CLUB_TRADE and (ahora - _CACHE_CLUB_TRADE[equipo_id]["ts"]) < _CACHE_CLUB_TRADE_EXPIRY:
        return _CACHE_CLUB_TRADE[equipo_id]["data"]

    info = equipos_liga.get(equipo_id, {})
    div = info.get("division", 1)
    nombre = info.get("nombre") or traducir_equipos(equipo_id)
    color = info.get("color", "#0f172a")
    escudo = f"/static/escudos/{equipo_id}.png"
    presupuesto = cargar_saldo_presupuesto(equipo_id)
    jugadores = obtener_jugadores_club(equipo_id)
    metricas = calcular_metricas_plantilla(jugadores, equipo_id)

    resultado = {
        "id": equipo_id,
        "nombre": nombre,
        "escudo": escudo,
        "color": color,
        "division": div,
        "division_nombre": "Primera División" if div == 1 else "Segunda División",
        "presupuesto": presupuesto,
        "jugadores": jugadores,
        "metricas": metricas,
    }
    _CACHE_CLUB_TRADE[equipo_id] = {"data": resultado, "ts": ahora}
    return resultado


def obtener_todos_los_clubes_resumen() -> list[dict]:
    """Devuelve el catálogo de todos los clubes de 1ª y 2ª con métricas básicas."""
    global _CACHE_CLUBES_RESUMEN, _CACHE_CLUBES_RESUMEN_TS
    ahora = time.time()
    if _CACHE_CLUBES_RESUMEN is not None and (ahora - _CACHE_CLUBES_RESUMEN_TS) < _CACHE_CLUBES_RESUMEN_EXPIRY:
        return _CACHE_CLUBES_RESUMEN

    clubes = []
    for cod, info in equipos_liga.items():
        if cod == "lib" or info.get("division") not in (1, 2):
            continue
        div = info.get("division", 1)
        nombre = info.get("nombre") or traducir_equipos(cod)
        pres = cargar_saldo_presupuesto(cod)
        ruta = _obtener_ruta_equipo_mas_reciente(cod)
        filas = cargar_jugadores(ruta) if ruta else []
        clubes.append({
            "id": cod,
            "nombre": nombre,
            "escudo": f"/static/escudos/{cod}.png",
            "color": info.get("color", "#0f172a"),
            "division": div,
            "division_nombre": "Primera División" if div == 1 else "Segunda División",
            "presupuesto": pres,
            "num_jugadores": len(filas),
        })

    clubes.sort(key=lambda x: (x["division"], x["nombre"]))
    _CACHE_CLUBES_RESUMEN = clubes
    _CACHE_CLUBES_RESUMEN_TS = ahora
    return clubes


def simular_trade(
    club_a_id: str,
    club_b_id: str,
    nombres_salen_a: list[str],
    nombres_salen_b: list[str],
    dinero_a_hacia_b: float,
    tipo_operacion: str = "traspaso",
    clausulas_cesion: dict | None = None,
) -> dict:
    """
    Simula el impacto de un acuerdo de mercado entre Club A y Club B.
    dinero_a_hacia_b:
        > 0 si Club A paga a Club B
        < 0 si Club B paga a Club A
        == 0 si no hay compensación económica
    """
    club_a = obtener_club_trade_completo(club_a_id)
    club_b = obtener_club_trade_completo(club_b_id)

    mapa_a = {j["name"]: j for j in club_a["jugadores"]}
    mapa_b = {j["name"]: j for j in club_b["jugadores"]}

    jugs_a_salen = [mapa_a[nom] for nom in nombres_salen_a if nom in mapa_a]
    jugs_b_salen = [mapa_b[nom] for nom in nombres_salen_b if nom in mapa_b]

    # Plantillas simuladas
    plantilla_sim_a = [j for j in club_a["jugadores"] if j["name"] not in nombres_salen_a] + jugs_b_salen
    plantilla_sim_b = [j for j in club_b["jugadores"] if j["name"] not in nombres_salen_b] + jugs_a_salen

    # Métricas simuladas
    metricas_sim_a = calcular_metricas_plantilla(plantilla_sim_a, club_a_id)
    metricas_sim_b = calcular_metricas_plantilla(plantilla_sim_b, club_b_id)

    presupuesto_sim_a = round(club_a["presupuesto"] - dinero_a_hacia_b, 2)
    presupuesto_sim_b = round(club_b["presupuesto"] + dinero_a_hacia_b, 2)

    # Deltas Club A
    deltas_a = {
        "presupuesto": round(presupuesto_sim_a - club_a["presupuesto"], 2),
        "masa_salarial": round(metricas_sim_a["masa_salarial_1_2"] - club_a["metricas"]["masa_salarial_1_2"], 2),
        "potencial_top16": round(metricas_sim_a["potencial_top16"] - club_a["metricas"]["potencial_top16"], 2),
        "potencial_total": round(metricas_sim_a["potencial_total"] - club_a["metricas"]["potencial_total"], 2),
        "edad_media": round(metricas_sim_a["edad_media"] - club_a["metricas"]["edad_media"], 1),
        "num_jugadores": metricas_sim_a["num_jugadores"] - club_a["metricas"]["num_jugadores"],
    }

    # Deltas Club B
    deltas_b = {
        "presupuesto": round(presupuesto_sim_b - club_b["presupuesto"], 2),
        "masa_salarial": round(metricas_sim_b["masa_salarial_1_2"] - club_b["metricas"]["masa_salarial_1_2"], 2),
        "potencial_top16": round(metricas_sim_b["potencial_top16"] - club_b["metricas"]["potencial_top16"], 2),
        "potencial_total": round(metricas_sim_b["potencial_total"] - club_b["metricas"]["potencial_total"], 2),
        "edad_media": round(metricas_sim_b["edad_media"] - club_b["metricas"]["edad_media"], 1),
        "num_jugadores": metricas_sim_b["num_jugadores"] - club_b["metricas"]["num_jugadores"],
    }

    # Verificación de viabilidad y reglas del mercado
    alertas = []
    bloqueos = []

    if presupuesto_sim_a < 0:
        bloqueos.append(f"{club_a['nombre']} no tiene fondos suficientes. Quedaría con {presupuesto_sim_a:.2f} M€ de déficit.")
    if presupuesto_sim_b < 0:
        bloqueos.append(f"{club_b['nombre']} no tiene fondos suficientes. Quedaría con {presupuesto_sim_b:.2f} M€ de déficit.")

    if metricas_sim_a["num_porteros"] < 1:
        bloqueos.append(f"{club_a['nombre']} se quedaría sin porteros en la plantilla.")
    elif metricas_sim_a["num_porteros"] == 1:
        alertas.append(f"{club_a['nombre']} quedaría con solo 1 portero en su plantilla.")

    if metricas_sim_b["num_porteros"] < 1:
        bloqueos.append(f"{club_b['nombre']} se quedaría sin porteros en la plantilla.")
    elif metricas_sim_b["num_porteros"] == 1:
        alertas.append(f"{club_b['nombre']} quedaría con solo 1 portero en su plantilla.")

    if metricas_sim_a["num_jugadores"] > 30:
        alertas.append(f"{club_a['nombre']} superaría el límite recomendado de 30 fichas ({metricas_sim_a['num_jugadores']}).")
    elif metricas_sim_a["num_jugadores"] < 16:
        alertas.append(f"{club_a['nombre']} quedaría con menos de 16 jugadores ({metricas_sim_a['num_jugadores']}).")

    if metricas_sim_b["num_jugadores"] > 30:
        alertas.append(f"{club_b['nombre']} superaría el límite recomendado de 30 fichas ({metricas_sim_b['num_jugadores']}).")
    elif metricas_sim_b["num_jugadores"] < 16:
        alertas.append(f"{club_b['nombre']} quedaría con menos de 16 jugadores ({metricas_sim_b['num_jugadores']}).")

    viable = len(bloqueos) == 0

    # Evaluación de calidad de negocio y detección de ofertas trampa
    evaluacion_negocio = evaluar_calidad_negocio(
        club_a=club_a,
        club_b=club_b,
        jugs_a_salen=jugs_a_salen,
        jugs_b_salen=jugs_b_salen,
        dinero_a_hacia_b=dinero_a_hacia_b,
        deltas_a=deltas_a,
        deltas_b=deltas_b,
        tipo_operacion=tipo_operacion,
        bloqueos=bloqueos,
        alertas=alertas,
    )

    # Generación de comunicado BBCode
    comunicado_bbcode = generar_comunicado_bbcode(
        club_a=club_a,
        club_b=club_b,
        jugs_a_salen=jugs_a_salen,
        jugs_b_salen=jugs_b_salen,
        dinero_a_hacia_b=dinero_a_hacia_b,
        tipo_operacion=tipo_operacion,
        presupuesto_sim_a=presupuesto_sim_a,
        presupuesto_sim_b=presupuesto_sim_b,
        deltas_a=deltas_a,
        deltas_b=deltas_b,
        clausulas_cesion=clausulas_cesion,
    )

    # Generación de informe exhaustivo de viabilidad para respuesta en el foro
    analisis_bbcode = generar_analisis_bbcode(
        club_a=club_a,
        club_b=club_b,
        jugs_a_salen=jugs_a_salen,
        jugs_b_salen=jugs_b_salen,
        dinero_a_hacia_b=dinero_a_hacia_b,
        tipo_operacion=tipo_operacion,
        deltas_a=deltas_a,
        deltas_b=deltas_b,
        eval_negocio=evaluacion_negocio,
        clausulas_cesion=clausulas_cesion,
    )

    return {
        "viable": viable,
        "bloqueos": bloqueos,
        "alertas": alertas,
        "tipo_operacion": tipo_operacion,
        "dinero_a_hacia_b": dinero_a_hacia_b,
        "clausulas_cesion": clausulas_cesion,
        "club_a": {
            "inicial": club_a,
            "jugadores_salen": jugs_a_salen,
            "metricas_sim": metricas_sim_a,
            "presupuesto_sim": presupuesto_sim_a,
            "deltas": deltas_a,
        },
        "club_b": {
            "inicial": club_b,
            "jugadores_salen": jugs_b_salen,
            "metricas_sim": metricas_sim_b,
            "presupuesto_sim": presupuesto_sim_b,
            "deltas": deltas_b,
        },
        "comunicado_bbcode": comunicado_bbcode,
        "evaluacion_negocio": evaluacion_negocio,
        "analisis_bbcode": analisis_bbcode,
    }


def generar_comunicado_bbcode(
    club_a: dict,
    club_b: dict,
    jugs_a_salen: list[dict],
    jugs_b_salen: list[dict],
    dinero_a_hacia_b: float,
    tipo_operacion: str,
    presupuesto_sim_a: float,
    presupuesto_sim_b: float,
    deltas_a: dict,
    deltas_b: dict,
    clausulas_cesion: dict | None = None,
) -> str:
    """Genera el texto oficial listo para postear en Foroactivo."""
    op_titulos = {
        "traspaso": "TRASPASO OFICIAL",
        "intercambio": "INTERCAMBIO DE JUGADORES",
        "cesion": "CESIÓN TEMPORAL DE JUGADORES",
        "rescision": "SALIDA / RESCISIÓN DE JUGADORES",
    }
    titulo = op_titulos.get(tipo_operacion.lower(), "ACUERDO DE MERCADO")

    lineas = [
        "[b]═════════════════════════════════════════════════════════════[/b]",
        f"[b]📑 {titulo} - LIGA ESMS[/b]",
        "[b]═════════════════════════════════════════════════════════════[/b]",
        "",
        f"[b]Clubes:[/b] {club_a['nombre']} ({club_a['division_nombre']}) ⚔️ {club_b['nombre']} ({club_b['division_nombre']})",
        f"[b]Tipo de Operación:[/b] {tipo_operacion.capitalize()}",
        "",
    ]

    # Cláusulas específicas para cesión
    if tipo_operacion.lower() == "cesion" and clausulas_cesion:
        dur = clausulas_cesion.get("duracion", "temporada_completa")
        dur_texto = "Una Temporada Completa" if dur == "temporada_completa" else "Media Temporada (1 Vuelta)"

        try:
            min_min = int(clausulas_cesion.get("minutos_minimos", 0))
        except (ValueError, TypeError):
            min_min = 0

        desc_les = bool(clausulas_cesion.get("descontar_lesion", False))
        try:
            min_les = int(clausulas_cesion.get("minutos_por_lesion", 60))
        except (ValueError, TypeError):
            min_les = 60

        tipo_c = clausulas_cesion.get("tipo_compra", "ninguna")
        try:
            precio_c = float(clausulas_cesion.get("precio_compra", 0.0))
        except (ValueError, TypeError):
            precio_c = 0.0

        lineas.append("[b]📋 Cláusulas y Condiciones de la Cesión:[/b]")
        lineas.append(f"• [b]Duración:[/b] {dur_texto}")

        if min_min > 0:
            cond_min = f"• [b]Minutos mínimos pactados:[/b] {min_min} minutos"
            if desc_les:
                cond_min += f" (se descuentan {min_les} min por cada partido de lesión en ESMS)"
            lineas.append(cond_min)
        else:
            if desc_les:
                lineas.append(f"• [b]Minutos mínimos:[/b] Sin mínimo fijado (descuento de {min_les} min/partido por lesión)")
            else:
                lineas.append("• [b]Minutos mínimos:[/b] Sin requisito de minutos mínimos")

        if tipo_c == "obligatoria":
            lineas.append(f"• [b]Cláusula de Compra:[/b] OBLIGATORIA por [b]{precio_c:.2f} M€[/b] al término de la cesión")
        elif tipo_c == "opcional":
            lineas.append(f"• [b]Cláusula de Compra:[/b] OPCIONAL por [b]{precio_c:.2f} M€[/b] al término de la cesión")
        else:
            lineas.append("• [b]Cláusula de Compra:[/b] Sin opción de compra (retorno garantizado al club de origen)")

        lineas.append("")

    if jugs_a_salen:
        lineas.append(f"[b]➡️ Jugadores que se incorporan a {club_b['nombre']}:[/b]")
        for j in jugs_a_salen:
            lineas.append(f"• [b]{j['name_clean']}[/b] ({j['pos']}, {j['edad']} años) | Media: {j['media_ppal']} | Pot: {j['potencial']}")
            if j.get("raw_line"):
                lineas.append(f"[code]{j['raw_line']}[/code]")
        lineas.append("")

    if jugs_b_salen:
        lineas.append(f"[b]➡️ Jugadores que se incorporan a {club_a['nombre']}:[/b]")
        for j in jugs_b_salen:
            lineas.append(f"• [b]{j['name_clean']}[/b] ({j['pos']}, {j['edad']} años) | Media: {j['media_ppal']} | Pot: {j['potencial']}")
            if j.get("raw_line"):
                lineas.append(f"[code]{j['raw_line']}[/code]")
        lineas.append("")

    if dinero_a_hacia_b > 0:
        lineas.append(f"[b]💰 Compensación Económica:[/b] {club_a['nombre']} abona [b]{dinero_a_hacia_b:.2f} M€[/b] a {club_b['nombre']}.")
    elif dinero_a_hacia_b < 0:
        lineas.append(f"[b]💰 Compensación Económica:[/b] {club_b['nombre']} abona [b]{abs(dinero_a_hacia_b):.2f} M€[/b] a {club_a['nombre']}.")
    else:
        lineas.append("[b]💰 Compensación Económica:[/b] Sin traspaso de dinero (trueque puro).")

    lineas.extend([
        "",
        "[b]📊 Impacto Presupuestario:[/b]",
        f"- [b]{club_a['nombre']}:[/b] Presupuesto resultante: [b]{presupuesto_sim_a:.2f} M€[/b]",
        f"- [b]{club_b['nombre']}:[/b] Presupuesto resultante: [b]{presupuesto_sim_b:.2f} M€[/b]",
        "",
        "[i]Operación simulada y verificada mediante el Simulador de Negociaciones («Trade Machine») de Visual ESMS.[/i]",
        "[b]═════════════════════════════════════════════════════════════[/b]",
    ])

    return "\n".join(lineas)



# =====================================================================
# ESTIMACIÓN DE VALOR Y EVALUACIÓN DE NEGOCIACIÓN (ANTI-SCAM AUDIT)
# =====================================================================

def estimar_valor_mercado_jugador(j: dict) -> float:
    """
    Estima el valor de mercado de un jugador en M€ basado en potencial,
    media principal, edad y posición.
    """
    pot = j.get("potencial", 0.0)
    media = j.get("media_ppal", 1)
    edad = j.get("edad", 25)

    valor_base = (pot * 0.8) + ((media ** 1.3) * 0.45)

    if edad <= 20:
        factor_edad = 1.35
    elif edad <= 23:
        factor_edad = 1.20
    elif edad <= 27:
        factor_edad = 1.05
    elif edad <= 29:
        factor_edad = 0.95
    elif edad <= 31:
        factor_edad = 0.80
    elif edad <= 33:
        factor_edad = 0.55
    else:
        factor_edad = 0.35

    pos = j.get("pos", "MF")
    factor_pos = 1.05 if pos == "GK" else 1.0

    return max(0.5, round(valor_base * factor_edad * factor_pos, 2))


def evaluar_calidad_negocio(
    club_a: dict,
    club_b: dict,
    jugs_a_salen: list[dict],
    jugs_b_salen: list[dict],
    dinero_a_hacia_b: float,
    deltas_a: dict,
    deltas_b: dict,
    tipo_operacion: str = "traspaso",
    bloqueos: list | None = None,
    alertas: list | None = None
) -> dict:
    """
    Evalúa minuciosamente si una operación es un buen negocio o un mal negocio
    para cada club, detectando ofertas trampa típicas del foro (pérdida deportiva
    pagando dinero, descapitalización de talento joven por veteranos, etc.).
    """
    bloqueos = bloqueos or []
    alertas = alertas or []

    if not jugs_a_salen and not jugs_b_salen and dinero_a_hacia_b == 0:
        return {
            "hay_acuerdo": False,
            "resumen_general": "Configura la operación para analizar el negocio",
            "ganador": "Ninguno",
            "equilibrio_pct_a": 50,
            "equilibrio_pct_b": 50,
            "club_a": {
                "score": 5.0,
                "estado": "neutral",
                "etiqueta": "Sin definir",
                "color": "#64748b",
                "icono": "fa-scale-balanced",
                "badge_class": "badge-secondary",
                "es_mal_negocio": False,
                "recomendacion": "Añade jugadores o compensación económica para analizar la viabilidad.",
                "motivos": ["Añade jugadores o compensación económica para analizar la propuesta."],
                "alertas_trampa": [],
                "valor_entregado": 0.0,
                "valor_recibido": 0.0,
                "balance_patrimonial": 0.0,
            },
            "club_b": {
                "score": 5.0,
                "estado": "neutral",
                "etiqueta": "Sin definir",
                "color": "#64748b",
                "icono": "fa-scale-balanced",
                "badge_class": "badge-secondary",
                "es_mal_negocio": False,
                "recomendacion": "Añade jugadores o compensación económica para analizar la viabilidad.",
                "motivos": ["Añade jugadores o compensación económica para analizar la propuesta."],
                "alertas_trampa": [],
                "valor_entregado": 0.0,
                "valor_recibido": 0.0,
                "balance_patrimonial": 0.0,
            }
        }

    val_entregado_a = sum(estimar_valor_mercado_jugador(j) for j in jugs_a_salen)
    val_recibido_a = sum(estimar_valor_mercado_jugador(j) for j in jugs_b_salen)

    val_entregado_b = val_recibido_a
    val_recibido_b = val_entregado_a

    dinero_neto_a = -dinero_a_hacia_b
    dinero_neto_b = dinero_a_hacia_b

    def _evaluar_club(club, jugs_entrega, jugs_recibe, val_entrega, val_recibe, dinero_neto, deltas, rival_nombre):
        score = 5.0
        motivos = []
        alertas_trampa = []

        d_top16 = deltas["potencial_top16"]
        d_pottot = deltas["potencial_total"]
        d_masa = deltas["masa_salarial"]
        d_edad = deltas["edad_media"]

        # 1. IMPACTO DEPORTIVO TOP 16
        if d_top16 >= 3.0:
            score += 2.8
            motivos.append(f"🔥 Gran salto cualitativo en el Top 16 (+{d_top16:.2f} pts).")
        elif d_top16 >= 1.0:
            score += 1.6
            motivos.append(f"📈 Refuerzo directo del once titular (+{d_top16:.2f} pts Top 16).")
        elif d_top16 > 0.1:
            score += 0.8
            motivos.append(f"✅ Ligera mejora competitiva (+{d_top16:.2f} pts Top 16).")
        elif d_top16 <= -3.0:
            score -= 3.0
            alertas_trampa.append(f"🚨 Pérdida crítica de competitividad: caes {abs(d_top16):.2f} pts en tu Top 16.")
        elif d_top16 <= -1.0:
            score -= 1.8
            alertas_trampa.append(f"⚠️ Empeoras notablemente tu Top 16 ({d_top16:.2f} pts).")
        elif d_top16 < -0.1:
            score -= 0.8
            motivos.append(f"📉 Pequeña pérdida en Top 16 ({d_top16:.2f} pts).")
        else:
            motivos.append("⚖️ Mantienes intacto el nivel de tu Top 16 (0.0 pts).")

        # 2. BALANCE ECONÓMICO Y VALOR DE MERCADO
        total_puesto = val_entrega + (abs(dinero_neto) if dinero_neto < 0 else 0)
        total_obtenido = val_recibe + (dinero_neto if dinero_neto > 0 else 0)
        balance_economico = round(total_obtenido - total_puesto, 2)

        if total_puesto > 0:
            ratio_valor = total_obtenido / total_puesto
        else:
            ratio_valor = 2.0 if total_obtenido > 0 else 1.0

        if ratio_valor >= 1.6:
            score += 2.2
            motivos.append(f"💰 Balance económico muy positivo (+{balance_economico:.2f} M€ de valor neto a favor).")
        elif ratio_valor >= 1.2:
            score += 1.2
            motivos.append(f"💶 Beneficio en valoración patrimonial (+{balance_economico:.2f} M€).")
        elif ratio_valor <= 0.45:
            score -= 2.6
            alertas_trampa.append(f"🚨 Desproporción abusiva: entregas {total_puesto:.2f} M€ en valor y solo recibes {total_obtenido:.2f} M€ (pérdida de {abs(balance_economico):.2f} M€).")
        elif ratio_valor <= 0.75:
            score -= 1.4
            alertas_trampa.append(f"⚠️ Acuerdo deficitario: entregas más valor del que ingresas ({balance_economico:.2f} M€).")
        else:
            motivos.append("⚖️ Valoración de mercado equilibrada y recíproca.")

        # 3. DETECCIÓN DE TRAMPAS: PAGO DE DINERO CON PÉRDIDA DEPORTIVA
        if dinero_neto < 0 and d_top16 < -0.2:
            score -= 1.8
            alertas_trampa.append(f"🚨 OFERTA TRAMPA: Estás pagando {abs(dinero_neto):.2f} M€ a {rival_nombre} y además tu Top 16 empeora ({d_top16:.2f} pts).")

        # 4. FACTOR GENERACIONAL (EDADES Y PROYECCIÓN)
        jovenes_cedidos = [j for j in jugs_entrega if j.get("edad", 30) <= 23 and j.get("potencial", 0) >= 15]
        veteranos_recibidos = [j for j in jugs_recibe if j.get("edad", 20) >= 30]

        if jovenes_cedidos and veteranos_recibidos and d_top16 <= 0.5:
            score -= 1.5
            noms_jov = ", ".join(j["name_clean"] for j in jovenes_cedidos[:2])
            noms_vet = ", ".join(j["name_clean"] for j in veteranos_recibidos[:2])
            alertas_trampa.append(f"🚨 TRAMPA DE EDAD: Te desprendes de talento joven ({noms_jov}) a cambio de veteranos ({noms_vet}) que hipotecan el futuro.")
        elif d_edad <= -1.5:
            score += 0.8
            motivos.append(f"🌱 Rejuvenecimiento inteligente de la plantilla (-{abs(d_edad):.1f} años de media).")
        elif d_edad >= 2.0 and d_top16 < 1.0:
            score -= 0.8
            motivos.append(f"⏳ Envejecimiento de plantilla (+{d_edad:.1f} años de media) sin salto deportivo.")

        # 5. IMPACTO SALARIAL
        if d_masa < -1.5:
            score += 0.8
            motivos.append(f"📉 Excelente alivio de masa salarial (ahorras {abs(d_masa):.2f} M€ semestrales).")
        elif d_masa > 2.0 and d_top16 < 1.0:
            score -= 1.0
            alertas_trampa.append(f"⚠️ Sobrecarga salarial innecesaria (+{d_masa:.2f} M€/semestre) sin mejora sustancial en el Top 16.")

        pres_sim = round(club["presupuesto"] + dinero_neto, 2)
        if pres_sim < 0:
            score -= 3.0
            alertas_trampa.append(f"⛔ RIESGO ECONÓMICO: El club quedaría con saldo negativo ({pres_sim:.2f} M€).")

        score = max(0.5, min(10.0, round(score, 1)))
        es_mal_negocio = len(alertas_trampa) > 0 or score < 4.5

        if score >= 8.5:
            estado = "excelente"
            etiqueta = "¡Excelente Negocio!"
            color = "#10b981"
            icono = "fa-fire"
            badge_class = "badge-success"
            recomendacion = "ACEPTAR ROTUNDAMENTE. Operación de enorme beneficio deportivo y patrimonial."
        elif score >= 7.0:
            estado = "bueno"
            etiqueta = "Buen Negocio"
            color = "#22c55e"
            icono = "fa-circle-check"
            badge_class = "badge-success"
            recomendacion = "ACEPTAR. El acuerdo fortalece al equipo de forma sostenible."
        elif score >= 5.0:
            estado = "equilibrado"
            etiqueta = "Trato Equilibrado"
            color = "#0ea5e9"
            icono = "fa-scale-balanced"
            badge_class = "badge-info"
            recomendacion = "ACEPTABLE. Acuerdo justo para ambas partes. Se puede cerrar o ajustar detalles menores."
        elif score >= 3.5:
            estado = "desfavorable"
            etiqueta = "Negocio Desfavorable"
            color = "#f59e0b"
            icono = "fa-triangle-exclamation"
            badge_class = "badge-warning"
            recomendacion = "RECHAZAR O EXIGIR MÁS. El club asume desventajas. Se aconseja pedir compensación económica adicional."
        else:
            estado = "pesimo"
            etiqueta = "🚨 ¡MAL NEGOCIO / OFERTA TRAMPA!"
            color = "#ef4444"
            icono = "fa-radiation"
            badge_class = "badge-danger"
            recomendacion = "RECHAZAR INMEDIATAMENTE. Oferta perjudicial que descapitaliza al club o beneficia desproporcionadamente al rival."

        todos_los_puntos = alertas_trampa + motivos
        return {
            "score": score,
            "estado": estado,
            "etiqueta": etiqueta,
            "color": color,
            "icono": icono,
            "badge_class": badge_class,
            "es_mal_negocio": es_mal_negocio,
            "alertas_trampa": alertas_trampa,
            "recomendacion": recomendacion,
            "motivos": todos_los_puntos[:4],
            "valor_entregado": round(val_entrega, 2),
            "valor_recibido": round(val_recibe, 2),
            "balance_patrimonial": round(balance_economico, 2),
        }

    eval_a = _evaluar_club(club_a, jugs_a_salen, jugs_b_salen, val_entregado_a, val_recibido_a, dinero_neto_a, deltas_a, club_b["nombre"])
    eval_b = _evaluar_club(club_b, jugs_b_salen, jugs_a_salen, val_entregado_b, val_recibido_b, dinero_neto_b, deltas_b, club_a["nombre"])

    total_score = eval_a["score"] + eval_b["score"]
    if total_score > 0:
        pct_a = int(round((eval_a["score"] / total_score) * 100))
        pct_b = 100 - pct_a
    else:
        pct_a = 50
        pct_b = 50

    if eval_a["score"] > eval_b["score"] + 1.2:
        ganador = club_a["nombre"]
        resumen_gral = f"Operación favorable para {club_a['nombre']}."
    elif eval_b["score"] > eval_a["score"] + 1.2:
        ganador = club_b["nombre"]
        resumen_gral = f"Operación favorable para {club_b['nombre']}."
    else:
        ganador = "Trato Paritario"
        resumen_gral = "Acuerdo equitativo y balanceado para ambos clubes."

    return {
        "hay_acuerdo": True,
        "resumen_general": resumen_gral,
        "ganador": ganador,
        "equilibrio_pct_a": pct_a,
        "equilibrio_pct_b": pct_b,
        "club_a": eval_a,
        "club_b": eval_b
    }


def generar_analisis_bbcode(
    club_a: dict,
    club_b: dict,
    jugs_a_salen: list[dict],
    jugs_b_salen: list[dict],
    dinero_a_hacia_b: float,
    tipo_operacion: str,
    deltas_a: dict,
    deltas_b: dict,
    eval_negocio: dict,
    clausulas_cesion: dict | None = None,
) -> str:
    """
    Genera un informe exhaustivo de viabilidad y calidad de negociación en formato BBCode
    listo para copiar y pegar como respuesta formal en Foroactivo.
    """
    if not eval_negocio or not eval_negocio.get("hay_acuerdo"):
        return "[i]Configura los jugadores y dinero de la operación en el simulador para generar el informe de viabilidad para el foro.[/i]"

    ea = eval_negocio["club_a"]
    eb = eval_negocio["club_b"]

    lineas = [
        "[b]═════════════════════════════════════════════════════════════[/b]",
        "[b]📊 INFORME TÉCNICO DE VIABILIDAD & ANÁLISIS DE NEGOCIACIÓN[/b]",
        "[b]═════════════════════════════════════════════════════════════[/b]",
        "",
        f"[b]Clubes:[/b] {club_a['nombre']} ⚔️ {club_b['nombre']}",
        f"[b]Tipo de Trato:[/b] {tipo_operacion.capitalize()}",
        f"[b]Veredicto Global:[/b] {eval_negocio['resumen_general']} (Beneficio estimado: {club_a['nombre']} {eval_negocio['equilibrio_pct_a']}% vs {eval_negocio['equilibrio_pct_b']}% {club_b['nombre']})",
        "",
        f"[b]⚖️ DICTAMEN PARA {club_a['nombre'].upper()}:[/b] [b]{ea['etiqueta']}[/b] (Calificación: [b]{ea['score']}/10[/b])",
        f"• [b]Impacto Deportivo Top 16:[/b] {deltas_a['potencial_top16']:+.2f} pts | Potencial Total: {deltas_a['potencial_total']:+.2f} pts",
        f"• [b]Balance Económico:[/b] Presupuesto {deltas_a['presupuesto']:+.2f} M€ | Masa salarial {deltas_a['masa_salarial']:+.2f} M€",
        f"• [b]Variación Generacional:[/b] Edad media {deltas_a['edad_media']:+.1f} años",
        f"• [b]Dictamen Técnico:[/b] {ea['recomendacion']}",
    ]

    if ea.get("motivos"):
        lineas.append("[b]• Factores Clave:[/b]")
        for m in ea["motivos"]:
            lineas.append(f"  - {m}")

    lineas.extend([
        "",
        f"[b]⚖️ DICTAMEN PARA {club_b['nombre'].upper()}:[/b] [b]{eb['etiqueta']}[/b] (Calificación: [b]{eb['score']}/10[/b])",
        f"• [b]Impacto Deportivo Top 16:[/b] {deltas_b['potencial_top16']:+.2f} pts | Potencial Total: {deltas_b['potencial_total']:+.2f} pts",
        f"• [b]Balance Económico:[/b] Presupuesto {deltas_b['presupuesto']:+.2f} M€ | Masa salarial {deltas_b['masa_salarial']:+.2f} M€",
        f"• [b]Variación Generacional:[/b] Edad media {deltas_b['edad_media']:+.1f} años",
        f"• [b]Dictamen Técnico:[/b] {eb['recomendacion']}",
    ])

    if eb.get("motivos"):
        lineas.append("[b]• Factores Clave:[/b]")
        for m in eb["motivos"]:
            lineas.append(f"  - {m}")

    lineas.extend([
        "",
        "[b]─────────────────────────────────────────────────────────────[/b]",
        "[b]💬 PROPUESTA DE RESPUESTA FORMAL PARA EL FORO:[/b]",
        "[b]─────────────────────────────────────────────────────────────[/b]",
    ])

    if ea["es_mal_negocio"] or ea["score"] < 5.0:
        motivo_principal = ea['motivos'][0] if ea.get('motivos') else "El balance deportivo no compensa los activos entregados."
        lineas.extend([
            f"[quote=\"Dirección Deportiva de {club_a['nombre']}\"]",
            f"Tras analizar minuciosamente la propuesta mediante el simulador oficial de mercado, lamentamos comunicar que [b]NO podemos aceptar las condiciones actuales[/b].",
            "",
            "Motivos principales:",
            f"1. La operación resulta perjudicial para nuestros intereses deportivos y financieros (Calificación de viabilidad: {ea['score']}/10).",
            f"2. {motivo_principal}",
            "",
            "Estaríamos dispuestos a retomar las conversaciones si se equilibra el acuerdo (ajustando la compensación económica o incluyendo un perfil complementario). ¡Un saludo![/quote]",
        ])
    elif ea["score"] >= 7.0 and eb["score"] >= 5.0:
        lineas.extend([
            f"[quote=\"Dirección Deportiva de {club_a['nombre']}\"]",
            "Confirmamos que [b]ACEPTAMOS las condiciones acordadas[/b].",
            "",
            f"El análisis de viabilidad ratifica que la operación es satisfactoria para ambas entidades ({ea['score']}/10 para {club_a['nombre']} y {eb['score']}/10 para {club_b['nombre']}).",
            "Quedamos a la espera de la validación oficial por parte de la administración. ¡Un placer negociar con vosotros![/quote]",
        ])
    else:
        lineas.extend([
            f"[quote=\"Dirección Deportiva de {club_a['nombre']}\"]",
            f"Hemos evaluado la propuesta. Consideramos que es un acuerdo equilibrado ({ea['score']}/10 vs {eb['score']}/10).",
            "Por nuestra parte vemos viable la operación en estos términos si vosotros dais el visto bueno definitivo.[/quote]",
        ])

    lineas.extend([
        "",
        "[i]Informe de viabilidad y calidad de negociación generado por el Simulador «Trade Machine» de Visual ESMS.[/i]",
        "[b]═════════════════════════════════════════════════════════════[/b]",
    ])

    return "\n".join(lineas)

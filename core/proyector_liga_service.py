"""
Módulo de Simulación y Calculadora de Desenlace de Liga (Run-In & Proyector de Título/Descenso).
Permite proyectar el desenlace de Primera y Segunda División con simulaciones Monte Carlo,
pronosticar partidos restantes en vivo con recálculo de tabla instantáneo, semáforo de
dificultad del calendario (Strength of Schedule) y cortes matemáticos de salvación y título.
"""

from collections import Counter
import math
from pathlib import Path
import random
from core.season_service import season_path
from core.constants import (
    equipos_liga,
    traducir_equipos,
    nombre_a_abreviatura,
    normalizar_nombre_equipo
)
from core.league_service import cargar_clasificacion


def _normalizar_comp_nombre(comp: str) -> str:
    c = (comp or "primera").strip().lower()
    return "Segunda" if "seg" in c or c == "2" else "Primera"


def obtener_clasificacion_actual(competicion: str = "primera") -> list[dict]:
    """
    Carga la clasificación oficial actual de Primera o Segunda División
    y la enriquece con IDs de equipo, escudos, colores y puntos máximos teóricos.
    """
    comp_folder = _normalizar_comp_nombre(competicion)
    comp_dir = season_path("competiciones") / comp_folder
    clasif_file = comp_dir / "clasificacion.txt"

    if not clasif_file.exists():
        return []

    filas = cargar_clasificacion(clasif_file)
    clasificacion = []

    for f in filas:
        if not f or len(f) < 10:
            continue
        puesto = int(f[0])
        nombre_raw = f[1].replace("_", " ")
        eq_id = nombre_a_abreviatura(nombre_raw)
        info_eq = equipos_liga.get(eq_id, {})

        pj = int(f[2])
        pg = int(f[3])
        pe = int(f[4])
        pp = int(f[5])
        gf = int(f[6])
        gc = int(f[7])
        dif = int(f[8])
        puntos = int(f[9])

        # En liga de 16 equipos son 30 jornadas en total
        partidos_totales = 30
        partidos_restantes = max(0, partidos_totales - pj)
        puntos_maximos = puntos + (partidos_restantes * 3)
        promedio_pts = round(puntos / max(1, pj), 2)

        clasificacion.append({
            "posicion": puesto,
            "equipo_id": eq_id,
            "nombre": info_eq.get("nombre") or nombre_raw,
            "escudo": f"/static/escudos/{eq_id}.png",
            "color": info_eq.get("color", "#0f172a"),
            "division": 1 if comp_folder == "Primera" else 2,
            "pj": pj,
            "pg": pg,
            "pe": pe,
            "pp": pp,
            "gf": gf,
            "gc": gc,
            "dif": dif,
            "puntos": puntos,
            "puntos_maximos": puntos_maximos,
            "partidos_restantes": partidos_restantes,
            "promedio_pts": promedio_pts,
        })

    clasificacion.sort(key=lambda x: (-x["puntos"], -x["dif"], -x["gf"], x["nombre"]))
    for i, c in enumerate(clasificacion, 1):
        c["posicion"] = i

    return clasificacion


def obtener_calendario_restante(competicion: str = "primera") -> dict[int, list[dict]]:
    """
    Reconstruye el fixture oficial completo de las jornadas restantes hasta la J30.
    Detecta las jornadas realmente disputadas (por sus actas/crónicas, ignorando agendas
    vacías J{n}.txt) y obtiene los cruces futuros desde J{n}.txt cuando ya están agendados
    o mediante simetría espejo de la primera vuelta (J{n-15}) en caso contrario.
    Calcula además las probabilidades teóricas (1, X, 2) y la predicción IA de cada partido.
    """
    from core.parser.parser_ronda import ParserRonda

    comp_folder = _normalizar_comp_nombre(competicion)
    comp_dir = season_path("competiciones") / comp_folder
    clasif = obtener_clasificacion_actual(competicion)
    mapa_pts = {c["equipo_id"]: c["promedio_pts"] for c in clasif}
    mapa_pos = {c["equipo_id"]: c["posicion"] for c in clasif}
    es_primera = (comp_folder == "Primera")

    # Jornadas realmente jugadas (contienen actas de partido individuales, no solo J{n}.txt)
    jornadas_jugadas = set()
    for item in comp_dir.glob("J*"):
        if item.is_dir() and item.name[1:].isdigit():
            j_idx = int(item.name[1:])
            txts_partidos = [
                f for f in item.glob("*.txt")
                if f.stem.lower() != f"j{j_idx}"
                and "_" in f.stem
                and not f.stem.lower().endswith("_team")
            ]
            if txts_partidos or any(f.suffix.lower() == ".html" for f in item.iterdir()):
                jornadas_jugadas.add(j_idx)

    max_jornada_jugada = (
        max(jornadas_jugadas)
        if jornadas_jugadas
        else max((c["pj"] for c in clasif), default=0)
    )
    jornadas_restantes = {}
    pr = ParserRonda(equipos_liga)

    for j_num in range(max_jornada_jugada + 1, 31):
        parejas = []
        dir_actual = comp_dir / f"J{j_num}"
        if dir_actual.exists() and (dir_actual / f"J{j_num}.txt").exists():
            try:
                ronda = pr.parsear(dir_actual)
                if ronda and ronda.partidos:
                    for p_obj in ronda.partidos:
                        loc_c = getattr(p_obj.local, "codigo", "")
                        vis_c = getattr(p_obj.visitante, "codigo", "")
                        if loc_c and vis_c:
                            parejas.append((loc_c, vis_c))
            except Exception:
                parejas = []

        if not parejas and j_num > 15:
            dir_espejo = comp_dir / f"J{j_num - 15}"
            if dir_espejo.exists():
                for f in dir_espejo.glob("*.txt"):
                    nom = f.stem.lower()
                    if "_" not in nom or nom.endswith("_team"):
                        continue
                    partes = nom.split("_")
                    if len(partes) == 2:
                        parejas.append((partes[1], partes[0]))

        if not parejas:
            continue

        partidos_jornada = []

        for loc_id, vis_id in parejas:

            info_loc = equipos_liga.get(loc_id, {})
            info_vis = equipos_liga.get(vis_id, {})

            nombre_loc = info_loc.get("nombre") or traducir_equipos(loc_id)
            nombre_vis = info_vis.get("nombre") or traducir_equipos(vis_id)

            # Estimar probabilidades del choque basadas en ritmo de puntos y factor campo
            p_loc = mapa_pts.get(loc_id, 1.2) * 1.15  # Ventaja de campo
            p_vis = mapa_pts.get(vis_id, 1.2)

            peso_1 = max(0.5, p_loc * 1.3)
            peso_2 = max(0.4, p_vis * 1.0)
            peso_x = max(0.35, 1.1 - abs(p_loc - p_vis) * 0.25)

            tot_peso = peso_1 + peso_x + peso_2
            prob_1 = round((peso_1 / tot_peso) * 100.0, 1)
            prob_x = round((peso_x / tot_peso) * 100.0, 1)
            prob_2 = round((peso_2 / tot_peso) * 100.0, 1)

            # Ajuste suma 100
            diff = 100.0 - (prob_1 + prob_x + prob_2)
            prob_x = round(prob_x + diff, 1)

            if prob_1 >= prob_x and prob_1 >= prob_2:
                prediccion_ia = "1"
            elif prob_2 >= prob_1 and prob_2 >= prob_x:
                prediccion_ia = "2"
            else:
                prediccion_ia = "X"

            # Clasificación de Duelos Clave (Fase 6)
            pos_loc = mapa_pos.get(loc_id, 8)
            pos_vis = mapa_pos.get(vis_id, 8)
            es_clave = False
            duelo_info = None

            if pos_loc <= 3 and pos_vis <= 3:
                es_clave = True
                duelo_info = {
                    "tipo": "titulo",
                    "label": "🏆 Duelo por el Título",
                    "badge_bg": "#fef3c7",
                    "badge_col": "#b45309",
                    "border_col": "#fde68a",
                }
            elif (es_primera and (pos_loc <= 5 and pos_vis <= 5)) or (not es_primera and (pos_loc <= 3 and pos_vis <= 3)):
                es_clave = True
                duelo_info = {
                    "tipo": "champions",
                    "label": "⭐ Batalla Champions" if es_primera else "🚀 Ascenso Directo",
                    "badge_bg": "#eff6ff",
                    "badge_col": "#1d4ed8",
                    "border_col": "#bfdbfe",
                }
            elif (es_primera and (4 <= pos_loc <= 8 and 4 <= pos_vis <= 8)) or (not es_primera and (3 <= pos_loc <= 7 and 3 <= pos_vis <= 7)):
                es_clave = True
                duelo_info = {
                    "tipo": "europa",
                    "label": "🌍 Pugna Europea" if es_primera else "⚔️ Lucha Playoff",
                    "badge_bg": "#fff7ed",
                    "badge_col": "#c2410c",
                    "border_col": "#fed7aa",
                }
            elif pos_loc >= 12 and pos_vis >= 12:
                es_clave = True
                duelo_info = {
                    "tipo": "descenso",
                    "label": "🔥 Duelo de 6 Pts (Permanencia)",
                    "badge_bg": "#fee2e2",
                    "badge_col": "#b91c1c",
                    "border_col": "#fecaca",
                }
            elif (pos_loc <= 2 and pos_vis >= 14) or (pos_vis <= 2 and pos_loc >= 14):
                es_clave = True
                duelo_info = {
                    "tipo": "trampa",
                    "label": "⚡ Duelo Trampa Líder",
                    "badge_bg": "#f3e8ff",
                    "badge_col": "#6b21a8",
                    "border_col": "#e9d5ff",
                }

            partidos_jornada.append({
                "id_partido": f"{j_num}_{loc_id}_{vis_id}",
                "jornada": j_num,
                "local_id": loc_id,
                "local_nombre": nombre_loc,
                "local_escudo": f"/static/escudos/{loc_id}.png",
                "visitante_id": vis_id,
                "visitante_nombre": nombre_vis,
                "visitante_escudo": f"/static/escudos/{vis_id}.png",
                "probabilidades": {
                    "1": prob_1,
                    "X": prob_x,
                    "2": prob_2,
                },
                "prediccion_ia": prediccion_ia,
                "es_clave": es_clave,
                "duelo_info": duelo_info,
            })

        if partidos_jornada:
            jornadas_restantes[j_num] = partidos_jornada

    return jornadas_restantes


def calcular_dificultad_calendario(clasificacion: list[dict], calendario: dict[int, list[dict]]) -> dict[str, dict]:
    """
    Calcula el Strength of Schedule (SoS) para cada equipo:
    analiza la media de puntos de los rivales que le quedan por enfrentar,
    la proporción de partidos en casa vs fuera y clasifica el calendario.
    """
    mapa_info = {c["equipo_id"]: c for c in clasificacion}
    dificultades = {}

    for c in clasificacion:
        eq_id = c["equipo_id"]
        rivales_restantes = []
        partidos_casa = 0
        partidos_fuera = 0

        for j_num, partidos in calendario.items():
            for p in partidos:
                if p["local_id"] == eq_id:
                    partidos_casa += 1
                    riv_id = p["visitante_id"]
                    if riv_id in mapa_info:
                        rivales_restantes.append({
                            "jornada": j_num,
                            "rival_id": riv_id,
                            "rival_nombre": mapa_info[riv_id]["nombre"],
                            "rival_puntos": mapa_info[riv_id]["puntos"],
                            "rival_posicion": mapa_info[riv_id]["posicion"],
                            "condicion": "CASA",
                        })
                elif p["visitante_id"] == eq_id:
                    partidos_fuera += 1
                    riv_id = p["local_id"]
                    if riv_id in mapa_info:
                        rivales_restantes.append({
                            "jornada": j_num,
                            "rival_id": riv_id,
                            "rival_nombre": mapa_info[riv_id]["nombre"],
                            "rival_puntos": mapa_info[riv_id]["puntos"],
                            "rival_posicion": mapa_info[riv_id]["posicion"],
                            "condicion": "FUERA",
                        })

        if not rivales_restantes:
            dificultades[eq_id] = {
                "media_puntos_rivales": 0.0,
                "media_posicion_rivales": 0.0,
                "partidos_casa": 0,
                "partidos_fuera": 0,
                "nivel_estrellas": 0,
                "etiqueta": "Sin Partidos",
                "color": "#64748b",
                "badge_bg": "#f1f5f9",
                "badge_col": "#475569",
                "total_partidos_restantes": 0,
                "duelos_directos": [],
                "hoja_ruta_partidos": [],
            }
            continue

        media_pts_rivales = round(sum(r["rival_puntos"] for r in rivales_restantes) / len(rivales_restantes), 1)
        media_pos_rivales = round(sum(r["rival_posicion"] for r in rivales_restantes) / len(rivales_restantes), 1)

        # Semáforo de dificultad
        # Rivales con más puntos = mayor exigencia
        if media_pts_rivales >= 28.0:
            nivel = 5
            etiqueta = "Máxima Exigencia"
            color = "#ef4444"
            badge_bg = "#fee2e2"
            badge_col = "#991b1b"
        elif media_pts_rivales >= 25.5:
            nivel = 4
            etiqueta = "Exigente"
            color = "#f97316"
            badge_bg = "#ffedd5"
            badge_col = "#c2410c"
        elif media_pts_rivales >= 23.0:
            nivel = 3
            etiqueta = "Equilibrado"
            color = "#f59e0b"
            badge_bg = "#fef3c7"
            badge_col = "#b45309"
        elif media_pts_rivales >= 20.5:
            nivel = 2
            etiqueta = "Asequible"
            color = "#10b981"
            badge_bg = "#dcfce7"
            badge_col = "#15803d"
        else:
            nivel = 1
            etiqueta = "Muy Favorable"
            color = "#059669"
            badge_bg = "#d1fae5"
            badge_col = "#065f46"

        # Duelos clave directos (rivales a +/- 3 puestos de distancia)
        duelos_directos = [
            r for r in rivales_restantes
            if abs(r["rival_posicion"] - c["posicion"]) <= 3
        ]

        # Clasificar cromáticamente cada rival de la hoja de ruta cronológica
        hoja_ruta_partidos = []
        for r in rivales_restantes:
            riv_pos = r["rival_posicion"]
            if riv_pos <= 4:
                d_color = "#b91c1c"
                d_bg = "#fee2e2"
                d_nivel = "Exigencia Máxima"
            elif riv_pos <= 8:
                d_color = "#c2410c"
                d_bg = "#ffedd5"
                d_nivel = "Exigente"
            elif riv_pos <= 12:
                d_color = "#b45309"
                d_bg = "#fef3c7"
                d_nivel = "Equilibrado"
            else:
                d_color = "#15803d"
                d_bg = "#dcfce7"
                d_nivel = "Asequible"

            hoja_ruta_partidos.append({
                "jornada": r["jornada"],
                "rival_id": r["rival_id"],
                "rival_nombre": r["rival_nombre"],
                "rival_puntos": r["rival_puntos"],
                "rival_posicion": r["rival_posicion"],
                "condicion": r["condicion"],
                "dificultad_color": d_color,
                "dificultad_bg": d_bg,
                "dificultad_nivel": d_nivel,
            })

        dificultades[eq_id] = {
            "media_puntos_rivales": media_pts_rivales,
            "media_posicion_rivales": media_pos_rivales,
            "partidos_casa": partidos_casa,
            "partidos_fuera": partidos_fuera,
            "nivel_estrellas": nivel,
            "etiqueta": etiqueta,
            "color": color,
            "badge_bg": badge_bg,
            "badge_col": badge_col,
            "total_partidos_restantes": len(rivales_restantes),
            "duelos_directos": duelos_directos[:3],
            "hoja_ruta_partidos": hoja_ruta_partidos,
        }

    return dificultades


def calcular_cortes_matematicos(clasificacion: list[dict], competicion: str = "primera") -> dict:
    """
    Calcula los puntos matemáticos exactos requeridos para asegurar el título,
    puestos continentales / ascenso y la permanencia.
    """
    if not clasificacion:
        return {
            "puntos_para_campeon": 0,
            "puntos_para_champions": 0,
            "puntos_para_ascenso": 0,
            "puntos_para_europa": 0,
            "puntos_para_playoff": 0,
            "puntos_para_salvacion": 0,
            "estados_clubes": {},
        }

    comp_folder = _normalizar_comp_nombre(competicion)
    es_primera = (comp_folder == "Primera")

    # 1. Título: nadie puede superar al líder si alcanza más puntos que el máximo del 2º
    pts_max_segundo = clasificacion[1]["puntos_maximos"] if len(clasificacion) > 1 else 0
    puntos_para_campeon = pts_max_segundo + 1

    # 2. Champions / Ascenso directo
    # En 1ª división: puesto 4 (corte 5º)
    # En 2ª división: puesto 2 (corte 3º)
    if es_primera:
        pts_max_fuera_top4 = clasificacion[4]["puntos_maximos"] if len(clasificacion) > 4 else 0
        puntos_para_champions = pts_max_fuera_top4 + 1
        puntos_para_ascenso = 0
    else:
        pts_max_fuera_top2 = clasificacion[2]["puntos_maximos"] if len(clasificacion) > 2 else 0
        puntos_para_ascenso = pts_max_fuera_top2 + 1
        puntos_para_champions = 0

    # 3. Europa / Playoff
    # En 1ª división: puesto 7 (corte 8º)
    # En 2ª división: puesto 6 (corte 7º)
    if es_primera:
        pts_max_fuera_europa = clasificacion[7]["puntos_maximos"] if len(clasificacion) > 7 else 0
        puntos_para_europa = pts_max_fuera_europa + 1
        puntos_para_playoff = 0
    else:
        pts_max_fuera_playoff = clasificacion[6]["puntos_maximos"] if len(clasificacion) > 6 else 0
        puntos_para_playoff = pts_max_fuera_playoff + 1
        puntos_para_europa = 0

    # 4. Salvación Matemática: quedar por encima del puesto 14 (los puestos 14, 15, 16 descienden)
    pts_max_descenso = clasificacion[13]["puntos_maximos"] if len(clasificacion) > 13 else 0
    puntos_para_salvacion = pts_max_descenso + 1

    # Evaluar estado de cada club
    estados_clubes = {}
    for c in clasificacion:
        eq_id = c["equipo_id"]
        pts = c["puntos"]
        max_posible = c["puntos_maximos"]

        # ¿Campeón asegurado?
        if pts >= puntos_para_campeon:
            estado_titulo = "¡CAMPEÓN MATEMÁTICO! 🏆"
        elif max_posible < clasificacion[0]["puntos"]:
            estado_titulo = "Sin opciones matemáticas de título"
        else:
            faltan_titulo = max(0, puntos_para_campeon - pts)
            estado_titulo = f"Necesita {faltan_titulo} pts para título"

        # ¿Salvación asegurada?
        if pts >= puntos_para_salvacion:
            estado_descenso = "Matemáticamente Salvado ✅"
            en_riesgo = False
        elif len(clasificacion) > 13 and max_posible < clasificacion[13]["puntos"]:
            estado_descenso = "¡DESCENDIDO MATEMÁTICO! 🔻"
            en_riesgo = True
        else:
            faltan_salv = max(0, puntos_para_salvacion - pts)
            estado_descenso = f"A {faltan_salv} pts de la permanencia matemática"
            en_riesgo = (c["posicion"] >= 13)

        estados_clubes[eq_id] = {
            "estado_titulo": estado_titulo,
            "estado_descenso": estado_descenso,
            "en_riesgo_descenso": en_riesgo,
        }

    return {
        "puntos_para_campeon": puntos_para_campeon,
        "puntos_para_champions": puntos_para_champions,
        "puntos_para_ascenso": puntos_para_ascenso,
        "puntos_para_europa": puntos_para_europa,
        "puntos_para_playoff": puntos_para_playoff,
        "puntos_para_salvacion": puntos_para_salvacion,
        "estados_clubes": estados_clubes,
    }


def simular_monte_carlo_liga(
    clasificacion_actual: list[dict],
    calendario: dict[int, list[dict]],
    num_simulaciones: int = 1000,
    pronosticos_fijos: dict[str, str] = None,
    competicion: str = "primera"
) -> dict[str, dict]:
    """
    Ejecuta 1.000 simulaciones de la recta final de la temporada.
    Calcula probabilidades de salir campeón, clasificarse a Champions/Europa/Ascenso,
    y descender, así como la posición y puntos finales esperados.
    """
    num_simulaciones = max(100, min(2500, int(num_simulaciones or 1000)))
    pronosticos_fijos = pronosticos_fijos or {}
    comp_folder = _normalizar_comp_nombre(competicion)
    es_primera = (comp_folder == "Primera")

    # Aplanar la lista de partidos restantes
    partidos_lista = []
    for j_num, p_list in calendario.items():
        for p in p_list:
            partidos_lista.append(p)

    # Inicializar contadores por equipo
    stats_equipos = {
        c["equipo_id"]: {
            "victorias_titulo": 0,
            "top4_count": 0,
            "europa_count": 0,
            "descenso_count": 0,
            "suma_posiciones": 0,
            "suma_puntos": 0,
            "historial_puestos": Counter(),
        }
        for c in clasificacion_actual
    }

    # Bucle de 1.000 temporadas
    for _ in range(num_simulaciones):
        # Tabla temporal de la simulación
        tabla_sim = {
            c["equipo_id"]: {
                "id": c["equipo_id"],
                "puntos": c["puntos"],
                "dif": c["dif"],
                "gf": c["gf"],
            }
            for c in clasificacion_actual
        }

        # Simular cada partido restante
        for p in partidos_lista:
            p_id = p["id_partido"]
            loc_id = p["local_id"]
            vis_id = p["visitante_id"]

            if loc_id not in tabla_sim or vis_id not in tabla_sim:
                continue

            # Si el usuario fijó un resultado interactivo (1, X, 2), usarlo
            res = pronosticos_fijos.get(p_id)
            if not res:
                # Muestreo estocástico por probabilidades
                prob_1 = p["probabilidades"]["1"]
                prob_x = p["probabilidades"]["X"]
                r = random.random() * 100.0
                if r < prob_1:
                    res = "1"
                elif r < (prob_1 + prob_x):
                    res = "X"
                else:
                    res = "2"

            if res == "1":
                tabla_sim[loc_id]["puntos"] += 3
                tabla_sim[loc_id]["gf"] += 2
                tabla_sim[loc_id]["dif"] += 1
                tabla_sim[vis_id]["gf"] += 1
                tabla_sim[vis_id]["dif"] -= 1
            elif res == "X":
                tabla_sim[loc_id]["puntos"] += 1
                tabla_sim[vis_id]["puntos"] += 1
                tabla_sim[loc_id]["gf"] += 1
                tabla_sim[vis_id]["gf"] += 1
            else:  # "2"
                tabla_sim[vis_id]["puntos"] += 3
                tabla_sim[vis_id]["gf"] += 2
                tabla_sim[vis_id]["dif"] += 1
                tabla_sim[loc_id]["gf"] += 1
                tabla_sim[loc_id]["dif"] -= 1

        # Ordenar tabla final de la simulación
        ordenados = sorted(
            tabla_sim.values(),
            key=lambda x: (-x["puntos"], -x["dif"], -x["gf"], random.random())
        )

        for pos_final, item in enumerate(ordenados, 1):
            eid = item["id"]
            stats_equipos[eid]["suma_posiciones"] += pos_final
            stats_equipos[eid]["suma_puntos"] += item["puntos"]
            stats_equipos[eid]["historial_puestos"][pos_final] += 1

            if pos_final == 1:
                stats_equipos[eid]["victorias_titulo"] += 1

            # Top 4 (Champions en 1ª / Ascenso directo en 2ª)
            if pos_final <= (4 if es_primera else 2):
                stats_equipos[eid]["top4_count"] += 1

            # Puestos Europeos (Top 7 en 1ª / Playoff Top 6 en 2ª)
            if pos_final <= (7 if es_primera else 6):
                stats_equipos[eid]["europa_count"] += 1

            # Descenso (14, 15, 16)
            if pos_final >= 14:
                stats_equipos[eid]["descenso_count"] += 1

    # Calcular porcentajes finales
    proyecciones = {}
    total_equipos = len(clasificacion_actual)
    for c in clasificacion_actual:
        eid = c["equipo_id"]
        st = stats_equipos[eid]

        pct_campeon = round((st["victorias_titulo"] / num_simulaciones) * 100.0, 1)
        pct_top4 = round((st["top4_count"] / num_simulaciones) * 100.0, 1)
        pct_europa = round((st["europa_count"] / num_simulaciones) * 100.0, 1)
        pct_descenso = round((st["descenso_count"] / num_simulaciones) * 100.0, 1)
        pos_media = round(st["suma_posiciones"] / num_simulaciones, 1)
        pts_proyectados = round(st["suma_puntos"] / num_simulaciones, 1)

        puestos_ocurridos = [p for p, cnt in st["historial_puestos"].items() if cnt > 0]
        mejor_puesto = min(puestos_ocurridos) if puestos_ocurridos else c["posicion"]
        peor_puesto = max(puestos_ocurridos) if puestos_ocurridos else c["posicion"]

        dist_puestos = {
            str(p): round((st["historial_puestos"].get(p, 0) / num_simulaciones) * 100.0, 1)
            for p in range(1, total_equipos + 1)
        }

        proyecciones[eid] = {
            "prob_campeon": pct_campeon,
            "prob_top4": pct_top4,  # O ascenso directo si es 2ª
            "prob_europa": pct_europa,  # O playoff si es 2ª
            "prob_descenso": pct_descenso,
            "posicion_media": pos_media,
            "puntos_proyectados": pts_proyectados,
            "puesto_mas_probable": st["historial_puestos"].most_common(1)[0][0] if st["historial_puestos"] else c["posicion"],
            "mejor_puesto": mejor_puesto,
            "peor_puesto": peor_puesto,
            "distribucion_puestos": dist_puestos,
        }

    return proyecciones


def recalcular_clasificacion_interactiva(
    clasificacion_base: list[dict],
    calendario: dict[int, list[dict]],
    pronosticos: dict[str, str]
) -> list[dict]:
    """
    Recalcula la tabla clasificatoria al vuelo cuando el usuario introduce
    pronósticos interactivos (1, X, 2), mostrando la posición resultante y
    el cambio relativo de puestos respecto a la posición original.
    """
    mapa_sim = {
        c["equipo_id"]: {
            "posicion_original": c["posicion"],
            "equipo_id": c["equipo_id"],
            "nombre": c["nombre"],
            "escudo": c["escudo"],
            "color": c["color"],
            "pj": c["pj"],
            "pg": c["pg"],
            "pe": c["pe"],
            "pp": c["pp"],
            "gf": c["gf"],
            "gc": c["gc"],
            "dif": c["dif"],
            "puntos": c["puntos"],
        }
        for c in clasificacion_base
    }

    # Mapa de partidos
    partidos_dict = {}
    for j_num, p_list in calendario.items():
        for p in p_list:
            partidos_dict[p["id_partido"]] = p

    for pid, res in pronosticos.items():
        if pid not in partidos_dict:
            continue
        p = partidos_dict[pid]
        loc_id = p["local_id"]
        vis_id = p["visitante_id"]

        if loc_id not in mapa_sim or vis_id not in mapa_sim:
            continue

        if res == "1":
            mapa_sim[loc_id]["pj"] += 1
            mapa_sim[loc_id]["pg"] += 1
            mapa_sim[loc_id]["puntos"] += 3
            mapa_sim[loc_id]["gf"] += 2
            mapa_sim[loc_id]["gc"] += 1
            mapa_sim[loc_id]["dif"] += 1

            mapa_sim[vis_id]["pj"] += 1
            mapa_sim[vis_id]["pp"] += 1
            mapa_sim[vis_id]["gf"] += 1
            mapa_sim[vis_id]["gc"] += 2
            mapa_sim[vis_id]["dif"] -= 1

        elif res == "X":
            mapa_sim[loc_id]["pj"] += 1
            mapa_sim[loc_id]["pe"] += 1
            mapa_sim[loc_id]["puntos"] += 1
            mapa_sim[loc_id]["gf"] += 1
            mapa_sim[loc_id]["gc"] += 1

            mapa_sim[vis_id]["pj"] += 1
            mapa_sim[vis_id]["pe"] += 1
            mapa_sim[vis_id]["puntos"] += 1
            mapa_sim[vis_id]["gf"] += 1
            mapa_sim[vis_id]["gc"] += 1

        elif res == "2":
            mapa_sim[vis_id]["pj"] += 1
            mapa_sim[vis_id]["pg"] += 1
            mapa_sim[vis_id]["puntos"] += 3
            mapa_sim[vis_id]["gf"] += 2
            mapa_sim[vis_id]["gc"] += 1
            mapa_sim[vis_id]["dif"] += 1

            mapa_sim[loc_id]["pj"] += 1
            mapa_sim[loc_id]["pp"] += 1
            mapa_sim[loc_id]["gf"] += 1
            mapa_sim[loc_id]["gc"] += 2
            mapa_sim[loc_id]["dif"] -= 1

    # Ordenar y computar variación de puestos
    tabla_ordenada = sorted(
        mapa_sim.values(),
        key=lambda x: (-x["puntos"], -x["dif"], -x["gf"], x["nombre"])
    )

    for nueva_pos, c in enumerate(tabla_ordenada, 1):
        c["posicion"] = nueva_pos
        diff_pos = c["posicion_original"] - nueva_pos  # Positivo = sube puestos
        c["variacion_puestos"] = diff_pos

    return tabla_ordenada


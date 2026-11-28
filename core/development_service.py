from pathlib import Path
import re
import time
from core.season_service import season_path
from core.constants import equipos_liga, traducir_equipos
from core.player_service import cargar_jugadores, foto_jugador, detectar_posicion_por_stats
from core.league_service import potencial_jugador

_CACHE_RADAR_GLOBAL: dict | None = None
_CACHE_RADAR_TS: float = 0.0
_CACHE_RADAR_EXPIRY: float = 300.0  # 5 minutos

_CACHE_CLUB_DEV: dict = {}
_CACHE_CLUB_DEV_EXPIRY: float = 300.0  # 5 minutos


def invalidar_cache_desarrollo():
    """Limpia todas las cachés en memoria del módulo de desarrollo y cantera."""
    global _CACHE_RADAR_GLOBAL, _CACHE_RADAR_TS, _CACHE_CLUB_DEV
    _CACHE_RADAR_GLOBAL = None
    _CACHE_RADAR_TS = 0.0
    _CACHE_CLUB_DEV.clear()



def _limpiar_nombre(nombre: str) -> str:
    if not nombre:
        return ""
    return nombre.replace("_", " ").strip()


def _obtener_archivos_plantilla_ordenados(equipo_id: str) -> list[Path]:
    """
    Retorna todos los archivos de plantilla de un equipo ordenados cronológicamente
    (los más antiguos primero, los más recientes al final).
    """
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return []

    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return []

    def _prioridad_carpeta(p: Path) -> tuple:
        nombre_padre = p.parent.name.lower()
        mtime = p.stat().st_mtime
        if "premercado" in nombre_padre:
            return (0, 0, mtime)
        elif "postmercado" in nombre_padre:
            return (1, 0, mtime)
        elif nombre_padre.startswith("j") and nombre_padre[1:].isdigit():
            return (2, int(nombre_padre[1:]), mtime)
        return (3, 0, mtime)

    archivos.sort(key=_prioridad_carpeta)
    return archivos


def _obtener_archivo_plantilla_reciente(equipo_id: str) -> Path | None:
    archivos = _obtener_archivos_plantilla_ordenados(equipo_id)
    return archivos[-1] if archivos else None


def _obtener_archivo_plantilla_inicial(equipo_id: str) -> Path | None:
    archivos = _obtener_archivos_plantilla_ordenados(equipo_id)
    return archivos[0] if archivos else None


def estimar_minutos_para_subida(puntos_restantes: int, pos: str, stat_clave: str) -> dict:
    """
    Estima los minutos y partidos de titular que necesita un jugador para subir 1 punto de stat.
    En ESMS la ganancia media por partido completo (90 min) de la habilidad principal ronda 25-40 puntos.
    """
    pts_por_partido_titular = 32.0
    pts_por_minuto = pts_por_partido_titular / 90.0

    if puntos_restantes <= 0:
        return {
            "minutos_estimados": 0,
            "partidos_titular": 0,
            "entradas_suplente": 0,
            "texto_estimacion": "¡Listo para subir en el próximo partido!"
        }

    minutos_est = int(round(puntos_restantes / pts_por_minuto))
    partidos_tit = max(1, int(round(puntos_restantes / pts_por_partido_titular)))
    entradas_sub = max(1, int(round(puntos_restantes / (pts_por_minuto * 25))))

    if partidos_tit <= 1:
        texto = "Subirá en su próximo partido como titular (~90 min)"
    elif partidos_tit == 2:
        texto = "Necesita aproximadamente 2 partidos de titular (~180 min)"
    else:
        texto = f"Necesita aproximadamente {partidos_tit} partidos de titular (~{minutos_est} min)"

    return {
        "minutos_estimados": minutos_est,
        "partidos_titular": partidos_tit,
        "entradas_suplente": entradas_sub,
        "texto_estimacion": texto,
    }


def analizar_desarrollo_club(equipo_id: str) -> dict:
    """
    Analiza a fondo el desarrollo de todos los jugadores de un club:
    - Estado de las 4 habilidades (KAb, TAb, PAb, SAb) y proximidad a 1,000.
    - Subidas inminentes (≥ 850 pts).
    - Canteranos y promesas Sub-23.
    - Comparativa contra la plantilla inicial (PreMercado / J1) para detectar subidas de stats ya logradas.
    """
    equipo_id = (equipo_id or "").strip().lower()
    ahora = time.time()
    if equipo_id in _CACHE_CLUB_DEV and (ahora - _CACHE_CLUB_DEV[equipo_id]["ts"]) < _CACHE_CLUB_DEV_EXPIRY:
        return _CACHE_CLUB_DEV[equipo_id]["data"]
    info_club = equipos_liga.get(equipo_id, {})
    nombre_club = info_club.get("nombre") or traducir_equipos(equipo_id)
    escudo_club = f"/static/escudos/{equipo_id}.png"
    division_club = info_club.get("division", 1)
    color_club = info_club.get("color", "#0f172a")

    ruta_act = _obtener_archivo_plantilla_reciente(equipo_id)
    ruta_ini = _obtener_archivo_plantilla_inicial(equipo_id)

    if not ruta_act or not ruta_act.exists():
        return {
            "status": "ok",
            "error": f"No se encontró archivo de plantilla para el equipo {(equipo_id or 'N/A').upper()}.",
            "equipo": {
                "id": equipo_id,
                "nombre": nombre_club or "Sin clubes",
                "escudo": escudo_club if equipo_id else "/static/escudos/default.png",
                "division": division_club,
                "color": color_club,
                "total_jugadores": 0,
            },
            "kpis": {
                "subidas_inminentes": 0,
                "upgrades_conseguidos": 0,
                "jugadores_mejorados": 0,
                "canteranos_sub23": 0,
                "total_minutos_plantilla": 0,
            },
            "joya_cantera": None,
            "subidas_inminentes": [],
            "canteranos_promesa": [],
            "jugadores_mejorados": [],
            "todos_los_jugadores": [],
        }

    filas_act = cargar_jugadores(ruta_act)
    filas_ini = cargar_jugadores(ruta_ini) if ruta_ini and ruta_ini != ruta_act else []

    # Mapa de jugadores iniciales para comparar evolución
    mapa_ini = {}
    for f in filas_ini:
        if f and len(f) >= 27:
            mapa_ini[f[0].lower()] = f

    jugadores_analizados = []
    total_subidas_inminentes = 0
    total_upgrades_logrados = 0
    total_canteranos = 0

    for f in filas_act:
        if not f or len(f) < 27:
            continue

        nom = f[0].strip()
        clean_nom = _limpiar_nombre(nom)
        age = int(f[1]) if str(f[1]).isdigit() else 25
        nat = f[2].upper()
        st = int(f[3]) if str(f[3]).isdigit() else 1
        tk = int(f[4]) if str(f[4]).isdigit() else 1
        ps = int(f[5]) if str(f[5]).isdigit() else 1
        sh = int(f[6]) if str(f[6]).isdigit() else 1
        ag = int(f[7]) if str(f[7]).isdigit() else 0

        kab = int(f[8]) if str(f[8]).lstrip("-").isdigit() else 0
        tab = int(f[9]) if str(f[9]).lstrip("-").isdigit() else 0
        pab = int(f[10]) if str(f[10]).lstrip("-").isdigit() else 0
        sab = int(f[11]) if str(f[11]).lstrip("-").isdigit() else 0

        gam = int(f[12]) if str(f[12]).isdigit() else 0
        sub = int(f[13]) if str(f[13]).isdigit() else 0
        mins = int(f[14]) if str(f[14]).isdigit() else 0

        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        pos = detectar_posicion_por_stats(st, tk, ps, sh)

        # Determinar habilidad principal según demarcación
        if pos == "GK":
            hab_ppal_key = "KAb"
            hab_ppal_val = kab
            stat_ppal_nom = "St"
            stat_ppal_val = st
        elif pos == "DF":
            hab_ppal_key = "TAb"
            hab_ppal_val = tab
            stat_ppal_nom = "Tk"
            stat_ppal_val = tk
        elif pos in ("DM", "MF", "AM"):
            hab_ppal_key = "PAb"
            hab_ppal_val = pab
            stat_ppal_nom = "Ps"
            stat_ppal_val = ps
        else: # FW
            hab_ppal_key = "SAb"
            hab_ppal_val = sab
            stat_ppal_nom = "Sh"
            stat_ppal_val = sh

        # Evaluar la habilidad más cercana a 1,000 puntos
        habilidades = [
            {"key": "KAb", "stat": "St", "val": kab, "stat_val": st, "es_ppal": (hab_ppal_key == "KAb")},
            {"key": "TAb", "stat": "Tk", "val": tab, "stat_val": tk, "es_ppal": (hab_ppal_key == "TAb")},
            {"key": "PAb", "stat": "Ps", "val": pab, "stat_val": ps, "es_ppal": (hab_ppal_key == "PAb")},
            {"key": "SAb", "stat": "Sh", "val": sab, "stat_val": sh, "es_ppal": (hab_ppal_key == "SAb")},
        ]

        # La más cercana a 1000
        habilidad_max = max(habilidades, key=lambda h: h["val"])
        puntos_max = max(0, habilidad_max["val"])
        puntos_restantes = max(0, 1000 - puntos_max)
        porcentaje_progreso = min(100.0, round((puntos_max / 1000.0) * 100, 1))

        # Nivel de alerta
        if puntos_restantes <= 150 or puntos_max >= 850:
            alerta = "INMINENTE"
            alerta_color = "#ef4444" # Rojo / Fuego
            alerta_label = "🚨 Subida Inminente"
            total_subidas_inminentes += 1
        elif puntos_restantes <= 350 or puntos_max >= 650:
            alerta = "AVANZADA"
            alerta_color = "#f59e0b" # Ámbar
            alerta_label = "⚡ Fase Avanzada"
        else:
            alerta = "EN_PROGRESO"
            alerta_color = "#3b82f6" # Azul
            alerta_label = "📈 En Progresión"

        # Estimación de minutos necesarios
        estimacion = estimar_minutos_para_subida(puntos_restantes, pos, habilidad_max["stat"])

        # Cantera / Jóvenes promesas
        es_sub21 = age <= 21
        es_sub23 = age <= 23
        if es_sub23:
            total_canteranos += 1

        # Comparar contra estado inicial de temporada
        f_ini = mapa_ini.get(nom.lower())
        upgrades_conseguidos = []
        delta_kab = 0
        delta_tab = 0
        delta_pab = 0
        delta_sab = 0

        if f_ini:
            st_ini = int(f_ini[3]) if str(f_ini[3]).isdigit() else 1
            tk_ini = int(f_ini[4]) if str(f_ini[4]).isdigit() else 1
            ps_ini = int(f_ini[5]) if str(f_ini[5]).isdigit() else 1
            sh_ini = int(f_ini[6]) if str(f_ini[6]).isdigit() else 1

            if st > st_ini: upgrades_conseguidos.append({"stat": "St", "ini": st_ini, "act": st, "diff": st - st_ini})
            if tk > tk_ini: upgrades_conseguidos.append({"stat": "Tk", "ini": tk_ini, "act": tk, "diff": tk - tk_ini})
            if ps > ps_ini: upgrades_conseguidos.append({"stat": "Ps", "ini": ps_ini, "act": ps, "diff": ps - ps_ini})
            if sh > sh_ini: upgrades_conseguidos.append({"stat": "Sh", "ini": sh_ini, "act": sh, "diff": sh - sh_ini})

            delta_kab = kab - (int(f_ini[8]) if str(f_ini[8]).lstrip("-").isdigit() else 0)
            delta_tab = tab - (int(f_ini[9]) if str(f_ini[9]).lstrip("-").isdigit() else 0)
            delta_pab = pab - (int(f_ini[10]) if str(f_ini[10]).lstrip("-").isdigit() else 0)
            delta_sab = sab - (int(f_ini[11]) if str(f_ini[11]).lstrip("-").isdigit() else 0)

        if upgrades_conseguidos:
            total_upgrades_logrados += len(upgrades_conseguidos)

        # Puntuación de prioridad de minutos para el mánager
        prioridad_score = puntos_max * 1.0
        if es_sub23: prioridad_score += 150.0
        if es_sub21: prioridad_score += 100.0
        if puntos_restantes <= 150: prioridad_score += 300.0

        jugadores_analizados.append({
            "nombre": nom,
            "nombre_clean": clean_nom,
            "foto": foto_jugador(nom),
            "edad": age,
            "nacionalidad": nat,
            "posicion": pos,
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "ag": ag,
            "potencial": pot,
            "minutos": mins,
            "partidos_titular": gam,
            "partidos_suplente": sub,
            "kab": kab,
            "tab": tab,
            "pab": pab,
            "sab": sab,
            "habilidades": habilidades,
            "habilidad_objetivo": habilidad_max,
            "puntos_acumulados": puntos_max,
            "puntos_restantes": puntos_restantes,
            "porcentaje_progreso": porcentaje_progreso,
            "alerta": alerta,
            "alerta_color": alerta_color,
            "alerta_label": alerta_label,
            "es_inminente": (alerta == "INMINENTE"),
            "es_sub21": es_sub21,
            "es_sub23": es_sub23,
            "estimacion": estimacion,
            "upgrades_conseguidos": upgrades_conseguidos,
            "delta_habilidades": {
                "kab": delta_kab,
                "tab": delta_tab,
                "pab": delta_pab,
                "sab": delta_sab,
                "total_ganados": max(0, delta_kab) + max(0, delta_tab) + max(0, delta_pab) + max(0, delta_sab)
            },
            "prioridad_score": prioridad_score,
        })

    # Ordenar por proximidad a la subida (los más cercanos a 1,000 primero)
    jugadores_analizados.sort(key=lambda j: (-j["puntos_acumulados"], j["edad"]))

    # Extraer subgrupos
    subidas_inminentes = [j for j in jugadores_analizados if j["es_inminente"]]
    canteranos_promesa = [j for j in jugadores_analizados if j["es_sub23"]]
    canteranos_promesa.sort(key=lambda j: (-j["prioridad_score"], j["edad"]))
    joya_cantera = canteranos_promesa[0] if canteranos_promesa else None

    ya_mejorados = [j for j in jugadores_analizados if j["upgrades_conseguidos"]]

    resultado = {
        "status": "ok",
        "equipo": {
            "id": equipo_id,
            "nombre": nombre_club,
            "escudo": escudo_club,
            "division": division_club,
            "color": color_club,
            "total_jugadores": len(jugadores_analizados),
        },
        "kpis": {
            "subidas_inminentes": len(subidas_inminentes),
            "upgrades_conseguidos": total_upgrades_logrados,
            "jugadores_mejorados": len(ya_mejorados),
            "canteranos_sub23": total_canteranos,
            "total_minutos_plantilla": sum(j["minutos"] for j in jugadores_analizados),
        },
        "joya_cantera": joya_cantera,
        "subidas_inminentes": subidas_inminentes,
        "canteranos_promesa": canteranos_promesa,
        "jugadores_mejorados": ya_mejorados,
        "todos_los_jugadores": jugadores_analizados,
    }
    _CACHE_CLUB_DEV[equipo_id] = {"data": resultado, "ts": ahora}
    return resultado


def analizar_radar_global_liga() -> dict:
    """
    Rastrea las plantillas de todos los equipos de 1ª y 2ª división para encontrar:
    - Top 10 Subidas Inminentes en toda la liga (oportunidades de mercado).
    - Top 10 Perlas Sub-21 con mayor proyección.
    - Top 10 Jugadores con mayor ganancia neta de puntos esta temporada.
    """
    global _CACHE_RADAR_GLOBAL, _CACHE_RADAR_TS
    ahora = time.time()
    if _CACHE_RADAR_GLOBAL is not None and (ahora - _CACHE_RADAR_TS) < _CACHE_RADAR_EXPIRY:
        return _CACHE_RADAR_GLOBAL

    todos_inminentes = []
    todos_sub21 = []
    todos_ganancia = []

    clubes_validos = [
        k for k, v in equipos_liga.items()
        if k != "lib" and v.get("division") in (1, 2)
    ]

    for eq_id in clubes_validos:
        try:
            datos = analizar_desarrollo_club(eq_id)
            if datos.get("status") != "ok":
                continue

            eq_info = datos["equipo"]
            for j in datos["todos_los_jugadores"]:
                j_summary = {
                    "nombre": j["nombre"],
                    "nombre_clean": j["nombre_clean"],
                    "foto": j["foto"],
                    "edad": j["edad"],
                    "posicion": j["posicion"],
                    "equipo_id": eq_id,
                    "equipo_nombre": eq_info["nombre"],
                    "equipo_escudo": eq_info["escudo"],
                    "equipo_division": eq_info["division"],
                    "stat_objetivo": j["habilidad_objetivo"]["stat"],
                    "stat_actual": j["habilidad_objetivo"]["stat_val"],
                    "stat_proyectado": j["habilidad_objetivo"]["stat_val"] + 1,
                    "puntos_acumulados": j["puntos_acumulados"],
                    "puntos_restantes": j["puntos_restantes"],
                    "porcentaje_progreso": j["porcentaje_progreso"],
                    "estimacion_texto": j["estimacion"]["texto_estimacion"],
                    "es_inminente": j["es_inminente"],
                    "es_sub21": j["es_sub21"],
                    "total_ganados": j["delta_habilidades"]["total_ganados"],
                    "upgrades_conseguidos": j["upgrades_conseguidos"],
                    "prioridad_score": j["prioridad_score"],
                }

                if j["es_inminente"]:
                    todos_inminentes.append(j_summary)

                if j["es_sub21"]:
                    todos_sub21.append(j_summary)

                if j_summary["total_ganados"] > 100:
                    todos_ganancia.append(j_summary)

        except Exception as e:
            continue

    # Ordenar rankings
    todos_inminentes.sort(key=lambda x: (x["puntos_restantes"], -x["stat_actual"]))
    todos_sub21.sort(key=lambda x: (-x["puntos_acumulados"], x["edad"]))
    todos_ganancia.sort(key=lambda x: -x["total_ganados"])

    resultado = {
        "status": "ok",
        "top_subidas_inminentes": todos_inminentes[:12],
        "top_perlas_sub21": todos_sub21[:12],
        "top_mayores_progresiones": todos_ganancia[:12],
        "total_inminentes_liga": len(todos_inminentes),
    }
    _CACHE_RADAR_GLOBAL = resultado
    _CACHE_RADAR_TS = ahora
    return resultado


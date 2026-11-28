import json
import os
from pathlib import Path
from datetime import datetime
from flask import has_request_context, session
from core.constants import equipos_liga, traducir_equipos

ROOT_DIR = Path(__file__).resolve().parent.parent
SEASONS_FILE = ROOT_DIR / "seasons_data.json"

# Divisiones base vacías en estado inicial (los clubes se crean desde /admin/equipos o con la demo ficticia)
DEFAULT_T3_DIVISIONS: dict[str, int] = {}

COMPETICIONES_SUBCARPETAS = [
    "Liga",
    "Primera",
    "Segunda",
    "Rey",
    "Supercopa",
    "Federacion",
    "Regional",
    "Partidos",
]


def _default_seasons_data() -> dict:
    return {
        "temporada_por_defecto": "T1",
        "temporadas": [
            {
                "id": "T1",
                "numero": 1,
                "nombre": "Temporada 1",
                "subtitulo": "Temporada Inicial",
                "carpeta": ".",
                "estado": "En Curso",
                "fecha_creacion": datetime.now().strftime("%Y-%m-%d"),
                "divisiones": {},
            }
        ],
        "palmares_historico": [],
        "ascensos_historico": [],
    }


def load_seasons_data() -> dict:
    if not SEASONS_FILE.exists():
        data = _default_seasons_data()
        save_seasons_data(data)
        return data
    try:
        with open(SEASONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "temporadas" not in data or not data["temporadas"]:
            data = _default_seasons_data()
            save_seasons_data(data)
        return data
    except Exception:
        data = _default_seasons_data()
        save_seasons_data(data)
        return data


def save_seasons_data(data: dict) -> None:
    with open(SEASONS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_temporadas_disponibles() -> list[dict]:
    data = load_seasons_data()
    return sorted(data.get("temporadas", []), key=lambda t: t.get("numero", 0), reverse=True)


def get_active_season_id() -> str:
    data = load_seasons_data()
    valid_ids = {t["id"] for t in data.get("temporadas", [])}
    if has_request_context():
        sid = session.get("temporada_activa")
        if sid and sid in valid_ids:
            return sid
    default_id = data.get("temporada_por_defecto", "T3")
    if default_id in valid_ids:
        return default_id
    return data["temporadas"][-1]["id"]


def get_season_info(season_id: str | None = None) -> dict:
    data = load_seasons_data()
    sid = season_id or get_active_season_id()
    for t in data.get("temporadas", []):
        if t["id"].upper() == sid.upper():
            return t
    return data["temporadas"][-1]


def get_season_root(season_id: str | None = None) -> Path:
    info = get_season_info(season_id)
    carpeta = info.get("carpeta", ".")
    if not carpeta or carpeta == ".":
        return ROOT_DIR
    return ROOT_DIR / carpeta


def season_path(rel_path: str | Path, season_id: str | None = None) -> Path:
    root = get_season_root(season_id)
    rel = Path(rel_path)
    if rel.is_absolute():
        return rel
    # Evitar duplicar el prefijo si ya viene incluido
    info = get_season_info(season_id)
    carpeta = info.get("carpeta", ".")
    if carpeta != "." and rel.parts and rel.parts[0].lower() == Path(carpeta).name.lower():
        return ROOT_DIR / rel
    return root / rel


def sync_equipos_liga(season_id: str | None = None) -> dict:
    info = get_season_info(season_id)
    divs = info.get("divisiones", DEFAULT_T3_DIVISIONS)
    for cod, div in divs.items():
        if cod in equipos_liga and cod != "lib":
            equipos_liga[cod]["division"] = int(div)
    return equipos_liga


def obtener_metricas_temporada(season_info: dict) -> dict:
    sid = season_info["id"]
    root = get_season_root(sid)
    comp_dir = root / "competiciones"
    pres_dir = root / "presupuestos"

    # Jornadas en Liga
    dir_liga = comp_dir / "Liga"
    jornadas_liga = []
    if dir_liga.exists():
        jornadas_liga = [
            d.name for d in dir_liga.iterdir()
            if d.is_dir() and d.name.startswith("J") and d.name[1:].isdigit()
        ]
    jornadas_liga.sort(key=lambda x: int(x[1:]))

    # Partidos / actas jugadas
    total_actas = 0
    if comp_dir.exists():
        for f in comp_dir.rglob("*.txt"):
            if "_" in f.stem and f.parent.name.lower() not in ("premercado", "postmercado"):
                total_actas += 1

    # Presupuestos sincronizados
    pres_count = 0
    if pres_dir.exists():
        pres_count = sum(1 for f in pres_dir.glob("*.txt") if f.is_file() and f.stat().st_size > 20)

    return {
        "id": sid,
        "numero": season_info.get("numero", 3),
        "nombre": season_info.get("nombre", sid),
        "subtitulo": season_info.get("subtitulo", "Temporada Oficial Visual ESMS"),
        "carpeta": season_info.get("carpeta", "."),
        "estado": season_info.get("estado", "En Curso"),
        "fecha_creacion": season_info.get("fecha_creacion", "2026"),
        "jornadas_plantillas": len(jornadas_liga),
        "ultima_jornada": jornadas_liga[-1] if jornadas_liga else "Sin iniciar",
        "total_actas": total_actas,
        "presupuestos_sincronizados": pres_count,
    }


def _nombre_club(cod: str | None) -> str:
    if not cod:
        return "-"
    return equipos_liga.get(cod, {}).get("nombre") or traducir_equipos(cod)


def build_palmares_view_data(tabla_primera=None, tabla_segunda=None) -> dict:
    data = load_seasons_data()
    palmares_list = sorted(data.get("palmares_historico", []), key=lambda x: x.get("numero", 0))

    comp_meta = [
        {"key": "primera", "nombre": "Primera División", "cat": "Máxima Categoría", "icono_trofeo": "/static/trofeos/primera.png", "url": "/primera", "color": "#f59e0b", "emoji": "👑"},
        {"key": "segunda", "nombre": "Segunda División", "cat": "Categoría de Plata", "icono_trofeo": "/static/trofeos/liga.png", "url": "/segunda", "color": "#0284c7", "emoji": "🥈"},
        {"key": "rey", "nombre": "Copa del Rey", "cat": "Torneo del KO", "icono_trofeo": "/static/trofeos/rey.png", "url": "/coparey", "color": "#d97706", "emoji": "🏆"},
        {"key": "supercopa", "nombre": "Supercopa Visual ESMS", "cat": "Supercopa Oficial", "icono_trofeo": "/static/trofeos/supercopa.png", "url": "/supercopa", "color": "#4f46e5", "emoji": "⚡"},
        {"key": "federacion", "nombre": "Copa Federación", "cat": "Liguilla + KO", "icono_trofeo": "/static/trofeos/federacion.png", "url": "/federacion", "color": "#0d9488", "emoji": "🛡️"},
        {"key": "regional", "nombre": "Copa Regional", "cat": "Torneo Regional KO", "icono_trofeo": "/static/trofeos/regional.png", "url": "/regional", "color": "#ea580c", "emoji": "🚩"},
    ]

    # 1. Campeones vigentes y Rey de Copas por competición
    vitrina = []
    for cm in comp_meta:
        k = cm["key"]
        vigente_cod = None
        vigente_temp = None
        conteo_clubes = {}
        for temp in palmares_list:
            ganador = (temp.get("campeones") or {}).get(k)
            if ganador:
                vigente_cod = ganador
                vigente_temp = temp["nombre"]
                conteo_clubes[ganador] = conteo_clubes.get(ganador, 0) + 1

        if conteo_clubes:
            max_c = max(conteo_clubes.values())
            lideres_c = [c.upper() for c, v in conteo_clubes.items() if v == max_c]
            rey_copas_str = f"{' / '.join(lideres_c[:3])} ({max_c})"
        else:
            rey_copas_str = "En Juego"

        vitrina.append({
            **cm,
            "vigente_id": vigente_cod,
            "vigente_nombre": _nombre_club(vigente_cod) if vigente_cod else "En Disputa",
            "vigente_escudo": f"/static/escudos/{vigente_cod}.png" if vigente_cod else cm["icono_trofeo"],
            "vigente_temporada": f"Campeón {vigente_temp}" if vigente_temp else "Edición en Curso",
            "rey_copas": rey_copas_str,
        })

    # 2. Medallero histórico por clubes
    medallero_map = {}
    total_titulos_entregados = 0
    for temp in palmares_list:
        t_num = temp.get("numero")
        camps = temp.get("campeones") or {}
        for cm in comp_meta:
            k = cm["key"]
            cod = camps.get(k)
            if not cod:
                continue
            total_titulos_entregados += 1
            if cod not in medallero_map:
                medallero_map[cod] = {
                    "id": cod,
                    "nombre": _nombre_club(cod),
                    "escudo": f"/static/escudos/{cod}.png",
                    "primera": 0,
                    "rey": 0,
                    "supercopa": 0,
                    "federacion": 0,
                    "segunda": 0,
                    "regional": 0,
                    "total": 0,
                    "conquistas": [],
                }
            medallero_map[cod][k] += 1
            medallero_map[cod]["total"] += 1
            medallero_map[cod]["conquistas"].append(f"{cm['emoji']} {cm['nombre']} (T{t_num})")

    medallero = sorted(
        medallero_map.values(),
        key=lambda x: (
            -x["total"],
            -x["primera"],
            -x["rey"],
            -x["supercopa"],
            -x["federacion"],
            -x["segunda"],
            -x["regional"],
            x["nombre"],
        ),
    )

    for idx, item in enumerate(medallero, 1):
        item["pos"] = idx

    # Líderes del medallero para KPI
    if medallero:
        max_tot = medallero[0]["total"]
        top_clubs = [m["id"].upper() for m in medallero if m["total"] == max_tot]
        lider_medallero_str = f"{' y '.join(top_clubs[:2])} ({max_tot} 🏆)"
    else:
        lider_medallero_str = "-"

    # Enriquecer filas cronológicas
    cronologico = []
    for temp in palmares_list:
        camps = temp.get("campeones") or {}
        camps_enriq = {}
        ganados_count = 0
        for cm in comp_meta:
            k = cm["key"]
            cod = camps.get(k)
            if cod:
                ganados_count += 1
                camps_enriq[k] = {
                    "id": cod,
                    "nombre": _nombre_club(cod),
                    "escudo": f"/static/escudos/{cod}.png",
                }
            else:
                camps_enriq[k] = None
        cronologico.append({
            "numero": temp.get("numero"),
            "nombre": temp.get("nombre"),
            "etiqueta": temp.get("etiqueta", ""),
            "estado": temp.get("estado", "Finalizada"),
            "campeones": camps_enriq,
            "ganados_count": ganados_count,
        })

    temporada_en_curso = cronologico[-1] if cronologico else None

    return {
        "vitrina": vitrina,
        "cronologico": cronologico,
        "galeria": list(reversed(cronologico)),
        "medallero": medallero,
        "total_titulos": total_titulos_entregados,
        "total_clubes_campeones": len(medallero),
        "lider_medallero_str": lider_medallero_str,
        "temporada_actual_nombre": temporada_en_curso["nombre"] if temporada_en_curso else "Temporada 3",
        "temporadas_registradas_str": " • ".join(f"T{c['numero']}" for c in cronologico),
    }


def build_ascensos_view_data() -> dict:
    data = load_seasons_data()
    historial_raw = sorted(data.get("ascensos_historico", []), key=lambda x: x.get("numero", 0), reverse=True)

    historial = []
    balance_map = {}
    total_relevos = 0

    # Procesar en orden cronológico (T1 -> T2 -> T3...) para armar el historial detallado por club
    for item in sorted(data.get("ascensos_historico", []), key=lambda x: x.get("numero", 0)):
        t_num = item.get("numero")
        for up in item.get("ascendidos", []):
            cid = up["id"]
            total_relevos += 1
            if cid not in balance_map:
                balance_map[cid] = {"id": cid, "ascensos": 0, "descensos": 0, "eventos": []}
            balance_map[cid]["ascensos"] += 1
            es_camp = "Campeón" in up.get("metodo", "")
            balance_map[cid]["eventos"].append(
                f"{'Campeón 2ª y ' if es_camp else ''}Ascenso en T{t_num} ↑"
            )
        for down in item.get("descendidos", []):
            cid = down["id"]
            total_relevos += 1
            if cid not in balance_map:
                balance_map[cid] = {"id": cid, "ascensos": 0, "descensos": 0, "eventos": []}
            balance_map[cid]["descensos"] += 1
            balance_map[cid]["eventos"].append(f"Descenso en T{t_num} ↓")

    for item in historial_raw:
        asc_enriq = []
        for up in item.get("ascendidos", []):
            cid = up["id"]
            asc_enriq.append({
                "id": cid,
                "nombre": _nombre_club(cid),
                "escudo": f"/static/escudos/{cid}.png",
                "metodo": up.get("metodo", "Ascenso a 1ª Div"),
                "tipo": up.get("tipo", "dir"),
            })
        desc_enriq = []
        for down in item.get("descendidos", []):
            cid = down["id"]
            desc_enriq.append({
                "id": cid,
                "nombre": _nombre_club(cid),
                "escudo": f"/static/escudos/{cid}.png",
                "metodo": down.get("metodo", "Descenso a 2ª Div"),
                "tipo": down.get("tipo", "dir"),
            })
        historial.append({
            "numero": item.get("numero"),
            "nombre": item.get("nombre"),
            "titulo": item.get("titulo", f"Relevo Oficial al Término de la {item.get('nombre')}"),
            "subtitulo": item.get("subtitulo", ""),
            "color_badge": item.get("color_badge", "#fbbf24"),
            "ascendidos": asc_enriq,
            "descendidos": desc_enriq,
        })

    balance_clubes = []
    for cid, b in balance_map.items():
        div_actual = equipos_liga.get(cid, {}).get("division", 1)
        tot = b["ascensos"] + b["descensos"]
        balance_clubes.append({
            "id": cid,
            "nombre": _nombre_club(cid),
            "escudo": f"/static/escudos/{cid}.png",
            "division_actual": div_actual,
            "ascensos": b["ascensos"],
            "descensos": b["descensos"],
            "total": tot,
            "detalle": " • ".join(b["eventos"]),
        })

    balance_clubes.sort(key=lambda x: (-x["total"], -x["ascensos"], x["nombre"]))

    temporadas_hist_str = " y ".join(f"T{h['numero']}" for h in reversed(historial)) if historial else "Histórico"

    return {
        "historial": historial,
        "balance_clubes": balance_clubes,
        "total_relevos": total_relevos,
        "total_clubes_implicados": len(balance_clubes),
        "temporadas_hist_str": temporadas_hist_str,
    }


def detectar_propuesta_cierre_temporada(season_id: str | None = None) -> dict:
    """
    Analiza la temporada actual para proponer automáticamente los campeones
    y los 3 ascensos / 3 descensos en el asistente de creación de nueva temporada.
    """
    from core.league_service import calcular_clasificacion_desde_jornadas
    from core.parser.parser_competicion import ParserCompeticion

    s_info = get_season_info(season_id)
    sid = s_info["id"]
    s_num = s_info["numero"]
    root = get_season_root(sid)

    # Sincronizar divisiones de esa temporada temporalmente para calcular
    divs = s_info.get("divisiones", DEFAULT_T3_DIVISIONS)
    equipos_temp = {
        cod: {**info, "division": int(divs.get(cod, info.get("division", 1)))}
        for cod, info in equipos_liga.items()
    }

    tabla_p1 = calcular_clasificacion_desde_jornadas(
        division=1,
        base_dirs=[root / "competiciones/Primera", root / "competiciones/Liga"],
    )
    tabla_p2 = calcular_clasificacion_desde_jornadas(
        division=2,
        base_dirs=[root / "competiciones/Segunda", root / "competiciones/Liga"],
    )

    # Buscar campeones ya registrados en palmares_historico para esta temporada
    data = load_seasons_data()
    palmares_actual = {}
    for p in data.get("palmares_historico", []):
        if p.get("numero") == s_num:
            palmares_actual = dict(p.get("campeones") or {})
            break

    def _detectar_ganador_copa(carpeta_copa: str):
        parser = ParserCompeticion(equipos_temp)
        ruta_c = root / "competiciones" / carpeta_copa
        if not ruta_c.exists():
            return None
        try:
            comp = parser.parsear(str(ruta_c))
            for r in comp.rondas:
                if r.nombre.lower() == "final" and r.partidos:
                    m = r.partidos[0]
                    if m.goles_local is not None and m.goles_visitante is not None:
                        if m.goles_local > m.goles_visitante:
                            return getattr(m.local, "codigo", None)
                        elif m.goles_visitante > m.goles_local:
                            return getattr(m.visitante, "codigo", None)
        except Exception:
            pass
        return None

    propuesta_campeones = {
        "primera": palmares_actual.get("primera") or (tabla_p1[0]["id"] if tabla_p1 and tabla_p1[0]["pj"] > 0 else "rma"),
        "segunda": palmares_actual.get("segunda") or (tabla_p2[0]["id"] if tabla_p2 and tabla_p2[0]["pj"] > 0 else "alm"),
        "rey": palmares_actual.get("rey") or _detectar_ganador_copa("Rey") or "fcb",
        "supercopa": palmares_actual.get("supercopa") or _detectar_ganador_copa("Supercopa") or "alm",
        "federacion": palmares_actual.get("federacion") or _detectar_ganador_copa("Federacion") or "alm",
        "regional": palmares_actual.get("regional") or _detectar_ganador_copa("Regional") or "elc",
    }

    ascendidos_prop = [x["id"] for x in tabla_p2[:3]] if len(tabla_p2) >= 3 else ["alm", "elc", "dep"]
    descendidos_prop = [tabla_p1[15]["id"], tabla_p1[14]["id"], tabla_p1[13]["id"]] if len(tabla_p1) >= 16 else ["vll", "ala", "gir"]

    clubes_div1 = sorted(
        [{"id": c, "nombre": info["nombre"]} for c, info in equipos_temp.items() if info.get("division") == 1],
        key=lambda x: x["nombre"]
    )
    clubes_div2 = sorted(
        [{"id": c, "nombre": info["nombre"]} for c, info in equipos_temp.items() if info.get("division") == 2],
        key=lambda x: x["nombre"]
    )
    todos_clubes = sorted(
        [{"id": c, "nombre": info["nombre"], "division": info.get("division")} for c, info in equipos_temp.items() if c != "lib" and info.get("division") in (1, 2)],
        key=lambda x: x["nombre"]
    )

    return {
        "temporada_actual": s_info,
        "siguiente_numero": s_num + 1,
        "siguiente_id": f"T{s_num + 1}",
        "siguiente_nombre": f"Temporada {s_num + 1}",
        "siguiente_carpeta": f"Temporada {s_num + 1}",
        "campeones": propuesta_campeones,
        "ascendidos": ascendidos_prop,
        "descendidos": descendidos_prop,
        "clubes_div1": clubes_div1,
        "clubes_div2": clubes_div2,
        "todos_clubes": todos_clubes,
        "tabla_primera": tabla_p1,
        "tabla_segunda": tabla_p2,
    }


def crear_nueva_temporada(
    campeones_cierre: dict,
    ascendidos_ids: list[str],
    descendidos_ids: list[str],
    activar_inmediatamente: bool = True,
) -> dict:
    """
    Crea la nueva temporada (ej. Temporada 4):
    1. Crea la carpeta 'Temporada X' en la raíz con todas las subcarpetas de competiciones y presupuestos 100% en blanco.
    2. Registra los campeones de la temporada que termina en el Palmarés Histórico y abre la nueva temporada en disputa.
    3. Registra los 3 ascensos y 3 descensos en el Historial de Ascensos y actualiza las divisiones (1ª y 2ª) para la nueva temporada.
    """
    data = load_seasons_data()
    temporadas = sorted(data.get("temporadas", []), key=lambda t: t.get("numero", 0))
    ultima = temporadas[-1]
    num_actual = int(ultima["numero"])
    nuevo_num = num_actual + 1
    nuevo_id = f"T{nuevo_num}"
    nuevo_nombre = f"Temporada {nuevo_num}"
    nueva_carpeta_nombre = f"Temporada {nuevo_num}"

    # Validar que no haya duplicados en ascensos/descensos
    asc_clean = []
    for c in ascendidos_ids:
        c = (c or "").strip().lower()
        if c and c in equipos_liga and c not in asc_clean:
            asc_clean.append(c)
    desc_clean = []
    for c in descendidos_ids:
        c = (c or "").strip().lower()
        if c and c in equipos_liga and c not in desc_clean and c not in asc_clean:
            desc_clean.append(c)

    if len(asc_clean) != 3 or len(desc_clean) != 3:
        raise ValueError("Debes seleccionar exactamente 3 clubes distintos que ascienden y 3 clubes distintos que descienden.")

    # 1. Crear estructura física de carpetas en blanco para la nueva temporada
    nueva_ruta = ROOT_DIR / nueva_carpeta_nombre
    for sub in COMPETICIONES_SUBCARPETAS:
        (nueva_ruta / "competiciones" / sub).mkdir(parents=True, exist_ok=True)
    (nueva_ruta / "presupuestos").mkdir(parents=True, exist_ok=True)

    # 2. Calcular las nuevas divisiones para la Temporada N+1
    divs_anteriores = dict(ultima.get("divisiones", DEFAULT_T3_DIVISIONS))
    nuevas_divs = dict(divs_anteriores)
    for cid in asc_clean:
        nuevas_divs[cid] = 1
    for cid in desc_clean:
        nuevas_divs[cid] = 2

    # Guardar también un archivo de referencia dentro de la carpeta de la nueva temporada
    with open(nueva_ruta / "season_config.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "id": nuevo_id,
                "numero": nuevo_num,
                "nombre": nuevo_nombre,
                "divisiones": nuevas_divs,
                "creada_en": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )

    # 3. Actualizar estado de temporadas
    for t in data["temporadas"]:
        if t["numero"] == num_actual:
            t["estado"] = "Finalizada"

    nueva_temp_obj = {
        "id": nuevo_id,
        "numero": nuevo_num,
        "nombre": nuevo_nombre,
        "subtitulo": f"Temporada Oficial • Ecosistema Visual ESMS ({nuevo_nombre})",
        "carpeta": nueva_carpeta_nombre,
        "estado": "En Curso",
        "fecha_creacion": datetime.now().strftime("%Y-%m-%d"),
        "divisiones": nuevas_divs,
    }
    data["temporadas"].append(nueva_temp_obj)
    if activar_inmediatamente:
        data["temporada_por_defecto"] = nuevo_id

    # 4. Actualizar Palmarés Histórico
    camps_limpios = {}
    for k in ("primera", "segunda", "rey", "supercopa", "federacion", "regional"):
        val = (campeones_cierre.get(k) or "").strip().lower()
        camps_limpios[k] = val if (val and val in equipos_liga) else None

    encontrado_palmares = False
    for p in data.get("palmares_historico", []):
        if p.get("numero") == num_actual:
            p["estado"] = "Finalizada"
            p["etiqueta"] = "Edición Finalizada"
            p["campeones"] = camps_limpios
            encontrado_palmares = True
            break

    if not encontrado_palmares:
        data.setdefault("palmares_historico", []).append({
            "numero": num_actual,
            "nombre": f"Temporada {num_actual}",
            "etiqueta": "Edición Finalizada",
            "estado": "Finalizada",
            "campeones": camps_limpios,
        })

    # Añadir la nueva temporada en disputa al palmarés si no existe
    if not any(p.get("numero") == nuevo_num for p in data.get("palmares_historico", [])):
        data["palmares_historico"].append({
            "numero": nuevo_num,
            "nombre": nuevo_nombre,
            "etiqueta": "Curso Actual en Juego",
            "estado": "En Curso",
            "campeones": {
                "primera": None,
                "segunda": None,
                "rey": None,
                "supercopa": None,
                "federacion": None,
                "regional": None,
            },
        })

    # 5. Actualizar Historial de Ascensos y Descensos
    asc_items = [
        {"id": asc_clean[0], "metodo": "Campeón 2ª Div", "tipo": "champ"},
        {"id": asc_clean[1], "metodo": "Ascenso Directo (2º)", "tipo": "dir"},
        {"id": asc_clean[2], "metodo": "Ascenso Playoff", "tipo": "po"},
    ]
    desc_items = [
        {"id": desc_clean[0], "metodo": "Descenso a 2ª Div", "tipo": "dir"},
        {"id": desc_clean[1], "metodo": "Descenso a 2ª Div", "tipo": "dir"},
        {"id": desc_clean[2], "metodo": "Descenso Playout", "tipo": "po"},
    ]

    colores_ciclo = ["#fbbf24", "#34d399", "#a78bfa", "#f43f5e", "#38bdf8"]
    color_b = colores_ciclo[num_actual % len(colores_ciclo)]

    nuevo_relevo = {
        "numero": num_actual,
        "nombre": f"Temporada {num_actual}",
        "titulo": f"Relevo Oficial al Término de la Temporada {num_actual}",
        "subtitulo": f"Efectivo para la configuración de categorías de la {nuevo_nombre}",
        "color_badge": color_b,
        "ascendidos": asc_items,
        "descendidos": desc_items,
    }

    reemplazado = False
    for idx, a in enumerate(data.get("ascensos_historico", [])):
        if a.get("numero") == num_actual:
            data["ascensos_historico"][idx] = nuevo_relevo
            reemplazado = True
            break
    if not reemplazado:
        data.setdefault("ascensos_historico", []).append(nuevo_relevo)

    save_seasons_data(data)
    return nueva_temp_obj


def actualizar_palmares_temporada(numero: int, campeones: dict, estado: str | None = None) -> dict:
    """Actualiza los campeones de una temporada específica en el Palmarés Histórico."""
    data = load_seasons_data()
    camps_limpios = {}
    for k in ("primera", "segunda", "rey", "supercopa", "federacion", "regional"):
        val = (campeones.get(k) or "").strip().lower()
        camps_limpios[k] = val if (val and val in equipos_liga) else None

    for p in data.get("palmares_historico", []):
        if int(p.get("numero", 0)) == int(numero):
            p["campeones"] = camps_limpios
            if estado in ("En Curso", "Finalizada"):
                p["estado"] = estado
                p["etiqueta"] = "Curso Actual en Juego" if estado == "En Curso" else "Edición Finalizada"
            save_seasons_data(data)
            return p

    nuevo_p = {
        "numero": int(numero),
        "nombre": f"Temporada {numero}",
        "etiqueta": "Curso Actual en Juego" if estado == "En Curso" else "Edición Finalizada",
        "estado": estado or "Finalizada",
        "campeones": camps_limpios,
    }
    data.setdefault("palmares_historico", []).append(nuevo_p)
    save_seasons_data(data)
    return nuevo_p


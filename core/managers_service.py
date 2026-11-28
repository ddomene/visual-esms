import re
import unicodedata
from pathlib import Path
from typing import Any

from core.constants import equipos_liga
from core.parser_reporte.parser_reporte import ParserReporte
from core.season_service import season_path


_MESES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
_MANAGERS_LIBRES = {"", "-", "libre", "sin manager", "sin entrenador", "n/a", "none", "null"}

_ESTILOS_TACTICOS = {
    "N": "Normal (Equilibrada)",
    "A": "Ofensiva (Attacking)",
    "D": "Defensiva (Cerrojo)",
    "C": "Contraataque (Counter)",
    "L": "Juego Directo (Long Ball)",
    "P": "Posesión y Toque (Passing)",
    "E": "Estilo Europeo (European)",
    "T": "Sanción / Indebida",
}


def _parsear_tactica_esms(tactica_raw: str | None) -> tuple[str, str, str]:
    texto = (tactica_raw or "").strip()
    if not texto:
        return "Sin datos", "N", _ESTILOS_TACTICOS["N"]
    partes = texto.split()
    if len(partes) >= 2 and len(partes[-1]) == 1 and partes[-1].isalpha():
        esquema = " ".join(partes[:-1]).strip()
        codigo_est = partes[-1].upper()
    else:
        m = re.match(r"^([0-9\-]+)\s*([A-Za-z])?$", texto)
        if m:
            esquema = m.group(1)
            codigo_est = (m.group(2) or "N").upper()
        else:
            esquema = texto
            codigo_est = "N"
    return esquema, codigo_est, _ESTILOS_TACTICOS.get(codigo_est, f"Estilo {codigo_est}")


def _init_split_bucket() -> dict[str, Any]:
    return {"pj": 0, "v": 0, "e": 0, "d": 0, "gf": 0, "gc": 0, "pts": 0}


def _close_split_bucket(b: dict[str, Any]) -> dict[str, Any]:
    pj = b["pj"]
    b["ppg"] = round(b["pts"] / pj, 2) if pj else 0.0
    b["winrate"] = round(b["v"] / pj * 100, 1) if pj else 0.0
    b["pct_v"] = b["winrate"]
    b["pct_e"] = round(b["e"] / pj * 100, 1) if pj else 0.0
    b["pct_d"] = round(max(0.0, 100.0 - b["pct_v"] - b["pct_e"]), 1) if pj else 0.0
    b["dg"] = b["gf"] - b["gc"]
    return b


def _normalizar_manager(nombre: str | None) -> str | None:
    nombre = (nombre or "").strip()
    if nombre.casefold() in _MANAGERS_LIBRES:
        return None
    return nombre.casefold()


def _fecha_orden(fecha: str) -> tuple[int, int]:
    fecha_normalizada = unicodedata.normalize("NFD", fecha.casefold())
    fecha_normalizada = "".join(c for c in fecha_normalizada if unicodedata.category(c) != "Mn")
    match = re.search(r"\b(\d{1,2})\s+de\s+([a-z]+)", fecha_normalizada)
    if not match:
        return 13, 32
    mes = _MESES.get(match.group(2), 13)
    return mes, int(match.group(1))


def _ordenar_fechas_temporada(partidos: list[dict[str, Any]]) -> None:
    primeras_jornadas = [
        partido["fecha_orden"]
        for partido in partidos
        if re.fullmatch(r"j0*1", partido["ronda"], re.IGNORECASE)
        and partido["fecha_orden"][0] <= 12
    ]
    inicio = min(primeras_jornadas) if primeras_jornadas else None
    for partido in partidos:
        mes_dia = partido["fecha_orden"]
        if mes_dia[0] > 12:
            partido["fecha_orden"] = (2, *mes_dia)
        elif inicio and mes_dia < inicio:
            partido["fecha_orden"] = (1, *mes_dia)
        else:
            partido["fecha_orden"] = (0, *mes_dia)


def resumir_managers(
    partidos: list[dict[str, Any]],
    equipos: dict[str, dict[str, Any]],
    divisiones: dict[str, int] | None = None,
    division: str = "todas",
) -> dict[str, Any]:
    divisiones = divisiones or {}
    division = str(division or "todas")
    equipos_seleccionados = {
        codigo: info
        for codigo, info in equipos.items()
        if codigo.lower() != "lib"
        and (division == "todas" or int(divisiones.get(codigo, info.get("division", 0)) or 0) == int(division))
    }

    clubes = {
        codigo: {
            "id": codigo,
            "nombre": info.get("nombre", codigo.upper()),
            "color": info.get("color", "#64748b"),
            "division": int(divisiones.get(codigo, info.get("division", 0)) or 0),
            "manager_id": None,
            "manager": None,
            "manager_conocido": False,
            "partidos": 0,
            "victorias": 0,
            "empates": 0,
            "derrotas": 0,
            "goles_favor": 0,
            "goles_contra": 0,
            "puntos": 0,
            "cambios_manager": 0,
            "ultima_fecha": "",
            "ultima_competicion": "",
        }
        for codigo, info in equipos_seleccionados.items()
    }
    gestores: dict[str, dict[str, Any]] = {}
    apariciones_por_club: dict[str, list[dict[str, Any]]] = {codigo: [] for codigo in clubes}
    duelos_raw: list[dict[str, Any]] = []
    partidos_jugados = 0

    for partido in partidos:
        codigo_local = partido["local"].lower()
        codigo_visitante = partido["visitante"].lower()
        equipos_partido = [
            (
                codigo_local,
                partido.get("manager_local"),
                int(partido["goles_local"]),
                int(partido["goles_visitante"]),
                "local",
                codigo_visitante,
                partido.get("tactica_local", ""),
                partido.get("stats_local") or {},
            ),
            (
                codigo_visitante,
                partido.get("manager_visitante"),
                int(partido["goles_visitante"]),
                int(partido["goles_local"]),
                "visitante",
                codigo_local,
                partido.get("tactica_visitante", ""),
                partido.get("stats_visitante") or {},
            ),
        ]
        equipos_partido = [item for item in equipos_partido if item[0] in clubes]
        if not equipos_partido:
            continue

        mgr_loc_id = _normalizar_manager(partido.get("manager_local"))
        mgr_vis_id = _normalizar_manager(partido.get("manager_visitante"))
        if mgr_loc_id and mgr_vis_id and mgr_loc_id != mgr_vis_id:
            st_l = partido.get("stats_local") or {}
            st_v = partido.get("stats_visitante") or {}
            duelos_raw.append({
                "fecha_orden": partido.get("fecha_orden", (13, 32)),
                "orden": partido.get("orden", ""),
                "fecha": partido.get("fecha", ""),
                "competicion": partido.get("competicion", ""),
                "ronda": partido.get("ronda", ""),
                "local_club_id": codigo_local,
                "local_club": equipos.get(codigo_local, {}).get("nombre", codigo_local.upper()),
                "visitante_club_id": codigo_visitante,
                "visitante_club": equipos.get(codigo_visitante, {}).get("nombre", codigo_visitante.upper()),
                "manager_local_id": mgr_loc_id,
                "manager_local": (partido.get("manager_local") or "").strip(),
                "manager_visitante_id": mgr_vis_id,
                "manager_visitante": (partido.get("manager_visitante") or "").strip(),
                "goles_local": int(partido["goles_local"]),
                "goles_visitante": int(partido["goles_visitante"]),
                "tactica_local": (partido.get("tactica_local") or "").strip() or "Estándar",
                "tactica_visitante": (partido.get("tactica_visitante") or "").strip() or "Estándar",
                "posesion_local": int(st_l.get("posesion", 0) or 0),
                "posesion_visitante": int(st_v.get("posesion", 0) or 0),
                "ocasiones_local": int(st_l.get("ocasiones", 0) or 0),
                "ocasiones_visitante": int(st_v.get("ocasiones", 0) or 0),
            })

        partidos_jugados += 1
        for codigo, manager_raw, gf, gc, condicion, rival_cod, tactica_raw, stats_eq in equipos_partido:
            manager_id = _normalizar_manager(manager_raw)
            club = clubes[codigo]
            club["partidos"] += 1
            club["goles_favor"] += gf
            club["goles_contra"] += gc
            club["manager_conocido"] = True
            if gf > gc:
                resultado, puntos, letra_res = "victorias", 3, "V"
            elif gf == gc:
                resultado, puntos, letra_res = "empates", 1, "E"
            else:
                resultado, puntos, letra_res = "derrotas", 0, "D"
            apariciones_por_club[codigo].append({
                "manager_id": manager_id,
                "manager": (manager_raw or "").strip() if manager_id else None,
                "fecha": partido.get("fecha", ""),
                "fecha_orden": partido.get("fecha_orden", (13, 32)),
                "competicion": partido.get("competicion", ""),
                "ronda": partido.get("ronda", ""),
                "orden": partido.get("orden", ""),
                "resultado": letra_res,
            })

            club[resultado] += 1
            club["puntos"] += puntos

            if manager_id:
                manager = gestores.setdefault(manager_id, {
                    "id": manager_id,
                    "nombre": (manager_raw or "").strip(),
                    "partidos": 0,
                    "victorias": 0,
                    "empates": 0,
                    "derrotas": 0,
                    "goles_favor": 0,
                    "goles_contra": 0,
                    "puntos": 0,
                    "porterias_cero": 0,
                    "partidos_marcando": 0,
                    "equipos": set(),
                    "por_equipo": {},
                    "historial_resultados": [],
                    "_tacticas_estilos": {},
                    "_tacticas_formaciones": {},
                    "_stats_acum": {
                        "n": 0,
                        "posesion": 0,
                        "ocasiones": 0,
                        "disparos": 0,
                        "puerta": 0,
                        "pases_clave": 0,
                        "corners": 0,
                        "amarillas": 0,
                        "rojas": 0,
                    },
                    "_splits": {
                        "local": _init_split_bucket(),
                        "visitante": _init_split_bucket(),
                        "liga": _init_split_bucket(),
                        "copas": _init_split_bucket(),
                    },
                    "_partidos_detalle": [],
                })
                manager["partidos"] += 1
                manager[resultado] += 1
                manager["goles_favor"] += gf
                manager["goles_contra"] += gc
                manager["puntos"] += puntos
                if gc == 0:
                    manager["porterias_cero"] += 1
                if gf > 0:
                    manager["partidos_marcando"] += 1
                manager["equipos"].add(codigo)
                manager["historial_resultados"].append((
                    partido.get("fecha_orden", (13, 32)),
                    partido.get("orden", ""),
                    letra_res,
                ))
                equipo_stats = manager["por_equipo"].setdefault(codigo, {
                    "partidos": 0,
                    "victorias": 0,
                    "empates": 0,
                    "derrotas": 0,
                    "puntos": 0,
                })
                equipo_stats["partidos"] += 1
                equipo_stats[resultado] += 1
                equipo_stats["puntos"] += puntos

                # Registro de ADN Táctico (formación + estilo ESMS)
                esquema_str, cod_estilo, nombre_estilo = _parsear_tactica_esms(tactica_raw)
                if tactica_raw:
                    est_entry = manager["_tacticas_estilos"].setdefault(cod_estilo, {
                        "codigo": cod_estilo,
                        "nombre": nombre_estilo,
                        "usos": 0,
                        "puntos": 0,
                        "victorias": 0,
                        "empates": 0,
                        "derrotas": 0,
                    })
                    est_entry["usos"] += 1
                    est_entry["puntos"] += puntos
                    est_entry[resultado] += 1

                    if esquema_str and esquema_str != "Sin datos":
                        form_entry = manager["_tacticas_formaciones"].setdefault(esquema_str, {
                            "esquema": esquema_str,
                            "usos": 0,
                            "puntos": 0,
                            "victorias": 0,
                            "empates": 0,
                            "derrotas": 0,
                        })
                        form_entry["usos"] += 1
                        form_entry["puntos"] += puntos
                        form_entry[resultado] += 1

                # Estadísticas avanzadas de partido
                if stats_eq:
                    acum = manager["_stats_acum"]
                    acum["n"] += 1
                    acum["posesion"] += int(stats_eq.get("posesion", 0) or 0)
                    acum["ocasiones"] += int(stats_eq.get("ocasiones", 0) or 0)
                    acum["disparos"] += int(stats_eq.get("disparos", 0) or 0)
                    acum["puerta"] += int(stats_eq.get("puerta", 0) or 0)
                    acum["pases_clave"] += int(stats_eq.get("pases_clave", 0) or 0)
                    acum["corners"] += int(stats_eq.get("corners", 0) or 0)
                    acum["amarillas"] += int(stats_eq.get("amarillas", 0) or 0)
                    acum["rojas"] += int(stats_eq.get("rojas", 0) or 0)

                # Splits contextuales (Local/Visitante y Liga/Copas)
                comp_str = (partido.get("competicion") or "").lower()
                es_copa = any(k in comp_str for k in ("copa", "federacion", "supercopa", "eliminatoria", "final"))
                for split_key in (condicion, "copas" if es_copa else "liga"):
                    bucket = manager["_splits"][split_key]
                    bucket["pj"] += 1
                    bucket["gf"] += gf
                    bucket["gc"] += gc
                    bucket["pts"] += puntos
                    if letra_res == "V":
                        bucket["v"] += 1
                    elif letra_res == "E":
                        bucket["e"] += 1
                    else:
                        bucket["d"] += 1

                rival_nombre = equipos.get(rival_cod, {}).get("nombre", rival_cod.upper())
                manager["_partidos_detalle"].append({
                    "fecha_orden": partido.get("fecha_orden", (13, 32)),
                    "orden": partido.get("orden", ""),
                    "fecha": partido.get("fecha", ""),
                    "competicion": partido.get("competicion", ""),
                    "ronda": partido.get("ronda", ""),
                    "condicion": "Local" if condicion == "local" else "Visitante",
                    "club_id": codigo,
                    "club_nombre": club["nombre"],
                    "rival_id": rival_cod,
                    "rival_nombre": rival_nombre,
                    "gf": gf,
                    "gc": gc,
                    "resultado": letra_res,
                    "tactica": (tactica_raw or "").strip() or "Estándar",
                    "posesion": int(stats_eq.get("posesion", 0) or 0),
                    "ocasiones": int(stats_eq.get("ocasiones", 0) or 0),
                    "puerta": int(stats_eq.get("puerta", 0) or 0),
                })

    cambios = []
    retornos_por_club: set[str] = set()
    for codigo, apariciones in apariciones_por_club.items():
        apariciones.sort(key=lambda a: (a["fecha_orden"], a["orden"]))
        club = clubes[codigo]

        etapas = []
        for ap in apariciones:
            if not etapas or etapas[-1]["manager_id"] != ap["manager_id"]:
                etapas.append({
                    "manager_id": ap["manager_id"],
                    "manager": ap["manager"],
                    "apariciones": [ap],
                    "pj": 0,
                    "v": 0,
                    "e": 0,
                    "d": 0,
                    "pts": 0,
                })
            else:
                etapas[-1]["apariciones"].append(ap)
            st = etapas[-1]
            st["pj"] += 1
            res_ap = ap["resultado"]
            if res_ap == "V":
                st["v"] += 1
                st["pts"] += 3
            elif res_ap == "E":
                st["e"] += 1
                st["pts"] += 1
            else:
                st["d"] += 1
        for st in etapas:
            st["ppg"] = round(st["pts"] / st["pj"], 2) if st["pj"] else 0.0

        if apariciones:
            ultima_aparicion = apariciones[-1]
            club["manager_id"] = ultima_aparicion["manager_id"]
            club["manager"] = ultima_aparicion["manager"]
            club["ultima_fecha"] = ultima_aparicion["fecha"]
            club["ultima_competicion"] = ultima_aparicion["competicion"]
            club["ultima_ronda"] = ultima_aparicion["ronda"]
            club["racha"] = [a["resultado"] for a in apariciones[-5:]]
            ult_etapa = etapas[-1]
            club["etapa_actual"] = {
                "pj": ult_etapa["pj"],
                "v": ult_etapa["v"],
                "e": ult_etapa["e"],
                "d": ult_etapa["d"],
                "pts": ult_etapa["pts"],
                "ppg": ult_etapa["ppg"],
            }
        else:
            club["racha"] = []
            club["ultima_ronda"] = ""
            club["etapa_actual"] = {"pj": 0, "v": 0, "e": 0, "d": 0, "pts": 0, "ppg": 0.0}

        for etapa_ant, etapa_act in zip(etapas, etapas[1:]):
            actual = etapa_act["apariciones"][0]
            club["cambios_manager"] += 1
            if etapa_ant["manager_id"] is None and etapa_act["manager_id"] is not None:
                tipo = "retorno"
                retornos_por_club.add(codigo)
            elif etapa_act["manager_id"] is None:
                tipo = "vacante"
            else:
                tipo = "cambio"
            cambios.append({
                "tipo": tipo,
                "fecha": actual["fecha"],
                "fecha_orden": actual["fecha_orden"],
                "club_id": codigo,
                "club": club["nombre"],
                "club_color": club["color"],
                "manager_anterior": etapa_ant["manager"],
                "manager_anterior_id": etapa_ant["manager_id"],
                "manager_nuevo": etapa_act["manager"],
                "manager_nuevo_id": etapa_act["manager_id"],
                "competicion": actual["competicion"],
                "ronda": actual["ronda"],
                "orden": actual["orden"],
                "antes": {
                    "pj": etapa_ant["pj"],
                    "v": etapa_ant["v"],
                    "e": etapa_ant["e"],
                    "d": etapa_ant["d"],
                    "pts": etapa_ant["pts"],
                    "ppg": etapa_ant["ppg"],
                },
                "despues": {
                    "pj": etapa_act["pj"],
                    "v": etapa_act["v"],
                    "e": etapa_act["e"],
                    "d": etapa_act["d"],
                    "pts": etapa_act["pts"],
                    "ppg": etapa_act["ppg"],
                },
                "delta_ppg": round(etapa_act["ppg"] - etapa_ant["ppg"], 2),
            })

    clubes_lista = []
    for club in clubes.values():
        pj_c = club["partidos"]
        club["puntos_partido"] = round(club["puntos"] / pj_c, 2) if pj_c else 0
        club["porcentaje_victorias"] = round(club["victorias"] / pj_c * 100, 1) if pj_c else 0
        club["pct_v"] = round(club["victorias"] / pj_c * 100, 1) if pj_c else 0
        club["pct_e"] = round(club["empates"] / pj_c * 100, 1) if pj_c else 0
        club["pct_d"] = round(100.0 - club["pct_v"] - club["pct_e"], 1) if pj_c else 0
        club["diferencia_goles"] = club["goles_favor"] - club["goles_contra"]
        club["libre"] = club["manager_conocido"] and club["manager_id"] is None

        racha_c = club.get("racha", [])
        pj_r = len(racha_c)
        pts_r = sum(3 if r == "V" else (1 if r == "E" else 0) for r in racha_c)
        ppg_r = round(pts_r / pj_r, 2) if pj_r else 0.0
        victorias_seg = 0
        for r in reversed(racha_c):
            if r == "V":
                victorias_seg += 1
            else:
                break
        sin_ganar_seg = 0
        for r in reversed(racha_c):
            if r != "V":
                sin_ganar_seg += 1
            else:
                break

        if club["libre"]:
            estado_banquillo = "vacante"
            estado_label = "Vacante"
        elif victorias_seg >= 3 or (pj_r >= 4 and ppg_r >= 2.2) or (pj_r >= 3 and pts_r >= 7 and racha_c[-1] == "V"):
            estado_banquillo = "en_racha"
            estado_label = "En Racha"
        elif sin_ganar_seg >= 3 or (pj_r >= 3 and ppg_r < 1.0):
            estado_banquillo = "bajo_presion"
            estado_label = "Bajo Presión"
        else:
            estado_banquillo = "estable"
            estado_label = "Estable"

        club["estado_banquillo"] = estado_banquillo
        club["estado_label"] = estado_label
        club["pts_racha"] = pts_r
        club["ppg_racha"] = ppg_r
        club["victorias_seguidas"] = victorias_seg
        club["sin_ganar_seguidos"] = sin_ganar_seg
        clubes_lista.append(club)
    clubes_lista.sort(key=lambda club: (club["libre"], club["division"], club["nombre"]))

    ranking = []
    for manager in gestores.values():
        partidos_manager = manager["partidos"]
        manager["puntos_partido"] = round(manager["puntos"] / partidos_manager, 2)
        manager["porcentaje_victorias"] = round(manager["victorias"] / partidos_manager * 100, 1)
        manager["pct_v"] = manager["porcentaje_victorias"]
        manager["pct_e"] = round(manager["empates"] / partidos_manager * 100, 1)
        manager["pct_d"] = round(max(0.0, 100.0 - manager["pct_v"] - manager["pct_e"]), 1)
        manager["diferencia_goles"] = manager["goles_favor"] - manager["goles_contra"]
        manager["equipos"] = sorted(manager["equipos"], key=lambda codigo: clubes[codigo]["nombre"])
        manager["nombres_equipos"] = [clubes[codigo]["nombre"] for codigo in manager["equipos"]]
        manager["total_equipos"] = len(manager["equipos"])

        hist = sorted(manager.pop("historial_resultados", []), key=lambda item: (item[0], item[1]))
        manager["racha"] = [item[2] for item in hist[-5:]]

        clubes_act = [
            {"id": c_id, "nombre": clubes[c_id]["nombre"], "color": clubes[c_id]["color"]}
            for c_id in manager["equipos"]
            if clubes[c_id].get("manager_id") == manager["id"]
        ]
        manager["clubes_actuales"] = clubes_act
        manager["activo"] = len(clubes_act) > 0
        primary_code = clubes_act[0]["id"] if clubes_act else manager["equipos"][0]
        manager["escudo_principal"] = f"/static/escudos/{primary_code}.png"
        manager["color_principal"] = clubes[primary_code]["color"]

        manager["rendimiento_equipos"] = []
        for codigo in manager["equipos"]:
            stats_equipo = manager["por_equipo"][codigo]
            stats_equipo["puntos_partido"] = round(stats_equipo["puntos"] / stats_equipo["partidos"], 2)
            manager["rendimiento_equipos"].append({
                "id": codigo,
                "nombre": clubes[codigo]["nombre"],
                "color": clubes[codigo]["color"],
                "es_actual": clubes[codigo].get("manager_id") == manager["id"],
                **stats_equipo,
            })
        del manager["por_equipo"]

        # Cierre de ADN Táctico (Estilos y Formaciones)
        estilos_raw = manager.pop("_tacticas_estilos", {})
        formaciones_raw = manager.pop("_tacticas_formaciones", {})
        total_usos_est = sum(e["usos"] for e in estilos_raw.values()) or 1
        desglose_estilos = []
        for e in estilos_raw.values():
            e["porcentaje"] = round(e["usos"] / total_usos_est * 100, 1)
            e["puntos_partido"] = round(e["puntos"] / e["usos"], 2) if e["usos"] else 0.0
            desglose_estilos.append(e)
        desglose_estilos.sort(key=lambda item: (-item["usos"], -item["puntos"], item["codigo"]))

        total_usos_form = sum(f["usos"] for f in formaciones_raw.values()) or 1
        desglose_formaciones = []
        for f in formaciones_raw.values():
            f["porcentaje"] = round(f["usos"] / total_usos_form * 100, 1)
            f["puntos_partido"] = round(f["puntos"] / f["usos"], 2) if f["usos"] else 0.0
            desglose_formaciones.append(f)
        desglose_formaciones.sort(key=lambda item: (-item["usos"], -item["puntos"], item["esquema"]))

        estilo_top = desglose_estilos[0] if desglose_estilos else {
            "codigo": "N",
            "nombre": _ESTILOS_TACTICOS["N"],
            "usos": partidos_manager,
            "porcentaje": 100.0,
            "puntos_partido": manager["puntos_partido"],
        }
        formacion_top = desglose_formaciones[0] if desglose_formaciones else {
            "esquema": "4-4-2",
            "usos": partidos_manager,
            "porcentaje": 100.0,
            "puntos_partido": manager["puntos_partido"],
        }
        manager["adn_tactico"] = {
            "estilo_principal": estilo_top,
            "formacion_principal": formacion_top,
            "estilos": desglose_estilos[:5],
            "formaciones": desglose_formaciones[:5],
        }

        # Cierre de Métricas Avanzadas de Juego
        acum = manager.pop("_stats_acum", {})
        n_stats = acum.get("n") or partidos_manager or 1
        disparos_tot = acum.get("disparos", 0)
        puerta_tot = acum.get("puerta", 0)
        ocasiones_tot = acum.get("ocasiones", 0)
        tiros_totales = (disparos_tot + puerta_tot) or ocasiones_tot
        manager["porterias_cero_pct"] = round(manager["porterias_cero"] / partidos_manager * 100, 1) if partidos_manager else 0.0
        manager["metricas_avanzadas"] = {
            "posesion_media": round(acum.get("posesion", 0) / n_stats, 1) if acum.get("n") else 50.0,
            "ocasiones_media": round(ocasiones_tot / n_stats, 1),
            "disparos_media": round(tiros_totales / n_stats, 1),
            "puerta_media": round(puerta_tot / n_stats, 1),
            "pases_clave_media": round(acum.get("pases_clave", 0) / n_stats, 1),
            "corners_media": round(acum.get("corners", 0) / n_stats, 1),
            "punteria_pct": round(puerta_tot / tiros_totales * 100, 1) if tiros_totales else 0.0,
            "conversion_pct": round(manager["goles_favor"] / ocasiones_tot * 100, 1) if ocasiones_tot else 0.0,
            "goles_favor_media": round(manager["goles_favor"] / partidos_manager, 2) if partidos_manager else 0.0,
            "goles_contra_media": round(manager["goles_contra"] / partidos_manager, 2) if partidos_manager else 0.0,
            "porterias_cero": manager["porterias_cero"],
            "porterias_cero_pct": manager["porterias_cero_pct"],
            "partidos_marcando": manager["partidos_marcando"],
            "partidos_marcando_pct": round(manager["partidos_marcando"] / partidos_manager * 100, 1) if partidos_manager else 0.0,
            "amarillas_total": acum.get("amarillas", 0),
            "rojas_total": acum.get("rojas", 0),
            "tarjetas_media": round((acum.get("amarillas", 0) + acum.get("rojas", 0)) / n_stats, 2),
        }

        # Cierre de Desglose Contextual (Local/Visitante y Liga/Copas)
        splits = manager.pop("_splits", {})
        manager["desglose_contexto"] = {
            "local": _close_split_bucket(splits.get("local", _init_split_bucket())),
            "visitante": _close_split_bucket(splits.get("visitante", _init_split_bucket())),
            "liga": _close_split_bucket(splits.get("liga", _init_split_bucket())),
            "copas": _close_split_bucket(splits.get("copas", _init_split_bucket())),
        }

        # Últimos partidos detallados (ordenados del más reciente al más antiguo)
        detalles_p = sorted(
            manager.pop("_partidos_detalle", []),
            key=lambda item: (item["fecha_orden"], item["orden"]),
        )
        ultimos_limpios = []
        for p_item in reversed(detalles_p[-8:]):
            copia_p = dict(p_item)
            copia_p.pop("fecha_orden", None)
            copia_p.pop("orden", None)
            ultimos_limpios.append(copia_p)
        manager["ultimos_partidos"] = ultimos_limpios

        ranking.append(manager)
    ranking.sort(key=lambda manager: (
        -manager["puntos"],
        -manager["puntos_partido"],
        -manager["victorias"],
        manager["nombre"].casefold(),
    ))

    cambios.sort(key=lambda evento: (evento["fecha_orden"], evento["orden"], evento["club"]))
    cambios_recientes = list(reversed(cambios))[:12]
    clubes_libres = [club for club in clubes_lista if club["libre"]]

    duelos_raw.sort(key=lambda d: (d["fecha_orden"], d["orden"]))
    duelos_managers = []
    pares_conteo: dict[tuple[str, str], dict[str, Any]] = {}
    for d in reversed(duelos_raw):
        copia_d = dict(d)
        copia_d.pop("fecha_orden", None)
        copia_d.pop("orden", None)
        duelos_managers.append(copia_d)
        par_key = tuple(sorted((d["manager_local_id"], d["manager_visitante_id"])))
        entry = pares_conteo.setdefault(par_key, {
            "mgr_a_id": par_key[0],
            "mgr_b_id": par_key[1],
            "mgr_a_nombre": gestores.get(par_key[0], {}).get("nombre", par_key[0]),
            "mgr_b_nombre": gestores.get(par_key[1], {}).get("nombre", par_key[1]),
            "partidos": 0,
        })
        entry["partidos"] += 1

    rivalidades = sorted(
        pares_conteo.values(),
        key=lambda r: (-r["partidos"], r["mgr_a_nombre"].casefold()),
    )[:6]

    return {
        "kpis": {
            "partidos": partidos_jugados,
            "managers": len(gestores),
            "cambios": len(cambios),
            "clubes_libres": len(clubes_libres),
            "clubes_con_manager": sum(club["manager_conocido"] and not club["libre"] for club in clubes_lista),
            "retornos": len(retornos_por_club),
            "clubes_en_racha": sum(1 for club in clubes_lista if club.get("estado_banquillo") == "en_racha"),
            "clubes_bajo_presion": sum(1 for club in clubes_lista if club.get("estado_banquillo") == "bajo_presion"),
        },
        "ranking_managers": ranking,
        "clubes": clubes_lista,
        "clubes_libres": clubes_libres,
        "cambios_recientes": cambios_recientes,
        "cambios": cambios,
        "duelos_managers": duelos_managers,
        "rivalidades_destacadas": rivalidades,
    }


def obtener_dashboard_managers(
    season_id: str | None = None,
    division: str = "todas",
) -> dict[str, Any]:
    """Agrega cambios de manager y rendimiento a partir de las actas de la temporada."""
    base = season_path("competiciones", season_id)
    parser = ParserReporte(equipos_liga)
    partidos = []

    for archivo in sorted(base.rglob("*_*.txt")):
        if not archivo.is_file():
            continue
        reporte = parser.parsear(archivo)
        cabecera = reporte.cabecera
        equipo_local = cabecera.local
        equipo_visitante = cabecera.visitante
        if not equipo_local or not equipo_visitante:
            continue
        codigo_local = (equipo_local.codigo or "").lower()
        codigo_visitante = (equipo_visitante.codigo or "").lower()
        if codigo_local not in equipos_liga or codigo_visitante not in equipos_liga:
            continue

        relativa = archivo.relative_to(base)
        partes = relativa.parts
        st_loc = reporte.estadisticas.local
        st_vis = reporte.estadisticas.visitante
        partidos.append({
            "local": codigo_local,
            "visitante": codigo_visitante,
            "manager_local": cabecera.entrenador_local,
            "manager_visitante": cabecera.entrenador_visitante,
            "tactica_local": cabecera.tactica_local,
            "tactica_visitante": cabecera.tactica_visitante,
            "goles_local": reporte.estadisticas.goles_local,
            "goles_visitante": reporte.estadisticas.goles_visitante,
            "stats_local": {
                "posesion": st_loc.posesion,
                "ocasiones": st_loc.ocasiones,
                "disparos": st_loc.disparos,
                "puerta": st_loc.puerta,
                "pases_clave": st_loc.pases_clave,
                "corners": st_loc.corners,
                "amarillas": st_loc.amarillas,
                "rojas": st_loc.rojas,
            },
            "stats_visitante": {
                "posesion": st_vis.posesion,
                "ocasiones": st_vis.ocasiones,
                "disparos": st_vis.disparos,
                "puerta": st_vis.puerta,
                "pases_clave": st_vis.pases_clave,
                "corners": st_vis.corners,
                "amarillas": st_vis.amarillas,
                "rojas": st_vis.rojas,
            },
            "fecha": cabecera.fecha,
            "fecha_orden": _fecha_orden(cabecera.fecha),
            "competicion": partes[0] if partes else "Otras",
            "ronda": partes[1] if len(partes) > 1 else "",
            "orden": relativa.as_posix(),
        })

    _ordenar_fechas_temporada(partidos)
    metadata_temporada = {}
    if season_id:
        from core.season_service import get_season_info
        metadata_temporada = get_season_info(season_id)
    return resumir_managers(
        partidos,
        equipos_liga,
        divisiones=metadata_temporada.get("divisiones"),
        division=division,
    )

"""
Visual ESMS — Generador de Demo Ficticia (1 Liga + 1 Copa) y Restablecimiento a Estado en Blanco.
Permite crear con 1 clic (desde el panel web o por CLI) una temporada completa de demostración
con 8 clubes ficticios, escudos ficticios, camisetas genéricas, plantillas ESMS válidas,
4 jornadas de Primera División y una Copa eliminatoria completa (Cuartos, Semifinales y Final).
"""

from __future__ import annotations

import json
import random
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

from core.constants import EQUIPOS, equipos_liga
from core.kit_service import CLUB_KITS_DIR, GENERIC_KITS_DIR, ensure_generic_kits_catalog
from core.season_service import COMPETICIONES_SUBCARPETAS, ROOT_DIR, save_seasons_data, sync_equipos_liga
from core.shield_generator import FICTIONAL_SHIELDS_DIR, ensure_fictional_shields_catalog
from core.site_config_service import DEMO_STATE_FILE
from core.team_service import CUSTOM_TEAMS_FILE, ESCUDOS_DIR, sync_custom_teams_into_constants

DEMO_CLUBS: List[Dict[str, Any]] = [
    {
        "id": "aur",
        "nombre": "Atlético Aurora",
        "color": "#be123c",
        "division": 1,
        "manager": "M_Vance",
        "tactica": "4-3-3 A",
        "escudo": "ficticio_01.png",
        "kit_home": "local_01.png",
        "kit_away": "visitante_01.png",
        "rango_liga": "A",
        "rango_copa": "A",
        "presupuesto": 64.5,
    },
    {
        "id": "sol",
        "nombre": "Deportivo Solaria",
        "color": "#2563eb",
        "division": 1,
        "manager": "L_Navarro",
        "tactica": "4-4-2 P",
        "escudo": "ficticio_02.png",
        "kit_home": "local_02.png",
        "kit_away": "visitante_02.png",
        "rango_liga": "A",
        "rango_copa": "B",
        "presupuesto": 58.0,
    },
    {
        "id": "nor",
        "nombre": "Real Nordia",
        "color": "#047857",
        "division": 1,
        "manager": "C_Lindholm",
        "tactica": "4-2-3-1 N",
        "escudo": "ficticio_03.png",
        "kit_home": "local_04.png",
        "kit_away": "visitante_03.png",
        "rango_liga": "B",
        "rango_copa": "B",
        "presupuesto": 52.4,
    },
    {
        "id": "mar",
        "nombre": "Sporting Marítimo",
        "color": "#d97706",
        "division": 1,
        "manager": "R_Costa",
        "tactica": "3-5-2 C",
        "escudo": "ficticio_04.png",
        "kit_home": "local_05.png",
        "kit_away": "visitante_04.png",
        "rango_liga": "B",
        "rango_copa": "C",
        "presupuesto": 49.0,
    },
    {
        "id": "val",
        "nombre": "Unión Valdor",
        "color": "#1d4ed8",
        "division": 1,
        "manager": "E_Morales",
        "tactica": "4-3-3 N",
        "escudo": "ficticio_05.png",
        "kit_home": "local_09.png",
        "kit_away": "visitante_05.png",
        "rango_liga": "C",
        "rango_copa": "C",
        "presupuesto": 44.2,
    },
    {
        "id": "cum",
        "nombre": "Cumbres FC",
        "color": "#581c87",
        "division": 1,
        "manager": "D_Herrera",
        "tactica": "4-4-2 D",
        "escudo": "ficticio_06.png",
        "kit_home": "local_10.png",
        "kit_away": "visitante_06.png",
        "rango_liga": "C",
        "rango_copa": "D",
        "presupuesto": 41.5,
    },
    {
        "id": "ast",
        "nombre": "Estrellas del Sur",
        "color": "#0d9488",
        "division": 1,
        "manager": "S_Delgado",
        "tactica": "4-1-4-1 C",
        "escudo": "ficticio_07.png",
        "kit_home": "local_07.png",
        "kit_away": "visitante_07.png",
        "rango_liga": "D",
        "rango_copa": "D",
        "presupuesto": 37.8,
    },
    {
        "id": "fer",
        "nombre": "Ferroviario CF",
        "color": "#ea580c",
        "division": 1,
        "manager": "J_Ibarra",
        "tactica": "5-3-2 D",
        "escudo": "ficticio_08.png",
        "kit_home": "local_08.png",
        "kit_away": "visitante_08.png",
        "rango_liga": "D",
        "rango_copa": "E",
        "presupuesto": 34.0,
    },
]

_FIRST_INITIALS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "R", "S", "T", "V"]
_SURNAMES = [
    "Alvarez", "Belmonte", "Cardoso", "Delgado", "Escobar", "Ferreira", "Gallego", "Hidalgo",
    "Ibarra", "Jimenez", "Keller", "Lozano", "Mendoza", "Nogueira", "Ortega", "Pacheco",
    "Quintero", "Roldan", "Santana", "Tejada", "Urbano", "Valverde", "Zamorano", "Bautista",
    "Cardenas", "Dominguez", "Espinoza", "Fuentes", "Guerrero", "Heredia", "Iglesias", "Juarez",
    "Kovacs", "Linares", "Medina", "Nieto", "Olivares", "Peralta", "Quesada", "Rios",
    "Salazar", "Torrealba", "Urrutia", "Vega", "Zuniga", "Andrade", "Barrios", "Cisneros",
    "Diaz", "Esteban", "Falcon", "Granados", "Henriquez", "Infante", "Jordao", "Klein",
    "Lagos", "Marquez", "Nunes", "Osorio", "Palacios", "Quiroga", "Recio", "Solis",
    "Tapia", "Ubeda", "Vidal", "Arroyo", "Blanco", "Castro", "Duarte", "Elizondo",
    "Figueroa", "Garrido", "Huerta", "Iriarte", "Lara", "Montes", "Ocampo", "Pardo",
    "Ramos", "Serrano", "Trujillo", "Valdes", "Yanez", "Acosta", "Baeza", "Correa",
    "Echeverria", "Franco", "Guzman", "Hurtado", "Ledesma", "Molina", "Navas", "Orozco",
    "Pineda", "Robles", "Suarez", "Torres", "Vargas", "Aguilar", "Benitez", "Campos",
    "Escudero", "Flores", "Gimenez", "Jara", "Leiva", "Miranda", "Nunez", "Ojeda",
    "Ponce", "Rivas", "Silva", "Tovar", "Vela", "Arias", "Bravo", "Cano",
    "Espada", "Galvan", "Heras", "Leon", "Mora", "Ochoa", "Prieto", "Rojas",
    "Soto", "Uribe", "Vera", "Alonso", "Bustos", "Calvo", "Estrella", "Giron",
    "Hoyo", "Lujan", "Moya", "Olmedo", "Prado", "Ruiz", "Sierra", "Ugalde",
]
_NATS = ["esp", "esp", "esp", "arg", "bra", "fra", "por", "ita", "ger", "eng", "uru", "col", "ned", "bel", "cro", "jpn"]

# Plantilla de 18 jugadores por equipo: (pos, age_range, st, tk, ps, sh)
_SQUAD_TEMPLATE: List[Tuple[str, Tuple[int, int], int, int, int, int]] = [
    ("GK", (24, 32), 11, 1, 1, 1),
    ("GK", (20, 29), 9, 1, 1, 1),
    ("DF", (22, 31), 1, 11, 5, 2),
    ("DF", (23, 30), 1, 11, 4, 2),
    ("DF", (21, 29), 1, 10, 6, 3),
    ("DF", (24, 33), 1, 10, 5, 2),
    ("DF", (20, 27), 1, 9, 5, 2),
    ("DF", (19, 26), 1, 9, 4, 1),
    ("DM", (23, 31), 1, 8, 11, 3),
    ("DM", (21, 28), 1, 8, 10, 2),
    ("MF", (22, 30), 1, 5, 11, 6),
    ("MF", (21, 29), 1, 4, 11, 5),
    ("MF", (20, 27), 1, 4, 10, 5),
    ("MF", (19, 26), 1, 3, 10, 4),
    ("AM", (21, 28), 1, 2, 11, 8),
    ("AM", (19, 26), 1, 1, 10, 7),
    ("FW", (22, 30), 1, 1, 6, 12),
    ("FW", (20, 28), 1, 1, 5, 11),
]


def _build_squads(rng: random.Random) -> Dict[str, List[Dict[str, Any]]]:
    used_names: set[str] = set()
    surname_pool = list(_SURNAMES)
    rng.shuffle(surname_pool)
    idx_s = 0
    squads: Dict[str, List[Dict[str, Any]]] = {}

    for c_idx, club in enumerate(DEMO_CLUBS):
        bonus = 1 if c_idx < 2 else (0 if c_idx < 6 else -1)
        players = []
        for slot_i, (pos, (amin, amax), st, tk, ps, sh) in enumerate(_SQUAD_TEMPLATE):
            while True:
                sur = surname_pool[idx_s % len(surname_pool)]
                idx_s += 1
                ini = rng.choice(_FIRST_INITIALS)
                name = f"{ini}_{sur}"
                if name not in used_names:
                    used_names.add(name)
                    break
            age = rng.randint(amin, amax)
            nat = rng.choice(_NATS)
            st_v = max(1, min(13, st + (bonus if pos == "GK" else 0)))
            tk_v = max(1, min(13, tk + (bonus if pos in ("DF", "DM") else 0)))
            ps_v = max(1, min(13, ps + (bonus if pos in ("DM", "MF", "AM") else 0)))
            sh_v = max(1, min(13, sh + (bonus if pos in ("AM", "FW") else 0)))
            players.append({
                "name": name,
                "pos": pos,
                "age": age,
                "nat": nat,
                "st": st_v,
                "tk": tk_v,
                "ps": ps_v,
                "sh": sh_v,
                "ag": rng.randint(18, 28),
                "kab": 300 if pos != "GK" else rng.randint(320, 750),
                "tab": rng.randint(250, 720),
                "pab": rng.randint(250, 720),
                "sab": rng.randint(250, 720),
                "gam": 0, "sub": 0, "min": 0, "mom": 0,
                "sav": 0, "con": 0, "ktk": 0, "kps": 0,
                "sht": 0, "gls": 0, "ass": 0, "dp": 0,
                "inj": 0, "sus": 0, "fit": 100,
            })
        squads[club["id"]] = players
    return squads


def _render_squad_txt(players: List[Dict[str, Any]]) -> str:
    header = "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit"
    sep = "-" * len(header)
    lines = [header, sep]
    for p in players:
        lines.append(
            f"{p['name']:<13} {p['age']:>2} {p['nat']:<3} "
            f"{p['st']:>2} {p['tk']:>2} {p['ps']:>2} {p['sh']:>2} {p['ag']:>2} "
            f"{p['kab']:>3} {p['tab']:>3} {p['pab']:>3} {p['sab']:>3} "
            f"{p['gam']:>3} {p['sub']:>3} {p['min']:>4} {p['mom']:>3} "
            f"{p['sav']:>3} {p['con']:>3} {p['ktk']:>3} {p['kps']:>3} "
            f"{p['sht']:>3} {p['gls']:>3} {p['ass']:>3} {p['dp']:>3} "
            f"{p['inj']:>3} {p['sus']:>3} {p['fit']:>3}"
        )
    return "\n".join(lines) + "\n"


def _select_lineup(players: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    # 11 titulares: 1 GK, 4 DF, 1 DM, 2 MF, 1 AM, 2 FW
    starters = [
        players[0],
        players[2], players[3], players[4], players[5],
        players[8],
        players[10], players[11],
        players[14],
        players[16], players[17],
    ]
    subs = [players[1], players[6], players[9], players[12], players[15]]
    return starters, subs


def _simulate_esms_match(
    comp_title: str,
    date_label: str,
    loc_club: Dict[str, Any],
    vis_club: Dict[str, Any],
    loc_squad: List[Dict[str, Any]],
    vis_squad: List[Dict[str, Any]],
    rng: random.Random,
    allow_draw: bool = True,
) -> Dict[str, Any]:
    loc_xi, loc_sub = _select_lineup(loc_squad)
    vis_xi, vis_sub = _select_lineup(vis_squad)

    # Fuerza relativa simple
    loc_str = sum(p["st"] + p["tk"] + p["ps"] + p["sh"] for p in loc_xi)
    vis_str = sum(p["st"] + p["tk"] + p["ps"] + p["sh"] for p in vis_xi)
    diff = (loc_str - vis_str) / 18.0

    gl = max(0, min(5, int(round(rng.gauss(1.55 + diff * 0.25, 1.05)))))
    gv = max(0, min(5, int(round(rng.gauss(1.15 - diff * 0.20, 0.95)))))
    if not allow_draw and gl == gv:
        if rng.random() < 0.55:
            gl += 1
        else:
            gv += 1

    # Goleadores y minutos
    loc_scorers_pool = [loc_xi[9], loc_xi[10], loc_xi[8], loc_xi[6], loc_xi[7], loc_xi[5]]
    vis_scorers_pool = [vis_xi[9], vis_xi[10], vis_xi[8], vis_xi[6], vis_xi[7], vis_xi[5]]
    loc_goals: List[Tuple[int, Dict[str, Any], Dict[str, Any]]] = []
    vis_goals: List[Tuple[int, Dict[str, Any], Dict[str, Any]]] = []

    used_mins: set[int] = set()
    def _pick_min() -> int:
        for _ in range(30):
            m = rng.randint(4, 89)
            if m not in used_mins:
                used_mins.add(m)
                return m
        return rng.randint(2, 90)

    for _ in range(gl):
        scorer = rng.choices(loc_scorers_pool, weights=[34, 28, 16, 10, 8, 4])[0]
        assister = rng.choice([p for p in loc_xi[4:] if p is not scorer])
        loc_goals.append((_pick_min(), scorer, assister))
    for _ in range(gv):
        scorer = rng.choices(vis_scorers_pool, weights=[34, 28, 16, 10, 8, 4])[0]
        assister = rng.choice([p for p in vis_xi[4:] if p is not scorer])
        vis_goals.append((_pick_min(), scorer, assister))

    loc_goals.sort(key=lambda x: x[0])
    vis_goals.sort(key=lambda x: x[0])

    ht_l = sum(1 for m, _, _ in loc_goals if m <= 45)
    ht_v = sum(1 for m, _, _ in vis_goals if m <= 45)

    # Amarillas
    loc_yels = [(rng.randint(14, 84), rng.choice(loc_xi[1:8])) for _ in range(rng.randint(0, 2))]
    vis_yels = [(rng.randint(14, 84), rng.choice(vis_xi[1:8])) for _ in range(rng.randint(0, 2))]

    # Estadísticas por jugador en este partido
    mstats: Dict[str, Dict[str, int]] = {}
    for p in loc_xi + loc_sub + vis_xi + vis_sub:
        mstats[p["name"]] = {"min": 0, "sav": 0, "ktk": 0, "kps": 0, "ass": 0, "sht": 0, "gls": 0, "yel": 0, "red": 0}
    for p in loc_xi + vis_xi:
        mstats[p["name"]]["min"] = 90
    # 2 cambios por equipo en el 70'
    for xi, subs in ((loc_xi, loc_sub), (vis_xi, vis_sub)):
        mstats[xi[7]["name"]]["min"] = 70
        mstats[subs[3]["name"]]["min"] = 20
        mstats[xi[10]["name"]]["min"] = 74
        mstats[subs[4]["name"]]["min"] = 16

    for _, sc, asst in loc_goals + vis_goals:
        mstats[sc["name"]]["gls"] += 1
        mstats[sc["name"]]["sht"] += 1
        mstats[asst["name"]]["ass"] += 1
        mstats[asst["name"]]["kps"] += 1

    # Disparos adicionales, paradas y entradas
    loc_extra_on = rng.randint(2, 5)
    vis_extra_on = rng.randint(2, 5)
    loc_off = rng.randint(3, 7)
    vis_off = rng.randint(3, 7)
    mstats[vis_xi[0]["name"]]["sav"] = loc_extra_on
    mstats[loc_xi[0]["name"]]["sav"] = vis_extra_on
    for _ in range(loc_extra_on + loc_off):
        shooter = rng.choice(loc_xi[6:])
        mstats[shooter["name"]]["sht"] += 1
    for _ in range(vis_extra_on + vis_off):
        shooter = rng.choice(vis_xi[6:])
        mstats[shooter["name"]]["sht"] += 1
    for df in loc_xi[1:6] + vis_xi[1:6]:
        mstats[df["name"]]["ktk"] = rng.randint(0, 3)
    for mf in loc_xi[5:9] + vis_xi[5:9]:
        mstats[mf["name"]]["kps"] += rng.randint(0, 2)
    for _, yp in loc_yels + vis_yels:
        mstats[yp["name"]]["yel"] = 1

    # MVP (Man of the Match)
    if gl > gv and loc_goals:
        mvp_player = loc_goals[0][1]
        mvp_club = loc_club["nombre"]
    elif gv > gl and vis_goals:
        mvp_player = vis_goals[0][1]
        mvp_club = vis_club["nombre"]
    elif loc_goals:
        mvp_player = loc_goals[0][1]
        mvp_club = loc_club["nombre"]
    else:
        mvp_player = loc_xi[0]
        mvp_club = loc_club["nombre"]

    # Acumular en las estadísticas de temporada de las plantillas
    for squad, xi, subs, conc in ((loc_squad, loc_xi, loc_sub, gv), (vis_squad, vis_xi, vis_sub, gl)):
        xi_names = {p["name"] for p in xi}
        for p in squad:
            st = mstats.get(p["name"])
            if not st or st["min"] == 0:
                continue
            if p["name"] in xi_names:
                p["gam"] += 1
            else:
                p["sub"] += 1
            p["min"] += st["min"]
            p["sav"] += st["sav"]
            if p["pos"] == "GK":
                p["con"] += conc
            p["ktk"] += st["ktk"]
            p["kps"] += st["kps"]
            p["sht"] += st["sht"]
            p["gls"] += st["gls"]
            p["ass"] += st["ass"]
            p["dp"] += st["yel"] * 4
            if p is mvp_player:
                p["mom"] += 1

    # Construir texto de crónica ESMS
    loc_name = loc_club["nombre"]
    vis_name = vis_club["nombre"]
    pos_loc = rng.randint(44, 58)
    pos_vis = 100 - pos_loc
    loc_on = gl + loc_extra_on
    vis_on = gv + vis_extra_on

    lines = [
        f"{comp_title}, {loc_name} vs. {vis_name} ({date_label})",
        "",
        "",
        f"{loc_name:>38}  |  {vis_name}",
        f"{loc_club['tactica']:>38}  |  {vis_club['tactica']}",
        f"{loc_club['manager']:>38}  |  {vis_club['manager']}",
        f"{'':>38}  |",
    ]
    for lp, vp in zip(loc_xi, vis_xi):
        lines.append(f"{lp['name']:>35} {lp['pos']:<2} |  {vp['pos']:<2} {vp['name']}")
    lines.append(f"{'':>38}  |")
    for lp, vp in zip(loc_sub, vis_sub):
        lines.append(f"{lp['name']:>34} SUB |  SUB {vp['name']}")

    lines += ["", f"Árbitro: {rng.choice(['R_Mendoza (España)', 'A_Keller (Alemania)', 'L_Bianchi (Italia)', 'P_Moreira (Portugal)'])}", "", ""]

    # Eventos minuto a minuto ordenados
    events: List[Tuple[int, List[str]]] = []
    for m, sc, asst in loc_goals:
        events.append((m, [
            f"Min. {m:<2} : ({loc_club['id']}) {asst['name']} filtra un pase preciso hacia {sc['name']} ",
            f"          ...  {sc['name']} remata colocado al fondo de la red! ",
            f"          ...  GOOOOOOL de {loc_name}!! ",
            f"          ...  {loc_name} {sum(1 for gm, _, _ in loc_goals if gm <= m)}-{sum(1 for gm, _, _ in vis_goals if gm <= m)} {vis_name} ... ",
        ]))
    for m, sc, asst in vis_goals:
        events.append((m, [
            f"Min. {m:<2} : ({vis_club['id']}) {asst['name']} asiste desde la banda a {sc['name']} ",
            f"          ...  {sc['name']} define con clase ante {loc_xi[0]['name']}! ",
            f"          ...  GOOOOOOL de {vis_name}!! ",
            f"          ...  {loc_name} {sum(1 for gm, _, _ in loc_goals if gm <= m)}-{sum(1 for gm, _, _ in vis_goals if gm <= m)} {vis_name} ... ",
        ]))
    for m, yp in loc_yels:
        events.append((m, [
            f"Min. {m:<2} : ({loc_club['id']}) {yp['name']} llega tarde al corte y derriba al rival ",
            f"          ...  El árbitro le muestra la tarjeta amarilla a {yp['name']} ",
        ]))
    for m, yp in vis_yels:
        events.append((m, [
            f"Min. {m:<2} : ({vis_club['id']}) {yp['name']} corta un contragolpe con falta táctica ",
            f"          ...  Tarjeta amarilla para {yp['name']} ",
        ]))
    events.append((45, ["*************  DESCANSO  ****************", f"Resultado al descanso: {loc_name} {ht_l}-{ht_v} {vis_name}"]))
    events.append((70, [
        f"Min. 70 : ({loc_club['id']}) {loc_sub[3]['name']} entra al campo por {loc_xi[7]['name']} ",
        f"Min. 70 : ({vis_club['id']}) {vis_sub[3]['name']} entra al campo por {vis_xi[7]['name']} ",
    ]))
    events.append((90, ["*************  FINAL DEL PARTIDO  ****************"]))
    events.sort(key=lambda x: x[0])

    for _, ev_lines in events:
        lines.extend(ev_lines)

    def _fmt_scorers(glist: List[Tuple[int, Dict[str, Any], Dict[str, Any]]]) -> str:
        if not glist:
            return "N/A"
        grouped: Dict[str, List[str]] = {}
        for m, sc, _ in glist:
            grouped.setdefault(sc["name"], []).append(str(m))
        return ", ".join(f"{name} ({','.join(mins)})" for name, mins in grouped.items())

    def _fmt_yels(ylist: List[Tuple[int, Dict[str, Any]]]) -> str:
        if not ylist:
            return "N/A"
        return ", ".join(f"{p['name']} ({m})" for m, p in ylist)

    lines += [
        "",
        "-------------------------------------------------------------------------------------------",
        f"Detalles del partido - {loc_name}",
        "-------------------------------------------------------------------------------------------",
        f"Mejor jugador        : {mvp_player['name']} (Jugador del partido)" if mvp_club == loc_name else "Mejor jugador        : N/A",
        f"Goleadores           : {_fmt_scorers(loc_goals)}",
        "Expulsado            : N/A",
        f"Amonestado           : {_fmt_yels(loc_yels)}",
        "Lesionado            : N/A",
        "-------------------------------------------------------------------------------------------",
        f"Detalles del partido - {vis_name}",
        "-------------------------------------------------------------------------------------------",
        f"Mejor jugador        : {mvp_player['name']} (Jugador del partido)" if mvp_club == vis_name else "Mejor jugador        : N/A",
        f"Goleadores           : {_fmt_scorers(vis_goals)}",
        "Expulsado            : N/A",
        f"Amonestado           : {_fmt_yels(vis_yels)}",
        "Lesionado            : N/A",
        "-------------------------------------------------------------------------------------------",
        "",
        "Estadísticas del partido",
        "-------------------------------------------------------------------------------------------",
        f"{loc_name:>40}  |  {vis_name}",
        f"Ocasiones de gol     : {loc_on + loc_off:>11}        | {vis_on + vis_off:>7}",
        f"Disparos desviados   : {loc_off:>11}        | {vis_off:>7}",
        f"Disparos a puerta    : {loc_on:>11}        | {vis_on:>7}",
        f"Posesión             : {pos_loc:>11}        | {pos_vis:>7}",
        f"Córners              : {rng.randint(2, 8):>11}        | {rng.randint(2, 8):>7}",
        f"Rojas                : {0:>11}        | {0:>7}",
        f"Amarillas            : {len(loc_yels):>11}        | {len(vis_yels):>7}",
        f"Cambios              : {2:>11}        | {2:>7}",
        f"Faltas               : {rng.randint(6, 15):>11}        | {rng.randint(6, 15):>7}",
        f"Entradas             : {sum(mstats[p['name']]['ktk'] for p in loc_xi):>11}        | {sum(mstats[p['name']]['ktk'] for p in vis_xi):>7}",
        f"Pases clave          : {sum(mstats[p['name']]['kps'] for p in loc_xi):>11}        | {sum(mstats[p['name']]['kps'] for p in vis_xi):>7}",
        "-------------------------------------------------------------------------------------------",
        f"Resultado final      : {loc_name} {gl} - {gv} {vis_name}",
        "-------------------------------------------------------------------------------------------",
        "",
    ]

    for cname, roster in ((loc_name, loc_xi + loc_sub), (vis_name, vis_xi + vis_sub)):
        lines += [
            "",
            f"Player Statistics - {cname}",
            "Name          Pos  St  Tk  Ps  Sh  Ag | Min Sav Ktk Kps Ass Sht Gls Yel Red KAb TAb PAb SAb",
            "-------------------------------------------------------------------------------------------",
        ]
        for p in roster:
            st = mstats[p["name"]]
            lines.append(
                f"{p['name']:<14} {p['pos']:<2}  {p['st']:>2}  {p['tk']:>2}  {p['ps']:>2}  {p['sh']:>2}  {p['ag']:>2} | "
                f"{st['min']:>3} {st['sav']:>3} {st['ktk']:>3} {st['kps']:>3} {st['ass']:>3} "
                f"{st['sht']:>3} {st['gls']:>3} {st['yel']:>3} {st['red']:>3}   0   0   0   0"
            )

    lines.append("1790000001 Produced from Visual ESMS Demo Engine")

    # Bloque de resumen para el archivo de jornada (J1.txt, Cuartos.txt, etc.)
    loc_g_rows: List[str] = []
    if loc_goals:
        by_p: Dict[str, List[str]] = {}
        for m, sc, _ in loc_goals:
            by_p.setdefault(sc["name"], []).append(str(m))
        loc_g_rows = [f"{n} ({','.join(ms)})" for n, ms in by_p.items()]

    vis_g_rows: List[str] = []
    if vis_goals:
        by_p2: Dict[str, List[str]] = {}
        for m, sc, _ in vis_goals:
            by_p2.setdefault(sc["name"], []).append(str(m))
        vis_g_rows = [f"{n} ({','.join(ms)})" for n, ms in by_p2.items()]

    summary_lines = [
        "--------------------------------------------------------------------------------------------",
        f"{loc_name} {gl} - {gv} {vis_name}",
    ]
    for idx_r in range(max(len(loc_g_rows), len(vis_g_rows))):
        left = loc_g_rows[idx_r] if idx_r < len(loc_g_rows) else ""
        right = vis_g_rows[idx_r] if idx_r < len(vis_g_rows) else ""
        summary_lines.append(f"{left:>42}       {right}")
    summary_lines += [
        "",
        f"{mvp_player['name']} ({mvp_club}) (man of the match)",
        f"HT: {ht_l}-{ht_v}",
    ]

    return {
        "loc": loc_club["id"],
        "vis": vis_club["id"],
        "gl": gl,
        "gv": gv,
        "winner": loc_club["id"] if gl >= gv else vis_club["id"],
        "report_txt": "\n".join(lines) + "\n",
        "summary_txt": "\n".join(summary_lines) + "\n",
    }


def _invalidate_runtime_caches() -> None:
    try:
        import core.records_service as rs
        rs._CACHE_RECORDS = None
        if rs.CACHE_FILE_PATH.exists():
            rs.CACHE_FILE_PATH.unlink(missing_ok=True)
    except Exception:
        pass
    try:
        from core.awards_service import _CACHE_GALA
        _CACHE_GALA.clear()
    except Exception:
        pass
    try:
        from core.report_cache_service import invalidar_cache_reportes
        invalidar_cache_reportes()
    except Exception:
        pass
    try:
        from core.fairplay_service import invalidar_cache_fairplay
        invalidar_cache_fairplay()
    except Exception:
        pass
    try:
        import core.development_service as ds
        ds._CACHE_CLUB_DEV.clear()
        ds._CACHE_RADAR_GLOBAL = None
        ds._CACHE_RADAR_TS = 0.0
    except Exception:
        pass


def _clear_directory_contents(directory: Path, keep_names: Tuple[str, ...] = ()) -> None:
    """Vacía el contenido de un directorio sin borrar el directorio raíz (evita WinError 32 en Windows)."""
    directory.mkdir(parents=True, exist_ok=True)
    for item in list(directory.iterdir()):
        if item.name in keep_names:
            continue
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            try:
                item.unlink()
            except OSError:
                pass


def restablecer_estado_en_blanco() -> Dict[str, Any]:
    """Limpia todos los datos de liga, equipos, escudos/camisetas asignadas y deja Visual ESMS en blanco."""
    comp_dir = ROOT_DIR / "competiciones"
    comp_dir.mkdir(parents=True, exist_ok=True)
    allowed_subs = set(COMPETICIONES_SUBCARPETAS)
    for item in list(comp_dir.iterdir()):
        if item.is_dir() and item.name in allowed_subs:
            _clear_directory_contents(item, keep_names=(".gitkeep",))
        elif item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            try:
                item.unlink()
            except OSError:
                pass
    for sub in COMPETICIONES_SUBCARPETAS:
        p = comp_dir / sub
        p.mkdir(parents=True, exist_ok=True)
        (p / ".gitkeep").write_text("", encoding="utf-8")

    pres_dir = ROOT_DIR / "presupuestos"
    _clear_directory_contents(pres_dir, keep_names=(".gitkeep",))
    (pres_dir / ".gitkeep").write_text("", encoding="utf-8")

    # Limpiar escudos asignados (conservar default.png)
    ESCUDOS_DIR.mkdir(parents=True, exist_ok=True)
    for item in list(ESCUDOS_DIR.iterdir()):
        if item.is_file() and item.name != "default.png":
            item.unlink()

    # Limpiar camisetas asignadas (conservar .gitkeep)
    CLUB_KITS_DIR.mkdir(parents=True, exist_ok=True)
    for item in list(CLUB_KITS_DIR.iterdir()):
        if item.is_file() and item.name != ".gitkeep":
            item.unlink()
    (CLUB_KITS_DIR / ".gitkeep").write_text("", encoding="utf-8")

    # Reiniciar ficheros de estado
    (ROOT_DIR / "calendario.json").write_text("[]\n", encoding="utf-8")
    (ROOT_DIR / "traspasos.txt").write_text("", encoding="utf-8")
    (ROOT_DIR / "rango_equ.txt").write_text("Equipo|Liga|Copas\n", encoding="utf-8")
    (ROOT_DIR / "siguiente_traspaso.txt").write_text("VERANO T1\n", encoding="utf-8")
    (ROOT_DIR / "competiciones_config.json").write_text(
        json.dumps(
            {
                "temporada": "T1",
                "actualizado_en": "",
                "competiciones_oficiales_activas": [],
                "competiciones_personalizadas": [],
            },
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    (ROOT_DIR / "data" / "caras_aprobadas.json").write_text("{}\n", encoding="utf-8")
    CUSTOM_TEAMS_FILE.parent.mkdir(parents=True, exist_ok=True)
    CUSTOM_TEAMS_FILE.write_text(
        json.dumps({"actualizado_en": "", "equipos": {}}, indent=2) + "\n",
        encoding="utf-8",
    )
    save_seasons_data({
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
    })

    if DEMO_STATE_FILE.exists():
        DEMO_STATE_FILE.unlink()

    # Limpiar diccionarios globales en memoria
    EQUIPOS.clear()
    equipos_liga.clear()
    equipos_liga["lib"] = {"nombre": "Agentes Libres", "color": "#005aa0", "division": 3}
    sync_custom_teams_into_constants()
    sync_equipos_liga("T1")
    _invalidate_runtime_caches()

    return {
        "status": "ok",
        "mensaje": "Plataforma restablecida al estado en blanco correctamente.",
    }


def cargar_demo_ficticia() -> Dict[str, Any]:
    """
    Genera una demo completa con 8 clubes ficticios, escudos ficticios, camisetas genéricas,
    4 jornadas de Liga (Primera División) y 1 Copa completa (Cuartos, Semifinales y Final).
    """
    restablecer_estado_en_blanco()
    ensure_fictional_shields_catalog()
    ensure_generic_kits_catalog()

    rng = random.Random(202604)
    clubs_by_id = {c["id"]: c for c in DEMO_CLUBS}

    # 1. Registrar equipos en data/equipos_custom.json + copiar escudos y camisetas
    custom_teams: Dict[str, Dict[str, Any]] = {}
    divisiones: Dict[str, int] = {}
    for c in DEMO_CLUBS:
        cid = c["id"]
        custom_teams[cid] = {
            "nombre": c["nombre"],
            "color": c["color"],
            "division": c["division"],
            "demo": True,
        }
        divisiones[cid] = c["division"]

        src_shield = FICTIONAL_SHIELDS_DIR / c["escudo"]
        if src_shield.exists():
            shutil.copyfile(src_shield, ESCUDOS_DIR / f"{cid}.png")

        src_h = GENERIC_KITS_DIR / c["kit_home"]
        src_a = GENERIC_KITS_DIR / c["kit_away"]
        if src_h.exists():
            shutil.copyfile(src_h, CLUB_KITS_DIR / f"{cid}1.png")
        if src_a.exists():
            shutil.copyfile(src_a, CLUB_KITS_DIR / f"{cid}2.png")

    CUSTOM_TEAMS_FILE.write_text(
        json.dumps(
            {"actualizado_en": datetime.now().strftime("%Y-%m-%d %H:%M"), "equipos": custom_teams},
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    sync_custom_teams_into_constants()

    # 2. Crear plantillas ficticias y guardar PreMercado
    squads = _build_squads(rng)
    pre_dir = ROOT_DIR / "competiciones" / "Liga" / "PreMercado"
    pre_dir.mkdir(parents=True, exist_ok=True)
    for cid, plist in squads.items():
        (pre_dir / f"{cid}.txt").write_text(_render_squad_txt(plist), encoding="utf-8")

    # 3. Simular 4 jornadas de Liga (Primera División)
    schedule_liga = [
        ("J1", "Sun Oct 04", [("aur", "fer"), ("sol", "ast"), ("nor", "cum"), ("mar", "val")]),
        ("J2", "Sun Oct 11", [("fer", "sol"), ("ast", "nor"), ("cum", "mar"), ("val", "aur")]),
        ("J3", "Sun Oct 18", [("aur", "sol"), ("nor", "mar"), ("val", "cum"), ("ast", "fer")]),
        ("J4", "Sun Oct 25", [("sol", "nor"), ("mar", "aur"), ("cum", "ast"), ("fer", "val")]),
    ]

    table: Dict[str, Dict[str, Any]] = {
        c["id"]: {"nombre": c["nombre"], "pj": 0, "v": 0, "e": 0, "d": 0, "gf": 0, "gc": 0, "pts": 0}
        for c in DEMO_CLUBS
    }

    for j_name, dlabel, pairs in schedule_liga:
        j_dir = ROOT_DIR / "competiciones" / "Primera" / j_name
        j_dir.mkdir(parents=True, exist_ok=True)
        liga_j_dir = ROOT_DIR / "competiciones" / "Liga" / j_name
        liga_j_dir.mkdir(parents=True, exist_ok=True)

        summary_blocks: List[str] = []
        for loc_id, vis_id in pairs:
            res = _simulate_esms_match(
                comp_title=f"Primera Division - {j_name}",
                date_label=dlabel,
                loc_club=clubs_by_id[loc_id],
                vis_club=clubs_by_id[vis_id],
                loc_squad=squads[loc_id],
                vis_squad=squads[vis_id],
                rng=rng,
                allow_draw=True,
            )
            (j_dir / f"{loc_id}_{vis_id}.txt").write_text(res["report_txt"], encoding="utf-8")
            summary_blocks.append(res["summary_txt"])

            tl, tv = table[loc_id], table[vis_id]
            tl["pj"] += 1
            tv["pj"] += 1
            tl["gf"] += res["gl"]
            tl["gc"] += res["gv"]
            tv["gf"] += res["gv"]
            tv["gc"] += res["gl"]
            if res["gl"] > res["gv"]:
                tl["v"] += 1
                tl["pts"] += 3
                tv["d"] += 1
            elif res["gl"] < res["gv"]:
                tv["v"] += 1
                tv["pts"] += 3
                tl["d"] += 1
            else:
                tl["e"] += 1
                tv["e"] += 1
                tl["pts"] += 1
                tv["pts"] += 1

        (j_dir / f"{j_name}.txt").write_text("".join(summary_blocks), encoding="utf-8")
        # Guardar plantillas actualizadas tras la jornada en competiciones/Liga/Jx y Primera/Jx
        for cid, plist in squads.items():
            txt = _render_squad_txt(plist)
            (liga_j_dir / f"{cid}.txt").write_text(txt, encoding="utf-8")
            (j_dir / f"{cid}.txt").write_text(txt, encoding="utf-8")

    # Escribir clasificacion.txt de Primera
    ordered = sorted(
        table.values(),
        key=lambda r: (r["pts"], r["gf"] - r["gc"], r["gf"]),
        reverse=True,
    )
    clasif_lines = []
    for pos, row in enumerate(ordered, 1):
        dg = row["gf"] - row["gc"]
        cname = row["nombre"].replace(" ", "_")
        clasif_lines.append(
            f"{pos} {cname} {row['pj']} {row['v']} {row['e']} {row['d']} {row['gf']} {row['gc']} {dg} {row['pts']}"
        )
    (ROOT_DIR / "competiciones" / "Primera" / "clasificacion.txt").write_text(
        "\n".join(clasif_lines) + "\n",
        encoding="utf-8",
    )

    # 4. Simular Copa (Copa del Rey): Cuartos -> Semifinales -> Final
    qf_pairs = [("aur", "cum"), ("sol", "fer"), ("nor", "ast"), ("mar", "val")]
    qf_winners: List[str] = []
    qf_dir = ROOT_DIR / "competiciones" / "Rey" / "Cuartos"
    qf_dir.mkdir(parents=True, exist_ok=True)
    qf_blocks: List[str] = []
    for loc_id, vis_id in qf_pairs:
        res = _simulate_esms_match(
            comp_title="Copa del Rey",
            date_label="Wed Oct 14",
            loc_club=clubs_by_id[loc_id],
            vis_club=clubs_by_id[vis_id],
            loc_squad=squads[loc_id],
            vis_squad=squads[vis_id],
            rng=rng,
            allow_draw=False,
        )
        (qf_dir / f"{loc_id}_{vis_id}.txt").write_text(res["report_txt"], encoding="utf-8")
        qf_blocks.append(res["summary_txt"])
        qf_winners.append(res["winner"])
    (qf_dir / "Cuartos.txt").write_text("".join(qf_blocks), encoding="utf-8")

    sf_pairs = [(qf_winners[0], qf_winners[1]), (qf_winners[2], qf_winners[3])]
    sf_winners: List[str] = []
    sf_dir = ROOT_DIR / "competiciones" / "Rey" / "Semifinales"
    sf_dir.mkdir(parents=True, exist_ok=True)
    sf_blocks: List[str] = []
    for loc_id, vis_id in sf_pairs:
        res = _simulate_esms_match(
            comp_title="Copa del Rey",
            date_label="Wed Oct 21",
            loc_club=clubs_by_id[loc_id],
            vis_club=clubs_by_id[vis_id],
            loc_squad=squads[loc_id],
            vis_squad=squads[vis_id],
            rng=rng,
            allow_draw=False,
        )
        (sf_dir / f"{loc_id}_{vis_id}.txt").write_text(res["report_txt"], encoding="utf-8")
        sf_blocks.append(res["summary_txt"])
        sf_winners.append(res["winner"])
    (sf_dir / "Semifinales.txt").write_text("".join(sf_blocks), encoding="utf-8")

    fin_dir = ROOT_DIR / "competiciones" / "Rey" / "Final"
    fin_dir.mkdir(parents=True, exist_ok=True)
    fin_res = _simulate_esms_match(
        comp_title="Copa del Rey",
        date_label="Wed Oct 28",
        loc_club=clubs_by_id[sf_winners[0]],
        vis_club=clubs_by_id[sf_winners[1]],
        loc_squad=squads[sf_winners[0]],
        vis_squad=squads[sf_winners[1]],
        rng=rng,
        allow_draw=False,
    )
    (fin_dir / f"{sf_winners[0]}_{sf_winners[1]}.txt").write_text(fin_res["report_txt"], encoding="utf-8")
    (fin_dir / "Final.txt").write_text(fin_res["summary_txt"], encoding="utf-8")
    campeon_copa = fin_res["winner"]

    # 5. Presupuestos, rangos, traspasos, calendario y seasons_data
    rango_lines = ["Equipo|Liga|Copas"]
    for c in DEMO_CLUBS:
        cid = c["id"]
        rango_lines.append(f"{cid}|{c['rango_liga']}|{c['rango_copa']}")
        pres_txt = (
            "Concepto|Cantidad\n"
            f"Presupuesto Inicial|{c['presupuesto']}\n"
            "Patrocinador Principal|12.5\n"
            "Derechos TV Temporada 1|8.0\n"
            "Mantenimiento Estadio|-4.5\n"
        )
        (ROOT_DIR / "presupuestos" / f"{cid}.txt").write_text(pres_txt, encoding="utf-8")
    (ROOT_DIR / "rango_equ.txt").write_text("\n".join(rango_lines) + "\n", encoding="utf-8")

    # Traspasos ficticios coherentes con los jugadores creados
    trasp_lines = [
        f"T1|FW|Traspaso|18|{squads['aur'][16]['name']}|{squads['aur'][16]['age']}|{squads['aur'][16]['nat']}|val|aur|Verano",
        f"T1|AM|Traspaso|14|{squads['sol'][14]['name']}|{squads['sol'][14]['age']}|{squads['sol'][14]['nat']}|cum|sol|Verano",
        f"T1|DF|Intercambio|0|{squads['nor'][2]['name']}|{squads['nor'][2]['age']}|{squads['nor'][2]['nat']}|mar|nor|Verano",
        f"T1|MF|Traspaso|11|{squads['mar'][10]['name']}|{squads['mar'][10]['age']}|{squads['mar'][10]['nat']}|ast|mar|Verano",
        f"T1|GK|Cesion|3|{squads['fer'][0]['name']}|{squads['fer'][0]['age']}|{squads['fer'][0]['nat']}|aur|fer|Verano",
    ]
    (ROOT_DIR / "traspasos.txt").write_text("\n".join(trasp_lines) + "\n", encoding="utf-8")
    (ROOT_DIR / "siguiente_traspaso.txt").write_text("INVIERNO T1\n", encoding="utf-8")

    calendario = [
        {
            "id": "demo_j1", "fecha": "2026-10-04", "hora": "20:00",
            "competicion": "primera", "competicion_nombre": "Primera División", "competicion_tipo": "liga",
            "evento": "Jornada 1", "descripcion": "Inicio de la Liga Demo Ficticia",
            "icono": "/static/trofeos/primera.png", "color": "#e11d48", "bg_color": "#ffe4e6",
            "url": "/primera", "estado": "Finalizado",
        },
        {
            "id": "demo_j2", "fecha": "2026-10-11", "hora": "20:00",
            "competicion": "primera", "competicion_nombre": "Primera División", "competicion_tipo": "liga",
            "evento": "Jornada 2", "descripcion": "Jornada 2 de Primera División",
            "icono": "/static/trofeos/primera.png", "color": "#e11d48", "bg_color": "#ffe4e6",
            "url": "/primera", "estado": "Finalizado",
        },
        {
            "id": "demo_rey_qf", "fecha": "2026-10-14", "hora": "21:00",
            "competicion": "rey", "competicion_nombre": "Copa del Rey", "competicion_tipo": "copa",
            "evento": "Cuartos de Final", "descripcion": "Eliminatoria a partido único",
            "icono": "/static/trofeos/rey.png", "color": "#d97706", "bg_color": "#fef3c7",
            "url": "/coparey", "estado": "Finalizado",
        },
        {
            "id": "demo_j3", "fecha": "2026-10-18", "hora": "20:00",
            "competicion": "primera", "competicion_nombre": "Primera División", "competicion_tipo": "liga",
            "evento": "Jornada 3", "descripcion": "Jornada 3 de Primera División",
            "icono": "/static/trofeos/primera.png", "color": "#e11d48", "bg_color": "#ffe4e6",
            "url": "/primera", "estado": "Finalizado",
        },
        {
            "id": "demo_rey_sf", "fecha": "2026-10-21", "hora": "21:00",
            "competicion": "rey", "competicion_nombre": "Copa del Rey", "competicion_tipo": "copa",
            "evento": "Semifinales", "descripcion": "Semifinales de Copa",
            "icono": "/static/trofeos/rey.png", "color": "#d97706", "bg_color": "#fef3c7",
            "url": "/coparey", "estado": "Finalizado",
        },
        {
            "id": "demo_j4", "fecha": "2026-10-25", "hora": "20:00",
            "competicion": "primera", "competicion_nombre": "Primera División", "competicion_tipo": "liga",
            "evento": "Jornada 4", "descripcion": "Jornada 4 de Primera División",
            "icono": "/static/trofeos/primera.png", "color": "#e11d48", "bg_color": "#ffe4e6",
            "url": "/primera", "estado": "Finalizado",
        },
        {
            "id": "demo_rey_fin", "fecha": "2026-10-28", "hora": "21:00",
            "competicion": "rey", "competicion_nombre": "Copa del Rey", "competicion_tipo": "copa",
            "evento": "Gran Final", "descripcion": "Final de la Copa Demo",
            "icono": "/static/trofeos/rey.png", "color": "#d97706", "bg_color": "#fef3c7",
            "url": "/coparey", "estado": "Finalizado",
        },
        {
            "id": "demo_j5", "fecha": "2026-11-01", "hora": "20:00",
            "competicion": "primera", "competicion_nombre": "Primera División", "competicion_tipo": "liga",
            "evento": "Jornada 5", "descripcion": "Próxima jornada planificada",
            "icono": "/static/trofeos/primera.png", "color": "#e11d48", "bg_color": "#ffe4e6",
            "url": "/primera", "estado": "Planificado",
        },
    ]
    (ROOT_DIR / "calendario.json").write_text(
        json.dumps(calendario, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    save_seasons_data({
        "temporada_por_defecto": "T1",
        "temporadas": [
            {
                "id": "T1",
                "numero": 1,
                "nombre": "Temporada 1 (Demo)",
                "subtitulo": "Liga + Copa Ficticia de Demostración",
                "carpeta": ".",
                "estado": "En Curso",
                "fecha_creacion": datetime.now().strftime("%Y-%m-%d"),
                "divisiones": divisiones,
            }
        ],
        "palmares_historico": [
            {
                "numero": 1,
                "nombre": "Temporada 1 (Demo)",
                "etiqueta": "Edición de Demostración",
                "estado": "En Curso",
                "campeones": {
                    "primera": None,
                    "segunda": None,
                    "rey": campeon_copa,
                    "supercopa": None,
                    "federacion": None,
                    "regional": None,
                },
            }
        ],
        "ascensos_historico": [],
    })

    (ROOT_DIR / "competiciones_config.json").write_text(
        json.dumps(
            {
                "temporada": "T1",
                "actualizado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "competiciones_oficiales_activas": ["primera", "rey"],
                "competiciones_oficiales_meta": {
                    "primera": {
                        "nombre": "Primera División (Demo)",
                        "categoria_label": "Liga Demo Ficticia",
                        "descripcion": "Liga de demostración con 8 clubes ficticios, 4 jornadas disputadas, clasificaciones en vivo y actas ESMS completas.",
                        "formato": {
                            "num_equipos": 8,
                            "vueltas": "ida_vuelta",
                            "total_jornadas": 14,
                            "tiene_ascensos": False,
                            "tiene_descensos": False,
                        },
                    },
                    "rey": {
                        "nombre": "Copa Demo",
                        "categoria_label": "Torneo del KO (Demo)",
                        "descripcion": "Copa eliminatoria completa a partido único entre los 8 clubes ficticios desde Cuartos de Final hasta la Gran Final.",
                        "formato": {
                            "subtipo_copa": "eliminatoria_pura",
                            "num_equipos": 8,
                            "eliminatorias": {
                                "rondas": ["Cuartos", "Semifinales", "Final"],
                                "equipos_ko": 8,
                                "formato_partido": "partido_unico",
                                "final_partido_unico": True,
                            },
                        },
                    },
                },
                "competiciones_personalizadas": [],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    DEMO_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    DEMO_STATE_FILE.write_text(
        json.dumps(
            {
                "active": True,
                "creado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "equipos": [c["id"] for c in DEMO_CLUBS],
                "jornadas_liga": 4,
                "campeon_copa": campeon_copa,
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    sync_custom_teams_into_constants()
    sync_equipos_liga("T1")
    _invalidate_runtime_caches()

    return {
        "status": "ok",
        "equipos": len(DEMO_CLUBS),
        "jornadas_liga": 4,
        "partidos_liga": 16,
        "partidos_copa": 7,
        "campeon_copa": clubs_by_id[campeon_copa]["nombre"],
        "mensaje": (
            f"Demo ficticia creada con {len(DEMO_CLUBS)} clubes, 4 jornadas de Liga (16 partidos) "
            f"y Copa completa (campeón: {clubs_by_id[campeon_copa]['nombre']})."
        ),
    }

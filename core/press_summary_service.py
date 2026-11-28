from pathlib import Path
import re
import datetime
from collections import Counter
from typing import Dict, List, Any, Optional

from core.constants import equipos_liga, traducir_equipos, nombre_a_abreviatura
from core.league_service import cargar_clasificacion
from core.player_service import foto_jugador
from core.season_service import season_path
from core.press_service import _limpiar_nombre

# Caché en memoria para resúmenes periódicos
_CACHE_RESUMEN_PERIODICO: Dict[tuple, dict] = {}

_MONTH_ABBR = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_WEEKDAY_ABBR = {
    "mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
}

_MESES_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]

_COMP_ORDER = {
    "Primera": 1,
    "Segunda": 2,
    "Rey": 3,
    "Federacion": 4,
    "Regional": 5,
    "Supercopa": 6,
}

_META_COMPETICIONES = {
    "Primera": {
        "slug": "primera",
        "nombre": "Primera División",
        "trofeo": "/static/trofeos/primera.png",
        "color": "#e11d48",
    },
    "Segunda": {
        "slug": "segunda",
        "nombre": "Segunda División",
        "trofeo": "/static/trofeos/liga.png",
        "color": "#0284c7",
    },
    "Rey": {
        "slug": "rey",
        "nombre": "Copa del Rey",
        "trofeo": "/static/trofeos/rey.png",
        "color": "#d97706",
    },
    "Federacion": {
        "slug": "federacion",
        "nombre": "Copa Federación",
        "trofeo": "/static/trofeos/federacion.png",
        "color": "#0d9488",
    },
    "Regional": {
        "slug": "regional",
        "nombre": "Copa Regional",
        "trofeo": "/static/trofeos/regional.png",
        "color": "#ea580c",
    },
    "Supercopa": {
        "slug": "supercopa",
        "nombre": "Supercopa Visual ESMS",
        "trofeo": "/static/trofeos/supercopa.png",
        "color": "#4f46e5",
    },
}

_RE_ESMS_HEADER_DATE = re.compile(r"\(([A-Za-z]{3})\s+([A-Za-z]{3})\s+(\d{1,2})\)")
_RE_PLAYER_ROW = re.compile(
    r"^(\S+)\s+([A-Z]{2})\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s*\|\s*"
    r"(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)"
)
_RE_RESULTADO_FINAL = re.compile(r"Resultado final\s*:\s*(.+?)\s+(\d+)\s*-\s*(\d+)\s+(.+)")
_RE_SANCION_COMITE = re.compile(r"Sanci[oó]n\s+Comit[eé]\s+Visual ESMS\s*:\s*(.+)", re.IGNORECASE)
_RE_MVP_LINE = re.compile(r"Mejor jugador\s*:\s*(.+)", re.IGNORECASE)
_RE_PENALTIS_GANADOR = re.compile(r"\.\.\.\s*(.+?)\s+es el ganador", re.IGNORECASE)


_PERIODOS_VALIDOS = ("semanal", "mensual", "primera-vuelta", "segunda-vuelta", "playoffs")


def _normalizar_periodo(periodo: str | None) -> str:
    """Normaliza los slugs de edición especial soportados."""
    p = (periodo or "semanal").strip().lower().replace("_", "-")
    aliases = {
        "primeravuelta": "primera-vuelta",
        "1-vuelta": "primera-vuelta",
        "1a-vuelta": "primera-vuelta",
        "segundavuelta": "segunda-vuelta",
        "2-vuelta": "segunda-vuelta",
        "2a-vuelta": "segunda-vuelta",
        "playoff": "playoffs",
        "playouts": "playoffs",
    }
    p = aliases.get(p, p)
    return p if p in _PERIODOS_VALIDOS else "semanal"


def invalidar_cache_resumen() -> None:
    """Limpia la caché en memoria de los resúmenes periódicos y especiales."""
    _CACHE_RESUMEN_PERIODICO.clear()


def _ronda_tiene_partidos_jugados(dir_path: Path) -> bool:
    """Comprueba si una carpeta de ronda contiene actas de partidos realmente disputados."""
    if not dir_path.exists() or not dir_path.is_dir():
        return False
    try:
        return any(f.is_file() and _es_archivo_partido(f) for f in dir_path.iterdir())
    except OSError:
        return False


def obtener_disponibilidad_informes_especiales(base_comp: Optional[Path] = None) -> dict:
    """
    Evalúa en tiempo real qué ediciones especiales de temporada están desbloqueadas:
    - primera-vuelta: cuando se ha jugado la Jornada 15 de Liga.
    - segunda-vuelta: cuando se ha jugado la Jornada 30 de Liga.
    - playoffs: cuando se ha jugado la Final del Playoff de Ascenso de Segunda División.
    """
    base = base_comp if base_comp is not None else season_path("competiciones")

    def _liga_jugada(ronda_nom: str) -> bool:
        divs_presentes = [d for d in ("Primera", "Segunda") if (base / d).exists()]
        if not divs_presentes:
            return False
        return all(_ronda_tiene_partidos_jugados(base / d / ronda_nom) for d in divs_presentes)

    disp_1v = _liga_jugada("J15")
    disp_2v = _liga_jugada("J30")
    disp_po = _ronda_tiene_partidos_jugados(base / "Segunda" / "Playoff" / "Final")

    items = [
        {
            "slug": "primera-vuelta",
            "nombre": "Primera Vuelta",
            "nombre_corto": "1ª Vuelta",
            "disponible": disp_1v,
            "icono": "fa-flag-checkered",
            "url": "/prensa/resumen/primera-vuelta",
            "requisito": "Se genera tras disputarse la Jornada 15 de Liga",
            "subtitulo": "Balance J1 – J15 · Primera y Segunda División",
        },
        {
            "slug": "segunda-vuelta",
            "nombre": "Segunda Vuelta",
            "nombre_corto": "2ª Vuelta",
            "disponible": disp_2v,
            "icono": "fa-trophy",
            "url": "/prensa/resumen/segunda-vuelta",
            "requisito": "Se genera tras disputarse la Jornada 30 de Liga",
            "subtitulo": "Desenlace J16 – J30 · Veredicto Final de Liga",
        },
        {
            "slug": "playoffs",
            "nombre": "Playoffs",
            "nombre_corto": "Playoffs",
            "disponible": disp_po,
            "icono": "fa-sitemap",
            "url": "/prensa/resumen/playoffs",
            "requisito": "Se genera tras disputarse la Final de Ascenso de Segunda",
            "subtitulo": "Playout de Permanencia (1ª) y Playoff de Ascenso (2ª)",
        },
    ]
    por_slug = {it["slug"]: it for it in items}
    return {
        "primera_vuelta": disp_1v,
        "segunda_vuelta": disp_2v,
        "playoffs": disp_po,
        "por_slug": por_slug,
        "ediciones": items,
    }


def _es_archivo_partido(archivo: Path) -> bool:
    """Filtra archivos que corresponden realmente a actas de partidos jugados."""
    stem = archivo.stem
    stem_low = stem.lower()
    if "_" not in stem:
        return False
    if stem_low.startswith("j") and stem[1:].isdigit():
        return False
    if stem_low.endswith("_team") or stem_low in ("clasificacion", "posiciones", "totales"):
        return False
    return True


def _listar_archivos_partidos(base_comp: Path) -> tuple[list[tuple[Path, str, str, Any]], tuple[int, float]]:
    """
    Lista todos los archivos de partido válidos bajo `base_comp` junto con una firma
    `(total_archivos, max_mtime)` para invalidación automática de caché.
    """
    items = []
    max_mtime = 0.0
    for archivo in sorted(base_comp.rglob("*_*.txt")):
        if not _es_archivo_partido(archivo):
            continue
        try:
            rel = archivo.relative_to(base_comp)
        except ValueError:
            continue
        if len(rel.parts) < 3:
            continue
        comp_dir = rel.parts[0]
        ronda_dir = "/".join(rel.parts[1:-1])
        st = archivo.stat()
        if st.st_mtime > max_mtime:
            max_mtime = st.st_mtime
        items.append((archivo, comp_dir, ronda_dir, st))
    return items, (len(items), round(max_mtime, 3))


def _parsear_fecha_esms(header_line: str, ref_dt: datetime.datetime) -> Optional[datetime.datetime]:
    """
    Extrae la fecha real de partido desde la cabecera ESMS (ej. `(Mon Nov 09)`),
    infiriendo el año correcto en función de la fecha de referencia y día de la semana.
    """
    m = _RE_ESMS_HEADER_DATE.search(header_line or "")
    if not m:
        return None
    wd_str, mon_str, day_str = m.groups()
    mon = _MONTH_ABBR.get(mon_str.lower())
    wd_target = _WEEKDAY_ABBR.get(wd_str.lower())
    day = int(day_str)
    if not mon:
        return None

    ref_date = ref_dt.date()
    candidatos = []
    for year in (ref_date.year - 1, ref_date.year, ref_date.year + 1):
        try:
            d = datetime.date(year, mon, day)
        except ValueError:
            continue
        wd_mismatch = 0 if (wd_target is None or d.weekday() == wd_target) else 1
        futuro_pen = 0 if d <= ref_date + datetime.timedelta(days=7) else 1
        dist = abs((ref_date - d).days)
        candidatos.append((wd_mismatch, futuro_pen, dist, d))

    if not candidatos:
        return None
    candidatos.sort()
    chosen = candidatos[0][3]
    return datetime.datetime(chosen.year, chosen.month, chosen.day, 12, 0, 0)


def _resolver_fecha_partido(
    archivo: Path,
    st: Any,
    ref_dt: datetime.datetime,
    primera_linea: Optional[str] = None,
) -> datetime.datetime:
    """Obtiene la fecha real del encuentro priorizando cabecera ESMS y respaldando con mtime."""
    header = primera_linea
    if header is None:
        try:
            with archivo.open("r", encoding="utf-8", errors="ignore") as fh:
                header = fh.readline()
        except Exception:
            header = ""
    dt_header = _parsear_fecha_esms(header, ref_dt)
    if dt_header is not None:
        return dt_header
    return datetime.datetime.fromtimestamp(st.st_mtime)


def _calcular_ref_dt(items: list[tuple[Path, str, str, Any]], max_mtime: float) -> datetime.datetime:
    """Determina la fecha de referencia para resolver años (soporta temporadas archivadas)."""
    ahora = datetime.datetime.now()
    if items and max_mtime > 0:
        max_mtime_dt = datetime.datetime.fromtimestamp(max_mtime)
        if (ahora - max_mtime_dt).days > 180:
            return max_mtime_dt
    return ahora


def obtener_rango_fechas_periodo(
    periodo: str = "semanal",
    offset: int = 0,
    items_archivos: Optional[list[tuple[Path, str, str, Any]]] = None,
    max_mtime: float = 0.0,
) -> tuple[datetime.datetime, datetime.datetime, str]:
    """
    Calcula el rango de fechas completo `[00:00:00 .. 23:59:59]` para 'semanal' o 'mensual'
    y el desplazamiento histórico `offset` (0 = actual, 1 = anterior, etc.),
    usando la fecha real de cabecera ESMS.
    """
    ahora = datetime.datetime.now()
    base_comp = season_path("competiciones")
    if items_archivos is None:
        items_archivos, sig = _listar_archivos_partidos(base_comp)
        max_mtime = sig[1]

    ref_dt = _calcular_ref_dt(items_archivos, max_mtime)
    max_match_date: Optional[datetime.date] = None

    for archivo, _comp, _ronda, st in items_archivos:
        dt = _resolver_fecha_partido(archivo, st, ref_dt)
        d_only = dt.date()
        if max_match_date is None or d_only > max_match_date:
            max_match_date = d_only

    hoy = ahora.date()
    if max_match_date is not None:
        if (hoy - max_match_date).days > 6 or max_match_date > hoy:
            base_hasta_date = max_match_date
        else:
            base_hasta_date = hoy
    else:
        base_hasta_date = hoy

    off = max(0, min(12, int(offset or 0)))
    if periodo == "mensual":
        span_step = 30
        hasta_date = base_hasta_date - datetime.timedelta(days=off * span_step)
        desde_date = hasta_date - datetime.timedelta(days=29)
        hasta = datetime.datetime.combine(hasta_date, datetime.time(23, 59, 59))
        desde = datetime.datetime.combine(desde_date, datetime.time(0, 0, 0))
        etiqueta = (
            f"Balance Mensual • Del {desde.day} de {_MESES_ES[desde.month - 1]} "
            f"al {hasta.day} de {_MESES_ES[hasta.month - 1]}"
        )
    else:
        span_step = 8
        hasta_date = base_hasta_date - datetime.timedelta(days=off * span_step)
        desde_date = hasta_date - datetime.timedelta(days=7)
        hasta = datetime.datetime.combine(hasta_date, datetime.time(23, 59, 59))
        desde = datetime.datetime.combine(desde_date, datetime.time(0, 0, 0))
        etiqueta = (
            f"Balance Semanal • Del {desde.day} de {_MESES_ES[desde.month - 1]} "
            f"al {hasta.day} de {_MESES_ES[hasta.month - 1]}"
        )

    return desde, hasta, etiqueta


def _calcular_nota_esms(act: dict, eq_gc: int = 0, es_mvp: bool = False) -> float:
    """Calcula la valoración objetiva del partido (escala 4.0 a 10.0) alineada con awards_service."""
    minutos = act["minutos"]
    if minutos <= 0:
        return 0.0

    pts = 6.0
    if minutos >= 80:
        pts += 0.3
    elif minutos < 45:
        pts -= 0.4

    pts += act["goles"] * 1.5
    pts += act["asistencias"] * 1.0

    pos = (act["pos"] or "MF").upper()
    if pos == "GK":
        pts += act["paradas"] * 0.35
        pts -= eq_gc * 0.4
        if eq_gc == 0 and minutos >= 60:
            pts += 1.2
    elif pos in ("DF", "DM"):
        pts += act["entradas"] * 0.4
        pts += act["pases_clave"] * 0.25
        if eq_gc == 0 and minutos >= 60:
            pts += 0.8
    elif pos in ("MF", "AM"):
        pts += act["pases_clave"] * 0.35
        pts += act["entradas"] * 0.2
        pts += act["tiros"] * 0.15
    elif pos == "FW":
        pts += act["tiros"] * 0.2
        pts += act["pases_clave"] * 0.2

    if act["amarillas"] > 0:
        pts -= act["amarillas"] * 0.4
    if act["rojas"] > 0:
        pts -= 2.0
    if es_mvp:
        pts += 1.2

    return round(max(4.0, min(10.0, pts)), 1)


def _extraer_stats_lado(bloque_txt: str, nom_eq: str, cod_eq: str, lado: str) -> dict:
    """
    Extrae estadísticas de jugadores de un bloque `Player Statistics - <Equipo>`.
    Solo contabiliza porteros y actuaciones con minutos reales (`Min > 0`),
    evitando que el portero suplente con 0 minutos sobrescriba al titular.
    """
    goles_tabla = 0
    goleadores = []
    asistentes = []
    porteros_activos = []
    actuaciones = []
    expulsados = []
    amarillas = 0
    jugadores_raw_set = set()

    for linea in (bloque_txt or "").splitlines():
        s = linea.strip()
        if not s:
            continue
        m = _RE_PLAYER_ROW.match(s)
        if not m:
            continue
        nom, pos, minu, sav, ktk, kps, ass, sht, gls, yel, red = m.groups()
        m_val = int(minu)
        s_val = int(sav)
        t_val = int(ktk)
        kp_val = int(kps)
        a_val = int(ass)
        sh_val = int(sht)
        g_val = int(gls)
        y_val = int(yel)
        r_val = int(red)
        clean_n = _limpiar_nombre(nom)
        jugadores_raw_set.add(nom.lower())

        if m_val > 0:
            actuaciones.append({
                "nombre_raw": nom,
                "jugador": clean_n,
                "pos": pos.upper(),
                "minutos": m_val,
                "paradas": s_val,
                "entradas": t_val,
                "pases_clave": kp_val,
                "asistencias": a_val,
                "tiros": sh_val,
                "goles": g_val,
                "amarillas": y_val,
                "rojas": r_val,
                "equipo": nom_eq,
                "cod_equipo": cod_eq,
                "lado": lado,
            })

        if g_val > 0:
            goles_tabla += g_val
            goleadores.append({
                "jugador": clean_n,
                "nombre_raw": nom,
                "equipo": nom_eq,
                "cod_equipo": cod_eq,
                "goles": g_val,
                "lado": lado,
            })

        if a_val > 0:
            asistentes.append({
                "jugador": clean_n,
                "nombre_raw": nom,
                "equipo": nom_eq,
                "cod_equipo": cod_eq,
                "asistencias": a_val,
                "lado": lado,
            })

        if pos == "GK" and m_val > 0:
            porteros_activos.append({
                "portero": clean_n,
                "nombre_raw": nom,
                "equipo": nom_eq,
                "cod_equipo": cod_eq,
                "paradas": s_val,
                "minutos": m_val,
                "lado": lado,
            })

        if r_val > 0:
            expulsados.append({
                "jugador": clean_n,
                "nombre_raw": nom,
                "equipo": nom_eq,
                "cod_equipo": cod_eq,
            })

        amarillas += y_val

    paradas_totales = sum(p["paradas"] for p in porteros_activos)
    portero_principal = (
        max(porteros_activos, key=lambda x: x["minutos"])["portero"]
        if porteros_activos
        else None
    )

    return {
        "goles_tabla": goles_tabla,
        "goleadores": goleadores,
        "asistentes": asistentes,
        "porteros": porteros_activos,
        "actuaciones": actuaciones,
        "jugadores_raw_set": jugadores_raw_set,
        "paradas_totales": paradas_totales,
        "portero_principal": portero_principal,
        "expulsados": expulsados,
        "amarillas": amarillas,
    }


def _cargar_ranking_clubes() -> dict[str, int]:
    """
    Construye un mapa global `equipo_id -> posicion_global` (1..16 en Primera,
    17..32 en Segunda) para evaluar si un resultado supone un batacazo real.
    """
    rank = {}
    for div_idx, folder in ((0, "Primera"), (1, "Segunda")):
        clasif_path = season_path(f"competiciones/{folder}/clasificacion.txt")
        if not clasif_path.exists():
            continue
        try:
            filas = cargar_clasificacion(clasif_path)
            for row in filas:
                if not row or len(row) < 2:
                    continue
                pos = int(row[0])
                eq_id = nombre_a_abreviatura(row[1].replace("_", " "))
                if eq_id:
                    rank[eq_id] = div_idx * 16 + pos
        except Exception:
            continue

    for eq_id, info in equipos_liga.items():
        if eq_id not in rank:
            div = info.get("division", 2)
            rank[eq_id] = (div - 1) * 16 + 8
    return rank


def _clave_orden_ronda(ronda_dir: str) -> tuple[int, int, str]:
    """Orden descendente coherente para rondas dentro de una misma fecha o fase."""
    r = (ronda_dir or "").strip()
    tail = r.split("/")[-1].strip()
    if tail.upper().startswith("J") and tail[1:].isdigit():
        return (1, int(tail[1:]), r)
    orden_copas = {
        "previa": 10,
        "dieciseisavos": 15,
        "octavos": 20,
        "cuartos": 30,
        "semifinales": 40,
        "final": 50,
        "playout": 60,
    }
    low_tail = tail.lower()
    for k, v in orden_copas.items():
        if low_tail == k or k in low_tail:
            return (2, v, r)
    return (3, 0, r)


def _etiqueta_ronda_bonita(ronda_dir: str) -> str:
    """Etiqueta legible de una ronda (incluyendo Playoff/Cuartos, Playout o J15)."""
    r = (ronda_dir or "").strip()
    if r.upper().startswith("J") and r[1:].isdigit():
        return f"Jornada {int(r[1:])}"
    if "/" in r:
        partes = [p.strip() for p in r.split("/") if p.strip()]
        return " · ".join(partes)
    if r.lower() == "playout":
        return "Playout Permanencia"
    return r


def _extraer_ganador_penaltis(txt: str, penaltis_ganador: Optional[str], cod_l: str, nom_l: str, cod_v: str, nom_v: str) -> tuple[str, Optional[str]]:
    """Determina qué bando venció la tanda de penaltis y extrae el marcador de la tanda."""
    tanda_str = None
    patron_tanda = re.compile(r"([A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ\s\.\-]+?)\s+(\d+)\s*-\s*(\d+)\s+([A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ\s\.\-]+?)\.\.\.")
    matches = patron_tanda.findall(txt)
    if matches:
        last_m = matches[-1]
        tanda_str = f"{last_m[1]}-{last_m[2]} pen."
    if not penaltis_ganador:
        return "empate", tanda_str

    win_clean = re.sub(r"[!.,]+$", "", penaltis_ganador).strip().lower()
    cands_l = {cod_l.lower(), nom_l.lower(), (nombre_a_abreviatura(nom_l) or "").lower()} - {""}
    cands_v = {cod_v.lower(), nom_v.lower(), (nombre_a_abreviatura(nom_v) or "").lower()} - {""}
    for c in cands_l:
        if c == win_clean or c in win_clean or win_clean in c:
            return "local", tanda_str
    for c in cands_v:
        if c == win_clean or c in win_clean or win_clean in c:
            return "visitante", tanda_str
    return "empate", tanda_str


def _parsear_archivo_partido(
    archivo: Path,
    comp_dir: str,
    ronda_dir: str,
    st: Any,
    fecha_dt: datetime.datetime,
    txt: Optional[str] = None,
) -> Optional[dict]:
    """Parsea un acta ESMS individual en la estructura normalizada usada por todos los informes."""
    parts = archivo.stem.split("_")
    if len(parts) < 2:
        return None
    if txt is None:
        txt = archivo.read_text(encoding="utf-8", errors="ignore")

    cod_l = parts[0].lower()
    cod_v = parts[1].lower()
    info_l = equipos_liga.get(cod_l, {})
    info_v = equipos_liga.get(cod_v, {})
    nom_l = info_l.get("nombre") or traducir_equipos(cod_l)
    nom_v = info_v.get("nombre") or traducir_equipos(cod_v)

    pos_stats_l = txt.find("Player Statistics -")
    pos_stats_v = txt.find("Player Statistics -", pos_stats_l + 20) if pos_stats_l != -1 else -1

    txt_l = txt[pos_stats_l:pos_stats_v] if (pos_stats_l != -1 and pos_stats_v != -1) else (txt[pos_stats_l:] if pos_stats_l != -1 else "")
    txt_v = txt[pos_stats_v:] if pos_stats_v != -1 else ""

    stats_l = _extraer_stats_lado(txt_l, nom_l, cod_l, "local")
    stats_v = _extraer_stats_lado(txt_v, nom_v, cod_v, "visitante")

    m_res = _RE_RESULTADO_FINAL.search(txt)
    if m_res:
        goles_l = int(m_res.group(2))
        goles_v = int(m_res.group(3))
    else:
        goles_l = stats_l["goles_tabla"]
        goles_v = stats_v["goles_tabla"]

    m_san = _RE_SANCION_COMITE.search(txt)
    es_sancion_comite = bool(m_san)
    sancion_comite = m_san.group(1).strip() if m_san else None

    mvps_raw = [x.strip() for x in _RE_MVP_LINE.findall(txt)]
    mvp_nom = None
    mvp_raw_name = None
    mvp_cod = None
    mvp_equipo = None
    for idx, mv in enumerate(mvps_raw):
        if "jugador del partido" in mv.lower():
            raw_cand = re.sub(r"\(.*?\)", "", mv).strip()
            mvp_raw_name = raw_cand
            mvp_nom = _limpiar_nombre(raw_cand)
            mvp_cod = cod_l if idx == 0 else cod_v
            mvp_equipo = nom_l if idx == 0 else nom_v
            break
    if not mvp_nom and mvps_raw:
        raw_cand = re.sub(r"\(.*?\)", "", mvps_raw[0]).strip()
        mvp_raw_name = raw_cand
        mvp_nom = _limpiar_nombre(raw_cand)
        mvp_cod = cod_l
        mvp_equipo = nom_l

    goleadores = stats_l["goleadores"] + stats_v["goleadores"]
    asistentes = stats_l["asistentes"] + stats_v["asistentes"]
    expulsados = stats_l["expulsados"] + stats_v["expulsados"]
    porteros_activos = stats_l["porteros"] + stats_v["porteros"]
    amarillas_totales = stats_l["amarillas"] + stats_v["amarillas"]

    for gk in porteros_activos:
        gk["porteria_cero"] = (
            (gk["lado"] == "local" and goles_v == 0)
            or (gk["lado"] == "visitante" and goles_l == 0)
        )

    def _pair_stat(patron: str, default_a: int = 0, default_b: int = 0) -> tuple[int, int]:
        m_st = re.search(patron, txt, re.IGNORECASE)
        return (int(m_st.group(1)), int(m_st.group(2))) if m_st else (default_a, default_b)

    oc_l, oc_v = _pair_stat(r"Ocasiones de gol\s*:\s*(\d+)\s*\|\s*(\d+)")
    dp_l, dp_v = _pair_stat(r"Disparos a puerta\s*:\s*(\d+)\s*\|\s*(\d+)")
    pos_l, pos_v = _pair_stat(r"Posesi.n\s*:\s*(\d+)\s*\|\s*(\d+)", 50, 50)
    cor_l, cor_v = _pair_stat(r"C.rners\s*:\s*(\d+)\s*\|\s*(\d+)")
    fal_l, fal_v = _pair_stat(r"Faltas\s*:\s*(\d+)\s*\|\s*(\d+)")

    estadisticas_partido = {
        "ocasiones_l": oc_l,
        "ocasiones_v": oc_v,
        "tiros_puerta_l": dp_l,
        "tiros_puerta_v": dp_v,
        "posesion_l": pos_l,
        "posesion_v": pos_v,
        "corners_l": cor_l,
        "corners_v": cor_v,
        "faltas_l": fal_l,
        "faltas_v": fal_v,
    }

    lesionados = []
    les_lines = re.findall(r"Lesionado\s*:\s*(.+)", txt, re.IGNORECASE)
    for idx, l_raw in enumerate(les_lines):
        val = re.sub(r"[\x00-\x1f]", "", l_raw).strip()
        if not val or val.upper() == "N/A":
            continue
        for jug_raw, min_str in re.findall(r"([A-Za-z0-9_.\-]+)\s*\((\d+)\)", val):
            low_j = jug_raw.lower()
            if low_j in stats_l["jugadores_raw_set"]:
                j_cod, j_eq = cod_l, nom_l
            elif low_j in stats_v["jugadores_raw_set"]:
                j_cod, j_eq = cod_v, nom_v
            else:
                j_cod = cod_l if idx == 0 else cod_v
                j_eq = nom_l if idx == 0 else nom_v
            lesionados.append({
                "jugador": _limpiar_nombre(jug_raw),
                "nombre_raw": jug_raw,
                "cod_equipo": j_cod,
                "equipo": j_eq,
                "minuto": int(min_str),
            })

    actuaciones = []
    mvp_low = (mvp_raw_name or "").lower()
    for act in stats_l["actuaciones"] + stats_v["actuaciones"]:
        eq_gc = goles_v if act["lado"] == "local" else goles_l
        is_mvp = bool(mvp_low and act["nombre_raw"].lower() == mvp_low and act["cod_equipo"] == mvp_cod)
        nota = _calcular_nota_esms(act, eq_gc=eq_gc, es_mvp=is_mvp)
        act_copy = dict(act)
        act_copy["nota"] = nota
        actuaciones.append(act_copy)

    es_penaltis = ("TANDA DE" in txt.upper()) or ("PENALTIES" in txt.upper())
    es_prorroga = es_penaltis or bool(re.search(r"\bAET\b", txt, re.IGNORECASE))
    penaltis_ganador = None
    penaltis_tanda = None
    if es_penaltis:
        m_pen = _RE_PENALTIS_GANADOR.search(txt)
        if m_pen:
            penaltis_ganador = m_pen.group(1).strip()

    if goles_l > goles_v:
        ganador_lado = "local"
    elif goles_v > goles_l:
        ganador_lado = "visitante"
    elif es_penaltis:
        ganador_lado, penaltis_tanda = _extraer_ganador_penaltis(txt, penaltis_ganador, cod_l, nom_l, cod_v, nom_v)
    else:
        ganador_lado = "empate"

    if ganador_lado == "local":
        g_cod, g_nom, p_cod, p_nom = cod_l, nom_l, cod_v, nom_v
    elif ganador_lado == "visitante":
        g_cod, g_nom, p_cod, p_nom = cod_v, nom_v, cod_l, nom_l
    else:
        g_cod = g_nom = p_cod = p_nom = None

    total_goles = goles_l + goles_v
    dif_goles = abs(goles_l - goles_v)
    drama_score = total_goles * 10
    if es_penaltis:
        drama_score += 40
    elif es_prorroga:
        drama_score += 25
    if expulsados:
        drama_score += len(expulsados) * 15
    if dif_goles == 1:
        drama_score += 15
    elif dif_goles == 0 and total_goles >= 4:
        drama_score += 20
    elif total_goles >= 5 and not es_sancion_comite:
        drama_score += 30
    if es_sancion_comite:
        drama_score -= 15

    meta_comp = _META_COMPETICIONES.get(comp_dir, {
        "slug": comp_dir.lower(),
        "nombre": comp_dir,
        "trofeo": "/static/trofeos/liga.png",
        "color": "#475569",
    })

    num_j = int(ronda_dir[1:]) if ronda_dir.upper().startswith("J") and ronda_dir[1:].isdigit() else 0

    return {
        "archivo": archivo,
        "competicion": comp_dir,
        "competicion_slug": meta_comp["slug"],
        "competicion_nombre": meta_comp["nombre"],
        "competicion_trofeo": meta_comp["trofeo"],
        "competicion_color": meta_comp["color"],
        "ronda": ronda_dir,
        "ronda_etiqueta": _etiqueta_ronda_bonita(ronda_dir),
        "jornada_num": num_j,
        "fecha": fecha_dt.strftime("%Y-%m-%d"),
        "fecha_es": fecha_dt.strftime("%d/%m/%Y"),
        "mtime": st.st_mtime,
        "local_cod": cod_l,
        "visitante_cod": cod_v,
        "local_nom": nom_l,
        "visitante_nom": nom_v,
        "local_escudo": f"/static/escudos/{cod_l}.png",
        "visitante_escudo": f"/static/escudos/{cod_v}.png",
        "goles_l": goles_l,
        "goles_v": goles_v,
        "total_goles": total_goles,
        "marcador_str": f"{goles_l} - {goles_v}",
        "ganador_lado": ganador_lado,
        "ganador_cod": g_cod,
        "ganador_nom": g_nom,
        "ganador_escudo": f"/static/escudos/{g_cod}.png" if g_cod else None,
        "perdedor_cod": p_cod,
        "perdedor_nom": p_nom,
        "perdedor_escudo": f"/static/escudos/{p_cod}.png" if p_cod else None,
        "goleadores": goleadores,
        "asistentes": asistentes,
        "paradas_l": stats_l["paradas_totales"],
        "paradas_v": stats_v["paradas_totales"],
        "portero_l": stats_l["portero_principal"],
        "portero_v": stats_v["portero_principal"],
        "porteros_activos": porteros_activos,
        "expulsados": expulsados,
        "lesionados": lesionados,
        "actuaciones": actuaciones,
        "estadisticas_partido": estadisticas_partido,
        "amarillas_totales": amarillas_totales,
        "mvp": mvp_nom,
        "mvp_raw": mvp_raw_name,
        "mvp_cod": mvp_cod,
        "mvp_equipo": mvp_equipo,
        "es_prorroga": es_prorroga,
        "es_penaltis": es_penaltis,
        "penaltis_ganador": penaltis_ganador,
        "penaltis_tanda": penaltis_tanda,
        "es_sancion_comite": es_sancion_comite,
        "sancion_comite": sancion_comite,
        "drama_score": drama_score,
        "url_reporte": f"/reporte/{comp_dir}/{ronda_dir}/{archivo.stem}",
        "partido_slug": archivo.stem,
    }


def _ordenar_partidos(partidos: list[dict]) -> list[dict]:
    """Orden cronológico descendente, prioridad jerárquica de competición y mayor drama."""
    partidos.sort(
        key=lambda p: (
            -int(p["fecha"].replace("-", "")),
            _COMP_ORDER.get(p["competicion"], 99),
            -_clave_orden_ronda(p["ronda"])[1],
            -p["drama_score"],
            p["local_nom"],
        )
    )
    return partidos


def escanear_partidos_rondas(
    rondas_spec: list[tuple[str, str]],
    base_comp: Optional[Path] = None,
    ref_dt: Optional[datetime.datetime] = None,
) -> list[dict]:
    """Escanea exclusivamente los pares `(competicion, ronda)` indicados."""
    base = base_comp if base_comp is not None else season_path("competiciones")
    items = []
    max_mtime = 0.0
    for comp_dir, ronda_dir in rondas_spec:
        dir_r = base / comp_dir / Path(ronda_dir)
        if not dir_r.exists() or not dir_r.is_dir():
            continue
        for f in dir_r.iterdir():
            if not _es_archivo_partido(f):
                continue
            st = f.stat()
            if st.st_mtime > max_mtime:
                max_mtime = st.st_mtime
            items.append((f, comp_dir, ronda_dir.replace("\\", "/"), st))

    if ref_dt is None:
        ref_dt = _calcular_ref_dt(items, max_mtime)

    partidos = []
    for archivo, comp_dir, ronda_dir, st in items:
        txt = archivo.read_text(encoding="utf-8", errors="ignore")
        primera_linea = txt.splitlines()[0] if txt else ""
        fecha_dt = _resolver_fecha_partido(archivo, st, ref_dt, primera_linea=primera_linea)
        parsed = _parsear_archivo_partido(archivo, comp_dir, ronda_dir, st, fecha_dt, txt=txt)
        if parsed:
            partidos.append(parsed)
    return _ordenar_partidos(partidos)


def escanear_partidos_periodo(
    desde: datetime.datetime,
    hasta: datetime.datetime,
    items_archivos: Optional[list[tuple[Path, str, str, Any]]] = None,
    ref_dt: Optional[datetime.datetime] = None,
) -> list[dict]:
    """
    Escanea todos los archivos de partido jugados dentro de `[desde, hasta]` según su
    fecha real de acta ESMS.
    """
    base_comp = season_path("competiciones")
    if items_archivos is None:
        items_archivos, sig = _listar_archivos_partidos(base_comp)
        max_mtime = sig[1]
    else:
        max_mtime = max((st.st_mtime for _, _, _, st in items_archivos), default=0.0)

    if ref_dt is None:
        ref_dt = _calcular_ref_dt(items_archivos, max_mtime)

    partidos = []
    for archivo, comp_dir, ronda_dir, st in items_archivos:
        if len(archivo.stem.split("_")) < 2:
            continue
        txt = archivo.read_text(encoding="utf-8", errors="ignore")
        primera_linea = txt.splitlines()[0] if txt else ""
        fecha_dt = _resolver_fecha_partido(archivo, st, ref_dt, primera_linea=primera_linea)
        if not (desde <= fecha_dt <= hasta):
            continue
        parsed = _parsear_archivo_partido(archivo, comp_dir, ronda_dir, st, fecha_dt, txt=txt)
        if parsed:
            partidos.append(parsed)

    return _ordenar_partidos(partidos)


def _seleccionar_batacazo(partidos: list[dict], partido_estrella: Optional[dict]) -> tuple[Optional[dict], bool]:
    """
    Elige el batacazo o golpe de autoridad más llamativo ponderando la diferencia
    real de clasificación/división y excluyendo partidos resueltos solo en los despachos.
    Devuelve `(partido, es_sorpresa_real)`.
    """
    candidatos = [p for p in partidos if p != partido_estrella and not p["es_sancion_comite"]]
    if not candidatos:
        candidatos = [p for p in partidos if p != partido_estrella]
    if not candidatos:
        return None, False

    ranking = _cargar_ranking_clubes()
    mejor_partido = None
    mejor_score = -999.0
    es_sorpresa_real = False

    for p in candidatos:
        rl = ranking.get(p["local_cod"], 16)
        rv = ranking.get(p["visitante_cod"], 16)
        gl, gv = p["goles_l"], p["goles_v"]
        margen = abs(gl - gv)

        if gv > gl:
            diff_pos = rv - rl  # positivo = visitante peor clasificado ganó fuera
            score = diff_pos * 3.0 + margen * 3.5 + 5.0
            upset = diff_pos >= 2
        elif gl > gv:
            diff_pos = rl - rv  # positivo = local peor clasificado venció a rival superior
            score = diff_pos * 3.0 + margen * 2.5
            upset = diff_pos >= 4
        else:
            diff_pos = max(rl, rv) - min(rl, rv)
            score = (diff_pos * 1.5 - 4.0) if diff_pos >= 6 else -20.0
            upset = diff_pos >= 7

        if score > mejor_score:
            mejor_score = score
            mejor_partido = p
            es_sorpresa_real = upset

    return mejor_partido, es_sorpresa_real


def _enriquecer_honor_item(
    display_name: str,
    raw_name: Optional[str],
    cod_eq: str,
    equipo_nom: str,
    campo_nombre: str = "jugador",
    **extras,
) -> dict:
    """Construye una ficha homogénea de jugador para el Cuadro de Honor con foto, escudo y enlaces."""
    raw_clean = (raw_name or display_name or "").strip().replace(" ", "_")
    item = {
        campo_nombre: display_name,
        "jugador": display_name,
        "nombre_raw": raw_clean,
        "cod_equipo": cod_eq,
        "equipo": equipo_nom,
        "foto": foto_jugador(raw_clean),
        "escudo": f"/static/escudos/{cod_eq}.png",
        "url_jugador": f"/jugador/{cod_eq}/{raw_clean}" if cod_eq and raw_clean else "#",
        "url_equipo": f"/equipo/{cod_eq}" if cod_eq else "#",
    }
    item.update(extras)
    return item


def _etiqueta_div_corta(comp_dir: str) -> str:
    """Badge corto para distinguir competición sin saturar tarjetas."""
    mapa = {
        "Primera": "1ª Div",
        "Segunda": "2ª Div",
        "Rey": "Copa Rey",
        "Federacion": "Copa Fed.",
        "Regional": "Regional",
        "Supercopa": "Supercopa",
    }
    return mapa.get(comp_dir, comp_dir)


def _agrupar_partidos_por_ronda(partidos: list[dict]) -> list[dict]:
    """Agrupa los partidos conservando orden temporal y resumiendo goles/jornada."""
    grupos_map: dict[tuple[str, str], dict] = {}
    orden_grupos: list[tuple[str, str]] = []

    for p in partidos:
        key = (p["competicion"], p["ronda"])
        if key not in grupos_map:
            orden_grupos.append(key)
            r_slug = p["ronda"]
            slug_comp = p["competicion_slug"]
            r_low = r_slug.lower()
            if r_low == "playout":
                url_edicion = "/primera"
            elif "playoff" in r_low:
                url_edicion = "/segunda"
            else:
                url_edicion = f"/prensa/{slug_comp}/{r_slug}"
            grupos_map[key] = {
                "grupo_id": f"{slug_comp}_{r_slug}".lower().replace(" ", "-").replace("/", "-"),
                "competicion": p["competicion"],
                "competicion_slug": slug_comp,
                "competicion_nombre": p["competicion_nombre"],
                "trofeo": p["competicion_trofeo"],
                "color": p["competicion_color"],
                "ronda": r_slug,
                "ronda_etiqueta": p.get("ronda_etiqueta") or _etiqueta_ronda_bonita(r_slug),
                "jornada_num": p.get("jornada_num", 0),
                "total_goles": 0,
                "fecha_es": p["fecha_es"],
                "url_edicion": url_edicion,
                "partidos": [],
            }
        grupos_map[key]["partidos"].append(p)
        grupos_map[key]["total_goles"] += int(p.get("total_goles") or 0)

    return [grupos_map[k] for k in orden_grupos]


def _construir_once_ideal_periodo(
    partidos: list[dict],
    competicion_filtro: Optional[str] = None,
    min_minutos: Optional[int] = None,
    titulo_oi: str = "Once Ideal",
    subtitulo_oi: Optional[str] = None,
) -> dict:
    """
    Construye el Once Ideal (1-4-3-3: 1 GK, 4 DF, 3 MF, 3 FW) valorando todas las
    actuaciones reales con Min > 0 (incluyendo las de partidos con sanción de Comité).
    Cuando el tramo tiene >= 6 jornadas por club, aplica por defecto el umbral >= 50% de minutos.
    """
    pool_partidos = [
        p for p in partidos
        if not competicion_filtro or p["competicion"] == competicion_filtro
    ]
    club_pj: Counter = Counter()
    for p in pool_partidos:
        club_pj[(p["competicion"], p["local_cod"])] += 1
        club_pj[(p["competicion"], p["visitante_cod"])] += 1
    max_partidos_club = max(club_pj.values(), default=0)

    if min_minutos is not None:
        umbral_min = max(1, int(min_minutos))
    elif max_partidos_club >= 6:
        umbral_min = max(1, int(round(max_partidos_club * 90 * 0.50)))
    elif max_partidos_club >= 2:
        umbral_min = max(45, int(round(max_partidos_club * 90 * 0.35)))
    else:
        umbral_min = 1

    jug_agg: dict[tuple[str, str], dict] = {}
    for p in pool_partidos:
        comp_corta = _etiqueta_div_corta(p["competicion"])
        for act in p.get("actuaciones", []):
            clave = (act["nombre_raw"], act["cod_equipo"])
            reg = jug_agg.setdefault(clave, {
                "nombre_raw": act["nombre_raw"],
                "jugador": act["jugador"],
                "cod_equipo": act["cod_equipo"],
                "equipo": act["equipo"],
                "pos_counts": Counter(),
                "notas": [],
                "goles": 0,
                "asistencias": 0,
                "paradas": 0,
                "minutos": 0,
                "mejor_comp": comp_corta,
                "mejor_comp_nombre": p["competicion_nombre"],
                "mejor_nota": -1.0,
            })
            pos_raw = (act["pos"] or "MF").upper()
            slot_pos = (
                "GK" if pos_raw == "GK"
                else "DF" if pos_raw == "DF"
                else "MF" if pos_raw in ("DM", "MF", "AM")
                else "FW"
            )
            reg["pos_counts"][slot_pos] += 1
            reg["notas"].append(act["nota"])
            reg["goles"] += act["goles"]
            reg["asistencias"] += act["asistencias"]
            reg["paradas"] += act["paradas"]
            reg["minutos"] += act["minutos"]
            if act["nota"] > reg["mejor_nota"]:
                reg["mejor_nota"] = act["nota"]
                reg["mejor_comp"] = comp_corta
                reg["mejor_comp_nombre"] = p["competicion_nombre"]

    empty_payload = {
        "esquema": "1-4-3-3",
        "titulo": titulo_oi,
        "subtitulo": subtitulo_oi or "",
        "competicion": competicion_filtro or "all",
        "umbral_minutos": umbral_min,
        "max_partidos_club": max_partidos_club,
        "lineas": {"fw": [], "mf": [], "df": [], "gk": []},
        "titulares": [],
    }
    if not jug_agg:
        return empty_payload

    pool_por_pos: dict[str, list[dict]] = {"GK": [], "DF": [], "MF": [], "FW": []}
    for reg in jug_agg.values():
        pos_dom = reg["pos_counts"].most_common(1)[0][0]
        n_part = len(reg["notas"])
        avg_nota = sum(reg["notas"]) / n_part
        if umbral_min >= 300:
            # En tramos de liga completa / vuelta premiamos la regularidad sostenida
            vol_bonus = min(0.55, (n_part / max(1, max_partidos_club)) * 0.55)
            nota_final = round(min(10.0, avg_nota * 0.65 + reg["mejor_nota"] * 0.35 + vol_bonus), 1)
        else:
            bonus = min(0.45, max(0, n_part - 1) * 0.2)
            nota_final = round(min(10.0, avg_nota * 0.4 + reg["mejor_nota"] * 0.6 + bonus), 1)

        es_elegible = reg["minutos"] >= umbral_min
        ficha = _enriquecer_honor_item(
            display_name=reg["jugador"],
            raw_name=reg["nombre_raw"],
            cod_eq=reg["cod_equipo"],
            equipo_nom=reg["equipo"],
            campo_nombre="jugador",
            posicion=pos_dom,
            nota=nota_final,
            goles=reg["goles"],
            asistencias=reg["asistencias"],
            paradas=reg["paradas"],
            minutos=reg["minutos"],
            partidos=n_part,
            es_elegible=es_elegible,
            competicion_badge=reg["mejor_comp"],
            competicion_nombre=reg["mejor_comp_nombre"],
        )
        pool_por_pos[pos_dom].append(ficha)

    for pos_k in pool_por_pos:
        pool_por_pos[pos_k].sort(
            key=lambda x: (
                1 if x["es_elegible"] else 0,
                x["nota"],
                x["goles"],
                x["asistencias"],
                x["paradas"],
                x["minutos"],
            ),
            reverse=True,
        )

    gk_sel = pool_por_pos["GK"][:1]
    df_sel = pool_por_pos["DF"][:4]
    mf_sel = pool_por_pos["MF"][:3]
    fw_sel = pool_por_pos["FW"][:3]

    return {
        "esquema": "1-4-3-3",
        "titulo": titulo_oi,
        "subtitulo": subtitulo_oi or (
            f"Mínimo {umbral_min}' disputados (50% del tramo)" if umbral_min >= 300 else "Valoración por rendimiento en actas"
        ),
        "competicion": competicion_filtro or "all",
        "umbral_minutos": umbral_min,
        "max_partidos_club": max_partidos_club,
        "lineas": {
            "fw": fw_sel,
            "mf": mf_sel,
            "df": df_sel,
            "gk": gk_sel,
        },
        "titulares": gk_sel + df_sel + mf_sel + fw_sel,
    }


def _construir_boletin_disciplinario(partidos: list[dict]) -> dict:
    """Recopila resoluciones del Comité Visual ESMS, expulsiones, lesionados y clubes más sancionados."""
    sanciones_comite = []
    expulsiones = []
    lesiones = []
    rojas_por_club: Counter = Counter()
    lesiones_por_club: Counter = Counter()

    for p in partidos:
        partido_lbl = f"{p['local_nom']} {p['marcador_str']} {p['visitante_nom']}"
        if p.get("es_sancion_comite"):
            sanciones_comite.append({
                "partido_label": partido_lbl,
                "competicion": p["competicion_nombre"],
                "ronda": p.get("ronda_etiqueta") or p["ronda"],
                "fecha_es": p["fecha_es"],
                "detalle": p.get("sancion_comite") or f"Resultado oficial fijado en {p['marcador_str']}",
                "url_reporte": p["url_reporte"],
                "local_escudo": p["local_escudo"],
                "visitante_escudo": p["visitante_escudo"],
            })

        for exp in p.get("expulsados", []):
            rojas_por_club[(exp["cod_equipo"], exp["equipo"])] += 1
            raw_n = exp.get("nombre_raw", exp["jugador"])
            expulsiones.append(_enriquecer_honor_item(
                display_name=exp["jugador"],
                raw_name=raw_n,
                cod_eq=exp["cod_equipo"],
                equipo_nom=exp["equipo"],
                partido_label=partido_lbl,
                competicion=p["competicion_nombre"],
                ronda=p.get("ronda_etiqueta") or p["ronda"],
                url_reporte=p["url_reporte"],
            ))

        for les in p.get("lesionados", []):
            lesiones_por_club[(les["cod_equipo"], les["equipo"])] += 1
            raw_n = les.get("nombre_raw", les["jugador"])
            lesiones.append(_enriquecer_honor_item(
                display_name=les["jugador"],
                raw_name=raw_n,
                cod_eq=les["cod_equipo"],
                equipo_nom=les["equipo"],
                minuto=les["minuto"],
                partido_label=partido_lbl,
                competicion=p["competicion_nombre"],
                ronda=p.get("ronda_etiqueta") or p["ronda"],
                url_reporte=p["url_reporte"],
            ))

    top_clubes_rojas = [
        {"cod_equipo": c, "equipo": eq, "escudo": f"/static/escudos/{c}.png", "rojas": cant, "url_equipo": f"/equipo/{c}"}
        for (c, eq), cant in rojas_por_club.most_common(4)
    ]
    total_incidencias = len(sanciones_comite) + len(expulsiones) + len(lesiones)
    return {
        "sanciones_comite": sanciones_comite,
        "expulsiones": expulsiones,
        "lesiones": lesiones,
        "top_clubes_rojas": top_clubes_rojas,
        "total_incidencias": total_incidencias,
    }


def _obtener_agenda_proxima(hasta_date: datetime.date) -> list[dict]:
    """
    Obtiene las próximas citas oficiales del Calendario Visual ESMS tras `hasta_date`
    con trofeo, fecha corta y enlace directo a las Previas del Diario.
    """
    try:
        from core.calendar_service import CalendarService
        eventos = CalendarService.get_calendar_events() or []
    except Exception:
        return []

    desde_iso = hasta_date.isoformat()
    hasta_ventana = (hasta_date + datetime.timedelta(days=14)).isoformat()

    proximos = [e for e in eventos if e.get("fecha", "") > desde_iso and e.get("fecha", "") <= hasta_ventana]
    if not proximos:
        proximos = [e for e in eventos if e.get("fecha", "") > desde_iso]

    agenda = []
    for ev in proximos[:6]:
        comp_slug = (ev.get("competicion") or "liga").lower()
        prensa_slug = "primera" if comp_slug == "liga" else comp_slug
        agenda.append({
            "evento": ev.get("evento", ""),
            "descripcion": ev.get("descripcion", ""),
            "competicion": comp_slug,
            "competicion_nombre": ev.get("competicion_nombre", ""),
            "icono": ev.get("icono") or "/static/trofeos/liga.png",
            "color": ev.get("color") or "#0f172a",
            "fecha_corta": ev.get("fecha_corta") or ev.get("fecha", ""),
            "fecha_texto": ev.get("fecha_texto", ""),
            "hora": ev.get("hora", "21:00"),
            "countdown_texto": ev.get("countdown_texto", ""),
            "countdown_class": ev.get("countdown_class", ""),
            "url_competicion": ev.get("url") or "/calendario",
            "url_previa": f"/prensa/{prensa_slug}#seccion-previa-siguiente",
            "url_calendario": f"/calendario?mes={ev.get('mes_numero', 1)}&anio={ev.get('anio_numero', 2026)}",
        })
    return agenda


def _construir_desglose_jugador_periodo(
    partidos: list[dict],
    cod_eq: str,
    nombre_raw: str,
    display_name: str,
    es_portero: bool = False,
) -> list[dict]:
    """Recopila la hoja de partidos reales donde destacó el Pichichi o Zamora en el período."""
    if not cod_eq or not nombre_raw:
        return []
    raw_low = nombre_raw.lower()
    nombre_low = (display_name or "").lower()
    lista = []

    for p in partidos:
        if cod_eq not in (p["local_cod"], p["visitante_cod"]):
            continue
        es_loc = (p["local_cod"] == cod_eq)
        rival_nom = p["visitante_nom"] if es_loc else p["local_nom"]
        rival_escudo = p["visitante_escudo"] if es_loc else p["local_escudo"]

        if es_portero:
            m_gk = next(
                (
                    gk for gk in p.get("porteros_activos", [])
                    if gk["cod_equipo"] == cod_eq and (
                        gk.get("nombre_raw", "").lower() == raw_low or gk["portero"].lower() == nombre_low
                    )
                ),
                None,
            )
            if m_gk:
                lista.append({
                    "competicion": p["competicion_nombre"],
                    "ronda": p["ronda"],
                    "fecha_es": p["fecha_es"],
                    "es_local": es_loc,
                    "rival_nom": rival_nom,
                    "rival_escudo": rival_escudo,
                    "marcador_str": p["marcador_str"],
                    "valor": m_gk["paradas"],
                    "etiqueta_valor": f"{m_gk['paradas']} paradas",
                    "extra": "Portería a 0" if m_gk.get("porteria_cero") else f"{m_gk['minutos']}' jugados",
                    "url_reporte": p["url_reporte"],
                })
        else:
            goles_match = sum(
                g["goles"] for g in p.get("goleadores", [])
                if g["cod_equipo"] == cod_eq and (
                    g.get("nombre_raw", "").lower() == raw_low or g["jugador"].lower() == nombre_low
                )
            )
            if goles_match > 0:
                lista.append({
                    "competicion": p["competicion_nombre"],
                    "ronda": p["ronda"],
                    "fecha_es": p["fecha_es"],
                    "es_local": es_loc,
                    "rival_nom": rival_nom,
                    "rival_escudo": rival_escudo,
                    "marcador_str": p["marcador_str"],
                    "valor": goles_match,
                    "etiqueta_valor": f"{goles_match} gol{'es' if goles_match > 1 else ''}",
                    "extra": "MVP" if (p.get("mvp_cod") == cod_eq and p.get("mvp", "").lower() == nombre_low) else "",
                    "url_reporte": p["url_reporte"],
                })
    return lista


def _construir_honor_bloque(partidos: list[dict], comp_filtro: Optional[str] = None, limite: int = 5) -> dict:
    """Calcula Top Goleadores, Porteros, Asistentes y MVPs con etiqueta de competición."""
    pool = [p for p in partidos if not comp_filtro or p["competicion"] == comp_filtro]
    club_pj: Counter = Counter()
    for p in pool:
        club_pj[(p["competicion"], p["local_cod"])] += 1
        club_pj[(p["competicion"], p["visitante_cod"])] += 1

    conteo_goleadores: Counter = Counter()
    partidos_goleador: Counter = Counter()
    meta_goleador: dict[tuple[str, str], tuple[str, str, str, str]] = {}
    for p in pool:
        c_badge = _etiqueta_div_corta(p["competicion"])
        c_color = p.get("competicion_color", "#475569")
        for g in p["goleadores"]:
            clave = (g["jugador"], g["cod_equipo"])
            conteo_goleadores[clave] += g["goles"]
            partidos_goleador[clave] += 1
            meta_goleador[clave] = (g.get("nombre_raw", g["jugador"]), g["equipo"], c_badge, c_color)

    top_goleadores = [
        _enriquecer_honor_item(
            display_name=jug,
            raw_name=meta_goleador[(jug, cod_eq)][0],
            cod_eq=cod_eq,
            equipo_nom=meta_goleador[(jug, cod_eq)][1],
            campo_nombre="jugador",
            goles=cant,
            partidos=partidos_goleador[(jug, cod_eq)],
            competicion_badge=meta_goleador[(jug, cod_eq)][2],
            competicion_color=meta_goleador[(jug, cod_eq)][3],
        )
        for (jug, cod_eq), cant in conteo_goleadores.most_common(limite)
    ]

    conteo_paradas: Counter = Counter()
    porterias_cero_gk: Counter = Counter()
    meta_portero: dict[tuple[str, str], tuple[str, str, str, str]] = {}
    for p in pool:
        c_badge = _etiqueta_div_corta(p["competicion"])
        c_color = p.get("competicion_color", "#475569")
        for gk in p.get("porteros_activos", []):
            clave = (gk["portero"], gk["cod_equipo"])
            conteo_paradas[clave] += gk["paradas"]
            if gk.get("porteria_cero"):
                porterias_cero_gk[clave] += 1
            meta_portero[clave] = (gk.get("nombre_raw", gk["portero"]), gk["equipo"], c_badge, c_color)

    top_porteros = [
        _enriquecer_honor_item(
            display_name=port,
            raw_name=meta_portero[(port, cod_eq)][0],
            cod_eq=cod_eq,
            equipo_nom=meta_portero[(port, cod_eq)][1],
            campo_nombre="portero",
            paradas=cant,
            porterias_cero=porterias_cero_gk[(port, cod_eq)],
            competicion_badge=meta_portero[(port, cod_eq)][2],
            competicion_color=meta_portero[(port, cod_eq)][3],
        )
        for (port, cod_eq), cant in conteo_paradas.most_common(limite)
    ]

    conteo_asistentes: Counter = Counter()
    meta_asistente: dict[tuple[str, str], tuple[str, str, str, str]] = {}
    for p in pool:
        c_badge = _etiqueta_div_corta(p["competicion"])
        c_color = p.get("competicion_color", "#475569")
        for a in p.get("asistentes", []):
            clave = (a["jugador"], a["cod_equipo"])
            conteo_asistentes[clave] += a["asistencias"]
            meta_asistente[clave] = (a.get("nombre_raw", a["jugador"]), a["equipo"], c_badge, c_color)

    top_asistentes = [
        _enriquecer_honor_item(
            display_name=jug,
            raw_name=meta_asistente[(jug, cod_eq)][0],
            cod_eq=cod_eq,
            equipo_nom=meta_asistente[(jug, cod_eq)][1],
            campo_nombre="jugador",
            asistencias=cant,
            competicion_badge=meta_asistente[(jug, cod_eq)][2],
            competicion_color=meta_asistente[(jug, cod_eq)][3],
        )
        for (jug, cod_eq), cant in conteo_asistentes.most_common(limite)
    ]

    conteo_mvps: Counter = Counter()
    goles_por_mvp: Counter = Counter()
    meta_mvp: dict[tuple[str, str], tuple[str, str, str, str]] = {}
    for p in pool:
        if p.get("mvp") and p.get("mvp_cod"):
            c_badge = _etiqueta_div_corta(p["competicion"])
            c_color = p.get("competicion_color", "#475569")
            clave = (p["mvp"], p["mvp_cod"])
            conteo_mvps[clave] += 1
            meta_mvp[clave] = (p.get("mvp_raw") or p["mvp"], p.get("mvp_equipo") or "", c_badge, c_color)
            goles_por_mvp[clave] += sum(
                g["goles"] for g in p["goleadores"] if g["jugador"] == p["mvp"] and g["cod_equipo"] == p["mvp_cod"]
            )

    top_mvps_ordenados = sorted(
        conteo_mvps.items(),
        key=lambda kv: (kv[1], goles_por_mvp[kv[0]], kv[0][0]),
        reverse=True,
    )[:limite]
    top_mvps = [
        _enriquecer_honor_item(
            display_name=jug,
            raw_name=meta_mvp[(jug, cod_eq)][0],
            cod_eq=cod_eq,
            equipo_nom=meta_mvp[(jug, cod_eq)][1],
            campo_nombre="jugador",
            mvps=cant,
            goles_mvp=goles_por_mvp[(jug, cod_eq)],
            competicion_badge=meta_mvp[(jug, cod_eq)][2],
            competicion_color=meta_mvp[(jug, cod_eq)][3],
        )
        for (jug, cod_eq), cant in top_mvps_ordenados
    ]
    return {
        "top_goleadores": top_goleadores,
        "top_porteros": top_porteros,
        "top_asistentes": top_asistentes,
        "top_mvps": top_mvps,
    }


def _calcular_metricas_partidos(partidos: list[dict], max_visibles: int = 320) -> dict:
    """Calcula de forma unificada KPIs, 1-X-2, rankings 4x, Once Ideal, Boletín y crónicas base."""
    total_partidos = len(partidos)
    total_goles = sum(p["total_goles"] for p in partidos)
    promedio_goles = round(total_goles / total_partidos, 2) if total_partidos > 0 else 0.0
    total_rojas = sum(len(p["expulsados"]) for p in partidos)
    total_sanciones = sum(1 for p in partidos if p["es_sancion_comite"])
    total_penaltis = sum(1 for p in partidos if p.get("es_penaltis"))
    total_prorrogas = sum(1 for p in partidos if p.get("es_prorroga"))

    vic_loc = sum(1 for p in partidos if p["goles_l"] > p["goles_v"])
    empates = sum(1 for p in partidos if p["goles_l"] == p["goles_v"])
    vic_vis = sum(1 for p in partidos if p["goles_v"] > p["goles_l"])
    if total_partidos > 0:
        pct_1 = round((vic_loc / total_partidos) * 100.0, 1)
        pct_x = round((empates / total_partidos) * 100.0, 1)
        pct_2 = round(100.0 - pct_1 - pct_x, 1)
    else:
        pct_1 = pct_x = pct_2 = 0.0
    signos_1x2 = {
        "victorias_local": vic_loc,
        "empates": empates,
        "victorias_visitante": vic_vis,
        "pct_1": pct_1,
        "pct_x": pct_x,
        "pct_2": pct_2,
    }

    comp_counter = Counter(p["competicion"] for p in partidos)
    desglose_competiciones = []
    for comp_key in sorted(comp_counter.keys(), key=lambda k: (_COMP_ORDER.get(k, 99), k)):
        ps_comp = [p for p in partidos if p["competicion"] == comp_key]
        g_comp = sum(p["total_goles"] for p in ps_comp)
        r_comp = sum(len(p["expulsados"]) for p in ps_comp)
        s_comp = sum(1 for p in ps_comp if p["es_sancion_comite"])
        meta = _META_COMPETICIONES.get(comp_key, {
            "slug": comp_key.lower(),
            "nombre": comp_key,
            "trofeo": "/static/trofeos/liga.png",
            "color": "#475569",
        })
        desglose_competiciones.append({
            "competicion": comp_key,
            "slug": meta["slug"],
            "nombre": meta["nombre"],
            "trofeo": meta["trofeo"],
            "color": meta["color"],
            "partidos": len(ps_comp),
            "goles": g_comp,
            "media_goles": round(g_comp / len(ps_comp), 2) if ps_comp else 0.0,
            "rojas": r_comp,
            "sanciones": s_comp,
            "pct_goles": round((g_comp / total_goles) * 100.0, 1) if total_goles > 0 else 0.0,
            "url_prensa": f"/prensa/{meta['slug']}",
        })

    honor_global = _construir_honor_bloque(partidos)
    top_goleadores = honor_global["top_goleadores"]
    top_porteros = honor_global["top_porteros"]
    top_asistentes = honor_global["top_asistentes"]
    top_mvps = honor_global["top_mvps"]

    partidos_deportivos = [p for p in partidos if not p["es_sancion_comite"]]
    pool_estrella = partidos_deportivos if partidos_deportivos else partidos
    partidos_ordenados_drama = sorted(
        pool_estrella,
        key=lambda x: (x["drama_score"], x["total_goles"]),
        reverse=True,
    )
    partido_estrella = partidos_ordenados_drama[0] if partidos_ordenados_drama else None
    batacazo, batacazo_es_sorpresa = _seleccionar_batacazo(partidos, partido_estrella)

    partido_tension = None
    tipo_tension = "intensidad"
    con_rojas = [p for p in partidos if p["expulsados"]]
    if con_rojas:
        partido_tension = max(con_rojas, key=lambda x: (len(x["expulsados"]), x["amarillas_totales"], x["drama_score"]))
        tipo_tension = "expulsiones"
    elif total_sanciones > 0:
        con_sancion = [p for p in partidos if p["es_sancion_comite"]]
        partido_tension = con_sancion[0]
        tipo_tension = "comite"
    elif len(partidos) > 2:
        candidatos_int = [p for p in partidos if p not in (partido_estrella, batacazo)]
        if candidatos_int:
            partido_tension = max(candidatos_int, key=lambda x: (x["amarillas_totales"], x["drama_score"]))
            tipo_tension = "intensidad"

    once_ideal = _construir_once_ideal_periodo(partidos)
    boletin_disciplinario = _construir_boletin_disciplinario(partidos)

    partidos_visibles = [
        {k: v for k, v in p.items() if k != "actuaciones"}
        for p in partidos[:max_visibles]
    ]
    grupos_partidos = _agrupar_partidos_por_ronda(partidos_visibles)

    return {
        "total_partidos": total_partidos,
        "total_goles": total_goles,
        "promedio_goles": promedio_goles,
        "total_rojas": total_rojas,
        "total_sanciones": total_sanciones,
        "total_penaltis": total_penaltis,
        "total_prorrogas": total_prorrogas,
        "total_competiciones": len(comp_counter),
        "distribucion_competiciones": dict(comp_counter),
        "desglose_competiciones": desglose_competiciones,
        "signos_1x2": signos_1x2,
        "top_goleadores": top_goleadores,
        "top_porteros": top_porteros,
        "top_asistentes": top_asistentes,
        "top_mvps": top_mvps,
        "once_ideal": once_ideal,
        "boletin_disciplinario": boletin_disciplinario,
        "partido_estrella": partido_estrella,
        "batacazo": batacazo,
        "batacazo_es_sorpresa": batacazo_es_sorpresa,
        "partido_tension": partido_tension,
        "tipo_tension": tipo_tension,
        "partidos_visibles": partidos_visibles,
        "grupos_partidos": grupos_partidos,
    }


def _construir_eventos_comunes(
    metricas: dict,
    art_periodo: str,
    cat_estrella: str,
    tag_upper: str,
) -> list[dict]:
    """Construye el bloque común de crónicas secundarias reutilizado por los 5 informes."""
    eventos: list[dict] = []
    partido_estrella = metricas["partido_estrella"]
    batacazo = metricas["batacazo"]
    batacazo_es_sorpresa = metricas["batacazo_es_sorpresa"]
    partido_tension = metricas["partido_tension"]
    tipo_tension = metricas["tipo_tension"]
    top_goleadores = metricas["top_goleadores"]
    top_porteros = metricas["top_porteros"]
    pichichi_estrella = top_goleadores[0] if top_goleadores else {"jugador": "El Colectivo", "goles": 0, "equipo": "", "cod_equipo": ""}
    zamora_estrella = top_porteros[0] if top_porteros else {"portero": "Los Cerrojeros", "paradas": 0, "equipo": "", "cod_equipo": ""}

    if partido_estrella:
        pe_tit = (
            f"Alternativas y ritmo en las áreas: {partido_estrella['local_nom']} y "
            f"{partido_estrella['visitante_nom']} firman el duelo {art_periodo} ({partido_estrella['marcador_str']})"
        )
        pe_sub = (
            f"Un encuentro vibrante con {partido_estrella['total_goles']} goles y fases de dominio repartidas "
            f"en {partido_estrella['competicion_nombre']} ({partido_estrella.get('ronda_etiqueta') or partido_estrella['ronda']})."
        )
        eventos.append({
            "id": "partido-estrella",
            "categoria": cat_estrella,
            "kicker": f"CRÓNICA DESTACADA • {partido_estrella['competicion'].upper()} ({partido_estrella.get('ronda_etiqueta') or partido_estrella['ronda']})",
            "titular": pe_tit,
            "subtitulo": pe_sub,
            "icono": "fa-fire-flame-curved",
            "badge_color": "#d97706",
            "tag": "Partido Destacado",
            "tiempo_lectura": "5 min",
            "autor": "Enviado Especial",
            "partido_data": {k: v for k, v in partido_estrella.items() if k != "actuaciones"},
            "pie_de_foto": f"El cruce entre {partido_estrella['local_nom']} y {partido_estrella['visitante_nom']} dejó {partido_estrella['total_goles']} tantos.",
        })

    if batacazo:
        if batacazo["goles_v"] > batacazo["goles_l"]:
            ganador_bt, perdedor_bt = batacazo["visitante_nom"], batacazo["local_nom"]
        elif batacazo["goles_l"] > batacazo["goles_v"]:
            ganador_bt, perdedor_bt = batacazo["local_nom"], batacazo["visitante_nom"]
        else:
            ganador_bt, perdedor_bt = batacazo.get("ganador_nom") or batacazo["visitante_nom"], batacazo.get("perdedor_nom") or batacazo["local_nom"]

        if batacazo_es_sorpresa:
            bt_tit = f"Sorpresa en el campo: {ganador_bt} rompe los pronósticos ante {perdedor_bt} ({batacazo['marcador_str']})"
            bt_sub = "Un planteamiento ordenado y eficaz en ambas áreas permitió dar la campanada frente a un rival superior en el ranking."
            bt_tag = "Sorpresa del Tramo"
            bt_kicker = f"EL BATACAZO • {batacazo['competicion'].upper()}"
        else:
            bt_tit = f"Golpe de autoridad: {ganador_bt} impone su ley frente a {perdedor_bt} ({batacazo['marcador_str']})"
            bt_sub = "Solidez competitiva y pegada en los metros finales para firmar una victoria de peso."
            bt_tag = "Golpe de Autoridad"
            bt_kicker = f"RESULTADO CLAVE • {batacazo['competicion'].upper()}"

        eventos.append({
            "id": "gran-batacazo",
            "categoria": "RESULTADO DESTACADO",
            "kicker": bt_kicker,
            "titular": bt_tit,
            "subtitulo": bt_sub,
            "icono": "fa-bolt-lightning",
            "badge_color": "#0284c7",
            "tag": bt_tag,
            "tiempo_lectura": "4 min",
            "autor": "Redacción Análisis Táctico",
            "partido_data": {k: v for k, v in batacazo.items() if k != "actuaciones"},
            "es_sorpresa_real": batacazo_es_sorpresa,
            "pie_de_foto": f"El {batacazo['marcador_str']} fue uno de los resultados de mayor impacto competitivo.",
        })

    if pichichi_estrella and pichichi_estrella["goles"] > 0:
        pi_tit = f"Eficacia en el área: {pichichi_estrella['jugador']} suma {pichichi_estrella['goles']} goles y lidera a los realizadores"
        pi_sub = f"El atacante de {pichichi_estrella['equipo']} sostuvo la producción ofensiva de su equipo con enorme acierto en el remate."
        eventos.append({
            "id": "el-pichichi",
            "categoria": "NOMBRE PROPIO",
            "kicker": f"GOLEADOR LÍDER • {tag_upper}",
            "titular": pi_tit,
            "subtitulo": pi_sub,
            "icono": "fa-bullseye",
            "badge_color": "#16a34a",
            "tag": "Bota de Oro",
            "tiempo_lectura": "3 min",
            "autor": "Sección Análisis y Datos",
            "jugador_data": pichichi_estrella,
            "pie_de_foto": f"{pichichi_estrella['jugador']} ({pichichi_estrella['equipo']}), máximo anotador con {pichichi_estrella['goles']} tantos.",
        })

    if zamora_estrella and zamora_estrella["paradas"] > 0:
        za_tit = f"Solvencia bajo los palos: {zamora_estrella['portero']} firma {zamora_estrella['paradas']} paradas de mérito"
        za_sub = f"Las intervenciones del guardameta de {zamora_estrella['equipo']} resultaron decisivas para sostener a su bloque."
        eventos.append({
            "id": "muro-infranqueable",
            "categoria": "RENDIMIENTO DEFENSIVO",
            "kicker": f"GUARDAMETA LÍDER • {tag_upper}",
            "titular": za_tit,
            "subtitulo": za_sub,
            "icono": "fa-shield-halved",
            "badge_color": "#0d9488",
            "tag": "Guante de Oro",
            "tiempo_lectura": "3 min",
            "autor": "Sección Análisis de Porteros",
            "portero_data": zamora_estrella,
            "pie_de_foto": f"{zamora_estrella['portero']} acumuló {zamora_estrella['paradas']} intervenciones bajo palos.",
        })

    if partido_tension:
        if tipo_tension == "expulsiones":
            n_roj = len(partido_tension["expulsados"])
            exp_phrase = "1 expulsión marca" if n_roj == 1 else f"{n_roj} expulsiones marcan"
            te_tit = (
                f"Tensión al límite: {exp_phrase} el cruce entre "
                f"{partido_tension['local_nom']} y {partido_tension['visitante_nom']} ({partido_tension['marcador_str']})"
            )
            te_sub = "La inferioridad numérica y las interrupciones condicionaron el guion táctico del encuentro."
            te_tag = "Acta Disciplinaria"
            te_kicker = f"MÁXIMA TENSIÓN • {n_roj} TARJETA{'S' if n_roj > 1 else ''} ROJA{'S' if n_roj > 1 else ''}"
        elif tipo_tension == "comite":
            te_tit = (
                f"Resolución del Comité Visual ESMS: sanción administrativa en el "
                f"{partido_tension['local_nom']} - {partido_tension['visitante_nom']} ({partido_tension['marcador_str']})"
            )
            te_sub = partido_tension.get("sancion_comite") or "El Comité de Competición fijó el marcador oficial tras revisar el acta."
            te_tag = "Comité Visual ESMS"
            te_kicker = f"BOLETÍN OFICIAL • {partido_tension['competicion'].upper()}"
        else:
            am_tot = partido_tension["amarillas_totales"]
            te_tit = (
                f"Pulso físico sin tregua entre {partido_tension['local_nom']} y "
                f"{partido_tension['visitante_nom']} ({partido_tension['marcador_str']})"
            )
            te_sub = f"Encuentro de alta disputa territorial saldado con {am_tot} amonestaciones en la medular."
            te_tag = "Duelo Intenso"
            te_kicker = f"PULSO DE ALTA INTENSIDAD • {partido_tension['competicion'].upper()}"

        eventos.append({
            "id": "tension-maxima",
            "categoria": "CRÓNICA DISCIPLINARIA" if tipo_tension != "comite" else "BOLETÍN DEL COMITÉ",
            "kicker": te_kicker,
            "titular": te_tit,
            "subtitulo": te_sub,
            "icono": "fa-triangle-exclamation" if tipo_tension != "comite" else "fa-gavel",
            "badge_color": "#991b1b",
            "tag": te_tag,
            "tiempo_lectura": "4 min",
            "autor": "Redacción Deportes",
            "partido_data": {k: v for k, v in partido_tension.items() if k != "actuaciones"},
            "tipo_tension": tipo_tension,
            "pie_de_foto": (
                f"El encuentro entre {partido_tension['local_nom']} y {partido_tension['visitante_nom']} "
                f"cerró con marcador oficial {partido_tension['marcador_str']}."
            ),
        })

    return eventos


def _zona_clasificacion(division: int, puesto: int, es_fin_liga: bool = False) -> tuple[str, str, str]:
    """Devuelve `(clase_css, sigla, nombre_zona)` para un puesto en Primera o Segunda División."""
    if division == 1:
        if puesto == 1:
            return ("zone-champ", "CAMP", "Campeón de Liga" if es_fin_liga else "Campeón Invierno")
        if 2 <= puesto <= 4:
            return ("zone-ucl", "UCL", "Champions League")
        if 5 <= puesto <= 6:
            return ("zone-uel", "UEL", "Europa League")
        if puesto == 7:
            return ("zone-uecl", "UECL", "Conference League")
        if 13 <= puesto <= 14:
            return ("zone-ply", "POUT", "Playout Permanencia")
        if puesto >= 15:
            return ("zone-rel", "DESC", "Descenso Directo")
        return ("zone-mid", "PERM", "Zona Media")
    if puesto <= 2:
        return ("zone-asc", "ASC", "Campeón · Ascenso" if puesto == 1 else "Ascenso Directo")
    if 3 <= puesto <= 4:
        return ("zone-semi", "SEM", "Playoff Semis")
    if 5 <= puesto <= 8:
        return ("zone-cua", "CUA", "Playoff Cuartos")
    return ("zone-mid", "PERM", "Permanencia")


def _calcular_tabla_liga_desde_partidos(
    partidos_div: list[dict],
    division: int,
    es_fin_liga: bool = False,
) -> list[dict]:
    """Construye la clasificación Visual ESMS exacta (general, local y visitante) a partir de actas parseadas."""
    stats = {
        cod: {
            "id": cod,
            "nombre": info["nombre"],
            "color": info.get("color", "#0f172a"),
            "escudo": f"/static/escudos/{cod}.png",
            "url_equipo": f"/equipo/{cod}",
            "pj": 0, "pg": 0, "pe": 0, "pp": 0,
            "gf": 0, "gc": 0, "dif": 0, "pts": 0,
            "casa": {"pj": 0, "pg": 0, "pe": 0, "pp": 0, "gf": 0, "gc": 0, "dif": 0, "pts": 0},
            "fuera": {"pj": 0, "pg": 0, "pe": 0, "pp": 0, "gf": 0, "gc": 0, "dif": 0, "pts": 0},
            "historial": [],
        }
        for cod, info in equipos_liga.items()
        if info.get("division") == division
    }

    vistos: set[tuple[int, str, str]] = set()
    for p in partidos_div:
        loc, vis = p["local_cod"], p["visitante_cod"]
        jn = int(p.get("jornada_num") or 0)
        clave = (jn, loc, vis)
        if loc not in stats or vis not in stats or clave in vistos:
            continue
        vistos.add(clave)
        gl, gv = int(p["goles_l"]), int(p["goles_v"])

        stats[loc]["pj"] += 1
        stats[vis]["pj"] += 1
        stats[loc]["gf"] += gl
        stats[loc]["gc"] += gv
        stats[vis]["gf"] += gv
        stats[vis]["gc"] += gl
        stats[loc]["dif"] += (gl - gv)
        stats[vis]["dif"] += (gv - gl)

        stats[loc]["casa"]["pj"] += 1
        stats[loc]["casa"]["gf"] += gl
        stats[loc]["casa"]["gc"] += gv
        stats[loc]["casa"]["dif"] += (gl - gv)

        stats[vis]["fuera"]["pj"] += 1
        stats[vis]["fuera"]["gf"] += gv
        stats[vis]["fuera"]["gc"] += gl
        stats[vis]["fuera"]["dif"] += (gv - gl)

        if gl > gv:
            stats[loc]["pg"] += 1
            stats[loc]["pts"] += 3
            stats[vis]["pp"] += 1
            stats[loc]["casa"]["pg"] += 1
            stats[loc]["casa"]["pts"] += 3
            stats[vis]["fuera"]["pp"] += 1
            rl, rv = "V", "D"
        elif gl < gv:
            stats[vis]["pg"] += 1
            stats[vis]["pts"] += 3
            stats[loc]["pp"] += 1
            stats[vis]["fuera"]["pg"] += 1
            stats[vis]["fuera"]["pts"] += 3
            stats[loc]["casa"]["pp"] += 1
            rl, rv = "D", "V"
        else:
            stats[loc]["pe"] += 1
            stats[loc]["pts"] += 1
            stats[vis]["pe"] += 1
            stats[vis]["pts"] += 1
            stats[loc]["casa"]["pe"] += 1
            stats[loc]["casa"]["pts"] += 1
            stats[vis]["fuera"]["pe"] += 1
            stats[vis]["fuera"]["pts"] += 1
            rl, rv = "E", "E"

        stats[loc]["historial"].append({"j": jn, "res": rl})
        stats[vis]["historial"].append({"j": jn, "res": rv})

    tabla = sorted(stats.values(), key=lambda x: (-x["pts"], -x["dif"], -x["gf"], x["nombre"]))
    for idx, row in enumerate(tabla, 1):
        row["puesto"] = idx
        hist = sorted(row["historial"], key=lambda h: h["j"])
        row["racha"] = [h["res"] for h in hist[-5:]]
        row["rendimiento"] = round((row["pts"] / (row["pj"] * 3)) * 100.0, 1) if row["pj"] > 0 else 0.0
        z_cls, z_tag, z_nom = _zona_clasificacion(division, idx, es_fin_liga=es_fin_liga)
        row["zona_clase"] = z_cls
        row["zona_tag"] = z_tag
        row["zona_nombre"] = z_nom
    return tabla


def _construir_datos_division_vuelta(
    division: int,
    partidos_acumulados: list[dict],
    partidos_tramo: list[dict],
    es_segunda_vuelta: bool,
    tabla_j15_map: Optional[dict[str, dict]] = None,
) -> dict:
    """Genera tabla oficial, superlativos colectivos y veredictos de zona de una división."""
    comp_dir = "Primera" if division == 1 else "Segunda"
    meta = _META_COMPETICIONES[comp_dir]
    ps_acum = [p for p in partidos_acumulados if p["competicion"] == comp_dir]
    ps_tramo = [p for p in partidos_tramo if p["competicion"] == comp_dir]

    tabla = _calcular_tabla_liga_desde_partidos(ps_acum, division, es_fin_liga=es_segunda_vuelta)
    tabla_tramo = _calcular_tabla_liga_desde_partidos(ps_tramo, division, es_fin_liga=False)
    tramo_map = {r["id"]: r for r in tabla_tramo}

    for row in tabla:
        rt = tramo_map.get(row["id"], {})
        row["pts_tramo"] = rt.get("pts", row["pts"])
        row["pg_tramo"] = rt.get("pg", row["pg"])
        row["pe_tramo"] = rt.get("pe", row["pe"])
        row["pp_tramo"] = rt.get("pp", row["pp"])
        row["gf_tramo"] = rt.get("gf", row["gf"])
        row["gc_tramo"] = rt.get("gc", row["gc"])
        row["dif_tramo"] = rt.get("dif", row["dif"])
        if es_segunda_vuelta and tabla_j15_map and row["id"] in tabla_j15_map:
            prev = tabla_j15_map[row["id"]]
            row["puesto_j15"] = prev["puesto"]
            row["pts_j15"] = prev["pts"]
            row["delta_puesto"] = prev["puesto"] - row["puesto"]
        else:
            row["puesto_j15"] = row["puesto"]
            row["pts_j15"] = row["pts"]
            row["delta_puesto"] = 0

    lider = tabla[0] if tabla else None
    sublider = tabla[1] if len(tabla) > 1 else None
    rey_tramo = tabla_tramo[0] if tabla_tramo else lider
    con_partidos_tramo = [r for r in tabla_tramo if r["pj"] > 0] or tabla
    mejor_ataque = max(con_partidos_tramo, key=lambda r: (r["gf"], r["dif"], r["pts"]))
    mejor_defensa = min(con_partidos_tramo, key=lambda r: (r["gc"], -r["pts"], -r["dif"]))
    mejor_local = max(con_partidos_tramo, key=lambda r: (r["casa"]["pts"], r["casa"]["dif"], r["casa"]["gf"]))
    mejor_visitante = max(con_partidos_tramo, key=lambda r: (r["fuera"]["pts"], r["fuera"]["dif"], r["fuera"]["gf"]))

    mayor_remontada = None
    if es_segunda_vuelta and tabla:
        mayor_remontada = max(tabla, key=lambda r: (r["delta_puesto"], r["pts_tramo"], -r["puesto"]))

    superlativos = []
    if lider:
        ventaja = f"+{lider['pts'] - sublider['pts']} pts sobre {sublider['nombre']}" if sublider else f"{lider['pts']} pts"
        tit_lider = (
            ("Campeón de Liga" if division == 1 else "Campeón de Segunda")
            if es_segunda_vuelta
            else ("Campeón de Invierno" if division == 1 else "Líder de Invierno")
        )
        superlativos.append({
            "titulo": tit_lider,
            "valor": f"{lider['pts']} pts ({lider['pg']}V-{lider['pe']}E-{lider['pp']}D)",
            "detalle": ventaja,
            "equipo": lider["nombre"],
            "escudo": lider["escudo"],
            "color": lider["color"],
            "icono": "fa-crown",
            "url_equipo": lider["url_equipo"],
        })

    if es_segunda_vuelta and rey_tramo:
        superlativos.append({
            "titulo": "Rey de la 2ª Vuelta",
            "valor": f"{rey_tramo['pts']} pts en J16–J30",
            "detalle": f"{rey_tramo['pg']}V · {rey_tramo['pe']}E · {rey_tramo['pp']}D (DG {rey_tramo['dif']:+d})",
            "equipo": rey_tramo["nombre"],
            "escudo": rey_tramo["escudo"],
            "color": rey_tramo["color"],
            "icono": "fa-rocket",
            "url_equipo": rey_tramo["url_equipo"],
        })

    if es_segunda_vuelta and mayor_remontada and mayor_remontada["delta_puesto"] > 0:
        superlativos.append({
            "titulo": "Mayor Remontada",
            "valor": f"+{mayor_remontada['delta_puesto']} puestos ({mayor_remontada['puesto_j15']}º → {mayor_remontada['puesto']}º)",
            "detalle": f"{mayor_remontada['pts_tramo']} pts sumados en el tramo decisivo",
            "equipo": mayor_remontada["nombre"],
            "escudo": mayor_remontada["escudo"],
            "color": mayor_remontada["color"],
            "icono": "fa-arrow-trend-up",
            "url_equipo": mayor_remontada["url_equipo"],
        })

    superlativos.extend([
        {
            "titulo": "Mejor Ataque" + (" (J16–J30)" if es_segunda_vuelta else ""),
            "valor": f"{mejor_ataque['gf']} goles ({round(mejor_ataque['gf'] / max(1, mejor_ataque['pj']), 2)}/p)",
            "detalle": f"{mejor_ataque['pts']} pts en el tramo analizado",
            "equipo": mejor_ataque["nombre"],
            "escudo": mejor_ataque["escudo"],
            "color": mejor_ataque["color"],
            "icono": "fa-fire",
            "url_equipo": mejor_ataque["url_equipo"],
        },
        {
            "titulo": "Muralla Defensiva" + (" (J16–J30)" if es_segunda_vuelta else ""),
            "valor": f"{mejor_defensa['gc']} encajados ({round(mejor_defensa['gc'] / max(1, mejor_defensa['pj']), 2)}/p)",
            "detalle": f"{mejor_defensa['gf']} a favor en {mejor_defensa['pj']} jornadas",
            "equipo": mejor_defensa["nombre"],
            "escudo": mejor_defensa["escudo"],
            "color": mejor_defensa["color"],
            "icono": "fa-shield",
            "url_equipo": mejor_defensa["url_equipo"],
        },
        {
            "titulo": "Fortín Local" + (" (J16–J30)" if es_segunda_vuelta else ""),
            "valor": f"{mejor_local['casa']['pts']} pts en casa",
            "detalle": f"{mejor_local['casa']['pg']}V-{mejor_local['casa']['pe']}E-{mejor_local['casa']['pp']}D ({mejor_local['casa']['gf']}:{mejor_local['casa']['gc']})",
            "equipo": mejor_local["nombre"],
            "escudo": mejor_local["escudo"],
            "color": mejor_local["color"],
            "icono": "fa-house",
            "url_equipo": mejor_local["url_equipo"],
        },
        {
            "titulo": "Mejor Visitante" + (" (J16–J30)" if es_segunda_vuelta else ""),
            "valor": f"{mejor_visitante['fuera']['pts']} pts fuera",
            "detalle": f"{mejor_visitante['fuera']['pg']}V-{mejor_visitante['fuera']['pe']}E-{mejor_visitante['fuera']['pp']}D ({mejor_visitante['fuera']['gf']}:{mejor_visitante['fuera']['gc']})",
            "equipo": mejor_visitante["nombre"],
            "escudo": mejor_visitante["escudo"],
            "color": mejor_visitante["color"],
            "icono": "fa-plane-departure",
            "url_equipo": mejor_visitante["url_equipo"],
        },
    ])

    # Índice disciplinario por club para Premio Fair Play del tramo
    disc_club = {r["id"]: {"rojas": 0, "amarillas": 0, "pj": r["pj"]} for r in con_partidos_tramo}
    for p_tr in ps_tramo:
        for exp in p_tr.get("expulsados", []):
            if exp["cod_equipo"] in disc_club:
                disc_club[exp["cod_equipo"]]["rojas"] += 1
        # Aproximación directa desde amarillas por partido repartida por acta si no hay desglose por lado
        # (usando actuaciones si disponibles)
        acts_tr = p_tr.get("actuaciones", [])
        if acts_tr:
            for ac in acts_tr:
                if ac["cod_equipo"] in disc_club:
                    disc_club[ac["cod_equipo"]]["amarillas"] += int(ac.get("amarillas") or 0)
    fp_cod = min(
        disc_club.keys(),
        key=lambda c: (
            disc_club[c]["rojas"] * 3 + disc_club[c]["amarillas"],
            -next((r["pts"] for r in con_partidos_tramo if r["id"] == c), 0),
        ),
    ) if disc_club else None
    fair_play_row = next((r for r in tabla if r["id"] == fp_cod), None)
    if fair_play_row and fp_cod:
        d_fp = disc_club[fp_cod]
        superlativos.append({
            "titulo": "Premio Fair Play",
            "valor": f"{d_fp['rojas']} rojas · {d_fp['amarillas']} amarillas",
            "detalle": f"Índice disciplinario más limpio de {meta['nombre']}",
            "equipo": fair_play_row["nombre"],
            "escudo": fair_play_row["escudo"],
            "color": fair_play_row["color"],
            "icono": "fa-handshake",
            "url_equipo": fair_play_row["url_equipo"],
        })

    honor_div = _construir_honor_bloque(ps_tramo, limite=5)
    pichichi_div = honor_div["top_goleadores"][0] if honor_div["top_goleadores"] else None
    zamora_div = honor_div["top_porteros"][0] if honor_div["top_porteros"] else None

    veredictos = []
    if division == 1 and len(tabla) >= 16:
        veredictos = [
            {"label": "Champions (1º–4º)", "equipos": ", ".join(r["nombre"] for r in tabla[:4]), "clase": "zone-ucl"},
            {"label": "Europa & Conf. (5º–7º)", "equipos": ", ".join(r["nombre"] for r in tabla[4:7]), "clase": "zone-uel"},
            {"label": "Playout (13º–14º)", "equipos": ", ".join(r["nombre"] for r in tabla[12:14]), "clase": "zone-ply"},
            {"label": "Descenso (15º–16º)", "equipos": ", ".join(r["nombre"] for r in tabla[14:16]), "clase": "zone-rel"},
        ]
    elif division == 2 and len(tabla) >= 8:
        veredictos = [
            {"label": "Ascenso Directo (1º–2º)", "equipos": ", ".join(r["nombre"] for r in tabla[:2]), "clase": "zone-asc"},
            {"label": "Playoff Semis (3º–4º)", "equipos": ", ".join(r["nombre"] for r in tabla[2:4]), "clase": "zone-semi"},
            {"label": "Playoff Cuartos (5º–8º)", "equipos": ", ".join(r["nombre"] for r in tabla[4:8]), "clase": "zone-cua"},
        ]

    return {
        "division": division,
        "competicion": comp_dir,
        "slug": meta["slug"],
        "nombre": meta["nombre"],
        "trofeo": meta["trofeo"],
        "color": meta["color"],
        "url_competicion": f"/{meta['slug']}",
        "tabla": tabla,
        "tabla_tramo": tabla_tramo,
        "lider": lider,
        "sublider": sublider,
        "rey_tramo": rey_tramo,
        "mayor_remontada": mayor_remontada,
        "mejor_ataque": mejor_ataque,
        "mejor_defensa": mejor_defensa,
        "fair_play": fair_play_row,
        "pichichi_div": pichichi_div,
        "zamora_div": zamora_div,
        "honor_div": honor_div,
        "superlativos": superlativos,
        "veredictos": veredictos,
    }


def _construir_resumen_bloqueado(norm_periodo: str, disponibilidad: dict) -> dict:
    """Payload seguro cuando una edición especial aún no ha cumplido su hito de desbloqueo."""
    info = disponibilidad["por_slug"].get(norm_periodo, {})
    tit_map = {
        "primera-vuelta": "Especial Primera Vuelta",
        "segunda-vuelta": "Especial Segunda Vuelta",
        "playoffs": "Especial Playoffs y Playout",
    }
    return {
        "status": "locked",
        "periodo": norm_periodo,
        "offset": 0,
        "has_older": False,
        "titulo_periodo": tit_map.get(norm_periodo, "Edición Especial"),
        "etiqueta_rango": info.get("subtitulo", "Edición en preparación"),
        "fecha_desde": "-",
        "fecha_hasta": "-",
        "requisito_desbloqueo": info.get("requisito", "Pendiente de disputarse la ronda clave."),
        "icono_bloqueo": info.get("icono", "fa-lock"),
        "disponibilidad_especial": disponibilidad,
        "total_partidos": 0,
        "total_goles": 0,
        "promedio_goles": 0.0,
        "total_rojas": 0,
        "total_sanciones": 0,
        "total_competiciones": 0,
        "desglose_competiciones": [],
        "comparativa": {"has_prev": False},
        "signos_1x2": {"victorias_local": 0, "empates": 0, "victorias_visitante": 0, "pct_1": 0.0, "pct_x": 0.0, "pct_2": 0.0},
        "portada": {},
        "eventos_destacados": [],
        "top_goleadores": [],
        "top_porteros": [],
        "top_asistentes": [],
        "top_mvps": [],
        "once_ideal": {"porteros": [], "defensas": [], "medios": [], "delanteros": []},
        "boletin_disciplinario": {},
        "agenda_proxima": [],
        "partidos_recientes": [],
        "grupos_partidos": [],
    }


def _generar_resumen_vuelta(norm_periodo: str, base_comp: Path, disponibilidad: dict) -> dict:
    """Construye el dosier editorial completo para Primera Vuelta (J1–J15) o Segunda Vuelta (J16–J30)."""
    es_segunda = norm_periodo == "segunda-vuelta"
    if not disponibilidad["por_slug"][norm_periodo]["disponible"]:
        return _construir_resumen_bloqueado(norm_periodo, disponibilidad)

    spec_1v = [(div, f"J{j}") for div in ("Primera", "Segunda") for j in range(1, 16)]
    partidos_1v = escanear_partidos_rondas(spec_1v, base_comp=base_comp)

    if es_segunda:
        spec_2v = [(div, f"J{j}") for div in ("Primera", "Segunda") for j in range(16, 31)]
        partidos = escanear_partidos_rondas(spec_2v, base_comp=base_comp)
        partidos_acum = partidos_1v + partidos
        partidos_prev = partidos_1v
        etiqueta_rango = "Jornadas 16 – 30 · Desenlace Oficial de Liga"
        titulo_periodo = "Especial Segunda Vuelta"
    else:
        partidos = partidos_1v
        partidos_acum = partidos_1v
        partidos_prev = []
        etiqueta_rango = "Jornadas 1 – 15 · Ecuador del Campeonato"
        titulo_periodo = "Especial Primera Vuelta"

    sig_extra = (
        norm_periodo, 0, str(base_comp), datetime.date.today().isoformat(),
        len(partidos), len(partidos_acum),
        max((p["mtime"] for p in partidos_acum), default=0.0),
    )
    if sig_extra in _CACHE_RESUMEN_PERIODICO:
        return _CACHE_RESUMEN_PERIODICO[sig_extra]

    tabla_j15_primera = {
        r["id"]: r for r in _calcular_tabla_liga_desde_partidos(
            [p for p in partidos_1v if p["competicion"] == "Primera"], 1, es_fin_liga=False
        )
    } if es_segunda else None
    tabla_j15_segunda = {
        r["id"]: r for r in _calcular_tabla_liga_desde_partidos(
            [p for p in partidos_1v if p["competicion"] == "Segunda"], 2, es_fin_liga=False
        )
    } if es_segunda else None

    div_primera = _construir_datos_division_vuelta(1, partidos_acum, partidos, es_segunda, tabla_j15_primera)
    div_segunda = _construir_datos_division_vuelta(2, partidos_acum, partidos, es_segunda, tabla_j15_segunda)

    # Orden determinista por número de jornada descendente y prioridad Primera -> Segunda
    partidos_ord_vuelta = sorted(
        partidos,
        key=lambda p: (
            -int(p.get("jornada_num") or 0),
            _COMP_ORDER.get(p["competicion"], 99),
            -p["drama_score"],
            p["local_nom"],
        ),
    )
    metricas = _calcular_metricas_partidos(partidos_ord_vuelta, max_visibles=320)

    # Dos Onces Ideales independientes (1 por división) con mínimo >= 50% de minutos del tramo
    min_minutos_tramo = 15 * 90 * 0.50  # 675 minutos sobre 15 jornadas regulares
    oi_primera = _construir_once_ideal_periodo(
        partidos_ord_vuelta,
        competicion_filtro="Primera",
        min_minutos=int(min_minutos_tramo),
        titulo_oi="Once Ideal · Primera División",
        subtitulo_oi=f"Selección de Primera (≥ {int(min_minutos_tramo)}' disputados, 50% del tramo)",
    )
    oi_segunda = _construir_once_ideal_periodo(
        partidos_ord_vuelta,
        competicion_filtro="Segunda",
        min_minutos=int(min_minutos_tramo),
        titulo_oi="Once Ideal · Segunda División",
        subtitulo_oi=f"Selección de Segunda (≥ {int(min_minutos_tramo)}' disputados, 50% del tramo)",
    )
    onces_ideales_division = [oi_primera, oi_segunda]

    # Pestañas del Cuadro de Honor: Global, 1ª Div, 2ª Div y (en 2ª Vuelta) Acumulado J1-J30
    honor_tabs = [
        {
            "id": "global",
            "label": "Ambas Divisiones",
            "top_goleadores": metricas["top_goleadores"],
            "top_porteros": metricas["top_porteros"],
            "top_asistentes": metricas["top_asistentes"],
            "top_mvps": metricas["top_mvps"],
        },
        {
            "id": "primera",
            "label": "Primera División",
            **div_primera["honor_div"],
        },
        {
            "id": "segunda",
            "label": "Segunda División",
            **div_segunda["honor_div"],
        },
    ]
    if es_segunda:
        honor_liga_global = _construir_honor_bloque(partidos_acum, limite=5)
        honor_tabs.append({
            "id": "liga-completa",
            "label": "Temporada Completa (J1–J30)",
            **honor_liga_global,
        })

    jornadas_disponibles = sorted(
        {int(p["jornada_num"]) for p in partidos_ord_vuelta if int(p.get("jornada_num") or 0) > 0},
        reverse=True,
    )

    # Comparativa frente a la Primera Vuelta (en 2ª Vuelta)
    if es_segunda and partidos_prev:
        prev_p = len(partidos_prev)
        prev_g = sum(p["total_goles"] for p in partidos_prev)
        prev_prom = round(prev_g / prev_p, 2) if prev_p > 0 else 0.0
        prev_r = sum(len(p["expulsados"]) for p in partidos_prev)
        comparativa = {
            "has_prev": True,
            "etiqueta_prev": "vs 1ª Vuelta",
            "prev_partidos": prev_p,
            "prev_goles": prev_g,
            "prev_promedio": prev_prom,
            "prev_rojas": prev_r,
            "delta_partidos": metricas["total_partidos"] - prev_p,
            "delta_goles": metricas["total_goles"] - prev_g,
            "delta_promedio": round(metricas["promedio_goles"] - prev_prom, 2),
            "delta_rojas": metricas["total_rojas"] - prev_r,
        }
    else:
        comparativa = {"has_prev": False, "etiqueta_prev": ""}

    fechas_ord = sorted(p["fecha"] for p in partidos_ord_vuelta) if partidos_ord_vuelta else []
    fecha_desde = datetime.datetime.strptime(fechas_ord[0], "%Y-%m-%d").strftime("%d/%m/%Y") if fechas_ord else "-"
    fecha_hasta = datetime.datetime.strptime(fechas_ord[-1], "%Y-%m-%d").strftime("%d/%m/%Y") if fechas_ord else "-"

    lid_1, sub_1 = div_primera["lider"], div_primera["sublider"]
    lid_2, sub_2 = div_segunda["lider"], div_segunda["sublider"]
    pichichi = metricas["top_goleadores"][0] if metricas["top_goleadores"] else None

    eventos = []
    if es_segunda:
        vent_1 = (lid_1["pts"] - sub_1["pts"]) if (lid_1 and sub_1) else 0
        margen_txt = (
            f"con +{vent_1} pts de ventaja sobre {sub_1['nombre']}"
            if vent_1 > 0 and sub_1
            else (f"tras empatar a {lid_1['pts']} pts con {sub_1['nombre']} por diferencia de goles" if sub_1 and lid_1 else "")
        )
        rem_1 = div_primera.get("mayor_remontada")
        rem_txt = (
            f" y {rem_1['nombre']} firmó la remontada del tramo (+{rem_1['delta_puesto']} puestos)"
            if rem_1 and rem_1["delta_puesto"] > 0 else ""
        )
        eventos.append({
            "id": "portada-central",
            "categoria": "INFORME DE CIERRE",
            "kicker": "EDICIÓN ESPECIAL • SEGUNDA VUELTA (J16 – J30)",
            "titular": (
                f"{lid_1['nombre']} corona la Liga con {lid_1['pts']} puntos y {lid_2['nombre']} manda en Segunda"
                if lid_1 and lid_2 else "Desenlace definitivo tras treinta jornadas de máxima exigencia"
            ),
            "subtitulo": (
                f"Las últimas 15 fechas dejan {metricas['total_goles']} goles ({metricas['promedio_goles']}/partido). "
                f"En la élite {lid_1['nombre']} terminó líder {margen_txt}{rem_txt}."
            ),
            "icono": "fa-trophy",
            "badge_color": "var(--news-red)",
            "tag": "Balance Final J30",
            "tiempo_lectura": "6 min",
            "autor": "Redacción Central Diario Visual ESMS",
            "imagen_tipo": "stadium",
            "pie_de_foto": f"Desenlace J16–J30: {metricas['total_partidos']} partidos decisivos en Primera y Segunda.",
        })
        if lid_1 and len(div_primera["tabla"]) >= 16:
            t1 = div_primera["tabla"]
            playout_par = f"{t1[12]['nombre']} y {t1[13]['nombre']}"
            desc_par = f"{t1[14]['nombre']} y {t1[15]['nombre']}"
            eventos.append({
                "id": "veredicto-primera",
                "categoria": "VEREDICTO PRIMERA DIVISIÓN",
                "kicker": "TÍTULO, EUROPA Y ZONA ROJA • J30",
                "titular": f"Gloria para {lid_1['nombre']}: pasaporte Champions definido y drama en {playout_par}",
                "subtitulo": (
                    f"Junto al campeón disputarán Champions {', '.join(r['nombre'] for r in t1[1:4])}. "
                    f"Al Playout caen {playout_par}; pierden la categoría {desc_par}."
                ),
                "icono": "fa-crown",
                "badge_color": "#e11d48",
                "tag": "Primera J30",
                "tiempo_lectura": "5 min",
                "autor": "Mesa de Análisis Visual ESMS",
                "pie_de_foto": "Clasificación final de Primera División tras la Jornada 30.",
            })
        if lid_2 and len(div_segunda["tabla"]) >= 8:
            t2 = div_segunda["tabla"]
            eventos.append({
                "id": "veredicto-segunda",
                "categoria": "VEREDICTO SEGUNDA DIVISIÓN",
                "kicker": "ASCENSOS DIRECTOS Y PLAYOFF • J30",
                "titular": f"{lid_2['nombre']} y {sub_2['nombre']} sellan el ascenso directo a la élite",
                "subtitulo": (
                    f"Esperan en Semifinales de Playoff {t2[2]['nombre']} y {t2[3]['nombre']}; "
                    f"los Cuartos medirán a {', '.join(r['nombre'] for r in t2[4:8])}."
                ),
                "icono": "fa-angles-up",
                "badge_color": "#0284c7",
                "tag": "Segunda J30",
                "tiempo_lectura": "5 min",
                "autor": "Corresponsal de Plata",
                "pie_de_foto": "Foto fija final de Segunda División antes del Playoff de Ascenso.",
            })
    else:
        vent_1 = (lid_1["pts"] - sub_1["pts"]) if (lid_1 and sub_1) else 0
        tit_1v_head = (
            f"{lid_1['nombre']} manda al paso por la J15 con {vent_1} puntos sobre {sub_1['nombre']}"
            if vent_1 > 0
            else f"{lid_1['nombre']} y {sub_1['nombre']} empatan a {lid_1['pts']} pts en la cima al paso por la J15"
        )
        pich_txt = f" {pichichi['jugador']} ({pichichi['equipo']}) lidera el pichichi del ecuador con {pichichi['goles']} dianas." if pichichi else ""
        eventos.append({
            "id": "portada-central",
            "categoria": "BALANCE ECUADOR DE LIGA",
            "kicker": "EDICIÓN ESPECIAL • PRIMERA VUELTA (J1 – J15)",
            "titular": (
                f"{lid_1['nombre']} reina al ecuador en Primera y {lid_2['nombre']} lidera la batalla de Plata"
                if lid_1 and lid_2 else "Balance del ecuador tras las primeras quince jornadas"
            ),
            "subtitulo": (
                f"{metricas['total_partidos']} partidos y {metricas['total_goles']} goles ({metricas['promedio_goles']}/p) resumen el primer tramo.{pich_txt}"
            ),
            "icono": "fa-flag-checkered",
            "badge_color": "var(--news-red)",
            "tag": "Informe J1–J15",
            "tiempo_lectura": "6 min",
            "autor": "Redacción Central Diario Visual ESMS",
            "imagen_tipo": "stadium",
            "pie_de_foto": f"Primeras 15 jornadas de Liga: {metricas['total_goles']} goles entre ambas categorías.",
        })
        if lid_1 and sub_1:
            eventos.append({
                "id": "campeon-invierno",
                "categoria": "LIDERATO DE PRIMERA",
                "kicker": "CAMPEÓN DE INVIERNO • PRIMERA DIVISIÓN",
                "titular": tit_1v_head,
                "subtitulo": (
                    f"Balance de {lid_1['pg']}V-{lid_1['pe']}E-{lid_1['pp']}D ({lid_1['gf']}:{lid_1['gc']}). "
                    f"El mejor ataque es de {div_primera['mejor_ataque']['nombre']} y la mejor defensa de {div_primera['mejor_defensa']['nombre']}."
                ),
                "icono": "fa-crown",
                "badge_color": "#e11d48",
                "tag": "Campeón Invierno",
                "tiempo_lectura": "4 min",
                "autor": "Mesa de Análisis Visual ESMS",
                "pie_de_foto": f"{lid_1['nombre']} encabeza la Primera División en la Jornada 15.",
            })
        if lid_2 and sub_2:
            eventos.append({
                "id": "pulso-segunda",
                "categoria": "CATEGORÍA DE PLATA",
                "kicker": "SEGUNDA DIVISIÓN • CORTE J15",
                "titular": f"{lid_2['nombre']} y {sub_2['nombre']} marcan el ritmo del ascenso al ecuador",
                "subtitulo": (
                    f"Con {lid_2['pts']} y {sub_2['pts']} puntos respectivamente, comandan una clasificación con "
                    f"ocho clubes peleando de lleno por el sueño de Primera."
                ),
                "icono": "fa-chart-line",
                "badge_color": "#0284c7",
                "tag": "Pulso de Plata",
                "tiempo_lectura": "4 min",
                "autor": "Corresponsal de Plata",
                "pie_de_foto": "Estado de fuerzas en Segunda División tras 15 jornadas.",
            })

    eventos.extend(
        _construir_eventos_comunes(
            metricas,
            art_periodo="de la 2ª vuelta" if es_segunda else "de la 1ª vuelta",
            cat_estrella="EL PARTIDO DEL TRAMO",
            tag_upper="J16–J30" if es_segunda else "J1–J15",
        )
    )

    resultado = {
        "status": "ok",
        "periodo": norm_periodo,
        "offset": 0,
        "has_older": False,
        "titulo_periodo": titulo_periodo,
        "etiqueta_rango": etiqueta_rango,
        "fecha_desde": fecha_desde,
        "fecha_hasta": fecha_hasta,
        "disponibilidad_especial": disponibilidad,
        "comparativa": comparativa,
        "portada": eventos[0] if eventos else {},
        "eventos_destacados": eventos,
        "agenda_proxima": [],
        "vuelta_data": {
            "modo": norm_periodo,
            "rango_jornadas": "J16 – J30" if es_segunda else "J1 – J15",
            "es_segunda_vuelta": es_segunda,
            "divisiones": [div_primera, div_segunda],
            "jornadas_disponibles": jornadas_disponibles,
        },
        "honor_tabs": honor_tabs,
        "onces_ideales_division": onces_ideales_division,
        "total_partidos": metricas["total_partidos"],
        "total_goles": metricas["total_goles"],
        "promedio_goles": metricas["promedio_goles"],
        "total_rojas": metricas["total_rojas"],
        "total_sanciones": metricas["total_sanciones"],
        "total_competiciones": metricas["total_competiciones"],
        "distribucion_competiciones": metricas["distribucion_competiciones"],
        "desglose_competiciones": metricas["desglose_competiciones"],
        "signos_1x2": metricas["signos_1x2"],
        "top_goleadores": metricas["top_goleadores"],
        "top_porteros": metricas["top_porteros"],
        "top_asistentes": metricas["top_asistentes"],
        "top_mvps": metricas["top_mvps"],
        "once_ideal": oi_primera,
        "boletin_disciplinario": metricas["boletin_disciplinario"],
        "partido_estrella": {k: v for k, v in metricas["partido_estrella"].items() if k != "actuaciones"} if metricas["partido_estrella"] else None,
        "batacazo": {k: v for k, v in metricas["batacazo"].items() if k != "actuaciones"} if metricas["batacazo"] else None,
        "partido_tension": {k: v for k, v in metricas["partido_tension"].items() if k != "actuaciones"} if metricas["partido_tension"] else None,
        "partidos_recientes": metricas["partidos_visibles"],
        "grupos_partidos": metricas["grupos_partidos"],
    }
    _CACHE_RESUMEN_PERIODICO[sig_extra] = resultado
    return resultado


def _construir_datos_playoffs(
    partidos_playout: list[dict],
    partidos_cuartos: list[dict],
    partidos_semis: list[dict],
    partidos_final: list[dict],
    base_comp: Path,
) -> dict:
    """Estructura el cuadro oficial conjunto de Playout (1ª) y Playoff de Ascenso (2ª)."""
    pos_p = {}
    pos_s = {}
    ascensos_directos = []
    descensos_directos = []
    if _ronda_tiene_partidos_jugados(base_comp / "Primera" / "J30"):
        p_j30 = escanear_partidos_rondas([("Primera", f"J{j}") for j in range(1, 31)], base_comp=base_comp)
        t_p = _calcular_tabla_liga_desde_partidos(p_j30, 1, es_fin_liga=True)
        pos_p = {r["id"]: r["puesto"] for r in t_p}
        descensos_directos = t_p[14:16] if len(t_p) >= 16 else []
    if _ronda_tiene_partidos_jugados(base_comp / "Segunda" / "J30"):
        s_j30 = escanear_partidos_rondas([("Segunda", f"J{j}") for j in range(1, 31)], base_comp=base_comp)
        t_s = _calcular_tabla_liga_desde_partidos(s_j30, 2, es_fin_liga=True)
        pos_s = {r["id"]: r["puesto"] for r in t_s}
        ascensos_directos = t_s[:2] if len(t_s) >= 2 else []

    def _enriquecer_eliminatoria(p: dict, etapa: str, idx: int, mapa_pos: dict) -> dict:
        item = {k: v for k, v in p.items() if k != "actuaciones"}
        item["etiqueta_cruce"] = f"{etiqueta} {idx}" if (etiqueta := etapa) in ("Cuarto", "Semifinal") else etapa
        item["pos_local"] = mapa_pos.get(p["local_cod"])
        item["pos_visitante"] = mapa_pos.get(p["visitante_cod"])
        item["goles_resumen"] = ", ".join(
            f"{g['jugador']} ({g['goles']})" if g["goles"] > 1 else g["jugador"]
            for g in p.get("goleadores", [])[:6]
        )
        return item

    partidos_cuartos_ord = sorted(
        partidos_cuartos,
        key=lambda p: (
            min(pos_s.get(p["local_cod"], 99), pos_s.get(p["visitante_cod"], 99)),
            p["local_nom"],
        ),
    )
    partidos_semis_ord = sorted(
        partidos_semis,
        key=lambda p: (
            0 if 4 in (pos_s.get(p["local_cod"]), pos_s.get(p["visitante_cod"]))
            else (1 if 3 in (pos_s.get(p["local_cod"]), pos_s.get(p["visitante_cod"])) else 2),
            min(pos_s.get(p["local_cod"], 99), pos_s.get(p["visitante_cod"], 99)),
            p["local_nom"],
        ),
    )

    playout_enriched = [
        _enriquecer_eliminatoria(p, "Playout Permanencia", i + 1, pos_p)
        for i, p in enumerate(partidos_playout)
    ]
    cuartos_enriched = [
        _enriquecer_eliminatoria(p, "Cuarto", i + 1, pos_s)
        for i, p in enumerate(partidos_cuartos_ord)
    ]
    semis_enriched = [
        _enriquecer_eliminatoria(p, "Semifinal", i + 1, pos_s)
        for i, p in enumerate(partidos_semis_ord)
    ]
    final_enriched = [
        _enriquecer_eliminatoria(p, "Final de Ascenso", i + 1, pos_s)
        for i, p in enumerate(partidos_final)
    ]

    playout_main = playout_enriched[0] if playout_enriched else None
    final_main = final_enriched[0] if final_enriched else None

    suben_a_primera = [
        {
            "nombre": r["nombre"], "id": r["id"], "escudo": r["escudo"],
            "via": f"{r['puesto']}º · Ascenso Directo", "color": "#16a34a",
        }
        for r in ascensos_directos
    ]
    if final_main and final_main.get("ganador_nom"):
        suben_a_primera.append({
            "nombre": final_main["ganador_nom"], "id": final_main.get("ganador_cod"),
            "escudo": final_main.get("ganador_escudo"), "via": "Campeón Playoff Ascenso", "color": "#059669",
        })

    bajan_a_segunda = [
        {
            "nombre": r["nombre"], "id": r["id"], "escudo": r["escudo"],
            "via": f"{r['puesto']}º · Descenso Directo", "color": "#dc2626",
        }
        for r in descensos_directos
    ]
    if playout_main and playout_main.get("perdedor_nom"):
        bajan_a_segunda.append({
            "nombre": playout_main["perdedor_nom"], "id": playout_main.get("perdedor_cod"),
            "escudo": playout_main.get("perdedor_escudo"), "via": "Descenso en Playout", "color": "#b91c1c",
        })

    todos_po = playout_enriched + cuartos_enriched + semis_enriched + final_enriched
    playoffs_metricas = {
        "total_eliminatorias": len(todos_po),
        "prorrogas": sum(1 for m in todos_po if m.get("es_prorroga")),
        "penaltis": sum(1 for m in todos_po if m.get("es_penaltis")),
        "avanza_local": sum(1 for m in todos_po if m.get("ganador_lado") == "local"),
        "avanza_visitante": sum(1 for m in todos_po if m.get("ganador_lado") == "visitante"),
    }

    veredictos = {
        "salvado_primera": {
            "nombre": playout_main.get("ganador_nom"),
            "cod": playout_main.get("ganador_cod"),
            "escudo": playout_main.get("ganador_escudo"),
            "marcador": playout_main.get("marcador_str"),
            "penaltis": playout_main.get("penaltis_tanda"),
            "url_reporte": playout_main.get("url_reporte"),
        } if playout_main and playout_main.get("ganador_nom") else None,
        "descendido_playout": {
            "nombre": playout_main.get("perdedor_nom"),
            "cod": playout_main.get("perdedor_cod"),
            "escudo": playout_main.get("perdedor_escudo"),
        } if playout_main and playout_main.get("perdedor_nom") else None,
        "campeon_playoff_segunda": {
            "nombre": final_main.get("ganador_nom"),
            "cod": final_main.get("ganador_cod"),
            "escudo": final_main.get("ganador_escudo"),
            "marcador": final_main.get("marcador_str"),
            "penaltis": final_main.get("penaltis_tanda"),
            "url_reporte": final_main.get("url_reporte"),
        } if final_main and final_main.get("ganador_nom") else None,
        "finalista_caido": {
            "nombre": final_main.get("perdedor_nom"),
            "cod": final_main.get("perdedor_cod"),
            "escudo": final_main.get("perdedor_escudo"),
        } if final_main and final_main.get("perdedor_nom") else None,
        "ascensos_directos_segunda": [
            {"nombre": r["nombre"], "id": r["id"], "escudo": r["escudo"], "puesto": r["puesto"], "pts": r["pts"]}
            for r in ascensos_directos
        ],
        "descensos_directos_primera": [
            {"nombre": r["nombre"], "id": r["id"], "escudo": r["escudo"], "puesto": r["puesto"], "pts": r["pts"]}
            for r in descensos_directos
        ],
        "suben_a_primera": suben_a_primera,
        "bajan_a_segunda": bajan_a_segunda,
    }

    return {
        "hay_playout": bool(playout_enriched),
        "hay_playoff_segunda": bool(final_enriched or semis_enriched or cuartos_enriched),
        "playout_matches": playout_enriched,
        "playout_principal": playout_main,
        "cuadro_segunda": {
            "cuartos": cuartos_enriched,
            "semifinales": semis_enriched,
            "final": final_enriched,
            "final_principal": final_main,
        },
        "playoffs_metricas": playoffs_metricas,
        "veredictos": veredictos,
    }


def _generar_resumen_playoffs(base_comp: Path, disponibilidad: dict) -> dict:
    """Construye el dosier conjunto de Postemporada: Playout de Primera + Playoff de Ascenso de Segunda."""
    if not disponibilidad["por_slug"]["playoffs"]["disponible"]:
        return _construir_resumen_bloqueado("playoffs", disponibilidad)

    partidos_playout = escanear_partidos_rondas([("Primera", "Playout")], base_comp=base_comp)
    partidos_cuartos = escanear_partidos_rondas([("Segunda", "Playoff/Cuartos")], base_comp=base_comp)
    partidos_semis = escanear_partidos_rondas([("Segunda", "Playoff/Semifinales")], base_comp=base_comp)
    partidos_final = escanear_partidos_rondas([("Segunda", "Playoff/Final")], base_comp=base_comp)

    partidos = _ordenar_partidos(partidos_final + partidos_semis + partidos_cuartos + partidos_playout)
    sig_extra = (
        "playoffs", 0, str(base_comp), datetime.date.today().isoformat(),
        len(partidos), max((p["mtime"] for p in partidos), default=0.0),
    )
    if sig_extra in _CACHE_RESUMEN_PERIODICO:
        return _CACHE_RESUMEN_PERIODICO[sig_extra]

    playoffs_data = _construir_datos_playoffs(
        partidos_playout, partidos_cuartos, partidos_semis, partidos_final, base_comp
    )
    metricas = _calcular_metricas_partidos(partidos, max_visibles=100)

    fechas_ord = sorted(p["fecha"] for p in partidos) if partidos else []
    fecha_desde = datetime.datetime.strptime(fechas_ord[0], "%Y-%m-%d").strftime("%d/%m/%Y") if fechas_ord else "-"
    fecha_hasta = datetime.datetime.strptime(fechas_ord[-1], "%Y-%m-%d").strftime("%d/%m/%Y") if fechas_ord else "-"

    ver = playoffs_data["veredictos"]
    po_win = ver.get("campeon_playoff_segunda")
    po_lose = ver.get("finalista_caido")
    pl_win = ver.get("salvado_primera")
    pl_lose = ver.get("descendido_playout")
    final_main = playoffs_data["cuadro_segunda"]["final_principal"]
    playout_main = playoffs_data["playout_principal"]

    titular_lead = "Veredicto de Postemporada: ascensos y permanencia decididos en el alambre"
    sub_lead = (
        f"Balance de los {metricas['total_partidos']} choques decisivos entre la lucha de Primera y el sueño de Segunda, "
        f"con {metricas['total_goles']} goles y {metricas['total_penaltis']} tandas de penaltis."
    )
    if po_win and pl_win:
        titular_lead = (
            f"{po_win['nombre']} asciende a Primera en la Final y {pl_win['nombre']} sella la salvación"
        )
        sub_lead = (
            f"{po_win['nombre']} superó a {po_lose['nombre']} ({po_win['marcador']}) en la Final de Plata, "
            f"mientras que {pl_win['nombre']} venció a {pl_lose['nombre']} ({pl_win['marcador']}) en el Playout."
        )
    elif po_win:
        titular_lead = f"{po_win['nombre']} conquista el Playoff y sube a Primera División"

    eventos = [
        {
            "id": "portada-central",
            "categoria": "ESPECIAL POSTEMPORADA",
            "kicker": "EDICIÓN ESPECIAL • PLAYOFF ASCENSO & PLAYOUT",
            "titular": titular_lead,
            "subtitulo": sub_lead,
            "icono": "fa-sitemap",
            "badge_color": "var(--news-red)",
            "tag": "Dosier Postemporada",
            "tiempo_lectura": "5 min",
            "autor": "Redacción Central Diario Visual ESMS",
            "imagen_tipo": "stadium",
            "pie_de_foto": "La postemporada Visual ESMS reúne la batalla del Playout de Primera y el Playoff de Ascenso.",
        }
    ]

    if final_main:
        pen_txt = f" ({final_main['penaltis_tanda']})" if final_main.get("penaltis_tanda") else ""
        eventos.append({
            "id": "final-ascenso",
            "categoria": "FINAL DE ASCENSO",
            "kicker": f"SEGUNDA DIVISIÓN · FINAL ({final_main['marcador_str']}{pen_txt})",
            "titular": (
                f"{final_main.get('ganador_nom') or final_main['local_nom']} toca el cielo: ascenso a Primera ante "
                f"{final_main.get('perdedor_nom') or final_main['visitante_nom']}"
            ),
            "subtitulo": (
                f"Una final de alta tensión resuelta por {final_main['marcador_str']}{pen_txt} "
                f"que otorga la tercera plaza hacia la máxima categoría."
            ),
            "icono": "fa-trophy",
            "badge_color": "#059669",
            "tag": "Gran Final Ascenso",
            "tiempo_lectura": "5 min",
            "autor": "Enviado Especial Segunda",
            "partido_data": final_main,
            "pie_de_foto": f"Crónica completa del {final_main['local_nom']} {final_main['marcador_str']} {final_main['visitante_nom']}.",
        })

    if playout_main:
        pen_pl = f" ({playout_main['penaltis_tanda']})" if playout_main.get("penaltis_tanda") else ""
        eventos.append({
            "id": "playout-primera",
            "categoria": "PLAYOUT DE PERMANENCIA",
            "kicker": f"PRIMERA DIVISIÓN · VIDA O MUERTE ({playout_main['marcador_str']}{pen_pl})",
            "titular": (
                f"{playout_main.get('ganador_nom') or playout_main['local_nom']} resiste en Primera y condena a "
                f"{playout_main.get('perdedor_nom') or playout_main['visitante_nom']}"
            ),
            "subtitulo": (
                f"La eliminatoria directa por evitar el descenso se decidió con un {playout_main['marcador_str']}{pen_pl} "
                f"cargado de nervios y dramatismo."
            ),
            "icono": "fa-scale-balanced",
            "badge_color": "#e11d48",
            "tag": "Playout Primera",
            "tiempo_lectura": "5 min",
            "autor": "Enviado Especial Primera",
            "partido_data": playout_main,
            "pie_de_foto": f"El Playout entre {playout_main['local_nom']} y {playout_main['visitante_nom']} definió la última plaza de Primera.",
        })

    eventos.extend(
        _construir_eventos_comunes(
            metricas,
            art_periodo="de los Playoffs",
            cat_estrella="EL CHOQUE MÁS VIBRANTE",
            tag_upper="POSTEMPORADA",
        )
    )

    resultado = {
        "status": "ok",
        "periodo": "playoffs",
        "offset": 0,
        "has_older": False,
        "titulo_periodo": "Especial Playoffs y Playout",
        "etiqueta_rango": "Playout de Permanencia (1ª) + Playoff de Ascenso (2ª)",
        "fecha_desde": fecha_desde,
        "fecha_hasta": fecha_hasta,
        "disponibilidad_especial": disponibilidad,
        "comparativa": {"has_prev": False},
        "portada": eventos[0] if eventos else {},
        "eventos_destacados": eventos,
        "agenda_proxima": [],
        "playoffs_data": playoffs_data,
        "total_partidos": metricas["total_partidos"],
        "total_goles": metricas["total_goles"],
        "promedio_goles": metricas["promedio_goles"],
        "total_rojas": metricas["total_rojas"],
        "total_sanciones": metricas["total_sanciones"],
        "total_penaltis": metricas["total_penaltis"],
        "total_competiciones": metricas["total_competiciones"],
        "distribucion_competiciones": metricas["distribucion_competiciones"],
        "desglose_competiciones": metricas["desglose_competiciones"],
        "signos_1x2": metricas["signos_1x2"],
        "top_goleadores": metricas["top_goleadores"],
        "top_porteros": metricas["top_porteros"],
        "top_asistentes": metricas["top_asistentes"],
        "top_mvps": metricas["top_mvps"],
        "once_ideal": metricas["once_ideal"],
        "boletin_disciplinario": metricas["boletin_disciplinario"],
        "partido_estrella": {k: v for k, v in metricas["partido_estrella"].items() if k != "actuaciones"} if metricas["partido_estrella"] else None,
        "batacazo": {k: v for k, v in metricas["batacazo"].items() if k != "actuaciones"} if metricas["batacazo"] else None,
        "partido_tension": {k: v for k, v in metricas["partido_tension"].items() if k != "actuaciones"} if metricas["partido_tension"] else None,
        "partidos_recientes": metricas["partidos_visibles"],
        "grupos_partidos": metricas["grupos_partidos"],
    }
    _CACHE_RESUMEN_PERIODICO[sig_extra] = resultado
    return resultado


def generar_resumen_periodico(periodo: str = "semanal", offset: int = 0) -> dict:
    """
    Genera el dossier periodístico completo para cualquier edición especial:
    `semanal`, `mensual`, `primera-vuelta`, `segunda-vuelta` o `playoffs`.
    """
    norm_periodo = _normalizar_periodo(periodo)
    base_comp = season_path("competiciones")
    disponibilidad = obtener_disponibilidad_informes_especiales(base_comp)

    if norm_periodo in ("primera-vuelta", "segunda-vuelta"):
        return _generar_resumen_vuelta(norm_periodo, base_comp, disponibilidad)
    if norm_periodo == "playoffs":
        return _generar_resumen_playoffs(base_comp, disponibilidad)

    off = max(0, min(12, int(offset or 0)))
    items_archivos, sig = _listar_archivos_partidos(base_comp)
    cache_key = (norm_periodo, off, str(base_comp), datetime.date.today().isoformat(), sig)
    if cache_key in _CACHE_RESUMEN_PERIODICO:
        return _CACHE_RESUMEN_PERIODICO[cache_key]

    ref_dt = _calcular_ref_dt(items_archivos, sig[1])

    desde, hasta, etiqueta_rango = obtener_rango_fechas_periodo(
        norm_periodo, offset=off, items_archivos=items_archivos, max_mtime=sig[1]
    )

    partidos = escanear_partidos_periodo(desde, hasta, items_archivos=items_archivos, ref_dt=ref_dt)

    dias_span = (hasta.date() - desde.date()).days + 1
    prev_hasta = desde - datetime.timedelta(seconds=1)
    prev_desde = datetime.datetime.combine(
        desde.date() - datetime.timedelta(days=dias_span), datetime.time(0, 0, 0)
    )
    partidos_prev = escanear_partidos_periodo(prev_desde, prev_hasta, items_archivos=items_archivos, ref_dt=ref_dt)
    has_older = off < 12 and (
        bool(partidos_prev)
        or any(_resolver_fecha_partido(a, st, ref_dt) < desde for a, _c, _r, st in items_archivos[:40])
    )

    metricas = _calcular_metricas_partidos(partidos, max_visibles=200)
    prev_partidos_n = len(partidos_prev)
    prev_goles_n = sum(p["total_goles"] for p in partidos_prev)
    prev_prom = round(prev_goles_n / prev_partidos_n, 2) if prev_partidos_n > 0 else 0.0
    prev_rojas_n = sum(len(p["expulsados"]) for p in partidos_prev)
    comparativa = {
        "has_prev": prev_partidos_n > 0,
        "etiqueta_prev": "vs semana ant." if norm_periodo == "semanal" else "vs mes ant.",
        "prev_partidos": prev_partidos_n,
        "prev_goles": prev_goles_n,
        "prev_promedio": prev_prom,
        "prev_rojas": prev_rojas_n,
        "delta_partidos": metricas["total_partidos"] - prev_partidos_n,
        "delta_goles": metricas["total_goles"] - prev_goles_n,
        "delta_promedio": round(metricas["promedio_goles"] - prev_prom, 2),
        "delta_rojas": metricas["total_rojas"] - prev_rojas_n,
    }

    pichichi_estrella = metricas["top_goleadores"][0] if metricas["top_goleadores"] else {"jugador": "El Colectivo", "goles": 0, "equipo": "", "cod_equipo": ""}
    tit_periodo = "Semana" if norm_periodo == "semanal" else "Mes"
    art_periodo = "de la semana" if norm_periodo == "semanal" else "del mes"

    titular_portada = (
        f"Acierto en las áreas y ritmo alto: {metricas['total_goles']} goles marcan el balance {norm_periodo}"
        if metricas["promedio_goles"] >= 2.4
        else f"Equilibrio táctico y marcadores ajustados en el balance {norm_periodo}"
    )
    nota_goleador = (
        f"{pichichi_estrella['jugador']} ({pichichi_estrella['equipo']}) encabeza la tabla de realizadores con {pichichi_estrella['goles']} tantos."
        if pichichi_estrella["goles"] > 0
        else "El protagonismo ofensivo quedó repartido entre varias líneas."
    )
    subtitulo_portada = (
        f"Los {metricas['total_partidos']} encuentros oficiales disputados dejan una media de {metricas['promedio_goles']} tantos por partido. "
        f"{nota_goleador}"
    )
    eventos_destacados = [{
        "id": "portada-central",
        "categoria": "BALANCE EDITORIAL",
        "kicker": f"EDICIÓN ESPECIAL • RESUMEN {norm_periodo.upper()}",
        "titular": titular_portada,
        "subtitulo": subtitulo_portada,
        "icono": "fa-newspaper",
        "badge_color": "var(--news-red)",
        "tag": "Análisis Principal",
        "tiempo_lectura": "4 min",
        "autor": "Redacción Central Diario Visual ESMS",
        "imagen_tipo": "stadium",
        "pie_de_foto": f"Balance competitivo de una {tit_periodo.lower()} con {metricas['total_partidos']} partidos oficiales.",
    }]
    eventos_destacados.extend(
        _construir_eventos_comunes(
            metricas,
            art_periodo=art_periodo,
            cat_estrella=f"EL PARTIDO DEL {norm_periodo.upper()}",
            tag_upper=norm_periodo.upper(),
        )
    )

    agenda_proxima = _obtener_agenda_proxima(hasta.date()) if off == 0 else []

    resultado = {
        "status": "ok",
        "periodo": norm_periodo,
        "offset": off,
        "has_older": has_older,
        "titulo_periodo": f"Resumen {norm_periodo.capitalize()}",
        "etiqueta_rango": etiqueta_rango,
        "fecha_desde": desde.strftime("%d/%m/%Y"),
        "fecha_hasta": hasta.strftime("%d/%m/%Y"),
        "disponibilidad_especial": disponibilidad,
        "total_partidos": metricas["total_partidos"],
        "total_goles": metricas["total_goles"],
        "promedio_goles": metricas["promedio_goles"],
        "total_rojas": metricas["total_rojas"],
        "total_sanciones": metricas["total_sanciones"],
        "total_competiciones": metricas["total_competiciones"],
        "distribucion_competiciones": metricas["distribucion_competiciones"],
        "desglose_competiciones": metricas["desglose_competiciones"],
        "comparativa": comparativa,
        "signos_1x2": metricas["signos_1x2"],
        "portada": eventos_destacados[0] if eventos_destacados else {},
        "eventos_destacados": eventos_destacados,
        "top_goleadores": metricas["top_goleadores"],
        "top_porteros": metricas["top_porteros"],
        "top_asistentes": metricas["top_asistentes"],
        "top_mvps": metricas["top_mvps"],
        "once_ideal": metricas["once_ideal"],
        "boletin_disciplinario": metricas["boletin_disciplinario"],
        "agenda_proxima": agenda_proxima,
        "partido_estrella": {k: v for k, v in metricas["partido_estrella"].items() if k != "actuaciones"} if metricas["partido_estrella"] else None,
        "batacazo": {k: v for k, v in metricas["batacazo"].items() if k != "actuaciones"} if metricas["batacazo"] else None,
        "partido_tension": {k: v for k, v in metricas["partido_tension"].items() if k != "actuaciones"} if metricas["partido_tension"] else None,
        "partidos_recientes": metricas["partidos_visibles"],
        "grupos_partidos": metricas["grupos_partidos"],
    }

    _CACHE_RESUMEN_PERIODICO[cache_key] = resultado
    return resultado


def generar_noticia_detalle(
    periodo: str = "semanal",
    noticia_id: str = "portada-central",
    offset: int = 0,
) -> dict | None:
    """
    Genera el artículo periodístico extenso para el evento seleccionado, con cabeceras
    visuales por perfil (infografía, hero de jugador, ficha técnica ampliada) y datos reales.
    """
    resumen = generar_resumen_periodico(periodo, offset=offset)
    eventos = resumen.get("eventos_destacados", [])
    evento = next((e for e in eventos if e["id"] == noticia_id), None)

    if not evento:
        evento = eventos[0] if eventos else None
        if not evento:
            return None
        noticia_id = evento["id"]

    norm_periodo = resumen["periodo"]
    tit_periodo_map = {
        "semanal": "Semana",
        "mensual": "Mes",
        "primera-vuelta": "Primera Vuelta (J1–J15)",
        "segunda-vuelta": "Segunda Vuelta (J16–J30)",
        "playoffs": "Postemporada (Playoffs & Playout)",
    }
    tit_periodo = tit_periodo_map.get(norm_periodo, "Edición")
    partidos_periodo = resumen.get("partidos_recientes", [])

    parrafos_articulo = []
    cita_destacada = ""
    ficha_partido = None
    jugador_hero = None
    infografia_portada = None
    infografia_division = None

    def _bloque_vuelta_div(div_idx: int) -> dict | None:
        vdata = resumen.get("vuelta_data", {})
        divs = vdata.get("divisiones", [])
        return divs[div_idx] if len(divs) > div_idx else None

    if noticia_id == "portada-central":
        infografia_portada = {
            "desglose_competiciones": resumen.get("desglose_competiciones", []),
            "signos_1x2": resumen.get("signos_1x2", {}),
            "total_partidos": resumen["total_partidos"],
            "total_goles": resumen["total_goles"],
            "promedio_goles": resumen["promedio_goles"],
            "total_rojas": resumen["total_rojas"],
        }
        cita_destacada = (
            f"Con {resumen['total_goles']} goles en {resumen['total_partidos']} partidos, "
            "la eficacia en las áreas marcó la pauta competitiva del tramo."
        )
        lider_gol = (
            f"{resumen['top_goleadores'][0]['jugador']} ({resumen['top_goleadores'][0]['goles']} tantos)"
            if resumen["top_goleadores"]
            else "los delanteros más entonados"
        )
        lider_gk = (
            f"{resumen['top_porteros'][0]['portero']} ({resumen['top_porteros'][0]['paradas']} paradas)"
            if resumen["top_porteros"]
            else "los guardametas titulares"
        )
        lider_ass = (
            f"{resumen['top_asistentes'][0]['jugador']} ({resumen['top_asistentes'][0]['asistencias']} asistencias)"
            if resumen.get("top_asistentes")
            else "los pasadores más inspirados"
        )

        parrafos_articulo = [
            {
                "ladillo": f"Radiografía competitiva · {tit_periodo}",
                "texto": (
                    f"A lo largo de este bloque se han disputado {resumen['total_partidos']} encuentros oficiales "
                    f"repartidos en {resumen['total_competiciones']} competiciones, con un saldo de {resumen['total_goles']} goles "
                    f"({resumen['promedio_goles']} de media por partido)."
                ),
            },
            {
                "ladillo": "Propuestas tácticas y equilibrio 1-X-2",
                "texto": (
                    f"El reparto de signos refleja un {resumen['signos_1x2']['pct_1']}% de triunfos locales, un "
                    f"{resumen['signos_1x2']['pct_x']}% de empates y un {resumen['signos_1x2']['pct_2']}% de victorias visitantes. "
                    f"En la creación sobresalió {lider_ass} como principal especialista en el último pase."
                ),
            },
            {
                "ladillo": "Los nombres propios en ambas áreas",
                "texto": (
                    f"En el plano individual, la pegada de {lider_gol} resultó determinante para decantar marcadores, "
                    f"mientras {lider_gk} lideró las intervenciones bajo palos."
                ),
            },
        ]

        if norm_periodo in ("primera-vuelta", "segunda-vuelta") and resumen.get("vuelta_data"):
            d1, d2 = _bloque_vuelta_div(0), _bloque_vuelta_div(1)
            if d1 and d2 and d1.get("lider") and d2.get("lider"):
                parrafos_articulo.append({
                    "ladillo": "Mandato dual en Primera y Segunda División",
                    "texto": (
                        f"En Primera División comanda la tabla {d1['lider']['nombre']} ({d1['lider']['pts']} pts), "
                        f"con {d1['mejor_ataque']['nombre']} como referente ofensivo ({d1['mejor_ataque']['gf']} goles). "
                        f"En Segunda División manda {d2['lider']['nombre']} ({d2['lider']['pts']} pts), sosteniendo el pulso por el ascenso."
                    ),
                })
        elif norm_periodo == "playoffs" and resumen.get("playoffs_data"):
            ver = resumen["playoffs_data"].get("veredictos", {})
            asc = ver.get("campeon_playoff_segunda")
            salv = ver.get("salvado_primera")
            parrafos_articulo.append({
                "ladillo": "Veredicto oficial de la Postemporada",
                "texto": (
                    f"{(asc['nombre'] + ' conquistó la plaza restante de ascenso a Primera') if asc else 'El Playoff de Segunda cerró la lucha por el tercer billete'}. "
                    f"{('Por abajo, ' + salv['nombre'] + ' selló su continuidad en la élite mediante el Playout.') if salv else ''}"
                ),
            })
        else:
            parrafos_articulo.append({
                "ladillo": "Lo que deja el calendario a corto plazo",
                "texto": (
                    "Con márgenes estrechos tanto en la zona alta como en los puestos comprometidos, cada jornada exige "
                    "minimizar las concesiones defensivas y las incidencias reglamentarias."
                ),
            })

    elif noticia_id in ("campeon-invierno", "pulso-segunda", "veredicto-primera", "veredicto-segunda"):
        es_segunda_div = noticia_id in ("pulso-segunda", "veredicto-segunda")
        div_obj = _bloque_vuelta_div(1 if es_segunda_div else 0)
        if div_obj and div_obj.get("lider"):
            lid = div_obj["lider"]
            sub = div_obj.get("sublider")
            m_atk = div_obj.get("mejor_ataque")
            m_def = div_obj.get("mejor_defensa")
            pich_d = div_obj.get("pichichi_div")
            zam_d = div_obj.get("zamora_div")
            infografia_division = {
                "nombre": div_obj["nombre"],
                "trofeo": div_obj["trofeo"],
                "color": div_obj["color"],
                "podio": div_obj["tabla"][:3],
                "pichichi": pich_d,
                "zamora": zam_d,
                "mejor_ataque": m_atk,
                "mejor_defensa": m_def,
                "veredictos": div_obj.get("veredictos", []),
            }
            cita_destacada = (
                f"{lid['nombre']} marca la referencia con {lid['pts']} puntos "
                f"({lid['pg']}V-{lid['pe']}E-{lid['pp']}D) y un diferencial de {lid['dif']:+d} goles."
            )
            lideres_div_txt = ""
            if pich_d or zam_d:
                p_str = f"{pich_d['jugador']} ({pich_d['equipo']}, {pich_d['goles']} goles)" if pich_d else "los artilleros del torneo"
                z_str = f"{zam_d['portero']} ({zam_d['equipo']}, {zam_d['paradas']} paradas)" if zam_d else "los porteros titulares"
                lideres_div_txt = (
                    f" En el apartado individual de {div_obj['nombre']}, {p_str} encabezó la tabla goleadora "
                    f"y {z_str} lideró las intervenciones bajo palos."
                )
            parrafos_articulo = [
                {
                    "ladillo": f"Situación de cabeza en {div_obj['nombre']}",
                    "texto": (
                        f"{lid['nombre']} encabeza {div_obj['nombre']} con {lid['pts']} puntos tras sumar "
                        f"{lid['gf']} goles a favor y encajar {lid['gc']}. "
                        + (f"Su perseguidor inmediato es {sub['nombre']} ({sub['pts']} puntos)." if sub else "")
                    ),
                },
                {
                    "ladillo": "Fortalezas tácticas y referentes individuales",
                    "texto": (
                        f"El ataque más productivo del tramo correspondió a {m_atk['nombre']} ({m_atk['gf']} dianas), "
                        f"mientras que {m_def['nombre']} brilló en la contención al encajar solo {m_def['gc']} tantos."
                        + lideres_div_txt
                    ),
                },
            ]
            if div_obj.get("veredictos"):
                res_zonas = " · ".join(f"{v['label']}: {v['equipos']}" for v in div_obj["veredictos"])
                parrafos_articulo.append({
                    "ladillo": "Mapa completo de zonas clasificatorias",
                    "texto": res_zonas + ".",
                })
            rem = div_obj.get("mayor_remontada")
            if rem and rem.get("delta_puesto", 0) > 0:
                parrafos_articulo.append({
                    "ladillo": "Protagonista de la escalada",
                    "texto": (
                        f"{rem['nombre']} protagonizó la mayor escalada del tramo al pasar del {rem['puesto_j15']}º puesto "
                        f"en la jornada 15 al {rem['puesto']}º final (+{rem['delta_puesto']} posiciones) gracias a sus {rem['pts_tramo']} puntos en la 2ª vuelta."
                    ),
                })

    elif noticia_id in ("final-ascenso", "playout-primera") and evento.get("partido_data"):
        p = evento["partido_data"]
        ficha_partido = p
        st_p = p.get("estadisticas_partido", {})
        gan = p.get("ganador_nom") or p["local_nom"]
        per = p.get("perdedor_nom") or p["visitante_nom"]
        pen_txt = f" tras decidirse en la tanda de penaltis ({p['penaltis_tanda']})" if p.get("penaltis_tanda") else ""
        es_asc = noticia_id == "final-ascenso"
        goles_detalle = ", ".join(
            f"{g['jugador']} ({g['equipo']}, {g['goles']} gol{'es' if g['goles'] > 1 else ''})"
            for g in p.get("goleadores", [])[:6]
        )
        mvp_po_txt = f" La actuación de {p['mvp']} fue reconocida con el MVP oficial del encuentro." if p.get("mvp") else ""
        cita_destacada = (
            f"{gan} {'certifica el ascenso a Primera División' if es_asc else 'asegura la permanencia en Primera'} "
            f"con un {p['marcador_str']}{pen_txt}."
        )
        parrafos_articulo = [
            {
                "ladillo": "Un choque sin red con máximo peso institucional",
                "texto": (
                    f"{p['local_nom']} y {p['visitante_nom']} midieron fuerzas en "
                    f"{'la Gran Final de Ascenso de Segunda División' if es_asc else 'el Playout de Permanencia de Primera'}. "
                    f"El marcador oficial de {p['marcador_str']}{pen_txt} premió la templanza de {gan}."
                    + (f" Los tantos llevaron la firma de {goles_detalle}." if goles_detalle else "")
                ),
            },
            {
                "ladillo": "Ritmo, ocasiones y gestión emocional",
                "texto": (
                    f"Las estadísticas del acta arrojaron {st_p.get('tiros_puerta_l', 0)} remates a puerta para "
                    f"{p['local_nom']} por {st_p.get('tiros_puerta_v', 0)} de {p['visitante_nom']}, con una posesión de "
                    f"{st_p.get('posesion_l', 50)}% a {st_p.get('posesion_v', 50)}%."
                    + mvp_po_txt
                ),
            },
            {
                "ladillo": "Lectura deportiva tras el pitido final",
                "texto": (
                    f"{gan} celebra {'el salto a la máxima categoría del fútbol Visual ESMS' if es_asc else 'su continuidad en Primera División'}, "
                    f"mientras {per} {'quedó a un paso de la gloria en la última barrera' if es_asc else 'deberá rearmar su proyecto desde Segunda División'}."
                ),
            },
        ]

    elif noticia_id == "partido-estrella" and evento.get("partido_data"):
        p = evento["partido_data"]
        ficha_partido = p
        st_p = p.get("estadisticas_partido", {})
        mvp_str = f"{p['mvp']} marcó diferencias como MVP del choque" if p.get("mvp") else "el intercambio de golpes fue continuo"
        cita_destacada = (
            f"Con {st_p.get('ocasiones_l', 0)} ocasiones frente a {st_p.get('ocasiones_v', 0)}, "
            f"{mvp_str} en un vibrante {p['marcador_str']}."
        )
        parrafos_articulo = [
            {
                "ladillo": f"Un duelo de ritmo alto en {p['competicion_nombre']} ({p['ronda']})",
                "texto": (
                    f"{p['local_nom']} y {p['visitante_nom']} protagonizaron el encuentro más movido del período, "
                    f"cerrado con un {p['marcador_str']} que reflejó la vocación ofensiva de ambos planteamientos "
                    f"y un reparto de posesión de {st_p.get('posesion_l', 50)}% - {st_p.get('posesion_v', 50)}%."
                ),
            },
            {
                "ladillo": "Acierto en los metros finales y alternativas",
                "texto": (
                    f"El partido acumuló {st_p.get('tiros_puerta_l', 0) + st_p.get('tiros_puerta_v', 0)} disparos entre los tres palos "
                    f"y {p['total_goles']} goles en el marcador. Cada acercamiento al área encontró respuesta en el bando contrario, "
                    f"con {p.get('mvp') or 'los atacantes'} asumiendo el protagonismo decisivo."
                ),
            },
            {
                "ladillo": "Lectura tras el pitido final",
                "texto": (
                    f"El {p['marcador_str']} definitivo deja conclusiones valiosas para ambos cuerpos técnicos: "
                    f"capacidad sobrada para generar ocasiones de gol y la necesidad de ajustar las vigilancias defensivas."
                ),
            },
        ]

    elif noticia_id == "gran-batacazo" and evento.get("partido_data"):
        p = evento["partido_data"]
        ficha_partido = p
        st_p = p.get("estadisticas_partido", {})
        ganador = p["visitante_nom"] if p["goles_v"] >= p["goles_l"] else p["local_nom"]
        perdedor = p["local_nom"] if p["goles_v"] >= p["goles_l"] else p["visitante_nom"]
        cita_destacada = (
            f"La eficacia frente a puerta ({st_p.get('tiros_puerta_l', 0)} - {st_p.get('tiros_puerta_v', 0)} en tiros a puerta) "
            f"impulsó el {p['marcador_str']} de {ganador}."
        )
        parrafos_articulo = [
            {
                "ladillo": "Orden táctico en un cruce exigente",
                "texto": (
                    f"{ganador} firmó uno de los triunfos más destacados de la fecha al superar a {perdedor} "
                    f"por {p['marcador_str']} en {p['competicion_nombre']} ({p['ronda']}). Lejos de descomponerse ante el empuje rival "
                    f"({st_p.get('posesion_l', 50)}% vs {st_p.get('posesion_v', 50)}% de posesión), sostuvo su plan de partido con rigor."
                ),
            },
            {
                "ladillo": "Eficacia para castigar los espacios",
                "texto": (
                    f"La clave del encuentro estuvo en la lectura de las transiciones y el rendimiento de "
                    f"{p.get('mvp') or 'su bloque ofensivo'}, castigando los espacios en los momentos clave."
                ),
            },
            {
                "ladillo": "Impacto en la competición",
                "texto": (
                    f"El resultado refuerza la confianza del grupo de {ganador} y obliga a {perdedor} a revisar los desajustes "
                    f"que le impidieron traducir sus {st_p.get('ocasiones_l', 0) if p['goles_v'] >= p['goles_l'] else st_p.get('ocasiones_v', 0)} ocasiones en puntos."
                ),
            },
        ]

    elif noticia_id == "el-pichichi":
        top = resumen["top_goleadores"][0] if resumen["top_goleadores"] else {"jugador": "El Ariete", "goles": 0, "equipo": "su club", "cod_equipo": "", "nombre_raw": "", "foto": "/static/jugadores/default.png", "escudo": "", "url_jugador": "#"}
        desglose = _construir_desglose_jugador_periodo(
            partidos_periodo, top.get("cod_equipo", ""), top.get("nombre_raw", ""), top["jugador"], es_portero=False
        )
        jugador_hero = {
            "nombre": top["jugador"],
            "equipo": top["equipo"],
            "cod_equipo": top.get("cod_equipo", ""),
            "foto": top.get("foto", "/static/jugadores/default.png"),
            "escudo": top.get("escudo", ""),
            "url_jugador": top.get("url_jugador", "#"),
            "url_equipo": top.get("url_equipo", "#"),
            "rol": "Máximo Realizador",
            "color": "#16a34a",
            "stat_principal": f"{top['goles']} gol{'es' if top['goles'] != 1 else ''}",
            "sub_stat": f"En {len(desglose)} partido{'s' if len(desglose) != 1 else ''}" if desglose else "Referencia ofensiva",
            "desglose_partidos": desglose,
        }
        rivales_txt = ", ".join(f"{d['rival_nom']} ({d['marcador_str']})" for d in desglose[:3])
        cita_destacada = (
            f"{top['goles']} dianas{' ante ' + rivales_txt if rivales_txt else ''} consolidan a {top['jugador']} "
            f"como el argumento más letal de {top['equipo']}."
        )
        parrafos_articulo = [
            {
                "ladillo": "Regularidad en los metros finales",
                "texto": (
                    f"{top['jugador']} ha cerrado el período como la principal referencia ofensiva del campeonato "
                    f"al anotar {top['goles']} goles con {top['equipo']}"
                    f"{' frente a ' + rivales_txt if rivales_txt else ''}. Su facilidad para armar el disparo "
                    "dentro del área resultó determinante."
                ),
            },
            {
                "ladillo": "Movimientos sin balón y definición",
                "texto": (
                    f"Más allá de la estadística bruta, el rendimiento de {top['jugador']} destaca por su lectura de los espacios "
                    "a la espalda de los centrales y su templanza para definir en zona de peligro."
                ),
            },
            {
                "ladillo": "Referencia en la tabla de artilleros",
                "texto": (
                    f"Con esta racha realizadora, el atacante de {top['equipo']} se afianza entre los nombres más determinantes "
                    "del tramo reciente y sostiene buena parte de las aspiraciones de su conjunto."
                ),
            },
        ]

    elif noticia_id == "muro-infranqueable":
        top_p = resumen["top_porteros"][0] if resumen["top_porteros"] else {"portero": "El Cancerbero", "paradas": 0, "porterias_cero": 0, "equipo": "su club", "cod_equipo": "", "nombre_raw": "", "foto": "/static/jugadores/default.png", "escudo": "", "url_jugador": "#"}
        desglose = _construir_desglose_jugador_periodo(
            partidos_periodo, top_p.get("cod_equipo", ""), top_p.get("nombre_raw", ""), top_p["portero"], es_portero=True
        )
        pc_count = top_p.get("porterias_cero", 0)
        jugador_hero = {
            "nombre": top_p["portero"],
            "equipo": top_p["equipo"],
            "cod_equipo": top_p.get("cod_equipo", ""),
            "foto": top_p.get("foto", "/static/jugadores/default.png"),
            "escudo": top_p.get("escudo", ""),
            "url_jugador": top_p.get("url_jugador", "#"),
            "url_equipo": top_p.get("url_equipo", "#"),
            "rol": "Guante de Oro del Período",
            "color": "#0d9488",
            "stat_principal": f"{top_p['paradas']} paradas",
            "sub_stat": f"{pc_count} portería{'s' if pc_count != 1 else ''} a cero" if pc_count else f"En {len(desglose)} partido{'s' if len(desglose) != 1 else ''}",
            "desglose_partidos": desglose,
        }
        rivales_txt = ", ".join(f"{d['rival_nom']} ({d['etiqueta_valor']})" for d in desglose[:3])
        cita_destacada = (
            f"{top_p['paradas']} intervenciones decisivas{' (' + rivales_txt + ')' if rivales_txt else ''} "
            f"blindan la portería de {top_p['equipo']}."
        )
        parrafos_articulo = [
            {
                "ladillo": "Seguridad bajo los tres palos",
                "texto": (
                    f"La actuación de {top_p['portero']} ha sido uno de los pilares de {top_p['equipo']} durante este tramo, "
                    f"acumulando un total de {top_p['paradas']} paradas"
                    f"{' repartidas frente a ' + rivales_txt if rivales_txt else ''} que han permitido competir en escenarios exigentes."
                ),
            },
            {
                "ladillo": "Colocación y mando en el área",
                "texto": (
                    "Sobrio en los balones divididos y rápido de reflejos en los remates cercanos, el guardameta respondió con solvencia "
                    "cuando el rival logró superar la primera línea de presión."
                ),
            },
            {
                "ladillo": "Un factor de estabilidad defensiva",
                "texto": (
                    f"Contar con ese nivel de fiabilidad bajo palos"
                    f"{' y ' + str(pc_count) + ' porterías imbatidas' if pc_count else ''} permite a {top_p['equipo']} afrontar con mayor margen "
                    "los encuentros que se deciden por pequeños detalles."
                ),
            },
        ]

    elif noticia_id == "tension-maxima" and evento.get("partido_data"):
        p = evento["partido_data"]
        ficha_partido = p
        tipo_t = evento.get("tipo_tension", "intensidad")

        if tipo_t == "expulsiones" and p.get("expulsados"):
            nombres_exp = ", ".join(f"{e['jugador']} ({e['equipo']})" for e in p["expulsados"])
            cita_destacada = f"La expulsión de {nombres_exp} en el {p['marcador_str']} obligó a redibujar el plan de partido."
            parrafos_articulo = [
                {
                    "ladillo": "Un encuentro condicionado por el acta disciplinaria",
                    "texto": (
                        f"El choque entre {p['local_nom']} y {p['visitante_nom']} ({p['marcador_str']}) estuvo marcado "
                        f"por la intensidad en cada disputa. El colegiado mostró cartulina roja a {nombres_exp}, "
                        "lo que alteró el equilibrio sobre el césped."
                    ),
                },
                {
                    "ladillo": "El peso de la inferioridad numérica",
                    "texto": (
                        "Tras la expulsión registrada en el acta, el ritmo se volvió más fragmentado, obligando a reajustar "
                        "coberturas en el centro del campo y a proteger los espacios interiores."
                    ),
                },
                {
                    "ladillo": "Consecuencias de cara a la próxima fecha",
                    "texto": (
                        f"Más allá del {p['marcador_str']} final, la atención pasa ahora por las sanciones disciplinarias "
                        f"de cara al siguiente compromiso oficial en {p['competicion_nombre']}."
                    ),
                },
            ]
        elif tipo_t == "comite":
            detalle_san = p.get("sancion_comite") or "alineación indebida detectada en la revisión oficial"
            cita_destacada = f"Resolución oficial: {detalle_san}."
            parrafos_articulo = [
                {
                    "ladillo": "Resolución administrativa tras el encuentro",
                    "texto": (
                        f"El cruce de {p['competicion_nombre']} ({p['ronda']}) entre {p['local_nom']} y {p['visitante_nom']} "
                        f"quedó cerrado con marcador oficial de {p['marcador_str']} tras la intervención del Comité Visual ESMS: "
                        f"{detalle_san}."
                    ),
                },
                {
                    "ladillo": "Efecto directo en la tabla y el balance del período",
                    "texto": (
                        "La aplicación de la normativa disciplinaria fija el tanteo reglamentario de tres goles de diferencia "
                        "en favor del conjunto no infractor, modificando la diferencia de tantos y el reparto de puntos."
                    ),
                },
                {
                    "ladillo": "Atención máxima al control de convocatorias",
                    "texto": (
                        "El episodio vuelve a subrayar la importancia de verificar dorsales, sanciones acumuladas y plantillas "
                        "antes de enviar cada archivo de alineación oficial."
                    ),
                },
            ]
        else:
            cita_destacada = "Fue una batalla táctica de noventa minutos en la que nadie regaló un metro en el centro del campo."
            parrafos_articulo = [
                {
                    "ladillo": "Máxima exigencia sin expulsiones",
                    "texto": (
                        f"El duelo entre {p['local_nom']} y {p['visitante_nom']} ({p['marcador_str']}) destacó como el encuentro "
                        f"más físico del período con {p['amarillas_totales']} tarjetas amarillas, aunque sin tarjetas rojas en el acta."
                    ),
                },
                {
                    "ladillo": "Disputa constante en la zona ancha",
                    "texto": (
                        "Las vigilancias sobre los hombres creativos y la intensidad en las caídas dividieron la posesión "
                        "durante buena parte de ambos tiempos."
                    ),
                },
                {
                    "ladillo": "Balance tras el pitido final",
                    "texto": (
                        f"El {p['marcador_str']} definitivo deja una lectura de alta competitividad en {p['competicion_nombre']} "
                        "sin bajas por expulsión para la siguiente cita."
                    ),
                },
            ]

    otras_noticias = [e for e in eventos if e["id"] != noticia_id][:4]

    return {
        "periodo": norm_periodo,
        "offset": resumen["offset"],
        "noticia_id": noticia_id,
        "resumen": resumen,
        "evento": evento,
        "kicker": evento["kicker"],
        "titular": evento["titular"],
        "subtitulo": evento["subtitulo"],
        "categoria": evento["categoria"],
        "autor": evento.get("autor", "Redacción Deportes Visual ESMS"),
        "tiempo_lectura": evento.get("tiempo_lectura", "4 min"),
        "fecha": resumen["fecha_hasta"],
        "pie_de_foto": evento.get("pie_de_foto", "Especial Diario Visual ESMS / Redacción Gráfica"),
        "cita_destacada": cita_destacada,
        "parrafos": parrafos_articulo,
        "ficha_partido": ficha_partido,
        "jugador_hero": jugador_hero,
        "infografia_portada": infografia_portada,
        "infografia_division": infografia_division,
        "otras_noticias": otras_noticias,
    }

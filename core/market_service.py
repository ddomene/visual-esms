from pathlib import Path
import unicodedata
from core.constants import (
    equipos_liga,
    traducir_equipos,
    COLORES_TIPO,
    posicion_chip,
    parse_linea,
    leer_mercado,
    detectar_iso2,
    flag_svg,
)
from core.player_service import foto_jugador

_CACHE_MERCADO = None
_CACHE_MTIME = 0.0

ROL_LARGO = {
    "GK": "Portero",
    "DF": "Defensa",
    "DM": "Medio Defensivo",
    "MF": "Mediocentro",
    "AM": "Media Punta",
    "FW": "Delantero",
}


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    texto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in texto if unicodedata.category(c) != "Mn").lower().strip()


def invalidar_cache_mercado():
    """Limpia la caché en memoria de traspasos."""
    global _CACHE_MERCADO, _CACHE_MTIME
    _CACHE_MERCADO = None
    _CACHE_MTIME = 0.0


def obtener_traspasos_base() -> list[dict]:
    """
    Retorna la lista de todas las operaciones de mercado con metadata enriquecida
    (fotos, escudos, banderas, divisiones, etc.) usando caché en memoria con invalidación
    automática por fecha de modificación (mtime) de traspasos.txt.
    """
    global _CACHE_MERCADO, _CACHE_MTIME
    p = Path("traspasos.txt")
    if not p.exists():
        return []

    try:
        mtime = p.stat().st_mtime
    except OSError:
        mtime = 0.0

    if _CACHE_MERCADO is not None and mtime == _CACHE_MTIME:
        return _CACHE_MERCADO

    lineas = leer_mercado()
    datos_raw = [parse_linea(l) for l in lineas]
    datos = [d for d in datos_raw if d is not None]

    for idx, d in enumerate(datos):
        orig_code = "atm" if d["origen"] == "atl" else d["origen"]
        dest_code = "atm" if d["destino"] == "atl" else d["destino"]

        d["id_op"] = idx + 1
        d["origen_id"] = orig_code
        d["destino_id"] = dest_code

        d["origen_nombre"] = equipos_liga.get(orig_code, {}).get("nombre") or traducir_equipos(orig_code)
        d["destino_nombre"] = equipos_liga.get(dest_code, {}).get("nombre") or traducir_equipos(dest_code)

        d["origen_div"] = equipos_liga.get(orig_code, {}).get("division", 3)
        d["destino_div"] = equipos_liga.get(dest_code, {}).get("division", 3)

        d["origen_es_club"] = orig_code in equipos_liga and orig_code != "lib"
        d["destino_es_club"] = dest_code in equipos_liga and dest_code != "lib"

        d["jugador_clean"] = d["jugador"].replace("_", " ")
        d["foto"] = foto_jugador(d["jugador"])
        d["edad_num"] = int(d["edad"]) if str(d["edad"]).isdigit() else 0

        d["pos_clase"] = posicion_chip(d["posicion"])
        d["pos_larga"] = ROL_LARGO.get(d["posicion"], d["posicion"])

        nat = d["nacionalidad"]
        iso = detectar_iso2(nat)
        d["iso"] = iso or nat.upper()
        d["flag"] = flag_svg(iso)

    _CACHE_MERCADO = datos
    _CACHE_MTIME = mtime
    return _CACHE_MERCADO


def filtrar_traspasos(datos: list[dict], filtros: dict) -> list[dict]:
    """Aplica los filtros de temporada, momento, tipo, posición, club y búsqueda rápida."""
    res = datos

    if filtros.get("temporada"):
        res = [d for d in res if d["temporada"].upper() == filtros["temporada"].upper()]

    if filtros.get("momento"):
        res = [d for d in res if d["momento"].lower() == filtros["momento"].lower()]

    if filtros.get("tipo"):
        res = [d for d in res if d["tipo"].lower() == filtros["tipo"].lower()]

    if filtros.get("posicion"):
        pos = filtros["posicion"]
        if pos == "ALL_MF":
            res = [d for d in res if d["posicion"] in ("DM", "MF", "AM")]
        else:
            res = [d for d in res if d["posicion"] == pos]

    if filtros.get("club"):
        c_filtro = filtros["club"].lower()
        res = [
            d for d in res
            if d["origen_id"].lower() == c_filtro
            or d["destino_id"].lower() == c_filtro
            or c_filtro in (d["origen_nombre"] or "").lower()
            or c_filtro in (d["destino_nombre"] or "").lower()
        ]

    if filtros.get("jugador"):
        texto = _normalizar(filtros["jugador"])
        res = [
            d for d in res
            if texto in _normalizar(d["jugador"])
            or texto in _normalizar(d["origen_nombre"] or "")
            or texto in _normalizar(d["destino_nombre"] or "")
        ]

    # Orden cronológico inverso (las operaciones más recientes primero: T3 -> T2 -> T1)
    return list(reversed(res))


def calcular_kpis_mercado(datos_ordenados: list[dict]) -> dict:
    """Calcula todos los KPIs de mercado, rankings de clubes y desglose por tipo."""
    total_ops = len(datos_ordenados)
    volumen_total = sum(d["coste"] for d in datos_ordenados)
    ops_con_coste = [d for d in datos_ordenados if d["coste"] > 0]
    coste_medio_pagado = round(volumen_total / len(ops_con_coste), 2) if ops_con_coste else 0
    edad_media_mercado = round(sum(d["edad_num"] for d in datos_ordenados) / total_ops, 1) if total_ops else 0

    top_fichajes = sorted(datos_ordenados, key=lambda x: (x["coste"], -x["edad_num"]), reverse=True)[:5]
    fichaje_record = top_fichajes[0] if top_fichajes and top_fichajes[0]["coste"] > 0 else None

    # Balance de mercado por clubes
    club_stats = {}
    for d in datos_ordenados:
        orig = d["origen_id"]
        dest = d["destino_id"]
        coste = d["coste"]

        if orig not in ("lib",):
            if orig not in club_stats:
                club_stats[orig] = {
                    "id": orig,
                    "nombre": d["origen_nombre"],
                    "altas": 0,
                    "bajas": 0,
                    "gasto": 0,
                    "ingresos": 0,
                }
            club_stats[orig]["bajas"] += 1
            if d["tipo"] in ("Traspaso", "Intercambio", "Subastas"):
                club_stats[orig]["ingresos"] += coste

        if dest not in ("lib",):
            if dest not in club_stats:
                club_stats[dest] = {
                    "id": dest,
                    "nombre": d["destino_nombre"],
                    "altas": 0,
                    "bajas": 0,
                    "gasto": 0,
                    "ingresos": 0,
                }
            club_stats[dest]["altas"] += 1
            if coste > 0:
                club_stats[dest]["gasto"] += coste

    for c in club_stats.values():
        c["balance"] = c["ingresos"] - c["gasto"]
        c["movimientos"] = c["altas"] + c["bajas"]

    top_compradores = sorted(club_stats.values(), key=lambda x: (x["gasto"], x["altas"]), reverse=True)[:5]
    top_vendedores = sorted(club_stats.values(), key=lambda x: (x["ingresos"], x["bajas"]), reverse=True)[:5]
    top_activos = sorted(club_stats.values(), key=lambda x: x["movimientos"], reverse=True)[:5]

    # Desglose por tipo de operación
    resumen_tipos = {}
    for d in datos_ordenados:
        t_op = d["tipo"]
        if t_op not in resumen_tipos:
            resumen_tipos[t_op] = {"tipo": t_op, "cantidad": 0, "volumen": 0, "color": d["color_tipo"]}
        resumen_tipos[t_op]["cantidad"] += 1
        resumen_tipos[t_op]["volumen"] += d["coste"]

    lista_resumen_tipos = sorted(resumen_tipos.values(), key=lambda x: x["cantidad"], reverse=True)

    return {
        "total_ops": total_ops,
        "volumen_total": volumen_total,
        "ops_con_coste_count": len(ops_con_coste),
        "coste_medio_pagado": coste_medio_pagado,
        "edad_media_mercado": edad_media_mercado,
        "fichaje_record": fichaje_record,
        "top_fichajes": top_fichajes,
        "top_compradores": top_compradores,
        "top_vendedores": top_vendedores,
        "top_activos": top_activos,
        "lista_resumen_tipos": lista_resumen_tipos,
    }


def calc_paginas_visibles(current_page: int, max_pages: int, delta: int = 2) -> list:
    """Genera una lista amigable de páginas: [1, '...', 4, 5, 6, '...', 14]."""
    if max_pages <= 7:
        return list(range(1, max_pages + 1))
    pages = [1]
    start = max(2, current_page - delta)
    end = min(max_pages - 1, current_page + delta)
    if start > 2:
        pages.append("...")
    for p in range(start, end + 1):
        pages.append(p)
    if end < max_pages - 1:
        pages.append("...")
    pages.append(max_pages)
    return pages


def paginar_traspasos(datos_ordenados: list[dict], page_param: str | int = 1, per_page_param: str | int = 15) -> dict:
    """Calcula el slice de operaciones y metadata de paginación."""
    total_ops = len(datos_ordenados)

    str_pp = str(per_page_param).lower().strip()
    if str_pp in ("all", "todos", "0"):
        per_page = total_ops or 1
        es_todos = True
    else:
        try:
            per_page = max(10, min(200, int(str_pp)))
        except (ValueError, TypeError):
            per_page = 15
        es_todos = False

    total_paginas = max(1, (total_ops + per_page - 1) // per_page)

    try:
        page = max(1, min(int(page_param), total_paginas))
    except (ValueError, TypeError):
        page = 1

    offset = (page - 1) * per_page
    traspasos_pagina = datos_ordenados[offset:offset + per_page]
    paginas_visibles = calc_paginas_visibles(page, total_paginas)

    return {
        "traspasos_pagina": traspasos_pagina,
        "page": page,
        "per_page": per_page,
        "total_paginas": total_paginas,
        "offset": offset,
        "es_todos": es_todos,
        "paginas_visibles": paginas_visibles,
    }


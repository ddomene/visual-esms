import os, re, json
from core.finance_service import salario_jugador, obtener_division_equipo
from core.constants import detectar_posicion, traducir_equipos
from pathlib import Path

# Historial del jugador (ordenado cronológicamente, J99 al final)
def historial_jugador(equipo_id, nombre_jugador):
    from core.season_service import season_path
    base = str(season_path("competiciones"))
    historial = []
    potencial_inicial = 0

    if not os.path.isdir(base):
        return historial

    for competicion in os.listdir(base):
        ruta_comp = os.path.join(base, competicion)

        if not os.path.isdir(ruta_comp):
            continue

        # Jornadas / rondas
        for jornada in os.listdir(ruta_comp):
            ruta_jornada = os.path.join(ruta_comp, jornada)
            archivo = os.path.join(ruta_jornada, f"{equipo_id}.txt")

            if not os.path.exists(archivo):
                continue

            # Fecha real del archivo (clave para ordenar)
            fecha_archivo = os.path.getmtime(archivo)

            with open(archivo, "r", encoding="utf-8") as f:
                lineas = [l for l in f.read().splitlines() if l.strip()]

            for linea in lineas:
                fila = linea.split()
                nombre = fila[0]

                if nombre.lower() == nombre_jugador.lower():
                    historial.append({
                        "competicion": competicion,
                        "jornada": jornada,
                        "fecha": fecha_archivo,
                        "stats": fila,
                        "potencial": potencial_inicial
                    })

    # ---- ORDENACIÓN CORRECTA ----

    # separar J99
    normales = [h for h in historial if h["jornada"] != "J99"]
    j99 = [h for h in historial if h["jornada"] == "J99"]

    # ordenar el resto por fecha real
    normales.sort(key=lambda x: x["fecha"])

    # J99 siempre al final
    historial_ordenado = normales + j99

    return historial_ordenado

# ========================================================================
# 📸 Búsqueda de foto para perfil (Multiplataforma Linux / Windows)
# ========================================================================
_FOTOS_CACHE: dict[str, str] = {}
_FOTOS_CACHE_LOADED = False

_APROBACIONES_CACHE: dict[str, dict] = {}
_APROBACIONES_CACHE_MTIME: float = 0.0


def _recargar_cache_fotos():
    """Escanea el directorio static/jugadores e indexa los nombres reales en disco."""
    global _FOTOS_CACHE, _FOTOS_CACHE_LOADED
    cache = {}

    # Ruta absoluta al directorio static/jugadores
    base_dir = Path(__file__).resolve().parent.parent
    jugadores_dir = base_dir / "static" / "jugadores"

    if jugadores_dir.exists() and jugadores_dir.is_dir():
        for archivo in jugadores_dir.iterdir():
            if archivo.is_file() and archivo.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                real_name = archivo.name
                url = f"/static/jugadores/{real_name}"

                # 1. Nombre completo en minúsculas (ej: 'l_maximiano.png')
                cache[real_name.lower()] = url

                # 2. Nombre sin extensión (ej: 'l_maximiano')
                stem = archivo.stem.lower()
                cache[stem] = url

                # 3. Variaciones con espacios, guiones bajos y puntos
                cache[stem.replace("_", " ")] = url
                cache[stem.replace(" ", "_")] = url
                cache[stem.replace(".", "")] = url
                cache[stem.replace(".", "_")] = url
                cache[stem.replace(".", " ").replace("  ", " ").strip()] = url

    _FOTOS_CACHE = cache
    _FOTOS_CACHE_LOADED = True


def _cargar_cache_aprobaciones(force: bool = False):
    """Carga y mantiene en memoria el registro de fotos aprobadas con chequeo por mtime."""
    global _APROBACIONES_CACHE, _APROBACIONES_CACHE_MTIME
    base_dir = Path(__file__).resolve().parent.parent
    aprob_path = base_dir / "data" / "caras_aprobadas.json"

    if not aprob_path.exists():
        _APROBACIONES_CACHE = {}
        _APROBACIONES_CACHE_MTIME = 0.0
        return

    try:
        mtime = aprob_path.stat().st_mtime
        if force or mtime != _APROBACIONES_CACHE_MTIME:
            with open(aprob_path, "r", encoding="utf-8") as f:
                _APROBACIONES_CACHE = json.load(f)
            _APROBACIONES_CACHE_MTIME = mtime
    except Exception as e:
        print(f"[PlayerService] Error leyendo aprobaciones de fotos: {e}")


def invalidar_cache_aprobaciones():
    """Invalida la caché en memoria de aprobaciones."""
    global _APROBACIONES_CACHE_MTIME
    _APROBACIONES_CACHE_MTIME = 0.0
    _cargar_cache_aprobaciones(force=True)


def es_foto_aprobada(nombre) -> bool:
    """
    Verifica si la foto de un jugador ha sido expresamente aprobada por el administrador.
    Si está pendiente de revisión, rechazada o no existe registro de aprobación, devuelve False.
    """
    if not nombre:
        return False

    _cargar_cache_aprobaciones()
    if not _APROBACIONES_CACHE:
        return False

    nom_str = str(nombre).strip().lower()
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        if nom_str.endswith(ext):
            nom_str = nom_str[:-len(ext)]
            break

    if not nom_str:
        return False

    variantes = [
        nom_str,
        nom_str.replace(" ", "_"),
        nom_str.replace("_", " "),
        nom_str.replace(".", ""),
        nom_str.replace(".", "_"),
        nom_str.replace(".", " ").replace("  ", " ").strip(),
    ]

    for v in variantes:
        reg = _APROBACIONES_CACHE.get(v)
        if reg and isinstance(reg, dict):
            # Aprobada debe ser True y no estar rechazada
            if reg.get("aprobada") is True and not reg.get("rechazada"):
                return True

    return False


def foto_disco_jugador(nombre):
    """
    Busca la foto física del jugador en disco en static/jugadores.
    Garantiza compatibilidad total con servidores Linux (case-sensitivity).
    Devuelve la URL del archivo o '/static/jugadores/default.png' si no existe en disco.
    """
    if not nombre:
        return "/static/jugadores/default.png"

    global _FOTOS_CACHE_LOADED
    if not _FOTOS_CACHE_LOADED:
        _recargar_cache_fotos()

    nom_str = str(nombre).strip()
    nom_clean = nom_str.lower()
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        if nom_clean.endswith(ext):
            nom_clean = nom_clean[:-len(ext)]
            break

    # 1. Búsqueda en el índice en memoria
    if nom_clean in _FOTOS_CACHE:
        return _FOTOS_CACHE[nom_clean]

    if f"{nom_clean}.png" in _FOTOS_CACHE:
        return _FOTOS_CACHE[f"{nom_clean}.png"]

    variantes = [
        nom_clean.replace(" ", "_"),
        nom_clean.replace("_", " "),
        nom_clean.replace(".", ""),
        nom_clean.replace(".", "_"),
        nom_clean.replace(".", " ").replace("  ", " ").strip(),
    ]
    for v in variantes:
        if v in _FOTOS_CACHE:
            return _FOTOS_CACHE[v]
        if f"{v}.png" in _FOTOS_CACHE:
            return _FOTOS_CACHE[f"{v}.png"]

    # 2. Verificación directa en disco con ruta absoluta por si se subieron archivos recientemente
    base_dir = Path(__file__).resolve().parent.parent
    jugadores_dir = base_dir / "static" / "jugadores"
    if jugadores_dir.exists():
        for ext in (".png", ".PNG", ".jpg", ".JPG", ".jpeg", ".webp"):
            # Con el nombre original (ej: L_Maximiano.png)
            f_orig = jugadores_dir / f"{nom_str}{ext}"
            if f_orig.exists():
                url = f"/static/jugadores/{f_orig.name}"
                _FOTOS_CACHE[nom_clean] = url
                return url
            # Con el nombre en minúsculas (ej: l_maximiano.png)
            f_low = jugadores_dir / f"{nom_clean}{ext}"
            if f_low.exists():
                url = f"/static/jugadores/{f_low.name}"
                _FOTOS_CACHE[nom_clean] = url
                return url

    return "/static/jugadores/default.png"


def foto_jugador(nombre, solo_aprobada: bool = True):
    """
    Busca la foto del jugador garantizando compatibilidad total con servidores Linux.
    Si solo_aprobada=True (por defecto):
    Los jugadores que no tengan la foto aprobada o la tengan rechazada mostrarán
    la foto por defecto (/static/jugadores/default.png) hasta que su foto sea aprobada.
    """
    if not nombre:
        return "/static/jugadores/default.png"

    if solo_aprobada and not es_foto_aprobada(nombre):
        return "/static/jugadores/default.png"

    return foto_disco_jugador(nombre)

def detectar_posicion_por_stats(st, tk, ps, sh):
    st = int(st)
    tk = int(tk)
    ps = int(ps)
    sh = int(sh)

    # 1) PORTERO
    if st >= 5 and tk == 1 and ps == 1 and sh == 1:
        return "GK"

    # 2) DEFENSA
    if tk > ps and tk > sh:
        return "DF"

    # 3) MEDIO DEFENSIVO
    if ps > tk and ps > sh and tk >= 5:
        return "DM"

    # 4) MEDIO OFENSIVO
    if ps > tk and ps > sh and sh >= 5:
        return "AM"

    # 5) MEDIO
    if ps > tk and ps > sh:
        return "MF"

    # 6) DELANTERO
    if sh > tk and sh > ps:
        return "FW"

    # CASO RARO (empates)
    return "MF"

def detectar_posicion_larga_por_stats(st, tk, ps, sh):
    st = int(st)
    tk = int(tk)
    ps = int(ps)
    sh = int(sh)

    # 1) PORTERO
    if st >= 5 and tk == 1 and ps == 1 and sh == 1:
        return "Portero"

    # 2) DEFENSA
    if tk > ps and tk > sh:
        return "Defensa"

    # 3) MEDIO DEFENSIVO
    if ps > tk and ps > sh and tk >= 5:
        return "Medio Defensivo"

    # 4) MEDIO OFENSIVO
    if ps > tk and ps > sh and sh >= 5:
        return "Medio Ofensivo"

    # 5) MEDIO
    if ps > tk and ps > sh:
        return "Medio"

    # 6) DELANTERO
    if sh > tk and sh > ps:
        return "Delantero"

    # CASO RARO (empates)
    return "MF"

def clave_orden_rol(j):
    """
    Criterio oficial de ordenación por rol/posición:
    - GK (Porteros): 1º ST, 2º KAb
    - DF (Defensas): 1º TK, 2º PS, 3º SH, 4º TAb, 5º PAb, 6º SAb
    - DM (Medios Defensivos): 1º PS, 2º TK, 3º SH, 4º PAb, 5º TAb, 6º SAb
    - MF / AM (Medios): 1º PS, 2º max(TK, SH), 3º min(TK, SH), 4º PAb, 5º max(TAb, SAb), 6º min(TAb, SAb)
    - FW (Delanteros): 1º SH, 2º PS, 3º TK, 4º SAb, 5º PAb, 6º TAb
    """
    pos = (j.get("pos") or "").upper()
    st = int(j.get("st") or 0)
    tk = int(j.get("tk") or 0)
    ps = int(j.get("ps") or 0)
    sh = int(j.get("sh") or 0)
    kab = int(j.get("kab") or 0)
    tab = int(j.get("tab") or 0)
    pab = int(j.get("pab") or 0)
    sab = int(j.get("sab") or 0)
    pot = float(j.get("potencial") or 0.0)

    # 1) PORTEROS
    if pos == "GK":
        return (1, -st, -kab, -pot)

    # 2) DEFENSAS
    if pos in ("DF", "CB", "LB", "RB"):
        return (2, -tk, -ps, -sh, -tab, -pab, -sab, -pot)

    # 3) MEDIOS DEFENSIVOS
    if pos == "DM":
        return (3, -ps, -tk, -sh, -pab, -tab, -sab, -pot)

    # 4) MEDIOS (MF): 1º PS, 2º max(TK,SH), 3º min(TK,SH), 4º PAb, 5º max(TAb,SAb), 6º min(TAb,SAb)
    if pos in ("MF", "CM", "LM", "RM"):
        return (4, -ps, -max(tk, sh), -min(tk, sh), -pab, -max(tab, sab), -min(tab, sab), -pot)

    # 5) MEDIOS OFENSIVOS (AM): 1º PS, 2º SH, 3º TK, 4º PAb, 5º SAb, 6º TAb
    if pos in ("AM", "RW", "LW", "CAM"):
        return (5, -ps, -sh, -tk, -pab, -sab, -tab, -pot)

    # 6) DELANTEROS (FW): 1º SH, 2º PS, 3º TK, 4º SAb, 5º PAb, 6º TAb
    if pos in ("FW", "ST", "CF"):
        return (6, -sh, -ps, -tk, -sab, -pab, -tab, -pot)

    return (99, -pot)


_CACHE_TODOS_JUGADORES: dict[str, list[dict]] = {}


def invalidar_cache_jugadores():
    """Limpia la caché de jugadores en memoria."""
    global _CACHE_TODOS_JUGADORES
    _CACHE_TODOS_JUGADORES.clear()


def cargar_todos_los_jugadores():
    from core.constants import equipos_liga, detectar_iso2, flag_svg
    from core.league_service import potencial_jugador
    from core.season_service import season_path, get_active_season_id
    active_sid = get_active_season_id()
    if active_sid in _CACHE_TODOS_JUGADORES:
        return _CACHE_TODOS_JUGADORES[active_sid]

    jugadores = []
    base = season_path("competiciones")
    if not base.exists():
        return jugadores

    for equipo, info in equipos_liga.items():
        div = info.get("division")
        if div not in (1, 2):
            continue
        archivos = list(base.glob(f"*/*/{equipo}.txt"))
        if not archivos:
            continue
        archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        ruta = archivos[0]

        tmp = cargar_jugadores(ruta)
        nombre_club = info.get("nombre") or traducir_equipos(str(equipo))
        color_club = info.get("color", "#0f172a")

        for fila in tmp:
            def _to_int(idx, default=0):
                val = fila[idx] if idx < len(fila) else ""
                return int(val) if str(val).lstrip("-").isdigit() else default

            st = _to_int(3)
            tk = _to_int(4)
            ps = _to_int(5)
            sh = _to_int(6)

            sueldo, media, secundario, col_sal = salario_jugador(st, tk, ps, sh)
            escala = "Secundaria" if col_sal == 1 else "Primaria"
            pot = round(potencial_jugador(st, tk, ps, sh), 2)

            pos = detectar_posicion_por_stats(st, tk, ps, sh)
            pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)

            iso = detectar_iso2(fila[2])
            bandera = flag_svg(iso)

            jugadores.append({
                "equipo_id": str(equipo),
                "equipo": nombre_club,
                "division": div,
                "color_club": color_club,
                "name": fila[0],
                "name_clean": fila[0].replace("_", " "),
                "age": _to_int(1),
                "nat": fila[2],
                "iso": iso,
                "flag": bandera,
                "st": st,
                "tk": tk,
                "ps": ps,
                "sh": sh,
                "ag": _to_int(7),
                "kab": _to_int(8),
                "tab": _to_int(9),
                "pab": _to_int(10),
                "sab": _to_int(11),
                "gam": _to_int(12),
                "sub": _to_int(13),
                "min": _to_int(14),
                "mom": _to_int(15),
                "gls": _to_int(21),
                "ass": _to_int(22),
                "dp": _to_int(23),
                "inj": _to_int(24),
                "sus": _to_int(25),
                "fit": _to_int(26, 100),
                "pos": pos,
                "pos_larga": pos_larga,
                "media": media,
                "secundario": secundario,
                "escala": escala,
                "potencial": pot,
                "salario": round(sueldo, 2),
                "salario_anual": round(sueldo * 2, 2),
                "foto": foto_jugador(fila[0]),
                "escudo": f"/static/escudos/{equipo}.png",
            })

    jugadores.sort(key=clave_orden_rol)
    _CACHE_TODOS_JUGADORES[active_sid] = jugadores
    return jugadores



# ========================================================================
# 📄 Parser del archivo alm.txt
# ========================================================================

def cargar_jugadores(path):
    jugadores = []
    with open(path, "r", encoding="utf-8") as f:
        lineas = f.readlines()

    for linea in lineas[2:]:
        if linea.strip() == "":
            continue
        partes = re.split(r"\s+", linea.strip())
        if len(partes) < 27:
            partes += [""] * (27 - len(partes))
        jugadores.append(partes)

    return jugadores


# ========================================================================
# 🏟️ Escaneo de posiciones y partidos jugados en la temporada
# ========================================================================

_POSICIONES_JUGADORES_CACHE = None

def _obtener_indice_posiciones_partidos():
    global _POSICIONES_JUGADORES_CACHE
    if _POSICIONES_JUGADORES_CACHE is not None:
        return _POSICIONES_JUGADORES_CACHE

    from core.season_service import season_path
    base = Path(season_path("competiciones"))
    if not base.exists():
        _POSICIONES_JUGADORES_CACHE = {}
        return _POSICIONES_JUGADORES_CACHE

    matches = [
        f for f in base.glob("*/*/*.txt")
        if not f.name.endswith("_resumen.txt")
        and f.name != f"{f.parent.name}.txt"
        and len(f.stem.split("_")) == 2
    ]

    index = {}
    for mf in matches:
        try:
            with open(mf, "r", encoding="utf-8", errors="ignore") as fp:
                content_mf = fp.read()
            idx = content_mf.lower().find("player statistics")
            if idx != -1:
                stat_part = content_mf[idx:]
                for line in stat_part.splitlines():
                    parts = line.split()
                    if len(parts) >= 8:
                        pname = parts[0].strip().lower()
                        pos = parts[1].upper()
                        if "|" in line:
                            after_pipe = line.split("|")[1].split()
                            m = int(after_pipe[0]) if after_pipe and after_pipe[0].isdigit() else 0
                        else:
                            m = int(parts[7]) if parts[7].isdigit() else 0
                        if m > 0 and pos in ("GK", "DF", "DM", "MF", "AM", "FW"):
                            if pname not in index:
                                index[pname] = {}
                            if pos not in index[pname]:
                                index[pname][pos] = {"partidos": 0, "minutos": 0}
                            index[pname][pos]["partidos"] += 1
                            index[pname][pos]["minutos"] += m
        except Exception:
            pass

    _POSICIONES_JUGADORES_CACHE = index
    return index


def invalidar_cache_posiciones_partidos():
    global _POSICIONES_JUGADORES_CACHE
    _POSICIONES_JUGADORES_CACHE = None


def obtener_posiciones_partidos_jugador(nombre_jugador: str, pos_defecto: str = "MF") -> dict:
    """
    Retorna el desglose de posiciones en las que ha participado el jugador en la temporada,
    con conteo de partidos y minutos jugados por posición.
    """
    index = _obtener_indice_posiciones_partidos()
    pname = nombre_jugador.strip().lower()
    raw_stats = index.get(pname, {})

    NOMBRES_POSICIONES = {
        "GK": "Portero",
        "DF": "Defensa",
        "DM": "Pivote Defensivo",
        "MF": "Centrocampista",
        "AM": "Mediapunta / Extremo",
        "FW": "Delantero",
    }

    COLORES_POSICIONES = {
        "GK": "#ff9800",
        "DF": "#3f51b5",
        "DM": "#009688",
        "MF": "#4caf50",
        "AM": "#8bc34a",
        "FW": "#f44336",
    }

    total_partidos = sum(v["partidos"] for v in raw_stats.values())
    total_minutos = sum(v["minutos"] for v in raw_stats.values())

    posicion_principal = None
    max_partidos = -1
    for pos, v in raw_stats.items():
        if v["partidos"] > max_partidos:
            max_partidos = v["partidos"]
            posicion_principal = pos

    if not posicion_principal:
        posicion_principal = (pos_defecto or "MF").upper()

    posiciones_map = {}
    for pos in ("FW", "AM", "MF", "DM", "DF", "GK"):
        p_data = raw_stats.get(pos, {"partidos": 0, "minutos": 0})
        pj = p_data["partidos"]
        mn = p_data["minutos"]
        pct = round((pj / total_partidos) * 100, 1) if total_partidos > 0 else 0.0
        posiciones_map[pos] = {
            "pos": pos,
            "nombre_pos": NOMBRES_POSICIONES.get(pos, pos),
            "partidos": pj,
            "minutos": mn,
            "porcentaje": pct,
            "es_principal": (pos == posicion_principal),
            "activa": pj > 0,
            "color": COLORES_POSICIONES.get(pos, "#64748b"),
            "clase": f"pos-{pos.lower()}",
        }

    lista_posiciones = []
    if raw_stats:
        for pos, v in sorted(raw_stats.items(), key=lambda x: x[1]["partidos"], reverse=True):
            item = posiciones_map[pos]
            lista_posiciones.append(item)
    else:
        item = posiciones_map.get(posicion_principal)
        if item:
            lista_posiciones.append(item)

    return {
        "total_partidos": total_partidos,
        "total_minutos": total_minutos,
        "posicion_principal": posicion_principal,
        "es_polivalente": len([p for p in raw_stats.values() if p["partidos"] > 0]) > 1,
        "num_posiciones_jugadas": len([p for p in raw_stats.values() if p["partidos"] > 0]),
        "posiciones_map": posiciones_map,
        "lista_posiciones": lista_posiciones,
    }

import os, re
from core.constants import traducir_equipos, detectar_posicion
from core.player_service import cargar_jugadores
from pathlib import Path

def cargar_clasificacion(ruta):
    tabla = []
    with open(ruta, "r", encoding="utf-8") as f:
        for line in f:
            p = line.strip().split()
            if len(p) < 10:
                continue

            puesto       = p[0]
            equipo       = p[1].replace("_", " ")
            pj           = p[2]
            ganados      = p[3]
            empatados    = p[4]
            perdidos     = p[5]
            gf           = p[6]
            gc           = p[7]
            dif          = p[8]
            puntos       = p[9]

            tabla.append([
                puesto, equipo, pj, ganados, empatados,
                perdidos, gf, gc, dif, puntos
            ])
    return tabla

# ===================================================================
#  Páginas de liga: lista todos los equipos disponibles
# ===================================================================
def leer_equipos(directorio):
    equipos = []
    archivos = os.listdir(directorio)

    for f in archivos:
        if f.endswith(".txt"):
            id_equipo = f[:-4]      # alm.txt → alm
            #nombre = id_equipo.replace("_", " ").title()
            nombre = traducir_equipos(id_equipo)
            escudo = f"/static/escudos/{id_equipo}.png"
            equipos.append({
                "id": id_equipo,
                "nombre": nombre,
                "escudo": escudo
            })

    return equipos

def cargar_potenciales():
    pot = {}
    ruta_pot = Path("potenciales.txt")
    if not ruta_pot.exists():
        ruta_pot = Path(__file__).resolve().parent.parent / "potenciales.txt"
    with open(ruta_pot, "r", encoding="utf-8") as f:
        next(f)  # saltar encabezado
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            media, metrica = linea.split("|")
            pot[int(media)] = float(metrica)
    return pot

POTENCIALES = cargar_potenciales()

def cargar_plantillas(jornada):
    from core.season_service import season_path
    ruta = str(season_path(f"competiciones/Liga/{jornada}"))
    equipos = {}
    if not os.path.isdir(ruta):
        return equipos

    jugadores = []
    for archivo in os.listdir(ruta):
        if not archivo.endswith(".txt"):
            continue

        equipo = archivo.replace(".txt", "")
        equipos[equipo] = []

        jugadores = cargar_jugadores(ruta+"/"+archivo)
        for k in jugadores:
            equipos[equipo].append({
                    "name": k[0],
                    "st": k[3],
                    "tk": k[4],
                    "ps": k[5],
                    "sh": k[6],
                })

       

    return equipos

def calcular_potencial_equipo(jugadores):
    total = 0
    for j in jugadores:
        total += potencial_jugador(j["st"], j["tk"], j["ps"], j["sh"])
    return round(total, 2)

def calcular_potencial_equipo_v2(jugadores,equipo):
    porteros = []
    campo = []

    for j in jugadores:
        pot = potencial_jugador(j["st"], j["tk"], j["ps"], j["sh"])
        st = int(j["st"])
        tk = int(j["tk"])
        ps = int(j["ps"])
        sh = int(j["sh"])
        posicion = detectar_posicion(st, tk, ps, sh)
        
        # añadirlo al propio jugador
        j["potencial"] = round(pot, 2)
        j["equipo"] = equipo
        j["posicion"] = posicion

    porteros = []
    campo = []

    jugadores_ordenados = sorted(jugadores, key=lambda x: x["potencial"], reverse=True)

    for j in jugadores_ordenados:
        pos = j["posicion"]

        if pos == 'GK':
            porteros.append(j)
        else:
            campo.append(j)

    mejor_portero = porteros[:1]
    mejores_jugadores = campo[:15]

    plantilla_final = mejor_portero + mejores_jugadores

    total_equipo = sum(j["potencial"] for j in plantilla_final)

    return {
        "potencial": round(total_equipo, 2),
        "numerojugadores": len(plantilla_final)
    }


def obtener_eventos_cronologicos():
    from core.season_service import season_path
    base = str(season_path("competiciones"))
    eventos = []
    if not os.path.isdir(base):
        return eventos

    for competicion in os.listdir(base):
        ruta_comp = os.path.join(base, competicion)
        if not os.path.isdir(ruta_comp):
            continue

        for fase in os.listdir(ruta_comp):
            if fase == "J99":
                continue

            ruta_fase = os.path.join(ruta_comp, fase)
            if not os.path.isdir(ruta_fase):
                continue

            eventos.append({
                "competicion": competicion,
                "fase": fase,
                "ruta": ruta_fase,
                "fecha": os.path.getmtime(ruta_fase)
            })

    eventos.sort(key=lambda x: x["fecha"])
    return eventos

def historial_potencial_equipo(equipo_id, max_eventos=10):
    eventos = obtener_eventos_cronologicos()
    historial = []

    for ev in reversed(eventos):  # empezamos por lo más reciente
        archivo = os.path.join(ev["ruta"], f"{equipo_id}.txt")
        if os.path.exists(archivo):
            jugadores = cargar_plantilla_desde_archivo(archivo)
            pot = calcular_potencial_equipo(jugadores)

            historial.append({
                "competicion": ev["competicion"],
                "fase": ev["fase"],
                "potencial": round(pot, 2),
                "fecha": ev["fecha"]
            })

            if len(historial) == max_eventos:
                break

    return list(reversed(historial))  # orden cronológico correcto

def cargar_plantilla_desde_archivo(ruta):
    jugadores = []

    with open(ruta, "r", encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue

            partes = linea.split()

            # Seguridad: evitamos líneas corruptas
            if len(partes) < 12:
                continue
          
            jugador = {
                "name": partes[0],
                "st": partes[3],
                "tk": partes[4],
                "ps": partes[5],
                "sh": partes[6]
            }

            jugadores.append(jugador)

    return jugadores


def calcular_tendencia(historial):
    if len(historial) < 2:
        return 0

    return round(historial[-1]["potencial"] - historial[0]["potencial"], 2)


def cargar_equipos_existentes():
    from core.season_service import season_path
    base = str(season_path("competiciones/Liga"))
    equipos = set()

    if not os.path.isdir(base):
        return []

    for jornada in os.listdir(base):
        if jornada == "J99":
            continue

        ruta_jornada = os.path.join(base, jornada)
        if not os.path.isdir(ruta_jornada):
            continue

        for archivo in os.listdir(ruta_jornada):
            if archivo.endswith(".txt"):
                equipo = archivo.replace(".txt", "")
                equipos.add(equipo)

    return sorted(equipos)


def obtener_jornadas():
    from core.season_service import season_path
    base = season_path("competiciones/Liga")
    if not base.exists():
        return []
    carpetas = [c for c in base.iterdir() if c.is_dir()]
    carpetas.sort(key=lambda x: x.stat().st_mtime, reverse=True)
    nombres = [c.name for c in carpetas]  
    return nombres

def potencial_jugador(st, tk, ps, sh):
    st = int(st)
    tk = int(tk)
    ps = int(ps)
    sh = int(sh)

    # ordenar stats de mayor a menor
    valores = sorted([st, tk, ps, sh], reverse=True)
    top1, top2, top3 = valores[0], valores[1], valores[2]

    # factor principal para top1
    factor1 = POTENCIALES.get(top1, 0)
    factor2 = POTENCIALES.get(top2, 0) * 0.75
    factor3 = POTENCIALES.get(top3, 0) * 0.30

    return (top1 * factor1) + (top2 * factor2) + (top3 * factor3)


_CACHE_CLASIFICACION_JORNADAS: dict[tuple, list[dict]] = {}


def invalidar_cache_clasificacion():
    """Limpia la caché de clasificaciones calculadas en memoria."""
    global _CACHE_CLASIFICACION_JORNADAS
    _CACHE_CLASIFICACION_JORNADAS.clear()


def calcular_clasificacion_desde_jornadas(division: int, base_dirs: list[str | Path], max_jornada: int = 30) -> list[dict]:
    """
    Calcula dinámicamente la tabla de clasificación para una división (1, 2 o 0 para todas)
    a partir de los partidos jugados en las jornadas disponibles hasta max_jornada.
    Utiliza caché en memoria indexada por temporada, directorios y fechas de modificación.
    """
    from core.parser.parser_ronda import ParserRonda
    from core.constants import equipos_liga
    from core.season_service import season_path, get_active_season_id

    # 1. Comprobación de caché
    max_mtime = 0.0
    for bd in base_dirs:
        try:
            bp = season_path(bd)
            if bp.exists():
                mt = bp.stat().st_mtime
                if mt > max_mtime:
                    max_mtime = mt
        except Exception:
            pass

    div_key = tuple(division) if isinstance(division, (list, tuple, set)) else division
    cache_key = (get_active_season_id(), div_key, tuple(str(b) for b in base_dirs), max_jornada, max_mtime)
    if cache_key in _CACHE_CLASIFICACION_JORNADAS:
        return _CACHE_CLASIFICACION_JORNADAS[cache_key]

    p = ParserRonda(equipos_liga)

    p = ParserRonda(equipos_liga)
    if division in (0, None, (1, 2), [1, 2]):
        div_filter = lambda d: d in (1, 2)
    elif isinstance(division, (list, tuple, set)):
        div_filter = lambda d: d in division
    else:
        div_filter = lambda d: d == division

    comp_slug_default = "Primera" if division == 1 else ("Segunda" if division == 2 else "Federacion")

    stats = {
        cod: {
            'id': cod,
            'nombre': info['nombre'],
            'color': info.get('color', '#0f172a'),
            'escudo': f"/static/escudos/{cod}.png",
            'pj': 0, 'pg': 0, 'pe': 0, 'pp': 0,
            'gf': 0, 'gc': 0, 'dif': 0, 'pts': 0,
            'casa': {'pj': 0, 'pg': 0, 'pe': 0, 'pp': 0, 'gf': 0, 'gc': 0, 'dif': 0, 'pts': 0},
            'fuera': {'pj': 0, 'pg': 0, 'pe': 0, 'pp': 0, 'gf': 0, 'gc': 0, 'dif': 0, 'pts': 0},
            'historial_partidos': []
        }
        for cod, info in equipos_liga.items() if div_filter(info.get('division'))
    }
    partidos_procesados = set()

    limite_jornada = max(1, min(30, int(max_jornada)))
    for j in range(1, limite_jornada + 1):
        for base_dir in base_dirs:
            from core.season_service import season_path
            base_path = season_path(base_dir)
            if not base_path.exists():
                continue
            dir_j = base_path / f"J{j}"
            if not dir_j.exists():
                continue
            ronda = p.parsear(dir_j)
            if not ronda or not ronda.partidos:
                continue
            for m in ronda.partidos:
                loc = getattr(m.local, 'codigo', None)
                vis = getattr(m.visitante, 'codigo', None)
                gl = m.goles_local
                gv = m.goles_visitante
                clave_m = (j, loc, vis)
                if clave_m in partidos_procesados:
                    continue
                if loc in stats and vis in stats and gl is not None and gv is not None:
                    partidos_procesados.add(clave_m)
                    nom_loc = stats[loc]['nombre']
                    nom_vis = stats[vis]['nombre']
                    url_rep = f"/reporte/{comp_slug_default}/J{j}/{loc}_{vis}"

                    stats[loc]['pj'] += 1
                    stats[vis]['pj'] += 1
                    stats[loc]['gf'] += gl
                    stats[loc]['gc'] += gv
                    stats[vis]['gf'] += gv
                    stats[vis]['gc'] += gl
                    stats[loc]['dif'] += (gl - gv)
                    stats[vis]['dif'] += (gv - gl)

                    stats[loc]['casa']['pj'] += 1
                    stats[loc]['casa']['gf'] += gl
                    stats[loc]['casa']['gc'] += gv
                    stats[loc]['casa']['dif'] += (gl - gv)

                    stats[vis]['fuera']['pj'] += 1
                    stats[vis]['fuera']['gf'] += gv
                    stats[vis]['fuera']['gc'] += gl
                    stats[vis]['fuera']['dif'] += (gv - gl)

                    if gl > gv:
                        stats[loc]['pg'] += 1
                        stats[loc]['pts'] += 3
                        stats[vis]['pp'] += 1
                        stats[loc]['casa']['pg'] += 1
                        stats[loc]['casa']['pts'] += 3
                        stats[vis]['fuera']['pp'] += 1
                        res_loc, res_vis = 'V', 'D'
                    elif gl < gv:
                        stats[vis]['pg'] += 1
                        stats[vis]['pts'] += 3
                        stats[loc]['pp'] += 1
                        stats[vis]['fuera']['pg'] += 1
                        stats[vis]['fuera']['pts'] += 3
                        stats[loc]['casa']['pp'] += 1
                        res_loc, res_vis = 'D', 'V'
                    else:
                        stats[loc]['pe'] += 1
                        stats[loc]['pts'] += 1
                        stats[vis]['pe'] += 1
                        stats[vis]['pts'] += 1
                        stats[loc]['casa']['pe'] += 1
                        stats[loc]['casa']['pts'] += 1
                        stats[vis]['fuera']['pe'] += 1
                        stats[vis]['fuera']['pts'] += 1
                        res_loc, res_vis = 'E', 'E'

                    stats[loc]['historial_partidos'].append({
                        'jornada': j,
                        'res': res_loc,
                        'detalle': f"J{j}: {nom_loc} {gl} - {gv} {nom_vis}",
                        'url': url_rep
                    })
                    stats[vis]['historial_partidos'].append({
                        'jornada': j,
                        'res': res_vis,
                        'detalle': f"J{j}: {nom_loc} {gl} - {gv} {nom_vis}",
                        'url': url_rep
                    })

    tabla = sorted(
        stats.values(),
        key=lambda x: (-x['pts'], -x['dif'], -x['gf'], x['nombre'])
    )
    max_pts = tabla[0]['pts'] if tabla and tabla[0]['pts'] > 0 else 1
    for idx, row in enumerate(tabla, 1):
        row['puesto'] = idx
        hist = sorted(row['historial_partidos'], key=lambda h: h['jornada'])
        row['racha'] = hist[-5:]
        row['rendimiento'] = round((row['pts'] / (row['pj'] * 3)) * 100, 1) if row['pj'] > 0 else 0.0
        row['pct_lider'] = round((row['pts'] / max_pts) * 100, 1) if max_pts > 0 else 0.0
    _CACHE_CLASIFICACION_JORNADAS[cache_key] = tabla
    return tabla


def guardar_clasificacion_txt(tabla: list[dict], ruta_archivo: str | Path):
    """
    Guarda la tabla de clasificación en formato estándar clasificacion.txt solo si el contenido cambia.
    """
    from core.season_service import season_path
    ruta = season_path(ruta_archivo)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    lineas = []
    for r in tabla:
        nombre_clean = r['nombre'].replace(" ", "_")
        lineas.append(f"{r['puesto']} {nombre_clean} {r['pj']} {r['pg']} {r['pe']} {r['pp']} {r['gf']} {r['gc']} {r['dif']} {r['pts']}")
    nuevo_contenido = "\n".join(lineas) + "\n"
    if ruta.exists():
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                if f.read() == nuevo_contenido:
                    return  # Ya está actualizado, evitar I/O redundante
        except Exception:
            pass
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(nuevo_contenido)

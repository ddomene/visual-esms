import re
import urllib.request
import unicodedata
import random
import shutil
import logging
from pathlib import Path

from core.season_service import season_path
from core.constants import equipos_liga, nombre_a_abreviatura, EQUIPOS
from core.press_service import ESTADIOS_LFV, invalidar_cache_prensa
from core.carrusel_service import invalidar_cache_carrusel
from core.parser.parser_ronda import ParserRonda

logger = logging.getLogger(__name__)

CONFIG_COPAS = {
    "rey": {
        "slug": "rey",
        "nombre": "Copa del Rey",
        "carpeta": "competiciones/Rey",
        "color": "#d97706",
        "bg_color": "#fef3c7",
        "icono": "/static/trofeos/rey.png",
        "icono_fa": "fa-crown",
        "url_cuadro": "/coparey",
        "rondas": ["Dieciseisavos", "Octavos", "Cuartos", "Semifinales", "Final"],
        "max_equipos_ronda": {
            "Dieciseisavos": 32,
            "Octavos": 16,
            "Cuartos": 8,
            "Semifinales": 4,
            "Final": 2
        }
    },
    "regional": {
        "slug": "regional",
        "nombre": "Copa Regional",
        "carpeta": "competiciones/Regional",
        "color": "#ea580c",
        "bg_color": "#ffedd5",
        "icono": "/static/trofeos/regional.png",
        "icono_fa": "fa-flag",
        "url_cuadro": "/regional",
        "rondas": ["Octavos", "Cuartos", "Semifinales", "Final"],
        "max_equipos_ronda": {
            "Octavos": 16,
            "Cuartos": 8,
            "Semifinales": 4,
            "Final": 2
        }
    },
    "federacion": {
        "slug": "federacion",
        "nombre": "Copa Federación",
        "carpeta": "competiciones/Federacion",
        "color": "#0d9488",
        "bg_color": "#ccfbf1",
        "icono": "/static/trofeos/federacion.png",
        "icono_fa": "fa-shield-halved",
        "url_cuadro": "/federacion",
        "rondas": ["Previa", "Octavos", "Cuartos", "Semifinales", "Final"],
        "max_equipos_ronda": {
            "Previa": 32,
            "Octavos": 16,
            "Cuartos": 8,
            "Semifinales": 4,
            "Final": 2
        }
    },
    "supercopa": {
        "slug": "supercopa",
        "nombre": "Supercopa",
        "carpeta": "competiciones/Supercopa",
        "color": "#e11d48",
        "bg_color": "#ffe4e6",
        "icono": "/static/trofeos/supercopa.png",
        "icono_fa": "fa-trophy",
        "url_cuadro": "/supercopa",
        "rondas": ["Cuartos", "Semifinales", "Final"],
        "max_equipos_ronda": {
            "Cuartos": 8,
            "Semifinales": 4,
            "Final": 2
        }
    }
}


def _buscar_ruta_roster_mas_reciente(equipo_id: str) -> Path | None:
    """Busca el archivo de plantilla (.txt) más reciente de un equipo."""
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.rglob(f"{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return archivos[0]


def _normalizar_texto(texto: str) -> str:
    """Elimina acentos y normaliza espacios para comparaciones textuales."""
    if not texto:
        return ""
    n = ''.join(c for c in unicodedata.normalize('NFD', texto.lower()) if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', n).strip()


def resolver_codigo_equipo(nombre_raw: str) -> str | None:
    """Resuelve cualquier variante de nombre de equipo a su código oficial ESMS."""
    if not nombre_raw:
        return None
    
    # 1. nombre_a_abreviatura estándar
    cod = nombre_a_abreviatura(nombre_raw)
    if cod and cod in equipos_liga:
        return cod

    # 2. Búsqueda exacta insensible a mayúsculas y acentos
    raw_norm = _normalizar_texto(nombre_raw)
    for c, info in equipos_liga.items():
        if _normalizar_texto(info.get("nombre", "")) == raw_norm:
            return c
        if _normalizar_texto(EQUIPOS.get(c, "")) == raw_norm:
            return c
        if c.lower() == raw_norm:
            return c

    # 3. Búsqueda por subcadena relevante
    for c, info in equipos_liga.items():
        nom_norm = _normalizar_texto(info.get("nombre", ""))
        if raw_norm in nom_norm or nom_norm in raw_norm:
            return c

    return None


def obtener_info_competicion(comp_slug: str) -> dict | None:
    """Devuelve la configuración de la competición de copa solicitada (oficial o personalizada)."""
    s = (comp_slug or "rey").strip().lower()
    if s in CONFIG_COPAS:
        return CONFIG_COPAS[s]
    try:
        from core.competition_service import get_dynamic_cup_draw_configs
        return get_dynamic_cup_draw_configs().get(s)
    except Exception:
        return None


def obtener_todas_copas() -> dict:
    """Devuelve el diccionario unificado de copas oficiales + personalizadas."""
    merged = dict(CONFIG_COPAS)
    try:
        from core.competition_service import get_dynamic_cup_draw_configs
        merged.update(get_dynamic_cup_draw_configs())
    except Exception:
        pass
    return merged


def obtener_estado_ronda(comp_slug: str, ronda_nom: str) -> dict:
    """
    Comprueba el estado de una ronda en una competición de copa:
    - 'pendiente': No existe o carpeta vacía sin partidos.
    - 'programada': Archivo {Ronda}.txt existe con partidos sin disputar.
    - 'jugada': Existen actas individuales o marcadores jugados.
    """
    cfg = obtener_info_competicion(comp_slug)
    if not cfg:
        raise ValueError(f"Competición de copa '{comp_slug}' no reconocida.")

    dir_ronda = season_path(f"{cfg['carpeta']}/{ronda_nom}")
    fichero_ronda = dir_ronda / f"{ronda_nom}.txt"
    if not fichero_ronda.exists():
        fichero_ronda = dir_ronda / f"{ronda_nom.lower()}.txt"

    if not dir_ronda.exists() or not fichero_ronda.exists():
        return {
            "competicion": cfg["slug"],
            "competicion_nombre": cfg["nombre"],
            "ronda": ronda_nom,
            "estado": "pendiente",
            "carpeta_existe": dir_ronda.exists(),
            "partidos": [],
            "total_partidos": 0
        }

    # Comprobar si hay partidos jugados
    txt_files = [f for f in dir_ronda.glob("*.txt") if f.stem.lower() != ronda_nom.lower() and "_" in f.stem]
    es_jugada = len(txt_files) > 0
    if not es_jugada:
        try:
            txt_res = fichero_ronda.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\d+\s*-\s*\d+", txt_res):
                es_jugada = True
        except Exception:
            pass

    # Parsear partidos actuales con ParserRonda
    partidos_parsed = []
    try:
        pr = ParserRonda(equipos_liga)
        r = pr.parsear(dir_ronda)
        if r and r.partidos:
            for p in r.partidos:
                c_loc = getattr(p.local, "codigo", "")
                c_vis = getattr(p.visitante, "codigo", "")
                partidos_parsed.append({
                    "id": p.id,
                    "orden": p.orden,
                    "local_id": c_loc,
                    "local_nombre": p.local.nombre if p.local else c_loc,
                    "local_escudo": f"/static/escudos/{c_loc}.png" if c_loc else "",
                    "visitante_id": c_vis,
                    "visitante_nombre": p.visitante.nombre if p.visitante else c_vis,
                    "visitante_escudo": f"/static/escudos/{c_vis}.png" if c_vis else "",
                    "goles_local": p.goles_local,
                    "goles_visitante": p.goles_visitante,
                    "ganador_id": getattr(p.ganador, "codigo", None) if p.ganador else None,
                    "estadio": ESTADIOS_LFV.get(c_loc, f"Estadio de {p.local.nombre if p.local else c_loc}")
                })
    except Exception as e:
        logger.warning(f"Error parseando ronda actual {comp_slug} {ronda_nom}: {e}")

    estado = "jugada" if es_jugada else ("programada" if partidos_parsed else "pendiente")

    return {
        "competicion": cfg["slug"],
        "competicion_nombre": cfg["nombre"],
        "ronda": ronda_nom,
        "estado": estado,
        "carpeta_existe": dir_ronda.exists(),
        "partidos": partidos_parsed,
        "total_partidos": len(partidos_parsed)
    }


def obtener_clasificados_ronda_anterior(comp_slug: str, ronda_nom: str) -> dict:
    """
    Localiza los equipos clasificados de la ronda inmediatamente anterior en la copa.
    Por ejemplo, para Cuartos busca los 8 ganadores de Octavos.
    """
    cfg = obtener_info_competicion(comp_slug)
    if not cfg:
        raise ValueError(f"Competición de copa '{comp_slug}' no reconocida.")

    rondas = cfg["rondas"]
    if ronda_nom not in rondas:
        return {
            "ronda_anterior": None,
            "ronda_anterior_jugada": False,
            "clasificados": [],
            "total_clasificados": 0,
            "esperados": cfg["max_equipos_ronda"].get(ronda_nom, 8)
        }

    idx = rondas.index(ronda_nom)
    esperados = cfg["max_equipos_ronda"].get(ronda_nom, 8)
    if idx == 0:
        # Es la primera ronda del torneo: los participantes son todos los clasificados disponibles
        clasificados_iniciales = []
        for c, info in sorted(equipos_liga.items(), key=lambda x: x[1].get("nombre", "")):
            if c != "lib":
                clasificados_iniciales.append({
                    "id": c,
                    "nombre": info.get("nombre", c),
                    "escudo": f"/static/escudos/{c}.png",
                    "division": info.get("division", 1),
                    "procedencia": "Participante del Torneo"
                })
        return {
            "ronda_anterior": None,
            "ronda_anterior_jugada": True,
            "clasificados": clasificados_iniciales,
            "total_clasificados": len(clasificados_iniciales),
            "esperados": esperados
        }

    ronda_ant_nom = rondas[idx - 1]
    dir_ant = season_path(f"{cfg['carpeta']}/{ronda_ant_nom}")
    if not dir_ant.exists():
        return {
            "ronda_anterior": ronda_ant_nom,
            "ronda_anterior_jugada": False,
            "clasificados": [],
            "total_clasificados": 0,
            "esperados": esperados
        }

    pr = ParserRonda(equipos_liga)
    r = pr.parsear(dir_ant)
    clasificados = []
    ids_vistos = set()

    if r and r.partidos:
        for p in r.partidos:
            gan = p.ganador
            if gan and getattr(gan, "codigo", None):
                c = gan.codigo
                if c not in ids_vistos:
                    ids_vistos.add(c)
                    info = equipos_liga.get(c, {})
                    clasificados.append({
                        "id": c,
                        "nombre": info.get("nombre", gan.nombre),
                        "escudo": f"/static/escudos/{c}.png",
                        "division": info.get("division", 1),
                        "procedencia": f"Ganador {p.local.nombre} vs {p.visitante.nombre}"
                    })

    # Si no se determinaron ganadores por no estar jugada, devolver aviso
    return {
        "ronda_anterior": ronda_ant_nom,
        "ronda_anterior_jugada": len(clasificados) > 0,
        "clasificados": clasificados,
        "total_clasificados": len(clasificados),
        "esperados": esperados
    }


def parsear_url_sortea2(url: str) -> dict:
    """
    Descarga e interpreta los resultados de un sorteo público en sortea2.com.
    Extrae los enfrentamientos (Local - Visitante) y los traduce a los códigos oficiales de Visual ESMS.
    """
    from core.security_utils import safe_read_http_response, validate_public_http_url

    clean_url = validate_public_http_url((url or "").strip())

    req = urllib.request.Request(
        clean_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept-Language": "es-ES,es;q=0.9,en;q=0.8"
        }
    )

    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            html = safe_read_http_response(response, max_bytes=5 * 1024 * 1024).decode("utf-8", errors="ignore")
    except Exception as e:
        raise ValueError(f"No se pudo descargar la página de Sortea2: {e}")

    # Extraer título del sorteo
    m_title = re.search(r'<title>(.*?)</title>', html, re.I)
    titulo_sorteo = ""
    if m_title:
        titulo_sorteo = re.sub(r'Sortea2\s*-\s*Resultados del sorteo\s*', '', m_title.group(1), flags=re.I).strip()
        titulo_sorteo = re.sub(r'&[a-zA-Z0-9#]+;', ' ', titulo_sorteo).strip()

    # Extraer bloque de resultados
    bloques_resultados = re.findall(r'<div[^>]*class="[^"]*sorteo_results[^"]*"[^>]*>(.*?)</div>', html, re.S | re.I)
    lineas_raw = []
    if bloques_resultados:
        for b in bloques_resultados:
            lis = re.findall(r'<li[^>]*>(.*?)</li>', b, re.S | re.I)
            for li in lis:
                t = re.sub(r'<[^>]+>', ' ', li).strip()
                t = re.sub(r'\s+', ' ', t)
                if t:
                    lineas_raw.append(t)
    else:
        # Fallback a cualquier <ol> o lista
        for ol in re.findall(r'<ol[^>]*>(.*?)</ol>', html, re.S | re.I):
            for li in re.findall(r'<li[^>]*>(.*?)</li>', ol, re.S | re.I):
                t = re.sub(r'<[^>]+>', ' ', li).strip()
                t = re.sub(r'\s+', ' ', t)
                if "-" in t or " vs " in t.lower():
                    lineas_raw.append(t)

    if not lineas_raw:
        raise ValueError("No se encontraron emparejamientos en la página de Sortea2.")

    # Deduplicar preservando orden
    lineas_dedup = []
    for l in lineas_raw:
        if l not in lineas_dedup:
            lineas_dedup.append(l)

    return _convertir_lineas_a_enfrentamientos(lineas_dedup, titulo_sorteo)


def parsear_texto_enfrentamientos(texto: str) -> dict:
    """Interpreta texto plano pegado por el usuario con enfrentamientos de copa."""
    lineas = [l.strip() for l in (texto or "").splitlines() if l.strip()]
    if not lineas:
        raise ValueError("El texto introducido está vacío.")

    return _convertir_lineas_a_enfrentamientos(lineas, "Sorteo Manual")


def _convertir_lineas_a_enfrentamientos(lineas: list[str], titulo_sorteo: str = "") -> dict:
    """Función auxiliar que toma líneas de texto y resuelve los pares a objetos Partido."""
    partidos = []
    errores = []

    for idx, linea in enumerate(lineas, start=1):
        # Limpiar prefijos numéricos: "1. Barcelona - Sporting" -> "Barcelona - Sporting"
        l_clean = re.sub(r'^\d+[\.\)\-\:\s]+\s*', '', linea).strip()
        parts = re.split(r'\s+-\s+|\s+vs\.?\s+', l_clean, maxsplit=1, flags=re.IGNORECASE)
        if len(parts) != 2:
            errores.append(f"Línea no reconocida como cruce: '{linea}'")
            continue

        loc_raw = parts[0].strip()
        vis_raw = parts[1].strip()

        loc_cod = resolver_codigo_equipo(loc_raw)
        vis_cod = resolver_codigo_equipo(vis_raw)

        if not loc_cod:
            errores.append(f"No se reconoció el equipo local '{loc_raw}' en el cruce '{linea}'")
            continue
        if not vis_cod:
            errores.append(f"No se reconoció el equipo visitante '{vis_raw}' en el cruce '{linea}'")
            continue
        if loc_cod == vis_cod:
            errores.append(f"El equipo '{loc_raw}' no puede jugar contra sí mismo en el cruce '{linea}'")
            continue

        loc_info = equipos_liga.get(loc_cod, {})
        vis_info = equipos_liga.get(vis_cod, {})

        partidos.append({
            "orden": idx,
            "local_id": loc_cod,
            "local_nombre": loc_info.get("nombre", EQUIPOS.get(loc_cod, loc_raw)),
            "local_escudo": f"/static/escudos/{loc_cod}.png",
            "visitante_id": vis_cod,
            "visitante_nombre": vis_info.get("nombre", EQUIPOS.get(vis_cod, vis_raw)),
            "visitante_escudo": f"/static/escudos/{vis_cod}.png",
            "estadio": ESTADIOS_LFV.get(loc_cod, f"Estadio de {loc_info.get('nombre', loc_raw)}"),
            "texto_original": linea
        })

    return {
        "titulo": titulo_sorteo,
        "partidos": partidos,
        "total_partidos": len(partidos),
        "errores": errores
    }


def generar_sorteo_aleatorio(equipos_ids: list[str]) -> list[dict]:
    """Genera un sorteo puro emparejando aleatoriamente la lista de equipos participantes."""
    shuffled = list(dict.fromkeys(equipos_ids))
    random.shuffle(shuffled)

    partidos = []
    for i in range(0, len(shuffled) - 1, 2):
        loc_cod = shuffled[i]
        vis_cod = shuffled[i + 1]
        loc_info = equipos_liga.get(loc_cod, {})
        vis_info = equipos_liga.get(vis_cod, {})
        partidos.append({
            "orden": len(partidos) + 1,
            "local_id": loc_cod,
            "local_nombre": loc_info.get("nombre", EQUIPOS.get(loc_cod, loc_cod)),
            "local_escudo": f"/static/escudos/{loc_cod}.png",
            "visitante_id": vis_cod,
            "visitante_nombre": vis_info.get("nombre", EQUIPOS.get(vis_cod, vis_cod)),
            "visitante_escudo": f"/static/escudos/{vis_cod}.png",
            "estadio": ESTADIOS_LFV.get(loc_cod, f"Estadio de {loc_info.get('nombre', loc_cod)}"),
        })

    return partidos


def guardar_enfrentamientos_copa(
    comp_slug: str,
    ronda_nom: str,
    enfrentamientos: list[dict],
    sobrescribir: bool = False,
    copiar_plantillas: bool = True
) -> dict:
    """
    Escribe el archivo oficial {Ronda}.txt en competiciones/{Comp}/{Ronda}/{Ronda}.txt
    y copia opcionalmente las plantillas (.txt) de los equipos participantes para preparar
    la simulación definitiva.
    """
    cfg = obtener_info_competicion(comp_slug)
    if not cfg:
        raise ValueError(f"Competición de copa '{comp_slug}' no reconocida.")

    if not enfrentamientos:
        raise ValueError("La lista de enfrentamientos está vacía.")

    # Validar equipos
    equipos_participantes = set()
    for m in enfrentamientos:
        l_id = (m.get("local_id") or "").strip().lower()
        v_id = (m.get("visitante_id") or "").strip().lower()
        if not l_id or l_id not in equipos_liga:
            raise ValueError(f"Código de equipo local inválido: '{l_id}'")
        if not v_id or v_id not in equipos_liga:
            raise ValueError(f"Código de equipo visitante inválido: '{v_id}'")
        if l_id == v_id:
            raise ValueError(f"Un equipo no puede enfrentarse a sí mismo: '{l_id}'")
        if l_id in equipos_participantes:
            raise ValueError(f"El equipo '{equipos_liga[l_id]['nombre']}' aparece repetido como local.")
        if v_id in equipos_participantes:
            raise ValueError(f"El equipo '{equipos_liga[v_id]['nombre']}' aparece repetido como visitante.")
        equipos_participantes.add(l_id)
        equipos_participantes.add(v_id)

    dir_ronda = season_path(f"{cfg['carpeta']}/{ronda_nom}")
    fichero_ronda = dir_ronda / f"{ronda_nom}.txt"

    # Protección contra sobrescritura de rondas ya jugadas
    estado_prev = obtener_estado_ronda(comp_slug, ronda_nom)
    if estado_prev["estado"] == "jugada" and not sobrescribir:
        raise ValueError(
            f"La ronda {ronda_nom} de {cfg['nombre']} ya contiene partidos jugados con resultados oficiales. "
            f"Activa la casilla de confirmación para sobrescribir."
        )

    dir_ronda.mkdir(parents=True, exist_ok=True)

    # Ordenar enfrentamientos para respetar la continuidad del cuadro si existe ronda anterior
    try:
        info_prev = obtener_clasificados_ronda_anterior(comp_slug, ronda_nom)
        clasificados_ant = info_prev.get("clasificados", [])
        if clasificados_ant and len(clasificados_ant) >= len(enfrentamientos) * 2:
            eq_a_pos = {c["id"]: idx for idx, c in enumerate(clasificados_ant)}
            def _score_cruce(m):
                l_pos = eq_a_pos.get(m["local_id"].strip().lower(), 99)
                v_pos = eq_a_pos.get(m["visitante_id"].strip().lower(), 99)
                return min(l_pos, v_pos)
            enfrentamientos = sorted(enfrentamientos, key=_score_cruce)
    except Exception as e:
        logger.warning(f"No se pudo auto-alinear los enfrentamientos con el cuadro: {e}")

    # Construir contenido estándar ESMS
    sep = "-" * 92
    lineas = []
    for m in enfrentamientos:
        l_id = m["local_id"].strip().lower()
        v_id = m["visitante_id"].strip().lower()
        nom_l = equipos_liga[l_id]["nombre"]
        nom_v = equipos_liga[v_id]["nombre"]
        lineas.append(sep)
        lineas.append(f"{nom_l} - {nom_v}")

    lineas.append(sep)
    lineas.append("")

    fichero_ronda.write_text("\n".join(lineas), encoding="utf-8")

    # Copiar plantillas de los clubes a la carpeta de la ronda
    plantillas_copiadas = []
    plantillas_omitidas = []
    if copiar_plantillas:
        for eq_id in sorted(equipos_participantes):
            ruta_origen = _buscar_ruta_roster_mas_reciente(eq_id)
            if ruta_origen and ruta_origen.exists():
                destino = dir_ronda / f"{eq_id}.txt"
                try:
                    shutil.copy2(ruta_origen, destino)
                    plantillas_copiadas.append(eq_id)
                except Exception as e:
                    plantillas_omitidas.append(f"{eq_id}: {e}")
            else:
                plantillas_omitidas.append(f"{eq_id}: no encontrada")

    # Invalidar cachés
    try:
        invalidar_cache_prensa()
    except Exception:
        pass
    try:
        invalidar_cache_carrusel()
    except Exception:
        pass

    return {
        "status": "ok",
        "mensaje": f"Se generaron {len(enfrentamientos)} enfrentamientos oficiales para {cfg['nombre']} - {ronda_nom}.",
        "competicion": cfg["slug"],
        "competicion_nombre": cfg["nombre"],
        "ronda": ronda_nom,
        "fichero_creado": str(fichero_ronda),
        "total_partidos": len(enfrentamientos),
        "plantillas_copiadas": len(plantillas_copiadas),
        "url_cuadro": cfg["url_cuadro"]
    }

"""
Servicio multi-fuente de descarga y procesamiento de caras de jugadores para Visual ESMS.
Soporta 5 fuentes:
1. Transfermarkt (Retratos oficiales de alta calidad)
2. TheSportsDB (Cutouts transparentes y fotos oficiales)
3. Wikipedia (Infobox oficial a través de REST summary API en español e inglés)
4. Wikidata (Propiedad P18 vinculada a entidad oficial de futbolista)
5. Wikimedia Commons (Buscador directo de retratos deportivos)
"""

import os
import io
import re
import time
import json
import urllib.parse
from pathlib import Path
from typing import Optional, Generator, Dict, Any, List, Union
try:
    import requests
except ImportError:
    requests = None
from PIL import Image

from core.player_service import (
    _recargar_cache_fotos,
    foto_jugador,
    foto_disco_jugador,
    es_foto_aprobada,
    invalidar_cache_aprobaciones,
    invalidar_cache_jugadores,
    cargar_todos_los_jugadores,
)
from core.national_team_service import MAPA_PAISES

# Flag global para permitir cancelar procesos batch en curso desde el admin
_CANCELAR_PROCESO = False

HEADERS_DESKTOP = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}

HEADERS_API = {
    "User-Agent": "VisualESMS-FaceBot/2.0 (https://github.com/ddomene/visual-esms)",
    "Accept": "application/json",
}

# Diccionario de equivalencias para jugadores estrella y nombres ESMS conocidos
JUGADORES_CONOCIDOS = {
    "k_mbappe": "Kylian Mbappé",
    "vinicius_jr": "Vinícius Júnior",
    "l_yamal": "Lamine Yamal",
    "f_valverde": "Federico Valverde",
    "j_bellingham": "Jude Bellingham",
    "r_lewandowski": "Robert Lewandowski",
    "a_griezmann": "Antoine Griezmann",
    "l_modric": "Luka Modrić",
    "i_williams": "Iñaki Williams",
    "n_williams": "Nico Williams",
    "a_sorloth": "Alexander Sørloth",
    "j_alvarez": "Julián Álvarez",
    "d_olmo": "Dani Olmo",
    "f_torres": "Ferran Torres",
    "a_pozo": "Alejandro Pozo",
    "l_maximiano": "Luís Maximiano",
    "g_mamardashvili": "Giorgi Mamardashvili",
    "f_de_jong": "Frenkie de Jong",
    "t_courtois": "Thibaut Courtois",
    "j_oblak": "Jan Oblak",
    "m_ter_stegen": "Marc-André ter Stegen",
    "e_camavinga": "Eduardo Camavinga",
    "a_tchouameni": "Aurélien Tchouaméni",
    "rodrygo": "Rodrygo",
    "e_militao": "Éder Militão",
    "a_rudiger": "Antonio Rüdiger",
    "d_carvajal": "Dani Carvajal",
    "f_mendy": "Ferland Mendy",
    "pedri": "Pedri",
    "gavi": "Gavi",
    "raphinha": "Raphinha",
    "a_christensen": "Andreas Christensen",
    "j_kounde": "Jules Koundé",
    "a_balde": "Alejandro Balde",
    "r_araujo": "Ronald Araújo",
    "koke": "Koke",
    "r_de_paul": "Rodrigo De Paul",
    "m_llorente": "Marcos Llorente",
    "a_correa": "Ángel Correa",
    "m_hermoso": "Mario Hermoso",
    "j_gimenez": "José María Giménez",
    "o_sancet": "Oihan Sancet",
    "g_guruzeta": "Gorka Guruzeta",
    "u_simon": "Unai Simón",
    "d_vivian": "Dani Vivian",
    "a_paredes": "Aitor Paredes",
    "y_berchiche": "Yuri Berchiche",
    "i_ruiz_de_galarreta": "Iñigo Ruiz de Galarreta",
    "m_merino": "Mikel Merino",
    "m_oyarzabal": "Mikel Oyarzabal",
    "t_kubo": "Takefusa Kubo",
    "m_zubimendi": "Martín Zubimendi",
    "b_mendez": "Brais Méndez",
    "a_remiro": "Álex Remiro",
    "i_asparrago": "Isco",
    "isco": "Isco",
    "n_fekir": "Nabil Fekir",
    "ayoze_perez": "Ayoze Pérez",
    "v_roque": "Vitor Roque",
    "g_lo_celso": "Giovani Lo Celso",
    "p_fornals": "Pablo Fornals",
    "william_carvalho": "William Carvalho",
    "rui_silva": "Rui Silva",
    "i_aspas": "Iago Aspas",
    "a_douvikas": "Anastasios Douvikas",
    "j_bamba": "Jonathan Bamba",
    "f_beltran": "Fran Beltrán",
    "o_mingueza": "Óscar Mingueza",
    "v_guaita": "Vicente Guaita",
    "a_baena": "Álex Baena",
    "g_moreno": "Gerard Moreno",
    "y_pino": "Yeremy Pino",
    "d_parejo": "Dani Parejo",
    "s_comesana": "Santi Comesaña",
    "r_albiol": "Raúl Albiol",
    "a_dovbyk": "Artem Dovbyk",
    "savinho": "Savinho",
    "v_tsygankov": "Viktor Tsygankov",
    "y_herrera": "Yangel Herrera",
    "i_martin": "Iván Martín",
    "d_blind": "Daley Blind",
    "p_gazzaniga": "Paulo Gazzaniga",
}

def cancelar_proceso_descarga():
    """Señala la cancelación del proceso de descarga en curso."""
    global _CANCELAR_PROCESO
    _CANCELAR_PROCESO = True

def reiniciar_flag_cancelacion():
    global _CANCELAR_PROCESO
    _CANCELAR_PROCESO = False

def generar_candidatos_busqueda(player_name: str, club_hint: str = "") -> List[str]:
    """
    Genera lista de nombres y variantes optimizadas para buscar en las distintas APIs.
    Ejemplo: 'K_Mbappe' -> ['Kylian Mbappé', 'Mbappe', 'K Mbappe']
    """
    candidates = []
    key = player_name.lower().strip()

    # 1. Búsqueda en diccionario de jugadores conocidos
    if key in JUGADORES_CONOCIDOS:
        candidates.append(JUGADORES_CONOCIDOS[key])

    # 2. Descomposición por guión bajo
    parts = player_name.split("_")

    # Si tiene inicial de una sola letra (ej: K_Mbappe, L_Yamal, F_Valverde)
    if len(parts) >= 2 and len(parts[0]) == 1:
        initial = parts[0]
        surname = " ".join(parts[1:])
        candidates.append(surname)
        candidates.append(f"{initial} {surname}")
    elif len(parts) >= 2:
        # e.g. Vinicius_Jr -> 'Vinicius Jr', 'Vinicius'
        candidates.append(" ".join(parts))
        candidates.append(parts[0])
    else:
        # e.g. Pedri, Gavi, Raphinha
        candidates.append(player_name)

    # 3. Variantes sin caracteres especiales / acentos comunes
    expanded = []
    for c in candidates:
        expanded.append(c)
        clean = (c.replace("á", "a").replace("é", "e").replace("í", "i")
                  .replace("ó", "o").replace("ú", "u").replace("ñ", "n")
                  .replace("Á", "A").replace("É", "E").replace("Í", "I")
                  .replace("Ó", "O").replace("Ú", "U").replace("Ñ", "N")
                  .replace("ć", "c").replace("č", "c").replace("ø", "o")
                  .replace("Ø", "O").replace("ř", "r").replace("š", "s"))
        if clean != c:
            expanded.append(clean)

    # Eliminar duplicados manteniendo orden
    seen = set()
    result = []
    for c in expanded:
        c_low = c.lower().strip()
        if c_low and c_low not in seen:
            seen.add(c_low)
            result.append(c.strip())

    return result


# ========================================================================
# 1. FUENTE: Transfermarkt
# ========================================================================
def _buscar_transfermarkt(query: str) -> Optional[str]:
    """Busca el retrato oficial del jugador en Transfermarkt España."""
    try:
        url = f"https://www.transfermarkt.es/schnellsuche/ergebnis/schnellsuche?query={urllib.parse.quote(query)}"
        r = requests.get(url, headers=HEADERS_DESKTOP, timeout=8)
        if r.status_code != 200:
            return None

        # Patrón para fotos de jugadores: https://img.a.transfermarkt.technology/portrait/...
        pattern = r'(https://img\.a\.transfermarkt\.technology/portrait/[^"\'\s>]+)'
        matches = re.findall(pattern, r.text)
        for m in matches:
            m_clean = m.replace("&amp;", "&")
            if not any(bad in m_clean.lower() for bad in ["default", "placeholder", "wappen", "logo"]):
                # Usar versión /header/ o /medium/ para mayor resolución
                img_url = m_clean.replace("/small/", "/header/")
                return img_url
    except Exception:
        pass
    return None


# ========================================================================
# 2. FUENTE: TheSportsDB (Key '123')
# ========================================================================
def _buscar_thesportsdb(query: str) -> Optional[str]:
    """Busca recortes de cara transparentes o fotos de perfil en TheSportsDB."""
    try:
        url = f"https://www.thesportsdb.com/api/v1/json/123/searchplayers.php?p={urllib.parse.quote(query)}"
        r = requests.get(url, headers=HEADERS_API, timeout=8)
        if r.status_code == 200:
            data = r.json()
            players = data.get("player") or []
            q_clean = query.lower()
            for p in players:
                # Filtrar deporte fútbol si está disponible
                sport = (p.get("strSport") or "").lower()
                if sport and sport not in ("soccer", "football"):
                    continue

                p_name = (p.get("strPlayer") or "").lower()
                # Coincidencia con la consulta
                if q_clean in p_name or any(w in p_name for w in q_clean.split()):
                    cutout = p.get("strCutout")
                    thumb = p.get("strThumb")
                    if cutout and cutout.startswith("http"):
                        return cutout
                    if thumb and thumb.startswith("http"):
                        return thumb
    except Exception:
        pass
    return None


# ========================================================================
# 3. FUENTE: Wikipedia (REST Summary API en ES y EN)
# ========================================================================
def _buscar_wikipedia(query: str) -> Optional[str]:
    """Busca el artículo y foto de infobox oficial en Wikipedia español o inglés."""
    for lang in ["es", "en"]:
        try:
            # Primero usamos OpenSearch para obtener el título más relevante
            os_url = f"https://{lang}.wikipedia.org/w/api.php?action=opensearch&search={urllib.parse.quote(query)}&limit=3&format=json"
            r = requests.get(os_url, headers=HEADERS_API, timeout=6)
            if r.status_code != 200:
                continue

            data = r.json()
            titles = data[1] if len(data) > 1 else []
            descriptions = data[2] if len(data) > 2 else []

            selected_title = None
            # Buscar el título con descripción relacionada con fútbol
            for t, d in zip(titles, descriptions):
                d_low = d.lower()
                if any(k in d_low for k in ["fútbol", "futbolista", "footballer", "soccer", "player"]):
                    selected_title = t
                    break

            if not selected_title and titles:
                selected_title = titles[0]

            if selected_title:
                # Consultar REST summary API
                sum_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(selected_title)}"
                sr = requests.get(sum_url, headers=HEADERS_API, timeout=6)
                if sr.status_code == 200:
                    sdata = sr.json()
                    thumb = sdata.get("thumbnail", {}).get("source")
                    if thumb and not any(bad in thumb.lower() for bad in ["flag", "bandera", "escudo", "stadium", "estadio", "logo"]):
                        return thumb
        except Exception:
            pass
    return None


# ========================================================================
# 4. FUENTE: Wikidata (Propiedad P18 - Imagen)
# ========================================================================
def _buscar_wikidata(query: str) -> Optional[str]:
    """Busca en Wikidata la entidad de futbolista y obtiene la imagen oficial P18."""
    try:
        url = f"https://www.wikidata.org/w/api.php?action=wbsearchentities&search={urllib.parse.quote(query)}&language=es&format=json"
        r = requests.get(url, headers=HEADERS_API, timeout=8)
        if r.status_code != 200:
            return None

        data = r.json()
        results = data.get("search", [])
        for item in results[:4]:
            desc = (item.get("description") or "").lower()
            if any(k in desc for k in ["fútbol", "futbolista", "footballer", "soccer", "delantero", "centrocampista", "defensa", "portero", "jugador"]):
                ent_id = item["id"]
                claims_url = f"https://www.wikidata.org/w/api.php?action=wbgetclaims&entity={ent_id}&property=P18&format=json"
                cr = requests.get(claims_url, headers=HEADERS_API, timeout=6)
                if cr.status_code == 200:
                    cdata = cr.json()
                    p18 = cdata.get("claims", {}).get("P18", [])
                    if p18:
                        fname = p18[0].get("mainsnak", {}).get("datavalue", {}).get("value")
                        if fname:
                            # Wikimedia Commons FilePath URL con resolución 300px
                            return f"https://commons.wikimedia.org/wiki/Special:FilePath/{urllib.parse.quote(fname)}?width=300"
    except Exception:
        pass
    return None


# ========================================================================
# 5. FUENTE: Wikimedia Commons (Búsqueda directa de fotos)
# ========================================================================
def _buscar_wikimedia_commons(query: str) -> Optional[str]:
    """Busca directamente en el archivo multimedia de Wikimedia Commons."""
    try:
        search_query = f"{query} footballer"
        url = f"https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrsearch={urllib.parse.quote(search_query)}&gsrnamespace=6&prop=imageinfo&iiprop=url&iiurlwidth=300&format=json"
        r = requests.get(url, headers=HEADERS_API, timeout=8)
        if r.status_code == 200:
            data = r.json()
            pages = data.get("query", {}).get("pages", {})
            for pid, page in pages.items():
                img_info = page.get("imageinfo", [])
                if img_info:
                    thumb = img_info[0].get("thumburl") or img_info[0].get("url")
                    if thumb and not any(bad in thumb.lower() for bad in ["flag", "stadium", "jersey", "logo", "escudo"]):
                        return thumb
    except Exception:
        pass
    return None


# Mapeo de identificadores de fuentes a sus funciones ejecutoras
FUENTES_DISPONIBLES = {
    "transfermarkt": {
        "nombre": "Transfermarkt",
        "descripcion": "Retratos oficiales y fotos de perfil de alta calidad",
        "badge_color": "#0284c7",
        "fn": _buscar_transfermarkt,
    },
    "thesportsdb": {
        "nombre": "TheSportsDB",
        "descripcion": "Recortes de cara transparentes y fotos oficiales",
        "badge_color": "#059669",
        "fn": _buscar_thesportsdb,
    },
    "wikipedia": {
        "nombre": "Wikipedia",
        "descripcion": "Retratos de infobox enciclopédicos (ES/EN)",
        "badge_color": "#6366f1",
        "fn": _buscar_wikipedia,
    },
    "wikidata": {
        "nombre": "Wikidata",
        "descripcion": "Entidades vinculadas P18 de Wikimedia",
        "badge_color": "#d97706",
        "fn": _buscar_wikidata,
    },
    "wikimedia": {
        "nombre": "Wikimedia Commons",
        "descripcion": "Banco multimedia deportivo de libre uso",
        "badge_color": "#e11d48",
        "fn": _buscar_wikimedia_commons,
    },
}


# ========================================================================
# 🎨 Procesamiento y Guardado de Imagen
# ========================================================================
def descargar_y_guardar_cara(image_url: str, player_name: str) -> str:
    """
    Descarga una imagen desde una URL, la valida con Pillow, realiza un recorte
    cuadrado (1:1) enfocado en la cara (zona superior/central), la redimensiona
    a 256x256 píxeles y la guarda como PNG en static/jugadores/{player_name}.png.
    """
    resp = requests.get(image_url, headers=HEADERS_DESKTOP, timeout=12)
    resp.raise_for_status()

    img = Image.open(io.BytesIO(resp.content))
    img = img.convert("RGBA")

    w, h = img.size
    # Recorte cuadrado inteligente:
    # Si la imagen es más alta que ancha (típico retrato 3:4 o 4:5),
    # el rostro suele estar en la parte superior. Tomamos un cuadro de w x w desde el tope.
    if h > w:
        crop_box = (0, 0, w, w)
    elif w > h:
        # Si es panorámica, recortamos el centro
        left = (w - h) // 2
        crop_box = (left, 0, left + h, h)
    else:
        crop_box = (0, 0, w, h)

    cropped = img.crop(crop_box)
    resized = cropped.resize((256, 256), Image.Resampling.LANCZOS)

    # Ruta de destino: static/jugadores/{player_name}.png
    base_dir = Path(__file__).resolve().parent.parent
    jugadores_dir = base_dir / "static" / "jugadores"
    jugadores_dir.mkdir(parents=True, exist_ok=True)

    dest_file = jugadores_dir / f"{player_name}.png"
    resized.save(dest_file, format="PNG", optimize=True)

    # Actualizar inmediatamente la caché en memoria para que esté disponible en toda la app
    _recargar_cache_fotos()

    return f"/static/jugadores/{dest_file.name}"


# ========================================================================
# 🔍 Búsqueda y Descarga para un Jugador Individual
# ========================================================================
def buscar_y_guardar_cara_jugador(
    player_name: str,
    club_hint: str = "",
    fuentes: Optional[List[str]] = None,
    force: bool = False
) -> Dict[str, Any]:
    """
    Intenta buscar y guardar la cara de un jugador probando las fuentes seleccionadas
    en orden de prioridad.

    Retorna un diccionario con el resultado:
    {
        "success": bool,
        "player": str,
        "fuente": str,
        "url_fuente": str,
        "file_url": str,
        "message": str
    }
    """
    player_name = str(player_name).strip()
    if not player_name:
        return {"success": False, "player": "", "message": "Nombre de jugador inválido."}

    # Si ya tiene foto física en disco y no se fuerza sobrescritura, omitir
    if not force:
        foto_actual = foto_disco_jugador(player_name)
        if not foto_actual.endswith("/default.png"):
            return {
                "success": True,
                "player": player_name,
                "fuente": "local",
                "file_url": foto_actual,
                "message": "El jugador ya dispone de foto personalizada.",
                "skipped": True
            }

    if fuentes is None:
        fuentes = list(FUENTES_DISPONIBLES.keys())

    candidates = generar_candidatos_busqueda(player_name, club_hint)

    # Probar fuentes en orden
    for f_id in fuentes:
        if f_id not in FUENTES_DISPONIBLES:
            continue
        fuente_info = FUENTES_DISPONIBLES[f_id]
        fn = fuente_info["fn"]

        for cand in candidates:
            try:
                img_url = fn(cand)
                if img_url:
                    # Descargar y guardar
                    file_url = descargar_y_guardar_cara(img_url, player_name)
                    return {
                        "success": True,
                        "player": player_name,
                        "query_usada": cand,
                        "fuente": f_id,
                        "fuente_nombre": fuente_info["nombre"],
                        "url_fuente": img_url,
                        "file_url": file_url,
                        "message": f"Foto guardada con éxito desde {fuente_info['nombre']}."
                    }
            except Exception as e:
                # Continuar con el siguiente candidato o fuente
                continue

    return {
        "success": False,
        "player": player_name,
        "candidates": candidates,
        "message": "No se encontró imagen en ninguna de las fuentes probadas."
    }


# ========================================================================
# 📊 Estadísticas Generales del Estado de Caras
# ========================================================================
def obtener_estadisticas_caras() -> Dict[str, Any]:
    """
    Escanea las plantillas activas de 1ª y 2ª división y genera métricas completas
    sobre el estado de las fotos (con foto real vs default).
    """
    jugadores = cargar_todos_los_jugadores()
    total = len(jugadores)

    con_foto = 0
    sin_foto = 0
    por_club: Dict[str, Dict[str, Any]] = {}

    for j in jugadores:
        eq_id = j["equipo_id"]
        eq_nombre = j["equipo"]
        foto_disco = foto_disco_jugador(j["name"])
        tiene_foto = not foto_disco.endswith("/default.png")

        if eq_id not in por_club:
            por_club[eq_id] = {
                "id": eq_id,
                "nombre": eq_nombre,
                "division": j.get("division", 1),
                "total": 0,
                "con_foto": 0,
                "sin_foto": 0,
            }

        por_club[eq_id]["total"] += 1
        if tiene_foto:
            con_foto += 1
            por_club[eq_id]["con_foto"] += 1
        else:
            sin_foto += 1
            por_club[eq_id]["sin_foto"] += 1

    # Calcular porcentajes
    porcentaje_total = round((con_foto / total * 100), 1) if total > 0 else 0
    for c_id, c_data in por_club.items():
        c_tot = c_data["total"]
        c_data["porcentaje"] = round((c_data["con_foto"] / c_tot * 100), 1) if c_tot > 0 else 0

    return {
        "total_jugadores": total,
        "con_foto": con_foto,
        "sin_foto": sin_foto,
        "porcentaje_completado": porcentaje_total,
        "clubes": sorted(por_club.values(), key=lambda x: (x["division"], x["nombre"]))
    }


# ========================================================================
# 🔄 Generador Stream de Procesamiento por Lotes
# ========================================================================
def procesar_caras_stream(
    club_id: Optional[str] = None,
    solo_sin_foto: bool = True,
    fuentes: Optional[List[str]] = None,
    max_jugadores: Optional[int] = None
) -> Generator[Dict[str, Any], None, None]:
    """
    Generador para procesar y descargar caras de jugadores paso a paso.
    Diseñado para streaming SSE (Server-Sent Events) en el dashboard de administración.
    """
    reiniciar_flag_cancelacion()

    if fuentes is None:
        fuentes = list(FUENTES_DISPONIBLES.keys())

    # Cargar jugadores
    todos = cargar_todos_los_jugadores()

    # Filtrar por club si se indicó
    if club_id and club_id != "todos":
        jugadores = [j for j in todos if str(j["equipo_id"]).lower() == str(club_id).lower()]
    else:
        jugadores = todos

    # Filtrar solo sin foto física en disco si se requiere
    if solo_sin_foto:
        jugadores = [j for j in jugadores if foto_disco_jugador(j["name"]).endswith("/default.png")]

    if max_jugadores and max_jugadores > 0:
        jugadores = jugadores[:max_jugadores]

    total = len(jugadores)

    # Evento de inicio
    yield {
        "event": "start",
        "total": total,
        "club_id": club_id or "todos",
        "solo_sin_foto": solo_sin_foto,
        "fuentes": fuentes,
        "timestamp": time.time()
    }

    exitos = 0
    fallos = 0
    omitidos = 0

    for idx, j in enumerate(jugadores, start=1):
        if _CANCELAR_PROCESO:
            yield {
                "event": "cancelled",
                "processed": idx - 1,
                "total": total,
                "message": "Proceso detenido por el administrador."
            }
            break

        player_name = j["name"]
        club_nombre = j["equipo"]

        # Si no forzamos y ya tiene foto
        if not solo_sin_foto and not j["foto"].endswith("/default.png"):
            omitidos += 1
            yield {
                "event": "progress",
                "index": idx,
                "total": total,
                "player": player_name,
                "club": club_nombre,
                "status": "skipped",
                "message": "Ya dispone de foto personalizada.",
                "file_url": j["foto"]
            }
            continue

        # Intentar descargar
        res = buscar_y_guardar_cara_jugador(
            player_name=player_name,
            club_hint=club_nombre,
            fuentes=fuentes,
            force=not solo_sin_foto
        )

        if res.get("success"):
            if res.get("skipped"):
                omitidos += 1
                status = "skipped"
            else:
                exitos += 1
                status = "success"
        else:
            fallos += 1
            status = "not_found"

        yield {
            "event": "progress",
            "index": idx,
            "total": total,
            "player": player_name,
            "club": club_nombre,
            "status": status,
            "fuente": res.get("fuente"),
            "fuente_nombre": res.get("fuente_nombre"),
            "file_url": res.get("file_url"),
            "message": res.get("message")
        }

        # Pequeña pausa de cortesía para no saturar conexiones (0.15s)
        time.sleep(0.15)

    # Evento final
    yield {
        "event": "finish",
        "total": total,
        "exitos": exitos,
        "fallos": fallos,
        "omitidos": omitidos,
        "timestamp": time.time()
    }


# ========================================================================
# 🖼️ Inspector, Aprobaciones y Selector de 8 Fotos Candidatas
# ========================================================================
APROBACIONES_FILE = Path(__file__).resolve().parent.parent / "data" / "caras_aprobadas.json"

def _cargar_aprobaciones() -> Dict[str, Any]:
    """Carga el registro de aprobaciones manuales de fotos."""
    if APROBACIONES_FILE.exists():
        try:
            with open(APROBACIONES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[PlayerScraper] Error al leer aprobaciones: {e}")
            return {}
    return {}

def _guardar_aprobaciones(data: Dict[str, Any]) -> bool:
    """Guarda de forma atómica el registro de aprobaciones en JSON e invalida cachés."""
    try:
        APROBACIONES_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = APROBACIONES_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(APROBACIONES_FILE)
        invalidar_cache_aprobaciones()
        invalidar_cache_jugadores()
        return True
    except Exception as e:
        print(f"[PlayerScraper] Error al guardar aprobaciones: {e}")
        return False

def marcar_cara_aprobada(player_name: str, aprobada: bool = True, fuente: str = "manual") -> Dict[str, Any]:
    """Marca o desmarca la foto de un jugador como aprobada oficialmente por el admin."""
    key = str(player_name).strip().lower()
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        if key.endswith(ext):
            key = key[:-len(ext)]
            break

    data = _cargar_aprobaciones()
    if aprobada:
        data[key] = {
            "aprobada": True,
            "timestamp": time.time(),
            "fecha": time.strftime("%Y-%m-%d %H:%M:%S"),
            "fuente": fuente,
        }
    else:
        if key in data:
            del data[key]
    if not _guardar_aprobaciones(data):
        return {"status": "error", "message": "No se pudo guardar el estado de la foto."}
    return {"status": "ok", "player": key, "aprobada": aprobada}

def marcar_cara_rechazada(player_name: str, fuente: str = "manual_admin") -> Dict[str, Any]:
    """Marca la foto de un jugador como rechazada para su búsqueda manual posterior."""
    key = str(player_name).strip().lower()
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        if key.endswith(ext):
            key = key[:-len(ext)]
            break

    if not key:
        return {"status": "error", "message": "Nombre de jugador requerido."}

    data = _cargar_aprobaciones()
    data[key] = {
        "aprobada": False,
        "rechazada": True,
        "timestamp": time.time(),
        "fecha": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fuente": fuente,
    }
    if not _guardar_aprobaciones(data):
        return {"status": "error", "message": "No se pudo guardar el rechazo de la foto."}
    return {"status": "ok", "player": key, "rechazada": True}

def obtener_jugadores_para_inspector(
    club_id: Optional[str] = None,
    division: Optional[Union[int, str]] = None,
    filtro_estado: Optional[str] = None,
    busqueda: Optional[str] = None,
    posicion: Optional[str] = None,
    pagina: int = 1,
    por_pagina: int = 24
) -> Dict[str, Any]:
    """
    Obtiene la lista de jugadores de 1ª y 2ª división enriquecida con estado de aprobación,
    foto actual física de disco y filtros (división, club, estado, posición, búsqueda) para el panel de inspección.
    """
    jugadores_raw = cargar_todos_los_jugadores()
    aprobaciones = _cargar_aprobaciones()

    todos_items = []
    total_con_foto = 0
    total_sin_foto = 0
    total_aprobadas = 0
    total_pendientes = 0
    total_rechazadas = 0

    club_filter = club_id.lower().strip() if club_id and club_id != "todos" else None
    search_term = busqueda.lower().strip() if busqueda else None
    filtro_estado = filtro_estado.lower().strip() if filtro_estado else "todos"
    pos_filter = posicion.upper().strip() if posicion and posicion.lower() != "todos" else None

    div_filter = None
    if division is not None:
        div_str = str(division).strip()
        if div_str in ("1", "2"):
            div_filter = int(div_str)

    total_en_ambito = 0

    for j in jugadores_raw:
        c_id = j["equipo_id"].lower()
        j_div = j.get("division", 1)
        j_pos = (j.get("pos") or "").upper().strip()
        p_name = j["name"]
        p_key = p_name.lower().strip()
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            if p_key.endswith(ext):
                p_key = p_key[:-len(ext)]
                break

        # Filtro de ámbito: división, club y posición para conteo de KPIs contextuales
        if div_filter is not None and j_div != div_filter:
            continue
        if club_filter and c_id != club_filter:
            continue
        if pos_filter:
            if pos_filter == "MED":
                if j_pos not in ("DM", "MF", "AM", "MED"):
                    continue
            elif pos_filter in ("DEF", "DF"):
                if j_pos not in ("DF", "DEF"):
                    continue
            elif pos_filter != j_pos:
                continue

        total_en_ambito += 1

        # En el inspector se examina la foto física del disco
        foto = foto_disco_jugador(p_name)
        tiene_foto = not foto.endswith("/default.png")

        es_aprobada = bool(aprobaciones.get(p_key, {}).get("aprobada"))
        es_rechazada = bool(aprobaciones.get(p_key, {}).get("rechazada"))
        if es_rechazada and not es_aprobada:
            total_rechazadas += 1
        if tiene_foto:
            total_con_foto += 1
            if es_aprobada:
                total_aprobadas += 1
                estado = "aprobada"
            elif es_rechazada:
                estado = "rechazada"
            else:
                total_pendientes += 1
                estado = "pendiente"
        else:
            total_sin_foto += 1
            if es_rechazada:
                estado = "rechazada"
            else:
                estado = "sin_foto"

        # Filtro de estado
        if filtro_estado != "todos" and estado != filtro_estado:
            continue

        # Datos de nacionalidad
        nat_code = (j.get("nat") or "").lower().strip()
        p_info = MAPA_PAISES.get(nat_code, {})
        nat_nombre = p_info.get("nombre") or nat_code.upper()
        flag_url = j.get("flag") or p_info.get("bandera") or (f"https://flagcdn.com/{nat_code[:2]}.svg" if len(nat_code) >= 2 else "")

        # Filtro de búsqueda por nombre, ID, club o nacionalidad
        clean_name = j.get("name_clean") or p_name.replace("_", " ")
        if search_term:
            term = search_term.lower().strip()
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                if term.endswith(ext):
                    term = term[:-len(ext)]
                    break

            match_name = (term in p_key) or (term in clean_name.lower()) or (term in p_name.lower())
            match_id = (term == c_id) or (term in c_id)
            match_team = term in j.get("equipo", "").lower()
            match_nat = (term == nat_code) or (term in nat_nombre.lower())
            if not (match_name or match_id or match_team or match_nat):
                continue

        todos_items.append({
            "name": p_name,
            "name_clean": clean_name,
            "equipo_id": j["equipo_id"],
            "equipo": j["equipo"],
            "division": j_div,
            "pos": j.get("pos", "MF"),
            "age": j.get("age", 25),
            "nat": nat_code.upper(),
            "nat_nombre": nat_nombre,
            "flag": flag_url,
            "foto": foto,
            "tiene_foto": tiene_foto,
            "estado": estado,
            "aprobada": es_aprobada,
            "rechazada": es_rechazada,
            "fecha_aprobacion": aprobaciones.get(p_key, {}).get("fecha"),
            "fuente_aprobacion": aprobaciones.get(p_key, {}).get("fuente"),
        })

    # Paginación
    total_filtrados = len(todos_items)
    por_pagina = max(8, min(por_pagina, 96))
    pagina = max(1, pagina)
    total_paginas = max(1, (total_filtrados + por_pagina - 1) // por_pagina)
    pagina = min(pagina, total_paginas)

    inicio = (pagina - 1) * por_pagina
    fin = inicio + por_pagina
    items_pagina = todos_items[inicio:fin]

    return {
        "jugadores": items_pagina,
        "paginacion": {
            "pagina_actual": pagina,
            "total_paginas": total_paginas,
            "por_pagina": por_pagina,
            "total_items": total_filtrados,
        },
        "kpis": {
            "total_jugadores": total_en_ambito,
            "total_con_foto": total_con_foto,
            "total_sin_foto": total_sin_foto,
            "total_aprobadas": total_aprobadas,
            "total_pendientes": total_pendientes,
            "total_rechazadas": total_rechazadas,
            "porcentaje_aprobadas": round((total_aprobadas / total_con_foto * 100), 1) if total_con_foto > 0 else 0
        }
    }

    inicio = (pagina - 1) * por_pagina
    fin = inicio + por_pagina
    items_pagina = todos_items[inicio:fin]

    return {
        "jugadores": items_pagina,
        "paginacion": {
            "pagina_actual": pagina,
            "total_paginas": total_paginas,
            "por_pagina": por_pagina,
            "total_items": total_filtrados,
        },
        "kpis": {
            "total_jugadores": len(jugadores_raw),
            "total_con_foto": total_con_foto,
            "total_sin_foto": total_sin_foto,
            "total_aprobadas": total_aprobadas,
            "total_pendientes": total_pendientes,
            "total_rechazadas": total_rechazadas,
            "porcentaje_aprobadas": round((total_aprobadas / total_con_foto * 100), 1) if total_con_foto > 0 else 0
        }
    }

def buscar_8_candidatas_foto(query: str, club_hint: str = "") -> List[Dict[str, Any]]:
    """
    Busca en línea y propone hasta 8 fotos candidatas de un jugador utilizando múltiples fuentes:
    Transfermarkt, TheSportsDB, Wikipedia (ES/EN), Wikimedia Commons y Wikidata.
    """
    if requests is None:
        return []

    query = query.strip()
    if not query:
        return []

    candidatas = []
    seen_urls = set()

    def _agregar(url: str, fuente: str, tipo: str, titulo: str):
        if not url or not url.startswith("http"):
            return
        u_low = url.lower()
        if any(bad in u_low for bad in [".pdf", ".svg", ".tif", "flag", "bandera", "escudo", "logo", "stadium", "estadio", "trophy", "trofeo"]):
            return
        if url in seen_urls:
            return
        seen_urls.add(url)
        candidatas.append({
            "id": len(candidatas) + 1,
            "url": url,
            "fuente": fuente,
            "tipo": tipo,
            "titulo": str(titulo)[:60]
        })

    # 1. Transfermarkt (Retratos oficiales de alta resolución)
    try:
        url_tm = f"https://www.transfermarkt.es/schnellsuche/ergebnis/schnellsuche?query={urllib.parse.quote(query)}"
        r = requests.get(url_tm, headers=HEADERS_DESKTOP, timeout=7)
        if r.status_code == 200:
            img_tags = re.findall(r'<img[^>]*portrait[^>]*>', r.text)
            for tag in img_tags[:5]:
                src_m = re.search(r'src="([^"]+)"', tag)
                title_m = re.search(r'title="([^"]*)"', tag) or re.search(r'alt="([^"]*)"', tag)
                if src_m:
                    val = src_m.group(1).replace("&amp;", "&").replace("/small/", "/header/")
                    if not any(bad in val.lower() for bad in ["default", "placeholder", "wappen", "logo"]):
                        t_nom = title_m.group(1).strip() if title_m and title_m.group(1).strip() else query
                        _agregar(val, "Transfermarkt", "Retrato Oficial", t_nom)
                        if len(candidatas) >= 8:
                            return candidatas[:8]
    except Exception:
        pass

    # 2. TheSportsDB
    try:
        url_ts = f"https://www.thesportsdb.com/api/v1/json/123/searchplayers.php?p={urllib.parse.quote(query)}"
        r = requests.get(url_ts, headers=HEADERS_API, timeout=6)
        if r.status_code == 200:
            players = r.json().get("player") or []
            for p in players[:4]:
                p_name = p.get("strPlayer", query)
                for fld, lbl in [("strCutout", "Cutout Oficial (Transparente)"), ("strThumb", "Retrato"), ("strRender", "Render"), ("strFanart1", "Acción")]:
                    val = p.get(fld)
                    if val and val.startswith("http"):
                        _agregar(val, "TheSportsDB", lbl, p_name)
                        if len(candidatas) >= 8:
                            return candidatas[:8]
    except Exception:
        pass

    # 2. Wikipedia (ES y EN)
    for lang in ["es", "en"]:
        if len(candidatas) >= 8:
            break
        try:
            url_wk = f"https://{lang}.wikipedia.org/w/api.php?action=query&generator=search&gsrsearch={urllib.parse.quote(query)}&gsrlimit=4&prop=pageimages|description&piprop=thumbnail&pithumbsize=500&format=json"
            r = requests.get(url_wk, headers=HEADERS_API, timeout=6)
            if r.status_code == 200:
                pages = r.json().get("query", {}).get("pages", {})
                for pid, p in pages.items():
                    thumb = p.get("thumbnail", {}).get("source")
                    title = p.get("title", "")
                    if thumb:
                        _agregar(thumb, f"Wikipedia ({lang.upper()})", "Infobox Oficial", title)
                        if len(candidatas) >= 8:
                            return candidatas[:8]
        except Exception:
            pass

    # 3. Wikimedia Commons
    for search_term in [f'"{query}"', f"{query} footballer"]:
        if len(candidatas) >= 8:
            break
        try:
            url_cm = f"https://commons.wikimedia.org/w/api.php?action=query&generator=search&gsrsearch={urllib.parse.quote(search_term)}&gsrnamespace=6&prop=imageinfo&iiprop=url&iiurlwidth=500&format=json"
            r = requests.get(url_cm, headers=HEADERS_API, timeout=6)
            if r.status_code == 200:
                pages = r.json().get("query", {}).get("pages", {})
                for pid, p in pages.items():
                    imginfo = p.get("imageinfo", [])
                    if imginfo:
                        url_img = imginfo[0].get("thumburl") or imginfo[0].get("url")
                        title = p.get("title", "").replace("File:", "")
                        if any(title.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                            _agregar(url_img, "Wikimedia Commons", "Fotografía Real", title)
                            if len(candidatas) >= 8:
                                return candidatas[:8]
        except Exception:
            pass

    # 4. Wikidata P18 (si aún faltan)
    if len(candidatas) < 8:
        try:
            p18_url = _buscar_wikidata(query)
            if p18_url:
                _agregar(p18_url, "Wikidata", "Entidad P18", query)
        except Exception:
            pass

    return candidatas[:8]

def aplicar_foto_elegida(player_name: str, image_url: str, fuente: str = "seleccion_admin") -> Dict[str, Any]:
    """
    Descarga la imagen candidata seleccionada por el admin, la recorta a 256x256 cuadrado (1:1),
    la guarda como foto oficial en static/jugadores/{player_name}.png, la marca aprobada y refresca la caché.
    """
    file_url = descargar_y_guardar_cara(image_url, player_name)
    resultado_aprobacion = marcar_cara_aprobada(player_name, True, fuente=fuente)
    if resultado_aprobacion.get("status") != "ok":
        raise RuntimeError(resultado_aprobacion.get("message", "No se pudo aprobar la foto guardada."))
    _recargar_cache_fotos()
    cache_buster = int(time.time())
    return {
        "status": "ok",
        "player": player_name,
        "foto_url": f"{file_url}?v={cache_buster}",
        "message": f"Foto oficial para {player_name} guardada y aprobada con éxito."
    }


# ========================================================================
# 💻 Ejecución directa CLI
# ========================================================================
if __name__ == "__main__":
    import argparse
    import sys
    # Asegurar soporte utf-8 en terminal si es posible
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Descargador de caras de jugadores para Visual ESMS")
    parser.add_argument("--club", type=str, default=None, help="ID del club (ej: rma, bar, bet) o omitir para todos")
    parser.add_argument("--sobrescribir", action="store_true", help="Sobrescribir fotos existentes")
    parser.add_argument("--limite", type=int, default=None, help="Límite máximo de jugadores a procesar")
    args = parser.parse_args()

    print("=" * 60)
    print(" [Visual ESMS] DESCARGADOR DE CARAS MULTI-FUENTE")
    print("=" * 60)
    stats = obtener_estadisticas_caras()
    print(f"Total jugadores: {stats['total_jugadores']} | Con foto: {stats['con_foto']} | Pendientes: {stats['sin_foto']}")
    print(f"Progreso actual: {stats['porcentaje_completado']}%")
    print("-" * 60)

    stream = procesar_caras_stream(
        club_id=args.club,
        solo_sin_foto=not args.sobrescribir,
        max_jugadores=args.limite
    )

    for item in stream:
        ev = item.get("event")
        if ev == "start":
            print(f"Iniciando descarga para {item['total']} jugadores...")
        elif ev == "progress":
            idx = item['index']
            tot = item['total']
            st = item['status']
            p = item['player']
            f = item.get('fuente_nombre', '-')
            if st == "success":
                print(f"[{idx}/{tot}] OK {p} ({item['club']}) -> {f}")
            elif st == "skipped":
                print(f"[{idx}/{tot}] -- {p} (Omitido: ya tiene foto)")
            else:
                print(f"[{idx}/{tot}] XX {p} -> No encontrado")
        elif ev == "finish":
            print("-" * 60)
            print(f"Completado: {item['exitos']} descargadas, {item['fallos']} no encontradas, {item['omitidos']} omitidas.")

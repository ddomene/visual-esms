import os
import re
import json
import time
import gzip
import zlib
import urllib.request
import http.cookiejar
import http.client
import concurrent.futures
from datetime import datetime
from html import unescape
from pathlib import Path
from core.constants import (
    equipos_liga,
    nombre_a_abreviatura,
    limpiar_texto_indebida,
    detectar_indebida_linea,
    detectar_indebida_partido,
    detectar_indebida_por_tactica,
    es_tactica_indebida,
    aplicar_regla_indebida,
    extraer_marcador_linea_resumen,
)

from core.site_config_service import get_site_name

ROOT_DIR = Path(__file__).resolve().parent.parent
FORUM_SOURCES_FILE = ROOT_DIR / "data" / "forum_sources.json"

FORUM_BASE_URL = ""

# Mapeos dinámicos configurables desde /admin/enlaces (guardados en data/forum_sources.json)
EQUIPOS_FORO_HILOS: dict[str, str] = {}
EQUIPOS_DROPBOX_URLS: dict[str, str] = {}
PRESUPUESTOS_FORO_HILOS: dict[str, str] = {}
SUBFOROS_CLUBES: dict[str, str] = {}
GESLIGA_URLS: dict[str, str] = {"Primera": "", "Segunda": ""}

_DEFAULT_RESULTADOS_SUBFOROS: dict[str, dict[str, str]] = {
    "primera": {
        "slug": "primera",
        "nombre": "1ª División",
        "subforo_url": "",
        "base_dir": "competiciones/Primera",
        "badge": "1ª Div",
        "color": "#e11d48",
        "icono": "fa-medal",
        "descripcion": "Resultados y crónicas oficiales de las jornadas de 1ª División.",
    },
    "segunda": {
        "slug": "segunda",
        "nombre": "2ª División",
        "subforo_url": "",
        "base_dir": "competiciones/Segunda",
        "badge": "2ª Div",
        "color": "#3b82f6",
        "icono": "fa-bullseye",
        "descripcion": "Resultados y crónicas oficiales de las jornadas de 2ª División.",
    },
    "rey": {
        "slug": "rey",
        "nombre": "Copa del Rey",
        "subforo_url": "",
        "base_dir": "competiciones/Rey",
        "badge": "Copa",
        "color": "#dc2626",
        "icono": "fa-crown",
        "descripcion": "Eliminatorias directas de la competición copera principal.",
    },
    "federacion": {
        "slug": "federacion",
        "nombre": "Copa Federación",
        "subforo_url": "",
        "base_dir": "competiciones/Federacion",
        "badge": "Fed",
        "color": "#4f46e5",
        "icono": "fa-shield-halved",
        "descripcion": "Fase de grupos y cuadro de eliminatorias hasta la Final.",
    },
    "regional": {
        "slug": "regional",
        "nombre": "Copa Regional",
        "subforo_url": "",
        "base_dir": "competiciones/Regional",
        "badge": "Regional",
        "color": "#10b981",
        "icono": "fa-flag",
        "descripcion": "Torneo eliminatorio secundario entre clubes.",
    },
}

RESULTADOS_SUBFOROS: dict[str, dict[str, str]] = {
    k: dict(v) for k, v in _DEFAULT_RESULTADOS_SUBFOROS.items()
}


def _clean_rel_or_url(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if s.startswith(("http://", "https://")):
        return s.rstrip("/")
    return ("/" + s.lstrip("/")) if not s.startswith("/") else s


def load_forum_sources() -> dict:
    """Carga data/forum_sources.json y sincroniza los mapas en memoria."""
    global FORUM_BASE_URL
    raw: dict = {}
    if FORUM_SOURCES_FILE.exists():
        try:
            loaded = json.loads(FORUM_SOURCES_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                raw = loaded
        except Exception:
            raw = {}

    FORUM_BASE_URL = str(raw.get("forum_base_url") or "").strip().rstrip("/")

    GESLIGA_URLS["Primera"] = str((raw.get("gesliga_urls") or {}).get("Primera") or "").strip()
    GESLIGA_URLS["Segunda"] = str((raw.get("gesliga_urls") or {}).get("Segunda") or "").strip()

    EQUIPOS_FORO_HILOS.clear()
    for k, v in (raw.get("equipos_foro_hilos") or {}).items():
        if str(k).strip() and str(v or "").strip():
            EQUIPOS_FORO_HILOS[str(k).strip().lower()] = _clean_rel_or_url(str(v))

    EQUIPOS_DROPBOX_URLS.clear()
    for k, v in (raw.get("equipos_dropbox_urls") or {}).items():
        if str(k).strip() and str(v or "").strip():
            EQUIPOS_DROPBOX_URLS[str(k).strip().lower()] = str(v).strip()

    PRESUPUESTOS_FORO_HILOS.clear()
    for k, v in (raw.get("presupuestos_foro_hilos") or {}).items():
        if str(k).strip() and str(v or "").strip():
            PRESUPUESTOS_FORO_HILOS[str(k).strip().lower()] = _clean_rel_or_url(str(v))

    SUBFOROS_CLUBES.clear()
    for k, v in (raw.get("subforos_clubes") or {}).items():
        if str(k).strip() and str(v or "").strip():
            SUBFOROS_CLUBES[str(k).strip().lower()] = _clean_rel_or_url(str(v))

    sub_cfg = raw.get("resultados_subforos") or {}
    for slug, default_meta in _DEFAULT_RESULTADOS_SUBFOROS.items():
        entry = dict(default_meta)
        override = sub_cfg.get(slug)
        if isinstance(override, dict):
            entry["subforo_url"] = str(override.get("subforo_url") or override.get("url") or "").strip()
        elif isinstance(override, str):
            entry["subforo_url"] = override.strip()
        RESULTADOS_SUBFOROS[slug] = entry

    return {
        "forum_base_url": FORUM_BASE_URL,
        "gesliga_urls": dict(GESLIGA_URLS),
        "resultados_subforos": {k: v["subforo_url"] for k, v in RESULTADOS_SUBFOROS.items()},
        "equipos_foro_hilos": dict(EQUIPOS_FORO_HILOS),
        "equipos_dropbox_urls": dict(EQUIPOS_DROPBOX_URLS),
        "presupuestos_foro_hilos": dict(PRESUPUESTOS_FORO_HILOS),
        "subforos_clubes": dict(SUBFOROS_CLUBES),
    }


def save_forum_sources(payload: dict) -> dict:
    """Valida y persiste la configuración de fuentes externas en data/forum_sources.json."""
    if not isinstance(payload, dict):
        raise ValueError("Payload inválido.")

    base_url = str(payload.get("forum_base_url") or "").strip().rstrip("/")
    if base_url and not base_url.startswith(("http://", "https://")):
        raise ValueError("La URL base del foro debe comenzar por http:// o https://")

    def _clean_map(d: dict | None, only_http: bool = False) -> dict[str, str]:
        out: dict[str, str] = {}
        for k, v in (d or {}).items():
            ck = re.sub(r"[^a-z0-9_-]", "", str(k or "").strip().lower())
            cv = str(v or "").strip()
            if not ck or not cv:
                continue
            if only_http and not cv.startswith(("http://", "https://")):
                raise ValueError(f"La URL de '{ck}' debe comenzar por http:// o https://")
            out[ck] = cv if only_http else _clean_rel_or_url(cv)
        return out

    ges_raw = payload.get("gesliga_urls") or {}
    gesliga_clean = {
        "Primera": str(ges_raw.get("Primera") or "").strip(),
        "Segunda": str(ges_raw.get("Segunda") or "").strip(),
    }
    for div_name, url in gesliga_clean.items():
        if url and not url.startswith(("http://", "https://")):
            raise ValueError(f"La URL de Gesliga ({div_name}) debe comenzar por http:// o https://")

    sub_raw = payload.get("resultados_subforos") or {}
    sub_clean: dict[str, str] = {}
    for slug in _DEFAULT_RESULTADOS_SUBFOROS:
        val = sub_raw.get(slug)
        if isinstance(val, dict):
            val = val.get("subforo_url") or val.get("url") or ""
        sval = str(val or "").strip()
        if sval and not sval.startswith(("http://", "https://")):
            raise ValueError(f"La URL del subforo '{slug}' debe comenzar por http:// o https://")
        sub_clean[slug] = sval

    clean_data = {
        "forum_base_url": base_url,
        "gesliga_urls": gesliga_clean,
        "resultados_subforos": sub_clean,
        "equipos_foro_hilos": _clean_map(payload.get("equipos_foro_hilos")),
        "equipos_dropbox_urls": _clean_map(payload.get("equipos_dropbox_urls"), only_http=True),
        "presupuestos_foro_hilos": _clean_map(payload.get("presupuestos_foro_hilos")),
        "subforos_clubes": _clean_map(payload.get("subforos_clubes")),
    }

    FORUM_SOURCES_FILE.parent.mkdir(parents=True, exist_ok=True)
    FORUM_SOURCES_FILE.write_text(
        json.dumps(clean_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return load_forum_sources()


def get_forum_base_url() -> str:
    load_forum_sources()
    return FORUM_BASE_URL


def get_equipos_foro_hilos() -> dict[str, str]:
    load_forum_sources()
    return dict(EQUIPOS_FORO_HILOS)


def get_equipos_dropbox_urls() -> dict[str, str]:
    load_forum_sources()
    return dict(EQUIPOS_DROPBOX_URLS)


def get_resultados_subforos() -> dict[str, dict[str, str]]:
    load_forum_sources()
    return {k: dict(v) for k, v in RESULTADOS_SUBFOROS.items()}


def get_gesliga_urls() -> dict[str, str]:
    load_forum_sources()
    return dict(GESLIGA_URLS)


# Cargar configuración inicial al importar el módulo
load_forum_sources()

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"

BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Ch-Ua": '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
}

_cookie_jar = http.cookiejar.CookieJar()
_url_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cookie_jar))

class ForumService:
    @staticmethod
    def normalizar_enlace_dropbox(url: str) -> str:
        """Convierte una URL de Dropbox compartida en enlace de descarga directa (dl=1)."""
        if not url:
            return ""
        url = unescape(url).strip()
        # Corregir si un enlace en el foro tenía concatenado un segundo parámetro tras dl=1
        url = re.sub(r'(dl=[01])[a-zA-Z].*$', r'\1', url)
        if "dl=0" in url:
            return url.replace("dl=0", "dl=1")
        if "dl=1" in url:
            return url
        separator = "&" if "?" in url else "?"
        return f"{url}{separator}dl=1"

    @classmethod
    def obtener_enlace_dropbox(cls, equipo_id: str, prefer_direct: bool = True) -> str:
        """
        Obtiene el enlace directo al archivo de Dropbox del club.
        Si prefer_direct=True (por defecto), utiliza primero el enlace directo de Dropbox
        para funcionar incluso en servidores como PythonAnywhere (cuenta gratuita) donde
        *.dropbox.com está permitido pero *.foroactivo.com está restringido por el proxy.
        """
        equipo_id = equipo_id.lower().strip()
        if prefer_direct and equipo_id in EQUIPOS_DROPBOX_URLS:
            return cls.normalizar_enlace_dropbox(EQUIPOS_DROPBOX_URLS[equipo_id])

        hilo_rel = EQUIPOS_FORO_HILOS.get(equipo_id)
        if not hilo_rel:
            if equipo_id in EQUIPOS_DROPBOX_URLS:
                return cls.normalizar_enlace_dropbox(EQUIPOS_DROPBOX_URLS[equipo_id])
            raise ValueError(f"No se encontró hilo configurado para el equipo: {equipo_id}")

        try:
            from core.security_utils import safe_read_http_response, validate_public_http_url

            url_hilo = validate_public_http_url(f"{FORUM_BASE_URL}{hilo_rel}")
            req = urllib.request.Request(url_hilo, headers={"User-Agent": USER_AGENT})

            with urllib.request.urlopen(req, timeout=12) as response:
                html = safe_read_http_response(response, max_bytes=5 * 1024 * 1024).decode("utf-8", errors="ignore")

            # Buscar iframe con src a dropbox
            match = re.search(r'<iframe[^>]*src=["\']([^"\']*dropbox[^"\']*)["\']', html, re.IGNORECASE)
            if match:
                return cls.normalizar_enlace_dropbox(match.group(1))

            # Alternativa: enlace directo <a> a dropbox
            match_a = re.search(r'href=["\'](https?://[^"\']*dropbox[^"\']*)["\']', html, re.IGNORECASE)
            if match_a:
                return cls.normalizar_enlace_dropbox(match_a.group(1))
        except Exception as scrape_err:
            if equipo_id in EQUIPOS_DROPBOX_URLS:
                return cls.normalizar_enlace_dropbox(EQUIPOS_DROPBOX_URLS[equipo_id])
            raise scrape_err

        if equipo_id in EQUIPOS_DROPBOX_URLS:
            return cls.normalizar_enlace_dropbox(EQUIPOS_DROPBOX_URLS[equipo_id])
        raise ValueError(f"No se encontró iframe de Dropbox en el hilo de {equipo_id}")

    @classmethod
    def descargar_plantilla_equipo(cls, equipo_id: str, carpeta_destino: Path) -> dict:
        """Descarga el .txt oficial de ESMS del club y lo guarda en la carpeta destino."""
        equipo_id = equipo_id.lower().strip()
        nombre_club = equipos_liga.get(equipo_id, {}).get("nombre", equipo_id.upper())
        
        try:
            from core.security_utils import safe_read_http_response, validate_public_http_url

            # 1. Intentar primero con el enlace directo de Dropbox (funciona en PythonAnywhere y evita doble petición)
            dl_url = validate_public_http_url(cls.obtener_enlace_dropbox(equipo_id, prefer_direct=True))
            try:
                req = urllib.request.Request(dl_url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = safe_read_http_response(resp, max_bytes=4 * 1024 * 1024)
            except Exception:
                # 2. Si el enlace directo de Dropbox cambiase en el futuro, consultar el hilo del foro
                dl_url_foro = validate_public_http_url(cls.obtener_enlace_dropbox(equipo_id, prefer_direct=False))
                req = urllib.request.Request(dl_url_foro, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = safe_read_http_response(resp, max_bytes=4 * 1024 * 1024)

            texto = data.decode("utf-8", errors="replace")

            # Validación básica de estructura ESMS
            if "Name" not in texto or "St" not in texto:
                # Intento con latin-1 si utf-8 tuvo problemas
                try:
                    texto = data.decode("latin-1")
                except Exception:
                    pass
                if "Name" not in texto:
                    raise ValueError("El archivo descargado no parece un roster válido de ESMS.")

            # Limpiar líneas: eliminar líneas vacías intermedias y espacios residuales
            lineas_limpias = [
                line.rstrip("\r\n")
                for line in texto.splitlines()
                if line.strip()
            ]
            # Unir con saltos estándar CRLF sin duplicar y con exactamente un salto final
            texto_limpio = "\r\n".join(lineas_limpias) + "\r\n"

            carpeta_path = Path(carpeta_destino)
            if not carpeta_path.is_absolute():
                from core.season_service import season_path
                carpeta_path = season_path(carpeta_path)
            carpeta_path.mkdir(parents=True, exist_ok=True)
            archivo_final = carpeta_path / f"{equipo_id}.txt"
            
            # Guardamos en modo binario para evitar que Windows duplique \r en \r\r\n
            with open(archivo_final, "wb") as f:
                f.write(texto_limpio.encode("utf-8"))

            return {
                "id": equipo_id,
                "nombre": nombre_club,
                "success": True,
                "bytes": len(texto_limpio),
                "archivo": str(archivo_final.name),
                "error": None
            }
        except Exception as e:
            return {
                "id": equipo_id,
                "nombre": nombre_club,
                "success": False,
                "bytes": 0,
                "archivo": f"{equipo_id}.txt",
                "error": str(e)
            }

    @classmethod
    def descargar_equipos_lote(cls, equipos_ids: list, carpeta_destino: Path, max_workers: int = 6) -> dict:
        """Descarga en paralelo una lista de equipos a la carpeta especificada."""
        from core.season_service import season_path
        carpeta_destino = season_path(carpeta_destino)
        carpeta_destino.mkdir(parents=True, exist_ok=True)
        resultados = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futuros = {
                executor.submit(cls.descargar_plantilla_equipo, eid, carpeta_destino): eid
                for eid in equipos_ids
            }
            for futuro in concurrent.futures.as_completed(futuros):
                try:
                    res = futuro.result()
                    resultados.append(res)
                except Exception as ex:
                    eid = futuros[futuro]
                    nombre_club = equipos_liga.get(eid, {}).get("nombre", eid.upper())
                    resultados.append({
                        "id": eid,
                        "nombre": nombre_club,
                        "success": False,
                        "bytes": 0,
                        "archivo": f"{eid}.txt",
                        "error": str(ex)
                    })

        # Ordenar resultados por nombre para presentación limpia
        resultados.sort(key=lambda r: r.get("nombre", ""))

        exitos = sum(1 for r in resultados if r.get("success"))
        fallos = len(resultados) - exitos

        return {
            "total": len(equipos_ids),
            "exitos": exitos,
            "fallos": fallos,
            "carpeta": str(carpeta_destino).replace("\\", "/"),
            "resultados": resultados
        }

    # =========================================================================
    # GESTIÓN Y SINCRONIZACIÓN DE PRESUPUESTOS (T3)
    # =========================================================================

    @staticmethod
    def limpiar_texto_post(texto: str) -> str:
        """Limpia BBCode, menciones, citas y formatea el texto de los posts."""
        if not texto:
            return ""
        t = re.sub(r'\[quote[^\]]*\][\s\S]*?\[/quote\]', '', texto, flags=re.IGNORECASE)
        t = re.sub(r'\[mention\][^\[]*\[/mention\]\s*(?:escribi[óo]:)?', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\[url[^\]]*\]', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\[/url\]', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\[b\]', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\[/b\]', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\[i\]', '', t, flags=re.IGNORECASE)
        t = re.sub(r'\[/i\]', '', t, flags=re.IGNORECASE)
        t = unescape(t)
        # Unir si la siguiente línea empieza por signo igual (=)
        t = re.sub(r'\n\s*=\s*', ' = ', t)

        # Proteger URLs antes de normalizar números
        urls = []
        def save_url(m):
            urls.append(m.group(0))
            return f"___URL_{len(urls)-1}___"

        t = re.sub(r'https?://\S+', save_url, t)

        # Normalizar números expresados en miles/unidades con puntos separadores (ej. 750.000 -> 0.75, 9.200.000 -> 9.2)
        def repl_miles(m):
            full_match = m.group(0)
            digits = full_match.replace('.', '')
            if digits.isdigit():
                val = int(digits)
                if val >= 10000:
                    m_val = val / 1000000.0
                    return f"{m_val:.4f}".rstrip('0').rstrip('.')
            return full_match

        t = re.sub(r'\b\d{1,3}(?:\.\d{3})+\b', repl_miles, t)

        # Normalizar sufijos como "750k" o "750 mil"
        def repl_k(m):
            val_str = m.group(1).replace(',', '.')
            try:
                val = float(val_str)
                m_val = (val * 1000.0) / 1000000.0
                return f"{m_val:.4f}".rstrip('0').rstrip('.')
            except ValueError:
                return m.group(0)

        t = re.sub(r'\b(\d+(?:[.,]\d+)?)\s*(?:k|mil)\b', repl_k, t, flags=re.IGNORECASE)

        # Restaurar URLs
        for i, u in enumerate(urls):
            t = t.replace(f"___URL_{i}___", u)

        return t.strip()

    @staticmethod
    def extraer_concepto_legible(cadena: str, default: str = "Operación", texto_completo: str = "") -> str:
        """Genera un concepto claro y limpio a partir del texto y posibles enlaces de foro."""
        slug_title = ""
        # Buscar enlace en la cadena o en el texto completo del post
        search_target = f"{cadena} {texto_completo}"
        m_link = re.search(r'[a-z0-9.-]+/t\d+-([a-z0-9_-]+)', search_target, re.IGNORECASE)
        if m_link:
            raw_slug = m_link.group(1).replace('-', ' ').replace('_', ' ')
            raw_slug = re.sub(r'#\d+', '', raw_slug)
            slug_title = raw_slug.strip().title()

        c = re.sub(r'https?://\S+', '', cadena)
        c = re.sub(r'^\s*[+-]?\s*\d+(?:[.,]\d+)?\s*m?(?:illones?)?\s*', '', c, flags=re.IGNORECASE)
        c = re.sub(r'\s*=\s*[+-]?\s*\d+(?:[.,]\d+)?\s*m?.*$', '', c, flags=re.IGNORECASE)
        c = re.sub(r'//.*$', '', c)
        c = c.replace('(', ' ').replace(')', ' ').replace('[', ' ').replace(']', ' ')
        c = re.sub(r'\s+', ' ', c).strip(" -:=.,;()[]\t")

        # Quitar si sólo quedó un número o símbolo
        if re.match(r'^[+-]?\s*\d+(?:[.,]\d+)?\s*m?$', c, re.IGNORECASE):
            c = ""

        # Quitar prefijos comunes como "por ", "de ", "en "
        c_lower = c.lower()
        if c_lower.startswith("por "):
            c = c[4:].strip()
        elif c_lower.startswith("de "):
            c = c[3:].strip()

        if len(c) < 2 or c.lower() in ['total', 'restante', 'm', 'm€', 'millones', 'saldo', 'ingreso', 'gasto']:
            return slug_title if slug_title else default
        return c

    @classmethod
    def obtener_hilo_presupuesto(cls, equipo_id: str) -> str:
        """Devuelve la URL del hilo 'Presupuesto T3' de un equipo."""
        equipo_id = equipo_id.lower().strip()
        hilo_rel = PRESUPUESTOS_FORO_HILOS.get(equipo_id)
        if hilo_rel:
            return f"{FORUM_BASE_URL}{hilo_rel}"

        # Búsqueda dinámica en el subforo del club si no estuviese en el diccionario
        subforo_rel = SUBFOROS_CLUBES.get(equipo_id)
        if not subforo_rel:
            raise ValueError(f"No se conoce subforo para el club: {equipo_id}")

        url_sf = f"{FORUM_BASE_URL}{subforo_rel}"
        html = cls._descargar_html_con_reintento(url_sf)

        topics = re.findall(r'<a[^>]+href=["\'](/t\d+-[^"\']+)["\'][^>]*>([\s\S]*?)</a>', html)
        for href, title in topics:
            title_clean = re.sub(r'<[^>]+>', '', title).strip().lower()
            if 'presupuesto' in title_clean and 't3' in title_clean:
                return f"{FORUM_BASE_URL}{href}"

        raise ValueError(f"No se encontró hilo de Presupuesto T3 para el equipo: {equipo_id}")

    @classmethod
    def _extraer_posts_de_html(cls, html: str) -> list:
        posts = []
        # 1. Intentar vía JSON-LD estructurado (más limpio y sin anuncios de Foroactivo)
        json_ld_matches = re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', html)
        for jm in json_ld_matches:
            try:
                data = json.loads(jm)
                if isinstance(data, dict):
                    if data.get('text'):
                        posts.append(data.get('text'))
                    for c in data.get('comment', []):
                        if c.get('text'):
                            posts.append(c.get('text'))
            except Exception:
                pass

        # 2. Fallback si JSON-LD estuviese ausente
        if not posts:
            postbodies = re.findall(r'<div class="postbody">([\s\S]*?)<div class="clear"></div>\s*</div>', html)
            for pb in postbodies:
                clean = re.sub(r'<script[\s\S]*?</script>', '', pb)
                clean = re.sub(r'<br\s*/?>', '\n', clean)
                clean = re.sub(r'</p>', '\n', clean)
                clean = re.sub(r'<[^>]+>', ' ', clean)
                clean = '\n'.join([line.strip() for line in clean.splitlines() if line.strip()])
                if clean:
                    posts.append(clean)
        return posts

    @classmethod
    def extraer_posts_hilo(cls, url_hilo: str) -> list:
        """Obtiene la lista de textos de los posts de un hilo, recorriendo todas sus páginas si existen."""
        html = cls._descargar_html_con_reintento(url_hilo)
        posts = cls._extraer_posts_de_html(html)

        # Detectar paginación del tema (ej: /t27043p25-presupuesto-t3)
        m_tid = re.search(r'/(t\d+)-', url_hilo)
        if m_tid:
            tid = m_tid.group(1)
            patron = r'href=[\x22\x27](/' + tid + r'p(\d+)-[^\x22\x27]*)[\x22\x27]'
            paginas_extra = re.findall(patron, html)
            if paginas_extra:
                vistas = set()
                pags_ordenadas = []
                for href, offset in sorted(paginas_extra, key=lambda x: int(x[1])):
                    if href not in vistas:
                        vistas.add(href)
                        pags_ordenadas.append(href)

                for href in pags_ordenadas:
                    time.sleep(0.3)  # Pausa protectora de rate-limiting
                    url_pag = f"{FORUM_BASE_URL}{href}" if not href.startswith("http") else href
                    try:
                        html_pag = cls._descargar_html_con_reintento(url_pag)
                        posts_pag = cls._extraer_posts_de_html(html_pag)
                        posts.extend(posts_pag)
                    except Exception as e:
                        print(f"Aviso: error descargando pagina adicional {url_pag}: {e}")

        return posts

    @classmethod
    def parsear_post_presupuesto(cls, text: str, post_idx: int, prev_balance: float = 0.0) -> dict:
        """Parsea el contenido de un post individual extrayendo concepto, cantidad y saldo."""
        clean = cls.limpiar_texto_post(text)
        if not clean:
            return None

        # 1. Presupuesto inicial
        m_init = re.search(r'presupuesto\s+inicial\s*:\s*([+-]?\d+(?:[.,]\d+)?)\s*m?', clean, re.IGNORECASE)
        if m_init:
            val = float(m_init.group(1).replace(',', '.'))
            return {
                "concepto": "Presupuesto Inicial",
                "cantidad": round(val, 2),
                "saldo": round(val, 2)
            }

        lines = [l.strip() for l in clean.splitlines() if l.strip()]

        for line in lines:
            if line.startswith('http://') or line.startswith('https://'):
                continue

            # Patrón 1: Ecuación X (+/-) Y = Z o X (+/-) Y (concepto) = Z
            m_eq = re.search(r'([+-]?\d+(?:[.,]\d+)?)\s*m?\s*([+-])\s*(\d+(?:[.,]\d+)?)\s*m?\s*(?:millones?)?\s*(.*?)(?:=\s*([+-]?\d+(?:[.,]\d+)?)|$)', line, re.IGNORECASE)
            if m_eq and (m_eq.group(5) or m_eq.group(2)):
                sign = m_eq.group(2)
                amount = float(m_eq.group(3).replace(',', '.'))
                if sign == '-':
                    amount = -amount
                concept_raw = m_eq.group(4).strip()
                saldo_raw = m_eq.group(5)
                if saldo_raw:
                    saldo = float(saldo_raw.replace(',', '.'))
                    # Salvaguarda: si la cantidad quedó en miles (ej. 750) pero el saldo resultante indica el valor real
                    delta = round(saldo - prev_balance, 2)
                    if abs(amount) >= 100 and 0 < abs(delta) < 100:
                        amount = delta
                else:
                    saldo = round(prev_balance + amount, 2)

                if abs(amount) >= 500:
                    amount = round(amount / 1000.0, 2)

                if not concept_raw or len(concept_raw) < 2:
                    for other_l in lines:
                        if other_l != line and not other_l.startswith('http') and len(other_l) > 2:
                            concept_raw = other_l
                            break
                concept = cls.extraer_concepto_legible(concept_raw or line, f"Operación #{post_idx}", clean)
                return {
                    "concepto": concept,
                    "cantidad": round(amount, 2),
                    "saldo": round(saldo, 2)
                }

            # Patrón 2: Línea que empieza con signo explícito: "+/- X M concepto"
            m_sign = re.search(r'^([+-])\s*(\d+(?:[.,]\d+)?)\s*m?(?:illones?)?\s*(.*)$', line, re.IGNORECASE)
            if m_sign:
                sign = m_sign.group(1)
                amount = float(m_sign.group(2).replace(',', '.'))
                if sign == '-':
                    amount = -amount
                concept_raw = m_sign.group(3).strip()
                if not concept_raw:
                    for other_l in lines:
                        if other_l != line and not other_l.startswith('http'):
                            concept_raw = other_l
                            break
                concept = cls.extraer_concepto_legible(concept_raw or line, "Ingreso" if amount > 0 else "Gasto", clean)
                return {
                    "concepto": concept,
                    "cantidad": round(amount, 2),
                    "saldo": round(prev_balance + amount, 2)
                }

            # Patrón 3: Palabras clave de gasto (compra, fichaje, subasta, capitán, etc.)
            m_compra = re.search(r'(compra|fichaje|subasta|sanci[óo]n|capit[áa]n|reciclaje|enfermer[íi]a)\b.*?\b(\d+(?:[.,]\d+)?)\s*m', line, re.IGNORECASE)
            if m_compra:
                amount = -float(m_compra.group(2).replace(',', '.'))
                concept = cls.extraer_concepto_legible(line, "Gasto presupuestario", clean)
                return {
                    "concepto": concept[:60],
                    "cantidad": round(amount, 2),
                    "saldo": round(prev_balance + amount, 2)
                }

            # Palabras clave de ingreso (venta, recibe, premio, bonificación)
            m_venta = re.search(r'(venta|recibe|ingreso|bonificaci[óo]n|prensa|mensajes)\b.*?\b(\d+(?:[.,]\d+)?)\s*m', line, re.IGNORECASE)
            if m_venta:
                amount = float(m_venta.group(2).replace(',', '.'))
                concept = cls.extraer_concepto_legible(line, "Ingreso registrado", clean)
                return {
                    "concepto": concept[:60],
                    "cantidad": round(amount, 2),
                    "saldo": round(prev_balance + amount, 2)
                }

            # Patrón 4: Quinigol, prensa o bonificación de mensajes
            m_quinigol = re.search(r'(\d+(?:[.,]\d+)?)\s*m?\s*\+\s*(\d+(?:[.,]\d+)?)\s*(?:quinigol|prensa|mensajes).*?(?:=\s*(\d+(?:[.,]\d+)?)|$)', line, re.IGNORECASE)
            if m_quinigol:
                amount = float(m_quinigol.group(2).replace(',', '.'))
                saldo = float(m_quinigol.group(3).replace(',', '.')) if m_quinigol.group(3) else round(prev_balance + amount, 2)
                return {
                    "concepto": "Premio Quinigol / Prensa",
                    "cantidad": round(amount, 2),
                    "saldo": round(saldo, 2)
                }

        # Patrón 5: "TOTAL RESTANTE: X + Y = Z"
        for line in lines:
            m_tot = re.search(r'total(?:\s+restante)?\s*[:=-]\s*([+-]?\d+(?:[.,]\d+)?)\s*([+-])\s*(\d+(?:[.,]\d+)?)\s*=\s*([+-]?\d+(?:[.,]\d+)?)', line, re.IGNORECASE)
            if m_tot:
                sign = m_tot.group(2)
                amount = float(m_tot.group(3).replace(',', '.'))
                if sign == '-':
                    amount = -amount
                saldo = float(m_tot.group(4).replace(',', '.'))
                concept = lines[0] if lines[0] != line else "Movimiento"
                concept = cls.extraer_concepto_legible(concept, "Movimiento", clean)
                return {
                    "concepto": concept[:60],
                    "cantidad": round(amount, 2),
                    "saldo": round(saldo, 2)
                }

        return None

    @classmethod
    def parsear_hilo_presupuesto(cls, equipo_id: str) -> dict:
        """Descarga y procesa post a post el hilo de presupuesto de un club."""
        equipo_id = equipo_id.lower().strip()
        nombre_club = equipos_liga.get(equipo_id, {}).get("nombre", equipo_id.upper())

        try:
            url_hilo = cls.obtener_hilo_presupuesto(equipo_id)
            posts = cls.extraer_posts_hilo(url_hilo)

            lineas = []
            saldo_acumulado = 0.0

            for idx, p in enumerate(posts):
                parsed = cls.parsear_post_presupuesto(p, idx + 1, saldo_acumulado)
                if parsed:
                    if parsed.get("saldo") is not None:
                        saldo_acumulado = parsed["saldo"]
                    else:
                        saldo_acumulado = round(saldo_acumulado + parsed["cantidad"], 2)
                    lineas.append(parsed)

            return {
                "id": equipo_id,
                "nombre": nombre_club,
                "hilo_url": url_hilo,
                "total_posts": len(posts),
                "lineas": lineas,
                "saldo_calculado": round(saldo_acumulado, 2),
                "success": True,
                "error": None
            }
        except Exception as e:
            return {
                "id": equipo_id,
                "nombre": nombre_club,
                "hilo_url": PRESUPUESTOS_FORO_HILOS.get(equipo_id, ""),
                "total_posts": 0,
                "lineas": [],
                "saldo_calculado": 0.0,
                "success": False,
                "error": str(e)
            }

    @classmethod
    def actualizar_presupuesto_equipo(cls, equipo_id: str, carpeta_destino: Path = Path("presupuestos")) -> dict:
        """Descarga los movimientos del foro y actualiza presupuestos/{equipo_id}.txt."""
        from core.season_service import season_path
        equipo_id = equipo_id.lower().strip()
        resultado = cls.parsear_hilo_presupuesto(equipo_id)
        if not resultado["success"]:
            return resultado

        carpeta_destino = season_path(carpeta_destino)
        carpeta_destino.mkdir(parents=True, exist_ok=True)
        archivo_path = carpeta_destino / f"{equipo_id}.txt"

        # Construir contenido con encabezado: Concepto|Cantidad
        lineas_archivo = ["Concepto|Cantidad"]
        for item in resultado["lineas"]:
            # Formato de cantidad sin ceros superfluos o con precisión adecuada
            cant_str = f"{item['cantidad']:.2f}".rstrip('0').rstrip('.')
            lineas_archivo.append(f"{item['concepto']}|{cant_str}")

        texto_final = "\r\n".join(lineas_archivo) + "\r\n"

        with open(archivo_path, "wb") as f:
            f.write(texto_final.encode("utf-8"))

        resultado["archivo"] = str(archivo_path.name)
        resultado["total_lineas"] = len(resultado["lineas"])
        return resultado

    @classmethod
    def procesar_texto_directo_presupuesto(cls, equipo_id: str, texto_post: str, carpeta_destino: Path = Path("presupuestos")) -> dict:
        """Permite cargar o actualizar el presupuesto de un club pegando directamente el contenido del post del foro o líneas contables."""
        from core.season_service import season_path
        equipo_id = equipo_id.lower().strip()
        nombre_club = equipos_liga.get(equipo_id, {}).get("nombre", equipo_id.upper())
        carpeta_destino = season_path(carpeta_destino)
        carpeta_destino.mkdir(parents=True, exist_ok=True)
        archivo_path = carpeta_destino / f"{equipo_id}.txt"

        texto_limpio = texto_post.strip()
        lineas = []
        saldo_acumulado = 0.0

        # Caso A: Si el usuario pegó directamente líneas en formato CSV o pipe "Concepto|Cantidad"
        if "|" in texto_limpio and ("Concepto" in texto_limpio or re.search(r"^[^|\n]+\|[-+]?\d+", texto_limpio, re.M)):
            for l in texto_limpio.splitlines():
                l = l.strip()
                if not l or l.lower().startswith("concepto|"):
                    continue
                parts = l.split("|", 1)
                if len(parts) == 2:
                    conc = parts[0].strip()
                    try:
                        cant = float(parts[1].strip().replace(",", "."))
                        saldo_acumulado = round(saldo_acumulado + cant, 2)
                        lineas.append({
                            "concepto": conc,
                            "cantidad": cant,
                            "saldo": saldo_acumulado
                        })
                    except ValueError:
                        pass
        else:
            # Caso B: Texto o HTML del post del foro (procesar tanto posts individuales como líneas dentro de posts)
            bloques_posts = re.split(r'(?:<div class="postbody">|[-]{15,}|_{15,}|===+)', texto_limpio)
            bloques_filtrados = [b.strip() for b in bloques_posts if b.strip()]
            if not bloques_filtrados:
                bloques_filtrados = [texto_limpio]

            for idx, bloque in enumerate(bloques_filtrados, start=1):
                clean_b = re.sub(r'<[^>]+>', ' ', bloque)
                # Primero probamos el bloque entero como un único post
                parsed = cls.parsear_post_presupuesto(clean_b, idx, saldo_acumulado)
                if parsed:
                    if parsed.get("saldo") is not None:
                        saldo_acumulado = parsed["saldo"]
                    else:
                        saldo_acumulado = round(saldo_acumulado + parsed["cantidad"], 2)
                    lineas.append(parsed)

                # Si el bloque contiene varias líneas con operaciones distintas (ej. Presupuesto inicial + varios movimientos)
                lineas_bloque = [l.strip() for l in clean_b.splitlines() if l.strip()]
                if len(lineas_bloque) > 1:
                    # Si el bloque entero ya fue un único match (y no fue Presupuesto inicial), comprobamos si hay más operaciones
                    for l_idx, l in enumerate(lineas_bloque, start=1):
                        p_line = cls.parsear_post_presupuesto(l, len(lineas) + 1, saldo_acumulado)
                        if p_line:
                            # Evitar duplicar si es exactamente la misma operación que ya registramos para el bloque
                            if parsed and len(lineas) > 0 and lineas[-1].get("concepto") == p_line.get("concepto") and lineas[-1].get("cantidad") == p_line.get("cantidad"):
                                continue
                            if p_line.get("saldo") is not None:
                                saldo_acumulado = p_line["saldo"]
                            else:
                                saldo_acumulado = round(saldo_acumulado + p_line["cantidad"], 2)
                            lineas.append(p_line)

        if not lineas:
            raise ValueError("No se pudieron extraer partidas contables del texto proporcionado. Asegúrate de incluir la ecuación o concepto y cantidad.")

        # Guardar en archivo
        lineas_archivo = ["Concepto|Cantidad"]
        for item in lineas:
            cant_str = f"{item['cantidad']:.2f}".rstrip('0').rstrip('.')
            lineas_archivo.append(f"{item['concepto']}|{cant_str}")

        texto_final = "\r\n".join(lineas_archivo) + "\r\n"
        with open(archivo_path, "wb") as f:
            f.write(texto_final.encode("utf-8"))

        return {
            "id": equipo_id,
            "nombre": nombre_club,
            "archivo": str(archivo_path.name),
            "total_lineas": len(lineas),
            "lineas": lineas,
            "saldo_calculado": round(saldo_acumulado, 2),
            "success": True,
            "error": None
        }

    @classmethod
    def actualizar_presupuestos_lote(cls, equipos_ids: list, carpeta_destino: Path = Path("presupuestos"), max_workers: int = 2) -> dict:
        """Actualiza ordenadamente los presupuestos de una lista de clubes cuidando el rate-limit de Foroactivo."""
        from core.season_service import season_path
        carpeta_destino = season_path(carpeta_destino)
        resultados = []

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            futuros = {}
            for eid in equipos_ids:
                fut = executor.submit(cls.actualizar_presupuesto_equipo, eid, carpeta_destino)
                futuros[fut] = eid
                time.sleep(0.2)  # Pausa protectora entre peticiones consecutivas

            for fut in concurrent.futures.as_completed(futuros):
                try:
                    res = fut.result()
                    resultados.append(res)
                except Exception as ex:
                    eid = futuros[fut]
                    nombre_club = equipos_liga.get(eid, {}).get("nombre", eid.upper())
                    resultados.append({
                        "id": eid,
                        "nombre": nombre_club,
                        "success": False,
                        "error": str(ex),
                        "total_lineas": 0,
                        "saldo_calculado": 0.0
                    })

        resultados.sort(key=lambda r: r.get("nombre", ""))
        exitos = sum(1 for r in resultados if r.get("success"))
        fallos = len(resultados) - exitos

        return {
            "total": len(equipos_ids),
            "exitos": exitos,
            "fallos": fallos,
            "resultados": resultados
        }

    @classmethod
    def obtener_resumen_presupuestos(cls, carpeta_presupuestos: Path = Path("presupuestos")) -> list:
        """Devuelve el estado de sincronización y saldos de los 32 clubes."""
        from core.season_service import season_path
        carpeta = season_path(carpeta_presupuestos)
        resumen = []

        for eid, info in equipos_liga.items():
            if eid == "lib" or info.get("division") not in (1, 2):
                continue
            archivo = carpeta / f"{eid}.txt"
            existe = archivo.exists()
            mtime_str = None
            saldo = 0.0
            num_lineas = 0

            if existe:
                try:
                    mtime = datetime.fromtimestamp(archivo.stat().st_mtime)
                    mtime_str = mtime.strftime("%d/%m/%Y %H:%M")
                    with open(archivo, "r", encoding="utf-8") as f:
                        next(f, None)
                        for linea in f:
                            if not linea.strip():
                                continue
                            partes = linea.strip().split("|")
                            if len(partes) >= 2:
                                num_lineas += 1
                                try:
                                    saldo += float(partes[1])
                                except ValueError:
                                    pass
                    saldo = round(saldo, 2)
                except Exception:
                    pass

            hilo_rel = PRESUPUESTOS_FORO_HILOS.get(eid, "")
            hilo_url = f"{FORUM_BASE_URL}{hilo_rel}" if hilo_rel else ""

            resumen.append({
                "id": eid,
                "nombre": info.get("nombre", eid.upper()),
                "division": info.get("division", 1),
                "color": info.get("color", "#0f172a"),
                "archivo_existe": existe,
                "ultima_modificacion": mtime_str,
                "num_lineas": num_lineas,
                "saldo_actual": saldo,
                "hilo_url": hilo_url
            })

        # Ordenar por división y luego por nombre
        resumen.sort(key=lambda x: (x["division"], x["nombre"]))
        return resumen

    # =========================================================================
    # 🏆 DESCARGA Y SINCRONIZACIÓN DE RESULTADOS
    # =========================================================================

    @classmethod
    def _encontrar_fin_reporte(cls, lines: list[str], start_idx: int, max_end_idx: int) -> int:
        """
        Determina la línea exacta donde finaliza el reporte ESMS de un partido,
        evitando incluir los títulos de spoiler del siguiente partido o el pie de firma del foro.
        """
        for idx in range(start_idx, max_end_idx):
            if "produced from esms" in lines[idx].lower():
                return idx + 1

        # Si no hay 'Produced from ESMS', buscar el final de la segunda tabla 'Player Statistics'
        vio_player_stats = False
        ultima_linea_tabla = None
        for idx in range(start_idx, max_end_idx):
            l_low = lines[idx].strip().lower()
            if l_low.startswith("player statistics"):
                vio_player_stats = True
                ultima_linea_tabla = idx
            elif vio_player_stats:
                if "|" in lines[idx] or l_low.startswith("------") or l_low.startswith("name "):
                    ultima_linea_tabla = idx
                elif lines[idx].strip() and ultima_linea_tabla and idx > ultima_linea_tabla + 1:
                    break
        if ultima_linea_tabla is not None:
            return ultima_linea_tabla + 1

        # Fallback: justo después de 'Resultado final :' y su línea separadora
        for idx in range(start_idx, max_end_idx):
            if "resultado final" in lines[idx].lower():
                if idx + 1 < max_end_idx and "---" in lines[idx + 1]:
                    return idx + 2
                return idx + 1

        return max_end_idx

    @classmethod
    def _aplicar_indebida_a_reporte(
        cls,
        match_text: str,
        loc_cod: str,
        vis_cod: str,
        loc_nombre: str,
        vis_nombre: str,
        infractor: str
    ) -> str:
        """
        Actualiza el 'Resultado final :' de un reporte ESMS aplicando la norma 3-0 / 0-3
        (o respetando un resultado mayor a favor del inocente) y añade constancia de la sanción.
        """
        if infractor not in ("local", "visitante"):
            return match_text

        lineas = match_text.splitlines()
        nuevas_lineas = []
        nom_infractor = loc_nombre if infractor == "local" else vis_nombre
        ya_tiene_nota = any("indebid" in l.lower() for l in lineas)

        for l in lineas:
            l_strip = l.strip()
            if "win on penalties" in l_strip.lower() or "gana en los penaltis" in l_strip.lower():
                continue
            if "resultado final" in l_strip.lower() and ":" in l_strip:
                prefijo, rhs = l.split(":", 1)
                parsed = extraer_marcador_linea_resumen(rhs, infractor_externo=infractor)
                if parsed:
                    nom_l, gl_f, gv_f, nom_v, _, _ = parsed
                    nuevas_lineas.append(f"{prefijo}: {nom_l} {gl_f} - {gv_f} {nom_v}")
                    if not ya_tiene_nota:
                        nuevas_lineas.append(
                            f"Sanción Comité {get_site_name()} : Alineación indebida de {nom_infractor} (Resultado oficial: {gl_f} - {gv_f})"
                        )
                        ya_tiene_nota = True
                    continue
            nuevas_lineas.append(l)

        if not ya_tiene_nota:
            nuevas_lineas.insert(0, f"Alineación indebida: {nom_infractor}")

        return "\r\n".join(nuevas_lineas).strip() + "\r\n"

    @classmethod
    def _aplicar_indebida_a_bloque_resumen(
        cls,
        bloque: str,
        infractor_externo: str | None = None
    ) -> tuple[str, str | None]:
        """
        Limpia menciones a 'indebida' de los nombres de equipo en la primera línea de un bloque
        de resumen ESMS y aplica la regla oficial 3-0 / 0-3 (o resultado superior).
        Devuelve (bloque_actualizado, infractor_detectado).
        """
        raw_lines = bloque.splitlines()
        first_idx = None
        for i, l in enumerate(raw_lines):
            if l.strip():
                first_idx = i
                break
        if first_idx is None:
            return bloque, None

        parsed = extraer_marcador_linea_resumen(raw_lines[first_idx], infractor_externo=infractor_externo)
        if not parsed:
            return bloque, infractor_externo

        loc_limpio, gl_f, gv_f, vis_limpio, aet, infractor = parsed
        cod_loc = nombre_a_abreviatura(loc_limpio)
        cod_vis = nombre_a_abreviatura(vis_limpio)

        if not infractor:
            infractor = detectar_indebida_partido(raw_lines, cod_loc, cod_vis)
            if infractor in ("local", "visitante"):
                gl_f, gv_f = aplicar_regla_indebida(gl_f, gv_f, infractor)
                aet = False

        if infractor in ("local", "visitante") or "indebid" in raw_lines[first_idx].lower():
            marcador_str = f"{loc_limpio} {gl_f} - {gv_f} {vis_limpio}"
            if aet and not infractor:
                marcador_str += "    AET"
            raw_lines[first_idx] = f"{marcador_str:^92}".rstrip()
            if infractor in ("local", "visitante"):
                raw_lines = [
                    l for l in raw_lines
                    if "win on penalties" not in l.lower() and "gana en los penaltis" not in l.lower()
                ]

        return "\r\n".join(raw_lines).strip(), infractor

    @classmethod
    def extraer_partidos_y_resumen(cls, html: str):
        """
        Extrae de un hilo de resultados:
        1. El bloque de texto del resumen ESMS (Resultados globales y MVP).
        2. La lista de partidos individuales (con cabecera limpia y contenido completo).
        Detecta automáticamente casos de 'alineación indebida' en spoilers, cabeceras o resúmenes.
        """
        parts = html.split('<div class="postbody">')
        resumen_texto = None
        partidos = []
        lineas_indebida_hilo = []
        indebida_por_partido = {}

        header_pattern = re.compile(
            r'(?:^.*?[:\n])?\s*([^,:\n]+,\s+(.*?)\s+vs\.?\s+(.*?)\s+\(([^\)]+)\))',
            re.IGNORECASE
        )

        for p_idx, pbody in enumerate(parts[1:], start=1):
            content = pbody
            if '<div class="signature_div">' in content:
                content = content.split('<div class="signature_div">')[0]

            # Convertir imágenes/emoticonos de escudos (<img ... alt="Eibar" />) en su nombre de equipo en texto
            clean = re.sub(
                r'<img\b[^>]*?\balt=["\']([^"\']+)["\'][^>]*>',
                r' \1 ',
                content,
                flags=re.IGNORECASE
            )
            # Convertir etiquetas de bloque, títulos de spoiler (<dt>) y saltos de línea a \n
            clean = re.sub(r'<br\s*/?>', '\n', clean, flags=re.IGNORECASE)
            clean = re.sub(
                r'</p>|</div>|</pre>|</dt>|</dd>|</dl>|</h1>|</h2>|</h3>|</h4>|</li>|</tr>',
                '\n',
                clean,
                flags=re.IGNORECASE
            )
            clean = unescape(re.sub(r'<[^>]+>', '', clean)).strip()

            for l_chk in clean.splitlines():
                if "indebid" in l_chk.lower() or es_tactica_indebida(l_chk):
                    lineas_indebida_hilo.append(l_chk.strip())

            # 1. ¿Es el post de resumen?
            if "-----" in clean and ("(man of the match)" in clean or "HT:" in clean or "reports:" in clean.lower() or "resultados:" in clean.lower()) and len(clean) > 200:
                dash_idx = clean.find("----")
                if dash_idx != -1:
                    s_clean = clean[dash_idx:].strip()
                    last_dash = s_clean.rfind("----")
                    if last_dash != -1:
                        end_pos = s_clean.find("\n", last_dash)
                        if end_pos == -1:
                            end_pos = len(s_clean)
                        s_clean = s_clean[:end_pos].strip()
                    resumen_texto = s_clean
                continue

            # 2. Partidos ESMS: un post puede contener uno o múltiples partidos
            lines = clean.splitlines()
            header_indices = []

            for idx, line in enumerate(lines):
                m = header_pattern.search(line)
                if m:
                    loc_raw = m.group(2).strip()
                    vis_raw = m.group(3).strip()
                    loc_cod = nombre_a_abreviatura(loc_raw)
                    vis_cod = nombre_a_abreviatura(vis_raw)
                    if loc_cod and vis_cod and loc_cod != vis_cod:
                        prefix_same_line = line[:m.start(1)].strip()
                        header_indices.append((
                            idx,
                            m.group(1).strip(),
                            limpiar_texto_indebida(loc_raw) or loc_raw,
                            limpiar_texto_indebida(vis_raw) or vis_raw,
                            loc_cod,
                            vis_cod,
                            prefix_same_line,
                            line
                        ))

            if not header_indices:
                continue

            prev_report_end = 0
            for i in range(len(header_indices)):
                start_idx, header_line, loc_raw, vis_raw, loc_cod, vis_cod, prefix_same_line, full_header_line = header_indices[i]
                max_end_idx = header_indices[i + 1][0] if i + 1 < len(header_indices) else len(lines)
                report_end_idx = cls._encontrar_fin_reporte(lines, start_idx, max_end_idx)

                # Líneas previas inmediatas a este partido (ej: título del spoiler <dt>...</dt> o nota encima del spoiler)
                raw_pre_lines = [l.strip() for l in lines[prev_report_end:start_idx] if l.strip()]
                if prefix_same_line:
                    raw_pre_lines.append(prefix_same_line)

                pre_lines = []
                for pl in raw_pre_lines:
                    if "indebid" in pl.lower() or es_tactica_indebida(pl):
                        pre_lines.append(pl)
                    elif re.search(r"\b(?:3\s*-\s*0|0\s*-\s*3)\b", pl):
                        # En títulos de spoiler como "Eibar - Las Palmas 0-3:" o "Oviedo - Girona 3-0:"
                        pre_lines.append(f"{pl} indebida")

                if "indebid" in full_header_line.lower() or es_tactica_indebida(full_header_line):
                    pre_lines.append(full_header_line)

                prev_report_end = report_end_idx

                match_lines = [header_line] + lines[start_idx + 1:report_end_idx]
                match_text = "\r\n".join(match_lines).strip() + "\r\n"

                if len(match_text) > 1200 and any(k in match_text for k in ["Min.", "Shots", "disparos", " GK ", "GK ", "arbitro:"]):
                    infractor = detectar_indebida_partido(pre_lines + match_lines, loc_cod, vis_cod)
                    if infractor in ("local", "visitante"):
                        indebida_por_partido[(loc_cod, vis_cod)] = infractor

                    partidos.append({
                        "local_codigo": loc_cod,
                        "visitante_codigo": vis_cod,
                        "archivo": f"{loc_cod}_{vis_cod}.txt",
                        "local_nombre": loc_raw,
                        "visitante_nombre": vis_raw,
                        "contenido": match_text,
                        "indebida": infractor
                    })

        # 3. Revisar bloques del resumen para detectar indebidas indicadas en el propio resumen
        if resumen_texto:
            bloques_orig = cls._dividir_bloques_resumen(resumen_texto)
            for b in bloques_orig:
                k = cls._clave_partido_bloque(b)
                if not k or "_" not in k:
                    continue
                c_loc, c_vis = k.split("_", 1)
                inf_b = detectar_indebida_partido(b, c_loc, c_vis)
                if inf_b in ("local", "visitante"):
                    indebida_por_partido[(c_loc, c_vis)] = inf_b

        # 4. Revisar líneas generales del hilo que mencionen 'indebida' junto al nombre de un club participante
        if lineas_indebida_hilo:
            claves_partidos = set((p["local_codigo"], p["visitante_codigo"]) for p in partidos)
            if resumen_texto:
                for b in cls._dividir_bloques_resumen(resumen_texto):
                    k = cls._clave_partido_bloque(b)
                    if k and "_" in k:
                        claves_partidos.add(tuple(k.split("_", 1)))
            for c_loc, c_vis in claves_partidos:
                if (c_loc, c_vis) not in indebida_por_partido:
                    # Solo aceptar líneas generales del hilo si mencionan explícitamente a c_loc o c_vis
                    for l_hilo in lineas_indebida_hilo:
                        inf_h = detectar_indebida_linea(l_hilo, c_loc, c_vis)
                        if not inf_h and es_tactica_indebida(l_hilo):
                            inf_h = detectar_indebida_por_tactica([l_hilo], c_loc, c_vis)
                        if inf_h in ("local", "visitante"):
                            from core.constants import _equipo_mencionado_en_fragmento
                            if _equipo_mencionado_en_fragmento(l_hilo, c_loc) or _equipo_mencionado_en_fragmento(l_hilo, c_vis):
                                indebida_por_partido[(c_loc, c_vis)] = inf_h
                                break

        # 5. Aplicar los ajustes de alineación indebida a los reportes individuales y al resumen
        for p in partidos:
            par_key = (p["local_codigo"], p["visitante_codigo"])
            inf = indebida_por_partido.get(par_key) or p.get("indebida")
            if inf in ("local", "visitante"):
                p["indebida"] = inf
                p["contenido"] = cls._aplicar_indebida_a_reporte(
                    p["contenido"],
                    p["local_codigo"],
                    p["visitante_codigo"],
                    p["local_nombre"],
                    p["visitante_nombre"],
                    inf
                )

        if resumen_texto:
            bloques_act = []
            for b in cls._dividir_bloques_resumen(resumen_texto):
                k = cls._clave_partido_bloque(b)
                inf_ext = None
                if k and "_" in k:
                    c_loc, c_vis = k.split("_", 1)
                    inf_ext = indebida_por_partido.get((c_loc, c_vis))
                b_nuevo, _ = cls._aplicar_indebida_a_bloque_resumen(b, infractor_externo=inf_ext)
                bloques_act.append(b_nuevo)
            if bloques_act:
                sep = "--------------------------------------------------------------------------------------------"
                lineas_res = [sep]
                for b_n in bloques_act:
                    lineas_res.append(b_n)
                    lineas_res.append(sep)
                resumen_texto = "\r\n".join(lineas_res) + "\r\n"

        return resumen_texto, partidos

    @classmethod
    def _dividir_bloques_resumen(cls, texto: str) -> list[str]:
        if not texto:
            return []
        bloques = re.split(r"-{20,}", texto)
        res = []
        for b in bloques:
            b_limpio = b.strip()
            if not b_limpio:
                continue
            b_lines = [l.strip() for l in b_limpio.splitlines() if l.strip()]
            if b_lines and re.search(r"\d+\s*-\s*\d+", b_lines[0]):
                res.append(b_limpio)
        return res

    @classmethod
    def _clave_partido_bloque(cls, bloque: str) -> str | None:
        b_lines = [l.strip() for l in bloque.splitlines() if l.strip()]
        if not b_lines:
            return None
        parsed = extraer_marcador_linea_resumen(b_lines[0])
        if parsed:
            loc = nombre_a_abreviatura(parsed[0])
            vis = nombre_a_abreviatura(parsed[3])
            if loc and vis:
                return f"{loc}_{vis}"
        return None

    @classmethod
    def generar_bloque_resumen_desde_reporte(cls, texto_reporte: str) -> str:
        """
        Reconstruye un bloque oficial de resumen ESMS a partir del reporte completo del partido.
        Útil cuando un partido no fue incluido en el post de resumen del foro.
        """
        lines = texto_reporte.splitlines()

        header_pattern = re.compile(
            r'(?:^.*?[:\n])?\s*([^,:\n]+,\s+(.*?)\s+vs\.?\s+(.*?)\s+\(([^\)]+)\))',
            re.IGNORECASE
        )

        local_nombre = ""
        visitante_nombre = ""
        for l in lines:
            m = header_pattern.search(l)
            if m:
                local_nombre = limpiar_texto_indebida(m.group(2).strip())
                visitante_nombre = limpiar_texto_indebida(m.group(3).strip())
                break

        goles_local = 0
        goles_visitante = 0
        aet = False
        for l in lines:
            if "resultado final" in l.lower() and ":" in l:
                rhs = l.split(":", 1)[1].strip()
                parsed = extraer_marcador_linea_resumen(rhs)
                if parsed:
                    nom_l, gl, gv, nom_v, is_aet, _ = parsed
                    if not local_nombre:
                        local_nombre = nom_l
                    if not visitante_nombre:
                        visitante_nombre = nom_v
                    goles_local = gl
                    goles_visitante = gv
                    aet = is_aet
                break

        cod_loc = nombre_a_abreviatura(local_nombre)
        cod_vis = nombre_a_abreviatura(visitante_nombre)
        infractor = detectar_indebida_partido(lines, cod_loc, cod_vis)
        if infractor in ("local", "visitante"):
            goles_local, goles_visitante = aplicar_regla_indebida(goles_local, goles_visitante, infractor)
            aet = False

        ht_l = 0
        ht_v = 0
        for l in lines:
            if "resultado al descanso" in l.lower():
                m = re.search(r"resultado al descanso\s*:\s*.*?\s*(\d+)\s*-\s*(\d+)", l.strip(), re.IGNORECASE)
                if m:
                    ht_l = int(m.group(1))
                    ht_v = int(m.group(2))
                break

        eventos_local = []
        eventos_visitante = []
        mvp_nombre = ""
        mvp_equipo = ""

        equipo_actual = None
        for l in lines:
            l_str = l.strip()
            if "informaci" in l_str.lower() and "del partido" in l_str.lower():
                nom = re.sub(r"informaci[oó\s]*n del partido", "", l_str, flags=re.IGNORECASE).strip()
                if local_nombre and (nom.lower() in local_nombre.lower() or local_nombre.lower() in nom.lower()):
                    equipo_actual = "local"
                elif visitante_nombre and (nom.lower() in visitante_nombre.lower() or visitante_nombre.lower() in nom.lower()):
                    equipo_actual = "visitante"
                continue

            if equipo_actual and ":" in l_str:
                campo, valor = [x.strip() for x in l_str.split(":", 1)]
                campo_l = campo.lower()
                if valor == "N/A" or not valor:
                    continue

                if "mejor jugador" in campo_l:
                    es_mvp = any(k in valor.lower() for k in ["jugador del partido", "man of the match"])
                    nom_limpio = re.sub(r"\((?:jugador del partido|man of the match)\)", "", valor, flags=re.IGNORECASE).strip()
                    if es_mvp or not mvp_nombre:
                        mvp_nombre = nom_limpio
                        mvp_equipo = local_nombre if equipo_actual == "local" else visitante_nombre
                elif "goleadores" in campo_l:
                    for g in re.split(r",\s*(?![^()]*\))", valor):
                        g = g.strip()
                        if g and g != "N/A":
                            if equipo_actual == "local":
                                eventos_local.append(g)
                            else:
                                eventos_visitante.append(g)
                elif "expulsado" in campo_l:
                    for e in re.split(r",\s*(?![^()]*\))", valor):
                        e = e.strip()
                        if e and e != "N/A":
                            m_e = re.search(r"^(.*?)\s*\((\d+)\)$", e)
                            evt_str = f"{m_e.group(1)} (sent off {m_e.group(2)})" if m_e else f"{e} (sent off)"
                            if equipo_actual == "local":
                                eventos_local.append(evt_str)
                            else:
                                eventos_visitante.append(evt_str)
                elif "lesionado" in campo_l:
                    for les in re.split(r",\s*(?![^()]*\))", valor):
                        les = les.strip()
                        if les and les != "N/A":
                            m_les = re.search(r"^(.*?)\s*\((\d+)\)$", les)
                            evt_str = f"{m_les.group(1)} (injured {m_les.group(2)})" if m_les else f"{les} (injured)"
                            if equipo_actual == "local":
                                eventos_local.append(evt_str)
                            else:
                                eventos_visitante.append(evt_str)

        marcador_str = f"{local_nombre} {goles_local} - {goles_visitante} {visitante_nombre}"
        if aet:
            marcador_str += "    AET"

        lineas_bloque = []
        lineas_bloque.append(f"{marcador_str:^92}".rstrip())

        max_evts = max(len(eventos_local), len(eventos_visitante))
        for i in range(max_evts):
            e_loc = eventos_local[i] if i < len(eventos_local) else ""
            e_vis = eventos_visitante[i] if i < len(eventos_visitante) else ""
            if e_loc and e_vis:
                lineas_bloque.append(f"{e_loc:>45}       {e_vis}")
            elif e_loc:
                lineas_bloque.append(f"{e_loc:>45}")
            elif e_vis:
                lineas_bloque.append(f"{' ':>45}       {e_vis}")

        lineas_bloque.append("")
        if mvp_nombre:
            lineas_bloque.append(f"{mvp_nombre} ({mvp_equipo}) (man of the match)")
        lineas_bloque.append(f"HT: {ht_l}-{ht_v}")

        return "\r\n".join(lineas_bloque)

    @classmethod
    def combinar_resumenes(cls, texto_antiguo: str, texto_nuevo: str) -> str:
        """
        Combina bloques de partidos de un resumen existente con uno nuevo.
        Si un partido ya existe, se actualiza; si no, se añade.
        """
        bloques_existentes = cls._dividir_bloques_resumen(texto_antiguo)
        bloques_nuevos = cls._dividir_bloques_resumen(texto_nuevo)

        dict_bloques = {}
        orden_claves = []

        for b in bloques_existentes:
            k = cls._clave_partido_bloque(b) or f"unknown_{len(orden_claves)}"
            if k not in dict_bloques:
                orden_claves.append(k)
            dict_bloques[k] = b

        for b in bloques_nuevos:
            k = cls._clave_partido_bloque(b) or f"unknown_{len(orden_claves)}"
            if k not in dict_bloques:
                orden_claves.append(k)
            dict_bloques[k] = b

        sep = "--------------------------------------------------------------------------------------------"
        lineas = [sep]
        for k in orden_claves:
            lineas.append(dict_bloques[k])
            lineas.append(sep)

        return "\r\n".join(lineas) + "\r\n"

    @classmethod
    def _descargar_html_con_reintento(cls, url: str, reintentos: int = 3) -> str:
        from core.security_utils import safe_read_http_response, validate_public_http_url

        safe_url = validate_public_http_url(url)
        ultimo_err = None
        for intento in range(reintentos):
            try:
                req = urllib.request.Request(safe_url, headers=BROWSER_HEADERS)
                with _url_opener.open(req, timeout=18) as resp:
                    raw_data = safe_read_http_response(resp, max_bytes=8 * 1024 * 1024)
                    encoding = resp.headers.get("Content-Encoding", "").lower()
                    if "gzip" in encoding:
                        try:
                            raw_data = gzip.decompress(raw_data)
                        except Exception:
                            pass
                    elif "deflate" in encoding:
                        try:
                            raw_data = zlib.decompress(raw_data)
                        except Exception:
                            pass
                    return raw_data.decode("utf-8", errors="ignore")
            except http.client.IncompleteRead as e:
                ultimo_err = e
                if intento == reintentos - 1 and e.partial:
                    return e.partial.decode("utf-8", errors="ignore")
                time.sleep(0.8 * (intento + 1))
            except Exception as e:
                ultimo_err = e
                time.sleep(0.8 * (intento + 1))
        raise ultimo_err

    @staticmethod
    def _deducir_nombre_ronda(titulo: str) -> str:
        titulo_lower = titulo.lower()
        m_j = re.search(r'jornada\s*(\d+)', titulo_lower)
        if m_j:
            return f"J{m_j.group(1)}"
        elif "acceso" in titulo_lower or "previa" in titulo_lower or ("playoff" in titulo_lower and "octavos" in titulo_lower):
            return "Previa"
        elif "dieciseis" in titulo_lower:
            return "Dieciseisavos"
        elif "octavos" in titulo_lower:
            return "Octavos"
        elif "cuartos" in titulo_lower:
            return "Cuartos"
        elif "semi" in titulo_lower:
            return "Semifinales"
        elif "final" in titulo_lower:
            return "Final"
        elif "playout" in titulo_lower:
            return "Playout"
        elif "playoff" in titulo_lower:
            return "Playoff"
        else:
            return re.sub(r'[^a-zA-Z0-9]+', '_', titulo).strip('_')

    @classmethod
    def _enriquecer_hilos_con_disco(cls, raw_hilos: list, base_dir: str) -> list:
        from core.season_service import season_path
        hilos = []
        for h in raw_hilos:
            titulo = h["titulo"]
            nombre_ronda = h.get("nombre_ronda") or cls._deducir_nombre_ronda(titulo)
            carpeta_sugerida = f"{base_dir}/{nombre_ronda}"
            p_carpeta = season_path(carpeta_sugerida)
            carpeta_existe = p_carpeta.exists()
            resumen_existe = (p_carpeta / f"{nombre_ronda}.txt").exists() if carpeta_existe else False
            partidos_existentes = len(list(p_carpeta.glob("*_*.txt"))) if carpeta_existe else 0

            url = h.get("url") or (f"{FORUM_BASE_URL}{h['href']}" if not h.get("href", "").startswith("http") else h.get("href"))
            hilos.append({
                "titulo": titulo,
                "url": url,
                "href": h.get("href") or url.replace(FORUM_BASE_URL, ""),
                "es_anuncio": h.get("es_anuncio", False),
                "nombre_ronda": nombre_ronda,
                "carpeta_sugerida": carpeta_sugerida,
                "carpeta_existe": carpeta_existe,
                "resumen_existe": resumen_existe,
                "partidos_existentes": partidos_existentes,
            })
        return hilos

    @classmethod
    def _guardar_cache_hilos(cls, competicion_slug: str, raw_hilos: list):
        try:
            cache_file = Path("core/cache_hilos_resultados.json")
            cache_data = {}
            if cache_file.exists():
                try:
                    with open(cache_file, "r", encoding="utf-8") as f:
                        cache_data = json.load(f)
                except Exception:
                    cache_data = {}
            cache_data[competicion_slug] = raw_hilos
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(cache_data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Aviso: no se pudo guardar cache de hilos: {e}")

    @classmethod
    def _cargar_cache_o_fallback_hilos(cls, competicion_slug: str) -> list:
        # 1. Intentar desde cache dinámica
        cache_file = Path("core/cache_hilos_resultados.json")
        if cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    c = json.load(f)
                    if competicion_slug in c and c[competicion_slug]:
                        return c[competicion_slug]
            except Exception:
                pass
        # 2. Intentar desde fallback estático
        fallback_file = Path("core/hilos_fallback.json")
        if fallback_file.exists():
            try:
                with open(fallback_file, "r", encoding="utf-8") as f:
                    fb = json.load(f)
                    if competicion_slug in fb and fb[competicion_slug]:
                        return fb[competicion_slug]
            except Exception:
                pass
        return []

    @classmethod
    def obtener_hilos_resultados(cls, competicion_slug: str) -> dict:
        """Obtiene la lista de hilos de resultados de un subforo de competición con resiliencia y caché."""
        if competicion_slug not in RESULTADOS_SUBFOROS:
            raise ValueError(f"Competición desconocida: {competicion_slug}")

        info_comp = RESULTADOS_SUBFOROS[competicion_slug]
        url_subforo = info_comp["subforo_url"]
        base_dir = info_comp["base_dir"]

        try:
            html = cls._descargar_html_con_reintento(url_subforo)
            matches = re.findall(r'<a\s+class="topictitle"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html, re.DOTALL)
            if not matches:
                raise ValueError("No se encontraron hilos en la respuesta HTML de Foroactivo.")

            raw_hilos = []
            for href, raw_title in matches:
                titulo = re.sub(r'<[^>]+>', '', raw_title).strip()
                titulo_lower = titulo.lower()
                es_anuncio = any(w in titulo_lower for w in ["avisos", "calendario", "nota informativa", "reglamento", "normas"])
                nombre_ronda = cls._deducir_nombre_ronda(titulo)
                hilo_url = f"{FORUM_BASE_URL}{href}" if not href.startswith("http") else href

                raw_hilos.append({
                    "titulo": titulo,
                    "url": hilo_url,
                    "href": href,
                    "es_anuncio": es_anuncio,
                    "nombre_ronda": nombre_ronda,
                })

            cls._guardar_cache_hilos(competicion_slug, raw_hilos)
            hilos = cls._enriquecer_hilos_con_disco(raw_hilos, base_dir)
            return {
                "competicion": info_comp,
                "hilos": hilos,
                "en_cache": False,
                "error_conexion": None
            }
        except Exception as e:
            # Fallback a caché local si Foroactivo está bloqueado, caído o restringido
            fallback_hilos = cls._cargar_cache_o_fallback_hilos(competicion_slug)
            if fallback_hilos:
                hilos = cls._enriquecer_hilos_con_disco(fallback_hilos, base_dir)
                return {
                    "competicion": info_comp,
                    "hilos": hilos,
                    "en_cache": True,
                    "error_conexion": str(e)
                }
            raise e

    @classmethod
    def procesar_y_guardar_desde_contenido(
        cls,
        contenido_html_o_texto: str,
        carpeta_destino: Path | str,
        nombre_resumen: str,
        sobreescribir_resumen: bool = False,
    ) -> dict:
        """Motor unificado: extrae partidos y resumen de un contenido y los guarda en disco."""
        from core.season_service import season_path
        carpeta_destino = season_path(carpeta_destino)
        carpeta_destino.mkdir(parents=True, exist_ok=True)

        resumen_texto, partidos = cls.extraer_partidos_y_resumen(contenido_html_o_texto)

        # Reconstruir automáticamente cualquier partido que falte en el resumen oficial
        bloques_resumen = cls._dividir_bloques_resumen(resumen_texto) if resumen_texto else []
        claves_en_resumen = set(cls._clave_partido_bloque(b) for b in bloques_resumen if cls._clave_partido_bloque(b))

        bloques_reconstruidos = []
        for p in partidos:
            k = f"{p['local_codigo']}_{p['visitante_codigo']}"
            if k not in claves_en_resumen:
                bloque_auto = cls.generar_bloque_resumen_desde_reporte(p["contenido"])
                if bloque_auto:
                    bloques_reconstruidos.append(bloque_auto)
                    claves_en_resumen.add(k)

        if bloques_reconstruidos:
            sep = "--------------------------------------------------------------------------------------------"
            partes = []
            if resumen_texto and resumen_texto.strip():
                partes.append(resumen_texto.strip())
            else:
                partes.append(sep)
            for b in bloques_reconstruidos:
                partes.append(b.strip())
                partes.append(sep)
            resumen_texto = "\r\n".join(partes) + "\r\n"

        partidos_guardados = []
        for p in partidos:
            archivo_path = carpeta_destino / p["archivo"]
            with open(archivo_path, "wb") as f:
                f.write(p["contenido"].encode("utf-8"))
            partidos_guardados.append({
                "archivo": p["archivo"],
                "local_codigo": p["local_codigo"],
                "visitante_codigo": p["visitante_codigo"],
                "local_nombre": p["local_nombre"],
                "visitante_nombre": p["visitante_nombre"],
                "indebida": p.get("indebida")
            })

        resumen_guardado = False
        archivo_resumen_nombre = f"{nombre_resumen}.txt" if not nombre_resumen.endswith(".txt") else nombre_resumen
        archivo_resumen_path = carpeta_destino / archivo_resumen_nombre
        total_partidos_resumen = 0

        if resumen_texto:
            texto_antiguo = ""
            if archivo_resumen_path.exists() and not sobreescribir_resumen:
                try:
                    with open(archivo_resumen_path, "r", encoding="utf-8", errors="ignore") as f:
                        texto_antiguo = f.read()
                except Exception:
                    pass

            contenido_resumen_final = cls.combinar_resumenes(texto_antiguo, resumen_texto)
            with open(archivo_resumen_path, "wb") as f:
                f.write(contenido_resumen_final.encode("utf-8"))
            resumen_guardado = True

            bloques = re.split(r"-{20,}", contenido_resumen_final)
            total_partidos_resumen = len([b for b in bloques if b.strip() and re.search(r"\d+\s*-\s*\d+", b.strip().splitlines()[0])])

        # Actualizar automáticamente la clasificación oficial de la competición
        try:
            from core.league_service import calcular_clasificacion_desde_jornadas, guardar_clasificacion_txt
            carp_str = str(carpeta_destino).lower()
            if "segunda" in carp_str:
                tabla_seg = calcular_clasificacion_desde_jornadas(2, ["competiciones/Segunda", "competiciones/Liga"])
                guardar_clasificacion_txt(tabla_seg, "competiciones/Segunda/clasificacion.txt")
            elif "primera" in carp_str:
                tabla_pri = calcular_clasificacion_desde_jornadas(1, ["competiciones/Primera", "competiciones/Liga"])
                guardar_clasificacion_txt(tabla_pri, "competiciones/Primera/clasificacion.txt")
        except Exception as e:
            print(f"Error actualizando clasificación tras descarga: {e}")

        return {
            "success": True,
            "total_partidos": len(partidos_guardados),
            "partidos": partidos_guardados,
            "archivo_resumen": archivo_resumen_nombre,
            "resumen_guardado": resumen_guardado,
            "resumen_total_partidos": total_partidos_resumen,
            "carpeta": str(carpeta_destino)
        }

    @classmethod
    def procesar_texto_directo_resultados(
        cls,
        texto_o_html: str,
        carpeta_destino: Path | str,
        nombre_resumen: str,
        sobreescribir_resumen: bool = False,
    ) -> dict:
        """Permite cargar y procesar resultados directamente pegados en texto o HTML (Carga Manual)."""
        contenido = texto_o_html.strip()
        if '<div class="postbody">' not in contenido:
            contenido = f'<div class="postbody">\n{contenido}\n</div>'
        return cls.procesar_y_guardar_desde_contenido(
            contenido,
            carpeta_destino,
            nombre_resumen,
            sobreescribir_resumen=sobreescribir_resumen
        )

    @classmethod
    def procesar_y_guardar_resultados(
        cls,
        url_hilo: str,
        carpeta_destino: Path | str,
        nombre_resumen: str,
        sobreescribir_resumen: bool = False,
    ) -> dict:
        """Descarga un hilo de resultados y guarda el resumen y los partidos individuales."""
        if not url_hilo.startswith("http"):
            url_hilo = f"{FORUM_BASE_URL}{url_hilo}"

        try:
            html = cls._descargar_html_con_reintento(url_hilo)
        except Exception as e:
            raise RuntimeError(f"Error al conectar con Foroactivo para descargar el hilo ({url_hilo}): {e}. Puedes usar la opción de Carga Manual pegando el texto del post.")

        return cls.procesar_y_guardar_desde_contenido(
            html,
            carpeta_destino,
            nombre_resumen,
            sobreescribir_resumen=sobreescribir_resumen
        )


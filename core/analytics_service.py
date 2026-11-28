import os
import sqlite3
import hashlib
from datetime import datetime, timedelta
from pathlib import Path

# Ruta a la base de datos de analítica
ANALYTICS_DIR = Path("data")
DB_PATH = ANALYTICS_DIR / "analytics.db"

# Catálogo oficial de vistas de Visual ESMS con sus categorías e iconos
VISTAS_CATALOGO = [
    {
        "key": "home",
        "name": "Inicio / Portada Visual ESMS",
        "path": "/",
        "categoria": "General",
        "icono": "fa-house",
        "color": "#0f172a"
    },
    {
        "key": "prensa",
        "name": "Diario Deportivo (Prensa)",
        "path": "/prensa",
        "categoria": "Día de Partido",
        "icono": "fa-newspaper",
        "color": "#be123c"
    },
    {
        "key": "trade_machine",
        "name": "Simulador «Trade Machine»",
        "path": "/trade-machine",
        "categoria": "Mercado & Finanzas",
        "icono": "fa-handshake",
        "color": "#d97706"
    },
    {
        "key": "mercado",
        "name": "Mercado de Fichajes",
        "path": "/mercado",
        "categoria": "Mercado & Finanzas",
        "icono": "fa-right-left",
        "color": "#7c3aed"
    },
    {
        "key": "scouting",
        "name": "Radar de Scouting & Clones",
        "path": "/scouting",
        "categoria": "Mercado & Finanzas",
        "icono": "fa-radar",
        "color": "#0284c7"
    },
    {
        "key": "fair_play",
        "name": "Auditor Fair Play & Cierre",
        "path": "/fair-play",
        "categoria": "Mercado & Finanzas",
        "icono": "fa-scale-balanced",
        "color": "#15803d"
    },
    {
        "key": "cantera",
        "name": "Centro Cantera & Subidas",
        "path": "/cantera",
        "categoria": "Mercado & Finanzas",
        "icono": "fa-flask-vial",
        "color": "#10b981"
    },
    {
        "key": "comparador",
        "name": "Centro «Cara a Cara» (H2H)",
        "path": "/comparador",
        "categoria": "Análisis",
        "icono": "fa-code-compare",
        "color": "#e11d48"
    },
    {
        "key": "buscador",
        "name": "Buscador de Futbolistas",
        "path": "/buscador",
        "categoria": "Análisis",
        "icono": "fa-magnifying-glass",
        "color": "#2563eb"
    },
    {
        "key": "clasificacion",
        "name": "Clasificación de Liga",
        "path": "/clasificacion",
        "categoria": "Competiciones",
        "icono": "fa-table-list",
        "color": "#0f172a"
    },
    {
        "key": "calendario",
        "name": "Calendario Oficial",
        "path": "/calendario",
        "categoria": "Competiciones",
        "icono": "fa-calendar-days",
        "color": "#3b82f6"
    },
    {
        "key": "carrusel",
        "name": "Carrusel en Vivo",
        "path": "/carrusel",
        "categoria": "Día de Partido",
        "icono": "fa-tower-broadcast",
        "color": "#ef4444"
    },
    {
        "key": "premios",
        "name": "Gala de Premios & Once Ideal",
        "path": "/premios",
        "categoria": "Historia",
        "icono": "fa-trophy",
        "color": "#b45309"
    },
    {
        "key": "records",
        "name": "Récords & Salón de la Fama",
        "path": "/records",
        "categoria": "Historia",
        "icono": "fa-crown",
        "color": "#f59e0b"
    },
    {
        "key": "palmares",
        "name": "Palmarés Histórico",
        "path": "/palmares",
        "categoria": "Historia",
        "icono": "fa-medal",
        "color": "#d97706"
    },
    {
        "key": "ascensos",
        "name": "Ascensos y Descensos",
        "path": "/ascensos",
        "categoria": "Historia",
        "icono": "fa-landmark",
        "color": "#0284c7"
    },
    {
        "key": "primera",
        "name": "Primera División",
        "path": "/primera",
        "categoria": "Competiciones",
        "icono": "fa-futbol",
        "color": "#e11d48"
    },
    {
        "key": "segunda",
        "name": "Segunda División",
        "path": "/segunda",
        "categoria": "Competiciones",
        "icono": "fa-futbol",
        "color": "#64748b"
    },
    {
        "key": "copa",
        "name": "Copa del Rey",
        "path": "/copa",
        "categoria": "Competiciones",
        "icono": "fa-trophy",
        "color": "#d97706"
    },
    {
        "key": "supercopa",
        "name": "Supercopa",
        "path": "/supercopa",
        "categoria": "Competiciones",
        "icono": "fa-shield-halved",
        "color": "#2563eb"
    },
    {
        "key": "federacion",
        "name": "Copa Federación",
        "path": "/federacion",
        "categoria": "Competiciones",
        "icono": "fa-award",
        "color": "#10b981"
    },
    {
        "key": "alineaciones",
        "name": "Creador de Alineaciones",
        "path": "/alineaciones",
        "categoria": "Día de Partido",
        "icono": "fa-clipboard-user",
        "color": "#0f172a"
    },
    {
        "key": "convocatoria",
        "name": "Convocatorias Internacionales",
        "path": "/convocatoria",
        "categoria": "Internacional",
        "icono": "fa-earth-americas",
        "color": "#0284c7"
    },
    {
        "key": "simulador",
        "name": "Simulador de Partidos",
        "path": "/simulador",
        "categoria": "Día de Partido",
        "icono": "fa-gamepad",
        "color": "#6366f1"
    },
    {
        "key": "plantilla",
        "name": "Fichas de Plantillas de Clubes",
        "path": "/plantilla/rma",
        "categoria": "Clubes",
        "icono": "fa-users",
        "color": "#0ea5e9"
    },
    {
        "key": "jugador",
        "name": "Perfiles Individuales de Jugador",
        "path": "/buscador",
        "categoria": "Futbolistas",
        "icono": "fa-user",
        "color": "#8b5cf6"
    },
    {
        "key": "estadisticas",
        "name": "Estadísticas & Tráfico Web",
        "path": "/estadisticas",
        "categoria": "Analítica",
        "icono": "fa-chart-pie",
        "color": "#0284c7"
    },
    {
        "key": "calculadora",
        "name": "Calculadora de Posiciones / Liga",
        "path": "/calculadora",
        "categoria": "Análisis",
        "icono": "fa-calculator",
        "color": "#0ea5e9"
    },
    {
        "key": "regional",
        "name": "Copa Regional",
        "path": "/regional",
        "categoria": "Competiciones",
        "icono": "fa-flag",
        "color": "#ca8a04"
    },
    {
        "key": "competiciones",
        "name": "Centro de Competiciones",
        "path": "/competiciones",
        "categoria": "Competiciones",
        "icono": "fa-trophy",
        "color": "#e11d48"
    },
    {
        "key": "potenciales",
        "name": "Matriz de Potenciales",
        "path": "/potenciales",
        "categoria": "Análisis",
        "icono": "fa-bolt",
        "color": "#8b5cf6"
    },
    {
        "key": "admin",
        "name": "Panel de Administración",
        "path": "/admin",
        "categoria": "Administración",
        "icono": "fa-user-shield",
        "color": "#334155"
    }
]

# Diccionario de países ISO-2 -> Nombre en español
PAISES_NOMBRES = {
    "ES": "España",
    "AR": "Argentina",
    "MX": "México",
    "CO": "Colombia",
    "CL": "Chile",
    "UY": "Uruguay",
    "PE": "Perú",
    "US": "Estados Unidos",
    "FR": "Francia",
    "DE": "Alemania",
    "GB": "Reino Unido",
    "IT": "Italia",
    "PT": "Portugal",
    "BR": "Brasil",
    "VE": "Venezuela",
    "EC": "Ecuador",
}


def _get_connection():
    """Obtiene una conexión a la base de datos SQLite con WAL activado."""
    ANALYTICS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_analytics_db():
    """Crea la estructura de tablas e índices si no existen y carga semilla inicial si está vacía."""
    conn = _get_connection()
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS visitas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    date TEXT NOT NULL,
                    path TEXT NOT NULL,
                    view_key TEXT NOT NULL,
                    view_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    ip_hash TEXT NOT NULL,
                    country_code TEXT NOT NULL,
                    country_name TEXT NOT NULL,
                    device_type TEXT NOT NULL,
                    user_agent TEXT,
                    referrer TEXT
                );
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_visitas_date ON visitas(date);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_visitas_path ON visitas(path);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_visitas_view_key ON visitas(view_key);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_visitas_country ON visitas(country_code);")

    finally:
        conn.close()


def clasificar_ruta(path: str) -> tuple[str, str, str]:
    """Clasifica una URL y devuelve (view_key, view_name, category) con datos 100% reales."""
    raw = (path or "").strip().lower()
    if not raw or raw in ("/", "/inicio"):
        return "home", "Inicio / Portada Visual ESMS", "General"

    p = raw.rstrip("/")

    # Búsqueda exacta
    for v in VISTAS_CATALOGO:
        v_path = v["path"].rstrip("/").lower()
        if v_path and v_path == p:
            return v["key"], v["name"], v["categoria"]

    # Búsqueda por prefijo para rutas dinámicas
    if p.startswith("/plantilla") or p.startswith("/equipo"):
        return "plantilla", "Fichas de Plantillas de Clubes", "Clubes"
    if p.startswith("/jugador"):
        return "jugador", "Perfiles Individuales de Jugador", "Futbolistas"
    if p.startswith("/carrusel"):
        return "carrusel", "Carrusel en Vivo", "Día de Partido"
    if p.startswith("/clasificacion"):
        return "clasificacion", "Clasificación de Liga", "Competiciones"
    if p.startswith("/prensa") or p.startswith("/reporte"):
        return "prensa", "Diario Deportivo (Prensa)", "Día de Partido"
    if p.startswith("/cantera"):
        return "cantera", "Centro Cantera & Subidas", "Mercado & Finanzas"
    if p.startswith("/calculadora"):
        return "calculadora", "Calculadora de Posiciones / Liga", "Análisis"
    if p.startswith("/coparey") or p.startswith("/copa"):
        return "copa", "Copa del Rey", "Competiciones"
    if p.startswith("/regional"):
        return "regional", "Copa Regional", "Competiciones"
    if p.startswith("/federacion"):
        return "federacion", "Copa Federación", "Competiciones"
    if p.startswith("/supercopa"):
        return "supercopa", "Supercopa", "Competiciones"
    if p.startswith("/admin"):
        return "admin", "Panel de Administración", "Administración"
    if p.startswith("/competiciones"):
        return "competiciones", "Centro de Competiciones", "Competiciones"
    if p.startswith("/control-economico") or p.startswith("/fair-play"):
        return "fair_play", "Auditor Fair Play & Cierre", "Mercado & Finanzas"
    if p.startswith("/potenciales"):
        return "potenciales", "Matriz de Potenciales", "Análisis"
    if p.startswith("/cargar_datos") or p.startswith("/cargar_resultados"):
        return "admin_carga", "Carga de Datos & Resultados", "Administración"

    return "otro", f"Vista: {path}", "Otras Vistas"


def detectar_pais(ip: str, accept_language: str, headers: dict | None = None) -> tuple[str, str]:
    """Detecta el país a partir de cabeceras de proxy o del idioma de navegación."""
    headers = headers or {}

    # 1. Cabeceras directas de CDN / Proxy inverso
    hdr_country = (
        headers.get("CF-IPCountry") or
        headers.get("X-Country-Code") or
        headers.get("X-Geo-Country")
    )
    if hdr_country and hdr_country.upper() in PAISES_NOMBRES:
        code = hdr_country.upper()
        return code, PAISES_NOMBRES[code]

    # 2. Análisis de Accept-Language del navegador del usuario
    if accept_language:
        al = accept_language.lower()
        if "es-ar" in al:
            return "AR", "Argentina"
        if "es-mx" in al:
            return "MX", "México"
        if "es-co" in al:
            return "CO", "Colombia"
        if "es-cl" in al:
            return "CL", "Chile"
        if "es-uy" in al:
            return "UY", "Uruguay"
        if "es-pe" in al:
            return "PE", "Perú"
        if "es-ve" in al:
            return "VE", "Venezuela"
        if "es-ec" in al:
            return "EC", "Ecuador"
        if "es" in al:
            return "ES", "España"
        if "fr" in al:
            return "FR", "Francia"
        if "pt" in al:
            return "PT", "Portugal"
        if "de" in al:
            return "DE", "Alemania"
        if "it" in al:
            return "IT", "Italia"
        if "en-us" in al:
            return "US", "Estados Unidos"
        if "en-gb" in al or "en" in al:
            return "GB", "Reino Unido"

    return "ES", "España"


def detectar_dispositivo(user_agent: str) -> str:
    """Clasifica el dispositivo del usuario en Escritorio, Móvil o Tablet."""
    ua = (user_agent or "").lower()
    if "ipad" in ua or "tablet" in ua:
        return "Tablet"
    if "mobile" in ua or "android" in ua or "iphone" in ua or "ipod" in ua:
        return "Móvil"
    return "Escritorio (PC)"


def registrar_visita(
    path: str,
    ip: str,
    accept_language: str = "",
    user_agent: str = "",
    referrer: str = "",
    headers: dict | None = None
):
    """Registra una visita en la base de datos de telemetría."""
    # Descartar archivos estáticos, llamadas a endpoints JSON de API o recursos de sistema
    if (
        path.startswith("/static/") or
        path.startswith("/api/") or
        path in ("/favicon.ico", "/robots.txt", "/sitemap.xml") or
        path.endswith(".png") or
        path.endswith(".jpg") or
        path.endswith(".svg") or
        path.endswith(".css") or
        path.endswith(".js")
    ):
        return

    try:
        now = datetime.now()
        ts = now.strftime("%Y-%m-%d %H:%M:%S")
        date_str = now.strftime("%Y-%m-%d")

        view_key, view_name, category = clasificar_ruta(path)
        country_code, country_name = detectar_pais(ip, accept_language, headers)
        device_type = detectar_dispositivo(user_agent)

        # Hash unidireccional de IP para privacidad pero permitiendo conteo de únicos
        from core.site_config_service import get_analytics_salt
        raw_ip = (ip or "127.0.0.1").strip()
        ip_hash = hashlib.sha256(f"{get_analytics_salt()}_{raw_ip}".encode()).hexdigest()[:16]

        conn = _get_connection()
        try:
            try:
                with conn:
                    conn.execute("""
                        INSERT INTO visitas (
                            timestamp, date, path, view_key, view_name, category,
                            ip_hash, country_code, country_name, device_type, user_agent, referrer
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """, (
                        ts, date_str, path, view_key, view_name, category,
                        ip_hash, country_code, country_name, device_type,
                        (user_agent or "")[:200], (referrer or "")[:200]
                    ))
            except sqlite3.OperationalError as op_err:
                if "no such table" in str(op_err).lower():
                    init_analytics_db()
                    with conn:
                        conn.execute("""
                            INSERT INTO visitas (
                                timestamp, date, path, view_key, view_name, category,
                                ip_hash, country_code, country_name, device_type, user_agent, referrer
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """, (
                            ts, date_str, path, view_key, view_name, category,
                            ip_hash, country_code, country_name, device_type,
                            (user_agent or "")[:200], (referrer or "")[:200]
                        ))
                else:
                    raise op_err
        finally:
            conn.close()
    except Exception as e:
        # Falla silenciosa para nunca interrumpir la experiencia de navegación del usuario
        print(f"[Analytics] Error al registrar visita: {e}")


def obtener_metricas_dashboard(filtro_dias: int = 30) -> dict:
    """Calcula todas las métricas, gráficos temporales, desglose por país y ranking de vistas."""
    init_analytics_db()
    conn = _get_connection()
    try:
        cur = conn.cursor()
        now = datetime.now()
        hoy_str = now.strftime("%Y-%m-%d")
        ayer_str = (now - timedelta(days=1)).strftime("%Y-%m-%d")

        where_clause = ""
        params = []
        if filtro_dias and filtro_dias > 0:
            desde_dt = now - timedelta(days=filtro_dias)
            desde_str = desde_dt.strftime("%Y-%m-%d")
            where_clause = "WHERE date >= ?"
            params = [desde_str]

        # 1. Métricas Globales
        cur.execute(f"SELECT COUNT(*) as total, COUNT(DISTINCT ip_hash) as unicos, COUNT(DISTINCT country_code) as paises FROM visitas {where_clause};", params)
        row_glob = cur.fetchone()
        total_visitas = row_glob["total"] if row_glob else 0
        visitantes_unicos = row_glob["unicos"] if row_glob else 0
        total_paises = row_glob["paises"] if row_glob else 0

        # Visitas Hoy y Ayer
        cur.execute("SELECT COUNT(*) as total FROM visitas WHERE date = ?;", (hoy_str,))
        visitas_hoy = cur.fetchone()["total"]

        cur.execute("SELECT COUNT(*) as total FROM visitas WHERE date = ?;", (ayer_str,))
        visitas_ayer = cur.fetchone()["total"]

        # Visitas últimos 7 días
        hace_7d = (now - timedelta(days=7)).strftime("%Y-%m-%d")
        cur.execute("SELECT COUNT(*) as total FROM visitas WHERE date >= ?;", (hace_7d,))
        visitas_7d = cur.fetchone()["total"]

        # 2. Serie Temporal para Chart.js (últimos N días)
        num_dias_serie = min(filtro_dias or 30, 30)
        serie_temporal = []
        for i in range(num_dias_serie, -1, -1):
            d_dt = now - timedelta(days=i)
            d_str = d_dt.strftime("%Y-%m-%d")
            cur.execute("""
                SELECT COUNT(*) as total, COUNT(DISTINCT ip_hash) as unicos
                FROM visitas WHERE date = ?;
            """, (d_str,))
            r = cur.fetchone()
            serie_temporal.append({
                "fecha": d_str,
                "label": d_dt.strftime("%d/%m"),
                "visitas": r["total"] if r else 0,
                "unicos": r["unicos"] if r else 0,
            })

        # 3. Distribución por Países
        cur.execute(f"""
            SELECT country_code, country_name, COUNT(*) as total, COUNT(DISTINCT ip_hash) as unicos
            FROM visitas
            {where_clause}
            GROUP BY country_code, country_name
            ORDER BY total DESC;
        """, params)
        rows_paises = cur.fetchall()

        distribucion_paises = []
        top_pais_nombre = "Sin registros"
        for idx, rp in enumerate(rows_paises):
            c_code = rp["country_code"].lower()
            c_total = rp["total"]
            pct = round((c_total / total_visitas * 100), 1) if total_visitas > 0 else 0.0
            if idx == 0:
                top_pais_nombre = rp["country_name"]
            distribucion_paises.append({
                "codigo": rp["country_code"],
                "nombre": rp["country_name"],
                "total": c_total,
                "unicos": rp["unicos"],
                "porcentaje": pct,
                "flag": f"https://flagcdn.com/{c_code}.svg"
            })

        # 4. Distribución por Dispositivo
        cur.execute(f"""
            SELECT device_type, COUNT(*) as total
            FROM visitas
            {where_clause}
            GROUP BY device_type
            ORDER BY total DESC;
        """, params)
        rows_dev = cur.fetchall()
        dispositivos = []
        dev_icons = {
            "Escritorio (PC)": "fa-desktop",
            "Móvil": "fa-mobile-screen",
            "Tablet": "fa-tablet-screen-button"
        }
        for rd in rows_dev:
            d_total = rd["total"]
            pct = round((d_total / total_visitas * 100), 1) if total_visitas > 0 else 0.0
            dispositivos.append({
                "tipo": rd["device_type"],
                "total": d_total,
                "porcentaje": pct,
                "icono": dev_icons.get(rd["device_type"], "fa-desktop")
            })

        # 5. Ranking de Vistas (De más visitadas a menos visitadas)
        cur.execute(f"""
            SELECT view_key, COUNT(*) as total_visitas, COUNT(DISTINCT ip_hash) as unicos, MAX(timestamp) as ultima_visita
            FROM visitas
            {where_clause}
            GROUP BY view_key;
        """, params)
        stats_por_key = {r["view_key"]: r for r in cur.fetchall()}

        vistas_dict = {v["key"]: dict(v) for v in VISTAS_CATALOGO}
        for k, st in stats_por_key.items():
            if k not in vistas_dict:
                cur.execute("SELECT view_name, path, category FROM visitas WHERE view_key = ? LIMIT 1;", (k,))
                sample = cur.fetchone()
                vistas_dict[k] = {
                    "key": k,
                    "name": sample["view_name"] if sample else f"Vista: {k}",
                    "path": sample["path"] if sample else f"/{k}",
                    "categoria": sample["category"] if sample else "Otras Vistas",
                    "icono": "fa-link",
                    "color": "#64748b"
                }

        ranking_vistas = []
        for k, vista in vistas_dict.items():
            st = stats_por_key.get(k)
            v_total = st["total_visitas"] if st else 0
            v_unicos = st["unicos"] if st else 0
            v_ultima = st["ultima_visita"] if st else None
            pct = round((v_total / total_visitas * 100), 1) if total_visitas > 0 else 0.0

            ranking_vistas.append({
                "key": k,
                "name": vista["name"],
                "path": vista["path"],
                "categoria": vista["categoria"],
                "icono": vista.get("icono", "fa-link"),
                "color": vista.get("color", "#64748b"),
                "total_visitas": v_total,
                "unicos": v_unicos,
                "porcentaje": pct,
                "ultima_visita_raw": v_ultima,
            })

        # Ordenar rigurosamente de MÁS visitada a MENOS visitada
        ranking_vistas.sort(key=lambda x: -x["total_visitas"])

        # Asignar rank (1, 2, 3...) y diagnóstico estratégico
        total_items = len(ranking_vistas)
        max_visitas = ranking_vistas[0]["total_visitas"] if ranking_vistas else 1

        top_vista_nombre = ranking_vistas[0]["name"] if (ranking_vistas and ranking_vistas[0]["total_visitas"] > 0) else "Sin registros"

        for idx, item in enumerate(ranking_vistas):
            item["rank"] = idx + 1
            v = item["total_visitas"]

            # Diagnóstico y Recomendación Estratégica
            if idx < 3 and v > 0:
                item["recomendacion_tipo"] = "estrella"
                item["recomendacion_badge"] = "🔥 Vista Estrella"
                item["recomendacion_badge_class"] = "badge-star"
                item["recomendacion_texto"] = "Máxima afluencia de mánagers. Se recomienda priorizar en esta vista las próximas mejoras y novedades para maximizar su impacto."
            elif v >= (max_visitas * 0.4) and v > 0:
                item["recomendacion_tipo"] = "alto"
                item["recomendacion_badge"] = "📈 Alto Tráfico"
                item["recomendacion_badge_class"] = "badge-high"
                item["recomendacion_texto"] = "Audiencia muy activa y consolidada. Mantener los datos actualizados y optimizar tiempos de carga."
            elif v >= (max_visitas * 0.15) and v > 0:
                item["recomendacion_tipo"] = "medio"
                item["recomendacion_badge"] = "⚡ Tráfico Estable"
                item["recomendacion_badge_class"] = "badge-medium"
                item["recomendacion_texto"] = "Uso habitual moderado. Se pueden incorporar accesos directos desde el menú principal para elevar su adopción."
            elif v > 0:
                item["recomendacion_tipo"] = "bajo"
                item["recomendacion_badge"] = "⚠️ Poco Visitada"
                item["recomendacion_badge_class"] = "badge-low"
                item["recomendacion_texto"] = "Baja interacción. Requiere rediseño, mayor visibilidad en la portada o añadir incentivos/funciones más atractivas."
            else:
                item["recomendacion_tipo"] = "cero"
                item["recomendacion_badge"] = "❄️ Sin Visitas"
                item["recomendacion_badge_class"] = "badge-zero"
                item["recomendacion_texto"] = "No registra visitas en este periodo. Verificar enlaces o promocionar con llamada a la acción destacada."

            # Formateo amigable de última visita
            item["ultima_visita_formateada"] = _formatear_fecha_relativa(item["ultima_visita_raw"])

        return {
            "filtro_dias": filtro_dias,
            "total_visitas": total_visitas,
            "visitantes_unicos": visitantes_unicos,
            "total_paises": total_paises,
            "visitas_hoy": visitas_hoy,
            "visitas_ayer": visitas_ayer,
            "visitas_7d": visitas_7d,
            "top_vista": top_vista_nombre,
            "top_pais": top_pais_nombre,
            "serie_temporal": serie_temporal,
            "distribucion_paises": distribucion_paises,
            "dispositivos": dispositivos,
            "ranking_vistas": ranking_vistas,
        }
    finally:
        conn.close()


def _formatear_fecha_relativa(ts_str: str | None) -> str:
    """Formatea una marca de tiempo en texto relativo en español."""
    if not ts_str:
        return "Sin registros"
    try:
        dt = datetime.strptime(ts_str[:19], "%Y-%m-%d %H:%M:%S")
        diff = datetime.now() - dt
        segundos = int(diff.total_seconds())

        if segundos < 60:
            return "Hace unos segundos"
        if segundos < 3600:
            m = segundos // 60
            return f"Hace {m} min"
        if segundos < 86400:
            h = segundos // 3600
            return f"Hace {h} h"
        dias = segundos // 86400
        if dias == 1:
            return "Ayer"
        if dias < 7:
            return f"Hace {dias} días"
        return dt.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return ts_str


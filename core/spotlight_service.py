# -*- coding: utf-8 -*-
"""
Servicio Spotlight Visual ESMS - Buscador Omnidireccional & Paleta de Comandos
Permite búsqueda predictiva en milisegundos a través de:
1. Clubes Visual ESMS (con accesos directos a plantilla, presupuesto, rendimiento, pizarra)
2. Jugadores (ficha técnica, stats, club actual, valor)
3. Competiciones & Jornadas (prensa, carrusel, clasificación)
4. Herramientas & Módulos del Sistema
"""

import time
import re
import unicodedata
from core.constants import equipos_liga
from core.player_service import cargar_todos_los_jugadores, foto_jugador

# Caché en memoria para evitar I/O repetitivo de plantillas
_CACHE_JUGADORES = None
_CACHE_TIMESTAMP = 0
CACHE_TTL_SECONDS = 90  # 1.5 minutos


def normalizar_texto(texto: str) -> str:
    """Elimina diacríticos, mayúsculas, espacios extra y guiones bajos para búsqueda difusa."""
    if not texto:
        return ""
    limpio = str(texto).replace("_", " ")
    return "".join(
        c for c in unicodedata.normalize("NFD", limpio)
        if unicodedata.category(c) != "Mn"
    ).lower().strip()


HERRAMIENTAS_CATALOGO = [
    {
        "id": "alineaciones",
        "titulo": "Pizarra Táctica & Alineaciones ESMS",
        "subtitulo": "Creador de alineaciones, tácticas, lanzadores y condiciones avanzadas",
        "categoria": "Herramienta",
        "icono": "fa-clipboard-user",
        "color": "#e11d48",
        "url": "/alineaciones",
        "keywords": ["pizarra", "tactica", "tacticas", "alineaciones", "alineacion", "once", "formacion", "condiciones", "teamsheet", "esms"]
    },
    {
        "id": "buscador",
        "titulo": "Buscador Avanzado de Jugadores",
        "subtitulo": "Filtrado exhaustivo por medias clave (St, Tk, Ps, Sh), edad, rol o país",
        "categoria": "Herramienta",
        "icono": "fa-magnifying-glass",
        "color": "#2563eb",
        "url": "/buscador",
        "keywords": ["buscador", "buscar", "filtro", "filtros", "medias", "stats", "st", "tk", "ps", "sh", "edad", "nacionalidad"]
    },
    {
        "id": "scouting",
        "titulo": "Scouting & TransferLab",
        "subtitulo": "Detector de wonderkids, radar de clones futbolísticos y matriz de mercado",
        "categoria": "Herramienta",
        "icono": "fa-crosshairs",
        "color": "#0284c7",
        "url": "/scouting",
        "keywords": ["scouting", "scout", "transferlab", "wonderkids", "promesas", "clones", "scatter", "mercado inteligente"]
    },
    {
        "id": "convocatoria",
        "titulo": "Convocatorias de Selecciones Nacionales",
        "subtitulo": "Configurador oficial de 25 convocados por país y exportación txt de plantilla",
        "categoria": "Herramienta",
        "icono": "fa-earth-americas",
        "color": "#0d9488",
        "url": "/convocatoria",
        "keywords": ["convocatorias", "convocatoria", "selecciones", "seleccion", "nacionales", "espana", "paises", "continente", "mundial"]
    },
    {
        "id": "calendario",
        "titulo": "Calendario Oficial & Dashboard Mensual",
        "subtitulo": "Agenda visual mes a mes de todas las jornadas de ligas y copas",
        "categoria": "Competición",
        "icono": "fa-calendar-days",
        "color": "#6366f1",
        "url": "/calendario",
        "keywords": ["calendario", "agenda", "mes", "fechas", "programacion", "eventos", "proximos"]
    },
    {
        "id": "prensa",
        "titulo": "Diario Deportivo Visual ESMS",
        "subtitulo": "Periódico oficial con crónicas en 3 actos, ruedas de prensa y termómetro",
        "categoria": "Prensa",
        "icono": "fa-newspaper",
        "color": "#cc0000",
        "url": "/prensa",
        "keywords": ["prensa", "diario", "periodico", "cronicas", "cronica", "noticias", "titulares", "ruedas de prensa"]
    },
    {
        "id": "carrusel",
        "titulo": "Carrusel en Vivo & Live Matchcast",
        "subtitulo": "Conexión multipantalla en directo, sonidos de gol y narración minuto a minuto",
        "categoria": "En Vivo",
        "icono": "fa-tower-broadcast",
        "color": "#ef4444",
        "url": "/carrusel-en-vivo",
        "keywords": ["carrusel", "en vivo", "directo", "matchcast", "radio", "sonido", "minuto a minuto"]
    },
    {
        "id": "records",
        "titulo": "Récords & Salón de la Fama Visual ESMS",
        "subtitulo": "Hitos históricos oficiales: mayores goleadas, registros de paradas y leyendas",
        "categoria": "Historia",
        "icono": "fa-crown",
        "color": "#f59e0b",
        "url": "/records",
        "keywords": ["records", "recors", "salon de la fama", "hall of fame", "leyendas", "hitos", "goleadas", "trofeos"]
    },
    {
        "id": "premios",
        "titulo": "Gala de Premios & Once Ideal (TOTW)",
        "subtitulo": "Pizarra 2D del mejor once de la fecha y trofeos Zamora, Pichichi y Golden Boy",
        "categoria": "Premios",
        "icono": "fa-award",
        "color": "#b45309",
        "url": "/premios",
        "keywords": ["premios", "gala", "once ideal", "totw", "tots", "balon de oro", "pichichi", "zamora", "golden boy"]
    },
    {
        "id": "cantera",
        "titulo": "Cantera & Desarrollo de Jugadores",
        "subtitulo": "Seguimiento de entrenamientos, subidas de medias y progresión juvenil",
        "categoria": "Herramienta",
        "icono": "fa-flask-vial",
        "color": "#8b5cf6",
        "url": "/cantera",
        "keywords": ["cantera", "desarrollo", "entrenamiento", "subidas", "progresion", "juveniles", "academia"]
    },
    {
        "id": "simulador",
        "titulo": "Simulador de Partidos (Monte Carlo)",
        "subtitulo": "Predicción probabilística con 500 iteraciones para evaluar cualquier choque",
        "categoria": "Análisis",
        "icono": "fa-brain",
        "color": "#3b82f6",
        "url": "/simulador",
        "keywords": ["simulador", "monte carlo", "simulacion", "prediccion", "probabilidad", "calcular partido"]
    },
    {
        "id": "calculadora-liga",
        "titulo": "Calculadora & Proyector de Desenlace de Liga",
        "subtitulo": "Run-in final, corte matemático de salvación/título y golaverage",
        "categoria": "Análisis",
        "icono": "fa-calculator",
        "color": "#10b981",
        "url": "/calculadora-liga",
        "keywords": ["calculadora", "calculadora liga", "run in", "desenlace", "campeon", "descenso", "matematicas", "puntos"]
    },
    {
        "id": "fair-play",
        "titulo": "Fair Play Financiero & Auditoría Económica",
        "subtitulo": "Control de masas salariales, límites de gasto y ratio de solvencia de clubes",
        "categoria": "Finanzas",
        "icono": "fa-scale-balanced",
        "color": "#059669",
        "url": "/fair-play",
        "keywords": ["fair play", "finanzas", "control economico", "auditoria", "salarios", "presupuestos", "masa salarial"]
    },
    {
        "id": "mercado",
        "titulo": "Trade Machine & Mercado de Fichajes",
        "subtitulo": "Simulador de intercambios, cláusulas de rescisión y viabilidad salarial",
        "categoria": "Mercado",
        "icono": "fa-arrow-right-arrow-left",
        "color": "#ea580c",
        "url": "/mercado",
        "keywords": ["mercado", "trade", "trade machine", "traspasos", "fichajes", "clausulas", "intercambio"]
    },
    {
        "id": "comparador",
        "titulo": "Comparador de Futbolistas (Cara a Cara)",
        "subtitulo": "Gráficos de radar comparativos entre 2 o 3 futbolistas con percentiles",
        "categoria": "Análisis",
        "icono": "fa-code-compare",
        "color": "#e11d48",
        "url": "/comparador",
        "keywords": ["comparador", "cara a cara", "h2h", "radar", "duelo", "comparar jugadores"]
    },
    {
        "id": "palmares",
        "titulo": "Palmarés Histórico de Campeones",
        "subtitulo": "Cuadro de honor con campeones y subcampeones de todas las ediciones",
        "categoria": "Historia",
        "icono": "fa-medal",
        "color": "#d97706",
        "url": "/palmares",
        "keywords": ["palmares", "campeones", "titulos", "vitrina", "ganadores"]
    },
    {
        "id": "ascensos",
        "titulo": "Registro de Ascensos y Descensos",
        "subtitulo": "Histórico de cambios de categoría y finales de play-off",
        "categoria": "Historia",
        "icono": "fa-landmark",
        "color": "#0284c7",
        "url": "/ascensos",
        "keywords": ["ascensos", "descensos", "playoff", "promocion", "subidas"]
    },
    {
        "id": "cargar-resultados",
        "titulo": "Cargar Resultados & Gestor de ZIPs de Jornada",
        "subtitulo": "Importación y exportación de partidos, descarga de foro y reportes oficiales",
        "categoria": "Administración",
        "icono": "fa-upload",
        "color": "#475569",
        "url": "/cargar_resultados",
        "keywords": ["cargar resultados", "zip", "importar zip", "exportar zip", "foro", "descargar resultados"]
    }
]


def _obtener_jugadores_cacheados():
    global _CACHE_JUGADORES, _CACHE_TIMESTAMP
    ahora = time.time()
    if _CACHE_JUGADORES is None or (ahora - _CACHE_TIMESTAMP) > CACHE_TTL_SECONDS:
        try:
            lista = cargar_todos_los_jugadores()
            # Precalcular campos normalizados para búsqueda de alta velocidad
            for j in lista:
                j["_norm_name"] = normalizar_texto(j.get("name_clean") or j.get("name") or "")
                j["_norm_eq"] = normalizar_texto(j.get("equipo") or "")
            _CACHE_JUGADORES = lista
            _CACHE_TIMESTAMP = ahora
        except Exception as e:
            print(f"Error cargando caché de jugadores en spotlight: {e}")
            return _CACHE_JUGADORES or []
    return _CACHE_JUGADORES


def buscar_spotlight(query: str, limite_por_categoria: int = 6, es_admin: bool = False) -> dict:
    """
    Ejecuta una búsqueda omnidireccional rápida para la paleta de comandos Spotlight.
    """
    q_raw = (query or "").strip()
    q = normalizar_texto(q_raw)

    resultados_clubes = []
    resultados_jugadores = []
    resultados_competiciones = []
    resultados_herramientas = []

    # 0. Si la búsqueda está vacía, mostrar sugerencias rápidas destacadas
    if not q:
        sugerencias_ids = ["alineaciones", "scouting", "calendario", "prensa", "convocatoria", "records"]
        sugerencias = [h for h in HERRAMIENTAS_CATALOGO if h["id"] in sugerencias_ids]
        return {
            "status": "ok",
            "query": "",
            "es_vacio": True,
            "total": len(sugerencias),
            "results": {
                "clubes": [],
                "jugadores": [],
                "competiciones": [],
                "herramientas": sugerencias
            }
        }

    # =========================================================================
    # 1. BÚSQUEDA DE CLUBES (Matches por ID o nombre)
    # =========================================================================
    for eq_id, info in equipos_liga.items():
        if eq_id == "lib":
            continue
        nom_club = info.get("nombre", eq_id)
        div = info.get("division", 1)
        norm_id = normalizar_texto(eq_id)
        norm_nom = normalizar_texto(nom_club)

        score = 0
        if q == norm_id:
            score = 100
        elif norm_nom.startswith(q):
            score = 80
        elif q in norm_nom or norm_id.startswith(q):
            score = 60

        if score > 0:
            resultados_clubes.append({
                "id": eq_id,
                "nombre": nom_club,
                "division": div,
                "division_label": "Primera División" if div == 1 else "Segunda División",
                "escudo": f"/static/escudos/{eq_id}.png",
                "color": info.get("color", "#0f172a"),
                "url": f"/equipo/{eq_id}",
                "acciones": [
                    {"label": "Plantilla", "url": f"/equipo/{eq_id}", "icon": "fa-users"},
                    {"label": "Presupuesto", "url": f"/presupuesto/{eq_id}", "icon": "fa-coins"},
                    {"label": "Rendimiento", "url": f"/rendimiento/{eq_id}", "icon": "fa-chart-line"},
                    {"label": "Pizarra", "url": f"/alineaciones/{eq_id}", "icon": "fa-clipboard-user"},
                ],
                "_score": score
            })

    resultados_clubes.sort(key=lambda x: (x["_score"], x["nombre"]), reverse=True)
    resultados_clubes = resultados_clubes[:limite_por_categoria]

    # =========================================================================
    # 2. BÚSQUEDA DE JUGADORES (Por nombre, equipo o posición)
    # =========================================================================
    jugadores_all = _obtener_jugadores_cacheados()
    for j in jugadores_all:
        norm_name = j.get("_norm_name", "")
        norm_eq = j.get("_norm_eq", "")

        score = 0
        if norm_name == q:
            score = 100
        elif norm_name.startswith(q):
            score = 85
        elif f" {q}" in f" {norm_name}":
            score = 75
        elif q in norm_name:
            score = 50

        if score > 0:
            nom_raw = j.get("name", "")
            eq_id = j.get("equipo_id", "rma")
            pos = j.get("pos", "MF")
            st, tk, ps, sh = j.get("st", 1), j.get("tk", 1), j.get("ps", 1), j.get("sh", 1)

            # Resumen de estadísticas clave según rol
            if pos == "GK":
                stat_str = f"St: {st}"
            elif pos == "DF":
                stat_str = f"Tk: {tk} | Ps: {ps}"
            elif pos in ("DM", "MF", "AM"):
                stat_str = f"Ps: {ps} | Tk: {tk} | Sh: {sh}"
            else:
                stat_str = f"Sh: {sh} | Ps: {ps}"

            resultados_jugadores.append({
                "name": nom_raw,
                "name_clean": j.get("name_clean", nom_raw.replace("_", " ")),
                "equipo": j.get("equipo", "Club Visual ESMS"),
                "equipo_id": eq_id,
                "escudo": f"/static/escudos/{eq_id}.png",
                "foto": foto_jugador(nom_raw),
                "pos": pos,
                "age": j.get("age", 24),
                "nat": j.get("nat", "ESP"),
                "stats_resumen": stat_str,
                "potencial": j.get("potencial", 0),
                "url": f"/jugador/{eq_id}/{nom_raw}",
                "_score": score
            })

    resultados_jugadores.sort(key=lambda x: (x["_score"], -x.get("potencial", 0)))
    resultados_jugadores = resultados_jugadores[:limite_por_categoria]

    # =========================================================================
    # 3. BÚSQUEDA DE COMPETICIONES Y JORNADAS (j19, jornada 19, copa, etc.)
    # =========================================================================
    m_jornada = re.search(r"\b(?:j|jornada)\s*(\d+)\b", q)
    if m_jornada:
        num_j = m_jornada.group(1)
        j_key = f"J{num_j}"
        resultados_competiciones.append({
            "titulo": f"Jornada {num_j} — Diario Deportivo Visual ESMS (Primera)",
            "subtitulo": f"Portada, crónicas en 3 actos y declaraciones de la fecha {num_j}",
            "icono": "fa-newspaper",
            "badge": "Prensa 1ª",
            "url": f"/prensa/primera/{j_key}"
        })
        resultados_competiciones.append({
            "titulo": f"Jornada {num_j} — Diario Deportivo Visual ESMS (Segunda)",
            "subtitulo": f"Crónicas y ruedas de prensa de Segunda División ({j_key})",
            "icono": "fa-newspaper",
            "badge": "Prensa 2ª",
            "url": f"/prensa/segunda/{j_key}"
        })
        resultados_competiciones.append({
            "titulo": f"Jornada {num_j} — Carrusel en Vivo (1ª División)",
            "subtitulo": f"Retransmisión minuto a minuto de la Jornada {num_j}",
            "icono": "fa-tower-broadcast",
            "badge": "Carrusel",
            "url": f"/carrusel/primera/{j_key}"
        })
        resultados_competiciones.append({
            "titulo": f"Jornada {num_j} — Carrusel en Vivo (2ª División)",
            "subtitulo": f"Retransmisión de partidos de Segunda División ({j_key})",
            "icono": "fa-tower-broadcast",
            "badge": "Carrusel",
            "url": f"/carrusel/segunda/{j_key}"
        })

    # Detección de copas o ligas por nombre
    competiciones_catalogo = [
        {"clave": "primera", "nombre": "Primera División Visual ESMS", "sub": "Tabla clasificatoria, resultados y estadísticas oficiales", "icono": "fa-trophy", "badge": "Liga 1ª", "url": "/primera", "alias": ["primera", "liga", "1a"]},
        {"clave": "segunda", "nombre": "Segunda División Visual ESMS", "sub": "Clasificación, zona de ascenso directo y play-offs", "icono": "fa-medal", "badge": "Liga 2ª", "url": "/segunda", "alias": ["segunda", "plata", "2a"]},
        {"clave": "coparey", "nombre": "Copa del Rey Visual ESMS", "sub": "Eliminatorias a partido único y cuadro oficial del torneo del KO", "icono": "fa-crown", "badge": "Copa del Rey", "url": "/coparey", "alias": ["copa del rey", "rey", "copa"]},
        {"clave": "supercopa", "nombre": "Supercopa Visual ESMS", "sub": "Duelo entre los campeones de Liga y Copa", "icono": "fa-star", "badge": "Supercopa", "url": "/supercopa", "alias": ["supercopa", "super"]},
        {"clave": "federacion", "nombre": "Copa Federación", "sub": "Torneo de eliminatorias y fases previas", "icono": "fa-shield-halved", "badge": "Federación", "url": "/federacion", "alias": ["federacion", "copa federacion"]},
        {"clave": "regional", "nombre": "Copa Regional", "sub": "Torneo autonómico y fase clasificatoria", "icono": "fa-flag", "badge": "Regional", "url": "/regional", "alias": ["regional", "copa regional"]},
    ]

    for comp in competiciones_catalogo:
        norm_nom = normalizar_texto(comp["nombre"])
        norm_alias = [normalizar_texto(a) for a in comp["alias"]]
        if any(q in a or a in q for a in norm_alias) or q in norm_nom:
            resultados_competiciones.append({
                "titulo": comp["nombre"],
                "subtitulo": comp["sub"],
                "icono": comp["icono"],
                "badge": comp["badge"],
                "url": comp["url"]
            })

    resultados_competiciones = resultados_competiciones[:limite_por_categoria]

    # =========================================================================
    # 4. BÚSQUEDA DE HERRAMIENTAS & MÓDULOS
    # =========================================================================
    for h in HERRAMIENTAS_CATALOGO:
        if not es_admin and (h.get("categoria") == "Administración" or h.get("admin_only")):
            continue
        norm_title = normalizar_texto(h["titulo"])
        norm_sub = normalizar_texto(h["subtitulo"])
        norm_kw = [normalizar_texto(k) for k in h.get("keywords", [])]

        score = 0
        if any(q == k for k in norm_kw):
            score = 90
        elif any(k.startswith(q) for k in norm_kw):
            score = 75
        elif any(q in k for k in norm_kw) or q in norm_title or q in norm_sub:
            score = 60

        if score > 0:
            h_copy = dict(h)
            h_copy["_score"] = score
            resultados_herramientas.append(h_copy)

    resultados_herramientas.sort(key=lambda x: (x["_score"], x["titulo"]), reverse=True)
    resultados_herramientas = resultados_herramientas[:limite_por_categoria]

    total = (
        len(resultados_clubes)
        + len(resultados_jugadores)
        + len(resultados_competiciones)
        + len(resultados_herramientas)
    )

    return {
        "status": "ok",
        "query": q_raw,
        "es_vacio": False,
        "total": total,
        "results": {
            "clubes": resultados_clubes,
            "jugadores": resultados_jugadores,
            "competiciones": resultados_competiciones,
            "herramientas": resultados_herramientas
        }
    }


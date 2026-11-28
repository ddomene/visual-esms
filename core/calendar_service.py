"""
Visual ESMS - SERVICIO DE GESTIÓN DEL CALENDARIO OFICIAL
Permite gestionar la programación de jornadas de Liga y eliminatorias de Copas
por temporada, persistiendo en 'calendario.json' en la raíz de la temporada activa.
"""

from __future__ import annotations
import json
import logging
import calendar
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional
from core.season_service import season_path, get_season_info

logger = logging.getLogger(__name__)

COMPETITION_METADATA: Dict[str, Dict[str, Any]] = {
    "liga": {
        "id": "liga",
        "nombre": "1ª y 2ª División",
        "icono": "/static/trofeos/liga.png",
        "color": "#e11d48",
        "bg_color": "#ffe4e6",
        "tipo": "liga",
        "url": "/competiciones",
        "descripcion_default": "Disputa simultánea de Primera y Segunda División"
    },
    "primera": {
        "id": "primera",
        "nombre": "Primera División",
        "icono": "/static/trofeos/primera.png",
        "color": "#e11d48",
        "bg_color": "#ffe4e6",
        "tipo": "liga",
        "url": "/primera",
        "descripcion_default": "Jornada de Primera División"
    },
    "segunda": {
        "id": "segunda",
        "nombre": "Segunda División",
        "icono": "/static/trofeos/liga.png",
        "color": "#0284c7",
        "bg_color": "#e0f2fe",
        "tipo": "liga",
        "url": "/segunda",
        "descripcion_default": "Jornada de Segunda División"
    },
    "rey": {
        "id": "rey",
        "nombre": "Copa del Rey",
        "icono": "/static/trofeos/rey.png",
        "color": "#d97706",
        "bg_color": "#fef3c7",
        "tipo": "copa",
        "url": "/coparey",
        "descripcion_default": "Eliminatoria a partido único"
    },
    "federacion": {
        "id": "federacion",
        "nombre": "Copa Federación",
        "icono": "/static/trofeos/federacion.png",
        "color": "#0d9488",
        "bg_color": "#ccfbf1",
        "tipo": "copa",
        "url": "/federacion",
        "descripcion_default": "Fase de grupos y eliminatorias"
    },
    "regional": {
        "id": "regional",
        "nombre": "Copa Regional",
        "icono": "/static/trofeos/regional.png",
        "color": "#ea580c",
        "bg_color": "#ffedd5",
        "tipo": "copa",
        "url": "/regional",
        "descripcion_default": "Torneo del KO por eliminatorias"
    },
    "supercopa": {
        "id": "supercopa",
        "nombre": "Supercopa Visual ESMS",
        "icono": "/static/trofeos/supercopa.png",
        "color": "#4f46e5",
        "bg_color": "#e0e7ff",
        "tipo": "copa",
        "url": "/supercopa",
        "descripcion_default": "Duelo directo entre campeones"
    },
    "otro": {
        "id": "otro",
        "nombre": "Evento Especial / Mercado",
        "icono": "/static/trofeos/liga.png",
        "color": "#64748b",
        "bg_color": "#f1f5f9",
        "tipo": "especial",
        "url": "/mercado",
        "descripcion_default": "Ventana de mercado o evento especial"
    }
}


def get_competition_metadata(comp_slug: str, season_id: Optional[str] = None) -> Dict[str, Any]:
    s = (comp_slug or "liga").strip().lower()
    if s in COMPETITION_METADATA:
        return COMPETITION_METADATA[s]
    try:
        from core.competition_service import get_dynamic_calendar_metadata
        dyn = get_dynamic_calendar_metadata(season_id)
        if s in dyn:
            return dyn[s]
    except Exception:
        pass
    return COMPETITION_METADATA["otro"]


def get_all_competition_metadata(season_id: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    merged = dict(COMPETITION_METADATA)
    try:
        from core.competition_service import get_dynamic_calendar_metadata
        merged.update(get_dynamic_calendar_metadata(season_id))
    except Exception:
        pass
    return merged

DIAS_SEMANA_ES = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
DIAS_SEMANA_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
MESES_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"
]
MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]


def _generar_semilla_calendario() -> List[Dict[str, Any]]:
    """Genera una semilla rica y realista de eventos para la temporada actual (T3)."""
    return [
        {
            "id": "evt_t3_j17",
            "fecha": "2026-10-18",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 17",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Finalizado"
        },
        {
            "id": "evt_t3_fed_j7",
            "fecha": "2026-10-22",
            "hora": "20:00",
            "competicion": "federacion",
            "competicion_nombre": "Copa Federación",
            "competicion_tipo": "copa",
            "evento": "Jornada 7",
            "descripcion": "Fase de grupos - Penúltima jornada",
            "icono": "/static/trofeos/federacion.png",
            "color": "#0d9488",
            "bg_color": "#ccfbf1",
            "url": "/federacion",
            "estado": "Finalizado"
        },
        {
            "id": "evt_t3_j18",
            "fecha": "2026-10-25",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 18",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Finalizado"
        },
        {
            "id": "evt_t3_fed_j8",
            "fecha": "2026-10-29",
            "hora": "20:00",
            "competicion": "federacion",
            "competicion_nombre": "Copa Federación",
            "competicion_tipo": "copa",
            "evento": "Jornada 8",
            "descripcion": "Fase de grupos - Cierre de grupos",
            "icono": "/static/trofeos/federacion.png",
            "color": "#0d9488",
            "bg_color": "#ccfbf1",
            "url": "/federacion",
            "estado": "Finalizado"
        },
        {
            "id": "evt_t3_j19",
            "fecha": "2026-11-01",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 19",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Finalizado"
        },
        {
            "id": "evt_t3_j20",
            "fecha": "2026-11-05",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 20",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j21",
            "fecha": "2026-11-08",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 21",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_rey_cuartos",
            "fecha": "2026-11-12",
            "hora": "20:00",
            "competicion": "rey",
            "competicion_nombre": "Copa del Rey",
            "competicion_tipo": "copa",
            "evento": "Cuartos de Final",
            "descripcion": "Eliminatoria a partido único. Turno de Copa del Rey.",
            "icono": "/static/trofeos/rey.png",
            "color": "#d97706",
            "bg_color": "#fef3c7",
            "url": "/coparey",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_fed_cuartos",
            "fecha": "2026-11-12",
            "hora": "20:00",
            "competicion": "federacion",
            "competicion_nombre": "Copa Federación",
            "competicion_tipo": "copa",
            "evento": "Cuartos de Final",
            "descripcion": "Eliminatoria simultánea de Copa Federación.",
            "icono": "/static/trofeos/federacion.png",
            "color": "#0d9488",
            "bg_color": "#ccfbf1",
            "url": "/federacion",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j22",
            "fecha": "2026-11-15",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 22",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j23",
            "fecha": "2026-11-19",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 23",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_reg_octavos",
            "fecha": "2026-11-22",
            "hora": "20:00",
            "competicion": "regional",
            "competicion_nombre": "Copa Regional",
            "competicion_tipo": "copa",
            "evento": "Octavos de Final",
            "descripcion": "Eliminatoria a partido único",
            "icono": "/static/trofeos/regional.png",
            "color": "#ea580c",
            "bg_color": "#ffedd5",
            "url": "/regional",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j24",
            "fecha": "2026-11-26",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 24",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_rey_semis",
            "fecha": "2026-11-29",
            "hora": "20:00",
            "competicion": "rey",
            "competicion_nombre": "Copa del Rey",
            "competicion_tipo": "copa",
            "evento": "Semifinales",
            "descripcion": "Semifinales de Copa del Rey a partido único",
            "icono": "/static/trofeos/rey.png",
            "color": "#d97706",
            "bg_color": "#fef3c7",
            "url": "/coparey",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_fed_semis",
            "fecha": "2026-11-29",
            "hora": "20:00",
            "competicion": "federacion",
            "competicion_nombre": "Copa Federación",
            "competicion_tipo": "copa",
            "evento": "Semifinales",
            "descripcion": "Semifinales simultáneas de Copa Federación",
            "icono": "/static/trofeos/federacion.png",
            "color": "#0d9488",
            "bg_color": "#ccfbf1",
            "url": "/federacion",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j25",
            "fecha": "2026-12-03",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 25",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j26",
            "fecha": "2026-12-06",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 26",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_reg_cuartos",
            "fecha": "2026-12-10",
            "hora": "20:00",
            "competicion": "regional",
            "competicion_nombre": "Copa Regional",
            "competicion_tipo": "copa",
            "evento": "Cuartos de Final",
            "descripcion": "Eliminatoria de Copa Regional",
            "icono": "/static/trofeos/regional.png",
            "color": "#ea580c",
            "bg_color": "#ffedd5",
            "url": "/regional",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j27",
            "fecha": "2026-12-13",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 27",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j28",
            "fecha": "2026-12-17",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 28",
            "descripcion": "Disputa simultánea de Primera y Segunda División",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_rey_final",
            "fecha": "2026-12-20",
            "hora": "20:00",
            "competicion": "rey",
            "competicion_nombre": "Copa del Rey",
            "competicion_tipo": "copa",
            "evento": "Gran Final",
            "descripcion": "Gran Final por el título de Copa del Rey",
            "icono": "/static/trofeos/rey.png",
            "color": "#d97706",
            "bg_color": "#fef3c7",
            "url": "/coparey",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_fed_final",
            "fecha": "2026-12-20",
            "hora": "20:00",
            "competicion": "federacion",
            "competicion_nombre": "Copa Federación",
            "competicion_tipo": "copa",
            "evento": "Gran Final",
            "descripcion": "Gran Final simultánea de Copa Federación",
            "icono": "/static/trofeos/federacion.png",
            "color": "#0d9488",
            "bg_color": "#ccfbf1",
            "url": "/federacion",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j29",
            "fecha": "2027-01-07",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 29",
            "descripcion": "Penúltima jornada de Liga (1ª y 2ª)",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_j30",
            "fecha": "2027-01-10",
            "hora": "20:00",
            "competicion": "liga",
            "competicion_nombre": "1ª y 2ª División",
            "competicion_tipo": "liga",
            "evento": "Jornada 30 (Clausura)",
            "descripcion": "Última jornada oficial de Liga. Se deciden campeones, ascensos y descensos.",
            "icono": "/static/trofeos/liga.png",
            "color": "#e11d48",
            "bg_color": "#ffe4e6",
            "url": "/competiciones",
            "estado": "Planificado"
        },
        {
            "id": "evt_t3_supercopa",
            "fecha": "2027-01-14",
            "hora": "20:00",
            "competicion": "supercopa",
            "competicion_nombre": "Supercopa Visual ESMS",
            "competicion_tipo": "copa",
            "evento": "Gran Final Supercopa",
            "descripcion": "Duelo directo de campeones",
            "icono": "/static/trofeos/supercopa.png",
            "color": "#4f46e5",
            "bg_color": "#e0e7ff",
            "url": "/supercopa",
            "estado": "Planificado"
        }
    ]


class CalendarService:
    """Gestiona la lectura, escritura y lógica del calendario de la temporada."""

    @staticmethod
    def _get_file_path(season_id: Optional[str] = None) -> Path:
        return season_path("calendario.json", season_id)

    @classmethod
    def get_calendar_events(cls, season_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Recupera los eventos del calendario de la temporada. Si no existe, inicializa con la semilla."""
        file_path = cls._get_file_path(season_id)
        if not file_path.exists():
            events = _generar_semilla_calendario()
            cls.save_calendar_events(events, season_id)
            return cls._enriquecer_eventos(events)

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                events = json.load(f)
            if not isinstance(events, list):
                events = []
            return cls._enriquecer_eventos(events)
        except Exception as e:
            logger.error(f"Error al leer calendario.json ({file_path}): {e}")
            return cls._enriquecer_eventos(_generar_semilla_calendario())

    @classmethod
    def save_calendar_events(cls, events: List[Dict[str, Any]], season_id: Optional[str] = None) -> bool:
        """Guarda la lista de eventos en el archivo JSON de la temporada activa."""
        file_path = cls._get_file_path(season_id)
        try:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            # Ordenar por fecha y hora ascendente
            events_sorted = sorted(events, key=lambda x: (x.get("fecha", ""), x.get("hora", "")))
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(events_sorted, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"Error al guardar calendario.json ({file_path}): {e}")
            return False

    @classmethod
    def _enriquecer_eventos(cls, events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Añade metadatos calculados (formato legible, días restantes, etc.) a cada evento."""
        hoy = date.today()
        enriquecidos = []

        # Ordenar por fecha y hora
        eventos_ordenados = sorted(events, key=lambda x: (x.get("fecha", ""), x.get("hora", "")))

        for ev in eventos_ordenados:
            e = dict(ev)
            comp_slug = (e.get("competicion") or "liga").lower()
            meta = get_competition_metadata(comp_slug)

            # Rellenar valores por defecto si no vienen
            if not e.get("competicion_nombre"):
                e["competicion_nombre"] = meta["nombre"]
            if not e.get("icono"):
                e["icono"] = meta["icono"]
            if not e.get("color"):
                e["color"] = meta["color"]
            if not e.get("bg_color"):
                e["bg_color"] = meta["bg_color"]
            if not e.get("url"):
                e["url"] = meta["url"]
            if not e.get("competicion_tipo"):
                e["competicion_tipo"] = meta["tipo"]
            if not e.get("estado"):
                e["estado"] = "Planificado"

            # Parsear fecha
            f_str = e.get("fecha", "")
            try:
                f_date = datetime.strptime(f_str, "%Y-%m-%d").date()
                dias_dif = (f_date - hoy).days
                e["dias_restantes"] = dias_dif
                e["es_hoy"] = (dias_dif == 0)
                e["es_pasado"] = (dias_dif < 0)
                e["es_futuro"] = (dias_dif > 0)

                # Formatos en español
                dia_semana = DIAS_SEMANA_ES[f_date.weekday()]
                dia_semana_corto = DIAS_SEMANA_CORTOS[f_date.weekday()]
                mes_nombre = MESES_ES[f_date.month - 1]
                mes_corto = MESES_CORTOS[f_date.month - 1]

                e["fecha_texto"] = f"{dia_semana}, {f_date.day} de {mes_nombre} de {f_date.year}"
                e["fecha_corta"] = f"{dia_semana_corto} {f_date.day:02d} {mes_corto}"
                e["dia_numero"] = f_date.day
                e["mes_numero"] = f_date.month
                e["anio_numero"] = f_date.year
                e["mes_nombre"] = mes_nombre

                if dias_dif == 0:
                    e["countdown_texto"] = "¡Hoy!"
                    e["countdown_class"] = "tag-today"
                elif dias_dif == 1:
                    e["countdown_texto"] = "Mañana"
                    e["countdown_class"] = "tag-tomorrow"
                elif dias_dif > 1:
                    e["countdown_texto"] = f"En {dias_dif} días"
                    e["countdown_class"] = "tag-future"
                elif dias_dif == -1:
                    e["countdown_texto"] = "Ayer"
                    e["countdown_class"] = "tag-past"
                else:
                    e["countdown_texto"] = f"Hace {-dias_dif} días"
                    e["countdown_class"] = "tag-past"
            except Exception:
                e["fecha_texto"] = f_str
                e["fecha_corta"] = f_str
                e["dias_restantes"] = 999
                e["countdown_texto"] = ""
                e["countdown_class"] = ""
                e["dia_numero"] = 1
                e["mes_numero"] = 1
                e["anio_numero"] = 2026
                e["mes_nombre"] = ""

            enriquecidos.append(e)

        return enriquecidos

    @classmethod
    def get_upcoming_events(cls, limit: int = 4, season_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Retorna los siguientes `limit` eventos planificados o futuros.
        Si no hay suficientes futuros, toma los más cercanos a hoy.
        """
        events = cls.get_calendar_events(season_id)
        if not events:
            return []

        hoy = date.today()
        # Separar futuros/hoy de pasados
        futuros = [e for e in events if not e.get("es_pasado", False)]
        pasados = [e for e in events if e.get("es_pasado", False)]

        # Ordenar futuros cronológicamente
        futuros.sort(key=lambda x: (x.get("fecha", ""), x.get("hora", "")))

        if len(futuros) >= limit:
            return futuros[:limit]

        # Si hay menos de limit futuros, complementar con los últimos pasados más recientes
        pasados.sort(key=lambda x: (x.get("fecha", ""), x.get("hora", "")), reverse=True)
        res = list(futuros)
        for p in pasados:
            if len(res) >= limit:
                break
            res.append(p)

        # Devolver ordenados por fecha
        return sorted(res, key=lambda x: (x.get("fecha", ""), x.get("hora", "")))

    @classmethod
    def get_events_grouped_by_month(cls, season_id: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
        """Agrupa los eventos por clave 'YYYY-MM'."""
        events = cls.get_calendar_events(season_id)
        grupos: Dict[str, List[Dict[str, Any]]] = {}
        for ev in events:
            f_str = ev.get("fecha", "")
            if len(f_str) >= 7:
                clave = f_str[:7]
            else:
                clave = "2026-11"
            grupos.setdefault(clave, []).append(ev)
        return grupos

    @classmethod
    def get_events_grouped_by_date(cls, season_id: Optional[str] = None) -> Dict[str, List[Dict[str, Any]]]:
        """Agrupa los eventos por fecha exacta 'YYYY-MM-DD' para pintar las celdas del calendario."""
        events = cls.get_calendar_events(season_id)
        grupos: Dict[str, List[Dict[str, Any]]] = {}
        for ev in events:
            f_str = ev.get("fecha", "")
            grupos.setdefault(f_str, []).append(ev)
        return grupos

    @classmethod
    def add_event(cls, data: Dict[str, Any], season_id: Optional[str] = None) -> Dict[str, Any]:
        """Añade un nuevo evento al calendario."""
        events = cls.get_calendar_events(season_id)

        # Sanitizar ID
        raw_id = (data.get("id") or "").strip()
        f_str = (data.get("fecha") or datetime.now().strftime("%Y-%m-%d")).strip()
        comp = (data.get("competicion") or "liga").strip().lower()
        evt_name = (data.get("evento") or "Jornada").strip()

        if not raw_id:
            slug_evt = "".join(c for c in evt_name.lower() if c.isalnum() or c == "_")[:12]
            raw_id = f"evt_{f_str.replace('-', '')}_{comp}_{slug_evt}"

        # Evitar duplicados de ID
        ids_existentes = {e["id"] for e in events if "id" in e}
        final_id = raw_id
        counter = 1
        while final_id in ids_existentes:
            final_id = f"{raw_id}_{counter}"
            counter += 1

        meta = get_competition_metadata(comp, season_id)

        nuevo = {
            "id": final_id,
            "fecha": f_str,
            "hora": (data.get("hora") or "20:00").strip(),
            "competicion": comp,
            "competicion_nombre": data.get("competicion_nombre") or meta["nombre"],
            "competicion_tipo": meta["tipo"],
            "evento": evt_name,
            "descripcion": (data.get("descripcion") or meta["descripcion_default"]).strip(),
            "icono": meta["icono"],
            "color": meta["color"],
            "bg_color": meta["bg_color"],
            "url": meta["url"],
            "estado": (data.get("estado") or "Planificado").strip()
        }

        # Guardar sin metadatos volátiles
        raw_events = [
            {
                "id": e["id"],
                "fecha": e["fecha"],
                "hora": e.get("hora", "20:00"),
                "competicion": e.get("competicion", "liga"),
                "competicion_nombre": e.get("competicion_nombre", ""),
                "competicion_tipo": e.get("competicion_tipo", "liga"),
                "evento": e.get("evento", ""),
                "descripcion": e.get("descripcion", ""),
                "icono": e.get("icono", ""),
                "color": e.get("color", ""),
                "bg_color": e.get("bg_color", ""),
                "url": e.get("url", ""),
                "estado": e.get("estado", "Planificado")
            }
            for e in events
        ]
        raw_events.append(nuevo)
        cls.save_calendar_events(raw_events, season_id)
        return nuevo

    @classmethod
    def update_event(cls, event_id: str, data: Dict[str, Any], season_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Actualiza un evento existente en el calendario."""
        events = cls.get_calendar_events(season_id)
        encontrado = False
        updated = None

        raw_events = []
        for ev in events:
            if ev.get("id") == event_id:
                encontrado = True
                comp = (data.get("competicion") or ev.get("competicion") or "liga").strip().lower()
                meta = get_competition_metadata(comp, season_id)

                ev_mod = {
                    "id": event_id,
                    "fecha": (data.get("fecha") or ev.get("fecha")).strip(),
                    "hora": (data.get("hora") or ev.get("hora", "20:00")).strip(),
                    "competicion": comp,
                    "competicion_nombre": data.get("competicion_nombre") or meta["nombre"],
                    "competicion_tipo": meta["tipo"],
                    "evento": (data.get("evento") or ev.get("evento", "")).strip(),
                    "descripcion": (data.get("descripcion") or ev.get("descripcion", "")).strip(),
                    "icono": meta["icono"],
                    "color": meta["color"],
                    "bg_color": meta["bg_color"],
                    "url": meta["url"],
                    "estado": (data.get("estado") or ev.get("estado", "Planificado")).strip()
                }
                raw_events.append(ev_mod)
                updated = ev_mod
            else:
                raw_events.append({
                    "id": ev["id"],
                    "fecha": ev["fecha"],
                    "hora": ev.get("hora", "20:00"),
                    "competicion": ev.get("competicion", "liga"),
                    "competicion_nombre": ev.get("competicion_nombre", ""),
                    "competicion_tipo": ev.get("competicion_tipo", "liga"),
                    "evento": ev.get("evento", ""),
                    "descripcion": ev.get("descripcion", ""),
                    "icono": ev.get("icono", ""),
                    "color": ev.get("color", ""),
                    "bg_color": ev.get("bg_color", ""),
                    "url": ev.get("url", ""),
                    "estado": ev.get("estado", "Planificado")
                })

        if encontrado:
            cls.save_calendar_events(raw_events, season_id)
            return updated
        return None

    @classmethod
    def delete_event(cls, event_id: str, season_id: Optional[str] = None) -> bool:
        """Elimina un evento por ID."""
        events = cls.get_calendar_events(season_id)
        inicial_len = len(events)
        raw_events = [
            {
                "id": ev["id"],
                "fecha": ev["fecha"],
                "hora": ev.get("hora", "20:00"),
                "competicion": ev.get("competicion", "liga"),
                "competicion_nombre": ev.get("competicion_nombre", ""),
                "competicion_tipo": ev.get("competicion_tipo", "liga"),
                "evento": ev.get("evento", ""),
                "descripcion": ev.get("descripcion", ""),
                "icono": ev.get("icono", ""),
                "color": ev.get("color", ""),
                "bg_color": ev.get("bg_color", ""),
                "url": ev.get("url", ""),
                "estado": ev.get("estado", "Planificado")
            }
            for ev in events if ev.get("id") != event_id
        ]
        if len(raw_events) < inicial_len:
            cls.save_calendar_events(raw_events, season_id)
            return True
        return False

    @classmethod
    def generate_bulk_league(
        cls,
        start_jornada: int,
        end_jornada: int,
        start_date_str: str,
        interval_days: int = 7,
        season_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Genera de forma masiva jornadas de Liga (1ª y 2ª simultáneas) separadas por un intervalo de días."""
        from datetime import timedelta
        base_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
        nuevos = []

        curr_date = base_date
        for j in range(start_jornada, end_jornada + 1):
            f_str = curr_date.strftime("%Y-%m-%d")
            data = {
                "id": f"evt_bulk_liga_j{j}_{f_str.replace('-', '')}",
                "fecha": f_str,
                "hora": "20:00",
                "competicion": "liga",
                "evento": f"Jornada {j}",
                "descripcion": "Disputa simultánea de Primera y Segunda División",
                "estado": "Planificado"
            }
            cls.add_event(data, season_id)
            nuevos.append(data)
            curr_date += timedelta(days=interval_days)

        return nuevos

    @classmethod
    def build_month_calendar(cls, year: int, month: int, season_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Construye la matriz de días para el mes solicitado, enriqueciendo cada día
        con los eventos que coincidan en esa fecha (YYYY-MM-DD).
        """
        calendar.setfirstweekday(calendar.MONDAY)
        hoy = date.today()
        hoy_str = hoy.strftime("%Y-%m-%d")
        events = cls.get_calendar_events(season_id)

        # Agrupar eventos por fecha
        eventos_por_fecha: Dict[str, List[Dict[str, Any]]] = {}
        for ev in events:
            f_str = ev.get("fecha", "")
            eventos_por_fecha.setdefault(f_str, []).append(ev)

        # Mes anterior y siguiente
        if month == 1:
            prev_year = year - 1
            prev_month = 12
        else:
            prev_year = year
            prev_month = month - 1

        if month == 12:
            next_year = year + 1
            next_month = 1
        else:
            next_year = year
            next_month = month + 1

        # Matriz del mes
        matriz = calendar.monthcalendar(year, month)
        dias_mes_anterior = calendar.monthrange(prev_year, prev_month)[1]

        semanas = []
        total_eventos_mes = 0

        # Rastrear día relativo para relleno
        offset_siguiente = 1
        for num_sem, semana in enumerate(matriz):
            dias_semana = []
            for idx, d in enumerate(semana):
                if d == 0:
                    # Día de otro mes
                    es_anterior = (num_sem == 0)
                    if es_anterior:
                        ceros_inicio = semana.count(0)
                        dia_num = dias_mes_anterior - (ceros_inicio - idx - 1)
                        f_pad = f"{prev_year:04d}-{prev_month:02d}-{dia_num:02d}"
                    else:
                        dia_num = offset_siguiente
                        offset_siguiente += 1
                        f_pad = f"{next_year:04d}-{next_month:02d}-{dia_num:02d}"

                    evs_pad = eventos_por_fecha.get(f_pad, [])
                    dias_semana.append({
                        "dia": dia_num,
                        "fecha": f_pad,
                        "en_mes": False,
                        "es_hoy": (f_pad == hoy_str),
                        "eventos": evs_pad,
                        "tiene_eventos": len(evs_pad) > 0
                    })
                else:
                    date_str = f"{year:04d}-{month:02d}-{d:02d}"
                    evs_dia = eventos_por_fecha.get(date_str, [])
                    if len(evs_dia) > 0:
                        total_eventos_mes += len(evs_dia)
                    dias_semana.append({
                        "dia": d,
                        "fecha": date_str,
                        "en_mes": True,
                        "es_hoy": (date_str == hoy_str),
                        "eventos": evs_dia,
                        "tiene_eventos": len(evs_dia) > 0
                    })
            semanas.append(dias_semana)

        # Conteo de eventos por mes
        conteo_por_mes: Dict[str, int] = {}
        for ev in events:
            f_str = ev.get("fecha", "")
            if len(f_str) >= 7:
                ym = f_str[:7]
                conteo_por_mes[ym] = conteo_por_mes.get(ym, 0) + 1

        # Meses de la temporada (Agosto 2026 - Julio 2027)
        base_season_year = year if month >= 8 else year - 1
        secuencia_meses = [
            (base_season_year, 8),
            (base_season_year, 9),
            (base_season_year, 10),
            (base_season_year, 11),
            (base_season_year, 12),
            (base_season_year + 1, 1),
            (base_season_year + 1, 2),
            (base_season_year + 1, 3),
            (base_season_year + 1, 4),
            (base_season_year + 1, 5),
            (base_season_year + 1, 6),
            (base_season_year + 1, 7)
        ]

        meses_nav = []
        for y_item, m_item in secuencia_meses:
            ym_key = f"{y_item:04d}-{m_item:02d}"
            meses_nav.append({
                "year": y_item,
                "month": m_item,
                "nombre": MESES_ES[m_item - 1],
                "nombre_corto": MESES_CORTOS[m_item - 1],
                "etiqueta": f"{MESES_CORTOS[m_item - 1]} {y_item}",
                "is_current": (y_item == hoy.year and m_item == hoy.month),
                "is_selected": (y_item == year and m_item == month),
                "eventos_count": conteo_por_mes.get(ym_key, 0)
            })

        return {
            "year": year,
            "month": month,
            "nombre_mes": MESES_ES[month - 1],
            "nombre_mes_corto": MESES_CORTOS[month - 1],
            "titulo_mes": f"{MESES_ES[month - 1]} {year}",
            "semanas": semanas,
            "total_eventos_mes": total_eventos_mes,
            "prev_month": {
                "year": prev_year,
                "month": prev_month,
                "nombre": MESES_ES[prev_month - 1]
            },
            "next_month": {
                "year": next_year,
                "month": next_month,
                "nombre": MESES_ES[next_month - 1]
            },
            "meses_nav": meses_nav,
            "hoy": {
                "year": hoy.year,
                "month": hoy.month,
                "day": hoy.day,
                "fecha": hoy_str
            }
        }


# ========================================================================
# ⚽ SERVICIO DE COMPLETAR CALENDARIO DESDE GESLIGA
# ========================================================================

from html.parser import HTMLParser


class _GesligaHTMLParser(HTMLParser):
    """Parser HTML nativo (sin dependencias externas) para calendarios de Gesliga."""

    def __init__(self):
        super().__init__()
        self.calendario: dict[int, list[dict]] = {}
        self.current_j_num = None
        self.in_div_jornada = False
        self.div_depth = 0
        self.current_tr = False
        self.current_td_class = None
        self.current_local = None
        self.current_visitante = None
        self.cell_text = []

    def handle_starttag(self, tag, attrs):
        attrs_dict = {k.lower(): v for k, v in attrs if v is not None}

        # Detectar ancla de jornada <a name="J1">...
        if tag == "a" and "name" in attrs_dict:
            import re
            m = re.match(r"^J(\d+)$", attrs_dict["name"], re.IGNORECASE)
            if m:
                self.current_j_num = int(m.group(1))

        if tag == "div":
            cls = attrs_dict.get("class", "")
            if "divjornada" in cls.lower():
                self.in_div_jornada = True
                self.div_depth = 1
                if self.current_j_num and self.current_j_num not in self.calendario:
                    self.calendario[self.current_j_num] = []
            elif self.in_div_jornada:
                self.div_depth += 1

        if self.in_div_jornada:
            if tag == "tr":
                self.current_tr = True
                self.current_local = None
                self.current_visitante = None
            elif tag == "td" and self.current_tr:
                cls = attrs_dict.get("class", "")
                if "competidorlocal" in cls.lower():
                    self.current_td_class = "local"
                    self.cell_text = []
                elif "competidorvisitante" in cls.lower():
                    self.current_td_class = "visitante"
                    self.cell_text = []
                else:
                    self.current_td_class = None

    def handle_data(self, data):
        if self.current_td_class:
            self.cell_text.append(data)

    def handle_endtag(self, tag):
        if self.in_div_jornada:
            if tag == "td":
                txt = "".join(self.cell_text).strip()
                if self.current_td_class == "local":
                    self.current_local = txt
                elif self.current_td_class == "visitante":
                    self.current_visitante = txt
                self.current_td_class = None
                self.cell_text = []
            elif tag == "tr":
                if self.current_local and self.current_visitante and self.current_j_num:
                    from core.constants import nombre_a_abreviatura, EQUIPOS
                    cod_loc = nombre_a_abreviatura(self.current_local)
                    cod_vis = nombre_a_abreviatura(self.current_visitante)
                    nom_loc = EQUIPOS.get(cod_loc, self.current_local) if cod_loc else self.current_local
                    nom_vis = EQUIPOS.get(cod_vis, self.current_visitante) if cod_vis else self.current_visitante
                    self.calendario.setdefault(self.current_j_num, []).append({
                        "local": nom_loc,
                        "visitante": nom_vis,
                        "cod_local": cod_loc or "",
                        "cod_vis": cod_vis or "",
                        "escudo_local": f"{cod_loc}.png" if cod_loc else "default.png",
                        "escudo_vis": f"{cod_vis}.png" if cod_vis else "default.png",
                        "valido": bool(cod_loc and cod_vis),
                    })
                self.current_tr = False
            elif tag == "div":
                self.div_depth -= 1
                if self.div_depth <= 0:
                    self.in_div_jornada = False


class GesligaCalendarService:
    DEFAULT_URLS = {
        "Primera": "",
        "Segunda": "",
    }

    @classmethod
    def get_default_urls(cls) -> dict[str, str]:
        try:
            from core.forum_service import get_gesliga_urls
            urls = get_gesliga_urls()
            return {
                "Primera": urls.get("Primera", ""),
                "Segunda": urls.get("Segunda", ""),
            }
        except Exception:
            return dict(cls.DEFAULT_URLS)

    @staticmethod
    def descargar_calendario_gesliga(url: str) -> dict[int, list[dict]]:
        """
        Descarga y parsea el calendario completo de Gesliga desde una URL dada.
        Devuelve un diccionario {numero_jornada: [partido1, partido2, ...]}.
        Utiliza el parser nativo estándar con fallback a BeautifulSoup si estuviera instalado.
        """
        import urllib.request
        import re
        from core.security_utils import safe_read_http_response, validate_public_http_url

        url = validate_public_http_url(url.strip())

        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
        )

        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = safe_read_http_response(resp, max_bytes=5 * 1024 * 1024).decode("utf-8", errors="ignore")
        except Exception as e:
            logger.error(f"Error descargando calendario de Gesliga: {e}")
            raise RuntimeError(f"No se pudo conectar a Gesliga: {e}")

        # 1. Intentar con BeautifulSoup si está disponible en el entorno
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            divs_jornada = soup.find_all("div", class_="divJornada")
            if divs_jornada:
                from core.constants import nombre_a_abreviatura, EQUIPOS
                calendario: dict[int, list[dict]] = {}

                for idx, div_j in enumerate(divs_jornada, start=1):
                    a_anchor = div_j.find_previous("a", attrs={"name": re.compile(r"^J\d+$", re.IGNORECASE)})
                    if a_anchor and a_anchor.get("name"):
                        m_num = re.search(r"\d+", a_anchor["name"])
                        j_num = int(m_num.group(0)) if m_num else idx
                    else:
                        j_num = idx

                    partidos = []
                    for tr in div_j.find_all("tr"):
                        td_loc = tr.find(class_=re.compile(r"CompetidorLocal", re.IGNORECASE))
                        td_vis = tr.find(class_=re.compile(r"CompetidorVisitante", re.IGNORECASE))
                        if not td_loc or not td_vis:
                            continue

                        raw_loc = td_loc.get_text(strip=True)
                        raw_vis = td_vis.get_text(strip=True)
                        if not raw_loc or not raw_vis:
                            continue

                        cod_loc = nombre_a_abreviatura(raw_loc)
                        cod_vis = nombre_a_abreviatura(raw_vis)

                        nom_loc = EQUIPOS.get(cod_loc, raw_loc) if cod_loc else raw_loc
                        nom_vis = EQUIPOS.get(cod_vis, raw_vis) if cod_vis else raw_vis

                        partidos.append({
                            "local": nom_loc,
                            "visitante": nom_vis,
                            "cod_local": cod_loc or "",
                            "cod_vis": cod_vis or "",
                            "escudo_local": f"{cod_loc}.png" if cod_loc else "default.png",
                            "escudo_vis": f"{cod_vis}.png" if cod_vis else "default.png",
                            "valido": bool(cod_loc and cod_vis),
                        })

                    if partidos:
                        calendario[j_num] = partidos

                if calendario:
                    return calendario
        except ImportError:
            pass
        except Exception as e:
            logger.warning(f"Aviso en parser BeautifulSoup, usando fallback nativo: {e}")

        # 2. Parser nativo HTMLParser (funciona siempre sin necesidad de paquetes externos)
        parser = _GesligaHTMLParser()
        parser.feed(html)
        if not parser.calendario:
            raise ValueError("No se encontraron jornadas en la página de Gesliga proporcionada.")

        return parser.calendario

    @staticmethod
    def guardar_calendario_jornadas(
        competicion: str,
        partidos_por_jornada: dict[int, list[dict]],
        j_inicio: int,
        j_fin: int,
        sobrescribir_jugadas: bool = False
    ) -> dict:
        """
        Escribe los archivos J{num}.txt en competiciones/{Primera|Segunda}/J{num}/J{num}.txt
        respetando las jornadas ya disputadas (salvo que se indique sobrescribir).
        """
        import re
        from core.season_service import season_path

        comp_folder = "Primera" if "primera" in competicion.lower() else "Segunda"
        j_inicio = max(1, int(j_inicio))
        j_fin = min(30, int(j_fin))
        if j_inicio > j_fin:
            raise ValueError("La jornada de inicio no puede ser mayor que la jornada de fin.")

        creadas = []
        omitidas = []

        for num_j in range(j_inicio, j_fin + 1):
            matches = partidos_por_jornada.get(num_j) or partidos_por_jornada.get(str(num_j))
            if not matches:
                continue

            dir_j = season_path(f"competiciones/{comp_folder}/J{num_j}")
            fichero_j = dir_j / f"J{num_j}.txt"

            if dir_j.exists() and not sobrescribir_jugadas:
                # Comprobar si ya está jugada con marcadores
                ya_jugada = False
                if fichero_j.exists():
                    txt_existente = fichero_j.read_text(encoding="utf-8", errors="ignore")
                    if re.search(r"\d+\s*-\s*\d+", txt_existente):
                        ya_jugada = True

                # O si existen reportes individuales de partidos jugados
                txt_files = list(dir_j.glob("*.txt"))
                if len(txt_files) > 1:
                    ya_jugada = True

                if ya_jugada:
                    omitidas.append({
                        "jornada": num_j,
                        "motivo": f"Jornada {num_j} ya disputada con resultados (protegida de sobreescritura)"
                    })
                    continue

            dir_j.mkdir(parents=True, exist_ok=True)
            sep = "-" * 92
            lineas = []
            for m in matches:
                lineas.append(sep)
                lineas.append(f"{m['local']} - {m['visitante']}")
            lineas.append(sep)
            lineas.append("")

            fichero_j.write_text("\n".join(lineas), encoding="utf-8")
            creadas.append(num_j)

        # Invalidar cachés en memoria
        try:
            import app
            if hasattr(app, "_CACHE_JORNADAS_LIGA"):
                app._CACHE_JORNADAS_LIGA.clear()
            if hasattr(app, "_CACHE_CLASIFICACION_JORNADAS"):
                app._CACHE_CLASIFICACION_JORNADAS.clear()
        except Exception:
            pass

        try:
            from core.league_service import _CACHE_CLASIFICACION_JORNADAS
            _CACHE_CLASIFICACION_JORNADAS.clear()
        except Exception:
            pass

        return {
            "success": True,
            "competicion": comp_folder,
            "creadas": creadas,
            "omitidas": omitidas,
            "total_creadas": len(creadas),
            "total_omitidas": len(omitidas),
        }


def obtener_hoja_ruta_equipo(equipo_id: str) -> dict | None:
    """
    Obtiene la hoja de ruta restante (Run-In Fixtures) y el próximo compromiso
    para un equipo específico, integrando los partidos restantes de Liga (hasta J30)
    y los compromisos oficiales de Copas (Copa del Rey, Copa Regional, Copa Federación, etc.)
    ordenados e intercalados cronológicamente según el calendario oficial.
    Calcula el semáforo de dificultad (Verde / Amarillo / Rojo) según la posición
    del rival en la clasificación acumulada.
    """
    import re
    from core.constants import equipos_liga
    from core.parser.parser_ronda import ParserRonda
    from core.league_service import calcular_clasificacion_desde_jornadas
    from core.press_service import ESTADIOS_LFV
    from core.cup_draw_service import CONFIG_COPAS, obtener_estado_ronda

    info_eq = equipos_liga.get(equipo_id)
    if not info_eq:
        return None

    div = info_eq.get("division", 1)
    comp_folder = "Primera" if div == 1 else "Segunda"
    comp_slug = comp_folder.lower()

    # 1. Determinar última jornada disputada de Liga con crónicas o resultados
    ultima_j = 0
    for j in range(1, 31):
        dir_j = season_path(f"competiciones/{comp_folder}/J{j}")
        if not dir_j.exists():
            break
        txts = [f for f in dir_j.glob("*.txt") if f.name != f"J{j}.txt"]
        if txts or any(f.suffix == ".html" for f in dir_j.iterdir()):
            ultima_j = j
        else:
            break

    # 2. Clasificación acumulada actual (Primera y Segunda)
    tabla_1 = calcular_clasificacion_desde_jornadas(1, ["competiciones/Primera"], max(1, ultima_j)) or []
    tabla_2 = calcular_clasificacion_desde_jornadas(2, ["competiciones/Segunda"], max(1, ultima_j)) or []
    stats = {t["id"]: t for t in tabla_1}
    stats.update({t["id"]: t for t in tabla_2})

    # 3. Cargar eventos del calendario y semilla para fechas oficiales
    events = CalendarService.get_calendar_events()
    semilla = CalendarService._enriquecer_eventos(_generar_semilla_calendario())

    def _buscar_fecha_liga(jornada_num: int):
        for ev in events:
            c = (ev.get("competicion") or "").lower()
            if c in ("liga", "primera", "segunda"):
                ev_nom = ev.get("evento", "")
                if re.search(r"\b(?:j|jornada)\s*" + str(jornada_num) + r"\b", ev_nom, re.IGNORECASE):
                    return ev
        for ev in semilla:
            c = (ev.get("competicion") or "").lower()
            if c in ("liga", "primera", "segunda"):
                ev_nom = ev.get("evento", "")
                if re.search(r"\b(?:j|jornada)\s*" + str(jornada_num) + r"\b", ev_nom, re.IGNORECASE):
                    return ev
        return None

    pr = ParserRonda(equipos_liga)
    partidos_liga = []

    # 4. Parsear las jornadas restantes de Liga (ej. J20 a J30)
    for j in range(ultima_j + 1, 31):
        dir_j = season_path(f"competiciones/{comp_folder}/J{j}")
        if not dir_j.exists():
            continue
        try:
            ronda = pr.parsear(dir_j)
            if not ronda or not ronda.partidos:
                continue

            m = next(
                (p for p in ronda.partidos if getattr(p.local, "codigo", "") == equipo_id or getattr(p.visitante, "codigo", "") == equipo_id),
                None
            )
            if not m:
                continue

            es_local = (getattr(m.local, "codigo", "") == equipo_id)
            rival_cod = getattr(m.visitante, "codigo", "") if es_local else getattr(m.local, "codigo", "")
            rival_nom = m.visitante.nombre if es_local else m.local.nombre
            t_rival = stats.get(rival_cod, {})
            pos_rival = t_rival.get("puesto", 99)
            pts_rival = t_rival.get("pts", 0)

            sede_cod = equipo_id if es_local else rival_cod
            estadio = ESTADIOS_LFV.get(sede_cod, f"Estadio de {m.local.nombre}")

            # Fecha del calendario oficial
            ev_l = _buscar_fecha_liga(j)
            fecha_iso = ev_l.get("fecha", "") if ev_l else ""
            fecha_corta = ev_l.get("fecha_corta", "") if ev_l else ""
            fecha_texto = ev_l.get("fecha_texto", "") if ev_l else ""
            hora = ev_l.get("hora", "21:00") if ev_l else "21:00"
            dias_rest = ev_l.get("dias_restantes", 0) if ev_l else 0

            # Semáforo de dificultad según posición del rival
            if pos_rival <= 4:
                dif = "alta"
                dif_badge = "Top 4"
                dif_color = "#ef4444"
                dif_icono = "fa-fire"
                dif_class = "diff-hard"
            elif pos_rival <= 10:
                dif = "media"
                dif_badge = "Zona Media"
                dif_color = "#eab308"
                dif_icono = "fa-circle-half-stroke"
                dif_class = "diff-medium"
            else:
                dif = "baja"
                dif_badge = "Tabla Baja"
                dif_color = "#22c55e"
                dif_icono = "fa-shield-halved"
                dif_class = "diff-easy"

            partidos_liga.append({
                "tipo": "liga",
                "jornada": j,
                "competicion_slug": comp_slug,
                "competicion_nombre": "Primera División" if div == 1 else "Segunda División",
                "competicion_icono": "/static/trofeos/liga.png",
                "competicion_badge": f"J{j}",
                "competicion_color": "#e11d48" if div == 1 else "#0284c7",
                "competicion_bg": "#ffe4e6" if div == 1 else "#e0f2fe",
                "ronda_clave": f"J{j}",
                "ronda_titulo": f"Jornada {j}",
                "fecha": fecha_iso,
                "fecha_corta": fecha_corta,
                "fecha_texto": fecha_texto,
                "hora": hora,
                "dias_restantes": dias_rest,
                "es_local": es_local,
                "sede_texto": "En Casa" if es_local else "A Domicilio",
                "sede_tag": "CASA" if es_local else "FUERA",
                "rival_id": rival_cod,
                "rival_nombre": rival_nom,
                "rival_escudo": f"/static/escudos/{rival_cod}.png",
                "rival_posicion": pos_rival,
                "rival_puntos": pts_rival,
                "estadio": estadio,
                "dificultad": dif,
                "dificultad_badge": dif_badge,
                "dificultad_color": dif_color,
                "dificultad_icono": dif_icono,
                "dificultad_class": dif_class,
                "url_simulador": f"/simulador?comp={comp_slug}&local={equipo_id if es_local else rival_cod}&visitante={rival_cod if es_local else equipo_id}",
                "url_h2h": f"/comparador?eq1={equipo_id}&eq2={rival_cod}",
                "url_competicion": f"/{comp_slug}",
            })
        except Exception as e:
            logger.warning(f"Error procesando J{j} para {equipo_id}: {e}")

    # 5. Descubrir compromisos de Copas programados o predefinidos
    partidos_copa = []

    # 5.1 Rondas con partidos ya programados
    for c_slug, c_cfg in CONFIG_COPAS.items():
        for r_nom in c_cfg["rondas"]:
            dir_r = season_path(f"{c_cfg['carpeta']}/{r_nom}")
            if not dir_r.exists():
                continue

            st = obtener_estado_ronda(c_slug, r_nom)
            if st["estado"] != "programada":
                continue

            r_obj = pr.parsear(dir_r)
            if not r_obj or not r_obj.partidos:
                continue

            for m in r_obj.partidos:
                c_loc = getattr(m.local, "codigo", "")
                c_vis = getattr(m.visitante, "codigo", "")
                if c_loc != equipo_id and c_vis != equipo_id:
                    continue

                es_loc_copa = (c_loc == equipo_id)
                riv_c = c_vis if es_loc_copa else c_loc
                riv_n = m.visitante.nombre if es_loc_copa else m.local.nombre

                # Buscar fecha en calendario
                ev_c = None
                for ev in events:
                    if ev.get("competicion") == c_slug and r_nom.lower() in ev.get("evento", "").lower():
                        ev_c = ev
                        break
                if not ev_c:
                    for ev in semilla:
                        if ev.get("competicion") == c_slug and r_nom.lower() in ev.get("evento", "").lower():
                            ev_c = ev
                            break

                f_iso = ev_c.get("fecha", "2026-11-11") if ev_c else "2026-11-11"
                f_cor = ev_c.get("fecha_corta", "Mié 11 Nov") if ev_c else "Mié 11 Nov"
                f_txt = ev_c.get("fecha_texto", "") if ev_c else ""
                h_copa = ev_c.get("hora", "21:00") if ev_c else "21:00"
                d_copa = ev_c.get("dias_restantes", 0) if ev_c else 0

                t_riv = stats.get(riv_c, {})
                pos_riv = t_riv.get("puesto")
                pts_riv = t_riv.get("pts", 0)

                # Dificultad para copa
                info_riv = equipos_liga.get(riv_c, {})
                div_riv = info_riv.get("division", 1)
                if div == 1 and div_riv == 2:
                    c_dif = "media" if (pos_riv and pos_riv <= 3) else "baja"
                    c_badge = "Zona Alta 2ª" if c_dif == "media" else "Segunda Div."
                elif pos_riv and pos_riv <= 4:
                    c_dif = "alta"
                    c_badge = "Top 4"
                elif pos_riv and pos_riv <= 10:
                    c_dif = "media"
                    c_badge = "Zona Media"
                else:
                    c_dif = "baja"
                    c_badge = "Tabla Baja"

                c_color = "#ef4444" if c_dif == "alta" else ("#eab308" if c_dif == "media" else "#22c55e")
                c_icono = "fa-fire" if c_dif == "alta" else ("fa-circle-half-stroke" if c_dif == "media" else "fa-shield-halved")
                c_class = "diff-hard" if c_dif == "alta" else ("diff-medium" if c_dif == "media" else "diff-easy")

                sede_c = equipo_id if es_loc_copa else riv_c
                estadio_copa = ESTADIOS_LFV.get(sede_c, f"Estadio de {m.local.nombre if m.local else sede_c}")

                partidos_copa.append({
                    "tipo": "copa",
                    "jornada": None,
                    "competicion_slug": c_slug,
                    "competicion_nombre": c_cfg["nombre"],
                    "competicion_icono": c_cfg["icono"],
                    "competicion_badge": r_nom,
                    "competicion_color": c_cfg["color"],
                    "competicion_bg": c_cfg["bg_color"],
                    "ronda_clave": r_nom,
                    "ronda_titulo": f"{c_cfg['nombre']} • {r_nom}",
                    "fecha": f_iso,
                    "fecha_corta": f_cor,
                    "fecha_texto": f_txt,
                    "hora": h_copa,
                    "dias_restantes": d_copa,
                    "es_local": es_loc_copa,
                    "sede_texto": "En Casa" if es_loc_copa else "A Domicilio",
                    "sede_tag": "CASA" if es_loc_copa else "FUERA",
                    "rival_id": riv_c,
                    "rival_nombre": riv_n,
                    "rival_escudo": f"/static/escudos/{riv_c}.png",
                    "rival_posicion": pos_riv,
                    "rival_puntos": pts_riv,
                    "estadio": estadio_copa,
                    "dificultad": c_dif,
                    "dificultad_badge": c_badge,
                    "dificultad_color": c_color,
                    "dificultad_icono": c_icono,
                    "dificultad_class": c_class,
                    "url_simulador": f"/simulador?comp={c_slug}&local={c_loc}&visitante={c_vis}",
                    "url_h2h": f"/comparador?eq1={equipo_id}&eq2={riv_c}",
                    "url_competicion": c_cfg["url_cuadro"]
                })

    # 5.2 Cruces predefinidos sin sorteo de Copa Federación (Semifinales si Cuartos está jugada y Semis pendiente)
    st_fed_semi = obtener_estado_ronda("federacion", "Semifinales")
    st_fed_cuartos = obtener_estado_ronda("federacion", "Cuartos")
    if st_fed_cuartos["estado"] == "jugada" and st_fed_semi["estado"] == "pendiente":
        cruces_predefinidos = [("ala", "val"), ("bet", "atm")]
        ev_semis = [ev for ev in events if ev.get("competicion") == "federacion" and "semifinal" in ev.get("evento", "").lower()]
        ev_ida = ev_semis[0] if len(ev_semis) > 0 else {"fecha": "2026-11-18", "fecha_corta": "Mié 18 Nov", "fecha_texto": "Miércoles, 18 de Noviembre de 2026"}
        ev_vta = ev_semis[1] if len(ev_semis) > 1 else {"fecha": "2026-11-25", "fecha_corta": "Mié 25 Nov", "fecha_texto": "Miércoles, 25 de Noviembre de 2026"}

        cfg_fed = CONFIG_COPAS["federacion"]
        for c1, c2 in cruces_predefinidos:
            if equipo_id in (c1, c2):
                es_local_ida = (equipo_id == c1)
                riv_cod = c2 if es_local_ida else c1
                info_riv = equipos_liga.get(riv_cod, {})
                riv_nom = info_riv.get("nombre", riv_cod)
                t_riv = stats.get(riv_cod, {})
                pos_riv = t_riv.get("puesto")
                pts_riv = t_riv.get("pts", 0)

                if pos_riv and pos_riv <= 4:
                    dif = "alta"
                    dif_badge = "Top 4"
                elif pos_riv and pos_riv <= 10:
                    dif = "media"
                    dif_badge = "Zona Media"
                else:
                    dif = "baja"
                    dif_badge = "Tabla Baja"

                dif_color = "#ef4444" if dif == "alta" else ("#eab308" if dif == "media" else "#22c55e")
                dif_icono = "fa-fire" if dif == "alta" else ("fa-circle-half-stroke" if dif == "media" else "fa-shield-halved")
                dif_class = "diff-hard" if dif == "alta" else ("diff-medium" if dif == "media" else "diff-easy")

                # Ida
                estadio_ida = ESTADIOS_LFV.get(equipo_id if es_local_ida else riv_cod, "Estadio Oficial")
                partidos_copa.append({
                    "tipo": "copa",
                    "jornada": None,
                    "competicion_slug": "federacion",
                    "competicion_nombre": cfg_fed["nombre"],
                    "competicion_icono": cfg_fed["icono"],
                    "competicion_badge": "Semis Ida",
                    "competicion_color": cfg_fed["color"],
                    "competicion_bg": cfg_fed["bg_color"],
                    "ronda_clave": "Semifinales",
                    "ronda_titulo": f"{cfg_fed['nombre']} • Semifinal (Ida)",
                    "fecha": ev_ida.get("fecha", "2026-11-18"),
                    "fecha_corta": ev_ida.get("fecha_corta", "Mié 18 Nov"),
                    "fecha_texto": ev_ida.get("fecha_texto", ""),
                    "hora": ev_ida.get("hora", "21:00"),
                    "dias_restantes": ev_ida.get("dias_restantes", 0),
                    "es_local": es_local_ida,
                    "sede_texto": "En Casa" if es_local_ida else "A Domicilio",
                    "sede_tag": "CASA" if es_local_ida else "FUERA",
                    "rival_id": riv_cod,
                    "rival_nombre": riv_nom,
                    "rival_escudo": f"/static/escudos/{riv_cod}.png",
                    "rival_posicion": pos_riv,
                    "rival_puntos": pts_riv,
                    "estadio": estadio_ida,
                    "dificultad": dif,
                    "dificultad_badge": dif_badge,
                    "dificultad_color": dif_color,
                    "dificultad_icono": dif_icono,
                    "dificultad_class": dif_class,
                    "url_simulador": f"/simulador?comp=federacion&local={c1}&visitante={c2}",
                    "url_h2h": f"/comparador?eq1={equipo_id}&eq2={riv_cod}",
                    "url_competicion": cfg_fed["url_cuadro"]
                })

                # Vuelta
                estadio_vta = ESTADIOS_LFV.get(riv_cod if es_local_ida else equipo_id, "Estadio Oficial")
                partidos_copa.append({
                    "tipo": "copa",
                    "jornada": None,
                    "competicion_slug": "federacion",
                    "competicion_nombre": cfg_fed["nombre"],
                    "competicion_icono": cfg_fed["icono"],
                    "competicion_badge": "Semis Vuelta",
                    "competicion_color": cfg_fed["color"],
                    "competicion_bg": cfg_fed["bg_color"],
                    "ronda_clave": "Semifinales",
                    "ronda_titulo": f"{cfg_fed['nombre']} • Semifinal (Vuelta)",
                    "fecha": ev_vta.get("fecha", "2026-11-25"),
                    "fecha_corta": ev_vta.get("fecha_corta", "Mié 25 Nov"),
                    "fecha_texto": ev_vta.get("fecha_texto", ""),
                    "hora": ev_vta.get("hora", "21:00"),
                    "dias_restantes": ev_vta.get("dias_restantes", 0),
                    "es_local": not es_local_ida,
                    "sede_texto": "A Domicilio" if es_local_ida else "En Casa",
                    "sede_tag": "FUERA" if es_local_ida else "CASA",
                    "rival_id": riv_cod,
                    "rival_nombre": riv_nom,
                    "rival_escudo": f"/static/escudos/{riv_cod}.png",
                    "rival_posicion": pos_riv,
                    "rival_puntos": pts_riv,
                    "estadio": estadio_vta,
                    "dificultad": dif,
                    "dificultad_badge": dif_badge,
                    "dificultad_color": dif_color,
                    "dificultad_icono": dif_icono,
                    "dificultad_class": dif_class,
                    "url_simulador": f"/simulador?comp=federacion&local={c2}&visitante={c1}",
                    "url_h2h": f"/comparador?eq1={equipo_id}&eq2={riv_cod}",
                    "url_competicion": cfg_fed["url_cuadro"]
                })

    # 6. Intercalar cronológicamente partidos de Liga y Copas
    todos_partidos = partidos_liga + partidos_copa
    todos_partidos.sort(key=lambda p: (
        p.get("fecha") or "9999-99-99",
        p.get("hora") or "21:00",
        p.get("tipo") != "copa"
    ))

    proximo = todos_partidos[0] if todos_partidos else None

    conteo_dif = {
        "alta": sum(1 for p in todos_partidos if p["dificultad"] == "alta"),
        "media": sum(1 for p in todos_partidos if p["dificultad"] == "media"),
        "baja": sum(1 for p in todos_partidos if p["dificultad"] == "baja"),
    }

    return {
        "equipo_id": equipo_id,
        "competicion": comp_slug,
        "competicion_nombre": "Primera División" if div == 1 else "Segunda División",
        "ultima_jornada_jugada": ultima_j,
        "proximo_compromiso": proximo,
        "hoja_ruta": todos_partidos,
        "total_partidos": len(todos_partidos),
        "total_liga": len(partidos_liga),
        "total_copa": len(partidos_copa),
        "total_casa": sum(1 for p in todos_partidos if p["es_local"]),
        "total_fuera": sum(1 for p in todos_partidos if not p["es_local"]),
        "conteo_dificultad": conteo_dif,
    }


def obtener_proxima_estacion_partido(
    competicion: str,
    ronda_slug: str,
    cod_local: str,
    cod_visitante: str,
) -> dict | None:
    """
    Construye la información del bloque 'Próxima Estación' para el acta de partido (reporte.html).
    Devuelve los datos de a quién se enfrenta el equipo local y el equipo visitante en la siguiente jornada,
    incluyendo rival, condición (Casa/Fuera), estadio, puesto y puntos del rival, semáforo de dificultad,
    y enlaces a simulación/H2H (si no se ha jugado) o crónica (si ya se ha jugado).
    """
    import re
    from core.constants import equipos_liga
    from core.parser.parser_ronda import ParserRonda
    from core.league_service import calcular_clasificacion_desde_jornadas
    from core.press_service import ESTADIOS_LFV

    if not cod_local or not cod_visitante:
        return None

    # 1. Determinar número de jornada a partir de ronda_slug (ej. 'J19', 'J9')
    m_num = re.search(r'\d+', ronda_slug or '')
    j_actual = int(m_num.group()) if m_num else None
    j_siguiente = (j_actual + 1) if j_actual is not None else None

    # Detectar competición
    es_segunda = 'segunda' in (competicion or '').lower()
    comp_folder = 'Segunda' if es_segunda else 'Primera'
    comp_slug = 'segunda' if es_segunda else 'primera'
    comp_nombre = 'Segunda División' if es_segunda else 'Primera División'
    div = 2 if es_segunda else 1

    # Si es fin de temporada regular
    if j_actual is not None and j_actual >= 30:
        return {
            "disponible": False,
            "es_fin_temporada": True,
            "mensaje": f"Temporada Regular concluida tras la Jornada {j_actual}."
        }

    info_local = None
    info_visitante = None
    ronda_titulo = None

    # 2. Caso estándar de liga (J1 .. J29)
    if j_siguiente is not None and j_siguiente <= 30:
        dir_sig = season_path(f"competiciones/{comp_folder}/J{j_siguiente}")
        if dir_sig.exists():
            pr = ParserRonda(equipos_liga)
            try:
                r_sig = pr.parsear(dir_sig)
            except Exception as e:
                logger.warning(f"Error parseando J{j_siguiente} para Próxima Estación: {e}")
                r_sig = None

            if r_sig and r_sig.partidos:
                ronda_titulo = f"Jornada {j_siguiente}"
                try:
                    tabla = calcular_clasificacion_desde_jornadas(div, [f"competiciones/{comp_folder}"], max(1, j_actual))
                    stats = {t["id"]: t for t in (tabla or [])}
                except Exception:
                    stats = {}

                def _construir_info(cod_eq: str) -> dict | None:
                    eq_info_base = equipos_liga.get(cod_eq, {})
                    eq_nombre = eq_info_base.get("nombre", cod_eq.upper())
                    eq_escudo = f"/static/escudos/{cod_eq}.png"

                    m = next(
                        (p for p in r_sig.partidos if getattr(p.local, "codigo", "") == cod_eq or getattr(p.visitante, "codigo", "") == cod_eq),
                        None
                    )
                    if not m:
                        return None

                    es_loc = (getattr(m.local, "codigo", "") == cod_eq)
                    rival_cod = getattr(m.visitante, "codigo", "") if es_loc else getattr(m.local, "codigo", "")
                    rival_nom = m.visitante.nombre if es_loc else m.local.nombre
                    rival_escudo = f"/static/escudos/{rival_cod}.png"

                    t_rival = stats.get(rival_cod, {})
                    pos_rival = t_rival.get("puesto")
                    pts_rival = t_rival.get("pts", 0)

                    sede_cod = cod_eq if es_loc else rival_cod
                    estadio = ESTADIOS_LFV.get(sede_cod, f"Estadio de {m.local.nombre}")

                    if pos_rival is not None and pos_rival <= 4:
                        dif = "alta"
                        dif_badge = "Top 4"
                        dif_color = "#ef4444"
                        dif_icono = "fa-fire"
                    elif pos_rival is not None and pos_rival <= 10:
                        dif = "media"
                        dif_badge = "Zona Media"
                        dif_color = "#eab308"
                        dif_icono = "fa-circle-half-stroke"
                    else:
                        dif = "baja"
                        dif_badge = "Tabla Baja"
                        dif_color = "#22c55e"
                        dif_icono = "fa-shield-halved"

                    ya_jugado = bool(getattr(m, "jugado", False) and getattr(m, "goles_local", None) is not None)
                    marcador = f"{m.goles_local} - {m.goles_visitante}" if ya_jugado else None
                    slug_match = getattr(m, "slug", f"{m.local.codigo}_{m.visitante.codigo}")
                    url_reporte = f"/reporte/{comp_folder}/J{j_siguiente}/{slug_match}" if ya_jugado else None

                    return {
                        "equipo_id": cod_eq,
                        "equipo_nombre": eq_nombre,
                        "equipo_escudo": eq_escudo,
                        "rival_id": rival_cod,
                        "rival_nombre": rival_nom,
                        "rival_escudo": rival_escudo,
                        "rival_posicion": pos_rival,
                        "rival_puntos": pts_rival,
                        "es_local": es_loc,
                        "sede_texto": "En Casa" if es_loc else "A Domicilio",
                        "sede_tag": "CASA" if es_loc else "FUERA",
                        "estadio": estadio,
                        "dificultad": dif,
                        "dificultad_badge": dif_badge,
                        "dificultad_color": dif_color,
                        "dificultad_icono": dif_icono,
                        "ya_jugado": ya_jugado,
                        "marcador": marcador,
                        "url_reporte": url_reporte,
                        "url_simulador": f"/simulador?comp={comp_slug}&local={m.local.codigo}&visitante={m.visitante.codigo}",
                        "url_h2h": f"/comparador?eq1={cod_eq}&eq2={rival_cod}",
                        "url_plantilla_rival": f"/equipo/{rival_cod}",
                    }

                info_local = _construir_info(cod_local)
                info_visitante = _construir_info(cod_visitante)

    # 3. Fallback (por ejemplo si es copa o no se encontró en J_sig)
    if not info_local or not info_visitante:
        hr_loc = obtener_hoja_ruta_equipo(cod_local)
        hr_vis = obtener_hoja_ruta_equipo(cod_visitante)

        if not info_local and hr_loc and hr_loc.get("proximo_compromiso"):
            p = hr_loc["proximo_compromiso"]
            eq_info = equipos_liga.get(cod_local, {})
            info_local = {
                "equipo_id": cod_local,
                "equipo_nombre": eq_info.get("nombre", cod_local.upper()),
                "equipo_escudo": f"/static/escudos/{cod_local}.png",
                "rival_id": p["rival_id"],
                "rival_nombre": p["rival_nombre"],
                "rival_escudo": p["rival_escudo"],
                "rival_posicion": p["rival_posicion"],
                "rival_puntos": p["rival_puntos"],
                "es_local": p["es_local"],
                "sede_texto": p["sede_texto"],
                "sede_tag": p["sede_tag"],
                "estadio": p["estadio"],
                "dificultad": p["dificultad"],
                "dificultad_badge": p["dificultad_badge"],
                "dificultad_color": p["dificultad_color"],
                "dificultad_icono": p["dificultad_icono"],
                "ya_jugado": False,
                "marcador": None,
                "url_reporte": None,
                "url_simulador": p["url_simulador"],
                "url_h2h": p["url_h2h"],
                "url_plantilla_rival": f"/equipo/{p['rival_id']}",
            }
            if not ronda_titulo:
                ronda_titulo = p.get("ronda_titulo")

        if not info_visitante and hr_vis and hr_vis.get("proximo_compromiso"):
            p = hr_vis["proximo_compromiso"]
            eq_info = equipos_liga.get(cod_visitante, {})
            info_visitante = {
                "equipo_id": cod_visitante,
                "equipo_nombre": eq_info.get("nombre", cod_visitante.upper()),
                "equipo_escudo": f"/static/escudos/{cod_visitante}.png",
                "rival_id": p["rival_id"],
                "rival_nombre": p["rival_nombre"],
                "rival_escudo": p["rival_escudo"],
                "rival_posicion": p["rival_posicion"],
                "rival_puntos": p["rival_puntos"],
                "es_local": p["es_local"],
                "sede_texto": p["sede_texto"],
                "sede_tag": p["sede_tag"],
                "estadio": p["estadio"],
                "dificultad": p["dificultad"],
                "dificultad_badge": p["dificultad_badge"],
                "dificultad_color": p["dificultad_color"],
                "dificultad_icono": p["dificultad_icono"],
                "ya_jugado": False,
                "marcador": None,
                "url_reporte": None,
                "url_simulador": p["url_simulador"],
                "url_h2h": p["url_h2h"],
                "url_plantilla_rival": f"/equipo/{p['rival_id']}",
            }
            if not ronda_titulo:
                ronda_titulo = p.get("ronda_titulo")

    if not info_local and not info_visitante:
        return None

    return {
        "disponible": True,
        "competicion": comp_slug,
        "competicion_nombre": comp_nombre,
        "ronda_siguiente_num": j_siguiente or (hr_loc.get("proximo_compromiso", {}).get("jornada") if 'hr_loc' in locals() and hr_loc else None),
        "ronda_siguiente_titulo": ronda_titulo or (f"Jornada {j_siguiente}" if j_siguiente else "Siguiente Compromiso"),
        "info_local": info_local,
        "info_visitante": info_visitante,
    }


def obtener_proximos_partidos_oficiales() -> dict:
    """
    Recupera los partidos oficiales de la próxima jornada para Primera y Segunda División.
    Permite cargarlos de forma instantánea en el simulador predictivo pre-match.
    """
    from core.constants import equipos_liga
    from core.parser.parser_ronda import ParserRonda
    from core.press_service import ESTADIOS_LFV

    pr = ParserRonda(equipos_liga)

    # 1. Determinar próxima jornada de Primera
    ultima_j_primera = 0
    for j in range(1, 31):
        dir_j = season_path(f"competiciones/Primera/J{j}")
        if not dir_j.exists():
            break
        txts = [f for f in dir_j.glob("*.txt") if f.name != f"J{j}.txt"]
        if txts or any(f.suffix == ".html" for f in dir_j.iterdir()):
            ultima_j_primera = j
        else:
            break
    j_primera = min(30, ultima_j_primera + 1) if ultima_j_primera < 30 else 30

    # 2. Determinar próxima jornada de Segunda
    ultima_j_segunda = 0
    for j in range(1, 31):
        dir_j = season_path(f"competiciones/Segunda/J{j}")
        if not dir_j.exists():
            break
        txts = [f for f in dir_j.glob("*.txt") if f.name != f"J{j}.txt"]
        if txts or any(f.suffix == ".html" for f in dir_j.iterdir()):
            ultima_j_segunda = j
        else:
            break
    j_segunda = min(30, ultima_j_segunda + 1) if ultima_j_segunda < 30 else 30

    def _parsear_partidos(comp_folder: str, j_num: int, div: int) -> list[dict]:
        dir_ronda = season_path(f"competiciones/{comp_folder}/J{j_num}")
        if not dir_ronda.exists():
            return []
        try:
            r = pr.parsear(dir_ronda)
            if not r or not r.partidos:
                return []
            partidos = []
            for p in r.partidos:
                loc_cod = getattr(p.local, "codigo", "")
                vis_cod = getattr(p.visitante, "codigo", "")
                partidos.append({
                    "jornada": j_num,
                    "competicion": comp_folder,
                    "division": div,
                    "local_id": loc_cod,
                    "local_nombre": p.local.nombre,
                    "local_escudo": f"/static/escudos/{loc_cod}.png",
                    "local_division": div,
                    "visitante_id": vis_cod,
                    "visitante_nombre": p.visitante.nombre,
                    "visitante_escudo": f"/static/escudos/{vis_cod}.png",
                    "visitante_division": div,
                    "estadio": ESTADIOS_LFV.get(loc_cod, f"Estadio de {p.local.nombre}"),
                    "label": f"{p.local.nombre} vs {p.visitante.nombre}"
                })
            return partidos
        except Exception as e:
            logger.warning(f"Error cargando partidos oficiales de {comp_folder} J{j_num}: {e}")
            return []

    partidos_primera = _parsear_partidos("Primera", j_primera, 1)
    partidos_segunda = _parsear_partidos("Segunda", j_segunda, 2)

    jornada_destacada = j_primera or j_segunda or 20

    return {
        "jornada_num": jornada_destacada,
        "jornada_titulo": f"Jornada {jornada_destacada}",
        "primera": partidos_primera,
        "segunda": partidos_segunda,
        "total_partidos": len(partidos_primera) + len(partidos_segunda)
    }


def obtener_ticker_proxima_jornada(division: int) -> dict | None:
    """
    Obtiene los 8 partidos de la próxima jornada de la división especificada (1 o 2)
    junto con sus estadísticas clasificatorias, estadios y enlaces rápidos de simulación/H2H.
    """
    from core.constants import equipos_liga
    from core.parser.parser_ronda import ParserRonda
    from core.league_service import calcular_clasificacion_desde_jornadas
    from core.press_service import ESTADIOS_LFV

    comp_folder = "Primera" if division == 1 else "Segunda"
    comp_slug = comp_folder.lower()

    ultima_j = 0
    for j in range(1, 31):
        dir_j = season_path(f"competiciones/{comp_folder}/J{j}")
        if not dir_j.exists():
            break
        txts = [f for f in dir_j.glob("*.txt") if f.name != f"J{j}.txt"]
        if txts or any(f.suffix == ".html" for f in dir_j.iterdir()):
            ultima_j = j
        else:
            break

    j_prox = min(30, ultima_j + 1)
    dir_prox = season_path(f"competiciones/{comp_folder}/J{j_prox}")
    if not dir_prox.exists():
        return None

    pr = ParserRonda(equipos_liga)
    try:
        r = pr.parsear(dir_prox)
    except Exception as e:
        logger.warning(f"Error parseando J{j_prox} para ticker {comp_folder}: {e}")
        return None

    if not r or not r.partidos:
        return None

    try:
        tabla = calcular_clasificacion_desde_jornadas(division, [f"competiciones/{comp_folder}"], max(1, ultima_j))
        stats = {t["id"]: t for t in (tabla or [])}
    except Exception:
        stats = {}

    partidos = []
    for p in r.partidos:
        loc_id = getattr(p.local, "codigo", "")
        vis_id = getattr(p.visitante, "codigo", "")
        loc_stat = stats.get(loc_id, {})
        vis_stat = stats.get(vis_id, {})
        ya_jugado = bool(getattr(p, "jugado", False) and getattr(p, "goles_local", None) is not None)
        partidos.append({
            "local_id": loc_id,
            "local_nombre": p.local.nombre,
            "local_escudo": f"/static/escudos/{loc_id}.png",
            "local_pos": loc_stat.get("puesto"),
            "local_pts": loc_stat.get("pts", 0),
            "visitante_id": vis_id,
            "visitante_nombre": p.visitante.nombre,
            "visitante_escudo": f"/static/escudos/{vis_id}.png",
            "visitante_pos": vis_stat.get("puesto"),
            "visitante_pts": vis_stat.get("pts", 0),
            "estadio": ESTADIOS_LFV.get(loc_id, f"Estadio de {p.local.nombre}"),
            "ya_jugado": ya_jugado,
            "marcador": f"{p.goles_local} - {p.goles_visitante}" if ya_jugado else None,
            "url_reporte": f"/reporte/{comp_folder}/J{j_prox}/{p.slug}" if ya_jugado and getattr(p, "slug", None) else None,
            "url_simulador": f"/simulador?eq1={loc_id}&eq2={vis_id}",
            "url_h2h": f"/comparador?eq1={loc_id}&eq2={vis_id}",
        })

    return {
        "jornada_num": j_prox,
        "jornada_titulo": f"Jornada {j_prox}",
        "competicion": comp_slug,
        "competicion_nombre": "1ª División" if division == 1 else "2ª División",
        "partidos": partidos,
        "total_partidos": len(partidos)
    }






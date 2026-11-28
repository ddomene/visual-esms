from pathlib import Path
import re

from core.parser_reporte.modelos import ReportePartido
from core.parser_reporte.parser_cabecera import ParserCabecera
from core.parser_reporte.parser_eventos import ParserEventos
from core.parser_reporte.parser_estadisticas import ParserEstadisticas
from core.parser_reporte.parser_jugadores import ParserJugadores
from core.parser_reporte.parser_detalles_partido import ParserDetallesPartido
from core.constants import (
    nombre_a_abreviatura,
    detectar_indebida_partido,
    aplicar_regla_indebida,
    extraer_marcador_linea_resumen,
)


class ParserReporte:
    _CACHE_PARSER_REPORTE = {}

    def __init__(self, equipos_liga):
        self.equipos_liga = equipos_liga
        self.parser_cabecera = ParserCabecera(equipos_liga)
        self.parser_eventos = ParserEventos(equipos_liga)
        self.parser_estadisticas = ParserEstadisticas()
        self.parser_jugadores = ParserJugadores()
        self.parser_detalles_equipo = ParserDetallesPartido()

    def parsear(self, archivo) -> ReportePartido:
        archivo = Path(archivo)

        if not archivo.exists():
            raise FileNotFoundError(archivo)

        # Fase 5: Caché in-memory indexada por (ruta, mtime)
        try:
            mtime = archivo.stat().st_mtime
            cache_key = (str(archivo.resolve()), mtime)
            if cache_key in self._CACHE_PARSER_REPORTE:
                return self._CACHE_PARSER_REPORTE[cache_key]
        except Exception:
            cache_key = None

        texto = archivo.read_text(
            encoding="utf-8",
            errors="ignore"
        )

        # Normalizar espacios de no separación (\xa0) habituales al copiar del foro
        lineas = [
            linea.replace("\xa0", " ").rstrip()
            for linea in texto.splitlines()
        ]

        reporte = ReportePartido()

        # 1. Cabecera (con fallback al nombre de archivo si se copió sin la primera línea)
        self.parser_cabecera.parsear(
            reporte,
            lineas,
            archivo_stem=archivo.stem
        )

        # 2. Estadísticas globales y marcador final / descanso
        self.parser_estadisticas.parsear(
            reporte,
            lineas
        )

        # 2b. Sincronizar con el resumen de ronda ({ronda}.txt) si en el resumen consta alineación indebida
        self._sincronizar_indebida_desde_resumen(reporte, archivo)

        # 3. Estadísticas individuales de jugadores
        self.parser_jugadores.parsear(
            reporte,
            lineas
        )

        # 4. Detalles del partido (MVP, goleadores, tarjetas, lesionados)
        self.parser_detalles_equipo.parsear(
            reporte,
            lineas
        )

        # 5. Eventos minuto a minuto (usa plantillas y detalles ya cargados)
        self.parser_eventos.parsear(
            reporte,
            lineas
        )

        if cache_key:
            self._CACHE_PARSER_REPORTE[cache_key] = reporte

        return reporte

    def _sincronizar_indebida_desde_resumen(self, reporte: ReportePartido, archivo: Path):
        try:
            carpeta = archivo.parent
            fichero_resumen = carpeta / f"{carpeta.name}.txt"
            if not fichero_resumen.exists():
                fichero_resumen = carpeta / f"{carpeta.name.lower()}.txt"
                if not fichero_resumen.exists():
                    return

            cod_loc = getattr(getattr(reporte.cabecera, "local", None), "codigo", None)
            cod_vis = getattr(getattr(reporte.cabecera, "visitante", None), "codigo", None)
            if not cod_loc or not cod_vis:
                return

            txt_res = fichero_resumen.read_text(encoding="utf-8", errors="ignore")
            bloques = re.split(r"-{20,}", txt_res)
            for b in bloques:
                b_lines = [l.strip() for l in b.splitlines() if l.strip()]
                if not b_lines:
                    continue
                parsed = extraer_marcador_linea_resumen(b_lines[0])
                if not parsed:
                    continue
                nom_l, gl_res, gv_res, nom_v, _, inf_linea = parsed
                if nombre_a_abreviatura(nom_l) == cod_loc and nombre_a_abreviatura(nom_v) == cod_vis:
                    infractor = inf_linea or detectar_indebida_partido(b_lines, cod_loc, cod_vis)
                    if infractor in ("local", "visitante"):
                        reporte.estadisticas.goles_local, reporte.estadisticas.goles_visitante = aplicar_regla_indebida(
                            reporte.estadisticas.goles_local,
                            reporte.estadisticas.goles_visitante,
                            infractor
                        )
                        reporte.estadisticas.prorroga = False
                        reporte.estadisticas.penaltis_texto = ""
                        nom_inf = (
                            getattr(getattr(reporte.cabecera, "local", None), "nombre", "Local")
                            if infractor == "local"
                            else getattr(getattr(reporte.cabecera, "visitante", None), "nombre", "Visitante")
                        )
                        reporte.estadisticas.indebida_texto = f"Alineación indebida ({nom_inf})"
                    break
        except Exception:
            pass

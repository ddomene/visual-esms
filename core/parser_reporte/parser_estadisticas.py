import re
from core.constants import (
    detectar_indebida_partido,
    aplicar_regla_indebida,
    extraer_marcador_linea_resumen,
    es_tactica_indebida,
)


class ParserEstadisticas:

    MAPEO = {
        "ocasiones de gol": "ocasiones",
        "scoring chances": "ocasiones",
        "disparos desviados": "disparos",
        "shots off target": "disparos",
        "disparos a puerta": "puerta",
        "shots on target": "puerta",
        "posesion": "posesion",
        "posesión": "posesion",
        "possession": "posesion",
        "corners": "corners",
        "córners": "corners",
        "c rners": "corners",
        "rojas": "rojas",
        "red cards": "rojas",
        "amarillas": "amarillas",
        "yellow cards": "amarillas",
        "cambios": "cambios",
        "substitutions": "cambios",
        "faltas": "faltas",
        "fouls": "faltas",
        "entradas": "entradas",
        "tackles": "entradas",
        "pases clave": "pases_clave",
        "key passes": "pases_clave",
    }

    PATRON_ESTADISTICA = re.compile(
        r"^(.*?)\s*:\s*(\d+)\s*\|\s*(\d+)$"
    )

    PATRON_RESULTADO = re.compile(
        r"^resultado final\s*:\s*(.*?)\s+(\d+)\s*-\s*(\d+)\s+(.*?)(?:\s+(aet))?$",
        re.IGNORECASE
    )

    PATRON_DESCANSO = re.compile(
        r"resultado al descanso\s*:\s*(.*?)\s*(\d+)\s*-\s*(\d+)\s*(.*?)$",
        re.IGNORECASE
    )

    def parsear(self, reporte, lineas):
        # 1. Buscar resultado al descanso en cualquier parte del reporte
        reporte.estadisticas.descanso_local = 0
        reporte.estadisticas.descanso_visitante = 0
        reporte.estadisticas.prorroga = False
        reporte.estadisticas.penaltis_texto = ""
        reporte.estadisticas.indebida_texto = ""

        for linea in lineas:
            m_ht = self.PATRON_DESCANSO.search(linea.strip())
            if m_ht:
                reporte.estadisticas.descanso_local = int(m_ht.group(2))
                reporte.estadisticas.descanso_visitante = int(m_ht.group(3))
            if "win on penalties" in linea.lower() or "gana en los penaltis" in linea.lower():
                reporte.estadisticas.penaltis_texto = linea.strip()

        inicio = self._buscar_inicio(lineas)
        if inicio is None:
            # Aun si no hubiera tabla, intentar sacar el resultado final
            for linea in lineas:
                self._parsear_resultado(reporte, linea)
        else:
            fin = self._buscar_fin(lineas, inicio)
            for linea in lineas[inicio:fin]:
                if self._parsear_resultado(reporte, linea):
                    continue
                self._parsear_linea(reporte.estadisticas, linea)

        # Verificar si en el reporte aparece alineación indebida (por texto o táctica 'T')
        cod_loc = getattr(getattr(reporte.cabecera, "local", None), "codigo", None)
        cod_vis = getattr(getattr(reporte.cabecera, "visitante", None), "codigo", None)
        infractor = detectar_indebida_partido(lineas, cod_loc, cod_vis)
        if not infractor:
            tl = getattr(reporte.cabecera, "tactica_local", "") or ""
            tv = getattr(reporte.cabecera, "tactica_visitante", "") or ""
            if es_tactica_indebida(tl) and not es_tactica_indebida(tv):
                infractor = "local"
            elif es_tactica_indebida(tv) and not es_tactica_indebida(tl):
                infractor = "visitante"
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

    def _buscar_inicio(self, lineas):
        for i, linea in enumerate(lineas):
            texto = self._normalizar(linea)
            if texto.startswith("estadisticas del partido") or texto.startswith("match statistics"):
                return i
        return None

    def _buscar_fin(self, lineas, inicio):
        for i in range(inicio, len(lineas)):
            norm = self._normalizar(lineas[i])
            if norm.startswith("resultado final") or norm.startswith("final score"):
                return i + 1
        return len(lineas)

    def _parsear_linea(self, estadisticas, linea):
        linea = self._normalizar(linea)
        m = self.PATRON_ESTADISTICA.match(linea)
        if not m:
            return

        nombre = m.group(1).strip()
        atributo = self.MAPEO.get(nombre)
        if atributo is None:
            return

        setattr(estadisticas.local, atributo, int(m.group(2)))
        setattr(estadisticas.visitante, atributo, int(m.group(3)))

    def _parsear_resultado(self, reporte, linea):
        linea_norm = self._normalizar(linea)
        if not (linea_norm.startswith("resultado final") or linea_norm.startswith("final score")):
            return False

        if ":" in linea:
            rhs = linea.split(":", 1)[1].strip()
            parsed = extraer_marcador_linea_resumen(rhs)
            if parsed:
                _, gl, gv, _, aet, _ = parsed
                reporte.estadisticas.goles_local = gl
                reporte.estadisticas.goles_visitante = gv
                if aet:
                    reporte.estadisticas.prorroga = True
                return True

        m = self.PATRON_RESULTADO.match(linea_norm)
        if not m:
            return False

        reporte.estadisticas.goles_local = int(m.group(2))
        reporte.estadisticas.goles_visitante = int(m.group(3))
        if m.group(5):
            reporte.estadisticas.prorroga = True
        return True

    def _normalizar(self, texto):
        texto = texto.lower()
        reemplazos = {
            "estad sticas": "estadisticas",
            "estadísticas": "estadisticas",
            "posesi n": "posesion",
            "posesión": "posesion",
            "c rners": "corners",
            "córners": "corners",
            "c rner": "corner",
        }
        for origen, destino in reemplazos.items():
            texto = texto.replace(origen, destino)
        texto = re.sub(r"\s+", " ", texto)
        return texto.strip()

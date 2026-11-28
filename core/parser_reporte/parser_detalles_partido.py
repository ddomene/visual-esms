import re
from core.constants import nombre_a_abreviatura


class ParserDetallesPartido:

    PATRON_BLOQUE_EQUIPO = re.compile(
        r"^(.*?)\s+Informaci[oó\s]*n del partido$",
        re.IGNORECASE
    )

    def parsear(self, reporte, lineas):
        inicio = self._buscar_inicio(lineas)
        if inicio is None:
            return

        i = inicio
        while i < len(lineas):
            linea = lineas[i].strip()
            m = self.PATRON_BLOQUE_EQUIPO.match(linea)
            if m:
                nombre = m.group(1).strip()
                detalles = self._resolver_detalles_equipo(reporte, nombre)
                if detalles is not None:
                    i = self._parsear_equipo(detalles, lineas, i + 1)
                    continue
            i += 1

    def _resolver_detalles_equipo(self, reporte, nombre: str):
        if not nombre:
            return None
        cod = nombre_a_abreviatura(nombre)
        if reporte.cabecera.local:
            if nombre.lower() == reporte.cabecera.local.nombre.lower() or (cod and cod == reporte.cabecera.local.codigo):
                return reporte.detalles_local
        if reporte.cabecera.visitante:
            if nombre.lower() == reporte.cabecera.visitante.nombre.lower() or (cod and cod == reporte.cabecera.visitante.codigo):
                return reporte.detalles_visitante
        return None

    def _buscar_inicio(self, lineas):
        for i, linea in enumerate(lineas):
            if linea.strip().lower().startswith("detalles del partido") or linea.strip().lower().startswith("match details"):
                return i
        return None

    def _parsear_equipo(self, detalles, lineas, indice):
        while indice < len(lineas):
            linea = lineas[indice].strip()

            if linea.startswith("-----------"):
                indice += 1
                continue

            if self.PATRON_BLOQUE_EQUIPO.match(linea):
                break

            if linea.lower().startswith("estad"):
                break

            if ":" not in linea:
                indice += 1
                continue

            campo, valor = map(str.strip, linea.split(":", 1))
            if valor == "N/A":
                valor = ""

            campo_low = campo.lower()
            if campo_low.startswith("mejor jugador") or campo_low.startswith("best player"):
                if "(jugador del partido)" in valor.lower() or "(man of the match)" in valor.lower():
                    detalles.es_mvp_partido = True
                detalles.mejor_jugador = re.sub(
                    r"\((?:jugador del partido|man of the match)\)",
                    "",
                    valor,
                    flags=re.IGNORECASE
                ).strip()

            elif campo_low.startswith("goleadores") or campo_low.startswith("scorers"):
                detalles.goleadores = self._lista(valor)

            elif campo_low.startswith("expulsado") or campo_low.startswith("sent off"):
                detalles.expulsados = self._lista(valor)

            elif campo_low.startswith("amonestado") or campo_low.startswith("booked"):
                detalles.amonestados = self._lista(valor)

            elif campo_low.startswith("lesionado") or campo_low.startswith("injured"):
                detalles.lesionados = self._lista(valor)

            indice += 1

        return indice

    def _lista(self, texto):
        if not texto or texto == "N/A":
            return []
        # Separar por comas que están fuera de paréntesis: "L_Suarez (22,65), Bardghji (18)"
        partes = re.split(r",\s*(?![^()]*\))", texto)
        return [p.strip() for p in partes if p.strip() and p.strip() != "N/A"]

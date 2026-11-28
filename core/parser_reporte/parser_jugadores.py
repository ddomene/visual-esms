import re
from core.constants import nombre_a_abreviatura
from core.parser_reporte.modelos import (
    EquipoReporte,
    EstadisticasJugador
)


class ParserJugadores:

    def parsear(self, reporte, lineas):
        if reporte.cabecera.local:
            self._parsear_bloque(reporte, lineas, reporte.cabecera.local)
        if reporte.cabecera.visitante:
            self._parsear_bloque(reporte, lineas, reporte.cabecera.visitante)

    def _parsear_bloque(self, reporte, lineas, equipo):
        inicio = self._buscar_inicio(lineas, equipo)
        if inicio is None:
            return

        equipo_reporte = EquipoReporte(equipo=equipo)

        if equipo == reporte.cabecera.local:
            reporte.local = equipo_reporte
        else:
            reporte.visitante = equipo_reporte

        if inicio + 1 >= len(lineas) or "|" not in lineas[inicio + 1]:
            return

        cabecera = lineas[inicio + 1]
        izquierda, derecha = cabecera.split("|", 1)

        columnas_izquierda = self._calcular_columnas(izquierda)
        columnas_derecha = self._calcular_columnas(derecha)

        i = inicio + 2
        while i < len(lineas):
            linea = lineas[i]

            if not linea.strip():
                if equipo_reporte.titulares or equipo_reporte.suplentes:
                    break
                i += 1
                continue

            if linea.strip().startswith("Player Statistics -"):
                break

            if "Produced from" in linea or re.match(r"^\d{7,}\s+Produced", linea.strip()):
                break

            if linea.strip().startswith("---"):
                i += 1
                continue

            jugador = self._parsear_linea(
                linea,
                equipo,
                columnas_izquierda,
                columnas_derecha
            )

            if jugador:
                reporte.jugadores.append(jugador)
                if jugador.minutos > 0:
                    equipo_reporte.titulares.append(jugador)
                else:
                    equipo_reporte.suplentes.append(jugador)

            i += 1

    def _buscar_inicio(self, lineas, equipo):
        prefijo = "player statistics -"
        for i, linea in enumerate(lineas):
            s = linea.strip()
            if s.lower().startswith(prefijo):
                nom_raw = s[len(prefijo):].strip()
                if nom_raw.lower() == equipo.nombre.lower():
                    return i
                cod = nombre_a_abreviatura(nom_raw)
                if cod and cod == equipo.codigo:
                    return i
        return None

    def _calcular_columnas(self, cabecera):
        columnas = []
        for m in re.finditer(r"\S+", cabecera):
            columnas.append((m.group(), m.start()))
        return columnas

    def _leer(self, texto, columnas, nombre):
        for i, (columna, inicio) in enumerate(columnas):
            if columna != nombre:
                continue
            if i == len(columnas) - 1:
                fin = len(texto)
            else:
                fin = columnas[i + 1][1]
            return texto[inicio:fin].strip()
        return ""

    def _entero(self, valor):
        try:
            return int(valor)
        except Exception:
            return 0

    def _parsear_linea(self, linea, equipo, columnas_izquierda, columnas_derecha):
        if "|" not in linea:
            return None

        izquierda, derecha = linea.split("|", 1)

        inicio_pos = next(
            (pos for col, pos in columnas_izquierda if col == "Pos"),
            None
        )
        if inicio_pos is None:
            return None

        nombre = izquierda[:inicio_pos].strip()
        if not nombre:
            return None

        return EstadisticasJugador(
            equipo=equipo,
            nombre=nombre,
            posicion=self._leer(izquierda, columnas_izquierda, "Pos"),
            st=self._entero(self._leer(izquierda, columnas_izquierda, "St")),
            tk=self._entero(self._leer(izquierda, columnas_izquierda, "Tk")),
            ps=self._entero(self._leer(izquierda, columnas_izquierda, "Ps")),
            sh=self._entero(self._leer(izquierda, columnas_izquierda, "Sh")),
            ag=self._entero(self._leer(izquierda, columnas_izquierda, "Ag")),
            minutos=self._entero(self._leer(derecha, columnas_derecha, "Min")),
            paradas=self._entero(self._leer(derecha, columnas_derecha, "Sav")),
            entradas_ganadas=self._entero(self._leer(derecha, columnas_derecha, "Ktk")),
            pases_clave=self._entero(self._leer(derecha, columnas_derecha, "Kps")),
            asistencias=self._entero(self._leer(derecha, columnas_derecha, "Ass")),
            tiros=self._entero(self._leer(derecha, columnas_derecha, "Sht")),
            goles=self._entero(self._leer(derecha, columnas_derecha, "Gls")),
            amarillas=self._entero(self._leer(derecha, columnas_derecha, "Yel")),
            rojas=self._entero(self._leer(derecha, columnas_derecha, "Red")),
            kab=self._entero(self._leer(derecha, columnas_derecha, "KAb")),
            tab=self._entero(self._leer(derecha, columnas_derecha, "TAb")),
            pab=self._entero(self._leer(derecha, columnas_derecha, "PAb")),
            sab=self._entero(self._leer(derecha, columnas_derecha, "SAb"))
        )

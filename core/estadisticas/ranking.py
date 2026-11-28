from core.estadisticas.modelos import EstadisticasJugadorTemporada
from core.parser.modelos import Equipo
from core.constants import nombre_a_abreviatura


class RankingService:

    def __init__(self):

        self.jugadores = {}

    # ---------------------------------------------------------

    def _obtener_o_crear_jugador(self, nombre: str, equipo: Equipo, posicion: str = "") -> EstadisticasJugadorTemporada:

        if nombre not in self.jugadores:
            self.jugadores[nombre] = EstadisticasJugadorTemporada(
                nombre=nombre,
                equipo=equipo,
                posicion=posicion
            )
        else:
            stats = self.jugadores[nombre]
            if not stats.posicion and posicion:
                stats.posicion = posicion
            if equipo and getattr(equipo, "codigo", "unk") != "unk":
                stats.equipo = equipo

        return self.jugadores[nombre]

    # ---------------------------------------------------------

    def añadir_reporte(self, reporte, partido=None):

        #
        # MVP del partido
        #
        mejor_jugador = None

        det_local = getattr(reporte, "detalles_local", None)
        det_visit = getattr(reporte, "detalles_visitante", None)

        if det_local and getattr(det_local, "es_mvp_partido", False):
            mejor_jugador = det_local.mejor_jugador
        elif det_visit and getattr(det_visit, "es_mvp_partido", False):
            mejor_jugador = det_visit.mejor_jugador
        elif partido and getattr(partido, "mvp", None) and getattr(partido.mvp, "jugador", None):
            mejor_jugador = partido.mvp.jugador
        elif det_local and getattr(det_local, "mejor_jugador", None):
            mejor_jugador = det_local.mejor_jugador
        elif det_visit and getattr(det_visit, "mejor_jugador", None):
            mejor_jugador = det_visit.mejor_jugador

        #
        # Si el reporte no contiene tabla Player Statistics, usar el resumen del partido
        #
        if not getattr(reporte, "jugadores", None):
            if partido is not None:
                self.añadir_partido(partido)
            return

        #
        # Jugadores (en Player Statistics los goles en propia puerta 'og' ya tienen Gls=0)
        #
        for jugador in reporte.jugadores:

            if jugador is None:
                continue

            stats = self._obtener_o_crear_jugador(
                nombre=jugador.nombre,
                equipo=jugador.equipo,
                posicion=getattr(jugador, "posicion", "")
            )

            if jugador.minutos > 0:
                stats.partidos += 1

            stats.minutos += jugador.minutos
            stats.paradas += jugador.paradas
            stats.entradas += jugador.entradas_ganadas
            stats.pases_clave += jugador.pases_clave
            stats.asistencias += jugador.asistencias
            stats.tiros += jugador.tiros
            stats.goles += jugador.goles
            stats.amarillas += jugador.amarillas
            stats.rojas += jugador.rojas

            stats.kab += jugador.kab
            stats.tab += jugador.tab
            stats.pab += jugador.pab
            stats.sab += jugador.sab

            if (
                mejor_jugador
                and jugador.nombre == mejor_jugador
            ):
                stats.mvp += 1

    # ---------------------------------------------------------

    def añadir_partido(self, partido):
        """
        Extrae estadísticas directamente del resumen de ronda ({ronda}.txt)
        cuando no existe o no se utiliza el reporte individual del partido.
        Los goles en propia puerta (og / autogol) NO suman al contador de goles.
        """
        if partido is None:
            return

        for evento in getattr(partido, "eventos", []):
            if not getattr(evento, "jugador", None):
                continue

            tipo_str = (
                evento.tipo.value
                if hasattr(evento.tipo, "value")
                else str(evento.tipo)
            ).lower().strip()

            # Regla: gol en propia puerta (og / autogol) NO sube al contador de goleadores
            if tipo_str == "autogol" or "og" in tipo_str:
                continue

            equipo_ev = getattr(evento, "equipo", None)
            if not isinstance(equipo_ev, Equipo):
                equipo_ev = partido.local

            if tipo_str in ("gol", "penalti"):
                stats = self._obtener_o_crear_jugador(
                    nombre=evento.jugador,
                    equipo=equipo_ev
                )
                stats.goles += 1

            elif tipo_str in ("expulsion", "roja", "doble_amarilla"):
                stats = self._obtener_o_crear_jugador(
                    nombre=evento.jugador,
                    equipo=equipo_ev
                )
                stats.rojas += 1

        # MVP desde el resumen de la ronda
        mvp_obj = getattr(partido, "mvp", None)
        if mvp_obj and getattr(mvp_obj, "jugador", None):
            nombre_eq_mvp = getattr(mvp_obj, "equipo", "")
            if partido.local and nombre_eq_mvp.lower() == partido.local.nombre.lower():
                eq_mvp = partido.local
            elif partido.visitante and nombre_eq_mvp.lower() == partido.visitante.nombre.lower():
                eq_mvp = partido.visitante
            else:
                cod = nombre_a_abreviatura(nombre_eq_mvp)
                eq_mvp = Equipo(nombre=nombre_eq_mvp, codigo=cod, escudo=f"{cod}.png")

            stats = self._obtener_o_crear_jugador(
                nombre=mvp_obj.jugador,
                equipo=eq_mvp
            )
            stats.mvp += 1

    # ---------------------------------------------------------

    def ranking(self, atributo, limite=10):

        filtrados = [
            j for j in self.jugadores.values()
            if getattr(j, atributo, 0) > 0
        ]

        return sorted(
            filtrados,
            key=lambda j: (getattr(j, atributo, 0), j.partidos, -j.minutos),
            reverse=True
        )[:limite]

    # ---------------------------------------------------------

    def goleadores(self, limite=10):
        return self.ranking("goles", limite)

    def asistentes(self, limite=10):
        return self.ranking("asistencias", limite)

    def tiros(self, limite=10):
        return self.ranking("tiros", limite)

    def paradas(self, limite=10):
        return self.ranking("paradas", limite)

    def entradas(self, limite=10):
        return self.ranking("entradas", limite)

    def pases_clave(self, limite=10):
        return self.ranking("pases_clave", limite)

    def minutos(self, limite=10):
        return self.ranking("minutos", limite)

    def amarillas(self, limite=10):
        return self.ranking("amarillas", limite)

    def rojas(self, limite=10):
        return self.ranking("rojas", limite)

    def mvp(self, limite=10):
        return self.ranking("mvp", limite)

    def kab(self, limite=10):
        return self.ranking("kab", limite)

    def tab(self, limite=10):
        return self.ranking("tab", limite)

    def pab(self, limite=10):
        return self.ranking("pab", limite)

    def sab(self, limite=10):
        return self.ranking("sab", limite)
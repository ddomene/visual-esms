class AcumuladorEstadisticas:

    def __init__(self):

        self.jugadores = {}

    def añadir_partido(self, reporte):

        for jugador in reporte.jugadores:

            self._acumular(jugador)

        self._contar_mvp(reporte)
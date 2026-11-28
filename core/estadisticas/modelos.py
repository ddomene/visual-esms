from core.parser.modelos import Equipo
from dataclasses import dataclass


@dataclass
class EstadisticasJugadorTemporada:

    nombre: str
    equipo: Equipo
    posicion: str = ""

    partidos: int = 0
    minutos: int = 0

    goles: int = 0
    asistencias: int = 0
    tiros: int = 0
    paradas: int = 0
    entradas: int = 0
    pases_clave: int = 0

    amarillas: int = 0
    rojas: int = 0

    kab: int = 0
    tab: int = 0
    pab: int = 0
    sab: int = 0

    mvp: int = 0
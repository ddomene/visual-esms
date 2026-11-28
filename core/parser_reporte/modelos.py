from dataclasses import dataclass, field
from enum import Enum
from core.parser.modelos import Equipo


# ---------------------------------------------------------
# Cabecera
# ---------------------------------------------------------

@dataclass
class Resultado:

    goles_local: int = 0
    goles_visitante: int = 0

    descanso_local: int = 0
    descanso_visitante: int = 0

    prorroga: bool = False

    penaltis: bool = False

    ganador: Equipo | None = None

    penaltis_local: int | None = None
    penaltis_visitante: int | None = None

@dataclass
class JugadorTitular:

    nombre: str = ""
    posicion: str = ""

@dataclass
class CabeceraReporte:

    competicion: str = ""
    fecha: str = ""
    local: Equipo | None = None
    visitante: Equipo | None = None
    entrenador_local: str = ""
    entrenador_visitante: str = ""
    tactica_local: str = ""
    tactica_visitante: str = ""
    estadio: str = ""
    arbitro: str = ""
    camiseta_local: str = ""
    camiseta_visitante: str = ""
    once_local: list[JugadorTitular] = field(default_factory=list)
    once_visitante: list[JugadorTitular] = field(default_factory=list)
    banquillo_local: list[JugadorTitular] = field(default_factory=list)
    banquillo_visitante: list[JugadorTitular] = field(default_factory=list)

# ---------------------------------------------------------
# Jugadores de la alineación
# ---------------------------------------------------------
@dataclass
class Jugador:

    nombre: str

    dorsal: int | None = None

    posicion: str = ""

    edad: int | None = None

@dataclass
class JugadorAlineacion:

    nombre: str = ""
    posicion: str = ""


# ---------------------------------------------------------
# Equipo durante el partido
# ---------------------------------------------------------

@dataclass
class EquipoReporte:

    equipo: Equipo

    entrenador: str = ""

    tactica: str = ""

    titulares: list[JugadorAlineacion] = field(default_factory=list)

    suplentes: list[JugadorAlineacion] = field(default_factory=list)


# ---------------------------------------------------------
# Evento narrado
# ---------------------------------------------------------

@dataclass
class EventoReporte:

    minuto: int = 0
    añadido: int = 0
    equipo: Equipo | None = None
    jugador: str = ""
    tipo: str = ""
    descripcion: str = ""
    lineas: list[str] = field(default_factory=list)


# ---------------------------------------------------------
# Estadísticas globales
# ---------------------------------------------------------
@dataclass
class EstadisticasEquipo:

    ocasiones: int = 0
    disparos: int = 0
    puerta: int = 0
    posesion: int = 0
    corners: int = 0
    amarillas: int = 0
    rojas: int = 0
    faltas: int = 0
    entradas: int = 0
    cambios: int = 0
    pases_clave: int = 0

@dataclass
class EstadisticasPartido:

    local: EstadisticasEquipo = field(default_factory=EstadisticasEquipo)
    visitante: EstadisticasEquipo = field(default_factory=EstadisticasEquipo)
    goles_local: int = 0
    goles_visitante: int = 0

# ---------------------------------------------------------
# Estadísticas individuales
# ---------------------------------------------------------

@dataclass
class EstadisticasJugador:

    equipo: Equipo | None = None

    nombre: str = ""

    posicion: str = ""

    # Skills
    st: int = 0
    tk: int = 0
    ps: int = 0
    sh: int = 0
    ag: int = 0

    # Partido
    minutos: int = 0
    paradas: int = 0
    entradas_ganadas: int = 0
    pases_clave: int = 0
    asistencias: int = 0
    tiros: int = 0
    goles: int = 0
    amarillas: int = 0
    rojas: int = 0

    # Bonus ESMS
    kab: int = 0
    tab: int = 0
    pab: int = 0
    sab: int = 0

@dataclass
class LanzamientoPenalti:

    equipo: Equipo

    jugador: str

    gol: bool

# ---------------------------------------------------------
# Reporte completo
# ---------------------------------------------------------
@dataclass
class DetallesEquipo:

    mejor_jugador: str = ""
    es_mvp_partido: bool = False
    goleadores: list[str] = field(default_factory=list)
    expulsados: list[str] = field(default_factory=list)
    amonestados: list[str] = field(default_factory=list)
    lesionados: list[str] = field(default_factory=list)


@dataclass
class ReportePartido:

    cabecera: CabeceraReporte = field(default_factory=CabeceraReporte)

    local: EquipoReporte | None = None

    visitante: EquipoReporte | None = None

    detalles_local: DetallesEquipo = field(default_factory=DetallesEquipo)

    detalles_visitante: DetallesEquipo = field(default_factory=DetallesEquipo)

    eventos: list[EventoReporte] = field(default_factory=list)

    estadisticas: EstadisticasPartido = field(default_factory=EstadisticasPartido)

    jugadores: list[EstadisticasJugador] = field(default_factory=list)

    penaltis: list[LanzamientoPenalti] = field(default_factory=list)


class TipoEvento(Enum):
    GOL = "gol"
    AUTOGOL = "autogol"
    AMARILLA = "amarilla"
    ROJA = "roja"
    CAMBIO = "cambio"
    PENALTI = "penalti"
    PARADA = "parada"
    CORNER = "corner"
    FUERA_JUEGO = "fuera_juego"
    LESION = "lesion"
    CAMBIO_POSICION = "cambio_posicion"
    OTRO = "otro"

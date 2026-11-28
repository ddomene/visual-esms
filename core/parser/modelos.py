from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from enum import Enum


# ==========================================================
# EQUIPO
# ==========================================================
@dataclass(frozen=True)
class Equipo:
    nombre: str
    codigo: str
    escudo: str

# ==========================================================
# EVENTOS
# ==========================================================

class TipoEvento(Enum):

    # Goles
    GOL = "gol"
    PENALTI = "penalti"
    AUTOGOL = "autogol"

    # Tarjetas
    AMARILLA = "amarilla"
    ROJA = "roja"
    EXPULSION = "expulsion"
    DOBLE_AMARILLA = "doble_amarilla"

    # Cambios
    CAMBIO = "cambio"

    # Lesiones
    LESION = "lesion"

    # VAR
    VAR = "var"

    # Balón parado
    CORNER = "corner"
    FALTA = "falta"
    PENALTI_PITADO = "penalti_pitado"

    # Partido
    KICK_OFF = "kick_off"
    HALF_TIME = "half_time"
    FULL_TIME = "full_time"

    # Otros
    MVP = "mvp"

@dataclass
class Evento:
    tipo: TipoEvento

    minuto: int
    añadido: int = 0

    equipo: str | None = None

    jugador: str | None = None

    asistente: str | None = None

    descripcion: str = ""

    datos: dict = field(default_factory=dict)


# ==========================================================
# MVP
# ==========================================================

@dataclass
class MVP:

    jugador: str
    equipo: str


# ==========================================================
# DESCANSO
# ==========================================================

@dataclass
class Descanso:

    local: int
    visitante: int

    @property
    def resultado(self):
        return f"{self.local}-{self.visitante}"


# ==========================================================
# PARTIDO
# ==========================================================

@dataclass
class Partido:

    # Equipos
    local: Equipo
    visitante: Equipo

    slug: str = ""

    # Información del torneo
    id: str = ""
    ronda: str = ""
    orden: int = 0

    # Resultado
    goles_local: int | None = None
    goles_visitante: int | None = None

    prorroga: bool = False
    penaltis: bool = False

    ganador: Optional[Equipo] = None
    descanso: Optional[Descanso] = None
    mvp: Optional[MVP] = None

    eventos: list[Evento] = field(default_factory=list)

    archivo_detalle: str | None = None

    # Árbol del torneo
    origenes: list["Partido"] = field(default_factory=list)
    siguiente: "Partido | None" = None
    
    @property
    def resultado(self):
        return f"{self.goles_local}-{self.goles_visitante}"

    @property
    def goles(self):
        return [
            e for e in self.eventos
            if e.tipo in (
                TipoEvento.GOL,
                TipoEvento.PENALTI,
                TipoEvento.AUTOGOL
            )
        ]
    
    @property
    def tarjetas(self):
        return [
            e for e in self.eventos
            if e.tipo in (
                TipoEvento.AMARILLA,
                TipoEvento.ROJA,
                TipoEvento.DOBLE_AMARILLA,
                TipoEvento.EXPULSION
            )
        ]

    @property
    def expulsiones(self):

        return [
            e for e in self.eventos
            if e.tipo == "expulsion"
        ]

    @property
    def goles_local_eventos(self):

        return [
            e for e in self.goles
            if e.equipo == self.local
        ]

    @property
    def goles_visitante_eventos(self):

        return [
            e for e in self.goles
            if e.equipo == self.visitante
        ]
    
    @property
    def cambios(self):
        return [
            e for e in self.eventos
            if e.tipo == TipoEvento.CAMBIO
        ]


    @property
    def lesiones(self):
        return [
            e for e in self.eventos
            if e.tipo == TipoEvento.LESION
        ]
    

    @property
    def jugado(self):
        return (
            self.goles_local is not None
            and self.goles_visitante is not None
        )
    
    @property
    def ganador_nombre(self):

        if self.ganador:
            return self.ganador.nombre

        return None
    
    @property
    def perdedor(self):

        if not self.ganador:
            return None

        if self.ganador == self.local:
            return self.visitante

        return self.local
    
    @property
    def ganador_local(self):

        return self.ganador == self.local
    
    @property
    def ganador_visitante(self):

        return self.ganador == self.visitante
    

    @property
    def equipos(self):
        return [self.local, self.visitante]
    
    @property
    def finalizado(self):

        return (
            self.goles_local is not None and
            self.goles_visitante is not None
        )
    
    @property
    def marcador(self):

        if not self.finalizado:
            return "-"

        return f"{self.goles_local}-{self.goles_visitante}"
    
    @property
    def nombre(self):

        return f"{self.local.nombre} - {self.visitante.nombre}"


# ==========================================================
# RONDA
# ==========================================================

@dataclass
class Ronda:

    nombre: str

    partidos: list[Partido] = field(default_factory=list)

    @property
    def numero_partidos(self):

        return len(self.partidos)


# ==========================================================
# COMPETICION
# ==========================================================

@dataclass
class Competicion:

    nombre: str

    rondas: list[Ronda] = field(default_factory=list)

    def obtener_ronda(self, nombre):

        for ronda in self.rondas:

            if ronda.nombre == nombre:
                return ronda

        return None

    @property
    def numero_rondas(self):

        return len(self.rondas)

    @property
    def numero_partidos(self):

        return sum(
            len(r.partidos)
            for r in self.rondas
        )
from dataclasses import dataclass, field

from core.parser.modelos import Partido


@dataclass
class BracketLado:
    rondas: dict[str, list[Partido]] = field(default_factory=dict)


@dataclass
class Bracket:

    izquierda: BracketLado = field(default_factory=BracketLado)

    derecha: BracketLado = field(default_factory=BracketLado)

    final: Partido | None = None
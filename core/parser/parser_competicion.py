from pathlib import Path

from core.parser.modelos import Competicion
from core.parser.parser_ronda import ParserRonda


class ParserCompeticion:

    def __init__(self, equipos_liga):

        self.parser_ronda = ParserRonda(equipos_liga)

    # ---------------------------------------------------------

    def parsear(self, carpeta_competicion, incluir_rondas=None) -> Competicion:
        from core.season_service import season_path

        carpeta = season_path(carpeta_competicion)

        competicion = Competicion(
            nombre=carpeta.name
        )

        if not carpeta.exists():
            return competicion

        orden = {
            "Previa": 0,
            "Dieciseisavos": 1,
            "Octavos": 2,
            "Cuartos": 3,
            "Semifinales": 4,
            "Semis": 4,
            "Final": 5
        }

        carpetas = [c for c in carpeta.iterdir() if c.is_dir()]
        if incluir_rondas:
            carpetas = [c for c in carpetas if c.name in incluir_rondas]
        else:
            # Por defecto filtrar solo carpetas reconocidas del cuadro eliminatorio
            carpetas = [c for c in carpetas if c.name in orden]

        carpetas.sort(key=lambda c: orden.get(c.name, 999))

        for carpeta_ronda in carpetas:

            ronda = self.parser_ronda.parsear(carpeta_ronda)

            competicion.rondas.append(ronda)

        # NUEVO
        self._conectar_partidos(competicion)

        return competicion
    
    def _conectar_partidos(self, competicion):

        #
        # Limpiar relaciones
        #
        for ronda in competicion.rondas:
            for partido in ronda.partidos:
                partido.siguiente = None
                partido.origenes.clear()

        rondas = competicion.rondas

        #
        # Conectar ronda a ronda
        #
        for i in range(len(rondas) - 1):

            ronda_actual = sorted(
                rondas[i].partidos,
                key=lambda p: p.orden
            )

            ronda_siguiente = sorted(
                rondas[i + 1].partidos,
                key=lambda p: p.orden
            )

            if not ronda_actual or not ronda_siguiente:
                continue

            # Cada partido de la ronda siguiente recibe
            # los partidos de la ronda actual según qué equipos clasificaron
            # o por posición estructural.
            #
            factor = len(ronda_actual) // len(ronda_siguiente) if len(ronda_siguiente) > 0 else 1

            def _cod(eq):
                if not eq:
                    return ""
                return getattr(eq, "codigo", None) or getattr(eq, "id", None) or str(eq).lower()

            for j, partido in enumerate(ronda_actual):
                destino = None
                cod_ganador = _cod(partido.ganador)
                cod_local = _cod(partido.local)
                cod_vis = _cod(partido.visitante)

                # 1. Buscar en ronda siguiente por ganador del partido
                if cod_ganador:
                    for p_sig in ronda_siguiente:
                        if _cod(p_sig.local) == cod_ganador or _cod(p_sig.visitante) == cod_ganador:
                            destino = p_sig
                            break

                # 2. Si no hay ganador explícito, buscar por participantes
                if not destino and (cod_local or cod_vis):
                    for p_sig in ronda_siguiente:
                        c_sig_l = _cod(p_sig.local)
                        c_sig_v = _cod(p_sig.visitante)
                        if (cod_local and (c_sig_l == cod_local or c_sig_v == cod_local)) or \
                           (cod_vis and (c_sig_l == cod_vis or c_sig_v == cod_vis)):
                            destino = p_sig
                            break

                # 3. Fallback por posición tradicional
                if not destino and factor > 0 and (j // factor) < len(ronda_siguiente):
                    destino = ronda_siguiente[j // factor]

                if destino:
                    partido.siguiente = destino
                    if partido not in destino.origenes:
                        destino.origenes.append(partido)

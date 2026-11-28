from core.bracket.bracket import Bracket, BracketLado
from core.parser.modelos import Partido


class bracket_builder:

    def __init__(self, competicion):
        self.competicion = competicion

    def _agrupar_eliminatorias(self, partidos):
        """
        Si una ronda es a doble partido (existen enfrentamientos A vs B y B vs A),
        agrupa cada par en un único objeto Partido con el marcador global para el cuadro.
        Si es a partido único, devuelve la lista original.
        """
        partidos_ordenados = sorted(partidos, key=lambda p: p.orden)
        usados = set()
        eliminatorias = []

        for i, p1 in enumerate(partidos_ordenados):
            if i in usados:
                continue

            cod_l1 = getattr(p1.local, "codigo", None)
            cod_v1 = getattr(p1.visitante, "codigo", None)

            pareja_idx = None
            if cod_l1 and cod_v1:
                for j in range(i + 1, len(partidos_ordenados)):
                    if j in usados:
                        continue
                    p2 = partidos_ordenados[j]
                    cod_l2 = getattr(p2.local, "codigo", None)
                    cod_v2 = getattr(p2.visitante, "codigo", None)
                    if cod_l2 == cod_v1 and cod_v2 == cod_l1:
                        pareja_idx = j
                        break

            if pareja_idx is not None:
                p2 = partidos_ordenados[pareja_idx]
                usados.add(i)
                usados.add(pareja_idx)

                # Usamos el local de la vuelta (p2) como primer equipo del cruce
                eq_top = p2.local
                eq_bot = p2.visitante
                goles_top = (p2.goles_local or 0) + (p1.goles_visitante or 0)
                goles_bot = (p2.goles_visitante or 0) + (p1.goles_local or 0)

                ganador = None
                if goles_top > goles_bot:
                    ganador = eq_top
                elif goles_bot > goles_top:
                    ganador = eq_bot
                else:
                    ganador = p2.ganador or p1.ganador

                eliminatoria = Partido(
                    local=eq_top,
                    visitante=eq_bot,
                    slug=p2.slug or p1.slug,
                    id=p1.id,
                    ronda=p1.ronda,
                    orden=len(eliminatorias) + 1,
                    goles_local=goles_top,
                    goles_visitante=goles_bot,
                    prorroga=p2.prorroga or p1.prorroga,
                    penaltis=p2.penaltis or p1.penaltis,
                    ganador=ganador,
                    archivo_detalle=p2.archivo_detalle or p1.archivo_detalle
                )
                eliminatorias.append(eliminatoria)
            else:
                usados.add(i)
                eliminatorias.append(p1)

        return eliminatorias

    def construir(self):

        bracket = Bracket()

        final = self._buscar_final()

        tiene_doble_partido = any(
            len(self._agrupar_eliminatorias(r.partidos)) != len(r.partidos)
            for r in (self.competicion.rondas if self.competicion else [])
            if r.partidos
        )

        if final and not tiene_doble_partido:
            bracket.final = final

            if len(final.origenes) > 0:
                self._rellenar(
                    final.origenes[0],
                    bracket.izquierda
                )

            if len(final.origenes) > 1:
                self._rellenar(
                    final.origenes[1],
                    bracket.derecha
                )

        else:
            rondas_con_partidos = [r for r in self.competicion.rondas if r.partidos]
            if not rondas_con_partidos:
                return bracket

            ronda_anterior_partidos = None
            for r in rondas_con_partidos:
                if r.nombre.lower() == "final":
                    ties = self._agrupar_eliminatorias(r.partidos)
                    if ties:
                        bracket.final = ties[0]
                    continue

                partidos = self._agrupar_eliminatorias(r.partidos)

                if ronda_anterior_partidos and len(ronda_anterior_partidos) > len(partidos):
                    partidos = self._alinear_partidos_con_ronda_anterior(partidos, ronda_anterior_partidos)

                ronda_anterior_partidos = partidos

                mitad = len(partidos) // 2

                if mitad == 0:
                    for partido in partidos:
                        bracket.izquierda.rondas.setdefault(r.nombre, []).append(partido)
                else:
                    for partido in partidos[:mitad]:
                        bracket.izquierda.rondas.setdefault(r.nombre, []).append(partido)

                    for partido in partidos[mitad:]:
                        bracket.derecha.rondas.setdefault(r.nombre, []).append(partido)

        self._ordenar(bracket)

        return bracket

    def _alinear_partidos_con_ronda_anterior(self, partidos_actuales, partidos_anteriores):
        """
        Ordena los partidos de la ronda actual (ej: Cuartos o Semifinales)
        para que cada cruce se ubique en el slot del cuadro que corresponde a
        los equipos clasificados de la ronda anterior (ej: Octavos o Cuartos).
        """
        if not partidos_anteriores or not partidos_actuales:
            return partidos_actuales

        num_ant = len(partidos_anteriores)
        num_act = len(partidos_actuales)
        if num_act == 0 or num_ant % num_act != 0:
            return partidos_actuales

        factor = num_ant // num_act

        def _obtener_codigo(equipo):
            return getattr(equipo, "codigo", None) or getattr(equipo, "id", None) or str(equipo).lower()

        # Mapear cada código de equipo a su índice de partido en la ronda anterior
        equipo_a_indice_ant = {}
        for idx_ant, p_ant in enumerate(partidos_anteriores):
            if p_ant.ganador:
                c_gan = _obtener_codigo(p_ant.ganador)
                if c_gan:
                    equipo_a_indice_ant[c_gan] = idx_ant
            if p_ant.local:
                c_l = _obtener_codigo(p_ant.local)
                if c_l and c_l not in equipo_a_indice_ant:
                    equipo_a_indice_ant[c_l] = idx_ant
            if p_ant.visitante:
                c_v = _obtener_codigo(p_ant.visitante)
                if c_v and c_v not in equipo_a_indice_ant:
                    equipo_a_indice_ant[c_v] = idx_ant

        slots_ocupados = {}
        partidos_sin_slot = []

        for p_act in partidos_actuales:
            cod_l = _obtener_codigo(p_act.local) if p_act.local else None
            cod_v = _obtener_codigo(p_act.visitante) if p_act.visitante else None

            idx_l = equipo_a_indice_ant.get(cod_l)
            idx_v = equipo_a_indice_ant.get(cod_v)

            slots_candidatos = []
            if idx_l is not None:
                slots_candidatos.append(idx_l // factor)
            if idx_v is not None:
                slots_candidatos.append(idx_v // factor)

            slot_elegido = None
            if slots_candidatos:
                for s in slots_candidatos:
                    if s not in slots_ocupados and 0 <= s < num_act:
                        slot_elegido = s
                        break

            if slot_elegido is not None and slot_elegido not in slots_ocupados:
                slots_ocupados[slot_elegido] = p_act
            else:
                partidos_sin_slot.append(p_act)

        partidos_alineados = []
        for s in range(num_act):
            if s in slots_ocupados:
                partidos_alineados.append(slots_ocupados[s])
            elif partidos_sin_slot:
                partidos_alineados.append(partidos_sin_slot.pop(0))

        if partidos_sin_slot:
            partidos_alineados.extend(partidos_sin_slot)

        for i, p in enumerate(partidos_alineados):
            p.orden = i + 1

        return partidos_alineados

    def _rellenar(self, partido, lado):

        if partido is None:
            return

        lado.rondas.setdefault(
            partido.ronda,
            []
        ).append(partido)

        for origen in partido.origenes:
            self._rellenar(origen, lado)

    def _buscar_final(self):
        """
        Devuelve la final si la competición ya la tiene creada.
        """
        if not self.competicion or not self.competicion.rondas:
            return None

        for ronda in self.competicion.rondas:
            if ronda.nombre.lower() == "final" and len(ronda.partidos) == 1:
                return ronda.partidos[0]

        ultima_ronda = self.competicion.rondas[-1]

        if len(ultima_ronda.partidos) == 1 and ultima_ronda.nombre.lower() == "final":
            return ultima_ronda.partidos[0]

        return None

    def _ordenar(self, bracket):

        orden_rondas = {
            ronda.nombre: i
            for i, ronda in enumerate(self.competicion.rondas)
        }

        for lado in (bracket.izquierda, bracket.derecha):

            # Ordenar partidos dentro de cada ronda
            for partidos in lado.rondas.values():
                partidos.sort(key=lambda p: p.orden)

            # Ordenar las rondas según el orden de la competición
            lado.rondas = dict(
                sorted(
                    lado.rondas.items(),
                    key=lambda x: orden_rondas.get(x[0], 999)
                )
            )

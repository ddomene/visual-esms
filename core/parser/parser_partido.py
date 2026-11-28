import re
from pathlib import Path
from core.parser.modelos import Partido, Evento, Descanso, MVP, Ronda, Competicion, Equipo
from core.constants import (
    equipos_liga,
    nombre_a_abreviatura,
    limpiar_texto_indebida,
    detectar_indebida_partido,
    aplicar_regla_indebida,
    extraer_marcador_linea_resumen,
)

class ParserPartido:

    ANCHO_ESMS = 92
    MITAD_ESMS = ANCHO_ESMS // 2

    def parsear(self, texto: str, archivo_detalle=None) -> Partido:
        """
        Convierte el bloque de texto de un partido en un objeto Partido.
        """

        # Conservamos todos los espacios porque sirven para
        # identificar la columna local y visitante.
        lineas = [
            linea.rstrip("\n")
            for linea in texto.splitlines()
                if linea.strip()
        ]

        if not lineas:
            raise ValueError("El bloque del partido está vacío.")

        linea_resultado = lineas[0]

        partido = self._parsear_resultado(linea_resultado)

        partido.archivo_detalle = archivo_detalle

        if partido.goles_local is None or partido.goles_visitante is None:
            return partido

        self._parsear_eventos(
            partido,
            lineas,
            linea_resultado
        )

        self._parsear_descanso(
            partido,
            lineas
        )

        self._parsear_mvp(
            partido,
            lineas
        )

        self._parsear_penaltis(
            partido,
            lineas
        )

        # Verificar si en cualquier línea del bloque o en el archivo de reporte individual aparece alineación indebida
        cod_loc = getattr(partido.local, "codigo", None)
        cod_vis = getattr(partido.visitante, "codigo", None)
        infractor = getattr(partido, "_infractor_indebida", None)
        if not infractor:
            infractor = detectar_indebida_partido(lineas, cod_loc, cod_vis)
        if not infractor and archivo_detalle:
            try:
                p_det = Path(archivo_detalle)
                if p_det.exists():
                    txt_det = p_det.read_text(encoding="utf-8", errors="ignore")
                    infractor = detectar_indebida_partido(txt_det, cod_loc, cod_vis)
            except Exception:
                pass

        if infractor in ("local", "visitante"):
            partido.goles_local, partido.goles_visitante = aplicar_regla_indebida(
                partido.goles_local,
                partido.goles_visitante,
                infractor
            )
            partido.penaltis = False
            partido.prorroga = False
            partido.ganador = None

        avisos = self._validar(partido)

        # Cuando implementemos el atributo avisos
        # partido.avisos = avisos

        self._calcular_ganador(partido)

        return partido
        
    def _calcular_ganador(self, partido: Partido):
        if partido.goles_local is None or partido.goles_visitante is None:
            partido.ganador = None
            return

        if partido.goles_local > partido.goles_visitante:
            partido.ganador = partido.local

        elif partido.goles_visitante > partido.goles_local:
            partido.ganador = partido.visitante

    # ---------------------------------------------------------

    def _parsear_resultado(self, linea: str) -> Partido:
        """
        Ejemplos:

        FC Barcelona 4 - 1 Real Madrid CF

        CA Osasuna 1 - 2 Real Zaragoza    AET

        UD Las Palmas - Real Valladolid (partido programado)
        """

        parsed = extraer_marcador_linea_resumen(linea)
        if not parsed:
            # Soporte para partidos programados sin marcador jugado (ej: "UD Las Palmas - Real Valladolid")
            m_sep = re.split(r"\s+(?:-|vs\.?)\s+", linea.strip(), maxsplit=1, flags=re.IGNORECASE)
            if len(m_sep) == 2:
                nombre_loc_raw = m_sep[0].strip()
                nombre_vis_raw = m_sep[1].strip()
                cod_local = nombre_a_abreviatura(nombre_loc_raw)
                cod_visitante = nombre_a_abreviatura(nombre_vis_raw)
                if cod_local and cod_visitante:
                    from core.constants import EQUIPOS
                    nom_local = EQUIPOS.get(cod_local, nombre_loc_raw)
                    nom_vis = EQUIPOS.get(cod_visitante, nombre_vis_raw)
                    equipo_local = Equipo(
                        nombre=nom_local,
                        codigo=cod_local,
                        escudo=f"{cod_local}.png"
                    )
                    equipo_visitante = Equipo(
                        nombre=nom_vis,
                        codigo=cod_visitante,
                        escudo=f"{cod_visitante}.png"
                    )
                    partido = Partido(
                        local=equipo_local,
                        visitante=equipo_visitante,
                        slug=f"{cod_local}_{cod_visitante}",
                        goles_local=None,
                        goles_visitante=None,
                        prorroga=False,
                        penaltis=False
                    )
                    partido._infractor_indebida = None
                    return partido

            raise ValueError(
                f"No se pudo interpretar el resultado:\n{linea}"
            )

        nombre_local, goles_local, goles_visitante, nombre_visitante, prorroga, infractor = parsed

        cod_local = nombre_a_abreviatura(nombre_local)
        cod_visitante = nombre_a_abreviatura(nombre_visitante)

        equipo_local = Equipo(
            nombre=nombre_local,
            codigo=cod_local,
            escudo=f"{cod_local}.png"
        )

        equipo_visitante = Equipo(
            nombre=nombre_visitante,
            codigo=cod_visitante,
            escudo=f"{cod_visitante}.png"
        )

        partido = Partido(
            local=equipo_local,
            visitante=equipo_visitante,

            slug=f"{equipo_local.codigo}_{equipo_visitante.codigo}",
            
            goles_local=goles_local,
            goles_visitante=goles_visitante,

            prorroga=prorroga,
            penaltis=False
        )
        partido._infractor_indebida = infractor
        return partido

    # ---------------------------------------------------------
    def _parsear_eventos(
        self,
        partido: Partido,
        lineas: list[str],
        linea_resultado: str
    ):
        """
        Parsea los eventos del resumen ESMS.

        La salida de ESMS está maquetada en dos columnas:
        - Izquierda  -> Equipo local
        - Derecha    -> Equipo visitante

        El equipo se determina por la posición horizontal del evento.
        """

        ANCHO_ESMS = 92
        MITAD_ESMS = ANCHO_ESMS // 2

        patron = re.compile(
            r'([A-Za-z0-9_\-\.]+)\s*\(([^)]*)\)'
        )

        for linea in lineas[1:]:

            if not linea.strip():
                continue

            texto = linea.rstrip()

            texto_lower = texto.lower()

            # Líneas que no contienen eventos
            if (
                texto_lower.startswith("ht:")
                or "man of the match" in texto_lower
                or "win on penalties" in texto_lower
                or "indebid" in texto_lower
            ):
                continue

            #
            # Buscar todos los eventos de la línea
            #

            for match in patron.finditer(texto):

                jugador = match.group(1).strip()
                contenido = match.group(2).strip().lower()

                #
                # Determinar equipo por posición horizontal
                #

                equipo = (
                    partido.local
                    if match.start() < MITAD_ESMS
                    else partido.visitante
                )

                #
                # Expulsión
                #

                m = re.match(
                    r"sent off\s+(\d+)",
                    contenido
                )

                if m:

                    partido.eventos.append(
                        Evento(
                            tipo="expulsion",
                            jugador=jugador,
                            minuto=int(m.group(1)),
                            equipo=equipo
                        )
                    )

                    continue

                #
                # Gol / Penalti / Autogol
                #

                m = re.match(
                    r"([\d,\s]+)(?:\s+(pen|og))?$",
                    contenido
                )

                if not m:
                    continue

                minutos_raw = m.group(1)
                modificador = m.group(2)

                if modificador == "pen":
                    tipo = "penalti"
                elif modificador == "og":
                    tipo = "autogol"
                else:
                    tipo = "gol"

                for min_item in minutos_raw.split(","):
                    min_item = min_item.strip()
                    if min_item.isdigit():
                        partido.eventos.append(
                            Evento(
                                tipo=tipo,
                                jugador=jugador,
                                minuto=int(min_item),
                                equipo=equipo
                            )
                        )

    def _parsear_evento(
        self,
        partido,
        texto,
        equipo,
        patron_gol,
        patron_expulsion
    ):

        if self._parsear_expulsion(
            partido,
            texto,
            equipo,
            patron_expulsion
        ):
            return

        if self._parsear_gol(
            partido,
            texto,
            equipo,
            patron_gol
        ):
            return

    def _parsear_gol(
        self,
        partido: Partido,
        texto: str,
        equipo: str,
        patron_gol
    ) -> bool:

        m = patron_gol.match(texto)

        if not m:
            return False

        tipo = "gol"

        if m.group(3):

            extra = m.group(3).lower()

            if extra == "pen":
                tipo = "penalti"

            elif extra == "og":
                tipo = "autogol"

        partido.eventos.append(

            Evento(
                jugador=m.group(1).strip(),
                minuto=int(m.group(2)),
                tipo=tipo,
                equipo=equipo
            )

        )

        return True
    
    def _parsear_expulsion(
        self,
        partido: Partido,
        texto: str,
        equipo: str,
        patron_expulsion
    ) -> bool:

        m = patron_expulsion.match(texto)

        if not m:
            return False

        partido.eventos.append(

            Evento(
                jugador=m.group(1).strip(),
                minuto=int(m.group(2)),
                tipo="expulsion",
                equipo=equipo
            )

        )

        return True
    
    def _parsear_penaltis(
        self,
        partido: Partido,
        lineas: list[str]
    ):

        patron = re.compile(
            r"^(.*?) win on penalties$",
            re.IGNORECASE
        )

        for linea in lineas:

            m = patron.match(linea.strip())

            if not m:
                continue

            partido.penaltis = True

            #
            # Regla del simulador:
            # Si hay penaltis siempre hubo prórroga.
            #

            partido.prorroga = True

            nombre_ganador = m.group(1).strip()
            cod_ganador = nombre_a_abreviatura(nombre_ganador)
            if nombre_ganador == partido.local.nombre or (cod_ganador and cod_ganador == partido.local.codigo):
                partido.ganador = partido.local
            elif nombre_ganador == partido.visitante.nombre or (cod_ganador and cod_ganador == partido.visitante.codigo):
                partido.ganador = partido.visitante

            return
        
    def _parsear_descanso(
        self,
        partido: Partido,
        lineas: list[str]
    ) -> None:

        patron = re.compile(
            r"^HT:\s*(\d+)\s*-\s*(\d+)$",
            re.IGNORECASE
        )

        for linea in lineas:

            m = patron.match(linea.strip())

            if not m:
                continue

            partido.descanso = Descanso(
                local=int(m.group(1)),
                visitante=int(m.group(2))
            )

            return
    
    def _parsear_mvp(
        self,
        partido: Partido,
        lineas: list[str]
    ) -> None:

        patron = re.compile(
            r"^(.*?)\s+\((.*?)\)\s+\(man of the match\)$",
            re.IGNORECASE
        )

        for linea in lineas:

            m = patron.match(linea.strip())

            if not m:
                continue

            partido.mvp = MVP(
                jugador=m.group(1).strip(),
                equipo=limpiar_texto_indebida(m.group(2).strip())
            )

            return
    
    def _validar(self, partido: Partido):
        if partido.goles_local is None or partido.goles_visitante is None:
            return []

        avisos = []

        #
        # Contar goles reales
        #

        goles_local = 0
        goles_visitante = 0

        for evento in partido.eventos:

            if evento.tipo not in ("gol", "penalti", "autogol"):
                continue

            #
            # Un autogol suma al rival
            #

            if evento.tipo == "autogol":

                if evento.equipo == partido.local:
                    goles_visitante += 1
                else:
                    goles_local += 1

            else:

                if evento.equipo == partido.local:
                    goles_local += 1
                else:
                    goles_visitante += 1

        #
        # Comprobar marcador
        #

        if goles_local != partido.goles_local:

            avisos.append(
                f"Goles del local incorrectos ({goles_local} != {partido.goles_local})"
            )

        if goles_visitante != partido.goles_visitante:

            avisos.append(
                f"Goles del visitante incorrectos ({goles_visitante} != {partido.goles_visitante})"
            )

        #
        # Si hubo penaltis siempre hubo prórroga
        #

        if partido.penaltis and not partido.prorroga:

            avisos.append(
                "Un partido con penaltis debe marcarse también como prórroga."
            )

        #
        # Debe existir MVP
        #

        if partido.mvp is None:

            avisos.append(
                "El partido no tiene MVP."
            )

        #
        # Debe existir descanso
        #

        if partido.descanso is None:

            avisos.append(
                "El partido no tiene resultado al descanso."
            )

        return avisos

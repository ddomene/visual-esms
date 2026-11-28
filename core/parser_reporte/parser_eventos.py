import re
import unicodedata
from core.parser_reporte.modelos import EventoReporte


def _sin_acentos(texto: str) -> str:
    if not texto:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    ).lower()


class ParserEventos:

    # Soporta tanto "Min. 3 :(alm) Texto" como "Min. 3 : Texto" (con o sin tiempo añadido)
    PATRON_EVENTO = re.compile(
        r"^Min\.\s*(\d+)(?:\+(\d+))?\s*:\s*(?:\(([a-z]{3})\))?\s*(.+)$",
        re.IGNORECASE
    )

    PATRON_DESCANSO = re.compile(
        r"^Resultado al descanso\s*:\s*(.+)$",
        re.IGNORECASE
    )

    def __init__(self, equipos_liga):
        self.equipos_liga = equipos_liga

    def parsear(self, reporte, lineas):
        inicio = self._buscar_inicio(lineas)
        if inicio is None:
            return

        fin = self._buscar_fin(lineas, inicio)

        mapa_jugadores = self._construir_mapa_jugadores(reporte)
        eventos_acta = self._construir_eventos_acta(reporte)

        indice = inicio
        while indice < fin:
            linea_strip = lineas[indice].strip()

            # Capturar marcador de descanso como hito en la línea temporal
            m_ht = self.PATRON_DESCANSO.match(linea_strip)
            if m_ht:
                ev_ht = EventoReporte(
                    minuto=45,
                    añadido=0,
                    equipo=None,
                    jugador="",
                    tipo="descanso",
                    descripcion=f"Descanso del encuentro: {self._normalizar(m_ht.group(1).strip())}",
                    lineas=[]
                )
                reporte.eventos.append(ev_ht)
                indice += 1
                continue

            if not linea_strip.startswith("Min."):
                indice += 1
                continue

            evento, indice = self._parsear_evento(
                lineas,
                indice,
                fin,
                reporte,
                mapa_jugadores,
                eventos_acta
            )

            if evento:
                reporte.eventos.append(evento)

    def _construir_mapa_jugadores(self, reporte) -> dict:
        """Mapea nombre_jugador.lower() -> (nombre_original, Equipo)."""
        mapa = {}
        loc = reporte.cabecera.local
        vis = reporte.cabecera.visitante

        for j in (reporte.cabecera.once_local + reporte.cabecera.banquillo_local):
            if j.nombre and loc:
                mapa[j.nombre.lower()] = (j.nombre, loc)

        for j in (reporte.cabecera.once_visitante + reporte.cabecera.banquillo_visitante):
            if j.nombre and vis:
                mapa[j.nombre.lower()] = (j.nombre, vis)

        for j in reporte.jugadores:
            if j.nombre and j.equipo:
                mapa[j.nombre.lower()] = (j.nombre, j.equipo)

        return mapa

    def _construir_eventos_acta(self, reporte) -> dict:
        """
        Extrae del acta oficial (Detalles del partido) los minutos exactos de
        goles, rojas, amarillas y lesiones para reforzar la clasificación del relato.
        """
        acta = {
            "goles": [],       # (minuto, jugador_lower, equipo, es_pen, es_og)
            "rojas": [],       # (minuto, jugador_lower, equipo)
            "amarillas": [],   # (minuto, jugador_lower, equipo)
            "lesiones": []     # (minuto, jugador_lower, equipo)
        }

        pares = [
            (reporte.detalles_local, reporte.cabecera.local),
            (reporte.detalles_visitante, reporte.cabecera.visitante)
        ]

        for det, eq in pares:
            if not det or not eq:
                continue

            for item in det.goleadores:
                m = re.match(r"^([A-Za-z0-9_\-\.]+)\s*\(([^)]+)\)", item.strip())
                if m:
                    jug = m.group(1).strip().lower()
                    for tok in m.group(2).split(","):
                        tok_s = tok.strip().lower()
                        m_min = re.match(r"^(\d+)(?:\s*(pen|og))?", tok_s)
                        if m_min:
                            minuto = int(m_min.group(1))
                            mod = m_min.group(2) or ""
                            acta["goles"].append((minuto, jug, eq, mod == "pen", mod == "og"))

            for item in det.expulsados:
                m = re.match(r"^([A-Za-z0-9_\-\.]+)\s*\((\d+)\)", item.strip())
                if m:
                    acta["rojas"].append((int(m.group(2)), m.group(1).strip().lower(), eq))

            for item in det.amonestados:
                m = re.match(r"^([A-Za-z0-9_\-\.]+)\s*\(([^)]+)\)", item.strip())
                if m:
                    jug = m.group(1).strip().lower()
                    for tok in m.group(2).split(","):
                        if tok.strip().isdigit():
                            acta["amarillas"].append((int(tok.strip()), jug, eq))

            for item in det.lesionados:
                m = re.match(r"^([A-Za-z0-9_\-\.]+)\s*\((\d+)\)", item.strip())
                if m:
                    acta["lesiones"].append((int(m.group(2)), m.group(1).strip().lower(), eq))

        return acta

    def _buscar_inicio(self, lineas):
        for i, linea in enumerate(lineas):
            if linea.strip().startswith("Min."):
                return i
        return None

    def _buscar_fin(self, lineas, inicio):
        for i in range(inicio, len(lineas)):
            s = lineas[i].strip()
            s_low = s.lower()
            if (
                s_low.startswith("match details")
                or s_low.startswith("detalles del partido")
                or s_low.startswith("player statistics")
                or s_low.startswith("estadísticas del partido")
                or s_low.startswith("estad sticas del partido")
                or s_low.startswith("estadisticas del partido")
            ):
                return i
        return len(lineas)

    def _parsear_evento(self, lineas, indice, fin, reporte, mapa_jugadores, eventos_acta):
        linea_actual = lineas[indice].strip()
        m = self.PATRON_EVENTO.match(linea_actual)
        if not m:
            return None, indice + 1

        evento = EventoReporte()
        evento.minuto = int(m.group(1))
        evento.añadido = int(m.group(2) or 0)

        codigo = (m.group(3) or "").lower()
        if codigo:
            evento.equipo = self._buscar_equipo(codigo, reporte)

        texto_principal = self._limpiar_fragmentos_foro(m.group(4).strip())
        texto_principal = self._normalizar(texto_principal)

        # Identificar si la primera palabra es un jugador conocido
        partes = texto_principal.split(maxsplit=1)
        primer_token = partes[0] if partes else ""
        clave_token = primer_token.rstrip(",.:;!").lower()

        if clave_token in mapa_jugadores:
            nom_orig, eq_jug = mapa_jugadores[clave_token]
            evento.jugador = nom_orig
            if not evento.equipo:
                evento.equipo = eq_jug
            evento.descripcion = partes[1] if len(partes) > 1 else ""
        else:
            evento.jugador = ""
            evento.descripcion = texto_principal

        # Leer sub-líneas ("...") del evento
        indice += 1
        tenia_icono_foro = False

        while indice < fin:
            raw_sub = lineas[indice].strip()
            if not raw_sub:
                indice += 1
                continue

            if raw_sub.startswith("Min.") or raw_sub.startswith("***") or self.PATRON_DESCANSO.match(raw_sub):
                break

            if "..." in raw_sub:
                if ".gif" in raw_sub.lower() or "[img]" in raw_sub.lower():
                    tenia_icono_foro = True
                despues_puntos = raw_sub.split("...", 1)[1].strip()
                despues_puntos = self._limpiar_fragmentos_foro(despues_puntos)
                despues_puntos = self._normalizar(despues_puntos)
                if despues_puntos:
                    evento.lineas.append(despues_puntos)

            indice += 1

        # Resolver equipo si aún no se determinó
        if not evento.equipo:
            self._resolver_equipo_por_contexto(evento, reporte, mapa_jugadores)

        # Clasificar el tipo de evento y pulir líneas de exclamación ("!!")
        self._clasificar(evento, reporte, mapa_jugadores, eventos_acta, tenia_icono_foro)

        return evento, indice

    def _resolver_equipo_por_contexto(self, evento, reporte, mapa_jugadores):
        texto_total = " ".join([evento.jugador, evento.descripcion] + evento.lineas)
        texto_norm = _sin_acentos(texto_total)
        desc_norm = _sin_acentos(evento.descripcion)

        loc = reporte.cabecera.local
        vis = reporte.cabecera.visitante

        # 1. ¿Menciona explícitamente el nombre de uno de los equipos al inicio?
        if loc and _sin_acentos(loc.nombre) in desc_norm:
            evento.equipo = loc
            return
        if vis and _sin_acentos(vis.nombre) in desc_norm:
            evento.equipo = vis
            return

        # 2. Jugadores mencionados en el cuerpo del evento
        tokens = re.findall(r"[A-Za-z0-9_\-\.]+", texto_total)
        for tok in tokens:
            t_low = tok.lower()
            if t_low in mapa_jugadores:
                nom_orig, eq_jug = mapa_jugadores[t_low]
                evento.equipo = eq_jug
                return

        if loc and _sin_acentos(loc.nombre) in texto_norm:
            evento.equipo = loc
        elif vis and _sin_acentos(vis.nombre) in texto_norm:
            evento.equipo = vis

    def _buscar_equipo(self, codigo, reporte):
        if reporte.cabecera.local and reporte.cabecera.local.codigo.lower() == codigo:
            return reporte.cabecera.local
        if reporte.cabecera.visitante and reporte.cabecera.visitante.codigo.lower() == codigo:
            return reporte.cabecera.visitante
        return None

    def _limpiar_fragmentos_foro(self, texto: str) -> str:
        texto = re.sub(r"\[img\].*?\[/img\]", "", texto, flags=re.IGNORECASE)
        texto = re.sub(r'^[^\s]*\.gif"[^>]*>\s*', "", texto, flags=re.IGNORECASE)
        texto = re.sub(r'<[^>]+>', "", texto)
        return texto.strip()

    def _normalizar(self, texto: str) -> str:
        reemplazos = {
            "c rner": "córner",
            "C rner": "Córner",
            "C RNER": "CÓRNER",
            "c rners": "córners",
            "ubicaci n": "ubicación",
            "bal n": "balón",
            "balon": "balón",
            "posesi n": "posesión",
            "informaci n": "información",
            "acci n": "acción",
            "lejan a": "lejanía",
            "Terror fico": "Terrorífico",
            "sonr e": "sonríe",
            "t ctica": "táctica",
            "t cnico": "técnico",
            "direcci n": "dirección",
            "pu o": "puño",
            "valent a": "valentía",
            "est tico": "estético",
            "a adir": "añadir",
            "a adido": "añadido",
            "l nea": "línea",
            "cent metros": "centímetros",
            "Sab a": "Sabía",
            "sab a": "sabía",
            "capit n": "capitán",
            "g rgaras": "gárgaras",
            "podr ": "podrá ",
            "presi n": "presión",
            "fin simo": "finísimo",
            "dur simo": "durísimo",
            "rapid simo": "rapidísimo",
            "fot grafo": "fotógrafo",
            "mercanc as": "mercancías",
            "moment neo": "momentáneo",
            "Sit a": "Sitúa",
            "extra a": "extraña",
            "merec a": "merecía",
            "porter a": "portería",
            "pr ximos": "próximos",
            "r pidamente": "rápidamente",
            "posici n": "posición",
            "l mite": "límite",
            " ltima": " última",
            " ltimo": " último",
            "m s ": "más ",
            "Est ": "Está ",
            "est ": "está ",
            "f sico": "físico",
            "Qu ": "¡Qué ",
            "qu ": "qué ",
            "t o": "tío",
            "m a": "mía",
            " rea": " área",
            "peque a": "pequeña",
            "C mo": "¿Cómo",
            "c mo": "cómo",
            "atr s": "atrás",
            "hac a": "hacía",
            "c nones": "cánones",
            "demostraci n": "demostración",
            "f cilmente": "fácilmente",
            "Incre ble": "¡Increíble",
            "incre ble": "increíble",
            "F tbol": "Fútbol",
            "f tbol": "fútbol",
            "par n": "parón",
            "entrar ": "entrará ",
            "sustitu do": "sustituido",
            "p blico": "público",
            "ense a": "enseña",
            "env a": "envía",
            "t nel": "túnel",
            "S lo": "Sólo",
            "s lo": "sólo",
            "hab a": "había",
            "Sali ": "Salió ",
            "sali ": "salió ",
            "pr cticamente": "prácticamente",
            " rbitro": " árbitro",
            "el ctrico": "eléctrico",
            "precisi n": "precisión",
            "amonestaci n": "amonestación",
            "visi n": "visión",
            "electr nico": "electrónico",
            "jugar ": "jugará ",
            "travesa o": "travesaño",
            "compa ero": "compañero",
            "agarr n": "agarrón",
            "c sped": "césped",
            "Tendr ": "Tendrá ",
            "Deber ": "Deberá ",
            "pu etazo": "puñetazo",
            "marcar ": "marcará ",
            "parec a": "parecía",
            "deber a": "debería",
            "Evit ": "Evitó ",
            "evit ": "evitó ",
            "tac n": "tacón",
        }

        for origen, destino in reemplazos.items():
            texto = texto.replace(origen, destino)

        texto = re.sub(r"\s+", " ", texto)
        return texto.strip()

    def _clasificar(self, evento, reporte, mapa_jugadores, eventos_acta, tenia_icono_foro=False):
        partes_texto = [evento.jugador, evento.descripcion] + evento.lineas
        texto_completo = " ".join(p for p in partes_texto if p)
        texto_low = texto_completo.lower()

        # 1. ¿Es un GOL?
        # 1a. Coincidencia directa con el acta de goleadores en el mismo minuto
        for item_g in list(eventos_acta.get("goles", [])):
            min_g, jug_g, eq_g, is_pen, is_og_acta = item_g
            if abs(min_g - evento.minuto) <= 1 and jug_g in texto_low:
                evento.equipo = eq_g
                nom_autor = mapa_jugadores[jug_g][0] if jug_g in mapa_jugadores else jug_g
                es_og = is_og_acta or "propia puerta" in texto_low or "su arco" in texto_low or "autogol" in texto_low
                evento.tipo = "autogol" if es_og else "gol"
                etiqueta_gol = f"¡GOOOOOL de {nom_autor}!" if not es_og else f"¡Autogol de {nom_autor}!"
                self._reemplazar_exclamacion_vacia(evento, etiqueta_gol)
                eventos_acta["goles"].remove(item_g)
                return

        # 1b. En ESMS los goles terminan con una línea "... EquipoA X-Y EquipoB ..."
        tiene_marcador_final = False
        if evento.lineas:
            ultima = evento.lineas[-1]
            if re.search(r"\b\d+\s*-\s*\d+\b.*?\.\.\.\s*$", ultima):
                tiene_marcador_final = True

        if (
            tiene_marcador_final
            or "goool" in texto_low
            or "gooool" in texto_low
            or "manda en el luminoso" in texto_low
        ):
            es_og = "propia puerta" in texto_low or "su arco" in texto_low or "autogol" in texto_low
            evento.tipo = "autogol" if es_og else "gol"
            self._reemplazar_exclamacion_vacia(evento, "¡GOOOOOL!")
            # Si coincide con un gol del acta, consumirlo para evitar duplicaciones
            for item_g in list(eventos_acta.get("goles", [])):
                if abs(item_g[0] - evento.minuto) <= 2:
                    eventos_acta["goles"].remove(item_g)
                    break
            return

        # 2. ¿Es un CAMBIO (Sustitución)?
        patrones_cambio = [
            "reemplaza a",
            "sustituye a",
            "substituye a",
            "entra en el campo en lugar de",
            "entrará en lugar de",
            "entrar en lugar de",
            "entra por",
            "va a ser sustituido",
            "va a ser sustitu",
            "confirmado! hay cambio",
        ]
        if any(p in texto_low for p in patrones_cambio):
            evento.tipo = "cambio"
            return

        # 3. ¿Es una TARJETA ROJA (Expulsión)?
        for item_r in list(eventos_acta.get("rojas", [])):
            min_r, jug_r, eq_r = item_r
            if abs(min_r - evento.minuto) <= 1 and jug_r in texto_low:
                evento.tipo = "roja"
                evento.equipo = eq_r
                nom_exp = mapa_jugadores[jug_r][0] if jug_r in mapa_jugadores else jug_r
                self._reemplazar_exclamacion_vacia(evento, f"¡TARJETA ROJA para {nom_exp}! Expulsado del terreno de juego")
                eventos_acta["rojas"].remove(item_r)
                return

        if (
            "tarjeta roja" in texto_low
            or "segunda amarilla" in texto_low
            or "segunda !" in texto_low
            or "a las duchas" in texto_low
            or ("cabezazo" in texto_low and tenia_icono_foro)
        ):
            evento.tipo = "roja"
            self._reemplazar_exclamacion_vacia(evento, "¡TARJETA ROJA! Expulsado del terreno de juego")
            return

        # 4. ¿Es una TARJETA AMARILLA (Amonestación)?
        for item_a in list(eventos_acta.get("amarillas", [])):
            min_a, jug_a, eq_a = item_a
            if abs(min_a - evento.minuto) <= 1 and jug_a in texto_low:
                evento.tipo = "amarilla"
                evento.equipo = eq_a
                nom_amo = mapa_jugadores[jug_a][0] if jug_a in mapa_jugadores else jug_a
                self._reemplazar_exclamacion_vacia(evento, f"¡TARJETA AMARILLA para {nom_amo}! Amonestación arbitral")
                eventos_acta["amarillas"].remove(item_a)
                return

        frases_amarilla = [
            "tarjeta amarilla",
            "amarilla!!",
            "simple amonestación",
            "medir un pocos sus acciones",
            "medir un poco sus acciones",
            "calmarse un poco a partir de ahora",
            "calmarse un poquito",
            "rigurosas de la historia",
            "enseña la amarilla",
            "muestra la amarilla",
        ]
        if any(f in texto_low for f in frases_amarilla):
            evento.tipo = "amarilla"
            self._reemplazar_exclamacion_vacia(evento, "¡TARJETA AMARILLA! Amonestación arbitral")
            return

        # 5. ¿Es una LESIÓN?
        for min_l, jug_l, eq_l in eventos_acta.get("lesiones", []):
            if abs(min_l - evento.minuto) <= 1 and jug_l in texto_low:
                evento.tipo = "lesion"
                evento.equipo = eq_l
                nom_les = mapa_jugadores[jug_l][0] if jug_l in mapa_jugadores else jug_l
                self._reemplazar_exclamacion_vacia(evento, f"¡LESIÓN de {nom_les}! No puede continuar en el partido")
                return

        if "lesionado" in texto_low or "camilla" in texto_low or "no puede continuar" in texto_low:
            evento.tipo = "lesion"
            return

        # 6. ¿Es PENALTI?
        if "penalti" in texto_low or "punto fatídico" in texto_low:
            evento.tipo = "penalti"
            return

        # 7. ¿Es CAMBIO TÁCTICO?
        frases_tactica = [
            "jugará ahora",
            "jugar ahora",
            "pasen a jugar",
            "va a cambiar a",
            "reestructura sus filas",
            "pasar a jugar",
            "decide que es el momento de pasar a",
        ]
        if any(f in texto_low for f in frases_tactica):
            evento.tipo = "cambio_posicion"
            return

        # 8. ¿Es CÓRNER?
        if "córner" in texto_low or "corner" in texto_low:
            evento.tipo = "corner"
            return

        # 9. ¿Es PARADA / OCASIÓN CLARA?
        frases_parada = [
            "gran parada",
            "detiene el remate",
            "atrapa la pelota",
            "al palo!",
            "larguero",
            "travesaño",
            "saca el balón de encima",
            "vuela sobre la línea",
            "salva bajo palos",
            "evitó el gol",
        ]
        if any(f in texto_low for f in frases_parada):
            evento.tipo = "parada"
            return

        evento.tipo = "jugada"

    def _reemplazar_exclamacion_vacia(self, evento, texto_reemplazo: str):
        nuevas = []
        for l in evento.lineas:
            if re.match(r"^!+\s*$", l.strip()):
                nuevas.append(texto_reemplazo)
            else:
                nuevas.append(l)
        evento.lineas = nuevas

import re
from core.constants import nombre_a_abreviatura, equipos_liga as EQUIPOS_LIGA_DEFAULT, DIAS, MESES
from core.parser.modelos import Equipo
from core.parser_reporte.modelos import JugadorTitular


class ParserCabecera:

    POSICIONES = {"GK", "DF", "DM", "MF", "AM", "FW", "SUB"}

    def __init__(self, equipos_liga=None):
        self.equipos_liga = equipos_liga or EQUIPOS_LIGA_DEFAULT

    def parsear(self, reporte, lineas, archivo_stem=""):
        cabecera = reporte.cabecera

        self._parsear_cabecera_principal(cabecera, lineas, archivo_stem)
        self._parsear_entrenadores(cabecera, lineas)
        self._parsear_estadio(cabecera, lineas)
        self._parsear_arbitro(cabecera, lineas)
        self._parsear_once_inicial(cabecera, lineas)

    def _formatear_fecha(self, texto: str) -> str:
        if not texto:
            return ""
        try:
            partes = texto.strip().split()
            if len(partes) >= 3:
                dia_semana, mes, dia = partes[0], partes[1], partes[2]
                dia_num = int(re.sub(r"\D", "", dia))
                if dia_semana in DIAS and mes in MESES:
                    return f"{DIAS[dia_semana]}, {dia_num} de {MESES[mes]}"
        except Exception:
            pass
        return texto.strip()

    def _crear_equipo(self, nombre: str, codigo_forzado: str = "") -> Equipo:
        codigo = codigo_forzado or nombre_a_abreviatura(nombre) or ""
        nombre_final = nombre
        if codigo and codigo in self.equipos_liga:
            nombre_final = self.equipos_liga[codigo].get("nombre", nombre)
        return Equipo(
            nombre=nombre_final,
            codigo=codigo,
            escudo=f"{codigo}.png" if codigo else "default.png"
        )

    def _parsear_cabecera_principal(self, cabecera, lineas, archivo_stem=""):
        # 1. Formato estándar: "LaLiga Hypermotion, UD Almeria vs. SD Eibar (Mon Oct 19)"
        patron = re.compile(
            r"^(?:(.*?),\s+)?(.*?)\s+vs\.?\s+(.*?)(?:\s+\((.*?)\))?$",
            re.IGNORECASE
        )

        for linea in lineas[:15]:
            s = linea.strip()
            if not s or "|" in s:
                continue
            if " vs" not in s.lower():
                continue
            m = patron.match(s)
            if not m:
                continue

            comp_raw = (m.group(1) or "").strip()
            nombre_local = (m.group(2) or "").strip()
            nombre_visitante = (m.group(3) or "").strip()
            fecha_raw = (m.group(4) or "").strip()

            cod_loc = nombre_a_abreviatura(nombre_local)
            cod_vis = nombre_a_abreviatura(nombre_visitante)
            if cod_loc and cod_vis:
                cabecera.competicion = comp_raw or "Partido Oficial Visual ESMS"
                cabecera.fecha = self._formatear_fecha(fecha_raw)
                cabecera.local = self._crear_equipo(nombre_local, cod_loc)
                cabecera.visitante = self._crear_equipo(nombre_visitante, cod_vis)
                cabecera.camiseta_local = f"{cabecera.local.codigo}1"
                cabecera.camiseta_visitante = f"{cabecera.visitante.codigo}2"
                return

        # 2. Fallback: detectar equipos en la primera línea con "|" ("UD Almeria | SD Eibar")
        for linea in lineas[:20]:
            if "|" not in linea:
                continue
            izq, der = [x.strip() for x in linea.split("|", 1)]
            cod_loc = nombre_a_abreviatura(izq)
            cod_vis = nombre_a_abreviatura(der)
            if cod_loc and cod_vis and cod_loc != cod_vis:
                cabecera.competicion = cabecera.competicion or "Partido Oficial Visual ESMS"
                cabecera.local = self._crear_equipo(izq, cod_loc)
                cabecera.visitante = self._crear_equipo(der, cod_vis)
                cabecera.camiseta_local = f"{cabecera.local.codigo}1"
                cabecera.camiseta_visitante = f"{cabecera.visitante.codigo}2"
                return

        # 3. Fallback: desde "Resultado final : Equipo A X - Y Equipo B"
        for linea in lineas:
            if "resultado final" in linea.lower():
                m = re.search(
                    r"resultado final\s*:\s*(.*?)\s+\d+\s*-\s*\d+\s+(.*?)(?:\s+AET)?$",
                    linea.strip(),
                    re.IGNORECASE
                )
                if m:
                    izq, der = m.group(1).strip(), m.group(2).strip()
                    cod_loc = nombre_a_abreviatura(izq)
                    cod_vis = nombre_a_abreviatura(der)
                    if cod_loc and cod_vis:
                        cabecera.competicion = cabecera.competicion or "Partido Oficial Visual ESMS"
                        cabecera.local = self._crear_equipo(izq, cod_loc)
                        cabecera.visitante = self._crear_equipo(der, cod_vis)
                        cabecera.camiseta_local = f"{cabecera.local.codigo}1"
                        cabecera.camiseta_visitante = f"{cabecera.visitante.codigo}2"
                        return

        # 4. Fallback final: desde el nombre del archivo (ej. alm_eib)
        if archivo_stem and "_" in archivo_stem:
            partes = archivo_stem.lower().split("_")
            if len(partes) == 2 and partes[0] in self.equipos_liga and partes[1] in self.equipos_liga:
                c1, c2 = partes[0], partes[1]
                cabecera.competicion = cabecera.competicion or "Partido Oficial Visual ESMS"
                cabecera.local = self._crear_equipo(self.equipos_liga[c1]["nombre"], c1)
                cabecera.visitante = self._crear_equipo(self.equipos_liga[c2]["nombre"], c2)
                cabecera.camiseta_local = f"{c1}1"
                cabecera.camiseta_visitante = f"{c2}2"

    def _coincide_equipo(self, texto: str, equipo: Equipo | None) -> bool:
        if not texto or not equipo:
            return False
        t = texto.strip()
        if t.lower() == equipo.nombre.lower():
            return True
        cod = nombre_a_abreviatura(t)
        return bool(cod and cod == equipo.codigo)

    def _parsear_entrenadores(self, cabecera, lineas):
        if not cabecera.local or not cabecera.visitante:
            return

        for i, linea in enumerate(lineas[:25]):
            if "|" not in linea:
                continue

            izquierda, derecha = linea.split("|", 1)

            if self._coincide_equipo(izquierda, cabecera.local) and self._coincide_equipo(derecha, cabecera.visitante):
                if i + 1 < len(lineas) and "|" in lineas[i + 1]:
                    tacticas = lineas[i + 1].split("|", 1)
                    cabecera.tactica_local = tacticas[0].strip()
                    cabecera.tactica_visitante = tacticas[1].strip()

                if i + 2 < len(lineas) and "|" in lineas[i + 2]:
                    entrenadores = lineas[i + 2].split("|", 1)
                    cabecera.entrenador_local = entrenadores[0].strip()
                    cabecera.entrenador_visitante = entrenadores[1].strip()
                return

    def _parsear_arbitro(self, cabecera, lineas):
        for linea in lineas[:45]:
            texto = linea.strip()
            m = re.match(r"^(?:[aá]?rbitro\d*|referee)\s*:\s*(.+)$", texto, re.IGNORECASE)
            if m:
                arb = m.group(1).strip()
                # Eliminar hashes residuales (ej: YVF98Y0, 7be1Lzq)
                arb = re.sub(r"\s+[A-Za-z0-9]{6,10}$", "", arb).strip()
                arb = arb.replace("(Espa a)", "(España)").replace("(Espana)", "(España)")
                arb = re.sub(r"espa[\w\ufffd\?]*", "España", arb, flags=re.IGNORECASE)
                arb = arb.replace("Arag n", "Aragón").replace("Hern ndez", "Hernández")
                arb = arb.replace("Mart nez", "Martínez").replace("S nchez", "Sánchez")
                arb = arb.replace("Gonz lez", "González").replace("D az", "Díaz")
                arb = arb.replace("G mez", "Gómez").replace("L pez", "López")
                cabecera.arbitro = arb
                return

    def _parsear_estadio(self, cabecera, lineas):
        for linea in lineas:
            texto = linea.strip()
            if texto.lower().startswith("campo") or texto.lower().startswith("stadium"):
                if ":" in texto:
                    val = texto.split(":", 1)[1].strip()
                    # Eliminar hashes residuales (ej: YVF98Y0, 7be1Lzq, KM4lSMO)
                    val = re.sub(r"\s+[A-Za-z0-9]{6,10}$", "", val).strip()
                    cabecera.estadio = val
                    return

    def _parsear_once_inicial(self, cabecera, lineas):
        leyendo_suplentes = False
        encontrado_alguno = False

        for linea in lineas[:45]:
            if "|" not in linea:
                if encontrado_alguno and (
                    linea.strip().startswith("Min.")
                    or "rbitro:" in linea.lower()
                    or "referee:" in linea.lower()
                ):
                    break
                continue

            izquierda, derecha = linea.split("|", 1)

            if not izquierda.strip() and not derecha.strip():
                continue

            jugador_local = self._parsear_jugador(izquierda)
            jugador_visitante = self._parsear_jugador(derecha)

            if not jugador_local and not jugador_visitante:
                continue

            encontrado_alguno = True

            if (
                (jugador_local and jugador_local.posicion == "SUB")
                or (jugador_visitante and jugador_visitante.posicion == "SUB")
            ):
                leyendo_suplentes = True

            if jugador_local:
                if leyendo_suplentes or jugador_local.posicion == "SUB":
                    cabecera.banquillo_local.append(jugador_local)
                else:
                    cabecera.once_local.append(jugador_local)

            if jugador_visitante:
                if leyendo_suplentes or jugador_visitante.posicion == "SUB":
                    cabecera.banquillo_visitante.append(jugador_visitante)
                else:
                    cabecera.once_visitante.append(jugador_visitante)

    def _parsear_jugador(self, texto):
        texto = texto.strip()
        if not texto:
            return None

        partes = texto.split()
        if len(partes) < 2:
            return None

        if partes[-1] in self.POSICIONES:
            return JugadorTitular(
                nombre=" ".join(partes[:-1]),
                posicion=partes[-1]
            )

        if partes[0] in self.POSICIONES:
            return JugadorTitular(
                nombre=" ".join(partes[1:]),
                posicion=partes[0]
            )

        return None

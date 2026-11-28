import re
from pathlib import Path
from collections import Counter
from datetime import datetime
from core.season_service import season_path
from core.constants import equipos_liga, traducir_equipos
from core.player_service import foto_jugador
from core.carrusel_service import CONFIG_COMPETICIONES, listar_jornadas_disponibles, normalizar_competicion_slug
from core.parser.modelos import Partido
from core.parser.parser_ronda import ParserRonda
from core.parser_reporte.parser_reporte import ParserReporte
from core.parser_reporte.modelos import TipoEvento


def _limpiar_nombre(nombre: str) -> str:
    if not nombre:
        return ""
    clean = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', str(nombre))
    return clean.replace("_", " ").strip()


# Mapa opcional de estadios personalizados por código de club (vacío por defecto para ser 100% agnóstico de liga).
# Si un club no está en este mapa, todas las vistas generan automáticamente "Estadio de <Nombre del Club>".
ESTADIOS_LFV: dict[str, str] = {}


def limpiar_texto_hash(texto: str) -> str:
    """Elimina códigos o hashes residuales (ej: YVF98Y0, 7be1Lzq) y artefactos de texto."""
    if not texto:
        return ""
    s = str(texto).strip()
    # Eliminar código alfanumérico final tipo hash (ej: ' YVF98Y0', ' 7be1Lzq', ' KM4lSMO')
    s = re.sub(r'\s+[A-Za-z0-9]{6,10}$', '', s).strip()
    s = s.replace("Espaa", "España").replace("espaaa", "España")
    return s


def formatear_nombre_ronda(ronda_raw: str) -> str:
    """Devuelve un nombre periodístico limpio (ej: 'Jornada 19' o 'Cuartos de Final (Ida)')."""
    if not ronda_raw:
        return "Jornada 1"
    limpio = limpiar_texto_hash(ronda_raw)
    m = re.match(r'^[jJ](?:ornada)?\s*(\d+)', limpio, re.IGNORECASE)
    if m:
        return f"Jornada {m.group(1)}"
    low = limpio.lower()
    if "octav" in low:
        if "ida" in low: return "Octavos de Final (Ida)"
        if "vuelt" in low: return "Octavos de Final (Vuelta)"
        return "Octavos de Final"
    if "cuart" in low:
        if "ida" in low: return "Cuartos de Final (Ida)"
        if "vuelt" in low: return "Cuartos de Final (Vuelta)"
        return "Cuartos de Final"
    if "semif" in low:
        if "ida" in low: return "Semifinales (Ida)"
        if "vuelt" in low: return "Semifinales (Vuelta)"
        return "Semifinales"
    if "final" in low:
        return "Gran Final"
    if "previa" in low:
        return "Ronda Previa"
    if "diecis" in low:
        return "Dieciseisavos de Final"
    return limpio


_RONDAS_IDA_VUELTA_FEDERACION = ("Octavos", "Cuartos", "Semifinales")


def _localizar_carpeta_ronda(carpetas: list[str], ronda_str: str) -> Path | None:
    """
    Localiza la carpeta de una jornada o ronda de forma robusta e insensible a mayúsculas/minúsculas,
    garantizando compatibilidad total entre sistemas Linux (PythonAnywhere) y Windows.
    """
    if not ronda_str:
        return None
    r_limpio = str(ronda_str).strip()
    variaciones = [r_limpio, r_limpio.upper(), r_limpio.capitalize(), r_limpio.lower()]
    variaciones = list(dict.fromkeys(variaciones))

    carpetas_ampliadas = list(carpetas or [])
    for b in list(carpetas_ampliadas):
        partes = b.split("/")
        if len(partes) == 2:
            carpetas_ampliadas.append(f"{partes[0]}/{partes[1].capitalize()}")
            carpetas_ampliadas.append(f"{partes[0]}/{partes[1].lower()}")
    carpetas_ampliadas = list(dict.fromkeys(carpetas_ampliadas))

    # 1. Búsqueda directa por candidatos
    for base_rel in carpetas_ampliadas:
        for r_cand in variaciones:
            cand = season_path(f"{base_rel}/{r_cand}")
            if cand.exists() and cand.is_dir():
                return cand

    # 2. Búsqueda insensible dentro de carpetas base
    for base_rel in carpetas_ampliadas:
        base_p = season_path(base_rel)
        if base_p.exists() and base_p.is_dir():
            for child in base_p.iterdir():
                if child.is_dir() and child.name.lower() == r_limpio.lower():
                    return child

    # 3. Fallback global en competiciones/
    base_comp = season_path("competiciones")
    if base_comp.exists() and base_comp.is_dir():
        for comp_dir in base_comp.iterdir():
            if comp_dir.is_dir():
                for child in comp_dir.iterdir():
                    if child.is_dir() and child.name.lower() == r_limpio.lower():
                        return child

    return None


def _desglosar_ronda_prensa(comp_slug: str, ronda_slug: str) -> tuple[str, str | None]:
    if normalizar_competicion_slug(comp_slug) != "federacion":
        return ronda_slug, None

    match = re.fullmatch(
        r"(Octavos|Cuartos|Semifinales)-(Ida|Vuelta)",
        ronda_slug,
        re.IGNORECASE,
    )
    if not match:
        return ronda_slug, None
    nombre_ronda = next(
        nombre for nombre in _RONDAS_IDA_VUELTA_FEDERACION
        if nombre.lower() == match.group(1).lower()
    )
    return nombre_ronda, match.group(2).lower()


def _obtener_partidos_por_tramo_ida_vuelta(
    carpeta_ronda: Path,
) -> tuple[list[Partido], list[Partido]] | None:
    if not carpeta_ronda.is_dir():
        return None

    ronda = ParserRonda(equipos_liga).parsear(carpeta_ronda)
    partidos = sorted(ronda.partidos, key=lambda partido: partido.orden)
    if len(partidos) < 2 or len(partidos) % 2:
        return None

    mitad = len(partidos) // 2
    partidos_ida, partidos_vuelta = partidos[:mitad], partidos[mitad:]
    for ida, vuelta in zip(partidos_ida, partidos_vuelta):
        cod_loc_ida = getattr(ida.local, "codigo", None)
        cod_vis_ida = getattr(ida.visitante, "codigo", None)
        cod_loc_vuelta = getattr(vuelta.local, "codigo", None)
        cod_vis_vuelta = getattr(vuelta.visitante, "codigo", None)
        if (cod_loc_ida, cod_vis_ida) != (cod_vis_vuelta, cod_loc_vuelta):
            return None
    return partidos_ida, partidos_vuelta


def listar_ediciones_prensa(comp_slug: str) -> list[dict]:
    comp_slug = normalizar_competicion_slug(comp_slug)
    jornadas = listar_jornadas_disponibles(comp_slug)
    if comp_slug != "federacion":
        return jornadas

    carpetas = CONFIG_COMPETICIONES[comp_slug]["carpetas"]
    ediciones = []
    for jornada in jornadas:
        nombre_ronda = jornada["clave"]
        if nombre_ronda not in _RONDAS_IDA_VUELTA_FEDERACION:
            ediciones.append(jornada)
            continue

        carpeta_ronda = _localizar_carpeta_ronda(carpetas, nombre_ronda)
        partidos_por_tramo = (
            _obtener_partidos_por_tramo_ida_vuelta(carpeta_ronda)
            if carpeta_ronda else None
        )
        if not partidos_por_tramo:
            partidos_por_tramo = ([], [])

        for nombre_tramo, partidos in zip(("Ida", "Vuelta"), partidos_por_tramo):
            disponible = any(
                partido.archivo_detalle and Path(partido.archivo_detalle).is_file()
                for partido in partidos
            )
            ediciones.append({
                "clave": f"{nombre_ronda}-{nombre_tramo}",
                "numero": jornada["numero"],
                "etiqueta": f"{nombre_ronda} - {nombre_tramo.upper()}",
                "disponible": disponible,
            })
    return ediciones


def extraer_numero_edicion(ronda_raw: str) -> str:
    m = re.search(r'\d+', str(ronda_raw or ""))
    return m.group(0) if m else "1"


def resolver_estadio_partido(estadio_raw: str, cod_local: str, nombre_local: str) -> str:
    """
    Si el reporte tiene como estadio una jornada con hash (ej: 'Jornada 19 YVF98Y0'),
    o viene vacío/inválido, devuelve el estadio auténtico oficial del club local.
    """
    cod = (cod_local or "").lower().strip()
    estadio_oficial = ESTADIOS_LFV.get(cod)

    if not estadio_raw:
        return estadio_oficial or (f"Estadio de {nombre_local}" if nombre_local else "Estadio Municipal")

    limpio = limpiar_texto_hash(estadio_raw)
    low = limpio.lower()
    palabras_ronda = [
        "jornada", "octavos", "cuartos", "semifinal", "final", "previa",
        "dieciseisavos", "ida", "vuelta", "round", "playoff", "playout"
    ]
    if any(p in low for p in palabras_ronda):
        return estadio_oficial or (f"Estadio de {nombre_local}" if nombre_local else "Estadio Municipal")

    if len(limpio) < 4:
        return estadio_oficial or (f"Estadio de {nombre_local}" if nombre_local else "Estadio Municipal")

    return limpio


def limpiar_arbitro(arbitro_raw: str) -> str:
    if not arbitro_raw:
        return "Comité Técnico Arbitral"
    s = arbitro_raw.replace("_", " ").strip()
    s = re.sub(r'\s+[A-Za-z0-9]{6,10}$', '', s).strip()
    s = s.replace("(Espa a)", "").replace("(Espana)", "").replace("(Espaa)", "")
    s = re.sub(r'\(.*?\)', '', s).strip()
    s = re.sub(r'espa[\w\ufffd\?]*', '', s, flags=re.IGNORECASE).strip()
    return s.strip() or "Comité Técnico Arbitral"


def generar_ficha_tecnica(
    reporte,
    local_nom: str,
    vis_nom: str,
    cod_l: str,
    cod_v: str,
    estadio: str,
    arbitro: str,
    goles_detallados: list[dict],
    expulsados: list[str],
    lesionados: list[str]
) -> dict:
    cab = reporte.cabecera
    titulares_l = [j.nombre.replace("_", " ") for j in cab.once_local] if cab.once_local else []
    titulares_v = [j.nombre.replace("_", " ") for j in cab.once_visitante] if cab.once_visitante else []
    banquillo_l = [j.nombre.replace("_", " ") for j in cab.banquillo_local] if cab.banquillo_local else []
    banquillo_v = [j.nombre.replace("_", " ") for j in cab.banquillo_visitante] if cab.banquillo_visitante else []

    amonestados_l = [_limpiar_nombre(j) for j in reporte.detalles_local.amonestados]
    amonestados_v = [_limpiar_nombre(j) for j in reporte.detalles_visitante.amonestados]

    lesionados_l = list(reporte.detalles_local.lesionados or [])
    lesionados_v = list(reporte.detalles_visitante.lesionados or [])
    expulsados_l = list(reporte.detalles_local.expulsados or [])
    expulsados_v = list(reporte.detalles_visitante.expulsados or [])

    seed_num = (len(local_nom) * 1337 + int(reporte.estadisticas.goles_local) * 411) % 15000
    aforo_base = 24000 if cod_l in ["rma", "fcb", "atm", "ath", "bet", "sev", "val", "rso"] else 14000
    espectadores = aforo_base + seed_num

    return {
        "estadio": estadio,
        "arbitro": arbitro,
        "espectadores": f"{espectadores:,}".replace(",", "."),
        "titulares_local": titulares_l,
        "titulares_visitante": titulares_v,
        "banquillo_local": banquillo_l,
        "banquillo_visitante": banquillo_v,
        "entrenador_local": cab.entrenador_local or f"Mister {local_nom}",
        "entrenador_visitante": cab.entrenador_visitante or f"Mister {vis_nom}",
        "goles": goles_detallados,
        "amonestados_local": amonestados_l,
        "amonestados_visitante": amonestados_v,
        "lesionados_local": lesionados_l,
        "lesionados_visitante": lesionados_v,
        "expulsados_local": expulsados_l,
        "expulsados_visitante": expulsados_v,
        "expulsados": [_limpiar_nombre(e) for e in expulsados],
        "lesionados": [_limpiar_nombre(l) for l in lesionados],
    }


def generar_editorial_director(
    comp_slug: str,
    ronda_slug: str,
    partidos: list[dict],
    subidon: dict,
    batacazo: dict,
    balon_oro: dict,
    tabla_clasificacion: dict = None,
) -> dict:
    """
    Redacta la columna de opinión ('La Firma Editorial') con tono periodístico real,
    analítico y mesurado, hilando las tendencias tácticas y competitivas de la fecha.
    """
    nom_ronda = formatear_nombre_ronda(ronda_slug)
    cfg = CONFIG_COMPETICIONES.get(normalizar_competicion_slug(comp_slug), {})
    nom_comp = cfg.get("nombre", "la competición")
    es_liga = bool(cfg.get("es_liga", True))

    total_partidos = len(partidos)
    total_goles = sum(p["local"]["goles"] + p["visitante"]["goles"] for p in partidos)
    promedio_goles = round(total_goles / max(total_partidos, 1), 2)

    victorias_loc = sum(1 for p in partidos if p["local"]["goles"] > p["visitante"]["goles"])
    victorias_vis = sum(1 for p in partidos if p["visitante"]["goles"] > p["local"]["goles"])
    empates = total_partidos - victorias_loc - victorias_vis
    margen_minimo = sum(1 for p in partidos if abs(p["local"]["goles"] - p["visitante"]["goles"]) == 1)
    porterias_cero = sum(
        (1 if p["local"]["goles"] == 0 else 0) + (1 if p["visitante"]["goles"] == 0 else 0)
        for p in partidos
    )

    portada = partidos[0] if partidos else None
    lider = tabla_clasificacion.get("lider") if tabla_clasificacion else None
    mayor_subida = tabla_clasificacion.get("mayor_subida") if tabla_clasificacion else None

    semilla = sum(ord(c) for c in f"{comp_slug}{ronda_slug}") + total_goles * 13 + victorias_loc * 7 + victorias_vis * 11

    # 1. Titular y subtítulo de la columna de opinión
    if lider and subidon.get("equipo") == lider.get("nombre"):
        titulares = [
            f"La regularidad de {lider['nombre']} marca el paso en {nom_ronda}",
            f"Autoridad en la cima y eficacia en las áreas al paso por la {nom_ronda}",
        ]
        subtitulo_ed = (
            f"El líder refuerza su candidatura con goles mientras la jornada confirma que cada detalle táctico pesa en la tabla."
        )
    elif victorias_vis > victorias_loc and victorias_vis >= 3:
        titulares = [
            f" Una {nom_ronda} sin complejos lejos de casa",
            f"El oficio visitante altera los guiones en la {nom_ronda}",
        ]
        subtitulo_ed = (
            f"Hasta {victorias_vis} triunfos a domicilio reflejan la madurez de los bloques que saben penalizar los espacios al contragolpe."
        )
    elif margen_minimo + empates >= max(total_partidos - 2, 2):
        titulares = [
            f"El valor de los pequeños detalles en la {nom_ronda}",
            f"Igualdad máxima y lectura fina de los partidos en {nom_comp}",
        ]
        subtitulo_ed = (
            f"Con la mayoría de los duelos resueltos por márgenes estrechos, el orden posicional y el acierto puntual dictaron sentencia."
        )
    elif promedio_goles >= 3.0 and subidon.get("marcador"):
        titulares = [
            f"Vocación ofensiva y contundencia con el sello de {subidon['equipo']}",
            f"Las áreas mandan en una {nom_ronda} de ritmo abierto ({promedio_goles} goles por partido)",
        ]
        subtitulo_ed = (
            f"Los ataques se impusieron a las defensas en una fecha de {total_goles} tantos donde destacó el {subidon['marcador']} de {subidon['equipo']}."
        )
    elif subidon.get("marcador"):
        titulares = [
            f"Certeza en las áreas y golpe de autoridad de {subidon['equipo']} en la {nom_ronda}",
            f"Lo que nos deja la {nom_ronda}: eficacia, oficio y el aviso de {subidon['equipo']}",
        ]
        subtitulo_ed = (
            f"El balance de {total_goles} goles en {total_partidos} encuentros premia a los conjuntos que mejor interpretaron los tiempos del juego."
        )
    else:
        titulares = [
            f"Tablas y rigor táctico en una {nom_ronda} sin concesiones",
            f"Las defensas imponen su ley en la {nom_ronda}",
        ]
        subtitulo_ed = "El equilibrio entre líneas impidió que ningún conjunto lograra romper la igualdad en la fecha."

    titular_editorial = titulares[semilla % len(titulares)].strip()

    # 2. Primer párrafo: Lectura futbolística y colectiva de la jornada
    if promedio_goles >= 3.0:
        apertura_ritmo = (
            f"La {nom_ronda} de {nom_comp} dejó un registro abierto de {total_goles} goles en {total_partidos} encuentros "
            f"({promedio_goles} de media), una cifra que explica por sí sola la ambición con la que la mayoría de los banquillos plantearon sus citas."
        )
    elif promedio_goles <= 2.0:
        apertura_ritmo = (
            f"No fue una jornada para concesiones gratuitas. Los {total_goles} tantos repartidos en los {total_partidos} compromisos "
            f"de la {nom_ronda} ({promedio_goles} por encuentro) y las {porterias_cero} porterías a cero registradas hablan de una fecha gobernada por el rigor táctico y las ayudas defensivas."
        )
    else:
        apertura_ritmo = (
            f"Al cierre de la {nom_ronda}, el campeonato vuelve a recordar que la distancia entre sumar de tres o quedarse a medias "
            f"reside en la eficacia dentro del área. Con {total_goles} goles en {total_partidos} partidos ({promedio_goles} por cita), "
            f"la jornada combinó tramos de control posicional con desenlaces exigentes."
        )

    if victorias_vis > victorias_loc:
        lectura_reparto = (
            f"Resulta significativo que los equipos visitantes firmaran {victorias_vis} victorias por {victorias_loc} de los locales "
            f"(además de {empates} {'empate' if empates == 1 else 'empates'}), señal de que protegerse bien sin balón y transitar con verticalidad "
            f"está dando réditos lejos de casa."
        )
    elif margen_minimo >= 3:
        lectura_reparto = (
            f"Más allá de los marcadores holgados, hasta {margen_minimo} encuentros se decidieron por un único gol de diferencia "
            f"y otros {empates} concluyeron en tablas, confirmando que a estas alturas nadie regala un metro en la zona ancha."
        )
    else:
        lectura_reparto = (
            f"El balance de {victorias_loc} triunfos locales, {victorias_vis} victorias a domicilio y {empates} {'empate' if empates == 1 else 'empates'} "
            f"refleja una jornada en la que llevar la iniciativa tuvo premio cuando estuvo acompañada de precisión en los últimos metros."
        )

    parrafo_1 = f"{apertura_ritmo} {lectura_reparto}"

    # 3. Segundo párrafo: Nombres propios, partido estelar y contexto clasificatorio / copero
    partes_p2 = []
    if subidon.get("marcador") and subidon.get("equipo") not in ("Sin victorias", ""):
        partes_p2.append(
            f"En el plano colectivo, la nota más rotunda la firmó {subidon['equipo']}, que superó a {subidon['rival']} ({subidon['marcador']}) "
            f"con una propuesta fluida y una pegada difícil de contener."
        )
    elif portada:
        partes_p2.append(
            f"El duelo de cabecera entre {portada['local']['nombre']} y {portada['visitante']['nombre']} ({portada['local']['goles']}-{portada['visitante']['goles']}) "
            f"condensó buena parte de la tensión competitiva de la fecha."
        )

    if es_liga and lider:
        es_mismo_lider = (lider.get("nombre") == subidon.get("equipo"))
        if mayor_subida and mayor_subida.get("dif", 0) >= 2 and mayor_subida["nombre"] != lider["nombre"]:
            sujeto_lider = "Ese triunfo le mantiene en lo más alto de la tabla" if es_mismo_lider else f"En la clasificación, {lider['nombre']} sostiene el liderato"
            partes_p2.append(
                f"{sujeto_lider} con {lider['pts']} puntos, mientras que {mayor_subida['nombre']} "
                f"protagoniza el salto de la semana al escalar {mayor_subida['dif']} posiciones."
            )
        elif es_mismo_lider:
            partes_p2.append(
                f"Un marcador que además le sitúa al frente de la clasificación con {lider['pts']} puntos y refuerza sus credenciales en este tramo del curso."
            )
        else:
            partes_p2.append(
                f"Todo ello en un escenario clasificatorio donde {lider['nombre']} marca la pauta desde lo más alto de la tabla con {lider['pts']} puntos."
            )

    if balon_oro and balon_oro.get("nombre_clean"):
        res_mvp = balon_oro.get("resumen", "")
        detalle_mvp = f" ({res_mvp})" if res_mvp else ""
        eq_mvp = balon_oro.get("equipo", "")
        club_txt = f" con la camiseta de {eq_mvp}" if eq_mvp else ""
        partes_p2.append(
            f"Y si la pizarra explica el orden de los bloques, el talento individual volvió a tener nombre propio en la figura de "
            f"{balon_oro['nombre_clean']}{club_txt}{detalle_mvp}, cuya lectura del juego resumió mejor que nadie el oficio que exige esta competición."
        )

    parrafo_2 = " ".join(partes_p2)
    parrafos = [p for p in (parrafo_1, parrafo_2) if p]
    cuerpo_editorial = "\n\n".join(parrafos)

    # 4. Pull Quote (Cita Destacada Editorial)
    if victorias_vis > victorias_loc and victorias_vis >= 3:
        pull_quote = (
            f"«Lejos de su feudo, los bloques que supieron penalizar los espacios y esperar su momento "
            f"dictaron una auténtica cátedra de madurez táctica.»"
        )
    elif subidon.get("marcador") and subidon.get("equipo") not in ("Sin victorias", ""):
        pull_quote = (
            f"«La contundencia en las áreas penalizó a quienes dudaron: la exhibición de {subidon['equipo']} "
            f"marcó la frontera entre la gloria y el castigo.»"
        )
    elif promedio_goles >= 3.0:
        pull_quote = (
            f"«En una fecha gobernada por la audacia de los ataques, la pegada en el último tercio "
            f"volvió a demostrar que en esta liga quien perdona, lo paga caro.»"
        )
    elif margen_minimo + empates >= max(total_partidos - 2, 2):
        pull_quote = (
            f"«Cuando los márgenes son milimétricos y nadie regala un metro, el rigor en las ayudas "
            f"y la concentración defensiva deciden el destino de la temporada.»"
        )
    elif lider:
        pull_quote = (
            f"«El liderato de {lider['nombre']} no sólo suma tres puntos: transmite la jerarquía incontestable "
            f"de las escuadras que saben competir bajo presión.»"
        )
    else:
        pull_quote = (
            f"«La {nom_ronda} confirma que la solidez colectiva y el temple en las áreas son "
            f"los únicos pasaportes fiables hacia el éxito competitivo.»"
        )

    # 5. Las 3 Conclusiones / Claves de la Fecha
    claves = []

    # Clave 1: El Golpe Colectivo / Pegada
    if subidon.get("marcador") and subidon.get("equipo") not in ("Sin victorias", ""):
        claves.append({
            "numero": "01",
            "icono": "fa-bullseye",
            "color": "#ef4444",
            "titulo": f"Golpe de autoridad de {subidon['equipo']}",
            "resumen": f"Firmó la victoria más contundente de la fecha ({subidon['marcador']} vs {subidon['rival']}), ratificando que la contundencia en las áreas no admite concesiones."
        })
    else:
        claves.append({
            "numero": "01",
            "icono": "fa-chart-line",
            "color": "#ef4444",
            "titulo": "Eficacia en las áreas",
            "resumen": f"Con {total_goles} goles ({promedio_goles} por cita), los ataques marcaron la pauta en los momentos determinantes."
        })

    # Clave 2: La Tendencia Táctica / Pizarra
    if victorias_vis > victorias_loc:
        claves.append({
            "numero": "02",
            "icono": "fa-plane-departure",
            "color": "#3b82f6",
            "titulo": f"Invasión a domicilio ({victorias_vis} triunfos fuera)",
            "resumen": f"Premio indiscutible para los bloques que supieron replegar con orden y golpear al contragolpe en territorio hostil."
        })
    elif empates >= 3:
        claves.append({
            "numero": "02",
            "icono": "fa-scale-balanced",
            "color": "#3b82f6",
            "titulo": f"Guerra de trincheras ({empates} empates)",
            "resumen": f"Máxima paridad táctica: la mayoría de contendientes prefirieron asegurar el punto antes que descuidar su retaguardia."
        })
    else:
        claves.append({
            "numero": "02",
            "icono": "fa-shield-halved",
            "color": "#3b82f6",
            "titulo": f"Factor campo y jerarquía ({victorias_loc} victorias locales)",
            "resumen": f"Los conjuntos anfitriones hicieron valer el empuje de su afición para imponer su ritmo y neutralizar a los visitantes."
        })

    # Clave 3: El Factor Individual o Liderato
    if balon_oro and balon_oro.get("nombre_clean"):
        claves.append({
            "numero": "03",
            "icono": "fa-crown",
            "color": "#d97706",
            "titulo": f"La inspiración de {balon_oro['nombre_clean']}",
            "resumen": f"El futbolista de {balon_oro.get('equipo', 'su club')} ({balon_oro.get('resumen') or 'actuación decisiva'}) desatascó el choque con un despliegue diferencial."
        })
    elif lider:
        claves.append({
            "numero": "03",
            "icono": "fa-trophy",
            "color": "#d97706",
            "titulo": f"El listón impuesto por {lider['nombre']}",
            "resumen": f"Comanda la tabla con {lider.get('pts', 0)} puntos y obliga al resto de aspirantes a mantener una cadencia prácticamente perfecta."
        })
    else:
        claves.append({
            "numero": "03",
            "icono": "fa-medal",
            "color": "#d97706",
            "titulo": "Rigor y regularidad",
            "resumen": f"La competición no da tregua y cada punto sumado en la {nom_ronda} adquiere ya un valor estratégico de primer nivel."
        })

    return {
        "titular": titular_editorial,
        "subtitulo": subtitulo_ed,
        "pull_quote": pull_quote,
        "claves": claves,
        "firma": "Dirección Editorial • Diario Deportivo Visual ESMS",
        "cargo": "Columna de Análisis de la Jornada",
        "parrafos": parrafos,
        "cuerpo": cuerpo_editorial,
        "total_goles": total_goles,
        "promedio_goles": promedio_goles,
        "victorias_locales": victorias_loc,
        "victorias_visitantes": victorias_vis,
        "empates": empates,
    }



def _resolver_archivo_reporte_path(competicion: str, ronda: str, partido: str) -> Path | None:
    from core.security_utils import safe_resolve_under

    raw_slug = str(partido or "").strip()
    slug = raw_slug[:-4] if raw_slug.lower().endswith(".txt") else raw_slug
    if not slug or "/" in slug or "\\" in slug or ".." in slug or "\x00" in slug:
        return None

    base = season_path("competiciones")
    if not base.exists():
        return None

    norm_comp = normalizar_competicion_slug(competicion)
    ronda, _ = _desglosar_ronda_prensa(norm_comp, ronda)
    cfg_comp = CONFIG_COMPETICIONES.get(norm_comp, {})
    carpetas_comp = cfg_comp.get("carpetas", []) + [
        norm_comp,
        norm_comp.capitalize(),
        competicion,
        competicion.capitalize(),
        "Primera",
        "Segunda",
        "Liga",
        "Rey",
        "Supercopa",
        "Federacion",
        "Regional",
    ]

    # Variaciones de ronda (ej. Octavos, octavos, J1, j1)
    variaciones_ronda = [ronda, ronda.capitalize(), ronda.lower(), ronda.upper()]

    # 1. Rutas directas y por carpetas configuradas (estrictamente contenidas en base)
    for carp in carpetas_comp:
        carp_clean = str(carp or "").replace("competiciones/", "")
        for r_cand in variaciones_ronda:
            cand = safe_resolve_under(base, carp_clean, str(r_cand or ""), f"{slug}.txt")
            if cand and cand.is_file():
                return cand

    # 2. Búsqueda glob flexible (validando que el archivo resultante esté dentro de base)
    base_resolved = base.resolve()
    slug_safe = re.sub(r"[*?\[\]]", "", slug)
    if not slug_safe:
        return None
    for r_cand in variaciones_ronda:
        r_safe = re.sub(r"[*?\[\]/\\]", "", str(r_cand or ""))
        if not r_safe:
            continue
        hallados = [p for p in base.glob(f"*/{r_safe}/{slug_safe}.txt") if p.is_file() and p.resolve().is_relative_to(base_resolved)]
        if hallados:
            return hallados[0]

    # 3. Glob amplio por slug
    hallados_slug = [p for p in base.glob(f"*/*/{slug_safe}.txt") if p.is_file() and p.resolve().is_relative_to(base_resolved)]
    if hallados_slug:
        return hallados_slug[0]

    return None


def clasificar_drama_partido(
    goles_l: int,
    goles_v: int,
    descanso_l: int,
    descanso_v: int,
    rojas_total: int,
    goles_tardios: list[dict],
    paradas_porteros: dict,
    faltas_totales: int,
    tiros_totales: int,
    es_prorroga: bool = False,
    es_penaltis: bool = False,
    penaltis_l: int = 0,
    penaltis_v: int = 0,
    ganador_penaltis: str = None,
    clasificado_nom: str = None,
    eliminado_nom: str = None,
    es_eliminatoria: bool = False
) -> dict:
    """
    Clasifica el guión dramático del partido para generar un enfoque periodístico certero,
    con soporte completo para prórrogas y tandas de penaltis en eliminatorias.
    """
    total_goles = goles_l + goles_v
    margen = abs(goles_l - goles_v)
    ganador = "local" if goles_l > goles_v else ("visitante" if goles_v > goles_l else "empate")
    if es_penaltis and ganador_penaltis:
        ganador = ganador_penaltis

    # 1. Remontada
    es_remontada = False
    remontador = None
    if descanso_l < descanso_v and goles_l > goles_v:
        es_remontada = True
        remontador = "local"
    elif descanso_v < descanso_l and goles_v > goles_l:
        es_remontada = True
        remontador = "visitante"

    # 2. Gol agónico en los minutos finales (>= 85)
    gol_agonico = None
    if goles_tardios and margen <= 1:
        ultimo_gol_tardio = goles_tardios[-1]
        equipo_ultimo_gol = ultimo_gol_tardio.get("equipo")
        if ganador == "empate" or equipo_ultimo_gol == ganador:
            gol_agonico = ultimo_gol_tardio

    # 3. Goleada
    es_goleada = margen >= 3

    # 4. Batalla Campal / Polémica
    es_batalla = rojas_total > 0 or faltas_totales >= 24

    # 5. Porteros colosales
    max_paradas = max(paradas_porteros.values()) if paradas_porteros else 0
    es_muro_portero = max_paradas >= 6 and total_goles <= 2

    # Determinación de Arquetipo
    if es_penaltis:
        arquetipo = "TANDA_PENALTIS"
        drama_score = 99
    elif es_prorroga:
        arquetipo = "PRORROGA_AGONICA"
        drama_score = 97
    elif es_remontada:
        arquetipo = "REMONTADA"
        drama_score = 95
    elif gol_agonico:
        arquetipo = "GOL_AGONICO"
        drama_score = 92
    elif es_goleada:
        arquetipo = "GOLEADA"
        drama_score = 88
    elif es_batalla:
        arquetipo = "BATALLA_CAMPAL"
        drama_score = 85
    elif total_goles >= 5:
        arquetipo = "FESTIVAL_OFENSIVO"
        drama_score = 86
    elif es_muro_portero:
        arquetipo = "CERROJO_PORTEROS"
        drama_score = 78
    elif es_eliminatoria and clasificado_nom and (clasificado_nom != "Empate"):
        arquetipo = "PASE_COPERO"
        drama_score = 83
    elif ganador == "empate":
        arquetipo = "EMPATE_TABLAS"
        drama_score = 72
    else:
        arquetipo = "VICTORIA_TRABAJADA"
        drama_score = 75

    return {
        "arquetipo": arquetipo,
        "drama_score": drama_score,
        "ganador": ganador,
        "es_remontada": es_remontada,
        "remontador": remontador,
        "gol_agonico": gol_agonico,
        "es_goleada": es_goleada,
        "es_batalla": es_batalla,
        "es_muro_portero": es_muro_portero,
        "max_paradas": max_paradas,
        "es_prorroga": es_prorroga,
        "es_penaltis": es_penaltis,
        "penaltis_l": penaltis_l,
        "penaltis_v": penaltis_v,
        "ganador_penaltis": ganador_penaltis,
        "clasificado_nom": clasificado_nom,
        "eliminado_nom": eliminado_nom,
        "es_eliminatoria": es_eliminatoria,
    }


def generar_titular_y_subtitulo(
    drama: dict,
    local_nom: str,
    vis_nom: str,
    gl: int,
    gv: int,
    mvp_nom: str,
    goleadores_l: list[str],
    goleadores_v: list[str],
    expulsados: list[str],
    estadio: str = "",
    ronda_limpia: str = ""
) -> tuple[str, str]:
    """
    Genera un titular y subtítulo de corte periodístico clásico (sobrio, informativo y natural),
    adaptado tanto a partidos de liga como a eliminatorias coperas.
    """
    arq = drama["arquetipo"]
    ganador_nom = local_nom if drama["ganador"] == "local" else (vis_nom if drama["ganador"] == "visitante" else "")
    perdedor_nom = vis_nom if drama["ganador"] == "local" else local_nom
    clean_mvp = _limpiar_nombre(mvp_nom)
    es_mvp_real = bool(clean_mvp and clean_mvp not in ("Desconocido", "El Colectivo", ""))
    clasif = drama.get("clasificado_nom") or ganador_nom
    elim = drama.get("eliminado_nom") or perdedor_nom
    pen_l = drama.get("penaltis_l", 0)
    pen_v = drama.get("penaltis_v", 0)
    premio = "el pase a la siguiente ronda" if drama.get("es_eliminatoria") else "los tres puntos"
    estadio_corto = estadio.replace("Estadio ", "").replace("Municipal ", "").strip() if estadio else ""
    en_estadio = f" en {estadio_corto}" if estadio_corto else ""

    # Detectar goleadores destacados (dobletes / autor de gol único)
    goles_limpios = extraer_goleadores_limpios(goleadores_l) + extraer_goleadores_limpios(goleadores_v)
    conteo_autores = Counter(g["jugador"] for g in goles_limpios if g.get("jugador") and not g.get("autogol"))
    autor_doblete = next((jug for jug, cant in conteo_autores.most_common(1) if cant >= 2), None)
    autor_unico = goles_limpios[0]["jugador"] if len(goles_limpios) == 1 and not goles_limpios[0].get("autogol") else None

    if arq == "TANDA_PENALTIS":
        tanteo_pen = f"({pen_l}-{pen_v})" if pen_l or pen_v else ""
        titulares = [
            f"{clasif} supera a {elim} en la tanda de penaltis {tanteo_pen}",
            f"El temple desde los once metros clasifica a {clasif} ante {elim} {tanteo_pen}",
            f"{clasif} resuelve en los penaltis una eliminatoria igualada frente a {elim} {tanteo_pen}",
        ]
        subtitulos = [
            f"Tras el {gl}-{gv} al término del tiempo extra, el acierto en la tanda dio el billete a {clasif} y dejó fuera a {elim}.",
            f"Ninguno de los dos conjuntos logró romper el {gl}-{gv} en el juego corrido y la eliminatoria se decidió desde el punto de penalti.",
        ]
    elif arq == "PRORROGA_AGONICA":
        titulares = [
            f"{clasif} doblega a {elim} en la prórroga y avanza de ronda ({gl}-{gv})",
            f"El tiempo extra inclina la eliminatoria a favor de {clasif} ante {elim} ({gl}-{gv})",
            f"{clasif} encuentra premio en la prórroga para superar a {elim} ({gl}-{gv})",
        ]
        subtitulos = [
            f"La igualdad de los noventa minutos dio paso a una prórroga en la que {clasif} impuso su mayor frescura física.",
            f"{clasif} desequilibró el cruce en el tiempo suplementario y selló su presencia en la siguiente fase.",
        ]
    elif arq == "PASE_COPERO":
        titulares = [
            f"{clasif} supera a {elim} y sella su pase de ronda ({gl}-{gv})",
            f"Oficio de {clasif} para dejar en el camino a {elim} ({gl}-{gv})",
            f"{clasif} cumple en la eliminatoria y avanza a costa de {elim} ({gl}-{gv})",
        ]
        subtitulos = [
            f"Un encuentro serio permitió a {clasif} resolver el cruce por {gl}-{gv} y continuar adelante en el torneo.",
            f"La eficacia en las áreas marcó la diferencia entre {clasif}, que sigue en liza, y un {elim} que se despide de la copa.",
        ]
    elif arq == "REMONTADA":
        titulares = [
            f"{ganador_nom} reacciona a tiempo y le da la vuelta al partido ante {perdedor_nom} ({gl}-{gv})",
            f"Remontada de oficio de {ganador_nom} frente a {perdedor_nom} ({gl}-{gv})",
            f"{ganador_nom} corrige el rumbo tras el descanso y derrota a {perdedor_nom} ({gl}-{gv})",
        ]
        subtitulos = [
            f"Pese a marcharse en desventaja al intermedio, {ganador_nom} ajustó líneas en la reanudación y acabó imponiéndose por {gl}-{gv}.",
            f"El paso por los vestuarios cambió el guion del choque: {ganador_nom} creció con el balón y desbordó la resistencia de {perdedor_nom}.",
        ]
    elif arq == "GOL_AGONICO":
        gol = drama["gol_agonico"] or {}
        jug_gol = _limpiar_nombre(gol.get("jugador", clean_mvp)) or "un tanto final"
        min_gol = gol.get("minuto", 90)
        if drama["ganador"] == "empate":
            titulares = [
                f"{jug_gol} rescata un punto sobre la hora en el {local_nom} - {vis_nom} ({gl}-{gv})",
                f"Un tanto de {jug_gol} en el {min_gol}' firma las tablas entre {local_nom} y {vis_nom} ({gl}-{gv})",
            ]
            subtitulos = [
                f"Cuando el partido parecía visto para sentencia, la aparición de {jug_gol} en el tramo final equilibró la balanza.",
                f"El gol en el minuto {min_gol}' premió la insistencia final y cerró el encuentro con reparto de puntos{en_estadio}.",
            ]
        else:
            titulares = [
                f"Un gol de {jug_gol} en el minuto {min_gol}' da la victoria a {ganador_nom} ante {perdedor_nom} ({gl}-{gv})",
                f"{ganador_nom} espera hasta el {min_gol}' para doblegar a {perdedor_nom} con firma de {jug_gol} ({gl}-{gv})",
                f"{jug_gol} desatasca en el tramo final un duelo cerrado para {ganador_nom} ({gl}-{gv})",
            ]
            subtitulos = [
                f"El acierto de {jug_gol} en los últimos compases decantó un partido muy disputado y entregó {premio} a {ganador_nom}.",
                f"La resistencia de {perdedor_nom} cedió en el minuto {min_gol}' ante el remate de {jug_gol}, decisivo en el {gl}-{gv} final.",
            ]
    elif arq == "GOLEADA":
        if autor_doblete:
            titulares = [
                f"{ganador_nom} se impone con autoridad a {perdedor_nom} al ritmo de {autor_doblete} ({gl}-{gv})",
                f"Contundencia de {ganador_nom} ante {perdedor_nom} con protagonismo de {autor_doblete} ({gl}-{gv})",
                f"{ganador_nom} firma un triunfo holgado frente a {perdedor_nom} ({gl}-{gv})",
            ]
        else:
            titulares = [
                f"{ganador_nom} se impone con autoridad a {perdedor_nom} ({gl}-{gv})",
                f"Superioridad y pegada de {ganador_nom} para superar con claridad a {perdedor_nom} ({gl}-{gv})",
                f"{ganador_nom} resuelve sin sobresaltos su compromiso frente a {perdedor_nom} ({gl}-{gv})",
            ]
        subtitulos = [
            f"La fluidez en la circulación y la eficacia en el área permitieron a {ganador_nom} abrir una brecha de {abs(gl - gv)} goles.",
            f"{ganador_nom} gobernó el encuentro de principio a fin y tradujo su dominio en un claro {gl}-{gv} sobre {perdedor_nom}.",
        ]
    elif arq == "BATALLA_CAMPAL":
        exp = _limpiar_nombre(expulsados[0]) if expulsados else None
        if exp:
            titulares = [
                f"La expulsión de {exp} marca el pulso entre {local_nom} y {vis_nom} ({gl}-{gv})",
                f"Un partido áspero y condicionado por la roja a {exp} se cierra con {gl}-{gv}",
                f"{ganador_nom + ' saca partido de un duelo' if ganador_nom else 'Tablas en un encuentro'} de mucha fricción entre {local_nom} y {vis_nom} ({gl}-{gv})",
            ]
            subtitulos = [
                f"La tarjeta roja a {exp} alteró el plan táctico de un encuentro trabado y con constantes interrupciones en la medular.",
                f"En una cita de escasas concesiones, la inferioridad numérica tras la expulsión de {exp} pesó en el desenlace ({gl}-{gv}).",
            ]
        else:
            titulares = [
                f"Pulso físico y pocas concesiones entre {local_nom} y {vis_nom} ({gl}-{gv})",
                f"Un partido trabado en la medular se salda con {gl}-{gv} entre {local_nom} y {vis_nom}",
            ]
            subtitulos = [
                f"Las continuas interrupciones impidieron que el juego ganara continuidad en un duelo muy exigente en lo físico.",
                f"La disputa por cada balón dividido marcó el ritmo de un encuentro que terminó {gl}-{gv}.",
            ]
    elif arq == "FESTIVAL_OFENSIVO":
        titulares = [
            f"Intercambio de golpes sin tregua entre {local_nom} y {vis_nom} ({gl}-{gv})",
            f"{ganador_nom + ' se lleva un duelo abierto' if ganador_nom else 'Tablas en un partido abierto'} de {gl + gv} goles ante {perdedor_nom if ganador_nom else vis_nom} ({gl}-{gv})",
            f"Las áreas mandan en un vibrante {gl}-{gv} entre {local_nom} y {vis_nom}",
        ]
        subtitulos = [
            f"Ambos equipos penalizaron cada desajuste defensivo en una cita abierta que dejó {gl + gv} tantos en el marcador.",
            f"Con las líneas adelantadas y ritmo alto en las transiciones, el encuentro ofreció alternativas constantes hasta el final.",
        ]
    elif arq == "CERROJO_PORTEROS":
        titulares = [
            f"El acierto bajo los palos sostiene el {gl}-{gv} entre {local_nom} y {vis_nom}",
            f"Los guardametas imponen su ley en el duelo entre {local_nom} y {vis_nom} ({gl}-{gv})",
            f"Seguridad en las áreas y marcador corto en el {local_nom} - {vis_nom} ({gl}-{gv})",
        ]
        subtitulos = [
            f"Las intervenciones desde la portería, con hasta {drama['max_paradas']} paradas de mérito, evitaron un marcador más amplio.",
            f"El orden defensivo y la solvencia de los porteros frustraron buena parte de las llegadas de ambos conjuntos.",
        ]
    elif arq == "EMPATE_TABLAS":
        if gl == 0 and gv == 0:
            titulares = [
                f"Las defensas se imponen a los ataques en el empate sin goles entre {local_nom} y {vis_nom} (0-0)",
                f"{local_nom} y {vis_nom} firman tablas sin goles en un duelo de mucho control táctico (0-0)",
                f"Falta de puntería y reparto de puntos entre {local_nom} y {vis_nom} (0-0)",
            ]
            subtitulos = [
                f"El orden posicional de ambos bloques dejó pocas fisuras y el marcador no llegó a inaugurarse{en_estadio}.",
                f"Ninguno de los dos conjuntos encontró claridad en el último pase para desequilibrar un choque muy parejo.",
            ]
        else:
            titulares = [
                f" Equilibrio y reparto de puntos entre {local_nom} y {vis_nom} ({gl}-{gv})".strip(),
                f"{local_nom} y {vis_nom} firman unas tablas trabajadas ({gl}-{gv})",
                f"Alternativas sin vencedor en el duelo entre {local_nom} y {vis_nom} ({gl}-{gv})",
            ]
            subtitulos = [
                f"Ambos equipos dispusieron de tramos de dominio, pero el {gl}-{gv} reflejó la paridad vista sobre el césped.",
                f"El intercambio de golpes se cerró sin un dominador claro y con un punto para cada casillero.",
            ]
    else:  # VICTORIA_TRABAJADA
        if autor_unico:
            titulares = [
                f"Un solitario tanto de {autor_unico} basta a {ganador_nom} para superar a {perdedor_nom} ({gl}-{gv})",
                f"{autor_unico} marca la diferencia y da {premio} a {ganador_nom} frente a {perdedor_nom} ({gl}-{gv})",
                f"Oficio de {ganador_nom} para rentabilizar el gol de {autor_unico} ante {perdedor_nom} ({gl}-{gv})",
            ]
        elif autor_doblete:
            titulares = [
                f"El acierto de {autor_doblete} guía el triunfo de {ganador_nom} sobre {perdedor_nom} ({gl}-{gv})",
                f"{ganador_nom} se apoya en la pegada de {autor_doblete} para doblegar a {perdedor_nom} ({gl}-{gv})",
                f"Solidez de {ganador_nom} y eficacia de {autor_doblete} ante {perdedor_nom} ({gl}-{gv})",
            ]
        elif es_mvp_real:
            titulares = [
                f"{ganador_nom} hace valer su oficio ante {perdedor_nom} con {clean_mvp} al mando ({gl}-{gv})",
                f"Triunfo trabajado de {ganador_nom} frente a {perdedor_nom} ({gl}-{gv})",
                f"{ganador_nom} sabe madurar el partido para llevarse {premio} ante {perdedor_nom} ({gl}-{gv})",
            ]
        else:
            titulares = [
                f"Triunfo trabajado de {ganador_nom} frente a {perdedor_nom} ({gl}-{gv})",
                f"{ganador_nom} impone su eficacia en las áreas para superar a {perdedor_nom} ({gl}-{gv})",
                f"{ganador_nom} sabe madurar el encuentro y suma {premio} ante {perdedor_nom} ({gl}-{gv})",
            ]
        subtitulos = [
            f"El conjunto vencedor supo gestionar los tiempos del encuentro y defendió su renta con orden ante el empuje de {perdedor_nom}.",
            f"La mayor precisión en los metros finales inclinó un duelo parejo del lado de {ganador_nom} ({gl}-{gv}).",
        ]

    semilla_nombres = sum(ord(char) for char in f"{local_nom}{vis_nom}{mvp_nom}")
    idx_t = (gl * 7 + gv * 13 + semilla_nombres) % len(titulares)
    idx_s = (gl * 5 + gv * 11 + semilla_nombres) % len(subtitulos)

    return titulares[idx_t], subtitulos[idx_s]


_MAPA_TACTICAS_PRENSA = {
    "N": "un dibujo equilibrado",
    "A": "una propuesta ofensiva de líneas adelantadas",
    "D": "un bloque bajo y junto",
    "C": "un repliegue ordenado para salir al contragolpe",
    "P": "un juego asociativo de posesiones largas",
    "L": "envíos directos en busca de la segunda jugada",
}


def redactar_cronica_tres_actos(
    drama: dict,
    local_nom: str,
    vis_nom: str,
    gl: int,
    gv: int,
    estadio: str,
    tac_l: str,
    tac_v: str,
    pos_l: int,
    pos_v: int,
    tiros_l: int,
    tiros_v: int,
    puerta_l: int,
    puerta_v: int,
    faltas_l: int,
    faltas_v: int,
    mvp_nom: str,
    goleadores_detallados: list[dict],
    expulsados: list[str],
    lesionados: list[str],
    desc_l: int = None,
    desc_v: int = None,
    ocasiones_l: int = None,
    ocasiones_v: int = None,
    corners_l: int = None,
    corners_v: int = None,
    arbitro: str = "",
    ronda_limpia: str = "",
    jugadores_extra: dict = None,
) -> dict:
    """
    Redacta una crónica deportiva en tres actos con estilo periodístico auténtico,
    fluido y sobrio, apoyado estrictamente en los hechos del acta.
    """
    clean_mvp = _limpiar_nombre(mvp_nom)
    es_mvp_real = bool(clean_mvp and clean_mvp not in ("Desconocido", "", "El Colectivo"))
    estadio_limpio = estadio or f"el feudo de {local_nom}"
    estadio_str = estadio_limpio if estadio_limpio.lower().startswith("en ") else f"en el {estadio_limpio}"
    estadio_corto = re.sub(
        r"^(?:Estadio\s+Municipal|Estadio|Campo\s+Municipal|Campo)\s+(?:de(?:l)?\s+)?",
        "",
        estadio_limpio,
        flags=re.IGNORECASE,
    ).strip() or estadio_limpio

    lado_ganador = drama.get("ganador")
    ganador_nom = local_nom if lado_ganador == "local" else (vis_nom if lado_ganador == "visitante" else "")
    perdedor_nom = vis_nom if lado_ganador == "local" else local_nom

    posesion_total = (pos_l + pos_v) or 100
    posesion_l_pct = round(pos_l / posesion_total * 100)
    posesion_v_pct = 100 - posesion_l_pct

    goles_ordenados = sorted(
        goleadores_detallados or [],
        key=lambda gol: int(gol.get("minuto", 0)),
    )

    # Calcular marcador al descanso si no fue provisto explícitamente
    if desc_l is None or desc_v is None:
        desc_l = sum(1 for g in goles_ordenados if g.get("minuto", 0) <= 45 and g.get("equipo") == "local")
        desc_v = sum(1 for g in goles_ordenados if g.get("minuto", 0) <= 45 and g.get("equipo") != "local")

    semilla = sum(ord(c) for c in f"{local_nom}{vis_nom}{estadio_limpio}") + gl * 17 + gv * 29 + posesion_l_pct

    # ------------------------------------------------------------------
    # ACTO 1: PLANTEAMIENTO, LECTURA DEL JUEGO Y PRIMER TIEMPO
    # ------------------------------------------------------------------
    desc_tac_l = _MAPA_TACTICAS_PRENSA.get((tac_l or "N").upper().strip(), "un esquema equilibrado")
    desc_tac_v = _MAPA_TACTICAS_PRENSA.get((tac_v or "N").upper().strip(), "un planteamiento ordenado")

    # Relación entre posesión y volumen ofensivo
    dif_pos = abs(posesion_l_pct - posesion_v_pct)
    dom_pos_nom = local_nom if posesion_l_pct >= posesion_v_pct else vis_nom
    rec_pos_nom = vis_nom if posesion_l_pct >= posesion_v_pct else local_nom
    dom_pos_pct = max(posesion_l_pct, posesion_v_pct)
    dom_puerta = puerta_l if posesion_l_pct >= posesion_v_pct else puerta_v
    rec_puerta = puerta_v if posesion_l_pct >= posesion_v_pct else puerta_l

    if dif_pos >= 8:
        if dom_puerta >= rec_puerta:
            lectura_balon = (
                f"Desde los primeros compases, {dom_pos_nom} asumió el mando territorial con un {dom_pos_pct}% "
                f"de posesión y trató de hundir a un {rec_pos_nom} que aguardó su oportunidad cerrando espacios por dentro."
            )
        else:
            lectura_balon = (
                f"Aunque {dom_pos_nom} monopolizó la circulación con el {dom_pos_pct}% de la posesión, "
                f"el control de la pelota no le bastó para gobernar las áreas: {rec_pos_nom} se sintió cómodo sin balón "
                f"y generó más peligro cada vez que pudo correr ({rec_puerta} remates entre los tres palos por {dom_puerta} de su rival)."
            )
    else:
        lectura_balon = (
            f"El encuentro nació con una disputa muy equilibrada en la zona ancha ({posesion_l_pct}% a {posesion_v_pct}% en la tenencia), "
            f"donde {local_nom}, partiendo desde {desc_tac_l}, y {vis_nom}, con {desc_tac_v}, se alternaron el dominio sin conceder metros fáciles."
        )

    # Balance de llegadas y ritmo del primer acto
    if puerta_l + puerta_v >= 10:
        lectura_areas = (
            f"El ritmo fue vivo en ambas mitades del campo, con {puerta_l + puerta_v} remates entre los tres palos "
            f"({puerta_l} firmados por {local_nom} y {puerta_v} por parte de {vis_nom})"
        )
    elif puerta_l != puerta_v:
        mas_punzante = local_nom if puerta_l > puerta_v else vis_nom
        max_p = max(puerta_l, puerta_v)
        min_p = min(puerta_l, puerta_v)
        max_txt = "en una ocasión" if max_p == 1 else f"hasta en {max_p} ocasiones"
        min_txt = "al único disparo a puerta" if min_p == 1 else f"a los {min_p} disparos a puerta"
        lectura_areas = (
            f"En el intercambio de llegadas, {mas_punzante} mostró mayor colmillo en los últimos metros "
            f"al exigir {max_txt} al guardameta contrario frente {min_txt} de su oponente"
        )
    else:
        lectura_areas = (
            f"La paridad también se trasladó a las áreas, con ambos conjuntos sumando {puerta_l} remates entre los tres palos"
        )

    if corners_l is not None and corners_v is not None and (corners_l + corners_v) >= 8:
        lectura_areas += f" y forzando un total de {corners_l + corners_v} saques de esquina."
    else:
        lectura_areas += "."

    # Cierre del primer acto con el paso por el descanso y tono físico
    faltas_tot = faltas_l + faltas_v
    matiz_fisico = (
        f"en una primera mitad trabada que acumuló buena parte de las {faltas_tot} faltas señaladas"
        if faltas_tot >= 22
        else "en un duelo de ritmo fluido y pocas interrupciones"
        if faltas_tot <= 14
        else f"dentro de un pulso competitivo de {faltas_tot} infracciones en el global"
    )

    if desc_l == 0 and desc_v == 0:
        cierre_acto1 = (
            f"Pese a los intentos por desnivelar el choque antes de la pausa, el rigor de las zagas se impuso "
            f"{matiz_fisico}, enviando a los protagonistas a los vestuarios con el 0-0 inicial."
        )
    elif desc_l == desc_v:
        cierre_acto1 = (
            f"El intercambio del primer acto mantuvo las fuerzas niveladas {matiz_fisico} "
            f"y dejó un {desc_l}-{desc_v} al descanso que obligaba a ambos banquillos a afinar su pizarra."
        )
    else:
        lider_desc = local_nom if desc_l > desc_v else vis_nom
        cierre_acto1 = (
            f"Ese planteamiento permitió a {lider_desc} marcharse al intermedio con ventaja en el marcador ({desc_l}-{desc_v}), "
            f"{matiz_fisico}."
        )

    aperturas_acto1 = [
        f"El enfrentamiento entre {local_nom} y {vis_nom} {estadio_str} respondió a las exigencias de la cita y se resolvió con un {gl}-{gv} que tuvo lecturas bien distintas a lo largo de la tarde.",
        f"{local_nom} y {vis_nom} midieron sus fuerzas {estadio_str} en un compromiso que concluyó {gl}-{gv} y cuyo desarrollo exigió paciencia y precisión en los momentos clave.",
        f"La cita {estadio_str} dejó un {gl}-{gv} entre {local_nom} y {vis_nom} tras noventa minutos en los que el orden táctico y el acierto en las áreas marcaron la frontera entre ambos conjuntos.",
        f"Sobre el césped de {estadio_corto}, {local_nom} y {vis_nom} firmaron un {gl}-{gv} construido desde el trabajo posicional y la eficacia para castigar los desajustes del adversario.",
    ]
    parrafo1 = f"{aperturas_acto1[semilla % len(aperturas_acto1)]} {lectura_balon} {lectura_areas} {cierre_acto1}"

    # ------------------------------------------------------------------
    # ACTO 2: DESARROLLO, SECUENCIA CONTEXTUAL DE GOLES E INCIDENCIAS
    # ------------------------------------------------------------------
    marcador = [0, 0]
    conteo_por_jugador = Counter()
    relatos_goles = []
    minuto_previo = 0

    for idx_g, gol in enumerate(goles_ordenados):
        minuto = int(gol.get("minuto", 0))
        es_local_gol = gol.get("equipo") == "local"
        eq_gol = local_nom if es_local_gol else vis_nom
        eq_rival = vis_nom if es_local_gol else local_nom
        jug = _limpiar_nombre(gol.get("jugador", "")) or eq_gol

        prev_l, prev_v = marcador[0], marcador[1]
        marcador[0 if es_local_gol else 1] += 1
        cur_l, cur_v = marcador[0], marcador[1]
        tanteo = f"{cur_l}-{cur_v}"

        if not gol.get("autogol") and jug != eq_gol:
            conteo_por_jugador[jug] += 1
        num_cuenta = conteo_por_jugador.get(jug, 1)

        es_rapido = (idx_g > 0 and (minuto - minuto_previo) <= 6)
        minuto_previo = minuto
        tramo_txt = "ya en la segunda mitad" if (idx_g > 0 and minuto > 45 and goles_ordenados[idx_g - 1].get("minuto", 0) <= 45) else ""

        # Calificativo de la acción (penalti / autogol / doblete / normal)
        if gol.get("autogol"):
            frase_g = (
                f"En el minuto {minuto}', una acción desafortunada de {jug} en propia puerta "
                f"concedió el tanto a {eq_gol} ({tanteo})."
            )
            relatos_goles.append(frase_g)
            continue

        via_penalti = " desde el punto de penalti" if gol.get("penalti") else ""

        if idx_g == 0:
            # Primer gol del partido
            plantillas_apertura = [
                f"El marcador se inauguró en el minuto {minuto}', cuando {jug} batió la portería contraria{via_penalti} para adelantar a {eq_gol} ({tanteo}).",
                f"La igualdad inicial se rompió en el {minuto}' por mediación de {jug}, que firmó el {tanteo}{via_penalti} a favor de {eq_gol}.",
                f"El primer golpe sobre la mesa lo dio {eq_gol} en el minuto {minuto}': {jug} aprovechó su ocasión{via_penalti} para colocar el {tanteo}.",
            ]
            relatos_goles.append(plantillas_apertura[(semilla + minuto) % len(plantillas_apertura)])
        else:
            # Evaluar el efecto del gol en el marcador
            dif_antes = (prev_l - prev_v) if es_local_gol else (prev_v - prev_l)
            dif_ahora = (cur_l - cur_v) if es_local_gol else (cur_v - cur_l)
            apunte_personal = (
                ", firmando su doblete particular," if num_cuenta == 2
                else ", completando su triplete," if num_cuenta >= 3
                else ""
            )

            if cur_l == cur_v:
                # Gol del empate
                if es_rapido:
                    frase_g = (
                        f"Apenas hubo margen para asimilar el golpe: en el {minuto}', {jug}{apunte_personal} "
                        f"devolvió la igualada{via_penalti} para {eq_gol} ({tanteo})."
                    )
                else:
                    variantes_emp = [
                        f"{'Tras el paso por vestuarios, en el ' if tramo_txt else 'La réplica de ' + eq_gol + ' llegó en el minuto '}{minuto}', cuando {jug}{apunte_personal} restableció las tablas{via_penalti} en el electrónico ({tanteo}).",
                        f"En el {minuto}', {eq_gol} encontró el premio a su insistencia por medio de {jug}{apunte_personal}, autor del {tanteo}{via_penalti}.",
                    ]
                    frase_g = variantes_emp[(semilla + idx_g) % len(variantes_emp)]
            elif dif_antes == 0 and dif_ahora == 1:
                # Deshace un empate previo (2-1, 3-2...)
                variantes_desemp = [
                    f"{'Superado el descanso, en el minuto ' if tramo_txt else 'En el minuto '}{minuto}', {jug}{apunte_personal} volvió a inclinar la balanza{via_penalti} del lado de {eq_gol} ({tanteo}).",
                    f"El equilibrio se rompió de nuevo en el {minuto}' gracias a {jug}{apunte_personal}, que firmó el {tanteo}{via_penalti} para {eq_gol}.",
                ]
                frase_g = variantes_desemp[(semilla + idx_g) % len(variantes_desemp)]
            elif dif_ahora >= 2:
                # Amplía ventaja (variedad garantizada en marcadores abultados)
                p1 = f"Tras la reanudación ({minuto}'), " if tramo_txt else f"Con el viento a favor, en el {minuto}', "
                p2 = f"Tras la reanudación ({minuto}'), " if tramo_txt else f"En el minuto {minuto}', "
                p3 = f"Tras la reanudación ({minuto}'), " if tramo_txt else f"Sin levantar el pie del acelerador, en el {minuto}', "
                p4 = f"Tras la reanudación ({minuto}'), " if tramo_txt else f"Ya en el {minuto}', "
                variantes_ampliar = [
                    f"{p1}{jug}{apunte_personal} amplió la renta{via_penalti} para {eq_gol} y subió el {tanteo} al marcador.",
                    f"{p2}{eq_gol} dio un paso más hacia la victoria cuando {jug}{apunte_personal} definió con acierto{via_penalti} para establecer el {tanteo}.",
                    f"{p3}{jug}{apunte_personal} castigó los espacios a la espalda de {eq_rival} y colocó el {tanteo}{via_penalti}.",
                    f"{p4}{jug}{apunte_personal} redondeó el dominio de {eq_gol} convirtiendo el {tanteo}{via_penalti}.",
                ]
                frase_g = variantes_ampliar[(semilla + idx_g) % len(variantes_ampliar)]
            else:
                # Recorta distancias
                variantes_recorte = [
                    f"{eq_gol} recortó distancias en el minuto {minuto}' gracias al acierto de {jug}{apunte_personal}{via_penalti} ({tanteo}), devolviendo el pulso al encuentro.",
                    f"En el {minuto}', {jug}{apunte_personal} acortó la desventaja para {eq_gol}{via_penalti} ({tanteo}) y obligó a su rival a no bajar la guardia.",
                ]
                frase_g = variantes_recorte[(semilla + idx_g) % len(variantes_recorte)]
            relatos_goles.append(frase_g)

    # Extraer creadores/asistentes y baluartes defensivos si se proporcionaron
    apunte_colectivo = ""
    if jugadores_extra:
        asistentes = jugadores_extra.get("asistentes", [])
        creadores = jugadores_extra.get("creadores", [])
        recuperadores = jugadores_extra.get("recuperadores", [])
        partes_apunte = []
        if asistentes:
            top_a = asistentes[0]
            partes_apunte.append(
                f"la claridad en el último pase de {top_a['nombre']} ({top_a['asistencias']} asistencia{'s' if top_a['asistencias'] != 1 else ''})"
            )
        elif creadores:
            top_c = creadores[0]
            partes_apunte.append(
                f"la fluidez que aportó {top_c['nombre']} en la gestación ({top_c['pases_clave']} pases clave)"
            )
        if recuperadores:
            top_r = recuperadores[0]
            partes_apunte.append(
                f"el sostén defensivo de {top_r['nombre']} en los duelos individuales ({top_r['entradas']} recuperaciones)"
            )
        if partes_apunte:
            apunte_colectivo = " En el engranaje colectivo destacó especialmente " + " y ".join(partes_apunte) + "."

    if relatos_goles:
        parrafo2 = " ".join(relatos_goles) + apunte_colectivo
    else:
        parrafo2 = (
            f"El paso de los minutos no logró alterar el marcador inicial. {local_nom} probó fortuna con "
            f"{puerta_l} remates entre los tres palos y {vis_nom} respondió con {puerta_v}, pero las ayudas "
            f"defensivas y la falta de finura en el último toque mantuvieron el cerrojo hasta la conclusión."
            + apunte_colectivo
        )

    def _formatear_incidencia(raw_nom: str) -> str:
        limpio = _limpiar_nombre(raw_nom)
        return re.sub(r"\((\d+)\)", r"(\1')", limpio)

    if expulsados:
        nombres_exp = ", ".join(_formatear_incidencia(nombre) for nombre in expulsados)
        plural_exp = len(expulsados) > 1
        parrafo2 += (
            f" El desarrollo quedó además condicionado por {'las expulsiones' if plural_exp else 'la expulsión'} de {nombres_exp}, "
            f"que obligó a reajustar líneas en inferioridad numérica."
        )
    if lesionados:
        nombres_les = ", ".join(_formatear_incidencia(nombre) for nombre in lesionados)
        parrafo2 += f" En el capítulo de contratiempos físicos, el encuentro dejó {'las bajas' if len(lesionados) > 1 else 'la lesión'} de {nombres_les}."

    # ------------------------------------------------------------------
    # ACTO 3: DESENLACE, FIGURAS INDIVIDUALES Y CONSECUENCIA COMPETITIVA
    # ------------------------------------------------------------------
    clasif_nom = drama.get("clasificado_nom") or ganador_nom
    elim_nom = drama.get("eliminado_nom") or perdedor_nom
    pen_l = drama.get("penaltis_l", 0)
    pen_v = drama.get("penaltis_v", 0)

    if drama.get("es_penaltis") or drama["arquetipo"] == "TANDA_PENALTIS":
        parrafo3 = (
            f"Sin que nadie lograra desnivelar el {gl}-{gv} durante el tiempo suplementario, la eliminatoria "
            f"quedó en manos de la tanda de penaltis. Desde los once metros, {clasif_nom} mostró mayor firmeza "
            f"para imponerse por {pen_l}-{pen_v} y certificar su clasificación frente a un {elim_nom} que compitió hasta el límite."
        )
    elif drama.get("es_prorroga") or drama["arquetipo"] == "PRORROGA_AGONICA":
        parrafo3 = (
            f"Tras el empate al término de los noventa minutos reglamentarios, el desgaste físico pesó en la prórroga. "
            f"Fue ahí donde {clasif_nom} supo gestionar mejor sus esfuerzos para sellar el {gl}-{gv} definitivo y dejar en la cuneta a {elim_nom}."
        )
    elif drama["arquetipo"] == "PASE_COPERO":
        parrafo3 = (
            f"En el tramo final, {clasif_nom} supo enfriar el ritmo del encuentro y proteger el {gl}-{gv} ante las acometidas de {elim_nom}. "
            f"El pitido final confirmó la clasificación de {clasif_nom} para la siguiente ronda del torneo."
        )
    elif drama["arquetipo"] == "GOL_AGONICO":
        gol_ag = drama["gol_agonico"] or {}
        nom_ag = _limpiar_nombre(gol_ag.get("jugador", clean_mvp)) or "el autor del tanto"
        min_ag = gol_ag.get("minuto", 89)
        if drama["ganador"] == "empate":
            if drama.get("es_eliminatoria"):
                parrafo3 = (
                    f"El tanto de {nom_ag} en el minuto {min_ag}' evitó que la eliminatoria quedara decantada antes de tiempo "
                    f"y cerró el choque con un {gl}-{gv} que deja todo abierto."
                )
            else:
                parrafo3 = (
                    f"La diana de {nom_ag} en el minuto {min_ag}' premió la fe del equipo en los compases finales y selló el {gl}-{gv}. "
                    f"Un desenlace que dejó sensaciones contrapuestas en ambos banquillos tras noventa minutos de máxima exigencia."
                )
        else:
            consec = "el billete a la siguiente ronda" if drama.get("es_eliminatoria") else "tres puntos de enorme valor"
            parrafo3 = (
                f"El tanto de {nom_ag} en el minuto {min_ag}', cuando apenas quedaba margen de respuesta, terminó por decantar un "
                f"encuentro muy cerrado. {ganador_nom} gestionó con oficio los últimos instantes y se adjudicó {consec} ante {perdedor_nom} ({gl}-{gv})."
            )
    elif drama["arquetipo"] == "REMONTADA":
        consec = "avanzar de eliminatoria" if drama.get("es_eliminatoria") else "sumar los tres puntos en juego"
        parrafo3 = (
            f"La capacidad de reacción mostrada en la segunda mitad permitió a {ganador_nom} dar la vuelta a un partido que se le había puesto "
            f"cuesta arriba antes del descanso. Con el {gl}-{gv} definitivo frente a {perdedor_nom}, el conjunto vencedor logra {consec}."
        )
    elif drama["arquetipo"] == "GOLEADA":
        consec = "su pase a la siguiente fase" if drama.get("es_eliminatoria") else "tres puntos que refuerzan su confianza"
        parrafo3 = (
            f"Con el encuentro encarrilado, {ganador_nom} administró los esfuerzos en la recta final sin perder el control posicional "
            f"y cerró el {gl}-{gv} ante {perdedor_nom}, asegurándose {consec}."
        )
    elif drama["ganador"] == "empate":
        if drama.get("es_eliminatoria"):
            parrafo3 = (
                f"El {gl}-{gv} con el que se cerró el encuentro reflejó la igualdad entre ambos bloques y aplaza la resolución del cruce."
            )
        else:
            parrafo3 = (
                f"En los minutos finales, ambos equipos priorizaron no cometer errores que comprometieran lo cosechado. "
                f"El {gl}-{gv} definitivo selló un reparto de puntos acorde a los méritos contraídos por {local_nom} y {vis_nom}."
            )
    else:
        consec = "certifica su avance a la siguiente ronda" if drama.get("es_eliminatoria") else "suma tres puntos trabajados para su casillero"
        parrafo3 = (
            f"En el último cuarto de hora, {ganador_nom} cerró filas con solvencia para neutralizar los intentos de {perdedor_nom} "
            f"y amarró el {gl}-{gv} final, un resultado con el que {consec}."
        )

    # Cierre con mención sobria y fundamentada al MVP y/o guardameta destacado
    if es_mvp_real:
        detalle_mvp = ""
        if jugadores_extra and jugadores_extra.get("mvp_resumen"):
            detalle_mvp = f" ({jugadores_extra['mvp_resumen']})"
        frases_mvp = [
            f" En el plano individual, {clean_mvp}{detalle_mvp} firmó la actuación más completa sobre el césped.",
            f" La figura del encuentro fue {clean_mvp}{detalle_mvp}, determinante en el ritmo y la lectura de cada jugada.",
            f" Mención especial mereció el despliegue de {clean_mvp}{detalle_mvp}, designado mejor futbolista de la contienda.",
        ]
        parrafo3 += frases_mvp[semilla % len(frases_mvp)]

    # ------------------------------------------------------------------
    # LADILLOS PERIODÍSTICOS (SUBTÍTULOS DE SECCIÓN)
    # ------------------------------------------------------------------
    if dif_pos >= 10:
        sub1 = f"Iniciativa de {dom_pos_nom} en {estadio_corto}"
    elif desc_l == 0 and desc_v == 0:
        sub1 = f"Pulso táctico sin goles hasta el descanso"
    else:
        sub1 = f"El planteamiento inicial en {estadio_corto}"

    if len(goles_ordenados) >= 4:
        sub2 = "Alternativas y eficacia en las áreas"
    elif len(goles_ordenados) == 1:
        autor_1 = _limpiar_nombre(goles_ordenados[0].get("jugador", ""))
        sub2 = f"El acierto de {autor_1} rompe la igualdad" if autor_1 else "Un detalle inclina la balanza"
    elif not goles_ordenados:
        sub2 = "Las defensas se imponen a los ataques"
    elif expulsados:
        sub2 = "Goles y reajuste en inferioridad"
    else:
        sub2 = "El paso por las áreas marca diferencias"

    if drama.get("es_penaltis") or drama["arquetipo"] == "TANDA_PENALTIS":
        sub3 = f"Temple de {clasif_nom} desde los once metros"
    elif drama.get("es_prorroga"):
        sub3 = "Desenlace en el tiempo suplementario"
    elif drama["arquetipo"] == "REMONTADA":
        sub3 = f"Reacción de oficio de {ganador_nom}"
    elif drama["arquetipo"] == "GOL_AGONICO":
        sub3 = "Sentencia en los últimos compases"
    elif drama["ganador"] == "empate":
        sub3 = "Tablas y lectura competitiva"
    elif es_mvp_real:
        sub3 = f"Cierre con sello de {clean_mvp}"
    else:
        sub3 = f"Oficio de {ganador_nom} hasta el pitido final"

    cronistas = [
        "Enviado especial • Redacción Deportes",
        "Crónica de partido • Sección Fútbol Visual ESMS",
        "Corresponsalía Deportiva • Diario Visual ESMS",
        "Análisis y Crónica • Redacción Central",
    ]
    firma_cronista = f"{estadio_corto.upper()} — {cronistas[semilla % len(cronistas)]}"

    return {
        "acto1_arranque": parrafo1,
        "acto2_nudo": parrafo2,
        "acto3_desenlace": parrafo3,
        "subtitulo1": sub1,
        "subtitulo2": sub2,
        "subtitulo3": sub3,
        "firma": firma_cronista,
        "parrafos": [
            {"subtitulo": sub1, "texto": parrafo1},
            {"subtitulo": sub2, "texto": parrafo2},
            {"subtitulo": sub3, "texto": parrafo3},
        ],
        "cuerpo_completo": f"{sub1}\n{parrafo1}\n\n{sub2}\n{parrafo2}\n\n{sub3}\n{parrafo3}",
    }


def simular_ruedas_de_prensa(
    drama: dict,
    local_nom: str,
    vis_nom: str,
    entrenador_l: str,
    entrenador_v: str,
    gl: int,
    gv: int,
    mvp_nom: str,
    expulsados: list[str]
) -> dict:
    """
    Genera declaraciones post-partido creíbles, medidas y de tono profesional
    para ambos entrenadores en sala de prensa.
    """
    coach_l = entrenador_l or f"Técnico de {local_nom}"
    coach_v = entrenador_v or f"Técnico de {vis_nom}"
    clean_mvp = _limpiar_nombre(mvp_nom)
    es_mvp_real = bool(clean_mvp and clean_mvp not in ("Desconocido", "", "El Colectivo"))
    ganador = drama["ganador"]
    semilla = sum(ord(c) for c in f"{local_nom}{vis_nom}{coach_l}{coach_v}") + gl * 7 + gv * 11

    if drama.get("es_penaltis"):
        if ganador == "local":
            cita_l = (
                f"«En una tanda de penaltis cuenta mucho la serenidad con la que llegas al final de la prórroga. "
                f"Los lanzadores asumieron la responsabilidad con mucha convicción y el trabajo hecho durante los 120 minutos tiene su recompensa.»"
            )
            cita_v = (
                f"«Quedar fuera desde los once metros siempre cuesta asimilarlo porque el equipo compitió de principio a fin. "
                f"Hicimos méritos para no llegar a la tanda, pero toca felicitar a {local_nom} y centrarnos en lo que viene.»"
            )
        else:
            cita_l = (
                f"«Después de sostener un partido tan exigente durante 120 minutos, caer en los penaltis te deja un sabor amargo. "
                f"No puedo reprochar nada al grupo en cuanto a actitud y orden táctico.»"
            )
            cita_v = (
                f"«Sabíamos que la eliminatoria se iba a decidir por detalles. El equipo mantuvo la calma en el momento decisivo "
                f"de la tanda y nos llevamos una clasificación muy trabajada fuera de casa.»"
            )
    elif drama.get("es_prorroga"):
        if ganador == "local":
            cita_l = (
                f"«Ha sido una eliminatoria de mucho desgaste. En la prórroga supimos gestionar mejor las posesiones largas "
                f"y aprovechar el espacio que apareció cuando las fuerzas ya escaseaban.»"
            )
            cita_v = (
                f"«El partido estuvo muy igualado durante los noventa minutos y se nos escapó en una acción puntual del tiempo extra. "
                f"El esfuerzo físico del plantel ha sido intachable.»"
            )
        else:
            cita_l = (
                f"«Nos faltó frescura en el tramo suplementario para sostener la presión. En este tipo de cruces cualquier desajuste "
                f"a esas alturas se paga caro.»"
            )
            cita_v = (
                f"«Llegamos con buenas piernas a la prórroga y los cambios nos dieron el aire que necesitábamos en campo rival. "
                f"Es un pase de ronda muy meritorio.»"
            )
    elif ganador == "local":
        if drama["es_remontada"]:
            mencion = f" y la aportación de {clean_mvp} entre líneas" if es_mvp_real else ""
            cita_l = (
                f"«En el descanso hablamos de mantener la calma y no desordenarnos. Ajustar la presión tras pérdida{mencion} "
                f"nos permitió darle la vuelta a un marcador que se había complicado en la primera mitad.»"
            )
        elif drama["es_goleada"]:
            cita_l = (
                f"«El equipo ha estado muy serio en todas las fases del juego. Cuando logras adelantarte pronto y mantienes la precisión "
                f"en la circulación, los espacios terminan apareciendo de forma natural.»"
            )
        elif drama["gol_agonico"]:
            cita_l = (
                f"«Fue un partido cerrado en el que había que tener paciencia para no conceder transiciones. "
                f"Seguimos insistiendo por las bandas hasta el final y encontramos el gol en el momento justo.»"
            )
        else:
            variantes_l = [
                f"«Sabíamos que {vis_nom} nos iba a exigir mucha concentración en las vigilancias defensivas. Hicimos un partido completo, supimos madurar cada jugada y el resultado es justo.»",
                f"«La clave estuvo en el equilibrio del bloque en el segundo tiempo. Concedimos muy pocas situaciones claras y supimos rentabilizar nuestras llegadas al área.»",
            ]
            cita_l = variantes_l[semilla % len(variantes_l)]

        if expulsados:
            cita_v = (
                f"«Jugar en inferioridad numérica en este estadio te obliga a un esfuerzo doble. El equipo trató de reordenarse "
                f"con dos líneas juntas, pero con un hombre menos nos costó demasiado salir de nuestro campo.»"
            )
        elif drama["gol_agonico"]:
            cita_v = (
                f"«Hicimos un trabajo defensivo muy serio durante casi todo el encuentro y se nos escapa el punto en una de las últimas acciones. "
                f"Duele por el minuto en que llega, pero debemos corregir esa falta de contundencia al cierre.»"
            )
        else:
            variantes_v = [
                f"«Nos costó tener continuidad con el balón y superar su primera línea de presión. Cuando no estás preciso en la salida, ante un rival como {local_nom} terminas sufriendo atrás.»",
                f"«Ellos estuvieron más acertados en las áreas. Tuvimos nuestros minutos para meternos en el partido, pero nos faltó claridad en los últimos metros.»",
            ]
            cita_v = variantes_v[semilla % len(variantes_v)]

    elif ganador == "visitante":
        if expulsados:
            cita_l = (
                f"«La expulsión condicionó nuestro plan de partido. Intentamos mantenernos dentro del encuentro asumiendo riesgos, "
                f"pero ellos supieron encontrar al hombre libre y manejaron bien su ventaja.»"
            )
        elif drama["gol_agonico"]:
            cita_l = (
                f"«El partido estaba controlado para al menos asegurar el empate y un desajuste en el tramo final nos dejó sin margen de reacción. "
                f"A este nivel no puedes desconectarte ni un minuto.»"
            )
        else:
            variantes_l_der = [
                f"«No estuvimos finos en la circulación y cometimos pérdidas que les permitieron correr con ventaja. Toca analizar los errores con calma y preparar ya la próxima jornada.»",
                f"«Nos faltó profundidad para transformar la posesión en ocasiones claras. {vis_nom} defendió con mucho orden y castigó nuestras imprecisiones.»",
            ]
            cita_l = variantes_l_der[semilla % len(variantes_l_der)]

        if drama["es_remontada"]:
            cita_v = (
                f"«El equipo tuvo madurez para no precipitarse tras ir por debajo en la primera parte. Ajustamos las marcas en el descanso "
                f"y en la segunda mitad fuimos mucho más verticales y eficaces.»"
            )
        elif drama["es_goleada"]:
            cita_v = (
                f"«Interpretamos muy bien lo que pedía el encuentro desde el inicio. Recuperar rápido en campo contrario nos dio opciones "
                f"muy claras y hoy los delanteros estuvieron especialmente acertados.»"
            )
        else:
            variantes_v_vic = [
                f"«Sumar fuera de casa en un escenario como este siempre tiene mucho mérito. El bloque trabajó con mucha solidaridad sin balón y supimos golpear en los momentos oportunos.»",
                f"«Planteamos un partido inteligente, cerrando sus líneas de pase interiores y saliendo con criterio. Los jugadores ejecutaron el plan a la perfección.»",
            ]
            cita_v = variantes_v_vic[semilla % len(variantes_v_vic)]

    else:  # empate
        variantes_emp_l = [
            f"«Queríamos dejar los tres puntos en casa, pero enfrente tuvimos a un {vis_nom} muy bien plantado. Nos faltó algo de calma en el último pase para desequilibrar el marcador.»",
            f"«Fue un encuentro muy parejo en el que ninguno de los dos equipos regaló espacios. Sumar siempre cuenta, aunque nos quedamos con la sensación de haber podido hacer algo más.»",
        ]
        variantes_emp_v = [
            f"«Hicimos un partido serio y competitivo a domicilio. El punto es positivo por el trabajo colectivo, aunque tuvimos un par de transiciones en las que pudimos decidir mejor.»",
            f"«El empate refleja bien lo que se vio sobre el campo. Ambos equipos tuvimos nuestras fases de dominio y el orden defensivo terminó imponiéndose.»",
        ]
        cita_l = variantes_emp_l[semilla % len(variantes_emp_l)]
        cita_v = variantes_emp_v[semilla % len(variantes_emp_v)]

    return {
        "entrenador_local": {
            "nombre": coach_l,
            "club": local_nom,
            "declaraciones": cita_l,
            "animo": "Satisfecho" if ganador == "local" else ("Autocrítico" if ganador == "visitante" else "Mesurado")
        },
        "entrenador_visitante": {
            "nombre": coach_v,
            "club": vis_nom,
            "declaraciones": cita_v,
            "animo": "Satisfecho" if ganador == "visitante" else ("Autocrítico" if ganador == "local" else "Conformista")
        }
    }


def calcular_calificaciones_partido(
    reporte,
    cod_loc: str,
    cod_vis: str,
    nom_l: str,
    nom_v: str,
    escudo_l: str,
    escudo_v: str,
    gl: int,
    gv: int,
    mvp_nom: str
) -> dict:
    """
    Calcula las calificaciones periodísticas (1.0 a 10.0) y las Picas del Diario (♠ a ♠♠♠♠)
    para todos los futbolistas que disputaron el encuentro.
    """
    cod_l = (cod_loc or "").lower().strip()
    cod_v = (cod_vis or "").lower().strip()

    resultado_l = "G" if gl > gv else ("E" if gl == gv else "P")
    resultado_v = "G" if gv > gl else ("E" if gl == gv else "P")

    res = {
        "local": {
            "equipo_nombre": nom_l,
            "equipo_id": cod_l,
            "escudo": escudo_l,
            "media_equipo": "6.0",
            "jugadores": []
        },
        "visitante": {
            "equipo_nombre": nom_v,
            "equipo_id": cod_v,
            "escudo": escudo_v,
            "media_equipo": "6.0",
            "jugadores": []
        }
    }

    notas_loc = []
    notas_vis = []

    cab = getattr(reporte, "cabecera", None)
    titulares_l_set = {
        _limpiar_nombre(j_t.nombre).lower()
        for j_t in getattr(cab, "once_local", [])
    } if cab and getattr(cab, "once_local", None) else set()
    titulares_v_set = {
        _limpiar_nombre(j_t.nombre).lower()
        for j_t in getattr(cab, "once_visitante", [])
    } if cab and getattr(cab, "once_visitante", None) else set()

    for j in reporte.jugadores:
        eq_code = (j.equipo.codigo or "").lower() if j.equipo else ""
        es_local = (eq_code == cod_l)
        es_vis = (eq_code == cod_v)
        if not es_local and not es_vis:
            continue

        equipo_lado = "local" if es_local else "visitante"
        res_eq = resultado_l if es_local else resultado_v
        goles_recibidos = gv if es_local else gl

        minutos = getattr(j, "minutos", 90)
        pos = (getattr(j, "posicion", "") or "MF").upper()
        goles = getattr(j, "goles", 0)
        asist = getattr(j, "asistencias", 0)
        paradas = getattr(j, "paradas", 0)
        entradas = getattr(j, "entradas_ganadas", 0)
        pases = getattr(j, "pases_clave", 0)
        tiros = getattr(j, "tiros", 0)
        amarillas = getattr(j, "amarillas", 0)
        rojas = getattr(j, "rojas", 0)

        clean_name = _limpiar_nombre(j.nombre)
        es_mvp = (clean_name.lower() == _limpiar_nombre(mvp_nom).lower())

        if titulares_l_set or titulares_v_set:
            es_titular_real = (clean_name.lower() in titulares_l_set) if es_local else (clean_name.lower() in titulares_v_set)
        else:
            es_titular_real = (minutos >= 60)

        # Si jugó testimonial (< 15 minutos sin acciones clave)
        if minutos < 15 and (goles == 0 and asist == 0 and paradas == 0 and rojas == 0 and amarillas == 0):
            res[equipo_lado]["jugadores"].append({
                "nombre": j.nombre,
                "nombre_clean": clean_name,
                "posicion": pos,
                "foto": foto_jugador(j.nombre),
                "equipo_id": cod_l if es_local else cod_v,
                "minutos": minutos,
                "nota": "-",
                "nota_num": 0.0,
                "picas": 0,
                "picas_display": "s.c.",
                "juicio": "Testimonial",
                "stats_resumen": f"{minutos}' jugados",
                "es_mvp": False,
                "es_titular": es_titular_real,
                "goles": goles,
                "asistencias": asist,
                "tiros": tiros,
                "pases_clave": pases,
                "entradas_ganadas": entradas,
                "paradas": paradas,
                "badge_class": "badge-pos-bench",
                "grade_class": "grade-sc"
            })
            continue

        # Nota base de partida (estilo prensa europea: 5.8)
        nota = 5.8

        # Factor resultado de equipo
        if res_eq == "G":
            nota += 0.5
        elif res_eq == "P":
            nota -= 0.4

        # Impacto según demarcación táctica
        if pos == "GK":
            if goles_recibidos == 0:
                nota += 1.2
            elif goles_recibidos == 1:
                nota += 0.2
            else:
                nota -= (goles_recibidos - 1) * 0.4
            nota += paradas * 0.45
        elif pos in ("DF", "CD", "RD", "LD"):
            if goles_recibidos == 0:
                nota += 0.8
            elif goles_recibidos > 2:
                nota -= (goles_recibidos - 2) * 0.3
            nota += entradas * 0.35
            nota += pases * 0.25
            nota += goles * 1.8
            nota += asist * 1.2
        elif pos in ("MF", "DM", "AM", "CM", "RM", "LM"):
            nota += pases * 0.40
            nota += entradas * 0.25
            nota += tiros * 0.15
            nota += goles * 1.4
            nota += asist * 1.1
        else: # Delanteros FW, CF, ST
            nota += goles * 1.5
            nota += asist * 1.1
            nota += tiros * 0.2
            nota += pases * 0.25
            if goles == 0 and tiros == 0:
                nota -= 0.5

        # Penalización disciplinaria
        if amarillas > 0:
            nota -= 0.4
        if rojas > 0:
            nota -= 2.5

        # Distinción de Jugador Más Valioso (MVP)
        if es_mvp:
            nota = max(nota, 8.5)
            nota += 0.4

        # Revulsivos desde el banquillo
        if minutos < 45 and (goles > 0 or asist > 0):
            nota += 0.6

        # Acotación matemática entre 1.5 y 9.9
        nota = max(1.5, min(9.9, nota))
        nota_redondeada = round(nota, 1)

        if es_local:
            notas_loc.append(nota_redondeada)
        else:
            notas_vis.append(nota_redondeada)

        # Mapeo a Picas del Diario y Juicios Periodísticos
        if nota_redondeada >= 9.0 or (goles >= 2 and nota_redondeada >= 8.5):
            picas = 4
            picas_display = "♠♠♠♠"
            grade_class = "grade-legend"
            juicios = ["Exhibición", "Estelar", "Inconmensurable", "Matrícula de honor"]
        elif nota_redondeada >= 7.5:
            picas = 3
            picas_display = "♠♠♠"
            grade_class = "grade-high"
            juicios = ["Magnífico", "Decisivo", "Imperial", "Sobresaliente"]
        elif nota_redondeada >= 6.0:
            picas = 2
            picas_display = "♠♠"
            grade_class = "grade-good"
            juicios = ["Notable", "Cumplidor", "Incisivo", "Acertado"]
        elif nota_redondeada >= 4.5:
            picas = 1
            picas_display = "♠"
            grade_class = "grade-pass"
            juicios = ["Discreto", "Gris", "Intermitente", "Aprobado"]
        else:
            picas = 0
            picas_display = "—"
            grade_class = "grade-fail"
            juicios = ["Desdibujado", "Superado", "Negativo", "Desafortunado"]

        if rojas > 0:
            juicios = ["Expulsado", "Desquiciado"]
            grade_class = "grade-fail"

        # Determinación reproducible del juicio
        idx_j = (int(nota_redondeada * 10) + len(j.nombre)) % len(juicios)
        juicio_final = juicios[idx_j]

        # Resumen de contribuciones clave
        stats_partes = []
        if goles > 0: stats_partes.append(f"{goles} gol{'es' if goles > 1 else ''}")
        if asist > 0: stats_partes.append(f"{asist} asist.")
        if paradas > 0: stats_partes.append(f"{paradas} paradas")
        if entradas > 0: stats_partes.append(f"{entradas} robos")
        if pases > 0: stats_partes.append(f"{pases} pases clave")
        if tiros > 0 and goles == 0: stats_partes.append(f"{tiros} tiros")
        if rojas > 0: stats_partes.append("🟥 Roja")
        elif amarillas > 0: stats_partes.append("🟨 Amarilla")

        stats_resumen = ", ".join(stats_partes) if stats_partes else "Trabajo posicional"

        # Clases de badge de posición
        pos_badge = "badge-pos-mf"
        if pos == "GK": pos_badge = "badge-pos-gk"
        elif pos in ("DF", "CD", "RD", "LD"): pos_badge = "badge-pos-df"
        elif pos in ("FW", "CF", "ST"): pos_badge = "badge-pos-fw"

        res[equipo_lado]["jugadores"].append({
            "nombre": j.nombre,
            "nombre_clean": clean_name,
            "posicion": pos,
            "foto": foto_jugador(j.nombre),
            "equipo_id": cod_l if es_local else cod_v,
            "minutos": minutos,
            "nota": f"{nota_redondeada:.1f}",
            "nota_num": nota_redondeada,
            "picas": picas,
            "picas_display": picas_display,
            "juicio": juicio_final,
            "stats_resumen": stats_resumen,
            "es_mvp": es_mvp,
            "es_titular": es_titular_real,
            "goles": goles,
            "asistencias": asist,
            "tiros": tiros,
            "pases_clave": pases,
            "entradas_ganadas": entradas,
            "paradas": paradas,
            "badge_class": pos_badge,
            "grade_class": grade_class
        })

    # Medias de equipo
    if notas_loc:
        res["local"]["media_equipo"] = f"{sum(notas_loc) / len(notas_loc):.1f}"
    if notas_vis:
        res["visitante"]["media_equipo"] = f"{sum(notas_vis) / len(notas_vis):.1f}"

    # Ordenar por titulares primero (GK -> DF -> MF -> FW) y luego suplentes por nota
    orden_pos = {"GK": 0, "DF": 1, "CD": 1, "RD": 1, "LD": 1, "DM": 2, "MF": 2, "CM": 2, "AM": 2, "RM": 2, "LM": 2, "FW": 3, "CF": 3, "ST": 3}
    for lado in ("local", "visitante"):
        res[lado]["jugadores"].sort(key=lambda x: (not x["es_titular"], orden_pos.get(x["posicion"], 99), -x["nota_num"]))

    return res


def extraer_goleadores_limpios(goleadores_lista: list[str]) -> list[dict]:
    """Extrae los jugadores y minutos de la lista de goleadores del acta."""
    goles = []
    for g in (goleadores_lista or []):
        m = re.match(r'^([\w.-]+)\s*\(([^)]+)\)', str(g).strip())
        if not m:
            continue
        nom = _limpiar_nombre(m.group(1))
        for item in m.group(2).split(","):
            minuto = re.match(r"^\s*(\d+)\s*(pen|og)?", item, re.IGNORECASE)
            if minuto:
                goles.append({
                    "jugador": nom,
                    "minuto": int(minuto.group(1)),
                    "penalti": (minuto.group(2) or "").lower() == "pen",
                    "autogol": (minuto.group(2) or "").lower() == "og",
                })
    return goles


def generar_fotoperiodismo_portada(
    drama: dict,
    local_nom: str,
    vis_nom: str,
    cod_l: str,
    cod_v: str,
    gl: int,
    gv: int,
    estadio: str,
    mvp_datos: dict,
    goleadores_l_raw: list[str],
    goleadores_v_raw: list[str],
    calificaciones: dict = None
) -> dict:
    """
    Genera la composición de fotoperiodismo de primera plana: protagonista estelar,
    sello o titular de impacto, pie de foto editorial auténtico y goles detallados.
    """
    goles_l = extraer_goleadores_limpios(goleadores_l_raw)
    goles_v = extraer_goleadores_limpios(goleadores_v_raw)
    arq = drama.get("arquetipo", "VICTORIA_TRABAJADA")

    todos_jugadores = []
    if calificaciones:
        todos_jugadores = (
            calificaciones.get("local", {}).get("jugadores", []) +
            calificaciones.get("visitante", {}).get("jugadores", [])
        )

    protagonista = None
    sello = "MVP del partido"
    titular_foto = f"El jugador más valioso de {local_nom} - {vis_nom}"
    pie_de_foto = f"El jugador más valioso del encuentro fue {mvp_datos.get('nombre_clean', 'el MVP')}."

    clasif_nom = drama.get("clasificado_nom") or (local_nom if drama.get("ganador") == "local" else vis_nom)
    elim_nom = drama.get("eliminado_nom") or (vis_nom if drama.get("ganador") == "local" else local_nom)

    if arq == "TANDA_PENALTIS":
        pen_l = drama.get("penaltis_l", 0)
        pen_v = drama.get("penaltis_v", 0)
        sello = f"Clasificación por penaltis ({pen_l}-{pen_v})"
        titular_foto = f"{clasif_nom} se clasifica en los penaltis"
        pie_de_foto = f"{clasif_nom} eliminó a {elim_nom} tras resolver la tanda por {pen_l}-{pen_v}."

    elif arq == "PRORROGA_AGONICA":
        sello = "Partido resuelto en la prórroga"
        titular_foto = f"{clasif_nom} avanza tras vencer en la prórroga"
        pie_de_foto = f"{clasif_nom} venció {gl}-{gv} a {elim_nom} y se clasificó."

    elif arq == "PASE_COPERO":
        sello = "Clasificado"
        titular_foto = f"{clasif_nom} avanza a la siguiente ronda"
        pie_de_foto = f"{clasif_nom} venció {gl}-{gv} a {elim_nom} y sigue en la competición."

    elif arq == "GOL_AGONICO":
        goles_tardios = [g for g in (goles_l + goles_v) if g["minuto"] >= 85]
        if goles_tardios:
            g_tardio = goles_tardios[-1]
            nom_heroe = g_tardio["jugador"]
            min_gol = g_tardio["minuto"]
            sello = f"Gol en el minuto {min_gol}'"
            titular_foto = f"El gol de {nom_heroe} en el tramo final"
            if drama.get("ganador") == "empate":
                pie_de_foto = f"{nom_heroe} marcó en el minuto {min_gol}' y dejó el marcador en empate ({gl}-{gv})."
            else:
                pie_de_foto = f"{nom_heroe} marcó en el minuto {min_gol}' en la victoria de {clasif_nom} ({gl}-{gv})."
            protagonista = next((j for j in todos_jugadores if nom_heroe.lower() in j["nombre_clean"].lower()), None)

    elif arq == "REMONTADA":
        ganador_nom = local_nom if drama.get("ganador") == "local" else vis_nom
        sello = "Remontada"
        titular_foto = f"{ganador_nom} dio la vuelta al marcador"
        pie_de_foto = f"{ganador_nom} remontó ante {elim_nom} y ganó {gl}-{gv}."

    elif arq == "GOLEADA":
        ganador_nom = local_nom if drama.get("ganador") == "local" else vis_nom
        sello = "Victoria amplia"
        titular_foto = f"{ganador_nom} ganó {gl}-{gv}"
        pie_de_foto = f"{ganador_nom} venció a {elim_nom} por una diferencia de {abs(gl - gv)} goles."

    elif arq == "CERROJO_PORTEROS":
        sello = "Paradas destacadas"
        titular_foto = f"Los porteros, protagonistas de {local_nom} - {vis_nom}"
        pie_de_foto = f"Al menos un guardameta realizó {drama['max_paradas']} paradas en el encuentro."

    elif arq == "BATALLA_CAMPAL":
        sello = "Partido intenso"
        titular_foto = f"Un encuentro disputado entre {local_nom} y {vis_nom}"
        pie_de_foto = f"El partido terminó {gl}-{gv} y registró una expulsión o un elevado número de faltas."

    if not protagonista:
        protagonista_calificado = next(
            (
                jugador for jugador in todos_jugadores
                if jugador.get("nombre_clean", "").lower() == mvp_datos.get("nombre_clean", "").lower()
            ),
            None,
        )
        protagonista = protagonista_calificado.copy() if protagonista_calificado else {
            "nombre": mvp_datos.get("nombre", mvp_datos.get("nombre_clean", "Figura del partido")),
            "nombre_clean": mvp_datos.get("nombre_clean", "Figura del partido"),
            "foto": mvp_datos.get("foto", "/static/jugadores/default.png"),
            "club_nombre": mvp_datos.get("equipo", local_nom),
            "equipo_id": mvp_datos.get("equipo_id", cod_l),
            "posicion": mvp_datos.get("posicion", "MF"),
            "nota": "—",
            "picas_display": "s.c.",
            "grade_class": "grade-sc",
            "badge_class": "badge-pos-mf",
            "juicio": "",
        }
    if protagonista:
        if not protagonista.get("club_nombre"):
            protagonista["club_nombre"] = (
                local_nom if protagonista.get("equipo_id") == cod_l else vis_nom
            )
        if not protagonista.get("equipo_id"):
            protagonista["equipo_id"] = mvp_datos.get("equipo_id") or (cod_l if protagonista.get("club_nombre") == local_nom else cod_v)
        if not protagonista.get("nombre"):
            protagonista["nombre"] = protagonista.get("nombre_clean", "")

    if protagonista:
        if arq not in ("GOL_AGONICO", "REMONTADA", "GOLEADA", "CERROJO_PORTEROS", "BATALLA_CAMPAL", "TANDA_PENALTIS", "PRORROGA_AGONICA", "PASE_COPERO"):
            titular_foto = f"{protagonista['nombre_clean']}, jugador más valioso"
            pie_de_foto = (
                f"{protagonista['nombre_clean']} ({protagonista['club_nombre']}) fue elegido "
                f"jugador más valioso del encuentro."
            )

    if protagonista:
        if not protagonista.get("foto"):
            protagonista["foto"] = "/static/jugadores/default.png"
        eq_id = protagonista.get("equipo_id")
        protagonista["escudo"] = f"/static/escudos/{eq_id}.png" if eq_id else f"/static/escudos/{cod_l}.png"

    return {
        "protagonista": protagonista,
        "sello": sello,
        "titular_foto": titular_foto,
        "pie_de_foto": pie_de_foto,
        "goles_local": goles_l,
        "goles_visitante": goles_v,
    }


def generar_timeline_y_stats_partido(
    reporte,
    cod_loc: str,
    cod_vis: str,
    nom_l: str,
    nom_v: str,
    escudo_l: str,
    escudo_v: str,
    gl: int,
    gv: int,
    es_prorroga: bool = False,
    es_penaltis: bool = False,
    pen_l: int = 0,
    pen_v: int = 0,
    clasificado_nom: str = None,
    estadio: str = ""
) -> tuple[list[dict], list[dict]]:
    """
    Construye la Línea de Tiempo Minuto a Minuto unificada (goles, tarjetas,
    cambios, lesiones, descanso, prórroga, penaltis) y las Estadísticas
    Comparativas Cara a Cara para el pliego de partido del modal.
    """
    # 1. Goles
    goles_l = extraer_goleadores_limpios(reporte.detalles_local.goleadores)
    goles_v = extraer_goleadores_limpios(reporte.detalles_visitante.goleadores)

    # 2. Amonestados, expulsados y lesionados
    def parse_card_list(cards):
        items = []
        for c in (cards or []):
            for m in re.finditer(r'([A-Za-z0-9_]+)\s*\((\d+)\)', str(c)):
                items.append({
                    "jugador": _limpiar_nombre(m.group(1)),
                    "minuto": int(m.group(2))
                })
        return items

    amarillas_l = parse_card_list(reporte.detalles_local.amonestados)
    amarillas_v = parse_card_list(reporte.detalles_visitante.amonestados)
    rojas_l = parse_card_list(reporte.detalles_local.expulsados)
    rojas_v = parse_card_list(reporte.detalles_visitante.expulsados)
    lesiones_l = parse_card_list(reporte.detalles_local.lesionados)
    lesiones_v = parse_card_list(reporte.detalles_visitante.lesionados)

    # 3. Sustituciones
    cambios_l = []
    cambios_v = []
    for ev in reporte.eventos:
        if ev.tipo == "cambio":
            eq_code = (getattr(ev.equipo, 'codigo', '') or '').lower()
            desc = ev.descripcion or ""
            m_sub = re.search(r'([\w_]+)\s+substituye\s+a\s+([\w_]+)', desc)
            m_in = re.search(r'llama\s+a\s+([\w_]+)', desc)
            entra = None
            sale = None
            if m_sub:
                entra = _limpiar_nombre(m_sub.group(1))
                sale = _limpiar_nombre(m_sub.group(2))
            elif m_in:
                entra = _limpiar_nombre(m_in.group(1))

            if entra:
                item_cambio = {
                    "minuto": ev.minuto,
                    "entra": entra,
                    "sale": sale,
                    "descripcion": f"Entra {entra}" + (f", sale {sale}" if sale else "")
                }
                if eq_code == cod_loc:
                    cambios_l.append(item_cambio)
                else:
                    cambios_v.append(item_cambio)

    # 4. Construir Timeline Cronológico
    raw_events = []

    # Pitido inicial
    raw_events.append({
        "minuto": 0,
        "tipo": "inicio",
        "icono": "fa-whistle",
        "equipo": "neutral",
        "titulo": "Inicio del Encuentro",
        "descripcion": f"Comienza a rodar el balón en el {estadio} entre {nom_l} y {nom_v}."
    })

    for g in goles_l:
        raw_events.append({
            "minuto": g["minuto"],
            "tipo": "gol",
            "icono": "fa-futbol",
            "equipo": "local",
            "equipo_id": cod_loc,
            "equipo_nom": nom_l,
            "jugador": g["jugador"],
            "titulo": f"¡GOL de {nom_l}!",
            "descripcion": f"Anota {g['jugador']} para {nom_l}."
        })
    for g in goles_v:
        raw_events.append({
            "minuto": g["minuto"],
            "tipo": "gol",
            "icono": "fa-futbol",
            "equipo": "visitante",
            "equipo_id": cod_vis,
            "equipo_nom": nom_v,
            "jugador": g["jugador"],
            "titulo": f"¡GOL de {nom_v}!",
            "descripcion": f"Anota {g['jugador']} para {nom_v}."
        })

    for a in amarillas_l:
        raw_events.append({
            "minuto": a["minuto"],
            "tipo": "amarilla",
            "icono": "fa-square",
            "badge_class": "badge-yellow-card",
            "equipo": "local",
            "equipo_id": cod_loc,
            "equipo_nom": nom_l,
            "jugador": a["jugador"],
            "titulo": f"Tarjeta Amarilla ({nom_l})",
            "descripcion": f"Amonestación para {a['jugador']}."
        })
    for a in amarillas_v:
        raw_events.append({
            "minuto": a["minuto"],
            "tipo": "amarilla",
            "icono": "fa-square",
            "badge_class": "badge-yellow-card",
            "equipo": "visitante",
            "equipo_id": cod_vis,
            "equipo_nom": nom_v,
            "jugador": a["jugador"],
            "titulo": f"Tarjeta Amarilla ({nom_v})",
            "descripcion": f"Amonestación para {a['jugador']}."
        })

    for r in rojas_l:
        raw_events.append({
            "minuto": r["minuto"],
            "tipo": "roja",
            "icono": "fa-square",
            "badge_class": "badge-red-card",
            "equipo": "local",
            "equipo_id": cod_loc,
            "equipo_nom": nom_l,
            "jugador": r["jugador"],
            "titulo": f"¡TARJETA ROJA! ({nom_l})",
            "descripcion": f"{r['jugador']} es expulsado. {nom_l} se queda con diez futbolistas."
        })
    for r in rojas_v:
        raw_events.append({
            "minuto": r["minuto"],
            "tipo": "roja",
            "icono": "fa-square",
            "badge_class": "badge-red-card",
            "equipo": "visitante",
            "equipo_id": cod_vis,
            "equipo_nom": nom_v,
            "jugador": r["jugador"],
            "titulo": f"¡TARJETA ROJA! ({nom_v})",
            "descripcion": f"{r['jugador']} es expulsado. {nom_v} se queda con diez futbolistas."
        })

    for l in lesiones_l:
        raw_events.append({
            "minuto": l["minuto"],
            "tipo": "lesion",
            "icono": "fa-briefcase-medical",
            "badge_class": "badge-injury",
            "equipo": "local",
            "equipo_id": cod_loc,
            "equipo_nom": nom_l,
            "jugador": l["jugador"],
            "titulo": f"Baja por Lesión ({nom_l})",
            "descripcion": f"{l['jugador']} se retira con molestias físicas."
        })
    for l in lesiones_v:
        raw_events.append({
            "minuto": l["minuto"],
            "tipo": "lesion",
            "icono": "fa-briefcase-medical",
            "badge_class": "badge-injury",
            "equipo": "visitante",
            "equipo_id": cod_vis,
            "equipo_nom": nom_v,
            "jugador": l["jugador"],
            "titulo": f"Baja por Lesión ({nom_v})",
            "descripcion": f"{l['jugador']} se retira con molestias físicas."
        })

    for s in cambios_l:
        raw_events.append({
            "minuto": s["minuto"],
            "tipo": "cambio",
            "icono": "fa-arrow-right-arrow-left",
            "badge_class": "badge-sub",
            "equipo": "local",
            "equipo_id": cod_loc,
            "equipo_nom": nom_l,
            "jugador": s["entra"],
            "titulo": f"Sustitución en {nom_l}",
            "descripcion": s["descripcion"]
        })
    for s in cambios_v:
        raw_events.append({
            "minuto": s["minuto"],
            "tipo": "cambio",
            "icono": "fa-arrow-right-arrow-left",
            "badge_class": "badge-sub",
            "equipo": "visitante",
            "equipo_id": cod_vis,
            "equipo_nom": nom_v,
            "jugador": s["entra"],
            "titulo": f"Sustitución en {nom_v}",
            "descripcion": s["descripcion"]
        })

    # Descanso
    gl_desc = sum(1 for g in goles_l if g["minuto"] <= 45)
    gv_desc = sum(1 for g in goles_v if g["minuto"] <= 45)
    raw_events.append({
        "minuto": 45,
        "tipo": "descanso",
        "icono": "fa-pause",
        "equipo": "neutral",
        "titulo": f"Descanso • {nom_l} {gl_desc} - {gv_desc} {nom_v}",
        "descripcion": "Los 22 protagonistas se retiran a los vestuarios."
    })

    # Final de los 90 reglamentarios
    if es_prorroga:
        raw_events.append({
            "minuto": 90,
            "tipo": "prorroga_inicio",
            "icono": "fa-clock",
            "equipo": "neutral",
            "titulo": f"Final de los 90' Reglamentarios • {gl} - {gv}",
            "descripcion": "Tablas en el marcador. La eliminatoria se marcha a la prórroga de 30 minutos."
        })
        raw_events.append({
            "minuto": 120,
            "tipo": "prorroga_fin",
            "icono": "fa-hourglass-end",
            "equipo": "neutral",
            "titulo": f"Final de la Prórroga • {gl} - {gv}",
            "descripcion": "Conclusión de los 120 minutos reglamentarios y suplementarios."
        })
    else:
        raw_events.append({
            "minuto": 90,
            "tipo": "fin_partido",
            "icono": "fa-flag-checkered",
            "equipo": "neutral",
            "titulo": f"Final del Partido • {gl} - {gv}",
            "descripcion": "Conclusión del encuentro en el marcador reglamentario."
        })

    if es_penaltis:
        raw_events.append({
            "minuto": 121,
            "tipo": "penaltis",
            "icono": "fa-bullseye",
            "equipo": "neutral",
            "titulo": f"Tanda de Penaltis ({pen_l} - {pen_v})",
            "descripcion": f"¡{clasificado_nom or 'El vencedor'} sella el pase a la siguiente ronda desde los once metros!"
        })

    # Ordenar cronológicamente y acumular marcador en los goles
    raw_events.sort(key=lambda x: (x["minuto"], 0 if x["tipo"] == "gol" else (1 if x["tipo"] == "roja" else 2)))
    score_l = 0
    score_v = 0
    for ev in raw_events:
        if ev["tipo"] == "gol":
            if ev["equipo"] == "local":
                score_l += 1
            else:
                score_v += 1
            ev["marcador_acumulado"] = f"{score_l} - {score_v}"
            ev["titulo"] = f"¡GOL de {ev['equipo_nom']}! ({score_l} - {score_v})"

    timeline = raw_events

    # 5. Estadísticas Cara a Cara
    est_l = reporte.estadisticas.local
    est_v = reporte.estadisticas.visitante

    paradas_l = sum(getattr(j, "paradas", 0) for j in reporte.jugadores if j.equipo and j.equipo.codigo.lower() == cod_loc)
    paradas_v = sum(getattr(j, "paradas", 0) for j in reporte.jugadores if j.equipo and j.equipo.codigo.lower() == cod_vis)

    def calc_pct(a, b):
        tot = a + b
        if tot <= 0:
            return 50.0, 50.0
        pct_a = round((a / tot) * 100.0, 1)
        return pct_a, round(100.0 - pct_a, 1)

    pct_pos_l, pct_pos_v = (est_l.posesion or 50, est_v.posesion or 50)
    pct_tiros_l, pct_tiros_v = calc_pct(est_l.disparos, est_v.disparos)
    pct_puerta_l, pct_puerta_v = calc_pct(est_l.puerta, est_v.puerta)
    pct_ocas_l, pct_ocas_v = calc_pct(est_l.ocasiones, est_v.ocasiones)
    pct_corn_l, pct_corn_v = calc_pct(est_l.corners, est_v.corners)
    pct_falt_l, pct_falt_v = calc_pct(est_l.faltas, est_v.faltas)
    pct_amar_l, pct_amar_v = calc_pct(len(amarillas_l), len(amarillas_v))
    pct_roja_l, pct_roja_v = calc_pct(len(rojas_l), len(rojas_v))
    pct_par_l, pct_par_v = calc_pct(paradas_l, paradas_v)

    stats_comparativas = [
        {"etiqueta": "Posesión de Balón", "val_l": est_l.posesion or 50, "val_v": est_v.posesion or 50, "sufijo": "%", "pct_l": pct_pos_l, "pct_v": pct_pos_v},
        {"etiqueta": "Disparos Totales", "val_l": est_l.disparos, "val_v": est_v.disparos, "sufijo": "", "pct_l": pct_tiros_l, "pct_v": pct_tiros_v},
        {"etiqueta": "Tiros a Puerta", "val_l": est_l.puerta, "val_v": est_v.puerta, "sufijo": "", "pct_l": pct_puerta_l, "pct_v": pct_puerta_v},
        {"etiqueta": "Ocasiones Claras", "val_l": est_l.ocasiones, "val_v": est_v.ocasiones, "sufijo": "", "pct_l": pct_ocas_l, "pct_v": pct_ocas_v},
        {"etiqueta": "Córners", "val_l": est_l.corners, "val_v": est_v.corners, "sufijo": "", "pct_l": pct_corn_l, "pct_v": pct_corn_v},
        {"etiqueta": "Faltas Cometidas", "val_l": est_l.faltas, "val_v": est_v.faltas, "sufijo": "", "pct_l": pct_falt_l, "pct_v": pct_falt_v},
        {"etiqueta": "Tarjetas Amarillas", "val_l": len(amarillas_l), "val_v": len(amarillas_v), "sufijo": "", "pct_l": pct_amar_l, "pct_v": pct_amar_v},
        {"etiqueta": "Tarjetas Rojas", "val_l": len(rojas_l), "val_v": len(rojas_v), "sufijo": "", "pct_l": pct_roja_l, "pct_v": pct_roja_v},
        {"etiqueta": "Paradas de Guardameta", "val_l": paradas_l, "val_v": paradas_v, "sufijo": "", "pct_l": pct_par_l, "pct_v": pct_par_v},
    ]

    return timeline, stats_comparativas


def generar_cronica_partido(
    archivo_o_ruta: Path | str,
    competicion_slug: str = "primera",
    ronda_slug: str = "J1"
) -> dict:
    """
    Genera el informe periodístico completo para un partido individual ESMS.
    """
    ruta = Path(archivo_o_ruta)
    if not ruta.exists():
        raise FileNotFoundError(f"Reporte no encontrado en: {ruta}")

    parser = ParserReporte(equipos_liga)
    reporte = parser.parsear(ruta)

    cab = reporte.cabecera
    cod_loc = (cab.local.codigo or "").lower() if cab.local else ""
    cod_vis = (cab.visitante.codigo or "").lower() if cab.visitante else ""
    info_l = equipos_liga.get(cod_loc, {})
    info_v = equipos_liga.get(cod_vis, {})

    nom_l = info_l.get("nombre") or (cab.local.nombre if cab.local else traducir_equipos(cod_loc))
    nom_v = info_v.get("nombre") or (cab.visitante.nombre if cab.visitante else traducir_equipos(cod_vis))

    escudo_l = f"/static/escudos/{cod_loc}.png"
    escudo_v = f"/static/escudos/{cod_vis}.png"
    color_l = info_l.get("color", "#e11d48")
    color_v = info_v.get("color", "#2563eb")

    gl = int(reporte.estadisticas.goles_local)
    gv = int(reporte.estadisticas.goles_visitante)

    # Marcador al descanso
    desc_l = 0
    desc_v = 0
    # Extraer minutos de goles
    goles_detallados = []
    goles_tardios = []
    goleadores_acta = {
        "local": extraer_goleadores_limpios(reporte.detalles_local.goleadores),
        "visitante": extraer_goleadores_limpios(reporte.detalles_visitante.goleadores),
    }
    for ev in reporte.eventos:
        if ev.tipo in (TipoEvento.GOL.value, TipoEvento.AUTOGOL.value):
            eq_code = (ev.equipo.codigo or "").lower() if ev.equipo else ""
            es_loc = eq_code == cod_loc
            lado_gol = "local" if es_loc else "visitante"
            nombre_evento = _limpiar_nombre(ev.jugador or "").lower()
            margen_minuto = 0 if ev.tipo == TipoEvento.AUTOGOL.value else 1
            acta_gol = {}
            for lado_acta, goles_acta in goleadores_acta.items():
                coincidencias = [
                    gol for gol in goles_acta
                    if abs(gol["minuto"] - ev.minuto) <= margen_minuto
                ]
                acta_gol = next(
                    (
                        gol for gol in coincidencias
                        if nombre_evento and gol["jugador"].lower() == nombre_evento
                    ),
                    coincidencias[0] if len(coincidencias) == 1 else {},
                )
                if acta_gol:
                    lado_gol = lado_acta
                    es_loc = lado_gol == "local"
                    break
            if ev.tipo == TipoEvento.AUTOGOL.value and not acta_gol:
                continue
            nombre_gol = _limpiar_nombre(ev.jugador or acta_gol.get("jugador", ""))
            gol_item = {
                "minuto": ev.minuto,
                "jugador": nombre_gol,
                "equipo": lado_gol,
                "penalti": "pen" in (ev.descripcion or "").lower() or acta_gol.get("penalti", False),
                "autogol": ev.tipo == TipoEvento.AUTOGOL.value or acta_gol.get("autogol", False),
            }
            goles_detallados.append(gol_item)
            if ev.minuto <= 45:
                if es_loc: desc_l += 1
                else: desc_v += 1
            if ev.minuto >= 85:
                goles_tardios.append(gol_item)

    # Tarjetas Rojas
    expulsados = list(reporte.detalles_local.expulsados) + list(reporte.detalles_visitante.expulsados)
    lesionados = list(reporte.detalles_local.lesionados) + list(reporte.detalles_visitante.lesionados)

    # Estadísticas globales
    est_l = reporte.estadisticas.local
    est_v = reporte.estadisticas.visitante
    faltas_totales = int(est_l.faltas + est_v.faltas)
    tiros_totales = int(est_l.disparos + est_v.disparos)

    # Paradas porteros
    paradas_map = {}
    for j in reporte.jugadores:
        if j.posicion == "GK" or j.paradas > 0:
            paradas_map[j.nombre] = j.paradas

    # 1. Prórroga y Penaltis
    texto_raw = ruta.read_text(encoding="utf-8", errors="ignore")
    max_j_min = max([j.minutos for j in reporte.jugadores] + [0])
    has_aet = bool(re.search(r'\bAET\b', texto_raw, re.IGNORECASE))
    eventos_extra = [ev for ev in reporte.eventos if ev.minuto > 98]
    es_penaltis = ("TANDA DE" in texto_raw) or ("tanda de penaltis" in texto_raw.lower()) or ("win on penalties" in texto_raw.lower())
    es_prorroga = es_penaltis or has_aet or max_j_min >= 115 or len(eventos_extra) > 0

    pen_l = 0
    pen_v = 0
    ganador_penaltis = None
    if es_penaltis:
        m_gana = re.search(r'(\w[\w\s]+?)\s+(?:gana la tanda de penaltis|es el ganador|win on penalties)', texto_raw, re.IGNORECASE)
        if m_gana:
            cand_g = m_gana.group(1).strip()
            ganador_penaltis = "visitante" if (nom_v.lower() in cand_g.lower() or cod_vis.lower() in cand_g.lower()) else "local"
        tanteos = re.findall(r'(\b[\w\s]+?)\s+(\d+)\s*-\s*(\d+)\s+([\w\s]+?)\.\.\.', texto_raw)
        if tanteos:
            pen_l = int(tanteos[-1][1])
            pen_v = int(tanteos[-1][2])
            if not ganador_penaltis:
                ganador_penaltis = "local" if pen_l > pen_v else "visitante"

    # Determinación de eliminatoria y clasificado
    cfg_comp = CONFIG_COMPETICIONES.get(competicion_slug.lower(), {})
    es_eliminatoria = (not cfg_comp.get("es_liga", True)) or any(k in ronda_slug.lower() for k in ["octav", "cuart", "semif", "final", "previa", "diecis"])
    clasificado_nom = None
    clasificado_id = None
    eliminado_nom = None
    eliminado_id = None
    resolucion_tag = ""

    if es_eliminatoria:
        if es_penaltis:
            resolucion_tag = f"Penaltis ({pen_l} - {pen_v})"
            if ganador_penaltis == "visitante":
                clasificado_nom, clasificado_id = nom_v, cod_vis
                eliminado_nom, eliminado_id = nom_l, cod_loc
            else:
                clasificado_nom, clasificado_id = nom_l, cod_loc
                eliminado_nom, eliminado_id = nom_v, cod_vis
        elif gl > gv:
            clasificado_nom, clasificado_id = nom_l, cod_loc
            eliminado_nom, eliminado_id = nom_v, cod_vis
            resolucion_tag = "Prórroga" if es_prorroga else ""
        elif gv > gl:
            clasificado_nom, clasificado_id = nom_v, cod_vis
            eliminado_nom, eliminado_id = nom_l, cod_loc
            resolucion_tag = "Prórroga" if es_prorroga else ""
        else:
            resolucion_tag = "Empate"

    # Clasificar drama
    drama = clasificar_drama_partido(
        goles_l=gl,
        goles_v=gv,
        descanso_l=desc_l,
        descanso_v=desc_v,
        rojas_total=len(expulsados),
        goles_tardios=goles_tardios,
        paradas_porteros=paradas_map,
        faltas_totales=faltas_totales,
        tiros_totales=tiros_totales,
        es_prorroga=es_prorroga,
        es_penaltis=es_penaltis,
        penaltis_l=pen_l,
        penaltis_v=pen_v,
        ganador_penaltis=ganador_penaltis,
        clasificado_nom=clasificado_nom,
        eliminado_nom=eliminado_nom,
        es_eliminatoria=es_eliminatoria,
    )

    # Determinar MVP
    mvp_nom = ""
    mvp_equipo = ""
    if reporte.detalles_local.es_mvp_partido and reporte.detalles_local.mejor_jugador:
        mvp_nom = reporte.detalles_local.mejor_jugador
        mvp_equipo = nom_l
    elif reporte.detalles_visitante.es_mvp_partido and reporte.detalles_visitante.mejor_jugador:
        mvp_nom = reporte.detalles_visitante.mejor_jugador
        mvp_equipo = nom_v
    else:
        # Fallback al jugador con más goles o mejor valoración
        top_gols = sorted(reporte.jugadores, key=lambda x: (x.goles * 10 + x.asistencias * 5 + x.paradas * 3), reverse=True)
        if top_gols:
            mvp_nom = top_gols[0].nombre
            mvp_equipo = nom_l if (top_gols[0].equipo and top_gols[0].equipo.codigo.lower() == cod_loc) else nom_v
        else:
            mvp_nom = "El Colectivo"
            mvp_equipo = nom_l

    estadio_resuelto = resolver_estadio_partido(cab.estadio, cod_loc, nom_l)
    arbitro_limpio = limpiar_arbitro(cab.arbitro)
    ronda_limpia = formatear_nombre_ronda(ronda_slug)

    # Extraer datos del MVP y futbolistas destacados para enriquecer la crónica
    mvp_stat = next((j for j in reporte.jugadores if j.nombre.lower() == mvp_nom.lower()), None)
    contribuciones_mvp = []
    if mvp_stat and mvp_stat.goles:
        contribuciones_mvp.append(f"{mvp_stat.goles} gol{'es' if mvp_stat.goles != 1 else ''}")
    if mvp_stat and mvp_stat.asistencias:
        contribuciones_mvp.append(f"{mvp_stat.asistencias} asistencia{'s' if mvp_stat.asistencias != 1 else ''}")
    if mvp_stat and mvp_stat.paradas:
        contribuciones_mvp.append(f"{mvp_stat.paradas} parada{'s' if mvp_stat.paradas != 1 else ''}")
    if mvp_stat and getattr(mvp_stat, "pases_clave", 0) >= 2 and not mvp_stat.asistencias:
        contribuciones_mvp.append(f"{mvp_stat.pases_clave} pases clave")
    if mvp_stat and getattr(mvp_stat, "entradas_ganadas", 0) >= 3 and not mvp_stat.goles:
        contribuciones_mvp.append(f"{mvp_stat.entradas_ganadas} recuperaciones")

    asistentes_partido = [
        {"nombre": _limpiar_nombre(j.nombre), "asistencias": j.asistencias}
        for j in sorted(reporte.jugadores, key=lambda x: getattr(x, "asistencias", 0), reverse=True)
        if getattr(j, "asistencias", 0) > 0
    ]
    creadores_partido = [
        {"nombre": _limpiar_nombre(j.nombre), "pases_clave": j.pases_clave}
        for j in sorted(reporte.jugadores, key=lambda x: getattr(x, "pases_clave", 0), reverse=True)
        if getattr(j, "pases_clave", 0) >= 3
    ]
    recuperadores_partido = [
        {"nombre": _limpiar_nombre(j.nombre), "entradas": j.entradas_ganadas}
        for j in sorted(reporte.jugadores, key=lambda x: getattr(x, "entradas_ganadas", 0), reverse=True)
        if getattr(j, "entradas_ganadas", 0) >= 4
    ]
    jugadores_extra = {
        "asistentes": asistentes_partido,
        "creadores": creadores_partido,
        "recuperadores": recuperadores_partido,
        "mvp_resumen": ", ".join(contribuciones_mvp[:2]) if contribuciones_mvp else "",
    }

    # Generar Titular, Subtítulo y Crónica
    titular, subtitulo = generar_titular_y_subtitulo(
        drama=drama,
        local_nom=nom_l,
        vis_nom=nom_v,
        gl=gl,
        gv=gv,
        mvp_nom=mvp_nom,
        goleadores_l=reporte.detalles_local.goleadores,
        goleadores_v=reporte.detalles_visitante.goleadores,
        expulsados=expulsados,
        estadio=estadio_resuelto,
        ronda_limpia=ronda_limpia
    )

    cronica = redactar_cronica_tres_actos(
        drama=drama,
        local_nom=nom_l,
        vis_nom=nom_v,
        gl=gl,
        gv=gv,
        estadio=estadio_resuelto,
        tac_l=cab.tactica_local,
        tac_v=cab.tactica_visitante,
        pos_l=est_l.posesion or 50,
        pos_v=est_v.posesion or 50,
        tiros_l=est_l.disparos,
        tiros_v=est_v.disparos,
        puerta_l=est_l.puerta,
        puerta_v=est_v.puerta,
        faltas_l=est_l.faltas,
        faltas_v=est_v.faltas,
        mvp_nom=mvp_nom,
        goleadores_detallados=goles_detallados,
        expulsados=expulsados,
        lesionados=lesionados,
        desc_l=desc_l,
        desc_v=desc_v,
        ocasiones_l=est_l.ocasiones,
        ocasiones_v=est_v.ocasiones,
        corners_l=est_l.corners,
        corners_v=est_v.corners,
        arbitro=arbitro_limpio,
        ronda_limpia=ronda_limpia,
        jugadores_extra=jugadores_extra,
    )

    ruedas_prensa = simular_ruedas_de_prensa(
        drama=drama,
        local_nom=nom_l,
        vis_nom=nom_v,
        entrenador_l=cab.entrenador_local,
        entrenador_v=cab.entrenador_visitante,
        gl=gl,
        gv=gv,
        mvp_nom=mvp_nom,
        expulsados=expulsados
    )

    mvp_equipo_id = cod_loc if mvp_equipo == nom_l else cod_vis
    mvp_datos = {
        "nombre": mvp_nom,
        "nombre_clean": _limpiar_nombre(mvp_nom),
        "foto": foto_jugador(mvp_nom),
        "equipo": mvp_equipo,
        "equipo_id": mvp_equipo_id,
        "escudo": f"/static/escudos/{mvp_equipo_id}.png",
        "posicion": mvp_stat.posicion if mvp_stat else "MF",
        "goles": mvp_stat.goles if mvp_stat else 0,
        "asistencias": mvp_stat.asistencias if mvp_stat else 0,
        "paradas": mvp_stat.paradas if mvp_stat else 0,
        "resumen": jugadores_extra.get("mvp_resumen", ""),
        "valoracion_texto": (
            "Firmó " + ", ".join(contribuciones_mvp) + " y lideró el juego de su equipo."
            if contribuciones_mvp else "Fue designado mejor futbolista del encuentro por su regularidad sobre el césped."
        )
    }

    # Datos de incidencia disciplinaria (expulsión)
    villano_datos = None
    if expulsados:
        villano_nom = expulsados[0]
        villano_datos = {
            "nombre": villano_nom,
            "nombre_clean": _limpiar_nombre(villano_nom),
            "foto": foto_jugador(villano_nom),
            "motivo": "Expulsión (Tarjeta Roja)",
            "descripcion": "Su salida dejó a su equipo en inferioridad numérica y obligó a reajustar el dibujo táctico."
        }

    # Momentos clave (Timeline sintetizado)
    momentos_clave = []
    for ev in reporte.eventos:
        es_gol = ev.tipo in (TipoEvento.GOL.value, TipoEvento.AUTOGOL.value)
        if es_gol or ev.tipo in (TipoEvento.ROJA.value, TipoEvento.PENALTI.value) or (ev.tipo == TipoEvento.PARADA.value and len(momentos_clave) < 4):
            eq_code = (ev.equipo.codigo or "").lower() if ev.equipo else ""
            if ev.tipo == TipoEvento.AUTOGOL.value:
                autogol = next(
                    (
                        gol for gol in goles_detallados
                        if (
                            gol.get("autogol")
                            and abs(gol["minuto"] - ev.minuto) <= 1
                            and _limpiar_nombre(ev.jugador or "").lower()
                            == _limpiar_nombre(gol.get("jugador", "")).lower()
                        )
                    ),
                    None,
                )
                if not autogol:
                    continue
                eq_code = cod_loc if autogol["equipo"] == "local" else cod_vis
            nom_eq = nom_l if eq_code == cod_loc else nom_v
            icon = "⚽" if es_gol else ("🟥" if ev.tipo == TipoEvento.ROJA.value else ("🧤" if ev.tipo == TipoEvento.PARADA.value else "📢"))
            momentos_clave.append({
                "minuto": ev.minuto,
                "icono": icon,
                "titulo": f"{icon} Minuto {ev.minuto}' • {nom_eq}",
                "descripcion": ev.descripcion or f"Acción destacada de {_limpiar_nombre(ev.jugador or '')}"
            })
            if len(momentos_clave) >= 5:
                break

    if es_penaltis:
        momentos_clave.append({
            "minuto": 120,
            "icono": "🎯",
            "titulo": f"🎯 Tanda de Penaltis ({pen_l} - {pen_v})",
            "descripcion": f"{clasificado_nom} sella su clasificación tras una tanda agónica desde los once metros."
        })
    elif es_prorroga:
        momentos_clave.append({
            "minuto": 90,
            "icono": "⏱️",
            "titulo": "⏱️ Final de los 90' reglamentarios",
            "descripcion": f"Tablas en el marcador ({gl}-{gv}). El choque se marcha a la prórroga de 30 minutos."
        })

    ficha_tecnica = generar_ficha_tecnica(
        reporte=reporte,
        local_nom=nom_l,
        vis_nom=nom_v,
        cod_l=cod_loc,
        cod_v=cod_vis,
        estadio=estadio_resuelto,
        arbitro=arbitro_limpio,
        goles_detallados=goles_detallados,
        expulsados=expulsados,
        lesionados=lesionados
    )

    calificaciones = calcular_calificaciones_partido(
        reporte=reporte,
        cod_loc=cod_loc,
        cod_vis=cod_vis,
        nom_l=nom_l,
        nom_v=nom_v,
        escudo_l=escudo_l,
        escudo_v=escudo_v,
        gl=gl,
        gv=gv,
        mvp_nom=mvp_nom
    )

    fotoperiodismo = generar_fotoperiodismo_portada(
        drama=drama,
        local_nom=nom_l,
        vis_nom=nom_v,
        cod_l=cod_loc,
        cod_v=cod_vis,
        gl=gl,
        gv=gv,
        estadio=estadio_resuelto,
        mvp_datos=mvp_datos,
        goleadores_l_raw=reporte.detalles_local.goleadores,
        goleadores_v_raw=reporte.detalles_visitante.goleadores,
        calificaciones=calificaciones
    )

    timeline, stats_comparativas = generar_timeline_y_stats_partido(
        reporte=reporte,
        cod_loc=cod_loc,
        cod_vis=cod_vis,
        nom_l=nom_l,
        nom_v=nom_v,
        escudo_l=escudo_l,
        escudo_v=escudo_v,
        gl=gl,
        gv=gv,
        es_prorroga=es_prorroga,
        es_penaltis=es_penaltis,
        pen_l=pen_l,
        pen_v=pen_v,
        clasificado_nom=clasificado_nom,
        estadio=estadio_resuelto
    )

    # Expected Goals (xG) y Veredicto de Justicia
    xg_datos = None
    try:
        from core.xg_service import generar_datos_xg_partido
        xg_raw = generar_datos_xg_partido(reporte, equipos_liga, cronica_data={"drama": drama, "titular": titular})
        if xg_raw:
            xgl = float(xg_raw.get("xg_total_local", 0.0))
            xgv = float(xg_raw.get("xg_total_visitante", 0.0))
            tot_xg = xgl + xgv
            pct_l = round((xgl / tot_xg) * 100, 1) if tot_xg > 0 else 50.0
            pct_v = round(100.0 - pct_l, 1)

            veredicto_txt = xg_raw.get("veredicto", "")
            ver_low = veredicto_txt.lower()
            if "efectividad" in ver_low or "rentabiliz" in ver_low or "castigando" in ver_low:
                badge_justicia = "Efectividad Letal"
                badge_color = "badge-amber"
            elif "merecid" in ver_low or "inapelable" in ver_low:
                badge_justicia = "Victoria Justa"
                badge_color = "badge-emerald"
            elif "asedio" in ver_low or "agridulce" in ver_low or "mayor premio" in ver_low or "perdon" in ver_low:
                badge_justicia = "Asedio sin Premio"
                badge_color = "badge-rose"
            elif "equitativo" in ver_low or "parejas" in ver_low or "igualada" in ver_low:
                badge_justicia = "Empate Equitativo"
                badge_color = "badge-slate"
            else:
                badge_justicia = "Equilibrio Táctico"
                badge_color = "badge-blue"

            xg_datos = {
                "xg_total_local": xgl,
                "xg_total_visitante": xgv,
                "diff_local": round(float(xg_raw.get("diff_local", 0.0)), 2),
                "diff_visitante": round(float(xg_raw.get("diff_visitante", 0.0)), 2),
                "grandes_ocasiones_local": int(xg_raw.get("grandes_ocasiones_local", 0)),
                "grandes_ocasiones_visitante": int(xg_raw.get("grandes_ocasiones_visitante", 0)),
                "falladas_local": int(xg_raw.get("falladas_local", 0)),
                "falladas_visitante": int(xg_raw.get("falladas_visitante", 0)),
                "xg_per_shot_local": round(float(xg_raw.get("xg_per_shot_local", 0.0)), 2),
                "xg_per_shot_visitante": round(float(xg_raw.get("xg_per_shot_visitante", 0.0)), 2),
                "pct_local": pct_l,
                "pct_visitante": pct_v,
                "veredicto": veredicto_txt,
                "badge_justicia": badge_justicia,
                "badge_color": badge_color,
                "total_tiros_local": int(xg_raw.get("total_tiros_local", 0)),
                "total_tiros_visitante": int(xg_raw.get("total_tiros_visitante", 0)),
                "tiros": xg_raw.get("tiros", []),
            }
    except Exception as e:
        print(f"Error generando xG para {ruta.name}: {e}")

    return {
        "status": "ok",
        "archivo_slug": ruta.stem,
        "competicion": competicion_slug,
        "ronda": ronda_slug,
        "ronda_limpia": ronda_limpia,
        "ronda_etiqueta": ronda_limpia,
        "estadio": estadio_resuelto,
        "arbitro": arbitro_limpio,
        "ficha_tecnica": ficha_tecnica,
        "timeline": timeline,
        "stats_comparativas": stats_comparativas,
        "xg": xg_datos,
        "local": {
            "id": cod_loc,
            "nombre": nom_l,
            "escudo": escudo_l,
            "color": color_l,
            "goles": gl,
            "descanso": desc_l,
            "tactica": cab.tactica_local,
            "entrenador": cab.entrenador_local,
            "posesion": est_l.posesion or 50,
            "ocasiones": est_l.ocasiones,
            "tiros": est_l.disparos,
            "puerta": est_l.puerta,
            "faltas": est_l.faltas,
            "corners": est_l.corners,
            "goleadores": reporte.detalles_local.goleadores,
        },
        "visitante": {
            "id": cod_vis,
            "nombre": nom_v,
            "escudo": escudo_v,
            "color": color_v,
            "goles": gv,
            "descanso": desc_v,
            "tactica": cab.tactica_visitante,
            "entrenador": cab.entrenador_visitante,
            "posesion": est_v.posesion or 50,
            "ocasiones": est_v.ocasiones,
            "tiros": est_v.disparos,
            "puerta": est_v.puerta,
            "faltas": est_v.faltas,
            "corners": est_v.corners,
            "goleadores": reporte.detalles_visitante.goleadores,
        },
        "drama": drama,
        "titular": titular,
        "subtitulo": subtitulo,
        "cronica": cronica,
        "ruedas_prensa": ruedas_prensa,
        "mvp": mvp_datos,
        "villano": villano_datos,
        "momentos_clave": momentos_clave,
        "calificaciones": calificaciones,
        "fotoperiodismo": fotoperiodismo,
        "es_prorroga": es_prorroga,
        "es_penaltis": es_penaltis,
        "penaltis_l": pen_l,
        "penaltis_v": pen_v,
        "resolucion_tag": resolucion_tag,
        "clasificado_nom": clasificado_nom,
        "clasificado_id": clasificado_id,
        "eliminado_nom": eliminado_nom,
        "eliminado_id": eliminado_id,
        "es_eliminatoria": es_eliminatoria,
    }



def generar_cuadro_copa(comp_slug: str, ronda_slug: str, cfg: dict = None) -> dict | None:
    """
    Genera el Cuadro del Torneo y Estado de las Eliminatorias (Bracket de Copa)
    para torneos eliminatorios (Copa del Rey, Supercopa, Copa Regional, etc.).
    """
    if not cfg:
        norm_slug = normalizar_competicion_slug(comp_slug)
        cfg = CONFIG_COMPETICIONES.get(norm_slug, {})
    if not cfg or (cfg.get("es_liga") and "rondas_orden" not in cfg):
        return None

    rondas_orden = cfg.get("rondas_orden", ["Octavos", "Cuartos", "Semifinales", "Final"])
    parser = ParserReporte(equipos_liga)
    rondas_data = []
    supervivientes = []
    campeon = None

    for r_nom in rondas_orden:
        p_ronda = _localizar_carpeta_ronda(cfg.get("carpetas", []), r_nom)

        partidos_ronda = []
        if p_ronda and p_ronda.exists():
            for p_file in sorted(p_ronda.glob("*_*.txt")):
                try:
                    rep = parser.parsear(p_file)
                    txt = p_file.read_text(encoding="utf-8", errors="ignore")

                    c_loc = (rep.cabecera.local.codigo or "").lower() if rep.cabecera.local else p_file.stem.split("_")[0].lower()
                    c_vis = (rep.cabecera.visitante.codigo or "").lower() if rep.cabecera.visitante else p_file.stem.split("_")[1].lower()

                    info_l = equipos_liga.get(c_loc, {})
                    info_v = equipos_liga.get(c_vis, {})
                    n_loc = info_l.get("nombre") or (rep.cabecera.local.nombre if rep.cabecera.local else traducir_equipos(c_loc))
                    n_vis = info_v.get("nombre") or (rep.cabecera.visitante.nombre if rep.cabecera.visitante else traducir_equipos(c_vis))
                    esc_l = f"/static/escudos/{c_loc}.png"
                    esc_v = f"/static/escudos/{c_vis}.png"

                    gl = int(rep.estadisticas.goles_local)
                    gv = int(rep.estadisticas.goles_visitante)

                    # Detección de prórroga y penaltis
                    max_j_min = max([j.minutos for j in rep.jugadores] + [0])
                    has_aet = bool(re.search(r'\bAET\b', txt, re.IGNORECASE))
                    eventos_extra = [ev for ev in rep.eventos if ev.minuto > 98]
                    es_penaltis = ("TANDA DE" in txt) or ("tanda de penaltis" in txt.lower()) or ("win on penalties" in txt.lower())
                    es_prorroga = es_penaltis or has_aet or max_j_min >= 115 or len(eventos_extra) > 0

                    pen_l = 0
                    pen_v = 0
                    ganador_pen = None
                    if es_penaltis:
                        m_g = re.search(r'(\w[\w\s]+?)\s+(?:gana la tanda de penaltis|es el ganador|win on penalties)', txt, re.IGNORECASE)
                        if m_g:
                            cand_g = m_g.group(1).strip()
                            ganador_pen = "visitante" if (n_vis.lower() in cand_g.lower() or c_vis.lower() in cand_g.lower()) else "local"
                        tanteos = re.findall(r'(\b[\w\s]+?)\s+(\d+)\s*-\s*(\d+)\s+([\w\s]+?)\.\.\.', txt)
                        if tanteos:
                            pen_l = int(tanteos[-1][1])
                            pen_v = int(tanteos[-1][2])
                            if not ganador_pen:
                                ganador_pen = "local" if pen_l > pen_v else "visitante"

                    if es_penaltis:
                        clasif_id = c_vis if ganador_pen == "visitante" else c_loc
                        clasif_nom = n_vis if ganador_pen == "visitante" else n_loc
                        clasif_esc = esc_v if ganador_pen == "visitante" else esc_l
                        elim_id = c_loc if ganador_pen == "visitante" else c_vis
                        elim_nom = n_loc if ganador_pen == "visitante" else n_vis
                        res_tag = f"Penaltis ({pen_l}-{pen_v})"
                    elif gl > gv:
                        clasif_id, clasif_nom, clasif_esc = c_loc, n_loc, esc_l
                        elim_id, elim_nom = c_vis, n_vis
                        res_tag = "Prórroga" if es_prorroga else ""
                    elif gv > gl:
                        clasif_id, clasif_nom, clasif_esc = c_vis, n_vis, esc_v
                        elim_id, elim_nom = c_loc, n_loc
                        res_tag = "Prórroga" if es_prorroga else ""
                    else:
                        clasif_id, clasif_nom, clasif_esc = c_loc, n_loc, esc_l
                        elim_id, elim_nom = c_vis, n_vis
                        res_tag = "Empate"

                    marcador_full = f"{gl} - {gv}"
                    if res_tag:
                        marcador_full += f" ({res_tag})"

                    partido_dict = {
                        "slug": p_file.stem,
                        "local_id": c_loc,
                        "local_nom": n_loc,
                        "local_escudo": esc_l,
                        "goles_l": gl,
                        "vis_id": c_vis,
                        "vis_nom": n_vis,
                        "vis_escudo": esc_v,
                        "goles_v": gv,
                        "marcador": f"{gl}-{gv}",
                        "marcador_full": marcador_full,
                        "es_prorroga": es_prorroga,
                        "es_penaltis": es_penaltis,
                        "pen_l": pen_l,
                        "pen_v": pen_v,
                        "res_tag": res_tag,
                        "clasificado_id": clasif_id,
                        "clasificado_nom": clasif_nom,
                        "clasificado_escudo": clasif_esc,
                        "eliminado_id": elim_id,
                        "eliminado_nom": elim_nom,
                    }
                    partidos_ronda.append(partido_dict)

                    if "final" in r_nom.lower() and (gl != gv or (es_penaltis and ganador_pen)):
                        campeon = {
                            "id": clasif_id,
                            "nombre": clasif_nom,
                            "escudo": clasif_esc,
                            "subcampeon": elim_nom,
                            "marcador": marcador_full,
                        }
                except Exception as e:
                    print(f"Error procesando partido de cuadro {p_file.name}: {e}")

        es_act = (r_nom.lower() == ronda_slug.lower())
        if es_act and partidos_ronda:
            for p in partidos_ronda:
                supervivientes.append({
                    "id": p["clasificado_id"],
                    "nombre": p["clasificado_nom"],
                    "escudo": p["clasificado_escudo"],
                    "rival": p["eliminado_nom"],
                    "marcador": p["marcador"],
                    "tag": p["res_tag"],
                    "partido_slug": p["slug"],
                })

        rondas_data.append({
            "nombre": formatear_nombre_ronda(r_nom),
            "slug": r_nom,
            "es_actual": es_act,
            "disponible": len(partidos_ronda) > 0,
            "total_partidos": len(partidos_ronda),
            "partidos": partidos_ronda,
        })

    # Siguiente fase
    idx_act = next((i for i, r in enumerate(rondas_orden) if r.lower() == ronda_slug.lower()), -1)
    siguiente_ronda_nom = formatear_nombre_ronda(rondas_orden[idx_act + 1]) if (idx_act != -1 and idx_act < len(rondas_orden) - 1) else None

    # Títulos y subtítulos editoriales
    ronda_limpia = formatear_nombre_ronda(ronda_slug)
    if campeon:
        titular_ed = f"¡{campeon['nombre']} toca el cielo y se corona Campeón de la {cfg['nombre']}!"
        subtitulo_ed = f"Tras una batalla memorable resuelta por {campeon['marcador']} ante {campeon['subcampeon']}, el trofeo viaja a sus vitrinas."
        supervivientes_titulo = "Cuadro de Honor y Gran Campeón"
    elif siguiente_ronda_nom:
        titular_ed = f"{len(supervivientes)} escuadras sellan su billete hacia {siguiente_ronda_nom}"
        subtitulo_ed = f"La emoción de las eliminatorias a partido único deja duelos para el recuerdo y aspirantes que ya sueñan con el título."
        supervivientes_titulo = f"Clasificados para {siguiente_ronda_nom}"
    else:
        titular_ed = f"Estado de las Eliminatorias en {ronda_limpia}"
        subtitulo_ed = "El camino implacable hacia la gloria copera de la Visual ESMS."
        supervivientes_titulo = "Supervivientes del Torneo"

    return {
        "competicion": cfg["slug"],
        "competicion_nombre": cfg["nombre"],
        "icono": cfg.get("icono", "fa-crown"),
        "color": cfg.get("color", "#d97706"),
        "ronda_actual": ronda_slug,
        "ronda_actual_limpia": ronda_limpia,
        "rondas": rondas_data,
        "supervivientes": supervivientes,
        "total_supervivientes": len(supervivientes),
        "supervivientes_titulo": supervivientes_titulo,
        "siguiente_ronda": siguiente_ronda_nom,
        "campeon": campeon,
        "titular_editorial": titular_ed,
        "subtitulo_editorial": subtitulo_ed,
    }


def generar_tabla_clasificacion_jornada(comp_slug: str, ronda_slug: str, cfg: dict = None) -> dict | None:
    """
    Genera el widget editorial 'Así queda la Tabla tras la Jornada',
    calculando la clasificación acumulada, los movimientos (▲/▼/=),
    las zonas clave (Champions, Europa, Ascenso, Descenso) y destacados.
    """
    if not cfg:
        cfg = CONFIG_COMPETICIONES.get(comp_slug.lower())
    if not cfg or not cfg.get("es_liga"):
        return None
    
    ronda_upper = ronda_slug.upper()
    if not ronda_upper.startswith("J") or not ronda_upper[1:].isdigit():
        return None
    
    num_j = int(ronda_upper[1:])
    es_federacion = comp_slug.lower() == "federacion"
    div = 0 if es_federacion else (1 if "primera" in comp_slug.lower() else (2 if "segunda" in comp_slug.lower() else 1))
    base_dirs = cfg.get("carpetas", [f"competiciones/{comp_slug}"])
    
    try:
        from core.league_service import calcular_clasificacion_desde_jornadas
        tabla_act = calcular_clasificacion_desde_jornadas(div, base_dirs, num_j)
        if not tabla_act:
            return None

        if es_federacion:
            tabla_act = [r for r in tabla_act if r["pj"] > 0]
            for puesto, fila in enumerate(tabla_act, 1):
                fila["puesto"] = puesto
        
        pos_prev = {}
        if num_j > 1:
            tabla_prev = calcular_clasificacion_desde_jornadas(div, base_dirs, num_j - 1)
            if es_federacion:
                tabla_prev = [r for r in tabla_prev if r["pj"] > 0]
                for puesto, fila in enumerate(tabla_prev, 1):
                    fila["puesto"] = puesto
            pos_prev = {r["id"]: r["puesto"] for r in tabla_prev}
        
        filas = []
        subidas = []
        bajadas = []
        
        for r in tabla_act:
            puesto = r["puesto"]
            p_ant = pos_prev.get(r["id"], puesto)
            dif = p_ant - puesto
            
            if dif > 0:
                mov_str = f"+{dif}"
                mov_icon = "▲"
                mov_class = "trend-up"
                subidas.append({"id": r["id"], "nombre": r["nombre"], "dif": dif, "escudo": r["escudo"], "pts": r["pts"], "puesto": puesto})
            elif dif < 0:
                mov_str = f"{dif}"
                mov_icon = "▼"
                mov_class = "trend-down"
                bajadas.append({"id": r["id"], "nombre": r["nombre"], "dif": abs(dif), "escudo": r["escudo"], "pts": r["pts"], "puesto": puesto})
            else:
                mov_str = "="
                mov_icon = "="
                mov_class = "trend-same"
            
            if es_federacion:
                if puesto <= 8:
                    z_class, z_tag, z_nom = "zone-fed-direct", "OCT", "Clasificación directa a octavos"
                elif puesto <= 24:
                    z_class, z_tag, z_nom = "zone-fed-previa", "PRE", "Ronda previa de acceso a octavos"
                else:
                    z_class, z_tag, z_nom = "zone-mid", "", ""
            elif div == 1:
                if puesto <= 4:
                    z_class, z_tag, z_nom = "zone-ucl", "UCL", "Champions League"
                elif puesto in (5, 6):
                    z_class, z_tag, z_nom = "zone-uel", "UEL", "Europa League"
                elif puesto == 7:
                    z_class, z_tag, z_nom = "zone-uecl", "UECL", "Conference League"
                elif puesto >= 14:
                    z_class, z_tag, z_nom = "zone-des", "DES", "Descenso"
                else:
                    z_class, z_tag, z_nom = "zone-mid", "", ""
            else:
                if puesto <= 2:
                    z_class, z_tag, z_nom = "zone-asc", "ASC", "Ascenso Directo"
                elif 3 <= puesto <= 6:
                    z_class, z_tag, z_nom = "zone-ply", "PLY", "Playoff de Ascenso"
                elif puesto >= 14:
                    z_class, z_tag, z_nom = "zone-des", "DES", "Descenso"
                else:
                    z_class, z_tag, z_nom = "zone-mid", "", ""
            
            filas.append({
                "puesto": puesto,
                "puesto_previo": p_ant,
                "dif_pos": dif,
                "mov_str": mov_str,
                "mov_icon": mov_icon,
                "mov_class": mov_class,
                "id": r["id"],
                "nombre": r["nombre"],
                "escudo": r.get("escudo", f"/static/escudos/{r['id']}.png"),
                "color": r.get("color", "#1e293b"),
                "pj": r["pj"],
                "pg": r["pg"],
                "pe": r["pe"],
                "pp": r["pp"],
                "gf": r["gf"],
                "gc": r["gc"],
                "dif": f"+{r['dif']}" if r["dif"] > 0 else str(r["dif"]),
                "pts": r["pts"],
                "racha": r.get("racha", []),
                "zona_class": z_class,
                "zona_tag": z_tag,
                "zona_nombre": z_nom
            })
            
        lider = filas[0]
        subidas.sort(key=lambda x: x["dif"], reverse=True)
        bajadas.sort(key=lambda x: x["dif"], reverse=True)
        
        mayor_subida = subidas[0] if subidas else None
        mayor_bajada = bajadas[0] if bajadas else None
        
        if mayor_subida and mayor_subida["dif"] >= 2:
            titular_editorial = (
                f"{mayor_subida['nombre']} sube {mayor_subida['dif']} puestos; "
                f"{lider['nombre']} se mantiene líder"
            )
        elif mayor_subida:
            titular_editorial = (
                f"{lider['nombre']} conserva el primer puesto; "
                f"{mayor_subida['nombre']} sube un puesto"
            )
        else:
            titular_editorial = f"{lider['nombre']} sigue al frente de la clasificación con {lider['pts']} puntos"
            
        descenso = [f for f in filas if f["zona_tag"] == "DES"]
        
        return {
            "competicion": comp_slug,
            "ronda": ronda_slug,
            "num_jornada": num_j,
            "division": div,
            "titular_editorial": titular_editorial,
            "lider": lider,
            "mayor_subida": mayor_subida,
            "mayor_bajada": mayor_bajada,
            "filas": filas,
            "descenso": descenso,
            "es_liga": True,
            "url_clasificacion_completa": f"/{comp_slug.lower()}",
        }
    except Exception as e:
        print(f"Error generando tabla clasificacion para prensa: {e}")
        return None


# Mapa opcional de rivalidades/derbis personalizados por par de códigos (vacío por defecto).
DERBIS_LFV: dict[frozenset[str], tuple[str, str]] = {}


def redactar_articulo_previa_partido(
    nom_l: str,
    cod_l: str,
    t_loc: dict,
    nom_v: str,
    cod_v: str,
    t_vis: dict,
    estadio: str,
    antecedente: dict | None,
    es_derbi: bool,
    nombre_derbi: str,
    comp_nombre: str,
    ronda_titulo: str,
    titular: str,
    subtitulo: str,
    es_copa: bool = False
) -> dict:
    """
    Redacta un reportaje periodístico de previa para un partido de la siguiente jornada o eliminatoria copera.
    Construye 3 actos narrativos (Encuadre, Radiografía estadística y Precedente/Claves).
    """
    pos_l = t_loc.get("puesto", 99)
    pts_l = t_loc.get("pts", 0)
    pos_v = t_vis.get("puesto", 99)
    pts_v = t_vis.get("pts", 0)

    gf_l = t_loc.get("gf", 0)
    gc_l = t_loc.get("gc", 0)
    gf_v = t_vis.get("gf", 0)
    gc_v = t_vis.get("gc", 0)

    casa_l = t_loc.get("casa", {})
    fuera_v = t_vis.get("fuera", {})

    pg_casa = casa_l.get("pg", 0)
    pj_casa = casa_l.get("pj", 1) or 1
    pg_fuera = fuera_v.get("pg", 0)
    pj_fuera = fuera_v.get("pj", 1) or 1

    dif_pts = abs(pts_l - pts_v)

    if es_copa:
        div_l = equipos_liga.get(cod_l, {}).get("division", 1)
        div_v = equipos_liga.get(cod_v, {}).get("division", 1)
        div_nom_l = "Primera División" if div_l == 1 else "Segunda División"
        div_nom_v = "Primera División" if div_v == 1 else "Segunda División"

        # Acto 1 Copero: Encuadre de Eliminatoria
        if es_derbi:
            subt1 = f"Pasión y máxima rivalidad: {nombre_derbi}"
            p1 = (
                f"El fútbol se detiene para vibrar con una nueva edición de {nombre_derbi} en el marco de la {comp_nombre}. "
                f"{nom_l} y {nom_v} se citan en {estadio} con el codiciado billete hacia {ronda_titulo} sobre la mesa. "
                f"En una eliminatoria del K.O. sin red de seguridad, la clasificación liguera ({pos_l}º frente a {pos_v}º) "
                f"queda en un segundo plano: la ambición copera, la tensión ambiental y el orgullo histórico dictarán sentencia."
            )
        elif div_l != div_v:
            fav = nom_l if div_l == 1 else nom_v
            asp = nom_v if div_l == 1 else nom_l
            subt1 = f"Duelo de contrastes en {estadio}: Ilusión frente a jerarquía"
            p1 = (
                f"La magia y el dramatismo del torneo del K.O. se desatan en {estadio} con motivo de {ronda_titulo} de la {comp_nombre}. "
                f"{nom_l} ({div_nom_l}) y {nom_v} ({div_nom_v}) miden sus fuerzas en un enfrentamiento a cara o cruz donde la lógica "
                f"no siempre tiene la última palabra. La ilusión inquebrantable de dar la campanada desafía al favoritismo en un choque sin tregua."
            )
        elif pos_l <= 4 and pos_v <= 4:
            subt1 = f"Choque de colosos en {estadio} con aroma a final anticipada"
            p1 = (
                f"Duelo estelar en la cumbre del torneo copero. {nom_l} ({pos_l}º en liga con {pts_l} puntos) y {nom_v} ({pos_v}º con {pts_v} puntos) "
                f"cruzan sus caminos en {estadio} en un pulso de altísima tensión. Dos escuadras de primer orden que no se guardarán nada "
                f"en busca de certificar su presencia en la siguiente fase de la {comp_nombre}."
            )
        else:
            subt1 = f"Batalla a vida o muerte por seguir vivos en la {comp_nombre}"
            p1 = (
                f"{nom_l} y {nom_v} se ven las caras sobre el césped de {estadio} en un cruce determinante de {ronda_titulo}. "
                f"Con la gloria copera como único objetivo y sin margen para la especulación, ambos bloques buscarán imponer su pegada "
                f"y controlar las áreas para sellar su pase de ronda."
            )

        # Acto 2 Copero: Radiografía Numérica
        subt2 = "La radiografía numérica: solidez y balance competitivo"
        p2 = (
            f"Los números acumulados de la temporada reflejan la paridad del duelo. {nom_l} buscará ampararse en el empuje de su afición en {estadio}, "
            f"donde acumula {pg_casa} triunfos ante su público y {gf_l} tantos anotados. Enfrente, {nom_v} se encomienda a su disciplina táctica "
            f"({pg_fuera} victorias como visitante) para capear la presión inicial, sabiendo que en la competición copera cualquier despiste defensivo se paga con la eliminación."
        )

        # Acto 3 Copero: El Veredicto del K.O.
        subt3 = "El veredicto del K.O.: nervios de acero y eficacia"
        if antecedente:
            det = antecedente.get("detalle", "")
            p3 = (
                f"El precedente liguero añade pimienta extra a la previa: en aquel cruce ({det}), saltaron chispas tácticas que ambos técnicos tienen muy presentes. "
                f"Sin embargo, en la Copa el cronómetro corre a otro ritmo: la capacidad para sobreponerse al primer golpe, la eficacia a balón parado y la "
                f"templanza psicológica si asoma la prórroga o la tanda de penaltis serán las claves que desequilibren la balanza."
            )
        else:
            p3 = (
                f"Al tratarse de su primer cara a cara de la temporada, la lectura táctica de los compases iniciales resultará fundamental. "
                f"En el torneo del K.O. no hay premio al consuelo ni reparto de puntos: la templanza en las áreas y el acierto de los hombres decisivos "
                f"abrirán las puertas de la gloria hacia la siguiente estación copera."
            )
    else:
        # Acto 1: Encuadre periodístico y aspiraciones
        if es_derbi:
            subt1 = f"Pasión y máxima rivalidad: {nombre_derbi}"
            p1 = (
                f"El fútbol se detiene para vibrar con una nueva edición de {nombre_derbi}. {nom_l} y {nom_v} "
                f"se citan en {estadio} en un enfrentamiento donde la clasificación ({pos_l}º frente a {pos_v}º) "
                f"queda en un segundo plano ante el honor y la historia compartida. Con {pts_l} puntos para los anfitriones "
                f"y {pts_v} en el casillero visitante, el desenlace del duelo marcará la pauta anímica del campeonato."
            )
        elif pos_l == 1 or pos_v == 1:
            lider = nom_l if pos_l == 1 else nom_v
            perseguidor = nom_v if pos_l == 1 else nom_l
            subt1 = f"Examen al líder sobre el césped de {estadio}"
            p1 = (
                f"La {ronda_titulo} pone a prueba la solidez del líder. {nom_l} ({pos_l}º clasificado con {pts_l} puntos) "
                f"recibe a {nom_v} ({pos_v}º con {pts_v} puntos) sobre el tapete de {estadio}. "
                f"El cuadro anfitrión no tiene margen de relajación ante un adversario ordenado y ambicioso "
                f"que viaja con la clara intención de dar la campanada y reabrir la lucha por la corona."
            )
        elif pos_l <= 4 and pos_v <= 6:
            subt1 = f"Duelo directo con billete continental en juego"
            p1 = (
                f"Cita de altos vuelos en {estadio}. Se ven las caras dos contendientes directos por las plazas nobles: "
                f"{nom_l} ({pos_l}º, {pts_l} puntos) y {nom_v} ({pos_v}º, {pts_v} puntos), separados por apenas "
                f"{dif_pts} puntos en la tabla. Sumar de a tres supone asestar un golpe de autoridad estratégico "
                f"y consolidar su candidatura a las competiciones europeas."
            )
        elif pos_l >= 12 and pos_v >= 12:
            subt1 = f"Urgencias y máxima presión por la permanencia"
            p1 = (
                f"Partido de los catalogados como 'de seis puntos' en {estadio}. {nom_l} ({pos_l}º, {pts_l} pts) "
                f"y {nom_v} ({pos_v}º, {pts_v} pts) libran una batalla a pecho descubierto por alejarse del abismo. "
                f"La necesidad de puntuar y la tensión ambiental anticipan un duelo de enorme desgaste físico y rigor defensivo."
            )
        else:
            subt1 = f"Duelo de estilos y aspiraciones en {estadio}"
            p1 = (
                f"{nom_l} ({pos_l}º clasificado con {pts_l} puntos) y {nom_v} ({pos_v}º con {pts_v} unidades) "
                f"miden sus fuerzas en {estadio} con objetivos compartidos: consolidar su regularidad en el campeonato "
                f"y escalar posiciones hacia la primera mitad de la tabla clasificatoria."
            )

        # Acto 2: Radiografía estadística y solidez
        subt2 = "La radiografía numérica: fortaleza en casa frente a disciplina viajera"
        p2 = (
            f"Los datos de la temporada retratan la paridad del choque. {nom_l} ha convertido su feudo en un fortín "
            f"sumando {pg_casa} victorias en {pj_casa} compromisos ante su público, con un balance anotador acumulado de "
            f"{gf_l} tantos a favor y {gc_l} en contra. Por su parte, {nom_v} destaca por su rigor en las salidas "
            f"({pg_fuera} triunfos a domicilio en {pj_fuera} desplazamientos) y un cómputo global de {gf_v} dianas "
            f"anotadas frente a {gc_v} recibidas, lo que obligará a ambos técnicos a plantear un duelo con máxima concentración en las áreas."
        )

        # Acto 3: El antecedente y la clave táctica
        subt3 = "Cuentas pendientes y factores determinantes"
        if antecedente:
            det = antecedente.get("detalle", "")
            p3 = (
                f"El antecedente de la primera vuelta añade un componente extra de emoción a la previa: en aquel choque "
                f"({det}), la balanza dejó lecciones tácticas que ambos vestuarios tienen presentes. "
                f"El control de la medular, la eficacia en el balón parado y no conceder transiciones rápidas serán los "
                f"factores que decanten la balanza hacia uno u otro lado."
            )
        else:
            p3 = (
                f"Al tratarse del primer enfrentamiento del curso entre ambos equipos, el factor sorpresa y la lectura inicial "
                f"de las pizarras dictarán sentencia. La escuadra que consiga adueñarse de la posesión y minimice los fallos "
                f"no forzados tendrá una ventaja decisiva para amarrar la victoria."
            )

    estadio_limpio = estadio.split("(")[0].replace("Estadio Municipal", "").replace("Estadio de", "").replace("Campos de Sport de", "").strip()
    firma = f"{estadio_limpio.upper()} — Previa Oficial Visual ESMS • Redacción Deportes"

    return {
        "titular": titular,
        "subtitulo": subtitulo,
        "ladillo1": subt1,
        "parrafo1": p1,
        "ladillo2": subt2,
        "parrafo2": p2,
        "ladillo3": subt3,
        "parrafo3": p3,
        "firma": firma,
        "stats_comparativa": {
            "local": {
                "puesto": pos_l,
                "pts": pts_l,
                "pj": t_loc.get("pj", 0),
                "pg": t_loc.get("pg", 0),
                "pe": t_loc.get("pe", 0),
                "pp": t_loc.get("pp", 0),
                "gf": gf_l,
                "gc": gc_l,
                "dif": t_loc.get("dif", 0),
                "casa_resumen": f"{pg_casa}V - {casa_l.get('pe', 0)}E - {casa_l.get('pp', 0)}D en casa",
            },
            "visitante": {
                "puesto": pos_v,
                "pts": pts_v,
                "pj": t_vis.get("pj", 0),
                "pg": t_vis.get("pg", 0),
                "pe": t_vis.get("pe", 0),
                "pp": t_vis.get("pp", 0),
                "gf": gf_v,
                "gc": gc_v,
                "dif": t_vis.get("dif", 0),
                "fuera_resumen": f"{pg_fuera}V - {fuera_v.get('pe', 0)}E - {fuera_v.get('pp', 0)}D fuera",
            }
        }
    }


def generar_previa_siguiente_jornada(comp_slug: str, ronda_slug: str, tabla_actual: dict = None, cfg: dict = None) -> dict | None:
    """
    Genera el informe editorial previo para la siguiente fecha o eliminatoria:
    - Ligas (Primera y Segunda): ej. J20 tras disputarse la J19.
    - Copas (Copa del Rey, Copa Regional, Copa Federación, Supercopa): ej. Cuartos tras Octavos o Semifinales tras Cuartos.
    Incluye:
      - Partido de la Fecha (Duelo Estelar) con cálculo algorítmico de trascendencia.
      - Cartelera completa de enfrentamientos con estadios y antecedentes.
      - 3 Claves Periodísticas adaptadas a la competición (Liderato/Permanencia en Liga o Gloria del K.O./Campanada en Copa).
      - Enlaces para simulación directa en el simulador táctico y calendario oficial.
    """
    comp_slug = normalizar_competicion_slug(comp_slug)
    if not cfg:
        cfg = CONFIG_COMPETICIONES.get(comp_slug, {})
    if not cfg:
        return None

    es_copa = not cfg.get("es_liga", True) or comp_slug in ("rey", "regional", "supercopa")
    ronda_siguiente_slug = None
    ronda_siguiente_titulo = None
    num_sig = None

    if comp_slug in ("primera", "segunda"):
        es_copa = False
        ronda_upper = (ronda_slug or "").upper()
        if not ronda_upper.startswith("J") or not ronda_upper[1:].isdigit():
            return None
        num_j = int(ronda_upper[1:])
        num_sig = num_j + 1
        if num_sig > 30:
            return None
        ronda_siguiente_slug = f"J{num_sig}"
        ronda_siguiente_titulo = f"Jornada {num_sig}"

    elif comp_slug == "federacion":
        r_up = (ronda_slug or "").upper()
        if r_up.startswith("J") and r_up[1:].isdigit():
            num_j = int(r_up[1:])
            if num_j < 8:
                num_sig = num_j + 1
                ronda_siguiente_slug = f"J{num_sig}"
                ronda_siguiente_titulo = f"Jornada {num_sig}"
                es_copa = False
            elif num_j == 8:
                ronda_siguiente_slug = "Previa"
                ronda_siguiente_titulo = "Ronda Previa (Playoffs)"
                es_copa = True
            else:
                return None
        else:
            es_copa = True
            r_low = (ronda_slug or "").lower()
            if r_low in ("previa",):
                ronda_siguiente_slug = "Octavos-Ida"
                ronda_siguiente_titulo = "Octavos de Final (Ida)"
            elif r_low in ("octavos", "octavos-ida"):
                ronda_siguiente_slug = "Octavos-Vuelta"
                ronda_siguiente_titulo = "Octavos de Final (Vuelta)"
            elif r_low in ("octavos-vuelta",):
                ronda_siguiente_slug = "Cuartos-Ida"
                ronda_siguiente_titulo = "Cuartos de Final (Ida)"
            elif r_low in ("cuartos", "cuartos-ida"):
                ronda_siguiente_slug = "Cuartos-Vuelta"
                ronda_siguiente_titulo = "Cuartos de Final (Vuelta)"
            elif r_low in ("cuartos-vuelta",):
                ronda_siguiente_slug = "Semifinales-Ida"
                ronda_siguiente_titulo = "Semifinales (Ida)"
            elif r_low in ("semifinales", "semifinales-ida"):
                ronda_siguiente_slug = "Semifinales-Vuelta"
                ronda_siguiente_titulo = "Semifinales (Vuelta)"
            elif r_low in ("semifinales-vuelta",):
                ronda_siguiente_slug = "Final"
                ronda_siguiente_titulo = "Gran Final"
            else:
                return None

    else:
        # Copas por eliminatorias (Rey, Regional, Supercopa)
        es_copa = True
        rondas_orden = cfg.get("rondas_orden") or ["Octavos", "Cuartos", "Semifinales", "Final"]
        r_limpia = (ronda_slug or "").split("-")[0].capitalize()
        idx = next((i for i, r in enumerate(rondas_orden) if r.lower() == r_limpia.lower()), -1)
        if idx != -1 and idx < len(rondas_orden) - 1:
            sig_nom = rondas_orden[idx + 1]
            ronda_siguiente_slug = sig_nom
            if sig_nom in ("Dieciseisavos", "Octavos", "Cuartos"):
                ronda_siguiente_titulo = f"{sig_nom} de Final"
            elif sig_nom == "Final":
                ronda_siguiente_titulo = "Gran Final"
            else:
                ronda_siguiente_titulo = sig_nom
        else:
            return None

    es_primera = "primera" in comp_slug.lower()
    es_segunda = "segunda" in comp_slug.lower()
    div = 1 if es_primera else (2 if es_segunda else 1)
    default_dirs = ["competiciones/Primera", "competiciones/Liga"] if es_primera else (["competiciones/Segunda", "competiciones/Liga"] if es_segunda else [f"competiciones/{comp_slug}"])
    base_dirs = cfg.get("carpetas") or default_dirs

    ronda_carpeta_sig, tramo_sig = _desglosar_ronda_prensa(comp_slug, ronda_siguiente_slug)
    dir_sig = _localizar_carpeta_ronda(base_dirs, ronda_carpeta_sig)

    try:
        pr = ParserRonda(equipos_liga)
        ronda_sig = pr.parsear(dir_sig) if dir_sig and dir_sig.exists() else None
        partidos_raw = list(ronda_sig.partidos) if (ronda_sig and ronda_sig.partidos) else []

        # Fallback para Copa Federación si no existieran partidos parseados
        if not partidos_raw and comp_slug == "federacion" and ronda_carpeta_sig.lower() == "semifinales":
            cruces_semi = [("ala", "val"), ("bet", "atm")]
            if tramo_sig == "vuelta":
                cruces_semi = [("val", "ala"), ("atm", "bet")]
            class _DummyClub:
                def __init__(self, c):
                    self.codigo = c
                    self.nombre = equipos_liga.get(c, {}).get("nombre", c)
            class _DummyMatch:
                def __init__(self, c1, c2):
                    self.local = _DummyClub(c1)
                    self.visitante = _DummyClub(c2)
            partidos_raw = [_DummyMatch(c1, c2) for c1, c2 in cruces_semi]

        if not partidos_raw:
            return None

        # Si es vuelta en Copa Federación y los partidos vienen de la ida, invertimos sede
        if tramo_sig == "vuelta" and len(partidos_raw) >= 2:
            class _InvertedMatch:
                def __init__(self, m):
                    self.local = m.visitante
                    self.visitante = m.local
            archivos_vuelta = [f for f in dir_sig.glob("*.txt") if "_" in f.stem and f.stem.lower() != ronda_carpeta_sig.lower()] if dir_sig else []
            if len(archivos_vuelta) <= len(partidos_raw):
                partidos_raw = [_InvertedMatch(m) for m in partidos_raw]

        from core.league_service import calcular_clasificacion_desde_jornadas
        if not es_copa:
            tabla = calcular_clasificacion_desde_jornadas(div, base_dirs, num_j)
            if not tabla:
                return None
            stats = {t["id"]: t for t in tabla}
        else:
            ultima_j = 19
            try:
                for j in range(1, 31):
                    d1 = season_path(f"competiciones/Primera/J{j}")
                    if d1.exists() and any(f.suffix == ".txt" and f.stem != f"J{j}" for f in d1.glob("*.txt")):
                        ultima_j = j
            except Exception:
                pass
            tabla_1 = calcular_clasificacion_desde_jornadas(1, ["competiciones/Primera"], max(1, ultima_j)) or []
            tabla_2 = calcular_clasificacion_desde_jornadas(2, ["competiciones/Segunda"], max(1, ultima_j)) or []
            stats = {t["id"]: t for t in tabla_1}
            stats.update({t["id"]: t for t in tabla_2})
            tabla = tabla_1 + tabla_2

        # Buscar fecha del calendario oficial
        events = []
        try:
            from core.calendar_service import CalendarService
            events = CalendarService.get_calendar_events() or []
        except Exception:
            pass

        ev_match = None
        if es_copa:
            r_key = ronda_carpeta_sig.lower()
            for ev in events:
                if ev.get("competicion") == comp_slug and r_key in ev.get("evento", "").lower():
                    ev_match = ev
                    break
        else:
            for ev in events:
                if ev.get("competicion") in ("liga", comp_slug) and f"jornada {num_sig}" in ev.get("evento", "").lower():
                    ev_match = ev
                    break

        fecha_corta = ev_match.get("fecha_corta", "") if ev_match else ""
        fecha_texto = ev_match.get("fecha_texto", "") if ev_match else ""
        hora = ev_match.get("hora", "21:00") if ev_match else "21:00"

        # URLs de redirección
        if comp_slug == "rey":
            url_calendario = "/coparey"
        elif comp_slug == "regional":
            url_calendario = "/regional"
        elif comp_slug == "federacion":
            url_calendario = "/federacion"
        elif comp_slug == "segunda":
            url_calendario = "/segunda"
        else:
            url_calendario = "/primera"

        url_simulador = f"/simulador?comp={comp_slug}"

        def _normalizar_racha(racha_raw):
            norm = []
            for item in (racha_raw or [])[-5:]:
                if isinstance(item, dict):
                    norm.append({
                        "res": item.get("res", "E"),
                        "detalle": item.get("detalle", ""),
                        "url": item.get("url", ""),
                    })
                else:
                    norm.append({
                        "res": str(item),
                        "detalle": str(item),
                        "url": "",
                    })
            return norm

        partidos_eval = []
        for m in partidos_raw:
            loc = getattr(m.local, "codigo", "")
            vis = getattr(m.visitante, "codigo", "")
            t_loc = stats.get(loc, {})
            t_vis = stats.get(vis, {})

            pos_l = t_loc.get("puesto", 99)
            pos_v = t_vis.get("puesto", 99)
            pts_l = t_loc.get("pts", 0)
            pts_v = t_vis.get("pts", 0)
            nom_l = t_loc.get("nombre", getattr(m.local, "nombre", loc))
            nom_v = t_vis.get("nombre", getattr(m.visitante, "nombre", vis))

            div_l = equipos_liga.get(loc, {}).get("division", 1)
            div_v = equipos_liga.get(vis, {}).get("division", 1)

            par = frozenset([loc, vis])
            derbi_info = DERBIS_LFV.get(par)
            es_derbi = derbi_info is not None

            # Algoritmo de ponderación de interés competitivo
            score = 100 - (pos_l + pos_v) * 2
            if es_derbi:
                score += 50
            if es_copa:
                if div_l == 1 and div_v == 1:
                    score += 25
                    if pos_l <= 4 and pos_v <= 4:
                        score += 35
                    elif pos_l <= 8 and pos_v <= 8:
                        score += 20
                elif div_l != div_v:
                    score += 15
                elif div_l == 2 and div_v == 2:
                    score += 10
            else:
                if pos_l <= 3 and pos_v <= 3:
                    score += 25
                elif pos_l <= 6 and pos_v <= 6:
                    score += 16
                elif pos_l <= 10 and pos_v <= 10:
                    score += 10
                if pos_l >= 13 and pos_v >= 13:
                    score += 18
                if abs(pos_l - pos_v) <= 1:
                    score += 8
                elif abs(pos_l - pos_v) <= 3:
                    score += 4

            # Antecedente de la temporada
            antecedente = None
            for h in t_loc.get("historial_partidos", []):
                u = h.get("url", "").lower()
                det = h.get("detalle", "").lower()
                if f"_{vis}" in u or f"{vis}_" in u or nom_v.lower() in det:
                    antecedente = h
                    break
            if not antecedente:
                for h in t_vis.get("historial_partidos", []):
                    u = h.get("url", "").lower()
                    det = h.get("detalle", "").lower()
                    if f"_{loc}" in u or f"{loc}_" in u or nom_l.lower() in det:
                        antecedente = h
                        break

            estadio = ESTADIOS_LFV.get(loc, f"Estadio de {nom_l}")

            # Badges de división y posición
            if es_copa:
                pos_badge_local = f"{pos_l}º en {div_l}ª • {pts_l} pts" if div_l else f"{pos_l}º • {pts_l} pts"
                pos_badge_vis = f"{pos_v}º en {div_v}ª • {pts_v} pts" if div_v else f"{pos_v}º • {pts_v} pts"
            else:
                pos_badge_local = f"{pos_l}º Puesto • {pts_l} pts"
                pos_badge_vis = f"{pos_v}º Puesto • {pts_v} pts"

            # Generación de titulares dinámicos
            if es_copa:
                if es_derbi:
                    titular = f"{derbi_info[0]}: {derbi_info[1]}"
                    subtitulo = f"{nom_l} y {nom_v} paralizan la {cfg.get('nombre', 'Copa')} en {estadio} por un billete a {ronda_siguiente_titulo}"
                elif div_l != div_v:
                    fav = nom_l if div_l == 1 else nom_v
                    asp = nom_v if div_l == 1 else nom_l
                    titular = f"Duelo de contrastes copero: El sueño de {asp} ante la jerarquía de {fav}"
                    subtitulo = f"Eliminatoria del K.O. en {estadio}: noventa minutos donde la ilusión desafía a la lógica"
                elif pos_l <= 4 and pos_v <= 4:
                    titular = f"Duelo de gigantes en la cumbre: {nom_l} y {nom_v} cara a cara"
                    subtitulo = f"Choque de colosos en {estadio}: dos aspirantes al trofeo en un pulso con aroma a final"
                elif abs(pos_l - pos_v) <= 3:
                    titular = f"Pulso de fuerzas parejas: {nom_l} y {nom_v} miden su momento en el K.O."
                    subtitulo = f"Cita de máxima exigencia en {estadio} sin red de seguridad para ninguno"
                else:
                    titular = f"{nom_l} y {nom_v} se citan en {estadio} con el billete copero en juego"
                    subtitulo = f"La magia de la {cfg.get('nombre', 'Copa')} no perdona errores en este cruce de {ronda_siguiente_titulo}"
            else:
                if es_derbi:
                    titular = f"{derbi_info[0]}: {derbi_info[1]}"
                    subtitulo = f"{nom_l} y {nom_v} paralizan la competición en {estadio}"
                elif pos_l == 1 or pos_v == 1:
                    lider_nom = nom_l if pos_l == 1 else nom_v
                    rival_nom = nom_v if pos_l == 1 else nom_l
                    lider_sede = "recibe en su feudo a" if pos_l == 1 else "visita el fortín de"
                    titular = f"Examen de altura para el líder: {lider_nom} {lider_sede} {rival_nom}"
                    subtitulo = f"El líder pone a prueba su condición ante la ambición de {rival_nom} en {estadio}"
                elif pos_l <= 3 and pos_v <= 4:
                    titular = f"Duelo directo en la cumbre: {nom_l} ({pos_l}º) contra {nom_v} ({pos_v}º)"
                    subtitulo = f"Tres puntos capitales con aroma a título y billete de honor en {estadio}"
                elif pos_l <= 7 and pos_v <= 7:
                    titular = f"Batalla por plazas europeas: {nom_l} y {nom_v} miden sus fuerzas" if es_primera else f"Duelo directo por la zona de ascenso: {nom_l} y {nom_v} se citan en {estadio}"
                    subtitulo = f"Separados por apenas {abs(pts_l - pts_v)} puntos, la victoria cotiza como oro en {estadio}"
                elif pos_l >= 12 and pos_v >= 12:
                    titular = f"Dramatismo por la permanencia: Prohibido fallar en {estadio}"
                    subtitulo = f"{nom_l} ({pos_l}º) y {nom_v} ({pos_v}º) se juegan la vida en un choque a tumba abierta"
                elif abs(pos_l - pos_v) <= 2:
                    titular = f"Pugna directa por escalar: {nom_l} y {nom_v} buscan dar el salto"
                    subtitulo = f"Choque de fuerzas equilibradas sobre el césped de {estadio}"
                else:
                    fav = nom_l if pos_l < pos_v else nom_v
                    des = nom_v if pos_l < pos_v else nom_l
                    titular = f"{fav} busca afianzar su posición frente a la necesidad de {des}"
                    subtitulo = f"Prueba de fuego para ambos bloques en {estadio}"

            racha_l = _normalizar_racha(t_loc.get("racha", []))
            racha_v = _normalizar_racha(t_vis.get("racha", []))

            articulo_previa = redactar_articulo_previa_partido(
                nom_l=nom_l,
                cod_l=loc,
                t_loc=t_loc,
                nom_v=nom_v,
                cod_v=vis,
                t_vis=t_vis,
                estadio=estadio,
                antecedente=antecedente,
                es_derbi=es_derbi,
                nombre_derbi=derbi_info[0] if es_derbi else "",
                comp_nombre=cfg.get("nombre", "LaLiga"),
                ronda_titulo=ronda_siguiente_titulo,
                titular=titular,
                subtitulo=subtitulo,
                es_copa=es_copa
            )

            partidos_eval.append({
                "partido_id": f"{loc}_{vis}",
                "local": nom_l,
                "cod_local": loc,
                "escudo_local": f"/static/escudos/{loc}.png",
                "pos_local": pos_l,
                "pts_local": pts_l,
                "pos_badge_local": pos_badge_local,
                "racha_local": racha_l,
                "visitante": nom_v,
                "cod_visitante": vis,
                "escudo_visitante": f"/static/escudos/{vis}.png",
                "pos_vis": pos_v,
                "pts_vis": pts_v,
                "pos_badge_vis": pos_badge_vis,
                "racha_vis": racha_v,
                "estadio": estadio,
                "antecedente": antecedente,
                "score": score,
                "es_derbi": es_derbi,
                "titular": titular,
                "subtitulo": subtitulo,
                "articulo_previa": articulo_previa,
                "url_simular": f"/simulador?comp={comp_slug}&local={loc}&visitante={vis}"
            })

        partidos_eval.sort(key=lambda x: x["score"], reverse=True)
        estelar = partidos_eval[0]

        # Claves Periodísticas
        if es_copa:
            claves = [
                {
                    "titulo": "La Gloria del K.O.",
                    "icono": "🏆",
                    "tag": "ELIMINATORIA",
                    "texto": f"A noventa minutos de la gloria: en la {cfg.get('nombre', 'competición')} no existen las segundas oportunidades. La concentración defensiva, evitar transiciones y la templanza psicológica si asoma la prórroga o los penaltis marcarán la frontera entre la fiesta y el adiós."
                },
                {
                    "titulo": "Foco en el Duelo Estelar",
                    "icono": "⭐",
                    "tag": "PARTIDO ESTELAR",
                    "texto": f"El enfrentamiento entre {estelar['local']} y {estelar['visitante']} en {estelar['estadio']} acapara la atención mediática: dos escuadras de enorme potencial frente a frente con el pase a {ronda_siguiente_titulo} como premio mayor."
                },
                {
                    "titulo": "El Sueño de la Campanada",
                    "icono": "⚡",
                    "tag": "FACTOR COPA",
                    "texto": f"La tradición del torneo del K.O. demuestra que ningún favorito puede confiarse. La ilusión de los equipos aspirantes, el factor campo y la intensidad desde el pitido inicial prometen emociones fuertes en cada cruce."
                }
            ]
        else:
            lider = tabla[0]
            segundo = tabla[1] if len(tabla) > 1 else tabla[0]
            dif_lider = lider["pts"] - segundo["pts"]

            p_lider = next((p for p in partidos_eval if p["cod_local"] == lider["id"] or p["cod_visitante"] == lider["id"]), None)
            p_segundo = next((p for p in partidos_eval if p["cod_local"] == segundo["id"] or p["cod_visitante"] == segundo["id"]), None)

            rival_lider = p_lider["visitante"] if (p_lider and p_lider["cod_local"] == lider["id"]) else (p_lider["local"] if p_lider else "su rival")
            sede_lider = "en casa" if (p_lider and p_lider["cod_local"] == lider["id"]) else "a domicilio"
            rival_seg = p_segundo["visitante"] if (p_segundo and p_segundo["cod_local"] == segundo["id"]) else (p_segundo["local"] if p_segundo else "su rival")
            sede_seg = "en su feudo" if (p_segundo and p_segundo["cod_local"] == segundo["id"]) else "como visitante"

            if dif_lider == 0:
                texto_titulo = f"Empate en lo más alto: {lider['nombre']} y {segundo['nombre']} colideran con {lider['pts']} puntos. El líder juega {sede_lider} ante {rival_lider}, mientras el cuadro perseguidor afronta una salida exigente frente a {rival_seg}. Cualquier tropiezo puede costar la corona."
            elif dif_lider <= 3:
                texto_titulo = f"{lider['nombre']} ({lider['pts']} pts) defiende el liderato con solo {dif_lider} puntos de colchón sobre {segundo['nombre']} ({segundo['pts']} pts). Los locales pugnan {sede_lider} ante {rival_lider}, mientras su más inmediato perseguidor visita a {rival_seg} con la presión de recortar distancia."
            else:
                texto_titulo = f"{lider['nombre']} domina la tabla con solidez ({lider['pts']} pts), aventajando en {dif_lider} unidades a {segundo['nombre']}. En esta jornada, el líder buscará asestar un golpe de autoridad ante {rival_lider}."

            if es_primera:
                candidatos_eur = tabla[2:7]
                nombres_eur = ", ".join([f"{t['nombre']} ({t['pts']} pts)" for t in candidatos_eur[:3]])
                texto_noble = f"La pugna continental está en un pañuelo de puntos entre aspirantes como {nombres_eur}. Los choques cruzados de esta fecha prometen reordenar los billetes a las competiciones europeas."
            else:
                candidatos_asc = tabla[1:6]
                nombres_asc = ", ".join([f"{t['nombre']} ({t['pts']} pts)" for t in candidatos_asc[:3]])
                texto_noble = f"La encarnizada carrera por el ascenso directo y los puestos de promoción reúne a aspirantes como {nombres_asc}. Con márgenes tan estrechos, una victoria cotiza como oro puro."

            colistas = tabla[-4:]
            nombres_col = ", ".join([f"{t['nombre']} ({t['pts']} pts)" for t in colistas])
            salvacion_pts = tabla[-5]["pts"] if len(tabla) >= 5 else 0
            texto_descenso = f"En la zona roja, la urgencia aprieta: {nombres_col} marcan la línea de peligro. Con el corte de la permanencia fijado en {salvacion_pts} puntos, cada error se paga con la caída al abismo."

            claves = [
                {"titulo": "El Pulso por el Título", "icono": "👑", "tag": "LIDERATO", "texto": texto_titulo},
                {"titulo": "La Batalla Continental" if es_primera else "La Carrera por el Ascenso", "icono": "⭐", "tag": "ZONA NOBLE", "texto": texto_noble},
                {"titulo": "Al Filo del Abismo", "icono": "🔥", "tag": "PERMANENCIA", "texto": texto_descenso},
            ]

        subtitulo_seccion = (
            f"Así se perfilan los {ronda_siguiente_titulo} de la {cfg.get('nombre', 'competición')}: el duelo estelar, la cartelera completa de emparejamientos y las tres claves tácticas para la batalla del K.O."
            if es_copa else
            f"Así se perfila la próxima entrega liguera: el choque estelar, la cartelera completa de enfrentamientos y las tres claves tácticas para la batalla que viene."
        )

        return {
            "competicion": comp_slug,
            "competicion_nombre": cfg.get("nombre", "LaLiga"),
            "ronda_siguiente": ronda_siguiente_slug,
            "ronda_siguiente_num": num_sig if not es_copa else 0,
            "ronda_siguiente_titulo": ronda_siguiente_titulo,
            "fecha_corta": fecha_corta,
            "fecha_texto": fecha_texto,
            "hora": hora,
            "partido_estelar": estelar,
            "cartelera": partidos_eval,
            "total_partidos": len(partidos_eval),
            "claves": claves,
            "url_simulador": url_simulador,
            "url_calendario": url_calendario,
            "subtitulo_seccion": subtitulo_seccion,
            "es_copa": es_copa,
        }
    except Exception as e:
        print(f"Error generando previa siguiente jornada para {comp_slug} {ronda_slug}: {e}")
        return None



_CACHE_ARTILLEROS_ACUMULADOS = {}

def obtener_artilleros_acumulados(comp_slug: str, cfg: dict = None) -> tuple[list, list]:
    """
    Obtiene los top 5 Pichichi y Zamora acumulados de la temporada con caché en memoria
    para evitar re-parsear toda la liga/copa en cada petición.
    """
    norm_comp = normalizar_competicion_slug(comp_slug)
    if not cfg:
        cfg = CONFIG_COMPETICIONES.get(norm_comp, {})

    carpetas = cfg.get("carpetas", [])
    max_mtime = 0.0
    for base_rel in carpetas:
        base_p = season_path(base_rel)
        if base_p.exists():
            try:
                max_mtime = max(max_mtime, base_p.stat().st_mtime)
            except Exception:
                pass

    cache_key = (norm_comp, max_mtime)
    if cache_key in _CACHE_ARTILLEROS_ACUMULADOS:
        return _CACHE_ARTILLEROS_ACUMULADOS[cache_key]

    pichichi_acumulado = []
    zamora_acumulado = []

    if cfg.get("es_liga"):
        try:
            from core.awards_service import calcular_gala_temporada
            gala = calcular_gala_temporada(norm_comp)
            if gala:
                pichichi_acumulado = gala.get("pichichi", [])[:5]
                zamora_acumulado = gala.get("zamora", [])[:5]
        except Exception as e:
            print(f"Error cargando gala acumulada para faldón: {e}")
    else:
        # Acumulado de Copa: extraer goleadores del torneo
        try:
            conteo_goles = Counter()
            for base_rel in carpetas:
                base_p = season_path(base_rel)
                if base_p.exists():
                    for pf in base_p.glob("*/*_*.txt"):
                        try:
                            t = pf.read_text(encoding="utf-8", errors="ignore")
                            m_gols = re.findall(r'Goleadores\s*:\s*(.*)', t)
                            for mg in m_gols:
                                for part in mg.split(","):
                                    part = part.strip()
                                    m_nom = re.match(r'([A-Za-z0-9_]+)', part)
                                    if m_nom and m_nom.group(1) not in ("N/A", "None", ""):
                                        g_nom = m_nom.group(1)
                                        cnt = len(re.findall(r'\b\d+\b', part)) or 1
                                        conteo_goles[g_nom] += cnt
                        except Exception:
                            pass
            for nom, cnt in conteo_goles.most_common(5):
                pichichi_acumulado.append({
                    "nombre_clean": _limpiar_nombre(nom),
                    "club_nombre": cfg.get("nombre", "Copa"),
                    "foto": foto_jugador(nom),
                    "goles": cnt
                })
        except Exception as e:
            print(f"Error calculando artilleros coperos: {e}")

    _CACHE_ARTILLEROS_ACUMULADOS[cache_key] = (pichichi_acumulado, zamora_acumulado)
    return pichichi_acumulado, zamora_acumulado


def generar_cuadro_artilleros_y_muros(comp_slug: str, ronda_slug: str, partidos_cronicas: list[dict], cfg: dict = None) -> dict:
    """
    Genera la sección de Artilleros y Muros de la Jornada (Trofeos Pichichi y Zamora / Guante de Oro),
    tanto los reyes de la fecha actual como el cuadro de honor acumulado de la temporada.
    """
    if not cfg:
        cfg = CONFIG_COMPETICIONES.get(comp_slug.lower(), {})

    artilleros = []
    muros = []

    for p in partidos_cronicas:
        califs = p.get("calificaciones", {})
        for side in ("local", "visitante"):
            eq = p[side]
            rival = p["visitante" if side == "local" else "local"]
            jugs = califs.get(side, {}).get("jugadores", [])
            for j in jugs:
                stats_str = j.get("stats_resumen", "")
                
                # Conteo de goles
                goles_cnt = 0
                if "4 goles" in stats_str: goles_cnt = 4
                elif "3 goles" in stats_str: goles_cnt = 3
                elif "2 goles" in stats_str: goles_cnt = 2
                elif "1 gol" in stats_str or "gol" in stats_str: goles_cnt = 1
                
                if goles_cnt > 0:
                    artilleros.append({
                        "nombre": j.get("nombre", j["nombre_clean"]),
                        "nombre_clean": j["nombre_clean"],
                        "equipo_id": j.get("equipo_id") or eq.get("id"),
                        "club_nombre": eq["nombre"],
                        "escudo": eq["escudo"],
                        "foto": j["foto"],
                        "posicion": j.get("posicion", "FW"),
                        "badge_class": j.get("badge_class", "badge-pos-fw"),
                        "goles": goles_cnt,
                        "minutos": j["minutos"],
                        "nota": j["nota"],
                        "nota_num": j.get("nota_num", 6.0),
                        "picas_display": j["picas_display"],
                        "grade_class": j["grade_class"],
                        "stats_resumen": stats_str,
                        "juicio": j.get("juicio", ""),
                        "rival": rival["nombre"],
                        "partido": f"{p['local']['nombre']} {p['local']['goles']}-{p['visitante']['goles']} {p['visitante']['nombre']}"
                    })
                
                if j.get("posicion") == "GK" and j.get("minutos", 0) >= 45:
                    paradas_cnt = 0
                    m_par = re.search(r"(\d+)\s+paradas", stats_str)
                    if m_par:
                        paradas_cnt = int(m_par.group(1))
                    
                    muros.append({
                        "nombre": j.get("nombre", j["nombre_clean"]),
                        "nombre_clean": j["nombre_clean"],
                        "equipo_id": j.get("equipo_id") or eq.get("id"),
                        "club_nombre": eq["nombre"],
                        "escudo": eq["escudo"],
                        "foto": j["foto"],
                        "posicion": "GK",
                        "badge_class": "badge-pos-gk",
                        "goles_encajados": rival["goles"],
                        "imbatido": (rival["goles"] == 0),
                        "paradas": paradas_cnt,
                        "minutos": j["minutos"],
                        "nota": j["nota"],
                        "nota_num": j.get("nota_num", 6.0),
                        "picas_display": j["picas_display"],
                        "grade_class": j["grade_class"],
                        "stats_resumen": stats_str,
                        "juicio": j.get("juicio", ""),
                        "rival": rival["nombre"],
                        "partido": f"{eq['nombre']} vs {rival['nombre']}"
                    })

    artilleros.sort(key=lambda x: (-x["goles"], -x["nota_num"], x["minutos"]))
    muros.sort(key=lambda x: (x["goles_encajados"], -x["paradas"], -x["nota_num"]))

    pichichi_fecha = artilleros[0] if artilleros else None
    guante_oro_fecha = muros[0] if muros else None

    # Acumulado de la temporada (con caché inteligente)
    pichichi_acumulado, zamora_acumulado = obtener_artilleros_acumulados(comp_slug, cfg)

    return {
        "pichichi_fecha": pichichi_fecha,
        "otros_artilleros": artilleros[1:6],
        "total_artilleros_fecha": len(artilleros),
        "guante_oro_fecha": guante_oro_fecha,
        "otros_muros": muros[1:6],
        "total_porteros_imbatidos": len([m for m in muros if m["imbatido"]]),
        "pichichi_acumulado": pichichi_acumulado,
        "zamora_acumulado": zamora_acumulado,
        "es_liga": bool(cfg.get("es_liga")),
    }


TACTICAS_ESTILO_MAP = {
    "N": "Equilibrada (Normal)",
    "D": "Contención Defensiva",
    "A": "Ofensiva (Ataque)",
    "C": "Contraataque Rápido",
    "L": "Juego Directo (Balones Largos)",
    "P": "Posesión y Toque",
    "E": "Ataque por Bandas",
    "T": "Presión Alta / Fútbol Total",
}


def seleccionar_mister_de_la_jornada(partidos_cronicas: list) -> dict | None:
    """
    Determina el Míster de la Jornada (entrenador más destacado) evaluando:
    - Victoria y diferencia de goles.
    - Factor 'asalto a domicilio' (bonificación táctica por ganar fuera).
    - Remontadas épicas o campanazos / sorpresas contra rivales superiores.
    - Solidez defensiva (portería a cero) y ejecución de su sistema táctico.
    """
    if not partidos_cronicas:
        return None

    candidatos = []
    for m in partidos_cronicas:
        gl = int(m.get("local", {}).get("goles", 0))
        gv = int(m.get("visitante", {}).get("goles", 0))
        drama = m.get("drama", {}) or {}
        rp = m.get("ruedas_prensa", {}) or {}
        loc = m.get("local", {}) or {}
        vis = m.get("visitante", {}) or {}

        if gl > gv:
            diff = gl - gv
            merito = (diff * 1.2) + (gl * 0.4) + (1.2 if gv == 0 else 0)
            if drama.get("es_remontada"):
                merito += 3.0
            if drama.get("es_sorpresa"):
                merito += 2.5
            if drama.get("drama_score"):
                merito += min(drama.get("drama_score", 0) * 0.1, 1.5)

            coach_info = rp.get("entrenador_local", {}) or {}
            nombre = loc.get("entrenador") or coach_info.get("nombre") or f"Técnico de {loc.get('nombre', 'Local')}"
            tac_raw = loc.get("tactica", "4-4-2 N")
            partes = str(tac_raw).strip().split()
            formacion = partes[0] if partes else "4-4-2"
            estilo_code = partes[1].upper() if len(partes) > 1 else "N"
            estilo_desc = TACTICAS_ESTILO_MAP.get(estilo_code, "Equilibrada")
            tac_fmt = f"{formacion} • {estilo_desc}"

            if drama.get("es_remontada"):
                etiqueta = "Remontada Táctica"
                motivo = f"Lectura magistral del encuentro. Reaccionó a tiempo desde la banda para corregir el rumbo, voltear el marcador adverso y sellar un electrizante {gl}-{gv} ante {vis.get('nombre')}."
            elif diff >= 3 and gv == 0:
                etiqueta = "Goleada y Cerrojazo"
                motivo = f"Exhibición de pegada y disciplina férrea. Desmanteló a {vis.get('nombre')} por {gl}-{gv} manteniendo su portería imbatida gracias al equilibrio perfecto de su sistema {tac_fmt}."
            elif drama.get("es_sorpresa"):
                etiqueta = "Campanazo Táctico"
                motivo = f"Pizarra de orfebre contra pronóstico. Neutralizó el potencial de {vis.get('nombre')} ({gl}-{gv}) forzando al rival a cometer errores en zonas críticas."
            else:
                etiqueta = "Victoria de Autoridad"
                motivo = f"Control táctico incontestable para someter a {vis.get('nombre')} ({gl}-{gv}) plasmando con absoluta fidelidad sobre el verde su esquema {tac_fmt}."

            candidatos.append({
                "nombre": nombre,
                "club_id": loc.get("id", ""),
                "club_nombre": loc.get("nombre", "Local"),
                "club_escudo": loc.get("escudo", f"/static/escudos/{loc.get('id', '')}.png"),
                "club_color": loc.get("color", "#1e293b"),
                "condicion": "Local",
                "marcador": f"{gl} - {gv}",
                "rival_nombre": vis.get("nombre", "Rival"),
                "rival_escudo": vis.get("escudo", ""),
                "tactica_raw": tac_raw,
                "formacion": formacion,
                "estilo": estilo_desc,
                "tactica_fmt": tac_fmt,
                "merito": round(merito, 1),
                "etiqueta": etiqueta,
                "motivo": motivo,
                "declaraciones": coach_info.get("declaraciones", "Gran esfuerzo del grupo para ejecutar nuestro planteamiento sobre el césped."),
                "animo": coach_info.get("animo", "Satisfecho"),
            })

        elif gv > gl:
            diff = gv - gl
            merito = 2.5 + (diff * 1.3) + (gv * 0.5) + (1.5 if gl == 0 else 0)
            if drama.get("es_remontada"):
                merito += 3.5
            if drama.get("es_sorpresa"):
                merito += 3.0
            if drama.get("drama_score"):
                merito += min(drama.get("drama_score", 0) * 0.1, 1.5)

            coach_info = rp.get("entrenador_visitante", {}) or {}
            nombre = vis.get("entrenador") or coach_info.get("nombre") or f"Técnico de {vis.get('nombre', 'Visitante')}"
            tac_raw = vis.get("tactica", "4-4-2 N")
            partes = str(tac_raw).strip().split()
            formacion = partes[0] if partes else "4-4-2"
            estilo_code = partes[1].upper() if len(partes) > 1 else "N"
            estilo_desc = TACTICAS_ESTILO_MAP.get(estilo_code, "Equilibrada")
            tac_fmt = f"{formacion} • {estilo_desc}"

            if drama.get("es_remontada"):
                etiqueta = "Asalto con Remontada Épica"
                motivo = f"Carácter, frialdad y lectura táctica. Recompuso a su plantilla en territorio hostil para levantar el resultado y conquistar una victoria épica ({gv}-{gl}) ante {loc.get('nombre')}."
            elif diff >= 3 and gl == 0:
                etiqueta = "Masterclass a Domicilio"
                motivo = f"Cátedra futbolística lejos de su feudo. Desactivó por completo a {loc.get('nombre')} ({gv}-{gl}) castigando con rigor en las transiciones mediante su sistema {tac_fmt}."
            elif drama.get("es_sorpresa"):
                etiqueta = "Golpe Táctico de Prestigio"
                motivo = f"Planteamiento perfecto para desarbolar a un gran rival a domicilio ({gv}-{gl}) aplicando con enorme rigor el modelo {tac_fmt}."
            else:
                etiqueta = "Triunfo Estratégico a Domicilio"
                motivo = f"Personalidad y sobriedad táctica para asaltar el feudo de {loc.get('nombre')} ({gv}-{gl}) apoyado en la disciplina de su esquema {tac_fmt}."

            candidatos.append({
                "nombre": nombre,
                "club_id": vis.get("id", ""),
                "club_nombre": vis.get("nombre", "Visitante"),
                "club_escudo": vis.get("escudo", f"/static/escudos/{vis.get('id', '')}.png"),
                "club_color": vis.get("color", "#1e293b"),
                "condicion": "Visitante",
                "marcador": f"{gv} - {gl}",
                "rival_nombre": loc.get("nombre", "Rival"),
                "rival_escudo": loc.get("escudo", ""),
                "tactica_raw": tac_raw,
                "formacion": formacion,
                "estilo": estilo_desc,
                "tactica_fmt": tac_fmt,
                "merito": round(merito, 1),
                "etiqueta": etiqueta,
                "motivo": motivo,
                "declaraciones": coach_info.get("declaraciones", "El grupo interpretó a la perfección lo que exigía el encuentro en campo ajeno."),
                "animo": coach_info.get("animo", "Satisfecho"),
            })

    if not candidatos and partidos_cronicas:
        for m in partidos_cronicas:
            gl = int(m.get("local", {}).get("goles", 0))
            gv = int(m.get("visitante", {}).get("goles", 0))
            vis = m.get("visitante", {}) or {}
            loc = m.get("local", {}) or {}
            rp = m.get("ruedas_prensa", {}) or {}
            coach_info = rp.get("entrenador_visitante", {}) or {}
            candidatos.append({
                "nombre": vis.get("entrenador") or coach_info.get("nombre") or f"Técnico de {vis.get('nombre', 'Visitante')}",
                "club_id": vis.get("id", ""),
                "club_nombre": vis.get("nombre", "Visitante"),
                "club_escudo": vis.get("escudo", ""),
                "club_color": vis.get("color", "#1e293b"),
                "condicion": "Visitante",
                "marcador": f"{gv} - {gl}",
                "rival_nombre": loc.get("nombre", "Rival"),
                "rival_escudo": loc.get("escudo", ""),
                "tactica_raw": vis.get("tactica", "4-4-2 N"),
                "formacion": "4-4-2",
                "estilo": "Equilibrada",
                "tactica_fmt": "4-4-2 • Equilibrada",
                "merito": 5.0 + gv,
                "etiqueta": "Punto de Oro a Domicilio",
                "motivo": f"Resistió con valentía y rigor táctico en el estadio de {loc.get('nombre')} ({gv}-{gl}).",
                "declaraciones": coach_info.get("declaraciones", "Competimos hasta el último aliento."),
                "animo": coach_info.get("animo", "Conforme"),
            })

    if candidatos:
        candidatos.sort(key=lambda x: -x["merito"])
        return candidatos[0]

    return None


GENEROS_NARRATIVOS_CONFIG = {
    "goleadas": {"id": "goleadas", "label": "Goleada", "icono": "fa-fire", "color": "#ef4444"},
    "remontadas": {"id": "remontadas", "label": "Remontada", "icono": "fa-bolt", "color": "#eab308"},
    "agonicos": {"id": "agonicos", "label": "Gol en 90'", "icono": "fa-stopwatch", "color": "#f97316"},
    "cerrojos": {"id": "cerrojos", "label": "Cerrojo", "icono": "fa-shield-halved", "color": "#0ea5e9"},
    "tension": {"id": "tension", "label": "Tensión", "icono": "fa-hand-fist", "color": "#ec4899"},
}


def clasificar_generos_narrativos(partido: dict) -> list[str]:
    """
    Clasifica un partido en uno o más géneros narrativos/dramáticos para el filtrado editorial:
    - 'goleadas': Goleadas y festivales ofensivos (margen >= 3 o total >= 4 goles).
    - 'remontadas': Victorias volteando el marcador adverso.
    - 'agonicos': Goles decisivos en los compases finales (min >= 85), prórrogas o penaltis.
    - 'cerrojos': Partidos ultradefensivos (<= 1 gol total) o muros infranqueables de porteros.
    - 'tension': Partidos de alta fricción disciplinaria (tarjetas rojas directas o >= 24 faltas).
    """
    generos = []
    gl = int(partido.get("local", {}).get("goles", 0))
    gv = int(partido.get("visitante", {}).get("goles", 0))
    tot = gl + gv
    drama = partido.get("drama", {}) or {}
    arq = drama.get("arquetipo", "")

    # 1. Goleadas y Festivales
    if drama.get("es_goleada") or tot >= 4 or arq in ("GOLEADA", "FESTIVAL_OFENSIVO"):
        generos.append("goleadas")

    # 2. Remontadas
    if drama.get("es_remontada") or arq == "REMONTADA":
        generos.append("remontadas")

    # 3. Finales Agónicos y Minuto 90'
    if drama.get("gol_agonico") or arq in ("GOL_AGONICO", "PRORROGA_AGONICA", "TANDA_PENALTIS") or partido.get("es_prorroga") or partido.get("es_penaltis"):
        generos.append("agonicos")

    # 4. Cerrojos y Pizarra
    if drama.get("es_muro_portero") or tot <= 1 or (arq in ("CERROJO_PORTEROS", "EMPATE_TABLAS") and tot <= 2):
        generos.append("cerrojos")

    # 5. Tensión y Batallas
    if drama.get("es_batalla") or arq == "BATALLA_CAMPAL":
        generos.append("tension")

    return generos


def generar_boletin_medico_y_disciplinario(partidos_cronicas: list[dict], comp_slug: str = "primera") -> dict:
    """
    Genera el Boletín Médico y Disciplinario de la jornada:
    - Bajas confirmadas en el terreno de juego (jugadores lesionados durante los partidos).
    - Sanciones disciplinarias (expulsados, tarjetas rojas directas, resoluciones del comité).
    """
    DIAGNOSTICOS = [
        ("Rotura fibrilar en el isquiotibial", "3-4 semanas", "Grave", "badge-danger"),
        ("Esguince de tobillo grado II", "2-3 semanas", "Moderada", "badge-warning"),
        ("Sobrecarga muscular en el sóleo", "1-2 semanas", "Leve / Duda", "badge-info"),
        ("Elongación en el aductor", "2 semanas", "Moderada", "badge-warning"),
        ("Fuerte contusión con edema óseo", "10-15 días", "Leve", "badge-info"),
        ("Micro-rotura en el cuádriceps", "2-3 semanas", "Moderada", "badge-warning"),
        ("Tendinopatía rotuliana aguda", "3 semanas", "Moderada", "badge-warning"),
    ]

    bajas = []
    sanciones = []

    for p in partidos_cronicas:
        ft = p.get("ficha_tecnica", {})
        loc_info = p.get("local", {})
        vis_info = p.get("visitante", {})

        # 1. Lesionados Local
        for les_raw in (ft.get("lesionados_local") or []):
            m = re.search(r"([A-Za-z0-9_\s]+?)\s*\((\d+)\)", str(les_raw))
            nom = m.group(1).strip() if m else str(les_raw).split("(")[0].strip()
            minuto = int(m.group(2)) if m else 45
            nom_clean = _limpiar_nombre(nom)
            seed = (sum(ord(c) for c in nom) + minuto * 17) % len(DIAGNOSTICOS)
            diag, tiempo, gravedad, badge_class = DIAGNOSTICOS[seed]
            bajas.append({
                "jugador": nom_clean,
                "nombre_clean": nom_clean,
                "minuto": minuto,
                "equipo": loc_info.get("nombre"),
                "equipo_id": loc_info.get("id"),
                "escudo": loc_info.get("escudo"),
                "foto": foto_jugador(nom),
                "diagnostico": diag,
                "tiempo_baja": tiempo,
                "gravedad": gravedad,
                "badge_class": badge_class,
                "partido": f"{loc_info.get('nombre')} vs {vis_info.get('nombre')}"
            })

        # 2. Lesionados Visitante
        for les_raw in (ft.get("lesionados_visitante") or []):
            m = re.search(r"([A-Za-z0-9_\s]+?)\s*\((\d+)\)", str(les_raw))
            nom = m.group(1).strip() if m else str(les_raw).split("(")[0].strip()
            minuto = int(m.group(2)) if m else 45
            nom_clean = _limpiar_nombre(nom)
            seed = (sum(ord(c) for c in nom) + minuto * 17) % len(DIAGNOSTICOS)
            diag, tiempo, gravedad, badge_class = DIAGNOSTICOS[seed]
            bajas.append({
                "jugador": nom_clean,
                "nombre_clean": nom_clean,
                "minuto": minuto,
                "equipo": vis_info.get("nombre"),
                "equipo_id": vis_info.get("id"),
                "escudo": vis_info.get("escudo"),
                "foto": foto_jugador(nom),
                "diagnostico": diag,
                "tiempo_baja": tiempo,
                "gravedad": gravedad,
                "badge_class": badge_class,
                "partido": f"{loc_info.get('nombre')} vs {vis_info.get('nombre')}"
            })

        # 3. Expulsados Local
        for exp_raw in (ft.get("expulsados_local") or []):
            m = re.search(r"([A-Za-z0-9_\s]+?)\s*\((\d+)\)", str(exp_raw))
            nom = m.group(1).strip() if m else str(exp_raw).split("(")[0].strip()
            minuto = int(m.group(2)) if m else 80
            nom_clean = _limpiar_nombre(nom)
            sanciones.append({
                "jugador": nom_clean,
                "nombre_clean": nom_clean,
                "minuto": minuto,
                "equipo": loc_info.get("nombre"),
                "equipo_id": loc_info.get("id"),
                "escudo": loc_info.get("escudo"),
                "foto": foto_jugador(nom),
                "tarjeta": "Roja directa",
                "motivo": f"Expulsado en el min. {minuto}' por infracción grave o roja directa.",
                "sancion": "1 partido de suspensión (art. 123 CD)",
                "partido": f"{loc_info.get('nombre')} vs {vis_info.get('nombre')}"
            })

        # 4. Expulsados Visitante
        for exp_raw in (ft.get("expulsados_visitante") or []):
            m = re.search(r"([A-Za-z0-9_\s]+?)\s*\((\d+)\)", str(exp_raw))
            nom = m.group(1).strip() if m else str(exp_raw).split("(")[0].strip()
            minuto = int(m.group(2)) if m else 80
            nom_clean = _limpiar_nombre(nom)
            sanciones.append({
                "jugador": nom_clean,
                "nombre_clean": nom_clean,
                "minuto": minuto,
                "equipo": vis_info.get("nombre"),
                "equipo_id": vis_info.get("id"),
                "escudo": vis_info.get("escudo"),
                "foto": foto_jugador(nom),
                "tarjeta": "Roja directa",
                "motivo": f"Expulsado en el min. {minuto}' por infracción grave o roja directa.",
                "sancion": "1 partido de suspensión (art. 123 CD)",
                "partido": f"{loc_info.get('nombre')} vs {vis_info.get('nombre')}"
            })

    # Si ft no tenía desglosado local/visitante (fallback por robustez):
    if not bajas and not sanciones:
        for p in partidos_cronicas:
            ft = p.get("ficha_tecnica", {})
            loc_nom = p.get("local", {}).get("nombre", "")
            vis_nom = p.get("visitante", {}).get("nombre", "")
            for les_raw in (ft.get("lesionados") or []):
                m = re.search(r"([A-Za-z0-9_\s]+?)\s*\((\d+)\)", str(les_raw))
                nom = m.group(1).strip() if m else str(les_raw).split("(")[0].strip()
                minuto = int(m.group(2)) if m else 45
                nom_clean = _limpiar_nombre(nom)
                seed = (sum(ord(c) for c in nom) + minuto * 17) % len(DIAGNOSTICOS)
                diag, tiempo, gravedad, badge_class = DIAGNOSTICOS[seed]
                bajas.append({
                    "jugador": nom_clean,
                    "nombre_clean": nom_clean,
                    "minuto": minuto,
                    "equipo": loc_nom,
                    "equipo_id": p.get("local", {}).get("id"),
                    "escudo": p.get("local", {}).get("escudo"),
                    "foto": foto_jugador(nom),
                    "diagnostico": diag,
                    "tiempo_baja": tiempo,
                    "gravedad": gravedad,
                    "badge_class": badge_class,
                    "partido": f"{loc_nom} vs {vis_nom}"
                })
            for exp_raw in (ft.get("expulsados") or []):
                m = re.search(r"([A-Za-z0-9_\s]+?)\s*\((\d+)\)", str(exp_raw))
                nom = m.group(1).strip() if m else str(exp_raw).split("(")[0].strip()
                minuto = int(m.group(2)) if m else 80
                nom_clean = _limpiar_nombre(nom)
                sanciones.append({
                    "jugador": nom_clean,
                    "nombre_clean": nom_clean,
                    "minuto": minuto,
                    "equipo": loc_nom,
                    "equipo_id": p.get("local", {}).get("id"),
                    "escudo": p.get("local", {}).get("escudo"),
                    "foto": foto_jugador(nom),
                    "tarjeta": "Roja directa",
                    "motivo": f"Expulsado en el min. {minuto}' según el acta oficial.",
                    "sancion": "1 partido de suspensión (art. 123 CD)",
                    "partido": f"{loc_nom} vs {vis_nom}"
                })

    return {
        "bajas_jornada": bajas,
        "sanciones_jornada": sanciones,
        "total_bajas": len(bajas),
        "total_sanciones": len(sanciones),
    }


def generar_revulsivo_y_pizarra_tactica(partidos_cronicas: list[dict], portada_partido: dict = None) -> dict:
    """
    Detecta el suplente más determinante de la jornada (Revulsivo de Oro)
    y analiza el duelo táctico de pizarras.
    """
    suplentes = []
    for p in partidos_cronicas:
        califs = p.get("calificaciones", {})
        for side in ("local", "visitante"):
            eq_info = p.get(side, {})
            for j in califs.get(side, {}).get("jugadores", []):
                minutos = j.get("minutos", 0)
                es_titular = j.get("es_titular", True)
                if not es_titular and 0 < minutos < 85:
                    goles = j.get("goles", 0)
                    asist = j.get("asistencias", 0)
                    tiros = j.get("tiros", 0)
                    pases = j.get("pases_clave", 0)
                    entradas = j.get("entradas_ganadas", 0)
                    paradas = j.get("paradas", 0)
                    nota = j.get("nota_num", 5.0)

                    impacto = (goles * 15) + (asist * 8) + (tiros * 2) + (pases * 2) + (entradas * 2) + (paradas * 3) + (nota * 2)
                    suplentes.append({
                        "nombre": j.get("nombre_clean"),
                        "posicion": j.get("posicion"),
                        "equipo": eq_info.get("nombre"),
                        "equipo_id": eq_info.get("id"),
                        "escudo": eq_info.get("escudo"),
                        "foto": j.get("foto"),
                        "minutos": minutos,
                        "minuto_entrada": max(1, 90 - minutos),
                        "nota": j.get("nota"),
                        "nota_num": nota,
                        "picas": j.get("picas_display"),
                        "juicio": j.get("juicio"),
                        "stats_resumen": j.get("stats_resumen"),
                        "impacto": impacto,
                        "goles": goles,
                        "asistencias": asist,
                        "partido": f"{p['local']['nombre']} vs {p['visitante']['nombre']}"
                    })

    suplentes.sort(key=lambda s: (s["impacto"], s["nota_num"]), reverse=True)
    revulsivo_oro = suplentes[0] if suplentes else None
    if revulsivo_oro:
        if revulsivo_oro["goles"] > 0:
            elogio = f"Entró en el minuto {revulsivo_oro['minuto_entrada']}' y revolucionó el ataque sellando un gol capital en sus {revulsivo_oro['minutos']}' disputados."
        elif revulsivo_oro["asistencias"] > 0:
            elogio = f"Cambió la fisonomía del choque desde su entrada en el min. {revulsivo_oro['minuto_entrada']}', regalando una asistencia y desbordando con frescura."
        else:
            elogio = f"Aportó criterio, oxígeno táctico y jerarquía con nota de {revulsivo_oro['nota']} tras saltar desde el banquillo en el minuto {revulsivo_oro['minuto_entrada']}'."
        revulsivo_oro["elogio"] = elogio

    # Duelo de pizarras (basado en el partido de portada o el de mayor ritmo)
    ref_p = portada_partido or (partidos_cronicas[0] if partidos_cronicas else {})
    loc = ref_p.get("local", {})
    vis = ref_p.get("visitante", {})
    tact_l = loc.get("tactica", "N")
    tact_v = vis.get("tactica", "N")
    coach_l = loc.get("entrenador", f"Míster {loc.get('nombre')}")
    coach_v = vis.get("entrenador", f"Míster {vis.get('nombre')}")
    pos_l = loc.get("posesion", 50)
    pos_v = vis.get("posesion", 50)

    analisis_tactico = (
        f"La propuesta de {coach_l} (dibujo táctico {tact_l}, {pos_l}% de posesión) se enfrentó al plan de {coach_v} ({tact_v}, {pos_v}%). "
        f"Un choque de estilos donde el ritmo en las transiciones y los ajustes en el segundo acto marcaron las diferencias sobre el verde."
    )

    duelo_tactico = {
        "partido": f"{loc.get('nombre')} vs {vis.get('nombre')}",
        "entrenador_local": coach_l,
        "tactica_local": tact_l,
        "posesion_local": pos_l,
        "entrenador_visitante": coach_v,
        "tactica_visitante": tact_v,
        "posesion_visitante": pos_v,
        "analisis": analisis_tactico
    }

    return {
        "revulsivo_oro": revulsivo_oro,
        "revulsivos_destacados": suplentes[1:4] if len(suplentes) > 1 else [],
        "duelo_tactico": duelo_tactico,
    }


def generar_radar_cantera_sub21(partidos_cronicas: list[dict], comp_slug: str = "primera") -> dict:
    """
    Identifica y premia a los futbolistas jóvenes (Sub-21) más destacados de la fecha.
    """
    mapa_jugs = {}
    try:
        from core.awards_service import obtener_mapa_jugadores_liga
        mapa_jugs = obtener_mapa_jugadores_liga()
    except Exception as e:
        print(f"Error obteniendo mapa de jugadores para radar cantera: {e}")

    jovenes = []
    for p in partidos_cronicas:
        califs = p.get("calificaciones", {})
        for side in ("local", "visitante"):
            eq_info = p.get(side, {})
            for j in califs.get(side, {}).get("jugadores", []):
                minutos = j.get("minutos", 0)
                if minutos >= 25:
                    nom_raw = j.get("nombre")
                    meta = mapa_jugs.get(nom_raw, {})
                    edad = meta.get("edad", 25)
                    if edad <= 21:
                        nota = j.get("nota_num", 5.0)
                        goles = j.get("goles", 0)
                        asist = j.get("asistencias", 0)
                        puntos_promesa = nota + (goles * 2.0) + (asist * 1.5) + ((22 - edad) * 0.2)
                        jovenes.append({
                            "nombre": j.get("nombre_clean"),
                            "edad": edad,
                            "posicion": j.get("posicion"),
                            "equipo": eq_info.get("nombre"),
                            "equipo_id": eq_info.get("id"),
                            "escudo": eq_info.get("escudo"),
                            "foto": j.get("foto"),
                            "minutos": minutos,
                            "nota": j.get("nota"),
                            "nota_num": nota,
                            "picas": j.get("picas_display"),
                            "juicio": j.get("juicio"),
                            "stats_resumen": j.get("stats_resumen"),
                            "puntos_promesa": puntos_promesa,
                            "partido": f"{p['local']['nombre']} vs {p['visitante']['nombre']}"
                        })

    jovenes.sort(key=lambda x: (x["puntos_promesa"], -x["edad"]), reverse=True)
    perla_oro = jovenes[0] if jovenes else None
    if perla_oro:
        perla_oro["scout_report"] = (
            f"Con apenas {perla_oro['edad']} años, exhibió desparpajo, personalidad y jerarquía en {perla_oro['partido']}. "
            f"Firmó una nota de {perla_oro['nota']} ({perla_oro['picas']}) y se consagra como uno de los talentos emergentes a seguir muy de cerca."
        )

    return {
        "perla_oro": perla_oro,
        "promesas_radar": jovenes[1:5] if len(jovenes) > 1 else [],
        "total_sub21": len(jovenes)
    }


def generar_ecos_de_la_grada(partidos_cronicas: list[dict], termometro: dict = None, portada_partido: dict = None) -> dict:
    """
    Genera el pulso social y reacciones de los aficionados (#TrendingLFV)
    contextualizadas con los acontecimientos reales de la jornada.
    """
    sub = (termometro or {}).get("subidon", {})
    bat = (termometro or {}).get("batacazo", {})
    pol = (termometro or {}).get("polemica", {})
    mvp = (termometro or {}).get("balon_oro", {})
    p_port = portada_partido or (partidos_cronicas[0] if partidos_cronicas else {})

    sub_eq = sub.get("equipo", "Líder")
    sub_riv = sub.get("rival", "Rival")
    sub_res = sub.get("marcador", "Victoria")
    bat_eq = bat.get("equipo", "Club")

    tag_sub = re.sub(r'[^a-zA-Z0-9]', '', sub_eq)
    tag_bat = re.sub(r'[^a-zA-Z0-9]', '', bat_eq)
    tag_mvp = re.sub(r'[^a-zA-Z0-9]', '', mvp.get("nombre_clean", "Crack"))

    hashtags = [
        {"tag": "#TrendingESMS", "volumen": "18.4K posts"},
        {"tag": f"#{tag_sub}ModoAvion", "volumen": "12.1K posts"},
        {"tag": f"#{tag_bat}EnCrisis", "volumen": "7.3K posts"},
        {"tag": f"#MVP{tag_mvp}", "volumen": "14.2K posts"},
        {"tag": "#ElDebateDeLaJornada", "volumen": "9.5K posts"},
    ]

    reacciones = [
        {
            "autor": f"Fiebre {sub_eq}",
            "handle": f"@Fiebre_{sub_eq.lower().replace(' ', '')[:10]}",
            "avatar": sub.get("escudo") or "/static/escudos/default.png",
            "verificado": True,
            "tiempo": "Hace 25 min",
            "texto": f"¡Qué absoluto espectáculo de partido! Ganar {sub_res} a {sub_riv} con esta autoridad demuestra que este equipo está para pelear por todo. ¡Orgullo total de esta camiseta! 🚀🔥⚽",
            "likes": "1.8K",
            "reposts": "426",
            "respuestas": "84",
            "sentimiento": "euforia"
        },
        {
            "autor": f"Grada {bat_eq}",
            "handle": f"@Voz_{bat_eq.lower().replace(' ', '')[:10]}",
            "avatar": bat.get("escudo") or "/static/escudos/default.png",
            "verificado": False,
            "tiempo": "Hace 42 min",
            "texto": f"Duro golpe de realidad. Perder así ({sub_res}) es inaceptable para la afición. Posesión plana y desajustes defensivos gravísimos. Urge autocrítica en el vestuario... 😤🤦‍♂️",
            "likes": "940",
            "reposts": "285",
            "respuestas": "192",
            "sentimiento": "enfado"
        },
        {
            "autor": "La Pizarra Táctica Visual ESMS",
            "handle": "@Pizarra_ESMS",
            "avatar": "/static/escudos/default.png",
            "verificado": True,
            "tiempo": "Hace 1 h",
            "texto": f"Análisis táctico: El partido {p_port.get('local', {}).get('nombre')} vs {p_port.get('visitante', {}).get('nombre')} fue un máster de ajustes desde la banda. La presión tras pérdida y los cambios desde el banquillo decantaron la balanza. ♟️📊",
            "likes": "2.3K",
            "reposts": "610",
            "respuestas": "95",
            "sentimiento": "analisis"
        },
        {
            "autor": "Tribuna Arbitral Visual ESMS",
            "handle": "@TribunaArbitral",
            "avatar": "/static/escudos/default.png",
            "verificado": False,
            "tiempo": "Hace 1 h",
            "texto": f"Caliente debate en el {pol.get('partido', 'encuentro')}: {pol.get('motivo', 'Alta fricción en el césped')}. Las decisiones de los colegiados van a dar para tertulias intensas toda la semana. 🟨🟥👀",
            "likes": "1.5K",
            "reposts": "380",
            "respuestas": "210",
            "sentimiento": "polemica"
        }
    ]

    return {
        "hashtags": hashtags,
        "reacciones": reacciones
    }


# Caché en memoria para diarios de jornada (Fase 1)
_CACHE_DIARIO_JORNADA = {}


def invalidar_cache_prensa():
    """Limpia la caché en memoria de diarios de prensa, artilleros acumulados y resúmenes periódicos."""
    _CACHE_DIARIO_JORNADA.clear()
    _CACHE_ARTILLEROS_ACUMULADOS.clear()
    try:
        from core.press_summary_service import invalidar_cache_resumen
        invalidar_cache_resumen()
    except Exception:
        pass


def generar_diario_jornada(competicion_slug: str = "primera", ronda_slug: str = "J1") -> dict:
    """
    Genera el Diario Deportivo Visual ESMS completo para toda una jornada / ronda:
    - Portada central (partido con mayor drama / impacto).
    - Termómetro de la jornada (subidón, batacazo, MVP general, polémica).
    - Rueda de prensa destacada del día.
    - Mosaico de crónicas de todos los partidos.
    - Widget condicional: Tabla de Clasificación para Liga o Cuadro de Copa para Eliminatorias.
    """
    comp_slug = normalizar_competicion_slug(competicion_slug)
    ronda_slug = (ronda_slug or "J1").strip()
    ronda_carpeta, tramo_ida_vuelta = _desglosar_ronda_prensa(comp_slug, ronda_slug)

    cfg = CONFIG_COMPETICIONES.get(comp_slug, CONFIG_COMPETICIONES["primera"])

    # Localizar la carpeta de la ronda de forma robusta e insensible a mayúsculas
    carpetas_cand = cfg.get("carpetas") or [
        "competiciones/Primera" if "primera" in comp_slug else (
            "competiciones/Segunda" if "segunda" in comp_slug else f"competiciones/{comp_slug}"
        )
    ]
    carpeta_ronda = _localizar_carpeta_ronda(carpetas_cand, ronda_carpeta)

    # Fase 1: Caché en memoria de diario de jornada indexado por (competicion, ronda, mtimes, sig_mtime)
    cache_key = None
    if carpeta_ronda and carpeta_ronda.exists():
        try:
            mtimes = tuple(sorted((p.name, p.stat().st_mtime) for p in carpeta_ronda.glob("*.txt")))
            sig_mtime = 0.0
            r_up = ronda_slug.upper()
            if r_up.startswith("J") and r_up[1:].isdigit():
                num_sig = int(r_up[1:]) + 1
                dir_sig_cand = _localizar_carpeta_ronda(carpetas_cand, f"J{num_sig}")
                if dir_sig_cand and dir_sig_cand.exists():
                    fichs = list(dir_sig_cand.glob("*.txt"))
                    sig_mtime = max([dir_sig_cand.stat().st_mtime] + [f.stat().st_mtime for f in fichs]) if fichs else dir_sig_cand.stat().st_mtime
            else:
                r_sig_nom = None
                rondas_lista = cfg.get("rondas_orden") or []
                r_limpia = ronda_slug.split("-")[0]
                idx_c = next((i for i, r in enumerate(rondas_lista) if r.lower() == r_limpia.lower()), -1)
                if idx_c != -1 and idx_c < len(rondas_lista) - 1:
                    r_sig_nom = rondas_lista[idx_c + 1]
                if r_sig_nom:
                    dir_sig_cand = _localizar_carpeta_ronda(carpetas_cand, r_sig_nom)
                    if dir_sig_cand and dir_sig_cand.exists():
                        fichs = list(dir_sig_cand.glob("*.txt"))
                        sig_mtime = max([dir_sig_cand.stat().st_mtime] + [f.stat().st_mtime for f in fichs]) if fichs else dir_sig_cand.stat().st_mtime
            cache_key = (comp_slug, ronda_slug.lower(), mtimes, sig_mtime)
            if cache_key in _CACHE_DIARIO_JORNADA:
                return _CACHE_DIARIO_JORNADA[cache_key]
        except Exception:
            cache_key = None

    partidos_cronicas = []
    archivos_tramo = set() if tramo_ida_vuelta else None
    if carpeta_ronda and tramo_ida_vuelta:
        partidos_por_tramo = _obtener_partidos_por_tramo_ida_vuelta(carpeta_ronda)
        if partidos_por_tramo:
            indice_tramo = 0 if tramo_ida_vuelta == "ida" else 1
            archivos_tramo.update({
                Path(partido.archivo_detalle).resolve()
                for partido in partidos_por_tramo[indice_tramo]
                if partido.archivo_detalle and Path(partido.archivo_detalle).is_file()
            })
    if carpeta_ronda and carpeta_ronda.exists():
        # Buscar archivos de partidos individuales (ej: ala_atm.txt, fcb_ath.txt)
        # Excluir archivos de ronda global tipo J1.txt o clasificacion.txt
        for p in carpeta_ronda.glob("*.txt"):
            if p.stem.lower() in (ronda_carpeta.lower(), "clasificacion", "posiciones", "totales"):
                continue
            # Asegurarse de que tenga formato de partido con guion bajo (eq1_eq2.txt)
            if "_" in p.stem:
                if archivos_tramo is not None and p.resolve() not in archivos_tramo:
                    continue
                try:
                    c = generar_cronica_partido(p, comp_slug, ronda_slug)
                    partidos_cronicas.append(c)
                except Exception as e:
                    print(f"Error parseando crónica de {p.name}: {e}")
                    continue

    if not partidos_cronicas:
        jornadas_disp = listar_ediciones_prensa(comp_slug)
        idx_act = next((i for i, j in enumerate(jornadas_disp) if j["clave"].lower() == ronda_slug.lower()), -1)
        j_prev = jornadas_disp[idx_act - 1] if idx_act > 0 else None
        j_next = jornadas_disp[idx_act + 1] if (idx_act != -1 and idx_act < len(jornadas_disp) - 1) else None
        return {
            "status": "error",
            "error": f"No se encontraron partidos jugados para {cfg['nombre']} en la ronda {ronda_slug}.",
            "competicion": comp_slug,
            "ronda": ronda_slug,
            "config": cfg,
            "jornadas_disponibles": jornadas_disp,
            "jornada_anterior": j_prev,
            "jornada_siguiente": j_next,
            "clubes_jornada": [],
        }

    # Clasificar cada partido en sus géneros narrativos
    for p in partidos_cronicas:
        p_generos = clasificar_generos_narrativos(p)
        p["generos"] = p_generos
        p["generos_str"] = " ".join(p_generos)
        p["generos_badges"] = [GENEROS_NARRATIVOS_CONFIG[g] for g in p_generos if g in GENEROS_NARRATIVOS_CONFIG]

    conteo_generos = {
        "todos": len(partidos_cronicas),
        "goleadas": sum(1 for p in partidos_cronicas if "goleadas" in p.get("generos", [])),
        "remontadas": sum(1 for p in partidos_cronicas if "remontadas" in p.get("generos", [])),
        "agonicos": sum(1 for p in partidos_cronicas if "agonicos" in p.get("generos", [])),
        "cerrojos": sum(1 for p in partidos_cronicas if "cerrojos" in p.get("generos", [])),
        "tension": sum(1 for p in partidos_cronicas if "tension" in p.get("generos", [])),
    }

    # Ordenar partidos por drama_score descendente para elegir la Portada Principal
    partidos_cronicas.sort(key=lambda x: (x["drama"]["drama_score"], x["local"]["goles"] + x["visitante"]["goles"]), reverse=True)
    portada_partido = partidos_cronicas[0]
    resto_partidos = partidos_cronicas[1:]

    # El Termómetro de la Jornada
    victorias = [
        partido for partido in partidos_cronicas
        if partido["drama"]["ganador"] in ("local", "visitante")
    ]
    if victorias:
        mejor_victoria = max(
            victorias,
            key=lambda partido: abs(partido["local"]["goles"] - partido["visitante"]["goles"])
        )
        if mejor_victoria["drama"]["ganador"] == "local":
            eq_subidon = mejor_victoria["local"]
            rival_subidon = mejor_victoria["visitante"]
        else:
            eq_subidon = mejor_victoria["visitante"]
            rival_subidon = mejor_victoria["local"]

        marcador_amplio = f"{eq_subidon['goles']}-{rival_subidon['goles']}"
        subidon = {
            "id": eq_subidon.get("id"),
            "equipo": eq_subidon["nombre"],
            "escudo": eq_subidon["escudo"],
            "rival": rival_subidon["nombre"],
            "marcador": marcador_amplio,
            "motivo": f"Venció {marcador_amplio} a {rival_subidon['nombre']}, la mayor diferencia de la fecha.",
            "etiqueta": "Victoria más amplia"
        }
        batacazo = {
            "id": rival_subidon.get("id"),
            "equipo": rival_subidon["nombre"],
            "escudo": rival_subidon["escudo"],
            "motivo": f"Perdió {marcador_amplio} ante {eq_subidon['nombre']}, el margen más amplio de la fecha.",
            "etiqueta": "Mayor derrota"
        }
    else:
        subidon = {
            "id": "",
            "equipo": "Sin victorias",
            "escudo": "",
            "motivo": "Todos los partidos de la fecha terminaron en empate.",
            "etiqueta": "Balance de la fecha"
        }
        batacazo = {
            "id": "",
            "equipo": "Sin derrotas",
            "escudo": "",
            "motivo": "Ningún equipo perdió en esta fecha.",
            "etiqueta": "Balance de la fecha"
        }

    # 3. El Balón de Oro de la Jornada (Mejor MVP general)
    todos_mvps = [p["mvp"] for p in partidos_cronicas if p.get("mvp")]
    todos_mvps.sort(key=lambda m: (m.get("goles", 0) * 10 + m.get("asistencias", 0) * 5 + m.get("paradas", 0) * 3), reverse=True)
    balon_oro = todos_mvps[0] if todos_mvps else portada_partido["mvp"]

    # 4. La Polémica de la Jornada: Partido con más tarjetas o rojas
    partido_polemica = max(partidos_cronicas, key=lambda x: (len(x.get("villano") or {}) * 10 + x["local"]["faltas"] + x["visitante"]["faltas"]))
    total_faltas = partido_polemica['local']['faltas'] + partido_polemica['visitante']['faltas']
    polemica = {
        "partido": f"{partido_polemica['local']['nombre']} vs {partido_polemica['visitante']['nombre']}",
        "marcador": f"{partido_polemica['local']['goles']} - {partido_polemica['visitante']['goles']}",
        "local_id": partido_polemica['local']['id'],
        "vis_id": partido_polemica['visitante']['id'],
        "local_escudo": partido_polemica['local']['escudo'],
        "vis_escudo": partido_polemica['visitante']['escudo'],
        "faltas": total_faltas,
        "motivo": f"{total_faltas} faltas registradas y alta fricción sobre el césped.",
        "etiqueta": "La Polémica"
    }

    # Rueda de prensa destacada de la portada
    rueda_destacada = portada_partido["ruedas_prensa"]["entrenador_local"] if portada_partido["drama"]["ganador"] == "local" else portada_partido["ruedas_prensa"]["entrenador_visitante"]

    ronda_limpia = formatear_nombre_ronda(ronda_slug)
    edicion_num = extraer_numero_edicion(ronda_slug)
    total_goles = sum(p["local"]["goles"] + p["visitante"]["goles"] for p in partidos_cronicas)

    cintillo_resultados = [
        {
            "local": p["local"]["nombre"],
            "vis": p["visitante"]["nombre"],
            "local_id": p["local"]["id"],
            "vis_id": p["visitante"]["id"],
            "local_escudo": p["local"]["escudo"],
            "vis_escudo": p["visitante"]["escudo"],
            "goles_l": p["local"]["goles"],
            "goles_v": p["visitante"]["goles"],
            "slug": p["archivo_slug"],
            "es_prorroga": p.get("es_prorroga", False),
            "es_penaltis": p.get("es_penaltis", False),
            "pen_l": p.get("penaltis_l", 0),
            "pen_v": p.get("penaltis_v", 0),
            "res_tag": p.get("resolucion_tag", ""),
            "clasificado_id": p.get("clasificado_id"),
            "clasificado_nom": p.get("clasificado_nom"),
        }
        for p in partidos_cronicas
    ]

    # 5. El Once Ideal de la Jornada (TOTW) y Míster de la Jornada
    mister_jornada = seleccionar_mister_de_la_jornada(partidos_cronicas)
    once_ideal = None
    try:
        from core.awards_service import calcular_once_ideal_jornada
        totw_raw = calcular_once_ideal_jornada(comp_slug, ronda_slug)
        if totw_raw and totw_raw.get("titulares"):
            for t in totw_raw["titulares"]:
                r = t.get("rating", 7.0)
                if r >= 9.0:
                    t["picas_display"] = "♠♠♠♠"
                    t["grade_class"] = "grade-legend"
                elif r >= 7.5:
                    t["picas_display"] = "♠♠♠"
                    t["grade_class"] = "grade-high"
                elif r >= 6.0:
                    t["picas_display"] = "♠♠"
                    t["grade_class"] = "grade-good"
                else:
                    t["picas_display"] = "♠"
                    t["grade_class"] = "grade-pass"
            for s in totw_raw.get("suplentes", []):
                r = s.get("rating", 7.0)
                if r >= 9.0:
                    s["picas_display"] = "♠♠♠♠"
                    s["grade_class"] = "grade-legend"
                elif r >= 7.5:
                    s["picas_display"] = "♠♠♠"
                    s["grade_class"] = "grade-high"
                else:
                    s["picas_display"] = "♠♠"
                    s["grade_class"] = "grade-good"

            conteo_clubes = Counter(t["club_nombre"] for t in totw_raw["titulares"])
            distribucion_clubes = [{"club": c, "total": cnt} for c, cnt in conteo_clubes.most_common(5)]

            once_ideal = {
                "titulares": totw_raw["titulares"],
                "suplentes": totw_raw.get("suplentes", []),
                "mvp": totw_raw.get("mvp"),
                "mister": mister_jornada,
                "distribucion_clubes": distribucion_clubes,
            }
    except Exception as e:
        print(f"Error generando once ideal para prensa: {e}")
        once_ideal = None

    es_ronda_liga = bool(cfg.get("es_liga", True) and ronda_slug.upper().startswith("J") and ronda_slug[1:].isdigit())
    es_liga = es_ronda_liga
    tabla_clasificacion = generar_tabla_clasificacion_jornada(comp_slug, ronda_slug, cfg) if es_liga else None
    cuadro_copa = generar_cuadro_copa(comp_slug, ronda_carpeta, cfg) if (not cfg.get("es_liga", True) or "rondas_orden" in cfg) else None
    cuadro_artilleros = generar_cuadro_artilleros_y_muros(comp_slug, ronda_slug, partidos_cronicas, cfg)
    editorial = generar_editorial_director(comp_slug, ronda_slug, partidos_cronicas, subidon, batacazo, balon_oro, tabla_clasificacion=tabla_clasificacion)
    previa_siguiente_jornada = None
    try:
        previa_siguiente_jornada = generar_previa_siguiente_jornada(comp_slug, ronda_slug, tabla_clasificacion, cfg)
    except Exception as e:
        print(f"Error generando previa siguiente jornada: {e}")

    # Nuevas Categorías Periodísticas (Punto 2)
    boletin_medico = None
    try:
        boletin_medico = generar_boletin_medico_y_disciplinario(partidos_cronicas, comp_slug)
    except Exception as e:
        print(f"Error generando boletin medico: {e}")

    pizarra_tactica = None
    try:
        pizarra_tactica = generar_revulsivo_y_pizarra_tactica(partidos_cronicas, portada_partido)
    except Exception as e:
        print(f"Error generando pizarra tactica: {e}")

    radar_cantera = None
    try:
        radar_cantera = generar_radar_cantera_sub21(partidos_cronicas, comp_slug)
    except Exception as e:
        print(f"Error generando radar cantera: {e}")

    ecos_grada = None
    try:
        ecos_grada = generar_ecos_de_la_grada(partidos_cronicas, {
            "subidon": subidon, "batacazo": batacazo, "balon_oro": balon_oro, "polemica": polemica
        }, portada_partido)
    except Exception as e:
        print(f"Error generando ecos de la grada: {e}")

    # Formatear fecha en español
    meses_es = {
        1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
        7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre"
    }
    now = datetime.now()
    fecha_edicion_es = f"{now.day} de {meses_es.get(now.month, 'Noviembre')} de {now.year}"

    # 6. Navegación Ágil de Jornadas (Anterior / Siguiente)
    jornadas_disp = listar_ediciones_prensa(comp_slug)
    idx_actual = next((i for i, j in enumerate(jornadas_disp) if j["clave"].lower() == ronda_slug.lower()), -1)
    jornada_anterior = jornadas_disp[idx_actual - 1] if idx_actual > 0 else None
    jornada_siguiente = jornadas_disp[idx_actual + 1] if (idx_actual != -1 and idx_actual < len(jornadas_disp) - 1) else None

    # 7. Filtro Rápido por Club (Cinta de Escudos de la Jornada)
    portada_slug = portada_partido.get("archivo_slug")
    clubes_jornada = []
    for p in partidos_cronicas:
        gl = p["local"]["goles"]
        gv = p["visitante"]["goles"]
        res_l = "G" if gl > gv else ("P" if gl < gv else "E")
        res_v = "G" if gv > gl else ("P" if gv < gl else "E")
        es_portada = (p.get("archivo_slug") == portada_slug)
        es_elim = p.get("es_eliminatoria", False)
        clasif_id = p.get("clasificado_id")
        clasif_l = (clasif_id == p["local"]["id"]) if (es_elim and clasif_id) else None
        clasif_v = (clasif_id == p["visitante"]["id"]) if (es_elim and clasif_id) else None
        
        clubes_jornada.append({
            "id": p["local"]["id"],
            "nombre": p["local"]["nombre"],
            "escudo": p["local"]["escudo"],
            "partido_slug": p["archivo_slug"],
            "rival_nombre": p["visitante"]["nombre"],
            "goles_favor": gl,
            "goles_contra": gv,
            "marcador": f"{gl}-{gv}",
            "resultado": res_l,
            "es_portada": es_portada,
            "es_eliminatoria": es_elim,
            "clasificado": clasif_l,
            "resolucion_tag": p.get("resolucion_tag", ""),
        })
        clubes_jornada.append({
            "id": p["visitante"]["id"],
            "nombre": p["visitante"]["nombre"],
            "escudo": p["visitante"]["escudo"],
            "partido_slug": p["archivo_slug"],
            "rival_nombre": p["local"]["nombre"],
            "goles_favor": gv,
            "goles_contra": gl,
            "marcador": f"{gl}-{gv}",
            "resultado": res_v,
            "es_portada": es_portada,
            "es_eliminatoria": es_elim,
            "clasificado": clasif_v,
            "resolucion_tag": p.get("resolucion_tag", ""),
        })

    clubes_jornada.sort(key=lambda x: x["nombre"])

    resultado_diario = {
        "status": "ok",
        "competicion": comp_slug,
        "competicion_nombre": cfg["nombre"],
        "competicion_color": cfg["color"],
        "es_liga": es_liga,
        "ronda": ronda_slug,
        "ronda_limpia": ronda_limpia,
        "ronda_etiqueta": ronda_limpia,
        "edicion_numero": edicion_num,
        "fecha_edicion": fecha_edicion_es,
        "portada": portada_partido,
        "resto_partidos": resto_partidos,
        "todos_partidos": partidos_cronicas,
        "cintillo_resultados": cintillo_resultados,
        "total_goles": total_goles,
        "editorial_director": editorial,
        "termometro": {
            "subidon": subidon,
            "batacazo": batacazo,
            "balon_oro": balon_oro,
            "polemica": polemica
        },
        "rueda_destacada": rueda_destacada,
        "jornadas_disponibles": jornadas_disp,
        "jornada_anterior": jornada_anterior,
        "jornada_siguiente": jornada_siguiente,
        "clubes_jornada": clubes_jornada,
        "total_partidos": len(partidos_cronicas),
        "conteo_generos": conteo_generos,
        "once_ideal": once_ideal,
        "mister_jornada": mister_jornada,
        "tabla_clasificacion": tabla_clasificacion,
        "cuadro_copa": cuadro_copa,
        "cuadro_artilleros": cuadro_artilleros,
        "previa_siguiente_jornada": previa_siguiente_jornada,
        "boletin_medico": boletin_medico,
        "pizarra_tactica": pizarra_tactica,
        "radar_cantera": radar_cantera,
        "ecos_grada": ecos_grada,
    }
    if cache_key:
        _CACHE_DIARIO_JORNADA[cache_key] = resultado_diario
    return resultado_diario

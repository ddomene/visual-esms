import os, re

# Diccionarios dinámicos de clubes (vacíos por defecto en modo en blanco;
# se poblan automáticamente desde data/equipos_custom.json vía core/team_service.py)
EQUIPOS: dict[str, str] = {}


def traducir_equipos(nombre_archivo):
    # Limpiar la entrada y quitar ".txt" si existe
    clave = str(nombre_archivo or "").lower().replace(".txt", "").strip()
    if clave in equipos_liga:
        return equipos_liga[clave].get("nombre", nombre_archivo)
    return EQUIPOS.get(clave, nombre_archivo)  # Devuelve original si no lo encuentra


RE_TACTICA_INDECIDA = re.compile(
    r"(?:\b|^)(?:(?:\d+\s*-\s*)+\d+|\b\d{3,5})\s*T\b",
    re.IGNORECASE
)


def es_tactica_indebida(tactica_str: str) -> bool:
    """
    Comprueba si un texto o formación táctica corresponde a alineación indebida (termina en 'T').
    Ejemplos: '4-4-2 T', '442T', '442 T', '4-4-2T', '5-3-2 T', '532T', '4-1-2-1-2 T', '4231T'.
    """
    if not tactica_str:
        return False
    return bool(RE_TACTICA_INDECIDA.search(str(tactica_str).strip()))


def limpiar_texto_indebida(s: str) -> str:
    """
    Elimina menciones a 'alineación indebida' / 'indebida', marcadores de sanción (3-0 / 0-3)
    y formaciones de sanción ('442T', '4-4-2 T') de un nombre de equipo o texto.
    """
    if not s:
        return ""
    res = s
    res = re.sub(r"[\(\[][^\)\]]*indebid[^\)\]]*[\)\]]", " ", res, flags=re.IGNORECASE)
    res = re.sub(
        r"\b(?:por\s+)?(?:sanci[oó]n\s+(?:de\s+|por\s+)?)?(?:alineaci[oó]n\s+)?indebid[ao]s?(?:\s*[:\-]?\s*[03]\s*-\s*[03])?\b",
        " ",
        res,
        flags=re.IGNORECASE
    )
    res = re.sub(
        r"\b[03]\s*-\s*[03]\s*(?:por\s+)?(?:sanci[oó]n\s+(?:de\s+|por\s+)?)?(?:alineaci[oó]n\s+)?indebid[ao]s?\b",
        " ",
        res,
        flags=re.IGNORECASE
    )
    # Limpiar también formaciones terminadas en T entre paréntesis o sueltas en nombres
    res = re.sub(r"[\(\[][^\)\]]*(?:(?:\d+\s*-\s*)+\d+|\b\d{3,5})\s*T[^\)\]]*[\)\]]", " ", res, flags=re.IGNORECASE)
    res = re.sub(r"\b(?:(?:\d+\s*-\s*)+\d+|\b\d{3,5})\s*T\b", " ", res, flags=re.IGNORECASE)
    res = re.sub(r"\s+", " ", res).strip(" -:|,()[]")
    return res.strip()


def normalizar_nombre_equipo(s: str) -> str:
    import unicodedata
    if not s:
        return ""
    s = limpiar_texto_indebida(s)
    s = s.lower().replace('\ufffd', 'e')
    n = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in n if not unicodedata.combining(c)).strip()


_GENERIC_CLUB_STOPWORDS = frozenset({
    "club", "real", "deportivo", "atletico", "sporting", "union", "futbol",
    "football", "fc", "cf", "cd", "ud", "sd", "rc", "rcd", "ad", "ca", "sad",
    "de", "del", "la", "las", "los", "el", "en", "y",
})


def nombre_a_abreviatura(nombre: str) -> str | None:
    if not nombre:
        return None
    nombre_limpio = limpiar_texto_indebida(nombre)
    if not nombre_limpio:
        return None

    # 1. Coincidencia exacta por nombre o clave en clubes activos
    equipos_invertido = {v: k for k, v in EQUIPOS.items()}
    if nombre_limpio in equipos_invertido:
        return equipos_invertido[nombre_limpio]

    norm = normalizar_nombre_equipo(nombre_limpio)
    if not norm:
        return None
    if norm in EQUIPOS:
        return norm

    # 2. Comparación normalizada exacta contra EQUIPOS y equipos_liga
    mapa_activo: dict[str, str] = dict(EQUIPOS)
    for cod, info in equipos_liga.items():
        if cod != "lib" and cod not in mapa_activo:
            mapa_activo[cod] = info.get("nombre", cod)

    for cod, nom_oficial in mapa_activo.items():
        if normalizar_nombre_equipo(nom_oficial) == norm:
            return cod

    # 3. Coincidencia por tokens distintivos dentro de los clubes registrados
    norm_tokens = [t for t in re.split(r"[^a-z0-9]+", norm) if len(t) >= 3 and t not in _GENERIC_CLUB_STOPWORDS]
    best_cod = None
    best_score = 0
    for cod, nom_oficial in mapa_activo.items():
        of_norm = normalizar_nombre_equipo(nom_oficial)
        if not of_norm:
            continue
        if norm in of_norm or of_norm in norm:
            score = min(len(norm), len(of_norm)) + 10
            if score > best_score:
                best_score = score
                best_cod = cod
            continue
        of_tokens = {t for t in re.split(r"[^a-z0-9]+", of_norm) if len(t) >= 3 and t not in _GENERIC_CLUB_STOPWORDS}
        overlap = sum(len(t) for t in norm_tokens if t in of_tokens)
        if overlap > best_score:
            best_score = overlap
            best_cod = cod

    return best_cod


def _equipo_mencionado_en_fragmento(fragmento: str, cod: str | None) -> bool:
    if not fragmento or not cod:
        return False
    import unicodedata
    s = fragmento.lower().replace('\ufffd', 'e')
    norm = ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))
    c_low = cod.lower()
    if re.search(rf"\b{re.escape(c_low)}\b", norm):
        return True
    nom_oficial = EQUIPOS.get(c_low) or (equipos_liga.get(c_low) or {}).get("nombre", "")
    if nom_oficial:
        of_norm = normalizar_nombre_equipo(nom_oficial)
        if of_norm and of_norm in norm:
            return True
        tokens = [t for t in re.split(r"[^a-z0-9]+", of_norm) if len(t) >= 4 and t not in _GENERIC_CLUB_STOPWORDS]
        for tok in tokens:
            if re.search(rf"\b{re.escape(tok)}", norm):
                return True
    return False


def detectar_indebida_linea(
    linea: str,
    cod_local: str | None = None,
    cod_visitante: str | None = None
) -> str | None:
    """
    Analiza una línea que pueda contener 'indebida' y devuelve qué equipo cometió
    la alineación indebida: 'local', 'visitante' o None.
    Reglas:
    - Si se menciona explícitamente un equipo junto a 'indebida' (ej: 'Real Oviedo indebida',
      'Spoiler: A vs B (Indebida A)'), ese equipo es el infractor ('local' o 'visitante').
    - Si aparece 'indebida' con '3-0' (gana local -> infractor es 'visitante')
      o '0-3' (gana visitante -> infractor es 'local').
    - Si 'indebida' aparece a la izquierda o derecha del separador del partido ('vs' o marcador),
      se asigna al equipo de ese lado.
    """
    if not linea or "indebid" not in linea.lower():
        return None

    # 1. Subcláusulas delimitadas por paréntesis, corchetes, ':', '|', ','
    # (NO dividir por ' - ' ni 'vs' aquí para evitar partir títulos como 'Sevilla - Castellon INDEBIDA 0-3:')
    subclausulas = re.split(
        r"[\(\)\[\]:,|]",
        linea,
        flags=re.IGNORECASE
    )
    for sub in subclausulas:
        if "indebid" not in sub.lower():
            continue
        tiene_loc = _equipo_mencionado_en_fragmento(sub, cod_local)
        tiene_vis = _equipo_mencionado_en_fragmento(sub, cod_visitante)
        if tiene_loc and not tiene_vis:
            return "local"
        if tiene_vis and not tiene_loc:
            return "visitante"
        cod_sub = nombre_a_abreviatura(sub)
        if cod_sub:
            if cod_local and cod_sub == cod_local and cod_sub != cod_visitante:
                return "local"
            if cod_visitante and cod_sub == cod_visitante and cod_sub != cod_local:
                return "visitante"

    # 2. ¿La línea entera menciona únicamente a uno de los dos equipos?
    tiene_loc_total = _equipo_mencionado_en_fragmento(linea, cod_local)
    tiene_vis_total = _equipo_mencionado_en_fragmento(linea, cod_visitante)
    if tiene_loc_total and not tiene_vis_total:
        return "local"
    if tiene_vis_total and not tiene_loc_total:
        return "visitante"

    # Si tenemos cod_local y cod_visitante pero ninguno de los dos aparece en la línea,
    # verificar que la línea no esté mencionando a OTRO equipo distinto de la liga.
    if (cod_local or cod_visitante) and not tiene_loc_total and not tiene_vis_total:
        for otro_cod in EQUIPOS:
            if otro_cod in (cod_local, cod_visitante):
                continue
            if _equipo_mencionado_en_fragmento(linea, otro_cod):
                return None

    # 3. ¿Hay un marcador explícito 3-0 o 0-3 en la línea?
    m_30 = re.search(r"\b([03])\s*-\s*([03])\b", linea)
    if m_30:
        g1, g2 = int(m_30.group(1)), int(m_30.group(2))
        antes_30 = linea[:m_30.start()]
        despues_30 = linea[m_30.end():]
        es_separador_con_indebida_local = (
            tiene_loc_total and tiene_vis_total
            and _equipo_mencionado_en_fragmento(antes_30, cod_local)
            and _equipo_mencionado_en_fragmento(despues_30, cod_visitante)
            and "indebid" in antes_30.lower()
            and "indebid" not in despues_30.lower()
        )
        if es_separador_con_indebida_local:
            return "local"
        if g1 == 3 and g2 == 0:
            return "visitante"
        if g1 == 0 and g2 == 3:
            return "local"

    # 4. Si ambos equipos están en la línea separados por marcador o 'vs' o ' - ':
    m_sep = re.search(r"(\s+\d+\s*-\s*\d+\s+|\bvs\.?\b|\s+-\s+)", linea, flags=re.IGNORECASE)
    if m_sep:
        izq = linea[:m_sep.start()]
        der = linea[m_sep.end():]
        ind_izq = "indebid" in izq.lower()
        ind_der = "indebid" in der.lower()
        if ind_izq and not ind_der:
            return "local"
        if ind_der and not ind_izq:
            return "visitante"

    return None


def detectar_indebida_por_tactica(
    textos: list[str] | str,
    cod_local: str | None = None,
    cod_visitante: str | None = None
) -> str | None:
    """
    Detecta alineación indebida buscando formaciones que terminen en 'T' (ej: '4-4-2 T', '442T').
    Soporta:
    1. Líneas de táctica ESMS con separador '|' (ej: '4-4-2 T | 4-1-2-2-1 P' o '442T | 433').
    2. Subcláusulas o líneas que asocien un club específico con una formación 'T'
       (ej: 'Eibar 442T', 'Girona (4-4-2 T)').
    3. Líneas de dos equipos con separador 'vs' o '-' donde uno de los lados porta formación 'T'.
    Devuelve 'local', 'visitante' o None.
    """
    if not textos:
        return None

    if isinstance(textos, str):
        lineas = textos.splitlines()
    else:
        lineas = []
        for t in (textos or []):
            if t:
                lineas.extend(t.splitlines())

    for l in lineas:
        s = l.strip()
        if not s or not RE_TACTICA_INDECIDA.search(s):
            continue

        # 1. Separador '|' típico de ESMS (Local | Visitante)
        if "|" in s:
            partes = s.split("|", 1)
            t_loc = bool(RE_TACTICA_INDECIDA.search(partes[0].strip()))
            t_vis = bool(RE_TACTICA_INDECIDA.search(partes[1].strip()))
            if t_loc and not t_vis:
                return "local"
            if t_vis and not t_loc:
                return "visitante"

        # 2. Subcláusulas delimitadas por paréntesis, corchetes, ':', '|', ','
        subclausulas = re.split(r"[\(\)\[\]:,|]", s)
        for sub in subclausulas:
            sub = sub.strip()
            if not RE_TACTICA_INDECIDA.search(sub):
                continue
            tiene_loc = _equipo_mencionado_en_fragmento(sub, cod_local)
            tiene_vis = _equipo_mencionado_en_fragmento(sub, cod_visitante)
            if tiene_loc and not tiene_vis:
                return "local"
            if tiene_vis and not tiene_loc:
                return "visitante"
            cod_sub = nombre_a_abreviatura(sub)
            if cod_sub:
                if cod_local and cod_sub == cod_local and cod_sub != cod_visitante:
                    return "local"
                if cod_visitante and cod_sub == cod_visitante and cod_sub != cod_local:
                    return "visitante"

        # 3. Línea que menciona únicamente a uno de los dos equipos junto a la formación 'T'
        tiene_loc_total = _equipo_mencionado_en_fragmento(s, cod_local)
        tiene_vis_total = _equipo_mencionado_en_fragmento(s, cod_visitante)
        if tiene_loc_total and not tiene_vis_total:
            return "local"
        if tiene_vis_total and not tiene_loc_total:
            return "visitante"

        # 4. Ambos equipos en la línea con separador 'vs' o ' - '
        m_sep = re.search(r"(\s+\d+\s*-\s*\d+\s+|\bvs\.?\b|\s+-\s+)", s, flags=re.IGNORECASE)
        if m_sep:
            izq = s[:m_sep.start()]
            der = s[m_sep.end():]
            t_izq = bool(RE_TACTICA_INDECIDA.search(izq))
            t_der = bool(RE_TACTICA_INDECIDA.search(der))
            if t_izq and not t_der:
                if _equipo_mencionado_en_fragmento(izq, cod_local) or not _equipo_mencionado_en_fragmento(izq, cod_visitante):
                    return "local"
            if t_der and not t_izq:
                if _equipo_mencionado_en_fragmento(der, cod_visitante) or not _equipo_mencionado_en_fragmento(der, cod_local):
                    return "visitante"

    return None


def detectar_indebida_partido(
    textos: list[str] | str,
    cod_local: str | None = None,
    cod_visitante: str | None = None
) -> str | None:
    """
    Recorre una lista de líneas o textos asociados a un partido y devuelve
    'local', 'visitante' o None si se detecta alineación indebida.
    Detecta tanto por texto explícito/sanción como por formación táctica terminada en 'T' (ej: '4-4-2 T', '442T').
    """
    if isinstance(textos, str):
        lineas = textos.splitlines()
    else:
        lineas = []
        for t in (textos or []):
            if t:
                lineas.extend(t.splitlines())

    # 1. Detección por táctica terminada en 'T' (4-4-2 T, 442T, etc.) en el acta ESMS
    res_tactica = detectar_indebida_por_tactica(lineas, cod_local, cod_visitante)
    if res_tactica in ("local", "visitante"):
        return res_tactica

    # 2. Detección por texto explícito de 'indebida' / resultado sanción
    for l in lineas:
        res = detectar_indebida_linea(l, cod_local, cod_visitante)
        if res in ("local", "visitante"):
            return res

    return None


def aplicar_regla_indebida(
    goles_local: int,
    goles_visitante: int,
    infractor: str | None
) -> tuple[int, int]:
    """
    Aplica la norma oficial de alineación indebida:
    - Pierde 0-3 el equipo que haya tenido la indebida (3-0 si el infractor es visitante,
      0-3 si el infractor es local).
    - Si el resultado real del partido es aún mayor a favor del equipo inocente,
      se mantiene dicho resultado.
    """
    if infractor == "local":
        diff_vis = goles_visitante - goles_local
        if diff_vis > 3 or (diff_vis == 3 and goles_visitante > 3):
            return goles_local, goles_visitante
        return 0, 3
    elif infractor == "visitante":
        diff_loc = goles_local - goles_visitante
        if diff_loc > 3 or (diff_loc == 3 and goles_local > 3):
            return goles_local, goles_visitante
        return 3, 0
    return goles_local, goles_visitante


def extraer_marcador_linea_resumen(
    linea: str,
    infractor_externo: str | None = None
) -> tuple[str, int, int, str, bool, str | None] | None:
    """
    Parsea la primera línea de un bloque de resumen ESMS o resultado final,
    soportando que contenga 'indebida', '(indebida 3-0)', etc.
    Devuelve: (nombre_local_limpio, goles_local, goles_visitante, nombre_visitante_limpio, prorroga_aet, infractor)
    """
    if not linea or not linea.strip():
        return None

    s = linea.strip()
    todos_marcadores = re.findall(r"\d+\s*-\s*\d+", s)
    s_para_parseo = s
    if len(todos_marcadores) >= 2 and "indebid" in s.lower():
        s_para_parseo = re.sub(r"[\(\[][^\)\]]*indebid[^\)\]]*[\)\]]", " ", s_para_parseo, flags=re.IGNORECASE)
        s_para_parseo = re.sub(
            r"\b(?:por\s+)?(?:alineaci[oó]n\s+)?indebid[ao]s?\s*[:\-]?\s*[03]\s*-\s*[03]\b",
            " ",
            s_para_parseo,
            flags=re.IGNORECASE
        )
        s_para_parseo = re.sub(
            r"\b[03]\s*-\s*[03]\s*(?:por\s+)?(?:alineaci[oó]n\s+)?indebid[ao]s?\b",
            " ",
            s_para_parseo,
            flags=re.IGNORECASE
        )
        s_para_parseo = re.sub(r"\s+", " ", s_para_parseo).strip()

    patron = re.compile(r"^(.*?)\s+(\d+)\s*-\s*(\d+)\s+(.*?)(?:\s+(AET))?$", re.IGNORECASE)
    m = patron.match(s_para_parseo)
    if not m:
        return None

    loc_raw = m.group(1).strip()
    gl_raw = int(m.group(2))
    gv_raw = int(m.group(3))
    vis_raw = m.group(4).strip()
    aet = bool(m.group(5))

    if re.search(r"\bAET\b", vis_raw, flags=re.IGNORECASE):
        aet = True
        vis_raw = re.sub(r"\bAET\b", "", vis_raw, flags=re.IGNORECASE).strip()

    cod_loc = nombre_a_abreviatura(loc_raw)
    cod_vis = nombre_a_abreviatura(vis_raw)

    infractor = (
        detectar_indebida_linea(s, cod_loc, cod_vis)
        or detectar_indebida_por_tactica([s], cod_loc, cod_vis)
        or infractor_externo
    )

    loc_limpio = limpiar_texto_indebida(loc_raw)
    vis_limpio = limpiar_texto_indebida(vis_raw)

    if not loc_limpio and cod_loc in EQUIPOS:
        loc_limpio = EQUIPOS[cod_loc]
    if not vis_limpio and cod_vis in EQUIPOS:
        vis_limpio = EQUIPOS[cod_vis]

    gl_final, gv_final = aplicar_regla_indebida(gl_raw, gv_raw, infractor)
    if infractor in ("local", "visitante"):
        aet = False

    return loc_limpio, gl_final, gv_final, vis_limpio, aet, infractor


# ========================================================================
# 🌍 BASE DE DATOS DE PAÍSES
# Incluye ISO2, ISO3 y nombres comunes (200+ países)
# ========================================================================

PAISES = {
    "AFG": "AF", "AFGHANISTAN": "AF",
    "ALB": "AL", "ALBANIA": "AL",
    "DZA": "DZ", "ALGERIA": "DZ",
    "AND": "AD", "ANDORRA": "AD",
    "ANG": "AO", "ANGOLA": "AO",
    "ARG": "AR", "ARGENTINA": "AR",
    "ARM": "AM", "ARMENIA": "AM",
    "AUS": "AU", "AUSTRALIA": "AU",
    "AUT": "AT", "AUSTRIA": "AT",
    "DEU": "DE", "GERMANY": "DE",
    "BEL": "BE", "BELGIUM": "BE",
    "BOL": "BO", "BOLIVIA": "BO",
    "BRA": "BR", "BRASIL": "BR", "BRAZIL": "BR",
    "CAN": "CA", "CANADA": "CA",
    "SUI": "CH", "SWITZERLAND": "CH",
    "CAM": "CM", "CAMEROON": "CM",
    "CHL": "CL", "CHILE": "CL",
    "CHN": "CN", "CHINA": "CN",
    "COL": "CO", "COLOMBIA": "CO",
    "CRI": "CR", "COSTA RICA": "CR",
    "CMA": "CI", "COSTA DE MARFIL": "CI",
    "CUB": "CU", "CUBA": "CU",
    "RCH": "CZ", "CZECH": "CZ",
    "ALE": "DE", "GER": "DE", "GERMANY": "DE",
    "DIN": "DK", "DENMARK": "DK",
    "ECU": "EC", "ECUADOR": "EC",
    "EGY": "EG", "EGYPT": "EG",
    "ESP": "ES", "ES": "ES", "ESPANA": "ES", "SPAIN": "ES", "esp": "ES",
    "EST": "EE", "ESTONIA": "EE",
    "FIN": "FI", "FINLAND": "FI",
    "FRA": "FR", "FRANCE": "FR",
    "ING": "GB", "UK": "GB", "ENG": "GB", "BRITAIN": "GB",
    "GEO": "GE", "GEORGIA": "GE",
    "GHA": "GH", "GHANA": "GH",
    "GUI": "GN", "GUINEA": "GN",
    "GAM": "GM", "GAMBIA": "GM",
    "GBN": "GW", "GUINEA-BISSAU": "GW",
    "GUY": "GY", "GUYANA": "GY",
    "KOS": "XK", "KOSOVO": "XK",
    "HKG": "HK", "HONG KONG": "HK",
    "HON": "HN", "HONDURAS": "HN",
    "GRE": "GR", "GREECE": "GR",
    "CRO": "HR", "CROATIA": "HR",
    "HUN": "HU", "HUNGARY": "HU",
    "CON": "CG", "CONGO": "CG",
    "IRL": "IE", "IRELAND": "IE",
    "IRQ": "IQ", "IRAQ": "IQ",
    "IRA": "IR", "IRAN": "IR",
    "ISL": "IS", "ICELAND": "IS",
    "ISR": "IL", "ISRAEL": "IL",
    "ITA": "IT", "ITALY": "IT",
    "JAP": "JP", "JAPAN": "JP",
    "KAZ": "KZ", "KAZAKHSTAN": "KZ",
    "KEN": "KE", "KENYA": "KE",
    "COR": "KR", "KOREA": "KR",
    "LBN": "LB", "LEBANON": "LB",
    "LBR": "LR", "LIBERIA": "LR",
    "LBY": "LY", "LIBYA": "LY",
    "MAL": "ML", "MALI": "ML",
    "MAR": "MA", "MOROCCO": "MA", "mar": "MA",
    "MEX": "MX", "MEXICO": "MX",
    "MON": "ME", "MONTENEGRO": "ME",
    "MOZ": "MZ", "MOZAMBIQUE": "MZ", "moz": "MZ",
    "NIG": "NG", "NIGERIA": "NG",
    "NLD": "NL", "NETHERLANDS": "NL", "HOL": "NL",
    "NOR": "NO", "NORWAY": "NO",
    "NZL": "NZ", "NEW ZEALAND": "NZ",
    "PER": "PE", "PERU": "PE",
    "PHL": "PH", "PHILIPPINES": "PH",
    "POL": "PL", "POLAND": "PL",
    "POR": "PT", "PORTUGAL": "PT", "por": "PT",
    "PAR": "PY", "PARAGUAY": "PY",
    "RUM": "RO", "ROMANIA": "RO",
    "RUS": "RU", "RUSSIA": "RU",
    "SEN": "SN", "SENEGAL": "SN",
    "SER": "RS", "SERBIA": "RS",
    "SWE": "SE", "SUE": "SE", "SWEDEN": "SE",
    "TUN": "TN", "TUNISIA": "TN",
    "TUR": "TR", "TURKEY": "TR",
    "UCR": "UA", "UKRAINE": "UA",
    "URU": "UY", "URUGUAY": "UY",
    "USA": "US", "UNITED STATES": "US", "EEUU": "US",
    "VEN": "VE", "VENEZUELA": "VE",
    "ZAF": "ZA", "SOUTH AFRICA": "ZA",
    "GUA": "GP", "GUADALUPE": "GP",
    "ESL": "SK", "ESLOVAQUIA": "SK",
    "SUR": "SR", "SURINAM": "SR",
    "CUR": "CW", "CURAZAO": "CW", "CURAÇAO": "CW", "CURAÇAO": "CW",
    "CAB": "CV", "CABO VERDE": "CV",
    "TOG": "TG", "TOGO": "TG",
    "MAC": "MK", "MACEDONIA DEL NORTE": "MK",
    "RDO": "DO", "REPUBLICA DOMINICANA": "DO",
    "DOM": "DO", "REPUBLICA DOMINICANA": "DO",
    "BOS": "BA", "BOSNIA": "BA",
    "ESC": "GB", "SCOTLAND": "SCT"
}

# convertir claves a uppercase
PAISES = {k.upper(): v for k, v in PAISES.items()}

# ========================================================================
# 🔍 Funciones de ayuda
# ========================================================================

def detectar_iso2(token):
    if not token:
        return None

    t = token.strip().replace(".", "").replace("_", "").upper()

    # si ya es ISO2
    if len(t) == 2:
        return t

    # si coincide con ISO3 o nombre
    return PAISES.get(t)


def flag_svg(iso2):
    if not iso2:
        return None
    iso = iso2.lower()
    return f"https://flagcdn.com/{iso}.svg"  # estilo Transfermarkt

def detectar_posicion(St, Tk, Ps, Sh):
    if St >= 5 and Tk == 1 and Ps == 1 and Sh == 1:
        return "GK"
    if Tk > Ps and Tk > Sh:
        return "DF"
    if Ps > Tk and Ps > Sh:
        if Tk >= 5:
            return "DM"
        if Sh >= 5:
            return "AM"
        return "MF"
    if Sh > Tk and Sh > Ps:
        return "FW"
    return "MF"


# Diccionario maestro de equipos (se puebla dinámicamente desde data/equipos_custom.json)
equipos_liga: dict[str, dict] = {
    "lib": {"nombre": "Agentes Libres", "color": "#005aa0", "division": 3},
}

COLORES_COPA = {
    "A":  "#00C853",  # Verde intenso
    "B":  "#64DD17",  # Verde claro
    "C":  "#AEEA00",  # Lima
    "D":  "#FFD600",  # Amarillo
    "E":  "#FFAB00",  # Ámbar
    "F":  "#FF6D00",  # Naranja
    "G":  "#FF3D00",  # Naranja rojizo
    "H":  "#D50000",  # Rojo
    "I":  "#8B0000"   # Rojo oscuro
}

COLORES_LIGA = {
    "A":  "#00C853",  # Verde intenso
    "B": "#64DD17",  # Verde claro
    "C": "#FFAB00",  # Ámbar
    "D": "#FF3D00",  # Naranja rojizo
    "D+": "#D50000"   # Rojo
}

COLORES_TIPO = {
    "Todos": "#4CAF50",        # verde
    "Intercambio": "#9C27B0",  # morado
    "Traspaso": "#4CAF50",     # verde (si lo usas igual que venta)
    "Cesion": "#2196F3",       # azul
    "Libres": "#FFEB3B",        # amarillo
    "Subastas": "#FF9800",      # naranja
    "Negativo": "#F44336",      # rojo
    "Draft": "#9E9E9E"         # gris
}

def color_tipo(tipo):
    return COLORES_TIPO.get(tipo, "#ffffff")

def leer_mercado():
    if not os.path.exists("traspasos.txt"):
        return []
    with open("traspasos.txt", "r", encoding="utf-8") as f:
        lineas = f.readlines()

    return [l.strip() for l in lineas if l.strip()]

def parse_linea(linea):
    p = linea.split("|")

    # protección contra líneas inválidas
    if not p[3].isdigit():
        return None

    return {
        "temporada": p[0],
        "momento": p[9],
        "posicion": p[1],
        "tipo": p[2],
        "color_tipo": color_tipo(p[2]),
        "coste": int(p[3]),
        "jugador": p[4],
        "edad": p[5],
        "nacionalidad": p[6],
        "origen": p[7],
        "destino": p[8]
    }

DIAS = {
    "Mon": "Lunes",
    "Tue": "Martes",
    "Wed": "Miércoles",
    "Thu": "Jueves",
    "Fri": "Viernes",
    "Sat": "Sábado",
    "Sun": "Domingo",
}

MESES = {
    "Jan": "Enero",
    "Feb": "Febrero",
    "Mar": "Marzo",
    "Apr": "Abril",
    "May": "Mayo",
    "Jun": "Junio",
    "Jul": "Julio",
    "Aug": "Agosto",
    "Sep": "Septiembre",
    "Oct": "Octubre",
    "Nov": "Noviembre",
    "Dec": "Diciembre",
}

def posicion_chip(pos):
    return {
        "GK": ("pos-gk"),
        "DF": ("pos-df"),
        "DM": ("pos-dm"),
        "MF": ("pos-mf"),
        "AM": ("pos-am"),
        "FW": ("pos-fw")
    }.get(pos, ("pos-unknown"))

import math
import re
import unicodedata
from pathlib import Path

from core.constants import detectar_posicion, equipos_liga, parse_linea
from core.parser_reporte.parser_reporte import ParserReporte
from core.season_service import get_active_season_id, get_season_info, season_path


MINUTOS_POR_DIVISION = {
    1: {31: 600, 32: 800, 33: 1000, 34: 1200, 35: 1500, 36: 1800},
    2: {33: 1000, 34: 1200, 35: 1500, 36: 1800},
}
BAJADA_CAMPO_POR_DIVISION = {
    1: {31: 500, 32: 800, 33: 1100, 34: 1400, 35: 1700, 36: 2000},
    2: {33: 1100, 34: 1400, 35: 1700, 36: 2000},
}
BAJADA_PORTEROS = {31: 0, 32: 100, 33: 200, 34: 300, 35: 400, 36: 500}
INGRESOS_JUBILACION = {
    5: 0.5,
    6: 1.0,
    7: 3.0,
    8: 5.5,
    9: 7.5,
    10: 10.0,
    11: 12.0,
    12: 14.0,
    13: 16.0,
    14: 18.0,
}
HABILIDADES = (("st", "ST", "kab"), ("tk", "TK", "tab"), ("ps", "PS", "pab"), ("sh", "SH", "sab"))
TIPOS_MERCADO_PRORRATEADOS = ("subasta", "recicl")


def _normalizar_nombre(nombre):
    nombre = unicodedata.normalize("NFD", str(nombre or ""))
    nombre = "".join(caracter for caracter in nombre if unicodedata.category(caracter) != "Mn")
    return re.sub(r"[\s_]+", "_", nombre.strip()).casefold()


def _entero(valor, campo, archivo):
    texto = str(valor).strip()
    if not texto.lstrip("-").isdigit():
        raise ValueError(f"Valor no válido para {campo} en {archivo}: {valor!r}")
    return int(texto)


def _leer_jugadores_plantilla(archivo, equipo_id, division):
    jugadores = []
    lineas = archivo.read_text(encoding="utf-8").splitlines()
    for numero_linea, linea in enumerate(lineas[2:], start=3):
        if not linea.strip():
            continue
        columnas = re.split(r"\s+", linea.strip())
        if len(columnas) < 12:
            raise ValueError(f"Fila incompleta en {archivo}:{numero_linea}")
        jugador = {
            "nombre": columnas[0],
            "edad": _entero(columnas[1], "edad", archivo),
            "st": _entero(columnas[3], "ST", archivo),
            "tk": _entero(columnas[4], "TK", archivo),
            "ps": _entero(columnas[5], "PS", archivo),
            "sh": _entero(columnas[6], "SH", archivo),
            "kab": _entero(columnas[8], "KAb", archivo),
            "tab": _entero(columnas[9], "TAb", archivo),
            "pab": _entero(columnas[10], "PAb", archivo),
            "sab": _entero(columnas[11], "SAb", archivo),
            "equipo_id": equipo_id,
            "equipo": equipos_liga[equipo_id].get("nombre", equipo_id.upper()),
            "division": division,
        }
        if jugador["edad"] < 31:
            continue

        jugador["posicion"] = detectar_posicion(jugador["st"], jugador["tk"], jugador["ps"], jugador["sh"])
        jugador["habilidad"], jugador["media_actual"], jugador["contador"], jugador["progreso_actual"] = max(
            (
                (nombre, jugador[nombre], contador, jugador[contador])
                for nombre, _, contador in HABILIDADES
            ),
            key=lambda habilidad: habilidad[1],
        )
        jugadores.append(jugador)
    return jugadores


def _ronda_actual(base_liga):
    rondas = []
    for carpeta in base_liga.iterdir() if base_liga.exists() else ():
        coincidencia = re.fullmatch(r"J(\d+)", carpeta.name, re.IGNORECASE)
        if coincidencia and carpeta.is_dir() and any(
            (carpeta / f"{equipo_id}.txt").is_file() for equipo_id in equipos_liga
        ):
            rondas.append(int(coincidencia.group(1)))
    return max(rondas, default=0)


def _ruta_plantilla(base_liga, equipo_id):
    rondas = []
    for carpeta in base_liga.iterdir() if base_liga.exists() else ():
        coincidencia = re.fullmatch(r"J(\d+)", carpeta.name, re.IGNORECASE)
        if coincidencia and carpeta.is_dir():
            archivo = carpeta / f"{equipo_id}.txt"
            if archivo.is_file():
                rondas.append((int(coincidencia.group(1)), archivo))
    return max(rondas, default=(0, None))[1]


def _leer_desglose_minutos_actas(base_competiciones):
    minutos_por_jugador = {}
    desglose_por_jugador = {}
    actas_leidas = 0
    codigos = {codigo.lower() for codigo in equipos_liga}
    parser = ParserReporte(equipos_liga)
    for archivo in base_competiciones.rglob("*.txt"):
        equipos = archivo.stem.lower().split("_")
        if len(equipos) != 2 or any(codigo not in codigos for codigo in equipos):
            continue
        reporte = parser.parsear(archivo)
        actas_leidas += 1
        relativa = archivo.relative_to(base_competiciones)
        comp_nombre = (relativa.parts[0] if relativa.parts else "").casefold()
        es_copa = any(
            k in comp_nombre
            for k in ("copa", "champions", "europa", "supercopa", "conf", "uefa", "federacion")
        )
        for jugador in reporte.jugadores:
            nombre = _normalizar_nombre(jugador.nombre)
            if not nombre:
                continue
            mins = max(0, jugador.minutos)
            minutos_por_jugador[nombre] = minutos_por_jugador.get(nombre, 0) + mins
            entry = desglose_por_jugador.setdefault(
                nombre,
                {"liga": 0, "copas": 0, "pj": 0, "pj_liga": 0, "pj_copas": 0},
            )
            if es_copa:
                entry["copas"] += mins
                if mins > 0:
                    entry["pj_copas"] += 1
            else:
                entry["liga"] += mins
                if mins > 0:
                    entry["pj_liga"] += 1
            if mins > 0:
                entry["pj"] += 1
    return minutos_por_jugador, actas_leidas, desglose_por_jugador


def _leer_minutos_actas(base_competiciones):
    minutos_por_jugador, actas_leidas, _ = _leer_desglose_minutos_actas(base_competiciones)
    return minutos_por_jugador, actas_leidas


def _ronda_de_operacion(momento, ronda_actual):
    coincidencia = re.search(r"\b(?:J|JORNADA)\s*(\d+)\b", str(momento or ""), re.IGNORECASE)
    return int(coincidencia.group(1)) if coincidencia else ronda_actual


def _operaciones_mercado(archivo, temporada, ronda_actual):
    operaciones = {}
    if not archivo.is_file():
        return operaciones
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        if len(linea.split("|")) < 10:
            continue
        operacion = parse_linea(linea)
        if not operacion or operacion["temporada"].upper() != temporada.upper():
            continue
        jugador = _normalizar_nombre(operacion["jugador"])
        if not jugador:
            continue
        destino = operacion["destino"].strip().lower()
        if destino == "atl":
            destino = "atm"
        operaciones[jugador] = {
            "tipo": operacion["tipo"],
            "destino": destino,
            "ronda": _ronda_de_operacion(operacion["momento"], ronda_actual),
        }
    return operaciones


def _aplicar_bajada(media, progreso, bajada):
    media_proyectada = media
    progreso_proyectado = progreso - bajada
    while progreso_proyectado < 0 and media_proyectada > 1:
        media_proyectada -= 1
        progreso_proyectado += 1000
    return media_proyectada, max(0, progreso_proyectado)


def _ingreso_jubilacion(media):
    media_tarifa = min(14, max(5, media))
    return INGRESOS_JUBILACION[media_tarifa]


def _construir_fila(
    jugador,
    minutos_jugados,
    operacion_mercado,
    ronda_actual,
    partidos_totales,
    desglose_minutos=None,
):
    edad = jugador["edad"]
    division = jugador["division"]
    es_portero = jugador["posicion"] == "GK"
    minutos_base = MINUTOS_POR_DIVISION[1 if es_portero else division].get(edad)
    bajada_base = (
        BAJADA_PORTEROS.get(edad)
        if es_portero
        else BAJADA_CAMPO_POR_DIVISION[division].get(edad)
    )
    ronda_mercado = None
    es_mercado = False
    if operacion_mercado and operacion_mercado["destino"] == jugador["equipo_id"]:
        tipo = str(operacion_mercado["tipo"]).casefold()
        es_mercado = any(marca in tipo for marca in TIPOS_MERCADO_PRORRATEADOS)
        if es_mercado:
            ronda_mercado = operacion_mercado["ronda"]

    minutos_requeridos = minutos_base
    if minutos_base is not None and es_mercado and partidos_totales > 0:
        partidos_restantes = max(0, partidos_totales - min(ronda_mercado, partidos_totales))
        minutos_requeridos = int(round(minutos_base * partidos_restantes / partidos_totales))

    porcentaje_cumplido = (
        min(100.0, minutos_jugados / minutos_requeridos * 100)
        if minutos_requeridos
        else 100.0
    )
    bajada_puntos = 0
    if minutos_requeridos and bajada_base and minutos_jugados < minutos_requeridos:
        deficit = 1 - (minutos_jugados / minutos_requeridos)
        proporcion_bajada = 1.0 if porcentaje_cumplido < 75 else deficit
        bajada_puntos = int(bajada_base * proporcion_bajada + 0.5)

    media_proyectada, progreso_proyectado = _aplicar_bajada(
        jugador["media_actual"],
        jugador["progreso_actual"],
        bajada_puntos,
    )
    edad_jubilacion = 38 if es_portero else 36
    jubilacion_edad = edad >= edad_jubilacion
    jubilacion_media = media_proyectada <= 5
    jubilado = jubilacion_edad or jubilacion_media

    if edad > edad_jubilacion:
        motivo_jubilacion = f"Edad fuera de rango ({edad}); revisar"
    elif jubilacion_edad and jubilacion_media:
        motivo_jubilacion = "Edad obligatoria y media ≤ 5"
    elif jubilacion_edad:
        motivo_jubilacion = "Edad obligatoria"
    elif jubilacion_media:
        motivo_jubilacion = "Media proyectada ≤ 5"
    else:
        motivo_jubilacion = ""

    if jubilado:
        estado = "jubilacion"
        ingreso = _ingreso_jubilacion(media_proyectada)
    elif bajada_puntos:
        estado = "bajada"
        ingreso = 0
    elif minutos_requeridos is not None and minutos_jugados < minutos_requeridos:
        estado = "minimo_pendiente"
        ingreso = 0
    elif minutos_requeridos is None:
        estado = "sin_normativa"
        ingreso = 0
    else:
        estado = "al_dia"
        ingreso = 0

    caida_media = max(0, jugador["media_actual"] - media_proyectada)
    minutos_pendientes = (
        max(0, minutos_requeridos - minutos_jugados)
        if minutos_requeridos is not None
        else 0
    )

    jornadas_restantes_eq = max(0, partidos_totales - ronda_actual)
    minutos_max_liga_restantes = jornadas_restantes_eq * 90

    umbral_75 = int(math.ceil(minutos_requeridos * 0.75)) if minutos_requeridos else None
    minutos_para_75 = max(0, umbral_75 - minutos_jugados) if umbral_75 is not None else 0
    partidos_90_para_100 = round(minutos_pendientes / 90.0, 1) if minutos_pendientes > 0 else 0.0
    partidos_90_para_75 = round(minutos_para_75 / 90.0, 1) if minutos_para_75 > 0 else 0.0

    # Calcular umbral exacto de minutos totales para NO perder punto entero de media
    umbral_salvar_media = 0
    if minutos_requeridos and bajada_base and bajada_base > jugador["progreso_actual"]:
        umbral_salvar_media = minutos_requeridos
        for m_test in range(umbral_75 or 0, minutos_requeridos + 1):
            pct_t = m_test / minutos_requeridos * 100.0
            prop_t = 1.0 if pct_t < 75.0 else (1.0 - m_test / minutos_requeridos)
            baj_t = int(bajada_base * prop_t + 0.5)
            if baj_t <= jugador["progreso_actual"]:
                umbral_salvar_media = m_test
                break
    minutos_para_salvar_media = max(0, umbral_salvar_media - minutos_jugados)
    partidos_90_salvar_media = round(minutos_para_salvar_media / 90.0, 1) if minutos_para_salvar_media > 0 else 0.0

    # Semáforo de viabilidad matemática de rescate
    if minutos_requeridos is None or not bajada_base:
        viabilidad_codigo = "exento"
        viabilidad_label = "Exento de bajada"
        viabilidad_sub = "Sin penalización por edad/división"
        viabilidad_tono = "neutral"
    elif minutos_jugados >= minutos_requeridos:
        viabilidad_codigo = "cumplido"
        viabilidad_label = "Cuota 100% cumplida"
        viabilidad_sub = "0 pts de penalización"
        viabilidad_tono = "ok"
    elif minutos_pendientes <= minutos_max_liga_restantes:
        viabilidad_codigo = "salvable_100"
        viabilidad_label = "Salvable al 100%"
        viabilidad_sub = f"Faltan {minutos_pendientes} min ({partidos_90_para_100} PJ a 90')"
        viabilidad_tono = "salvable"
    elif (caida_media > 0 and minutos_para_salvar_media <= minutos_max_liga_restantes) or (
        porcentaje_cumplido < 75.0 and minutos_para_75 <= minutos_max_liga_restantes
    ):
        viabilidad_codigo = "salvable_parcial"
        if caida_media > 0 and minutos_para_salvar_media <= minutos_max_liga_restantes:
            viabilidad_label = "Salvable punto de media"
            viabilidad_sub = f"Con +{minutos_para_salvar_media} min ({partidos_90_salvar_media} PJ) salva el {jugador['media_actual']} {jugador['habilidad'].upper()}"
        else:
            viabilidad_label = "Alcanza zona 75%"
            viabilidad_sub = f"Con +{minutos_para_75} min ({partidos_90_para_75} PJ) reduce castigo"
        viabilidad_tono = "parcial"
    elif porcentaje_cumplido >= 75.0:
        viabilidad_codigo = "zona_75"
        viabilidad_label = "Bajada reducida (≥75%)"
        viabilidad_sub = f"En tramo proporcional ({round(100 - porcentaje_cumplido, 1)}% castigo)"
        viabilidad_tono = "amber"
    else:
        viabilidad_codigo = "inevitable"
        viabilidad_label = "Bajada íntegra inevitable"
        if minutos_max_liga_restantes == 0:
            viabilidad_sub = f"Liga cerrada (faltaron {minutos_para_75} min para 75%)"
        else:
            viabilidad_sub = f"Faltan {minutos_para_75} min para 75% (máx. {minutos_max_liga_restantes} min Liga)"
        viabilidad_tono = "critical"

    ingreso_sin_bajada = _ingreso_jubilacion(jugador["media_actual"]) if jubilado else 0.0
    perdida_ingreso_jubilacion = round(max(0.0, ingreso_sin_bajada - ingreso), 1)
    jubilacion_evitable = bool(jubilacion_media and not jubilacion_edad)

    desg = desglose_minutos or {}
    minutos_liga = int(desg.get("liga", minutos_jugados))
    minutos_copas = int(desg.get("copas", 0))
    partidos_jugados = int(desg.get("pj", 0))
    pj_liga = int(desg.get("pj_liga", 0))
    pj_copas = int(desg.get("pj_copas", 0))
    media_minutos_pj = round(minutos_jugados / partidos_jugados, 1) if partidos_jugados else 0.0

    return {
        "nombre": jugador["nombre"].replace("_", " "),
        "nombre_raw": jugador["nombre"],
        "equipo": jugador["equipo"],
        "equipo_id": jugador["equipo_id"],
        "club_color": equipos_liga.get(jugador["equipo_id"], {}).get("color", "#0f172a"),
        "division": division,
        "edad": edad,
        "edad_jubilacion": edad_jubilacion,
        "posicion": jugador["posicion"],
        "habilidad": jugador["habilidad"].upper(),
        "contador_label": {"kab": "KAb", "tab": "TAb", "pab": "PAb", "sab": "SAb"}.get(jugador["contador"], jugador["contador"].upper()),
        "st": jugador["st"],
        "tk": jugador["tk"],
        "ps": jugador["ps"],
        "sh": jugador["sh"],
        "kab": jugador["kab"],
        "tab": jugador["tab"],
        "pab": jugador["pab"],
        "sab": jugador["sab"],
        "media_actual": jugador["media_actual"],
        "media_proyectada": media_proyectada,
        "caida_media": caida_media,
        "pierde_media": caida_media > 0,
        "progreso_actual": jugador["progreso_actual"],
        "progreso_proyectado": progreso_proyectado,
        "minutos_jugados": minutos_jugados,
        "minutos_liga": minutos_liga,
        "minutos_copas": minutos_copas,
        "partidos_jugados": partidos_jugados,
        "pj_liga": pj_liga,
        "pj_copas": pj_copas,
        "media_minutos_pj": media_minutos_pj,
        "minutos_base": minutos_base,
        "minutos_requeridos": minutos_requeridos,
        "minutos_pendientes": minutos_pendientes,
        "umbral_75": umbral_75,
        "minutos_para_75": minutos_para_75,
        "umbral_salvar_media": umbral_salvar_media,
        "minutos_para_salvar_media": minutos_para_salvar_media,
        "partidos_90_para_100": partidos_90_para_100,
        "partidos_90_para_75": partidos_90_para_75,
        "partidos_90_salvar_media": partidos_90_salvar_media,
        "jornadas_restantes_eq": jornadas_restantes_eq,
        "minutos_max_liga_restantes": minutos_max_liga_restantes,
        "viabilidad_codigo": viabilidad_codigo,
        "viabilidad_label": viabilidad_label,
        "viabilidad_sub": viabilidad_sub,
        "viabilidad_tono": viabilidad_tono,
        "porcentaje_cumplido": round(porcentaje_cumplido, 1),
        "bajada_base": bajada_base or 0,
        "bajada_puntos": bajada_puntos,
        "mercado_prorrateado": es_mercado,
        "ronda_mercado": ronda_mercado,
        "estado": estado,
        "motivo_jubilacion": motivo_jubilacion,
        "jubilacion_evitable": jubilacion_evitable,
        "ingreso_millones": ingreso,
        "ingreso_sin_bajada": ingreso_sin_bajada,
        "perdida_ingreso_jubilacion": perdida_ingreso_jubilacion,
    }


def generar_informe_retiradas(season_id: str | None = None):
    temporada = season_id or get_active_season_id()
    temporada_info = get_season_info(temporada)
    base_competiciones = season_path("competiciones", temporada)
    base_liga = season_path("competiciones/Liga", temporada)
    ronda_actual = _ronda_actual(base_liga)

    divisiones_meta = temporada_info.get("divisiones") or {}
    div1_set = {c.lower() for c in divisiones_meta.get("primera", [])}
    div2_set = {c.lower() for c in divisiones_meta.get("segunda", [])}

    def _div_club(codigo_eq: str, datos_eq: dict) -> int | None:
        c_low = codigo_eq.lower()
        if div1_set or div2_set:
            if c_low in div1_set:
                return 1
            if c_low in div2_set:
                return 2
        return datos_eq.get("division")

    equipos_por_division = {
        division: [
            codigo for codigo, datos in equipos_liga.items()
            if _div_club(codigo, datos) == division
        ]
        for division in (1, 2)
    }
    jornadas_totales = {
        division: max(0, 2 * (len(codigos) - 1))
        for division, codigos in equipos_por_division.items()
    }

    jugadores = []
    plantillas_pendientes = []
    clubes_map = {}
    for equipo_id, datos_equipo in equipos_liga.items():
        div_eq = _div_club(equipo_id, datos_equipo)
        if div_eq not in (1, 2):
            continue
        clubes_map[equipo_id] = {
            "id": equipo_id,
            "nombre": datos_equipo.get("nombre", equipo_id.upper()),
            "color": datos_equipo.get("color", "#0f172a"),
            "division": div_eq,
            "veteranos": 0,
            "al_dia": 0,
            "con_bajada": 0,
            "pierden_media": 0,
            "jubilaciones": 0,
            "ingreso_estimado": 0.0,
            "puntos_bajada_total": 0,
            "jugadores_jubilados": [],
            "jugadores_pierden_media": [],
            "_pct_list": [],
        }
        archivo = _ruta_plantilla(base_liga, equipo_id)
        if archivo:
            jugadores.extend(
                _leer_jugadores_plantilla(archivo, equipo_id, div_eq)
            )
        else:
            plantillas_pendientes.append(datos_equipo.get("nombre", equipo_id.upper()))

    minutos_por_jugador, actas_leidas, desglose_por_jugador = _leer_desglose_minutos_actas(base_competiciones)
    archivo_mercado = season_path("traspasos.txt", temporada)
    if not archivo_mercado.is_file():
        archivo_mercado = Path(__file__).resolve().parent.parent / "traspasos.txt"
    operaciones = _operaciones_mercado(
        archivo_mercado,
        temporada,
        ronda_actual,
    )
    filas = []
    for jugador in jugadores:
        norm_nom = _normalizar_nombre(jugador["nombre"])
        minutos_jugados = minutos_por_jugador.get(norm_nom, 0)
        fila = _construir_fila(
            jugador,
            minutos_jugados,
            operaciones.get(norm_nom),
            ronda_actual,
            jornadas_totales[jugador["division"]],
            desglose_por_jugador.get(norm_nom),
        )
        filas.append(fila)

        c_info = clubes_map.get(fila["equipo_id"])
        if c_info is not None:
            c_info["veteranos"] += 1
            c_info["puntos_bajada_total"] += fila["bajada_puntos"]
            if fila["minutos_requeridos"] is not None:
                c_info["_pct_list"].append(fila["porcentaje_cumplido"])
            if fila["estado"] in ("al_dia", "sin_normativa"):
                c_info["al_dia"] += 1
            if fila["bajada_puntos"] > 0:
                c_info["con_bajada"] += 1
            if fila["pierde_media"]:
                c_info["pierden_media"] += 1
                c_info["jugadores_pierden_media"].append({
                    "nombre": fila["nombre"],
                    "edad": fila["edad"],
                    "posicion": fila["posicion"],
                    "habilidad": fila["habilidad"],
                    "media_actual": fila["media_actual"],
                    "media_proyectada": fila["media_proyectada"],
                    "caida_media": fila["caida_media"],
                })
            if fila["estado"] == "jubilacion":
                c_info["jubilaciones"] += 1
                c_info["ingreso_estimado"] = round(c_info["ingreso_estimado"] + fila["ingreso_millones"], 1)
                c_info["jugadores_jubilados"].append({
                    "nombre": fila["nombre"],
                    "edad": fila["edad"],
                    "posicion": fila["posicion"],
                    "habilidad": fila["habilidad"],
                    "media_actual": fila["media_actual"],
                    "media_proyectada": fila["media_proyectada"],
                    "ingreso_millones": fila["ingreso_millones"],
                })

    clubes_resumen = []
    for c_info in clubes_map.values():
        pcts = c_info.pop("_pct_list", [])
        c_info["cumplimiento_medio"] = round(sum(pcts) / len(pcts), 1) if pcts else 100.0
        clubes_resumen.append(c_info)

    clubes_resumen.sort(
        key=lambda c: (
            -c["ingreso_estimado"],
            -c["jubilaciones"],
            -c["pierden_media"],
            -c["con_bajada"],
            c["division"],
            c["nombre"].casefold(),
        )
    )

    filas.sort(
        key=lambda fila: (
            fila["estado"] != "jubilacion",
            not fila["pierde_media"],
            fila["estado"] != "bajada",
            fila["division"],
            -fila["edad"],
            fila["nombre"].casefold(),
        )
    )
    jubilados = [fila for fila in filas if fila["estado"] == "jubilacion"]
    temporada_numero = temporada_info.get("numero", "")
    max_jornadas_liga = max(jornadas_totales.values(), default=30)
    jornadas_restantes_liga = max(0, max_jornadas_liga - ronda_actual)
    tabla_edades_normativa = []
    for edad_ref in range(31, 39):
        min_d1 = MINUTOS_POR_DIVISION[1].get(edad_ref)
        baj_d1 = BAJADA_CAMPO_POR_DIVISION[1].get(edad_ref)
        min_d2 = MINUTOS_POR_DIVISION[2].get(edad_ref)
        baj_d2 = BAJADA_CAMPO_POR_DIVISION[2].get(edad_ref)
        min_gk = MINUTOS_POR_DIVISION[1].get(edad_ref)
        baj_gk = BAJADA_PORTEROS.get(edad_ref)
        if edad_ref in (31, 32):
            nota_edad = "2.ª Div. exenta (salvo GK); GK sin bajada con 31" if edad_ref == 31 else "2.ª Div. exenta (salvo GK)"
        elif edad_ref == 36:
            nota_edad = "Jubilación obligatoria Jugadores de Campo (≥36)"
        elif edad_ref == 37:
            nota_edad = "Solo Porteros en activo (jubilación GK a los 38)"
        elif edad_ref >= 38:
            nota_edad = "Jubilación obligatoria Porteros (≥38)"
        else:
            nota_edad = "Normativa general en 1.ª y 2.ª División"
        tabla_edades_normativa.append(
            {
                "edad": edad_ref,
                "min_div1": min_d1,
                "umbral_75_div1": int(math.ceil(min_d1 * 0.75)) if min_d1 else None,
                "bajada_campo_div1": baj_d1,
                "min_div2": min_d2,
                "umbral_75_div2": int(math.ceil(min_d2 * 0.75)) if min_d2 else None,
                "bajada_campo_div2": baj_d2,
                "min_gk": min_gk,
                "bajada_gk": baj_gk,
                "nota": nota_edad,
            }
        )
    tabla_indemnizaciones = [
        {"media": media_k, "millones": importe_v}
        for media_k, importe_v in sorted(INGRESOS_JUBILACION.items())
    ]
    return {
        "temporada": temporada_info.get("nombre", temporada),
        "temporada_id": temporada,
        "temporada_numero": temporada_numero,
        "ronda_actual": ronda_actual,
        "max_jornadas_liga": max_jornadas_liga,
        "jornadas_restantes_liga": jornadas_restantes_liga,
        "jornadas_totales": jornadas_totales,
        "actas_leidas": actas_leidas,
        "plantillas_pendientes": plantillas_pendientes,
        "jugadores": filas,
        "clubes": clubes_resumen,
        "normativa": {
            "tabla_edades": tabla_edades_normativa,
            "tabla_indemnizaciones": tabla_indemnizaciones,
            "ingresos_map": INGRESOS_JUBILACION,
        },
        "resumen": {
            "veteranos": len(filas),
            "al_dia": sum(fila["estado"] in ("al_dia", "sin_normativa") for fila in filas),
            "con_bajada": sum(fila["bajada_puntos"] > 0 for fila in filas),
            "pierden_media": sum(fila["pierde_media"] for fila in filas),
            "jubilaciones": len(jubilados),
            "ingreso_estimado": round(sum(fila["ingreso_millones"] for fila in jubilados), 1),
            "perdida_ingreso_total": round(sum(fila["perdida_ingreso_jubilacion"] for fila in jubilados), 1),
            "clubes_con_jubilacion": sum(1 for c in clubes_resumen if c["jubilaciones"] > 0),
            "clubes_con_perdida": sum(1 for c in clubes_resumen if c["pierden_media"] > 0),
            "salvables": sum(fila["viabilidad_codigo"] in ("salvable_100", "salvable_parcial") for fila in filas),
            "zona_75": sum(fila["viabilidad_codigo"] == "zona_75" for fila in filas),
            "inevitables": sum(fila["viabilidad_codigo"] == "inevitable" for fila in filas),
            "bajo_minimo": sum(
                fila["minutos_requeridos"] is not None
                and fila["minutos_jugados"] < fila["minutos_requeridos"]
                for fila in filas
            ),
        },
    }

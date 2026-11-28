from pathlib import Path
import os, re

#Cargar Salarios
def cargar_salarios():
    salarios = {}
    ruta_salarios = Path("salarios.txt")
    if not ruta_salarios.exists():
        ruta_salarios = Path(__file__).resolve().parent.parent / "salarios.txt"
    with open(ruta_salarios, "r", encoding="utf-8") as f:
        next(f)  # saltar encabezado
        for linea in f:
            if not linea.strip():
                continue
            partes = linea.split()
            media = int(partes[0])
            salario = float(partes[1].replace(",", "."))
            secundaria = float(partes[2].replace(",", "."))
            salarios[media] = (salario, secundaria)
    return salarios

TABLA_SALARIOS = cargar_salarios()

#Calcular salario de un jugador
def salario_jugador(st, tk, ps, sh):
    valores = [int(st), int(tk), int(ps), int(sh)]
    valores_ordenados = sorted(valores, reverse=True)

    media = valores_ordenados[0]
    secundario = valores_ordenados[1]

    # reglas
    if secundario <= 4:
        columna = 0  # Salario
    else:
        columna = 1  # Secundaria

    if media in TABLA_SALARIOS:
        sueldo = TABLA_SALARIOS[media][columna]
    else:
        sueldo = 0  # fuera de tabla

    return sueldo, media, secundario, columna

def cargar_presupuesto_equipo(equipo):
    from core.season_service import season_path
    from core.security_utils import safe_resolve_under

    cod = re.sub(r"[^a-z0-9_-]", "", str(equipo or "").strip().lower())
    if not cod:
        return []
    base = season_path("presupuestos")
    ruta = safe_resolve_under(base, f"{cod}.txt")
    datos = []
    if not ruta or not ruta.is_file():
        return datos
    with open(ruta, "r", encoding="utf-8", errors="replace") as f:
        next(f, None)
        for linea in f:
            if not linea.strip() or "|" not in linea:
                continue
            partes = linea.strip().split("|", 1)
            try:
                datos.append({
                    "concepto": partes[0].strip(),
                    "cantidad": float(partes[1].strip().replace(",", ".")),
                })
            except ValueError:
                continue
    return datos

def premio_liga(equipo, division, posicion):
    rango = cargar_rangos().get(equipo, {}).get("liga", "C")

    # elegir tabla
    tabla = TABLA_PRIMERA if "primera" in str(division).lower() else TABLA_SEGUNDA

    if posicion == 1:
        columna = "Campeon"
    elif posicion in (2, 3):
        columna = "2-3"
    elif posicion in (4, 5):
        columna = "4-5"
    elif 6 <= posicion <= 8:
        columna = "6-8"
    elif 9 <= posicion <= 12:
        columna = "9-12"
    elif posicion in (13, 14):
        columna = "13-14"
    else:
        columna = "15-16"

    return tabla.get(rango, tabla.get("C", {})).get(columna, 0.0)

def cargar_tabla_patro(path):
    tabla = {}
    p_file = Path(path)
    if not p_file.exists():
        p_file = Path(__file__).resolve().parent.parent / path
    with open(p_file, "r", encoding="utf-8") as f:
        header = f.readline().strip().split("|")
        columnas = header[1:]

        for linea in f:
            if not linea.strip():
                continue
            partes = linea.strip().split("|")
            rango = partes[0]
            valores = list(map(float, partes[1:]))
            tabla[rango] = dict(zip(columnas, valores))
    return tabla

TABLA_FEDERACION = cargar_tabla_patro("federacion_patro.txt")
TABLA_REY = cargar_tabla_patro("rey_patro.txt")
TABLA_REGIONAL = cargar_tabla_patro("regional_patro.txt")

def premio_copa(rango, ronda, tabla):
    """
    rango = A, B, C...
    ronda = 'Campeon', 'Finalista', 'Semifinales', 'Cuartos', 'Octavos', 'Playoff', '1ª ronda'
    tabla = TABLA_FEDERACION, TABLA_REY o TABLA_REGIONAL
    """
    if rango not in tabla:
        return 0
    if ronda == "Ronda1" and "1ª ronda" in tabla[rango]:
        ronda = "1ª ronda"
    elif ronda == "1ª ronda" and "Ronda1" in tabla[rango]:
        ronda = "Ronda1"
    if ronda not in tabla[rango]:
        return 0
    return tabla[rango][ronda]

POSICIONES = list(range(1, 16))

RONDAS_FEDERACION = [
    "1ª ronda",
    "Playoff",
    "Octavos",
    "Cuartos",
    "Semifinales",
    "Finalista",
    "Campeon",
]

RONDAS_REY = [
    "Octavos",
    "Cuartos",
    "Semifinales",
    "Finalista",
    "Campeon",
]

RONDAS_REGIONAL = [
    "Octavos",
    "Cuartos",
    "Semifinales",
    "Finalista",
    "Campeon",
]

def obtener_division_equipo(equipo):
    from core.constants import equipos_liga
    div_num = equipos_liga.get(equipo, {}).get("division")
    if div_num == 1:
        return "primera"
    if div_num == 2:
        return "segunda"
    if os.path.exists(f"primera/{equipo}.txt"):
        return "primera"
    if os.path.exists(f"segunda/{equipo}.txt"):
        return "segunda"
    return "desconocida"

def cargar_rangos():
    rangos = {}
    ruta_rango = Path("rango_equ.txt")
    if not ruta_rango.exists():
        ruta_rango = Path(__file__).resolve().parent.parent / "rango_equ.txt"
    if not ruta_rango.exists():
        return rangos
    with open(ruta_rango, "r", encoding="utf-8") as f:
        next(f, None)
        for linea in f:
            s = linea.strip()
            if not s or "|" not in s:
                continue
            partes = s.split("|")
            if len(partes) >= 3:
                rangos[partes[0]] = {"liga": partes[1], "copa": partes[2]}
    return rangos

RANGOS = cargar_rangos()

TABLA_SEGUNDA = cargar_tabla_patro("segunda_patro.txt")
TABLA_PRIMERA = cargar_tabla_patro("primera_patro.txt")

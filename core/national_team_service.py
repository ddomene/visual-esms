"""
Visual ESMS - SERVICIO DE CONVOCATORIAS DE SELECCIONES NACIONALES
Permite consultar jugadores por nacionalidad, agruparlos por continente,
validar convocatorias internacionales (máx. 25 jugadores, máx. 3 porteros)
y generar el archivo oficial de plantilla ESMS (.txt) con todas las estadísticas a 0.
"""

from __future__ import annotations
import re
from typing import Any, Dict, List, Optional
from core.player_service import cargar_todos_los_jugadores, clave_orden_rol
from core.constants import detectar_iso2, flag_svg

# ========================================================================
# 🌍 DEFINICIÓN DE CONTINENTES Y SUS PAÍSES
# ========================================================================

CONTINENTES_CONFIG = [
    {
        "id": "europa",
        "nombre": "Europa (UEFA)",
        "icono": "fa-solid fa-earth-europe",
        "paises": [
            {"codigo": "esp", "nombre": "España", "iso2": "es"},
            {"codigo": "fra", "nombre": "Francia", "iso2": "fr"},
            {"codigo": "por", "nombre": "Portugal", "iso2": "pt"},
            {"codigo": "hol", "nombre": "Países Bajos", "iso2": "nl"},
            {"codigo": "ing", "nombre": "Inglaterra", "iso2": "gb"},
            {"codigo": "esc", "nombre": "Escocia", "iso2": "gb"},
            {"codigo": "bel", "nombre": "Bélgica", "iso2": "be"},
            {"codigo": "ser", "nombre": "Serbia", "iso2": "rs"},
            {"codigo": "cro", "nombre": "Croacia", "iso2": "hr"},
            {"codigo": "esl", "nombre": "Eslovaquia", "iso2": "sk"},
            {"codigo": "ucr", "nombre": "Ucrania", "iso2": "ua"},
            {"codigo": "ita", "nombre": "Italia", "iso2": "it"},
            {"codigo": "din", "nombre": "Dinamarca", "iso2": "dk"},
            {"codigo": "ale", "nombre": "Alemania", "iso2": "de"},
            {"codigo": "deu", "nombre": "Alemania (DEU)", "iso2": "de"},
            {"codigo": "sue", "nombre": "Suecia", "iso2": "se"},
            {"codigo": "sui", "nombre": "Suiza", "iso2": "ch"},
            {"codigo": "pol", "nombre": "Polonia", "iso2": "pl"},
            {"codigo": "nor", "nombre": "Noruega", "iso2": "no"},
            {"codigo": "rch", "nombre": "República Checa", "iso2": "cz"},
            {"codigo": "rum", "nombre": "Rumanía", "iso2": "ro"},
            {"codigo": "hun", "nombre": "Hungría", "iso2": "hu"},
            {"codigo": "gre", "nombre": "Grecia", "iso2": "gr"},
            {"codigo": "tur", "nombre": "Turquía", "iso2": "tr"},
            {"codigo": "rus", "nombre": "Rusia", "iso2": "ru"},
            {"codigo": "bos", "nombre": "Bosnia y Herzegovina", "iso2": "ba"},
            {"codigo": "alb", "nombre": "Albania", "iso2": "al"},
            {"codigo": "mac", "nombre": "Macedonia del Norte", "iso2": "mk"},
            {"codigo": "kos", "nombre": "Kosovo", "iso2": "xk"},
            {"codigo": "geo", "nombre": "Georgia", "iso2": "ge"},
            {"codigo": "isl", "nombre": "Islandia", "iso2": "is"},
            {"codigo": "est", "nombre": "Estonia", "iso2": "ee"},
            {"codigo": "and", "nombre": "Andorra", "iso2": "ad"},
            {"codigo": "mon", "nombre": "Montenegro", "iso2": "me"},
            {"codigo": "aut", "nombre": "Austria", "iso2": "at"},
            {"codigo": "isr", "nombre": "Israel", "iso2": "il"}
        ]
    },
    {
        "id": "sudamerica",
        "nombre": "América del Sur (CONMEBOL)",
        "icono": "fa-solid fa-earth-americas",
        "paises": [
            {"codigo": "arg", "nombre": "Argentina", "iso2": "ar"},
            {"codigo": "bra", "nombre": "Brasil", "iso2": "br"},
            {"codigo": "uru", "nombre": "Uruguay", "iso2": "uy"},
            {"codigo": "col", "nombre": "Colombia", "iso2": "co"},
            {"codigo": "par", "nombre": "Paraguay", "iso2": "py"},
            {"codigo": "ecu", "nombre": "Ecuador", "iso2": "ec"},
            {"codigo": "ven", "nombre": "Venezuela", "iso2": "ve"},
            {"codigo": "per", "nombre": "Perú", "iso2": "pe"},
            {"codigo": "bol", "nombre": "Bolivia", "iso2": "bo"},
            {"codigo": "sur", "nombre": "Surinam", "iso2": "sr"}
        ]
    },
    {
        "id": "norteamerica",
        "nombre": "América del Norte y Central (CONCACAF)",
        "icono": "fa-solid fa-earth-americas",
        "paises": [
            {"codigo": "usa", "nombre": "Estados Unidos", "iso2": "us"},
            {"codigo": "can", "nombre": "Canadá", "iso2": "ca"},
            {"codigo": "mex", "nombre": "México", "iso2": "mx"},
            {"codigo": "dom", "nombre": "República Dominicana", "iso2": "do"},
            {"codigo": "rdo", "nombre": "Rep. Dominicana (RDO)", "iso2": "do"},
            {"codigo": "cub", "nombre": "Cuba", "iso2": "cu"},
            {"codigo": "cur", "nombre": "Curazao", "iso2": "cw"},
            {"codigo": "cri", "nombre": "Costa Rica", "iso2": "cr"},
            {"codigo": "hon", "nombre": "Honduras", "iso2": "hn"},
            {"codigo": "gua", "nombre": "Guadalupe", "iso2": "gp"}
        ]
    },
    {
        "id": "africa",
        "nombre": "África (CAF)",
        "icono": "fa-solid fa-earth-africa",
        "paises": [
            {"codigo": "mar", "nombre": "Marruecos", "iso2": "ma"},
            {"codigo": "gui", "nombre": "Guinea", "iso2": "gn"},
            {"codigo": "nig", "nombre": "Nigeria", "iso2": "ng"},
            {"codigo": "gha", "nombre": "Ghana", "iso2": "gh"},
            {"codigo": "cam", "nombre": "Camerún", "iso2": "cm"},
            {"codigo": "cma", "nombre": "Costa de Marfil", "iso2": "ci"},
            {"codigo": "mal", "nombre": "Mali", "iso2": "ml"},
            {"codigo": "sen", "nombre": "Senegal", "iso2": "sn"},
            {"codigo": "cab", "nombre": "Cabo Verde", "iso2": "cv"},
            {"codigo": "gam", "nombre": "Gambia", "iso2": "gm"},
            {"codigo": "moz", "nombre": "Mozambique", "iso2": "mz"},
            {"codigo": "con", "nombre": "Congo", "iso2": "cg"},
            {"codigo": "tog", "nombre": "Togo", "iso2": "tg"},
            {"codigo": "ang", "nombre": "Angola", "iso2": "ao"},
            {"codigo": "zaf", "nombre": "Sudáfrica", "iso2": "za"}
        ]
    },
    {
        "id": "asia_oceania",
        "nombre": "Asia y Oceanía (AFC / OFC)",
        "icono": "fa-solid fa-earth-asia",
        "paises": [
            {"codigo": "jap", "nombre": "Japón", "iso2": "jp"},
            {"codigo": "cor", "nombre": "Corea del Sur", "iso2": "kr"},
            {"codigo": "ira", "nombre": "Irán", "iso2": "ir"},
            {"codigo": "aus", "nombre": "Australia", "iso2": "au"},
            {"codigo": "irq", "nombre": "Irak", "iso2": "iq"},
            {"codigo": "lbn", "nombre": "Líbano", "iso2": "lb"},
            {"codigo": "chn", "nombre": "China", "iso2": "cn"},
            {"codigo": "nzl", "nombre": "Nueva Zelanda", "iso2": "nz"}
        ]
    }
]

# Mapa rápido para buscar país por código
MAPA_PAISES: Dict[str, Dict[str, Any]] = {}
for c in CONTINENTES_CONFIG:
    for p in c["paises"]:
        cod = p["codigo"].lower()
        MAPA_PAISES[cod] = {
            "codigo": cod,
            "nombre": p["nombre"],
            "iso2": p["iso2"].lower(),
            "bandera": f"https://flagcdn.com/{p['iso2'].lower()}.svg",
            "continente_id": c["id"],
            "continente_nombre": c["nombre"]
        }


class NationalTeamService:
    """Servicio para la selección y convocatoria de futbolistas por país."""

    @classmethod
    def obtener_estructura_continentes_y_paises(cls) -> List[Dict[str, Any]]:
        """
        Retorna la lista de continentes con sus países que tienen futbolistas en la base de datos,
        enriqueciendo cada país con su conteo de jugadores disponibles y ordenados por conteo desc.
        """
        jugadores = cargar_todos_los_jugadores()
        conteo_por_nat: Dict[str, int] = {}
        for j in jugadores:
            nat = (j.get("nat") or "").lower()
            conteo_por_nat[nat] = conteo_por_nat.get(nat, 0) + 1

        resultado = []
        for c in CONTINENTES_CONFIG:
            paises_continente = []
            for p in c["paises"]:
                cod = p["codigo"].lower()
                count = conteo_por_nat.get(cod, 0)
                if count > 0:
                    iso2 = p["iso2"].lower()
                    paises_continente.append({
                        "codigo": cod,
                        "nombre": p["nombre"],
                        "iso2": iso2,
                        "bandera": f"https://flagcdn.com/{iso2}.svg",
                        "num_jugadores": count
                    })

            # Ordenar países por número de jugadores disponibles desc
            paises_continente.sort(key=lambda x: -x["num_jugadores"])

            if paises_continente:
                resultado.append({
                    "id": c["id"],
                    "nombre": c["nombre"],
                    "icono": c["icono"],
                    "total_jugadores": sum(p["num_jugadores"] for p in paises_continente),
                    "paises": paises_continente
                })

        return resultado

    @classmethod
    def obtener_jugadores_por_pais(cls, codigo_pais: str) -> List[Dict[str, Any]]:
        """
        Retorna los jugadores de una nacionalidad específica ordenados
        exactamente de la misma forma que en el Buscador oficial (clave_orden_rol).
        """
        codigo = (codigo_pais or "esp").lower().strip()
        todos = cargar_todos_los_jugadores()
        filtrados = [j for j in todos if (j.get("nat") or "").lower() == codigo]

        # Asegurar orden oficial del buscador
        filtrados.sort(key=clave_orden_rol)
        return filtrados

    @classmethod
    def obtener_info_pais(cls, codigo_pais: str) -> Dict[str, Any]:
        """Retorna metadatos de un país (nombre, bandera, código)."""
        cod = (codigo_pais or "esp").lower().strip()
        if cod in MAPA_PAISES:
            return MAPA_PAISES[cod]
        iso = detectar_iso2(cod) or "es"
        return {
            "codigo": cod,
            "nombre": cod.upper(),
            "iso2": iso.lower(),
            "bandera": flag_svg(iso),
            "continente_id": "otro",
            "continente_nombre": "Internacional"
        }

    @classmethod
    def formatear_linea_esms(cls, j: Dict[str, Any]) -> str:
        """
        Formatea una fila de jugador exactamente según la especificación ESMS de plantilla
        con todas las estadísticas de partidos a 0 y estado físico a 100.
        """
        nombre = str(j.get("name") or j.get("nombre") or "Jugador").strip().replace(" ", "_")[:12]
        edad = int(j.get("age") or j.get("edad") or 25)
        nat = str(j.get("nat") or "esp").strip().lower()[:3]
        st = int(j.get("st") or 1)
        tk = int(j.get("tk") or 1)
        ps = int(j.get("ps") or 1)
        sh = int(j.get("sh") or 1)
        ag = int(j.get("ag") or 20) or 20

        # Formato de columnas fijas exacto de ESMS (27 columnas)
        return (
            f"{nombre:<12} {edad:>3} {nat:<3} {st:>2} {tk:>2} {ps:>2} {sh:>2} {ag:>2} "
            f"300 300 300 300   0   0     0   0   0   0   0   0   0   0   0   0   0   0 100"
        )

    @classmethod
    def generar_plantilla_txt(cls, jugadores: List[Dict[str, Any]]) -> str:
        """
        Genera el contenido completo del archivo .txt de convocatoria
        con la cabecera estándar de ESMS y los jugadores convocados (máx 25).
        """
        header_cols = "Name         Age Nat St Tk Ps Sh Ag KAb TAb PAb SAb Gam Sub  Min Mom Sav Con Ktk Kps Sht Gls Ass  DP Inj Sus Fit"
        divider = "----------------------------------------------------------------------------------------------------------------"

        lineas = [header_cols, divider]
        for j in jugadores[:25]:
            lineas.append(cls.formatear_linea_esms(j))

        return "\n".join(lineas) + "\n"


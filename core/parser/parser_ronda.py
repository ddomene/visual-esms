from pathlib import Path
import re
from core.parser.modelos import Ronda
from core.parser.parser_partido import ParserPartido
from core.constants import detectar_indebida_partido, aplicar_regla_indebida
import core.constants 

class ParserRonda:

    def __init__(self, equipos_liga):

        self.equipos = equipos_liga
        self.parser_partido = ParserPartido()

        self.nombre_a_codigo = {
            datos["nombre"]: codigo
            for codigo, datos in equipos_liga.items()
        }

    # ---------------------------------------------------------

    def parsear(self, carpeta_ronda: Path) -> Ronda:
        """
        carpeta_ronda:
            Cuartos/
                Cuartos.txt
                osa_zar.txt
                fcb_rma.txt
                ...
        """

        nombre_ronda = carpeta_ronda.name

        ronda = Ronda(nombre=nombre_ronda)

        fichero_resumen = carpeta_ronda / f"{nombre_ronda}.txt"

        if not fichero_resumen.exists():
            fichero_resumen = carpeta_ronda / f"{nombre_ronda.upper()}.txt"
        if not fichero_resumen.exists():
            fichero_resumen = carpeta_ronda / f"{nombre_ronda.lower()}.txt"
        if not fichero_resumen.exists():
            for f in carpeta_ronda.glob("*.txt"):
                if f.stem.lower() == nombre_ronda.lower():
                    fichero_resumen = f
                    break
        if not fichero_resumen or not fichero_resumen.exists():
            return ronda

        texto = fichero_resumen.read_text(
            encoding="utf8",
            errors="ignore"
        )

        bloques = self._dividir_partidos(texto)

        for indice, bloque in enumerate(bloques, start=1):

            partido = self.parser_partido.parsear(bloque)

            partido.ronda = nombre_ronda
            partido.orden = indice

            prefijo = self._prefijo_ronda(nombre_ronda)

            partido.id = f"{prefijo}{indice:02d}"

            partido.archivo_detalle = self._buscar_archivo_detalle(
                carpeta_ronda,
                partido
            )

            # Si el reporte individual existe y contiene alineación indebida (por texto o táctica 'T'),
            # aplicar la regla también al objeto Partido de la ronda.
            if partido.archivo_detalle and Path(partido.archivo_detalle).exists():
                try:
                    txt_rep = Path(partido.archivo_detalle).read_text(encoding="utf-8", errors="ignore")
                    cod_loc = getattr(partido.local, "codigo", None)
                    cod_vis = getattr(partido.visitante, "codigo", None)
                    infractor = detectar_indebida_partido(txt_rep, cod_loc, cod_vis)
                    if infractor in ("local", "visitante"):
                            partido.goles_local, partido.goles_visitante = aplicar_regla_indebida(
                                partido.goles_local,
                                partido.goles_visitante,
                                infractor
                            )
                            partido.penaltis = False
                            partido.prorroga = False
                            partido.ganador = (
                                partido.local
                                if partido.goles_local > partido.goles_visitante
                                else partido.visitante
                            )
                except Exception:
                    pass
            
            ronda.partidos.append(partido)

        return ronda
    
    def _prefijo_ronda(self, nombre):

        nombre = nombre.lower()

        if "dieciseis" in nombre:
            return "R16"

        if "octavos" in nombre:
            return "R8"

        if "cuartos" in nombre:
            return "QF"

        if "semi" in nombre:
            return "SF"

        if "final" == nombre:
            return "F"

        return "R"

    # ---------------------------------------------------------

    def _dividir_partidos(self, texto: str) -> list[str]:
        """
        Divide el resumen en bloques, uno por partido.
        """

        bloques = re.split(
            r"-{20,}",
            texto
        )

        return [
            b.strip()
            for b in bloques
            if b.strip()
        ]

    # ---------------------------------------------------------

    def _obtener_archivos_detalle(
        self,
        carpeta: Path,
        nombre_ronda: str
    ) -> list[Path]:

        archivos = []

        for archivo in carpeta.glob("*.txt"):

            if archivo.stem.lower() == nombre_ronda.lower():
                continue

            archivos.append(archivo)

        archivos.sort()

        return archivos
    
    def _buscar_archivo_detalle(
        self,
        carpeta: Path,
        partido
    ) -> Path | None:

        codigo_local = (
            getattr(partido.local, "codigo", None)
            or self.nombre_a_codigo.get(partido.local.nombre)
        )

        codigo_visitante = (
            getattr(partido.visitante, "codigo", None)
            or self.nombre_a_codigo.get(partido.visitante.nombre)
        )

        if not codigo_local or not codigo_visitante:
            return None

        archivo = carpeta / f"{codigo_local}_{codigo_visitante}.txt"

        if archivo.exists():
            return archivo

        return None

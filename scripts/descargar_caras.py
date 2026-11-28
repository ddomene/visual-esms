#!/usr/bin/env python3
"""
Script CLI para descargar caras de jugadores de Visual ESMS.
Uso:
    python scripts/descargar_caras.py
    python scripts/descargar_caras.py --club rma
    python scripts/descargar_caras.py --club bar --sobrescribir
    python scripts/descargar_caras.py --limite 10
"""
import sys
import os

# Asegurar que la raíz del proyecto está en el PYTHONPATH
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.player_scraper_service import (
    obtener_estadisticas_caras,
    procesar_caras_stream,
    FUENTES_DISPONIBLES
)

def main():
    import argparse
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Descargador de caras de jugadores para Visual ESMS")
    parser.add_argument("--club", type=str, default=None, help="ID del club (ej: rma, bar, bet) o omitir para todos")
    parser.add_argument("--sobrescribir", action="store_true", help="Sobrescribir fotos existentes")
    parser.add_argument("--limite", type=int, default=None, help="Límite máximo de jugadores a procesar")
    parser.add_argument("--fuentes", type=str, default=None, help="Fuentes separadas por coma (transfermarkt,thesportsdb,wikipedia,wikidata,wikimedia)")
    args = parser.parse_args()

    fuentes = None
    if args.fuentes:
        fuentes = [f.strip() for f in args.fuentes.split(",") if f.strip() in FUENTES_DISPONIBLES]

    print("=" * 65)
    print(" 📸 Visual ESMS - DESCARGADOR DE CARAS MULTI-FUENTE")
    print("=" * 65)
    stats = obtener_estadisticas_caras()
    print(f"Total jugadores: {stats['total_jugadores']} | Con foto: {stats['con_foto']} | Pendientes: {stats['sin_foto']}")
    print(f"Progreso global: {stats['porcentaje_completado']}%")
    print("-" * 65)

    stream = procesar_caras_stream(
        club_id=args.club,
        solo_sin_foto=not args.sobrescribir,
        fuentes=fuentes,
        max_jugadores=args.limite
    )

    for item in stream:
        ev = item.get("event")
        if ev == "start":
            print(f"Iniciando proceso para {item['total']} jugadores (Club: {item['club_id']})...")
            print("-" * 65)
        elif ev == "progress":
            idx = item['index']
            tot = item['total']
            st = item['status']
            p = item['player']
            f = item.get('fuente_nombre', '-')
            if st == "success":
                print(f"[{idx}/{tot}] ✔ {p} ({item['club']}) -> {f}")
            elif st == "skipped":
                print(f"[{idx}/{tot}] ⏩ {p} ({item['club']}) [Ya tiene foto]")
            else:
                print(f"[{idx}/{tot}] ✖ {p} ({item['club']}) [No encontrado]")
        elif ev == "finish":
            print("=" * 65)
            print(f"Proceso finalizado con éxito.")
            print(f"  • Descargadas: {item['exitos']}")
            print(f"  • No encontradas: {item['fallos']}")
            print(f"  • Omitidas (ya con foto): {item['omitidos']}")
            print("=" * 65)

if __name__ == "__main__":
    main()


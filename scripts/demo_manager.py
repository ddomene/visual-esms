#!/usr/bin/env python3
"""
Visual ESMS — Gestor CLI del Modo Demo Ficticia (Liga + Copa) y Estado en Blanco.
Uso:
    python scripts/demo_manager.py --load     # Carga la demo ficticia (8 clubes, Liga + Copa)
    python scripts/demo_manager.py --reset    # Restablece al estado en blanco
    python scripts/demo_manager.py --status   # Muestra el estado actual
"""

from __future__ import annotations

import argparse
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.demo_service import cargar_demo_ficticia, restablecer_estado_en_blanco
from core.site_config_service import is_demo_active
from core.team_service import listar_todos_los_equipos


def main() -> None:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="Gestor de Demo Ficticia para Visual ESMS")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--load", action="store_true", help="Cargar demo ficticia (8 clubes, 4 jornadas de Liga + Copa completa)")
    group.add_argument("--reset", action="store_true", help="Vaciar datos y restablecer el proyecto al estado en blanco")
    group.add_argument("--status", action="store_true", help="Consultar si la demo está activa")
    args = parser.parse_args()

    if args.load:
        res = cargar_demo_ficticia()
        print(f"[OK] {res['mensaje']}")
    elif args.reset:
        res = restablecer_estado_en_blanco()
        print(f"[OK] {res['mensaje']}")
    else:
        equipos = listar_todos_los_equipos()
        estado = "DEMO ACTIVA" if is_demo_active() else ("EN BLANCO" if not equipos else "CON DATOS")
        print(f"Estado actual: {estado} | Clubes registrados: {len(equipos)}")


if __name__ == "__main__":
    main()

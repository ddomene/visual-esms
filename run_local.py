#!/usr/bin/env python3
"""
==============================================================================
    Visual ESMS — Lanzador Local de la Plataforma Web (Auto-Reload en Vivo)
==============================================================================
Script para desplegar Visual ESMS en entorno local:
- Verifica Python 3.10+ y todas las librerías de requirements.txt (instalándolas
  automáticamente si falta alguna).
- Detecta un puerto libre (5000 por defecto con fallback automático).
- Auto-recarga en directo de plantillas Jinja, CSS/JS y código Python.
- Abre automáticamente el navegador una sola vez.
==============================================================================
"""

import argparse
import importlib
import importlib.util
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Todas las dependencias declaradas en requirements.txt: (módulo importable, nombre paquete)
REQUIRED_DEPENDENCIES = [
    ("flask", "Flask"),
    ("PIL", "Pillow"),
    ("requests", "requests"),
    ("bs4", "beautifulsoup4"),
    ("flask_compress", "Flask-Compress"),
]


def print_banner(host: str, port: int, auto_reload: bool = True, site_name: str = "Visual ESMS") -> None:
    base_url = f"http://{host}:{port}" if host != "0.0.0.0" else f"http://localhost:{port}"
    reload_status = "AUTO-RECARGA EN DIRECTO: ACTIVA (Jinja + Python + CSS/JS)" if auto_reload else "AUTO-RECARGA: DESACTIVADA"

    banner = f"""
==============================================================================
                  ⚽  {site_name.upper()}  —  PLATAFORMA WEB ESMS  ⚽
==============================================================================

  [OK] Servidor Local Iniciado:
       URL Principal:  {base_url}/
       {reload_status}

  ──────────────────────── ACCESOS DIRECTOS ────────────────────────
  Portada / Temporadas:        {base_url}/
  Portal Principal:            {base_url}/inicio
  1ª División:                 {base_url}/primera
  2ª División:                 {base_url}/segunda
  Copa del Rey:                {base_url}/coparey
  Carrusel Multigol En Vivo:   {base_url}/carrusel-en-vivo
  Previa Predictiva (MC):      {base_url}/simulador
  Calculadora de Liga:         {base_url}/calculadora-liga
  Fair Play & Control Econ.:   {base_url}/fair-play
  TransferLab / Scouting:      {base_url}/scouting
  Salón de la Fama & Récords:  {base_url}/records
  Mercado de Fichajes:         {base_url}/mercado
  Buscador Global:             {base_url}/buscador
  Comparador:                  {base_url}/comparador
  Prensa & Crónicas:           {base_url}/prensa
  Panel de Administración:     {base_url}/admin

==============================================================================
  Pulsa [CTRL + C] en esta consola para detener el servidor local.
==============================================================================
"""
    print(banner)


def is_port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def find_free_port(start_port: int = 5000, max_tries: int = 15) -> int:
    for p in range(start_port, start_port + max_tries):
        if not is_port_in_use(p):
            return p
    return start_port


def open_browser_delayed(url: str, delay: float = 1.2) -> None:
    def _open():
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception as e:
            print(f"  [!] No se pudo abrir automáticamente el navegador: {e}")

    threading.Thread(target=_open, daemon=True).start()


def check_python_version() -> bool:
    if sys.version_info < (3, 10):
        found = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        print(f"  [X] Se requiere Python 3.10 o superior (versión detectada: {found}).")
        print("      Descarga la última versión desde https://www.python.org/downloads/")
        return False
    return True


def _find_missing_dependencies() -> list[str]:
    importlib.invalidate_caches()
    missing: list[str] = []
    for mod, pkg in REQUIRED_DEPENDENCIES:
        if importlib.util.find_spec(mod) is None:
            missing.append(pkg)
    return missing


def check_dependencies(auto_install: bool = True) -> bool:
    """
    Valida que estén instaladas todas las librerías de requirements.txt.
    Si falta alguna y auto_install=True, las instala automáticamente y vuelve a validar.
    """
    if not check_python_version():
        return False

    missing = _find_missing_dependencies()
    if not missing:
        print("  [OK] Todas las librerías necesarias están instaladas.")
        return True

    print(f"  [!] Faltan librerías necesarias: {', '.join(missing)}")
    if not auto_install:
        print("      Ejecuta: pip install -r requirements.txt")
        return False

    req_file = os.path.join(BASE_DIR, "requirements.txt")
    if not os.path.exists(req_file):
        print("  [X] No se encontró el archivo requirements.txt en la raíz del proyecto.")
        return False

    # Asegurar que pip esté disponible en este intérprete
    if importlib.util.find_spec("pip") is None:
        print("  [>] Activando pip en el entorno de Python...")
        try:
            subprocess.check_call([sys.executable, "-m", "ensurepip", "--upgrade"])
        except Exception as e:
            print(f"  [X] No se pudo inicializar pip: {e}")
            return False

    print("  [>] Instalando automáticamente las librerías desde requirements.txt (puede tardar 1-2 min la primera vez)...")
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", req_file])
    except Exception as e:
        print(f"  [X] Error al instalar dependencias automáticamente: {e}")
        print("      Comprueba tu conexión a internet o ejecuta manualmente: pip install -r requirements.txt")
        return False

    still_missing = _find_missing_dependencies()
    if still_missing:
        print(f"  [X] Tras la instalación siguen faltando librerías: {', '.join(still_missing)}")
        print("      Ejecuta manualmente: pip install -r requirements.txt")
        return False

    print("  [OK] Todas las librerías se instalaron y validaron correctamente.\n")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Lanzador Local para Visual ESMS con Auto-Reload")
    parser.add_argument("--host", default="127.0.0.1", help="Host de escucha (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5000, help="Puerto de escucha (default: 5000)")
    parser.add_argument("--no-browser", action="store_true", help="No abrir automáticamente el navegador")
    parser.add_argument("--no-reload", action="store_true", help="Desactivar la recarga automática en vivo")
    parser.add_argument("--no-debug", action="store_true", help="Desactivar el depurador visual de Flask")
    parser.add_argument("--debug", action="store_true", help="Habilitar explícitamente modo debug completo")
    parser.add_argument(
        "--check-deps",
        action="store_true",
        help="Solo valida (e instala si faltan) las librerías requeridas y finaliza",
    )
    args = parser.parse_args()

    if args.check_deps:
        ok = check_dependencies(auto_install=True)
        sys.exit(0 if ok else 1)

    auto_reload = not args.no_reload
    use_debug = args.debug or (not args.no_debug)
    is_reloader_child = os.environ.get("WERKZEUG_RUN_MAIN") == "true"

    os.environ["ESMS_DEV_MODE"] = "1"
    os.environ["FLASK_ENV"] = "development"

    if not is_reloader_child:
        if not check_dependencies(auto_install=True):
            sys.exit(1)

    saved_port = os.environ.get("ESMS_LOCAL_PORT")
    if saved_port and saved_port.isdigit():
        target_port = int(saved_port)
    else:
        target_port = args.port
        if is_port_in_use(target_port, host=args.host):
            alt_port = find_free_port(target_port + 1)
            print(f"  [!] El puerto {target_port} está en uso. Cambiando al puerto libre {alt_port}.")
            target_port = alt_port
        os.environ["ESMS_LOCAL_PORT"] = str(target_port)

    target_url = f"http://{args.host}:{target_port}" if args.host != "0.0.0.0" else f"http://localhost:{target_port}"

    try:
        from app import app
        from core.site_config_service import get_site_name
        site_name = get_site_name()
    except ImportError as e:
        print(f"  [X] Error crítico al importar app.py: {e}")
        sys.exit(1)

    if auto_reload:
        app.config["TEMPLATES_AUTO_RELOAD"] = True
        app.jinja_env.auto_reload = True
        app.jinja_env.cache = {}
        app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

        @app.after_request
        def _add_local_dev_headers(response):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
            return response

    if not is_reloader_child:
        print_banner(args.host, target_port, auto_reload=auto_reload, site_name=site_name)
        if not args.no_browser:
            open_browser_delayed(target_url, delay=1.2)
    else:
        print(f"  [{site_name}] Servidor recargado tras detectar cambios en {target_url}")

    try:
        app.run(
            host=args.host,
            port=target_port,
            debug=use_debug,
            use_reloader=auto_reload,
        )
    except KeyboardInterrupt:
        if not is_reloader_child:
            print(f"\n\n  [OK] Servidor {site_name} detenido por el usuario.")
    except Exception as e:
        print(f"\n  [X] Error inesperado en el servidor: {e}")


if __name__ == "__main__":
    main()

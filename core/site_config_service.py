"""
Visual ESMS — Servicio de configuración de identidad/marca y entorno local.
Permite personalizar el nombre de la liga/portal desde el panel de administración
y reflejarlo de forma dinámica en todas las vistas, cabeceras, pies y reportes.
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
SITE_CONFIG_FILE = ROOT_DIR / "data" / "site_config.json"
DEMO_STATE_FILE = ROOT_DIR / "data" / "demo_state.json"

DEFAULT_SITE_CONFIG: Dict[str, Any] = {
    "site_name": "Visual ESMS",
    "site_subtitle": "Portal Web y Centro de Analítica para Ligas ESMS",
    "footer_text": "",
    "actualizado_en": "",
}

_ENV_LOADED = False
_RUNTIME_SECRET_KEY: str | None = None
_RUNTIME_ANALYTICS_SALT: str | None = None


def load_local_env_file(env_path: Path | None = None) -> None:
    """Carga variables desde .env en la raíz del proyecto si existe (sin sobrescribir el entorno)."""
    global _ENV_LOADED
    if _ENV_LOADED and env_path is None:
        return
    target = env_path or (ROOT_DIR / ".env")
    if target.exists() and target.is_file():
        try:
            for raw_line in target.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip()
                if not key:
                    continue
                if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
                    val = val[1:-1]
                os.environ.setdefault(key, val)
        except Exception:
            pass
    if env_path is None:
        _ENV_LOADED = True


def get_secret_key() -> str:
    """Devuelve SECRET_KEY desde entorno o genera una clave segura aleatoria en memoria."""
    global _RUNTIME_SECRET_KEY
    load_local_env_file()
    env_val = (os.environ.get("SECRET_KEY") or "").strip()
    if env_val:
        return env_val
    if _RUNTIME_SECRET_KEY is None:
        _RUNTIME_SECRET_KEY = secrets.token_hex(32)
    return _RUNTIME_SECRET_KEY


def get_analytics_salt() -> str:
    """Devuelve la salt para hash de IP desde entorno o genera una segura en memoria."""
    global _RUNTIME_ANALYTICS_SALT
    load_local_env_file()
    env_val = (os.environ.get("ANALYTICS_SALT") or "").strip()
    if env_val:
        return env_val
    if _RUNTIME_ANALYTICS_SALT is None:
        _RUNTIME_ANALYTICS_SALT = secrets.token_hex(16)
    return _RUNTIME_ANALYTICS_SALT


def load_site_config() -> Dict[str, Any]:
    """Carga la configuración de marca del sitio con fallback seguro a Visual ESMS."""
    cfg = dict(DEFAULT_SITE_CONFIG)
    if SITE_CONFIG_FILE.exists():
        try:
            raw = json.loads(SITE_CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in ("site_name", "site_subtitle", "footer_text", "actualizado_en"):
                    if key in raw and isinstance(raw[key], str):
                        cfg[key] = raw[key].strip()
        except Exception:
            pass
    if not cfg.get("site_name"):
        cfg["site_name"] = DEFAULT_SITE_CONFIG["site_name"]
    if not cfg.get("site_subtitle"):
        cfg["site_subtitle"] = DEFAULT_SITE_CONFIG["site_subtitle"]
    return cfg


def save_site_config(
    site_name: str,
    site_subtitle: str | None = None,
    footer_text: str | None = None,
) -> Dict[str, Any]:
    """Valida y guarda la configuración de identidad del portal."""
    clean_name = " ".join((site_name or "").strip().split())
    if not clean_name:
        raise ValueError("El nombre de la plataforma/liga no puede estar vacío.")
    if len(clean_name) > 60:
        raise ValueError("El nombre no puede superar los 60 caracteres.")

    current = load_site_config()
    clean_subtitle = (
        " ".join(site_subtitle.strip().split())[:140]
        if site_subtitle is not None
        else current.get("site_subtitle", DEFAULT_SITE_CONFIG["site_subtitle"])
    )
    if not clean_subtitle:
        clean_subtitle = DEFAULT_SITE_CONFIG["site_subtitle"]

    clean_footer = (
        " ".join(footer_text.strip().split())[:140]
        if footer_text is not None
        else current.get("footer_text", "")
    )

    payload = {
        "site_name": clean_name,
        "site_subtitle": clean_subtitle,
        "footer_text": clean_footer,
        "actualizado_en": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    SITE_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    SITE_CONFIG_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return payload


def get_site_name() -> str:
    """Devuelve el nombre actualmente configurado para la liga/plataforma."""
    return load_site_config()["site_name"]


def split_site_brand(name: str) -> Tuple[str, str]:
    """Divide el nombre para el estilo bicolor del logotipo en barra superior."""
    parts = (name or "Visual ESMS").strip().split()
    if len(parts) <= 1:
        return (parts[0] if parts else "Visual ESMS", "")
    return (" ".join(parts[:-1]), parts[-1])


def is_demo_active() -> bool:
    """Indica si el modo demo ficticio está activo actualmente."""
    if not DEMO_STATE_FILE.exists():
        return False
    try:
        data = json.loads(DEMO_STATE_FILE.read_text(encoding="utf-8"))
        return bool(isinstance(data, dict) and data.get("active"))
    except Exception:
        return False


def get_site_context(equipos_dict: Dict[str, Any] | None = None, using_default_admin: bool = False) -> Dict[str, Any]:
    """Contexto común inyectado en todas las plantillas Jinja2."""
    cfg = load_site_config()
    site_name = cfg["site_name"]
    brand_first, brand_rest = split_site_brand(site_name)
    footer_text = cfg.get("footer_text") or f"© {datetime.now().year} {site_name} • Plataforma Open-Source ESMS (Licencia MIT)"
    num_equipos = len([k for k in (equipos_dict or {}) if str(k).lower() != "lib"])
    return {
        "site_config": cfg,
        "site_name": site_name,
        "site_brand_first": brand_first,
        "site_brand_rest": brand_rest,
        "site_subtitle": cfg["site_subtitle"],
        "site_footer": footer_text,
        "is_blank_state": num_equipos == 0,
        "is_demo_active": is_demo_active(),
        "using_default_admin": using_default_admin,
    }

"""
Visual ESMS — Servicio de autenticación y registro único de cuenta de administración.

Flujo de seguridad:
1. Si existen credenciales configuradas mediante variables de entorno (`ADMIN_PASSWORD_HASH`
   o `ADMIN_PASSWORD`), se considera que ya existe cuenta de administración (prioridad máxima
   para despliegues en servidor / CI).
2. En caso contrario, se comprueba el archivo local `data/admin_credentials.json` (ignorado
   en Git).
3. Si NO existe ninguna cuenta configurada ni registrada, el acceso a `/admin` o `/login`
   redirige automáticamente al formulario único de registro (`/admin/setup`).
4. Una vez registrada la primera cuenta (de forma atómica con bloqueo de hilo y `O_EXCL`),
   el formulario `/admin/setup` queda inaccesible devolviendo HTTP 404 de forma permanente.
"""

from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from werkzeug.security import check_password_hash, generate_password_hash

ROOT_DIR = Path(__file__).resolve().parent.parent
ADMIN_CREDENTIALS_FILE = ROOT_DIR / "data" / "admin_credentials.json"

_REGISTER_LOCK = threading.Lock()
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,32}$")
_MIN_PASSWORD_LEN = 8

_DEV_DEFAULT_ADMIN_HASH = generate_password_hash("admin")
_CACHED_PLAIN_PWD: tuple[str, str] | None = None


class AdminAlreadyExistsError(RuntimeError):
    """Se lanza si se intenta registrar un administrador cuando ya existe una cuenta."""


def has_env_admin() -> bool:
    """Indica si hay credenciales de administración definidas en variables de entorno."""
    return bool(
        (os.environ.get("ADMIN_PASSWORD_HASH") or "").strip()
        or (os.environ.get("ADMIN_PASSWORD") or "").strip()
    )


def load_stored_admin() -> Optional[Dict[str, Any]]:
    """Carga la cuenta de administrador registrada localmente en `data/admin_credentials.json`."""
    if not ADMIN_CREDENTIALS_FILE.is_file():
        return None
    try:
        raw = json.loads(ADMIN_CREDENTIALS_FILE.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        username = str(raw.get("username") or "").strip()
        pwd_hash = str(raw.get("password_hash") or "").strip()
        if not username or not pwd_hash:
            return None
        return {
            "username": username,
            "password_hash": pwd_hash,
            "created_at": str(raw.get("created_at") or ""),
        }
    except Exception:
        return None


def is_using_default_admin() -> bool:
    """Solo devuelve True si el operador habilitó explícitamente `ALLOW_DEFAULT_ADMIN=1` sin cuenta real."""
    if has_env_admin() or load_stored_admin() is not None:
        return False
    return os.environ.get("ALLOW_DEFAULT_ADMIN") == "1"


def has_admin_account() -> bool:
    """Devuelve True si ya existe una cuenta de administrador (por entorno o registrada en disco)."""
    return has_env_admin() or (load_stored_admin() is not None) or is_using_default_admin()


def get_admin_username() -> str:
    """Devuelve el nombre de usuario de la cuenta de administrador activa."""
    if has_env_admin():
        return (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"
    stored = load_stored_admin()
    if stored:
        return stored["username"]
    return (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"


def register_initial_admin(username: str, password: str, password_confirm: str) -> Dict[str, Any]:
    """
    Registra de forma única y atómica la cuenta de administración inicial en `data/admin_credentials.json`.
    Lanza `AdminAlreadyExistsError` si ya existe cualquier cuenta de administración.
    Lanza `ValueError` si los datos no superan la validación.
    """
    clean_user = (username or "").strip()
    if not _USERNAME_RE.match(clean_user):
        raise ValueError(
            "El usuario debe tener entre 3 y 32 caracteres y solo puede contener letras, números, puntos, guiones o guion bajo."
        )

    pwd = password or ""
    if len(pwd) < _MIN_PASSWORD_LEN or not pwd.strip():
        raise ValueError(f"La contraseña debe tener al menos {_MIN_PASSWORD_LEN} caracteres.")
    if pwd != (password_confirm or ""):
        raise ValueError("Las contraseñas no coinciden. Verifica ambos campos.")

    with _REGISTER_LOCK:
        if has_admin_account():
            raise AdminAlreadyExistsError("Ya existe una cuenta de administración registrada.")

        ADMIN_CREDENTIALS_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "username": clean_user,
            "password_hash": generate_password_hash(pwd),
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        try:
            fd = os.open(str(ADMIN_CREDENTIALS_FILE), flags, 0o600)
        except FileExistsError:
            raise AdminAlreadyExistsError("Ya existe una cuenta de administración registrada.")

        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(encoded)
        except Exception:
            ADMIN_CREDENTIALS_FILE.unlink(missing_ok=True)
            raise

        return {
            "username": clean_user,
            "created_at": payload["created_at"],
        }


def verify_admin_credentials(username: str, password: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Verifica usuario y contraseña frente a:
      1) Variables de entorno (`ADMIN_PASSWORD_HASH` / `ADMIN_PASSWORD`),
      2) Cuenta registrada en `data/admin_credentials.json`,
      3) Fallback explícito `ALLOW_DEFAULT_ADMIN=1` (solo si el operador lo activa).
    Devuelve `(ok, error_msg, canonical_username)`.
    """
    global _CACHED_PLAIN_PWD

    pwd_hash_env = (os.environ.get("ADMIN_PASSWORD_HASH") or "").strip()
    pwd_plain_env = (os.environ.get("ADMIN_PASSWORD") or "").strip()

    if pwd_hash_env:
        expected_user = (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"
        target_hash = pwd_hash_env
    elif pwd_plain_env:
        expected_user = (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"
        if _CACHED_PLAIN_PWD is None or _CACHED_PLAIN_PWD[0] != pwd_plain_env:
            _CACHED_PLAIN_PWD = (pwd_plain_env, generate_password_hash(pwd_plain_env))
        target_hash = _CACHED_PLAIN_PWD[1]
    else:
        stored = load_stored_admin()
        if stored:
            expected_user = stored["username"]
            target_hash = stored["password_hash"]
        elif is_using_default_admin():
            expected_user = (os.environ.get("ADMIN_USERNAME") or "admin").strip() or "admin"
            target_hash = _DEV_DEFAULT_ADMIN_HASH
        else:
            return False, "No existe ninguna cuenta de administrador registrada.", None

    user_ok = (username or "").strip().lower() == expected_user.lower()
    pass_ok = bool(password) and check_password_hash(target_hash, password)
    if user_ok and pass_ok:
        return True, None, expected_user
    return False, "Usuario o contraseña incorrectos. Acceso exclusivo para el administrador.", None

"""
Visual ESMS — Utilidades centralizadas de seguridad defensiva.
Proporciona validación estricta contra Path Traversal, Open Redirect, SSRF y lecturas HTTP ilimitadas.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.parse
from pathlib import Path
from typing import Optional

_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def safe_resolve_under(base_dir: Path, *parts: str, allow_base: bool = False) -> Optional[Path]:
    """
    Resuelve `base_dir / parts...` garantizando de forma canónica que el resultado
    permanece estrictamente contenido dentro de `base_dir`.
    Rechaza bytes nulos, rutas absolutas, unidades de Windows ('C:') y segmentos '..'.
    """
    base = Path(base_dir).resolve()
    clean_segments: list[str] = []

    for raw in parts:
        if raw is None:
            return None
        s = str(raw)
        if "\x00" in s:
            return None
        s_norm = s.replace("\\", "/")
        if s_norm.startswith("/") or re.match(r"^[A-Za-z]:", s_norm):
            return None
        for seg in s_norm.split("/"):
            if not seg or seg == ".":
                continue
            if seg == ".." or ":" in seg:
                return None
            clean_segments.append(seg)

    if not clean_segments:
        return base if allow_base else None

    try:
        candidate = base.joinpath(*clean_segments).resolve()
    except (OSError, ValueError):
        return None

    if candidate == base:
        return candidate if allow_base else None
    if not candidate.is_relative_to(base):
        return None
    return candidate


def is_safe_redirect_url(target: Optional[str]) -> bool:
    """Comprueba que una URL de redirección sea estrictamente relativa al mismo origen."""
    if not target:
        return False
    s = str(target).strip()
    if not s or any(ch in s for ch in ("\r", "\n", "\t", "\\", "\x00")):
        return False
    if not s.startswith("/") or s.startswith("//"):
        return False
    parsed = urllib.parse.urlparse(s)
    return parsed.scheme == "" and parsed.netloc == ""


def _is_non_public_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_public_http_url(url: str) -> str:
    """
    Valida que una URL externa use http/https público y no apunte a direcciones internas
    (loopback, RFC1918, link-local / cloud metadata 169.254.169.254, etc.).
    """
    clean = str(url or "").strip()
    if not clean or any(ch in clean for ch in ("\r", "\n", "\x00")):
        raise ValueError("URL externa no válida.")

    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("La URL debe comenzar por http:// o https://")
    if parsed.username or parsed.password:
        raise ValueError("No se permiten credenciales incrustadas en la URL.")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("La URL debe incluir un dominio o host válido.")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith((".local", ".internal", ".localhost")):
        raise ValueError("No se permiten conexiones a direcciones internas o locales.")

    # 1. Comprobar si ya es un literal IP
    try:
        literal_ip = ipaddress.ip_address(hostname)
        if _is_non_public_ip(literal_ip):
            raise ValueError("Dirección IP privada o reservada no permitida.")
        return clean
    except ValueError as e:
        if "privada" in str(e):
            raise

    # 2. Resolver DNS y validar todas las IPs devueltas
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except OSError:
        # Si DNS falla aquí, la petición posterior fallará igualmente; no permitir bypass
        raise ValueError(f"No se pudo resolver el host remoto: {hostname}")

    for info in infos:
        ip_str = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if _is_non_public_ip(ip_obj):
            raise ValueError("El host resuelve a una dirección IP privada o reservada no permitida.")

    return clean


def safe_read_http_response(resp, max_bytes: int = 8 * 1024 * 1024) -> bytes:
    """Lee un stream HTTP imponiendo un límite estricto de bytes para evitar agotamiento de memoria."""
    data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"La respuesta remota supera el tamaño máximo permitido ({max_bytes // (1024 * 1024)} MB).")
    return data


def sanitize_filename_stem(raw: str, default: str = "archivo", max_len: int = 32) -> str:
    """Normaliza un identificador para usarlo con seguridad en nombres de archivo o descargas."""
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "", str(raw or "").strip())[:max_len]
    return cleaned or default

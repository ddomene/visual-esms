import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from PIL import Image

os.environ.setdefault("ESMS_DEV_MODE", "1")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-secret-pass-2026")
os.environ.setdefault("SECRET_KEY", "pytest-visual-esms-secret-key")

import app as app_mod
from core.demo_service import restablecer_estado_en_blanco
from core.forum_service import FORUM_SOURCES_FILE, load_forum_sources
from core.kit_service import CLUB_KITS_DIR, ensure_generic_kits_catalog
from core.site_config_service import DEFAULT_SITE_CONFIG, save_site_config

ROOT_DIR = Path(__file__).resolve().parent.parent

PUBLIC_ROUTES = [
    "/",
    "/inicio",
    "/primera",
    "/segunda",
    "/competiciones",
    "/coparey",
    "/federacion",
    "/regional",
    "/supercopa",
    "/carrusel-en-vivo",
    "/fair-play",
    "/transferlab",
    "/records",
    "/scouting",
    "/mercado",
    "/buscador",
    "/comparador",
    "/calculadora-liga",
    "/simulador",
    "/prensa",
    "/premios",
    "/ascensos",
    "/calendario",
    "/managers",
    "/estadisticas",
    "/desarrollo",
    "/convocatoria",
    "/alineaciones",
    "/potenciales",
    "/totales",
    "/retiradas",
    "/login",
]

PROTECTED_ADMIN_PAGES = [
    "/admin",
    "/admin/equipos",
    "/admin/camisetas",
    "/admin/enlaces",
    "/admin/competiciones",
    "/admin/calendario",
    "/admin/completar-calendario",
    "/admin/sorteo-copas",
    "/admin/caras/inspector",
    "/admin/retiradas",
    "/cargar_datos",
    "/cargar_resultados",
    "/actualizar_presupuestos",
]


def _make_sample_png(color=(220, 38, 38, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (64, 64), color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def client():
    app_mod.app.config["TESTING"] = True
    restablecer_estado_en_blanco()
    save_site_config(
        site_name=DEFAULT_SITE_CONFIG["site_name"],
        site_subtitle=DEFAULT_SITE_CONFIG["site_subtitle"],
        footer_text="",
    )
    if FORUM_SOURCES_FILE.exists():
        FORUM_SOURCES_FILE.unlink()
    load_forum_sources()

    with app_mod.app.test_client() as c:
        yield c

    # Garantizar que el repositorio siempre vuelve a estado en blanco y valores por defecto
    restablecer_estado_en_blanco()
    save_site_config(
        site_name=DEFAULT_SITE_CONFIG["site_name"],
        site_subtitle=DEFAULT_SITE_CONFIG["site_subtitle"],
        footer_text="",
    )
    if FORUM_SOURCES_FILE.exists():
        FORUM_SOURCES_FILE.unlink()
    load_forum_sources()


def _login_admin(client):
    resp = client.post(
        "/login",
        data={
            "username": os.environ["ADMIN_USERNAME"],
            "password": os.environ["ADMIN_PASSWORD"],
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    return resp


def test_security_admin_protection_and_login(client):
    # Todas las páginas admin redirigen al login sin sesión
    for path in PROTECTED_ADMIN_PAGES:
        r = client.get(path)
        assert r.status_code == 302, f"Expected 302 for unauthenticated {path}, got {r.status_code}"
        assert "/login" in (r.headers.get("Location") or "")

    # Endpoints de mutación y recarga protegidos con 401
    assert client.post("/api/records/recargar").status_code == 401
    assert client.get("/api/records/recargar").status_code == 405
    assert client.post("/api/admin/site-config", json={"site_name": "Hack"}).status_code == 401
    assert client.post("/api/admin/forum-sources", json={"forum_base_url": "https://x.com"}).status_code == 401
    assert client.post("/api/admin/demo/cargar").status_code == 401

    # Rechazar contraseña incorrecta o variante con distinta mayúscula inicial
    bad = client.post(
        "/login",
        data={"username": "admin", "password": "Test-secret-pass-2026"},
    )
    assert bad.status_code == 200
    assert "incorrectos" in bad.get_data(as_text=True).lower()

    # Login correcto
    _login_admin(client)
    assert client.get("/admin").status_code == 200


def test_dynamic_site_branding_change(client):
    # Por defecto muestra Visual ESMS
    html_default = client.get("/").get_data(as_text=True)
    assert "Visual" in html_default and "ESMS" in html_default

    _login_admin(client)
    res = client.post(
        "/api/admin/site-config",
        json={
            "site_name": "SuperLiga Demo",
            "site_subtitle": "Liga Personalizada de Prueba",
            "footer_text": "Pie personalizado SuperLiga",
        },
    )
    assert res.status_code == 200
    assert res.get_json()["config"]["site_name"] == "SuperLiga Demo"

    # El cambio se refleja inmediatamente en portada, inicio y login
    for url in ("/", "/inicio"):
        body = client.get(url).get_data(as_text=True)
        assert "SuperLiga" in body
        assert "Pie personalizado SuperLiga" in body


def test_blank_state_routes_return_ok(client):
    for url in PUBLIC_ROUTES:
        r = client.get(url)
        assert r.status_code == 200, f"Blank state failed on GET {url}: {r.status_code}"

    # Hub de competiciones e inicio deben mostrar 0 competiciones en blanco (sin torneos LFV)
    hub_html = client.get("/competiciones").get_data(as_text=True)
    assert "No hay competiciones creadas todavía" in hub_html
    assert "0 Torneos Activos" in hub_html
    for forbidden_comp in ("Copa Federación", "Copa Regional", "Segunda División"):
        assert forbidden_comp not in hub_html

    inicio_html = client.get("/inicio").get_data(as_text=True)
    assert "No hay competiciones creadas todavía" in inicio_html

    _login_admin(client)
    api_comps = client.get("/api/admin/competiciones").get_json()
    assert api_comps["competiciones"] == []
    for url in PROTECTED_ADMIN_PAGES:
        r = client.get(url)
        assert r.status_code == 200, f"Blank state admin failed on GET {url}: {r.status_code}"


def test_generic_kits_and_kit_importer_single_and_zip(client):
    catalog = ensure_generic_kits_catalog()
    assert len(catalog) == 32
    assert sum(1 for k in catalog if k["tipo"] == "local") == 16
    assert sum(1 for k in catalog if k["tipo"] == "visitante") == 16

    _login_admin(client)

    # 1. Asignar camiseta genérica
    r_gen = client.post(
        "/api/admin/camisetas/generica",
        json={"codigo": "tst", "slot": 1, "generic_id": "local_01"},
    )
    assert r_gen.status_code == 200
    assert (CLUB_KITS_DIR / "tst1.png").exists()

    # 2. Subir camiseta individual 1 a 1
    r_up = client.post(
        "/api/admin/camisetas/subir",
        data={
            "codigo": "tst",
            "slot": "2",
            "imagen": (io.BytesIO(_make_sample_png((30, 64, 175, 255))), "away.png"),
        },
        content_type="multipart/form-data",
    )
    assert r_up.status_code == 200
    assert (CLUB_KITS_DIR / "tst2.png").exists()

    # 3. Inspeccionar y aplicar importación por ZIP con asignación manual
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("camiseta_roja.png", _make_sample_png((200, 20, 20, 255)))
        zf.writestr("camiseta_azul.png", _make_sample_png((20, 80, 200, 255)))
    zip_bytes = zip_buf.getvalue()

    r_insp = client.post(
        "/api/admin/camisetas/zip-inspeccionar",
        data={"archivo_zip": (io.BytesIO(zip_bytes), "kits.zip")},
        content_type="multipart/form-data",
    )
    assert r_insp.status_code == 200
    items = r_insp.get_json()["items"]
    assert len(items) == 2

    asignaciones = [
        {"entry_name": "camiseta_roja.png", "codigo": "zipc", "slot": 1},
        {"entry_name": "camiseta_azul.png", "codigo": "zipc", "slot": 2},
    ]
    r_apply = client.post(
        "/api/admin/camisetas/zip-aplicar",
        data={
            "archivo_zip": (io.BytesIO(zip_bytes), "kits.zip"),
            "asignaciones": json.dumps(asignaciones),
        },
        content_type="multipart/form-data",
    )
    assert r_apply.status_code == 200
    assert (CLUB_KITS_DIR / "zipc1.png").exists()
    assert (CLUB_KITS_DIR / "zipc2.png").exists()

    # 4. Eliminar camiseta
    r_del = client.delete("/api/admin/camisetas/tst/1")
    assert r_del.status_code == 200
    assert not (CLUB_KITS_DIR / "tst1.png").exists()


def test_configurable_external_forum_sources(client):
    _login_admin(client)
    payload = {
        "forum_base_url": "https://mi-liga-ejemplo.foroactivo.com",
        "gesliga_urls": {
            "Primera": "https://gesliga.com/Calendario.aspx?Liga=111111",
            "Segunda": "",
        },
        "resultados_subforos": {
            "primera": "https://mi-liga-ejemplo.foroactivo.com/f1-primera",
        },
        "equipos_dropbox_urls": {
            "aur": "https://dl.dropbox.com/s/demo/aur.txt?dl=1",
        },
        "equipos_foro_hilos": {
            "aur": "/t10-aurora",
        },
        "presupuestos_foro_hilos": {},
        "subforos_clubes": {},
    }
    res = client.post("/api/admin/forum-sources", json=payload)
    assert res.status_code == 200
    saved = res.get_json()["sources"]
    assert saved["forum_base_url"] == "https://mi-liga-ejemplo.foroactivo.com"
    assert saved["equipos_dropbox_urls"]["aur"] == "https://dl.dropbox.com/s/demo/aur.txt?dl=1"

    page = client.get("/admin/enlaces")
    assert page.status_code == 200
    assert "mi-liga-ejemplo.foroactivo.com" in page.get_data(as_text=True)


def test_fictional_demo_lifecycle_and_routes(client):
    _login_admin(client)

    # Cargar demo ficticia (Liga + Copa)
    res_load = client.post("/api/admin/demo/cargar")
    assert res_load.status_code == 200
    body = res_load.get_json()
    assert body["equipos"] == 8
    assert body["partidos_liga"] == 16
    assert body["partidos_copa"] == 7

    # Verificar que en modo demo SOLO aparecen las 2 competiciones de la demo (Liga + Copa)
    api_comps_demo = client.get("/api/admin/competiciones").get_json()["competiciones"]
    assert [c["slug"] for c in api_comps_demo] == ["primera", "rey"]

    hub_demo_html = client.get("/competiciones").get_data(as_text=True)
    assert "Primera División (Demo)" in hub_demo_html
    assert "Copa Demo" in hub_demo_html
    assert "2 Torneos Activos" in hub_demo_html
    for unwanted in ("Segunda División", "Copa Federación", "Copa Regional"):
        assert unwanted not in hub_demo_html

    # Verificar vistas clave con datos de la demo (salir de admin para probar también /login -> 200)
    client.get("/logout")
    for url in PUBLIC_ROUTES + ["/equipo/aur", "/presupuesto/aur", "/reporte/Primera/J1/aur_fer"]:
        r = client.get(url)
        assert r.status_code == 200, f"Demo state failed on GET {url}: {r.status_code}"

    # Verificar que existen escudos y camisetas asignadas a los clubes demo
    assert (ROOT_DIR / "static" / "escudos" / "aur.png").exists()
    assert (CLUB_KITS_DIR / "aur1.png").exists()
    assert (CLUB_KITS_DIR / "aur2.png").exists()

    # Restablecer a estado en blanco (volver a entrar como admin)
    _login_admin(client)
    res_reset = client.post("/api/admin/demo/restablecer")
    assert res_reset.status_code == 200
    assert client.get("/api/admin/competiciones").get_json()["competiciones"] == []
    status_after = client.get("/api/demo/status").get_json()
    assert status_after["is_blank_state"] is True
    assert status_after["demo_active"] is False
    assert not (ROOT_DIR / "static" / "escudos" / "aur.png").exists()
    assert not (CLUB_KITS_DIR / "aur1.png").exists()


def test_no_leaked_secrets_or_private_urls_in_source():
    forbidden = ["RedPikachu", "raichuplay09#", "lfv_esms_admin_secret_key", "laligafv.foroactivo.com", "dl.dropbox.com/scl/fi/"]
    for folder in (ROOT_DIR, ROOT_DIR / "core", ROOT_DIR / "templates", ROOT_DIR / "scripts"):
        if folder == ROOT_DIR:
            files = [p for p in folder.iterdir() if p.is_file() and p.suffix in (".py", ".md", ".txt", ".json")]
        else:
            files = [p for p in folder.rglob("*") if p.is_file() and p.suffix in (".py", ".html", ".json") and "__pycache__" not in p.parts]
        for fpath in files:
            content = fpath.read_text(encoding="utf-8", errors="ignore")
            for needle in forbidden:
                assert needle not in content, f"Forbidden secret/URL '{needle}' found in {fpath}"


def test_path_traversal_and_input_hardening(client):
    from core.press_service import _resolver_archivo_reporte_path

    # 1. Exportar ZIP nunca puede salir de competiciones/
    for bad_query in (
        "carpeta=../../",
        "carpeta=C:/Windows",
        "carpeta=/etc",
        "competicion=Primera&ronda=../../",
        "competicion=..&ronda=..",
    ):
        resp = client.get(f"/api/resultados/exportar_zip?{bad_query}")
        assert resp.status_code == 400, f"Expected 400 for exportar_zip?{bad_query}, got {resp.status_code}"

    # 2. Resolucion de actas bloquea path traversal y rutas absolutas
    assert app_mod._resolver_archivo_reporte("..", "..", "salarios") is None
    assert app_mod._resolver_archivo_reporte("Primera", "../../", "salarios.txt") is None
    assert app_mod._resolver_archivo_reporte("Primera", "C:/Windows", "win.ini") is None
    assert _resolver_archivo_reporte_path("..", "..", "salarios") is None
    assert client.get("/reporte/Primera/..%2F..%2F/salarios?raw=1").status_code == 404

    # 3. Presupuesto valida codigo de club y evita HTTP 500 con posicion invalida
    assert client.get("/presupuesto/no_existe").status_code == 404
    assert client.get("/presupuesto/..%2Fsalarios").status_code == 404

    # Cargar demo brevemente para validar POST con posicion no numerica
    _login_admin(client)
    assert client.post("/api/admin/demo/cargar").status_code == 200
    r_bad_pos = client.post("/presupuesto/aur", data={"posicion": "no_es_numero"})
    assert r_bad_pos.status_code == 200
    assert client.post("/api/admin/demo/restablecer").status_code == 200


def test_ssrf_and_open_redirect_protection():
    import pytest
    from core.security_utils import is_safe_redirect_url, validate_public_http_url

    # Bloqueo SSRF de hosts internos, loopback y metadata cloud
    blocked_urls = [
        "http://127.0.0.1:5000/admin",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/secret",
        "http://192.168.1.1/router",
        "http://[::1]/",
        "file:///etc/passwd",
        "ftp://example.com/file.txt",
        "https://user:pass@example.com/test",
    ]
    for bad_url in blocked_urls:
        with pytest.raises(ValueError):
            validate_public_http_url(bad_url)

    # Open Redirect: rechazar externos, protocol-relative y backslashes
    for bad_next in ("https://evil.com", "//evil.com", "/\\evil.com", "/admin\r\nX-Injected: 1", ""):
        assert not is_safe_redirect_url(bad_next), f"Should reject redirect: {bad_next!r}"
    for good_next in ("/admin", "/admin/camisetas", "/competiciones?tab=1"):
        assert is_safe_redirect_url(good_next), f"Should allow redirect: {good_next!r}"


def test_security_headers_and_zero_lfv_branding_leaks(client):
    resp = client.get("/inicio")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

    for path in ("/inicio", "/potenciales", "/potencialesV2", "/simulador", "/estadisticas/supercopa", "/palmares"):
        r = client.get(path)
        assert r.status_code == 200
        html = r.get_data(as_text=True)
        assert "LFV" not in html, f"Residual 'LFV' found in rendered HTML of {path}"
        assert "lfv.es" not in html.lower(), f"Residual 'lfv.es' found in rendered HTML of {path}"


def test_first_run_admin_setup_and_404_lockout(client, monkeypatch):
    from core.admin_auth_service import ADMIN_CREDENTIALS_FILE

    # 1. Cuando ya existe cuenta por entorno, /admin/setup debe devolver 404
    assert client.get("/admin/setup").status_code == 404
    assert client.post("/admin/setup", data={"username": "otro", "password": "Password123", "password_confirm": "Password123"}).status_code == 404

    # 2. Simular instalación completamente limpia sin cuenta de administrador
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD_HASH", raising=False)
    monkeypatch.delenv("ALLOW_DEFAULT_ADMIN", raising=False)
    if ADMIN_CREDENTIALS_FILE.exists():
        ADMIN_CREDENTIALS_FILE.unlink()

    try:
        # Entrar a /admin o /login sin ninguna cuenta lleva automáticamente al formulario de registro
        r_admin = client.get("/admin", follow_redirects=False)
        assert r_admin.status_code == 302
        assert "/admin/setup" in (r_admin.headers.get("Location") or "")

        r_login = client.get("/login", follow_redirects=False)
        assert r_login.status_code == 302
        assert "/admin/setup" in (r_login.headers.get("Location") or "")

        r_api = client.post("/api/admin/site-config", json={"site_name": "X"})
        assert r_api.status_code == 401
        assert r_api.get_json().get("setup_required") is True

        # El formulario de registro es accesible mientras no haya cuenta
        r_form = client.get("/admin/setup")
        assert r_form.status_code == 200
        assert "Crear Cuenta de Administrador" in r_form.get_data(as_text=True)

        # Validaciones: contraseña corta o no coincidente rechazada sin crear archivo
        r_short = client.post(
            "/admin/setup",
            data={"username": "comisionado", "password": "123", "password_confirm": "123"},
        )
        assert r_short.status_code == 400
        assert not ADMIN_CREDENTIALS_FILE.exists()

        r_mismatch = client.post(
            "/admin/setup",
            data={"username": "comisionado", "password": "MiClaveSegura2026", "password_confirm": "OtraClave2026"},
        )
        assert r_mismatch.status_code == 400
        assert not ADMIN_CREDENTIALS_FILE.exists()

        # Registro correcto: crea credenciales cifradas (hash), inicia sesión y redirige a /admin
        r_ok = client.post(
            "/admin/setup",
            data={
                "username": "comisionado",
                "password": "MiClaveSegura2026",
                "password_confirm": "MiClaveSegura2026",
            },
            follow_redirects=False,
        )
        assert r_ok.status_code == 302
        assert "/admin" in (r_ok.headers.get("Location") or "")
        assert ADMIN_CREDENTIALS_FILE.is_file()

        saved_raw = ADMIN_CREDENTIALS_FILE.read_text(encoding="utf-8")
        assert "MiClaveSegura2026" not in saved_raw  # Nunca en texto plano
        saved = json.loads(saved_raw)
        assert saved["username"] == "comisionado"
        assert saved["password_hash"]

        # Sesión ya iniciada: /admin accesible
        assert client.get("/admin").status_code == 200

        # CRÍTICO: una vez existe la cuenta, /admin/setup devuelve 404 (GET y POST)
        assert client.get("/admin/setup").status_code == 404
        assert client.post(
            "/admin/setup",
            data={"username": "intruso", "password": "OtraClaveSegura99", "password_confirm": "OtraClaveSegura99"},
        ).status_code == 404

        # Incluso tras cerrar sesión, /admin/setup sigue dando 404 y /admin redirige a /login
        client.get("/logout")
        assert client.get("/admin/setup").status_code == 404
        assert client.post(
            "/admin/setup",
            data={"username": "intruso", "password": "OtraClaveSegura99", "password_confirm": "OtraClaveSegura99"},
        ).status_code == 404

        r_after_logout = client.get("/admin", follow_redirects=False)
        assert r_after_logout.status_code == 302
        assert "/login" in (r_after_logout.headers.get("Location") or "")

        # Login con la cuenta recién registrada funciona y rechaza claves incorrectas
        r_bad = client.post("/login", data={"username": "comisionado", "password": "ClaveIncorrecta"})
        assert r_bad.status_code == 200
        assert "incorrectos" in r_bad.get_data(as_text=True).lower()

        r_good = client.post(
            "/login",
            data={"username": "comisionado", "password": "MiClaveSegura2026"},
            follow_redirects=False,
        )
        assert r_good.status_code == 302
        assert client.get("/admin").status_code == 200
    finally:
        if ADMIN_CREDENTIALS_FILE.exists():
            ADMIN_CREDENTIALS_FILE.unlink()


def test_run_local_dependency_validator():
    import run_local

    pkg_names = {pkg for _, pkg in run_local.REQUIRED_DEPENDENCIES}
    assert {"Flask", "Pillow", "requests", "beautifulsoup4", "Flask-Compress"}.issubset(pkg_names)
    assert run_local.check_python_version() is True
    assert run_local.check_dependencies(auto_install=False) is True



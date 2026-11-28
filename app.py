from flask import Flask, render_template, request, redirect, url_for, jsonify, abort, session, send_file, Response
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
import io
import zipfile
import json
import os, re
import logging
from datetime import datetime
from core.constants import *
from core.finance_service import *
from core.league_service import *
from core.player_service import *
from pathlib import Path
import unicodedata
from core.parser.parser_competicion import ParserCompeticion
from core.bracket.bracket_builder import bracket_builder
from core.parser_reporte.parser_reporte import ParserReporte
from core.estadisticas.ranking import RankingService
from core.performance_service import construir_rendimiento_equipo
from core.comparator_service import construir_comparativa_clubes, construir_catalogo_jugadores_comparador
from core.carrusel_service import construir_datos_carrusel, CONFIG_COMPETICIONES, listar_jornadas_disponibles, normalizar_competicion_slug
from core.forum_service import ForumService, get_forum_base_url, get_resultados_subforos
from core.site_config_service import (
    load_local_env_file,
    get_secret_key,
    load_site_config,
    save_site_config,
    get_site_name,
    get_site_context,
)
from core.security_utils import (
    is_safe_redirect_url,
    safe_resolve_under,
    sanitize_filename_stem,
)
from core.admin_auth_service import (
    AdminAlreadyExistsError,
    get_admin_username,
    has_admin_account,
    is_using_default_admin,
    register_initial_admin,
    verify_admin_credentials,
)
from core.season_service import (
    season_path,
    sync_equipos_liga,
    get_active_season_id,
    get_season_info,
    get_temporadas_disponibles,
    obtener_metricas_temporada,
    build_palmares_view_data,
    build_ascensos_view_data,
    detectar_propuesta_cierre_temporada,
    crear_nueva_temporada,
    actualizar_palmares_temporada,
)

load_local_env_file()

app = Flask(__name__)

# Límites de subida y cookies de sesión seguras
app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "32")) * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("SESSION_COOKIE_SECURE", "").lower() in ("1", "true", "yes")

MAX_ZIP_FILE_BYTES = 10 * 1024 * 1024     # 10 MB por archivo extraído
MAX_ZIP_TOTAL_BYTES = 64 * 1024 * 1024    # 64 MB descomprimidos totales por ZIP

# Inicialización de la base de datos de analítica de visitas
try:
    from core.analytics_service import init_analytics_db
    init_analytics_db()
except Exception as _e_init:
    print(f"[Analytics] Advertencia en inicialización de DB: {_e_init}")
app.config['JSON_AS_ASCII'] = False

# Compresión HTTP de alto rendimiento (Gzip / Brotli)
try:
    from flask_compress import Compress
    compress = Compress()
    compress.init_app(app)
    app.config['COMPRESS_MIMETYPES'] = [
        'text/html', 'text/css', 'text/xml', 'application/json',
        'application/javascript', 'text/javascript', 'image/svg+xml'
    ]
    app.config['COMPRESS_LEVEL'] = 6
    app.config['COMPRESS_MIN_SIZE'] = 500
except Exception as _e_comp:
    print(f"[Compress] Advertencia: {_e_comp}")

# Caché HTTP y recarga de plantillas en vivo (desarrollo local)
if os.environ.get("ESMS_DEV_MODE") == "1" or os.environ.get("FLASK_ENV") == "development":
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
    app.config['TEMPLATES_AUTO_RELOAD'] = True
    app.jinja_env.auto_reload = True
else:
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 43200
    app.config['TEMPLATES_AUTO_RELOAD'] = False
    app.jinja_env.auto_reload = False
app.secret_key = get_secret_key()


def _safe_read_zip_member(zf: zipfile.ZipFile, item: zipfile.ZipInfo, remaining_budget: int) -> bytes:
    """Lee un miembro de un ZIP protegiendo contra zip bombs."""
    if item.file_size > MAX_ZIP_FILE_BYTES or item.file_size > remaining_budget:
        raise ValueError(f"El archivo '{item.filename}' excede el tamaño máximo permitido.")
    with zf.open(item) as src:
        data = src.read(min(MAX_ZIP_FILE_BYTES, remaining_budget) + 1)
    if len(data) > MAX_ZIP_FILE_BYTES or len(data) > remaining_budget:
        raise ValueError(f"El archivo '{item.filename}' excede el límite de descompresión permitido.")
    return data


@app.before_request
def _before_request_sync_season():
    req_temp = (request.args.get("temporada_activa") or "").strip().upper()
    if req_temp:
        for t in get_temporadas_disponibles():
            if t["id"].upper() == req_temp:
                session["temporada_activa"] = t["id"]
                break
    try:
        from core.team_service import sync_custom_teams_into_constants
        sync_custom_teams_into_constants()
    except Exception:
        pass
    sync_equipos_liga()

    # Telemetría y registro de analítica de visitas (GET en páginas del usuario)
    if request.method == "GET":
        p = request.path
        if not (p.startswith("/static/") or p.startswith("/api/") or p in ("/favicon.ico", "/robots.txt", "/sitemap.xml")):
            try:
                from core.analytics_service import registrar_visita
                registrar_visita(
                    path=p,
                    ip=request.headers.get("X-Forwarded-For", request.remote_addr),
                    accept_language=request.headers.get("Accept-Language", ""),
                    user_agent=request.headers.get("User-Agent", ""),
                    referrer=request.referrer or "",
                    headers=dict(request.headers),
                )
            except Exception:
                pass


@app.context_processor
def _inject_season_context():
    temp_actual = get_season_info()
    try:
        from core.team_service import sync_custom_teams_into_constants
        sync_custom_teams_into_constants()
    except Exception:
        pass
    try:
        from core.competition_service import get_all_competitions
        comp_activas = get_all_competitions(temp_actual.get("id"))
    except Exception:
        comp_activas = []
    ctx = {
        "temporada_actual": temp_actual,
        "temporadas_disponibles": get_temporadas_disponibles(),
        "equipos": equipos_liga,
        "competiciones_activas": comp_activas,
        "forum_base_url": get_forum_base_url(),
    }
    ctx.update(get_site_context(equipos_liga, using_default_admin=_is_using_default_admin()))
    return ctx


@app.after_request
def _add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
    return response

# ============================================================
#  🔐 AUTENTICACIÓN Y REGISTRO ÚNICO DE ADMINISTRADOR
# ============================================================


def _get_admin_username() -> str:
    return get_admin_username()


def _is_using_default_admin() -> bool:
    return is_using_default_admin()


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get("is_admin"):
            if not has_admin_account():
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({
                        "status": "error",
                        "success": False,
                        "setup_required": True,
                        "error": "No existe ninguna cuenta de administrador. Regístrala en /admin/setup."
                    }), 401
                return redirect(url_for("admin_setup", next=request.path))
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({
                    "status": "error",
                    "success": False,
                    "error": "No autorizado. Inicia sesión como administrador."
                }), 401
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function


@app.route("/admin/setup", methods=["GET", "POST"])
def admin_setup():
    """
    Registro único de la cuenta de administrador inicial.
    En cuanto exista una cuenta de administración (por entorno o registrada en disco),
    esta ruta queda bloqueada permanentemente devolviendo HTTP 404.
    """
    if has_admin_account():
        abort(404)

    error = None
    username_value = ""
    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        username_value = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        password_confirm = request.form.get("password_confirm") or ""

        try:
            created = register_initial_admin(username_value, password, password_confirm)
        except AdminAlreadyExistsError:
            abort(404)
        except ValueError as e:
            error = str(e)
            return (
                render_template(
                    "admin_setup.html",
                    error=error,
                    username_value=username_value,
                    next_url=next_url,
                    equipos=equipos_liga,
                ),
                400,
            )

        session["is_admin"] = True
        session["admin_user"] = created["username"]
        if is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "admin_setup.html",
        error=error,
        username_value=username_value,
        next_url=next_url,
        equipos=equipos_liga,
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("is_admin"):
        return redirect(url_for("admin_dashboard"))

    next_url = request.args.get("next") or request.form.get("next") or ""
    if not has_admin_account():
        return redirect(url_for("admin_setup", next=next_url) if next_url else url_for("admin_setup"))

    error = None

    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        ok, err_msg, canonical_user = verify_admin_credentials(username, password)
        if ok:
            session["is_admin"] = True
            session["admin_user"] = canonical_user or _get_admin_username()
            if is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("admin_dashboard"))
        error = err_msg

    return render_template("login.html", error=error, next_url=next_url, equipos=equipos_liga)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/admin/caras/inspector")
@admin_required
def admin_inspector_caras():
    return render_template(
        "admin_inspector_caras.html",
        admin_user=session.get("admin_user", "admin"),
    )


def _render_retiradas_view():
    from core.retirements_service import generar_informe_retiradas

    temporadas = get_temporadas_disponibles()
    ids_validos = {temporada["id"] for temporada in temporadas}
    temporada_solicitada = request.args.get("temporada")
    temporada_id = (
        temporada_solicitada
        if temporada_solicitada in ids_validos
        else get_active_season_id()
    )

    informe = generar_informe_retiradas(temporada_id)
    return render_template(
        "admin_retiradas.html",
        admin_user=session.get("admin_user") if session.get("is_admin") else None,
        informe=informe,
        temporadas=temporadas,
        temporada_id=temporada_id,
        equipos=equipos_liga,
        temporada_actual=get_season_info(temporada_id),
    )


@app.route("/retiradas")
def retiradas_public():
    return _render_retiradas_view()


@app.route("/admin/retiradas")
@admin_required
def admin_retiradas():
    return _render_retiradas_view()


@app.route("/admin")
@admin_required
def admin_dashboard():
    # Resumen de presupuestos
    resumen_presupuestos = ForumService.obtener_resumen_presupuestos()
    total_equipos = len(resumen_presupuestos)
    presupuestos_sincronizados = sum(1 for r in resumen_presupuestos if r["archivo_existe"] and r["num_lineas"] > 0)
    saldo_total = round(sum(r["saldo_actual"] for r in resumen_presupuestos if r["archivo_existe"]), 2)

    # Resumen de jornadas de plantillas en Liga
    dir_liga = season_path("competiciones/Liga")
    jornadas_liga = []
    if dir_liga.exists():
        jornadas_liga = sorted(
            [d.name for d in dir_liga.iterdir() if d.is_dir() and d.name.startswith("J") and d.name[1:].isdigit()],
            key=lambda x: int(x[1:])
        )
    ultima_jornada_liga = jornadas_liga[-1] if jornadas_liga else "Ninguna"

    propuesta_nueva_temporada = detectar_propuesta_cierre_temporada()
    temporadas_metricas = [obtener_metricas_temporada(t) for t in get_temporadas_disponibles()]
    palmares_data = build_palmares_view_data()

    from core.calendar_service import CalendarService
    eventos_cal = CalendarService.get_calendar_events()
    total_eventos_calendario = len(eventos_cal)
    eventos_cal_planificados = sum(1 for e in eventos_cal if e.get("estado") == "Planificado")

    from core.player_scraper_service import obtener_estadisticas_caras
    stats_caras = obtener_estadisticas_caras()

    return render_template(
        "admin_dashboard.html",
        equipos=equipos_liga,
        admin_user=session.get("admin_user", _get_admin_username()),
        total_equipos=total_equipos,
        presupuestos_sincronizados=presupuestos_sincronizados,
        presupuestos_pendientes=total_equipos - presupuestos_sincronizados,
        saldo_total=saldo_total,
        total_jornadas_liga=len(jornadas_liga),
        ultima_jornada_liga=ultima_jornada_liga,
        total_subforos=len(get_resultados_subforos()),
        propuesta_nueva_temporada=propuesta_nueva_temporada,
        temporadas_metricas=temporadas_metricas,
        palmares_data=palmares_data,
        total_eventos_calendario=total_eventos_calendario,
        eventos_cal_planificados=eventos_cal_planificados,
        stats_caras=stats_caras,
    )


@app.route("/api/admin/crear_temporada", methods=["POST"])
@admin_required
def api_admin_crear_temporada():
    data = request.get_json() or {}
    campeones = data.get("campeones") or {}
    ascendidos = data.get("ascendidos") or []
    descendidos = data.get("descendidos") or []
    activar = bool(data.get("activar", True))

    try:
        nueva_temp = crear_nueva_temporada(
            campeones_cierre=campeones,
            ascendidos_ids=ascendidos,
            descendidos_ids=descendidos,
            activar_inmediatamente=activar,
        )
        if activar:
            session["temporada_activa"] = nueva_temp["id"]
            sync_equipos_liga(nueva_temp["id"])
        _RANKING_CACHE.clear()
        return jsonify({
            "status": "ok",
            "temporada": nueva_temp,
            "mensaje": f"{nueva_temp['nombre']} creada correctamente con carpetas en blanco y divisiones actualizadas.",
        })
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/actualizar_palmares", methods=["POST"])
@admin_required
def api_admin_actualizar_palmares():
    data = request.get_json() or {}
    numero = int(data.get("numero", get_season_info().get("numero", 3)))
    campeones = data.get("campeones") or {}
    estado = data.get("estado")
    try:
        actualizado = actualizar_palmares_temporada(numero=numero, campeones=campeones, estado=estado)
        return jsonify({"status": "ok", "palmares": actualizado, "mensaje": f"Palmarés de la Temporada {numero} actualizado correctamente."})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/exportar_datos", methods=["GET"])
@admin_required
def api_admin_exportar_datos():
    """Genera un archivo ZIP con las carpetas competiciones y presupuestos de la temporada activa."""
    sid = get_active_season_id()
    buf = io.BytesIO()

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        comp_dir = season_path("competiciones")
        if comp_dir.exists():
            for root, _, files in os.walk(comp_dir):
                for f in files:
                    p = Path(root) / f
                    rel_p = p.relative_to(comp_dir.parent)
                    zf.write(p, arcname=str(rel_p).replace("\\", "/"))

        pres_dir = season_path("presupuestos")
        if pres_dir.exists():
            for root, _, files in os.walk(pres_dir):
                for f in files:
                    p = Path(root) / f
                    rel_p = p.relative_to(pres_dir.parent)
                    zf.write(p, arcname=str(rel_p).replace("\\", "/"))

        cal_path = season_path("calendario.json")
        if cal_path.exists():
            zf.write(cal_path, arcname="calendario.json")

    buf.seek(0)
    slug_site = re.sub(r"[^a-z0-9]+", "_", get_site_name().lower()).strip("_") or "visual_esms"
    filename = f"{slug_site}_datos_{sid}.zip"
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/zip"
    )


@app.route("/api/admin/importar_datos", methods=["POST"])
@admin_required
def api_admin_importar_datos():
    """Recibe un archivo ZIP y extrae las carpetas competiciones y presupuestos en la temporada activa."""
    if "archivo_zip" not in request.files:
        return jsonify({"status": "error", "error": "No se subió ningún archivo."}), 400

    f = request.files["archivo_zip"]
    if not f.filename or not f.filename.lower().endswith(".zip"):
        return jsonify({"status": "error", "error": "El archivo debe ser un .ZIP válido."}), 400

    try:
        sid = get_active_season_id()
        base_temporada = season_path("")
        base_temporada.mkdir(parents=True, exist_ok=True)

        total_archivos = 0
        remaining_bytes = MAX_ZIP_TOTAL_BYTES
        with zipfile.ZipFile(f, "r") as zf:
            for item in zf.infolist():
                name = item.filename.replace("\\", "/")
                if ".." in name or name.startswith("/") or name.startswith("\\"):
                    continue

                if not (name.startswith("competiciones/") or name.startswith("presupuestos/") or name == "calendario.json"):
                    continue

                dest_path = safe_resolve_under(base_temporada, name)
                if not dest_path:
                    continue

                if item.is_dir():
                    dest_path.mkdir(parents=True, exist_ok=True)
                else:
                    content = _safe_read_zip_member(zf, item, remaining_bytes)
                    remaining_bytes -= len(content)
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    dest_path.write_bytes(content)
                    total_archivos += 1

        return jsonify({
            "status": "ok",
            "mensaje": f"Se han importado y actualizado {total_archivos} archivos correctamente en la temporada {sid}."
        })
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500

# ============================================================
#  📸 GESTOR Y DESCARGADOR DE CARAS MULTI-FUENTE
# ============================================================
@app.route("/api/admin/caras/stats", methods=["GET"])
@admin_required
def api_admin_caras_stats():
    """Retorna las estadísticas del estado de caras y fuentes disponibles."""
    from core.player_scraper_service import obtener_estadisticas_caras, FUENTES_DISPONIBLES
    stats = obtener_estadisticas_caras()
    fuentes_info = [
        {"id": k, "nombre": v["nombre"], "descripcion": v["descripcion"], "badge_color": v["badge_color"]}
        for k, v in FUENTES_DISPONIBLES.items()
    ]
    stats["fuentes_disponibles"] = fuentes_info
    stats["status"] = "ok"
    stats["stats"] = dict(stats)
    return jsonify(stats)


@app.route("/api/admin/caras/descargar-jugador", methods=["POST"])
@admin_required
def api_admin_caras_descargar_jugador():
    """Descarga la foto de un jugador específico."""
    from core.player_scraper_service import buscar_y_guardar_cara_jugador
    data = request.get_json(silent=True) or {}
    player_name = data.get("player")
    club_hint = data.get("club", "")
    fuentes = data.get("fuentes")
    force = bool(data.get("force", False))

    if not player_name:
        return jsonify({"success": False, "error": "Falta el nombre del jugador"}), 400

    res = buscar_y_guardar_cara_jugador(player_name, club_hint, fuentes=fuentes, force=force)
    return jsonify(res)


@app.route("/api/simulador/h2h", methods=["GET", "POST"])
def api_simulador_h2h():
    from core.simulator_service import buscar_h2h_historico
    if request.method == "POST":
        req_data = request.get_json() or {}
        eq1 = req_data.get("eq1", "fcb")
        eq2 = req_data.get("eq2", "rma")
    else:
        eq1 = request.args.get("eq1", "fcb")
        eq2 = request.args.get("eq2", "rma")

    h2h_data = buscar_h2h_historico(eq1, eq2)
    return jsonify({
        "status": "ok",
        "equipo_local_id": eq1,
        "equipo_visitante_id": eq2,
        "h2h": h2h_data
    })


@app.route("/api/admin/caras/stream", methods=["GET"])
@admin_required
def api_admin_caras_stream():
    """Endpoint SSE para emitir el progreso en tiempo real de la descarga masiva."""
    from core.player_scraper_service import procesar_caras_stream
    club_id = request.args.get("club") or "todos"
    solo_sin_foto = request.args.get("solo_sin_foto", "true").lower() in ("1", "true", "yes")
    fuentes_raw = request.args.get("fuentes")
    fuentes = [f.strip() for f in fuentes_raw.split(",") if f.strip()] if fuentes_raw else None
    limite_raw = request.args.get("limite")
    limite = int(limite_raw) if limite_raw and limite_raw.isdigit() else None

    def event_stream():
        for update in procesar_caras_stream(
            club_id=club_id,
            solo_sin_foto=solo_sin_foto,
            fuentes=fuentes,
            max_jugadores=limite
        ):
            yield f"data: {json.dumps(update)}\n\n"

    response = Response(event_stream(), mimetype="text/event-stream")
    response.headers["Cache-Control"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@app.route("/api/admin/caras/cancelar", methods=["POST"])
@admin_required
def api_admin_caras_cancelar():
    """Detiene el proceso de descarga por lotes."""
    from core.player_scraper_service import cancelar_proceso_descarga
    cancelar_proceso_descarga()
    return jsonify({"status": "ok", "message": "Orden de cancelación enviada."})


# ============================================================
# API INSPECTOR Y CONTROL DE CALIDAD DE FOTOS DE JUGADORES
# ============================================================

@app.route("/api/admin/caras/inspector/jugadores", methods=["GET"])
@admin_required
def api_admin_caras_inspector_jugadores():
    """Retorna la lista paginada y filtrada de jugadores para el inspector de caras."""
    from core.player_scraper_service import obtener_jugadores_para_inspector
    club = request.args.get("club", "todos")
    division = request.args.get("division", "todos")
    estado = request.args.get("estado", "todos")
    posicion = request.args.get("posicion", "todos")
    busqueda = request.args.get("q", "")
    try:
        pagina = int(request.args.get("page", 1))
    except (ValueError, TypeError):
        pagina = 1
    try:
        por_pagina = int(request.args.get("per_page", 24))
    except (ValueError, TypeError):
        por_pagina = 24

    res = obtener_jugadores_para_inspector(
        club_id=club,
        division=division,
        posicion=posicion,
        filtro_estado=estado,
        busqueda=busqueda,
        pagina=pagina,
        por_pagina=por_pagina
    )
    return jsonify({"status": "ok", **res})


@app.route("/api/admin/caras/inspector/aprobar", methods=["POST"])
@admin_required
def api_admin_caras_inspector_aprobar():
    """Marca o desmarca la foto de un jugador como aprobada."""
    from core.player_scraper_service import marcar_cara_aprobada
    req = request.get_json() or {}
    player = req.get("player_name", "").strip()
    if not player:
        return jsonify({"status": "error", "message": "Nombre de jugador requerido"}), 400
    aprobada = bool(req.get("aprobada", True))
    fuente = req.get("fuente", "manual_admin")
    res = marcar_cara_aprobada(player, aprobada=aprobada, fuente=fuente)
    if res.get("status") != "ok":
        return jsonify(res), 500
    return jsonify({"status": "ok", **res})


@app.route("/api/admin/caras/inspector/rechazar", methods=["POST"])
@admin_required
def api_admin_caras_inspector_rechazar():
    """Guarda la foto en la lista persistente de fotos rechazadas."""
    from core.player_scraper_service import marcar_cara_rechazada
    req = request.get_json() or {}
    player = req.get("player_name", "").strip()
    if not player:
        return jsonify({"status": "error", "message": "Nombre de jugador requerido"}), 400
    res = marcar_cara_rechazada(player, fuente=req.get("fuente", "manual_admin"))
    if res.get("status") != "ok":
        return jsonify(res), 500
    return jsonify({"status": "ok", **res})


@app.route("/api/admin/caras/inspector/candidatas", methods=["POST"])
@admin_required
def api_admin_caras_inspector_candidatas():
    """Busca y propone hasta 8 fotos candidatas para un jugador permitiendo un nombre de búsqueda alternativo."""
    from core.player_scraper_service import buscar_8_candidatas_foto
    req = request.get_json() or {}
    player = req.get("player_name", "").strip()
    query = req.get("query", "").strip()
    club = req.get("club", "").strip()
    if not query:
        query = player.replace("_", " ").strip()
    if not query:
        return jsonify({"status": "error", "message": "Consulta de búsqueda vacía"}), 400

    candidatas = buscar_8_candidatas_foto(query, club_hint=club)
    return jsonify({
        "status": "ok",
        "player": player,
        "query": query,
        "total": len(candidatas),
        "candidatas": candidatas
    })


@app.route("/api/admin/caras/inspector/seleccionar-candidata", methods=["POST"])
@admin_required
def api_admin_caras_inspector_seleccionar_candidata():
    """Aplica la foto elegida por el admin como foto oficial del jugador, recortando a 256x256 y marcándola aprobada."""
    from core.player_scraper_service import aplicar_foto_elegida
    req = request.get_json() or {}
    player = req.get("player_name", "").strip()
    image_url = req.get("image_url", "").strip()
    fuente = req.get("fuente", "seleccion_admin")
    if not player or not image_url:
        return jsonify({"status": "error", "message": "Parámetros incompletos (player_name e image_url requeridos)"}), 400

    try:
        res = aplicar_foto_elegida(player, image_url, fuente=fuente)
        return jsonify({"status": "ok", **res})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Error al procesar y guardar la imagen: {str(e)}"}), 500

# ============================================================
#  🏠 SELECTOR DE TEMPORADAS Y PÁGINA PRINCIPAL
# ============================================================
@app.route("/")
def home():
    temporadas_lista = [obtener_metricas_temporada(t) for t in get_temporadas_disponibles()]
    palmares_resumen = build_palmares_view_data()
    ascensos_resumen = build_ascensos_view_data()
    return render_template(
        "temporadas_dashboard.html",
        equipos=equipos_liga,
        temporadas_lista=temporadas_lista,
        palmares_resumen=palmares_resumen,
        ascensos_resumen=ascensos_resumen,
    )


@app.route("/seleccionar_temporada/<season_id>")
def seleccionar_temporada(season_id):
    sid = (season_id or "").strip().upper()
    temporadas_disp = get_temporadas_disponibles()
    valid_ids = {t["id"].upper(): t["id"] for t in temporadas_disp}
    if sid in valid_ids:
        session["temporada_activa"] = valid_ids[sid]
        sync_equipos_liga(valid_ids[sid])

    next_url = (request.args.get("next") or "").strip()
    if next_url and next_url.startswith("/") and not next_url.startswith("//"):
        return redirect(next_url)
    return redirect(url_for("inicio_temporada"))


@app.route("/inicio")
@app.route("/temporada/<season_id>")
def inicio_temporada(season_id=None):
    if season_id:
        sid = season_id.strip().upper()
        valid_ids = {t["id"].upper(): t["id"] for t in get_temporadas_disponibles()}
        if sid in valid_ids:
            session["temporada_activa"] = valid_ids[sid]
            sync_equipos_liga(valid_ids[sid])
    from core.calendar_service import CalendarService
    proximos_eventos = CalendarService.get_upcoming_events(limit=4)
    return render_template("index.html", equipos=equipos_liga, proximos_eventos=proximos_eventos)

# ===================================================================
#  Página del equipo
# ===================================================================


def obtener_ruta_equipo_mas_reciente(equipo_id):
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return None
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    if not archivos:
        return None
    archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return archivos[0]


@app.route("/equipo/<id_equipo>")
def equipo(id_equipo):
    from core.season_service import load_seasons_data
    from core.equipo_view_service import construir_telemetria_equipo, extraer_telemetria_jugador

    if id_equipo not in equipos_liga or id_equipo == "lib":
        return "Equipo no encontrado", 404

    ruta = obtener_ruta_equipo_mas_reciente(id_equipo)
    jugadores = cargar_jugadores(ruta) if ruta else []
    lista = []

    for j in jugadores:
        nat = j[2]
        iso = detectar_iso2(nat)
        bandera = flag_svg(iso)
        st = j[3]
        tk = j[4]
        ps = j[5]
        sh = j[6]
        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        sueldo, _, _, _ = salario_jugador(st, tk, ps, sh)

        j2 = j.copy()
        j2[2] = {"text": nat.upper(), "iso2": iso, "flag": bandera}
        foto = foto_jugador(j[0])
        j2.append(foto)             # 27
        j2.append(pos)              # 28
        j2.append(pos_larga)        # 29
        j2.append(pot)              # 30
        j2.append(round(sueldo, 2)) # 31
        j2.append(extraer_telemetria_jugador(j2, pos)) # 32
        lista.append(j2)

    edad_media = round(sum(int(jugador[1]) for jugador in jugadores) / len(jugadores), 2) if jugadores else 0.0
    nombre_equipo = traducir_equipos(id_equipo)
    escudo = f"/static/escudos/{id_equipo}.png"

    porteros   = sorted([p for p in lista if p[28] == "GK"], key=lambda x: x[30], reverse=True)
    defensas   = sorted([p for p in lista if p[28] == "DF"], key=lambda x: x[30], reverse=True)
    mdef       = sorted([p for p in lista if p[28] == "DM"], key=lambda x: x[30], reverse=True)
    medios     = sorted([p for p in lista if p[28] == "MF"], key=lambda x: x[30], reverse=True)
    mofi       = sorted([p for p in lista if p[28] == "AM"], key=lambda x: x[30], reverse=True)
    delanteros = sorted([p for p in lista if p[28] == "FW"], key=lambda x: x[30], reverse=True)

    info_club = equipos_liga.get(id_equipo, {})
    division_num = info_club.get("division", 1)
    division_nombre = "Primera División" if division_num == 1 else "Segunda División"
    color_club = info_club.get("color", "#0f172a")

    rangos_all = cargar_rangos()
    rangos = rangos_all.get(id_equipo, {"liga": "-", "copa": "-"})
    color_rango_liga = COLORES_LIGA.get(rangos["liga"], "#64748b")
    color_rango_copa = COLORES_COPA.get(rangos["copa"], "#64748b")

    competiciones_trofeos = (
        ("primera", "Primera División", "/static/trofeos/primera.png", "#f59e0b"),
        ("segunda", "Segunda División", "/static/trofeos/liga.png", "#0284c7"),
        ("rey", "Copa del Rey", "/static/trofeos/rey.png", "#d97706"),
        ("supercopa", f"Supercopa {get_site_name()}", "/static/trofeos/supercopa.png", "#4f46e5"),
        ("federacion", "Copa Federación", "/static/trofeos/federacion.png", "#0d9488"),
        ("regional", "Copa Regional", "/static/trofeos/regional.png", "#ea580c"),
    )
    titulos_equipo = {clave: 0 for clave, _, _, _ in competiciones_trofeos}
    for temporada in load_seasons_data().get("palmares_historico", []):
        campeones = temporada.get("campeones") or {}
        for clave in titulos_equipo:
            campeon = str(campeones.get(clave) or "").strip().lower()
            if campeon == id_equipo.lower():
                titulos_equipo[clave] += 1
    trofeos_equipo = [
        {
            "nombre": nombre,
            "imagen": imagen,
            "color": color,
            "cantidad": titulos_equipo[clave],
        }
        for clave, nombre, imagen, color in competiciones_trofeos
        if titulos_equipo[clave] > 0
    ]

    potencial_total = round(sum(p[30] for p in lista), 2)
    masa_salarial = round(sum(p[31] for p in lista), 2)
    extranjeros = sum(1 for p in lista if p[2].get("iso2") != "ES")
    pct_extranjeros = round((extranjeros / len(lista)) * 100, 1) if lista else 0
    mvp = max(lista, key=lambda p: p[30]) if lista else None

    hoja_ruta_data = None
    try:
        from core.calendar_service import obtener_hoja_ruta_equipo
        hoja_ruta_data = obtener_hoja_ruta_equipo(id_equipo)
    except Exception as e:
        print(f"Error obteniendo hoja de ruta para {id_equipo}: {e}")

    telemetria = construir_telemetria_equipo(
        id_equipo=id_equipo,
        division_num=division_num,
        lista=lista,
        grupos={
            "GK": porteros,
            "DF": defensas,
            "DM": mdef,
            "MF": medios,
            "AM": mofi,
            "FW": delanteros,
        },
        potencial_total=potencial_total,
        masa_salarial=masa_salarial,
    )

    return render_template("plantilla.html",
                           jugadores=lista,
                           equipos=equipos_liga,
                           equipo=nombre_equipo,
                           escudo=escudo,
                           equipo_id=id_equipo,
                           porteros=porteros,
                           defensas=defensas,
                           mdef=mdef,
                           medios=medios,
                           mofi=mofi,
                           delanteros=delanteros,
                           edad_media=edad_media,
                           division_num=division_num,
                           division_nombre=division_nombre,
                           color_club=color_club,
                           rangos=rangos,
                           color_rango_liga=color_rango_liga,
                           color_rango_copa=color_rango_copa,
                           potencial_total=potencial_total,
                           trofeos_equipo=trofeos_equipo,
                           total_titulos=sum(titulos_equipo.values()),
                           masa_salarial=masa_salarial,
                           extranjeros=extranjeros,
                           pct_extranjeros=pct_extranjeros,
                           mvp=mvp,
                           hoja_ruta_data=hoja_ruta_data,
                           proximo_compromiso=hoja_ruta_data.get("proximo_compromiso") if hoja_ruta_data else None,
                           telemetria=telemetria
    )


@app.route("/rendimiento/<id_equipo>")
@app.route("/equipo/<id_equipo>/rendimiento")
def rendimiento_equipo(id_equipo):
    id_eq = (id_equipo or "").strip().lower()
    if id_eq not in equipos_liga or id_eq == "lib":
        return "Equipo no encontrado", 404

    ruta = obtener_ruta_equipo_mas_reciente(id_eq)
    datos_rend = construir_rendimiento_equipo(id_eq, ruta)

    info_club = equipos_liga.get(id_eq, {})
    nombre_equipo = info_club.get("nombre") or traducir_equipos(id_eq)
    escudo = f"/static/escudos/{id_eq}.png"
    division_num = info_club.get("division", 1)
    division_nombre = "Primera División" if division_num == 1 else "Segunda División"
    color_club = info_club.get("color", "#0f172a")

    rangos_all = cargar_rangos()
    rangos = rangos_all.get(id_eq, {"liga": "-", "copa": "-"})
    color_rango_liga = COLORES_LIGA.get(rangos["liga"], "#64748b")
    color_rango_copa = COLORES_COPA.get(rangos["copa"], "#64748b")

    return render_template(
        "rendimiento_equipo.html",
        equipos=equipos_liga,
        equipo=nombre_equipo,
        equipo_id=id_eq,
        escudo=escudo,
        division_num=division_num,
        division_nombre=division_nombre,
        color_club=color_club,
        rangos=rangos,
        color_rango_liga=color_rango_liga,
        color_rango_copa=color_rango_copa,
        rend=datos_rend,
    )


@app.route("/planificacion/<id_equipo>")
@app.route("/equipo/<id_equipo>/planificacion")
def planificacion_equipo(id_equipo):
    id_eq = (id_equipo or "").strip().lower()
    if id_eq not in equipos_liga or id_eq == "lib":
        return "Equipo no encontrado", 404

    from core.squad_planning_service import planificar_plantilla
    from core.trade_service import obtener_todos_los_clubes_resumen

    plan = planificar_plantilla(id_eq)
    clubes_resumen = obtener_todos_los_clubes_resumen()

    return render_template(
        "planificacion_equipo.html",
        equipo_id=id_eq,
        plan=plan,
        club=plan["club"],
        clubes_resumen=clubes_resumen
    )


@app.route("/comparador")
@app.route("/cara_a_cara")
def comparador():
    activos = [k for k, v in equipos_liga.items() if k != "lib" and v.get("division") in (1, 2)]
    def1 = activos[0] if len(activos) >= 1 else ""
    def2 = activos[1] if len(activos) >= 2 else def1
    eq1_id = (request.args.get("eq1") or def1).strip().lower()
    eq2_id = (request.args.get("eq2") or def2).strip().lower()
    if eq1_id and eq1_id not in equipos_liga:
        eq1_id = def1
    if eq2_id and eq2_id not in equipos_liga:
        eq2_id = def2
    if eq1_id == eq2_id and len(activos) >= 2:
        eq2_id = activos[1] if eq1_id == activos[0] else activos[0]

    tab_activa = (request.args.get("tab") or "").strip().lower()
    j1_param = (request.args.get("j1") or "").strip()
    j2_param = (request.args.get("j2") or "").strip()
    j3_param = (request.args.get("j3") or "").strip()
    if not tab_activa:
        tab_activa = "jugadores" if (j1_param or j2_param or j3_param) else "clubes"

    datos_clubes = construir_comparativa_clubes(eq1_id, eq2_id)

    ranking_global = calcular_ranking_competicion([
        "competiciones/Primera",
        "competiciones/Segunda",
        "competiciones/Liga",
        "competiciones/Federacion",
        "competiciones/Rey",
        "competiciones/Regional",
        "competiciones/Supercopa",
    ])
    catalogo_jugadores = construir_catalogo_jugadores_comparador(ranking_global)

    # Selección inicial inteligente de jugadores para el comparador radar
    def _resolver_uid(param_str: str, fallback_club: str, exclude_uids: set) -> str:
        if param_str:
            p_low = param_str.lower()
            for item in catalogo_jugadores:
                if item["uid"].lower() == p_low or item["name"].lower() == p_low:
                    return item["uid"]
        for item in catalogo_jugadores:
            if item["equipo_id"] == fallback_club and item["uid"] not in exclude_uids:
                return item["uid"]
        for item in catalogo_jugadores:
            if item["uid"] not in exclude_uids:
                return item["uid"]
        return ""

    usados = set()
    uid_j1 = _resolver_uid(j1_param, datos_clubes["eq1"]["id"], usados)
    if uid_j1:
        usados.add(uid_j1)
    uid_j2 = _resolver_uid(j2_param, datos_clubes["eq2"]["id"], usados)
    if uid_j2:
        usados.add(uid_j2)
    uid_j3 = _resolver_uid(j3_param, "", usados) if j3_param else ""

    return render_template(
        "comparador.html",
        equipos=equipos_liga,
        comp=datos_clubes,
        catalogo_jugadores=catalogo_jugadores,
        tab_activa=tab_activa,
        uid_j1=uid_j1,
        uid_j2=uid_j2,
        uid_j3=uid_j3,
    )


@app.route("/api/comparador/similares/<path:uid>")
def api_comparador_similares(uid):
    from core.comparator_service import buscar_jugadores_similares
    limite = int(request.args.get("limite", 6))
    solo_baratos = request.args.get("baratos", "0") in ("1", "true", "True")
    solo_jovenes = request.args.get("jovenes", "0") in ("1", "true", "True")

    res = buscar_jugadores_similares(
        uid_o_nombre=uid,
        limite=limite,
        solo_mas_baratos=solo_baratos,
        solo_mas_jovenes=solo_jovenes,
    )
    return jsonify(res)


@app.route("/carrusel")
@app.route("/carrusel/<competicion>")
@app.route("/carrusel/<competicion>/<ronda>")
@app.route("/carrusel-en-vivo")
@app.route("/carrusel-en-vivo/<competicion>")
@app.route("/carrusel-en-vivo/<competicion>/<ronda>")
@app.route("/live-matchcast")
@app.route("/live-matchcast/<competicion>")
@app.route("/live-matchcast/<competicion>/<ronda>")
def carrusel(competicion="primera", ronda=None):
    comp_slug = (competicion or "primera").strip().lower()
    ronda_slug = (ronda or request.args.get("ronda") or "").strip()

    datos = construir_datos_carrusel(comp_slug, ronda_slug)

    return render_template(
        "carrusel.html",
        equipos=equipos_liga,
        carrusel=datos,
        config_competiciones=CONFIG_COMPETICIONES,
    )


@app.route("/api/carrusel/datos/<competicion>/<ronda>")
def api_carrusel_datos(competicion, ronda):
    datos = construir_datos_carrusel(competicion, ronda)
    return jsonify({"status": "ok", "carrusel": datos})

# ===================================================================
#  📰 Diario Deportivo LFV & Centro de Prensa (/prensa)
# ===================================================================
@app.route("/prensa")
@app.route("/prensa/<competicion>")
@app.route("/prensa/<competicion>/<path:ronda>")
def diario_prensa(competicion="primera", ronda=None):
    if competicion in ("semanal", "mensual", "primera-vuelta", "segunda-vuelta", "playoffs"):
        return redirect(f"/prensa/resumen/{competicion}")
    from core.press_service import (
        generar_diario_jornada,
        _resolver_archivo_reporte_path,
        generar_cronica_partido,
        listar_ediciones_prensa,
    )
    comp_slug = normalizar_competicion_slug(competicion)
    ronda_slug = (ronda or request.args.get("ronda") or "").strip()

    # Si no se indica ronda, buscar la jornada más reciente con partidos disponibles
    if not ronda_slug:
        jorns = listar_ediciones_prensa(comp_slug)
        disps = [j for j in jorns if j["disponible"]]
        ronda_slug = disps[-1]["clave"] if disps else (jorns[0]["clave"] if jorns else "J1")

    partido_req = request.args.get("partido")
    cronica_destacada = None
    if partido_req:
        ruta_p = _resolver_archivo_reporte_path(comp_slug, ronda_slug, partido_req)
        if ruta_p and ruta_p.exists():
            try:
                cronica_destacada = generar_cronica_partido(ruta_p, comp_slug, ronda_slug)
            except Exception:
                cronica_destacada = None

    diario = generar_diario_jornada(comp_slug, ronda_slug)

    cuadro_prensa = None
    competiciones_cuadro = {
        "federacion": ("Federacion", ["Octavos", "Cuartos", "Semifinales", "Final"]),
        "regional": ("Regional", ["Octavos", "Cuartos", "Semifinales", "Final"]),
        "rey": ("Rey", ["Previa", "Dieciseisavos", "Octavos", "Cuartos", "Semifinales", "Final"]),
        "supercopa": ("Supercopa", ["Cuartos", "Semifinales", "Final"]),
    }
    if comp_slug in competiciones_cuadro:
        carpeta, nombres_rondas = competiciones_cuadro[comp_slug]
        competicion_ko = ParserCompeticion(equipos_liga).parsear(
            f"competiciones/{carpeta}",
            incluir_rondas=nombres_rondas,
        )
        bracket_ko = bracket_builder(competicion_ko).construir()
        cuadro_prensa = {
            "competicion": comp_slug,
            "carpeta": carpeta,
            "nombre": diario.get("competicion_nombre", carpeta),
            "bracket": bracket_ko,
            "rondas": [
                {
                    "nombre": nombre,
                    "izquierda": bracket_ko.izquierda.rondas.get(nombre, []),
                    "derecha": bracket_ko.derecha.rondas.get(nombre, []),
                }
                for nombre in nombres_rondas
                if nombre != "Final"
            ],
            "final": bracket_ko.final,
        }

    from core.press_summary_service import obtener_disponibilidad_informes_especiales
    disponibilidad_resumenes = obtener_disponibilidad_informes_especiales()
    return render_template(
        "prensa.html",
        equipos=equipos_liga,
        diario=diario,
        cronica_destacada=cronica_destacada,
        cuadro_prensa=cuadro_prensa,
        config_competiciones=CONFIG_COMPETICIONES,
        disponibilidad_resumenes=disponibilidad_resumenes,
    )


@app.route("/prensa/resumen/<periodo>")
@app.route("/prensa/resumen")
def prensa_resumen(periodo="semanal"):
    from core.press_summary_service import generar_resumen_periodico, obtener_disponibilidad_informes_especiales
    from core.carrusel_service import CONFIG_COMPETICIONES
    offset = max(0, min(12, request.args.get("offset", 0, type=int) or 0))
    resumen = generar_resumen_periodico(periodo, offset=offset)
    disponibilidad_resumenes = resumen.get("disponibilidad_especial") or obtener_disponibilidad_informes_especiales()
    return render_template(
        "prensa_resumen.html",
        resumen=resumen,
        config_competiciones=CONFIG_COMPETICIONES,
        disponibilidad_resumenes=disponibilidad_resumenes,
    )


@app.route("/prensa/resumen/<periodo>/noticia/<noticia_id>")
def prensa_noticia(periodo, noticia_id):
    from core.press_summary_service import generar_noticia_detalle, obtener_disponibilidad_informes_especiales
    from core.carrusel_service import CONFIG_COMPETICIONES
    offset = max(0, min(12, request.args.get("offset", 0, type=int) or 0))
    noticia = generar_noticia_detalle(periodo, noticia_id, offset=offset)
    if not noticia:
        return redirect(f"/prensa/resumen/{periodo}?offset={offset}" if offset else f"/prensa/resumen/{periodo}")
    disponibilidad_resumenes = noticia.get("resumen", {}).get("disponibilidad_especial") or obtener_disponibilidad_informes_especiales()
    return render_template(
        "prensa_noticia.html",
        noticia=noticia,
        periodo=periodo,
        config_competiciones=CONFIG_COMPETICIONES,
        disponibilidad_resumenes=disponibilidad_resumenes,
    )


@app.route("/api/prensa/cronica/<competicion>/<ronda>/<partido>")
def api_prensa_cronica(competicion, ronda, partido):
    from core.press_service import _resolver_archivo_reporte_path, generar_cronica_partido
    comp_slug = normalizar_competicion_slug(competicion)
    ruta = _resolver_archivo_reporte_path(comp_slug, ronda, partido)
    if not ruta or not ruta.exists():
        return jsonify({"status": "error", "error": "Reporte de partido no encontrado"}), 404
    try:
        data = generar_cronica_partido(ruta, comp_slug, ronda)
        return jsonify(data)
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


@app.route("/api/prensa/previa/<competicion>/<ronda>/<partido_id>")
def api_prensa_previa(competicion, ronda, partido_id):
    from core.carrusel_service import normalizar_competicion_slug, CONFIG_COMPETICIONES
    from core.press_service import generar_previa_siguiente_jornada

    comp_slug = normalizar_competicion_slug(competicion)
    cfg = CONFIG_COMPETICIONES.get(comp_slug, {})
    try:
        previa = generar_previa_siguiente_jornada(comp_slug, ronda, cfg=cfg)
        if not previa or not previa.get("cartelera"):
            return jsonify({"status": "error", "error": "Previa no disponible"}), 404

        partido = next(
            (p for p in previa["cartelera"] if p.get("partido_id") == partido_id or f"{p['cod_local']}_{p['cod_visitante']}" == partido_id),
            None
        )
        if not partido:
            return jsonify({"status": "error", "error": "Partido no encontrado en la previa"}), 404

        return jsonify({
            "status": "ok",
            "competicion": comp_slug,
            "ronda_siguiente": previa["ronda_siguiente"],
            "ronda_siguiente_titulo": previa["ronda_siguiente_titulo"],
            "partido": partido,
        })
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500

# ===================================================================
#  🧪 Centro de Desarrollo, Cantera & Subidas de Stat (/cantera)
# ===================================================================
@app.route("/cantera")
@app.route("/entrenamiento")
@app.route("/desarrollo")
@app.route("/cantera/<id_equipo>")
def centro_desarrollo(id_equipo=None):
    from core.development_service import analizar_desarrollo_club, analizar_radar_global_liga
    clubes_validos = {
        k: v for k, v in equipos_liga.items()
        if k != "lib" and v.get("division") in (1, 2)
    }

    if not id_equipo or id_equipo.lower() not in clubes_validos:
        id_equipo = next(iter(clubes_validos.keys()), "")
    else:
        id_equipo = id_equipo.lower()

    datos_club = analizar_desarrollo_club(id_equipo)
    radar_global = analizar_radar_global_liga()

    return render_template(
        "desarrollo.html",
        equipos=equipos_liga,
        club_inicial=id_equipo,
        datos=datos_club,
        radar=radar_global,
    )


@app.route("/api/desarrollo/club/<id_equipo>")
def api_desarrollo_club(id_equipo):
    from core.development_service import analizar_desarrollo_club
    data = analizar_desarrollo_club(id_equipo)
    return jsonify(data)


@app.route("/api/desarrollo/radar-global")
def api_desarrollo_radar_global():
    from core.development_service import analizar_radar_global_liga
    radar = analizar_radar_global_liga()
    return jsonify(radar)

# ===================================================================
#  🔮 Simulador Predictivo Pre-Match & Motor Monte Carlo (/simulador)
# ===================================================================
@app.route("/simulador")
@app.route("/predict")
@app.route("/simulador-partido")
def simulador_partido():
    from core.simulator_service import simular_enfrentamiento_monte_carlo
    activos_sim = [k for k, v in equipos_liga.items() if k != "lib" and v.get("division") in (1, 2)]
    def_eq1 = activos_sim[0] if len(activos_sim) >= 1 else ""
    def_eq2 = activos_sim[1] if len(activos_sim) >= 2 else def_eq1
    eq1 = (request.args.get("eq1") or request.args.get("local") or def_eq1).strip().lower()
    eq2 = (request.args.get("eq2") or request.args.get("visitante") or def_eq2).strip().lower()
    if eq1 and eq1 not in equipos_liga:
        eq1 = def_eq1
    if eq2 and eq2 not in equipos_liga:
        eq2 = def_eq2
    if eq1 == eq2 and len(activos_sim) >= 2:
        eq2 = activos_sim[1] if eq1 == activos_sim[0] else activos_sim[0]

    tac1 = (request.args.get("tac1") or "N").strip().upper()
    tac2 = (request.args.get("tac2") or "N").strip().upper()
    ag1 = (request.args.get("ag1") or "N").strip().upper()
    ag2 = (request.args.get("ag2") or "N").strip().upper()
    campo = (request.args.get("campo") or "local").strip().lower()
    iteraciones = request.args.get("iter", 500)
    try:
        iteraciones = int(iteraciones)
    except Exception:
        iteraciones = 500

    titulares_loc = request.args.get("titulares_loc")
    titulares_vis = request.args.get("titulares_vis")
    if titulares_loc:
        titulares_loc = [x.strip() for x in titulares_loc.split(",") if x.strip()]
    if titulares_vis:
        titulares_vis = [x.strip() for x in titulares_vis.split(",") if x.strip()]

    sim_data = simular_enfrentamiento_monte_carlo(
        equipo_local_id=eq1,
        equipo_visitante_id=eq2,
        tactica_local=tac1,
        tactica_visitante=tac2,
        agresividad_local=ag1,
        agresividad_visitante=ag2,
        factor_campo=campo,
        num_simulaciones=iteraciones,
        titulares_local=titulares_loc,
        titulares_visitante=titulares_vis,
    )

    clubes_validos = {
        k: v for k, v in equipos_liga.items()
        if k != "lib" and v.get("division") in (1, 2)
    }

    proximos_oficiales = None
    try:
        from core.calendar_service import obtener_proximos_partidos_oficiales
        proximos_oficiales = obtener_proximos_partidos_oficiales()
    except Exception as e_prox:
        logger.warning(f"[SIMULADOR] Error cargando próximos partidos oficiales: {e_prox}")

    return render_template(
        "simulador.html",
        proximos_oficiales=proximos_oficiales,
        equipos=clubes_validos,
        eq1_id=eq1,
        eq2_id=eq2,
        sim=sim_data,
    )


@app.route("/api/simulador/predecir", methods=["GET", "POST"])
def api_simulador_predecir():
    from core.simulator_service import simular_enfrentamiento_monte_carlo
    if request.method == "POST":
        req_data = request.get_json() or {}
        eq1 = req_data.get("eq1", "fcb")
        eq2 = req_data.get("eq2", "rma")
        tac1 = req_data.get("tac1", "N")
        tac2 = req_data.get("tac2", "N")
        ag1 = req_data.get("ag1", "N")
        ag2 = req_data.get("ag2", "N")
        campo = req_data.get("campo", "local")
        iteraciones = req_data.get("iter", 500)
        titulares_loc = req_data.get("titulares_loc")
        titulares_vis = req_data.get("titulares_vis")
    else:
        eq1 = request.args.get("eq1", "fcb")
        eq2 = request.args.get("eq2", "rma")
        tac1 = request.args.get("tac1", "N")
        tac2 = request.args.get("tac2", "N")
        ag1 = request.args.get("ag1", "N")
        ag2 = request.args.get("ag2", "N")
        campo = request.args.get("campo", "local")
        iteraciones = request.args.get("iter", 500)
        titulares_loc = request.args.get("titulares_loc")
        titulares_vis = request.args.get("titulares_vis")

    if isinstance(titulares_loc, str):
        titulares_loc = [x.strip() for x in titulares_loc.split(",") if x.strip()]
    if isinstance(titulares_vis, str):
        titulares_vis = [x.strip() for x in titulares_vis.split(",") if x.strip()]

    try:
        iteraciones = int(iteraciones)
    except Exception:
        iteraciones = 500

    sim_data = simular_enfrentamiento_monte_carlo(
        equipo_local_id=eq1,
        equipo_visitante_id=eq2,
        tactica_local=tac1,
        tactica_visitante=tac2,
        agresividad_local=ag1,
        agresividad_visitante=ag2,
        factor_campo=campo,
        num_simulaciones=iteraciones,
        titulares_local=titulares_loc,
        titulares_visitante=titulares_vis,
    )
    return jsonify(sim_data)


@app.route("/api/simulador/matriz", methods=["GET", "POST"])
def api_simulador_matriz():
    from core.simulator_service import calcular_matriz_tactica
    if request.method == "POST":
        req_data = request.get_json() or {}
        eq1 = req_data.get("eq1", "fcb")
        eq2 = req_data.get("eq2", "rma")
        tac1 = req_data.get("tac1", "N")
        tac2 = req_data.get("tac2", "N")
        ag1 = req_data.get("ag1", "N")
        ag2 = req_data.get("ag2", "N")
        campo = req_data.get("campo", "local")
    else:
        eq1 = request.args.get("eq1", "fcb")
        eq2 = request.args.get("eq2", "rma")
        tac1 = request.args.get("tac1", "N")
        tac2 = request.args.get("tac2", "N")
        ag1 = request.args.get("ag1", "N")
        ag2 = request.args.get("ag2", "N")
        campo = request.args.get("campo", "local")

    matriz = calcular_matriz_tactica(
        equipo_local_id=eq1,
        equipo_visitante_id=eq2,
        tactica_actual_local=tac1,
        tactica_actual_visitante=tac2,
        factor_campo=campo,
        agresividad_local=ag1,
        agresividad_visitante=ag2,
    )
    return jsonify({"status": "ok", "matriz_tactica": matriz})


@app.route("/api/simulador/partido-en-vivo", methods=["GET", "POST"])
def api_simulador_partido_en_vivo():
    from core.simulator_service import simular_partido_en_vivo_90min
    if request.method == "POST":
        req_data = request.get_json() or {}
        eq1 = req_data.get("eq1", "fcb")
        eq2 = req_data.get("eq2", "rma")
        tac1 = req_data.get("tac1", "N")
        tac2 = req_data.get("tac2", "N")
        ag1 = req_data.get("ag1", "N")
        ag2 = req_data.get("ag2", "N")
        campo = req_data.get("campo", "local")
        titulares_loc = req_data.get("titulares_loc")
        titulares_vis = req_data.get("titulares_vis")
    else:
        eq1 = request.args.get("eq1", "fcb")
        eq2 = request.args.get("eq2", "rma")
        tac1 = request.args.get("tac1", "N")
        tac2 = request.args.get("tac2", "N")
        ag1 = request.args.get("ag1", "N")
        ag2 = request.args.get("ag2", "N")
        campo = request.args.get("campo", "local")
        titulares_loc = request.args.get("titulares_loc")
        titulares_vis = request.args.get("titulares_vis")

    if isinstance(titulares_loc, str):
        titulares_loc = [x.strip() for x in titulares_loc.split(",") if x.strip()]
    if isinstance(titulares_vis, str):
        titulares_vis = [x.strip() for x in titulares_vis.split(",") if x.strip()]

    res = simular_partido_en_vivo_90min(
        equipo_local_id=eq1,
        equipo_visitante_id=eq2,
        tactica_local=tac1,
        tactica_visitante=tac2,
        agresividad_local=ag1,
        agresividad_visitante=ag2,
        factor_campo=campo,
        titulares_local=titulares_loc,
        titulares_visitante=titulares_vis,
    )
    return jsonify(res)

# ===================================================================
#  Perfil del jugador
# ===================================================================
@app.route("/jugador/<equipo_id>/<nombre>")
def jugador(equipo_id, nombre):
    ruta = obtener_ruta_equipo_mas_reciente(equipo_id)

    if not ruta:
        return "Equipo no encontrado", 404

    plantilla = cargar_jugadores(ruta)

    # Normalizamos el nombre (underscore -> espacio)
    buscado = nombre.lower()

    jugador_fila = None
    for fila in plantilla:
        if fila[0].strip().lower() == buscado:
            jugador_fila = fila
            break

    if jugador_fila is None:
        return f"Jugador {nombre} no encontrado", 404

    # Lista de etiquetas según el orden real del TXT
    etiquetas = [
        "Name","Age","Nat","St","Tk","Ps","Sh","Ag","KAb","TAb","PAb","SAb",
        "Gam","Sub","Min","Mom","Sav","Con","Ktk","Kps","Sht","Gls","Ass",
        "DP","Inj","Sus","Fit"
    ]

    # Convertimos fila en diccionario etiqueta → valor
    datos = {etiquetas[i]: jugador_fila[i] for i in range(27)}

    # Bandera (opcional)
    iso = detectar_iso2(jugador_fila[2])
    bandera = flag_svg(iso)
    foto = foto_jugador(jugador_fila[0])
    edad = int(jugador_fila[1])
    fit = int(jugador_fila[26])

    # Posicion del jugador
    st_val = int(jugador_fila[3])
    tk_val = int(jugador_fila[4])
    ps_val = int(jugador_fila[5])
    sh_val = int(jugador_fila[6])
    posicion = detectar_posicion_por_stats(st_val, tk_val, ps_val, sh_val)
    posicion_larga = detectar_posicion_larga_por_stats(st_val, tk_val, ps_val, sh_val)
    potencial = round(potencial_jugador(st_val, tk_val, ps_val, sh_val), 2)

    historial = historial_jugador(equipo_id, jugador_fila[0])
    sueldo, media, secundario, columna_salario = salario_jugador(
        st_val, tk_val, ps_val, sh_val
    )
    sueldo_anual = round(sueldo * 2, 2)
    escala_salario = "Secundaria (2ª Hab.)" if columna_salario == 1 else "Primaria"

    labels = []
    st = []
    tk = []
    ps = []
    sh = []

    kab = []
    tab = []
    pab = []
    sab = []
    potenciales_hist = []

    for h in historial:
        etiqueta = f"{h['competicion']} {h['jornada']}"
        labels.append(etiqueta)

        stats = h["stats"]
        st.append(int(stats[3]))
        tk.append(int(stats[4]))
        ps.append(int(stats[5]))
        sh.append(int(stats[6]))

        kab.append(int(stats[8]))
        tab.append(int(stats[9]))
        pab.append(int(stats[10]))
        sab.append(int(stats[11]))

        pot_h = round(potencial_jugador(int(stats[3]), int(stats[4]), int(stats[5]), int(stats[6])), 2)
        h["potencial"] = pot_h
        potenciales_hist.append(pot_h)

    delta_potencial = round(potenciales_hist[-1] - potenciales_hist[0], 2) if len(potenciales_hist) >= 2 else 0.0

    # Contexto del club y ranking interno del jugador en su plantilla
    info_club = equipos_liga.get(equipo_id, {})
    nombre_club = info_club.get("nombre") or traducir_equipos(equipo_id)
    division_num = info_club.get("division", 1)
    color_club = info_club.get("color", "#0f172a")

    companeros = []
    for f in plantilla:
        try:
            f_pot = round(potencial_jugador(int(f[3]), int(f[4]), int(f[5]), int(f[6])), 2)
            f_pos = detectar_posicion_por_stats(int(f[3]), int(f[4]), int(f[5]), int(f[6]))
        except Exception:
            f_pot = 0.0
            f_pos = "MF"
        companeros.append({
            "name": f[0],
            "name_clean": f[0].replace("_", " "),
            "pos": f_pos,
            "pot": f_pot,
        })
    companeros.sort(key=lambda x: (-x["pot"], x["name"]))
    ranking_en_club = next((i + 1 for i, c in enumerate(companeros) if c["name"].lower() == buscado), 1)

    # Historial de traspasos de este jugador en traspasos.txt
    traspasos_jugador = []
    try:
        for l_merc in leer_mercado():
            d_m = parse_linea(l_merc)
            if d_m and d_m["jugador"].strip().lower() == buscado:
                orig_c = "atm" if d_m["origen"] == "atl" else d_m["origen"]
                dest_c = "atm" if d_m["destino"] == "atl" else d_m["destino"]
                d_m["origen_id"] = orig_c
                d_m["destino_id"] = dest_c
                d_m["origen_nombre"] = equipos_liga.get(orig_c, {}).get("nombre") or traducir_equipos(orig_c)
                d_m["destino_nombre"] = equipos_liga.get(dest_c, {}).get("nombre") or traducir_equipos(dest_c)
                traspasos_jugador.append(d_m)
    except Exception:
        traspasos_jugador = []

    TROFEOS = {
        "Liga": "/static/trofeos/liga.png",
        "Rey": "/static/trofeos/rey.png",
        "Federacion": "/static/trofeos/federacion.png",
        "Regional": "/static/trofeos/regional.png",
        "Supercopa": "/static/trofeos/supercopa.png"
    }

    posiciones_partidos = obtener_posiciones_partidos_jugador(jugador_fila[0], pos_defecto=posicion)
    return render_template(
        "jugador.html",
        jugador=jugador_fila[0],
        jugador_clean=jugador_fila[0].replace("_", " "),
        iso=iso or jugador_fila[2].upper(),
        equipos=equipos_liga,
        equipo_id=equipo_id,
        nombre_club=nombre_club,
        division_num=division_num,
        color_club=color_club,
        companeros=companeros,
        ranking_en_club=ranking_en_club,
        total_plantilla=len(companeros),
        traspasos_jugador=traspasos_jugador,
        datos=datos,
        bandera=bandera,
        foto_perfil=foto,
        posicion=posicion,
        historial=historial,
        sueldo=round(sueldo, 2),
        sueldo_anual=sueldo_anual,
        escala_salario=escala_salario,
        media=media,
        secundario=secundario,
        columna_salario=columna_salario,
        labels=labels,
        st=st,
        tk=tk,
        ps=ps,
        sh=sh,
        kab=kab,
        tab=tab,
        pab=pab,
        sab=sab,
        potenciales_hist=potenciales_hist,
        delta_potencial=delta_potencial,
        edad=edad,
        fit=fit,
        posicion_larga=posicion_larga,
        potencial=potencial,
        trofeos=TROFEOS,
        posiciones_partidos=posiciones_partidos
    )

# ===================================================================
#  Calculadora de salarios
# ===================================================================
@app.route("/calculadora/<id_equipo>")
def calculadora(id_equipo):
    if id_equipo not in equipos_liga or id_equipo == "lib":
        return "Equipo no encontrado", 404

    ruta = obtener_ruta_equipo_mas_reciente(id_equipo)
    plantilla = cargar_jugadores(ruta) if ruta else []

    # === 2. Calcular salarios del equipo ===
    salarios_equipo = []
    total_salario = 0

    for j in plantilla:
        nombre = j[0]
        edad = int(j[1])
        nat = j[2]
        iso = detectar_iso2(nat)
        bandera = flag_svg(iso)
        st = int(j[3])
        tk = int(j[4])
        ps = int(j[5])
        sh = int(j[6])

        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        foto = foto_jugador(nombre)
        pot = round(potencial_jugador(st, tk, ps, sh), 2)
        sueldo, media, secundario, columna_salario = salario_jugador(st, tk, ps, sh)

        salarios_equipo.append({
            "nombre": nombre,
            "edad": edad,
            "nat": {"text": nat.upper(), "iso2": iso, "flag": bandera},
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "pos": pos,
            "pos_larga": pos_larga,
            "foto": foto,
            "potencial": pot,
            "media": media,
            "secundario": secundario,
            "columna": "Primaria" if columna_salario == 0 else "Secundaria",
            "salario": round(sueldo, 2),
            "salario_anual": round(sueldo * 2, 2)
        })

        total_salario += sueldo

    total = round(total_salario, 2)
    total_anual = round(total * 2, 2)

    for item in salarios_equipo:
        item["pct_masa"] = round((item["salario"] / total) * 100, 1) if total > 0 else 0

    salarios_equipo.sort(key=lambda x: (x["salario"], x["potencial"]), reverse=True)

    salario_medio = round(total / len(salarios_equipo), 2) if salarios_equipo else 0
    mejor_pagado = salarios_equipo[0] if salarios_equipo else None
    num_primaria = sum(1 for x in salarios_equipo if x["columna"] == "Primaria")
    num_secundaria = sum(1 for x in salarios_equipo if x["columna"] == "Secundaria")
    gasto_primaria = round(sum(x["salario"] for x in salarios_equipo if x["columna"] == "Primaria"), 2)
    gasto_secundaria = round(sum(x["salario"] for x in salarios_equipo if x["columna"] == "Secundaria"), 2)

    info_club = equipos_liga.get(id_equipo, {})
    division_num = info_club.get("division", 1)
    division_nombre = "Primera División" if division_num == 1 else "Segunda División"
    color_club = info_club.get("color", "#0f172a")

    rangos_all = cargar_rangos()
    rangos = rangos_all.get(id_equipo, {"liga": "-", "copa": "-"})
    color_rango_liga = COLORES_LIGA.get(rangos["liga"], "#64748b")
    color_rango_copa = COLORES_COPA.get(rangos["copa"], "#64748b")

    nombre_equipo = traducir_equipos(id_equipo)
    # === 3. Renderizar HTML ===
    return render_template(
        "calculadora.html",
        id_equipo=id_equipo,
        equipos=equipos_liga,
        salarios_equipo=salarios_equipo,
        total=total,
        total_anual=total_anual,
        salario_medio=salario_medio,
        mejor_pagado=mejor_pagado,
        num_primaria=num_primaria,
        num_secundaria=num_secundaria,
        gasto_primaria=gasto_primaria,
        gasto_secundaria=gasto_secundaria,
        division_num=division_num,
        division_nombre=division_nombre,
        color_club=color_club,
        rangos=rangos,
        color_rango_liga=color_rango_liga,
        color_rango_copa=color_rango_copa,
        equipo=nombre_equipo,
        corto=id_equipo
    )

# ===================================================================
#  Calculadora de salarios totales
# ===================================================================
@app.route("/totales")
def totales():
    rangos_all = cargar_rangos()
    primera = []
    segunda = []
    todos = []

    for equipo_id, info in equipos_liga.items():
        division = info.get("division", None)
        if division not in (1, 2):
            continue

        ruta = obtener_ruta_equipo_mas_reciente(equipo_id)
        if not ruta:
            continue

        jugadores = cargar_jugadores(ruta)
        total = 0.0
        pot_total = 0.0
        num_sec = 0
        max_sueldo = -1.0
        max_nombre = "-"

        for j in jugadores:
            st, tk, ps, sh = int(j[3]), int(j[4]), int(j[5]), int(j[6])
            sueldo, _, _, col = salario_jugador(st, tk, ps, sh)
            pot = potencial_jugador(st, tk, ps, sh)
            total += sueldo
            pot_total += pot
            if col == 1:
                num_sec += 1
            if sueldo > max_sueldo:
                max_sueldo = sueldo
                max_nombre = j[0]

        total = round(total, 2)
        total_anual = round(total * 2, 2)
        num_jug = len(jugadores)
        salario_medio = round(total / num_jug, 2) if num_jug > 0 else 0.0
        nombre_equipo = traducir_equipos(equipo_id)
        rangos = rangos_all.get(equipo_id, {"liga": "-", "copa": "-"})

        item = {
            "corto": equipo_id,
            "equipo": nombre_equipo,
            "division": division,
            "division_nombre": "1ª División" if division == 1 else "2ª División",
            "color": info.get("color", "#1a3151"),
            "rango_liga": rangos.get("liga", "-"),
            "rango_copa": rangos.get("copa", "-"),
            "color_rango_liga": COLORES_LIGA.get(rangos.get("liga", "-"), "#64748b"),
            "color_rango_copa": COLORES_COPA.get(rangos.get("copa", "-"), "#64748b"),
            "num_jugadores": num_jug,
            "num_secundaria": num_sec,
            "potencial": round(pot_total, 2),
            "salario": total,
            "salario_anual": total_anual,
            "salario_medio": salario_medio,
            "estrella": max_nombre,
            "estrella_salario": round(max_sueldo, 2) if max_sueldo > 0 else 0.0,
        }

        todos.append(item)
        if division == 1:
            primera.append(item)
        elif division == 2:
            segunda.append(item)

    primera.sort(key=lambda x: (x["salario"], x["potencial"]), reverse=True)
    segunda.sort(key=lambda x: (x["salario"], x["potencial"]), reverse=True)
    todos.sort(key=lambda x: (x["salario"], x["potencial"]), reverse=True)

    max_primera = primera[0]["salario"] if primera else 1.0
    max_segunda = segunda[0]["salario"] if segunda else 1.0
    max_global = todos[0]["salario"] if todos else 1.0

    for idx, e in enumerate(primera, start=1):
        e["rank_div"] = idx
        e["pct_div"] = round((e["salario"] / max_primera) * 100, 1) if max_primera > 0 else 0

    for idx, e in enumerate(segunda, start=1):
        e["rank_div"] = idx
        e["pct_div"] = round((e["salario"] / max_segunda) * 100, 1) if max_segunda > 0 else 0

    for idx, e in enumerate(todos, start=1):
        e["rank_global"] = idx
        e["pct_global"] = round((e["salario"] / max_global) * 100, 1) if max_global > 0 else 0

    total_primera = round(sum(e["salario"] for e in primera), 2)
    anual_primera = round(total_primera * 2, 2)
    media_primera = round(total_primera / len(primera), 2) if primera else 0.0

    total_segunda = round(sum(e["salario"] for e in segunda), 2)
    anual_segunda = round(total_segunda * 2, 2)
    media_segunda = round(total_segunda / len(segunda), 2) if segunda else 0.0

    total_global = round(total_primera + total_segunda, 2)
    anual_global = round(total_global * 2, 2)
    media_global = round(total_global / len(todos), 2) if todos else 0.0

    return render_template(
        "totales.html",
        primera=primera,
        segunda=segunda,
        todos=todos,
        total_primera=total_primera,
        anual_primera=anual_primera,
        media_primera=media_primera,
        total_segunda=total_segunda,
        anual_segunda=anual_segunda,
        media_segunda=media_segunda,
        total_global=total_global,
        anual_global=anual_global,
        media_global=media_global,
        equipos=equipos_liga,
    )

# ===================================================================
#  API jugadores para el buscador
# ===================================================================
@app.route("/api/jugadores")
def api_jugadores():
    jugadores = cargar_todos_los_jugadores()
    return json.dumps(jugadores, ensure_ascii=False)


@app.route("/buscador")
def buscador():
    return render_template("buscador.html", equipos=equipos_liga)

# ===================================================================
#  Potenciales (Plantilla Completa y Top 16 V2)
# ===================================================================


def _construir_ranking_potenciales(jornada, modo_v2=False):
    rangos_all = cargar_rangos()
    ruta_base = season_path(f"competiciones/Liga/{jornada}")
    if not ruta_base.exists():
        jornada = "PreMercado"
        ruta_base = season_path(f"competiciones/Liga/{jornada}")
    if not ruta_base.exists():
        jornadas_disp = obtener_jornadas()
        if jornadas_disp:
            jornada = jornadas_disp[0]
            ruta_base = season_path(f"competiciones/Liga/{jornada}")

    lista = []
    archivos_dir = sorted(os.listdir(ruta_base)) if ruta_base.exists() else []
    for archivo in archivos_dir:
        if not archivo.endswith(".txt"):
            continue
        equipo = archivo.replace(".txt", "")
        info_club = equipos_liga.get(equipo, {})
        div = info_club.get("division", 1)
        if div not in (1, 2):
            continue

        filas = cargar_jugadores(ruta_base / archivo)
        if not filas:
            continue

        jugs = []
        salario_club = 0.0
        for k in filas:
            nombre = k[0]
            edad = int(k[1])
            st, tk, ps, sh = int(k[3]), int(k[4]), int(k[5]), int(k[6])
            pot_j = round(potencial_jugador(st, tk, ps, sh), 2)
            pos_j = detectar_posicion(st, tk, ps, sh)
            sueldo, _, _, _ = salario_jugador(st, tk, ps, sh)
            salario_club += sueldo
            jugs.append({
                "name": nombre,
                "age": edad,
                "st": st, "tk": tk, "ps": ps, "sh": sh,
                "pos": pos_j,
                "potencial": pot_j
            })

        jugs_ord = sorted(jugs, key=lambda x: x["potencial"], reverse=True)
        porteros = [j for j in jugs_ord if j["pos"] == "GK" or j["st"] >= 6]
        campo = [j for j in jugs_ord if not (j["pos"] == "GK" or j["st"] >= 6)]

        top16 = porteros[:1] + campo[:15]
        corte_campo = campo[:15][-1]["potencial"] if campo[:15] else 0.0

        pot_total = round(sum(j["potencial"] for j in jugs_ord), 2)
        pot_v2 = round(sum(j["potencial"] for j in top16), 2)
        pct_conc = round((pot_v2 / pot_total) * 100, 1) if pot_total > 0 else 0.0

        base_jugs = top16 if modo_v2 else jugs_ord
        pot_activo = pot_v2 if modo_v2 else pot_total
        num_activo = len(base_jugs)
        pot_medio = round(pot_activo / num_activo, 2) if num_activo > 0 else 0.0
        edad_media = round(sum(j["age"] for j in base_jugs) / num_activo, 1) if num_activo > 0 else 0.0

        pot_gk = round(sum(j["potencial"] for j in base_jugs if j["pos"] == "GK"), 2)
        pot_df = round(sum(j["potencial"] for j in base_jugs if j["pos"] == "DF"), 2)
        pot_mid = round(sum(j["potencial"] for j in base_jugs if j["pos"] in ("DM", "MF", "AM")), 2)
        pot_fw = round(sum(j["potencial"] for j in base_jugs if j["pos"] == "FW"), 2)

        mvp = jugs_ord[0] if jugs_ord else None
        r_club = rangos_all.get(equipo, {"liga": "-", "copa": "-"})

        lista.append({
            "equipo": equipo,
            "nombre_largo": traducir_equipos(equipo),
            "division": div,
            "division_nombre": "1ª División" if div == 1 else "2ª División",
            "color": info_club.get("color", "#0f172a"),
            "rango_liga": r_club["liga"],
            "rango_copa": r_club["copa"],
            "color_rango_liga": COLORES_LIGA.get(r_club["liga"], "#64748b"),
            "color_rango_copa": COLORES_COPA.get(r_club["copa"], "#64748b"),
            "potencial": pot_activo,
            "potencial_total": pot_total,
            "potencial_v2": pot_v2,
            "pct_concentracion": pct_conc,
            "num_jugadores": num_activo,
            "num_total": len(jugs_ord),
            "num_v2": len(top16),
            "pot_medio": pot_medio,
            "edad_media": edad_media,
            "corte_campo": corte_campo,
            "salario": round(salario_club, 2),
            "pot_gk": pot_gk,
            "pot_df": pot_df,
            "pot_mid": pot_mid,
            "pot_fw": pot_fw,
            "mvp_nombre": mvp["name"] if mvp else "-",
            "mvp_pot": mvp["potencial"] if mvp else 0.0,
            "porcentaje": 0.0,
        })

    lista.sort(key=lambda x: x["potencial"], reverse=True)
    maximo = lista[0]["potencial"] if lista else 1.0
    for idx, item in enumerate(lista, start=1):
        item["rank_global"] = idx
        item["porcentaje"] = round((item["potencial"] / maximo) * 100, 1) if maximo > 0 else 0.0

    primera = [dict(x) for x in lista if x["division"] == 1]
    segunda = [dict(x) for x in lista if x["division"] == 2]

    max_p1 = primera[0]["potencial"] if primera else 1.0
    for idx, item in enumerate(primera, start=1):
        item["rank_div"] = idx
        item["pct_div"] = round((item["potencial"] / max_p1) * 100, 1) if max_p1 > 0 else 0.0

    max_p2 = segunda[0]["potencial"] if segunda else 1.0
    for idx, item in enumerate(segunda, start=1):
        item["rank_div"] = idx
        item["pct_div"] = round((item["potencial"] / max_p2) * 100, 1) if max_p2 > 0 else 0.0

    # sincronizar rank_div y pct_div en la lista global
    map_div = {x["equipo"]: (x["rank_div"], x["pct_div"]) for x in primera + segunda}
    for item in lista:
        r_d, p_d = map_div.get(item["equipo"], (1, 100.0))
        item["rank_div"] = r_d
        item["pct_div"] = p_d

    media_global = round(sum(x["potencial"] for x in lista) / len(lista), 2) if lista else 0.0
    media_primera = round(sum(x["potencial"] for x in primera) / len(primera), 2) if primera else 0.0
    media_segunda = round(sum(x["potencial"] for x in segunda) / len(segunda), 2) if segunda else 0.0

    return {
        "jornada": jornada,
        "lista": lista,
        "primera": primera,
        "segunda": segunda,
        "media_global": media_global,
        "media_primera": media_primera,
        "media_segunda": media_segunda,
    }


@app.route("/potenciales")
def vista_potenciales():
    jornadas = obtener_jornadas()
    jornada = request.args.get("jornada", "PreMercado")
    ctx = _construir_ranking_potenciales(jornada, modo_v2=False)

    return render_template(
        "potenciales.html",
        equipos=equipos_liga,
        equipos2=ctx["lista"],
        primera=ctx["primera"],
        segunda=ctx["segunda"],
        media_global=ctx["media_global"],
        media_primera=ctx["media_primera"],
        media_segunda=ctx["media_segunda"],
        jornadas=jornadas,
        jornada_actual=ctx["jornada"],
    )


@app.route("/potencialesV2")
def vista_potenciales_v2():
    jornadas = obtener_jornadas()
    jornada = request.args.get("jornada", "PreMercado")
    ctx = _construir_ranking_potenciales(jornada, modo_v2=True)

    return render_template(
        "potencialesV2.html",
        equipos=equipos_liga,
        equipos2=ctx["lista"],
        primera=ctx["primera"],
        segunda=ctx["segunda"],
        media_global=ctx["media_global"],
        media_primera=ctx["media_primera"],
        media_segunda=ctx["media_segunda"],
        jornadas=jornadas,
        jornada_actual=ctx["jornada"],
    )

# CALCULO DEL POTENCIAL DE UN EQUIPO
# VERSION PARA TODA LA PLANTILLA
@app.route("/potencial_equipo/<equipo>")
def potencial_equipo(equipo):
    if equipo not in equipos_liga or equipo == "lib":
        return "Equipo no encontrado", 404

    todas_jornadas = obtener_jornadas()
    jornadas_disponibles = [
        j for j in todas_jornadas
        if season_path(f"competiciones/Liga/{j}/{equipo}.txt").exists()
    ]

    jornada = request.args.get("jornada")
    if not jornada or not season_path(f"competiciones/Liga/{jornada}/{equipo}.txt").exists():
        if "PreMercado" in jornadas_disponibles and not jornada:
            jornada = "PreMercado"
        elif jornadas_disponibles:
            jornada = jornadas_disponibles[0]
        else:
            jornada = "PreMercado"

    ruta_jornada = season_path(f"competiciones/Liga/{jornada}/{equipo}.txt")
    if ruta_jornada.exists():
        ruta_archivo = ruta_jornada
    else:
        ruta_archivo = obtener_ruta_equipo_mas_reciente(equipo)

    jugadores = []
    f = cargar_jugadores(ruta_archivo) if ruta_archivo else []
    for linea in f:
        nombre = linea[0]
        edad = int(linea[1])
        nat = linea[2]
        iso = detectar_iso2(nat)
        bandera = flag_svg(iso)
        st = int(linea[3])
        tk = int(linea[4])
        ps = int(linea[5])
        sh = int(linea[6])

        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        foto = foto_jugador(nombre)
        sueldo, media, secundario, _ = salario_jugador(st, tk, ps, sh)

        valores = sorted([st, tk, ps, sh], reverse=True)
        top1, top2, top3 = valores[0], valores[1], valores[2]
        pot_top1 = round(top1 * POTENCIALES.get(top1, 0), 2)
        pot_top2 = round(top2 * POTENCIALES.get(top2, 0) * 0.75, 2)
        pot_top3 = round(top3 * POTENCIALES.get(top3, 0) * 0.30, 2)
        potencial = round(potencial_jugador(st, tk, ps, sh), 2)

        jugadores.append({
            "name": nombre,
            "age": edad,
            "nat": {"text": nat.upper(), "iso2": iso, "flag": bandera},
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "pos": pos,
            "pos_larga": pos_larga,
            "foto": foto,
            "media": media,
            "secundario": secundario,
            "terciario": top3,
            "pot_top1": pot_top1,
            "pot_top2": pot_top2,
            "pot_top3": pot_top3,
            "salario": round(sueldo, 2),
            "potencial": potencial
        })

    # ordenar jugadores por potencial
    jugadores = sorted(jugadores, key=lambda x: (x["potencial"], x["media"]), reverse=True)

    # Identificar Top 16 competitivo (1 mejor GK + 15 mejores jugadores de campo)
    gk_count = 0
    outfield_count = 0
    for j in jugadores:
        if j["pos"] == "GK" or j["st"] >= 6:
            if gk_count < 1:
                j["en_top16"] = True
                gk_count += 1
            else:
                j["en_top16"] = False
        else:
            if outfield_count < 15:
                j["en_top16"] = True
                outfield_count += 1
            else:
                j["en_top16"] = False

    total_equipo = round(sum(j["potencial"] for j in jugadores), 2)
    total_top16 = round(sum(j["potencial"] for j in jugadores if j["en_top16"]), 2)
    num_top16 = sum(1 for j in jugadores if j["en_top16"])
    potencial_medio = round(total_equipo / len(jugadores), 2) if jugadores else 0
    edad_media = round(sum(j["age"] for j in jugadores) / len(jugadores), 1) if jugadores else 0

    for j in jugadores:
        j["pct_pot"] = round((j["potencial"] / total_equipo) * 100, 1) if total_equipo > 0 else 0

    # Desglose por líneas
    def resumen_linea(filtro_pos):
        sub = [j for j in jugadores if j["pos"] in filtro_pos]
        pts = round(sum(j["potencial"] for j in sub), 2)
        pct = round((pts / total_equipo) * 100, 1) if total_equipo > 0 else 0
        avg = round(pts / len(sub), 2) if sub else 0
        return {"count": len(sub), "potencial": pts, "pct": pct, "media": avg}

    lineas_pot = {
        "GK": resumen_linea(("GK",)),
        "DF": resumen_linea(("DF",)),
        "MID": resumen_linea(("DM", "MF", "AM")),
        "FW": resumen_linea(("FW",)),
    }

    mvp = jugadores[0] if jugadores else None
    jovenes_sub23 = [j for j in jugadores if j["age"] <= 23]
    mvp_joven = jovenes_sub23[0] if jovenes_sub23 else None

    # Calcular posición en el ranking de la jornada
    ranking_pos = None
    total_clubes_jornada = 0
    if season_path(f"competiciones/Liga/{jornada}").is_dir():
        plantillas_jornada = cargar_plantillas(jornada)
        totales_jornada = sorted(
            [(eq_id, calcular_potencial_equipo(pl)) for eq_id, pl in plantillas_jornada.items()],
            key=lambda x: x[1],
            reverse=True
        )
        total_clubes_jornada = len(totales_jornada)
        for idx, (eq_id, _) in enumerate(totales_jornada, start=1):
            if eq_id == equipo:
                ranking_pos = idx
                break

    info_club = equipos_liga.get(equipo, {})
    division_num = info_club.get("division", 1)
    division_nombre = "Primera División" if division_num == 1 else "Segunda División"
    color_club = info_club.get("color", "#0f172a")

    rangos_all = cargar_rangos()
    rangos = rangos_all.get(equipo, {"liga": "-", "copa": "-"})
    color_rango_liga = COLORES_LIGA.get(rangos["liga"], "#64748b")
    color_rango_copa = COLORES_COPA.get(rangos["copa"], "#64748b")

    nombre_equipo = traducir_equipos(equipo)

    return render_template(
        "potencial_equipo.html",
        equipo=equipo,
        jugadores=jugadores,
        nombre_largo=nombre_equipo,
        total=total_equipo,
        total_top16=total_top16,
        num_top16=num_top16,
        potencial_medio=potencial_medio,
        edad_media=edad_media,
        lineas_pot=lineas_pot,
        mvp=mvp,
        mvp_joven=mvp_joven,
        num_sub23=len(jovenes_sub23),
        ranking_pos=ranking_pos,
        total_clubes_jornada=total_clubes_jornada,
        jornada=jornada,
        jornadas_disponibles=jornadas_disponibles,
        division_num=division_num,
        division_nombre=division_nombre,
        color_club=color_club,
        rangos=rangos,
        color_rango_liga=color_rango_liga,
        color_rango_copa=color_rango_copa,
        equipos=equipos_liga
    )

# CALCULO DEL POTENCIAL DE UN EQUIPO
# VERSION PARA LOS MEJORES 16
@app.route("/potencial_equipoV2/<equipo>")
def potencial_equipoV2(equipo):
    if equipo not in equipos_liga or equipo == "lib":
        return "Equipo no encontrado", 404

    todas_jornadas = obtener_jornadas()
    jornadas_disponibles = [
        j for j in todas_jornadas
        if season_path(f"competiciones/Liga/{j}/{equipo}.txt").exists()
    ]

    jornada = request.args.get("jornada")
    if not jornada or not season_path(f"competiciones/Liga/{jornada}/{equipo}.txt").exists():
        if "PreMercado" in jornadas_disponibles and not jornada:
            jornada = "PreMercado"
        elif jornadas_disponibles:
            jornada = jornadas_disponibles[0]
        else:
            jornada = "PreMercado"

    ruta_jornada = season_path(f"competiciones/Liga/{jornada}/{equipo}.txt")
    if ruta_jornada.exists():
        ruta_archivo = ruta_jornada
    else:
        ruta_archivo = obtener_ruta_equipo_mas_reciente(equipo)

    jugadores = []
    f = cargar_jugadores(ruta_archivo) if ruta_archivo else []
    for linea in f:
        nombre = linea[0]
        edad = int(linea[1])
        nat = linea[2]
        iso = detectar_iso2(nat)
        bandera = flag_svg(iso)
        st = int(linea[3])
        tk = int(linea[4])
        ps = int(linea[5])
        sh = int(linea[6])

        pos = detectar_posicion_por_stats(st, tk, ps, sh)
        pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
        foto = foto_jugador(nombre)
        sueldo, media, secundario, _ = salario_jugador(st, tk, ps, sh)

        valores = sorted([st, tk, ps, sh], reverse=True)
        top1, top2, top3 = valores[0], valores[1], valores[2]
        pot_top1 = round(top1 * POTENCIALES.get(top1, 0), 2)
        pot_top2 = round(top2 * POTENCIALES.get(top2, 0) * 0.75, 2)
        pot_top3 = round(top3 * POTENCIALES.get(top3, 0) * 0.30, 2)
        potencial = round(potencial_jugador(st, tk, ps, sh), 2)

        jugadores.append({
            "name": nombre,
            "age": edad,
            "nat": {"text": nat.upper(), "iso2": iso, "flag": bandera},
            "st": st,
            "tk": tk,
            "ps": ps,
            "sh": sh,
            "pos": pos,
            "pos_larga": pos_larga,
            "foto": foto,
            "media": media,
            "secundario": secundario,
            "terciario": top3,
            "pot_top1": pot_top1,
            "pot_top2": pot_top2,
            "pot_top3": pot_top3,
            "salario": round(sueldo, 2),
            "potencial": potencial
        })

    # ordenar jugadores por potencial
    jugadores = sorted(jugadores, key=lambda x: (x["potencial"], x["media"]), reverse=True)

    porteros = []
    campo = []
    for jugador in jugadores:
        if jugador["st"] >= 6 or jugador["pos"] == "GK":
            porteros.append(jugador)
        else:
            campo.append(jugador)

    mejor_portero = porteros[:1]
    for p in mejor_portero:
        p["rol_v2"] = "Portero Titular (#1 GK)"
        p["rol_badge"] = "gk-leader"

    mejores_jugadores = campo[:15]
    for idx_c, c_jug in enumerate(mejores_jugadores, start=1):
        if idx_c <= 10:
            c_jug["rol_v2"] = f"Once Base (#{idx_c} Campo)"
            c_jug["rol_badge"] = "xi-core"
        else:
            c_jug["rol_v2"] = f"Rotación Top 15 (#{idx_c} Campo)"
            c_jug["rol_badge"] = "rot-top15"

    plantilla_final = mejor_portero + mejores_jugadores

    # Jugadores fuera del corte Top 16 (Fondo de Armario)
    resto_porteros = porteros[1:]
    for p in resto_porteros:
        p["rol_v2"] = "Portero Reserva (Excluido)"
    resto_campo = campo[15:]
    for c_jug in resto_campo:
        c_jug["rol_v2"] = "Fondo de Armario (Excluido)"
    descartados = sorted(resto_porteros + resto_campo, key=lambda x: (x["potencial"], x["media"]), reverse=True)

    total_equipo = round(sum(j["potencial"] for j in plantilla_final), 2)
    total_plantilla_completa = round(sum(j["potencial"] for j in jugadores), 2)
    pct_concentracion = round((total_equipo / total_plantilla_completa) * 100, 1) if total_plantilla_completa > 0 else 0
    potencial_medio = round(total_equipo / len(plantilla_final), 2) if plantilla_final else 0
    edad_media = round(sum(j["age"] for j in plantilla_final) / len(plantilla_final), 1) if plantilla_final else 0
    corte_campo = mejores_jugadores[-1]["potencial"] if mejores_jugadores else 0

    for j in plantilla_final:
        j["pct_pot"] = round((j["potencial"] / total_equipo) * 100, 1) if total_equipo > 0 else 0

    # Desglose por líneas dentro del Top 16
    def resumen_linea_v2(filtro_pos):
        sub = [j for j in plantilla_final if j["pos"] in filtro_pos]
        pts = round(sum(j["potencial"] for j in sub), 2)
        pct = round((pts / total_equipo) * 100, 1) if total_equipo > 0 else 0
        avg = round(pts / len(sub), 2) if sub else 0
        return {"count": len(sub), "potencial": pts, "pct": pct, "media": avg}

    lineas_pot = {
        "GK": resumen_linea_v2(("GK",)),
        "DF": resumen_linea_v2(("DF",)),
        "MID": resumen_linea_v2(("DM", "MF", "AM")),
        "FW": resumen_linea_v2(("FW",)),
    }

    mvp = max(plantilla_final, key=lambda x: x["potencial"]) if plantilla_final else None

    # Calcular posición en el ranking V2 de la jornada
    ranking_v2_pos = None
    total_clubes_jornada = 0
    if season_path(f"competiciones/Liga/{jornada}").is_dir():
        plantillas_jornada = cargar_plantillas(jornada)
        totales_v2_jornada = sorted(
            [(eq_id, calcular_potencial_equipo_v2(pl, eq_id)["potencial"]) for eq_id, pl in plantillas_jornada.items()],
            key=lambda x: x[1],
            reverse=True
        )
        total_clubes_jornada = len(totales_v2_jornada)
        for idx, (eq_id, _) in enumerate(totales_v2_jornada, start=1):
            if eq_id == equipo:
                ranking_v2_pos = idx
                break

    info_club = equipos_liga.get(equipo, {})
    division_num = info_club.get("division", 1)
    division_nombre = "Primera División" if division_num == 1 else "Segunda División"
    color_club = info_club.get("color", "#0f172a")

    rangos_all = cargar_rangos()
    rangos = rangos_all.get(equipo, {"liga": "-", "copa": "-"})
    color_rango_liga = COLORES_LIGA.get(rangos["liga"], "#64748b")
    color_rango_copa = COLORES_COPA.get(rangos["copa"], "#64748b")

    nombre_equipo = traducir_equipos(equipo)

    return render_template(
        "potencialV2_equipo.html",
        equipo=equipo,
        jugadores=plantilla_final,
        descartados=descartados,
        total_plantilla_count=len(jugadores),
        nombre_largo=nombre_equipo,
        total=total_equipo,
        total_plantilla_completa=total_plantilla_completa,
        pct_concentracion=pct_concentracion,
        potencial_medio=potencial_medio,
        edad_media=edad_media,
        corte_campo=corte_campo,
        lineas_pot=lineas_pot,
        mvp=mvp,
        ranking_v2_pos=ranking_v2_pos,
        total_clubes_jornada=total_clubes_jornada,
        jornada=jornada,
        jornadas_disponibles=jornadas_disponibles,
        division_num=division_num,
        division_nombre=division_nombre,
        color_club=color_club,
        rangos=rangos,
        color_rango_liga=color_rango_liga,
        color_rango_copa=color_rango_copa,
        equipos=equipos_liga
    )

# ===================================================================
#  Presupuesto
# ===================================================================
@app.route("/presupuesto/<equipo>", methods=["GET", "POST"])
def presupuesto_equipo(equipo):
    equipo = (equipo or "").strip().lower()
    if equipo not in equipos_liga or equipo == "lib":
        return "Equipo no encontrado", 404

    info_club = equipos_liga.get(equipo, {})
    div_num = info_club.get("division", 1)
    color_club = info_club.get("color", "#0f172a")
    div_texto = 'Primera División' if div_num == 1 else 'Segunda División'

    division = div_texto
    rangos = cargar_rangos().get(equipo, {"liga": "C", "copa": "C"})

    color_liga = COLORES_LIGA.get(rangos["liga"], "#64748b")
    color_copa = COLORES_COPA.get(rangos["copa"], "#64748b")

    # valores por defecto
    posicion = 10
    ronda_fede = "Octavos"
    tipo_copa = "rey"
    ronda_rey = "Octavos"

    if request.method == "POST":
        try:
            posicion = max(1, min(16, int(request.form.get("posicion", 10))))
        except (TypeError, ValueError):
            posicion = 10
        ronda_fede = request.form.get("ronda_fede", "Octavos")
        tipo_copa = request.form.get("tipo_copa", "rey")
        if tipo_copa == "regional":
            ronda_rey = request.form.get("ronda_regional") or request.form.get("ronda_rey", "Octavos")
        else:
            ronda_rey = request.form.get("ronda_rey", "Octavos")

    # premios copa
    ingreso_fede = premio_copa(rangos["copa"], ronda_fede, TABLA_FEDERACION)
    if tipo_copa == "regional":
        ingreso_rey = premio_copa(rangos["copa"], ronda_rey, TABLA_REGIONAL)
        nombre_copa = "Copa Regional"
    else:
        ingreso_rey = premio_copa(rangos["copa"], ronda_rey, TABLA_REY)
        nombre_copa = "Copa del Rey"

    # premio liga y tramo activo
    ingreso_liga = premio_liga(equipo, division, posicion)
    if posicion == 1:
        tramo_liga_actual = "Campeon"
    elif posicion in (2, 3):
        tramo_liga_actual = "2-3"
    elif posicion in (4, 5):
        tramo_liga_actual = "4-5"
    elif 6 <= posicion <= 8:
        tramo_liga_actual = "6-8"
    elif 9 <= posicion <= 12:
        tramo_liga_actual = "9-12"
    elif posicion in (13, 14):
        tramo_liga_actual = "13-14"
    else:
        tramo_liga_actual = "15-16"

    tabla_liga_base = TABLA_PRIMERA if div_num == 1 else TABLA_SEGUNDA
    tabla_liga_club = tabla_liga_base.get(rangos["liga"], {})
    tabla_fede_club = TABLA_FEDERACION.get(rangos["copa"], {})
    tabla_rey_club = TABLA_REY.get(rangos["copa"], {})
    tabla_regional_club = TABLA_REGIONAL.get(rangos["copa"], {})

    # Masa salarial real de la plantilla actual
    ruta_plantilla = obtener_ruta_equipo_mas_reciente(equipo)
    masa_salarial_1_2 = 0.0
    num_jugadores = 0
    if ruta_plantilla:
        jugs = cargar_jugadores(ruta_plantilla)
        num_jugadores = len(jugs)
        for j in jugs:
            sueldo, _, _, _ = salario_jugador(j[3], j[4], j[5], j[6])
            masa_salarial_1_2 += sueldo
    masa_salarial_1_2 = round(masa_salarial_1_2, 2)
    masa_salarial_anual = round(masa_salarial_1_2 * 2, 2)

    presupuesto = cargar_presupuesto_equipo(equipo)

    ingresos_deportivos = round(ingreso_liga + ingreso_fede + ingreso_rey, 2)
    ingresos = ingresos_deportivos
    gastos = 0.0

    for p in presupuesto:
        if p["cantidad"] > 0:
            ingresos += p["cantidad"]
        else:
            gastos += abs(p["cantidad"])

    ingresos = round(ingresos, 2)
    gastos = round(gastos, 2)
    balance = round(ingresos - gastos, 2)
    margen_salarial = round(ingresos_deportivos - masa_salarial_1_2, 2)
    nombre_equipo = traducir_equipos(equipo)

    return render_template(
        "presupuesto_equipo.html",
        equipo=equipo,
        division=division,
        division_num=div_num,
        color_club=color_club,
        rangos=rangos,
        color_liga=color_liga,
        color_copa=color_copa,
        nombre_largo=nombre_equipo,

        posicion=posicion,
        tramo_liga_actual=tramo_liga_actual,
        ronda_fede=ronda_fede,
        tipo_copa=tipo_copa,
        nombre_copa=nombre_copa,
        ronda_rey=ronda_rey,

        ingreso_liga=ingreso_liga,
        ingreso_fede=ingreso_fede,
        ingreso_rey=ingreso_rey,
        ingresos_deportivos=ingresos_deportivos,

        masa_salarial_1_2=masa_salarial_1_2,
        masa_salarial_anual=masa_salarial_anual,
        num_jugadores=num_jugadores,
        margen_salarial=margen_salarial,

        tabla_liga_club=tabla_liga_club,
        tabla_fede_club=tabla_fede_club,
        tabla_rey_club=tabla_rey_club,
        tabla_regional_club=tabla_regional_club,

        presupuesto=presupuesto,
        ingresos=ingresos,
        gastos=gastos,
        balance=balance,

        equipos=equipos_liga,

        RONDAS_FEDERACION=RONDAS_FEDERACION,
        RONDAS_REY=RONDAS_REY,
        RONDAS_REGIONAL=RONDAS_REGIONAL,
    )

# ===================================================================
#  Partidos (Redirección inteligente a Carrusel en Vivo / Reportes)
# ===================================================================
@app.route("/partidos")
def partidos():
    return redirect("/carrusel-en-vivo")


@app.route("/partido/<archivo>")
def partido(archivo):
    nombre_stem = archivo.replace(".txt", "")
    for p in season_path("competiciones").rglob(f"{nombre_stem}.txt"):
        parts = p.parts
        try:
            c_idx = parts.index("competiciones")
            comp = parts[c_idx + 1]
            ronda = parts[c_idx + 2]
            return redirect(url_for("reporte", competicion=comp, ronda=ronda, partido=nombre_stem))
        except (ValueError, IndexError):
            pass
    return redirect("/carrusel-en-vivo")

# ===================================================================
#  ASCENSOS y PALMARES
# ===================================================================
@app.route("/ascensos")
def ascensos():
    tabla_primera = calcular_clasificacion_desde_jornadas(
        division=1,
        base_dirs=["competiciones/Primera", "competiciones/Liga"]
    )
    tabla_segunda = calcular_clasificacion_desde_jornadas(
        division=2,
        base_dirs=["competiciones/Segunda", "competiciones/Liga"]
    )
    ascensos_data = build_ascensos_view_data()
    return render_template(
        "ascensos.html",
        equipos=equipos_liga,
        tabla_primera=tabla_primera,
        tabla_segunda=tabla_segunda,
        ascensos_data=ascensos_data,
    )


@app.route("/palmares")
def palmares():
    tabla_primera = calcular_clasificacion_desde_jornadas(
        division=1,
        base_dirs=["competiciones/Primera", "competiciones/Liga"]
    )
    tabla_segunda = calcular_clasificacion_desde_jornadas(
        division=2,
        base_dirs=["competiciones/Segunda", "competiciones/Liga"]
    )
    palmares_data = build_palmares_view_data(tabla_primera, tabla_segunda)
    return render_template(
        "titulos.html",
        equipos=equipos_liga,
        tabla_primera=tabla_primera,
        tabla_segunda=tabla_segunda,
        palmares_data=palmares_data,
    )

# ===================================================================
#  MERCADO
# ===================================================================


def clean_filtro(valor):
    if not valor:
        return None
    if valor.lower() in ["todos", "todas", "all"]:
        return None
    return valor


def normalizar(texto):
    if not texto:
        return ""

    texto = texto.lower().strip()

    # quitar tildes
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))

    # unificar separadores
    texto = re.sub(r"[_\- ]+", " ", texto)

    return texto


@app.route("/mercado")
def mercado():
    from core.market_service import (
        obtener_traspasos_base,
        filtrar_traspasos,
        calcular_kpis_mercado,
        paginar_traspasos,
    )
    from urllib.parse import urlencode

    filtros = {
        "temporada": clean_filtro(request.args.get("temporada")),
        "momento": clean_filtro(request.args.get("momento")),
        "tipo": clean_filtro(request.args.get("tipo")),
        "posicion": clean_filtro(request.args.get("posicion")),
        "club": clean_filtro(request.args.get("club")),
        "jugador": (request.args.get("jugador") or "").strip() or None,
    }

    base = obtener_traspasos_base()
    temporadas_disp = sorted(list({d["temporada"] for d in base if d.get("temporada")}), reverse=True)
    momentos_disp = ["Verano", "Invierno"]
    total_historico = len(base)

    datos_ordenados = filtrar_traspasos(base, filtros)
    kpis = calcular_kpis_mercado(datos_ordenados)

    pag_info = paginar_traspasos(
        datos_ordenados,
        page_param=request.args.get("page", 1),
        per_page_param=request.args.get("per_page", 15),
    )

    def build_url_mercado(p=None, pp=None):
        args = {}
        for k, v in request.args.items():
            if v:
                args[k] = v
        if p is not None:
            args["page"] = str(p)
        if pp is not None:
            args["per_page"] = str(pp)
            args["page"] = "1"
        return f"/mercado?{urlencode(args)}" if args else "/mercado"

    return render_template(
        "mercado.html",
        equipos=equipos_liga,
        traspasos=pag_info["traspasos_pagina"],
        filtros=filtros,
        tipo_traspasos=COLORES_TIPO,
        temporadas_disp=temporadas_disp,
        momentos_disp=momentos_disp,
        total_historico=total_historico,
        total_ops=kpis["total_ops"],
        volumen_total=kpis["volumen_total"],
        ops_con_coste_count=kpis["ops_con_coste_count"],
        coste_medio_pagado=kpis["coste_medio_pagado"],
        edad_media_mercado=kpis["edad_media_mercado"],
        fichaje_record=kpis["fichaje_record"],
        top_fichajes=kpis["top_fichajes"],
        top_compradores=kpis["top_compradores"],
        top_vendedores=kpis["top_vendedores"],
        top_activos=kpis["top_activos"],
        lista_resumen_tipos=kpis["lista_resumen_tipos"],
        page=pag_info["page"],
        per_page=pag_info["per_page"],
        total_paginas=pag_info["total_paginas"],
        offset=pag_info["offset"],
        es_todos=pag_info["es_todos"],
        paginas_visibles=pag_info["paginas_visibles"],
        url_pag=lambda p: build_url_mercado(p=p),
        url_per_page=lambda pp: build_url_mercado(pp=pp),
    )


# ===================================================================
#  SIMULADOR DE NEGOCIACIONES («TRADE MACHINE»)
# ===================================================================
@app.route("/trade-machine")
@app.route("/mercado/simulador")
@app.route("/simulador-traspasos")
def trade_machine():
    from core.trade_service import (
        obtener_club_trade_completo,
        obtener_todos_los_clubes_resumen,
    )
    club_a_id = request.args.get("c1", "rma").lower().strip()
    club_b_id = request.args.get("c2", "fcb").lower().strip()

    if club_a_id not in equipos_liga or club_a_id == "lib":
        club_a_id = "rma"
    if club_b_id not in equipos_liga or club_b_id == "lib" or club_b_id == club_a_id:
        club_b_id = "fcb" if club_a_id != "fcb" else "atm"

    clubes_resumen = obtener_todos_los_clubes_resumen()
    club_a = obtener_club_trade_completo(club_a_id)
    club_b = obtener_club_trade_completo(club_b_id)

    return render_template(
        "trade_machine.html",
        club_a=club_a,
        club_b=club_b,
        clubes_resumen=clubes_resumen,
    )


@app.route("/api/trade/club/<equipo_id>")
def api_trade_club(equipo_id):
    from core.trade_service import obtener_club_trade_completo
    equipo_id = equipo_id.lower().strip()
    if equipo_id not in equipos_liga or equipo_id == "lib":
        return jsonify({"status": "error", "error": "Club no válido"}), 404
    data = obtener_club_trade_completo(equipo_id)
    return jsonify({"status": "ok", "club": data})


@app.route("/api/trade/simular", methods=["POST"])
def api_trade_simular():
    from core.trade_service import simular_trade
    req_data = request.get_json() or {}
    club_a_id = (req_data.get("club_a") or "rma").lower().strip()
    club_b_id = (req_data.get("club_b") or "fcb").lower().strip()
    salen_a = req_data.get("salen_a") or []
    salen_b = req_data.get("salen_b") or []
    try:
        dinero = float(req_data.get("dinero", 0.0))
    except (ValueError, TypeError):
        dinero = 0.0
    tipo = req_data.get("tipo", "traspaso")
    clausulas_cesion = req_data.get("clausulas_cesion")

    resultado = simular_trade(
        club_a_id=club_a_id,
        club_b_id=club_b_id,
        nombres_salen_a=salen_a,
        nombres_salen_b=salen_b,
        dinero_a_hacia_b=dinero,
        tipo_operacion=tipo,
        clausulas_cesion=clausulas_cesion,
    )
    return jsonify({"status": "ok", "resultado": resultado})

# ===================================================================
#  📊 ANALÍTICA WEB & DASHBOARD DE ESTADÍSTICAS
# ===================================================================


@app.route("/managers")
def managers_dashboard():
    from core.managers_service import obtener_dashboard_managers

    temporadas = get_temporadas_disponibles()
    ids_validos = {temporada["id"] for temporada in temporadas}
    temporada_solicitada = request.args.get("temporada")
    temporada_id = temporada_solicitada if temporada_solicitada in ids_validos else get_active_season_id()

    division = request.args.get("division", "todas")
    if division not in {"todas", "1", "2"}:
        division = "todas"

    return render_template(
        "managers.html",
        dashboard=obtener_dashboard_managers(temporada_id, division),
        temporada_id=temporada_id,
        division=division,
        temporadas=temporadas,
    )


@app.route("/estadisticas")
def estadisticas_view():
    from core.analytics_service import obtener_metricas_dashboard
    dias_param = request.args.get("dias", "30")
    try:
        dias = int(dias_param)
    except (ValueError, TypeError):
        dias = 30
    metricas = obtener_metricas_dashboard(filtro_dias=dias)
    return render_template("estadisticas.html", metricas=metricas, filtro_dias=dias)


@app.route("/api/analytics/resumen")
def api_analytics_resumen():
    from core.analytics_service import obtener_metricas_dashboard
    dias_param = request.args.get("dias", "30")
    try:
        dias = int(dias_param)
    except (ValueError, TypeError):
        dias = 30
    data = obtener_metricas_dashboard(filtro_dias=dias)
    return jsonify({"status": "ok", "metricas": data})

# ===================================================================
#  GALA DE PREMIOS & ONCE IDEAL (TOTW / TOTS)
# ===================================================================
@app.route("/premios")
@app.route("/once-ideal")
@app.route("/gala")
def premios_view():
    from core.awards_service import (
        obtener_jornadas_disponibles,
        calcular_once_ideal_jornada,
        calcular_gala_temporada,
    )
    comp = request.args.get("comp", "primera").lower().strip()
    if comp not in ("primera", "segunda", "federacion"):
        comp = "primera"

    jornadas_disp = obtener_jornadas_disponibles(comp)
    ultima_j = jornadas_disp[-1] if jornadas_disp else "J1"

    ronda_req = request.args.get("j", ultima_j).strip()
    es_temporada = (ronda_req.lower() in ("temporada", "tots", "all"))

    if es_temporada:
        ronda_activa = "temporada"
        ronda_titulo = "Temporada Completa (TOTS)"
    else:
        ronda_activa = ronda_req if ronda_req in jornadas_disp else ultima_j
        num_j = ronda_activa.replace("J", "")
        ronda_titulo = f"Jornada {num_j}"

    totw_inicial = calcular_once_ideal_jornada(comp, ronda_activa if not es_temporada else ultima_j)
    gala_inicial = calcular_gala_temporada(comp)

    return render_template(
        "premios.html",
        competicion_slug=comp,
        jornadas_disp=jornadas_disp,
        ronda_activa=ronda_activa,
        ronda_titulo=ronda_titulo,
        es_temporada=es_temporada,
        totw_inicial=totw_inicial,
        gala_inicial=gala_inicial,
    )


@app.route("/api/premios/once")
def api_premios_once():
    from core.awards_service import calcular_once_ideal_jornada
    comp = request.args.get("comp", "primera").lower().strip()
    ronda = request.args.get("ronda", "J1").strip()
    totw = calcular_once_ideal_jornada(comp, ronda)
    return jsonify({"status": "ok", "totw": totw})


@app.route("/api/premios/gala")
def api_premios_gala():
    from core.awards_service import calcular_gala_temporada
    comp = request.args.get("comp", "primera").lower().strip()
    gala = calcular_gala_temporada(comp)
    return jsonify({"status": "ok", "gala": gala})

# ===================================================================
#  📅 CALENDARIO OFICIAL Y GESTIÓN
# ===================================================================
@app.route("/calendario")
def vista_calendario():
    from core.calendar_service import CalendarService, get_all_competition_metadata
    COMPETITION_METADATA = get_all_competition_metadata()
    from datetime import date

    hoy = date.today()
    try:
        mes_solicitado = int(request.args.get("mes", hoy.month))
    except (ValueError, TypeError):
        mes_solicitado = hoy.month

    try:
        anio_solicitado = int(request.args.get("anio", hoy.year))
    except (ValueError, TypeError):
        anio_solicitado = hoy.year

    if mes_solicitado < 1 or mes_solicitado > 12:
        mes_solicitado = hoy.month
    if anio_solicitado < 2020 or anio_solicitado > 2035:
        anio_solicitado = hoy.year

    filtro_comp = (request.args.get("competicion") or "").strip().lower()

    cal_data = CalendarService.build_month_calendar(anio_solicitado, mes_solicitado)
    todos_eventos = CalendarService.get_calendar_events()
    proximos_eventos = CalendarService.get_upcoming_events(limit=4)
    proximo_inmediato = proximos_eventos[0] if proximos_eventos else None

    # Filtrar eventos del mes si hay filtro activo de competición
    if filtro_comp and filtro_comp in COMPETITION_METADATA:
        semanas_filtradas = []
        for sem in cal_data["semanas"]:
            dias_sem = []
            for d in sem:
                d_copy = dict(d)
                evs = [e for e in d.get("eventos", []) if e.get("competicion") == filtro_comp]
                d_copy["eventos"] = evs
                d_copy["tiene_eventos"] = len(evs) > 0
                dias_sem.append(d_copy)
            semanas_filtradas.append(dias_sem)
        cal_data["semanas"] = semanas_filtradas
        cal_data["total_eventos_mes"] = sum(
            len(d["eventos"]) for sem in semanas_filtradas for d in sem if d.get("en_mes")
        )

    return render_template(
        "calendario.html",
        equipos=equipos_liga,
        cal=cal_data,
        todos_eventos=todos_eventos,
        proximos_eventos=proximos_eventos,
        proximo_inmediato=proximo_inmediato,
        total_eventos_temporada=len(todos_eventos),
        competiciones_meta=COMPETITION_METADATA,
        filtro_competicion=filtro_comp,
    )


@app.route("/admin/calendario")
@admin_required
def admin_calendario():
    from core.calendar_service import CalendarService, get_all_competition_metadata
    COMPETITION_METADATA = get_all_competition_metadata()
    eventos = CalendarService.get_calendar_events()
    total_eventos = len(eventos)
    planificados = sum(1 for e in eventos if e.get("estado") == "Planificado")
    finalizados = sum(1 for e in eventos if e.get("estado") == "Finalizado")
    en_curso = sum(1 for e in eventos if e.get("estado") == "En curso")

    return render_template(
        "admin_calendario.html",
        equipos=equipos_liga,
        eventos=eventos,
        total_eventos=total_eventos,
        planificados=planificados,
        finalizados=finalizados,
        en_curso=en_curso,
        competiciones_meta=COMPETITION_METADATA,
    )


@app.route("/admin/completar-calendario")
@admin_required
def admin_completar_calendario():
    from core.calendar_service import GesligaCalendarService
    from core.season_service import season_path
    import re

    def contar_jugadas(comp_name: str) -> int:
        base = season_path(f"competiciones/{comp_name}")
        if not base.exists():
            return 0
        j_dirs = [d for d in base.glob("J*") if d.is_dir() and d.name[1:].isdigit()]
        jugadas = 0
        for d in j_dirs:
            f = d / f"{d.name}.txt"
            if f.exists():
                txt = f.read_text(encoding="utf-8", errors="ignore")
                if re.search(r"\d+\s*-\s*\d+", txt):
                    jugadas += 1
        return jugadas

    j_primera = contar_jugadas("Primera")
    j_segunda = contar_jugadas("Segunda")

    ges_urls = GesligaCalendarService.get_default_urls()
    return render_template(
        "admin_completar_calendario.html",
        default_primera_url=ges_urls["Primera"],
        default_segunda_url=ges_urls["Segunda"],
        j_jugadas_primera=j_primera,
        j_jugadas_segunda=j_segunda,
    )


@app.route("/api/admin/completar-calendario/previsualizar", methods=["POST"])
@admin_required
def api_admin_completar_calendario_previsualizar():
    from core.calendar_service import GesligaCalendarService
    from core.season_service import season_path
    import re

    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()
    competicion = data.get("competicion", "Primera").strip()
    j_inicio = int(data.get("j_inicio", 20))
    j_fin = int(data.get("j_fin", 30))

    if not url:
        return jsonify({"success": False, "error": "URL de Gesliga no proporcionada"}), 400

    try:
        calendario_full = GesligaCalendarService.descargar_calendario_gesliga(url)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 400

    comp_folder = "Primera" if "primera" in competicion.lower() else "Segunda"
    jornadas_preview = []
    total_partidos = 0

    for num_j in range(j_inicio, j_fin + 1):
        partidos = calendario_full.get(num_j) or []
        if not partidos:
            continue

        dir_j = season_path(f"competiciones/{comp_folder}/J{num_j}")
        fichero_j = dir_j / f"J{num_j}.txt"
        ya_jugada = False
        if fichero_j.exists():
            txt = fichero_j.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"\d+\s*-\s*\d+", txt):
                ya_jugada = True
        elif dir_j.exists() and len(list(dir_j.glob("*.txt"))) > 1:
            ya_jugada = True

        jornadas_preview.append({
            "numero": num_j,
            "ya_jugada": ya_jugada,
            "partidos": partidos
        })
        total_partidos += len(partidos)

    return jsonify({
        "success": True,
        "competicion": comp_folder,
        "total_jornadas": len(jornadas_preview),
        "total_partidos": total_partidos,
        "jornadas": jornadas_preview,
        "calendario": calendario_full
    })


@app.route("/api/admin/completar-calendario/guardar", methods=["POST"])
@admin_required
def api_admin_completar_calendario_guardar():
    from core.calendar_service import GesligaCalendarService

    data = request.get_json(silent=True) or {}
    competicion = data.get("competicion", "Primera").strip()
    partidos_dict = data.get("partidos") or {}
    j_inicio = int(data.get("j_inicio", 20))
    j_fin = int(data.get("j_fin", 30))
    sobrescribir = bool(data.get("sobrescribir_jugadas", False))

    if not partidos_dict:
        url = data.get("url", "").strip()
        if url:
            try:
                partidos_dict = GesligaCalendarService.descargar_calendario_gesliga(url)
            except Exception as e:
                return jsonify({"success": False, "error": f"Error descargando: {e}"}), 400
        else:
            return jsonify({"success": False, "error": "No hay partidos para guardar."}), 400

    partidos_int_keys = {}
    for k, v in partidos_dict.items():
        try:
            partidos_int_keys[int(k)] = v
        except Exception:
            pass

    try:
        resumen = GesligaCalendarService.guardar_calendario_jornadas(
            competicion=competicion,
            partidos_por_jornada=partidos_int_keys,
            j_inicio=j_inicio,
            j_fin=j_fin,
            sobrescribir_jugadas=sobrescribir
        )
        return jsonify({"success": True, "resumen": resumen})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ---------------------------------------------------------------------------
# GESTIÓN Y SORTEOS DE ENFRENTAMIENTOS DE COPAS (PRE-SIMULACIÓN)
# ---------------------------------------------------------------------------

@app.route("/admin/sorteo-copas")
@app.route("/admin/sorteo-copas/<competicion>")
@app.route("/admin/sorteo-copas/<competicion>/<ronda>")
@admin_required
def admin_sorteo_copas(competicion="rey", ronda=None):
    from core.cup_draw_service import (
        obtener_todas_copas,
        obtener_estado_ronda,
        obtener_clasificados_ronda_anterior,
    )
    from core.season_service import get_season_info

    todas_copas = obtener_todas_copas()
    comp_slug = (competicion or "rey").strip().lower()
    if comp_slug not in todas_copas:
        comp_slug = "rey"
    cfg = todas_copas[comp_slug]
    rondas = cfg["rondas"]
    ronda_sel = ronda if (ronda and ronda in rondas) else ("Cuartos" if "Cuartos" in rondas else rondas[0])

    estado_ronda = obtener_estado_ronda(comp_slug, ronda_sel)
    clasificados_info = obtener_clasificados_ronda_anterior(comp_slug, ronda_sel)

    return render_template(
        "admin_sorteo_copas.html",
        config_copas=todas_copas,
        comp_actual=cfg,
        ronda_actual=ronda_sel,
        estado_ronda=estado_ronda,
        clasificados_info=clasificados_info,
        equipos=equipos_liga,
        temporada_actual=get_season_info()
    )


@app.route("/api/admin/sorteo-copas/datos")
@admin_required
def api_admin_sorteo_copas_datos():
    from core.cup_draw_service import obtener_estado_ronda, obtener_clasificados_ronda_anterior
    comp = request.args.get("competicion", "rey")
    ronda = request.args.get("ronda", "Cuartos")
    try:
        estado = obtener_estado_ronda(comp, ronda)
        clasificados = obtener_clasificados_ronda_anterior(comp, ronda)
        return jsonify({
            "status": "ok",
            "estado": estado,
            "clasificados": clasificados
        })
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/sorteo-copas/importar-sortea2", methods=["POST"])
@admin_required
def api_admin_sorteo_copas_sortea2():
    from core.cup_draw_service import parsear_url_sortea2
    data = request.get_json(silent=True) or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"status": "error", "error": "URL no proporcionada."}), 400
    try:
        res = parsear_url_sortea2(url)
        return jsonify({"status": "ok", **res})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/sorteo-copas/interpretar-texto", methods=["POST"])
@admin_required
def api_admin_sorteo_copas_texto():
    from core.cup_draw_service import parsear_texto_enfrentamientos
    data = request.get_json(silent=True) or {}
    texto = data.get("texto", "").strip()
    if not texto:
        return jsonify({"status": "error", "error": "Texto vacío."}), 400
    try:
        res = parsear_texto_enfrentamientos(texto)
        return jsonify({"status": "ok", **res})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/sorteo-copas/sorteo-aleatorio", methods=["POST"])
@admin_required
def api_admin_sorteo_copas_aleatorio():
    from core.cup_draw_service import generar_sorteo_aleatorio
    data = request.get_json(silent=True) or {}
    equipos = data.get("equipos", [])
    if not equipos or len(equipos) < 2:
        return jsonify({"status": "error", "error": "Se necesitan al menos 2 equipos para sortear."}), 400
    try:
        partidos = generar_sorteo_aleatorio(equipos)
        return jsonify({"status": "ok", "partidos": partidos, "total_partidos": len(partidos)})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/sorteo-copas/guardar", methods=["POST"])
@admin_required
def api_admin_sorteo_copas_guardar():
    from core.cup_draw_service import guardar_enfrentamientos_copa
    data = request.get_json(silent=True) or {}
    competicion = data.get("competicion", "").strip().lower()
    ronda = data.get("ronda", "").strip()
    enfrentamientos = data.get("enfrentamientos", [])
    sobrescribir = bool(data.get("sobrescribir", False))
    copiar_plantillas = bool(data.get("copiar_plantillas", True))

    if not competicion or not ronda:
        return jsonify({"status": "error", "error": "Competición o ronda no especificadas."}), 400
    if not enfrentamientos:
        return jsonify({"status": "error", "error": "Lista de enfrentamientos vacía."}), 400

    try:
        res = guardar_enfrentamientos_copa(
            comp_slug=competicion,
            ronda_nom=ronda,
            enfrentamientos=enfrentamientos,
            sobrescribir=sobrescribir,
            copiar_plantillas=copiar_plantillas
        )
        return jsonify({"status": "ok", **res})
    except ValueError as ve:
        return jsonify({"status": "error", "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error interno: {e}"}), 500


@app.route("/api/calendario/eventos", methods=["GET"])
def api_calendario_eventos():
    from core.calendar_service import CalendarService
    comp = request.args.get("competicion", "").strip().lower()
    eventos = CalendarService.get_calendar_events()
    if comp:
        eventos = [e for e in eventos if e.get("competicion") == comp]
    return jsonify({"status": "ok", "eventos": eventos, "total": len(eventos)})


@app.route("/api/calendario/evento", methods=["POST"])
@admin_required
def api_calendario_crear_evento():
    from core.calendar_service import CalendarService
    data = request.get_json() or {}
    if not data.get("fecha") or not data.get("evento"):
        return jsonify({"status": "error", "error": "Fecha y nombre del evento son obligatorios."}), 400

    nuevo = CalendarService.add_event(data)
    return jsonify({"status": "ok", "evento": nuevo})


@app.route("/api/calendario/evento/<evento_id>/editar", methods=["POST"])
@admin_required
def api_calendario_editar_evento(evento_id):
    from core.calendar_service import CalendarService
    data = request.get_json() or {}
    actualizado = CalendarService.update_event(evento_id, data)
    if not actualizado:
        return jsonify({"status": "error", "error": "Evento no encontrado."}), 404
    return jsonify({"status": "ok", "evento": actualizado})


@app.route("/api/calendario/evento/<evento_id>/eliminar", methods=["POST", "DELETE"])
@admin_required
def api_calendario_eliminar_evento(evento_id):
    from core.calendar_service import CalendarService
    exito = CalendarService.delete_event(evento_id)
    if not exito:
        return jsonify({"status": "error", "error": "No se pudo eliminar el evento."}), 404
    return jsonify({"status": "ok", "mensaje": "Evento eliminado correctamente."})


@app.route("/api/calendario/generar_lote", methods=["POST"])
@admin_required
def api_calendario_generar_lote():
    from core.calendar_service import CalendarService
    data = request.get_json() or {}
    try:
        start_j = int(data.get("start_jornada", 1))
        end_j = int(data.get("end_jornada", 30))
        start_date = str(data.get("start_date", "")).strip()
        interval = int(data.get("interval_days", 7))
        if not start_date:
            return jsonify({"status": "error", "error": "Debes especificar una fecha de inicio válida."}), 400
        nuevos = CalendarService.generate_bulk_league(start_j, end_j, start_date, interval)
        return jsonify({"status": "ok", "total_generados": len(nuevos)})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 400

# ===================================================================
#  🌎 SELECCIONES NACIONALES Y CONVOCATORIAS OFICIALES
# ===================================================================
@app.route("/convocatoria")
@app.route("/selecciones")
def vista_convocatoria():
    from core.national_team_service import NationalTeamService
    continentes = NationalTeamService.obtener_estructura_continentes_y_paises()

    pais_req = (request.args.get("pais") or "esp").lower().strip()
    info_pais = NationalTeamService.obtener_info_pais(pais_req)
    jugadores_disponibles = NationalTeamService.obtener_jugadores_por_pais(pais_req)

    return render_template(
        "convocatoria.html",
        equipos=equipos_liga,
        continentes=continentes,
        pais_actual=pais_req,
        info_pais=info_pais,
        jugadores_disponibles=jugadores_disponibles
    )


@app.route("/api/selecciones/jugadores")
def api_selecciones_jugadores():
    from core.national_team_service import NationalTeamService
    pais = (request.args.get("pais") or "esp").lower().strip()
    jugadores = NationalTeamService.obtener_jugadores_por_pais(pais)
    info_pais = NationalTeamService.obtener_info_pais(pais)
    return jsonify({
        "status": "ok",
        "pais": info_pais,
        "total": len(jugadores),
        "jugadores": jugadores
    })


@app.route("/api/selecciones/descargar_txt", methods=["POST"])
def api_selecciones_descargar_txt():
    from core.national_team_service import NationalTeamService
    import io
    data = request.get_json(silent=True) or {}
    pais_cod = sanitize_filename_stem((data.get("pais") or "esp").lower(), default="esp", max_len=12)
    jugadores = data.get("jugadores") or []

    contenido_txt = NationalTeamService.generar_plantilla_txt(jugadores)

    buf = io.BytesIO(contenido_txt.encode("utf-8"))
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{pais_cod}.txt",
        mimetype="text/plain; charset=utf-8"
    )

# ===================================================================
#  COMPETICIONES
# ===================================================================
@app.route("/competiciones")
def competiciones():

    # -------------------------
    # 4. Render
    # -------------------------
    return render_template(
        "competiciones.html",
        equipos=equipos_liga
    )


@app.route("/clasificacion")
@app.route("/clasificacion/")
@app.route("/clasificacion/<division>")
@app.route("/clasificacion/<int:division>")
def clasificacion_alias(division="1"):
    d = str(division).strip().lower()
    if d in ("2", "segunda", "segunda-division", "segunda_division"):
        return redirect(url_for("segunda"))
    return redirect(url_for("primera"))

_CACHE_JORNADAS_LIGA = {}


def invalidar_cache_jornadas_liga():
    """Invalida la caché de jornadas de liga en memoria."""
    global _CACHE_JORNADAS_LIGA
    _CACHE_JORNADAS_LIGA.clear()


def invalidar_todas_las_caches():
    """Invalida todas las cachés en memoria del sistema ante cambios de datos o resultados."""
    try:
        from core.league_service import invalidar_cache_clasificacion
        invalidar_cache_clasificacion()
    except Exception:
        pass
    try:
        from core.performance_service import invalidar_cache_rendimiento
        invalidar_cache_rendimiento()
    except Exception:
        pass
    try:
        from core.comparator_service import invalidar_cache_comparador
        invalidar_cache_comparador()
    except Exception:
        pass
    try:
        from core.player_service import invalidar_cache_jugadores
        invalidar_cache_jugadores()
    except Exception:
        pass
    try:
        from core.fairplay_service import invalidar_cache_fairplay
        invalidar_cache_fairplay()
    except Exception:
        pass
    try:
        from core.carrusel_service import invalidar_cache_carrusel
        invalidar_cache_carrusel()
    except Exception:
        pass
    try:
        from core.press_service import invalidar_cache_prensa
        invalidar_cache_prensa()
    except Exception:
        pass
    try:
        from core.awards_service import invalidar_cache_awards
        invalidar_cache_awards()
    except Exception:
        pass
    try:
        from core.scouting_service import invalidar_cache_scouting
        invalidar_cache_scouting()
    except Exception:
        pass
    try:
        from core.market_service import invalidar_cache_mercado
        invalidar_cache_mercado()
    except Exception:
        pass
    try:
        from core.report_cache_service import ReportCacheService
        ReportCacheService.clear()
    except Exception:
        pass
    try:
        import core.records_service as rs
        rs._CACHE_RECORDS = None
        if rs.CACHE_FILE_PATH.exists():
            rs.CACHE_FILE_PATH.unlink(missing_ok=True)
    except Exception:
        pass
    global _RANKING_CACHE, _CACHE_JORNADAS_LIGA
    _RANKING_CACHE.clear()
    _CACHE_JORNADAS_LIGA.clear()


def obtener_jornadas_division_cacheadas(division: int, parser) -> list[dict]:
    """Obtiene y cachea en memoria las jornadas parseadas de una división."""
    comp_folder = "Primera" if division == 1 else ("Segunda" if division == 2 else "Federacion")
    dir_comp = season_path(f"competiciones/{comp_folder}")
    dir_liga = season_path("competiciones/Liga")
    mtime = max(
        (dir_comp.stat().st_mtime if dir_comp.exists() else 0.0),
        (dir_liga.stat().st_mtime if dir_liga.exists() else 0.0)
    )
    cache_key = (get_active_season_id(), division, mtime)
    if cache_key in _CACHE_JORNADAS_LIGA:
        return _CACHE_JORNADAS_LIGA[cache_key]

    max_j = 30 if division in (1, 2) else 8
    jornadas = []
    for num_j in range(1, max_j + 1):
        partidos_j = []
        dir_j = season_path(f"competiciones/{comp_folder}/J{num_j}")
        if not dir_j.exists():
            dir_j = season_path(f"competiciones/Liga/J{num_j}")
        if dir_j.exists():
            ronda_j = parser.parser_ronda.parsear(dir_j)
            if ronda_j and ronda_j.partidos:
                if division in (1, 2):
                    partidos_j = [
                        p for p in ronda_j.partidos
                        if getattr(p.local, 'codigo', '') in equipos_liga and equipos_liga[p.local.codigo].get("division") == division
                    ]
                else:
                    partidos_j = ronda_j.partidos
        jornadas.append({
            "numero": num_j,
            "vuelta": 1 if num_j <= 15 else 2,
            "partidos": partidos_j
        })
    _CACHE_JORNADAS_LIGA[cache_key] = jornadas
    return jornadas


@app.route("/primera")
def primera():
    parser = ParserCompeticion(equipos_liga)

    # 1. Clasificación 1ª División (16 equipos)
    tabla = calcular_clasificacion_desde_jornadas(
        division=1,
        base_dirs=["competiciones/Primera", "competiciones/Liga"]
    )
    ruta_clasif = season_path("competiciones/Primera/clasificacion.txt")
    guardar_clasificacion_txt(tabla, ruta_clasif)

    # 2. Playout por la Permanencia (13º vs 14º a Partido Único)
    equipo_13 = tabla[12] if len(tabla) >= 13 else None
    equipo_14 = tabla[13] if len(tabla) >= 14 else None
    partido_playout = None
    dir_playout = season_path("competiciones/Primera/Playout")
    if dir_playout.exists():
        ronda_po = parser.parser_ronda.parsear(dir_playout)
        if ronda_po and ronda_po.partidos:
            partido_playout = ronda_po.partidos[0]

    # 3. Jornadas de Liga (30 Jornadas, 15 por vuelta)
    jornadas = obtener_jornadas_division_cacheadas(1, parser)
    ranking = calcular_ranking_competicion(
        ["competiciones/Primera", "competiciones/Liga"],
        division=1
    )

    ticker_proxima = None
    try:
        from core.calendar_service import obtener_ticker_proxima_jornada
        ticker_proxima = obtener_ticker_proxima_jornada(1)
    except Exception as e_tick:
        logger.warning(f"[PRIMERA] Error obteniendo ticker de próxima jornada: {e_tick}")

    return render_template(
        "primera.html",
        ticker_proxima=ticker_proxima,
        equipos=equipos_liga,
        tabla=tabla,
        equipo_13=equipo_13,
        equipo_14=equipo_14,
        partido_playout=partido_playout,
        jornadas=jornadas,
        ranking=ranking
    )


@app.route("/segunda")
def segunda():
    parser = ParserCompeticion(equipos_liga)

    # 1. Clasificación 2ª División (16 equipos)
    tabla = calcular_clasificacion_desde_jornadas(
        division=2,
        base_dirs=["competiciones/Segunda", "competiciones/Liga"]
    )
    ruta_clasif = season_path("competiciones/Segunda/clasificacion.txt")
    guardar_clasificacion_txt(tabla, ruta_clasif)

    # 2. Equipos del Playoff (3º al 8º)
    eq_3 = tabla[2] if len(tabla) >= 3 else None
    eq_4 = tabla[3] if len(tabla) >= 4 else None
    eq_5 = tabla[4] if len(tabla) >= 5 else None
    eq_6 = tabla[5] if len(tabla) >= 6 else None
    eq_7 = tabla[6] if len(tabla) >= 7 else None
    eq_8 = tabla[7] if len(tabla) >= 8 else None

    # 3. Jornadas de Liga (30 Jornadas, 15 por vuelta)
    jornadas = obtener_jornadas_division_cacheadas(2, parser)
    ranking = calcular_ranking_competicion(
        ["competiciones/Segunda", "competiciones/Liga"],
        division=2
    )

    ticker_proxima = None
    try:
        from core.calendar_service import obtener_ticker_proxima_jornada
        ticker_proxima = obtener_ticker_proxima_jornada(2)
    except Exception as e_tick:
        logger.warning(f"[SEGUNDA] Error obteniendo ticker de próxima jornada: {e_tick}")

    return render_template(
        "segunda.html",
        ticker_proxima=ticker_proxima,
        equipos=equipos_liga,
        tabla=tabla,
        eq_3=eq_3,
        eq_4=eq_4,
        eq_5=eq_5,
        eq_6=eq_6,
        eq_7=eq_7,
        eq_8=eq_8,
        jornadas=jornadas,
        ranking=ranking
    )

_RANKING_CACHE = {}


def calcular_ranking_competicion(carpetas_base, division=None):
    carpetas_ignoradas = {"premercado", "postmercado"}
    file_count = 0
    max_mtime_ns = 0

    for base_dir in carpetas_base:
        base_path = season_path(base_dir)
        if not base_path.exists():
            continue
        for f in base_path.rglob("*.txt"):
            if f.parent.name.lower() in carpetas_ignoradas:
                continue
            file_count += 1
            try:
                st = f.stat()
                if st.st_mtime_ns > max_mtime_ns:
                    max_mtime_ns = st.st_mtime_ns
            except OSError:
                pass

    cache_key = (get_active_season_id(), tuple(carpetas_base), division, file_count, max_mtime_ns)
    if cache_key in _RANKING_CACHE:
        return _RANKING_CACHE[cache_key]

    parser = ParserCompeticion(equipos_liga)
    parser_rep = ParserReporte(equipos_liga)
    ranking = RankingService()

    partidos_procesados = set()

    for base_dir in carpetas_base:
        base_path = season_path(base_dir)
        if not base_path.exists():
            continue

        subcarpetas = [
            d for d in sorted(base_path.rglob("*"))
            if d.is_dir() and d.name.lower() not in carpetas_ignoradas
        ]

        for carpeta_ronda in subcarpetas:
            archivos_reporte_usados = set()
            ronda = parser.parser_ronda.parsear(carpeta_ronda)

            for partido in ronda.partidos:
                cod_local = getattr(partido.local, "codigo", "")
                cod_visit = getattr(partido.visitante, "codigo", "")

                if division is not None:
                    if cod_local not in equipos_liga or equipos_liga[cod_local].get("division") != division:
                        continue

                clave_partido = (carpeta_ronda.name.lower(), cod_local, cod_visit, partido.orden)
                if clave_partido in partidos_procesados:
                    continue
                partidos_procesados.add(clave_partido)

                archivo = carpeta_ronda / f"{cod_local}_{cod_visit}.txt"
                if archivo.exists() and archivo.resolve() not in archivos_reporte_usados:
                    reporte = parser_rep.parsear(archivo)
                    ranking.añadir_reporte(reporte, partido)
                    archivos_reporte_usados.add(archivo.resolve())
                else:
                    ranking.añadir_partido(partido)

            # Procesar reportes individuales {local}_{visitante}.txt aunque no estén en el resumen {ronda}.txt
            for archivo in sorted(carpeta_ronda.glob("*_*.txt")):
                if archivo.resolve() in archivos_reporte_usados:
                    continue
                partes = archivo.stem.lower().split("_")
                if len(partes) == 2 and partes[0] in equipos_liga and partes[1] in equipos_liga:
                    cod_local, cod_visit = partes[0], partes[1]
                    if division is not None and equipos_liga[cod_local].get("division") != division:
                        continue
                    clave_rep = (carpeta_ronda.name.lower(), cod_local, cod_visit)
                    if any(k[:3] == clave_rep for k in partidos_procesados):
                        continue
                    partidos_procesados.add((*clave_rep, 0))
                    reporte = parser_rep.parsear(archivo)
                    ranking.añadir_reporte(reporte)
                    archivos_reporte_usados.add(archivo.resolve())

    _RANKING_CACHE[cache_key] = ranking
    return ranking


@app.route("/estadisticas/primera")
@app.route("/estadisticas/primera-division")
def primera_estadisticas():
    ranking = calcular_ranking_competicion(
        ["competiciones/Primera", "competiciones/Liga"],
        division=1
    )

    return render_template(
        "estadisticas_supercopa.html",
        equipos=equipos_liga,
        ranking=ranking,
        titulo="Estadísticas Primera División",
        competicion_nombre="Primera División",
        url_volver="/primera",
        icono="fa-medal",
        color_main="#e11d48",
        color_dark="#881337",
        color_light="#ffe4e6"
    )


@app.route("/estadisticas/segunda")
@app.route("/estadisticas/segunda-division")
def segunda_estadisticas():
    ranking = calcular_ranking_competicion(
        ["competiciones/Segunda", "competiciones/Liga"],
        division=2
    )

    return render_template(
        "estadisticas_supercopa.html",
        equipos=equipos_liga,
        ranking=ranking,
        titulo="Estadísticas Segunda División",
        competicion_nombre="Segunda División",
        url_volver="/segunda",
        icono="fa-bullseye",
        color_main="#0284c7",
        color_dark="#075985",
        color_light="#e0f2fe"
    )

# ===================================================================
#  COMPETICION COPA DEL REY
# ===================================================================
@app.route("/coparey")
def coparey():
    parser = ParserCompeticion(equipos_liga)
    competicion = parser.parsear("competiciones/Rey")
    builder = bracket_builder(competicion)
    bracket = builder.construir()
    ranking = calcular_ranking_competicion(["competiciones/Rey"])

    return render_template(
        "coparey.html",
        equipos=equipos_liga,
        competicion=competicion,
        bracket=bracket,
        ranking=ranking
    )


@app.route("/estadisticas/coparey")
@app.route("/estadisticas/copa-del-rey")
def coparey_estadisticas():
    ranking = calcular_ranking_competicion(["competiciones/Rey"])

    return render_template(
        "estadisticas_supercopa.html",
        equipos=equipos_liga,
        ranking=ranking,
        titulo="Estadísticas Copa del Rey",
        competicion_nombre="Copa del Rey",
        url_volver="/coparey",
        icono="fa-crown",
        color_main="#d97706",
        color_dark="#78350f",
        color_light="#fef3c7"
    )

# ===================================================================
#  COMPETICION COPA REGIONAL
# ===================================================================
@app.route("/regional")
def regional():
    parser = ParserCompeticion(equipos_liga)
    competicion = parser.parsear("competiciones/Regional")
    builder = bracket_builder(competicion)
    bracket = builder.construir()
    ranking = calcular_ranking_competicion(["competiciones/Regional"])

    return render_template(
        "regional.html",
        equipos=equipos_liga,
        competicion=competicion,
        bracket=bracket,
        ranking=ranking
    )


@app.route("/estadisticas/regional")
@app.route("/estadisticas/copa-regional")
def regional_estadisticas():
    ranking = calcular_ranking_competicion(["competiciones/Regional"])

    return render_template(
        "estadisticas_supercopa.html",
        equipos=equipos_liga,
        ranking=ranking,
        titulo="Estadísticas Copa Regional",
        competicion_nombre="Copa Regional",
        url_volver="/regional",
        icono="fa-flag",
        color_main="#ea580c",
        color_dark="#7c2d12",
        color_light="#ffedd5"
    )

# ===================================================================
#  COMPETICION SUPERCOPA
# ===================================================================
@app.route("/supercopa")
def supercopa():

    parser = ParserCompeticion(equipos_liga)
    competicion = parser.parsear("competiciones/Supercopa")
    builder = bracket_builder(competicion)

    bracket = builder.construir()
    ranking = calcular_ranking_competicion(["competiciones/Supercopa"])

    # -------------------------
    # 4. Render
    # -------------------------
    return render_template(
        "supercopa.html",
        equipos=equipos_liga,
        competicion=competicion,
        bracket=bracket,
        ranking=ranking
    )


@app.route("/estadisticas/supercopa")
def supercopa_estadisticas():
    ranking = calcular_ranking_competicion(["competiciones/Supercopa"])

    return render_template(
        "estadisticas_supercopa.html",
        equipos=equipos_liga,
        ranking=ranking,
        titulo="Estadísticas Supercopa",
        competicion_nombre=f"Supercopa {get_site_name()}",
        url_volver="/supercopa",
        icono="fa-medal",
        color_main="#4f46e5",
        color_dark="#312e81",
        color_light="#e0e7ff"
    )
# ===================================================================
#  COMPETICION FEDERACION
# ===================================================================


@app.route("/federacion")
def federacion():
    parser = ParserCompeticion(equipos_liga)

    # 1. Cuadro Eliminatorio (Octavos a Final)
    competicion = parser.parsear(
        "competiciones/Federacion",
        incluir_rondas=["Octavos", "Cuartos", "Semifinales", "Final"]
    )
    builder = bracket_builder(competicion)
    bracket = builder.construir()

    # 2. Fase Previa (Playoffs 9º al 24º)
    carpeta_previa = season_path("competiciones/Federacion/Previa")
    partidos_previa = []
    if carpeta_previa.exists():
        ronda_previa = parser.parser_ronda.parsear(carpeta_previa)
        if ronda_previa and ronda_previa.partidos:
            partidos_previa = ronda_previa.partidos

    # 3. Clasificación Fase Liga (32 equipos de 1ª y 2ª División)
    tabla_liga = calcular_clasificacion_desde_jornadas(
        division=0,
        base_dirs=["competiciones/Federacion"]
    )
    ruta_clasif = season_path("competiciones/Federacion/clasificacion.txt")
    guardar_clasificacion_txt(tabla_liga, ruta_clasif)

    # 4. Jornadas de Liguilla (J1 a J8)
    jornadas_liga = obtener_jornadas_division_cacheadas(0, parser)

    ranking = calcular_ranking_competicion(["competiciones/Federacion"])

    # 5. Render
    return render_template(
        "federacion.html",
        equipos=equipos_liga,
        competicion=competicion,
        bracket=bracket,
        partidos_previa=partidos_previa,
        tabla_liga=tabla_liga,
        jornadas_liga=jornadas_liga,
        ranking=ranking
    )


@app.route("/estadisticas/federacion")
@app.route("/estadisticas/copa-federacion")
def federacion_estadisticas():
    ranking = calcular_ranking_competicion(["competiciones/Federacion"])

    return render_template(
        "estadisticas_supercopa.html",
        equipos=equipos_liga,
        ranking=ranking,
        titulo="Estadísticas Copa Federación",
        competicion_nombre="Copa Federación",
        url_volver="/federacion",
        icono="fa-shield-halved",
        color_main="#0d9488",
        color_dark="#115e59",
        color_light="#ccfbf1"
    )

# ===================================================================
#  REPORTE PARTIDO
# ===================================================================


def _resolver_archivo_reporte(competicion: str, ronda: str, partido: str) -> Path | None:
    raw_partido = str(partido or "").strip()
    slug = raw_partido[:-4] if raw_partido.lower().endswith(".txt") else raw_partido
    if not slug or "/" in slug or "\\" in slug or ".." in slug or "\x00" in slug or ":" in slug:
        return None

    base = season_path("competiciones")
    if not base.exists():
        return None
    base_resolved = base.resolve()

    # 1. Ruta directa solicitada (estrictamente contenida dentro de competiciones/)
    directo = safe_resolve_under(base, competicion, ronda, f"{slug}.txt")
    if directo and directo.is_file():
        return directo

    # 2. Variaciones de carpeta de competición manteniendo la ronda
    carpetas_comp = [
        competicion,
        competicion.capitalize(),
        "Primera",
        "Segunda",
        "Liga",
        "Federacion",
        "Rey",
        "Regional",
        "Supercopa",
    ]
    for carp in carpetas_comp:
        cand = safe_resolve_under(base, carp, ronda, f"{slug}.txt")
        if cand and cand.is_file():
            return cand

    # 3. Búsqueda global insensible a mayúsculas/minúsculas dentro de competiciones/
    slug_low = f"{slug.lower()}.txt"
    ronda_low = str(ronda or "").lower()
    comp_low = str(competicion or "").lower()
    coincidencias = []
    for p in base.rglob("*.txt"):
        if p.is_file() and p.name.lower() == slug_low and p.resolve().is_relative_to(base_resolved):
            coincidencias.append(p)

    if coincidencias:
        # Priorizar coincidencia que comparta ronda o competición
        for p in coincidencias:
            partes_low = [x.lower() for x in p.parts]
            if ronda_low in partes_low and comp_low in partes_low:
                return p
        for p in coincidencias:
            partes_low = [x.lower() for x in p.parts]
            if ronda_low in partes_low:
                return p
        return coincidencias[0]

    return None


def _calcular_curva_momentum(reporte, cod_loc: str, cod_vis: str, pos_l: int = 50, pos_v: int = 50) -> dict:
    """
    Reconstruye la curva de momentum ofensivo y dominio territorial minuto a minuto (Fase 2)
    ponderando goles, paradas, disparos, ocasiones, córners, expulsiones y sesgo de posesión.
    """
    cod_l = (cod_loc or "").lower().strip()
    cod_v = (cod_vis or "").lower().strip()

    max_ev_min = max((ev.minuto for ev in reporte.eventos), default=90)
    max_min = max(90, max_ev_min)

    pos_bias = (pos_l - 50) / 25.0

    threat_loc = [0.0] * (max_min + 1)
    threat_vis = [0.0] * (max_min + 1)
    marker_events = []

    reds_l = [m.minuto for m in reporte.eventos if m.tipo == "roja" and m.equipo and (m.equipo.codigo or "").lower() == cod_l]
    reds_v = [m.minuto for m in reporte.eventos if m.tipo == "roja" and m.equipo and (m.equipo.codigo or "").lower() == cod_v]

    for ev in reporte.eventos:
        m = min(ev.minuto, max_min)
        eq_code = (ev.equipo.codigo or "").lower() if ev.equipo else ""
        is_loc = (eq_code == cod_l)
        is_vis = (eq_code == cod_v)
        desc = (ev.descripcion or "").lower()
        tipo = ev.tipo

        jug = ev.jugador or ""
        if not jug and ev.descripcion:
            partes = ev.descripcion.split()
            if len(partes) >= 2:
                jug = partes[1].replace("_", " ")

        pts = 0.0
        if tipo in ("gol", "autogol"):
            pts = 10.0
            marker_events.append({
                "minuto": m,
                "tipo": "gol",
                "icono": "⚽",
                "equipo": "local" if is_loc else "visitante",
                "etiqueta": f"Gol de {jug} ({m}')"
            })
        elif tipo == "parada":
            pts = 6.0
            marker_events.append({
                "minuto": m,
                "tipo": "parada",
                "icono": "🧤",
                "equipo": "local" if is_loc else "visitante",
                "etiqueta": f"Ocasión de {jug} ({m}')"
            })
        elif tipo == "corner":
            pts = 3.0
        elif tipo == "roja":
            marker_events.append({
                "minuto": m,
                "tipo": "roja",
                "icono": "🟥",
                "equipo": "local" if is_loc else "visitante",
                "etiqueta": f"Expulsión: {jug} ({m}')"
            })
        elif tipo == "jugada":
            if any(w in desc for w in ["dispara", "remata", "poste", "larguero", "tiro", "mano a mano", "peligro"]):
                pts = 4.5
            elif any(w in desc for w in ["encara", "centro", "pase", "recupera"]):
                pts = 2.5
            else:
                pts = 2.0

        if is_loc:
            threat_loc[m] += pts
        elif is_vis:
            threat_vis[m] += pts

    smoothed_loc = [0.0] * (max_min + 1)
    smoothed_vis = [0.0] * (max_min + 1)
    net_momentum = [0.0] * (max_min + 1)
    kernel = [0.15, 0.35, 1.0, 0.65, 0.30]

    for m in range(1, max_min + 1):
        val_l = 0.0
        val_v = 0.0
        total_w = 0.0
        for offset, w in zip([-2, -1, 0, 1, 2], kernel):
            km = m + offset
            if 1 <= km <= max_min:
                val_l += threat_loc[km] * w
                val_v += threat_vis[km] * w
                total_w += w

        red_l_active = sum(1 for r in reds_l if r <= m)
        red_v_active = sum(1 for r in reds_v if r <= m)
        red_tilt = (red_v_active - red_l_active) * 2.5

        s_l = round((val_l / total_w) + max(0.0, pos_bias) + max(0.0, red_tilt), 2)
        s_v = round((val_v / total_w) + max(0.0, -pos_bias) + max(0.0, -red_tilt), 2)
        smoothed_loc[m] = s_l
        smoothed_vis[m] = s_v
        net_momentum[m] = round(s_l - s_v, 2)

    loc_dom_mins = sum(1 for m in range(1, max_min + 1) if net_momentum[m] >= 1.2)
    vis_dom_mins = sum(1 for m in range(1, max_min + 1) if net_momentum[m] <= -1.2)
    neutral_mins = max_min - loc_dom_mins - vis_dom_mins

    loc_dom_pct = round((loc_dom_mins / max_min) * 100)
    vis_dom_pct = round((vis_dom_mins / max_min) * 100)
    neutral_pct = max(0, 100 - loc_dom_pct - vis_dom_pct)

    max_l_val = max(smoothed_loc[1:]) if len(smoothed_loc) > 1 else 0.0
    max_l_min = (smoothed_loc[1:].index(max_l_val) + 1) if max_l_val > 0 else 45

    max_v_val = max(smoothed_vis[1:]) if len(smoothed_vis) > 1 else 0.0
    max_v_min = (smoothed_vis[1:].index(max_v_val) + 1) if max_v_val > 0 else 45

    return {
        "max_minuto": max_min,
        "minutos": list(range(1, max_min + 1)),
        "local_serie": [round(x, 2) for x in smoothed_loc[1:]],
        "visitante_serie": [round(x, 2) for x in smoothed_vis[1:]],
        "net_momentum": [round(x, 2) for x in net_momentum[1:]],
        "dominio_local_pct": loc_dom_pct,
        "dominio_visitante_pct": vis_dom_pct,
        "neutral_pct": neutral_pct,
        "dominio_local_minutos": loc_dom_mins,
        "dominio_visitante_minutos": vis_dom_mins,
        "neutral_minutos": neutral_mins,
        "pico_local": {
            "minuto": max_l_min,
            "valor": round(max_l_val, 1),
            "descripcion": f"Min {max_l_min}' ({round(max_l_val, 1)} pts)"
        },
        "pico_visitante": {
            "minuto": max_v_min,
            "valor": round(max_v_val, 1),
            "descripcion": f"Min {max_v_min}' ({round(max_v_val, 1)} pts)"
        },
        "eventos_clave": marker_events
    }


def _calcular_radar_tactico(reporte, cod_l: str, cod_v: str) -> dict:
    """
    Calcula los 6 índices tácticos multidimensionales (0-100) y el veredicto del duelo
    para la comparativa cara a cara y el radar hexagonal (Fase 4).
    """
    cod_local = (cod_l or "").lower().strip()
    cod_vis = (cod_v or "").lower().strip()

    el = reporte.estadisticas.local
    ev = reporte.estadisticas.visitante
    gl = int(reporte.estadisticas.goles_local)
    gv = int(reporte.estadisticas.goles_visitante)

    paradas_l = sum(j.paradas for j in reporte.jugadores if j.equipo and (j.equipo.codigo or "").lower() == cod_local)
    paradas_v = sum(j.paradas for j in reporte.jugadores if j.equipo and (j.equipo.codigo or "").lower() == cod_vis)

    def calc_indices(e, goles_f, goles_c, paradas):
        pos = e.posesion or 50
        pases = e.pases_clave
        dim_pos = round(min(98.0, max(25.0, 30.0 + (pos - 50) * 1.3 + pases * 4.2)))

        ocas = e.ocasiones
        puer = e.puerta
        dim_peg = round(min(98.0, max(25.0, 25.0 + ocas * 2.8 + puer * 4.5 + goles_f * 10.0)))

        clean_bonus = 24.0 if goles_c == 0 else max(0.0, 20.0 - goles_c * 6.0)
        dim_def = round(min(98.0, max(25.0, 20.0 + e.entradas * 5.0 + paradas * 5.5 + clean_bonus)))

        dim_int = round(min(98.0, max(25.0, 25.0 + e.entradas * 4.0 + e.faltas * 2.0 + e.amarillas * 3.5 + e.rojas * 6.0)))
        dim_bp = round(min(98.0, max(25.0, 35.0 + e.corners * 9.0)))

        conv = goles_f / max(1, puer)
        saves_ratio = paradas / max(1, paradas + goles_c)
        dim_efe = round(min(98.0, max(25.0, 25.0 + conv * 42.0 + saves_ratio * 33.0)))

        return {
            "posesion": dim_pos,
            "pegada": dim_peg,
            "solidez": dim_def,
            "intensidad": dim_int,
            "balon_parado": dim_bp,
            "efectividad": dim_efe,
            "media_global": round((dim_pos + dim_peg + dim_def + dim_int + dim_bp + dim_efe) / 6.0, 1)
        }

    radar_l = calc_indices(el, gl, gv, paradas_l)
    radar_v = calc_indices(ev, gv, gl, paradas_v)

    labels_map = {
        "posesion": "Posesión y Control",
        "pegada": "Pegada Ofensiva",
        "solidez": "Solidez Defensiva",
        "intensidad": "Intensidad y Fricción",
        "balon_parado": "Balón Parado",
        "efectividad": "Efectividad en Áreas"
    }

    ventajas_l = []
    ventajas_v = []
    for k, lab in labels_map.items():
        diff = radar_l[k] - radar_v[k]
        if diff >= 6:
            ventajas_l.append(lab)
        elif diff <= -6:
            ventajas_v.append(lab)

    nom_l = reporte.cabecera.local.nombre if reporte.cabecera.local else "Local"
    nom_v = reporte.cabecera.visitante.nombre if reporte.cabecera.visitante else "Visitante"

    if ventajas_l and ventajas_v:
        veredicto = f"{nom_l} impuso su superioridad en {', '.join(ventajas_l[:2])}, mientras que {nom_v} respondió con mayor impacto en {', '.join(ventajas_v[:2])}."
    elif ventajas_l:
        veredicto = f"{nom_l} dominó el planteamiento táctico haciéndose fuerte en {', '.join(ventajas_l[:3])}."
    elif ventajas_v:
        veredicto = f"{nom_v} impuso sus condiciones sobre el verde dominando en {', '.join(ventajas_v[:3])}."
    else:
        veredicto = "Máxima igualdad táctica sobre el césped: un pulso donde ningún bando logró desequilibrar los duelos colectivos."

    return {
        "local": radar_l,
        "visitante": radar_v,
        "dimensiones": [
            {"id": "posesion", "label": "Posesión & Control", "val_l": radar_l["posesion"], "val_v": radar_v["posesion"]},
            {"id": "pegada", "label": "Pegada Ofensiva", "val_l": radar_l["pegada"], "val_v": radar_v["pegada"]},
            {"id": "solidez", "label": "Solidez Defensiva", "val_l": radar_l["solidez"], "val_v": radar_v["solidez"]},
            {"id": "intensidad", "label": "Intensidad & Lucha", "val_l": radar_l["intensidad"], "val_v": radar_v["intensidad"]},
            {"id": "balon_parado", "label": "Balón Parado", "val_l": radar_l["balon_parado"], "val_v": radar_v["balon_parado"]},
            {"id": "efectividad", "label": "Efectividad Áreas", "val_l": radar_l["efectividad"], "val_v": radar_v["efectividad"]},
        ],
        "veredicto": veredicto
    }


def _extraer_sustituciones_partido(reporte, cod_loc, cod_vis, nom_loc, nom_vis):


    """Extrae las sustituciones con minuto, jugador saliente, entrante y demarcación."""


    cambios_res = []


    stopwords = {"para", "de", "el", "la", "los", "las", "un", "una", "en"}
    for ev in reporte.eventos:


        if ev.tipo != "cambio":


            continue


        m = ev.minuto or 1


        desc = ev.descripcion


        lineas = ev.lineas or []


        txt_total = " ".join([desc] + lineas)
        # Determinar lado


        desc_low = desc.lower()


        lado = "local"


        if cod_vis in desc_low or nom_vis.lower() in desc_low:


            lado = "visitante"


        elif cod_loc in desc_low or nom_loc.lower() in desc_low:


            lado = "local"
        entra = None


        sale = None


        pos = "MF"
        # Patrón 1: "Max_Aarons substituye a J_Miranda para jugará de DF"


        m1 = re.search(r"([A-Za-z0-9_]+)\s+substituye\s+a\s+([A-Za-z0-9_]+)(?:\s+para\s+jugar[áa]\s+de\s+([A-Za-z]+))?", txt_total, re.IGNORECASE)


        if m1:


            entra = m1.group(1).replace("_", " ").strip()


            sale = m1.group(2).replace("_", " ").strip()


            if m1.group(3):


                pos = m1.group(3).upper()
        # Patrón 2: "Juan_Cruz entra en el campo en lugar de Y_Asprilla para jugará de AM"


        if not entra:


            m2 = re.search(r"([A-Za-z0-9_]+)\s+entra(?:\s+en\s+el\s+campo)?\s+en\s+lugar\s+de\s+([A-Za-z0-9_]+)(?:\s+para\s+jugar[áa]\s+de\s+([A-Za-z]+))?", txt_total, re.IGNORECASE)


            if m2:


                entra = m2.group(1).replace("_", " ").strip()


                sale = m2.group(2).replace("_", " ").strip()


                if m2.group(3):


                    pos = m2.group(3).upper()
        # Patrón 3: "llama a Joan_Jordan" ... "V_De_Beek va a ser sustituido" ... "jugará de MF"


        if not entra:


            m_entra = re.search(r"llama\s+a\s+([A-Za-z0-9_]+)", txt_total, re.IGNORECASE)


            m_sale = re.search(r"([A-Za-z0-9_]+)\s+va\s+a\s+ser\s+sustituido", txt_total, re.IGNORECASE)


            m_pos = re.search(r"jugar[áa]\s+de\s+([A-Za-z]+)", txt_total, re.IGNORECASE)


            if m_entra and m_sale:


                entra = m_entra.group(1).replace("_", " ").strip()


                sale = m_sale.group(1).replace("_", " ").strip()


                if m_pos:


                    pos = m_pos.group(1).upper()
        if entra and sale:


            cambios_res.append({


                "id": f"sub_{m}_{lado}_{len(cambios_res)}",


                "minuto": m,


                "lado": lado,


                "equipo_nombre": nom_loc if lado == "local" else nom_vis,


                "equipo_codigo": cod_loc if lado == "local" else cod_vis,


                "entra": entra,


                "sale": sale,


                "posicion": pos,


                "texto_original": desc,


            })
    cambios_res.sort(key=lambda x: x["minuto"])


    return cambios_res


def _construir_datos_tacticos(reporte, equipos_dict, calificaciones_map=None, competicion_slug=None, ronda_slug=None, current_match_file=None):
    # Fase 5: Caché in-memory indexada por (ruta, mtime)
    if current_match_file:
        try:
            from core.report_cache_service import ReportCacheService
            _cached_data = ReportCacheService.get(current_match_file)
            if _cached_data is not None:
                return _cached_data
        except Exception:
            pass
    loc = reporte.cabecera.local

    nom_loc = loc.nombre if loc else 'Local'
    vis = reporte.cabecera.visitante

    nom_vis = vis.nombre if vis else 'Visitante'
    cod_loc = loc.codigo.lower() if loc and loc.codigo else ""
    cod_vis = vis.codigo.lower() if vis and vis.codigo else ""

    color_local = equipos_dict.get(cod_loc, {}).get("color", "#e11d48")
    color_visitante = equipos_dict.get(cod_vis, {}).get("color", "#2563eb")
    if color_local.lower() == color_visitante.lower():
        color_visitante = "#0284c7"

    # Separar estadísticas individuales por equipo
    jugadores_local = []
    jugadores_visitante = []
    stats_por_nombre = {}

    for j in reporte.jugadores:
        stats_por_nombre[j.nombre.lower()] = j
        clave_j = j.nombre.lower()
        calif_j = None
        if calificaciones_map:
            calif_j = calificaciones_map.get(clave_j) or calificaciones_map.get(j.nombre.replace("_", " ").lower())
        j.nota = calif_j.get("nota", "-") if calif_j else "-"
        j.nota_num = calif_j.get("nota_num", 0.0) if calif_j else 0.0
        j.picas = calif_j.get("picas", 0) if calif_j else 0
        j.picas_display = calif_j.get("picas_display", "") if calif_j else ""
        j.juicio = calif_j.get("juicio", "") if calif_j else ""
        j.grade_class = calif_j.get("grade_class", "grade-sc") if calif_j else "grade-sc"

        if j.equipo and j.equipo.codigo:
            if j.equipo.codigo.lower() == cod_loc:
                jugadores_local.append(j)
            elif j.equipo.codigo.lower() == cod_vis:
                jugadores_visitante.append(j)

    # Fallback si algún reporte no asoció equipo en EstadisticasJugador
    if not jugadores_local and not jugadores_visitante and reporte.jugadores:
        mitad = len(reporte.jugadores) // 2
        jugadores_local = reporte.jugadores[:mitad]
        jugadores_visitante = reporte.jugadores[mitad:]

    max_min = max((j.minutos for j in reporte.jugadores), default=90) or 90

    def _extraer_nombres_acta(lista_items):
        res = {}
        for it in lista_items:
            nom = it.split("(")[0].strip().lower()
            if nom:
                # Contar ocurrencias (ej. "L_Suarez (12, 44)" -> 2)
                if "(" in it and ")" in it:
                    interior = it.split("(", 1)[1].rsplit(")", 1)[0]
                    res[nom] = res.get(nom, 0) + len([x for x in interior.split(",") if x.strip()])
                else:
                    res[nom] = res.get(nom, 0) + 1
        return res

    goles_acta_loc = _extraer_nombres_acta(reporte.detalles_local.goleadores)
    goles_acta_vis = _extraer_nombres_acta(reporte.detalles_visitante.goleadores)
    rojas_acta_loc = _extraer_nombres_acta(reporte.detalles_local.expulsados)
    rojas_acta_vis = _extraer_nombres_acta(reporte.detalles_visitante.expulsados)
    amar_acta_loc = _extraer_nombres_acta(reporte.detalles_local.amonestados)
    amar_acta_vis = _extraer_nombres_acta(reporte.detalles_visitante.amonestados)
    les_acta_loc = _extraer_nombres_acta(reporte.detalles_local.lesionados)
    les_acta_vis = _extraer_nombres_acta(reporte.detalles_visitante.lesionados)

    mvp_loc = (reporte.detalles_local.mejor_jugador or "").strip().lower()
    mvp_vis = (reporte.detalles_visitante.mejor_jugador or "").strip().lower()

    def _enriquecer_lista(lista_jug, es_local: bool, es_banquillo: bool = False):
        goles_map = goles_acta_loc if es_local else goles_acta_vis
        rojas_map = rojas_acta_loc if es_local else rojas_acta_vis
        amar_map = amar_acta_loc if es_local else amar_acta_vis
        les_map = les_acta_loc if es_local else les_acta_vis
        mvp_nom = mvp_loc if es_local else mvp_vis
        es_mvp_absoluto = reporte.detalles_local.es_mvp_partido if es_local else reporte.detalles_visitante.es_mvp_partido

        salida = []
        for idx, jt in enumerate(lista_jug):
            clave = jt.nombre.lower()
            st = stats_por_nombre.get(clave)
            goles = st.goles if st else goles_map.get(clave, 0)
            asist = st.asistencias if st else 0
            amar = st.amarillas if st else amar_map.get(clave, 0)
            rojas = st.rojas if st else rojas_map.get(clave, 0)
            lesion = clave in les_map
            minutos = st.minutos if st else (0 if es_banquillo else max_min)

            if es_banquillo:
                cambio = minutos > 0
            else:
                cambio = (0 < minutos < max_min) and rojas == 0

            calif = None
            if calificaciones_map:
                calif = calificaciones_map.get(clave) or calificaciones_map.get(jt.nombre.replace("_", " ").lower())
            nota = calif.get("nota", "-") if calif else "-"
            nota_num = calif.get("nota_num", 0.0) if calif else 0.0
            picas = calif.get("picas", 0) if calif else 0
            picas_display = calif.get("picas_display", "") if calif else ""
            juicio = calif.get("juicio", "") if calif else ""
            grade_class = calif.get("grade_class", "grade-sc") if calif else "grade-sc"

            partes_nom = jt.nombre.replace("_", " ").split()
            if len(partes_nom) >= 2 and len(partes_nom[0]) <= 2:
                nombre_corto = f"{partes_nom[0]}. {' '.join(partes_nom[1:])}"
            else:
                nombre_corto = jt.nombre.replace("_", " ")

            salida.append({
                "nombre": jt.nombre,
                "nombre_limpio": jt.nombre.replace("_", " "),
                "nombre_corto": nombre_corto,
                "posicion": jt.posicion or ("SUB" if es_banquillo else "MF"),
                "es_capitan": (idx == 0 and not es_banquillo),
                "goles": goles,
                "asistencias": asist,
                "amarillas": amar,
                "rojas": rojas,
                "lesionado": lesion,
                "cambio": cambio,
                "minutos": minutos,
                "es_mejor_equipo": (clave == mvp_nom),
                "es_mvp_partido": (clave == mvp_nom and es_mvp_absoluto),
                "nota": nota,
                "nota_num": nota_num,
                "picas": picas,
                "picas_display": picas_display,
                "juicio": juicio,
                "grade_class": grade_class,


                "tiros": st.tiros if st and hasattr(st, "tiros") else 0,


                "paradas": st.paradas if st and hasattr(st, "paradas") else 0,


                "pases_clave": st.pases_clave if st and hasattr(st, "pases_clave") else 0,


                "entradas": getattr(st, "entradas_ganadas", getattr(st, "entradas", 0)) if st else 0,


                "st_stat": getattr(st, "st", getattr(jt, "st", 0)) if st else getattr(jt, "st", 0),


                "tk_stat": getattr(st, "tk", getattr(jt, "tk", 0)) if st else getattr(jt, "tk", 0),


                "ps_stat": getattr(st, "ps", getattr(jt, "ps", 0)) if st else getattr(jt, "ps", 0),


                "sh_stat": getattr(st, "sh", getattr(jt, "sh", 0)) if st else getattr(jt, "sh", 0),


                "ag_stat": getattr(st, "ag", getattr(jt, "ag", 0)) if st else getattr(jt, "ag", 0),


                "kab": getattr(st, "kab", 0) if st else 0,


                "tab": getattr(st, "tab", 0) if st else 0,


                "pab": getattr(st, "pab", 0) if st else 0,


                "sab": getattr(st, "sab", 0) if st else 0,


                "es_titular": not es_banquillo,


                "equipo_nombre": nom_loc if es_local else nom_vis,


                "equipo_codigo": cod_loc if es_local else cod_vis,
            })
        return salida

    once_local_enriq = _enriquecer_lista(reporte.cabecera.once_local, es_local=True, es_banquillo=False)
    banquillo_local_enriq = _enriquecer_lista(reporte.cabecera.banquillo_local, es_local=True, es_banquillo=True)
    once_visitante_enriq = _enriquecer_lista(reporte.cabecera.once_visitante, es_local=False, es_banquillo=False)
    banquillo_visitante_enriq = _enriquecer_lista(reporte.cabecera.banquillo_visitante, es_local=False, es_banquillo=True)

    orden_pos = ["GK", "DF", "DM", "MF", "AM", "FW"]

    def _agrupar_por_lineas(once_enriq):
        grupos = {p: [] for p in orden_pos}
        otros = []
        for j in once_enriq:
            pos = j["posicion"].upper()
            if pos in grupos:
                grupos[pos].append(j)
            else:
                otros.append(j)
        if otros:
            grupos["MF"].extend(otros)
        lineas = [grupos[p] for p in orden_pos if grupos[p]]
        return lineas

    lineas_campo_local = _agrupar_por_lineas(once_local_enriq)
    lineas_campo_visitante = _agrupar_por_lineas(once_visitante_enriq)

    # Marcador al descanso si existe evento de descanso
    marcador_descanso = ""
    for ev in reporte.eventos:
        if ev.tipo == "descanso":
            m_ht = re.search(r"(\d+\s*-\s*\d+)", ev.descripcion)
            if m_ht:
                marcador_descanso = m_ht.group(1).replace(" ", "")
            break

    def _extraer_cronologia_acta(lista_items):
        eventos_crono = []
        for it in (lista_items or []):
            nom = it.split("(")[0].strip()
            if not nom:
                continue
            if "(" in it and ")" in it:
                interior = it.split("(", 1)[1].rsplit(")", 1)[0]
                for tok in interior.split(","):
                    m_min = re.match(r"^(\d+)(?:\s*(pen|og))?", tok.strip(), re.IGNORECASE)
                    if m_min:
                        minuto = int(m_min.group(1))
                        mod = (m_min.group(2) or "").lower()
                        suf = f" {mod}" if mod else ""
                        eventos_crono.append({
                            "minuto": minuto,
                            "jugador": nom.replace("_", " "),
                            "clave": nom.lower(),
                            "mod": mod,
                            "etiqueta": f"{nom.replace('_', ' ')} ({minuto}'{suf})"
                        })
        eventos_crono.sort(key=lambda x: x["minuto"])
        return eventos_crono

    goles_crono_loc = _extraer_cronologia_acta(reporte.detalles_local.goleadores)
    goles_crono_vis = _extraer_cronologia_acta(reporte.detalles_visitante.goleadores)

    # Fallback a eventos narrados si el acta inferior no listó minutos de goleadores
    if not goles_crono_loc and not goles_crono_vis:
        for ev in reporte.eventos:
            if ev.tipo in ("gol", "autogol") and ev.equipo and ev.equipo.codigo:
                item_ev = {
                    "minuto": ev.minuto or 1,
                    "jugador": (ev.jugador or "Gol").replace("_", " "),
                    "clave": (ev.jugador or "").lower(),
                    "mod": "og" if ev.tipo == "autogol" else "",
                    "etiqueta": f"{(ev.jugador or 'Gol').replace('_', ' ')} ({ev.minuto}')"
                }
                if ev.equipo.codigo.lower() == cod_loc:
                    goles_crono_loc.append(item_ev)
                elif ev.equipo.codigo.lower() == cod_vis:
                    goles_crono_vis.append(item_ev)

    max_ev_min = max((ev.minuto for ev in reporte.eventos), default=90)
    max_min_partido = max(90, max_min, max_ev_min)

    live_match_data = {
        "cod_local": cod_loc,
        "cod_visitante": cod_vis,
        "nombre_local": loc.nombre if loc else "Local",
        "nombre_visitante": vis.nombre if vis else "Visitante",
        "final_local": reporte.estadisticas.goles_local,
        "final_visitante": reporte.estadisticas.goles_visitante,
        "indebida_texto": reporte.estadisticas.indebida_texto or "",
        "max_minuto": max_min_partido,
        "goles_local": goles_crono_loc,
        "goles_visitante": goles_crono_vis,
        "rojas_local": _extraer_cronologia_acta(reporte.detalles_local.expulsados),
        "rojas_visitante": _extraer_cronologia_acta(reporte.detalles_visitante.expulsados),
        "amarillas_local": _extraer_cronologia_acta(reporte.detalles_local.amonestados),
        "amarillas_visitante": _extraer_cronologia_acta(reporte.detalles_visitante.amonestados),
        "lesiones_local": _extraer_cronologia_acta(reporte.detalles_local.lesionados),
        "lesiones_visitante": _extraer_cronologia_acta(reporte.detalles_visitante.lesionados),
    }

    # Calcular curva de momentum y peligro ofensivo (Fase 2)
    pos_l_val = reporte.estadisticas.local.posesion or 50
    pos_v_val = reporte.estadisticas.visitante.posesion or 50
    momentum_data = _calcular_curva_momentum(reporte, cod_loc, cod_vis, pos_l_val, pos_v_val)
    live_match_data["momentum_data"] = momentum_data

    # Comparativa táctica avanzada y radar hexagonal (Fase 4)
    radar_tactico = _calcular_radar_tactico(reporte, cod_loc, cod_vis)
    live_match_data["radar_tactico"] = radar_tactico
    # Modelo xG & Mapa de Tiros (Fase 1)
    xg_data = None
    try:
        from core.xg_service import generar_datos_xg_partido
        xg_data = generar_datos_xg_partido(reporte, equipos_dict)
    except Exception as e:
        print(f"[REPORTE] Error calculando xG de partido: {e}")
    live_match_data["xg_data"] = xg_data
    # Sustituciones y flujo táctico (Fase 2)


    sustituciones = _extraer_sustituciones_partido(reporte, cod_loc, cod_vis, nom_loc, nom_vis)


    live_match_data["sustituciones"] = sustituciones

    # Impacto en la Clasificación & Historial Cara a Cara (Fase 3)
    impacto_clasificacion = None
    historial_h2h = None
    try:
        from core.standings_h2h_service import obtener_impacto_clasificacion, obtener_historial_h2h
        gl = reporte.estadisticas.goles_local if reporte.estadisticas else 0
        gv = reporte.estadisticas.goles_visitante if reporte.estadisticas else 0
        impacto_clasificacion = obtener_impacto_clasificacion(
            competicion_slug=competicion_slug or "",
            ronda_slug=ronda_slug or "",
            cod_loc=cod_loc,
            cod_vis=cod_vis,
            goles_l=gl,
            goles_v=gv,
            equipos_liga=equipos_dict
        )
        historial_h2h = obtener_historial_h2h(
            cod_loc=cod_loc,
            cod_vis=cod_vis,
            nom_loc=nom_loc,
            nom_vis=nom_vis,
            current_match_file=current_match_file,
            equipos_liga=equipos_dict
        )
    except Exception as e:
        print(f"[REPORTE] Error calculando impacto tabla o H2H: {e}")

    live_match_data["impacto_clasificacion"] = impacto_clasificacion
    live_match_data["historial_h2h"] = historial_h2h

    salida_tacticos = {
        "color_local": color_local,
        "color_visitante": color_visitante,
        "once_local_enriq": once_local_enriq,
        "banquillo_local_enriq": banquillo_local_enriq,
        "once_visitante_enriq": once_visitante_enriq,
        "banquillo_visitante_enriq": banquillo_visitante_enriq,
        "lineas_campo_local": lineas_campo_local,
        "lineas_campo_visitante": lineas_campo_visitante,
        "jugadores_local": jugadores_local,
        "jugadores_visitante": jugadores_visitante,
        "marcador_descanso": marcador_descanso,
        "live_match_data": live_match_data,
        "momentum_data": momentum_data,
        "radar_tactico": radar_tactico,
        "xg_data": xg_data,


        "sustituciones": sustituciones,
        "impacto_clasificacion": impacto_clasificacion,
        "historial_h2h": historial_h2h,
    }
    if current_match_file:
        try:
            from core.report_cache_service import ReportCacheService
            ReportCacheService.put(current_match_file, salida_tacticos)
        except Exception:
            pass
    return salida_tacticos


@app.route("/reporte/<competicion>/<path:ronda>/<partido>")
def reporte_partido(competicion, ronda, partido):
    archivo = _resolver_archivo_reporte(competicion, ronda, partido)
    if not archivo or not archivo.exists():
        abort(404)

    # ------------------------------------------------------------------
    # FASE 5: Visualización directa y descarga de acta en crudo (.txt)
    # ------------------------------------------------------------------
    if request.args.get("raw") == "1":
        try:
            contenido = archivo.read_text(encoding="utf-8", errors="replace")
        except Exception:
            contenido = archivo.read_text(encoding="latin-1", errors="replace")
        return Response(contenido, mimetype="text/plain; charset=utf-8")

    if request.args.get("download") == "1":
        return send_file(
            archivo,
            as_attachment=True,
            download_name=archivo.name,
            mimetype="text/plain; charset=utf-8"
        )

    parser = ParserReporte(equipos_liga)
    reporte = parser.parsear(archivo)

    def _calc_pct(val_loc, val_vis):
        tot = val_loc + val_vis
        if tot <= 0:
            return 50, 50
        p_loc = round((val_loc / tot) * 100)
        return p_loc, 100 - p_loc

    est_l = reporte.estadisticas.local
    est_v = reporte.estadisticas.visitante

    porcentaje_ocasiones_local, porcentaje_ocasiones_visitante = _calc_pct(est_l.ocasiones, est_v.ocasiones)
    porcentaje_disparos_local, porcentaje_disparos_visitante = _calc_pct(est_l.puerta, est_v.puerta)
    porcentaje_corners_local, porcentaje_corners_visitante = _calc_pct(est_l.corners, est_v.corners)
    porcentaje_faltas_local, porcentaje_faltas_visitante = _calc_pct(est_l.faltas, est_v.faltas)

    metricas_partido = [
        {"label": "Posesión del Balón", "loc": f"{est_l.posesion}%", "vis": f"{est_v.posesion}%", "pct_loc": est_l.posesion or 50, "pct_vis": est_v.posesion or 50, "icon": "fa-solid fa-chart-pie"},
        {"label": "Ocasiones de Gol", "loc": est_l.ocasiones, "vis": est_v.ocasiones, "pct_loc": porcentaje_ocasiones_local, "pct_vis": porcentaje_ocasiones_visitante, "icon": "fa-solid fa-fire"},
        {"label": "Disparos a Puerta", "loc": est_l.puerta, "vis": est_v.puerta, "pct_loc": porcentaje_disparos_local, "pct_vis": porcentaje_disparos_visitante, "icon": "fa-solid fa-bullseye"},
        {"label": "Disparos Desviados", "loc": est_l.disparos, "vis": est_v.disparos, "pct_loc": _calc_pct(est_l.disparos, est_v.disparos)[0], "pct_vis": _calc_pct(est_l.disparos, est_v.disparos)[1], "icon": "fa-solid fa-arrows-split-up-and-left"},
        {"label": "Pases Clave", "loc": est_l.pases_clave, "vis": est_v.pases_clave, "pct_loc": _calc_pct(est_l.pases_clave, est_v.pases_clave)[0], "pct_vis": _calc_pct(est_l.pases_clave, est_v.pases_clave)[1], "icon": "fa-solid fa-wand-magic-sparkles"},
        {"label": "Saques de Esquina (Córners)", "loc": est_l.corners, "vis": est_v.corners, "pct_loc": porcentaje_corners_local, "pct_vis": porcentaje_corners_visitante, "icon": "fa-solid fa-flag"},
        {"label": "Entradas Ganadas", "loc": est_l.entradas, "vis": est_v.entradas, "pct_loc": _calc_pct(est_l.entradas, est_v.entradas)[0], "pct_vis": _calc_pct(est_l.entradas, est_v.entradas)[1], "icon": "fa-solid fa-shield-halved"},
        {"label": "Faltas Cometidas", "loc": est_l.faltas, "vis": est_v.faltas, "pct_loc": porcentaje_faltas_local, "pct_vis": porcentaje_faltas_visitante, "icon": "fa-solid fa-whistle"},
        {"label": "Tarjetas Amarillas", "loc": est_l.amarillas, "vis": est_v.amarillas, "pct_loc": _calc_pct(est_l.amarillas, est_v.amarillas)[0], "pct_vis": _calc_pct(est_l.amarillas, est_v.amarillas)[1], "icon": "fa-solid fa-square"},
        {"label": "Tarjetas Rojas", "loc": est_l.rojas, "vis": est_v.rojas, "pct_loc": _calc_pct(est_l.rojas, est_v.rojas)[0], "pct_vis": _calc_pct(est_l.rojas, est_v.rojas)[1], "icon": "fa-solid fa-square"},
        {"label": "Cambios Realizados", "loc": est_l.cambios, "vis": est_v.cambios, "pct_loc": _calc_pct(est_l.cambios, est_v.cambios)[0], "pct_vis": _calc_pct(est_l.cambios, est_v.cambios)[1], "icon": "fa-solid fa-right-left"},
    ]

    # Crónica Periodística Oficial y Calificaciones (Fase 1)
    cronica_data = None
    calificaciones_map = {}
    try:
        from core.press_service import generar_cronica_partido
        cronica_data = generar_cronica_partido(archivo, competicion, ronda)
        if cronica_data and "calificaciones" in cronica_data:
            loc_califs = cronica_data["calificaciones"].get("local", {}).get("jugadores", [])
            vis_califs = cronica_data["calificaciones"].get("visitante", {}).get("jugadores", [])
            for c in (loc_califs + vis_califs):
                nom_key = (c.get("nombre") or "").lower().strip()
                if nom_key:
                    calificaciones_map[nom_key] = c
                nom_clean_key = (c.get("nombre_clean") or "").lower().strip()
                if nom_clean_key:
                    calificaciones_map[nom_clean_key] = c
    except Exception as e:
        print(f"[REPORTE] Error generando cronica de partido {archivo}: {e}")

    # Navegación secuencial de jornada (Fase 5)
    partido_anterior = None
    partido_siguiente = None
    indice_partido_ronda = 1
    total_partidos_ronda = 1

    try:
        carpeta_padre = archivo.parent
        if carpeta_padre.exists():
            archivos_ronda = [
                f for f in sorted(carpeta_padre.glob("*.txt"), key=lambda x: x.name.lower())
                if "_" in f.stem and f.stem.lower() != ronda.lower()
            ]
            total_partidos_ronda = len(archivos_ronda) or 1
            nombres_bajos = [f.name.lower() for f in archivos_ronda]
            idx = nombres_bajos.index(archivo.name.lower()) if archivo.name.lower() in nombres_bajos else -1

            if idx >= 0:
                indice_partido_ronda = idx + 1

                def _info_partido_nav(f_path):
                    stem = f_path.stem
                    partes = stem.split("_", 1)
                    c_loc = partes[0]
                    c_vis = partes[1] if len(partes) > 1 else ""
                    n_loc = equipos_liga.get(c_loc, {}).get("nombre", c_loc.upper())
                    n_vis = equipos_liga.get(c_vis, {}).get("nombre", c_vis.upper())
                    return {
                        "slug": stem,
                        "archivo": f_path.name,
                        "cod_local": c_loc,
                        "cod_visitante": c_vis,
                        "nombre_local": n_loc,
                        "nombre_visitante": n_vis,
                        "label": f"{n_loc} vs {n_vis}",
                        "url": f"/reporte/{competicion}/{ronda}/{f_path.name}",
                    }

                if idx > 0:
                    partido_anterior = _info_partido_nav(archivos_ronda[idx - 1])
                if idx < len(archivos_ronda) - 1:
                    partido_siguiente = _info_partido_nav(archivos_ronda[idx + 1])
    except Exception as e:
        print(f"[REPORTE] Error resolviendo navegación de jornada {archivo}: {e}")

    datos_tacticos = _construir_datos_tacticos(
        reporte,
        equipos_liga,
        calificaciones_map=calificaciones_map,
        competicion_slug=competicion,
        ronda_slug=ronda,
        current_match_file=archivo
    )

    cod_loc = getattr(getattr(reporte.cabecera, "local", None), "codigo", None)
    cod_vis = getattr(getattr(reporte.cabecera, "visitante", None), "codigo", None)
    proxima_estacion = None
    try:
        from core.calendar_service import obtener_proxima_estacion_partido
        proxima_estacion = obtener_proxima_estacion_partido(competicion, ronda, cod_loc, cod_vis)
    except Exception as e_prox:
        logger.warning(f"[REPORTE] Error obteniendo Próxima Estación: {e_prox}")

    return render_template(
        "reporte.html",
        proxima_estacion=proxima_estacion,
        equipos=equipos_liga,
        reporte=reporte,
        competicion_slug=competicion,
        ronda_slug=ronda,
        partido_slug=(partido[:-4] if partido.lower().endswith('.txt') else partido),
        partido_anterior=partido_anterior,
        partido_siguiente=partido_siguiente,
        indice_partido_ronda=indice_partido_ronda,
        total_partidos_ronda=total_partidos_ronda,
        metricas_partido=metricas_partido,
        cronica_data=cronica_data,
        porcentaje_ocasiones_local=porcentaje_ocasiones_local,
        porcentaje_ocasiones_visitante=porcentaje_ocasiones_visitante,
        porcentaje_disparos_local=porcentaje_disparos_local,
        porcentaje_disparos_visitante=porcentaje_disparos_visitante,
        porcentaje_corners_local=porcentaje_corners_local,
        porcentaje_corners_visitante=porcentaje_corners_visitante,
        porcentaje_faltas_local=porcentaje_faltas_local,
        porcentaje_faltas_visitante=porcentaje_faltas_visitante,
        **datos_tacticos
    )

# ===================================================================
#  📥 CARGAR DATOS DESDE EL FORO
# ===================================================================
COPAS_CONFIG = {
    "rey": {
        "nombre": "Copa del Rey",
        "carpeta": "Rey",
        "icono": "fa-solid fa-crown",
        "color": "#dc2626",
        "formato": "Eliminatoria KO",
        "rondas": ["Octavos", "Cuartos", "Semifinales", "Final", "Dieciseisavos", "Previa"]
    },
    "supercopa": {
        "nombre": "Supercopa",
        "carpeta": "Supercopa",
        "icono": "fa-solid fa-bolt",
        "color": "#4f46e5",
        "formato": "Supercopa KO",
        "rondas": ["Cuartos", "Semifinales", "Final"]
    },
    "federacion": {
        "nombre": "Copa Federación",
        "carpeta": "Federacion",
        "icono": "fa-solid fa-shield-halved",
        "color": "#b45309",
        "formato": "Fase de Grupos + KO",
        "rondas": ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "Previa", "Octavos", "Cuartos", "Semifinales", "Final"]
    },
    "regional": {
        "nombre": "Copa Regional",
        "carpeta": "Regional",
        "icono": "fa-solid fa-flag",
        "color": "#10b981",
        "formato": "Eliminatoria Regional",
        "rondas": ["Octavos", "Cuartos", "Semifinales", "Final"]
    }
}


@app.route("/cargar_datos")
@app.route("/cargar_foro")
@admin_required
def cargar_datos_hub():
    return render_template("cargar_datos_hub.html", equipos=equipos_liga)


@app.route("/cargar_datos/liga")
@admin_required
def cargar_datos_liga():
    dir_liga = season_path("competiciones/Liga")
    jornadas_existentes = []
    if dir_liga.exists():
        jornadas_existentes = [d.name for d in dir_liga.iterdir() if d.is_dir() and d.name.startswith("J")]

    # Ordenar y sugerir siguiente jornada
    nums_existentes = [int(j[1:]) for j in jornadas_existentes if j[1:].isdigit()]
    siguiente_num = max(nums_existentes, default=0) + 1
    jornada_sugerida = f"J{siguiente_num}" if siguiente_num <= 30 else "J1"

    from core.forum_service import get_equipos_foro_hilos
    return render_template(
        "cargar_datos_liga.html",
        equipos=equipos_liga,
        jornadas_existentes=jornadas_existentes,
        jornada_sugerida=jornada_sugerida,
        hilos_foro=get_equipos_foro_hilos()
    )


@app.route("/cargar_datos/copa/<tipo_copa>")
@admin_required
def cargar_datos_copa(tipo_copa):
    tipo_copa = tipo_copa.lower()
    if tipo_copa not in COPAS_CONFIG:
        abort(404)
    copa_info = COPAS_CONFIG[tipo_copa]
    dir_copa = season_path(f"competiciones/{copa_info['carpeta']}")
    rondas_existentes = []
    if dir_copa.exists():
        rondas_existentes = [d.name for d in dir_copa.iterdir() if d.is_dir()]

    from core.forum_service import get_equipos_foro_hilos
    return render_template(
        "cargar_datos_copa.html",
        equipos=equipos_liga,
        copa_info=copa_info,
        rondas_existentes=rondas_existentes,
        hilos_foro=get_equipos_foro_hilos()
    )


@app.route("/api/cargar_datos/descargar", methods=["POST"])
@admin_required
def api_cargar_datos_descargar():
    data = request.get_json() or {}
    carpeta_destino = data.get("carpeta_destino", "").strip()
    equipos_ids = data.get("equipos", [])

    if not carpeta_destino:
        return jsonify({"status": "error", "error": "No se especificó carpeta destino."}), 400

    if not equipos_ids:
        return jsonify({"status": "error", "error": "No se seleccionaron equipos."}), 400

    norm_path = Path(carpeta_destino)
    if ".." in norm_path.parts:
        return jsonify({"status": "error", "error": "Ruta no permitida."}), 400

    try:
        res = ForumService.descargar_equipos_lote(equipos_ids, norm_path)
        return jsonify({
            "status": "ok",
            "total": res["total"],
            "exitos": res["exitos"],
            "fallos": res["fallos"],
            "carpeta": res["carpeta"],
            "resultados": res["resultados"]
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "error": str(e)
        }), 500

# ===================================================================
#  ACTUALIZAR PRESUPUESTOS (FOROACTIVO)
# ===================================================================
@app.route("/actualizar_presupuestos")
@admin_required
def actualizar_presupuestos_view():
    resumen = ForumService.obtener_resumen_presupuestos()
    total_equipos = len(resumen)
    sincronizados = sum(1 for r in resumen if r["archivo_existe"] and r["num_lineas"] > 0)
    pendientes = total_equipos - sincronizados
    saldo_total = round(sum(r["saldo_actual"] for r in resumen if r["archivo_existe"]), 2)

    return render_template(
        "actualizar_presupuestos.html",
        equipos=equipos_liga,
        resumen=resumen,
        total_equipos=total_equipos,
        sincronizados=sincronizados,
        pendientes=pendientes,
        saldo_total=saldo_total
    )


@app.route("/api/presupuestos/actualizar", methods=["POST"])
@admin_required
def api_presupuestos_actualizar():
    data = request.get_json() or {}
    tipo = data.get("tipo", "todos")

    if tipo == "todos":
        equipos_ids = [eid for eid, info in equipos_liga.items() if eid != "lib" and info.get("division") in (1, 2)]
    elif tipo == "division":
        div_num = int(data.get("division", 1))
        equipos_ids = [eid for eid, info in equipos_liga.items() if eid != "lib" and info.get("division") == div_num]
    elif tipo == "equipo":
        eq = data.get("equipo", "").lower().strip()
        if not eq or eq not in equipos_liga:
            return jsonify({"status": "error", "error": f"Equipo no válido: {eq}"}), 400
        equipos_ids = [eq]
    elif tipo == "seleccion":
        equipos_ids = [e.lower().strip() for e in data.get("equipos", []) if e.lower().strip() in equipos_liga]
        if not equipos_ids:
            return jsonify({"status": "error", "error": "No se indicaron equipos válidos."}), 400
    else:
        return jsonify({"status": "error", "error": "Tipo de actualización no soportado."}), 400

    try:
        res = ForumService.actualizar_presupuestos_lote(equipos_ids)
        return jsonify({
            "status": "ok",
            "total": res["total"],
            "exitos": res["exitos"],
            "fallos": res["fallos"],
            "resultados": res["resultados"]
        })
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


@app.route("/api/presupuestos/detalle/<equipo>", methods=["GET"])
@admin_required
def api_presupuestos_detalle(equipo):
    equipo = equipo.lower().strip()
    if equipo not in equipos_liga or equipo == "lib":
        return jsonify({"status": "error", "error": "Equipo no válido"}), 404

    info = equipos_liga[equipo]
    archivo = season_path(f"presupuestos/{equipo}.txt")
    lineas_archivo = []
    saldo_archivo = 0.0
    mtime_str = None

    if archivo.exists():
        try:
            mtime = datetime.fromtimestamp(archivo.stat().st_mtime)
            mtime_str = mtime.strftime("%d/%m/%Y %H:%M")
            with open(archivo, "r", encoding="utf-8") as f:
                next(f, None)
                for line in f:
                    if not line.strip():
                        continue
                    parts = line.strip().split("|")
                    if len(parts) >= 2:
                        try:
                            val = float(parts[1])
                            saldo_archivo += val
                            lineas_archivo.append({"concepto": parts[0], "cantidad": val})
                        except ValueError:
                            pass
            saldo_archivo = round(saldo_archivo, 2)
        except Exception:
            pass

    hilo_url = ""
    try:
        hilo_url = ForumService.obtener_hilo_presupuesto(equipo)
    except Exception:
        pass

    return jsonify({
        "status": "ok",
        "equipo": equipo,
        "nombre": info.get("nombre", equipo.upper()),
        "division": info.get("division", 1),
        "color": info.get("color", "#0f172a"),
        "archivo_existe": archivo.exists(),
        "ultima_modificacion": mtime_str,
        "hilo_url": hilo_url,
        "lineas": lineas_archivo,
        "saldo": saldo_archivo
    })


@app.route("/api/presupuestos/guardar/<equipo>", methods=["POST"])
@admin_required
def api_presupuestos_guardar(equipo):
    equipo = equipo.lower().strip()
    if equipo not in equipos_liga or equipo == "lib":
        return jsonify({"status": "error", "error": "Equipo no válido"}), 404

    data = request.get_json() or {}
    lineas = data.get("lineas", [])

    try:
        carpeta = season_path("presupuestos")
        carpeta.mkdir(parents=True, exist_ok=True)
        archivo = carpeta / f"{equipo}.txt"

        texto_lineas = ["Concepto|Cantidad"]
        for item in lineas:
            concepto = str(item.get("concepto", "")).strip().replace("|", "/")
            try:
                cantidad = float(item.get("cantidad", 0))
                cant_str = f"{cantidad:.2f}".rstrip('0').rstrip('.')
                texto_lineas.append(f"{concepto}|{cant_str}")
            except (ValueError, TypeError):
                continue

        texto_final = "\r\n".join(texto_lineas) + "\r\n"
        with open(archivo, "wb") as f:
            f.write(texto_final.encode("utf-8"))

        return jsonify({"status": "ok", "mensaje": f"Presupuesto de {equipo} guardado correctamente."})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500


@app.route("/api/presupuestos/manual", methods=["POST"])
@admin_required
def api_presupuestos_manual():
    data = request.get_json() or {}
    equipo_id = (data.get("equipo") or "").lower().strip()
    texto_post = (data.get("texto") or "").strip()

    if not equipo_id or equipo_id not in equipos_liga or equipo_id == "lib":
        return jsonify({"status": "error", "error": "Equipo no válido."}), 400
    if not texto_post:
        return jsonify({"status": "error", "error": "No se proporcionó ningún texto o post de presupuesto."}), 400

    try:
        res = ForumService.procesar_texto_directo_presupuesto(equipo_id, texto_post)
        return jsonify({"status": "ok", "resultado": res})
    except Exception as e:
        return jsonify({"status": "error", "error": str(e)}), 500

# ===================================================================
#  CARGAR RESULTADOS DEL FORO
# ===================================================================


@app.route("/cargar_resultados")
@admin_required
def cargar_resultados_hub():
    return render_template(
        "cargar_resultados_hub.html",
        equipos=equipos_liga,
        subforos=get_resultados_subforos()
    )


@app.route("/cargar_resultados/<competicion_slug>")
@admin_required
def cargar_resultados_competicion(competicion_slug):
    competicion_slug = competicion_slug.lower().strip()
    subforos = get_resultados_subforos()
    if competicion_slug not in subforos:
        abort(404)

    try:
        datos = ForumService.obtener_hilos_resultados(competicion_slug)
    except Exception as e:
        # Fallback de emergencia garantizado
        fallback_hilos = ForumService._cargar_cache_o_fallback_hilos(competicion_slug)
        info_comp = subforos[competicion_slug]
        hilos = ForumService._enriquecer_hilos_con_disco(fallback_hilos, info_comp["base_dir"]) if fallback_hilos else []
        datos = {
            "competicion": info_comp,
            "hilos": hilos,
            "en_cache": True,
            "error_conexion": str(e)
        }

    return render_template(
        "cargar_resultados_competicion.html",
        equipos=equipos_liga,
        info_comp=datos["competicion"],
        hilos=datos["hilos"],
        en_cache=datos.get("en_cache", False),
        error_conexion=datos.get("error_conexion")
    )


@app.route("/api/cargar_resultados/descargar", methods=["POST"])
@admin_required
def api_cargar_resultados_descargar():
    data = request.get_json() or {}
    url_hilo = data.get("url_hilo", "").strip()
    carpeta_destino = data.get("carpeta_destino", "").strip()
    nombre_resumen = data.get("nombre_resumen", "").strip()
    sobreescribir_resumen = bool(data.get("sobreescribir_resumen", False))

    if not url_hilo:
        return jsonify({"success": False, "error": "No se indicó la URL del hilo."}), 400
    if not carpeta_destino:
        return jsonify({"success": False, "error": "No se indicó la carpeta de destino."}), 400
    if not nombre_resumen:
        return jsonify({"success": False, "error": "No se indicó el nombre del archivo de resumen."}), 400

    norm_path = Path(carpeta_destino)
    if ".." in norm_path.parts:
        return jsonify({"success": False, "error": "Ruta no permitida."}), 400

    try:
        resultado = ForumService.procesar_y_guardar_resultados(
            url_hilo,
            norm_path,
            nombre_resumen,
            sobreescribir_resumen=sobreescribir_resumen,
        )
        invalidar_todas_las_caches()
        return jsonify(resultado)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/cargar_resultados/manual", methods=["POST"])
@admin_required
def api_cargar_resultados_manual():
    data = request.get_json() or {}
    texto_hilo = data.get("texto_hilo", "").strip()
    carpeta_destino = data.get("carpeta_destino", "").strip()
    nombre_resumen = data.get("nombre_resumen", "").strip()
    sobreescribir_resumen = bool(data.get("sobreescribir_resumen", False))

    if not texto_hilo:
        return jsonify({"success": False, "error": "No se proporcionó ningún texto o acta de partido."}), 400
    if not carpeta_destino:
        return jsonify({"success": False, "error": "No se indicó la carpeta de destino."}), 400
    if not nombre_resumen:
        return jsonify({"success": False, "error": "No se indicó el nombre del archivo de resumen."}), 400

    norm_path = Path(carpeta_destino)
    if ".." in norm_path.parts:
        return jsonify({"success": False, "error": "Ruta no permitida."}), 400

    try:
        resultado = ForumService.procesar_texto_directo_resultados(
            texto_hilo,
            norm_path,
            nombre_resumen,
            sobreescribir_resumen=sobreescribir_resumen,
        )
        invalidar_todas_las_caches()
        return jsonify(resultado)
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

# ===================================================================
#  📦 EXPORTAR E IMPORTAR PARTIDOS DE JORNADA EN ZIP
# ===================================================================


@app.route("/api/resultados/exportar_zip", methods=["GET"])
def api_resultados_exportar_zip():
    """Genera y descarga un archivo ZIP con todos los partidos de una jornada/ronda específica (ej: Segunda_J20.zip)."""
    competicion = request.args.get("competicion", "").strip()
    ronda = request.args.get("ronda", "").strip()
    carpeta = request.args.get("carpeta", "").strip()

    COMP_MAP = {
        "primera": "Primera",
        "segunda": "Segunda",
        "rey": "Rey",
        "coparey": "Rey",
        "copa": "Rey",
        "federacion": "Federacion",
        "regional": "Regional",
        "supercopa": "Supercopa",
        "liga": "Liga",
    }

    base_comp = season_path("competiciones")
    if carpeta:
        raw_carpeta = carpeta.replace("\\", "/").strip()
        if raw_carpeta.startswith("/") or re.match(r"^[A-Za-z]:", raw_carpeta):
            return jsonify({"success": False, "error": "Ruta no permitida."}), 400
        norm_parts = [p for p in raw_carpeta.split("/") if p and p != "."]
        if not norm_parts or ".." in norm_parts:
            return jsonify({"success": False, "error": "Ruta no permitida."}), 400
        clean_parts = norm_parts[1:] if norm_parts[0].lower() == "competiciones" else norm_parts
        folder_path = safe_resolve_under(base_comp, *clean_parts)
        if not folder_path:
            return jsonify({"success": False, "error": "Ruta no permitida."}), 400
        if len(clean_parts) >= 2:
            comp_name = COMP_MAP.get(clean_parts[0].lower(), clean_parts[0])
            ronda_name = "_".join(clean_parts[1:])
        elif clean_parts:
            comp_name = COMP_MAP.get(clean_parts[0].lower(), clean_parts[0])
            ronda_name = "general"
        else:
            comp_name = "Competicion"
            ronda_name = "Jornada"
    elif competicion and ronda:
        norm_ronda = ronda.replace("\\", "/").strip("/")
        comp_name = COMP_MAP.get(competicion.lower(), competicion)
        ronda_name = norm_ronda.replace("/", "_")
        folder_path = safe_resolve_under(base_comp, comp_name, norm_ronda)
        if not folder_path:
            return jsonify({"success": False, "error": "Parámetros no permitidos."}), 400
    else:
        return jsonify({"success": False, "error": "Debe especificar competición y ronda, o la carpeta destino."}), 400

    if not folder_path.exists() or not folder_path.is_dir():
        return jsonify({"success": False, "error": f"La carpeta '{folder_path.name}' no existe en disco en la temporada activa."}), 404

    base_comp_resolved = base_comp.resolve()
    archivos = [
        f for f in folder_path.glob("**/*.txt")
        if f.is_file() and f.resolve().is_relative_to(base_comp_resolved)
    ]
    if not archivos:
        return jsonify({"success": False, "error": f"No se encontraron partidos o actas en '{folder_path.name}'."}), 404

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in archivos:
            rel = p.relative_to(folder_path)
            zf.write(p, arcname=str(rel).replace("\\", "/"))

    buf.seek(0)
    zip_filename = f"{comp_name}_{ronda_name}.zip"
    zip_filename = re.sub(r'[^\w\-_\.]', '_', zip_filename)

    return send_file(
        buf,
        as_attachment=True,
        download_name=zip_filename,
        mimetype="application/zip"
    )


@app.route("/api/resultados/importar_zip", methods=["POST"])
@admin_required
def api_resultados_importar_zip():
    """Recibe un archivo ZIP de una jornada (ej: Segunda_J20.zip) y extrae las actas en competiciones/{Competicion}/{Ronda}."""
    if "archivo_zip" not in request.files:
        return jsonify({"success": False, "error": "No se subió ningún archivo ZIP."}), 400

    f = request.files["archivo_zip"]
    if not f.filename or not f.filename.lower().endswith(".zip"):
        return jsonify({"success": False, "error": "El archivo debe ser un .ZIP válido (ej: Segunda_J20.zip)."}), 400

    competicion_param = (request.form.get("competicion") or "").strip()
    ronda_param = (request.form.get("ronda") or "").strip()
    carpeta_param = (request.form.get("carpeta_destino") or "").strip()

    COMP_MAP = {
        "primera": "Primera",
        "segunda": "Segunda",
        "rey": "Rey",
        "coparey": "Rey",
        "copa": "Rey",
        "federacion": "Federacion",
        "regional": "Regional",
        "supercopa": "Supercopa",
        "liga": "Liga",
    }

    # Deducción automática inteligente a partir del nombre del archivo
    clean_stem = Path(f.filename).stem
    clean_stem = re.sub(r'\s*\(\d+\)$', '', clean_stem).strip()

    deduced_comp = ""
    deduced_ronda = ""
    if "_" in clean_stem:
        parts = clean_stem.split("_", 1)
        prefix = parts[0].lower().strip()
        if prefix in COMP_MAP:
            deduced_comp = COMP_MAP[prefix]
            deduced_ronda = parts[1].strip()
            if deduced_ronda.lower().startswith("playoff_"):
                deduced_ronda = "Playoff/" + deduced_ronda[8:]

    final_comp = competicion_param or deduced_comp
    final_ronda = ronda_param or deduced_ronda

    base_comp = season_path("competiciones")
    if carpeta_param:
        raw_carp = carpeta_param.replace("\\", "/").strip()
        if raw_carp.startswith("/") or re.match(r"^[A-Za-z]:", raw_carp):
            return jsonify({"success": False, "error": "Ruta no permitida."}), 400
        c_parts = [p for p in raw_carp.split("/") if p and p != "."]
        if not c_parts or ".." in c_parts:
            return jsonify({"success": False, "error": "Ruta no permitida."}), 400
        clean_parts = c_parts[1:] if c_parts[0].lower() == "competiciones" else c_parts
        target_dir = safe_resolve_under(base_comp, *clean_parts)
        rel_dest = Path("competiciones", *clean_parts)
        if not target_dir:
            return jsonify({"success": False, "error": "Ruta no permitida."}), 400
    elif final_comp and final_ronda:
        comp_canon = COMP_MAP.get(final_comp.lower(), final_comp)
        norm_ronda = final_ronda.replace("\\", "/").strip("/")
        target_dir = safe_resolve_under(base_comp, comp_canon, norm_ronda)
        rel_dest = Path("competiciones", comp_canon, norm_ronda)
        if not target_dir:
            return jsonify({"success": False, "error": "Parámetros no permitidos."}), 400
    else:
        return jsonify({
            "success": False,
            "error": "No se pudo determinar la competición y ronda de destino. Indica la competición y jornada o renombra el archivo como 'Segunda_J20.zip'."
        }), 400

    target_dir.mkdir(parents=True, exist_ok=True)

    archivos_extraidos = []
    remaining_bytes = MAX_ZIP_TOTAL_BYTES
    try:
        with zipfile.ZipFile(f, "r") as zf:
            for item in zf.infolist():
                raw_name = item.filename.replace("\\", "/")
                if not raw_name or item.is_dir():
                    continue
                parts = [p for p in raw_name.split("/") if p and p != "."]
                if ".." in parts:
                    continue
                filename = parts[-1]
                # Filtrar archivos temporales o de sistema
                if filename.startswith(".") or "__MACOSX" in parts or not filename.endswith(".txt"):
                    continue

                dest_file = safe_resolve_under(target_dir, filename)
                if not dest_file:
                    continue
                content = _safe_read_zip_member(zf, item, remaining_bytes)
                remaining_bytes -= len(content)
                dest_file.write_bytes(content)

                archivos_extraidos.append(filename)

        # Invalidar caches de clasificaciones y premios si existen
        try:
            import core.records_service as rs
            rs._CACHE_RECORDS = None
            if rs.CACHE_FILE_PATH.exists():
                rs.CACHE_FILE_PATH.unlink(missing_ok=True)
        except Exception:
            pass
        try:
            from core.awards_service import _CACHE_GALA
            _CACHE_GALA.clear()
        except Exception:
            pass

        invalidar_todas_las_caches()
        return jsonify({
            "success": True,
            "mensaje": f"Se han importado y descomprimido {len(archivos_extraidos)} archivos correctamente.",
            "carpeta": str(rel_dest).replace("\\", "/"),
            "competicion": final_comp,
            "ronda": final_ronda,
            "total_archivos": len(archivos_extraidos),
            "archivos": archivos_extraidos
        })
    except Exception as e:
        return jsonify({"success": False, "error": f"Error al procesar el archivo ZIP: {str(e)}"}), 500

# ===================================================================
#  ⚽ CREADOR DE ALINEACIONES ESMS (/alineaciones)
# ===================================================================


def _listar_archivos_plantilla_equipo(equipo_id: str):
    competiciones_dir = season_path("competiciones")
    if not competiciones_dir.exists():
        return []
    archivos = list(competiciones_dir.glob(f"*/*/{equipo_id}.txt"))
    archivos.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    resultado = []
    for p in archivos:
        try:
            rel = f"{p.parent.parent.name}/{p.parent.name}"
            mtime_str = datetime.fromtimestamp(p.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
            resultado.append({
                "key": rel,
                "label": f"{p.parent.parent.name} — {p.parent.name} ({mtime_str})",
                "path": p,
            })
        except Exception:
            continue
    return resultado


def _serializar_plantilla_alineaciones(ruta_archivo):
    if not ruta_archivo or not Path(ruta_archivo).exists():
        return []
    filas = cargar_jugadores(ruta_archivo)
    jugadores_out = []
    for j in filas:
        try:
            nombre = j[0]
            edad = int(j[1])
            nat = j[2]
            iso = detectar_iso2(nat)
            bandera = flag_svg(iso)
            st = int(j[3])
            tk = int(j[4])
            ps = int(j[5])
            sh = int(j[6])
            ag = int(j[7])
            inj = int(j[24])
            sus = int(j[25])
            fit = int(j[26])
            gls = int(j[21])
            ass = int(j[22])
            gam = int(j[12])
            kab = int(j[8]) if len(j) > 8 and str(j[8]).isdigit() else 0
            tab = int(j[9]) if len(j) > 9 and str(j[9]).isdigit() else 0
            pab = int(j[10]) if len(j) > 10 and str(j[10]).isdigit() else 0
            sab = int(j[11]) if len(j) > 11 and str(j[11]).isdigit() else 0
            pos = detectar_posicion_por_stats(st, tk, ps, sh)
            pos_larga = detectar_posicion_larga_por_stats(st, tk, ps, sh)
            pot = round(potencial_jugador(st, tk, ps, sh), 2)
            foto = foto_jugador(nombre)
            jugadores_out.append({
                "name": nombre,
                "name_clean": nombre.replace("_", " "),
                "age": edad,
                "nat": nat.upper(),
                "iso": iso,
                "flag": bandera,
                "foto": foto,
                "st": st,
                "tk": tk,
                "ps": ps,
                "sh": sh,
                "ag": ag,
                "kab": kab,
                "tab": tab,
                "pab": pab,
                "sab": sab,
                "inj": inj,
                "sus": sus,
                "fit": fit,
                "gls": gls,
                "ass": ass,
                "gam": gam,
                "pos": pos,
                "pos_larga": pos_larga,
                "pot": pot,
                "disponible": (inj == 0 and sus == 0),
            })
        except Exception:
            continue
    return jugadores_out


@app.route("/alineaciones")
@app.route("/alineaciones/<id_equipo>")
def crear_alineaciones(id_equipo=None):
    clubes_validos = {
        k: v for k, v in equipos_liga.items()
        if k != "lib" and v.get("division") in (1, 2)
    }
    if not id_equipo or id_equipo.lower() not in clubes_validos:
        primera_ids = sorted(
            [k for k, v in clubes_validos.items() if v.get("division") == 1],
            key=lambda x: clubes_validos[x].get("nombre", x),
        )
        id_equipo = primera_ids[0] if primera_ids else next(iter(clubes_validos.keys()), "rma")
    else:
        id_equipo = id_equipo.lower()

    division_inicial = equipos_liga.get(id_equipo, {}).get("division", 1)

    return render_template(
        "alineaciones.html",
        equipos=equipos_liga,
        equipo_inicial=id_equipo,
        division_inicial=division_inicial,
    )


@app.route("/api/alineaciones/plantilla/<id_equipo>")
def api_alineaciones_plantilla(id_equipo):
    id_equipo = (id_equipo or "").strip().lower()
    if id_equipo not in equipos_liga or id_equipo == "lib":
        return jsonify({"status": "error", "error": "Equipo no encontrado"}), 404

    fuentes = _listar_archivos_plantilla_equipo(id_equipo)
    fuente_req = (request.args.get("fuente") or "").strip()
    elegida = None
    if fuente_req:
        for f in fuentes:
            if f["key"].lower() == fuente_req.lower():
                elegida = f
                break
    if not elegida and fuentes:
        elegida = fuentes[0]

    jugadores = _serializar_plantilla_alineaciones(elegida["path"]) if elegida else []
    info = equipos_liga.get(id_equipo, {})
    return jsonify({
        "status": "ok",
        "equipo": {
            "id": id_equipo,
            "abrev": id_equipo.lower(),
            "nombre": info.get("nombre", traducir_equipos(id_equipo)),
            "division": info.get("division", 1),
            "color": info.get("color", "#0f172a"),
            "escudo": f"/static/escudos/{id_equipo}.png",
        },
        "fuente_actual": elegida["key"] if elegida else "",
        "fuentes": [{"key": f["key"], "label": f["label"]} for f in fuentes],
        "jugadores": jugadores,
    })


@app.route("/api/alineaciones/sugerir", methods=["POST"])
def api_alineaciones_sugerir():
    from core.assistant_service import sugerir_alineacion_inteligente
    req_data = request.get_json() or {}
    id_equipo = (req_data.get("id_equipo") or "rma").strip().lower()
    formacion = req_data.get("formacion", "4-4-2")
    criterio = req_data.get("criterio", "potencial")

    jugadores = req_data.get("jugadores")
    if not jugadores:
        fuentes = _listar_archivos_plantilla_equipo(id_equipo)
        ruta = fuentes[0]["path"] if fuentes else None
        jugadores = _serializar_plantilla_alineaciones(ruta) if ruta else []

    res = sugerir_alineacion_inteligente(jugadores, formacion=formacion, criterio=criterio)
    return jsonify(res)


@app.route("/api/alineaciones/escanear-rival/<rival_id>")
def api_alineaciones_escanear_rival(rival_id):
    from core.assistant_service import obtener_informe_rival
    scout = obtener_informe_rival(rival_id)
    return jsonify(scout)


@app.route("/api/match-lab/proximo-rival/<equipo_id>")
def api_match_lab_proximo_rival(equipo_id):
    from core.matchlab_service import obtener_proximo_rival_equipo
    data = obtener_proximo_rival_equipo(equipo_id)
    return jsonify(data)


@app.route("/api/match-lab/simular-ensayo", methods=["POST"])
def api_match_lab_simular_ensayo():
    from flask import request
    from core.matchlab_service import ejecutar_ensayo_matchlab
    params = request.get_json(silent=True) or {}
    data = ejecutar_ensayo_matchlab(params)
    return jsonify(data)

# ===================================================================
#  CALCULADORA DE DESENLACE DE LIGA & PROYECTOR RUN-IN
# ===================================================================
@app.route("/calculadora-liga")
@app.route("/proyector-liga")
@app.route("/run-in")
def calculadora_liga():
    from core.proyector_liga_service import (
        obtener_clasificacion_actual,
        obtener_calendario_restante,
        calcular_dificultad_calendario,
        calcular_cortes_matematicos,
        simular_monte_carlo_liga,
    )
    comp = (request.args.get("comp") or "primera").strip().lower()
    comp_nombre = "Segunda" if "seg" in comp or comp == "2" else "Primera"

    clasif = obtener_clasificacion_actual(comp)
    cal = obtener_calendario_restante(comp)
    dif = calcular_dificultad_calendario(clasif, cal)
    cortes = calcular_cortes_matematicos(clasif, comp)
    proyecciones = simular_monte_carlo_liga(clasif, cal, num_simulaciones=1000, competicion=comp)

    return render_template(
        "calculadora_liga.html",
        comp_nombre=comp_nombre,
        clasificacion=clasif,
        calendario=cal,
        dificultad=dif,
        cortes=cortes,
        proyecciones=proyecciones,
    )


@app.route("/api/calculadora-liga/recalcular", methods=["POST"])
def api_calculadora_liga_recalcular():
    from core.proyector_liga_service import (
        obtener_clasificacion_actual,
        obtener_calendario_restante,
        recalcular_clasificacion_interactiva,
    )
    req_data = request.get_json() or {}
    comp = req_data.get("comp", "primera")
    pronosticos = req_data.get("pronosticos", {})

    clasif = obtener_clasificacion_actual(comp)
    cal = obtener_calendario_restante(comp)
    recalc = recalcular_clasificacion_interactiva(clasif, cal, pronosticos)
    return jsonify({"status": "ok", "clasificacion": recalc})


@app.route("/api/calculadora-liga/monte-carlo", methods=["POST"])
def api_calculadora_liga_monte_carlo():
    from core.proyector_liga_service import (
        obtener_clasificacion_actual,
        obtener_calendario_restante,
        simular_monte_carlo_liga,
    )
    req_data = request.get_json() or {}
    comp = req_data.get("comp", "primera")
    num_sims = int(req_data.get("sims", 1000))
    pronosticos = req_data.get("pronosticos", {})

    clasif = obtener_clasificacion_actual(comp)
    cal = obtener_calendario_restante(comp)
    proy = simular_monte_carlo_liga(clasif, cal, num_simulaciones=num_sims, pronosticos_fijos=pronosticos, competicion=comp)
    total_partidos = sum(len(p) for p in cal.values())
    return jsonify({
        "status": "ok",
        "proyecciones": proy,
        "pronosticos_fijados": len(pronosticos),
        "total_partidos": total_partidos,
        "simulaciones": num_sims,
    })

# ===================================================================
#  FAIR PLAY FINANCIERO & AUDITORÍA DE CIERRE DE EJERCICIO
# ===================================================================
@app.route("/fair-play")
@app.route("/auditoria-financiera")
@app.route("/control-economico")
def fair_play_view():
    from core.fairplay_service import (
        obtener_informe_fairplay_global,
        obtener_auditoria_club,
    )
    div_arg = request.args.get("div")
    division_filtro = None
    if div_arg in ("1", "2"):
        division_filtro = int(div_arg)

    datos_globales = obtener_informe_fairplay_global(division_filtro=division_filtro)

    # Club seleccionado inicialmente para el dossier
    club_req = (request.args.get("club") or "").strip().lower()
    if not club_req or club_req not in [c["club_id"] for c in datos_globales["clubes"]]:
        club_req = datos_globales["clubes"][0]["club_id"] if datos_globales["clubes"] else ""

    club_audit = obtener_auditoria_club(club_req)

    return render_template(
        "fair_play.html",
        datos_globales=datos_globales,
        club_audit=club_audit,
        division_filtro=division_filtro,
    )


@app.route("/api/fair-play/club/<id_equipo>")
def api_fair_play_club(id_equipo):
    from core.fairplay_service import obtener_auditoria_club
    audit = obtener_auditoria_club(id_equipo)
    return jsonify({"status": "ok", "club": audit})


@app.route("/api/fair-play/simular", methods=["POST"])
def api_fair_play_simular():
    from core.fairplay_service import simular_escenario_club
    req_data = request.get_json() or {}
    club_id = (req_data.get("club_id") or "atm").strip().lower()
    res = simular_escenario_club(club_id, req_data)
    return jsonify(res)

# ===================================================================
#  RADAR DE SCOUTING AVANZADO & BUSCADOR DE PERFILES SIMILARE (TRANSFERLAB)
# ===================================================================
@app.route("/scouting")
@app.route("/transferlab")
@app.route("/mercado-inteligente")
def scouting_view():
    from core.scouting_service import (
        obtener_resumen_scouting,
        obtener_selector_scouting,
        obtener_catalogo_scouting,
        obtener_wonderkids_scouting,
        buscar_clones_scouting,
        obtener_ficha_jugador_scouting,
    )

    division = request.args.get("div")
    posicion = request.args.get("pos")
    target_param = (request.args.get("target") or "").strip()

    resumen = obtener_resumen_scouting()
    jugadores_selector = obtener_selector_scouting()

    # Jugador objetivo inicial
    target_jugador = None
    if target_param:
        target_jugador = obtener_ficha_jugador_scouting(target_param)

    if not target_jugador:
        # Por defecto seleccionar uno de los cracks de la liga (ej: L_Yamal o primer jugador destacado)
        if jugadores_selector:
            target_jugador = obtener_ficha_jugador_scouting(jugadores_selector[0]["uid"])

    # Clones tácticos iniciales del jugador objetivo
    clones_data = {}
    if target_jugador:
        clones_data = buscar_clones_scouting(target_jugador["uid"], limite=6)

    wonderkids_destacados = obtener_wonderkids_scouting(limite=35, division=division, posicion=posicion)

    return render_template(
        "scouting.html",
        resumen=resumen,
        jugadores_selector=jugadores_selector,
        target_jugador=target_jugador,
        clones_data=clones_data,
        wonderkids=wonderkids_destacados,
        division_filtro=division,
        posicion_filtro=posicion,
    )


@app.route("/api/scouting/clones/<path:uid>")
def api_scouting_clones(uid):
    from core.scouting_service import buscar_clones_scouting
    limite = request.args.get("limite", 6, type=int)
    solo_baratos = request.args.get("solo_mas_baratos", "0") in ("1", "true", "True")
    solo_jovenes = request.args.get("solo_mas_jovenes", "0") in ("1", "true", "True")
    max_sal = request.args.get("max_salario", type=float)
    division = request.args.get("division")

    data = buscar_clones_scouting(
        uid_o_nombre=uid,
        limite=limite,
        solo_mas_baratos=solo_baratos,
        solo_mas_jovenes=solo_jovenes,
        max_salario=max_sal,
        division_filtro=division,
    )
    return jsonify(data)


@app.route("/api/scouting/scatter")
def api_scouting_scatter():
    from core.scouting_service import obtener_datos_scatter
    division = request.args.get("div")
    posicion = request.args.get("pos")
    puntos = obtener_datos_scatter(division=division, posicion=posicion)
    return jsonify({"status": "ok", "total": len(puntos), "puntos": puntos})


@app.route("/api/scouting/jugador/<path:uid>")
def api_scouting_jugador(uid):
    from core.scouting_service import obtener_ficha_jugador_scouting
    ficha = obtener_ficha_jugador_scouting(uid)
    if not ficha:
        return jsonify({"status": "error", "error": f"Jugador '{uid}' no encontrado."}), 404
    return jsonify({"status": "ok", "jugador": ficha})


@app.route("/api/scouting/comparar", methods=["GET", "POST"])
def api_scouting_comparar():
    from core.scouting_service import comparar_jugadores_h2h
    if request.method == "POST":
        data = request.get_json() or {}
        uid_a = data.get("uid_a") or data.get("jugador_a")
        uid_b = data.get("uid_b") or data.get("jugador_b")
    else:
        uid_a = request.args.get("uid_a") or request.args.get("jugador_a")
        uid_b = request.args.get("uid_b") or request.args.get("jugador_b")

    res = comparar_jugadores_h2h(uid_a=uid_a, uid_b=uid_b)
    if res.get("status") == "ok":
        return jsonify(res)
    return jsonify(res), 400


@app.route("/api/scouting/proyeccion/<path:uid>")
def api_scouting_proyeccion(uid):
    from core.scouting_service import obtener_proyeccion_jugador_scouting
    res = obtener_proyeccion_jugador_scouting(uid)
    if res.get("status") == "ok":
        return jsonify(res)
    return jsonify(res), 404


@app.route("/api/scouting/search", methods=["GET", "POST"])
def api_scouting_search():
    from core.scouting_service import buscar_talentos_parametrico
    if request.method == "POST":
        data = request.get_json() or {}
    else:
        data = request.args

    min_st = int(data.get("min_st", 1))
    min_tk = int(data.get("min_tk", 1))
    min_ps = int(data.get("min_ps", 1))
    min_sh = int(data.get("min_sh", 1))
    min_ovr = int(data.get("min_ovr", 45))
    max_edad = int(data.get("max_edad", 45))

    max_sal = data.get("max_salario")
    if max_sal is not None and str(max_sal).strip():
        try:
            max_sal = float(max_sal)
        except ValueError:
            max_sal = None
    else:
        max_sal = None

    max_val = data.get("max_valor_mercado")
    if max_val is not None and str(max_val).strip():
        try:
            max_val = float(max_val)
        except ValueError:
            max_val = None
    else:
        max_val = None

    min_pot = float(data.get("min_potencial", 0.0))
    min_fit = int(data.get("min_fit", 0))
    pos = data.get("pos") or data.get("posicion")
    div = data.get("div") or data.get("division")
    cuad = data.get("cuadrante")
    orden_por = data.get("orden_por", "ovr")
    orden_dir = data.get("orden_dir", "desc")
    limite = int(data.get("limite", 60))

    res = buscar_talentos_parametrico(
        min_st=min_st,
        min_tk=min_tk,
        min_ps=min_ps,
        min_sh=min_sh,
        min_ovr=min_ovr,
        max_edad=max_edad,
        max_salario=max_sal,
        max_valor_mercado=max_val,
        min_potencial=min_pot,
        min_fit=min_fit,
        posicion=pos,
        division=div,
        cuadrante=cuad,
        orden_por=orden_por,
        orden_dir=orden_dir,
        limite=limite,
    )
    return jsonify(res)


@app.route("/api/scouting/wonderkids")
def api_scouting_wonderkids():
    from core.scouting_service import obtener_wonderkids_scouting
    limite = request.args.get("limite", 40, type=int)
    division = request.args.get("div")
    posicion = request.args.get("pos")
    wks = obtener_wonderkids_scouting(limite=limite, division=division, posicion=posicion)
    return jsonify({"status": "ok", "total": len(wks), "wonderkids": wks})

# ===================================================================
#  SALÓN DE LA FAMA, LIBRO DE RÉCORDS & VITRINA HISTÓRICA LFV
# ===================================================================
@app.route("/records")
@app.route("/salon-de-la-fama")
@app.route("/hall-of-fame")
@app.route("/records-historicos")
def records_view():
    from core.records_service import obtener_datos_records_completos
    forzar = request.args.get("forzar", "0") in ("1", "true", "True")
    data = obtener_datos_records_completos(forzar_recarga=forzar)
    tab_req = request.args.get("tab", "records")
    club_req = (request.args.get("club") or "").strip().lower()

    return render_template(
        "records.html",
        data=data,
        tab_activa=tab_req,
        club_seleccionado=club_req,
    )


@app.route("/api/records/club/<id_equipo>")
def api_records_club(id_equipo):
    from core.records_service import obtener_vitrina_club
    club_data = obtener_vitrina_club(id_equipo)
    if not club_data:
        return jsonify({"status": "error", "error": f"Club '{id_equipo}' no encontrado."}), 404
    return jsonify({"status": "ok", "club": club_data})


@app.route("/api/records/recargar", methods=["POST"])
@admin_required
def api_records_recargar():
    from core.records_service import obtener_datos_records_completos
    data = obtener_datos_records_completos(forzar_recarga=True)
    return jsonify({
        "status": "ok",
        "mensaje": "Base de datos histórica de récords recargada con éxito.",
        "kpis": data["kpis"],
    })

# ===================================================================
#  SPOTLIGHT LFV: BUSCADOR GLOBAL Y PALETA DE COMANDOS
# ===================================================================
@app.route("/api/spotlight/search")
def api_spotlight_search():
    from core.spotlight_service import buscar_spotlight
    q = request.args.get("q", "")
    es_admin = bool(session.get("is_admin"))
    data = buscar_spotlight(q, es_admin=es_admin)
    return jsonify(data)

# ===================================================================
#  DEBUG
# ===================================================================
# ===================================================================
#  GESTIÓN DE COMPETICIONES Y PLANTILLAS (ADMIN + FRONT-END CUSTOM)
# ===================================================================

@app.route("/admin/competiciones")
@admin_required
def admin_competiciones():
    from core.competition_service import (
        THEME_PALETTES,
        TROPHY_OPTIONS,
        get_all_competitions,
        load_templates,
    )

    comps = get_all_competitions()
    plantillas = load_templates()
    equipos_lista = [
        {
            "id": cod,
            "nombre": info.get("nombre", cod.upper()),
            "division": int(info.get("division", 0)),
            "color": info.get("color", "#0f172a"),
            "escudo": f"/static/escudos/{cod}.png",
        }
        for cod, info in sorted(equipos_liga.items(), key=lambda x: (int(x[1].get("division", 9)), x[1].get("nombre", "")))
        if cod != "lib"
    ]

    return render_template(
        "admin_competiciones.html",
        admin_user=session.get("admin_user", _get_admin_username()),
        competiciones=comps,
        plantillas=plantillas,
        paletas=list(THEME_PALETTES.values()),
        trofeos=TROPHY_OPTIONS,
        equipos_lista=equipos_lista,
    )


@app.route("/api/admin/competiciones", methods=["GET"])
@admin_required
def api_admin_competiciones_list():
    from core.competition_service import (
        THEME_PALETTES,
        TROPHY_OPTIONS,
        get_all_competitions,
        load_templates,
    )

    return jsonify({
        "status": "ok",
        "competiciones": get_all_competitions(),
        "plantillas": load_templates(),
        "paletas": list(THEME_PALETTES.values()),
        "trofeos": TROPHY_OPTIONS,
    })


@app.route("/api/admin/competiciones", methods=["POST"])
@admin_required
def api_admin_competiciones_create():
    from core.competition_service import create_competition

    payload = request.get_json(silent=True) or {}
    try:
        nueva = create_competition(payload)
        return jsonify({
            "status": "ok",
            "mensaje": f"Competición '{nueva['nombre']}' creada correctamente.",
            "competicion": nueva,
        }), 201
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error interno al crear competición: {e}"}), 500


@app.route("/api/admin/competiciones/<slug>", methods=["GET"])
@admin_required
def api_admin_competiciones_detail(slug):
    from core.competition_service import construir_vista_competicion_custom, get_competition_by_slug

    comp = get_competition_by_slug(slug)
    if not comp:
        return jsonify({"status": "error", "error": "Competición no encontrada."}), 404
    vista = construir_vista_competicion_custom(slug) if not comp.get("is_builtin") else None
    return jsonify({"status": "ok", "competicion": comp, "vista": vista})


@app.route("/api/admin/competiciones/<slug>/accion", methods=["POST"])
@admin_required
def api_admin_competiciones_action(slug):
    from core.competition_service import ejecutar_accion_operativa_competicion

    payload = request.get_json(silent=True) or {}
    accion = str(payload.get("accion") or "").strip()
    try:
        updated = ejecutar_accion_operativa_competicion(slug, accion, payload)
        return jsonify({
            "status": "ok",
            "mensaje": "Acción ejecutada correctamente.",
            "competicion": updated,
        })
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error ejecutando acción: {e}"}), 500


@app.route("/api/admin/competiciones/<slug>/importar-zip", methods=["POST"])
@admin_required
def api_admin_competiciones_import_zip(slug):
    from core.competition_service import importar_zip_competicion_custom

    fase = request.form.get("fase", "").strip()
    archivo = request.files.get("archivo_zip")
    if not archivo or not archivo.filename:
        return jsonify({"status": "error", "error": "Debes adjuntar un archivo .zip válido."}), 400
    try:
        res = importar_zip_competicion_custom(slug, fase, archivo.read())
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error importando ZIP: {e}"}), 500


@app.route("/api/admin/competiciones/<slug>", methods=["DELETE"])
@admin_required
def api_admin_competiciones_delete(slug):
    from core.competition_service import delete_competition

    try:
        res = delete_competition(slug)
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error eliminando competición: {e}"}), 500


@app.route("/api/admin/plantillas-competicion", methods=["POST"])
@admin_required
def api_admin_plantillas_create():
    from core.competition_service import create_template

    payload = request.get_json(silent=True) or {}
    try:
        tpl = create_template(payload)
        return jsonify({
            "status": "ok",
            "mensaje": f"Plantilla '{tpl['nombre']}' guardada correctamente.",
            "plantilla": tpl,
        }), 201
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error al crear plantilla: {e}"}), 500


@app.route("/api/admin/plantillas-competicion/<template_id>", methods=["PUT"])
@admin_required
def api_admin_plantillas_update(template_id):
    from core.competition_service import update_template

    payload = request.get_json(silent=True) or {}
    try:
        tpl = update_template(template_id, payload)
        return jsonify({
            "status": "ok",
            "mensaje": f"Plantilla '{tpl['nombre']}' actualizada.",
            "plantilla": tpl,
        })
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error actualizando plantilla: {e}"}), 500


@app.route("/api/admin/plantillas-competicion/<template_id>", methods=["DELETE"])
@admin_required
def api_admin_plantillas_delete(template_id):
    from core.competition_service import delete_template

    try:
        delete_template(template_id)
        return jsonify({"status": "ok", "mensaje": "Plantilla eliminada correctamente."})
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error eliminando plantilla: {e}"}), 500


@app.route("/competicion/<slug>")
def vista_competicion_custom(slug):
    from core.competition_service import construir_vista_competicion_custom, get_competition_by_slug

    comp = get_competition_by_slug(slug)
    if not comp:
        abort(404)
    if comp.get("is_builtin"):
        return redirect(comp["url"])

    vista = construir_vista_competicion_custom(slug)
    if not vista:
        abort(404)

    return render_template(
        "competicion_custom.html",
        vista=vista,
        comp=vista["comp"],
        equipos=equipos_liga,
    )


# ===================================================================
#  GESTIÓN DE EQUIPOS Y ESCUDOS (ADMIN)
# ===================================================================

@app.route("/admin/equipos")
@admin_required
def admin_equipos():
    from core.shield_generator import ensure_fictional_shields_catalog
    from core.team_service import listar_todos_los_equipos, obtener_carpetas_liga_disponibles

    equipos_listado = listar_todos_los_equipos()
    carpetas_info = obtener_carpetas_liga_disponibles()
    escudos_ficticios = ensure_fictional_shields_catalog()

    return render_template(
        "admin_equipos.html",
        admin_user=session.get("admin_user", _get_admin_username()),
        equipos_listado=equipos_listado,
        carpetas_info=carpetas_info,
        escudos_ficticios=escudos_ficticios,
    )


@app.route("/api/admin/equipos", methods=["GET"])
@admin_required
def api_admin_equipos_list():
    from core.shield_generator import ensure_fictional_shields_catalog
    from core.team_service import listar_todos_los_equipos, obtener_carpetas_liga_disponibles

    return jsonify({
        "status": "ok",
        "equipos": listar_todos_los_equipos(),
        "carpetas_info": obtener_carpetas_liga_disponibles(),
        "escudos_ficticios": ensure_fictional_shields_catalog(),
    })


@app.route("/api/admin/equipos/buscar-escudo", methods=["GET"])
@admin_required
def api_admin_equipos_buscar_escudo():
    from core.team_service import buscar_escudos_reales_online

    q = request.args.get("q", "").strip()
    try:
        resultados = buscar_escudos_reales_online(q)
        return jsonify({"status": "ok", "resultados": resultados, "total": len(resultados)})
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error buscando escudos: {e}"}), 500


@app.route("/api/admin/equipos/previsualizar-txt", methods=["POST"])
@admin_required
def api_admin_equipos_preview_txt():
    from core.team_service import previsualizar_txt_plantilla

    archivo = request.files.get("archivo_txt")
    if not archivo or not archivo.filename:
        return jsonify({"status": "error", "error": "Adjunta un archivo .txt de plantilla."}), 400
    try:
        info = previsualizar_txt_plantilla(archivo.read())
        return jsonify({
            "status": "ok",
            "total_jugadores": info["total_jugadores"],
            "muestra": info["muestra"],
        })
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/equipos", methods=["POST"])
@admin_required
def api_admin_equipos_create():
    from core.team_service import crear_equipo

    archivo_txt = request.files.get("archivo_txt")
    archivo_escudo = request.files.get("escudo_archivo")
    try:
        nuevo = crear_equipo(
            nombre_largo=request.form.get("nombre_largo", ""),
            codigo_corto=request.form.get("codigo_corto", ""),
            color=request.form.get("color", "#0f172a"),
            division=int(request.form.get("division", "0") or "0"),
            txt_bytes=archivo_txt.read() if archivo_txt and archivo_txt.filename else None,
            carpeta_destino=request.form.get("carpeta_destino", ""),
            escudo_modo=request.form.get("escudo_modo", "ficticio"),
            ficticio_id=request.form.get("ficticio_id", "ficticio_01"),
            estampar_iniciales=request.form.get("estampar_iniciales", "").lower() in ("1", "true", "on", "yes"),
            escudo_url=request.form.get("escudo_url", ""),
            escudo_archivo_bytes=archivo_escudo.read() if archivo_escudo and archivo_escudo.filename else None,
        )
        return jsonify({
            "status": "ok",
            "mensaje": f"Equipo '{nuevo['nombre']}' ({nuevo['id'].upper()}) creado con {nuevo['total_jugadores']} jugadores en competiciones/Liga/{nuevo['carpeta']}.",
            "equipo": nuevo,
        }), 201
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error interno creando equipo: {e}"}), 500


@app.route("/api/admin/equipos/<codigo>/actualizar", methods=["POST"])
@admin_required
def api_admin_equipos_update(codigo):
    from core.team_service import actualizar_equipo_existente

    archivo_txt = request.files.get("archivo_txt")
    archivo_escudo = request.files.get("escudo_archivo")
    div_raw = request.form.get("division")
    try:
        res = actualizar_equipo_existente(
            codigo=codigo,
            nombre_largo=request.form.get("nombre_largo"),
            color=request.form.get("color"),
            division=int(div_raw) if div_raw not in (None, "") else None,
            txt_bytes=archivo_txt.read() if archivo_txt and archivo_txt.filename else None,
            carpeta_destino=request.form.get("carpeta_destino", ""),
            escudo_modo=request.form.get("escudo_modo", "mantener"),
            ficticio_id=request.form.get("ficticio_id", "ficticio_01"),
            estampar_iniciales=request.form.get("estampar_iniciales", "").lower() in ("1", "true", "on", "yes"),
            escudo_url=request.form.get("escudo_url", ""),
            escudo_archivo_bytes=archivo_escudo.read() if archivo_escudo and archivo_escudo.filename else None,
        )
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error actualizando equipo: {e}"}), 500


@app.route("/api/admin/equipos/<codigo>", methods=["DELETE"])
@admin_required
def api_admin_equipos_delete(codigo):
    from core.team_service import eliminar_equipo_personalizado

    try:
        res = eliminar_equipo_personalizado(codigo)
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error eliminando equipo: {e}"}), 500


# ============================================================
#  👕 GESTOR DE CAMISETAS (1 A 1, ZIP Y 32 GENÉRICAS)
# ============================================================
@app.route("/admin/camisetas")
@admin_required
def admin_camisetas():
    from core.kit_service import ensure_generic_kits_catalog, listar_camisetas_clubes
    return render_template(
        "admin_camisetas.html",
        admin_user=session.get("admin_user", _get_admin_username()),
        clubes=listar_camisetas_clubes(),
        genericas=ensure_generic_kits_catalog(),
    )


@app.route("/api/admin/camisetas", methods=["GET"])
@admin_required
def api_admin_camisetas_list():
    from core.kit_service import ensure_generic_kits_catalog, listar_camisetas_clubes
    return jsonify({
        "status": "ok",
        "clubes": listar_camisetas_clubes(),
        "genericas": ensure_generic_kits_catalog(),
    })


@app.route("/api/admin/camisetas/subir", methods=["POST"])
@admin_required
def api_admin_camisetas_subir():
    from core.kit_service import subir_camiseta_individual
    img = request.files.get("imagen")
    if not img or not img.filename:
        return jsonify({"status": "error", "error": "Adjunta una imagen válida (PNG, JPG o WEBP)."}), 400
    try:
        res = subir_camiseta_individual(
            codigo=request.form.get("codigo", ""),
            slot=request.form.get("slot", "1"),
            raw_bytes=img.read(),
        )
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/camisetas/generica", methods=["POST"])
@admin_required
def api_admin_camisetas_generica():
    from core.kit_service import asignar_camiseta_generica
    data = request.get_json() or {}
    try:
        res = asignar_camiseta_generica(
            codigo=data.get("codigo", ""),
            slot=data.get("slot", 1),
            generic_id=data.get("generic_id", ""),
        )
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/api/admin/camisetas/zip-inspeccionar", methods=["POST"])
@admin_required
def api_admin_camisetas_zip_inspect():
    from core.kit_service import inspeccionar_zip_camisetas
    zf = request.files.get("archivo_zip")
    if not zf or not zf.filename or not zf.filename.lower().endswith(".zip"):
        return jsonify({"status": "error", "error": "Adjunta un archivo .ZIP válido."}), 400
    try:
        items = inspeccionar_zip_camisetas(zf.read())
        return jsonify({"status": "ok", "items": items, "total": len(items)})
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except zipfile.BadZipFile:
        return jsonify({"status": "error", "error": "El archivo subido no es un ZIP válido."}), 400


@app.route("/api/admin/camisetas/zip-aplicar", methods=["POST"])
@admin_required
def api_admin_camisetas_zip_apply():
    from core.kit_service import aplicar_importacion_zip_camisetas
    zf = request.files.get("archivo_zip")
    if not zf or not zf.filename or not zf.filename.lower().endswith(".zip"):
        return jsonify({"status": "error", "error": "Adjunta un archivo .ZIP válido."}), 400
    try:
        asignaciones = json.loads(request.form.get("asignaciones", "[]"))
        res = aplicar_importacion_zip_camisetas(zf.read(), asignaciones)
        return jsonify(res)
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400
    except zipfile.BadZipFile:
        return jsonify({"status": "error", "error": "El archivo subido no es un ZIP válido."}), 400


@app.route("/api/admin/camisetas/<codigo>/<int:slot>", methods=["DELETE"])
@admin_required
def api_admin_camisetas_delete(codigo, slot):
    from core.kit_service import eliminar_camiseta_club
    try:
        return jsonify(eliminar_camiseta_club(codigo, slot))
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400


# ============================================================
#  🔗 CONFIGURACIÓN DE FUENTES EXTERNAS (FORO / DROPBOX / GESLIGA)
# ============================================================
@app.route("/admin/enlaces")
@admin_required
def admin_enlaces():
    from core.forum_service import load_forum_sources, get_resultados_subforos
    sources = load_forum_sources()
    all_codes = sorted(
        set(k.lower() for k in equipos_liga.keys() if k.lower() != "lib")
        | set(sources["equipos_dropbox_urls"].keys())
        | set(sources["equipos_foro_hilos"].keys())
        | set(sources["presupuestos_foro_hilos"].keys())
        | set(sources["subforos_clubes"].keys())
    )
    club_rows = [
        {
            "codigo": c,
            "dropbox": sources["equipos_dropbox_urls"].get(c, ""),
            "hilo": sources["equipos_foro_hilos"].get(c, ""),
            "presupuesto": sources["presupuestos_foro_hilos"].get(c, ""),
            "subforo": sources["subforos_clubes"].get(c, ""),
        }
        for c in all_codes
    ]
    return render_template(
        "admin_enlaces.html",
        admin_user=session.get("admin_user", _get_admin_username()),
        sources=sources,
        subforos=get_resultados_subforos(),
        club_rows=club_rows,
    )


@app.route("/api/admin/forum-sources", methods=["GET", "POST"])
@admin_required
def api_admin_forum_sources():
    from core.forum_service import load_forum_sources, save_forum_sources
    if request.method == "GET":
        return jsonify({"status": "ok", "sources": load_forum_sources()})
    try:
        saved = save_forum_sources(request.get_json() or {})
        return jsonify({
            "status": "ok",
            "sources": saved,
            "mensaje": "Enlaces de Foroactivo, Dropbox y Gesliga guardados correctamente.",
        })
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400


# ============================================================
#  🧪 MODO DEMO FICTICIA (LIGA + COPA) Y ESTADO EN BLANCO
# ============================================================
@app.route("/api/demo/status", methods=["GET"])
def api_demo_status():
    from core.site_config_service import is_demo_active
    clubes = [k for k in equipos_liga.keys() if k.lower() != "lib"]
    return jsonify({
        "status": "ok",
        "demo_active": is_demo_active(),
        "is_blank_state": len(clubes) == 0,
        "total_clubes": len(clubes),
    })


@app.route("/api/admin/demo/cargar", methods=["POST"])
@admin_required
def api_admin_demo_cargar():
    from core.demo_service import cargar_demo_ficticia
    try:
        res = cargar_demo_ficticia()
        _RANKING_CACHE.clear()
        session["temporada_activa"] = "T1"
        return jsonify(res)
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error generando demo: {e}"}), 500


@app.route("/api/admin/demo/restablecer", methods=["POST"])
@admin_required
def api_admin_demo_restablecer():
    from core.demo_service import restablecer_estado_en_blanco
    try:
        res = restablecer_estado_en_blanco()
        _RANKING_CACHE.clear()
        session["temporada_activa"] = "T1"
        return jsonify(res)
    except Exception as e:
        return jsonify({"status": "error", "error": f"Error restableciendo estado en blanco: {e}"}), 500


@app.route("/api/site-config", methods=["GET"])
def api_site_config_get():
    return jsonify({"status": "ok", "config": load_site_config()})


@app.route("/api/admin/site-config", methods=["POST"])
@admin_required
def api_admin_site_config_save():
    data = request.get_json() or {}
    try:
        cfg = save_site_config(
            site_name=data.get("site_name", ""),
            site_subtitle=data.get("site_subtitle"),
            footer_text=data.get("footer_text"),
        )
        return jsonify({
            "status": "ok",
            "config": cfg,
            "mensaje": f"Identidad actualizada a '{cfg['site_name']}'. Los cambios ya son visibles en toda la plataforma.",
        })
    except ValueError as e:
        return jsonify({"status": "error", "error": str(e)}), 400


@app.route("/favicon.ico")
def favicon_ico():
    """Sirve el favicon en la raíz para navegadores/bots que lo piden sin <link>."""
    ruta = os.path.join(app.root_path, "static", "favicon.ico")
    resp = send_file(ruta, mimetype="image/x-icon", max_age=86400)
    return resp


if __name__ == "__main__":
    _dev_debug = os.environ.get("ESMS_DEV_MODE") == "1" or os.environ.get("FLASK_DEBUG") == "1"
    _host = os.environ.get("FLASK_HOST", "127.0.0.1")
    _port = int(os.environ.get("FLASK_PORT", "5000"))
    app.run(host=_host, port=_port, debug=_dev_debug)

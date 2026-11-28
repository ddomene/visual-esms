/* ==========================================================================
   Visual ESMS GALA DE PREMIOS & ONCE IDEAL — CLIENT CONTROLLER
   Pizarra 2D (TOTW / TOTS), Inspector Modal, Top 25, Trofeos, Radar & Chart.js
   ========================================================================== */
(function () {
    "use strict";

    const VALID_TABS = new Set(["once-ideal", "trofeos", "radar-subidas"]);

    let state = {
        competicion: "primera",
        ambito: "J1",
        jornadas: [],
        totw: { titulares: [], suplentes: [], mvp: null, todos: [] },
        gala: {},
        activeSection: "once-ideal",
        top25Pos: "all",
        top25Query: "",
        radarSkill: "all",
        radarQuery: ""
    };

    let chartsInstances = { pichichi: null, generational: null };
    let lastFocusedBeforeModal = null;

    function escapeHtml(val) {
        return String(val ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function normalizeText(val) {
        return String(val ?? "")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase()
            .trim();
    }

    function getRating(p) {
        if (!p) return 6.0;
        const raw = p.rating !== undefined && p.rating !== null ? p.rating : p.rating_medio;
        const num = Number(raw);
        return Number.isFinite(num) ? num : 6.0;
    }

    function playerHref(p) {
        if (!p || !p.club_id || !p.nombre) return "#";
        return `/jugador/${encodeURIComponent(p.club_id)}/${encodeURIComponent(p.nombre)}`;
    }

    function clubHref(p) {
        if (!p || !p.club_id) return "#";
        return `/equipo/${encodeURIComponent(p.club_id)}`;
    }

    function normalizeTab(raw) {
        const clean = String(raw || "").toLowerCase().trim();
        if (clean === "radar") return "radar-subidas";
        return VALID_TABS.has(clean) ? clean : "once-ideal";
    }

    /* ----------------------------------------------------------------------
       1. PESTAÑAS ARIA & PERSISTENCIA URL (?tab=...)
       ---------------------------------------------------------------------- */
    function switchSection(rawSecId, updateUrl = true) {
        const secId = normalizeTab(rawSecId);
        state.activeSection = secId;

        document.querySelectorAll(".gala-tab-btn[data-section]").forEach((btn) => {
            const isSelected = btn.dataset.section === secId;
            btn.classList.toggle("active", isSelected);
            btn.setAttribute("aria-selected", isSelected ? "true" : "false");
            btn.setAttribute("tabindex", isSelected ? "0" : "-1");
        });

        document.querySelectorAll(".premios-section").forEach((sec) => {
            sec.hidden = sec.id !== `section-${secId}`;
        });

        if (secId === "trofeos") {
            const panel = document.getElementById("gala-charts-panel");
            if (panel && !panel.hidden) {
                renderGalaCharts();
            }
        }

        if (updateUrl && window.history && typeof window.history.replaceState === "function") {
            const url = new URL(window.location.href);
            url.searchParams.set("tab", secId);
            window.history.replaceState({}, "", url.toString());
        }
    }

    function bindTabs() {
        const btns = Array.from(document.querySelectorAll(".gala-tab-btn[data-section]"));
        btns.forEach((btn, idx) => {
            btn.addEventListener("click", () => switchSection(btn.dataset.section, true));
            btn.addEventListener("keydown", (e) => {
                let next = null;
                if (e.key === "ArrowRight") next = (idx + 1) % btns.length;
                else if (e.key === "ArrowLeft") next = (idx - 1 + btns.length) % btns.length;
                else if (e.key === "Home") next = 0;
                else if (e.key === "End") next = btns.length - 1;
                if (next !== null) {
                    e.preventDefault();
                    switchSection(btns[next].dataset.section, true);
                    btns[next].focus();
                }
            });
        });
    }

    /* ----------------------------------------------------------------------
       2. CONSTRUCCIÓN DE PAYLOAD TOTS Y NAVEGACIÓN DE JORNADAS
       ---------------------------------------------------------------------- */
    function buildTotsPayload() {
        const totsList = Array.isArray(state.gala.tots) ? state.gala.tots : [];
        let mvpTots = null;
        if (totsList.length > 0) {
            mvpTots = [...totsList].sort((a, b) => {
                const diff = getRating(b) - getRating(a);
                if (Math.abs(diff) > 0.001) return diff;
                return (Number(b.contribucion || 0) - Number(a.contribucion || 0)) ||
                       (Number(b.mvps || 0) - Number(a.mvps || 0));
            })[0];
        }
        return {
            ronda: "Temporada",
            isSeason: true,
            competicion: state.gala.competicion || state.competicion,
            titulares: totsList,
            suplentes: [],
            mvp: mvpTots,
            todos: [...totsList].sort((a, b) => getRating(b) - getRating(a))
        };
    }

    function getOrderedScopes() {
        return [...(state.jornadas || []), "temporada"];
    }

    function updateStepperButtons() {
        const prevBtn = document.getElementById("btn-prev-round");
        const nextBtn = document.getElementById("btn-next-round");
        const scopes = getOrderedScopes();
        const idx = scopes.indexOf(state.ambito);
        if (prevBtn) prevBtn.disabled = idx <= 0;
        if (nextBtn) nextBtn.disabled = idx === -1 || idx >= scopes.length - 1;
    }

    async function cambiarAmbito(ambito, updateUrl = true) {
        state.ambito = ambito;
        const selectEl = document.getElementById("select-ambito");
        if (selectEl && selectEl.value !== ambito) {
            selectEl.value = ambito;
        }
        updateStepperButtons();

        if (updateUrl && window.history && typeof window.history.replaceState === "function") {
            const url = new URL(window.location.href);
            url.searchParams.set("comp", state.competicion);
            url.searchParams.set("j", ambito);
            window.history.replaceState({}, "", url.toString());
        }

        const badge = document.getElementById("badge-fecha-activa");
        if (ambito === "temporada") {
            if (badge) badge.textContent = "Temporada Completa (TOTS)";
            const totsPayload = buildTotsPayload();
            state.totw = totsPayload;
            renderOnceIdeal(totsPayload);
            return;
        }

        if (badge) badge.textContent = `Jornada ${ambito.replace(/^J/i, "")}`;
        const overlay = document.getElementById("pitch-loading");
        if (overlay) overlay.hidden = false;

        try {
            const resp = await fetch(`/api/premios/once?comp=${encodeURIComponent(state.competicion)}&ronda=${encodeURIComponent(ambito)}`);
            const data = await resp.json();
            if (data.status === "ok" && data.totw) {
                state.totw = data.totw;
                renderOnceIdeal(data.totw);
            }
        } catch (err) {
            console.error("Error al cargar Once de Jornada:", err);
        } finally {
            if (overlay) overlay.hidden = true;
        }
    }

    /* ----------------------------------------------------------------------
       3. RENDER PIZARRA 2D, MVP SPOTLIGHT, BANQUILLO Y TOP 25
       ---------------------------------------------------------------------- */
    function formatStatPill(p, isSeason) {
        if (p.pos === "GK") {
            return `${p.paradas || 0} Paradas`;
        }
        if (p.goles > 0 && p.asistencias > 0) {
            return `${p.goles}G · ${p.asistencias}A`;
        }
        if (p.goles > 0) {
            return isSeason ? `${p.goles} Goles` : (p.goles === 1 ? "1 Gol" : `${p.goles} Goles`);
        }
        if (p.asistencias > 0) {
            return `${p.asistencias} Asist.`;
        }
        if ((p.entradas || 0) > 0) {
            return `${p.entradas} Entr.`;
        }
        return `${p.pases_clave || 0} P.Clave`;
    }

    function renderOnceIdeal(totw) {
        const pitchLayer = document.getElementById("pitch-players-layer");
        if (!pitchLayer) return;

        const isSeason = Boolean(totw.isSeason || state.ambito === "temporada");
        const titulares = Array.isArray(totw.titulares) ? totw.titulares : [];
        const mvpName = totw.mvp ? totw.mvp.nombre : "";

        if (!titulares.length) {
            pitchLayer.innerHTML = `<div class="prem-empty-state" style="position:absolute; inset:auto 24px; top:45%;">No hay datos disponibles para esta selección.</div>`;
        } else {
            pitchLayer.innerHTML = titulares.map((p) => {
                const rVal = getRating(p);
                const isGold = rVal >= (isSeason ? 8.0 : 9.0);
                const isMvp = Boolean(mvpName && p.nombre === mvpName);
                const safeX = Math.max(13, Math.min(87, Number(p.x || 50)));
                const safeY = Math.max(11, Math.min(89, Number(p.y || 50)));
                const statPill = formatStatPill(p, isSeason);
                const posLabel = escapeHtml(p.pos_label || p.pos || "");

                return `
                    <button type="button"
                            class="player-token ${isMvp ? "is-mvp" : ""}"
                            data-player-name="${escapeHtml(p.nombre)}"
                            style="left: ${safeX}%; top: ${safeY}%;"
                            title="${escapeHtml(p.nombre_clean)} (${escapeHtml(p.club_nombre)}) • Nota: ${rVal.toFixed(1)}">
                        <div class="token-avatar-wrap">
                            <img src="${escapeHtml(p.foto)}"
                                 class="token-avatar"
                                 alt="${escapeHtml(p.nombre_clean)}"
                                 onerror="this.onerror=null;this.src='/static/jugadores/default.png'">
                            <img src="${escapeHtml(p.club_escudo)}"
                                 class="token-crest"
                                 alt="${escapeHtml(p.club_nombre)}"
                                 onerror="this.onerror=null;this.src='/static/escudos/default.png'">
                            <span class="token-rating-pill ${isGold ? "gold" : ""}">${rVal.toFixed(1)}</span>
                            <span class="token-pos-pill">${posLabel}</span>
                        </div>
                        <div class="token-info-card">
                            <div class="token-name">${escapeHtml(p.nombre_clean)}</div>
                            <div class="token-stat-badge">${escapeHtml(statPill)}</div>
                        </div>
                    </button>
                `;
            }).join("");
        }

        // Tarjeta MVP
        const mvp = totw.mvp;
        const mvpTagEl = document.getElementById("mvp-tag-label");
        if (mvpTagEl) {
            mvpTagEl.textContent = isSeason ? "MVP de la Temporada (TOTS)" : "MVP de la Fecha";
        }

        if (mvp) {
            const mvpPhoto = document.getElementById("mvp-photo");
            const mvpNameEl = document.getElementById("mvp-name");
            const mvpClubLink = document.getElementById("mvp-club-link");
            const mvpClubName = document.getElementById("mvp-club-name");
            const mvpCrest = document.getElementById("mvp-crest");
            const mvpRating = document.getElementById("mvp-rating");
            const mvpPos = document.getElementById("mvp-pos-badge");
            const mvpSubLine = document.getElementById("mvp-match-line");

            if (mvpPhoto) mvpPhoto.src = mvp.foto || "/static/jugadores/default.png";
            if (mvpNameEl) {
                mvpNameEl.textContent = mvp.nombre_clean || "-";
                mvpNameEl.href = playerHref(mvp);
            }
            if (mvpClubLink) mvpClubLink.href = clubHref(mvp);
            if (mvpClubName) mvpClubName.textContent = mvp.club_nombre || "-";
            if (mvpCrest) mvpCrest.src = mvp.club_escudo || "/static/escudos/default.png";
            if (mvpRating) mvpRating.textContent = `⭐ ${getRating(mvp).toFixed(1)}`;
            if (mvpPos) mvpPos.textContent = mvp.pos || "-";
            if (mvpSubLine) {
                mvpSubLine.textContent = isSeason
                    ? `${mvp.pj || 0} PJ disputados • ${mvp.mvps || 0} MVP de partido`
                    : (mvp.rival ? `vs ${mvp.rival} (${mvp.marcador || "-"})` : "Actuación destacada");
            }

            const setCell = (idx, lbl, val) => {
                const l = document.getElementById(`mvp-lbl-${idx}`);
                const v = document.getElementById(`mvp-stat-${idx}`);
                if (l) l.textContent = lbl;
                if (v) v.textContent = String(val);
            };

            if (isSeason) {
                if (mvp.pos === "GK") {
                    setCell(1, "Paradas", mvp.paradas || 0);
                    setCell(2, "Imbatidos", mvp.clean_sheets || 0);
                    setCell(3, "Cociente", Number(mvp.promedio_encajados || 0).toFixed(2));
                    setCell(4, "Minutos", `${mvp.minutos || 0}'`);
                } else {
                    setCell(1, "Goles", mvp.goles || 0);
                    setCell(2, "Asistencias", mvp.asistencias || 0);
                    setCell(3, (mvp.pos === "DF" || mvp.pos === "DM") ? "Entradas" : "Pases Clave",
                        (mvp.pos === "DF" || mvp.pos === "DM") ? (mvp.entradas || 0) : (mvp.pases_clave || 0));
                    setCell(4, "Minutos", `${mvp.minutos || 0}'`);
                }
            } else {
                if (mvp.pos === "GK") {
                    setCell(1, "Paradas", mvp.paradas || 0);
                    setCell(2, "Marcador", mvp.marcador || "-");
                    setCell(3, "Pases Clave", mvp.pases_clave || 0);
                    setCell(4, "Minutos", `${mvp.minutos || 90}'`);
                } else {
                    setCell(1, "Goles", mvp.goles || 0);
                    setCell(2, "Asistencias", mvp.asistencias || 0);
                    setCell(3, (mvp.pos === "DF" || mvp.pos === "DM") ? "Entradas" : "Tiros",
                        (mvp.pos === "DF" || mvp.pos === "DM") ? (mvp.entradas || 0) : (mvp.tiros || 0));
                    setCell(4, "Minutos", `${mvp.minutos || 90}'`);
                }
            }

            const detailBtn = document.getElementById("btn-mvp-detail");
            if (detailBtn) {
                detailBtn.onclick = () => mostrarDetalleJugador(mvp.nombre);
            }
        }

        // Banquillo de Honor
        const benchList = document.getElementById("bench-list");
        if (benchList) {
            const suplentes = Array.isArray(totw.suplentes) ? totw.suplentes : [];
            if (!suplentes.length) {
                benchList.innerHTML = `<div class="prem-empty-state" style="padding:14px 10px; font-size:0.78rem;">
                    ${isSeason ? "En el Once de Oro (TOTS) figuran los 11 mejores titulares de la temporada." : "Sin suplentes registrados en esta fecha."}
                </div>`;
            } else {
                benchList.innerHTML = suplentes.map((s) => `
                    <button type="button" class="bench-item" data-player-name="${escapeHtml(s.nombre)}">
                        <div class="bench-item-left">
                            <img src="${escapeHtml(s.foto)}"
                                 class="bench-avatar"
                                 alt="${escapeHtml(s.nombre_clean)}"
                                 onerror="this.onerror=null;this.src='/static/jugadores/default.png'">
                            <div style="min-width:0;">
                                <div class="bench-name">${escapeHtml(s.nombre_clean)}</div>
                                <div class="bench-role">${escapeHtml(s.sub_role || s.pos)} • ${escapeHtml(s.club_nombre)}</div>
                            </div>
                        </div>
                        <span class="bench-rating">⭐ ${getRating(s).toFixed(1)}</span>
                    </button>
                `).join("");
            }
        }

        renderTop25Table();
    }

    function getActiveTop25List() {
        const todos = Array.isArray(state.totw.todos) ? state.totw.todos : [];
        if (todos.length) return todos;
        const titulares = Array.isArray(state.totw.titulares) ? state.totw.titulares : [];
        return [...titulares].sort((a, b) => getRating(b) - getRating(a));
    }

    function renderTop25Table() {
        const tbody = document.getElementById("top25-tbody");
        const titleEl = document.getElementById("top25-title-text");
        const emptyEl = document.getElementById("top25-empty");
        if (!tbody) return;

        const isSeason = Boolean(state.totw.isSeason || state.ambito === "temporada");
        if (titleEl) {
            titleEl.textContent = isSeason
                ? "Desglose del Once Ideal de la Temporada (TOTS)"
                : `Top ${getActiveTop25List().length} Actuaciones de la Jornada`;
        }

        const q = normalizeText(state.top25Query);
        const posFilter = state.top25Pos;

        const filtered = getActiveTop25List().filter((p) => {
            const pPos = (p.pos || "").toUpperCase();
            let posOk = true;
            if (posFilter === "DF") posOk = pPos === "DF" || pPos === "DM";
            else if (posFilter === "MF") posOk = pPos === "MF" || pPos === "AM";
            else if (posFilter !== "all") posOk = pPos === posFilter;

            const hay = normalizeText(`${p.nombre_clean} ${p.club_nombre} ${p.rival || ""}`);
            return posOk && (!q || hay.includes(q));
        });

        if (emptyEl) emptyEl.hidden = filtered.length > 0;
        if (!filtered.length) {
            tbody.innerHTML = "";
            return;
        }

        tbody.innerHTML = filtered.map((p, idx) => {
            const rankCls = idx === 0 ? "rank-gold" : (idx === 1 ? "rank-silver" : (idx === 2 ? "rank-bronze" : ""));
            const matchCol = isSeason
                ? `<span style="color:#94a3b8;">${p.pj || 0} PJ</span>`
                : `<span style="color:#cbd5e1;">vs ${escapeHtml(p.rival || "-")}</span> <strong style="color:#ffffff;">${escapeHtml(p.marcador || "")}</strong>`;
            return `
                <tr>
                    <td><span class="award-rank-num ${rankCls}">${idx + 1}</span></td>
                    <td>
                        <div class="player-row-cell">
                            <img src="${escapeHtml(p.foto)}" class="player-row-avatar" alt="${escapeHtml(p.nombre_clean)}" onerror="this.onerror=null;this.src='/static/jugadores/default.png'">
                            <div>
                                <a href="${playerHref(p)}" class="player-row-link">${escapeHtml(p.nombre_clean)}</a>
                                <div class="club-mini-row">
                                    <img src="${escapeHtml(p.club_escudo)}" alt="${escapeHtml(p.club_nombre)}" onerror="this.onerror=null;this.src='/static/escudos/default.png'">
                                    <a href="${clubHref(p)}">${escapeHtml(p.club_nombre)}</a>
                                </div>
                            </div>
                        </div>
                    </td>
                    <td><span class="badge bg-dark border border-secondary">${escapeHtml(p.pos)}</span></td>
                    <td>${matchCol}</td>
                    <td>${p.goles || 0}</td>
                    <td>${p.asistencias || 0}</td>
                    <td>${p.pos === "GK" ? `${p.paradas || 0} Par` : `${p.entradas || 0} Ktk`}</td>
                    <td><strong class="text-warning">⭐ ${getRating(p).toFixed(1)}</strong></td>
                    <td>
                        <button type="button" class="btn-prem-tool" style="padding:4px 9px;font-size:0.72rem;" data-player-name="${escapeHtml(p.nombre)}">
                            <i class="fa-solid fa-eye"></i> Ficha
                        </button>
                    </td>
                </tr>
            `;
        }).join("");
    }

    /* ----------------------------------------------------------------------
       4. MODAL INSPECTOR DE JUGADOR
       ---------------------------------------------------------------------- */
    function findPlayerByName(nombre) {
        const pools = [
            ...(state.totw.titulares || []),
            ...(state.totw.suplentes || []),
            ...(state.totw.todos || []),
            ...(state.gala.tots || [])
        ];
        return pools.find((p) => p && p.nombre === nombre) || null;
    }

    function mostrarDetalleJugador(nombre) {
        const player = findPlayerByName(nombre);
        const modalBackdrop = document.getElementById("player-detail-modal");
        if (!player || !modalBackdrop) return;

        lastFocusedBeforeModal = document.activeElement;
        const isSeason = Boolean(state.totw.isSeason || state.ambito === "temporada");

        const setText = (id, txt) => {
            const el = document.getElementById(id);
            if (el) el.textContent = txt;
        };

        const photo = document.getElementById("modal-player-photo");
        const crest = document.getElementById("modal-club-crest");
        if (photo) photo.src = player.foto || "/static/jugadores/default.png";
        if (crest) crest.src = player.club_escudo || "/static/escudos/default.png";

        setText("modal-player-name", player.nombre_clean || "-");
        setText("modal-club-name", player.club_nombre || "-");
        setText("modal-player-pos", `${player.pos_label || player.pos || "-"} • ${player.edad || "-"} años`);
        setText("modal-player-rating", `⭐ ${getRating(player).toFixed(1)}`);
        setText("modal-context-line", isSeason
            ? `Balance Temporada • ${player.pj || 0} partidos oficiales`
            : `Partido vs ${player.rival || "-"} (${player.marcador || "-"})`
        );

        const statsContainer = document.getElementById("modal-stats-grid");
        if (statsContainer) {
            const cells = [
                { lbl: "Minutos", val: `${player.minutos || 0}'` },
                { lbl: "Goles", val: player.goles || 0 },
                { lbl: "Asistencias", val: player.asistencias || 0 },
                { lbl: player.pos === "GK" ? "Paradas" : "Tiros", val: player.pos === "GK" ? (player.paradas || 0) : (player.tiros || 0) },
                { lbl: "Pases Clave", val: player.pases_clave || 0 },
                { lbl: "Entradas", val: player.entradas || 0 },
                { lbl: "Amarillas", val: player.amarillas || 0 },
                { lbl: "Rojas", val: player.rojas || 0 }
            ];
            statsContainer.innerHTML = cells.map((c) => `
                <div class="mvp-stat-cell">
                    <div class="msc-val">${escapeHtml(c.val)}</div>
                    <div class="msc-lbl">${escapeHtml(c.lbl)}</div>
                </div>
            `).join("");
        }

        const profileLink = document.getElementById("modal-link-player");
        const clubLink = document.getElementById("modal-link-club");
        if (profileLink) profileLink.href = playerHref(player);
        if (clubLink) clubLink.href = clubHref(player);

        modalBackdrop.hidden = false;
        const closeBtn = document.getElementById("modal-close-btn");
        if (closeBtn) closeBtn.focus();
    }

    function closePlayerModal() {
        const modalBackdrop = document.getElementById("player-detail-modal");
        if (modalBackdrop && !modalBackdrop.hidden) {
            modalBackdrop.hidden = true;
            if (lastFocusedBeforeModal && typeof lastFocusedBeforeModal.focus === "function") {
                lastFocusedBeforeModal.focus();
            }
        }
    }

    /* ----------------------------------------------------------------------
       5. GALA DE TROFEOS, PODIUM STRIP, TABLAS Y RADAR
       ---------------------------------------------------------------------- */
    function renderPlayerCellHtml(p) {
        return `
            <div class="player-row-cell">
                <img src="${escapeHtml(p.foto)}" class="player-row-avatar" alt="${escapeHtml(p.nombre_clean)}" onerror="this.onerror=null;this.src='/static/jugadores/default.png'">
                <div>
                    <a href="${playerHref(p)}" class="player-row-link">${escapeHtml(p.nombre_clean)}</a>
                    <div class="club-mini-row">
                        <img src="${escapeHtml(p.club_escudo)}" alt="${escapeHtml(p.club_nombre)}" onerror="this.onerror=null;this.src='/static/escudos/default.png'">
                        <a href="${clubHref(p)}">${escapeHtml(p.club_nombre)}</a>
                    </div>
                </div>
            </div>
        `;
    }

    function podiumBadge(idx) {
        const cls = idx === 0 ? "rank-gold" : (idx === 1 ? "rank-silver" : (idx === 2 ? "rank-bronze" : ""));
        return `<span class="award-rank-num ${cls}">${idx + 1}</span>`;
    }

    function renderLeadersStrip(g) {
        const strip = document.getElementById("trophies-leaders-strip");
        if (!strip) return;

        const defs = [
            { title: "Líder Zamora", icon: "fa-mitten", color: "#fbbf24", item: (g.zamora || [])[0], stat: (p) => `${Number(p.promedio_encajados || 0).toFixed(2)} GC/PJ` },
            { title: "Líder Pichichi", icon: "fa-futbol", color: "#f43f5e", item: (g.pichichi || [])[0], stat: (p) => `${p.goles || 0} Goles` },
            { title: "Máx. Asistente", icon: "fa-wand-magic-sparkles", color: "#38bdf8", item: (g.asistentes || [])[0], stat: (p) => `${p.asistencias || 0} Asistencias` },
            { title: "Golden Boy", icon: "fa-star", color: "#22d3ee", item: (g.golden_boy || [])[0], stat: (p) => `${p.contribucion || 0} G+A (Sub-${p.edad || 21})` },
            { title: "Veteranazo", icon: "fa-award", color: "#a78bfa", item: (g.veteranazos || [])[0], stat: (p) => `${p.contribucion || 0} G+A (${p.edad || 30}+)` }
        ];

        strip.innerHTML = defs.map((d) => {
            if (!d.item) {
                return `
                    <div class="leader-spotlight-mini" style="--award-accent: ${d.color};">
                        <span class="leader-mini-cat"><i class="fa-solid ${d.icon}"></i> ${d.title}</span>
                        <div style="color:#94a3b8; font-size:0.78rem;">Sin aspirantes aún</div>
                    </div>
                `;
            }
            const p = d.item;
            return `
                <a href="${playerHref(p)}" class="leader-spotlight-mini" style="--award-accent: ${d.color};">
                    <span class="leader-mini-cat"><i class="fa-solid ${d.icon}"></i> ${d.title}</span>
                    <div class="leader-mini-person">
                        <img src="${escapeHtml(p.foto)}" class="leader-mini-avatar" alt="${escapeHtml(p.nombre_clean)}" onerror="this.onerror=null;this.src='/static/jugadores/default.png'">
                        <div style="min-width:0;">
                            <div class="leader-mini-name">${escapeHtml(p.nombre_clean)}</div>
                            <div class="leader-mini-club">
                                <img src="${escapeHtml(p.club_escudo)}" alt="${escapeHtml(p.club_nombre)}" onerror="this.onerror=null;this.src='/static/escudos/default.png'">
                                <span>${escapeHtml(p.club_nombre)}</span>
                            </div>
                        </div>
                    </div>
                    <div class="leader-mini-stat">${escapeHtml(d.stat(p))}</div>
                </a>
            `;
        }).join("");
    }

    function renderGala(g) {
        renderLeadersStrip(g);

        const setBody = (selector, rows, mapFn, colCount) => {
            const tb = document.querySelector(`${selector} tbody`);
            if (!tb) return;
            if (!rows || !rows.length) {
                tb.innerHTML = `<tr><td colspan="${colCount}" style="text-align:center; color:#94a3b8; padding:18px;">Sin registros suficientes todavía.</td></tr>`;
                return;
            }
            tb.innerHTML = rows.map(mapFn).join("");
        };

        // 1. ZAMORA (con Paradas desbloqueadas)
        setBody("#table-zamora", g.zamora || [], (p, idx) => `
            <tr>
                <td>${podiumBadge(idx)}</td>
                <td>${renderPlayerCellHtml(p)}</td>
                <td>${p.pj}</td>
                <td>${p.goles_encajados}</td>
                <td>${p.paradas || 0}</td>
                <td><b class="text-warning">${Number(p.promedio_encajados || 0).toFixed(2)}</b></td>
                <td>${p.clean_sheets}</td>
            </tr>
        `, 7);

        // 2. PICHICHI
        setBody("#table-pichichi", g.pichichi || [], (p, idx) => `
            <tr>
                <td>${podiumBadge(idx)}</td>
                <td>${renderPlayerCellHtml(p)}</td>
                <td>${p.pj}</td>
                <td><b class="text-danger" style="font-size:0.95rem;">${p.goles}</b></td>
                <td>${Number(p.goles_por_90 || 0).toFixed(2)}</td>
                <td>${Number(p.efectividad || 0).toFixed(1)}%</td>
            </tr>
        `, 6);

        // 3. ASISTENTES
        setBody("#table-asistentes", g.asistentes || [], (p, idx) => `
            <tr>
                <td>${podiumBadge(idx)}</td>
                <td>${renderPlayerCellHtml(p)}</td>
                <td>${p.pj}</td>
                <td><b class="text-info" style="font-size:0.95rem;">${p.asistencias}</b></td>
                <td>${p.pases_clave}</td>
                <td>${Number(p.asist_por_90 || 0).toFixed(2)}</td>
            </tr>
        `, 6);

        // 4. GOLDEN BOY (ahora con Oro/Plata/Bronce completo)
        setBody("#table-golden-boy", g.golden_boy || [], (p, idx) => `
            <tr>
                <td>${podiumBadge(idx)}</td>
                <td>${renderPlayerCellHtml(p)}</td>
                <td>${p.edad}</td>
                <td>${p.pj}</td>
                <td><b>${p.contribucion}</b></td>
                <td>⭐ ${Number(p.rating_medio || 0).toFixed(2)}</td>
            </tr>
        `, 6);

        // 5. VETERANAZO (ahora con Oro/Plata/Bronce completo)
        setBody("#table-veteranazo", g.veteranazos || [], (p, idx) => `
            <tr>
                <td>${podiumBadge(idx)}</td>
                <td>${renderPlayerCellHtml(p)}</td>
                <td>${p.edad}</td>
                <td>${p.pj}</td>
                <td><b>${p.contribucion}</b></td>
                <td>⭐ ${Number(p.rating_medio || 0).toFixed(2)}</td>
            </tr>
        `, 6);

        renderRadarItems();
    }

    /* ----------------------------------------------------------------------
       6. RADAR DE SUBIDAS INMINENTES
       ---------------------------------------------------------------------- */
    function getFilteredRadarItems() {
        const list = Array.isArray(state.gala.subidas_inminentes) ? state.gala.subidas_inminentes : [];
        const q = normalizeText(state.radarQuery);
        return list.filter((s) => {
            const skillOk = state.radarSkill === "all" || (s.stat_label || "").startsWith(state.radarSkill);
            const hay = normalizeText(`${s.nombre_clean} ${s.club_nombre} ${s.stat_label}`);
            return skillOk && (!q || hay.includes(q));
        });
    }

    function renderRadarItems() {
        const container = document.getElementById("radar-items-container");
        const emptyEl = document.getElementById("radar-empty");
        const badgeEl = document.getElementById("radar-match-count");
        if (!container) return;

        const total = (state.gala.subidas_inminentes || []).length;
        const filtered = getFilteredRadarItems();
        if (badgeEl) badgeEl.textContent = `${filtered.length} de ${total} jugadores`;
        if (emptyEl) emptyEl.hidden = filtered.length > 0;

        if (!filtered.length) {
            container.innerHTML = "";
            return;
        }

        container.innerHTML = filtered.map((s) => {
            const pct = Math.max(0, Math.min(100, Number(s.progreso_pct || ((s.puntos / 1000) * 100))));
            const imminentCls = Number(s.faltan || 999) <= 25 ? "is-imminent" : "";
            return `
                <article class="radar-item ${imminentCls}">
                    <div class="radar-item-top">
                        <div class="radar-item-left">
                            <img src="${escapeHtml(s.foto)}" class="radar-avatar" alt="${escapeHtml(s.nombre_clean)}" onerror="this.onerror=null;this.src='/static/jugadores/default.png'">
                            <div style="min-width:0;">
                                <a href="${playerHref(s)}" class="radar-player-name">${escapeHtml(s.nombre_clean)}</a>
                                <div class="radar-team">
                                    <img src="${escapeHtml(s.club_escudo)}" alt="${escapeHtml(s.club_nombre)}" onerror="this.onerror=null;this.src='/static/escudos/default.png'">
                                    <span>${escapeHtml(s.stat_label)} • ${escapeHtml(s.club_nombre)}</span>
                                </div>
                            </div>
                        </div>
                        <div class="radar-progress-wrap">
                            <div class="radar-points">${s.puntos} <span style="font-size:0.65rem; color:#94a3b8;">/ 1000</span></div>
                            <div class="radar-faltan-pill">¡Faltan ${s.faltan} pts!</div>
                        </div>
                    </div>
                    <div class="radar-bar-track" aria-label="Progreso ${pct.toFixed(1)}%">
                        <div class="radar-bar-fill" style="width: ${pct.toFixed(1)}%;"></div>
                    </div>
                </article>
            `;
        }).join("");
    }

    /* ----------------------------------------------------------------------
       7. GRÁFICOS CHART.JS 4.4.1 (CARRERA PICHICHI + DUELO GENERACIONAL)
       ---------------------------------------------------------------------- */
    function renderGalaCharts() {
        if (typeof window.Chart === "undefined") return;

        const c1 = document.getElementById("chart-pichichi-race");
        if (c1) {
            if (chartsInstances.pichichi) chartsInstances.pichichi.destroy();
            const topPich = (state.gala.pichichi || []).slice(0, 8);
            chartsInstances.pichichi = new window.Chart(c1.getContext("2d"), {
                type: "bar",
                data: {
                    labels: topPich.map((p) => p.nombre_clean),
                    datasets: [
                        { label: "Goles", data: topPich.map((p) => p.goles || 0), backgroundColor: "#e11d48", borderRadius: 4 },
                        { label: "Asistencias", data: topPich.map((p) => p.asistencias || 0), backgroundColor: "#38bdf8", borderRadius: 4 }
                    ]
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { position: "bottom", labels: { color: "#cbd5e1", boxWidth: 12, font: { family: "Inter", size: 11, weight: "700" } } }
                    },
                    scales: {
                        x: { stacked: true, ticks: { stepSize: 2, color: "#94a3b8" }, grid: { color: "rgba(148,163,184,0.12)" } },
                        y: { stacked: true, ticks: { color: "#f8fafc", font: { family: "Inter", weight: "700", size: 11 } }, grid: { display: false } }
                    }
                }
            });
        }

        const c2 = document.getElementById("chart-generational-duel");
        if (c2) {
            if (chartsInstances.generational) chartsInstances.generational.destroy();
            const gb = (state.gala.golden_boy || []).slice(0, 4).map((p) => ({
                label: `${p.nombre_clean} (${p.edad})`,
                contrib: p.contribucion || 0,
                color: "#38bdf8"
            }));
            const vet = (state.gala.veteranazos || []).slice(0, 4).map((p) => ({
                label: `${p.nombre_clean} (${p.edad})`,
                contrib: p.contribucion || 0,
                color: "#a78bfa"
            }));
            const combined = [...gb, ...vet];
            chartsInstances.generational = new window.Chart(c2.getContext("2d"), {
                type: "bar",
                data: {
                    labels: combined.map((x) => x.label),
                    datasets: [{
                        label: "Contribución G+A (Azul: Sub-21 | Violeta: 30+)",
                        data: combined.map((x) => x.contrib),
                        backgroundColor: combined.map((x) => x.color),
                        borderRadius: 5
                    }]
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    },
                    scales: {
                        x: { ticks: { stepSize: 2, color: "#94a3b8" }, grid: { color: "rgba(148,163,184,0.12)" } },
                        y: { ticks: { color: "#f8fafc", font: { family: "Inter", weight: "700", size: 11 } }, grid: { display: false } }
                    }
                }
            });
        }
    }

    /* ----------------------------------------------------------------------
       8. EXPORTACIÓN CSV
       ---------------------------------------------------------------------- */
    function downloadCsv(filename, rows) {
        const csv = "\uFEFF" + rows
            .map((line) => line.map((c) => `"${String(c ?? "").replace(/"/g, '""')}"`).join(","))
            .join("\r\n");
        const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
    }

    function exportTotwCsv() {
        const list = getActiveTop25List();
        const rows = [["PosRank", "Jugador", "Club", "Pos", "Min", "Goles", "Asistencias", "Paradas", "Entradas", "Nota"]];
        list.forEach((p, idx) => {
            rows.push([idx + 1, p.nombre_clean, p.club_nombre, p.pos, p.minutos, p.goles, p.asistencias, p.paradas, p.entradas, getRating(p).toFixed(2)]);
        });
        downloadCsv(`esms_premios_${state.competicion}_${state.ambito}.csv`, rows);
    }

    function exportGalaCsv() {
        const rows = [["Trofeo", "Puesto", "Jugador", "Club", "PJ", "ValorPrincipal", "Secundario"]];
        const add = (label, arr, mainFn, secFn) => {
            (arr || []).forEach((p, idx) => rows.push([label, idx + 1, p.nombre_clean, p.club_nombre, p.pj, mainFn(p), secFn(p)]));
        };
        add("Zamora", state.gala.zamora, (p) => `${Number(p.promedio_encajados || 0).toFixed(2)} GC/PJ`, (p) => `${p.paradas || 0} Paradas`);
        add("Pichichi", state.gala.pichichi, (p) => `${p.goles} Goles`, (p) => `${Number(p.goles_por_90 || 0).toFixed(2)} G/90`);
        add("Asistentes", state.gala.asistentes, (p) => `${p.asistencias} Asist`, (p) => `${p.pases_clave || 0} P.Clave`);
        add("Golden Boy", state.gala.golden_boy, (p) => `${p.contribucion} G+A`, (p) => `Rating ${Number(p.rating_medio || 0).toFixed(2)}`);
        add("Veteranazo", state.gala.veteranazos, (p) => `${p.contribucion} G+A`, (p) => `Rating ${Number(p.rating_medio || 0).toFixed(2)}`);
        downloadCsv(`esms_trofeos_${state.competicion}.csv`, rows);
    }

    function exportRadarCsv() {
        const list = getFilteredRadarItems();
        const rows = [["Jugador", "Club", "Habilidad", "Puntos", "Faltan", "ProgresoPct"]];
        list.forEach((s) => rows.push([s.nombre_clean, s.club_nombre, s.stat_label, s.puntos, s.faltan, s.progreso_pct]));
        downloadCsv(`esms_radar_subidas_${state.competicion}.csv`, rows);
    }

    /* ----------------------------------------------------------------------
       9. BINDINGS E INICIALIZACIÓN
       ---------------------------------------------------------------------- */
    function bindControls() {
        const compSel = document.getElementById("select-competicion");
        if (compSel) {
            compSel.addEventListener("change", () => {
                window.location.href = `/premios?comp=${encodeURIComponent(compSel.value)}`;
            });
        }

        const ambSel = document.getElementById("select-ambito");
        if (ambSel) {
            ambSel.addEventListener("change", () => cambiarAmbito(ambSel.value, true));
        }

        const prevBtn = document.getElementById("btn-prev-round");
        const nextBtn = document.getElementById("btn-next-round");
        if (prevBtn) {
            prevBtn.addEventListener("click", () => {
                const scopes = getOrderedScopes();
                const i = scopes.indexOf(state.ambito);
                if (i > 0) cambiarAmbito(scopes[i - 1], true);
            });
        }
        if (nextBtn) {
            nextBtn.addEventListener("click", () => {
                const scopes = getOrderedScopes();
                const i = scopes.indexOf(state.ambito);
                if (i >= 0 && i < scopes.length - 1) cambiarAmbito(scopes[i + 1], true);
            });
        }

        // Delegación de clics para tokens del campo, banquillo y botones de ficha
        document.addEventListener("click", (e) => {
            const target = e.target.closest("[data-player-name]");
            if (target && target.dataset.playerName) {
                mostrarDetalleJugador(target.dataset.playerName);
            }
        });

        // Filtros Top 25
        document.querySelectorAll(".prem-filter-pill[data-top25-pos]").forEach((btn) => {
            btn.addEventListener("click", () => {
                state.top25Pos = btn.dataset.top25Pos || "all";
                document.querySelectorAll(".prem-filter-pill[data-top25-pos]").forEach((b) => {
                    b.classList.toggle("active", b === btn);
                });
                renderTop25Table();
            });
        });

        const top25Search = document.getElementById("top25-search");
        if (top25Search) {
            top25Search.addEventListener("input", () => {
                state.top25Query = top25Search.value;
                renderTop25Table();
            });
        }

        // Filtros Radar
        document.querySelectorAll(".prem-filter-pill[data-radar-skill]").forEach((btn) => {
            btn.addEventListener("click", () => {
                state.radarSkill = btn.dataset.radarSkill || "all";
                document.querySelectorAll(".prem-filter-pill[data-radar-skill]").forEach((b) => {
                    b.classList.toggle("active", b === btn);
                });
                renderRadarItems();
            });
        });

        const radarSearch = document.getElementById("radar-search");
        if (radarSearch) {
            radarSearch.addEventListener("input", () => {
                state.radarQuery = radarSearch.value;
                renderRadarItems();
            });
        }

        // Toggle Gráficos Gala
        const chartToggleBtn = document.getElementById("btn-toggle-gala-charts");
        const chartPanel = document.getElementById("gala-charts-panel");
        if (chartToggleBtn && chartPanel) {
            chartToggleBtn.addEventListener("click", () => {
                const opening = chartPanel.hidden;
                chartPanel.hidden = !opening;
                chartToggleBtn.classList.toggle("active", opening);
                chartToggleBtn.setAttribute("aria-expanded", opening ? "true" : "false");
                if (opening) renderGalaCharts();
            });
        }

        // Exportación CSV
        const btnExpTotw = document.getElementById("btn-export-totw-csv");
        const btnExpGala = document.getElementById("btn-export-gala-csv");
        const btnExpRadar = document.getElementById("btn-export-radar-csv");
        if (btnExpTotw) btnExpTotw.addEventListener("click", exportTotwCsv);
        if (btnExpGala) btnExpGala.addEventListener("click", exportGalaCsv);
        if (btnExpRadar) btnExpRadar.addEventListener("click", exportRadarCsv);

        // Modal close & Escape
        const modalBackdrop = document.getElementById("player-detail-modal");
        const closeBtn = document.getElementById("modal-close-btn");
        if (closeBtn) closeBtn.addEventListener("click", closePlayerModal);
        if (modalBackdrop) {
            modalBackdrop.addEventListener("click", (e) => {
                if (e.target === modalBackdrop) closePlayerModal();
            });
        }
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") closePlayerModal();
        });
    }

    // Compatibilidad global por si alguna referencia heredada llama mostrarDetalleJugador
    window.mostrarDetalleJugador = mostrarDetalleJugador;
    window.cambiarCompeticion = (comp) => {
        window.location.href = `/premios?comp=${encodeURIComponent(comp)}`;
    };
    window.cambiarAmbito = (ambito) => cambiarAmbito(ambito, true);
    window.switchSection = (secId, btn) => switchSection(secId, true);

    document.addEventListener("DOMContentLoaded", () => {
        const bootEl = document.getElementById("premios-bootstrap-data");
        if (bootEl) {
            try {
                const parsed = JSON.parse(bootEl.textContent || "{}");
                state.competicion = parsed.competicion || "primera";
                state.ambito = parsed.ambito || "J1";
                state.jornadas = Array.isArray(parsed.jornadas) ? parsed.jornadas : [];
                state.totw = parsed.totw || state.totw;
                state.gala = parsed.gala || {};
            } catch (err) {
                console.error("Error parsing premios bootstrap JSON:", err);
            }
        }

        bindTabs();
        bindControls();
        renderGala(state.gala);

        if (state.ambito === "temporada") {
            cambiarAmbito("temporada", false);
        } else {
            updateStepperButtons();
            renderOnceIdeal(state.totw);
        }

        const params = new URLSearchParams(window.location.search);
        const tabParam = params.get("tab") || "once-ideal";
        switchSection(tabParam, false);
    });
})();

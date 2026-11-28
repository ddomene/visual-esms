/* ==========================================================================
   Visual ESMS — CALCULADORA & PROYECTOR DE LIGA (static/calculadora_liga.js)
   Modularización completa: Simulador Run-In, Veredicto, Monte Carlo + Chart.js,
   Validación H2H con servidor, Matriz SoS filtrable, Slots A/B/C y Exportación CSV.
   ========================================================================== */

(() => {
    "use strict";

    const FALLBACK_CREST_URI =
        "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 36 36'%3E%3Cpath d='M18 3L5 8v9c0 8.2 5.6 13.7 13 16 7.4-2.3 13-7.8 13-16V8L18 3z' fill='%23e2e8f0' stroke='%2394a3b8' stroke-width='2'/%3E%3Cpath d='M18 7l-9 3.5V17c0 6.1 4 10.3 9 12.1V7z' fill='%23cbd5e1'/%3E%3C/svg%3E";

    function escapeHtml(str) {
        return String(str == null ? "" : str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function applyCrestFallback(imgEl) {
        if (!imgEl || imgEl.dataset.fallbackApplied === "1") return;
        imgEl.dataset.fallbackApplied = "1";
        imgEl.src = FALLBACK_CREST_URI;
    }

    document.addEventListener("error", (ev) => {
        const target = ev.target;
        if (target && target.tagName === "IMG" && target.dataset.crest !== undefined) {
            applyCrestFallback(target);
        }
    }, true);

    function mostrarToast(mensaje, tipo = "info") {
        const container = document.getElementById("calc-toast-container");
        if (!container) return;

        const iconMap = {
            success: "fa-solid fa-circle-check",
            warn: "fa-solid fa-triangle-exclamation",
            info: "fa-solid fa-circle-info"
        };

        const item = document.createElement("div");
        item.className = `calc-toast-item is-${tipo}`;
        item.setAttribute("role", "status");
        item.innerHTML = `<i class="${iconMap[tipo] || iconMap.info}"></i><span>${escapeHtml(mensaje)}</span>`;
        container.appendChild(item);

        window.setTimeout(() => {
            item.style.opacity = "0";
            item.style.transform = "translateY(4px)";
            item.style.transition = "opacity 0.18s ease, transform 0.18s ease";
            window.setTimeout(() => item.remove(), 200);
        }, 2800);
    }

    function descargarCsv(nombreArchivo, cabeceras, filas) {
        const esc = (v) => `"${String(v == null ? "" : v).replace(/"/g, '""')}"`;
        const contenido = [
            cabeceras.map(esc).join(";"),
            ...filas.map((row) => row.map(esc).join(";"))
        ].join("\r\n");

        const blob = new Blob(["\uFEFF" + contenido], { type: "text/csv;charset=utf-8;" });
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = nombreArchivo;
        document.body.appendChild(link);
        link.click();
        link.remove();
        URL.revokeObjectURL(url);
    }

    document.addEventListener("DOMContentLoaded", () => {
        const bootstrapEl = document.getElementById("calc-bootstrap-data");
        if (!bootstrapEl) return;

        let bootData = {};
        try {
            bootData = JSON.parse(bootstrapEl.textContent || "{}");
        } catch (err) {
            console.error("Error leyendo calc-bootstrap-data:", err);
            return;
        }

        const compActual = (bootData.compActual || "primera").toLowerCase();
        const tablaOriginal = (bootData.tablaOriginal || []).map((c) => ({
            ...c,
            posicion: c.posicion || c.posicion_original
        }));
        const partidosMap = bootData.partidosMap || {};
        const proyeccionesBase = bootData.proyeccionesBase || {};
        let proyeccionesActuales = JSON.parse(JSON.stringify(proyeccionesBase));
        const estadosClubes = bootData.estadosClubes || {};
        const mapaDificultad = bootData.mapaDificultad || {};

        const pronosticosUsuario = {};
        let miEquipoId = "";
        let filtroJornadaActual = "ALL";
        let mcNeedsUpdate = false;
        let mcAbortController = null;
        let mcDebounceTimer = null;
        const totalPartidosCalendario = Object.keys(partidosMap).length;

        // Estado Charts Monte Carlo
        let mcCompChartInstance = null;
        let mcDistChartInstance = null;
        let mcChartMetric = "prob_top4";
        let mcSelectedChartTeam = tablaOriginal[0] ? tablaOriginal[0].equipo_id : "";

        // ------------------------------------------------------------------
        // 1. GESTIÓN DE PESTAÑAS ACCESSIBLE + ?tab= EN URL
        // ------------------------------------------------------------------
        const tabLinks = Array.from(document.querySelectorAll(".calc-tab-link"));
        const tabPanes = Array.from(document.querySelectorAll(".tab-pane-content"));

        const TAB_SLUGS = {
            runin: "tab-runin",
            montecarlo: "tab-montecarlo",
            sos: "tab-sos"
        };

        function activarTab(targetId, actualizarUrl = true) {
            tabLinks.forEach((l) => {
                const isActive = l.getAttribute("data-tab") === targetId;
                l.classList.toggle("active", isActive);
                l.setAttribute("aria-selected", isActive ? "true" : "false");
                l.setAttribute("tabindex", isActive ? "0" : "-1");
            });

            tabPanes.forEach((p) => {
                p.classList.toggle("active", p.id === targetId);
            });

            if (actualizarUrl) {
                try {
                    const slug = Object.keys(TAB_SLUGS).find((k) => TAB_SLUGS[k] === targetId) || "runin";
                    const nextUrl = new URL(window.location.href);
                    nextUrl.searchParams.set("tab", slug);
                    window.history.replaceState({}, "", nextUrl.toString());
                } catch (_) {}
            }

            if (targetId === "tab-montecarlo") {
                renderizarGraficasMonteCarlo(proyeccionesActuales);
                if (mcNeedsUpdate) {
                    ejecutarMonteCarlo();
                }
            }
        }

        tabLinks.forEach((link, idx) => {
            link.addEventListener("click", () => {
                const targetId = link.getAttribute("data-tab");
                if (targetId) activarTab(targetId, true);
            });

            link.addEventListener("keydown", (e) => {
                if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
                e.preventDefault();
                let nextIdx = idx;
                if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabLinks.length;
                else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabLinks.length) % tabLinks.length;
                else if (e.key === "Home") nextIdx = 0;
                else if (e.key === "End") nextIdx = tabLinks.length - 1;

                const nextLink = tabLinks[nextIdx];
                if (nextLink) {
                    nextLink.focus();
                    activarTab(nextLink.getAttribute("data-tab"), true);
                }
            });
        });

        const btnQuickMc = document.getElementById("btn-sync-montecarlo-quick");
        if (btnQuickMc) {
            btnQuickMc.addEventListener("click", () => {
                activarTab("tab-montecarlo", true);
                if (mcNeedsUpdate || Object.keys(pronosticosUsuario).length > 0) {
                    ejecutarMonteCarlo();
                }
            });
        }

        // ------------------------------------------------------------------
        // 2. FILTRO POR JORNADAS, DUELOS CLAVE Y MODO MI CLUB
        // ------------------------------------------------------------------
        const roundChips = document.querySelectorAll(".round-chip-btn");
        const roundGroups = document.querySelectorAll(".match-round-group");

        function aplicarFiltroJornada(roundTarget) {
            filtroJornadaActual = roundTarget;
            roundChips.forEach((c) => c.classList.remove("active"));
            const activeChip = document.querySelector(`.round-chip-btn[data-round="${roundTarget}"]`);
            if (activeChip) activeChip.classList.add("active");

            roundGroups.forEach((g) => {
                const gRound = g.getAttribute("data-group-round");
                let visibleMatches = 0;

                g.querySelectorAll(".match-pred-card").forEach((card) => {
                    const loc = card.getAttribute("data-local");
                    const vis = card.getAttribute("data-visitante");
                    const isMyTeam = Boolean(miEquipoId && (loc === miEquipoId || vis === miEquipoId));

                    let show = false;
                    if (roundTarget === "ALL") {
                        show = true;
                    } else if (roundTarget === "MY_TEAM") {
                        show = isMyTeam;
                    } else if (roundTarget === "KEY_MATCHES") {
                        show = card.getAttribute("data-is-key") === "1";
                    } else {
                        show = gRound === roundTarget;
                    }

                    card.style.display = show ? "" : "none";
                    if (show) visibleMatches++;
                });

                g.style.display = visibleMatches > 0 ? "" : "none";
            });
        }

        roundChips.forEach((chip) => {
            chip.addEventListener("click", () => {
                aplicarFiltroJornada(chip.getAttribute("data-round"));
            });
        });

        // ------------------------------------------------------------------
        // 2.1 TARJETA MI CLUB, HISTOGRAMA PERSONAL Y NÚMERO MÁGICO
        // ------------------------------------------------------------------
        function obtenerColorZona(pos, esPrimera) {
            if (pos === 1) return "#f59e0b";
            if (esPrimera) {
                if (pos <= 4) return "#3b82f6";
                if (pos <= 7) return "#f97316";
                if (pos >= 14) return "#ef4444";
                return "#94a3b8";
            }
            if (pos <= 2) return "#3b82f6";
            if (pos <= 6) return "#f97316";
            if (pos >= 14) return "#ef4444";
            return "#94a3b8";
        }

        function actualizarHistogramaMiEquipo() {
            if (!miEquipoId) return;
            const proy = proyeccionesActuales[miEquipoId] || proyeccionesBase[miEquipoId];
            if (!proy) return;

            const dist = proy.distribucion_puestos || {};
            const modalEl = document.getElementById("myteam-hist-modal");
            const rangeEl = document.getElementById("myteam-hist-range");
            const containerEl = document.getElementById("myteam-histogram-bars");

            const masProbable = proy.puesto_mas_probable || 1;
            const pctModal = dist[masProbable] || dist[String(masProbable)] || 0;
            const mejor = proy.mejor_puesto || 1;
            const peor = proy.peor_puesto || 16;

            if (modalEl) {
                modalEl.innerHTML = `Puesto más probable: <strong>${masProbable}º</strong> (${pctModal}%)`;
            }
            if (rangeEl) {
                rangeEl.textContent = `Horquilla: ${mejor}º al ${peor}º`;
            }

            if (containerEl) {
                const esPrimera = compActual === "primera";
                let html = "";
                for (let pos = 1; pos <= 16; pos++) {
                    const pct = dist[pos] || dist[String(pos)] || 0;
                    const barColor = obtenerColorZona(pos, esPrimera);
                    const isModal = pos === masProbable;
                    const heightPx = Math.max(Math.round(pct * 0.5), 2);
                    const opacity = pct > 0 ? "1" : "0.18";
                    const outline = isModal ? "outline:2px solid #4338ca; outline-offset:1px;" : "";
                    html += `
                        <div class="myteam-hist-col" title="Puesto ${pos}º: ${pct}% de probabilidad ${isModal ? "★ (Más probable)" : ""}">
                            <div class="myteam-hist-bar" style="height:${heightPx}px; background:${barColor}; opacity:${opacity}; ${outline}"></div>
                            <span class="num-mono" style="font-size:0.58rem; font-weight:${isModal ? "900" : "700"}; color:${isModal ? "#4338ca" : "var(--calc-muted)"}; margin-top:2px;">${pos}º</span>
                        </div>
                    `;
                }
                containerEl.innerHTML = html;
            }
        }

        function actualizarNumeroMagicoMiEquipo(clubVivo, posOriginal) {
            const box = document.getElementById("myteam-magic-box");
            const badge = document.getElementById("myteam-magic-badge");
            const bar = document.getElementById("myteam-magic-progress");
            const desc = document.getElementById("myteam-magic-desc");
            const sub = document.getElementById("myteam-magic-sub");
            if (!box || !badge || !bar || !desc) return;

            if (!miEquipoId || !clubVivo) {
                box.style.display = "none";
                return;
            }
            box.style.display = "block";

            const totalPartidosPorEquipo = {};
            const partidosJugadosPorEquipo = {};
            tablaOriginal.forEach((c) => {
                totalPartidosPorEquipo[c.equipo_id] = 0;
                partidosJugadosPorEquipo[c.equipo_id] = 0;
            });

            for (const [mId, mData] of Object.entries(partidosMap)) {
                if (totalPartidosPorEquipo[mData.local_id] !== undefined) totalPartidosPorEquipo[mData.local_id]++;
                if (totalPartidosPorEquipo[mData.visitante_id] !== undefined) totalPartidosPorEquipo[mData.visitante_id]++;
                if (pronosticosUsuario[mId]) {
                    if (partidosJugadosPorEquipo[mData.local_id] !== undefined) partidosJugadosPorEquipo[mData.local_id]++;
                    if (partidosJugadosPorEquipo[mData.visitante_id] !== undefined) partidosJugadosPorEquipo[mData.visitante_id]++;
                }
            }

            const maximosPosibles = {};
            const tablaSim = window._ultimaTablaSim || tablaOriginal;
            tablaSim.forEach((c) => {
                const eid = c.equipo_id;
                const restantes = Math.max(0, (totalPartidosPorEquipo[eid] || 11) - (partidosJugadosPorEquipo[eid] || 0));
                maximosPosibles[eid] = c.puntos + 3 * restantes;
            });

            const misPts = clubVivo.puntos;
            const misPartidosRestantes = Math.max(0, (totalPartidosPorEquipo[miEquipoId] || 11) - (partidosJugadosPorEquipo[miEquipoId] || 0));
            const misPtsEnJuego = 3 * misPartidosRestantes;

            const esPrimera = compActual === "primera";
            let magicNumber = 0;
            let targetNombre = "";
            let rivalClaveNombre = "";

            const otrosRivales = tablaSim
                .filter((c) => c.equipo_id !== miEquipoId)
                .map((c) => ({
                    id: c.equipo_id,
                    nombre: c.nombre,
                    puntosActuales: c.puntos,
                    maxPosible: maximosPosibles[c.equipo_id]
                }))
                .sort((a, b) => b.maxPosible - a.maxPosible);

            if (esPrimera) {
                if (posOriginal <= 3) {
                    targetNombre = "Campeón";
                    const rival1 = otrosRivales[0];
                    rivalClaveNombre = rival1 ? rival1.nombre : "Rival";
                    magicNumber = rival1 ? Math.max(0, rival1.maxPosible + 1 - misPts) : 0;
                } else if (posOriginal <= 7) {
                    targetNombre = "Champions (Top 4)";
                    const rival4 = otrosRivales[3] || otrosRivales[otrosRivales.length - 1];
                    rivalClaveNombre = rival4 ? rival4.nombre : "Rival";
                    magicNumber = rival4 ? Math.max(0, rival4.maxPosible + 1 - misPts) : 0;
                } else {
                    targetNombre = "Permanencia";
                    const rival13 = otrosRivales[12] || otrosRivales[otrosRivales.length - 1];
                    rivalClaveNombre = rival13 ? rival13.nombre : "Rival";
                    magicNumber = rival13 ? Math.max(0, rival13.maxPosible + 1 - misPts) : 0;
                }
            } else if (posOriginal <= 2) {
                targetNombre = "Ascenso Directo";
                const rival2 = otrosRivales[1] || otrosRivales[0];
                rivalClaveNombre = rival2 ? rival2.nombre : "Rival";
                magicNumber = rival2 ? Math.max(0, rival2.maxPosible + 1 - misPts) : 0;
            } else if (posOriginal <= 6) {
                targetNombre = "Playoffs (Top 6)";
                const rival6 = otrosRivales[5] || otrosRivales[otrosRivales.length - 1];
                rivalClaveNombre = rival6 ? rival6.nombre : "Rival";
                magicNumber = rival6 ? Math.max(0, rival6.maxPosible + 1 - misPts) : 0;
            } else {
                targetNombre = "Permanencia";
                const rival13 = otrosRivales[12] || otrosRivales[otrosRivales.length - 1];
                rivalClaveNombre = rival13 ? rival13.nombre : "Rival";
                magicNumber = rival13 ? Math.max(0, rival13.maxPosible + 1 - misPts) : 0;
            }

            if (sub) {
                sub.textContent = `${misPtsEnJuego} pts en juego (${misPartidosRestantes} partidos)`;
            }

            if (magicNumber === 0) {
                badge.textContent = "¡ASEGURADO! ✅";
                badge.style.background = "#dcfce7";
                badge.style.color = "#15803d";
                badge.style.borderColor = "#86efac";
                bar.style.width = "100%";
                bar.style.background = "#10b981";
                desc.innerHTML = `<strong>¡${escapeHtml(targetNombre)} matemático 100% asegurado!</strong> Ningún rival puede superarte.`;
            } else if (magicNumber <= misPtsEnJuego) {
                badge.textContent = `${magicNumber} pts`;
                badge.style.background = "#dbeafe";
                badge.style.color = "#1d4ed8";
                badge.style.borderColor = "#93c5fd";

                const pctProgreso = Math.min(95, Math.max(10, Math.round(((misPtsEnJuego - magicNumber) / Math.max(1, misPtsEnJuego)) * 100)));
                bar.style.width = `${pctProgreso}%`;
                bar.style.background = "linear-gradient(90deg, #3b82f6, #10b981)";

                const victorias = Math.floor(magicNumber / 3);
                const resto = magicNumber % 3;
                let combinacion = "";
                if (resto === 0) {
                    combinacion = `${victorias} victoria${victorias > 1 ? "s" : ""}`;
                } else if (resto === 1) {
                    combinacion = victorias > 0 ? `${victorias} victorias (o ${victorias - 1}V y 2E)` : "1 victoria";
                } else {
                    combinacion = victorias > 0 ? `${victorias} victoria${victorias > 1 ? "s" : ""} y 1 empate` : "2 empates (o 1V)";
                }

                desc.innerHTML = `<strong>Depende de sí mismo:</strong> con <strong>${magicNumber} pts</strong> (${combinacion}) sella ${escapeHtml(targetNombre)}.`;
            } else {
                const deficit = magicNumber - misPtsEnJuego;
                badge.textContent = `+${deficit} pts ajenos`;
                badge.style.background = "#fff7ed";
                badge.style.color = "#c2410c";
                badge.style.borderColor = "#fed7aa";
                bar.style.width = "20%";
                bar.style.background = "#f59e0b";
                desc.innerHTML = `Aun ganando todo, necesita que <strong>${escapeHtml(rivalClaveNombre)}</strong> ceda al menos <strong>${deficit} pts</strong>.`;
            }
        }

        function actualizarTarjetaMiEquipo() {
            const card = document.getElementById("card-my-team-roadmap");
            const dockMyTeamSec = document.getElementById("dock-myteam-section");

            if (!miEquipoId) {
                if (card) card.classList.remove("is-visible");
                if (dockMyTeamSec) dockMyTeamSec.style.display = "none";
                return;
            }

            const clubBase = tablaOriginal.find((c) => c.equipo_id === miEquipoId);
            if (!clubBase) {
                if (card) card.classList.remove("is-visible");
                return;
            }

            if (card) card.classList.add("is-visible");

            const clubVivo = window._ultimaTablaSim
                ? window._ultimaTablaSim.find((c) => c.equipo_id === miEquipoId)
                : clubBase;
            const posOriginal = clubBase.posicion_original;
            const posActual = clubVivo ? clubVivo.posicion : posOriginal;
            const ptsActual = clubVivo ? clubVivo.puntos : clubBase.puntos;

            const shieldEl = document.getElementById("myteam-shield");
            const nameEl = document.getElementById("myteam-name");
            if (shieldEl) {
                delete shieldEl.dataset.fallbackApplied;
                shieldEl.src = clubBase.escudo || FALLBACK_CREST_URI;
            }
            if (nameEl) nameEl.textContent = clubBase.nombre;

            const badgeEl = document.getElementById("myteam-obj-badge");
            const probEl = document.getElementById("myteam-prob-target");
            const proyClub = proyeccionesActuales[miEquipoId] || proyeccionesBase[miEquipoId] || {};

            let objNombre = "";
            let objColor = "#2563eb";
            let objBg = "#eff6ff";
            let probVal = 0;

            if (compActual === "primera") {
                if (posOriginal <= 3) {
                    objNombre = "Lucha por el Título 🏆";
                    objColor = "#b45309";
                    objBg = "#fef3c7";
                    probVal = proyClub.prob_campeon || 0;
                } else if (posOriginal <= 7) {
                    objNombre = "Zona Europea ⭐";
                    objColor = "#1d4ed8";
                    objBg = "#eff6ff";
                    probVal = proyClub.prob_top4 || 0;
                } else {
                    objNombre = "Lucha por la Permanencia 🛡️";
                    objColor = "#15803d";
                    objBg = "#dcfce7";
                    probVal = Math.max(0, 100 - (proyClub.prob_descenso || 0));
                }
            } else if (posOriginal <= 2) {
                objNombre = "Ascenso Directo 🚀";
                objColor = "#1d4ed8";
                objBg = "#eff6ff";
                probVal = proyClub.prob_top4 || 0;
            } else if (posOriginal <= 6) {
                objNombre = "Playoff de Ascenso ⚔️";
                objColor = "#b45309";
                objBg = "#fef3c7";
                probVal = proyClub.prob_europa || 0;
            } else {
                objNombre = "Permanencia en 2ª 🛡️";
                objColor = "#15803d";
                objBg = "#dcfce7";
                probVal = Math.max(0, 100 - (proyClub.prob_descenso || 0));
            }

            if (badgeEl) {
                badgeEl.textContent = objNombre;
                badgeEl.style.color = objColor;
                badgeEl.style.background = objBg;
            }
            if (probEl) {
                probEl.textContent = `${probVal}%`;
                probEl.style.color = objColor;
            }

            const curPosEl = document.getElementById("myteam-current-pos");
            const livePosEl = document.getElementById("myteam-live-pos");
            if (curPosEl) curPosEl.textContent = `${posOriginal}º puesto (${clubBase.puntos} pts)`;
            if (livePosEl) {
                const diff = posOriginal - posActual;
                const diffStr = diff > 0 ? ` (+${diff}) ▲` : diff < 0 ? ` (${diff}) ▼` : " (=)";
                livePosEl.textContent = `${posActual}º puesto proyectado${diffStr}`;
            }

            const projPtsEl = document.getElementById("myteam-projected-pts");
            if (projPtsEl) projPtsEl.textContent = `${ptsActual} pts`;

            const venuesEl = document.getElementById("myteam-venues");
            if (venuesEl && mapaDificultad[miEquipoId]) {
                const dif = mapaDificultad[miEquipoId];
                venuesEl.textContent = `${dif.partidos_casa} Casa / ${dif.partidos_fuera} Fuera`;
            }

            const mathEl = document.getElementById("myteam-math-status");
            if (mathEl && estadosClubes[miEquipoId]) {
                const st = estadosClubes[miEquipoId];
                mathEl.textContent = posOriginal <= 3 ? st.estado_titulo : st.estado_descenso;
            }

            actualizarHistogramaMiEquipo();
            actualizarNumeroMagicoMiEquipo(clubVivo, posOriginal);

            const dockMyTeamShield = document.getElementById("dock-myteam-shield");
            const dockMyTeamPos = document.getElementById("dock-myteam-pos");
            const dockMyTeamDelta = document.getElementById("dock-myteam-delta");
            const dockMyTeamPts = document.getElementById("dock-myteam-pts");
            if (dockMyTeamSec) {
                dockMyTeamSec.style.display = "flex";
                if (dockMyTeamShield) {
                    delete dockMyTeamShield.dataset.fallbackApplied;
                    dockMyTeamShield.src = clubBase.escudo || FALLBACK_CREST_URI;
                }
                if (dockMyTeamPos) dockMyTeamPos.textContent = `${posActual}º`;
                if (dockMyTeamPts) dockMyTeamPts.textContent = `(${ptsActual} pts)`;
                if (dockMyTeamDelta) {
                    const diff = posOriginal - posActual;
                    if (diff > 0) {
                        dockMyTeamDelta.innerHTML = `<span class="num-mono" style="color:#15803d; font-weight:800;">▲+${diff}</span>`;
                    } else if (diff < 0) {
                        dockMyTeamDelta.innerHTML = `<span class="num-mono" style="color:#b91c1c; font-weight:800;">▼${diff}</span>`;
                    } else {
                        dockMyTeamDelta.textContent = "";
                    }
                }
            }
        }

        function cambiarMiEquipo(eqId) {
            miEquipoId = eqId || "";
            try {
                if (miEquipoId) localStorage.setItem("esms_calc_my_team_" + compActual, miEquipoId);
                else localStorage.removeItem("esms_calc_my_team_" + compActual);
            } catch (_) {}

            const sel = document.getElementById("select-my-team");
            if (sel && sel.value !== miEquipoId) sel.value = miEquipoId;

            const chipMyTeam = document.getElementById("btn-chip-my-team");
            if (chipMyTeam) {
                chipMyTeam.classList.toggle("is-visible", Boolean(miEquipoId));
                if (!miEquipoId && filtroJornadaActual === "MY_TEAM") {
                    aplicarFiltroJornada("ALL");
                }
            }

            document.querySelectorAll(".match-pred-card").forEach((card) => {
                const loc = card.getAttribute("data-local");
                const vis = card.getAttribute("data-visitante");
                card.classList.toggle("match-card-my-team", Boolean(miEquipoId && (loc === miEquipoId || vis === miEquipoId)));
            });

            if (filtroJornadaActual === "MY_TEAM") aplicarFiltroJornada("MY_TEAM");

            if (miEquipoId) {
                mcSelectedChartTeam = miEquipoId;
                const mcSel = document.getElementById("mc-chart-team-select");
                if (mcSel) mcSel.value = miEquipoId;
                if (document.getElementById("tab-montecarlo")?.classList.contains("active")) {
                    renderizarGraficaDistribucionClub(proyeccionesActuales);
                }
            }

            recalcularTablaEnVivo();
            actualizarTarjetaMiEquipo();
        }

        const selectMyTeam = document.getElementById("select-my-team");
        if (selectMyTeam) {
            selectMyTeam.addEventListener("change", () => cambiarMiEquipo(selectMyTeam.value));
        }

        const btnCloseMyTeam = document.getElementById("btn-close-myteam-card");
        if (btnCloseMyTeam) {
            btnCloseMyTeam.addEventListener("click", () => cambiarMiEquipo(""));
        }

        const btnMyTeamWinAll = document.getElementById("btn-myteam-win-all");
        if (btnMyTeamWinAll) {
            btnMyTeamWinAll.addEventListener("click", () => {
                if (!miEquipoId) return;
                Object.values(partidosMap).forEach((mData) => {
                    const mId = mData.id;
                    let val = null;
                    if (mData.local_id === miEquipoId) val = "1";
                    else if (mData.visitante_id === miEquipoId) val = "2";
                    if (val) {
                        pronosticosUsuario[mId] = val;
                        sincronizarBotonesTarjeta(mId, val);
                    }
                });
                recalcularTablaEnVivo();
                guardarPronosticosEnStorage();
                mostrarToast("Pleno de victorias aplicado a tu club", "success");
            });
        }

        function sincronizarBotonesTarjeta(matchId, val) {
            const card = document.querySelector(`.match-pred-card[data-match-id="${matchId}"]`);
            if (!card) return;
            card.querySelectorAll(".btn-1x2").forEach((s) => s.classList.remove("selected-1", "selected-X", "selected-2"));
            if (val) {
                const targetBtn = card.querySelector(`.btn-1x2[data-val="${val}"]`);
                if (targetBtn) targetBtn.classList.add("selected-" + val);
            }
        }

        // ------------------------------------------------------------------
        // 3. RANURAS MULTIESCENARIO A/B/C & PERSISTENCIA LOCALSTORAGE
        // ------------------------------------------------------------------
        let currentSlot = "A";
        try {
            currentSlot = localStorage.getItem("esms_calc_active_slot_" + compActual) || "A";
        } catch (_) {}

        function getSlotStorageKey(slot) {
            return "esms_calc_preds_" + compActual + "_slot_" + slot;
        }

        function actualizarContadoresSlots() {
            ["A", "B", "C"].forEach((slot) => {
                let count = 0;
                if (slot === currentSlot) {
                    count = Object.keys(pronosticosUsuario).length;
                } else {
                    try {
                        const raw = localStorage.getItem(getSlotStorageKey(slot));
                        if (raw) count = Object.keys(JSON.parse(raw)).length;
                    } catch (_) {}
                }
                const badge = document.getElementById(`slot-count-${slot}`);
                if (badge) badge.textContent = count;
            });

            const hint = document.getElementById("slot-status-hint");
            if (hint) {
                const names = { A: "Slot A (Realista)", B: "Slot B (Optimista)", C: "Slot C (Pesimista)" };
                hint.innerHTML = `<i class="fa-solid fa-floppy-disk text-success"></i> Auto-guardado en <strong>${names[currentSlot] || currentSlot}</strong>`;
            }
        }

        function guardarPronosticosEnStorage() {
            try {
                const key = getSlotStorageKey(currentSlot);
                if (Object.keys(pronosticosUsuario).length > 0) {
                    localStorage.setItem(key, JSON.stringify(pronosticosUsuario));
                } else {
                    localStorage.removeItem(key);
                }
                actualizarContadoresSlots();
            } catch (e) {
                console.warn("No se pudo guardar en localStorage:", e);
            }
        }

        function cambiarSlot(nuevoSlot) {
            if (nuevoSlot === currentSlot) return;
            guardarPronosticosEnStorage();
            currentSlot = nuevoSlot;
            try {
                localStorage.setItem("esms_calc_active_slot_" + compActual, currentSlot);
            } catch (_) {}

            document.querySelectorAll(".slot-pill").forEach((pill) => {
                pill.classList.toggle("active", pill.getAttribute("data-slot") === currentSlot);
            });

            for (const k in pronosticosUsuario) delete pronosticosUsuario[k];

            try {
                const raw = localStorage.getItem(getSlotStorageKey(currentSlot));
                if (raw) {
                    const parsed = JSON.parse(raw);
                    if (parsed && typeof parsed === "object") {
                        for (const [mId, val] of Object.entries(parsed)) {
                            if (partidosMap[mId] && ["1", "X", "2"].includes(val)) {
                                pronosticosUsuario[mId] = val;
                            }
                        }
                    }
                }
            } catch (_) {}

            document.querySelectorAll(".match-pred-card").forEach((card) => {
                const mId = card.getAttribute("data-match-id");
                sincronizarBotonesTarjeta(mId, pronosticosUsuario[mId] || null);
            });

            recalcularTablaEnVivo();
            actualizarContadoresSlots();
            mcNeedsUpdate = Object.keys(pronosticosUsuario).length > 0;
            mostrarToast(`Escenario cambiado a Slot ${currentSlot}`, "info");
        }

        document.querySelectorAll(".slot-pill").forEach((pill) => {
            pill.addEventListener("click", () => cambiarSlot(pill.getAttribute("data-slot")));
        });

        function restaurarPronosticosDesdeStorage() {
            try {
                const urlParams = new URLSearchParams(window.location.search);
                const scParam = urlParams.get("sc");
                const teamParam = urlParams.get("team");
                const tabParam = urlParams.get("tab");

                currentSlot = localStorage.getItem("esms_calc_active_slot_" + compActual) || "A";
                document.querySelectorAll(".slot-pill").forEach((pill) => {
                    pill.classList.toggle("active", pill.getAttribute("data-slot") === currentSlot);
                });

                if (teamParam && tablaOriginal.some((c) => c.equipo_id === teamParam)) {
                    cambiarMiEquipo(teamParam);
                } else {
                    const savedTeam = localStorage.getItem("esms_calc_my_team_" + compActual);
                    if (savedTeam && tablaOriginal.some((c) => c.equipo_id === savedTeam)) {
                        cambiarMiEquipo(savedTeam);
                    }
                }

                if (scParam) {
                    try {
                        const decoded = decodeURIComponent(atob(scParam));
                        const parsed = JSON.parse(decoded);
                        if (parsed && typeof parsed === "object") {
                            let aplicados = 0;
                            for (const [mId, val] of Object.entries(parsed)) {
                                if (partidosMap[mId] && ["1", "X", "2"].includes(val)) {
                                    pronosticosUsuario[mId] = val;
                                    sincronizarBotonesTarjeta(mId, val);
                                    aplicados++;
                                }
                            }
                            if (aplicados > 0) {
                                recalcularTablaEnVivo();
                                guardarPronosticosEnStorage();
                                const shareAlert = document.getElementById("url-share-alert");
                                const shareText = document.getElementById("url-share-text");
                                if (shareAlert && shareText) {
                                    shareText.innerHTML = `¡Has abierto un escenario compartido! Se han cargado <strong>${aplicados} pronósticos</strong> del desenlace.`;
                                    shareAlert.classList.add("is-visible");
                                }
                                actualizarContadoresSlots();
                                if (tabParam && TAB_SLUGS[tabParam]) activarTab(TAB_SLUGS[tabParam], false);
                                return;
                            }
                        }
                    } catch (errUrl) {
                        console.warn("No se pudo parsear el escenario compartido:", errUrl);
                    }
                }

                const key = getSlotStorageKey(currentSlot);
                let guardado = localStorage.getItem(key);
                if (!guardado && currentSlot === "A") {
                    guardado = localStorage.getItem("esms_calc_preds_" + compActual);
                }
                if (guardado) {
                    const parsed = JSON.parse(guardado);
                    if (parsed && typeof parsed === "object") {
                        let aplicados = 0;
                        for (const [mId, val] of Object.entries(parsed)) {
                            if (partidosMap[mId] && ["1", "X", "2"].includes(val)) {
                                pronosticosUsuario[mId] = val;
                                sincronizarBotonesTarjeta(mId, val);
                                aplicados++;
                            }
                        }
                        if (aplicados > 0) {
                            recalcularTablaEnVivo();
                            const alertBox = document.getElementById("storage-restore-alert");
                            const alertText = document.getElementById("storage-restore-text");
                            if (alertBox && alertText) {
                                alertText.innerHTML = `Se han restaurado automáticamente tus <strong>${aplicados} pronósticos</strong> en Slot ${escapeHtml(currentSlot)}.`;
                                alertBox.classList.add("is-visible");
                            }
                        }
                    }
                }
                actualizarContadoresSlots();

                if (tabParam && TAB_SLUGS[tabParam]) {
                    activarTab(TAB_SLUGS[tabParam], false);
                }
            } catch (e) {
                console.warn("Error al restaurar pronósticos de localStorage:", e);
            }
        }

        const btnDismissUrlShare = document.getElementById("btn-dismiss-url-share");
        if (btnDismissUrlShare) {
            btnDismissUrlShare.addEventListener("click", () => {
                document.getElementById("url-share-alert")?.classList.remove("is-visible");
            });
        }

        const btnDismissStorage = document.getElementById("btn-dismiss-storage");
        if (btnDismissStorage) {
            btnDismissStorage.addEventListener("click", () => {
                document.getElementById("storage-restore-alert")?.classList.remove("is-visible");
            });
        }

        // ------------------------------------------------------------------
        // 4. CLICS 1-X-2, IA POR JORNADA, PRESETS Y RESET
        // ------------------------------------------------------------------
        document.querySelectorAll(".btn-1x2").forEach((btn) => {
            btn.addEventListener("click", () => {
                const matchId = btn.getAttribute("data-match");
                const val = btn.getAttribute("data-val");
                const card = btn.closest(".match-pred-card");
                if (!card) return;

                if (btn.classList.contains("selected-" + val)) {
                    btn.classList.remove("selected-" + val);
                    delete pronosticosUsuario[matchId];
                } else {
                    card.querySelectorAll(".btn-1x2").forEach((s) => s.classList.remove("selected-1", "selected-X", "selected-2"));
                    btn.classList.add("selected-" + val);
                    pronosticosUsuario[matchId] = val;
                }

                recalcularTablaEnVivo();
                guardarPronosticosEnStorage();
            });
        });

        document.querySelectorAll(".btn-ia-round").forEach((btn) => {
            btn.addEventListener("click", () => {
                const r = btn.getAttribute("data-round");
                const group = document.querySelector(`.match-round-group[data-group-round="${r}"]`);
                if (!group) return;

                group.querySelectorAll(".match-pred-card").forEach((card) => {
                    const mId = card.getAttribute("data-match-id");
                    const mData = partidosMap[mId];
                    if (mData) {
                        pronosticosUsuario[mId] = mData.prediccion_ia;
                        sincronizarBotonesTarjeta(mId, mData.prediccion_ia);
                    }
                });

                recalcularTablaEnVivo();
                guardarPronosticosEnStorage();
                mostrarToast(`Jornada ${r} completada con IA ESMS`, "success");
            });
        });

        const btnTogglePresets = document.getElementById("btn-toggle-presets");
        const menuPresets = document.getElementById("menu-presets");

        function cerrarMenuPresets() {
            if (!menuPresets || !btnTogglePresets) return;
            menuPresets.classList.remove("is-open");
            btnTogglePresets.setAttribute("aria-expanded", "false");
        }

        if (btnTogglePresets && menuPresets) {
            btnTogglePresets.addEventListener("click", (e) => {
                e.stopPropagation();
                const isOpen = menuPresets.classList.toggle("is-open");
                btnTogglePresets.setAttribute("aria-expanded", isOpen ? "true" : "false");
            });

            document.addEventListener("click", (e) => {
                if (!btnTogglePresets.contains(e.target) && !menuPresets.contains(e.target)) {
                    cerrarMenuPresets();
                }
            });
        }

        function aplicarPreset(nombrePreset) {
            const mapaPuntos = {};
            tablaOriginal.forEach((c) => {
                mapaPuntos[c.equipo_id] = { puntos: c.puntos, pos: c.posicion_original };
            });

            Object.values(partidosMap).forEach((mData) => {
                const mId = mData.id;
                const locId = mData.local_id;
                const visId = mData.visitante_id;
                let val = "1";

                if (nombrePreset === "ia") {
                    val = mData.prediccion_ia;
                } else if (nombrePreset === "local") {
                    val = "1";
                } else if (nombrePreset === "empates") {
                    val = "X";
                } else if (nombrePreset === "favorito") {
                    const loc = mapaPuntos[locId] || { puntos: 0, pos: 8 };
                    const vis = mapaPuntos[visId] || { puntos: 0, pos: 8 };
                    const locPonderado = loc.puntos + 2;
                    const visPonderado = vis.puntos;

                    if (locPonderado >= visPonderado + 3) val = "1";
                    else if (visPonderado >= locPonderado + 3) val = "2";
                    else val = mData.prediccion_ia === "X" ? "X" : locPonderado >= visPonderado ? "1" : "2";
                } else if (nombrePreset === "sorpresa") {
                    const loc = mapaPuntos[locId] || { puntos: 0, pos: 8 };
                    const vis = mapaPuntos[visId] || { puntos: 0, pos: 8 };
                    if (loc.pos <= 4 && vis.pos >= 10) val = Math.random() < 0.6 ? "2" : "X";
                    else if (vis.pos <= 4 && loc.pos >= 10) val = Math.random() < 0.6 ? "1" : "X";
                    else val = mData.prediccion_ia === "1" ? "2" : "1";
                }

                pronosticosUsuario[mId] = val;
                sincronizarBotonesTarjeta(mId, val);
            });

            cerrarMenuPresets();
            recalcularTablaEnVivo();
            guardarPronosticosEnStorage();

            const labels = {
                ia: "Predicción IA",
                favorito: "Lógica de Favorito",
                local: "Fortín Local",
                sorpresa: "Modo Sorpresas",
                empates: "Pleno de Empates"
            };
            mostrarToast(`Preset aplicado: ${labels[nombrePreset] || nombrePreset}`, "success");
        }

        document.querySelectorAll(".preset-item-btn").forEach((btn) => {
            btn.addEventListener("click", () => aplicarPreset(btn.getAttribute("data-preset")));
        });

        const btnReset = document.getElementById("btn-reset-preds");
        if (btnReset) {
            btnReset.addEventListener("click", () => {
                for (const k in pronosticosUsuario) delete pronosticosUsuario[k];
                document.querySelectorAll(".btn-1x2").forEach((b) => b.classList.remove("selected-1", "selected-X", "selected-2"));
                recalcularTablaEnVivo();
                guardarPronosticosEnStorage();
                document.getElementById("storage-restore-alert")?.classList.remove("is-visible");
                actualizarTablaMonteCarlo(proyeccionesBase, {}, 1000);
                mostrarToast(`Slot ${currentSlot} reiniciado a la clasificación real`, "warn");
            });
        }

        // ------------------------------------------------------------------
        // 5. RENDERIZADO DE CLASIFICACIÓN EN VIVO + VALIDACIÓN SERVIDOR H2H
        // ------------------------------------------------------------------
        function renderizarFilasClasificacion(tablaSim) {
            const tbody = document.querySelector("#tabla-live-standings tbody");
            if (!tbody) return;
            tbody.innerHTML = "";

            tablaSim.forEach((c, idx) => {
                const nuevaPos = c.posicion || idx + 1;
                c.posicion = nuevaPos;
                const diffPos = c.posicion_original - nuevaPos;
                c.variacion_puestos = diffPos;

                let diffTag = `<span class="pos-diff-tag diff-equal">=</span>`;
                if (diffPos > 0) diffTag = `<span class="pos-diff-tag diff-up">▲+${diffPos}</span>`;
                else if (diffPos < 0) diffTag = `<span class="pos-diff-tag diff-down">▼${diffPos}</span>`;

                let rowClass = "";
                if (compActual === "primera") {
                    if (nuevaPos <= 4) rowClass = "row-champions";
                    else if (nuevaPos <= 6) rowClass = "row-europa";
                    else if (nuevaPos === 7) rowClass = "row-conference";
                    else if (nuevaPos >= 14) rowClass = "row-relegation";
                } else if (nuevaPos <= 2) rowClass = "row-champions";
                else if (nuevaPos <= 6) rowClass = "row-europa";
                else if (nuevaPos >= 14) rowClass = "row-relegation";

                if (miEquipoId && c.equipo_id === miEquipoId) rowClass += " table-row-my-team";

                const difFormatted = c.dif > 0 ? `+${c.dif}` : `${c.dif}`;
                const tr = document.createElement("tr");
                tr.className = rowClass;
                tr.setAttribute("data-team-row", c.equipo_id);
                tr.innerHTML = `
                    <td class="fw-bold num-mono">${nuevaPos}º</td>
                    <td>${diffTag}</td>
                    <td class="text-start">
                        <a href="/equipo/${encodeURIComponent(c.equipo_id)}" class="team-td-link">
                            <img src="${escapeHtml(c.escudo || FALLBACK_CREST_URI)}" data-crest="" alt="Escudo">
                            <span class="text-truncate" style="max-width:140px;">${escapeHtml(c.nombre)}</span>
                        </a>
                    </td>
                    <td class="td-pj">${c.pj}</td>
                    <td class="td-pg">${c.pg}</td>
                    <td class="td-pe">${c.pe}</td>
                    <td class="td-pp">${c.pp}</td>
                    <td class="td-dif">${difFormatted}</td>
                    <td class="td-pts fw-black" style="color:var(--calc-ink);">${c.puntos}</td>
                `;
                tbody.appendChild(tr);
            });

            window._ultimaTablaSim = tablaSim;
            actualizarTarjetaMiEquipo();
            actualizarVeredictoDesenlace(tablaSim);
        }

        function recalcularTablaEnVivo() {
            const countPron = Object.keys(pronosticosUsuario).length;
            const countEl = document.getElementById("label-num-pronosticos");
            if (countEl) countEl.textContent = `${countPron} pronósticos`;
            mcNeedsUpdate = true;

            const tabBadge = document.getElementById("mc-tab-badge");
            if (tabBadge) {
                tabBadge.classList.toggle("is-visible", countPron > 0);
                if (countPron > 0) tabBadge.textContent = `${countPron} fijos`;
            }

            const quickBadge = document.getElementById("badge-quick-mc-count");
            if (quickBadge) {
                quickBadge.classList.toggle("is-visible", countPron > 0);
                if (countPron > 0) quickBadge.textContent = countPron;
            }

            const monteCarloPane = document.getElementById("tab-montecarlo");
            if (monteCarloPane && monteCarloPane.classList.contains("active")) {
                window.clearTimeout(mcDebounceTimer);
                mcDebounceTimer = window.setTimeout(() => {
                    ejecutarMonteCarlo();
                }, 380);
            }

            const tablaSim = tablaOriginal.map((c) => ({ ...c }));
            const mapaEquipos = {};
            tablaSim.forEach((c) => {
                mapaEquipos[c.equipo_id] = c;
            });

            for (const [mId, res] of Object.entries(pronosticosUsuario)) {
                const mData = partidosMap[mId];
                if (!mData) continue;
                const loc = mapaEquipos[mData.local_id];
                const vis = mapaEquipos[mData.visitante_id];
                if (!loc || !vis) continue;

                if (res === "1") {
                    loc.pj += 1; loc.pg += 1; loc.puntos += 3; loc.dif += 1; loc.gf += 2; loc.gc += 1;
                    vis.pj += 1; vis.pp += 1; vis.dif -= 1; vis.gf += 1; vis.gc += 2;
                } else if (res === "X") {
                    loc.pj += 1; loc.pe += 1; loc.puntos += 1; loc.gf += 1; loc.gc += 1;
                    vis.pj += 1; vis.pe += 1; vis.puntos += 1; vis.gf += 1; vis.gc += 1;
                } else if (res === "2") {
                    vis.pj += 1; vis.pg += 1; vis.puntos += 3; vis.dif += 1; vis.gf += 2; vis.gc += 1;
                    loc.pj += 1; loc.pp += 1; loc.dif -= 1; loc.gf += 1; loc.gc += 2;
                }
            }

            tablaSim.sort((a, b) => {
                if (b.puntos !== a.puntos) return b.puntos - a.puntos;
                if (b.dif !== a.dif) return b.dif - a.dif;
                if (b.gf !== a.gf) return b.gf - a.gf;
                return a.nombre.localeCompare(b.nombre);
            });

            renderizarFilasClasificacion(tablaSim);
        }

        const btnValidateH2H = document.getElementById("btn-validate-h2h");
        if (btnValidateH2H) {
            btnValidateH2H.addEventListener("click", async () => {
                btnValidateH2H.disabled = true;
                const prevHtml = btnValidateH2H.innerHTML;
                btnValidateH2H.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> Validando...`;
                try {
                    const resp = await fetch("/api/calculadora-liga/recalcular", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ comp: compActual, pronosticos: pronosticosUsuario })
                    });
                    if (!resp.ok) throw new Error("Error HTTP " + resp.status);
                    const data = await resp.json();
                    if (data.status === "ok" && Array.isArray(data.clasificacion)) {
                        renderizarFilasClasificacion(data.clasificacion);
                        mostrarToast("Clasificación contrastada con el servidor", "success");
                    }
                } catch (err) {
                    console.error("Error validando clasificación:", err);
                    mostrarToast("No se pudo contrastar con el servidor", "warn");
                } finally {
                    btnValidateH2H.disabled = false;
                    btnValidateH2H.innerHTML = prevHtml;
                }
            });
        }

        function actualizarVeredictoDesenlace(tablaSim) {
            if (!tablaSim || tablaSim.length < 16) return;

            const campeon = tablaSim[0];
            const escEl = document.getElementById("veredicto-campeon-escudo");
            const nomEl = document.getElementById("veredicto-campeon-nombre");
            const ptsEl = document.getElementById("veredicto-campeon-pts");

            if (escEl) {
                delete escEl.dataset.fallbackApplied;
                escEl.src = campeon.escudo || FALLBACK_CREST_URI;
            }
            if (nomEl) nomEl.textContent = campeon.nombre;
            if (ptsEl) ptsEl.textContent = `${campeon.puntos} pts (${campeon.dif > 0 ? "+" : ""}${campeon.dif} dif)`;

            const dockEsc = document.getElementById("dock-campeon-shield");
            const dockNom = document.getElementById("dock-campeon-name");
            const dockPts = document.getElementById("dock-campeon-pts");
            if (dockEsc) {
                delete dockEsc.dataset.fallbackApplied;
                dockEsc.src = campeon.escudo || FALLBACK_CREST_URI;
            }
            if (dockNom) dockNom.textContent = campeon.nombre;
            if (dockPts) dockPts.textContent = `(${campeon.puntos} pts)`;

            function renderClubChips(containerId, clubes, badgeClass) {
                const cont = document.getElementById(containerId);
                if (!cont) return;
                cont.innerHTML = "";
                clubes.forEach((c) => {
                    const span = document.createElement("span");
                    span.className = `veredicto-chip-item ${badgeClass}`;
                    span.innerHTML = `
                        <img src="${escapeHtml(c.escudo || FALLBACK_CREST_URI)}" data-crest="" alt="">
                        <span>${escapeHtml(c.nombre)}</span>
                        <span class="num-mono" style="opacity:0.78; font-size:0.65rem;">(${c.puntos}p)</span>
                    `;
                    cont.appendChild(span);
                });
            }

            if (compActual === "primera") {
                renderClubChips("veredicto-top4-list", tablaSim.slice(0, 4), "badge-veredicto-blue");
                renderClubChips("veredicto-europa-list", tablaSim.slice(4, 7), "badge-veredicto-amber");
            } else {
                renderClubChips("veredicto-top4-list", tablaSim.slice(0, 2), "badge-veredicto-blue");
                renderClubChips("veredicto-europa-list", tablaSim.slice(2, 6), "badge-veredicto-amber");
            }
            renderClubChips("veredicto-descenso-list", tablaSim.slice(13, 16), "badge-veredicto-red");

            const pill = document.getElementById("veredicto-status-pill");
            if (pill) {
                const countPron = Object.keys(pronosticosUsuario).length;
                pill.textContent = countPron > 0 ? `Simulado (${countPron} fijos)` : "Tabla Actual";
            }
        }

        // ------------------------------------------------------------------
        // 6. MONTE CARLO: TABLA, GRÁFICAS CHART.JS, ORDENACIÓN E HISTOGRAMAS
        // ------------------------------------------------------------------
        function renderProbCell(row, metricKey, nuevoVal, baseVal, highlightThreshold, highlightColor, barColor, invertGood = false) {
            const valEl = row.querySelector(`.mc-val-${metricKey}`);
            const deltaEl = row.querySelector(`.mc-delta-${metricKey}`);
            const barEl = row.querySelector(`.mc-bar-${metricKey}`);

            if (valEl) {
                valEl.textContent = `${nuevoVal}%`;
                valEl.style.color = nuevoVal >= highlightThreshold ? highlightColor : "var(--calc-muted)";
            }
            if (barEl) {
                barEl.style.width = `${Math.min(100, Math.max(0, nuevoVal))}%`;
                if (barColor) barEl.style.background = barColor;
            }
            if (deltaEl) {
                const diff = Math.round((nuevoVal - baseVal) * 10) / 10;
                if (Math.abs(diff) >= 0.2) {
                    const isGood = invertGood ? diff < 0 : diff > 0;
                    const sign = diff > 0 ? "+" : "";
                    const arrow = diff > 0 ? "▲" : "▼";
                    deltaEl.innerHTML = `<span class="delta-badge ${isGood ? "delta-up" : "delta-down"}">${sign}${diff}% ${arrow}</span>`;
                } else {
                    deltaEl.innerHTML = "";
                }
            }
        }

        function actualizarTodosLosHistogramas(nuevasProyecciones) {
            for (const [eqId, proy] of Object.entries(nuevasProyecciones)) {
                const distRow = document.getElementById(`mc-dist-row-${eqId}`);
                if (!distRow) continue;

                const dist = proy.distribucion_puestos || {};
                const masProbable = proy.puesto_mas_probable || 1;
                const pctModal = dist[masProbable] || dist[String(masProbable)] || 0;
                const mejor = proy.mejor_puesto || 1;
                const peor = proy.peor_puesto || 16;

                const modalBadge = distRow.querySelector(".val-hist-modal-pct");
                if (modalBadge) modalBadge.textContent = `${pctModal}%`;
                const strongModal = distRow.querySelector(".mc-hist-badge-modal strong");
                if (strongModal) strongModal.textContent = `${masProbable}º`;

                const rangeSpan = distRow.querySelector(".val-hist-range");
                if (rangeSpan) rangeSpan.textContent = `${mejor}º al ${peor}º`;

                distRow.querySelectorAll(".histogram-col").forEach((col) => {
                    const pos = parseInt(col.getAttribute("data-pos"), 10);
                    const pct = dist[pos] || dist[String(pos)] || 0.0;
                    const isModal = pos === masProbable;
                    col.classList.toggle("is-modal", isModal);
                    col.title = `Puesto ${pos}º: ${pct}% de probabilidad`;

                    const pctSpan = col.querySelector(".histogram-bar-pct");
                    if (pctSpan) {
                        pctSpan.textContent = `${pct}%`;
                        pctSpan.style.display = pct >= 3.0 ? "block" : "none";
                    }

                    const bar = col.querySelector(".histogram-bar");
                    if (bar) {
                        bar.style.setProperty("--bar-h", `${Math.max(pct * 1.8, 3)}px`);
                        bar.style.setProperty("--bar-o", pct > 0 ? "1" : "0.18");
                    }
                });
            }
        }

        function renderizarGraficaComparativa(proyecciones) {
            const canvas = document.getElementById("mc-chart-comparison");
            if (!canvas || typeof window.Chart === "undefined") return;

            const items = tablaOriginal
                .map((c) => {
                    const p = proyecciones[c.equipo_id] || {};
                    return {
                        id: c.equipo_id,
                        nombre: c.nombre,
                        val: Number(p[mcChartMetric] || 0),
                        ptsProy: Number(p.puntos_proyectados || c.puntos)
                    };
                })
                .sort((a, b) => b.val - a.val || b.ptsProy - a.ptsProy)
                .slice(0, 10);

            const colorByMetric = {
                prob_top4: "#2563eb",
                prob_campeon: "#d97706",
                prob_europa: "#ea580c",
                prob_descenso: "#dc2626"
            };
            const labelByMetric = {
                prob_top4: compActual === "primera" ? "% Champions (Top 4)" : "% Ascenso Directo (Top 2)",
                prob_campeon: "% Campeón de Liga",
                prob_europa: compActual === "primera" ? "% Europa League" : "% Playoff de Ascenso",
                prob_descenso: "% Riesgo de Descenso"
            };

            const barColor = colorByMetric[mcChartMetric] || "#2563eb";
            const labels = items.map((x) => x.nombre);
            const values = items.map((x) => x.val);

            if (mcCompChartInstance) {
                mcCompChartInstance.data.labels = labels;
                mcCompChartInstance.data.datasets[0].label = labelByMetric[mcChartMetric];
                mcCompChartInstance.data.datasets[0].data = values;
                mcCompChartInstance.data.datasets[0].backgroundColor = barColor;
                mcCompChartInstance.update("none");
                return;
            }

            mcCompChartInstance = new window.Chart(canvas, {
                type: "bar",
                data: {
                    labels,
                    datasets: [{
                        label: labelByMetric[mcChartMetric],
                        data: values,
                        backgroundColor: barColor,
                        borderRadius: 6,
                        barPercentage: 0.72
                    }]
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => `${ctx.parsed.x}%`
                            }
                        }
                    },
                    scales: {
                        x: {
                            min: 0,
                            max: 100,
                            grid: { color: "#e2e8f0" },
                            ticks: {
                                font: { family: "JetBrains Mono", size: 10, weight: "bold" },
                                callback: (v) => v + "%"
                            }
                        },
                        y: {
                            grid: { display: false },
                            ticks: { font: { family: "Inter", size: 11, weight: "700" }, color: "#1e293b" }
                        }
                    }
                }
            });
        }

        function renderizarGraficaDistribucionClub(proyecciones) {
            const canvas = document.getElementById("mc-chart-distribution");
            if (!canvas || typeof window.Chart === "undefined") return;

            const club = tablaOriginal.find((c) => c.equipo_id === mcSelectedChartTeam) || tablaOriginal[0];
            if (!club) return;
            const proy = proyecciones[club.equipo_id] || {};
            const dist = proy.distribucion_puestos || {};
            const esPrimera = compActual === "primera";

            const labels = [];
            const dataVals = [];
            const colors = [];
            for (let pos = 1; pos <= 16; pos++) {
                labels.push(`${pos}º`);
                dataVals.push(Number(dist[pos] || dist[String(pos)] || 0));
                colors.push(obtenerColorZona(pos, esPrimera));
            }

            if (mcDistChartInstance) {
                mcDistChartInstance.data.labels = labels;
                mcDistChartInstance.data.datasets[0].label = `${club.nombre} (%)`;
                mcDistChartInstance.data.datasets[0].data = dataVals;
                mcDistChartInstance.data.datasets[0].backgroundColor = colors;
                mcDistChartInstance.update("none");
                return;
            }

            mcDistChartInstance = new window.Chart(canvas, {
                type: "bar",
                data: {
                    labels,
                    datasets: [{
                        label: `${club.nombre} (%)`,
                        data: dataVals,
                        backgroundColor: colors,
                        borderRadius: 5
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            callbacks: {
                                label: (ctx) => `Probabilidad puesto ${ctx.label}: ${ctx.parsed.y}%`
                            }
                        }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            suggestedMax: 45,
                            grid: { color: "#e2e8f0" },
                            ticks: {
                                font: { family: "JetBrains Mono", size: 10 },
                                callback: (v) => v + "%"
                            }
                        },
                        x: {
                            grid: { display: false },
                            ticks: { font: { family: "JetBrains Mono", size: 10, weight: "bold" } }
                        }
                    }
                }
            });
        }

        function renderizarGraficasMonteCarlo(proyecciones) {
            renderizarGraficaComparativa(proyecciones);
            renderizarGraficaDistribucionClub(proyecciones);
        }

        document.querySelectorAll(".mc-chart-pill").forEach((pill) => {
            pill.addEventListener("click", () => {
                document.querySelectorAll(".mc-chart-pill").forEach((p) => p.classList.remove("active"));
                pill.classList.add("active");
                mcChartMetric = pill.getAttribute("data-mc-metric") || "prob_top4";
                renderizarGraficaComparativa(proyeccionesActuales);
            });
        });

        const mcChartTeamSelect = document.getElementById("mc-chart-team-select");
        if (mcChartTeamSelect) {
            mcChartTeamSelect.addEventListener("change", () => {
                mcSelectedChartTeam = mcChartTeamSelect.value;
                renderizarGraficaDistribucionClub(proyeccionesActuales);
            });
        }

        function actualizarTablaMonteCarlo(nuevasProyecciones, pronosticos, sims) {
            proyeccionesActuales = nuevasProyecciones;
            const numPron = Object.keys(pronosticos).length;

            document.querySelectorAll("[data-mc-team]").forEach((row) => {
                const eqId = row.getAttribute("data-mc-team");
                const nuevo = nuevasProyecciones[eqId];
                const base = proyeccionesBase[eqId];
                if (!nuevo || !base) return;

                const ptsVal = row.querySelector(".mc-val-pts");
                const ptsDelta = row.querySelector(".mc-delta-pts");
                if (ptsVal) ptsVal.textContent = nuevo.puntos_proyectados;
                if (ptsDelta) {
                    const d = Math.round((nuevo.puntos_proyectados - base.puntos_proyectados) * 10) / 10;
                    ptsDelta.innerHTML = Math.abs(d) >= 0.2
                        ? `<span class="delta-badge ${d > 0 ? "delta-up" : "delta-down"}">${d > 0 ? "+" : ""}${d}</span>`
                        : "";
                }

                const posVal = row.querySelector(".mc-val-pos");
                const posDelta = row.querySelector(".mc-delta-pos");
                if (posVal) posVal.textContent = nuevo.posicion_media + "º";
                if (posDelta) {
                    const d = Math.round((nuevo.posicion_media - base.posicion_media) * 10) / 10;
                    posDelta.innerHTML = Math.abs(d) >= 0.2
                        ? `<span class="delta-badge ${d < 0 ? "delta-up" : "delta-down"}">${d < 0 ? "▲" : "▼"} ${Math.abs(d)}</span>`
                        : "";
                }

                renderProbCell(row, "campeon", nuevo.prob_campeon, base.prob_campeon, 15, "#b45309", "#f59e0b", false);
                renderProbCell(row, "top4", nuevo.prob_top4, base.prob_top4, 50, "#2563eb", "#3b82f6", false);
                renderProbCell(row, "europa", nuevo.prob_europa, base.prob_europa, 50, "#d97706", "#f59e0b", false);
                renderProbCell(row, "descenso", nuevo.prob_descenso, base.prob_descenso, 30, "#dc2626", "#ef4444", true);
            });

            const pill = document.getElementById("mc-status-pill");
            const desc = document.getElementById("mc-status-desc");
            const legend = document.getElementById("mc-delta-legend");
            const resetBtn = document.getElementById("btn-reset-mc-base");

            if (numPron > 0) {
                if (pill) {
                    pill.textContent = "Simulación Condicionada";
                    pill.classList.add("is-conditioned");
                }
                if (desc) {
                    const partidosRestantes = Math.max(0, totalPartidosCalendario - numPron);
                    desc.innerHTML = `<strong>${numPron} de ${totalPartidosCalendario}</strong> partidos fijados (${partidosRestantes} simulados en ${sims} temporadas). Variación respecto a base.`;
                }
                if (legend) legend.style.display = "inline";
                if (resetBtn) resetBtn.style.display = "inline-flex";
            } else {
                if (pill) {
                    pill.textContent = "Simulación Base";
                    pill.classList.remove("is-conditioned");
                }
                if (desc) desc.textContent = "Mostrando probabilidades iniciales (0 partidos fijados en el Run-In).";
                if (legend) legend.style.display = "none";
                if (resetBtn) resetBtn.style.display = "none";
            }

            actualizarTodosLosHistogramas(nuevasProyecciones);
            actualizarTarjetaMiEquipo();
            if (document.getElementById("tab-montecarlo")?.classList.contains("active")) {
                renderizarGraficasMonteCarlo(nuevasProyecciones);
            }
        }

        async function ejecutarMonteCarlo(customPronosticos = null) {
            if (mcAbortController) {
                mcAbortController.abort();
            }
            mcAbortController = new AbortController();
            const currentSignal = mcAbortController.signal;

            const pronosticos = customPronosticos !== null ? customPronosticos : pronosticosUsuario;
            const sims = parseInt(document.getElementById("mc-sims-select")?.value || "1000", 10);

            const spinner = document.getElementById("mc-spinner");
            const btnLabel = document.getElementById("mc-btn-label");
            const btnIcon = document.getElementById("mc-btn-icon");

            if (spinner) spinner.style.display = "inline-flex";
            if (btnIcon) btnIcon.className = "fa-solid fa-circle-notch fa-spin";
            if (btnLabel) btnLabel.textContent = "Calculando...";

            try {
                const resp = await fetch("/api/calculadora-liga/monte-carlo", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    signal: currentSignal,
                    body: JSON.stringify({
                        comp: compActual,
                        sims,
                        pronosticos
                    })
                });
                if (!resp.ok) throw new Error("Error HTTP " + resp.status);
                const data = await resp.json();

                if (data.status === "ok" && data.proyecciones) {
                    actualizarTablaMonteCarlo(data.proyecciones, pronosticos, sims);
                    mcNeedsUpdate = false;
                }
            } catch (err) {
                if (err.name !== "AbortError") {
                    console.error("Error al ejecutar Monte Carlo:", err);
                    mostrarToast("No se pudo actualizar Monte Carlo", "warn");
                }
            } finally {
                if (!currentSignal.aborted) {
                    if (spinner) spinner.style.display = "none";
                    if (btnIcon) btnIcon.className = "fa-solid fa-arrows-rotate";
                    if (btnLabel) btnLabel.textContent = "Actualizar con mis Pronósticos";
                }
            }
        }

        // Ordenación interactiva de la tabla Monte Carlo (mantiene fila + desglose emparejados)
        let mcSortState = { key: "pos_base", dir: "asc" };
        document.querySelectorAll(".mc-sort-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const key = btn.getAttribute("data-mc-sort");
                if (!key) return;
                if (mcSortState.key === key) {
                    mcSortState.dir = mcSortState.dir === "desc" ? "asc" : "desc";
                } else {
                    mcSortState.key = key;
                    mcSortState.dir = (key === "pos_base" || key === "posicion_media") ? "asc" : "desc";
                }

                document.querySelectorAll(".mc-sort-btn").forEach((b) => b.classList.remove("is-sorted"));
                btn.classList.add("is-sorted");

                const tbody = document.querySelector("#tabla-montecarlo tbody");
                if (!tbody) return;
                const mainRows = Array.from(tbody.querySelectorAll("tr[data-mc-team]"));

                const getMetricValue = (row) => {
                    const eqId = row.getAttribute("data-mc-team");
                    const pr = proyeccionesActuales[eqId] || proyeccionesBase[eqId] || {};
                    const orig = tablaOriginal.find((c) => c.equipo_id === eqId) || {};
                    if (key === "pos_base") return Number(orig.posicion_original || 99);
                    if (key === "pts_base") return Number(orig.puntos || 0);
                    return Number(pr[key] || 0);
                };

                mainRows.sort((a, b) => {
                    const va = getMetricValue(a);
                    const vb = getMetricValue(b);
                    return mcSortState.dir === "asc" ? va - vb : vb - va;
                });

                mainRows.forEach((row) => {
                    const eqId = row.getAttribute("data-mc-team");
                    const distRow = document.getElementById(`mc-dist-row-${eqId}`);
                    tbody.appendChild(row);
                    if (distRow) tbody.appendChild(distRow);
                });
            });
        });

        document.getElementById("btn-recalc-mc")?.addEventListener("click", () => ejecutarMonteCarlo());
        document.getElementById("mc-sims-select")?.addEventListener("change", () => ejecutarMonteCarlo());
        document.getElementById("btn-reset-mc-base")?.addEventListener("click", () => {
            actualizarTablaMonteCarlo(proyeccionesBase, {}, 1000);
            mcNeedsUpdate = Object.keys(pronosticosUsuario).length > 0;
            mostrarToast("Monte Carlo restaurado a probabilidades base", "info");
        });

        document.querySelectorAll(".btn-toggle-histogram").forEach((btn) => {
            btn.addEventListener("click", (e) => {
                e.stopPropagation();
                const teamId = btn.getAttribute("data-team-id");
                const targetRow = document.getElementById(`mc-dist-row-${teamId}`);
                if (!targetRow) return;

                const isHidden = targetRow.style.display === "none" || !targetRow.style.display;
                targetRow.style.display = isHidden ? "table-row" : "none";

                const txtSpan = btn.querySelector(".btn-hist-txt");
                const icon = btn.querySelector("i");
                if (isHidden) {
                    if (txtSpan) txtSpan.textContent = "Plegar";
                    if (icon) icon.className = "fa-solid fa-chevron-up";
                    btn.classList.add("active");
                } else {
                    if (txtSpan) txtSpan.textContent = "Desglose";
                    if (icon) icon.className = "fa-solid fa-chart-simple";
                    btn.classList.remove("active");
                }
            });
        });

        const btnToggleAllHist = document.getElementById("btn-toggle-all-hist");
        if (btnToggleAllHist) {
            let allOpen = false;
            btnToggleAllHist.addEventListener("click", () => {
                allOpen = !allOpen;
                document.querySelectorAll(".mc-dist-row").forEach((row) => {
                    row.style.display = allOpen ? "table-row" : "none";
                });
                document.querySelectorAll(".btn-toggle-histogram").forEach((btn) => {
                    const txtSpan = btn.querySelector(".btn-hist-txt");
                    const icon = btn.querySelector("i");
                    if (txtSpan) txtSpan.textContent = allOpen ? "Plegar" : "Desglose";
                    if (icon) icon.className = allOpen ? "fa-solid fa-chevron-up" : "fa-solid fa-chart-simple";
                    btn.classList.toggle("active", allOpen);
                });
                const labelAll = document.getElementById("label-toggle-all-hist");
                if (labelAll) labelAll.textContent = allOpen ? "Plegar Todos" : "Ver Desgloses";
            });
        }

        // ------------------------------------------------------------------
        // 7. MATRIZ SOS: BÚSQUEDA, FILTROS Y ORDENACIÓN
        // ------------------------------------------------------------------
        const sosGrid = document.getElementById("sos-cards-grid");
        const sosSearchInput = document.getElementById("sos-search-input");
        const sosSortSelect = document.getElementById("sos-sort-select");
        const sosEmptyState = document.getElementById("sos-empty-state");
        let sosFilterBucket = "all";

        function actualizarMatrizSoS() {
            if (!sosGrid) return;
            const query = (sosSearchInput?.value || "").trim().toLowerCase();
            const sortMode = sosSortSelect?.value || "pos_asc";
            const cards = Array.from(sosGrid.querySelectorAll(".sos-club-card"));

            cards.sort((a, b) => {
                const aPts = parseFloat(a.getAttribute("data-sos-pts") || "0");
                const bPts = parseFloat(b.getAttribute("data-sos-pts") || "0");
                const aPos = parseInt(a.getAttribute("data-sos-pos") || "99", 10);
                const bPos = parseInt(b.getAttribute("data-sos-pos") || "99", 10);
                const aHome = parseInt(a.getAttribute("data-sos-home") || "0", 10);
                const bHome = parseInt(b.getAttribute("data-sos-home") || "0", 10);

                if (sortMode === "sos_desc") return bPts - aPts || aPos - bPos;
                if (sortMode === "sos_asc") return aPts - bPts || aPos - bPos;
                if (sortMode === "home_desc") return bHome - aHome || aPos - bPos;
                return aPos - bPos;
            });

            let visibles = 0;
            cards.forEach((card) => {
                sosGrid.appendChild(card);
                const name = (card.getAttribute("data-sos-name") || "").toLowerCase();
                const label = (card.getAttribute("data-sos-label") || "").toLowerCase();
                const estrellas = parseInt(card.getAttribute("data-sos-stars") || "3", 10);

                const matchesSearch = !query || name.includes(query);
                let matchesBucket = true;
                if (sosFilterBucket === "hard") matchesBucket = estrellas >= 4 || label.includes("infierno") || label.includes("exigente") || label.includes("difícil");
                else if (sosFilterBucket === "medium") matchesBucket = estrellas === 3 || label.includes("equilibrado") || label.includes("medio");
                else if (sosFilterBucket === "easy") matchesBucket = estrellas <= 2 || label.includes("favorable") || label.includes("asequible") || label.includes("fácil");

                const show = matchesSearch && matchesBucket;
                card.style.display = show ? "" : "none";
                if (show) visibles++;
            });

            if (sosEmptyState) {
                sosEmptyState.style.display = visibles === 0 ? "block" : "none";
            }
        }

        if (sosSearchInput) sosSearchInput.addEventListener("input", actualizarMatrizSoS);
        if (sosSortSelect) sosSortSelect.addEventListener("change", actualizarMatrizSoS);
        document.querySelectorAll(".sos-filter-pill").forEach((pill) => {
            pill.addEventListener("click", () => {
                document.querySelectorAll(".sos-filter-pill").forEach((p) => p.classList.remove("active"));
                pill.classList.add("active");
                sosFilterBucket = pill.getAttribute("data-sos-filter") || "all";
                actualizarMatrizSoS();
            });
        });

        // ------------------------------------------------------------------
        // 8. EXPORTACIONES CSV & COMPARTICIÓN ACCESIBLE
        // ------------------------------------------------------------------
        document.getElementById("btn-export-runin-csv")?.addEventListener("click", () => {
            const tabla = window._ultimaTablaSim || tablaOriginal;
            const rows = tabla.map((c, idx) => [
                c.posicion || idx + 1,
                c.posicion_original,
                c.nombre,
                c.pj,
                c.pg,
                c.pe,
                c.pp,
                c.gf,
                c.gc,
                c.dif,
                c.puntos
            ]);
            descargarCsv(
                `clasificacion_simulada_${compActual}.csv`,
                ["Pos", "Pos_Base", "Club", "PJ", "PG", "PE", "PP", "GF", "GC", "DG", "Pts"],
                rows
            );
            mostrarToast("CSV de clasificación simulada exportado", "success");
        });

        document.getElementById("btn-export-mc-csv")?.addEventListener("click", () => {
            const rows = tablaOriginal.map((c) => {
                const p = proyeccionesActuales[c.equipo_id] || proyeccionesBase[c.equipo_id] || {};
                return [
                    c.posicion_original,
                    c.nombre,
                    c.puntos,
                    p.puntos_proyectados || c.puntos,
                    p.posicion_media || c.posicion_original,
                    p.prob_campeon || 0,
                    p.prob_top4 || 0,
                    p.prob_europa || 0,
                    p.prob_descenso || 0
                ];
            });
            descargarCsv(
                `monte_carlo_${compActual}.csv`,
                ["Pos_Base", "Club", "Pts_Act", "Pts_Proy", "Pos_Media", "Pct_Campeon", "Pct_Top4_Asc", "Pct_Europa_PO", "Pct_Descenso"],
                rows
            );
            mostrarToast("CSV de probabilidades Monte Carlo exportado", "success");
        });

        function generarEnlaceCompartible() {
            const jsonStr = JSON.stringify(pronosticosUsuario);
            const b64 = btoa(encodeURIComponent(jsonStr));
            const url = new URL(window.location.href);
            url.searchParams.set("comp", compActual);
            url.searchParams.set("sc", b64);
            if (miEquipoId) url.searchParams.set("team", miEquipoId);
            else url.searchParams.delete("team");
            return url.toString();
        }

        function generarResumenTexto() {
            const esPrimera = compActual === "primera";
            const divNombre = esPrimera ? "Primera División" : "Segunda División";
            const tabla = window._ultimaTablaSim || tablaOriginal;
            const campeon = tabla[0] || {};

            let texto = `🏆 ESMS - PROYECCIÓN DE ${divNombre.toUpperCase()}\n`;
            texto += `━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n`;
            texto += `🥇 CAMPEÓN: ${campeon.nombre || "-"} (${campeon.puntos || 0} pts)\n\n`;

            if (esPrimera) {
                const champions = tabla.slice(0, 4).map((c) => `${c.posicion}º ${c.nombre} (${c.puntos}p)`).join(" • ");
                const europa = tabla.slice(4, 7).map((c) => `${c.posicion}º ${c.nombre} (${c.puntos}p)`).join(" • ");
                const descenso = tabla.slice(13, 16).map((c) => `${c.posicion}º ${c.nombre} (${c.puntos}p)`).join(" • ");
                texto += `⭐ TOP 4 CHAMPIONS:\n${champions}\n\n`;
                texto += `🌍 PLAZAS EUROPEAS (5º-7º):\n${europa}\n\n`;
                texto += `🔻 DESCENSO (14º-16º):\n${descenso}\n`;
            } else {
                const ascenso = tabla.slice(0, 2).map((c) => `${c.posicion}º ${c.nombre} (${c.puntos}p)`).join(" • ");
                const playoff = tabla.slice(2, 6).map((c) => `${c.posicion}º ${c.nombre} (${c.puntos}p)`).join(" • ");
                const descenso = tabla.slice(13, 16).map((c) => `${c.posicion}º ${c.nombre} (${c.puntos}p)`).join(" • ");
                texto += `🚀 ASCENSO DIRECTO (Top 2):\n${ascenso}\n\n`;
                texto += `⚔️ PLAYOFF ASCENSO (3º-6º):\n${playoff}\n\n`;
                texto += `🔻 DESCENSO (14º-16º):\n${descenso}\n`;
            }

            if (miEquipoId) {
                const club = tabla.find((c) => c.equipo_id === miEquipoId);
                if (club) {
                    texto += `\n🎯 MI CLUB: ${club.nombre} ➔ ${club.posicion}º Puesto (${club.puntos} pts)\n`;
                }
            }

            const countPron = Object.keys(pronosticosUsuario).length;
            texto += `\n📊 ${countPron} partidos pronosticados por el mánager.`;
            texto += `\n🔗 Mira y simula este escenario completo aquí:\n${generarEnlaceCompartible()}`;
            return texto;
        }

        let lastModalTrigger = null;

        function abrirModalCompartir() {
            const modal = document.getElementById("modal-share-scenario");
            const inputUrl = document.getElementById("input-share-url");
            const textSummary = document.getElementById("textarea-share-summary");
            const toastUrl = document.getElementById("toast-url-copied");
            const toastText = document.getElementById("toast-text-copied");

            lastModalTrigger = document.activeElement;
            toastUrl?.classList.remove("is-visible");
            toastText?.classList.remove("is-visible");

            if (inputUrl) inputUrl.value = generarEnlaceCompartible();
            if (textSummary) textSummary.value = generarResumenTexto();
            if (modal) {
                modal.classList.add("is-open");
                document.body.style.overflow = "hidden";
                window.setTimeout(() => {
                    document.getElementById("btn-close-share-modal")?.focus();
                }, 20);
            }
        }

        function cerrarModalCompartir() {
            const modal = document.getElementById("modal-share-scenario");
            if (modal) {
                modal.classList.remove("is-open");
                document.body.style.overflow = "";
                if (lastModalTrigger && typeof lastModalTrigger.focus === "function") {
                    lastModalTrigger.focus();
                }
            }
        }

        document.getElementById("btn-share-scenario")?.addEventListener("click", abrirModalCompartir);
        document.getElementById("btn-close-share-modal")?.addEventListener("click", cerrarModalCompartir);
        document.getElementById("btn-close-share-modal-footer")?.addEventListener("click", cerrarModalCompartir);

        const modalShare = document.getElementById("modal-share-scenario");
        if (modalShare) {
            modalShare.addEventListener("click", (e) => {
                if (e.target === modalShare) cerrarModalCompartir();
            });
        }

        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape") {
                cerrarMenuPresets();
                if (modalShare?.classList.contains("is-open")) cerrarModalCompartir();
            }
        });

        async function copiarTextoConFeedback(inputEl, toastEl, mensaje) {
            if (!inputEl) return;
            inputEl.select();
            try {
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    await navigator.clipboard.writeText(inputEl.value);
                } else {
                    document.execCommand("copy");
                }
            } catch (_) {
                try { document.execCommand("copy"); } catch (__) {}
            }
            if (toastEl) {
                toastEl.classList.add("is-visible");
                window.setTimeout(() => toastEl.classList.remove("is-visible"), 3000);
            }
            mostrarToast(mensaje, "success");
        }

        document.getElementById("btn-copy-share-url")?.addEventListener("click", () => {
            copiarTextoConFeedback(
                document.getElementById("input-share-url"),
                document.getElementById("toast-url-copied"),
                "Enlace copiado al portapapeles"
            );
        });

        document.getElementById("btn-copy-share-text")?.addEventListener("click", () => {
            copiarTextoConFeedback(
                document.getElementById("textarea-share-summary"),
                document.getElementById("toast-text-copied"),
                "Resumen copiado para Discord / Telegram"
            );
        });

        document.getElementById("btn-dock-scroll-table")?.addEventListener("click", () => {
            const target = document.getElementById("card-veredicto-desenlace") || document.querySelector(".standings-card");
            if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
        });

        // Inicialización
        restaurarPronosticosDesdeStorage();
        recalcularTablaEnVivo();
    });
})();
